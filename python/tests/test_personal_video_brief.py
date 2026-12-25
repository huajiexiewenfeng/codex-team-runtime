"""Synthetic CEO, personal wiki and local observer. No live inputs."""
import hashlib
import json
import os
from pathlib import Path
import runpy
import subprocess
import sys
import unittest
from unittest.mock import patch

import test_personal_daily as fixture

SRC = fixture.SRC
DAILY = SRC/"python/src/codex_team_context/personal_daily.py"


class VideoBrief(unittest.TestCase):
    save = fixture.Daily.save
    call = fixture.Daily.call

    def setUp(self):
        fixture.Daily.setUp(self)
        self.root = self.learn.parent/"observer space"
        self.source = self.learn.parent/"synthetic/state.json"
        self.source.parent.mkdir(mode=0o700)
        event = dict(type="submit",id="opaque",at="2026-01-01T00:00:00Z",
                     submission=dict(taskId="secret-task",artifacts=[
                         dict(path="/fake/never-open.mp4",sha256="b"*64)]))
        self.save(self.source,json.dumps(dict(team=dict(id="demo"),events=[event])))
        self.invoke("install_shadow","--state",self.source,"--team","demo",
                    "--start",event["at"],"--root",self.root)
        self.invoke("install_watch","--root",self.root,"--org",self.org)
        self.watch = self.root/"watch"
        self.pin = hashlib.sha256(self.watch.read_bytes()).hexdigest()
        self.assertTrue(self.call(self.put,bin="wiki")["ok"])

    def invoke(self,script,*args,rc=0):
        p = subprocess.run([sys.executable,"-IBS",SRC/"scripts"/(script+".py"),*args],
                           env={"CODEX_THREAD_ID":self.roles["manager"]},
                           cwd="/",capture_output=True,timeout=10)
        self.assertEqual(p.returncode,rc,p.stderr)

    def connect(self,rc=0,pin=None):
        self.invoke("connect_daily","--org",self.org,"--watch",self.watch,
                    "--sha256",pin or self.pin,rc=rc)

    def test_refresh_only(self):
        before = self.source.read_bytes()
        self.assertNotIn("video",self.call(dict(op="brief")))
        self.connect()
        self.assertFalse((self.org/"before-video").exists())
        index = self.root/"index.json"
        old = index.read_bytes()
        for role in ("manager","liaison"):
            self.assertFalse(self.call(dict(op="brief"),role)["ok"])
        for op in ("brief","query"):
            self.assertNotIn("video",self.call(dict(op=op,q="旧")))
        h = self.call(dict(op="offer",id="one",text="资料"))["source_sha256"]
        self.call(dict(op="remove",id="one",expected=h))
        self.assertEqual(index.read_bytes(),old)
        result = self.call(dict(op="brief"))
        video = result["video"]
        self.assertEqual(set(video),{"lastSuccess","pending","unresolved","ok","error"})
        self.assertTrue(video["ok"])
        self.assertEqual(video["pending"],1)
        self.assertNotIn("secret-task",json.dumps(result))
        self.assertEqual(self.source.read_bytes(),before)
        self.source.unlink()
        result = self.call(dict(op="brief"))
        self.assertEqual(result["items"][0]["snippet"],"旧结论")
        self.assertEqual(result["video"]["error"],"source_unavailable")
        self.assertIsNone(result["video"]["pending"])

    def test_refusal(self):
        self.connect(1,"0"*64)
        self.connect()
        self.connect(1)
        self.watch.write_bytes(self.watch.read_bytes()+b" ")
        self.assertFalse(self.call(dict(op="brief"))["video"]["ok"])
        copy = self.watch.rename(self.root/"copy")
        self.watch.symlink_to(copy)
        self.assertFalse(self.call(dict(op="brief"))["video"]["ok"])

    def test_upgrade(self):
        exe = self.org/"bin/daily"
        skill = self.org/"skills/ceo-session/SKILL.md"
        # Recreate the exact approved D pair by removing only the F additions.
        old = exe.read_text().replace("import signal\n","")
        old = old[:old.index("def video_receipt")]+old[old.index("def run(root,req)"):]
        old = old[:old.index('    config = root/"daily-video.json"')]+old[old.index("\n\nif __name__"):]
        exe.write_text(old.replace("result = query(root,cfg,learn,req)","return query(root,cfg,learn,req)"))
        skill.write_text(skill.read_text().split("\n### 视频交付概况")[0])
        before = (exe.read_bytes(),skill.read_bytes())
        keep = {p:p.read_bytes() for p in (self.org/"daily.json",self.org/"binding.json",
                                           self.org/"data/founder/roles.md",self.watch)}
        self.connect()
        for p,raw in keep.items():
            self.assertEqual(p.read_bytes(),raw)
        for name,raw in zip(("daily","SKILL.md"),before):
            self.assertEqual((self.org/"before-video"/name).read_bytes(),raw)
        self.assertTrue(self.call(dict(op="brief"))["video"]["ok"])

    def test_protocol(self):
        self.connect()
        module = runpy.run_path(str(DAILY))
        receipt = module["video_receipt"]
        good = dict(ok=True,error=None,pending=2,unresolved=0,lastSuccess="2026-01-01T00:00:00+00:00")
        for delta in (dict(extra="secret"),dict(pending=False),dict(unresolved=-1),
                      dict(lastSuccess=None),dict(error="secret"),dict(ok=1)):
            with self.assertRaises(ValueError):
                receipt(json.dumps(dict(good,**delta)).encode(),0)
        with patch.dict(os.environ,CODEX_THREAD_ID=self.roles["ceo"],UNRELATED="secret"), \
                patch("subprocess.Popen") as popen, patch("os.killpg") as kill:
            proc = popen.return_value.__enter__.return_value
            proc.communicate.side_effect = subprocess.TimeoutExpired("mock",4)
            result = module["refresh_video"](self.org/"daily-video.json")
            self.assertEqual(result["error"],"timeout")
            self.assertIsNone(result["pending"])
            kill.assert_called_once()
            self.assertEqual(popen.call_args.args[0],[str(self.watch),"refresh"])
            self.assertEqual(popen.call_args.kwargs["env"],{"CODEX_THREAD_ID":self.roles["ceo"]})
