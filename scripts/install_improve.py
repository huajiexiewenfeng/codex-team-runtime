"""Add only bin/improve to a trusted existing four-domain organization."""
import argparse
import hashlib
import os
from pathlib import Path
import runpy
import tempfile

PKG = Path(__file__).resolve().parents[1]/"python/src/codex_team_context"
HEADER = b"#!/usr/bin/python3 -IBS\n"


def source(p):
    if p.resolve(strict=True) != p or not p.is_file() or p.stat().st_nlink != 1:
        raise ValueError()
    return p.read_bytes()


def install(org):
    program = PKG/"personal_improve.py"
    body = source(program)
    lib = org/"lib/codex_team_context"
    api = runpy.run_path(str(program))
    private, check = api["private"], api["check"]
    for folder in (org,org/"bin",org/"lib",lib,org/"data"):
        private(folder)
    private(org/"binding.json",0o600)
    check(private(lib/"__init__.py",0o600).read_bytes() == b"")
    expected = (HEADER+source(PKG/"personal_host.py"),source(PKG/"personal_wiki.py"))
    check(private(org/"bin/wiki",0o700).read_bytes() == expected[0])
    check(private(lib/"personal_wiki.py",0o600).read_bytes() == expected[1])
    check(b'"shared"' in expected[1])
    pins = tuple(hashlib.sha256(raw).hexdigest() for raw in expected)
    code = HEADER + ("PINS = %r\n" % (pins,)).encode() + body
    compile(code,"improve","exec")
    with tempfile.NamedTemporaryFile(dir=org/"bin") as f:
        f.write(code)
        f.flush()
        os.fchmod(f.fileno(),0o700)
        os.fsync(f.fileno())
        os.link(f.name,org/"bin/improve")


if __name__ == "__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser(allow_abbrev=False)
    parser.add_argument("--org", type=Path, required=True)
    try:
        install(parser.parse_args().org)
    except Exception:
        raise SystemExit("installation rejected")
