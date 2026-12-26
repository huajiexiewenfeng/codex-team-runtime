"""One foreground handoff. Only the next recipient has to be available."""
import fcntl
import os
from pathlib import Path

import personal_resume as prior


def _snapshot(n, data):
    prior._turns(n,data["turns"])
    busy=data["busy"]
    n.require(type(busy) is list and len(set(busy))==len(busy) and set(busy)<=set(n.ROLES))
    return dict(turns=data["turns"].copy(), busy=busy.copy())


def _direct(n, scout, lab, seq, seen):
    data, hashes, _, token=scout.sample(lab,seq,wide=True)
    result=dict(seq=seq,status="direct",file=data["file"],sha256=hashes[data["file"]],sample=token)
    record=n.observation(result,seq)
    n.require(record==result)
    record["local_inference"]=False
    if "scout:"+token in scout.history(lab).splitlines() or token in seen:
        record["reason"]="seen"
    seen.add(token)
    return record


def resume(n, chain, root, work, guard, templates, scout):
    n.directory(work)
    fd = os.open(n.directory(root), os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        n.require(not any(work.iterdir()), "blocked")
        n.save(work/"once.json",dict(at=n.time.time()))
        try:
            _run(n,chain,root,work,guard,templates,scout)
        except Exception as exc:
            n.save(work/"exit.json",dict(at=n.time.time(),status=n.reason_for(exc)))
            raise
    finally:
        os.close(fd)


def _run(n, chain, root, work, guard, templates, scout):
    guard()
    w,pins,event,scan,intents,messages,roles,route,seen,reviewer = prior._audit(n,root)
    cfg = w.cfg
    n.require(event.name=="03" and tuple(roles)==("ceo","liaison","manager"))
    n.require(set(templates)==set(roles) and len(set(templates.values()))==3 and
              all(type(t) is str and t.count("{event}")==1 and chr(0) not in t for t in templates.values()))
    templates=templates.copy()

    def check():
        guard()
        return w.guard()

    def wait(seconds):
        check()
        target=w.tick+seconds
        while w.tick<target:
            w.pause(min(15,target-w.tick))
            check()

    def verify_files():
        n.directory(event)
        for path, sha in pins.items():
            n.require(n.digest(n.private(path))==sha,"changed")
        check()

    def write(name, obj):
        path = event/(name+".json")
        n.save(path,obj)
        pins[path] = n.digest(n.encode(obj))

    def quota():
        n.require(n.sample(cfg,False,check())["allow"] is True,"blocked")
        check()

    def snapshot():
        data=_snapshot(n,chain.snapshot(n,cfg,check()))
        check()
        return data

    def clean_tail():
        for name in ("finished","closed","manager"):
            n.require(not os.path.lexists(event/(name+".json")),"premature")
        for r in n.ROLES[:3]:
            if r not in intents:
                for suffix in ("","-intent","-transport","-verified"):
                    n.require(not os.path.lexists(event/(r+suffix+".json")),"premature")

    def proof(closing=False):
        while True:
            verify_files()
            if not closing:
                clean_tail()
            answer=chain.reconcile(n,cfg,event,scan,intents,messages,check(),templates)
            verify_files()
            if answer=={"idle":False} and answer["idle"] is False:
                wait(15)
                continue
            _snapshot(n,answer)
            hits=answer["matched"]
            n.require(answer["idle"] is True and set(hits)==set(intents)
                      and len(set(hits.values()))==len(hits) and set(answer["chain"])==set(n.ROLES))
            for r,turn in hits.items():
                n.require(prior._hash(turn) and turn!=intents[r]["turns"][r],"wrong_turn")
                vp=event/(r+"-verified.json")
                if vp in pins:
                    n.require(n.parse(n.private(vp))["turn"]==turn,"wrong_turn")
            return answer

    def send(role, anchor):
        while True:
            quota()
            current=proof()
            n.require(current["matched"]==anchor["matched"],"wrong_turn")
            if role not in current["busy"]:
                quota()
                final=snapshot()
                if role not in final["busy"] and final["turns"][role]==current["turns"][role]:
                    break
            if not intents:
                return False  # still uncommitted: choose again from both researchers
            wait(15)
        if not intents:
            save_result(role)
        verify_files()
        clean_tail()
        text=messages[role]
        n.require(check()>2,"expired")
        intent=dict(at=w.wall,**final,message=n.digest(text.encode()),
                    target=n.digest(cfg["threads"][role].encode()),**{route:pins[event/(route+".json")]})
        write(role+"-intent",intent)
        intents[role]=intent
        verify_files()
        clean_tail()
        n.require(not os.path.lexists(event/(role+".json")),"premature")
        tx=n.queue(cfg,role,text,check())
        write(role+"-transport",dict(tx,at=n.time.time()))
        n.require(type(tx["exitCode"]) is int and tx["exitCode"]==0,"unknown")

        return True

    def save_result(first):
        write("result",dict(record,at=w.wall,route=route,first_role=first))
        n.save(work/(event.name+"-scan.json"),dict(at=w.wall,tick=w.tick,route=route))

    def close(anchor):
        send("manager",anchor)
        while not os.path.lexists(event/"closed.json"):
            wait(15)
        w.wait_closed(event)
        ack=prior._read(n,event/"closed.json",pins)
        n.require(ack==dict(event=event.name,closed=True) and ack["closed"] is True,"not_closed")
        answer=proof(closing=True)
        n.require(all(answer["matched"][k]==v for k,v in anchor["matched"].items()),"wrong_turn")
        write("finished",dict(at=w.wall,status="closed"))
        n.save(work/(event.name+"-closed.json"),dict(at=w.wall,turns=answer["turns"],matched=answer["matched"]))

    anchor=proof()
    clean_tail()
    write("resume-proof",dict(**anchor,messages={r:n.digest(t.encode()) for r,t in messages.items()}))
    write("liaison-verified",dict(at=w.wall,turn=anchor["matched"]["liaison"],
                                 receipt=pins[event/"liaison.json"],advance=True))
    n.save(work/"verified.json",dict(event=event.name,at=w.wall))
    close(anchor)
    seq=3
    while True:
        check()
        while w.wall-scan["at"]<300 or w.tick-scan["tick"]<300:
            wait(max(.05,300-w.wall+scan["at"],300-w.tick+scan["tick"]))
        quota()
        before=snapshot()
        seq+=1
        event=n.directory(root/"events")/("%02d"%seq)
        event.mkdir(mode=0o700)
        scan=dict(at=w.wall,allow=True,tick=w.tick,**before)
        pins={}
        write("scan",scan)
        route="none"
        if n.idle():
            result=n.scout(root,cfg,seq,check())
            record=n.observation(result,seq)
            if n.eligible(result,record,seen):
                route="review" if record["status"]=="quiet" else "candidate"
        else:
            record=_direct(n,scout,Path(cfg["lab"]),seq,seen)
            if "reason" not in record:
                route="review"
        check()
        first=None
        intents={}
        if route!="none":
            write(route,record if route=="review" else result)
            while True:
                available=snapshot()
                other="liaison" if reviewer=="ceo" else "ceo"
                first=next((r for r in (reviewer,other) if r not in available["busy"]),None)
                if first:
                    messages={r:templates[r].replace("{event}",str(event)) for r in (first,"manager")}
                    anchor=proof()
                    if first not in anchor["busy"] and send(first,anchor):
                        break
                wait(15)
        else:
            save_result(None)
            write("finished",dict(at=w.wall,status="no_send"))
            continue
        reviewer="liaison" if first=="ceo" else "ceo"
        receipt=event/(first+".json")
        while not os.path.lexists(receipt):
            wait(15)
            clean_tail()
        advance=prior._receipt(n,event,first,pins)
        answer=proof()
        write(first+"-verified",dict(at=w.wall,turn=answer["matched"][first],
                                   receipt=pins[receipt],advance=advance))
        if advance:
            close(answer)
        else:
            write("finished",dict(at=w.wall,status="quiet"))
