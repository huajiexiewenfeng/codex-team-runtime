import test from "node:test";
import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
import vm from "node:vm";

const source=readFileSync(new URL("../web/rsi/app.js",import.meta.url),"utf8");
const at="2026-12-29T11:00:00Z";
const notes=[{ref:"old",note:"先前意见",action:"stop"},{ref:"recent",note:"本次意见",action:"hold"}];
const status={version:2,state:"waiting",currentRefs:["recent"],dueAt:at,scope:"arithmetic"};

function page(wide){
  const nodes=new Map();
  function get(id){
    if(!nodes.has(id))nodes.set(id,{
      parentElement:{},children:[],dataset:{},classList:{toggle(){}},querySelectorAll:()=>[],querySelector:()=>null,
      insertAdjacentHTML(){},setAttribute(){},addEventListener(){},matches:()=>false,closest:()=>null,
      removeAttribute(){},replaceChildren(){},showModal(){this.open=true}
    });
    return nodes.get(id);
  }
  const document={...get("document"),getElementById:get,activeElement:get("body")};
  const ctx=vm.createContext({document,window:{scrollY:0},matchMedia:()=>({matches:wide})});
  // Use the production update path without starting fetch or timers.
  vm.runInContext(source.slice(0,source.lastIndexOf("\nrefresh();")),ctx);
  return (reviewStatus,followups=notes,fields={})=>{
    const outcome={kind:"trial",metric:"次数",purpose:"减少遗漏",unit:"次",before:4,target:1,
      direction:"lower",after:1,gap:0,state:"met",frozenAt:at,followups,...fields};
    if(reviewStatus!==undefined)outcome.reviewStatus=reviewStatus;
    const row={team:"test",round:"demo",id:"sample",title:"核对",at,outcome,history:[],
      tokens:{total:7,coverage:"complete"},decision:"keep"};
    ctx.update({asOf:at,items:[row],teams:[{id:"test",name:"示例",issues:0}]});
    if(!wide&&!get("drawer").open)ctx.openItem(JSON.stringify([row.team,row.round,row.id]));
    return {body:get(wide?"gside":"pane").innerHTML,list:get("records").innerHTML,stats:get("stats").innerHTML,
      passOnly(){
        vm.runInContext('grade="pass";render()',ctx);
        const list=get("records").innerHTML;
        vm.runInContext('grade="all";render()',ctx);
        return list;
      }};
  };
}

for(const wide of [true,false])test(wide?"wide side panel":"narrow open drawer",()=>{
  const show=page(wide);
  const first=show(status);
  assert.match(first.body,/等待新证据/);
  assert.match(first.body,/只核算术/);
  assert.match(first.body,/当前意见.*本次意见.*历史意见.*先前意见/s);
  assert.match(first.body,/正式决定 · 已保留/);
  assert.match(first.body,/7 Token/);
  assert.doesNotMatch(first.body,/recent|业务目标已达标/);
  const due=show({...status,state:"due_missing"});
  assert.match(due.list,/到期缺数/);
  assert.match(due.body,/已到期.*缺少新证据/);
  assert.equal(show({...status,state:"due_missing"}).body,due.body);
  const next=show({...status,state:"pending",currentRefs:[],dueAt:null});
  assert.match(next.body,/当前待复看.*历史意见.*先前意见.*本次意见/s);
  assert.doesNotMatch(next.body,/当前意见|已到期/);
  const legacy=show(undefined);
  assert.match(legacy.body,/旧版意见.*所见版本未证实.*先前意见/s);
  assert.doesNotMatch(legacy.body,/当前意见/);
});

test("review states and scopes remain separate from the formal decision",()=>{
  const show=page(true);
  for(const [state,label] of Object.entries({observing:"样本或证据待补",conflict:"复看依据冲突",
    withdrawn:"已撤回",manual:"待人工核对",blocked:"保护条件阻断"})){
    const {body,list}=show({...status,state,currentRefs:[],dueAt:null,scope:"unknown"});
    assert.ok(body.includes(label)&&list.includes(label));
    assert.match(body,/范围未知.*历史意见/s);
    assert.match(body,/正式决定 · 已保留/);
    assert.doesNotMatch(body,/当前意见|已核对/);
  }
  for(const [scope,label] of [["business","同口径经营观测"],["technical","技术验证"]]){
    const {body}=show({...status,state:"reviewed",scope,currentRefs:["old"],dueAt:null});
    assert.ok(body.includes(label));
    assert.match(body,/当前意见已核对.*当前意见.*先前意见.*历史意见.*本次意见/s);
  }
  assert.match(show(undefined).body,/未登记等待条件/);
  assert.match(show(undefined,[]).body,/旧版未提供复看状态/);
});

test("invalid status or uncertain association never claims a current review",()=>{
  const show=page(false);
  for(const bad of [null,{version:"2"},{state:"bogus"},{scope:"constructor"},{currentRefs:[]},
      {currentRefs:["recent","recent"]},{currentRefs:["unknown"]},{currentRefs:[1]},
      {dueAt:"2026-02-30T10:00:00Z"},{dueAt:"2026-12-30T00:00:00+08:00"},{dueAt:42}]){
    const {body}=show(bad===null?null:{...status,...bad});
    assert.match(body,/复看状态待核/);
    assert.doesNotMatch(body,/当前意见|已核对|bogus|constructor/);
  }
  assert.match(show(status,[notes[1],notes[1]]).body,/复看状态待核/);
  assert.match(show(status,[{...notes[1],action:"invalid"}]).body,/复看状态待核/);
});

test("escape notes, omit references and internal fields, accept fractional UTC",()=>{
  const {body,list}=page(true)({...status,dueAt:"2026-12-29T11:00:00.123456+00:00",basisId:"internalSecret"},
    [{...notes[1],note:"<img src=x>"}]);
  assert.match(body,/到期时间.*当前意见.*&lt;img src=x&gt;/s);
  assert.doesNotMatch(body+list,/internalSecret|recent|<img src=x>|历史意见/);
});

const pending={...status,currentRefs:[],dueAt:null,state:"pending",scope:"business"};
function business(after=1,fields={}){
  return {kind:"business",unit:"%",metric:"分享率",count:3,minSample:3,windowHours:48,after,
    observations:[{after,count:3,windowHours:48,at}],...fields};
}
for(const wide of [true,false]){
  test("incompatible state, references, action or deadline "+wide,()=>{
    const show=page(wide);
    for(const state of ["conflict","withdrawn","manual","observing","blocked","pending"]){
      for(const bad of [{...pending,state,currentRefs:["recent"]},{...pending,state,dueAt:at}]){
        assert.doesNotMatch(show(bad).body,/当前意见|已核对/);
      }
    }
    for(const state of ["waiting","due_missing","reviewed"]){
      for(const bad of [{...status,state,dueAt:null},{...status,state,currentRefs:["old","recent"]},
        {...status,state,currentRefs:["old"]},{...status,state,currentRefs:[]}]){
        assert.match(show(bad).body,/复看状态待核/);
      }
    }
  });
  test("business summary, pass filter and detail "+wide,()=>{
    const show=page(wide);
    for(const state of ["conflict","observing","blocked","manual","withdrawn"]){
      const r=show({...pending,state},notes,business());
      assert.doesNotMatch(r.list+r.body,/已达标|已达到/);
      assert.match(r.stats,/已达标<b>0 项/);
      assert.doesNotMatch(r.passOnly(),/class="gentry"/);
      assert.match(r.body,/已保留.*7 Token/s);
    }
    const arithmetic=show({...pending,scope:"arithmetic"},notes,business());
    assert.match(arithmetic.list,/只核算术/);
    assert.doesNotMatch(arithmetic.body+arithmetic.list,/已达标|已达到/);
    assert.doesNotMatch(arithmetic.passOnly(),/class="gentry"/);
    assert.match(show(status,notes,business(4,{state:"miss",gap:3})).body,/3 个百分点/);
    for(const valid of [pending,undefined]){
      const r=show(valid,notes,business());
      assert.match(r.body,/业务目标已达标/);
      assert.match(r.stats,/已达标<b>1 项/);
      assert.match(r.passOnly(),/class="gentry"/);
    }
  });
  test("rounded ratio with positive exact gap "+wide,()=>{
    const show=page(wide);
    const ratio=business(33.333333,{target:33.333333,state:"miss",gap:0.0000003333});
    const r=show(pending,notes,ratio);
    assert.match(r.body,/业务目标有差距/);
    assert.match(r.body,/小于 0.000001 个百分点/);
    assert.doesNotMatch(r.body,/差 0 |已达标|已达到/);
    assert.match(r.stats,/有差距<b>1 项/);
    for(const invalid of [undefined,{...pending,state:"conflict"},{...pending,scope:"arithmetic"}])
      assert.doesNotMatch(show(invalid,notes,ratio).body,/小于 0.000001/);
    for(const gap of [0,0.000001,1])
      assert.doesNotMatch(show(pending,notes,{...ratio,gap}).body,/小于 0.000001|已达到/);
  });
}

const ratios=[
  ["far","%",30,"higher",2.197802,"miss",27.802197802197803],
  ["other","%",33.3333331,"lower",33.333333,"miss",2.3333333333333333e-7],
  ["up","%",33.3333331,"higher",33.333333,"met",0],
  ["clear","%",15,"higher",16,"met",0],
  ["tiny","‰",333.333333,"lower",333.333333,"miss",3.3333333333333335e-7],
  ["near","%",33.333333,"lower",33.333333,"miss",3.3333333333333335e-7],
  ["pct","%",10,"higher",5.691057,"miss",4.308943089430894],
  ["down","‰",333.3333339,"lower",333.333334,"met",0],
  ["below","%",66.6666669,"higher",66.666667,"miss",2.3333333333333333e-7],
  ["half","%",10.0000005,"higher",10,"met",0],
  ["equal","%",25,"higher",25,"met",0],
];
for(const wide of [true,false]){
  for(const [name,unit,target,direction,after,state,gap] of ratios){
    test("ratio "+name+" wide="+wide,()=>{
      const r=page(wide)(pending,[],business(after,{unit,target,direction,state,gap}));
      const tone=state==="met"?"pass":"fail";
      assert.ok(r.list.includes('data-tone="'+tone+'"'));
      assert.ok(r.body.includes((direction==="higher"?"≥ ":"≤ ")+target));
      if(gap){
        assert.ok(r.body.includes(unit==="%"?"个百分点":"千分点"));
        assert.doesNotMatch(r.body,/已达标|还差 0 /);
        if(gap<1e-6)assert.match(r.body,/差距小于 0.000001/);
        else assert.ok(r.body.includes("还差 "+gap));
      }
      if(Math.abs(Math.max(0,(target-after)*(direction==="higher"?1:-1))-gap)>1e-12)
        assert.match(r.body,/按未舍入值判断/);
    });
  }
  test("no precision exception outside verified rounding interval "+wide,()=>{
    const show=page(wide);
    const fields=business(5.691057,{target:10,direction:"higher",state:"miss",gap:4.308943089430894});
    for(const rs of [undefined,{...pending,scope:"arithmetic"},{...pending,state:"blocked"}])
      assert.match(show(rs,[],fields).list,/待判断/);
    for(const bad of [{unit:"次"},{gap:4.30894351},{gap:4.30894249},{target:5.69105751,state:"met",gap:0},
      {target:5.691057,state:"miss",gap:0},{target:100,state:"miss",gap:94.3089438},{count:2}])
      assert.match(show(pending,[],{...fields,...bad}).list,/待判断/);
  });
}

for(const wide of [true,false])test("blocked technical trial keeps verified shortfall only in detail, wide="+wide,()=>{
  const show=page(wide), blocked={...pending,state:"blocked",scope:"technical"};
  const trial={metric:"人数",unit:"人",direction:"higher",before:0,target:1,after:0,state:"miss",gap:1};
  for(const fields of [trial,{...trial,direction:"lower",after:2}]){
    const r=show(blocked,[],fields);
    assert.match(r.body,/数值未达，还差 1 人.*保护条件阻断.*正式决定 · 已保留/s);
    assert.doesNotMatch(r.body,/复看已通过|已达标|已达到/);
    assert.match(r.list,/保护条件阻断.*待判断/s);
    assert.match(r.stats,/已达标<b>0 项.*有差距<b>0 项.*待判断<b>1 项/s);
    assert.doesNotMatch(r.passOnly(),/class="gentry"/);
  }
  for(const fields of [{after:1,state:"met",gap:0},{gap:2},{after:null},{before:null},
    {direction:"lower"},{unit:""},{state:"conflict"},{kind:"business"},{metric:null}]){
    const r=show(blocked,[],{...trial,...fields});
    assert.match(r.body,/待判断.*保护条件阻断/s);
    assert.doesNotMatch(r.body+r.list,/还差|已达标|已达到/);
  }
  for(const change of [{scope:"business"},{state:"withdrawn"},{state:"observing"},{state:"conflict"},{dueAt:at}]){
    const r=show({...blocked,...change},[],trial);
    assert.match(r.body,/待判断/);
    assert.doesNotMatch(r.body,/还差/);
  }
});
