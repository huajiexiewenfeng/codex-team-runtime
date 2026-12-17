import test from 'node:test';
import assert from 'node:assert/strict';
import { calendarSeries, trendPlot, teamTone, progressLine } from '../src/team-workbench-studio.mjs';
import { renderMetrics, renderTimeline, renderWatchdog, goalPriority } from '../src/team-workbench-client.mjs';

test('trends preserve unmeasured days, measured zero, and all observations across teams', () => {
  const rows = [['2026-01-02',0], ['2026-01-04',9], ['2026-01-04',5], ['2026-01-04',null], ['2026-01-05',null], ['2026-02-30',400]];
  assert.deepEqual(calendarSeries(rows).map(row=>row.value),[0,null,14,null]);
  assert.match(trendPlot(rows),/2026-01-03 · 未观测/);
  assert.match(trendPlot(rows),/2026-01-02 · 0/);
  const long = calendarSeries([['2026-01-01',5],['2026-12-31',7]]);
  assert.ok(long.length<=120);
  assert.equal(long.reduce((sum,bin)=>sum+(bin.value??0),0),12);
  assert.equal(long.at(-1).to,'2026-12-31');
  assert.equal(progressLine(null),'');
  assert.doesNotMatch(trendPlot([['<script>',200]]),/<script>|200/);
});

test('metric trend, distribution, and table use the selected role, team and metric', () => {
  const row = {role:'Worker',date:'2026-01-02',total:1234,net:15,cachedInput:99};
  const data = {teams:[{id:'example',name:'A <script>',metrics:{tokens:{rows:[row,{...row,role:'Manager',total:99999}]}}}]};
  const html=renderMetrics(data,{role:'Worker',teamId:'example'},{page:1,chartMetric:'net'},'tokens');
  assert.match(html,/2026-01-02 · 15/);
  assert.match(html,/按团队 · 净 Token/);
  assert.match(html,/1,234/);
  assert.doesNotMatch(html,/<script>|99,999|style="/);
  assert.equal(teamTone({name:'设计发布'}),'design');
});

test('timeline dates use Beijing time, and an invalid date cannot create an event', () => {
  const team = {id:'example',tasks:[{id:'job',events:[{type:'enqueue',at:'2026-01-02T19:00:00Z'},{type:'start',at:'unknown'}]}]};
  const html=renderTimeline({teams:[team]},{},{page:1});
  assert.match(html,/2026-01-03 · 1/);
  assert.match(html,/1 个已记录节点/);
});

test('MCP tiny shares are distinct from zero and unverifiable values', () => {
  const data={teams:[4248,1,0].map((calls,i)=>({
    id:'team'+i, name:'Team '+i, metrics:{mcp:{rows:[{date:'2026-01-01',calls}]}}
  }))};
  const html=renderMetrics(data,{}, {page:1},'mcp');
  assert.match(html,/&lt;0\.1%/);
  assert.match(html,/>0\.0%<\/small>/);
});

test('a decision remains first while stale blockers give way to newer verified reports', () => {
  const fresh = {id:'new',updatedAt:'2026-01-02T00:00:00Z'};
  const older = {id:'old',updatedAt:'2026-01-01T00:00:00Z',stateAdvanced:true,blockers:['check']};
  assert.equal([older,fresh].sort(goalPriority)[0],fresh);
  older.decisions = ['choose'];
  assert.equal([fresh,older].sort(goalPriority)[0],older);
});

test('unmonitored teams retain access to service details without a panel of unknown counters', () => {
  const teams=[{teamId:'t',status:'absent',coverage:{status:'not-covered'},incidents:[]},
    {teamId:'a',status:'available',current:{active:2},incidents:[]}];
  const html=renderWatchdog({teams},{},{page:1,data:{teams:[{id:'t',managerThreadId:'manager'}]}});
  assert.match(html,/暂无巡检记录/);
  assert.match(html,/codex:\/\/threads\/manager/);
  assert.match(html,/class="alert-text">2<\/dd>/);
  assert.equal((html.match(/<dl>/g)??[]).length,1);
});
