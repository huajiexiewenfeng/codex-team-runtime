"""Synthetic processes, clocks and receipts. No real proxy, CLI or inference."""
import json
import os
from pathlib import Path
import runpy
import subprocess
import tempfile
import unittest
from unittest.mock import patch
from uuid import uuid4

SOURCE=Path(__file__).resolve().parents[2]


class Night(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base=Path(tmp.name).resolve()
        self.root=self.base/"night test"
        self.file=self.base/"input.json"
        for folder in ("lab","models"):
            (self.base/folder).mkdir(mode=0o700)
        self.roles=("ceo","liaison","manager","worker","dynamic")
        self.cfg=dict(start="2030-01-01T00:00:00Z",end="2030-01-01T09:00:00Z",
                      threads={r:str(uuid4()) for r in self.roles},max_wakes=1,cloud=True,
                      min_balance="80.00",min_remaining=80,lab=str(self.base/"lab"),
                      models=str(self.base/"models"),message="first {event}",
                      liaison_message="second {event}",manager_message="third {event}")
        self.file.write_text(json.dumps(self.cfg))
        self.file.chmod(0o600)
        self.env=dict(CODEX_THREAD_ID=self.cfg["threads"]["manager"],HOME=str(self.base))
        self.cmd=["/usr/bin/python3","-IBS",SOURCE/"scripts/install_night.py",
                  "--file",self.file,"--root",self.root]
        subprocess.run(self.cmd,cwd="/",capture_output=True,env=self.env,check=True)
        self.api=runpy.run_path(str(self.root/"night"))
        self.g=self.api["main"].__globals__
        self.wall=self.api["utc"](self.cfg["start"])
        self.tick=1000
        self.ids=dict.fromkeys(self.roles,"old")
        self.sent=[]
        self.scans=[]
        self.advance=True
        self.allow=True
        self.real_queue=self.g["queue"]
        self.g.update(continuous=lambda:self.tick,idle=lambda:True,sample=self.sample,
                      scout=self.scan,queue=self.queue,time=self)
        env=patch.dict(os.environ,self.env)
        env.start()
        self.addCleanup(env.stop)
        self.mode=os.umask(0o077)
        self.addCleanup(os.umask,self.mode)

    def time(self):
        return self.wall

    def sleep(self,seconds):
        self.tick+=seconds
        self.wall+=seconds

    def sample(self,cfg,turns,seconds,follow=None):
        result=dict(idle=True,allow=self.allow,turns=self.ids.copy())
        if follow:
            result.update(started=self.wall-14,previous="old")
        return result

    def scan(self,root,cfg,seq,seconds):
        self.scans.append(self.wall)
        return dict(status="candidate",text="synthetic secret")

    def queue(self,cfg,role,text,seconds):
        self.assertEqual(role,self.roles[len(self.sent)])
        event=self.root/"events/01"
        self.assertTrue((event/(role+"-intent.json")).exists())
        self.assertNotIn("secret",text)
        self.sent.append(role)
        self.ids[role]="new"
        if role=="manager":
            self.api["save"](event/"closed.json",dict(closed=True,event="01"))
        else:
            self.api["save"](event/(role+".json"),{"event":"01","next":self.advance})
        return {"exitCode":0}

    def start(self):
        return self.api["main"](self.root,"run")

    def test_three(self):
        self.g["queue"]=self.real_queue
        event=self.root/"events/01"
        def transport(argv,**kwargs):
            i=len(self.sent)
            role=self.roles[i]
            field=("message","liaison_message","manager_message")[i]
            msg=self.cfg[field].replace("{event}",str(event))
            self.assertEqual(argv,[self.g["CLI"],"queue","--thread",
                                  self.cfg["threads"][role],"--message",msg])
            self.assertEqual(kwargs["stdin"],subprocess.DEVNULL)
            self.assertNotIn("shell",kwargs)
            self.queue(self.cfg,role,msg,kwargs["timeout"])
            return subprocess.CompletedProcess(argv,0,b"",b"")
        with patch("subprocess.run",side_effect=transport) as calls, \
                patch("subprocess.Popen",side_effect=AssertionError("no real process")):
            self.assertEqual(self.start()["status"],"limit")
            self.assertEqual(calls.call_count,3)
        self.assertEqual(self.sent,list(self.roles[:3]))
        self.assertEqual(len(self.scans),1)
        with self.assertRaises(FileExistsError):
            self.start()

    def test_slow_wall_not_early(self):
        start=self.wall
        self.wall-=16000
        def nap(seconds):
            self.tick+=seconds
            self.wall+=seconds*0.99999
        self.sleep=nap
        self.allow=False
        self.assertEqual(self.start()["status"],"local_only")
        self.assertEqual(len(self.scans),1)
        self.assertGreaterEqual(self.scans[0],start)
        self.assertLess(self.scans[0],start+1)
        self.assertFalse(self.sent)

    def test_excess_start_drift(self):
        self.wall-=16000
        def nap(seconds):
            self.tick+=seconds
            self.wall+=seconds*0.99
        self.sleep=nap
        with self.assertRaisesRegex(ValueError,"clock"):
            self.start()
        self.assertFalse(self.scans or self.sent)

    def test_no_next(self):
        self.advance=False
        self.start()
        self.assertEqual(self.sent,["ceo"])

    def test_final_hop_reserve(self):
        def limited(*args):
            answer=self.queue(*args)
            if len(self.sent)==2:
                self.allow=False
            return answer
        self.g["queue"]=limited
        with self.assertRaisesRegex(ValueError,"blocked"):
            self.start()
        self.assertEqual(self.sent,["ceo","liaison"])

    def test_no_receipt(self):
        self.g["queue"]=lambda *args: self.sent.append("ceo") or {"exitCode":0}
        with self.assertRaisesRegex(ValueError,"expired"):
            self.start()
        self.assertEqual(self.sent,["ceo"])
        self.assertEqual(len(self.scans),1)

    def test_stop_after_scan(self):
        def stop(*args):
            (self.root/"STOP").touch()
            return self.scan(*args)
        self.g["scout"]=stop
        with self.assertRaisesRegex(ValueError,"stopped"):
            self.start()
        self.assertFalse(self.sent)

    def test_invalid_receipt(self):
        def invalid(*args):
            result=self.queue(*args)
            (self.root/"events/01/ceo.json").write_text('{"event":"02","next":true}')
            return result
        self.g["queue"]=invalid
        with self.assertRaisesRegex(ValueError,"invalid_receipt"):
            self.start()
        self.assertEqual(self.sent,["ceo"])

    def test_unknown(self):
        def lost(*args):
            self.sent.append("ceo")
            raise TimeoutError()
        self.g["queue"]=lost
        with self.assertRaises(TimeoutError):
            self.start()
        with self.assertRaises(FileExistsError):
            self.start()
        self.assertEqual(len(self.sent),1)

    def test_recheck(self):
        def limited(*args):
            self.allow=False
            return self.queue(*args)
        self.g["queue"]=limited
        with self.assertRaisesRegex(ValueError,"blocked"):
            self.start()
        self.assertEqual(self.sent,["ceo"])

    def test_turn_change(self):
        def changed(*args):
            self.ids["worker"]="unexpected"
            return self.queue(*args)
        self.g["queue"]=changed
        with self.assertRaisesRegex(ValueError,"wrong_turn"):
            self.start()
        self.assertEqual(self.sent,["ceo"])

    def test_credit(self):
        d=dict(primary=dict(usedPercent=100),secondary=dict(usedPercent=100),
               rateLimitReachedType="weekly",spendControlReached=False,
               credits=dict(hasCredits=True,balance="80.00001"))
        def allowed():
            return self.api["allowance"](dict(rateLimitsByLimitId=dict(codex=d)),self.cfg)["allow"]
        self.assertTrue(allowed())
        d["credits"]["balance"]="80.00"
        self.assertFalse(allowed())
        d["credits"]["balance"]="100"
        d["spendControlReached"]=True
        self.assertFalse(allowed())
        d["spendControlReached"]=False
        d["credits"]["hasCredits"]=False
        self.assertFalse(allowed())
        d["credits"]["hasCredits"]=True
        d["credits"]["balance"]="NaN"
        with self.assertRaises(ValueError):
            allowed()
        del self.cfg["min_balance"]
        self.assertFalse(allowed())

    def test_stop_clock(self):
        window=self.api["Window"](self.root,self.cfg)
        self.wall-=1
        with self.assertRaisesRegex(ValueError,"clock"):
            window.check()
        self.wall+=1
        self.sleep(32400)
        with self.assertRaisesRegex(ValueError,"expired"):
            window.check()
        (self.root/"STOP").touch()
        with self.assertRaisesRegex(ValueError,"stopped"):
            self.start()
        self.assertFalse(self.sent)

    def test_hour(self):
        def quiet(*args):
            self.scans.append(self.wall)
            if len(self.scans)==2:
                (self.root/"STOP").touch()
            return {"status":"quiet"}
        self.g["scout"]=quiet
        with self.assertRaisesRegex(ValueError,"stopped"):
            self.start()
        self.assertGreaterEqual(self.scans[1]-self.scans[0],3600)
        self.assertFalse(self.sent)

    def test_install_and_drift(self):
        self.assertNotEqual(subprocess.run(self.cmd,cwd="/",env=self.env,capture_output=True).returncode,0)
        (self.root/"config.json").write_text(json.dumps(dict(self.cfg,cloud=False)))
        with self.assertRaises(ValueError):
            self.start()
        with self.assertRaises(ValueError):
            self.api["validate"](dict(self.cfg,end="2030-01-03T00:00:00Z"))

    def test_transport(self):
        # Exercise real argument shaping with Popen replaced before use.
        calls=[]
        class Socket:
            def __init__(self,*args): pass
            def upgrade(self): pass
            def send(self,*args): pass
            def rpc(self,i,method,params):
                calls.append((method,params))
                if method=="account/rateLimits/read":
                    return dict(rateLimitsByLimitId=dict(codex=dict(spendControlReached=False,
                              credits=dict(hasCredits=True,balance=90))))
                return dict(data=[dict(status="interrupted",startedAt=1,completedAt=None,id="t",error=None)])
        import time
        with patch.dict(self.g,WebSocket=Socket,time=time),patch("subprocess.Popen"):
            probe=runpy.run_path(str(self.root/"night"))["sample"]
            probe.__globals__["WebSocket"]=Socket
            p=subprocess.Popen.return_value
            p.wait.return_value=0
            self.assertFalse(probe(self.cfg,True,10)["idle"])
            self.assertEqual(calls[-1][1]["itemsView"],"notLoaded")
        with patch("subprocess.run") as run:
            run.return_value=subprocess.CompletedProcess([],0,b"",b"")
            runpy.run_path(str(self.root/"night"))["queue"](self.cfg,"ceo","fixed",10)
            self.assertEqual(run.call_args.args[0][1:],
                             ["queue","--thread",self.cfg["threads"]["ceo"],"--message","fixed"])
