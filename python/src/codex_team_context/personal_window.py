"""Bounded foreground window. Only an authenticated Manager supplies dependencies."""
import fcntl
import os
import subprocess
from pathlib import Path

import personal_flow as flow
import personal_resume as prior


def run(n, chain, root, guard, scout):
    return _enter(n, chain, root, guard, scout, False)


def recover(n, chain, root, guard):
    return _enter(n, chain, root, guard, None, True)


def _enter(n, chain, root, guard, scout, restoring):
    fd = os.open(n.directory(root), os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        guard()
        cfg = n.parse(n.private(root/"config.json"))
        n.validate(cfg)
        day = cfg["day"]
        n.require(cfg["cloud"] and day["fresh_every"] == 1 and
                  day["interval_seconds"] in (300,1200) and
                  len({cfg["message"],cfg["manager_message"],cfg["liaison_message"],
                       day["liaison_first"],day["ceo_review"]}) == 5)
        w = n.Window(root,cfg)
        events = n.directory(root/"events")
        if restoring:
            once = n.parse(n.private(root/"once.json"))
            n.require(once["window"] == 1 and once["pins"] == w.original and
                      once["at"] <= w.wall and once["tick"] <= w.tick,"drift")
            w.base = once["at"]-once["tick"]
        w.guard()
        if not restoring:
            n.require(not any(events.iterdir()) and not os.path.lexists(root/"exit.json"),"blocked")
            n.save(root/"once.json",dict(window=1,pins=w.original,at=w.wall,tick=w.tick))
        session = _Session(n,chain,w,guard)
        if restoring:
            return session.restore()
        try:
            status = session.loop(scout)
        except Exception as exc:
            status = n.reason_for(exc)
            if isinstance(exc,ValueError) and str(exc) in {
                "unexpected_target","wrong_order","stale_snapshot","event_collision",
                "missing_target","missing_anchor","chain_gap","overlap","unmarked_crossing",
                "duplicate","duplicate_message","incomplete_summary","thread_status","not_completed",
            }:
                status = str(exc)
            if isinstance(exc, _Unavailable):
                status = "read_unavailable"
            n.save(root/"exit.json",dict(status=status,stage=session.stage,at=n.time.time(),
                                         tick=n.continuous(),tail=session.tail))
            raise
        n.save(root/"exit.json",dict(status=status,at=w.wall))
        return status
    finally:
        os.close(fd)


class _Unavailable(RuntimeError):
    pass


class _Session:
    def __init__(self,n,chain,w,guard):
        self.n,self.chain,self.w,self.guard = n,chain,w,guard
        self.cfg,self.root = w.cfg,w.root
        self.stage,self.tail = "start",None
        self.pins = {self.root/"once.json":n.digest(n.private(self.root/"once.json"))}

    def check(self):
        self.guard()
        left = self.w.guard()
        for path,digest in self.pins.items():
            self.n.require(self.n.digest(self.n.private(path)) == digest,"changed")
        return self.w.guard()

    def wait(self, duration=15):
        self.check()
        self.w.pause(duration)
        self.check()

    def save(self,name,obj):
        path = self.event/(name+".json")
        self.n.save(path,obj)
        self.pins[path] = self.n.digest(self.n.encode(obj))

    def probe(self,fn,*args):
        # Only read calls are retried. Chain mismatches never enter this path.
        closing = self.stage=="closed_proof"
        for attempt in range(8 if closing else 3):
            left = self.check()
            if closing and self.w.tick-self.tail_start>=300:
                raise _Unavailable(self.stage)
            try:
                result = fn(self.n,self.cfg,*args,left)
            except (OSError,subprocess.TimeoutExpired,ValueError) as exc:
                if closing:
                    if not (isinstance(exc,(TimeoutError,ConnectionError,EOFError,subprocess.TimeoutExpired))
                            or (type(exc) is ValueError and str(exc)=="read_disconnected")):
                        raise
                    self.disconnects+=1
                    if self.disconnects>=8:
                        raise _Unavailable(self.stage) from None
                    self.wait(5)
                    continue
                if isinstance(exc,ValueError) and str(exc) not in ("unverified","proxy_exit","deadline","read_disconnected"):
                    raise
                if attempt==2:
                    raise _Unavailable(self.stage) from None
                self.wait(5)
                continue
            self.check()
            return result

    def quota(self):
        data = self.probe(lambda n,cfg,left:n.sample(cfg,False,left))
        self.n.require(data["allow"] is True,"blocked")

    def snapshot(self):
        return flow._snapshot(self.n,self.probe(self.chain.snapshot))

    def route(self,first):
        cfg = self.cfg
        self.n.require(first in ("ceo","liaison"))
        templates = (dict(ceo=cfg["message"],liaison=cfg["liaison_message"])
                     if first=="ceo" else dict(liaison=cfg["day"]["liaison_first"]))
        templates["manager"] = cfg["manager_message"]
        self.messages = {r:t.replace("{event}",str(self.event)) for r,t in templates.items()}
        self.intents,self.matched = {},{}

    def proof(self):
        n = self.n
        unstable=0
        pending=None
        while unstable<5:
            result = self.probe(self.chain.reconcile_window,self.event,self.scan,self.intents,self.messages)
            if self.stage=="closed_proof" and result.get("idle") is False and "pending" in result:
                hits=result["pending"]
                n.require(set(hits)==set(self.intents) and all(hits[r]==h for r,h in self.matched.items())
                          and prior._hash(hits["manager"]) and pending in (None,hits["manager"]),"wrong_turn")
                pending=hits["manager"]
                self.wait()
                continue
            if result=={"idle":False} and result["idle"] is False:
                unstable+=1
                self.wait()
                continue
            flow._snapshot(n,result)
            hits = result["matched"]
            n.require(result["idle"] is True and set(result["chain"])==set(n.ROLES)
                      and set(hits)==set(self.intents) and len(set(hits.values()))==len(hits)
                      and all(prior._hash(h) and h!=self.intents[r]["turns"][r]
                              and self.matched.get(r,h)==h for r,h in hits.items()),"wrong_turn")
            n.require(pending is None or pending==hits["manager"],"wrong_turn")
            self.matched = hits.copy()
            return result
        raise _Unavailable(self.stage)

    def clear(self):
        for role in self.n.ROLES[:3]:
            if role not in self.intents:
                for suffix in (".json",".md","-verified.json","-intent.json","-transport.json"):
                    self.n.require(not os.path.lexists(self.event/(role+suffix)),"premature")
        for name in ("closed","finished","resume-proof","tail"):
            self.n.require(not os.path.lexists(self.event/(name+".json")),"premature")

    def ready(self,role):
        self.stage = role+"_gate"
        self.clear()
        self.quota()
        first = self.proof()
        if role in first["busy"]:
            return None
        self.quota()
        final = self.snapshot()
        if role not in final["busy"] and final["turns"][role]==first["turns"][role]:
            return final

    def send(self,role,snap):
        n,w = self.n,self.w
        self.clear()
        text = self.messages[role]
        n.require(self.check()>2,"expired")
        intent = dict(at=w.wall,**snap,message=n.digest(text.encode()),
                      target=n.digest(self.cfg["threads"][role].encode()),
                      candidate=self.pins[self.event/"candidate.json"])
        self.save(role+"-intent",intent)
        self.intents[role]=intent
        self.stage=role+"_transport_unknown"
        self.clear()
        n.require(not os.path.lexists(self.event/(role+".json")),"premature")
        tx=n.queue(self.cfg,role,text,self.check())
        self.save(role+"-transport",dict(tx,at=n.time.time()))
        n.require(type(tx["exitCode"]) is int and tx["exitCode"]==0 and
                  all(prior._hash(tx[k+"_sha256"]) for k in ("stdout","stderr")),"unknown")
        self.stage=role+"_receipt"
        path=self.event/("closed.json" if role=="manager" else role+".json")
        while not os.path.lexists(path):
            self.wait()
        self.check()
        if role=="manager":
            self.seal()
            return False
        advance=prior._receipt(n,self.event,role,self.pins)
        evidence=None
        if advance:
            note=self.event/(role+".md")
            raw=n.private(note)
            n.require(len(raw)<=8192 and raw.decode().strip(),"invalid_receipt")
            evidence=self.pins[note]=n.digest(raw)
        self.clear()
        self.proof()
        self.save(role+"-verified",dict(at=w.wall,advance=advance,turn=self.matched[role],
                                       receipt=self.pins[path],evidence=evidence))
        if not advance:
            self.save("finished",dict(at=w.wall,status="quiet"))
        return advance

    def seal(self):
        n=self.n
        ack=prior._read(n,self.event/"closed.json",self.pins)
        n.require(ack==dict(event=self.event.name,closed=True) and ack["closed"] is True,"not_closed")
        self.check()
        files={p.name:h for p,h in self.pins.items() if p.parent==self.event}
        self.save("tail",dict(event=self.event.name,files=files,once=self.pins[self.root/"once.json"],
                              at=self.w.wall,tick=self.w.tick))
        self.tail=self.pins[self.event/"tail.json"]
        self.stage="closed_proof"
        self.finish()

    def finish(self):
        self.check()
        self.tail_start=self.w.tick
        self.disconnects=0
        answer=self.proof()
        self.check()
        self.save("resume-proof",dict(**answer,messages={r:self.n.digest(t.encode())
                                                        for r,t in self.messages.items()}))
        self.check()
        self.save("finished",dict(status="closed",at=self.w.wall))
        self.tail=None
        self.stage="interval"

    def restore(self):
        n,w=self.n,self.w
        end=prior._read(n,self.root/"exit.json",self.pins)
        n.require(end.get("stage")=="closed_proof" and end["status"]=="read_unavailable","blocked")
        events=self.root/"events"
        seq=len(list(events.iterdir()))
        self.event=n.directory(events/("%02d"%seq))
        n.require(not any(os.path.lexists(self.event/name) for name in ("finished.json","resume-proof.json")),"blocked")
        tail=prior._read(n,self.event/"tail.json",self.pins)
        n.require(self.pins[self.event/"tail.json"]==end["tail"] and tail["event"]==self.event.name
                  and tail["once"]==self.pins[self.root/"once.json"],"changed")
        n.require(w.start<=tail["at"]<=end["at"]<=w.wall and tail["tick"]<=end["tick"]<=w.tick
                  and all(abs(x["at"]-x["tick"]-w.base)<5 for x in (tail,end)),"clock")
        for name,digest in tail["files"].items():
            n.require(Path(name).name==name and name not in (".","..","tail.json"))
            self.pins[self.event/name]=digest
        self.check()

        def read(name):
            path=self.event/(name+".json")
            n.require(path in self.pins,"changed")
            return n.parse(n.private(path))

        self.scan=read("scan")
        result=read("result")
        self.route(result["first_role"])
        n.require(result["route"]==result["status"]=="candidate" and result["seq"]==seq)
        for role,text in self.messages.items():
            intent=read(role+"-intent")
            tx=read(role+"-transport")
            n.require(intent["candidate"]==self.pins[self.event/"candidate.json"] and
                      intent["message"]==n.digest(text.encode()) and type(tx["exitCode"]) is int
                      and tx["exitCode"]==0 and intent["at"]<=tx["at"]<=tail["at"],"changed")
            self.intents[role]=intent
            if role!="manager":
                vp=read(role+"-verified")
                n.require(read(role)==dict(event=self.event.name,next=True) and vp["advance"] is True
                          and vp["receipt"]==self.pins[self.event/(role+".json")]
                          and vp["evidence"]==self.pins[self.event/(role+".md")],"invalid_receipt")
                self.matched[role]=vp["turn"]
        n.require(read("closed")==dict(event=self.event.name,closed=True),"not_closed")
        self.stage="closed_proof"
        self.finish()
        return "recovered_closed"

    def loop(self,scout):
        n,w,cfg=self.n,self.w,self.cfg
        interval=cfg["day"]["interval_seconds"]
        limit=cfg["max_wakes"]
        seen=set()
        preferred="ceo"
        lab=Path(cfg["lab"])
        wide=cfg["day"].get("intensive") is True
        wakes=0
        self.wait(35)
        for seq in range(1,289):
            if limit is not None and wakes>=limit:
                return "limit"
            if seq>1:
                self.check()
                while w.wall-self.scan["at"]<interval or w.tick-self.scan["tick"]<interval:
                    self.wait(min(15,max(.05,interval-w.wall+self.scan["at"],interval-w.tick+self.scan["tick"])))
            self.stage="scan"
            self.quota()
            before=self.snapshot()
            self.event=n.directory(self.root/"events")/("%02d"%seq)
            self.event.mkdir(mode=0o700)
            self.pins={self.root/"once.json":self.pins[self.root/"once.json"]}
            self.scan=dict(at=w.wall,tick=w.tick,allow=True,**before)
            self.save("scan",self.scan)
            first=None
            if not n.idle():
                data,hashes,_,token=scout.sample(lab,seq,wide=wide)
                record=n.observation(dict(status="direct",seq=seq,file=data["file"],
                                          sha256=hashes[data["file"]],sample=token),seq)
                n.require("sample" in record)
                record["local_inference"]=False
                if token in seen or "scout:"+token in scout.history(lab).splitlines():
                    record["reason"]="seen"
                seen.add(token)
            else:
                result=n.scout(self.root,cfg,seq,self.check())
                record=n.observation(result,seq)
                if n.eligible(result,record,seen) and record["status"]=="candidate":
                    data,hashes,lines,token=scout.sample(lab,seq,wide=wide)
                    n.require(token==record["sample"] and data["file"]==record["file"]
                              and hashes==result["evidence"] and hashes[data["file"]]==record["sha256"]
                              and result["roles"]==(["ceo","liaison"] if seq%2 else ["liaison","ceo"]),"changed")
                    scout.parse(n.encode({k:result[k] for k in ("issue","check","line")}).decode(),lines)
                    if "scout:"+token not in scout.history(lab).splitlines():
                        available=self.snapshot()
                        other="liaison" if preferred=="ceo" else "ceo"
                        for role in (preferred,other):
                            if role in available["busy"]:
                                continue
                            self.route(role)
                            snap=self.ready(role)
                            if snap:
                                first=role
                                break
            self.check()
            self.save("result",dict(record,at=w.wall,first_role=first,route="candidate" if first else "none"))
            if not first:
                self.save("finished",dict(at=w.wall,status="no_send"))
                continue
            self.save("candidate",result)
            wakes+=1
            preferred="liaison" if first=="ceo" else "ceo"
            for role in self.messages:
                if role!=first:
                    snap=self.ready(role)
                    while not snap:
                        self.wait()
                        snap=self.ready(role)
                if not self.send(role,snap):
                    break
        return "limit"
