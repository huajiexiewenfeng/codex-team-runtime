// Pure persisted-evidence projection. No filesystem, transport, or transcript access.
const nativeStatuses = new Set(['consumed', 'turn-completed', 'turn-interrupted']);
const terminalTypes = {
  'turn-completed': ['task_complete'],
  'turn-interrupted': ['turn_aborted', 'task_interrupted', 'task_aborted'],
};
const id = (v) => typeof v === 'string' && /^[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}$/.test(v);
const hex = (v) => typeof v === 'string' && /^[a-f0-9]{64}$/.test(v);
const integer = (v) => Number.isSafeInteger(v) && v >= 0;
const watchdogReceiptLimits = { logBytes: 8 * 1024 * 1024 };
export function selectWatchdogDelivery(entry) {
  const current = entry.receipt;
  const records = [
    ...(entry.priorReceiptEvidence ?? []),
    ...(nativeStatuses.has(current?.receiptStatus) ? [current] : []),
  ];
  const valid = records.filter((record) => {
    const p = record.evidence;
    if (
      !nativeStatuses.has(record.receiptStatus) ||
      !id(record.nativeReminderTurnId) ||
      record.checkedAt <= entry.preparedAt ||
      !p ||
      !hex(p.logSha256) ||
      !integer(p.byteBoundary) ||
      p.byteBoundary <= entry.baseline.bytes ||
      p.byteBoundary - entry.baseline.bytes > watchdogReceiptLimits.logBytes ||
      ![p.startLine, p.userLine, p.lineBoundary].every(integer) ||
      !(0 < p.startLine && p.startLine < p.userLine && p.userLine <= p.lineBoundary)
    )
      return false;
    if (record.receiptStatus === 'consumed')
      return p.terminalLine === undefined && p.terminalType === undefined;
    return (
      integer(p.terminalLine) &&
      p.userLine < p.terminalLine &&
      p.terminalLine <= p.lineBoundary &&
      terminalTypes[record.receiptStatus].includes(p.terminalType)
    );
  });
  if (valid.length !== records.length)
    return { status: 'conflict', reason: 'invalid-native-evidence' };
  if (!valid.length) return { status: 'unknown', reason: 'native-delivery-unproven' };
  const anchor = valid[0],
    p = anchor.evidence,
    terminal = valid.find((r) => r.evidence.terminalLine);
  if (
    valid.some(
      (r) =>
        r.nativeReminderTurnId !== anchor.nativeReminderTurnId ||
        r.evidence.userLine !== p.userLine ||
        r.evidence.startLine !== p.startLine ||
        (r.evidence.terminalLine &&
          terminal &&
          (r.evidence.terminalLine !== terminal.evidence.terminalLine ||
            r.evidence.terminalType !== terminal.evidence.terminalType)) ||
        valid.some(
          (other) =>
            other.evidence.byteBoundary === r.evidence.byteBoundary &&
            other.evidence.logSha256 !== r.evidence.logSha256,
        ),
    )
  )
    return { status: 'conflict', reason: 'inconsistent-native-evidence' };
  if (
    current?.receiptStatus === 'unknown' &&
    /mismatch|ambiguous|multiple|provenance|redirected|truncated|invalid/.test(
      current.reason ?? '',
    ) &&
    current.reason !== 'current-execution-or-target-mismatch'
  )
    return { status: 'conflict', reason: 'current-native-evidence-conflict' };
  const proof = valid
    .filter((r) => r.receiptStatus === 'turn-completed')
    .sort((a, b) => a.evidence.byteBoundary - b.evidence.byteBoundary)[0];
  return { status: 'delivered', nativeTurnId: anchor.nativeReminderTurnId, proof };
}

const executions = new Set(['assign', 'startTask', 'rework']);
const outcomes = new Map([
  ['rework', 'rework'],
  ['approve', 'approved'],
  ['review', 'reviewing'],
  ['cancelStopped', 'cancelled'],
  ['cancelUndelivered', 'cancelled'],
  ['cancelQueued', 'cancelled'],
]);
const unknown = () => ({ status: 'unknown' });

function submissionFor(state, events, attempt, context, anomalies) {
  const { sourceVersion, sourceUpdatedAt } = context;
  if (sourceVersion < 1 || state.events[sourceVersion - 1]?.at !== sourceUpdatedAt)
    return unknown();
  const original = events.filter(({ index }) => index < sourceVersion);
  const execution = original.findLast(({ event }) => executions.has(event.type));
  const submit = original.findLast(({ event }) => event.type === 'submit');
  if (execution?.event.id !== attempt.executionId || !submit || submit.index <= execution.index)
    return unknown();
  const anchors = attempt.keys
    .map((key) => anomalies.get(key))
    .filter((a) => ['submission-unhandled', 'notice-not-delivered'].includes(a?.type));
  if (!anchors.length) return unknown();
  if (
    anchors.some(
      (a) =>
        (a.type === 'submission-unhandled' ? a.evidence.eventId : a.evidence.submissionId) !==
        submit.event.id,
    )
  )
    return { status: 'conflict' };
  return submissionOutcome(events, submit);
}

export function submissionOutcome(events, submit) {
  let observed = submit.event,
    status = 'submitted';
  for (const { event, index } of events) {
    if (index <= submit.index) continue;
    if (event.type === 'submit' || event.type === 'assign' || event.type === 'startTask') break;
    if (!outcomes.has(event.type)) continue;
    observed = event;
    status = outcomes.get(event.type);
    if (status !== 'reviewing') break;
  }
  return { status, submissionId: submit.event.id, eventId: observed.id, at: observed.at };
}

export function projectWatchdogReceiptViews({
  state,
  watchdog,
  entries,
  finalEvidence = [],
  taskId = null,
}) {
  if (watchdog.teamId !== state.team.id) return [];
  const entriesById = new Map(entries.map((entry) => [entry.attemptId, entry]));
  const tasks = new Map(state.tasks.map((task) => [task.id, task]));
  const anomalies = new Map(watchdog.anomalies.map((row) => [row.key, row]));
  const manager = state.members.find(
    (member) =>
      member.role === 'Manager' &&
      member.lifecycle === 'active' &&
      member.binding.status === 'bound',
  );
  const attempts = watchdog.attempts.filter(
    (attempt) => attempt.receiptAttemptId && (!taskId || attempt.taskId === taskId),
  );
  const observedTasks = new Set(attempts.map((attempt) => attempt.taskId));
  const eventsByTask = new Map();
  for (const [index, event] of state.events.entries()) {
    if (!observedTasks.has(event.taskId) || event.roundId !== tasks.get(event.taskId)?.roundId)
      continue;
    if (!eventsByTask.has(event.taskId)) eventsByTask.set(event.taskId, []);
    eventsByTask.get(event.taskId).push({ event, index });
  }
  const counts = new Map();
  for (const attempt of watchdog.attempts) {
    counts.set(attempt.receiptAttemptId, (counts.get(attempt.receiptAttemptId) ?? 0) + 1);
  }
  return attempts.map((attempt) => {
    const attemptId = attempt.receiptAttemptId,
      entry = entriesById.get(attemptId),
      task = tasks.get(attempt.taskId);
    const row = {
      attemptId,
      taskId: attempt.taskId,
      attemptedAt: attempt.at,
      delivery: unknown(),
      response: unknown(),
      acceptance: unknown(),
    };
    if (!entry) return row;
    const c = entry.context;
    if (
      counts.get(attemptId) !== 1 ||
      attempt.id !== entry.operationId ||
      entry.preparedAt !== attempt.at ||
      attempt.outcome === 'not-sent' ||
      c.teamId !== state.team.id ||
      c.taskId !== attempt.taskId ||
      c.executionId !== attempt.executionId ||
      !task ||
      c.hostId !== entry.log.hostId ||
      c.threadId !== entry.log.threadId
    ) {
      return { ...row, delivery: { status: 'conflict', reason: 'attempt-association-mismatch' } };
    }
    row.acceptance = submissionFor(state, eventsByTask.get(task.id) ?? [], attempt, c, anomalies);
    const originalManager = state.rounds
      .find((round) => round.id === task.roundId)
      ?.members.find((member) => member.id === manager?.id && member.role === 'Manager');
    if (
      !manager ||
      originalManager?.binding.status !== 'bound' ||
      [manager, originalManager].some(
        (member) => member.binding.hostId !== c.hostId || member.binding.threadId !== c.threadId,
      )
    )
      return { ...row, delivery: { status: 'conflict', reason: 'manager-association-mismatch' } };
    const delivery = selectWatchdogDelivery(entry);
    if (delivery.status !== 'delivered') return { ...row, delivery };
    row.delivery = { status: 'delivered', nativeTurnId: delivery.nativeTurnId };
    const proofs = finalEvidence.filter((proof) => proof.attemptId === attemptId);
    const p = delivery.proof?.evidence,
      f = proofs[0];
    if (
      proofs.length === 1 &&
      p &&
      f.hostId === c.hostId &&
      f.threadId === c.threadId &&
      f.nativeTurnId === delivery.nativeTurnId &&
      f.logSha256 === p.logSha256 &&
      f.byteBoundary === p.byteBoundary &&
      Number.isSafeInteger(f.line) &&
      f.line > p.userLine &&
      f.line < p.terminalLine &&
      Number.isFinite(Date.parse(f.at)) &&
      f.at >= entry.preparedAt &&
      f.at <= delivery.proof.checkedAt
    ) {
      row.response = {
        status: 'responded',
        at: f.at,
        finalLine: f.line,
        nativeTurnId: f.nativeTurnId,
        assurance: f.assurance,
      };
    } else if (proofs.length) row.response = { status: 'conflict' };
    return row;
  });
}
