import assert from 'node:assert/strict';
import test from 'node:test';
import {readFile} from 'node:fs/promises';
import {poolSummary} from '../src/team-workbench-data.mjs';
import {renderPool} from '../src/team-workbench-client.mjs';

const ids = Array.from({length: 7}, (_, i) => 'w' + i);
const state = {
  team: {id: 't'}, registry: {registryId: 'r', teamRevision: 5, readyMemberIds: ids},
  members: ids.map(id => ({id, role:'Worker', lifecycle:'active'})),
  tasks: ['reviewing','submitted','blocked','executing','rework','approved','cancelled']
    .map((status,i) => ({workerId: ids[i],status})),
};
const view = {registryId:'r', teamId:'t', teamRevision:5, memberIds:ids,
  maxDynamicWorkers:10, reserved:0, available:3};

test('seven members, two idle, three free slots, one task deferred out of six', () => {
  const summary = poolSummary(state, view);
  assert.deepEqual(summary, {size:7, maxDynamicWorkers:10, busy:5, idle:2, held:0, reserved:0, available:3});
  assert.equal(6-summary.idle-summary.available,1);
  assert.match(renderPool(summary), /动态池 7.*忙碌 5.*空闲 2.*可新增 3/);
  assert.doesNotMatch(renderPool(summary), /memberIds|w0|w1/);
  assert.equal(renderPool(undefined),'');
});

test('pool summary cannot silently admit pending, queued or unverified members', () => {
  const s=structuredClone(state);
  s.tasks.push({workerId:'w6',status:'queued'});
  s.registry.readyMemberIds = ids.slice(0,5);
  const summary=poolSummary(s,{...view, reserved:3,available:0});
  assert.equal(summary.held,2);
  assert.equal(summary.idle,0);
  assert.equal(summary.available,0);
  assert.equal(poolSummary(state,{...view,maxDynamicWorkers:2,available:0}).size,7);
  for(const invalid of [{teamId:'other'},{teamRevision:4},{registryId:'other'},
    {memberIds:[...ids,'unknown']},{memberIds:[...ids,'w0']},{reserved:-1},{available:4}])
    assert.throws(()=>poolSummary(state,{...view,...invalid}));
  assert.match(renderPool(null), /未知/);
});

test('pool creation order and recovery are linked to the Manager entry points', async () => {
  const load = name => readFile(new URL('../skills/manager-session/'+name,import.meta.url),'utf8');
  for (const file of ['SKILL.md','references/project-dispatch.md','references/operations.md','references/team-context.md'])
    assert.match(await load(file), /dynamic-pool\.md/);
  const text = await load('references/dynamic-pool.md');
  for (const key of ['pool_status','reserve_dynamic','register_dynamic','release_dynamic','maxDynamicWorkers',
    '动态Worker-01-一键升级','configure_pool','claim','unknown','exit_member']) assert.ok(text.includes(key));
});
