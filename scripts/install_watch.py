"""Add one executable to an existing private C installation. Never start it."""
import argparse
import os
from pathlib import Path
import runpy
import tempfile

PACKAGE = Path(__file__).resolve().parents[1]/"python/src/codex_team_context"
HEADER = b"#!/usr/bin/python3 -IBS\n"


def install(root, org):
    module = PACKAGE/"personal_watch.py"
    api = runpy.run_path(str(module))
    check, digest = api["check"], api["digest"]
    thread = os.environ["CODEX_THREAD_ID"]
    check(thread and not root.is_relative_to(org) and not org.is_relative_to(root))
    api["private"](root, directory=True)
    api["private"](root/"source.json")
    pins = (digest(HEADER+(PACKAGE/"personal_shadow.py").read_bytes()),
            digest(HEADER+(PACKAGE/"personal_host.py").read_bytes()),
            digest((root/"source.json").read_bytes()))
    api["verify"](root, org, pins)
    settings = (str(root), str(org), pins, digest(thread.encode()))
    payload = HEADER + ("ROOT, ORG, PINS, OWNER = %r\n" % (settings,)).encode() + module.read_bytes()
    compile(payload, "watch", "exec")
    with tempfile.NamedTemporaryFile(dir=root) as f:
        f.write(payload)
        f.flush()
        os.fchmod(f.fileno(), 0o700)
        os.fsync(f.fileno())
        os.link(f.name, root/"watch")


if __name__ == "__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser(allow_abbrev=False)
    for name in ("root", "org"):
        parser.add_argument("--"+name, type=Path, required=True)
    args = parser.parse_args()
    try:
        install(args.root, args.org)
    except Exception:
        raise SystemExit("installation rejected")
