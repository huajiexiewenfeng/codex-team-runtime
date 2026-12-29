"""Bind the approved adjacent Capture writer to the current local Manager."""
from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import re
import stat

_HOME = Path(__file__).parent
_CAPTURE = "9e870d0e76050881c5ea35538b7fb90783aa7ab3b394dbe89f960240e1f15fd8"


def _check(ok):
    if not ok:
        raise PermissionError("RSI binding unavailable")


def _private(path, *, registry_parent=False):
    s = path.lstat()
    _check(path.is_absolute() and path.resolve(strict=True) == path and
           stat.S_ISDIR(s.st_mode) and s.st_uid == os.getuid())
    _check(not (s.st_mode & 0o022) if registry_parent else stat.S_IMODE(s.st_mode) == 0o700)
    return s.st_dev, s.st_ino


def _read(path, code=False):
    _check(path.resolve(strict=True) == path)
    with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as f:
        s = os.fstat(f.fileno())
        _check(stat.S_ISREG(s.st_mode) and s.st_uid == os.getuid() and s.st_nlink == 1
               and s.st_size <= 8*1024*1024 and os.path.samestat(s, path.lstat()))
        _check(not s.st_mode & 0o022 if code else stat.S_IMODE(s.st_mode) == 0o600)
        raw = f.read(s.st_size+1)
        end = path.lstat()
        _check(len(raw) == s.st_size and os.path.samestat(s, end) and s.st_mtime_ns == end.st_mtime_ns)
        return raw


def _unique(pairs):
    _check(len(dict(pairs)) == len(pairs))
    return dict(pairs)


def _binding():
    try:
        home_id = _private(_HOME)
        thread = os.environ["CODEX_THREAD_ID"]
        _check(thread and thread.strip() == thread)
        config = json.loads(_read(_HOME/"config.json"), object_pairs_hook=_unique)
        registry = Path(config["registry"])
        _check(str(registry) == config["registry"] and registry.is_absolute())
        _private(registry.parent, registry_parent=True)
        data = json.loads(_read(registry), object_pairs_hook=_unique)
        matches, ids = [], set()
        _check(type(data["teams"]) is list)
        for team in data["teams"]:
            tid = team["id"]
            _check(tid not in ids and type(team["members"]) is list)
            ids.add(tid)
            for member in team["members"]:
                binding = member["binding"]
                if binding["threadId"] == thread:
                    matches.append((team,member,binding))
        _check(len(matches) == 1)
        team, member, binding = matches[0]
        tid, leader = team["id"], team["leaderMemberId"]
        revision = binding.get("revision")
        _check(binding["hostId"] == "local" and
               ("revision" not in binding or (type(revision) is int and revision > 0)))
        _check(type(leader) is str and leader and member["id"] == leader and
               member["role"] == "Manager" and member["lifecycle"] == "active" and
               sum(m["id"] == leader for m in team["members"]) == 1 and
               sum(m["role"] == "Manager" for m in team["members"]) == 1)
        _check(re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}", tid))
        roots = config["roots"]
        root = _HOME/"sources"/tid
        _check(roots[tid] == str(root) and sum(v == str(root) for v in roots.values()) == 1)
        _private(root.parent)
        return (root, tid, leader, thread, revision, str(registry),
                data.get("registryId"), home_id, _private(root))
    except (OSError, ValueError, TypeError, KeyError, AttributeError, RuntimeError):
        raise PermissionError("RSI binding unavailable") from None


def session(round_id, *, feedback=None, review_verifier=None):
    """Resolve from the trusted process, never from a caller-supplied team or path."""
    original = _binding()
    root, team = original[:2]
    try:
        _read(_HOME/"rsi_team.py", code=True)
        path = _HOME/"rsi_capture.py"
        body = _read(path, code=True)
        _check(hashlib.sha256(body).hexdigest() == _CAPTURE)
    except (OSError, RuntimeError):
        raise PermissionError("RSI binding unavailable") from None

    # Execute only the approved bytes. Do not search sys.path or load a stale .pyc.
    namespace = {"__name__": "_rsi_capture"}
    exec(compile(body, str(path), "exec"), namespace)

    class Bound(namespace["Capture"]):
        @contextmanager
        def _edit(self, item_id, create=False):
            def verify():
                _check((self.root,self.team,self.round) == (root,team,round_id)
                       and self.feedback is feedback and _binding() == original)
            verify()
            with super()._edit(item_id, create=create) as record:
                verify()
                yield record
                verify()

    goals = _HOME/"rsi_goals.py"
    if os.path.lexists(goals):
        raw = _read(goals,code=True)
        _check(hashlib.sha256(raw).hexdigest()=="febf0d96e5d6805c27c5f9c1a653f310377d911fa7a70355051ccbc45089f8fe")
        scope = {"__name__":"_rsi_goals"}
        exec(compile(raw,str(goals),"exec"),scope)

        def verify(job):
            _check((job.root,job.team,job.round)==(root,team,round_id)
                   and job.feedback is feedback and _binding()==original)

        def load(path):
            return json.loads(_read(path),object_pairs_hook=_unique)

        Bound = scope["attach"](Bound,original,verify,_HOME,load,namespace,_read,review_verifier)
    return Bound(root, team, round_id, feedback)
