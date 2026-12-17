import test from 'node:test';
import assert from 'node:assert/strict';
import {createServer} from 'node:http';
import {readFile,mkdtemp} from 'node:fs/promises';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {pathToFileURL} from 'node:url';

// Explicit opt-in, local synthetic data only. No real registry, logs, or browser profiles.
test('Edge desktop master-detail layout and workbench navigation', {skip:process.env.WORKBENCH_BROWSER_TEST!=='1',timeout:90000},async t=>{
 const {chromium}=await import(pathToFileURL(join(process.env.WORKBENCH_PLAYWRIGHT,'index.mjs')).href);
 const metric=n=>({known:n,knownRecords:n===null?0:1,missingRecords:n===null?1:0});
 const goal={id:'synthetic-goal',title:'完成示例产品目标',userRequest:'合成验收示例：交付一项可验收能力',status:'active',updatedAt:'2026-01-04T01:00:00.000Z',counts:{approved:90,total:110,cancelled:10},current:['完成下一批验证并汇总结果'],recentCompleted:['已完成一批独立验收'],blockers:['等待合成测试环境'],decisions:['请选择下一阶段范围'],roundIds:['synthetic-round'],taskIds:[],stale:false};
 const days=['2026-01-01','2026-01-02','2026-01-03'].map(date=>({date,byRole:[{role:'Manager',metrics:{total:metric(100),net:metric(null),cachedInput:metric(0)}},{role:'Worker',metrics:{total:metric(null),net:metric(null),cachedInput:metric(null)}}]}));
 const data={asOf:'2026-01-04T02:00:00.000Z',teams:Array.from({length:3},(_,i)=>({id:'synthetic-team-'+i,name:['示例甲队','示例乙队','示例丙队'][i],available:true,managerThreadId:'synthetic-manager-'+i,managerReport:i===0?{status:'ready',goals:[goal]}:{status:'not_configured',goals:[]},rounds:{open:Array.from({length:i===1?11:1},(_,j)=>({id:'synthetic-round-'+j,title:'合成轮次 '+j,status:'open',openedAt:'2026-01-01T00:00:00.000Z',counts:{approved:4,total:7,cancelled:1}})),recentClosed:[]},tasks:[{id:'synthetic-task',title:'WORKER_DETAIL_ONLY_'+i,status:'executing',roundId:'synthetic-round',updatedAt:'2026-01-03T01:00:00.000Z',events:[{type:'enqueue',at:'2026-01-01T00:00:00.000Z'},{type:'startTask',at:'2026-01-02T00:00:00.000Z'}]}],metrics:{from:'2025-12-31',to:'2026-01-04',timeZone:'Asia/Shanghai',days,mcp:{calls:[{at:'2026-01-02T00:00:00.000Z',role:'Manager',tool:'synthetic-tool',reason:'manual',result:'success',durationMs:10,taskId:null}]}}}))};
 const watchdog={teams:data.teams.map(team=>({teamId:team.id,name:team.name,status:'available',incidents:[{taskId:'synthetic-task',title:'synthetic-task',firstSeenAt:'2026-01-03T01:00:00.000Z',type:'submission-unhandled',active:true,acceptance:{status:'submitted'},attempts:[]}],coverage:{status:'covered'},heartbeat:{status:'recorded',at:'2026-01-04T01:00:00.000Z',servicePhase:'running',live:'unknown'},inspection:{status:'checked',lastCheckedAt:'2026-01-04T01:00:00.000Z'},current:{active:1,pending:0},cumulative:{checks:10,confirmedDelivery:1},duplicates:{sameTask:0,sameSubmission:0,sameAnomaly:0,sameNativeTurn:0},reminders:[{taskId:'synthetic-task',at:'2026-01-03T01:00:00.000Z',outcome:'queued',delivery:{status:'unknown'},response:{status:'unknown'},acceptance:{status:'unknown'}}]}))};
 let requests=0;
 let legacyReads=0;
 let overviewGate, membersGate;
 const server=createServer(async(req,res)=>{
  const url = new URL(req.url,'http://localhost');
  const path = url.pathname;
  if(path.startsWith('/api/')){
   assert.equal(req.headers.authorization,'Bearer synthetic-browser-token');
   requests++;
   res.setHeader('Content-Type','application/json');
   const id = url.searchParams.get('teamId');
   if(path.endsWith('/identity')){
    res.setHeader('X-Workbench-Projections','per-team-v1');
    return res.end(JSON.stringify({schemaVersion:1,teamIds:data.teams.map(t=>t.id)}));
   }
   if(path.endsWith('/watchdog')) return res.end(JSON.stringify({teams:watchdog.teams.filter(t=>!id||t.teamId===id)}));
   if(path==='/api/workbench'){legacyReads++;return res.end(JSON.stringify(data));}
   assert.ok(path.endsWith('/overview')||path.endsWith('/details'));
   const projection=url.searchParams.get('view')??'overview';
   if(projection==='overview' && id==='synthetic-team-0' && overviewGate) await overviewGate;
   if(projection==='members' && id==='synthetic-team-2' && membersGate) await membersGate;
   const team = data.teams.find(t=>t.id===id);
   assert.ok(team);
   const projected = {
    ...team, projection, sourceVersion:1, registryRevision:1,
    sources:{state:{status:'ready'},metrics:{status:projection==='metrics'?'ready':'not_loaded'},timeline:{status:projection==='timeline'?'ready':'not_loaded'}},
    tasks:projection==='overview'?team.tasks.map(({id,title,status,roundId})=>({id,title,status,roundId})):team.tasks,
    metrics:projection==='metrics'?team.metrics:null,
    ...(projection==='members'?{roster:{days:[['2026-01-01',10,5]],members:[{
      name:'成员'+team.name,role:'Worker',life:'active',days:[['2026-01-01',10,5]],
    }]}}:{}),
   };
   return res.end(JSON.stringify({asOf:data.asOf,teams:[projected]}));
  }
  const file={'/':'team-workbench.html','/team-workbench-client.mjs':'team-workbench-client.mjs','/team-workbench.css':'team-workbench.css','/team-workbench-studio.mjs':'team-workbench-studio.mjs','/team-workbench-members.mjs':'team-workbench-members.mjs','/team-workbench-members.css':'team-workbench-members.css'}[path];if(!file){res.writeHead(404);res.end();return;}res.setHeader('Content-Type',path.endsWith('.mjs')?'text/javascript':path.endsWith('.css')?'text/css':'text/html');res.end(await readFile(new URL('../src/'+file,import.meta.url)));});
 await new Promise(r=>server.listen(0,'127.0.0.1',r));
 let browser;
 t.after(async () => {
  try { await browser?.close(); }
  finally { await new Promise(resolve => { server.close(resolve); server.closeAllConnections(); }); }
 });
 browser=await chromium.launch({channel:'msedge',headless:true});const dir=await mkdtemp(join(tmpdir(),'team-workbench-browser-'));const errors=[];
 for(const width of [980,1280,1360,1440]){
  const page=await browser.newPage({viewport:{width,height:900},deviceScaleFactor:1});page.on('pageerror',error=>errors.push(error.message));let release;
  overviewGate = new Promise(resolve=>{release=resolve;});
  await page.goto('http://127.0.0.1:'+server.address().port+'/#token=synthetic-browser-token');
  const pending = page.locator('.team-goal').first();
  const secondGroup = page.locator('.team-goal').filter({hasText:'示例乙队'});
  const earlyChoice = secondGroup.locator('.overview-row').first();
  let earlyTitle;
  try {
   await earlyChoice.waitFor({timeout:10000}).catch(async err=>{throw Error(err.message+'; partial DOM: '+(await page.locator('#content').innerText()).slice(0,850)+'; errors: '+errors.join(', '));});
   assert.doesNotMatch(await pending.innerText(), /0 项执行中|0 项已验收|未收到 Manager 目标汇报/, 'pending ledger is not zero or missing');
   earlyTitle = await earlyChoice.locator('strong').innerText();
   await earlyChoice.click();
   assert.equal(await page.locator('.detail-banner h2').innerText(),earlyTitle);
  } finally { release(); overviewGate=undefined; }
  await page.locator('#teams a[href="codex://threads/synthetic-manager-0"]').waitFor();
  assert.equal(await page.locator('.detail-banner h2').innerText(),earlyTitle,'late overview preserves chosen task');
  await pending.locator('.overview-row').first().click();
  const decisions = page.locator('.goal-decisions');
  await decisions.locator('summary').click();
  assert.equal(await decisions.locator('li').filter({hasText:goal.decisions[0]}).isVisible(),true);
  await decisions.locator('summary').click();
  assert.equal(await page.locator('.team-goal').count(),3);assert.equal(await page.locator('#task').isVisible(),false);assert.equal(await page.getByText(/WORKER_DETAIL_ONLY/).count(),0);await page.getByText('其他台账轮次（10）',{exact:true}).click();assert.equal(await page.getByText('更多台账轮次（9）').isVisible(),true);assert.equal(await page.getByText('下一步',{exact:true}).first().isVisible(),true);assert.equal(await page.getByText('90%',{exact:true}).isVisible(),true);
  assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),true);
  const detail = page.locator('.overview-detail');
  const groups = page.locator('.team-goals .team-goal');
  const managerTargets = data.teams.map(team => 'codex://threads/' + team.managerThreadId);
  const getLinks = locator => locator.locator('a[href^="codex://threads/"]').evaluateAll(
    links => links.map(link => link.getAttribute('href')),
  );
  assert.deepEqual(await getLinks(page.locator('#teams')), managerTargets);
  assert.deepEqual(await getLinks(groups), managerTargets);
  assert.deepEqual(await getLinks(detail), [managerTargets[0]]);
  assert.deepEqual(new Set(await getLinks(page.locator('body'))), new Set(managerTargets));

  const masterBox = await page.locator('.team-goals').boundingBox();
  const detailBox = await detail.boundingBox();
  assert.ok(masterBox && detailBox);
  assert.ok(masterBox.x + masterBox.width <= detailBox.x, 'detail is to the right of the list at ' + width);
  assert.ok(Math.abs(masterBox.y - detailBox.y) < 2, 'master and detail start on the same row');
  const detailTitle = detail.locator('.detail-banner h2');
  assert.equal(await detailTitle.innerText(), goal.title);
  const secondTeamRow = groups.nth(1).locator('.overview-row').first();
  const roundTitle = await secondTeamRow.locator('strong').innerText();
  await secondTeamRow.click();
  assert.equal(await detailTitle.innerText(), roundTitle);
  assert.equal(await secondTeamRow.getAttribute('aria-current'), 'true');
  assert.equal(await groups.locator('.overview-row[aria-current="true"]').count(), 1);
  assert.deepEqual(await getLinks(detail), [managerTargets[1]]);
  await groups.first().locator('.overview-row').first().click();
  assert.equal(await detailTitle.innerText(), goal.title);
  assert.deepEqual(await getLinks(detail), [managerTargets[0]]);
  const boxes=await page.locator('.team-goal').evaluateAll(nodes=>nodes.map(n=>{const r=n.getBoundingClientRect();return {x:r.x,y:r.y,w:r.width,h:r.height};}));console.log(JSON.stringify({width,boxes,screenshot:join(dir,'overview-'+width+'.png')}));await page.screenshot({path:join(dir,'overview-'+width+'.png'),fullPage:true});
  assert.equal(await page.locator('.team-notes[open]').count(),0,'loading placeholders do not expand hidden team metadata');
  membersGate = new Promise(resolve=>{release=resolve;});
  const memberQuery=page.locator('#members-query');
  try {
    await page.locator('#views [data-view="members"]').click();
    await memberQuery.waitFor({timeout:5000});
    await page.locator('.members-pane [data-days="7"]').click();
    await memberQuery.fill('成员');
  } finally {release(); membersGate=undefined;}
  await page.getByText('成员示例丙队',{exact:true}).first().waitFor({timeout:5000});
  await page.screenshot({path:join(dir,'members-'+width+'.png')});
  await page.locator('#views [data-view="overview"]').click();
  await page.locator('#views [data-view="members"]').click();
  await memberQuery.waitFor({timeout:5000});
  assert.equal(await memberQuery.inputValue(),'成员');
  assert.equal(await page.locator('.members-pane [data-days="7"]').getAttribute('aria-pressed'),'true');
  await page.locator('#refresh').click();
  await page.locator('#refresh:enabled').waitFor();
  assert.equal(await memberQuery.inputValue(),'成员');
  assert.equal(await page.locator('.members-pane [data-days="7"]').getAttribute('aria-pressed'),'true');
  await page.locator('#views [data-view="overview"]').click();
  await detail.getByRole('button',{name:'查看执行明细',exact:true}).click();await page.locator('#task').waitFor({state:'visible'});assert.equal(await page.locator('#task').isVisible(),true);await page.locator('#content').getByText('WORKER_DETAIL_ONLY_0',{exact:true}).first().waitFor({state:'visible'});await page.getByRole('button',{name:'← 返回用户目标'}).click();assert.equal(await page.locator('#task').isVisible(),false);
  await page.locator('#views [data-view="tokens"]').click();await page.getByText('全部已记录日期 · 北京时间',{exact:true}).waitFor();await page.screenshot({path:join(dir,'tokens-'+width+'.png')});
  await page.locator('[data-chart-metric="net"]').click();
  await page.getByText('按团队 · 净 Token',{exact:true}).waitFor({timeout:5000});
  await page.locator('#common-range').click();assert.equal(await page.getByText('2026-01-01 至 2026-01-03 · 北京时间',{exact:true}).isVisible(),true);await page.locator('#date').fill('2026-01-02');await page.locator('#date').dispatchEvent('change');assert.equal(await page.getByText('2026-01-02 · 北京时间',{exact:true}).isVisible(),true);await page.locator('#all-dates').click();assert.equal(await page.getByText('全部已记录日期 · 北京时间',{exact:true}).isVisible(),true);await page.locator('#common-range').click();assert.equal(await page.getByText('2026-01-01 至 2026-01-03 · 北京时间',{exact:true}).isVisible(),true);await page.locator('#views [data-view="mcp"]').click();await page.getByRole('heading',{name:'按调用原因'}).waitFor();await page.locator('#views [data-view="watchdog"]').click();await page.getByRole('heading',{name:'异常处理台账'}).waitFor();await page.getByText('synthetic-task',{exact:true}).first().click();await page.getByRole('heading',{name:'跨团队任务时间线'}).waitFor();await page.getByRole('button',{name:'任务 Watchdog',exact:true}).click();await page.getByRole('heading',{name:'异常处理台账'}).waitFor();
  await page.screenshot({path:join(dir,'watchdog-'+width+'.png'),fullPage:true});assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),true);await page.close();
 }
 assert.equal(legacyReads,0,'uses the progressive endpoints');assert.equal(errors.length,0,errors.join('; '));console.log(JSON.stringify({requests,errors,outputDirectory:dir}));
});
