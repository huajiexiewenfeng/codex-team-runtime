"""Only synthetic workspaces, dedicated turn metadata and offline projections."""
import hashlib
import json
import unittest
from uuid import uuid4

if __package__:
    from . import test_rsi_board as fixture, test_rsi_board_orgs as orgs
else:
    import test_rsi_board as fixture
    import test_rsi_board_orgs as orgs

board,put=fixture.board,fixture.put


def pair(team,rnd,name,thread,at):
    b=dict(team=team,round=rnd,id=name,op="plan",actor="manager",version=2,at=at,
           hostId="local",threadId=thread,turnId=str(uuid4()),exclusive=True)
    r=dict(b,status="completed",startedAt=at,completedAt=at,usage=dict(
        input_tokens=100,cached_input_tokens=60,output_tokens=20,reasoning_output_tokens=10,total_tokens=120))
    return b,r


class Usage(unittest.TestCase):
    def setUp(self):
        f=fixture.Tests()
        self.addCleanup(f.doCleanups)
        f.setUp()
        self.page,self.record=f.native()
        self.pack=f.pack
        put(self.pack,dict(items=[]))
        self.b,self.r=pair("a","run-1","fix",str(uuid4()),fixture.AT)
        self.assign=f.root/"bindings.json"
        self.usage=f.root/"receipts.json"
        self.cfg=f.cfg
        self.opt=dict(roles={"a":{"manager":self.b["threadId"]}},
                      bindings=str(self.assign),receipts=str(self.usage))
        self.cfg["codexUsage"]=self.opt
        put(self.assign,dict(bindings=[self.b]))
        put(self.usage,dict(receipts=[self.r]))

    def tokens(self):
        data=board.snapshot(self.cfg)
        for private in (self.b["threadId"],self.b["turnId"],str(self.page),"exclusive","startedAt"):
            self.assertNotIn(private,str(data))
        return data["items"][0]["tokens"]

    def test_refresh(self):
        expected=dict(total=120,input=100,cached=60,output=20,sources=["Codex"],coverage="partial")
        self.assertEqual(self.tokens(),expected)
        self.usage.unlink()
        self.assertIsNone(self.tokens()["total"])
        put(self.usage,dict(receipts=[self.r,self.r]))
        put(self.assign,dict(bindings=[self.b,self.b]))
        self.assertEqual(self.tokens(),expected)
        self.usage.chmod(0o644)
        self.assertIsNone(self.tokens()["total"])
        self.usage.chmod(0o600)
        self.opt["roles"]={}
        self.assertIsNone(self.tokens()["total"])
        self.cfg.pop("codexUsage")
        self.assertEqual(self.tokens()["coverage"],"missing")

    def test_drift(self):
        for diff in (dict(hostId="remote"),dict(exclusive=1),dict(exclusive=False),dict(actor="ceo"),
                     dict(op="measure"),dict(id="other"),dict(team="other"),dict(round="other"),
                     dict(version=True),dict(version=3),dict(at="2026-01-01T00:00:01Z"),
                     dict(threadId=str(uuid4())),dict(turnId="bad")):
            with self.subTest(diff=diff):
                put(self.assign,dict(bindings=[dict(self.b,**diff)]))
                put(self.usage,dict(receipts=[dict(self.r,**diff)]))
                self.assertIsNone(self.tokens()["total"])
        put(self.assign,dict(bindings=[self.b]))
        for diff in (dict(status="running"),dict(turnId=str(uuid4())),dict(error="failed"),
                     dict(completedAt=None),dict(startedAt="2026-01-01T02:00:00Z"),dict(exclusive=1)):
            put(self.usage,dict(receipts=[dict(self.r,**diff)]))
            self.assertIsNone(self.tokens()["total"])

    def test_units(self):
        for diff in (dict(cached_input_tokens=101),dict(reasoning_output_tokens=21),
                     dict(input_tokens=True),dict(total_tokens=130),dict(output_tokens=-2),
                     dict(input_tokens=2**53),dict(cached_input_tokens=None),dict(outputTokens=20)):
            put(self.usage,dict(receipts=[dict(self.r,usage=dict(self.r["usage"],**diff))]))
            self.assertIsNone(self.tokens()["total"])
        usage=dict(inputTokens=100,cachedInputTokens=60,outputTokens=20,reasoningOutputTokens=10,totalTokens=120)
        put(self.usage,dict(receipts=[dict(self.r,usage=usage)]))
        self.assertEqual(self.tokens()["total"],120)
        put(self.usage,dict(receipts=[self.r,dict(self.r,usage=dict(self.r["usage"],cached_input_tokens=2))]))
        self.assertEqual(self.tokens()["coverage"],"conflict")

    def test_cross_source(self):
        rid=hashlib.sha256(("codex-turn|"+self.b["threadId"]+"|"+self.b["turnId"]).encode()).hexdigest()
        old=dict(team="a",round="run-1",id="fix",receiptId=rid,input=100,cached=60,
                 output=20,total=120,source="Codex",coverage="partial")
        put(self.pack,dict(receipts=[old]))
        self.assertEqual(self.tokens()["total"],120)
        for diff in (dict(id="different"),dict(total=119),dict(round="other"),dict(source="本地")):
            put(self.pack,dict(receipts=[dict(old,**diff)]))
            self.assertEqual(self.tokens()["coverage"],"conflict")
            self.assertIsNone(self.tokens()["total"])
        put(self.pack,dict(receipts=[dict(old,receiptId="other",input=None,cached=None,
                                         output=None,total=2**53-1)]))
        self.assertIsNone(self.tokens()["total"])
        self.assertEqual(self.tokens()["coverage"],"conflict")

    def test_conflicting_assignment(self):
        put(self.assign,dict(bindings=[self.b,dict(self.b,id="different")]))
        self.assertIsNone(self.tokens()["total"])
        put(self.assign,dict(bindings=[self.b]))
        self.opt["roles"]["b"]={"ceo":self.b["threadId"]}
        self.assertIsNone(self.tokens()["total"])

    def test_competing_turns_for_one_action(self):
        other=dict(self.b,turnId=str(uuid4()))
        competing=dict(self.r,**other)
        put(self.assign,dict(bindings=[self.b,other]))
        put(self.usage,dict(receipts=[competing,self.r]))
        self.assertEqual(self.tokens()["coverage"],"conflict")
        self.assertIsNone(self.tokens()["total"])

        measure=dict(self.b,turnId=str(uuid4()),op="measure",version=3)
        cost=dict(self.r,**measure,usage=dict(self.r["usage"],cached_input_tokens=70))
        put(self.assign,dict(bindings=[measure,other,self.b,measure]))
        rid=hashlib.sha256(("codex-turn|"+other["threadId"]+"|"+other["turnId"]).encode()).hexdigest()
        put(self.pack,dict(receipts=[dict(team="a",round="run-1",id="fix",receiptId=rid,
            input=100,cached=60,output=20,total=120,source="Codex",coverage="partial")]))
        for rows in ([cost,self.r,competing,cost],[competing,cost],[cost,self.r]):
            put(self.usage,dict(receipts=rows))
            self.assertEqual(self.tokens(),dict(total=120,input=100,cached=70,output=20,
                                               coverage="conflict",sources=["Codex"]))
        put(self.pack,dict(items=[]))
        put(self.assign,dict(bindings=[measure,self.b,self.b]))
        put(self.usage,dict(receipts=[self.r,cost,self.r]))
        self.assertEqual(self.tokens(),dict(total=240,input=200,cached=130,output=40,
                                           coverage="partial",sources=["Codex"]))

    def test_two_turns_and_missing_counterpart(self):
        b=dict(self.b,turnId=str(uuid4()),op="measure",version=3)
        r=dict(self.r,**b)
        put(self.assign,dict(bindings=[self.b,b]))
        self.assertEqual(self.tokens()["total"],120)
        put(self.usage,dict(receipts=[self.r,r]))
        self.assertEqual(self.tokens(),dict(total=240,input=200,cached=120,output=40,
                                          coverage="partial",sources=["Codex"]))
        put(self.usage,dict(receipts=[self.r,dict(r,exclusive=False)]))
        self.assertEqual(self.tokens()["total"],120)
        self.assertEqual(self.tokens()["coverage"],"conflict")
        self.assign.unlink()
        self.assertIsNone(self.tokens()["total"])

    def test_native_only_extra_fields_rejected(self):
        put(self.usage,dict(receipts=[dict(self.r,message="must not appear")]))
        self.assertIsNone(self.tokens()["total"])
        self.assertNotIn("must not appear",str(board.snapshot(self.cfg)))

    def test_native_only(self):
        put(self.page.parent/".withdrawn.json",{board.wiki.fingerprint("private"):"ceo"})
        self.assertFalse(board.snapshot(self.cfg)["items"])
        del self.cfg["org"]
        put(self.pack,dict(items=[dict(team="a",round="run-1",id="fix",at=fixture.AT,title="归档")]))
        self.assertIsNone(self.tokens()["total"])

    def test_real_tools_with_synthetic_roles(self):
        f=orgs.Organizations()
        self.addCleanup(f.doCleanups)
        f.setUp()
        f.install("alpha")
        f.start("alpha")
        data=f.refresh()[0]["alpha"]
        self.assertIsNone(data["decision"])
        b,r=pair("alpha","trial","same",f.roles["alpha"]["manager"],data["history"][1]["at"])
        paths=dict(roles={"alpha":f.roles["alpha"]},bindings=str(self.assign),receipts=str(self.usage))
        put(f.cfg,dict(f.config,codexUsage=paths))
        put(self.assign,dict(bindings=[b]))
        put(self.usage,dict(receipts=[r]))
        self.assertEqual(f.refresh()[0]["alpha"]["tokens"]["total"],120)
        f.call("alpha","manager","decide",expected=4,choice="withdraw",reason="停止试用")
        x=f.refresh()[0]["alpha"]
        self.assertEqual((x["decision"],x["tokens"]["total"]),("withdraw",120))
        f.call("alpha","ceo","withdraw","wiki",scope="shared",source="fixture")
        self.assertNotIn("alpha",f.refresh()[0])


if __name__=="__main__":
    unittest.main()
