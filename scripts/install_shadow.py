"""Stage one fresh standalone observer on a trusted local Mac volume."""
import argparse
import ctypes
import hashlib
import json
import os
from pathlib import Path
import plistlib
import runpy
import tempfile

MODULE = Path(__file__).resolve().parents[1]/"python/src/codex_team_context/personal_shadow.py"


def install(args):
    root = Path(args.root)
    source = Path(args.state)
    api = runpy.run_path(str(MODULE))
    require = api["require"]
    require(root.is_absolute() and root.name not in ("", "..")
            and root.parent.resolve(strict=True)==root.parent
            and not os.path.lexists(root))
    api["check_path"](source,root)
    api["utc"](args.start)
    require(args.team.strip()==args.team and args.team)
    config = json.dumps(dict(state=str(source),team=args.team,start=args.start)).encode()
    label = "local.codex.shadow."+hashlib.sha256(os.fsencode(root)).hexdigest()[:16]
    job = dict(Label=label,ProgramArguments=["/usr/bin/python3","-IBS",str(root/"shadow"),"once"],
               RunAtLoad=True,StartInterval=300,Nice=15,ProcessType="Background",
               StandardOutPath="/dev/null",StandardErrorPath="/dev/null")
    state = dict(binding=api["digest"](config),entries={},done={},stamp=None,
                 error="not_scanned",unresolved=None,lastSuccess=None)
    with tempfile.TemporaryDirectory(dir=root.parent) as tmp:
        stage = Path(tmp)/"app"
        stage.mkdir(mode=0o700)
        (stage/"source.json").write_bytes(config)
        (stage/"index.json").write_text(json.dumps(state))
        (stage/(label+".plist")).write_bytes(plistlib.dumps(job))
        (stage/"shadow").write_bytes(b"#!/usr/bin/python3 -IBS\n"+MODULE.read_bytes())
        (stage/"shadow").chmod(0o700)
        # Darwin RENAME_EXCL avoids replacing even a concurrently created empty directory.
        publish = ctypes.CDLL(None).renamex_np
        require(publish(os.fsencode(stage),os.fsencode(root),4)==0)
    return label


if __name__=="__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser()
    for key in ("root","state","team","start"):
        parser.add_argument("--"+key,required=True)
    try:
        print(install(parser.parse_args()))
    except Exception:
        raise SystemExit("installation rejected")
