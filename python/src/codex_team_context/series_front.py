"""Manager-operated rule review. Only the private proposal ledger is updated."""
import json
import os
import re
import sys

from . import discovery as ds, proposal_front as pf
from .discovery import check, digest, encode, fields, ident, positive
from .discovery_front import Operator, canonical, pin, unique
from .research_front import text

EVENTS = ("series01", "series02", "series03")


def answers(values, rows):
    check(type(values) is dict and values.keys() == rows.keys()
          and all(type(x) is int for x in values.values()), "expected values")
    return sorted(i for i, value in values.items() if rows[i] != value)


def freeze(batch, reply):
    fields(batch, "event rules records")
    fields(reply, "event expected faults hypothesis falsifier comparison proposal verification")
    check(batch["event"] in EVENTS and batch["event"] == reply["event"], "event")
    check(type(batch["rules"]) is str and batch["rules"].strip() and len(batch["rules"]) <= 8192)
    check(type(batch["records"]) is list and batch["records"], "records")
    rows = {}
    for row in batch["records"]:
        fields(row, "id kind facts output")
        i = row["id"]
        check(type(i) is str and re.fullmatch("[A-Za-z0-9]{1,64}", i) and i not in rows, "id")
        text(row["kind"])
        check(type(row["facts"]) is list and all(type(n) is int for n in row["facts"])
              and type(row["output"]) is int, "facts")
        rows[i] = row["output"]
    for k in ("hypothesis", "falsifier", "comparison", "proposal", "verification"):
        text(reply[k])
    faults = reply["faults"]
    check(type(faults) is list and all(type(x) is str for x in faults)
          and sorted(faults) == answers(reply["expected"], rows), "fault set")
    return dict(batch=batch, reply=reply, original=rows, frozen=digest([batch, reply]))


def authority(h, control, plan):
    state = pf.load(control)
    check(state["target"] == h.target and state["binding"] == h.binding
          and state["root"] == digest(str(h.registry)) and state["authority"]["epoch"] == h.epoch,
          "wrong control")
    h.state_doc = state
    h.grant = g = ds.permission(h, h.target)
    ep = ds._Session._epoch(state, g)
    check(not ep["results"] or ep["results"][-1]["decision"] != "stop", "stopped")
    fields(plan, "teamId goalId revision epoch confirmation expires roundId workerId operationId scope")
    check(plan["teamId"] == h.target[1] and plan["goalId"] == g["goal"]["id"]
          and positive(plan["revision"]) == g["revision"] and positive(plan["epoch"]) == h.epoch
          and plan["confirmation"] == g["evidence"] and positive(plan["expires"]) <= g["expires"],
          "authority mismatch")
    for name in ("roundId", "workerId", "operationId"):
        ident(plan[name])
    text(plan["scope"])
    team = h.store._team(h.store._validated(h.store._store.read()), h.target[1])
    w = h.store._member(team, plan["workerId"])
    check(w["role"] == "Worker" and w["lifecycle"] == "active", "worker")
    b = w["binding"]
    member = next(m for m in json.loads(h.state.read_bytes())["members"] if m["id"] == w["id"])
    check(member["role"] == "Worker" and member["lifecycle"] == "active"
          and member["binding"] == dict(status="bound", hostId=b["hostId"], threadId=b["threadId"]),
          "state worker binding")
    cap = h.store.read(b["hostId"], b["threadId"])
    check(cap and cap["status"] == "active" and cap["team"]["id"] == h.target[1] and cap["member"]["memberId"] == w["id"]
          and cap["onboarding"]["status"] == "ready" and cap["executionIntegration"] == "connected",
          "worker not ready")
    return digest([h.binding, g, plan, b])


def formal(h, ledger, series, method, q, receipt):
    plan, batches = series["plan"], series["batches"]
    bad = [k for k in EVENTS if batches[k]["actualFaults"]]
    study = "rules-" + series["binding"]
    scope = plan["scope"]
    package = {k: plan[k] for k in ("operationId", "roundId", "workerId", "scope")}
    p = dict(plan, study=study)
    r = dict(attempt=digest([series["binding"], batches]), batches=batches)
    record = series.get("proposalId")
    if method == "decide":
        fields(q, "op choice reason next")
        check(not record and q["choice"] in ("accept", "reject", "no-action"), "decision")
        check((q["choice"] == "no-action") == (not bad), "normal batches require no-action")
        if not bad:
            text(q["reason"])
            text(q["next"])
            series["status"] = "no-action"
            return
        # The exact original proposals and counterexamples are committed by studyHash.
        pre = dict(op="rules-"+digest([r["attempt"], "proposal"]), attempt=r["attempt"],
                   version=1, title="Anonymous rules audit", change="\n".join(k + " " + batches[k]["reply"]["proposal"][:150] for k in bad),
                   scope=scope, criteria="Verify each cited batch against its frozen reference",
                   risk="Review disagreements before adoption", refs=bad)
        proposal, _ = pf.advance(h, ledger, p, r, set(EVENTS), "propose", pre, None)
        record = series["proposalId"] = proposal["proposalId"]
        q = dict(q, proposalId=record, version=1, expected=1,
                 packages=[package] if q["choice"] == "accept" else [])
    else:
        check(record and method in ("sync", "integrate", "feedback", "revisit"), "method")
        check(q["proposalId"] == record, "different proposal")
        proposal = ledger["proposals"][record]
        check(proposal["packages"] == [package], "not approved for dispatch")
        if method != "sync":
            actual = pf.inspect(h, [package], proposal["anchor"])
            check(actual["tasks"] == proposal["tasks"] and actual["tasks"][0]["status"] == "approved",
                  "approval required")
    proposal, changed = pf.advance(h, ledger, p, r, set(EVENTS), method, q, receipt)
    check(changed, "unexpected replay")
    if proposal["status"] == "approved":
        t = proposal["tasks"][0]
        check(t["attempts"] and any(x["outcome"] == "delivered" and x["attemptId"] == t["attempts"][-1]
                                    for x in t["delivery"])
              and all(x["outcome"] != "conflict" for x in t["delivery"]), "delivery unresolved")
    series["status"] = proposal["status"]


def advance(h, ledger, plan, binding, method, q, data):
    key = digest([h.target, h.epoch, plan["roundId"]])
    series = ledger.setdefault("ruleSeries", {}).get(key)
    if series is None:
        check(method == "lock", "lock first")
        series = dict(binding=binding, plan=plan, batches={}, status="collecting", history=[])
        ledger["ruleSeries"][key] = series
    check(series["binding"] == binding and series["plan"] == plan, "plan drift")
    batches = series["batches"]
    if method == "read":
        fields(q, "")
        return series, False
    op = ident(q["op"])
    signature = digest([binding, method, q, data])
    prior = ledger.setdefault("ruleOperations", {})
    if op in prior:
        check(prior[op] == signature, "operation conflict")
        return series, False
    check(op not in ledger["operations"], "operation already used")
    status = series["status"]
    if method == "lock":
        fields(q, "op")
        batch, reply = data
        frozen = freeze(batch, reply)
        check(status == "collecting" and batch["event"] not in batches, "already locked")
        batches[batch["event"]] = dict(frozen, proof=h.turns)
        if len(batches) == len(EVENTS):
            series["status"] = "locked"
    elif method == "reveal":
        fields(q, "op")
        truth = data[0]
        fields(truth, "event frozen expected evidence")
        k = truth["event"]
        check(status == "locked" and k in batches, "lock all before reveal")
        b = batches[k]
        check("truth" not in b and truth["frozen"] == b["frozen"], "wrong commitment")
        ident(truth["evidence"])
        faults = answers(truth["expected"], b["original"])
        b.update(truth=truth, actualFaults=faults, mismatches=answers(truth["expected"], b["reply"]["expected"]),
                 disposition="review" if faults else "no-action")
        if all("truth" in x for x in batches.values()):
            series["status"] = "ready"
    else:
        if method == "decide":
            check(status == "ready", "not ready")
        formal(h, ledger, series, method, q, data[0] if data else None)
    prior[op] = signature
    ledger["operations"].setdefault(op, signature)
    series["history"].append(dict(method=method, request=q, signature=signature, proof=h.turns,
                                  at=h.clock(), status=series["status"]))
    return series, True


def run(config, plan_path, method, q, *files):
    check(type(q) is dict and len(encode(q)) <= 32768, "request")
    check(len(files) == {"lock": 2, "reveal": 1, "feedback": 1}.get(method, 0), "inputs")
    h = Operator(config)
    plan_path = canonical(plan_path)
    inputs = [canonical(f) for f in files]
    with ds.locked(h.registry, h.target) as (control, fd):
        path = control.with_name("proposals-v1.json")
        existed = os.path.lexists(path)
        stamps = {p: pin(p) for p in [control, plan_path, pf.INSPECT, *inputs] + ([path] if existed else [])}
        plan = pf.private_json(plan_path, 8192)
        binding = authority(h, control, plan)

        def verify():
            h.validate()
            check(h.clock() < plan["expires"] and os.path.lexists(path) == existed
                  and all(pin(p) == v for p, v in stamps.items()), "expired or changed")

        verify()
        ledger = pf.load(path) if existed else dict(owner=h.binding, operations={}, proposals={})
        check(ledger["owner"] == h.binding, "wrong owner")
        if method == "reveal":
            prior = ledger.get("ruleSeries", {}).get(digest([h.target, h.epoch, plan["roundId"]]))
            check(prior and prior["binding"] == binding and prior["status"] != "collecting", "premature reveal")
        series, changed = advance(h, ledger, plan, binding, method, q,
                                  [pf.private_json(f, 131072) for f in inputs])
        if changed:
            ds.save(path, fd, ledger, verify)
        else:
            verify()
        return dict(series=series, proposal=ledger["proposals"].get(series.get("proposalId")))


if __name__ == "__main__":
    try:
        raw = sys.stdin.buffer.read(32769)
        check(len(raw) <= 32768)
        result = run(*sys.argv[1:4], json.loads(raw, object_pairs_hook=unique), *sys.argv[4:])
    except Exception as exc:
        print(json.dumps(dict(error=str(exc) if isinstance(exc, ds.Denied) else "unavailable")))
        sys.exit(2)
    print(json.dumps(result, ensure_ascii=False))
