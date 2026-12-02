import test from 'node:test';
import {request} from 'node:http';
import assert from 'node:assert/strict';
import {mkdtemp,writeFile,readFile,rm} from 'node:fs/promises';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {demoState} from '../src/demo.mjs';
import {evolve} from '../src/runtime.mjs';
import {buildDailyView} from '../src/metrics-daily-export.mjs';
import {buildTaskTimeline} from '../src/task-timeline.mjs';
import {startTeamWorkbench} from '../src/team-workbench-server.mjs';
import {readWorkbenchTeam,loadWorkbenchManifest} from '../src/team-workbench-data.mjs';
async function fixture(t){const dir=await mkdtemp(join(tmpdir(),'workbench-'));t.after(()=>rm(dir,{recursive:true,force:true}));const state=demoState();const statePath=join(dir,'state.json');await writeFile(statePath,JSON.stringify(state));const manifestPath=join(dir,'manifest.json');await writeFile(manifestPath,JSON.stringify({schemaVersion:1,teams:[{teamId:'demo-team',name:'Demo',statePath:'state.json'},{teamId:'absent',name:'Missing',statePath:'missing.json'},{teamId:'other',name:'Wrong identity',statePath:'state.json'}]}));return {dir,state,statePath,manifestPath};}
test('localhost authenticated read-only, cross-team isolation, no path/log leakage and dynamic reread',async t=>{
 const x=await fixture(t);const before=await readFile(x.statePath,'utf8');const service=await startTeamWorkbench({manifestPath:x.manifestPath,port:0});t.after(()=>service.close());const token=new URLSearchParams(new URL(service.url).hash.slice(1)).get('token'),headers={Authorization:'Bearer '+token};
 assert.equal((await fetch(service.origin+'/api/workbench')).status,401);assert.equal((await fetch(service.origin+'/api/workbench',{headers:{Authorization:'Bearer incorrect'}})).status,401);assert.equal(await new Promise((ok,bad)=>{const req=request(service.origin+'/api/workbench',{headers:{...headers,Host:'evil.test'}},res=>{res.resume();ok(res.statusCode);});req.on('error',bad);req.end();}),403);assert.equal((await fetch(service.origin+'/state.json',{headers})).status,404);
 assert.equal((await fetch(service.origin+'/api/workbench',{headers:{...headers,Origin:'http://evil.test'}})).status,403);
 assert.equal((await fetch(service.origin+'/api/workbench',{method:'POST',headers})).status,405);
 assert.equal((await fetch(service.origin+'/api/workbench?path=state.json',{headers})).status,400);
 const body=await (await fetch(service.origin+'/api/workbench',{headers})).json();assert.equal(body.teams[0].available,true);assert.deepEqual(body.teams.map(t=>t.tasks.length),[4,0,0]);assert.equal(body.teams[1].metrics,null);assert.equal(body.teams[0].managerThreadId,'fixture-manager');assert.equal(body.teams[0].tasks[0].status,'approved');assert.equal(JSON.stringify(body).includes(x.dir),false);assert.equal(JSON.stringify(body).includes('原子写入测试通过'),false);assert.equal(await readFile(x.statePath,'utf8'),before);
 const next=evolve(x.state,{id:'submit-update',type:'submit',actor:'worker-04',at:'2026-09-05T00:17:00.000Z',source:x.state.team.source,roundId:'round-demo',taskId:'T-4',summary:'cancel fixture'},x.state.version);await writeFile(x.statePath,JSON.stringify(next));const changed=await(await fetch(service.origin+'/api/workbench',{headers})).json();assert.equal(changed.teams[0].tasks[3].status,'submitted');
 await writeFile(x.statePath,'bad json');const missing=await(await fetch(service.origin+'/api/workbench',{headers})).json();assert.equal(missing.teams[0].available,false);
});
test('Watchdog validates exact task ownership before read-only delegate',async t=>{const x=await fixture(t);let reads=0;const service=await startTeamWorkbench({manifestPath:x.manifestPath,port:0,readWatchdog:async ({teamId,taskId})=>{reads++;return {teamId,taskId,status:'fixture'};}});t.after(()=>service.close());const headers={Authorization:'Bearer '+new URLSearchParams(new URL(service.url).hash.slice(1)).get('token')};
 for(const [query,status] of [['?teamId=',400],['?taskId=T-1',400],['?teamId=other&taskId=T-1',503],['?teamId=demo-team&taskId=missing',404],['?teamId=demo-team&teamId=other',400]])assert.equal((await fetch(service.origin+'/api/workbench/watchdog'+query,{headers})).status,status);
 assert.equal(reads,0);assert.equal((await fetch(service.origin+'/api/workbench/watchdog?teamId=demo-team&taskId=T-1',{headers})).status,200);assert.equal(reads,1);
});
test('manifest rejects duplicate teams and binds trusted paths relative to manifest',async t=>{const x=await fixture(t);const m=await loadWorkbenchManifest(x.manifestPath);assert.equal(m.teams[0].statePath,x.statePath);await writeFile(x.manifestPath,JSON.stringify({schemaVersion:1,teams:[m.teams[0],m.teams[0]]}));await assert.rejects(loadWorkbenchManifest(x.manifestPath));});
test('current blocker uses runtime projection and expires after submit',async()=>{let s=demoState();const base={at:'2026-09-05T00:17:00.000Z',source:s.team.source,roundId:'round-demo',taskId:'T-4',actor:'worker-04'};s=evolve(s,{...base,id:'b',type:'reportBlocker',summary:'need operator',caller:{hostId:'fixture-host',threadId:'fixture-worker-04'},blocker:{who:'operator',reason:'credentials',needs:'user input',evidenceRef:'fixture'}},s.version);const config={teamId:s.team.id,name:'Demo',statePath:'unused'},options={read:async()=>s};assert.equal((await readWorkbenchTeam(config,options)).tasks[3].blocker.needsUser,true);s=evolve(s,{...base,id:'submit-last',type:'submit',summary:'ready'},s.version);assert.equal((await readWorkbenchTeam(config,options)).tasks[3].blocker,undefined);});
test('existing daily report preserves unknowns; wrong team auxiliary data isolated; trusted archive exposes intervals only',async t=>{const x=await fixture(t);const metricsReportPath=join(x.dir,'metrics.json'),timelineIndexPath=join(x.dir,'index.json'),reportPath=join(x.dir,'timeline.json');
 const view=buildDailyView(x.state,{schemaVersion:1,teamId:'demo-team',records:[],links:[],diagnostics:[]},{from:'2026-09-05',to:'2026-09-05',asOf:'2026-09-05T23:00:00.000Z'});await writeFile(metricsReportPath,JSON.stringify(view));const report=buildTaskTimeline({teamId:'demo-team',taskId:'T-1'},[]);report.spans=[{kind:'outer-tool-call',startEventId:'a',endEventId:'b',durationMs:1000,completionKnown:true}];report.events=[{eventId:'a',observedAt:'2026-09-05T00:00:00.000Z',tool:'build',role:'Worker',output:'SECRET LOG'},{eventId:'b',observedAt:'2026-09-05T00:00:01.000Z'}];report.gaps=[{kind:'unattributed-log-gap',startEventId:'a',endEventId:'b',durationMs:1000}];await writeFile(reportPath,JSON.stringify(report));await writeFile(timelineIndexPath,JSON.stringify({schemaVersion:1,teamId:'demo-team',reports:[{taskId:'T-1',path:'timeline.json'}]}));
 const config={teamId:'demo-team',name:'Demo',statePath:x.statePath,metricsReportPath,timelineIndexPath};const r=await readWorkbenchTeam(config);assert.equal(r.metrics.days[0].totals.total.known,null);assert.equal(r.metrics.taskTokens,null);assert.equal(r.tasks[0].timeline.tools[0].durationMs,1000);assert.equal(r.tasks[0].timeline.gaps[0].kind,'unattributed-log-gap');assert.equal(JSON.stringify(r).includes('SECRET LOG'),false);
 view.daily.teamId='other';await writeFile(metricsReportPath,JSON.stringify(view));report.taskId='T-2';await writeFile(reportPath,JSON.stringify(report));const wrong=await readWorkbenchTeam(config);assert.equal(wrong.available,true);assert.equal(wrong.metrics,null);assert.equal(wrong.tasks[0].timeline.status,'unavailable');
});

test('validated server metrics preserve daily roles/reasons/outcomes and only explicit existing task association',async t=>{
 const x=await fixture(t),path=join(x.dir,'daily.json');
 const event=(n,extra={})=>({schemaVersion:1,eventId:'00000000-0000-4000-8000-00000000000'+n,startedAt:'2026-09-05T00:00:00.000Z',completedAt:'2026-09-05T00:00:01.000Z',durationMs:1000,tool:'team_context.submit',registryId:'fixture-registry',teamId:'demo-team',memberId:'worker-01',role:'Worker',hostId:'fixture-host',threadId:'fixture-worker-01',memberStatus:'active',identitySource:'registry-at-call-start',reason:'manual',reasonSource:'agent-declared',outcome:'success',errorCode:null,policyRevision:1,runtimeRevision:null,runtimeRevisionSource:'unknown',...extra});
 const events=[event(1,{worker:{action:'submit',taskId:'T-1'}}),event(2),event(3,{worker:{action:'submit',taskId:'foreign-task'}})];
 const view=buildDailyView(x.state,{schemaVersion:1,teamId:'demo-team',records:[],links:[],diagnostics:[]},{from:'2026-09-05',to:'2026-09-05',asOf:'2026-09-05T23:00:00.000Z'},{registryId:'fixture-registry',teamId:'demo-team',sourceKind:'fixture',records:events.map(event=>({event,sourceRefs:['fixture-proof']}))});
 await writeFile(path,JSON.stringify(view));const r=await readWorkbenchTeam({teamId:'demo-team',name:'Demo',statePath:x.statePath,metricsReportPath:path});assert.deepEqual(r.metrics.mcp.calls.map(c=>c.taskId),['T-1',null,null]);assert.equal(r.metrics.mcp.unattributedCalls,2);assert.equal(r.metrics.days[0].mcp.byReason.manual,3);assert.equal(r.metrics.days[0].mcp.byOutcome.success,3);assert.equal(r.metrics.mcp.calls[0].durationMs,1000);assert.equal(r.metrics.coverage,'unverified');assert.equal(r.metrics.days[0].totals.total.known,null);
 view.serverMcp.sourceKind='untrusted';await writeFile(path,JSON.stringify(view));assert.equal((await readWorkbenchTeam({teamId:'demo-team',name:'Demo',statePath:x.statePath,metricsReportPath:path})).metrics,null);view.serverMcp.sourceKind='fixture';view.serverMcp.teamId='foreign';await writeFile(path,JSON.stringify(view));const foreign=await readWorkbenchTeam({teamId:'demo-team',name:'Demo',statePath:x.statePath,metricsReportPath:path});assert.equal(foreign.metrics,null);assert.equal(foreign.sources.metrics.status,'unavailable');assert.equal(foreign.sources.state.status,'ready');
});

test('CLI starts reusable service with explicit port and serves only fixed assets',async t=>{
 const x=await fixture(t),{run}=await import('../src/cli.mjs');const output=[];const service=await run(['workbench-serve',x.manifestPath,'--port','0'],v=>output.push(v));t.after(()=>service.close());assert.equal(output[0],service.url);
 for(const path of ['/','/team-workbench-client.mjs','/team-workbench.css']){const r=await fetch(service.origin+path);assert.equal(r.status,200);assert.equal((await r.text()).includes(x.statePath),false);assert.equal(r.headers.get('cache-control'),'no-store');}
 for(const args of [['workbench-serve'],['workbench-serve',x.manifestPath,'--host','0.0.0.0'],['workbench-serve',x.manifestPath,'--port','-1'],['workbench-serve',x.manifestPath,'--port','65536']])await assert.rejects(run(args,()=>{}));
});

test('HTTP rereads independent Manager report while all writes remain local-only',async t=>{
 const x=await fixture(t),managerReportPath=join(x.dir,'manager-report.json');const manifest=JSON.parse(await readFile(x.manifestPath,'utf8'));manifest.teams[0].managerReportPath=managerReportPath;await writeFile(x.manifestPath,JSON.stringify(manifest));const service=await startTeamWorkbench({manifestPath:x.manifestPath,port:0});t.after(()=>service.close());const headers={Authorization:'Bearer '+new URLSearchParams(new URL(service.url).hash.slice(1)).get('token')};const before=await(await fetch(service.origin+'/api/workbench',{headers})).json();assert.equal(before.teams[0].managerReport.status,'missing');assert.equal(before.teams[0].rounds.open.length,1);
 const {upsertWorkbenchManagerReport}=await import('../src/team-workbench-report.mjs');await upsertWorkbenchManagerReport({team:{...manifest.teams[0],statePath:x.statePath},hostContext:{hostId:'fixture-host',threadId:'fixture-manager'},request:{team_id:'demo-team',actor_host_id:'fixture-host',actor_thread_id:'fixture-manager',reason:'manual',goal:{id:'g',title:'用户目标',userRequest:'给我一个可验收的交付结果',status:'active',current:['正在复验'],recentCompleted:['持久化已验收'],blockers:[],decisions:[],roundIds:['round-demo'],taskIds:['T-1']}}});const after=await(await fetch(service.origin+'/api/workbench',{headers})).json();assert.equal(after.teams[0].managerReport.status,'ready');assert.equal(after.teams[0].managerReport.goals[0].counts.total,4);assert.equal(JSON.stringify(after).includes(managerReportPath),false);assert.equal(JSON.stringify(after).includes('actor_host_id'),false);assert.equal((await fetch(service.origin+'/api/workbench',{method:'POST',headers,body:'{}'})).status,405);
});

test('authenticated identity is manifest-only and never reads business data',async t=>{const x=await fixture(t);let reads=0;const service=await startTeamWorkbench({manifestPath:x.manifestPath,port:0,read:async()=>{reads++;throw Error('should not read');}});t.after(()=>service.close());const headers={Authorization:'Bearer '+new URLSearchParams(new URL(service.url).hash.slice(1)).get('token')};assert.equal((await fetch(service.origin+'/api/workbench/identity')).status,401);assert.equal((await fetch(service.origin+'/api/workbench/identity?teamId=demo-team',{headers})).status,400);const response=await fetch(service.origin+'/api/workbench/identity',{headers});assert.equal(response.status,200);assert.deepEqual(await response.json(),{schemaVersion:1,teamIds:['demo-team','absent','other']});assert.equal(reads,0);});


const exporterFailure = (detail) => new Error('Registry exporter failed: private command/path', {
  cause: Object.assign(new Error('private exporter detail'), detail),
});

test('workbench forwards its independent exporter budget with or without configured Python', async () => {
  const options = [];
  for (const pythonExecutable of [undefined, 'fixture-python']) {
    const team = await readWorkbenchTeam({teamId:'demo-team', name:'Demo', statePath:'fixture'}, {
      pythonExecutable,
      read: async (_path, received) => {options.push(received); return demoState();},
    });
    assert.equal(team.available, true);
  }
  assert.deepEqual(options, [{exportTimeout:60_000}, {python:'fixture-python', exportTimeout:60_000}]);
});

test('only confirmed exporter timeout envelopes receive the timeout enum', async () => {
  const cases = [
    [exporterFailure({code:'ETIMEDOUT'}), 'timeout'],
    [exporterFailure({code:null, killed:true, signal:'SIGTERM'}), 'timeout'],
    [exporterFailure({code:null, killed:false, signal:'SIGTERM'}), 'source_unavailable'],
    [exporterFailure({code:null, killed:true, signal:'SIGKILL'}), 'source_unavailable'],
    [exporterFailure({code:'ERR_CHILD_PROCESS_STDIO_MAXBUFFER', killed:true, signal:'SIGTERM'}), 'source_unavailable'],
    [exporterFailure({code:1, killed:false, signal:null}), 'source_unavailable'],
    [exporterFailure({code:'ENOENT'}), 'missing'],
    [Object.assign(new Error('file/network timed out'), {code:'ETIMEDOUT'}), 'source_unavailable'],
    [new Error('Registry export binding mismatch'), 'source_unavailable'],
    [new SyntaxError('private malformed state'), 'source_unavailable'],
  ];
  for (const [error, reason] of cases) {
    const result = await readWorkbenchTeam({teamId:'demo-team', name:'Demo', statePath:'fixture'}, {
      read:async () => {throw error;},
    });
    assert.equal(result.sources.state.reason, reason);
    assert.equal(result.available, false);
    assert.equal(result.managerThreadId, null);
    assert.deepEqual(result.tasks, []);
    assert.equal(JSON.stringify(result).includes('private'), false);
  }
});

test('real execFile timeout remains classified without leaking its command', async () => {
  const {execFile} = await import('node:child_process');
  const {promisify} = await import('node:util');
  const execute = promisify(execFile);
  const result = await readWorkbenchTeam({teamId:'demo-team', name:'Demo', statePath:'fixture'}, {
    exportTimeout:50,
    read:async (_path, options) => {
      try {await execute(process.execPath, ['-e', 'setInterval(()=>{},1000)'], {timeout:options.exportTimeout, windowsHide:true});}
      catch (error) {throw new Error('Registry exporter failed: '+error.message, {cause:error});}
      throw new Error('fixture child must time out');
    },
  });
  assert.equal(result.sources.state.reason, 'timeout');
  assert.equal(JSON.stringify(result).includes('setInterval'), false);
  assert.equal(result.managerThreadId, null);
});

test('overlapping HTTP refreshes share one snapshot and serialize team exports; later refreshes reread', async t => {
  const x = await fixture(t);
  const configured = JSON.parse(await readFile(x.manifestPath, 'utf8'));
  configured.pythonExecutable = 'fixture-python';
  await writeFile(x.manifestPath, JSON.stringify(configured));
  let reads=0, active=0, peak=0, entered, release;
  const firstEntered = new Promise(ok => {entered=ok;});
  const firstGate = new Promise(ok => {release=ok;});
  const service = await startTeamWorkbench({manifestPath:x.manifestPath,port:0,read:async (_path, options) => {
    reads++; active++; peak=Math.max(peak,active);
    assert.equal(options.exportTimeout,60_000);
    assert.equal(options.python,'fixture-python');
    try {
      if(reads===1){entered(); await firstGate;}
      await new Promise(ok=>setTimeout(ok,5));
      return demoState();
    } finally {active--;}
  }});
  t.after(()=>service.close());
  const headers={Authorization:'Bearer '+new URLSearchParams(new URL(service.url).hash.slice(1)).get('token')};
  const requests=Array.from({length:6},()=>fetch(service.origin+'/api/workbench',{headers}).then(r=>r.json()));
  await firstEntered;
  // All six requests can enter while the first exporter is held, without a real exporter delay.
  await new Promise(ok=>setTimeout(ok,30));
  const identity=await fetch(service.origin+'/api/workbench/identity',{headers});
  assert.equal(identity.status,200);
  assert.equal(reads,1);
  release();
  const snapshots=await Promise.all(requests);
  assert.equal(reads,3);
  assert.equal(peak,1);
  for(const value of snapshots)assert.deepEqual(value,snapshots[0]);
  assert.equal(snapshots[0].teams[0].available,true);
  assert.equal(snapshots[0].teams[1].available,false);
  assert.equal(snapshots[0].teams[2].sources.state.reason,'identity_mismatch');
  await fetch(service.origin+'/api/workbench',{headers}).then(r=>r.json());
  assert.equal(reads,6);
  assert.equal(peak,1);
});

test('completed snapshots and identity failures are never reused on subsequent refreshes', async t => {
  const x=await fixture(t);
  const manifest=JSON.parse(await readFile(x.manifestPath,'utf8'));
  manifest.teams=manifest.teams.slice(0,1);
  await writeFile(x.manifestPath,JSON.stringify(manifest));
  let mode='ready',reads=0;
  const service=await startTeamWorkbench({manifestPath:x.manifestPath,port:0,read:async()=>{
    reads++;
    if(mode==='binding')throw new Error('Registry export binding mismatch');
    if(mode==='timeout')throw exporterFailure({code:null,killed:true,signal:'SIGTERM'});
    if(mode==='wrong-team'){const s=demoState();s.team.id='foreign';return s;}
    return demoState();
  }});
  t.after(()=>service.close());
  const headers={Authorization:'Bearer '+new URLSearchParams(new URL(service.url).hash.slice(1)).get('token')};
  const get=async()=> (await (await fetch(service.origin+'/api/workbench',{headers})).json()).teams[0];
  assert.equal((await get()).managerThreadId,'fixture-manager');
  mode='binding';const binding=await get();assert.equal(binding.sources.state.reason,'source_unavailable');assert.equal(binding.managerThreadId,null);
  mode='timeout';const timeout=await get();assert.equal(timeout.sources.state.reason,'timeout');assert.equal(timeout.managerThreadId,null);
  mode='wrong-team';const wrong=await get();assert.equal(wrong.sources.state.reason,'identity_mismatch');assert.equal(wrong.managerThreadId,null);
  mode='ready';assert.equal((await get()).managerThreadId,'fixture-manager');assert.equal(reads,5);
});


test('verified overview skips report/archive data; details and complete API retain their own projections', async t => {
  const x=await fixture(t),metricsPath=join(x.dir,'poison-metrics.json');
  await writeFile(metricsPath,'private invalid report');
  const manifest=JSON.parse(await readFile(x.manifestPath,'utf8'));
  manifest.teams=manifest.teams.slice(0,1);manifest.teams[0].metricsReportPath=metricsPath;
  await writeFile(x.manifestPath,JSON.stringify(manifest));
  const service=await startTeamWorkbench({manifestPath:x.manifestPath,port:0});t.after(()=>service.close());
  const headers={Authorization:'Bearer '+new URLSearchParams(new URL(service.url).hash.slice(1)).get('token')};
  const get=async path=>(await(await fetch(service.origin+path,{headers})).json()).teams[0];
  const overview=await get('/api/workbench/overview?teamId=demo-team');
  assert.equal(overview.available,true);assert.equal(overview.projection,'overview');
  assert.equal(overview.managerThreadId,'fixture-manager');assert.equal(overview.rounds.open[0].counts.total,4);
  assert.equal(overview.metrics,null);assert.equal(overview.sources.metrics.status,'not_loaded');
  assert.equal(overview.sources.timeline.status,'not_loaded');assert.ok(overview.tasks.every(t=>t.events.length===0));
  const tasks=await get('/api/workbench/details?teamId=demo-team&view=tasks');
  assert.ok(tasks.tasks[0].events.length>0);assert.equal(tasks.sources.metrics.status,'not_loaded');
  const metrics=await get('/api/workbench/details?teamId=demo-team&view=metrics');
  assert.equal(metrics.sources.metrics.status,'unavailable');assert.equal(metrics.sources.timeline.status,'not_loaded');
  const full=await get('/api/workbench');assert.equal(full.projection,'full');assert.ok(full.tasks[0].events.length>0);
  assert.equal(JSON.stringify(overview).includes(metricsPath),false);
});

test('new scoped routes enforce authentication, exact team, query schema before any read',async t=>{
  const x=await fixture(t);let reads=0;const service=await startTeamWorkbench({manifestPath:x.manifestPath,port:0,read:async()=>{reads++;return demoState();}});t.after(()=>service.close());
  const headers={Authorization:'Bearer '+new URLSearchParams(new URL(service.url).hash.slice(1)).get('token')};
  assert.equal((await fetch(service.origin+'/api/workbench/overview?teamId=demo-team')).status,401);
  for(const [query,status] of [['/overview',400],['/overview?teamId=',400],['/overview?teamId=missing',404],['/overview?teamId=demo-team&teamId=other',400],['/overview?teamId=demo-team&view=metrics',400],['/details?teamId=demo-team',400],['/details?teamId=demo-team&view=unknown',400]])assert.equal((await fetch(service.origin+'/api/workbench'+query,{headers})).status,status);
  assert.equal(reads,0);
});

test('first verified business overview is returned while another team is still waiting',async t=>{
  const x=await fixture(t),manifest=JSON.parse(await readFile(x.manifestPath,'utf8'));
  manifest.teams=[manifest.teams[0],{teamId:'second-team',name:'Second',statePath:'second.json'}];
  await writeFile(x.manifestPath,JSON.stringify(manifest));
  let releaseSecond,enteredSecond;const gate=new Promise(ok=>releaseSecond=ok),entered=new Promise(ok=>enteredSecond=ok);
  const service=await startTeamWorkbench({manifestPath:x.manifestPath,port:0,read:async path=>{
    const state=demoState();if(path.endsWith('second.json')){enteredSecond();await gate;state.team.id='second-team';}return state;
  }});t.after(()=>service.close());t.after(()=>releaseSecond());
  const headers={Authorization:'Bearer '+new URLSearchParams(new URL(service.url).hash.slice(1)).get('token')};
  const first=fetch(service.origin+'/api/workbench/overview?teamId=demo-team',{headers}).then(r=>r.json());
  const second=fetch(service.origin+'/api/workbench/overview?teamId=second-team',{headers}).then(r=>r.json());
  await entered;const early=await first;
  assert.equal(early.teams[0].available,true);assert.equal(early.teams[0].rounds.open[0].title,'离线演示轮次');
  releaseSecond();assert.equal((await second).teams[0].available,true);
});

test('overview and demanded details share equivalent active identity reads without retaining successful identities',async t=>{
  const x=await fixture(t);let reads=0,release,entered;const gate=new Promise(ok=>release=ok),started=new Promise(ok=>entered=ok);
  const service=await startTeamWorkbench({manifestPath:x.manifestPath,port:0,read:async()=>{reads++;if(reads===1){entered();await gate;}return demoState();}});t.after(()=>service.close());
  const headers={Authorization:'Bearer '+new URLSearchParams(new URL(service.url).hash.slice(1)).get('token')};
  const a=fetch(service.origin+'/api/workbench/overview?teamId=demo-team',{headers}).then(r=>r.json());await started;
  const b=fetch(service.origin+'/api/workbench/details?teamId=demo-team&view=tasks',{headers}).then(r=>r.json());
  await new Promise(ok=>setTimeout(ok,30));release();const results=await Promise.all([a,b]);assert.equal(reads,1);
  assert.equal(results[0].teams[0].projection,'overview');assert.ok(results[1].teams[0].tasks[0].events.length);
  await fetch(service.origin+'/api/workbench/overview?teamId=demo-team',{headers}).then(r=>r.json());assert.equal(reads,2);
});
