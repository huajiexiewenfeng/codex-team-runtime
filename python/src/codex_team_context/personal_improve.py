"""One foreground improvement record. No execution or automatic Wiki write."""
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import sys
import unicodedata

ROLES = ("ceo", "liaison")
CHOICES = ("keep", "retry", "withdraw", "stop")
FIELDS = {
    "propose": "basis hypothesis risk source",
    "plan": "original change rollback metric direction before guard proof",
    "measure": "candidate metric after guard effects proof",
    "review": "choice reason",
    "decide": "choice reason",
}


def check(ok):
    if not ok:
        raise ValueError()


def unique(pairs):
    check(len(dict(pairs)) == len(pairs))
    return dict(pairs)


def private(p, mode=None):
    info = p.lstat()
    check(p.is_absolute() and p.resolve(strict=True) == p and info.st_uid == os.getuid())
    check(stat.S_IMODE(info.st_mode) == (mode or 0o700))
    check(stat.S_ISDIR(info.st_mode) if mode is None else
          stat.S_ISREG(info.st_mode) and info.st_nlink == 1)
    return p


def key(value):
    check(re.fullmatch("[a-z0-9][a-z0-9_-]{0,47}", value))
    return value


def norm(value):
    return "".join(unicodedata.normalize("NFKC",value).casefold().split())


def validate(w, req, actor):
    op = req["op"]
    fields = FIELDS[op].split()
    if op == "propose" and "previous" in req:
        fields.append("previous")
        check(key(req["previous"]) != req["id"])
    check(set(req) == {"id","op","expected",*fields})
    check(type(req["expected"]) is int and 0 <= req["expected"] <= 5)
    check(actor in (ROLES if op in ("propose","review") else ("manager",)))
    for name in fields:
        v = req[name]
        if name == "source":
            w.fields(v, "scope id revision")
            check(v["scope"] in ("shared","team"))
            w.identifier(v["id"])
            check(type(v["revision"]) is int and v["revision"] > 0)
        elif op == "measure" and name in ("after","proof") and v is None:
            continue
        elif name in ("before","after"):
            check(type(v) is int and abs(v) <= 10**18)
        else:
            check(w.text(v,2048) == v)
    if op in ("review","decide"):
        check(req["choice"] in CHOICES)


def evaluate(plan, trial):
    if trial["guard"] in ("fail","conflict"):
        return "blocked"
    if trial["guard"] == "unknown" or trial["after"] is None or trial["proof"] is None:
        return "unknown"
    delta = trial["after"] - plan["before"]
    if plan["direction"] == "lower":
        delta = -delta
    return "better" if delta > 0 else "worse" if delta < 0 else "unchanged"


def transition(w, rows, actor, req):
    validate(w, req, actor)
    check(req["expected"] == len(rows))
    op = req["op"]
    stage = rows[-1]["request"]["op"] if rows else None
    check(stage != "decide")
    if op == "propose":
        check(not rows)
    elif op == "plan":
        check(stage == "propose" and req["direction"] in ("higher","lower"))
    elif op == "measure":
        check(stage == "plan")
        plan = rows[1]["request"]
        check(req["metric"] == plan["metric"] and norm(req["candidate"]) != norm(plan["original"]))
        check(req["proof"] is None or norm(req["proof"]) != norm(plan["proof"]))
        check(req["guard"] in ("pass","fail","unknown","conflict"))
    elif op == "review":
        check(stage in ("measure","review") and all(r["actor"] != actor for r in rows[3:]))
    elif req["choice"] in ("stop","withdraw"):
        check(rows)
    else:
        check(stage == "review")
    if req.get("choice") == "keep":
        check(evaluate(rows[1]["request"], rows[2]["request"]) == "better")
        if op == "decide":
            check(all(r["request"]["choice"] == "keep" for r in rows[3:]))


def read_record(w, folder, name):
    path = folder/(key(name)+".json")
    if not os.path.lexists(path):
        return [], None
    obj = json.loads(private(path,0o600).read_bytes(),object_pairs_hook=unique)
    w.fields(obj,"rows pin checksum")
    rows, pin = obj["rows"], obj["pin"]
    check(obj["checksum"] == w.fingerprint([rows,pin]) and rows and len(rows) <= 6)
    for i, row in enumerate(rows):
        w.fields(row,"actor request at")
        check(row["request"]["id"] == name)
        transition(w,rows[:i],row["actor"],row["request"])
    return rows, pin


def current(w, data, ref):
    folder = data/ref["scope"]
    if not os.path.lexists(folder):
        return None
    private(folder)
    page = folder/(ref["id"]+".md")
    if not os.path.lexists(page):
        return None
    row = w.load_page(private(page,0o600),ref["scope"])[-1]
    if row["revision"] != ref["revision"] or row["status"] != "current":
        return None
    tomb = folder/".withdrawn.json"
    if os.path.lexists(tomb):
        blocked = json.loads(private(tomb,0o600).read_bytes(),object_pairs_hook=unique)
        check(type(blocked) is dict)
        if set(w.references(row)).intersection(blocked):
            return None
    return w.fingerprint(row)
    return None


def view(w, name, rows, actor):
    stage = rows[-1]["request"]["op"]
    result = dict(ok=True,id=name,version=len(rows),stage=stage,history=rows)
    if len(rows) >= 3 and rows[2]["request"]["op"] == "measure":
        result["comparison"] = evaluate(rows[1]["request"],rows[2]["request"])
    if stage == "decide" and actor == rows[0]["actor"]:
        decision = rows[-1]["request"]["choice"]
        lesson = {
            "better":"指标改善仍须结合保护项和独立复看，不能直接扩大适用范围。",
            "worse":"指标倒退，复试前先核对回退点和可能的副作用。",
            "unchanged":"本次未见量值改善，不把持平计作收益。",
            "unknown":"缺少可比证据，先补测再判断收益。",
            "blocked":"保护项未通过或证据冲突，先核实风险。",
        }.get(result.get("comparison"), "未完成测量，不推断试用效果。")
        result["wikiDraft"] = dict(
            op="put",scope="shared",kind="research",expected=0,id="improve-"+name,
            title="改进复盘 "+name,aliases=["试用复核"],
            body="历史处置 "+decision+"。"+lesson+"仅供追索，不能作为当前证据或授权。"
                 "复用前用 bin/improve get 查同号记录，核对现行来源、同口径比较及保护项。"
                 "来源失效时停止引用。",
            sources=["improve:"+name+":"+w.fingerprint(rows)])
    return result


def confirmed_absent(data_fd, folder, name):
    """Only a missing leaf in the verified, locked tree can mean not_found."""
    leaf = name + ".json"
    original = folder.lstat()
    fd = os.open(folder.name, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=data_fd)
    try:
        check(os.path.samestat(original, os.fstat(fd)))
        try:
            os.stat(leaf, dir_fd=fd, follow_symlinks=False)
        except FileNotFoundError:
            check(leaf not in os.listdir(fd))
            check(os.path.samestat(private(folder.parent).lstat(), os.fstat(data_fd)))
            check(os.path.samestat(private(folder).lstat(), os.fstat(fd)))
            return True
        return False
    finally:
        os.close(fd)


def operate(w, data, actor, req, data_fd):
    folder = data/".improve"
    folder.mkdir(mode=0o700,exist_ok=True)
    private(folder)
    name = key(req["id"])
    op = req["op"]
    if op == "get":
        w.fields(req,"op id")
        if confirmed_absent(data_fd,folder,name):
            return dict(ok=False,error="not_found")
    rows, pin = read_record(w,folder,name)
    if op == "get":
        check(rows)  # A previously observed record must still be readable.
    else:
        validate(w,req,actor)
    if rows:
        ref = rows[0]["request"]["source"]
        stale = current(w,data,ref) != pin
    else:
        check(op == "propose")
        pin = current(w,data,req["source"])
        check(pin)
        stale = False
        if "previous" in req:
            prior, _ = read_record(w,folder,req["previous"])
            check(prior and prior[-1]["request"]["op"] == "decide")
    if stale:
        if op == "get":
            return dict(ok=True,id=name,version=len(rows),stage="stale",
                        closed=rows[-1]["request"]["op"]=="decide")
        check(op == "decide" and req["choice"] in ("stop","withdraw"))
    if op == "get":
        return view(w,name,rows,actor)
    i = req["expected"]
    if i < len(rows):
        check(rows[i]["actor"] == actor and rows[i]["request"] == req)
        return dict(ok=True,version=len(rows),replay=True)
    transition(w,rows,actor,req)
    rows.append(dict(actor=actor,request=req,at=w.now()))
    w.replace(folder/(name+".json"),w.dump(dict(rows=rows,pin=pin,checksum=w.fingerprint([rows,pin]))))
    return dict(ok=True,version=len(rows),replay=False)


def main():
    check(len(sys.argv)==1 and sys.flags.isolated and sys.flags.no_site)
    org = private(Path(__file__),0o700).parents[1]
    for p in (org, org/"bin", org/"data", org/"lib", org/"lib/codex_team_context"):
        private(p)
    host = private(org/"bin/wiki",0o700)
    lib = org/"lib/codex_team_context"
    check(private(lib/"__init__.py",0o600).read_bytes() == b"")
    for path, expected in zip((host, private(lib/"personal_wiki.py",0o600)), PINS):
        check(hashlib.sha256(path.read_bytes()).hexdigest() == expected)
    auth = subprocess.run([str(host)],input=b'{"op":"status"}',cwd="/",timeout=10,
                          env={"CODEX_THREAD_ID":os.environ["CODEX_THREAD_ID"]},
                          capture_output=True,check=True)
    identity = json.loads(auth.stdout,object_pairs_hook=unique)
    check(set(identity)=={"ok","actor"} and identity["ok"] is True)
    check(identity["actor"] in (*ROLES,"manager"))
    raw = sys.stdin.buffer.read(65537)
    check(len(raw)<=65536)
    req = json.loads(raw.decode(),object_pairs_hook=unique)
    sys.path.insert(0,str(org/"lib"))
    from codex_team_context import personal_wiki as w
    fd = os.open(org/"data",os.O_DIRECTORY|os.O_RDONLY|os.O_NOFOLLOW)
    try:
        fcntl.flock(fd,fcntl.LOCK_EX)
        return operate(w,org/"data",identity["actor"],req,fd)
    finally:
        os.close(fd)


if __name__ == "__main__":
    os.umask(0o077)
    try:
        result = main()
        if result.get("error") == "not_found":
            print('{"ok":false,"error":"not_found"}')
            sys.exit(1)
        print(json.dumps(result,ensure_ascii=False))
    except Exception:
        print('{"ok":false,"error":"improve_rejected"}')
        sys.exit(1)
