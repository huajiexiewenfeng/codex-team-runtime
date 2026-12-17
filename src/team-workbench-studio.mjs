// Shared graphics use SVG presentation attributes so the workbench can keep style-src 'self'.
const paths = {
  overview: 'M3 3h7v8H3zM14 3h7v5h-7zM3 15h7v6H3zM14 12h7v9h-7z',
  timeline: 'M4 5h3v3H4zM4 16h3v3H4zM5.5 8v8M12 6h8M12 17h5',
  tokens: 'M4 20h16M6 16v-4m6 4V4m6 12V8',
  mcp: 'M3 12h6M9 8v8h4a4 4 0 0 0 0-8H9Zm8 2h4m-4 4h4',
  watchdog: 'M12 2 3 6v6q1 7 9 10 8-3 9-10V6zM8 12l3 3 5-6',
  members: 'M4 21v-2q0-5 6-5t6 5v2M10 3a4 4 0 1 0 .01 8A4 4 0 0 0 10 3M17 4q5 3 0 6m1 4q4 1 3 6',
  release: 'm12 2 9 5v10l-9 5-9-5V7l9-5Zm0 20V12l9-5m-9 5L3 7m4.5-2.5 9 5V13',
  server: 'M3 4h18v6H3zM3 14h18v6H3zM6.7 7H7m-.3 10H7m7-10h3m-3 10h3',
  upgrade: 'm3 7 9-4 9 4-9 4-9-4Zm0 5 9 4 9-4M3 17l9 4 9-4',
  pdc: 'M12 9v4M5 16v-3h14v3M9 3h6v6H9zM2 16h6v5H2zM16 16h6v5h-6z',
  design: 'm4 20 1-7L15 3l6 6-10 10-7 1Zm8-14 6 6m-14 8 6-6M3 4h4M5 2v4',
  link: 'M14 3h7v7M21 3 10 14M9 5H4v15h15v-5',
  target: 'M20 12a8 8 0 1 1-8-8M12 9a3 3 0 1 0 3 3m-3 0 9-9m-1 5h-4V4',
  clock: 'M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0M12 7v5l4 2',
};
export function icon(name) {
  return '<svg class="wb-icon" aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="' + (paths[name] ?? paths.members) + '"/></svg>';
}

export function teamTone(team) {
  const name = [team?.name, team?.id].join(' ');
  if (/设计|design/i.test(name)) return 'design';
  if (/发版|发布|release/i.test(name)) return 'release';
  if (/服务端|server/i.test(name)) return 'server';
  if (/升级|upgrade/i.test(name)) return 'upgrade';
  if (/pdc/i.test(name)) return 'pdc';
  return 'members';
}
export function teamTile(team) {
  const tone = teamTone(team);
  return '<span class="team-tile tone-' + tone + '">' + icon(tone) + '</span>';
}

export function progressLine(value) {
  if (!Number.isFinite(value) || value < 0 || value > 100) return '';
  return '<svg class="measure" aria-hidden="true" viewBox="0 0 100 8" preserveAspectRatio="none"><rect width="100" height="8"/><rect width="' + value + '" height="8"/></svg>';
}

const compact = new Intl.NumberFormat('zh-CN', { notation: 'compact', maximumFractionDigits: 1 });
const format = new Intl.NumberFormat('zh-CN');
// Project dated observations onto calendar days. Unobserved days stay blank.
// For long periods, group neighboring dates rather than dropping early samples.
export function calendarSeries(observations) {
  const days = new Map();
  for (const [day, value] of observations) {
    if (!/^\d{4}-\d{2}-\d{2}$/.test(day)) continue;
    const time = Date.parse(day);
    if (!Number.isFinite(time) || new Date(time).toISOString().slice(0,10) !== day) continue;
    const existing = days.get(time) ?? null;
    days.set(time, Number.isFinite(value) && value >= 0 ? (existing ?? 0) + value : existing);
  }
  if (!days.size) return [];
  const dates = [...days.keys()].sort((a,b) => a-b);
  const first = dates[0], last = dates.at(-1);
  const span = 86400000 * Math.ceil(((last-first)/86400000+1)/120);
  const iso = time => new Date(time).toISOString().slice(0,10);
  const bins = Array.from({ length: Math.floor((last-first)/span)+1 }, (_, i) => ({
    from: iso(first + i*span), to: iso(Math.min(first + (i+1)*span - 86400000, last)), value: null,
  }));
  for (const [time, value] of days) {
    const bin = bins[Math.floor((time-first)/span)];
    if (value !== null) bin.value = (bin.value ?? 0) + value;
  }
  return bins;
}

// Only derived ISO dates and formatted numbers enter this graphic.
export function trendPlot(observations) {
  const bins = calendarSeries(observations);
  if (!bins.some(bin => bin.value !== null)) return '<div class="empty plot-empty">暂无可绘制的日期记录</div>';
  const peak = Math.max(1,...bins.map(bin => bin.value ?? 0));
  const unit = 10 ** Math.floor(Math.log10(peak/3));
  const step = Math.max(1, Math.ceil(peak/3/unit)*unit);
  const width = 550/bins.length;
  const bar = Math.min(32,width*.75);
  const spacing = Math.max(1,Math.ceil(bins.length/7));
  const grid = Array.from({length:4},(_,i) => {
    const y=141-43*i;
    return '<line x1="53" x2="603" y1="'+y+'" y2="'+y+'"/><text x="45" y="'+(y+4)+'" text-anchor="end">'+compact.format(step*i)+'</text>';
  }).join('');
  const draw = bins.map(({from,to,value},index) => {
    const x=53+width*(index+.5), height=value===null?0:129*value/(3*step);
    const range=from===to?from:from+' 至 '+to;
    const title=range+' · '+(value===null?'未观测':format.format(value));
    const last = index === bins.length-1;
    const tick=last || index===0 || (index%spacing===0 && bins.length-index>spacing);
    return '<g><title>'+title+'</title><rect class="hit" x="'+(x-width/2)+'" y="8" width="'+width+'" height="137"/>'+
      (height>0?'<rect class="column" x="'+(x-bar/2)+'" y="'+(141-height)+'" rx="'+Math.min(3,bar/2)+'" width="'+bar+'" height="'+height+'"/>':
        value===0?'<circle cx="'+x+'" cy="141" r="2"/>':'')+
      (tick?'<text x="'+Math.max(69,Math.min(587,x))+'" text-anchor="middle" y="165">'+(last?to:from).slice(5).replace('-','/')+'</text>':'')+'</g>';
  }).join('');
  return '<svg class="trend-plot" role="img" aria-label="按日期汇总的观测值，空白表示未观测，圆点表示零" viewBox="0 0 610 173">'+grid+draw+'</svg>'+
    (bins[0].from!==bins[0].to?'<small class="note">已按相邻日期合计，可悬停查看区间。</small>':'');
}
