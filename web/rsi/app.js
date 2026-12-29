"use strict";
const $ = id => document.getElementById(id);
/* Selected Lucide 1.8.0 icons.
ISC License

Copyright (c) 2026 Lucide Icons and Contributors

Permission to use, copy, modify, and/or distribute this software for any
purpose with or without fee is hereby granted, provided that the above
copyright notice and this permission notice appear in all copies.

THE SOFTWARE IS PROVIDED "AS IS" AND THE AUTHOR DISCLAIMS ALL WARRANTIES
WITH REGARD TO THIS SOFTWARE INCLUDING ALL IMPLIED WARRANTIES OF
MERCHANTABILITY AND FITNESS. IN NO EVENT SHALL THE AUTHOR BE LIABLE FOR
ANY SPECIAL, DIRECT, INDIRECT, OR CONSEQUENTIAL DAMAGES OR ANY DAMAGES
WHATSOEVER RESULTING FROM LOSS OF USE, DATA OR PROFITS, WHETHER IN AN
ACTION OF CONTRACT, NEGLIGENCE OR OTHER TORTIOUS ACTION, ARISING OUT OF
OR IN CONNECTION WITH THE USE OR PERFORMANCE OF THIS SOFTWARE.

---

The following Lucide icons are derived from the Feather project:

airplay, alert-circle, alert-octagon, alert-triangle, aperture, arrow-down-circle, arrow-down-left, arrow-down-right, arrow-down, arrow-left-circle, arrow-left, arrow-right-circle, arrow-right, arrow-up-circle, arrow-up-left, arrow-up-right, arrow-up, at-sign, calendar, cast, check, chevron-down, chevron-left, chevron-right, chevron-up, chevrons-down, chevrons-left, chevrons-right, chevrons-up, circle, clipboard, clock, code, columns, command, compass, corner-down-left, corner-down-right, corner-left-down, corner-left-up, corner-right-down, corner-right-up, corner-up-left, corner-up-right, crosshair, database, divide-circle, divide-square, dollar-sign, download, external-link, feather, frown, hash, headphones, help-circle, info, italic, key, layout, life-buoy, link-2, link, loader, lock, log-in, log-out, maximize, meh, minimize, minimize-2, minus-circle, minus-square, minus, monitor, moon, more-horizontal, more-vertical, move, music, navigation-2, navigation, octagon, pause-circle, percent, plus-circle, plus-square, plus, power, radio, rss, search, server, share, shopping-bag, sidebar, smartphone, smile, square, table-2, tablet, target, terminal, trash-2, trash, triangle, tv, type, upload, x-circle, x-octagon, x-square, x, zoom-in, zoom-out

The MIT License (MIT) (for the icons listed above)

Copyright (c) 2013-present Cole Bemis

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
*/
const symbols = {
  "LayoutDashboard": "<rect width=\"7\" height=\"9\" x=\"3\" y=\"3\" rx=\"1\"/><rect width=\"7\" height=\"5\" x=\"14\" y=\"3\" rx=\"1\"/><rect width=\"7\" height=\"9\" x=\"14\" y=\"12\" rx=\"1\"/><rect width=\"7\" height=\"5\" x=\"3\" y=\"16\" rx=\"1\"/>",
  "Layers3": "<path d=\"M12.83 2.18a2 2 0 0 0-1.66 0L2.6 6.08a1 1 0 0 0 0 1.83l8.58 3.91a2 2 0 0 0 1.66 0l8.58-3.9a1 1 0 0 0 0-1.83z\"/><path d=\"M2 12a1 1 0 0 0 .58.91l8.6 3.91a2 2 0 0 0 1.65 0l8.58-3.9A1 1 0 0 0 22 12\"/><path d=\"M2 17a1 1 0 0 0 .58.91l8.6 3.91a2 2 0 0 0 1.65 0l8.58-3.9A1 1 0 0 0 22 17\"/>",
  "Coins": "<path d=\"M13.744 17.736a6 6 0 1 1-7.48-7.48\"/><path d=\"M15 6h1v4\"/><path d=\"m6.134 14.768.866-.5 2 3.464\"/><circle cx=\"16\" cy=\"8\" r=\"6\"/>",
  "Activity": "<path d=\"M22 12h-2.48a2 2 0 0 0-1.93 1.46l-2.35 8.36a.25.25 0 0 1-.48 0L9.24 2.18a.25.25 0 0 0-.48 0l-2.35 8.36A2 2 0 0 1 4.49 12H2\"/>",
  "LockKeyhole": "<circle cx=\"12\" cy=\"16\" r=\"1\"/><rect x=\"3\" y=\"10\" width=\"18\" height=\"12\" rx=\"2\"/><path d=\"M7 10V7a5 5 0 0 1 10 0v3\"/>",
  "RefreshCw": "<path d=\"M3 12a9 9 0 0 1 9-9 9.75 9.75 0 0 1 6.74 2.74L21 8\"/><path d=\"M21 3v5h-5\"/><path d=\"M21 12a9 9 0 0 1-9 9 9.75 9.75 0 0 1-6.74-2.74L3 16\"/><path d=\"M8 16H3v5\"/>",
  "Search": "<path d=\"m21 21-4.34-4.34\"/><circle cx=\"11\" cy=\"11\" r=\"8\"/>",
  "SlidersHorizontal": "<path d=\"M10 5H3\"/><path d=\"M12 19H3\"/><path d=\"M14 3v4\"/><path d=\"M16 17v4\"/><path d=\"M21 12h-9\"/><path d=\"M21 19h-5\"/><path d=\"M21 5h-7\"/><path d=\"M8 10v4\"/><path d=\"M8 12H3\"/>",
  "ArrowUpDown": "<path d=\"m21 16-4 4-4-4\"/><path d=\"M17 20V4\"/><path d=\"m3 8 4-4 4 4\"/><path d=\"M7 4v16\"/>",
  "ArrowDown": "<path d=\"M12 5v14\"/><path d=\"m19 12-7 7-7-7\"/>",
  "ArrowUp": "<path d=\"m5 12 7-7 7 7\"/><path d=\"M12 19V5\"/>",
  "ArrowRight": "<path d=\"M5 12h14\"/><path d=\"m12 5 7 7-7 7\"/>",
  "ChevronRight": "<path d=\"m9 18 6-6-6-6\"/>",
  "ChevronLeft": "<path d=\"m15 18-6-6 6-6\"/>",
  "ChevronDown": "<path d=\"m6 9 6 6 6-6\"/>",
  "Menu": "<path d=\"M4 5h16\"/><path d=\"M4 12h16\"/><path d=\"M4 19h16\"/>",
  "X": "<path d=\"M18 6 6 18\"/><path d=\"m6 6 12 12\"/>",
  "Terminal": "<path d=\"M12 19h8\"/><path d=\"m4 17 6-6-6-6\"/>",
  "SquareTerminal": "<path d=\"m7 11 2-2-2-2\"/><path d=\"M11 13h4\"/><rect width=\"18\" height=\"18\" x=\"3\" y=\"3\" rx=\"2\" ry=\"2\"/>",
  "NotebookPen": "<path d=\"M13.4 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-7.4\"/><path d=\"M2 6h4\"/><path d=\"M2 10h4\"/><path d=\"M2 14h4\"/><path d=\"M2 18h4\"/><path d=\"M21.378 5.626a1 1 0 1 0-3.004-3.004l-5.01 5.012a2 2 0 0 0-.506.854l-.837 2.87a.5.5 0 0 0 .62.62l2.87-.837a2 2 0 0 0 .854-.506z\"/>",
  "Blocks": "<path d=\"M10 22V7a1 1 0 0 0-1-1H4a2 2 0 0 0-2 2v12a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-5a1 1 0 0 0-1-1H2\"/><rect x=\"14\" y=\"2\" width=\"8\" height=\"8\" rx=\"1\"/>",
  "Gamepad2": "<line x1=\"6\" x2=\"10\" y1=\"11\" y2=\"11\"/><line x1=\"8\" x2=\"8\" y1=\"9\" y2=\"13\"/><line x1=\"15\" x2=\"15.01\" y1=\"12\" y2=\"12\"/><line x1=\"18\" x2=\"18.01\" y1=\"10\" y2=\"10\"/><path d=\"M17.32 5H6.68a4 4 0 0 0-3.978 3.59c-.006.052-.01.101-.017.152C2.604 9.416 2 14.456 2 16a3 3 0 0 0 3 3c1 0 1.5-.5 2-1l1.414-1.414A2 2 0 0 1 9.828 16h4.344a2 2 0 0 1 1.414.586L17 18c.5.5 1 1 2 1a3 3 0 0 0 3-3c0-1.545-.604-6.584-.685-7.258-.007-.05-.011-.1-.017-.151A4 4 0 0 0 17.32 5z\"/>",
  "Video": "<path d=\"m16 13 5.223 3.482a.5.5 0 0 0 .777-.416V7.87a.5.5 0 0 0-.752-.432L16 10.5\"/><rect x=\"2\" y=\"6\" width=\"14\" height=\"12\" rx=\"2\"/>",
  "Music": "<path d=\"M9 18V5l12-2v13\"/><circle cx=\"6\" cy=\"18\" r=\"3\"/><circle cx=\"18\" cy=\"16\" r=\"3\"/>",
  "Cpu": "<path d=\"M12 20v2\"/><path d=\"M12 2v2\"/><path d=\"M17 20v2\"/><path d=\"M17 2v2\"/><path d=\"M2 12h2\"/><path d=\"M2 17h2\"/><path d=\"M2 7h2\"/><path d=\"M20 12h2\"/><path d=\"M20 17h2\"/><path d=\"M20 7h2\"/><path d=\"M7 20v2\"/><path d=\"M7 2v2\"/><rect x=\"4\" y=\"4\" width=\"16\" height=\"16\" rx=\"2\"/><rect x=\"8\" y=\"8\" width=\"8\" height=\"8\" rx=\"1\"/>",
  "Users": "<path d=\"M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2\"/><path d=\"M16 3.128a4 4 0 0 1 0 7.744\"/><path d=\"M22 21v-2a4 4 0 0 0-3-3.87\"/><circle cx=\"9\" cy=\"7\" r=\"4\"/>",
  "Inbox": "<polyline points=\"22 12 16 12 14 15 10 15 8 12 2 12\"/><path d=\"M5.45 5.11 2 12v6a2 2 0 0 0 2 2h16a2 2 0 0 0 2-2v-6l-3.45-6.89A2 2 0 0 0 16.76 4H7.24a2 2 0 0 0-1.79 1.11z\"/>",
  "Info": "<circle cx=\"12\" cy=\"12\" r=\"10\"/><path d=\"M12 16v-4\"/><path d=\"M12 8h.01\"/>",
  "TriangleAlert": "<path d=\"m21.73 18-8-14a2 2 0 0 0-3.48 0l-8 14A2 2 0 0 0 4 21h16a2 2 0 0 0 1.73-3\"/><path d=\"M12 9v4\"/><path d=\"M12 17h.01\"/>"
};
function icon(name) {
  return `<svg class="icon" aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">${symbols[name] || ""}</svg>`;
}
for (const node of document.querySelectorAll("[data-icon]")) node.insertAdjacentHTML("afterbegin", icon(node.dataset.icon));

// Shared labels, number handling and metric arithmetic.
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

const views = {goals:"目标与成效",overview:"改进总览", rounds:"轮次记录", tokens:"Token 用量"};
const tabs = ["summary", "cost", "evidence"];

const dialog = $("drawer");
const state = {view:"goals", team:"", round:"", pick:"", sort:"amount", query:"", day:"", current:null, tab:"summary"};
const expanded = new Set();
let data, visible=[], byTeam=new Map(), loading=false, fingerprint="";
let lastTrigger=null, schedule=false;

$("decision").insertAdjacentHTML("beforeend",option("other","其他决定")+
  Array.from(decisions,([id,name])=>option(id,name)).join(""));
const amountOf = t => known(t.total)&&t.coverage!=="missing"?t.total:-1;
const money = x => amountOf(usage(x));
const roundKey = x => JSON.stringify([x.team,x.round]);
const teamName = id => byTeam.get(id)?.name || id;
const isOther = x => !["pending","keep"].includes(decision(x));
const labelOf = id => id==="other"?"其他决定":decisions.get(id);
const absent = '<span class="none" aria-label="暂无数据">—</span>';
const numeric = v => Number.isFinite(v)?fmt(v):absent;
function stamp(dt) {
  const v = date(dt);
  if(v==="时间未知") return v;
  const when=v.slice(0,10)===date(new Date().toISOString()).slice(0,10)?"今天":v.slice(5,10);
  return `<time title="${esc(v)}">${when} <span>${v.slice(11,16)}</span></time>`;
}
function identity(id) {
  const label=teamName(id);
  const [name,style]= /runtime|框架/i.test(label)?["SquareTerminal","code"]:
    /文章|写作/.test(label)?["NotebookPen","editor"]:
    /视频/.test(label)?["Video","video"]:/游戏/.test(label)?["Gamepad2","game"]:
    /音乐/.test(label)?["Music","music"]:/模型/.test(label)?["Cpu","model"]:["Blocks","generic"];
  return `<span class="avatar ${style}">${icon(name)}</span>`;
}
function badge(x) {
  const d=decision(x);
  return `<span class="badge ${d}">${decisions.get(d)}</span>`;
}
function caption(x) {
  const title=x.title||x.id;
  // The full, unmodified label is always available in the detail pane and search.
  if(title.length<22) return title;
  const prefix=title.split(/[（(。；]/,1)[0].trim();
  if(prefix && prefix.length<26) return prefix;
  if(x.metric?.startsWith(title) && x.change) {
    const change=x.change.split(/[，,。；]/,1)[0].trim();
    if(change && change.length<prefix.length) return change;
  }
  return prefix||title;
}
function statusText(t) {
  return t.coverage==="conflict"?"归属冲突":covered(t)?"完整":amountOf(t)>=0?"部分":"缺失";
}
function units(x,exact=false) {
  const t=usage(x);
  if(money(x)<0) return t.coverage==="conflict"?'<span class="bad">冲突</span>':absent;
  if(exact||covered(t)||t.total<10000) return total(t);
  const k=t.total>=1e6?1e6:1e3;
  const short=fmt(Math.floor(t.total/k*100)/100)+(k===1e6?"M":"K");
  return `<span title="${total(t)} · ${statusText(t)}">${covered(t)?"":"≥ "}${short}</span>`;
}
function pooled(items) {
  const ids=new Set(items.map(key));
  return (data?.sharedUsage||[]).filter(s=>Array.isArray(s.ids)&&s.ids.length>1&&known(s.total)&&
    s.ids.every(id=>ids.has(key({...s,id}))));
}
function jointFor(x) {
  return (data?.sharedUsage||[]).filter(s=>s.team===x.team&&s.round===x.round&&s.ids?.includes(x.id));
}
function sharedNote(items) {
  const joint=pooled(items);
  if(joint.length)return " · 含同轮共用 "+fmt(joint.reduce((a,b)=>a+b.total,0))+" Token";
  return items.some(x=>jointFor(x).length)?" · 筛选未含全部关联项，共用部分单列":"";
}
function aggregate(items) {
  const ts=items.map(usage), sums=ts.filter(t=>known(t.total)&&t.coverage!=="missing");
  const joint=pooled(items);
  const sum=[...sums,...joint].reduce((a,t)=>a+t.total,0), complete=ts.filter(covered).length;
  const value=(sums.length||joint.length)&&known(sum)?(complete===items.length&&!joint.length?"":"≥ ")+fmt(sum):absent;
  return {value, sum, hasJoint:joint.length>0, complete, present:sums.length, missing:ts.length-sums.length};
}
function group(items) {
  const groups=new Map();
  for(const x of items) {
    const rk=roundKey(x);
    if(!groups.has(rk)) groups.set(rk,[]);
    groups.get(rk).push(x);
  }
  return groups;
}
const dayOf=x=>Number.isFinite(Date.parse(x.at))?date(x.at).slice(0,10):"";
function navigation(){
  const counts=new Map();
  for(const x of data.items)counts.set(x.team,(counts.get(x.team)||0)+1);
  $("teams").innerHTML=option("","全部团队")+data.teams.map(t=>
    option(t.id,t.name+" · "+(t.state==="unconnected"?"未接入":t.state==="error"?"读取异常":(counts.get(t.id)||0)+" 项"))).join("");
  if(state.team&&!byTeam.has(state.team))$("teams").insertAdjacentHTML("beforeend",option(state.team,"团队不可用"));
  const days=[...new Set(data.items.map(dayOf).filter(Boolean))].sort().reverse();
  if(state.day&&!days.includes(state.day))days.push(state.day);
  const multiYear=new Set(days.map(d=>d.slice(0,4))).size>1;
  $("days").innerHTML=["",...days].map(d=>`<button data-day="${esc(d)}" title="${esc(d||"全部日期")}">${d?(multiYear?d:d.slice(5).replace("-","/")):"全部"}</button>`).join("");
  $("observations").hidden=false;
  $("observations").textContent=data.windowCoverage?.partial?"本机调度 · 覆盖不全":"本机调度";
}

// Arc lengths encode real decisions, including unresolved items in the denominator.
function ring(slices,n) {
  const nonzero=slices.filter(s=>s[2]>0).length;
  const gap=nonzero>1?1.45:0;
  let start=0;
  const arcs=slices.map(([id,,count])=>{
    if(!count || !n) return "";
    const length=100*count/n;
    const arc=`<circle class="${id}" cx="50" cy="50" r="44" pathLength="100" stroke-dasharray="${Math.max(.01,length-Math.min(gap,length/3))} 100" stroke-dashoffset="${-start}"/>`;
    start+=length;
    return arc;
  }).join("");
  return `<svg class="ring" viewBox="0 0 100 100" aria-hidden="true">${arcs||'<circle cx="50" cy="50" r="44"/>'}</svg>`;
}
function overview(items) {
  const keep=items.filter(x=>decision(x)==="keep").length, pending=items.filter(x=>decision(x)==="pending").length;
  const slices=[["keep","已保留",keep],["pending","待决定",pending],["other","其他决定",items.length-keep-pending]];
  const sums=aggregate(visible);
  const count=fmt(items.length);
  const stats=$("stats");
  const team=byTeam.get(state.team);
  stats.hidden=!!(state.team&&(!team||["unconnected","error"].includes(team.state))&&!items.length);
  if(stats.hidden) {stats.replaceChildren();return;}
  const title=state.view==="tokens"?"用量覆盖":"全部迭代";
  const usageMode=state.view==="tokens";
  const breakdown=usageMode?[["keep","完整",sums.complete],["pending","部分",sums.present-sums.complete],["other","缺失",sums.missing]]:slices;
  if(usageMode) {
    const conflict=items.filter(x=>usage(x).coverage==="conflict").length;
    breakdown[1][2]=items.filter(x=>usage(x).coverage!=="conflict" && money(x)>=0 && !covered(usage(x))).length;
    breakdown[2][2]=items.length-breakdown[0][2]-breakdown[1][2];
    if(conflict) breakdown[2][1]="缺失或冲突";
  }
  const segment=([id,name,v])=>{
    const inner=`<span class="statName"><i class="key ${id}"></i>${name}</span><strong>${fmt(v)}</strong>`;
    return usageMode?`<div class="stat">${inner}</div>`:
      `<button class="stat" data-pick="${id}" aria-pressed="${state.pick===id}" title="筛选${name}">${inner}</button>`;
  };
  const balance=`<span class="statName">${icon("Coins")}${state.pick?"筛选后":"已知"} Token${usageMode?"":icon("ChevronRight")}</span><strong>${sums.value}</strong>`;
  stats.innerHTML=`<button class="sum" data-pick="" ${usageMode&& !state.pick?"disabled":""} aria-label="${title} ${count} 项，清除决定筛选" title="${usageMode?"用量覆盖":"全部决定"}">
      ${ring(breakdown,items.length)}<span><strong>${count}</strong>${title}</span></button>
      <div class="breakdown">${breakdown.map(segment).join("")}</div>
      <div class="amount">${usageMode?`<div>${balance}</div>`:`<button data-usage title="查看用量明细，${sums.complete} 项完整">${balance}</button>`}</div>`;
}


function pair(m) {
  if(!Number.isFinite(m.before)&&!Number.isFinite(m.after)) return absent;
  const show=n=>Number.isFinite(n)?metricValue(n,m.unit):absent;
  return `<span class="pair" title="${esc(m.name)}">${show(m.before)}${icon("ArrowRight")}<b class="${difference(m).tone}">${show(m.after)}</b></span>`;
}
const summaryGrid=["迭代内容","指标变化","已知 Token","决定","更新时间"];
const costGrid=["迭代内容","输入","输出","已知 Token","覆盖"];
function columns(cost) {
  return `<div class="grid labelrow${cost?" cost":""}">${(cost?costGrid:summaryGrid).map((h,i)=>{
    const sortBy= h==="已知 Token"?"amount":h==="更新时间"?"recent":null;
    const dir=state.sort==="first"?"ArrowUp":"ArrowDown";
    const on=sortBy==="amount"?state.sort==="amount":state.sort!=="amount";
    return sortBy?`<button data-order="${sortBy}" aria-label="${h}排序">${h}${icon(on?dir:"ArrowUpDown")}</button>`:`<span>${h}</span>`;
  }).join("")}</div>`;
}
function row(x) {
  const cost=state.view==="tokens", t=usage(x);
  const m=metrics(x)[0], title=caption(x);
  const showName=m.name && !m.name.startsWith(title) && m.name.length<=18;
  const sub=state.view==="rounds"?x.id:teamName(x.team);
  const history=String(x.scope||"").startsWith("历史") || byTeam.get(x.team)?.state==="historical";
  return `<button class="grid item${cost?" cost":""}" data-key="${esc(key(x))}" aria-haspopup="dialog">
    <span class="subject">${identity(x.team)}<span><strong title="${esc(x.title||x.id)}">${esc(title)}</strong><small>${esc(sub)}${jointFor(x).length?" · 同轮另有共用":""}${history?" · 历史":""}</small></span></span>
    ${cost?`<span class="inputAmount">${numeric(t.input)}</span><span class="outputAmount">${numeric(t.output)}</span>
        <span class="tokenAmount">${units(x,true)}</span><span class="coverage ${t.coverage==="conflict"?"bad":""}">${t.awaitingTerminal&&money(x)<0?"待结束":statusText(t)}</span>`:
      `<span class="metric">${pair(m)}${showName?`<small>${esc(m.name)}</small>`:""}</span>
       <span class="tokenAmount">${units(x)}</span>${badge(x)}${stamp(x.at)}`}
    ${icon("ChevronRight")}</button>`;
}
function roundGroup([rk,items]) {
  const x=items[0], open=expanded.has(rk);
  const keep=items.filter(i=>i.decision==="keep").length;
  return `<section class="roundGroup"><button class="group" data-group="${esc(rk)}" aria-expanded="${open}">
    <span class="subject">${identity(x.team)}<span><strong>${esc(x.round)}</strong><small>${esc(teamName(x.team))}</small></span></span>
    <span>${items.length} 项迭代</span><span>保留 ${keep} 项</span>
    <span class="groupAmount">Token ${aggregate(items).value}</span>${stamp(x.at)}${icon("ChevronDown")}</button>
    ${open?columns(false)+items.map(row).join(""):""}</section>`;
}
function filterUI(subset) {
  const rounds=new Set(subset.map(x=>x.round));
  if(state.round) rounds.add(state.round);
  const options=option("","全部轮次")+Array.from(rounds,r=>option(r,r)).join("");
  if($("round").innerHTML!==options) $("round").innerHTML=options;
  $("round").value=state.round;
  $("decision").value=state.pick;
  $("sort").parentElement.hidden=state.view==="goals";
  $("sort").value=state.sort;
  const chip=(field,label)=>`<button data-remove="${field}" title="清除${esc(label)}"><span>${esc(label)}</span>${icon("X")}</button>`;
  const chips=[];
  if(state.team) chips.push(chip("team",teamName(state.team)));
  if(state.round) chips.push(chip("round",state.round));
  if(state.pick) chips.push(chip("pick",labelOf(state.pick)));
  if(state.view!=="goals"&&state.sort!==(state.view==="overview"||state.view==="rounds"?"recent":"amount")) chips.push(chip("sort",$("sort").selectedOptions[0].textContent));
  $("filterCount").hidden=!chips.length;
  $("filterCount").textContent=chips.length;
  $("reset").disabled=!chips.length&&!state.query&&!state.day&&grade==="all";
  $("choices").hidden=!chips.length;
  $("choices").innerHTML=chips.join("")+(chips.length>1?'<button data-remove="all">清除全部</button>':"");
}
const verifiedHistory = [];
const grades={all:"全部记录",pass:"已达标",fail:"有差距",wait:"待判断"};
const wide=matchMedia("(min-width: 1130px)");
let grade="all",selectedGoal="",historyIndex=new Map();
function indexHistory(items){
  historyIndex.clear();
  if(!verifiedHistory.length)return;
  const counts=new Map();
  for(const x of items)counts.set(key(x),(counts.get(key(x))||0)+1);
  const fields=["team","round","id","at","decision","before","after"];
  for(const x of items){
    if(x.outcome!=null || !fields.every(f=>Object.hasOwn(x,f)) ||
       counts.get(key(x))!==1) continue;
    const matches=verifiedHistory.filter(h=>h&&fields.every(f=>Object.hasOwn(h,f)&&h[f]===x[f]));
    if(matches.length===1 && ["wait","pass","fail"].includes(matches[0].card?.class))
      historyIndex.set(x,matches[0]);
  }
}
const point=(v,u)=>Number.isFinite(v)?fmt(v)+(u==="%"?"%":u?" "+u:""):"未知";
const positive=n=>known(n)&&n>0;
// Compare the time-zone adjusted second and the entire fractional part.
// Date.parse alone would collapse distinct observations within one ms.
function instant(at){
  const m=typeof at==="string"&&at.match(/^(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2})(?:\.(\d{1,9}))?(Z|[+-]\d{2}:?\d{2})$/i);
  if(!m)return "";
  const ms=Date.parse(m[1]+m[3]);
  return Number.isFinite(ms)?new Date(ms).toISOString().slice(0,19)+"."+(m[2]||"").padEnd(9,"0"):"";
}
function readings(g){
  return (Array.isArray(g?.observations)?g.observations:[]).filter(o=>o&&typeof o==="object")
    .sort((a,b)=>instant(b.at).localeCompare(instant(a.at)));
}
function goalInfo(x){
  const h=historyIndex.get(x),g=x.outcome;
  if(h)return {tone:h.card.class,title:h.card.short||h.name||caption(x),h};
  const info={title:g?.purpose||caption(x),tone:"wait",g};
  if(!g)return {...info,message:"未记录事前目标"};
  info.review=reviewInfo(g);
  if(!info.review.legacy){
    const r=info.review.status;
    if(!r)return {...info,message:"复看状态待核"};
    if(["conflict","observing","blocked","manual","withdrawn"].includes(r.state))
      return {...info,message:reviewStates.get(r.state)};
    if(g.kind==="business"&&!["business","arithmetic"].includes(r.scope))return {...info,message:"经营依据待核"};
  }
  const valid=["higher","lower"].includes(g.direction)&&[g.before,g.target].every(Number.isFinite)
    &&g.purpose&&g.metric&&typeof g.unit==="string"&&instant(g.frozenAt);
  const business=g.kind==="business";
  const obs=readings(g), last=obs[0];
  const collision=business&&obs.some(o=>instant(o.at)===instant(last.at)&&
    (o.after!==last.after||o.count!==last.count||o.windowHours!==last.windowHours));
  const aligned=!business||([24,48,168].includes(g.windowHours)&&positive(g.minSample)&&
    positive(g.count)&&g.count>=g.minSample&&last?.count===g.count&&last.windowHours===g.windowHours&&
    last.after===g.after&&obs.every(o=>instant(o.at))&&instant(last.at)>=instant(g.frozenAt));
  if(collision||g.state==="conflict")return {...info,message:"口径冲突"};
  if(!valid||!aligned||!Number.isFinite(g.after)||!["business","trial",undefined].includes(g.kind))
    return {...info,message:!valid?"目标信息不完整":business?"待补足同窗口观测与样本":"待测量"};
  const delta=(g.target-g.after)*(g.direction==="higher"?1:-1);
  const scope=info.review.status?.scope;
  // The server grades the original ratio. Only its displayed observation
  // rounds to six places. A miss must reconstruct a value in that interval.
  if(business&&scope==="business"&&["%","‰"].includes(g.unit)){
    const miss=g.state==="miss"&&Number.isFinite(g.gap)&&g.gap>0;
    const met=g.state==="met"&&g.gap===0;
    const halfStep=Number(g.after.toFixed(6))===g.after?0.0000005:0;
    // Form bounds before comparing so subtracting near-equal values
    // (e.g. 10.0000005 - 10) does not reject the half-step itself.
    const lower=g.after-halfStep, upper=g.after+halfStep;
    const higher=g.direction==="higher";
    const implied=miss?g.target+(higher?-g.gap:g.gap):null;
    if((miss&&implied>=lower&&implied<=upper)||(met&&(higher?g.target<=upper:g.target>=lower)))
      return {...info,tone:miss?"fail":"pass",preciseRatio:true};
    return {...info,message:"待核对"};
  }
  if(g.state==="met"&&g.gap===0&&delta<=0){
    if(scope==="arithmetic")return {...info,message:"数值达到门槛，仅核算术，未验证经营效果"};
    return {...info,tone:"pass"};
  }
  if(g.state==="miss"&&Number.isFinite(g.gap)&&g.gap>0&&delta>0&&Math.abs(delta-g.gap)<=1e-8*Math.max(1,delta))
    return {...info,tone:"fail"};
  return {...info,message:g.state==="pending"?"待观察":"待核对"};
}
function goalTable(rows){
  const heads=["看什么","改前","事前目标","实测","与目标相比"];
  return '<div class="gtable" role="table" aria-label="目标与测量对照"><div class="gline gth" role="row">'+
    heads.map(v=>`<span role="columnheader">${v}</span>`).join("")+'</div>'+
    rows.filter(r=>Array.isArray(r)&&r.length>=5).map(r=>'<div class="gline" role="row">'+
    heads.map((title,i)=>`<span role="cell" class="col${i} ${i===4&&["good","short","bad","neutral"].includes(r[5])?r[5]:""}">
    <small class="gh">${title}</small><span>${esc(r[i])}</span>${!i&&r[6]?`<small class="gdelta">${esc(r[6])}</small>`:""}</span>`).join("")+'</div>').join("")+'</div>';
}
function share(x){
  const sum=aggregate(visible).sum;
  if(!known(sum)||!sum||money(x)<0)return "占比未知";
  const pct=money(x)/sum*100;
  return "占所选已知用量 "+(pct>0&&pct<0.1?"不足 0.1":pct>99.9&&pct<100?"超过 99.9":pct.toFixed(1))+"%";
}
const actions=new Map([["continue","继续"],["adjust","调整"],["stop","停止"],["hold","暂缓"]]);
const reviewStates=new Map([
  ["pending","当前待复看"],["reviewed","当前意见已核对"],["waiting","已核对，等待新证据"],
  ["due_missing","已到期，仍缺少新证据"],["observing","样本或证据待补"],["conflict","复看依据冲突"],
  ["withdrawn","已撤回"],["manual","待人工核对"],["blocked","保护条件阻断"]
]);
const reviewScopes=new Map([["business","同口径经营观测"],["arithmetic","只核算术"],
  ["technical","技术验证"],["unknown","范围未知"]]);

// Only the server knows the effective revision and whether evidence is overdue.
function consistentReview(state,rows,due){
  if(state==="waiting"||state==="due_missing")
    return due!==null&&rows.length>0&&rows.every(f=>f.action==="hold");
  if(state==="reviewed")return due===null&&rows.length>0&&rows.every(f=>f.action!=="hold");
  return due===null&&!rows.length;
}
function reviewInfo(g){
  const followups=g.followups??[];
  const notes=Array.isArray(followups)?followups.filter(f=>typeof f?.note==="string"&&f.note.trim()):[];
  if(!Object.hasOwn(g,"reviewStatus"))return {notes,label:notes.length?"旧版意见":"",legacy:true};
  const r=g.reviewStatus, refs=r?.currentRefs, due=r?.dueAt;
  const stamp=instant(due);
  const validDate=due===null||(stamp&&/(Z|\+00:00)$/.test(due)&&stamp.slice(0,19)===due.slice(0,19));
  const ids=new Set(notes.map(f=>f.ref)), current=new Set(Array.isArray(refs)?refs:[]);
  if(r?.version!==2||!reviewStates.has(r.state)||!reviewScopes.has(r.scope)||!validDate||
     !Array.isArray(refs)||current.size!==refs.length||!refs.every(id=>ids.has(id))||
     !Array.isArray(followups)||notes.length!==followups.length||ids.size!==notes.length||
     notes.some(f=>typeof f.ref!=="string"||!/^[A-Za-z0-9][A-Za-z0-9_-]{0,71}$/.test(f.ref)||!actions.has(f.action))||
     !consistentReview(r.state,notes.filter(f=>current.has(f.ref)),due))
    return {notes,label:"复看状态待核"};
  return {notes,label:r.state==="due_missing"?"到期缺数":reviewStates.get(r.state),status:r,current};
}
function reviewDetail({notes,label,legacy,status:r,current}){
  const group=(title,rows)=>rows.length?`<strong>${title}</strong><p>${rows.map(f=>
    (actions.get(f.action)||"待核对")+" · "+esc(f.note)).join("<br>")}</p>`:"";
  if(!r){
    const text=legacy?(notes.length?"旧版意见，所见版本未证实，仅供参考。":"旧版未提供复看状态。"):label;
    const hold=legacy&&notes.some(f=>f.action==="hold")?"未登记等待条件。":"";
    return `<strong>复看</strong><p>${text}${hold}</p>`+group("参考意见",notes);
  }
  return `<strong>复看</strong><p>${reviewStates.get(r.state)} · ${reviewScopes.get(r.scope)}${r.dueAt?" · 到期时间 "+date(r.dueAt):""}</p>`+
    group("当前意见",notes.filter(f=>current.has(f.ref)))+
    group("历史意见",notes.filter(f=>!current.has(f.ref)));
}
// A blocked trial can show a checkable shortfall without grading the goal.
function blockedShortfall(g,r){
  if(r?.state!=="blocked"||r.scope!=="technical"||g.kind!=="trial"||g.state!=="miss")return false;
  if(![g.metric,g.purpose,g.unit].every(v=>typeof v==="string"&&v.trim())||!instant(g.frozenAt)||
     !["higher","lower"].includes(g.direction)||!Number.isFinite(g.gap)||g.gap<=0)return false;
  if(![g.before,g.target,g.after].every(v=>Number.isFinite(v)&&Math.abs(v)<2**53&&
    (g.unit!=="%"||(v>=0&&v<=100))))return false;
  const delta=g.direction==="higher"?g.target-g.after:g.after-g.target;
  return delta>0&&Math.abs(delta-g.gap)<=Number.EPSILON*Math.max(delta,g.gap);
}
function goalDetail(x,inline){
  const {tone,g,h,message,preciseRatio,review}=goalInfo(x), c=h?.card, t=usage(x), i=visible.indexOf(x);
  const business=g?.kind==="business", unit=g?.unit, diffUnit=unit==="%"?"个百分点":preciseRatio&&unit==="‰"?"千分点":unit;
  const observations=readings(g);
  const target=g&&["lower","higher"].includes(g.direction)&&Number.isFinite(g.target)?
    (g.direction==="higher"?"≥ ":"≤ ")+point(g.target,unit):"未知";
  const delta=g?.after-g?.before;
  const change=Number.isFinite(delta)&&Number.isFinite(g?.after)&&Number.isFinite(g.before)?
    delta===0?"持平":(delta>0?"增加 ":"减少 ")+point(+Math.abs(delta).toPrecision(12),diffUnit):"";
  const gap=blockedShortfall(g,review?.status)?"数值未达，还差 "+point(g.gap,diffUnit):
    tone==="pass"?"已达到":tone!=="fail"?"待判断":
    preciseRatio&&g.gap<1e-6?"差距小于 0.000001 "+diffUnit:"还差 "+point(g?.gap,diffUnit);
  const rows=g?[[g.metric||"未知",point(g.before,unit),target,point(g.after,unit),gap,
    tone==="pass"?"good":tone==="fail"?"short":"neutral",change]]:
    Array.isArray(c?.rows)&&c.rows.length?c.rows:metrics(x).map(m=>[m.name||"未提供指标",point(m.before,m.unit),"未记录",point(m.after,m.unit),"无法计算","neutral"]);
  const title=g?.purpose||c?.goal||h?.name||x.title||x.id;
  const scope=g?(business?"发布后观察":g.kind==="trial"||g.kind===undefined?"内部试验":"类型待核对"):c?"历史核验 · "+(c.scope||"已核记录"):"原始记录";
  const plan=g?(g.metric||"主指标")+" "+target+(business?" · "+point(g.windowHours,"小时")+" · 至少 "+point(g.minSample,"个样本"):"")+(g.guard?" · "+g.guard:""):
    c?.plan||c?.basis||"缺少事前目标，不按实测结果补定门槛。";
  const biz=c?.business||(business?(observations.length?"已记录 "+observations.length+" 次观察，当前样本 "+point(g.count,"个")+"。观察结果不代表因果关系。":"尚无发布后观察，不能判断业务效果。"):"暂无发布后观察，试验结果不能代表业务成效。");
  const conclusion=c?.conclusion||message||(review?.status?.scope==="arithmetic"?"算术目标":business?"业务目标":"试验目标")+grades[tone]+(preciseRatio?" · 按未舍入值判断":"");
  const reason=x.reason||(decision(x)==="pending"?"尚无正式决定":"未提供公开理由");
  const nav=inline?`<div class="gnext"><small>${i+1} / ${visible.length}</small>${[-1,1].map(n=>`<button data-step="${n}" aria-label="${n<0?"上一项":"下一项"}" ${visible[i+n]?"":"disabled"}>${icon(n<0?"ChevronLeft":"ChevronRight")}</button>`).join("")}</div>`:"";
  return `<div class="gpad">
   <div class="gtop"><span class="gmeta">${identity(x.team)}${esc(teamName(x.team))} · ${esc(scope)}</span>${nav}</div>
   <div class="gquestion"><h2>${esc(title)}</h2>${badge(x)}</div>
   <p class="gchange">${esc(c?.change||x.change||h?.brief||"未提供改动说明")}</p>
   <p class="gplan"><b>事前要求</b>${esc(plan)}</p>
   ${goalTable(rows)}
   <div class="gfind" data-tone="${tone}">${icon("Info")}<div><strong>${esc(conclusion)}</strong>
    ${c?.why?`<p>${esc(c.why)}</p>`:""}<p>${decision(x)==="pending"?"进度":"正式决定"} · ${decisions.get(decision(x))}　${esc(reason)}</p></div></div>
   <div class="rowbiz"><strong>业务效果</strong><p>${esc(biz)}</p>
    ${observations.map(o=>`<p>${date(o.at)} · ${esc(point(o.windowHours,"小时"))} · ${esc(point(o.count,"个样本"))} · ${esc(point(o.after,unit))} ${esc(o.note)}</p>`).join("")}
    ${review?reviewDetail(review):`<strong>复查建议</strong><p>${esc(c?.next||"暂未记录")}</p>`}</div>
   <div class="gbill"><div><span>本项已知投入</span><b>${money(x)<0?"用量未知":total(t)+" Token"}</b></div>
    <div class="costtxt"><strong>${t.awaitingTerminal?"等待关联轮次完成":share(x)}</strong>${jointFor(x).length?"<p>同轮另有共用，见用量明细</p>":""}<p>≥ 为已知下界，缺失不按零计。</p><p>${statusText(t)} · 输入 ${fmt(t.input)} · 输出 ${fmt(t.output)}<br>其中缓存 ${fmt(t.cached)} · 耗时 ${Number.isFinite(g?.durationMs)&&g.durationMs>=0?point(g.durationMs,"毫秒"):"未知"}</p></div></div>
   <details class="gnotes"><summary>查看样本、依据和用量明细 ${icon("ChevronDown")}</summary>
    <div class="detail proofBody">${g?`<p>目标冻结 · ${date(g.frozenAt)}</p>`:""}${c?.basis?`<p>${esc(c.basis)}</p>`:""}${resultPane(x)}${costPane(x)}${evidencePane(x)}</div></details>
   <div class="gfooter">所属轮次　${esc(x.round)}${inline?'<button class="glink" data-peer>查看同轮目标</button>':""}</div></div>`;
}
function displayGoal(k,focus){
  const x=visible.find(v=>key(v)===k)||visible[0];
  selectedGoal=x?key(x):"";
  for(const b of $("records").querySelectorAll(".gentry"))b.setAttribute("aria-pressed",String(b.dataset.key===selectedGoal));
  $("gside").innerHTML=x?goalDetail(x,true):'<div class="gempty">没有符合条件的记录</div>';
  if(focus){
    $("records").querySelector('[aria-pressed=true]')?.scrollIntoView({block:"nearest"});
    ($("gside").querySelector('[data-step="'+focus+'"]:enabled')||$("gside").querySelector('[data-step]:enabled'))?.focus({preventScroll:true});
  }
}
function renderGoals(){
  const stats=$("stats");
  stats.hidden=false;
  stats.innerHTML=Object.entries(grades).map(([k,label])=>{
    const part=visible.filter(x=>k==="all"||goalInfo(x).tone===k),s=aggregate(part);
    return `<button class="gstat" data-grade="${k}" data-tone="${k}" aria-pressed="${grade===k}"><span class="gstatname"><i></i>${label}<b>${part.length} 项</b></span>
      <strong>${(s.present||s.hasJoint)?s.value+"<small>Token</small>":part.length?"未计量":"—"}</strong>
      <span class="gstatnote">${part.length?"已知 "+s.present+"/"+part.length+" 项 · "+(s.complete===part.length?"完整":"不完整"):"暂无记录"}</span></button>`;
  }).join("");
  if(grade!=="all")visible=visible.filter(x=>goalInfo(x).tone===grade);
  $("listTitle").textContent="改进目标";
  const team=byTeam.get(state.team);
  const warning=team?.issues?`<div class="issue">${fmt(team.issues)} 项读取异常，结果可能不完整。</div>`:"";
  const empty=team?.state==="unconnected"?"团队尚未接入":team?.state==="error"?"团队读取异常":"暂无匹配记录";
  const grouped=state.sort==="group", groups=group(visible);
  if(grouped)visible=Array.from(groups.values()).flat();
  const entries=visible.map(x=>{
    const info=goalInfo(x), review=info.review;
    const peers=groups.get(roundKey(x));
    const label=grouped&&peers[0]===x?`<div class="glhead">${esc(teamName(x.team))} · ${esc(x.round)} · ${peers.length} 项</div>`:"";
    return label+`<button class="gentry" data-key="${esc(key(x))}">${identity(x.team)}<span class="gtitle"><b>${esc(info.title)}</b>
    <span title="${esc(teamName(x.team))}"><span class="teamShort">${esc(teamName(x.team))}</span> · ${money(x)<0?"用量未知":total(usage(x))+" Token"}</span>${review?.label?`<small class="reviewTag">${review.label}${review.status?.scope==="arithmetic"?" · 只核算术":""}</small>`:""}</span>
    <span class="gscore" data-tone="${info.tone}"><i></i>${info.g||info.h?grades[info.tone]:"无目标"}</span></button>`;
  }).join("");
  $("records").innerHTML=warning+(entries||`<div class="gempty">${empty} <button data-remove="all">清除筛选</button></div>`);
  $("count").textContent=visible.length+" 项 · 达标与正式保留分开统计，≥ 为已知下界，缺失不计零"+sharedNote(visible);
  displayGoal(selectedGoal);
}
$("records").addEventListener("keydown",e=>{
  if(state.view!=="goals"||!["ArrowUp","ArrowDown"].includes(e.key)||e.altKey||e.ctrlKey||e.metaKey)return;
  const entry=e.target.closest(".gentry");
  if(!entry)return;
  e.preventDefault();
  const entries=Array.from($("records").querySelectorAll(".gentry"));
  const next=entries[entries.indexOf(entry)+(e.key==="ArrowUp"?-1:1)];
  if(!next?.matches(".gentry"))return;
  next.focus();
  if(wide.matches)displayGoal(next.dataset.key);
});
$("gside").onclick=e=>{
 const b=e.target.closest("button");
 if(b?.dataset.step)displayGoal(key(visible[visible.findIndex(x=>key(x)===selectedGoal)+Number(b.dataset.step)]),b.dataset.step);
 if(b?.hasAttribute("data-peer")){
   const x=visible.find(y=>key(y)===selectedGoal);
   Object.assign(state,{team:x.team,round:x.round,pick:"",query:""});
   $("search").value="";grade="all";render();
 }
};

function matched(x,q) {
  return !q||[x.outcome?.purpose,x.outcome?.metric,historyIndex.get(x)?.card?.goal,historyIndex.get(x)?.name,teamName(x.team),x.team,x.id,x.round,x.title,x.change,x.reason,x.metric,x.sample,x.scope,
    labelOf(decision(x)),...(x.metrics||[]).map(m=>m.name),
    ...(x.history||[]).flatMap(h=>[h.note,h.ref,h.actor])].join(" ").toLowerCase().includes(q);
}
function render() {
  if(!data) return;
  $("heading").textContent=views[state.view];
  for(const b of $("views").children) {
    if(b.dataset.view===state.view) b.setAttribute("aria-current","page");
    else b.removeAttribute("aria-current");
  }
  $("teams").value=state.team;
  for(const b of $("days").children)b.setAttribute("aria-pressed",String(b.dataset.day===state.day));
  $("goalSort").hidden=state.view!=="goals";
  $("goalSort").value=state.sort;
  const selected=byTeam.get(state.team);
  const all=data.items.filter(x=>(!state.team||x.team===state.team)&&(!state.day||dayOf(x)===state.day));
  $("scopeCount").textContent=new Set(all.map(x=>x.team)).size+" 个团队有记录 · "+group(all).size+" 轮 · "+all.length+" 项改进";
  filterUI(all);
  const q=state.query.trim().toLowerCase();
  const subset=all.filter(x=>(!state.round||x.round===state.round)&&matched(x,q));
  visible=subset.filter(x=>!state.pick||(state.pick==="other"?isOther(x):state.pick===decision(x)));
  visible.sort((a,b)=>{
    const recent=Date.parse(b.at)-Date.parse(a.at);
    return state.sort==="amount"?money(b)-money(a)||recent:state.sort==="first"?-recent:recent;
  });
  const goals=state.view==="goals";
  $("work").classList.toggle("gwork",goals);
  $("stats").classList.toggle("gsummary",goals);
  $("gside").hidden=!goals;
  $("search").placeholder=goals?"搜索目标或轮次…":"搜索迭代…";
  if(goals)return renderGoals();
  $("gside").replaceChildren();
  const rounds=group(visible), cost=state.view==="tokens", grouped=state.view==="rounds";
  overview(cost?visible:subset);
  $("listTitle").textContent=grouped?"迭代轮次":cost?"用量明细":"迭代记录";
  const content=grouped?Array.from(rounds,roundGroup).join(""):columns(cost)+visible.map(row).join("");
  const empty=state.team&&!selected?"团队已不在本次数据中":selected?.state==="unconnected"?"该团队尚未接入":
    selected?.state==="error"?"该团队读取异常":!all.length?"暂无可展示的迭代记录":"没有匹配的迭代";
  const note=selected?.issues?`<div class="issue">${icon("TriangleAlert")}${fmt(selected.issues)} 项读取异常，以下结果可能不完整。</div>`:"";
  $("records").innerHTML=note+(visible.length?content:`<div class="empty">${icon("Inbox")}<b>${empty}</b>
      ${$("reset").disabled?"":'<button class="outline" data-remove="all">清除筛选</button>'}</div>`);
  $("count").textContent=visible.length?`${fmt(visible.length)} 项迭代 · ${fmt(rounds.size)} 个轮次`+(cost?" · ≥ 为已知下界":"")+sharedNote(visible):"";
}
function view(v) {
  state.view=v;grade="all";if(state.sort==="group")state.sort="recent";
  if((v==="tokens"||v==="goals") && state.sort==="recent") state.sort="amount";
  else if(v!=="tokens"&&v!=="goals" && state.sort==="amount") state.sort="recent";
  filters(false);

  render();
  window.scrollTo(0,0);
}
function clear(field) {
  if(field==="all"||field==="team") state.team=state.round="";
  if(field==="all") {grade="all";state.day="";state.query=$("search").value="";state.pick="";state.sort=state.view==="overview"||state.view==="rounds"?"recent":"amount";}
  else if(field==="sort") state.sort=state.view==="overview"||state.view==="rounds"?"recent":"amount";
  else if(["round","pick"].includes(field)) state[field]="";
  render();
}
function filters(show) {
  $("filters").hidden=!show;
  $("filter").setAttribute("aria-expanded",show);
}
$("views").onclick=e=>{
  const b=e.target.closest("[data-view]");
  if(b)view(b.dataset.view);
};
$("teams").onchange=e=>{state.team=e.target.value;state.round="";render();};
$("days").onclick=e=>{
  const b=e.target.closest("[data-day]");
  if(b){state.day=b.dataset.day;state.round="";render();}
};
$("goalSort").onchange=e=>{state.sort=e.target.value;render();};
$("stats").onclick=e=>{
  const b=e.target.closest("button");
  if(!b) return;
  if(b.dataset.grade){
    grade=b.dataset.grade;
    render();
    $("stats").querySelector('[aria-pressed=true]').focus({preventScroll:true});
    return;
  }
  if(b.hasAttribute("data-usage")) return view("tokens");
  state.pick=state.pick===b.dataset.pick?"":b.dataset.pick;
  render();
  Array.from($("stats").querySelectorAll("[data-pick]")).find(el=>el.dataset.pick===b.dataset.pick)?.focus({preventScroll:true});
};
$("filter").onclick=()=>filters($("filters").hidden);
$("done").onclick=()=>{filters(false);$("filter").focus();};
$("search").oninput=e=>{state.query=e.target.value;render();};
$("round").onchange=e=>{state.round=e.target.value;render();};
$("decision").onchange=e=>{state.pick=e.target.value;render();};
$("sort").onchange=e=>{state.sort=e.target.value;render();};
$("reset").onclick=()=>{clear("all");$("done").click();};
document.addEventListener("click",e=>{
  if(!e.target.closest(".filterWrap")) filters(false);
  const b=e.target.closest("[data-remove]");
  if(b) clear(b.dataset.remove);
});
$("records").onclick=e=>{
  const b=e.target.closest("button");
  if(!b) return;
  const {key:k,group:g,order}=b.dataset;
  if(k&&state.view==="goals"&&wide.matches){
    displayGoal(k);
    if($("gside").getBoundingClientRect().top<0)$("gside").scrollIntoView({block:"start"});
  }
  else if(k) openItem(k,b);
  else if(g) {
    if(expanded.has(g)) expanded.delete(g); else expanded.add(g);
    render();
    Array.from($("records").querySelectorAll(".group")).find(x=>x.dataset.group===g)?.focus({preventScroll:true});
  } else if(order) {
    state.sort=order==="amount"?(state.sort==="amount"?"recent":"amount"):(state.sort==="recent"?"first":"recent");
    render();
    $("records").querySelector('[data-order="'+order+'"]')?.focus({preventScroll:true});
  }
};


function resultPane(x) {
  const tr=metrics(x).map(m=>{
    const diff=difference(m);
    return `<tr><td>${esc(m.name||"未提供指标")}<small>${m.direction?word(m.direction):"方向未知"}${m.denominator!=null?" · 分母 "+esc(m.denominator):""}</small></td>
     <td>${metricValue(m.before,m.unit)}</td><td>${metricValue(m.after,m.unit)}</td><td class="${diff.tone}">${diff.text}</td></tr>`;
  }).join("");
  const pending=decision(x)==="pending";
  return `<section><h3>${pending?"当前进度":"决定依据"}</h3>
      <p>${esc(x.reason||(pending?"尚无正式决定":"未提供公开的决定理由"))}</p></section>
      ${x.change?`<section><h3>改动说明</h3><p>${esc(x.change)}</p></section>`:""}
      <section><h3>指标对比</h3>${!x.metric&&x.before==null&&x.after==null&&!x.metrics?.length?'<p>尚无测量数据</p>':
        `<table aria-label="指标明细"><thead><tr><th>指标</th><th>改动前</th><th>改动后</th><th>变化量</th></tr></thead><tbody>${tr}</tbody></table>`}
      <dl class="meta">${x.sample?field("样本",esc(x.sample)):""}${x.scope?field("适用范围",esc(x.scope)):""}
      ${x.guard?field("测量时的保护检查",word(x.guard)):""}${field("当前阶段",word(x.stage))}</dl></section>`;
}
function roleTotals(parts) {
  const roleName={CEO:"CEO",Manager:"Manager",Liaison:"Liaison",Worker:"Worker"};
  const rows=Object.entries(parts||{}).filter(([k,v])=>Object.hasOwn(roleName,k)&&known(v.total));
  if(!rows.length)return "";
  return '<dl class="bill">'+rows.map(([k,v])=>'<div><dt>'+roleName[k]+' · '+fmt(v.responses)+' 次响应</dt><dd>'+fmt(v.total)+'</dd></div>').join("")+'</dl>';
}
function groupBill(x) {
  const rounds=(data?.items||[]).filter(r=>roundKey(r)===roundKey(x));
  const joint=jointFor(x);
  if(!joint.length)return "";
  const entries=joint.map(s=>'<p>其中 '+fmt(s.ids.length)+' 项共用 '+fmt(s.total)+' Token</p>'+
    '<p>输入 '+fmt(s.input)+' · 其中缓存 '+fmt(s.cached)+' · 输出 '+fmt(s.output)+'</p>'+roleTotals(s.breakdown)).join("");
  return '<section><h3>同轮合计 · '+aggregate(rounds).value+' Token</h3>'+entries+
    '<p>共用部分只计一次。筛选不含全部关联项时，不计入所选合计。</p></section>';
}
function costPane(x) {
  const t=usage(x);
  const line=(name,n)=>`<div><dt>${name}</dt><dd>${numeric(n)}</dd></div>`;
  return `<section><h3>已知 Token · ${statusText(t)}</h3>${t.awaitingTerminal?"<p>关联会话仍待结束，当前响应尚未计入。</p>":""}<strong class="amountTotal">${total(t)}</strong>
      <dl class="bill">${line("输入",t.input)}${line("其中缓存",t.cached)}${line("输出",t.output)}</dl>
      <p>来源 · ${esc(t.sources?.join("、")||"未知")}</p>${roleTotals(t.breakdown)}
      ${t.breakdown?"<p>按已核实的专属轮次或直接调用计量。缓存已含在输入中，推理已含在输出中。</p>":""}</section>
      ${groupBill(x)}
      ${covered(t)?"":`<section><p class="note">${icon("Info")}${t.coverage==="conflict"?"冲突回执未计入。":""}仅显示已核对用量，缺失不按零计。</p></section>`}`;
}
function evidencePane(x) {
  const items=(x.history||[]).map(h=>`<li><div><b>${word(h.op)} · ${word(h.actor)}</b><time>${date(h.at)}</time></div>
    ${h.note?`<p>${esc(h.op==="review"&&["keep","withdraw","retry","stop"].includes(h.note)?"复核建议："+({keep:"保留",withdraw:"撤回",retry:"重试",stop:"停止"})[h.note]:h.op==="decide"&&decisions.has(h.note)?decisions.get(h.note):h.note)}</p>`:""}
    ${h.ref?`<small>证据 · ${esc(h.ref)}</small>`:""}</li>`).join("");
  return `<section>${items?`<ol class="trace">${items}</ol>`:"暂无可核验记录"}</section>
    <section><dl class="meta">${field("更新时间",date(x.at))}${field("团队编号",esc(x.team))}
      ${field("轮次",esc(x.round))}${field("迭代编号",esc(x.id))}</dl></section>`;
}
function displayPane(reset=true) {
  const pane=$("pane"), y=pane.scrollTop;
  for(const id of ["tabs","prev","next","position"]) $(id).hidden=schedule;
  $("drawerTitle").textContent=schedule?"本机调度":"迭代详情";
  if(schedule) {
    const w=data?.windowCoverage, o=w?.unavailable?null:(w?.counts??data?.observations);
    $("detailHeader").replaceChildren();
    pane.removeAttribute("role");pane.removeAttribute("aria-labelledby");
    const range=w?.start==null?"空窗口":`编号 ${fmt(w.start)}–${fmt(w.end)}`;
    const period=w?.fromAt?`${date(w.fromAt)} 至 ${date(w.untilAt)}`:"历史窗口，来源时段未声明";
    const coverage=w?.counts&&!w.unavailable?`
      <p>仅当前绑定窗口 · ${w.protocol==="window-2"?"五字段接力 v2 · 核原轮":w.protocol==="window-1"?"五字段接力 v1 · 无原轮锚":"历史协议"} · ${range}（上限 ${fmt(w.limit)}）</p>
      <p>${period}。最近核实扫描 ${w.lastAt?date(new Date(w.lastAt*1000).toISOString()):"无"}。</p>
      <p>${w.partial?"覆盖不全":"当前覆盖"} · 已核扫描 ${fmt(o.scans)} / 发现 ${fmt(w.found)}。
      缺号 ${fmt(w.gaps)}，待完成 ${fmt(w.pending)}，未闭合 ${fmt(w.unfinished)}，
      拒绝 ${fmt(w.rejected)}，不支持 ${fmt(w.unsupported)}。</p>
      <p>未上送 ${fmt(w.noSend)}。本地完成包含未上送的完整诊断，旧口径为 ${fmt(w.oldLocal)}。</p>`:
      "<p>以下为历史口径，覆盖范围待核。</p>";
    pane.innerHTML=o?`<section>${coverage}<dl class="bill">
      ${field("扫描",fmt(o.scans))}${field("本地完成",fmt(o.localComplete))}${field("首跳",fmt(o.first))}${field("闭合",fmt(o.closed))}</dl>
      <p>调度次数与正式迭代分开统计。团队和轮次筛选不影响这里的数字。</p></section>`:
      `<p>${w?.unavailable?"绑定窗口不可核验，未计入调度。":
        w===null?"未接入窗口来源。":"旧版服务未提供覆盖信息，窗口来源待核。"}</p>`;
  } else {
    const index=visible.findIndex(i=>key(i)===state.current);
    if(index===-1) return dialog.close();
    const x=visible[index];
    $("position").textContent=`${index+1} / ${visible.length}`;
    $("prev").disabled=index===0;
    $("next").disabled=index===visible.length-1;
    $("detailHeader").innerHTML=`<div>${badge(x)} <span>${esc(teamName(x.team))}</span><time>${date(x.at)}</time></div>
      <h2>${esc(x.metric?.startsWith(x.title)?caption(x):x.title||x.id)}</h2>`;
    const tab=state.tab;
    for(const b of $("tabs").children) {
      b.setAttribute("aria-selected",b.id===tab);
      b.tabIndex=b.id===tab?0:-1;
    }
    pane.setAttribute("role","tabpanel");
    pane.setAttribute("aria-labelledby",tab);
    pane.innerHTML=tab==="summary"?(state.view==="goals"?goalDetail(x,false):resultPane(x)):tab==="cost"?costPane(x):evidencePane(x);
  }
  pane.scrollTop=reset?0:y;
}
function openItem(k,b) {
  lastTrigger=b;
  schedule=!k;
  state.current=k;
  state.tab=state.view==="tokens"?"cost":"summary";
  displayPane();
  dialog.showModal();
}
function step(delta) {
  const i=visible.findIndex(x=>key(x)===state.current);
  if(i<0||!visible[i+delta]) return;
  state.current=key(visible[i+delta]);
  displayPane();
}
$("observations").onclick=()=>{

  openItem(null,$("observations"));
};
$("tabs").onclick=e=>{
  if(tabs.includes(e.target.id)) {state.tab=e.target.id;displayPane();}
};
$("prev").onclick=()=>step(-1);
$("next").onclick=()=>step(1);
$("close").onclick=()=>dialog.close();
dialog.onclose=()=>{
  const row=Array.from($("records").querySelectorAll("[data-key]")).find(b=>b.dataset.key===state.current);
  const target=row||(lastTrigger?.isConnected?lastTrigger:$("search"));
  target.focus({preventScroll:true});
  state.current=null;
  $("detailHeader").replaceChildren(); $("pane").replaceChildren();
};
for(const el of [dialog]) el.onclick=e=>{
  if(e.target!==el) return;
  const rect=el.getBoundingClientRect();
  if(e.clientX<rect.left||e.clientX>rect.right) el.close();
};
document.addEventListener("keydown",e=>{
  if(e.altKey||e.ctrlKey||e.metaKey) return;
  if(dialog.open) {
    if(!schedule&&["ArrowLeft","ArrowRight"].includes(e.key)) {
      e.preventDefault();
      const dir=e.key==="ArrowLeft"?-1:1;
      if(e.target.getAttribute("role")==="tab") {
        const id=tabs[(tabs.indexOf(state.tab)+dir+tabs.length)%tabs.length];$(id).click();$(id).focus();
      } else step(dir);
    }
    return;
  }

  if(e.key==="Escape"&&!$("filters").hidden) {filters(false);$("filter").focus();}
  if(e.key==="/"&&!e.target.closest("input,select")) {e.preventDefault();$("search").focus();}
});
function update(next) {
  const hash=JSON.stringify([next.items,next.teams,next.observations,{windowCoverage:next.windowCoverage},next.sharedUsage,next.meter]);
  const at=date(next.asOf);
  $("time").textContent=at.slice(11,19);
  $("time").title=at+" · 本地时间";
  if(hash===fingerprint) return;
  const focus=document.activeElement;
  const current=Array.from($("records").querySelectorAll("[data-key]"));
  const anchor=current.find(b=>b.getBoundingClientRect().bottom>0);
  const y=window.scrollY, top=anchor?.getBoundingClientRect().top;
  const proofHost=focus.closest("#pane,#gside");
  const saved=$("records").scrollTop, oldGoal=selectedGoal;
  const expandedProof=$("gside").querySelector("details[open]");
  data=next;
  indexHistory(data.items);
  byTeam=new Map(data.teams.map(t=>[t.id,t]));
  navigation();render();
  if(state.view==="goals"){
    $("records").scrollTop=saved;
    if(expandedProof&&oldGoal===selectedGoal)$("gside").querySelector("details").open=true;
  }
  const openNotes=$("pane").querySelector("details[open]");
  if(dialog.open) displayPane(false);
  if(openNotes&&$("pane").querySelector("details"))$("pane").querySelector("details").open=true;
  if(focus.matches(".gnotes summary"))proofHost?.querySelector("summary")?.focus({preventScroll:true});
  const nodes=Array.from(document.querySelectorAll("button[data-day],button[data-key],button[data-id],button[data-group],button[data-pick],button[data-grade],button[data-step]"));
  const match=(k,v)=>v!=null&&nodes.find(b=>b.dataset[k]===v);
  const same=match("key",anchor?.dataset.key);
  for(const k of ["day","key","id","group","pick","grade","step"]) {
    const replacement=match(k,focus.dataset[k]);
    if(replacement) {replacement.focus({preventScroll:true});break;}
  }
  if(y>0&&same) window.scrollBy(0,same.getBoundingClientRect().top-top);
  fingerprint=hash;
}
async function refresh() {
  if(loading) return;
  loading=true;
  $("refresh").disabled=true;
  $("records").setAttribute("aria-busy","true");
  $("sync").textContent="正在同步";
  const controller=new AbortController();
  const timeout=setTimeout(()=>controller.abort(),15000);
  try {
    const res=await fetch("/api/rsi",{cache:"no-store",mode:"same-origin",redirect:"error",signal:controller.signal});
    if(!res.ok) throw Error();
    const next=await res.json();
    if(!Array.isArray(next.teams)||!Array.isArray(next.items)) throw Error();
    update(next);
    const limited=next.meter&&next.meter.state!=="ready";
    $("notice").hidden=!limited;
    $("notice").textContent=limited?"本机用量凭据暂不完整，仅显示本次核实的部分。":"";
    $("sync").className=limited?"error":"ok";
    $("sync").textContent=limited?"部分同步":"已同步";
  } catch {
    historyIndex.clear();data=null; visible=[]; byTeam.clear(); fingerprint="";
    dialog.close();filters(false);
    $("notice").textContent="读取失败，已隐藏旧记录。请检查本机服务或刷新重试。";
    $("notice").hidden=false;
    $("sync").className="error";
    $("sync").textContent="连接异常";
    for(const id of ["stats","time","teams","days","scopeCount","choices","count","pane","detailHeader","gside"]) $(id).replaceChildren();
    $("time").removeAttribute("title");
    $("round").innerHTML=option("","全部轮次");
    for(const id of ["stats","choices","observations","filterCount"]) $(id).hidden=true;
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
