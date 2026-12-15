import test from 'node:test';
import assert from 'node:assert/strict';
import { mkdtemp, writeFile, readFile, appendFile, rename, rm, mkdir } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import * as zlib from 'node:zlib';
import { demoState } from '../src/demo.mjs';
import { collectUsageDaily, createMetricsRefresher, refreshWorkbenchMetrics } from '../src/workbench-metrics-refresh.mjs';
import { startTeamWorkbench } from '../src/team-workbench-server.mjs';
import { buildDailyView, renderDailyMetrics } from '../src/metrics-daily-export.mjs';
import { metricFreshness, metricRows, metricSummary } from '../src/team-workbench-client.mjs';

const at='2026-12-11T01:00:00.000Z',from='2026-09-01T00:00:00.000Z';
const values=n=>({input_tokens:n,cached_input_tokens:0,output_tokens:0,reasoning_output_tokens:0,total_tokens:n,cache_write_input_tokens:0,new_usage_detail:{ignored:true}});
const event=(n,total=n)=>JSON.stringify({timestamp:at,type:'event_msg',payload:{type:'token_count',info:{last_token_usage:values(n),total_token_usage:values(total)}}});
const line=x=>JSON.stringify(x)+'\n';
const meta=id=>line({type:'session_meta',payload:{id}});
const sum=source=>source.days.reduce((n,d)=>n+(d.totals.total.known??0),0);
async function fixture(t){const root=await mkdtemp(join(tmpdir(),'workbench-metrics-'));t.after(()=>rm(root,{recursive:true,force:true}));const state=demoState(),member=state.members[0];return {root,file:join(root,'session.jsonl'),options:{roots:[root],state,hostId:member.binding.hostId,threadId:member.binding.threadId,from,asOf:at}};}

test('incremental daily totals preserve cumulative deduplication, extra wire fields and tail half-line',async t=>{
 const {file,options}=await fixture(t);await writeFile(file,meta(options.threadId)+event(7)+'\n'+event(7)+'\n');
 let source=await collectUsageDaily({file,...options});assert.equal(sum(source),7);assert.equal(source.complete,true);
 const untouched=await collectUsageDaily({file,...options,previous:source});assert.equal(untouched.readBytes,0);
 const next=event(11,18);await appendFile(file,next.slice(0,45));
 const half=await collectUsageDaily({file,...options,previous:source});assert.equal(half.complete,false);assert.equal(sum(half),7);
 await appendFile(file,next.slice(45)+'\n'+event(11,18)+'\n');
 source=await collectUsageDaily({file,...options,previous:half});assert.equal(sum(source),18);assert.equal(source.complete,true);
 assert.ok(source.readBytes<5000);assert.ok(source.diagnosticCodes.includes('duplicate_cumulative'));
});
test('replacement generation replaces source aggregate, identity mismatch never returns success',async t=>{
 const {file,options}=await fixture(t);await writeFile(file,meta(options.threadId)+event(7)+'\n');const old=await collectUsageDaily({file,...options});
 await rename(file,file+'.old');await writeFile(file,meta(options.threadId)+event(13)+'\n');const next=await collectUsageDaily({file,...options,previous:old});assert.equal(sum(next),13);
 await writeFile(file,meta('wrong-thread')+event(1)+'\n');await assert.rejects(collectUsageDaily({file,...options,previous:next}),/identity mismatch/);
});
test('large nonmetric strings are streamed without retaining their body',async t=>{
 const {file,options}=await fixture(t);await writeFile(file,meta(options.threadId));
 await appendFile(file,'{"type":"response_item","payload":{"output":"');for(let i=0;i<18;i++)await appendFile(file,'x'.repeat(1024*1024));
 await appendFile(file,'"}}\n'+event(9)+'\n');const source=await collectUsageDaily({file,...options});assert.equal(sum(source),9);assert.ok(JSON.stringify(source).length<100000);assert.equal(source.complete,true);
});
test('compressed source streams, caches unchanged input and rebuilds changed compressed generation',async t=>{
 if(!zlib.zstdCompressSync)return t.skip('Node has no zstd');
 const {file,options}=await fixture(t),compressed=file+'.zst';
 await writeFile(compressed,zlib.zstdCompressSync(meta(options.threadId)+event(5)+'\n'+event(5)+'\n'));
 let source=await collectUsageDaily({file:compressed,...options});assert.equal(sum(source),5);
 source=await collectUsageDaily({file:compressed,...options,previous:source});assert.equal(source.readBytes,0);
 await writeFile(compressed,zlib.zstdCompressSync(meta(options.threadId)+event(5)+'\n'+event(3,8)+'\n'));
 const next=await collectUsageDaily({file:compressed,...options,previous:source});assert.equal(sum(next),8);
});
test('advancing historical cutoff does not lose already scanned future usage',async t=>{
 const {file,options}=await fixture(t);await writeFile(file,meta(options.threadId)+event(5)+'\n');
 const early=await collectUsageDaily({file,...options,asOf:'2026-12-11T00:00:00.000Z'});assert.equal(sum(early),0);
 const later=await collectUsageDaily({file,...options,previous:early});assert.equal(sum(later),5);
});
test('background refresher coalesces, throttles and never rejects a read after producer failure',async()=>{
 let now=Date.parse(at),calls=0,release;const r=createMetricsRefresher('/local/config',{now:()=>now,refresh:async()=>{calls++;await new Promise(ok=>{release=ok;});throw Error('fixture failure');}});
 r.kick();r.kick();await new Promise(setImmediate);assert.equal(calls,1);release();await r.close();r.kick();assert.equal(calls,1);
 const r2=createMetricsRefresher('/local/config',{now:()=>now,refresh:async()=>{calls++;}});r2.kick();await new Promise(setImmediate);await new Promise(setImmediate);r2.kick();assert.equal(calls,2);now+=60000;r2.kick();await r2.close();assert.equal(calls,3);
});
test('metrics cutoff is separate from snapshot; missing and partial coverage remain visible',()=>{
 assert.match(metricFreshness({},at).label,/缺失/);assert.match(metricFreshness({metrics:{asOf:'2026-09-10T00:00:00.000Z',coverage:'partial'}},at).label,/逾期.*部分覆盖/);
 const metric=n=>({known:n,knownRecords:n===null?0:1,missingRecords:n===null?1:0});
 const teams=[1,2,3].map((n)=>({id:String(n),metrics:{days:[{date:'2026-12-11',byRole:[{role:'Worker',metrics:{total:metric(n===3?null:n)}}]}]}}));
 const rows=metricRows({teams},'tokens');assert.equal(metricSummary(rows,'total').known,3);assert.equal(metricSummary(rows,'total').missing,1);
 assert.equal(metricSummary(rows.filter(r=>r.teamId==='3'),'total').known,null);
});

test('authorized producer discovers roster, preserves legacy Unknown, publishes compatible serverMcp and retains success on failure',async t=>{
 const f=await fixture(t),state=f.options.state,registryPath=join(f.root,'registry.json'),statePath=join(f.root,'state.json'),manifestPath=join(f.root,'manifest.json'),reportPath=join(f.root,'report.json'),configPath=join(f.root,'config.json'),observations=join(f.root,'observations');
 await mkdir(observations);state.members.push({id:'legacy-orphan',name:'Legacy orphan',role:'Worker',lifecycle:'active',binding:{status:'bound',hostId:state.members[0].binding.hostId,threadId:'legacy-orphan-thread'}});state.schemaVersion=2;state.registry={registryId:'fixture-registry',registryPath,teamId:state.team.id,migrationId:'fixture-adopt',sourceSha256:'1'.repeat(64),sourceVersion:state.version,phase:'active',teamRevision:1,readyMemberIds:state.members.map(m=>m.id)};
 const registry={registryId:'fixture-registry',teams:[{id:state.team.id,revision:1,runtime:{statePath},members:state.members.map(m=>({id:m.id,role:m.role,lifecycle:m.lifecycle,binding:{hostId:m.binding.hostId,threadId:m.binding.threadId,revision:1}}))}]};
 const paths=new Map();for(const m of state.members){const p=join(f.root,m.id+'.jsonl');paths.set(m.binding.threadId,p);await writeFile(p,meta(m.binding.threadId)+(m.id===state.members[0].id?event(7)+'\n':m.id==='legacy-orphan'?event(4).replace(at,'2026-12-11T00:00:00.000Z')+'\n'+event(2,6).replace(at,'2026-12-11T00:30:00.000Z')+'\n':''));}
 const oldAt='2026-12-11T00:00:00.000Z',record={id:'legacy-record',hostId:'fixture-host',threadId:'legacy-orphan-thread',at:oldAt,turnId:null,model:null,usage:{input:4,cachedInput:0,output:0,reasoningOutput:0,total:4},source:{kind:'codex-log',ref:'fixture'}};
 const old=buildDailyView(state,{schemaVersion:1,teamId:state.team.id,records:[record],links:[],diagnostics:[]},{from:'2026-12-11',to:'2026-12-11',asOf:oldAt});
 for(const [p,v] of [[registryPath,registry],[statePath,state],[reportPath,old],[manifestPath,{schemaVersion:1,teams:[{teamId:state.team.id,name:'Synthetic Team',statePath,metricsReportPath:reportPath}]}],[configPath,{schemaVersion:1,authorizationRef:'synthetic explicit authorization',hostId:state.members[0].binding.hostId,manifestPath,registryPath,indexPath:join(f.root,'unused.sqlite'),sessionRoots:[f.root],observationRoot:observations,cacheRoot:join(f.root,'cache'),from}]])await writeFile(p,JSON.stringify(v));
 // Cache must be separate from raw sources; move the authorized source root.
 const logs=join(f.root,'logs');await mkdir(logs);for(const [id,p] of paths){const dest=join(logs,id+'.jsonl');await rename(p,dest);paths.set(id,dest);}const config=JSON.parse(await readFile(configPath));config.sessionRoots=[logs];await writeFile(configPath,JSON.stringify(config));
 const options={asOf:at,read:async()=>state,locate:async(_index,ids)=>ids.map(threadId=>({threadId,path:paths.get(threadId)}))};
 const first=await refreshWorkbenchMetrics(configPath,options);assert.equal(first.length,1);
 let report=JSON.parse(await readFile(reportPath));renderDailyMetrics(report);assert.equal(report.daily.days.reduce((n,d)=>n+(d.totals.total.known??0),0),11);assert.equal(report.daily.days.find(d=>d.date==='2026-12-11').byRole.find(r=>r.role==='Unknown').metrics.total.known,4);assert.equal(report.serverMcp.registryId,'fixture-registry');assert.equal(report.observationCoverage.usageRecords,2);
 await writeFile(join(f.root,'coverage.json'),JSON.stringify({teamId:state.team.id,asOf:oldAt,sources:[{memberId:'legacy-orphan',threadId:'legacy-orphan-thread',records:1}]}));
 const corrected=await refreshWorkbenchMetrics(configPath,options);assert.equal(corrected[0].status,'observed');let correctedReport=JSON.parse(await readFile(reportPath));assert.equal(correctedReport.daily.days.reduce((n,d)=>n+(d.totals.total.known??0),0),13);assert.equal(correctedReport.observationCoverage.usageRecords,3);assert.equal(correctedReport.daily.days.find(d=>d.date==='2026-12-11').byRole.find(r=>r.role==='Unknown').metrics.total.known,6);
 const second=await refreshWorkbenchMetrics(configPath,options);assert.ok(second[0].readEvidence.every(r=>r.readBytes===0));assert.equal(JSON.parse(await readFile(reportPath)).daily.days.reduce((n,d)=>n+(d.totals.total.known??0),0),13);
 if(zlib.zstdCompressSync){const original=paths.get(state.members[0].binding.threadId);await writeFile(original+'.zst',zlib.zstdCompressSync(await readFile(original)));await rename(original,original+'.archived');await refreshWorkbenchMetrics(configPath,options);assert.equal(JSON.parse(await readFile(reportPath)).daily.days.reduce((n,d)=>n+(d.totals.total.known??0),0),13);}
 const futureAt='2026-12-11T01:00:01.000Z',member=state.members[0],eventId='00000000-0000-4000-8000-000000000001',day=join(observations,'2026-12-11');await mkdir(day);
 const mcp={schemaVersion:1,eventId,startedAt:at,completedAt:futureAt,durationMs:1000,tool:'team_context.manage',registryId:state.registry.registryId,teamId:state.team.id,memberId:member.id,role:member.role,hostId:member.binding.hostId,threadId:member.binding.threadId,memberStatus:'active',identitySource:'registry-at-call-start',reason:'manual',reasonSource:'agent-declared',outcome:'success',errorCode:null,policyRevision:1,runtimeRevision:null,runtimeRevisionSource:'unknown'};await writeFile(join(day,eventId+'.json'),JSON.stringify(mcp));
 await refreshWorkbenchMetrics(configPath,options);assert.equal(JSON.parse(await readFile(reportPath)).serverMcp.events.length,0);
 await refreshWorkbenchMetrics(configPath,{...options,asOf:futureAt});assert.equal(JSON.parse(await readFile(reportPath)).serverMcp.events.length,1);
 const {DatabaseSync}=await import('node:sqlite'),db=new DatabaseSync(config.indexPath);db.exec('CREATE TABLE threads(id TEXT PRIMARY KEY,rollout_path TEXT,created_at INTEGER,updated_at INTEGER)');for(const [id,p] of paths)db.prepare('INSERT INTO threads VALUES(?,?,?,?)').run(id,p,1,1);db.close();
 await writeFile(manifestPath,JSON.stringify({schemaVersion:1,metricsRefreshConfigPath:configPath,teams:[{teamId:state.team.id,name:'Synthetic Team',statePath,metricsReportPath:reportPath}]}));
 const backgroundAt='2026-12-11T01:00:02.000Z',service=await startTeamWorkbench({manifestPath,port:0,read:async()=>state,now:()=>Date.parse(backgroundAt)});try{const token=new URL(service.url).hash.slice(7),response=await fetch(service.origin+'/api/workbench',{headers:{Authorization:'Bearer '+token}});assert.equal(response.status,200);const body=await response.text();assert.ok(!body.includes(configPath));}finally{await service.close();}
 assert.equal(JSON.parse(await readFile(reportPath)).daily.asOf,backgroundAt);
 const before=await readFile(reportPath);await writeFile(paths.get(state.members[0].binding.threadId),meta('foreign-thread')+event(3)+'\n');const failed=await refreshWorkbenchMetrics(configPath,{...options,asOf:backgroundAt});assert.equal(failed[0].status,'failed');assert.deepEqual(await readFile(reportPath),before);
});

test('plain log reads a stable prefix while another process appends',async t=>{
 const {file,options}=await fixture(t);await writeFile(file,meta(options.threadId)+'{"type":"response_item","payload":{"output":"');
 for(let i=0;i<32;i++)await appendFile(file,'x'.repeat(1024*1024));
 await appendFile(file,'"}}\n'+event(9)+'\n');
 const initialSize=(await (await import('node:fs/promises')).stat(file)).size;
 const pending=collectUsageDaily({file,...options});
 await new Promise(resolve=>setTimeout(resolve,30));await appendFile(file,event(3,12)+'\n');
 const first=await pending;assert.equal(first.size,initialSize);assert.equal(sum(first),9);
 const second=await collectUsageDaily({file,...options,previous:first});assert.equal(sum(second),12);assert.ok(second.readBytes<5000);
});
