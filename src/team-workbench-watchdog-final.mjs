// Read-only historical Manager interval verification, extracted from receipt-view candidate.
import { open, stat, realpath } from 'node:fs/promises';
import { createHash } from 'node:crypto';
import { TextDecoder } from 'node:util';
import { timestamp } from './watchdog-checker.mjs';
import { classifyWatchdogNativeUser } from './watchdog-native-user.mjs';
import { selectWatchdogDelivery } from './team-workbench-watchdog-receipts.mjs';
const demand = (ok, reason) => {
  if (!ok) throw new Error(reason);
};
const id = (v) => typeof v === 'string' && /^[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}$/.test(v);
const watchdogReceiptLimits = { lines: 50000, lineBytes: 1024 * 1024 };
const identity = (s) => [s.dev, s.ino].join(':');
const sameStat = (a, b) =>
  identity(a) === identity(b) &&
  a.size === b.size &&
  a.mtimeNs === b.mtimeNs &&
  a.ctimeNs === b.ctimeNs;
const sha = (value) => createHash('sha256').update(value).digest('hex');
function parseReceiptRecords({
  header,
  tail,
  log,
  now,
  wantedText,
  baseBytes,
  lineCount,
  readFinal = false,
}) {
  let firstRecord;
  try {
    firstRecord = JSON.parse(new TextDecoder('utf-8', { fatal: true }).decode(header));
  } catch {
    throw Object.assign(new Error('invalid-session-meta'), {
      receiptReason: 'invalid-session-meta',
    });
  }
  demand(
    firstRecord.type === 'session_meta' && firstRecord.payload?.id === log.threadId,
    'session-thread-mismatch-or-ambiguous',
  );
  demand(firstRecord.payload.cli_version === log.hostLogVersion, 'host-log-version-mismatch');
  timestamp(firstRecord.timestamp);
  demand(timestamp(firstRecord.timestamp) <= now, 'future-log-record');
  const session = {
    id: firstRecord.payload.id,
    version: firstRecord.payload.cli_version,
    source:
      typeof firstRecord.payload.source === 'string'
        ? firstRecord.payload.source.slice(0, 128)
        : 'unknown',
    line: 1,
  };
  let text;
  try {
    text = new TextDecoder('utf-8', { fatal: true }).decode(tail);
  } catch {
    throw Object.assign(new Error('invalid-log-utf8'), { receiptReason: 'invalid-log-utf8' });
  }
  const raw = text.split('\n');
  if (raw.at(-1) === '') raw.pop();
  demand(raw.length <= watchdogReceiptLimits.lines, 'log-line-boundary-exceeded');
  const baseLines = lineCount - raw.length;
  demand(baseLines >= 1, 'invalid-historical-line-boundary');
  const sessions = [],
    matches = [],
    events = [],
    finals = [],
    usersByTurn = new Map(),
    unknownUsersByTurn = new Set(),
    environmentsByTurn = new Map();
  let byteOffset = baseBytes,
    unattributedUserRecords = 0;
  for (let i = 0; i < raw.length; i++) {
    const value = raw[i].endsWith('\r') ? raw[i].slice(0, -1) : raw[i];
    demand(
      value.length > 0 && Buffer.byteLength(value) <= watchdogReceiptLimits.lineBytes,
      'invalid-log-line-boundary',
    );
    let r;
    try {
      r = JSON.parse(value);
    } catch {
      throw Object.assign(new Error('invalid-log-json'), { receiptReason: 'invalid-log-json' });
    }
    demand(r && typeof r === 'object' && !Array.isArray(r), 'invalid-log-record');
    const ts = timestamp(r.timestamp);
    demand(ts <= now, 'future-log-record');
    if (r.type === 'session_meta')
      sessions.push({
        id: r.payload?.id,
        version: r.payload?.cli_version,
        source: r.payload?.source,
        line: baseLines + i + 1,
      });
    const p = r.payload;
    if (r.type === 'response_item' && p?.type === 'message' && p.role === 'user') {
      const m = p.internal_chat_message_metadata_passthrough;
      const classification = classifyWatchdogNativeUser(p);
      if (!classification.turnId) unattributedUserRecords++;
      else if (
        classification.kind === 'unknown' ||
        classification.createTime * 1000 > now ||
        Math.abs(classification.createTime * 1000 - ts) > 1000
      )
        unknownUsersByTurn.add(classification.turnId);
      else if (classification.kind === 'user-text')
        usersByTurn.set(classification.turnId, (usersByTurn.get(classification.turnId) ?? 0) + 1);
      else
        environmentsByTurn.set(
          classification.turnId,
          (environmentsByTurn.get(classification.turnId) ?? 0) + 1,
        );
      const content = Array.isArray(p.content) ? p.content : [];
      const allText = content
        .filter((c) => c && typeof c.text === 'string')
        .map((c) => c.text)
        .join('');
      if (
        wantedText !== null &&
        (allText === wantedText || content.some((c) => c?.text === wantedText))
      )
        matches.push({
          line: baseLines + i + 1,
          byteOffset,
          timestamp: r.timestamp,
          turnId: m?.turn_id,
          createTime: m?.create_time,
          messageKind: classification.kind,
          layoutValid:
            content.length === 1 &&
            content[0].type === 'input_text' &&
            content[0].text === wantedText,
        });
    }
    if (
      readFinal &&
      r.type === 'response_item' &&
      p?.type === 'message' &&
      p.role === 'assistant' &&
      p.phase === 'final_answer'
    ) {
      const m = p.internal_chat_message_metadata_passthrough;
      const authored = r.metadata?.client_authored;
      const provenanceConsistent = [p.client_authored, m?.client_authored].every(
        (value) => value === undefined || value === authored,
      );
      const statusConsistent = m?.status === undefined || m.status === p.status;
      const outputText =
        Array.isArray(p.content) &&
        p.content.every((item) => item?.type === 'output_text') &&
        p.content.some((item) => typeof item.text === 'string' && item.text.trim().length > 0);
      finals.push({
        turnId: m?.turn_id,
        at: r.timestamp,
        line: baseLines + i + 1,
        createTime: m?.create_time,
        nativeCompletion:
          authored === false &&
          p.status === 'completed' &&
          provenanceConsistent &&
          statusConsistent &&
          id(p.id) &&
          outputText,
      });
    }
    if (
      r.type === 'event_msg' &&
      [
        'task_started',
        'task_complete',
        'turn_aborted',
        'task_interrupted',
        'task_aborted',
      ].includes(p?.type)
    )
      events.push({
        type: p.type,
        turnId: p.turn_id,
        at: r.timestamp,
        line: baseLines + i + 1,
        byteOffset,
        startedAt: p.started_at,
        completedAt: p.completed_at,
        turnTrigger: p.turn_attribution?.turn_trigger,
        attributionTurnId: p.turn_attribution?.turn_id,
      });
    byteOffset += Buffer.byteLength(raw[i]) + 1;
  }

  demand(sessions.length === 0, 'appended-session-meta-ambiguous');
  return {
    session,
    matches,
    events,
    finals,
    usersByTurn,
    unknownUsersByTurn,
    environmentsByTurn,
    unattributedUserRecords,
  };
}

function correlate(e, s, at, current, { verifyPrefix = true } = {}) {
  const base = {
    attemptId: e.attemptId,
    kind: 'reminder',
    checkedAt: at,
    receiptStatus: 'unknown',
    assurance: 'controlled-local-log-correlation',
    currentAssurance: 'caller-declared',
    businessHandled: 'unknown',
    businessAccepted: 'unknown',
    queueClientVersion: e.log.queueClientVersion,
    hostLogVersion: e.log.hostLogVersion,
  };
  const unknown = (reason) => ({ ...base, reason });
  if (at <= e.preparedAt) return unknown('reconcile-not-after-intent');
  if (
    current.teamId !== e.context.teamId ||
    current.taskId !== e.context.taskId ||
    current.executionId !== e.context.executionId ||
    current.hostId !== e.context.hostId ||
    current.threadId !== e.context.threadId
  )
    return unknown('current-execution-or-target-mismatch');
  if (current.sourceVersion < e.context.sourceVersion)
    return unknown('current-source-version-older-than-intent');
  if (
    s.fileIdentity !== e.baseline.fileIdentity ||
    s.byteBoundary < e.baseline.bytes ||
    (verifyPrefix && s.prefixSha256 !== e.baseline.sha256)
  )
    return unknown('prepared-log-prefix-mismatch');
  if (s.matches.length !== 1)
    return unknown(
      s.matches.length ? 'full-payload-match-ambiguous' : 'full-payload-match-missing',
    );
  const m = s.matches[0];
  if (!m.layoutValid || !id(m.turnId) || !Number.isFinite(m.createTime) || m.createTime < 0)
    return unknown('native-user-metadata-missing-or-unsupported');
  if (m.byteOffset < e.baseline.bytes) return unknown('native-user-predates-send-intent');
  if (
    m.messageKind !== 'user-text' ||
    s.unattributedUserRecords ||
    s.unknownUsersByTurn.has(m.turnId) ||
    (s.environmentsByTurn.get(m.turnId) ?? 0) > 1
  )
    return unknown('native-user-kind-or-provenance-unknown');
  if (s.usersByTurn.get(m.turnId) !== 1) return unknown('native-turn-has-multiple-user-messages');
  if (
    m.line <= 0 ||
    timestamp(m.timestamp) < timestamp(e.preparedAt) ||
    m.createTime * 1000 < timestamp(e.preparedAt) ||
    m.createTime * 1000 > timestamp(at) ||
    Math.abs(m.createTime * 1000 - timestamp(m.timestamp)) > 1000
  )
    return unknown('native-user-time-mismatch');
  const starts = s.events.filter((x) => x.turnId === m.turnId && x.type === 'task_started'),
    ends = s.events.filter((x) => x.turnId === m.turnId && x.type !== 'task_started');
  if (starts.length !== 1 || ends.length > 1)
    return unknown('native-lifecycle-missing-or-ambiguous');
  const start = starts[0];
  if (
    start.byteOffset < e.baseline.bytes ||
    !Number.isFinite(start.startedAt) ||
    start.startedAt < 0 ||
    start.startedAt * 1000 > timestamp(at) ||
    timestamp(start.at) < timestamp(e.preparedAt) ||
    timestamp(start.at) > timestamp(m.timestamp) ||
    start.line >= m.line ||
    Math.abs(start.startedAt * 1000 - timestamp(start.at)) > 1000
  )
    return unknown('native-start-time-mismatch');
  if (start.turnTrigger !== 'queue' || start.attributionTurnId !== m.turnId)
    return unknown('native-turn-trigger-not-queue');
  const evidence = {
    logSha256: s.sha256,
    byteBoundary: s.byteBoundary,
    lineBoundary: s.lineCount,
    userLine: m.line,
    startLine: start.line,
  };
  if (!ends.length)
    return {
      ...base,
      receiptStatus: 'consumed',
      nativeReminderTurnId: m.turnId,
      nativeStartedAt: start.at,
      evidence,
    };
  const end = ends[0];
  if (end.line <= m.line || timestamp(end.at) < timestamp(m.timestamp))
    return unknown('native-terminal-time-mismatch');
  if (
    end.type === 'task_complete' &&
    (!Number.isFinite(end.completedAt) ||
      end.completedAt * 1000 > timestamp(at) ||
      end.completedAt < start.startedAt ||
      end.startedAt !== start.startedAt ||
      Math.abs(end.completedAt * 1000 - timestamp(end.at)) > 1000)
  )
    return unknown('native-terminal-metadata-mismatch');
  return {
    ...base,
    receiptStatus: end.type === 'task_complete' ? 'turn-completed' : 'turn-interrupted',
    nativeReminderTurnId: m.turnId,
    nativeStartedAt: start.at,
    nativeCompletedAt: end.at,
    nativeDurationMs: timestamp(end.at) - timestamp(start.at),
    evidence: { ...evidence, terminalLine: end.line, terminalType: end.type },
  };
}
export const watchdogFinalReadLimits = Object.freeze({
  intervalBytes: 1024 * 1024,
  headerBytes: 64 * 1024,
  timeoutMs: 1500,
});

async function readInterval(handle, position, length, signal) {
  const buffer = Buffer.allocUnsafe(length);
  for (let offset = 0; offset < length;) {
    signal.throwIfAborted();
    const { bytesRead } = await handle.read(
      buffer,
      offset,
      Math.min(64 * 1024, length - offset),
      position + offset,
    );
    demand(bytesRead > 0, 'log-truncated-during-read');
    offset += bytesRead;
  }
  return buffer;
}

async function historicalReceiptInterval(entry, proof, signal) {
  const { log, baseline } = entry,
    { byteBoundary, lineBoundary } = proof.evidence;
  const length = byteBoundary - baseline.bytes;
  demand(
    baseline.bytes > 0 && length > 0 && length <= watchdogFinalReadLimits.intervalBytes,
    'historical-interval-limit',
  );
  demand((await realpath(log.path)) === log.path, 'registered-log-redirected');
  const handle = await open(log.path, 'r');
  try {
    const before = await handle.stat({ bigint: true });
    demand(
      before.isFile() &&
        identity(before) === baseline.fileIdentity &&
        before.size >= BigInt(byteBoundary),
      'historical-log-identity-mismatch',
    );
    const headerBytes = await readInterval(
      handle,
      0,
      Math.min(watchdogFinalReadLimits.headerBytes, baseline.bytes),
      signal,
    );
    const headerEnd = headerBytes.indexOf(10);
    const bytes = await readInterval(handle, baseline.bytes - 1, length + 1, signal);
    demand(headerEnd >= 0 && bytes[0] === 10 && bytes.at(-1) === 10, 'incomplete-jsonl-boundary');
    const tail = bytes.subarray(1);
    const records = parseReceiptRecords({
      header: headerBytes.subarray(0, headerEnd),
      tail,
      log,
      now: timestamp(proof.checkedAt),
      wantedText: entry.payloadText,
      baseBytes: baseline.bytes,
      lineCount: lineBoundary,
      readFinal: true,
    });
    demand(records.session.source === baseline.hostLogSource, 'historical-session-source-mismatch');
    const after = await handle.stat({ bigint: true }),
      named = await stat(log.path, { bigint: true });
    demand(sameStat(before, after) && sameStat(before, named), 'log-changed-during-read');
    return {
      ...records,
      byteBoundary,
      lineCount: lineBoundary,
      fileIdentity: identity(before),
      intervalSha256: sha(tail),
    };
  } finally {
    await handle.close();
  }
}

// The persisted receipt anchors the historical offsets and digest. This checks
// its registered append interval and session header, without rehashing the prefix.
export async function inspectWatchdogManagerFinalEntry(
  entry,
  { signal = AbortSignal.timeout(watchdogFinalReadLimits.timeoutMs) } = {},
) {
  const { proof } = selectWatchdogDelivery(entry);
  if (!proof) return null;
  const current = { ...entry.context };
  delete current.sourceUpdatedAt;
  try {
    const saved = proof.evidence;
    const snap = await historicalReceiptInterval(entry, proof, signal);
    const result = correlate(entry, snap, proof.checkedAt, current, { verifyPrefix: false });
    const coordinates = [
      'byteBoundary',
      'lineBoundary',
      'startLine',
      'userLine',
      'terminalLine',
      'terminalType',
    ];
    if (
      result.receiptStatus !== 'turn-completed' ||
      result.nativeReminderTurnId !== proof.nativeReminderTurnId ||
      coordinates.some((key) => result.evidence[key] !== saved[key])
    )
      return null;
    const candidates = snap.finals.filter(
      (record) => record.turnId === result.nativeReminderTurnId,
    );
    if (candidates.length !== 1 || snap.finals.some((record) => !id(record.turnId))) return null;
    const record = candidates[0];
    const started = timestamp(result.nativeStartedAt),
      finalAt = timestamp(record.at);
    if (
      !record.nativeCompletion ||
      record.line <= saved.userLine ||
      record.line >= saved.terminalLine ||
      !Number.isFinite(record.createTime) ||
      record.createTime * 1000 < started ||
      record.createTime * 1000 > finalAt ||
      finalAt > timestamp(result.nativeCompletedAt)
    )
      return null;
    return {
      attemptId: entry.attemptId,
      hostId: entry.context.hostId,
      threadId: entry.context.threadId,
      nativeTurnId: result.nativeReminderTurnId,
      at: record.at,
      line: record.line,
      logSha256: saved.logSha256,
      byteBoundary: saved.byteBoundary,
      intervalSha256: snap.intervalSha256,
      assurance: 'registered-historical-interval',
    };
  } catch {
    return null;
  }
}
