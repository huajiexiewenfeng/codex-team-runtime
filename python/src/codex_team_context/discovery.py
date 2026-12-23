"""Opt-in foreground discovery. Never installed as a global MCP tool.

Only the host composes _Session. Its guard pins the authenticated principal,
registry namespace, permission ledger and source snapshot through commit.
Only read/record JSON parameters may cross the untrusted boundary.
"""
import fcntl
import hashlib
import json
import os
import re
import secrets
import stat
from contextlib import contextmanager
from pathlib import Path

from .team_registry import TeamRegistry


class Denied(Exception):
    """Fail closed, independent of business dispatch."""


def read(request):
    raise Denied("no trusted host")


record = read


def check(ok, reason="invalid"):
    if not ok:
        raise Denied(reason)


def encode(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def digest(obj):
    return hashlib.sha256(encode(obj)).hexdigest()


def ident(value):
    check(type(value) is str and re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.:-]{0,127}", value))
    return value


def positive(n):
    check(type(n) is int and 0 < n < 2**63)
    return n


def fields(obj, names):
    check(type(obj) is dict and set(obj) == set(names.split()), "fields")


def boundary(fn):
    def call(*args):
        try:
            return fn(*args)
        except Denied:
            raise
        except Exception as error:
            raise Denied("unavailable") from error
    return call


def private(path, directory=False):
    info = path.lstat()
    check(path.is_absolute() and path.resolve(strict=True) == path and
          info.st_uid == os.getuid() and not info.st_mode & 0o077 and
          (stat.S_ISDIR(info.st_mode) if directory else
           stat.S_ISREG(info.st_mode) and info.st_nlink == 1), "unsafe path")


def identity(host):
    path = Path(host.registry)
    check(".." not in path.parts, "unsafe path")
    private(path)
    registry = TeamRegistry(registry_path=path)
    # Same registry replay and readiness checks, no runtime link or Node invocation.
    data = registry._validated(registry._store.read())
    pair = registry._member_by_identity(data, *host.principal)
    check(pair and "runtime" not in pair[0], "unavailable binding")
    team, member = pair
    leader = registry._member(team, team["leaderMemberId"])
    cap = registry._capsule(data, team, member, runtime_phase=None)
    check(leader["role"] == "Manager" and cap["onboarding"]["status"] == "ready" and cap["status"] == "active"
          and leader["lifecycle"] == "active" and member["role"] == "Liaison", "binding")
    target = [data["registryId"], team["id"], member["id"], *host.principal,
              member["binding"]["revision"], leader["id"], leader["binding"]]
    check(encode(target) == encode(host.target), "binding changed")
    return path, target


@contextmanager
def locked(path, target, create=False):
    root = path.with_name(path.name + ".discovery")
    team = root / digest(target[:2])
    for directory in (root, team):
        if create:
            directory.mkdir(mode=0o700, exist_ok=directory == root)
        private(directory, True)
    fd = os.open(team, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield team / "control.json", fd
    finally:
        os.close(fd)


def save(file, fd, state, validate):
    body = encode(dict(state=state, checksum=digest(state)))
    check(len(body) <= 8_000_000, "capacity")
    tmp = file.with_name(secrets.token_hex(16))
    with os.fdopen(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb") as out:
        out.write(body)
        out.flush()
        os.fsync(out.fileno())
    try:
        validate()
        os.replace(tmp, file)
    finally:
        tmp.unlink(missing_ok=True)
    os.fsync(fd)


@boundary
def _provision(host):
    """Host-only, once. Missing state at runtime never silently reinitializes."""
    with host.guard():
        path, target = identity(host)
        with locked(path, target, True) as (file, fd):
            save(file, fd, dict(root=digest(str(path)), target=target, rev=0, goals={}, epochs=[], operations={}),
                 lambda: check(identity(host) == (path, target)))


def permission(host, target):
    g = json.loads(encode(host.confirmed()))
    fields(g, "target revision goal evidence epoch status expires source fields review due window")
    check(encode(g["target"]) == encode(target) and g["evidence"] and ident(g["evidence"]), "confirmation")
    for k in ("revision", "epoch", "expires", "due", "window"):
        positive(g[k])
    fields(g["goal"], "id intent metric floor stop")
    ident(g["goal"]["id"])
    for text in g["goal"].values():
        check(type(text) is str and text.strip() and len(text) <= 512)
    ident(g["source"])
    check(g["fields"] == ["category"] and type(g["review"]) is bool, "scope")
    check(g["status"] == "active", "paused or revoked")
    check(positive(host.clock()) < g["expires"], "expired")
    return g


def source(host, grant, epoch):
    # Bounded append-only metadata index, no material on quiet paths.
    index = host.index()
    fields(index, "complete entries head")
    entries = index["entries"]
    check(index["complete"] is True, "unknown coverage")
    check(type(entries) is list and type(index["head"]) is int and
          len(entries) == index["head"] <= 2048, "gap")
    seen = {}
    latest = {}
    prefix = []
    changes = []
    for n, item in enumerate(entries, 1):
        fields(item, "seq team source id revision kind sha")
        check(positive(item["seq"]) == n and item["team"] == grant["target"][1]
              and item["source"] == grant["source"], "source or gap")
        key = ident(item["id"]), positive(item["revision"])
        check(item["kind"] in ("fact", "self", "summary") and
              re.fullmatch("[a-f0-9]{64}", item["sha"]), "metadata")
        fingerprint = digest([item["kind"], item["sha"]])
        check(seen.get(key, fingerprint) == fingerprint, "event conflict")
        if key not in seen:
            check(key[1] > latest.get(key[0], 0), "event revision rollback")
            latest[key[0]] = key[1]
        if key not in seen and item["kind"] == "fact" and n > epoch["completed"]:
            changes.append(n)
        seen[key] = fingerprint
        prefix.append(digest(item))
    old = epoch["prefix"]
    check(prefix[:len(old)] == old, "source rollback")
    return entries, prefix, changes


def pending(host, grant, epoch):
    entries, prefix, changes = source(host, grant, epoch)
    if epoch["results"] and epoch["results"][-1]["decision"] == "stop":
        return None, prefix, entries
    if epoch["active"]:
        return epoch["active"]["envelope"], prefix, entries
    due = host.clock() >= grant["due"] and not epoch["reviewed"]
    if not epoch["baseline"]:
        reason = "baseline"
    elif changes:
        reason = "fact"
    elif due and grant["review"]:
        reason = "review"
    else:
        return None, prefix, entries
    # One fact per check. Leave subsequent facts outside the frozen range.
    end = changes[1] - 1 if len(changes) > 1 else len(prefix)
    event = entries[changes[0]-1] if changes else None
    tag = [event["id"], event["revision"]] if event else [reason, grant["window"]]
    key = digest([grant["target"][:2], grant["goal"]["id"], grant["revision"],
                  grant["source"], reason, tag])
    env = dict(key=key, attempt=key, target=digest(grant["target"]), epoch=grant["epoch"],
               reason=reason, start=epoch["completed"], end=end,
               fingerprint=digest([grant, prefix[:end]]), fact=changes[0] if changes else 0)
    return env, prefix, entries


def public(run):
    return {k: v for k, v in run.items() if k not in ("secret", "token")} if run else None


def activate(state, grant):
    rev = grant["revision"]
    check(rev == state["rev"] + 1, "revision")
    if state["epochs"]:
        check(grant["goal"]["id"] == state["goals"][str(rev-1)]["id"]
              and grant["epoch"] > state["epochs"][-1]["epoch"], "old grant")
    state["goals"][str(rev)] = grant["goal"]
    state["rev"] = rev
    state["epochs"].append(dict(epoch=grant["epoch"], grant=digest(grant),
                                completed=0, prefix=[], active=None, results=[],
                                baseline=False, reviewed=False))
    return {"revision": rev, "status": "activated"}


def checked_material(host, grant, epoch, validate):
    """Recompute the frozen coverage under the host guard, independent of caller evidence."""
    env = epoch["active"]["envelope"]
    entries, prefix, changes = source(host, grant, epoch)
    end = env["end"]
    check(epoch["completed"] == env["start"] <= end <= len(epoch["prefix"])
          and digest([grant, prefix[:end]]) == env["fingerprint"], "coverage")
    seq = env["fact"]
    check([n for n in changes if n <= end] == ([seq] if seq else []), "fact range")
    validate()
    if not seq:
        return {}
    expected = entries[seq-1]["sha"]
    data = host.material(seq)
    validate()
    fields(data, "category")
    verified = {"category": ident(data["category"])}
    check(digest(verified) == expected, "payload")
    return verified


def mutate(host, grant, epoch, req, validate):
    action = req["action"]
    run = epoch["active"]
    if action == "claim":
        env = req["envelope"]
        check(type(env) is dict and ident(env.get("attempt")))
        for past in epoch["results"]:
            if past["envelope"]["key"] == env.get("key"):
                check(encode(past["envelope"]) == encode(env), "conflict")
                return past
        expected, prefix, _ = pending(host, grant, epoch)
        check(expected and encode(expected) == encode(env), "conflict")
        if run:
            return public(run)
        epoch["prefix"] = prefix
        run = dict(runId=secrets.token_hex(16), generation=1, envelope=env, status="claimed")
        epoch["active"] = run
    else:
        check(run and ident(req["runId"]) == run["runId"] and
              positive(req["generation"]) == run["generation"], "stale holder")
        if action == "resume":
            source(host, grant, epoch)
            check(host.can_resume(run["runId"], run["generation"]) is True, "no takeover")
            run["generation"] += 1
        else:
            check(secrets.compare_digest(digest(ident(req["token"])), run["secret"]), "token")
            check(req["decision"] in ("unknown", "continue", "stop", "adjust"))
            check(type(req["evidence"]) is list and 1 <= len(req["evidence"]) <= 16)
            for ref in req["evidence"]:
                ident(ref)
            ident(req["remaining"])
            ident(req["next"])
            env = run["envelope"]
            material = checked_material(host, grant, epoch, validate)
            result = dict(public(run), materialSha256=digest(material) if material else None,
                          status="completed", **{
                k: req[k] for k in ("decision", "evidence", "remaining", "next")})
            epoch["results"].append(result)
            epoch["completed"] = env["end"]
            epoch["baseline"] = True
            epoch["reviewed"] |= env["reason"] == "review"
            epoch["active"] = None
            return result
    token = secrets.token_hex(32)
    run["secret"] = digest(token)
    return dict(public(run), token=token)


class _Session:
    """Host-only adapter. Expose only the two bound methods to a JSON caller."""

    def __init__(self, host):
        self.host = host

    @boundary
    def read(self, request):
        return self._call(request, False)

    @boundary
    def record(self, request):
        return self._call(request, True)

    def _call(self, request, writing):
        check(type(request) is dict and len(encode(request)) <= 8192)
        req = json.loads(encode(request))
        host = self.host
        with host.guard():
            path, target = identity(host)
            with locked(path, target) as (file, fd):
                private(file)
                check(file.stat().st_size <= 8_000_000, "capacity")
                doc = json.loads(file.read_bytes())
                state = doc["state"]
                check(digest(state) == doc["checksum"] and state["target"] == target
                      and state["root"] == digest(str(path)), "store")
                if not writing and req.get("view") == "history":
                    fields(req, "view revision")
                    check(host.history_allowed() is True, "history")
                    rev = positive(req["revision"])
                    check(rev <= state["rev"], "revision")
                    results = state["epochs"][rev-1]["results"]
                    return dict(goal=state["goals"][str(rev)], last=results[-1] if results else None)

                grant = permission(host, target)

                def validate():
                    check(identity(host) == (path, target) and
                          permission(host, target) == grant, "authority changed")

                if writing:
                    shapes = dict(activate="", claim="envelope", resume="runId generation",
                                  finish="runId generation token decision evidence remaining next")
                    action = req.get("action")
                    check(action in shapes, "action")
                    fields(req, "action op revision " + shapes[action])
                    check(positive(req["revision"]) == grant["revision"], "revision")
                    op = ident(req["op"])
                    check(grant["revision"] >= state["rev"], "obsolete")
                    previous = state["operations"].get(op)
                    if previous:
                        check(previous["hash"] == digest([grant, req]), "operation conflict")
                        validate()
                        original = previous["result"]
                        if action == "claim":
                            epoch = self._epoch(state, grant)
                            for run in [*epoch["results"], epoch["active"]]:
                                if run and run["runId"] == original["runId"]:
                                    return public(run)
                            raise Denied("missing run")
                        return public(original)
                    if action == "activate":
                        result = activate(state, grant)
                    else:
                        epoch = self._epoch(state, grant)
                        validate()
                        result = mutate(host, grant, epoch, req, validate)
                    state["operations"][op] = dict(hash=digest([grant, req]), result=public(result))
                    save(file, fd, state, validate)
                    return result

                epoch = self._epoch(state, grant)
                if req:
                    fields(req, "view runId generation token")
                    check(req["view"] == "material")
                    run = epoch["active"]
                    check(run and ident(req["runId"]) == run["runId"] and
                          positive(req["generation"]) == run["generation"] and
                          secrets.compare_digest(digest(ident(req["token"])), run["secret"]), "holder")
                    validate()
                    return checked_material(host, grant, epoch, validate)
                validate()
                if epoch["results"] and epoch["results"][-1]["decision"] == "stop":
                    return dict(status="stopped", revision=state["rev"], completed=epoch["completed"],
                                discovered=len(epoch["prefix"]), pending=None, current=None,
                                last=epoch["results"][-1])
                env, prefix, _ = pending(host, grant, epoch)
                validate()
                due = host.clock() >= grant["due"] and not epoch["reviewed"]
                status = "pending" if env else ("due-unapproved" if due else "quiet")
                return dict(status=status, revision=state["rev"], completed=epoch["completed"],
                            discovered=len(prefix), pending=env, current=public(epoch["active"]),
                            last=epoch["results"][-1] if epoch["results"] else None)

    @staticmethod
    def _epoch(state, grant):
        check(state["rev"] == grant["revision"] and
              state["epochs"][-1]["grant"] == digest(grant), "not activated or changed")
        return state["epochs"][-1]
