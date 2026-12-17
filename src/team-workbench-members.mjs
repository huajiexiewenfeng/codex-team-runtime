import { teamTone } from "./team-workbench-studio.mjs";

// Daily projections use Beijing calendar dates and six independent counters.
// An empty series is unknown. A measured zero is a real observation.
const DAY = 86400000;
const dayNumber = date => Date.parse(date + "T00:00:00Z") / DAY;
const isoDate = n => new Date(n * DAY).toISOString().slice(0, 10);
const shortDate = date => date.slice(5).replace("-", "/");
const fields = ["日期", "总 Token", "净 Token", "缓存输入", "非缓存输入", "输出", "用量记录"];
const fmt = value => value == null ? "—" : value.toLocaleString("en-US");
const esc = value => String(value ?? "").replace(/[&<>"']/g, c => ({
  "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
})[c]);
const share = (amount, total) => amount == null || !total ? "—"
  : amount > 0 && amount / total < .0005 ? "&lt;0.1%" : (amount / total * 100).toFixed(1) + "%";
const life = value => value === "active" ? "在队" : value === "exited" ? "已退出" : "状态未知";

function isDate(date) {
  return typeof date === "string" && /^\d{4}-\d\d-\d\d$/.test(date) &&
    Number.isFinite(dayNumber(date)) && isoDate(dayNumber(date)) === date;
}

function add(target, row) {
  for (let k = 1; k < fields.length; k++) {
    if (Number.isFinite(row[k])) target[k] = (target[k] ?? 0) + row[k];
  }
  return target;
}
const totals = days => days.reduce(add, Array(fields.length).fill(null));

function daily(rows, range) {
  const byDate = new Map();
  for (const row of rows ?? []) {
    const date = row[0];
    if (!isDate(date) || date < range.from || date > range.to) continue;
    if (!byDate.has(date)) byDate.set(date, [date, null, null, null, null, null, null]);
    add(byDate.get(date), row);
  }
  return [...byDate.values()].sort(([a], [b]) => a.localeCompare(b));
}

function dateRange(data, opts) {
  const asOf = Date.parse(data.asOf);
  const today = isoDate(Math.floor(((Number.isFinite(asOf) ? asOf : Date.now()) + 8 * 3600000) / DAY));
  let first = today;
  for (const team of data.teams) {
    const from = team.roster?.from;
    if (from < first && isDate(from)) first = from;
    for (const [date] of team.roster?.days ?? []) {
      if (date < first && isDate(date)) first = date;
    }
  }
  let from = first, to = today;
  if (opts.preset > 0) from = isoDate(dayNumber(today) - opts.preset + 1);
  else if (isDate(opts.from) && isDate(opts.to) && opts.from <= opts.to && opts.to <= today) {
    from = opts.from;
    to = opts.to;
  }
  return { first, today, from, to, span: from === to ? from : from + " — " + to,
    length: dayNumber(to) - dayNumber(from) + 1 };
}

function projectTeam(team, index, range) {
  const r = team.roster;
  const known = Array.isArray(r?.members);
  const members = r?.members ?? [];
  const days = daily(r?.days, range);
  const missingMetrics = known && ["not_configured", "missing", "unavailable", "unknown", "invalid"].includes(team.sources?.metrics?.status);
  const unassigned = daily(r?.unassigned, range);
  const active = members.filter(m => m.life === "active").length;
  const exited = members.filter(m => m.life === "exited").length;
  const status = team.available === false && !known ? "读取失败"
    : !known ? team.loading || team.refreshing ? "读取中" : "未加载"
    : missingMetrics ? "日报不可用" : r.partial ? "部分覆盖" : "";
  return {
    id: team.id, name: team.name || team.id, index, palette: ({release: 0, server: 1, upgrade: 2, pdc: 3, design: 4})[teamTone(team)] ?? index % 5,
    known, active, exited, status, registryName: r?.registryName, asOf: r?.asOf, members, models: r?.models ?? [],
    days, v: totals(days), unassigned, gap: totals(unassigned),
  };
}

function directory(teams, range) {
  const members = [], models = new Map();
  for (const team of teams) {
    for (const [i, member] of team.members.entries()) {
      const { thread, life, role = "Unknown" } = member;
      const name = member.name || role;
      const label = ["Manager", "Liaison"].includes(name) ? team.name + " · " + name : name;
      const days = daily(member.days, range);
      members.push({ team, name, label, role, life, thread, days, v: totals(days),
        key: JSON.stringify([team.id, thread || [name, role, i]]) });
    }
    for (const model of team.models) {
      const days = daily(model.days, range);
      if (!days.length) continue;
      const name = model.name || "未知模型";
      if (!models.has(name)) models.set(name, { name, label: name, key: name, days: [], teams: [] });
      const item = models.get(name);
      item.teams.push({ team, v: totals(days) });
      item.days.push(...days);
    }
  }
  for (const model of models.values()) {
    model.days = daily(model.days, range);
    model.v = totals(model.days);
  }
  return { members, models: [...models.values()] };
}

function sortedRows(rows, opts) {
  const query = (opts.query ?? "").trim().toLowerCase();
  const sort = opts.sort ?? "u1";
  const value = row => {
    if (sort === "name") return row.label;
    if (sort === "team") return row.team?.name ?? row.teams.length;
    if (sort === "role") return row.role;
    if (sort === "latest") return row.days.at(-1)?.[0];
    return row.v[Number(sort.slice(1))];
  };
  return rows.filter(row => {
    if (!row.team) return row.name.toLowerCase().includes(query);
    return (!opts.role || opts.role === row.role) &&
      [row.label, row.team.name, row.team.registryName, row.role, row.thread].join(" ").toLowerCase().includes(query);
  }).sort((a, b) => {
    const x = value(a), y = value(b);
    if (x == null || y == null) return x == null ? (y == null ? 0 : 1) : -1;
    const diff = typeof x === "number" ? x - y : x.localeCompare(y, "zh-CN");
    return (opts.sign ?? -1) * diff || (b.v[1] ?? 0) - (a.v[1] ?? 0);
  });
}

// Team/date affect both charts and directory. Query/role affect only visible rows.
export function buildMembersView(data, opts = {}) {
  const range = dateRange(data, opts);
  const teams = data.teams.map((team, index) => projectTeam(team, index, range));
  const selected = teams.filter(team => !opts.teamId || team.id === opts.teamId);
  const days = daily(selected.flatMap(team => team.days), range);
  const unassigned = selected.flatMap(team => team.unassigned);
  const { members, models } = directory(selected, range);
  const people = opts.mode !== "models";
  const unit = opts.unit ?? 1;
  const rows = sortedRows(people ? members : models, opts);
  return {
    teams, selected, days, v: totals(days), unit, people, rows, members, models, range,
    unassigned: unassigned.length ? totals(unassigned)[unit] : days.length ? 0 : null,
    name: opts.teamId ? selected[0]?.name ?? "所选团队" : "全部团队",
    subtotal: totals(rows.map(row => row.v))[unit],
  };
}

export function membersCsv({ people, range, rows }) {
  const headers = ["起始日期", "结束日期", ...(people ? ["团队", "登记名称", "角色", "在队状态"]
    : ["模型", "使用团队"]), ...fields.slice(1), "最近记录"];
  const records = rows.map(row => [
    range.from, range.to,
    ...(people ? [row.team.name, row.name, row.role, life(row.life)]
      : [row.name, row.teams.map(({ team }) => team.name).join(" / ")]),
    ...row.v.slice(1), row.days.at(-1)?.[0],
  ]);
  const quote = cell => {
    const s = String(cell ?? "");
    return '"' + (/^\s*[=+@-]|^[\t\r\n]/.test(s) ? "'" : "") + s.replaceAll('"', '""') + '"';
  };
  return "\ufeff" + [headers, ...records].map(row => row.map(quote).join(",")).join("\r\n");
}

const icons={
info:'<circle cx="12" cy="12" r="9"/><path d="M12 11v5m0-9v.5"/>',
calendar:'<rect x="3" y="5" width="18" height="16" rx="3"/><path d="M7 3v4m10-4v4M3 10h18M8 14h.3m3.7 0h.3M8 17h.3"/>',
down:'<path d="m6 9 6 6 6-6"/>',up:'<path d="M12 20V4m-7 7 7-7 7 7"/>',close:'<path d="m6 6 12 12M6 18 18 6"/>',
search:'<circle cx="10" cy="10" r="6.5"/><path d="m15 15 5.5 5.5"/>',download:'<path d="M12 3v12m-5-5 5 5 5-5M4 15v4c0 1 .6 1.5 1.5 1.5h13c1 0 1.5-.5 1.5-1.5v-4"/>',
chat:'<path d="M13 4H6a2 2 0 0 0-2 2v14l5-3h9a2 2 0 0 0 2-2v-4M13 11l8-8m-5 0h5v5"/>',
sort:'<path d="M8 20V4L4 8m12-4v16l4-4"/>',desc:'<path d="M12 4v16m-6-6 6 6 6-6"/>',asc:'<path d="M12 20V4m-6 6 6-6 6 6"/>',
rack:'<rect x="3" y="4" width="18" height="6" rx="2"/><rect x="3" y="14" width="18" height="6" rx="2"/><path d="M6.7 7H7m-.3 10H7m7-10h3m-3 10h3"/>',
box:'<path d="m12 2 9 5v10l-9 5-9-5V7l9-5Zm0 20V12l9-5m-9 5L3 7m4.5-2.5 9 5V13"/>',layers:'<path d="m3 7 9-4 9 4-9 4-9-4Zm0 5 9 4 9-4M3 17l9 4 9-4"/>',
org:'<path d="M12 9v4M5 16v-3h14v3"/><rect x="9" y="3" width="6" height="6" rx="1.5"/><rect x="2" y="16" width="6" height="5" rx="1"/><rect x="16" y="16" width="6" height="5" rx="1"/>',pen:'<path d="m4 20 1-7L15 3l6 6-10 10-7 1Zm8-14 6 6m-14 8 6-6M3 4h4M5 2v4"/><circle cx="11" cy="13" r="1.3"/>',
model:'<rect x="5" y="5" width="14" height="14" rx="3"/><rect x="9" y="9" width="6" height="6" rx="1.5"/><path d="M9 3v2m6-2v2m-6 14v2m6-2v2M3 9h2m-2 6h2m14-6h2m-2 6h2"/>',next:'<path d="m9 5 7 7-7 7"/>'
};
function icon(id){return '<svg class="icon" aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.85" stroke-linecap="round" stroke-linejoin="round">'+icons[id]+'</svg>'}


const paletteIcons = ["box", "rack", "layers", "org", "pen"];
const dot = t => '<i class="dot palette-' + t.palette + '"></i>';
const tile = t => '<span class="tile palette-' + t.palette + '">' + icon(paletteIcons[t.palette]) + '</span>';
const modelIcon = '<span class="tile palette-model">' + icon("model") + '</span>';
const roleBadge = role => '<span class="member-badge ' +
  (["Manager", "Worker", "Liaison"].includes(role) ? role : "old") + '">' + esc(role) + '</span>';
const chatUrl = thread => typeof thread === "string" && /^[A-Za-z0-9_-]{1,128}$/.test(thread)
  ? "codex://threads/" + encodeURIComponent(thread) : null;

function avatar({ team, role, thread }) {
  const crown = '<path d="M12 12 9 5l6 2 3-4 3 4 6-2-3 7" fill="currentColor"/>';
  const headset = '<path d="M12 9c0-7 12-7 12 0M6 16q1-9 12-9t12 9M30 22v5h-5" stroke="currentColor" stroke-width="1.8" fill="none"/>';
  const antenna = '<path d="M18 11V6" stroke="currentColor" stroke-width="1.8"/><circle cx="18" cy="6" r="2.4" fill="currentColor"/>';
  const mouth = role === "Manager" ? "M14 26h8" : /[13579bdf]$/i.test(thread) ? "M15 25q3 3 6 0" : "M16 26h4";
  return '<svg class="avatar palette-' + team.palette + '" width="36" height="36" viewBox="0 0 36 36" aria-hidden="true">' +
    (role === "Manager" ? crown : role === "Liaison" ? headset : antenna) +
    '<rect x="4" y="16" width="28" height="8" rx="3" fill="currentColor"/>' +
    '<rect x="6.7" y="10" width="22.6" height="20" rx="7" fill="white" stroke="currentColor" stroke-width="1.8"/>' +
    '<rect x="10" y="14" width="16" height="9" rx="4.5" fill="currentColor"/>' +
    '<path d="M14.5 17.5v2.2m7-2.2v2.2" stroke="white" stroke-linecap="round" stroke-width="2.2"/>' +
    '<path d="' + mouth + '" stroke="currentColor" stroke-linecap="round" stroke-width="1.7" fill="none"/></svg>';
}

function spark(days, range, unit, palette) {
  if (!days.length) return '<span class="no">—</span>';
  const count = Math.min(28, range.length);
  const buckets = Array(count).fill(null);
  for (const row of days) {
    if (row[unit] == null) continue;
    const idx = Math.floor((dayNumber(row[0]) - dayNumber(range.from)) * count / range.length);
    buckets[idx] = (buckets[idx] ?? 0) + row[unit];
  }
  const high = Math.max(1, ...buckets), width = 112 / count, bar = Math.min(12, width * .68);
  const bars = buckets.map((n, i) => {
    if (n == null) return "";
    const h = Math.max(1, n / high * 25);
    return `<rect x="${width * (i + .5) - bar / 2}" y="${27-h}" width="${bar}"
      height="${h}" opacity="${.45 + .55 * n / high}" rx="1.1"/>`;
  });
  return `<svg class="palette-${palette}" viewBox="0 0 112 28" preserveAspectRatio="none"
    fill="var(--tone)" role="img" aria-label="分段用量趋势">${bars.join("")}</svg>`;
}

function axis(n) {
  return n >= 1e8 ? +(n / 1e8).toFixed(2) + " 亿" : n >= 1e4 ? +(n / 1e4).toFixed(2) + " 万" : fmt(n);
}

// Date offsets preserve gaps, including days with no observations.
function draw(box, days, { range, unit }, palette, emptyText) {
  if (!days.length) {
    box.innerHTML = '<div class="member-empty">' + esc(emptyText || "此时间段暂无用量记录") + '</div>';
    return;
  }
  const w = Math.max(180, box.clientWidth), h = Math.max(120, box.clientHeight);
  const left = 61, width = w - left - 9, base = h - 27, top = 12, n = range.length;
  const first = dayNumber(range.from), values = new Map();
  let peak = 1;
  for (const row of days) {
    values.set(dayNumber(row[0]) - first, row[unit]);
    peak = Math.max(peak, row[unit] ?? 0);
  }
  const power = 10 ** Math.floor(Math.log10(peak / 3));
  const step = Math.max(1, Math.ceil(peak / 3 / power) * power);
  const x = i => left + width * (i + .5) / n;
  const y = v => base - (base - top) * v / (3 * step);
  const id = box.id + "-sky";
  let svg = `<svg class="palette-${palette}" role="img" tabindex="0" viewBox="0 0 ${w} ${h}"
    aria-label="每日${fields[unit]}，${range.span}，使用左右方向键查看每天的用量">
    <defs><linearGradient x1="0" y1="0" x2="0" y2="1" id="${id}">
      <stop stop-color="var(--tone)" stop-opacity=".97"/><stop offset="1" stop-color="var(--tone)" stop-opacity=".55"/>
    </linearGradient></defs>`;
  for (let j = 0; j <= 3; j++) {
    const yy = y(j * step);
    svg += `<line x1="${left}" x2="${left+width}" y1="${yy}" y2="${yy}" stroke="#e2e8f1"
      stroke-dasharray="${j ? "3 4" : "0"}"/><text x="${left-11}" y="${yy+4}" text-anchor="end">${axis(j * step)}</text>`;
  }
  const labels = Math.min(n, Math.max(2, Math.floor(width / 77) + 1));
  for (let j = 0; j < labels; j++) {
    const i = labels === 1 ? 0 : Math.round((n - 1) * j / (labels - 1));
    const anchor = n < 7 ? "middle" : j === 0 ? "start" : j === labels - 1 ? "end" : "middle";
    svg += `<text x="${x(i)}" y="${h-5}" text-anchor="${anchor}">${shortDate(isoDate(first + i))}</text>`;
  }
  const bar = Math.min(32, Math.max(1, width / n * .72));
  for (const [i, v] of values) {
    if (v == null) continue;
    svg += `<rect x="${x(i)-bar/2}" y="${y(v)}" width="${bar}" height="${base-y(v)}"
      rx="${Math.min(bar/2, 3)}" fill="url(#${id})"/>`;
  }
  const focused = box.contains(box.ownerDocument.activeElement);
  box.innerHTML = svg + '<g class="hover"></g></svg><div class="hint" role="status" hidden></div>';
  const hint = box.querySelector(".hint"), hover = box.querySelector(".hover"), plot = box.querySelector("svg");
  let index = n - 1;
  function show(i) {
    index = Math.min(n - 1, Math.max(0, i));
    const xx = x(index), value = values.get(index);
    hover.innerHTML = `<path d="M${xx} ${top}V${base}" stroke="#8596b4" stroke-dasharray="3 3"/>` +
      (value == null ? "" : `<circle cx="${xx}" cy="${y(value)}" r="4" fill="var(--tone)" stroke="white" stroke-width="2"/>`);
    hint.innerHTML = `<span>${isoDate(first + index)}</span><br><b>${value == null ? "无记录" : fmt(value)}</b>`;
    hint.hidden = false;
    hint.style.left = Math.max(2, Math.min(w - 148, xx > w * .64 ? xx - 147 : xx + 11)) + "px";
    hint.style.top = "4px";
  }
  function hide() { hint.hidden = true; hover.replaceChildren(); }
  plot.onpointermove = e => show(Math.floor((e.clientX - plot.getBoundingClientRect().left - left) / width * n));
  plot.onpointerleave = hide;
  plot.onfocus = () => show(index);
  plot.onblur = hide;
  plot.onkeydown = e => {
    if (e.key !== "ArrowRight" && e.key !== "ArrowLeft") return;
    e.preventDefault();
    show(index + (e.key === "ArrowLeft" ? -1 : 1));
  };
  if (focused) plot.focus({ preventScroll: true });
}

const template = `
<section class="between sectionhead">
  <div class="actions">
  <h2 id="members-title">团队与成员</h2>
    <div class="counts" id="members-counts"></div>
    <button class="help" data-open="about"><span data-i="info"></span>统计口径</button></div>
  <div class="actions">
<div class="seg" id="members-preset">
    <button data-days="1">今日</button>
    <button data-days="7">近 7 天</button>
    <button data-days="30">近 30 天</button>
    <button data-days="0">全部时间</button></div>
<button class="date" data-open="date"><span data-i="calendar"></span><span id="members-range"></span><span data-i="down"></span></button></div></section>
<div class="read-note" id="members-read-note" role="status"></div>
<section class="box overview">
<div class="left">
  <div class="barhead">
  <div class="scope"><h2 id="members-scopeTitle">全部团队</h2>
    <button id="members-clearTeam" class="reset" hidden>查看全部<span data-i="close"></span></button>
    <button id="members-partial" class="partial" data-open="about">部分覆盖<span data-i="info"></span></button></div><span class="chartlabel"><i></i><span id="members-kind">每日总 Token</span></span></div>
  <div class="stat" id="members-stats"></div>
  <div id="members-chart" class="plot"></div></div>
<div class="right">
  <div class="barhead"><h2>团队用量分布</h2>
  <div class="seg smallseg" id="members-metric">
    <button data-unit="1">总 Token</button>
    <button data-unit="2">净 Token</button></div></div>
  <div class="ranking" id="members-rank"></div></div></section>
<section class="box directory">
  <div class="tablehead">
  <div class="tabs">
    <button data-mode="members">成员明细 <span class="pill" id="members-nMember"></span></button>
    <button data-mode="models">模型用量 <span class="pill" id="members-nModel"></span></button></div>
<div class="tools">
    <button id="members-resetFilters" hidden>清除筛选</button>
    <label class="search"><span data-i="search"></span><input id="members-query" placeholder="搜索成员或团队" aria-label="搜索成员或团队" type="search"></label>
    <label class="chooser" id="members-teamPicker"><select aria-label="团队筛选" id="members-team"></select><span data-i="down"></span></label>
    <label class="chooser" id="members-roleWrap"><select aria-label="角色筛选" id="members-role"><option value="">全部角色</option><option>Manager</option><option>Worker</option><option>Liaison</option></select><span data-i="down"></span></label>
    <button id="members-export" class="btn" title="导出当前列表的 CSV 文件"><span data-i="download"></span>导出</button></div></div>
<div class="scroll"><table id="members-usage" aria-label="成员明细"><colgroup></colgroup><thead></thead><tbody></tbody></table>
  <div id="members-empty" hidden class="member-empty"><span id="members-reason"></span>
    <button class="btn" id="members-emptyClear">清除筛选</button></div></div>
<div class="between tfoot">
  <div id="members-foot" aria-live="polite"></div>
    <button id="members-backTop">回到顶部 <span data-i="up"></span></button></div></section>
<div class="footer between"><span>本机只读数据 · 北京时间</span><span id="members-source"></span></div>

<dialog id="members-about" aria-label="统计口径">
  <div class="between dh"><h2>统计口径</h2>
    <button data-close class="close" aria-label="关闭"><span data-i="close"></span></button></div>
  <div class="db" id="members-explain"></div></dialog>
<dialog id="members-date" aria-label="自定义时间">
  <div class="between dh"><h2>自定义时间</h2>
    <button data-close class="close" aria-label="关闭"><span data-i="close"></span></button></div>
  <form class="db" id="members-dates">
  <div class="dateinput">
    <label>开始日期<input type="date" id="members-from" required></label>
    <label>结束日期<input type="date" id="members-to" required></label></div>
  <div class="between"><span id="members-dateMsg" role="alert" class="muted"></span>
    <button class="member-primary">应用日期</button></div></form></dialog>
<dialog id="members-detail" aria-label="用量明细">
  <div class="between dh"><h2 id="members-dTitle"></h2>
    <button data-close class="close" aria-label="关闭明细"><span data-i="close"></span></button></div>
  <div class="db" id="members-content"></div></dialog>
`;

function counts(teams) {
  const loaded = teams.filter(t => t.known);
  if (!teams.length) return "暂无团队";
  if (!loaded.length) return teams.every(t => t.status === "读取失败") ? "成员数据不可用" : "等待成员数据";
  const sum = fn => loaded.reduce((n, t) => n + fn(t), 0);
  const unknown = sum(t => t.members.length - t.active - t.exited);
  return [loaded.length + " 个团队", sum(t => t.active) + " 人在队", sum(t => t.exited) + " 人已退出",
    ...(unknown ? [unknown + " 人状态未知"] : [])].join("<i></i>");
}

function ranking({ teams, unit }, teamId) {
  const full = totals(teams.map(t => t.v))[unit];
  const sorted = [...teams].sort((a,b) => (b.v[unit] ?? -1) - (a.v[unit] ?? -1));
  return sorted.map(t => {
    const amount = t.v[unit], pct = full && amount ? Math.min(100, amount / full * 100) : 0;
    const people = !t.known ? t.status : t.active + " 人在队" + (t.exited ? " · " + t.exited + " 人已退出" : "");
    return `<button class="rank-team palette-${t.palette}" data-roster-team="${t.index}"
      aria-pressed="${t.id === teamId}" aria-label="筛选${esc(t.name)}" title="筛选${esc(t.name)}">
      <span class="identity">${tile(t)}<span class="teamcap">${esc(t.name)}<span>${people}</span></span></span>
      <svg class="meter" aria-hidden="true"><rect x="0" y="0" height="8" width="${pct}%" rx="4"/></svg>
      <b>${fmt(amount)}</b><span class="pct">${share(amount, full)}</span>
    </button>`;
  }).join("") || '<div class="member-empty">暂无团队</div>';
}

function header(people, opts) {
  const columns = [[people ? "成员" : "模型", "name", "l"], [people ? "所属团队" : "使用团队", "team", "l"],
    ...(people ? [["角色", "role", "l"]] : []), ["用量趋势", "", "m"], ["总 Token", "u1"],
    ["净 Token", "u2"], ["缓存输入", "u3"], ["最近记录", "latest"], [people ? "聊天" : "详情", "", "m"]];
  const ascending = opts.sign === 1;
  const cells = columns.map(([label, key, align = ""]) => {
    const active = opts.sort === key;
    const sort = active ? ' aria-sort="' + (ascending ? "ascending" : "descending") + '"' : "";
    const glyph = active ? (ascending ? "asc" : "desc") : "sort";
    return `<th scope="col" class="${align}"${sort}>${key
      ? `<button data-sort="${key}">${label}${icon(glyph)}</button>` : label}</th>`;
  });
  return `<colgroup>${"<col>".repeat(columns.length)}</colgroup><thead><tr>${cells.join("")}</tr></thead>`;
}

export function renderMemberRows({ rows, unit, range }) {
  return rows.map((row, i) => {
    const { team, label, days, v } = row, recent = days.at(-1)?.[0];
    const teamColumns = team ? `<td class="l"><button class="teamname" data-roster-team="${team.index}">
        ${dot(team)}${esc(team.name)}</button></td><td class="l">${roleBadge(row.role)}</td>`
      : `<td class="l"><span class="stack">${row.teams.map(({ team }) => dot(team)).join("")}${row.teams.length} 个团队</span></td>`;
    const url = chatUrl(row.thread);
    const action = !team ? `<button class="chat" aria-label="查看 ${esc(label)} 模型详情">${icon("next")}</button>`
      : !url ? '<span class="no" title="暂无有效会话">—</span>'
      : `<a href="${url}" class="chat" title="打开 ${esc(label)} 的 Codex 聊天" aria-label="打开 ${esc(label)} 的聊天">${icon("chat")}</a>`;
    return `<tr data-row="${i}">
      <td class="l"><div class="identity">${team ? avatar(row) : modelIcon}
        <button class="name" title="${esc(label)}">${esc(label)}</button>
        ${team && row.life !== "active" ? '<span class="old member-badge">' + life(row.life) + '</span>' : ""}
      </div></td>${teamColumns}
      <td><div class="trend" title="按所选区间分段，点击查看每日用量">${spark(days, range, unit, team?.palette ?? "model")}</div></td>
      ${[1,2,3].map(k => `<td class="${k === unit ? "tval" : ""}">${fmt(v[k])}</td>`).join("")}
      <td class="muted">${recent ? `<span title="${recent}">${shortDate(recent)}</span>` : "—"}</td>
      <td class="m">${action}</td>
    </tr>`;
  }).join("");
}

function memberInfo({ team, life: state, thread }) {
  const url = chatUrl(thread);
  return `<div class="between line"><span class="muted">工作台团队名</span><span>${esc(team.name)}</span></div>
    <div class="between line"><span class="muted">登记状态</span><span>${life(state)}</span></div>
    <div class="between line"><span class="muted">会话 ID</span><span class="mono">${url ? esc(thread) : "—"}</span></div>
    ${url ? `<div class="dactions"><a class="member-primary" href="${url}">打开 Codex 聊天 ${icon("chat")}</a>
      <button class="btn" data-copy>复制会话 ID</button></div>` : ""}`;
}

function detail(row, view) {
  const { team, name, days, v } = row;
  const { unit, range } = view;
  const distribution = team ? memberInfo(row) : "<h3>各团队用量</h3>" +
    [...row.teams].sort((a,b) => b.v[unit] - a.v[unit]).map(({ team, v }) =>
      `<div class="between line"><span class="flex">${dot(team)}${esc(team.name)}</span><b>${fmt(v[unit])}</b></div>`).join("");
  const summary = days.length ? `<div class="dv">${fields.slice(1).map((name, i) =>
    `<div><small>${name}</small><div class="num">${fmt(v[i+1])}</div></div>`).join("")}</div>
    <div class="between"><b>每日${fields[unit]}</b><span class="muted mini">${days.length} 天有记录</span></div>
    <div id="members-minor" class="plot"></div>` : '<div class="member-empty">所选日期暂无可归属记录</div>';
  const records = days.length ? `<h3>每日记录</h3>
    <div class="daygrid line muted"><span>日期</span><span>总 Token</span><span>净 Token</span></div>
    ${[...days].reverse().map(d => `<div class="daygrid line"><span>${d[0]}</span><b>${fmt(d[1])}</b><span>${fmt(d[2])}</span></div>`).join("")}` : "";
  return `<div class="idhead">${team ? avatar(row) : modelIcon}
    <div><h2>${esc(name)}</h2><span class="flex muted">${team ? roleBadge(row.role) + " · " + esc(team.name) : esc(view.name)}</span></div>
    </div><div class="between"><span class="datespan">${range.span}</span>
      <span class="muted mini">${team ? "占本团队" : "占所选范围"} ${share(v[unit], (team || view).v[unit])}</span>
    </div>${summary}${distribution}${records}`;
}

function explain({ selected, unassigned, unit }) {
  const rows = selected.map(t => {
    const n = t.unassigned.length ? t.gap[unit] : t.days.length ? 0 : null;
    const stamp = Date.parse(t.asOf);
    const updated = Number.isFinite(stamp) ? new Date(stamp).toLocaleString("sv-SE", {
      timeZone: "Asia/Shanghai",
    }).slice(0, 16) : "";
    const status = t.status || (t.days.length ? "已读取" : "区间内无记录");
    return `<div class="line between"><span class="flex">${dot(t)}${esc(t.name)}${updated ? `<small>日报截至 ${esc(updated)}</small>` : ""}</span>
      <span>${status} · 未归属 ${fmt(n)}</span></div>`;
  });
  return `<h3>数据范围</h3><p>成员来自本机团队登记表，用量来自已生成的工作台日报。日期按北京时间计算，聊天链接由 Codex 桌面端打开。</p>
    <h3>为什么成员小计可能更低？</h3><p>当前范围有 <b>${fmt(unassigned)}</b> ${fields[unit]} 无法可靠归属到成员，保留在团队总量和模型统计中。未知值显示为“—”。已退出成员保留可归属的历史用量。</p>
    ${rows.join("")}
    <h3>如何计算？</h3><p>总 Token = 输入 + 输出，净 Token = 非缓存输入 + 输出。缓存输入已包含在总量中，净用量不能直接换算成费用。</p>
    <h3>覆盖与筛选</h3><p>部分覆盖表示日报有已知缺口。趋势图空白处代表没有观测记录。成员小图按所选日期最多分为 28 段，各自按峰值缩放。</p>
    <p>日期和团队联动明细与趋势，团队分布对比当前已读取的团队。角色和搜索只影响下方列表。模型按日报的模型名汇总，无法推断单个成员使用了哪个模型。</p>`;
}

function download(view, doc) {
  const href = URL.createObjectURL(new Blob([membersCsv(view)], { type: "text/csv;charset=utf-8" }));
  const a = doc.createElement("a");
  a.href = href;
  a.download = (view.people ? "成员" : "模型") + "用量_" + view.range.from + "_" + view.range.to + ".csv";
  a.click();
  setTimeout(() => URL.revokeObjectURL(href), 2000);
}

function createPanel(container, opts) {
  const doc = container.ownerDocument;
  const root = doc.createElement("div");
  root.className = "members-pane";
  root.innerHTML = template;
  container.replaceChildren(root);
  const $ = id => root.querySelector("#members-" + id);
  const all = selector => root.querySelectorAll(selector);
  for (const span of all("[data-i]")) span.innerHTML = icon(span.dataset.i);
  const dialog = $("detail"), chart = $("chart"), usage = $("usage");
  let data, view, selectTeam, drawer, observer;
  const palette = () => opts.teamId ? view.selected[0]?.palette ?? 0 : 0;

  function showDetail(row) {
    drawer = row;
    const top = dialog.open ? dialog.scrollTop : 0;
    $("dTitle").textContent = row.team ? "成员用量" : "模型用量";
    $("content").innerHTML = detail(row, view);
    if (!dialog.open) dialog.showModal();
    if (row.days.length) draw($("minor"), row.days, view, row.team?.palette ?? 0);
    dialog.scrollTop = top;
  }

  function renderList() {
    const { rows, people, members, models, unit, selected, subtotal } = view;
    const filtered = !!(opts.query || opts.role || opts.teamId);
    const known = selected.some(t => t.known);
    const hasReports = selected.some(t => t.known && t.status !== "日报不可用");
    $("nMember").textContent = known ? members.length : "—";
    $("nModel").textContent = hasReports ? models.length : "—";
    $("roleWrap").hidden = !people;
    $("query").placeholder = people ? "搜索成员或团队" : "搜索模型";
    $("query").setAttribute("aria-label", $("query").placeholder);
    if ($("query").value !== opts.query) $("query").value = opts.query;
    $("role").value = opts.role;
    $("resetFilters").hidden = !filtered;
    for (const b of all("[data-mode]")) b.setAttribute("aria-pressed", b.dataset.mode === opts.mode);
    usage.className = people ? "people" : "models";
    usage.setAttribute("aria-label", people ? "成员明细" : "模型用量");
    usage.innerHTML = header(people, opts) + "<tbody>" + renderMemberRows(view) + "</tbody>";
    $("empty").hidden = rows.length > 0;
    $("reason").textContent = !known ? "暂无可用的成员数据" : opts.query || opts.role ? "没有符合条件的记录"
      : people ? "所选范围暂无成员" : !hasReports ? "日报不可用" : "所选日期暂无模型记录";
    $("emptyClear").hidden = !filtered;
    $("export").disabled = !rows.length;
    $("foot").innerHTML = !known || (!people && !hasReports) ? "数量未知" : `共 ${rows.length} ${people ? "名成员" : "个模型"} ·
      ${rows.filter(row => row.days.length).length} 条有用量记录 &nbsp; &nbsp; ${fields[unit]} 小计 &nbsp; <b>${fmt(subtotal)}</b>`;
    $("source").textContent = people ? "成员小计仅含可归属记录，空值显示为 —" : "模型统计包含未归属成员的用量";
  }

  function drawMain() {
    const empty = view.selected.some(t => t.known) ? undefined : "暂无可用的团队用量数据";
    draw(chart, view.days, view, palette(), empty);
  }

  function renderOverview() {
    const { teams, selected, unit, range, v, unassigned } = view;
    const sharedHead = doc.getElementById("page-head");
    $("title").hidden = $("teamPicker").hidden = !!sharedHead && !sharedHead.hidden;
    $("counts").innerHTML = counts(teams);
    $("scopeTitle").textContent = view.name;
    $("clearTeam").hidden = !opts.teamId;
    $("partial").hidden = !selected.some(t => t.known && t.status);
    $("read-note").textContent = teams.some(t => !t.known)
      ? "有团队尚未加载或读取失败，人数、用量和占比仅统计已读取的团队。" : "";
    $("kind").textContent = "每日" + fields[unit];
    root.querySelector(".chartlabel").className = "chartlabel palette-" + palette();
    $("stats").innerHTML = [[fields[unit], v[unit]], [fields[3-unit], v[3-unit]], ["未归属成员", unassigned]]
      .map(([key,n],i) => `<div><label>${key}${i === 2 ? '<button class="muted" data-open="about" aria-label="查看未归属口径">' + icon("info") + '</button>' : ""}</label>
        <div class="num">${fmt(n)}</div></div>`).join("");
    $("rank").innerHTML = ranking(view, opts.teamId);
    $("team").innerHTML = '<option value="">全部团队</option>' + teams.map(t =>
      `<option value="${esc(t.id)}">${esc(t.name)}</option>`).join("");
    $("team").value = opts.teamId;
    $("range").textContent = range.span;
    for (const b of all("[data-days]")) b.setAttribute("aria-pressed", +b.dataset.days === opts.preset);
    for (const b of all("[data-unit]")) b.setAttribute("aria-pressed", +b.dataset.unit === unit);
    drawMain();
    if ($("about").open) $("explain").innerHTML = explain(view);
  }

  function render(listOnly = false) {
    const focus = doc.activeElement;
    const row = focus?.closest?.("[data-row]");
    const previous = row && view?.rows[row.dataset.row]?.key;
    if (!listOnly) {
      view = buildMembersView(data, opts);
      renderOverview();
    } else {
      view.people = opts.mode === "members";
      view.rows = sortedRows(view.people ? view.members : view.models, opts);
      view.subtotal = totals(view.rows.map(r => r.v))[view.unit];
    }
    renderList();
    if (dialog.open) {
      const current = view.rows.find(r => r.key === drawer.key);
      if (current) showDetail(current);
      else dialog.close();
    }
    if (!focus || focus.isConnected) return;
    const index = view.rows.findIndex(r => r.key === previous);
    const active = focus.dataset;
    const replacement = index >= 0 ? usage.querySelector(`[data-row="${index}"] .${focus.classList.contains("chat") ? "chat" : "name"}`)
      : active?.sort ? [...all("[data-sort]")].find(b => b.dataset.sort === active.sort)
      : active?.rosterTeam ? [...all(".rank-team")].find(b => b.dataset.rosterTeam === active.rosterTeam)
      : active?.copy != null ? root.querySelector("[data-copy]") : null;
    replacement?.focus({ preventScroll: true });
  }

  function chooseTeam(teamId) {
    opts.role = opts.query = "";
    opts.teamId = teamId;
    if (selectTeam) selectTeam(teamId);
    else render();
  }

  function open(id) {
    if (id === "about") $("explain").innerHTML = explain(view);
    if (id === "date") {
      const { first, today, from, to } = view.range;
      $("from").value = from;
      $("to").value = to;
      for (const el of [$("from"), $("to")]) {
        el.min = first < from ? first : from;
        el.max = today;
      }
      $("dateMsg").textContent = "最早 " + $("from").min;
    }
    $(id).showModal();
  }

  async function copy(button) {
    try {
      await doc.defaultView.navigator.clipboard.writeText(drawer.thread);
      button.textContent = "已复制";
    } catch {
      const selection = doc.getSelection();
      const range = doc.createRange();
      range.selectNodeContents(root.querySelector(".mono"));
      selection.removeAllRanges();
      selection.addRange(range);
      button.textContent = "已选中，按 Ctrl+C";
    }
  }

  root.addEventListener("click", e => {
    const trigger = e.target.closest("button,a,[data-row]");
    if (!trigger || trigger.tagName === "A") return;
    const d = trigger.dataset;
    if ("close" in d) return trigger.closest("dialog").close();
    if ("copy" in d) return void copy(trigger);
    if (d.open) return open(d.open);
    if (d.days) {
      Object.assign(opts, { preset: +d.days, from: null, to: null });
      return render();
    }
    if (d.unit) {
      Object.assign(opts, { unit: +d.unit, sort: "u" + d.unit, sign: -1 });
      return render();
    }
    if (d.rosterTeam != null) {
      const id = view.teams[d.rosterTeam].id;
      return chooseTeam(id === opts.teamId && trigger.classList.contains("rank-team") ? "" : id);
    }
    if (d.mode) {
      Object.assign(opts, { mode: d.mode, query: "", role: "", sort: "u" + opts.unit, sign: -1 });
      return render(true);
    }
    if (d.sort) {
      opts.sign = opts.sort === d.sort ? -opts.sign : ["name","team","role"].includes(d.sort) ? 1 : -1;
      opts.sort = d.sort;
      return render(true);
    }
    const row = trigger.closest("[data-row]");
    if (row) showDetail(view.rows[row.dataset.row]);
  });
  for (const modal of all("dialog")) modal.addEventListener("click", e => {
    if (e.target !== modal) return;
    const r = modal.getBoundingClientRect();
    if (e.clientX < r.left || e.clientX > r.right || e.clientY < r.top || e.clientY > r.bottom) modal.close();
  });
  dialog.addEventListener("close", () => { drawer = null; });
  $("query").oninput = e => { opts.query = e.target.value; render(true); };
  $("role").onchange = e => { opts.role = e.target.value; render(true); };
  $("team").onchange = e => chooseTeam(e.target.value);
  $("clearTeam").onclick = $("emptyClear").onclick = $("resetFilters").onclick = () => chooseTeam("");
  $("backTop").onclick = () => doc.defaultView.scrollTo(0, 0);
  $("export").onclick = () => download(view, doc);
  $("dates").onsubmit = e => {
    e.preventDefault();
    const from = $("from").value, to = $("to").value;
    if (!isDate(from) || !isDate(to) || from > to) {
      $("dateMsg").textContent = "请检查起止日期";
      return;
    }
    Object.assign(opts, { from, to, preset: -1 });
    $("date").close();
    render();
  };

  function unmount() { observer?.disconnect(); }
  return {
    root,
    update(next) {
      data = next.data;
      selectTeam = next.selectTeam;
      opts.teamId = next.scope?.teamId || "";
      render();
      if (!observer && doc.defaultView.ResizeObserver) {
        observer = new doc.defaultView.ResizeObserver(() => {
          drawMain();
          if (dialog.open && drawer?.days.length) draw($("minor"), drawer.days, view, drawer.team?.palette ?? 0);
        });
      }
      observer?.observe(chart);
      return unmount;
    },
  };
}

// The host re-renders on each incoming team projection. Keep controls and the
// active dialog in place, and keep filters if a loading placeholder replaces us.
const panels = new WeakMap();
const filters = new WeakMap();

export function mountMembers(container, options) {
  let panel = panels.get(container.firstElementChild);
  if (!panel) {
    const opts = filters.get(container) ?? { preset: 0, unit: 1, mode: "members", query: "", role: "", sort: "u1", sign: -1 };
    filters.set(container, opts);
    panel = createPanel(container, opts);
    panels.set(panel.root, panel);
  }
  return panel.update(options);
}
