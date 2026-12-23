"""Operator-only, bounded foreground evidence. No supply or transport entry point."""
import json
import os
import re
import sys
import time

from . import discovery as ds
from .discovery import check, digest, encode, fields, ident, positive
from .discovery_front import Operator, canonical, pin, unique

TEMPLATE = "binary-rate-v1"


def text(value):
    check(type(value) is str and value.strip() and len(value) <= 512 and
          all(c.isprintable() or c == "\n" for c in value), "text")


def plan_valid(plan):
    fields(plan, "template question hypothesis alternative falsifier baseline direction minKnown minGapBps")
    check(plan["template"] == TEMPLATE and plan["direction"] in ("A>B", "B>A"), "template")
    check(positive(plan["minKnown"]) <= 128 and positive(plan["minGapBps"]) <= 10000, "threshold")
    for k in ("question", "hypothesis", "alternative", "falsifier", "baseline"):
        text(plan[k])


def rows_valid(rows):
    check(type(rows) is list and 1 <= len(rows) <= 128, "rows")
    refs = set()
    for row in rows:
        fields(row, "ref group value")
        ref = row["ref"]
        check(type(ref) is str and re.fullmatch("[a-zA-Z0-9][a-zA-Z0-9_-]{0,63}", ref)
              and ref not in refs, "duplicate or invalid reference")
        refs.add(ref)
        value = row["value"]
        check(row["group"] in ("A", "B") and
              (value is None or type(value) is int and value in (0, 1)), "binary category")
    return refs


def binary(plan, rows):
    """Integer cross-products decide thresholds. Rounded rates are never compared."""
    plan_valid(plan)
    rows_valid(rows)
    groups = {}
    for name in ("A", "B"):
        selected = [row for row in rows if row["group"] == name]
        pos, neg, missing = [[r["ref"] for r in selected if r["value"] == v]
                             for v in (1, 0, None)]
        n = len(pos) + len(neg)
        groups[name] = dict(total=len(selected), known=n, positive=pos, negative=neg,
                            missing=missing, rate=len(pos)/n if n else None)
    high, low = [groups[k] for k in plan["direction"].split(">")]
    outcome = "unknown"
    bounds = None
    if high["total"] and low["total"]:
        a, b = high["total"], low["total"]
        gap = len(high["positive"])*b - len(low["positive"])*a
        lower = gap - len(low["missing"])*a
        upper = gap + len(high["missing"])*b
        bounds = [lower/(a*b), upper/(a*b)]
        if min(high["known"], low["known"]) >= plan["minKnown"]:
            threshold = plan["minGapBps"] * a * b
            if lower * 10000 >= threshold:
                outcome = "supports"
            elif upper * 10000 < threshold:
                outcome = "against"
    return dict(B0=groups, B1=dict(signal=outcome, gapBounds=bounds,
                counterexamples=high["negative"] + low["positive"]),
                B2="not-run", usage=dict(rows=len(rows), evaluations=1,
                                          modelCalls=0, sends=0, paidCalls=0))


def decision_valid(req, refs):
    fields(req, "attempt verdict reason next refs")
    check(req["verdict"] in ("accept", "reject", "unknown"), "verdict")
    text(req["reason"])
    text(req["next"])
    cited = req["refs"]
    check(type(cited) is list and 0 < len(cited) <= len(refs)
          and len(set(cited)) == len(cited) and set(cited) <= refs, "references")


def advance(records, package, binding, turns, method, req):
    key = digest([package["epoch"], package["study"]])
    evidence = dict(turns, at=int(time.time()))
    record = records.get(key)
    if not record:
        check(method == "freeze", "freeze required")
        plan_valid(req)
        check(len(records) < 64 and sum(r["binding"]["epoch"] == package["epoch"]
                                      for r in records.values()) < 4, "study budget")
        records[key] = dict(binding=binding, plan=req, planHash=digest(req),
                            inputHash=digest(package["rows"]), frozen=evidence,
                            attempt=digest([binding, req]), result=None, decision=None)
        return records[key], True
    check(record["binding"] == binding, "frozen input changed")
    if method == "read":
        fields(req, "")
        return record, False
    if method == "freeze":
        check(digest(req) == record["planHash"], "frozen plan conflict")
        return record, False
    check(req.get("attempt") == record["attempt"], "attempt")
    if method == "check":
        fields(req, "attempt")
        if record["result"]:
            return record["result"], False
        start = time.monotonic_ns()
        result = binary(record["plan"], package["rows"])
        result["usage"]["computeNs"] = time.monotonic_ns() - start
        result.update(attempt=record["attempt"], inputHash=record["inputHash"],
                      planHash=record["planHash"])
        record.update(result=result, checked=evidence)
        return result, True
    check(method == "decide" and record["result"], "check required")
    decision_valid(req, rows_valid(package["rows"]))
    if record["decision"]:
        check(req == record["decision"], "decision conflict")
        return record, False
    record.update(decision=req, decided=evidence)
    return record, True


def run(config, package_path, method, request):
    check(method in ("freeze", "read", "check", "decide"), "foreground only")
    check(type(request) is dict and len(encode(request)) <= 32768, "request")
    host = Operator(config)
    file = canonical(package_path)
    ds.private(file)
    stamp = pin(file)
    check(file.stat().st_size <= 65536, "size")
    with ds.locked(host.registry, host.target) as (control, fd):
        ds.private(control)
        check(control.stat().st_size <= 8_000_000)
        original = pin(control)
        doc = json.loads(control.read_bytes(), object_pairs_hook=unique)
        s = doc["state"]
        check(doc["checksum"] == digest(s) and s["target"] == host.target
              and s["root"] == digest(str(host.registry)) and s["binding"] == host.binding
              and s["authority"]["epoch"] == host.epoch, "control")
        host.state_doc = s
        host.grant = g = ds.permission(host, host.target)
        epoch = ds._Session._epoch(s, g)
        check(not epoch["results"] or epoch["results"][-1]["decision"] != "stop", "stopped")
        host.validate()
        package = json.loads(file.read_bytes(), object_pairs_hook=unique)
        fields(package, "teamId goalId revision epoch approval expires study rows")
        check(package["teamId"] == host.target[1] and package["goalId"] == g["goal"]["id"]
              and positive(package["revision"]) == g["revision"]
              and positive(package["epoch"]) == g["epoch"]
              and positive(package["expires"]) <= g["expires"], "scope")
        ident(package["approval"])
        ident(package["study"])
        rows_valid(package["rows"])

        def validate():
            host.validate()
            check(file.resolve(strict=True) == file and pin(file) == stamp
                  and pin(control) == original and host.clock() < package["expires"], "stale inputs")

        validate()
        binding = dict(epoch=g["epoch"], grantHash=digest(g), goalHash=digest(g["goal"]),
                       revision=g["revision"], goalId=g["goal"]["id"], study=package["study"],
                       packageHash=digest(package), approval=package["approval"],
                       teamHash=digest(host.target))
        ledger = control.with_name("research-v1.json")
        state = dict(owner=host.binding, records={})
        if os.path.lexists(ledger):
            ds.private(ledger)
            check(ledger.stat().st_size <= 8_000_000)
            saved = json.loads(ledger.read_bytes(), object_pairs_hook=unique)
            state = saved["state"]
            check(digest(state) == saved["checksum"] and state["owner"] == host.binding, "research")
        result, changed = advance(state["records"], package, binding, host.turns, method, request)
        if changed:
            ds.save(ledger, fd, state, validate)
        else:
            validate()
        return result


def main():
    try:
        check(len(sys.argv) == 4, "usage")
        raw = sys.stdin.buffer.read(32769)
        check(len(raw) <= 32768)
        reply = run(*sys.argv[1:], json.loads(raw, object_pairs_hook=unique))
    except Exception as error:
        print(json.dumps({"error": str(error) if isinstance(error, ds.Denied) else "unavailable"}))
        return 2
    print(json.dumps(reply, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
