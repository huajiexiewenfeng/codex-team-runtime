import test from 'node:test';
import assert from 'node:assert/strict';
import {readFile} from 'node:fs/promises';
import {allTasks,scopedTasks,paginate,decisionTasks,timelineRows,metricRows,filterMetricRows,metricSummary,managerUrl,escapeHtml,renderOverview,renderExecutionDetails,renderTimeline,renderMetrics,renderWatchdog,createWorkbench,commonCompletedDate,commonCompletedRange,goalProgress,taskIntervals,localDate} from '../src/team-workbench-client.mjs';
const metric=n=>({known:n,knownRecords:n===null?0:1,missingRecords:n===null?1:0});
const report={asOf:'2026-01-04T00:00:00Z',teams:[{id:'a',name:'Alpha',available:true,managerThreadId:'manager-a',tasks:[{id:'same',title:'<script>test</script>',status:'submitted',updatedAt:'2026-01-02T00:00:00Z',events:[{type:'enqueue',at:'2026-01-01T00:00:00Z'},{type:'submit',at:'2026-01-02T00:00:00Z'}],timeline:{status:'ready',tools:[{kind:'tool',startAt:'2026-01-01T00:00:00Z',endAt:null,durationMs:null}]}}],metrics:{status:'ready',days:[{date:'2026-01-02',byRole:[{role:'Manager',metrics:{total:metric(100),net:metric(null),cachedInput:metric(0)}}]}],mcp:{calls:[{at:'2026-01-01T20:00:00Z',role:'Worker',taskId:'same',tool:'read',reason:'manual',result:'success'}]}}},{id:'b',name:'Beta',available:true,tasks:[{id:'same',title:'Other team task',updatedAt:'2026-01-03T00:00:00Z',events:[]}],metrics:{days:[{date:'2026-01-02',byRole:[]},{date:'2026-01-03',byRole:[]}]}}]};
const scope={teamId:'a',taskId:'',role:'',date:''},state={...scope,page:1,data:report};
test('sort actual timestamps; composite team+task scope and stable pagination',()=>{assert.equal(allTasks(report)[0].teamId,'b');assert.equal(scopedTasks(report,{teamId:'a',taskId:'same'}).length,1);assert.equal(paginate(Array.from({length:1000},(_,i)=>i),999,30).rows.at(-1),999);});
test('decision evidence uses projected needsUser and does not turn review/submission into approval',()=>{assert.equal(decisionTasks(allTasks(report)).length,0);assert.equal(decisionTasks([{blocker:{needsUser:true}},{blocker:{needsUser:false}},{status:'reviewing'}]).length,1);});
test('archived timeline object retains business events and adjacent duration',()=>{const task=allTasks(report).find(t=>t.teamId==='a');assert.equal(timelineRows([task]).length,2);assert.equal(taskIntervals(task)[1].durationMs,86400000);assert.match(renderTimeline(report,scope,state),/相邻节点间隔/);assert.match(renderTimeline(report,scope,state),/enqueue/);});
test('real server days/byRole and mcp.calls; unknown task attribution never inherits team totals',()=>{const rows=metricRows(report,'tokens');assert.equal(rows[0].total.known,100);assert.equal(rows[0].taskId,null);assert.equal(filterMetricRows(rows,{...scope,taskId:'same'}).length,0);assert.equal(metricSummary(rows,'net').known,null);assert.equal(metricSummary(rows,'cachedInput').known,0);const mcp=metricRows(report,'mcp');assert.equal(mcp[0].calls,1);assert.equal(mcp[0].date,'2026-01-02');assert.equal(localDate('2026-01-01T20:00:00Z'),'2026-01-02');assert.equal(commonCompletedDate(report),'2026-01-02');});
test('safe rendering and safe manager links',()=>{assert.equal(managerUrl('a" onclick="evil'),null);assert.equal(managerUrl('manager-a'),'codex://threads/manager-a');assert.equal(escapeHtml('<&'), '&lt;&amp;');assert.doesNotMatch(renderExecutionDetails(report,scope,state),/<script>test/);assert.match(renderExecutionDetails(report,scope,state),/&lt;script&gt;/);assert.match(renderMetrics(report,{...scope,taskId:'same'},state,'tokens'),/不能推算任务用量/);});
test('watchdog real retained-team contract separates delivery/response/acceptance',()=>{const html=renderWatchdog({teams:[{teamId:'a',name:'Alpha',coverage:{status:'covered'},heartbeat:{at:'2026-01-02T00:00:00Z',servicePhase:'running',live:'unknown'},inspection:{status:'checked'},current:{active:0,pending:0},cumulative:{checks:1,confirmedDelivery:0},reminders:[{at:'2026-01-02T00:00:00Z',taskId:'same',outcome:'queued',delivery:{status:'unknown'},response:{status:'unknown'},acceptance:{status:'approved'}}]}]},scope,state);assert.match(html,/已送达、响应和业务验收互不替代/);assert.match(html,/approved/);assert.match(html,/queued/);assert.match(html,/实时存活 unknown/);});
function fakeDocument(){const listeners=new Map(),els=new Map();for(const id of ['teams','views','task','role','date','all-dates','role-label','date-label','task-label','common-range','stamp','content','refresh','auto-refresh','notice','clear','filters'])els.set(id,{innerHTML:'',textContent:'',value:'',disabled:false,hidden:false,classList:{toggle(){}},setAttribute(){},addEventListener(type,cb){listeners.set(id+':'+type,cb);}});return {hidden:false,getElementById:id=>els.get(id),addEventListener(type,cb){listeners.set('doc:'+type,cb);},listeners,els};}
test('real entry interactions preserve bearer fragment, team scope, dates, view and refresh selection',async()=>{const doc=fakeDocument(),calls=[];let resolveRead;const app=createWorkbench({document:doc,location:{hash:'#token=secret'},autoRefresh:false,fetch:async(url,options)=>{calls.push({url,options});return {ok:true,json:async()=>url.startsWith('/api/workbench/watchdog')?{teams:[]}:structuredClone(report)};}});await app.refresh();assert.equal(app.state.dateMode,'all');assert.equal(app.state.from,'');assert.equal(app.state.to,'');assert.equal(calls[0].options.headers.Authorization,'Bearer secret');function click(dataset){doc.listeners.get('doc:click')({target:{closest:()=>({dataset,disabled:false})}});}doc.els.get('task').value=JSON.stringify(['b','same']);doc.listeners.get('task:change')();assert.equal(app.state.teamId,'b');assert.equal(app.state.taskId,'same');click({view:'tokens'});assert.equal(app.state.taskId,'same');assert.match(doc.els.get('content').innerHTML,/不能推算任务用量/);click({view:'timeline'});assert.equal(app.state.teamId,'b');assert.doesNotMatch(doc.els.get('content').innerHTML,/&lt;script&gt;/);await app.refresh();assert.equal(app.state.view,'timeline');assert.equal(app.state.taskId,'same');click({metric:'mcp',team:'a'});assert.equal(app.state.teamId,'a');assert.equal(app.state.taskId,'');assert.equal(app.state.view,'mcp');click({watchTask:'same',team:'a'});await new Promise(r=>setTimeout(r,0));assert.equal(calls.at(-1).url,'/api/workbench/watchdog?teamId=a&taskId=same');app.destroy();});
test('auth failure is explicit and obsolete snapshot data and links are cleared',async()=>{const doc=fakeDocument();let fail=false;const app=createWorkbench({document:doc,location:{hash:''},autoRefresh:false,fetch:async()=>fail?{ok:false,status:401}:{ok:true,json:async()=>report}});await app.refresh();fail=true;await app.refresh();assert.equal(app.state.data.teams.length,2);assert.match(doc.els.get('notice').textContent,/访问未授权/);assert.match(doc.els.get('notice').textContent,/没有可用/);assert.ok(app.state.data.teams.every(t=>t.managerThreadId===null&&t.tasks.length===0));});
test('safe external assets match server static routes and carry no private snapshot',async()=>{const html=await readFile(new URL('../src/team-workbench.html',import.meta.url),'utf8');assert.match(html,/\.\/team-workbench.css/);assert.match(html,/\.\/team-workbench-client.mjs/);assert.doesNotMatch(html,/application\/json|Bearer |C:\\|firmware|release-team/);});

test('visible-only auto refresh can pause and merges overlapping refreshes without resetting page',async()=>{const doc=fakeDocument(),originalInterval=globalThis.setInterval,originalClear=globalThis.clearInterval;let tick,reads=0,release;globalThis.setInterval=fn=>{tick=fn;return 123;};globalThis.clearInterval=()=>{};try{const app=createWorkbench({document:doc,location:{hash:'#token=secret'},fetch:async()=>{reads++;await new Promise(r=>{release=r;});return {ok:true,json:async()=>report};}});const first=app.refresh();tick();assert.equal(reads,1);release();await first;app.state.page=3;doc.hidden=true;tick();assert.equal(reads,1);doc.hidden=false;doc.listeners.get('auto-refresh:click')();tick();assert.equal(reads,1);doc.listeners.get('auto-refresh:click')();tick();assert.equal(reads,2);release();await new Promise(r=>setTimeout(r,0));assert.equal(app.state.page,3);app.destroy();}finally{globalThis.setInterval=originalInterval;globalThis.clearInterval=originalClear;}});
test('real HTTP workbench response reaches client, actual daily projection stays unknown at task scope',async t=>{const {mkdtemp,writeFile,rm}=await import('node:fs/promises');const {fileURLToPath}=await import('node:url');const {join}=await import('node:path');const {demoState}=await import('../src/demo.mjs');const {buildDailyView}=await import('../src/metrics-daily-export.mjs');const {startTeamWorkbench}=await import('../src/team-workbench-server.mjs');const dir=await mkdtemp(join(fileURLToPath(new URL('./',import.meta.url)),'.workbench-client-'));const state=demoState(),path=join(dir,'state.json'),metrics=join(dir,'metrics.json'),manifest=join(dir,'manifest.json');await writeFile(path,JSON.stringify(state));await writeFile(metrics,JSON.stringify(buildDailyView(state,{schemaVersion:1,teamId:state.team.id,records:[],links:[],diagnostics:[]},{from:'2026-09-05',to:'2026-09-05',asOf:'2026-09-05T23:00:00.000Z'})));await writeFile(manifest,JSON.stringify({schemaVersion:1,teams:[{teamId:state.team.id,name:'Generated integration team',statePath:path,metricsReportPath:metrics}]}));const service=await startTeamWorkbench({manifestPath:manifest,port:0,read:async()=>state});t.after(async()=>{await service.close();await rm(dir,{recursive:true,force:true});});const doc=fakeDocument(),app=createWorkbench({document:doc,location:new URL(service.url),autoRefresh:false,fetch:async(url,options)=>{try{return await fetch(service.origin+url,options);}catch(error){throw new Error(error.message+' '+error.cause?.code+' '+error.cause?.message);}}});await app.refresh();assert.ok(app.state.data.teams.length,doc.els.get('notice').textContent);assert.equal(app.state.data.teams[0].available,true);assert.equal(app.state.data.teams[0].sources.metrics.status,'not_loaded');assert.match(doc.els.get('content').innerHTML,/打开 Manager/);doc.listeners.get('doc:click')({target:{closest:()=>({disabled:false,dataset:{view:'tokens'}})}});await app.loadDetails();assert.equal(metricRows(app.state.data,'tokens')[0].total.known,null);assert.match(doc.els.get('content').innerHTML,/总 Token/);assert.match(doc.els.get('content').innerHTML,/未知/);app.state.taskId='T-1';app.state.teamId=state.team.id;app.render();assert.match(doc.els.get('content').innerHTML,/不能推算任务用量/);});

test('default overview shows Manager user goals and no Worker task names or large hidden dropdown',async()=>{const doc=fakeDocument();const data=structuredClone(report);data.teams[0].managerReport={status:'ready',goals:[{id:'g1',title:'用户原始目标 A',userRequest:'原始要求 A',status:'active',updatedAt:'2026-01-02T00:00:00Z',counts:{approved:90,total:110,cancelled:10,denominator:100},current:['交付下一批成果'],recentCompleted:['完成可核对的里程碑'],blockers:['需要测试环境'],decisions:['确认范围'],roundIds:['r1','r2'],taskIds:['same'],stale:false},{id:'g2',title:'用户原始目标 B',status:'paused',counts:null,current:[],recentCompleted:[],blockers:[],decisions:[],stale:false}]};const app=createWorkbench({document:doc,location:{hash:''},autoRefresh:false,fetch:async()=>({ok:true,json:async()=>data})});await app.refresh();const html=doc.els.get('content').innerHTML;assert.match(html,/用户原始目标 A/);assert.match(html,/用户原始目标 B/);assert.match(html,/90%/);assert.match(html,/下一步/);assert.match(html,/确认范围/);assert.doesNotMatch(html,/&lt;script&gt;test|Other team task/);assert.equal(doc.els.get('task-label').hidden,true);assert.doesNotMatch(doc.els.get('task').innerHTML,/same/);doc.listeners.get('doc:click')({target:{closest:()=>({dataset:{executionTeam:'a'},disabled:false})}});assert.equal(app.state.executionDetails,true);assert.equal(doc.els.get('task-label').hidden,false);assert.match(doc.els.get('content').innerHTML,/&lt;script&gt;test/);doc.listeners.get('doc:click')({target:{closest:()=>({dataset:{goalOverview:'true'},disabled:false})}});assert.equal(doc.els.get('task-label').hidden,true);});
function overviewChoices(html) {
 return [...html.matchAll(/data-overview-select="([^"]+)"/g)].map(match=>match[1].replace(/&quot;/g,'"').replace(/&amp;/g,'&')).map(value=>({value,parts:JSON.parse(value)}));
}
function clickOverview(doc,value) {
 doc.listeners.get('doc:click')({target:{closest:()=>({dataset:{overviewSelect:value},disabled:false})}});
}
test('round fallback and dated historical reports never promote task names to original user goals',async()=>{
 const data=structuredClone(report);
 data.teams[0].rounds={open:[{id:'r1',title:'真实台账轮次',status:'open',openedAt:'2026-01-01T00:00:00Z',counts:{approved:2,total:4,cancelled:1}}],recentClosed:[]};
 data.teams[0].managerReport={status:'ready',goals:[{id:'old',title:'较早原始目标',userRequest:'旧原始要求',updatedAt:'2026-01-01T00:00:00Z',stale:true,bindingCurrent:false,roundIds:['r1'],current:[],recentCompleted:[],blockers:[],decisions:[]}]};
 const doc=fakeDocument();const app=createWorkbench({document:doc,location:{hash:''},autoRefresh:false,fetch:async()=>({ok:true,json:async()=>data})});
 await app.refresh();let html=doc.els.get('content').innerHTML;
 assert.match(html,/台账轮次 · 并非用户原始目标/);assert.match(html,/真实台账轮次/);assert.match(html,/67%/);
 assert.match(html,/<details class="old-reports"[^>]*><summary>历史目标汇报/);
 assert.match(html,/aria-label="选中工作详情"/);assert.doesNotMatch(html,/旧原始要求/);
 const historical=overviewChoices(html).find(choice=>choice.parts[1]==='history');assert.ok(historical);
 clickOverview(doc,historical.value);html=doc.els.get('content').innerHTML;
 const detail=html.slice(html.indexOf('<section class="overview-detail'));
 assert.match(detail,/旧原始要求/);assert.match(detail,/旧汇报，需由 Manager 核实当前进展/);assert.match(detail,/时间与证据/);assert.match(detail,/2026\/01\/01/);assert.match(detail,/关联台账轮次：r1/);
 assert.doesNotMatch(html,/&lt;script&gt;test/);assert.equal(goalProgress({counts:null}).percentage,null);assert.equal(goalProgress({counts:{approved:0,total:1,cancelled:1}}).percentage,null);
});

test('latest shared complete contiguous range; explicit no intersection and all-record/day switch',async()=>{const data=structuredClone(report);for(const team of data.teams)team.metrics.days=['2026-01-01','2026-01-02','2026-01-03','2026-01-04'].map(date=>({date,byRole:[]}));assert.deepEqual(commonCompletedRange(data),{from:'2026-01-01',to:'2026-01-03'});data.teams[1].metrics.days=[{date:'2026-01-01'},{date:'2026-01-03'}];assert.deepEqual(commonCompletedRange(data),{from:'2026-01-03',to:'2026-01-03'});data.teams[1].metrics.days=[];assert.equal(commonCompletedRange(data),null);const html=renderMetrics(data,{...scope,teamId:'',dateMode:'common',from:'',to:''},state,'tokens');assert.match(html,/无共同完整区间/);assert.match(html,/请选择单队、某天或全记录/);assert.doesNotMatch(html,/<meter/);const doc=fakeDocument(),app=createWorkbench({document:doc,location:{hash:''},autoRefresh:false,fetch:async()=>({ok:true,json:async()=>report})});await app.refresh();doc.listeners.get('all-dates:click')();assert.equal(app.state.dateMode,'all');assert.equal(app.state.from,'');doc.els.get('date').value='2026-01-01';doc.listeners.get('date:change')();assert.equal(app.state.dateMode,'day');doc.listeners.get('common-range:click')();assert.equal(app.state.dateMode,'common');assert.equal(app.state.from,'2026-01-02');});
test('actual HTTP Manager report multi-goal projection and rounds render without worker leakage',async t=>{const {mkdtemp,writeFile,rm}=await import('node:fs/promises');const {fileURLToPath}=await import('node:url');const {join}=await import('node:path');const {demoState}=await import('../src/demo.mjs');const {upsertWorkbenchManagerReport}=await import('../src/team-workbench-report.mjs');const {startTeamWorkbench}=await import('../src/team-workbench-server.mjs');const dir=await mkdtemp(join(fileURLToPath(new URL('./',import.meta.url)),'.workbench-client-'));const state=demoState(),statePath=join(dir,'state.json'),managerReportPath=join(dir,'manager-report.json'),manifestPath=join(dir,'manifest.json');await writeFile(statePath,JSON.stringify(state));await writeFile(manifestPath,JSON.stringify({schemaVersion:1,teams:[{teamId:state.team.id,name:'Manager integration',statePath,managerReportPath}]}));const manager=state.members.find(m=>m.role==='Manager');for(const id of ['goal-a','goal-b'])await upsertWorkbenchManagerReport({team:{teamId:state.team.id,statePath,managerReportPath},hostContext:{threadId:manager.binding.threadId,hostId:manager.binding.hostId},request:{team_id:state.team.id,actor_host_id:manager.binding.hostId,actor_thread_id:manager.binding.threadId,reason:'manual',goal:{id,title:'用户目标 '+id,userRequest:'人提出的真实测试目标',status:'active',current:['Manager 明确的下一步'],recentCompleted:['已完成里程碑'],blockers:[],decisions:['用户确认范围'],roundIds:[state.rounds[0].id],taskIds:[]}},read:async()=>state});const service=await startTeamWorkbench({manifestPath,port:0,read:async()=>state});t.after(async()=>{await service.close();await rm(dir,{recursive:true,force:true});});const doc=fakeDocument(),app=createWorkbench({document:doc,location:new URL(service.url),autoRefresh:false,fetch:(url,options)=>fetch(service.origin+url,options)});await app.refresh();assert.equal(app.state.data.teams[0].managerReport.goals.length,2);assert.match(doc.els.get('content').innerHTML,/用户目标 goal-a/);assert.match(doc.els.get('content').innerHTML,/用户目标 goal-b/);assert.match(doc.els.get('content').innerHTML,/Manager 明确的下一步/);assert.match(doc.els.get('content').innerHTML,/用户确认范围/);for(const task of state.tasks)assert.ok(!doc.els.get('content').innerHTML.includes(escapeHtml(task.title)));assert.equal(doc.els.get('task-label').hidden,true);});

test('overview caps open rounds and goals at two visible items and distinguishes unreported blockers',()=>{const data=structuredClone(report);data.teams[0].rounds={open:Array.from({length:11},(_,i)=>({id:'r'+i,title:'轮次 '+i,status:'open',openedAt:new Date(Date.UTC(2026,0,1,i)).toISOString(),counts:{approved:1,total:2,cancelled:0}})),recentClosed:[]};let html=renderOverview(data,scope,{...state,executionDetails:false});assert.match(html,/更多台账轮次（9）/);assert.equal((html.split('<summary>更多台账轮次')[0].match(/round round-summary/g)||[]).length,2);assert.match(html,/卡点与是否需要我决定：未知/);assert.match(html,/项执行中/);data.teams[0].managerReport={status:'ready',goals:Array.from({length:5},(_,i)=>({id:'g'+i,title:'用户目标 '+i,status:'active',current:[],recentCompleted:[],blockers:[],decisions:[],counts:null}))};html=renderOverview(data,scope,{...state,executionDetails:false});assert.match(html,/更多用户目标（3）/);assert.equal((html.split('<summary>更多用户目标')[0].match(/<article class="goal">/g)||[]).length,2);assert.doesNotMatch(html,/<meter[^>]+value="0"/);});

test('updated ledger preserves current-bound report; decisions and blockers stay ahead of fold',()=>{const data=structuredClone(report);data.teams[0].managerReport={status:'ready',goals:Array.from({length:4},(_,i)=>({id:'g'+i,title:'目标 '+i,status:'active',updatedAt:'2026-01-0'+(i+1)+'T00:00:00Z',stale:false,stateAdvanced:true,contentFreshness:'state-advanced',bindingCurrent:true,scopeValid:true,counts:{approved:2,total:3,cancelled:0},current:[],recentCompleted:[],blockers:i===1?['阻塞']:[],decisions:i===0?['必须由用户选择']:[]}))};const html=renderOverview(data,scope,{...state,executionDetails:false});assert.match(html,/台账已有更新/);assert.ok(html.indexOf('必须由用户选择')<html.indexOf('更多用户目标'));const expanded=html.split('<details class="old-reports"><summary>更多用户目标')[0];assert.match(expanded,/目标 0/);assert.match(expanded,/目标 1/);assert.doesNotMatch(html,/历史目标汇报/);});
test('inclusive calendar-date bounds retain first day; report asOf excludes incomplete last day',()=>{const data=structuredClone(report);for(const team of data.teams)team.metrics={from:'2026-01-01',to:'2026-01-04',asOf:'2026-01-04T04:00:00.000Z',timeZone:'Asia/Shanghai',days:['2026-01-01','2026-01-02','2026-01-03','2026-01-04'].map(date=>({date}))};data.asOf='2026-01-06T00:00:00Z';assert.deepEqual(commonCompletedRange(data),{from:'2026-01-01',to:'2026-01-03'});for(const team of data.teams)team.metrics.asOf='2026-01-04T16:00:00.000Z';assert.deepEqual(commonCompletedRange(data),{from:'2026-01-01',to:'2026-01-04'});});

test('actual daily format preserves September 7 and all 61346579 observed first-day tokens',()=>{
 const endings=['2026-10-08','2026-09-28','2026-09-16'];const firstDayValues=[20000000,20000000,21346579];
 const data={asOf:'2026-11-30T00:00:00.000Z',teams:endings.map((to,index)=>{const days=[];for(let at=Date.parse('2026-09-07T00:00:00Z');at<=Date.parse(to+'T00:00:00Z');at+=86400000){const date=new Date(at).toISOString().slice(0,10);days.push({date,byRole:[{role:'Manager',metrics:{total:metric(date==='2026-09-07'?firstDayValues[index]:0)}}]});}return {id:'synthetic-'+index,name:'合成队 '+index,metrics:{from:'2026-09-07',to,asOf:to+'T04:00:00.000Z',timeZone:'Asia/Shanghai',days}};})};
 const range=commonCompletedRange(data);assert.deepEqual(range,{from:'2026-09-07',to:'2026-09-15'});const selected=filterMetricRows(metricRows(data,'tokens'),range);assert.equal(metricSummary(selected,'total').known,61346579);assert.equal(selected.filter(row=>row.date==='2026-09-07').length,3);assert.equal(selected.some(row=>row.date==='2026-09-16'),false);
});
test('explicit timestamp bounds still exclude partial first and last days; insufficient interval stays unknown',()=>{
 const data={asOf:'2026-10-01T00:00:00.000Z',teams:[{id:'synthetic',metrics:{from:'2026-09-07T04:00:00.000Z',to:'2026-09-10T04:00:00.000Z',asOf:'2026-09-12T04:00:00.000Z',timeZone:'Asia/Shanghai',days:['2026-09-07','2026-09-08','2026-09-09','2026-09-10'].map(date=>({date}))}}]};
 assert.deepEqual(commonCompletedRange(data),{from:'2026-09-08',to:'2026-09-09'});data.teams[0].metrics.to='2026-09-07T05:00:00.000Z';assert.equal(commonCompletedRange(data),null);data.teams[0].metrics.to='invalid';assert.equal(commonCompletedRange(data),null);
});

test('same goal history versions select distinct dated evidence and survive refresh',async()=>{
 const data=structuredClone(report);data.teams[0].goalReports=[1,2].map(version=>({goalId:'same-goal',version,title:'同一目标',userRequest:'版本 '+version+' 正文',updatedAt:'2026-01-0'+version+'T00:00:00Z',evidence:['版本 '+version+' 证据'],counts:null,current:[],recentCompleted:[],blockers:[],decisions:[]}));
 const doc=fakeDocument();const app=createWorkbench({document:doc,location:{hash:''},autoRefresh:false,fetch:async()=>({ok:true,json:async()=>structuredClone(data)})});await app.refresh();
 const choices=overviewChoices(doc.els.get('content').innerHTML).filter(choice=>choice.parts[1]==='history');assert.equal(choices.length,2);assert.notEqual(choices[0].value,choices[1].value);
 for(const [index,version] of [2,1].entries()){
  clickOverview(doc,choices[index].value);let detail=doc.els.get('content').innerHTML.split('<section class="overview-detail')[1];assert.match(detail,new RegExp('版本 '+version+' 正文'));assert.match(detail,new RegExp('版本 '+version+' 证据'));assert.match(detail,new RegExp('2026/01/0'+version));assert.doesNotMatch(detail,new RegExp('版本 '+(3-version)+' 正文'));assert.equal((detail.match(/<h2>同一目标<\/h2>/g)||[]).length,1);assert.doesNotMatch(detail,/<h3>同一目标<\/h3>/);
  await app.refresh();detail=doc.els.get('content').innerHTML.split('<section class="overview-detail')[1];assert.match(detail,new RegExp('版本 '+version+' 正文'));
 }
});
test('unavailable team never renders zero progress or a fake no-blocker summary',()=>{
 const data={teams:[{id:'missing',name:'未读到的团队',available:false,tasks:[],managerReport:{goals:[]},metrics:null}]};const html=renderOverview(data,{teamId:''},{executionDetails:false});assert.match(html,/团队台账当前不可用/);assert.doesNotMatch(html,/0 项执行中|0 项已验收|>0%|>0 <small>已验收|确认无卡点/);assert.match(html,/未知/);
});

test('keyboard initiated manual refresh returns focus without overriding another focused control',async()=>{
 const doc=fakeDocument();doc.body={};const refresh=doc.els.get('refresh');refresh.focus=()=>{doc.activeElement=refresh;};doc.activeElement=refresh;
 let moveFocusTo=doc.body;const app=createWorkbench({document:doc,location:{hash:''},autoRefresh:false,fetch:async()=>{doc.activeElement=moveFocusTo;return {ok:true,json:async()=>report};}});
 await app.refresh();assert.equal(doc.activeElement,refresh);
 doc.activeElement=refresh;moveFocusTo=doc.els.get('task');await app.refresh();assert.equal(doc.activeElement,moveFocusTo);
});

function availabilityFixture(flags, timeoutIndexes = []) {
 return {asOf:'2026-12-01T00:00:00.000Z',teams:flags.map((available,index)=>({id:'status-team-'+index,name:'合成队 '+index,available,tasks:[],metrics:null,rounds:{open:[],recentClosed:[]},managerReport:{goals:[{id:'goal-'+index,title:'既有目标',userRequest:'旧报中的实时确认不能冒充当前事实',status:'active',current:['旧报实时确认'],recentCompleted:['旧报实时验收'],blockers:[],decisions:['旧报实时决定'],counts:{approved:99,total:100,cancelled:0}}]},sources:{state:{reason:timeoutIndexes.includes(index)?'timeout':'unavailable'}}}))};
}
test('all unavailable reports no remaining healthy teams and safely explains registry read timeout',async()=>{
 const doc=fakeDocument(),data=availabilityFixture([false,false,false],[0,1,2]);const app=createWorkbench({document:doc,location:{hash:''},autoRefresh:false,fetch:async()=>({ok:true,json:async()=>data})});await app.refresh();
 const notice=doc.els.get('notice').textContent;assert.match(notice,/全部 3 个团队数据不可用/);assert.match(notice,/当前无法确认团队进展/);assert.match(notice,/登记读取超时（3 个团队）/);assert.doesNotMatch(notice,/部分团队|其余团队|3\/3 个团队可用/);
 const html=doc.els.get('content').innerHTML;assert.doesNotMatch(html,/旧报实时确认|旧报实时验收|旧报实时决定|99%/);assert.match(html,/团队台账当前不可用/);
});
test('partial availability states exact healthy and unavailable counts without exposing arbitrary source reasons',async()=>{
 const data=availabilityFixture([true,false,false],[1]);data.teams[2].sources.state.reason='Bearer PRIVATE_TOKEN C:/private/state.json';const doc=fakeDocument();const app=createWorkbench({document:doc,location:{hash:''},autoRefresh:false,fetch:async()=>({ok:true,json:async()=>data})});await app.refresh();
 const notice=doc.els.get('notice').textContent;assert.match(notice,/1\/3 个团队可用；2 个团队数据不可用/);assert.match(notice,/登记读取超时（1 个团队）/);assert.doesNotMatch(notice,/全部 3|PRIVATE_TOKEN|private\/state/);
});
test('one successful refresh replaces all-unavailable warning with fully recovered counts and retains scope',async()=>{
 const doc=fakeDocument();let data=availabilityFixture([false,false,false],[0,1,2]);const app=createWorkbench({document:doc,location:{hash:''},autoRefresh:false,fetch:async()=>({ok:true,json:async()=>structuredClone(data)})});await app.refresh();assert.match(doc.els.get('notice').textContent,/全部 3/);
 app.state.teamId='status-team-1';app.state.view='overview';data=availabilityFixture([true,true,true]);data.asOf='2026-12-01T00:01:00.000Z';await app.refresh();assert.match(doc.els.get('notice').textContent,/3 个团队可用/);assert.doesNotMatch(doc.els.get('notice').textContent,/不可用|超时/);assert.equal(app.state.teamId,'status-team-1');assert.equal(app.state.data.asOf,data.asOf);assert.match(doc.els.get('content').innerHTML,/旧报实时验收/);
});
test('empty team configuration and initial transport failure do not claim a prior usable snapshot',async()=>{
 const doc=fakeDocument();let failure=false;const app=createWorkbench({document:doc,location:{hash:''},autoRefresh:false,fetch:async()=>failure?{ok:false,status:503}:{ok:true,json:async()=>({asOf:'2026-12-01T00:00:00.000Z',teams:[]})}});await app.refresh();assert.equal(doc.els.get('notice').textContent,'尚未配置团队。');failure=true;await app.refresh();assert.match(doc.els.get('notice').textContent,/当前没有可用的团队快照/);assert.doesNotMatch(doc.els.get('notice').textContent,/保留上次成功/);
});

test('compact layout uses a single header for title, status, timestamp and refresh controls',async()=>{
 const html=await readFile(new URL('../src/team-workbench.html',import.meta.url),'utf8');
 const header=html.match(/<header[^>]*id="toolbar"[\s\S]*?<\/header>/)?.[0];assert.ok(header);
 for(const id of ['notice','stamp','refresh','auto-refresh'])assert.match(header,new RegExp('id="'+id+'"'));
 assert.equal((html.match(/<h1\b/g)||[]).length,1);assert.doesNotMatch(html,/class="top"|class="intro"|class="readonly"|class="place"/);
});
test('decision layout defaults to native collapsed disclosure and retains complete escaped content',()=>{
 const data=structuredClone(report);data.teams[0].managerReport={goals:[{id:'layout-goal',title:'布局验证目标',status:'active',decisions:['完整决定 <不能省略>'],current:[],recentCompleted:[],blockers:[],counts:null}]};
 const html=renderOverview(data,scope,{...state,executionDetails:false});const disclosure=html.match(/<details class="goal-decisions"[^>]*>/)?.[0];assert.ok(disclosure);assert.match(disclosure,/data-fold-key="goal-decisions"/);assert.doesNotMatch(disclosure,/\bopen(?:\s|=|>)/);assert.match(html,/<summary><span>待我决定<\/span><strong>1<\/strong>/);assert.match(html,/完整决定 &lt;不能省略&gt;/);assert.doesNotMatch(html,/我的团队在推进什么|以 Manager 面向用户维护的目标与汇报为准/);
});
test('detail layout folds original request and counting rules while keeping actual work and blockers readable',()=>{
 const data=structuredClone(report);data.teams[0].managerReport={goals:[{id:'layout-detail',title:'布局详情',userRequest:'原始目标完整正文',status:'active',current:['真实下一步'],recentCompleted:['真实最近完成'],blockers:['真实卡点'],decisions:[],counts:{approved:1,total:2,cancelled:0}}]};
 const html=renderOverview(data,scope,{...state,executionDetails:false});const detail=html.split('<section class="overview-detail')[1];assert.ok(detail);assert.match(detail,/<details class="goal-origin"[^>]*><summary>原始目标<\/summary><p class="goal-intent">原始目标完整正文/);assert.match(detail,/<details class="metric-definition"><summary>子项进度口径/);assert.ok(detail.indexOf('真实最近完成')<detail.indexOf('class="metric-definition"'));assert.ok(detail.indexOf('真实卡点')<detail.indexOf('class="metric-definition"'));assert.match(detail,/真实下一步/);
});
test('status presentation marks warnings distinctly without changing or loading their text',()=>{
 const doc=fakeDocument(),attributes=new Map();const notice=doc.els.get('notice');notice.setAttribute=(key,value)=>attributes.set('notice:'+key,value);doc.els.set('toolbar',{setAttribute:(key,value)=>attributes.set('toolbar:'+key,value)});let reads=0;
 const app=createWorkbench({document:doc,location:{hash:''},autoRefresh:false,fetch:async()=>{reads++;throw new Error('must not load');}});
 notice.textContent='全部 3 个团队数据不可用；登记读取超时。';app.render();assert.equal(attributes.get('notice:data-tone'),'warning');assert.equal(attributes.get('toolbar:data-notice-tone'),'warning');assert.equal(attributes.get('notice:title'),notice.textContent);
 notice.textContent='已读取快照 · 3/3 个团队可用。';app.render();assert.equal(attributes.get('notice:data-tone'),'normal');assert.equal(reads,0);app.destroy();
});


function progressiveTeam(team, version=1) {
  return {...structuredClone(team),projection:'overview',sourceVersion:version,registryRevision:null,verifiedAt:'2026-01-04T00:00:00Z',
    metrics:null,tasks:team.tasks.map(t=>({...t,events:[],timeline:undefined})),
    managerReport:{status:'not_configured',goals:[]},
    rounds:{open:[{id:'round-'+team.id,title:'真实轮次 '+team.id,status:'open',openedAt:'2026-01-01T00:00:00Z',counts:{approved:1,total:2,cancelled:0,denominator:2}}],recentClosed:[]},
    sources:{state:{status:'ready'},metrics:{status:'not_loaded'},timeline:{status:'not_loaded'}}};
}
const jsonResponse=value=>({ok:true,json:async()=>structuredClone(value)});

test('first verified business team renders before remaining teams without eager detail reads or selection reset',async()=>{
  const doc=fakeDocument(),calls=[];let releaseB;
  const delayedB=new Promise(ok=>releaseB=ok);
  const app=createWorkbench({document:doc,location:{hash:'#token=secret'},autoRefresh:false,fetch:async url=>{
    calls.push(url);
    if(url==='/api/workbench/identity')return jsonResponse({schemaVersion:1,teamIds:['a','b']});
    const id=new URL(url,'http://local').searchParams.get('teamId');
    if(id==='b')await delayedB;
    return jsonResponse({asOf:report.asOf,teams:[progressiveTeam(report.teams.find(t=>t.id===id))]});
  }});
  const refreshing=app.refresh();
  try{
    await new Promise(ok=>setTimeout(ok,0));
    assert.equal(app.state.data.teams[0].available,true);
    assert.match(doc.els.get('content').innerHTML,/真实轮次 a/);
    assert.equal(app.state.data.teams[1].loading,true);
    assert.equal(app.state.data.teams[1].available,null);
    assert.equal(app.state.data.teams[1].managerThreadId,null);
    assert.equal(app.state.data.loading,true);
    assert.equal(calls.some(url=>url.startsWith('/api/workbench/details')),false);
    const first=overviewChoices(doc.els.get('content').innerHTML).find(c=>c.parts[0]==='a');assert.ok(first);
    clickOverview(doc,first.value);
    releaseB();await refreshing;
    assert.equal(app.state.overviewSelection,first.value);
    assert.equal(app.state.data.teams[1].available,true);
    assert.equal(app.state.data.loading,false);
    assert.equal(app.state.data.teams[0].sources.metrics.status,'not_loaded');
  }finally{releaseB();app.destroy();}
});

test('details load only on demand and old detail responses cannot overwrite a refreshed verified team',async()=>{
  const doc=fakeDocument(),calls=[];let version=1,releaseOld;
  const oldDetail=new Promise(ok=>releaseOld=ok);
  const app=createWorkbench({document:doc,location:{hash:''},autoRefresh:false,fetch:async url=>{
    calls.push(url);
    if(url==='/api/workbench/identity')return jsonResponse({schemaVersion:1,teamIds:['a']});
    const projection=url.startsWith('/api/workbench/details')?'metrics':'overview';
    const current=progressiveTeam(report.teams[0],version);
    if(projection==='metrics'){
      await oldDetail;current.projection='metrics';current.metrics=structuredClone(report.teams[0].metrics);current.sources.metrics={status:'ready'};
    }
    return jsonResponse({asOf:report.asOf,teams:[current]});
  }});
  await app.refresh();assert.equal(calls.length,2);assert.equal(app.state.data.teams[0].metrics,null);
  app.state.view='tokens';const pending=app.loadDetails();await new Promise(ok=>setTimeout(ok,0));
  assert.equal(calls.filter(u=>u.startsWith('/api/workbench/details')).length,1);
  app.state.view='overview';version=2;await app.refresh();
  releaseOld();await pending;
  assert.equal(app.state.data.teams[0].sourceVersion,2);
  assert.equal(app.state.data.teams[0].metrics,null);
  assert.deepEqual(app.state.data.teams[0].loadedViews,['overview']);
  assert.equal(app.state.data.teams[0].managerThreadId,'manager-a');
  app.destroy();
});

test('leaving Watchdog and refreshing invalidates a late prior-scope Watchdog response',async()=>{
  const doc=fakeDocument();let releaseWatch;
  const oldWatch=new Promise(ok=>releaseWatch=ok);
  const app=createWorkbench({document:doc,location:{hash:''},autoRefresh:false,fetch:async url=>{
    if(url==='/api/workbench/identity')return jsonResponse({schemaVersion:1,teamIds:['a']});
    if(url.startsWith('/api/workbench/watchdog')){await oldWatch;return jsonResponse({teams:[{teamId:'foreign-old-scope'}]});}
    return jsonResponse({asOf:report.asOf,teams:[progressiveTeam(report.teams[0])]});
  }});
  await app.refresh();
  doc.listeners.get('doc:click')({target:{closest:()=>({disabled:false,dataset:{view:'watchdog'}})}});
  await new Promise(ok=>setTimeout(ok,0));
  doc.listeners.get('doc:click')({target:{closest:()=>({disabled:false,dataset:{view:'overview'}})}});
  await app.refresh();releaseWatch();await new Promise(ok=>setTimeout(ok,0));
  assert.equal(app.state.watchdog,null);assert.equal(app.state.view,'overview');app.destroy();
});


test('old identity contract probes one shard and falls back once only for unsupported routes',async()=>{
  const doc=fakeDocument(),calls=[];
  const app=createWorkbench({document:doc,location:{hash:''},autoRefresh:false,fetch:async url=>{
    calls.push(url);if(url==='/api/workbench/identity')return jsonResponse({schemaVersion:1,teamIds:['a','b']});
    if(url.startsWith('/api/workbench/overview'))return {ok:false,status:404};
    assert.equal(url,'/api/workbench');return jsonResponse(report);
  }});
  await app.refresh();assert.equal(calls.filter(u=>u.startsWith('/api/workbench/overview')).length,1);
  assert.equal(calls.filter(u=>u==='/api/workbench').length,1);assert.equal(app.state.data.teams.length,2);
  await app.refresh();assert.equal(calls.filter(u=>u==='/api/workbench').length,2);
  assert.equal(calls.filter(u=>u==='/api/workbench/identity').length,1);app.destroy();
});

test('shard authorization failure never falls back to complete API and displays warning tone',async()=>{
  for(const status of [401,403]){
    const doc=fakeDocument(),calls=[];doc.els.get('notice').setAttribute=function(k,v){this[k]=v;};
    const app=createWorkbench({document:doc,location:{hash:''},autoRefresh:false,fetch:async url=>{
      calls.push(url);return url==='/api/workbench/identity'?jsonResponse({schemaVersion:1,teamIds:['a']}):{ok:false,status};
    }});
    await app.refresh();assert.equal(calls.includes('/api/workbench'),false);
    assert.equal(app.state.data.teams[0].available,false);assert.equal(app.state.data.teams[0].managerThreadId,null);
    assert.equal(doc.els.get('notice')['data-tone'],'warning');app.destroy();
  }
});

test('refresh retains dated verified content and selected item until replacement, then clears failures',async()=>{
  const doc=fakeDocument();let phase=1,release;
  const gate=new Promise(ok=>release=ok);doc.els.get('notice').setAttribute=function(k,v){this[k]=v;};
  const app=createWorkbench({document:doc,location:{hash:''},autoRefresh:false,fetch:async url=>{
    if(url==='/api/workbench/identity')return jsonResponse({schemaVersion:1,teamIds:['a']});
    if(phase===2)await gate;if(phase===3)return {ok:false,status:403};
    return jsonResponse({asOf:report.asOf,teams:[progressiveTeam(report.teams[0],phase)]});
  }});
  await app.refresh();const choice=overviewChoices(doc.els.get('content').innerHTML)[0];clickOverview(doc,choice.value);
  const stamp=doc.els.get('stamp').textContent;phase=2;const updating=app.refresh();await new Promise(ok=>setTimeout(ok,0));
  assert.match(doc.els.get('content').innerHTML,/真实轮次 a/);assert.equal(doc.els.get('stamp').textContent,stamp);
  assert.equal(app.state.data.teams[0].refreshing,true);assert.equal(app.state.data.teams[0].currentVerified,false);
  assert.equal(app.state.overviewSelection,choice.value);release();await updating;
  assert.equal(app.state.data.teams[0].sourceVersion,2);assert.equal(app.state.data.teams[0].currentVerified,true);
  assert.equal(app.state.overviewSelection,choice.value);phase=3;await app.refresh();
  assert.equal(app.state.data.teams[0].managerThreadId,null);assert.deepEqual(app.state.data.teams[0].tasks,[]);
  assert.doesNotMatch(doc.els.get('content').innerHTML,/真实轮次 a/);app.destroy();
});

test('removed teams lose old content and links; incomplete progress is not called verified success',async()=>{
  const doc=fakeDocument();let phase=1,releaseB;const gate=new Promise(ok=>releaseB=ok);
  doc.els.get('notice').setAttribute=function(k,v){this[k]=v;};
  const app=createWorkbench({document:doc,location:{hash:''},autoRefresh:false,fetch:async url=>{
    if(url==='/api/workbench/identity')return jsonResponse({schemaVersion:1,teamIds:phase===3?['b']:['a','b']});
    const id=new URL(url,'http://local').searchParams.get('teamId');
    if(phase===2&&id==='a')return {ok:false,status:503};
    if(phase===2&&id==='b')await gate;
    return jsonResponse({asOf:report.asOf,teams:[progressiveTeam(report.teams.find(t=>t.id===id),phase)]});
  }});
  await app.refresh();phase=2;const updating=app.refresh();await new Promise(ok=>setTimeout(ok,0));
  assert.doesNotMatch(doc.els.get('notice').textContent,/已验证/);assert.equal(doc.els.get('notice')['data-tone'],'warning');
  assert.equal(app.state.data.teams[0].available,false);assert.equal(app.state.data.teams[1].refreshing,true);
  releaseB();await updating;phase=3;await app.refresh();assert.deepEqual(app.state.data.teams.map(t=>t.id),['b']);app.destroy();
});

test('overview and complete API retain identical fallback round priority including expired Worker blockers',async()=>{
  const {demoState}=await import('../src/demo.mjs'),{evolve}=await import('../src/runtime.mjs');
  const {readWorkbenchTeam}=await import('../src/team-workbench-data.mjs');let state=demoState(),n=17;
  const apply=(type,data,actor='manager')=>{state=evolve(state,{id:'parity-'+n,type,actor,at:new Date(Date.UTC(2026,8,5,0,n++)).toISOString(),source:state.team.source,...data},state.version);};
  apply('openRound',{roundId:'second-round',title:'另一个真实轮次'});
  apply('assign',{roundId:'second-round',taskId:'extra',title:'Extra',workerId:'worker-01',required:true,assignedAt:null});
  apply('block',{roundId:'second-round',taskId:'extra',summary:'ordinary blocker'});
  apply('unblock',{roundId:'round-demo',taskId:'T-3',summary:'fixture blocker cleared'});
  apply('reportBlocker',{roundId:'round-demo',taskId:'T-4',summary:'needs user',caller:{hostId:'fixture-host',threadId:'fixture-worker-04'},blocker:{who:'operator',reason:'requires environment',needs:'user choice',evidenceRef:'fixture'}},'worker-04');
  const compare=async()=>{
    const config={teamId:'demo-team',name:'Demo',statePath:'fixture'},options={read:async()=>state};
    const full=await readWorkbenchTeam(config,options),light=await readWorkbenchTeam(config,{...options,projection:'overview'});
    assert.deepEqual(light.tasks.map(t=>t.blocker),full.tasks.map(t=>t.blocker));
    const order=team=>overviewChoices(renderOverview({teams:[team]}, {teamId:''},{page:1})).filter(c=>c.parts[1]==='round').map(c=>c.parts[2]);
    assert.deepEqual(order(light),order(full));return order(light);
  };
  assert.equal((await compare())[0],'round-demo');
  apply('submit',{roundId:'round-demo',taskId:'T-4',summary:'resolved'},'worker-04');
  assert.equal((await compare())[0],'second-round');
});


test('a refreshed overview invalidates previously loaded metrics even when the business version is unchanged',async()=>{
  const doc=fakeDocument();let generation=1,metricReads=0;
  const app=createWorkbench({document:doc,location:{hash:''},autoRefresh:false,fetch:async url=>{
    if(url==='/api/workbench/identity')return jsonResponse({schemaVersion:1,teamIds:['a']});
    const team=progressiveTeam(report.teams[0],1);
    if(url.startsWith('/api/workbench/details')){metricReads++;team.projection='metrics';team.metrics=structuredClone(report.teams[0].metrics);team.metrics.days[0].byRole[0].metrics.total.known=generation*100;team.sources.metrics={status:'ready'};}
    return jsonResponse({asOf:report.asOf,teams:[team]});
  }});
  await app.refresh();app.state.view='tokens';await app.loadDetails();assert.equal(metricRows(app.state.data,'tokens')[0].total.known,100);
  app.state.view='overview';generation=2;await app.refresh();assert.equal(app.state.data.teams[0].metrics,null);assert.deepEqual(app.state.data.teams[0].loadedViews,['overview']);
  app.state.view='tokens';await app.loadDetails();assert.equal(metricRows(app.state.data,'tokens')[0].total.known,200);assert.equal(metricReads,2);app.destroy();
});

test('first loading team has no fake zero, missing-report conclusion or Manager actions',()=>{
 const pending={id:'pending',name:'正在登记的团队',available:null,loading:true,refreshing:true,currentVerified:false,managerThreadId:'unverified-manager',tasks:[],managerReport:{status:'loading',goals:[{id:'unverified',title:'未经验证的旧目标',status:'active',recentCompleted:['未经读取的旧完成结论'],decisions:['未经读取的旧决定'],counts:{approved:0,total:0,cancelled:0}}]},sources:{state:{status:'loading'}}};
 const html=renderOverview({teams:[pending]},{teamId:''},{executionDetails:false});assert.match(html,/正在加载团队数据/);assert.match(html,/尚无已验证快照/);assert.doesNotMatch(html,/0 项执行中|0 项已验收|未收到 Manager|尚无当前 Manager|台账轮次|未经读取|未经验证的旧目标|codex:\/\/threads|查看执行明细|同队 Token|goal-numbers/);
});
test('selecting an unloaded team keeps its detail in loading rather than round fallback',()=>{
 const ready=structuredClone(report.teams[0]);const pending={id:'pending-selected',name:'待加载团队',available:null,loading:true,currentVerified:false,managerThreadId:null,managerReport:{status:'loading',goals:[]},tasks:[]};const html=renderOverview({teams:[ready,pending]},{teamId:''},{executionDetails:false,overviewSelection:JSON.stringify([pending.id,'team',''])});const detail=html.split('<section class="overview-detail')[1].split('</section>')[0];assert.match(detail,/加载中/);assert.match(detail,/尚无已验证快照/);assert.doesNotMatch(detail,/轮次|未收到|Manager|执行中|已验收|codex:\/\/threads|detail-actions/);
});
test('background refresh retains verified facts with an explicit previous-data label',()=>{
 const team={id:'verified-previous',name:'已读团队',available:true,loading:false,refreshing:true,currentVerified:false,managerThreadId:'verified-manager',tasks:[],managerReport:{status:'ready',goals:[{id:'verified-goal',title:'已验证目标',status:'active',updatedAt:'2026-12-01T01:00:00.000Z',recentCompleted:['此前已经验证的完成记录'],blockers:[],current:['此前明确的下一步'],decisions:[],counts:{approved:7,total:10,cancelled:0}}]}};
 let html=renderOverview({teams:[team]},{teamId:''},{executionDetails:false});assert.match(html,/上次已读取的数据 · 刷新中/);assert.match(html,/此前已经验证的完成记录/);assert.match(html,/70%/);assert.match(html,/codex:\/\/threads\/verified-manager/);assert.doesNotMatch(html,/尚无已验证快照/);
 team.refreshing=false;team.currentVerified=true;html=renderOverview({teams:[team]},{teamId:''},{executionDetails:false});assert.doesNotMatch(html,/上次已读取的数据/);assert.match(html,/此前已经验证的完成记录/);
});

test('first verified business item opens and stays selected when an earlier team arrives', () => {
  const team = (id) => ({
    id, name: id, available: true, managerThreadId: id + '-manager', tasks: [],
    managerReport: {goals: [{id: 'goal', title: id + '事项', status: 'active',
      current: [], recentCompleted: [], blockers: [], decisions: [id + '决策']}]},
  });
  const pending = {id: 'alpha', available: null, loading: true};
  const beta = team('beta');
  const scope = {teamId: ''};
  const model = {executionDetails: false};
  const remember = (selection) => { model.overviewSelection = JSON.stringify(selection); };
  let html = renderOverview({teams: [pending, beta]}, scope, model, remember);
  assert.match(html.split('<section class="overview-detail')[1], /<h2>beta事项<\/h2>/);
  assert.deepEqual(JSON.parse(model.overviewSelection), ['beta','goal','goal']);
  assert.match(html, /class="decision-hint">已读团队</);
  html = renderOverview({teams: [team('alpha'), beta]}, scope, model, remember);
  assert.match(html.split('<section class="overview-detail')[1], /<h2>beta事项<\/h2>/);
  assert.match(html, /class="decision-hint">展开查看</);
  beta.refreshing = true;
  beta.currentVerified = false;
  html = renderOverview({teams: [team('alpha'), beta]}, scope, model, remember);
  assert.match(html, /class="decision-hint">含上次简报</);
  assert.match(html, /本轮尚未确认/);
});

test('advertised scoped reads can deliver a later team while the first team is still verifying', async () => {
  const doc = fakeDocument();
  const calls = [];
  let completeA;
  const aReady = new Promise(resolve => { completeA = resolve; });
  const app = createWorkbench({document:doc, location:{hash:''}, autoRefresh:false, fetch:async url => {
    calls.push(url);
    if (url.endsWith('/identity')) return { ...jsonResponse({schemaVersion:1, teamIds:['a','b']}), headers:new Headers({'X-Workbench-Projections':'per-team-v1'}) };
    const teamId = new URL(url,'http://local').searchParams.get('teamId');
    if (teamId === 'a') await aReady;
    return jsonResponse({asOf:report.asOf,teams:[progressiveTeam(report.teams.find(t => t.id === teamId))]});
  }});
  try {
    const pending = app.refresh();
    await new Promise(resolve=>setTimeout(resolve,0));
    assert.equal(calls.filter(url=>url.startsWith('/api/workbench/overview?')).length,2);
    assert.equal(app.state.data.teams.find(t=>t.id==='b').available,true);
    assert.equal(app.state.data.teams.find(t=>t.id==='a').available,null);
    assert.equal(JSON.parse(app.state.overviewSelection)[0], 'b');
    completeA();
    await pending;
  } finally { completeA(); app.destroy(); }
});

test('invalid identity and a missing target do not fall back to a team-wide snapshot',async()=>{
  for (const invalidIdentity of [false,true]) {
    const doc=fakeDocument(),calls=[];
    const app=createWorkbench({document:doc,location:{hash:''},autoRefresh:false,fetch:async url=>{
      calls.push(url);
      if (url.endsWith('/identity')) return jsonResponse({schemaVersion:1,teamIds:invalidIdentity?['a','a']:['a']});
      return {ok:false,status:404,json:async()=>({error:'target_not_found'})};
    }});
    try {
      await app.refresh();
      assert.equal(calls.includes('/api/workbench'),false);
      assert.equal(app.state.data.teams.some(t=>t.available),false);
      assert.doesNotMatch(doc.els.get('teams').innerHTML,/href="codex:/);
    } finally {app.destroy();}
  }
});

test('all-record default, explicit dates, common range, reset and URL restoration agree across views',async()=>{
 const doc=fakeDocument(),location={hash:'#token=secret'},fetcher=async()=>({ok:true,json:async()=>structuredClone(report)});
 const app=createWorkbench({document:doc,location,autoRefresh:false,fetch:fetcher});await app.refresh();assert.equal(app.state.dateMode,'all');
 doc.listeners.get('doc:click')({target:{closest:()=>({dataset:{metric:'tokens',team:'a'},disabled:false})}});assert.equal(app.state.from,'');
 doc.listeners.get('common-range:click')();assert.equal(app.state.dateMode,'common');await app.refresh();assert.equal(app.state.from,'2026-01-02');
 doc.listeners.get('clear:click')();assert.equal(app.state.dateMode,'all');assert.equal(app.state.from,'');assert.equal(app.state.to,'');
 doc.els.get('date').value='2026-01-03';doc.listeners.get('date:change')();assert.match(location.hash,/dateMode=day/);assert.match(location.hash,/token=secret/);
 const doc2=fakeDocument(),restored=createWorkbench({document:doc2,location:{hash:location.hash},autoRefresh:false,fetch:fetcher});await restored.refresh();assert.equal(restored.state.dateMode,'day');assert.equal(restored.state.date,'2026-01-03');
 doc2.listeners.get('doc:click')({target:{closest:()=>({dataset:{metric:'mcp',team:'b'},disabled:false})}});assert.equal(restored.state.date,'2026-01-03');assert.equal(restored.state.from,'');await restored.refresh();assert.equal(restored.state.date,'2026-01-03');
 app.destroy();restored.destroy();
});
