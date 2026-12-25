"""One private organization. Markdown is authoritative; SQLite is disposable."""
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import sqlite3
import stat
import tempfile
import unicodedata
from datetime import datetime, timezone

WRITE = {("founder","decision"): "ceo", ("ceo","research"): "ceo",
         ("team","research"): "liaison", ("team","fact"): "manager"}
READ = {"ceo": ("founder","ceo","team","shared"), "liaison": ("team","shared"),
        "manager": ("team","shared")}


def can_write(actor, scope, kind):
    if scope == "shared":
        return actor in READ and kind in ("method", "research")
    return actor in READ and WRITE.get((scope, kind)) == actor


class Denied(ValueError):
    pass


def require(condition, code="invalid"):
    if not condition:
        raise Denied(code)


def dump(obj):
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",",":"), allow_nan=False)


def fingerprint(obj):
    return hashlib.sha256(dump(obj).encode()).hexdigest()


def text(value, limit):
    require(type(value) is str and 0 < len(value) <= limit and value.strip() and "\x00" not in value)
    require(all(c.isprintable() or unicodedata.category(c) == "Zs" or c in "\n\t" for c in value) and (limit==65536 or "\n" not in value))
    return unicodedata.normalize("NFC", value.strip())


def identifier(value):
    require(type(value) is str and re.fullmatch("[A-Za-z0-9][A-Za-z0-9_-]{0,79}",value))
    return value


def fields(obj, names):
    require(type(obj) is dict and obj.keys() == set(names.split()))


def private(path, directory=False):
    s = path.lstat()
    require(s.st_uid == os.getuid() and not s.st_mode & 0o077 and
            (stat.S_ISDIR(s.st_mode) if directory else stat.S_ISREG(s.st_mode)
             and s.st_nlink == 1), "unsafe_path")


def sync(folder):
    fd = os.open(folder, os.O_DIRECTORY|os.O_RDONLY|os.O_NOFOLLOW)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def replace(path, content):
    if os.path.lexists(path):
        private(path)
    fd, tmp = tempfile.mkstemp(dir=path.parent)
    try:
        with os.fdopen(fd,"wb") as f:
            f.write(content.encode())
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp,path)
        sync(path.parent)
    finally:
        Path(tmp).unlink(missing_ok=True)


def render(records):
    # Fixed indented blocks keep references and model text inert, including HTML.
    parts = []
    for r in reversed(records):
        meta = {k:v for k,v in r.items() if k != "body"}
        parts.append(f"## {r['id']} · v{r['revision']} · {r['kind']} · {r['author']}\n\n")
        for s in (r.get("title","待核 · 依据已撤回"), r.get("body",""),
                  "别名　"+"、".join(r.get("aliases",[])), "来源　"+"、".join(r.get("sources",[]))):
            parts.append("    "+s.replace("\n","\n    ")+"\n\n")
        parts.append("    @meta "+dump(meta)+"\n\n")
    return "".join(parts)


def load_page(path,scope):
    private(path)
    raw = path.read_bytes().decode()
    rows = []
    for block in re.split(r"(?m)^## ",raw)[1:]:
        content, meta = block.rsplit("\n\n    @meta ",1)
        row = json.loads(meta)
        if row["status"] == "current":
            body = content.split("\n\n    ",2)[2].rsplit("\n\n    ",2)[0]
            row["body"] = body.replace("\n    ","\n")
        require(row["scope"] == scope and identifier(row["id"]) == path.stem
                and can_write(row["author"],scope,row["kind"]),"damaged")
        rows.append(row)
    rows.reverse()
    require(rows and render(rows)==raw and all(r["revision"]==i and r["author"]==rows[0]["author"]
            for i,r in enumerate(rows,1)), "damaged")
    return rows


def references(r):
    return r["sourceHashes"] if "sourceHashes" in r else [fingerprint(s) for s in r["sources"]]


def public(row):
    return {k:v for k,v in row.items() if k != "sourceHashes"}


def hide(r):
    return dict(scope=r["scope"],id=r["id"],revision=r["revision"],author=r["author"],
                kind=r["kind"],utc=r["utc"],status="needs_review",sourceHashes=references(r))


def invalidate(folder):
    path = folder/"index.sqlite3"
    if os.path.lexists(path):
        private(path)
        path.unlink()
        sync(folder)


def scrub(folder,pages,blocked):
    for key,rows in pages.items():
        clean = [hide(r) if any(fingerprint(s) in blocked for s in r.get("sources",[])) else r
                 for r in rows]
        if clean != rows:
            if clean[-1] != rows[-1]:
                clean.append(dict(clean[-1],revision=len(rows)+1,utc=now()))
            replace(folder/(key+".md"),render(clean))
            pages[key] = clean


def now():
    return datetime.now(timezone.utc).isoformat(timespec="microseconds")


def normalized(value):
    return unicodedata.normalize("NFKC",value).casefold()


def search(folder,pages,q):
    # Build from the current locked snapshot, never consult an unverified old DB.
    index = folder/"index.sqlite3"
    if os.path.lexists(index):
        private(index)
    fd,tmp = tempfile.mkstemp(dir=folder)
    os.close(fd)
    try:
        db = sqlite3.connect(tmp)
        try:
            db.execute("CREATE TABLE topics(id TEXT PRIMARY KEY, content TEXT)")
            for k,rows in pages.items():
                r = rows[-1]
                if r["status"] == "current":
                    values = [k,r["title"],*r["aliases"],r["body"],*r["sources"]]
                    db.execute("INSERT INTO topics VALUES (?,?)",(k,normalized("\n".join(values))))
            db.commit()
            keys = [row[0] for row in db.execute(
                "SELECT id FROM topics WHERE instr(content,?)>0 ORDER BY id",(normalized(q),))]
        finally:
            db.close()
        os.replace(tmp,index)
        sync(folder)
        return [{field:pages[k][-1][field] for field in ("scope","id","title","revision","kind")}
                for k in keys]
    finally:
        Path(tmp).unlink(missing_ok=True)


def values(values, limit):
    require(type(values) is list and len(values)<=64)
    return list(dict.fromkeys(text(v,limit) for v in values))


def snapshot(folder,scope):
    tomb = folder/".withdrawn.json"
    blocked = {}
    if os.path.lexists(tomb):
        private(tomb)
        blocked = json.loads(tomb.read_bytes())
        require(type(blocked) is dict,"damaged")
    pages = {p.stem:load_page(p,scope) for p in sorted(folder.glob("*.md"))}
    scrub(folder,pages,blocked)
    return pages, blocked


def operate(folder,actor,scope,req):
    op = req["op"]
    tomb = folder/".withdrawn.json"
    pages, blocked = snapshot(folder,scope)
    if op in ("find","rebuild"):
        return search(folder,pages,text(req["q"],512) if op=="find" else "")
    if op=="withdraw":
        fields(req,"op scope source")
        token = fingerprint(text(req["source"],512))
        if token in blocked:
            require(blocked[token]==actor,"denied")
            return dict(status="withdrawn",replay=True)
        # A later citation never grants authority over the original source.
        citations = [r for rows in pages.values() for r in rows if token in references(r)]
        require(citations and min(citations,key=lambda r:r["utc"])["author"]==actor,"denied")
        invalidate(folder)
        blocked[token] = actor
        replace(tomb,dump(blocked))
        scrub(folder,pages,blocked)
        return dict(status="withdrawn",replay=False)
    key = identifier(req["id"])
    rows = pages.get(key,[])
    if op in ("get","history"):
        fields(req,"op scope id")
        require(rows,"not_found")
        if op=="history":
            return dict(items=[dict(public(r), latest=i==len(rows)) for i,r in enumerate(rows,1)])
        return public(rows[-1])
    fields(req,"op scope id expected title aliases body kind sources")
    require(op=="put" and can_write(actor,scope,req["kind"]),"denied")
    require(not rows or rows[-1]["author"]==actor,"owner")
    expected = req["expected"]
    require(type(expected) is int and expected>=0)
    sources = values(req["sources"],512)
    require(sources and not any(fingerprint(s) in blocked for s in sources),"withdrawn")
    r = dict(scope=scope,id=key,author=actor,kind=req["kind"],title=text(req["title"],256),
             aliases=values(req["aliases"],128),body=text(req["body"],65536),sources=sources,
             status="current",revision=expected+1)
    if rows and dict(r,utc=rows[-1]["utc"]) == rows[-1]:
        return dict(revision=len(rows),replay=True)
    require(expected==len(rows),"conflict")
    path = folder/(key+".md")
    require(rows or not os.path.lexists(path),"conflict")
    invalidate(folder)
    replace(path,render(rows+[dict(r,utc=now())]))
    return dict(revision=expected+1,replay=False)


def handle(root: Path, actor: str, request: dict) -> dict:
    """Trusted caller supplies the private data root and verified role separately."""
    try:
        require(actor in READ,"denied")
        require(type(request) is dict)
        op = request["op"]
        if op in ("find","rebuild"):
            fields(request, ("op q" if op=="find" else "op") +
                   (" scope" if "scope" in request else ""))
        else:
            require(op in ("put","withdraw","get","history") and "scope" in request)
        scopes = [request["scope"]] if "scope" in request else READ[actor]
        require(all(s in READ[actor] for s in scopes),"denied")
        root = Path(root)
        require(root.is_absolute() and root.resolve(strict=True)==root,"unsafe_path")
        private(root,True)
        fd = os.open(root,os.O_DIRECTORY|os.O_RDONLY|os.O_NOFOLLOW)
        try:
            fcntl.flock(fd,fcntl.LOCK_EX)
            items = []
            for scope in scopes:
                folder = root/scope
                folder.mkdir(mode=0o700,exist_ok=True)
                private(folder,True)
                result = operate(folder,actor,scope,request)
                if op not in ("find","rebuild"):
                    return dict(ok=True,**result)
                items.extend(result)
            return dict(ok=True,items=items) if op=="find" else dict(ok=True,count=len(items))
        finally:
            os.close(fd)
    except Denied as exc:
        return dict(ok=False,error=str(exc))
    except Exception:
        return dict(ok=False,error="unavailable")
