"""Stage a private cycle job without loading it."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import plistlib
import stat
from uuid import UUID

LIB = Path(__file__).resolve().parents[1]/"python/src/codex_team_context"


def install(root, models):
    owner = os.environ["CODEX_THREAD_ID"]
    if not UUID(owner).int or str(UUID(owner)) != owner:
        raise ValueError()
    for p in (root, models):
        if not p.is_absolute() or p.resolve() != p:
            raise ValueError()
    if root.is_relative_to(models) or root.parent.stat().st_mode & 0o022:
        raise ValueError()
    for path, mode in ((models, 0o700), (models/"models.json", 0o600)):
        s = path.lstat()
        if s.st_uid != os.getuid() or stat.S_IMODE(s.st_mode) != mode:
            raise ValueError()
        if not (stat.S_ISDIR(s.st_mode) if path == models else
                stat.S_ISREG(s.st_mode) and s.st_nlink == 1):
            raise ValueError()
    label = "local.personal.cycle." + hashlib.sha256(os.fsencode(root)).hexdigest()[:16]
    job = dict(Label=label, ProgramArguments=[str(root/"cycle"), "once"],
               WorkingDirectory=str(root), StartInterval=300, RunAtLoad=True,
               ProcessType="Background", LowPriorityIO=True, Nice=15,
               StandardOutPath="/dev/null", StandardErrorPath="/dev/null")
    files = {label+".plist": plistlib.dumps(job),
             "config.json": json.dumps(dict(models=str(models), owner=owner)).encode(),
             "state.json": b'{"items":{},"tickets":{}}'}
    for name in ("local_models.py", "personal_learning.py", "personal_cycle.py"):
        src = LIB/name
        if src.resolve() != src or not src.is_file() or src.stat().st_nlink != 1:
            raise ValueError()
        raw = src.read_bytes()
        compile(raw, name, "exec")
        if name == "personal_cycle.py":
            files["cycle"] = b"#!/usr/bin/python3 -IBS\n" + raw
        else:
            files[name] = raw
    root.mkdir(mode=0o700)
    for name, body in files.items():
        with (root/name).open("xb") as f:
            f.write(body)
            f.flush()
            os.fsync(f.fileno())
    (root/"cycle").chmod(0o700)
    print(label)


if __name__ == "__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser(allow_abbrev=False)
    for name in ("root", "models"):
        parser.add_argument("--"+name, required=True, type=Path)
    args = parser.parse_args()
    try:
        install(args.root, args.models)
    except Exception:
        parser.exit(1, "安装未完成，请核对身份、路径、权限和已有目录。\n")
