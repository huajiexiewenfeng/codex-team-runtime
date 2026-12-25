"""Offline overlay. Quiesce users before applying or restoring the pinned pair."""
import argparse
import fcntl
import hashlib
import os
from pathlib import Path
import stat
import tempfile

SRC = Path(__file__).resolve().parents[1]
PKG = SRC/"python/src/codex_team_context"
HEADER = b"#!/usr/bin/python3 -IBS\n"
BASE = ("c80a91db692b2d75b17d6ec7aa9506953bb1aafeaca27817e655b90c1406c16a",
        "ca266284e99fbb605fb2bd44f4b909896fb325c155a9f0e427096377d218035b")


def check(ok):
    if not ok:
        raise ValueError()


def safe(p, mode=None):
    s = p.lstat()
    check(p.is_absolute() and p.resolve(strict=True) == p and s.st_uid == os.getuid())
    check(stat.S_IMODE(s.st_mode) == (mode or 0o700))
    check(stat.S_ISREG(s.st_mode) and s.st_nlink == 1 if mode else stat.S_ISDIR(s.st_mode))
    return p


def source(p):
    check(p.resolve(strict=True) == p and p.is_file() and p.stat().st_nlink == 1)
    return p.read_bytes()


def write(p, raw, create=False):
    fd, name = tempfile.mkstemp(dir=p.parent)
    try:
        with os.fdopen(fd, "wb") as out:
            out.write(raw)
            os.fchmod(fd, 0o700 if create else 0o600)
            out.flush()
            os.fsync(fd)
        if create:
            os.link(name, p)
        else:
            os.replace(name, p)
    finally:
        Path(name).unlink(missing_ok=True)


def install(org, rollback):
    lib = org/"lib/codex_team_context"
    skill = org/"skills/personal-wiki"
    for folder in (org, org/"bin", org/"data", org/"lib", lib, org/"skills", skill):
        safe(folder)
    safe(org/"binding.json", 0o600)
    check(safe(org/"bin/wiki", 0o700).read_bytes() == HEADER + source(PKG/"personal_host.py"))
    check(safe(lib/"__init__.py", 0o600).read_bytes() == b"")
    files = (lib/"personal_wiki.py", skill/"SKILL.md")
    current = tuple(safe(p, 0o600).read_bytes() for p in files)
    new = (source(PKG/"personal_wiki.py"), source(SRC/"skills/personal-wiki/SKILL.md"))
    tool = org/"bin/knowledge"
    code = HEADER + source(PKG/"personal_knowledge.py")
    for payload in (new[0],code):
        compile(payload,"knowledge","exec")
    present = os.path.lexists(tool)
    if present:
        check(safe(tool,0o700).read_bytes() == code)
    backup = org/".knowledge-before"
    if not os.path.lexists(backup):
        check(not rollback and not present)
        if current != new:
            check(not os.path.lexists(org/"data/shared"))
            check(tuple(hashlib.sha256(b).hexdigest() for b in current) == BASE)
        with tempfile.TemporaryDirectory(dir=org) as tmp:
            stage = Path(tmp)/"pair"
            stage.mkdir(mode=0o700)
            for p, raw in zip(files, current):
                write(stage/p.name, raw)
            check(not os.path.lexists(backup))
            stage.rename(backup)
    safe(backup)
    original = tuple(safe(backup/p.name,0o600).read_bytes() for p in files)
    check(original == new or tuple(hashlib.sha256(b).hexdigest() for b in original) == BASE)
    check(all(cur in (old, updated) for cur,old,updated in zip(current,original,new)))
    if rollback and present:
        tool.unlink()
    for p, cur, raw in zip(files,current,original if rollback else new):
        if cur != raw:
            write(p,raw)
    if not rollback and not present:
        write(tool,code,create=True)


if __name__ == "__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser(allow_abbrev=False)
    parser.add_argument("--org", required=True, type=Path)
    parser.add_argument("--rollback", action="store_true")
    args = parser.parse_args()
    try:
        safe(args.org)
        fd = os.open(safe(args.org/"data"), os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        install(args.org, args.rollback)
    except Exception:
        raise SystemExit("knowledge installation rejected")
    print("restored" if args.rollback else "ready")
