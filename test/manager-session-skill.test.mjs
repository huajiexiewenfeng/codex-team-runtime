import test from 'node:test';
import assert from 'node:assert/strict';
import { mkdtemp, readFile, readdir, writeFile, rm, realpath } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join, dirname, basename } from 'node:path';
import { fileURLToPath } from 'node:url';
import { spawnSync } from 'node:child_process';
import { run } from '../skills/manager-session/scripts/status.mjs';
import { demoState } from '../src/demo.mjs';
import { progressSummary } from '../src/progress-summary.mjs';
import { evolve, snapshot } from '../src/runtime.mjs';
const root = fileURLToPath(new URL('..', import.meta.url));
const asOf = '2026-09-05T01:00:00.000Z';
async function fixture(t) {
  const dir = await mkdtemp(join(tmpdir(), 'manager-skill-'));
  t.after(async () => {
    const expectedParent = await realpath(tmpdir());
    const target = await realpath(dir);
    assert.equal(dirname(target), expectedParent, 'Refuse cleanup outside exact temp parent');
    assert.ok(basename(target).startsWith('manager-skill-'), 'Refuse cleanup without fixture prefix');
    await rm(target, { recursive: true, force: true });
  });
  const path = join(dir, 'state.json'), state = demoState();
  await writeFile(path, JSON.stringify(state));
  return { dir, path, state, args: ['--runtime-root', root, '--state', path, '--as-of', asOf] };
}
test('skill status delegates canonical snapshot without changing state or creating files', async t => {
  const f = await fixture(t), before = await readFile(f.path, 'utf8');
  let output;
  const result = await run(f.args, value => { output = value; });
  assert.deepEqual(result, snapshot(f.state, asOf));
  assert.deepEqual(JSON.parse(output), result);
  assert.equal(await readFile(f.path, 'utf8'), before);
  assert.deepEqual(await readdir(f.dir), ['state.json']);
  assert.equal(result.reporting.actual, 'unknown');
});
test('skill history selects a round without reopening or resuming reports', async t => {
  const f = await fixture(t);
  const result = await run([...f.args, '--round', 'round-demo'], () => {});
  assert.deepEqual(result, snapshot(f.state, asOf, 'round-demo'));
  assert.deepEqual(JSON.parse(await readFile(f.path, 'utf8')), f.state);
});
test('skill rejects mutations, duplicates, missing arguments and unknown rounds', async t => {
  const f = await fixture(t);
  for (const args of [[], ['apply'], [...f.args, '--state', f.path], [...f.args, '--round'], [...f.args, '--round', 'absent']]) await assert.rejects(run(args, () => {}));
  assert.deepEqual(JSON.parse(await readFile(f.path, 'utf8')), f.state);
});
test('skill fails closed on malformed state or non-runtime checkout', async t => {
  const f = await fixture(t);
  await writeFile(f.path, '{');
  await assert.rejects(run(f.args, () => {}));
  assert.equal(await readFile(f.path, 'utf8'), '{');
  await writeFile(join(f.dir, 'package.json'), JSON.stringify({name:'other'}));
  await assert.rejects(run(['--runtime-root', f.dir, '--state', f.path], () => {}), /not codex-team-runtime/);
});
test('skill executable prints JSON and returns nonzero for rejected arguments', async t => {
  const f = await fixture(t), script = join(root, 'skills/manager-session/scripts/status.mjs');
  const ok = spawnSync(process.execPath, [script, ...f.args], {encoding:'utf8'});
  assert.equal(ok.status, 0, ok.stderr);
  assert.equal(JSON.parse(ok.stdout).snapshotId, snapshot(f.state, asOf).snapshotId);
  const bad = spawnSync(process.execPath, [script, '--activate'], {encoding:'utf8'});
  assert.equal(bad.status, 1);
  assert.match(bad.stderr, /Error:/);
});

const workerArgs = (f, id) => [...f.args.slice(0, 4), '--team', 'demo-team',
  '--worker', id, '--host', 'fixture-host', '--thread', 'fixture-' + id];

test('worker status reads only current reservations for the exact binding with no team writes', async t => {
  const f = await fixture(t), before = await readFile(f.path, 'utf8');
  for (const [id, expected] of [['worker-01', []], ['worker-02', ['reviewing']],
    ['worker-03', ['blocked']], ['worker-04', ['executing']]]) {
    let text;
    const view = await run(workerArgs(f, id), value => { text = value; });
    assert.deepEqual(JSON.parse(text), view);
    assert.equal(view.workerId, id);
    assert.deepEqual(view.reservations.map(x => x.status), expected);
    assert.deepEqual(view.queued, []);
    assert.deepEqual(view.holds, []);
    assert.doesNotMatch(text, /observations|events|fixture:test-result|threadId|dispatchAllowed|"idle"/);
  }
  assert.equal(await readFile(f.path, 'utf8'), before);
  assert.deepEqual(await readdir(f.dir), ['state.json']);
});

test('worker status separates a queued follow-up from pre-acceptance work across rounds', async t => {
  const f = await fixture(t);
  let state = f.state;
  const apply = (type, data, actor = 'manager') => {
    state = evolve(state, {id:'step-' + state.version, type, actor, at: asOf,
      source:{kind:'fixture',ref:'offline'}, ...data}, state.version);
  };
  apply('openRound', {roundId:'next', title:'Next'});
  apply('enqueue', {roundId:'next', taskId:'future', title:'Another goal', required:true, assignedAt:null,
    caller:{hostId:'fixture-host',threadId:'fixture-manager'}, workerId:'worker-02'});
  const task = {roundId:'round-demo', taskId:'T-2'};
  for (const phase of ['rework','submitted','reviewing','approved']) {
    if (phase === 'rework') apply('rework', {...task,summary:'Correct failure'});
    if (phase === 'submitted') apply('submit', {...task,summary:'Ready'},'worker-02');
    if (phase === 'reviewing') apply('review', task);
    if (phase === 'approved') apply('approve', {...task,summary:'Verified',evidence:['fixture:test']});
    await writeFile(f.path, JSON.stringify(state));
    const view = await run(workerArgs(f,'worker-02'), () => {});
    assert.deepEqual(view.reservations, phase === 'approved' ? [] : [{...task,status:phase}]);
    assert.deepEqual(view.queued, [{roundId:'next',taskId:'future',status:'queued'}]);
  }
});

test('worker status rejects wrong identity, partial selectors and historical views', async t => {
  const f = await fixture(t), args = workerArgs(f,'worker-01');
  const inputs = [args.slice(0,-2), args.slice(0,6), workerArgs(f,'liaison'), workerArgs(f,'manager'),
    [...args, '--round','round-demo'], [...args,'--as-of',asOf], ...[5,7,9,11].map(i => args.with(i,'other'))];
  for (const input of inputs) {
    let emitted = false;
    await assert.rejects(run(input, () => { emitted = true; }));
    assert.equal(emitted,false);
  }
});

test('direct work is scoped by task ownership and standing duties survive one-off requests', async () => {
  const skill = await readFile(join(root,'skills/manager-session/SKILL.md'),'utf8');
  const ops = await dispatchGuidance('operations');
  const team = await dispatchGuidance('team-context');
  const project = await dispatchGuidance('project-dispatch');
  assert.match(skill, /operations\.md#direct-requests-to-a-worker/);
  assert.match(team, /operations\.md#direct-requests-to-a-worker/);
  assert.match(ops, /same goal.*original Manager.*user to relay/i);
  assert.match(ops, /independent small.*directly to the user.*no team submission/i);
  assert.match(ops, /busy or unknown.*no automatic.*queue/i);
  assert.match(ops, /--worker.*all rounds/i);
  assert.match(project, /worker-domains\.md.*member ID.*binding.*domain/i);
  assert.match(project, /stale.*rebound/i);
});

test('Manager role governs ordinary workflow selection and recall is conditional', async () => {
  const skill = await readFile(join(root, 'skills/manager-session/SKILL.md'), 'utf8');
  const guide = await readFile(join(root, 'skills/manager-session/references/manager-supervision.md'), 'utf8');
  const entry = skill.indexOf('Established Manager only: keep Manager duties before ordinary workflow routing');
  assert.ok(entry >= 0 && entry < skill.indexOf('## Intent routing'));
  assert.match(skill.slice(entry), /Reuse valid context; if missing, stale or conflicting, use \[Manager recall\]/);
  const managerEntry = guide.split('## Manager entry and recall')[1].split('## Progress and acceptance')[0];
  assert.match(managerEntry, /Apply the established Manager role first.*Continue\/start\/fix.*delegate implementation to a formal Worker/);
  assert.match(managerEntry, /Questions alone do not start dispatch, review or contact/);
  assert.match(managerEntry, /honor explicit changes of role or allocation within scope/);
  assert.match(managerEntry, /Reuse valid identity\/team\/duties; recover missing, stale or conflicting/);
  assert.match(managerEntry, /only at existing checkpoints, never per turn\/tool/);
  assert.match(managerEntry, /sharedRules.*roleDuties.*managerGuidance.*never apply the native filter/);
  assert.match(managerEntry, /Recovery\/readiness is no dispatch authority or admission bypass/);
});

test('normal Manager supervision keeps decision boundaries in the core and routes technical detail on demand', async () => {
  const dir = join(root, 'skills/manager-session/references');
  const guide = await readFile(join(dir, 'manager-supervision.md'), 'utf8');
  const detail = await readFile(join(dir, 'manager-supervision-reference.md'), 'utf8');
  assert.match(guide, /normal supervision read this guide only.*unfamiliar host, unsupported result shape or parameter\/capability question/);
  assert.match(guide, /no separate model round just to load a file/);
  assert.match(guide, /No Worker\/Liaison reads, calls, fields or steps/);
  assert.match(guide, /taskChecks.*pendingSubmissions.*exact .task_id.*explicit team overview/);
  assert.match(guide, /actual diff\/artifacts.*without Worker turns/);
  assert.match(guide, /fixed wait template\]\(\.\.\/scripts\/functions-exec-wait-template\.js\).*filter before model output/);
  assert.match(detail, /Project only these four fields after matching the exact requested host\/thread and its unique valid poll/);
  assert.match(detail, /extra fields\/body injection.*become bounded unknown without raw fallback/);
  assert.match(guide, /Keep executing\/rework completion discovery at existing checkpoints/);
  assert.match(guide, /exact ended\/idle with neither current submission nor active blocker, last turn only/);
  assert.match(guide, /unknown.*grants no body read, resend, redispatch, release, polling or timers/);
  assert.match(guide, /keeping mode and admission unchanged.*Receive starts review only.*independent acceptance/);
  assert.match(guide, /manager-supervision-reference\.md#manager-only-named-operations-local-trial/);
  assert.match(detail, /^## Manager-only named operations \(local trial\)$/m);
  assert.match(detail, /2048 characters, with a 4096-character aggregate/);
  assert.match(detail, /Resume that same execution via functions.wait/);
});

test('formal Manager receipt and decision route through one supervision entry', async () => {
  const dir = join(root, 'skills/manager-session');
  const skill = await readFile(join(dir, 'SKILL.md'), 'utf8');
  const notice = await readFile(join(dir, 'references/completion-notification.md'), 'utf8');
  const guide = await readFile(join(dir, 'references/manager-supervision.md'), 'utf8');
  const route = 'manager-supervision.md#manager-only-named-operations-local-trial';
  const skillEntry = skill.split('\n').find(line => line.includes('Worker stage completion / submission / Manager receipt'));
  assert.ok(skillEntry.includes('references/' + route));
  assert.doesNotMatch(skillEntry + notice, /receive-submission/);
  assert.ok(notice.split('## Manager receipt and review')[1].includes(route));
  const managerEntry = guide.split('## Manager-only named operations (local trial)')[1];
  assert.match(managerEntry, /runManagerReviewStage.*phase: 'receive'.*After independent review.*separate invocation.*phase: 'decision'.*managerDecisionConfirmed: true.*record_decision/);
  assert.match(managerEntry, /receive-submission.*verified older installations.*exact original operation/);
  assert.match(managerEntry, /unknown outcome, partial effect or conflict: stop and reconcile.*Never automatically fall back.*or resend/);
});

test('Manager acceptance respects assignment and the agreed solution boundary', async () => {
  const guide = await readFile(join(root, 'skills/manager-session/references/manager-supervision.md'), 'utf8');
  const entry = guide.split('## Manager-only named operations (local trial)')[1].replace(/\s+/g, ' ');
  assert.match(entry, /only formal tasks owned by this Manager.*independent work.*directly to the user/i);
  assert.match(entry, /user and Manager agree.*Workers implement and self-check/i);
  assert.match(entry, /better implementations.*agreed.*impact.*decision owner.*approval/i);
  assert.ok(entry.indexOf('only formal tasks') < entry.indexOf('register receipt'));
});

test('Manager distinguishes review gaps from defects and external dependencies', async () => {
  const guide = await readFile(join(root, 'skills/manager-session/references/manager-supervision.md'), 'utf8');
  const entry = guide.split('## Manager-only named operations (local trial)')[1].replace(/\s+/g, ' ');
  assert.match(entry, /actual result.*exact version.*independent tests/i);
  assert.match(entry, /authorized checks.*only the missing evidence.*external blocker/i);
  assert.match(entry, /rework only for material.*summary.*expected results/i);
  assert.match(entry, /optional improvements.*approval/i);
  assert.match(entry, /resubmission.*affected.*reuse valid evidence/i);
  assert.match(entry, /stalls.*root cause.*no fixed retry limit/i);
  assert.match(entry, /genuine external dependency.*required.*same submission\/review/i);
});

async function dispatchGuidance(name) {
  const path = join(root, 'skills/manager-session/references', name + '.md');
  return (await readFile(path, 'utf8')).replace(/\s+/g, ' ');
}

test('dispatch separates binding decisions, suggestions and independent implementation', async () => {
  const guide = await dispatchGuidance('project-dispatch');
  assert.match(guide, /user and Manager.*outcome.*why/i);
  assert.match(guide, /settled decisions.*suggestions.*implementation choices/i);
  assert.match(guide, /decision owner.*before changing/i);
  assert.match(guide, /version and section.*accessible.*excerpt/i);
  assert.match(guide, /research or comparison.*no implementation/i);
  assert.match(guide, /actual upstream artifact.*until that artifact is accepted/i);
});

test('choose a formal Worker by verified responsibility before availability', async () => {
  const guide = await dispatchGuidance('project-dispatch');
  assert.match(guide, /verified duties.*task history.*title/i);
  assert.match(guide, /long-term Worker.*continuity/i);
  assert.match(guide, /do not borrow.*unrelated.*idle/i);
  assert.match(guide, /dynamic parallel Worker.*independent.*no lasting ownership/i);
  assert.match(guide, /coordination and integration costs/i);
  assert.match(guide, /already queued or started keeps its recorded owner/i);
  assert.match(guide, /member-creation authorization.*host rules and resource limits/i);
});

test('handoff allows a scoped delta without weakening the recoverable assignment', async () => {
  const ops = await dispatchGuidance('operations');
  assert.match(ops, /no fixed business template/i);
  assert.match(ops, /verified.*references.*protocol fields/i);
  assert.match(ops, /original task ID.*delta.*retained.*affected acceptance/i);
  assert.match(ops, /preserve the requested behavior.*unspecified mechanism.*requirement/i);
  assert.match(ops, /immutable.*brief/i);
  assert.match(ops, /separately testable outcome.*queue-task/i);
  assert.match(ops, /source\.ref.*recoverable handoff/i);
  assert.match(ops, /native idle.*not acceptance/i);
});

test('only the established Manager offers a local note and resumes the same design', async () => {
  const entry = (await readFile(join(root, 'skills/manager-session/SKILL.md'), 'utf8'))
    .split('## Intent routing')[0].replace(/\s+/g, ' ');
  assert.match(entry, /Manager only.*design discussion.*no reusable record.*once per topic/i);
  assert.match(entry, /consent.*declined or ignored.*without asking again/i);
  assert.match(entry, /same document.*decisions.*reasons.*open questions.*authorized/i);
  assert.match(entry, /team-context\.md#local-design-recovery/);
  const recovery = await dispatchGuidance('team-context');
  assert.match(recovery, /current conversation.*never guess.*file ?name/i);
  assert.match(recovery, /opening.*relevant sections.*HTML.*on demand/i);
  assert.match(recovery, /local.*Wiki.*authorization/i);
});

test('overlapping Wiki updates use one existing writer and ordinary evidence', async () => {
  const handoff = await dispatchGuidance('project-dispatch');
  const submit = await dispatchGuidance('structured-submission');
  assert.match(handoff, /same Wiki page.*one authorized Worker.*latest page.*integration/i);
  assert.match(handoff, /unrelated edits.*conflict.*evidence/i);
  assert.match(submit, /shared Wiki page.*summary.*evidenceRef.*gaps/i);
});

test('design discussion stops at the entry while actions still need current authority', async () => {
  const skill = await readFile(join(root, 'skills/manager-session/SKILL.md'), 'utf8');
  const intro = skill.split('## Intent routing')[0].replace(/\s+/g, ' ');
  assert.match(intro, /discussion only.*no team action.*dispatch.*poll.*review/i);
  assert.match(intro, /reuse.*static.*version.*missing/i);
  assert.match(intro, /verify.*identity.*authorization.*occupancy.*task.*delivery/i);
  assert.match(intro, /operations\.md#ownership-and-continuation/);
  assert.match(intro, /team-context\.md#foreground-manager-recovery/);
  assert.doesNotMatch(intro, /structured-submission\.md|dashboard\.md|runtime-usage\.md/);
});

test('supervision reaches the Manager guide directly and preserves the compatibility anchor', async () => {
  const skill = await readFile(join(root, 'skills/manager-session/SKILL.md'), 'utf8');
  const ops = await dispatchGuidance('operations');
  const legacy = await dispatchGuidance('structured-submission');
  assert.doesNotMatch(skill + ops, /structured-submission\.md#results-first-supervision/);
  const route = skill.split('### Supervision and acceptance')[1]?.split('\n##')[0] ?? '';
  assert.match(route, /references\/manager-supervision\.md\)/);
  assert.match(route, /taskChecks.*pendingSubmissions.*task_id/s);
  assert.match(route, /references\/manager-supervision\.md#manager-only-named-operations-local-trial/);
  assert.doesNotMatch(route, /structured-submission\.md|receive-submission/);
  assert.match(ops, /submitted work.*manager-supervision\.md#manager-only-named-operations-local-trial/);
  assert.match(legacy, /## Results-first supervision.*\(manager-supervision\.md\)/);
});

test('dispatch, uncertain delivery, submission and dashboard retain distinct action routes', async () => {
  const skill = await readFile(join(root, 'skills/manager-session/SKILL.md'), 'utf8');
  const dispatch = skill.split('### Dispatch')[1]?.split('\n##')[0] ?? '';
  assert.match(dispatch, /project-dispatch\.md.*worker-composition-contract.*busy-worker-admission/s);
  assert.match(dispatch, /dispatch-runtime\.md.*legacy.*delivery-recovery\.md/is);
  assert.match(dispatch, /unknown.*reservation.*reconcile.*resend/is);
  const ops = await dispatchGuidance('operations');
  assert.match(ops, /before writing.*fixed dispatch.*enqueue.*E04.*legacy attempts only/i);
  assert.match(ops, /legacy attempts only.*delivery-recovery\.md/i);
  assert.match(skill, /references\/structured-submission\.md\)/);
  assert.match(skill, /references\/completion-notification\.md\)/);
  assert.match(skill, /references\/dashboard\.md\)/);
  assert.match(skill, /references\/operations\.md#timer-authorization-and-expiry/);
  assert.doesNotMatch(skill, /read .*runtime-usage\.md.* in full/i);
});

test('Manager review registers receipt before assessment and records formed dispositions this turn', async () => {
  const guide = await readFile(join(root, 'skills/manager-session/references/manager-supervision.md'), 'utf8');
  assert.match(guide, /same turn.*substantive assessment/);
  assert.match(guide, /recover any existing review first.*do not repeat receipt/);
  assert.match(guide, /before ending that turn/);
  assert.match(guide, /Status questions and read-only reminders alone do not start review/);
});

test('Manager dependency fallback remains traceable without changing state or Watchdog reminders', async () => {
  const guide = await readFile(join(root, 'skills/manager-session/references/manager-supervision.md'), 'utf8');
  assert.match(guide, /existing handoff.*exact task\/submission.*who.*what.*resum/);
  assert.match(guide, /preserve actual state/);
  assert.match(guide, /Existing Watchdog reminders remain unchanged/);
});

test('review block reason is readable and unblock resumes the same submission and review', () => {
  let state = demoState();
  const current = () => progressSummary(state, 'T-2').tasks[0];
  const original = current();
  assert.equal(original.status, 'reviewing');
  const apply = (type, summary, at) => {
    state = evolve(state, { id: 'review-resume-' + type, type, actor: 'manager', at,
      source: { kind: 'fixture', ref: 'review-dependency' }, roundId: 'round-demo', taskId: 'T-2', summary }, state.version);
  };
  const reason = 'Integration owner must provide host result; resume on matching artifact evidence';
  apply('block', reason, '2026-09-05T01:01:00.000Z');
  const blocked = current();
  assert.equal(blocked.status, 'blocked');
  assert.equal(blocked.managerBlocker.reason, reason);
  assert.equal(blocked.latestSubmission.id, original.latestSubmission.id);
  assert.equal(blocked.latestReview.id, original.latestReview.id);
  apply('unblock', 'Matching artifact evidence received', '2026-09-05T01:02:00.000Z');
  const beforeRead = structuredClone(state), resumed = current();
  assert.equal(resumed.status, 'reviewing');
  assert.equal(resumed.managerBlocker, null);
  assert.deepEqual(resumed.latestSubmission, original.latestSubmission);
  assert.deepEqual(resumed.latestReview, original.latestReview);
  assert.deepEqual(state, beforeRead);
});
