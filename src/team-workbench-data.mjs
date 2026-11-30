import { resolve, dirname } from 'node:path';
import { readState } from './store.mjs';
import { snapshot } from './runtime.mjs';
import { readTimelineJson, loadDashboardTimelineReport } from './dashboard-timeline.mjs';
import { readTimelineIndex } from './dashboard-timeline-index.mjs';
import {
  readWorkbenchManagerReport,
  projectWorkbenchRounds,
  assertWorkbenchReportPaths,
} from './team-workbench-report.mjs';
import { renderDailyMetrics } from './metrics-daily-export.mjs';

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
      (k) => !['schemaVersion', 'teams', 'controlRoot', 'pythonExecutable'].includes(k),
    )
  )
    throw Error('Invalid workbench manifest');
  if (
    (m.controlRoot !== undefined && !pathValue(m.controlRoot)) ||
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
async function metrics(path, state) {
  if (!path) return null;
  const r = await readTimelineJson(path);
  renderDailyMetrics(r);
  if (r.daily.teamId !== state.team.id) throw Error('Wrong metrics team');
  const d = r.daily;
  const server = r.serverMcp;
  if (
    server &&
    (server.teamId !== state.team.id ||
      (state.schemaVersion === 2 && server.registryId !== state.registry.registryId))
  )
    throw Error('Wrong MCP source identity');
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
    coverage: 'unverified',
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
export async function readWorkbenchTeam(
  config,
  { now = Date.now, read = readState, pythonExecutable } = {},
) {
  const empty = {
    id: config.teamId,
    name: config.name,
    managerThreadId: null,
    updatedAt: null,
    available: false,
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
      metrics: { status: 'unknown' },
      timeline: { status: 'unknown' },
      managerReport: { status: 'unknown' },
    },
  };
  let state, view;
  try {
    state = await read(config.statePath, pythonExecutable ? { python: pythonExecutable } : {});
    if (state.team.id !== config.teamId) throw Error('Wrong team');
    view = snapshot(state, new Date(now()).toISOString());
  } catch {
    return empty;
  }
  let report = null,
    index = new Map(),
    metricsStatus = config.metricsReportPath ? 'unavailable' : 'not_configured',
    timelineStatus = config.timelineIndexPath ? 'unavailable' : 'not_configured';
  try {
    report = await metrics(config.metricsReportPath, state);
    if (report) metricsStatus = 'ready';
  } catch {}
  try {
    index = await readTimelineIndex(config.timelineIndexPath, state.team.id);
    if (config.timelineIndexPath) timelineStatus = 'ready';
  } catch {}
  const managerReport = await readWorkbenchManagerReport(config.managerReportPath, state, {
    clean: safeText,
    now,
  });
  const tasks = await Promise.all(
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
      const b = t.progressSummary.blocker;
      if (b)
        result.blocker = {
          needsUser: ['user', 'operator', 'human', '用户', '人工'].includes(b.who?.toLowerCase()),
          summary: safeText(b.reason ?? b.needs ?? 'unknown'),
        };
      if (index.has(t.id))
        try {
          result.timeline = await timeline(index.get(t.id), state, t.id);
        } catch {
          result.timeline = { status: 'unavailable' };
        }
      return result;
    }),
  );
  const manager = state.members.find(
    (m) => m.role === 'Manager' && m.lifecycle === 'active' && m.binding.status === 'bound',
  );
  return {
    ...empty,
    available: true,
    managerThreadId: validId(manager?.binding.threadId) ? manager.binding.threadId : null,
    updatedAt: state.updatedAt,
    tasks,
    metrics: report,
    managerReport,
    rounds: projectWorkbenchRounds(state, safeText),
    sources: {
      state: { status: 'ready', asOf: state.updatedAt },
      metrics: {
        status: metricsStatus,
        asOf: report?.asOf ?? null,
        coverage: 'unverified',
        freshness: 'historical',
      },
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
  return {
    asOf: new Date((options.now ?? Date.now)()).toISOString(),
    teams: await Promise.all(
      manifest.teams.map((t) =>
        readWorkbenchTeam(t, { ...options, pythonExecutable: manifest.pythonExecutable }),
      ),
    ),
  };
}
