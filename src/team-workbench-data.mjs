import { resolve, dirname, isAbsolute } from 'node:path';
import { access } from 'node:fs/promises';
import { execFile } from 'node:child_process';
import { createHash } from 'node:crypto';
import { promisify } from 'node:util';
import { readState } from './store.mjs';
import { snapshot, validate } from './runtime.mjs';
import { taskProgress } from './progress-summary.mjs';
import { readTimelineJson, loadDashboardTimelineReport } from './dashboard-timeline.mjs';
import { readTimelineIndex } from './dashboard-timeline-index.mjs';
import {
  readWorkbenchManagerReport,
  projectWorkbenchRounds,
  assertWorkbenchReportPaths,
} from './team-workbench-report.mjs';
import { renderDailyMetrics } from './metrics-daily-export.mjs';
import { projectWorkbenchRoster } from './team-workbench-roster.mjs';

// This budget belongs only to the read-only workbench, not business runtime calls.
export const WORKBENCH_EXPORT_TIMEOUT_MS = 60_000;

function stateFailureReason(error) {
  let current = error;
  for (let depth = 0; current && depth < 8; depth++, current = current.cause) {
    // Only the known exporter wrapper establishes that the child timeout came
    // from Registry export. File/network timeouts are not exporter timeouts.
    if (
      typeof current.message === 'string' &&
      current.message.startsWith('Registry exporter failed:')
    ) {
      const child = current.cause;
      if (child?.code === 'ETIMEDOUT') return 'timeout';
      // This execFile call has no AbortSignal. Its timeout terminates with
      // killed + SIGTERM + null code; buffer/exit/foreign-signal failures do not.
      if (child?.killed === true && child.signal === 'SIGTERM' && child.code === null)
        return 'timeout';
    }
    if (current.code === 'WORKBENCH_IDENTITY_MISMATCH') return 'identity_mismatch';
    if (current.code === 'ENOENT') return 'missing';
  }
  return 'source_unavailable';
}

const validId = (x) => typeof x === 'string' && /^[a-zA-Z0-9][a-zA-Z0-9_.:-]{0,127}$/.test(x);
const pathValue = (x) => typeof x === 'string' && x.trim() && !x.includes('\0');
const date = (x) => (typeof x === 'string' && Number.isFinite(Date.parse(x)) ? x : null);
const number = (x) => (Number.isFinite(x) && x >= 0 ? x : null);
// Only presentation strings are accepted; evidence, commands, paths and log bodies are never projected.
export const safeText = (x) =>
  typeof x === 'string'
    ? x
        .slice(0, 8000)
        .replace(/(?:[a-zA-Z]:[\\/]|\\\\)[^\s，。；]+/g, '[local path]')
        .replace(/\/(?:Users|home|tmp|var|mnt|workspace)\/[^\s，。；]+/g, '[local path]')
        .replace(
          /Bearer\s+\S+|(?:token|password|secret|api[_-]?key)\s*[:=]\s*[^\s,;]+/gi,
          '[redacted]',
        )
    : '';
export async function loadWorkbenchManifest(manifestPath) {
  const path = resolve(manifestPath),
    m = await readTimelineJson(path, 1024 * 1024);
  if (
    m?.schemaVersion !== 1 ||
    !Array.isArray(m.teams) ||
    m.teams.length > 100 ||
    !m.teams.length ||
    Object.keys(m).some(
      (k) => !['schemaVersion', 'teams', 'controlRoot', 'pythonExecutable', 'metricsRefreshConfigPath'].includes(k),
    )
  )
    throw Error('Invalid workbench manifest');
  if (
    (m.controlRoot !== undefined && !pathValue(m.controlRoot)) ||
    (m.metricsRefreshConfigPath !== undefined && !pathValue(m.metricsRefreshConfigPath)) ||
    (m.pythonExecutable !== undefined && !pathValue(m.pythonExecutable))
  )
    throw Error('Invalid workbench manifest');
  const seen = new Set(),
    teams = m.teams.map((t) => {
      if (
        !t ||
        !validId(t.teamId) ||
        seen.has(t.teamId) ||
        typeof t.name !== 'string' ||
        !t.name.trim() ||
        !pathValue(t.statePath) ||
        Object.keys(t).some(
          (k) =>
            ![
              'teamId',
              'name',
              'statePath',
              'metricsReportPath',
              'timelineIndexPath',
              'managerReportPath',
            ].includes(k),
        )
      )
        throw Error('Invalid workbench team');
      seen.add(t.teamId);
      const result = {
        teamId: t.teamId,
        name: safeText(t.name),
        statePath: resolve(dirname(path), t.statePath),
      };
      for (const key of ['metricsReportPath', 'timelineIndexPath', 'managerReportPath'])
        if (t[key] !== undefined) {
          if (!pathValue(t[key])) throw Error('Invalid workbench source');
          result[key] = resolve(dirname(path), t[key]);
        }
      if (
        result.managerReportPath &&
        Object.values(result).filter((v) => typeof v === 'string' && v === result.managerReportPath)
          .length > 1
      )
        throw Error('Manager report must use a separate file');
      return result;
    });
  await assertWorkbenchReportPaths({ teams, inputPaths: [path] });
  return {
    teams,
    manifestPath: path,
    controlRoot: m.controlRoot ? resolve(dirname(path), m.controlRoot) : undefined,
    pythonExecutable: m.pythonExecutable,
    metricsRefreshConfigPath: m.metricsRefreshConfigPath ? resolve(dirname(path),m.metricsRefreshConfigPath) : undefined,
  };
}
const metricSet = (m) =>
  Object.fromEntries(
    ['input', 'cachedInput', 'nonCachedInput', 'output', 'reasoningOutput', 'net', 'total'].map(
      (k) => [
        k,
        { known: m[k].known, knownRecords: m[k].knownRecords, missingRecords: m[k].missingRecords },
      ],
    ),
  );
async function readMetricsReport(path, state) {
  const r = await readTimelineJson(path);
  renderDailyMetrics(r);
  if (r.daily.teamId !== state.team.id) throw Error('Wrong metrics team');
  const server = r.serverMcp;
  if (
    server &&
    (server.teamId !== state.team.id ||
      (state.schemaVersion === 2 && server.registryId !== state.registry.registryId))
  )
    throw Error('Wrong MCP source identity');
  return r;
}
function projectMetrics(r, state) {
  const d = r.daily;
  const server = r.serverMcp;
  const calls = (server?.events ?? []).map(({ event: e }) => {
    const c = e.workContext;
    const explicit =
      c?.scope === 'task' &&
      c.teamId === state.team.id &&
      state.tasks.some((t) => t.id === c.taskId && t.roundId === c.roundId)
        ? c.taskId
        : c
          ? null
          : (e.worker?.taskId ?? e.dispatch?.taskId ?? e.notice?.taskId ?? null);
    const task = state.tasks.some((t) => t.id === explicit) ? explicit : null;
    return {
      at: e.completedAt,
      role: e.role,
      tool: e.tool,
      reason: e.reason,
      result: e.outcome,
      durationMs: number(e.durationMs),
      taskId: task,
    };
  });
  return {
    status: 'ready',
    asOf: d.asOf,
    from: d.from,
    to: d.to,
    timeZone: d.timeZone,
    sourceVersion: d.sourceVersion,
    coverage: d.limitations.some(x => x.code === 'local_refresh_partial') ? 'partial' : 'unverified',
    days: d.days.map((day) => ({
      date: day.date,
      records: day.records,
      totals: metricSet(day.totals),
      byRole: day.byRole.map((r) => ({ role: r.role, metrics: metricSet(r.metrics) })),
      mcp: server ? server.days.find((x) => x.date === day.date) : null,
    })),
    mcp: {
      source: server ? server.sourceKind : 'usage-record-observation',
      coverage: 'unverified',
      calls: server
        ? calls
        : r.mcpCalls.map((c) => ({
            at: c.at,
            role: c.role,
            tool: c.tool,
            reason: c.reason,
            result: c.result,
            durationMs: null,
            taskId: null,
          })),
      unattributedCalls: server ? calls.filter((c) => c.taskId === null).length : r.mcpCalls.length,
    },
    taskAttribution: 'explicit-only',
    taskTokens: null,
  };
}
async function timeline(path, state, taskId) {
  const r = await loadDashboardTimelineReport(path, state, taskId),
    events = new Map(r.events.map((e) => [e.eventId, e]));
  const intervals = (rows) =>
    (rows ?? []).map((s) => ({
      kind: safeText(s.kind),
      startAt: date(events.get(s.startEventId)?.observedAt),
      endAt: date(events.get(s.endEventId)?.observedAt),
      durationMs: number(s.durationMs),
      completionKnown: typeof s.completionKnown === 'boolean' ? s.completionKnown : null,
      missingReason: safeText(s.missingReason) || null,
      tool: safeText(events.get(s.startEventId)?.tool) || null,
      role: safeText(events.get(s.startEventId)?.role) || null,
    }));
  return {
    status: 'ready',
    coverage: 'partial',
    association: 'analyst-scoped',
    endToEndMs: number(r.endToEndMs),
    observedToolUnionMs: number(r.observedToolUnionMs),
    stages: (r.businessTimeline?.stages ?? []).map((s) => ({
      status: safeText(s.status),
      startAt: date(s.declaredStartAt),
      endAt: date(s.declaredEndAt),
      durationMs: number(s.durationMs),
    })),
    tools: intervals(r.spans),
    asyncSpans: intervals(r.asyncSpans),
    processSpans: intervals(r.processSpans),
    gaps: intervals(r.gaps),
    missing: (r.coverage.missing ?? []).map(safeText),
    stale: !!r.businessTimeline && r.businessTimeline.sourceVersion !== state.version,
  };
}
function projectCurrentBlocker(blocker) {
  if (!blocker) return undefined;
  return {
    needsUser: ['user', 'operator', 'human', '用户', '人工'].includes(blocker.who?.toLowerCase()),
    summary: safeText(blocker.reason ?? blocker.needs ?? 'unknown'),
  };
}
// Pool size and available capacity come from the installed Registry reader.
// "Idle" here only means no recorded busy task or other known admission hold.
export function poolSummary(state, pool) {
  const {memberIds, maxDynamicWorkers, reserved, available} = pool;
  if (pool.registryId !== state.registry.registryId || pool.teamId !== state.team.id ||
      pool.teamRevision !== state.registry.teamRevision || !Array.isArray(memberIds) ||
      new Set(memberIds).size !== memberIds.length ||
      ![maxDynamicWorkers, reserved, available].every(n => Number.isSafeInteger(n) && n >= 0) ||
      available !== Math.max(0, maxDynamicWorkers - reserved - memberIds.length))
    throw Error('Pool projection mismatch');
  let busy = 0, held = 0;
  const ready = new Set(state.registry.readyMemberIds);
  for (const id of memberIds) {
    if (!state.members.some(m => m.id === id && m.role === 'Worker' && m.lifecycle === 'active'))
      throw Error('Unverified pool member');
    const tasks = state.tasks.filter(t => t.workerId === id);
    if (tasks.some(t => !['approved', 'cancelled', 'queued'].includes(t.status))) busy++;
    else if (!ready.has(id) || tasks.some(t => t.status === 'queued' || t.handoffRisk ||
        t.dispatchRisk || t.revocation?.execution === 'unknown')) held++;
  }
  return {size:memberIds.length, maxDynamicWorkers, busy, idle:memberIds.length-busy-held,
    held, reserved, available};
}

async function readPool(state, python, timeout) {
  if (state.schemaVersion !== 2) return undefined;
  const registry = state.registry.registryPath;
  const suffix = createHash('sha256').update(state.team.id).digest('hex').slice(0,24);
  try {
    await access(registry + '.pool-' + suffix + '.json');
  } catch (e) {
    return e.code === 'ENOENT' ? undefined : null;
  }
  try {
    if (!python || !isAbsolute(python)) return null;
    const {stdout} = await promisify(execFile)(python, ['-I','-X','utf8','-m',
      'codex_team_context.dynamic_pool','--registry',registry,'--team',state.team.id],
      {encoding:'utf8', windowsHide:true, timeout, maxBuffer:1024*1024, shell:false});
    return poolSummary(state, JSON.parse(stdout));
  } catch {
    return null; // An old interpreter or a changing roster must not imply free capacity.
  }
}

export async function readWorkbenchTeam(
  config,
  {
    now = Date.now,
    read = readState,
    pythonExecutable,
    exportTimeout = WORKBENCH_EXPORT_TIMEOUT_MS,
    projection = 'full',
  } = {},
) {
  if (!['full', 'overview', 'metrics', 'tasks', 'timeline', 'members'].includes(projection))
    throw Error('Invalid workbench projection');
  const detailedTasks = ['full', 'tasks', 'timeline'].includes(projection);
  const withRoster = projection === 'members';
  const withMetrics = withRoster || ['full', 'metrics'].includes(projection);
  const withTimeline = ['full', 'timeline'].includes(projection);
  const empty = {
    projection,
    id: config.teamId,
    name: config.name,
    managerThreadId: null,
    updatedAt: null,
    available: false,
    ...(withRoster ? { roster: null } : {}),
    tasks: [],
    metrics: null,
    managerReport: {
      status: config.managerReportPath ? 'unavailable' : 'not_configured',
      updatedAt: null,
      stale: false,
      stateAdvanced: false,
      goals: [],
    },
    rounds: { open: [], recentClosed: [] },
    sources: {
      state: { status: 'unavailable' },
      ...(withRoster ? { roster: { status: 'unknown' } } : {}),
      metrics: { status: 'unknown' },
      timeline: { status: 'unknown' },
      managerReport: { status: 'unknown' },
    },
  };
  let state, view;
  try {
    state = await read(config.statePath, {
      ...(pythonExecutable ? { python: pythonExecutable } : {}),
      exportTimeout,
    });
    if (state.team.id !== config.teamId)
      throw Object.assign(Error('Wrong team'), { code: 'WORKBENCH_IDENTITY_MISMATCH' });
    if (detailedTasks) view = snapshot(state, new Date(now()).toISOString());
    else {
      validate(state);
      if (Date.parse(state.updatedAt) > now()) throw Error('State is in the future');
    }
  } catch (error) {
    return {
      ...empty,
      sources: {
        ...empty.sources,
        state: {
          status: 'unavailable',
          reason: stateFailureReason(error),
        },
      },
    };
  }
  const verifiedAt = new Date(now()).toISOString();
  let report = null,
    roster = null,
    index = new Map(),
    metricsStatus = withMetrics
      ? config.metricsReportPath
        ? 'unavailable'
        : 'not_configured'
      : 'not_loaded',
    timelineStatus = withTimeline
      ? config.timelineIndexPath
        ? 'unavailable'
        : 'not_configured'
      : 'not_loaded';
  if (withMetrics && config.metricsReportPath)
    try {
      const verified = await readMetricsReport(config.metricsReportPath, state);
      if (withRoster) roster = projectWorkbenchRoster(state, verified.daily, safeText);
      else report = projectMetrics(verified, state);
      metricsStatus = 'ready';
    } catch {}
  if (withRoster && !roster) roster = projectWorkbenchRoster(state, null, safeText);
  if (withTimeline)
    try {
      index = await readTimelineIndex(config.timelineIndexPath, state.team.id);
      if (config.timelineIndexPath) timelineStatus = 'ready';
    } catch {}
  const managerReport = await readWorkbenchManagerReport(config.managerReportPath, state, {
    clean: safeText,
    now,
  });
  const latestEventAt = new Map();
  for (const event of state.events) if (event.taskId) latestEventAt.set(event.taskId, event.at);
  const tasks = detailedTasks
    ? await Promise.all(
        view.tasks.map(async (t) => {
          const events = view.events.filter((e) => e.taskId === t.id && e.roundId === t.roundId);
          const result = {
            id: t.id,
            title: safeText(t.title),
            status: t.status,
            updatedAt: events.at(-1)?.at ?? t.stages.at(-1)?.startedAt ?? state.updatedAt,
            roundId: t.roundId,
            events: events.map((e) => ({ type: e.type, at: e.at })),
          };
          const blocker = projectCurrentBlocker(t.progressSummary.blocker);
          if (blocker) result.blocker = blocker;
          if (index.has(t.id))
            try {
              result.timeline = await timeline(index.get(t.id), state, t.id);
            } catch {
              result.timeline = { status: 'unavailable' };
            }
          return result;
        }),
      )
    : state.tasks.map((task) => {
        const blocker = projectCurrentBlocker(taskProgress(state, task).blocker);
        return {
          id: task.id,
          title: safeText(task.title),
          status: task.status,
          roundId: task.roundId,
          updatedAt: latestEventAt.get(task.id) ?? task.stages.at(-1)?.startedAt ?? state.updatedAt,
          events: [],
          ...(blocker ? { blocker } : {}),
        };
      });
  const manager = state.members.find(
    (m) =>
      m.role === 'Manager' &&
      m.lifecycle === 'active' &&
      m.binding.status === 'bound' &&
      (state.schemaVersion !== 2 || state.registry.readyMemberIds.includes(m.id)),
  );
  const metricsSource = {
    status: metricsStatus,
    asOf: report?.asOf ?? roster?.asOf ?? null,
    coverage: report?.coverage ?? (roster?.partial && metricsStatus === 'ready' ? 'partial' : 'unverified'),
    freshness: 'historical',
  };
  return {
    ...empty,
    available: true,
    verifiedAt,
    sourceVersion: state.version,
    registryRevision: state.registry?.teamRevision ?? null,
    dynamicPool: await readPool(state, pythonExecutable ?? process.env.CODEX_TEAM_CONTEXT_PYTHON, exportTimeout),
    managerThreadId: validId(manager?.binding.threadId) ? manager.binding.threadId : null,
    updatedAt: state.updatedAt,
    tasks,
    metrics: report,
    ...(withRoster ? { roster } : {}),
    managerReport,
    rounds: projectWorkbenchRounds(state, safeText),
    sources: {
      state: { status: 'ready', asOf: state.updatedAt },
      metrics: metricsSource,
      ...(withRoster ? { roster: metricsSource } : {}),
      timeline: { status: timelineStatus, configuredTasks: index.size, coverage: 'partial' },
      managerReport: {
        status: managerReport.status,
        asOf: managerReport.updatedAt,
        stale: managerReport.stale,
        stateAdvanced: managerReport.stateAdvanced,
      },
    },
  };
}
export async function readTeamWorkbench(manifest, options = {}) {
  // Registry exporters contend on local resources. Read teams serially; a
  // failure remains isolated and cannot prevent the next team from loading.
  const teams = [];
  for (const team of manifest.teams) {
    teams.push(
      await readWorkbenchTeam(team, {
        ...options,
        pythonExecutable: manifest.pythonExecutable,
      }),
    );
  }
  return { asOf: new Date((options.now ?? Date.now)()).toISOString(), teams };
}
