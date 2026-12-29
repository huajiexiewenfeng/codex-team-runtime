"""Shared-method read policy. All organizations and role identifiers are temporary."""
import json
import unittest
from pathlib import Path
import test_rsi_board_orgs as fixtures
import rsi_board_data as board
import rsi_goals as goals


class Methods(unittest.TestCase):
    def setUp(self):
        t=self.t=fixtures.Organizations()
        self.addCleanup(t.doCleanups)
        t.setUp()
        t.install("alpha")
        self.org=t.orgs["alpha"]
        self.team="alpha"
        self.roles=t.roles[self.team]
        self.root=t.root/"items"
        self.root.mkdir(mode=0o700)
        self.policy=t.root/"methods.json"
        self.rules=dict(team="alpha",binding=board.wiki.fingerprint([str(self.org),self.roles]),
                        since="2020-01-01T00:00:00Z",enabled=True,history={})
        fixtures.put(self.policy,self.rules)
        self.c=dict(t.config,overrides={},roots={"alpha":str(self.root)})
        fixtures.put(t.cfg,self.c)
        self.person=dict(id="lead",role="Manager",lifecycle="active",
                         binding=dict(threadId=self.roles["manager"],hostId="local",revision=1))
        self.reg=Path(self.c["registry"])
        self.register(self.person)
        self.key=dict(team="alpha",round="trial",id="same")

    def register(self,person):
        fixtures.put(self.reg,dict(teams=[dict(id="alpha",name="Test",leaderMemberId="lead",members=[person])]))

    def call(self,*a,**kw):
        self.t.call("alpha",*a,**kw)

    def plan(self,author="ceo",actor="ceo",scope="shared",kind="method"):
        self.call(author,"put","wiki",scope=scope,id="source",kind=kind,
                  expected=0,title="Synthetic",aliases=[],body="PRIVATE_BODY",sources=["PRIVATE_PROOF"])
        self.call(actor,"propose",expected=0,basis="PRIVATE_BASIS",hypothesis="PRIVATE_HYP",
                  risk="PRIVATE_RISK",source=dict(scope=scope,id="source",revision=1))
        self.call("manager","plan",expected=1,original="v1",change="调整顺序",
                  rollback="还原",metric="遗漏",direction="lower",before=4,guard="对照",proof="trial/start")
        self.h,self.pin=board.imp.read_record(board.wiki,self.org/"data/.improve","same")
        self.doc=dict(key=self.key,plan=dict(kind="trial",purpose="减少遗漏",metric="遗漏",
                      direction="lower",unit="项",before=4,target=1),
                      binding=goals.digest(["alpha","lead",self.roles["manager"],1,str(self.reg),None]),
                      frozenAt=board.wiki.now(),anchor=board.wiki.fingerprint([self.h,self.pin]),native=True,
                      durationMs=None,observations=[],followups=[],conflict=False,withdrawn=False,reviewed=None)
        self.f=self.root/goals.filename(self.key)
        goals.save(self.f,self.doc)

    def view(self,n=1):
        data=board.snapshot(board.config(self.t.cfg))
        self.assertEqual(len(data["items"]),n)
        for word in ("PRIVATE_","_method","_nativePin",self.rules["binding"],*self.roles.values()):
            self.assertNotIn(word,json.dumps(data))
        if n:return data["items"][0]
        self.assertTrue(data["teams"][0]["issues"])

    def test_late_steps_and_revoke(self):
        self.plan()
        self.assertEqual(self.view()["outcome"]["state"],"pending")
        self.call("manager","measure",expected=2,candidate="v2",metric="遗漏",
                  after=1,guard="pass",effects="无",proof="trial/end")
        self.assertEqual(self.view()["outcome"]["gap"],0)
        self.call("liaison","review",expected=3,choice="keep",reason="通过")
        self.assertIsNone(self.view()["decision"])
        self.call("manager","decide",expected=4,choice="keep",reason="保留")
        x=self.view()
        self.assertEqual((x["decision"],x["stage"],len(x["history"])),("keep","decide",5))
        self.assertEqual(x["tokens"]["coverage"],"missing")
        self.assertEqual(x,self.view())
        self.call("ceo","withdraw","wiki",scope="shared",source="PRIVATE_PROOF")
        self.view(0)

    def test_liaison_and_revision(self):
        self.plan(author="liaison",actor="liaison")
        self.view()
        self.call("liaison","put","wiki",scope="shared",id="source",kind="method",
                  expected=1,title="Changed",aliases=[],body="PRIVATE_BODY",sources=["PRIVATE_PROOF"])
        self.view(0)

    def test_cannot_relabel(self):
        self.plan()
        for field in ("metric","title","round","reason"):
            fixtures.put(self.t.cfg,dict(self.c,overrides={"same":{field:"other"}}))
            self.view(0)
        fixtures.put(self.t.cfg,self.c)
        fixtures.put(self.root/"extra.json",dict(items=[dict(self.key,title="fake",round="wrong")]))
        self.assertEqual(self.view()["round"],"trial")

    def test_role_binding(self):
        self.plan()
        self.register(dict(self.person,lifecycle="retired"))
        self.view(0)
        self.register(self.person)
        changed=dict(self.roles,liaison=self.roles["ceo"],ceo=self.roles["liaison"])
        fixtures.put(self.org/"binding.json",{"threads":changed})
        self.view(0)

    def test_policy_required(self):
        self.plan()
        self.policy.unlink()
        self.view(0)
        for k,v in [("team","other"),("enabled",False),("enabled",1),("binding","bad"),("since","bad")]:
            fixtures.put(self.policy,dict(self.rules,**{k:v}))
            self.view(0)
        fixtures.put(self.policy,self.rules)
        self.policy.chmod(0o644)
        self.view(0)

    def test_no_foreign_author(self):
        self.plan(author="manager")
        self.view(0)

    def test_no_facts(self):
        self.plan(author="manager",scope="team",kind="fact")
        self.view(0)

    def test_goal_required(self):
        self.plan()
        self.f.unlink()
        self.view(0)
        for k,v in [("withdrawn",True),("binding","x"),("anchor","x"),("conflict",True),
                    ("native",False),("frozenAt","2000-01-01T00:00:00Z"),("plan",dict(self.doc["plan"],before=9))]:
            goals.save(self.f,dict(self.doc,**{k:v}))
            self.view(0)
        self.call("manager","measure",expected=2,candidate="v2",metric="遗漏",
                  after=1,guard="pass",effects="无",proof="trial/end")
        goals.save(self.f,dict(self.doc,frozenAt="2100-01-01T00:00:00Z"))
        self.view(0)

    def test_exact_history_and_no_fallback(self):
        self.plan()
        historical=dict(self.rules,since="2100-01-01T00:00:00Z")
        fixtures.put(self.policy,historical)
        self.view(0)
        approved=board.wiki.fingerprint([board.wiki.fingerprint([self.h,self.pin]),self.doc])
        fixtures.put(self.policy,dict(historical,history={"same":approved}))
        self.view()
        goals.save(self.f,dict(self.doc,plan=dict(self.doc["plan"],target=3)))
        self.view(0)
        goals.save(self.f,self.doc)
        fixtures.put(self.policy,dict(self.rules,history={"same":"wrong"}))
        self.view(0)

if __name__=="__main__":
    unittest.main()

