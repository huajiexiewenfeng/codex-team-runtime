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
        return dict(turn=key, startedAt=start, completedAt=None)
    end = stamp(row["completedAt"])
    require(row["status"] == "completed" and start <= end, "not_completed")
    return dict(turn=key, startedAt=start, completedAt=end)


def normalized(text):
    return "".join(unicodedata.normalize("NFKC", text).casefold().split())


def classify(row, role, messages, event, proof, threads, recipients, fixed):
    items = row["items"]
    require(row["itemsView"] == "summary" and items and (proof["completedAt"] is None or
            (len(items) >= 2 and items[-1]["type"] == "agentMessage")), "incomplete_summary")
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
        require(envelope and recipients and source.text == threads["manager"]
                and role in recipients, "event_collision")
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


def _proxy(n, seconds, read, *, window=False):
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
            ids = iter(range(2,200))
            def rpc(method, params):
                n.left(deadline)
                return ws.rpc(next(ids),method,params)
            result = read(rpc)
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
        if window and (isinstance(exc,(TimeoutError,ConnectionError,EOFError))
                       or (type(exc) is ValueError and str(exc) in
                           ("deadline","proxy_timeout","proxy_eof"))):
            reason = "read_disconnected"
        raise ValueError(reason) from None


def _heads(n, cfg, rpc):
    threads = cfg["threads"]
    require(set(threads) == set(n.ROLES) and len(set(threads.values())) == 5, "identity")
    project = Path(cfg["lab"]).parents[3]
    require(project.is_absolute(), "project")
    heads, busy, seen = {}, [], set()
    for role in n.ROLES:
        tid = threads[role]
        sha(tid)
        thread = rpc("thread/read", dict(threadId=tid, includeTurns=False))["thread"]
        require(thread["id"] == tid and thread["cwd"] == str(project), "identity")
        status = thread["status"]["type"]
        require(status in ("active","idle","notLoaded"), "thread_status")
        data = rpc("thread/turns/list", dict(threadId=tid, itemsView="notLoaded",
                                            sortDirection="desc", limit=2))["data"]
        require(1 <= len(data) <= 2, "history")
        rows = [meta(x) for x in data]
        for row in rows:
            require(row["turn"] not in seen, "duplicate")
            seen.add(row["turn"])
        if len(rows)==2:
            require(rows[1]["completedAt"] is not None and
                    rows[1]["completedAt"] <= rows[0]["startedAt"], "overlap")
        if rows[0]["completedAt"] is None:
            require(len(rows)==2, "no_anchor")
            busy.append(role)
            heads[role] = rows
        else:
            if status == "active":
                busy.append(role)
            heads[role] = rows[:1]
    return heads, busy


def _view(heads, busy):
    return dict(turns={k:v[-1]["turn"] for k,v in heads.items()}, busy=busy)


def snapshot(n,cfg,seconds):
    return _proxy(n,seconds,lambda rpc: _view(*_heads(n,cfg,rpc)))


def _cut(record, roles):
    turns = record["turns"]
    busy = record.get("busy", [])
    require(set(turns)==set(roles) and len(set(turns.values()))==5 and
            all(re.fullmatch("[0-9a-f]{64}", h) for h in turns.values()), "snapshot")
    require(type(busy) is list and len(set(busy))==len(busy) and set(busy)<=set(roles), "busy")
    return stamp(record["at"])


def _route(n,cfg,event,scan,intents,messages,templates,*,fresh=False):
    require(event.is_absolute() and ".." not in event.parts and re.fullmatch("[0-9]{2,}",event.name)
            and event.name == f"{int(event.name):02d}" and int(event.name)>=(1 if fresh else 3), "event")
    require(set(templates)==set(n.ROLES[:3]), "templates")
    legacy = dict(ceo=cfg["message"],liaison=cfg["liaison_message"],manager=cfg["manager_message"])
    if (fresh and "ceo" in messages) or (not fresh and event.name=="03"):
        route = n.ROLES[:3]
        selected = legacy
    else:
        first, = set(messages)-{"manager"}
        require(first in ("ceo","liaison"), "role")
        require(not fresh or first=="liaison","role")
        route = (first,"manager")
        selected = templates
    order = tuple(intents)
    require(order == route[:len(order)] and len(set(messages.values()))==len(route)
            and messages == {k:selected[k].replace("{event}",str(event)) for k in route}, "route")
    values = [*legacy.values(),*templates.values(),cfg["day"]["ceo_review"],cfg["day"]["liaison_first"]]
    require(all(v.count("{event}")==1 and str(event) not in v for v in values), "template")
    last = _cut(scan,n.ROLES)
    for role,intent in intents.items():
        at = _cut(intent,n.ROLES)
        require(last<=at and role not in intent.get("busy",[]) and
                intent["target"]==sha(cfg["threads"][role]) and
                intent["message"]==sha(messages[role]), "intent")
        last = at
    recipients = set()
    if order==route:
        recipients = {"worker","dynamic","ceo","liaison"}
    return recipients, {v.replace("{event}",str(event)) for v in values}


def _validate(rows, role, scan, intents, matches, delegated):
    ids = [r["turn"] for r in rows]
    previous = 0
    sent = set()
    for sender, record in [(None,scan),*intents.items()]:
        pos = ids.index(record["turns"][role])
        at = record["at"]
        end = rows[pos]["completedAt"]
        require(previous<=pos and end is not None and end<=at, "stale_snapshot")
        if pos+1<len(rows):
            following = rows[pos+1]
            if following["startedAt"] < int(at):
                # The only lawful crossing is the immediate successor,
                # demonstrably unfinished at the recorded second.
                require(role in record.get("busy",[]) and
                        (following["completedAt"] is None or following["completedAt"]>=int(at)),
                        "unmarked_crossing")
        if role in matches:
            require((ids.index(matches[role]["turn"])<=pos)==(role in sent), "wrong_order")
        previous = pos
        sent.add(sender)
    for i,entry in enumerate(rows):
        if entry.get("kind")=="delegation":
            require(entry["startedAt"]>matches["manager"]["startedAt"] and
                    intents["manager"]["turns"][role] in ids[:i], "delegation_order")
            require(entry["inputDigest"] not in delegated, "duplicate_delegation")
            delegated.add(entry["inputDigest"])


def _read(n,cfg,event,scan,intents,messages,templates,rpc,*,fresh=False):
    recipients, fixed = _route(n,cfg,event,scan,intents,messages,templates,fresh=fresh)
    heads,busy = _heads(n,cfg,rpc)
    chain, matches, seen = {}, {}, set()
    for role, head in heads.items():
        anchor = scan["turns"][role]
        rows = []
        cursor = None
        for index in range(32):
            if index<len(head) and head[index]["turn"]==anchor:
                entry = head[index]
            else:
                params = dict(threadId=cfg["threads"][role],itemsView="summary",
                              sortDirection="desc",limit=1)
                if cursor is not None:
                    params["cursor"]=cursor
                page = rpc("thread/turns/list",params)
                raw, = page["data"]
                entry = meta(raw)
                if index<len(head) and entry!=head[index]:
                    return {"idle":False}
                cursor = page.get("nextCursor")
            require(entry["turn"] not in seen, "duplicate")
            seen.add(entry["turn"])
            if rows:
                require(entry["completedAt"] is not None and
                        entry["completedAt"]<=rows[-1]["startedAt"], "overlap")
            rows.append(entry)
            if entry["turn"]==anchor:
                require(entry["completedAt"] is not None, "active_anchor")
                break
            if entry["startedAt"] < int(scan["at"]):
                require(role in scan.get("busy",[]) and
                        (entry["completedAt"] is None or entry["completedAt"]>=int(scan["at"])),
                        "missing_anchor")
            if entry["completedAt"] is None and not raw["items"]:
                return {"idle":False}
            if classify(raw,role,messages,event,entry,cfg["threads"],recipients,fixed):
                require(role in intents and role not in matches, "unexpected_target")
                require(entry["startedAt"]>=int(intents[role]["at"]), "early")
                matches[role]=entry
            require(type(cursor) is str and cursor, "chain_gap")
        else:
            raise _Mismatch("chain_limit")
        chain[role]=rows[::-1]
    if _heads(n,cfg,rpc)!=(heads,busy):
        return {"idle":False}
    # An earlier sender cannot still be pending once a later hop exists.
    for role in tuple(intents)[:-1]:
        require(role in matches and matches[role]["completedAt"] is not None, "prefix_gap")
    require("manager" in matches or not any(row.get("kind")=="delegation"
            for rows in chain.values() for row in rows), "missing_manager")
    delegated=set()
    for role,rows in chain.items():
        _validate(rows,role,scan,intents,matches,delegated)
    for role in intents:
        if role not in matches:
            if role in busy:
                return {"idle":False}
            raise _Mismatch("missing_target")
        if matches[role]["completedAt"] is None:
            # Only the unique matched Manager turn, after validation of all cuts.
            if fresh and role=="manager" and role in busy:
                return dict(idle=False,pending={r:m["turn"] for r,m in matches.items()},
                            startedAt=matches["manager"]["startedAt"])
            return {"idle":False}
    return dict(idle=True,**_view(heads,busy),matched={k:v["turn"] for k,v in matches.items()},chain=chain)


def reconcile(n,cfg,event,scan,intents,messages,seconds,templates):
    return _proxy(n,seconds,lambda rpc: _read(n,cfg,event,scan,intents,messages,templates,rpc))

def reconcile_window(n,cfg,event,scan,intents,messages,seconds):
    """New windows select the route by the approved first role, never by number."""
    templates=dict(ceo=cfg["message"],liaison=cfg["day"]["liaison_first"],manager=cfg["manager_message"])
    return _proxy(n,seconds,lambda rpc: _read(n,cfg,event,scan,intents,messages,templates,rpc,fresh=True),window=True)
