import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch

from codex_team_context import local_wiki as wiki


class Workflow(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name)
        (self.home/"Founder.md").write_text("初始目标")
        (self.home/"inbox").mkdir()
        self.note = self.home/"inbox"/"01.md"
        self.calls = []
        self.barrier = threading.Barrier(2)

    def fake(self, home, role, system, prompt, **options):
        data = json.loads(prompt)
        self.calls.append((role,data))
        if "liaisonNow" in data:
            self.assertEqual(role,"ceo")
            self.assertEqual(data["liaisonNow"],"反证")
            return "最终决定"
        self.barrier.wait(timeout=3)
        return "反证" if role == "liaison" else "初看"

    def test_resume(self):
        self.assertEqual(wiki.run(self.home,chat=self.fake)["status"],"idle")
        self.note.write_text("新交付")
        wiki.run(self.home,chat=self.fake)
        self.assertIn("最终决定",(self.home/"CEO.md").read_text())
        self.assertIn("反证",(self.home/"Team.md").read_text())
        (self.home/"inbox"/"copy.md").write_text("新交付")
        for mode in ("status","run"):
            p = subprocess.run([sys.executable,"-BS","-m","codex_team_context.local_wiki",self.home,mode],
                               capture_output=True, env={"PYTHONPATH":str(Path(wiki.__file__).parents[1])},
                               check=True, timeout=10)
            self.assertEqual(json.loads(p.stdout)["round"],1)
        (self.home/"Founder.md").write_text("用户更正")
        wiki.run(self.home,chat=self.fake)
        self.assertEqual(self.calls[-1][1]["founder"],"用户更正")
        self.assertEqual(self.calls[-1][1]["history"][0]["liaison"],"反证")
        self.assertEqual(wiki.run(self.home,"ask","问题",self.fake)["round"],3)
        self.assertEqual(wiki.run(self.home,"ask","问题",self.fake)["status"],"idle")
        self.assertEqual(len(self.calls),9)

    def test_fail_and_recover(self):
        self.note.write_text("first")
        wiki.run(self.home,chat=self.fake)
        state = self.home/".wiki.json"
        old = state.read_bytes()
        self.note.write_text("next")
        with self.assertRaises(ValueError):
            wiki.run(self.home,chat=lambda *a,**k:" ")
        self.assertEqual(old,state.read_bytes())
        original = wiki.write

        def interrupt(path,text):
            if path.name == "Team.md":
                raise OSError
            original(path,text)

        with patch.object(wiki,"write",interrupt), self.assertRaises(OSError):
            wiki.run(self.home,chat=self.fake)
        self.assertEqual(wiki.run(self.home,chat=self.fake)["status"],"idle")
        self.assertEqual(len(self.calls),6)
        self.assertIn("第 2 轮",(self.home/"Team.md").read_text())

    def test_busy_edit_and_link(self):
        fd = os.open(self.home,os.O_RDONLY)
        try:
            wiki.fcntl.flock(fd,wiki.fcntl.LOCK_EX)
            with self.assertRaises(BlockingIOError):
                wiki.run(self.home,chat=self.fake)
        finally:
            os.close(fd)
        self.note.symlink_to(self.home/"Founder.md")
        with self.assertRaises(ValueError):
            wiki.run(self.home,chat=self.fake)
        self.note.unlink()
        self.note.write_text("first")
        (self.home/"CEO.md").write_text("personal")
        with self.assertRaises(ValueError):
            wiki.run(self.home,chat=self.fake)
        self.assertFalse(self.calls)
