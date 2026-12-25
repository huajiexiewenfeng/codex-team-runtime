"""Local foreground inference. Only operator-owned configuration selects a port."""
from contextlib import contextmanager
import fcntl
import hashlib
import http.client
import json
import os
from pathlib import Path
import re
import stat
import time

_ROLES = ("ceo", "liaison")


class LocalModelError(RuntimeError):
    pass


def _require(ok):
    if not ok:
        raise ValueError()


def _private(path, directory=False):
    info = path.lstat()
    _require(info.st_uid == os.getuid() and not info.st_mode & 0o077)
    if directory:
        _require(stat.S_ISDIR(info.st_mode))
    else:
        _require(stat.S_ISREG(info.st_mode) and info.st_nlink == 1)


def _config(home):
    _require(home.is_absolute() and home.resolve() == home)
    _private(home, True)
    cfg = home / "models.json"
    _private(cfg)
    roles = json.loads(cfg.read_text(encoding="utf8"))
    _require(set(roles) == set(_ROLES))
    for r in roles.values():
        _require(set(r) - {"instance_model"} == {"port", "model", "alias", "key_file"})
        if "instance_model" in r:
            part = r"[A-Za-z0-9][A-Za-z0-9_.-]{0,79}"
            _require(re.fullmatch(rf"{part}(?:/{part})?(?::{part})?", r["instance_model"]))
        _require(type(r["port"]) is int and 0 < r["port"] <= 65535)
        _require(Path(r["key_file"]).is_absolute())
        for name in ("model", "alias"):
            _require(re.fullmatch(r"[A-Za-z0-9_.-]{1,128}", r[name]))
    _require(len({r["port"] for r in roles.values()}) == 2)
    return roles


def _request(port, key, payload=None):
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5 if payload is None else 180)
    headers = {"Authorization": "Bearer " + key, "Content-Type": "application/json"}
    try:
        if payload is None:
            conn.request("GET", "/status", headers=headers)
        else:
            conn.request("POST", "/v1/chat/completions", json.dumps(payload).encode(), headers)
        with conn.getresponse() as res:
            _require(res.status == 200)
            raw = res.read(4194305)
            _require(len(raw) <= 4194304 and res.length in (None, 0))
            return json.loads(raw)
    finally:
        conn.close()


def _splash_busy(s):
    """Splash v8 requests contains lifetime counters, not the live queue."""
    _require(isinstance(s["requests"], dict))
    active = s["active_requests"]
    _require(isinstance(active, list) or type(active) is int and active >= 0)
    admission, scheduler, weights = s["admission"], s["scheduler"], s["weights"]
    switches = (s["ready"], admission["draining"], weights["restoring"], weights["released"])
    _require(all(type(v) is bool for v in switches))
    counts = [admission[k] for k in ("waiting", "waiting_memory", "waiting_concurrency",
                                     "held_behind_refusal", "restoring", "suspended")]
    counts.extend(scheduler[k] for k in ("queued", "waiting_resources", "waiting_prefix",
                                         "prefilling", "decoding", "waiting_mask"))
    if "frontend" in s:
        counts.extend(s["frontend"][k] for k in ("active", "waiting"))
    _require(all(type(v) is int and v >= 0 for v in counts))
    return bool(active) or not s["ready"] or any(switches[1:]) or any(counts)


def _probe(r):
    path = Path(r["key_file"])
    _private(path)
    key = path.read_text(encoding="ascii").strip()
    _require(re.fullmatch(r"[!-~]{1,4096}", key))
    s = _request(r["port"], key)
    _require(isinstance(s, dict) and not s.get("error"))
    flags = []
    allowed = (r["model"], r["alias"])
    if type(s.get("schema_version")) is int and s["schema_version"] == 8:
        flags.append(_splash_busy(s))
        if "instance_model" in r:
            _require(s["instance"]["model"] == r["instance_model"])
            allowed += (r["instance_model"],)
        s = {k: v for k, v in s.items() if k != "requests"}
    has_activity = False
    for field in ("active_requests", "running_requests", "pending_requests",
                  "queued_requests", "waiting_requests", "requests_running",
                  "requests_waiting", "num_running", "num_waiting", "in_flight",
                  "active", "processing", "busy", "requests", "current_requests"):
        if field in s:
            value = s[field]
            _require(isinstance(value, (list, dict)) or isinstance(value, int) and value >= 0)
            flags.append(bool(value))
            has_activity |= field not in ("queued_requests", "waiting_requests",
                                          "pending_requests", "requests_waiting", "num_waiting")
    if "status" in s:
        status = s["status"]
        _require(status in ("busy", "processing", "idle", "ready", "ok", "running", "healthy"))
        if status in ("busy", "processing", "idle"):
            flags.append(status != "idle")
    _require(has_activity or any(flags) or s.get("status") == "idle")
    return key, any(flags), allowed


def health(home):
    try:
        roles = _config(Path(home))
        return {role: {"model": r["model"], "busy": _probe(r)[1]}
                for role, r in roles.items()}
    except Exception:
        raise LocalModelError("本地配置或状态不可核验") from None


@contextmanager
def _file(path):
    fd = os.open(path, os.O_CREAT | os.O_APPEND | os.O_WRONLY | os.O_NOFOLLOW |
                 os.O_NONBLOCK, 0o600)
    with os.fdopen(fd, "ab", buffering=0) as f:
        _private(path)
        _require(os.fstat(fd).st_ino == path.stat().st_ino)
        yield f


def chat(home, role, system, prompt, *, max_tokens=4096):
    """Return only a complete visible answer. No retries or tool execution."""
    try:
        home = Path(home)
        _require(role in _ROLES and type(max_tokens) is int and max_tokens > 0)
        _require(all(isinstance(t, str) for t in (system, prompt)))
        r = _config(home)[role]
        with _file(home / (".model-%d.lock" % r["port"])) as lock:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            key, busy, allowed = _probe(r)
            if busy:
                raise BlockingIOError()
            payload = dict(model=r["model"], stream=False, max_tokens=max_tokens,
                           reasoning_effort="none", temperature=0,
                           messages=[dict(role="system", content=system),
                                     dict(role="user", content=prompt)])
            start = time.monotonic_ns()
            data = _request(r["port"], key, payload)
            elapsed = time.monotonic_ns() - start
            _require(not data.get("error") and data["model"] in allowed)
            choice, = data["choices"]
            msg = choice["message"]
            _require(choice["finish_reason"] == "stop" and msg["role"] == "assistant"
                     and not any(msg.get(k) for k in ("tool_calls", "function_call", "refusal")))
            answer = msg["content"].strip()
            _require(answer and key not in answer and not re.search(
                r"<\s*/?\s*(?:think|thinking|reasoning|tool_call)\b|<\|(?:channel|tool)", answer, re.I))
            usage = data.get("usage") or {}
            record = dict(at_ns=time.time_ns(), role=role, requested=r["model"],
                          model=data["model"], elapsed_ns=elapsed,
                          answer_sha256=hashlib.sha256(answer.encode()).hexdigest(),
                          usage={k: usage[k] for k in ("prompt_tokens", "completion_tokens",
                                                       "total_tokens")
                                 if type(usage.get(k)) is int and usage[k] >= 0})
            line = (json.dumps(record) + "\n").encode()
            with _file(home / "model-usage.jsonl") as log:
                _require(log.write(line) == len(line))
                os.fsync(log)
            return answer
    except BlockingIOError:
        raise LocalModelError("本地模型忙，本次让路") from None
    except Exception:
        raise LocalModelError("本地模型状态或回答不可核验，本次停止") from None
