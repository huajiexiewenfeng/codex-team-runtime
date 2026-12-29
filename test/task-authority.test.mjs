import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import {bindAuthority} from '../scripts/task-authority.mjs';
import {digest,originKey} from '../src/task-origin.mjs';

const b=threadId=>({hostId:'local',threadId,revision:1});
const team=teamId=>({teamId,revision:1,manager:b(teamId+'m'),liaison:b(teamId+'l'),workers:[b(teamId+'w')]});
const [r,p,v]=['runtime','paper','movie'].map(team), ceo=b('ceo');
const dest=({teamId,revision,manager})=>({teamId,revision,manager});
function fixture(t,role='Manager'){
  const root=fs.realpathSync(fs.mkdtempSync(path.join(os.tmpdir(),'authority-')));
  t.after(()=>fs.rmSync(root,{recursive:true,force:true}));
  const principal=role==='Manager'?r.manager:ceo;
  const text='请协调指定的两队核对实验。';
  const origin={hostId:'local',threadId:principal.threadId,turnId:'turn',itemId:'user',digest:digest(text)};
  const question='确定协调范围？',options=['确认','否'],answer=options[0];
  const confirmation={questionItemId:'call_q',answerItemId:'reply',question,options,answer};
  const user=(id,text)=>({type:'userMessage',id,content:[{type:'text',text,text_elements:[]}]});
  const items=[user('user',text)];
  const reply={questionItemId:JSON.stringify(['request_user_input_async','call_q',0]),question,answer};
  if(role==='Manager') items.push({id:'call_q',type:'agentMessage',text:question+'\n- 确认\n- 否'},
    user('reply','<send_user_message_question_reply>'+JSON.stringify([reply])+'</send_user_message_question_reply>'));
  const raw={directUser:true,complete:true,thread:{hostId:'local',id:principal.threadId,turns:[{id:'turn',items}]}};
  const a={decision:'approved',taskId:'job',principal,role,origin,scopeDigest:digest('scope'),
    teams:role==='Manager'?[r]:[p,v],actions:['handoff','research','dispatch','report','rework'],
    expiresAt:new Date(Date.now()+90000).toISOString(),confirmation:role==='Manager'?confirmation:null,
    coordination:role==='Manager'?{ceo,destinations:[dest(p),dest(v)]}:null};
  const c=structuredClone({principal,role,actor:principal,active:true,inScope:true,teams:a.teams,
    coordination:a.coordination,originRef:originKey(origin),scopeDigest:a.scopeDigest,frozenText:'核对'});
  const d={complete:true,attempts:[],originRef:c.originRef,explicitUserPermission:true,hostAllowed:true,status:'not-attempted'};
  const run=async(action='issue',group=p,to=group.manager,step='handoff',actor=principal)=>{
    const op={action,taskId:a.taskId};
    if(action==='check') Object.assign(op,{teamId:group.teamId,step,toThreadId:to.threadId,
      workId:group.teamId+'-'+step,workDigest:digest('核对')});
    for(const obj of [c,d])Object.assign(obj,structuredClone({actor,operation:op}));
    const res=await bindAuthority(root,{readApproval:()=>a,readCurrent:()=>c,readHistory:()=>d,
      readTurn:loc=>{assert.equal(loc.includeOutputs,false);return raw;}})(op);
    assert.equal(res.sendNow,false);assert.equal(res.askUser,false);
    return res;
  };
  return {run,a,c,d,raw,items,ledger:path.join(root,'.task-grant-v1','ledger.json')};
}
test('Runtime retains its actual identity and one local grant, foreign evidence never grants reuse',async t=>{
  const {run,c,ledger}=fixture(t);
  assert.equal((await run('check')).status,'hold');
  assert.equal((await run()).status,'issue');
  assert.equal((await run()).status,'issue');
  for(const [team,to] of [[p,p.manager],[v,v.manager],[r,ceo]]){
    const res=await run('check',team,to);
    assert.equal(res.status,'coordination-evidence');assert.equal(res.ok,false);
    assert.equal(res.authorizationRef,'origin:'+c.originRef);
  }
  const bytes=fs.readFileSync(ledger,'utf8');
  assert.ok(!bytes.includes('实验')&&!bytes.includes('确认'));
  const rows=JSON.parse(bytes).rows;
  assert.equal(rows.length,1);assert.deepEqual(rows[0].grant.teams,[r]);
  assert.equal(rows[0].grant.origin.threadId,r.manager.threadId);
  assert.equal((await run('check',r,r.liaison,'research')).status,'reuse');
  for(const args of [[p,v.manager],[p,p.liaison],[p,p.workers[0],'dispatch'],[v,v.liaison,'research'],[p,p.workers[0],'dispatch',p.manager],[p,p.manager,'handoff',ceo]])
    assert.equal((await run('check',...args)).authorizationRef,undefined);
  assert.equal((await run('revoke')).state,'revoked');
  assert.equal((await run('check')).authorizationRef,undefined);
  assert.equal((await run()).ok,false);
});
test('CEO original request uses existing routes only',async t=>{
  const {run,c}=fixture(t,'CEO');
  assert.equal((await run()).status,'issue');
  for(const team of [p,v]){
    for(const args of [[team,team.manager],[team,team.liaison,'research',team.manager],
      [team,team.workers[0],'dispatch',team.manager],[team,ceo,'report',team.manager]]){
      const res=await run('check',...args);
      assert.equal(res.status,'reuse');assert.equal(res.authorizationRef,'origin:'+c.originRef);
    }
    assert.equal((await run('check',team,team.workers[0],'dispatch')).ok,false);
  }
  assert.equal((await run('close')).state,'closed');
  assert.equal((await run('check')).ok,false);
});
test('host permission and original history fail closed for both routes',async t=>{
  for(const role of ['CEO','Manager']){
    const {run,d}=fixture(t,role);await run();
    for(const patch of [{explicitUserPermission:false},{hostAllowed:false},{complete:false},
      {originRef:digest('other')},{attempts:[{}]},{status:'accepted'},{status:'unknown'},{status:'denied'}]){
      const saved={...d};Object.assign(d,patch);
      assert.equal((await run('check')).authorizationRef,undefined);
      Object.assign(d,saved);
    }
  }
});
test('drift, ambiguous origin, negative reply and substituted approvals fail closed',async t=>{
  for(const mutate of [
    f=>f.raw.complete=false,f=>f.raw.directUser=false,f=>f.items.reverse(),
    f=>f.items.push(f.items[0]),f=>f.items[1].truncated=true,
    f=>f.items[2].content[0].text=f.items[2].content[0].text.replace('确认','否'),
    f=>f.c.active=false,f=>f.c.inScope=false,f=>f.c.frozenText='changed',
    f=>f.c.coordination.destinations[0].revision++,f=>f.c.teams[0].revision++,
    f=>{f.c.coordination.ceo.revision++;f.a.coordination.ceo.revision++;},
    f=>{f.c.scopeDigest=f.a.scopeDigest=digest('other');},
    f=>f.a.expiresAt='2000-01-01T00:00:00Z',
    f=>fs.appendFileSync(f.ledger,' ')]){
    const f=fixture(t);assert.equal((await f.run()).ok,true);
    mutate(f);assert.equal((await f.run('check')).authorizationRef,undefined);
  }
});

import {nativeTurn,projectTurn} from '../scripts/task-authority.mjs';
test('fixed native read filters unrelated items and rejects unproven pages',async t=>{
  const {a,raw,items}=fixture(t);
  const {hostId,threadId,turnId,itemId}=a.origin;
  const loc={hostId,threadId,turnId,itemId,includeOutputs:false};
  const pin={...loc,questionItemId:'call_q',answerItemId:'reply'};
  const data={thread:raw.thread};raw.thread.turns[0].nextItemCursor=null;
  items.splice(1,0,{id:'other',type:'agentMessage',text:'unrelated'});
  let calls=0;
  const read=nativeTurn(async q=>{
    calls++;
    assert.deepEqual(q,{hostId,threadId,includeOutputs:false,includeTurns:true,
      turnLimit:1,itemLimit:100,maxOutputCharsPerItem:0});
    return {content:[{type:'text',text:JSON.stringify(data)}]};
  },pin);
  await assert.rejects(read({...loc,threadId:'wrong'}));assert.equal(calls,0);
  const projected=await read(loc);
  assert.equal(projectTurn(projected,a.origin,a.confirmation).turns[0].items.length,3);
  assert.ok(!JSON.stringify(projected).includes('unrelated'));
  data.nextItemCursor='partial';await assert.rejects(read(loc));
  delete data.nextItemCursor;items.push(items[0]);await assert.rejects(read(loc));
});
test('missing scope stays at origin and handled gap is not repeated',async t=>{
  const {a,c,run,ledger}=fixture(t);
  a.decision='missing';a.missing=['scope'];c.handledKeys=[];
  assert.equal((await run()).status,'gap');
  c.handledKeys=[c.originRef];assert.equal((await run()).status,'hold');
  assert.equal(fs.existsSync(ledger),false);
});

function pages(t){
  const {a,items}=fixture(t);
  const {hostId,threadId,turnId,itemId}=a.origin;
  const loc={hostId,threadId,turnId,itemId,includeOutputs:false};
  const pin={...loc,questionItemId:'call_q',answerItemId:'reply',cursor:'pinned-turn'};
  const chain=[
    {thread:{hostId,id:threadId},turns:[{id:turnId,items:[items[2]],nextItemCursor:'opaque+/='}]},
    {threadId,turnId,items:[items[1]],nextItemCursor:'earliest'},
    {threadId,turnId,items:[items[0]],nextItemCursor:null}
  ];
  const calls=[];
  const tool=async q=>{
    calls.push(q);
    return {structuredContent:chain[calls.length-1]};
  };
  return {a,loc,pin,chain,calls,tool};
}
test('standalone nativeTurn follows three pages in reverse page order, forward item order',async t=>{
  const {a,loc,pin,chain,calls,tool}=pages(t);
  const standalone=Function('return ('+nativeTurn.toString()+')')();
  for(const early of [false,true]){
    if(early){
      chain[2].items.push(chain[1].items[0],chain[0].turns[0].items[0]);
      chain[1].items=[{id:'middle'}];chain[0].turns[0].items=[{id:'latest'}];
    }
    calls.length=0;
    const view=await standalone(tool,pin)(loc);
    assert.equal(projectTurn(view,a.origin,a.confirmation).turns[0].items.length,3);
    assert.deepEqual(view.turns[0].items.map(x=>x.id),['user','call_q','reply']);
    const base={hostId:'local',threadId:loc.threadId,includeTurns:true,includeOutputs:false,
      turnLimit:1,itemLimit:100,maxOutputCharsPerItem:0};
    assert.deepEqual(calls,[{...base,cursor:pin.cursor},{...base,itemCursor:'opaque+/='},
      {...base,itemCursor:'earliest'}]);
  }
});
test('no unanchored item cursor, even for a valid last page',async t=>{
  const {tool,pin,loc,calls}=pages(t);
  await assert.rejects(nativeTurn(tool,{...pin,itemCursor:'earliest'})(loc));
  await assert.rejects(nativeTurn(tool,pin)({...loc,itemCursor:'earliest'}));
  assert.equal(calls.length,0);
});
test('page gaps, duplicate ids, partials, cycles, switched threads and order fail closed',async t=>{
  const {tool,pin,loc,chain,calls}=pages(t);
  const original=structuredClone(chain);
  for(const mutate of [
    x=>x[0].thread.hostId='remote',x=>x[0].turns[0].id='other',
    x=>x[1].threadId='other',x=>x[2].turnId='other',x=>x[1].itemCursor='wrong',
    x=>x[1].nextItemCursor='opaque+/=',x=>x[2].nextItemCursor='opaque+/=',
    x=>x[1].items=[],x=>x[1].nextItemCursor=null,x=>delete x[2].nextItemCursor,
    x=>x[2].nextItemCursor=false,x=>x[1].nextItemCursor='',x=>x.pop(),
    x=>x[1].items.push(x[0].turns[0].items[0]),x=>x[1].truncated=true,
    x=>x[2].items[0].content[0].truncated=true,
    x=>[x[1].items,x[2].items]=[x[2].items,x[1].items],
    x=>{x[0].turns[0].items.unshift(...x[2].items,...x[1].items);x[1].items=[{id:'extra'}];}
  ]){
    chain.splice(0,chain.length,...structuredClone(original));calls.length=0;
    mutate(chain);await assert.rejects(nativeTurn(tool,pin)(loc));assert.ok(calls.length<=4);
  }
});
