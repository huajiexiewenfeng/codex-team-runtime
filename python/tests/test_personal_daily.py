"""Synthetic organization only."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
import uuid

SRC = Path(__file__).resolve().parents[2]


class Daily(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        base=Path(tmp.name).resolve()
        self.org=base/"org test"
        self.learn=base/"learn"
        models=base/"models"
        for p in (models,self.learn,self.learn/"notes",self.learn/"inbox"):
            p.mkdir(mode=0o700)
        self.save(models/"models.json","{}")
        self.roles={role:str(uuid.uuid4()) for role in ("ceo","liaison","manager")}
        args=[sys.executable,"-IBS",SRC/"scripts/install_personal.py","--root",self.org,"--models",models]
        for name,value in self.roles.items():
            args.extend(["--"+name,value])
        subprocess.run(args,check=True,capture_output=True)
        skill=self.org/"skills/ceo-session/SKILL.md"
        self.save(skill,"old")
        self.local=self.org/"local-only"
        self.local.mkdir(mode=0o700)
        self.topics=self.local/"founder"
        self.topics.mkdir(mode=0o700)
        self.file=self.local/"record.md"
        self.save(self.file,"补充私有材料")
        self.install=[sys.executable,"-IBS",SRC/"scripts/install_daily.py","--org",self.org,
                      "--learn",self.learn,"--file",self.file,"--topics",self.topics]
        if getattr(self, "auto", False):
            self.install.append("--auto-sync")
        subprocess.run(self.install,check=True,capture_output=True)
        self.assertEqual(skill.with_name("SKILL.before-daily.md").read_text(),"old")
        self.put=dict(op="put",scope="founder",id="roles",kind="decision",expected=0,
                      title="本地分工",aliases=["家里助手"],body="旧结论",sources=["a"])

    def save(self,p,s):
        p.write_text(s)
        p.chmod(0o600)

    def call(self,r,actor="ceo",bin="daily"):
        p=subprocess.run([self.org/"bin"/bin],input=json.dumps(r).encode(),env={
            "CODEX_THREAD_ID":self.roles[actor]},cwd="/",capture_output=True,timeout=10)
        self.assertFalse(p.stderr,p.stderr)
        return json.loads(p.stdout)

    def test_correction(self):
        self.assertTrue(self.call(self.put,bin="wiki")["ok"])
        shutil.copy(self.org/"data/founder/roles.md",self.topics)
        self.assertTrue(self.call(dict(self.put,expected=1,body="新结论",sources=["b"]),bin="wiki")["ok"])
        self.assertEqual(self.call(dict(op="query",q="旧结论"))["total"],0)
        item=self.call(dict(op="query",q="家里助手"))["items"][0]
        self.assertEqual((item["revision"],item["snippet"]),(2,"新结论"))
        self.assertTrue(self.call(dict(op="withdraw",scope="founder",source="b"),bin="wiki")["ok"])
        self.assertEqual(self.call(dict(op="query",q="家里助手"))["total"],0)
        self.assertTrue(self.call(dict(self.put,kind="research",scope="ceo"),bin="wiki")["ok"])
        self.assertEqual(self.call(dict(op="brief"))["items"][0]["scope"],"ceo")

    def test_access(self):
        for role in ("manager","liaison"):
            self.assertFalse(self.call(dict(op="brief"),role)["ok"])
            self.assertFalse(self.call(dict(op="offer",id="a",text="test"),role)["ok"])
        self.assertFalse(self.call(dict(op="offer",id="../a",text="test"))["ok"])
        self.assertFalse(self.call(dict(op="brief",actor="ceo"))["ok"])
        self.assertFalse(self.call(dict(op="brief",limit=True))["ok"])
        self.assertNotEqual(subprocess.run(self.install,capture_output=True).returncode,0)
        self.assertEqual(self.call(dict(op="query",q="补充"))["total"],1)
        self.file.unlink()
        self.file.symlink_to(self.org/"binding.json")
        self.assertFalse(self.call(dict(op="brief"))["ok"])

    def test_brief(self):
        for i in range(4):
            self.assertTrue(self.call(dict(self.put,id="entry"+str(i),body="文"*600),bin="wiki")["ok"])
        self.call(dict(op="offer",id="new",text="资料"))
        note=dict(id="new",source_sha256=hashlib.sha256("资料".encode()).hexdigest(),
                  text="待核反思",at="2026-01-01T00:00:00Z",step=2)
        self.save(self.learn/"notes/new.json",json.dumps(note))
        brief=self.call(dict(op="brief",limit=3))
        self.assertEqual([x["scope"] for x in brief["items"]],["founder","private","pending"])
        self.assertTrue(brief["items"][0]["partial"])
        self.assertLessEqual(len(brief["items"][0]["snippet"]),320)

    def test_notes(self):
        q=dict(op="offer",id="one",text="问题\n")
        digest=self.call(q)["source_sha256"]
        self.assertEqual(digest,hashlib.sha256(q["text"].encode()).hexdigest())
        note=self.learn/"notes/one.json"
        r=dict(id="one",source_sha256=digest,text="本地待核",at="2026-01-01T00:00:00Z",step=1)
        self.save(note,json.dumps(r))
        query=dict(op="query",q="问题")
        self.assertEqual(self.call(query)["items"][0]["scope"],"pending")
        self.assertFalse(self.call(dict(q,text="不同"))["ok"])
        new=self.call(dict(q,text="不同",expected=digest))["source_sha256"]
        self.assertEqual(self.call(dict(op="query",q="待核"))["total"],0)
        self.assertFalse(self.call(dict(op="remove",id="one",expected=digest))["ok"])
        self.assertTrue(self.call(dict(op="remove",id="one",expected=new))["ok"])
        self.save(note,json.dumps(r))
        self.assertEqual(self.call(query)["total"],0)


if __name__=="__main__":
    unittest.main()
