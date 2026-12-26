"""Synthetic foreground session, production chain validation, no host or model."""
from pathlib import Path
import sys
import os
import io
import time
import tempfile
import unittest
from unittest.mock import patch
from uuid import uuid4

with patch.object(sys,"path",[str(Path(__file__).resolve().parents[1]/"src/codex_team_context"),*sys.path]):
    import personal_night as n
    import personal_flow_chain as chain
    import personal_window as window
    import personal_scout as scout


class WindowTest(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.project=Path(tmp.name).resolve()
        base=self.project/"validation/window"
        self.lab=base/"lab/source"
        self.lab.mkdir(parents=True)
        self.root=base/"run"
        self.events=self.root/"events"
        models=base/"models"
        for path in (self.root,self.events,models):
            path.mkdir(mode=0o700)
        code=self.lab/scout.PACKAGE
        code.mkdir(parents=True)
        for i,name in enumerate(scout.MODULES[:5]):
            (code/(name+".py")).write_text("value = %d\n"%i)
        self.cfg=dict(start="2026-01-01T00:00:00Z",end="2026-01-01T00:22:00Z",
                      lab=str(self.lab),models=str(models),threads={r:str(uuid4()) for r in n.ROLES},
                      cloud=True,min_remaining=25,max_wakes=None,message="first {event}",
                      liaison_message="verify {event}",manager_message="accept {event}",
                      day=dict(intensive=True,interval_seconds=300,fresh_every=1,
                               liaison_first="research {event}",ceo_review="unused {event}"))
        self.t=1000
        self.start=n.utc(self.cfg["start"])
        self.history={r:[] for r in n.ROLES}
        for r in n.ROLES:
            self.add(r,"anchor")
        self.sent=[]
        self.busy=set()
        self.idle=True
        self.outage=0
        self.advance=True
        self.allow=True
        self.mode="candidate"
        self.release=None
        self.scans=[]
        self.guard=lambda:None
        owner=self
        class Proxy:
            def __init__(self,*a,**kw):
                self.stdin,self.stdout=io.BytesIO(),io.BytesIO()
            def poll(self):return 0
            def wait(self,**kw):return 0
        class Socket:
            def __init__(self,*a):pass
            def upgrade(self):pass
            def send(self,*args):pass
            def rpc(self,i,method,args):return owner.rpc(method,args)
        for change in (patch.dict(os.environ,CODEX_THREAD_ID=self.cfg["threads"]["manager"]),
                       patch.object(chain,"time",self),patch.object(n.sp,"Popen",Proxy),
                       patch.multiple(n,WebSocket=Socket,time=self,continuous=lambda:self.t,
                                      idle=lambda:self.idle,sample=self.quota,scout=self.local,queue=self.send)):
            change.start()
            self.addCleanup(change.stop)

    monotonic=staticmethod(time.monotonic)

    def time(self):return self.start+self.t-1000

    def sleep(self,x):
        self.t+=x
        if self.release and self.t>=self.release:
            self.busy.clear()

    def add(self,role,text):
        self.history[role].insert(0,dict(id=str(uuid4()),status="completed",startedAt=self.time(),
            completedAt=self.time(),error=None,itemsView="summary",items=[
            dict(type="userMessage",content=[dict(type="text",text=text)]),dict(type="agentMessage")]))

    def rpc(self,method,args):
        if method=="initialize":return {}
        if self.sent and self.sent[-1][1]=="manager" and self.outage:
            self.outage-=1
            raise TimeoutError()
        role=next(k for k,v in self.cfg["threads"].items() if v==args["threadId"])
        if method=="thread/read":
            return {"thread":dict(id=args["threadId"],cwd=str(self.project),
                                  status=dict(type="active" if role in self.busy else "notLoaded"))}
        self.assertEqual(method,"thread/turns/list")
        start=int(args.get("cursor","0"))
        end=start+args["limit"]
        rows=self.history[role][start:end]
        if args["itemsView"]=="notLoaded":
            rows=[dict(row,items=[],itemsView="notLoaded") for row in rows]
        return dict(data=rows,nextCursor=str(end) if end<len(self.history[role]) else None)

    def quota(self,cfg,turns,seconds):
        self.assertFalse(turns)
        return dict(allow=self.allow)

    def local(self,root,cfg,seq,seconds):
        self.assertTrue(self.idle)
        self.scans.append(self.t)
        owner=self
        class Local:
            @staticmethod
            def health(models):return {r:dict(busy=False) for r in n.ROLES[:2]}
            @staticmethod
            def chat(*args,**kw):
                return '安静' if owner.mode=="quiet" else '{"line":1,"issue":"越界时多计","check":"比较零值和负值"}'
        return scout.scan(self.lab,Path(cfg["models"]),seq,Local,wide=bool(cfg["day"].get("intensive")))

    def send(self,cfg,role,text,left):
        event=Path(text.split()[-1])
        self.assertNotIn(role,self.busy)
        self.assertTrue((event/(role+"-intent.json")).exists())
        self.sent.append((event.name,role))
        self.add(role,text)
        if self.mode=="unknown":raise TimeoutError()
        if role=="manager":
            if self.mode=="duplicate":self.add(role,text)
            n.save(event/"closed.json",dict(event=event.name,closed=True))
        else:
            if self.advance and self.mode!="missing":
                note=event/(role+".md")
                note.write_text("独立核实对照，见合成例一")
                note.chmod(0o600)
            n.save(event/(role+".json"),dict(event=event.name,next=self.advance))
        return dict(exitCode=0,stdout_sha256="a"*64,stderr_sha256="b"*64)

    def start_run(self):
        n.save(self.root/"config.json",self.cfg)
        for f in n.FILES[:-1]:
            path=self.root/f
            path.write_text("fixture")
            path.chmod(0o700 if f=="night" else 0o600)
        n.save(self.root/"pins.json",n.pins(self.root))
        return self.again()

    def again(self):return window.run(n,chain,self.root,self.guard,scout)
    def restore(self):return window.recover(n,chain,self.root,self.guard)

    def expired(self):
        with self.assertRaisesRegex(ValueError,"expired"):self.start_run()

    def test_full(self):
        self.outage=2
        self.expired()
        self.assertEqual(self.sent[:5],[("01","ceo"),("01","liaison"),("01","manager"),
                                        ("02","liaison"),("02","manager")])
        self.assertTrue((self.events/"03/finished.json").is_file())
        self.assertTrue(all(b-a>=300 for a,b in zip(self.scans,self.scans[1:])))

    def test_tail(self):
        self.outage=8
        with self.assertRaises(window._Unavailable):self.start_run()
        self.assertFalse((self.events/"01/finished.json").exists())
        self.assertEqual(self.restore(),"recovered_closed")
        with self.assertRaises(ValueError):self.restore()
        with self.assertRaises(ValueError):self.again()
        self.assertEqual(len(self.sent),3)

    def test_tamper(self):
        self.outage=8
        with self.assertRaises(window._Unavailable):self.start_run()
        (self.events/"01/ceo.md").write_text("changed")
        with self.assertRaises(ValueError):self.restore()
        self.assertFalse((self.events/"01/finished.json").exists())

    def test_busy(self):
        self.busy={"ceo","worker","manager"}
        self.release=1090
        self.expired()
        self.assertEqual(self.sent[:2],[("01","liaison"),("01","manager")])

    def test_both_busy(self):
        self.busy={"ceo","liaison"}
        self.expired()
        self.assertFalse(self.sent)

    def test_1200(self):
        self.cfg["day"].pop("intensive")
        self.cfg["day"]["interval_seconds"]=1200
        self.cfg["max_wakes"]=2
        self.assertEqual(self.start_run(),"limit")
        self.assertGreaterEqual(self.scans[1]-self.scans[0],1200)

    def test_direct(self):
        self.idle=False
        self.expired()
        self.assertFalse(self.sent or self.scans)

    def test_quiet(self):
        self.mode="quiet"
        self.expired()
        self.assertFalse(self.sent)

    def test_missing(self):
        self.mode="missing"
        with self.assertRaises(FileNotFoundError):self.start_run()
        self.assertEqual(len(self.sent),1)

    def test_unknown(self):
        self.mode="unknown"
        with self.assertRaises(TimeoutError):self.start_run()
        with self.assertRaises(ValueError):self.again()
        with self.assertRaises(Exception):self.restore()
        self.assertEqual(len(self.sent),1)

    def test_duplicate(self):
        self.mode="duplicate"
        with self.assertRaisesRegex(ValueError,"unexpected_target"):self.start_run()
        self.assertFalse((self.events/"01/finished.json").exists())

    def test_no_credits(self):
        self.allow=False
        with self.assertRaisesRegex(ValueError,"blocked"):self.start_run()
        self.assertFalse(self.sent)

    def test_stop_after_ceo(self):
        def guard():
            if self.sent:(self.root/"STOP").touch()
        self.guard=guard
        with self.assertRaisesRegex(ValueError,"stopped"):self.start_run()
        self.assertEqual(len(self.sent),1)

    def test_duplicate_instance(self):
        import fcntl
        fd=os.open(self.root,os.O_DIRECTORY|os.O_RDONLY)
        try:
            fcntl.flock(fd,fcntl.LOCK_EX)
            with self.assertRaises(BlockingIOError):self.start_run()
        finally:
            os.close(fd)
        self.assertFalse(self.sent)

    def test_after_expiry(self):
        self.outage=8
        with self.assertRaises(window._Unavailable):self.start_run()
        self.t+=1400
        with self.assertRaisesRegex(ValueError,"expired"):self.restore()
        self.assertFalse((self.events/"01/finished.json").exists())

    def test_changed_binding(self):
        with patch.dict(os.environ,CODEX_THREAD_ID="other"):
            with self.assertRaisesRegex(ValueError,"identity"):self.start_run()
        self.assertFalse(self.sent)

    def test_same_inputs(self):
        # Evaluate two pairs through the old real flow after its required prefix.
        from test_personal_flow import Flow
        rows=[]
        for index in (1,2,3,3):
            self.mode="quiet" if index==2 else "candidate"
            rows.append(self.local(self.root,self.cfg,index,60))
        samples=[scout.sample(self.lab,i,wide=True) for i in (1,2,3,3)]
        baseline=[]
        for start in (0,2):
            old=Flow("test_rotation")
            try:
                old.setUp()
                old.advance=False
                old.n.idle=lambda: start!=0 or len(old.sent)>1
                old.sample=lambda lab,seq,wide:samples[start+seq-4]
                old.n.scout=lambda root,cfg,seq,seconds:dict(rows[start+seq-4],seq=seq)
                old.run_window()
                baseline.extend(int(event)-4+start for event,role,_ in old.sent if role!="manager")
            finally:
                old.doCleanups()
        self.advance=False
        self.cfg["end"]="2026-01-01T00:20:00Z"
        n.idle=lambda:self.t>1200
        n.scout=lambda root,cfg,seq,seconds:dict(rows[seq-1],seq=seq)
        with patch.object(scout,"sample",lambda lab,seq,wide:samples[seq-1]):
            self.expired()
        actual=[int(event)-1 for event,_ in self.sent]
        self.assertEqual((baseline,actual),([0,1,2],[2]))
        print("synthetic first hops [direct, quiet, candidate, duplicate]: old 3, new 1")

    def check_continued(self):
        self.expired()
        self.assertTrue((self.events/"01/finished.json").exists())
        self.assertTrue((self.events/"02/finished.json").exists())
        self.assertEqual(len(self.sent),len(set(self.sent)))
        self.assertEqual(self.sent.count(("01","manager")),1)

    def test_four_disconnects(self):
        self.outage=4
        self.check_continued()

    def test_busy_95_seconds(self):
        old=self.rpc
        def rpc(method,args):
            if len(self.sent)==3:
                row=self.history["manager"][0]
                if self.t<1130:
                    row.update(status="inProgress",completedAt=None)
                    self.busy.add("manager")
                elif "manager" in self.busy:
                    row.update(status="completed",completedAt=self.time())
                    self.busy.clear()
            return old(method,args)
        self.rpc=rpc
        self.check_continued()
        self.assertGreaterEqual(n.parse(n.private(self.events/"01/finished.json"))["at"],self.start+95+35)

    def test_stop_during_disconnects(self):
        self.outage=9
        def guard():
            if self.outage==5:(self.root/"STOP").touch()
        self.guard=guard
        with self.assertRaisesRegex(ValueError,"stopped"):self.start_run()
        self.assertEqual(len(self.sent),3)
        self.assertFalse((self.events/"01/finished.json").exists())

    def test_permanent_disconnect(self):
        self.outage=99
        with self.assertRaises(window._Unavailable):self.start_run()
        self.assertEqual(self.outage,91)
        self.assertEqual(len(self.sent),3)
        self.assertFalse((self.events/"02").exists())
