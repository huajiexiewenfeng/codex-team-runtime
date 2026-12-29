// Trusted original foreground only. No CLI, transport, permission discovery or resume.
import fs from 'node:fs';
import path from 'node:path';
import {createHash} from 'node:crypto';
import {isDeepStrictEqual as same} from 'node:util';
import {fingerprint} from '../src/manager-operations-contract.mjs';
import {assessNativeDispatchResult} from '../src/manager-dispatch-entry.mjs';

const hash=x=>createHash('sha256').update(x).digest('hex');
const requireFact=x=>{if(!x) throw Error('origin_delivery_hold');};
const id=x=>typeof x==='string'&&/^[a-zA-Z0-9][a-zA-Z0-9_.:-]{0,255}$/.test(x);
const fields=(x,keys)=>requireFact(x&&Object.getPrototypeOf(x)===Object.prototype&&
  same(Reflect.ownKeys(x).sort(),keys.split(' ').sort()));
const base='originThreadId originTurnId originRef teamId managerId expiresAt';
const extra='liaisonId workerId workId';
const ttl=900000;
function utc(s){
  requireFact(typeof s==='string'&&/^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d{3})?Z$/.test(s)
    &&new Date(s).toISOString()===(s.includes('.')?s:s.slice(0,-1)+'.000Z'));
  return Date.parse(s);
}
function directory(p){
  const s=fs.lstatSync(p);
  requireFact(path.isAbsolute(p)&&fs.realpathSync.native(p)===p&&s.isDirectory()&&
    s.uid===process.getuid()&&(s.mode&0o7777)===0o700);
}
function read(file){
  directory(path.dirname(file));
  requireFact(fs.realpathSync.native(file)===file);
  const fd=fs.openSync(file,fs.constants.O_RDONLY|fs.constants.O_NOFOLLOW|fs.constants.O_NONBLOCK);
  try{
    const s=fs.fstatSync(fd);
    requireFact(s.isFile()&&s.nlink===1&&s.uid===process.getuid()&&(s.mode&0o7777)===0o600&&s.size<=1048576);
    const bytes=fs.readFileSync(fd);
    requireFact(bytes.length===s.size);
    return bytes;
  }finally{fs.closeSync(fd);}
}
function exclusive(root,name,bytes){
  directory(root);
  const file=path.join(root,name);
  const fd=fs.openSync(file,'wx',0o600);
  try{fs.writeFileSync(fd,bytes);fs.fsyncSync(fd);}finally{fs.closeSync(fd);}
  const dir=fs.openSync(root,fs.constants.O_RDONLY|fs.constants.O_DIRECTORY|fs.constants.O_NOFOLLOW);
  try{fs.fsyncSync(dir);}finally{fs.closeSync(dir);}
  requireFact(read(file).equals(Buffer.from(bytes)));
  return file;
}
function matchFinal(text,value){
  const words=text.split(/\s+/);
  requireFact(words.filter(w=>w===value).length===1);
}
function payload(kind,s,x,final,now){
  if(kind==='plan'){
    fields(x,'teamId managerId '+extra+' prompt');
    for(const k of ('teamId managerId '+extra).split(' '))requireFact(x[k]===s[k]);
    return {hostId:'local',threadId:s.liaisonId,prompt:x.prompt};
  }
  fields(x,'version '+base+' workerId workId taskId roundId attemptId inputFingerprint hostRequest');
  for(const k of 'originThreadId originTurnId originRef teamId managerId workerId workId'.split(' '))
    requireFact(x[k]===s[k]);
  requireFact(x.version===1&&id(x.roundId)&&x.taskId==='task-'+fingerprint([s.teamId,s.workId,'new-task']).slice(0,48)
    &&typeof x.attemptId==='string'&&/^e04-[a-f0-9]{64}$/.test(x.attemptId)
    &&typeof x.inputFingerprint==='string'&&/^[a-f0-9]{64}$/.test(x.inputFingerprint));
  matchFinal(final,x.taskId); matchFinal(final,x.attemptId);
  const end=utc(x.expiresAt);
  requireFact(end>now&&end<=Math.min(utc(s.expiresAt),now+ttl));
  fields(x.hostRequest,'tool arguments');
  const a=x.hostRequest.arguments;
  fields(a,'hostId threadId prompt');
  const header=['[codex-team-runtime E04/v1]','Team: '+s.teamId,'Round: '+x.roundId,
    'Task: '+x.taskId,'Attempt: '+x.attemptId,'',''].join('\n');
  requireFact(x.hostRequest.tool==='mcp__codex_app__send_message_to_thread'&&a.hostId==='local'
    &&a.threadId===s.workerId&&typeof a.prompt==='string'&&a.prompt.startsWith(header)&&a.prompt.slice(header.length).trim());
  return a;
}

export function openDelivery(root,kind,origin,verify){
  directory(root);
  fields(origin,base);
  const fixed=structuredClone(origin), startedAt=Date.now(), tick=performance.now();
  requireFact(['plan','worker'].includes(kind)&&typeof verify==='function'&&
    [fixed.teamId,fixed.originThreadId,fixed.originTurnId,fixed.managerId].every(id)&&
    typeof fixed.originRef==='string'&&/^origin:[a-f0-9]{64}$/.test(fixed.originRef)&&utc(fixed.expiresAt)>startedAt);
  let used=false;
  function claim(file){
    requireFact(!used);used=true;
    requireFact(path.basename(file)===kind+'.json');
    const bytes=read(file), sha256=hash(bytes), x=JSON.parse(bytes.toString('utf8'));
    requireFact(Buffer.from(JSON.stringify(x)).equals(bytes));
    const proof=verify(Object.freeze({kind,sha256,startedAt}));
    const {scope:s,managerFinal:final,managerTurnId}=proof;
    fields(s,base+' '+extra);
    for(const k of Object.keys(fixed))requireFact(s[k]===fixed[k]);
    requireFact(extra.split(' ').every(k=>id(s[k]))&&
      new Set([s.originThreadId,s.managerId,s.workerId,s.liaisonId]).size===4&&
      proof.hostId==='local'&&proof.managerId===s.managerId&&proof.actorThreadId===s.originThreadId&&proof.actorTurnId===s.originTurnId&&
      id(managerTurnId)&&managerTurnId!==s.originTurnId&&same(proof.expected,x)&&
      ['approved','bindings','available','allowed','unattempted','online','fresh'].every(k=>proof[k]===true));
    const completed=utc(proof.managerCompletedAt);
    const born=fs.lstatSync(file).birthtimeMs;
    requireFact(born>startedAt&&born<=completed+1&&completed>startedAt&&completed<=Date.now()&&typeof final==='string');
    matchFinal(final,sha256); matchFinal(final,s.workId);
    const args=Object.freeze(payload(kind,s,x,final,Date.now()));
    requireFact(typeof args.prompt==='string'&&args.prompt.isWellFormed()&&args.prompt.trim()&&!args.prompt.includes('\0'));
    const expires=Math.min(utc(s.expiresAt),kind==='worker'?utc(x.expiresAt):Infinity);
    function live(){
      requireFact(Date.now()>=completed&&Date.now()<expires&&Math.abs((performance.now()-tick)-(Date.now()-startedAt))<5000&&read(file).equals(bytes));
    }
    live();
    // One topic per team and original user receipt. Never erase partial claims.
    const topic=hash(JSON.stringify([s.originRef,s.teamId]));
    const binding=JSON.stringify([...base.split(' '),...extra.split(' ')].map(k=>s[k]));
    const name=topic+'.scope';
    try{exclusive(root,name,binding);}catch(e){
      requireFact(e.code==='EEXIST'&&read(path.join(root,name)).equals(Buffer.from(binding)));
    }
    const key=topic+'.'+kind;
    const attemptId=kind==='worker'?x.attemptId:'plan-'+sha256;
    const inputFingerprint=kind==='worker'?x.inputFingerprint:sha256;
    exclusive(root,key+'.intent',JSON.stringify({managerTurnId,startedAt,sha256,attemptId,inputFingerprint}));
    exclusive(root,attemptId+'.claim',key);
    live();
    let recorded=false;
    function record(raw){
      requireFact(!recorded);recorded=true;
      const receipt={attemptId,inputFingerprint,raw};
      const body=JSON.stringify(receipt);
      requireFact(raw&&typeof raw==='object'&&same(JSON.parse(body),receipt)&&Buffer.byteLength(body)<=1048576);
      const saved=exclusive(root,key+'.receipt.json',body);
      return {path:saved,sha256:hash(body),status:assessNativeDispatchResult(raw,args)};
    }
    return {arguments:args,record};
  }
  return Object.assign(claim,{startedAt});
}
