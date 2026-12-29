// Trusted imports only. The public closure accepts no input, only checks an
// existing grant, and never creates an intent, authorizes a send or retries.
import {isDeepStrictEqual as same} from 'node:util';
import {digest,originKey} from '../src/task-origin.mjs';
import {bindAuthority,nativeTurn} from './task-authority.mjs';
import {foregroundOnce} from './task-foreground-functions-exec.js';

const hold=()=>({ok:false,status:'hold',askUser:false,sendNow:false});
function need(ok){if(!ok)throw Error('unverified');}
function one(rows,match){
  const matches=rows.filter(match);
  need(matches.length===1);
  return matches[0];
}

// Compare the frozen roster to the current Registry, without importing new
// members into the grant or treating personal support as registered Workers.
function verifyBindings(policy,live){
  const {approval:a,registryId,leaders}=policy;
  const {registry,office,actor}=live;
  need(typeof registryId==='string' && registryId && registry.registryId===registryId);
  const targets=[...a.teams,...(a.coordination?.destinations??[])];
  need(leaders.length===targets.length);
  for(const t of targets){
    const row=one(registry.teams,x=>x.id===t.teamId);
    const leader=one(leaders,x=>x.teamId===t.teamId).memberId;
    need(typeof leader==='string' && leader && row.leaderMemberId===leader && row.revision===t.revision);
    function member(b,role){
      const m=one(row.members,x=>x.binding?.threadId===b.threadId);
      need(m.lifecycle==='active' && m.onboarding?.confirmedReceipt && m.role===role &&
        same(m.binding,b) && one(row.members,x=>x.id===m.id)===m);
      return m;
    }
    need(member(t.manager,'Manager').id===leader);
    if(a.teams.includes(t)){
      member(t.liaison,'Liaison');
      for(const w of t.workers)member(w,'Worker');
    }
  }
  const ceo=a.role==='CEO'?a.principal:a.coordination?.ceo;
  if(ceo){
    need(same(office.ceo,ceo));
    if(a.coordination)need(same(office.manager,a.principal));
  }
  need(same(actor,a.principal) || a.teams.some(t=>same(actor,t.manager)));
}

function freezeOperation(live){
  const w=live.work;
  need(same(w.from,live.actor) && w.to.hostId==='local' && w.text.trim());
  return {action:'check',taskId:w.taskId,teamId:w.teamId,step:w.step,
    toThreadId:w.to.threadId,workId:w.workId,workDigest:digest(w.text)};
}

// The host supplies independent trusted reads, never an incoming operation.
// readProjection, if present, is a private in-memory bridge from foregroundOnce.
export function bindForeground(root,{readPolicy,readThread,readProjection,readLive,readDelivery}){
  return async (...args)=>{
    if(args.length)return hold();
    try{
      const policy=structuredClone(await readPolicy());
      const {approval:a,digests,cursor}=policy;
      const {hostId,threadId,turnId,itemId}=a.origin;
      const ref=originKey(a.origin);
      need(a.decision==='approved' && digests[0]===a.origin.digest);
      const pin={hostId,threadId,turnId,itemId,cursor};
      if(a.confirmation!==null){
        pin.questionItemId=a.confirmation.questionItemId;
        pin.answerItemId=a.confirmation.answerItemId;
      }
      async function consume(view){
        const thread=structuredClone(view);
        const items=thread.turns[0].items;
        need(items.length===(a.confirmation===null?1:3));
        if(a.confirmation!==null)need(items[1].phase==='final_answer');
        need(same(digests,items.map(i=>digest(i.type==='agentMessage'?i.text:i.content[0].text))));
        const live=structuredClone(await readLive());
        need(live.complete===true && live.directUser===true && live.active===true &&
          live.inScope===true && live.originRef===ref && digest(live.scopeText)===a.scopeDigest);
        verifyBindings(policy,live);
        const op=freezeOperation(live);
        const {actor,work}=live;
        const targets=[a.principal,...a.teams.flatMap(t=>[t.manager,t.liaison,...t.workers])];
        if(a.coordination)targets.push(a.coordination.ceo,...a.coordination.destinations.map(t=>t.manager));
        need(targets.some(b=>same(b,work.to)));
        return await bindAuthority(root,{
          readApproval:()=>a,
          readTurn:()=>({thread,complete:live.complete,directUser:live.directUser}),
          readCurrent:()=>({active:live.active,inScope:live.inScope,originRef:live.originRef,
            scopeDigest:digest(live.scopeText),operation:op,actor,frozenText:work.text,
            role:a.role,principal:a.principal,teams:a.teams,coordination:a.coordination}),
          readHistory:async()=>{
            const d=structuredClone(await readDelivery());
            need(d.hostAllowed===true && d.explicitUserPermission===true &&
              same(d.to,work.to) && same(d.actor,actor) && d.originRef===ref &&
              same(d.operation,op) && d.complete===true && Array.isArray(d.attempts));
            return d;
          }
        })(op);
      }
      if(readProjection!==undefined){
        need(readThread===undefined);
        return await consume(await readProjection());
      }
      return await foregroundOnce(nativeTurn,readThread,pin,consume)();
    }catch{return hold();}
  };
}

// Private receiving end of an authenticated one-use host memory channel.
// Do not export this closure to callers, CLI or message handlers.
export function bindProjectionSink(root,{readPolicy,readLive,readDelivery}){
  let used=false;
  return async view=>{
    if(used)return hold();
    used=true;
    try{
      const snapshot=structuredClone(view);
      return await bindForeground(root,{readPolicy,readLive,readDelivery,readProjection:()=>snapshot})();
    }catch{return hold();}
  };
}
