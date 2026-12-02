// Offline candidate. The observer must query the same Desktop host that owns the Manager.
import { inspectWatchdog, timestamp, watchdogPolicy } from './watchdog-checker.mjs';
const earlyMs = 5 * 60_000;
export async function inspectEarlyReview(state, at, observeManager, policy = watchdogPolicy) {
  const regular = inspectWatchdog(state, at, policy);
  if (typeof observeManager !== 'function' || policy.pendingMs <= earlyMs) return regular;
  const regularKeys = new Set(regular.anomalies.map(a => a.key));
  const early = inspectWatchdog(state, at, {...policy, pendingMs:earlyMs}).anomalies
    .filter(a => a.type === 'submission-unhandled' && !regularKeys.has(a.key));
  if (!early.length) return regular;
  const managers = state.members.filter(m => m.role === 'Manager' && m.lifecycle === 'active' && m.binding.status === 'bound');
  if (managers.length !== 1) return regular;
  const {hostId,threadId} = managers[0].binding;
  let observation;
  try { observation = await observeManager({hostId,threadId}); } catch { return regular; }
  if (observation?.status !== 'idle' || observation.hostId !== hostId || observation.threadId !== threadId) return regular;
  const age = timestamp(at) - Date.parse(observation.observedAt);
  if (!Number.isFinite(age) || age < 0 || age > 5000) return regular;
  return {...regular, anomalies:regular.anomalies.concat(early)};
}
export async function stillPending(candidate, readState, at, observeManager) {
  const current = await inspectEarlyReview(await readState(), at, observeManager);
  return current.anomalies.some(a => a.key === candidate.key && a.evidenceHash === candidate.evidenceHash);
}
