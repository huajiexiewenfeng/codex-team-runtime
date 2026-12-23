"""Isolated real Registry/Node integration. No credentials or live registry."""
import json
import os
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import patch

from codex_team_context import research_capacity as cap, discovery as ds
from codex_team_context.research_local import Local
from codex_team_context.research_front import run
from codex_team_context.team_registry import TeamRegistry

MAC = sys.platform == "darwin" and os.access("/usr/bin/clang", os.X_OK)
if MAC:
    sys.path.insert(0, str(Path(__file__).parent))
    try:
        import test_discovery_front as linked
        from test_research import PLAN, ROWS
    finally:
        sys.path.pop(0)


def put(p, data):
    p.write_text(json.dumps(data))
    p.chmod(0o600)
    return str(p)


class Domain(linked.Linked if MAC else object):
    def __enter__(self):
        # Substitute only the empty registry constructor. No read/inspect/permission mocks.
        with patch.object(linked, "initialize_registry", lambda p: cap.create_isolated(p, "legacy-team")):
            super().__enter__()
        self.store = TeamRegistry(registry_path=self.registry, node_executable=linked.NODE,
                                  runtime_root=linked.ROOT)
        self.change("grant", self.grant)
        self.paths = [put(self.root / "host", self.config),
                      put(self.root / "package", dict(teamId="legacy-team", goalId="G",
                          revision=1, epoch=1, study="study", approval="input",
                          expires=self.grant["expires"], rows=ROWS))]
        frozen = run(*self.paths, "freeze", PLAN)
        key = dict(attempt=frozen["attempt"])
        self.b1 = run(*self.paths, "check", key)
        run(*self.paths, "decide", dict(**key, verdict="unknown", refs=["r1"],
                                      reason="sensitivity", next="verify"))
        self.paths.append(put(self.root / "permission", dict(epoch=1, approval="local-only",
                         studyAttempt=key["attempt"], expires=self.grant["expires"],
                         units=3, businessFloor=1)))
        return self

    def local(self, method, **req):
        p = subprocess.run([sys.executable, "-B", "-m", "codex_team_context.research_local",
                            *self.paths, method], input=json.dumps(req), capture_output=True, text=True,
                           cwd=self.root, timeout=35, env={"PYTHONPATH": str(linked.ROOT / "python/src")})
        if p.returncode == 2:
            raise ValueError(p.stdout)
        if p.returncode:
            raise AssertionError(p.stderr)
        return json.loads(p.stdout)

    def pool(self, action="pool_status", **kwargs):
        return self.store.manage("fixture-host", "fixture-manager",
                                 dict(team_id="legacy-team", action=action, **kwargs))

    def shift(self, method):
        return self.local(method, op="op-"+method, revision=self.pool()["poolRevision"])

    def reserve(self):
        self.shift("held")
        self.shift("ready")
        return dict(attempt=self.local("reserve")["attempt"])

def other_team(f):
    import ast
    src = Path(linked.__file__).with_name("test_registry_cutover.py")
    ns = dict(json=json, ROOT=linked.ROOT, NODE=linked.NODE, Path=Path,
              hashlib=linked.hashlib, subprocess=subprocess)
    funcs = [n for n in ast.parse(src.read_text()).body if isinstance(n, ast.FunctionDef)
             and n.name in ("legacy_bytes", "adoption_request", "renamed_legacy")]
    exec(compile(ast.Module(body=funcs, type_ignores=[]), "other", "exec"), ns)
    path = f.root / "two/.team/state.json"
    path.parent.mkdir(parents=True)
    raw = ns["renamed_legacy"](ns["legacy_bytes"](), "other")
    path.write_bytes(raw)
    req = ns["adoption_request"](path, raw)
    f.store.manage("fixture-host-other", "fixture-manager-other",
                   dict(req, operation_id="adopt-other"))
    return path


def business(f, name, revision):
    return f.pool("reserve_dynamic", operation_id=name, expected_revision=3,
                  expected_pool_revision=revision, authorization_ref="fixture", team_short_name="team")


def configure(f, size):
    f.pool("configure_pool", operation_id="limit"+str(size), expected_revision=3,
           expected_pool_revision=f.pool()["poolRevision"], authorization_ref="fixture",
           maxDynamicWorkers=size)


def old_writer(f):
    old = f.root / "baseline"
    old.mkdir()
    base = "121508db04cb7392953b7f5cb854be206fcda2c0"
    def git(*args):
        return subprocess.check_output(["git", *args], cwd=linked.ROOT)
    for name in git("ls-tree", "-r", "--name-only", base, "python/src").decode().splitlines():
        if name.endswith(".py"):
            p = old / name
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(git("show", base+":"+name))
    program = """
import json,sys
from codex_team_context.team_registry import TeamRegistry
from codex_team_context.dynamic_pool import Pool
from codex_team_context.core import ContextError
p = sys.argv[1]
r = TeamRegistry(registry_path=p)
raw = r._store.read()
def register():
    return r.manage('fixture-host','fixture-manager',dict(action='register_member',
        team_id='legacy-team', operation_id='foreign', expected_revision=3,
        member_id='other', name='old', role='Worker', target_host_id='host',
        target_thread_id=sys.argv[2], authorization_ref='test'))
codes=[]
for fn in (register,lambda:Pool(p,raw,raw['teams'][0])):
    try: fn()
    except ContextError as exc: codes.append(exc.code)
    else: raise AssertionError('legacy gate bypass')
print(json.dumps(codes))
"""
    who = Local(*f.paths).seat["identity"]
    return json.loads(subprocess.check_output([sys.executable, "-BS", "-c", program,
                      str(f.registry), who], cwd=old, env={"PYTHONPATH": str(old/"python/src")}))


mac_only = unittest.skipUnless(MAC, "requires macOS sandbox and clang")


@mac_only
class GateTests(unittest.TestCase):
    def setUp(self):
        self.f = Domain()
        self.f.__enter__()
        self.addCleanup(self.f.__exit__)

    def test_original_writer(self):
        import shutil
        if not shutil.which("git") or subprocess.run(
                ["git", "cat-file", "-e", "121508db04cb7392953b7f5cb854be206fcda2c0^{tree}"],
                cwd=linked.ROOT, capture_output=True, env=dict(os.environ, GIT_NO_LAZY_FETCH="1")
        ).returncode:
            self.skipTest("requires local historical Git tree")
        f = self.f
        f.reserve()
        files = [f.registry, f.state, Local(*f.paths).home]
        before = [p.read_bytes() for p in files]
        self.assertEqual(old_writer(f), ["REGISTRY_CORRUPT", "POOL_CORRUPT"])
        self.assertEqual(before, [p.read_bytes() for p in files])

    def test_pool(self):
        from codex_team_context.core import ContextError
        f = self.f
        other = other_team(f)
        before = [p.read_bytes() for p in (other, f.registry, f.state, f.control)]
        configure(f, 1)
        self.assertRaises(ValueError, f.shift, "held")
        configure(f, 2)
        self.assertEqual(f.shift("held")["available"], 1)
        self.assertEqual(f.shift("ready")["available"], 1)
        self.assertRaises(ContextError, configure, f, 1)
        who = Local(*f.paths).seat["identity"]
        for suffix, revision in [("", 3), ("-other", 1)]:
            with self.assertRaises(ContextError) as failure:
                f.store.manage("fixture-host"+suffix, "fixture-manager"+suffix, dict(
                    action="register_member", operation_id="ordinary"+suffix,
                    team_id="legacy-team"+suffix, expected_revision=revision,
                    member_id="plain", name="ordinary", role="Worker", target_host_id="host",
                    target_thread_id=who, authorization_ref="test"))
            self.assertEqual(failure.exception.code, "ROLE_CONFLICT")
        self.assertIsNone(f.store.read("host", who))
        self.assertEqual(f.pool()["members"], [])
        business(f, "ordinary-slot", f.pool()["poolRevision"])
        self.assertEqual(f.pool()["available"], 0)
        self.assertRaises(ContextError, business, f, "extra", f.pool()["poolRevision"])
        f.shift("draining")
        self.assertEqual(f.shift("retired")["available"], 1)
        self.assertEqual(before, [p.read_bytes() for p in (other, f.registry, f.state, f.control)])

    def cut(self, point):
        f = self.f
        key = f.reserve()
        f.local("intent", **key)
        script = """
import sys, os, json
from codex_team_context.research_local import Local, ds
client = Local(*sys.argv[1:4])
save = ds.save
def stop(path, fd, state, validate):
    commit = path == client.db and state.get("receipts")
    if commit and sys.argv[5] == "before":
        os._exit(71)
    save(path, fd, state, validate)
    if commit and sys.argv[5] == "after":
        os._exit(72)
    if path.name.startswith("output-"):
        os._exit(73)
ds.save = stop
client.call("execute", json.loads(sys.argv[4]))
"""
        child = subprocess.run([sys.executable, "-B", "-c", script, *f.paths, json.dumps(key), point],
                               cwd=f.root, timeout=45, env={"PYTHONPATH": str(linked.ROOT / "python/src")})
        self.assertEqual(child.returncode, {"before":71, "after":72, "derived":73}[point])
        self.assertRaises(ValueError, f.local, "execute", **key)
        return key, f.control.with_name("output-" + key["attempt"] + ".json")

    def test_cut_before_commit(self):
        f = self.f
        key, path = self.cut("before")
        self.assertFalse(path.exists())
        self.assertEqual(f.local("collect", **key)["phase"], "unknown")
        put(path, dict(state=key, checksum=ds.digest(key)))
        self.assertRaises(ValueError, f.local, "collect", **key)
        self.assertFalse(f.local("status", **key)["released"])

    def test_cut_after_commit_revoke(self):
        f = self.f
        key, path = self.cut("after")
        self.assertFalse(path.exists())
        f.change("revoke", {})
        put(Path(f.paths[0]), f.config)
        self.assertEqual(f.local("status", **key)["phase"], "received")
        closed = f.local("collect", **key)
        self.assertNotIn("output", closed)
        self.assertNotIn("receipts", closed)
        self.assertEqual(closed["artifact"], ds.digest(json.loads(path.read_bytes())["state"]))
        self.assertEqual(f.local("collect", **key), closed)
        self.assertRaises(ValueError, f.local, "output", **key)
        f.shift("draining")
        f.shift("retired")

    def test_cut_after_export(self):
        f = self.f
        key, path = self.cut("derived")
        self.assertTrue(path.exists())
        self.assertEqual(f.local("status", **key)["phase"], "received")
        closed = f.local("collect", **key)
        self.assertEqual(closed["usage"], 3)
        self.assertEqual(f.local("collect", **key), closed)
        self.assertEqual(Local(*f.paths).account()["used"], 3)
        self.assertRaises(ValueError, f.local, "execute", **key)

    def test_interpreter_reopen(self):
        f = self.f
        initial = f.control.read_bytes()
        key = f.reserve()
        self.assertEqual(key["attempt"], f.local("reserve")["attempt"])
        self.assertRaises(ValueError, f.local, "execute", **key)
        f.local("intent", **key)
        delivered = f.local("execute", **key)
        self.assertRaises(ValueError, f.local, "execute", **key)
        closed = f.local("collect", **key)
        self.assertEqual(closed["artifact"], delivered["digest"])
        self.assertEqual(f.local("collect", **key), closed)
        out = f.local("output", **key)["output"]
        self.assertEqual(out["signal"], f.b1["B1"]["signal"])
        self.assertEqual(out["units"], 3)
        self.assertEqual(f.control.read_bytes(), initial)

    def test_revoke_before_launch(self):
        f = self.f
        key = f.reserve()
        f.local("intent", **key)
        f.change("revoke", {})
        self.assertRaises(ValueError, f.local, "execute", **key)
        put(Path(f.paths[0]), f.config)
        self.assertRaises(ValueError, f.local, "execute", **key)
        self.assertEqual(f.local("cancel", **key)["usage"], 0)
        f.shift("draining")
        f.shift("retired")

    def test_uncertain_consumption(self):
        f = self.f
        key = f.reserve()
        f.local("intent", **key)
        # End the owning interpreter after receiver CAS, before a trusted receipt.
        code = """import sys,os,json
from codex_team_context.research_local import Local
c=Local(*sys.argv[1:4]); c.authorize()
c.prepare(json.loads(sys.argv[4]),True)
os._exit(77)
"""
        p = subprocess.run([sys.executable, "-B", "-c", code, *f.paths, json.dumps(key)],
                           env={"PYTHONPATH": str(linked.ROOT / "python/src")}, cwd=f.root)
        self.assertEqual(p.returncode, 77)
        self.assertEqual(f.local("collect", **key)["phase"], "unknown")
        self.assertRaises(ValueError, f.local, "execute", **key)
        self.assertRaises(ValueError, f.local, "cancel", **key)
        f.shift("draining")
        self.assertRaises(ValueError, f.shift, "retired")
        business(f, "business", f.pool()["poolRevision"])

    def test_scope_and_damage(self):
        f = self.f
        p = Path(f.paths[2])
        approval = json.loads(p.read_bytes())
        for change in (dict(epoch=2), dict(studyAttempt="wrong"), dict(units=1),
                       dict(expires=1), dict(command="false")):
            put(p, dict(approval, **change))
            self.assertRaises(ValueError, f.shift, "held")
        put(p, approval)
        key = f.reserve()
        f.local("intent", **key)
        f.local("execute", **key)
        path = f.control.with_name("output-" + key["attempt"] + ".json")
        path.write_bytes(b"{}")
        self.assertRaises(ValueError, f.local, "collect", **key)
        self.assertFalse(f.local("status", **key)["released"])
        with ds.locked(f.registry, [f.config["registryId"], "legacy-team"]):
            business(f, "business", f.pool()["poolRevision"])
        f.control.with_name("b2.json").write_bytes(b"{}")
        self.assertRaises(ValueError, f.local, "collect", **key)
        business(f, "second", f.pool()["poolRevision"])

    def test_capacity_race(self):
        from concurrent.futures import ThreadPoolExecutor
        from codex_team_context.core import ContextError
        f = self.f
        configure(f, 2)
        business(f, "first", 1)
        def candidate(i):
            try:
                if i:
                    return f.local("held", op="seat", revision=2)
                return business(f, "other", 2)
            except (ValueError, ContextError):
                return None
        with ThreadPoolExecutor(2) as pool:
            self.assertEqual(sum(bool(v) for v in pool.map(candidate, (0,1))), 1)
        self.assertEqual(f.pool()["available"], 0)

    def test_no_legacy_activation(self):
        with linked.Linked() as old:
            old.change("grant", old.grant)
            before = old.registry.read_bytes()
            self.assertRaises(ds.Denied, cap.create_isolated, old.registry, "legacy-team")
            self.assertRaises(ds.Denied, Local, put(old.root/"cfg", old.config), *self.f.paths[1:])
            self.assertEqual(before, old.registry.read_bytes())


    def test_late_reconciliation(self):
        f = self.f
        key = f.reserve()
        f.local("intent", **key)
        f.local("execute", **key)
        f.change("revoke", {})
        put(Path(f.paths[0]), f.config)
        self.assertRaises(ValueError, f.local, "output", **key)
        self.assertRaises(ValueError, f.local, "collect", attempt="other")
        self.assertEqual(f.local("collect", **key)["usage"], 3)
        f.shift("draining")
        f.shift("retired")
        self.assertRaises(ValueError, f.local, "collect", **key)

    def test_binding_floor_and_pool_damage(self):
        from codex_team_context.core import ContextError
        f = self.f
        configure(f, 2)
        permit = Path(f.paths[2])
        data = json.loads(permit.read_bytes())
        put(permit, dict(data, businessFloor=2))
        self.assertRaises(ValueError, f.shift, "held")
        put(permit, data)
        key = f.reserve()
        f.shift("draining")
        self.assertRaises(ValueError, f.local, "intent", **key)
        f.local("cancel", **key)
        f.shift("retired")
        pool = Local(*f.paths).home
        pool.unlink()
        self.assertRaises(ContextError, f.pool)

    def test_unknown_or_forged_receipt(self):
        f = self.f
        key = f.reserve()
        f.local("intent", **key)
        f.local("execute", **key)
        artifact = f.control.with_name("output-" + key["attempt"] + ".json")
        receipt = json.loads(artifact.read_bytes())["state"]
        receipt["output"]["units"] = 9
        put(artifact, dict(state=receipt, checksum=ds.digest(receipt)))
        self.assertRaises(ValueError, f.local, "collect", **key)
        self.assertFalse(f.local("status", **key)["released"])


    def test_real_node_business_while_seat_occupied(self):
        f = self.f
        key = f.reserve()
        who = Local(*f.paths).seat["identity"]
        f.local("intent", **key)
        f.local("execute", **key)
        worker = f.store.read("fixture-host", "fixture-worker")
        f.store.manage("fixture-host", "fixture-manager",
                       dict(action="confirm_ready", operation_id="confirm-worker",
                            member_id="worker", expected_revision=3, team_id="legacy-team",
                            receipt=worker["onboardingReceipt"], evidence_ref="fixture"))
        db = f.store._validated(f.store._store.read())
        projection = f.store._export_from_validated(db, "legacy-team")
        script = """
import {applyRegistryProjection} from './src/registry-projection.mjs';
import {evolve} from './src/runtime.mjs';
import {readFileSync} from 'node:fs';
const {state,projection,who}=JSON.parse(readFileSync(0,'utf8'));
let s=applyRegistryProjection(state,projection,projection.statePath);
const at='2026-10-01T00:00:00.000Z', source={kind:'fixture',ref:'local'},
      caller={hostId:'fixture-host',threadId:'fixture-manager'};
function act(type,params) {
 s=evolve(s,{id:'op'+s.version,actor:'manager',roundId:'r',at,source,type,...params},s.version);
}
act('openRound',{title:'Synthetic'});
for (const type of ['assign','enqueue']) {
 try { act(type,{workerId:who,taskId:'forbidden',title:'x',required:true,caller,
                 assignedAt:type==='assign'?at:null}); throw Error('unexpected'); }
 catch(e) { if(!e.message.includes('Worker not bound')) throw e; }
}
act('assign',{workerId:'worker',taskId:'t',title:'unit',required:true,caller,assignedAt:at});
act('submit',{actor:'worker',taskId:'t',summary:'test'});
act('review',{taskId:'t'});
act('approve',{taskId:'t',summary:'ok',evidence:['test']});
act('closeRound',{});
console.log(s.rounds[0].status,s.tasks[0].status,s.tasks.length);
"""
        with ds.locked(f.registry, [f.config["registryId"], "legacy-team"]):
            out = subprocess.run([linked.NODE, "--input-type=module", "-e", script], cwd=linked.ROOT,
                    input=json.dumps(dict(state=json.loads(f.state.read_bytes()),
                                          projection=projection, who=who)),
                    capture_output=True, text=True)
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertEqual(out.stdout.strip(), "closed approved 1")
        self.assertRaises(ValueError, f.local, "collect", **key)
        f.config["teamRevision"] = 4
        put(Path(f.paths[0]), f.config)
        self.assertRaises(ValueError, f.local, "output", **key)
        self.assertEqual(f.local("collect", **key)["usage"], 3)
        f.shift("draining")
        f.shift("retired")


class SandboxTests(unittest.TestCase):
    @mac_only
    def test_rates_and_caps(self):
        from codex_team_context.research_box import checker
        from codex_team_context.research_front import binary
        with checker() as (proof, execute):
            self.assertIn("alias-write", proof["probes"])
            big = [dict(group="AB"[i%2], ref="r"+str(i), value=(None, 0, 1)[i%3])
                   for i in range(128)]
            for plan in (PLAN, dict(PLAN, direction="B>A")):
                for rows in (ROWS, ROWS[:1], big):
                    output = execute(plan, rows)
                    self.assertEqual(output["signal"], binary(plan, rows)["B1"]["signal"])
            self.assertRaises(ds.Denied, execute, PLAN, big + [ROWS[0]])

    def test_sandbox_unavailable(self):
        from codex_team_context import research_box as box
        with patch.object(box.sys, "platform", "unsupported" if sys.platform == "darwin" else sys.platform):
            with self.assertRaises(ds.Denied), box.checker():
                self.fail("unsupported sandbox")
