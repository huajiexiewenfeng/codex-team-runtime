// Opt-in foreground adapter. The host binds the four readers to the original
// mandate, its live Registry view and the current native action. No transport.
import {isDeepStrictEqual as same} from 'node:util';
import {digest, originKey, bindReader, verifyOrigin, mergeGaps} from '../src/task-origin.mjs';
import {taskGrant} from './task-grant.mjs';

const hold = (status='hold') => ({ok:false, status, askUser:false, sendNow:false});
const fields = (x,names) => x && Object.getPrototypeOf(x)===Object.prototype &&
  Reflect.ownKeys(x).length===names.length && names.every(n=>Object.hasOwn(x,n));
const hash = x => typeof x==='string' && /^[a-f0-9]{64}$/.test(x);
const steps = new Set(['handoff','research','dispatch','rework','report']);

// Only the operation may come from the caller. The other inputs are host
// dependencies, never files or fields taken from the incoming delegation.
export function bindHandoff(root, {readMandate, readContext, readOrigin, readDelivery}) {
  return async function preflight(operation) {
    try {
      const op=structuredClone(operation);
      const checking=op.action==='check';
      if (!same(op,operation) || !fields(op, checking
        ? ['action','taskId','teamId','step','toThreadId','workId','workDigest']
        : ['action','taskId']) ||
          !['issue','check','close','revoke','status'].includes(op.action)) return hold('denied');
      // Do not use the incoming task number to select another source.
      const a=structuredClone(await readMandate());
      if (!['approved','missing'].includes(a?.decision)) return hold(a?.decision==='denied'?'denied':'hold');
      const {taskId,origin,principal,role,teams,expiresAt,confirmation,actions}=a;
      if (taskId!==op.taskId ||
          !fields(principal,['hostId','threadId','revision']) || principal.hostId!=='local' ||
          principal.threadId!==origin.threadId || !Number.isSafeInteger(principal.revision) ||
          principal.revision<1 || !['CEO','Manager'].includes(role) ||
          !(confirmation===null || Array.isArray(confirmation?.options))) return hold('denied');
      const originRef=originKey(origin);
      const ctx=structuredClone(await readContext());
      if (ctx?.active!==true) return hold();
      if (!same(ctx.operation,op) || !same(ctx.principal,principal) || ctx.role!==role) return hold('denied');
      // Only the originating desk may surface a genuine gap, once by the
      // key carried in its own records. No write, prompt or alternate route.
      if (a.decision==='missing') {
        if (op.action!=='issue' || !same(ctx.actor,principal) ||
            !Array.isArray(a.missing) || !a.missing.length || !Array.isArray(ctx.handledKeys)) return hold();
        const {hostId,threadId,turnId,itemId}=origin;
        const view=await bindReader(origin,readOrigin)({hostId,threadId,turnId,itemId});
        verifyOrigin(view,origin,confirmation);
        const gap={...hold('gap'),key:originRef,missing:a.missing};
        const [pending]=mergeGaps([gap],ctx.handledKeys);
        return pending ? {...gap,missing:pending.missing} : hold();
      }
      if (!hash(a.scopeDigest) || !Array.isArray(actions) || !actions.length ||
          !actions.every(s=>steps.has(s)) || new Set(actions).size!==actions.length) return hold('denied');
      if (checking && (!actions.includes(op.step) || !hash(op.workDigest) ||
          typeof op.workId!=='string' || !/^[a-zA-Z0-9][a-zA-Z0-9_.:-]{0,255}$/.test(op.workId))) return hold('denied');
      // Pin the originator revision and confirmed question as well as the
      // original intent. Only this digest reaches the process ledger.
      const scopeDigest=digest(JSON.stringify(['handoff-v1',a.scopeDigest,role,
        principal.revision,actions,confirmation,expiresAt]));
      if (ctx.inScope!==true || !same(ctx.teams,teams) ||
          (role==='Manager' && (teams.length!==1 || !same(teams[0].manager,principal)))) return hold('denied');
      const byId=id=>[principal,...teams.flatMap(t=>[t.manager,t.liaison,...t.workers])]
        .find(b=>b.threadId===id);
      let request;
      if (checking) {
        const team=teams.find(t=>t.teamId===op.teamId);
        const to=byId(op.toThreadId);
        if (!team || !to || !same(ctx.actor,byId(ctx.actor.threadId))) return hold('denied');
        request={action:'check',taskId,scopeDigest,origin,team,step:op.step,from:ctx.actor,to};
      } else {
        if (!same(ctx.actor,principal)) return hold('denied');
        request=op.action==='issue'
          ? {action:'issue',grant:{taskId,scopeDigest,origin,teams,expiresAt}}
          : {action:op.action,taskId,origin};
      }
      const result=await taskGrant(root,request,{
        review:()=>({decision:'approved',role,request:structuredClone(request),confirmation}),
        readThread:bindReader(origin,readOrigin),
        delivery:async()=>{
          const d=structuredClone(await readDelivery());
          if (!same(d?.operation,op) || !same(d.actor,ctx.actor) || d.originRef!==originRef) return 'hold';
          if (['accepted','denied','unknown'].includes(d.status)) return d.status;
          return d.status==='not-attempted' && d.explicitUserPermission===true ? 'not-attempted' : 'hold';
        }
      });
      if (!checking || !result.ok || result.status!=='reuse') return result;
      // A reference for a frozen brief. Never set hostSendAuthorized from this.
      return {...result,authorizationRef:'origin:'+originRef};
    } catch { return hold(); }
  };
}
