"""Opt-in foreground continuity on temporary linked registries only."""
import json
import unittest
from codex_team_context import discovery as ds
if __package__:
    from .test_discovery_front import Linked, finish, holder
else:
    from test_discovery_front import Linked, finish, holder


class Continuity(unittest.TestCase):
    def setUp(self):
        self.f = f = Linked().__enter__()
        self.addCleanup(f.__exit__)
        f.change("grant", f.grant)
        self.req = dict(op="edit", fromEpoch=1, fromRevision=1, confirmation="edit-proof",
                        priorConfirmation=None, goal=dict(f.grant["goal"], metric="better"),
                        due=f.grant["due"]+1, review=True)

    def recall(self, revision=1, prior=False):
        return self.f.call("recall", dict(revision=revision, prior=prior))

    def rejected(self, method, req):
        before = self.f.control.read_bytes()
        with self.assertRaises(ValueError):
            self.f.call(method,req)
        self.assertEqual(before,self.f.control.read_bytes())

    def test_handoff_and_stop(self):
        f = self.f
        f.call("append", dict(id="first", category="negative"))
        r = f.claim("claim")
        self.rejected("revise",self.req)
        self.assertTrue(self.recall()["claimed"])
        q = dict(finish(r,"answer"),decision="stop",question="idea",counter="counterexample")
        result = f.call("conclude",q)
        self.assertEqual(f.call("conclude",q),result)
        self.rejected("conclude",dict(q,counter="other"))
        self.assertEqual(self.recall()["last"]["questionDecision"],"stop")
        f.call("append", dict(id="second", category="fresh"))
        f.call("append", dict(id="third", category="later"))
        req = dict(self.req,priorConfirmation="approved-summary")
        edit = f.change("revise",req)
        before = f.control.read_bytes()
        self.assertEqual(f.call("revise",req),edit)
        self.assertIsNone(self.recall(2)["prior"])
        view = self.recall(2,True)
        self.assertEqual(before,f.control.read_bytes())
        self.assertEqual((view["completed"],view["outstanding"],view["last"]),(1,2,None))
        self.assertEqual(view["prior"]["last"]["counter"],"counterexample")
        self.assertFalse(any(x in json.dumps(view) for x in ("token","negative","fresh","runId")))
        self.rejected("conclude",q)
        env = f.call("read",{})["pending"]
        self.assertEqual(env["fact"],2)
        r2 = f.call("record",dict(op="second",action="claim",revision=2,envelope=env))
        self.assertEqual(f.call("read",dict(view="material",**holder(r2))),dict(category="fresh"))
        ask = dict(revision=2,prior=False,holder=holder(r2))
        self.rejected("recall",dict(ask,holder=holder(r)))
        projected = f.call("recall",ask)
        self.assertEqual(projected["material"],dict(category="fresh"))
        self.assertNotIn(r2["token"],json.dumps(projected))
        f.call("record",dict(finish(r2,"stopgoal"),decision="stop",revision=2))
        view = self.recall(2)
        self.assertEqual((view["status"],view["outstanding"]),("stopped",1))
        f.change("renew",dict(f.grant,goal=req["goal"],due=req["due"],revision=2,confirmation="again"))
        self.rejected("recall",dict(revision=2,prior=True))
        self.assertIsNone(self.recall(2)["last"])
        self.rejected("revise",req)

    def test_due_once(self):
        f = self.f
        self.rejected("revise",dict(self.req,goal=f.grant["goal"],due=f.grant["due"]))
        f.change("revise",dict(self.req,due=1))
        for expected in ("baseline", "review"):
            env = f.call("read",{})["pending"]
            self.assertEqual(env["reason"],expected)
            run = f.call("record",dict(action="claim",revision=2,op=expected,envelope=env))
            f.call("record",dict(finish(run,"done-"+expected),revision=2))
        f.change("revise",dict(self.req,op="edit2",fromEpoch=2,fromRevision=2,due=1,
                               goal=f.grant["goal"],confirmation="third"))
        self.assertTrue(self.recall(3)["scope"]["reviewed"])

    def test_authority(self):
        f = self.f
        for delta in (dict(fromEpoch=True),dict(fromRevision=2),dict(goal=dict(self.req["goal"],id="other")),
                      dict(confirmation="confirm-1"),dict(priorConfirmation="edit-proof"),
                      dict(expires=f.grant["expires"]+1),dict(review=1)):
            self.rejected("revise",dict(self.req,**delta))
        f.change("revise",dict(self.req,review=False))
        self.rejected("revise",self.req)
        self.rejected("recall",dict(revision=2,prior=True))
        self.rejected("recall",dict(revision=1,prior=False))
        self.rejected("revise",dict(self.req,op="third",fromEpoch=2,fromRevision=2,confirmation="new"))
        f.config["epoch"] = 1
        self.rejected("revise",self.req)
        f.config["epoch"] = 2
        f.change("revoke",{})
        self.rejected("recall",dict(revision=2,prior=False))
        self.rejected("revise",dict(self.req,op="third",fromEpoch=3,fromRevision=2,confirmation="new"))

    def test_extension_and_no_rescan(self):
        f = self.f
        f.call("append",dict(id="one",category="only"))
        f.call("record",finish(f.claim("one"),"first"))
        doc = json.loads(f.control.read_bytes())
        marker = {"opaque":["no-copy"]}
        doc["state"]["initiatives"] = marker
        doc["checksum"] = ds.digest(doc["state"])
        f.control.write_bytes(ds.encode(doc))
        f.change("revise",self.req)
        self.assertEqual(json.loads(f.control.read_bytes())["state"]["initiatives"],marker)
        self.assertNotIn("no-copy",json.dumps(self.recall(2)))
        env = f.call("read",{})["pending"]
        self.assertEqual((env["fact"],env["start"],env["end"]),(0,1,1))
        r = f.call("record",dict(action="claim",op="new",revision=2,envelope=env))
        f.call("record",dict(finish(r,"newfinish"),revision=2))
        self.assertEqual(self.recall(2)["status"],"quiet")
