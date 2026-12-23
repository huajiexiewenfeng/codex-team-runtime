// Read-only. Called only by the local trusted proposal console.
import {readFileSync} from 'node:fs';
import assert from 'node:assert/strict';
import {readRawState} from '../src/store.mjs';
import {validateDispatchObjects, loadObject} from '../src/dispatch-objects.mjs';
import {fingerprint, operationPrefix, operationEventId} from '../src/manager-operations-contract.mjs';
import {inboxReasons} from '../src/manager-inbox-contract.mjs';

const {path,teamId,manager,packages,anchor}=JSON.parse(readFileSync(0,'utf8'));
const s=await readRawState(path);
assert.equal(s.team.id,teamId);
const {operations}=await validateDispatchObjects(path,s);
const caller={hostId:manager.hostId,threadId:manager.threadId};
const prefix=n=>fingerprint(s.events.slice(0,n));
if(anchor) assert(anchor.version<=s.version && prefix(anchor.version)===anchor.prefix);
const tasks=[];
for(const {operationId,roundId,workerId,scope} of packages){
  const taskId='task-'+fingerprint([teamId,operationId,'new-task']).slice(0,48);
  const key={teamId,operationId};
  const matches=s.events.filter(e=>e.id.startsWith(operationPrefix(key)));
  const task=s.tasks.find(t=>t.id===taskId);
  const row={operationId,roundId,taskId,workerId,submissions:[],attempts:[],delivery:[],status:'unmapped'};
  tasks.push(row);
  if(!matches.length){assert(!task);continue;}
  assert(anchor && matches.length===1);
  const [enqueue]=matches, index=s.events.indexOf(enqueue);
  assert(index>=anchor.reservedAt && enqueue.type==='enqueue' && enqueue.actor===manager.memberId);
  assert(enqueue.taskId===taskId && enqueue.roundId===roundId);
  assert(task?.roundId===roundId && task.workerId===workerId);
  const briefRef=enqueue.source.ref,brief=await loadObject(path,briefRef);
  assert(brief.teamId===teamId && brief.roundId===roundId && brief.taskId===taskId);
  assert.deepEqual(brief.actor,caller);
  assert.equal(brief.scope,scope);
  // The ordinary enqueue event commits the full canonical Manager request.
  const base={schemaVersion:1,action:'enqueue',...key,caller,roundId,taskId,workerId,
    expectedVersion:index,title:task.title,required:task.required,briefRef};
  assert(['legacy','observe','queue_first'].some(mode=>inboxReasons.some(reason=>
    operationEventId({...base,mode,reason})===enqueue.id)));
  Object.assign(row,{enqueueId:enqueue.id,briefRef,status:task.status});
  const events=s.events.filter(e=>e.taskId===taskId);
  assert.equal(events[0],enqueue);
  let sub=null;
  for(const e of events){
    assert.equal(e.roundId,roundId);
    if(e.type==='startTask'||e.type==='deliveryClaim'){
      const op=[...operations.values()].find(o=>o.request.action==='prepare' && o.attemptId===e.id);
      assert(op && op.request.enqueue_event_id===enqueue.id && op.briefRef===briefRef);
      if(e.type==='startTask')assert.equal(op.request.operation_id,'prepare-'+fingerprint([teamId,operationId]));
      row.attempts.push(e.id);
    }
    if(['deliveryCheck','dispatchConflict'].includes(e.type)){
      assert(row.attempts.includes(e.attemptId));
      row.delivery.push({attemptId:e.attemptId,eventId:e.id,
        outcome:e.type==='dispatchConflict'?'conflict':e.outcome});
    }
    if(e.type==='submit'){
      assert(row.attempts.length && e.actor===workerId && (!sub || sub.outcome==='rework'));
      sub={submissionId:e.id,version:row.submissions.length+1,at:e.at,hash:fingerprint(e),
        artifacts:(e.submission?.artifacts??[]).map(a=>({sha256:a.sha256,verification:a.verification})),outcome:'submitted'};
      row.submissions.push(sub);
    }
    if(e.type==='review'){
      assert(sub?.outcome==='submitted' && e.actor===manager.memberId);
      Object.assign(sub,{reviewId:e.id,outcome:'reviewing'});
    }
    if(['rework','approve'].includes(e.type)){
      assert(sub?.outcome==='reviewing' && e.actor===manager.memberId);
      Object.assign(sub,{decisionId:e.id,outcome:e.type,decisionHash:fingerprint(e)});
      if(e.type==='approve'){
        assert.equal(task.status,'approved');
        const a=task.acceptance;
        assert(a.actor===manager.memberId && a.at===e.at && a.summary===e.summary && a.evidence.length);
        sub.acceptanceHash=fingerprint(a);
      }
    }
  }
  assert.equal(task.submissions,row.submissions.length);
  assert((task.status==='approved')===(sub?.outcome==='approve'));
  if(task.status!=='queued' && task.status!=='cancelled')assert(row.attempts.length);
  row.eventHash=fingerprint(events);
}
console.log(JSON.stringify({tasks,anchor:{reservedAt:anchor?.reservedAt??s.version,version:s.version,prefix:prefix(s.version)}}));
