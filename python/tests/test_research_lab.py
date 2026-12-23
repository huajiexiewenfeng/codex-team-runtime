import itertools
import sys
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

from codex_team_context.discovery import Denied
from codex_team_context.research_front import binary

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "examples"))
try:
    from research_lab import Lab, demo, replay
finally:
    sys.path.pop(0)


class ResearchFixture(unittest.TestCase):
    def setUp(self):
        self.lab = Lab()
        self.addCleanup(self.lab.close)

    def ready(self):
        self.lab.supply(1)
        self.lab.register(2)
        return self.lab.reserve("j")

    def sent(self):
        a = self.ready()
        self.assertTrue(self.lab.intent("j", a))
        return a, self.lab.execute("j", a)

    def test_independent(self):
        report = demo()
        self.assertTrue(report["B2"]["evidence"]["sensitive"])
        self.assertEqual(report["B1"]["signal"], report["B2"]["evidence"]["signal"])
        plan = dict(report["frozen"]["plan"], minKnown=1)
        for outcomes in itertools.product((None, 0, 1), repeat=4):
            rows = [dict(group=g, value=v, ref=str(i))
                    for i, (g, v) in enumerate(zip("AABB", outcomes))]
            self.assertEqual(binary(plan, rows)["B1"]["signal"], replay(plan, rows)["signal"])

    def test_capacity(self):
        l = self.lab
        l.business("ordinary2")
        l.business("ordinary3")
        l.business("ordinary4")
        self.assertRaises(Denied, l.supply, 4)
        self.assertRaises(Denied, l.supply, 1)

    def test_race(self):
        l = self.lab

        def race(fn):
            try:
                return fn()
            except Denied:
                return None

        with ThreadPoolExecutor(4) as pool:
            seats = list(pool.map(race, [lambda: l.supply(1)]*4))
            self.assertEqual(sum(bool(s) for s in seats), 1)
            l.register(2)
            self.assertRaises(Denied, l.business, l.status()["seat"]["thread"])
            self.assertRaises(Denied, l.reserve, "x", 1, "shell")
            attempts = list(pool.map(race, [lambda i=i: l.reserve(str(i)) for i in range(4)]))
            self.assertEqual(sum(bool(a) for a in attempts), 1)
            job, a = next((str(i), a) for i, a in enumerate(attempts) if a)
            self.assertEqual(a, l.reserve(job))
            self.assertEqual(sum(pool.map(lambda _: l.intent(job, a), range(4))), 1)
            hashes = list(pool.map(race, [lambda: l.execute(job, a)]*4))
            self.assertEqual(sum(bool(h) for h in hashes), 1)
        self.assertEqual(l.status()["executions"], 1)

    def test_unknown(self):
        l = self.lab
        a = self.ready()
        self.assertRaises(Denied, l.intent, "j", "wrong")
        l.intent("j", a)
        l.now = 31
        l.expire("j", a)
        self.assertRaises(Denied, l.execute, "j", a)
        self.assertRaises(Denied, l.reserve, "next")
        self.assertRaises(Denied, l.retire, 3)
        l.business("ordinary2")
        l.revoke()
        self.assertRaises(Denied, l.renew, 2)
        self.assertFalse(l.status()["jobs"]["j"]["released"])

    def test_revocation_before_intent(self):
        l = self.lab
        a = self.ready()
        l.revoke()
        self.assertRaises(Denied, l.intent, "j", a)
        l.renew(2)
        self.assertRaises(Denied, l.reserve, "j", 3)
        l.reserve("next", 3)

    def test_expire_unsent(self):
        l = self.lab
        a = self.ready()
        l.now = 31
        l.expire("j", a)
        self.assertRaises(Denied, l.intent, "j", a)
        l.reserve("new")

    def test_reconcile(self):
        l = self.lab
        a, h = self.sent()
        l.revoke()
        self.assertRaises(Denied, l.output, "j", a)
        self.assertEqual(l.receipt("j", a, h), "recorded")
        self.assertEqual(l.receipt("j", a, h), "duplicate")
        self.assertEqual(l.terminal("j", a, None), "usage-unknown")
        self.assertRaises(Denied, l.renew, 2)
        self.assertEqual(l.terminal("j", a, 8), "settled")
        self.assertEqual(l.terminal("j", a, 8), "duplicate")
        self.assertEqual(l.status()["used"], 8)
        l.renew(2)
        l.retire(3)
        l.supply(4, 3)
        l.register(5, 3)
        l.reserve("fresh", 3)
        self.assertRaises(Denied, l.terminal, "j", a, 8)
        self.assertRaises(Denied, l.receipt, "j", a, h)
        self.assertFalse(l.status()["jobs"]["fresh"]["released"])

    def test_conflict(self):
        l = self.lab
        a, h = self.sent()
        l.receipt("j", a, h)
        self.assertEqual(l.receipt("j", a, "different"), "conflict")
        self.assertTrue(l.status()["blocked"])
        self.assertRaises(Denied, l.terminal, "j", a, 8)

    def test_budget(self):
        l = self.lab
        a, h = self.sent()
        l.receipt("j", a, h)
        l.terminal("j", a, 8)
        b = l.reserve("k")
        l.intent("k", b)
        l.receipt("k", b, l.execute("k", b))
        l.terminal("k", b, 8)
        self.assertRaises(Denied, l.reserve, "third")
        self.assertEqual(l.status()["used"], 16)

    def test_excess(self):
        l = self.lab
        a, h = self.sent()
        l.receipt("j", a, h)
        self.assertEqual(l.terminal("j", a, 9), "usage-conflict")
        self.assertTrue(l.status()["blocked"])

    def test_no_result(self):
        l = self.lab
        a = self.ready()
        l.intent("j", a)
        with patch("research_lab.replay", side_effect=ValueError):
            self.assertRaises(ValueError, l.execute, "j", a)
        self.assertEqual(l.terminal("j", a, None), "usage-unknown")
        self.assertEqual(l.terminal("j", a, 1), "no-valid-result")
        self.assertIsNone(l.status()["jobs"]["j"]["result"])

    def test_corrupt(self):
        l = self.lab
        a, h = self.sent()
        l.receipt("j", a, h)
        with l.transaction() as (_, db):
            db.execute("UPDATE outputs SET body='{}'")
        self.assertRaises(Denied, l.output, "j", a)
        self.assertRaises(Denied, l.terminal, "j", a, 8)
        self.assertFalse(l.status()["jobs"]["j"]["released"])

    def test_conflicting_usage_never_self_corrects(self):
        l = self.lab
        a, h = self.sent()
        l.receipt("j", a, h)
        for report in (9, 8, None, 8):
            self.assertEqual(l.terminal("j", a, report), "usage-conflict")
        s = l.status()
        j = s["jobs"]["j"]
        self.assertEqual([r["reported"] for r in j["usageAudit"]], [9, 8, None, 8])
        self.assertTrue(s["blocked"] and j["usageConflict"])
        self.assertFalse(j["released"])
        self.assertEqual(s["used"], 0)
        self.assertIsNone(j["usage"])
        self.assertRaises(Denied, l.retire, 3)
        self.assertRaises(Denied, l.reserve, "k")
        self.assertRaises(Denied, l.host_fence, "j", a)

    def lost(self):
        l = self.lab
        a = self.ready()
        l.intent("j", a)
        l.now = 31
        l.expire("j", a)
        self.assertEqual(l.terminal("j", a, None), "usage-unknown")
        self.assertFalse(l.status()["jobs"]["j"]["ended"])
        return a

    def test_fence_and_reconcile(self):
        l = self.lab
        a = self.lost()
        self.assertRaises(Denied, l.settle_fenced, "j", a, {"usage": 0})
        self.assertRaises(Denied, l.host_fence, "j", "wrong")
        proof = l.host_fence("j", a)
        self.assertEqual(proof, l.host_fence("j", a))
        self.assertFalse(l.status()["jobs"]["j"]["released"])
        self.assertRaises(Denied, l.reserve, "k")
        for bad in (None, {}, dict(proof, usage=8), dict(proof, epoch=3),
                    dict(proof, seat="old"), dict(proof, starts=1)):
            self.assertRaises(Denied, l.settle_fenced, "j", a, bad)
        with ThreadPoolExecutor(3) as pool:
            results = list(pool.map(lambda _: l.settle_fenced("j", a, proof), range(3)))
        self.assertEqual(sorted(results), ["duplicate", "duplicate", "no-valid-result"])
        s = l.status()
        self.assertEqual((s["executions"], s["used"], s["jobs"]["j"]["usage"]), (0, 0, 0))
        self.assertRaises(Denied, l.execute, "j", a)
        l.reserve("next")
        self.assertEqual(l.terminal("j", a, 8), "conflict")
        self.assertFalse(l.status()["blocked"])
        self.assertFalse(l.status()["jobs"]["next"]["released"])

    def test_fence_absent_receiver(self):
        l = self.lab
        a = self.lost()
        with l.transaction() as (_, db):
            db.execute("DELETE FROM receiver")
        self.assertRaises(Denied, l.host_fence, "j", a)
        self.assertFalse(l.status()["jobs"]["j"]["released"])

    def test_fence_contradiction(self):
        l = self.lab
        a = self.lost()
        proof = l.host_fence("j", a)
        self.assertRaisesRegex(Denied, "unverified result", l.terminal, "j", a, 8)
        self.assertRaises(Denied, l.settle_fenced, "j", a, proof)
        self.assertFalse(l.status()["jobs"]["j"]["released"])

    def test_fence_corrupt_proof(self):
        l = self.lab
        a = self.lost()
        proof = l.host_fence("j", a)
        with l.transaction() as (_, db):
            db.execute("UPDATE receiver SET proof='{}'")
        self.assertRaises(Denied, l.settle_fenced, "j", a, proof)
        self.assertFalse(l.status()["jobs"]["j"]["released"])

    def test_running_cannot_be_fenced(self):
        from threading import Event
        entered, release = Event(), Event()
        l = self.lab
        a = self.ready()
        l.intent("j", a)

        def wait_for_release(plan, rows):
            entered.set()
            self.assertTrue(release.wait(5))
            return replay(plan, rows)

        with patch("research_lab.replay", side_effect=wait_for_release), ThreadPoolExecutor(1) as pool:
            task = pool.submit(l.execute, "j", a)
            try:
                self.assertTrue(entered.wait(5))
                l.now = 31
                l.expire("j", a)
                self.assertRaises(Denied, l.host_fence, "j", a)
                self.assertFalse(l.status()["jobs"]["j"]["released"])
            finally:
                release.set()
            h = task.result()
        l.receipt("j", a, h)
        self.assertEqual(l.terminal("j", a, 8), "settled")

    def test_old_generation_cannot_settle_fresh_job(self):
        l = self.lab
        a = self.lost()
        l.revoke()
        proof = l.host_fence("j", a)
        l.settle_fenced("j", a, proof)
        l.renew(2)
        l.retire(3)
        l.supply(4, 3)
        l.register(5, 3)
        l.reserve("fresh", 3)
        before = l.status()
        self.assertRaises(Denied, l.settle_fenced, "j", a, proof)
        self.assertEqual(before, l.status())
