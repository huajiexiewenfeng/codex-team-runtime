"""Offline origin checks with Capture output and a synthetic meter boundary."""
import json
import unittest
from unittest.mock import patch

import test_rsi_goals as goals
import rsi_board_data as board
import rsi_board_meter as meter


def put(path, data):
    path.write_text(json.dumps(data))
    path.chmod(0o600)


class Origin(unittest.TestCase):
    def setUp(self):
        g=goals.Goals()
        g.setUp()
        self.addCleanup(g.doCleanups)
        self.job=j=g.j
        j.goal("one",goals.PLAN)
        j.run_goal("one","样本",lambda:dict(goals.RESULT,after=4))
        j.follow("one",dict(ref="review",note="复核",action="hold"))
        self.path,=[p for p in j.root.glob("*.json") if not p.name.startswith(".")]
        self.pack=json.loads(self.path.read_bytes())
        self.row,=self.pack["items"]
        self.key=board.key(self.row)
        self.receipt=dict(zip(("team","round","id"),self.key),receiptId="paid",
                          total=8,source="独立")
        self.external=g.f.base/"external.json"
        self.policy=g.f.base/"meter.json"
        put(self.policy,{})
        self.config=dict(g.f.config,pack=str(self.external))
        put(self.external,dict(items=[dict(self.row,after=1)]))

    def view(self,eligible):
        calls=[]
        def collect(policy,path,registry,items,keys,receipts,home,native):
            calls.append(set(keys))
            direct=[dict(self.receipt,receiptId="automatic",input=110,cached=70,
                         output=15,total=125) for k in keys if k==self.key]
            return direct,[],{},set(),dict(state="ready"),set()
        with patch.object(meter,"collect",collect),patch.object(meter,"rounds",return_value=[]):
            result=board.snapshot(self.config,self.policy)
        self.assertEqual(calls,[{self.key} if eligible else set()])
        return result

    def test_rejected_pack(self):
        for change in (dict(receipts=[{}]),dict(items=[self.row,{}]),
                       dict(items=[self.row,self.row]),dict(receipts=[dict(self.receipt,id="other")]),
                       dict(receipts=[dict(self.receipt,team="Demo-1")]),
                       dict(receipts=[dict(self.receipt,round="other")]),
                       dict(receipts=[dict(self.receipt,receiptId="")]),
                       dict(receipts=[dict(self.receipt,receiptId="invalid/id")]),
                       dict(receipts=[self.receipt,dict(self.receipt,receiptId=None)])):
            with self.subTest(fields=list(change)):
                put(self.path,dict(self.pack,**change))
                result=self.view(False)
                self.assertGreater(result["teams"][0]["issues"],0)
                row,=result["items"]
                self.assertNotIn("outcome",row)
                self.assertEqual(row["after"],1)
                self.assertIsNone(row["tokens"]["total"])

    def test_conflict_and_replay(self):
        self.assertEqual(self.view(False)["items"],[])
        put(self.external,self.pack)
        row,=self.view(True)["items"]
        self.assertEqual(row["outcome"]["state"],"miss")
        self.assertEqual(len(row["outcome"]["followups"]),1)
        self.assertEqual((row["tokens"]["total"],row["tokens"]["cached"]),(125,70))
        self.path.unlink()
        row,=self.view(False)["items"]
        self.assertNotIn("outcome",row)
        self.assertIsNone(row["tokens"]["total"])

    def test_order_and_independent_receipt(self):
        for name in ("!first.json","zz-last.json"):
            with self.subTest(name=name):
                copy=self.path.with_name(name)
                put(copy,dict(items=[dict(self.row,after=1)]))
                put(self.path,dict(self.pack,items=[self.row,dict(self.row,at="bad")]))
                put(self.external,dict(items=[dict(self.row,id="other")],receipts=[self.receipt]))
                result=self.view(False)
                rows={r["id"]:r for r in result["items"]}
                self.assertEqual(set(rows),{"one","other"})
                self.assertNotIn("outcome",rows["one"])
                self.assertEqual(rows["one"]["tokens"]["total"],8)
                self.assertIsNone(rows["other"]["tokens"]["total"])
                put(self.path,self.pack)
                self.assertEqual([r["id"] for r in self.view(False)["items"]],["other"])
                copy.unlink()

    def test_usage_semantics_stay_separate(self):
        put(self.external,dict(items=[]))
        put(self.path,dict(self.pack,receipts=[dict(self.receipt,input=True)]))
        row,=self.view(True)["items"]
        self.assertEqual(row["tokens"]["coverage"],"conflict")
        self.assertEqual(row["outcome"]["state"],"miss")

    def test_canonical_only(self):
        put(self.external,self.pack)
        duplicate=self.path.with_name("copy.json")
        self.path.rename(duplicate)
        row,=self.view(False)["items"]
        self.assertNotIn("outcome",row)
        duplicate.rename(self.path)
        put(self.path,dict(self.pack,receipts=[dict(self.receipt,receiptId="a"*64)]))
        row,=self.view(True)["items"]
        self.assertEqual(row["tokens"]["total"],133)

    def test_full_meter(self):
        import hashlib
        import sqlite3
        from datetime import datetime,timezone
        from pathlib import Path
        import test_rsi_board_meter as logs

        base=self.external.parent
        state=base/"state.json"
        registry=base/"registry.json"
        migration=dict(migrationId="move",sourceSha256="0"*64,sourceVersion=2)
        team,rnd,name=logs.K
        live=dict(id="lead",role="Manager",lifecycle="active",
                  binding=dict(hostId="local",status="bound",threadId=logs.MID))
        put(registry,dict(registryId="test",teams=[dict(id=team,name=team,revision=3,
            leaderMemberId="lead",members=[dict(live,onboarding=dict(confirmedReceipt=True))],
            runtime=dict(**migration,statePath=str(state)))]))
        put(state,dict(registry=dict(registryPath=str(registry),registryId="test",teamId=team,
            phase="active",teamRevision=3,readyMemberIds=["lead"],**migration),
            team=dict(id=team),members=[live],rounds=[],events=[],tasks=[]))
        put(self.policy,dict(schema=1,since=meter.START,registry=str(registry),registryId="test",
                             proofRoot=str(base),tasks=[],claims=[],origins=[]))
        home=base/".codex"
        home.mkdir(mode=0o700)
        log=home/"sessions"/("log-"+logs.MID+".jsonl")
        log.parent.mkdir(mode=0o700)
        log.write_bytes(logs.fixture())
        db=sqlite3.connect(home/"state_5.sqlite")
        try:
            db.execute("create table threads(id text,rollout_path text)")
            db.execute("insert into threads values(?,?)",(logs.MID,str(log)))
            db.commit()
        finally:
            db.close()
        key=dict(team=team,round=rnd,id=name)
        folder=base/"capture"
        folder.mkdir(mode=0o700)
        local=folder/(hashlib.sha256(json.dumps(key).encode()).hexdigest()+".json")
        at=datetime.fromtimestamp((logs.POINT+210)/1000,timezone.utc).isoformat()
        row=dict(self.row,**key,at=at,history=[dict(r,at=at) for r in self.row["history"]])
        config=dict(runtimeTeam=team,registry=str(registry),roots={team:str(folder)},pack=str(self.external))
        put(self.external,dict(items=[row]))
        with patch.object(Path,"home",return_value=base):
            for broken in (False,True,True,False):
                put(local,dict(items=[row],receipts=[key] if broken else []))
                view=board.snapshot(config,self.policy)
                self.assertEqual(view["meter"]["state"],"ready")
                item,=view["items"]
                tokens=item["tokens"]
                self.assertEqual((tokens["total"],tokens["cached"]),
                                 (None,None) if broken else (125,70))

    def test_import_filenames(self):
        put(self.external,dict(items=[]))
        import hashlib
        history=dict(self.row,id="history",scope="历史")
        receipt=dict(self.receipt,input=5,cached=3,output=2,total=7)
        cases=[(dict(receipts=[receipt]),7),(dict(items=[history]),None),
               (dict(items=[history],receipts=[dict(receipt,input=7,total=9)]),9)]
        for data,total in cases:
            digest=hashlib.sha256(json.dumps(data).encode()).hexdigest()
            for name in ("plain",digest):
                with self.subTest(name=name,total=total):
                    path=self.path.with_name(name+".json")
                    self.assertNotEqual(path,self.path)
                    put(path,data)
                    try:
                        view=board.snapshot(self.config)
                        rows={r["id"]:r for r in view["items"]}
                        self.assertEqual(view["teams"][0]["issues"],0)
                        self.assertEqual(rows["one"]["outcome"]["state"],"miss")
                        self.assertEqual(rows["one"]["tokens"]["total"],total)
                        self.assertEqual("history" in rows,"items" in data)
                        self.assertNotIn("outcome",rows.get("history",{}))
                    finally:
                        path.unlink()

    def test_capture_match_any_position(self):
        other=dict(self.row,id="history")
        for rows in ([other,self.row],[self.row,other]):
            put(self.path,dict(items=rows,receipts=[self.receipt]))
            result=self.view(False)
            self.assertEqual(result["teams"][0]["issues"],1)
            row,=result["items"]
            self.assertEqual(row["after"],1)
            self.assertIsNone(row["tokens"]["total"])
        self.path.rename(self.path.with_name("e"*64+".json"))
        put(self.external,dict(items=[]))
        result=self.view(False)
        self.assertEqual(result["teams"][0]["issues"],0)
        self.assertEqual(len(result["items"]),2)
        for row in result["items"]:
            self.assertNotIn("outcome",row)

    def test_manager_and_board_reject_together(self):
        from copy import deepcopy
        for fault in ("stage", "truncated", "first", "note", "metric", "change", "metrics", "unit"):
            with self.subTest(fault=fault):
                data=deepcopy(self.pack)
                row=data["items"][0]
                if fault=="stage":
                    row["stage"]="plan"
                elif fault=="truncated":
                    row["history"].pop()
                elif fault=="first":
                    row["history"][0]["op"]="review"
                elif fault=="note":
                    row["history"][0]["note"]="甲"*121
                elif fault=="metric":
                    row["metrics"]=[dict(name=None)]
                else:
                    del row[fault]
                put(self.path,data)
                with self.assertRaises(ValueError):
                    self.job.pending()
                with self.assertRaises(ValueError):
                    self.job.follow("one",dict(ref="new",note="再核",action="hold"))
                put(self.external,dict(items=[]))
                self.assertEqual(self.view(False)["items"],[])
                put(self.external,dict(items=[dict(self.row,after=1)]))
                view=self.view(False)
                self.assertEqual(view["teams"][0]["issues"],1)
                external,=view["items"]
                self.assertNotIn("outcome",external)
                self.assertIsNone(external["tokens"]["total"])

    def test_no_goal_and_shared_load(self):
        self.job.run("two","未设目标",lambda:goals.RESULT)
        put(self.external,dict(items=[]))
        seen=[]
        original=board.read
        def count(path,*args,**kwargs):
            if path.suffix==".py":
                seen.append(path.name)
            return original(path,*args,**kwargs)
        with patch.object(board,"read",count):
            result=board.snapshot(self.config)
        rows={r["id"]:r for r in result["items"]}
        self.assertNotIn("outcome",rows["two"])
        self.assertEqual(rows["one"]["outcome"]["state"],"miss")
        self.assertEqual(sorted(seen),["rsi_capture.py","rsi_goals.py"])

    def test_missing_or_damaged_component(self):
        original=board.read
        for target in ("rsi_capture.py","rsi_goals.py"):
            for missing in (False,True):
                def broken(path,*args,**kwargs):
                    if path.name==target:
                        if missing:
                            raise FileNotFoundError()
                        return b"invalid syntax here"
                    return original(path,*args,**kwargs)
                with self.subTest(target=target,missing=missing),patch.object(board,"read",broken):
                    result=self.view(False)
                    row,=result["items"]
                    self.assertEqual(row["after"],1)
                    self.assertNotIn("outcome",row)
                    self.assertGreater(result["teams"][0]["issues"],0)


class Reserved(unittest.TestCase):
    def test_receipts_follow_pack_and_full_key(self):
        from rsi_capture import Capture
        org=goals.orgs.Organizations()
        org.setUp()
        self.addCleanup(org.doCleanups)
        root=org.root/"capture"
        root.mkdir(mode=0o700)
        job=Capture(root,"alpha","trial")
        job.run("same","独立记录",lambda:dict(goals.RESULT,after=4))
        job.usage("same","old","原记录",dict(input_tokens=100,cached_tokens=70,output_tokens=25),
                  complete=True)
        path,=root.glob("*.json")
        pack=json.loads(path.read_bytes())
        item,=pack["items"]
        old,=pack["receipts"]
        independent=dict(old,receiptId="new",source="独立",input=5,cached=3,output=2,total=7,
                         coverage="partial")
        neighbor=dict(independent,id="other",receiptId="next",input=9,total=11)
        org.install("alpha")
        org.start("alpha")
        org.call("alpha","manager","decide",expected=4,choice="keep",reason="核实")
        cfg=dict(runtimeTeam="alpha",registry=org.config["registry"],org=str(org.orgs["alpha"]),
                 roots={"alpha":str(root)})
        external=org.root/"extra.json"
        native,=board.snapshot(dict(cfg,roots={}))["items"]
        self.assertEqual((native["decision"],native["after"]),("keep",1))

        def check(data,total,issues=1,other=False):
            put(external,data)
            result=board.snapshot(dict(cfg,pack=str(external)))
            rows={r["id"]:r for r in result["items"]}
            winner=rows["same"]
            self.assertEqual(result["teams"][0]["issues"],issues)
            self.assertEqual(dict(winner,tokens=native["tokens"]),native)
            self.assertEqual((winner["tokens"]["total"],winner["tokens"]["coverage"]),
                             (total,"missing" if total is None else "partial"))
            if other:
                self.assertEqual(rows["other"]["tokens"]["total"],11)

        with self.subTest(case="canonical"):
            check(dict(items=[]),None)
        for rid in ("new","old"):
            with self.subTest(independent=rid):
                check(dict(receipts=[dict(independent,receiptId=rid)]),7)
        path.unlink()
        check(dict(receipts=[independent]),7,issues=0)
        check(dict(items=[dict(item,round="different")],receipts=[independent]),7)
        for reverse in (False,True):
            with self.subTest(reverse=reverse):
                items=[item,dict(item,id="other")]
                receipts=[old,neighbor]
                if reverse:
                    items.reverse()
                    receipts.reverse()
                check(dict(items=items,receipts=receipts),None,other=True)
