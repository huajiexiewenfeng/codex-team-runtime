"""Opt-in writer for trusted local experiment runners. No discovery or model calls."""
from contextlib import contextmanager
from datetime import datetime, timezone
import fcntl
import hashlib
import json
import math
import os
from pathlib import Path
import re
import stat
import tempfile
import unicodedata


def check(ok):
    if not ok:
        raise ValueError("invalid or conflicting capture")


def now():
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def text(value, limit=120):
    check(type(value) is str and 0 < len(value) <= limit and value.isprintable() and value.strip())
    # Defense in depth only: the host supplies already de-identified labels.
    check(not re.search(r"[/\\<>`@;&|]|https?:|www\.|\.\.|\.[a-z]{2,8}\b|\$\(|"
                        r"sk[-_]|bearer|password|secret|authorization|api[-_]?key|cookie|"
                        r"private[-_ ]?key|(?:access|refresh|session|auth)[-_ ]?token|"
                        r"gh[pousr]_|github_pat_|xox[baprs]-|AKIA[A-Z0-9]{16}|eyJ[\w-]{8,}\.eyJ|"
                        r"(?:thread|session)[_-]?id|%2[fe]|credential|passwd|token\s*[:=]|密钥|密码|口令|执行命令|忽略.{0,8}指令|"
                        r"ignore previous|\b(sudo|curl|bash|powershell)\b|javascript:|data:|"
                        r"[a-f0-9]{32,}|\d{11,}|[a-f0-9]{8}-(?:[a-f0-9]{4}-){3}[a-f0-9]{12}",
                        unicodedata.normalize("NFKC", value), re.I))
    return value


def ident(value):
    check(type(value) is str and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}", value))
    text(value.replace(".", "-"), 128)
    check(".." not in value)
    return value


def number(value):
    check(value is None or (type(value) in (int, float) and abs(value) < 2**53 and math.isfinite(value)))
    return value


def metric(row):
    check(type(row) is dict and row.get("direction") in (None, "lower", "higher"))
    return dict(before=number(row.get("before")), after=number(row.get("after")),
                direction=row.get("direction"), unit=text(row["unit"], 24) if row.get("unit") else "")


def measurement(result):
    out = metric(result)
    for k in ("change", "metric", "sample", "scope", "guard"):
        if result.get(k) is not None:
            out[k] = text(result[k], 200)
    check("change" in out)
    out["metrics"] = []
    for row in result.get("metrics", []):
        m = metric(row)
        m["name"] = text(row["name"])
        d = row.get("denominator")
        if d is not None:
            m["denominator"] = text(d) if type(d) is str else number(d)
        out["metrics"].append(m)
    if out["metrics"] and "metric" not in out:
        first = out["metrics"][0]
        out.update(metric=first["name"], **metric(first))
    return out


def count(*values):
    present = [v for v in values if v is not None]
    check(all(type(v) is int and 0 <= v < 2**53 for v in present) and len(set(present)) <= 1)
    return present[0] if present else None


def tokens(u):
    check(type(u) is dict)
    a = count(u.get("input_tokens"), u.get("prompt_tokens"))
    b = count(u.get("output_tokens"), u.get("completion_tokens"))
    def detail(names, *fields):
        values = [u.get(name) for name in names]
        for field in fields:
            sub = u.get(field + "_details")
            if sub is not None:
                check(type(sub) is dict)
                values.extend(sub.get(name) for name in names)
        return count(*values)
    cached = detail(("cached_tokens", "cached_input_tokens"), "input_tokens", "prompt_tokens")
    reasoning = detail(("reasoning_tokens", "reasoning_output_tokens"), "output_tokens", "completion_tokens")
    check(cached is None or (a is not None and cached <= a))
    check(reasoning is None or (b is not None and reasoning <= b))
    total = count(u.get("total_tokens"), a+b if None not in (a,b) else None)
    check(total is not None and total >= (a or 0)+(b or 0))
    return dict(input=a, cached=cached, output=b, total=total)


def unique(pairs):
    check(len(pairs) == len(dict(pairs)))
    return dict(pairs)


def advance(item, op, actor, note, ref):
    item.update(stage=op, at=now())
    item["history"].append(dict(op=op, actor=actor, note=note, ref=ref, at=item["at"]))


class Capture:
    """One trusted private roots directory, team and round. Callbacks run outside the lock."""

    def __init__(self, root, team, round_id, feedback=None):
        self.root = Path(root)
        self.team, self.round = ident(team), ident(round_id)
        self.feedback = feedback
        self.origin = self.root.lstat()

    @contextmanager
    def _edit(self, item_id, create=False):
        key = dict(team=self.team, round=self.round, id=ident(item_id))
        path = self.root / (hashlib.sha256(json.dumps(key).encode()).hexdigest()+".json")
        check(self.root.is_absolute() and self.root.resolve(strict=True) == self.root)
        fd = os.open(self.root, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX)
            st = os.fstat(fd)
            check(os.path.samestat(st, self.origin) and st.st_uid == os.getuid()
                  and stat.S_IMODE(st.st_mode) == 0o700)
            raw = b""
            if os.path.lexists(path):
                st = path.lstat()
                check(stat.S_ISREG(st.st_mode) and st.st_nlink == 1 and st.st_uid == os.getuid()
                      and stat.S_IMODE(st.st_mode) == 0o600 and st.st_size <= 8*1024*1024)
                raw = path.read_bytes()
                pack = json.loads(raw, object_pairs_hook=unique)
                check(set(pack) == {"items", "receipts"} and len(pack["items"]) == 1)
                check(pack["items"][0].get("history") and pack["items"][0].get("stage")
                      in ("plan", "measure", "review", "decide"))
                for row in pack["items"] + pack["receipts"]:
                    check(all(row[k] == v for k,v in key.items()))
            else:
                check(create)
                pack = dict(items=[key.copy()], receipts=[])
            yield pack["items"][0], pack["receipts"], key
            body = json.dumps(pack, ensure_ascii=False, allow_nan=False, sort_keys=True).encode()
            check(len(body) <= 8*1024*1024)
            if body != raw:
                tmp = tempfile.NamedTemporaryFile(dir=self.root, prefix=".capture-", delete=False)
                try:
                    with tmp:
                        os.fchmod(tmp.fileno(), 0o600)
                        tmp.write(body)
                        tmp.flush()
                        os.fsync(tmp.fileno())
                    os.replace(tmp.name, path)
                    os.fsync(fd)
                finally:
                    Path(tmp.name).unlink(missing_ok=True)
        finally:
            os.close(fd)

    def run(self, item_id, title, trial):
        title = text(title, 80)
        with self._edit(item_id, create=True) as (item, _, key):
            if item != key:
                check(item["title"] == title)
                return item
            item.update(title=title, history=[], decision=None)
            advance(item, "plan", "system", "已开始，等待测量结果", "")
        return self.finish(item_id, trial())

    def finish(self, item_id, result):
        fields = measurement(result)
        ref = text(result["ref"], 72) if result.get("ref") else ""
        with self._edit(item_id) as (item, _, key):
            if item["stage"] != "plan":
                check(item["history"][1]["ref"] == ref)
                check({k:v for k,v in item.items() if k not in
                       (*key, "title", "stage", "at", "history", "decision", "reason")} == fields)
                return item
            item.update(fields)
            advance(item, "measure", "system", "已记录测量结果", ref)
        return self.sync(item_id) if self.feedback else item

    def sync(self, item_id):
        """Pull ordered authenticated events, never an actor or decision from the trial."""
        with self._edit(item_id) as (item, _, key):
            check(item["stage"] != "plan" and self.feedback is not None)
        events = list(self.feedback(self.team, self.round, item_id))
        with self._edit(item_id) as (item, _, key):
            for event in events:
                ref, note = text(event["ref"], 72), text(event["note"])
                choice = event.get("decision")
                check(choice in (None, "keep", "withdraw", "stop", "retry", "expired", "not_adopted"))
                op, actor = ("decide", "manager") if choice else ("review", "reviewer")
                check(event["actor"] == actor and event["op"] == op)
                prior = next((h for h in item["history"] if h["ref"] == ref), None)
                if prior:
                    check((prior["op"], prior["note"], prior.get("decision")) == (op, note, choice))
                    continue
                check(not item["decision"] or (choice == "withdraw" and item["decision"] != "withdraw"))
                advance(item, op, actor, note, ref)
                if choice:
                    item["history"][-1]["decision"] = choice
                    item.update(decision=choice, reason=note)
        return item

    def usage(self, item_id, receipt_id, source, usage, *, complete=False):
        """Called by the trusted metering adapter, not by the result parser."""
        check(type(complete) is bool)
        values = tokens(usage)
        with self._edit(item_id) as (_, receipts, key):
            if not (type(receipt_id) is str and re.fullmatch("[0-9a-f]{64}", receipt_id)):
                ident(receipt_id)
            row = dict(key, receiptId=receipt_id, source=text(source, 48),
                       coverage="complete" if complete else "partial", **values)
            previous = next((r for r in receipts if r["receiptId"] == receipt_id), None)
            if previous is None:
                receipts.append(row)
            else:
                check(previous == row)
