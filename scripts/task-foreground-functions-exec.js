// Copy this function with the audited nativeTurn declaration into a trusted
// foreground cell. No imports, logging, persistence or messaging capabilities.
export function foregroundOnce(nativeTurn,readThread,pin,consume){
  let used=false;
  const read=nativeTurn(readThread,pin);
  const {hostId,threadId,turnId,itemId}=pin;
  return async (...args)=>{
    const hold={ok:false,status:'hold',sendNow:false,askUser:false};
    if(used || args.length || typeof consume!=='function')return hold;
    used=true;
    try{
      const view=await read({hostId,threadId,turnId,itemId,includeOutputs:false});
      const result=await consume(view);
      if(result?.sendNow!==false || result.askUser!==false)return hold;
      if(result.ok===false && result.status==='no-resend')return {...hold,status:'no-resend'};
      if(typeof result.authorizationRef!=='string' || !/^origin:[a-f0-9]{64}$/.test(result.authorizationRef))return hold;
      const authorizationRef=result.authorizationRef;
      if(result.ok===false && result.status==='coordination-evidence')
        return {...hold,status:'coordination-evidence',authorizationRef};
      if(result.ok===true && result.status==='reuse' && result.state==='active')
        return {...hold,ok:true,status:'reuse',state:'active',authorizationRef};
    }catch{/* Unavailable, untrusted or incomplete. */}
    return hold;
  };
}
