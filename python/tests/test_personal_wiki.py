import concurrent.futures
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from codex_team_context import personal_wiki as w


class Wiki(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.put = dict(op="put",scope="team",id="models",expected=0,title="模型分工",
                        aliases=["家里助手"],body="独立研究\n\n## 反例\n\n    @meta hi",
                        kind="research",sources=["证据1","证据1"])
        self.get = dict(op="get",scope="team",id="models")

    def call(self, r, actor="liaison"):
        return w.handle(self.root,actor,r)

    def test_roundtrip(self):
        self.assertEqual(self.call(self.put)["revision"],1)
        self.assertTrue(self.call(self.put)["replay"])
        self.assertEqual(self.call(self.get)["body"],self.put["body"])
        for term in ("模型","助手","反例","证据1"):
            self.assertEqual(len(self.call(dict(op="find",q=term))["items"]),1)
        old = (self.root/"team/index.sqlite3").read_bytes()
        self.assertTrue(self.call(dict(self.put,expected=1,title="修正",body="新的"))["ok"])
        self.assertFalse(self.call(self.put)["ok"])
        self.assertEqual(self.call(dict(self.get,op="history"))["items"][0]["sources"],["证据1"])
        (self.root/"team/index.sqlite3").write_bytes(old)
        (self.root/"team/index.sqlite3").chmod(0o600)
        self.assertEqual(self.call(dict(op="find",q="反例"))["items"],[])
        (self.root/"team/index.sqlite3").unlink()
        self.assertEqual(self.call(dict(op="rebuild"))["count"],1)

    def test_access(self):
        for scope,kind in (("ceo","research"),("founder","decision")):
            request = dict(self.put,scope=scope,kind=kind)
            self.assertTrue(self.call(request,"ceo")["ok"])
            for role in ("liaison","manager"):
                self.assertFalse(self.call(request,role)["ok"])
                self.assertFalse(self.call(dict(self.get,scope=scope),role)["ok"])
                self.assertFalse(self.call(dict(op="rebuild",scope=scope),role)["ok"])
                self.assertEqual(self.call(dict(op="find",q="模型"),role)["items"],[])
        self.assertFalse(self.call(self.put,"ceo")["ok"])
        self.assertTrue(self.call(self.put)["ok"])
        self.assertFalse(self.call(dict(self.put,expected=1,kind="fact"),"manager")["ok"])
        self.assertTrue(self.call(self.get,"manager")["ok"])
        for bad in (dict(actor="ceo"),dict(expected=True),dict(id="../file")):
            self.assertFalse(self.call(dict(self.put,**bad))["ok"])
        self.assertFalse(self.call(self.get,"worker")["ok"])

    def test_withdraw(self):
        self.call(self.put)
        self.call(dict(self.put,expected=1,title="补充"))
        self.call(dict(op="rebuild"))
        q = dict(op="withdraw",scope="team",source="证据1")
        self.assertFalse(self.call(q,"manager")["ok"])
        self.assertTrue(self.call(q)["ok"])
        self.assertTrue(self.call(q)["replay"])
        r = self.call(self.get)
        self.assertEqual(r["status"],"needs_review")
        self.assertNotIn("body",r)
        self.assertNotIn("反例",str(self.call(dict(self.get,op="history"))))
        self.assertFalse(self.call(dict(self.put,expected=r["revision"]))["ok"])
        self.assertEqual(self.call(dict(op="find",q="助手"))["items"],[])
        self.assertTrue(self.call(dict(self.put,expected=r["revision"],sources=["独立材料"],body="重验"))["ok"])

    def test_concurrency(self):
        with concurrent.futures.ThreadPoolExecutor(2) as pool:
            answers=list(pool.map(self.call,[self.put,dict(self.put,title="其他")]))
        self.assertEqual(sum(x["ok"] for x in answers),1)
        self.assertEqual(self.call(self.get)["revision"],1)

    def test_fault(self):
        self.call(self.put)
        with patch.object(w.os,"replace",side_effect=OSError):
            self.assertFalse(self.call(dict(self.put,expected=1))["ok"])
        self.assertEqual(self.call(self.get)["revision"],1)
        with patch.object(w,"scrub",side_effect=[None,OSError()]):
            self.assertFalse(self.call(dict(op="withdraw",scope="team",source="证据1"))["ok"])
        self.assertNotIn("body",self.call(self.get))
        (self.root/"ceo").symlink_to(self.root/"team")
        self.assertFalse(self.call(dict(self.get,scope="ceo"),"ceo")["ok"])

    def test_source_owner(self):
        self.assertTrue(self.call(dict(self.put,id="fact",kind="fact"),"manager")["ok"])
        self.assertTrue(self.call(dict(self.put,sources=["证据1","研究2"]))["ok"])
        q = dict(op="withdraw",scope="team",source="证据1")
        self.assertFalse(self.call(q)["ok"])
        self.assertTrue(self.call(q,"manager")["ok"])
        self.assertEqual(self.call(self.get)["status"],"needs_review")
        self.assertNotIn("sourceHashes",self.call(self.get))
        self.assertTrue(self.call(dict(q,source="研究2"))["ok"])

    def test_corrected_page_not_rolled_back(self):
        self.call(self.put)
        current = dict(self.put,expected=1,sources=["更正"],body="更正后的结论")
        self.call(current)
        self.call(dict(op="withdraw",scope="team",source="更正"))
        self.assertEqual(self.call(self.get)["status"],"needs_review")
        self.assertFalse(self.call(self.put)["ok"])
        self.assertFalse(self.call(dict(op="find",q="独立研究"))["items"])
