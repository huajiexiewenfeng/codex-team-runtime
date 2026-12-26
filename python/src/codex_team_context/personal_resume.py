"""Single-use continuation of an authenticated intensive window. No CLI."""
import fcntl
import os
import re


def _hash(v):
    return isinstance(v, str) and re.fullmatch("[a-f0-9]{64}", v)


def _turns(n, turns):
    n.require(set(turns) == set(n.ROLES) and all(map(_hash, turns.values()))
              and len(set(turns.values())) == len(n.ROLES), "wrong_turn")


def _route(n, cfg, event, first):
    messages = dict(ceo=cfg["message"], liaison=cfg["liaison_message"], manager=cfg["manager_message"])
    roles = n.ROLES[:3]
    if first == "liaison":
        roles = ("liaison", "ceo", "manager")
        messages.update(liaison=cfg["day"]["liaison_first"], ceo=cfg["day"]["ceo_review"])
    return roles, {r: messages[r].replace("{event}", str(event)) for r in roles}


def _read(n, path, pins):
    raw = n.private(path)
    obj = n.parse(raw)
    n.encode(obj)  # reject non-finite JSON; role receipts may have trailing whitespace
    pins[path] = n.digest(raw)
    return obj


def _receipt(n, event, role, pins):
    ack = _read(n, event/(role+".json"), pins)
    n.require(set(ack) == {"event", "next"} and ack["event"] == event.name
              and type(ack["next"]) is bool, "invalid_receipt")
    return ack["next"]


def _audit(n, root):
    pins = {}
    def read(path):
        return _read(n, path, pins)
    cfg = read(n.directory(root)/"config.json")
    n.validate(cfg)
    n.require(cfg.get("day", {}).get("intensive") is True and cfg["cloud"] is True)
    w = n.Window(root, cfg)
    once, end = read(root/"once.json"), read(root/"exit.json")
    n.require(set(once) == {"at","tick","pins"} and once["pins"] == w.original
              and set(end) == {"at","status"} and end["status"] == "wrong_turn")
    at, tick = once["at"], once["tick"]
    n.require(all(n.number(v) for v in (at, tick, end["at"])) and 0 <= tick <= w.tick
              and at <= end["at"] <= w.wall and w.start <= end["at"] < w.end, "clock")
    w.base = at-tick
    w.guard()
    events = n.directory(root/"events")
    count = len(list(events.iterdir()))
    n.require(1 <= count <= 288)
    seen, reviewer = set(), "liaison"
    prev_wall, prev_tick, last = at, tick, at
    for seq in range(1, count+1):
        event = n.directory(events/("%02d" % seq))
        scan, result = read(event/"scan.json"), read(event/"result.json")
        delay = 35 if seq == 1 else 300
        n.require(set(scan) == {"at","tick","turns","allow"} and type(scan["allow"]) is bool)
        _turns(n, scan["turns"])
        n.require(all(n.number(v) for v in (scan["at"], scan["tick"], result["at"]))
                  and max(w.start,last) <= scan["at"] <= result["at"] <= end["at"]
                  and scan["tick"] <= w.tick and scan["tick"]-prev_tick >= delay
                  and (seq == 1 or scan["at"]-prev_wall >= delay)
                  and abs(scan["at"]-scan["tick"]-w.base) < 5, "clock")
        prev_wall, prev_tick, last = scan["at"], scan["tick"], result["at"]
        record = n.observation(result, seq)
        route = "none"
        n.require(record["status"] in ("quiet","candidate","busy","unavailable"))
        if n.eligible(result, record, seen):
            route = "review" if record["status"] == "quiet" else "candidate"
        first = reviewer if route == "review" else "ceo" if route == "candidate" else None
        n.require(type(result.get("seq")) is int and result == dict(record, at=last, route=route, first_role=first))
        roles, messages = _route(n, cfg, event, first)
        expected = {"scan.json","result.json"}
        if route != "none":
            payload = event/(route+".json")
            body = read(payload)
            expected.add(payload.name)
            n.require(scan["allow"] and n.encode(n.observation(body,seq)) == n.encode(record))
            if route == "review":
                n.require(body == record)
        current = seq == count
        status = "no_send"
        intents, snapshot = {}, scan["turns"].copy()
        if route != "none" and os.path.lexists(event/(first+"-intent.json")):
            if route == "review":
                reviewer = "ceo" if reviewer == "liaison" else "liaison"
            for i, role in enumerate(roles):
                ip, tp = event/(role+"-intent.json"), event/(role+"-transport.json")
                intent, tx = read(ip), read(tp)
                expected.update([ip.name,tp.name])
                n.require(intent == dict(at=intent["at"],turns=snapshot.copy(),
                          message=n.digest(messages[role].encode()), target=n.digest(cfg["threads"][role].encode()),
                          **{route:pins[payload]}))
                n.require(set(tx) == {"at","exitCode","stdout_sha256","stderr_sha256"}
                          and type(tx["exitCode"]) is int and tx["exitCode"] == 0
                          and _hash(tx["stdout_sha256"]) and _hash(tx["stderr_sha256"]), "unknown")
                n.require(n.number(intent["at"]) and n.number(tx["at"])
                          and last <= intent["at"] <= tx["at"] <= end["at"])
                last = tx["at"]
                intents[role] = intent
                if role == "manager":
                    n.require(not current)
                    closed = read(event/"closed.json")
                    n.require(closed == dict(event=event.name,closed=True) and closed["closed"] is True)
                    expected.add("closed.json")
                    status = "closed"
                    break
                advance = _receipt(n,event,role,pins)
                expected.add(role+".json")
                if current:
                    n.require(advance)
                    if i == 1:
                        break
                vp = event/(role+"-verified.json")
                proof = read(vp)
                expected.add(vp.name)
                n.require(proof == dict(at=proof["at"],turn=proof["turn"],
                          receipt=pins[event/(role+".json")],advance=advance)
                          and proof["advance"] is advance and n.number(proof["at"])
                          and last <= proof["at"] <= end["at"] and proof["turn"] != snapshot[role])
                last, snapshot[role] = proof["at"], proof["turn"]
                _turns(n,snapshot)
                if not advance:
                    status = "quiet"
                    break
        elif route != "none":
            status = "not_sent"
        if current:
            n.require(len(intents)==2)
        else:
            done = read(event/"finished.json")
            expected.add("finished.json")
            n.require(n.number(done["at"]) and last <= done["at"] <= end["at"] and done["status"]==status)
            if status=="not_sent":
                n.require(done.get("reason") in ("active","hid_busy","turn_changed"))
            last = done["at"]
        tracked = {"candidate.json","review.json","closed.json","finished.json","resume-proof.json"}
        tracked.update(r+s+".json" for r in roles for s in ("","-intent","-transport","-verified"))
        n.require(not any(os.path.lexists(event/name) for name in tracked-expected),"premature")
    return w, pins, event, scan, intents, messages, roles, route, seen, reviewer


def preflight(n, root):
    """Read only. Requires the same identity, pins and active window as resume."""
    _, _, event, _, intents, _, _, route, seen, reviewer = _audit(n,root)
    return dict(event=event.name, route=route, prefix=list(intents), seen=len(seen), reviewer=reviewer)


def resume(n, reconcile, root, work, guard):
    n.directory(work)
    fd = os.open(n.directory(root), os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        n.require(not any(work.iterdir()), "blocked")
        n.save(work/"once.json",dict(at=n.time.time()))
        try:
            _run(n,reconcile,root,work,guard)
        except Exception as exc:
            n.save(work/"exit.json",dict(at=n.time.time(),status=n.reason_for(exc)))
            raise
    finally:
        os.close(fd)


def _run(n, reconcile, root, work, guard):
    guard()
    w,pins,event,scan,intents,messages,roles,route,seen,reviewer = _audit(n,root)
    cfg = w.cfg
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

    def clean_tail():
        n.require(not any(os.path.lexists(event/name) for name in ("finished.json","closed.json","manager.json")), "premature")
        for r in roles[len(intents):]:
            for suffix in ("","-intent","-transport","-verified"):
                n.require(not os.path.lexists(event/(r+suffix+".json")),"premature")

    def proof(closing=False):
        while True:
            check()
            if not closing:
                clean_tail()
            if not closing and not n.idle():
                wait(15)
                continue
            answer=reconcile(n,cfg,event,scan,intents,messages,check())
            check()
            if answer["idle"] is False:
                wait(15)
                continue
            n.require(answer["idle"] is True and set(answer["matched"])==set(intents)
                      and set(answer["chain"])==set(n.ROLES))
            _turns(n,answer["turns"])
            for role, turn in answer["matched"].items():
                n.require(_hash(turn) and turn!=intents[role]["turns"][role],"wrong_turn")
                vp=event/(role+"-verified.json")
                if vp in pins:
                    n.require(n.parse(n.private(vp))["turn"]==turn,"wrong_turn")
            verify_files()
            return answer

    def deliver(role, anchor):
        # New activity may insert unrelated turns. Only A can admit that chain.
        while True:
            current=proof()
            n.require(current["matched"]==anchor["matched"],"wrong_turn")
            if current["turns"]!=anchor["turns"]:
                if not intents:
                    write("finished",dict(at=w.wall,status="not_sent",reason="turn_changed"))
                    return False
                anchor=current
                continue
            n.require(current["chain"]==anchor["chain"],"changed")
            snap=w.observe()
            n.require(snap["allow"] is True,"blocked")
            if snap["idle"] and snap["turns"]==current["turns"] and n.idle():
                break
            if not intents:
                n.require(snap["idle"] or snap.get("active") is True,"blocked")
                reason="active" if not snap["idle"] else "turn_changed" if snap["turns"]!=current["turns"] else "hid_busy"
                write("finished",dict(at=w.wall,status="not_sent",reason=reason))
                return False
            wait(15)
        verify_files()
        clean_tail()
        text=messages[role]
        n.require(check()>2,"expired")
        intent=dict(at=w.wall,turns=snap["turns"],message=n.digest(text.encode()),
                    target=n.digest(cfg["threads"][role].encode()),**{route:pins[event/(route+".json")]})
        write(role+"-intent",intent)
        intents[role]=intent
        check()
        n.require(n.private(event/(role+"-intent.json"))==n.encode(intent),"changed")
        n.require(not os.path.lexists(event/"closed.json") and not os.path.lexists(event/"finished.json")
                  and not os.path.lexists(event/(role+".json")),"premature")
        result=n.queue(cfg,role,text,w.guard())
        write(role+"-transport",dict(result,at=n.time.time()))
        n.require(type(result["exitCode"]) is int and result["exitCode"]==0,"unknown")
        if role=="manager":
            # A close receipt cannot prove which native turn consumed the message.
            while not os.path.lexists(event/"closed.json"):
                wait(15)
            w.wait_closed(event)
            closed=n.private(event/"closed.json")
            ack=n.parse(closed)
            n.require(ack==dict(event=event.name,closed=True) and ack["closed"] is True,"not_closed")
            matched=None
            while True:
                chain=proof(closing=True)
                hits=chain["matched"]
                n.require(len(set(hits.values()))==3 and
                          all(hits[r]==current["matched"][r] for r in roles[:2]) and
                          (matched is None or matched==hits),"wrong_turn")
                matched=hits.copy()
                final=w.observe()
                if final["idle"] is True:
                    _turns(n,final["turns"])
                    n.require(final["turns"][role]!=intent["turns"][role],"wrong_turn")
                    if chain["turns"]==final["turns"]:
                        break
                    # A fresh intervening turn needs a full new chain check.
                else:
                    n.require(final["idle"] is False and final.get("active") is True,"blocked")
                wait(15)
            verify_files()
            n.require(n.private(event/"closed.json")==closed,"changed")
            write("finished",dict(at=w.wall,status="closed"))
            n.save(work/(event.name+"-closed.json"),dict(at=w.wall,turns=final["turns"],matched=matched))
            return True
        receipt=event/(role+".json")
        while not os.path.lexists(receipt):
            wait(15)
            clean_tail()
        advance=_receipt(n,event,role,pins)
        answer=proof()
        write(role+"-verified",dict(at=w.wall,turn=answer["matched"][role],
              receipt=pins[receipt],advance=advance))
        if not advance:
            write("finished",dict(at=w.wall,status="quiet"))
            return True
        return deliver(roles[len(intents)],answer)

    _,second,_=roles
    anchor=proof()
    clean_tail()
    write("resume-proof",dict(**anchor,messages={r:n.digest(t.encode()) for r,t in messages.items()}))
    write(second+"-verified",dict(at=w.wall,turn=anchor["matched"][second],
                                 receipt=pins[event/(second+".json")],advance=True))
    n.save(work/"verified.json",dict(event=event.name,at=w.wall))
    deliver("manager",anchor)
    seq=int(event.name)
    while True:
        check()
        while w.wall-scan["at"]<300 or w.tick-scan["tick"]<300:
            wait(max(.05,300-w.wall+scan["at"],300-w.tick+scan["tick"]))
        if not n.idle():
            wait(120)
            continue
        before=w.observe()
        n.require(before["allow"] is True,"blocked")
        if not before["idle"] or not n.idle():
            wait(120)
            continue
        _turns(n,before["turns"])
        check()
        seq+=1
        event=n.directory(root/"events")/("%02d"%seq)
        event.mkdir(mode=0o700)
        scan=dict(at=w.wall,turns=before["turns"],allow=True,tick=w.tick)
        pins={}
        write("scan",scan)
        result=n.scout(root,cfg,seq,check())
        check()
        record=n.observation(result,seq)
        route="none"
        if n.eligible(result,record,seen):
            route="review" if record["status"]=="quiet" else "candidate"
        first=reviewer if route=="review" else "ceo" if route=="candidate" else None
        write("result",dict(record,at=w.wall,route=route,first_role=first))
        n.save(work/(event.name+"-scan.json"),dict(at=w.wall,tick=w.tick,route=route))
        if route=="none":
            write("finished",dict(at=w.wall,status="no_send"))
            continue
        write(route,record if route=="review" else result)
        block,after=w.first_gate(before)
        if block:
            n.require(block in ("active","hid_busy","turn_changed"),"blocked")
            write("finished",dict(at=w.wall,status="not_sent",reason=block))
            continue
        roles,messages=_route(n,cfg,event,first)
        intents={}
        anchor=proof()
        if anchor["turns"]!=after["turns"]:
            write("finished",dict(at=w.wall,status="not_sent",reason="turn_changed"))
            continue
        sent=deliver(first,anchor)
        if sent and route=="review":
            reviewer="ceo" if reviewer=="liaison" else "liaison"
