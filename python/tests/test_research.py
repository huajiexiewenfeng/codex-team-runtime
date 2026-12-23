"""Synthetic front integration, no real service or user input."""
import json
import os
from pathlib import Path
import subprocess
import sys
import unittest

from codex_team_context import discovery as ds
from codex_team_context.research_front import binary

sys.path.insert(0, str(Path(__file__).parent))
try:
    from test_discovery_front import Linked, ROOT
finally:
    sys.path.pop(0)


PLAN = dict(template="binary-rate-v1", question="rate difference?", hypothesis="A higher",
            alternative="selection", falsifier="gap below threshold", baseline="observe",
            direction="A>B", minKnown=1, minGapBps=5000)
ROWS = [dict(ref="r"+str(i), group=g, value=v)
        for i, (g, v) in enumerate([("A", 1), ("B", 0), ("B", None)])]


class Rates(unittest.TestCase):
    def test_bounds(self):
        self.assertEqual(binary(PLAN, ROWS)["B1"]["signal"], "supports")
        self.assertEqual(binary(dict(PLAN, minGapBps=5001), ROWS)["B1"]["signal"], "unknown")
        self.assertEqual(binary(dict(PLAN, direction="B>A"), ROWS)["B1"]["signal"], "against")
        self.assertEqual(binary(dict(PLAN, minKnown=2), ROWS)["B1"]["signal"], "unknown")
        self.assertEqual(binary(PLAN, ROWS[:1])["B0"]["B"]["rate"], None)
        self.assertEqual(binary(PLAN, ROWS[-1:])["B1"]["signal"], "unknown")

    def test_strict(self):
        for bad in (ROWS*2, [], [dict(ROWS[0], value=True)], [dict(ROWS[0], path="x")]):
            self.assertRaises(ds.Denied, binary, PLAN, bad)
        for bad in (dict(PLAN, minGapBps=0), dict(PLAN, minKnown=True), dict(PLAN, code="x")):
            self.assertRaises(ds.Denied, binary, bad, ROWS)


class Study(unittest.TestCase):
    def setUp(self):
        fixture = Linked()
        self.f = f = fixture.__enter__()
        self.addCleanup(fixture.__exit__)
        f.change("grant", f.grant)
        self.package = dict(teamId="legacy-team", goalId="G", revision=1, epoch=1,
                            approval="confirmed", expires=f.grant["expires"], study="X", rows=ROWS)
        self.ledger = f.control.with_name("research-v1.json")

    def call(self, action, request):
        f = self.f
        paths = [f.root / "cfg", f.root / "pkg"]
        for p, obj in zip(paths, [f.config, self.package]):
            p.write_text(json.dumps(obj))
            p.chmod(0o600)
        result = subprocess.run([sys.executable, "-B", "-m", "codex_team_context.research_front",
                                 *paths, action], cwd=f.root, input=json.dumps(request),
                                capture_output=True, text=True, timeout=30,
                                env={"PYTHONPATH": str(ROOT / "python/src")})
        if result.returncode == 2:
            raise ValueError(result.stdout)
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(result.stdout)

    def test_complete(self):
        f = self.f
        baseline = [p.read_bytes() for p in (f.control, f.registry, f.state)]
        record = self.call("freeze", PLAN)
        self.assertEqual(self.call("freeze", PLAN), record)
        key = dict(attempt=record["attempt"])
        choice = dict(**key, verdict="unknown", refs=["r1"], reason="small", next="repeat")
        self.assertRaises(ValueError, self.call, "decide", choice)
        result = self.call("check", key)
        self.assertEqual(result["B1"]["signal"], "supports")
        self.assertEqual(result["B2"], "not-run")
        self.assertEqual(result, self.call("check", key))
        self.assertRaises(ValueError, self.call, "decide", dict(choice, refs=["absent"]))
        f.config.update(proof="new-reply", liaisonTurn="reply")
        decided = self.call("decide", choice)
        self.assertEqual(decided["decision"], choice)
        self.assertEqual(decided["decided"]["proof"], "new-reply")
        before = self.ledger.read_bytes()
        self.assertEqual(self.call("read", {}), decided)
        self.assertRaises(ValueError, self.call, "decide", dict(choice, verdict="accept"))
        self.assertEqual(before, self.ledger.read_bytes())
        self.assertEqual(baseline, [p.read_bytes() for p in (f.control, f.registry, f.state)])

    def test_limits(self):
        for action in ("assign", "send", "research", "reserve", "grant"):
            self.assertRaises(ValueError, self.call, action, {})
        for key, bad in (("teamId", "other"), ("epoch", 2), ("expires", 1), ("goalId", "other")):
            value = self.package[key]
            self.package[key] = bad
            self.assertRaises(ValueError, self.call, "freeze", PLAN)
            self.package[key] = value
        self.assertFalse(self.ledger.exists())
        r = self.call("freeze", PLAN)
        before = self.ledger.read_bytes()
        self.assertRaises(ValueError, self.call, "freeze", dict(PLAN, baseline="changed"))
        self.package["rows"] = ROWS[:2]
        self.assertRaises(ValueError, self.call, "check", dict(attempt=r["attempt"]))
        self.package["rows"] = ROWS
        self.f.change("revoke", {})
        self.assertRaises(ValueError, self.call, "read", {})
        self.assertEqual(before, self.ledger.read_bytes())
