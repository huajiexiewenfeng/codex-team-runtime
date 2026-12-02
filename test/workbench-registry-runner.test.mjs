import assert from 'node:assert/strict';
import { EventEmitter } from 'node:events';
import { resolve } from 'node:path';
import { PassThrough } from 'node:stream';
import test from 'node:test';
import { createWorkbenchRegistryRunner } from '../src/workbench-registry-runner.mjs';

const python = resolve('installed-python');
const registry = resolve('registry.json');
const args = (team = 'team-a') => [
  '-I', '-X', 'utf8', '-m', 'codex_team_context.runtime_link', 'export', '--registry', registry, '--team', team,
];
function fixture(handle) {
  const children = [];
  function spawnProcess(exe, flags, options) {
    assert.equal(exe, python);
    assert.deepEqual(flags.slice(0, 5), ['-I', '-X', 'utf8', '-u', '-c']);
    assert.equal(options.shell, false);
    const child = Object.assign(new EventEmitter(), {
      stdin: new PassThrough(), stdout: new PassThrough(), stderr: new PassThrough(), killed: false,
      kill() { this.killed = true; },
    });
    children.push(child);
    child.stdin.on('data', bytes => handle(child, JSON.parse(String(bytes))));
    return child;
  }
  const runner = createWorkbenchRegistryRunner({ pythonExecutable: python, spawnProcess });
  return { runner, children };
}
const answer = (child, id, value) => child.stdout.write(JSON.stringify({ id, result: value }) + '\n');

test('reuses the interpreter and invokes a fresh isolated export for each queued request', async t => {
  let revision = 0;
  const { runner, children } = fixture((child, [id, path, team]) => {
    assert.equal(path, registry);
    setImmediate(() => answer(child, id, { team, revision: ++revision }));
  });
  t.after(() => runner.close());
  const result = await Promise.all(['team-a', 'team-b', 'team-a'].map(team => runner.execFile(python, args(team))));
  assert.deepEqual(result.map(x => JSON.parse(x.stdout)), [
    { team: 'team-a', revision: 1 }, { team: 'team-b', revision: 2 }, { team: 'team-a', revision: 3 },
  ]);
  assert.equal(children.length, 1);
});

test('accepts only the bound executable and exact read-only command', async t => {
  const { runner, children } = fixture(() => assert.fail('unexpected export'));
  t.after(() => runner.close());
  const invalid = args();
  invalid[5] = 'apply';
  await assert.rejects(runner.execFile(python, invalid), /Only the configured/);
  await assert.rejects(runner.execFile(resolve('other-executable'), args()), /Only the configured/);
  await assert.rejects(runner.execFile(python, args('--unsafe')), /Only the configured/);
  assert.equal(children.length, 0);
});

for (const [name, fault, message] of [
  ['timeout while starting', () => {}, /timed out/],
  ['process exit', c => c.emit('close', 2), /closed/],
  ['malformed JSON', c => c.stdout.write('broken\n'), /JSON/],
  ['response for another request', (c, id) => answer(c, id + 1, {}), /ID mismatch/],
  ['oversized stdout', c => c.stdout.write('x'.repeat(400)), /stdout limit/],
  ['oversized stderr', c => c.stderr.write('x'.repeat(400)), /stderr/],
  ['official exporter rejection', (c, id) => c.stdout.write(JSON.stringify({ id, error: 'unavailable' }) + '\n'), /unavailable/],
]) {
  test(name + ' fails the read and the next request starts a fresh process', async t => {
    let first = true;
    const { runner, children } = fixture((child, [id]) => {
      if (first) { first = false; fault(child, id); }
      else answer(child, id, { ok: true });
    });
    t.after(() => runner.close());
    await assert.rejects(runner.execFile(python, args(), { timeout: 100, maxBuffer: 128 }), message);
    assert.equal(children[0].killed, true);
    assert.deepEqual(JSON.parse((await runner.execFile(python, args())).stdout), { ok: true });
    assert.equal(children.length, 2);
  });
}

test('service close rejects the active read and later queued reads', async () => {
  let started;
  const starting = new Promise(resolveStarted => { started = resolveStarted; });
  const { runner, children } = fixture(() => started());
  const calls = [runner.execFile(python, args()), runner.execFile(python, args())];
  await starting;
  runner.close();
  await Promise.all(calls.map(call => assert.rejects(call, /closed/)));
  assert.equal(children.length, 1);
  assert.equal(children[0].killed, true);
});
