"""Single-source observation. Artifact names never become filesystem operations."""
from datetime import datetime, timezone
from decimal import Decimal
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import sys
import tempfile


def require(ok):
    if not ok:
        raise ValueError()


def unique(pairs):
    result = dict(pairs)
    require(len(result)==len(pairs))
    return result


def invalid(_):
    raise ValueError()


def parse(raw):
    return json.loads(raw.decode("utf8"), object_pairs_hook=unique,
                      parse_constant=invalid, parse_float=Decimal)


def utc(value):
    require(isinstance(value,str) and re.fullmatch(
        r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(?:\.[0-9]{1,6})?(?:Z|\+00:00)",value))
    value = re.sub(r"\.([0-9]+)",lambda m: "."+m[1].ljust(6,"0"),value)
    return datetime.fromisoformat(value.replace("Z","+00:00"))


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def valid(x):
    return isinstance(x,str) and re.fullmatch("[a-f0-9]{64}",x)


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def private(path,folder=False):
    s = path.lstat()
    require(path.is_absolute() and path.resolve(strict=True)==path and s.st_uid==os.getuid())
    require(stat.S_IMODE(s.st_mode)==(0o700 if folder else 0o600))
    require(stat.S_ISDIR(s.st_mode) if folder else stat.S_ISREG(s.st_mode) and s.st_nlink==1)


def stamp(s):
    require(stat.S_ISREG(s.st_mode) and s.st_nlink==1)
    return [s.st_dev,s.st_ino,s.st_size,s.st_mtime_ns,s.st_ctime_ns]


def check_path(path,root):
    require(path.is_absolute() and path.name=="state.json" and path.resolve(strict=True)==path)
    require(not root.is_relative_to(path.parent) and not path.is_relative_to(root))
    return stamp(path.lstat())


def video(a):
    path = a.get("path")
    if any(isinstance(a.get(k),str) and a[k].lower().startswith("video/")
           for k in ("type","mime","mediaType","mimeType","contentType")):
        return True
    if not isinstance(path,str) or not path.strip():
        return None
    return bool(re.search(r"\.(mp4|mov|m4v|webm|mkv|avi|mpeg|mpg|m2ts|ts|wmv|flv|3gp|ogv|mxf)$",
                          path.strip(),re.I))


def collect(doc,cfg):
    require(doc["team"]["id"]==cfg["team"] and type(doc["events"]) is list)
    start = utc(cfg["start"])
    found = {}
    missing = 0
    for event in doc["events"]:
        if type(event) is not dict or not isinstance(event.get("type"),str):
            missing += 1
            continue
        if event["type"]!="submit":
            continue
        try:
            if utc(event["at"])<start:
                continue
            sub = event["submission"]
            artifacts = sub["artifacts"]
            require(type(artifacts) is list and artifacts)
        except (KeyError,ValueError,TypeError):
            missing += 1
            continue
        for i,a in enumerate(artifacts):
            is_video = video(a) if isinstance(a,dict) else None
            if is_video is False:
                continue
            if is_video is None or not valid(a.get("sha256")):
                missing += 1
                continue
            ids = [event.get("id"),sub.get("taskId")]
            if not all(isinstance(x,str) and x.strip() for x in ids):
                missing += 1
            ref = digest(json.dumps([*ids,i,a["sha256"]],ensure_ascii=True).encode())[:24]
            found.setdefault(a["sha256"],ref)
    return found,missing


def observe(root,cfg,state):
    path = Path(cfg["state"])
    before = check_path(path,root)
    with os.fdopen(os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK),"rb") as f:
        require(stamp(os.fstat(f.fileno()))==before)
        result = None
        if before!=state["stamp"] or state["error"]:
            raw = f.read()
            require(len(raw)==before[2])
            result = collect(parse(raw),cfg)
        require(stamp(os.fstat(f.fileno()))==before and check_path(path,root)==before)
    if result is not None:
        found,missing = result
        for sha,ref in found.items():
            state["entries"].setdefault(sha,ref)
        state.update(stamp=before,unresolved=missing)
    state.update(lastSuccess=now(),error=None)


def save(path,state):
    fd,tmp = tempfile.mkstemp(dir=path.parent)
    try:
        with os.fdopen(fd,"wb") as f:
            f.write(json.dumps(state,sort_keys=True).encode())
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp,path)
        fd = os.open(path.parent,os.O_DIRECTORY|os.O_RDONLY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)
    finally:
        Path(tmp).unlink(missing_ok=True)


def operate(root,cmd,req=None):
    private(root,True)
    fd = os.open(root,os.O_DIRECTORY|os.O_NOFOLLOW|os.O_RDONLY)
    try:
        fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
        index = root/"index.json"
        config = root/"source.json"
        private(config)
        private(index)
        raw = config.read_bytes()
        state = parse(index.read_bytes())
        require(state["binding"]==digest(raw))
        done = state["done"]
        entries = state["entries"]
        require(done.keys()<=entries.keys() and all(valid(k) for k in entries)
                and all(valid(v) for v in done.values()))
        if cmd=="once":
            try:
                observe(root,parse(raw),state)
            except OSError:
                state["error"]="source_unavailable"
            except Exception:
                state["error"]="invalid_or_changed"
            save(index,state)
        elif cmd=="mark":
            require(type(req) is dict and set(req)=={"proof","videos"})
            proof,items = req["proof"],req["videos"]
            require(valid(proof) and type(items) is list and items and all(valid(k) for k in items))
            batch = set(items)
            require(len(batch)==len(items) and batch<=entries.keys())
            prior = {k for k,v in done.items() if v==proof}
            if prior:
                require(prior==batch)
                return dict(ok=True,replay=True)
            require(not batch.intersection(done))
            done.update(dict.fromkeys(batch,proof))
            save(index,state)
            return dict(ok=True,replay=False)
        else:
            require(cmd in ("status","pending"))
        pending = [k for k in entries if k not in done]
        report = dict(ok=not state["error"],lastSuccess=state["lastSuccess"],error=state["error"],
                      pending=len(pending),processed=len(done),unresolved=state["unresolved"],
                      codes=sorted(k[:12] for k in pending)[:20])
        if cmd=="pending":
            report["items"] = [dict(sha256=k,ref=entries[k]) for k in sorted(pending)]
        return report
    finally:
        os.close(fd)


if __name__=="__main__":
    os.umask(0o077)
    try:
        cmd, = sys.argv[1:]
        req = None
        if cmd=="mark":
            data = sys.stdin.buffer.read(1048577)
            require(len(data)<=1048576)
            req = parse(data)
        result = operate(Path(__file__).parent,cmd,req)
    except Exception:
        result = dict(ok=False,error="rejected_or_busy")
    print(json.dumps(result))
    sys.exit(0 if result["ok"] else 2)
