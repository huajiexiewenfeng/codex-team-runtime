import fcntl
from pathlib import Path
import plistlib
from types import SimpleNamespace
import tempfile
import unittest
from unittest.mock import patch

from codex_team_context import local_resident as r


class Resident(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name).resolve()
        for name in ("inbox","library","agents"):
            (self.home/name).mkdir()
        (self.home/"Founder.md").write_text("目标")
        self.library = self.home/"library"/"a.md"
        self.library.write_text("测试资料")
        self.note = self.home/"inbox"/"question.md"
        self.calls = []
        self.busy = False
        self.idle = 120

    def watcher(self):
        def health(home):
            return {role:dict(busy=self.busy) for role in ("ceo","liaison")}
        def chat(home,role,system,prompt,**kw):
            self.calls.append((role,system,prompt))
            return "本地结论"
        return r.Watch(self.home,health,chat,lambda:self.idle)

    def test_read_once(self):
        w = self.watcher()
        self.idle = 119
        self.assertEqual(w.tick(),("active",5))
        self.assertFalse(self.calls)
        self.idle = 120
        self.assertEqual(w.tick(),("research",5))
        self.assertIn("本地结论",(self.home/"Research.md").read_text())
        self.assertFalse(list((self.home/"inbox").iterdir()))
        self.assertEqual(self.watcher().tick(),("idle",5))
        self.assertEqual(len(self.calls),2)
        self.assertIn("测试资料",self.calls[0][2])
        self.assertIn("本地结论",self.calls[1][2])
        self.note.write_text("后续提问")
        self.assertEqual(self.watcher().tick()[0],"work")
        self.assertIn("previousResearch",self.calls[-1][2])

    def test_foreground(self):
        w = self.watcher()
        self.note.write_text("新任务")
        self.idle = 0
        self.assertEqual(w.tick()[0],"work")
        self.assertEqual(len(self.calls),3)
        (self.home/"Founder.md").write_text("修正")
        self.assertEqual(w.tick()[0],"work")
        self.idle = 130
        self.assertEqual(w.tick()[0],"research")
        self.assertIn("修正",self.calls[-1][2])
        self.assertIn("测试资料",self.calls[-1][2])

    def test_review_quiet(self):
        self.library.unlink()
        self.note.write_text("问题")
        w = self.watcher()
        self.assertEqual(w.tick()[0],"work")
        w.chat = lambda *a,**k:"安静"
        self.assertEqual(w.tick()[0],"quiet")
        self.assertEqual(self.watcher().tick()[0],"idle")

    def test_busy(self):
        w = self.watcher()
        self.busy = True
        self.assertEqual(w.tick(),("busy",10))
        with patch.object(w,"health",side_effect=ValueError):
            self.assertEqual(w.tick(),("error",20))
        for _ in range(8):
            w.tick()
        self.assertEqual(w.delay,120)
        self.assertFalse(self.calls)
        self.busy = False
        self.note.write_text("新任务")
        self.assertEqual(w.tick(),("work",5))

    def test_interrupt(self):
        w = self.watcher()
        def arrival(*args,**kw):
            self.note.write_text("抢先")
            return "回复"
        w.chat = arrival
        self.assertEqual(w.tick()[0],"busy")
        self.assertFalse((self.home/".research.json").exists())
        self.assertEqual(self.watcher().tick()[0],"work")

    def test_controller(self):
        folder = self.home/"agents"
        desired = r.spec(self.home)
        name = desired["Label"]+".plist"
        dest = folder/name
        (self.home/name).write_bytes(plistlib.dumps(desired))
        changes = []
        def fake(op,*args):
            if op == "print":
                return SimpleNamespace(returncode=0 if len(changes)==1 else 113,stdout="path = "+str(dest))
            changes.append(op)
            return SimpleNamespace(returncode=0)
        def run(action):
            return r.manage(self.home,action,folder,fake)
        dest.write_text("other")
        for action in ("start","stop"):
            with self.assertRaises(ValueError):
                run(action)
        self.assertEqual(dest.read_text(),"other")
        dest.unlink()
        self.assertEqual(run("start"),"loaded")
        self.assertEqual(run("start"),"loaded")
        with self.assertRaises(ValueError):
            r.manage(self.home,"stop",folder,lambda *a:SimpleNamespace(returncode=0,stdout="path = other"))
        self.assertEqual(run("stop"),"absent")
        self.assertEqual(run("stop"),"absent")
        self.assertEqual(changes,["bootstrap","bootout"])
        self.assertFalse(dest.exists())

    def test_singleton(self):
        with (self.home/".resident.lock").open("wb") as lock:
            fcntl.flock(lock,fcntl.LOCK_EX)
            with self.assertRaises(BlockingIOError):
                r.serve(self.home)

    def test_volume_bootstrap(self):
        home = self.home/'volume $(false) with spaces'
        spec = r.spec(home)
        for key in ("StandardOutPath","StandardErrorPath"):
            self.assertEqual(spec[key],"/dev/null")
        args = spec["ProgramArguments"]
        self.assertEqual(args[:3],["/bin/zsh","-f","-c"])
        self.assertEqual(args[4:],[spec["Label"],str(home/"resident.sh")])
        self.assertNotIn(str(home),args[3])
        self.assertIn('/bin/sleep 60',args[3])
        self.assertIn('exec /bin/sh "$1" serve',args[3])

    def test_private_log(self):
        path = self.home/".resident.log"
        with patch("builtins.print") as output:
            r.log_state(self.home,"idle")
            r.log_state(self.home,"work")
            output.assert_not_called()
        self.assertEqual(path.stat().st_mode & 0o777,0o600)
        self.assertEqual([line.split()[1] for line in path.read_text().splitlines()],["idle","work"])
        self.assertRegex(path.read_text(),r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\+00:00 idle\n")
        path.unlink()
        path.symlink_to(self.home/"Founder.md")
        r.log_state(self.home,"error")
        self.assertEqual((self.home/"Founder.md").read_text(),"目标")
        with patch.object(r.os,"open",side_effect=PermissionError):
            r.log_state(self.home,"error")

    def test_original_over_summary(self):
        import json
        w = self.watcher()
        w.chat = lambda *a, **k: "没有提供明细"
        self.assertEqual(w.tick()[0], "research")
        self.note.write_text("较早批次")
        self.assertEqual(w.tick()[0], "work")
        self.note.unlink()
        for i in range(4):
            (self.home/"inbox"/f"{i}.md").write_text(f"原件明细 {i}")
        self.assertEqual(w.tick()[0], "work")
        batch = r.load(self.home/".wiki.json")[-1]["inbox"]
        self.assertEqual(len(batch),4)
        for path in (self.home/"inbox").glob("*.md"):
            path.unlink()
        (self.home/"Founder.md").write_text("目标修正")
        self.assertEqual(w.tick()[0], "work")
        w = self.watcher()
        self.assertEqual(w.tick()[0],"research")
        self.assertEqual([call[0] for call in self.calls],["liaison","ceo"])
        for _,system,prompt in self.calls:
            data = json.loads(prompt)
            self.assertEqual(data["recentInbox"],batch[-3:])
            for original in data["recentInbox"]:
                self.assertEqual(original["sha256"],r.wiki.digest(original["text"]))
                self.assertTrue(original["file"].startswith("inbox/"))
            self.assertEqual(data["previousResearch"][-1]["analysis"],"没有提供明细")
            self.assertIn("原文优先",system)
            self.assertIn("未见全文不能推断原件缺项",system)
        self.assertEqual(self.watcher().tick()[0],"idle")

    def test_quiet_boundary(self):
        for i,reply in enumerate(("安静。没有新事实","安静：无需复核","安静期有问题")):
            self.library.write_text(str(i))
            w = self.watcher()
            roles = []
            def chat(home,role,*a,**kw):
                roles.append(role)
                return reply
            w.chat = chat
            self.assertEqual(w.tick()[0],"quiet" if i < 2 else "research")
            self.assertEqual(roles,["liaison"] if i < 2 else ["liaison","ceo"])
            self.assertEqual(self.watcher().tick()[0],"idle")
