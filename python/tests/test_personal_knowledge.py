"""Process tests against temporary bindings. No model or service."""
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import uuid

SRC = Path(__file__).resolve().parents[2]


class Knowledge(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name).resolve()
        self.org = self.base/"sample org"
        models = self.base/"models"
        models.mkdir(mode=0o700)
        (models/"models.json").write_text("{}")
        (models/"models.json").chmod(0o600)
        self.roles = {k:str(uuid.uuid4()) for k in ("ceo","manager","liaison")}
        cmd = [sys.executable,"-IBS",SRC/"scripts/install_personal.py","--root",self.org,"--models",models]
        for role, thread in self.roles.items():
            cmd.extend(["--"+role,thread])
        subprocess.run(cmd,check=True,capture_output=True)
        self.install = [sys.executable,"-IBS",SRC/"scripts/install_knowledge.py","--org",self.org]
        self.wiki = (self.org/"bin/wiki").read_bytes()
        self.put = dict(op="put",scope="shared",kind="method",id="contrast",title="研究方法",
                        aliases=["比较"],body="方法正文",sources=["basis"],expected=0)
        self.get = dict(op="get",scope="shared",id="contrast")
        self.link = dict(op="link",scope="shared",id="contrast",revision=1,
                         target=dict(scope="team",id="check",revision=1))
        self.links = dict(op="links",scope="team",id="check")

    def overlay(self,rollback=False,ok=True):
        p = subprocess.run(self.install+(["--rollback"] if rollback else []),capture_output=True)
        self.assertEqual(p.returncode==0,ok,p.stderr)
        self.assertEqual((self.org/"bin/wiki").read_bytes(),self.wiki)

    def call(self, req, actor="ceo", ok=True, cmd=None):
        if cmd is None:
            cmd = "knowledge" if req["op"] in ("link","unlink","links") else "wiki"
        p = subprocess.run([self.org/"bin"/cmd],cwd="/",timeout=8,
                           input=json.dumps(req).encode(),capture_output=True,
                           env={"CODEX_THREAD_ID":self.roles.get(actor,"unknown")})
        self.assertEqual(p.stderr,b"")
        result = json.loads(p.stdout)
        self.assertEqual((p.returncode,result["ok"]),(0 if ok or cmd=="daily" else 1,ok),result)
        return result

    def test_shared_owners_and_private(self):
        for scope,kind in (("ceo","research"),("founder","decision")):
            self.call(dict(self.put,scope=scope,kind=kind,title="独有私页"))
        self.overlay()
        for role in self.roles:
            item = dict(self.put,id=role,kind="method" if role=="ceo" else "research")
            self.call(item,role)
            self.assertTrue(self.call(item,role)["replay"])
            for other in self.roles:
                self.assertEqual(self.call(dict(self.get,id=role),other)["author"],role)
                if other != role:
                    self.call(dict(item,expected=1),other,False)
            if role != "ceo":
                self.assertFalse(self.call(dict(op="find",q="独有私页"),role)["items"])
                for scope in ("founder","ceo"):
                    self.call(dict(self.get,scope=scope),role,False)
                    self.call(dict(self.links,scope=scope),role,False)
        self.assertEqual(len(self.call(dict(op="find",scope="shared",q="比较"))["items"]),3)
        self.call(dict(self.put,kind="decision"),ok=False)
        self.call(dict(self.put,sources=[]),ok=False)
        self.call(self.get,"stranger",False)

    def test_navigation(self):
        self.overlay()
        self.call(self.put)
        self.call(dict(self.put,scope="team",kind="fact",id="check",sources=["report"]),"manager")
        for role in ("manager","liaison","unknown"):
            self.call(self.link,role,False)
        self.call(dict(self.link,revision=True),ok=False)
        self.call(dict(self.link,target=dict(self.link["target"],scope="founder")),ok=False)
        self.call(self.link)
        self.assertTrue(self.call(self.link)["replay"])
        for role in self.roles:
            self.assertEqual(self.call(self.links,role)["items"][0]["target"],self.link["target"])
        self.call(dict(self.put,expected=1,title="新方法"))
        self.assertEqual(self.call(self.links)["items"],[])
        self.call(self.link,ok=False)
        link = dict(self.link,revision=2)
        self.call(link)
        self.call(dict(op="withdraw",scope="shared",source="basis"))
        self.assertEqual(self.call(self.links,"manager")["items"],[])
        self.assertEqual(self.call(self.get)["status"],"needs_review")
        history = self.call(dict(self.get,op="history"),"liaison")
        self.assertNotIn("方法",str(history))
        self.call(dict(self.put,expected=3),ok=False)
        self.call(dict(self.put,expected=3,sources=["reviewed"]))
        self.assertEqual(self.call(self.links)["items"],[])
        link = dict(link,revision=4)
        self.call(link)
        self.call(dict(link,op="unlink"))
        self.call(link,ok=False)
        self.assertFalse(self.call(self.links)["items"])
        reverse = dict(op="link",**link["target"],target=dict(scope="shared",id="contrast",revision=4))
        self.call(reverse,"manager")
        self.call(dict(op="withdraw",scope="team",source="report"),"manager")
        self.assertFalse(self.call(dict(self.get,op="links"))["items"])

    def test_competition(self):
        self.overlay()
        def race(actor):
            p = subprocess.run([self.org/"bin/wiki"],capture_output=True,
                               env={"CODEX_THREAD_ID":self.roles[actor]},input=json.dumps(self.put).encode())
            return p.returncode == 0
        with ThreadPoolExecutor(3) as pool:
            self.assertEqual(sum(pool.map(race,self.roles)),1)
        actor = self.call(self.get)["author"]
        self.call(dict(self.put,expected=1,body="新稿"),actor)
        self.call(self.put,actor,False)

    def test_install_safety(self):
        tool = self.org/"bin/knowledge"
        tool.symlink_to(self.org/"bin/wiki")
        self.overlay(ok=False)
        tool.unlink()
        self.overlay()
        self.overlay()
        self.call(self.put)
        self.overlay(rollback=True)
        self.assertFalse(tool.exists())
        self.overlay()
        self.assertEqual(self.call(self.get)["body"],self.put["body"])
        tool.write_text("foreign")
        self.overlay(rollback=True,ok=False)
        self.assertEqual(tool.read_text(),"foreign")

    def test_daily(self):
        learn = self.base/"learn"
        for p in (learn,learn/"notes",learn/"inbox"):
            p.mkdir(mode=0o700)
        subprocess.run([sys.executable,"-IBS",SRC/"scripts/install_daily.py","--org",self.org,
                        "--learn",learn],check=True,capture_output=True)
        self.call(dict(self.put,scope="founder",kind="decision",title="现行决定"))
        self.overlay()
        self.call(self.put)
        self.assertIn("现行决定",str(self.call(dict(op="brief"),cmd="daily")))
        self.assertEqual(self.call(dict(op="brief"),"liaison",False,"daily"),
                         dict(ok=False,error="daily_unavailable"))
        for actor in self.roles:
            self.assertEqual(self.call(dict(op="status"),actor)["actor"],actor)


if __name__=="__main__":
    unittest.main()
