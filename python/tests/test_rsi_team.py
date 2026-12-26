"""Synthetic, private six-team installation. No HTTP server or real host."""
import json
import os
from pathlib import Path
import runpy
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
from uuid import uuid4

SRC = Path(__file__).resolve().parents[2]
RESULT = dict(change="合并", metric="次数", before=3, after=1)


class TeamTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name).resolve()
        self.home = self.base/"web"
        self.home.mkdir(mode=0o700)
        (self.home/"sources").mkdir(mode=0o700)
        shutil.copyfile(SRC/"scripts/rsi_team.py", self.home/"rsi_team.py")
        shutil.copyfile(SRC/"python/src/codex_team_context/rsi_capture.py",self.home/"rsi_capture.py")
        self.reg = self.base/"registry.json"
        self.cfg = self.home/"config.json"
        self.rows, self.roots, self.ids = [], {}, []
        for i in range(6):
            name = "Demo-"+str(i)
            root = self.home/"sources"/name
            root.mkdir(mode=0o700)
            self.roots[name] = str(root)
            leader, thread = "M"+str(i), str(uuid4())
            self.ids.append(thread)
            member = dict(id=leader,role="Manager",lifecycle="active",
                          binding=dict(threadId=thread,hostId="local",revision=1))
            self.rows.append(dict(id=name,name=name,leaderMemberId=leader,members=[member],
                                  runtime=dict(statePath="never-open")))
        self.config = dict(roots=self.roots,registry=str(self.reg),runtimeTeam="Demo-0",port=20800)
        self.save()
        self.session = runpy.run_path(str(self.home/"rsi_team.py"))["session"]
        ctx=patch.dict(os.environ,{"CODEX_THREAD_ID":self.ids[0]},clear=True)
        ctx.start()
        self.addCleanup(ctx.stop)

    def save(self):
        for path, obj in [(self.reg,dict(teams=self.rows)),(self.cfg,self.config)]:
            path.write_text(json.dumps(obj))
            path.chmod(0o600)

    def child(self, i, script):
        code='import sys;sys.path.append(sys.argv[1]);import rsi_team\n'+script
        return subprocess.run([sys.executable,"-IBS","-c",code,self.home],cwd=self.base,
                              env=dict(HOME=str(self.base),CODEX_THREAD_ID=self.ids[i]),
                              capture_output=True,check=True,timeout=10)

    def board(self):
        code='import sys,runpy,json;a=runpy.run_path(sys.argv[1]);print(json.dumps(a["snapshot"](json.loads(sys.argv[2]))))'
        return json.loads(subprocess.check_output([sys.executable,"-IBS","-c",code,
            SRC/"scripts/rsi_board_data.py",json.dumps(self.config)],env={"HOME":str(self.base)}))

    def test_six_teams(self):
        for i in range(6):
            os.environ["CODEX_THREAD_ID"]=self.ids[i]
            job=self.session("r1")
            job.run("x","合成",lambda:RESULT)
            job.usage("x","meter-"+str(i),"本地",dict(input_tokens=i,cached_tokens=0,output_tokens=2),complete=True)
            self.child(i,'''
job=rsi_team.session("r1",feedback=lambda *a:[dict(op="decide",actor="manager",ref="proof",note="合格",decision="keep")])
job.run("x","合成",lambda:1/0)
job.sync("x")
''')
        board=self.board()
        self.assertEqual(len(board["items"]),6)
        self.assertEqual({x["team"]:x["tokens"]["total"] for x in board["items"]},
                         {"Demo-"+str(i):i+2 for i in range(6)})
        self.assertTrue(all(x["decision"]=="keep" for x in board["items"]))

    def test_revoked_in_flight(self):
        job=self.session("r1")
        def trial():
            self.rows[0]["members"][0]["lifecycle"]="inactive"
            self.save()
            return RESULT
        with self.assertRaises(PermissionError):
            job.run("x","进行中",trial)
        self.assertEqual(self.board()["items"][0]["stage"],"plan")
        self.rows[0]["members"][0]["lifecycle"]="active"
        self.rows[0]["members"][0]["binding"]["revision"]=2
        self.save()
        with self.assertRaises(PermissionError):
            job.finish("x",RESULT)
        self.child(0,'j=rsi_team.session("r1");j.run("x","进行中",lambda:1/0);j.finish("x",{"change":"恢复"})')
        self.assertIsNone(self.board()["items"][0]["decision"])

    def test_switched(self):
        job=self.session("r1")
        job.run("x","合成",lambda:RESULT)
        os.environ["CODEX_THREAD_ID"]=self.ids[1]
        for op in [lambda:job.run("y","拒绝",self.fail),lambda:job.finish("x",RESULT),
                   lambda:job.usage("x","r","本地",{"total_tokens":1}),lambda:job.sync("x")]:
            with self.assertRaises(PermissionError):
                op()
        self.assertEqual(self.board()["items"][0]["tokens"]["coverage"],"missing")

    def test_identity(self):
        with self.assertRaises(TypeError):
            self.session("r1",team="Demo-1")
        first=self.rows[0]["members"][0]
        for obj,k,v in [(first,"role","manager"),(first,"lifecycle","Active"),
                        (first["binding"],"hostId","LOCAL"),(self.rows[0],"leaderMemberId","m0"),
                        (self.rows[1]["members"][0]["binding"],"threadId",self.ids[0]),
                        (self.roots,"Demo-0",self.roots["Demo-1"])]:
            old=obj[k]
            obj[k]=v
            self.save()
            with self.assertRaises(PermissionError) as err:
                self.session("r1")
            self.assertNotIn(self.ids[0],str(err.exception))
            obj[k]=old
        del self.roots["Demo-0"]
        self.save()
        with self.assertRaises(PermissionError):
            self.session("r1")

    def test_private(self):
        root=Path(self.roots["Demo-0"])
        for p in [self.cfg,self.reg,root,self.home,root.parent]:
            old=p.stat().st_mode
            p.chmod(0o755)
            with self.assertRaises(PermissionError):
                self.session("r1")
            p.chmod(old)
        root.rename(self.base/"other")
        root.symlink_to(self.base/"other")
        with self.assertRaises(PermissionError):
            self.session("r1")

    def test_drift_and_links(self):
        lib=self.home/"rsi_capture.py"
        lib.write_text("raise RuntimeError()")
        with self.assertRaises(PermissionError):
            self.session("r1")
        shutil.copyfile(SRC/"python/src/codex_team_context/rsi_capture.py",lib)
        self.reg.rename(self.base/"reg")
        self.reg.symlink_to(self.base/"reg")
        with self.assertRaises(PermissionError):
            self.session("r1")

    def test_feedback_rebind(self):
        def verified(*args):
            self.rows[0]["members"][0]["binding"]["threadId"]=str(uuid4())
            self.save()
            return [dict(op="decide",actor="manager",note="合成",ref="test",decision="keep")]
        job=self.session("r1",feedback=verified)
        with self.assertRaises(PermissionError):
            job.run("x","试验",lambda:RESULT)
        item,=self.board()["items"]
        self.assertEqual(item["stage"],"measure")
        self.assertIsNone(item["decision"])

    def test_duplicate_or_foreign(self):
        self.rows[1]["members"][0]["binding"].update(threadId=self.ids[0],hostId="other")
        self.save()
        with self.assertRaises(PermissionError):
            self.session("r1")
        os.environ.pop("CODEX_THREAD_ID")
        with self.assertRaises(PermissionError):
            self.session("r1")

    def test_registry_parent_permissions(self):
        parent=self.base/"registration"
        parent.mkdir()
        self.reg=parent/"registry.json"
        self.config["registry"]=str(self.reg)
        self.save()
        parent.chmod(0o755)
        job=self.session("r1")
        self.assertEqual(job.run("x","对照",lambda:RESULT)["stage"],"measure")
        self.assertEqual(self.reg.stat().st_mode & 0o777,0o600)
        self.assertEqual(parent.stat().st_mode & 0o777,0o755)
        for mode in (0o775,0o777):
            parent.chmod(mode)
            with self.assertRaises(PermissionError):
                self.session("r1")
            with self.assertRaises(PermissionError):
                job.run("y","拒绝",self.fail)
        parent.chmod(0o755)
        for path in (self.reg,self.cfg,self.home,self.home/"sources",Path(self.roots["Demo-0"])):
            old=path.stat().st_mode
            path.chmod(0o755)
            with self.assertRaises(PermissionError):
                self.session("r1")
            path.chmod(old)
        alias=self.base/"alias"
        alias.symlink_to(parent)
        self.config["registry"]=str(alias/self.reg.name)
        self.save()
        with self.assertRaises(PermissionError):
            self.session("r1")
