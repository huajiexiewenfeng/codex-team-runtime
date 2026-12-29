import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import {createHash} from 'node:crypto';
import {fixture} from './manager-operations-helper.mjs';
import {bindManagerOrigin} from '../scripts/manager-origin.mjs';

const previousMask=process.umask(0o077);
test.after(()=>process.umask(previousMask));
const sha=b=>createHash('sha256').update(b).digest('hex');
const iso=offset=>new Date(Date.now()+offset).toISOString();
async function setup(t){
  const f=await fixture(t);
  const registryPath=path.join(f.root,'registry.json');
  for(const p of [f.statePath,registryPath])
    fs.writeFileSync(p,fs.readFileSync(p,'utf8').replaceAll('fake-host','local'));
  const state=await f.raw();
  const python=path.join(f.root,'synthetic-export');
  const projection=await f.options.exporter(state);
  fs.writeFileSync(python,"#!/bin/sh\nprintf '%s\\n' '"+JSON.stringify(projection)+"'\n",{mode:0o700});
  const s={hostId:'local',managerId:'fake-m',managerTurnId:'managerTurn',workerId:'fake-w',
    originThreadId:'origin',originTurnId:'sourceTurn',originRef:'origin:'+sha('origin'),
    teamId:'team',roundId:'r',workId:'pilot',statePath:f.statePath,scopeExpiresAt:iso(600000),
    startedAt:iso(-5000),active:true,inScope:true,exclusive:true,online:true,originOnly:true,history:'fresh'};
  const task={statePath:f.statePath,operationId:s.workId,caller:{hostId:'local',threadId:s.managerId},
    teamId:'team',roundId:'r',workerId:'w',expectedVersion:state.version,mode:'legacy',reason:'before_dispatch',
    title:'Synthetic',required:true,brief:{text:'原文\r\n合成 😀',scope:'offline',materialRefs:['fixture'],
    authorizationRef:s.originRef,dependencyRef:'synthetic'},admission:{native:{host_id:'local',
    thread_id:s.workerId,status:'idle',evidence_ref:'fixture:idle'}},baseline:{outcome:'not-attempted',evidence_ref:'fixture:fresh'}};
  let proof;
  const bind=()=>bindManagerOrigin(f.root,{python,readSession:()=>s,readTask:()=>task,readProof:()=>proof});
  function receipt(r,raw={isError:false,structuredContent:{threadId:s.workerId,turnId:'accepted-turn'}}){
    const w=JSON.parse(fs.readFileSync(r.workerFile));
    const receiptFile=path.join(f.root,'receipt.json'),bytes=JSON.stringify({attemptId:w.attemptId,inputFingerprint:w.inputFingerprint,raw});
    fs.writeFileSync(receiptFile,bytes,{flag:'wx',mode:0o600});s.history='attempted';
    return proof={managerId:s.managerId,managerTurnId:s.managerTurnId,originThreadId:s.originThreadId,
      originTurnId:s.originTurnId,workId:s.workId,workerSHA256:r.sha256,receiptFile,receiptSHA256:sha(bytes),raw,verified:true};
  }
  return {...f,s,task,bind,receipt};
}
test('original save, fresh claim, compact packet, original result, no send',async t=>{
  const f=await setup(t),r=await f.bind().prepare();
  assert.equal(r.status,'exported',JSON.stringify(r));
  const bytes=fs.readFileSync(r.workerFile);
  assert.equal(sha(bytes),r.sha256);
  const w=JSON.parse(bytes);assert.equal(JSON.stringify(w),bytes.toString());
  assert.deepEqual(Object.keys(w).sort(),'version originThreadId originTurnId originRef teamId managerId workerId workId taskId roundId attemptId inputFingerprint expiresAt hostRequest'.split(' ').sort());
  assert.equal(w.expiresAt,f.s.scopeExpiresAt);
  assert.equal(w.hostRequest.arguments.threadId,f.s.workerId);
  assert.ok(w.hostRequest.arguments.prompt.endsWith(f.task.brief.text));
  assert.equal(r.sendNow,false);f.receipt(r);
  const booked=await f.bind().record();
  assert.equal(booked.status,'recorded',JSON.stringify(booked));assert.equal(booked.outcome,'accepted');
  assert.equal((await f.raw()).events.filter(e=>e.type==='startTask').length,1);
});

test('single exclusive topic survives concurrency, new front, changed work number and missing export',async t=>{
  const f=await setup(t);
  f.s.scopeExpiresAt=iso(3600000);
  const start=Date.now(),owner=f.bind();
  const all=await Promise.all([owner.prepare(),owner.prepare(),f.bind().prepare()]);
  const winners=all.filter(x=>x.status==='exported');
  assert.equal(winners.length,1);
  assert.ok(Date.parse(winners[0].expiresAt)<=Date.now()+900000 && Date.parse(winners[0].expiresAt)>=start+900000);
  fs.unlinkSync(winners[0].workerFile);
  f.task.expectedVersion=(await f.raw()).version;
  assert.equal((await f.bind().prepare()).status,'hold');
  f.s.workId=f.task.operationId='different';
  assert.equal((await f.bind().prepare()).status,'hold');
  assert.equal((await f.raw()).tasks.length,1);
  assert.equal((await f.raw()).events.filter(e=>e.type==='startTask').length,1);
});
test('old, ambiguous, offline, out of scope and caller-supplied attempts are refused',async t=>{
  const f=await setup(t);
  for(const patch of [{history:'prepared'},{history:'unknown'},{history:'attempted'},{hostId:'other'},
    {active:false},{inScope:false},{exclusive:false},{online:false},{originOnly:false},
    {managerId:'other'},{workerId:'other'},{originThreadId:f.s.managerId},{scopeExpiresAt:iso(-1)},
    {startedAt:iso(50000)},{originRef:'origin:'+sha('else')},{repairFingerprint:'x'}]){
    const before={...f.s};Object.assign(f.s,patch);
    assert.equal((await f.bind().prepare()).status,'hold');for(const k of Object.keys(patch))delete f.s[k];
    Object.assign(f.s,before);
  }
  assert.equal((await f.bind().prepare(f.task)).status,'hold');
  f.task.baseline.outcome='unknown';
  assert.equal((await f.bind().prepare()).status,'hold');
  assert.equal((await f.raw()).tasks.length,0);
});
test('lost contact after claim cannot be turned into a new export',async t=>{
  const f=await setup(t);
  let n=0;
  const owner=bindManagerOrigin(f.root,{python:path.join(f.root,'synthetic-export'),
    readTask:()=>f.task,readSession:()=>({...f.s,online:++n<4})});
  assert.deepEqual(await owner.prepare(),{status:'hold',stage:'fresh-claim',sendNow:false});
  assert.equal((await f.raw()).events.filter(e=>e.type==='startTask').length,1);
  assert.equal((await f.bind().prepare()).status,'hold');
});
test('receipt file alone, proof substitution, symlink and changed attempt never book a result',async t=>{
  const f=await setup(t),r=await f.bind().prepare();
  const proof=f.receipt(r);
  for(const patch of [{verified:false},{workerSHA256:sha('bad')},{receiptSHA256:sha('other')},
    {originTurnId:'else'},{managerTurnId:'else'},{raw:{}},{workId:'new'}]){
    const before={...proof};Object.assign(proof,patch);
    assert.equal((await f.bind().record()).status,'hold');Object.assign(proof,before);
  }
  const original=proof.receiptFile;
  proof.receiptFile=path.join(f.root,'alias');fs.symlinkSync(original,proof.receiptFile);
  assert.equal((await f.bind().record()).status,'hold');
  proof.receiptFile=original;
  const wrong=JSON.parse(fs.readFileSync(original));wrong.attemptId='e04-'+sha('other');
  fs.writeFileSync(original,JSON.stringify(wrong));proof.receiptSHA256=sha(JSON.stringify(wrong));
  assert.equal((await f.bind().record()).status,'hold');
  assert.ok(!fs.existsSync(path.join(path.dirname(r.workerFile),'native.json')));
});
for(const [outcome,raw] of [['unknown',{isError:false,structuredContent:{unexpected:true}}],
  ['denied',{isError:true,structuredContent:{code:'POLICY_DENIED'}}]]){
  test('original result classification: '+outcome+' never reopens send',async t=>{
    const f=await setup(t),r=await f.bind().prepare();f.receipt(r,raw);
    const booked=await f.bind().record();assert.equal(booked.outcome,outcome);
    assert.equal((await f.bind().prepare()).status,'hold');
    assert.deepEqual(JSON.parse(fs.readFileSync(path.join(path.dirname(r.workerFile),'native.json'))).raw,raw);
  });
}

test('historical saved request and prepared evidence are never a source of fresh permission',async t=>{
  const f=await setup(t);
  const dir=path.join(f.root,sha(JSON.stringify([f.s.originRef,f.s.teamId])));
  fs.mkdirSync(dir,{mode:0o700});
  for(const file of ['request.json','request.json.prepared.json'])
    fs.writeFileSync(path.join(dir,file),'{"sendNow":true}',{mode:0o600});
  assert.equal((await f.bind().prepare()).status,'hold');
  assert.equal((await f.raw()).tasks.length,0);
  assert.equal(fs.existsSync(path.join(dir,'worker.json')),false);
});
