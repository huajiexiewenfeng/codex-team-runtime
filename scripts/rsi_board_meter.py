"""Read-only, opt-in local accounting. No text, thread IDs or raw paths in the API.

A native turn is used once, or its individual proven model calls are used.
Never distribute an amount by elapsed time or divide a joint bill.
"""
from collections import Counter, defaultdict
from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path
import json
import os
import re
import sqlite3
import stat
from uuid import UUID

START = "2026-12-26T16:00:00Z"
FIELDS = ("input_tokens", "cached_input_tokens", "output_tokens", "reasoning_output_tokens", "total_tokens")
MAX = 2**53-1
ZERO = (0,)*5
ROLES = {"Manager":"manager", "Worker":"worker", "Liaison":"liaison"}
ERR = (OSError, TypeError, ValueError, KeyError, AttributeError, IndexError, RuntimeError,
       sqlite3.Error, OverflowError, RecursionError)
CACHE = {}


def check(ok):
    if not ok:
        raise ValueError("unverified meter input")


def guid(value):
    check(type(value) is str and str(UUID(value)) == value and UUID(value).int)
    return value


def when(s):
    d = datetime.fromisoformat(s[:-1]+"+00:00" if s.endswith("Z") else s)
    check(d.tzinfo is not None)
    return int(d.timestamp() * 1_000_000 + 0.5) // 1000


def sha(data):
    return sha256(data).hexdigest()


def version(s):
    return s.st_dev, s.st_ino, s.st_size, s.st_mtime_ns, s.st_ctime_ns


def owned(p):
    check(p.is_absolute() and p.resolve(strict=True) == p)
    s = p.lstat()
    check(s.st_uid == os.getuid() and stat.S_ISREG(s.st_mode) and not s.st_mode & 0o022 and s.st_nlink == 1)
    return s


def unique(pairs):
    pairs = list(pairs)
    d = dict(pairs)
    check(len(d)==len(pairs))
    return d


def state_file(p):
    s = owned(p)
    check(s.st_size <= 64*1024*1024)
    with os.fdopen(os.open(p, os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK), 'rb') as f:
        check(version(os.fstat(f.fileno())) == version(s))
        data = f.read(s.st_size+1)
        check(version(os.fstat(f.fileno())) == version(s) and len(data)==s.st_size)
    return json.loads(data,object_pairs_hook=unique)


def lookup(conn, home, tid):
    guid(tid)
    rows = conn.execute("SELECT id,rollout_path FROM threads WHERE id=? LIMIT 2",(tid,)).fetchall()
    check(len(rows)==1 and rows[0][0]==tid)
    path = Path(rows[0][1])
    check(path.is_absolute() and str(path)==rows[0][1] and
          any(path.is_relative_to(home/root) for root in ("sessions","archived_sessions")))
    check(path.name.endswith("-"+tid+".jsonl") and not os.path.lexists(str(path)+".zst"))
    return path, owned(path)


def amounts(raw):
    vals = tuple(raw[k] for k in FIELDS)
    check(all(type(x) is int and 0<=x<=MAX for x in vals))
    a,c,b,r,n = vals
    check(c<=a and r<=b and a+b==n)
    return vals


def add(a,b):
    return tuple(x+y for x,y in zip(a,b))


def increment(prev, info):
    now = amounts(info["total_token_usage"])
    if prev == now:
        return now,ZERO
    last = amounts(info["last_token_usage"])
    if prev is not None:
        check(add(prev,last)==now)
    else:
        check(last==now)
    return now,last


def row_stamp(line):
    # Only read the envelope's UTC timestamp. Do not parse message payloads.
    return line[14:33] if line.startswith(b'{"timestamp":"') else b''


def pos(f, size, ts):
    """Locate a range by UTC header. Never enumerate session directories."""
    low,high = 0,size
    needle=datetime.fromtimestamp(ts/1000,timezone.utc).isoformat()[:19].encode()
    while high-low>262144:
        mid=(high+low)//2
        f.seek(mid)
        # Skip long records in chunks without parsing their payload.
        while True:
            buf = f.read(131072)
            end = buf.find(b'\n')
            if end>=0 or not buf:
                break
        split = f.tell()-len(buf)+end+1 if buf else size
        f.seek(split)
        head=row_stamp(f.read(60))
        if head and head<needle:
            low=split
        else:
            high=mid
    return low


def begin(f, size, first, start=None):
    # Find the opening of an already active turn plus its counter baseline.
    if start is None:
        start=pos(f,size,first-3000)
    while start:
        block=max(0,start-1048576)
        f.seek(block)
        b=f.read(start-block)
        idx=b.rfind(b'"payload":{"type":"task_started"')
        if idx!=-1:
            mark=block+b.rfind(b'\n',0,idx)+1
            if mark>block:
                return mark
        start=block
    return 0


def previous(f, start):
    hi=start
    while hi:
        lo=max(0,hi-1048576)
        f.seek(lo)
        b=f.read(hi-lo)
        for l in reversed(b.splitlines()[int(lo>0):]):
            if b'"type":"event_msg"' in l[:135] and b'"payload":{"type":"token_count"' in l[:195]:
                info=json.loads(l,object_pairs_hook=unique)['payload'].get('info')
                if info:
                    return amounts(info['total_token_usage'])
        if not lo:
            break
        br=b.find(b'\n')
        hi=lo+br+1 if 0<=br<len(b)-1 else lo
    return None


def marker(s,value):
    return bool(value and len(value)>=6 and
                re.search(r'(?<![0-9A-Za-z_-])'+re.escape(value)+r'(?![0-9A-Za-z_-])',s))


def envelope_id(line):
    m = re.search(rb'"turn_id":"([0-9a-f-]{36})"', line[:560])
    return guid(m[1].decode()) if m else None


def millis(line):
    return when(line[14:49].split(b'"')[0].decode())


def command_match(event, turn, invocation, links, cmd):
    # Match an exact key inside the successful process. For a child script,
    # require a second independent witness from the formal handoff or outer tool.
    at, key, ref = event
    team, rnd, name = key
    _, _, _, hints = invocation
    return (marker(cmd, name) or marker(cmd, rnd) or marker(cmd, ref)
            or ((key in hints or (turn, key) in links)
                and ('rsi' in cmd.lower() or marker(cmd, team))))


def reconcile_turn(turn, frames, executions, events, links):
    parts = []
    for command, begin_ms, end_ms in executions:
        # An async command can finish several responses later. Attribute
        # only its start to a single unambiguous parent call, never a poll.
        matches = [(call, delta) for call, delta in frames
                   if call[1] <= begin_ms <= call[2]]
        if len(matches) != 1:
            continue
        call, delta = matches[0]
        for event in events:
            at, key, _ = event
            if (begin_ms if begin_ms < end_ms else call[1]) <= at <= end_ms:
                if command_match(event, turn, call, links, command):
                    parts.append((call[0], key, delta))
    grouped = defaultdict(set)
    values = {}
    for call, key, delta in parts:
        grouped[call].add(key)
        values[call] = delta
    return [(c, tuple(sorted(keys)), values[c]) for c, keys in grouped.items()
            if len({k[:2] for k in keys}) == 1]


def process(f, size, tid, role, events, submits, links, allowed, start, until, offset=None, pending_keys=None):
    """Read accounting metadata. Accept only a completed native turn.
    Model response totals, per-turn totals and cumulative deltas must agree.
    """
    f.seek(0)
    header = f.read(1600)
    meta = re.search(rb'"id":"([a-f0-9-]{36})"',header)
    check(b'"type":"session_meta"' in header[:130] and meta and meta[1].decode()==tid)
    narrow = offset is not None
    if not narrow:
        offset = begin(f, size, start)
    last = previous(f, offset)
    f.seek(offset)
    selected, seen = {}, set()
    turn = None
    for line in f:
        if not line.endswith(b'\n'):
            break
        env = line[:190]
        event = b'"type":"event_msg"' in env[:130]
        if event and b'"type":"task_started"' in env:
            if narrow and seen:
                break
            a = json.loads(line)['payload']
            turn = guid(a['turn_id'])
            check(turn not in seen)
            seen.add(turn)
            trigger = (a.get('turn_attribution') or {}).get('turn_trigger')
            ts = millis(line)
            if ts > until and turn not in allowed:
                break
            complete, context, mixed = True, False, False
            total = native = ZERO
            frames, pending, executions = [], [], []
            submit, used, responses, counters = set(), set(), {}, {}
            steps = {}
            continue
        if turn and b'"type":"turn_context"' in env[:130]:
            context = envelope_id(line) == turn
            complete &= context
            continue
        if turn and b'"type":"token_usage_record"' in env[:130]:
            a = json.loads(line, object_pairs_hook=unique)['payload']
            rid = a['response_id']
            val = amounts(a['usage'])
            thread = amounts(a['thread_token_usage'])
            running = amounts(a['turn_token_usage'])
            if (a['thread_id'] != tid or a['turn_id'] != turn
                    or type(rid) is not str or not rid or not context):
                complete = False
                continue
            if rid in responses:
                complete &= responses[rid] == (val, thread, running)
                continue
            responses[rid] = (val, thread, running)
            if counters:
                complete &= add(next(reversed(counters)), val) == thread
            native = add(native, val)
            complete &= running == native and thread not in counters
            counters[thread] = val
            continue
        if turn and role != "Worker" and b'"type":"response_item"' in env[:130]:
            if b'"type":"custom_tool_call"' in env or b'"type":"function_call"' in env:
                match = re.search(rb'"call_id":"([A-Za-z0-9_-]{1,140})"', line)
                if match:
                    # Retain booleans only, never text or arguments.
                    hints = {k for at,k,ref in events if ref and len(ref)>=8 and
                             ref.encode() in line and ts <= at}
                    pending.append([match[1], millis(line), None, hints])
            elif b'"type":"custom_tool_call_output"' in env or b'"type":"function_call_output"' in env:
                match = re.search(rb'"call_id":"([A-Za-z0-9_-]{1,140})"', line[:500])
                if match and pending and pending[-1][0] == match[1]:
                    pending[-1][2] = millis(line)
            continue
        if not event:
            continue
        if b'"type":"token_count"' in env:
            try:
                info = json.loads(line, object_pairs_hook=unique)['payload']['info']
                if not info:
                    continue
                prior = last
                last = amounts(info['total_token_usage'])
                _,delta = increment(prior, info)
            except ERR:
                if turn:
                    complete = False
                    pending = []
                continue
            if turn and delta != ZERO:
                complete &= context and last not in steps
                steps[last] = delta
                total = add(total, delta)
                if len(pending)==1 and pending[0][2] is not None:
                    call = pending[0]
                    complete &= call[0] not in used
                    used.add(call[0])
                    if ts <= call[1] <= call[2]:
                        frames.append((call,delta))
                pending = []
            continue
        if turn is None:
            continue
        if b'"type":"item_completed"' in env:
            if role != "Worker" and b'"type":"CommandExecution"' in line[:470]:
                # Only check invocations which cover a published state transition.
                if not any(ts<=t<=millis(line)+1 for t,_,_ in events):
                    continue
                a = json.loads(line)['payload']
                it = a['item']
                if (it['type'] != 'CommandExecution' or it.get('status') != 'completed'
                        or it.get('exit_code') != 0 or a['turn_id'] != turn or a['thread_id'] != tid):
                    continue
                st, end = a['started_at_ms'], a['completed_at_ms']
                if (ts <= st <= end and any(ts<=t<=end and (st==end or st<=t) for t,_,_ in events)):
                    executions.append((str(it['command']), st, end))
            elif role == 'Worker' and b'"type":"McpToolCall"' in line[:480] and b'team_context.submit' in line[:650]:
                a = json.loads(line)['payload']
                it = a['item']
                if it.get("server") != "team_context" or it.get("tool") != "team_context.submit":
                    continue
                args = it['arguments']
                task = args['submission'].get("task_id", args['submission'].get("taskId"))
                if (a['thread_id'] != tid or a['turn_id'] != turn or args.get('actor_host_id') != 'local'
                        or args.get('actor_thread_id') != tid or it.get('status') != 'completed' or task not in submits):
                    mixed = True
                else:
                    team, points = submits[task]
                    if args['team_id'] == team and any(a['started_at_ms']<=p<=a['completed_at_ms'] for p in points):
                        submit.add(task)
                    else:
                        mixed = True
            continue
        if b'"type":"turn_aborted"' in env:
            turn = None
            continue
        if b'"type":"task_complete"' not in env:
            continue
        done = millis(line)
        # The per-thread counters have different starting points. Codex can
        # record native responses not emitted as token_count (e.g. compaction).
        # Check the ordered subsequence. Never add the two streams together.
        stream = iter(counters.values())
        matched = all(any(x == step for x in stream) for step in steps.values())
        if (complete and context and envelope_id(line)==turn and done>=ts
                and 0 < total[-1] <= native[-1] <= MAX and matched):
            parts = reconcile_turn(turn, frames, executions, events, links)
            if parts or submit or turn in allowed:
                selected[turn] = (ts, done, native, len(counters), parts, submit, trigger, mixed)
        turn = None
        if narrow:
            break
    if turn and pending_keys is not None and complete and context and not mixed:
        # No native terminal yet. Disclose the reason, never charge it.
        for _,keys,_ in reconcile_turn(turn,frames,executions,events,links):
            pending_keys.update(keys)
        if turn in allowed:
            pending_keys.update(k for t,k in links if t==turn)
    return selected


def clock_id(turn):
    ident = UUID(guid(turn))
    check(ident.version == 7)
    return ident.int >> 80


def opening(f, size, point):
    """Select a turn via headers only. No history or message search."""
    offset = pos(f, size, point)
    f.seek(offset)
    last = None
    while True:
        where = f.tell()
        line = f.readline()
        if not line or not line.endswith(b'\n') or millis(line) > point:
            break
        if b'"type":"event_msg"' in line[:130] and b'"type":"task_started"' in line[:190]:
            last = where
    if last is not None:
        return last
    return begin(f, size, point, offset)


def read_member(conn, home, tid, role, events, submits, links, allowed, waiting=None):
    path, s = lookup(conn,home,tid)
    points = {at for at,_,_ in events}
    points.update(p for _,ps in submits.values() for p in ps)
    # UUIDv7 is a seek hint only. The native turn ID is always verified.
    points.update(clock_id(t) + 1500 for t in allowed)
    check(points)
    signature = (version(s),role,tuple(events),tuple(sorted(links)),tuple(sorted(allowed)),
                 tuple(sorted((k,team,tuple(ts)) for k,(team,ts) in submits.items())))
    if tid in CACHE and CACHE[tid][0] == signature:
        if waiting is not None:
            waiting.update(CACHE[tid][2])
        return CACHE[tid][1]
    turns = {}
    pending_keys = set()
    with os.fdopen(os.open(path,os.O_RDONLY|os.O_NONBLOCK|os.O_NOFOLLOW),'rb') as f:
        check(version(os.fstat(f.fileno()))==version(s))
        offsets = sorted({opening(f,s.st_size,p) for p in points})
        for off in offsets:
            found = process(f,s.st_size,tid,role,events,submits,links,allowed,min(points),max(points),off,pending_keys)
            check(not turns.keys() & found.keys())
            turns.update(found)
        check(version(os.fstat(f.fileno())) == version(s) == version(owned(path)))
    if len(CACHE) >= 96:
        CACHE.clear()
    CACHE[tid] = (signature,turns,pending_keys)
    if waiting is not None:
        waiting.update(pending_keys)
    return turns


def binding(member, role, tid):
    b = member["binding"]
    return (member["role"] == role and member["lifecycle"] == "active"
            and b["status"] == "bound" and b["hostId"] == "local" and b["threadId"] == tid)


def verified_roles(team, state, registry, path, occupants):
    reg = state['registry']
    check(team["id"] == reg["teamId"] == state["team"]["id"]
          and reg["phase"] == "active" and reg['registryId'] == registry['registryId']
          and reg["registryPath"] == str(path) and team["revision"] == reg["teamRevision"])
    for field in ("migrationId","sourceSha256","sourceVersion"):
        check(team['runtime'][field] == reg[field])
    result = {}
    profiles = unique((m["id"],m) for m in state['members'])
    for m in team["members"]:
        mid, role, b = m["id"], m["role"], m.get("binding") or {}
        tid = b.get("threadId")
        if (role not in ROLES or m["lifecycle"] != "active" or b.get("hostId") != "local"
                or mid not in reg["readyMemberIds"] or occupants[tid] != 1
                or not (m.get("onboarding") or {}).get("confirmedReceipt")
                or mid not in profiles or not binding(profiles[mid],role,tid)):
            continue
        if role == "Manager" and mid != team["leaderMemberId"]:
            continue
        result[guid(tid)] = (mid,role)
    manager, = [tid for tid,(_,role) in result.items() if role == "Manager"]
    return manager, result


def artifact_index(state, items):
    """Use only structured SHA-256 references. Never read or follow artifact paths."""
    refs = defaultdict(list)
    for k,item in items.items():
        for event in item.get("history",[]):
            if event["op"]=="measure":
                for prefix in re.findall(r"(?<![a-z0-9])[a-f0-9]{16,64}(?![a-z0-9])",event.get("ref") or ""):
                    refs[k[1]].append((prefix,k))
    matches = defaultdict(set)
    for e in state["events"]:
        if e["type"]!="submit" or e["roundId"] not in refs or when(e["at"])<when(START):
            continue
        for a in e["submission"].get("artifacts",[]):
            digest = a.get("sha256","") if isinstance(a,dict) else ""
            if isinstance(digest,str) and re.fullmatch("[a-f0-9]{64}",digest):
                for prefix,k in refs[e["roundId"]]:
                    if digest.startswith(prefix):
                        matches[e["taskId"]].add(k)
    return matches


def assignments(state, keys, roles, manager, aliases, artifacts=None):
    """Join submit -> delivery -> frozen membership. Never infer a worker from the clock."""
    team = state["team"]["id"]
    rounds = unique((r["id"],r) for r in state["rounds"])
    jobs = unique((t["id"],t) for t in state["tasks"])
    submitted, delivered, targets = defaultdict(dict), set(), {}
    for e in state['events']:
        task = e.get("taskId")
        if e["type"] not in ("deliveryCheck", "submit") or task not in jobs:
            continue
        job = jobs[task]
        rnd = job['roundId']
        anchored = (artifacts or {}).get(task)
        if task in aliases:
            selected = aliases[task]
            if anchored and not anchored <= set(selected):
                continue
        elif anchored:
            selected = tuple(sorted(anchored))
        elif re.search(r"(^|-)rsi(-|$)",rnd,re.I):
            selected = tuple(sorted(k for k in keys if k[1]==rnd))
        else:
            continue
        if not selected or not set(selected) <= keys or e['roundId']!=rnd:
            continue
        if e["type"] == "deliveryCheck":
            if e.get("outcome")=="delivered" and e["actor"]==roles[manager][0]:
                delivered.add(task)
            continue
        point = when(e["at"])
        if (task not in delivered or point < when(START) or when(job['assignedAt'])>point
                or e.get('submission',{}).get('taskId')!=task):
            continue
        who = e['caller']
        tid = who["threadId"]
        if (who["hostId"] != "local" or tid not in roles
                or roles[tid] != (job["workerId"],"Worker") or job["workerId"]!=e["actor"]):
            continue
        frozen = unique((m["id"],m) for m in rounds[rnd]["members"])
        if not all(roles[x][0] in frozen and binding(frozen[roles[x][0]], roles[x][1], x)
                   for x in (manager,tid)):
            continue
        submitted[tid].setdefault(task,(team,[]))[1].append(point)
        targets[task] = selected
    return submitted, targets


def native_result(message):
    if 'raw' in message or 'content' in message:
        raw = message.get('raw',message)
        check(raw["isError"] is False and len(raw["content"])==1)
        message = json.loads(raw["content"][0]["text"],object_pairs_hook=unique)
    return guid(message['threadId']), guid(message['turnId'])


def pinned_claim(root, entry, roles, keys):
    # The private manifest contains evidence addresses and hashes, never amounts.
    refs = tuple(sorted(tuple(k) for k in entry['keys']))
    check(refs and len(refs)==len(set(refs)))
    if not set(refs)<=keys:
        return None
    rel = Path(entry["file"])
    check(not rel.is_absolute() and '..' not in rel.parts)
    path = root/rel
    owned(path)
    raw = path.read_bytes()
    check(len(raw)<=1048576 and sha(raw)==entry['digest'])
    receipt = json.loads(raw,object_pairs_hook=unique)
    tid,turn = native_result(receipt)
    check(tid in roles and roles[tid][1]==entry['role'] and clock_id(turn)>=when(START))
    check(entry['mode'] in ('action','entire'))
    if entry['mode']=='entire':
        check(len({k[:2] for k in refs})==1)
    return tid,turn,refs,entry['mode']


def origin_plan(spec, root, team, manager, roles, keys):
    """Resolve the existing single-origin protocol without reading the prompt."""
    work = spec["workId"]
    targets = tuple(sorted(k for k in keys if k[1]==work))
    if not targets:
        return None
    base = root/spec["base"]
    check(base.is_relative_to(root) and '..' not in base.parts)
    plan = base/'plan.json'
    if not plan.exists():
        return None
    owned(plan)
    plan_hash = sha(plan.read_bytes())
    ledger = base.parent/'ledger'
    matches = []
    # Only the read-only, approved ledger and the exact approved work ID.
    for path in ledger.glob('*.scope'):
        scope = state_file(path)
        if len(scope)!=9 or scope[3]!=team or scope[8]!=work:
            continue
        key = sha(json.dumps(scope[2:4],separators=(',',':')).encode())
        check(key==path.stem and scope[4]==manager and roles[scope[6]][1]=="Liaison"
              and roles[scope[7]][1]=="Worker")
        file = ledger/(key+".plan.receipt.json")
        if not file.exists():
            continue
        intent = state_file(ledger/(key+".plan.intent"))
        proof = state_file(file)
        attempt = 'plan-'+plan_hash
        claim = ledger/(attempt+'.claim')
        owned(claim)
        check(claim.read_bytes()==(key+'.plan').encode()
              and proof["attemptId"]==intent["attemptId"]==attempt
              and proof["inputFingerprint"]==intent["inputFingerprint"]==intent["sha256"]==plan_hash)
        tid,turn = native_result(proof)
        check(scope[6]==tid and when(START)<=intent["startedAt"]<=clock_id(turn)<=when(scope[5]))
        matches.append((tid,turn,targets,"entire"))
    check(len(matches)<=1)
    return matches[0] if matches else None


def team_costs(conn, home, path, registry, team, occupants, policy, items, warnings, native, waiting):
    name = team['id']
    keys = {k for k in items if k[0]==name}
    if not keys:
        return []
    state_path = Path(team['runtime']['statePath'])
    stamp = version(owned(state_path))
    state = state_file(state_path)
    manager, roles = verified_roles(team,state,registry,path,occupants)
    root = Path(policy['proofRoot'])
    aliases = unique((t["taskId"],tuple(sorted(tuple(k) for k in t["keys"])))
                     for t in policy["tasks"] if t["team"]==name)
    artifacts = artifact_index(state,{k:items[k] for k in keys})
    submitted, targets = assignments(state,keys,roles,manager,aliases,artifacts)
    personal = {}
    org = policy.get('personal',{})
    if name == org.get('team') and keys & native:
        actor_map = state_file(Path(org['root'])/'binding.json')['threads']
        check(actor_map["manager"]==manager and len(set(actor_map.values()))==len(actor_map))
        for actor in ("ceo","liaison"):
            if any(h["actor"]==actor for k in keys & native for h in items[k]["history"]):
                tid = guid(actor_map[actor])
                check(occupants[tid]==0 and sha(tid.encode())==org[actor])
                personal[tid] = actor
                roles[tid] = (None,"CEO" if actor=="ceo" else "Liaison")
    claims = defaultdict(dict)
    for kind in ('claims','origins'):
        for spec in policy[kind]:
            if spec['team']!=name:
                continue
            try:
                link = (pinned_claim(root,spec,roles,keys) if kind=='claims'
                        else origin_plan(spec,root,name,manager,roles,keys))
                if not link:
                    continue
                tid,turn,refs,mode = link
                check(all(k[0]==name for k in refs))
                check(turn not in claims[tid] or claims[tid][turn]==(refs,mode))
                claims[tid][turn] = (refs,mode)
            except ERR:
                warnings[name] += 1
    costs = []
    for tid in sorted({manager}|set(submitted)|set(claims)|set(personal)):
        role = roles[tid][1]
        evt = []
        if tid in personal or role=="Manager":
            for k in keys:
                if tid in personal and k not in native:
                    continue
                history = items[k]["history"]
                for h in history:
                    if k in native and h["actor"]!=personal.get(tid,"manager"):
                        continue
                    if when(h["at"])>=when(START):
                        evt.append((when(h["at"]), k, h.get("ref")))
        if not (evt or claims[tid] or submitted[tid]):
            continue
        links = {(turn,k) for turn,(refs,mode) in claims[tid].items() for k in refs}
        try:
            turns = read_member(conn,home,tid,role,sorted(evt),submitted[tid],links,claims[tid],waiting)
        except ERR:
            warnings[name] += 1
            continue
        for turn,(ts,done,total,n,parts,jobs,trigger,mixed) in turns.items():
            if mixed or ts<when(START):
                continue
            base = sha(("codex-turn|"+tid+"|"+turn).encode())
            if role=="Worker":
                if len(jobs)!=1 or trigger!="app_tool_send_message":
                    continue
                scope = targets[next(iter(jobs))]
                costs.append((base,base,scope,role,total,n))
                continue
            if turn in claims[tid] and claims[tid][turn][1]=="entire":
                scope = claims[tid][turn][0]
                if trigger=="app_tool_send_message" and all(set(a[1])<=set(scope) for a in parts):
                    # In a dedicated joint turn isolate only single-item calls.
                    # The rest is one joint bill, never copied into each row.
                    single = [(c,k,v) for c,k,v in parts if len(k)==1 and len(scope)>1]
                    if not single:
                        costs.append((base,base,scope,role,total,n))
                        continue
                    rest = total
                    for call,keys0,value in single:
                        rest = tuple(a-b for a,b in zip(rest,value))
                        costs.append((base,sha(b"codex-call|"+base.encode()+b"|"+call),keys0,role,value,1))
                    if rest[-1]:
                        costs.append((base,sha(b"joint|"+base.encode()),scope,role,rest,n-len(single)))
                    continue
                warnings[name] += 1
            for call,scope,amount in parts:
                rid = sha(b"codex-call|"+base.encode()+b"|"+call)
                costs.append((base,rid,scope,role,amount,1))
    check(version(owned(state_path))==stamp)
    return costs


def totals(records):
    acc = ZERO
    for value in records:
        acc = add(acc, value)
    i,c,o,r,t = acc
    check(t <= MAX)
    return dict(total=t,input=i,cached=c,output=o,reasoning=r)


def group_costs(costs, receipts, warnings):
    # A native turn and any of its slices are mutually exclusive. A preexisting
    # manual Codex receipt without a comparable ID blocks automatic addition.
    by_id = defaultdict(set)
    used = {r["receiptId"] for r in receipts}
    manual = {(r['team'],r['round'],r['id']) for r in receipts
              if re.search(r'codex|gpt|openai',str(r.get("source","")),re.I)}
    for c in costs:
        by_id[c[0]].add(c)
    groups = defaultdict(list)
    conflicts = set()
    direct, joint, breakdown = [], [], {}
    for base, values in sorted(by_id.items()):
        ids = {c[1] for c in values}
        scopes = {k for c in values for k in c[2]}
        if len(ids)!=len(values) or (base in ids and len(ids)>1):
            conflicts.update(scopes)
            continue
        if base in used or ids & used or scopes & manual:
            for t in {k[0] for k in scopes}:
                warnings[t] += 1
            continue
        for _,rid,keys,role,value,n in sorted(values):
            groups[keys].append((role,value,n))
            if len(keys)==1:
                team,rnd,name = keys[0]
                direct.append(dict(team=team,round=rnd,id=name,receiptId=rid,source="Codex · "+role,
                                   **totals([value]),coverage="partial"))
    for keys,rows in sorted(groups.items()):
        team, rnd, name = keys[0]
        check(all(k[:2]==(team,rnd) for k in keys))
        by_role = {}
        for role in sorted({x[0] for x in rows}):
            selected = [(val,n) for r,val,n in rows if r==role]
            by_role[role] = dict(**totals(x[0] for x in selected),responses=sum(x[1] for x in selected))
        if len(keys)==1:
            breakdown[keys[0]] = by_role
        else:
            joint.append(dict(team=team,round=rnd,ids=[k[2] for k in keys],
                              **totals(x[1] for x in rows),breakdown=by_role,coverage="partial"))
    return direct, joint, breakdown, conflicts


def collect(policy, path, registry, items, eligible, receipts, home, native=frozenset()):
    check(policy['schema']==1 and policy['since']==START and
          policy['registryId']==registry['registryId'] and str(path)==policy['registry'])
    check(state_file(path)==registry)
    db = home/'state_5.sqlite'
    owned(db)
    occupants = Counter((m.get('binding') or {}).get('threadId') for t in registry['teams']
                        for m in t['members'] if m.get('lifecycle')=='active')
    selected = {k:v for k,v in items.items() if k in eligible and v.get('history') and
                any(when(x["at"])>=when(START) for x in v["history"])}
    warnings = Counter()
    waiting = set()
    costs = []
    conn = sqlite3.connect(db.as_uri()+"?mode=ro", uri=True,timeout=0.25)
    try:
        conn.execute("PRAGMA query_only=ON")
        for team in registry["teams"]:
            try:
                costs.extend(team_costs(conn,home,path,registry,team,occupants,policy,selected,warnings,native,waiting))
            except ERR:
                warnings[team["id"]] += 1
    finally:
        conn.close()
    check(state_file(path)==registry)
    direct,joint,breakdown,conflicts = group_costs(costs,receipts,warnings)
    summary = dict(state='limited' if warnings or conflicts else 'ready',
                   since=START, eligible=len(selected), individual=len(breakdown),
                   shared=len(joint), warnings=sum(warnings.values()), affected=sorted(warnings))
    summary["pending"]=len(waiting)
    return direct,joint,breakdown,conflicts,summary,waiting


def rounds(items, joint):
    """Rebuild from accepted receipts. Keep absent values null at every level."""
    groups = defaultdict(list)
    for (team,rnd,_),row in items.items():
        groups[team,rnd].append(row["tokens"])
    out = []
    for (team,rnd),parts in sorted(groups.items()):
        pooled = [r for r in joint if (r["team"],r["round"])==(team,rnd)]
        got = [p for p in parts if p.get('total') is not None]
        def known(field,rows):
            ns = [row[field] for row in rows if row.get(field) is not None]
            return sum(ns) if ns and sum(ns)<=MAX else None
        merged = {k:known(k,got+pooled) for k in ("input","cached","output","total")}
        coverage = "missing"
        if any(x["coverage"]=="conflict" for x in parts) or (got or pooled) and merged["total"] is None:
            coverage = "conflict"
        elif got or pooled:
            coverage = "complete" if not pooled and all(x["coverage"]=="complete" for x in parts) else "partial"
        out.append(dict(team=team,round=rnd,changes=len(parts),withDedicated=len(got),
                        shared=known("total",pooled),coverage=coverage,**merged))
    return out

