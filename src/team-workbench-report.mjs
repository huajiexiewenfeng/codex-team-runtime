import { resolve, dirname, basename, join } from 'node:path';
import { mkdir, realpath, stat } from 'node:fs/promises';
import { readState, atomicWrite } from './store.mjs';
import { withFileLocks } from './registry-projection.mjs';
import { readTimelineJson } from './dashboard-timeline.mjs';
import { validateCaller } from './runtime.mjs';

const check = (ok, message) => {
  if (!ok) throw Error(message);
};
const id = (x) => typeof x === 'string' && /^[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}$/.test(x);
const shape = (x, keys) =>
  check(
    x &&
      typeof x === 'object' &&
      !Array.isArray(x) &&
      Object.keys(x).every((k) => keys.includes(k)),
    'Invalid Manager report fields',
  );
const text = (x, max = 1000) =>
  check(typeof x === 'string' && x.trim().length && x.length <= max, 'Invalid Manager report text');
const iso = (x) =>
  check(
    typeof x === 'string' && Number.isFinite(Date.parse(x)) && new Date(x).toISOString() === x,
    'Invalid Manager report time',
  );
const fields = [
  'id',
  'title',
  'userRequest',
  'status',
  'current',
  'recentCompleted',
  'blockers',
  'decisions',
  'roundIds',
  'taskIds',
];
function goalShape(g, persisted = false) {
  shape(g, [...fields, ...(persisted ? ['updatedAt', 'sourceVersion', 'author'] : [])]);
  check(id(g.id), 'Invalid goal id');
  text(g.title, 256);
  text(g.userRequest, 8000);
  check(['active', 'completed', 'paused', 'cancelled'].includes(g.status), 'Invalid goal status');
  for (const key of ['current', 'recentCompleted', 'blockers', 'decisions']) {
    check(Array.isArray(g[key]) && g[key].length <= 32, 'Invalid goal report items');
    g[key].forEach((x) => text(x));
  }
  for (const key of ['roundIds', 'taskIds'])
    check(
      Array.isArray(g[key]) &&
        g[key].length <= 10000 &&
        g[key].every(id) &&
        new Set(g[key]).size === g[key].length,
      'Invalid explicit goal association',
    );
  if (persisted) {
    iso(g.updatedAt);
    check(
      Number.isSafeInteger(g.sourceVersion) && g.sourceVersion >= 0,
      'Invalid report source version',
    );
    shape(g.author, ['memberId', 'hostId', 'threadId']);
    check(id(g.author.memberId), 'Invalid Manager author');
    validateCaller({ hostId: g.author.hostId, threadId: g.author.threadId });
  }
  return g;
}
function validateReport(r, teamId) {
  shape(r, ['schemaVersion', 'teamId', 'version', 'updatedAt', 'goals']);
  check(
    r.schemaVersion === 1 &&
      r.teamId === teamId &&
      Number.isSafeInteger(r.version) &&
      r.version >= 1,
    'Invalid Manager report identity/version',
  );
  iso(r.updatedAt);
  check(Array.isArray(r.goals) && r.goals.length <= 100, 'Invalid Manager goals');
  const seen = new Set();
  for (const g of r.goals) {
    goalShape(g, true);
    check(!seen.has(g.id) && g.updatedAt <= r.updatedAt, 'Invalid Manager goal history');
    seen.add(g.id);
  }
  return r;
}
export function workbenchTaskCounts(tasks) {
  const unique = [...new Map(tasks.map((t) => [t.id, t])).values()];
  const cancelled = unique.filter((t) => t.status === 'cancelled').length;
  return {
    approved: unique.filter((t) => t.status === 'approved').length,
    denominator: unique.length - cancelled,
    cancelled,
    total: unique.length,
  };
}
export function projectWorkbenchRounds(state, clean = (x) => x) {
  const rows = state.rounds.map((r) => {
    const tasks = state.tasks.filter((t) => t.roundId === r.id);
    return {
      id: r.id,
      title: clean(r.title),
      status: r.status,
      openedAt: r.openedAt,
      closedAt: r.closedAt,
      taskIds: tasks.map((t) => t.id),
      counts: workbenchTaskCounts(tasks),
    };
  });
  return {
    open: rows
      .filter((r) => r.status === 'open')
      .sort((a, b) => (b.openedAt ?? '').localeCompare(a.openedAt ?? '')),
    recentClosed: rows
      .filter((r) => r.status !== 'open')
      .sort((a, b) => (b.closedAt ?? '').localeCompare(a.closedAt ?? ''))
      .slice(0, 5),
  };
}
export async function readWorkbenchManagerReport(
  path,
  state,
  { clean = (x) => x, now = Date.now } = {},
) {
  const empty = {
    status: path ? 'missing' : 'not_configured',
    updatedAt: null,
    stale: false,
    stateAdvanced: false,
    goals: [],
  };
  if (!path) return empty;
  let report;
  try {
    report = validateReport(await readTimelineJson(path, 2 * 1024 * 1024), state.team.id);
    check(Date.parse(report.updatedAt) <= now(), 'Future Manager report');
  } catch (error) {
    return { ...empty, status: error.code === 'ENOENT' ? 'missing' : 'unavailable' };
  }
  const manager = state.members.find(
    (m) =>
      m.role === 'Manager' &&
      m.lifecycle === 'active' &&
      m.binding.status === 'bound' &&
      (state.schemaVersion !== 2 || state.registry.readyMemberIds.includes(m.id)),
  );
  if (!manager) return { ...empty, status: 'stale_binding', stale: true };
  // A Worker or foreign member record is never accepted as a Manager-produced report.
  const managerHistory = [...state.members, ...state.rounds.flatMap((r) => r.members ?? [])].filter(
    (m) => m.role === 'Manager' && m.binding.status === 'bound',
  );
  if (
    report.goals.some(
      (g) =>
        !managerHistory.some(
          (m) =>
            m.id === g.author.memberId &&
            m.binding.hostId === g.author.hostId &&
            m.binding.threadId === g.author.threadId,
        ),
    )
  )
    return { ...empty, status: 'unavailable' };
  const goals = report.goals.map((g) => {
    const bindingCurrent =
      g.author.memberId === manager.id &&
      g.author.hostId === manager.binding.hostId &&
      g.author.threadId === manager.binding.threadId;
    const scopeValid =
      g.roundIds.every((id) => state.rounds.some((r) => r.id === id)) &&
      g.taskIds.every((id) => state.tasks.some((t) => t.id === id));
    const associated = scopeValid
      ? state.tasks.filter((t) => g.taskIds.includes(t.id) || g.roundIds.includes(t.roundId))
      : [];
    return {
      id: g.id,
      title: clean(g.title),
      userRequest: clean(g.userRequest),
      status: g.status,
      updatedAt: g.updatedAt,
      current: g.current.map(clean),
      recentCompleted: g.recentCompleted.map(clean),
      blockers: g.blockers.map(clean),
      decisions: g.decisions.map(clean),
      roundIds: g.roundIds,
      taskIds: g.taskIds,
      counts:
        scopeValid && (g.roundIds.length || g.taskIds.length)
          ? workbenchTaskCounts(associated)
          : null,
      stale: !bindingCurrent || !scopeValid || g.sourceVersion > state.version,
      stateAdvanced: bindingCurrent && scopeValid && g.sourceVersion < state.version,
      sourceVersion: g.sourceVersion,
      stateVersion: state.version,
      contentFreshness: !bindingCurrent
        ? 'invalid-binding'
        : !scopeValid
          ? 'invalid-association'
          : g.sourceVersion > state.version
            ? 'future-version'
            : g.sourceVersion < state.version
              ? 'state-advanced'
              : 'current',
      association: 'explicit',
      bindingCurrent,
    };
  });
  const current = goals.filter((g) => !g.stale);
  return {
    status: current.length
      ? 'ready'
      : goals.some((g) => g.bindingCurrent)
        ? 'unavailable'
        : 'stale_binding',
    updatedAt: report.updatedAt,
    stale: goals.some((g) => g.stale),
    stateAdvanced: goals.some((g) => g.stateAdvanced),
    goals: goals.map(({ bindingCurrent, ...g }) => g),
  };
}
export async function upsertWorkbenchManagerReport({
  team,
  request,
  pythonExecutable,
  read = readState,
  now = Date.now,
  hostContext = { threadId: process.env.CODEX_THREAD_ID, hostId: process.env.CODEX_HOST_ID },
  inputPaths = [],
}) {
  check(team?.managerReportPath, 'Manager report path is not configured');
  shape(request, ['team_id', 'actor_host_id', 'actor_thread_id', 'reason', 'goal']);
  check(request.team_id === team.teamId, 'Report team mismatch');
  check(request.reason === 'manual', 'Report reason must be manual');
  validateCaller({ hostId: request.actor_host_id, threadId: request.actor_thread_id });
  goalShape(request.goal);
  if (hostContext.threadId)
    check(
      hostContext.threadId === request.actor_thread_id,
      'Current host thread does not match report caller',
    );
  if (hostContext.hostId)
    check(
      hostContext.hostId === request.actor_host_id,
      'Current host does not match report caller',
    );
  await assertWorkbenchReportPaths({ teams: [team], inputPaths });
  const path = resolve(team.managerReportPath);
  const initial = await read(team.statePath, pythonExecutable ? { python: pythonExecutable } : {});
  check(
    initial.team.id === team.teamId &&
      initial.members.some(
        (m) =>
          m.role === 'Manager' &&
          m.lifecycle === 'active' &&
          m.binding.status === 'bound' &&
          m.binding.hostId === request.actor_host_id &&
          m.binding.threadId === request.actor_thread_id,
      ),
    'Active bound Manager caller required',
  );
  check(
    request.goal.roundIds.every((id) => initial.rounds.some((r) => r.id === id)) &&
      request.goal.taskIds.every((id) => initial.tasks.some((t) => t.id === id)),
    'Unknown or foreign goal association',
  );
  await mkdir(dirname(path), { recursive: true });
  return withFileLocks([path + '.lock'], async () => {
    const state = await read(team.statePath, pythonExecutable ? { python: pythonExecutable } : {});
    check(state.team.id === team.teamId, 'Report team mismatch');
    const manager = state.members.find(
      (m) =>
        m.role === 'Manager' &&
        m.lifecycle === 'active' &&
        m.binding.status === 'bound' &&
        m.binding.hostId === request.actor_host_id &&
        m.binding.threadId === request.actor_thread_id,
    );
    check(
      manager && (state.schemaVersion !== 2 || state.registry.readyMemberIds.includes(manager.id)),
      'Active ready bound Manager caller required',
    );
    const g = request.goal;
    check(
      g.roundIds.every((id) => state.rounds.some((r) => r.id === id)) &&
        g.taskIds.every((id) => state.tasks.some((t) => t.id === id)),
      'Unknown or foreign goal association',
    );
    const at = new Date(now()).toISOString();
    check(at >= state.updatedAt, 'Report time precedes state');
    let prior = null;
    try {
      prior = validateReport(await readTimelineJson(path, 2 * 1024 * 1024), team.teamId);
    } catch (e) {
      if (e.code !== 'ENOENT') throw e;
    }
    if (prior) check(prior.updatedAt <= at, 'Report clock regression');
    const nextGoal = {
      ...structuredClone(g),
      updatedAt: at,
      sourceVersion: state.version,
      author: {
        memberId: manager.id,
        hostId: manager.binding.hostId,
        threadId: manager.binding.threadId,
      },
    };
    const old = prior?.goals.find((x) => x.id === g.id);
    if (
      old &&
      old.sourceVersion === nextGoal.sourceVersion &&
      JSON.stringify(old.author) === JSON.stringify(nextGoal.author) &&
      fields.every((k) => JSON.stringify(old[k]) === JSON.stringify(nextGoal[k]))
    )
      return {
        status: 'unchanged',
        teamId: team.teamId,
        goalId: g.id,
        version: prior.version,
        updatedAt: old.updatedAt,
      };
    const goals = (prior?.goals ?? []).filter((x) => x.id !== g.id);
    goals.push(nextGoal);
    check(goals.length <= 100, 'Manager goal limit');
    const next = {
      schemaVersion: 1,
      teamId: team.teamId,
      version: (prior?.version ?? 0) + 1,
      updatedAt: at,
      goals,
    };
    validateReport(next, team.teamId);
    const serialized = JSON.stringify(next, null, 2) + '\n';
    check(Buffer.byteLength(serialized) <= 2 * 1024 * 1024, 'Manager report size limit');
    await atomicWrite(path, serialized);
    return {
      status: 'recorded',
      teamId: team.teamId,
      goalId: g.id,
      version: next.version,
      updatedAt: at,
    };
  });
}

async function fileIdentity(path) {
  const absolute = resolve(path);
  let canonical;
  try {
    canonical = await realpath(absolute);
  } catch (e) {
    if (e.code !== 'ENOENT') throw e;
    const parent = dirname(absolute);
    if (parent === absolute) throw e;
    canonical = join((await fileIdentity(parent)).path, basename(absolute));
  }
  let info = null;
  try {
    info = await stat(absolute);
  } catch (e) {
    if (e.code !== 'ENOENT') throw e;
  }
  return {
    path: process.platform === 'win32' ? canonical.toLowerCase() : canonical,
    file: info?.isFile() && info.ino ? String(info.dev) + ':' + String(info.ino) : null,
  };
}
export async function assertWorkbenchReportPaths({ teams, inputPaths = [] }) {
  if (!teams.some((t) => t.managerReportPath)) return;
  const sources = [
    ...inputPaths,
    ...teams.flatMap((t) =>
      [t.statePath, t.metricsReportPath, t.timelineIndexPath].filter(Boolean),
    ),
  ];
  for (const team of teams) {
    if (team.timelineIndexPath)
      try {
        const index = await readTimelineJson(team.timelineIndexPath, 4 * 1024 * 1024);
        if (Array.isArray(index.reports))
          for (const r of index.reports)
            if (typeof r?.path === 'string')
              sources.push(resolve(dirname(team.timelineIndexPath), r.path));
      } catch {}
    try {
      const s = await readTimelineJson(team.statePath);
      if (typeof s?.registry?.registryPath === 'string')
        sources.push(resolve(s.registry.registryPath));
    } catch {}
  }
  const inputs = await Promise.all(sources.map(fileIdentity)),
    outputs = [];
  for (const team of teams) {
    if (!team.managerReportPath) continue;
    const output = await fileIdentity(team.managerReportPath);
    check(
      !inputs.some((x) => x.path === output.path || (x.file && x.file === output.file)),
      'Manager report aliases an input/source file',
    );
    check(
      !outputs.some((x) => x.path === output.path || (x.file && x.file === output.file)),
      'Teams must not share a Manager report',
    );
    outputs.push(output);
  }
}
