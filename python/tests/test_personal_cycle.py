"""Private temporary installation and fake local models only."""
import json
import os
import runpy
from pathlib import Path
import plistlib
import shutil
import subprocess
import tempfile
import time
import unittest
from uuid import uuid4

SRC = Path(__file__).resolve().parents[2]


class Cycle(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name).resolve()
        self.home = self.tmp/"hub"
        self.models = self.tmp/"models"
        self.models.mkdir(mode=0o700)
        self.cfg = self.models/"models.json"
        self.cfg.write_text("{}")
        self.cfg.chmod(0o600)
        self.env = dict(CODEX_THREAD_ID=str(uuid4()),HOME=str(self.tmp),TMPDIR=str(self.tmp))
        for path in ("scripts/install_cycle.py","python/src/codex_team_context/personal_cycle.py",
                     "python/src/codex_team_context/personal_learning.py"):
            dest = self.tmp/path
            dest.parent.mkdir(parents=True,exist_ok=True)
            shutil.copyfile(SRC/path,dest)
        dest.with_name("local_models.py").write_text("""
import json,os
def health(root):
    busy=json.loads((root/'models.json').read_text())
    return {r:dict(busy=r in busy) for r in ('ceo','liaison')}
def chat(root,role,system,prompt,max_tokens):
    assert not health(root)[role]['busy']
    if (root/'reply').exists():
        with (root/'count').open('a') as f:
            print(role,file=f)
        return (root/'reply').read_text()
    if 'crash' in prompt: os._exit(42)
    if 'late-result' in prompt:
        import subprocess
        subprocess.run([root.parent/'hub/cycle','withdraw'],input=(root/'request').read_bytes(),
                       capture_output=True,check=True)
    if 'quiet' in prompt: return '安静'
    return role+'待核'+str(len(prompt))
""")
        self.install = ["/usr/bin/python3","-IBS",self.tmp/"scripts/install_cycle.py",
                        "--root",self.home,"--models",self.models]
        subprocess.run(self.install,env=self.env,cwd="/",capture_output=True,check=True)
        self.offer = dict(id="demo",shared=True,role="ceo",text="匿名目标",difficulty="complex",conflict=False)

    def cli(self,op,req=None,ok=True,owner=True):
        p = subprocess.run([self.home/"cycle",*op.split()],input=json.dumps(req).encode(),
                           env=self.env if owner else {},cwd="/",capture_output=True,timeout=5)
        self.assertFalse(p.stderr)
        self.assertEqual(p.returncode,0 if ok else 1,p.stdout)
        value=json.loads(p.stdout)
        self.assertIs(value["ok"],ok)
        return value

    def step(self):
        return self.cli("once --foreground",owner=False)["status"]

    def test_handoff(self):
        h=self.cli("offer",self.offer)["sha256"]
        route=dict(id="demo",sha256=h,remaining=2,reserve=1)
        self.assertEqual(self.cli("route",route)["decision"],"local")
        self.assertEqual(self.step(),"saved")
        self.assertEqual(self.step(),"saved")
        self.assertEqual(self.step(),"idle")
        q=dict(id="demo")
        self.assertEqual([r["role"] for r in self.cli("read",q)["results"]],["ceo","liaison"])
        claim=dict(route,authorized=True,role="liaison",thread=str(uuid4()))
        for n in (None,1,True,-1):
            self.assertFalse(self.cli("claim",dict(claim,remaining=n))["send"])
        self.cli("claim",claim,False,False)
        self.cli("claim",dict(claim,authorized=False),False)
        out=self.cli("claim",claim)
        self.assertTrue(out["send"])
        replay=self.cli("claim",claim)
        self.cli("claim",dict(claim,role="ceo"),False)
        self.assertFalse(replay["send"])
        self.assertNotIn("prompt",replay)
        self.assertEqual(self.cli("status")["held"],1)
        link=dict(ticket=out["ticket"],thread=claim["thread"],turn="original")
        self.cli("bind",dict(link,thread=str(uuid4())),False)
        self.cli("bind",link)
        self.cli("bind",dict(link,turn="late"),False)
        receipt=dict(link,verified=True,answer_sha256="a"*64,feedback="不同意见")
        self.cli("settle",dict(receipt,verified=False),False)
        self.assertFalse(self.cli("settle",receipt)["replay"])
        self.assertTrue(self.cli("settle",receipt)["replay"])
        self.cli("settle",dict(receipt,feedback="覆盖"),False)
        self.assertEqual(self.cli("status")["settled"],1)
        self.assertTrue(self.cli("inspect",dict(ticket=out["ticket"]))["settled"])
        self.assertEqual(self.step(),"saved")
        self.assertEqual(self.cli("read",q)["feedback"],"不同意见")
        self.assertFalse(self.cli("claim",claim)["send"])

    def test_limits(self):
        self.cfg.write_text('["ceo","liaison"]')
        for i in ("normal","a","b"):
            h=self.cli("offer",dict(self.offer,id=i,difficulty="normal",conflict=i!="normal"))["sha256"]
            claim=dict(id=i,sha256=h,authorized=True,thread=str(uuid4()),role="ceo",remaining=2,reserve=1)
            self.assertEqual(self.cli("claim",claim)["send"],i=="a")
        self.assertEqual(self.step(),"busy")
        self.cli("offer",dict(self.offer,shared=False),False)
        self.cli("offer",dict(self.offer,deadline=1),False)

    def test_quiet_withdraw(self):
        req=dict(self.offer,text="quiet")
        h=self.cli("offer",req)["sha256"]
        self.assertEqual(self.step(),"quiet")
        self.cli("offer",req)
        self.assertEqual(self.step(),"idle")
        self.cli("offer",self.offer,False)
        for _ in range(2):
            self.cli("withdraw",dict(id="demo",sha256=h))
        self.cli("read",dict(id="demo"),False)
        self.cli("offer",req,False)
        self.assertNotIn("quiet",(self.home/"state.json").read_text())

    def test_quiet_after_first_result(self):
        self.cli("offer",self.offer)
        self.assertEqual(self.step(),"saved")
        before=self.cli("read",dict(id="demo"))["results"]
        (self.models/"reply").write_text("安静。前次已列出对照条件和复验方式，没有新证据。")
        self.assertEqual(self.step(),"quiet")
        item=self.cli("read",dict(id="demo"))
        self.assertTrue(item["quiet"])
        self.assertEqual(item["results"],before)
        self.assertEqual(self.step(),"idle")
        self.assertEqual((self.models/"count").read_text().splitlines(),["liaison"])

    def test_quiet_line(self):
        self.cli("offer",self.offer)
        (self.models/"reply").write_text(" 安静\n暂无补充。 ")
        self.assertEqual(self.step(),"quiet")
        self.assertEqual(self.step(),"idle")
        self.assertEqual(self.cli("read",dict(id="demo"))["results"],[])
        self.assertEqual((self.models/"count").read_text().splitlines(),["ceo"])

    def test_quiet_boundary(self):
        quiet=runpy.run_path(str(self.home/"cycle"))["declares_quiet"]
        for reply in ("安静", "安静。", "安静！", "安静. 暂无补充", "安静。\n没有新证据。",
                      "安静\r\n原对照仍然有效。", "安静。"+"字"*96):
            self.assertTrue(quiet(reply),reply)
        for reply in ("安静模式应当调整。","建议保持安静。","“安静”只是一个标记。",
                      "安静？请先补对照。","安静，但需要纠正。","安静。第一点。第二点。",
                      "安静\n第一条\n第二条","安静。"+"字"*97):
            self.assertFalse(quiet(reply),reply)
        self.cli("offer",self.offer)
        text="安静时也可能遗漏异常，应比较两组结果。"
        (self.models/"reply").write_text(text)
        self.assertEqual(self.step(),"saved")
        self.assertEqual(self.cli("read",dict(id="demo"))["results"][0]["text"],text)

    def test_interrupt(self):
        self.cli("offer",dict(self.offer,text="crash"))
        p=subprocess.run([self.home/"cycle","once","--foreground"],env=self.env,cwd="/")
        self.assertEqual(p.returncode,42)
        self.assertEqual(self.step(),"idle")
        self.assertEqual(self.cli("status")["pending"],1)
        self.cli("offer",dict(self.offer,id="next"))
        self.assertEqual(self.step(),"saved")

    def test_withdraw_inflight(self):
        h=self.cli("offer",dict(self.offer,text="late-result"))["sha256"]
        (self.models/"request").write_text(json.dumps(dict(id="demo",sha256=h)))
        result=self.cli("once --foreground")
        self.assertEqual(result["status"],"discarded")
        self.cli("read",dict(id="demo"),False)
        self.assertNotIn("待核",(self.home/"state.json").read_text())

    def test_deadline_and_availability(self):
        h=self.cli("offer",dict(self.offer,deadline=int(time.time())+600))["sha256"]
        route=dict(id="demo",sha256=h,remaining=3,reserve=2)
        self.assertEqual(self.cli("route",route)["decision"],"foreground")
        self.cfg.write_text('["ceo"]')
        self.assertEqual(self.cli("once --foreground")["role"],"liaison")
        self.assertEqual(self.step(),"busy")
        self.cfg.write_text("{}")
        self.assertEqual(self.cli("once --foreground")["role"],"ceo")

    def test_install(self):
        plist,=self.home.glob("*.plist")
        job=plistlib.loads(plist.read_bytes())
        self.assertEqual(job["ProgramArguments"],[str(self.home/"cycle"),"once"])
        self.assertNotEqual(subprocess.run(self.install,cwd="/",env=self.env,capture_output=True).returncode,0)
        state=self.home/"state.json"
        state.unlink()
        state.symlink_to(self.cfg)
        self.cli("status",ok=False)
