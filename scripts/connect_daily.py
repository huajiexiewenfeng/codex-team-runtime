"""Opt in to an explicitly approved local watch installation. Never run it."""
import argparse
import ast
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import tempfile

SOURCE = Path(__file__).resolve().parents[1]
LIB = SOURCE/"python/src/codex_team_context"
HEADER = b"#!/usr/bin/python3 -IBS\n"
OLD_DAILY = "cc348d730b4a3d7b106509a5d6890783b81b093e06a4c646dbc81eed61da3b10"
PRE_VIDEO_COVERAGE = "4473eea68ccc61f8cc4e0fcd7d28dc461c1ddf858e170541cdd01d0f7928358c"
OLD_SKILL = "2e5f711ae5b6482d4f8da711753603f34820bead19a8aba4c44294c51b7313e8"
WATCH = "9fed25f0536da3cdf4da83606a08335b155ad4844c5d16d7600e3e67cdec91cc"


def check(ok):
    if not ok:
        raise ValueError()


def digest(data):
    return hashlib.sha256(data).hexdigest()


def private(p, mode=None):
    check(p.is_absolute() and p.resolve(strict=True)==p)
    s = p.lstat()
    check(s.st_uid==os.getuid() and stat.S_IMODE(s.st_mode)==(mode or 0o700))
    if mode is None:
        check(stat.S_ISDIR(s.st_mode))
        return
    check(stat.S_ISREG(s.st_mode) and s.st_nlink==1 and s.st_size<=1048576)
    return p.read_bytes()


def publish(path,body,mode=0o600,replace=False):
    with tempfile.NamedTemporaryFile(dir=path.parent,delete=False) as f:
        tmp = Path(f.name)
        try:
            f.write(body)
            f.flush()
            os.fchmod(f.fileno(),mode)
            os.fsync(f.fileno())
            if replace:
                os.replace(tmp,path)
            else:
                os.link(tmp,path)
        finally:
            tmp.unlink(missing_ok=True)


def connect(org,watch,pin):
    check(watch.name=="watch" and not watch.is_relative_to(org)
          and not org.is_relative_to(watch.parent))
    for p in (org,org/"bin",org/"skills",org/"skills/ceo-session",watch.parent):
        private(p)
    raw = private(watch,0o700)
    check(digest(raw)==pin and raw.startswith(HEADER))
    line,body = raw[len(HEADER):].split(b"\n",1)
    check(digest(body)==WATCH)
    settings = ast.literal_eval(line.decode().split(" = ",1)[1])
    check(line==("ROOT, ORG, PINS, OWNER = %r" % (settings,)).encode())
    root,target,pins,owner = settings
    check(root==str(watch.parent) and target==str(org))
    check(type(pins) is tuple and len(pins)==3)
    check(all(re.fullmatch("[0-9a-f]{64}",item) for item in (*pins,owner)))
    check(pins[0]==digest(HEADER+(LIB/"personal_shadow.py").read_bytes()))
    check(pins[1]==digest(private(org/"bin/wiki",0o700)))
    check(pins[1]==digest(HEADER+(LIB/"personal_host.py").read_bytes()))
    check(digest(private(watch.parent/"shadow",0o700))==pins[0])
    config = org/"daily-video.json"
    check(not os.path.lexists(config))
    daily,skill = org/"bin/daily",org/"skills/ceo-session/SKILL.md"
    original,guide = private(daily,0o700),private(skill,0o600)
    new = HEADER+(LIB/"personal_daily.py").read_bytes()
    updated = (SOURCE/"skills/ceo-session/SKILL.md").read_bytes()
    compile(new,"daily","exec")
    if (original,guide)!=(new,updated):
        check(original.startswith(HEADER) and digest(original[len(HEADER):]) in (OLD_DAILY,PRE_VIDEO_COVERAGE)
              and digest(guide)==OLD_SKILL)
        backup = org/"before-video"
        backup.mkdir(mode=0o700)
        publish(backup/"daily",original)
        publish(backup/"SKILL.md",guide)
        publish(daily,new,0o700,True)
        publish(skill,updated,replace=True)
    publish(config,json.dumps(dict(watch=str(watch),sha256=pin)).encode())


if __name__=="__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser(allow_abbrev=False)
    parser.add_argument("--org",required=True,type=Path)
    parser.add_argument("--watch",required=True,type=Path)
    parser.add_argument("--sha256",required=True)
    args = parser.parse_args()
    try:
        connect(args.org,args.watch,args.sha256)
    except Exception:
        parser.exit(1,"Connection not completed. Inspect private paths, pins and backups.\n")
    print("connected")
