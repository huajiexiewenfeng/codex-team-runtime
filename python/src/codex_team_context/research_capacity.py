"""New, isolated Registry domains only. Never convert an existing Registry."""
import json
import os
from pathlib import Path
import tempfile

from .core import ContextError
from .discovery import check, digest, ident, private
from .dynamic_pool import Pool, _digest
from .team_registry import initialize_registry


def reject_business(*parts):
    if any(str(part).startswith("local-b2-") for part in parts):
        raise ContextError("ROLE_CONFLICT", "Reserved executor namespace")


def validate_domain(value, path):
    try:
        stamp = value["researchPool"]
        if stamp != dict(format="local-b2-v1", team=ident(stamp["team"]),
                         scope=digest([str(path), value["registryId"], stamp["team"]])):
            raise ValueError()
        for team in value["teams"]:
            for m in team["members"]:
                reject_business(m["id"], m["binding"]["hostId"], m["binding"]["threadId"])
    except Exception as exc:
        raise ContextError("REGISTRY_CORRUPT", "Invalid isolated domain") from exc


def create_isolated(path, team_id):
    """Publish new private files with exclusive links, pool first, Registry last."""
    path = Path(path)
    private(path.parent, True)
    ident(team_id)
    check(not os.path.lexists(path), "no upgrades")
    pool = Path(f"{path}.pool-{_digest(team_id)[:24]}.json")
    with tempfile.TemporaryDirectory(dir=path.parent) as tmp:
        draft = Path(tmp) / "registry"
        initialize_registry(draft)
        data = json.loads(draft.read_bytes())
        data["researchPool"] = dict(format="local-b2-v1", team=team_id,
                                    scope=digest([str(path), data["registryId"], team_id]))
        scope = dict(version=2, registryId=data["registryId"], teamId=team_id)
        checksum = _digest(json.dumps([scope, []], sort_keys=True, separators=(",", ":")))
        for name, dest, obj in (("capacity", pool, dict(scope, checksum=checksum, events=[])),
                                ("registry", path, data)):
            file = Path(tmp) / name
            with file.open("w") as out:
                os.fchmod(out.fileno(), 0o600)
                json.dump(obj, out)
                out.flush()
                os.fsync(out.fileno())
            os.link(file, dest)
            file.unlink()


def apply_event(pool, event):
    r = event["request"]
    prior = pool.research
    phase = r["phase"]
    expected = {None: ("held",), "held": ("ready", "draining"), "ready": ("draining",),
                "draining": ("retired",), "retired": ("held",)}
    if (set(event) != {"request"} or set(r) != {"action", "phase", "operation_id", "binding",
            "poolRevision", "teamRevision", "floor", "approval"} or
            r["operation_id"] in pool.events or r["poolRevision"] != len(pool.events)
            or not 1 <= r["teamRevision"] <= pool.team["revision"]
            or phase not in expected[prior["phase"] if prior else None]
            or type(r["floor"]) is not int or r["floor"] < 1):
        raise ValueError("seat history")
    if phase == "held":
        generation = prior["generation"]+1 if prior else 1
        identity = "local-b2-" + digest([pool.scope, generation, r["binding"]])
        pool.research = dict(generation=generation, identity=identity, binding=r["binding"],
                             floor=r["floor"], approval=r["approval"], phase=phase)
    else:
        if any(prior[k] != r[k] for k in ("binding", "floor", "approval")):
            raise ValueError("seat changed")
        prior["phase"] = phase
    pool.events[r["operation_id"]] = event


def load(operator):
    store = operator.store
    data = store._validated(store._store.read())
    check(data.get("researchPool", {}).get("team") == operator.target[1], "isolated domain required")
    return Pool(operator.registry, data, store._team(data, operator.target[1]))


def transition(operator, phase, op, revision, binding, floor, approval, validate):
    """Called only by trusted controller. No Node, execution or study lock in this section."""
    with operator.store._store.locked():
        pool = load(operator)
        view = pool.view()
        check(type(revision) is int and revision >= 0, "revision")
        req = dict(action="research_transition", phase=phase, operation_id=ident(op),
                   poolRevision=revision, teamRevision=view["teamRevision"],
                   binding=binding, floor=floor, approval=approval)
        if op in pool.events:
            check(pool.events[op] == {"request": req}, "operation conflict")
            return pool.view()
        check(op not in pool.operations and revision == view["poolRevision"], "revision conflict")
        if phase == "held":
            # Already reserved business work counts towards its guaranteed minimum.
            used = view["size"] + view["reserved"]
            check(type(floor) is int and 1 <= floor and
                  max(used, floor) + 1 <= pool.limit, "business floor")
        try:
            pool._apply({"request": req})
        except ValueError as exc:
            raise ContextError("POOL_CONFLICT", "Invalid seat transition") from exc
        events = list(pool.events.values())
        validate()
        pool.store._replace(dict(pool.scope, events=events, checksum=pool._checksum(events)))
        return pool.view()
