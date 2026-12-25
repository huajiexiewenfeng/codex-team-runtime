"""Prepare a new private night directory. Never start the relay."""
import argparse
import os
from pathlib import Path
import runpy

LIB=Path(__file__).resolve().parents[1]/"python/src/codex_team_context"


def install(root,path):
    module=LIB/"personal_night.py"
    if module.resolve()!=module or not module.is_file():
        raise ValueError()
    api=runpy.run_path(str(module))
    require=api["require"]
    cfg=api["parse"](api["private"](path))
    api["validate"](cfg)
    require(cfg["threads"]["manager"]==os.environ["CODEX_THREAD_ID"])
    require(root.is_absolute() and root.resolve()==root and root.parent.is_dir()
            and not root.parent.stat().st_mode & 0o022)
    for folder in (Path(cfg["lab"]),Path(cfg["models"])):
        require(not root.is_relative_to(folder) and not folder.is_relative_to(root))
    files={}
    for name in ("local_models.py","personal_scout.py","personal_night.py"):
        src=LIB/name
        require(src.resolve()==src and src.is_file() and src.stat().st_nlink==1)
        raw=src.read_bytes()
        compile(raw,name,"exec")
        if name=="personal_night.py":
            files["night"]=b"#!/usr/bin/python3 -IBS\n"+raw
        else:
            files[name]=raw
    root.mkdir(mode=0o700)
    (root/"events").mkdir(mode=0o700)
    api["save"](root/"config.json",cfg)
    for name,raw in files.items():
        with (root/name).open("xb") as f:
            f.write(raw)
            f.flush()
            os.fsync(f.fileno())
    (root/"night").chmod(0o700)
    api["save"](root/"pins.json",api["pins"](root))


if __name__=="__main__":
    os.umask(0o077)
    parser=argparse.ArgumentParser(allow_abbrev=False)
    parser.add_argument("--root",type=Path,required=True)
    parser.add_argument("--file",type=Path,required=True)
    args=parser.parse_args()
    try:
        install(args.root,args.file)
    except Exception:
        print('{"ok":false,"error":"installation_rejected"}')
        raise SystemExit(1)
    print('{"ok":true}')
