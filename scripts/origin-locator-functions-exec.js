// Standalone declaration for a trusted foreground cell. No I/O except the
// host's pinned read and the in-memory verifier. Never return the projection.
export async function locateOrigin(nativeTurn,readThread,pin,consume){
  try {
    const check=ok=>{if(!ok)throw Error('hold');};
    const valid=x=>typeof x==='string' && x.trim()!=='' && x.trim()===x;
    check(typeof consume==='function' && typeof readThread==='function' &&
      pin && Object.getPrototypeOf(pin)===Object.prototype &&
      Reflect.ownKeys(pin).every(k=>['hostId','threadId','turnId','itemId','questionItemId',
        'answerItemId','cursor','includeOutputs'].includes(k)));
    const fixed={...pin};
    const {hostId,threadId,turnId,itemId,cursor,questionItemId,answerItemId}=fixed;
    const confirmation='questionItemId' in fixed || 'answerItemId' in fixed;
    check(hostId==='local' && [threadId,turnId,itemId].every(valid) &&
      (!('includeOutputs' in fixed) || fixed.includeOutputs===false) &&
      (!confirmation || [questionItemId,answerItemId].every(valid)) &&
      (cursor===undefined || (valid(cursor) && cursor!==turnId)));
    let first=true;
    const read=nativeTurn(async q=>{
      if(!first){
        check(valid(q.itemCursor) && q.itemCursor!==turnId && !('cursor' in q));
        return readThread(q);
      }
      first=false;
      const result=await readThread({...q,itemLimit:1});
      // A single direct item with no demonstrable later item cannot establish
      // the required foreground context. Never manufacture a terminal cursor.
      check(result && !result.isError);
      const data=result.structuredContent??JSON.parse(result.content[0].text);
      const page=(data.thread.turns??data.turns)[0];
      check(page.items.length===1 && valid(page.nextItemCursor) &&
        ![itemId,questionItemId].includes(page.items[0].id));
      return result;
    },fixed);
    const view=await read({hostId,threadId,turnId,itemId,includeOutputs:false});
    const items=view.turns[0].items;
    for(const [index,item] of items.entries()){
      if(index===1){
        check(item.type==='agentMessage' && item.phase==='final_answer' && valid(item.text));
      }else{
        check(item.type==='userMessage' && item.content.length===1 &&
          item.content[0].type==='text' && typeof item.content[0].text==='string' &&
          item.content[0].text.trim().length>0);
      }
    }
    await consume(view);
  }catch{
    throw Error('origin_locator_hold');
  }
}
