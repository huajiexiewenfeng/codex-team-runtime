import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import os from 'node:os';
import {digest,originKey} from '../src/task-origin.mjs';
import {bindAuthority,nativeTurn} from '../scripts/task-authority.mjs';
import {bindForeground,bindProjectionSink} from '../scripts/task-foreground.mjs';
import {foregroundOnce} from '../scripts/task-foreground-functions-exec.js';

const b=threadId=>({hostId:'local',threadId,revision:1});
const team=teamId=>({teamId,revision:2,manager:b(teamId+'M'),liaison:b(teamId+'L'),workers:[b(teamId+'W')]});
const registered=(binding,role)=>({binding,id:binding.threadId,role,lifecycle:'active',
  onboarding:{confirmedReceipt:'synthetic'}});
async function setup(t,role='Manager'){
  const root=fs.realpathSync(fs.mkdtempSync(path.join(os.tmpdir(),'fg-')));
  t.after(()=>fs.rmSync(root,{recursive:true,force:true}));
  const [r,p,v]=['source','news','film'].map(team);
  const ceo=b('office'),manager=role==='Manager',principal=manager?r.manager:ceo;
  const teams=manager?[r]:[p,v];
  const coordination=manager?{ceo,destinations:[p,v].map(({teamId,revision,manager})=>({teamId,revision,manager}))}:null;
  const text='核实两组实验。',scopeText='仅核实实验',taskId='experiment';
  const origin={hostId:'local',threadId:principal.threadId,turnId:'turn',itemId:'req',digest:digest(text)};
  const user=(id,text)=>({type:'userMessage',id,content:[{type:'text',text}]});
  const question='按原计划？',answer='同意',options=[answer,'否'];
  const confirmation=manager?{questionItemId:'call_q',answerItemId:'answer',question,options,answer}:null;
  const items=[user('req',text)];
  if(manager)items.push({type:'agentMessage',id:'call_q',phase:'final_answer',text:question+'\n- 同意\n- 否'},
    user('answer','<send_user_message_question_reply>'+JSON.stringify([{question,answer,
      questionItemId:JSON.stringify(['request_user_input_async','call_q',0])}])+'</send_user_message_question_reply>'));
  const thread={id:principal.threadId,hostId:'local',turns:[{id:'turn',items}]};
  const approval={taskId,decision:'approved',role,principal,teams,coordination,origin,
    confirmation,actions:['handoff','research','dispatch','report'],scopeDigest:digest(scopeText),
    expiresAt:new Date(Date.now()+120000).toISOString()};
  const issue={action:'issue',taskId},originRef=originKey(origin);
  const context={actor:principal,active:true,inScope:true,role,principal,teams,coordination,
    originRef,scopeDigest:approval.scopeDigest,operation:issue};
  const lifecycle=action=>bindAuthority(root,{readApproval:()=>approval,readTurn:()=>({thread,complete:true,directUser:true}),
    readCurrent:()=>({...context,operation:{action,taskId}})})({action,taskId});
  assert.equal((await lifecycle('issue')).state,'active');
  const registry={registryId:'reg',teams:[r,p,v].map(x=>({id:x.teamId,revision:x.revision,
    leaderMemberId:x.manager.threadId,members:[registered(x.manager,'Manager'),registered(x.liaison,'Liaison'),
      registered(x.workers[0],'Worker')]}))};
  const policy={approval,registryId:'reg',leaders:(manager?[r,p,v]:[p,v]).map(x=>({teamId:x.teamId,memberId:x.manager.threadId})),
    digests:items.map(i=>digest(i.text??i.content[0].text))};
  const live=structuredClone({registry,office:{ceo,manager:r.manager},originRef,scopeText,
    active:true,directUser:true,complete:true,inScope:true});
  const history={complete:true,attempts:[],hostAllowed:true,explicitUserPermission:true,originRef,status:'not-attempted'};
  function step(actor,group,to,step){
    live.actor=structuredClone(actor);
    live.work=structuredClone({from:actor,to,taskId,teamId:group.teamId,step,workId:'job',text:'冻结动作'});
    Object.assign(history,structuredClone({actor,to,operation:{action:'check',taskId,teamId:group.teamId,step,
      toThreadId:to.threadId,workId:'job',workDigest:digest('冻结动作')}}));
  }
  step(principal,p,p.manager,'handoff');
  const calls=[];
  const deps={readPolicy:()=>policy,readLive:()=>live,readDelivery:()=>history,readThread:q=>{
    calls.push(q);
    const n=q.itemCursor===undefined?items.length-1:Number(q.itemCursor);
    const page={items:[items[n]],nextItemCursor:n?String(n-1):null};
    return {structuredContent:n===items.length-1?{thread:{id:principal.threadId,hostId:'local'},turns:[{id:'turn',...page}]}:
      {threadId:principal.threadId,turnId:'turn',...page}};
  }};
  return {r,p,v,ceo,root,policy,live,history,step,items,calls,deps,lifecycle,
    check:bindForeground(root,deps),ledger:()=>fs.readFileSync(path.join(root,'.task-grant-v1/ledger.json'))};
}

test('same Runtime origin, three native pages per action, no foreign execution or ledger changes',async t=>{
  const f=await setup(t),before=f.ledger();
  for(const [group,to] of [[f.r,f.ceo],[f.p,f.p.manager],[f.v,f.v.manager]]){
    f.step(f.r.manager,group,to,'handoff');
    assert.deepEqual(await f.check(),{ok:false,status:'coordination-evidence',sendNow:false,askUser:false,
      authorizationRef:'origin:'+f.live.originRef});
  }
  assert.equal(f.calls.length,9);
  assert.ok(f.calls.every(q=>q.includeOutputs===false && q.maxOutputCharsPerItem===0));
  f.step(f.r.manager,f.p,f.p.workers[0],'dispatch');
  assert.equal((await f.check()).authorizationRef,undefined);
  f.step(f.r.manager,f.r,f.r.liaison,'research');
  assert.equal((await f.check()).status,'reuse');
  assert.deepEqual(before,f.ledger());
});
test('CEO and actual business Manager reuse only existing grants',async t=>{
  const f=await setup(t,'CEO');
  assert.equal((await f.check()).status,'reuse');
  f.step(f.p.manager,f.p,f.p.workers[0],'dispatch');
  assert.equal((await f.check()).status,'reuse');
  f.step(f.ceo,f.p,f.p.workers[0],'dispatch');
  assert.equal((await f.check()).authorizationRef,undefined);
  await f.lifecycle('revoke');
  f.step(f.ceo,f.p,f.p.manager,'handoff');
  assert.equal((await f.check()).authorizationRef,undefined);
});
test('permission and history never permit a retry, no caller-supplied evidence',async t=>{
  const f=await setup(t);
  assert.equal((await f.check({hostAllowed:true})).status,'hold');assert.equal(f.calls.length,0);
  for(const patch of [{hostAllowed:false},{explicitUserPermission:false},{complete:false},{originRef:'other'},
    {actor:f.ceo},{operation:{}},{to:f.ceo}]){
    const saved={...f.history};Object.assign(f.history,patch);
    assert.equal((await f.check()).status,'hold');Object.assign(f.history,saved);
  }
  for(const patch of [{status:'accepted'},{status:'unknown'},{status:'denied'},{attempts:['pending']}]){
    const saved={...f.history};Object.assign(f.history,patch);
    assert.equal((await f.check()).status,'no-resend');Object.assign(f.history,saved);
  }
});
test('live drift, incomplete evidence, substituted step and wrong original rejected',async t=>{
  const f=await setup(t);
  for(const change of [l=>l.active=false,l=>l.directUser=false,l=>l.complete=false,l=>l.inScope=false,
    l=>l.work.text='改写',l=>l.scopeText='改写',l=>l.work.to.revision++,l=>l.actor.revision++,
    l=>l.registry.teams[0].members[1].role='Worker',l=>l.registry.teams[1].revision++,
    l=>l.registry.teams[0].members[0].onboarding=null,l=>l.registry.teams.push(l.registry.teams[1]),
    l=>l.office.ceo.revision++,l=>l.registry.registryId='new']){
    const next=structuredClone(f.live);change(next);
    assert.equal((await bindForeground(f.root,{...f.deps,readLive:()=>next})()).status,'hold');
  }
  f.items[1].phase='commentary';assert.equal((await f.check()).status,'hold');
  f.items[1].phase='final_answer';f.items[2].content[0].text='secret';
  assert.equal((await f.check()).status,'hold');
});
test('standalone foreground template passes only selected items once in memory',async t=>{
  const f=await setup(t);
  const standalone=Function('return ('+foregroundOnce.toString()+')')();
  const pin={...f.policy.approval.origin,questionItemId:'call_q',answerItemId:'answer'};
  const sink=bindProjectionSink(f.root,f.deps);
  const bridge=standalone(nativeTurn,f.deps.readThread,pin,sink);
  const result=await bridge();
  assert.equal((await sink({})).status,'hold');
  assert.equal(result.status,'coordination-evidence');
  assert.equal((await bridge()).status,'hold');assert.equal(f.calls.length,3);
  assert.equal((await standalone(nativeTurn,f.deps.readThread,pin,undefined)()).status,'hold');
  assert.equal(f.calls.length,3);
  const error=await standalone(nativeTurn,f.deps.readThread,pin,()=>{throw Error('secret');})();
  assert.equal(error.status,'hold');assert.ok(!JSON.stringify(error).includes('secret'));
});
test('private receiver consumes malformed evidence once, missing and mixed readers fail closed',async t=>{
  const f=await setup(t);
  const sink=bindProjectionSink(f.root,f.deps);
  const pin={...f.policy.approval.origin,questionItemId:'call_q',answerItemId:'answer'};
  const view=await nativeTurn(f.deps.readThread,pin)({...pin,includeOutputs:false});
  assert.equal((await sink({})).status,'hold');
  assert.equal((await sink(view)).status,'hold');
  assert.equal((await bindForeground(f.root,{...f.deps,readProjection:()=>view})()).status,'hold');
  assert.equal((await bindForeground(f.root,{...f.deps,readDelivery:undefined})()).status,'hold');
});
