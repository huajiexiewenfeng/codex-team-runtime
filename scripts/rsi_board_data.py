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
import stat
import sys
import unicodedata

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
    for team,path in c.get("orgs",{}).items():
        ident(team)
        require(type(path) is str and Path(path).is_absolute())
    require(isinstance(c.get("roots",{}),dict) and isinstance(c.get("overrides",{}),dict))
    for p in [c["registry"],*(c[k] for k in ("org","window","pack") if k in c),*c.get("roots",{}).values()]:
        require(Path(p).is_absolute())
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


def native(data,folder,name,team,overrides):
    rows,pin=imp.read_record(wiki,folder,name)
    ref=rows[0]["request"]["source"]
    require(pin and imp.current(wiki,data,ref)==pin)
    page=wiki.load_page(data/ref["scope"]/(ref["id"]+".md"),ref["scope"])[-1]
    require(page["kind"]=="research" and wiki.fingerprint(page)==pin)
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
    require(type(overrides) is dict)
    for k in ("round","title","unit","sample","scope","change","metric","reason"):
        if k in overrides:
            record[k]=overrides[k]
    from rsi_board_notes import describe
    return item(describe(record,rows,overrides))


def native_items(org,team,items,reserved,overrides):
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
                record=native(data,folder,p.stem,team["id"],overrides.get(p.stem,{}))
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


def observations(window):
    events=directory(directory(Path(window))/"events")
    counts=dict(scans=0,localComplete=0,first=0,closed=0)
    for n in range(1,193):
        p=events/f"{n:02d}"
        if not os.path.lexists(p):
            continue
        directory(p)
        scan=obj(p/"scan.json")
        require(number(scan["at"]) is not None)
        counts["scans"]+=1
        if not os.path.lexists(p/"result.json"):
            continue
        r=obj(p/"result.json")
        require(type(r["seq"]) is int and r["seq"]==n and r["at"]>=scan["at"])
        diag=r.get("diag",{})
        first,last=("ceo","liaison") if n%2 else ("liaison","ceo")
        complete=(diag.get("stage")=="complete" and r["status"] in ("candidate","quiet")
                  and diag.get(first) in ("candidate","quiet") and diag.get(last)==r["status"])
        if complete:
            counts["localComplete"]+=1
        if r["route"] not in ("candidate","review"):
            continue
        require(complete and number(r["at"]) is not None)
        role=r.get("first_role","ceo" if r["route"]=="candidate" else "liaison")
        require(role in ("ceo","liaison") and (role=="ceo" or r["route"]=="review"))
        if not os.path.lexists(p/(role+"-verified.json")):
            continue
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
    return counts if counts["scans"] else None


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
            native_items(next(iter(paths)),teams[t],items,reserved,overrides)
            active.add(t)
        except ERRORS:
            teams[t].update(state="error",issues=teams[t]["issues"]+1)


def snapshot(c):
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
    obs=None
    organizations(c,teams,items,reserved,active)
    if runtime in teams and "window" in c:
        try:
            obs=observations(c["window"])
        except ERRORS:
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
                batch=[]
                usage=[]
                for field in ("items","receipts"):
                    require(type(pack.get(field,[])) is list)
                    for row in pack.get(field,[]):
                        k=key(row)
                        t,rnd,name=k
                        require(not owner or owner==t)
                        if field=="receipts":
                            require(type(row["receiptId"]) is str)
                            usage.append(row)
                        elif t in teams:
                            if (t,name) in reserved or teams[t]["state"]=="error":
                                teams[t]["issues"]+=1
                                continue
                            batch.append((k,item(row)))
                for k,value in batch:
                    if k in extras and value!=extras[k]:
                        conflicts.add(k)
                    extras[k]=value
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
    items.update(extras)
    for k in account(items,receipts,incomplete,bad):
        if k[0] in teams:
            issue(k[0])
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
    return dict(asOf=wiki.now(),teams=list(teams.values()),observations=obs,
                items=sorted(items.values(),key=lambda r:(r["at"],key(r)),reverse=True))
