// Offline, temporary linked tests only. No transport. Never use with a real state.
import assert from 'node:assert/strict';
import {resolve, isAbsolute} from 'node:path';
import {realpath} from 'node:fs/promises';
import {createState,evolve} from '../src/runtime.mjs';
import {readState,transact} from '../src/store.mjs';
import {buildDispatchInput} from '../src/manager-dispatch-entry.mjs';
import {prepareManagerDispatch} from '../src/manager-operations-host.mjs';
import {dispatchRuntime} from '../src/dispatch-runtime.mjs';

const [mode,statePath,python,operationId,scope]=process.argv.slice(2);
assert(isAbsolute(process.env.TMPDIR));
assert((await realpath(process.cwd())).startsWith((await realpath(process.env.TMPDIR))+'/proposal-test-'));
assert.equal(statePath,resolve('.team/state.json'));
const teamId='proposal-test', roundId='trial', workerId='worker';
const at=new Date().toISOString(),source={kind:'manual',ref:'offline-synthetic-no-transport'};
const actor=id=>({hostId:'test-host',threadId:'synthetic-'+id});
const caller=actor('manager');
if(mode==='create'){
  const members=['Manager','Liaison','Worker'].map(role=>{
    const id=role.toLowerCase();
    return {id,role,name:role,lifecycle:'active',binding:id==='liaison'?{status:'unbound'}:{status:'bound',...actor(id)}};
  });
  let s=createState({teamId,name:'Synthetic',source,members},at);
  s=evolve(s,{type:'attachInvite',id:'invite',actor:'manager',at,source,caller,target:actor('liaison'),
    expiresAt:new Date(Date.now()+600000).toISOString()},0);
  s=evolve(s,{type:'attachConfirm',id:'confirmed',actor:'liaison',caller:actor('liaison'),at,source,
    invitationId:'invite',invitationVersion:1},1);
  console.log(JSON.stringify(s));
}else{
  assert.equal(await realpath(statePath),statePath);
  const options={python};
  let s=await readState(statePath,options);
  assert.equal(s.team.id,teamId);
  const event=async(type,fields={})=>{
    s=await transact(statePath,s.version,{type,id:type+s.version,actor:'manager',at,source,roundId,...fields},options);
  };
  if(mode==='prepare'){
    if(!s.rounds.length)await event('openRound',{title:'Synthetic round'});
    const input=buildDispatchInput({operationId,caller,statePath,teamId,roundId,workerId,expectedVersion:s.version,
      mode:'legacy',reason:'before_dispatch',title:'Test task',required:true,
      brief:{text:'Offline only',scope,materialRefs:['sample'],authorizationRef:'test',dependencyRef:'none'},
      admission:{native:{host_id:'test-host',thread_id:'synthetic-worker',status:'idle',evidence_ref:'mock'}},
      baseline:{outcome:'not-attempted',evidence_ref:'unsent'},hostEvidencePath:resolve('mock.json')});
    const p=await prepareManagerDispatch({...input,options});
    assert.equal(p.status,'prepared',JSON.stringify(p.stages));
    const result=await dispatchRuntime({statePath,registryPath:s.registry.registryPath,options,
      request:{...p.resultRequestBase,result:{outcome:'accepted',evidence_ref:'mock',summary:'Simulated acknowledgement'}}});
    assert.equal(result.status,'recorded',JSON.stringify(result));
  }else{
    const taskId=s.tasks.at(-1).id;
    assert(['rework','approve'].includes(mode));
    const id=(mode==="rework"?"v1":"v2")+(s.tasks.length>1?"-second":"");
    await event('submit',{actor:'worker',taskId,id,summary:id,caller:actor('worker'),
      submission:{taskId,summary:id,files:[],verification:[],gaps:[],artifacts:[
        {path:'synthetic',sha256:(mode==='rework'?'a':'b').repeat(64),verification:'matched',evidenceRef:id}]}});
    await event('review',{taskId});
    await event(mode,{taskId,summary:mode,...(mode==='approve'?{evidence:['synthetic-check']}: {})});
  }
}
