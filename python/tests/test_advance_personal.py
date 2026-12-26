"""Synthetic native organization and private learning files only."""
import ast
import fcntl
import json
import os
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import patch
from argparse import Namespace

import test_personal_improve as fixture

sys.path.insert(0,str(fixture.SRC/"scripts"))
import advance_personal as app
sys.path.pop(0)


class Advance(unittest.TestCase):
    def setUp(self):
        self.addCleanup(os.umask,os.umask(0o077))
        f = self.f = fixture.Improve()
        self.addCleanup(f.doCleanups)
        f.setUp()
        self.base = f.org.parent/"private base"
        self.folder = self.base/"ceo-daily"
        for d in ("inbox","notes"):
            (self.folder/d).mkdir(parents=True)
        self.exe = self.folder/"learn"
        self.original = app.ship.HEADER+app.ship.source("personal_learning.py")
        self.exe.write_bytes(self.original)
        self.exe.chmod(0o700)
        self.root = self.base/".daily-advance"
        self.root.mkdir()
        self.env = dict(CODEX_THREAD_ID=f.ids["manager"],HOME=str(self.base),TMPDIR=str(self.base))
        self.key = "sample"
        self.token = None

    def cli(self,action,fail=False):
        args = [sys.executable,"-IBS",app.__file__,"--org",self.f.org,"--base",self.base,
                "--id",self.key,action,"--quiescent"]
        if self.token:
            args.extend(["--approved",self.token])
        p = subprocess.run(args,env=self.env,capture_output=True,timeout=15)
        self.assertEqual(p.returncode,int(fail),p.stdout+p.stderr)
        return json.loads(p.stdout)

    def prepare(self,field="FIRST",reviewer="liaison",valid=True):
        self.token = None
        self.work = self.root/self.key
        self.work.mkdir()
        self.prompt = self.work/"prompt.json"
        self.prompt.write_bytes(app.encode({field:"独立反证 "+self.key+"\n' + run() #"}))
        info = self.cli("preview")
        report = app.encode(dict(id=self.key,old=info["old"],new=info["new"],passed=True,evidence="合成对照通过"))
        (self.work/"tests.json").write_bytes(report)
        self.f.call(dict(fixture.PROPOSE,id=self.key),"ceo")
        self.f.call(dict(fixture.PLAN,id=self.key,original=info["old"]))
        self.f.call(dict(fixture.MEASURE,id=self.key,candidate=info["new"],proof=app.sha(report)))
        self.f.call(dict(fixture.REVIEW,id=self.key),reviewer)
        self.f.call(dict(fixture.DECIDE,id=self.key))
        inspected = self.cli("inspect",fail=not valid)
        if valid:
            self.token = inspected["approval"]
            (self.work/"approval.json").write_bytes(app.encode(inspected["manifest"]))

    def test_chain_and_replay(self):
        self.prepare()
        first = self.token
        self.cli("apply")
        self.assertTrue(self.cli("apply")["replay"])
        initial = self.exe.read_bytes()
        self.key = "second"
        self.prepare("REVIEW")
        self.cli("apply")
        self.cli("verify")
        tree = ast.parse(self.exe.read_bytes())
        for node in tree.body:
            if isinstance(node,ast.Assign) and node.targets[0].id in ("FIRST","REVIEW"):
                self.assertIsInstance(node.value,ast.Constant)
                self.assertIn("run()",node.value.value)
        second = self.token
        self.key,self.token = "sample",first
        self.cli("rollback",True)
        self.key,self.token = "second",second
        self.cli("rollback")
        self.assertEqual(self.exe.read_bytes(),initial)
        self.assertTrue(self.cli("rollback")["replay"])
        self.cli("apply",True)
        self.key,self.token = "sample",first
        self.cli("rollback")
        self.assertEqual(self.exe.read_bytes(),self.original)

    def test_refusals(self):
        self.prepare()
        for name in ("tests.json","approval.json","prompt.json"):
            path = self.work/name
            raw = path.read_bytes()
            path.write_text('{"SYSTEM":"变化"}')
            self.cli("apply",True)
            path.write_bytes(raw)
        with patch.dict(self.env,CODEX_THREAD_ID=self.f.ids["ceo"]):
            self.cli("apply",True)
        fd = os.open(self.folder,os.O_RDONLY)
        try:
            fcntl.flock(fd,fcntl.LOCK_EX)
            self.assertEqual(self.cli("apply",True)["reason"],"busy")
        finally:
            os.close(fd)
        state = self.folder/"state.json"
        state.write_text('{"items":{"a":{"pending":true}}}')
        self.cli("apply",True)
        state.unlink()
        self.exe.write_bytes(self.original+b" ")
        self.assertEqual(self.cli("apply",True)["reason"],"drift")
        self.exe.write_bytes(self.original)
        self.f.call(dict(op="withdraw",scope="shared",source="demo"),"ceo",tool="wiki")
        self.assertEqual(self.cli("apply",True)["reason"],"decision")
        self.assertEqual(self.exe.read_bytes(),self.original)

    def test_prompt_boundary_and_missing_decision(self):
        work = self.root/self.key
        work.mkdir()
        for invalid in ({"SYSTEM":"改"}, {"REVIEW":3}, {"FIRST":"a","REVIEW":"b"}, {"FIRST":""}):
            (work/"prompt.json").write_bytes(app.encode(invalid))
            self.cli("preview",True)
        (work/"prompt.json").write_bytes(app.encode({"REVIEW":"检查新建议"}))
        row = self.cli("preview")
        (work/"tests.json").write_bytes(app.encode(dict(id=self.key,old=row["old"],new=row["new"],
                                                        evidence="本地替身",passed=True)))
        self.cli("inspect",True)
        self.assertEqual(self.exe.read_bytes(),self.original)

    def test_real_status_error_restores(self):
        self.prepare()
        state = self.folder/"state.json"
        state.write_bytes(app.encode(dict(items={},last="unavailable")))
        reply = self.cli("apply",True)
        self.assertEqual(reply["reason"],"restored_preoperation")
        self.assertEqual(self.exe.read_bytes(),self.original)
        self.assertEqual(app.load(state.read_bytes())["last"],"unavailable")
        self.assertEqual(app.load((self.root/"ledger.json").read_bytes())["events"],{})

    def test_self_review(self):
        self.prepare(reviewer="ceo",valid=False)
        self.assertEqual(self.exe.read_bytes(),self.original)

    def test_restore(self):
        self.prepare()
        args = Namespace(org=self.f.org,base=self.base,id=self.key,action="apply",
                         approved=self.token,quiescent=True)
        with patch.dict(os.environ,self.env),patch.object(app,"status",side_effect=[None,ValueError()]):
            with self.assertRaisesRegex(app.ship.Refused,"restored_preoperation"):
                app.run(args)
        self.assertEqual(self.exe.read_bytes(),self.original)
        self.assertEqual(app.load((self.root/"ledger.json").read_bytes())["events"],{})
        self.cli("apply")
        self.f.call(dict(op="withdraw",scope="shared",source="demo"),"ceo",tool="wiki")
        self.cli("verify",True)
        self.cli("rollback")
        self.assertEqual(self.exe.read_bytes(),self.original)


if __name__=="__main__":
    unittest.main()
