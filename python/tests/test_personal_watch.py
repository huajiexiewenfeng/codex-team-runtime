import contextlib
import fcntl
import io
import json
import os
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
from uuid import uuid4

BASE = Path(__file__).resolve().parents[2]


class Foreground(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        base = Path(tmp.name).resolve()
        self.org, self.root = base/"org", base/"C space"
        self.thread = {role:str(uuid4()) for role in ("ceo","liaison","manager")}
        for directory in (self.org,self.org/"bin",self.org/"data",self.org/"lib"):
            directory.mkdir(mode=0o700)
        wiki = self.org/"bin/wiki"
        wiki.write_bytes(b"#!/usr/bin/python3 -IBS\n"+
                         (BASE/"python/src/codex_team_context/personal_host.py").read_bytes())
        wiki.chmod(0o700)
        binding = self.org/"binding.json"
        binding.write_text(json.dumps(dict(threads=self.thread)))
        binding.chmod(0o600)
        self.state = base/"fake/state.json"
        self.state.parent.mkdir()
        event = dict(type="submit",id="secret",at="2026-01-01T00:00:00Z",
                     submission=dict(taskId="private",artifacts=[
                         dict(path="/secret/video.mp4",sha256="b"*64)]))
        self.state.write_text(json.dumps(dict(team=dict(id="demo"),events=[event])))
        subprocess.run([sys.executable,"-IBS",BASE/"scripts/install_shadow.py",
                        "--state",self.state,"--team","demo","--start",event["at"],
                        "--root",self.root],capture_output=True,check=True)
        self.before = {p:p.read_bytes() for p in self.root.iterdir()}
        self.install()
        self.watch = self.root/"watch"

    def install(self, expected=0):
        p = subprocess.run([sys.executable,"-IBS",BASE/"scripts/install_watch.py",
                            "--root",self.root,"--org",self.org],
                           env={"CODEX_THREAD_ID":self.thread["manager"]},capture_output=True)
        self.assertEqual(p.returncode,expected,p.stderr)

    def cli(self, role, cmd, rc=0):
        p = subprocess.run([self.watch,cmd],capture_output=True,timeout=5,
                           env={"CODEX_THREAD_ID":self.thread.get(role,"unknown")})
        self.assertEqual(p.returncode,rc,p.stdout)
        self.assertFalse(p.stderr)
        obj = json.loads(p.stdout)
        self.assertLessEqual(set(obj),{"ok","error","lastSuccess","pending","unresolved"})
        for key in (b"secret",b"bbbbbbbb",b"demo",b"/",b"private"):
            self.assertNotIn(key,p.stdout)
        return obj

    def test_roles_independent_refresh(self):
        before = self.state.read_bytes()
        self.assertEqual(self.cli("ceo","status",2)["error"],"not_scanned")
        self.assertEqual(self.cli("liaison","refresh")["pending"],1)
        self.assertEqual(self.cli("ceo","refresh")["pending"],1)
        self.state.unlink()
        self.assertEqual(self.cli("liaison","status")["pending"],1)
        obj = self.cli("ceo","refresh",2)
        self.assertEqual(obj["error"],"source_unavailable")
        self.assertEqual(obj["pending"],1)
        self.state.write_bytes(before)
        self.assertTrue(self.cli("liaison","refresh")["ok"])
        self.assertEqual(before,self.state.read_bytes())

    def test_identity_and_commands(self):
        for role,cmd in (("manager","refresh"),("unknown","status"),("ceo","run"),
                         ("liaison","mark"),("ceo","pending"),("ceo","status;exit")):
            self.cli(role,cmd,2)
        for path,raw in self.before.items():
            self.assertEqual(path.read_bytes(),raw)

    def test_install_and_tamper(self):
        self.install(1)
        self.assertEqual(self.watch.stat().st_mode&0o777,0o700)
        for path in (self.org/"bin/wiki",self.root/"shadow",self.root/"source.json"):
            old = path.read_bytes()
            path.write_bytes(old+b" ")
            self.cli("ceo","refresh",2)
            path.write_bytes(old)
        backup = (self.root/"shadow").rename(self.root/"copy")
        (self.root/"shadow").symlink_to(backup)
        self.cli("liaison","refresh",2)
        self.watch.unlink()
        self.install(1)

    def test_loop_with_fake_sleep(self):
        api = runpy.run_path(str(self.watch))
        def run():
            api["run"](self.root,self.org,api["PINS"],api["OWNER"],"run")
        with patch.dict(os.environ,CODEX_THREAD_ID=self.thread["manager"]):
            with self.watch.open("rb") as f:
                fcntl.flock(f,fcntl.LOCK_EX)
                with self.assertRaises(BlockingIOError):
                    run()
            for _ in range(2):
                out = io.StringIO()
                with contextlib.redirect_stdout(out), patch("time.sleep",side_effect=[None,KeyboardInterrupt]) as sleep:
                    with self.assertRaises(KeyboardInterrupt):
                        run()
                self.assertEqual([c.args for c in sleep.call_args_list],[(300,),(300,)])
                self.assertEqual(json.loads(out.getvalue())["pending"],1)
        self.assertEqual(self.cli("ceo","status")["pending"],1)


if __name__ == "__main__":
    unittest.main()
