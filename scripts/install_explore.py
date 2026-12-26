"""Install or remove only three exact adapter files. No service changes."""
import argparse
import fcntl
import json
import os
from pathlib import Path
import runpy
import tempfile

SRC = Path(__file__).resolve().parents[1]
LIB = SRC/"python/src/codex_team_context"
HEADER = b"#!/usr/bin/python3 -IBS\n"


# Exact module bodies only. The generated adapter still pins the installed executable.
COMPATIBLE_CYCLES = frozenset({
    "bb5db1afa2b951aefeda21d35b6897354d6712e29de52448543be4015b7957ca",
    "8d08310647022db0986c0f70dc3c3a832cdd0a0ec777f55a80d774aa25120ec2",
    "62277f66deaea2b0f4b99de02eaa908b64bb5ca4bd1ee4b292293515cd4e462c",
    "aa2ccc4125527bf0b9a5ea3fff587cc04644f5c93de46b8d2951f506eda8eca5",
    "e133fef4cfb1c2e179456b31417381633e233e5dd68d2dc7b884adf394eaa647",
})


def read(path):
    if path.resolve(strict=True)!=path or not path.is_file() or path.stat().st_nlink!=1:
        raise ValueError()
    return path.read_bytes()


def apply(org,hub,rollback):
    module = LIB/"personal_explore.py"
    body = read(module)
    api = runpy.run_path(str(module))
    check, private, sha = api["check"], api["private"], api["digest"]
    check(not org.is_relative_to(hub) and not hub.is_relative_to(org))
    actual = api["pins"](org,hub)
    expected = [sha((HEADER if i<2 else b"")+read(LIB/name)) for i,name in enumerate(
        ("personal_host.py","personal_cycle.py","personal_wiki.py","personal_learning.py","local_models.py"))]
    if actual[1] != expected[1]:
        old = read(hub/"cycle")
        check(old.startswith(HEADER) and sha(old[len(HEADER):]) in COMPATIBLE_CYCLES)
        expected[1] = sha(old)
    if actual[3] in ("bce6210cfac834f5e7a8cb2dbdfafe2d5d559759eba5848f64c48688a2ece6e1",
                     "421d7e28f9d3319940e65725e506221c0f2329e924d5607200536840c7b854bc"):
        expected[3] = actual[3]
    check(actual[:5] == expected)
    check(json.loads((hub/"config.json").read_bytes())["owner"]==os.environ["CODEX_THREAD_ID"])
    private(org/"skills")
    settings = ("ORG, HUB, PINS = %r\n" % ((str(org),str(hub),actual),)).encode()
    payload = {}
    for role in ("ceo-session","liaison-session"):
        folder = private(org/"skills"/role)
        private(folder/"SKILL.md",0o600)
        payload[folder/"explore.md"] = (read(SRC/"skills"/role/"explore.md"),0o600)
    code = HEADER+settings+body
    compile(code,"explore","exec")
    payload[org/"bin/explore"] = (code,0o700)
    fd = os.open(org/"data",os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
    try:
        fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
        for p,(raw,mode) in payload.items():
            if os.path.lexists(p):
                check(private(p,mode).read_bytes()==raw)
        if rollback:
            for p in reversed(payload):
                p.unlink(missing_ok=True)
        else:
            for p,(raw,mode) in payload.items():
                if not os.path.lexists(p):
                    with tempfile.NamedTemporaryFile(dir=p.parent) as f:
                        f.write(raw)
                        f.flush()
                        os.fchmod(f.fileno(),mode)
                        os.fsync(f.fileno())
                        os.link(f.name,p)
    finally:
        os.close(fd)


if __name__=="__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser(allow_abbrev=False)
    parser.add_argument("--org",required=True,type=Path)
    parser.add_argument("--hub",required=True,type=Path)
    parser.add_argument("--rollback",action="store_true")
    args = parser.parse_args()
    try:
        apply(args.org,args.hub,args.rollback)
    except Exception:
        raise SystemExit("explore installation rejected")
