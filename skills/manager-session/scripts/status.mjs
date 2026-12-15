import { resolve, join } from 'node:path';
import { pathToFileURL } from 'node:url';
import { readFile } from 'node:fs/promises';

const workerKeys = ['--team', '--worker', '--host', '--thread'];
const usage = 'status.mjs --runtime-root <trusted-checkout> --state <state.json> ' +
  '([--as-of <UTC-ISO-time>] [--round <roundId>] | --team <id> --worker <id> --host <hostId> --thread <threadId>)';

// A current restriction projection, never an idle signal, permission or reservation.
function workerContext(view, options) {
  const workerId = options.get('--worker');
  const matches = member => member?.role === 'Worker' && member.lifecycle === 'active' &&
    member.binding.status === 'bound' && member.binding.hostId === options.get('--host') &&
    member.binding.threadId === options.get('--thread');
  if (view.team.id !== options.get('--team') || !matches(view.members.find(m => m.id === workerId)))
    throw new Error('Current Worker binding does not match');
  if (view.schemaVersion === 2 &&
      (view.registry?.phase !== 'active' || !view.registry.readyMemberIds.includes(workerId)))
    throw new Error('Worker is not ready in the active Registry');

  const reservations = [], queued = [], holds = [];
  const rounds = new Map(view.rounds.map(r => [r.id, r]));
  for (const task of view.tasks) {
    if (task.workerId !== workerId) continue;
    const item = {roundId: task.roundId, taskId: task.id, status: task.status};
    if (task.handoffRisk || task.dispatchRisk || task.revocation?.execution === 'unknown')
      holds.push(item);
    if (task.status === 'approved' || task.status === 'cancelled') continue;
    if (!matches(rounds.get(task.roundId)?.members.find(m => m.id === workerId)))
      throw new Error('Outstanding work has a different Worker binding');
    (task.status === 'queued' ? queued : reservations).push(item);
  }
  return {teamId: view.team.id, workerId, sourceVersion: view.sourceVersion, asOf: view.asOf,
    reservations, queued, holds};
}
// The selected checkout is executable code; the caller must trust it.
export async function run(args, output = console.log) {
  const allowed = new Set(['--runtime-root', '--state', '--as-of', '--round', ...workerKeys]);
  const options = new Map();
  for (let i = 0; i < args.length; i += 2) {
    const key = args[i], value = args[i + 1];
    if (!allowed.has(key) || options.has(key) || !value || value.startsWith('--')) throw new Error(usage);
    options.set(key, value);
  }
  if (!options.has('--runtime-root') || !options.has('--state')) throw new Error(usage);
  const worker = workerKeys.some(k => options.has(k));
  if (worker && (workerKeys.some(k => !options.get(k)?.trim()) || options.has('--round') || options.has('--as-of')))
    throw new Error(usage);
  const root = resolve(options.get('--runtime-root'));
  const pkg = JSON.parse(await readFile(join(root, 'package.json'), 'utf8'));
  if (pkg.name !== 'codex-team-runtime') throw new Error('Selected checkout is not codex-team-runtime');
  const { snapshot } = await import(pathToFileURL(join(root, 'src/runtime.mjs')).href);
  const { readState } = await import(pathToFileURL(join(root, 'src/store.mjs')).href);
  const view = snapshot(await readState(resolve(options.get('--state'))), options.get('--as-of') ?? new Date().toISOString(), options.get('--round') ?? null);
  const result = worker ? workerContext(view, options) : view;
  output(JSON.stringify(result, null, 2));
  return result;
}
if (process.argv[1] && import.meta.url === pathToFileURL(resolve(process.argv[1])).href) {
  run(process.argv.slice(2)).catch(error => { console.error(`Error: ${error.message}`); process.exitCode = 1; });
}
