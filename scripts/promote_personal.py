"""Offline personal release. No imports from the installation, no service control."""
import argparse
from contextlib import ExitStack
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import sys
import tempfile

LIB = Path(__file__).resolve().parents[1]/"python/src/codex_team_context"
HEADER = b"#!/usr/bin/python3 -IBS\n"
# Old installed bytes (including shebang for executables); Explore has a
# path-dependent header, so pin its body and reconstruct its entire prefix.
OLD = {
    "cycle":"24863974f80de15d2f94b0d35c976d36af8f251225e9ca363c5826e120ba1815",
    "personal_learning.py":"bce6210cfac834f5e7a8cb2dbdfafe2d5d559759eba5848f64c48688a2ece6e1",
    "explore":"e8497d52db6fb95d5a23294a11dd0d06eab9ad3011be830984c26b12fb43295c",
    "learn":"663c5e2e5ab02df6333a2f7d2d23ff3d3718854f1405753048f522f966d308ca",
    "local_wiki.py":"2d77a4e2973dd4054fd7725bd8c548caea9e0c5796f2925117782fa00c274b00",
}
NEW = {
    "personal_cycle.py":"d1b5b78b0162e95d05efea1c8a916b8a872f66a7fc6a05dd44d519f1822b473d",
    "personal_learning.py":"338389c125cf1d714913351d54e0a8757d6aaf2b58e6057835aa51ae5342ca01",
    "personal_explore.py":"cc37abd3d2b34dc49f6a4a84536952e8f8f2849f74ab54963d8b0a0b95de4cd9",
    "local_wiki.py":"653cf5749feb9c3e8c5050b4c6ae2e6b256f9f9f9bbfa7f4e9d3965662efc459",
}


class Refused(Exception):
    pass


def check(ok, reason="unsafe"):
    if not ok:
        raise Refused(reason)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def directory(p):
    s = p.lstat()
    check(p.resolve(strict=True)==p and stat.S_ISDIR(s.st_mode)
          and s.st_uid==os.getuid() and stat.S_IMODE(s.st_mode)==0o700)
    return p


def read(p, mode=0o600):
    check(p.resolve(strict=True)==p)
    with os.fdopen(os.open(p, os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK),"rb") as f:
        s = os.fstat(f.fileno())
        check(stat.S_ISREG(s.st_mode) and s.st_nlink==1 and s.st_uid==os.getuid()
              and s.st_size<=16*1024*1024 and (stat.S_IMODE(s.st_mode)==mode
              if mode else not s.st_mode & 0o022))
        data = f.read(s.st_size+1)
        end = p.lstat()
        check(len(data)==s.st_size and os.path.samestat(s,end) and s.st_mtime_ns==end.st_mtime_ns)
        return data


def source(name):
    data = read(LIB/name, None)
    check(sha(data)==NEW[name],"candidate_drift")
    return data


def unique(pairs):
    check(len(dict(pairs))==len(pairs))
    return dict(pairs)


def lock(stack, path, file=False):
    if file:
        read(path)
    else:
        directory(path)
    fd = os.open(path, os.O_RDONLY|os.O_NOFOLLOW|(0 if file else os.O_DIRECTORY))
    stack.callback(os.close,fd)
    fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
    check(os.path.samestat(os.fstat(fd),path.lstat()))


def idle(folder, hub):
    state = folder/"state.json"
    if not hub and not os.path.lexists(state):
        return
    data = json.loads(read(state), object_pairs_hook=unique)
    for item in data["items"].values():
        check(type(item) is dict and "pending" not in item,"pending")
    if hub:
        for ticket in data["tickets"].values():
            check(type(ticket) is dict and ticket.get("receipt"),"unsettled")


def prefix(org, hub, cycle, learning):
    lib = org/"lib/codex_team_context"
    for p in (org/"bin",org/"lib",lib):
        directory(p)
    check(read(lib/"__init__.py")==b"")
    wiki = sha(read(org/"bin/wiki",0o700))
    body = sha(read(lib/"personal_wiki.py"))
    models = sha(read(hub/"local_models.py"))
    check(wiki=="a5d4f36832834e9bf9f3ff4027b49c9f855497327c536156f2502106276be433"
          and body=="d936e397ec04f7e6903c7900845e4551eac21907f070f5ba5836031d02b60df8"
          and models=="4d58f12aadcefbcefb4d859017b3ed573ee76dce6da77877747d0028d1176915","dependency_drift")
    cfg = read(hub/"config.json")
    owner = json.loads(cfg,object_pairs_hook=unique)["owner"]
    check(owner and owner==os.environ.get("CODEX_THREAD_ID"),"owner")
    pins = [wiki,cycle,body,learning,models,sha(read(org/"binding.json")),sha(cfg)]
    return HEADER+("ORG, HUB, PINS = %r\n" % ((str(org),str(hub),pins),)).encode()


def layout(base, org, group, stack):
    lock(stack,base)
    directory(org)
    check(not base.is_relative_to(org) and not org.is_relative_to(base))
    if group=="daily":
        folder = base/"ceo-daily"
        lock(stack,folder)
        idle(folder,False)
        return {folder/"learn":HEADER+source("personal_learning.py")}, b""
    if group=="wiki":
        root = directory(base/"l6-personal-mac")
        home = root/"personal-local"
        lock(stack,home)
        if os.path.lexists(home/".resident.lock"):
            lock(stack,home/".resident.lock",True)
        for name in ("source","python","src","codex_team_context"):
            root = directory(root/name)
        return {root/"local_wiki.py":source("local_wiki.py")}, b""
    check(group=="hub")
    hub = base/"organization-cycle"
    lock(stack,org/"data")
    lock(stack,hub)
    idle(hub,True)
    cycle = HEADER+source("personal_cycle.py")
    learning = source("personal_learning.py")
    old = prefix(org,hub,OLD["cycle"],OLD["personal_learning.py"])
    new = prefix(org,hub,sha(cycle),sha(learning))
    return {hub/"cycle":cycle, hub/"personal_learning.py":learning,
            org/"bin/explore":new+source("personal_explore.py")}, old


def mode(path):
    return 0o600 if path.suffix==".py" else 0o700


def sync(path):
    fd = os.open(path,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def replace(path, expected, raw):
    directory(path.parent)
    with tempfile.NamedTemporaryFile(dir=path.parent,delete=False) as f:
        tmp = Path(f.name)
        try:
            os.fchmod(f.fileno(),mode(path))
            f.write(raw)
            f.flush()
            os.fsync(f.fileno())
            check(read(path,mode(path))==expected,"drift")
            os.replace(tmp,path)
            sync(path.parent)
        finally:
            tmp.unlink(missing_ok=True)


def snapshot(files):
    return {p:read(p,mode(p)) for p in files}


def verify(files):
    check(snapshot(files)==files,"verify")
    for p,raw in files.items():
        compile(raw,p.name,"exec")


def change(before, after, postcheck):
    try:
        for p in after:
            if before[p]!=after[p]:
                replace(p,before[p],after[p])
        verify(after)
        postcheck()
    except BaseException:
        failed = False
        for p in reversed(list(before)):
            try:
                if read(p,mode(p))!=before[p]:
                    replace(p,after[p],before[p])
            except BaseException:
                failed = True
        check(not failed and snapshot(before)==before,"recovery_required")
        raise Refused("restored_preoperation") from None


def backup(folder, files, create=False):
    if create and not os.path.lexists(folder):
        with tempfile.TemporaryDirectory(dir=folder.parent) as stage:
            for p,raw in files.items():
                with (Path(stage)/p.name).open("xb") as f:
                    f.write(raw)
                    f.flush()
                    os.fsync(f.fileno())
            sync(stage)
            check(not os.path.lexists(folder))
            os.rename(stage,folder)
            sync(folder.parent)
    directory(folder)
    check({p.name for p in folder.iterdir()}=={p.name for p in files})
    return {p:read(folder/p.name) for p in files}


def run(args):
    with ExitStack() as stack:
        base, org, group = args.base,args.org,args.group
        new, old_prefix = layout(base,org,group,stack)
        current = snapshot(new)
        def is_old(p,raw):
            if p.name=="explore":
                return raw.startswith(old_prefix) and sha(raw[len(old_prefix):])==OLD[p.name]
            return sha(raw)==OLD[p.name]
        check(all(raw==new[p] or is_old(p,raw) for p,raw in current.items()),"drift")
        status = "new" if current==new else "old" if all(is_old(p,v) for p,v in current.items()) else "mixed"
        approved = args.approved
        if approved:
            check(re.fullmatch("[0-9a-f]{64}",approved),"approval")
        if status=="old":
            old = current
        elif not approved and args.action=="plan":
            return dict(status=status,installed={p.name:sha(raw) for p,raw in current.items()})
        else:
            check(approved,"approval")
            folder = directory(base/(".promote-"+approved))
            old = backup(folder,new)
            check(all(is_old(p,v) for p,v in old.items()),"backup_drift")
        for p in new:
            compile(new[p],p.name,"exec")
            compile(old[p],p.name,"exec")
        manifest = {p.name:dict(old=sha(old[p]),new=sha(new[p])) for p in new}
        token = sha(json.dumps([str(base),str(org),group,manifest],sort_keys=True).encode())
        result = dict(status=status,approval=token,files=manifest)
        if args.action=="plan":
            return result
        check(approved==token,"approval")
        def postcheck():
            if group=="hub":
                hub = base/"organization-cycle"
                check(prefix(org,hub,OLD["cycle"],OLD["personal_learning.py"])==old_prefix,
                      "binding_changed")
                idle(hub,True)
            elif group=="daily":
                idle(base/"ceo-daily",False)
            check(backup(base/(".promote-"+token),old)==old,"backup_drift")

        if args.action=="verify":
            check(status=="new","not_new")
            verify(new)
            postcheck()
            return result
        check(args.quiescent,"maintenance_required")
        if args.action=="apply":
            check(status=="old","not_old")
            check(backup(base/(".promote-"+token),old,create=True)==old,"backup_drift")
            change(old,new,postcheck)
            result["status"]="new"
        else:
            check(args.action=="rollback" and status in ("new","mixed"),"not_upgraded")
            change(current,old,postcheck)
            result["status"]="old"
        return result


def main():
    parser=argparse.ArgumentParser(allow_abbrev=False)
    parser.add_argument("--base",type=Path,required=True)
    parser.add_argument("--org",type=Path,required=True)
    parser.add_argument("--group",choices=("hub","daily","wiki"),required=True)
    parser.add_argument("action",nargs="?",choices=("plan","apply","verify","rollback"),default="plan")
    parser.add_argument("--approved")
    parser.add_argument("--quiescent",action="store_true")
    try:
        print(json.dumps(run(parser.parse_args())))
        return 0
    except Exception as exc:
        reason = str(exc) if isinstance(exc,Refused) else "busy" if isinstance(exc,BlockingIOError) else "unsafe"
        print(json.dumps(dict(status="refused",reason=reason)))
        return 1


if __name__=="__main__":
    os.umask(0o077)
    sys.exit(main())
