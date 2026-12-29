// Local process evidence only. The trusted host authenticates both the user
// receipt and current bindings. This module has no transport or role discovery.
import fs from 'node:fs';
import path from 'node:path';
import {createHash, randomUUID} from 'node:crypto';
import {isDeepStrictEqual as equal} from 'node:util';

function requireThat(ok) {
  if (!ok) throw new Error('grant rejected');
}

function object(value, fields) {
  requireThat(value && Object.getPrototypeOf(value) === Object.prototype &&
    Reflect.ownKeys(value).length === fields.length &&
    fields.every(k => Object.getOwnPropertyDescriptor(value, k)?.enumerable &&
      Object.hasOwn(Object.getOwnPropertyDescriptor(value, k), 'value')));
}

function list(values) {
  requireThat(Array.isArray(values) && Object.getPrototypeOf(values) === Array.prototype && values.length > 0 &&
    Reflect.ownKeys(values).length === values.length + 1);
  for (let i = 0; i < values.length; i++) {
    const desc = Object.getOwnPropertyDescriptor(values, i);
    requireThat(desc?.enumerable && Object.hasOwn(desc, 'value'));
  }
}

function id(value) {
  requireThat(typeof value === 'string' && /^[a-zA-Z0-9][a-zA-Z0-9_.:-]{0,255}$/.test(value));
}

function digest(value) {
  requireThat(typeof value === 'string' && /^[0-9a-f]{64}$/.test(value));
}

function origin(o) {
  object(o, ['hostId','threadId','turnId','itemId','digest']);
  requireThat(o.hostId === 'local');
  [o.threadId,o.turnId,o.itemId].forEach(id);
  digest(o.digest);
}

function revision(n) {
  requireThat(Number.isSafeInteger(n) && n > 0);
}

function binding(b) {
  object(b, ['hostId','threadId','revision']);
  requireThat(b.hostId === 'local');
  id(b.threadId);
  revision(b.revision);
}

function team(t) {
  object(t, ['teamId','revision','manager','liaison','workers']);
  id(t.teamId);
  revision(t.revision);
  list(t.workers);
  [t.manager,t.liaison,...t.workers].forEach(binding);
}

function validate(g) {
  object(g, ['taskId','scopeDigest','origin','teams','expiresAt']);
  id(g.taskId);
  origin(g.origin);
  digest(g.scopeDigest);
  list(g.teams);
  const threads = new Set(), teams = new Set();
  for (const t of g.teams) {
    team(t);
    requireThat(!teams.has(t.teamId));
    teams.add(t.teamId);
    for (const b of [t.manager,t.liaison,...t.workers]) {
      requireThat(!threads.has(b.threadId));
      threads.add(b.threadId);
    }
  }
  if (threads.has(g.origin.threadId)) {
    requireThat(g.teams.length === 1 && g.teams[0].manager.threadId === g.origin.threadId);
  }
  requireThat(typeof g.expiresAt === 'string' &&
    /^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d{3})?Z$/.test(g.expiresAt) &&
    new Date(g.expiresAt).toISOString() ===
      (g.expiresAt.includes('.') ? g.expiresAt : g.expiresAt.slice(0,-1) + '.000Z'));
}

function route(r,g) {
  team(r.team);
  binding(r.from);
  binding(r.to);
  requireThat(r.scopeDigest === g.scopeDigest && g.teams.some(t => equal(t,r.team))
    && r.from.threadId !== r.to.threadId);
  const {manager,liaison,workers} = r.team;
  const ceo = b => g.origin.threadId !== manager.threadId && b.threadId === g.origin.threadId;
  const worker = b => workers.some(w => equal(w,b));
  switch (r.step) {
    case 'handoff': return ceo(r.from) && equal(r.to,manager);
    case 'research': return equal(r.from,manager) && equal(r.to,liaison);
    case 'dispatch':
    case 'rework': return equal(r.from,manager) && worker(r.to);
    case 'report': return (equal(r.to,manager) && (worker(r.from) || equal(r.from,liaison)))
      || (equal(r.from,manager) && ceo(r.to));
    default: return false;
  }
}

function receipt(o) {
  // Neither a changed digest nor a new task number makes a new receipt.
  return JSON.stringify([o.hostId,o.threadId,o.turnId,o.itemId]);
}

function encode(rows) {
  const sum = createHash('sha256').update(JSON.stringify(rows)).digest('hex');
  return Buffer.from(JSON.stringify({version:1,rows,sum}));
}

function directory(p) {
  const s = fs.lstatSync(p);
  requireThat(s.isDirectory() && s.uid === process.getuid() && (s.mode & 0o7777) === 0o700 &&
    fs.realpathSync.native(p) === p);
}

function sync(p) {
  const fd = fs.openSync(p,fs.constants.O_RDONLY | fs.constants.O_DIRECTORY | fs.constants.O_NOFOLLOW);
  try { fs.fsyncSync(fd); } finally { fs.closeSync(fd); }
}

const limit = 8 * 1024 * 1024;
function read(dir,file) {
  try { directory(dir); } catch (e) {
    if (e.code === 'ENOENT') return [];
    throw e;
  }
  const fd = fs.openSync(file,fs.constants.O_RDONLY | fs.constants.O_NOFOLLOW | fs.constants.O_NONBLOCK);
  try {
    const s = fs.fstatSync(fd);
    requireThat(s.isFile() && s.nlink === 1 && s.uid === process.getuid() &&
      (s.mode & 0o7777) === 0o600 && s.size <= limit);
    const data = fs.readFileSync(fd);
    const {rows} = JSON.parse(data.toString('utf8'));
    list(rows);
    const tasks = new Set(), receipts = new Set();
    for (const row of rows) {
      object(row,['grant','state']);
      validate(row.grant);
      const {taskId,origin:o} = row.grant;
      requireThat(['active','closed','revoked'].includes(row.state) &&
        !tasks.has(taskId) && !receipts.has(receipt(o)));
      tasks.add(taskId);
      receipts.add(receipt(o));
    }
    requireThat(encode(rows).equals(data));
    return rows;
  } finally { fs.closeSync(fd); }
}

function publish(root,dir,file,rows,initial=false) {
  const data = encode(rows);
  requireThat(data.length <= limit);
  if (initial) {
    fs.mkdirSync(dir,0o700);
    sync(root);
  }
  directory(dir);
  const tmp = path.join(dir,randomUUID());
  const fd = fs.openSync(tmp,'wx',0o600);
  try {
    fs.writeFileSync(fd,data);
    fs.fsyncSync(fd);
  } finally { fs.closeSync(fd); }
  fs.renameSync(tmp,file);
  sync(dir);
}

export function runGrant(root, request) {
  requireThat(typeof root === 'string' && path.isAbsolute(root));
  directory(root);
  const action = Object.getOwnPropertyDescriptor(request,'action')?.value;
  const issue = action === 'issue';
  requireThat(['issue','check','status','close','revoke'].includes(action));
  object(request,issue ? ['action','grant'] : action === 'check'
    ? ['action','taskId','scopeDigest','origin','team','from','to','step']
    : ['action','taskId','origin']);
  const g = issue ? request.grant : request;
  if (issue) validate(g);
  else { id(g.taskId); origin(g.origin); }
  const {taskId} = g;
  const lock = path.join(root,'.task-grant-lock');
  const dir = path.join(root,'.task-grant-v1');
  const file = path.join(dir,'ledger.json');
  fs.mkdirSync(lock,0o700);
  try {
    const rows = read(dir,file);
    let row = rows.find(r => r.grant.taskId === taskId);
    const replay = Boolean(row);
    if (issue && !row) {
      requireThat(!rows.some(r => receipt(r.grant.origin) === receipt(g.origin)));
      row = {grant:g,state:'active'};
      rows.push(row);
    }
    requireThat(row && equal(row.grant.origin,g.origin));
    const state = row.state === 'active' && Date.parse(row.grant.expiresAt) <= Date.now()
      ? 'expired' : row.state;
    const result = {ok:true,action,taskId,state};
    if (action === 'status') return result;
    if (issue || action === 'check') {
      requireThat(state === 'active' && (issue ? equal(row.grant,g) : route(request,row.grant)));
      if (issue && !replay) publish(root,dir,file,rows,rows.length === 1);
      return issue ? {...result,replay} : result;
    }
    const terminal = action === 'close' ? 'closed' : 'revoked';
    requireThat(row.state === terminal || row.state === 'active');
    if (row.state === terminal) return {...result,replay:true};
    row.state = terminal;
    publish(root,dir,file,rows);
    return {...result,state:terminal,replay:false};
  } finally { fs.rmdirSync(lock); }
}
