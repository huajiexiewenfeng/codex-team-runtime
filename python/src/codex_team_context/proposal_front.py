"""Operator-only proposal ledger. No business mutations, messages or scheduler."""
import json
import os
from pathlib import Path
import subprocess
import sys

from . import discovery as ds, research_front as study
from .discovery import check, digest, encode, fields, ident, positive
from .discovery_front import Operator, canonical, pin, unique

INSPECT = Path(__file__).resolve().parents[3] / "examples/proposal_inspect.mjs"


def private_json(path, limit=8_000_000):
    ds.private(path)
    check(path.stat().st_size <= limit, "size")
    return json.loads(path.read_bytes(), object_pairs_hook=unique)


def load(path):
    doc = private_json(path)
    check(digest(doc["state"]) == doc["checksum"], "checksum")
    return doc["state"]


def research(host, control, package):
    """Check the same authority, input and decided P0.2 study under one directory lock."""
    s = load(control)
    check(s["target"] == host.target and s["binding"] == host.binding
          and s["root"] == digest(str(host.registry))
          and s["authority"]["epoch"] == host.epoch, "control")
    host.state_doc = s
    host.grant = g = ds.permission(host, host.target)
    epoch = ds._Session._epoch(s, g)
    check(not epoch["results"] or epoch["results"][-1]["decision"] != "stop", "stopped")
    host.validate()
    p = private_json(package, 65536)
    fields(p, "teamId goalId revision epoch approval expires study rows")
    check(p["teamId"] == host.target[1] and p["goalId"] == g["goal"]["id"]
          and positive(p["revision"]) == g["revision"] and positive(p["epoch"]) == host.epoch
          and host.clock() < positive(p["expires"]) <= g["expires"], "scope or expiry")
    refs = study.rows_valid(p["rows"])
    binding = dict(epoch=host.epoch, grantHash=digest(g), goalHash=digest(g["goal"]),
                   revision=g["revision"], goalId=g["goal"]["id"], study=ident(p["study"]),
                   packageHash=digest(p), approval=ident(p["approval"]), teamHash=digest(host.target))
    saved = load(control.with_name("research-v1.json"))
    check(saved["owner"] == host.binding, "research owner")
    r, _ = study.advance(saved["records"], p, binding, host.turns, "read", {})
    check(r["decision"] and r["result"] and r["decided"], "undecided")
    attempt = digest([binding, r["plan"]])
    check(r["attempt"] == r["decision"]["attempt"] == r["result"]["attempt"] == attempt
          and r["planHash"] == r["result"]["planHash"] == digest(r["plan"])
          and r["inputHash"] == r["result"]["inputHash"] == digest(p["rows"]), "study changed")
    study.decision_valid(r["decision"], refs)
    calc = study.binary(r["plan"], p["rows"])
    check(all(encode(calc[k]) == encode(r["result"][k]) for k in ("B0", "B1", "B2")), "result")
    return p, r, refs


def inspect(host, packages, anchor):
    request = dict(path=str(host.state), teamId=host.c["teamId"], manager=host.c["manager"],
                   packages=packages, anchor=anchor)
    proc = subprocess.run([host.c["node"], str(INSPECT)], input=encode(request),
                          capture_output=True, timeout=15, check=False)
    check(proc.returncode == 0 and len(proc.stdout) < 2_000_000, "formal evidence mismatch")
    host.unchanged()
    return json.loads(proc.stdout)


def reserve(host, ledger, proposal, packages):
    check(type(packages) is list and 1 <= len(packages) <= 16, "packages")
    used = {item["operationId"] for prev in ledger["proposals"].values() for item in prev["packages"]}
    registry = host.store._validated(host.store._store.read())
    team = host.store._team(registry, host.c["teamId"])
    for item in packages:
        fields(item, "operationId roundId workerId scope")
        operation = ident(item["operationId"])
        check(operation not in used, "reserved operation")
        used.add(operation)
        ident(item["roundId"])
        worker = host.store._member(team, ident(item["workerId"]))
        check(worker["role"] == "Worker" and worker["lifecycle"] == "active", "worker")
        study.text(item["scope"])
    result = inspect(host, packages, None)
    check(all(t["status"] == "unmapped" for t in result["tasks"]), "preexisting task")
    proposal.update(packages=packages, **result)


def sync(host, proposal):
    result = inspect(host, proposal["packages"], proposal["anchor"])
    tasks = result["tasks"]
    check(any(t["status"] != "unmapped" for t in tasks), "unmapped: reconcile original operation")
    check(tasks != proposal["tasks"], "no new formal facts")
    proposal.update(**result)
    proposal["status"] = "approved" if all(t["status"] == "approved" for t in tasks) else "tracking"


def feedback(host, proposal, receipt):
    """Only operator-supplied observations can supplement an exact approved version."""
    fields(receipt, "proposalId version feedbackId source evidence targets outcome behavior missing counterexamples next")
    check(receipt["proposalId"] == proposal["proposalId"] and
          positive(receipt["version"]) == proposal["version"], "wrong proposal")
    for name in ("source", "evidence", "feedbackId"):
        ident(receipt[name])
    check(receipt["outcome"] in ("used", "not-used", "unknown"), "outcome")
    for k in ("behavior", "next"):
        study.text(receipt[k])
    for k in ("missing", "counterexamples"):
        check(type(receipt[k]) is list and len(receipt[k]) <= 16)
        for note in receipt[k]:
            study.text(note)
    check(receipt["outcome"] != "unknown" or receipt["missing"], "missing reason")
    actual = inspect(host, proposal["packages"], proposal["anchor"])
    check(actual["tasks"] == proposal["tasks"], "sync required")
    targets = [dict(taskId=t["taskId"], submissionId=t["submissions"][-1]["submissionId"],
                    approvalId=t["submissions"][-1]["decisionId"]) for t in proposal["tasks"]]
    check(encode(receipt["targets"]) == encode(targets), "wrong trial version")
    check(all(x["feedbackId"] != receipt["feedbackId"] and
              (x["source"], x["evidence"]) != (receipt["source"], receipt["evidence"])
              for x in proposal["feedback"]), "duplicate observation")
    proposal["feedback"].append(receipt)
    proposal["status"] = "feedback"


def advance(host, ledger, p, r, refs, method, q, receipt):
    pid = "proposal-" + digest([host.target, p["epoch"], p["goalId"], p["revision"], p["study"]])
    proposals = ledger["proposals"]
    record = proposals.get(pid)
    if record:
        check(record["studyHash"] == digest(r), "study drift")
    if method == "read":
        fields(q, "")
        return record or dict(proposalId=pid, status="absent"), False
    op = ident(q.get("op"))
    signature = digest([pid, method, q, receipt])
    if op in ledger["operations"]:
        check(ledger["operations"][op] == signature and record, "operation conflict")
        return record, False
    if method == "propose":
        fields(q, "op attempt version title change scope criteria risk refs")
        check(q["attempt"] == r["attempt"], "attempt")
        for k in ("title", "change", "scope", "criteria", "risk"):
            study.text(q[k])
        cited = q["refs"]
        check(type(cited) is list and cited and len(set(cited)) == len(cited)
              and set(cited) <= refs, "refs")
        if not record:
            record = dict(proposalId=pid, teamId=p["teamId"], goalId=p["goalId"],
                          revision=p["revision"], epoch=p["epoch"], study=p["study"],
                          attempt=r["attempt"], studyHash=digest(r), version=0,
                          sequence=0, history=[], packages=[], tasks=[], feedback=[])
            proposals[pid] = record
        else:
            check(record["status"] == "supplement", "existing proposal")
        check(positive(q["version"]) == record["version"]+1, "proposal version")
        record.update(version=q["version"], status="pending")
    else:
        common = "op proposalId version expected"
        extra = {"decide": " choice reason next packages", "sync": "", "feedback": "",
                 "integrate": " evidence summary",
                 "revisit": " feedbackId conclusion reason next"}
        check(method in extra, "method")
        fields(q, common+extra[method])
        check(record and q["proposalId"] == pid and positive(q["version"]) == record["version"]
              and positive(q["expected"]) == record["sequence"], "stale request")
        status = record["status"]
        if method == "decide":
            choice = q["choice"]
            check(status in ("pending", "acknowledge", "defer") and
                  choice in ("acknowledge", "supplement", "defer", "reject", "accept"), "decision")
            check(choice != "acknowledge" or status == "pending", "already read")
            for k in ("reason", "next"):
                study.text(q[k])
            if choice == "accept":
                reserve(host, ledger, record, q["packages"])
            else:
                check(q["packages"] == [], "no dispatch")
            record["status"] = choice
        elif method == "sync":
            check(status in ("accept", "tracking"), "not tracking")
            sync(host, record)
        elif method == "integrate":
            check(status == "approved", "all approvals required")
            check(not any(d["outcome"] == "conflict" for t in record["tasks"]
                          for d in t["delivery"]), "dispatch conflict")
            ident(q["evidence"])
            study.text(q["summary"])
            actual = inspect(host, record["packages"], record["anchor"])
            check(actual["tasks"] == record["tasks"], "formal facts changed")
            record["status"] = "verified"
        elif method == "feedback":
            check(status in ("verified", "revisited"), "not ready")
            feedback(host, record, receipt)
        else:
            check(status == "feedback" and record["feedback"][-1]["feedbackId"] == q["feedbackId"],
                  "not current feedback")
            check(q["conclusion"] in ("continue", "adjust", "stop", "unknown"), "conclusion")
            study.text(q["reason"])
            study.text(q["next"])
            record["status"] = "revisited"
    ledger["operations"][op] = signature
    record["sequence"] += 1
    role = "Liaison" if method in ("propose", "revisit") else "Manager"
    event = dict(sequence=record["sequence"], method=method, status=record["status"],
                 request=q, at=host.clock(), proof=host.turns.copy(),
                 role=role, memberId=host.c[role.lower()]["memberId"])
    if method == "sync":
        event.update(tasks=record["tasks"], anchor=record["anchor"])
    if method == "feedback":
        event["feedbackId"] = receipt["feedbackId"]
    record["history"].append(event)
    check(len(encode(record)) <= 1_000_000, "proposal capacity")
    return record, True


def run(config, package, method, request, evidence=None):
    check(type(request) is dict and len(encode(request)) <= 32768, "request")
    check((method == "feedback") == (evidence is not None), "feedback file")
    host = Operator(config)
    package = canonical(package)
    if evidence is not None:
        evidence = canonical(evidence)
    with ds.locked(host.registry, host.target) as (control, fd):
        path = control.with_name("proposals-v1.json")
        inputs = [control, control.with_name("research-v1.json"), package, INSPECT]
        if evidence is not None:
            inputs.append(evidence)
        stamps = {file: pin(file) for file in inputs}
        existed = os.path.lexists(path)
        if existed:
            stamps[path] = pin(path)
        p, r, refs = research(host, control, package)

        def verify():
            host.validate()
            check(host.clock() < p["expires"] and os.path.lexists(path) == existed
                  and all(pin(file) == stamp for file, stamp in stamps.items()), "snapshot changed")

        verify()
        ledger = load(path) if existed else dict(owner=host.binding, operations={}, proposals={})
        check(ledger["owner"] == host.binding, "owner")
        receipt = private_json(evidence, 32768) if evidence else None
        result, changed = advance(host, ledger, p, r, refs, method, request, receipt)
        if changed:
            ds.save(path, fd, ledger, verify)
        else:
            verify()
        return result


def main():
    try:
        check(len(sys.argv) in (4, 5), "usage")
        raw = sys.stdin.buffer.read(32769)
        check(len(raw) <= 32768, "size")
        result = run(*sys.argv[1:4], json.loads(raw, object_pairs_hook=unique), *sys.argv[4:])
    except Exception as error:
        print(json.dumps({"error": str(error) if isinstance(error, ds.Denied) else "unavailable"}))
        return 2
    print(json.dumps(result, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
