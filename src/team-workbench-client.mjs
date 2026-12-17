import { icon, teamTile, teamTone, progressLine, trendPlot } from "./team-workbench-studio.mjs";

const VIEWS = {
  overview: "工作概览",
  members: "团队与成员",
  timeline: "任务时间线",
  tokens: "Token 使用量",
  mcp: "MCP 调用",
  watchdog: "Watchdog 监控",
};
const STATUSES = {
  active: "推进中",
  completed: "已完成",
  paused: "已暂停",
  open: "进行中",
  closed: "已关闭",
  queued: "待执行",
  executing: "执行中",
  submitted: "已提交",
  reviewing: "待验收",
  approved: "已验收",
  blocked: "受阻",
  cancelled: "已取消",
};
export const escapeHtml = (value) =>
  String(value ?? "").replace(
    /[&<>"']/g,
    (c) =>
      ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[
        c
      ],
  );
const esc = escapeHtml;
const array = (value) => (Array.isArray(value) ? value : []);
const timeValue = (value) =>
  Number.isFinite(Date.parse(value)) ? Date.parse(value) : -Infinity;
export const formatTime = (value) =>
  timeValue(value) === -Infinity
    ? "未知时间"
    : new Intl.DateTimeFormat("zh-CN", {
        timeZone: "Asia/Shanghai",
        year: "numeric",
        month: "2-digit",
        day: "2-digit",
        hour: "2-digit",
        minute: "2-digit",
        second: "2-digit",
        hour12: false,
      }).format(new Date(value));
export const managerUrl = (id) =>
  typeof id === "string" && /^[a-zA-Z0-9_-]{1,128}$/.test(id)
    ? "codex://threads/" + encodeURIComponent(id)
    : null;
export function allTasks(data) {
  return array(data?.teams)
    .flatMap((team) =>
      array(team.tasks).map((task) => ({
        ...task,
        teamId: team.id,
        teamName: team.name,
        managerThreadId: team.managerThreadId,
      })),
    )
    .sort(
      (a, b) =>
        timeValue(b.updatedAt) - timeValue(a.updatedAt) ||
        String(a.id).localeCompare(String(b.id)),
    );
}
export function scopedTasks(data, scope) {
  return allTasks(data).filter(
    (t) =>
      (!scope.teamId || t.teamId === scope.teamId) &&
      (!scope.taskId || t.id === scope.taskId),
  );
}
export function paginate(rows, page = 1, size = 15) {
  const pages = Math.max(1, Math.ceil(rows.length / size));
  const current = Math.min(pages, Math.max(1, page));
  return {
    rows: rows.slice((current - 1) * size, current * size),
    page: current,
    pages,
    total: rows.length,
  };
}
export function decisionTasks(tasks) {
  return tasks.filter((t) => {
    const d = t.userDecision ?? t.blocker;
    if (d?.needsUser === true) return true;
    return (
      d &&
      typeof d === "object" &&
      (d.requiresUserDecision === true || d.requiresUserAction === true) &&
      (d.confirmed === true || d.evidence || d.sourceEventId)
    );
  });
}
export function timelineRows(tasks) {
  return tasks
    .flatMap((task) =>
      array(Array.isArray(task.timeline) ? task.timeline : task.events).map(
        (event) => ({
          ...event,
          taskId: task.id,
          taskTitle: task.title,
          teamId: task.teamId,
          teamName: task.teamName,
        }),
      ),
    )
    .sort(
      (a, b) =>
        timeValue(b.at) - timeValue(a.at) ||
        String(a.type).localeCompare(String(b.type)),
    );
}
export const localDate = (value) =>
  timeValue(value) === -Infinity
    ? null
    : new Intl.DateTimeFormat("en-CA", {
        timeZone: "Asia/Shanghai",
        year: "numeric",
        month: "2-digit",
        day: "2-digit",
      }).format(new Date(value));
const numeric = (value) =>
  typeof value === "number" && Number.isFinite(value) && value >= 0
    ? value
    : value && typeof value === "object"
      ? numeric(value.known)
      : null;
export function metricRows(data, kind) {
  return array(data?.teams).flatMap((team) => {
    const metrics = team.metrics ?? {},
      source = metrics[kind];
    const rows = array(
      source?.rows ??
        source?.records ??
        (Array.isArray(source) ? source : null),
    );
    if (rows.length)
      return rows.map((row) => ({
        ...row,
        teamId: team.id,
        teamName: team.name,
        role: row.role || "Unknown",
        taskId: row.taskId || null,
      }));
    if (kind === "mcp" && Array.isArray(source?.calls))
      return source.calls.map((row) => ({
        ...row,
        teamId: team.id,
        teamName: team.name,
        role: row.role || "Unknown",
        taskId: row.taskId || null,
        date: localDate(row.at),
        calls: 1,
        errors: ["error", "unexpected_error"].includes(row.result)
          ? 1
          : ["success", "matched", "inactive", "unmatched"].includes(row.result)
            ? 0
            : null,
      }));
    const daily = metrics.daily ?? metrics.report?.daily ?? metrics;
    if (kind === "tokens")
      return array(daily?.days).flatMap((day) =>
        array(day.byRole).map((group) => ({
          teamId: team.id,
          teamName: team.name,
          date: day.date,
          role: group.role || "Unknown",
          taskId: null,
          ...group.metrics,
          coverage: day.coverage,
        })),
      );
    return [];
  });
}
export function filterMetricRows(rows, scope) {
  return rows.filter(
    (row) =>
      (!scope.teamId || row.teamId === scope.teamId) &&
      (!scope.taskId || row.taskId === scope.taskId) &&
      (!scope.role || row.role === scope.role) &&
      (!scope.date ||
        (row.date ?? localDate(row.at ?? row.startedAt)) === scope.date) &&
      (!scope.from ||
        (row.date ?? localDate(row.at ?? row.startedAt)) >= scope.from) &&
      (!scope.to ||
        (row.date ?? localDate(row.at ?? row.startedAt)) <= scope.to),
  );
}
export function metricSummary(rows, field) {
  const values = rows.map((row) => numeric(row[field]));
  const known = values.filter((v) => v !== null);
  return {
    known: known.length ? known.reduce((a, b) => a + b, 0) : null,
    missing: values.length - known.length,
    records: known.length,
  };
}
const number = (value) =>
  numeric(value) === null
    ? "未知"
    : new Intl.NumberFormat("zh-CN").format(numeric(value));
const empty = (text) => '<div class="empty">' + esc(text) + "</div>";
const button = (text, attrs = "") =>
  '<button type="button" ' + attrs + ">" + esc(text) + "</button>";
const teamLink = (id, name) =>
  button(name || id, 'class="textlink team-text tone-' + teamTone({id,name}) + '" data-team="' + esc(id) + '"');
const taskLink = (team, id, title) =>
  button(
    title || id,
    'class="textlink" data-task="' +
      esc(id) +
      '" data-task-team="' +
      esc(team) +
      '"',
  );
const managerLink = (id) =>
  managerUrl(id)
    ? '<a class="primary" href="' + esc(managerUrl(id)) + '">打开 Manager ↗</a>'
    : '<span class="note">Manager 会话未提供</span>';
const table = (heads, rows) =>
  '<div class="table-wrap"><table><thead><tr>' +
  heads.map((h) => "<th>" + esc(h) + "</th>").join("") +
  "</tr></thead><tbody>" +
  rows
    .map((r) => "<tr>" + r.map((v) => "<td>" + v + "</td>").join("") + "</tr>")
    .join("") +
  "</tbody></table></div>";
const eventLabels = new Map(Object.entries({
  enqueue:"入队", startTask:"开始执行", start:"开始执行", dispatch:"派发", submit:"提交",
  review:"审查", approve:"验收通过", reject:"驳回", rework:"返工", cancel:"取消",
  block:"受阻", unblock:"解除阻塞", resume:"恢复", deliveryCheck:"送达检查",
  pause:"暂停", progress:"进度更新", release:"释放", assign:"分配",
}));
function eventName(type) {
  return '<span class="event-name" title="' + esc(type) + '">' +
    esc(eventLabels.get(type) ?? type ?? "未知节点") + '</span>';
}
export function renderDetail(task) {
  if (!task) return empty("选择任务查看详情");
  const events = timelineRows([task]);
  return (
    '<div class="detail"><div class="detail-banner"><p class="detail-top">任务详情 · ' +
    esc(task.teamName) +
    "</p><h3>" +
    esc(task.title) +
    '</h3><span class="badge">' +
    esc(STATUSES[task.status] || task.status || "未知状态") +
    '</span></div><div class="detail-inner"><p class="note">最近更新 ' +
    esc(formatTime(task.updatedAt)) +
    "</p>" +
    managerLink(task.managerThreadId) +
    '<div class="detail-links">' +
    button(
      "同队 Token 指标",
      'data-metric="tokens" data-team="' + esc(task.teamId) + '"',
    ) +
    button(
      "同队 MCP 指标",
      'data-metric="mcp" data-team="' + esc(task.teamId) + '"',
    ) +
    button(
      "任务时间线",
      'data-timeline-task="' +
        esc(task.id) +
        '" data-team="' +
        esc(task.teamId) +
        '"',
    ) +
    button(
      "任务 Watchdog",
      'data-watch-task="' +
        esc(task.id) +
        '" data-team="' +
        esc(task.teamId) +
        '"',
    ) +
    "</div><h4>最近事件</h4>" +
    events
      .slice(0, 12)
      .map(
        (e) =>
          '<div class="event"><span>' +
          eventName(e.type || e.title || "事件") +
          "</span><time>" +
          esc(formatTime(e.at)) +
          "</time></div>",
      )
      .join("") +
    (events.length ? "" : empty("未提供事件记录")) +
    (task.blocker
      ? "<h4>阻塞记录</h4><p>" +
        esc(
          typeof task.blocker === "string"
            ? task.blocker
            : (task.blocker.summary ??
                task.blocker.reason ??
                "记录存在；尚未证实需要用户决定"),
        ) +
        "</p>"
      : "") +
    "</div></div>"
  );
}
export function renderExecutionDetails(data, scope, state) {
  const tasks = scopedTasks(data, scope),
    decisions = decisionTasks(tasks),
    page = paginate(tasks, state.page),
    selected =
      tasks.find(
        (t) => t.id === state.selectedTask && t.teamId === state.selectedTeam,
      ) ?? page.rows[0];
  return (
    '<div class="decision"><h2>' +
    (decisions.length
      ? decisions.length + " 项已证实需要用户决定"
      : "当前没有已证实需要用户决定的事项") +
    '</h2><p class="note">提交、待验收和普通阻塞不自动视为需要用户批准。</p>' +
    decisions
      .map((t) => "<p>" + taskLink(t.teamId, t.id, t.title) + "</p>")
      .join("") +
    '</div><div class="heading"><h2>任务看板</h2><span class="note">' +
    tasks.length +
    ' 项 · 按最近更新时间排序</span></div><div class="workspace"><div class="card">' +
    (page.rows.length
      ? table(
          ["任务", "团队", "台账状态", "更新"],
          page.rows.map((t) => [
            taskLink(t.teamId, t.id, t.title),
            teamLink(t.teamId, t.teamName),
            '<span class="badge">' +
              esc(STATUSES[t.status] || t.status || "未知") +
              "</span>",
            esc(formatTime(t.updatedAt)),
          ]),
        )
      : empty("当前范围没有任务记录")) +
    pager(page) +
    '</div><section class="card">' +
    renderDetail(selected) +
    "</section></div>"
  );
}
function pager(page, attribute = "page") {
  return (
    '<div class="pages"><span>' +
    page.total +
    " 条 · " +
    page.page +
    " / " +
    page.pages +
    " 页</span><div>" +
    button(
      "上一页",
      "data-" +
        attribute +
        '="' +
        (page.page - 1) +
        '" ' +
        (page.page === 1 ? "disabled" : ""),
    ) +
    button(
      "下一页",
      "data-" +
        attribute +
        '="' +
        (page.page + 1) +
        '" ' +
        (page.page === page.pages ? "disabled" : ""),
    ) +
    "</div></div>"
  );
}

function availabilityNotice(teams) {
  const total = teams.length;
  if (total === 0) return "尚未配置团队。";
  const available = teams.filter((team) => team.available === true).length;
  const timeouts = teams.filter(
    (team) =>
      team.available !== true && team.sources?.state?.reason === "timeout",
  ).length;
  const summary =
    available === 0
      ? "全部 " + total + " 个团队数据不可用；当前无法确认团队进展。"
      : available === total
        ? "已读取快照 · " + available + "/" + total + " 个团队可用。"
        : available +
          "/" +
          total +
          " 个团队可用；" +
          (total - available) +
          " 个团队数据不可用。";
  return (
    summary + (timeouts ? " 登记读取超时（" + timeouts + " 个团队）。" : "")
  );
}

function bindNoticePresentation(doc) {
  const notice = doc.getElementById("notice");
  const toolbar = doc.getElementById("toolbar");
  const update = () => {
    const text = String(notice?.textContent ?? "");
    const tone =
      /不可用|超时|失败|未授权|未确认|无法确认|没有可用|尚未配置|格式无效|未提供|保留上次/.test(
        text,
      )
        ? "warning"
        : "normal";
    notice?.setAttribute("data-tone", tone);
    notice?.setAttribute("title", text);
    toolbar?.setAttribute("data-notice-tone", tone);
  };
  update();
  const Observer = doc.defaultView?.MutationObserver;
  const observer = Observer && notice ? new Observer(update) : null;
  observer?.observe(notice, {
    childList: true,
    characterData: true,
    subtree: true,
  });
  return { update, destroy: () => observer?.disconnect() };
}

export function createWorkbench({
  document: doc,
  location,
  fetch: fetcher,
  autoRefresh = true,
}) {
  let dateInitialized = false;
  const state = {
    view: "overview",
    executionDetails: false,
    overviewSelection: "",
    dateMode: "all",
    from: "",
    to: "",
    teamId: "",
    taskId: "",
    role: "",
    date: "",
    page: 1,
    spanPage: 1,
    selectedTask: "",
    selectedTeam: "",
    data: { teams: [] },
    watchdog: null,
  };
  const token =
    new URLSearchParams(location.hash.replace(/^#/, "")).get("token") || "";
  const urlScope = new URLSearchParams(location.hash.replace(/^#/, ""));
  if (["all", "common", "day"].includes(urlScope.get("dateMode"))) state.dateMode = urlScope.get("dateMode");
  if (state.dateMode === "day" && /^\d{4}-\d{2}-\d{2}$/.test(urlScope.get("date") ?? "")) state.date = urlScope.get("date");
  else if (state.dateMode === "day") state.dateMode = "all";
  state.teamId = urlScope.get("team") ?? "";
  let refreshVersion = 0,
    watchVersion = 0,
    refreshing = false,
    paused = false;
  const el = (id) => doc.getElementById(id);
  const noticePresentation = bindNoticePresentation(doc);
  const headers = () => (token ? { Authorization: "Bearer " + token } : {});
  async function read(url, observeResponse) {
    const response = await fetcher(url, {
      headers: headers(),
      cache: "no-store",
      credentials: "omit",
    });
    if (!response.ok) {
      const error = new Error(
        response.status === 401 || response.status === 403
          ? "访问未授权，请使用带有有效 token 的入口链接。"
          : "读取失败（HTTP " + response.status + "）",
      );
      error.status = response.status;
      if (response.status === 404) {
        let reason;
        try { reason = await response.json?.(); } catch { /* An old host may return an empty 404. */ }
        error.unsupportedRoute = !reason?.error || reason.error === 'not_found';
      }
      throw error;
    }
    observeResponse?.(response);
    return response.json();
  }
  let renderedScope = '', membersModule, loadingMembers, unmountMembers;
  function membersView() {
    const content = el("content");
    if (doc.head && !doc.querySelector('link[href$="team-workbench-members.css"]')) {
      const link = doc.createElement("link");
      link.rel = "stylesheet";
      link.href = "./team-workbench-members.css";
      doc.head.append(link);
    }
    if (membersModule) {
      if (typeof membersModule.mountMembers !== "function") {
        content.innerHTML = empty("成员视图版本不匹配，请重新加载工作台。");
        return;
      }
      unmountMembers = membersModule.mountMembers(content, {
        data: { ...state.data, teams: state.data.teams.map(team => ({
          ...team, sources: { ...team.sources, metrics: team.sources?.roster ?? team.sources?.metrics },
        })) }, scope: state, selectTeam(teamId) {
          state.teamId = teamId || "";
          state.taskId = "";
          changed();
        },
      });
      return;
    }
    content.innerHTML = empty("正在加载团队与成员…");
    loadingMembers ??= import("./team-workbench-members.mjs").then(module => {
      membersModule = module;
      if (state.view === "members") render();
    }, () => {
      loadingMembers = null;
      if (state.view === "members") content.innerHTML = empty("成员视图加载失败，请刷新重试。");
    });
  }
  function render() {
    const scopeKey = JSON.stringify([state.view, state.teamId, state.executionDetails]);
    const previousList = scopeKey === renderedScope ? doc.querySelector?.('.team-goals') : null;
    const listTop = previousList?.scrollTop;
    renderedScope = scopeKey;
    const active = doc.activeElement;
    const focusData = active?.dataset ? Object.entries(active.dataset) : [];
    const focusFold =
      active?.tagName === "SUMMARY"
        ? active.parentElement?.dataset.foldKey
        : null;
    const foldStates = new Map(
      Array.from(doc.querySelectorAll?.("details[data-fold-key]") ?? []).map(
        (node) => [node.dataset.foldKey, node.open],
      ),
    );
    el("views").innerHTML = Object.entries(VIEWS)
      .map(
        ([id, label]) =>
          '<button type="button" data-view="' +
          id +
          '" aria-current="' +
          (id === state.view ? "page" : "false") +
          '">' + icon(id) + '<span>' +
          esc(label) +
          "</span></button>",
      )
      .join("");
    el("teams").innerHTML =
      button(
        "全部团队",
        'class="team ' + (!state.teamId ? "active" : "") + '" data-team=""',
      ) +
      array(state.data.teams)
        .map(
          (t) =>
            '<div class="team-row tone-' + teamTone(t) + '">' +
            button(
              t.name || t.id,
              'class="team ' +
                (state.teamId === t.id ? "active" : "") +
                '" data-team="' +
                esc(t.id) +
                '"',
            ) +
            (!loadingWithoutSnapshot(t) && managerUrl(t.managerThreadId)
              ? '<a class="shortcut" aria-label="打开 ' +
                esc(t.name || t.id) +
                ' Manager" href="' +
                esc(managerUrl(t.managerThreadId)) +
                '">' + icon("link") + '</a>'
              : "") +
            "</div>",
        )
        .join("");
    if (el("page-title")) el("page-title").textContent = VIEWS[state.view];
    if (el("page-head")) el("page-head").hidden = state.view === "members";
    el("main")?.setAttribute("data-view",state.view);
    const showExecution = state.view !== "members" && (state.view !== "overview" || state.executionDetails);
    el("filters").hidden = !showExecution;
    el("task-label") && (el("task-label").hidden = !showExecution);
    const tasks = showExecution
      ? scopedTasks(state.data, { teamId: state.teamId })
      : [];
    el("task").innerHTML =
      '<option value="">全部任务</option>' +
      tasks
        .map(
          (t) =>
            '<option value="' +
            esc(JSON.stringify([t.teamId, t.id])) +
            '">' +
            esc(t.title || t.id) +
            "</option>",
        )
        .join("");
    el("task").value = state.taskId
      ? JSON.stringify([state.teamId, state.taskId])
      : "";
    el("role-label").hidden = !["tokens", "mcp"].includes(state.view);
    el("date-label").hidden = !["tokens", "mcp"].includes(state.view);
    el("role").value = state.role;
    el("date").value = state.date;
    el("common-range")?.classList?.toggle("active", state.dateMode === "common");
    el("all-dates")?.classList.toggle("active", state.dateMode === "all");
    el("stamp").textContent = "工作台快照 " + formatTime(state.data.asOf);
    noticePresentation.update();
    const filters = el("filters");
    if (filters.closest?.(".wd-filter-slot")) el("content").before(filters);
    if (typeof unmountMembers === "function") unmountMembers();
    unmountMembers = null;
    // Late teams update the mounted panel without destroying its filters or the active dialog.
    if (state.view === "members" && (!state.detailsPending ||
        state.data.teams.some(team => team.loadedViews?.includes("members")))) membersView();
    else el("content").innerHTML =
      state.detailsPending && state.view !== "watchdog" && (state.view !== "overview" || state.executionDetails)
        ? empty("正在验证并读取所选详细数据，尚未返回的数据数量未知…")
        : state.view === "overview"
        ? renderOverview(state.data, state, state, (selection) => {
            state.overviewSelection = JSON.stringify(selection);
          })
        : state.view === "timeline"
          ? renderTimeline(state.data, state, state)
          : state.view === "watchdog"
            ? renderWatchdog(state.watchdog, state, state)
            : renderMetrics(state.data, state, state, state.view);
    const slot = doc.querySelector?.(".wd-filter-slot");
    if (slot) slot.append(filters);
    el("clear").textContent = slot ? "×" : "清除筛选";
    el("clear").setAttribute?.("aria-label",slot?"清除任务筛选":"清除筛选");
    el("clear").hidden = Boolean(slot && !state.taskId);
    for (const node of doc.querySelectorAll?.("details[data-fold-key]") ?? []) {
      if (foldStates.has(node.dataset.foldKey))
        node.open = foldStates.get(node.dataset.foldKey);
    }
    if (listTop > 0) {
      const list = doc.querySelector?.('.team-goals');
      if (list) list.scrollTop = listTop;
    }
    if (active?.isConnected === false && (focusData.length || focusFold)) {
      const replacement = Array.from(
        doc.querySelectorAll?.("button,a,summary") ?? [],
      ).find((node) =>
        focusFold
          ? node.tagName === "SUMMARY" &&
            node.parentElement?.dataset.foldKey === focusFold
          : focusData.every(([key, value]) => node.dataset[key] === value),
      );
      replacement?.focus({ preventScroll: true });
    }
  }
  let progressive = false;
  let shardSupport = null;
  let projectionEpoch = 0;
  let fullFallback = null;
  let detailsVersion = 0;
  const detailRequests = new Map();
  const acceptedRequests = new Map();
  let requestSequence = 0;
  const projectionForView = () => state.view === "members" ? "members" : state.view === "tokens" || state.view === "mcp"
    ? "metrics" : state.view === "timeline" ? "timeline"
      : state.executionDetails ? "tasks" : "overview";
  const loadingTeam = (id) => ({
    id, name:id, available:null, loading:true, refreshing:true, currentVerified:false, managerThreadId:null,
    tasks:[], metrics:null, rounds:{open:[],recentClosed:[]},
    managerReport:{status:"loading",goals:[]},
    sources:{state:{status:"loading"},metrics:{status:"not_loaded"},timeline:{status:"not_loaded"}},
    loadedViews:[],
  });
  function updateCommonRange() {
    if (state.dateMode !== "common") return;
    const range=commonCompletedRange(state.data,state.teamId);
    state.from=range?.from ?? "";
    state.to=range?.to ?? "";
    state.date="";
  }
  function mergeTeam(team, projection, sequence) {
    if (sequence < (acceptedRequests.get(team.id) ?? 0)) return;
    acceptedRequests.set(team.id,sequence);
    const index=state.data.teams.findIndex(t=>t.id===team.id);
    if(index<0)return;
    const prior=state.data.teams[index];
    const same=prior.loadedGeneration===refreshVersion && prior.available===true && team.available===true &&
      prior.sourceVersion===team.sourceVersion && prior.registryRevision===team.registryRevision &&
      prior.managerThreadId===team.managerThreadId;
    const loaded=new Set(same?prior.loadedViews:[]);
    loaded.add(projection);
    if(projection==="timeline")loaded.add("tasks");
    let next={...team,loading:false,refreshing:false,currentVerified:team.available===true,loadedGeneration:refreshVersion,loadedViews:team.available===true?[...loaded]:[]};
    if(same){
      if(projection!=="metrics")next.metrics=prior.metrics;
      if(projection!=="members")next.roster=prior.roster;
      if(["overview","metrics","members"].includes(projection)&&prior.loadedViews.some(v=>["tasks","timeline"].includes(v)))next.tasks=prior.tasks;
      next.sources={...team.sources,
        roster:prior.sources?.roster,
        metrics:projection==="metrics"?team.sources.metrics:prior.sources.metrics,
        timeline:projection==="timeline"?team.sources.timeline:prior.sources.timeline};
    }
    if(projection==="members")next.sources={...next.sources,roster:team.sources?.roster ?? team.sources?.metrics};
    if(next.available!==true)next.managerThreadId=null;
    state.data.teams[index]=next;
    if(projection==="metrics"){dateInitialized=true;updateCommonRange();}
  }
  function loadProjection(teamId, projection, version) {
    const key=JSON.stringify([version,teamId,projection]);
    if(detailRequests.has(key))return detailRequests.get(key);
    const sequence=++requestSequence,epoch=projectionEpoch;
    const query=new URLSearchParams({teamId});
    if(projection!=="overview")query.set("view",projection);
    const url=(projection==="overview"?"/api/workbench/overview?":"/api/workbench/details?")+query;
    const pending=(async()=>{
      try{
        const result=await read(url);
        if(version!==refreshVersion||epoch!==projectionEpoch)return;
        if(!Array.isArray(result.teams)||result.teams.length!==1||result.teams[0].id!==teamId)
          throw new Error("团队投影范围不匹配");
        mergeTeam(result.teams[0],projection,sequence);
        state.data.asOf=result.asOf;
      }catch(error){
        if(version!==refreshVersion||epoch!==projectionEpoch)return;
        if(error.unsupportedRoute)throw error;
        mergeTeam({...loadingTeam(teamId),loading:false,available:false,readError:[401,403].includes(error.status)?"authorization":"unavailable",
          sources:{state:{status:"unavailable"},metrics:{status:"unknown"},timeline:{status:"unknown"}}},projection,sequence);
        showNotice(error.message,"warning");
      }
      if(version===refreshVersion)render();
    })().finally(()=>detailRequests.delete(key));
    detailRequests.set(key,pending);
    return pending;
  }
  async function ensureDetails() {
    if(!progressive||state.view==="watchdog")return;
    const projection=projectionForView();
    if(projection==="overview"){state.detailsPending=false;return;}
    const version=refreshVersion,detailVersion=++detailsVersion;
    const selected=state.data.teams.filter(t=>projection==="members"||!state.teamId||t.id===state.teamId);
    const pending=selected.filter(t=>t.available===true&&(t.loadedGeneration!==version||!t.loadedViews?.includes(projection)));
    const visible=selected.some(t=>t.available===true&&t.loadedViews?.includes(projection));
    state.detailsPending=!visible&&(selected.some(t=>t.loading)||pending.length>0);
    render();
    try {await Promise.all(pending.map(t=>loadProjection(t.id,projection,version)));}
    catch(error){if(error.unsupportedRoute&&version===refreshVersion)await loadFull(version);else throw error;}
    if(version!==refreshVersion||detailVersion!==detailsVersion||projection!==projectionForView())return;
    state.detailsPending=state.data.teams.some(t=>(!state.teamId||t.id===state.teamId)&&t.loading);
    reportNotice();
    render();
  }
  function showNotice(text,tone="normal") {
    el("notice").textContent=text;
    el("notice").setAttribute?.("data-tone",tone);
  }
  function reportNotice() {
    if(!state.data.teams.length){showNotice(availabilityNotice([]),"warning");return;}
    if(state.data.teams.some(t=>t.readError==="authorization")){showNotice("访问未授权，请使用带有效凭证的入口。","warning");return;}
    const failed=state.data.teams.some(t=>t.available===false);
    if (state.data.teams.some(t=>t.loading || t.refreshing)) {
      const ready = state.data.teams.filter(t=>t.currentVerified === true).length;
      showNotice("正在读取 · "+ready+"/"+state.data.teams.length+" 个团队已就绪", failed ? "warning" : "normal");
      return;
    }
    showNotice(failed?availabilityNotice(state.data.teams):"已更新 · "+state.data.teams.length+" 个团队可用",failed?"warning":"normal");
  }
  async function loadFull(version, existing=null) {
    if(fullFallback?.version===version)return fullFallback.promise;
    progressive=false;shardSupport=false;++projectionEpoch;
    const promise=(async()=>{
      const data=existing??await read("/api/workbench");
      if(version!==refreshVersion)return;
      if(!Array.isArray(data.teams))throw new Error("快照格式无效：未提供团队列表");
      state.data={...data,loading:false,refreshing:false,teams:data.teams.map(t=>({...t,loading:false,refreshing:false,currentVerified:t.available===true,loadedGeneration:version,loadedViews:["overview","metrics","tasks","timeline"]}))};
      state.detailsPending=false;
      if(!dateInitialized||state.dateMode==="common"){updateCommonRange();dateInitialized=true;}
      if(state.teamId&&!data.teams.some(t=>t.id===state.teamId)){state.teamId="";state.taskId="";}
      render();
    })();
    fullFallback={version,promise};
    return promise;
  }
  async function watchdog() {
    const version=++watchVersion,generation=refreshVersion;
    state.watchdog=null;
    render();
    try {
      const query=new URLSearchParams();
      if(state.teamId)query.set("teamId",state.teamId);
      if(state.taskId)query.set("taskId",state.taskId);
      const data=await read("/api/workbench/watchdog?"+query);
      if(version!==watchVersion||generation!==refreshVersion||state.view!=="watchdog")return;
      state.watchdog=data;
      render();
    }catch(error){
      if(version!==watchVersion||generation!==refreshVersion||state.view!=="watchdog")return;
      state.watchdog={message:error.message};
      render();
    }
  }
  async function refresh() {
    if(refreshing)return;
    refreshing=true;
    const refreshHadFocus=doc.activeElement===el("refresh");
    const version=++refreshVersion;
    ++watchVersion;++detailsVersion;++projectionEpoch;
    fullFallback=null;acceptedRequests.clear();
    el("refresh").disabled=true;
    const hadVisible=state.data.teams.some(t=>t.available===true);
    showNotice(hadVisible?"正在刷新，显示上次核验内容与时间…":"正在读取团队概览…");
    state.data={...state.data,refreshing:true,teams:state.data.teams.map(t=>({...t,refreshing:true,currentVerified:false}))};
    state.detailsPending=false;
    render();
    try{
      if(shardSupport===false)await loadFull(version);
      else {
        let identity=null;
        try {
          identity = await read('/api/workbench/identity', response => {
            if (response.headers?.get?.('X-Workbench-Projections') === 'per-team-v1') shardSupport = true;
          });
        } catch (error) {
          if (!error.unsupportedRoute) throw error;
        }
        if(version!==refreshVersion)return;
        const ids=identity?.teamIds;
        const supported=identity?.schemaVersion===1&&Array.isArray(ids)&&ids.length>0&&ids.length<=100&&
          ids.every(id=>typeof id==="string"&&/^[a-zA-Z0-9][a-zA-Z0-9_.:-]{0,127}$/.test(id))&&new Set(ids).size===ids.length;
        if (!supported && identity !== null && !Array.isArray(identity?.teams)) throw new Error("团队身份清单格式无效");
        if(!supported)await loadFull(version,Array.isArray(identity?.teams)?identity:null);
        else {
          progressive=true;
          const prior=new Map(state.data.teams.map(t=>[t.id,t]));
          if(state.data.teams.some(t=>!ids.includes(t.id)))state.watchdog=null;
          state.data={...state.data,loading:true,refreshing:true,teams:ids.map(id=>prior.get(id)?.available===true
            ? {...prior.get(id),refreshing:true,currentVerified:false}:loadingTeam(id))};
          if(state.teamId&&!ids.includes(state.teamId)){state.teamId="";state.taskId="";}
          render();
          const projection=projectionForView();
          let completed=0;
          const loadOne=async id=>{
            await loadProjection(id,projection,version);
            if(version!==refreshVersion)return;
            completed++;
            state.data.loading=state.data.teams.some(t=>t.loading);
            state.data.refreshing=state.data.teams.some(t=>t.refreshing);
            if(completed<ids.length)showNotice((state.data.teams.some(t=>t.available===false)?"部分团队读取失败，仍在等待其余团队…":"正在读取团队概览…")+"（返回 "+completed+"/"+ids.length+"）",
              state.data.teams.some(t=>t.available===false)?"warning":"normal");
            else reportNotice();
            render();
          };
          try {
            // identity existed before scoped endpoints. Probe only one shard;
            // exactly a 404 falls back once, never an authorization failure.
            const ordered = state.teamId && ids.includes(state.teamId)
              ? [state.teamId, ...ids.filter(id => id !== state.teamId)] : ids;
            if (shardSupport === true) {
              await Promise.all(ordered.map(loadOne));
            } else {
              await loadOne(ordered[0]);
              shardSupport = true;
              await Promise.all(ordered.slice(1).map(loadOne));
            }
          }catch(error){
            if(!error.unsupportedRoute)throw error;
            await loadFull(version);
          }
          if(version!==refreshVersion)return;
          state.data.loading=false;state.data.refreshing=false;
          if(progressive)await ensureDetails();
        }
      }
      if(version!==refreshVersion)return;
      reportNotice();render();
      if(state.view==="watchdog")await watchdog();
    }catch(error){
      if(version!==refreshVersion)return;
      state.data={...state.data,loading:false,refreshing:false,
        teams:state.data.teams.map(t=>({...loadingTeam(t.id),name:t.name,loading:false,refreshing:false,available:false,currentVerified:false,sources:{state:{status:"unavailable"},metrics:{status:"unknown"},timeline:{status:"unknown"}}}))};
      state.detailsPending=false;state.watchdog=null;render();
      showNotice(error.message+" 当前没有可用的团队快照。","warning");
    }finally{
      refreshing=false;
      if(version===refreshVersion){
        el("refresh").disabled=false;
        if(refreshHadFocus&&(!doc.activeElement||doc.activeElement===doc.body))el("refresh").focus?.({preventScroll:true});
      }
    }
  }
  function changed() {
    const params = new URLSearchParams(location.hash.replace(/^#/, ""));
    params.set("dateMode", state.dateMode);
    if(state.date) params.set("date", state.date); else params.delete("date");
    if(state.teamId) params.set("team", state.teamId); else params.delete("team");
    location.hash = "#" + params;
    if(state.dateMode==="common")updateCommonRange();
    state.page=1;
    state.spanPage=1;
    ++detailsVersion;
    if(state.view!=="watchdog")++watchVersion;
    state.detailsPending=progressive&&projectionForView()!=="overview"&&state.view!=="watchdog";
    render();
    if(state.view==="watchdog")void watchdog();
    else void ensureDetails();
  }
  doc.addEventListener("click", (event) => {
    const b = event.target.closest("button");
    if (!b || b.disabled) return;
    if (state.view === "members" && el("content").contains?.(b)) return;
    const d = b.dataset;
    if (d.chartMetric) {
      state.chartMetric = d.chartMetric;
      render();
    } else if (d.watchdogDays !== undefined) {
      state.watchdogDays = Number(d.watchdogDays);
      state.page = 1;
      render();
    } else if (d.overviewSelect !== undefined) {
      state.overviewSelection = d.overviewSelect;
      render();
    } else if (d.executionTeam !== undefined) {
      state.teamId = d.executionTeam;
      state.taskId = "";
      state.executionDetails = true;
      state.view = "overview";
      changed();
    } else if (d.goalOverview !== undefined) {
      state.executionDetails = false;
      state.taskId = "";
      changed();
    } else if (Object.hasOwn(VIEWS, d.view)) {
      state.view = d.view;
      if (d.team !== undefined) {
        state.teamId = d.team;
        state.taskId = "";
      }
      if (d.view === "overview") state.executionDetails = false;
      changed();
    } else if (d.timelineTask !== undefined) {
      state.teamId = d.team;
      state.taskId = d.timelineTask;
      state.view = "timeline";
      changed();
    } else if (d.watchTask !== undefined) {
      state.teamId = d.team;
      state.taskId = d.watchTask;
      state.view = "watchdog";
      changed();
    } else if (d.metric) {
      state.teamId = d.team;
      state.taskId = "";
      state.view = d.metric;
      changed();
    } else if (d.task !== undefined) {
      state.teamId = d.taskTeam;
      state.taskId = d.task;
      state.selectedTask = d.task;
      state.selectedTeam = d.taskTeam;
      state.executionDetails = true;
      state.view = ["timeline", "watchdog"].includes(state.view)
        ? "timeline"
        : "overview";
      changed();
    } else if (d.team !== undefined) {
      state.teamId = d.team;
      state.taskId = "";
      changed();
    } else if (d.spanPage) {
      state.spanPage = Number(d.spanPage);
      render();
    } else if (d.page) {
      state.page = Number(d.page);
      render();
    }
  });
  el("common-range")?.addEventListener("click", () => {
    state.dateMode = "common";
    state.date = "";
    changed();
  });
  el("all-dates")?.addEventListener("click", () => {
    state.date = "";
    state.dateMode = "all";
    state.from = "";
    state.to = "";
    changed();
  });
  el("task").addEventListener("change", () => {
    const value = el("task").value;
    if (value) {
      const [team, task] = JSON.parse(value);
      state.teamId = team;
      state.taskId = task;
    } else state.taskId = "";
    changed();
  });
  el("role").addEventListener("change", () => {
    state.role = el("role").value;
    changed();
  });
  el("date").addEventListener("change", () => {
    state.date = el("date").value;
    state.dateMode = state.date ? "day" : "all";
    state.from = "";
    state.to = "";
    changed();
  });
  el("clear").addEventListener("click", () => {
    if (state.view === "watchdog") state.taskId = "";
    else Object.assign(state, { teamId: "", taskId: "", role: "", date: "", dateMode: "all", from: "", to: "" });
    changed();
  });
  el("filters").addEventListener("submit", (e) => e.preventDefault());
  el("refresh").addEventListener("click", refresh);
  const toggle = el("auto-refresh");
  toggle?.addEventListener("click", () => {
    paused = !paused;
    toggle.textContent = paused ? "恢复自动刷新" : "暂停自动刷新";
    toggle.setAttribute("aria-pressed", String(paused));
  });
  const timer = autoRefresh
    ? globalThis.setInterval(() => {
        if (!paused && !doc.hidden) void refresh();
      }, 60000)
    : null;
  timer?.unref?.();
  render();
  return {
    state,
    refresh,
    render,
    loadDetails: ensureDetails,
    destroy() {
      ++refreshVersion;
      ++watchVersion;
      ++detailsVersion;
      if (timer) globalThis.clearInterval(timer);
      if (typeof unmountMembers === "function") unmountMembers();
      noticePresentation.destroy();
    },
  };
}
if (typeof document !== "undefined") {
  const workbench = createWorkbench({
    document,
    location,
    fetch: globalThis.fetch.bind(globalThis),
  });
  void workbench.refresh();
}

export function commonCompletedDate(data) {
  const today = localDate(data.asOf ?? new Date().toISOString());
  const available = array(data.teams).filter((t) => t.available !== false),
    sets = available.map(
      (t) =>
        new Set(
          array(t.metrics?.days ?? t.metrics?.daily?.days)
            .map((d) => d.date)
            .filter((d) => d < today),
        ),
    );
  return sets.length
    ? ([...sets[0]]
        .filter((d) => sets.every((s) => s.has(d)))
        .sort()
        .at(-1) ?? "")
    : "";
}
const duration = (value) =>
  numeric(value) === null
    ? "未知"
    : value < 1000
      ? number(value) + " ms"
      : value < 60000
        ? (value / 1000).toFixed(1) + " 秒"
        : (value / 60000).toFixed(1) + " 分钟";
export function taskIntervals(task) {
  const events = array(task.events)
    .filter((e) => timeValue(e.at) !== -Infinity)
    .slice()
    .sort((a, b) => timeValue(a.at) - timeValue(b.at));
  return events.map((event, index) => ({
    ...event,
    previousType: index ? events[index - 1].type : null,
    durationMs: index
      ? timeValue(event.at) - timeValue(events[index - 1].at)
      : null,
  }));
}
export function renderTimeline(data, scope, state) {
  const tasks = scopedTasks(data, scope),
    items = tasks
      .flatMap((t) => taskIntervals(t).map((e) => ({ ...e, task: t })))
      .sort((a, b) => timeValue(b.at) - timeValue(a.at)),
    p = paginate(items, state.page, 25),
    selected = tasks.find((t) => t.id === state.taskId) ?? tasks[0];
  const archived = selected?.timeline;
  const spans =
    archived && !Array.isArray(archived)
      ? [
          ...array(archived.tools),
          ...array(archived.asyncSpans),
          ...array(archived.processSpans),
          ...array(archived.gaps),
        ]
      : [];
  return (
    '<div class="analytics timeline-summary"><section class="trend-side">' +
    '<div class="chart-heading"><h2>每日业务节点</h2><span class="note">' +
    number(tasks.length) + ' 项任务 · ' + number(items.length) + ' 个已记录节点</span></div>' +
    trendPlot(items.map(e => [localDate(e.at), 1])) + '</section>' +
    bars(items.map(e => ({ teamId:e.task.teamId, teamName:e.task.teamName, type:eventLabels.get(e.type) ?? e.type, count:1 })),
      scope.teamId ? "type" : "teamId", "count", scope.teamId ? "按业务节点" : "按团队") +
    '</div><div class="heading"><h2>跨团队任务时间线</h2><span class="note">最新事件在前 · 相邻节点间隔按同一任务计算</span></div><div class="workspace"><div><div class="card">' +
    (p.rows.length
      ? table(
          ["时间", "任务 / 团队", "业务节点", "距上一节点"],
          p.rows.map((e) => [
            esc(formatTime(e.at)),
            taskLink(e.task.teamId, e.task.id, e.task.title) +
              "<br>" +
              teamLink(e.task.teamId, e.task.teamName),
            eventName(e.type),
            e.previousType
              ? '<span class="event-route">' + eventName(e.previousType) +
                " → " + eventName(e.type) +
                '</span><strong class="event-duration">' + duration(e.durationMs) + '</strong>'
              : "首个已知节点",
          ]),
        )
      : empty("当前范围没有业务事件")) +
    pager(p) +
    "</div>" +
    (archived
      ? '<div class="heading"><h2>所选任务归档区间</h2></div><p class="note">' +
        (archived.stale ? "归档早于当前台账；" : "") +
        "覆盖 " +
        esc(archived.coverage ?? archived.status ?? "未知") +
        " · 端到端 " +
        duration(archived.endToEndMs) +
        " · 工具区间并集 " +
        duration(archived.observedToolUnionMs) +
        '</p><div class="card">' +
        (spans.length
          ? table(
              ["类型 / 工具", "开始", "结束", "耗时"],
              paginate(spans, state.spanPage ?? 1, 30).rows.map((s) => [
                esc(s.kind ?? s.tool ?? "未知"),
                esc(formatTime(s.startAt)),
                esc(formatTime(s.endAt)),
                duration(s.durationMs),
              ]),
            )
          : empty("未提供可展示的工具区间")) +
        pager(paginate(spans, state.spanPage ?? 1, 30), "span-page") +
        "</div>"
      : "") +
    '</div><section class="card">' +
    renderDetail(selected) +
    "</section></div>"
  );
}
function groupMetrics(rows, key, field) {
  const groups = new Map();
  for (const row of rows) {
    const id = row[key] ?? "Unknown";
    if (!groups.has(id)) groups.set(id, []);
    groups.get(id).push(row);
  }
  return [...groups]
    .map(([id, list]) => ({
      id,
      label: key === "teamId" ? list[0].teamName : id,
      value: metricSummary(list, field).known,
    }))
    .sort(
      (a, b) =>
        (b.value ?? -1) - (a.value ?? -1) ||
        String(a.id).localeCompare(String(b.id)),
    );
}
function bars(rows, key, field, title) {
  const groups = groupMetrics(rows, key, field);
  const total = metricSummary(rows,field).known;
  return '<section class="bars-card"><h3>' + esc(title) + '</h3><div class="bar-list">' +
    (groups.length ? groups.map(g => {
      const tone = key === "teamId" ? teamTone({id:g.id,name:g.label}) : "members";
      const pct = total && g.value !== null ? g.value / total * 100 : null;
      return '<div class="barline tone-' + tone + '"><span>' +
        (key === "teamId" ? teamTile({id:g.id,name:g.label}) + teamLink(g.id,g.label) : esc(g.label)) +
        '</span>' + (pct === null ? '<span class="note">—</span>' : progressLine(pct)) +
        '<strong>' + number(g.value) + '</strong><small>' +
        (pct === null ? "—" : pct > 0 && pct < .05 ? "&lt;0.1%" : pct.toFixed(1) + "%") + '</small></div>';
    }).join("") : empty("当前范围没有可展示的记录")) + '</div></section>';
}

export function metricFreshness(team, snapshotAsOf, kind = "tokens") {
  const m = team.metrics;
  if(!m || m.status === "unavailable") return {asOf:null, label:"指标缺失"};
  const asOf = kind === "mcp" ? (m.mcp?.asOf ?? m.asOf) : m.asOf;
  const overdue = Number.isFinite(Date.parse(asOf)) && Date.parse(snapshotAsOf)-Date.parse(asOf)>86400000;
  return {asOf:asOf ?? null, label:[overdue ? "逾期" : asOf ? "已更新" : "截止未知", m.coverage === "partial" ? "部分覆盖" : "覆盖未核实"].join(" · ")};
}
export function renderMetrics(data, scope, state, kind) {
  const rows =
      scope.dateMode === "common" && !scope.from
        ? []
        : filterMetricRows(metricRows(data, kind), scope),
    fields =
      kind === "tokens"
        ? [
            ["total", "总 Token"],
            ["net", "净 Token"],
            ["cachedInput", "缓存输入"],
          ]
        : [
            ["calls", "已观测调用"],
            ["errors", "错误"],
            ["durationMs", "耗时 ms"],
          ],
    [mainField, currentLabel] = fields.find(([field]) => field === state.chartMetric) ?? fields[0];
  const daily = new Map();
  for (const row of rows) {
    const key = JSON.stringify([row.teamId, row.date ?? "未知日期", row.role]);
    if (!daily.has(key)) daily.set(key, []);
    daily.get(key).push(row);
  }
  const dailyRows = [...daily.values()]
      .map((list) => ({
        ...list[0],
        ...Object.fromEntries(
          fields.map(([f]) => [f, metricSummary(list, f).known]),
        ),
      }))
      .sort(
        (a, b) =>
          String(b.date ?? "").localeCompare(String(a.date ?? "")) ||
          String(a.teamName).localeCompare(String(b.teamName)) ||
          String(a.role).localeCompare(String(b.role)),
      ),
    p = paginate(dailyRows, state.page, 25);
  const tasksMissing = metricRows(data, kind).some((r) => !r.taskId);
  const activeTeams = array(data.teams).filter(
      (t) => !scope.teamId || t.id === scope.teamId,
    ),
    missingTeams = activeTeams.filter(
      (t) => !t.metrics || t.metrics.status === "unavailable",
    );
  return (
    '<div class="analytics"><section class="trend-side"><div class="chart-heading"><h2>每日趋势</h2><span class="note">' +
    (scope.date
      ? esc(scope.date)
      : scope.from
        ? esc(scope.from) + " 至 " + esc(scope.to)
        : scope.dateMode === "common"
          ? "无共同完整区间"
          : "全部已记录日期") +
    ' · 北京时间</span></div><div class="kpis">' +
    fields
      .map(([field, title]) => {
        const total = metricSummary(rows, field);
        return (
          '<button type="button" class="kpi" data-chart-metric="' + field + '" aria-pressed="' + (field === mainField) + '"><span>' +
          esc(title) +
          "</span><strong>" +
          number(total.known) +
          "</strong><small>" +
          total.records +
          " 条有值 · " +
          total.missing +
          " 条缺失</small></button>"
        );
      })
      .join("") +
    '</div>' + trendPlot(rows.map(row => [row.date ?? localDate(row.at), numeric(row[mainField])])) +
    '</section>' + bars(rows, "teamId", mainField, "按团队 · " + currentLabel) +
    '</div><details class="coverage-box" data-fold-key="metrics-coverage"><summary>采集状态与统计口径' +
    (missingTeams.length ? " · " + missingTeams.length + " 个团队尚无可用指标" :
      activeTeams.some(t => t.metrics?.coverage === "partial") ? " · 部分覆盖" : " · 仅统计已观测记录") +
    '</summary><p class="note">' +
    (scope.dateMode === "common" && !scope.from
      ? "各队没有共同的完整日区间；请选择单队、某天或全记录。"
      : "完整区间仅指已结束的共同日历日期，不代表采集完整。") +
    "仅统计已观测记录，覆盖完整性未证实。" +
    (tasksMissing ? "无任务归属记录标为未知，不分摊到具体任务。" : "") +
    '</p>' + table(["团队","指标截至","采集状态"], activeTeams.map(t => {
      const f = metricFreshness(t, data.asOf, kind);
      return [teamLink(t.id,t.name),esc(f.asOf ? formatTime(f.asOf) : "未知"),esc(f.label)];
    })) + '</details><div class="breakdowns card">' +
    bars(rows, "role", mainField, "按角色") +
    (kind === "mcp" ? bars(rows, "reason", mainField, "按调用原因") :
      '<div class="member-promo"><button type="button" data-view="members">' + icon("members") + '成员与模型用量</button></div>') +
    '</div><div class="card daily-table"><div class="heading"><h2>每日记录</h2><span class="note">日期 / 团队 / 角色</span></div>' +
    (p.rows.length
      ? table(
          ["团队", "日期", "角色", "任务归属", ...fields.map((f) => f[1])],
          p.rows.map((r) => [
            teamLink(r.teamId, r.teamName),
            esc(r.date ?? "未知日期"),
            '<span class="badge">' + esc(r.role) + '</span>',
            scope.taskId
              ? taskLink(r.teamId, scope.taskId, r.taskTitle ?? scope.taskId)
              : "未知任务归属（不分摊）",
            ...fields.map(([f]) => number(r[f])),
          ]),
        )
      : empty(
          scope.taskId
            ? "没有该任务的可归属指标；团队日报不能推算任务用量。"
            : "当前范围尚无结构化指标，未知不等于零。",
        )) +
    pager(p) +
    "</div>" +
    (kind === "mcp"
      ? '<p class="note">MCP 用量统计基于服务端或已导入的调用证据；未观测耗时显示未知。</p>'
      : '<p class="note">总 Token、净 Token 与缓存输入按报告原值分别汇总；不据此推算费用。</p>')
  );
}
const incidentLabels = new Map(Object.entries({
  'submission-unhandled':'提交待审', 'blocker-unhandled':'阻塞待处理',
  'ended-without-submission':'执行结束未提交', 'notice-not-delivered':'提交通知未送达',
  approved:'通过', rework:'返工', submitted:'待审', reviewing:'审查中', cancelled:'已取消',
  delivered:'已送达', responded:'已回应', 'not-sent':'未发送', conflict:'证据冲突', unknown:'未知'
}));
function incidentLabel(value) { return esc(incidentLabels.get(value) ?? value ?? '未知'); }
function evidenceSummary(attempts, field, positive) {
  if (!attempts.length) return '—';
  const statuses = attempts.map(a => a[field]);
  if (statuses.includes(positive)) return incidentLabel(positive);
  if (statuses.includes('conflict')) return '证据冲突';
  return statuses.every(s => s === 'not-sent') ? '未发送' : '未知';
}
function incidentDetails(row) {
  const lines = [];
  if (row.submittedAt) lines.push('提交 · '+esc(formatTime(row.submittedAt)));
  for (const a of row.attempts) {
    lines.push('提醒 · '+esc(formatTime(a.at))+' · '+incidentLabel(a.delivery)+' / '+incidentLabel(a.response));
    if (a.responseAt) lines.push('Manager 回应 · '+esc(formatTime(a.responseAt)));
  }
  if (row.resolvedAt) lines.push('异常解除 · '+esc(formatTime(row.resolvedAt)));
  if (row.acceptance?.at) lines.push('业务记录 · '+esc(formatTime(row.acceptance.at))+' · '+incidentLabel(row.acceptance.status));
  return '<details><summary>'+esc(formatTime(row.firstSeenAt))+'</summary>'+lines.join('<br>')+'</details>';
}
function renderIncidentLedger(teams, scope, state) {
  const days = Number(state.watchdogDays) || 0;
  const start = days ? Date.now()-days*86400000 : -Infinity;
  const rows = teams.flatMap(team => array(team.incidents)
    .filter(row => (!scope.taskId || row.taskId === scope.taskId) && timeValue(row.firstSeenAt) >= start)
    .map(row => ({...row, team}))).sort((a,b)=>timeValue(b.firstSeenAt)-timeValue(a.firstSeenAt));
  const windowButtons = [0,7,30].map(n=>'<button type="button" data-watchdog-days="'+n+'" aria-pressed="'+(n===days)+'">'+(n?'近 '+n+' 天':'全部留存')+'</button>').join(' ');
  const health = [], unmonitored = [];
  for (const team of teams) {
    const list = rows.filter(r=>r.team===team);
    const attempts = new Map(list.flatMap(r=>r.attempts.map(a=>[a.attemptId,a])));
    const known = team.status === 'available';
    const url = managerUrl(array(state.data?.teams).find(t=>t.id===team.teamId)?.managerThreadId);
    const live = team.heartbeat?.live === true || team.heartbeat?.live === 'alive';
    const values = [
      ['当前异常',number(team.current?.active)],['待处理',number(team.current?.pending)],
      ['发现异常',known?number(list.length):'未知'],['提醒尝试',known?number(attempts.size):'未知'],
      ['确认送达',known?number([...attempts.values()].filter(a=>a.delivery==='delivered').length):'未知']
    ];
    const absent = team.status === "absent" || team.coverage?.status === "not-covered";
    const compact = !known && !list.length &&
      numeric(team.current?.active) === null && numeric(team.current?.pending) === null;
    const panels = compact ? unmonitored : health;
    panels.push('<section class="wd-panel"><header>'+teamTile({id:team.teamId,name:team.name})+'<strong>'+esc(team.name ?? team.teamId)+'</strong>'+
      (url?'<a href="'+esc(url)+'">Manager 对话 ↗</a>':'')+
      (compact ? '<span class="note">' + (absent ? '暂无巡检记录' : '巡检记录不可用') + '</span>' : '') +
      '<details data-fold-key="wd-service-'+esc(team.teamId)+'"><summary class="'+(live?'live':'')+'">'+
      (live?'巡检运行中':'巡检状态')+'</summary><div>服务阶段 '+esc(team.heartbeat?.servicePhase ?? '未知')+
      '<br>实时存活 '+esc(team.heartbeat?.live ?? '未知')+'<br>覆盖 '+esc(team.coverage?.status ?? '未知')+'<br>最近检查 '+
      esc(formatTime(team.inspection?.lastCheckedAt))+'<br>累计检查 '+number(team.cumulative?.checks)+'</div></details></header>'+
      (teams.length===1?'<div class="wd-filter-slot"></div>':'')+
      (compact ? '' : '<dl>'+values.map(([label,value],index)=>
        '<div><dt>'+label+'</dt><dd' + (!index && numeric(team.current?.active)>0 ? ' class="alert-text"' : '') +
        '>'+value+'</dd></div>').join('')+'</dl>') + '</section>');
  }
  const page = paginate(rows,state.page,25);
  return (teams.length>1?'<div class="wd-filter-slot"></div>':'')+
    (health.length ? '<div class="health-grid">'+health.join('')+'</div>' : '') +
    (unmonitored.length ? '<div class="health-grid missing">'+unmonitored.join('')+'</div>' : '') +
    '<div class="card ledger"><div class="wd-ledger-head"><h2>异常处理台账</h2><div class="chart-toggle">'+windowButtons+'</div></div>'+
    (page.rows.length ? table(['发现时间 / 明细','团队 / 任务','异常','提醒次数','送达','Manager 回应','业务结果'],
    page.rows.map(r=>[incidentDetails(r),(scope.teamId?'':esc(r.team.name)+'<br>')+taskLink(r.team.teamId,r.taskId,r.title)+(r.version?' <span class="wd-version">v'+number(r.version)+'</span>':''),
      incidentLabel(r.type)+' · <span class="'+(r.active?'alert-text':'')+'">'+(r.active?'待处理':'已解除')+'</span>',number(r.attempts.length),
      evidenceSummary(r.attempts,'delivery','delivered'),evidenceSummary(r.attempts,'response','responded'),'<span class="wd-result '+esc(r.acceptance?.status)+'">'+incidentLabel(r.acceptance?.status)+'</span>']))
    : empty(teams.some(t=>t.status!=='available')?'部分团队异常记录不可用':'此范围内没有留存的异常'))+pager(page)+'</div>';
}

export function renderWatchdog(value, scope, state) {
  if (!value) return empty("正在读取 Watchdog 快照…");
  const teams = array(value.teams).filter(
      (t) =>
        !scope.teamId || t.teamId === scope.teamId || t.id === scope.teamId,
    ),
    receipts = teams
      .flatMap((t) =>
        array(t.reminders).map((r) => ({
          ...r,
          teamId: t.teamId ?? t.id,
          teamName: t.name,
        })),
      )
      .concat(array(value.receipts))
      .filter(
        (r) =>
          (!scope.teamId || r.teamId === scope.teamId) &&
          (!scope.taskId || r.taskId === scope.taskId),
      ),
    p = paginate(
      receipts.sort((a, b) => timeValue(b.at) - timeValue(a.at)),
      state.page,
      25,
    );
  if (teams.length && teams.every(t=>Array.isArray(t.incidents))) return renderIncidentLedger(teams,scope,state);
  const scopeNote = scope.taskId
    ? "当前异常与回执按任务筛选；累计次数仍为团队留存总量。"
    : "累计数仅覆盖留存记录，不能证明全历史完整。";
  return (
    '<div class="heading"><h2>Watchdog 监控</h2><span class="note">' +
    esc(scopeNote) +
    '</span></div><p class="note">服务阶段、持久化心跳与实时存活分别展示。已送达、响应和业务验收互不替代。</p><div class="card">' +
    (teams.length
      ? table(
          [
            "团队",
            "覆盖 / 服务",
            "持久化心跳",
            "检查状态",
            "当前异常 / 待处理",
            "累计检查 / 已证实送达",
          ],
          teams.map((t) => [
            teamLink(t.teamId ?? t.id, t.name ?? t.teamName ?? t.teamId) +
              "<br>" +
              managerLink(
                array(state.data?.teams).find(
                  (x) => x.id === (t.teamId ?? t.id),
                )?.managerThreadId,
              ),
            esc(t.coverage?.status ?? t.status ?? "unknown") +
              " / " +
              esc(t.heartbeat?.servicePhase ?? "unknown") +
              '<br><span class="note">实时存活 ' +
              esc(t.heartbeat?.live ?? "unknown") +
              "</span>",
            esc(formatTime(t.heartbeat?.at)),
            esc(t.inspection?.status ?? "unknown") +
              "<br>" +
              esc(formatTime(t.inspection?.lastCheckedAt)),
            number(t.current?.active) + " / " + number(t.current?.pending),
            number(t.cumulative?.checks) +
              " / " +
              number(t.cumulative?.confirmedDelivery),
          ]),
        )
      : empty(value.message ?? "没有可用的 Watchdog 健康快照")) +
    '</div><div class="heading"><h2>通知与执行回执</h2></div><p class="note">重复任务 / 提交 / 异常 / 原生回合：' +
    teams
      .map(
        (t) =>
          esc(t.name ?? t.teamId) +
          " " +
          ["sameTask", "sameSubmission", "sameAnomaly", "sameNativeTurn"]
            .map((k) => number(t.duplicates?.[k]))
            .join(" / "),
      )
      .join("；") +
    '。同任务多次提醒不自动视为故障。</p><div class="card">' +
    (p.rows.length
      ? table(
          ["时间", "团队 / 任务", "尝试结果", "送达证据", "响应", "业务验收"],
          p.rows.map((r) => [
            esc(formatTime(r.at)),
            teamLink(r.teamId, r.teamName) +
              "<br>" +
              (r.taskId
                ? taskLink(r.teamId, r.taskId, r.taskTitle ?? r.taskId)
                : "未知归属"),
            esc(r.outcome ?? r.status ?? "unknown"),
            esc(r.delivery?.status ?? "unknown"),
            esc(r.response?.status ?? "unknown"),
            esc(r.acceptance?.status ?? "unknown"),
          ]),
        )
      : empty(
          scope.taskId
            ? "该任务没有可归属的回执，未知归属不计入。"
            : "没有可展示的回执，不代表未运行。",
        )) +
    pager(p) +
    "</div>" +
    teams
      .filter((t) => t.truncated)
      .map(
        (t) =>
          '<p class="note">' +
          esc(t.name) +
          " 的通知表仅返回最近 100 条；留存尝试共 " +
          number(t.retainedAttempts) +
          " 条。</p>",
      )
      .join("")
  );
}

export function commonCompletedRange(data, teamId = "") {
  const teams = array(data.teams).filter((t) => !teamId || t.id === teamId);
  const dateOnly = (value) =>
    typeof value === "string" && /^\d{4}-\d{2}-\d{2}$/.test(value);
  const timestamp = (value) =>
    typeof value === "string" &&
    /T.*(?:Z|[+-]\d{2}:\d{2})$/.test(value) &&
    Number.isFinite(Date.parse(value))
      ? Date.parse(value)
      : null;
  const sets = teams.map((team) => {
    const metrics = team.metrics ?? {},
      daily = metrics.daily ?? metrics,
      zone = daily.timeZone ?? metrics.timeZone ?? "Asia/Shanghai";
    const from = metrics.completeFrom ?? daily.completeFrom ?? daily.from,
      to = metrics.completeTo ?? daily.completeTo ?? daily.to;
    const asOf = Date.parse(daily.asOf ?? metrics.asOf ?? data.asOf ?? "");
    if (zone !== "Asia/Shanghai" || !Number.isFinite(asOf)) return new Set();
    return new Set(
      array(daily.days)
        .map((day) => day.date)
        .filter((date) => {
          if (!dateOnly(date)) return false;
          const start = Date.parse(date + "T00:00:00+08:00"),
            end = start + 86400000;
          if (
            !Number.isFinite(start) ||
            localDate(new Date(start).toISOString()) !== date ||
            end > asOf
          )
            return false;
          // Daily report from/to are inclusive calendar dates. Only explicit timestamp bounds can describe a partial first day.
          if (
            from !== undefined &&
            from !== null &&
            (dateOnly(from)
              ? date < from
              : timestamp(from) === null || start < timestamp(from))
          )
            return false;
          if (
            to !== undefined &&
            to !== null &&
            (dateOnly(to)
              ? date > to
              : timestamp(to) === null || end > timestamp(to))
          )
            return false;
          return true;
        }),
    );
  });
  if (!sets.length) return null;
  const common = [...sets[0]]
    .filter((date) => sets.every((set) => set.has(date)))
    .sort();
  if (!common.length) return null;
  let index = common.length - 1;
  while (
    index > 0 &&
    Date.parse(common[index]) - Date.parse(common[index - 1]) === 86400000
  )
    index--;
  return { from: common[index], to: common.at(-1) };
}

const textList = (rows, emptyText) =>
  array(rows).length
    ? '<ul class="brief-list">' +
      array(rows)
        .map(
          (row) =>
            "<li>" +
            esc(
              typeof row === "string"
                ? row
                : (row.summary ??
                    row.title ??
                    row.text ??
                    row.reason ??
                    "未提供摘要"),
            ) +
            "</li>",
        )
        .join("") +
      "</ul>"
    : '<p class="note">' + esc(emptyText) + "</p>";
function evidenceDetails(value) {
  const evidence = [
    ...array(value.evidence ?? value.evidenceRefs),
    ...array(value.roundIds).map((id) => "关联台账轮次：" + id),
    ...array(value.taskIds).map((id) => "明确关联子项：" + id),
  ];
  return (
    '<details class="report-evidence"><summary>时间与证据</summary><p class="note">汇报时间 ' +
    esc(formatTime(value.updatedAt ?? value.at ?? value.reportedAt)) +
    "</p>" +
    textList(evidence, "尚未提供可展示的证据引用") +
    "</details>"
  );
}
export function goalProgress(goal) {
  const p = goal.progress ?? goal.counts ?? {},
    included = numeric(p.included ?? p.total),
    accepted = numeric(p.accepted ?? p.approved),
    cancelled = numeric(p.cancelled);
  if (included === null || accepted === null || cancelled === null)
    return {
      included,
      accepted,
      cancelled,
      percentage: null,
      denominator: null,
    };
  const denominator = included - cancelled,
    valid = denominator > 0 && accepted <= denominator && cancelled <= included;
  return {
    included,
    accepted,
    cancelled,
    denominator,
    percentage: valid ? Math.round((accepted / denominator) * 100) : null,
  };
}
function goalCard(goal, { showHeading = true } = {}) {
  const p = goalProgress(goal);
  return (
    '<article class="goal">' +
    (showHeading
      ? '<div class="goal-top"><h3>' +
        esc(goal.title ?? goal.originalGoal ?? "未命名用户目标") +
        '</h3><span class="badge">' +
        esc(STATUSES[goal.status] ?? goal.status ?? "状态未知") +
        "</span></div>"
      : "") +
    '<p class="note report-time">汇报于 ' +
    esc(formatTime(goal.updatedAt)) +
    (goal.stateAdvanced ||
    goal.contentFreshness === "state-advanced" ||
    goal.stale
      ? " · 台账已有更新，计数按最新台账"
      : "") +
    '</p><details class="goal-origin" data-fold-key="' +
    esc(
      JSON.stringify([
        "goal-origin",
        goal.id ?? goal.goalId ?? "",
        goal.updatedAt ?? "",
      ]),
    ) +
    '"><summary>原始目标</summary><p class="goal-intent">' +
    esc(goal.userRequest ?? goal.originalGoal ?? goal.summary ?? "") +
    '</p></details><div class="goal-numbers"><strong>' +
    number(p.accepted) +
    " <small>已验收</small></strong><span>/ " +
    number(p.included) +
    " 已纳入</span><span>" +
    number(p.cancelled) +
    " 已取消</span><b>" +
    (p.percentage === null ? "进度未知" : p.percentage + "%") +
    '</b></div>' + progressLine(p.percentage) + '<div class="goal-columns"><section><h4>最近工作 / 已完成</h4>' +
    textList(
      goal.recentWork ?? goal.recentCompleted,
      "Manager 尚未汇报最近工作",
    ) +
    "</section><section><h4>当前卡点</h4>" +
    textList(
      goal.blockers,
      "本次 Manager 汇报未列出卡点，未另行确认是否无阻塞",
    ) +
    '</section></div><div class="next-step"><b>下一步</b><p>' +
    esc(
      goal.nextStep ||
        array(goal.current).join("；") ||
        "待 Manager 补充下一步",
    ) +
    "</p></div>" +
    (array(goal.decisions ?? goal.needsUserDecision).length
      ? '<p class="note">待用户决定事项见顶部决策清单。</p>'
      : '<p class="note">本次 Manager 汇报未列出待用户决定事项。</p>') +
    evidenceDetails(goal) +
    '<details class="metric-definition"><summary>子项进度口径</summary><p class="note">比例 = 已验收 ÷（已纳入 − 已取消）；仅为执行子项台账进度，不代表业务质量。</p></details>' +
    "</article>"
  );
}
function loadingWithoutSnapshot(team) {
  return team.loading === true && team.available !== true;
}
function overviewEntry(team) {
  if (loadingWithoutSnapshot(team)) {
    return {team, report:{status:"loading"}, goals:[], rounds:[], history:[], loadingOnly:true};
  }
  const report = team.managerReport ?? team.managerGoals ?? {};
  const allGoals = array(team.goals ?? report.goals);
  const goals = allGoals.filter(isCurrentGoal).sort(goalPriority);
  const rounds = (
    Array.isArray(team.rounds)
      ? team.rounds
      : [...array(team.rounds?.open), ...array(team.rounds?.recentClosed)]
  )
    .map((round) => ({
      ...round,
      _latestAt: Math.max(
        timeValue(round.openedAt),
        timeValue(round.closedAt),
        ...array(team.tasks)
          .filter(
            (task) =>
              task.roundId === round.id ||
              array(round.taskIds).includes(task.id),
          )
          .map((task) => timeValue(task.updatedAt)),
      ),
      _needsUser: array(team.tasks).some(
        (task) => task.roundId === round.id && task.blocker?.needsUser,
      ),
      _blocked: array(team.tasks).some(
        (task) => task.roundId === round.id && task.blocker,
      ),
    }))
    .sort(
      (a, b) =>
        Number(!!b._needsUser) - Number(!!a._needsUser) ||
        Number(!!b._blocked) - Number(!!a._blocked) ||
        b._latestAt - a._latestAt,
    );
  const history = [
    ...allGoals.filter((goal) => !isCurrentGoal(goal)),
    ...array(team.goalReports ?? report.history),
  ].sort(
    (a, b) => timeValue(b.at ?? b.updatedAt) - timeValue(a.at ?? a.updatedAt),
  );
  const versions = new Map();
  const keyedHistory = history.map((item) => {
    const base = JSON.stringify([
      item.goalId ?? item.id ?? "",
      item.version ?? item.reportVersion ?? "",
      item.sourceVersion ?? "",
      item.updatedAt ?? item.at ?? item.reportedAt ?? "",
    ]);
    const ordinal = versions.get(base) ?? 0;
    versions.set(base, ordinal + 1);
    return { ...item, _overviewKey: JSON.stringify([base, ordinal]) };
  });
  const previousData = team.available === true &&
    (team.refreshing === true || team.currentVerified === false);
  return { team, report, goals, rounds, history: keyedHistory, previousData };
}
function overviewItemKey(item, kind) {
  return kind === "history"
    ? item._overviewKey
    : String(item.id ?? item.goalId ?? "");
}
function overviewSelection(entry, kind, id) {
  return esc(JSON.stringify([entry.team.id, kind, id ?? ""]));
}
function overviewRow(entry, item, kind, selected) {
  const active =
    selected.entry.team.id === entry.team.id &&
    selected.kind === kind &&
    overviewItemKey(selected.item ?? {}, kind) === overviewItemKey(item, kind);
  const progress = goalProgress(item);
  const status =
    kind === "round"
      ? item.status === "open"
        ? progress.denominator > 0 && progress.accepted === progress.denominator
          ? "子项已验收 · 轮次未关闭"
          : "轮次未关闭"
        : (STATUSES[item.status] ?? item.status ?? "状态未知")
      : (STATUSES[item.status] ?? item.status ?? "状态未知");
  const counts =
    progress.accepted === null || progress.denominator === null
      ? "子项进度未知"
      : "已验收 " +
        number(progress.accepted) +
        " / " +
        number(progress.denominator);
  return (
    '<article class="' +
    (kind === "round" ? "round round-summary" : "goal") +
    '"><button type="button" class="overview-row" data-overview-select="' +
    overviewSelection(entry, kind, overviewItemKey(item, kind)) +
    '" aria-current="' +
    active +
    '"><span class="row-heading"><strong>' +
    esc(item.title ?? item.id) +
    '</strong><span class="badge">' + esc(status) +
    '</span></span><span class="row-meta"><span>' +
    esc(counts) +
    "</span>" + progressLine(progress.percentage) + "</span></button></article>"
  );
}
export function renderPool(pool) {
  if (pool === undefined) return "";
  if (!pool) return '<p class="note">动态池状态未知</p>';
  const line = "动态池 " + pool.size + " / " + pool.maxDynamicWorkers +
    " · 忙碌 " + pool.busy + " · 台账空闲 " + pool.idle +
    (pool.held ? " · 待核实 " + pool.held : "") +
    " · 创建预留 " + pool.reserved + " · 可新增 " + pool.available;
  return '<p class="note" title="台账空闲仅指无已知占用，派工前仍需核实宿主和直接委托">' +
    esc(line) + "</p>";
}

function overviewTeam(entry, selected) {
  const { team, report, goals, rounds, history } = entry;
  if (entry.loadingOnly) {
    return '<section class="team-goal"><details class="overview-group" data-fold-key="' +
      esc(JSON.stringify(["loading",team.id])) +
      '" open><summary><span class="team-summary"><strong>' +
      esc(team.name ?? team.id) +
      '</strong><small>正在加载团队数据</small></span></summary>' +
      '<div class="empty" role="status">正在读取团队登记，尚无已验证快照。</div>' +
      '</details></section>';
  }
  const items = goals.length ? goals : rounds;
  const kind = goals.length ? "goal" : "round";
  const description =
    entry.previousData
      ? team.refreshing ? "上次已读取的数据 · 刷新中" : "上次已读取的数据 · 当前未确认"
      : team.available === false
      ? "团队台账不可用"
      : goals.length
        ? goals.length + " 个用户目标"
        : report.status === "unavailable"
          ? "目标汇报暂不可用"
          : history.length
            ? "仅有较早目标汇报"
            : "未收到 Manager 目标汇报";
  return (
    '<section class="team-goal"><div class="team-summary">' + teamTile(team) + '<strong>' +
    esc(team.name ?? team.id) + "</strong><small>" + esc(description) +
    '</small><div class="team-manager">' + managerLink(team.managerThreadId) + '</div></div>' +
    (team.available === false
      ? empty("团队台账当前不可用；目标和进展均未知")
      : items.length
        ? overviewRow(entry, items[0], kind, selected)
        : empty("未提供轮次级进展。请由 Manager 维护用户原始目标；不从执行任务名称推断。")) +
    '<div class="team-more">' +
    (team.available !== false && items.length > 1
      ? '<details class="old-reports" data-fold-key="' + esc(JSON.stringify(["list", team.id])) +
        '"><summary>其他' + (goals.length ? "用户目标" : "台账轮次") + "（" + (items.length-1) + "）</summary>" +
        overviewRow(entry,items[1],kind,selected) +
        (items.length > 2
          ? '<details class="old-reports" data-fold-key="' + esc(JSON.stringify(["more", team.id])) +
            '"><summary>更多' + (goals.length ? "用户目标" : "台账轮次") + "（" + (items.length-2) + "）</summary>" +
            items.slice(2).map(item => overviewRow(entry,item,kind,selected)).join("") + "</details>"
          : "") + "</details>"
      : "") +
    (history.length
      ? '<details class="old-reports" data-fold-key="' +
        esc(JSON.stringify(["history", team.id])) +
        '"><summary>历史目标汇报（' +
        history.length +
        "）</summary>" +
        history
          .map(
            (item) =>
              '<button type="button" class="history-row" data-overview-select="' +
              overviewSelection(
                entry,
                "history",
                overviewItemKey(item, "history"),
              ) +
              '">' +
              esc(item.title ?? item.goalTitle ?? "目标汇报") +
              "<small>" +
              esc(formatTime(item.updatedAt ?? item.at)) +
              "</small></button>",
          )
          .join("") +
        "</details>"
      : "") +
    '<details class="team-notes" data-fold-key="' + esc(JSON.stringify(["team",team.id])) +
    '"><summary>团队详情</summary>' +
    (entry.previousData || team.available === false ? "" : renderPool(team.dynamicPool)) +
    (team.available !== false && !goals.length
      ? '<p class="fallback-label">台账轮次 · 并非用户原始目标</p><p class="fallback-status note">执行台账：' +
        array(team.tasks).filter(task => task.status === "executing").length + " 项执行中 · " +
        array(team.tasks).filter(task => task.status === "approved").length +
        " 项已验收。<br>卡点与是否需要我决定：未知，尚无当前 Manager 汇报。</p>"
      : "") +
    '<div class="team-goal-actions">' +
    button("查看执行明细", 'data-execution-team="' + esc(team.id) + '"') +
    button(
      "任务时间线",
      'data-view="timeline" data-team="' + esc(team.id) + '"',
    ) +
    "</div></details></div></section>"
  );
}
function overviewDetail(selected) {
  if (!selected)
    return (
      '<section class="overview-detail card">' +
      empty("当前范围没有可展示的团队。") +
      "</section>"
    );
  const { entry, kind, item } = selected;
  const { team, report } = entry;
  if (entry.loadingOnly) {
    return '<section class="overview-detail card" aria-label="选中工作详情">' +
      '<div class="detail-banner"><p class="detail-top">' +
      esc(team.name ?? team.id) +
      '<span class="banner-badge">加载中</span></p><h2>正在加载团队数据</h2></div>' +
      '<div class="overview-detail-body"><div class="empty" role="status">' +
      '正在读取团队登记，尚无已验证快照。</div></div></section>';
  }
  const title = item?.title ?? team.name ?? team.id;
  const label =
    kind === "goal"
      ? "Manager 用户目标"
      : kind === "history"
        ? "历史目标汇报"
        : kind === "round"
          ? "台账轮次 · 并非用户原始目标"
          : "团队摘要";
  const banner =
    '<div class="detail-banner"><p class="detail-top">' + teamTile(team) +
    esc(team.name ?? team.id) +
    '<span class="banner-badge">' +
    esc(entry.previousData
      ? (team.refreshing ? "上次已读取的数据 · 刷新中" : "上次已读取的数据 · 当前未确认")
      : label) +
    "</span></p><h2>" +
    esc(title) +
    '</h2></div>';
  let body;
  if (team.available === false)
    body = empty("团队台账当前不可用；目标和进展均未知。");
  else if (kind === "goal" || kind === "history")
    body =
      (kind === "history"
        ? '<p class="historical-note">旧汇报，需由 Manager 核实当前进展。</p>'
        : "") + goalCard(item, { showHeading: false });
  else {
    const progress = item ? goalProgress(item) : null;
    body =
      '<div class="round-detail"><p class="fallback-label">' +
      esc(
        report.status === "unavailable"
          ? "Manager 目标汇报暂不可用"
          : "未收到当前 Manager 目标汇报",
      ) +
      "</p>" +
      (item
        ? '<div class="goal-numbers"><strong>' +
          number(progress.accepted) +
          " <small>已验收</small></strong><span>/ " +
          number(progress.included) +
          " 已纳入</span><span>" +
          number(progress.cancelled) +
          " 已取消</span><b>" +
          (progress.percentage === null
            ? "进度未知"
            : progress.percentage + "%") +
          '</b></div>' + progressLine(progress.percentage) +
          '<details class="metric-definition"><summary>子项进度口径</summary><p class="note">比例 = 已验收 ÷（已纳入 − 已取消）；仅为执行子项台账进度，不代表业务质量。</p></details><div class="detail-section"><h3>轮次记录</h3><p class="note">开启 ' +
          esc(formatTime(item.openedAt)) +
          (item.closedAt ? " · 关闭 " + esc(formatTime(item.closedAt)) : "") +
          '</p><p class="note">状态 ' +
          esc(
            item.status === "open"
              ? "轮次未关闭"
              : (STATUSES[item.status] ?? item.status ?? "未知"),
          ) +
          "</p></div>" +
          '<div class="detail-section"><h3>最近工作 · 执行台账</h3>' +
          '<p class="note">' + (Number.isFinite(item._latestAt) ? "最近更新 " + esc(formatTime(new Date(item._latestAt).toISOString())) : "更新时间未知") + '</p>' +
          (item._needsUser ? '<p>关联子项标记为需要用户处理，请向 Manager 核实。</p>' : item._blocked ? '<p>存在关联子项的阻塞记录，请向 Manager 核实。</p>' : "") +
          "</div>"
        : "") +
      '<div class="detail-section"><h3>当前卡点 / 需要我决定</h3><p class="note">未知，尚无当前 Manager 汇报；未报告不代表无卡点。</p></div><div class="next-step"><b>下一步</b><p>待 Manager 维护用户目标、最近完成工作和下一步；当前仅有轮次级事实。</p></div></div>';
  }
  return (
    '<section class="overview-detail card" aria-label="选中工作详情">' +
    banner +
    '<div class="overview-detail-body">' +
    body +
    '<div class="detail-actions">' +
    managerLink(team.managerThreadId) +
    button("查看执行明细", 'data-execution-team="' + esc(team.id) + '"') +
    button(
      "同队 Token 指标",
      'data-metric="tokens" data-team="' + esc(team.id) + '"',
    ) +
    button(
      "同队 MCP 指标",
      'data-metric="mcp" data-team="' + esc(team.id) + '"',
    ) +
    "</div></div></section>"
  );
}
export function renderOverview(data, scope, state, rememberDefault) {
  if (state.executionDetails)
    return (
      '<div class="heading">' +
      button("← 返回用户目标", 'data-goal-overview="true"') +
      "<h2>执行明细</h2></div>" +
      renderExecutionDetails(data, scope, state)
    );
  const entries = array(data.teams)
    .filter((team) => !scope.teamId || team.id === scope.teamId)
    .map(overviewEntry);
  let selection = [];
  try {
    selection = JSON.parse(state.overviewSelection ?? "[]");
  } catch {}
  const requested = entries.find((entry) => entry.team.id === selection[0]);
  const readable = (entry) => !entry.loadingOnly && entry.team.available !== false;
  const entry = requested
    ?? entries.find((entry) => readable(entry) && (entry.goals.length || entry.rounds.length))
    ?? entries.find(readable)
    ?? entries[0];
  let selected = null;
  if (entry) {
    const kinds = {
      goal: entry.goals,
      round: entry.rounds,
      history: entry.history,
    };
    const found = requested && array(kinds[selection[1]]).find(
      (item) => overviewItemKey(item, selection[1]) === selection[2],
    );
    const kind = found
      ? selection[1]
      : entry.goals.length
        ? "goal"
        : entry.rounds.length
          ? "round"
          : "team";
    selected = {
      entry,
      kind,
      item:
        found ??
        (kind === "goal"
          ? entry.goals[0]
          : kind === "round"
            ? entry.rounds[0]
            : null),
    };
  }
  if (!scope.teamId && !requested && selected?.item) {
    rememberDefault?.([entry.team.id, selected.kind, overviewItemKey(selected.item, selected.kind)]);
  }
  return (
    renderGoalDecisions(entries) +
    '<div class="overview-desk"><div class="team-goals" aria-label="团队工作列表">' +
    entries.map((entry) => overviewTeam(entry, selected)).join("") +
    "</div>" +
    overviewDetail(selected) +
    '</div><details class="progress-definition"><summary>子项进度口径</summary><p class="note">已纳入：当前明确关联的执行子项（包含已取消项）；已验收：Manager 已确认通过的子项；已取消：明确从执行范围移出的子项。跨轮次目标按明确关联统计，不按任务名称自动合并。</p></details>'
  );
}

function renderRoundSummaries(rounds) {
  const sorted = rounds
    .slice()
    .sort(
      (a, b) =>
        Number(!!b._needsUser) - Number(!!a._needsUser) ||
        Number(!!b._blocked) - Number(!!a._blocked) ||
        (b._latestAt ??
          Math.max(timeValue(b.openedAt), timeValue(b.closedAt))) -
          (a._latestAt ??
            Math.max(timeValue(a.openedAt), timeValue(a.closedAt))),
    );
  const render = (round) => {
    const p = goalProgress(round);
    return (
      '<article class="round round-summary"><div class="goal-top"><h3>' +
      esc(round.title ?? round.id) +
      '</h3><span class="badge">' +
      esc(
        round.status === "open"
          ? p.denominator > 0 && p.accepted === p.denominator
            ? "子项已验收 · 轮次未关闭"
            : "轮次未关闭"
          : round.status === "closed"
            ? "已关闭"
            : (round.status ?? "未知"),
      ) +
      '</span></div><div class="goal-numbers"><strong>' +
      number(p.accepted) +
      " <small>已验收</small></strong><span>/ " +
      number(p.included) +
      " 已纳入</span><span>" +
      number(p.cancelled) +
      " 已取消</span><b>" +
      (p.percentage === null ? "进度未知" : p.percentage + "%") +
      '</b></div><p class="note">开启 ' +
      esc(formatTime(round.openedAt)) +
      (round.closedAt ? " · 关闭 " + esc(formatTime(round.closedAt)) : "") +
      "</p></article>"
    );
  };
  return (
    '<div class="next-step fallback-next"><b>下一步</b><p>待 Manager 维护用户目标与下一步；当前仅有轮次级事实。</p></div>' +
    sorted.slice(0, 2).map(render).join("") +
    (sorted.length > 2
      ? '<details class="old-reports"><summary>更多台账轮次（' +
        (sorted.length - 2) +
        "）</summary>" +
        sorted.slice(2).map(render).join("") +
        "</details>"
      : "")
  );
}

export const isCurrentGoal = (goal) =>
  goal.bindingCurrent !== false &&
  goal.scopeValid !== false &&
  goal.currentEligible !== false &&
  !["invalid-binding", "invalid-association", "future-version"].includes(
    goal.contentFreshness,
  );
export function goalPriority(a, b) {
  return (
    Number(array(b.decisions ?? b.needsUserDecision).length > 0) -
      Number(array(a.decisions ?? a.needsUserDecision).length > 0) ||
    Number(Boolean(a.stateAdvanced || a.stale || a.contentFreshness === "state-advanced")) -
      Number(Boolean(b.stateAdvanced || b.stale || b.contentFreshness === "state-advanced")) ||
    timeValue(b.updatedAt) - timeValue(a.updatedAt) ||
    Number(array(b.blockers).length > 0) -
      Number(array(a.blockers).length > 0) ||
    String(a.id).localeCompare(String(b.id))
  );
}
function renderGoalDecisions(entries) {
  const readable = entries.filter((entry) => !entry.loadingOnly && entry.team.available !== false);
  const items = readable.flatMap(({ team, goals, previousData }) =>
    goals
      .flatMap((goal) =>
        array(goal.decisions ?? goal.needsUserDecision).map((text) => ({
          team: team.name,
          title: goal.title,
          text,
          at: goal.updatedAt,
          previousData,
          stale:
            goal.stateAdvanced ||
            goal.contentFreshness === "state-advanced" ||
            goal.stale,
        })),
      ),
  );
  const hint = readable.length < entries.length ? "已读团队" :
    items.some((item) => item.previousData) ? "含上次简报" : "展开查看";
  return items.length
    ? '<details class="goal-decisions" data-fold-key="goal-decisions"><summary><span>待我决定</span><strong>' +
        items.length +
        '</strong><span class="decision-hint">' + hint + '</span></summary><ul>' +
        items
          .map(
            (item) =>
              "<li><strong>" +
              esc(item.team) +
              " · " +
              esc(item.title) +
              "</strong><span>" +
              esc(item.text) +
              "</span><small>汇报于 " +
              esc(formatTime(item.at)) +
              (item.stale ? " · 台账已有更新" : "") +
              (item.previousData ? " · 本轮尚未确认" : "") +
              "</small></li>",
          )
          .join("") +
        "</ul></details>"
    : "";
}
