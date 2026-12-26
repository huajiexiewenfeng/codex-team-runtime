"""Join independent, host-attested local turn assignments and final usage."""
from collections import defaultdict
from datetime import datetime
import hashlib
import json
from pathlib import Path
from uuid import UUID

COMMON = set("team round id op actor version at hostId threadId turnId exclusive".split())
FINAL = COMMON | {"status","startedAt","completedAt","usage"}
FIELDS = ("input_tokens","cached_input_tokens","output_tokens","reasoning_output_tokens","total_tokens")
CAMEL = ("inputTokens","cachedInputTokens","outputTokens","reasoningOutputTokens","totalTokens")
MAX = 2**53-1
ERRORS = (KeyError,ValueError,TypeError,AttributeError,OverflowError,RuntimeError,OSError)


def check(ok):
    if not ok:
        raise ValueError()


def moment(s):
    check(type(s) is str and "T" in s)
    value=datetime.fromisoformat(s[:-1]+"+00:00" if s.endswith("Z") else s)
    check(value.tzinfo is not None)
    return value


def turn(row):
    for k in ("threadId","turnId"):
        value=row[k]
        check(type(value) is str and UUID(value).int and str(UUID(value))==value)
    return hashlib.sha256(("codex-turn|"+row["threadId"]+"|"+row["turnId"]).encode()).hexdigest()


def counts(raw):
    check(type(raw) is dict)
    fields=FIELDS if set(raw)==set(FIELDS) else CAMEL
    check(set(raw)==set(fields))
    a,b,d,r,total=(raw[f] for f in fields)
    check(all(type(n) is int and 0<=n<=MAX for n in (a,b,d,r,total)))
    check(b<=a and r<=d and a+d==total)
    return total,a,b,d


def action(native,roles,k,b):
    check(set(b)==COMMON and b["exclusive"] is True and type(b["version"]) is int)
    team,rnd,name=k
    check(b["hostId"]=="local" and roles[b["threadId"]]==[(team,b["actor"])])
    history=native[k]["history"]
    check(1<=b["version"]<=len(history))
    row=history[b["version"]-1]
    check((row["op"],row["actor"])==(b["op"],b["actor"]))
    at=moment(b["at"])
    check(at==moment(row["at"]))
    # The verified history position uniquely fixes op, actor and timestamp.
    return k,b["version"]


def project(k,b,r,rid):
    team,rnd,name=k
    check(set(r)==FINAL and r["exclusive"] is True and r["status"]=="completed")
    check(type(r["version"]) is int and all(b[f]==r[f] for f in COMMON))
    check(moment(r["startedAt"])<=moment(b["at"])<=moment(r["completedAt"]))
    total,a,cached,d=counts(r["usage"])
    return dict(team=team,round=rnd,id=name,receiptId=rid,source="Codex",coverage="partial",
                total=total,input=a,cached=cached,output=d)


def merge(cfg,native,pack,load,receipt):
    """Only verified native keys are eligible. Never return a raw host row."""
    check(type(cfg) is dict and set(cfg)=={"roles","bindings","receipts"})
    check(cfg["bindings"]!=cfg["receipts"])
    roles=defaultdict(list)
    for team,group in cfg["roles"].items():
        if type(group) is dict:
            for actor,thread in group.items():
                if type(thread) is str:
                    roles[thread].append((team,actor))
    buckets=defaultdict(lambda:defaultdict(dict))
    owners=defaultdict(set)
    keys=defaultdict(set)
    for field in ("bindings","receipts"):
        try:
            doc=load(Path(cfg[field]))
            check(set(doc)=={field} and type(doc[field]) is list)
        except ERRORS:
            continue
        for row in doc[field]:
            try:
                rid=turn(row)
                owners[row["turnId"]].add(rid)
                k=(row["team"],row["round"],row["id"])
                keys[rid].add(k)
                buckets[rid][field][json.dumps(row,sort_keys=True)]=row
            except ERRORS:
                if isinstance(row,dict) and type(row.get("turnId")) is str:
                    owners[row["turnId"]].add(None)
    # Index assignments before joining costs. A delayed receipt cannot make
    # two competing exclusive assignments temporarily appear unambiguous.
    claims=defaultdict(set)
    for rid,parts in buckets.items():
        for binding in parts.get("bindings",{}).values():
            try:
                k=(binding["team"],binding["round"],binding["id"])
                claims[action(native,roles,k,binding)].add(rid)
            except ERRORS:
                continue
    contested={rid for group in claims.values() if len(group)>1 for rid in group}
    out=[]
    overlaps=defaultdict(list)
    bad=set()
    for row in pack:
        rid=row["receiptId"]
        if rid not in buckets:
            out.append(row)
            continue
        k=(row["team"],row["round"],row["id"])
        keys[rid].add(k)
        overlaps[rid].append(row)
    for rid,parts in buckets.items():
        try:
            check(rid not in contested)
            k,=keys[rid]
            if len(parts)==1 and not overlaps[rid] and all(len(v)==1 for v in parts.values()):
                continue  # Late counterpart, no cost and no claim of conflict.
            b,=parts["bindings"].values()
            r,=parts["receipts"].values()
            check(len(owners[b["turnId"]])==1)
            action(native,roles,k,b)
            row=project(k,b,r,rid)
            for existing in overlaps[rid]:
                check(receipt(existing)[:5]==receipt(row)[:5])
            out.append(row)
        except ERRORS:
            bad.update(keys[rid])
    return out,bad
