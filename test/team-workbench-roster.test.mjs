import test from 'node:test';
import assert from 'node:assert/strict';
import { access, mkdtemp, readFile, rm, writeFile } from 'node:fs/promises';
import { join } from 'node:path';
import { tmpdir } from 'node:os';
import { demoState } from '../src/demo.mjs';
import { buildDailyView } from '../src/metrics-daily-export.mjs';
import { readWorkbenchTeam } from '../src/team-workbench-data.mjs';
import { startTeamWorkbench } from '../src/team-workbench-server.mjs';

const from = '2026-09-05', to = '2026-09-07';
const asOf = '2026-09-07T15:00:00.000Z';
const now = () => Date.parse(asOf) + 1000;
const amount = { input: 10, cachedInput: 2, output: 3, reasoningOutput: 1, total: 13 };
const usage = (id, thread, model, values = {}, date = from) => ({
  id, hostId: 'fixture-host', threadId: 'fixture-' + thread,
  at: date + 'T02:00:00.000Z', turnId: null, model,
  usage: { ...amount, ...values }, source: { kind: 'fixture', ref: 'private-evidence' },
});
const report = (state, records = [], server = null) => buildDailyView(
  state,
  { schemaVersion: 1, teamId: state.team.id, records, links: [], diagnostics: [] },
  { from, to, asOf },
  server,
);

async function fixture(t) {
  const dir = await mkdtemp(join(tmpdir(), 'workbench-members-'));
  t.after(() => rm(dir, { recursive: true, force: true }));
  const state = demoState();
  const config = {
    teamId: state.team.id, name: 'Workspace label', statePath: join(dir, 'state.json'),
    metricsReportPath: join(dir, 'daily.json'),
  };
  const save = view => writeFile(config.metricsReportPath, JSON.stringify(view));
  const load = () => readWorkbenchTeam(config, { now, read: async () => state, projection: 'members' });
  return { dir, state, config, load, save };
}

test('members use only authenticated, scoped detail reads and never expand other views', async t => {
  const { dir, state, config, save } = await fixture(t);
  const manifestPath = join(dir, 'manifest.json');
  const other = { teamId: 'other', name: 'Other', statePath: join(dir, 'other.json') };
  await writeFile(manifestPath, JSON.stringify({ schemaVersion: 1, teams: [config, other] }));
  await save(report(state, [usage('one', 'worker-01', 'test-model')]));
  const paths = [];
  const service = await startTeamWorkbench({
    manifestPath, now, port: 0, read: async path => { paths.push(path); return state; },
  });
  t.after(() => service.close());
  const headers = { Authorization: 'Bearer ' + new URLSearchParams(new URL(service.url).hash.slice(1)).get('token') };
  const path = service.origin + '/api/workbench';
  const detail = path + '/details?view=members&teamId=';
  const url = detail + state.team.id;
  assert.equal((await fetch(url)).status, 401);
  assert.equal((await fetch(url, { headers: { ...headers, Origin: 'https://foreign.test' } })).status, 403);
  assert.equal((await fetch(url, { headers, method: 'POST' })).status, 405);
  for (const [target, status] of [[detail + 'foreign', 404], [url + '&teamId=other', 400],
    [url + '&view=metrics', 400], [url + '&path=x', 400], [detail, 400]]) {
    assert.equal((await fetch(target, { headers })).status, status);
  }
  assert.deepEqual(paths, []);
  const response = await fetch(url, { headers });
  assert.equal(response.status, 200);
  assert.equal(response.headers.get('cache-control'), 'no-store');
  const { teams } = await response.json();
  assert.equal(teams.length, 1);
  assert.equal(teams[0].projection, 'members');
  assert.equal(teams[0].roster.members.length, state.members.length);
  assert.equal(teams[0].metrics, null);
  assert.equal(teams[0].sources.timeline.status, 'not_loaded');
  assert.deepEqual(paths, [config.statePath]);
  const mismatch = (await (await fetch(detail + 'other', { headers })).json()).teams[0];
  assert.equal(mismatch.available, false);
  assert.equal(mismatch.roster, null);
  assert.equal(mismatch.sources.state.reason, 'identity_mismatch');
  assert.deepEqual(paths, [config.statePath, other.statePath]);
  for (const suffix of ['', '/overview?teamId=demo-team', ...['metrics', 'timeline', 'tasks'].map(
    view => '/details?teamId=demo-team&view=' + view)]) {
    const { teams: [team] } = await (await fetch(path + suffix, { headers })).json();
    assert.equal(team.available, true);
    assert.equal('roster' in team, false);
    if (team.projection === 'overview') assert.equal(team.sources.metrics.status, 'not_loaded');
  }
});

test('members include exited sessions, unknown usage, explicit zeroes, and distinct model totals', async t => {
  const { state, save, load } = await fixture(t);
  state.members[2].lifecycle = 'exited';
  const view = report(state, [
    usage('one', 'worker-01', 'model-a'),
    usage('two', 'worker-02', 'model-a'),
    usage('three', 'outside', null, { input: null, cachedInput: null, total: null }),
    usage('four', 'manager', 'model-a', { input: 0, cachedInput: 0, output: 0, reasoningOutput: 0, total: 0 }, to),
  ]);
  view.daily.limitations.push({ code: 'local_refresh_partial', summary: 'private-gap' });
  await save(view);
  const team = await load();
  assert.equal(team.sources.metrics.status, 'ready');
  const r = team.roster;
  assert.deepEqual([r.registryName, r.from, r.to, r.asOf, r.partial], [state.team.name, from, to, asOf, true]);
  const zero = [to, 0, 0, 0, 0, 0, 1];
  const worker = [from, 13, 11, 2, 8, 3, 1];
  const unknown = [from, null, null, null, null, 3, 1];
  assert.deepEqual(r.days, [[from, 26, 22, 4, 16, 9, 3], zero]);
  assert.deepEqual(r.unassigned, [unknown]);
  assert.deepEqual(r.members[0].days, [zero]);
  assert.deepEqual(r.members[1].days, []);
  assert.deepEqual(r.members[2], {
    name: state.members[2].name, role: 'Worker', thread: null, life: 'exited', days: [worker],
  });
  assert.deepEqual(r.members[3].days, [worker]);
  assert.deepEqual(r.models, [
    { name: 'model-a', days: [[from, 26, 22, 4, 16, 6, 2], zero] },
    { name: '未知模型', days: [unknown] },
  ]);
  assert.doesNotMatch(JSON.stringify(team), /private-gap|private-evidence|fixture-host|fixture-outside/);
});

test('single provider/model identifiers stay distinct without exposing paths or credentials', async t => {
  const { state, save, load } = await fixture(t);
  const safe = ['fixture-ai/gpt-7-sample', 'fixture-ai/gpt-7.1-mini', 'gpt-7.1-mini'];
  const unsafe = [
    null, '/private', 'C:/private', '../private', 'fixture-ai/..', 'fixture-ai/.env',
    'fixture-ai/private/log', 'fixture-ai/private.json', 'fixture-ai\\private', 'etc/passwd',
    'fixture-ai/sk-private', 'sk-private/sample', 'fixture-ai/token=private', 'Bearer private',
  ];
  await save(report(state, [...safe, ...unsafe].map((model, i) => usage('record-' + i, 'manager', model))));
  const { roster } = await load();
  assert.deepEqual(roster.models.map(m => m.name), [...safe, '未知模型']);
  assert.deepEqual(roster.models.map(m => m.days[0][6]), [1, 1, 1, unsafe.length]);
  assert.equal(roster.days[0][6], safe.length + unsafe.length);
  assert.doesNotMatch(JSON.stringify(roster), /private|passwd/);
});

test('Desktop chat targets require real sources, a local binding and a supported UUID', async t => {
  const { state, load } = await fixture(t);
  const threadId = '11111111-1111-7111-8111-111111111111';
  const member = state.members[2];
  const link = async () => (await load()).roster.members[2].thread;
  member.binding = { status: 'bound', hostId: 'local', threadId };
  assert.equal(await link(), null);
  state.team.source.kind = 'manual';
  assert.equal(await link(), null);
  for (const event of state.events) event.source.kind = 'manual';
  assert.equal(await link(), threadId);
  member.lifecycle = 'exited';
  assert.equal(await link(), threadId);
  for (const binding of [
    { status: 'bound', hostId: 'remote', threadId },
    { status: 'bound', hostId: 'local', threadId: 'pending:' + threadId },
    { status: 'bound', hostId: 'local', threadId: 'app-placeholder' },
    { status: 'bound', hostId: 'local', threadId: '11111111-1111-7111-0111-111111111111' },
    { status: 'missing', hostId: 'local', threadId },
    { status: 'creating', pendingId: threadId },
  ]) {
    member.binding = binding;
    assert.equal(await link(), null);
  }
});

test('unknown, rebound or ambiguous identities never donate historical usage to a different session', async t => {
  const { state, save, load } = await fixture(t);
  const view = report(state, ['worker-01', 'worker-02', 'worker-03', 'worker-04', 'liaison']
    .map((worker, i) => usage('r' + i, worker, 'model-a')));
  view.daily.days[0].byMember.find(row => row.memberId === 'worker-04').memberId = 'private-orphan';
  state.members[1].binding = { status: 'creating', pendingId: 'private-pending' };
  state.members[2].binding.threadId = 'replacement';
  state.members[3].binding.hostId = 'private-other-host';
  const old = structuredClone(state.rounds[0]);
  old.id = 'old';
  old.members[4].binding.threadId = 'private-prior-thread';
  state.rounds.push(old);
  await save(view);
  const { roster, sources } = await load();
  assert.equal(sources.metrics.status, 'ready');
  assert.equal(roster.members[1].thread, null);
  assert.equal(roster.members[1].life, 'unknown');
  assert.ok(roster.members.every(m => m.days.length === 0));
  assert.deepEqual(roster.unassigned, [[from, 65, 55, 10, 40, 15, 5]]);
  assert.deepEqual(roster.days, roster.unassigned);
  assert.deepEqual(roster.models[0].days, roster.days);
  assert.doesNotMatch(JSON.stringify(roster), /private-|fixture-worker-01|fixture-liaison/);
});

test('missing, corrupt, foreign and empty daily reports never fabricate zeroes or erase validated members', async t => {
  const { state, config, save, load } = await fixture(t);
  const check = async status => {
    const team = await load();
    assert.equal(team.available, true);
    assert.equal(team.sources.metrics.status, status);
    assert.equal(team.roster.members.length, state.members.length);
    assert.ok(team.roster.members.every(m => m.days.length === 0));
    assert.deepEqual(team.roster.days, []);
    assert.deepEqual(team.roster.models, []);
    assert.deepEqual(team.roster.unassigned, []);
    if (status !== 'ready') assert.equal(team.roster.asOf, null);
  };
  await check('unavailable');
  await writeFile(config.metricsReportPath, 'bad json');
  await check('unavailable');
  await save(report(state));
  await check('ready');
  for (const damage of [
    v => { v.daily.teamId = 'other'; },
    v => { v.daily.sourceVersion = state.version + 1; },
    v => { v.daily.days[0].totals.total.known = -1; },
    v => { v.daily.days[0].byModel[0].metrics.output.known++; },
    v => { v.daily.days[0].byRole[3].role = 'Worker'; },
    v => { v.daily.days.push(v.daily.days[0]); },
    v => { v.daily.days[0].byMember.push(v.daily.days[0].byMember[2]); },
  ]) {
    const v = report(state, [usage('one', 'worker-01', 'test-model')]);
    damage(v);
    await save(v);
    await check('unavailable');
  }
  delete config.metricsReportPath;
  await check('not_configured');
});

test('linked teams reject mismatched Registry reports and sanitize presentation fields', async t => {
  const { state, dir, config, load, save } = await fixture(t);
  state.schemaVersion = 2;
  state.registry = {
    registryId: 'fixture-registry', registryPath: join(dir, 'registry.json'), teamId: state.team.id,
    migrationId: 'fixture-migration', sourceSha256: 'a'.repeat(64), sourceVersion: 0,
    phase: 'active', teamRevision: 1, readyMemberIds: ['manager'],
  };
  state.members[2].name = 'Demo password=private-name';
  const v = report(state, [usage('one', 'worker-01', 'Bearer private-model')], {
    registryId: 'different', teamId: state.team.id, sourceKind: 'fixture', records: [],
  });
  await save(v);
  assert.equal((await load()).sources.metrics.status, 'unavailable');
  v.serverMcp.registryId = state.registry.registryId;
  await save(v);
  const before = await readFile(config.metricsReportPath, 'utf8');
  const team = await load();
  assert.equal(team.sources.metrics.status, 'ready');
  assert.equal(team.roster.models.length, 1);
  assert.doesNotMatch(JSON.stringify(team), /private-|fixture-registry|fixture-migration|fixture-host|sourceRefs/);
  assert.equal(await readFile(config.metricsReportPath, 'utf8'), before);
  const failed = await readWorkbenchTeam(config, {
    now, projection: 'members', read: async () => { throw Error('private-binding-error'); },
  });
  assert.equal(failed.available, false);
  assert.equal(failed.roster, null);
  assert.equal(failed.sources.metrics.status, 'unknown');
  assert.doesNotMatch(JSON.stringify(failed), /private-/);
});

test('members reuse published data without scheduling a configured metrics refresh', async t => {
  const { dir, state, config, save } = await fixture(t);
  const manifestPath = join(dir, 'manifest.json');
  const metricsRefreshConfigPath = join(dir, 'refresh.json');
  const cacheRoot = join(dir, 'cache');
  await writeFile(manifestPath, JSON.stringify({ schemaVersion: 1, teams: [config], metricsRefreshConfigPath }));
  await writeFile(metricsRefreshConfigPath, JSON.stringify({
    schemaVersion: 1, authorizationRef: 'test', hostId: 'fixture-host', manifestPath, cacheRoot,
    registryPath: join(dir, 'registry.json'), indexPath: join(dir, 'unused.sqlite'),
    sessionRoots: [join(dir, 'unused')], observationRoot: join(dir, 'events'), from: state.updatedAt,
  }));
  await save(report(state, [usage('one', 'worker-01', 'test-model')]));
  let reads = 0;
  const service = await startTeamWorkbench({
    manifestPath, now, port: 0, read: async () => { reads++; return state; },
  });
  try {
    const headers = { Authorization: 'Bearer ' + new URL(service.url).hash.slice(7) };
    const url = service.origin + '/api/workbench/details?view=members&teamId=demo-team';
    const first = (await (await fetch(url, { headers })).json()).teams[0];
    assert.equal(first.roster.days.length, 1);
    assert.equal(first.sources.roster.status, 'ready');
    assert.equal(first.roster.partial, false);
    await save(report(state));
    const second = (await (await fetch(url, { headers })).json()).teams[0];
    assert.deepEqual(second.roster.days, []);
  } finally {
    await service.close();
  }
  assert.equal(reads, 2);
  await assert.rejects(access(cacheRoot), { code: 'ENOENT' });
});

test('public studio and members assets remain isolated from server modules', async t => {
  const { dir, config } = await fixture(t);
  const manifestPath = join(dir, 'manifest.json');
  await writeFile(manifestPath, JSON.stringify({ schemaVersion: 1, teams: [config] }));
  const service = await startTeamWorkbench({ manifestPath, now, port: 0 });
  t.after(() => service.close());
  for (const asset of ['team-workbench.css', 'team-workbench-studio.mjs',
    'team-workbench-members.mjs', 'team-workbench-members.css']) {
    const type = asset.endsWith('.css') ? 'text/css' : 'text/javascript';
    const url = service.origin + '/' + asset;
    const res = await fetch(url);
    assert.equal(res.status, 200, asset);
    assert.equal(res.headers.get('content-type'), type + '; charset=utf-8');
    assert.equal(res.headers.get('cache-control'), 'no-store');
    assert.equal((await fetch(url + '?path=private')).status, 404);
  }
  for (const module of ['roster', 'data', 'server'])
    assert.equal((await fetch(service.origin + '/team-workbench-' + module + '.mjs')).status, 404);
  assert.equal((await fetch(service.origin + '/team-workbench-studio.css')).status, 404);
});
