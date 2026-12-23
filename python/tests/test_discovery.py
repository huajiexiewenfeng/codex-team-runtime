"""Only synthetic Registry data. No live MCP or queue."""
import json
import os
import subprocess
import sys
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

from codex_team_context import discovery as ds
from codex_team_context.team_registry import TeamRegistry

EXAMPLES = Path(__file__).resolve().parents[2] / "examples"
sys.path.insert(0, str(EXAMPLES))
try:
    from discovery_demo import Fixture, start, holder, finish
finally:
    sys.path.pop(0)


class Checks(unittest.TestCase):
    def setUp(self):
        fixture = Fixture()
        self.f = fixture.__enter__()
        self.addCleanup(fixture.__exit__)
        self.d = self.f.api()
        self.original = self.f.registry.read_bytes()
        start(self.d)

    def tearDown(self):
        self.assertEqual(self.original, self.f.registry.read_bytes())

    def claim(self):
        self.f.add("a")
        self.req = dict(action="claim", op="first", revision=1, envelope=self.d.read({})["pending"])
        return self.d.record(self.req)

    def test_no_host_and_field_limits(self):
        for fn in (ds.read, ds.record, self.d.read, self.d.record):
            for req in ({"role": "Liaison"}, {"path": ".."}, {"team": "other"}, {"confirmed": True}):
                self.assertRaises(ds.Denied, fn, req)
        self.f.principal = ("local", "manager")
        self.assertRaises(ds.Denied, self.d.read, {})

    def test_quiet_and_gap(self):
        before = self.f.control.read_bytes()
        for kind in (None, "summary", "self"):
            if kind:
                self.f.add(kind, kind)
            self.assertEqual("quiet", self.d.read({})["status"])
        self.assertEqual(self.f.control.read_bytes(), before)
        r = self.claim()
        self.f.add("a")
        self.f.add("b")
        self.assertEqual(3, self.d.record(finish(r))["envelope"]["end"])
        self.assertEqual(5, self.d.read({})["pending"]["fact"])
        self.f.entries[3]["seq"] = 7
        self.assertRaises(ds.Denied, self.d.read, {})

    def test_source_bounds(self):
        r = self.claim()
        req = dict(view="material", **holder(r))
        self.assertEqual(self.d.read(req), {"category": "sample"})
        self.f.data[0]["extra"] = "hidden"
        self.assertRaises(ds.Denied, self.d.read, req)
        self.f.entries[0]["team"] = "other"
        self.assertRaises(ds.Denied, self.d.read, req)
        self.f.entries.clear()
        self.assertRaises(ds.Denied, self.d.record, finish(r))

    def test_finish_checks_actual_material(self):
        r = self.claim()
        request = dict(finish(r, "f"), decision="continue", evidence=["unchecked"])
        saved = self.f.control.read_bytes()
        valid = self.f.data.pop()
        self.assertRaises(ds.Denied, self.d.record, request)
        for bad in (None, {}, [], {"category": 1}, {"category": True},
                    dict(valid, extra="private"), {"category": "mismatch"}):
            self.f.data[:] = [bad]
            self.assertRaises(ds.Denied, self.d.read, dict(view="material", **holder(r)))
            self.assertRaises(ds.Denied, self.d.record, request)
            self.assertEqual(self.f.control.read_bytes(), saved)
        self.f.data[:] = [valid]
        self.d.read(dict(view="material", **holder(r)))
        self.f.data[0] = {"category": "changed"}
        self.assertRaises(ds.Denied, self.d.record, request)
        self.assertEqual(self.f.control.read_bytes(), saved)
        self.f.data[0] = valid
        self.f.add("later")
        result = self.f.api().record(request)
        self.assertEqual(result["materialSha256"], ds.digest(valid))
        self.assertEqual(self.d.read({})["completed"], 1)
        reads = self.f.reads
        self.f.data.clear()
        self.assertEqual(self.f.api().record(request), result)
        self.assertEqual(self.f.reads, reads)

    def test_material_revocation(self):
        r = self.claim()
        saved = self.f.control.read_bytes()

        def change(seq):
            self.f.grant["status"] = "paused"
            return self.f.data[seq-1]

        with patch.object(self.f, "material", change):
            self.assertRaises(ds.Denied, self.d.record, finish(r))
        self.assertEqual(self.f.control.read_bytes(), saved)

        def revoke_before_read():
            self.f.grant["status"] = "revoked"
            return self.f.index_original()

        self.f.grant["status"] = "active"
        self.f.index_original = self.f.index
        with patch.object(self.f, "index", revoke_before_read):
            self.assertRaises(ds.Denied, self.d.record, finish(r))
        self.assertEqual(self.f.control.read_bytes(), saved)
        self.assertEqual(self.f.reads, 0)

    def test_empty_checks_do_not_fetch(self):
        self.assertEqual(self.f.reads, 0)
        self.f.now = 50
        p = self.d.read({})["pending"]
        r = self.d.record(dict(action="claim", op="review", revision=1, envelope=p))
        self.assertEqual(self.d.read(dict(view="material", **holder(r))), {})
        self.assertIsNone(self.d.record(finish(r))["materialSha256"])
        self.assertEqual(self.f.reads, 0)

    def test_duplicate_and_conflict(self):
        r = self.claim()
        again = self.d.record(self.req)
        self.assertEqual(again["runId"], r["runId"])
        self.assertNotIn("token", again)
        self.assertFalse(r["token"].encode() in self.f.control.read_bytes())
        for k, v in [("target", "x"), ("attempt", ""), ("attempt", "new"),
                     ("fingerprint", "x"), ("end", True), ("key", "x")]:
            bad = dict(self.req, op="conflict", envelope=dict(self.req["envelope"], **{k: v}))
            self.assertRaises(ds.Denied, self.d.record, bad)
        result = self.d.record(finish(r))
        self.assertEqual(result, self.d.record(self.req))
        self.assertEqual(result, self.d.record(finish(r)))
        self.assertRaises(ds.Denied, self.d.record, dict(finish(r), decision="stop"))
        self.f.add("a", category="different")
        self.assertRaises(ds.Denied, self.d.read, {})

    def test_revocation(self):
        r = self.claim()
        initial = self.f.control.read_bytes()
        for key, value in (("status", "paused"), ("status", "revoked"), ("expires", 10),
                           ("epoch", 2), ("review", False), ("target", []), ("evidence", "")):
            with patch.dict(self.f.grant, {key: value}):
                for fn, arg in [(self.d.read, dict(view="material", **holder(r))),
                                (self.d.record, finish(r)), (self.d.record, self.req)]:
                    self.assertRaises(ds.Denied, fn, arg)
        self.f.target[5] += 1
        self.assertRaises(ds.Denied, self.d.record, finish(r))
        self.assertEqual(initial, self.f.control.read_bytes())
        self.assertEqual(self.f.reads, 0)

    def test_revision(self):
        r = self.claim()
        old = self.f.grant.copy()
        self.f.grant.update(revision=2, epoch=2, goal=dict(old["goal"], metric="new"))
        self.d.record(dict(action="activate", op="change", revision=2))
        self.assertRaises(ds.Denied, self.d.record, finish(r))
        self.assertEqual(old["goal"], self.d.read(dict(view="history", revision=1))["goal"])
        self.f.grant = old
        self.assertRaises(ds.Denied, self.d.record, self.req)

    def test_due(self):
        self.f.now = 50
        self.f.complete = False
        self.assertRaisesRegex(ds.Denied, "unknown", self.d.read, {})
        self.f.complete = True
        p = self.d.read({})["pending"]
        self.assertEqual(p["reason"], "review")
        r = self.d.record(dict(action="claim", op="due", revision=1, envelope=p))
        self.d.record(finish(r))
        self.assertEqual(self.f.api().read({})["status"], "quiet")
        self.f.now = 100
        self.assertRaisesRegex(ds.Denied, "expired", self.d.read, {})
        with Fixture() as f:
            f.grant["review"] = False
            start(f.api())
            f.now = 50
            self.assertEqual(f.api().read({})["status"], "due-unapproved")

    def test_alias_and_corruption(self):
        f = self.f
        old = f.control.with_name("old")
        f.control.rename(old)
        self.assertRaises(ds.Denied, self.d.read, {})
        f.control.symlink_to(old)
        self.assertRaises(ds.Denied, self.d.read, {})
        f.control.unlink()
        os.link(old, f.control)
        self.assertRaises(ds.Denied, self.d.read, {})
        f.control.unlink()
        f.control.write_bytes(b"{")
        f.control.chmod(0o600)
        self.assertRaises(ds.Denied, self.d.read, {})
        self.assertEqual(TeamRegistry(registry_path=f.registry).read(*f.principal)["status"], "active")

    def test_race(self):
        self.f.add("a")
        req = dict(action="claim", op="one", revision=1, envelope=self.d.read({})["pending"])

        def race(request):
            try:
                return self.f.api().record(request)
            except ds.Denied:
                return {}

        with ThreadPoolExecutor(6) as pool:
            results = list(pool.map(race, [req] * 10))
            self.assertEqual(sum("token" in x for x in results), 1)
            r = next(x for x in results if "token" in x)
            resume = dict(action="resume", op="two", revision=1, runId=r["runId"], generation=1)
            self.f.takeover = False
            self.assertRaises(ds.Denied, self.d.record, resume)
            self.f.takeover = True
            renewed = list(pool.map(race, [dict(resume, op=str(i)) for i in range(6)]))
        self.assertEqual(sum("token" in x for x in renewed), 1)
        self.assertRaises(ds.Denied, self.d.record, finish(r))
        self.assertEqual(self.f.reads, 0)
        winner = next(x for x in renewed if "token" in x)
        self.f.data[0]["category"] = "wrong"
        self.assertRaises(ds.Denied, self.d.record, finish(winner))
        self.assertEqual(self.d.read({})["completed"], 0)
        self.f.data[0]["category"] = "sample"
        self.d.record(finish(winner))
        self.assertEqual(self.f.reads, 2)

    def test_crash(self):
        # Each probe starts a new interpreter with just the synthetic host snapshot.
        self.f.add("offline")
        snapshot = {k: v for k, v in vars(self.f).items() if k not in ("control", "tmp", "registry")}
        snapshot["registry"] = str(self.f.registry)

        def child(cmd, expected=0):
            script = """from discovery_demo import *
import os, json, sys
f=Fixture()
vars(f).update(json.load(sys.stdin))
d=f.api()
""" + cmd
            out = subprocess.run([sys.executable, "-B", "-c", script], cwd=EXAMPLES,
                                 input=json.dumps(snapshot), text=True, capture_output=True,
                                 env={"PYTHONPATH": str(EXAMPLES.parent / "python/src")})
            self.assertEqual(expected, out.returncode, out.stderr)
            return json.loads(out.stdout) if out.stdout else None

        def twice():
            cmd = "print(json.dumps(d.read({})))"
            a = child(cmd)
            self.assertEqual(a, child(cmd))
            return a

        env = twice()["pending"]
        claim = dict(action="claim", op="new", revision=1, envelope=env)
        child("d.record(%r); os._exit(7)" % claim, 7)
        run = twice()["current"]
        self.assertEqual(run["envelope"], env)
        r = child("print(json.dumps(d.record(dict(action='resume',op='retry',revision=1,"
                  "runId=%r,generation=1))))" % run["runId"])
        self.assertEqual(run["runId"], r["runId"])
        child("os.replace=lambda *args: os._exit(8)\nd.record(%r)" % finish(r), 8)
        self.assertEqual(twice()["completed"], 0)
        child("d.record(%r); os._exit(9)" % finish(r), 9)
        self.assertEqual(twice()["completed"], 1)
        self.assertEqual(self.d.record(claim)["status"], "completed")
        state = json.loads(self.f.control.read_bytes())["state"]
        self.assertEqual(len(state["epochs"][0]["results"]), 2)

    def test_late_revocation_and_rollback(self):
        r = self.claim()
        before = self.f.control.read_bytes()
        fsync = os.fsync

        def revoke(fd):
            fsync(fd)
            self.f.grant["status"] = "revoked"

        with patch.object(os, "fsync", revoke):
            self.assertRaisesRegex(ds.Denied, "revoked", self.d.record, finish(r))
        self.assertEqual(before, self.f.control.read_bytes())
        self.assertEqual(self.d.read(dict(view="history", revision=1))["last"]["envelope"]["reason"],
                         "baseline")
        self.f.grant["status"] = "active"
        self.f.add("item")
        self.f.entries[-1]["revision"] = 3
        self.f.add("item")
        self.assertRaisesRegex(ds.Denied, "rollback", self.d.record, finish(r))

    def test_stop_and_wrong_namespace(self):
        r = self.claim()
        self.d.record(dict(finish(r), decision="stop"))
        self.f.add("later")
        self.assertEqual(self.d.read({})["status"], "stopped")
        with Fixture() as other:
            other.control.write_bytes(self.f.control.read_bytes())
            self.assertRaises(ds.Denied, other.api().read, {})
            with patch.object(self.f, "registry", other.registry):
                self.assertRaises(ds.Denied, self.d.read, {})

    def test_lock_independent(self):
        with ds.locked(self.f.registry, self.f.target):
            self.assertRaises(ds.Denied, self.d.read, {})
            self.assertEqual(TeamRegistry(registry_path=self.f.registry).read(*self.f.principal)
                             ["status"], "active")

    def test_no_ordinary_import(self):
        subprocess.run([sys.executable, "-B", "-c",
                        "import sys, codex_team_context.team_registry;"
                        "assert 'codex_team_context.discovery' not in sys.modules"], check=True)
