"""Private single-turn Codex stdio client. No resume, tool answers or fallbacks."""
from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import select
import subprocess
import sys
import tempfile
import time
from uuid import UUID

from .discovery import check, digest, encode, ident
from .discovery_front import unique

CLI = Path("/Applications/ChatGPT.app/Contents/Resources/codex-cli/CodexCLI.app/Contents/MacOS/codex")
MODEL = "gpt-6-sol"
VERSION = "0.179.0"
ALPHA_VERSION = "0.180.0-alpha.5"
ALPHA_SHA = "c68f403062f1cba98f8ea05f9162a318b3adc9097001ebf02ed71a58e5c42b36"
ALPHA_REQUIREMENT = ('identifier "codex" and anchor apple generic and '
                     'certificate leaf[subject.OU] = "2DC432GLL2" and '
                     'certificate leaf[subject.CN] = "Developer ID Application: OpenAI OpCo, LLC (2DC432GLL2)"')
ALPHA_FLAG = "--mac-alpha5"
POLICY = "native-rate-v4"
EXCEPTION_POLICY = "native-rate-v4-abnormal-1"
ABNORMAL_PROOF = "single-usage-consistent-start-v2"
TOKEN_LIMIT = 16384
EOF = object()
USAGE_KEYS = ("inputTokens", "outputTokens", "totalTokens", "cachedInputTokens", "reasoningOutputTokens")


def checked_usage(u):
    check(all(type(u[k]) is int and 0 <= u[k] < 2**63 for k in USAGE_KEYS)
          and u["inputTokens"] + u["outputTokens"] == u["totalTokens"]
          and u["cachedInputTokens"] <= u["inputTokens"]
          and u["reasoningOutputTokens"] <= u["outputTokens"], "usage")
    return {k: u[k] for k in USAGE_KEYS}


def event_kind(msg):
    # Never copy server text, unrecognized method names or account fields to the ledger.
    if not isinstance(msg, dict):
        return "malformed"
    if "id" in msg:
        return "request" if "method" in msg else "response"
    name = msg.get("method")
    if not isinstance(name, str):
        return "malformed"
    if name in ("item/started", "item/completed"):
        p = msg.get("params")
        item = p.get("item") if isinstance(p, dict) else None
        kind = item.get("type") if isinstance(item, dict) else None
        return kind if kind in ("userMessage", "agentMessage", "reasoning") else "unsupported-item"
    if name in ("turn/started", "turn/completed", "thread/started", "thread/status/changed",
                "thread/tokenUsage/updated", "thread/settings/updated", "thread/closed",
                "model/rerouted", "error", "skills/changed", "remoteControl/status/changed"):
        return name
    return "metadata" if name.startswith("account/") else "other"


# Closed 0.179.0 PlanType enumeration minus unknown. Never infer entitlement from it.
KNOWN_PLANS = frozenset({
    "free", "go", "plus", "pro", "prolite", "promax", "team", "self_serve_business_prolite",
    "self_serve_business_usage_based", "business", "ent26", "hc_consumption", "law", "finserv",
    "enterprise_cbp_automation", "enterprise_cbp_usage_based", "enterprise", "edu", "edu_plus",
    "edu_pro", "sci", "sci_plus",
})
SIGNALS = ("supports", "against", "unknown")
ADVICE = ("more-known", "audit-missing", "repeat-sample", "stable")
SCHEMA = dict(type="object", additionalProperties=False, required=["signal", "remove", "after", "advice"],
              properties=dict(signal=dict(type="string", enum=SIGNALS),
                              remove=dict(type="integer"), after=dict(type="string", enum=SIGNALS),
                              advice=dict(type="string", enum=ADVICE)))
RULE = ("Independent binary-rate audit. No tools. Rows [group,value], group 0=A 1=B, null missing. "
        "high=group tested above other. If either known count < minKnown report unknown. "
        "Compute worst and best gap of high minus other positive rates over all missing assignments. "
        "supports if worst >= minGapBps/10000, against if best < threshold, otherwise unknown. "
        "Find one zero-based known row whose deletion changes signal, report remove and after. "
        "If none use -1 and original signal. Choose advice more-known, audit-missing, repeat-sample "
        "or stable. Output only the schema JSON.\n")


def packet(plan, rows):
    return RULE + encode(dict(high=int(plan["direction"] == "B>A"), minKnown=plan["minKnown"],
                              minGapBps=plan["minGapBps"],
                              rows=[[int(r["group"] == "B"), r["value"]] for r in rows])).decode()


def identity(value):
    check(type(value) is str and str(UUID(value)) == value and UUID(value).version == 7, "native id")
    return value


def start(cwd):
    return dict(model=MODEL, modelProvider="openai", allowProviderModelFallback=False,
                baseInstructions="Only evaluate the given numeric audit.",
                developerInstructions="No tools. Reply with JSON only.", environments=[],
                config=dict(model_reasoning_effort="medium", web_search="disabled"),
                cwd=cwd, ephemeral=True, isolatedDynamicTools=True, dynamicTools=[],
                sandbox="read-only", approvalPolicy="never", selectedCapabilityRoots=[])


def check_thread(t, cwd, *, alpha5=False):
    check(t.get("ephemeral") is True and t.get("modelProvider") == "openai"
          and t.get("model") == MODEL and t.get("reasoningEffort") in (None, "medium")
          and t.get("environments") == [] and t.get("cwd") == cwd
          and t.get("cliVersion") == (ALPHA_VERSION if alpha5 else VERSION) and t.get("turns") == [] and t.get("preview") == ""
          and not any(t.get(k) for k in ("path", "parentThreadId", "forkedFromId", "attachedToThreadId"))
          and all(t.get(k, []) == [] for k in ("dynamicTools", "tools", "instructionSources")),
          "thread isolation")
    return identity(t["id"])


def verify(response, cwd, *, alpha5=False):
    t = response["thread"]
    tid = check_thread(t, cwd, alpha5=alpha5)
    check(all(response.get(k, []) == [] for k in ("environments", "dynamicTools", "tools",
                                                   "selectedCapabilityRoots", "instructionSources"))
          and response.get("isolatedDynamicTools") is True and t["ephemeral"] is True
          and response["model"] == MODEL and response["reasoningEffort"] == "medium"
          and response["modelProvider"] == t["modelProvider"] == "openai"
          and response["approvalPolicy"] == "never"
          and response["sandbox"]["type"] == "readOnly"
          and response["sandbox"].get("networkAccess", False) is False
          and response["cwd"] == cwd, "host isolation")
    return dict(threadId=tid, environments=[], instructionSources=[], sandbox="readOnly", model=MODEL, provider="openai", effort="medium",
                isolatedDynamicTools=True, tools=[], ephemeral=True, version=t["cliVersion"],
                startupHash=digest(response), requestHash=digest(start(cwd)))


def _file_hash():
    check(sys.platform == "darwin" and CLI.resolve(strict=True) == CLI and os.access(CLI, os.X_OK),
          "official CLI unavailable")
    sha = hashlib.sha256()
    with CLI.open("rb") as f:
        for chunk in iter(lambda: f.read(1048576), b""):
            sha.update(chunk)
    return sha.hexdigest()


def binary_hash():
    value = _file_hash()
    check(value != ALPHA_SHA, "explicit alpha domain required")
    return value


def alpha_hash():
    check(_file_hash() == ALPHA_SHA, "unapproved binary")
    verified = subprocess.run(["/usr/bin/codesign", "--verify", "--strict", "-R="+ALPHA_REQUIREMENT,
                               str(CLI)], env={}, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                              stderr=subprocess.DEVNULL, timeout=10)
    check(verified.returncode == 0 and _file_hash() == ALPHA_SHA, "signature or binary changed")
    return ALPHA_SHA


class Wire:
    def __init__(self, proc, deadline, *, probe_only=False):
        self.outbound = iter(("initialize", "initialized", "thread/start") +
                             (() if probe_only else ("turn/start",)))
        self.proc, self.deadline = proc, deadline
        self.pending = b""
        self.left = 4_000_000
        self.eof = False
        self.exit_code = None

    def send(self, message):
        expected = next(self.outbound, None)
        check(expected and message.get("method") == expected, "outbound sequence")
        data = encode(message) + b"\n"
        check(len(data) <= 8192, "request size")
        fd = self.proc.stdin.fileno()
        os.set_blocking(fd, False)
        while data:
            check(time.monotonic() < self.deadline, "timeout")
            check(select.select([], [fd], [], max(0, self.deadline-time.monotonic()))[1], "write timeout")
            data = data[os.write(fd, data):]

    def read(self, draining=False):
        check(time.monotonic() < self.deadline, "timeout")
        fd = self.proc.stdout.fileno()
        while b"\n" not in self.pending:
            check(time.monotonic() < self.deadline, "timeout")
            check(select.select([fd], [], [], max(0, self.deadline-time.monotonic()))[0], "timeout")
            chunk = os.read(fd, 65536)
            if not chunk and draining and not self.pending:
                return EOF
            self.left -= len(chunk)
            check(chunk and self.left >= 0 and len(self.pending) < 524288, "transport")
            self.pending += chunk
        line, self.pending = self.pending.split(b"\n", 1)
        return json.loads(line, object_pairs_hook=unique)


    def finish(self):
        # EOF on stdin requests shutdown. Drain stdout before wait to avoid a full pipe.
        self.proc.stdin.close()
        self.deadline = time.monotonic() + 5
        while True:
            message = self.read(draining=True)
            if message is EOF:
                self.eof = True
                break
            yield message
        self.exit_code = self.proc.wait(timeout=max(0, self.deadline-time.monotonic()))
        check(self.exit_code == 0, "server exit")


@contextmanager
def official(expected, seconds, *, alpha5=False, probe_only=False):
    check(type(alpha5) is bool and type(probe_only) is bool, "profile")
    check((alpha_hash() if alpha5 else binary_hash()) == expected, "CLI changed")
    with tempfile.TemporaryDirectory() as tmp:
        cwd = str(Path(tmp).resolve())
        # Auth belongs to the official application. Never pass tokens, proxy or provider overrides.
        env = dict(PATH="/usr/bin:/bin", HOME=str(Path.home()))
        args = [str(CLI), "app-server", "--listen", "stdio://"]
        with subprocess.Popen(args, stdin=subprocess.PIPE, stdout=subprocess.PIPE, bufsize=0,
                              stderr=subprocess.DEVNULL, cwd=cwd, env=env) as child:
            try:
                stream = Wire(child, time.monotonic()+seconds, probe_only=probe_only)
                yield stream, cwd
                if not child.stdin.closed:
                    child.stdin.close()
                    check(child.wait(timeout=5) == 0, "server exit")
            finally:
                if child.poll() is None:
                    child.kill()
                    child.wait()


def notification(msg):
    return (isinstance(msg, dict) and set(msg) <= {"method", "params", "jsonrpc", "emittedAtMs"}
            and msg.get("jsonrpc", "2.0") == "2.0"
            and ("emittedAtMs" not in msg or
                 (type(msg["emittedAtMs"]) is int and msg["emittedAtMs"] >= 0)))


def metadata(msg, tid=None, turn_id=None, ending=False, startup=None):
    check(notification(msg), "no server requests")
    m, p = msg.get("method"), msg.get("params")
    check(isinstance(p, dict), "event shape")
    if m == "account/updated":
        # Same-owner initial routing only. No lookup, logging, or change to the frozen job.
        check(type(p) is dict and set(p) == {"reason", "authMode", "planType"}
              and p["reason"] == "workspaceRoutingReady" and p["authMode"] == "chatgpt"
              and type(p["planType"]) is str and p["planType"] in KNOWN_PLANS, "routing metadata")
        return True
    if m == "skills/changed":
        # Global invalidation only. This isolated client never looks up or reloads skills.
        check(type(p) is dict and not p, "unexpected skills payload")
        return True
    if m == "remoteControl/status/changed":
        check(p.get("status") == "disabled" and set(p) <= {
            "status", "serverName", "installationId", "environmentId"}, "remote control")
        return True
    if m == "account/rateLimits/updated" and turn_id:
        check(set(p) == {"rateLimits"} and isinstance(p["rateLimits"], dict), "quota metadata")
        return True
    check(tid and p.get("threadId") == tid and p.get("turnId", turn_id) == turn_id,
          "foreign notification")
    if m == "thread/status/changed":
        status = p["status"]
        check(status["type"] in (("idle", "notLoaded") if ending else ("idle", "active"))
              and status.get("activeFlags", []) == [], "unsafe status")
    elif m == "thread/settings/updated":
        current = p["threadSettings"]
        collab = current["collaborationMode"]
        settings = collab["settings"]
        check(startup and current["model"] == settings["model"] == MODEL
              and current["modelProvider"] == "openai" and current["effort"] == "medium"
              and current.get("environments") == [] and current["cwd"] == startup["cwd"]
              and current["sandboxPolicy"] == startup["sandbox"]
              and current["approvalPolicy"] == "never" and collab["mode"] == "default"
              and settings.get("reasoning_effort") in (None, "medium")
              and settings.get("developer_instructions") in (None, start(current["cwd"])["developerInstructions"])
              and current.get("multiAgentMode", "explicitRequestOnly") == "explicitRequestOnly"
              and all(current.get(k) == startup.get(k) for k in (
                  "activePermissionProfile", "approvalsReviewer", "serviceTier"))
              and all(current.get(k, []) == [] for k in (
                  "instructionSources", "tools", "dynamicTools", "selectedCapabilityRoots")),
              "changed settings")
    elif m == "thread/readState/changed":
        state = p["readState"]
        pos = state.get("firstUnread")
        check(type(state["revision"]) is str and (pos is None or pos == {"type": "threadStart"}
              or (turn_id and pos == {"type": "turn", "turnId": turn_id})), "read state")
    elif m == "thread/closed" and ending:
        check(set(p) == {"threadId"}, "closed notification")
    elif m == "turn/moderationMetadata":
        check(turn_id and p.get("turnId") == turn_id and "metadata" in p, "moderation scope")
    elif m == "model/safetyBuffering/updated":
        check(turn_id and p.get("turnId") == turn_id and p["model"] == MODEL
              and not p.get("fasterModel"), "model change")
    else:
        return False
    return True


def _handshake(io, cwd, trace, receive, alpha5):
    check(type(alpha5) is bool, "profile")
    def request(i, method, params):
        trace["phase"] = method
        io.send(dict(id=i, method=method, params=params))

    def announce(msg):
        check(notification(msg) and msg["method"] == "thread/started"
              and not announcements, "thread announcement")
        announcements.append(check_thread(msg["params"]["thread"], cwd, alpha5=alpha5))

    def response(i):
        while True:
            msg = receive()
            if "id" in msg:
                check(type(msg["id"]) is int and msg["id"] == i and "method" not in msg
                      and "error" not in msg, "RPC rejected")
                return msg["result"]
            if msg.get("method") == "thread/started" and i == 2:
                announce(msg)
            else:
                check(i == 2 and metadata(msg), "unexpected startup event")

    announcements = []
    request(1, "initialize", dict(clientInfo=dict(name="rate_audit", version="1.0.0"),
                                  capabilities=dict(experimentalApi=True)))
    hello = response(1)
    check(hello.get("userAgent", "").split(" ")[0] == "rate_audit/" + (ALPHA_VERSION if alpha5 else VERSION), "CLI version")
    io.send(dict(method="initialized"))
    request(2, "thread/start", start(cwd))
    startup = response(2)
    proof = verify(startup, cwd, alpha5=alpha5)
    tid = proof["threadId"]
    trace.update(phase="announcement", threadId=tid)
    while not announcements:
        msg = receive()
        if msg.get("method") == "thread/started":
            announce(msg)
        else:
            check(metadata(msg, tid, startup=startup), "unexpected startup event")
    check(announcements == [tid], "wrong startup thread")
    return proof, startup


def preflight(io, cwd):
    # No prompt, job or turn capability is supplied to this path.
    proof, startup = _handshake(io, cwd, {}, io.read, True)
    for event in io.finish():
        check(metadata(event, proof["threadId"], ending=True, startup=startup), "unexpected shutdown")
    check(io.eof is True and type(io.exit_code) is int and io.exit_code == 0, "unconfirmed shutdown")
    return dict(status="verified", version=proof["version"], isolated=True, turnStarted=False)


def exchange(io, cwd, prompt, bind, started, trace=None, *, alpha5=False):
    trace = {} if trace is None else trace

    def receive():
        trace["event"] = "read"
        msg = io.read()
        trace["event"] = event_kind(msg)
        return msg

    def scoped(t):
        return (t.get("threadId", tid) == tid and t.get("modelProvider", "openai") == "openai"
                and t.get("reasoningEffort", "medium") == "medium"
                and all(t.get(k, []) == [] for k in ("tools", "dynamicTools", "environments",
                                                     "instructionSources", "selectedCapabilityRoots")))

    # Only the abnormal branch consumes these constraints. A second source
    # is ambiguous even when its numbers happen to agree with the usage event.
    def extra_usage(value):
        if type(value) is list:
            return any(extra_usage(item) for item in value)
        if type(value) is dict:
            return any("usage" in key.lower() or "tokens" in key.lower() or extra_usage(item)
                       for key, item in value.items())
        return False

    def consistent_turn(t, begin, end):
        allowed = {"id", "threadId", "status", "items", "startedAt", "completedAt",
                   "durationMs", "error", "model", "modelProvider", "reasoningEffort",
                   "effort", "tools", "dynamicTools", "environments", "instructionSources",
                   "selectedCapabilityRoots"}
        if not set(t) <= allowed or t.get("id") != turn_id or not scoped(t) or extra_usage(t):
            return False
        if "startedAt" in t and (type(t["startedAt"]) is not int or t["startedAt"] != begin):
            return False
        if t["status"] == "inProgress":
            return all(t.get(k) is None for k in ("completedAt", "durationMs", "error"))
        duration = t.get("durationMs")
        return duration is None or (type(duration) is int and duration >= 0 and
                                    abs(duration - 1000 * (end - begin)) < 1000)

    echoes = set()
    user_done = set()
    item_kinds = {}
    ambiguous = False
    usage_count = 0
    start_events = []

    def echoed_input(v):
        if v["type"] != "userMessage":
            return
        echoes.add(ident(v["id"]))
        content = v.get("content")
        check(type(content) is list and len(content) == 1 and type(content[0]) is dict
              and set(content[0]) <= {"type", "text", "text_elements"}
              and content[0].get("type") == "text" and content[0].get("text") == prompt
              and content[0].get("text_elements", []) == [], "input echo conflict")

    proof, startup = _handshake(io, cwd, trace, receive, alpha5)
    tid = proof["threadId"]
    bind(proof)
    trace["phase"] = "turn/start"
    io.send(dict(id=3, method="turn/start", params=dict(threadId=tid, input=[dict(type="text", text=prompt)],
                                                       model=MODEL, effort="medium", outputSchema=SCHEMA)))
    early = []
    while True:
        msg = receive()
        if "id" in msg:
            check(type(msg["id"]) is int and msg["id"] == 3 and "method" not in msg
                  and "error" not in msg, "turn denied")
            turn = msg["result"]["turn"]
            turn_id = identity(turn["id"])
            check(turn_id != tid, "turn id")
            trace.update(phase="turn", turnId=turn_id)
            started(turn_id)
            check(turn["status"] == "inProgress" and not turn.get("error")
                  and turn.get("model", MODEL) == MODEL and turn.get("effort", "medium") == "medium",
                  "turn status")
            check(all(v["type"] in ("userMessage", "reasoning", "agentMessage")
                      for v in turn.get("items", [])), "unexpected start")
            ambiguous = (set(msg["result"]) != {"turn"} or not scoped(turn) or
                         any(v["type"] == "agentMessage" for v in turn.get("items", [])))
            for v in turn.get("items", []):
                echoed_input(v)
            break
        check(len(early) < 64, "notifications")
        early.append(msg)
    usage = answer = terminal = None
    items = {}

    def item(v, final):
        nonlocal answer, ambiguous
        kind = v["type"]
        check(kind in ("userMessage", "agentMessage", "reasoning"), "unexpected tool")
        check(type(v.get("id")) is str and v["id"], "item id")
        echoed_input(v)
        ambiguous |= item_kinds.setdefault(v["id"], kind) != kind
        if kind == "agentMessage":
            ambiguous = True
        if final and kind == "userMessage":
            user_done.add(v["id"])
        if final and kind == "agentMessage" and v.get("phase") != "commentary":
            check(not answer or answer == (v["id"], v["text"]), "conflicting answer")
            answer = (ident(v["id"]), v["text"])
            check(type(answer[1]) is str and len(answer[1]) <= 1024, "output size")
        if final:
            items[v["id"]] = kind

    def process(msg):
        nonlocal usage, terminal, ambiguous, usage_count
        trace["event"] = event_kind(msg)
        if isinstance(msg, dict) and msg.get("method") != "thread/tokenUsage/updated":
            ambiguous |= extra_usage(msg.get("params"))
        if metadata(msg, tid, turn_id, terminal is not None, startup):
            return
        m, p = msg.get("method"), msg.get("params")
        if m == "thread/tokenUsage/updated":
            check(p.get("turnId") == turn_id, "usage id")
            u = checked_usage(p["tokenUsage"]["total"])
            last = checked_usage(p["tokenUsage"]["last"])
            check(all(last[k] <= u[k] for k in USAGE_KEYS), "usage conflict")
            check(not usage or all(u[k] >= usage[k] for k in USAGE_KEYS), "usage regression")
            usage_count += 1
            ambiguous |= (terminal is not None or last != u or
                          set(p) != {"threadId", "turnId", "tokenUsage"} or
                          not set(p["tokenUsage"]) <= {"last", "total", "modelContextWindow"} or
                          any(set(p["tokenUsage"][k]) != set(USAGE_KEYS) for k in ("last", "total")))
            usage = u
            trace["tokens"] = u["totalTokens"]
            return
        check(terminal is None, "unexpected trailing event")
        if m in ("turn/started", "turn/completed"):
            t = p["turn"]
            check(t["id"] == turn_id and t.get("model", MODEL) == MODEL
                  and t.get("effort", "medium") == "medium", "foreign turn")
            if m == "turn/completed":
                check(t["status"] in ("completed", "failed", "interrupted"), "terminal status")
                trace.update(phase="terminal", terminal=t["status"], terminalHash=digest(t))
            ambiguous |= not scoped(t) or not set(p) <= {"threadId", "turnId", "turn"}
            if m == "turn/started":
                start_events.append(t)
            if m == "turn/completed" and t["status"] in ("failed", "interrupted"):
                # No agent content, ambiguous attempts or unscoped terminal evidence.
                check(not ambiguous and answer is None and len(start_events) <= 1 and usage_count == 1
                      and type(t.get("items")) is list, "failed turn")
                for v in t["items"]:
                    item(v, True)
                error = t.get("error")
                begin, end = t.get("startedAt"), t.get("completedAt")
                check(not ambiguous and len(echoes) == 1 and echoes == user_done
                      and not set(echoes).intersection((tid, turn_id))
                      and type(begin) is int and type(end) is int and 0 < begin <= end <= int(time.time())
                      and all(consistent_turn(v, begin, end) for v in (turn, *start_events, t))
                      and ((t["status"] == "interrupted" and "error" in t and error is None)
                           or (t["status"] == "failed" and type(error) is dict
                               and type(error.get("message")) is str and error["message"].strip())),
                      "failed turn")
                terminal = t
                return
            check(not t.get("error") and t["status"] == (
                "completed" if m == "turn/completed" else "inProgress"), "failed turn")
            for v in t["items"]:
                item(v, m == "turn/completed")
            if m == "turn/completed":
                check(type(t.get("completedAt")) is int and t["completedAt"] > 0, "completion time")
                terminal = t
        elif m in ("item/started", "item/completed"):
            check(p.get("turnId") == turn_id, "item id")
            item(p["item"], m == "item/completed")
        else:
            ambiguous |= m == "item/agentMessage/delta"
            check(p.get("turnId") == turn_id and m in ("item/agentMessage/delta",
                  "item/reasoning/textDelta", "item/reasoning/summaryTextDelta",
                  "item/reasoning/summaryPartAdded"), "unexpected event")

    while terminal is None:
        process(early.pop(0) if early else receive())
    trace["phase"] = "shutdown"
    for msg in early:
        process(msg)
    trace["event"] = "drain"
    try:
        for msg in io.finish():
            process(msg)
            trace["event"] = "drain"
    finally:
        trace["eof"] = getattr(io, "eof", False) is True
        code = getattr(io, "exit_code", None)
        trace["exitCode"] = code if type(code) is int else None
    check(trace["eof"] and trace["exitCode"] == 0, "unconfirmed shutdown")
    if terminal["status"] != "completed":
        check(not ambiguous and usage_count == 1 and usage and usage["inputTokens"] > 0
              and usage["outputTokens"] > 0 and usage["totalTokens"] <= TOKEN_LIMIT, "abnormal usage")
        trace["phase"] = "receipt"
        return dict(threadId=tid, turnId=turn_id, status=terminal["status"],
                    started=terminal["startedAt"], ended=terminal["completedAt"],
                    packetHash=digest(prompt), echoed=True, policy=EXCEPTION_POLICY, proof=ABNORMAL_PROOF,
                    eof=True, exitCode=0, usage=usage, terminalHash=digest(terminal))
    check(usage and usage["inputTokens"] and usage["outputTokens"] and answer, "incomplete evidence")
    trace["phase"] = "receipt"
    return dict(threadId=tid, turnId=turn_id, status=terminal["status"], ended=terminal["completedAt"],
                packetHash=digest(prompt),
                eof=trace["eof"], exitCode=trace["exitCode"],
                usage=usage, answer=answer[1], itemTypes=sorted(set(items.values())),
                terminalHash=digest(terminal))
