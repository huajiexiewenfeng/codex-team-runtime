import fcntl
import hashlib
import json
import os
import shutil
import unittest
import test_personal_daily as fixture
import test_personal_learning as learning


class Sync(unittest.TestCase):
    auto = True
    setUp = fixture.Daily.setUp
    save = fixture.Daily.save
    call = fixture.Daily.call

    def brief(self, status="synced"):
        result = self.call(dict(op="brief"))
        self.assertEqual(result["sync"],status)
        return result

    def prepare(self):
        self.assertTrue(self.call(self.put,bin="wiki")["ok"])
        self.brief()
        src, = (self.learn/"inbox").glob("*.md")
        self.assertTrue(src.stem.startswith("auto-"))
        self.assertNotIn("roles",src.name)
        return src

    def note(self,src):
        p=self.learn/"notes"/(src.stem+".json")
        self.save(p,json.dumps(dict(id=src.stem,source_sha256=hashlib.sha256(src.read_bytes()).hexdigest(),
                                    text="反思材料",step=1,at="2026-01-01T00:00:00Z")))
        return p

    def test_scope(self):
        self.brief()
        self.assertTrue(self.call(dict(self.put,body="文"*10000),bin="wiki")["ok"])
        for role in ("manager","liaison"):
            self.assertFalse(self.call(dict(op="brief"),role)["ok"])
        self.call(dict(op="brief",q="文"))
        self.assertEqual(list((self.learn/"inbox").iterdir()),[])
        self.brief()
        p,=(self.learn/"inbox").iterdir()
        self.assertLessEqual(len(p.read_bytes()),16000)
        self.assertNotIn("本地分工",p.read_text())
        self.assertNotIn("补充私有材料",p.read_text())
        stamp=p.stat().st_ino
        self.brief()
        self.assertEqual(p.stat().st_ino,stamp)
        self.assertFalse(self.call(dict(op="offer",id=p.stem,text="test"))["ok"])

    def test_changes(self):
        p=self.prepare()
        note=self.note(p)
        q=dict(op="query",q="反思材料")
        self.assertEqual(self.call(q)["total"],1)
        self.assertTrue(self.call(dict(self.put,expected=1,body="更正"),bin="wiki")["ok"])
        self.assertEqual(self.call(q)["total"],0)
        fd=os.open(self.learn,os.O_RDONLY)
        try:
            fcntl.flock(fd,fcntl.LOCK_EX)
            self.assertEqual(self.brief("pending")["items"][0]["snippet"],"更正")
            self.assertTrue(note.exists())
        finally:
            os.close(fd)
        self.brief()
        self.assertFalse(note.exists())
        self.assertIn("更正",p.read_text())
        self.note(p)
        self.assertTrue(self.call(dict(op="withdraw",scope="founder",source="a"),bin="wiki")["ok"])
        self.assertEqual(self.call(q)["total"],0)
        self.brief()
        self.assertFalse(p.exists() or note.exists())

    def test_protection(self):
        p=self.prepare()
        p.unlink()
        self.save(p,"独立文件")
        self.assertTrue(self.brief("failed")["ok"])
        self.assertEqual(p.read_text(),"独立文件")
        p.unlink()
        p.symlink_to(self.file)
        self.brief("failed")
        self.assertTrue(p.is_symlink())
        self.assertEqual(self.file.read_text(),"补充私有材料")

    def test_history_and_deletion(self):
        self.assertTrue(self.call(self.put,bin="wiki")["ok"])
        page=self.org/"data/founder/roles.md"
        shutil.copy(page,self.topics)
        page.unlink()
        self.brief()
        p,=(self.learn/"inbox").iterdir()
        self.assertIn("历史提取",p.read_text())
        self.assertTrue(self.call(dict(self.put,body="新正式决定"),bin="wiki")["ok"])
        self.brief()
        self.assertIn("新正式决定",p.read_text())
        page.unlink()
        self.brief()
        self.assertFalse(p.exists())
        self.assertEqual(self.call(dict(op="query",q="旧结论"))["total"],0)

    def test_invalidated(self):
        p=self.prepare()
        note=self.note(p)
        self.save(self.org/"data/founder/roles.md","bad")
        self.assertEqual(self.brief("failed")["invalid_topics"],1)
        self.assertFalse(p.exists() or note.exists())

    def test_manual(self):
        self.assertTrue(self.call(dict(op="offer",id="manual",text="自选"))["ok"])
        self.assertTrue(self.call(dict(self.put,scope="ceo",kind="research"),bin="wiki")["ok"])
        self.brief()
        p,=(self.learn/"inbox").glob("auto-*.md")
        self.assertIn("研究推测",p.read_text())
        self.assertEqual((self.learn/"inbox/manual.md").read_text(),"自选")

    def test_bad_note(self):
        p=self.prepare()
        note=self.note(p)
        r=json.loads(note.read_text())
        self.save(note,json.dumps(dict(r,generation=[0,0])))
        self.assertEqual(self.call(dict(op="query",q="反思材料"))["total"],0)
        self.save(note,"{")
        self.assertEqual(self.brief()["items"][0]["snippet"],"旧结论")

    def test_learning(self):
        b=learning.Learning()
        self.addCleanup(b.doCleanups)
        b.setUp()
        cfg=self.org/"daily.json"
        self.learn=b.root
        self.save(cfg,json.dumps(dict(json.loads(cfg.read_text()),learn=str(b.root))))
        p=self.prepare()
        b.step("saved")
        self.assertEqual(self.call(dict(op="query",q="可核实的反思"))["total"],1)
        self.brief()
        b.step("idle")
        (self.org/"data/founder/roles.md").unlink()
        self.brief()
        self.assertFalse(p.exists())
        self.assertEqual(list((b.root/"notes").iterdir()),[])
