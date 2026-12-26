"""Exercise the actual original window with fake clocks, queue and host."""
import importlib.util
import os
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch
from uuid import uuid4

LIB=Path(__file__).resolve().parents[1]/"src/codex_team_context"


def module(name):
    spec=importlib.util.spec_from_file_location(name,LIB/(name+".py"))
    obj=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(obj)
    return obj


import sys
with patch.dict(sys.modules,personal_resume=module("personal_resume")):
    flow=module("personal_flow")


class Flow(unittest.TestCase):
    def setUp(self):
        td=tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        base=Path(td.name).resolve()
        self.root=base/"run"
        self.work=base/"work"
        for p in (self.root,self.root/"events",self.work,base/"lab",base/"models"):
            p.mkdir(mode=0o700)
        self.n=n=module("personal_night")
        self.ids={k:n.digest(k.encode()) for k in n.ROLES}
        self.previous={}
        self.sent=[]
        self.calls=[]
        self.allow=True
        self.unknown=False
        self.wall=n.utc("2030-01-01T00:00:00Z")
        self.tick=1000
        self.matches={}
        self.insert=False
        self.active=False
        cfg=dict(start="2030-01-01T00:00:00Z",end="2030-01-01T00:22:00Z",
                 lab=str(base/"lab"),models=str(base/"models"),threads={k:str(uuid4()) for k in n.ROLES},
                 min_remaining=25,cloud=True,max_wakes=None,message="a {event}",liaison_message="b {event}",
                 manager_message="c {event}",day=dict(interval_seconds=300,intensive=True,fresh_every=1,
                                                 liaison_first="d {event}",ceo_review="e {event}"))
        env=patch.dict(os.environ,CODEX_THREAD_ID=cfg["threads"]["manager"])
        env.start()
        self.addCleanup(env.stop)
        n.save(self.root/"config.json",cfg)
        for f in n.FILES[:-1]:
            p=self.root/f
            p.write_bytes(b"fixture")
            p.chmod(0o700 if f=="night" else 0o600)
        n.save(self.root/"pins.json",n.pins(self.root))
        n.continuous=lambda:self.tick
        n.time=self
        n.idle=lambda:True
        n.scout=self.scout
        n.queue=self.queue
        n.sample=self.native_sample
        with self.assertRaisesRegex(ValueError,"wrong_turn"):
            n.main(self.root,"run")
        self.event=self.root/"events/03"
        self.assertEqual([x[1] for x in self.sent[-2:]],["ceo","liaison"])
        self.sent.clear()
        self.busy=["worker","dynamic"]
        self.templates=dict(ceo="X {event}",liaison="Y {event}",manager="Z {event}")
        self.direct=[]
        self.history=lambda lab:""
        self.advance=True
        self.n.idle=lambda:False
        self.n.sample=lambda cfg,turns,seconds:dict(allow=self.allow)

    def time(self):
        return self.wall

    def sleep(self,duration):
        self.wall+=duration
        self.tick+=duration

    def scout(self,root,cfg,seq,seconds):
        self.calls.append((seq,self.wall,self.tick))
        status="candidate" if seq==3 else "quiet"
        return dict(status=status,seq=seq,file="python/src/codex_team_context/test.py",
                    sha256="a"*64,sample="%064x"%(seq),
                    diag=dict(stage="complete",ceo="quiet",liaison=status))

    def queue(self,cfg,role,text,seconds):
        n=self.n
        event=Path(text.split(" ",1)[1])
        self.assertTrue((event/(role+"-intent.json")).is_file())
        if hasattr(self,"busy"):
            self.assertNotIn(role,self.busy)
        self.sent.append((event.name,role,text[0]))
        if self.unknown:
            raise TimeoutError()
        self.previous[role]=self.ids[role]
        self.ids[role]=n.digest((event.name+role).encode())
        self.matches[event.name,role]=self.ids[role]
        if role=="manager":
            n.save(event/"closed.json",dict(event=event.name,closed=True))
        else:
            n.save(event/(role+".json"),dict(event=event.name,next=getattr(self,"advance",True)))
        if event.name=="03" and role=="liaison":
            self.ids["worker"]="e"*64
        return dict(exitCode=0,stdout_sha256="b"*64,stderr_sha256="d"*64)

    def native_sample(self,cfg,turns,seconds,follow=None):
        return dict(idle=True,allow=self.allow,turns=self.ids.copy(),
                    previous=self.previous.get(follow),started=self.wall-14)

    def test_unknown(self):
        self.unknown=True
        with self.assertRaises(TimeoutError):
            self.resume()
        with self.assertRaises(ValueError):
            self.resume()
        self.assertEqual(len(self.sent),1)
        self.assertFalse((self.event/"manager-transport.json").exists())
        with self.assertRaises(ValueError):
            flow.prior.preflight(self.n,self.root)

    def test_stop(self):
        (self.root/"STOP").touch()
        with self.assertRaisesRegex(ValueError,"stopped"):
            self.resume()
        self.assertFalse(self.sent)

    def test_allowance(self):
        self.allow=False
        with self.assertRaisesRegex(ValueError,"blocked"):
            self.resume()
        self.assertFalse(self.sent)

    def test_drift(self):
        self.wall+=6
        with self.assertRaisesRegex(ValueError,"clock"):
            self.resume()
        self.assertFalse(self.sent)

    def test_lock(self):
        results=[]
        def other():
            try:
                self.resume()
            except OSError:
                results.append("locked")
        def guard():
            if not results:
                t=threading.Thread(target=other)
                t.start()
                t.join(2)
                self.assertEqual(results,["locked"])
        self.unknown=True
        with self.assertRaises(TimeoutError):
            self.resume(guard)
        self.assertEqual(len(self.sent),1)

    def snapshot(self,n,cfg,seconds):
        return dict(turns=self.ids.copy(),busy=self.busy.copy())

    def reconcile(self,n,cfg,event,scan,intents,messages,seconds,templates):
        self.assertEqual(set(messages),set(n.ROLES[:3]) if event.name=="03" else set(messages)|{"manager"})
        return dict(idle=True, turns=self.ids.copy(),busy=self.busy.copy(),
                    matched={r:self.matches[event.name,r] for r in intents},
                    chain={k:[self.ids[k]] for k in n.ROLES})

    def resume(self,guard=lambda:None):
        flow.resume(self.n,self,self.root,self.work,guard,self.templates,self)

    def read(self,path):
        return self.n.parse(self.n.private(path))

    def sample(self,lab,seq,wide):
        self.assertTrue(wide)
        self.direct.append((seq,self.wall,self.tick))
        name="python/src/codex_team_context/test.py"
        return dict(file=name,code="not exported"),{name:"b"*64},{}, "%064x"%seq

    def run_window(self):
        with self.assertRaisesRegex(ValueError,"expired"):
            self.resume()

    def test_rotation(self):
        self.run_window()
        self.assertEqual(self.sent,[("03","manager","c"),("04","liaison","Y"),("04","manager","Z"),
                                    ("05","ceo","X"),("05","manager","Z")])
        self.assertEqual(len(self.calls),3)
        self.assertEqual(len(self.direct),2)
        for a,b in zip(self.calls[2:]+self.direct,self.direct):
            self.assertTrue(b[1]-a[1]>=300 and b[2]-a[2]>=300)
        for name in ("04","05"):
            e=self.event.parent/name
            result=self.read(e/"result.json")
            self.assertEqual(result["status"],"direct")
            self.assertFalse(result["local_inference"])
            self.assertEqual(self.read(e/"manager-intent.json")["busy"],self.busy)
            self.assertNotIn("code",self.read(e/"review.json"))

    def test_ceo_only(self):
        self.busy.append("liaison")
        self.advance=False
        self.run_window()
        self.assertEqual(self.sent[1:],[("04","ceo","X"),("05","ceo","X")])

    def test_liaison_only(self):
        self.busy.append("ceo")
        self.n.idle=lambda:True
        self.run_window()
        self.assertEqual(self.sent[1::2],[("04","liaison","Y"),("05","liaison","Y")])
        self.assertFalse(self.direct)

    def test_manager_busy(self):
        self.busy.append("manager")
        self.run_window()
        self.assertFalse(self.sent)
        for name in ("resume-proof","liaison-verified"):
            self.assertTrue((self.event/(name+".json")).exists())

    def test_manager_wait_after_research(self):
        original=self.queue
        def send(*args):
            result=original(*args)
            if len(self.sent)==1:
                self.busy.append("manager")
            return result
        self.n.queue=send
        self.run_window()
        self.assertEqual(self.sent,[("03","manager","c"),("04","liaison","Y")])
        self.assertTrue((self.event.parent/"04/liaison-verified.json").exists())

    def test_history(self):
        self.history=lambda lab:"scout:%064x"%4
        self.run_window()
        self.assertEqual(self.sent[1][0],"05")
        self.assertEqual(self.read(self.event.parent/"04/finished.json")["status"],"no_send")

    def test_change(self):
        original=self.snapshot
        def snap(*args):
            if not self.sent:
                self.ids["manager"]="2"*64
                self.snapshot=original
            return original(*args)
        self.snapshot=snap
        self.run_window()
        self.assertEqual(self.read(self.event/"manager-intent.json")["turns"]["manager"],"2"*64)

    def test_duplicate(self):
        orig=self.reconcile
        def chain(*args):
            if "manager" in args[4]:
                raise ValueError("duplicate")
            return orig(*args)
        self.reconcile=chain
        with self.assertRaisesRegex(ValueError,"duplicate"):
            self.resume()
        self.assertFalse((self.event/"finished.json").exists())
        self.assertFalse(self.direct)

    def test_manager_becomes_available(self):
        self.busy.append("manager")
        original=self.reconcile
        polls=[]
        def chain(*args):
            if not self.sent:
                polls.append(self.tick)
                if len(polls)==3:
                    self.assertTrue((self.event/"liaison-verified.json").exists())
                    self.busy.remove("manager")
                    self.ids["manager"]="3"*64
            return original(*args)
        self.reconcile=chain
        self.run_window()
        self.assertGreaterEqual(polls[-1]-polls[0],15)
        self.assertEqual(self.sent.count(("03","manager","c")),1)

    def test_switch_before_intent(self):
        original=self.snapshot
        def snap(*args):
            if len(self.direct)==1 and len(self.sent)==1 and "liaison" not in self.busy:
                self.busy.append("liaison")
                self.snapshot=original
            return original(*args)
        original_chain=self.reconcile
        def chain(*args):
            if args[2].name=="04":
                self.snapshot=snap
            return original_chain(*args)
        self.reconcile=chain
        self.run_window()
        self.assertEqual(self.sent[1],("04","ceo","X"))
        self.assertEqual(self.read(self.event.parent/"04/result.json")["first_role"],"ceo")

    def test_second_allowance(self):
        grants=iter([True,False])
        self.n.sample=lambda cfg,turns,seconds:dict(allow=next(grants))
        with self.assertRaisesRegex(ValueError,"blocked"):
            self.resume()
        self.assertFalse(self.sent)
        self.assertFalse((self.event/"manager-intent.json").exists())

    def test_candidate(self):
        self.n.idle=lambda:True
        self.busy.append("ceo")
        def candidate(*args):
            row=self.scout(*args)
            row["diag"]["ceo"]=row["diag"]["liaison"]=row["status"]="candidate"
            return row
        self.n.scout=candidate
        self.run_window()
        self.assertTrue((self.event.parent/"04/candidate.json").is_file())
        self.assertEqual(self.sent[1],("04","liaison","Y"))

    def test_real_mechanical_sample(self):
        scout=module("personal_scout")
        lab=self.root.parent/"lab"
        name="python/src/codex_team_context/"+scout.WIDE_MODULES[0]+".py"
        path=lab/name
        path.parent.mkdir(parents=True,mode=0o700)
        path.write_text("def fixture():\n    return 7\n")
        seen=set()
        first=flow._direct(self.n,scout,lab,4,seen)
        self.assertEqual(first["sha256"],self.n.digest(path.read_bytes()))
        self.assertEqual(first["file"],name)
        self.assertNotIn("reason",first)
        self.assertEqual(flow._direct(self.n,scout,lab,5,seen)["reason"],"seen")
