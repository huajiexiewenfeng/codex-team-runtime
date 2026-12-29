// Trusted functions.exec declaration. The named slot is strictly session memory.
// No caller-supplied tickets, no transport fallback, no native tool replacement.
export function originForeground({tools,store,load,node,script,slot,readActor}){
  const need=x=>{if(!x)throw Error('hold');};
  const hash=x=>typeof x==='string' && /^[0-9a-f]{64}$/.test(x);
  const path=x=>typeof x==='string' && x.startsWith('/') && !/[\0\r\n']/.test(x);
  need(path(node) && path(script) && script.endsWith('/origin-foreground.mjs') &&
    typeof slot==='string' && /^[a-zA-Z0-9_-]{1,96}$/.test(slot));
  const key='private-origin:'+slot;
  const hold={status:'hold',sendNow:false};
  const run=tools.exec_command;
  const stdin=tools.write_stdin;
  const identity=async s=>{
    const actor=await readActor();
    need(actor.hostId==='local' && actor.threadId===s.originThreadId && actor.turnId===s.originTurnId);
  };
  function line(result,status,s){
    const msg=JSON.parse(result.output);
    need(msg.status===status && (s?msg.nonce===s.nonce:/^[a-f0-9]{48}$/.test(msg.nonce)));
    if(status!=='recorded')need(Number.isSafeInteger(result.session_id) && (!s || result.session_id===s.id));
    return msg;
  }
  async function write(s,packet,status){
    const chars=JSON.stringify({nonce:s.nonce,...packet})+'\n';
    need(chars.length<=2097152);
    const result=await stdin({session_id:s.id,chars,yield_time_ms:500,max_output_tokens:2048});
    return line(result,status,s);
  }
  async function abort(s){
    if(s)try{await stdin({session_id:s.id,chars:JSON.stringify({nonce:s.nonce,phase:'abort'})+'\n',
      yield_time_ms:250,max_output_tokens:64});}catch{}
  }
  async function open(readScope){
    let s;
    try{
      need(load(key)==null && typeof readScope==='function');
      store(key,{phase:'opening'});
      const scope=JSON.parse(JSON.stringify(await readScope()));
      const {kind,origin}=scope;
      await identity(origin);
      const result=await run({cmd:"umask 077; exec /usr/bin/env -i '"+node+"' '"+script+"'",
        login:false,tty:true,yield_time_ms:750,max_output_tokens:256});
      const ready=line(result,'ready');
      s={id:result.session_id,nonce:ready.nonce,kind,originThreadId:origin.originThreadId,
        originTurnId:origin.originTurnId,teamId:origin.teamId,managerId:origin.managerId,originRef:origin.originRef};
      const {startedAt,until}=await write(s,{phase:'open',scope},'opened');
      need(Number.isSafeInteger(startedAt) && until> Date.now() && until<=startedAt+900000);
      store(key,{...s,startedAt,until,phase:'opened'});
      return {status:'opened',startedAt};
    }catch{await abort(s);return hold;}
  }
  async function finish(verify,authorizedAction){
    let s,attempted=false;
    try{
      const current=load(key);
      need(current?.phase==='opened');
      store(key,{phase:'consumed'});
      s=current;
      need(typeof verify==='function' && typeof authorizedAction==='function' && Date.now()<s.until);
      await identity(s);
      const {file,sha256,proof}=JSON.parse(JSON.stringify(await verify({kind:s.kind,startedAt:s.startedAt})));
      need(hash(sha256) && proof.hostId==='local' && proof.actorThreadId===s.originThreadId &&
        proof.actorTurnId===s.originTurnId && proof.managerId===s.managerId &&
        proof.scope.teamId===s.teamId && proof.scope.originRef===s.originRef &&
        proof.allowed===true && proof.approved===true && Date.now()<s.until);
      const x=proof.expected;
      const args=s.kind==='plan'?{hostId:'local',threadId:x.liaisonId,prompt:x.prompt}:x.hostRequest.arguments;
      need(args.hostId==='local' && typeof args.prompt==='string' && args.prompt.trim() &&
        args.threadId===(s.kind==='plan'?proof.scope.liaisonId:proof.scope.workerId));
      const grant=await write(s,{phase:'claim',file,sha256,proof},'claimed');
      need(grant.sha256===sha256 && grant.hostId===args.hostId && grant.threadId===args.threadId);
      await identity(s);
      need(Date.now()>=s.startedAt && Date.now()<Math.min(grant.until,s.until));
      attempted=true;
      const raw=await authorizedAction(Object.freeze({hostId:args.hostId,threadId:args.threadId,prompt:args.prompt}));
      const {receipt}=await write(s,{phase:'record',raw},'recorded');
      need(hash(receipt.sha256) && ['accepted','denied','unknown'].includes(receipt.status));
      return {status:'recorded',sendNow:false,receipt};
    }catch{
      await abort(s);
      return attempted?{...hold,status:'unknown'}:hold;
    }
  }
  return {open,finish};
}
