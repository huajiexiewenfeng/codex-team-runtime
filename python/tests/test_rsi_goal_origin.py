"""Manager-side origin checks with a private synthetic Capture installation."""
import json
import unittest
from datetime import datetime, timezone

import test_rsi_goals as fixtures


class Origin(unittest.TestCase):
    def setUp(self):
        case = fixtures.Goals()
        self.addCleanup(case.doCleanups)
        case.setUp()
        self.job = j = case.j
        self.session = case.f.session
        j.goal("one", fixtures.BUS)
        self.assertEqual(j.pending()[0]["reason"], "not_started")
        j.run_goal("one", "试验", lambda: fixtures.RESULT)
        self.obs = dict(ref="first", at=datetime.now(timezone.utc).isoformat(),
                        count=4, after=7, windowHours=24)
        self.note = dict(ref="advice", note="继续观察", action="hold")
        j.observe("one", self.obs)
        self.assertEqual(j.pending()[0]["reason"], "review")
        for rid in ("receipt", "a"*64):
            j.usage("one", rid, "本地", dict(input_tokens=100, output_tokens=25,
                                          cached_input_tokens=70))
        self.path, = [p for p in j.root.glob("*.json") if not p.name.startswith(".")]
        self.original = self.path.read_bytes()

    def snapshot(self):
        return {p.name: p.read_bytes() for p in self.job.root.iterdir()}

    def test_invalid_sources(self):
        j = self.job
        for label, mutate in [
            ("missing id", lambda p: p["receipts"][1].pop("receiptId")),
            ("blank id", lambda p: p["receipts"][1].update(receiptId=" ")),
            ("numeric id", lambda p: p["receipts"][1].update(receiptId=1)),
            ("other team", lambda p: p["receipts"][1].update(team="Demo-1")),
            ("other round", lambda p: p["receipts"][1].update(round="other")),
            ("other item", lambda p: p["receipts"][1].update(id="two")),
            ("second item", lambda p: p["items"].append({})),
            ("bad list", lambda p: p.update(receipts={})),
            ("missing list", lambda p: p.pop("receipts")),
            ("extra", lambda p: p.update(extra=True)),
            ("bad history", lambda p: p["items"][0]["history"][1].update(at="bad")),
            ("bad metric", lambda p: p["items"][0].update(after=True)),
            ("wrong anchor", lambda p: p["items"][0].update(title="另一项")),
        ]:
            data = json.loads(self.original)
            mutate(data)
            self.path.write_text(json.dumps(data))
            before = self.snapshot()
            for action in ("pending", "observe", "follow"):
                with self.subTest(label=label, action=action):
                    with self.assertRaises(ValueError):
                        if action == "pending":
                            j.pending()
                        elif action == "observe":
                            j.observe("one", dict(self.obs, ref="late"))
                        else:
                            j.follow("one", self.note)
                    self.assertEqual(self.snapshot(), before)
                # Keep fault injections independent even on the unfixed writer.
                for name, raw in before.items():
                    if (j.root/name).read_bytes() != raw:
                        (j.root/name).write_bytes(raw)
            self.path.write_bytes(self.original)
            self.assertEqual(self.session("trial").pending()[0]["reason"], "review")

    def test_bad_unit_not_coerced(self):
        data = json.loads(self.original)
        data["items"][0]["unit"] = []
        self.path.write_text(json.dumps(data))
        before = self.snapshot()
        with self.assertRaises(ValueError):
            self.job.pending()
        with self.assertRaises(ValueError):
            self.job.follow("one", self.note)
        self.assertEqual(self.snapshot(), before)

    def test_replay_and_restore(self):
        data = json.loads(self.original)
        data["receipts"].append(data["receipts"][0])
        self.path.write_text(json.dumps(data))
        j = self.session("trial")
        self.assertEqual(j.pending()[0]["state"], "miss")
        j.follow("one", self.note)
        before = self.snapshot()
        self.session("trial").follow("one", self.note)
        self.assertEqual(j.pending(), [])
        self.assertEqual(self.snapshot(), before)
