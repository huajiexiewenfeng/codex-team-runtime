import test from 'node:test';
import assert from 'node:assert/strict';
import {projectIncidentLedger} from '../src/team-workbench-watchdog.mjs';
test('separate rework submissions, merged reminders, retries and an unsent anomaly',()=>{
 const events=['startTask','submit','review','rework','submit','approve'].map((type,i)=>({type,id:'e'+i,taskId:'task',roundId:'round',at:new Date(i*1000).toISOString()}));
 const state={tasks:[{id:'task',title:'Video review',roundId:'round'}],events};
 const anomaly=(key,exe,sub)=>({key,taskId:'task',type:'submission-unhandled',executionId:exe,evidence:{eventId:sub}});
 const attempt=(id,keys)=>({attemptId:id,anomalyIds:keys,delivery:{status:'unknown'},response:{status:'unknown'}});
 const [v1,v2,missing]=projectIncidentLedger(state,[anomaly('a','e0','e1'),anomaly('b','e3','e4'),anomaly('c','e3','e1')],[attempt('1',['a']),attempt('2',['a','b'])]);
 assert.deepEqual([v1.version,v1.acceptance.status,v1.attempts.length],[1,'rework',2]);
 assert.deepEqual([v2.version,v2.acceptance.status,v2.attempts.length],[2,'approved',1]);
 assert.deepEqual([missing.version,missing.acceptance.status,missing.attempts.length],[null,'unknown',0]);
});