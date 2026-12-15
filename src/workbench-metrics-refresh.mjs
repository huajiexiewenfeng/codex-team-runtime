// Local, explicitly configured producer. HTTP clients never supply paths or grants.
import { readFile, stat, lstat, realpath, mkdir, open, readdir } from 'node:fs/promises';
import { createReadStream } from 'node:fs';
import * as zlib from 'node:zlib';
import { resolve, dirname, join, relative, isAbsolute } from 'node:path';
import { pathToFileURL } from 'node:url';
import { TextDecoder } from 'node:util';
import { setImmediate as yieldLoop } from 'node:timers/promises';
import { MetadataJsonParser } from './stats-json-stream.mjs';
import { createCodexUsageAccumulator } from './metrics-usage.mjs';
import { buildDailyMetrics, localDate } from './metrics-daily.mjs';
import { buildDailyView, renderDailyMetrics } from './metrics-daily-export.mjs';
import { buildServerMcpReport, validateServerMcpEvent } from './metrics-mcp-events.mjs';
import { locateSessions, localPath } from './session-locator.mjs';
import { readState, atomicWrite } from './store.mjs';
import { loadWorkbenchManifest } from './team-workbench-data.mjs';
import { hash, check, time } from './stats-contract.mjs';
import { withFileLocks } from './registry-projection.mjs';

const VERSION = 'workbench-daily-v1';
const fields = ['input','cachedInput','nonCachedInput','output','reasoningOutput','net','total'];
const keyPath = p => process.platform === 'win32' ? resolve(p).toLowerCase() : resolve(p);
const inside = (r,p) => { const x=relative(keyPath(r),keyPath(p));return x!==''&&!x.startsWith('..')&&!isAbsolute(x); };
async function json(p, limit=32*1024*1024) { const s=await lstat(p);check(s.isFile()&&!s.isSymbolicLink()&&s.size<=limit,'metrics_json_limit');return JSON.parse(await readFile(p,'utf8')); }
async function optional(p) { try{return await json(p);}catch(e){if(e.code==='ENOENT')return null;throw e;} }
async function write(p,value) { const content=JSON.stringify(value)+'\n';check(Buffer.byteLength(content)<=16*1024*1024,'metrics_output_limit');await mkdir(dirname(p),{recursive:true});await atomicWrite(p,content); }
export async function readRefreshConfig(configPath) {
  const p=resolve(configPath),c=await json(p,1024*1024),keys=['schemaVersion','authorizationRef','hostId','manifestPath','registryPath','indexPath','sessionRoots','observationRoot','cacheRoot','from','expiresAt','legacyCoveragePaths'];
  check(c.schemaVersion===1&&Object.keys(c).every(k=>keys.includes(k))&&typeof c.authorizationRef==='string'&&c.authorizationRef.trim(),'metrics_authorization_required');
  for(const k of ['manifestPath','registryPath','indexPath','observationRoot','cacheRoot'])check(typeof c[k]==='string'&&isAbsolute(c[k]),'metrics_config_path');
  check(Array.isArray(c.sessionRoots)&&c.sessionRoots.length>0&&c.sessionRoots.length<=4&&c.sessionRoots.every(isAbsolute),'metrics_session_roots');
  check(typeof c.hostId==='string'&&/^[a-zA-Z0-9][a-zA-Z0-9_.:-]{0,127}$/.test(c.hostId),'metrics_host_required');
  check(c.legacyCoveragePaths===undefined||c.legacyCoveragePaths&&typeof c.legacyCoveragePaths==='object'&&!Array.isArray(c.legacyCoveragePaths)&&Object.entries(c.legacyCoveragePaths).length<=100&&Object.entries(c.legacyCoveragePaths).every(([k,v])=>/^[a-zA-Z0-9][a-zA-Z0-9_.:-]{0,127}$/.test(k)&&typeof v==='string'&&isAbsolute(v)),'metrics_legacy_coverage_paths');
  time(c.from);if(c.expiresAt)time(c.expiresAt);
  check(!c.sessionRoots.some(r=>inside(r,c.cacheRoot)||inside(c.cacheRoot,r)||keyPath(r)===keyPath(c.cacheRoot))&&!inside(c.observationRoot,c.cacheRoot),'metrics_cache_overlap');
  return {...c,configPath:p};
}
function addMetrics(a,b) {
  for(const f of fields){a[f].knownRecords+=b[f].knownRecords;a[f].missingRecords+=b[f].missingRecords;
    if(b[f].known!==null)a[f].known=(a[f].known??0)+b[f].known;
    check(a[f].known===null||Number.isSafeInteger(a[f].known),'metrics_overflow');}
}
function addDays(target, incoming) {
  for(const day of incoming){let out=target.find(d=>d.date===day.date);if(!out){out=structuredClone(day);out.approvedTasks=0;target.push(out);continue;}
    out.records+=day.records;addMetrics(out.totals,day.totals);
    for(const [name,keys] of [['byRole',['role']],['byMember',['memberId','role']],['byModel',['model']]])for(const row of day[name]){
      let dest=out[name].find(r=>keys.every(k=>r[k]===row[k]));if(dest)addMetrics(dest.metrics,row.metrics);else out[name].push(structuredClone(row));
    }
    out.coverage.observedMembers=out.byMember.filter(r=>r.metrics.total.knownRecords+r.metrics.total.missingRecords>0).length;
  }
}
const ledger = (state,records=[])=>({schemaVersion:1,teamId:state.team.id,records,links:[],diagnostics:[]});
async function verifySource(file,roots) {
  const s=await lstat(file);check(s.isFile()&&!s.isSymbolicLink(),'metrics_source_not_regular');
  const actual=await realpath(file),allowed=await Promise.all(roots.map(r=>realpath(r)));
  check(allowed.some(r=>inside(r,actual)),'metrics_source_outside_roots');return {actual,info:s};
}
async function anchor(file,size) {
  const h=await open(file,'r');try{const len=Math.min(1024,size),chunks=[];
    for(const at of [0,Math.max(0,size-len)]){const b=Buffer.alloc(len);const r=await h.read(b,0,len,at);check(r.bytesRead===len,'metrics_source_changed');chunks.push(b);}
    return hash(Buffer.concat(chunks).toString('base64'));
  }finally{await h.close();}
}

// Bounds memory by chunk, allowlisted metadata and daily groups, never by line/file size.
// Plain logs resume at the last complete line; a half-line is retried on the next run.
export async function collectUsageDaily({file,roots,hostId,threadId,state,from,asOf,previous=null}) {
  const {actual,info}=await verifySource(file,roots),compressed=/\.zst$/i.test(actual);
  check(!compressed||typeof zlib.createZstdDecompress==='function','metrics_zstd_unavailable');
  const identity=hash([info.dev,info.ino,info.birthtimeMs,actual]);
  const same=previous?.version===VERSION&&previous.identity===identity&&previous.from===from&&previous.asOf<=asOf&&info.size>=previous.offset;
  const stable=same&&!(previous.futureRecords&&previous.asOf<asOf)&&previous.anchor===await anchor(actual,previous.offset);
  if(stable&&previous.size===info.size&&previous.mtimeMs===info.mtimeMs&&previous.complete)return {...previous,asOf,readBytes:0};
  const resume=stable&&!compressed&&!(previous.size===info.size&&previous.mtimeMs!==info.mtimeMs);
  const start=resume?previous.offset:0;
  const days=resume?structuredClone(previous.days):[];
  const sourceRef=`session:${hostId}:${threadId}`;
  const usage=createCodexUsageAccumulator({hostId,threadId,sourceRef},null,resume?previous.parserState:null);
  let parser=new MetadataJsonParser({observeNative:false}),decoder=new TextDecoder('utf-8',{fatal:true});
  let position=start,offset=start,lineBytes=0,batch=[],readBytes=0,futureRecords=false,diagnosticCodes=new Set(resume?previous.diagnosticCodes:[]);
  const opts={from:localDate(from),to:localDate(asOf),asOf};
  const flush=()=>{if(!batch.length)return;addDays(days,buildDailyMetrics(state,ledger(state,batch),opts).days.filter(d=>d.records).map(d=>({...d,byMember:d.byMember.filter(r=>r.metrics.total.knownRecords+r.metrics.total.missingRecords>0)})));batch=[];};
  const prefixAnchor=await anchor(actual,info.size);
  const input=createReadStream(actual,{start:compressed?0:start,...(!compressed?{end:info.size-1}:{}),highWaterMark:256*1024});
  const stream=compressed?input.pipe(zlib.createZstdDecompress()):input;
  // pipe() does not forward source read errors to its destination.
  if(compressed)input.on('error',e=>stream.destroy(e));
  try{
    for await(const chunk of stream){readBytes+=chunk.length;let begin=0;
      for(let i=0;i<chunk.length;i++)if(chunk[i]===10){parser.push(decoder.decode(chunk.subarray(begin,i),{stream:true}));parser.push(decoder.decode());
        const blank=parser.rootState==='value'&&parser.stack.length===0&&parser.mode===null;
        usage.push(blank?'':JSON.stringify(parser.finish()));
        const result=usage.drain();for(const d of result.diagnostics)diagnosticCodes.add(d.code);
        if(result.records.some(r=>r.at>asOf))futureRecords=true;batch.push(...result.records.filter(r=>r.at>=from&&r.at<=asOf));if(batch.length>=256)flush();
        offset=position+i+1;lineBytes=0;parser=new MetadataJsonParser({observeNative:false});decoder=new TextDecoder('utf-8',{fatal:true});begin=i+1;
      }
      if(begin<chunk.length){const part=chunk.subarray(begin);lineBytes+=part.length;parser.push(decoder.decode(part,{stream:true}));}
      position+=chunk.length;await yieldLoop();
    }
    check(usage.checkpoint().sessionSeen,'metrics_source_identity_missing');flush();
    const after=await stat(actual);check(after.dev===info.dev&&after.ino===info.ino&&after.birthtimeMs===info.birthtimeMs&&after.size>=info.size&&(compressed?after.size===info.size&&after.mtimeMs===info.mtimeMs:(after.size>info.size||after.mtimeMs===info.mtimeMs)&&await anchor(actual,info.size)===prefixAnchor),'metrics_source_changed');
    return {version:VERSION,identity,from,asOf,size:info.size,mtimeMs:info.mtimeMs,offset:compressed?info.size:offset,anchor:await anchor(actual,compressed?info.size:offset),parserState:usage.checkpoint(),days,diagnosticCodes:[...diagnosticCodes],complete:lineBytes===0,futureRecords,readBytes};
  }finally{input.destroy();if(stream!==input)stream.destroy();}
}

async function collectMcp(c,state,asOf,previous) {
  const scope={registryId:state.registry.registryId,teamId:state.team.id},records=new Map();
  for(const row of previous?.events??[]){validateServerMcpEvent(row.event,scope);records.set(row.event.eventId,row);}
  const dirs={...(previous?.dirs??{})};let readFiles=0;
  const names=await readdir(c.observationRoot,{withFileTypes:true});
  // Observation event files are immutable. Revisit a day only when its directory changes.
  for(const entry of names){if(!entry.isDirectory()||!/^\d{4}-\d{2}-\d{2}$/.test(entry.name)||entry.name<localDate(c.from)||entry.name>localDate(asOf))continue;
    const dir=join(c.observationRoot,entry.name),s=await stat(dir);if(dirs[entry.name]===s.mtimeMs)continue;
    for(const f of await readdir(dir,{withFileTypes:true})){if(!f.isFile()||!f.name.endsWith('.json'))continue;
      const file=join(dir,f.name),event=await json(file,65536);readFiles++;
      if(event.teamId!==scope.teamId||event.registryId!==scope.registryId)continue;
      validateServerMcpEvent(event,scope);if(event.completedAt<c.from)continue;
      const old=records.get(event.eventId);check(!old||hash(old.event)===hash(event),'metrics_mcp_conflict');
      records.set(event.eventId,{event,sourceRefs:[`mcp-server:${entry.name}/${f.name}`]});check(records.size<=100000,'metrics_mcp_event_limit');
    }dirs[entry.name]=s.mtimeMs;
  }
  return {events:[...records.values()],dirs,readFiles};
}

const inFlight=new Map();
export async function refreshWorkbenchMetrics(configPath,{teamId,asOf=new Date().toISOString(),read=readState,locate=locateSessions}={}) {
  const c=await readRefreshConfig(configPath);time(asOf);check(c.from<=asOf&&(!c.expiresAt||asOf<c.expiresAt),'metrics_authorization_expired');
  const manifest=await loadWorkbenchManifest(c.manifestPath);
  const selected=manifest.teams.filter(t=>!teamId||t.teamId===teamId);check(selected.length,'metrics_team_not_authorized');
  const results=[];
  for(const team of selected){const key=join(c.cacheRoot,team.teamId);try{if(inFlight.has(key)){results.push(await inFlight.get(key));continue;}
    await mkdir(key,{recursive:true});
    const pending=withFileLocks([join(key,'refresh.lock')],()=>refreshTeam(c,manifest,team,asOf,{read,locate})).finally(()=>inFlight.delete(key));inFlight.set(key,pending);results.push(await pending);
    }catch(e){results.push({teamId:team.teamId,asOf,status:'failed',errorCode:typeof e.code==='string'&&/^[a-zA-Z0-9_]+$/.test(e.code)?e.code:'metrics_refresh_failed'});}
  }return results;
}
async function refreshTeam(c,manifest,team,asOf,{read,locate}) {
  check(team.metricsReportPath,'metrics_report_path_required');
  const state=await read(team.statePath,{exportTimeout:60000,...(manifest.pythonExecutable?{python:manifest.pythonExecutable}:{})});
  check(state.team.id===team.teamId&&state.registry?.registryId&&keyPath(state.registry.registryPath)===keyPath(c.registryPath),'metrics_state_identity');
  const registry=await json(c.registryPath,8*1024*1024),native=registry.teams.find(t=>t.id===team.teamId);
  check(native&&registry.registryId===state.registry.registryId&&native.revision===state.registry.teamRevision&&keyPath(native.runtime.statePath)===keyPath(team.statePath),'metrics_registry_identity');
  const cache=join(c.cacheRoot,team.teamId),cacheFile=join(cache,'refresh.json');
  const previous=await optional(cacheFile);check(!previous||previous.registryId===registry.registryId&&previous.teamId===team.teamId&&previous.from===c.from&&previous.hostId===c.hostId,'metrics_cache_scope_changed');
  check(!previous||previous.asOf<=asOf,'metrics_cutoff_regressed');
  const oldReport=await optional(team.metricsReportPath);if(oldReport){renderDailyMetrics(oldReport);check(oldReport.daily.teamId===team.teamId,'metrics_old_report_identity');}
  const baseline=previous?.baseline??oldReport?.daily.days??[];const baselineAsOf=previous?.baselineAsOf??oldReport?.daily.asOf??null;
  const baselineObservationCoverage=previous?.baselineObservationCoverage??oldReport?.observationCoverage??null;const baselineMcpCalls=previous?.baselineMcpCalls??oldReport?.mcpCalls??[];
  const legacyCovered=new Set(previous?.legacyCoveredSources??[]);
  const legacyCoveragePath=c.legacyCoveragePaths?.[team.teamId]??join(dirname(team.metricsReportPath),'coverage.json');
  const legacyCoverage=baselineAsOf?await optional(legacyCoveragePath):null;
  if(legacyCoverage){check(legacyCoverage.teamId===team.teamId&&legacyCoverage.asOf===baselineAsOf&&Array.isArray(legacyCoverage.sources),'metrics_legacy_coverage_mismatch');
    for(const source of legacyCoverage.sources){const member=native.members.find(m=>m.id===source.memberId&&m.binding?.threadId===source.threadId&&m.binding.hostId===c.hostId);
      if(member&&Number.isSafeInteger(source.records)&&source.records>0)legacyCovered.add(member.binding.hostId+':'+member.binding.threadId);
    }
  }
  const members=[...native.members,...state.members,...state.rounds.flatMap(r=>r.members)];
  const identities=new Map();for(const m of members){if(!m.binding||(m.binding.status&&m.binding.status!=='bound'))continue;const b=m.binding;if(b.hostId!==c.hostId)continue;identities.set(`${b.hostId}:${b.threadId}`,{hostId:b.hostId,threadId:b.threadId});}
  // Retain already authorized historical sources when a roster is later reduced.
  for(const [k,v] of Object.entries(previous?.sources??{}))if(!identities.has(k))identities.set(k,{hostId:v.hostId,threadId:v.threadId});
  check(identities.size>0&&identities.size<=200,'metrics_member_limit');
  const ids=[...new Set([...identities.values()].map(m=>m.threadId))],locations=new Map((await locate(c.indexPath,ids)).map(x=>[x.threadId,x]));
  const sources={},readEvidence=[];
  for(const [k,b] of identities){const old=previous?.sources[k],candidate=locations.get(b.threadId);check(candidate?.path,'metrics_registered_session_missing');
    const evidence=state.rounds.flatMap(r=>r.members.filter(m=>m.binding?.hostId===b.hostId&&m.binding?.threadId===b.threadId).map(m=>[...state.events.filter(e=>e.type==='admitRegistryMember'&&e.memberId===m.id&&e.roundId===r.id).map(e=>e.at),...state.tasks.filter(t=>t.workerId===m.id&&t.roundId===r.id&&t.assignedAt).map(t=>t.assignedAt)].sort()[0]??r.openedAt));
    const admitted=legacyCovered.has(k)?new Date(Date.parse(baselineAsOf)+1).toISOString():old?.from??evidence.sort()[0]??asOf;const sourceFrom=[c.from,admitted,...(baselineAsOf?[new Date(Date.parse(baselineAsOf)+1).toISOString()]:[])].sort().at(-1);
    check(!baselineAsOf||baselineAsOf<=asOf,'metrics_cutoff_before_baseline');
    let sourcePath=localPath(candidate.path);try{await lstat(sourcePath);}catch(e){if(e.code!=='ENOENT'||sourcePath.endsWith('.zst'))throw e;await lstat(sourcePath+'.zst');sourcePath+='.zst';}
    const source=await collectUsageDaily({file:sourcePath,roots:c.sessionRoots,...b,state,from:sourceFrom,asOf,previous:old});
    sources[k]={...source,...b};readEvidence.push({threadId:b.threadId,readBytes:source.readBytes,complete:source.complete});
  }
  const options={from:localDate(c.from),to:localDate(asOf),asOf};
  const view=buildDailyView(state,ledger(state),options);
  for(const s of Object.values(sources))addDays(view.daily.days,s.days);
  // Keep immutable historical days before the authorized recomputation window.
  const older=baseline.filter(d=>d.date<view.daily.from);if(older.length){view.daily.days.unshift(...structuredClone(older));view.daily.from=older[0].date;}
  addDays(view.daily.days,baseline.filter(d=>d.date>=localDate(c.from)));
  if(baseline.length)view.daily.limitations.push({code:'legacy_history_preserved',summary:'已发布日报历史保留；仅增补其截止之后的观测'});
  view.mcpCalls=baselineMcpCalls.filter(x=>x.at===null||x.at<=asOf);
  const usageRecords=view.daily.days.reduce((n,d)=>n+d.records,0),recordsWithObservation=Math.min(usageRecords,baselineObservationCoverage?.recordsWithObservation??0);
  view.observationCoverage={usageRecords,recordsWithObservation,ratio:usageRecords===0?null:recordsWithObservation/usageRecords,label:'用量记录附带观察比例',collectionStatus:baselineObservationCoverage?.collectionStatus??'not-collected'};
  const mcp=await collectMcp(c,state,asOf,previous?.mcp??(oldReport?.serverMcp?{events:oldReport.serverMcp.events,dirs:{}}:null));
  const complete=Object.values(sources).every(s=>s.complete),gaps=Object.values(sources).some(s=>s.diagnosticCodes.some(d=>!['duplicate_cumulative','total_mismatch'].includes(d)));
  view.daily.limitations.push({code:complete&&!gaps?'local_refresh_observed':'local_refresh_partial',summary:complete&&!gaps?'本机已登记来源扫描完成；实际活动完整性未证实':'本机来源存在尾半行或计数缺口；部分覆盖'});
  view.sourceKinds=[...new Set([...view.sourceKinds,'codex-log'])].sort();
  const report={schemaVersion:2,...view,serverMcp:buildServerMcpReport({registryId:registry.registryId,teamId:team.teamId,sourceKind:'mcp-server',records:mcp.events},view.daily)};
  renderDailyMetrics(report);
  // Revalidate authority after potentially long file reads, before publication.
  const latest=await json(c.registryPath,8*1024*1024);check(hash(latest.teams.find(t=>t.id===team.teamId))===hash(native),'metrics_roster_changed_retry');
  // Cache first. A crash before publishing is safe: the next run reuses aggregates.
  await write(cacheFile,{version:VERSION,registryId:registry.registryId,teamId:team.teamId,hostId:c.hostId,from:c.from,asOf,sources,mcp,baseline,baselineAsOf,baselineObservationCoverage,baselineMcpCalls,legacyCoveredSources:[...legacyCovered]});
  await write(team.metricsReportPath,report);
  return {teamId:team.teamId,asOf,status:complete&&!gaps?'observed':'partial',reportPath:team.metricsReportPath,readEvidence,mcpReadFiles:mcp.readFiles};
}

export function createMetricsRefresher(configPath,{now=Date.now,refresh=refreshWorkbenchMetrics}={}) {
  let pending=null,lastAttempt=-Infinity,stopped=false;
  return {kick(){if(stopped||pending)return;const stamp=now();if(stamp-lastAttempt<60000)return;lastAttempt=stamp;
    // A later turn yields the existing snapshot immediately; no Worker/MCP calls.
    pending=new Promise(r=>setImmediate(r)).then(()=>refresh(configPath,{asOf:new Date(stamp).toISOString()})).catch(()=>{}).finally(()=>{pending=null;});
  },async close(){stopped=true;await pending;}};
}
if(process.argv[1]&&pathToFileURL(resolve(process.argv[1])).href===import.meta.url){
  const args=process.argv.slice(2),opts={};let configPath;
  for(let i=0;i<args.length;i+=2){check(['--config','--team','--as-of'].includes(args[i])&&args[i+1],'usage: --config FILE [--team ID] [--as-of ISO]');if(args[i]==='--config')configPath=args[i+1];else opts[args[i]==='--team'?'teamId':'asOf']=args[i+1];}
  check(configPath,'--config required');
  try{const results=await refreshWorkbenchMetrics(configPath,opts);console.log(JSON.stringify(results,null,2));if(results.some(r=>r.status==='failed'))process.exitCode=1;}catch(e){console.error(e.code??e.message);process.exitCode=1;}
}
