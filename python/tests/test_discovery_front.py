"""Cross-interpreter linked tests. Only the temporary Registry is provisioned."""
import ast
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
import unittest

from codex_team_context import discovery as ds
from codex_team_context.team_registry import TeamRegistry, initialize_registry

ROOT = Path(__file__).resolve().parents[2]
NODE = Path(shutil.which("node")).resolve()


class Linked:
    def __enter__(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name).resolve()
        self.registry = self.root / "registry.json"
        self.state = self.root / ".team/state.json"
        self.state.parent.mkdir()
        tree = ast.parse(Path(__file__).with_name("test_registry_cutover.py").read_text())
        subset = [n for n in tree.body if isinstance(n, ast.FunctionDef)
                  and n.name in ("legacy_bytes", "adoption_request")]
        ns = dict(ROOT=ROOT, NODE=NODE, json=json, hashlib=hashlib, subprocess=subprocess, Path=Path)
        exec(compile(ast.Module(body=subset, type_ignores=[]), "fixture", "exec"), ns)
        raw = ns["legacy_bytes"]()
        self.state.write_bytes(raw)
        initialize_registry(self.registry)
        store = TeamRegistry(registry_path=self.registry, node_executable=NODE, runtime_root=ROOT)
        manager = ("fixture-host", "fixture-manager")
        store.manage(*manager, ns["adoption_request"](self.state, raw))
        self.config = dict(registry=str(self.registry), statePath=str(self.state),
                           node=str(NODE), runtimeRoot=str(ROOT), teamId="legacy-team",
                           managerTurn="manager-turn", liaisonTurn="liaison-turn", proof="verified", epoch=0)
        for role in ("manager", "liaison"):
            cap = store.read("fixture-host", "fixture-" + role)
            self.config[role] = dict(memberId=role, **cap["member"]["binding"])
            self.config["registryId"] = cap["registryId"]
            result = store.manage(*manager, dict(action="confirm_ready", operation_id="ready-"+role,
                                  team_id="legacy-team", expected_revision=cap["team"]["revision"],
                                  member_id=role, receipt=cap["onboardingReceipt"], evidence_ref="fixture"))
            self.config["teamRevision"] = result["teamRevision"]
        now = int(time.time())
        self.grant = dict(goal=dict(id="G", intent="less rework", metric="rate", floor="quality",
                                    stop="on request"), revision=1, expires=now+600, due=now+300,
                          review=True, confirmation="confirm-1")
        self.control = self.root / "registry.json.discovery" / ds.digest(
            [cap["registryId"], "legacy-team"]) / "control.json"
        return self

    def __exit__(self, *args):
        self.tmp.cleanup()

    def call(self, method, request):
        config = self.root / "operator.json"
        config.write_text(json.dumps(self.config))
        config.chmod(0o600)
        out = subprocess.run([sys.executable, "-B", "-m", "codex_team_context.discovery_front",
                              str(config), method], cwd=self.root, input=json.dumps(request),
                             capture_output=True, text=True, timeout=30,
                             env={"PYTHONPATH": str(ROOT / "python/src")})
        if out.returncode == 2:
            raise ValueError(out.stdout)
        if out.returncode:
            raise AssertionError(out.stderr)
        return json.loads(out.stdout)

    def change(self, method, request):
        result = self.call(method, request)
        self.config["epoch"] = result["epoch"]
        return result

    def claim(self, op):
        env = self.call("read", {})["pending"]
        return self.call("record", dict(action="claim", op=op, revision=1, envelope=env))


def holder(run):
    return {k: run[k] for k in ("runId", "generation", "token")}


def finish(run, op):
    return dict(action="finish", revision=1, op=op, decision="unknown", evidence=["ref"],
                next="new", remaining="none", **holder(run))


class FrontTests(unittest.TestCase):
    def setUp(self):
        fixture = Linked()
        self.f = fixture.__enter__()
        self.addCleanup(fixture.__exit__)
        self.before = self.snapshot()

    def snapshot(self):
        return [p.read_bytes() for p in (self.f.registry, self.f.state)]

    def tearDown(self):
        self.assertEqual(self.before, self.snapshot())

    def enable(self):
        f = self.f
        f.change("grant", f.grant)
        f.call("record", finish(f.claim("base"), "done"))

    def interrupt(self, fault):
        f = self.f
        config = f.root / "fault.json"
        config.write_text(json.dumps(f.config))
        config.chmod(0o600)
        program = """
from codex_team_context import discovery_front as front
from pathlib import Path
import sys, os
original = front.ds.save
def interrupted(*args):
    if fault_mode == "config":
        Path(sys.argv[1]).write_text("{}")
    else:
        original(*args)
        os._exit(23)
    original(*args)
fault_mode = sys.argv.pop()
front.ds.save = interrupted
raise SystemExit(front.main())
"""
        return subprocess.run([sys.executable, "-B", "-c", program, str(config), "grant", fault],
                              cwd=f.root, input=json.dumps(f.grant), text=True, capture_output=True,
                              timeout=30, env={"PYTHONPATH": str(ROOT / "python/src")})

    def test_retry_after_snapshot_change(self):
        f = self.f
        out = self.interrupt("config")
        self.assertEqual(out.returncode, 2, out.stderr)
        self.assertEqual(json.loads(out.stdout)["error"], "snapshot changed")
        self.assertFalse(f.control.parent.exists())
        self.assertEqual(f.change("grant", f.grant)["epoch"], 1)
        self.assertEqual(len(json.loads(f.control.read_bytes())["state"]["audit"]), 1)

    def test_retry_after_exit(self):
        f = self.f
        out = self.interrupt("exit")
        self.assertEqual(out.returncode, 23, out.stderr)
        self.assertFalse(f.control.parent.exists())
        self.assertRaises(ValueError, f.call, "grant", dict(f.grant, expires=1))
        f.config["epoch"] = 1
        self.assertRaises(ValueError, f.call, "history", {})
        f.config["epoch"] = 0
        f.change("grant", f.grant)
        self.assertEqual(f.call("history", {})["status"], "active")

    def test_exclusive_initial_race(self):
        f = self.f
        cfg = f.root / "shared.json"
        cfg.write_text(json.dumps(f.config))
        cfg.chmod(0o600)
        args = [sys.executable, "-B", "-m", "codex_team_context.discovery_front", str(cfg), "grant"]
        children = [subprocess.Popen(args, cwd=f.root, text=True, stdin=subprocess.PIPE,
                                     stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                     env={"PYTHONPATH": str(ROOT / "python/src")}) for _ in range(3)]
        for child in children:
            child.stdin.write(json.dumps(f.grant))
            child.stdin.close()
            child.stdin = None
        for child in children:
            child.communicate(timeout=30)
        self.assertEqual(sorted(c.returncode for c in children), [0, 2, 2])
        self.assertEqual(len(json.loads(f.control.read_bytes())["state"]["audit"]), 1)
        f.config["epoch"] = 1
        f.change("revoke", {})
        saved = f.control.read_bytes()
        f.config["epoch"] = 0
        self.assertRaises(ValueError, f.call, "grant", f.grant)
        self.assertEqual(f.control.read_bytes(), saved)

    def test_exclusive_rename_rejects_empty_destination_at_publish(self):
        from codex_team_context.discovery_front import publish_exclusive
        root = self.f.root
        stage, target = root / "stage", root / "target"
        stage.mkdir(mode=0o700)
        target.mkdir(mode=0o700)
        (stage / "control.json").write_bytes(b"test")
        original = target.stat().st_ino
        fd = os.open(root, os.O_RDONLY | os.O_DIRECTORY)
        try:
            self.assertRaises(ds.Denied, publish_exclusive, fd, stage.name, target.name)
        finally:
            os.close(fd)
        self.assertEqual(target.stat().st_ino, original)
        self.assertFalse(list(target.iterdir()))
        self.assertTrue((stage / "control.json").exists())

    def test_never_replace_unknown_directory(self):
        f = self.f
        f.control.parent.mkdir(mode=0o700, parents=True)
        f.control.parent.parent.chmod(0o700)
        inode = f.control.parent.stat().st_ino
        for name in (None, "unknown", "control.json"):
            if name:
                (f.control.parent / name).write_bytes(b"invalid")
            before = {p.name: p.read_bytes() for p in f.control.parent.iterdir()}
            self.assertRaises(ValueError, f.call, "grant", f.grant)
            self.assertEqual(f.control.parent.stat().st_ino, inode)
            self.assertEqual(before, {p.name: p.read_bytes() for p in f.control.parent.iterdir()})

    def test_cross_process(self):
        self.enable()
        f = self.f
        self.assertEqual(f.call("read", {})["status"], "quiet")
        item = dict(id="one", category="example")
        self.assertEqual(f.call("append", item), f.call("append", item))
        self.assertRaises(ValueError, f.call, "append", dict(item, category="other"))
        run = f.claim("check")
        self.assertEqual(f.call("read", dict(view="material", **holder(run))), {"category": "example"})
        request = finish(run, "result")
        f.config.update(liaisonTurn="reply-turn", proof="reply-evidence")
        result = f.call("record", request)
        saved = f.control.read_bytes()
        self.assertEqual(result, f.call("record", request))
        self.assertEqual(result, f.call("history", {})["last"])
        self.assertEqual(f.call("read", {})["completed"], 1)
        self.assertEqual(f.control.read_bytes(), saved)
        self.assertFalse(run["token"].encode() in saved)
        self.assertEqual(json.loads(saved)["state"]["audit"][-1]["liaisonTurn"], "reply-turn")
        f.change("pause", {})
        f.change("renew", dict(f.grant, confirmation="new"))
        self.assertEqual(f.call("read", {})["status"], "quiet")
        self.assertRaises(ValueError, f.call, "record", request)
        self.assertRaises(ValueError, f.call, "record", dict(action="claim", op="old-ticket",
                          revision=1, envelope=run["envelope"]))

    def test_handoff(self):
        self.enable()
        f = self.f
        f.call("append", dict(id="change", category="sample"))
        old = f.claim("fact")
        f.change("pause", {})
        self.assertRaises(ValueError, f.call, "read", {})
        self.assertEqual(f.call("history", {})["status"], "paused")
        self.assertRaises(ValueError, f.call, "renew", dict(f.grant, confirmation="fresh"))
        new = dict(f.grant, confirmation="fresh", handoff=old["runId"])
        f.change("renew", new)
        self.assertRaises(ValueError, f.call, "record", finish(old, "late"))
        self.assertRaises(ValueError, f.call, "read", dict(view="material", **holder(old)))
        current = f.call("read", {})["current"]
        self.assertEqual(old["runId"], current["runId"])
        self.assertEqual(old["envelope"]["key"], current["envelope"]["key"])
        renewed = f.call("record", dict(action="resume", op="recover", revision=1,
                         runId=current["runId"], generation=current["generation"]))
        duplicate = f.call("record", dict(action="resume", op="recover", revision=1,
                           runId=current["runId"], generation=current["generation"]))
        self.assertNotIn("token", duplicate)
        self.assertFalse(renewed["token"].encode() in f.control.read_bytes())
        f.call("record", finish(renewed, "final"))
        self.assertEqual(f.call("history", {})["completed"], 1)

    def test_authorization_scope(self):
        self.enable()
        f = self.f
        saved = f.control.read_bytes()
        for change in (dict(review=False), dict(revision=2), dict(expires=1), dict(due=1),
                       dict(goal=dict(f.grant["goal"], metric="different"))):
            self.assertRaises(ValueError, f.call, "renew", dict(f.grant, confirmation="other", **change))
        self.assertEqual(saved, f.control.read_bytes())
        with ds.locked(f.registry, [f.config["registryId"], "legacy-team"]):
            self.assertRaises(ValueError, f.call, "append", dict(id="one", category="example"))
        self.assertEqual(saved, f.control.read_bytes())

    def test_revoked(self):
        self.enable()
        f = self.f
        f.change("revoke", {})
        self.assertEqual(f.call("history", {})["status"], "revoked")
        self.assertRaises(ValueError, f.call, "append", dict(id="a", category="b"))
        self.assertRaises(ValueError, f.call, "renew", dict(f.grant, confirmation="fresh"))
        self.assertRaises(ValueError, f.call, "regrant", f.grant)
        f.change("regrant", dict(f.grant, confirmation="fresh"))
        self.assertEqual(f.call("read", {})["status"], "quiet")
        f.config["epoch"] = 1
        self.assertRaises(ValueError, f.call, "read", {})

    def test_default_closed(self):
        f = self.f
        f.principal = ("fixture-host", "fixture-liaison")
        self.assertRaises(ds.Denied, ds.identity, f)
        self.assertRaises(ds.Denied, ds.read, f.config)
        self.assertRaises(ValueError, f.call, "grant", dict(f.grant, expires=1))
        self.assertFalse(f.control.exists())
        self.enable()
        saved = f.control.read_bytes()
        for method, req in (("read", {"registry": str(f.registry)}),
                            ("record", dict(action="activate", op="x", revision=1)),
                            ("record", dict(action="grant", **f.grant)),
                            ("append", dict(id="e", category="x", path="p"))):
            self.assertRaises(ValueError, f.call, method, req)
        self.assertEqual(f.control.read_bytes(), saved)

    def test_invalid_binding_and_link(self):
        f = self.f
        original = f.config.copy()
        alias = f.root / "alias"
        alias.symlink_to(f.registry)
        for key, bad in (("registry", str(alias)), ("registryId", "wrong"), ("teamId", "other"),
                         ("teamRevision", 1), ("statePath", str(f.registry)),
                         ("runtimeRoot", str(f.root)), ("proof", ""),
                         ("liaison", dict(f.config["liaison"], revision=2)),
                         ("manager", f.config["liaison"])):
            f.config = dict(original, **{key: bad})
            self.assertRaises(ValueError, f.call, "grant", f.grant)
            self.assertFalse(f.control.exists())
        f.config = original
        self.enable()
        # Deliberately corrupt a synthetic state, then restore only the test file.
        try:
            state = json.loads(self.before[1])
            state["session"]["invitation"]["confirmedAt"] = None
            f.state.write_text(json.dumps(state))
            self.assertRaises(ValueError, f.call, "read", {})
        finally:
            f.state.write_bytes(self.before[1])
        f.control.write_bytes(b"{}")
        self.assertRaises(ValueError, f.call, "read", {})
