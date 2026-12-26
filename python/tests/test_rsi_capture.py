"""Local snapshots and offline board projection, no server or model."""
import json
import os
from pathlib import Path
import runpy
import stat
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

SRC = Path(__file__).resolve().parents[2]
MODULE = SRC/"python/src/codex_team_context/rsi_capture.py"
Capture = runpy.run_path(str(MODULE))["Capture"]
RESULT = dict(change="仅合并重复行", sample="八组", scope="历史核验", guard="pass",
              metrics=[dict(name="写入", before=8, after=2, unit="次", direction="lower", denominator=8),
                       dict(name="等待", before=6, after=3, unit="秒")])
REVIEW = dict(op="review", actor="reviewer", note="复看同组", ref="review-1")
KEEP = dict(op="decide", actor="manager", decision="keep", note="保留试用", ref="decision-1")
USAGE = dict(input_tokens=40, input_tokens_details=dict(cached_tokens=10),
             output_tokens=12, output_tokens_details=dict(reasoning_tokens=4), total_tokens=52)


class CaptureTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name).resolve()
        self.root = self.base/"events"
        self.root.mkdir(mode=0o700)
        self.capture = Capture(self.root, "demo", "r1")
        registry = self.base/"registry.json"
        registry.write_text(json.dumps(dict(teams=[dict(id="demo", name="合成组")])))
        registry.chmod(0o600)
        self.config = dict(registry=str(registry), runtimeTeam="demo", roots={"demo":str(self.root)})
        self.env = dict(HOME=str(self.base),TMPDIR=str(self.base),PATH="/usr/bin:/bin")

    def board(self):
        code = 'import sys,json,runpy;print(json.dumps(runpy.run_path(sys.argv[1])["snapshot"](json.loads(sys.argv[2]))))'
        raw = subprocess.check_output([sys.executable,"-IBS","-c",code,
            SRC/"scripts/rsi_board_data.py",json.dumps(self.config)], env=self.env)
        return json.loads(raw)

    def child(self, code):
        return subprocess.Popen([sys.executable,"-IBS","-c",
            'import sys,runpy,os;C=runpy.run_path(sys.argv[1])["Capture"];root=sys.argv[2]\n'+code,
            MODULE,self.root],cwd=self.base,env=self.env)

    def test_run_feedback(self):
        def trial():
            row = self.board()["items"][0]
            self.assertIsNone(row["decision"])
            self.assertEqual(row["stage"],"plan")
            self.capture.usage("x","req1","本机",USAGE,complete=True)
            return dict(RESULT,decision="keep",actor="manager",history=[KEEP],tokens={"total":1},raw="hidden")
        self.capture.run("x","减少写入",trial)
        path, = self.root.glob("*.json")
        self.assertEqual(stat.S_IMODE(path.stat().st_mode),0o600)
        self.assertNotIn("hidden",path.read_text())
        before = path.stat().st_ino
        self.capture.run("x","减少写入",self.fail)
        self.capture.finish("x",RESULT)
        self.capture.usage("x","req1","本机",dict(prompt_tokens=40,completion_tokens=12,
            prompt_tokens_details={"cached_tokens":10},completion_tokens_details={"reasoning_tokens":4}),complete=True)
        self.assertEqual(path.stat().st_ino,before)
        board = self.board()
        self.assertEqual(board["teams"][0]["state"],"historical")
        row, = board["items"]
        self.assertIsNone(row["decision"])
        self.assertEqual((row["before"],row["after"],len(row["metrics"])),(8,2,2))
        self.assertEqual(row["tokens"],dict(total=52,input=40,output=12,cached=10,
                                             sources=["本机"],coverage="complete"))
        child = self.child('C(root,"demo","r1",lambda *a: '+repr([REVIEW,KEEP])+').sync("x")')
        self.assertEqual(child.wait(timeout=10),0)
        self.assertEqual(self.board()["items"][0]["decision"],"keep")
        events=[REVIEW,KEEP,dict(KEEP,decision="withdraw",ref="decision-2",note="复测撤回")]
        host=Capture(self.root,"demo","r1",lambda *a: events)
        host.sync("x")
        host.sync("x")
        row=self.board()["items"][0]
        self.assertEqual(row["decision"],"withdraw")
        self.assertEqual(len(row["history"]),5)
        events.append(dict(KEEP,ref="decision-3"))
        with self.assertRaises(ValueError):
            host.sync("x")

    def test_verified_feedback_only(self):
        events=[REVIEW,KEEP]
        host=Capture(self.root,"demo","r1",lambda *a: events)
        self.assertEqual(host.run("y","合并",lambda: RESULT)["decision"],"keep")
        for bad in (dict(KEEP,actor="worker"),dict(KEEP,ref=""),dict(KEEP,note="不同意见"),
                    dict(KEEP,op="review"),dict(KEEP,ref="/private/file")):
            events[:]=[bad]
            with self.assertRaises(ValueError):
                host.sync("y")
        self.assertEqual(self.board()["items"][0]["reason"],KEEP["note"])

    def test_exception_and_recovery(self):
        with self.assertRaises(ZeroDivisionError):
            self.capture.run("x","失败",lambda:1/0)
        self.assertEqual(self.capture.run("x","失败",self.fail)["stage"],"plan")
        self.assertEqual(self.board()["items"][0]["tokens"]["coverage"],"missing")
        self.capture.finish("x",RESULT)
        with self.assertRaises(ValueError):
            self.capture.finish("x",dict(RESULT,change="不同"))
        with self.assertRaises(ValueError):
            self.capture.run("x","另一个标题",self.fail)

    def test_exit(self):
        child=self.child('C(root,"demo","r1").run("x","中断",lambda:os._exit(17))')
        self.assertEqual(child.wait(timeout=10),17)
        self.assertEqual(self.capture.run("x","中断",self.fail)["stage"],"plan")
        self.assertEqual(len(self.board()["items"]),1)

    def test_concurrency(self):
        code = '''
def work():
    with open("calls","a") as f:
        f.write("1")
    return {"change":"合成试验"}
C(root,"demo","r1").run("z","去重",work)
'''
        workers=[self.child(code) for _ in range(5)]
        self.assertEqual([p.wait(timeout=10) for p in workers],[0]*5)
        self.assertEqual((self.base/"calls").read_text(),"1")
        self.assertEqual(len(self.board()["items"]),1)

    def test_usage_conflicts(self):
        for rnd in ("r1","r2"):
            cap=Capture(self.root,"demo",rnd)
            cap.run("x","同名",lambda:RESULT)
            cap.usage("x","shared1","本地",USAGE)
        self.capture.usage("x","extra","本地",dict(total_tokens=8))
        rows=self.board()["items"]
        self.assertEqual(len(rows),2)
        self.assertEqual({r["tokens"]["total"] for r in rows},{8,None})
        self.assertTrue(all(r["tokens"]["coverage"]=="conflict" for r in rows))
        for bad in (dict(total_tokens=9),dict(USAGE,total_tokens=55),dict(USAGE,cached_tokens=42),
                    dict(USAGE,reasoning_tokens=14),dict(USAGE,prompt_tokens=2),dict(total_tokens=False)):
            with self.assertRaises(ValueError):
                self.capture.usage("x","extra","本地",bad)

    def test_rejected(self):
        for title in ("../private","https://invalid","密钥","sk-test"):
            with self.assertRaises(ValueError):
                self.capture.run("x",title,self.fail)
        with patch("os.replace",side_effect=OSError):
            with self.assertRaises(OSError):
                self.capture.run("x","断写",self.fail)
        self.assertFalse(list(self.root.iterdir()))
        self.capture.run("x","安全",lambda:RESULT)
        path,=self.root.glob("*.json")
        path.chmod(0o644)
        with self.assertRaises(ValueError):
            self.capture.run("x","安全",self.fail)
        path.unlink()
        path.symlink_to(self.base/"registry.json")
        with self.assertRaises(ValueError):
            self.capture.run("x","安全",self.fail)

    def test_failed_finish_and_late_review(self):
        def trial():
            self.capture.usage("a","meter-1","本地",USAGE)
            with self.assertRaises(OSError), patch("os.replace",side_effect=OSError):
                self.capture.finish("a",RESULT)
            raise InterruptedError()
        with self.assertRaises(InterruptedError):
            self.capture.run("a","中断恢复",trial)
        recovered=self.board()["items"][0]
        self.assertEqual(recovered["tokens"]["coverage"],"partial")
        self.assertIsNone(recovered["decision"])
        self.assertEqual(self.capture.run("a","中断恢复",self.fail)["stage"],"plan")
        self.capture.finish("a",dict(RESULT,ref="measure-v1"))
        with self.assertRaises(ValueError):
            self.capture.finish("a",dict(RESULT,ref="measure-v2"))
        def verified(team,rnd,item_id):
            self.assertEqual((team,rnd,item_id),("demo","r1","a"))
            return [REVIEW]
        host=Capture(self.root,"demo","r1",verified)
        host.sync("a")
        row,=self.board()["items"]
        self.assertEqual(row["stage"],"review")
        self.assertIsNone(row["decision"])
        self.assertEqual(row["history"][1]["ref"],"measure-v1")

    def test_codex_usage_equivalent_aliases(self):
        self.capture.run("x","计量对照",lambda:RESULT)
        wire=dict(input_tokens=100,cached_input_tokens=70,output_tokens=40,
                  reasoning_output_tokens=12,total_tokens=140)
        def record(u):
            self.capture.usage("x","request-1","本地",u,complete=True)
        record(wire)
        path,=self.root.glob("*.json")
        original=path.read_bytes(),path.stat().st_ino
        self.assertEqual(self.board()["items"][0]["tokens"],
                         dict(input=100,cached=70,output=40,total=140,sources=["本地"],coverage="complete"))
        for a,b in (("input_tokens","output_tokens"),("prompt_tokens","completion_tokens")):
            for cached,reasoning in (("cached_tokens","reasoning_tokens"),
                                     ("cached_input_tokens","reasoning_output_tokens")):
                row={a:100,b:40,a+"_details":{cached:70},b+"_details":{reasoning:12}}
                record(row)
                record(dict(wire,**row,cached_tokens=70,reasoning_tokens=12))
                self.assertEqual((path.read_bytes(),path.stat().st_ino),original)
        self.capture.usage("x","request-2","本地",dict(input_tokens=0,output_tokens=0,
                          cached_input_tokens=0,reasoning_output_tokens=0),complete=True)
        self.assertEqual(self.board()["items"][0]["tokens"]["total"],140)

    def test_codex_invalid_aliases_leave_no_trace(self):
        self.capture.run("x","计量拒绝",lambda:RESULT)
        path,=self.root.glob("*.json")
        original=path.read_bytes(),path.stat().st_ino
        base=dict(input_tokens=100,output_tokens=40,total_tokens=140)
        for key,old,parents,valid,above in (
            ("cached_input_tokens","cached_tokens",("input_tokens","prompt_tokens"),70,101),
            ("reasoning_output_tokens","reasoning_tokens",("output_tokens","completion_tokens"),12,41)):
            cases=[dict(base,**{key:v}) for v in (above,-1,True,1.5,"1",2**53)]
            cases.extend([{key:1,"total_tokens":140},dict(base,**{key:valid,old:valid-1})])
            for parent in parents:
                field=parent+"_details"
                for alias in (key,old):
                    cases.append(dict(base,**{key:valid,field:{alias:valid-1}}))
                    cases.append(dict(base,**{field:{alias:above}}))
                cases.append(dict(base,**{field:{old:valid,key:valid-1}}))
            cases.append(dict(base,**{parents[0]+"_details":{key:valid},
                                      parents[1]+"_details":{old:valid-1}}))
            for u in cases:
                with self.subTest(row=u),self.assertRaises(ValueError):
                    self.capture.usage("x","invalid","本地",u)
                self.assertEqual((path.read_bytes(),path.stat().st_ino),original)
