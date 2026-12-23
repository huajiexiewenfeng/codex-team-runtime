"""Explicit isolated-domain B2 controller. There is no native dispatch method."""
import json
import os
import sys

from . import discovery as ds, research_capacity as capacity, research_front
from .discovery import check, digest, fields, ident, positive
from .discovery_front import Operator, canonical, pin, unique
from .research_box import BUILD, checker


def read_file(file):
    ds.private(file)
    check(file.stat().st_size <= 8_000_000, "size")
    return json.loads(file.read_bytes(), object_pairs_hook=unique)


def document(file):
    data = read_file(file)
    check(digest(data["state"]) == data["checksum"], "checksum")
    return data["state"]


def active(seat):
    return seat and seat["phase"] != "retired"


class Local:
    """One command per instance. Paths and confirmations belong to the operator."""

    def __init__(self, config, package, approval):
        self.host = h = Operator(config)
        self.pool = capacity.load(h)
        self.seat = self.pool.research
        self.home = self.pool.store.path
        self.pool_stamp = pin(self.home)
        second = capacity.load(h)
        check(second.view() == self.pool.view() and second.research == self.seat, "pool changed")
        self.control = h.registry.with_name(h.registry.name + ".discovery") / digest(h.target[:2]) / "control.json"
        ds.private(self.control.parent, True)
        self.db = self.control.with_name("b2.json")
        self.approval = canonical(approval)
        self.stamps = {p: pin(p) for p in (self.control, self.approval)}
        p = self.spec = read_file(self.approval)
        fields(p, "approval epoch studyAttempt expires businessFloor units")
        ident(p["approval"])
        ident(p["studyAttempt"])
        for k in ("epoch", "expires", "businessFloor", "units"):
            positive(p[k])
        check(p["units"] <= 129, "budget")
        # A normal roster revision invalidates new study access (research_front),
        # but the same authenticated pair can still reconcile a prior receipt.
        self.owner = digest([h.target, str(h.registry), str(h.state), h.c["runtimeRoot"],
                             h.c["node"], self.pool.team["runtime"]])
        self.binding = digest([self.owner, p, BUILD])
        self.package = package
        self.config = config

    def unchanged(self):
        self.host.unchanged()
        for file, version in self.stamps.items():
            check(canonical(str(file)) == file and pin(file) == version, "changed")

    def authorize(self):
        h, p = self.host, self.spec
        check(p["epoch"] == h.epoch and h.clock() < p["expires"], "expired")
        package = canonical(self.package)
        self.stamps[package] = pin(package)
        self.stamps[self.control.with_name("research-v1.json")] = pin(
            self.control.with_name("research-v1.json"))
        r = research_front.run(self.config, self.package, "read", {})
        data = read_file(package)
        check(p["expires"] <= data["expires"] and r["decision"] and r["result"]
              and r["attempt"] == p["studyAttempt"] and r["binding"]["packageHash"] == digest(data)
              and r["decision"]["attempt"] == r["attempt"] and r["inputHash"] == digest(data["rows"])
              and r["planHash"] == digest(r["plan"]), "need frozen B1")
        self.plan, self.rows = r["plan"], data["rows"]
        self.cost = 1 + sum(row["value"] is not None for row in self.rows)
        check(self.cost <= p["units"], "budget")
        self.validate()

    def validate(self):
        self.unchanged()
        check(self.host.clock() < self.spec["expires"], "expired")

    def account(self):
        state = document(self.db)
        check(state["owner"] == self.owner and state["used"] <= 516, "account")
        return state

    def locked(self):
        return ds.locked(self.host.registry, self.host.target)

    def member(self):
        check(active(self.seat) and self.seat["binding"] == self.binding, "seat")
        return [self.seat["identity"], self.seat["generation"]]

    def supply(self, method, req):
        fields(req, "op revision")
        if method in ("held", "ready"):
            self.authorize()
            with checker() as (proof, _):
                check(proof["build"] == BUILD)
            with self.locked() as (_, fd):
                if os.path.lexists(self.db):
                    self.account()
                else:
                    check(not self.seat and method == "held", "missing account")
                    ds.save(self.db, fd, dict(owner=self.owner, used=0, jobs={}), self.validate)
            validate = self.validate
        else:
            self.unchanged()
            if method == "retired":
                check(self.seat and self.seat["phase"] in ("draining", "retired"), "drain first")
                with self.locked():
                    self.drained(self.account())
            validate = self.unchanged
        return capacity.transition(self.host, method, req["op"], req["revision"], self.binding,
                                   self.spec["businessFloor"], self.spec["approval"], validate)

    @staticmethod
    def drained(state):
        check(all(j["released"] for j in state["jobs"].values()), "unresolved job")

    def job(self, state, req):
        j = state["jobs"].get(self.spec["studyAttempt"])
        check(j and j["attempt"] == req["attempt"] and j["member"] == self.member()
              and j["binding"] == self.binding, "wrong attempt")
        return j

    def live(self):
        self.validate()
        self.member()
        # A drain changes the pool snapshot. No new work may pass an old generation.
        check(pin(self.home) == self.pool_stamp and self.seat["phase"] == "ready", "draining")

    def reserve(self, req):
        fields(req, "")
        key = self.spec["studyAttempt"]
        with self.locked() as (_, fd):
            state = self.account()
            self.live()
            if key in state["jobs"]:
                j = state["jobs"][key]
                check(j["binding"] == self.binding and j["member"] == self.member(), "conflict")
                return j
            self.drained(state)
            check(len(state["jobs"]) < 64 and state["used"] + self.cost <= 516, "cumulative limit")
            check(not any(j["approval"] == self.spec["approval"] for j in state["jobs"].values()),
                  "spent approval")
            j = dict(phase="reserved", approval=self.spec["approval"], binding=self.binding,
                     member=self.member(), epoch=self.spec["epoch"], cost=self.cost, released=False,
                     attempt=digest([key, self.binding, self.member()]), studyAttempt=key,
                     inputHash=digest(self.rows), planHash=digest(self.plan), turns=self.host.turns)
            state["jobs"][key] = j
            ds.save(self.db, fd, state, self.live)
            return j

    def prepare(self, req, launch=False):
        with self.locked() as (_, fd):
            state = self.account()
            j = self.job(state, req)
            self.live()
            check(j["inputHash"] == digest(self.rows) and j["planHash"] == digest(self.plan)
                  and j["cost"] == self.cost and state["used"] + self.cost <= 516, "scope")
            envelope = digest([j["attempt"], self.binding, j["inputHash"], j["planHash"], BUILD])
            if launch:
                check(j["phase"] == "send_intent" and j["envelope"] == envelope, "no resend")
                j.update(phase="unknown", started=self.host.clock())
            elif j["phase"] == "reserved":
                j.update(phase="send_intent", envelope=envelope)
            else:
                return j
            ds.save(self.db, fd, state, self.live)
            return j

    def launch(self, req):
        with checker() as (guard, execute):
            j = self.prepare(req, True)
            # All execution is outside both locks. From here until receipt, uncertainty holds capacity.
            self.live()
            output = execute(self.plan, self.rows)
            check(output["proof"] == guard and output["units"] == self.cost, "receipt")
            expected = research_front.binary(self.plan, self.rows)["B1"]["signal"]
            check(output["signal"] == expected, "disputed signal")
            for i, row in enumerate(self.rows):
                if row["value"] is not None:
                    sample = self.rows[:i] + self.rows[i+1:]
                    value = research_front.binary(self.plan, sample)["B1"]["signal"] if sample else "unknown"
                    check(output["removed"][row["ref"]] == value, "disputed sensitivity")
            receipt = dict(attempt=j["attempt"], envelope=j["envelope"], member=j["member"],
                           output=output, ended=self.host.clock())
        with self.locked() as (_, fd):
            state = self.account()
            current = self.job(state, req)
            check(current["phase"] == "unknown", "not running")
            path = self.db.with_name("output-" + j["attempt"] + ".json")
            check(not os.path.lexists(path), "duplicate artifact")
            # Single commit point. Keep private material out of status and collect.
            state.setdefault("receipts", {})[j["attempt"]] = receipt
            current.update(phase="received", expected=digest(receipt))
            ds.save(self.db, fd, state, lambda: None)
            ds.save(path, fd, receipt, lambda: None)
            return dict(attempt=j["attempt"], digest=digest(receipt), phase="received")

    def reconcile(self, req, cancel):
        with self.locked() as (_, fd):
            state = self.account()
            j = self.job(state, req)
            if j["released"]:
                return j
            if cancel:
                check(j["phase"] in ("reserved", "send_intent"), "possible execution")
                j.update(phase="fenced", usage=0, released=True)
            else:
                check(j["phase"] in ("unknown", "received"), "not started")
                path = self.db.with_name("output-" + j["attempt"] + ".json")
                if j["phase"] == "unknown":
                    check(not os.path.lexists(path), "orphan output")
                    return j
                receipt = state.get("receipts", {}).get(j["attempt"])
                check(receipt and j["expected"] == digest(receipt), "receipt mismatch")
                if os.path.lexists(path):
                    check(digest(document(path)) == j["expected"], "output mismatch")
                out = receipt["output"]
                check(receipt["attempt"] == j["attempt"] and receipt["envelope"] == j["envelope"]
                      and receipt["member"] == j["member"] and receipt["ended"] >= j["started"]
                      and out["proof"]["build"] == BUILD and out["exitCode"] == 0
                      and type(out["units"]) is int and out["units"] == j["cost"], "disputed")
                if not os.path.lexists(path):
                    ds.save(path, fd, receipt, self.unchanged)
                state["used"] += j["cost"]
                j.update(phase="settled", usage=j["cost"], artifact=digest(receipt), released=True)
            ds.save(self.db, fd, state, self.unchanged)
            return j

    def call(self, method, req):
        if method in ("held", "ready", "draining", "retired"):
            return self.supply(method, req)
        if method == "pool":
            fields(req, "")
            return self.pool.view()
        if method == "reserve":
            self.authorize()
            return self.reserve(req)
        fields(req, "attempt")
        if method in ("cancel", "collect"):
            return self.reconcile(req, method == "cancel")
        if method == "status":
            self.unchanged()
            with self.locked():
                return self.job(self.account(), req)
        check(method in ("intent", "execute", "output"), "no native dispatch")
        self.authorize()
        if method == "intent":
            return self.prepare(req)
        if method == "execute":
            return self.launch(req)
        with self.locked():
            j = self.job(self.account(), req)
            check(j["phase"] == "settled", "not settled")
            receipt = document(self.db.with_name("output-" + j["attempt"] + ".json"))
            check(j["artifact"] == digest(receipt), "changed output")
            self.validate()
            return receipt


def main():
    try:
        check(len(sys.argv) == 5, "usage")
        raw = sys.stdin.buffer.read(8193)
        check(len(raw) <= 8192)
        response = Local(*sys.argv[1:4]).call(sys.argv[4], json.loads(raw, object_pairs_hook=unique))
    except Exception as error:
        print(json.dumps({"error": str(error) if isinstance(error, ds.Denied) else "unavailable"}))
        return 2
    print(json.dumps(response, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
