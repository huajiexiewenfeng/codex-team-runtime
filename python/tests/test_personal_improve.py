"""Synthetic foreground organization, fresh executable per operation."""
from concurrent.futures import ThreadPoolExecutor
import json
import os
import runpy
from unittest.mock import patch
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import uuid

SRC = Path(__file__).resolve().parents[2]
PROPOSE = dict(op="propose",id="sample",expected=0,source=dict(scope="shared",id="check",revision=1),
               basis="合成记录",hypothesis="换序减少遗漏",risk="增加误报")
PLAN = dict(op="plan",id="sample",expected=1,original="old",change="交换顺序",
            rollback="还原",metric="同十例遗漏数",direction="lower",before=3,guard="无新增误报",proof="log-a")
MEASURE = dict(op="measure",id="sample",expected=2,candidate="new",metric=PLAN["metric"],
               after=1,guard="pass",effects="无新增",proof="log-b")
REVIEW = dict(op="review",id="sample",expected=3,choice="keep",reason="核验通过")
DECIDE = dict(op="decide",id="sample",expected=4,choice="keep",reason="仅本次")
GET = dict(op="get",id="sample")


class Improve(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name).resolve()
        self.org = root/"test org"
        models = root/"models"
        models.mkdir(mode=0o700)
        (models/"models.json").write_text("{}")
        (models/"models.json").chmod(0o600)
        self.ids = {actor:str(uuid.uuid4()) for actor in ("ceo","liaison","manager")}
        cmd = [sys.executable,"-IBS",SRC/"scripts/install_personal.py","--root",self.org,"--models",models]
        for role,value in self.ids.items():
            cmd.extend(["--"+role,value])
        subprocess.run(cmd,check=True,capture_output=True)
        self.install = [sys.executable,"-IBS",SRC/"scripts/install_improve.py","--org",self.org]
        subprocess.run(self.install,check=True,capture_output=True)
        self.page = dict(op="put",scope="shared",kind="method",id="check",title="方案",
                         body="合成证据",aliases=[],sources=["demo"],expected=0)
        self.call(self.page,"ceo",tool="wiki")

    def call(self,req,actor="manager",ok=True,tool="improve"):
        p = subprocess.run([self.org/"bin"/tool],env={"CODEX_THREAD_ID":self.ids.get(actor,"bad")},
                           input=json.dumps(req).encode(),cwd="/",capture_output=True,timeout=10)
        self.assertEqual(p.stderr,b"")
        result = json.loads(p.stdout)
        if ok is not None:
            self.assertEqual((p.returncode,result["ok"]),(int(not ok),ok),result)
        return result

    def test_absence_pairs(self):
        for name in ("a", "9-b", "abc_d", "z"*48):
            req = dict(GET,id=name)
            with self.subTest(name=name):
                self.assertEqual(self.call(req,ok=False), dict(ok=False,error="not_found"))
                path = self.org/"data/.improve"/(name+".json")
                path.write_bytes(b"{}")
                path.chmod(0o644)
                rejected = dict(ok=False,error="improve_rejected")
                self.assertEqual(self.call(req,ok=False), rejected)
                path.chmod(0o600)
                path.write_bytes(b'{"rows":')
                self.assertEqual(self.call(req,ok=False), rejected)

    def test_absence_requires_valid_request_and_directory(self):
        rejected = dict(ok=False,error="improve_rejected")
        for req in (dict(GET,extra=True),dict(GET,id="../bad"),dict(GET,id="a"*49)):
            self.assertEqual(self.call(req,ok=False), rejected)
        self.assertEqual(self.call(GET,"outsider",False), rejected)
        folder = self.org/"data/.improve"
        folder.mkdir(mode=0o700,exist_ok=True)
        path = folder/"sample.json"
        path.symlink_to(folder/"missing")
        self.assertEqual(self.call(GET,ok=False), rejected)
        path.unlink()
        folder.chmod(0o755)
        self.assertEqual(self.call(GET,ok=False), rejected)
        folder.chmod(0o700)
        moved = folder.rename(folder.with_name("other"))
        folder.symlink_to(moved)
        self.assertEqual(self.call(GET,ok=False), rejected)

    def test_disappearance_and_failed_checks(self):
        api = runpy.run_path(str(SRC/"python/src/codex_team_context/personal_improve.py"))
        data = self.org/"data"
        self.call(PROPOSE,"ceo")
        folder = data/".improve"
        fd = os.open(data,os.O_RDONLY|os.O_DIRECTORY)
        self.addCleanup(os.close,fd)
        class Wiki:
            @staticmethod
            def fields(req, fields):
                pass
        def vanished(*args):
            (folder/"sample.json").unlink()
            return [], None
        with patch.dict(api["operate"].__globals__, read_record=vanished):
            with self.assertRaises(ValueError):
                api["operate"](Wiki,data,"manager",GET,fd)
        absent = api["confirmed_absent"]
        with patch.object(os,"stat",side_effect=PermissionError), self.assertRaises(PermissionError):
            absent(fd,folder,"sample")
        with patch.object(os,"listdir",side_effect=FileNotFoundError), self.assertRaises(FileNotFoundError):
            absent(fd,folder,"sample")
        def swap(_):
            folder.rename(data/"other")
            folder.mkdir(mode=0o700)
            return []
        with patch.object(os,"listdir",side_effect=swap), self.assertRaises(ValueError):
            absent(fd,folder,"sample")

    def test_success(self):
        for req,actor in [(PROPOSE,"ceo"),(PLAN,"manager"),(MEASURE,"manager"),
                          (REVIEW,"liaison"),(DECIDE,"manager")]:
            self.call(req,actor)
            self.assertTrue(self.call(req,actor)["replay"])
        record = self.call(GET,"ceo")
        self.assertEqual((record["comparison"],record["version"]),("better",5))
        self.assertNotIn("wikiDraft",self.call(GET,"liaison"))
        draft = record["wikiDraft"]
        self.assertIn("指标改善",draft["body"])
        self.assertNotIn("换序",str(draft))
        self.call(draft,"ceo",tool="wiki")
        self.assertTrue(self.call(draft,"ceo",tool="wiki")["replay"])
        self.call(dict(PROPOSE,id="next",previous="sample"),"liaison")
        self.call(dict(DECIDE,id="next",expected=1,choice="stop"))
        self.call(dict(op="withdraw",scope="shared",source="demo"),"ceo",tool="wiki")
        self.assertEqual(self.call(GET,"ceo"),dict(ok=True,id="sample",version=5,stage="stale",closed=True))

    def test_no_gain(self):
        for i,(after,guard,proof,outcome) in enumerate([
                (3,"pass","b","unchanged"),(5,"pass","b","worse"),(1,"fail","b","blocked"),
                (1,"conflict","b","blocked"),(1,"pass",None,"unknown"),(None,"unknown",None,"unknown")]):
            name = "case"+str(i)
            self.call(dict(PROPOSE,id=name),"liaison")
            self.call(dict(PLAN,id=name))
            self.call(dict(MEASURE,id=name,after=after,guard=guard,proof=proof))
            self.assertEqual(self.call(dict(GET,id=name))["comparison"],outcome)
            self.call(dict(REVIEW,id=name),"ceo",False)
            self.call(dict(REVIEW,id=name,choice="withdraw"),"ceo")
            self.call(dict(DECIDE,id=name),ok=False)
            self.call(dict(DECIDE,id=name,choice="withdraw"))

    def test_boundaries(self):
        for role in ("manager","outsider"):
            self.call(PROPOSE,role,False)
        for scope in ("ceo","founder"):
            self.call(dict(PROPOSE,source=dict(PROPOSE["source"],scope=scope)),"ceo",False)
        self.call(dict(PROPOSE,actor="ceo"),"ceo",False)
        self.call(PROPOSE,"ceo")
        self.call(PLAN,"liaison",False)
        self.call(dict(MEASURE,expected=1),ok=False)
        self.call(dict(PLAN,before=True),ok=False)
        self.call(PLAN)
        for change in (dict(metric="其他"),dict(candidate="OLD"),dict(proof="Log-A"),
                       dict(guard=True),dict(after=True)):
            self.call(dict(MEASURE,**change),ok=False)
        self.call(MEASURE)
        self.call(dict(DECIDE,expected=3),ok=False)
        self.call(REVIEW,"liaison")
        self.call(dict(REVIEW,expected=4,choice="retry"),"ceo")
        self.call(dict(DECIDE,expected=5),ok=False)
        self.call(dict(DECIDE,expected=5,choice="retry"))

    def test_stale(self):
        self.call(PROPOSE,"ceo")
        self.call(PLAN)
        self.call(dict(self.page,expected=1,title="变化"),"ceo",tool="wiki")
        self.call(MEASURE,ok=False)
        stale = self.call(GET)
        self.assertEqual(stale["stage"],"stale")
        self.assertNotIn("history",stale)
        self.call(dict(DECIDE,expected=2,choice="stop"))
        self.assertTrue(self.call(GET)["closed"])
        self.call(dict(self.page,scope="team",kind="fact"),tool="wiki")
        self.call(dict(PROPOSE,id="other",source=dict(PROPOSE["source"],scope="team")),"liaison")
        self.call(dict(op="withdraw",scope="team",source="demo"),tool="wiki")
        self.assertNotIn("history",self.call(dict(GET,id="other"),"liaison"))

    def test_conflict_and_install(self):
        self.assertNotEqual(subprocess.run(self.install,capture_output=True).returncode,0)
        self.call(PROPOSE,"liaison")
        with ThreadPoolExecutor(2) as pool:
            results = list(pool.map(lambda n:self.call(dict(PLAN,before=n),ok=None),[1,2]))
        self.assertEqual(sum(x["ok"] for x in results),1)
        self.assertEqual(self.call(GET)["version"],2)
        path = self.org/"data/.improve/sample.json"
        path.write_bytes(path.read_bytes().replace(b"log-a",b"log-z"))
        self.call(GET,ok=False)
        path.unlink()
        path.symlink_to(self.org/"binding.json")
        self.call(GET,ok=False)


if __name__ == "__main__":
    unittest.main()
