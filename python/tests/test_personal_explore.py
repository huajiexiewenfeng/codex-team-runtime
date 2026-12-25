"""Run real private CLIs with temporary bindings and a synthetic local model."""
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from uuid import uuid4

SRC = Path(__file__).resolve().parents[2]
LIB = Path("python/src/codex_team_context")
PAGE = dict(op="put",scope="shared",id="test",expected=0,title="目标",body="匿名问题",
            kind="research",sources=["hidden-source"],aliases=["hidden-alias"])
OFFER = dict(op="offer",id="test",revision=1,shared=True,difficulty="complex",focus="寻找反证")
READ = dict(op="read",id="test",revision=1)


class Explore(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        base = Path(tmp.name).resolve()
        self.org, self.hub = base/"sample org", base/"private hub"
        self.roles = {r:str(uuid4()) for r in ("ceo","liaison","manager")}
        models = base/"models"
        models.mkdir(mode=0o700)
        (models/"models.json").write_text("{}")
        (models/"models.json").chmod(0o600)
        files = [LIB/(f+".py") for f in ("personal_cycle","personal_learning","personal_explore",
                                          "personal_wiki","personal_host")]
        files += [Path("scripts")/("install_"+x+".py") for x in ("cycle","explore")]
        files += [Path("skills")/(x+"-session")/"explore.md" for x in ("ceo","liaison")]
        for rel in files:
            (base/rel).parent.mkdir(parents=True,exist_ok=True)
            shutil.copyfile(SRC/rel,base/rel)
        (base/LIB/"local_models.py").write_text("""
def health(home):
    return {role:{"busy":False} for role in ("ceo","liaison")}
def chat(home,role,system,prompt,max_tokens):
    return role+" 本地反证"
""")
        cmd = [sys.executable,"-IBS",SRC/"scripts/install_personal.py","--root",self.org,"--models",models]
        for r,v in self.roles.items():
            cmd.extend(["--"+r,v])
        subprocess.run(cmd,capture_output=True,check=True)
        self.owner = {"CODEX_THREAD_ID":self.roles["manager"]}
        subprocess.run([sys.executable,"-IBS",base/"scripts/install_cycle.py","--root",self.hub,
                        "--models",models],env=self.owner,check=True,capture_output=True)
        self.install = [sys.executable,"-IBS",base/"scripts/install_explore.py",
                        "--org",self.org,"--hub",self.hub]
        self.before = {p:p.read_bytes() for root in (self.org,self.hub)
                       for p in root.rglob("*") if p.is_file()}
        self.apply()

    def apply(self,rollback=False,ok=True):
        p = subprocess.run(self.install+(["--rollback"] if rollback else []),
                           env=self.owner,capture_output=True)
        self.assertEqual(p.returncode==0,ok,p.stderr)

    def call(self,req,actor="ceo",cmd="explore",ok=True):
        args = [self.org/"bin"/cmd] if cmd in ("wiki","explore") else [self.hub/"cycle",*cmd.split()]
        p = subprocess.run(args,input=json.dumps(req).encode(),cwd="/",timeout=15,
                           env={"CODEX_THREAD_ID":self.roles.get(actor,"unknown")},capture_output=True)
        self.assertFalse(p.stderr,p.stderr)
        data = json.loads(p.stdout)
        self.assertEqual((p.returncode,data["ok"]),(0 if ok else 1,ok),data)
        if not ok:
            self.assertNotIn("本地反证",p.stdout.decode())
        return data

    def test_offer_and_feedback(self):
        self.call(PAGE,cmd="wiki")
        with ThreadPoolExecutor(2) as pool:
            a,b = pool.map(self.call,[OFFER,OFFER])
        self.assertEqual(a,b)
        self.assertEqual(self.call({},"manager","status")["tracked"],1)
        self.call(dict(OFFER,focus="不同意图"),ok=False)
        packet = self.call(dict(id=a["id"]),"manager","read")
        self.assertNotIn("hidden",packet["text"])
        self.assertIn("匿名问题",packet["text"])
        self.assertEqual(self.call(READ,"liaison")["results"],[])
        self.call({},"manager","once --foreground")
        self.call({},"manager","once --foreground")
        view = self.call(READ,"liaison")
        self.assertEqual([x["role"] for x in view["results"]],["ceo","liaison"])
        claim = dict(id=a["id"],sha256=a["sha256"],remaining=2,reserve=1,role="liaison",
                     thread=self.roles["liaison"],authorized=True)
        self.call(claim,"ceo","claim",False)
        ticket = self.call(claim,"manager","claim")["ticket"]
        link = dict(ticket=ticket,thread=claim["thread"],turn="synthetic")
        self.call(link,"manager","bind")
        self.call(dict(link,verified=True,feedback="前台待核",answer_sha256="a"*64),"manager","settle")
        self.assertEqual(self.call(READ)["feedback"],"前台待核")
        self.call(dict(id=a["id"],sha256=a["sha256"]),"manager","withdraw")
        self.call(READ,ok=False)
        self.call(OFFER,ok=False)

    def test_boundaries(self):
        self.call(PAGE,"liaison","wiki")
        for role in ("ceo","manager","unknown"):
            self.call(OFFER,role,ok=False)
        for override in (dict(scope="founder"),dict(role="ceo"),dict(op="claim"),
                         dict(shared=1),dict(revision=True),dict(text="raw"),dict(id="../test")):
            self.call(dict(OFFER,**override),"liaison",ok=False)
        self.assertEqual(self.call({},"manager","status")["tracked"],0)
        self.call(OFFER,"liaison")
        self.call({},"manager","once --foreground")
        self.assertEqual(self.call(READ)["results"][0]["role"],"liaison")
        self.call(dict(PAGE,expected=1,body="修订"),"liaison","wiki")
        self.call(READ,ok=False)
        self.assertEqual(self.call(dict(op="list"))["items"],[])
        self.call(dict(OFFER,revision=2),"liaison")
        self.assertEqual(len(self.call(dict(op="list"))["items"]),1)
        self.call(dict(op="withdraw",scope="shared",source="hidden-source"),"liaison","wiki")
        self.call(dict(READ,revision=2),ok=False)
        self.assertFalse(self.call(dict(op="list"))["items"])

    def test_tamper(self):
        self.call(PAGE,cmd="wiki")
        self.call(OFFER)
        path = self.hub/"state.json"
        state = json.loads(path.read_text())
        next(iter(state["items"].values()))["text"] = "篡改"
        path.write_text(json.dumps(state))
        self.call(READ,ok=False)
        (self.hub/"cycle").write_text("raise RuntimeError()")
        self.call(READ,ok=False)
        self.apply(ok=False)

    def test_rollback(self):
        self.apply()
        self.apply(rollback=True)
        for p,data in self.before.items():
            self.assertEqual(p.read_bytes(),data)
        tool = self.org/"bin/explore"
        self.assertFalse(tool.exists())
        tool.symlink_to(self.org/"bin/wiki")
        self.apply(ok=False)
        self.apply(rollback=True,ok=False)
        self.assertEqual(self.call(dict(op="status"),cmd="wiki")["actor"],"ceo")


if __name__ == "__main__":
    unittest.main()
