import test from 'node:test';
import assert from 'node:assert/strict';
import {tmpdir} from 'node:os';
import fs from 'node:fs';
import path from 'node:path';
import {createHash} from 'node:crypto';
import {fingerprint} from '../src/manager-operations-contract.mjs';
import {openDelivery} from '../scripts/origin-delivery.mjs';

const hash=x=>createHash('sha256').update(x).digest('hex');
const iso=n=>new Date(n).toISOString();
const raw={isError:false,content:[{type:'text',text:'{"threadId":"w","turnId":"ok"}'}]};
function setup(t,kind='worker',edit=()=>{}){
  const root=fs.realpathSync(fs.mkdtempSync(path.join(tmpdir(),'delivery-')));
  t.after(()=>fs.rmSync(root,{recursive:true,force:true}));
  const now=Date.now(), file=path.join(root,kind+'.json');
  const origin={originThreadId:'o',originTurnId:'turn',originRef:'origin:'+hash('key'),
    teamId:'team',managerId:'m',expiresAt:iso(now+3600000)};
  const scope={...origin,liaisonId:'l',workerId:'w',workId:'work'};
  const taskId='task-'+fingerprint(['team','work','new-task']).slice(0,48);
  const attemptId='e04-'+hash('try');
  const prompt='  原文 🧭\r\n保持空白\n';
  const x=kind==='plan'?{teamId:'team',managerId:'m',workerId:'w',liaisonId:'l',workId:'work',prompt}:
    {version:1,...origin,workerId:'w',workId:'work',roundId:'r',taskId,attemptId,
      expiresAt:iso(now+600000),inputFingerprint:hash('input'),
      hostRequest:{tool:'mcp__codex_app__send_message_to_thread',arguments:{hostId:'local',threadId:'w',
        prompt:['[codex-team-runtime E04/v1]','Team: team','Round: r','Task: '+taskId,'Attempt: '+attemptId,'',prompt].join('\n')}}};
  edit(x);
  const proof={scope,managerId:'m',managerTurnId:'mt',actorThreadId:'o',actorTurnId:'turn',hostId:'local',
    managerFinal:['work',hash(JSON.stringify(x)),taskId,attemptId].join('\n'),approved:true,bindings:true,
    available:true,allowed:true,unattempted:true,online:true,fresh:true,expected:structuredClone(x)};
  const begin=()=>openDelivery(root,kind,origin,()=>proof);
  const claim=begin(),other=begin();
  // Files must be younger than the foreground activation.
  Atomics.wait(new Int32Array(new SharedArrayBuffer(4)),0,0,12);
  fs.writeFileSync(file,JSON.stringify(x),{mode:0o600});
  proof.managerCompletedAt=iso(Date.now());
  return {claim,begin,other,root,proof,x,file,prompt};
}
for(const kind of ['plan','worker'])test(kind+' exact bytes, replay and receipt',t=>{
  const {claim,other,x,file,prompt,root}=setup(t,kind);
  const a=claim(file);
  assert.deepEqual(a.arguments,kind==='worker'?x.hostRequest.arguments:{hostId:'local',threadId:'l',prompt});
  assert.throws(()=>claim(file));assert.throws(()=>other(file));
  const r=a.record(raw);
  assert.equal(r.status,kind==='worker'?'accepted':'unknown');
  const bytes=fs.readFileSync(r.path);
  assert.equal(hash(bytes),r.sha256);
  assert.deepEqual(JSON.parse(bytes).raw,raw);
  assert.equal(fs.statSync(r.path).mode&0o777,0o600);
  assert.throws(()=>a.record(raw));
  for(const name of fs.readdirSync(root).filter(k=>!k.endsWith('.json')))
    assert.ok(!fs.readFileSync(path.join(root,name),'utf8').includes('原文'));
});
test('host veto, wrong actor, manager, turn, binding, scope, answer and time',t=>{
  for(const change of [ ...['approved','bindings','available','allowed','unattempted','online','fresh'].map(k=>p=>p[k]=false),
    p=>p.actorThreadId='m',p=>p.actorTurnId='wrong',p=>p.managerId='other',p=>p.hostId='remote',
    p=>p.scope.workerId='l',p=>p.scope.originRef='origin:'+hash('other'),p=>p.managerFinal+=' work',
    p=>p.managerFinal='work',p=>p.expected.hostRequest.arguments.prompt='different',p=>p.managerCompletedAt=iso(1)]){
    const {claim,file,proof}=setup(t); change(proof);
    assert.throws(()=>claim(file));assert.throws(()=>claim(file));
  }
});
test('tampered requests rejected even with matching file digest',t=>{
  for(const change of [x=>x.hostRequest.arguments.model='other',x=>x.hostRequest.arguments.threadId='m',
    x=>x.hostRequest.arguments.prompt='rewrite',x=>x.hostRequest.tool='other',x=>x.expiresAt=iso(100),
    x=>x.expiresAt=iso(Date.now()+930000),x=>x.originThreadId='m',x=>x.version=true,x=>x.workId='different']){
    const {claim,file}=setup(t,'worker',change);
    assert.throws(()=>claim(file));
  }
});
test('old file, dirty JSON, link, broad mode and interrupted receipt',t=>{
  const {claim,begin,file,other,proof}=setup(t);
  const late=begin();proof.managerCompletedAt=iso(Date.now());
  assert.throws(()=>late(file));
  fs.chmodSync(file,0o644);assert.throws(()=>claim(file));
  fs.chmodSync(file,0o600);fs.appendFileSync(file,' ');assert.throws(()=>other(file));
  const b=setup(t);
  fs.linkSync(b.file,b.file+'.link');assert.throws(()=>b.claim(b.file));
  const c=setup(t);
  const a=c.claim(c.file);
  assert.throws(()=>a.record(undefined));assert.throws(()=>a.record(raw));assert.throws(()=>c.other(c.file));
});
test('policy denial never authorizes retry',t=>{
  const {claim,file,other}=setup(t);
  assert.equal(claim(file).record({isError:true,structuredContent:{code:'POLICY_DENIED'}}).status,'denied');
  assert.throws(()=>other(file));
});
test('same origin and team cannot switch work or overwrite a receipt',t=>{
  const {root,claim,file,proof,x,other}=setup(t,'plan');
  const action=claim(file);
  const intent=fs.readdirSync(root).find(s=>s.endsWith('.intent'));
  const receipt=path.join(root,intent.replace('.intent','.receipt.json'));
  fs.writeFileSync(receipt,'existing',{mode:0o600});
  assert.throws(()=>action.record(raw));
  assert.equal(fs.readFileSync(receipt,'utf8'),'existing');
  proof.scope.workId=x.workId='new-work';
  proof.expected=structuredClone(x);
  fs.writeFileSync(file,JSON.stringify(x));
  proof.managerFinal='new-work '+hash(JSON.stringify(x));
  assert.throws(()=>other(file));
  assert.equal(fs.readdirSync(root).filter(n=>n.endsWith('.intent')).length,1);
});
