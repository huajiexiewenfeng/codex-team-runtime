"""Manager acceptance fixture. No app-server calls, no model or delivery capability."""
import json
import os
import secrets
from pathlib import Path
import stat
import sys
from types import SimpleNamespace
from unittest.mock import patch

from codex_team_context import discovery as ds, research_capacity as capacity
from codex_team_context.discovery_front import Operator, unique
from codex_team_context.research_front import run, binary
from codex_team_context.research_native import Native, check_domain
from codex_team_context.research_native_wire import ALPHA_FLAG
from codex_team_context.research_local import read_file

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "python/tests"))
from test_discovery_front import Linked
from test_research_local import other_team
import test_discovery_front as linked


def put(p, obj):
    with p.open("x") as out:
        os.fchmod(out.fileno(), 0o600)
        json.dump(obj, out)
    return str(p)


def prepare(root, data, *, alpha5=False):
    ds.check(type(alpha5) is bool, "profile")
    ds.fields(data, "plan rows")
    plan, rows = data["plan"], data["rows"]
    binary(plan, rows)
    ds.check(sys.platform == "darwin" and len(rows) <= 64 and
             {r["group"] for r in rows} == {"A", "B"}, "host or sample")
    ds.check(root.is_absolute() and root.resolve() == root, "canonical path")
    root.mkdir(mode=0o700)
    # Only select a persistent fixture directory and a new isolated pool constructor.
    tmp = SimpleNamespace(TemporaryDirectory=lambda: SimpleNamespace(name=str(root)))
    with patch.object(linked, "tempfile", tmp), patch.object(
            linked, "initialize_registry", lambda p: capacity.create_isolated(p, "legacy-team")):
        f = Linked().__enter__()
    f.change("grant", f.grant)
    package = dict(teamId="legacy-team", goalId="G", revision=1, epoch=1, study="rate",
                   approval="mac-alpha5-input" if alpha5 else "synthetic-input", expires=f.grant["expires"], rows=rows)
    args = [put(root / "host", f.config), put(root / "package", package)]
    a = run(*args, "freeze", plan)["attempt"]
    b1 = run(*args, "check", dict(attempt=a))
    run(*args, "decide", dict(attempt=a, verdict="unknown", refs=[rows[0]["ref"]],
                              reason="independent sensitivity required", next="review"))
    put(root / "permission", dict(epoch=1, approval=("mac-alpha5-" if alpha5 else "native-")+a, studyAttempt=a,
                                  expires=package["expires"], units=1+len(rows), businessFloor=1))
    store = Operator(args[0]).store
    f.store = store
    other_team(f)
    view = store.manage("fixture-host", "fixture-manager", dict(team_id="legacy-team", action="pool_status"))
    store.manage("fixture-host", "fixture-manager", dict(team_id="legacy-team", action="configure_pool",
                 operation_id="capacity", expected_revision=3, expected_pool_revision=view["poolRevision"],
                 authorization_ref="synthetic", maxDynamicWorkers=2))
    # Manager-private integrity key, never passed to the subprocess or derived from model data.
    with os.fdopen(os.open(root / "receipt.key", os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), "wb") as key:
        key.write(secrets.token_bytes(32))
        key.flush()
        os.fsync(key.fileno())
    # Freeze only this fresh disposable roster. Pool and accounting use separate files.
    with store._store.locked():
        os.chflags(f.registry, f.registry.stat().st_flags | stat.UF_IMMUTABLE)
    for phase in ("held", "ready"):
        c = Native(root, alpha5=alpha5)
        pool = c.supply(phase, dict(op="native-"+phase, revision=c.pool.view()["poolRevision"]))
    c = Native(root, alpha5=alpha5)
    c.authorize()
    job = c.reserve({})
    intent = c.prepare(dict(attempt=job["attempt"]))
    return dict(attempt=job["attempt"], phase=intent["phase"], available=pool["available"],
                B1=b1["B1"]["signal"], expires=package["expires"], member=job["member"])


def revoke(root, *, alpha5=False):
    ds.private(root, True)
    check_domain(read_file(root / "permission"), alpha5)
    path = root / "host"
    cfg = read_file(path)
    ds.check(cfg["registry"] == str(root / "registry.json"), "fixture")
    result = Operator(str(path)).call("revoke", {})
    # Operator config is private. Subsequent accounting checks the same frozen binding.
    cfg.update(epoch=result["epoch"])
    staged = root / "host.revoked"
    put(staged, cfg)
    os.replace(staged, path)
    return result


if __name__ == "__main__":
    args = sys.argv[1:]
    alpha5 = args[:1] == [ALPHA_FLAG]
    if alpha5:
        args = args[1:]
    ds.check(len(args) == 2 and args[0] in ("prepare", "revoke"), "usage")
    root = Path(args[1])
    if args[0] == "prepare":
        raw = sys.stdin.buffer.read(32769)
        ds.check(len(raw) <= 32768, "size")
        print(json.dumps(prepare(root, json.loads(raw, object_pairs_hook=unique), alpha5=alpha5)))
    else:
        print(json.dumps(revoke(root, alpha5=alpha5)))
