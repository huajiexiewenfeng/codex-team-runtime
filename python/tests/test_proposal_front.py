"""Run examples/proposal_test.sh. No production state or native sends."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest

from codex_team_context import discovery_front, research_front
from codex_team_context.team_registry import TeamRegistry, initialize_registry

ROOT = Path(__file__).resolve().parents[2]


@unittest.skipUnless(os.environ.get("PROPOSAL_ISOLATED") == "1", "run examples/proposal_test.sh")
class Bridge(unittest.TestCase):
    def node(self, mode, op="task-op", scope="isolated"):
        return subprocess.check_output([self.cfg["node"], ROOT/"examples/proposal_fixture.mjs",
                                        mode, self.state, sys.executable, op, scope],
                                       cwd=self.root, timeout=30)

    def setUp(self):
        box = tempfile.TemporaryDirectory(prefix="proposal-test-")
        self.addCleanup(box.cleanup)
        self.root = Path(box.name).resolve()
        self.state = self.root/".team/state.json"
        self.state.parent.mkdir()
        self.registry = self.root/"registry.json"
        self.config, self.package = self.root/"operator", self.root/"batch"
        self.cfg = dict(node=os.environ["NODE"], runtimeRoot=str(ROOT), statePath=str(self.state),
                        registry=str(self.registry), teamId="proposal-test", managerTurn="mgr1",
                        liaisonTurn="lia1", proof="synthetic", epoch=0)
        raw = self.node("create")
        self.state.write_bytes(raw)
        initialize_registry(self.registry)
        db = TeamRegistry(registry_path=self.registry, node_executable=Path(self.cfg["node"]), runtime_root=ROOT)
        actor = ("test-host", "synthetic-manager")
        db.manage(*actor, dict(action="adopt_legacy", operation_id="migration", team_id="proposal-test",
                              team_name="Synthetic", member_id="manager", state_path=str(self.state),
                              expected_state_version=2, expected_state_sha256=hashlib.sha256(raw).hexdigest(),
                              members=json.loads(raw)["members"], authorization_ref="local", consent_ref="yes"))
        for i, role in enumerate(("manager", "liaison", "worker")):
            cap = db.read("test-host", "synthetic-"+role)
            if role != "worker":
                self.cfg[role] = dict(memberId=role, **cap["member"]["binding"])
            db.manage(*actor, dict(action="confirm_ready", operation_id="ready-"+role,
                      team_id="proposal-test", member_id=role, expected_revision=i+1,
                      receipt=cap["onboardingReceipt"], evidence_ref="mock"))
        self.cfg.update(teamRevision=4, registryId=cap["registryId"])
        self.write()
        now = int(time.time())
        grant = dict(goal=dict(id="G1", intent="improve", metric="rate", floor="checks", stop="end"),
                     revision=1, expires=now+3600, due=now+1800, review=True, confirmation="approved")
        self.cfg["epoch"] = discovery_front.Operator(str(self.config)).call("grant", grant)["epoch"]
        self.write()
        self.batch = dict(teamId="proposal-test", goalId="G1", revision=1, epoch=1, approval="ok",
                          expires=now+1200, study="S1", rows=[dict(ref="r1", group="A", value=0),
                                                             dict(ref="r2", group="B", value=1)])
        self.package.write_text(json.dumps(self.batch))
        self.package.chmod(0o600)
        self.attempt = self.study("freeze", dict(template="binary-rate-v1", question="question",
                         hypothesis="A>B", alternative="B>A", falsifier="low", baseline="none",
                         direction="A>B", minKnown=1, minGapBps=100))["attempt"]
        self.q = dict(op="p1", attempt=self.attempt, version=1, title="Suggestion",
                      change="one change", scope="isolated", criteria="check", risk="counter",
                      refs=["r1"])
        self.work = dict(operationId="task-op", roundId="trial", workerId="worker", scope="isolated")

    def write(self):
        self.config.write_text(json.dumps(self.cfg))
        self.config.chmod(0o600)

    def study(self, method, req):
        return research_front.run(str(self.config), str(self.package), method, req)

    def decided(self):
        self.study("check", dict(attempt=self.attempt))
        self.study("decide", dict(attempt=self.attempt, verdict="reject", refs=["r1"],
                                  reason="counter", next="recheck"))

    def call(self, method="read", req=None, deny=False, evidence=None):
        cmd = [sys.executable, "-IB", "-m", "codex_team_context.proposal_front",
               self.config, self.package, method]
        if evidence is not None:
            file = self.root/"obs"
            file.write_text(json.dumps(evidence))
            file.chmod(0o600)
            cmd.append(file)
        def files():
            return {p: p.read_bytes() for p in self.root.rglob("*") if p.is_file()
                    and (deny or p.name != "proposals-v1.json")}
        old = files()
        res = subprocess.run(cmd, cwd=self.root, input=json.dumps(req or {}), text=True,
                             capture_output=True, timeout=30)
        self.assertEqual(old, files())
        self.assertEqual(res.returncode, 2 if deny else 0, res.stdout+res.stderr)
        return json.loads(res.stdout)

    def action(self, p, op, **extra):
        return dict(op=op, proposalId=p["proposalId"], version=p["version"], expected=p["sequence"], **extra)

    def decide(self, p, choice, **kwargs):
        return self.call("decide", self.action(p, "decision"+str(p["sequence"]), choice=choice,
                         packages=[self.work] if choice=="accept" else [], reason="proof", next="later"), **kwargs)

    def test_cycle(self):
        self.call("propose", self.q, True)
        self.decided()
        self.assertEqual(self.call()["status"], "absent")
        p = self.call("propose", self.q)
        self.assertEqual(p, self.call("propose", self.q))
        self.call("propose", dict(self.q, title="changed"), True)
        p = self.decide(p, "accept")
        self.assertEqual(p["tasks"][0]["status"], "unmapped")
        sync = self.action(p,"s1")
        self.call("sync", sync, True)
        self.node("prepare")
        self.node("rework")
        p = self.call("sync", sync)
        self.assertEqual(p["tasks"][0]["submissions"][0]["outcome"],"rework")
        self.node("approve")
        p = self.call("sync", self.action(p,"s2"))
        self.assertEqual(p["status"],"approved")
        p=self.call("integrate",self.action(p,"integrate",evidence="verified",summary="passed"))
        self.assertEqual(p["status"],"verified")
        t = p["tasks"][0]
        self.assertEqual([s["submissionId"] for s in t["submissions"]],["v1","v2"])
        self.assertEqual(self.call("sync",sync),p)
        obs = dict(proposalId=p["proposalId"], version=1, feedbackId="f1", source="trial",
                   evidence="receipt", targets=[dict(taskId=t["taskId"], submissionId="v1",
                   approvalId=t["submissions"][1]["decisionId"])], outcome="unknown",
                   behavior="no opportunity", missing=["sample"], counterexamples=["low"], next="retry")
        req = self.action(p,"observation")
        self.call("feedback", req, True, obs)
        obs["targets"][0]["submissionId"]="v2"
        p = self.call("feedback", req, evidence=obs)
        self.assertEqual(p,self.call("feedback",req,evidence=obs))
        revisit = self.action(p,"revisit",feedbackId="f1",conclusion="unknown",reason="no sample",next="later")
        p = self.call("revisit", revisit)
        self.assertEqual(self.call("revisit",revisit),p)
        self.call("feedback",self.action(p,"new"),True,obs)
        used=dict(obs,feedbackId="f2",evidence="receipt2",outcome="used",behavior="tested",missing=[])
        p=self.call("feedback",self.action(p,"trial2"),evidence=used)
        self.assertEqual([x["feedbackId"] for x in p["feedback"]],["f1","f2"])
        self.call("revisit",dict(revisit,expected=p["sequence"],op="wrong-item"),True)
        self.call("feedback",req,True,used)
        self.assertEqual(self.call(),p)

    def test_forged_approval(self):
        self.decided()
        p=self.decide(self.call("propose",self.q),"accept")
        self.node("prepare")
        self.node("rework")
        state=json.loads(self.state.read_bytes())
        state["events"][-1]["type"]="approve"
        self.state.write_text(json.dumps(state))
        self.call("sync",self.action(p,"forged"),True)

    def test_private_receipt_required(self):
        self.decided()
        p=self.call("propose",self.q)
        req=self.action(p,"bad")
        self.call("feedback",dict(req,outcome="used"),True)
        self.call("feedback",req,True,{})
        self.call("propose",dict(self.q,scope="x",role="Liaison"),True)
        self.call("integrate",dict(req,evidence="madeup",summary="ok"),True)
        self.call("decide",dict(req,choice="accept",reason="new",next="later",
                  packages=[dict(self.work,workerId="liaison")]),True)


    def test_supplement_and_reject(self):
        self.decided()
        p = self.call("propose",self.q)
        self.call("decide",self.action(p,"bad",choice="approve",reason="yes",next="now",packages=[]),True)
        self.call("propose",dict(self.q,version=2,op="jump"),True)
        ack = self.decide(p,"acknowledge")
        self.decide(p,"accept",deny=True)
        deferred = self.decide(ack,"defer")
        self.cfg.update(managerTurn="new-manager",liaisonTurn="new-liaison",proof="reply")
        self.write()
        self.assertEqual(self.call(),deferred)
        self.decide(deferred,"supplement")
        p = self.call("propose",dict(self.q,version=2,op="p2",change="revised"))
        p = self.decide(p,"reject")
        self.assertEqual((p["version"],p["sequence"],p["status"]),(2,6,"reject"))
        self.decide(p,"accept",deny=True)
        self.assertEqual(json.loads(self.state.read_bytes())["tasks"],[])

    def test_authority_and_storage(self):
        self.decided()
        self.call("propose",dict(self.q,actor="manager"),True)
        self.call("propose",dict(self.q,refs=["other"]),True)
        self.call("propose",dict(self.q,attempt="other"),True)
        p=self.call("propose",self.q)
        for field,value in (("teamId","other"),("epoch",0),("liaison",self.cfg["manager"])):
            old=self.cfg[field]
            self.cfg[field]=value
            self.write()
            self.call(deny=True)
            self.cfg[field]=old
        self.write()
        for field,value in (("expires",1),("revision",2),("teamId","other"),("study","other")):
            self.package.write_text(json.dumps(dict(self.batch,**{field:value})))
            self.call(deny=True)
        self.package.write_text(json.dumps(self.batch))
        self.package.chmod(0o644)
        self.call(deny=True)
        self.package.chmod(0o600)
        ledger=next(self.root.rglob("proposals-v1.json"))
        for name in ("proposals-v1.json","control.json","research-v1.json"):
            file=ledger.with_name(name)
            old=file.read_bytes()
            file.write_bytes(b"{")
            self.call(deny=True)
            file.write_bytes(old)
        import fcntl
        fd=os.open(ledger.parent,os.O_RDONLY)
        try:
            fcntl.flock(fd,fcntl.LOCK_EX)
            self.call(deny=True)
        finally:
            os.close(fd)
        self.assertEqual(self.call(),p)
        self.cfg["epoch"]=discovery_front.Operator(str(self.config)).call("revoke",{})["epoch"]
        self.write()
        self.call(deny=True)
        self.decide(p,"accept",deny=True)

    def test_exact_operation(self):
        self.decided()
        p=self.call("propose",self.q)
        self.node("prepare","other")
        self.work["operationId"]="other"
        self.decide(p,"accept",deny=True)
        self.work["operationId"]="target"
        p=self.decide(p,"accept")
        self.work["operationId"]="replacement"
        self.decide(p,"accept",deny=True)
        self.call("sync",self.action(p,"nohit"),True)
        self.call("sync",self.action(p,"fake",taskId="other",status="approved"),True)

    def test_mismatched_scope(self):
        self.decided()
        p=self.decide(self.call("propose",self.q),"accept")
        self.node("prepare",scope="wrong")
        self.call("sync",self.action(p,"mismatch"),True)

    def test_multiple_packages(self):
        self.decided()
        p=self.call("propose",self.q)
        packs=[self.work,dict(self.work,operationId="more")]
        self.call("decide",self.action(p,"dup",choice="accept",packages=[self.work]*2,
                                        reason="accept",next="later"),True)
        p=self.call("decide",self.action(p,"two",choice="accept",packages=packs,
                                         reason="accept",next="later"))
        self.node("prepare")
        self.node("approve")
        p=self.call("sync",self.action(p,"one"))
        self.assertEqual([t["status"] for t in p["tasks"]],["approved","unmapped"])
        self.call("integrate",self.action(p,"early",evidence="fake",summary="fake"),True)
        self.node("prepare","more")
        self.node("approve")
        p=self.call("sync",self.action(p,"both"))
        self.assertEqual(p["status"],"approved")
        p=self.call("integrate",self.action(p,"checked",evidence="combined",summary="OK"))
        self.assertEqual(p["status"],"verified")

    def test_e04_corruption_and_rollback(self):
        self.decided()
        p=self.decide(self.call("propose",self.q),"accept")
        self.node("prepare")
        queued=self.state.read_bytes()
        self.node("rework")
        p=self.call("sync",self.action(p,"returned"))
        reviewed=self.state.read_bytes()
        self.state.write_bytes(queued)
        self.call("sync",self.action(p,"lost"),True)
        self.state.write_bytes(reviewed)
        self.node("approve")
        obj=next(self.root.rglob("brief-*.json"))
        obj.write_bytes(b"{}")
        self.call("sync",self.action(p,"bad-object"),True)


if __name__ == "__main__":
    unittest.main()
