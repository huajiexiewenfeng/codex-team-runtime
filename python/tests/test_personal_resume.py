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


r=module("personal_resume")


class Resume(unittest.TestCase):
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
        cfg=dict(start="2030-01-01T00:00:00Z",end="2030-01-01T00:12:00Z",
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
        n.sample=self.sample
        with self.assertRaisesRegex(ValueError,"wrong_turn"):
            n.main(self.root,"run")
        self.event=self.root/"events/01"
        self.assertEqual([x[1] for x in self.sent],["liaison","ceo"])
        self.sent.clear()

    def time(self):
        return self.wall

    def sleep(self,duration):
        self.wall+=duration
        self.tick+=duration

    def scout(self,root,cfg,seq,seconds):
        self.calls.append((seq,self.wall,self.tick))
        return dict(status="quiet",seq=seq,file="python/src/codex_team_context/test.py",
                    sha256="a"*64,sample="%064x"%(1 if seq==3 else seq),
                    diag=dict(stage="complete",ceo="quiet",liaison="quiet"))

    def queue(self,cfg,role,text,seconds):
        n=self.n
        event=Path(text.split(" ",1)[1])
        self.assertTrue((event/(role+"-intent.json")).is_file())
        self.sent.append((event.name,role,text[0]))
        if self.unknown:
            raise TimeoutError()
        self.previous[role]=self.ids[role]
        self.ids[role]=n.digest((event.name+role).encode())
        self.matches[event.name,role]=self.ids[role]
        if role=="manager":
            n.save(event/"closed.json",dict(event=event.name,closed=True))
        else:
            n.save(event/(role+".json"),dict(event=event.name,next=True))
        if event.name=="01" and role=="ceo":
            self.ids["worker"]="e"*64
        return dict(exitCode=0,stdout_sha256="b"*64,stderr_sha256="d"*64)

    def sample(self,cfg,turns,seconds,follow=None):
        return dict(idle=True,allow=self.allow,turns=self.ids.copy(),
                    previous=self.previous.get(follow),started=self.wall-14)

    def reconcile(self,n,cfg,event,scan,intents,messages,seconds):
        if self.active:
            self.active=False
            return {"idle":False}
        if self.insert:
            self.insert=False
            self.ids["ceo"]="0"*64
        return dict(idle=True,turns=self.ids.copy(),chain={k:[self.ids[k]] for k in n.ROLES},
                    matched={k:self.matches[event.name,k] for k in intents})

    def resume(self,guard=lambda:None):
        r.resume(self.n,self.reconcile,self.root,self.work,guard)

    def read(self,path):
        return self.n.parse(self.n.private(path))

    def test_full(self):
        original={p:p.read_bytes() for p in self.root.rglob("*") if p.is_file()}
        self.assertEqual(r.preflight(self.n,self.root)["reviewer"],"ceo")
        self.assertEqual(original,{p:p.read_bytes() for p in self.root.rglob("*") if p.is_file()})
        self.insert=self.active=True
        with self.assertRaisesRegex(ValueError,"expired"):
            self.resume()
        self.assertEqual(self.sent,[("01","manager","c"),("02","ceo","a"),("02","liaison","b"),("02","manager","c")])
        self.assertEqual(len(self.calls),3)
        for a,b in zip(self.calls,self.calls[1:]):
            self.assertTrue(b[1]-a[1]>=300 and b[2]-a[2]>=300)
        self.assertEqual(self.read(self.event/"ceo-verified.json")["turn"],self.matches["01","ceo"])
        self.assertEqual(self.read(self.event/"manager-intent.json")["turns"]["ceo"],"0"*64)
        self.assertEqual(self.read(self.root/"events/03/finished.json")["status"],"no_send")
        self.assertEqual(self.read(self.work/"exit.json")["status"],"expired")
        for path,raw in original.items():
            self.assertEqual(raw,path.read_bytes())

    def test_unknown(self):
        self.unknown=True
        with self.assertRaises(TimeoutError):
            self.resume()
        with self.assertRaises(ValueError):
            self.resume()
        self.assertEqual(len(self.sent),1)
        self.assertFalse((self.event/"manager-transport.json").exists())
        with self.assertRaises(ValueError):
            r.preflight(self.n,self.root)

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

    def test_invalid(self):
        for file,field,value in (("scan","tick",1),("result","first_role","ceo"),
                    ("ceo-intent","message","0"*64),("ceo-transport","exitCode",1),
                    ("liaison-verified","turn","0"*64),("ceo","next",False),("review","sample","1"*64)):
            path=self.event/(file+".json")
            raw=path.read_bytes()
            path.write_bytes(self.n.encode(dict(self.read(path),**{field:value})))
            with self.assertRaises(ValueError,msg=file):
                r.preflight(self.n,self.root)
            path.write_bytes(raw)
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

    def test_double_check(self):
        original=self.reconcile
        calls=[]
        def conflict(*args):
            result=original(*args)
            if calls:
                result["matched"]["ceo"]="1"*64
            calls.append(True)
            return result
        self.reconcile=conflict
        with self.assertRaisesRegex(ValueError,"wrong_turn"):
            self.resume()
        self.assertFalse(self.sent)
        self.assertFalse((self.event/"manager-intent.json").exists())

    def test_closure_required(self):
        def transport(*args):
            self.sent.append(args[1])
            return dict(exitCode=0,stdout_sha256="d"*64,stderr_sha256="e"*64)
        self.n.queue=transport
        with self.assertRaisesRegex(ValueError,"expired"):
            self.resume()
        self.assertEqual(self.sent,["manager"])
        self.assertFalse((self.event/"finished.json").exists())
        self.assertEqual(len(self.calls),1)

    def test_guard_after_intent(self):
        def veto():
            if (self.event/"manager-intent.json").exists():
                raise ValueError("stopped")
        with self.assertRaisesRegex(ValueError,"stopped"):
            self.resume(veto)
        self.assertFalse(self.sent)
        self.assertTrue((self.event/"manager-intent.json").exists())

    def assert_frozen(self):
        self.assertEqual(self.sent,[("01","manager","c")])
        self.assertTrue((self.event/"closed.json").exists())
        self.assertFalse((self.event/"finished.json").exists())
        self.assertFalse((self.work/"01-closed.json").exists())
        self.assertFalse((self.root/"events/02").exists())
        self.assertEqual(len(self.calls),1)

    def test_post_duplicate(self):
        fn=self.reconcile
        def duplicate(*args):
            if "manager" in args[4]:
                raise ValueError("duplicate")
            return fn(*args)
        self.reconcile=duplicate
        with self.assertRaisesRegex(ValueError,"duplicate"):
            self.resume()
        self.assert_frozen()

    def test_post_broken_chain(self):
        fn=self.reconcile
        def missing(*args):
            result=fn(*args)
            if "manager" in args[4]:
                del result["chain"]["worker"]
            return result
        self.reconcile=missing
        with self.assertRaises(ValueError):
            self.resume()
        self.assert_frozen()

    def test_post_missing_manager(self):
        fn=self.reconcile
        def missing(*args):
            result=fn(*args)
            result["matched"].pop("manager",None)
            return result
        self.reconcile=missing
        with self.assertRaises(ValueError):
            self.resume()
        self.assert_frozen()

    def test_post_close_delegation(self):
        fn=self.reconcile
        attempts=[]
        def delegated(*args):
            result=fn(*args)
            if "manager" in args[4] and args[2]==self.event:
                attempts.append(self.tick)
                if len(attempts)==1:
                    return {"idle":False}
                if len(attempts)==2:
                    self.ids["manager"]="f"*64
                if len(attempts)==3:
                    result["chain"]["manager"].insert(0,self.matches["01","manager"])
            return result
        self.reconcile=delegated
        with self.assertRaisesRegex(ValueError,"expired"):
            self.resume()
        self.assertEqual(len(attempts),3)
        receipt=self.read(self.work/"01-closed.json")
        self.assertEqual(receipt["turns"]["manager"],"f"*64)
        self.assertEqual(receipt["matched"],{k:self.matches["01",k] for k in self.n.ROLES[:3]})
        self.assertTrue((self.root/"events/02/finished.json").exists())

    def test_prior_closed_and_candidate(self):
        # Rebuild another independent run with a completed review followed by
        # a candidate interrupted on its second hop.
        n=self.n
        old=self.root
        self.root=old.parent/"again"
        self.root.mkdir(mode=0o700)
        (self.root/"events").mkdir(mode=0o700)
        for f in (*n.FILES,"pins.json"):
            p=self.root/f
            p.write_bytes((old/f).read_bytes())
            p.chmod(0o700 if f=="night" else 0o600)
        self.wall-=65
        self.tick-=65
        self.ids={k:n.digest(k.encode()) for k in n.ROLES}
        self.calls.clear()
        def second(*args):
            reply=self.scout(*args)
            if args[2]==2:
                reply["status"]=reply["diag"]["ceo"]="candidate"
            return reply
        def send(*args):
            keep=self.ids["worker"]
            result=self.queue(*args)
            self.ids["worker"]="c"*64 if "02"==args[2][-2:] and args[1]=="liaison" else keep
            return result
        n.scout=second
        n.queue=send
        with self.assertRaisesRegex(ValueError,"wrong_turn"):
            n.main(self.root,"run")
        state=r.preflight(n,self.root)
        self.assertEqual(state,dict(event="02",route="candidate",prefix=["ceo","liaison"],seen=2,reviewer="ceo"))
        self.sent.clear()
        with self.assertRaisesRegex(ValueError,"expired"):
            self.resume()
        self.assertEqual(self.sent,[("02","manager","c")])
