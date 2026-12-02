import test from 'node:test';
import assert from 'node:assert/strict';
import {demoState} from '../src/demo.mjs';
import {evolve} from '../src/runtime.mjs';
import {inspectEarlyReview,stillPending} from '../src/watchdog-early-review.mjs';
import {inspectWatchdog} from '../src/watchdog-checker.mjs';
const clock=m=>new Date(Date.parse('2026-09-05T01:02:00.000Z')+m*60000).toISOString();
let state=demoState();const task=state.tasks.find(t=>t.id==='T-2');
const event=(type,actor,at)=>({id:'early-'+type,type,actor,taskId:task.id,roundId:task.roundId,...(type==='review'?{}:{summary:'fixture'}),source:{kind:'fixture',ref:'fixture'},at});
state=evolve(state,event('rework','manager',clock(-1)),state.version);
state=evolve(state,event('submit','worker-02',clock(0)),state.version);
const row=x=>x.anomalies.find(a=>a.taskId===task.id);
const native=(m,status='idle',extra={})=>async scope=>({...scope,status,observedAt:clock(m),...extra});
test('exact threshold and normal fallback reuse the same durable reminder key',async()=>{
 assert.equal(row(await inspectEarlyReview(state,clock(5-1/60000),native(5))),undefined);
 const a=row(await inspectEarlyReview(state,clock(5),native(5)));
 assert.ok(a);assert.deepEqual(a,row(inspectWatchdog(state,clock(30))));
 assert.deepEqual(await inspectEarlyReview(state,clock(30),null),inspectWatchdog(state,clock(30)));
});
test('busy, unknown, notLoaded, error, stale, future and wrong identity never accelerate',async()=>{
 for(const fn of [native(5,'active'),native(5,'unknown'),native(5,'notLoaded'),async()=>{throw Error()},native(4),native(6),native(5,'idle',{threadId:'wrong'}),null]){
 assert.equal(row(await inspectEarlyReview(state,clock(5),fn)),undefined);}
});
test('final check cancels review begun or Manager became busy',async()=>{
 const a=row(await inspectEarlyReview(state,clock(5),native(5)));
 const reviewed=evolve(state,event('review','manager',clock(6)),state.version);
 assert.equal(await stillPending(a,async()=>reviewed,clock(6),native(6)),false);
 assert.equal(await stillPending(a,async()=>state,clock(6),native(6,'active')),false);
 assert.equal(await stillPending(a,async()=>state,clock(6),native(6)),true);
});
test('no host probe before threshold or once regular rule is due',async()=>{
 let calls=0;const probe=()=>{calls++;};for(const m of [0,4,30])await inspectEarlyReview(state,clock(m),probe);
 assert.equal(calls,0);
});
