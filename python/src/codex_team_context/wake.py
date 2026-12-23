"""Opt-in, single-use foreground bridge for a trusted local event adapter.

No scheduler, transport, MCP tool or ambient registration. The adapter owns
operator files, native observations and the sole send edge.
"""
import json
import os
import time
import secrets

from . import discovery as ds, research_front as research
from .discovery import check, digest, encode, fields, ident, positive
from .discovery_front import Operator, canonical, pin, unique


def private(path, size):
    ds.private(path)
    check(path.stat().st_size <= size, "size")
    return json.loads(path.read_bytes(), object_pairs_hook=unique)


def load(path):
    doc = private(path, 8_000_000)
    check(digest(doc["state"]) == doc["checksum"], "checksum")
    return doc["state"]


def now():
    return time.time_ns() // 1_000_000


def principal(host, role):
    actor = host.c[role]
    check(actor["hostId"] == "local" and actor["threadId"] == os.environ.get("CODEX_THREAD_ID"),
          "wrong local session")


def validate_submission(q, record):
    refs = {row["ref"] for row in record["payload"]["records"]}
    check(q.get("runId") == record["claim"]["runId"], "wrong run")
    common = "runId verdict reason next refs"
    if q.get("verdict") == "skip":
        fields(q, common)
        research.text(q["reason"])
        research.text(q["next"])
        cited = q["refs"]
        check(type(cited) is list and cited and len(set(cited)) == len(cited)
              and set(cited) <= refs, "references")
        return
    fields(q, common + " plan groupRule valueRule rows")
    research.text(q["groupRule"])
    research.text(q["valueRule"])
    research.plan_valid(q["plan"])
    selected = research.rows_valid(q["rows"])
    check(selected <= refs, "unfrozen reference")
    research.decision_valid(dict(attempt=q["runId"], **{k: q[k] for k in
                            ("verdict", "reason", "next", "refs")}), selected)


def verify_payload(payload):
    fields(payload, "legend records")
    check(len(encode(payload)) <= 131072 and type(payload["records"]) is list
          and 1 <= len(payload["records"]) <= 128, "payload bounds")
    check(type(payload["legend"]) is dict and payload["legend"], "legend")
    for key, description in payload["legend"].items():
        ident(key)
        research.text(description)
    refs = set()
    for row in payload["records"]:
        check(type(row) is dict and set(row) == {"ref", *payload["legend"]}, "numeric schema")
        check(ident(row["ref"]) not in refs, "duplicate record")
        refs.add(row["ref"])
        check(all(v is None or type(v) in (float, int) for k, v in row.items() if k != "ref"),
              "numeric fields only")


class Wake:
    """Construct only under a trusted operator. No caller-supplied targets or commands."""

    def __init__(self, config, permit):
        self.config = canonical(str(config))
        self.permit = canonical(str(permit))
        self.pins = [pin(p) for p in (self.config, self.permit)]
        self.spec = s = private(self.permit, 16384)
        fields(s, "eventId approval source expires goal revision epoch teamId configHash messageHash")
        for key in ("eventId", "approval", "source", "teamId"):
            ident(s[key])
        check(s["goal"] == "G1-P01" and positive(s["revision"]) == 1, "goal")
        positive(s["epoch"])
        positive(s["expires"])
        check(s["configHash"] == digest(private(self.config, 16384)), "configuration")
        check(type(s["messageHash"]) is str and len(s["messageHash"]) == 64, "message")
        self.key = digest(s)

    def _transaction(self, method, request, turn=None, expected=None):
        check(type(request) is dict and len(encode(request)) <= 160000, "input")
        host = Operator(str(self.config))
        role = "liaison" if method in ("claim", "submit") else "manager"
        principal(host, role)
        spec = self.spec
        check(all(host.c[k]["hostId"] == "local" for k in ("manager", "liaison"))
              and host.c["teamId"] == spec["teamId"] and host.epoch == spec["epoch"], "binding")
        with ds.locked(host.registry, host.target) as (control, fd):
            original = pin(control)
            s = load(control)
            check(s["root"] == digest(str(host.registry)) and s["target"] == host.target
                  and s["binding"] == host.binding and s["authority"]["epoch"] == host.epoch, "control")
            host.state_doc = s
            host.grant = g = ds.permission(host, host.target)
            check(g["source"] == "category" and g["goal"]["id"] == spec["goal"] and g["revision"] == spec["revision"]
                  and spec["expires"] <= g["expires"], "scope")
            current = ds._Session._epoch(s, g)
            check(not current["results"] or current["results"][-1]["decision"] != "stop", "stopped")
            path = control.with_name("wake-v1.json")
            stamp = pin(path) if os.path.lexists(path) else None

            def guard():
                principal(host, role)
                host.validate()
                check(host.clock() < spec["expires"], "expired")
                check(pin(control) == original and self.pins == [pin(p) for p in (self.config, self.permit)]
                      and stamp == (pin(path) if os.path.lexists(path) else None), "changed")

            guard()
            state = load(path) if stamp else dict(owner=host.binding, entries={})
            check(state["owner"] == host.binding, "owner")
            entries = state["entries"]
            event = spec["eventId"]
            r = entries.get(event)
            if r is None:
                check(method == "arm" and len(entries) < 32 and
                      all(x["permit"]["epoch"] != host.epoch for x in entries.values()), "not armed or spent")
                entries[event] = r = dict(permit=spec, target=host.target, grant=digest(g),
                                          armedAt=now(), origin=host.turns, audit=[])
            check(digest(r["permit"]) == self.key and r["grant"] == digest(g)
                  and r["target"] == host.target, "event conflict")
            if expected is not None:
                check(expected == {"event": {"eventId": event, "payloadHash": r["payloadHash"]},
                                   "attempt": r["intent"]["attempt"]}, "intent mismatch")
            previous = digest(r) if r["audit"] else None
            result = self._advance(r, method, request, turn)
            if previous != digest(r):
                r["audit"].append(dict(method=method, at=now(), requestHash=digest(request), role=role))
                ds.save(path, fd, state, guard)
            else:
                guard()
            return result

    def _advance(self, r, method, q, turn):
        event = self.spec["eventId"]
        if method in ("arm", "status"):
            fields(q, "")
            return r
        if method == "event":
            verify_payload(q)
            if "payload" not in r:
                r.update(payload=q, payloadHash=digest(q), generatedAt=now())
            check(r["payloadHash"] == digest(q), "event conflict")
            return dict(eventId=event, payloadHash=r["payloadHash"])
        check("payload" in r and digest(r["payload"]) == r["payloadHash"], "no event")
        if method == "intent":
            fields(q, "messageHash idleTurn")
            check(q["idleTurn"] == r["origin"]["liaisonTurn"]
                  and q["messageHash"] == self.spec["messageHash"], "delivery scope")
            if "intent" in r:
                return dict(sendNow=False, attempt=r["intent"]["attempt"])
            attempt = digest([self.key, r["target"], r["payloadHash"]])
            r["intent"] = dict(attempt=attempt, at=now(), **q)
            return dict(sendNow=True, attempt=attempt)
        check("intent" in r, "no intent")
        attempt = r["intent"]["attempt"]
        if method == "return":
            fields(q, "attempt outcome evidence")
            check(q["attempt"] == attempt and q["outcome"] in ("cli-zero", "unknown"), "transport")
            ident(q["evidence"])
            check(r.setdefault("transport", q) == q, "transport conflict")
            return q
        if method in ("claim", "submit"):
            check(ident(turn) != r["intent"]["idleTurn"], "prior turn")
            if method == "claim":
                fields(q, "")
                if "claim" not in r:
                    r["claim"] = dict(turn=turn, runId=secrets.token_hex(16), at=now(), attempt=attempt)
                check(r["claim"]["turn"] == turn, "late holder")
                return dict(eventId=event, runId=r["claim"]["runId"], payloadHash=r["payloadHash"],
                            **r["payload"])
            check("claim" in r and r["claim"]["turn"] == turn, "late holder")
            validate_submission(q, r)
            if "submission" not in r:
                r.update(submission=q, submittedAt=now())
            check(digest(r["submission"]) == digest(q), "submission conflict")
            return dict(eventId=event, runId=q["runId"], submissionHash=digest(q),
                        status="pending-native-verification")
        check("submission" in r, "no consumption")
        if method == "confirm":
            fields(q, "turn proof submissionHash")
            check(q["turn"] == r["claim"]["turn"] and q["submissionHash"] == digest(r["submission"]),
                  "wrong receipt")
            ident(q["proof"])
            check(r.setdefault("confirmation", q) == q, "confirmation conflict")
            return q
        check("confirmation" in r and r["submission"]["verdict"] != "skip", "unconfirmed or skipped")
        if method == "project":
            fields(q, "approval")
            ident(q["approval"])
            package = dict(teamId=self.spec["teamId"], goalId=self.spec["goal"], revision=1,
                           epoch=self.spec["epoch"], approval=q["approval"], expires=self.spec["expires"],
                           study="wake-"+attempt[:32], rows=r["submission"]["rows"])
            check(r.setdefault("packageHash", digest(package)) == digest(package), "package conflict")
            return package
        if method == "link":
            fields(q, "packageHash study attempt proposalId")
            check(q["packageHash"] == r["packageHash"], "wrong package")
            identity = {k: q[k] for k in ("packageHash", "study", "attempt")}
            check(r.setdefault("studyLink", identity) == identity, "study conflict")
            if q["proposalId"]:
                check(r.setdefault("proposalId", q["proposalId"]) == q["proposalId"], "proposal conflict")
            return q
        raise ds.Denied("method")

    def operator(self, method, request=None):
        check(method in ("arm", "event", "intent", "status", "return", "confirm", "project"), "method")
        return self._transaction(method, {} if request is None else request)

    def consume(self, method, request, turn, expected=None):
        check(method in ("claim", "submit"), "consumer")
        return self._transaction(method, request, turn, expected)

    def link(self, package, proposal=False):
        from . import proposal_front
        r = self.operator("status")
        check("confirmation" in r and "packageHash" in r, "unconfirmed")
        source = canonical(str(package))
        stamp = pin(source)
        package_hash = digest(private(source, 65536))
        check(package_hash == r["packageHash"], "package")
        record = research.run(str(self.config), str(source), "read", {})
        decision = r["submission"]
        check(record["planHash"] == digest(decision["plan"]) and record["decision"] and
              all(record["decision"][k] == decision[k] for k in ("verdict", "refs", "reason", "next")),
              "decision mismatch")
        result = proposal_front.run(str(self.config), str(source), "read", {})
        pid = None
        if proposal:
            check(result["status"] != "absent" and result["attempt"] == record["attempt"], "proposal")
            pid = result["proposalId"]
        check(pin(source) == stamp, "package changed")
        return self._transaction("link", dict(packageHash=package_hash, study=record["binding"]["study"],
                                              attempt=record["attempt"], proposalId=pid))
