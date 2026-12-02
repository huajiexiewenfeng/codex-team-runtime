import { open, realpath } from 'node:fs/promises';
import { resolve, join, isAbsolute } from 'node:path';
import { validate } from './runtime.mjs';
import { validateWatchdogStore, STORE_LIMITS } from './watchdog-store-contract.mjs';
import {
  projectWatchdogReceiptViews,
  submissionOutcome,
  selectWatchdogDelivery,
} from './team-workbench-watchdog-receipts.mjs';
import {
  inspectWatchdogManagerFinalEntry,
  watchdogFinalReadLimits,
} from './team-workbench-watchdog-final.mjs';
const ID = /^[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}$/;
const safeId = (v) => (typeof v === 'string' && ID.test(v) ? v : null);
const date = (v) => (typeof v === 'string' && Number.isFinite(Date.parse(v)) ? v : null);
const integer = (v) => (Number.isSafeInteger(v) && v >= 0 ? v : null);
const counters = [
  'checks',
  'detected',
  'attempts',
  'confirmedDelivery',
  'confirmedWakeups',
  'completedReminderTurns',
  'interruptedReminderTurns',
];
// Fixed registered files only; reject redirects, oversized files and changing snapshots.
async function json(path, limit) {
  if (!isAbsolute(path)) throw Error('absolute-path-required');
  const canonical = await realpath(path);
  if (canonical !== resolve(path)) throw Error('redirected-path');
  const handle = await open(canonical, 'r');
  try {
    const before = await handle.stat();
    if (!before.isFile() || before.size > limit) throw Error('size-limit');
    const bytes = Buffer.alloc(before.size + 1);
    let n = 0;
    while (n < bytes.length) {
      const r = await handle.read(bytes, n, bytes.length - n, n);
      if (!r.bytesRead) break;
      n += r.bytesRead;
    }
    const after = await handle.stat();
    if (n !== before.size || after.size !== before.size || after.mtimeMs !== before.mtimeMs)
      throw Error('changed-snapshot');
    return JSON.parse(bytes.subarray(0, n).toString('utf8'));
  } finally {
    await handle.close();
  }
}
const empty = (team, status) => ({
  teamId: team.teamId,
  name: team.name,
  status,
  coverage: { status: 'unknown', period: 'retained' },
  heartbeat: { status: 'unknown', at: null },
  inspection: { status: 'unknown', lastCheckedAt: null, lastFaultAt: null },
  cumulative: Object.fromEntries(counters.map((k) => [k, null])),
  current: { active: null, pending: null },
  reminders: [],
  incidents: [],
  duplicates: {
    sameTask: null,
    sameSubmission: null,
    sameAnomaly: null,
    sameNativeTurn: null,
    unknown: null,
    coverage: 'unknown',
  },
  limitations: ['bounded-original-manager-interval-only', 'retained-records-only'],
});
function repeated(values) {
  const counts = new Map();
  for (const x of values.filter(Boolean)) counts.set(x, (counts.get(x) ?? 0) + 1);
  return [...counts.values()].reduce((n, c) => n + Math.max(0, c - 1), 0);
}
function publicStatus(value, allowed) {
  return allowed.includes(value) ? value : 'unknown';
}
export function projectIncidentLedger(state, anomalies, reminders) {
  const tasks = new Map(state.tasks.map(task => [task.id, task]));
  const history = new Map();
  for (const [index, event] of state.events.entries()) {
    if (!event.taskId) continue;
    if (!history.has(event.taskId)) history.set(event.taskId, []);
    history.get(event.taskId).push({event, index});
  }
  const byKey = new Map();
  for (const attempt of reminders) {
    for (const key of new Set(attempt.anomalyIds)) {
      if (!byKey.has(key)) byKey.set(key, []);
      byKey.get(key).push({attemptId:attempt.attemptId, at:attempt.at, delivery:attempt.delivery.status,
        response:attempt.response.status, responseAt:attempt.response.at});
    }
  }
  return anomalies.map(a => {
    const task = tasks.get(a.taskId);
    const events = (history.get(a.taskId) ?? []).filter(({event}) => event.roundId === task?.roundId);
    const submissionId = a.type === 'submission-unhandled' ? a.evidence.eventId :
      a.type === 'notice-not-delivered' ? a.evidence.submissionId : null;
    const submissions = events.filter(({event}) => event.type === 'submit');
    const index = submissions.findIndex(({event}) => event.id === submissionId);
    const submit = submissions[index];
    const execution = submit && events.findLast(({event,index}) => index < submit.index && ['assign','startTask','rework'].includes(event.type));
    const bound = submit && execution?.event.id === a.executionId;
    return {key:a.key, taskId:a.taskId, title:task?.title ?? a.taskId, type:a.type, active:a.active,
      firstSeenAt:a.firstSeenAt, resolvedAt:a.active ? null : a.resolvedAt ?? null,
      version:bound ? index+1 : null, submittedAt:bound ? submit.event.at : null,
      acceptance:bound ? submissionOutcome(events,submit) : {status:'unknown'},
      attempts:byKey.get(a.key) ?? []};
  });
}

export async function readWorkbenchWatchdog({
  teams,
  controlRoot = null,
  teamId = null,
  taskId = null,
}) {
  if (
    !Array.isArray(teams) ||
    teams.length > 100 ||
    (teamId !== null && !safeId(teamId)) ||
    (taskId !== null && !safeId(taskId))
  )
    throw Error('invalid-watchdog-scope');
  let control = null;
  if (controlRoot) {
    try {
      const c = await json(join(controlRoot, 'control.json'), 1024 * 1024);
      if (
        c.schemaVersion === 1 &&
        c.kind === 'watchdog-local-control' &&
        Array.isArray(c.teams) &&
        c.teams.length <= 100
      )
        control = c;
    } catch {}
  }
  const rows = [];
  for (const team of teams.filter((t) => !teamId || t.teamId === teamId)) {
    if (!safeId(team.teamId) || typeof team.name !== 'string' || !isAbsolute(team.statePath))
      throw Error('invalid-trusted-team');
    const row = empty({ ...team, name: team.name.slice(0, 128) }, 'unknown');
    rows.push(row);
    let state, watchdog;
    try {
      state = validate(await json(team.statePath, 16 * 1024 * 1024));
      if (state.team.id !== team.teamId) throw Error('team-mismatch');
    } catch {
      row.status = 'unavailable';
      continue;
    }
    try {
      watchdog = validateWatchdogStore(
        await json(team.statePath + '.watchdog/state.json', STORE_LIMITS.bytes),
        await realpath(team.statePath),
      );
      if (watchdog.teamId !== team.teamId) throw Error('team-mismatch');
    } catch (error) {
      row.status = error.code === 'ENOENT' ? 'absent' : 'unavailable';
      row.coverage.status = error.code === 'ENOENT' ? 'not-covered' : 'unknown';
      continue;
    }
    row.status = 'available';
    row.coverage = {
      status: watchdog.enabled ? 'covered' : 'disabled',
      period: 'retained',
      cutoverAt: date(watchdog.cutover?.createdAt),
      unsupportedChecks: (watchdog.unsupportedChecks ?? []).filter((x) =>
        ['ended-without-submission', 'same-execution-host-conflict'].includes(x),
      ),
    };
    const controlRows =
      control?.teams.filter(
        (t) => t.teamId === team.teamId && t.statePath === resolve(team.statePath),
      ) ?? [];
    const observed = date(watchdog.lastObservedAt);
    row.heartbeat = {
      status: observed ? 'recorded' : 'unknown',
      at: observed,
      servicePhase:
        controlRows.length === 1
          ? publicStatus(control.phase, ['starting', 'running', 'stopping', 'stopped'])
          : 'unknown',
      live: 'unknown',
    };
    row.inspection = {
      status:
        watchdog.phase === 'fault' ? 'failed' : watchdog.lastCheckedAt ? 'checked' : 'unknown',
      lastCheckedAt: date(watchdog.lastCheckedAt),
      lastFaultAt: date(watchdog.lastFault?.at),
    };
    row.cumulative = Object.fromEntries(counters.map((k) => [k, integer(watchdog.counters[k])]));
    row.cumulative.scope = 'team-retained';
    const anomalies = watchdog.anomalies.filter((a) => !taskId || a.taskId === taskId);
    row.current = {
      active: anomalies.filter((a) => a.active).length,
      pending: anomalies.filter((a) => a.active && a.delivery === 'pending').length,
    };
    let entries = [],
      receiptCoverage = 'unknown';
    try {
      const ledger = await json(
        join(team.statePath + '.watchdog', 'reminder-receipts.json'),
        32 * 1024 * 1024,
      );
      if (
        ledger.schemaVersion !== 1 ||
        ledger.kind !== 'watchdog-reminder-receipts' ||
        ledger.ledgerPath !==
          resolve(join(team.statePath + '.watchdog', 'reminder-receipts.json')) ||
        !Array.isArray(ledger.entries) ||
        ledger.entries.length > 1000
      )
        throw Error('invalid-ledger');
      entries = ledger.entries.filter(
        (e) =>
          e &&
          e.context &&
          e.log &&
          e.baseline &&
          safeId(e.attemptId) &&
          Array.isArray(e.priorReceiptEvidence ?? []),
      );
      const ids = entries.map((e) => e.attemptId);
      if (new Set(ids).size !== ids.length) entries = [];
      else receiptCoverage = entries.length === ledger.entries.length ? 'complete' : 'partial';
    } catch {}
    let views = [];
    try {
      views = projectWatchdogReceiptViews({ state, watchdog, entries, taskId });
    } catch {}
    // At most eight exact Manager receipt append intervals across this team; never Worker logs.
    const candidates = views
      .filter((v) => v.delivery.status === 'delivered')
      .slice(-20)
      .reverse();
    const finalEvidence = [];
    const signal = AbortSignal.timeout(watchdogFinalReadLimits.timeoutMs);
    let reads = 0,
      remaining = 2 * 1024 * 1024;
    for (const v of candidates) {
      if (reads >= 8 || signal.aborted) break;
      const e = entries.find((e) => e.attemptId === v.attemptId),
        manager = state.members.find(
          (m) => m.role === 'Manager' && m.lifecycle === 'active' && m.binding.status === 'bound',
        );
      if (
        !e ||
        !manager ||
        e.context.hostId !== manager.binding.hostId ||
        e.context.threadId !== manager.binding.threadId
      )
        continue;
      const proof = selectWatchdogDelivery(e).proof;
      const length = proof?.evidence?.byteBoundary - e.baseline.bytes;
      if (
        !Number.isSafeInteger(length) ||
        length <= 0 ||
        length > watchdogFinalReadLimits.intervalBytes ||
        length > remaining
      )
        continue;
      reads++;
      remaining -= length;
      const final = await inspectWatchdogManagerFinalEntry(e, { signal });
      if (final) finalEvidence.push(final);
    }
    if (finalEvidence.length)
      views = projectWatchdogReceiptViews({ state, watchdog, entries, taskId, finalEvidence });
    const eligible = views.filter((v) => v.delivery.status === 'delivered').length;
    row.coverage.receipts = receiptCoverage;
    row.coverage.responses = {
      status:
        eligible === 0
          ? 'no-delivered-evidence'
          : eligible === finalEvidence.length
            ? 'complete'
            : 'partial',
      eligible,
      attempted: reads,
      responded: finalEvidence.length,
      unverified: eligible - finalEvidence.length,
      maxIntervals: 8,
      maxBytes: 2 * 1024 * 1024,
      timeoutMs: watchdogFinalReadLimits.timeoutMs,
    };
    if (receiptCoverage !== 'complete')
      row.limitations.push('receipt-coverage-unavailable-or-partial');
    if (eligible > finalEvidence.length)
      row.limitations.push('response-coverage-partial-unknown-is-not-absent');
    const byId = new Map(views.map((v) => [v.attemptId, v]));
    const anomalyMap = new Map(watchdog.anomalies.map((a) => [a.key, a]));
    const attempts = watchdog.attempts.filter(
      (a) =>
        !taskId || a.taskId === taskId || a.keys.some((k) => anomalyMap.get(k)?.taskId === taskId),
    );
    const allRows = attempts.map((a) => {
      const v = byId.get(a.receiptAttemptId),
        submissionIds = a.keys
          .map((k) => anomalyMap.get(k))
          .filter(Boolean)
          .map((x) =>
            x.type === 'submission-unhandled'
              ? x.evidence.eventId
              : x.type === 'notice-not-delivered'
                ? x.evidence.submissionId
                : null,
          )
          .filter(safeId);
      return {
        attemptId: safeId(a.receiptAttemptId) ?? a.id,
        taskId: safeId(a.taskId) ?? safeId(anomalyMap.get(a.keys[0])?.taskId),
        at: date(a.at),
        outcome: publicStatus(a.outcome, [
          'intent',
          'queued',
          'unknown',
          'not-sent',
          'consumed',
          'completed',
          'interrupted',
        ]),
        submissionIds: [...new Set(submissionIds)],
        anomalyIds: a.keys,
        nativeTurnId: safeId(v?.delivery.nativeTurnId),
        delivery: {
          status:
            a.outcome === 'not-sent'
              ? 'not-sent'
              : publicStatus(v?.delivery.status, ['delivered', 'conflict']),
        },
        response: {
          status: publicStatus(v?.response.status, ['responded', 'conflict']),
          at: date(v?.response.at),
        },
        acceptance: {
          status: publicStatus(v?.acceptance.status, [
            'submitted',
            'approved',
            'reviewing',
            'rework',
            'cancelled',
            'conflict',
          ]),
        },
      };
    });
    const knownRepeated = (values, complete) => {
      const count = repeated(values);
      return count > 0 || complete ? count : null;
    };
    const knownTasks = allRows.every((a) => a.taskId),
      knownSubmissions = allRows.every((a) => a.submissionIds.length > 0),
      knownNative = receiptCoverage === 'complete' && allRows.every((a) => a.nativeTurnId);
    row.duplicates = {
      sameTask: knownRepeated(
        allRows.map((a) => a.taskId),
        knownTasks,
      ),
      sameSubmission: knownRepeated(
        allRows.flatMap((a) => a.submissionIds.map((s) => a.taskId + ':' + s)),
        knownSubmissions,
      ),
      sameAnomaly: repeated(allRows.flatMap((a) => a.anomalyIds)),
      sameNativeTurn: knownRepeated(
        allRows.map((a) => a.nativeTurnId),
        knownNative,
      ),
      unknown: allRows.filter((a) => !a.taskId || !a.submissionIds.length || !a.nativeTurnId)
        .length,
      coverage: knownTasks && knownSubmissions && knownNative ? 'complete' : 'partial',
    };
    row.incidents = projectIncidentLedger(state, anomalies, allRows);
    row.reminders = allRows.slice(-100).reverse();
    row.retainedAttempts = allRows.length;
    row.truncated = allRows.length > 100;
  }
  return { schemaVersion: 1, scope: { teamId, taskId, period: 'retained' }, teams: rows };
}
