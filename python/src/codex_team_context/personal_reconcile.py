"""Bounded read-only native turn reconciliation. No durable state or delivery."""
import hashlib
import math
import re
from xml.etree import ElementTree
from pathlib import Path
import time
import unicodedata


class _Mismatch(ValueError):
    pass


def require(ok, reason):
    if not ok:
        raise _Mismatch(reason)


def sha(s):
    require(type(s) is str and bool(s.strip()), "invalid_text")
    return hashlib.sha256(s.encode()).hexdigest()


def stamp(x):
    require(type(x) in (int, float) and math.isfinite(x) and 0 < x <= time.time(), "timestamp")
    return x


def meta(row):
    key = sha(row["id"])
    start = stamp(row["startedAt"])
    require(row["error"] is None, "turn_error")
    if row["completedAt"] is None:
        require(row["status"] in ("inProgress", "interrupted"), "unknown_status")
        return None
    end = stamp(row["completedAt"])
    require(row["status"] == "completed" and start <= end, "not_completed")
    return dict(turn=key, startedAt=start, completedAt=end)


def normalized(text):
    return "".join(unicodedata.normalize("NFKC", text).casefold().split())


def classify(row, role, messages, event, proof, threads, order, fixed):
    items = row["items"]
    require(row["itemsView"] == "summary" and len(items) >= 2
            and items[-1]["type"] == "agentMessage", "incomplete_summary")
    first = items[0]
    kind = first["type"]
    if kind == "userMessage":
        block, = first["content"]
        require(block["type"] == "text", "content")
        text = block["text"]
    else:
        require(kind == "functionCallOutput" and first["namespace"] == "codex_app"
                and first["name"] == "send_message_to_thread", "unknown_origin")
        text = first["output"]
    require(all(i["type"] != "userMessage" and not (
        i["type"] == "functionCallOutput" and i.get("name") == "send_message_to_thread")
        for i in items[1:]), "multiple_inputs")
    proof.update(kind=kind, message=sha(text))
    if kind == "userMessage" and messages.get(role) == text:
        return True
    path = normalized(str(event))
    tail = normalized("/".join(event.parts[-2:]))
    envelope = kind == "functionCallOutput" and text.strip().startswith("<codex_delegation>")
    if envelope:
        # No attributes, nested markup, comments, DTD or additional fields.
        require(re.fullmatch(r"\s*<codex_delegation>\s*<source_thread_id>[^<]+</source_thread_id>"
                             r"\s*<input>[^<]+</input>\s*</codex_delegation>\s*", text), "envelope")
        source, payload = ElementTree.fromstring(text.strip())
        text = payload.text
        require(type(text) is str and "<codex_delegation" not in text, "nested")
    body = normalized(text)
    require(body, "empty")
    if path in body or tail in body:
        require(envelope and len(order)==3 and source.text == threads["manager"]
                and role in ("worker","dynamic",order[0]), "event_collision")
        require(re.search(re.escape(str(event)) + r"(?=$|[/\s，。；、：,;])", text), "event_path")
        proof.update(kind="delegation", source=sha(source.text), target=sha(threads[role]),
                     inputDigest=sha(body))
    for msg in fixed:
        template = normalized(msg)
        require(template not in body, "duplicate_message")
        # Reject fragments of the fixed instructions even with a changed event path.
        for part in template.split(path):
            if len(part) >= 12:
                grams = {part[i:i+12] for i in range(len(part)-11)}
                overlap = {body[i:i+12] for i in range(len(body)-11) if body[i:i+12] in grams}
                require(len(overlap)*2 < len(grams), "similar_message")
            elif part:
                require(body != part, "truncated_message")
    return False


def inspect(n, cfg, event, scan, intents, messages, rpc):
    roles = n.ROLES
    threads = cfg["threads"]
    project = str(Path(cfg["lab"]).parents[3])
    require(event.is_absolute() and set(roles) == set(threads) == set(scan["turns"])
            and len(set(threads.values())) == 5 and set(messages) == set(roles[:3])
            and len(set(messages.values())) == 3, "scope")
    order = tuple(intents)
    require(order in (roles[:len(order)], ("liaison","ceo","manager")[:len(order)])
            and len(order) <= 3, "route")
    standard = dict(ceo=cfg["message"], liaison=cfg["liaison_message"], manager=cfg["manager_message"])
    reverse = dict(standard, liaison=cfg["day"]["liaison_first"], ceo=cfg["day"]["ceo_review"])
    require(any(order == route[:len(order)] and messages == {
        k:v.replace("{event}", str(event)) for k,v in template.items()
    } for route, template in ((roles[:3],standard),(("liaison","ceo","manager"),reverse))), "template")
    for msg in messages.values():
        require(msg.count(str(event)) == 1, "message_scope")
    fixed = {v.replace("{event}", str(event)) for t in (standard, reverse) for v in t.values()}
    last = stamp(scan["at"])
    for role, intent in intents.items():
        require(intent["message"] == sha(messages[role]) and intent["target"] == sha(threads[role])
                and set(intent["turns"]) == set(roles) and last <= stamp(intent["at"]), "intent")
        last = intent["at"]

    def heads():
        result = {}
        for role in roles:
            tid = threads[role]
            thread = rpc("thread/read", dict(threadId=tid, includeTurns=False))["thread"]
            require(thread["id"] == tid and thread["cwd"] == project, "identity")
            status = thread["status"]["type"]
            require(status in ("active","idle","notLoaded"), "thread_status")
            row, = rpc("thread/turns/list", dict(threadId=tid, itemsView="notLoaded",
                                                sortDirection="desc", limit=1))["data"]
            result[role] = meta(row)
            if status == "active":
                result[role] = None
        return result

    latest = heads()
    if None in latest.values():
        return {"idle":False}
    chain, matches, seen = {}, {}, set()
    for role in roles:
        anchor = scan["turns"][role]
        if latest[role]["turn"] == anchor:
            require(anchor not in seen and latest[role]["completedAt"] <= scan["at"], "scan_anchor")
            seen.add(anchor)
            chain[role] = [latest[role]]
            continue
        rows = []
        cursor = None
        for _ in range(32):
            params = dict(threadId=threads[role], itemsView="summary", sortDirection="desc", limit=1)
            if cursor is not None:
                params["cursor"] = cursor
            page = rpc("thread/turns/list", params)
            raw, = page["data"]
            entry = meta(raw)
            if not rows and entry != latest[role]:
                return {"idle":False}
            require(entry and entry["turn"] not in seen, "duplicate_or_active")
            seen.add(entry["turn"])
            if rows:
                require(entry["completedAt"] <= rows[-1]["startedAt"], "overlap")
            rows.append(entry)
            if entry["turn"] == anchor:
                require(entry["completedAt"] <= scan["at"], "scan_anchor")
                break
            require(entry["startedAt"] >= int(scan["at"]), "missing_anchor")
            if classify(raw, role, messages, event, entry, threads, order, fixed):
                require(role in intents and role not in matches, "unexpected_target")
                require(entry["startedAt"] >= int(intents[role]["at"]), "early")
                matches[role] = entry
            cursor = page.get("nextCursor")
            require(type(cursor) is str and cursor, "chain_gap")
        else:
            raise _Mismatch("chain_limit")
        chain[role] = rows[::-1]

    if heads() != latest:
        return {"idle":False}
    require(matches.keys() == intents.keys(), "missing_target")
    delegated = set()
    for role, rows in chain.items():
        for index, entry in enumerate(rows):
            if entry.get("kind") != "delegation":
                continue
            # The Manager can delegate during its own turn. Equal seconds
            # across threads cannot establish that the original came first.
            require(entry["startedAt"] > matches["manager"]["startedAt"]
                    and intents["manager"]["turns"][role] in {v["turn"] for v in rows[:index]},
                    "delegation_order")
            require(entry["inputDigest"] not in delegated, "duplicate_delegation")
            delegated.add(entry["inputDigest"])
    # Every intent is a cut through all five chains. Same-second ties use
    # the recorded turn IDs, never fractional timestamps invented by us.
    for role, rows in chain.items():
        ids = [r["turn"] for r in rows]
        previous = 0
        for i, (sender, intent) in enumerate(intents.items()):
            pos = ids.index(intent["turns"][role])
            at = intent["at"]
            require(previous <= pos and rows[pos]["completedAt"] <= at and
                    (pos+1 == len(rows) or rows[pos+1]["startedAt"] >= int(at)), "stale_snapshot")
            if role in matches:
                require((ids.index(matches[role]["turn"]) <= pos) == (role in order[:i]), "wrong_order")
            previous = pos
    return dict(idle=True, turns={k:v["turn"] for k,v in latest.items()},
                matched={k:v["turn"] for k,v in matches.items()}, chain=chain)


def reconcile(n, cfg, event, scan, intents, messages, seconds):
    require(type(seconds) in (int,float) and math.isfinite(seconds) and seconds > 0, "deadline")
    deadline = time.monotonic()+min(18, seconds)
    sp = n.sp
    try:
        p = sp.Popen([n.CLI,"app-server","proxy"],stdin=sp.PIPE,stdout=sp.PIPE,stderr=sp.DEVNULL)
        try:
            ws = n.WebSocket(p, deadline)
            ws.upgrade()
            ws.rpc(1,"initialize",dict(clientInfo=dict(name="night_read",title="Night Read",version="1.0"),
                                       capabilities=dict(experimentalApi=True)))
            ws.send(1,n.encode(dict(method="initialized")))
            ids = iter(range(2,190))
            def rpc(method, params):
                n.left(deadline)
                return ws.rpc(next(ids),method,params)
            result = inspect(n,cfg,event,scan,intents,messages,rpc)
            p.stdin.close()
            require(p.wait(timeout=n.left(deadline)) == 0, "proxy_exit")
            return result
        finally:
            if p.poll() is None:
                p.kill()
                p.wait()
            p.stdin.close()
            p.stdout.close()
    except Exception as exc:
        reason = str(exc) if isinstance(exc, _Mismatch) else "unverified"
        raise ValueError(reason) from None
