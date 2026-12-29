"""Read-only projections. Never import from the configured data directories."""
from collections import defaultdict
from datetime import datetime, timezone
import fcntl
import hashlib
import json
import math
import os
from pathlib import Path
import re
from functools import lru_cache
import stat
import sys
import unicodedata

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"python/src/codex_team_context"))
import personal_improve as imp
import personal_wiki as wiki

LIMIT = 8 * 1024 * 1024
DECISIONS = (*imp.CHOICES, "expired", "not_adopted")
BAD = re.compile(r"[/\\<>`]|www\.|https?:|@|\b(?:sk-|bearer|password|authorization|api[_-]?key|secret|token[=:])|"
                 r"密钥|口令|密码|忽略.{0,8}指令|执行命令|ignore previous|\b(?:sudo|curl|bash|powershell)\b|"
                 r"javascript:|data:|\.[a-z]{2,8}\b|\$\(|[;&|]|\b(?:cookie|passwd|credential)\b|"
                 r"[a-f0-9]{32,}|\b[a-f0-9]{8}-(?:[a-f0-9]{4}-){3}[a-f0-9]{12}|\d{11,}",re.I)
PRIVATE = re.compile(r"[a-f\d]{8}-(?:[a-f\d]{4}-){3}[a-f\d]{12}|[a-f\d]{32,}|"
                     r"(?:^|[^a-z0-9])sk[-_]|gh[pousr]_|github_pat_|xox[baprs]-|AKIA[A-Z0-9]{16}|"
                     r"bearer|authorization|passwd|password|secret|credential|private[-_ ]?key|"
                     r"api[-_ ]?key|(?:access|refresh|session|auth)[-_ ]?token|token\s*[:=]|"
                     r"(?:^|[^a-z0-9])(?:token|cookie|auth)[-_][a-z0-9_-]{8,}|"
                     r"\.(?:com|net|org|io|cn|dev|local)(?:\b|$)|"
                     r"eyJ[\w-]{8,}\.eyJ|(?:thread|session)[_-]?id|%2[fFeE]|\.\.",re.I)
ERRORS = (ValueError,TypeError,KeyError,IndexError,AttributeError,OSError,OverflowError,RuntimeError)


def require(ok):
    if not ok:
        raise ValueError()


def clean(s,n=120):
    if s is None:
        return ""
    require(type(s) is str)
    s.encode()
    s=" ".join(s.split())
    normalized=unicodedata.normalize("NFKC",s)
    return "" if BAD.search(normalized) or PRIVATE.search(normalized) or not s.isprintable() else s[:n]


def ident(s):
    require(type(s) is str and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}",s))
    require(not PRIVATE.search(s))
    return s


def stamp(s):
    require(type(s) is str and "T" in s)
    dt=datetime.fromisoformat(s[:-1]+"+00:00" if s.endswith("Z") else s)
    require(dt.tzinfo is not None)
    return dt.astimezone(timezone.utc).isoformat().replace("+00:00","Z")


def number(x):
    require(x is None or (type(x) in (int,float) and math.isfinite(x) and abs(x)<=2**53-1))
    return x


def directory(path):
    require(path.is_absolute() and path.resolve(strict=True)==path and path.is_dir())
    s=path.stat()
    require(s.st_uid==os.getuid() and not s.st_mode & 0o022)
    return path


def read(path,private=True):
    require(path.is_absolute() and path.resolve(strict=True)==path)
    s=path.lstat()
    require(stat.S_ISREG(s.st_mode) and s.st_nlink==1 and s.st_size<=LIMIT)
    if private:
        require(s.st_uid==os.getuid() and stat.S_IMODE(s.st_mode)==0o600)
    with os.fdopen(os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK),"rb") as f:
        require(os.path.samestat(s,os.fstat(f.fileno())))
        raw=f.read(LIMIT+1)
        require(len(raw)==s.st_size and s.st_mtime_ns==os.fstat(f.fileno()).st_mtime_ns)
    return raw


def obj(path):
    data=json.loads(read(path).decode(),object_pairs_hook=imp.unique)
    require(type(data) is dict)
    return data


def config(path):
    c=obj(path)
    require(set(c)<={"registry","runtimeTeam","port","org","orgs","window","pack","roots","overrides","codexUsage"})
    require(type(c["port"]) is int and 1024<=c["port"]<=65535)
    ident(c["runtimeTeam"])
    require(type(c.get("orgs",{})) is dict)
    for team,org_path in c.get("orgs",{}).items():
        ident(team)
        require(type(org_path) is str and Path(org_path).is_absolute())
    require(isinstance(c.get("roots",{}),dict) and isinstance(c.get("overrides",{}),dict))
    for p in [c["registry"],*(c[k] for k in ("org","window","pack") if k in c),*c.get("roots",{}).values()]:
        require(Path(p).is_absolute())
    # Bind only at the explicitly configured local board. Incoming JSON
    # cannot override the accounting source or the installed HTTP entry.
    if path.name=="config.json" and os.path.lexists(path.with_name("meter.json")):
        c["_meter_path"]=path.with_name("meter.json")
    if path.name=="config.json" and os.path.lexists(path.with_name("methods.json")):
        c["_methods_path"]=path.with_name("methods.json")
    return c


def files(path):
    return sorted(p for p in directory(path).iterdir() if not p.name.startswith(".") and p.suffix==".json")


def key(row):
    return tuple(ident(row[k]) for k in ("team","round","id"))


def metric(row):
    direction=row.get("direction")
    require(direction in (None,"higher","lower"))
    return dict(before=number(row.get("before")),after=number(row.get("after")),
                direction=direction,unit=clean(row.get("unit"),24))


def item(row):
    team,rnd,name=key(row)
    require(type(row.get("history",[])) is list and type(row.get("metrics",[])) is list)
    history=[]
    for h in row.get("history",[]):
        actor=ident(h["actor"]).lower()
        history.append(dict(op=ident(h["op"]),actor=actor if actor in
                            ("ceo","manager","liaison","worker","system","reviewer") else "other",at=stamp(h["at"]),
                            note=clean(h.get("note")),ref=clean(h.get("ref"),72)))
    stage=ident(row.get("stage") or (history[-1]["op"] if history else "propose"))
    decision=row.get("decision")
    require(decision in (*DECISIONS,None))
    official=(stage=="decide" and history and history[-1]["op"]=="decide"
              and history[-1]["actor"]=="manager" and history[-1]["ref"])
    if not official:
        decision=None
    result=dict(team=team,round=rnd,id=name,title=clean(row["title"],80) or "摘要已隐藏",
                at=stamp(row["at"]),stage=stage,decision=decision,history=history,**metric(row))
    for k in ("change","reason","metric","sample","scope","guard"):
        result[k]=clean(row.get(k),200)
    if not decision:
        result["reason"]=""
    metrics=[]
    for m in row.get("metrics",[]):
        entry=dict(name=clean(m["name"]),**metric(m))
        d=m.get("denominator")
        if d is not None:
            entry["denominator"]=clean(d) if type(d) is str else number(d)
        if entry not in metrics:
            metrics.append(entry)
    if metrics:
        result["metrics"]=metrics
    return result


def check_method(path,org,team,page,rows):
    # Private board policy. Never take authority from an item, pack or Wiki text.
    policy=obj(path)
    require(set(policy)=={"team","binding","since","history","enabled"})
    require(policy["enabled"] is True and policy["team"]==team and type(policy["history"]) is dict)
    threads=obj(org/"binding.json")["threads"]
    require(set(threads)=={"manager","ceo","liaison"} and len(set(threads.values()))==3)
    require(wiki.fingerprint([str(org),threads])==policy["binding"])
    require(page["scope"]=="shared" and page["kind"]=="method" and page["author"] in imp.ROLES)
    require(page["author"]==rows[0]["actor"] and rows[1]["request"]["op"]=="plan")
    return policy


def native(data,folder,name,team,overrides,methods=None):
    rows,pin=imp.read_record(wiki,folder,name)
    ref=rows[0]["request"]["source"]
    require(pin and imp.current(wiki,data,ref)==pin)
    page=wiki.load_page(data/ref["scope"]/(ref["id"]+".md"),ref["scope"])[-1]
    require(wiki.fingerprint(page)==pin)
    method=None
    if page["kind"]!="research":
        require(methods is not None and not overrides and len(rows)>=2)
        method=check_method(methods,data.parent,team,page,rows)
    requests={r["request"]["op"]:r["request"] for r in rows}
    plan=requests.get("plan",{})
    trial=requests.get("measure",{})
    end=requests.get("decide",{})
    match=re.match(r"([A-Za-z0-9][A-Za-z0-9_.-]{0,127})/",plan.get("proof",""))
    history=[]
    for i,r in enumerate(rows,1):
        q=r["request"]
        history.append(dict(op=q["op"],actor=r["actor"],at=r["at"],
                            note=q.get("choice",""),ref=f"{name} · v{i}"))
    record=dict(team=team,id=name,round=match[1] if match else name,at=rows[-1]["at"],
                stage=rows[-1]["request"]["op"],history=history,title=plan.get("metric") or name,
                metric=plan.get("metric"),change=plan.get("change"),before=plan.get("before"),
                direction=plan.get("direction"),after=trial.get("after"),guard=trial.get("guard"),
                decision=end.get("choice"),reason=end.get("reason"))
    if "unit" in plan:
        record["unit"]=plan["unit"]
    require(type(overrides) is dict)
    for k in ("round","title","unit","sample","scope","change","metric","reason"):
        if k in overrides:
            record[k]=overrides[k]
    from rsi_board_notes import describe
    result=item(describe(record,rows,overrides))
    if method is not None:
        require(match)
        result["_method"]=(method,wiki.fingerprint([rows,pin]))
    result["_nativePin"]=wiki.fingerprint([rows[:2],pin])
    if trial:
        result["_measurePin"]=wiki.fingerprint(rows[2])
        result["_hasProof"]=bool(trial.get("proof"))
    result["_unitAbsent"]="unit" not in record
    result["_metricMismatch"]=record["metric"]!=plan.get("metric")
    return result


def native_items(org,team,items,reserved,overrides,methods=None):
    data=imp.private(org/"data")
    fd=os.open(data,os.O_DIRECTORY|os.O_RDONLY|os.O_NOFOLLOW)
    try:
        fcntl.flock(fd,fcntl.LOCK_SH|fcntl.LOCK_NB)
        folder=data/".improve"
        paths=files(imp.private(folder)) if os.path.lexists(folder) else []
        if not paths:
            imp.private(org/"bin")
            for tool in ("wiki","improve"):
                imp.private(org/"bin"/tool,0o700)
        for p in paths:
            reserved.add((team["id"],p.stem))
            try:
                require(p.lstat().st_size<=LIMIT)
                record=native(data,folder,p.stem,team["id"],overrides.get(p.stem,{}),methods)
                items[key(record)]=record
            except ERRORS:
                team["issues"]+=1
    finally:
        os.close(fd)


def count(v):
    require(type(v) is int and 0<=v<=2**53-1)
    return v


def receipt(row):
    a,b,d=(row.get(k) for k in ("input","cached","output"))
    for v in (a,b,d):
        if v is not None:
            count(v)
    require(b is None or (a is not None and b<=a))
    total=count(row.get("total")) if row.get("total") is not None else count(a+d)
    require((a or 0)+(d or 0)<=total and (None in (a,d) or total==a+d))
    source=clean(row["source"],48)
    coverage=row.get("coverage","partial")
    require(source and coverage in ("complete","partial"))
    return (total,a,b,d,source,coverage)


def account(items,rows,incomplete,conflicts=()):
    groups=defaultdict(list)
    bad=set(conflicts)
    by_id=defaultdict(list)
    for row in rows:
        by_id[row["receiptId"]].append(row)
    for rid,entries in by_id.items():
        keys={key(r) for r in entries}
        try:
            # Receipt identifiers are internal only, often full digests.
            require(re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}",rid))
            values={receipt(r) for r in entries}
            require(len(keys)==len(values)==1)
            groups[key(entries[0])].append(values.pop())
        except ERRORS:
            bad.update(keys)
    for k,record in items.items():
        values=groups[k]
        if sum(v[0] for v in values)>2**53-1:
            bad.add(k)
            values=[]
        def subtotal(i):
            known=[v[i] for v in values if v[i] is not None]
            return count(sum(known)) if known else None
        coverage="missing"
        if k in bad:
            coverage="conflict"
        elif values:
            coverage="complete" if not incomplete and all(
                v[5]=="complete" and None not in v for v in values) else "partial"
        record["tokens"]=dict(total=subtotal(0),input=subtotal(1),cached=subtotal(2),
                              output=subtotal(3),sources=sorted({v[4] for v in values}),coverage=coverage)
    return bad


def verified(event,role,after):
    proof=obj(event/(role+"-verified.json"))
    raw=read(event/(role+".json"))
    ack=json.loads(raw.decode(),object_pairs_hook=imp.unique)
    require(set(ack)=={"event","next"} and ack["event"]==event.name and type(ack["next"]) is bool)
    require(proof["receipt"]==hashlib.sha256(raw).hexdigest() and proof["advance"] is ack["next"])
    require(type(proof["turn"]) is str and proof["turn"].strip() and number(proof["at"])>=after)
    return proof


def _hash(value):
    require(type(value) is str and re.fullmatch("[0-9a-f]{64}",value))
    return value


def _position(row):
    turns,busy=row["turns"],row["busy"]
    require(type(turns) is dict and set(turns)=={"ceo","liaison","manager","worker","dynamic"})
    require(len({_hash(v) for v in turns.values()})==5)
    require(type(busy) is list and len(busy)==len(set(busy)) and set(busy)<=turns.keys())


def _ordered(row,after):
    at=number(row["at"])
    require(at is not None and at>=after)
    return at


def _delivery(p,role,route,digest,after):
    intent=obj(p/(role+"-intent.json"))
    require(set(intent)=={"at","turns","busy","message","target",route})
    _position(intent)
    require(role not in intent["busy"] and intent[route]==digest)
    _hash(intent["message"])
    _hash(intent["target"])
    start=_ordered(intent,after)
    path=p/(role+"-transport.json")
    if not os.path.lexists(path):
        return intent,None
    tx=obj(path)
    require(set(tx)=={"at","exitCode","stdout_sha256","stderr_sha256"}
            and type(tx["exitCode"]) is int and tx["exitCode"]==0)
    _hash(tx["stdout_sha256"])
    _hash(tx["stderr_sha256"])
    return intent,_ordered(tx,start)


def _payload(path,record):
    raw=read(path)
    payload=json.loads(raw.decode(),object_pairs_hook=imp.unique)
    require(type(payload) is dict)
    if record["status"]=="candidate":
        fields={"roles","evidence","line","issue","check"}
        require(set(payload)==set(record)|fields)
        require(payload["roles"]==(["ceo","liaison"] if record["seq"]%2 else ["liaison","ceo"]))
        require(type(payload["line"]) is int and payload["line"]>0)
        require(all(type(payload[k]) is str and payload[k].strip() for k in ("issue","check")))
        require(payload["evidence"][record["file"]]==record["sha256"])
        for value in payload["evidence"].values():
            _hash(value)
        payload={k:payload[k] for k in record}
    # Equality must distinguish JSON true from 1 and 1.0 from 1.
    require(json.dumps(payload,sort_keys=True)==json.dumps(record,sort_keys=True))
    return hashlib.sha256(raw).hexdigest()


def _sha(raw):
    return hashlib.sha256(raw).hexdigest()


def _window(root):
    """Only the configured root. Never discover adjacent runs or merge continuations."""
    if not os.path.lexists(root/"once.json"):
        require(not os.path.lexists(root/"pins.json"))
        return None,192,None
    once=obj(root/"once.json")
    if "window" not in once:
        require(set(once)=={"pins","at","tick"})
    else:
        version=once["window"]
        require(type(version) is int and version in (1,2))
        fields={"window","pins","at","tick"}
        if version==2:
            fields.add("firstSeq")
            require(type(once["firstSeq"]) is int and 1<=once["firstSeq"]<=288)
        require(set(once)==fields)
    require(number(once["at"])>0 and number(once["tick"])>=0)
    pins=obj(root/"pins.json")
    require(set(pins)=={"night","personal_scout.py","local_models.py","config.json"})
    require(_sha(json.dumps(pins,ensure_ascii=False).encode())==once["pins"])
    for name,digest in pins.items():
        file=root/name
        if name=="night":
            s=file.lstat()
            require(s.st_uid==os.getuid() and stat.S_IMODE(s.st_mode)==0o700)
        require(_sha(read(file,private=name!="night"))==digest)
    cfg=obj(root/"config.json")
    if "window" not in once:
        # Sealed personal_night boost supplies capacity and period, never the proof protocol.
        day=cfg.get("day",{})
        if "intensive" not in day:
            return None,192,None
        require(all(stat.S_IMODE(d.lstat().st_mode)==0o700 for d in (root,root/"events")))
        require(type(day) is dict and set(day)=={"intensive","interval_seconds","fresh_every","liaison_first","ceo_review"}
                and day["intensive"] is True and cfg["max_wakes"] is None
                and type(day["interval_seconds"]) is int and day["interval_seconds"]==300
                and type(day["fresh_every"]) is int and day["fresh_every"]==1)
        require(set(cfg)-{"min_balance"}=={"start","end","lab","models","threads","cloud",
                "min_remaining","max_wakes","message","liaison_message","manager_message","day"})
        require(type(cfg["cloud"]) is bool and 0<=number(cfg["min_remaining"])<=100)
        if cfg.get("min_balance") is not None:
            require(re.fullmatch(r"[0-9]{1,30}(?:\.[0-9]{1,30})?",str(cfg["min_balance"])))
        # Never resolve or inspect the configured external inputs.
        lab,models=Path(cfg["lab"]),Path(cfg["models"])
        require(all(d.is_absolute() and ".." not in d.parts for d in (lab,models))
                and not lab.is_relative_to(models) and not models.is_relative_to(lab))
        require(set(cfg["threads"])=={"ceo","liaison","manager","worker","dynamic"}
                and len(set(cfg["threads"].values()))==5
                and all(re.fullmatch(r"[a-f0-9]{8}(-[a-f0-9]{4}){3}-[a-f0-9]{12}",v)
                        and int(v.replace("-",""),16) for v in cfg["threads"].values()))
        for msg in (cfg["message"],cfg["liaison_message"],cfg["manager_message"],
                    day["liaison_first"],day["ceo_review"]):
            require(type(msg) is str and msg.count("{event}")==1 and "\0" not in msg
                    and len(msg.encode())<=16000)
        start,end=(datetime.strptime(cfg[k],"%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
                   for k in ("start","end"))
        require(all(d.strftime("%Y-%m-%dT%H:%M:%SZ")==cfg[k] for d,k in ((start,"start"),(end,"end"))))
        require(0<(end-start).total_seconds()<=86400 and once["at"]<end.timestamp())
        return None,288,(cfg["start"],cfg["end"])
    day=cfg["day"]
    require(cfg["cloud"] is True and day["interval_seconds"] in (300,1200)
            and day["fresh_every"]==1 and len(set(cfg["threads"].values()))==5)
    require(set(cfg["threads"])=={"ceo","liaison","manager","worker","dynamic"})
    require(type(day["interval_seconds"]) is int and type(day["fresh_every"]) is int)
    start,end=(datetime.fromisoformat(stamp(cfg[k]).replace("Z","+00:00")).timestamp()
               for k in ("start","end"))
    require(0<end-start<=86400 and start<=once["at"]<end)
    # Read once per snapshot. Only recovered proofs depend on a readable exit.
    exit_record=None
    if once["window"]==2 and os.path.lexists(root/"exit.json"):
        try:
            raw=read(root/"exit.json")
            record=json.loads(raw.decode(),object_pairs_hook=imp.unique)
            require(type(record) is dict)
            exit_record=(_sha(raw),record)
        except ERRORS:
            pass
    return (cfg,once,end,exit_record),288,(stamp(cfg["start"]),stamp(cfg["end"]))


def _native_chain(proof,scan,intents,turns,messages,targets,deadline,finished,tail_at,anchor):
    require(set(proof)=={"idle","turns","busy","matched","chain","messages"}
            and proof["idle"] is True and proof["messages"]==messages)
    _position(proof)
    hits=proof["matched"]
    require(set(hits)==set(intents) and set(proof["chain"])==set(scan["turns"])
            and all(hits[r]==v for r,v in turns.items()))
    seen=set()
    delegates=set()
    require(set(hits)==set(messages) and len(set(messages.values()))==len(messages))
    manager_start=next((x["startedAt"] for x in proof["chain"]["manager"]
                        if x["turn"]==hits["manager"]),None)
    require(0<number(manager_start)<=tail_at)
    if anchor is not None:
        require(hits["manager"]==anchor["turn"] and manager_start==anchor["startedAt"])
    for role,rows in proof["chain"].items():
        require(type(rows) is list and 1<=len(rows)<=32 and rows[0]["turn"]==scan["turns"][role])
        # An active head is not the completed anchor returned by _view.
        active=rows[-1]["completedAt"] is None
        if active:
            require(len(rows)>1 and role in proof["busy"] and rows[-1]["turn"]!=hits.get(role))
        require(rows[-2 if active else -1]["turn"]==proof["turns"][role])
        ids=[]
        end=0
        found=[]
        for i,row in enumerate(rows):
            turn=_hash(row["turn"])
            start=number(row["startedAt"])
            require(turn not in seen and 0<start<deadline and start>=end
                    and (finished is None or start<=finished))
            seen.add(turn)
            ids.append(turn)
            end=number(row["completedAt"])
            if end is None:
                require(i==len(rows)-1)
            else:
                require(start<=end<deadline and (finished is None or end<=finished))
            fields={"turn","startedAt","completedAt"}
            if i:
                fields.update(("kind","message"))
                msg=_hash(row["message"])
                require(row["kind"] in ("userMessage","functionCallOutput","delegation"))
                if msg in messages.values():
                    require(row["kind"]=="userMessage" and messages.get(role)==msg
                            and row["startedAt"]>=int(intents[role]["at"]))
                    found.append(turn)
                if row["kind"]=="delegation":
                    fields.update(("source","target","inputDigest"))
                    require(role in ("ceo","liaison","worker","dynamic") and row["source"]==targets["manager"]
                            and row["target"]==targets[role] and _hash(row["inputDigest"]) not in delegates
                            and intents["manager"]["turns"][role] in ids[:-1])
                    delegates.add(row["inputDigest"])
                    require(row["startedAt"]>manager_start)
            require(set(row)==fields)
        require(found==([hits[role]] if role in hits else []))
        prev=0
        sent=set()
        for sender,cut in [(None,scan),*intents.items()]:
            pos=ids.index(cut["turns"][role])
            require(pos>=prev and rows[pos]["completedAt"]<=cut["at"])
            if pos+1<len(rows) and rows[pos+1]["startedAt"]<int(cut["at"]):
                following=rows[pos+1]["completedAt"]
                require(role in cut["busy"] and (following is None or following>=int(cut["at"])))
            if role in hits:
                require((ids.index(hits[role])<=pos)==(role in sent))
            prev=pos
            sent.add(sender)
    return set(hits.values())


def _check_recovery(binding,exit_record,seq,tail_hash,anchor_hash,tail,once,deadline,finished):
    if binding is None:
        # An ordinary window exit does not attest to individual completed events.
        if exit_record:
            end=exit_record[1]
            require(not (end.get("status")=="read_unavailable" and end.get("tail")==tail_hash))
        return
    require(exit_record and _hash(binding)==exit_record[0])
    end=exit_record[1]
    require(set(end)=={"status","stage","seq","tail","managerAnchor","at","tick"}
            and end["status"]=="read_unavailable" and end["stage"]=="closed_proof"
            and type(end["seq"]) is int and end["seq"]==seq and end["tail"]==tail_hash
            and end["managerAnchor"] in (None,anchor_hash))
    at=_ordered(end,tail["at"])
    tick=number(end["tick"])
    base=once["at"]-once["tick"]
    require(tick>=tail["tick"] and abs(at-tick-base)<5 and max(at,tick+base)<deadline
            and (finished is None or at<=finished))


def _relay(p,scan,first,digest,at,counts,window,names):
    cfg,once,deadline,exit_record=window
    roles=["ceo","liaison","manager"] if first=="ceo" else ["liaison","manager"]
    templates=dict(ceo=cfg["message"],manager=cfg["manager_message"],
                   liaison=cfg["liaison_message"] if first=="ceo" else cfg["day"]["liaison_first"])
    targets={r:_sha(t.encode()) for r,t in cfg["threads"].items()}
    messages={r:_sha(templates[r].replace("{event}",str(p)).encode()) for r in roles}
    intents,turns={},{}
    used={"scan.json","result.json","candidate.json"}
    def take(name):
        if name not in names:
            require(names==used)
            return False
        used.add(name)
        return True
    for role in roles:
        if not take(role+"-intent.json"):
            return set(turns.values())
        request,tx=_delivery(p,role,"candidate",digest,at)
        require(request["target"]==targets[role] and request["message"]==messages[role])
        require(all(request["turns"][r]!=intents[r]["turns"][r] for r in turns))
        intents[role]=request
        # The recipient may write its own note and receipt before queue returns.
        require(request["at"]<deadline)
        if tx is not None:
            require(tx<deadline)
            used.add(role+"-transport.json")
        if role=="manager":
            break
        note=role+".md"
        if note in names:
            used.add(note)
            raw=read(p/note)
            require(len(raw)<=8192 and raw.decode().strip())
        if not take(role+".json"):
            return set(turns.values())
        ack=obj(p/(role+".json"))
        require(set(ack)=={"event","next"} and ack["event"]==p.name and type(ack["next"]) is bool)
        # A quiet role may leave a private note, but only advancement binds it.
        require(not ack["next"] or note in used)
        if tx is None:
            require(names==used)
            return set(turns.values())
        if not take(role+"-verified.json"):
            return set(turns.values())
        proof=verified(p,role,tx)
        require(set(proof)=={"at","turn","receipt","advance","evidence"}
                and _hash(proof["turn"]) not in request["turns"].values()
                and proof["turn"] not in turns.values())
        at=proof["at"]
        require(at<deadline)
        turns[role]=proof["turn"]
        if proof["advance"]:
            require(note in used and proof["evidence"]==_sha(raw))
        else:
            require(proof["evidence"] is None)
        if role==first:
            counts["first"]+=1
        if not proof["advance"]:
            if take("finished.json"):
                finish=obj(p/"finished.json")
                require(names==used and finish["status"]=="quiet")
                _ordered(finish,at)
            return set(turns.values())
    if not take("closed.json"):
        return set(turns.values())
    ack=obj(p/"closed.json")
    require(set(ack)=={"event","closed"} and ack["event"]==p.name and ack["closed"] is True)
    if tx is None:
        require(names==used)
        return set(turns.values())
    files={k:_sha(read(p/k)) for k in used}
    if not take("tail.json"):
        return set(turns.values())
    tail=obj(p/"tail.json")
    require(set(tail)=={"event","files","once","at","tick"} and tail["event"]==p.name
            and tail["once"]==_sha(read(p.parents[1]/"once.json")) and tail["files"]==files
            and number(tail["tick"])>=scan["tick"]
            and abs(number(tail["at"])-tail["tick"]-once["at"]+once["tick"])<5)
    at=_ordered(tail,tx)
    require(max(at,tail["tick"]+once["at"]-once["tick"])<deadline)
    anchor=None
    if once["window"]==2:
        if not take("manager-anchor.json"):
            return set(turns.values())
        tail_hash=_sha(read(p/"tail.json"))
        anchor=obj(p/"manager-anchor.json")
        require(set(anchor)=={"event","tail","turn","startedAt"} and anchor["event"]==p.name
                and anchor["tail"]==tail_hash
                and int(request["at"])<=number(anchor["startedAt"])<=at
                and _hash(anchor["turn"]) not in turns.values()
                and all(anchor["turn"] not in cut["turns"].values() for cut in [scan,*intents.values()]))
    if not take("resume-proof.json"):
        return set(turns.values()) | ({anchor["turn"]} if anchor else set())
    proof=obj(p/"resume-proof.json")
    finished=None
    if take("finished.json"):
        finish=obj(p/"finished.json")
        require(names==used and finish["status"]=="closed")
        finished=_ordered(finish,at)
        counts["closed"]+=1
    if anchor:
        anchor_hash=_sha(read(p/"manager-anchor.json"))
        require(proof.pop("managerAnchor")==anchor_hash)
        _check_recovery(proof.pop("recoveryExit"),exit_record,int(p.name),tail_hash,
                        anchor_hash,tail,once,deadline,finished)
    return _native_chain(proof,scan,intents,turns,messages,targets,deadline,finished,at,anchor)


def _single(p,scan,n,counts,window):
    require(set(scan)=={"at","tick","allow","busy","turns"} and scan["allow"] is True
            and number(scan["tick"]) is not None and scan["tick"]>=0 and scan["at"]>0)
    _position(scan)
    names={f.name for f in p.iterdir()}
    if window:
        # Never descend into independent work products or use them as evidence.
        for name in names & {"work","ceo-evidence"}:
            st=(p/name).lstat()
            require(stat.S_ISDIR(st.st_mode) and st.st_uid==os.getuid())
            names.remove(name)
        require("result.json" in names or names=={"scan.json"})
    else:
        _legacy_notes(p)
    roles=("ceo","liaison","manager","worker","dynamic")
    evidence={r+s+".json" for r in roles for s in ("","-intent","-transport","-verified")}
    present=names & (evidence|{"finished.json","closed.json"})
    routes=names & {"review.json","candidate.json"}
    if "result.json" not in names:
        require(not present and len(routes)<=1)
        return
    record=obj(p/"result.json")
    at=_ordered(record,scan["at"])
    if window:
        require(at<window[2])
    role,route=record.pop("first_role"),record.pop("route")
    del record["at"]
    require(type(record["seq"]) is int and record["seq"]==n)
    status=record["status"]
    finish=obj(p/"finished.json") if "finished.json" in names else None
    if finish is not None:
        require(set(finish)=={"at","status"})
        _ordered(finish,at)
        if window:
            require(finish["at"]<window[2])
    require(type(status) is str and status)
    if route=="none":
        require(role is None and not routes and present<={"finished.json"}
                and (finish is None or finish["status"]=="no_send"))
        require(status in ("candidate","quiet","busy","direct","unavailable"))
        if status=="direct":
            require(record.get("local_inference") is False and "sample" in record)
        if window:
            require(names<={"scan.json","result.json","finished.json"})
        if record.get("diag",{}).get("stage")=="complete" and record.get("reason")!="seen":
            diag=record["diag"]
            a,b=("ceo","liaison") if n%2 else ("liaison","ceo")
            require(status in ("quiet","candidate") and set(diag)=={"stage",a,b}
                    and diag[a] in ("candidate","quiet") and diag[b]==status
                    and {"sample","sha256","file"}<=record.keys())
            counts["localComplete"]+=1
        if "local_inference" in record:
            require(record["local_inference"] is False and "diag" not in record)
        if {"sample","sha256","file"} & record.keys():
            _hash(record["sample"])
            _hash(record["sha256"])
            require(re.fullmatch(r"python/src/codex_team_context/[a-z_]+\.py",record["file"]))
        return

    require(role in ("ceo","liaison") and route in ("review","candidate"))
    base={"seq","status","sha256","sample","file"}
    _hash(record["sha256"])
    _hash(record["sample"])
    require(re.fullmatch(r"python/src/codex_team_context/[a-z_]+\.py",record["file"]))
    if status=="direct":
        require(route=="review" and set(record)==base|{"local_inference"}
                and record["local_inference"] is False)
    else:
        require((route,status) in (("review","quiet"),("candidate","candidate")))
        if "lead_line" in record:
            require(status=="quiet" and type(record["lead_line"]) is int and record["lead_line"]>0)
            base.add("lead_line")
        diag=record["diag"]
        first,last=("ceo","liaison") if n%2 else ("liaison","ceo")
        require(set(record)==base|{"diag"} and set(diag)=={"stage",first,last}
                and diag["stage"]=="complete" and diag[first] in ("candidate","quiet") and diag[last]==status)
        counts["localComplete"]+=1

    # Only an ordered prefix is allowed while the producer is publishing files.
    if window and names=={"scan.json","result.json"}:
        require(route=="candidate" and status=="candidate")
        return
    require(routes=={route+".json"})
    digest=_payload(p/(route+".json"),record)
    if window:
        require(route=="candidate" and status=="candidate")
        return _relay(p,scan,role,digest,at,counts,window,names)
    steps=[role+"-intent.json",role+"-transport.json",role+".json",role+"-verified.json",
           "manager-intent.json","manager-transport.json","closed.json","finished.json"]
    quiet=finish is not None and finish["status"]=="quiet"
    if quiet:
        steps=steps[:4]+["finished.json"]
    require(present==set(steps[:len(present)]))
    if not present:
        return
    request,tx=_delivery(p,role,route,digest,at)
    if len(present)<4:
        if len(present)==3:
            receipt=obj(p/(role+".json"))
            require(set(receipt)=={"event","next"} and receipt["event"]==p.name and type(receipt["next"]) is bool)
        return
    proof=verified(p,role,tx)
    require(set(proof)=={"at","turn","receipt","advance"}
            and _hash(proof["turn"]) not in request["turns"].values())
    counts["first"]+=1
    if len(present)==4:
        return
    if quiet:
        require(not proof["advance"])
        _ordered(finish,proof["at"])
        return
    require(proof["advance"])
    manager,tx=_delivery(p,"manager",route,digest,proof["at"])
    require(manager["target"]!=request["target"] and manager["message"]!=request["message"]
            and manager["turns"][role]!=request["turns"][role])
    if len(present)>=7:
        closed=obj(p/"closed.json")
        require(set(closed)=={"event","closed"} and closed["event"]==p.name and closed["closed"] is True)
        if finish is not None:
            require(finish["status"]=="closed")
            _ordered(finish,tx)
            counts["closed"]+=1


def _legacy_notes(p):
    require(not os.path.lexists(p/"tail.json") and not os.path.lexists(p/"manager-anchor.json"))
    for role in ("ceo","liaison"):
        note=p/(role+".md")
        if os.path.lexists(note):
            st=note.lstat()
            require(stat.S_ISREG(st.st_mode) and st.st_uid==os.getuid() and st.st_nlink==1)


def _legacy(p,scan,n,counts):
    _legacy_notes(p)
    for role in ("ceo","liaison"):
        if os.path.lexists(p/(role+"-verified.json")):
            require(set(obj(p/(role+"-verified.json")))=={"at","turn","receipt","advance"})
    if not os.path.lexists(p/"result.json"):
        return
    r=obj(p/"result.json")
    require(type(r["seq"]) is int and r["seq"]==n and r["at"]>=scan["at"])
    diag=r.get("diag",{})
    first,last=("ceo","liaison") if n%2 else ("liaison","ceo")
    complete=(diag.get("stage")=="complete" and r["status"] in ("candidate","quiet")
              and diag.get(first) in ("candidate","quiet") and diag.get(last)==r["status"])
    if complete:
        counts["localComplete"]+=1
    if r["route"] not in ("candidate","review"):
        return
    require(complete and number(r["at"]) is not None)
    role=r.get("first_role","ceo" if r["route"]=="candidate" else "liaison")
    require(role in ("ceo","liaison") and (role=="ceo" or r["route"]=="review"))
    # A new first-hop snapshot cannot be downgraded by stripping scan.busy.
    intent=p/(role+"-intent.json")
    if os.path.lexists(intent):
        require("busy" not in obj(intent))
    if not os.path.lexists(p/(role+"-verified.json")):
        return
    proof=verified(p,role,r["at"])
    counts["first"]+=1
    if proof["advance"] and os.path.lexists(p/"finished.json"):
        finish=obj(p/"finished.json")
        if finish["status"]=="closed":
            other="liaison" if role=="ceo" else "ceo"
            second=verified(p,other,proof["at"])
            ack=obj(p/"closed.json")
            require(second["advance"] and second["turn"]!=proof["turn"] and
                    number(finish["at"])>=second["at"] and set(ack)=={"event","closed"}
                    and ack["event"]==p.name and ack["closed"] is True)
            counts["closed"]+=1


def _revision(p):
    # A single invocation shares no mutable cache with other snapshot readers.
    return {f.name:(s.st_ino,s.st_size,s.st_ctime_ns,s.st_mtime_ns)
            for f in p.iterdir() for s in [f.lstat()]}


def _coverage(root):
    root=directory(Path(root))
    events=directory(root/"events")
    marker=_revision(root)
    window,limit,period=_window(root)
    counts=dict(scans=0,localComplete=0,first=0,closed=0)
    info=dict(alias="configured",protocol="window-"+str(window[1]["window"]) if window else "legacy",
              limit=limit,counts=counts,found=0,rejected=0,unsupported=0,pending=0,
              gaps=0,noSend=0,oldLocal=0,start=None,end=None,lastAt=None)
    if period:
        info["fromAt"],info["untilAt"]=period
    listing=_revision(events)
    accepted=[]
    slots=defaultdict(list)
    first=window[1].get("firstSeq") if window else None
    for name in listing:
        path=events/name
        if re.fullmatch("[0-9]{1,6}",path.name) and (first or 1)<=int(path.name)<=limit:
            slots[int(path.name)].append(path)
        else:
            info["unsupported"]+=1
    info["found"]=sum(map(len,slots.values()))+info["unsupported"]
    if slots:
        info.update(start=first or min(slots),end=max(slots))
    seen=set()
    last=None
    # Compare UTC instants, not ISO strings with variable fractional precision.
    expired=period is not None and (
        datetime.fromisoformat(stamp(wiki.now()).replace("Z","+00:00")) >=
        datetime.fromisoformat(info["untilAt"].replace("Z","+00:00")))
    info["unfinished"]=0
    info["notSentReasons"]={}
    info["missing"]=[i for i in range(info["start"],max(slots)) if i not in slots] if slots else []
    info["gaps"]=len(info["missing"])
    for n,paths in sorted(slots.items()):
        if len(paths)!=1 or paths[0].name!=f"{n:02d}":
            info["rejected"]+=len(paths)
            continue
        p=paths[0]
        delta=dict.fromkeys(counts,0)
        before=None
        try:
            before=_revision(directory(p))
            if not before:
                info["pending"]+=1
                continue
            scan=obj(p/"scan.json")
            at=number(scan["at"])
            require(at is not None and 0<=at<=253402300799)
            delta["scans"]=1
            hits=set()
            tick=None
            if window:
                tick=number(scan["tick"])
                require(at>=window[1]["at"] and tick>=window[1]["tick"]
                        and abs(at-tick-window[1]["at"]+window[1]["tick"])<5
                        and max(at,tick+window[1]["at"]-window[1]["tick"])<window[2])
                interval=window[0]["day"]["interval_seconds"]
                require(not last or (at-last[0]>=interval and tick-last[1]>=interval))
            if "busy" in scan:
                hits=_single(p,scan,n,delta,window) or set()
                require(not hits & seen)
            else:
                require(not window)
                _legacy(p,scan,n,delta)
            result=obj(p/"result.json") if "result.json" in before else {}
            unsent=result.get("route")=="none"
            if before!=_revision(p):
                info["pending"]+=1
                continue
            seen.update(hits)
            last=(at,tick)
            accepted.append((p,before,delta,unsent,result.get("reason"),"busy" in scan,at))
        except ERRORS:
            try:
                changing=before is not None and before!=_revision(p)
            except ERRORS:
                changing=True
            info["pending" if changing else "rejected"]+=1
    # Recheck earlier contributions after reading the entire segment.
    for p,before,delta,unsent,reason,single,at in accepted:
        try:
            stable=before==_revision(directory(p))
        except ERRORS:
            stable=False
        if not stable:
            info["pending"]+=1
            continue
        for k in counts:
            counts[k]+=delta[k]
        if unsent:
            info["noSend"]+=1
            key=reason if reason in ("seen","changed") else "unknown"
            reasons=info["notSentReasons"]
            reasons[key]=reasons.get(key,0)+1
        info["oldLocal"]+=delta["localComplete"] if not unsent or not single else 0
        info["unfinished" if expired else "pending"]+=int("finished.json" not in before)
        info["lastAt"]=at
    require(listing.keys()==_revision(events).keys())
    final=_revision(root)
    if first is not None:
        require(marker.get("exit.json")==final.get("exit.json"))
    require(all(marker.get(k)==final.get(k) for k in
                ("once.json","config.json","pins.json","night","personal_scout.py","local_models.py")))
    info["partial"]=any(info[k] for k in ("rejected","unsupported","gaps","pending","unfinished"))
    return info


def observations(window):
    info=_coverage(window)
    return None if info["rejected"] or info["unsupported"] or info["gaps"] else info["counts"]



def organizations(c,teams,items,reserved,active):
    runtime=c["runtimeTeam"]
    bindings=defaultdict(set)
    for t,path in c.get("orgs",{}).items():
        bindings[t].add(Path(path))
    if "org" in c:
        bindings[runtime].add(Path(c["org"]))
    owners=defaultdict(set)
    failed=set()
    for t,paths in bindings.items():
        if t not in teams:
            continue
        if len(paths)!=1:
            failed.add(t)
        for path in paths:
            try:
                info=directory(path).stat()
                owners[info.st_dev,info.st_ino].add(t)
            except ERRORS:
                failed.add(t)
    for group in owners.values():
        if len(group)>1:
            failed.update(group)
    for t,paths in bindings.items():
        if t not in teams:
            continue
        try:
            require(t not in failed)
            overrides=c.get("overrides",{}) if t==runtime else {}
            methods=c.get("_methods_path") if t==runtime else None
            native_items(next(iter(paths)),teams[t],items,reserved,overrides,methods)
            active.add(t)
        except ERRORS:
            teams[t].update(state="error",issues=teams[t]["issues"]+1)


def method_goal(guard,row,doc,projected,date):
    policy,checksum=guard
    times=[date(h["at"]) for h in row["history"]]
    frozen=date(doc["frozenAt"])
    require(times==sorted(times) and times[1]<=frozen and (len(times)<3 or frozen<=times[2]))
    require(not doc["conflict"] and projected["state"]!="conflict")
    require(all(row[k]==projected[k] for k in ("metric","before","direction")))
    # A past decision needs its own exact grant. New plans need no per-ID list.
    if row["id"] in policy["history"] or times[0]<date(policy["since"]):
        require(policy["history"][row["id"]]==wiki.fingerprint([checksum,doc]))


def _component(name):
    # Fixed code locations and the same approved bytes as the Manager entry.
    # Never search a source pack, sys.path or bytecode cache for these helpers.
    here=Path(__file__).resolve()
    if name=="capture":
        path=here.parents[1]/"python/src/codex_team_context/rsi_capture.py"
        pin="9e870d0e76050881c5ea35538b7fb90783aa7ab3b394dbe89f960240e1f15fd8"
    else:
        require(name=="goals")
        path=here.with_name("rsi_goals.py")
        pin="febf0d96e5d6805c27c5f9c1a653f310377d911fa7a70355051ccbc45089f8fe"
    try:
        raw=read(path,private=False)
        require(_sha(raw)==pin)
        namespace={"__name__":"_rsi_"+name}
        exec(compile(raw,str(path),"exec"),namespace)
        return namespace
    except ERRORS + (ImportError,SyntaxError):
        return {}


def outcomes(c,registry,items,local,issue,component):
    def label(value,limit):
        require(clean(value,limit)==value and value)
    for k,row in list(items.items()):
        method=row.pop("_method",None)
        native=row.pop("_nativePin",None)
        measure_pin=row.pop("_measurePin",None)
        has_proof=row.pop("_hasProof",False)
        absent=row.pop("_unitAbsent",False)
        mismatch=row.pop("_metricMismatch",False)
        team,rnd,name=k
        try:
            if team not in c.get("roots",{}) or (not native and k not in local):
                require(method is None)
                continue
            root=directory(Path(c["roots"][team]))
            helpers=component("goals")
            keydata=dict(team=team,round=rnd,id=name)
            path=root/helpers["filename"](keydata)
            if not os.path.lexists(path):
                require(method is None)
                continue
            require(root.stat().st_mode & 0o777 == 0o700)
            doc=helpers["unpack"](obj(path),keydata)
            if doc["withdrawn"]:
                require(method is None)
                continue
            t,=(r for r in registry["teams"] if r["id"]==team)
            m,=(m for m in t["members"] if m["role"]=="Manager")
            b=m["binding"]
            require(m["id"]==t["leaderMemberId"] and m["lifecycle"]=="active" and b["hostId"]=="local")
            require(sum(x["binding"]["threadId"]==b["threadId"] for z in registry["teams"] for x in z["members"])==1)
            require(doc["binding"]==helpers["digest"]([team,m["id"],b["threadId"],b.get("revision"),
                                                    c["registry"],registry.get("registryId")]))
            require(doc["native"]==bool(native) and doc["anchor"]==(native or local[k][0]))
            if native:
                org=c.get("orgs",{}).get(team) or c["org"]
                require(obj(Path(org)/"binding.json")["threads"]["manager"]==b["threadId"])
            measurement=row if native or not doc.get("reviewProtocol") else local[k][1]
            if native:
                measurement=dict(row,_metricMismatch=mismatch,_measurePin=measure_pin,_hasProof=has_proof)
                if absent:
                    measurement.pop("unit")
            row["outcome"]=helpers["project"](doc,measurement,label)
            if method is not None:
                method_goal(method,row,doc,row["outcome"],helpers["date"])
            if native and absent:
                row["unit"]=helpers["trial_unit"](doc,measurement) or row["unit"]
        except ERRORS:
            if method is not None:
                del items[k]
            issue(team)


def _capture_key(owner,path,pack,component):
    # Ordinary imports may also use content hashes. A Capture path binds
    # the identity of an item, never a receipt or the pack bytes.
    if not owner or not re.fullmatch(r"[0-9a-f]{64}\.json",path.name):
        return None
    rows=pack.get("items",[])
    require(type(rows) is list)
    for row in rows:
        k=key(row)
        identity=dict(zip(("team","round","id"),k))
        if path.stem==_sha(json.dumps(identity).encode()):
            break
    else:
        return None
    require(k[0]==owner and stat.S_IMODE(path.parent.stat().st_mode)==0o700)
    component("goals")["local_item"](pack,identity,component("capture"))
    return k


def snapshot(c,meter_path=None):
    component=lru_cache(maxsize=2)(_component)  # one snapshot, including failed loads
    teams={}
    registry=obj(Path(c["registry"]))
    require(type(registry["teams"]) is list)
    for r in registry["teams"]:
        t=ident(r["id"])
        require(t not in teams)
        teams[t]=dict(id=t,name=clean(r["name"],64) or "未命名",state="unconnected",issues=0)
    runtime=c["runtimeTeam"]
    items,extras,reserved,conflicts={}, {},set(),set()
    active=set()
    receipts=[]
    incomplete=False
    obs=coverage=None
    organizations(c,teams,items,reserved,active)
    if runtime in teams and "window" in c:
        try:
            coverage=_coverage(c["window"])
            if coverage["rejected"] or coverage["unsupported"] or coverage["gaps"]:
                teams[runtime]["issues"]+=1
            else:
                obs=coverage["counts"]
        except ERRORS:
            coverage={"unavailable":True}
            teams[runtime]["issues"]+=1

    def issue(owner):
        for t in ([owner] if owner else teams):
            teams[t]["issues"]+=1

    sources=[(t,Path(path)) for t,path in c.get("roots",{}).items() if t in teams]
    if "pack" in c:
        sources.append((None,Path(c["pack"])))
    for owner,path in sources:
        try:
            paths=files(path) if owner or path.is_dir() else [path]
        except ERRORS:
            issue(owner)
            incomplete=True
            continue
        for p in paths:
            try:
                pack=obj(p)
                require(set(pack)<= {"items","receipts"} and pack)
                capture=_capture_key(owner,p,pack,component)
                batch=[]
                usage=[]
                rejected=set()
                for field in ("items","receipts"):
                    require(type(pack.get(field,[])) is list)
                    for row in pack.get(field,[]):
                        k=key(row)
                        t,rnd,name=k
                        require(not owner or owner==t)
                        if field=="receipts":
                            require(type(row["receiptId"]) is str)
                            # Items are checked first. Never transfer a rejected
                            # item's receipts to a native winner in another source.
                            if k not in rejected:
                                usage.append(row)
                        elif t in teams:
                            if (t,name) in reserved or teams[t]["state"]=="error":
                                rejected.add(k)
                                teams[t]["issues"]+=1
                                continue
                            value=item(row)
                            anchor=(wiki.fingerprint([row["title"],row["history"][0]["at"]]),row) if capture==k else None
                            batch.append((k,value,anchor))
                # Commit only after the last row. A matching replay keeps the
                # actual Capture record, never an anchor detached from its row.
                for k,value,anchor in batch:
                    if k in extras and value!=extras[k][0]:
                        conflicts.add(k)
                    elif k not in extras or anchor is not None:
                        extras[k]=(value,anchor)
                receipts.extend(usage)
                if owner and pack.get("items")==[]:
                    active.add(owner)
            except ERRORS:
                issue(owner)
                incomplete=True
    for k in conflicts:
        extras.pop(k)
        issue(k[0])
    bad=set()
    if "codexUsage" in c:
        from rsi_board_usage import merge
        try:
            receipts,bad=merge(c["codexUsage"],items,receipts,obj,receipt)
        except ERRORS:
            incomplete=True
            issue(runtime if runtime in teams else None)
    native_keys = set(items)
    local={}
    for k,(value,anchor) in extras.items():
        items[k]=value
        if anchor is not None:
            local[k]=anchor
    outcomes(c,registry,items,local,issue,component)
    native_keys.intersection_update(items)
    eligible = native_keys | (local.keys() & items.keys())
    report,details,waiting = {},{},set()
    if meter_path is None:
        meter_path=c.get("_meter_path")
    if meter_path is not None:
        try:
            from rsi_board_meter import collect, rounds
            charges,joint,details,clashes,status,waiting = collect(
                obj(meter_path),Path(c['registry']),registry,items,eligible,receipts,Path.home()/'.codex',native_keys)
            receipts.extend(charges)
            bad.update(clashes)
            report.update(meter=status,sharedUsage=joint)
        except Exception:
            # Preserve the trusted board during a meter outage. Never expose paths.
            report.update(meter={"state":"unavailable"},sharedUsage=[])
    for k in account(items,receipts,incomplete,bad):
        if k[0] in teams:
            issue(k[0])
    if report and report["meter"].get("state")!="unavailable":
        report["roundUsage"]=rounds(items,report["sharedUsage"])
    for k in waiting:
        items[k]["tokens"]["awaitingTerminal"]=True
    for k,parts in details.items():
        if items[k]['tokens']['coverage']!='conflict':
            items[k]['tokens']['breakdown']=parts
    for t,team in teams.items():
        if team["state"]=="error":
            continue
        values=[v for k,v in items.items() if k[0]==t]
        if values:
            team["state"]="historical" if all(
                v["scope"].startswith("历史") for v in values) else "connected"
        elif team["issues"]:
            team["state"]="error"
        elif t in active:
            team["state"]="empty"
    return dict(**report,asOf=wiki.now(),teams=list(teams.values()),observations=obs,windowCoverage=coverage,
                items=sorted(items.values(),key=lambda r:(r["at"],key(r)),reverse=True))
