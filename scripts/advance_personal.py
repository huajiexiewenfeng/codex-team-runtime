"""Manager-only foreground advance of one daily prompt. No arbitrary payloads."""
import argparse
import ast
from contextlib import ExitStack
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import promote_personal as ship
sys.path.pop(0)
from promote_personal import check, read, sha, directory, unique

LEARN = "338389c125cf1d714913351d54e0a8757d6aaf2b58e6057835aa51ae5342ca01"
HOST = "a5d4f36832834e9bf9f3ff4027b49c9f855497327c536156f2502106276be433"
WIKI = "d936e397ec04f7e6903c7900845e4551eac21907f070f5ba5836031d02b60df8"
IMPROVE = "af372dae767bf27c2e8106c37d7a34adac1d23f218336f8faf5fe23d5aa5c620"


def encode(value):
    return json.dumps(value,sort_keys=True,allow_nan=False,separators=(",",":")).encode()


def load(raw):
    return json.loads(raw,object_pairs_hook=unique)


def entry(org):
    lib = org/"lib/codex_team_context"
    for p in (org,org/"bin",org/"data",org/"lib",lib):
        directory(p)
    check(not read(lib/"__init__.py") and sha(read(lib/"personal_wiki.py"))==WIKI
          and sha(read(org/"bin/wiki",0o700))==HOST,"wiki_drift")
    code = read(org/"bin/improve",0o700)
    prefix = ship.HEADER+("PINS = %r\n" % ((HOST,WIKI),)).encode()
    check(code.startswith(prefix) and sha(code[len(prefix):])==IMPROVE,"improve_drift")
    binding = read(org/"binding.json")
    check(load(binding)["threads"]["manager"]==os.environ["CODEX_THREAD_ID"],"manager")
    return sha(binding)


def query(org, name, request):
    proc = subprocess.run([org/"bin"/name],input=encode(request),capture_output=True,
                          timeout=10,check=True,cwd="/",
                          env={"CODEX_THREAD_ID":os.environ["CODEX_THREAD_ID"]})
    return load(proc.stdout)


def evidence(org,key):
    data = org/"data"
    record = read(directory(data/".improve")/(key+".json"))
    ref = load(record)["rows"][0]["request"]["source"]
    check(ref["scope"] in ("team","shared") and re.fullmatch("[A-Za-z0-9][A-Za-z0-9_-]{0,79}",ref["id"]))
    folder = directory(data/ref["scope"])
    tomb = folder/".withdrawn.json"
    return (sha(record),sha(read(folder/(ref["id"]+".md"))),
            sha(read(tomb)) if os.path.lexists(tomb) else None)


def decision(org,key,manifest,stack):
    before = evidence(org,key)
    result = query(org,"improve",dict(op="get",id=key))
    ship.lock(stack,org/"data")
    check(before==evidence(org,key),"source_changed")
    check(result.get("stage")=="decide" and result["ok"] is True and result["id"]==key
          and result["comparison"]=="better","decision")
    rows = result["history"]
    check(len(rows) in (5,6) and result["version"]==len(rows))
    req = [row["request"] for row in rows]
    actors = [row["actor"] for row in rows]
    check([q["op"] for q in req]==["propose","plan","measure"]+["review"]*(len(rows)-4)+["decide"]
          and all(q["id"]==key and q["expected"]==i for i,q in enumerate(req)))
    check(actors[1:3]==["manager","manager"] and actors[-1]=="manager"
          and any(a!=actors[0] for a in actors[3:-1])
          and all(q["choice"]=="keep" for q in req[3:]),"review")
    check(req[1]["original"]==manifest["old"] and req[2]["candidate"]==manifest["new"]
          and req[2]["guard"]=="pass" and req[2]["proof"]==manifest["tests"],"proof")
    manifest.update(version=len(rows),decision=sha(encode(result)),record=before[0])


def render(anchor,values):
    # Parse only the pinned template. Replace the exact UTF-8 byte spans of
    # top-level literal values with repr(str); never parse a supplied program.
    lines = anchor.splitlines(keepends=True)
    slots = {}
    for node in ast.parse(anchor).body:
        if isinstance(node,ast.Assign) and isinstance(node.targets[0],ast.Name):
            key = node.targets[0].id
            if key in ("FIRST","REVIEW"):
                v = node.value
                check(isinstance(v,ast.Constant) and type(v.value) is str)
                slots[key]=(len(b"".join(lines[:v.lineno-1]))+v.col_offset,
                            len(b"".join(lines[:v.end_lineno-1]))+v.end_col_offset, v.value)
    check(set(slots)=={"FIRST","REVIEW"} and values.keys()<=slots.keys(),"prompt")
    out = anchor
    for key in reversed(slots):
        if key in values:
            value = values[key]
            check(type(value) is str and value.strip() and len(value.encode())<=2048,"prompt")
            start,end,default = slots[key]
            if default == value:
                continue
            out = out[:start]+repr(value).encode()+out[end:]
    return ship.HEADER+out


def status(folder):
    ship.idle(folder,False)
    for sub in ("inbox","notes"):
        directory(folder/sub)
    state = folder/"state.json"
    if os.path.lexists(state):
        raw = read(state)
        check(len(raw)<=4194304 and load(raw).get("last")!="pending","pending")


def write_once(path,raw):
    if not os.path.lexists(path):
        with path.open("xb") as f:
            f.write(raw)
            f.flush()
            os.fsync(f.fileno())
        ship.sync(path.parent)
    check(read(path)==raw,"conflict")


def update_ledger(path,expected,data):
    # The executable publisher uses 0700; journal data must stay 0600.
    with tempfile.NamedTemporaryFile(dir=path.parent,delete=False) as f:
        tmp = Path(f.name)
        try:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
            check(read(path)==expected,"ledger_changed")
            os.replace(tmp,path)
            ship.sync(path.parent)
            check(read(path)==data,"ledger_changed")
        finally:
            tmp.unlink(missing_ok=True)


def run(args):
    key,action = args.id,args.action
    check(re.fullmatch("[a-z0-9][a-z0-9_-]{0,47}",key))
    org,base = args.org,args.base
    binding = entry(org)
    check(query(org,"wiki",{"op":"status"})==dict(ok=True,actor="manager"),"manager")
    anchor = ship.source("personal_learning.py")
    check(sha(anchor)==LEARN)
    with ExitStack() as stack:
        ship.lock(stack,base)
        folder = base/"ceo-daily"
        ship.lock(stack,folder)
        status(folder)
        exe = folder/"learn"
        root = directory(base/".daily-advance")
        work = directory(root/key)
        ledger = root/"ledger.json"
        initial = encode(dict(active=[],events={}))
        raw = read(ledger) if os.path.lexists(ledger) else initial
        log = load(raw)
        active,events = log["active"],log["events"]
        previous = events.get(key)
        values = {}
        current = render(anchor,values)
        for name in active:
            event = events[name]
            check(not event["retired"] and event["old"]==sha(current) and event["binding"]==binding)
            parent = current
            values.update(event["patch"])
            current = render(anchor,values)
            check(sha(current)==event["new"])
        check(read(exe,0o700)==current,"drift")
        if previous:
            check(args.approved==previous["approval"] and previous["binding"]==binding
                  and previous["domain"]==sha(encode([str(base),str(org)])),"conflict")
            if previous["retired"]:
                check(action=="rollback","retired")
                return dict(status="rolled_back",replay=True)
            check(active and active[-1]==key,"superseded")
            old = read(work/"before")
            check(old==parent and sha(old)==previous["old"],"backup")
            new = current
        else:
            check(action in ("preview","inspect","apply"),"unknown")
            patch = load(read(work/"prompt.json"))
            check(type(patch) is dict and len(patch)==1)
            old,new = current,render(anchor,dict(values,**patch))
            check(old!=new and all(values.get(k)!=v for k,v in patch.items()),"unchanged")
        manifest = dict(id=key,domain=sha(encode([str(base),str(org)])),binding=binding,
                        old=sha(old),new=sha(new))
        if action=="preview":
            return manifest
        undo = action=="rollback"
        if not undo:
            if previous:
                patch = previous["patch"]
                check(encode(patch)==encode(load(read(work/"prompt.json"))),"prompt")
            tests = read(work/"tests.json")
            report = load(tests)
            check(report["passed"] is True and type(report["evidence"]) is str and report["evidence"].strip()
                  and all(report[k]==manifest[k] for k in ("id","old","new")),"tests")
            manifest.update(tests=sha(tests),prompt=sha(encode(patch)))
            decision(org,key,manifest,stack)
            token = sha(encode(manifest))
            if action=="inspect":
                return dict(manifest=manifest,approval=token)
            check(args.approved==token and encode(load(read(work/"approval.json")))==encode(manifest),"approval")
            if previous:
                return dict(status="current",replay=True)
        else:
            # No new release on rollback, even if the original source has since been withdrawn.
            ship.lock(stack,org/"data")
            check(sha(encode(load(read(work/"approval.json"))))==args.approved,"approval")
        check(args.quiescent and action in ("rollback","apply"),"maintenance_required")
        check(binding==entry(org),"binding")
        write_once(ledger,raw)
        if undo:
            active.pop()
            previous["retired"]=True
        else:
            write_once(work/"before",old)
            active.append(key)
            events[key]=dict(manifest,approval=token,patch=patch,retired=False)
        updated = encode(log)
        check(len(updated)<=4194304)
        def postcheck():
            check(entry(org)==binding)
            status(folder)
            # Only the exact reconstructed executable, never input files.
            check(read(exe,0o700)==(old if undo else new))
            report = subprocess.run([str(exe),"status"],env={},cwd="/",timeout=10,
                                    check=True,capture_output=True)
            check(load(report.stdout)["status"] not in ("locked","pending","uncertain"))
            update_ledger(ledger,raw,updated)
        try:
            ship.change({exe:current},{exe:old if undo else new},postcheck)
        except BaseException:
            if read(ledger)==updated and read(exe,0o700)==current:
                update_ledger(ledger,updated,raw)
            raise
        return dict(status="rolled_back" if undo else "applied",replay=False)


def main():
    parser = argparse.ArgumentParser(allow_abbrev=False)
    parser.add_argument("--base",type=Path,required=True)
    parser.add_argument("--org",type=Path,required=True)
    parser.add_argument("--id",required=True)
    parser.add_argument("action",choices=("preview","inspect","apply","verify","rollback"))
    parser.add_argument("--approved")
    parser.add_argument("--quiescent",action="store_true")
    try:
        print(json.dumps(run(parser.parse_args())))
        return 0
    except Exception as exc:
        reason = str(exc) if isinstance(exc,ship.Refused) else "busy" if isinstance(exc,BlockingIOError) else "unsafe"
        print(json.dumps(dict(status="refused",reason=reason)))
        return 1


if __name__=="__main__":
    os.umask(0o077)
    sys.exit(main())
