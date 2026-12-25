"""Install one private foreground wiki into a new directory. Never import the payload."""
import argparse
import json
import os
from pathlib import Path
import stat
from uuid import UUID

SOURCE = Path(__file__).resolve().parents[1]
PACKAGE = SOURCE / "python/src/codex_team_context"
ROLES = ("ceo", "liaison", "manager")


def check(valid):
    if not valid:
        raise ValueError()


def install(args):
    root, models = args.root, args.models
    for p in (root, models):
        check(p.is_absolute() and p.resolve() == p)
    check(root.parent.is_dir() and not root.is_relative_to(models))
    check(models.is_dir() and models.stat().st_uid == os.getuid() and not models.stat().st_mode & 0o077)
    cfg = (models / "models.json").lstat()
    check(stat.S_ISREG(cfg.st_mode) and cfg.st_uid == os.getuid() and not cfg.st_mode & 0o077)
    threads = {role: getattr(args, role) for role in ROLES}
    check(len(set(threads.values())) == 3)
    for t in threads.values():
        check(str(UUID(t)) == t and UUID(t).int != 0)
    files = {}
    for skill in ("ceo-session", "liaison-session", "personal-wiki"):
        path = Path("skills") / skill / "SKILL.md"
        files[path] = SOURCE / path
    package = Path("lib/codex_team_context")
    for module in ("personal_wiki.py", "local_models.py"):
        files[package / module] = PACKAGE / module
    entry = Path("bin/wiki")
    files[entry] = PACKAGE / "personal_host.py"
    payload = {}
    for dest, src in files.items():
        check(src.resolve() == src and src.is_file())
        payload[dest] = src.read_bytes()
        check(payload[dest].strip())
        if src.suffix == ".py":
            compile(payload[dest], str(dest), "exec")
    payload[package / "__init__.py"] = b""
    payload[Path("binding.json")] = json.dumps(dict(threads=threads, models=str(models))).encode()
    root.mkdir(mode=0o700)
    (root / "data").mkdir(mode=0o700)
    launcher = payload.pop(entry)
    for dest, body in payload.items():
        path = root / dest
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("xb") as f:
            f.write(body)
    (root / "bin").mkdir()
    with (root / entry).open("xb") as f:
        f.write(b"#!/usr/bin/python3 -IBS\n" + launcher)
    (root / entry).chmod(0o700)


if __name__ == "__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser(allow_abbrev=False)
    for key in ("root", "models"):
        parser.add_argument("--" + key, required=True, type=Path)
    for role in ROLES:
        parser.add_argument("--" + role, required=True)
    options = parser.parse_args()
    try:
        install(options)
    except Exception:
        parser.exit(1, "安装未完成，请检查路径、权限、绑定和源码。已有目录不会覆盖。\n")
    print("installed")
