"""Single local stage. Never calls an external host."""
from pathlib import Path
import os
import sys
import time
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'python/src'))
from codex_team_context.series_wake import check, parse, run, init, encode


def main():
    os.umask(0o077)
    action, directory, *args = sys.argv[1:]
    root = Path(directory)
    check(root.is_absolute() and root.resolve()==root, 'absolute root')
    data = None
    if action in ('init','submit','freeze','reconcile'):
        raw = sys.stdin.buffer.read(131073)
        check(len(raw)<=131072,'size')
        data = parse(raw)
    if action == 'init':
        return init(root,data)
    if action == 'claim':
        check(args[0] in ('series01','series02','series03'),'event')
        end = time.monotonic()+20
        while not (root/('ready-'+args[0])).exists() and time.monotonic()<end:
            time.sleep(.1)
    result = run(root,action,*args,data=data)
    if action == 'bind':
        try:
            with (root/('ready-'+args[0])).open('xb'):
                pass
        except FileExistsError:
            pass
    return result


if __name__=='__main__':
    try:
        print(encode(main()).decode())
    except Exception as exc:
        print(encode(dict(error=str(exc) if type(exc) is ValueError else type(exc).__name__)).decode())
        sys.exit(2)
