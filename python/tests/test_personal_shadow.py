import json
import os
from pathlib import Path
import plistlib
import runpy
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

BASE = Path(__file__).resolve().parents[2]
UTC = "2026-12-12T05:01:02.009Z"
A,B,C = [x*64 for x in "abc"]


def event(sha=A,at=UTC):
    return dict(type="submit",id="secret-id",at=at,submission=dict(
        taskId="hidden",artifacts=[dict(path="/private/clip.MP4",sha256=sha)]))


class Observer(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        base = Path(temp.name).resolve()
        self.root = base/"private space"
        self.src = base/"team/state.json"
        self.src.parent.mkdir()
        self.write(event())
        self.args = [sys.executable,"-IBS",BASE/"scripts/install_shadow.py",
                     "--state",self.src,"--team","demo","--start",UTC,"--root",self.root]
        self.label = subprocess.check_output(self.args,text=True).strip()
        self.index = self.root/"index.json"

    def write(self,*events):
        self.src.write_text(json.dumps(dict(team=dict(id="demo"),events=events)))

    def cli(self,cmd,data=None,code=0):
        p = subprocess.run([self.root/"shadow",cmd],input=json.dumps(data),text=True,
                           capture_output=True)
        self.assertEqual(p.returncode,code,(p.stdout,p.stderr))
        return json.loads(p.stdout)

    def test_install(self):
        for f in self.root.iterdir():
            self.assertEqual(f.stat().st_mode&0o777,0o700 if f.name=="shadow" else 0o600)
        job = plistlib.loads((self.root/(self.label+".plist")).read_bytes())
        self.assertEqual(job["StartInterval"],300)
        self.assertEqual(job["ProgramArguments"][-2:],[str(self.root/"shadow"),"once"])
        for target in (self.root,self.src.parent/"bad"):
            self.assertNotEqual(subprocess.run(self.args[:-1]+[target],capture_output=True).returncode,0)
        self.assertEqual(self.cli("status",code=2)["error"],"not_scanned")

    def test_late_and_private(self):
        self.write(event(B,"2026-12-13T00:00:00Z"),event(C,"2026-12-11T00:00:00Z"),
                   dict(type="approve",text="private"))
        self.assertEqual(self.cli("once")["pending"],1)
        self.write(event(),event(),event(B))
        before = self.src.read_bytes()
        for _ in range(2):
            self.assertEqual(self.cli("once")["pending"],2)
        self.assertEqual(self.src.read_bytes(),before)
        self.assertEqual([e["sha256"] for e in self.cli("pending")["items"]],[A,B])
        for word in ("private","secret-id","hidden","clip","demo"):
            self.assertNotIn(word,self.index.read_text())

    def test_mark_atomic(self):
        self.write(event(),event(B))
        self.cli("once")
        req = dict(proof=C,videos=[A,B])
        self.cli("mark",dict(proof=C,videos=[A,C]),2)
        self.assertEqual(self.cli("status")["pending"],2)
        self.assertFalse(self.cli("mark",req)["replay"])
        old = self.index.read_bytes()
        self.assertTrue(self.cli("mark",dict(proof=C,videos=[B,A]))["replay"])
        for bad in ([A],[B,B],[]):
            self.cli("mark",dict(proof=C,videos=bad),2)
        self.cli("mark",dict(proof=B,videos=[A]),2)
        self.assertEqual(old,self.index.read_bytes())
        self.assertEqual(self.cli("once")["pending"],0)

    def test_fractional_start_and_mime(self):
        e = event()
        e["submission"]["artifacts"] = [dict(type="video/mp4",sha256=A)]
        self.write(e,event(B,"2026-12-12T05:01:02.01+00:00"),
                   event(C,"2026-12-12T05:01:02.00899Z"))
        self.assertEqual(self.cli("once")["pending"],2)
        self.assertEqual(self.cli("status")["unresolved"],0)

    def test_unresolved(self):
        e = event()
        e["submission"]["artifacts"] += [dict(path="clip",mimeType="video/mp4",sha256=B),
                                         dict(path="notes.md"),None,dict(path="x.mov")]
        self.write(e,event(at="bad"),dict(type="submit",at=UTC))
        report = self.cli("once")
        self.assertEqual((report["pending"],report["unresolved"]),(2,4))

    def test_unavailable(self):
        self.cli("once")
        saved = self.src.rename(self.src.with_suffix(".backup"))
        self.assertEqual(self.cli("once",code=2)["error"],"source_unavailable")
        self.src.symlink_to(saved)
        self.cli("once",code=2)
        self.src.unlink()
        os.link(saved,self.src)
        self.cli("once",code=2)
        self.src.unlink()
        for raw in ('{"team":{"id":"other"},"events":[]}',"NaN",
                    '{"team":{"id":"demo"},"events":[],"events":[]}'):
            self.src.write_text(raw)
            self.assertEqual(self.cli("once",code=2)["pending"],1)
        self.write(event(B))
        self.assertEqual(self.cli("once")["pending"],2)

    def test_drift_cache_and_lock(self):
        import fcntl
        api = runpy.run_path(str(self.root/"shadow"))
        once = api["operate"]
        def drift(doc,cfg):
            self.write(event(B),event())
            return api["collect"](doc,cfg)
        with patch.dict(once.__globals__,collect=drift):
            self.assertFalse(once(self.root,"once")["ok"])
        self.assertEqual(self.cli("status",code=2)["pending"],0)
        self.cli("once")
        with patch.dict(once.__globals__,collect=None):
            self.assertTrue(once(self.root,"once")["ok"])
        fd = os.open(self.root,os.O_RDONLY)
        try:
            fcntl.flock(fd,fcntl.LOCK_EX)
            self.cli("once",code=2)
        finally:
            os.close(fd)


if __name__=="__main__":
    unittest.main()
