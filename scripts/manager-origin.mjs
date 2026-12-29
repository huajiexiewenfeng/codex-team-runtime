// Trusted Manager foreground only. No transport, CLI, replay or repair path.
import fs from 'node:fs';
import path from 'node:path';
import {createHash} from 'node:crypto';
import {isDeepStrictEqual as same} from 'node:util';
import {managerOperationsBridge} from './manager-operations-bridge.mjs';
import {buildDispatchInput,assessNativeDispatchResult} from '../src/manager-dispatch-entry.mjs';
import {fingerprint,operationPrefix} from '../src/manager-operations-contract.mjs';
import {atomicWrite,readState} from '../src/store.mjs';

const sha=x=>createHash('sha256').update(x).digest('hex');
const need=x=>{if(!x)throw Error('unverified');};
const id=x=>typeof x==='string' && /^[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}$/.test(x);
const hold=stage=>({status:'hold',stage,sendNow:false});
function utc(x){
  need(typeof x==='string' && /^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d{3})?Z$/.test(x));
  const n=Date.parse(x);
  need(new Date(n).toISOString()===(x.includes('.')?x:x.replace('Z','.000Z')));
  return n;
}
function privateDir(p){
  const s=fs.lstatSync(p);
  need(path.isAbsolute(p) && fs.realpathSync.native(p)===p && s.isDirectory() &&
    s.uid===process.getuid() && (s.mode&0o7777)===0o700);
}
function read(p,expected){
  privateDir(path.dirname(p));
  const fd=fs.openSync(p,fs.constants.O_RDONLY|fs.constants.O_NONBLOCK|fs.constants.O_NOFOLLOW);
  try{
    const s=fs.fstatSync(fd);
    need(s.isFile() && s.uid===process.getuid() && s.nlink===1 && (s.mode&0o7777)===0o600 && s.size<=1048576);
    const bytes=fs.readFileSync(fd), data=JSON.parse(bytes.toString('utf8'));
    if(expected!==undefined)need(sha(bytes)===expected && Buffer.from(JSON.stringify(data)).equals(bytes));
    return data;
  }finally{fs.closeSync(fd);}
}
function session(s,history){
  const {originThreadId,originTurnId,originRef,managerId,managerTurnId,workerId,workId,teamId,roundId}=s;
  need(same(Object.keys(s).sort(),('hostId managerId managerTurnId workerId originThreadId originTurnId originRef '+
    'teamId roundId workId statePath scopeExpiresAt startedAt active inScope exclusive online originOnly history').split(' ').sort()));
  need(s.hostId==='local' && s.active===true && s.inScope===true && s.online===true &&
    s.exclusive===true && s.originOnly===true && s.history===history &&
    [originThreadId,originTurnId,managerId,managerTurnId,workerId,workId,teamId,roundId].every(id) &&
    new Set([originThreadId,managerId,workerId]).size===3 && originTurnId!==managerTurnId &&
    typeof originRef==='string' && /^origin:[a-f0-9]{64}$/.test(originRef) &&
    fs.realpathSync.native(s.statePath)===s.statePath);
  const start=utc(s.startedAt),end=utc(s.scopeExpiresAt);
  need(start<=Date.now() && Date.now()<end);
  return {originThreadId,originTurnId,originRef,teamId,managerId,workerId,workId,roundId};
}
function checkInput(s,input,dir){
  const e=input.enqueueInput,p=input.prepareInput;
  need(input.statePath===s.statePath && input.hostEvidencePath===path.join(dir,'native.json') &&
    e.operationId===s.workId && e.teamId===s.teamId && e.roundId===s.roundId &&
    same(e.caller,{hostId:'local',threadId:s.managerId}) && input.brief.authorizationRef===s.originRef &&
    p.admission.native.thread_id===s.workerId && p.admission.native.host_id==='local' &&
    p.admission.native.status==='idle' && p.baseline.outcome==='not-attempted' &&
    input.brief.text.trim() && input.brief.text.isWellFormed() && !input.brief.text.includes('\0'));
}
function envelope(base,input,p,expiresAt){
  const {teamId,roundId,workerId}=base;
  const {taskId}=input.enqueueInput;
  const attemptId=p.resultRequestBase.attempt_id;
  need(p.status==='prepared' && p.sendNow===true && p.stages.enqueue.replayed===false &&
    p.stages.prepare.replayed===false && p.stages.prepare.attemptId===attemptId &&
    /^e04-[a-f0-9]{64}$/.test(attemptId) && p.inputFingerprint===fingerprint(input));
  const prompt='[codex-team-runtime E04/v1]\nTeam: '+teamId+'\nRound: '+roundId+
    '\nTask: '+taskId+'\nAttempt: '+attemptId+'\n\n'+input.brief.text;
  need(same(p.hostRequest,{tool:'mcp__codex_app__send_message_to_thread',
    arguments:{hostId:'local',threadId:workerId,prompt}}));
  return {version:1,...base,taskId,attemptId,inputFingerprint:p.inputFingerprint,expiresAt,hostRequest:p.hostRequest};
}

export function bindManagerOrigin(root,{python,readSession,readTask,readProof}){
  let started=false;
  async function perform(record){
    let stage='identity';
    try{
      privateDir(root);
      need(path.isAbsolute(python) && process.umask()===0o077);
      const s=structuredClone(await readSession());
      const history=record?'attempted':'fresh';
      const base=session(s,history);
      const dir=path.join(root,sha(JSON.stringify([s.originRef,s.teamId])));
      const request=path.join(dir,'request.json'),workerFile=path.join(dir,'worker.json');
      const bridge=(action,data)=>managerOperationsBridge(action,request,data,{python});
      const recheck=async()=>{
        const latest=structuredClone(await readSession());
        need(same(latest,s));session(latest,history);
      };
      if(!record){
        stage='new-task';
        const task=structuredClone(await readTask());
        need(!Object.hasOwn(task,'hostEvidencePath'));
        const input=buildDispatchInput({...task,hostEvidencePath:path.join(dir,'native.json')});
        checkInput(s,input,dir);
        const e=input.enqueueInput;
        const state=await readState(s.statePath,{python});
        need(state.schemaVersion===2 && state.registry.phase==='active' && state.team.id===s.teamId && state.version===e.expectedVersion &&
          !state.tasks.some(t=>t.id===e.taskId) &&
          !state.events.some(x=>x.taskId===e.taskId || x.id.startsWith(operationPrefix(e))));
        const mgr=state.members.find(m=>m.role==='Manager');
        need(mgr?.binding.hostId==='local' && mgr.binding.threadId===s.managerId && mgr.lifecycle==='active');
        const member=state.members.find(m=>m.id===e.workerId);
        need(member?.role==='Worker' && member.lifecycle==='active' && member.binding.hostId==='local' && member.binding.threadId===s.workerId);
        await recheck();
        stage='exclusive';
        fs.mkdirSync(dir,{mode:0o700});
        privateDir(dir);
        const begin=Date.now(),expiresAt=new Date(Math.min(begin+900000,utc(s.scopeExpiresAt))).toISOString();
        await atomicWrite(path.join(dir,'owner.json'),JSON.stringify({s,begin,expiresAt}),true);
        stage='save';
        const saved=await bridge('save',{input});
        need(saved.status==='saved' && saved.inputFingerprint===fingerprint(input) && same(read(request),input));
        await recheck();
        stage='entry_prepare';
        const prepared=await bridge('entry_prepare',{});
        need(prepared.sendClaimed===true && same(read(request),input));
        const packet=envelope(base,input,prepared,expiresAt);
        stage='fresh-claim';
        await recheck();
        need(Date.now()>=begin && Date.now()<utc(expiresAt));
        const bytes=JSON.stringify(packet);
        await atomicWrite(workerFile,bytes,true);
        need(same(read(workerFile,sha(bytes)),packet));
        await recheck();
        need(Date.now()>=begin && Date.now()<utc(expiresAt));
        return {status:'exported',sendNow:false,workerFile,sha256:sha(bytes),workId:s.workId,
          taskId:e.taskId,attemptId:packet.attemptId,expiresAt};
      }
      stage='proof';
      privateDir(dir);
      const proof=structuredClone(await readProof());
      need(proof.verified===true && ['originThreadId','originTurnId','managerId','managerTurnId','workId']
        .every(k=>proof[k]===s[k]) && [proof.workerSHA256,proof.receiptSHA256].every(x=>
          typeof x==='string' && /^[a-f0-9]{64}$/.test(x)));
      const owner=read(path.join(dir,'owner.json'));
      need(same(owner.s,{...s,history:'fresh'}) && owner.begin>=utc(s.startedAt) &&
        utc(owner.expiresAt)===Math.min(owner.begin+900000,utc(s.scopeExpiresAt)));
      const packet=read(workerFile,proof.workerSHA256),input=read(request);
      checkInput(s,input,dir);
      need(same(packet,envelope(base,input,read(request+'.prepared.json'),owner.expiresAt)));
      const evidence=read(proof.receiptFile,proof.receiptSHA256);
      need(same(evidence,{attemptId:packet.attemptId,inputFingerprint:packet.inputFingerprint,raw:proof.raw}) &&
        proof.raw && typeof proof.raw==='object' && !Array.isArray(proof.raw));
      await recheck();
      stage='entry_result';
      const result=await bridge('entry_result',evidence);
      need(result.status==='recorded' && result.attemptId===packet.attemptId);
      return {status:'recorded',sendNow:false,attemptId:packet.attemptId,
        outcome:assessNativeDispatchResult(evidence.raw,packet.hostRequest.arguments)};
    }catch{return hold(stage);}
  }
  return {
    prepare(...args){
      if(args.length || started)return Promise.resolve(hold('exclusive'));
      started=true;
      return perform(false);
    },
    record(...args){return args.length?Promise.resolve(hold('proof')):perform(true);}
  };
}
