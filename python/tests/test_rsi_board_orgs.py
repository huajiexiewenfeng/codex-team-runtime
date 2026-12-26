"""Real foreground tools with synthetic identities and isolated data only."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import uuid
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/"scripts"))
import rsi_board_data as board


def put(path,data):
    path.write_text(json.dumps(data))
    path.chmod(0o600)


class Organizations(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name).resolve()
        self.orgs={t:self.root/t for t in ("alpha","beta")}
        self.roles={}
        self.cfg=self.root/"config.json"
        registry=self.root/"registry.json"
        put(registry,dict(teams=[dict(id=t,name=t) for t in (*self.orgs,"other")]))
        self.config=dict(runtimeTeam="alpha",registry=str(registry),port=18666,
                         org=str(self.orgs["alpha"]),orgs={"beta":str(self.orgs["beta"])},
                         overrides={"same":{"title":"甲组","unit":"项"}})
        put(self.cfg,self.config)

    def install(self,t):
        models=self.root/(t+"-models")
        models.mkdir(mode=0o700)
        put(models/"models.json",{})
        roles=self.roles[t]={role:str(uuid.uuid4()) for role in ("manager","ceo","liaison")}
        args=["--root",self.orgs[t],"--models",models]
        for role,uid in roles.items():
            args.extend(["--"+role,uid])
        for script,options in (("install_personal",args),("install_improve",["--org",self.orgs[t]])):
            subprocess.run([sys.executable,"-IBS",ROOT/"scripts"/(script+".py"),*options],
                           env={},cwd=self.root,check=True,capture_output=True,timeout=10)

    def call(self,t,role,op,tool="improve",**fields):
        req=dict(op=op,**fields)
        if tool=="improve":
            req["id"]="same"
        p=subprocess.run([self.orgs[t]/"bin"/tool],input=json.dumps(req).encode(),
                         env={"CODEX_THREAD_ID":self.roles[t][role]},cwd=self.root,
                         capture_output=True,timeout=10,check=True)
        self.assertTrue(json.loads(p.stdout)["ok"])

    def start(self,t):
        self.call(t,"ceo","put","wiki",scope="shared",id="source",kind="research",
                  expected=0,title="合成",aliases=[],body="仅限原件",sources=["fixture"])
        self.call(t,"ceo","propose",expected=0,basis="合成",hypothesis="排序减少遗漏",
                  risk="耗时",source=dict(scope="shared",id="source",revision=1))
        self.call(t,"manager","plan",expected=1,original="before",change="调整顺序",
                  rollback="恢复",metric="遗漏",direction="lower",before=4,guard="无误报",proof="trial/start")
        self.call(t,"manager","measure",expected=2,candidate="after",metric="遗漏",
                  after=1,guard="pass",effects="无",proof="trial/end")
        self.call(t,"liaison","review",expected=3,choice="keep",reason="通过")

    def refresh(self):
        # A new Python process for every refresh, with no incremental cache.
        cmd=("import sys,json; from pathlib import Path; sys.path.insert(0,sys.argv[1]); "
             "import rsi_board_data as b; print(json.dumps(b.snapshot(b.config(Path(sys.argv[2])))))")
        p=subprocess.run([sys.executable,"-IBS","-c",cmd,ROOT/"scripts",self.cfg],
                         env={},cwd=self.root,check=True,capture_output=True,timeout=10)
        result=json.loads(p.stdout)
        self.assertNotIn("仅限原件",str(result))
        return {x["team"]:x for x in result["items"]},{x["id"]:x["state"] for x in result["teams"]}

    def test_native_roundtrip(self):
        for t in self.orgs:
            self.install(t)
        self.assertEqual(self.refresh()[1],dict(alpha="empty",beta="empty",other="unconnected"))
        for t in self.orgs:
            self.start(t)
        self.call("alpha","manager","decide",expected=4,choice="keep",reason="保留")
        items,states=self.refresh()
        self.assertEqual(set(items),set(self.orgs))
        self.assertEqual((items["alpha"]["decision"],items["beta"]["decision"]),("keep",None))
        self.assertEqual((items["alpha"]["title"],items["beta"]["title"]),("甲组","遗漏"))
        self.assertEqual(self.refresh(),(items,states))
        self.call("beta","manager","decide",expected=4,choice="stop",reason="结束")
        final,_=self.refresh()
        for t,choice in (("alpha","keep"),("beta","stop")):
            x=final[t]
            self.assertEqual((x["decision"],x["round"],x["before"],x["after"]),(choice,"trial",4,1))
            self.assertEqual([r["op"] for r in x["history"]],["propose","plan","measure","review","decide"])
        self.call("alpha","ceo","withdraw","wiki",scope="shared",source="fixture")
        self.assertEqual(self.refresh()[0],{"beta":final["beta"]})
        put(self.cfg,dict(self.config,org=str(self.root/"missing")))
        self.assertEqual(self.refresh()[0],{"beta":final["beta"]})
        put(self.cfg,dict(self.config,org=str(self.orgs["beta"])))
        self.assertEqual(self.refresh(),({},dict(alpha="error",beta="error",other="unconnected")))

    def test_pack_boundaries(self):
        folder=self.root/"packs"
        folder.mkdir(mode=0o700)
        c=dict(self.config,roots={"other":str(folder)})
        def other():
            s=board.snapshot(c)
            return s["teams"][2]["state"],s["items"]
        self.assertEqual(other(),("unconnected",[]))
        p=folder/"data.json"
        put(p,dict(items=[]))
        self.assertEqual(other(),("empty",[]))
        row=dict(team="other",id="one",round="sample",title="历史",scope="历史核验",at="2026-01-01T00:00:00Z")
        put(p,dict(items=[row]))
        self.assertEqual(other()[0],"historical")
        for value in ("sk-demo-secret","ghp_123456","access_token_example","api-key-abcd",
                      "thread_"+str(uuid.uuid4()),"../private","abc%2Fdef","x"*2+"-password"):
            for field in ("id","round","title","change"):
                put(p,dict(items=[dict(row,**{field:value})]))
                self.assertNotIn(value,str(other()))
        put(p,dict(items=[dict(row,id="task-01")]))
        self.assertEqual(other()[1][0]["id"],"task-01")

    def test_unregistered_never_opened(self):
        c=dict(self.config,orgs={"unknown":str(self.root/"unknown")})
        del c["org"]
        with patch.object(board,"directory",side_effect=AssertionError):
            self.assertFalse(board.snapshot(c)["items"])


if __name__=="__main__":
    unittest.main()
