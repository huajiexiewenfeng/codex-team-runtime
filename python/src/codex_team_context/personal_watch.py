"""Foreground only. No data source or model access in this adapter."""
import fcntl
import hashlib
import json
import os
from datetime import datetime, timezone
from pathlib import Path
import stat
import subprocess
import sys
import time


def check(ok):
    if not ok:
        raise ValueError()


def private(path, directory=False, executable=False):
    info = path.lstat()
    check(path.is_absolute() and path.resolve(strict=True) == path)
    check(info.st_uid == os.getuid())
    check(stat.S_IMODE(info.st_mode) == (0o700 if directory or executable else 0o600))
    check(stat.S_ISDIR(info.st_mode) if directory else
          stat.S_ISREG(info.st_mode) and info.st_nlink == 1)


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def verify(root, org, pins):
    for directory in (root, org, org/"bin"):
        private(directory, directory=True)
    for file, pin in zip((root/"shadow", org/"bin/wiki", root/"source.json"), pins):
        private(file, executable=file.name != "source.json")
        check(digest(file.read_bytes()) == pin)
    private(root/"index.json")


def call(argv, data=b"", env=None):
    p = subprocess.run(argv, input=data, capture_output=True, cwd="/",
                       timeout=90, env=env or {})
    return p.returncode, json.loads(p.stdout)


def summary(root, refresh):
    rc, obj = call([str(root/"shadow"), "once" if refresh else "status"])
    error = obj["error"]
    if error == "rejected_or_busy":
        return dict(ok=False, error=error)
    check(error in (None, "source_unavailable", "invalid_or_changed", "not_scanned"))
    check(obj["ok"] is (error is None) and rc == (0 if obj["ok"] else 2))
    last = obj["lastSuccess"]
    if last is not None:
        dt = datetime.fromisoformat(last)
        check(dt.tzinfo == timezone.utc and dt.isoformat(timespec="seconds") == last)
    result = dict(ok=obj["ok"], error=error, lastSuccess=last)
    for field in ("pending", "unresolved"):
        value = obj[field]
        check((type(value) is int and value >= 0) or (value is None and last is None))
        result[field] = value
    return result


def emit(result):
    print(json.dumps(result), flush=True)


def run(root, org, pins, owner, cmd):
    check(cmd in ("run", "status", "refresh"))
    thread = os.environ["CODEX_THREAD_ID"]
    check(thread)
    verify(root, org, pins)
    if cmd != "run":
        rc, reply = call([str(org/"bin/wiki")], b'{"op":"status"}',
                         {"CODEX_THREAD_ID": thread})
        check(rc == 0 and set(reply) == {"ok","actor"} and reply["ok"] is True
              and reply["actor"] in ("ceo","liaison"))
        result = summary(root, cmd == "refresh")
        emit(result)
        return 0 if result["ok"] else 2

    check(digest(thread.encode()) == owner)
    private(root/"watch", executable=True)
    with (root/"watch").open("rb") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        previous = None
        while True:
            verify(root, org, pins)
            result = summary(root, True)
            change = (result["error"], result.get("pending"), result.get("unresolved"))
            if change != previous:
                emit(result)
                previous = change
            time.sleep(300)


if __name__ == "__main__":
    try:
        command, = sys.argv[1:]
        check(Path(__file__) == Path(ROOT)/"watch")
        sys.exit(run(Path(ROOT), Path(ORG), PINS, OWNER, command))
    except KeyboardInterrupt:
        sys.exit(130)
    except Exception:
        emit(dict(ok=False, error="denied_busy_or_invalid"))
        sys.exit(2)
