// Foreground dependency-injection entry. No argv, stdin, plugin loader or transport.
import {isDeepStrictEqual as equal} from 'node:util';
import {isAbsolute} from 'node:path';
import {originKey,verifyOrigin} from '../src/task-origin.mjs';

const result = (status,ok=false) => ({ok,status,sendNow:false,askUser:false});
const shape = (v,keys) => v && Object.getPrototypeOf(v) === Object.prototype &&
  Reflect.ownKeys(v).length === keys.length && keys.every(k=>Object.hasOwn(v,k));

function validRequest(r) {
  const common = ['action','taskId','origin'];
  if (r.action === 'issue') return shape(r,['action','grant']) &&
    shape(r.grant,['taskId','scopeDigest','origin','teams','expiresAt']) &&
    Array.isArray(r.grant.teams) && r.grant.teams.length > 0;
  if (r.action === 'check') return shape(r,[...common,'scopeDigest','team','from','to','step']) &&
    ['handoff','research','dispatch','rework','report'].includes(r.step);
  return ['status','close','revoke'].includes(r.action) && shape(r,common);
}

function samePrincipal(role, request, origin) {
  const teams = request.action === 'issue' ? request.grant.teams :
    request.action === 'check' ? [request.team] : [];
  const same = b => b.hostId === origin.hostId && b.threadId === origin.threadId;
  if (role === 'Manager') return teams.length === 0 || (teams.length === 1 && same(teams[0].manager));
  return role === 'CEO' && teams.every(t=>![t.manager,t.liaison,...t.workers].some(same));
}

export async function taskGrant(root, request, host, runGrant) {
  try {
    if (!isAbsolute(root) || !validRequest(request)) return result('denied');
    const r = structuredClone(request);
    if (!equal(r,request)) return result('denied');
    const {origin,taskId} = r.grant ?? r;
    const key = originKey(origin);
    if (typeof host?.review !== 'function' || typeof host.readThread !== 'function') return result('hold');
    const submitted = structuredClone(r);
    const evidence = await host.review(submitted);
    if (evidence?.request === submitted) return result('denied');
    const review = structuredClone(evidence);
    if (review?.decision === 'denied') return result('denied');
    if (!['approved','missing'].includes(review?.decision)) return result('hold');
    const missing = review.decision === 'missing';
    if (!samePrincipal(review.role,r,origin) || !equal(review.request,r) ||
        !Object.hasOwn(review,'confirmation') || review.confirmation === undefined) return result('denied');
    const {hostId,threadId,turnId,itemId} = origin;
    const view = await host.readThread({hostId,threadId,turnId,itemId});
    try { verifyOrigin(view,origin,review.confirmation); }
    catch { return result('denied'); }
    // Never infer permission from the grant, or a downstream message.
    if (r.action === 'check') {
      const state = await host.delivery?.(structuredClone(r));
      if (['unknown','denied','accepted'].includes(state)) return result('no-resend');
      if (state !== 'not-attempted') return result('hold');
    }
    if (missing) {
      if (!['issue','check'].includes(r.action)) return result('hold');
      const fields = review.missing ?? ['scope'];
      if (!Array.isArray(fields) || !fields.length ||
          !fields.every(f=>['scope','teams','actions','expiry'].includes(f))) return result('hold');
      return {...result('gap'),key,missing:[...new Set(fields)].sort()};
    }
    if (runGrant === undefined) ({runGrant} = await import('../src/task-grant.mjs'));
    const action = r.action;
    const outcome = runGrant(root,r);
    if (outcome?.ok !== true || outcome.action !== action || outcome.taskId !== taskId)
      return result('denied');
    const response = result(action === 'check' ? 'reuse' : action,true);
    if (outcome.state !== undefined) {
      if (!['active','expired','revoked','closed'].includes(outcome.state) ||
          (['issue','check'].includes(action) && outcome.state !== 'active')) return result('denied');
      response.state = outcome.state;
    }
    return response;
  } catch {
    // No native text, exceptions, paths or grant contents in diagnostics.
    return result('hold');
  }
}
