"""Stage an independent private launchd job. Never bootstrap from the installer."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import plistlib
import stat

SRC = Path(__file__).resolve().parents[1] / "python/src/codex_team_context"


def install(root, models):
    for path in (root, models):
        if not path.is_absolute() or path.resolve() != path:
            raise ValueError()
    if root.is_relative_to(models) or root.parent.stat().st_mode & 0o022:
        raise ValueError()
    info = models.stat()
    if (not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid()
            or stat.S_IMODE(info.st_mode) != 0o700):
        raise ValueError()
    label = "local.personal.learning." + hashlib.sha256(os.fsencode(root)).hexdigest()[:16]
    job = dict(Label=label, ProgramArguments=[str(root / "learn"), "once"],
               WorkingDirectory=str(root), StartInterval=180, RunAtLoad=True,
               ProcessType="Background", LowPriorityIO=True, Nice=15,
               StandardOutPath="/dev/null", StandardErrorPath="/dev/null")
    payload = {"agent.plist": plistlib.dumps(job),
               "config.json": json.dumps({"models": str(models)}).encode()}
    for src, dst in (("local_models.py", "local_models.py"), ("personal_learning.py", "learn")):
        path = SRC / src
        if path.resolve() != path or not path.is_file():
            raise ValueError()
        body = path.read_bytes()
        compile(body, dst, "exec")
        payload[dst] = (b"#!/usr/bin/python3 -IBS\n" if dst == "learn" else b"") + body
    root.mkdir(mode=0o700)
    for name in ("inbox", "notes"):
        (root / name).mkdir()
    for name, body in payload.items():
        with (root / name).open("xb") as f:
            f.write(body)
            f.flush()
            os.fsync(f.fileno())
    (root / "learn").chmod(0o700)
    print(label)


if __name__ == "__main__":
    os.umask(0o077)
    p = argparse.ArgumentParser(allow_abbrev=False)
    p.add_argument("--root", type=Path, required=True)
    p.add_argument("--models", type=Path, required=True)
    args = p.parse_args()
    try:
        install(args.root, args.models)
    except Exception:
        p.exit(1, "学习目录未就绪，检查绝对路径、权限或已有目录。\n")
