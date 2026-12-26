"""A foreground adapter for an explicitly shared Wiki page and a local cycle."""
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import sys

ROLES = ("ceo","liaison")


def check(ok):
    if not ok:
        raise ValueError()


def private(path, mode=None):
    st = path.lstat()
    check(path.is_absolute() and path.resolve(strict=True) == path)
    check(st.st_uid == os.getuid() and stat.S_IMODE(st.st_mode) == (mode or 0o700))
    check(stat.S_ISREG(st.st_mode) and st.st_nlink == 1 if mode else stat.S_ISDIR(st.st_mode))
    return path


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def unique(pairs):
    check(len(dict(pairs)) == len(pairs))
    return dict(pairs)


def encode(value):
    return json.dumps(value,ensure_ascii=False,sort_keys=True,allow_nan=False).encode()


def pins(org, hub):
    lib = org/"lib/codex_team_context"
    for p in (org,org/"bin",org/"lib",lib,org/"data",hub):
        private(p)
    files = [org/"bin/wiki",hub/"cycle",lib/"personal_wiki.py",hub/"personal_learning.py",
             hub/"local_models.py",org/"binding.json",hub/"config.json"]
    check(not private(lib/"__init__.py",0o600).read_bytes())
    return [digest(private(p,0o700 if i<2 else 0o600).read_bytes()) for i,p in enumerate(files)]


def call(argv, data):
    proc = subprocess.run(argv,input=encode(data),cwd="/",capture_output=True,timeout=15,
                          env={"CODEX_THREAD_ID":os.environ["CODEX_THREAD_ID"]},check=True)
    obj = json.loads(proc.stdout, object_pairs_hook=unique)
    check(obj["ok"] is True)
    return obj


def packet(w, row, req, token):
    focus = req.get("focus","自主选择值得验证的问题")
    difficulty = req.get("difficulty","normal")
    conflict = req.get("conflict",False)
    check(difficulty in ("normal","complex") and type(conflict) is bool)
    material = dict(title=row["title"],body=row["body"],focus=w.text(focus,512),
                    source=dict(scope="shared",id=row["id"],revision=row["revision"],
                                sha256=w.fingerprint(row)))
    text = encode(material)
    check(len(text)<=16000)
    return dict(id=token,shared=True,role=row["author"],text=text.decode(),
                difficulty=difficulty,conflict=conflict)


def operate(w, org, hub, actor, req):
    op = req["op"]
    check(op in ("offer","list","read"))
    if op == "list":
        w.fields(req,"op")
    else:
        check(type(req["revision"]) is int and req["revision"] > 0)
        w.identifier(req["id"])
        if op == "read":
            w.fields(req,"op id revision")
        else:
            check(set(req) <= {"op","id","revision","shared","focus","difficulty","conflict"})
            check(req["shared"] is True)
    data = org/"data"
    path = data/".explore.json"
    records = {}
    if os.path.lexists(path):
        records = json.loads(private(path,0o600).read_bytes(),object_pairs_hook=unique)
        check(type(records) is dict)
    folder = data/"shared"
    if not os.path.lexists(folder) and op == "list":
        return dict(ok=True,items=[])
    private(folder)
    tomb = folder/".withdrawn.json"
    blocked = {}
    if os.path.lexists(tomb):
        blocked = json.loads(private(tomb,0o600).read_bytes(),object_pairs_hook=unique)
        check(type(blocked) is dict)

    def active(row):
        return (row["status"]=="current" and row["author"] in ROLES
                and not set(w.references(row)).intersection(blocked))

    def load(p):
        return w.load_page(private(p,0o600),"shared")[-1]

    if op == "list":
        items = []
        for p in sorted(folder.glob("*.md")):
            row = load(p)
            if active(row) and w.fingerprint(row) in records:
                items.append(dict(id=row["id"],revision=row["revision"],author=row["author"]))
        return dict(ok=True,items=items)

    page = folder/(req["id"]+".md")
    row = load(page)
    check(active(row) and row["id"]==req["id"] and row["revision"]==req["revision"])
    pin = w.fingerprint(row)
    # Stable across restarts. No title, question or answer stored in the receipt.
    token = "exp-"+digest(encode([str(org),str(hub),pin]))[:60]
    record = records.get(pin)
    if op == "offer":
        check(actor == row["author"])
        offer = packet(w,row,req,token)
        expected = dict(id=token,sha256=digest(encode(offer)),textHash=digest(offer["text"].encode()))
        check(record is None or record == expected)
        if record is None:
            records[pin] = expected
            w.replace(path,w.dump(records))
        reply = call([hub/"cycle","offer"],offer)
        check(reply["id"]==token and reply["sha256"]==expected["sha256"])
        return dict(ok=True,id=token,sha256=expected["sha256"],revision=row["revision"])

    check(record and record["id"] == token)
    result = call([hub/"cycle","read"],dict(id=token))
    check(result["id"]==token and result["sha256"]==record["sha256"])
    check(digest(result["text"].encode())==record["textHash"])
    material = json.loads(result["text"],object_pairs_hook=unique)
    check(material["source"]["sha256"] == pin)
    check(type(result["results"]) is list)
    for answer in result["results"]:
        w.fields(answer,"role text answer_sha256 at")
        check(answer["role"] in ROLES and type(answer["at"]) is int)
        check(digest(answer["text"].encode()) == answer["answer_sha256"])
    check(type(result["pending"]) is bool and type(result["quiet"]) is bool)
    check(result["feedback"] is None or type(result["feedback"]) is str)
    reviewed = result.get("reviewed")  # Older cycle readers supply no evidence.
    if "reviewed" in result:
        if result["feedback"] is None:
            check(reviewed is None)
        else:
            check(type(reviewed) is bool)
    return dict(ok=True,id=token,sha256=result["sha256"],source=material["source"],
                reviewed=reviewed,
                focus=material["focus"],results=result["results"],feedback=result["feedback"],
                pending=result["pending"],quiet=result["quiet"],handoff=result["handoff"] is not None,
                status="待核")


def main():
    check(len(sys.argv)==1 and sys.flags.isolated and sys.flags.no_site)
    org, hub = Path(ORG), Path(HUB)
    check(private(Path(__file__),0o700)==org/"bin/explore")
    check(pins(org,hub)==PINS)
    identity = call([org/"bin/wiki"],dict(op="status"))
    check(set(identity)=={"ok","actor"} and identity["actor"] in ROLES)
    raw = sys.stdin.buffer.read(16385)
    check(len(raw)<=16384)
    req = json.loads(raw.decode(),object_pairs_hook=unique)
    sys.path.insert(0,str(org/"lib"))
    from codex_team_context import personal_wiki as w
    fd = os.open(org/"data",os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
    try:
        fcntl.flock(fd,fcntl.LOCK_EX)
        return operate(w,org,hub,identity["actor"],req)
    finally:
        os.close(fd)


if __name__ == "__main__":
    os.umask(0o077)
    try:
        print(json.dumps(main(),ensure_ascii=False))
    except Exception:
        print('{"ok":false,"error":"explore_unavailable"}')
        sys.exit(1)
