import test from 'node:test';
import assert from 'node:assert/strict';
import {mkdtemp,writeFile,readFile,mkdir,rm,realpath,readdir} from 'node:fs/promises';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {createHash} from 'node:crypto';
import {demoState} from '../src/demo.mjs';
import {checkWatchdog} from '../src/watchdog-runtime.mjs';
import {readWorkbenchWatchdog} from '../src/team-workbench-watchdog.mjs';
import {projectWatchdogReceiptViews,selectWatchdogDelivery} from '../src/team-workbench-watchdog-receipts.mjs';
const at='2026-09-05T04:00:00.000Z';
async function fixture(t,{sidecar=true}={}){
 const dir=await mkdtemp(join(tmpdir(),'workbench-watchdog-'));t.after(()=>rm(dir,{recursive:true,force:true}));
 const state=demoState(),statePath=join(dir,'state.json');await writeFile(statePath,JSON.stringify(state));
 const team={teamId:state.team.id,name:'Isolated Team',statePath:await realpath(statePath)};
 if(sidecar)await checkWatchdog(team.statePath,{at});
 return {dir,state,team,sidecar:team.statePath+'.watchdog/state.json',read:opts=>readWorkbenchWatchdog({teams:[team],...opts})};
}
async function alter(f,fn){const s=JSON.parse(await readFile(f.sidecar,'utf8'));fn(s);await writeFile(f.sidecar,JSON.stringify(s));return s;}
test('retained projection distinguishes heartbeat and failed inspection; leaves live unknown',async t=>{
 const f=await fixture(t);await alter(f,s=>{s.phase='fault';s.lastObservedAt='2026-09-05T04:01:00.000Z';s.lastFault={at:s.lastObservedAt,code:'MONITOR_UNAVAILABLE'};s.counters.checks=13;s.counters.detected=23;});
 const {teams:[r]}=await f.read();assert.equal(r.status,'available');assert.equal(r.heartbeat.status,'recorded');assert.equal(r.heartbeat.live,'unknown');assert.equal(r.inspection.status,'failed');assert.equal(r.inspection.lastCheckedAt,at);assert.equal(r.cumulative.detected,23);assert.notEqual(r.current.active,23);assert.equal(r.coverage.period,'retained');
});
test('missing sidecar means not covered, invalid sidecar means unknown, and reads never create files',async t=>{
 const f=await fixture(t,{sidecar:false});const before=await readdir(f.dir);let r=(await f.read()).teams[0];assert.equal(r.status,'absent');assert.equal(r.coverage.status,'not-covered');assert.equal(r.cumulative.checks,null);assert.equal(r.duplicates.sameTask,null);assert.equal(r.duplicates.sameNativeTurn,null);assert.equal(r.duplicates.coverage,'unknown');assert.deepEqual(await readdir(f.dir),before);
 await mkdir(f.team.statePath+'.watchdog');await writeFile(f.sidecar,'{}');r=(await f.read()).teams[0];assert.equal(r.status,'unavailable');assert.equal(r.coverage.status,'unknown');
});
test('scope applies to anomalies and attempts, team cumulative remains explicitly labeled',async t=>{
 const f=await fixture(t);const r=(await f.read({taskId:'unobserved-task'})).teams[0];assert.deepEqual(r.current,{active:0,pending:0});assert.deepEqual(r.reminders,[]);assert.equal(r.cumulative.scope,'team-retained');assert.equal((await f.read({teamId:'other-team'})).teams.length,0);
});
test('repeated task, original submission and anomaly remain distinct; not sent is not delivered',async t=>{
 const f=await fixture(t);await alter(f,s=>{const a=s.anomalies[0];s.attempts=[1,2].map(n=>({id:createHash('sha256').update('attempt-'+n).digest('hex'),at,keys:[a.key],outcome:n===1?'not-sent':'unknown',taskId:a.taskId,executionId:a.executionId,receiptAttemptId:'receipt-'+n,receiptStatus:'unknown'}));});
 const r=(await f.read()).teams[0];assert.equal(r.duplicates.sameTask,1);assert.equal(r.duplicates.sameAnomaly,1);assert.equal(r.duplicates.sameNativeTurn,null);assert.equal(r.duplicates.unknown,2);assert.equal(r.reminders.find(x=>x.outcome==='not-sent').delivery.status,'not-sent');assert.ok(r.reminders.every(x=>x.response.status==='unknown'&&x.acceptance.status==='unknown'));
});
test('control descriptor is sanitized and never treated as live service verification',async t=>{
 const f=await fixture(t);await writeFile(join(f.dir,'control.json'),JSON.stringify({schemaVersion:1,kind:'watchdog-local-control',phase:'running',token:'PRIVATE_TOKEN',ownerNonce:'PRIVATE_NONCE',manifestPath:'PRIVATE_PATH',teams:[{teamId:f.team.teamId,statePath:f.team.statePath}]}));
 const before=await readFile(f.sidecar,'utf8'),out=await f.read({controlRoot:f.dir});const text=JSON.stringify(out);assert.ok(!/PRIVATE|token|Nonce|manifestPath|statePath/.test(text));assert.equal(out.teams[0].heartbeat.servicePhase,'running');assert.equal(out.teams[0].heartbeat.live,'unknown');assert.equal(await readFile(f.sidecar,'utf8'),before);
});
test('forged receipts and unknown native evidence cannot imply delivery, response or acceptance',async t=>{
 const f=await fixture(t);await alter(f,s=>{const a=s.anomalies[0];s.attempts=[{id:'a'.repeat(64),at,keys:[a.key],outcome:'completed',taskId:a.taskId,executionId:a.executionId,receiptAttemptId:'receipt-1',receiptStatus:'turn-completed'}];});
 await writeFile(join(f.team.statePath+'.watchdog','reminder-receipts.json'),JSON.stringify({schemaVersion:1,kind:'watchdog-reminder-receipts',entries:[{attemptId:'receipt-1',context:{},log:{path:'NEVER_READ_CHAT'},baseline:{},receipt:{receiptStatus:'turn-completed',nativeReminderTurnId:'turn'}}]}));
 const r=(await f.read()).teams[0].reminders[0];assert.notEqual(r.delivery.status,'delivered');assert.equal(r.response.status,'unknown');assert.equal(r.acceptance.status,'unknown');assert.ok(!JSON.stringify(r).includes('NEVER_READ_CHAT'));
});
test('native consumed and terminal proof only establish delivery, and conflicting turn anchors reject it',()=>{
 const entry={preparedAt:at,baseline:{bytes:0},receipt:{receiptStatus:'consumed',nativeReminderTurnId:'native-1',checkedAt:'2026-09-05T04:01:00.000Z',evidence:{logSha256:'b'.repeat(64),byteBoundary:100,startLine:1,userLine:2,lineBoundary:3}}};
 assert.equal(selectWatchdogDelivery(entry).status,'delivered');entry.priorReceiptEvidence=[{...entry.receipt,nativeReminderTurnId:'native-2'}];assert.equal(selectWatchdogDelivery(entry).status,'conflict');assert.equal(selectWatchdogDelivery({...entry,receipt:null,priorReceiptEvidence:[]}).status,'unknown');
});

test('ordinary read query proves original Manager final without exposing text and keeps acceptance separate',async t=>{
 const f=await fixture(t),sidecar=await alter(f,s=>{const a=s.anomalies[0];s.attempts=[{id:'c'.repeat(64),at,keys:[a.key],outcome:'completed',taskId:a.taskId,executionId:a.executionId,receiptAttemptId:'receipt-final',receiptStatus:'turn-completed'}];});
 const manager=f.state.members.find(m=>m.role==='Manager'),attempt=sidecar.attempts[0],nativeTurnId='original-reminder-turn';
 const time=s=>'2026-09-05T04:00:'+s+'.000Z';
 const line=(type,payload,timestamp,metadata)=>JSON.stringify({type,payload,timestamp,...(metadata?{metadata}:{})})+'\n';
 const header=line('session_meta',{id:manager.binding.threadId,cli_version:'isolated-test',source:'vscode'},'2026-09-05T03:00:00.000Z');
 const body='PRIVATE_CONTROLLED_REMINDER_TEXT';
 const tail=line('event_msg',{type:'task_started',turn_id:nativeTurnId,turn_attribution:{turn_id:nativeTurnId,turn_trigger:'queue'},started_at:Date.parse(time('01'))/1000},time('01'))+
 line('response_item',{type:'message',role:'user',content:[{type:'input_text',text:body}],internal_chat_message_metadata_passthrough:{turn_id:nativeTurnId,create_time:Date.parse(time('02'))/1000,content_item_kinds:['user.text'],content_item_metadata:[{provenance:{type:'user'}}]}},time('02'))+
 line('response_item',{id:'native-response',type:'message',role:'assistant',phase:'final_answer',status:'completed',content:[{type:'output_text',text:'PRIVATE_MANAGER_FINAL'}],internal_chat_message_metadata_passthrough:{turn_id:nativeTurnId,create_time:Date.parse(time('03'))/1000}},time('03'),{client_authored:false})+
 line('event_msg',{type:'task_complete',turn_id:nativeTurnId,started_at:Date.parse(time('01'))/1000,completed_at:Date.parse(time('04'))/1000},time('04'));
 const logPath=join(f.dir,'manager-only.jsonl');await writeFile(logPath,header+tail);
 const info=await import('node:fs/promises').then(m=>m.stat(logPath,{bigint:true}));
 const evidence={logSha256:createHash('sha256').update(header+tail).digest('hex'),byteBoundary:Buffer.byteLength(header+tail),lineBoundary:5,startLine:2,userLine:3,terminalLine:5,terminalType:'task_complete'};
 const entry={attemptId:attempt.receiptAttemptId,operationId:attempt.id,preparedAt:at,payloadText:body,context:{teamId:f.team.teamId,taskId:attempt.taskId,executionId:attempt.executionId,sourceVersion:f.state.version,sourceUpdatedAt:f.state.updatedAt,...manager.binding},log:{path:await realpath(logPath),hostId:manager.binding.hostId,threadId:manager.binding.threadId,hostLogVersion:'isolated-test'},baseline:{bytes:Buffer.byteLength(header),fileIdentity:[info.dev,info.ino].join(':'),hostLogSource:'vscode'},receipt:{receiptStatus:'turn-completed',checkedAt:time('05'),nativeReminderTurnId:nativeTurnId,evidence}};
 const ledgerPath=join(f.team.statePath+'.watchdog','reminder-receipts.json');await writeFile(ledgerPath,JSON.stringify({schemaVersion:1,kind:'watchdog-reminder-receipts',ledgerPath,entries:[entry]}));
 const original=await readFile(logPath,'utf8'),out=await f.read({taskId:attempt.taskId}),r=out.teams[0].reminders[0];assert.equal(r.delivery.status,'delivered');assert.equal(r.response.status,'responded');assert.equal(r.acceptance.status,'unknown');assert.ok(!JSON.stringify(out).includes('PRIVATE'));assert.equal(await readFile(logPath,'utf8'),original);
 // Rebinding the current Manager prevents historical log access from claiming response.
 const changed=structuredClone(f.state);changed.members.find(m=>m.role==='Manager').binding.threadId='different-manager';await writeFile(f.team.statePath,JSON.stringify(changed));const after=(await f.read()).teams[0].reminders[0];assert.equal(after.delivery.status,'conflict');assert.equal(after.response.status,'unknown');
});

test('one original submission retains its decision after a subsequent submission and approval',()=>{
 const task={id:'task',roundId:'round'};
 const at=n=>new Date(Date.UTC(2026,10,30,1,n)).toISOString();
 const event=(type,index)=>({type,id:'event-'+index,taskId:task.id,roundId:task.roundId,at:at(index)});
 const events=['assign','submit','review','rework','submit','review','approve'].map(event);
 const manager={id:'manager',role:'Manager',lifecycle:'active',binding:{status:'bound',hostId:'local',threadId:'manager-thread'}};
 const state={team:{id:'team'},members:[manager],rounds:[{id:'round',members:[manager]}],tasks:[task],events};
 const attempts=[0,3].map((i,index)=>({id:'operation-'+i,receiptAttemptId:'attempt-'+i,taskId:'task',executionId:events[i].id,at:at(i+2),keys:['anomaly-'+i],outcome:'unknown'}));
 const anomalies=attempts.map((attempt,index)=>({key:attempt.keys[0],type:'submission-unhandled',evidence:{eventId:events[index===0?1:4].id}}));
 const log={hostId:'local',threadId:'manager-thread'};
 const entries=attempts.map((attempt,index)=>({attemptId:attempt.receiptAttemptId,operationId:attempt.id,preparedAt:attempt.at,
  baseline:{bytes:10},log,context:{...log,teamId:'team',taskId:'task',executionId:attempt.executionId,sourceVersion:index===0?2:5,sourceUpdatedAt:events[index===0?1:4].at},
  receipt:{receiptStatus:'unknown',reason:'log-append-boundary-exceeded'},priorReceiptEvidence:[{receiptStatus:'turn-completed',checkedAt:at(8),nativeReminderTurnId:'turn-'+index,
   evidence:{logSha256:'a'.repeat(64),byteBoundary:20,lineBoundary:6,startLine:2,userLine:3,terminalLine:6,terminalType:'task_complete'}}]}));
 const input={state,watchdog:{teamId:'team',attempts,anomalies},entries};
 const rows=projectWatchdogReceiptViews(input);
 assert.deepEqual(rows.map(row=>[row.delivery.status,row.response.status,row.acceptance.status,row.acceptance.submissionId]),[
  ['delivered','unknown','rework','event-1'],['delivered','unknown','approved','event-4'],
 ]);
 assert.equal(projectWatchdogReceiptViews({...input,watchdog:{...input.watchdog,anomalies:[]}})[0].acceptance.status,'unknown');
 assert.equal(projectWatchdogReceiptViews({...input,state:{...state,members:[{...manager,binding:{...manager.binding,threadId:'other'}}]}})[0].delivery.status,'conflict');
 const finalEvidence=[{...log,attemptId:'attempt-0',nativeTurnId:'turn-0',at:at(7),line:5,logSha256:'a'.repeat(64),byteBoundary:20}];
 assert.equal(projectWatchdogReceiptViews({...input,finalEvidence})[0].response.status,'responded');
 assert.equal(projectWatchdogReceiptViews({...input,finalEvidence:[{...finalEvidence[0],nativeTurnId:'different'}]})[0].response.status,'conflict');
});

test('four original Manager finals are proved in a single aggregate query',async t=>{
 const f=await fixture(t),sidecar=await alter(f,s=>{const a=s.anomalies[0];s.attempts=[{id:'c'.repeat(64),at,keys:[a.key],outcome:'completed',taskId:a.taskId,executionId:a.executionId,receiptAttemptId:'receipt-final',receiptStatus:'turn-completed'}];});
 const manager=f.state.members.find(m=>m.role==='Manager'),attempt=sidecar.attempts[0],nativeTurnId='original-reminder-turn';
 const time=s=>'2026-09-05T04:00:'+s+'.000Z';
 const line=(type,payload,timestamp,metadata)=>JSON.stringify({type,payload,timestamp,...(metadata?{metadata}:{})})+'\n';
 const header=line('session_meta',{id:manager.binding.threadId,cli_version:'isolated-test',source:'vscode'},'2026-09-05T03:00:00.000Z');
 const body='PRIVATE_CONTROLLED_REMINDER_TEXT';
 const tail=line('event_msg',{type:'task_started',turn_id:nativeTurnId,turn_attribution:{turn_id:nativeTurnId,turn_trigger:'queue'},started_at:Date.parse(time('01'))/1000},time('01'))+
 line('response_item',{type:'message',role:'user',content:[{type:'input_text',text:body}],internal_chat_message_metadata_passthrough:{turn_id:nativeTurnId,create_time:Date.parse(time('02'))/1000,content_item_kinds:['user.text'],content_item_metadata:[{provenance:{type:'user'}}]}},time('02'))+
 line('response_item',{id:'native-response',type:'message',role:'assistant',phase:'final_answer',status:'completed',content:[{type:'output_text',text:'PRIVATE_MANAGER_FINAL'}],internal_chat_message_metadata_passthrough:{turn_id:nativeTurnId,create_time:Date.parse(time('03'))/1000}},time('03'),{client_authored:false})+
 line('event_msg',{type:'task_complete',turn_id:nativeTurnId,started_at:Date.parse(time('01'))/1000,completed_at:Date.parse(time('04'))/1000},time('04'));
 const logPath=join(f.dir,'manager-only.jsonl');await writeFile(logPath,header+tail);
 const info=await import('node:fs/promises').then(m=>m.stat(logPath,{bigint:true}));
 const evidence={logSha256:createHash('sha256').update(header+tail).digest('hex'),byteBoundary:Buffer.byteLength(header+tail),lineBoundary:5,startLine:2,userLine:3,terminalLine:5,terminalType:'task_complete'};
 const entry={attemptId:attempt.receiptAttemptId,operationId:attempt.id,preparedAt:at,payloadText:body,context:{teamId:f.team.teamId,taskId:attempt.taskId,executionId:attempt.executionId,sourceVersion:f.state.version,sourceUpdatedAt:f.state.updatedAt,...manager.binding},log:{path:await realpath(logPath),hostId:manager.binding.hostId,threadId:manager.binding.threadId,hostLogVersion:'isolated-test'},baseline:{bytes:Buffer.byteLength(header),fileIdentity:[info.dev,info.ino].join(':'),hostLogSource:'vscode'},receipt:{receiptStatus:'turn-completed',checkedAt:time('05'),nativeReminderTurnId:nativeTurnId,evidence}};
 const ledgerPath=join(f.team.statePath+'.watchdog','reminder-receipts.json');await writeFile(ledgerPath,JSON.stringify({schemaVersion:1,kind:'watchdog-reminder-receipts',ledgerPath,entries:[entry]}));

 const copiedEntries=[],copiedAttempts=[];
 for(let i=0;i<4;i++){
  const copy=structuredClone(entry),operation=createHash('sha256').update('original-operation-'+i).digest('hex');
  const copyPath=join(f.dir,'manager-original-'+i+'.jsonl');
  const copyTail=tail.replaceAll(nativeTurnId,'original-turn-'+i).replaceAll(body,'PRIVATE_REMINDER_'+i);
  const copyText=header+copyTail;await writeFile(copyPath,copyText);
  const info=await import('node:fs/promises').then(m=>m.stat(copyPath,{bigint:true}));
  copy.attemptId='original-attempt-'+i;copy.operationId=operation;copy.payloadText='PRIVATE_REMINDER_'+i;copy.log.path=await realpath(copyPath);copy.baseline.fileIdentity=[info.dev,info.ino].join(':');copy.receipt.nativeReminderTurnId='original-turn-'+i;copy.receipt.evidence.byteBoundary=Buffer.byteLength(copyText);copy.receipt.evidence.logSha256=createHash('sha256').update(copyText).digest('hex');
  copiedEntries.push(copy);copiedAttempts.push({...attempt,id:operation,receiptAttemptId:copy.attemptId});
 }
 await alter(f,s=>{s.attempts=copiedAttempts;});
 await writeFile(ledgerPath,JSON.stringify({schemaVersion:1,kind:'watchdog-reminder-receipts',ledgerPath,entries:copiedEntries}));
  const original=await readFile(logPath,'utf8'),out=await f.read({taskId:attempt.taskId}),r=out.teams[0].reminders[0];assert.equal(out.teams[0].reminders.length,4);assert.equal(out.teams[0].reminders.filter(x=>x.response.status==='responded').length,4);assert.equal(out.teams[0].coverage.responses.attempted,4);assert.equal(out.teams[0].coverage.responses.status,'complete');assert.equal(r.delivery.status,'delivered');assert.equal(r.response.status,'responded');assert.equal(r.acceptance.status,'unknown');assert.ok(!JSON.stringify(out).includes('PRIVATE'));assert.equal(await readFile(logPath,'utf8'),original);
 // Rebinding the current Manager prevents historical log access from claiming response.
 const changed=structuredClone(f.state);changed.members.find(m=>m.role==='Manager').binding.threadId='different-manager';await writeFile(f.team.statePath,JSON.stringify(changed));const after=(await f.read()).teams[0].reminders[0];assert.equal(after.delivery.status,'conflict');assert.equal(after.response.status,'unknown');
});


test('interval count exhaustion leaves unknown with explicit partial coverage',async t=>{
 const f=await fixture(t),sidecar=await alter(f,s=>{const a=s.anomalies[0];s.attempts=[{id:'c'.repeat(64),at,keys:[a.key],outcome:'completed',taskId:a.taskId,executionId:a.executionId,receiptAttemptId:'receipt-final',receiptStatus:'turn-completed'}];});
 const manager=f.state.members.find(m=>m.role==='Manager'),attempt=sidecar.attempts[0],nativeTurnId='original-reminder-turn';
 const time=s=>'2026-09-05T04:00:'+s+'.000Z';
 const line=(type,payload,timestamp,metadata)=>JSON.stringify({type,payload,timestamp,...(metadata?{metadata}:{})})+'\n';
 const header=line('session_meta',{id:manager.binding.threadId,cli_version:'isolated-test',source:'vscode'},'2026-09-05T03:00:00.000Z');
 const body='PRIVATE_CONTROLLED_REMINDER_TEXT';
 const tail=line('event_msg',{type:'task_started',turn_id:nativeTurnId,turn_attribution:{turn_id:nativeTurnId,turn_trigger:'queue'},started_at:Date.parse(time('01'))/1000},time('01'))+
 line('response_item',{type:'message',role:'user',content:[{type:'input_text',text:body}],internal_chat_message_metadata_passthrough:{turn_id:nativeTurnId,create_time:Date.parse(time('02'))/1000,content_item_kinds:['user.text'],content_item_metadata:[{provenance:{type:'user'}}]}},time('02'))+
 line('response_item',{id:'native-response',type:'message',role:'assistant',phase:'final_answer',status:'completed',content:[{type:'output_text',text:'PRIVATE_MANAGER_FINAL'}],internal_chat_message_metadata_passthrough:{turn_id:nativeTurnId,create_time:Date.parse(time('03'))/1000}},time('03'),{client_authored:false})+
 line('event_msg',{type:'task_complete',turn_id:nativeTurnId,started_at:Date.parse(time('01'))/1000,completed_at:Date.parse(time('04'))/1000},time('04'));
 const logPath=join(f.dir,'manager-only.jsonl');await writeFile(logPath,header+tail);
 const info=await import('node:fs/promises').then(m=>m.stat(logPath,{bigint:true}));
 const evidence={logSha256:createHash('sha256').update(header+tail).digest('hex'),byteBoundary:Buffer.byteLength(header+tail),lineBoundary:5,startLine:2,userLine:3,terminalLine:5,terminalType:'task_complete'};
 const entry={attemptId:attempt.receiptAttemptId,operationId:attempt.id,preparedAt:at,payloadText:body,context:{teamId:f.team.teamId,taskId:attempt.taskId,executionId:attempt.executionId,sourceVersion:f.state.version,sourceUpdatedAt:f.state.updatedAt,...manager.binding},log:{path:await realpath(logPath),hostId:manager.binding.hostId,threadId:manager.binding.threadId,hostLogVersion:'isolated-test'},baseline:{bytes:Buffer.byteLength(header),fileIdentity:[info.dev,info.ino].join(':'),hostLogSource:'vscode'},receipt:{receiptStatus:'turn-completed',checkedAt:time('05'),nativeReminderTurnId:nativeTurnId,evidence}};
 const ledgerPath=join(f.team.statePath+'.watchdog','reminder-receipts.json');await writeFile(ledgerPath,JSON.stringify({schemaVersion:1,kind:'watchdog-reminder-receipts',ledgerPath,entries:[entry]}));

 const copiedEntries=[],copiedAttempts=[];
 for(let i=0;i<9;i++){
  const copy=structuredClone(entry),operation=createHash('sha256').update('original-operation-'+i).digest('hex');
  const copyPath=join(f.dir,'manager-original-'+i+'.jsonl');
  const copyTail=tail.replaceAll(nativeTurnId,'original-turn-'+i).replaceAll(body,'PRIVATE_REMINDER_'+i);
  const copyText=header+copyTail;await writeFile(copyPath,copyText);
  const info=await import('node:fs/promises').then(m=>m.stat(copyPath,{bigint:true}));
  copy.attemptId='original-attempt-'+i;copy.operationId=operation;copy.payloadText='PRIVATE_REMINDER_'+i;copy.log.path=await realpath(copyPath);copy.baseline.fileIdentity=[info.dev,info.ino].join(':');copy.receipt.nativeReminderTurnId='original-turn-'+i;copy.receipt.evidence.byteBoundary=Buffer.byteLength(copyText);copy.receipt.evidence.logSha256=createHash('sha256').update(copyText).digest('hex');
  copiedEntries.push(copy);copiedAttempts.push({...attempt,id:operation,receiptAttemptId:copy.attemptId});
 }
 await alter(f,s=>{s.attempts=copiedAttempts;});
 await writeFile(ledgerPath,JSON.stringify({schemaVersion:1,kind:'watchdog-reminder-receipts',ledgerPath,entries:copiedEntries}));
  const original=await readFile(logPath,'utf8'),out=await f.read({taskId:attempt.taskId}),r=out.teams[0].reminders[0];assert.equal(out.teams[0].reminders.length,9);assert.equal(out.teams[0].reminders.filter(x=>x.response.status==='responded').length,8);assert.equal(out.teams[0].reminders.filter(x=>x.response.status==='unknown').length,1);assert.equal(out.teams[0].coverage.responses.unverified,1);assert.equal(out.teams[0].coverage.responses.status,'partial');assert.ok(out.teams[0].limitations.includes('response-coverage-partial-unknown-is-not-absent'));assert.equal(r.delivery.status,'delivered');assert.equal(r.response.status,'responded');assert.equal(r.acceptance.status,'unknown');assert.ok(!JSON.stringify(out).includes('PRIVATE'));assert.equal(await readFile(logPath,'utf8'),original);
 // Rebinding the current Manager prevents historical log access from claiming response.
 const changed=structuredClone(f.state);changed.members.find(m=>m.role==='Manager').binding.threadId='different-manager';await writeFile(f.team.statePath,JSON.stringify(changed));const after=(await f.read()).teams[0].reminders[0];assert.equal(after.delivery.status,'conflict');assert.equal(after.response.status,'unknown');
});
