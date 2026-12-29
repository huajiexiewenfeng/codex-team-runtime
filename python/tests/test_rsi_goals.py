"""Temporary manager installations; no real data or model access."""
import os
import shutil
import unittest
from datetime import datetime, timezone, timedelta
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch
import test_rsi_team as team
import test_rsi_board_orgs as orgs

PLAN=dict(purpose="减少遗漏",metric="遗漏",unit="项",before=4,target=1,direction="lower")
RESULT=dict(change="核对",metric="遗漏",unit="项",before=4,after=1,direction="lower")
BUS=dict(purpose="提高比例",metric="完成率",unit="%",before=5,target=10,direction="higher",
         kind="business",windowHours=24,minSample=3)


class Goals(unittest.TestCase):
    def setUp(self):
        self.f=f=team.TeamTest()
        self.addCleanup(f.doCleanups)
        f.setUp()
        shutil.copyfile(team.SRC/"scripts/rsi_goals.py",f.home/"rsi_goals.py")
        self.j=f.session("trial")

    def view(self):
        return self.f.board()["items"][0]

    def test_flow(self):
        j=self.j
        with self.assertRaises(ValueError):
            j.run_goal("one","示例",self.fail)
        j.goal("one",PLAN)
        j.goal("one",PLAN)
        self.assertEqual(j.pending()[0]["reason"],"not_started")
        self.assertFalse(self.f.board()["items"])
        j.run_goal("one","示例",lambda:RESULT)
        j.usage("one","receipt","本地",dict(input_tokens=5,output_tokens=2,cached_tokens=3))
        self.f.child(0,'import rsi_team; j=rsi_team.session("trial");j.run_goal("one","示例",lambda:1/0)')
        row=self.view()
        self.assertEqual(row["tokens"]["total"],7)
        out=row["outcome"]
        self.assertEqual((out["state"],out["gap"]),("met",0))
        self.assertGreaterEqual(out["durationMs"],0)
        self.assertIsNone(row["decision"])
        self.assertEqual(j.pending()[0]["reason"],"review")
        j.follow("one",dict(ref="advice",note="继续观察",action="hold"))
        self.assertFalse(j.pending())
        self.assertEqual(len(self.view()["outcome"]["followups"]),1)
        with self.assertRaises(ValueError):
            j.goal("one",dict(PLAN,target=2))
        j.withdraw_goal("one")
        self.assertNotIn("outcome",self.view())
        with self.assertRaises(ValueError):
            j.goal("one",PLAN)

    def test_lost_capture(self):
        j=self.j
        j.goal("one",PLAN)
        j.run_goal("one","示例",lambda:RESULT)
        pack,=[p for p in j.root.glob("*.json") if not p.name.startswith(".")]
        pack.unlink()
        with self.assertRaises(ValueError):
            j.run_goal("one","示例",self.fail)
        self.assertFalse(pack.exists())

    def test_late(self):
        j=self.j
        j.goal("one",BUS)
        j.run("one","业务",lambda:RESULT)
        self.assertEqual(self.view()["outcome"]["state"],"pending")
        start=datetime.now(timezone.utc)
        obs=dict(ref="first",at=start.isoformat(),count=1,after=15,windowHours=24)
        j.observe("one",obs)
        self.assertEqual(self.view()["outcome"]["state"],"pending")
        second=dict(obs,ref="second",at=datetime.now(timezone.utc).isoformat(),count=4,after=7.9)
        j.observe("one",second)
        j.observe("one",second)
        middle=dict(obs,ref="late",at=(start+timedelta(microseconds=1)).isoformat(),count=3)
        j.observe("one",middle)
        out=self.view()["outcome"]
        self.assertEqual((out["state"],out["gap"],out["count"]),("miss",2.1,4))
        self.assertEqual(len(out["observations"]),3)
        with self.assertRaises(ValueError):
            j.observe("one",dict(second,count=6))
        self.assertEqual(self.view()["outcome"]["state"],"conflict")

    def test_denials(self):
        j=self.j
        for diff in (dict(unit="https://example"),dict(target=True),dict(extra=1),dict(target=float("nan"))):
            with self.assertRaises(ValueError):
                j.goal("one",dict(PLAN,**diff))
        j.run("past","旧版",lambda:RESULT)
        with self.assertRaises(ValueError):
            j.goal("past",PLAN)
        j.goal("one",PLAN)
        j.run("one","示例",lambda:dict(RESULT,before=3))
        self.assertEqual(j.pending()[0]["state"],"conflict")
        self.assertEqual(self.f.session("elsewhere").pending(),[])
        with patch.dict(os.environ,CODEX_THREAD_ID=self.f.ids[1]):
            with self.assertRaises(PermissionError):
                j.pending()
        self.f.rows[0]["members"][0]["binding"]["revision"]=2
        self.f.save()
        self.assertTrue(all("outcome" not in row for row in self.f.board()["items"]))

    def test_window(self):
        j=self.j
        j.goal("one",BUS)
        j.run("one","示例",lambda:RESULT)
        j.observe("one",dict(ref="wrong",count=4,after=12,windowHours=48,at=datetime.now(timezone.utc).isoformat()))
        self.assertEqual(self.view()["outcome"]["state"],"conflict")

    def test_race(self):
        def freeze(n):
            try:
                self.j.goal("one",dict(PLAN,target=n))
                return True
            except ValueError:
                return False
        with ThreadPoolExecutor(2) as pool:
            self.assertEqual(sum(pool.map(freeze,[0,1])),1)

    def test_capture_no_unit(self):
        self.j.goal("one",PLAN)
        self.j.run_goal("one","示例",lambda:{k:v for k,v in RESULT.items() if k!="unit"})
        self.assert_state(self.j,"conflict")

    def assert_state(self,j,state):
        self.assertEqual(j.pending()[0]["state"],state)
        self.assertEqual(self.view()["outcome"]["state"],state)

    def test_native(self):
        self.native(unit="项")

    def test_native_without_override(self):
        self.native()

    def test_native_wrong_unit(self):
        self.native(unit="秒",state="conflict")

    def test_native_wrong_unit_removed(self):
        self.native(unit="秒",state="conflict",remove=True)

    def test_native_late(self):
        self.native(late=True)

    def test_native_wrong_metric(self):
        self.native(plan=dict(PLAN,metric="次数"),state="conflict")

    def native(self,unit=None,state="met",late=False,plan=PLAN,remove=False):
        org=orgs.Organizations()
        self.addCleanup(org.doCleanups)
        org.setUp()
        org.install("alpha")
        f=self.f
        f.config.update(org=str(org.orgs["alpha"]))
        if unit is not None:
            f.config["overrides"]={"same":{"unit":unit}}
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
        j=f.session("trial")
        if not late:
            j.goal("same",plan)
            self.assert_state(j,"pending")
        with self.assertRaises(ValueError):
            j.run("same","示例",self.fail)
        org.call("alpha","manager","measure",expected=2,candidate="after",metric="遗漏",
                 after=1,guard="pass",effects="无",proof="trial/end")
        if late:
            with self.assertRaises(ValueError):
                j.goal("same",plan)
            self.assertNotIn("outcome",self.view())
            self.assertFalse(j.pending())
            return
        self.assert_state(j,state)
        org.call("alpha","liaison","review",expected=3,choice="keep",reason="通过")
        org.call("alpha","manager","decide",expected=4,choice="keep",reason="保留")
        self.assert_state(j,state)
        row=self.view()
        self.assertEqual(len(row["history"]),5)
        self.assertEqual(row["decision"],"keep")
        self.assertEqual(row["unit"],unit if unit is not None else (plan["unit"] if state=="met" else ""))
        self.assertEqual(row["outcome"]["gap"],0 if state=="met" else None)
        if remove:
            del f.config["overrides"]
            f.save()
            self.assert_state(j,"conflict")
        org.call("alpha","ceo","withdraw","wiki",scope="shared",source="fixture")
        self.assertFalse(self.f.board()["items"])
