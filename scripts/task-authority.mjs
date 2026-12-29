// Foreground only. No transport, environment, CLI or caller-selected readers.
import fs from 'node:fs';
import path from 'node:path';
import {isDeepStrictEqual as same} from 'node:util';
import {digest,originKey,verifyOrigin} from '../src/task-origin.mjs';
import {runGrant} from '../src/task-grant.mjs';
import {bindHandoff} from './task-handoff.mjs';

const stop=(status='hold')=>({ok:false,status,sendNow:false,askUser:false});
const requireFact=ok=>{if(!ok) throw Error('unverified');};
const id=x=>typeof x==='string' && /^[a-zA-Z0-9][a-zA-Z0-9_.:-]{0,255}$/.test(x);
const version=n=>Number.isSafeInteger(n)&&n>0;
const hash=s=>typeof s==='string' && /^[a-f0-9]{64}$/.test(s);
function fields(x,names){
  requireFact(x && Object.getPrototypeOf(x)===Object.prototype &&
    same(Reflect.ownKeys(x).sort(),names.split(' ').sort()));
}

// Input is a complete, host-attested turn, never a search result or transcript.
export function projectTurn(thread,origin,confirmation){
  requireFact(thread.hostId==='local' && thread.id===origin.threadId &&
    Array.isArray(thread.turns) && thread.turns.length===1 && !thread.truncated);
  const [turn]=thread.turns;
  requireFact(turn.id===origin.turnId && Array.isArray(turn.items) && !turn.truncated);
  const ids=confirmation===null?[origin.itemId]:
    [origin.itemId,confirmation.questionItemId,confirmation.answerItemId];
  const items=turn.items.filter(i=>ids.includes(i.id)).map(i=>{
    requireFact(!i.truncated);
    const {type,id}=i;
    if(type==='agentMessage') return {type,id,text:i.text};
    requireFact(type==='userMessage' && Array.isArray(i.content));
    return {type,id,content:i.content.map(b=>{
      requireFact(!b.truncated && (!Object.hasOwn(b,'text_elements') || same(b.text_elements,[]))
        && (!Object.hasOwn(b,'textElements') || same(b.textElements,[])));
      return {type:b.type,text:b.text};
    })};
  });
  requireFact(same(items.map(i=>i.id),ids));
  const view={thread:{hostId:thread.hostId,id:thread.id},turns:[{id:turn.id,items}]};
  verifyOrigin(view,origin,confirmation);
  return view;
}

function roster(a){
  const seen=new Set(), teams=new Set();
  function add(b){
    fields(b,'hostId threadId revision');
    requireFact(b.hostId==='local' && id(b.threadId) && version(b.revision) && !seen.has(b.threadId));
    seen.add(b.threadId);
  }
  requireFact(Array.isArray(a.teams) && a.teams.length);
  for(const t of a.teams){
    fields(t,'teamId revision manager liaison workers');
    requireFact(id(t.teamId) && !teams.has(t.teamId) && version(t.revision) &&
      Array.isArray(t.workers) && t.workers.length);
    teams.add(t.teamId);
    [t.manager,t.liaison,...t.workers].forEach(add);
  }
  if(a.role==='CEO') add(a.principal);
  else requireFact(a.role==='Manager' && same(a.teams[0].manager,a.principal));
  if(a.coordination){
    const c=a.coordination;
    fields(c,'ceo destinations');
    requireFact(a.role==='Manager' && a.teams.length===1 && a.confirmation!==null &&
      Array.isArray(a.confirmation.options) && Array.isArray(c.destinations) && c.destinations.length===2);
    add(c.ceo);
    for(const d of c.destinations){
      fields(d,'teamId revision manager');
      requireFact(id(d.teamId) && !teams.has(d.teamId) && version(d.revision));
      teams.add(d.teamId);add(d.manager);
    }
  }
}

// A cross-team receipt is evidence only. Compare the exact issued scope against
// the existing ledger, including the two original Managers and personal CEO.
// runGrant validates the entire ledger. Never issue on lookup or synthesize a role.
function evidence(root,a){
  const file=path.join(root,'.task-grant-v1','ledger.json');
  const dir=path.dirname(file);
  requireFact(fs.realpathSync.native(dir)===dir);
  const s=fs.lstatSync(dir);
  requireFact(s.isDirectory() && s.uid===process.getuid() && (s.mode&0o7777)===0o700);
  function read(){
    const fd=fs.openSync(file,fs.constants.O_RDONLY|fs.constants.O_NOFOLLOW|fs.constants.O_NONBLOCK);
    try{
      const stat=fs.fstatSync(fd);
      requireFact(stat.isFile() && stat.nlink===1 && stat.uid===process.getuid() &&
        (stat.mode&0o7777)===0o600 && stat.size<=8388608);
      return fs.readFileSync(fd);
    }finally{fs.closeSync(fd);}
  }
  const {origin,taskId,teams,expiresAt}=a;
  const before=read();
  const state=runGrant(root,{action:'status',taskId,origin});
  requireFact(state.state==='active' && before.equals(read()));
  const scopeDigest=digest(JSON.stringify(['handoff-v1',a.scopeDigest,a.role,
    a.principal.revision,a.actions,a.confirmation,expiresAt]));
  requireFact(JSON.parse(before).rows.some(r=>r.state==='active' &&
    same(r.grant,{origin,taskId,teams,expiresAt,scopeDigest})));
}

function delivery(d,actor,op,key){
  requireFact(same(d.actor,actor) && same(d.operation,op) && d.originRef===key &&
    d.complete===true && Array.isArray(d.attempts));
  // Complete history of this frozen operation, including uncertain attempts.
  if(d.attempts.length || ['denied','unknown','accepted'].includes(d.status)) return 'no-resend';
  requireFact(d.status==='not-attempted' && d.explicitUserPermission===true && d.hostAllowed===true);
  return 'not-attempted';
}

export function bindAuthority(root,{readApproval,readCurrent,readTurn,readHistory}){
  return async operation=>{
    try{
      const op=structuredClone(operation);
      const a=structuredClone(await readApproval());
      const key=originKey(a.origin);
      const gap=a.decision==='missing' && op.action==='issue';
      requireFact((gap || (a.decision==='approved' && hash(a.scopeDigest))) && a.taskId===op.taskId &&
        a.origin.threadId===a.principal.threadId && (a.confirmation===null ||
          Array.isArray(a.confirmation.options)));
      if(!gap) roster(a);
      const coord=a.coordination??null;
      const {hostId,threadId,turnId,itemId}=a.origin;
      const raw=await readTurn({hostId,threadId,turnId,itemId,includeOutputs:false});
      requireFact(raw.complete===true && raw.directUser===true);
      const view=projectTurn(raw.thread,a.origin,a.confirmation);
      const c=structuredClone(await readCurrent());
      if(gap){
        requireFact(c.originRef===key);
        return await bindHandoff(root,{readMandate:()=>a,readOrigin:()=>view,readContext:()=>c})(op);
      }
      requireFact(c.active===true && c.inScope===true && c.originRef===key &&
        c.scopeDigest===a.scopeDigest && same(c.operation,op) && same(c.teams,a.teams) &&
        same(c.principal,a.principal) && c.role===a.role && same(c.coordination??null,coord));
      if(coord) a.scopeDigest=digest(JSON.stringify(['coordination-v1',a.scopeDigest,coord]));
      let record;
      if(op.action==='check'){
        fields(op,'action taskId teamId step toThreadId workId workDigest');
        requireFact(id(op.workId) && hash(op.workDigest) && id(op.teamId) && id(op.toThreadId) &&
          Array.isArray(a.actions) && a.actions.includes(op.step) &&
          digest(c.frozenText)===op.workDigest && c.frozenText.trim());
        record=structuredClone(await readHistory());
        const status=delivery(record,c.actor,op,key);
        if(status!=='not-attempted') return stop(status);
        if(coord && op.step==='handoff'){
          const target=op.teamId===a.teams[0].teamId ? coord.ceo :
            coord.destinations.find(d=>d.teamId===op.teamId)?.manager;
          requireFact(same(c.actor,a.principal) && target?.threadId===op.toThreadId);
          evidence(root,a);
          return {...stop('coordination-evidence'),authorizationRef:'origin:'+key};
        }
      }
      return await bindHandoff(root,{readMandate:()=>a,readOrigin:()=>view,
        readContext:()=>c,readDelivery:()=>record})(op);
    }catch{return stop();}
  };
}

// Portable read-only part for a trusted foreground host. Pass only the native
// read capability. Cursor/coverage and authorship come from the host, not op.
export function nativeTurn(readThread,pin){
  const {hostId,threadId,turnId,itemId,questionItemId,answerItemId,cursor}=pin;
  const ids=questionItemId===undefined && answerItemId===undefined
    ? [itemId] : [itemId,questionItemId,answerItemId];
  const middle='itemCursor' in pin;
  return async locator=>{
    const check=x=>{if(!x)throw Error('unverified');};
    const valid=x=>typeof x==='string' && x.trim().length>0;
    const intact=x=>x && (x.truncated===undefined || x.truncated===false);
    check(!middle && !('itemCursor' in locator) && !('cursor' in locator) &&
      hostId==='local' && locator.hostId===hostId && locator.threadId===threadId &&
      locator.turnId===turnId && locator.itemId===itemId && locator.includeOutputs===false &&
      [threadId,turnId,...ids].every(valid) && new Set(ids).size===ids.length &&
      (cursor===undefined || valid(cursor)));
    const query={hostId,threadId,includeTurns:true,includeOutputs:false,turnLimit:1,
      itemLimit:100,maxOutputCharsPerItem:0};
    const cursors=new Set(), seen=new Set(), selected=[];
    let next=null;
    do {
      check(cursors.size<256);
      const q={...query};
      if(next!==null)q.itemCursor=next;
      else if(cursor!==undefined)q.cursor=cursor;
      const result=await readThread(q);
      check(!result.isError && intact(result));
      let data=result.structuredContent;
      if(!data){
        check(result.content?.length===1 && result.content[0].type==='text' && intact(result.content[0]));
        data=JSON.parse(result.content[0].text);
      }
      check(intact(data));
      let page;
      if(next===null){
        const th=data.thread;
        check(intact(th) && th.hostId===hostId && th.id===threadId &&
          !('nextItemCursor' in th) && !('nextItemCursor' in data) && !('items' in data) &&
          !('turns' in th && 'turns' in data));
        const turns=th.turns??data.turns;
        check(Array.isArray(turns) && turns.length===1 && turns[0].id===turnId);
        page=turns[0];
      }else{
        check(data.threadId===threadId && data.turnId===turnId &&
          !('thread' in data) && !('turns' in data) &&
          (!('hostId' in data) || data.hostId===hostId) &&
          (!('itemCursor' in data) || data.itemCursor===next));
        page=data;
      }
      check(intact(page) && Array.isArray(page.items) && page.items.length>0 &&
        page.items.length<=100 && Object.hasOwn(page,'nextItemCursor'));
      const matches=[];
      for(const item of page.items){
        check(intact(item) && valid(item.id) && !seen.has(item.id));
        seen.add(item.id);
        if(ids.includes(item.id)){
          if(item.type==='userMessage')check(Array.isArray(item.content) && item.content.every(intact));
          matches.push(item);
        }
      }
      selected.unshift(...matches);
      next=page.nextItemCursor;
      if(next!==null){
        check(valid(next) && !cursors.has(next));
        cursors.add(next);
      }
    }while(next!==null);
    check(selected.length===ids.length && selected.every((i,n)=>i.id===ids[n]));
    return {hostId,id:threadId,turns:[{id:turnId,items:selected}]};
  };
}
