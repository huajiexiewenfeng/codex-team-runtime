"""Isolated staging and process tests. No launchctl, HID or real model."""
import fcntl
import hashlib
import json
from pathlib import Path
import plistlib
import runpy
import shutil
import subprocess
import tempfile
import unittest

SOURCE = Path(__file__).resolve().parents[2]


class Learning(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name).resolve()
        self.root = self.base / "learning"
        self.models = self.base / "models"
        self.models.mkdir(mode=0o700)
        for rel in ("scripts/install_learning.py", "python/src/codex_team_context/personal_learning.py"):
            (self.base / rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(SOURCE / rel, self.base / rel)
        (self.base / rel).with_name("local_models.py").write_text("""
class LocalModelError(Exception): pass
def chat(home, actor, system, prompt, max_tokens):
    assert actor == "ceo" and home.name == "models"
    with (home / "calls").open("a") as f:
        print(actor, file=f)
    if "busy" in prompt:
        raise LocalModelError("本地模型忙，本次让路")
    if "fail" in prompt:
        raise LocalModelError("private")
    if "change" in prompt:
        (home.parent / "learning/inbox/a.md").write_text("new")
    if "quiet" in prompt:
        return "安静"
    if "crash" in prompt:
        import os
        os._exit(42)
    return "可核实的反思" + str(len((home / "calls").read_text()))
""")
        self.cmd = ["/usr/bin/python3", "-IBS", str(self.base / "scripts/install_learning.py"),
                    "--root", str(self.root), "--models", str(self.models)]
        self.assertEqual(self.execute(self.cmd).returncode, 0)
        self.src = self.root / "inbox/a.md"
        self.note = self.root / "notes/a.json"
        self.state = self.root / "state.json"

    def execute(self, cmd):
        return subprocess.run(cmd, cwd=self.base, env=dict(HOME=str(self.base), TMPDIR=str(self.base)),
                              capture_output=True, text=True, timeout=8)

    def step(self, status, *args):
        p = self.execute([str(self.root / "learn"), *(args or ("once", "--skip-hid"))])
        self.assertEqual(p.stderr, "")
        self.assertNotIn("private", p.stdout)
        self.assertEqual(json.loads(p.stdout)["status"], status)

    def put(self, text):
        self.src.write_text(text)
        self.src.chmod(0o600)

    def test_first_review_and_revision(self):
        run = runpy.run_path(str(self.root / "learn"))["run"]
        calls = []
        question = "两种入口的完成率差异会改变默认选择吗？"

        def reply(home, actor, system, prompt, max_tokens):
            self.assertEqual((home, actor, max_tokens), (self.models, "ceo", 1024))
            self.assertIn("仅作历史数据", system)
            calls.append((system, json.loads(prompt)))
            return question if len(calls) <= 2 else "安静。"

        def step():
            return run(self.root, True, reply, RuntimeError)

        material = "旧提醒：总是选择入口一。两种入口的样本量不同。"
        self.put(material)
        self.assertEqual(step(), "saved")
        first, data = calls[0]
        self.assertEqual(data, dict(material=material, previous=""))
        self.assertNotIn(material, first)
        for phrase in ("初读", "小实验", "改变判断", "证据缺口", "安静"):
            self.assertIn(phrase, first)
        note = self.note.read_bytes()
        self.force_due()
        self.assertEqual(step(), "quiet")
        review, data = calls[1]
        self.assertEqual(data, dict(material=material, previous=question))
        self.assertNotIn("初读", review)
        for phrase in ("复看", "反例", "纠正", "安静"):
            self.assertIn(phrase, review)
        self.assertEqual(self.note.read_bytes(), note)
        self.assertEqual(step(), "idle")
        self.put("新版本没有待决事项")
        self.assertEqual(step(), "quiet")
        self.assertEqual(calls[2], (first, dict(material="新版本没有待决事项", previous="")))
        self.assertFalse(self.note.exists())
        self.assertEqual(step(), "idle")
        self.assertEqual(len(calls), 3)

    def test_restart(self):
        self.put("材料\r\n")
        self.step("saved")
        obj = json.loads(self.note.read_text())
        self.assertEqual(obj["source_sha256"], hashlib.sha256(self.src.read_bytes()).hexdigest())
        self.assertEqual(obj["step"], 1)
        self.assertEqual(self.note.stat().st_mode & 0o777, 0o600)
        self.step("idle")
        self.state.unlink()
        self.step("recovered")
        self.assertEqual((self.models / "calls").read_text(), "ceo\n")
        self.put("新材料")
        self.step("saved")
        self.assertEqual(json.loads(self.note.read_text())["step"], 1)

    def test_priority_limit(self):
        self.put("first")
        self.step("saved")
        for n in (2, 3):
            data = json.loads(self.state.read_text())
            data["items"]["a"]["due"] = 0
            self.state.write_text(json.dumps(data))
            if n == 2:
                extra = self.src.with_name("z.md")
                extra.write_text("quiet")
                extra.chmod(0o600)
                self.step("quiet")
            self.step("saved")
            self.assertEqual(json.loads(self.note.read_text())["step"], n)
        data = json.loads(self.state.read_text())
        data["items"]["a"]["due"] = 0
        self.state.write_text(json.dumps(data))
        self.step("idle")

    def force_due(self):
        data = json.loads(self.state.read_text())
        data["items"]["a"]["due"] = 0
        self.state.write_text(json.dumps(data))

    def test_reoffer(self):
        self.put("同一份")
        self.step("saved")
        self.step("idle")
        self.src.unlink()
        self.note.unlink()
        self.put("同一份")
        self.force_due()
        self.step("saved")
        self.assertEqual(json.loads(self.note.read_text())["step"], 1)
        self.put("quiet")
        self.step("quiet")
        self.step("idle")
        self.src.unlink()
        self.put("quiet")
        self.step("quiet")
        self.assertEqual((self.models / "calls").read_text().count("ceo"), 4)

    def test_bad_note_isolated(self):
        for fault in ("missing_note", "error"):
            self.put(fault)
            self.step("saved")
            if fault == "missing_note":
                self.note.unlink()
            else:
                self.note.write_text("{")
            self.force_due()
            self.step(fault)
            extra = self.src.with_name("z.md")
            extra.write_text("下一份" + fault)
            extra.chmod(0o600)
            self.step("saved")
            self.step("idle")

    def test_change_busy(self):
        self.put("change")
        self.step("changed")
        self.put("busy")
        self.step("busy")
        self.step("backoff")
        self.step("busy", "status")
        self.assertFalse(self.note.exists())

    def test_error(self):
        self.put("fail")
        self.step("unavailable")
        self.step("backoff")
        self.assertNotIn("private", self.state.read_text())

    def test_interrupted(self):
        self.put("crash")
        p = self.execute([str(self.root / "learn"), "once", "--skip-hid"])
        self.assertEqual(p.returncode, 42)
        self.step("uncertain")
        self.step("idle")
        self.assertEqual((self.models / "calls").read_text(), "ceo\n")

    def test_boundaries(self):
        self.assertNotEqual(self.execute(self.cmd).returncode, 0)
        job = plistlib.loads((self.root / "agent.plist").read_bytes())
        self.assertEqual(job["ProgramArguments"], [str(self.root / "learn"), "once"])
        self.src.symlink_to(self.root / "config.json")
        self.step("idle")
        self.src.unlink()
        for text in (" ", "文"*5334):
            self.put(text)
            self.step("idle")
        self.put("ok")
        self.note.symlink_to(self.root / "config.json")
        self.step("error")
        self.assertFalse((self.models / "calls").exists())

    def test_idle_lock(self):
        import os
        fd = os.open(self.root, os.O_RDONLY)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX)
            self.step("locked")
        finally:
            os.close(fd)
        module = runpy.run_path(str(self.root / "learn"))
        run = module["run"]
        run.__globals__["idle"] = lambda: False
        self.put("ok")
        previous = os.umask(0o077)
        try:
            self.assertEqual(run(self.root, False, None, RuntimeError), "active")
        finally:
            os.umask(previous)
