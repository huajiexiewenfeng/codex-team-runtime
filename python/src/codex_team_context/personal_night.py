"""A single bounded foreground session. No model calls from the relay."""
import base64
import hashlib
import json
import math
import os
from pathlib import Path
import re
import select
import struct
import subprocess as sp
import sys
import ctypes
import stat
import tempfile
import time
from datetime import datetime, timezone
from decimal import Decimal
CAP=1<<20
Stop=ValueError
UUID=r'[a-f0-9]{8}(-[a-f0-9]{4}){3}-[a-f0-9]{12}'
def left(deadline):
    remain=deadline-time.monotonic()
    require(remain>0,'deadline')
    return remain

class WebSocket:
    def __init__(self,p,deadline):
        self.rx,self.tx=p.stdout.fileno(),p.stdin.fileno()
        self.deadline=deadline
        self.buf=bytearray()
        os.set_blocking(self.tx,False)

    def write(self,data):
        while data:
            require(select.select([], [self.tx], [], left(self.deadline))[1],'proxy_timeout')
            n=os.write(self.tx,data)
            require(n>0,'proxy_eof')
            data=data[n:]

    def read(self,n):
        while len(self.buf)<n:
            require(select.select([self.rx],[],[],left(self.deadline))[0],'proxy_timeout')
            b=os.read(self.rx,65536)
            require(b,'proxy_eof')
            self.buf.extend(b)
        result=bytes(self.buf[:n])
        del self.buf[:n]
        return result

    def upgrade(self):
        key=base64.b64encode(os.urandom(16)).decode()
        self.write(('GET / HTTP/1.1\r\nHost: localhost\r\nConnection: Upgrade\r\n'
                    'Upgrade: websocket\r\nSec-WebSocket-Version: 13\r\n'
                    f'Sec-WebSocket-Key: {key}\r\n\r\n').encode())
        head=bytearray()
        while not head.endswith(b'\r\n\r\n'):
            require(len(head)<16384,'headers')
            head.extend(self.read(1))
        lines=head.decode('ascii').split('\r\n')
        require(lines[0].split()[:2]==['HTTP/1.1','101'],'upgrade')
        fields={k.lower():v.strip() for k,v in (l.split(':',1) for l in lines[1:] if l)}
        accept=hashlib.sha1((key+'258EAFA5-E914-47DA-95CA-C5AB0DC85B11').encode()).digest()
        require(fields.get('sec-websocket-accept')==base64.b64encode(accept).decode()
                and fields.get('upgrade','').lower()=='websocket'
                and 'upgrade' in fields.get('connection','').lower().split(', '),'handshake')

    def send(self,op,body):
        size=len(body)
        require(size<=CAP,'oversize')
        length=bytes([128+size]) if size<126 else (struct.pack('!BH',254,size)
                if size<65536 else struct.pack('!BQ',255,size))
        mask=os.urandom(4)
        self.write(bytes([128+op])+length+mask+bytes(v^mask[i%4] for i,v in enumerate(body)))

    def receive(self):
        msg=bytearray()
        started=False
        for _ in range(128):
            a,b=self.read(2)
            require(not (a&112 or b&128),'frame')
            op=a&15
            size=b if b<126 else int.from_bytes(self.read(2 if b==126 else 8),'big')
            require(size+len(msg)<=CAP,'oversize')
            if op>=8:
                require(a&128 and size<=125 and op in (8,9,10),'control')
                data=self.read(size)
                if op==8:
                    self.send(8,data)
                    raise Stop('proxy_closed')
                if op==9:
                    self.send(10,data)
                continue
            require(op==(0 if started else 1),'fragment')
            started=True
            msg.extend(self.read(size))
            if a&128:
                return parse(msg)
        raise Stop('fragment_limit')

    def rpc(self,i,method,params):
        self.send(1,encode(dict(id=i,method=method,params=params)))
        for _ in range(32):
            data=self.receive()
            if 'id' not in data:
                continue
            require(type(data['id']) is int and data['id']==i and 'result' in data
                    and 'error' not in data,'rpc')
            return data['result']
        raise Stop('notification_limit')


CLI = "/Applications/ChatGPT.app/Contents/Resources/codex-cli/CodexCLI.app/Contents/MacOS/codex"
ROLES = ("ceo","liaison","manager","worker","dynamic")
FILES = ("night","personal_scout.py","local_models.py","config.json")


def require(ok, reason="invalid"):
    if not ok:
        raise Stop(reason)


def encode(obj):
    return json.dumps(obj, ensure_ascii=False, allow_nan=False).encode()


def unique(pairs):
    require(len(pairs)==len(dict(pairs)))
    return dict(pairs)


def parse(raw):
    return json.loads(raw.decode(),object_pairs_hook=unique)


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def private(path,mode=0o600):
    s=path.lstat()
    require(path.is_absolute() and path.resolve(strict=True)==path and s.st_uid==os.getuid())
    require(stat.S_IMODE(s.st_mode)==mode and stat.S_ISREG(s.st_mode) and s.st_nlink==1)
    require(s.st_size<=CAP)
    return path.read_bytes()


def directory(path):
    s=path.lstat()
    require(path.is_absolute() and path.resolve(strict=True)==path and s.st_uid==os.getuid())
    require(stat.S_ISDIR(s.st_mode) and stat.S_IMODE(s.st_mode)==0o700)
    return path


def save(path,obj):
    with tempfile.NamedTemporaryFile(dir=path.parent,delete=False) as f:
        tmp=Path(f.name)
        try:
            f.write(encode(obj))
            f.flush()
            os.fsync(f.fileno())
            os.link(tmp,path)
        finally:
            tmp.unlink(missing_ok=True)


def utc(value):
    d=datetime.strptime(value,"%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
    require(value==d.strftime("%Y-%m-%dT%H:%M:%SZ"))
    return d.timestamp()


def number(x):
    return type(x) in (int,float) and math.isfinite(x)


def amount(value):
    require(type(value) in (int,float,str) and re.fullmatch(r"[0-9]{1,30}(?:\.[0-9]{1,30})?",str(value)))
    return Decimal(str(value))


def validate(cfg):
    require(set(cfg)-{"day","min_balance","liaison_message","manager_message"}=={"start","end","lab","models","threads","cloud",
                                       "min_remaining","max_wakes","message"})
    require(0<utc(cfg["end"])-utc(cfg["start"])<=86400)
    ids=cfg["threads"]
    require(set(ids)==set(ROLES) and len(set(ids.values()))==5)
    require(all(re.fullmatch(UUID,v) and int(v.replace("-",""),16) for v in ids.values()))
    require(type(cfg["cloud"]) is bool)
    day=cfg.get("day",{})
    require(type(day) is dict)
    intensive=day.get("intensive") is True
    limit=cfg["max_wakes"]
    if intensive:
        require(limit is None)
    else:
        require(type(limit) is int and 0<=limit<=(12 if "day" in cfg else 3))
    if "day" in cfg:
        keys={"interval_seconds","fresh_every","liaison_first","ceo_review"}
        if intensive:
            keys.add("intensive")
        require("liaison_message" in cfg and set(day)==keys)
        interval,every=day["interval_seconds"],day["fresh_every"]
        require(type(interval) is int and type(every) is int)
        if intensive:
            require(interval==300 and every==1)
        else:
            require(1200<=interval<=3600 and every>0)
    require(number(cfg["min_remaining"]) and 0<=cfg["min_remaining"]<=100)
    if cfg.get("min_balance") is not None:
        amount(cfg["min_balance"])
    require(("liaison_message" in cfg)==("manager_message" in cfg))
    messages=[cfg[k] for k in ("message","liaison_message","manager_message") if k in cfg]
    if "day" in cfg:
        messages.extend([day["liaison_first"],day["ceo_review"]])
    for msg in messages:
        require(type(msg) is str and msg.count("{event}")==1 and "\0" not in msg and len(msg.encode())<=16000)
    lab=Path(cfg["lab"])
    require(lab.is_absolute() and lab.resolve(strict=True)==lab and lab.is_dir())
    models=directory(Path(cfg["models"]))
    require(not lab.is_relative_to(models) and not models.is_relative_to(lab))


def allowance(reply,cfg):
    if cfg.get("min_balance") is not None:
        limits=(reply.get("rateLimitsByLimitId") or {}).get("codex")
        if limits is None:
            limits=reply["rateLimits"]
            require(limits.get("limitId")=="codex")
        require(limits.get("limitId","codex")=="codex")
        credit=limits["credits"]
        return dict(mode="credits",allow=bool(cfg["cloud"] and credit["hasCredits"] is True
                    and limits["spendControlReached"] is False
                    and amount(credit["balance"])>amount(cfg["min_balance"])))
    limits=(reply.get("rateLimitsByLimitId") or {}).get("codex") or reply["rateLimits"]
    require(limits.get("limitId") in (None,"codex"))
    windows=[limits["primary"]]
    if limits.get("secondary") is not None:
        windows.append(limits["secondary"])
    used=[w["usedPercent"] for w in windows]
    require(all(number(x) and 0<=x<=100 for x in used))
    remaining=100-max(used)
    allow=(remaining>cfg["min_remaining"] and limits.get("rateLimitReachedType") is None
           and limits.get("spendControlReached") in (None,False))
    return dict(remaining=remaining,allow=bool(allow and cfg["cloud"]))


def sample(cfg,turns,seconds,follow=None):
    deadline=time.monotonic()+min(seconds,18)
    p=sp.Popen([CLI,"app-server","proxy"],stdin=sp.PIPE,stdout=sp.PIPE,stderr=sp.DEVNULL)
    try:
        ws=WebSocket(p,deadline)
        ws.upgrade()
        ws.rpc(1,"initialize",dict(clientInfo=dict(name="night_read",title="Night Read",version="1.0"),
                                   capabilities=dict(experimentalApi=True)))
        ws.send(1,encode(dict(method="initialized")))
        result=dict(allow=False)
        if cfg["cloud"]:
            result=allowance(ws.rpc(2,"account/rateLimits/read",{}),cfg)
        if turns:
            ids={}
            for i,role in enumerate(ROLES,3):
                data=ws.rpc(i,"thread/turns/list",dict(threadId=cfg["threads"][role],
                            itemsView="notLoaded",sortDirection="desc",limit=2 if role==follow else 1))["data"]
                row=data[0]
                a,b=row.get("startedAt"),row.get("completedAt")
                if not (row["status"]=="completed" and row["error"] is None and
                        number(a) and number(b) and 0<a<=b<=time.time() and
                        type(row["id"]) is str and row["id"]):
                    result["idle"]=False
                    if "day" not in cfg or follow:
                        break
                    # Only a verified active turn may yield. Check the other roles too.
                    result["active"]=(result.get("active",True) and row["status"]=="inProgress"
                                      and row["error"] is None and number(a) and 0<a<=time.time()
                                      and row["completedAt"] is None and type(row.get("id")) is str and bool(row["id"]))
                    continue
                ids[role]=digest(row["id"].encode())
                if role==follow:
                    result.update(started=a,previous=digest(data[1]["id"].encode()) if len(data)==2 else None)
            else:
                if len(ids)==len(ROLES):
                    result.update(idle=True,turns=ids)
        p.stdin.close()
        require(p.wait(timeout=left(deadline))==0)
        return result
    finally:
        if p.poll() is None:
            p.kill()
            p.wait()
        p.stdin.close()
        p.stdout.close()


def idle():
    raw=sp.check_output(["/usr/sbin/ioreg","-c","IOHIDSystem","-r","-d","1"],
                        timeout=4,stderr=sp.DEVNULL)
    return min(map(int,re.findall(rb'"HIDIdleTime"\s*=\s*([0-9]+)',raw)))>=180_000_000_000


def continuous():
    class Scale(ctypes.Structure):
        _fields_=[("numer",ctypes.c_uint32),("denom",ctypes.c_uint32)]
    lib=ctypes.CDLL(None)
    scale=Scale()
    require(lib.mach_timebase_info(ctypes.byref(scale))==0)
    lib.mach_continuous_time.restype=ctypes.c_uint64
    return lib.mach_continuous_time()*scale.numer/scale.denom/1e9


def pins(root):
    return {name:digest(private(root/name,0o700 if name=="night" else 0o600)) for name in FILES}


def scout(root,cfg,seq,seconds):
    args=["/usr/bin/python3","-IBS",str(root/"personal_scout.py"),cfg["lab"],cfg["models"],str(seq)]
    if cfg.get("day",{}).get("intensive") is True:
        args.append("--wide")
    p=sp.run(args,stdin=sp.DEVNULL,capture_output=True,cwd="/",
             env={"PATH":"/usr/bin:/bin"},timeout=min(600,seconds))
    require(p.returncode==0 and len(p.stdout)<=CAP)
    obj=parse(p.stdout)
    require(obj["status"] in ("candidate","quiet","busy","unavailable"))
    return obj


def queue(cfg,role,message,seconds):
    require(role in ROLES[:3],"target")
    p=sp.run([CLI,"queue","--thread",cfg["threads"][role],"--message",message],
             stdin=sp.DEVNULL,capture_output=True,timeout=min(seconds,15))
    return dict(exitCode=p.returncode,stdout_sha256=digest(p.stdout),stderr_sha256=digest(p.stderr))


def observation(result,seq):
    """Only the pinned scout supplies sample identities. Never log arbitrary diagnostics."""
    out=dict(status=result["status"],seq=seq)
    diag=result.get("diag")
    states=("skipped","busy","incomplete","invalid","quiet","candidate")
    stages=("input","sample","feedback","seen","health","chat","parse","verify","changed","complete")
    if (type(diag) is dict and diag.get("stage") in stages and
            all(diag.get(r) in states for r in ROLES[:2])):
        out["diag"]={k:diag[k] for k in ("stage","ceo","liaison")}
    line=result.get("lead_line")
    if result["status"]=="quiet" and type(line) is int and line>0:
        out["lead_line"]=line
    if result.get("reason") in ("seen","changed"):
        out["reason"]=result["reason"]
    if (type(result.get("seq")) is int and result["seq"]==seq and
            all(type(result.get(k)) is str and re.fullmatch("[0-9a-f]{64}",result[k])
                for k in ("sample","sha256")) and type(result.get("file")) is str and
            re.fullmatch(r"python/src/codex_team_context/[a-z_]+\.py",result["file"])):
        out.update({k:result[k] for k in ("sample","sha256","file")})
    return out


def eligible(result,record,seen):
    token=result.get("sample")
    if type(token) is not str or token in seen:
        return False
    seen.add(token)
    diag=record.get("diag",{})
    first,last=ROLES[:2] if record["seq"]%2 else ("liaison","ceo")
    return ("sample" in record and "reason" not in result and
            record["status"] in ("quiet","candidate") and diag.get("stage")=="complete"
            and diag[first] in ("quiet","candidate") and diag[last]==record["status"])


class Window:
    def __init__(self,root,cfg):
        self.root,self.cfg=root,cfg
        self.start,self.end=utc(cfg["start"]),utc(cfg["end"])
        self.wall,self.tick=time.time(),continuous()
        self.base=self.wall-self.tick
        self.seal=parse(private(root/"pins.json"))
        require(pins(root)==self.seal and digest(private(root/"config.json"))==digest(encode(cfg)))
        self.original=digest(encode(self.seal))

    def check(self,active=True):
        require(not os.path.lexists(self.root/"STOP"),"stopped")
        wall,tick=time.time(),continuous()
        require(tick>=self.tick and wall>=self.wall and abs(wall-tick-self.base)<5,"clock")
        self.wall,self.tick=wall,tick
        require(max(wall,self.base+tick)<self.end,"expired")
        if active:
            require(wall>=self.start,"early")
        return self.end-max(wall,self.base+tick)

    def guard(self):
        if "day" in self.cfg:
            require(os.environ.get("CODEX_THREAD_ID")==self.cfg["threads"]["manager"],"identity")
        require(self.seal==parse(private(self.root/"pins.json"))==pins(self.root),"drift")
        return self.check()

    def pause(self,seconds):
        target=self.tick+seconds
        while self.tick<target:
            left_seconds=self.check(False)
            time.sleep(max(0,min(5,target-self.tick,left_seconds)))

    def observe(self,follow=None):
        result=sample(self.cfg,True,self.guard(),follow)
        self.guard()
        return result

    def first_gate(self,before):
        if not self.cfg["cloud"] or not before["allow"]:
            return "local_only",None
        day="day" in self.cfg
        free=idle()
        if not free and not day:
            return "local_only",None
        after=self.observe()
        if not after["allow"]:
            return "not_sent",None
        if not after["idle"]:
            return ("active" if day and after.get("active") is True else "not_sent"),None
        if after["turns"]!=before["turns"]:
            return ("turn_changed" if day else "not_sent"),None
        if not free or not idle():
            return ("hid_busy" if day else "not_sent"),None
        return None,after

    def wait_closed(self,event):
        path=event/"closed.json"
        while not os.path.lexists(path):
            self.pause(15)
        directory(event)
        ack=parse(private(path))
        require(ack==dict(event=event.name,closed=True) and ack["closed"] is True,"not_closed")

    def deliver(self,event,snapshot,payload_hash,review=False,first="liaison"):
        cfg=self.cfg
        roles=ROLES[:3] if "liaison_message" in cfg else ("ceo",)
        messages={"ceo":cfg["message"],"liaison":cfg.get("liaison_message"),
                  "manager":cfg.get("manager_message")}
        if review and first=="liaison":
            roles=("liaison","ceo","manager")
            messages.update(liaison=cfg["day"]["liaison_first"],ceo=cfg["day"]["ceo_review"])
        payload=event/("review.json" if review else "candidate.json")
        proofs={}
        for role in roles:
            text=messages[role].replace("{event}",str(event))
            directory(event)
            require(snapshot["idle"] and snapshot["allow"] and cfg["cloud"],"blocked")
            require(not os.path.lexists(event/"closed.json") and
                    not os.path.lexists(event/(role+".json")),"premature")
            for path,pin in proofs.items():
                require(digest(private(path))==pin,"changed")
            require(digest(private(payload))==payload_hash,"changed")
            require(self.guard()>2,"expired")
            sent=self.wall
            intent=event/(role+"-intent.json")
            save(intent,dict(at=sent,turns=snapshot["turns"],message=digest(text.encode()),
                             target=digest(cfg["threads"][role].encode()),**{("review" if review else "candidate"):payload_hash}))
            # The durable intent consumes this hop even if the transport result is lost.
            result=queue(cfg,role,text,self.guard())
            save(event/(role+"-transport.json"),dict(result,at=time.time()))
            require(result["exitCode"]==0,"unknown")
            if role==roles[-1]:
                self.wait_closed(event)
                self.guard()
                save(event/"finished.json",dict(at=self.wall,status="closed"))
                return
            receipt=event/(role+".json")
            while True:
                self.pause(15)
                directory(event)
                require(not os.path.lexists(event/"closed.json"),"premature")
                if not os.path.lexists(receipt):
                    continue
                raw=private(receipt)
                ack=parse(raw)
                require(set(ack)=={"event","next"} and ack["event"]==event.name
                        and type(ack["next"]) is bool,"invalid_receipt")
                current=self.observe(role)
                if not current["idle"] or current["turns"]==snapshot["turns"]:
                    continue
                before=snapshot["turns"]
                require(current["previous"]==before[role] and current["started"]>=int(sent)
                        and current["turns"][role]!=before[role]
                        and all(current["turns"][r]==before[r] for r in ROLES if r!=role),"wrong_turn")
                require(private(receipt)==raw,"changed")
                proofs[receipt]=digest(raw)
                save(event/(role+"-verified.json"),dict(at=self.wall,turn=current["turns"][role],
                                                       receipt=proofs[receipt],advance=ack["next"]))
                if not ack["next"]:
                    save(event/"finished.json",dict(at=self.wall,status="quiet"))
                    return
                snapshot=current
                break

    def run(self):
        cfg=self.cfg
        require(os.environ.get("CODEX_THREAD_ID")==cfg["threads"]["manager"],"identity")
        directory(self.root/"events")
        self.check(False)
        save(self.root/"once.json",dict(at=self.wall,tick=self.tick,pins=self.original))
        self.started=True
        require(not any((self.root/"events").iterdir()))
        self.pause(max(35,self.start-self.wall))
        # Continuous time can reach its target just before the UTC start.
        while self.wall<self.start:
            self.pause(max(0.05,self.start-self.wall))
        day=cfg.get("day")
        interval=day["interval_seconds"] if day else 3600
        seen=set()
        intensive=cfg["max_wakes"] is None  # validated opt-in only
        reviewer="liaison"
        seq=wakes=fresh=0
        while intensive or seq<math.ceil(86400/interval):
            seq+=1
            if not intensive and cfg["cloud"] and wakes>=cfg["max_wakes"]:
                return "limit"
            while True:
                self.guard()
                if idle():
                    before=self.observe()
                    if before["idle"] and idle():
                        break
                self.pause(120)
            self.guard()
            event=directory(self.root/"events")/("%02d"%seq)
            event.mkdir(mode=0o700)
            scan=dict(at=self.wall,turns=before["turns"],allow=before["allow"])
            if intensive:
                scan["tick"]=self.tick
            save(event/"scan.json",scan)
            remaining=self.guard()
            start_wall,start_tick=self.wall,self.tick
            result=scout(self.root,cfg,seq,remaining)
            self.guard()
            record=observation(result,seq)
            route="none"
            if not day or eligible(result,record,seen):
                if record["status"]=="candidate":
                    route="candidate"
                elif day:
                    fresh+=1
                    if fresh%day["fresh_every"]==0:
                        route="review"
            first=reviewer if route=="review" else "ceo" if route=="candidate" else None
            outcome=dict(record,at=self.wall,route=route)
            if intensive:
                outcome["first_role"]=first
            save(event/"result.json",outcome)
            if route=="none":
                save(event/"finished.json",dict(at=self.wall,status="no_send"))
            else:
                review=route=="review"
                payload=record if review else result
                save(event/(route+".json"),payload)
                block,after=self.first_gate(before)
                if block in ("local_only","not_sent"):
                    save(event/"finished.json",dict(at=self.wall,status=block))
                    return block
                if block:
                    directory(event)
                    require(not any(event.glob("*-intent.json")),"unknown")
                    self.guard()
                    save(event/"finished.json",dict(at=self.wall,status="not_sent",reason=block))
                else:
                    self.deliver(event,after,digest(encode(payload)),review,first)
                    if intensive and review:
                        reviewer="ceo" if first=="liaison" else "liaison"
                    wakes+=1
                    if not intensive and wakes>=cfg["max_wakes"]:
                        return "limit"
            self.guard()
            if not intensive:
                start_wall,start_tick=self.wall,self.tick
            while self.wall-start_wall<interval or self.tick-start_tick<interval:
                self.pause(max(0.05,interval-(self.wall-start_wall),interval-(self.tick-start_tick)))
        return "limit"


def main(root,command):
    directory(root)
    cfg=parse(private(root/"config.json"))
    validate(cfg)
    window=Window(root,cfg)
    if command=="run":
        try:
            state=window.run()
        except Exception as exc:
            if getattr(window,"started",False):
                save(root/"exit.json",dict(at=time.time(),status=reason_for(exc)))
            raise
        save(root/"exit.json",dict(at=time.time(),status=state))
        return dict(ok=True,status=state)
    require(command in ("probe","quota"))
    if os.path.lexists(root/"once.json"):
        anchor=parse(private(root/"once.json"))
        require(anchor["pins"]==window.original and anchor["tick"]<=window.tick
                and anchor["at"]<=window.wall and abs(anchor["at"]-anchor["tick"]-window.base)<5,"clock")
    remaining=window.check(False)
    answer=sample(cfg,command=="probe",remaining)
    window.check(False)
    answer.pop("turns",None)
    answer["allow"]=bool(answer["allow"] and window.wall>=window.start)
    return dict(ok=True,**answer)


def reason_for(exc):
    reason=str(exc) if type(exc) is Stop else ""
    known=("stopped","clock","expired","early","drift","identity","wrong_turn","changed",
           "not_closed","blocked","unknown","invalid_receipt","premature","deadline")
    return reason if reason in known else "unavailable"


if __name__=="__main__":
    os.umask(0o077)
    try:
        require(sys.flags.isolated and sys.flags.no_site and len(sys.argv)==2)
        output=main(Path(__file__).absolute().parent,sys.argv[1])
    except Exception as exc:
        output=dict(ok=False,allow=False,error=reason_for(exc))
    print(json.dumps(output),flush=True)
    sys.exit(0 if output["ok"] else 1)
