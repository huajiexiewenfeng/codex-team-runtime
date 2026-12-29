import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import {fileURLToPath} from 'node:url';
import {spawn} from 'node:child_process';
import {createHash} from 'node:crypto';
import {fingerprint} from '../src/manager-operations-contract.mjs';
import {originForeground} from '../scripts/origin-foreground-functions-exec.js';

const hash=x=>createHash('sha256').update(x).digest('hex');
const script=fileURLToPath(new URL('../scripts/origin-foreground.mjs',import.meta.url));
const iso=ms=>new Date(Date.now()+ms).toISOString();
const mac=(title,fn)=>test(title,{skip:process.platform!=='darwin',timeout:15000},fn);

// Python stdlib supplies a local PTY for only this synthetic foreground child.
function pipe(t){
  let child,buffer='',done=false;
  const read=()=>new Promise((resolve,reject)=>{
    const deadline=Date.now()+3500;
    function poll(){
      if(buffer.includes('\n')){
        const i=buffer.indexOf('\n');
        const output=buffer.slice(0,i);buffer=buffer.slice(i+1);
        resolve({output,session_id:10});return;
      }
      if(done || Date.now()>deadline)return reject(Error('pipe unavailable'));
      setTimeout(poll,5);
    }
    poll();
  });
  t.after(()=>child?.stdin.end());
  return {
    async exec_command({cmd,tty,login}){
      assert.equal(tty,true);assert.equal(login,false);
      assert.equal(cmd,"umask 077; exec /usr/bin/env -i '"+process.execPath+"' '"+script+"'");
      child=spawn('/usr/bin/python3',['-IBS','-c',`
import os,pty,sys,subprocess,select
master,slave=pty.openpty()
proc=subprocess.Popen(['/bin/sh','-c',sys.argv[1]],stdin=slave,stdout=slave)
os.close(slave)
try:
 while True:
  ready,_,_=select.select([0,master],[],[],4)
  if not ready:break
  for source in ready:
   data=os.read(source,4096)
   if not data:sys.exit()
   os.write(master if source==0 else 1,data)
finally:
 os.close(master)
 if proc.poll() is None:
  proc.terminate()
 proc.wait()
`,cmd],{stdio:['pipe','pipe','pipe']});
      child.stdout.setEncoding('utf8');
      child.stdout.on('data',chunk=>buffer+=chunk);
      child.on('close',()=>done=true);
      child.stdin.on('error',()=>{});
      return read();
    },
    async write_stdin({session_id,chars}){
      assert.equal(session_id,10);if(done)throw Error('gone');
      child.stdin.write(chars);
      return read();
    }
  };
}

function setup(t,kind='worker'){
  const root=fs.realpathSync(fs.mkdtempSync(path.join(os.tmpdir(),'foreground-')));
  t.after(()=>fs.rmSync(root,{recursive:true,force:true}));
  const memory=new Map(),tools=pipe(t);
  const origin={originThreadId:'owner',originTurnId:'turn',originRef:'origin:'+hash('key'),
    teamId:'team',managerId:'m',expiresAt:iso(1800000)};
  const scope={...origin,liaisonId:'l',workerId:'w',workId:'work'};
  const actor={hostId:'local',threadId:'owner',turnId:'turn'};
  const options={tools,store:(k,v)=>memory.set(k,structuredClone(v)),load:k=>structuredClone(memory.get(k)),
    node:process.execPath,script,slot:'test',readActor:()=>actor};
  const fresh=()=>Function('return ('+originForeground.toString()+')')()(options);
  const request=()=>({root,kind,origin});
  const file=path.join(root,kind+'.json');
  const taskId='task-'+fingerprint(['team','work','new-task']).slice(0,48),attemptId='e04-'+hash('attempt');
  const body=' 合成 🧭\r\n独立证据 $  ';
  const prompt=kind==='plan'?body:['[codex-team-runtime E04/v1]','Team: team','Round: r','Task: '+taskId,
    'Attempt: '+attemptId,'',body].join('\n');
  const target={hostId:'local',threadId:kind==='plan'?'l':'w',prompt};
  const expected=kind==='plan'?{teamId:'team',managerId:'m',liaisonId:'l',workerId:'w',workId:'work',prompt}:
    {version:1,...origin,expiresAt:iso(600000),workerId:'w',workId:'work',roundId:'r',taskId,attemptId,
      inputFingerprint:hash('input'),hostRequest:{tool:'mcp__codex_app__send_message_to_thread',arguments:target}};
  const bytes=JSON.stringify(expected),sha256=hash(bytes);
  function complete(){
    fs.writeFileSync(file,bytes,{flag:'wx',mode:0o600});
    return {file,sha256,proof:{scope,managerId:'m',managerTurnId:'mt',actorThreadId:'owner',
      actorTurnId:'turn',hostId:'local',managerCompletedAt:iso(0),managerFinal:['work',sha256,taskId,attemptId].join('\n'),
      approved:true,bindings:true,available:true,allowed:true,unattempted:true,online:true,fresh:true,
      expected:structuredClone(expected)}};
  }
  const open=async()=>{
    const result=await fresh().open(request);
    assert.equal(result.status,'opened');return result.startedAt;
  };
  return {root,tools,memory,actor,fresh,open,request,complete,target};
}
for(const kind of ['plan','worker'])mac(kind+' PTY in two foreground cells, exact args and receipt, replay refused',async t=>{
  const f=setup(t,kind),began=await f.open();
  assert.equal((await f.fresh().open(f.request)).status,'hold');
  const p=f.complete(),raw={isError:false,content:[{type:'text',text:JSON.stringify({threadId:f.target.threadId,turnId:'t'})}]};
  let calls=0;
  const action=args=>{calls++;assert.deepEqual(args,f.target);return raw;};
  const r=await f.fresh().finish(meta=>{assert.deepEqual(meta,{kind,startedAt:began});return p;},action);
  assert.equal(r.status,'recorded');assert.equal(r.receipt.status,'accepted');
  const bytes=fs.readFileSync(r.receipt.path);
  assert.equal(hash(bytes),r.receipt.sha256);assert.deepEqual(JSON.parse(bytes).raw,raw);
  assert.equal((await f.fresh().finish(()=>p,action)).status,'hold');assert.equal(calls,1);
  assert.ok(!JSON.stringify([...f.memory]).includes('合成'));
});
for(const [name,edit] of [
  ['wrong turn',(p,f)=>f.actor.turnId='other'],
  ['host refusal',p=>p.proof.allowed=false],
  ['old intent',p=>p.proof.unattempted=false],
  ['wrong digest',p=>p.sha256=hash('wrong')],
  ['changed expected',p=>p.proof.expected.workId='other'],
  ['file substitution',p=>fs.appendFileSync(p.file,' ')],
  ['serialized proof instead of reader',()=>{}]
])mac(name+' does not invoke host',async t=>{
  const f=setup(t);await f.open();const p=f.complete();edit(p,f);
  let calls=0;
  const r=await f.fresh().finish(name.startsWith('serialized')?p:()=>p,()=>calls++);
  assert.equal(r.status,'hold');assert.equal(calls,0);
});
mac('preexisting manager packet cannot start a new activation',async t=>{
  const f=setup(t),p=f.complete();await f.open();
  const r=await f.fresh().finish(()=>p,()=>{throw Error('unexpected');});
  assert.equal(r.status,'hold');
});
mac('loss of host after claim keeps intent and never retries',async t=>{
  const f=setup(t);await f.open();const p=f.complete();
  let calls=0;
  const run=()=>f.fresh().finish(()=>p,()=>{calls++;throw Error('unavailable');});
  assert.equal((await run()).status,'unknown');
  assert.equal((await run()).status,'hold');assert.equal(calls,1);
  assert.equal(fs.readdirSync(f.root).filter(x=>x.endsWith('.intent')).length,1);
  assert.ok(!fs.readdirSync(f.root).some(x=>x.endsWith('.receipt.json')));
});
mac('expired scope refuses opening',async t=>{
  const f=setup(t),s=f.request();s.origin.expiresAt=iso(-100);
  assert.equal((await f.fresh().open(()=>s)).status,'hold');
});
mac('receipt acknowledgement lost: no retry, durable evidence retained',async t=>{
  const f=setup(t);await f.open();const p=f.complete();
  const original=f.tools.write_stdin;
  // The test harness only supplies an isolated PTY, never a native send tool.
  const fault={...f.tools,write_stdin:async request=>{
    const response=await original(request);
    if(JSON.parse(request.chars).phase==='record')throw Error('lost acknowledgement');
    return response;
  }};
  const api=originForeground({node:process.execPath,script,slot:'test',tools:fault,
    store:(k,v)=>f.memory.set(k,v),load:k=>f.memory.get(k),readActor:()=>f.actor});
  let calls=0;
  const action=()=>{calls++;return {isError:false,structuredContent:{threadId:'w'}};};
  assert.equal((await api.finish(()=>p,action)).status,'unknown');
  assert.equal((await f.fresh().finish(()=>p,action)).status,'hold');assert.equal(calls,1);
  assert.equal(fs.readdirSync(f.root).filter(x=>x.endsWith('.receipt.json')).length,1);
});
mac('wrong actor after claim prevents action and preserves claim',async t=>{
  const f=setup(t);await f.open();const p=f.complete();
  let calls=0;
  const result=await f.fresh().finish(()=>{f.actor.turnId='changed';return p;},()=>calls++);
  assert.equal(result.status,'hold');assert.equal(calls,0);
  assert.ok(fs.readdirSync(f.root).some(x=>x.endsWith('.intent')));
});
