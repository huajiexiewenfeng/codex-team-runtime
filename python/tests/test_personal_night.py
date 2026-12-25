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

    def day(self,every=1,limit=1):
        self.cfg.update(day=dict(interval_seconds=1200,fresh_every=every,
                             liaison_first="inspect {event}",ceo_review="verify {event}"),
                        max_wakes=limit)
        self.file.write_text(json.dumps(self.cfg))
        self.root=self.base/"day test"
        subprocess.run(self.cmd[:-1]+[self.root],cwd="/",capture_output=True,env=self.env,check=True)
        self.g["scout"]=self.facts

    def facts(self,root,cfg,seq,seconds):
        self.scans.append(self.wall)
        return dict(seq=seq,sample="%064x"%seq,sha256="a"*64,status="quiet",
                    file="python/src/codex_team_context/personal_daily.py",
                    diag=dict(stage="complete",ceo="quiet",liaison="quiet",extra="secret"))

    def test_day_arguments(self):
        self.day()
        self.g["queue"]=self.real_queue
        event=self.root/"events/01"
        def capture(argv,**opts):
            role=("liaison","ceo","manager")[len(self.sent)]
            message=("inspect ","verify ","third ")[len(self.sent)]+str(event)
            self.assertEqual(argv,[self.g["CLI"],"queue","--thread",self.cfg["threads"][role],
                                   "--message",message])
            self.sent.append(role)
            self.ids[role]="new"
            if role=="manager":
                self.api["save"](event/"closed.json",dict(event="01",closed=True))
            else:
                self.api["save"](event/(role+".json"),dict(event="01",next=True))
            return subprocess.CompletedProcess(argv,0,b"",b"")
        with patch("subprocess.run",side_effect=capture),patch("subprocess.Popen",side_effect=AssertionError):
            self.assertEqual(self.start()["status"],"limit")
            with self.assertRaises(FileExistsError):
                self.start()
        self.assertEqual(self.sent,["liaison","ceo","manager"])
        self.assertFalse((event/"candidate.json").exists())
        for name in ("review","result"):
            raw=(event/(name+".json")).read_text()
            self.assertNotIn("secret",raw)
            self.assertEqual(json.loads(raw)["status"],"quiet")

    def test_fresh_only_shared_limit(self):
        self.day(2,2)
        def scan(*args):
            obj=self.facts(*args)
            i=obj["seq"]
            if i==1:
                obj.update(reason="seen")
            if i in (2,3):
                obj.update(status="busy" if i==2 else "unavailable")
            if i in (4,5,6,11):
                obj.update(sample="%064x"%(i-3))
            if i==7:
                del obj["sha256"]
            if i==8:
                obj["diag"]["stage"]="changed"
            if i==9:
                obj["seq"]=10
            if i==12:
                obj["status"]="candidate"
                obj["diag"]["ceo"]="candidate"
            return obj
        def stop(cfg,role,text,seconds):
            event=Path(text.split(" ",1)[1])
            self.sent.append((role,event.name))
            self.ids[role]="new"
            self.api["save"](event/(role+".json"),dict(event=event.name,next=False))
            return {"exitCode":0}
        self.g.update(scout=scan,queue=stop)
        self.assertEqual(self.start()["status"],"limit")
        self.assertEqual(self.sent,[("ceo","12"),("liaison","13")])
        self.assertTrue(all(b-a>=1200 for a,b in zip(self.scans,self.scans[1:])))
        self.assertEqual(len(self.scans),13)

    def test_day_limits(self):
        validate=self.api["validate"]
        with self.assertRaises(ValueError):
            validate(dict(self.cfg,max_wakes=4))
        self.day(limit=12)
        validate(self.cfg)
        for change in (dict(interval_seconds=1199),dict(interval_seconds=3601),
                       dict(fresh_every=True),dict(fresh_every=0),dict(ceo_review="missing")):
            with self.assertRaises(ValueError):
                validate(dict(self.cfg,day=dict(self.cfg["day"],**change)))
        with self.assertRaises(ValueError):
            validate(dict(self.cfg,max_wakes=13))

    def test_day_rechecks_credit(self):
        self.day()
        def first(cfg,role,*args):
            self.sent.append(role)
            self.allow=False
            self.ids[role]="new"
            self.api["save"](self.root/"events/01/liaison.json",dict(event="01",next=True))
            return {"exitCode":0}
        self.g["queue"]=first
        with self.assertRaisesRegex(ValueError,"blocked"):
            self.start()
        self.assertEqual(self.sent,["liaison"])

    def test_legacy_complete_quiet(self):
        def scan(*args):
            if self.scans:
                (self.root/"STOP").touch()
            return self.facts(*args)
        self.g["scout"]=scan
        with self.assertRaisesRegex(ValueError,"stopped"):
            self.start()
        self.assertFalse(self.sent)
        self.assertFalse((self.root/"events/01/review.json").exists())

    def test_twelve_quiet_stops(self):
        self.day(limit=12)
        previous={}
        def observe(cfg,turns,seconds,follow=None):
            answer=self.sample(cfg,turns,seconds,follow)
            if follow:
                answer["previous"]=previous[follow]
            return answer
        def stop(cfg,role,text,seconds):
            event=Path(text.split(" ",1)[1])
            self.sent.append(role)
            previous[role]=self.ids[role]
            self.ids[role]=event.name
            self.api["save"](event/(role+".json"),dict(event=event.name,next=False))
            return {"exitCode":0}
        self.g.update(sample=observe,queue=stop)
        self.assertEqual(self.start()["status"],"limit")
        self.assertEqual(self.sent,["liaison"]*12)
        self.assertEqual(len(self.scans),12)

    def test_disagreement(self):
        result=self.facts(None,None,1,0)
        result["diag"]["ceo"]="candidate"
        result["lead_line"]=42
        record=self.api["observation"](result,1)
        self.assertEqual(record["lead_line"],42)
        seen=set()
        self.assertTrue(self.api["eligible"](result,record,seen))
        self.assertFalse(self.api["eligible"](result,record,seen))

    def check_yield(self,reason,hid_call=None):
        self.day()
        calls=[]
        probes=[]
        def hid():
            calls.append(True)
            return len(calls)!=hid_call
        def probe(*args):
            probes.append(True)
            result=self.sample(*args)
            if len(probes)==2:
                if reason=="active":
                    return dict(idle=False,active=True,allow=True)
                if reason=="turn_changed":
                    self.ids["worker"]=result["turns"]["worker"]="later"
            return result
        def scan(*args):
            data=self.facts(*args)
            if data["seq"]==2:
                data["sample"]="%064x"%1
            return data
        def send(cfg,role,text,seconds):
            self.sent.append((role,text))
            self.ids[role]="new"
            self.api["save"](self.root/"events/03/liaison.json",dict(event="03",next=False))
            return {"exitCode":0}
        self.g.update(idle=hid,sample=probe,scout=scan,queue=send)
        self.assertEqual(self.start()["status"],"limit")
        self.assertEqual(self.sent,[("liaison","inspect "+str(self.root/"events/03"))])
        self.assertEqual(len(self.scans),3)
        self.assertTrue(all(b-a>=1200 for a,b in zip(self.scans,self.scans[1:])))
        first=self.root/"events/01"
        self.assertFalse(list(first.glob("*-intent.json")))
        receipt=json.loads((first/"finished.json").read_text())
        self.assertEqual((receipt["status"],receipt["reason"]),("not_sent",reason))

    def test_yield_first_hid(self):
        self.check_yield("hid_busy",3)

    def test_yield_second_hid(self):
        self.check_yield("hid_busy",4)

    def test_yield_turn(self):
        self.check_yield("turn_changed")

    def test_yield_active(self):
        self.check_yield("active")

    def test_busy_and_credit_denied(self):
        self.day()
        def scan(*args):
            self.allow=False
            self.g["idle"]=lambda:False
            return self.facts(*args)
        self.g["scout"]=scan
        self.assertEqual(self.start()["status"],"not_sent")
        self.assertEqual(len(self.scans),1)
        self.assertFalse(self.sent)

    def test_legacy_hid_still_stops(self):
        self.g["idle"]=lambda:not self.scans
        self.assertEqual(self.start()["status"],"local_only")
        self.assertFalse(self.sent)

    def test_day_bad_host_stops(self):
        self.day()
        def scan(*args):
            self.g["sample"]=lambda *args:dict(idle=False,allow=True,active=False)
            return self.facts(*args)
        self.g["scout"]=scan
        self.assertEqual(self.start()["status"],"not_sent")
        self.assertEqual(len(self.scans),1)
        self.assertFalse(self.sent)

    def test_yield_forbidden_with_existing_intent(self):
        self.day()
        def scan(*args):
            self.api["save"](self.root/"events/01/liaison-intent.json",{})
            self.g["idle"]=lambda:False
            return self.facts(*args)
        self.g["scout"]=scan
        with self.assertRaisesRegex(ValueError,"unknown"):
            self.start()
        self.assertEqual(len(self.scans),1)
        self.assertFalse(self.sent)

    def boost(self):
        self.cfg.update(day=dict(intensive=True,interval_seconds=300,fresh_every=1,
                             liaison_first="inspect {event}",ceo_review="verify {event}"),
                        max_wakes=None,end="2030-01-02T00:00:00Z")
        self.file.write_text(json.dumps(self.cfg))
        self.root=self.base/"intensive"
        subprocess.run(self.cmd[:-1]+[self.root],cwd="/",capture_output=True,env=self.env,check=True)
        self.g["scout"]=self.facts

    def test_boost_opt_in(self):
        self.boost()
        validate=self.api["validate"]
        for limit in (0,3,12,True):
            with self.assertRaises(ValueError):
                validate(dict(self.cfg,max_wakes=limit))
        for key,value in (("interval_seconds",301),("interval_seconds",300.0),
                          ("fresh_every",True),("fresh_every",2),("intensive",1),("intensive",False)):
            with self.assertRaises(ValueError):
                validate(dict(self.cfg,day=dict(self.cfg["day"],**{key:value})))
        del self.cfg["day"]["intensive"]
        with self.assertRaises(ValueError):
            validate(self.cfg)

    def test_boost_full_window(self):
        self.boost()
        self.g.update(scout=self.api["scout"],queue=self.real_queue)
        previous={}
        def observe(cfg,turns,seconds,follow=None):
            result=self.sample(cfg,turns,seconds,follow)
            if follow:
                result["previous"]=previous[follow]
            return result
        self.g["sample"]=observe
        def transport(argv,**opts):
            if argv[0]=="/usr/bin/python3":
                seq=len(self.scans)+1
                self.assertEqual(argv,["/usr/bin/python3","-IBS",str(self.root/"personal_scout.py"),
                                       self.cfg["lab"],self.cfg["models"],str(seq),"--wide"])
                item=self.facts(None,None,seq,0)
                if seq==2:
                    item["status"]=item["diag"]["ceo"]="candidate"
                elif seq==4:
                    item["status"]="busy"
                elif seq==5:
                    item["sample"]="%064x"%1
                elif seq==6:
                    item["status"]="unavailable"
                elif seq==7:
                    item["diag"]["ceo"]="incomplete"
                return subprocess.CompletedProcess(argv,0,json.dumps(item).encode(),b"")
            seq=len(self.scans)
            self.assertNotIn(seq,(4,5,6,7))
            event=self.root/"events"/("%02d"%seq)
            liaison=seq==1 or (seq>=8 and seq%2==0)
            roles=("liaison","ceo","manager") if liaison else self.roles[:3]
            texts=("inspect ","verify ","third ") if liaison else ("first ","second ","third ")
            step=sum(n==seq for n,_ in self.sent)
            role=roles[step]
            self.assertEqual(argv,[self.g["CLI"],"queue","--thread",self.cfg["threads"][role],
                                  "--message",texts[step]+str(event)])
            self.assertTrue((event/(role+"-intent.json")).exists())
            self.assertEqual(json.loads((event/"result.json").read_text())["first_role"],roles[0])
            self.sent.append((seq,role))
            previous[role]=self.ids[role]
            self.ids[role]=role+event.name
            if role=="manager":
                self.api["save"](event/"closed.json",dict(event=event.name,closed=True))
            else:
                self.api["save"](event/(role+".json"),dict(event=event.name,next=seq<=3))
            return subprocess.CompletedProcess(argv,0,b"",b"")
        with patch("subprocess.run",side_effect=transport),patch("subprocess.Popen",side_effect=AssertionError):
            with self.assertRaisesRegex(ValueError,"expired"):
                self.start()
        self.assertEqual(len(self.scans),288)
        self.assertEqual(len(self.sent),288-4+6)
        self.assertTrue(all(b-a==300 for a,b in zip(self.scans,self.scans[1:])))
        for name in ("99","100","288"):
            self.assertTrue((self.root/"events"/name/"finished.json").exists())

    def test_boost_elapsed_and_skew(self):
        self.boost()
        ticks=[]
        def scan(*args):
            item=self.facts(*args)
            ticks.append(self.tick)
            if len(ticks)==3:
                (self.root/"STOP").touch()
            self.sleep(410 if len(ticks)==1 else 20)
            item["status"]="busy"
            return item
        def nap(seconds):
            self.wall+=seconds*.999
            self.tick+=seconds
        self.sleep=nap
        self.g["scout"]=scan
        with self.assertRaisesRegex(ValueError,"stopped"):
            self.start()
        for times in (ticks,self.scans):
            self.assertTrue(409<times[1]-times[0]<=410)
            self.assertTrue(300<=times[2]-times[1]<301)

    def test_boost_unknown_no_retry(self):
        self.boost()
        def lost(cfg,role,*args):
            self.sent.append(role)
            raise TimeoutError()
        self.g["queue"]=lost
        with self.assertRaises(TimeoutError):
            self.start()
        with self.assertRaises(FileExistsError):
            self.start()
        self.assertEqual(self.sent,["liaison"])

    def test_boost_deadlines(self):
        self.boost()
        for ahead in (-1,1):
            window=self.api["Window"](self.root,self.cfg)
            self.sleep(window.end-self.wall-max(ahead,0))
            self.wall+=ahead
            with self.assertRaisesRegex(ValueError,"expired"):
                window.guard()
            self.wall=self.api["utc"](self.cfg["start"])
            self.tick=1000

    def test_legacy_scout_arguments(self):
        with patch("subprocess.run",return_value=subprocess.CompletedProcess([],0,b'{"status":"quiet"}',b"")) as run:
            self.api["scout"](self.root,self.cfg,1,45)
            self.assertEqual(run.call_args.args[0],["/usr/bin/python3","-IBS",
                             str(self.root/"personal_scout.py"),self.cfg["lab"],self.cfg["models"],"1"])

    def test_boost_yield_and_missing_receipt(self):
        self.boost()
        def hid():
            return not (len(self.scans)==1 and self.wall-self.scans[0]<3)
        def no_receipt(cfg,role,text,seconds):
            self.sent.append(role)
            return {"exitCode":0}
        self.g.update(idle=hid,queue=no_receipt)
        self.sleep(86400-1000)
        with self.assertRaisesRegex(ValueError,"expired"):
            self.start()
        self.assertEqual(len(self.scans),2)
        self.assertEqual(self.scans[1]-self.scans[0],300)
        self.assertEqual(self.sent,["liaison"])
        self.assertFalse(list((self.root/"events/01").glob("*-intent.json")))
        self.assertTrue((self.root/"events/02/liaison-intent.json").exists())
