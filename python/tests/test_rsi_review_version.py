"""Synthetic Manager installations only. No live delivery, accounts or timers."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
import json
import os
import unittest
from unittest.mock import patch

import test_rsi_goals as base


def now():
    return datetime.now(timezone.utc)


class Versions(unittest.TestCase):
    def setUp(self):
        case = base.Goals()
        self.addCleanup(case.doCleanups)
        case.setUp()
        self.f = case.f
        self.inbox = {}
        self.j = self.f.session("trial", review_verifier=self.inbox.get)
        self.j.goal("one", base.BUS, review_protocol=2)
        self.j.run_goal("one", "试验", lambda:base.RESULT)

    def read(self):
        return self.j.review_packet("one")

    def board(self):
        return self.f.board()["items"][0]["outcome"]

    def observe(self, ref, value=7, count=4, at=None, proof=None, window=24):
        when = at or now()
        self.j.observe("one",dict(ref=ref, after=value, count=count,
                                  at=when.isoformat(), windowHours=window), evidence=proof)
        return when

    def freeze(self, ref, due=None):
        p = self.read()
        message = dict(ref=ref,note="复核",action="hold" if due else "adjust")
        delivery = "d-"+ref
        self.inbox[delivery] = dict(key=p["facts"]["key"], basisId=p["basisId"],
                                    feedback=message.copy(),dueAt=due)
        return dict(item_id="one",feedback=message,expected_basis=p["basisId"],
                    delivery_ref=delivery,due_at=due)

    def snapshot(self):
        return {p.name:p.read_bytes() for p in self.j.root.iterdir()}

    def test_stale_and_replay(self):
        self.observe("a",12)
        a = self.freeze("a")
        stale = self.freeze("late")
        self.j.follow(**a)
        self.observe("b")
        before = self.snapshot()
        self.assertTrue(self.j.follow(**a)["replayed"])
        for args in [stale, dict(stale,expected_basis=self.read()["basisId"]),
                     dict(a,feedback=dict(a["feedback"],action="stop"))]:
            with self.assertRaises(ValueError):
                self.j.follow(**args)
        self.assertEqual(before,self.snapshot())
        self.assertEqual(self.j.pending()[0]["reason"],"review")
        self.assertEqual(self.board()["reviewStatus"]["currentRefs"],[])
        self.j.follow(**self.freeze("b"))
        self.assertFalse(self.j.pending())
        self.observe("c",12)
        self.assertNotEqual(a["expected_basis"],self.read()["basisId"])
        self.assertEqual(len(self.j.pending()),1)

    def test_direct_interleaving(self):
        self.observe("a",12)
        old = self.freeze("old")
        self.observe("b")
        b = self.freeze("b")
        self.assertEqual(self.read()["facts"]["gap"],3)
        for arg in (old,b):
            before=self.snapshot()
            with self.assertRaises(ValueError):
                self.j.follow(**old)
            self.assertEqual(before,self.snapshot())
            if arg is old:
                self.j.follow(**b)
        self.assertEqual(self.board()["reviewStatus"]["currentRefs"],["b"])

    def test_alias_and_private_fields(self):
        at=now()
        proof=self.proof(at)
        self.observe("a", at=at, proof=proof)
        p=self.read()
        self.j.follow(**self.freeze("advice"))
        self.observe("z",7.0,at=at.astimezone(timezone(timedelta(hours=8))),proof=proof)
        self.j.usage("one","cost","本地",dict(total_tokens=20))
        self.assertEqual(self.read()["basisId"],p["basisId"])
        self.assertFalse(self.j.pending())
        view=self.board()
        self.assertEqual(view["reviewStatus"],self.read()["reviewStatus"])
        self.assertEqual(view["reviewStatus"]["scope"],"business")
        for private in (p["basisId"],"sample9","d-advice","publishedAt","reviewReceipts"):
            self.assertNotIn(private,json.dumps(view))
        self.observe("other",at=at,proof=dict(proof,source="different"))
        self.assertEqual(self.read()["reviewStatus"]["state"],"manual")

    def proof(self,at):
        return dict(source="sample9",publishedAt=(at-timedelta(hours=24)).isoformat(),
                    revision=1,numerator=7,denominator=100,guard="pass")

    def test_hold_due(self):
        self.observe("a")
        due=now()+timedelta(hours=1)
        args=self.freeze("wait",due.isoformat())
        with self.assertRaises(ValueError):
            self.j.follow(**dict(args,due_at=None))
        self.j.follow(**args)
        self.assertFalse(self.j.pending())
        self.assertEqual(self.board()["reviewStatus"]["state"],"waiting")
        class Later(datetime):
            @classmethod
            def now(cls,tz):
                return due
        with patch.dict(self.j.pending.__globals__,datetime=Later):
            for _ in range(2):
                self.assertEqual([r["reason"] for r in self.j.pending()],["due_missing"])
        self.observe("b")
        self.assertEqual(self.j.pending()[0]["reason"],"review")

    def test_scope_and_protection(self):
        for i,(change,want) in enumerate([
                (dict(guard="unknown"),"observing"),(dict(numerator=8),"conflict"),
                (dict(guard="fail"),"blocked"),(dict(guard="conflict"),"conflict"),
                (dict(publishedAt=now().isoformat()),"observing"),({},"observing")]):
            name="n"+str(i)
            self.j.goal(name,base.BUS,review_protocol=2)
            self.j.run_goal(name,"合成",lambda:base.RESULT)
            at=now()
            evidence=dict(self.proof(at),**change)
            if not change:
                del evidence["numerator"],evidence["denominator"]
            self.j.observe(name,dict(at=at.isoformat(),ref="a",count=4,after=7,windowHours=24),
                           evidence=evidence)
            p=self.j.review_packet(name)
            self.assertIsNone(p["basisId"])
            self.assertEqual(p["reviewStatus"]["state"],want)

    def test_late_and_size(self):
        earlier=now()
        self.observe("a")
        self.j.follow(**self.freeze("seen"))
        self.observe("late",11,at=earlier)
        self.assertFalse(self.j.pending())
        at=self.observe("b",count=2)
        self.assertIsNone(self.read()["basisId"])
        self.assertIsNone(self.board()["gap"])
        self.observe("c",value=8,count=2,at=at)
        self.assertEqual(self.read()["reviewStatus"]["state"],"conflict")

    def test_late_bad_window(self):
        early=now()
        self.observe("a")
        self.j.follow(**self.freeze("seen"))
        self.observe("late",at=early,window=48)
        self.assertEqual(self.j.pending()[0]["reason"],"conflict")

    def test_authority_and_withdrawal(self):
        self.observe("a")
        a=self.freeze("a")
        before=self.snapshot()
        with self.assertRaises(ValueError):
            self.f.session("trial").follow(**a)
        with self.assertRaises(ValueError):
            self.j.follow("one",a["feedback"])
        with self.assertRaises(ValueError):
            self.j.goal("one",base.BUS)
        with patch.dict(os.environ,CODEX_THREAD_ID=self.f.ids[1]):
            with self.assertRaises(PermissionError):
                self.j.follow(**a)
        self.assertEqual(before,self.snapshot())
        self.j.withdraw_goal("one")
        with self.assertRaises(ValueError):
            self.j.follow(**a)
        self.assertFalse(self.j.pending())

    def test_two_processes(self):
        self.observe("a")
        calls=[self.freeze("x"),self.freeze("y")]
        def submit(args):
            code = f"""
inbox={self.inbox!r}
j=rsi_team.session('trial',review_verifier=inbox.get)
try:
    j.follow(**{args!r})
except ValueError:
    print('rejected')
else:
    print('accepted')
"""
            return self.f.child(0,code).stdout.strip()
        with ThreadPoolExecutor(2) as pool:
            self.assertCountEqual(pool.map(submit,calls),[b"accepted",b"rejected"])
        self.assertEqual(len(self.board()["followups"]),1)
        self.assertFalse(self.j.pending())

    def test_technical(self):
        self.j.goal("two",base.PLAN,review_protocol=2)
        self.j.run_goal("two","技术",lambda:dict(base.RESULT,guard="pass",ref="measure"))
        p=self.j.review_packet("two")
        note=dict(ref="review",action="continue",note="通过")
        self.inbox["request"]=dict(key=p["facts"]["key"],basisId=p["basisId"],feedback=note,dueAt=None)
        self.j.follow("two",note,expected_basis=p["basisId"],delivery_ref="request")
        item=next(i for i in self.f.board()["items"] if i["id"]=="two")
        self.assertEqual(item["outcome"]["reviewStatus"]["state"],"reviewed")
        self.assertIsNone(item["decision"])

    def test_same_rate_new_denominator_and_guard(self):
        t=now()
        proof=self.proof(t)
        self.observe("a",at=t,proof=proof)
        self.j.follow(**self.freeze("a"))
        self.observe("b",at=t,proof=dict(proof,revision=2,numerator=14,denominator=200))
        self.assertEqual(self.j.pending()[0]["reason"],"review")
        self.j.follow(**self.freeze("b"))
        self.observe("fail",at=t,proof=dict(proof,revision=3,guard="fail"))
        self.observe("later",at=t,proof=dict(proof,revision=4))
        self.assertEqual(self.j.pending()[0]["reason"],"blocked")
        self.assertIsNone(self.read()["basisId"])

    def test_recheck_capture_and_atomic_replace(self):
        self.observe("a")
        args=self.freeze("a")
        path,=[p for p in self.j.root.glob("*.json") if not p.name.startswith(".")]
        raw=path.read_bytes()
        def drift(ref):
            path.write_text("{}")
            return self.inbox[ref]
        with self.assertRaises(ValueError):
            self.f.session("trial",review_verifier=drift).follow(**args)
        path.write_bytes(raw)
        before=self.snapshot()
        with patch("os.replace",side_effect=OSError):
            with self.assertRaises(OSError):
                self.j.follow(**args)
        self.assertEqual(before,self.snapshot())
        with patch("os.replace",side_effect=self.replace_then_fail):
            with self.assertRaises(OSError):
                self.j.follow(**args)
        self.assertEqual(self.read()["reviewStatus"]["currentRefs"],["a"])
        self.assertFalse(self.j.pending())

    @staticmethod
    def replace_then_fail(src,dst):
        os.rename(src,dst)
        raise OSError("lost acknowledgement")

    def test_late_technical_result(self):
        self.j.goal("later",base.BUS,review_protocol=2)
        with self.assertRaises(RuntimeError):
            self.j.run_goal("later","合成",lambda: (_ for _ in ()).throw(RuntimeError()))
        self.j.observe("later",dict(ref="now",at=now().isoformat(),count=3,windowHours=24,after=7))
        p=self.j.review_packet("later")
        self.assertTrue(p["basisId"])
        self.j.finish("later",base.RESULT)
        self.assertEqual(p,self.j.review_packet("later"))

    def test_queries_and_legacy(self):
        old=self.f.session("old")
        old.goal("old",base.PLAN)
        old.run_goal("old","旧项",lambda:base.RESULT)
        old.follow("old",dict(ref="legacy",action="hold",note="观察"))
        with self.assertRaises(ValueError):
            old.review_packet("old")
        self.observe("a")
        before=self.snapshot()
        for _ in range(100):
            self.assertEqual(self.j.pending()[0]["reason"],"review")
        self.assertEqual(self.snapshot(),before)

    def test_native(self):
        case=base.Goals()
        self.addCleanup(case.doCleanups)
        case.setUp()
        org=base.orgs.Organizations()
        self.addCleanup(org.doCleanups)
        org.setUp()
        org.install("alpha")
        f=case.f
        f.config.update(org=str(org.orgs["alpha"]))
        thread=org.roles["alpha"]["manager"]
        os.environ["CODEX_THREAD_ID"]=thread
        f.rows[0]["members"][0]["binding"]["threadId"]=thread
        f.save()
        org.call("alpha","ceo","put","wiki",scope="shared",id="source",kind="research",
                 expected=0,title="合成",aliases=[],body="内容",sources=["fixture"])
        org.call("alpha","ceo","propose",expected=0,basis="合成",hypothesis="减少遗漏",
                 risk="耗时",source=dict(scope="shared",id="source",revision=1))
        org.call("alpha","manager","plan",expected=1,original="before",change="调整",
                 rollback="恢复",metric="遗漏",direction="lower",before=4,guard="无误报",proof="trial/start")
        j=f.session("trial",review_verifier=self.inbox.get)
        j.goal("same",base.PLAN,review_protocol=2)
        self.assertIsNone(j.review_packet("same")["basisId"])
        org.call("alpha","manager","measure",expected=2,candidate="after",metric="遗漏",
                 after=1,guard="pass",effects="无",proof="trial/end")
        p=j.review_packet("same")
        note=dict(ref="advice",note="复核",action="continue")
        self.inbox["delivery"]=dict(key=p["facts"]["key"],basisId=p["basisId"],feedback=note,dueAt=None)
        j.follow("same",note,expected_basis=p["basisId"],delivery_ref="delivery")
        org.call("alpha","liaison","review",expected=3,choice="keep",reason="通过")
        org.call("alpha","manager","decide",expected=4,choice="keep",reason="保留")
        self.assertEqual(p["basisId"],j.review_packet("same")["basisId"])
        row=case.view()
        self.assertEqual(row["decision"],"keep")
        self.assertEqual(row["outcome"]["reviewStatus"]["currentRefs"],["advice"])
        self.assertNotIn("_measurePin",row)

    def test_threshold_renewal_and_overrun(self):
        self.observe("tooSmall",count=2)
        self.assertIsNone(self.read()["basisId"])
        self.observe("enough",count=3)
        first=self.read()
        self.j.follow(**self.freeze("review"))
        self.observe("renewed",count=3)
        self.assertNotEqual(first["basisId"],self.read()["basisId"])
        self.assertEqual(self.j.pending()[0]["reason"],"review")
        at=now()
        self.observe("overrun",at=at,proof=self.proof(at-timedelta(hours=6)))
        self.assertEqual(self.read()["reviewStatus"]["state"],"conflict")
        self.assertIsNone(self.read()["basisId"])

    def test_unsupported_sibling(self):
        self.observe("a")
        self.j.goal("unknown",base.PLAN,review_protocol=2)
        ns=self.j.pending.__globals__
        path=self.j.root/ns["filename"](self.j._key("unknown"))
        data=json.loads(path.read_bytes())["data"]
        data["reviewProtocol"]=3
        ns["save"](path,data)
        self.assertEqual({p["item_id"]:p["reason"] for p in self.j.pending()},
                         {"unknown":"manual","one":"review"})
        with self.assertRaises(ValueError):
            self.j.review_packet("unknown")

    def test_bad_source_and_changed_generation(self):
        self.observe("a")
        args=self.freeze("advice")
        path,=[p for p in self.j.root.glob("*.json") if not p.name.startswith(".")]
        raw=path.read_bytes()
        data=json.loads(raw)
        data["receipts"].append(self.j._key("one"))
        path.write_text(json.dumps(data))
        before=self.snapshot()
        with self.assertRaises(ValueError):
            self.j.follow(**args)
        self.assertEqual(before,self.snapshot())
        path.write_bytes(raw)
        self.f.rows[0]["members"][0]["binding"]["revision"]=2
        self.f.save()
        with self.assertRaises(PermissionError):
            self.j.follow(**args)
        with self.assertRaises(ValueError):
            self.f.session("trial").review_packet("one")

    def test_precision_and_reference_conflict(self):
        at=self.observe("same")
        before=self.snapshot()
        with self.assertRaises(ValueError):
            self.j.observe("one",dict(ref="nano",after=7,count=4,windowHours=24,
                           at=at.strftime("%Y-%m-%dT%H:%M:%S.123456789Z")))
        self.assertEqual(self.snapshot(),before)
        with self.assertRaises(ValueError):
            self.observe("same",value=12,at=at)
        self.assertEqual(self.read()["reviewStatus"]["state"],"conflict")
        self.assertEqual(self.board()["observations"][0]["after"],7)
