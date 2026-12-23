"""Local pipes and disposable sealed teams only. No official client invocation."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
import json
import os
from pathlib import Path
import signal
import stat
import subprocess
import sys
import time
import unittest
from unittest.mock import patch

import test_research_native as base
from codex_team_context import discovery as ds, research_native as native, research_native_wire as wire


def account_failure(fake, status="failed"):
    prepare_failure(fake,status)
    send=fake.send
    def at_launch(msg):
        if msg["method"]=="turn/start":
            now=int(time.time())
            fake.events[-1]["params"]["turn"].update(startedAt=now,completedAt=now)
        send(msg)
    fake.send=at_launch
    return fake


def prepare_failure(fake, status="failed"):
    now = int(time.time())
    fake.events[5] = fake.event("item/completed", item=dict(type="userMessage", id="echo"))
    fake.events[-1]["params"]["turn"].update(status=status, startedAt=now, completedAt=now,
        error=dict(message="private-diagnostic") if status == "failed" else None)
    return fake


@contextmanager
def pipe(fake, tail="", code=0):
    child = """
import json,sys
events=json.loads(sys.argv[1])
for n in (1,1,2,1):
    req=json.loads(sys.stdin.readline())
    for _ in range(n):
        print(json.dumps(events.pop(0)),flush=True)
events[0]['params']['item']['content']=req['params']['input']
for e in events:
    print(json.dumps(e),flush=True)
sys.stdin.read()
sys.stdout.write(sys.argv[2])
sys.exit(int(sys.argv[3]))
"""
    with subprocess.Popen([sys.executable, "-IBS", "-c", child, json.dumps(fake.events), tail, str(code)],
                          stdin=subprocess.PIPE, stdout=subprocess.PIPE, bufsize=0, env={}) as p:
        yield wire.Wire(p, time.monotonic()+8), "/sample"


class AbnormalWire(unittest.TestCase):
    def test_pipe(self):
        for status in ("failed", "interrupted"):
            f = prepare_failure(base.Fake(), status)
            for tail, code in [("", 0), ("truncated", 0), ("null\n", 0), ("", 7)]:
                with self.subTest(status=status, tail=tail, code=code), pipe(f,tail,code) as (io,cwd):
                    args = io,cwd,"sensitive-input",lambda _:None,lambda _:None
                    if code or tail:
                        self.assertRaises(ds.Denied,wire.exchange,*args)
                    else:
                        r = wire.exchange(*args)
                        self.assertEqual(r["status"],status)
                        self.assertTrue(r["eof"])
                        for forbidden in ("answer","private-diagnostic","sensitive-input"):
                            self.assertNotIn(forbidden,json.dumps(r))

    def test_start_and_terminal_consistency(self):
        for status in ("failed", "interrupted"):
            for change in ({}, {"durationMs": 1000}, {"output": "answer"},
                           {"tokenUsage": {"totalTokens": 150}}, {"usage": 150},
                           {"modelProvider": "other"}, {"totalTokens": 54}):
                f = prepare_failure(base.Fake(), status)
                t = f.events[-1]["params"]["turn"]
                f.events[4]["result"]["turn"]["startedAt"] = t["startedAt"]
                t.update(change)
                with self.subTest(status=status, fields=list(change)):
                    if change:
                        self.assertRaises(ds.Denied, f.exchange)
                    else:
                        self.assertEqual(f.exchange()["status"], status)
        for value in (None, True, 0, 1.0):
            f = prepare_failure(base.Fake())
            f.events[4]["result"]["turn"]["startedAt"] = value
            self.assertRaises(ds.Denied, f.exchange)

    def test_disputed(self):
        for mutation in (
                lambda e:e.pop(5), lambda e:e.pop(6),
                lambda e:e[5]["params"]["item"].update(content=[]),
                lambda e:e[5]["params"].update(turnId=base.TID),
                lambda e:e[6]["params"].update(threadId=base.TURN),
                lambda e:e[6]["params"]["tokenUsage"].update(last=dict(base.Fake().u, totalTokens=149,inputTokens=99)),
                lambda e:e[6]["params"]["tokenUsage"]["total"].update(outputTokens=0,totalTokens=100,reasoningOutputTokens=0),
                lambda e:e[6]["params"]["tokenUsage"]["total"].update(inputTokens=20000,totalTokens=20050),
                lambda e:e.append(e.pop(6)), lambda e:e.append(e[-1]), lambda e:e.insert(6,e[6]),
                lambda e:e.insert(6,base.Fake.event("item/agentMessage/delta",delta="conflict")),
                lambda e:e.insert(6,base.Fake.event("item/completed",item=base.Fake().agent)),
                lambda e:e.insert(6,base.Fake.event("item/started",item=dict(type="commandExecution"))),
                lambda e:e[-1]["params"]["turn"].update(model="other"),
                lambda e:e[-1]["params"]["turn"].update(id=base.TID),
                lambda e:e[-1]["params"]["turn"].update(completedAt=None),
                lambda e:e[-1]["params"]["turn"].update(startedAt=int(time.time())+50),
                lambda e:e[-1]["params"]["turn"].update(error=None)):
            with self.subTest(line=mutation.__code__.co_firstlineno):
                f = prepare_failure(base.Fake())
                mutation(f.events)
                with self.assertRaises((ds.Denied,TimeoutError)):
                    f.exchange()


@unittest.skipUnless(base.MAC, "macOS isolated team")
class AbnormalAccount(unittest.TestCase):
    setUp = base.NativeCases.setUp
    unseal = base.NativeCases.unseal
    do = base.NativeCases.do

    def test_concurrent_after_revoke(self):
        def server(*_):
            return pipe(prepare_failure(self.fake))
        with patch.object(wire,"official",server):
            self.assertEqual(self.do("send-once",self.confirm)["consumed"],"failed")
        self.assertRaises(ds.Denied,self.do,"output")
        base.revoke(self.root)
        def collect(_):
            return json.loads(subprocess.check_output([sys.executable,"-BS","-m",
                "codex_team_context.research_native",str(self.root),"collect",self.a],
                cwd=base.ROOT,env=dict(os.environ,PYTHONPATH="python/src"),timeout=30))
        with ThreadPoolExecutor(4) as pool:
            results=list(pool.map(collect,range(4)))
        self.assertTrue(all(j==results[0] for j in results))
        j=results[0]
        self.assertEqual((j["result"],j["fee"],j["released"]),("failed","unknown",True))
        c=native.Native(self.root)
        s=c.account()
        self.assertEqual((s["used"],s["nativeTokens"],len(s["native"])),(3,150,1))
        self.assertNotIn(b"private-diagnostic",c.db.read_bytes())
        self.assertRaises(ds.Denied,self.do,"output")
        self.do("draining")
        self.assertEqual(self.do("retired")["available"],2)

    def test_old_v4_success_only(self):
        # Build a fresh synthetic v4-shaped job by omitting only the new binding suffix.
        def v4(value):
            if type(value) is list and len(value)==2 and value[1]==wire.EXCEPTION_POLICY:
                return value[0]
            return ds.digest(value)
        root=self.root.parent/"v4"
        reg=root/"registry.json"
        self.addCleanup(lambda:reg.exists() and os.chflags(reg,reg.stat().st_flags & ~stat.UF_IMMUTABLE))
        with patch.object(native,"digest",v4):
            a=base.prepare(root,base.sample())["attempt"]
            ticket=native.command(root,"inspect",a)["confirm"]
        self.assertRaises(ds.Denied,native.command,root,"send-once",a,"--authorize-one="+ticket)
        self.assertFalse(self.fake.sent)
        with patch.object(native,"digest",v4):
            native.command(root,"send-once",a,"--authorize-one="+ticket)
        self.assertTrue(native.Native(root).legacy)
        self.assertEqual(native.command(root,"collect",a)["result"],"review")
        self.assertTrue(native.command(root,"output",a)["audit"]["verified"])

    def conflict(self, field):
        account_failure(self.fake)
        send = self.fake.send
        def contradict(msg):
            send(msg)
            if msg["method"] == "turn/start":
                end = self.fake.events[-1]["params"]["turn"]
                start = end["startedAt"]
                if field == "time":
                    start += 10
                else:
                    end["tokenUsage"] = {"totalTokens": 54}
                self.fake.events.insert(-3, self.fake.event("turn/started", turn=dict(
                    id=base.TURN, status="inProgress", startedAt=start, items=[])))
        self.fake.send = contradict
        self.assertRaises(ds.Denied, self.do, "send-once", self.confirm)
        j = self.do("collect")
        self.assertEqual(j, self.do("collect"))
        s = native.Native(self.root).account()
        self.assertEqual((j["phase"], j["released"], s["used"]), ("unknown", False, 0))
        self.assertTrue({"native", "nativeTokens", "nativeTag"}.isdisjoint(s))
        self.assertRaises(ds.Denied, self.do, "output")
        self.assertRaises(ds.Denied, self.do, "send-once", self.confirm)
        self.assertEqual(sum(m["method"] == "turn/start" for m in self.fake.sent), 1)

    def test_conflicting_start_account(self):
        self.conflict("time")

    def test_conflicting_usage_account(self):
        self.conflict("usage")

    def test_missing_usage(self):
        prepare_failure(self.fake)
        self.fake.events.pop(6)
        self.assertRaises(ds.Denied,self.do,"send-once",self.confirm)
        self.assertFalse(self.do("collect")["released"])

    def test_tamper(self):
        account_failure(self.fake)
        self.do("send-once",self.confirm)
        c=native.Native(self.root)
        with c.locked() as (_,fd):
            s=c.account()
            s["native"][self.a]["terminal"]["status"]="completed"
            ds.save(c.db,fd,s,lambda:None)
        self.assertRaises(ds.Denied,self.do,"collect")

    def test_semantic_error(self):
        self.fake.agent["text"]=json.dumps(dict(base.GOOD,remove=2))
        self.assertRaises(ds.Denied,self.do,"send-once",self.confirm)
        self.assertFalse(self.do("collect")["released"])
        self.assertRaises(ds.Denied,self.do,"output")

    def test_late_usage(self):
        prepare_failure(self.fake)
        self.fake.events.append(self.fake.events.pop(6))
        self.assertRaises(ds.Denied,self.do,"send-once",self.confirm)
        self.assertFalse(self.do("collect")["released"])

    def crash(self,stage,after):
        script="""
from test_research_native_abnormal import *
fake=account_failure(base.Fake(),'interrupted')
wire.binary_hash=lambda:'a'*64
wire.official=fake.transport
save=ds.save
def cut(path,fd,state,validate):
    hit=path.name=='b2.json' and any(j['phase']==sys.argv[4] for j in state['jobs'].values())
    if hit and sys.argv[5]=='before':os.kill(os.getpid(),signal.SIGKILL)
    save(path,fd,state,validate)
    if hit:os.kill(os.getpid(),signal.SIGKILL)
ds.save=cut
native.command(Path(sys.argv[1]),'send-once' if sys.argv[4]=='received' else 'collect',sys.argv[2],sys.argv[3])
"""
        p=subprocess.run([sys.executable,"-BS","-c",script,str(self.root),self.a,self.confirm,
                          stage,"after" if after else "before"],cwd=base.ROOT,
                         env=dict(os.environ,PYTHONPATH="python/src:python/tests"),timeout=30)
        self.assertEqual(p.returncode,-signal.SIGKILL)

    def test_before_receipt(self):
        self.crash("received",False)
        self.assertEqual(self.do("collect")["phase"],"unknown")
        self.assertRaises(ds.Denied,self.do,"send-once",self.confirm)

    def test_interrupted_restart(self):
        self.crash("received",True)
        self.crash("settled",False)
        self.assertEqual(self.do("status")["phase"],"received")
        self.crash("settled",True)
        j=self.do("collect")
        self.assertEqual((j["result"],j["released"]),("interrupted",True))
        self.assertEqual(j,self.do("collect"))
        self.assertRaises(ds.Denied,self.do,"output")
        self.assertRaises(ds.Denied,self.do,"send-once",self.confirm)
