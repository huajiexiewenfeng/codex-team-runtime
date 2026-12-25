"""Revision-pinned navigation only. No content, source or approval inheritance."""
import fcntl
import json
import os
from pathlib import Path
import stat
import subprocess
import sys


def check(ok):
    if not ok:
        raise ValueError()


def unique(pairs):
    result = dict(pairs)
    check(len(result) == len(pairs))
    return result


def endpoint(w, ref):
    w.fields(ref, "scope id revision")
    check(ref["scope"] in ("shared", "team"))
    w.identifier(ref["id"])
    check(type(ref["revision"]) is int and ref["revision"] > 0)


def navigate(w, data, actor, req):
    op = req["op"]
    check(op in ("link", "unlink", "links"))
    w.fields(req, "op scope id" if op == "links" else "op scope id revision target")
    origin = (req["scope"], w.identifier(req["id"]))
    pages = {}
    for scope in ("shared", "team"):
        check(scope in w.READ[actor])
        folder = data / scope
        folder.mkdir(mode=0o700, exist_ok=True)
        w.private(folder, True)
        rows, _ = w.snapshot(folder, scope)
        pages.update({(scope, key): history[-1] for key, history in rows.items()
                      if history[-1]["status"] == "current"})
    path = data / "shared/.links.json"
    edges = {}
    if os.path.lexists(path):
        w.private(path)
        edges = json.loads(path.read_bytes(), object_pairs_hook=unique)
        check(type(edges) is dict)

    def current(ref):
        row = pages.get((ref["scope"], ref["id"]))
        return row and row["revision"] == ref["revision"]

    items = []
    for key, edge in edges.items():
        w.fields(edge, "source target active")
        a, b = edge["source"], edge["target"]
        endpoint(w, a)
        endpoint(w, b)
        check(a["scope"] != b["scope"] and key == w.fingerprint([a,b]))
        check(type(edge["active"]) is bool)
        if (edge["active"] and current(a) and current(b)
                and origin in ((a["scope"], a["id"]), (b["scope"], b["id"]))):
            items.append(dict(source=a, target=b))
    if op == "links":
        check(origin in pages)
        return dict(ok=True, items=items)
    a, b = {k:req[k] for k in ("scope","id","revision")}, req["target"]
    endpoint(w, a)
    endpoint(w, b)
    check(a["scope"] != b["scope"] and current(a) and current(b))
    check(pages[origin]["author"] == actor)
    key = w.fingerprint([a,b])
    active = op == "link"
    if key in edges:
        if edges[key]["active"] == active:
            return dict(ok=True, replay=True)
        check(not active)  # A delayed link cannot reverse an explicit unlink.
    else:
        check(active)
    edges[key] = dict(source=a, target=b, active=active)
    w.replace(path, w.dump(edges))
    return dict(ok=True, replay=False)


def main():
    entry = Path(__file__)
    check(len(sys.argv) == 1 and entry.resolve(strict=True) == entry)
    org = entry.parents[1]
    for path, directory in ((org,True),(org/"bin",True),(org/"lib",True),
                            (org/"lib/codex_team_context",True),(org/"bin/wiki",False),
                            (entry,False)):
        info = path.lstat()
        check(info.st_uid == os.getuid() and stat.S_IMODE(info.st_mode) == 0o700)
        check(stat.S_ISDIR(info.st_mode) if directory else
              stat.S_ISREG(info.st_mode) and info.st_nlink == 1)
    raw = sys.stdin.buffer.read(1048577)
    check(len(raw) <= 1048576)
    req = json.loads(raw.decode(), object_pairs_hook=unique)
    result = subprocess.run([str(org/"bin/wiki")], input=b'{"op":"status"}',
                            capture_output=True, timeout=10, cwd="/", check=True,
                            env={"CODEX_THREAD_ID":os.environ["CODEX_THREAD_ID"]})
    identity = json.loads(result.stdout, object_pairs_hook=unique)
    check(identity["ok"] is True and set(identity) == {"ok", "actor"})
    sys.path.insert(0, str(org/"lib"))
    from codex_team_context import personal_wiki as w
    data = org/"data"
    w.private(data, True)
    fd = os.open(data, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        return navigate(w, data, identity["actor"], req)
    finally:
        os.close(fd)


if __name__ == "__main__":
    os.umask(0o077)
    try:
        print(json.dumps(main()))
    except Exception:
        print('{"ok":false,"error":"link_rejected"}')
        sys.exit(1)
