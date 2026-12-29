import {test} from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import os from 'node:os';
import {spawnSync} from 'node:child_process';
import {Worker} from 'node:worker_threads';
import {runGrant} from '../src/task-grant.mjs';

const moduleUrl = new URL('../src/task-grant.mjs',import.meta.url).href;
const bind = threadId => ({threadId,hostId:'local',revision:1});
const make = n => ({teamId:n,revision:2,manager:bind(n+'m'),liaison:bind(n+'l'),
  workers:[bind(n+'w'),bind(n+'w2')]});
const a = make('one'), b = make('two'), ceo = bind('ceo');
const origin = {hostId:'local',threadId:'ceo',turnId:'turn',itemId:'msg',digest:'a'.repeat(64)};
const base = {origin,taskId:'t1'};
const grant = {...base,teams:[a,b],scopeDigest:'b'.repeat(64),expiresAt:'2099-01-01T00:00:00Z'};
const issue = edits => ({action:'issue',grant:{...grant,...edits}});
const check = (step,from,to,team=a) => ({...base,action:'check',scopeDigest:grant.scopeDigest,team,step,from,to});
const route = check('dispatch',a.manager,a.workers[0]);
const ledger = root => path.join(root,'.task-grant-v1/ledger.json');
function setup(t) {
  const root = fs.realpathSync(fs.mkdtempSync(path.join(os.tmpdir(),'grant-')));
  t.after(()=>fs.rmSync(root,{force:true,recursive:true}));
  return root;
}
function reject(root,...requests) {
  for (const request of requests) assert.throws(()=>runGrant(root,request));
}

test('all steps, immutable replay, process restart',t=>{
  const root = setup(t);
  assert.equal(runGrant(root,issue()).replay,false);
  const before = fs.statSync(ledger(root));
  for (const team of [a,b]) {
    const {manager:m,liaison:l,workers:[w,x]} = team;
    for (const args of [['handoff',ceo,m],['research',m,l],['dispatch',m,w],['rework',m,x],
      ['report',l,m],['report',w,m],['report',m,ceo]]) {
      assert.equal(runGrant(root,check(...args,team)).state,'active');
    }
  }
  assert.equal(runGrant(root,issue()).replay,true);
  const result = spawnSync(process.execPath,['--input-type=module','-e',
    'import {runGrant} from '+JSON.stringify(moduleUrl)+'; console.log(runGrant(process.argv[1],JSON.parse(process.argv[2])).ok)',
    root,JSON.stringify(route)],{encoding:'utf8'});
  assert.equal(result.stdout,'true\n');
  assert.equal(fs.statSync(ledger(root)).ino,before.ino);
});

test('same receipt cannot split or rebind, different receipt can coexist',t=>{
  const root = setup(t);
  runGrant(root,issue());
  reject(root,issue({taskId:'other'}),issue({taskId:'other',origin:{...origin,digest:'d'.repeat(64)}}),
    issue({origin:{...origin,itemId:'next'}}),issue({teams:[a,b,make('third')]}),
    issue({scopeDigest:'c'.repeat(64)}),issue({expiresAt:'2099-02-01T00:00:00Z'}));
  assert.equal(runGrant(root,issue({taskId:'other',origin:{...origin,itemId:'next'}})).replay,false);
  assert.ok(runGrant(root,route).ok);
});

test('cross-team, misrouting and drift',t=>{
  const root = setup(t);
  runGrant(root,issue());
  reject(root,check('dispatch',ceo,a.workers[0]),check('dispatch',a.manager,b.workers[0]),
    check('research',a.manager,a.manager),check('report',a.liaison,ceo),
    check('handoff',b.manager,a.manager),check('rework',a.liaison,a.workers[0]),
    {...route,step:'release'},{...route,scopeDigest:'c'.repeat(64)},
    {...route,team:{...a,revision:3}},{...route,team:{...a,workers:[a.workers[0]]}},
    {...route,from:{...a.manager,revision:2}},{...route,to:{...a.workers[0],revision:2}},
    {...route,origin:{...origin,turnId:'other'}},{...route,action:'status'});
});

test('direct local Manager has no CEO route or other teams',t=>{
  const root = setup(t), direct = {...origin,threadId:a.manager.threadId};
  reject(root,issue({origin:direct}),issue({origin:{...origin,threadId:a.liaison.threadId}}));
  runGrant(root,issue({origin:direct,teams:[a]}));
  assert.ok(runGrant(root,{...route,origin:direct}).ok);
  reject(root,{...check('report',a.manager,ceo),origin:direct});
});

test('terminal and expiry',t=>{
  for (const action of ['close','revoke']) {
    const root = setup(t);
    runGrant(root,issue());
    reject(root,{...base,action,origin:{...origin,itemId:'x'}});
    const end = runGrant(root,{...base,action});
    assert.ok(runGrant(root,{...base,action}).replay);
    assert.equal(runGrant(root,{...base,action:'status'}).state,end.state);
    reject(root,issue(),issue({taskId:'other'}),route,{...base,action:action==='close'?'revoke':'close'});
  }
  const root = setup(t);
  runGrant(root,issue());
  t.mock.method(Date,'now',()=>Date.parse(grant.expiresAt));
  assert.equal(runGrant(root,{...base,action:'status'}).state,'expired');
  reject(root,route,issue());
});

test('closed input, role and file boundaries',t=>{
  const root = setup(t);
  reject(root,issue({raw:'secret'}),issue({origin:{...origin,text:'secret'}}),
    issue({origin:{...origin,hostId:'remote'}}),issue({scopeDigest:'X'.repeat(64)}),
    issue({teams:[a,a]}),issue({teams:[a,{...b,manager:a.manager}]}),
    issue({teams:[{...a,revision:true}]}),issue({teams:[{...a,workers:[]}]}),
    issue({expiresAt:'2025-02-31T00:00:00Z'}),issue({expiresAt:'2000-01-01T00:00:00.000Z'}));
  fs.chmodSync(root,0o755);
  reject(root,issue());
  fs.chmodSync(root,0o700);
  runGrant(root,issue());
  const file = ledger(root);
  fs.chmodSync(file,0o644);
  reject(root,route);
  fs.chmodSync(file,0o600);
  fs.appendFileSync(file,' ');
  reject(root,route,issue());
  fs.unlinkSync(file);
  reject(root,issue());
  fs.symlinkSync('missing',file);
  reject(root,issue());
});

test('concurrent issue of different task ids for one receipt',async t=>{
  const root = setup(t);
  const jobs = Array.from({length:6},(_,i)=>new Promise((resolve,reject)=>{
    const worker = new Worker(new URL('data:text/javascript,'+encodeURIComponent(
      'import {workerData,parentPort} from "node:worker_threads"; import {runGrant} from '+
      JSON.stringify(moduleUrl)+'; try {parentPort.postMessage(runGrant(...workerData).taskId)} catch {parentPort.postMessage(null)}')),
      {workerData:[root,issue({taskId:"job"+i})]});
    worker.once('error',reject);
    worker.once('message',resolve);
  }));
  const winners = (await Promise.all(jobs)).filter(Boolean);
  assert.equal(winners.length,1);
  assert.ok(runGrant(root,{...route,taskId:winners[0]}).ok);
});
