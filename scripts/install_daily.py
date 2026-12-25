"""One-time overlay for an existing private organization. No user code is run."""
import argparse
import json
import os
from pathlib import Path
import stat
import tempfile

SOURCE = Path(__file__).resolve().parents[1]


def check(ok):
    if not ok:
        raise ValueError()


def safe(p,mode=0o700,directory=True):
    check(p.is_absolute() and p.resolve(strict=True)==p)
    s=p.lstat()
    check(s.st_uid==os.getuid() and stat.S_IMODE(s.st_mode)==mode)
    check(stat.S_ISDIR(s.st_mode) if directory else stat.S_ISREG(s.st_mode) and s.st_nlink==1)


def publish(p,data,mode=0o600,replace=False):
    fd,tmp=tempfile.mkstemp(dir=p.parent)
    try:
        with os.fdopen(fd,"wb") as f:
            os.fchmod(fd,mode)
            f.write(data)
            f.flush()
            os.fsync(fd)
        if replace:
            os.replace(tmp,p)
        else:
            os.link(tmp,p)
    finally:
        Path(tmp).unlink(missing_ok=True)


def install(a):
    org,learn=a.org,a.learn
    check(not org.is_relative_to(learn) and not learn.is_relative_to(org))
    for p in (org,org/"bin",org/"data",org/"lib",org/"skills",org/"skills/ceo-session",
              learn,learn/"inbox",learn/"notes"):
        safe(p)
    safe(org/"bin/wiki",0o700,False)
    old=org/"skills/ceo-session/SKILL.md"
    safe(old,0o600,False)
    backup=old.with_name("SKILL.before-daily.md")
    exe=org/"bin/daily"
    config=org/"daily.json"
    for dest in (backup,exe,config):
        check(not os.path.lexists(dest))
    check(len(set(a.file))==len(a.file) and len(set(p.name for p in a.topics))==len(a.topics))
    for p in a.file+a.topics:
        check(p.is_relative_to(org/"local-only") and p!=org/"local-only")
        for parent in p.parents:
            if parent==org:
                break
            safe(parent)
        if p in a.file:
            check(p.suffix==".md" and not any(p.is_relative_to(d) for d in a.topics))
            safe(p,0o600,False)
        else:
            check(p.name in ("founder","ceo"))
            safe(p)
    payload=SOURCE/"python/src/codex_team_context/personal_daily.py"
    skill=SOURCE/"skills/ceo-session/SKILL.md"
    for src in (payload,skill):
        check(src.resolve()==src and src.is_file() and src.stat().st_nlink==1)
    code=payload.read_bytes()
    compile(code,"daily","exec")
    spec=dict(learn=str(learn),files=list(map(str,a.file)),topics=list(map(str,a.topics)))
    if a.auto_sync:
        spec["auto_sync"] = True
        publish(org/"daily-owned.json", b"{}")
    publish(backup,old.read_bytes())
    publish(config,json.dumps(spec).encode())
    publish(exe,b"#!/usr/bin/python3 -IBS\n"+code,0o700)
    publish(old,skill.read_bytes(),replace=True)


if __name__=="__main__":
    os.umask(0o077)
    parser=argparse.ArgumentParser(allow_abbrev=False)
    parser.add_argument("--auto-sync", action="store_true")
    for name in ("org","learn"):
        parser.add_argument("--"+name,type=Path,required=True)
    for name in ("file","topics"):
        parser.add_argument("--"+name,type=Path,action="append",default=[])
    try:
        install(parser.parse_args())
    except Exception:
        parser.exit(1,"Daily install refused or incomplete. Inspect private paths and backup.\n")
    print("installed")
