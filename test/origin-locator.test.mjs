import test from 'node:test';
import assert from 'node:assert/strict';
import {nativeTurn,projectTurn} from '../scripts/task-authority.mjs';
import {digest} from '../src/task-origin.mjs';
import {locateOrigin} from '../scripts/origin-locator-functions-exec.js';

const locate=Function('return ('+locateOrigin.toString()+')')();
const native=Function('return ('+nativeTurn.toString()+')')();
function fixture(direct=false){
  const origin={hostId:'local',threadId:'thread',turnId:'turn',itemId:'user'};
  const confirm={questionItemId:'call_q',answerItemId:'answer',question:'确认？',options:['是','否'],answer:'是'};
  const pin=direct?{...origin}:{...origin,questionItemId:'call_q',answerItemId:'answer'};
  const user=(id,text)=>({id,type:'userMessage',content:[{type:'text',text}]});
  const request=user('user','  合成原话\n');
  const reply={questionItemId:JSON.stringify(['request_user_input_async','call_q',0]),question:'确认？',answer:'是'};
  const answer=user('answer','<send_user_message_question_reply>'+JSON.stringify([reply])+'</send_user_message_question_reply>');
  const question={id:'call_q',type:'agentMessage',phase:'final_answer',text:'确认？\n- 是\n- 否'};
  const page={id:'turn',items:[direct?{id:'later'}:answer],nextItemCursor:'opaque+1='};
  const pages=[{thread:{hostId:'local',id:'thread'},turns:[page]},
    {threadId:'thread',turnId:'turn',items:[direct?{id:'middle'}:question],nextItemCursor:'opaque/2'},
    {threadId:'thread',turnId:'turn',items:[{id:'irrelevant'},request],nextItemCursor:null}];
  const calls=[],views=[];
  const tool=async q=>{
    calls.push(q);
    const data=pages[calls.length-1];
    return calls.length===2?{structuredContent:data}:{content:[{type:'text',text:JSON.stringify(data)}]};
  };
  const run=()=>locate(native,tool,pin,view=>{
    views.push(view);
    projectTurn(view,{...origin,digest:digest(request.content[0].text)},direct?null:confirm);
    return 'private';
  });
  return {pin,page,pages,calls,views,run,tool};
}
for(const direct of [false,true])test('strict native pagination and existing verifier '+(direct?'direct':'confirmation'),async()=>{
  const f=fixture(direct);
  if(!direct)f.pin.cursor='pinned-opaque-turn-page';
  assert.equal(await f.run(),undefined);
  const base={hostId:'local',threadId:'thread',turnLimit:1,includeTurns:true,includeOutputs:false,maxOutputCharsPerItem:0};
  assert.deepEqual(f.calls,[{...base,itemLimit:1,...(direct?{}:{cursor:f.pin.cursor})},
    {...base,itemLimit:100,itemCursor:'opaque+1='},{...base,itemLimit:100,itemCursor:'opaque/2'}]);
  assert.deepEqual(f.views[0].turns[0].items.map(i=>i.id),direct?['user']:['user','call_q','answer']);
});
test('no fallback from wrong turn or absent terminal evidence',async()=>{
  for(const change of [
    f=>delete f.page.nextItemCursor,f=>f.page.nextItemCursor=null,f=>f.page.id='other',
    f=>f.pages[0].thread.hostId='remote',f=>f.page.items.push({id:'extra'}),
    f=>f.pages[1].turnId='other',f=>f.pages[1].threadId='other',f=>f.pages[1].itemCursor='wrong',
    f=>f.pages[1].nextItemCursor='opaque+1=',f=>f.pages[1].nextItemCursor='turn',
    f=>delete f.pages[2].nextItemCursor,f=>f.pages[2].truncated=true,
    f=>f.pages[2].items.push(f.page.items[0]),f=>f.pages[2].items.pop(),
    f=>f.pages[1].items[0].phase='commentary',f=>f.pages[2].items[1].content[0].truncated=true
  ]){
    const f=fixture(); change(f);
    await assert.rejects(f.run(),/^Error: origin_locator_hold$/);
    assert.equal(f.views.length,0);assert.ok(f.calls.length<=3);
  }
});
test('reject middle start, turn-as-cursor and incomplete pins before reading',async()=>{
  for(const edit of [{itemCursor:'tail'},{cursor:'turn'},{includeOutputs:true},{hostId:'remote'},
    {questionItemId:undefined},{answerItemId:'user'}]){
    const f=fixture();Object.assign(f.pin,edit);
    await assert.rejects(f.run());assert.equal(f.calls.length,0);
  }
});
test('bounded error, no verifier output or retry',async()=>{
  const f=fixture(true);
  await assert.rejects(locate(native,f.tool,f.pin,()=>{throw Error('private');}),/^Error: origin_locator_hold$/);
  assert.equal(f.calls.length,3);
  const g=fixture(true);g.page.items[0]=g.pages[2].items[1];
  await assert.rejects(g.run());assert.equal(g.calls.length,1);
});
test('three selected items on one page still require the last page',async()=>{
  for(const duplicate of [false,true]){
    const f=fixture();
    f.pin.cursor=undefined;
    const first=f.page.items[0];
    f.page.items=[{id:'newest'}];
    f.pages[1].items=[f.pages[2].items[1],f.pages[1].items[0],first];
    f.pages[2].items=duplicate?[first]:[{id:'earlier'}];
    if(duplicate)await assert.rejects(f.run());
    else await f.run();
    assert.equal(f.calls.length,3);
    assert.equal(f.views.length,duplicate?0:1);
  }
});
