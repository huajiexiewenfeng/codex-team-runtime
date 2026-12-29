"""Role guidance is a read projection, never membership or consent."""
import hashlib
import json
from pathlib import Path
import tempfile
import unittest

from codex_team_context.core import ContextError
from codex_team_context.team_registry import TeamRegistry, initialize_registry


class Guidance(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / "registry.json"
        initialize_registry(self.path)
        self.store = TeamRegistry(registry_path=self.path)
        self.boot = dict(action="bootstrap", operation_id="boot", team_id="a",
                         team_name="Runtime", member_id="m", name="负责人", authorization_ref="fixture")
        self.original = self.store.manage("local", "m", self.boot)

    def add(self, role, revision=1):
        req = dict(action="register_member", operation_id="join"+role, team_id="a",
                   expected_revision=revision, member_id=role, name="CEO", role=role,
                   target_host_id="local", target_thread_id=role, authorization_ref="fixture")
        if role == "Liaison":
            req["consent_ref"] = "fixture"
        self.store.manage("local", "m", req)

    def test_existing_v2_ready_and_replay(self):
        data = json.loads(self.path.read_bytes())
        m = data["teams"][0]["members"][0]
        # Construct the old receipt without calling the current helper.
        fields = {k:m[k] for k in ("id","name","role","binding","lifecycle")}
        old = dict(registryId=data["registryId"], policyRevision=2, teamId="a",
                   member=fields, leader=fields)
        raw = json.dumps(old, ensure_ascii=False, sort_keys=True, separators=(",",":")).encode()
        receipt = "v2:"+hashlib.sha256(raw).hexdigest()
        req = dict(action="confirm_ready", operation_id="ready", team_id="a", expected_revision=1,
                   member_id="m", receipt=receipt, evidence_ref="fixture")
        confirmed = self.store.manage("local", "m", req)
        before = self.path.read_bytes()
        store = TeamRegistry(registry_path=self.path)
        cap = store.read("local", "m")
        self.assertEqual(cap["policyRevision"], 2)
        self.assertEqual(cap["onboardingReceipt"], receipt)
        self.assertEqual(cap["onboarding"]["status"], "ready")
        self.assertEqual(store.manage("local","m",self.boot), self.original)
        self.assertEqual(store.manage("local","m",req), confirmed)
        self.assertNotIn("roleGuidance", confirmed)
        self.assertEqual(before,self.path.read_bytes())

    def test_roles_and_cross_team(self):
        self.add("Worker")
        self.add("Liaison",2)
        self.store.manage("local","other",dict(self.boot,team_id="b",operation_id="other",member_id="second"))
        before = self.path.read_bytes()
        for thread, duty in (("m","独立验收"),("Liaison","不指挥 Worker"),("Worker","不自批")):
            cap = self.store.read("local",thread)
            self.assertFalse(cap["dispatchAllowed"])
            self.assertEqual(cap["leader"]["threadId"],"m")
            guide = cap["roleGuidance"]
            self.assertIn(duty,guide["handoff"])
            self.assertIn("当次明确例外",guide["organization"])
            self.assertIn("不授予权限",guide["scope"])
            guide.clear()
            self.assertEqual(self.store.read("local",thread)["roleGuidance"]["revision"],1)
        self.assertEqual(self.store.read("local","other")["leader"]["threadId"],"other")
        self.assertIsNone(self.store.read("other","m"))
        self.assertEqual(before,self.path.read_bytes())
        with self.assertRaises(ContextError):
            self.store.manage("local","Worker",dict(action="exit_member", operation_id="bad",
                              team_id="b",expected_revision=1,member_id="second",authorization_ref="fixture"))
        self.store.manage("local","m",dict(action="exit_member",operation_id="bye",team_id="a",
                          expected_revision=3,member_id="Worker",authorization_ref="fixture"))
        self.assertNotIn("roleGuidance",self.store.read("local","Worker"))

    def test_research_handoff_does_not_delegate_authority(self):
        self.add("Worker")
        self.add("Liaison", 2)
        before = self.path.read_bytes()
        for thread in ("m", "Worker", "Liaison"):
            cap = self.store.read("local", thread)
            guide = cap["roleGuidance"]
            for clause in ("向创始人报告", "证据不足退原负责人", "即使例外也不得绕过 Manager"):
                self.assertIn(clause, guide["organization"])
            for clause in ("正式 Worker 的调查单由 Manager 验收", "专用研究席须另获许可",
                           "核验用量", "Liaison 判断是否采信", "不得互相替代"):
                self.assertIn(clause, guide["handoff"])
            self.assertLessEqual(len(guide["handoff"]), 256)
            self.assertFalse(cap["dispatchAllowed"])
        self.assertEqual(before, self.path.read_bytes())

    def test_titles_never_register_roles(self):
        before = self.path.read_bytes()
        for alias in ("CEO","ceo","liaison","ResearchWorker","Assistant"):
            with self.assertRaises(ContextError):
                self.add(alias)
        self.assertEqual(before,self.path.read_bytes())
