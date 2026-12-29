// Private PTY peer. No send tools, no command-line payloads or recovery.
import {randomBytes} from 'node:crypto';
import {pathToFileURL} from 'node:url';
import {openDelivery} from './origin-delivery.mjs';

function start(){
  const input=process.stdin;
  if(process.platform!=='darwin' || Number(process.versions.node.split('.')[0])<22 ||
    process.argv.length!==2 || !input.isTTY || !process.stdout.isTTY)process.exit(2);
  process.umask(0o077);
  input.setRawMode(true);
  const nonce=randomBytes(24).toString('hex');
  const need=ok=>{if(!ok)throw Error('hold');};
  const write=data=>process.stdout.write(JSON.stringify({nonce,...data})+'\n');
  let pending='',phase='open',claim,proof,sha256,action,until;
  const timeout=setTimeout(()=>process.exit(2),900000);
  function end(data){
    phase='done';
    clearTimeout(timeout);
    input.pause();
    process.stdout.write(JSON.stringify({nonce,...data})+'\n',()=>process.exit(0));
  }
  function frame(body){
    const packet=JSON.parse(body);
    need(packet.nonce===nonce && JSON.stringify(packet)===body);
    if(packet.phase==='abort')return end({status:'hold'});
    need(packet.phase===phase);
    if(phase==='open'){
      const {root,kind,origin}=packet.scope;
      claim=openDelivery(root,kind,origin,info=>{
        need(info.sha256===sha256);
        return proof;
      });
      until=Math.min(claim.startedAt+900000,Date.parse(origin.expiresAt));
      timeout.refresh();
      phase='claim';
      return write({status:'opened',startedAt:claim.startedAt,until});
    }
    if(phase==='claim'){
      need(Date.now()<until);
      ({proof,sha256}=packet);
      action=claim(packet.file);
      // Do not return a prompt, a permit file or anything reusable for a send.
      const {hostId,threadId}=action.arguments;
      if(proof.expected.hostRequest)until=Math.min(until,Date.parse(proof.expected.expiresAt));
      need(Date.now()<until);
      phase='record';
      return write({status:'claimed',hostId,threadId,sha256,until});
    }
    need(phase==='record');
    const receipt=action.record(packet.raw);
    end({status:'recorded',receipt});
  }
  write({status:'ready'});
  input.setEncoding('utf8');
  input.on('data',part=>{
    try{
      pending+=part;
      need(pending.length<=2097152);
      if(!pending.includes('\n'))return;
      need(pending.indexOf('\n')===pending.length-1);
      const line=pending.slice(0,-1);
      pending='';
      frame(line);
    }catch{end({status:'hold'});}
  });
  input.on('end',()=>process.exit(2));
  input.on('error',()=>process.exit(2));
}

if(process.argv[1] && import.meta.url===pathToFileURL(process.argv[1]).href)start();
