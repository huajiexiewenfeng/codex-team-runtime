"""Synthetic daily lookup, managed inbox, and learner evidence."""
import fcntl
import json
import os
import unittest

import test_personal_daily as fixture
import test_personal_learning as learner


class Coverage(unittest.TestCase):
    auto = True
    setUp = fixture.Daily.setUp
    save = fixture.Daily.save
    call = fixture.Daily.call

    def put_body(self, text, **fields):
        self.assertTrue(self.call(dict(self.put,body=text,**fields),bin="wiki")["ok"])

    def brief(self):
        return self.call(dict(op="brief"))

    def test_partial(self):
        for i,body in enumerate(("文"*61+"目标","ﬃ"*40+"目标","文"*320+"目标","目标"+"文"*318)):
            self.put_body(body,expected=i)
            reply = self.call(dict(op="query",q="目标"))
            self.assertNotIn("learning_coverage",reply)
            item, = reply["items"]
            self.assertEqual(item["partial"],item["snippet"]!=body)
            if i==0:
                self.assertFalse(len(body)>320)
                self.assertTrue(item["partial"])
                self.assertEqual(item["snippet"],body[1:])
        self.assertFalse(item["partial"])

    def test_evidence(self):
        b = learner.Learning()
        self.addCleanup(b.doCleanups)
        b.setUp()
        cfg=self.org/"daily.json"
        self.save(cfg,json.dumps(dict(json.loads(cfg.read_text()),learn=str(b.root))))
        self.put_body("quiet"+"文"*1400)
        self.put_body("文"*1365+"a",id="short")
        coverage = self.brief()["learning_coverage"]
        for group in ("full","excerpt"):
            self.assertEqual(coverage[group],dict(total=1,unknown=1,first_quiet=0,candidate=0))
        files = [p for p in (b.root/"inbox").iterdir()]
        before = {p:(p.stat().st_ino,p.read_bytes()) for p in files}
        self.assertLess(len(next(p for p in files if "quiet" in p.read_text()).read_bytes()
                            .split(b"\n\n",1)[1]),4096)
        self.assertEqual(sorted(self.learn_once(b) for _ in range(2)),["quiet","saved"])
        coverage = self.brief()["learning_coverage"]
        self.assertEqual(coverage["excerpt"]["first_quiet"],1)
        self.assertEqual(coverage["full"]["candidate"],1)
        self.assertEqual(before,{p:(p.stat().st_ino,p.read_bytes()) for p in files})
        note,=(b.root/"notes").iterdir()
        note.unlink()
        self.assertEqual(self.brief()["learning_coverage"]["full"]["unknown"],1)
        self.put_body("修正",expected=1,sources=["new"])
        self.assertEqual(self.brief()["learning_coverage"]["full"]["unknown"],2)
        self.assertTrue(self.call(dict(op="withdraw",scope="founder",source="new"),bin="wiki")["ok"])
        self.assertEqual(self.brief()["learning_coverage"]["full"]["total"],1)

    def learn_once(self,b):
        return json.loads(b.execute([b.root/"learn","once","--skip-hid"]).stdout)["status"]

    def test_ambiguous(self):
        self.put_body("单页")
        self.brief()
        owned=json.loads((self.org/"daily-owned.json").read_text())
        name,=owned["_formal"]
        row=dict(owned[name],done=True,step=1,due=100)
        state=self.learn/"state.json"
        for change in (dict(pending=True),dict(held="uncertain"),dict(due=None),
                       dict(step=True),dict(step=2),dict(sha="wrong"),dict(generation=[0,0])):
            self.save(state,json.dumps(dict(items={name:dict(row,**change)})))
            self.assertEqual(self.brief()["learning_coverage"]["full"]["unknown"],1)
        self.save(state,"{")
        self.assertEqual(self.brief()["learning_coverage"]["full"]["unknown"],1)
        self.save(state,json.dumps(dict(items={name:row})))
        self.save(self.learn/"notes"/(name+".json"),"{}")
        self.assertEqual(self.brief()["learning_coverage"]["full"]["unknown"],1)

    def test_lock_and_failure(self):
        self.put_body("片段")
        self.brief()
        fd=os.open(self.learn,os.O_RDONLY)
        try:
            fcntl.flock(fd,fcntl.LOCK_EX)
            reply=self.brief()
            self.assertEqual(reply["sync"],"pending")
            self.assertIsNone(reply["learning_coverage"])
        finally:
            os.close(fd)
        p,=(self.learn/"inbox").iterdir()
        self.save(p,"篡改")
        reply=self.brief()
        self.assertEqual(reply["sync"],"failed")
        self.assertIsNone(reply["learning_coverage"])
        self.assertEqual(reply["items"][0]["snippet"],"片段")
        self.assertFalse(self.call(dict(op="brief"),"liaison")["ok"])
