"""Run from a source checkout, exclusively on fresh synthetic domains."""
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "python/tests"))
from test_research_local import Domain, business, configure, old_writer, other_team
from codex_team_context.discovery import digest


def demo():
    with Domain() as f:
        other = other_team(f)
        watched = (other, f.registry, f.state, f.control)
        before = [p.read_bytes() for p in watched]
        configure(f, 2)
        initial = f.pool()
        held = f.shift("held")
        ready = f.shift("ready")
        old = old_writer(f)
        combined = business(f, "business", ready["poolRevision"])
        job = f.local("reserve")
        key = dict(attempt=job["attempt"])
        intent = f.local("intent", **key)
        receipt = f.local("execute", **key)
        settled = f.local("collect", **key)
        duplicate = f.local("collect", **key)
        output = f.local("output", **key)
        draining = f.shift("draining")
        retired = f.shift("retired")
        views = (initial, held, ready, combined, draining, retired)
        check = dict(legacy=old, unchanged=before == [p.read_bytes() for p in watched],
                     poolAvailable=[v["available"] for v in views],
                     researchOccupied=[v["researchOccupied"] for v in views],
                     ordinaryPending=[v["reserved"] for v in views],
                     sameReceipt=receipt["digest"] == digest(output) == settled["artifact"],
                     idempotent=settled == duplicate, attempts=[j["attempt"] for j in
                     (job, intent, receipt, settled)], B1=f.b1, B2=output)
        assert check["poolAvailable"] == [2, 1, 1, 0, 0, 1]
        assert check["researchOccupied"] == [0, 1, 1, 1, 1, 0]
        assert old == ["REGISTRY_CORRUPT", "POOL_CORRUPT"]
        assert check["sameReceipt"] and check["idempotent"] and check["unchanged"]
        return check


if __name__ == "__main__":
    print(json.dumps(demo(), indent=2))
