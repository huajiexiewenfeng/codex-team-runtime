"""Trusted local, sequential delivery ledger. Never invokes a transport."""
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import sqlite3
import stat
import time
from contextlib import closing


def check(value, reason):
    if not value:
        raise ValueError(reason)


def ident(x):
    check(type(x) is str and re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}', x), 'identifier')
    return x


def parse(raw):
    def unique(pairs):
        d = dict(pairs)
        check(len(d) == len(pairs), 'duplicate key')
        return d
    return json.loads(raw, object_pairs_hook=unique)


def encode(obj):
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, allow_nan=False,
                      separators=(',', ':')).encode()


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def private(path, directory=False):
    s = path.lstat()
    check(path.resolve(strict=True) == path and s.st_uid == os.getuid() and not s.st_mode & 0o077
          and (stat.S_ISDIR(s.st_mode) if directory else stat.S_ISREG(s.st_mode) and s.st_nlink == 1),
          'unsafe path')
    return s.st_dev, s.st_ino, s.st_size, s.st_mtime_ns, s.st_ctime_ns


def read(path):
    before = private(path)
    check(before[2] <= 131072, 'size')
    raw = path.read_bytes()
    check(before == private(path), 'file changed')
    return raw


def access(root, c, role):
    private(root, True)
    check(os.environ.get('CODEX_THREAD_ID') == c[role], 'wrong local actor')
    check(not any(os.path.lexists(root / name) for name in ('PAUSED', 'REVOKED')), 'disabled')
    check(time.time() < c['expires'], 'expired')


def clock_mark(scope, last):
    return encode(dict(last=last, checksum=sha(encode([scope, last]))))


def init(root, c):
    fields = set('team epoch goal revision binding manager liaison expires approval'.split())
    if 'clockPolicy' in c:
        from . import series_clock
        check(c['clockPolicy'] == series_clock.POLICY, 'clock policy')
        fields.add('clockPolicy')
    check(set(c) == fields, 'scope')
    for k in ('team', 'goal', 'manager', 'liaison', 'approval'):
        ident(c[k])
    for k in ('epoch', 'revision', 'binding', 'expires'):
        check(type(c[k]) is int and c[k] > 0, 'authority')
    check(c['manager'] != c['liaison'] and os.environ.get('CODEX_THREAD_ID') == c['manager']
          and time.time() < c['expires'], 'principal')
    raw = encode(c)
    digest = sha(raw)
    if 'clockPolicy' in c:
        anchor = series_clock.anchor(digest, c['expires'])
        digest = sha(encode(anchor))
    root.mkdir(mode=0o700)
    access(root, c, 'manager')
    with os.fdopen(os.open(root/'permit.json', os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), 'wb') as f:
        f.write(raw)
        f.flush()
        os.fsync(f.fileno())
    with closing(sqlite3.connect(root/'events.db')) as db:
        (root/'events.db').chmod(0o600)
        db.executescript("""
        CREATE TABLE authority(hash TEXT, completed INTEGER);
        CREATE TABLE events(id TEXT PRIMARY KEY, turn TEXT UNIQUE, body BLOB);
        CREATE TABLE audit(id TEXT, at REAL, action TEXT, detail TEXT);
        """)
        db.execute('INSERT INTO authority VALUES (?,0)', (digest,))
        if 'clockPolicy' in c:
            db.execute('CREATE TABLE clock(anchor BLOB, mark BLOB)')
            last = series_clock.verify(anchor, (anchor['wall'], anchor['start']))
            db.execute('INSERT INTO clock VALUES (?,?)', (encode(anchor), clock_mark(digest, last)))
            access(root, c, 'manager')
        db.commit()
    return {'permitSHA256': sha(raw)}


def report(q, event, package):
    words = 'hypothesis falsifier comparison proposal verification'.split()
    check(set(q) == set(words + ['event','expected','faults']) and q['event'] == event, 'report')
    check(all(type(q[k]) is str and q[k].strip() and len(q[k]) <= 4096 for k in words), 'text')
    ids = {r['id'] for r in package['records']}
    check(type(q['expected']) is dict and set(q['expected']) == ids and
          all(type(x) is int for x in q['expected'].values()), 'coverage')
    f = q['faults']
    check(type(f) is list and len(set(f)) == len(f) and set(f) <= ids, 'faults')
    return sha(encode(q))


def run(root, action, event, *args, data=None):
    check(re.fullmatch('series0[123]', event), 'event')
    index = int(event[-1])
    role = 'liaison' if action in ('claim','submit') else 'manager'
    permit, path = root/'permit.json', root/'events.db'
    private(root, True)
    raw = read(permit)
    c = parse(raw)
    token = private(path)[:2]
    clock = None
    last = None

    def guard():
        nonlocal last
        if clock is not None:
            last = series_clock.verify(clock, last)
        access(root, c, role)
        check(read(permit) == raw and private(path)[:2] == token, 'scope changed')
    guard()
    with closing(sqlite3.connect(path.as_uri()+'?mode=rw', uri=True, timeout=4)) as db:
        db.execute('PRAGMA synchronous=FULL')
        db.execute('BEGIN IMMEDIATE')
        (digest, cursor), = db.execute('SELECT * FROM authority')
        guarded = db.execute("SELECT 1 FROM sqlite_master WHERE name='clock'").fetchone() is not None
        check(guarded == ('clockPolicy' in c), 'clock policy changed')
        if guarded:
            from . import series_clock
            (blob, mark), = db.execute('SELECT anchor,mark FROM clock')
            check(sha(blob) == digest, 'clock anchor changed')
            clock, last = parse(blob), parse(mark)['last']
            check(clock_mark(digest, last) == mark, 'clock mark changed')
            check(clock['policy'] == c['clockPolicy'] == series_clock.POLICY
                  and clock['permit'] == sha(raw)
                  and clock['expires'] == c['expires'] * series_clock.NS
                  and clock['deadline'] == clock['start'] + clock['expires'] - clock['wall'],
                  'permit changed')
            check(type(last) is list and len(last) == 2 and all(type(n) is int for n in last),
                  'clock mark')
        else:
            check(digest == sha(raw), 'permit changed')
        guard()
        row = db.execute('SELECT body FROM events WHERE id=?', (event,)).fetchone()
        r = parse(row[0]) if row else None
        if guarded and row:
            check(r['envelope']['scope'] == digest and r['attempt'] == sha(encode(r['envelope'])),
                  'clock scope')
        can_send = False
        try:
            if action == 'stage':
                package, message = map(Path, args)
                blob, msg = read(package), read(message)
                doc = parse(blob)
                check(doc['event'] == event and event in msg.decode() and b'\0' not in msg, 'input')
                ids = [ident(item['id']) for item in doc['records']]
                check(12 <= len(ids) <= 16 and len(set(ids)) == len(ids), 'records')
                env = dict(team=c['team'], epoch=c['epoch'], event=event, scope=digest,
                           packageSHA256=sha(blob), messageSHA256=sha(msg), target=c['liaison'])
                if r:
                    check(r['envelope'] == env, 'envelope conflict')
                else:
                    check(index == cursor+1, 'unfinished prefix')
                    r = dict(envelope=env, package=doc, prompt=msg.decode(), attempt=sha(encode(env)),
                             phase='prepared')
            check(r is not None, 'not staged')
            phase = r['phase']
            result = {}
            if action == 'send':
                if phase == 'prepared':
                    r.update(phase='uncertain', intentAt=time.time())
                    can_send = True
                    result['prompt'] = r['prompt']
            elif action == 'bind':
                attempt, turn, proof = map(ident, args)
                check(attempt == r['attempt'] and phase in ('uncertain','bound','claimed','reported','frozen'),
                      'wrong attempt')
                if phase == 'uncertain':
                    check(not db.execute('SELECT 1 FROM events WHERE turn=?',(turn,)).fetchone(), 'turn reused')
                    r.update(turn=turn, receipt=proof, phase='bound')
                check((turn,proof) == (r['turn'],r['receipt']), 'receipt conflict')
            elif action == 'claim':
                check(phase in ('bound','claimed'), 'not claimable')
                if phase == 'bound':
                    r.update(phase='claimed', runId=secrets.token_hex(24), generation=1)
                result.update(runId=r['runId'], package=r['package'])
            elif action == 'submit':
                run_id, = args
                check(phase in ('claimed','reported') and run_id == r['runId'], 'late holder')
                h = report(data,event,r['package'])
                if phase == 'claimed':
                    r.update(phase='reported', report=data, reportSHA256=h)
                check(h == r['reportSHA256'], 'report conflict')
            elif action == 'reconcile':
                attempt, turn, run_id, expected, proof = map(ident,args)
                check(phase in ('claimed','reported') and attempt == r['attempt'] and
                      turn == r['turn'] and run_id == r['runId'], 'wrong original run')
                check(report(data,event,r['package']) == expected, 'original report mismatch')
                if phase == 'claimed':
                    r.update(phase='reported', report=data, reportSHA256=expected, reconciliation=proof)
                check(expected == r['reportSHA256'] and r.get('reconciliation', proof) == proof,
                      'reconciliation conflict')
            elif action == 'freeze':
                turn, expected, proof = map(ident,args)
                check(phase in ('reported','frozen') and turn == r['turn'] and
                      expected == r['reportSHA256'] == report(data,event,r['package']), 'completion mismatch')
                if phase == 'reported':
                    check(cursor+1 == index, 'gap')
                    r.update(phase='frozen', completion=proof)
                    db.execute('UPDATE authority SET completed=?',(index,))
                    cursor = index
                check(proof == r['completion'], 'proof conflict')
            elif action == 'stop':
                reason, = args
                check(phase != 'frozen', 'already completed')
                check(r.setdefault('failedAt',phase) == phase or phase == 'stopped','stage')
                check(r.setdefault('reason',ident(reason)) == reason, 'stop conflict')
                r['phase'] = 'stopped'
            elif action not in ('stage','status'):
                raise ValueError('method')
            if not row or encode(r) != row[0]:
                db.execute('INSERT INTO events VALUES (?,?,?) ON CONFLICT(id) DO UPDATE SET turn=excluded.turn, body=excluded.body',(event,r.get('turn'),encode(r)))
                db.execute('INSERT INTO audit VALUES (?,?,?,?)',(event,time.time(),action,r['phase']))
            guard()
            if guarded:
                db.execute('UPDATE clock SET mark=?', (clock_mark(digest, last),))
            db.commit()
        except ValueError as exc:
            db.rollback()
            db.execute('INSERT INTO audit VALUES (?,?,?,?)',(event,time.time(),action,str(exc)[:120]))
            db.commit()
            raise
        guard()
        result.update({k:v for k,v in r.items() if k not in ('package','prompt','report','runId')})
        if role == 'manager' and 'report' in r:
            result['report'] = r['report']
        return dict(result, completed=cursor,sendNow=can_send)
