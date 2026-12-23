"""Isolated linked integration. Only synthetic temporary state and local Node."""
import json
import os
from pathlib import Path
import subprocess
import sys
import time
import unittest

sys.path.insert(0, str(Path(__file__).parent))
import test_proposal_front as fixture
sys.path.pop(0)
from codex_team_context.discovery_front import Operator


@unittest.skipUnless(os.environ.get("PROPOSAL_ISOLATED") == "1", "run examples/series_test.sh")
class Series(unittest.TestCase):
    node = fixture.Bridge.node
    write = fixture.Bridge.write
    study = fixture.Bridge.study
    action = fixture.Bridge.action

    def setUp(self):
        fixture.Bridge.setUp(self)
        self.plan = dict(self.work, goalId="G1", revision=1, epoch=1, teamId="proposal-test",
                         expires=int(time.time())+900, confirmation="approved")

    def cli(self, method, q, *files, deny=False):
        args = [sys.executable, "-IB", "-m", "codex_team_context.series_front", self.config]
        for i, obj in enumerate((self.plan, *files)):
            path = self.root/("synthetic"+str(i))
            path.write_text(json.dumps(obj))
            path.chmod(0o600)
            args.append(path)
            if i == 0:
                args.append(method)
        res = subprocess.run(args, cwd=self.root, input=json.dumps(q), capture_output=True,
                             text=True, timeout=30)
        self.assertEqual(res.returncode, 2 if deny else 0, res.stdout+res.stderr)
        return json.loads(res.stdout)

    def lock(self, i, normal=False, deny=False):
        event = "series0"+str(i)
        batch = dict(event=event, rules="left minus right", records=[
            dict(id="x", facts=[7, 4], kind="delta", output=3 if normal else 2)])
        reply = dict(event=event, expected={"x":3}, faults=[] if normal else ["x"],
                     hypothesis="rounding", falsifier="exact", comparison="subtract",
                     proposal="use integer", verification="recompute")
        return self.cli("lock", dict(op="lock"+str(i)), batch, reply, deny=deny)

    def all(self, normal=False):
        for i in (1,2,3):
            d = self.lock(i, normal or i == 2)
        for k, b in d["series"]["batches"].items():
            d = self.cli("reveal", dict(op="reveal"+k), dict(event=k, frozen=b["frozen"],
                         expected={"x":3}, evidence="truth"+k))
        self.assertEqual(d["series"]["status"], "ready")
        self.assertEqual(d["series"]["batches"]["series02"]["disposition"], "no-action")

    def decision(self, choice, deny=False):
        return self.cli("decide", dict(op="decision", choice=choice, reason="checked", next="verify"), deny=deny)

    def test_roundtrip(self):
        self.all()
        d = self.decision("accept")
        self.assertEqual(self.decision("accept"), d)
        self.decision("reject", True)
        p = d["proposal"]
        self.assertEqual(p["packages"], [self.work])
        self.assertEqual(p["history"][0]["request"]["refs"], ["series01","series03"])
        self.cli("sync", self.action(p, "s1"), deny=True)
        self.node("prepare")
        self.node("rework")
        p = self.cli("sync", self.action(p, "s1"))["proposal"]
        self.cli("integrate", self.action(p, "v", evidence="test", summary="passed"), deny=True)
        self.node("approve")
        p = self.cli("sync", self.action(p, "s2"))["proposal"]
        p = self.cli("integrate", self.action(p, "v", evidence="test", summary="passed"))["proposal"]
        t = p["tasks"][0]
        self.assertEqual(t["submissions"][-1]["submissionId"], "v2")
        receipt = dict(proposalId=p["proposalId"], version=1, feedbackId="f", source="trial",
                       evidence="audit", targets=[dict(taskId=t["taskId"], submissionId="v1",
                       approvalId=t["submissions"][-1]["decisionId"])], outcome="used",
                       behavior="trial", missing=[], counterexamples=[], next="repeat")
        self.cli("feedback", self.action(p,"fb"), receipt, deny=True)
        receipt["targets"][0]["submissionId"]="v2"
        p = self.cli("feedback", self.action(p,"fb"), receipt)["proposal"]
        q = self.action(p,"rev",feedbackId="f",conclusion="continue",reason="ok",next="later")
        self.assertEqual(self.cli("revisit",q)["proposal"]["status"],"revisited")
        self.assertEqual(self.cli("revisit",q), self.cli("read",{}))

    def test_normal(self):
        self.all(True)
        self.decision("accept", True)
        self.assertIsNone(self.decision("no-action")["proposal"])

    def test_reject(self):
        self.all()
        self.assertEqual(self.decision("reject")["proposal"]["status"],"reject")
        self.decision("accept",True)

    def test_gates(self):
        d = self.lock(1)
        self.assertEqual(d, self.lock(1))
        self.cli("reveal", dict(op="early"), {}, deny=True)
        self.lock(1, True, True)
        self.lock(2)
        self.lock(3)
        self.cli("reveal", dict(op="wrong"), dict(event="series01", frozen="foreign",
                 expected={"x":3}, evidence="test"), deny=True)
        self.cli("reveal", dict(op="wrong"), dict(event="series01",
                 frozen=d["series"]["batches"]["series01"]["frozen"],
                 expected={"x":True}, evidence="test"), deny=True)
        old = self.plan
        for change in (dict(expires=1), dict(teamId="other"), dict(workerId="manager"),
                       dict(operationId="replace"), dict(confirmation="false")):
            self.plan = dict(old, **change)
            self.cli("read",{},deny=True)
        self.plan = old
        Operator(str(self.config)).call("revoke",{})
        self.cli("read",{},deny=True)

    def test_wrong_task(self):
        self.all()
        p = self.decision("accept")["proposal"]
        self.node("prepare",op="other")
        self.cli("sync",self.action(p,"wrong"),deny=True)

    def test_wrong_scope(self):
        self.all()
        p = self.decision("accept")["proposal"]
        self.node("prepare",scope="wrong")
        self.cli("sync",self.action(p,"scope"),deny=True)


if __name__ == "__main__":
    unittest.main()
