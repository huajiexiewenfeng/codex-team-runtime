"""Darwin timeout recovery for trusted, non-detaching E03/E05 adapters."""
import ctypes
import json
import os
import re
import secrets
import stat
import sys
from contextlib import ExitStack

# Darwin SDK sys/fcntl.h and sys/stdio.h. No fallback to replacing rename.
_NOFOLLOW_ANY = 0x20000000
_EXCL = 0x4


def group_gone(pid):
    try:
        os.killpg(pid, 0)
    except ProcessLookupError:
        return True
    except OSError:
        pass
    return False


def _move(src, name, dst, target):
    rename = ctypes.CDLL(None, use_errno=True).renameatx_np
    rename.argtypes = [ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_char_p, ctypes.c_uint]
    rename.restype = ctypes.c_int
    if rename(src, os.fsencode(name), dst, os.fsencode(target), _EXCL):
        raise OSError(ctypes.get_errno(), "exclusive isolation failed")


def _identity(st):
    return [str(st.st_dev), str(st.st_ino), str(st.st_mtime_ns)]


def _matches(st, identity):
    return (stat.S_ISREG(st.st_mode) and st.st_nlink == 1 and st.st_uid == os.geteuid()
            and _identity(st) == identity)


def _recover(path, raw, identity, changed):
    parent, name = os.path.split(path)
    with ExitStack() as stack:
        def opened(*args, **kwargs):
            fd = os.open(*args, **kwargs)
            stack.callback(os.close, fd)
            return fd

        root = opened(parent, os.O_RDONLY | os.O_DIRECTORY | _NOFOLLOW_ANY)
        def entry(directory, leaf):
            return os.stat(leaf, dir_fd=directory, follow_symlinks=False)

        if not _matches(entry(root, name), identity):
            return False
        handle = opened(name, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW, dir_fd=root)
        def intact():
            return (_matches(os.fstat(handle), identity)
                    and os.pread(handle, len(raw)+1, 0) == raw)

        if str(os.fstat(handle).st_ctime_ns) != changed or not intact():
            return False
        quarantine = ".notice-" + secrets.token_hex(16)
        os.mkdir(quarantine, 0o700, dir_fd=root)
        box = opened(quarantine, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=root)
        private = os.fstat(box)
        if private.st_uid != os.geteuid() or private.st_mode & 0o077:
            return False
        try:
            if not os.path.samestat(entry(root, name), os.fstat(handle)):
                return False
            _move(root, name, box, "held")
            # Never unlink the public name. Even an identical replacement
            # at rename time must be restored without overwriting a new lock.
            removed = False
            try:
                if not intact() or not _matches(entry(box, "held"), identity):
                    return False
                os.unlink("held", dir_fd=box)
                removed = True
                return True
            finally:
                if not removed:
                    _move(box, "held", root, name)
        finally:
            if os.path.samestat(entry(root, quarantine), private):
                os.rmdir(quarantine, dir_fd=root)  # never recursively purge leftovers


def recover(stderr, token, allowed, pid):
    from .notice import strict_json
    if (sys.platform != "darwin" or len(allowed) != 3 or not re.fullmatch("[a-f0-9]{32}", token)
            or not all(os.path.isabs(p) and p == os.path.normpath(p) and p.endswith(".lock")
                       for p in allowed)):
        return False
    suffixes = (".manager-inbox.json.lock", ".submission-notices.json.lock")
    if not any(p.endswith(s) and p[:-len(s)] + ".lock" in allowed
               for p in allowed for s in suffixes):
        return False
    reports = {}
    for line in stderr.split(b"\n"):
        if not line:
            continue
        report = strict_json(line.decode("utf-8"))
        if type(report) is not dict or set(report) != {"e03Lock", "identity", "changed"}:
            return False
        owner = report["e03Lock"]
        if type(owner) is not dict or set(owner) != {"path", "token", "nonce", "pid"}:
            return False
        path = owner["path"]
        if (path not in allowed or path in reports or owner["token"] != token
                or type(owner["pid"]) is not int or owner["pid"] != pid
                or not re.fullmatch("[a-f0-9]{8}-[a-f0-9]{4}-4[a-f0-9]{3}-[89ab][a-f0-9]{3}-[a-f0-9]{12}", owner["nonce"])):
            return False
        raw = json.dumps(owner, ensure_ascii=False, separators=(",", ":")).encode()
        reports[path] = raw, report["identity"], report["changed"]
    for path in reversed(reports):
        if not _recover(path, *reports[path]):
            return False
    for path in allowed:
        try:
            os.lstat(path)
        except FileNotFoundError:
            continue
        return False
    return True
