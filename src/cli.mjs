import { readFile, mkdir } from 'node:fs/promises';
import { resolve, join, dirname } from 'node:path';
import { pathToFileURL } from 'node:url';
import { createState, snapshot } from './runtime.mjs';
import { readState, initialize, transact, atomicWrite } from './store.mjs';
import { render } from './render.mjs';
import { demoState } from './demo.mjs';
import { start, attach, detach, resume, registerWorker } from './session.mjs';

const json=async path=>JSON.parse(await readFile(path,'utf8'));
async function exportView(state,directory,asOf,roundId) {
 const view=snapshot(state,asOf,roundId);
 // New directory only. READY is written last; incomplete exports never carry it.
 await mkdir(directory);
 await atomicWrite(join(directory,'snapshot.json'),JSON.stringify(view,null,2)+'\n',true);
 await atomicWrite(join(directory,'index.html'),render(view),true);
 await atomicWrite(join(directory,'READY.json'),JSON.stringify({snapshotId:view.snapshotId,sourceVersion:view.sourceVersion,asOf:view.asOf})+'\n',true);
 return view;
}
export async function run(args,output=console.log) {
 if(args[0]==='workbench-report'){
  if(args.length!==3)throw Error('workbench-report <manifest.json> <request.json>');
  const {loadWorkbenchManifest}=await import('./team-workbench-data.mjs'),{upsertWorkbenchManagerReport}=await import('./team-workbench-report.mjs');
  const manifest=await loadWorkbenchManifest(resolve(args[1])),request=await json(resolve(args[2]));const team=manifest.teams.find(t=>t.teamId===request.team_id);if(!team)throw Error('Report team is not registered');
  const result=await upsertWorkbenchManagerReport({team,request,pythonExecutable:manifest.pythonExecutable,inputPaths:[manifest.manifestPath,...manifest.teams.flatMap(t=>[t.statePath,t.metricsReportPath,t.timelineIndexPath].filter(Boolean))]});output(JSON.stringify(result,null,2));return result;
 }
 if(args[0]==='workbench-serve'){

  if(args.length<2||args.length%2!==0)throw Error('workbench-serve <manifest.json> [--port N] [--metrics-refresh-config FILE]');
  const serveOptions={};for(let i=2;i<args.length;i+=2){if(args[i]==='--port'&&/^\d+$/.test(args[i+1]))serveOptions.port=Number(args[i+1]);else if(args[i]==='--metrics-refresh-config')serveOptions.metricsRefreshConfigPath=resolve(args[i+1]);else throw Error('Invalid workbench-serve option');}
  const {startTeamWorkbench}=await import('./team-workbench-server.mjs');
  const service=await startTeamWorkbench({manifestPath:resolve(args[1]),...serveOptions});output(service.url);return service;
 }

 if(args[0]?.startsWith('watchdog-')) {
  const {configureWatchdog,watchdogStatus,checkWatchdog,startWatchdogService}=await import('./watchdog-runtime.mjs');
  const [command,...values]=args;
  if(['watchdog-background-start','watchdog-background-status','watchdog-background-stop'].includes(command)){
   const {startWatchdogBackground,watchdogBackgroundStatus,stopWatchdogBackground}=await import('./watchdog-background.mjs');
   if(command==='watchdog-background-start'){if(values.length!==2)throw new Error('watchdog-background-start <production-manifest.json> <control-root>');const result=await startWatchdogBackground({manifestPath:resolve(values[0]),controlRoot:resolve(values[1])});output(JSON.stringify(result,null,2));return result;}
   if(values.length!==1)throw new Error('watchdog-background-status|watchdog-background-stop <control-root>');const result=await (command==='watchdog-background-status'?watchdogBackgroundStatus:stopWatchdogBackground)(resolve(values[0]));output(JSON.stringify(result,null,2));return result;
  }

  if(command==='watchdog-serve') {
   if(values.length!==1)throw new Error('watchdog-serve <explicit-paths-or-deployment-manifest.json>');
   const selected=await json(values[0]);
   if(Array.isArray(selected))return startWatchdogService(selected);
   const {loadWatchdogDeployment}=await import('./watchdog-deployment.mjs'),deployment=await loadWatchdogDeployment(resolve(values[0]));
   return startWatchdogService(deployment.statePaths,{deployment,readOptions:deployment.readOptions??{}});
  }
  if(command==='watchdog-check'&&values.length===3&&values[1]==='--deployment'){
   const {loadWatchdogDeployment}=await import('./watchdog-deployment.mjs'),selected=await loadWatchdogDeployment(resolve(values[2])),statePath=resolve(values[0]);
   if(!selected.adapterFor(statePath))throw new Error('State is not registered in explicit deployment');
   const result=await checkWatchdog(statePath,{deployment:selected.adapterFor(statePath)});output(JSON.stringify(await watchdogStatus(statePath),null,2));return result;
  }
  const detail=command==='watchdog-status'&&values[1]==='--detail';
  if(values.length!==(detail?2:1))throw new Error('watchdog-on|watchdog-off|watchdog-status|watchdog-check <state.json> [status only: --detail]');
  let result;
  if(command==='watchdog-on'||command==='watchdog-off')result=await configureWatchdog(values[0],command==='watchdog-on');
  else if(command==='watchdog-status')result=await watchdogStatus(values[0],{detail});
  else if(command==='watchdog-check')result=await checkWatchdog(values[0]);
  else throw new Error('Unknown Watchdog command');
  const view=['watchdog-on','watchdog-off'].includes(command)?{enabled:result.enabled,phase:result.phase,lastFault:result.lastFault}:command==='watchdog-status'?result:await watchdogStatus(values[0]);
  output(JSON.stringify(view,null,2));return result;
 }
 if(args[0]==='manager-request') {
  let result;
  try {
   const {managerRequest}=await import('./manager-operations.mjs');
   result=args.length===3?await managerRequest({statePath:resolve(args[1]),request:await readFile(resolve(args[2]),'utf8')}):
    {status:'error',reasonCode:'INVALID_REQUEST',field:'argv',legal:'manager-request <trusted-state.json> <closed-request.json>',effects:'none',hostActionExecuted:false,sendNow:false};
  } catch(error) {
   result={status:'error',reasonCode:error.code==='ERR_MODULE_NOT_FOUND'?'CAPABILITY_UNKNOWN':'INPUT_UNAVAILABLE',field:'runtime/request',
    legal:'verify candidate package and trusted request path; do not install or switch mode automatically',effects:'none',hostActionExecuted:false,sendNow:false};
  }
  output(JSON.stringify(result,null,2));return result;
 }
 if(/^inbox-(request|post|checkpoint|claim|start-review|resolve|control|status)$/.test(args[0]??'')){
  if(args.length!==3)throw new Error('inbox-<request|action> <trusted-state.json> <closed-request.json>');
  const {validateInboxRequest}=await import('./manager-inbox-contract.mjs'),{inboxRuntime}=await import('./manager-inbox.mjs'),request=validateInboxRequest(await readFile(resolve(args[2]),'utf8')),action=args[0].slice(6).replace('-','_');if(action!=='request'&&request.action!==action)throw new Error('Inbox action does not match CLI entry');
  const state=await readState(resolve(args[1])),result=await inboxRuntime({statePath:resolve(args[1]),registryPath:state.registry?.registryPath,request});output(JSON.stringify(result,null,2));if(result.status==='error')throw new Error(result.reasonCode);return result;
 }
 const [command,...a]=args;
 const now=()=>new Date().toISOString();
 switch(command) {
  case 'start': {if(a.length<2||a.length>3) throw new Error('start <request.json> <new-state.json> [at]'); const s=await start(a[1],await json(a[0]),a[2]??now()); output(`Started local role state version ${s.version}; host capabilities unknown`); break;}
  case 'attach': {if(a.length!==3||!/^\d+$/.test(a[2])) throw new Error('attach <state.json> <request.json> <expectedVersion>'); const s=await attach(a[0],await json(a[1]),Number(a[2])); output(`Recorded attachment version ${s.version}; no host actions`); break;}
  case 'detach': {if(a.length!==3||!/^\d+$/.test(a[2])) throw new Error('detach <state.json> <request.json> <expectedVersion>'); const s=await detach(a[0],await json(a[1]),Number(a[2])); output(`Detached Liaison at version ${s.version}; no host actions`); break;}
  case 'resume': {if(a.length<2||a.length>4) throw new Error('resume <state.json> <caller.json> [asOf] [roundId]'); output(JSON.stringify(await resume(a[0],await json(a[1]),a[2]??now(),a[3]??null),null,2)); break;}
  case 'register-worker': {if(a.length!==3||!/^\d+$/.test(a[2])) throw new Error('register-worker <state.json> <request.json> <expectedVersion>'); const s=await registerWorker(a[0],await json(a[1]),Number(a[2])); output(`Registered local Worker record version ${s.version}; no task created`); break;}
  case 'queue-task': case 'start-task': case 'cancel-queued': case 'cancel-stopped': {
   if(a.length!==3||!/^\d+$/.test(a[2])||!Number.isSafeInteger(Number(a[2]))) throw new Error(`${command} <state.json> <request.json> <expectedVersion>`);
   const {queueTask,startTask,cancelQueuedTask,cancelStoppedTask}=await import('./scheduling.mjs');
   const s=await ({'queue-task':queueTask,'start-task':startTask,'cancel-queued':cancelQueuedTask,'cancel-stopped':cancelStoppedTask}[command])(a[0],await json(a[1]),Number(a[2]));
   output(`Recorded ${command} at version ${s.version}; no host message sent`);break;
  }
  case 'revoke-worker': case 'resolve-revocation': {
   if(a.length!==3||!/^\d+$/.test(a[2])||!Number.isSafeInteger(Number(a[2])))throw new Error(`${command} <state.json> <request.json> <expectedVersion>`);
   const {writeRevocation}=await import('./revocation-command.mjs');
   output(JSON.stringify(await writeRevocation(a[0],await json(a[1]),Number(a[2]),command==='revoke-worker'?'revokeWorker':'resolveRevocation')));break;
  }
  case 'dispatch-plan': {
   if(a.length!==3)throw new Error('dispatch-plan <state.json> <caller.json> <workerId>');
   const {planDispatch}=await import('./scheduling.mjs');output(JSON.stringify(planDispatch(await readState(a[0]),await json(a[1]),a[2]),null,2));break;
  }
  case 'dispatch-freeze': {
   if(a.length!==2)throw new Error('dispatch-freeze <state.json> <brief.json>');
   const {freezeDispatchBrief}=await import('./dispatch-runtime.mjs');
   output(JSON.stringify(await freezeDispatchBrief(a[0],await json(a[1])),null,2));break;
  }
  case 'dispatch-export': {
   if(a.length!==2)throw new Error('dispatch-export <state.json> <new-directory>');
   const {exportDispatchBundle}=await import('./dispatch-export.mjs');output(JSON.stringify(await exportDispatchBundle(resolve(a[0]),resolve(a[1])),null,2));break;
  }
  case 'dispatch-request': {
   if(a.length!==2)throw new Error('dispatch-request <state.json> <request.json>');
   const {dispatchRuntime}=await import('./dispatch-runtime.mjs');const state=await readState(a[0]);
   const response=await dispatchRuntime({statePath:a[0],registryPath:state.registry?.registryPath,request:await json(a[1])});
   output(JSON.stringify(response,null,2));if(response.status==='error')throw new Error(response.reasonCode);break;
  }
  case 'delivery-check': case 'delivery-claim': {
   if(a.length!==3||!/^\d+$/.test(a[2])||!Number.isSafeInteger(Number(a[2])))throw new Error(`${command} <state.json> <request.json> <expectedVersion>`);
   const {checkDelivery,claimDelivery}=await import('./delivery.mjs');const s=await (command==='delivery-check'?checkDelivery:claimDelivery)(a[0],await json(a[1]),Number(a[2]));
   output(`Recorded ${command} at version ${s.version}; no host message sent`);break;
  }
  case 'delivery-plan': {
   if(a.length!==3)throw new Error('delivery-plan <state.json> <caller.json> <taskId>');const {planDelivery}=await import('./delivery.mjs');output(JSON.stringify(planDelivery(await readState(a[0]),await json(a[1]),a[2]),null,2));break;
  }
  case 'supervision-plan': {
   const notifications=a.at(-1)==='--notifications';
   const args=notifications?a.slice(0,-1):a;
   const selection=/^--wait-batch=([1-9][0-9]*)$/.exec(args.at(-1)??'');
   const inputs=selection?args.slice(0,-1):args;
   if(inputs.length<2||inputs.length>3||inputs.some(v=>v.startsWith('--'))) throw new Error('supervision-plan <state.json> <caller.json> [cursors.json] [--wait-batch=N] [--notifications]');
   const { readSupervisionPlan }=await import('./supervision.mjs');
   const plan=await readSupervisionPlan(inputs[0],await json(inputs[1]),inputs[2]?await json(inputs[2]):[],{notifications});
   if(selection){
    const batch=Number(selection[1]);
    if(!Number.isSafeInteger(batch))throw new Error('Invalid wait batch number');
    const request=plan.batches[batch-1];
    plan.waitSource={batch,source:null,signal:request?'template_unavailable':'batch_unavailable'};
    if(request) {
     const template=await readFile(new URL('../skills/manager-session/scripts/functions-exec-wait-template.js',import.meta.url),'utf8').catch(()=>null);
     const marker='const request = {targets: [], timeoutMs: 0};';
     // Encode exact plan values as data; never interpolate cursor text as code.
     if(template?.split(marker).length===2)plan.waitSource={batch,source:template.replace(marker,()=>`const request = JSON.parse(${JSON.stringify(JSON.stringify(request))});`)};
    }
   }
   output(JSON.stringify(plan,null,2)); break;
  }
  case 'submission-notice': {
   if(a.length!==3&&!(a.length===5&&a[3]==='--notice-out'&&a[4])) throw new Error('submission-notice <state.json> <worker-caller.json> <taskId> [--notice-out <new-notice.json>]');
   const {prepareSubmissionNotice}=await import('./submission-notice.mjs');
   const prepared=prepareSubmissionNotice(await readState(a[0]),await json(a[1]),a[2]);
   // Keep protocol dates as JSON strings; shell DateTime roundtrips can change them.
   if(a.length===5)await atomicWrite(resolve(a[4]),JSON.stringify(prepared.notice,null,2)+'\n',true);
   output(JSON.stringify(prepared,null,2));break;
  }
  case 'notice-request': {
   if(a.length!==3)throw new Error('notice-request <notice.json> <fields.json> <new-request.json>');
   const notice=await json(a[0]),fields=await json(a[1]);
   const object=v=>v!==null&&typeof v==='object'&&!Array.isArray(v);
   if(!object(notice))throw new Error('Invalid notice object');
   const allowed=['caller','expectedVersion','expectedLedgerVersion','baseline','attemptId','result','at'];
   if(!object(fields)||Object.keys(fields).some(key=>!allowed.includes(key)))throw new Error('Invalid notice request fields');
   // A serialization helper, not state validation, result evidence or authorization.
   // Operation-specific validation remains in notice-track/claim/result.
   await atomicWrite(resolve(a[2]),JSON.stringify({...fields,notice},null,2)+'\n',true);
   output('Prepared new notice request; no state change or host message');break;
  }
  case 'receive-submission': {
   if(a.length<5||a.length>6||!/^\d+$/.test(a[4])||!Number.isSafeInteger(Number(a[4]))) throw new Error('receive-submission <state.json> <manager-caller.json> <notice.json> <eventId> <expectedVersion> [at]');
   const {receiveSubmissionNotice}=await import('./submission-notice.mjs');
   output(JSON.stringify(await receiveSubmissionNotice({statePath:a[0],caller:await json(a[1]),notice:await json(a[2]),eventId:a[3],expectedVersion:Number(a[4]),at:a[5]??now()}),null,2));break;
  }
  case 'pending-submissions': {
   if(a.length!==2) throw new Error('pending-submissions <state.json> <manager-caller.json>');
   const {pendingSubmissions}=await import('./submission-notice.mjs');
   output(JSON.stringify(pendingSubmissions(await readState(a[0]),await json(a[1])),null,2));break;
  }
  case 'notice-plan': {
   if(a.length<3||a.length>4) throw new Error('notice-plan <state.json> <caller.json> <notice.json> [at]');
   const {planNoticeDelivery}=await import('./submission-recovery.mjs');
   output(JSON.stringify(await planNoticeDelivery({statePath:a[0],caller:await json(a[1]),notice:await json(a[2]),at:a[3]??now()}),null,2));break;
  }
  case 'notice-track': case 'notice-claim': case 'notice-result': {
   if(a.length!==2) throw new Error(`${command} <state.json> <request.json>`);
   const {trackSubmissionNotice,claimNoticeDelivery,recordNoticeResult}=await import('./submission-recovery.mjs');
   const operation={'notice-track':trackSubmissionNotice,'notice-claim':claimNoticeDelivery,'notice-result':recordNoticeResult}[command];
   const request=await json(a[1]);
   // Never accept executable projection/transport options or a path override from JSON.
   const {caller,notice,expectedVersion,expectedLedgerVersion,baseline,attemptId,result,at}=request;
   output(JSON.stringify(await operation({statePath:a[0],caller,notice,expectedVersion,expectedLedgerVersion,baseline,attemptId,result,at:at??now()}),null,2));break;
  }
  case 'reporting-init': {
   if(a.length<3||a.length>4) throw new Error('reporting-init <state.json> <new-ledger.json> <caller.json> [at]');
   const {initReporting}=await import('./reporting-store.mjs');
   const ledger=await initReporting(a[1],a[0],await json(a[2]),a[3]??now());
   output(`Initialized local reporting ledger version ${ledger.version}; no automation created`);break;
  }
  case 'reporting-plan': {
   if(a.length!==3) throw new Error('reporting-plan <state.json> <ledger.json> <caller.json>');
   const {readReporting}=await import('./reporting-store.mjs'),{planReporting}=await import('./reporting.mjs');
   output(JSON.stringify(planReporting(await readState(a[0]),await readReporting(a[1]),await json(a[2])),null,2));break;
  }
  case 'reporting-apply': {
   if(a.length!==5||!/^\d+$/.test(a[4])) throw new Error('reporting-apply <state.json> <ledger.json> <caller.json> <event.json> <expectedVersion>');
   const {transactReporting}=await import('./reporting-store.mjs');
   const ledger=await transactReporting(a[1],a[0],await json(a[2]),await json(a[3]),Number(a[4]));
   output(`Recorded local reporting ledger version ${ledger.version}; host actions are separate`);break;
  }
  case 'reporting-tick': case 'reporting-progress': {
   if(a.length<4||a.length>5) throw new Error(`${command} <state.json> <ledger.json> <caller.json> <automationId> [asOf]`);
   const {readReporting}=await import('./reporting-store.mjs'),{planReportingTick}=await import('./reporting-tick.mjs');
   const plan=command==='reporting-progress'?(await import('./reporting-progress.mjs')).prepareProgressReport:planReportingTick;
   output(JSON.stringify(plan(await readState(a[0]),await readReporting(a[1]),await json(a[2]),a[3],a[4]??now()),null,2));break;
  }
  case 'task-timeline': {
   if(a.length!==2)throw new Error('task-timeline <manifest.json> <new-output-directory>');
   const {collectTaskTimeline,exportTaskTimeline}=await import('./task-timeline-input.mjs');
   const report=await collectTaskTimeline(await json(a[0]),dirname(resolve(a[0])));
   await exportTaskTimeline(report,resolve(a[1]));
   output(`Read-only partial task timeline: ${resolve(a[1],'timeline.md')}`);break;
  }
  case 'task-eval': {
   if(a.length!==2)throw new Error('task-eval <timeline-report.json> <new-output-directory>');
   const {exportTaskEvaluation}=await import('./task-eval.mjs');
   await exportTaskEvaluation(resolve(a[0]),resolve(a[1]));
   output(`Read-only evaluation candidates: ${resolve(a[1],'evaluation.md')}`);break;
  }
  case 'stats-managed-plan': {
   if(a.length!==3)throw new Error('stats-managed-plan <state.json> <authorized-scope.json> <new-plan.json>');const {planManagedMetrics}=await import('./managed-metrics.mjs');const plan=await planManagedMetrics(a[0],await json(a[1]));if([resolve(a[0]),resolve(a[1]),resolve(plan.policy.registryPath)].includes(resolve(a[2])))throw new Error('managed_plan_path_collision');await atomicWrite(resolve(a[2]),JSON.stringify(plan,null,2)+'\n',true);output(JSON.stringify({planId:plan.planId,teamId:plan.policy.teamId,policyPath:join(plan.policy.managedRoot,'policy.json')}));break;
  }
  case 'stats-managed-apply': {if(a.length!==1)throw new Error('stats-managed-apply <reviewed-plan.json>');const {applyManagedMetrics}=await import('./managed-metrics.mjs');output(JSON.stringify(await applyManagedMetrics(await json(a[0]))));break;}
  case 'stats-managed-ensure': {if(a.length<1||a.length>2)throw new Error('stats-managed-ensure <policy.json> [asOf]');const {ensureManagedMetrics}=await import('./managed-metrics.mjs');const result=await ensureManagedMetrics(a[0],a[1]?{asOf:a[1]}:{});output(JSON.stringify({changed:result.changed,manifestPath:result.manifestPath,cache:result.cache,journal:result.journal,policy:result.summary}));break;}
  case 'stats-managed-refresh': {if(a.length<1||a.length>2)throw new Error('stats-managed-refresh <policy.json> [asOf]');const {refreshManagedMetrics}=await import('./managed-metrics.mjs');output(JSON.stringify(await refreshManagedMetrics(a[0],a[1]?{asOf:a[1]}:{}),null,2));break;}
  case 'stats-managed-revoke': {if(a.length!==1)throw new Error('stats-managed-revoke <policy.json>');const {revokeManagedMetrics}=await import('./managed-metrics.mjs');output(JSON.stringify(await revokeManagedMetrics(a[0])));break;}
  case 'stats-managed-observe': {if(a.length!==2)throw new Error('stats-managed-observe <existing-v1-observation-allowlist.json> <approved-policy-paths.json>');const {enableObservationTeams}=await import('./managed-metrics.mjs');output(JSON.stringify(await enableObservationTeams(a[0],await json(a[1]))));break;}
  case 'stats-managed-step': {
   if(a.length<6||a[4]!=='--')throw new Error('stats-managed-step <policy.json> <own-taskId> <stepId> <new-receipt.json> -- <executable> [args]');const {managedStepRequest,runManagedStep}=await import('./managed-metrics.mjs'),request=await managedStepRequest(a[0],a[1],a[2]),result=await runManagedStep(a[0],request,a[3],a.slice(5));output(JSON.stringify(result,null,2));return result;
  }
  case 'stats-managed-begin': {if(a.length!==4)throw new Error('stats-managed-begin <policy.json> <own-taskId> <stepId> <new-receipt.json>');const {managedStepRequest,beginManagedActivity}=await import('./managed-metrics.mjs');output(JSON.stringify(await beginManagedActivity(a[0],await managedStepRequest(a[0],a[1],a[2]),a[3]),null,2));break;}
  case 'stats-managed-end': {if(a.length!==3)throw new Error('stats-managed-end <policy.json> <taskId> <receipt.json>');const {endManagedActivity}=await import('./managed-metrics.mjs');output(JSON.stringify(await endManagedActivity(a[0],a[1],a[2]),null,2));break;}
  case 'stats-source-plan': {
   if(a.length!==4||resolve(a[2])===resolve(a[3]))throw new Error('stats-source-plan <state.json> <manifest.json> <explicit-candidates.json> <new-plan.json>');
   const {planSources,writeSourcePlan}=await import('./source-onboarding.mjs');const plan=await planSources(a[0],a[1],await json(a[2]));await writeSourcePlan(a[3],plan);output(JSON.stringify({planId:plan.planId,revision:plan.after.revision,sourceCount:plan.after.sources.length,planPath:resolve(a[3])}));break;
  }
  case 'stats-source-apply': {
   if(a.length!==3)throw new Error('stats-source-apply <state.json> <manifest.json> <reviewed-plan.json>');const {applySources}=await import('./source-onboarding.mjs');output(JSON.stringify(await applySources(a[0],a[1],await json(a[2]))));break;
  }
  case 'stats-source-status': {
   if(a.length<2||a.length>3)throw new Error('stats-source-status <state.json> <cache-directory> [window-query.json]');const {querySourceStatus}=await import('./stats-query.mjs');const state=await readState(a[0]);const {readStatsIndex}=await import('./stats-collector.mjs');const index=await readStatsIndex(resolve(a[1]));if(index.teamId!==state.team.id)throw new Error('source_team_mismatch');output(JSON.stringify(await querySourceStatus(resolve(a[1]),state.members,a[2]?await json(a[2]):{}),null,2));break;
  }
  case 'stats-refresh': {
   if(a.length<2||a.length>3)throw new Error('stats-refresh <verified-manifest.json> <dedicated-cache-directory> [asOf]');
   const {refreshStats}=await import('./stats-collector.mjs');output(JSON.stringify(await refreshStats(resolve(a[0]),resolve(a[1]),a[2]?{asOf:a[2]}:{}),null,2));break;
  }
  case 'stats-query': {
   if(a.length!==2)throw new Error('stats-query <cache-directory> <query.json>');
   const {queryStats}=await import('./stats-query.mjs');output(JSON.stringify(await queryStats(resolve(a[0]),await json(a[1])),null,2));break;
  }
  case 'stats-step-run': {
   if(a.length<7||a[5]!=='--')throw new Error('stats-step-run <state.json> <approved-manifest.json> <sourceId> <step-request.json> <new-workflow-receipt.json> -- <executable> [args]');
   const {runActivityStep}=await import('./activity-workflow.mjs');const result=await runActivityStep(a[0],a[1],a[2],await json(a[3]),a[4],a.slice(6));output(JSON.stringify(result,null,2));return result;
  }
  case 'stats-activity-begin': {
   if(a.length!==4)throw new Error('stats-activity-begin <verified-manifest.json> <sourceId> <explicit-context.json> <new-receipt.json>');
   const {beginActivity}=await import('./stats-activity.mjs');output(JSON.stringify(await beginActivity(a[0],a[1],await json(a[2]),a[3]),null,2));break;
  }
  case 'stats-activity-end': {
   if(a.length!==2)throw new Error('stats-activity-end <verified-manifest.json> <receipt.json>');
   const {endActivity}=await import('./stats-activity.mjs');output(JSON.stringify(await endActivity(a[0],a[1]),null,2));break;
  }
  case 'stats-activity': {
   if(a.length!==3)throw new Error('stats-activity <verified-manifest.json> <sourceId> <activity-event.json>');
   const {recordActivity}=await import('./stats-activity.mjs');output(JSON.stringify(await recordActivity(a[0],a[1],await json(a[2])),null,2));break;
  }
  case 'metrics-import': {
   if(a.length!==3)throw new Error('metrics-import <ledger.json> <source.json> <new-ledger.json>');
   const {validateUsage,mergeUsage}=await import('./metrics-usage.mjs');
   const ledger=validateUsage(await json(a[0])),descriptor=await json(a[1]),fields=['path','hostId','threadId','sourceRef'];
   if(!descriptor||typeof descriptor!=='object'||Array.isArray(descriptor)||Object.keys(descriptor).length!==fields.length||!Object.keys(descriptor).every(key=>fields.includes(key)))throw new Error('Unknown field or invalid source descriptor');
   if(typeof descriptor.path!=='string'||descriptor.path.trim()===''||typeof descriptor.sourceRef!=='string'||descriptor.sourceRef.trim()==='')throw new Error('Invalid source descriptor');
   for(const key of ['hostId','threadId'])if(typeof descriptor[key]!=='string'||!/^[a-zA-Z0-9][a-zA-Z0-9_.:-]{0,127}$/.test(descriptor[key]))throw new Error(`Invalid ${key}`);
   const sourcePath=resolve(dirname(resolve(a[1])),descriptor.path),{readCodexUsageSource}=await import('./metrics-input.mjs');
   const parsed=await readCodexUsageSource(sourcePath,{hostId:descriptor.hostId,threadId:descriptor.threadId,sourceRef:descriptor.sourceRef});
   const merged=mergeUsage(ledger,parsed.records,parsed.diagnostics,parsed.observations),{atomicWrite}=await import('./store.mjs');
   await atomicWrite(resolve(a[2]),JSON.stringify(merged,null,2)+'\n',true);
   output(`Imported ${parsed.records.length} observed usage record(s) into a new ledger; no directory scan`);break;
  }
  case 'metrics': case 'metrics-export': {
   const usage=command==='metrics'?'metrics <state.json> <ledger.json> [asOf]':'metrics-export <state.json> <ledger.json> <new-output-directory> [asOf]';
   if((command==='metrics'&&(a.length<2||a.length>3))||(command==='metrics-export'&&(a.length<3||a.length>4)))throw new Error(usage);
   const {readRawState}=await import('./store.mjs'),{buildMetrics}=await import('./metrics.mjs');
   const report={...buildMetrics(await readRawState(a[0]),await json(a[1]),a[command==='metrics'?2:3]??now()),sourceScope:{kind:'recorded-state-snapshot',registryRefreshed:false,liveTelemetry:false}};
   if(command==='metrics'){output(JSON.stringify(report,null,2));break;}
   const {exportMetrics}=await import('./metrics-export.mjs');await exportMetrics(report,resolve(a[2]));
   output(`Offline historical metrics snapshot: ${resolve(a[2],'index.html')}`);break;
  }
  case 'metrics-daily': case 'metrics-daily-export': {
   const usage=command==='metrics-daily'?'metrics-daily <state.json> <ledger.json> <options.json>':'metrics-daily-export <state.json> <ledger.json> <options.json> <new-output-directory>';
   if((command==='metrics-daily'&&a.length!==3)||(command==='metrics-daily-export'&&a.length!==4))throw new Error(usage);
   const {readRawState}=await import('./store.mjs'),{buildDailyView,exportDailyMetrics}=await import('./metrics-daily-export.mjs');
   const rawOptions=await json(a[2]),hasMcp=rawOptions!==null&&typeof rawOptions==='object'&&!Array.isArray(rawOptions)&&Object.hasOwn(rawOptions,'mcpObservations');
   const {mcpObservations,...dailyOptions}=hasMcp?rawOptions:{mcpObservations:null,...rawOptions};
   let serverInput=null;
   if(hasMcp){const {readMcpObservationManifest}=await import('./metrics-mcp-input.mjs');serverInput=await readMcpObservationManifest(mcpObservations,dirname(resolve(a[2])));}
   const view=buildDailyView(await readRawState(a[0]),await json(a[1]),dailyOptions,serverInput);
   if(command==='metrics-daily'){output(JSON.stringify(view,null,2));break;}
   await exportDailyMetrics(view,resolve(a[3]));output(`Offline daily metrics snapshot: ${resolve(a[3],'index.html')}`);break;
  }
  case 'init': { if(a.length<2||a.length>3) throw new Error('init <config.json> <state.json> [at]'); const s=createState(await json(a[0]),a[2]??now()); await initialize(a[1],s); output(`Initialized version ${s.version}`); break; }
  case 'apply': { if(a.length!==3||!/^\d+$/.test(a[2])) throw new Error('apply <state.json> <event.json> <expectedVersion>'); const s=await transact(a[0],Number(a[2]),await json(a[1])); output(`Applied version ${s.version}`); break; }
  case 'dashboard': {
   const codexLinks=a.at(-1)==='--codex-links',values=codexLinks?a.slice(0,-1):a;
   if(values.length<2||values.length>3||values.slice(2).some(x=>x.startsWith('--')))throw new Error('dashboard <state.json> <new-output-directory> [asOf] [--codex-links]');
   const {exportDashboard}=await import('./dashboard-export.mjs');
   const manifest=await exportDashboard(await readState(values[0]),resolve(values[1]),values[2]??now(),{codexLinks});
   output(`Read-only dashboard v${manifest.sourceVersion}: ${resolve(a[1],'index.html')} (${manifest.pages.length} pages)`);break;
  }
  case 'dashboard-serve': {
   const usage='dashboard-serve <state.json> [--port <0..65535>] [--team <team-id> --source-manifest <manifest.json> --stats-cache <cache-directory>] [--codex-links] [--metrics-report <report.json>] [--timeline-report <report.json> | --timeline-index <index.json>]';
   if(!a[0]||a[0].startsWith('--'))throw new Error(usage);
   let port=4319,codexLinks=false,seenPort=false,metricsReportPath=null,timelineReportPath=null,timelineIndexPath=null,teamId=null,sourceManifestPath=null,statsCachePath=null;
   for(let i=1;i<a.length;i++){
    if(a[i]==='--codex-links'&&!codexLinks){codexLinks=true;continue;}
    if(a[i]==='--team'&&teamId===null&&a[i+1]&&!a[i+1].startsWith('--')){teamId=a[++i];continue;}
    if(a[i]==='--source-manifest'&&sourceManifestPath===null&&a[i+1]&&!a[i+1].startsWith('--')){sourceManifestPath=a[++i];continue;}
    if(a[i]==='--stats-cache'&&statsCachePath===null&&a[i+1]&&!a[i+1].startsWith('--')){statsCachePath=a[++i];continue;}
    if(a[i]==='--metrics-report'&&metricsReportPath===null&&a[i+1]&&!a[i+1].startsWith('--')){metricsReportPath=a[++i];continue;}
    if(a[i]==='--timeline-report'&&a[i+1]&&!a[i+1].startsWith('--')){timelineReportPath??=[];timelineReportPath.push(a[++i]);continue;}
    if(a[i]==='--timeline-index'&&timelineIndexPath===null&&a[i+1]&&!a[i+1].startsWith('--')){timelineIndexPath=a[++i];continue;}
    if(a[i]==='--port'&&!seenPort&&/^\d+$/.test(a[i+1]??'')){seenPort=true;port=Number(a[++i]);continue;}
    throw new Error(usage);
   }
   const {startDashboardServer}=await import('./dashboard-live.mjs');
   const service=await startDashboardServer({statePath:a[0],port,codexLinks,metricsReportPath,timelineReportPath,timelineIndexPath,teamId,sourceManifestPath,statsCachePath});
   output(`Read-only Team Dashboard · ${teamId?'团队总览 / 任务进度 / 指标统计':'任务进度 / 指标统计'}: ${service.url}\n${teamId?'Visible page requests state every 5 seconds and bounded incremental statistics every 30 seconds.':'Visible work tab checks every 5 seconds; metrics reads a bound report on demand, without collection.'} No Agent wakeups. Ctrl+C stops this local service.`);
   return service;
  }
  case 'snapshot': case 'render': { if(a.length<2||a.length>4) throw new Error('snapshot|render <state.json> <new-output-directory> [asOf] [roundId]'); const v=await exportView(await readState(a[0]),resolve(a[1]),a[2]??now(),a[3]??null); output(`Read-only snapshot ${v.snapshotId}: ${resolve(a[1])}`); break; }
  case 'demo': { if(a.length!==1) throw new Error('demo <new-output-directory>'); const directory=resolve(a[0]); await mkdir(dirname(directory),{recursive:true}); await mkdir(directory); const s=demoState(); await initialize(join(directory,'state.json'),s); const v=await exportView(s,join(directory,'view'),'2026-09-05T01:00:00.000Z','round-demo'); output(`FIXTURE / 模拟来源: ${join(directory,'view','index.html')}\nSnapshot ${v.snapshotId}`); break; }
  default: throw new Error('Commands: start, attach, detach, resume, register-worker, queue-task, start-task, cancel-queued, cancel-stopped, dispatch-plan, dispatch-freeze, dispatch-request, dispatch-export, delivery-plan, delivery-check, delivery-claim, supervision-plan, submission-notice, notice-request, receive-submission, pending-submissions, notice-track, notice-plan, notice-claim, notice-result, reporting-init, reporting-plan, reporting-apply, reporting-tick, reporting-progress, metrics-import, metrics, metrics-export, metrics-daily, metrics-daily-export, init, apply, snapshot, render, dashboard, dashboard-serve, demo. See docs/runtime-usage.md');
 }
}
export function wireServiceShutdown(service,target=process) {
 const stop=()=>{void service.close().catch(error=>{console.error(`Error: ${error.message}`);target.exitCode=1;});};
 target.once('SIGINT',stop);target.once('SIGTERM',stop);
 return ()=>{target.removeListener('SIGINT',stop);target.removeListener('SIGTERM',stop);};
}
if(process.argv[1]&&import.meta.url===pathToFileURL(resolve(process.argv[1])).href) run(process.argv.slice(2)).then(service=>{
 if(service?.phase==='finished'&&service.businessSuccess===false){process.exitCode=1;return;}
 if(!service?.close)return;
 wireServiceShutdown(service);
}).catch(error=>{console.error(error.code === 'NOTICE_MISMATCH' ? JSON.stringify({code:error.code,message:error.message}) : `Error: ${error.message}`);process.exitCode=1;});
