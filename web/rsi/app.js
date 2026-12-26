"use strict";
const $ = id => document.getElementById(id);
const paths = {
  refresh:"M20 10a8 8 0 1 0-1 7M20 4v6h-6", search:"M18 10a7 7 0 1 1-14 0 7 7 0 1 1 14 0M16 15l5 6",
  reset:"M4 10a8 8 0 1 1 1 7M4 4v6h6", team:"M14 8a4 4 0 1 1-8 0 4 4 0 0 1 8 0M3 21v-2a7 6 0 0 1 14 0v2M17 5a4 4 0 0 1 0 7m2 3q3 1 3 6",
  layers:"M2 7l10-5 10 5-10 5zM2 12l10 5 10-5M2 17l10 5 10-5",
  keep:"M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0M8 12l3 3 5-6",
  pending:"M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0M12 7v5l3 2",
  token:"M3 7a9 4 0 1 0 18 0 9 4 0 1 0-18 0v10a9 4 0 0 0 18 0V7M3 12a9 4 0 0 0 18 0",
  down:"M6 9l6 6 6-6", arrow:"M3 12h17m-6-6 6 6-6 6", folder:"M2 6h8l2 3h10v11H2z"
};
function icon(name) {
  return '<svg class="icon" aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="'+paths[name]+'"/></svg>';
}
const decisions = new Map(Object.entries({keep:"已保留",pending:"待决定",retry:"重试",withdraw:"已撤回",stop:"已停止",expired:"已过期",not_adopted:"未采纳"}));
const labels = new Map(Object.entries({
  propose:"提出",plan:"制定方案",measure:"测量",review:"复核",decide:"决定",manager:"负责人",liaison:"联络员",ceo:"CEO",worker:"执行者",
  pass:"通过",fail:"未通过",unknown:"未知",higher:"越高越好",lower:"越低越好",
  connected:"已接入",empty:"暂无记录",unconnected:"未接入",historical:"仅历史",error:"读取异常",
  complete:"完整",partial:"部分",missing:"缺失",conflict:"有冲突"
}));
const esc = value => String(value??"").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"})[c]);
const fmt = n => Number.isFinite(n) ? n.toLocaleString("zh-CN",{maximumSignificantDigits:17}) : "未知";
const word = v => esc(labels.get(String(v).toLowerCase()) || v || "未知");
const date = value => Number.isFinite(Date.parse(value)) ? new Date(value).toLocaleString("sv-SE",{hour12:false}) : "时间未知";
const decision = item => decisions.has(item.decision) ? item.decision : "pending";
const key = x => JSON.stringify([x.team,x.round,x.id]);
const known = v => Number.isSafeInteger(v) && v>=0;
const usage = x => x.tokens || {};
const covered = t => t.coverage==="complete" && known(t.total);
const total = t => !known(t.total) || t.coverage==="missing" ? "未知" : (covered(t)?"":"≥ ")+fmt(t.total);
const field = (name,value) => '<div><dt>'+name+'</dt><dd>'+value+'</dd></div>';
const option = (value,label) => '<option value="'+esc(value)+'">'+esc(label)+'</option>';
let data, team="", round="", loading=false, fingerprint="";
const opened = new Set();
$("refresh").innerHTML=icon("refresh")+"刷新";
$("glass").innerHTML=icon("search");
$("reset").innerHTML=icon("reset")+"重置";
for(const [id,text] of decisions) $("decision").insertAdjacentHTML("beforeend",option(id,text));

function meter(n,base) {
  if(!base) return "";
  return '<svg aria-hidden="true" class="meter" viewBox="0 0 100 6" preserveAspectRatio="none"><rect width="100" height="6" rx="3" fill="#dce9e8"/><rect width="'+(100*n/base)+'" height="6" rx="3" fill="#0d897b"/></svg>';
}
function usageSummary(items) {
  const tokens=items.map(usage), complete=tokens.filter(covered).length;
  const amounts=tokens.filter(t=>known(t.total)&&t.coverage!=="missing").map(t=>t.total);
  const sum=amounts.reduce((a,b)=>a+b,0);
  const value=amounts.length&&known(sum)?(complete===items.length?"":"≥ ")+fmt(sum):"未知";
  return {complete,value};
}
function stats(items,groups,unavailable) {
  const kept=items.filter(i=>i.decision==="keep").length;
  const waiting=items.filter(i=>decision(i)==="pending").length;
  const count=items.length, decided=count-waiting;
  const {complete,value}=usageSummary(items);
  const card=(name,mark,number,sub)=>'<div class="stat"><div class="statHead">'+name+icon(mark)+'</div><strong>'+number+'</strong><small>'+sub+'</small></div>';
  if(unavailable) {
    $("stats").innerHTML="";
    return;
  }
  $("stats").innerHTML=card("迭代项","layers",fmt(count),fmt(new Set(items.map(i=>i.team)).size)+" 个团队 · "+fmt(groups)+" 个轮次")+
    card("已保留","keep",fmt(kept),"已决定 "+fmt(decided)+" 项"+meter(kept,decided))+
    card("待决定","pending",fmt(waiting),"其他决定 "+fmt(decided-kept)+" 项")+
    card("已知 Token","token",value,"用量完整 "+complete+" / "+count+" 项"+meter(complete,count));
}
function navigation() {
  const counts=new Map();
  for(const x of data.items) counts.set(x.team,(counts.get(x.team)||0)+1);
  function button(id,name,info,count) {
    return '<button class="team" data-id="'+esc(id)+'" aria-pressed="'+(id===team)+'">'+icon(id?"team":"layers")+
      '<span>'+esc(name)+(info?'<small>'+info+'</small>':'')+'</span><b>'+fmt(count)+'</b></button>';
  }
  $("teamCount").textContent=fmt(data.teams.length);
  $("teams").innerHTML=button("","全部团队","",data.items.length)+data.teams.map(t=>{
    const info='<i class="dot '+esc(t.state)+'"></i>'+word(t.state)+(t.issues?' · '+fmt(t.issues)+' 项异常':'');
    return button(t.id,t.name||t.id,info,counts.get(t.id)??(["error","unconnected"].includes(t.state)?null:0));
  }).join("");
  const o=data.observations;
  $("observations").hidden=!o;
  $("observations").innerHTML=o?'<h2>本机调度</h2><dl>'+field("扫描",fmt(o.scans))+field("本地完成",fmt(o.localComplete))+
    field("首跳",fmt(o.first))+field("闭合",fmt(o.closed))+'</dl><p class="note">个人队全窗数据，独立于迭代统计</p>':"";
}
function metricValue(value,unit) {
  return fmt(value)+(Number.isFinite(value)?esc(unit):"");
}
function difference(m) {
  if(!Number.isFinite(m.before)||!Number.isFinite(m.after)) return {tone:"",text:"未知"};
  const diff=m.after-m.before;
  const trend=m.direction==="lower"?-diff:m.direction==="higher"?diff:0;
  const rounded=Number(diff.toPrecision(12));
  return {tone:trend>0?"good":trend<0?"bad":"",text:(diff>0?"+":"")+metricValue(rounded,m.unit)};
}
function metrics(x) {
  const rows=[], primary={name:x.metric,unit:x.unit,before:x.before,after:x.after,direction:x.direction};
  if(x.metric||x.before!=null||x.after!=null) rows.push(primary);
  for(const m of x.metrics||[]) {
    const same=rows.find(r=>["name","unit","before","after"].every(k=>(r[k]??"")===(m[k]??"")) &&
      (!r.direction||!m.direction||r.direction===m.direction) && (r.denominator==null||r.denominator===m.denominator));
    if(same) {same.denominator=m.denominator; same.direction ||= m.direction;}
    else rows.push({...m});
  }
  return rows.length?rows:[primary];
}
// Each row uses its own zero baseline. Negative or missing values remain text only.
function measurement(m,side) {
  const value=metricValue(m[side],m.unit);
  if(![m.before,m.after].every(n=>Number.isFinite(n)&&n>=0)) return value;
  const max=Math.max(m.before,m.after);
  return value+(max?meter(m[side],max):"");
}
function details(x,rows) {
  const t=usage(x), status=decision(x);
  const table=rows.map(m=>{
    const d=difference(m);
    return '<tr><td>'+esc(m.name||"指标未提供")+'<small>'+(m.direction?word(m.direction):"方向未知")+
      (m.denominator!=null?" · 分母 "+esc(m.denominator):"")+'</small></td><td>'+measurement(m,'before')+'</td><td>'+measurement(m,'after')+'</td><td class="'+d.tone+'">'+d.text+'</td></tr>';
  }).join("");
  const history=(x.history||[]).map(h=>'<li><div class="traceHead"><b>'+word(h.op)+" · "+word(h.actor)+'</b><small>'+date(h.at)+'</small></div>'+
    (h.note?'<p>'+esc(h.op==="decide"&&decisions.has(h.note)?decisions.get(h.note):h.note)+'</p>':"")+(h.ref?'<div class="ref">证据 · '+esc(h.ref)+'</div>':"")+'</li>').join("");
  return '<div class="detail"><div class="inner"><h3>改动与验证</h3><p>'+esc(x.change||"未提供改动说明")+'</p><dl class="meta">'+
    field("样本",esc(x.sample||"未知"))+field("范围",esc(x.scope||"未知"))+field("测量时的保护检查",word(x.guard))+field("当前阶段",word(x.stage))+
    '</dl><table aria-label="指标明细"><thead><tr><th>指标</th><th>改动前</th><th>改动后</th><th>变化量</th></tr></thead><tbody>'+table+'</tbody></table>'+
    '<h3>正式决定与依据 · '+decisions.get(status)+'</h3><p>'+esc(x.reason||(status==="pending"?"尚无正式决定":"未提供决定理由"))+'</p>'+
    '<div class="split"><div><h3>Token 用量 · '+word(t.coverage||"missing")+'</h3><dl class="usage">'+
    field("合计",total(t))+field("输入",fmt(t.input))+field("其中缓存",fmt(t.cached))+field("输出",fmt(t.output))+
    '</dl><p class="dim">来源 · '+esc(t.sources?.join("、")||"未知")+'</p>'+
    (!covered(t)?'<p class="dim">'+(t.coverage==="conflict"?"冲突回执未计入。":"")+'仅显示已知用量，缺失不按零计。</p>':"")+
    '<dl class="meta">'+field("更新时间",date(x.at))+field("团队 / 轮次 / 项目编号",esc([x.team,x.round,x.id].join(" / ")))+'</dl></div>'+
    '<div><h3>证据轨迹</h3>'+(history?'<ol class="trace">'+history+'</ol>':'<p class="dim">暂无可核验记录</p>')+'</div></div></div></div>';
}
function row(x) {
  const k=key(x), rows=metrics(x), m=rows[0], t=usage(x), status=decision(x);
  const expanded=opened.has(k);
  return '<details data-key="'+esc(k)+'"'+(expanded?' open':'')+'><summary>'+
    '<div class="mainCell"><strong>'+(String(x.scope||"").startsWith("历史")?'<span class="archive">历史</span>':"")+esc(x.title||x.id)+'</strong><span class="desc">'+esc(x.change||"暂无改动说明")+'</span></div>'+
    '<div class="metricCell"><span class="sub">'+esc(m.name||"未提供指标")+(rows.length>1?" · 共 "+rows.length+" 项":"")+
    '</span><span class="pair">'+metricValue(m.before,m.unit)+icon("arrow")+'<span class="'+difference(m).tone+'">'+metricValue(m.after,m.unit)+'</span></span>'+
    '<span class="sub">'+esc(x.sample||"样本未知")+'</span></div>'+
    '<div class="tokenCell"><span class="sub">Token · '+word(t.coverage||"missing")+'</span><b>'+total(t)+'</b></div>'+
    '<span class="verdict"><span class="badge '+status+'">'+decisions.get(status)+'</span>'+
    (x.guard==="pass"&&status==="withdraw"?'<small>测量保护通过</small>':"")+'</span><span class="chevron">' +icon("down")+'</span></summary>'+
    (expanded?details(x,rows):"")+'</details>';
}
function render() {
  if(!data) return;
  const selected=data.teams.find(t=>t.id===team);
  $("heading").textContent=team?(selected?.name||team):"迭代总览";
  $("time").textContent="数据截至 "+date(data.asOf)+" · 本地时间";
  const q=$("search").value.trim().toLowerCase(), pick=$("decision").value;
  $("reset").disabled=!(team||round||pick||$("search").value);
  const names=new Map(data.teams.map(t=>[t.id,t.name]));
  const subset=data.items.filter(x=>!team||team===x.team);
  const rounds=new Set(subset.map(x=>x.round));
  if(round) rounds.add(round);
  const options=option("","全部轮次")+Array.from(rounds,r=>option(r,r)).join("");
  if($("round").innerHTML!==options) $("round").innerHTML=options;
  $("round").value=round;
  const filtered=subset.filter(x=>(!round||x.round===round)&&(!pick||decision(x)===pick)&&
    (!q||[names.get(x.team),x.team,x.id,x.round,x.title,x.change,x.reason,x.metric,x.sample,x.scope,decisions.get(decision(x)),
      ...(x.metrics||[]).map(m=>m.name),...(x.history||[]).flatMap(h=>[h.note,h.ref,h.actor])].join(" ").toLowerCase().includes(q)));
  const groups=new Map();
  for(const x of filtered) {
    const k=JSON.stringify([x.team,x.round]);
    if(!groups.has(k)) groups.set(k,[]);
    groups.get(k).push(x);
  }
  stats(filtered,groups.size,team&&!subset.length&&(!selected||["error","unconnected"].includes(selected.state)));
  let html="";
  for(const rows of groups.values()) {
    const first=rows[0];
    const summary=rows.length>1?'<span class="roundStats">保留 '+rows.filter(x=>x.decision==="keep").length+
      ' 项 · Token '+usageSummary(rows).value+'</span>':"";
    html+='<section><div class="groupTitle"><h3>'+icon("folder")+esc(names.get(first.team)||first.team)+
      '<span class="round">'+esc(first.round)+'</span><span class="dim">'+rows.length+' 项</span>'+summary+'</h3><time>'+date(first.at)+'</time></div>'+rows.map(row).join("")+'</section>';
  }
  const empty=team&&!selected?"团队已不在本次数据中":selected?.state==="unconnected"?"该团队尚未接入":
    selected?.state==="error"?"该团队读取异常":!subset.length?"暂无可展示的迭代记录":"没有匹配记录，请调整筛选或重置";
  $("records").innerHTML=html||'<div class="empty">'+empty+'</div>';
  for(const b of $("teams").children) b.setAttribute("aria-pressed",String(team===b.dataset.id));
}
$("records").addEventListener("toggle",e=>{
  const el=e.target;
  if(!el.matches("details")||!el.isConnected||!data) return;
  const k=el.dataset.key;
  if(el.open) {
    opened.add(k);
    if(!el.querySelector(".detail")) {
      const item=data.items.find(x=>key(x)===k);
      if(item) el.insertAdjacentHTML("beforeend",details(item,metrics(item)));
    }
  } else opened.delete(k);
},true);
$("teams").onclick=e=>{
  const button=e.target.closest("button");
  if(button) {team=button.dataset.id; round=""; render();}
};
$("round").onchange=e=>{round=e.target.value;render();};
$("decision").onchange=render;
$("search").oninput=render;
$("reset").onclick=()=>{team=round=$("search").value=$("decision").value="";render();};
function update(next) {
  const hash=JSON.stringify([next.items,next.teams,next.observations]);
  if(hash===fingerprint) {
    $("time").textContent="数据截至 "+date(next.asOf)+" · 本地时间";
    return;
  }
  const focus=document.activeElement;
  const activeKey=focus.closest("details")?.dataset.key;
  const anchor=Array.from(document.querySelectorAll("details")).find(el=>el.getBoundingClientRect().bottom>0);
  const top=anchor?.getBoundingClientRect().top, x=$("teams").scrollLeft, y=window.scrollY;
  next.items.sort((a,b)=>Date.parse(b.at)-Date.parse(a.at));
  data=next;
  navigation();
  render();
  const entries=Array.from(document.querySelectorAll("details"));
  const same=anchor&&entries.find(el=>el.dataset.key===anchor.dataset.key);
  const replacement=activeKey?entries.find(el=>el.dataset.key===activeKey)?.querySelector("summary"):
    Array.from($("teams").children).find(b=>b.dataset.id===focus.dataset.id);
  replacement?.focus({preventScroll:true});
  $("teams").scrollLeft=x;
  window.scrollTo(0,same&&y>0?window.scrollY+same.getBoundingClientRect().top-top:y);
  fingerprint=hash;
}
async function refresh() {
  if(loading) return;
  loading=true;
  $("refresh").disabled=true;
  $("records").setAttribute("aria-busy","true");
  $("sync").textContent="正在刷新…";
  const controller=new AbortController();
  const timeout=setTimeout(()=>controller.abort(),15000);
  try {
    const response=await fetch("/api/rsi",{cache:"no-store",mode:"same-origin",redirect:"error",signal:controller.signal});
    if(!response.ok) throw Error();
    const next=await response.json();
    if(!Array.isArray(next.teams)||!Array.isArray(next.items)) throw Error();
    $("notice").hidden=true;
    update(next);
    $("sync").className="ok";
    $("sync").textContent="自动刷新 · 30 秒";
  } catch {
    data=null;
    fingerprint="";
    $("notice").textContent="读取失败，已隐藏旧记录。请检查本机服务，或点击刷新重试。";
    $("notice").hidden=false;
    $("sync").className="error";
    $("sync").textContent="连接异常";
    $("heading").textContent="迭代总览";
    for(const id of ["stats","time","teamCount","teams","records","observations"]) $(id).replaceChildren();
    $("round").innerHTML=option("","全部轮次");
    $("observations").hidden=true;
    $("records").innerHTML='<div class="empty">暂时无法显示迭代记录</div>';
  } finally {
    clearTimeout(timeout);
    $("refresh").disabled=false;
    $("records").setAttribute("aria-busy","false");
    loading=false;
  }
}
$("refresh").onclick=refresh;
refresh();
setInterval(refresh,30000);
