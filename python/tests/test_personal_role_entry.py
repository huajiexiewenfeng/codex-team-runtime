"""Foreground routing with synthetic private organizations only."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import uuid

SRC = Path(__file__).resolve().parents[2]


class RoleEntry(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name).resolve()
        self.org = self.base / "personal-organization"
        self.env = dict(HOME=str(self.base), TMPDIR=str(self.base))
        models = self.base / "models"
        models.mkdir(mode=0o700)
        config = models / "models.json"
        config.write_text("{}")
        config.chmod(0o600)
        self.ids = {role: str(uuid.uuid4()) for role in ("ceo", "liaison", "manager")}
        self.install(self.org, self.ids)

    def install(self, root, ids, success=True):
        cmd = [sys.executable, "-IBS", SRC / "scripts/install_personal.py",
               "--root", root, "--models", self.base / "models"]
        for role, thread in ids.items():
            cmd.extend(["--" + role, thread])
        p = subprocess.run(cmd, env=self.env, cwd=self.base, capture_output=True, timeout=10)
        self.assertEqual(p.returncode == 0, success, p.stderr)

    def wiki(self, thread, request=None, org=None):
        env = self.env.copy()
        if thread:
            env["CODEX_THREAD_ID"] = thread
        p = subprocess.run([(org or self.org) / "bin/wiki"], env=env, cwd=self.base,
                           input=json.dumps(request or {"op": "status"}).encode(),
                           capture_output=True, timeout=10)
        return json.loads(p.stdout)

    def test_installed_navigation(self):
        entry = (SRC / "examples/personal_project_agents.md").read_text()
        self.assertIn("./personal-organization/bin/wiki", entry)
        self.assertIn("team_context.read", entry)
        for actor, thread in self.ids.items():
            self.assertEqual(self.wiki(thread), dict(ok=True, actor=actor))
            skill = "personal-wiki" if actor == "manager" else actor + "-session"
            path = Path("skills") / skill / "SKILL.md"
            self.assertIn("./personal-organization/" + str(path), entry)
            guide = self.org / path
            self.assertEqual(guide.read_bytes(), (SRC / path).read_bytes())
            if actor != "manager":
                for term in ("../personal-wiki/SKILL.md", "RSI 成效复看", "Runtime Manager", "自主"):
                    self.assertIn(term, guide.read_text())

    def test_wrong_binding(self):
        other = self.base / "second"
        self.install(other, {k: str(uuid.uuid4()) for k in self.ids})
        for thread in (None, str(uuid.uuid4()), "ceo"):
            self.assertFalse(self.wiki(thread)["ok"])
        self.assertFalse(self.wiki(self.ids["ceo"], org=other)["ok"])

    def test_resume_and_separation(self):
        ceo, liaison = self.ids["ceo"], self.ids["liaison"]
        put = dict(op="put", scope="founder", id="roles", kind="decision", expected=0,
                   title="范围", aliases=[], body="仅限合成材料", sources=["s1"])
        get = dict(op="get", scope="founder", id="roles")
        self.assertTrue(self.wiki(ceo, put)["ok"])
        before = self.wiki(ceo, get)
        self.assertTrue(before["ok"])
        self.assertIn(put["body"], str(before))
        for actor in (liaison, self.ids["manager"]):
            self.assertFalse(self.wiki(actor, get)["ok"])
        fact = dict(put, scope="team", kind="fact")
        self.assertFalse(self.wiki(liaison, fact)["ok"])
        self.install(self.org, self.ids, success=False)
        self.assertEqual(self.wiki(ceo)["actor"], "ceo")
        self.assertEqual(self.wiki(ceo, get), before)
