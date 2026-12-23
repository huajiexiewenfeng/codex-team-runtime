"""Explicit Manager console. No MCP registration or native transport.

Only a trusted operator can select config and method, including the epoch.
Do not expose the console to an agent or treat its arguments as authentication.
"""
from contextlib import contextmanager
import ctypes
import fcntl
import hashlib
import json
import os
from pathlib import Path
import secrets
import sys
import time

from . import discovery as ds
from .discovery import check, digest, encode, fields, ident, positive
from .team_registry import TeamRegistry


def unique(pairs):
    result = dict(pairs)
    check(len(result) == len(pairs), "duplicate field")
    return result


def canonical(value, directory=False):
    p = Path(value)
    check(str(p) == value and p.is_absolute() and p.resolve(strict=True) == p, "path")
    check(p.is_dir() if directory else p.is_file() and p.stat().st_nlink == 1, "path type")
    return p


def pin(path):
    info = path.stat()
    return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns


def publish_exclusive(parent, staged, team):
    """Atomic directory publication. Never fall back to replacing an empty directory."""
    libc = ctypes.CDLL(None, use_errno=True)
    if sys.platform == "darwin":
        rename, exclusive = libc.renameatx_np, 0x00000004  # RENAME_EXCL
    elif sys.platform.startswith("linux"):
        rename, exclusive = libc.renameat2, 1  # RENAME_NOREPLACE
    else:
        raise ds.Denied("exclusive rename unavailable")
    rename.argtypes = [ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_char_p, ctypes.c_uint]
    rename.restype = ctypes.c_int
    if rename(parent, os.fsencode(staged), parent, os.fsencode(team), exclusive):
        raise ds.Denied("exclusive publication refused")


@contextmanager
def initial(operator):
    """Only the exact team key is authoritative. Never reuse or scan abandoned stages."""
    registry = operator.registry
    root = registry.with_name(registry.name + ".discovery")
    root.mkdir(mode=0o700, exist_ok=True)
    ds.private(root, True)
    team = digest(operator.target[:2])
    check(not os.path.lexists(root / team), "existing team namespace")
    name = ".grant-" + secrets.token_hex(16)
    flags = os.O_DIRECTORY | os.O_RDONLY | os.O_NOFOLLOW
    parent = os.open(root, flags)
    try:
        os.mkdir(name, mode=0o700, dir_fd=parent)
        stage = root / name
        file = stage / "control.json"
        fd = os.open(name, flags, dir_fd=parent)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            yield file, fd
            ds.private(file)
            check(file.read_bytes() == encode(dict(state=operator.state_doc,
                  checksum=digest(operator.state_doc))), "staged control")
            check(os.path.samestat(root.lstat(), os.fstat(parent))
                  and os.path.samestat(os.stat(name, dir_fd=parent, follow_symlinks=False),
                                       os.fstat(fd)), "stage changed")
            operator.validate()
            publish_exclusive(parent, name, team)
            os.fsync(parent)
        finally:
            os.close(fd)
    finally:
        os.close(parent)


class Operator:
    """Never construct from the relayed JSON. Private host input only."""

    def __init__(self, config):
        self.file = canonical(config)
        ds.private(self.file)
        check(self.file.stat().st_size <= 16384)
        self.original = self.file.read_bytes()
        c = json.loads(self.original, object_pairs_hook=unique)
        fields(c, "registry node runtimeRoot statePath registryId teamId teamRevision "
                  "manager liaison managerTurn liaisonTurn proof epoch")
        self.registry = canonical(c["registry"])
        ds.private(self.registry)
        self.state = canonical(c["statePath"])
        check(self.state.name == "state.json" and self.state.parent.name == ".team", "state path")
        root = canonical(c["runtimeRoot"], True)
        adapter = canonical(str(root / "src/registry-adapter.mjs"))
        node = canonical(c["node"])
        check(os.access(node, os.X_OK) and not os.environ.get("NODE_OPTIONS")
              and not os.environ.get("NODE_PATH"), "node environment")
        self.files = [self.file, self.registry, self.state, node, adapter]
        self.snapshot = [pin(p) for p in self.files]
        self.c = c
        self.turns = {k: ident(c[k]) for k in ("managerTurn", "liaisonTurn", "proof")}
        check(c["managerTurn"] != c["liaisonTurn"], "turns")
        self.epoch = c["epoch"]
        check(type(self.epoch) is int and self.epoch >= 0)
        self.binding = digest([{k: v for k, v in c.items() if k not in self.turns and k != "epoch"},
                               hashlib.sha256(adapter.read_bytes()).hexdigest()])
        positive(c["teamRevision"])
        manager, liaison = c["manager"], c["liaison"]
        for actor in (manager, liaison):
            fields(actor, "hostId threadId memberId revision")
            positive(actor["revision"])
            for key in ("hostId", "threadId", "memberId"):
                ident(actor[key])
        self.target = [ident(c["registryId"]), ident(c["teamId"]), liaison["memberId"],
                       liaison["hostId"], liaison["threadId"], liaison["revision"],
                       manager["memberId"], {k: v for k, v in manager.items() if k != "memberId"}]
        self.store = TeamRegistry(registry_path=self.registry, node_executable=node, runtime_root=root)
        self.inspect()

    def unchanged(self):
        for path, stamp in zip(self.files, self.snapshot):
            check(canonical(str(path)) == path and pin(path) == stamp, "snapshot changed")
        check(self.file.read_bytes() == self.original, "operator changed")

    def inspect(self):
        c = self.c
        data = self.store._validated(self.store._store.read())
        team = self.store._team(data, c["teamId"])
        check(data["registryId"] == c["registryId"] and team["revision"] == c["teamRevision"]
              and team["leaderMemberId"] == c["manager"]["memberId"]
              and team["runtime"]["statePath"] == str(self.state), "registry mismatch")
        # Check both paths and identities before TeamRegistry can follow any link.
        for role in ("Manager", "Liaison"):
            actor = c[role.lower()]
            member = self.store._member(team, actor["memberId"])
            check(member["role"] == role and member["lifecycle"] == "active"
                  and dict(memberId=member["id"], **member["binding"]) == actor, "role or binding")
        state = json.loads(self.state.read_bytes())
        link = state["registry"]
        check(link["registryPath"] == str(self.registry) and link["phase"] == "active"
              and state["team"]["id"] == c["teamId"], "link")
        invite = state["session"]["invitation"]
        check(invite["confirmedAt"] and invite["confirmationId"]
              and invite["managerId"] == c["manager"]["memberId"]
              and invite["liaisonId"] == c["liaison"]["memberId"]
              and invite["target"] == {k: c["liaison"][k] for k in ("hostId", "threadId")},
              "pairing")
        for role in ("Manager", "Liaison"):
            actor = c[role.lower()]
            member = next(m for m in state["members"] if m["id"] == actor["memberId"])
            check(member["role"] == role and member["lifecycle"] == "active"
                  and member["binding"] == dict(status="bound", hostId=actor["hostId"],
                                                threadId=actor["threadId"]), "state binding")
            self.unchanged()
            cap = self.store.read(actor["hostId"], actor["threadId"])
            check(cap and cap["status"] == "active" and cap["onboarding"]["status"] == "ready"
                  and cap["executionIntegration"] == "connected" and cap["team"]["id"] == c["teamId"]
                  and cap["runtime"]["runtimeRoot"] == c["runtimeRoot"]
                  and cap["member"]["memberId"] == actor["memberId"], "not ready")
        self.binding = digest([self.binding, invite, team["runtime"], cap["policyRevision"]])
        self.unchanged()

    def confirmed(self):
        return self.state_doc["authority"]

    @staticmethod
    def clock():
        return int(time.time())

    def validate(self):
        self.unchanged()
        check(ds.permission(self, self.target) == self.grant, "authority changed")

    def index(self):
        items = self.state_doc["facts"]
        entries = [dict(seq=i, id=item["id"], team=self.target[1], source="category",
                        revision=1, kind="fact", sha=item["sha"])
                   for i, item in enumerate(items, 1)]
        return dict(head=len(items), complete=True, entries=entries)

    def material(self, seq):
        return self.state_doc["facts"][seq-1]["data"]

    def can_resume(self, run, generation):
        # Only Manager can invoke resume after explicit fencing review.
        return self.method == "record" and self.grant["epoch"] == self.epoch

    def authorize(self, request, method):
        s = self.state_doc
        current = s["authority"]
        active = s["epochs"][-1]["active"] if s["epochs"] else None
        schema = "goal revision expires due review confirmation"
        fields(request, schema + (" handoff" if active else ""))
        if active:
            check(request["handoff"] == active["runId"], "handoff")
        ref = ident(request["confirmation"])
        check(ref not in s["confirmations"], "confirmation replay")
        if current:
            check(method == ("regrant" if current["status"] == "revoked" else "renew"),
                  "wrong authorization transition")
            for key in ("goal", "revision", "due", "review"):
                check(encode(request[key]) == encode(current[key]), "goal or scope change")
        else:
            check(method == "grant" and request["revision"] == 1, "initial grant")
        grant = dict(goal=request["goal"], revision=request["revision"], expires=request["expires"],
                     due=request["due"], review=request["review"], target=self.target,
                     evidence=ref, epoch=self.epoch+1, status="active", source="category",
                     fields=["category"], window=1)
        s["authority"] = grant
        self.grant = ds.permission(self, self.target)
        s["confirmations"].append(ref)
        if not current:
            ds.activate(s, grant)
        else:
            epoch = s["epochs"][-1]
            epoch.update(epoch=grant["epoch"], grant=digest(grant))
            if active:
                # Retain the original attempt, facts and run. Invalidate old custody.
                env = active["envelope"]
                s["handoffs"].append(dict(envelope=dict(env), runId=active["runId"],
                                          generation=active["generation"]))
                active.update(generation=active["generation"]+1, secret=None)
                env.update(epoch=grant["epoch"],
                           fingerprint=digest([grant, epoch["prefix"][:env["end"]]]))
        return dict(epoch=grant["epoch"], status="active", goalHash=digest(grant["goal"]))

    def change(self, method, req):
        if method in ("grant", "renew", "regrant"):
            return self.authorize(req, method)
        fields(req, "")
        g = self.confirmed()
        check(g["status"] != "revoked" and (method == "revoke" or g["status"] == "active"),
              "already disabled")
        g.update(status="paused" if method == "pause" else "revoked", epoch=self.epoch+1)
        return dict(epoch=g["epoch"], status=g["status"])

    def read(self, req, epoch):
        run = epoch["active"]
        if req:
            fields(req, "view runId generation token")
            check(req["view"] == "material" and run and run["secret"]
                  and ident(req["runId"]) == run["runId"]
                  and positive(req["generation"]) == run["generation"]
                  and secrets.compare_digest(digest(ident(req["token"])), run["secret"]), "holder")
            return ds.checked_material(self, self.grant, epoch, self.validate)
        env, prefix, _ = ds.pending(self, self.grant, epoch)
        last = epoch["results"][-1] if epoch["results"] else None
        status = "pending" if env else "quiet"
        if last and last["decision"] == "stop":
            status = "stopped"
        elif not env and not epoch["reviewed"] and self.clock() >= self.grant["due"]:
            status = "due-unapproved"
        return dict(status=status, epoch=self.epoch, goal=self.grant["goal"],
                    revision=self.grant["revision"], completed=epoch["completed"],
                    discovered=len(prefix), pending=env, current=ds.public(run), last=last)

    def _revise(self, req, epoch):
        fields(req, "op fromEpoch fromRevision goal confirmation priorConfirmation due review")
        s, old = self.state_doc, self.grant
        op = ident(req["op"])
        stamp = digest(["revise", req])
        prior = s["operations"].get(op)
        if prior:
            check(prior["hash"] == stamp and prior["result"]["epoch"] == self.epoch,
                  "revision conflict")
            return prior["result"], False
        check(positive(req["fromEpoch"]) == self.epoch and
              positive(req["fromRevision"]) == old["revision"], "stale revision")
        check(not epoch["active"], "finish current run first")
        check(req["goal"]["id"] == old["goal"]["id"], "goal identity")
        check(type(req["review"]) is bool and (not req["review"] or old["review"]),
              "scope expansion")
        due = positive(req["due"])
        check(not req["review"] or due < old["expires"], "review outside grant")
        check(any(req[k] != old[k] for k in ("goal", "due", "review")), "unchanged revision")
        approval = ident(req["confirmation"])
        approvals = [approval]
        if req["priorConfirmation"] is not None:
            approvals.append(ident(req["priorConfirmation"]))
        check(len(set(approvals)) == len(approvals)
              and not set(approvals).intersection(s["confirmations"]), "confirmation replay")
        _, prefix, _ = ds.source(self, old, epoch)
        check(0 <= epoch["completed"] <= len(epoch["prefix"]), "cursor")
        # Stage in the existing transaction. The writer validates the new grant again.
        s["authority"] = dict(old, revision=old["revision"]+1, epoch=self.epoch+1,
                              goal=req["goal"], evidence=approval, due=due, review=req["review"])
        new = self.grant = ds.permission(self, self.target)
        ds.activate(s, new)
        current = s["epochs"][-1]
        current.update(completed=epoch["completed"], prefix=prefix,
                       reviewed=epoch["reviewed"] and due == old["due"])
        if req["priorConfirmation"] is not None:
            current["priorAccess"] = dict(epoch=new["epoch"], confirmation=approvals[1])
        s["confirmations"].extend(approvals)
        result = dict(epoch=new["epoch"], revision=new["revision"], goalHash=digest(new["goal"]),
                      completed=current["completed"], status="active")
        s["operations"][op] = dict(hash=stamp, result=result)
        return result, True

    @staticmethod
    def _summary(result):
        if result is None:
            return None
        view = {key: result[key] for key in ("decision", "evidence", "remaining", "next")}
        if "question" in result:
            view.update(question=result["question"], questionDecision=result["questionDecision"],
                        counter=result["counter"])
        return view

    def _recall(self, req, epoch):
        fields(req, "revision prior holder" if "holder" in req else "revision prior")
        g = self.grant
        check(positive(req["revision"]) == g["revision"] and type(req["prior"]) is bool,
              "recall scope")
        state = self.read({}, epoch)
        last = state["last"]
        visible = last and last["envelope"]["epoch"] == self.epoch
        prior = None
        if req["prior"]:
            access = epoch.get("priorAccess")
            check(access and access["epoch"] == self.epoch and
                  access["confirmation"] in self.state_doc["confirmations"], "prior not approved")
            old = self.state_doc["epochs"][-2]["results"]
            prior = dict(revision=g["revision"]-1, last=self._summary(old[-1] if old else None))
        pending = state["pending"]
        material = None
        if "holder" in req:
            fields(req["holder"], "runId generation token")
            material = self.read(dict(view="material", **req["holder"]), epoch)
        return dict(material=material, goal=g["goal"], revision=g["revision"], status=state["status"],
                    scope=dict(source=g["source"], fields=g["fields"], expires=g["expires"],
                               review=g["review"], due=g["due"], reviewed=epoch["reviewed"]),
                    last=self._summary(last) if visible else None, prior=prior,
                    completed=epoch["completed"], outstanding=state["discovered"]-epoch["completed"],
                    reason=pending["reason"] if pending else None, claimed=bool(epoch["active"]))

    def transact(self, method, req):
        s = self.state_doc
        if method in ("grant", "pause", "revoke", "renew", "regrant"):
            return self.change(method, req), True
        if method == "history":
            fields(req, "")
            e = s["epochs"][-1]
            g = self.confirmed()
            status = g["status"]
            if status == "active" and g["expires"] <= self.clock():
                status = "expired"
            return dict(status=status, epoch=self.epoch, goal=g["goal"], completed=e["completed"],
                        current=ds.public(e["active"]), last=e["results"][-1] if e["results"] else None), False
        self.grant = ds.permission(self, self.target)
        epoch = ds._Session._epoch(s, self.grant)
        self.validate()
        if method == "revise":
            return self._revise(req, epoch)
        if method == "recall":
            return self._recall(req, epoch), False
        if method == "read":
            return self.read(req, epoch), False
        if method == "append":
            fields(req, "id category")
            name = ident(req["id"])
            item = dict(category=ident(req["category"]))
            for n, fact in enumerate(s["facts"], 1):
                if fact["id"] == name:
                    check(fact["sha"] == digest(item), "fact conflict")
                    return dict(seq=n), False
            check(len(s["facts"]) < 2048, "capacity")
            s["facts"].append(dict(id=name, data=item, sha=digest(item)))
            return dict(seq=len(s["facts"])), True
        question = method == "conclude"
        check(question or method == "record", "method")
        shapes = dict(claim="envelope", resume="runId generation",
                      finish="runId generation token decision evidence remaining next")
        action = req.get("action")
        if question:
            check(action == "finish", "finish only")
            shapes["finish"] += " question counter"
            ident(req["question"])
            if req["counter"] is not None:
                ident(req["counter"])
        check(action in shapes, "action")
        fields(req, "action op revision " + shapes[action])
        check(positive(req["revision"]) == self.grant["revision"], "revision")
        if action == "claim":
            check(type(req["envelope"]) is dict and positive(req["envelope"].get("epoch"))
                  == self.epoch, "stale envelope")
        op = ident(req["op"])
        fingerprint = digest([self.grant, req])
        previous = s["operations"].get(op)
        if previous:
            check(previous["hash"] == fingerprint, "operation conflict")
            if action == "claim":
                for run in [*epoch["results"], epoch["active"]]:
                    if run and run["runId"] == previous["result"]["runId"]:
                        return ds.public(run), False
                raise ds.Denied("missing run")
            return ds.public(previous["result"]), False
        if action == "finish":
            check(epoch["active"] and epoch["active"]["secret"], "resume required")
        finish = req
        if question and req["decision"] == "stop":
            finish = dict(req, decision="continue")
        result = ds.mutate(self, self.grant, epoch, finish, self.validate)
        if question:
            # The result is the same object appended to this epoch by mutate.
            result.update(question=req["question"], questionDecision=req["decision"],
                          counter=req["counter"])
        s["operations"][op] = dict(hash=fingerprint, result=ds.public(result))
        return result, True

    def call(self, method, req):
        check(type(req) is dict and len(encode(req)) <= 8192, "size")
        self.method = method
        fresh = method == "grant"
        if fresh:
            check(self.epoch == 0, "epoch")
            # Validate before creating the private namespace.
            self.state_doc = dict(root=digest(str(self.registry)), target=self.target, rev=0,
                                  binding=self.binding, goals={}, epochs=[], operations={}, facts=[],
                                  confirmations=[], authority=None, audit=[], handoffs=[])
            result, changed = self.transact(method, req)
        transaction = initial(self) if fresh else ds.locked(self.registry, self.target)
        with transaction as (file, fd):
            self.unchanged()
            if not fresh:
                ds.private(file)
                check(file.stat().st_size <= 8_000_000, "capacity")
                doc = json.loads(file.read_bytes(), object_pairs_hook=unique)
                s = doc["state"]
                check(doc["checksum"] == digest(s) and s["target"] == self.target
                      and s["root"] == digest(str(self.registry)) and s["binding"] == self.binding,
                      "store or binding")
                check(s["authority"]["epoch"] == self.epoch, "stale epoch")
                self.state_doc = s
                result, changed = self.transact(method, req)
            validate = self.unchanged if method in ("pause", "revoke", "history") else self.validate
            if changed:
                self.state_doc["audit"].append(dict(self.turns, method=method,
                    at=self.clock(), epoch=self.confirmed()["epoch"], requestHash=digest(req),
                    grantHash=digest(self.confirmed()), op=req.get("op")))
                ds.save(file, fd, self.state_doc, validate)
            else:
                validate()
            return result


def main():
    try:
        check(len(sys.argv) == 3, "usage")
        raw = sys.stdin.buffer.read(16385)
        check(len(raw) <= 16384, "input size")
        request = json.loads(raw, object_pairs_hook=unique)
        response = Operator(sys.argv[1]).call(sys.argv[2], request)
    except Exception as error:
        print(json.dumps({"error": str(error) if isinstance(error, ds.Denied) else "unavailable"}))
        return 2
    print(json.dumps(response, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
