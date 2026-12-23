"""Manager-only one-shot Mac native rate audit. Never registered on ordinary paths."""
from contextlib import ExitStack, contextmanager
import hashlib
import hmac
import json
import os
import time
from pathlib import Path
import stat
import subprocess
import sys

from . import discovery as ds, research_native_wire as wire
from .discovery import check, digest, fields
from .discovery_front import unique
from .research_front import binary
from .research_local import Local

LIMIT = wire.TOKEN_LIMIT
TIMEOUT = 120


def adjudicate(plan, rows, raw):
    """Never use model text for a command, identity, permission or usage fact."""
    answer = json.loads(raw, object_pairs_hook=unique)
    fields(answer, "signal remove after advice")
    i = answer["remove"]
    check(type(i) is int and -1 <= i < len(rows) and answer["signal"] in wire.SIGNALS
          and answer["after"] in wire.SIGNALS and answer["advice"] in wire.ADVICE, "schema")
    reference = binary(plan, rows)["B1"]["signal"]
    changes = {}
    for k, row in enumerate(rows):
        if row["value"] is None:
            continue
        subset = rows[:k] + rows[k+1:]
        signal = binary(plan, subset)["B1"]["signal"] if subset else "unknown"
        if signal != reference:
            changes[k] = signal
    matches = answer["signal"] == reference and (
        (i == -1 and not changes and answer["after"] == reference)
        or (i in changes and answer["after"] == changes[i]))
    return dict(B1=reference, independent=answer, verified=matches,
                additionalCounterexample=matches and i >= 0, changedCount=len(changes))


def check_domain(spec, alpha5):
    check(type(alpha5) is bool and spec["approval"].startswith("mac-alpha5-") is alpha5,
          "wrong client domain")
    if alpha5:
        check(spec["approval"] == "mac-alpha5-" + spec["studyAttempt"], "wrong approval")


class Native(Local):
    def __init__(self, root, *, alpha5=False):
        root = Path(root)
        ds.private(root, True)
        super().__init__(*(str(root / k) for k in ("host", "package", "permission")))
        check_domain(self.spec, alpha5)
        self.alpha5 = alpha5
        self.version = wire.ALPHA_VERSION if alpha5 else wire.VERSION
        self.policy = "native-rate-v4-mac-alpha5" if alpha5 else wire.POLICY
        check(self.host.registry == root / "registry.json" and self.host.state == root / ".team/state.json",
              "not the private registry")
        self.sealed()
        self.key_path = root / "receipt.key"
        self.once = self.db.with_name("native.once")
        ds.private(self.key_path)
        check(self.key_path.stat().st_size == 32, "authority unavailable")
        self.key = self.key_path.read_bytes()
        check(len(self.key) == 32, "authority unavailable")
        self.binding = digest([self.binding, hashlib.sha256(self.key).hexdigest(), self.policy, wire.MODEL, self.version,
                               wire.SCHEMA, wire.RULE, LIMIT, TIMEOUT])

        if alpha5:
            self.binding = digest([self.binding, str(wire.CLI), wire.ALPHA_SHA, wire.ALPHA_REQUIREMENT])
        # Old authenticated success receipts retain their exact v4 MAC domain.
        # Unlaunched and unknown v4 jobs cannot acquire the new execution policy.
        old = super().account()["jobs"].get(self.spec["studyAttempt"]) if self.db.exists() else None
        self.legacy = bool(not alpha5 and old and old["binding"] == self.binding and old["phase"] in ("received", "settled"))
        if not self.legacy:
            self.binding = digest([self.binding, wire.EXCEPTION_POLICY])

    def sealed(self):
        check(sys.platform == "darwin" and self.host.registry.stat().st_flags & stat.UF_IMMUTABLE,
              "unsealed roster")

    def unchanged(self):
        super().unchanged()
        self.sealed()

    def tag(self, state):
        unsigned = {k: v for k, v in state.items() if k != "nativeTag"}
        return hmac.digest(self.key, ds.encode([self.policy, self.binding, unsigned]), "sha256").hex()

    def verify_key(self):
        ds.private(self.key_path)
        check(self.key_path.stat().st_size == 32 and
              hmac.compare_digest(self.key_path.read_bytes(), self.key), "authority changed")

    def account(self):
        s = super().account()
        check(len(s["jobs"]) <= 1, "single job")
        if not s["jobs"]:
            check(not os.path.lexists(self.once) and set(s) == {"owner", "jobs", "used"}
                  and s["used"] == 0, "orphan state")
            return s
        j = s["jobs"].get(self.spec["studyAttempt"])
        check(j and j["binding"] == self.binding, "wrong policy or approval")
        phase = j["phase"]
        if phase in ("received", "settled"):
            check(type(s.get("nativeTag")) is str and hmac.compare_digest(s["nativeTag"], self.tag(s))
                  and set(s["native"]) == {j["attempt"]} and j["released"] is (phase == "settled"),
                  "untrusted receipt")
        else:
            check(set(s) == {"owner", "jobs", "used"} and s["used"] == 0
                  and phase in ("reserved", "send_intent", "unknown", "fenced")
                  and "expected" not in j and j["released"] is (phase == "fenced"), "orphan receipt")
        if phase in ("reserved", "send_intent", "fenced"):
            check(not os.path.lexists(self.once), "attempt already launched")
        elif phase != "unknown" or "step" in j:
            ds.private(self.once)
            check(self.once.stat().st_size == 64 and self.once.read_bytes() == j["attempt"].encode(),
                  "launch marker mismatch")
        return s

    @contextmanager
    def settlement_lock(self):
        # Only retry lock acquisition, never an RPC or a mutation.
        limit = time.monotonic() + 2
        with ExitStack() as stack:
            while True:
                try:
                    handle = stack.enter_context(self.locked())
                    break
                except BlockingIOError:
                    check(time.monotonic() < limit, "account busy")
                    time.sleep(0.01)
            yield handle

    def authorize(self):
        super().authorize()
        check({r["group"] for r in self.rows} == {"A", "B"} and len(self.rows) <= 64, "sample")
        self.prompt = wire.packet(self.plan, self.rows)

    def approve_hash(self, req, cli):
        check(not self.legacy, "legacy receipt only")
        check(not self.alpha5 or cli == wire.ALPHA_SHA, "unapproved client")
        self.authorize()
        with self.locked():
            self.live()
            self.verify_key()
            j = self.job(self.account(), req)
            check(j["phase"] == "send_intent" and self.spec["expires"] > self.host.clock()+TIMEOUT+10,
                  "no fresh intent")
            return digest([j, self.prompt, self.owner, cli, self.policy, LIMIT, self.spec["expires"]])

    def checkpoint(self, req, stage, extra, validate):
        with self.settlement_lock() as (_, fd):
            s = self.account()
            j = self.job(s, req)
            check(j["phase"] == "unknown" and j.get("step") == stage, "stale execution")
            if stage is None:
                with os.fdopen(os.open(self.once, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb") as marker:
                    marker.write(j["attempt"].encode())
                    marker.flush()
                    os.fsync(marker.fileno())
                os.fsync(fd)
            j.update(extra)
            ds.save(self.db, fd, s, validate)
            return digest(s)

    def client_hash(self):
        return wire.alpha_hash() if self.alpha5 else wire.binary_hash()

    def preflight(self, req):
        check(self.alpha5, "explicit alpha domain required")
        cli = self.client_hash()
        self.approve_hash(req, cli)
        with wire.official(cli, 30, alpha5=True, probe_only=True) as (io, cwd):
            result = wire.preflight(io, cwd)
        self.approve_hash(req, cli)
        return result

    def send_once(self, req, confirmation):
        cli = self.client_hash()
        check(confirmation == self.approve_hash(req, cli), "explicit approval required")
        self.prepare(req, True)
        self.checkpoint(req, None, dict(step="opening", approvalHash=confirmation, cli=cli,
                        packetHash=digest(self.prompt), tokenReserve=LIMIT, fee="unknown"), self.live)
        stage = "opening"
        running = None
        trace = dict(phase="opening")
        try:
            transport = wire.official(cli, TIMEOUT, alpha5=True) if self.alpha5 else wire.official(cli, TIMEOUT)
            with transport as (io, cwd):
                def bind(proof):
                    nonlocal stage
                    # The registry was sealed before this host could create a thread.
                    teams = self.host.store._validated(self.host.store._store.read())["teams"]
                    check(all(m["binding"]["threadId"] != proof["threadId"]
                              for team in teams for m in team["members"]), "business collision")
                    self.checkpoint(req, stage, dict(step="sending", hostProof=proof), self.live)
                    stage = "sending"
                    self.live()

                def started(turn):
                    nonlocal stage, running
                    running = self.checkpoint(req, stage, dict(step="running", turnId=turn), lambda: None)
                    stage = "running"

                evidence = wire.exchange(io, cwd, self.prompt, bind, started, trace, alpha5=self.alpha5)
                # finish() has already drained EOF and reaped the exact child.
                self.commit_receipt(req, running, evidence, trace)
            reply = dict(phase="received", digest=self.committed, attempt=req["attempt"])
            if evidence["status"] != "completed":
                reply["consumed"] = evidence["status"]
            return reply
        except Exception as exc:
            if isinstance(exc, ds.Denied):
                reason = str(exc)[:96]
            elif isinstance(exc, (TimeoutError, subprocess.TimeoutExpired)):
                reason = "timeout"
            elif isinstance(exc, (KeyError, TypeError, ValueError)):
                reason = "protocol shape"
            else:
                reason = "transport or storage failure"
            failure = dict(phase=trace["phase"], category=reason)
            if not getattr(self, "committed", None):
                self.checkpoint(req, stage, dict(failure=failure, transport=trace), lambda: None)
            raise ds.Denied("unknown, no resend: " + reason) from exc

    def commit_receipt(self, req, running, evidence, trace):
        outcome = evidence["status"]
        if outcome == "completed":
            raw = evidence.pop("answer")
            audit = adjudicate(self.plan, self.rows, raw)
            check(audit["verified"], "semantic dispute")
            result = audit.pop("independent")
            audit["codes"] = [wire.SIGNALS.index(result["signal"]), result["remove"],
                              wire.SIGNALS.index(result["after"]), wire.ADVICE.index(result["advice"])]
            details = dict(answerHash=digest(raw), audit=audit)
        else:
            check(not self.legacy and outcome in ("failed", "interrupted"), "terminal")
            details = dict(consumed=outcome)
        with self.settlement_lock() as (_, fd):
            s = self.account()
            j = self.job(s, req)
            check(digest(s) == running and j["phase"] == "unknown" and j["step"] == "running"
                  and evidence["threadId"] == j["hostProof"]["threadId"]
                  and evidence["turnId"] == j["turnId"] and evidence["packetHash"] == j["packetHash"]
                  and evidence["eof"] is True
                  and type(evidence["exitCode"]) is int and evidence["exitCode"] == 0,
                  "receipt conflict")
            if outcome != "completed":
                self.check_abnormal(j, evidence)
            receipt = dict(attempt=j["attempt"], member=j["member"], envelope=j["envelope"],
                           host=j["hostProof"], **details,
                           processExit=evidence["exitCode"], terminal=evidence)
            s["native"] = {j["attempt"]: receipt}
            j.update(step="ended", phase="received", expected=digest(receipt), transport=trace,
                     tokens=evidence["usage"]["totalTokens"])
            s["nativeTag"] = self.tag(s)
            ds.save(self.db, fd, s, self.verify_key)
            self.committed = j["expected"]

    def check_abnormal(self, j, t):
        fields(t, "threadId turnId status started ended packetHash echoed policy proof eof exitCode usage terminalHash")
        usage = wire.checked_usage(t["usage"])
        check(not self.legacy and t["status"] in ("failed", "interrupted")
              and t["policy"] == wire.EXCEPTION_POLICY and t["proof"] == wire.ABNORMAL_PROOF
              and t["echoed"] is True
              and type(t["started"]) is int and type(t["ended"]) is int
              and j["started"] <= t["started"] <= t["ended"] <= j["started"] + TIMEOUT
              and t["ended"] < self.spec["expires"] and usage == t["usage"]
              and usage["inputTokens"] and usage["outputTokens"]
              and 0 < usage["totalTokens"] <= j["tokenReserve"] == LIMIT, "abnormal evidence")

    def settle(self, req, output=False):
        if output:
            self.authorize()
        with self.settlement_lock() as (_, fd):
            s = self.account()
            j = self.job(s, req)
            self.unchanged()
            if not output and j["phase"] in ("fenced", "unknown"):
                return j
            settled = j["phase"] == "settled"
            check(settled or (not output and j["phase"] == "received"), "no receipt")
            r = s["native"][j["attempt"]]
            t = r["terminal"]
            h = r["host"]
            trace = j["transport"]
            abnormal = t["status"] != "completed"
            if abnormal:
                self.check_abnormal(j, t)
                check(not output and r["consumed"] == t["status"] and "audit" not in r
                      and "answerHash" not in r, "accounting only")
            elif output:
                check(r["audit"]["verified"] is True, "semantic dispute")
            check(j["expected"] == digest(r) and r["attempt"] == j["attempt"]
                  and r["member"] == j["member"] and r["envelope"] == j["envelope"]
                  and h == j["hostProof"] and h["isolatedDynamicTools"] is True
                  and h["ephemeral"] is True and h["model"] == wire.MODEL
                  and h["version"] == self.version and (not self.alpha5 or j["cli"] == wire.ALPHA_SHA) and h["effort"] == "medium"
                  and h["tools"] == h["environments"] == h["instructionSources"] == []
                  and h["provider"] == "openai" and h["sandbox"] == "readOnly"
                  and t["packetHash"] == j["packetHash"]
                  and t["threadId"] == h["threadId"] == trace["threadId"]
                  and t["turnId"] == j["turnId"] == trace["turnId"]
                  and t["status"] == trace["terminal"]
                  and trace["terminalHash"] == t["terminalHash"] and trace["phase"] == "receipt"
                  and trace["eof"] is t["eof"] is True
                  and trace["exitCode"] == r["processExit"] == t["exitCode"] == 0
                  and 0 < wire.checked_usage(t["usage"])["totalTokens"] == trace["tokens"]
                  == j["tokens"] <= LIMIT and s["used"] == (j["cost"] if settled else 0)
                  and s.get("nativeTokens") == (j["tokens"] if settled else None), "accounting dispute")
            if output:
                self.validate()
                signal, remove, after, advice = r["audit"].pop("codes")
                r["audit"]["independent"] = dict(signal=wire.SIGNALS[signal], remove=remove,
                                                after=wire.SIGNALS[after], advice=wire.ADVICE[advice])
                return r
            if settled:
                return j
            s["nativeTokens"] = j["tokens"]
            s["used"] += j["cost"]
            j.update(phase="settled", released=True, usage=j["cost"], fee="unknown",
                     result=t["status"] if abnormal else "review")
            s["nativeTag"] = self.tag(s)
            def durable():
                self.verify_key()
                self.unchanged()
            ds.save(self.db, fd, s, durable)
            return j

    def call(self, method, req):
        # No generic command forwarding. Even inherited local execute cannot be selected here.
        fields(req, "attempt")
        if method in ("collect", "output"):
            return self.settle(req, method == "output")
        check(method in ("status", "cancel"), "disabled")
        return super().call(method, req)


def command(root, method, attempt, approval=None, *, alpha5=False):
    c = Native(root, alpha5=alpha5)
    req = dict(attempt=attempt)
    if method == "preflight":
        check(approval is None, "preflight takes no ticket")
        return c.preflight(req)
    if method == "inspect":
        cli = c.client_hash()
        ticket = c.approve_hash(req, cli)
        return dict(cli=cli, confirm=ticket, attempt=attempt, model=wire.MODEL, effort="medium",
                    timeoutSeconds=TIMEOUT, tokenReviewLimit=LIMIT, expires=c.spec["expires"],
                    seat=c.member(), pool=c.pool.view(), packet=c.prompt)
    if method == "send-once":
        check(type(approval) is str and approval.startswith("--authorize-one="), "explicit opt-in")
        return c.send_once(req, approval.split("=", 1)[1])
    if method in ("draining", "retired"):
        c.call("status", req)
        return c.supply(method, dict(op="native-"+method, revision=c.pool.view()["poolRevision"]))
    return c.call(method, req)


def main():
    try:
        args = sys.argv[1:]
        alpha5 = args[:1] == [wire.ALPHA_FLAG]
        if alpha5:
            args = args[1:]
        check(3 <= len(args) <= 4, "usage")
        root, method, attempt = args[:3]
        check((len(args) == 4) == (method == "send-once"), "confirmation")
        answer = command(root, method, attempt, args[3] if len(args) == 4 else None, alpha5=alpha5)
    except Exception as exc:
        message = str(exc) if isinstance(exc, ds.Denied) else "unavailable"
        if "preflight" in sys.argv:
            # Never propagate server text or filesystem diagnostics from the probe.
            safe = {"unapproved binary", "signature or binary changed", "CLI changed",
                    "CLI version", "host isolation", "thread isolation", "wrong startup thread",
                    "unexpected startup event", "unexpected shutdown", "unconfirmed shutdown",
                    "wrong client domain", "no fresh intent", "timeout", "transport", "RPC rejected"}
            message = message if message in safe else "preflight rejected"
        print(json.dumps(dict(error=message)))
        return 2
    print(json.dumps(answer))
    return 0


if __name__ == "__main__":
    sys.exit(main())
