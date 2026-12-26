"""Private temporary installation and fake local models only."""
import json
import os
import runpy
from pathlib import Path
import plistlib
import shutil
import subprocess
import tempfile
import time
import unittest
from uuid import uuid4

SRC = Path(__file__).resolve().parents[2]


class Cycle(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name).resolve()
        self.home = self.tmp/"hub"
        self.models = self.tmp/"models"
        self.models.mkdir(mode=0o700)
        self.cfg = self.models/"models.json"
        self.cfg.write_text("{}")
        self.cfg.chmod(0o600)
        self.env = dict(CODEX_THREAD_ID=str(uuid4()),HOME=str(self.tmp),TMPDIR=str(self.tmp))
        for path in ("scripts/install_cycle.py","python/src/codex_team_context/personal_cycle.py",
                     "python/src/codex_team_context/personal_learning.py"):
            dest = self.tmp/path
            dest.parent.mkdir(parents=True,exist_ok=True)
            shutil.copyfile(SRC/path,dest)
        dest.with_name("local_models.py").write_text("""
import json,os
def health(root):
    busy=json.loads((root/'models.json').read_text())
    return {r:dict(busy=r in busy) for r in ('ceo','liaison')}
def chat(root,role,system,prompt,max_tokens):
    assert not health(root)[role]['busy']
    if (root/'reply').exists():
        with (root/'count').open('a') as f:
            print(role,file=f)
        return (root/'reply').read_text()
    if 'crash' in prompt: os._exit(42)
    if 'late-result' in prompt:
        import subprocess
        subprocess.run([root.parent/'hub/cycle','withdraw'],input=(root/'request').read_bytes(),
                       capture_output=True,check=True)
    if 'quiet' in prompt: return '安静'
    return role+'待核'+str(len(prompt))
""")
        self.install = ["/usr/bin/python3","-IBS",self.tmp/"scripts/install_cycle.py",
                        "--root",self.home,"--models",self.models]
        subprocess.run(self.install,env=self.env,cwd="/",capture_output=True,check=True)
        self.offer = dict(id="demo",shared=True,role="ceo",text="匿名目标",difficulty="complex",conflict=False)

    def cli(self,op,req=None,ok=True,owner=True):
        p = subprocess.run([self.home/"cycle",*op.split()],input=json.dumps(req).encode(),
                           env=self.env if owner else {},cwd="/",capture_output=True,timeout=5)
        self.assertFalse(p.stderr)
        self.assertEqual(p.returncode,0 if ok else 1,p.stdout)
        value=json.loads(p.stdout)
        self.assertIs(value["ok"],ok)
        return value

    def step(self):
        return self.cli("once --foreground",owner=False)["status"]

    def test_handoff(self):
        h=self.cli("offer",self.offer)["sha256"]
        route=dict(id="demo",sha256=h,remaining=2,reserve=1)
        self.assertEqual(self.cli("route",route)["decision"],"local")
        self.assertEqual(self.step(),"saved")
        self.assertEqual(self.step(),"saved")
        self.assertEqual(self.step(),"idle")
        q=dict(id="demo")
        self.assertEqual([r["role"] for r in self.cli("read",q)["results"]],["ceo","liaison"])
        claim=dict(route,authorized=True,role="liaison",thread=str(uuid4()))
        for n in (None,1,True,-1):
            self.assertFalse(self.cli("claim",dict(claim,remaining=n))["send"])
        self.cli("claim",claim,False,False)
        self.cli("claim",dict(claim,authorized=False),False)
        out=self.cli("claim",claim)
        self.assertTrue(out["send"])
        replay=self.cli("claim",claim)
        self.cli("claim",dict(claim,role="ceo"),False)
        self.assertFalse(replay["send"])
        self.assertNotIn("prompt",replay)
        self.assertEqual(self.cli("status")["held"],1)
        link=dict(ticket=out["ticket"],thread=claim["thread"],turn="original")
        self.cli("bind",dict(link,thread=str(uuid4())),False)
        self.cli("bind",link)
        self.cli("bind",dict(link,turn="late"),False)
        receipt=dict(link,verified=True,answer_sha256="a"*64,feedback="不同意见")
        self.cli("settle",dict(receipt,verified=False),False)
        self.assertFalse(self.cli("settle",receipt)["replay"])
        self.assertTrue(self.cli("settle",receipt)["replay"])
        self.cli("settle",dict(receipt,feedback="覆盖"),False)
        self.assertEqual(self.cli("status")["settled"],1)
        self.assertTrue(self.cli("inspect",dict(ticket=out["ticket"]))["settled"])
        self.assertEqual(self.step(),"saved")
        self.assertEqual(self.cli("read",q)["feedback"],"不同意见")
        self.assertFalse(self.cli("claim",claim)["send"])

    def test_limits(self):
        self.cfg.write_text('["ceo","liaison"]')
        for i in ("normal","a","b"):
            h=self.cli("offer",dict(self.offer,id=i,difficulty="normal",conflict=i!="normal"))["sha256"]
            claim=dict(id=i,sha256=h,authorized=True,thread=str(uuid4()),role="ceo",remaining=2,reserve=1)
            self.assertEqual(self.cli("claim",claim)["send"],i=="a")
        self.assertEqual(self.step(),"busy")
        self.cli("offer",dict(self.offer,shared=False),False)
        self.cli("offer",dict(self.offer,deadline=1),False)

    def test_quiet_withdraw(self):
        req=dict(self.offer,text="quiet")
        h=self.cli("offer",req)["sha256"]
        self.assertEqual(self.step(),"quiet")
        self.cli("offer",req)
        self.assertEqual(self.step(),"idle")
        self.cli("offer",self.offer,False)
        for _ in range(2):
            self.cli("withdraw",dict(id="demo",sha256=h))
        self.cli("read",dict(id="demo"),False)
        self.cli("offer",req,False)
        self.assertNotIn("quiet",(self.home/"state.json").read_text())

    def test_quiet_after_first_result(self):
        self.cli("offer",self.offer)
        self.assertEqual(self.step(),"saved")
        before=self.cli("read",dict(id="demo"))["results"]
        (self.models/"reply").write_text("安静。前次已列出对照条件和复验方式，没有新证据。")
        self.assertEqual(self.step(),"quiet")
        item=self.cli("read",dict(id="demo"))
        self.assertTrue(item["quiet"])
        self.assertEqual(item["results"],before)
        self.assertEqual(self.step(),"idle")
        self.assertEqual((self.models/"count").read_text().splitlines(),["liaison"])

    def test_quiet_line(self):
        self.cli("offer",self.offer)
        (self.models/"reply").write_text(" 安静\n暂无补充。 ")
        self.assertEqual(self.step(),"quiet")
        self.assertEqual(self.step(),"idle")
        self.assertEqual(self.cli("read",dict(id="demo"))["results"],[])
        self.assertEqual((self.models/"count").read_text().splitlines(),["ceo"])

    def test_quiet_boundary(self):
        quiet=runpy.run_path(str(self.home/"cycle"))["declares_quiet"]
        for reply in ("安静", "安静。", "安静！", "安静. 暂无补充", "安静。\n没有新证据。",
                      "安静\r\n原对照仍然有效。", "安静。"+"字"*96):
            self.assertTrue(quiet(reply),reply)
        for reply in ("安静模式应当调整。","建议保持安静。","“安静”只是一个标记。",
                      "安静？请先补对照。","安静，但需要纠正。","安静。第一点。第二点。",
                      "安静\n第一条\n第二条","安静。"+"字"*97):
            self.assertFalse(quiet(reply),reply)
        self.cli("offer",self.offer)
        text="安静时也可能遗漏异常，应比较两组结果。"
        (self.models/"reply").write_text(text)
        self.assertEqual(self.step(),"saved")
        self.assertEqual(self.cli("read",dict(id="demo"))["results"][0]["text"],text)

    def test_interrupt(self):
        self.cli("offer",dict(self.offer,text="crash"))
        p=subprocess.run([self.home/"cycle","once","--foreground"],env=self.env,cwd="/")
        self.assertEqual(p.returncode,42)
        self.assertEqual(self.step(),"idle")
        self.assertEqual(self.cli("status")["pending"],1)
        self.cli("offer",dict(self.offer,id="next"))
        self.assertEqual(self.step(),"saved")

    def test_withdraw_inflight(self):
        h=self.cli("offer",dict(self.offer,text="late-result"))["sha256"]
        (self.models/"request").write_text(json.dumps(dict(id="demo",sha256=h)))
        result=self.cli("once --foreground")
        self.assertEqual(result["status"],"discarded")
        self.cli("read",dict(id="demo"),False)
        self.assertNotIn("待核",(self.home/"state.json").read_text())

    def test_deadline_and_availability(self):
        h=self.cli("offer",dict(self.offer,deadline=int(time.time())+600))["sha256"]
        route=dict(id="demo",sha256=h,remaining=3,reserve=2)
        self.assertEqual(self.cli("route",route)["decision"],"foreground")
        self.cfg.write_text('["ceo"]')
        self.assertEqual(self.cli("once --foreground")["role"],"liaison")
        self.assertEqual(self.step(),"busy")
        self.cfg.write_text("{}")
        self.assertEqual(self.cli("once --foreground")["role"],"ceo")

    def test_install(self):
        plist,=self.home.glob("*.plist")
        job=plistlib.loads(plist.read_bytes())
        self.assertEqual(job["ProgramArguments"],[str(self.home/"cycle"),"once"])
        self.assertNotEqual(subprocess.run(self.install,cwd="/",env=self.env,capture_output=True).returncode,0)
        state=self.home/"state.json"
        state.unlink()
        state.symlink_to(self.cfg)
        self.cli("status",ok=False)

    def test_review_traces(self):
        from types import SimpleNamespace
        from itertools import product
        api = runpy.run_path(str(self.home/"cycle"))
        once, dispatch = api["once"], api["dispatch"]
        calls = []
        def chat(root, role, *args, **kwargs):
            calls.append((now,role))
            return str(now)
        def health(root):
            return {r:dict(busy=mode=="fallback" and now==0 and r==first)
                    for r in api["ROLES"]}
        store = SimpleNamespace(read=lambda path,size:path.read_text(),
                                save=lambda path,obj:path.write_text(json.dumps(obj)))
        once.__globals__.update(storage=store, time=SimpleNamespace(time=lambda:now),
                                local=SimpleNamespace(chat=chat,health=health))
        for first,complexity,mode in product(api["ROLES"], ("complex","normal"),
                                             ("early","hour","late","no","fallback")):
            other = next(r for r in api["ROLES"] if r!=first)
            calls.clear()
            now = 0
            state = dict(items={},tickets={})
            req = dict(self.offer,role=first,difficulty=complexity,conflict=complexity=="normal")
            if mode=="hour":
                req["deadline"]=3600
            offer = dispatch(state,"offer",req,None)
            path = self.home/"state.json"
            path.write_text(json.dumps(state))
            once(self.home,None,True)
            if mode!="no":
                now=30
                with api["ledger"](self.home) as state:
                    claim=dict(offer,remaining=2,reserve=1,role=first,authorized=True,thread=str(uuid4()))
                    ticket=dispatch(state,"claim",claim,None)
                    link=dict(ticket=ticket["ticket"],thread=claim["thread"],turn="demo")
                    dispatch(state,"bind",link,None)
                    self.assertFalse(dispatch(state,"claim",claim,None)["send"])
            for now in (60,300,360,600,21900,64800):
                if mode!="no" and now==(360 if mode=="late" else 60):
                    with api["ledger"](self.home) as state:
                        receipt=dict(link,verified=True,answer_sha256="a"*64,feedback="复看")
                        for replay in (False,True):
                            self.assertIs(dispatch(state,"settle",receipt,None)["replay"],replay)
                if now in (300,600,21900,64800):
                    once(self.home,None,True)
            expected = {"fallback":[(0,other),(300,first),(21900,first)],
                        "late":[(0,first),(300,other),(600,first)],
                        "no":[(0,first),(300,other),(21900,first)]}
            self.assertEqual(calls,expected.get(mode,[(0,first),(300,first),(600,other)]),mode)
            self.assertEqual(len(json.loads(path.read_text())["tickets"]),int(mode!="no"))

    def test_review_guards(self):
        plan=runpy.run_path(str(self.home/"cycle"))["local_plan"]
        item=dict(self.offer,feedback="意见",reviewed=True,results=[dict(role="ceo",at=1)]*2)
        self.assertEqual(plan(item,600),(2,"liaison"))
        for guard in (dict(quiet=True),dict(retry=601),dict(pending="x"),
                      dict(withdrawn=True),dict(deadline=600),dict(results=item["results"]*2)):
            self.assertIsNone(plan(dict(item,**guard),600))
        self.assertEqual(plan(dict(item,reviewed=False),600),(1,"ceo"))

    def test_probe_changes_at_claim(self):
        h=self.cli("offer",self.offer)["sha256"]
        route=dict(id="demo",sha256=h,remaining=2,reserve=1)
        claim=dict(route,authorized=True,role="ceo",thread=str(uuid4()))
        self.cfg.write_text('["ceo","liaison"]')
        self.assertEqual(self.cli("route",route)["decision"],"foreground")
        self.cfg.write_text("invalid")
        self.assertEqual(self.step(),"unavailable")
        for op,req in (("route",route),("claim",claim)):
            out=self.cli(op,req)
            self.assertEqual(out["decision"],"defer")
            self.assertIsNone(out["available"])
            self.assertFalse(out["send"])
            self.assertNotIn("ticket",out)
        self.assertEqual(self.cli("status")["held"],0)
        self.cfg.write_text("{}")
        self.assertEqual(self.step(),"saved")
        self.cfg.write_text("invalid")
        self.assertTrue(self.cli("claim",claim)["send"])
        self.assertFalse(self.cli("claim",claim)["send"])
        self.assertEqual(self.cli("status")["held"],1)

    def test_route_matrix(self):
        from itertools import product
        from types import SimpleNamespace
        dispatch=runpy.run_path(str(self.home/"cycle"))["dispatch"]
        def health(root):
            return {r:dict(busy=v) for r,v in zip(("ceo","liaison"),probe) if v is not None}
        dispatch.__globals__.update(local=SimpleNamespace(health=health),time=SimpleNamespace(time=lambda:0))
        stages = [dict(),dict(deadline=901),dict(deadline=900),dict(results=[{"role":"ceo"}]),
                  dict(quiet=True),dict(pending="x"),dict(deadline=-1)]
        probes = [(a,b) for a in (True,False) for b in (True,False)]
        probes.extend([(None,None),(None,False),(False,None)])
        targets=controls=0
        for kind,stage,probe,budget in product(("normal","conflict","complex"),stages,probes,
                                               (None,0,1,2,3)):
            item=dict(self.offer,difficulty="complex" if kind=="complex" else "normal",
                      conflict=kind=="conflict",sha256="a"*64,results=[])
            item.update(stage)
            state=dict(items=dict(demo=item),tickets={})
            route=dict(id="demo",sha256=item["sha256"],remaining=budget,reserve=1)
            claim=dict(route,role="ceo",authorized=True,thread=str(uuid4()))
            hold="pending" in stage or stage.get("deadline")==-1
            eligible=kind!="normal" and budget in (2,3) and not hold
            reason=bool(item["results"] or item.get("quiet") or stage.get("deadline")==900)
            send=eligible and (reason or probe==(True,True))
            if eligible and not reason and None in probe:
                targets+=1
            else:
                controls+=1
            decision="hold" if hold else "foreground" if send else (
                "local" if None not in probe and False in probe else "defer")
            for op,req in (("route",route),("claim",claim)):
                result=dispatch(state,op,req,None)
                self.assertEqual(result["decision"],decision)
                self.assertIs(result["send"],op=="claim" and send)
            self.assertEqual(len(state["tickets"]),int(send))
        self.assertEqual((targets,controls),(24,711))

    def writeback_case(self, role, outcome, hold, change=None, fault=None):
        import fcntl
        from concurrent.futures import ThreadPoolExecutor
        from types import SimpleNamespace
        from unittest.mock import Mock
        api = runpy.run_path(str(self.home/"cycle"))
        path = self.home/"state.json"
        initial = dict(self.offer, role=role, results=[], at=1)
        if change=="expire":
            initial["deadline"]=200
        path.write_text(json.dumps(dict(items={"demo":initial},tickets={})))
        calls = []
        def read(p,limit):
            if fault=="read" and calls:
                raise BlockingIOError()
            return p.read_text()
        def save(p,state):
            if fault=="save" and calls:
                raise BlockingIOError()
            p.write_text(json.dumps(state))
        storage = SimpleNamespace(read=Mock(side_effect=read),save=Mock(side_effect=save))
        clock = SimpleNamespace(time=lambda:100)
        def release(fd):
            try:
                time.sleep(hold)
                if change:
                    state=json.loads(path.read_text())
                    if change=="withdraw":
                        state["items"]["demo"]={"withdrawn":True}
                    elif change=="expire":
                        clock.time=lambda:200
                    else:
                        state["items"]["demo"]["pending"]="replacement"
                    path.write_text(json.dumps(state))
            finally:
                os.close(fd)
        def chat(_,reader,*args,**kwargs):
            calls.append(reader)
            if hold:
                fd=os.open(self.home,os.O_RDONLY|os.O_DIRECTORY)
                fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
                futures.append(pool.submit(release,fd))
            if outcome=="busy":
                raise ValueError("本地模型忙，本次让路")
            if outcome=="unavailable":
                raise ValueError()
            return "安静" if outcome=="quiet" else "有效答复"
        local=SimpleNamespace(chat=chat,health=lambda _: {r:dict(busy=False) for r in api["ROLES"]})
        api["once"].__globals__.update(local=local,storage=storage,time=clock)
        futures=[]
        with ThreadPoolExecutor(max_workers=1) as pool:
            try:
                status=api["once"](self.home,None,True)["status"]
            except BlockingIOError:
                status="locked"
            for future in futures:
                future.result()
        self.assertEqual(calls,[role])
        self.assertEqual(storage.read.call_count,1 if status=="locked" and not fault else 2)
        self.assertEqual(storage.save.call_count,1 if status in ("discarded","locked") and fault!="save" else 2)
        state=json.loads(path.read_text())
        self.assertEqual(state["tickets"],{})
        return status,state["items"]["demo"]

    def test_writeback_contention(self):
        for role in ("ceo","liaison"):
            for outcome in ("saved","quiet","busy","unavailable"):
                with self.subTest(role=role,outcome=outcome):
                    control=self.writeback_case(role,outcome,0)
                    self.assertEqual(control[0],outcome)
                    self.assertNotIn("pending",control[1])
                    if outcome in ("busy","unavailable"):
                        self.assertEqual(control[1]["retry"],400 if outcome=="busy" else 1900)
                    status,item=self.writeback_case(role,outcome,.095)
                    self.assertEqual(status,control[0])
                    self.assertEqual(item,control[1])

    def test_writeback_limits(self):
        for hold,fault in ((.4,None),(0,"read"),(0,"save")):
            status,item=self.writeback_case("ceo","saved",hold,fault=fault)
            self.assertEqual(status,"locked")
            self.assertTrue(item["pending"])
            self.assertEqual(item["results"],[])
            self.assertEqual(self.step(),"idle")
        for change in ("withdraw","replace","expire"):
            status,item=self.writeback_case("liaison","saved",.08,change)
            self.assertEqual(status,"expired" if change=="expire" else "discarded")
            self.assertFalse(item.get("results"))
            self.assertEqual(item.get("pending"),"replacement" if change=="replace" else None)

    def test_initial_lock_does_not_wait(self):
        import fcntl
        from unittest.mock import patch
        api=runpy.run_path(str(self.home/"cycle"))
        fd=os.open(self.home,os.O_RDONLY|os.O_DIRECTORY)
        try:
            fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
            with patch.object(fcntl,"flock",wraps=fcntl.flock) as lock:
                with self.assertRaises(BlockingIOError):
                    api["once"](self.home,None,True)
                self.assertEqual(lock.call_count,1)
        finally:
            os.close(fd)

    def test_pending_decision(self):
        from unittest.mock import Mock
        from types import SimpleNamespace
        dispatch=runpy.run_path(str(self.home/"cycle"))["dispatch"]
        local=Mock()
        local.health.return_value={r:dict(busy=False) for r in ("ceo","liaison")}
        ticks=Mock(return_value=999)
        dispatch.__globals__.update(local=local,time=SimpleNamespace(time=ticks))
        item=dict(self.offer,sha256="a"*64,pending=uuid4().hex,results=[],deadline=1900)
        state=dict(items={"demo":item},tickets={"old":{"thread":"prior","role":"ceo"},"done":{"receipt":"x"}})
        route=dict(id="demo",sha256=item["sha256"],remaining=4,reserve=1)
        claim=dict(route,role="ceo",authorized=True,thread=str(uuid4()))
        before=json.dumps(state)
        for op,req in (("route",route),("claim",claim)):
            for now in (999,1000,1001):
                ticks.side_effect=[998,now]
                self.assertEqual(dispatch(state,op,req,None),
                                 dict(decision="hold",send=False,available=None,held=1,urgent=now>=1000))
            ticks.side_effect=None
            for bad in (dict(req,sha256="wrong"),dict(req,extra=True)):
                with self.assertRaises(ValueError):
                    dispatch(state,op,bad,None)
        self.assertEqual(json.dumps(state),before)
        item["ticket"]="old"
        self.assertEqual(dispatch(state,"route",route,None),dict(decision="hold",ticket="old",send=False))
        with self.assertRaises(ValueError):
            dispatch(state,"claim",claim,None)
        del item["ticket"]
        item["withdrawn"]=True
        with self.assertRaises(ValueError):
            dispatch(state,"route",route,None)
        local.health.assert_not_called()
        del item["withdrawn"],item["pending"]
        ticks.return_value=999
        self.assertEqual(dispatch(state,"route",route,None)["decision"],"local")
        local.health.assert_called_once()

    def test_pending_overlap(self):
        import sys
        from types import SimpleNamespace
        # The query signals while holding the real ledger lock, or after releasing
        # it if no probe was needed. The writer waits for this exact boundary.
        query = """
import json,runpy,sys,time
from pathlib import Path
from types import SimpleNamespace
root=Path.cwd()
api=runpy.run_path(str(root/'cycle'))
def health(_):
    print('probe',flush=True)
    time.sleep(float(sys.argv[2]))
    return {r:dict(busy=False) for r in api['ROLES']}
api['dispatch'].__globals__.update(local=SimpleNamespace(health=health),
    storage=SimpleNamespace(read=lambda p,n:p.read_text()))
with api['ledger'](root) as state:
    out=api['dispatch'](state,sys.argv[1],json.load(sys.stdin),None)
print(json.dumps(out),flush=True)
"""
        for role in ("ceo","liaison"):
            for mode,op in (("slow","route"),("slow","claim"),("short","route"),
                            ("later","claim"),("read","read"),("other","route")):
                with self.subTest(role=role,mode=mode,op=op):
                    path=self.home/"state.json"
                    path.write_text('{"items":{},"tickets":{}}')
                    refs={k:self.cli("offer",dict(self.offer,id=k,role=role))["sha256"]
                          for k in ("demo","other")}
                    key="other" if mode=="other" else "demo"
                    req=dict(id=key)
                    if op!="read":
                        req.update(sha256=refs[key],remaining=2,reserve=1)
                    if op=="claim":
                        req.update(role=role,authorized=True,thread=str(uuid4()))
                    calls=[]
                    api=runpy.run_path(str(self.home/"cycle"))
                    def chat(_,reader,*args,**kw):
                        calls.append(reader)
                        p=subprocess.Popen([sys.executable,"-IBS","-c",query,op,
                                            ".08" if mode=="short" else ".45"],
                                           cwd=self.home,env=self.env,stdin=subprocess.PIPE,
                                           stdout=subprocess.PIPE,text=True)
                        children.append(p)
                        p.stdin.write(json.dumps(req))
                        p.stdin.close()
                        first=p.stdout.readline().strip()
                        replies.append(first)
                        if first=="probe" and mode=="later":
                            p.wait(timeout=4)
                        return "有效答复"
                    children,replies=[],[]
                    local=SimpleNamespace(chat=chat,health=lambda _: {r:dict(busy=False) for r in api["ROLES"]})
                    storage=SimpleNamespace(read=lambda p,n:p.read_text(),save=lambda p,s:p.write_text(json.dumps(s)))
                    api["once"].__globals__.update(local=local,storage=storage)
                    try:
                        status=api["once"](self.home,None,True)["status"]
                    except BlockingIOError:
                        status="locked"
                    finally:
                        for p in children:
                            with p:
                                replies.extend(p.stdout.read().splitlines())
                            self.assertEqual(p.returncode,0)
                    self.assertEqual(calls,[role])
                    state=json.loads(path.read_text())
                    self.assertFalse(state["tickets"])
                    target=state["items"]["demo"]
                    self.assertEqual(status,"locked" if mode=="other" else "saved")
                    self.assertEqual(len(target["results"]),int(mode!="other"))
                    self.assertEqual("pending" in target,mode=="other")
                    self.assertEqual(replies.count("probe"),int(mode=="other"))
                    out=json.loads(replies[-1])
                    if op!="read":
                        self.assertEqual(out["decision"],"local" if mode=="other" else "hold")
                        self.assertFalse(out["send"])

    def test_review_evidence(self):
        from types import SimpleNamespace
        api=runpy.run_path(str(self.home/"cycle"))
        once, dispatch=api["once"],api["dispatch"]
        path=self.home/"state.json"
        store=SimpleNamespace(read=lambda p,size:p.read_text(),
                              save=lambda p,obj:p.write_text(json.dumps(obj)))
        def chat(*args,**kwargs):
            if mode=="failed":
                raise RuntimeError()
            if mode=="busy":
                raise RuntimeError("本地模型忙，本次让路")
            return mode
        local=SimpleNamespace(chat=chat,health=lambda *_:{r:dict(busy=False) for r in api["ROLES"]})
        once.__globals__.update(storage=store,local=local)
        def view():
            before=path.read_bytes()
            state=json.loads(before)
            result=dispatch(state,"read",dict(id="demo"),None)
            self.assertEqual(state,json.loads(before))
            return result
        for mode,want in (("安静",True),("重复",True),("新意见",True),("busy",False),("failed",False)):
            with self.subTest(mode=mode):
                item=dict(self.offer,sha256="f"*64,at=1,feedback="反例",
                          results=[dict(text="重复",role="ceo",at=1)])
                path.write_text(json.dumps(dict(items=dict(demo=item),tickets={})))
                once(self.home,None,True)
                self.assertIs(view()["reviewed"],want)
                self.assertIs(view()["quiet"],mode in ("安静","重复"))
        item.update(pending="inflight")
        path.write_text(json.dumps(dict(items=dict(demo=item),tickets={})))
        self.assertIs(view()["reviewed"],False)
        for value in (0,1,"true",None):
            item.update(reviewed=value)
            path.write_text(json.dumps(dict(items=dict(demo=item),tickets={})))
            self.assertRaises(ValueError,view)
