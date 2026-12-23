"""Optional local advisory workflow. Only a trusted host constructs Initiative.

The actor and turn come from independent native verification, never from a
relayed request. No CLI, transport, grant changes or formal task operations.
"""
import json

from . import discovery as ds
from .discovery import check, digest, encode, fields, ident
from .discovery_front import Operator


def note(value):
    check(type(value) is str and value.strip() and len(value) <= 1024, "text")
    return value


class Initiative(Operator):
    """One host-owned instance per verified actor/turn. Recreate on config change."""

    def __init__(self, config, *, actor, turn, proof):
        super().__init__(config)
        matches = [key for key in ("manager", "liaison")
                   if encode(actor) == encode(self.c[key])]
        check(len(matches) == 1, "principal")
        self.role = matches[0]
        check(ident(turn) == self.turns[self.role + "Turn"]
              and ident(proof) == self.turns["proof"], "native evidence")

    @ds.boundary
    def call(self, method, req):
        allowed = {"manager": ("reply", "feedback"), "liaison": ("decide", "review")}
        check(method in ("inbox", "fact", "reference", "view", *allowed[self.role]), "role")
        check(type(req) is dict and len(encode(req)) <= 8192, "request")
        # Keep operator actions outside the untrusted method space.
        return super().call("initiative." + method, json.loads(encode(req)))

    def _index(self, epoch):
        entries, _, _ = ds.source(self, self.grant, epoch)
        # append and its audit row commit together. Replaying an existing append
        # creates neither a fact nor a new authorization for its old contents.
        rows = [a for a in self.state_doc["audit"] if a["method"] == "append"]
        check(len(rows) == len(entries), "unproven facts")
        active = {}
        grant_hash = digest(self.grant)
        for entry, row in zip(entries, rows):
            if row["epoch"] != self.epoch:
                continue
            check(row["grantHash"] == grant_hash and entry["kind"] == "fact", "fact grant")
            ref = digest([self.scope, entry, row["requestHash"]])
            active[ref] = (entry, row["requestHash"])
        return active

    def _fact(self, ref):
        check(ident(ref) in self.refs, "unknown reference")
        item, original = self.refs[ref]
        self.validate()
        data = self.material(item["seq"])
        self.validate()
        fields(data, "category")
        value = dict(id=item["id"], category=ident(data["category"]))
        check(digest(data) == item["sha"] and digest(value) == original, "fact evidence")
        return dict(value, ref=ref)

    def _read_fact(self, book, ref):
        value = self._fact(ref)
        # Recover an earlier observation without making it new work.
        value["disposition"] = json.loads(encode(book["used"].get(ref)))
        return value

    def _inbox(self, book):
        if self.role == "liaison":
            refs = [r for r in self.refs if r not in book["used"]][:32]
            pending = [p for p, row in book["proposals"].items()
                       if row["pending"] is not None][:32]
        else:
            refs = []
            pending = [p for p, row in book["proposals"].items() if row["reply"] is None][:32]
        return dict(scope=self.scope, epoch=self.epoch, revision=self.grant["revision"],
                    goal=self.grant["goal"], refs=refs, proposals=pending,
                    status="pending" if refs or pending else "quiet")

    def _proposal(self, book, req):
        key = ident(req["proposal"])
        check(key in book["proposals"], "unknown proposal")
        row = book["proposals"][key]
        self._fact(row["ref"])
        check(key == digest([self.scope, "proposal", row["ref"]]), "proposal scope")
        return row

    def _decide(self, book, req):
        minimal = req.get("action") == "quiet" and "topic" not in req
        fields(req, "scope op ref action" if minimal else "scope op ref action topic reason next")
        ref = req["ref"]
        self._fact(ref)
        check(ref not in book["used"], "already handled")
        if minimal:
            book["used"][ref] = dict(action="quiet", ref=ref)
            return dict(book["used"][ref])
        check(req["topic"] in ("goal", "opportunity"), "topic")
        action = req["action"]
        check(action in ("quiet", "observe", "suggest"), "decision")
        entry = dict(ref=ref, action=action, topic=req["topic"], reason=note(req["reason"]),
                     next=note(req["next"]))
        book["used"][ref] = entry
        if action != "suggest":
            return dict(action=action, ref=ref)
        key = digest([self.scope, "proposal", ref])
        entry["proposal"] = key
        book["proposals"][key] = dict(entry, reply=None, pending=None, reviews=[])
        return dict(action=action, proposal=key)

    def _respond(self, book, method, req):
        row = self._proposal(book, req)
        proposal = req["proposal"]
        if method == "reply":
            fields(req, "scope op proposal decision reason")
            check(row["reply"] is None and req["decision"] in
                  ("trial", "decline", "defer", "supplement"), "reply")
            row["reply"] = dict(decision=req["decision"], reason=note(req["reason"]),
                                head=len(self.state_doc["facts"]))
            return dict(proposal=proposal, decision=req["decision"])

        check(self.grant["review"] and row["reply"] and row["reply"]["decision"] == "trial",
              "no trial review")
        if method == "feedback":
            fields(req, "scope op proposal ref outcome evidence")
            ref = req["ref"]
            self._fact(ref)
            check(row["pending"] is None and ref not in book["used"]
                  and self.refs[ref][0]["seq"] > row["reply"]["head"], "not new feedback")
            check(req["outcome"] in ("used", "not-used", "unknown"), "outcome")
            key = digest([self.scope, proposal, ref])
            row["pending"] = dict(feedback=key, ref=ref, outcome=req["outcome"],
                                  evidence=note(req["evidence"]))
            book["used"][ref] = dict(proposal=proposal, feedback=key)
            return dict(proposal=proposal, feedback=key)

        fields(req, "scope op proposal feedback conclusion reason next")
        pending = row["pending"]
        check(method == "review" and pending and ident(req["feedback"]) == pending["feedback"],
              "not pending")
        self._fact(pending["ref"])
        check(req["conclusion"] in ("continue", "adjust", "stop", "unknown"), "conclusion")
        row["reviews"].append(dict(pending, conclusion=req["conclusion"],
                                   reason=note(req["reason"]), next=note(req["next"])))
        row["pending"] = None
        return dict(proposal=proposal, feedback=req["feedback"], conclusion=req["conclusion"])

    def transact(self, method, req):
        self.grant = ds.permission(self, self.target)
        epoch = ds._Session._epoch(self.state_doc, self.grant)
        self.validate()
        check(self.grant["source"] == "category" and epoch["epoch"] == self.epoch
              and not (epoch["results"] and epoch["results"][-1]["decision"] == "stop"), "disabled")
        self.scope = digest([self.binding, self.grant])
        self.refs = self._index(epoch)
        ledger = self.state_doc.setdefault("initiatives", {"books": {}, "ops": {}})
        book = ledger["books"].setdefault(self.scope, {"used": {}, "proposals": {}})
        name = method.removeprefix("initiative.")
        if name == "inbox":
            fields(req, "")
            return self._inbox(book), False
        check(req.get("scope") == self.scope, "stale scope")
        if name == "reference":
            fields(req, "scope id")
            name_id = ident(req["id"])
            matches = [ref for ref, (e, _) in self.refs.items() if e["id"] == name_id]
            check(len(matches) == 1, "unknown reference")
            return self._read_fact(book, matches[0]), False
        if name == "fact":
            fields(req, "scope ref")
            return self._read_fact(book, req["ref"]), False
        if name == "view":
            fields(req, "scope proposal")
            row = self._proposal(book, req)
            for item in row["reviews"] + ([row["pending"]] if row["pending"] else []):
                self._fact(item["ref"])
            return json.loads(encode(row)), False

        op = ident(req["op"])
        fingerprint = digest([self.role, method, req])
        previous = ledger["ops"].get(op)
        if previous:
            check(previous["hash"] == fingerprint, "operation conflict")
            if "ref" in req:
                self._fact(req["ref"])
            if "proposal" in req:
                self._proposal(book, req)
            # Only public identifiers and outcome codes, never cached material.
            return dict(previous["result"]), False
        check(len(ledger["ops"]) < 4096, "capacity")
        result = (self._decide(book, req) if name == "decide"
                  else self._respond(book, name, req))
        ledger["ops"][op] = dict(hash=fingerprint, result=dict(result))
        return result, True
