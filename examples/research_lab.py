"""Sealed synthetic B2 lab. No production adapter, caller-selected data or subprocess."""
from contextlib import contextmanager
from fractions import Fraction
import json
from pathlib import Path
import sqlite3
import tempfile

from codex_team_context.discovery import check, digest, ident, positive
from codex_team_context.research_front import TEMPLATE, binary, rows_valid, plan_valid


def replay(plan, rows):
    """Independent exact-fraction check, plus removal of each known observation."""
    rows_valid(rows)
    plan_valid(plan)
    high, low = plan["direction"].split(">")
    threshold = Fraction(plan["minGapBps"], 10000)

    def classify(sample):
        bounds = {}
        for group in (high, low):
            values = [r["value"] for r in sample if r["group"] == group]
            known = [v for v in values if v is not None]
            if len(known) < plan["minKnown"]:
                return "unknown"
            bounds[group] = (Fraction(sum(known), len(values)),
                             1 - Fraction(known.count(0), len(values)))
        if bounds[high][0] - bounds[low][1] >= threshold:
            return "supports"
        if bounds[high][1] - bounds[low][0] < threshold:
            return "against"
        return "unknown"

    signal = classify(rows)
    known = {r["ref"]: r for r in rows if r["value"] is not None}
    sensitive = [ref for ref in known if classify([r for r in rows if r["ref"] != ref]) != signal]
    return dict(signal=signal, sensitive=sensitive, missing=[r["ref"] for r in rows
                if r["value"] is None], counterexamples=[ref for ref, r in known.items()
                if (r["group"] == high) != bool(r["value"])],
                denominators={g: sum(r["group"] == g for r in known.values()) for g in (high, low)},
                steps="exact fractions and leave-one-known-out", checks=1+len(known))


class Lab:
    """One artificial team, one synthetic research seat and a fixed local executor."""

    def __init__(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "isolated.sqlite"
        self.now = 10
        plan = dict(template=TEMPLATE, question="Is A sufficiently higher?",
                    hypothesis="A exceeds B by at least 50 points", alternative="small sample",
                    falsifier="difference below 50 points", baseline="keep current checks",
                    direction="A>B", minKnown=2, minGapBps=5000)
        rows = [dict(ref="r"+str(i), group=g, value=v) for i, (g,v) in
                enumerate(zip("AAAABBBB", (1, 1, 1, 0, 0, 0, 0, None)))]
        frozen = dict(goal="G", revision=1, study="X", template=TEMPLATE, plan=plan, rows=rows)
        self.pin = digest(frozen)
        self.instance = self.path.parent.name
        snapshot = binary(plan, rows)
        # This fixed judgement is an example, never attributed to a real Liaison.
        snapshot["B1"]["judgement"] = "check sensitivity before accepting"
        state = dict(team="synthetic", epoch=1, active=True, expires=100, supplyRevision=1,
                     capacity=4, businessFloor=2, business=["ordinary"], queued=1,
                     seat=None, retired=[], jobs={}, used=0, limit=16, frozen=frozen,
                     basis=snapshot, blocked=False, executions=0)
        with self.transaction(initial=state):
            pass

    def close(self):
        self.tmp.cleanup()

    @contextmanager
    def transaction(self, initial=None, readonly=False):
        check(self.path == Path(self.tmp.name) / "isolated.sqlite" and not self.path.is_symlink(), "path")
        if initial is None:
            check(self.path.is_file() and self.path.stat().st_nlink == 1, "store")
        db = sqlite3.connect(self.path, timeout=1)
        try:
            db.execute("BEGIN IMMEDIATE" if not readonly else "BEGIN")
            if initial is not None:
                db.execute("CREATE TABLE account(id INTEGER PRIMARY KEY CHECK(id=1), body, sha)")
                db.execute("CREATE TABLE receiver(attempt TEXT PRIMARY KEY, binding TEXT NOT NULL,"
                           " phase TEXT NOT NULL, starts INTEGER NOT NULL, proof TEXT)")
                db.execute("CREATE TABLE outputs(job TEXT PRIMARY KEY, body TEXT, sha TEXT)")
                s = initial
            else:
                body, sha = db.execute("SELECT body,sha FROM account WHERE id=1").fetchone()
                s = json.loads(body)
                check(digest(s) == sha and digest(s["frozen"]) == self.pin, "integrity")
            yield s, db
            if not readonly:
                db.execute("INSERT OR REPLACE INTO account VALUES(1,?,?)",
                           (json.dumps(s), digest(s)))
            db.commit()
        finally:
            db.close()

    def status(self):
        with self.transaction(readonly=True) as (s, _):
            return s

    def permit(self, s, epoch):
        check(s["active"] and not s["blocked"] and s["epoch"] == positive(epoch)
              and self.now < s["expires"], "permission")

    def supply(self, revision, epoch=1):
        with self.transaction() as (s, _):
            self.permit(s, epoch)
            check(s["supplyRevision"] == positive(revision) and not s["seat"], "revision")
            # Count unconverted reservations once. Preserve both queued work and the floor.
            business = max(s["businessFloor"], len(s["business"])+s["queued"])
            check(business+1 <= s["capacity"], "capacity")
            generation = len(s["retired"])+1
            s["seat"] = dict(team=s["team"], member="lab-research", host="fixture",
                             thread="research-"+self.instance+"-"+str(generation), generation=generation,
                             purpose="research", model="fixed-local", status="reserved")
            s["supplyRevision"] += 1
            return s["seat"]

    def register(self, revision, epoch=1):
        with self.transaction() as (s, _):
            self.permit(s, epoch)
            seat = s["seat"]
            check(s["supplyRevision"] == positive(revision) and seat and seat["status"] == "reserved"
                  and seat["thread"] not in s["business"]+s["retired"], "seat")
            seat["status"] = "ready"
            s["supplyRevision"] += 1

    def business(self, thread):
        # No path imports a real pool or accepts a research identity into business.
        with self.transaction() as (s, _):
            check(thread in ("ordinary2", "ordinary3", "ordinary4")
                  and thread not in s["business"] + s["retired"], "not a business candidate")
            check(len(s["business"])+bool(s["seat"]) < s["capacity"], "capacity")
            s["business"].append(thread)
            s["queued"] = max(0, s["queued"]-1)
            s["supplyRevision"] += 1

    def retire(self, revision):
        with self.transaction() as (s, _):
            check(s["seat"] and s["supplyRevision"] == positive(revision)
                  and all(j["released"] for j in s["jobs"].values()), "drain")
            s["retired"].append(s["seat"]["thread"])
            s["seat"] = None
            s["supplyRevision"] += 1

    def revoke(self):
        with self.transaction() as (s, _):
            s.update(active=False, epoch=s["epoch"]+1)
            for j in s["jobs"].values():
                if j["phase"] == "reserved":
                    j.update(phase="unsent", released=True)

    def renew(self, epoch):
        with self.transaction() as (s, _):
            check(not s["active"] and positive(epoch) == s["epoch"]
                  and not s["blocked"] and self.now < s["expires"]
                  and all(j["released"] for j in s["jobs"].values()), "reconcile first")
            s.update(active=True, epoch=epoch+1)

    def reserve(self, job, epoch=1, template=TEMPLATE):
        ident(job)
        with self.transaction() as (s, _):
            self.permit(s, epoch)
            seat = s["seat"]
            check(seat and seat["status"] == "ready" and seat["purpose"] == "research"
                  and seat["model"] == "fixed-local" and template == TEMPLATE, "contract")
            attempt = digest([self.pin, job, epoch, seat])
            if job in s["jobs"]:
                check(s["jobs"][job]["attempt"] == attempt, "job conflict")
                return attempt
            cost = 1 + sum(r["value"] is not None for r in s["frozen"]["rows"])
            check(all(j["released"] for j in s["jobs"].values()), "busy")
            check(s["used"] + cost <= s["limit"] and len(s["jobs"]) < 4, "budget")
            s["jobs"][job] = dict(epoch=epoch, attempt=attempt, seat=digest(seat), pin=self.pin,
                                  phase="reserved", released=False, cost=cost, deadline=self.now+20,
                                  ended=False, result=None, usage=None, conflict=False,
                                  usageAudit=[], usageConflict=False, started=False)
            return attempt

    def guard(self, s, job, attempt):
        j = s["jobs"][job]
        check(j["attempt"] == attempt and j["pin"] == self.pin, "attempt")
        return j

    def gate(self, s, j):
        self.permit(s, j["epoch"])
        check(j["seat"] == digest(s["seat"]) and self.now < j["deadline"]
              and not j["released"] and j["cost"]+s["used"] <= s["limit"], "expired or seat")

    @staticmethod
    def binding(job, j):
        return digest([job, j["attempt"], j["epoch"], j["seat"], j["pin"], j["envelope"]])

    def intent(self, job, attempt):
        with self.transaction() as (s, db):
            j = self.guard(s, job, attempt)
            self.gate(s, j)
            if j["phase"] != "reserved":
                return False
            j.update(phase="send_intent", envelope=digest([attempt, self.pin, j["deadline"]]))
            db.execute("INSERT INTO receiver VALUES(?,?,'ready',0,NULL)",
                       (attempt, self.binding(job, j)))
            return True

    def expire(self, job, attempt):
        with self.transaction() as (s, _):
            j = self.guard(s, job, attempt)
            check(self.now >= j["deadline"], "not due")
            if j["phase"] == "reserved":
                j.update(phase="unsent", released=True)
            elif not j["released"]:
                j["phase"] = "unknown"

    def execute(self, job, attempt):
        with self.transaction() as (s, db):
            j = self.guard(s, job, attempt)
            self.gate(s, j)
            check(j["phase"] == "send_intent" and
                  j["envelope"] == digest([attempt, self.pin, j["deadline"]]), "no resend")
            # The only executor must acquire this durable gate before doing any work.
            changed = db.execute("UPDATE receiver SET phase='running', starts=1 WHERE attempt=?"
                                 " AND binding=? AND phase='ready' AND starts=0 AND proof IS NULL",
                                 (attempt, self.binding(job, j)))
            check(changed.rowcount == 1, "receiver fenced")
            j.update(phase="unknown", started=True)
            s["executions"] += 1
            pack = s["frozen"]
        # The only local execution. No responses, credentials, file names or business context.
        try:
            evidence = replay(pack["plan"], pack["rows"])
        except Exception:
            # Receiver fault: no assertion of zero spend or automatic retry.
            with self.transaction() as (s, _):
                j = self.guard(s, job, attempt)
                j.update(ended=True, fault="no-valid-result")
            raise
        with self.transaction() as (s, db):
            j = self.guard(s, job, attempt)
            check(not j["released"] and j["phase"] == "unknown", "late execution")
            output = dict(attempt=attempt, material=self.pin, evidence=evidence)
            db.execute("INSERT INTO outputs VALUES(?,?,?)", (job, json.dumps(output), digest(output)))
            j["artifact"] = digest(output)
        return digest(output)

    def output(self, job, attempt):
        with self.transaction(readonly=True) as (s, db):
            j = self.guard(s, job, attempt)
            self.permit(s, j["epoch"])
            check(j["seat"] == digest(s["seat"]), "binding")
            row = db.execute("SELECT body,sha FROM outputs WHERE job=?", (job,)).fetchone()
            check(row and row[1] == j["artifact"] == digest(json.loads(row[0])), "artifact")
            return json.loads(row[0])

    def receipt(self, job, attempt, artifact):
        with self.transaction() as (s, _):
            j = self.guard(s, job, attempt)
            check(j.get("artifact") and j["seat"] == digest(s["seat"]), "no artifact")
            if artifact != j["artifact"] or j["result"] not in (None, artifact):
                j["conflict"] = True
                if not j["released"]:
                    s["blocked"] = True
                return "conflict"
            if j["result"]:
                return "duplicate"
            check(not j["released"], "closed")
            j["result"] = artifact
            return "recorded"

    def _unstarted(self, s, db, job, attempt):
        j = self.guard(s, job, attempt)
        binding = self.binding(job, j)
        check(j["seat"] == digest(s["seat"]) and j["phase"] in ("unknown", "settled")
              and not j["started"] and not j["conflict"] and not j["usageConflict"]
              and not j.get("artifact") and not j["result"] and not j.get("fault")
              and j["envelope"] == digest([attempt, self.pin, j["deadline"]])
              and not db.execute("SELECT 1 FROM outputs WHERE job=?", (job,)).fetchone(),
              "cannot prove non-execution")
        row = db.execute("SELECT phase,starts,proof FROM receiver WHERE attempt=? AND binding=?",
                         (attempt, binding)).fetchone()
        check(row and row[1] == 0, "missing or started receiver")
        return j, binding, row

    def host_fence(self, job, attempt):
        """Fixture host only. Fence an unconsumed intent, without releasing its reservation."""
        with self.transaction() as (s, db):
            j, binding, row = self._unstarted(s, db, job, attempt)
            check(self.now >= j["deadline"] and not j["released"], "not pending")
            if row[0] == "fenced":
                check(row[2] and digest(json.loads(row[2])) == j["fence"], "proof")
                return json.loads(row[2])
            check(row == ("ready", 0, None) and "fence" not in j, "receiver state")
            proof = dict(job=job, attempt=attempt, epoch=j["epoch"], seat=j["seat"],
                         binding=binding, ended="fenced-before-start", result="absent",
                         starts=0, usage=0, at=self.now)
            changed = db.execute("UPDATE receiver SET phase='fenced', proof=? WHERE attempt=?"
                                 " AND binding=? AND phase='ready' AND starts=0 AND proof IS NULL",
                                 (json.dumps(proof), attempt, binding))
            check(changed.rowcount == 1, "receiver unavailable")
            j.update(fence=digest(proof), ended=True)
            return proof

    def settle_fenced(self, job, attempt, proof):
        """Only a matching durable receiver fence proves zero execution units."""
        with self.transaction() as (s, db):
            j, binding, row = self._unstarted(s, db, job, attempt)
            check(row[0] == "fenced" and row[2] and type(proof) is dict and j["ended"]
                  and digest(proof) == digest(json.loads(row[2])) == j["fence"]
                  and proof["binding"] == binding and proof["usage"] == 0
                  and all(r["reported"] is None for r in j["usageAudit"]), "proof")
            if j["released"]:
                check(j["usage"] == 0 and j.get("settlement") == j["fence"], "settlement")
                return "duplicate"
            check(j["usage"] is None, "prior usage")
            j.update(usage=0, settlement=j["fence"], phase="settled", released=True,
                     disposition="no-valid-result")
            return "no-valid-result"

    def terminal(self, job, attempt, usage):
        # A cost mismatch remains unresolved. No correction authority exists in this lab.
        with self.transaction() as (s, db):
            j = self.guard(s, job, attempt)
            check(j["seat"] == digest(s["seat"]) and j["phase"] in ("unknown", "settled")
                  and not j["conflict"], "terminal")
            if usage is not None:
                positive(usage)
            if j["released"]:
                if usage == j["usage"]:
                    return "duplicate"
                j.setdefault("lateReports", []).append(dict(at=self.now, reported=usage))
                return "conflict"
            report = dict(at=self.now, reported=usage, reserved=j["cost"], attempt=attempt)
            j["usageAudit"].append(report)
            if j["usageConflict"]:
                return "usage-conflict"
            if usage is None:
                if j["started"] and (j.get("artifact") or j.get("fault")):
                    j["ended"] = True
                return "usage-unknown"
            if not j["started"]:
                # Commit the contradiction, then reject the unverified terminal claim.
                j["usageConflict"] = s["blocked"] = True
            else:
                fault = j.get("fault") == "no-valid-result"
                if usage > j["cost"] or (not fault and usage != j["cost"]):
                    j["usageConflict"] = s["blocked"] = True
                    return "usage-conflict"
                row = db.execute("SELECT body,sha FROM outputs WHERE job=?", (job,)).fetchone()
                if fault:
                    check(not row and not j["result"] and j["ended"], "fault conflict")
                    mismatch = False
                else:
                    check(row and digest(json.loads(row[0])) == row[1] == j["result"] == j["artifact"],
                          "unverified result")
                    mismatch = usage != json.loads(row[0])["evidence"]["checks"]
                j["ended"] = True
                if mismatch:
                    j["usageConflict"] = s["blocked"] = True
                    return "usage-conflict"
                s["used"] += usage
                j.update(usage=usage, phase="settled", released=True)
                return "no-valid-result" if fault else "settled"
        check(False, "unverified result")


def demo():
    lab = Lab()
    try:
        lab.supply(1)
        lab.register(2)
        attempt = lab.reserve("check")
        check(lab.intent("check", attempt))
        artifact = lab.execute("check", attempt)
        output = lab.output("check", attempt)
        lab.receipt("check", attempt, artifact)
        lab.terminal("check", attempt, output["evidence"]["checks"])
        state = lab.status()
        return dict(fixture=True, frozen=state["frozen"], B0=state["basis"]["B0"],
                    B1=state["basis"]["B1"], B2=output, used=state["used"],
                    executions=state["executions"], job=state["jobs"]["check"])
    finally:
        lab.close()


if __name__ == "__main__":
    print(json.dumps(demo(), indent=2))
