"""Team-scoped pool reservations and legacy compatibility, no host or business IO."""
import json
from concurrent.futures import ThreadPoolExecutor

import pytest

from codex_team_context.core import ContextError
from codex_team_context.team_registry import TeamRegistry, initialize_registry


def invoke(store, action, op=None, *, team="a", actor=None, **params):
    req = dict(action=action, team_id=team, **params)
    if op:
        req.update(operation_id=op, authorization_ref="user:test")
    return store.manage("h", actor or team, req)


@pytest.fixture
def store(tmp_path):
    path = tmp_path / "test.json"
    initialize_registry(path)
    registry = TeamRegistry(registry_path=path)
    for key in ("a", "b"):
        invoke(registry, "bootstrap", "init-" + key, team=key, team_name=key,
               member_id="m-" + key, name="Manager")
    return registry


def status(store, team="a"):
    return invoke(store, "pool_status", team=team)


def reserve(store, key, team="a", **kw):
    cfg = status(store, team)
    return invoke(store, "reserve_dynamic", key, team=team, expected_revision=cfg["teamRevision"],
                  expected_pool_revision=cfg["poolRevision"], team_short_name=kw.get("name", "一键升级"))


def configure(store, limit, team="a"):
    cfg = status(store, team)
    return invoke(store, "configure_pool", "set-" + str(limit), team=team,
                  expected_revision=cfg["teamRevision"], expected_pool_revision=cfg["poolRevision"],
                  maxDynamicWorkers=limit)


def bind(store, slot, thread="new", revision=1):
    return invoke(store, "register_dynamic", "bind-" + thread, expected_revision=revision,
                  reservation_id=slot["reservationId"], target_host_id="h", target_thread_id=thread)


def release(store, slot, outcome="not_created"):
    cfg = status(store)
    return invoke(store, "release_dynamic", "cancel-" + slot["reservationId"],
                  expected_revision=cfg["teamRevision"], expected_pool_revision=cfg["poolRevision"],
                  reservation_id=slot["reservationId"], outcome=outcome, evidence_ref="host:confirmed")


def error(code, fn, *args, **kwargs):
    with pytest.raises(ContextError) as e:
        fn(*args, **kwargs)
    assert e.value.code == code


def test_pool_is_lazy_stable_and_isolated(store):
    path = store.registry_path
    before = path.read_bytes()
    assert status(store)["maxDynamicWorkers"] == 10 and status(store)["available"] == 10
    assert list(path.parent.iterdir()) == [path]
    one = reserve(store, "one")
    assert one["title"] == "动态Worker-01-一键升级" and one["newReservation"]
    restarted = TeamRegistry(registry_path=path)
    assert status(restarted)["reserved"] == 1 and status(store, "b")["reserved"] == 0
    assert reserve(store, "other", "b")["number"] == 1
    assert path.read_bytes() == before
    error("POOL_NAME_CONFLICT", reserve, store, "rename", name="新项目")
    again = invoke(store, "reserve_dynamic", "one", expected_revision=1, expected_pool_revision=0,
                   team_short_name="一键升级")
    assert not again["newReservation"] and again["reservationId"] == one["reservationId"]
    member = bind(restarted, one)
    assert bind(store, one) == member
    assert member["memberId"] == one["memberId"]
    info = status(store)
    assert (info["size"], info["reserved"], info["available"]) == (1, 0, 9)
    assert info["members"][0]["number"] == 1
    assert store.read("h", "new")["member"]["role"] == "Worker"
    assert not any("pool" in k.lower() for k in store.read("h", "new"))
    error("POOL_SLOT_BOUND", release, store, one)
    error("POOL_SLOT_BOUND", bind, store, one, "replacement", 2)
    invoke(store, "exit_member", "exit", member_id=member["memberId"], expected_revision=2)
    assert status(store)["available"] == 10 and reserve(store, "next")["number"] == 2


def test_nine_plus_two_atomic_reservations(store):
    for i in range(9):
        reserve(store, "n" + str(i))
    def compete(key):
        try:
            return invoke(TeamRegistry(registry_path=store.registry_path), "reserve_dynamic", key,
                          expected_revision=1, expected_pool_revision=9, team_short_name="一键升级")
        except ContextError as e:
            return e.code
    with ThreadPoolExecutor(max_workers=2) as workers:
        results = list(workers.map(compete, ["x", "y"]))
    assert sum(isinstance(x, dict) for x in results) == 1
    assert status(store)["reserved"] == 10
    error("POOL_FULL", reserve, store, "full")
    assert status(store, "b")["available"] == 10


def test_lowering_is_non_destructive_and_uncertain_failure_keeps_slot(store):
    one = reserve(store, "one")
    two = reserve(store, "two")
    configure(store, 1)
    bind(store, one)
    error("POOL_FULL", reserve, store, "denied")
    error("INVALID_REQUEST", release, store, two, "unknown")
    assert status(store)["reserved"] == 1
    release(store, two)
    assert status(store)["available"] == 0 and status(store)["size"] == 1
    error("POOL_SLOT_MISSING", bind, store, two, "late", 2)
    configure(store, 3)
    assert reserve(store, "three")["number"] == 3
    configure(store, 0)
    assert status(store)["size"] == 1 and status(store)["available"] == 0


def test_no_title_inference_or_legacy_bypass(store):
    invoke(store, "register_member", "legacy", expected_revision=1, member_id="legacy",
           name="动态Worker-01-一键升级", role="Worker", target_host_id="h", target_thread_id="old")
    assert status(store)["size"] == 0
    slot = reserve(store, "new")
    assert slot["number"] == 2
    error("POOL_REGISTRATION_REQUIRED", invoke, store, "register_member", "attempt",
          expected_revision=2, member_id=slot["memberId"], name="X", role="Worker",
          target_host_id="h", target_thread_id="another")
    error("IDENTITY_CONFLICT", bind, store, slot, "old", 2)
    assert status(store)["reserved"] == 1
    error("POOL_SLOT_MISSING", bind, store, {"reservationId": "fake"}, "other", 2)
    error("MANAGER_REQUIRED", invoke, store, "pool_status", actor="old")
    error("MANAGER_REQUIRED", invoke, store, "configure_pool", "bad", actor="b",
          expected_revision=2, expected_pool_revision=1, maxDynamicWorkers=500)
    before = status(store)
    for n in (-1, True, 1.5, "10", None):
        error("INVALID_REQUEST", configure, store, n)
    assert before == status(store)


def test_damaged_pool_is_not_silently_reset(store):
    slot = reserve(store, "first")
    bind(store, slot)
    path = next(p for p in store.registry_path.parent.iterdir() if p != store.registry_path)
    raw = json.loads(path.read_text("utf8"))
    raw["teamId"] = "other"
    path.write_text(json.dumps(raw), "utf8")
    error("POOL_CORRUPT", status, store)
    path.unlink()
    error("POOL_CORRUPT", status, store)
    assert store.read("h", "new")["member"]["role"] == "Worker"


def test_linked_creation_requires_reservation_and_verified_receipt(tmp_path):
    import hashlib
    from pathlib import Path
    import shutil
    import subprocess
    from codex_team_context.startup import StartupLedger
    from codex_team_context.dynamic_pool import workbench

    root = Path(__file__).resolve().parents[2]
    node = Path(shutil.which('node')).resolve()
    directory = tmp_path.resolve()
    state_path, registry_path = directory / 'state.json', directory / 'registry.json'
    script = '''
import {createState,evolve} from RUNTIME;
const source={kind:'fixture',ref:'user-revocation'},caller={hostId:'fixture',threadId:'manager'};
let s=createState({teamId:'team',name:'Team',source,members:[['m','Manager','manager'],['l','Liaison','liaison'],['w','Worker','old'],['n','Worker','new']].map(([id,role,threadId])=>({id,name:id,role,lifecycle:'active',binding:{status:'bound',hostId:'fixture',threadId}}))},'2026-09-25T00:00:00.000Z');
s.members.find(m=>m.id==='l').binding={status:'unbound'};
s=evolve(s,{id:'invite',type:'attachInvite',actor:'m',caller,at:'2026-09-25T00:00:00.000Z',source,target:{hostId:'fixture',threadId:'liaison'},expiresAt:'2026-09-25T00:10:00.000Z'},0);
s=evolve(s,{id:'confirm',type:'attachConfirm',actor:'l',caller:{hostId:'fixture',threadId:'liaison'},at:'2026-09-25T00:00:00.000Z',source,invitationId:'invite',invitationVersion:1},1);
for(const [type,data] of [['openRound',{roundId:'r',title:'Round'}],['assign',{roundId:'r',taskId:'old-task',title:'Old',workerId:'w',required:true,assignedAt:'2026-09-25T00:04:00.000Z'}],['enqueue',{caller,roundId:'r',taskId:'new-task',title:'New',workerId:'n',required:true,assignedAt:null}]])s=evolve(s,{id:`e${s.version}`,type,actor:'m',at:new Date(Date.UTC(2026,8,25,0,s.version+1)).toISOString(),source,...data},s.version);
console.log(JSON.stringify(s));
'''.replace('RUNTIME', json.dumps((root/'src/runtime.mjs').as_uri()))
    raw = subprocess.check_output([str(node), '--input-type=module', '-e', script])
    state_path.write_bytes(raw)
    state = json.loads(raw)
    initialize_registry(registry_path)
    registry = TeamRegistry(registry_path=registry_path,node_executable=node,runtime_root=root)
    registry.manage('fixture','manager',dict(action='adopt_legacy',operation_id='migration',team_id='team',team_name='Team',member_id='m',state_path=str(state_path),expected_state_version=5,expected_state_sha256=hashlib.sha256(raw).hexdigest(),members=state['members'],authorization_ref='user-adoption',consent_ref='liaison-consent'))
    startup = StartupLedger(registry)

    def manage(action, **params):
        return registry.manage("fixture", "manager", dict(action=action, team_id="team", **params))

    def prepare(slot):
        return startup.handle("fixture", "manager", dict(action="prepare", team_id="team",
            member_id=slot["memberId"], operation_id=slot["reservationId"], role="Worker",
            target_host_id="fixture", state_path=str(state_path), authorization_ref="user"))

    def claim(slot):
        return startup.handle("fixture", "manager", dict(action="claim", operation_id=slot["reservationId"]))

    def allocate(key, revision):
        return manage("reserve_dynamic", expected_revision=1, expected_pool_revision=revision,
                      operation_id=key, authorization_ref="user", team_short_name="Test")

    slot = allocate("reserved", 0)
    prepare(slot)
    manage("release_dynamic", operation_id="cancel", expected_revision=1, expected_pool_revision=1,
           outcome="not_created", evidence_ref="no claim", authorization_ref="user", reservation_id="reserved")
    error("POOL_SLOT_MISSING", claim, slot)
    assert startup.handle("fixture", "manager", dict(action="plan", operation_id="reserved"))["stage"] == "reservation_released"
    slot = allocate("second", 2)
    prepare(slot)
    assert claim(slot)["claimed"] and not claim(slot)["claimed"]
    reg = dict(operation_id="register", expected_revision=1, reservation_id="second",
               target_host_id="fixture", target_thread_id="new-worker", authorization_ref="user")
    error("POOL_IDENTITY_REQUIRED", manage, "register_dynamic", **reg)
    receipt = startup.handle("fixture", "new-worker", dict(action="receipt", team_id="team",
        operation_id="second", role="Worker", member_id=slot["memberId"], evidence_ref="member"))
    startup.handle("fixture", "manager", dict(action="verify", operation_id="second",
        receipt_id=receipt["receiptId"], evidence_ref="manager-check"))
    error("POOL_IDENTITY_REQUIRED", manage, "register_dynamic", **{**reg, "target_thread_id": "wrong"})
    error("POOL_CREATION_RECORDED", manage, "release_dynamic", operation_id="oops",
          expected_revision=1, expected_pool_revision=3, reservation_id="second",
          authorization_ref="user", evidence_ref="contradiction", outcome="not_created")
    result = manage("register_dynamic", **reg)
    assert result["memberId"] == slot["memberId"]
    assert manage("register_dynamic", **reg) == result
    assert workbench(registry_path, "team")["memberIds"] == [slot["memberId"]]
    assert manage("pool_status")["available"] == 9
