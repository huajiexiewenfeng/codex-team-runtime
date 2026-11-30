const VIEWS = {
  overview: "工作概览",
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
  button(name || id, 'class="textlink" data-team="' + esc(id) + '"');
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
export function renderDetail(task) {
  if (!task) return empty("选择任务查看详情");
  const events = timelineRows([task]);
  return (
    '<div class="detail"><p class="note">任务详情 · ' +
    esc(task.teamName) +
    "</p><h3>" +
    esc(task.title) +
    '</h3><span class="badge">' +
    esc(STATUSES[task.status] || task.status || "未知状态") +
    '</span><p class="note">最近更新 ' +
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
          esc(e.type || e.title || "事件") +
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
    "</div>"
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
    dateMode: "common",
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
  let refreshVersion = 0,
    watchVersion = 0,
    refreshing = false,
    paused = false;
  const el = (id) => doc.getElementById(id);
  const headers = () => (token ? { Authorization: "Bearer " + token } : {});
  async function read(url) {
    const response = await fetcher(url, {
      headers: headers(),
      cache: "no-store",
      credentials: "omit",
    });
    if (!response.ok)
      throw new Error(
        response.status === 401 || response.status === 403
          ? "访问未授权，请使用带有有效 token 的入口链接。"
          : "读取失败（HTTP " + response.status + "）",
      );
    return response.json();
  }
  function render() {
    el("views").innerHTML = Object.entries(VIEWS)
      .map(([id, label]) =>
        button(
          label,
          'data-view="' +
            id +
            '" aria-current="' +
            (id === state.view ? "page" : "false") +
            '"',
        ),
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
            '<div class="team-row">' +
            button(
              t.name || t.id,
              'class="team ' +
                (state.teamId === t.id ? "active" : "") +
                '" data-team="' +
                esc(t.id) +
                '"',
            ) +
            (managerUrl(t.managerThreadId)
              ? '<a class="shortcut" aria-label="打开 ' +
                esc(t.name || t.id) +
                ' Manager" href="' +
                esc(managerUrl(t.managerThreadId)) +
                '">↗</a>'
              : "") +
            "</div>",
        )
        .join("");
    const showExecution = state.view !== "overview" || state.executionDetails;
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
    el("all-dates")?.classList.toggle("active", state.dateMode === "all");
    el("stamp").textContent = "数据截至 " + formatTime(state.data.asOf);
    el("content").innerHTML =
      state.view === "overview"
        ? renderOverview(state.data, state, state)
        : state.view === "timeline"
          ? renderTimeline(state.data, state, state)
          : state.view === "watchdog"
            ? renderWatchdog(state.watchdog, state, state)
            : renderMetrics(state.data, state, state, state.view);
  }
  async function watchdog() {
    const version = ++watchVersion;
    state.watchdog = null;
    render();
    try {
      const query = new URLSearchParams();
      if (state.teamId) query.set("teamId", state.teamId);
      if (state.taskId) query.set("taskId", state.taskId);
      const data = await read("/api/workbench/watchdog?" + query);
      if (version !== watchVersion) return;
      state.watchdog = data;
      render();
    } catch (error) {
      if (version !== watchVersion) return;
      state.watchdog = { message: error.message };
      render();
    }
  }
  async function refresh() {
    if (refreshing) return;
    refreshing = true;
    const version = ++refreshVersion;
    el("refresh").disabled = true;
    el("notice").textContent = "正在刷新只读快照…";
    try {
      const data = await read("/api/workbench");
      if (version !== refreshVersion) return;
      if (!Array.isArray(data.teams))
        throw new Error("快照格式无效：未提供团队列表");
      state.data = data;
      if (dateInitialized && state.dateMode === "common") {
        const r = commonCompletedRange(data, state.teamId);
        state.from = r?.from ?? "";
        state.to = r?.to ?? "";
      }
      if (!dateInitialized) {
        const range = commonCompletedRange(data, state.teamId);
        state.from = range?.from ?? "";
        state.to = range?.to ?? "";
        state.date = "";
        dateInitialized = true;
      }
      if (state.teamId && !data.teams.some((t) => t.id === state.teamId)) {
        state.teamId = "";
        state.taskId = "";
      }
      if (
        state.taskId &&
        !scopedTasks(data, { teamId: state.teamId }).some(
          (t) => t.id === state.taskId,
        )
      )
        state.taskId = "";
      el("notice").textContent = data.teams.some((t) => t.available === false)
        ? "部分团队数据不可用；当前仍展示其余团队的只读快照。"
        : "已读取快照 · " + data.teams.length + " 个团队";
      render();
      if (state.view === "watchdog") await watchdog();
    } catch (error) {
      if (version !== refreshVersion) return;
      el("notice").textContent = error.message + " 保留上次成功读取的快照。";
    } finally {
      refreshing = false;
      if (version === refreshVersion) el("refresh").disabled = false;
    }
  }
  function changed() {
    if (state.dateMode === "common") {
      const r = commonCompletedRange(state.data, state.teamId);
      state.from = r?.from ?? "";
      state.to = r?.to ?? "";
      state.date = "";
    }
    state.page = 1;
    state.spanPage = 1;
    render();
    if (state.view === "watchdog") void watchdog();
  }
  doc.addEventListener("click", (event) => {
    const b = event.target.closest("button");
    if (!b || b.disabled) return;
    const d = b.dataset;
    if (d.executionTeam !== undefined) {
      state.teamId = d.executionTeam;
      state.taskId = "";
      state.executionDetails = true;
      state.view = "overview";
      changed();
    } else if (d.goalOverview !== undefined) {
      state.executionDetails = false;
      state.taskId = "";
      changed();
    } else if (d.view) {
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
    Object.assign(state, { teamId: "", taskId: "", role: "", date: "" });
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
    destroy() {
      if (timer) globalThis.clearInterval(timer);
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
    '<div class="heading"><h2>跨团队任务时间线</h2><span class="note">最新事件在前 · 相邻节点间隔按同一任务计算</span></div><div class="workspace"><div><div class="card">' +
    (p.rows.length
      ? table(
          ["时间", "任务 / 团队", "业务节点", "距上一节点"],
          p.rows.map((e) => [
            esc(formatTime(e.at)),
            taskLink(e.task.teamId, e.task.id, e.task.title) +
              "<br>" +
              teamLink(e.task.teamId, e.task.teamName),
            esc(e.type),
            e.previousType
              ? esc(e.previousType) +
                " → " +
                esc(e.type) +
                "<br>" +
                duration(e.durationMs)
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
  const groups = groupMetrics(rows, key, field),
    max = Math.max(1, ...groups.map((g) => g.value ?? 0));
  return (
    '<section class="card bars-card"><h3>' +
    esc(title) +
    "</h3>" +
    (groups.length
      ? groups
          .map(
            (g) =>
              '<div class="barline"><span>' +
              (key === "teamId" ? teamLink(g.id, g.label) : esc(g.label)) +
              "</span>" +
              (g.value === null
                ? '<span class="note">未观测</span>'
                : '<meter min="0" max="' +
                  max +
                  '" value="' +
                  g.value +
                  '" aria-label="' +
                  esc(g.label) +
                  " " +
                  number(g.value) +
                  '"></meter>') +
              "<strong>" +
              number(g.value) +
              "</strong></div>",
          )
          .join("")
      : empty("当前范围没有可展示的记录")) +
    "</section>"
  );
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
    mainField = fields[0][0];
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
    '<div class="heading"><h2>' +
    VIEWS[kind] +
    '</h2><span class="note">' +
    (scope.date
      ? esc(scope.date)
      : scope.from
        ? esc(scope.from) + " 至 " + esc(scope.to)
        : scope.dateMode === "common"
          ? "无共同完整区间"
          : "全部已记录日期") +
    ' · 北京时间</span></div><p class="note">' +
    (scope.dateMode === "common" && !scope.from
      ? "各队没有共同的完整日区间；请选择单队、某天或全记录。"
      : "完整区间仅指已结束的共同日历日期，不代表采集完整。") +
    "仅统计已观测记录，覆盖完整性未证实。" +
    (tasksMissing ? "无任务归属记录标为未知，不分摊到具体任务。" : "") +
    (missingTeams.length
      ? " " + missingTeams.length + " 个团队尚无可用指标。"
      : "") +
    '</p><div class="kpis">' +
    fields
      .map(([field, title]) => {
        const total = metricSummary(rows, field);
        return (
          '<div class="card kpi"><span>' +
          esc(title) +
          "</span><strong>" +
          number(total.known) +
          "</strong><small>" +
          total.records +
          " 条有值 · " +
          total.missing +
          " 条缺失</small></div>"
        );
      })
      .join("") +
    '</div><div class="charts">' +
    bars(rows, "teamId", mainField, "按团队") +
    bars(rows, "role", mainField, "按角色") +
    (kind === "mcp" ? bars(rows, "reason", mainField, "按调用原因") : "") +
    '</div><div class="heading"><h2>每日记录</h2><span class="note">日期 / 团队 / 角色</span></div><div class="card">' +
    (p.rows.length
      ? table(
          ["团队", "日期", "角色", "任务归属", ...fields.map((f) => f[1])],
          p.rows.map((r) => [
            teamLink(r.teamId, r.teamName),
            esc(r.date ?? "未知日期"),
            esc(r.role),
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
function goalCard(goal) {
  const p = goalProgress(goal);
  return (
    '<article class="goal"><div class="goal-top"><h3>' +
    esc(goal.title ?? goal.originalGoal ?? "未命名用户目标") +
    '</h3><span class="badge">' +
    esc(STATUSES[goal.status] ?? goal.status ?? "状态未知") +
    '</span></div><p class="note report-time">汇报于 ' +
    esc(formatTime(goal.updatedAt)) +
    (goal.stateAdvanced ||
    goal.contentFreshness === "state-advanced" ||
    goal.stale
      ? " · 台账已有更新，计数按最新台账"
      : "") +
    '</p><p class="goal-intent">' +
    esc(goal.userRequest ?? goal.originalGoal ?? goal.summary ?? "") +
    '</p><div class="goal-numbers"><strong>' +
    number(p.accepted) +
    " <small>已验收</small></strong><span>/ " +
    number(p.included) +
    " 已纳入</span><span>" +
    number(p.cancelled) +
    " 已取消</span><b>" +
    (p.percentage === null ? "进度未知" : p.percentage + "%") +
    '</b></div><p class="note">比例 = 已验收 ÷（已纳入 − 已取消）；仅为执行子项台账进度，不代表业务质量。</p><div class="goal-columns"><section><h4>最近工作 / 已完成</h4>' +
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
    "</article>"
  );
}
export function renderOverview(data, scope, state) {
  if (state.executionDetails)
    return (
      '<div class="heading">' +
      button("← 返回用户目标", 'data-goal-overview="true"') +
      "<h2>执行明细</h2></div>" +
      renderExecutionDetails(data, scope, state)
    );
  const teams = array(data.teams).filter(
    (t) => !scope.teamId || t.id === scope.teamId,
  );
  return (
    renderGoalDecisions(teams) +
    '<div class="heading"><h2>我的团队在推进什么</h2><span class="note">以 Manager 面向用户维护的目标与汇报为准</span></div><div class="team-goals">' +
    teams
      .map((team) => {
        const report = team.managerReport ?? team.managerGoals ?? {},
          allGoals = array(team.goals ?? report.goals),
          goals = allGoals.filter(isCurrentGoal).sort(goalPriority),
          rounds = (
            Array.isArray(team.rounds)
              ? team.rounds
              : [
                  ...array(team.rounds?.open),
                  ...array(team.rounds?.recentClosed),
                ]
          ).map((r) => ({
            ...r,
            _latestAt: Math.max(
              timeValue(r.openedAt),
              timeValue(r.closedAt),
              ...array(team.tasks)
                .filter(
                  (t) => t.roundId === r.id || array(r.taskIds).includes(t.id),
                )
                .map((t) => timeValue(t.updatedAt)),
            ),
            _needsUser: array(team.tasks).some(
              (t) => t.roundId === r.id && t.blocker?.needsUser,
            ),
            _blocked: array(team.tasks).some(
              (t) => t.roundId === r.id && t.blocker,
            ),
          })),
          history = [
            ...allGoals.filter((g) => !isCurrentGoal(g)),
            ...array(team.goalReports ?? report.history),
          ];
        return (
          '<section class="card team-goal"><header><div><h2>' +
          esc(team.name ?? team.id) +
          '</h2><p class="note">' +
          (goals.length
            ? goals.length + " 个用户目标"
            : report.status === "unavailable"
              ? "目标汇报暂不可用"
              : history.length
                ? "仅有较早目标汇报"
                : "未收到 Manager 目标汇报") +
          "</p></div>" +
          managerLink(team.managerThreadId) +
          "</header>" +
          (team.available === false
            ? empty("团队台账当前不可用；目标和进展均未知")
            : goals.length
              ? goals.slice(0, 2).map(goalCard).join("") +
                (goals.length > 2
                  ? '<details class="old-reports"><summary>更多用户目标（' +
                    (goals.length - 2) +
                    "）</summary>" +
                    goals.slice(2).map(goalCard).join("") +
                    "</details>"
                  : "")
              : '<div class="round-fallback"><p class="fallback-label">台账轮次 · 并非用户原始目标</p><p class="fallback-status note">执行台账：' +
                array(team.tasks).filter((t) => t.status === "executing")
                  .length +
                " 项执行中 · " +
                array(team.tasks).filter((t) => t.status === "approved")
                  .length +
                " 项已验收。<br>卡点与是否需要我决定：未知，尚无当前 Manager 汇报。</p>" +
                (rounds.length
                  ? renderRoundSummaries(rounds)
                  : empty(
                      "未提供轮次级进展。请由 Manager 维护用户原始目标；不从执行任务名称推断。",
                    )) +
                "</div>") +
          (history.length
            ? '<details class="old-reports"><summary>历史目标汇报（' +
              history.length +
              "）</summary>" +
              history
                .slice()
                .sort(
                  (a, b) =>
                    timeValue(b.at ?? b.updatedAt) -
                    timeValue(a.at ?? a.updatedAt),
                )
                .map(
                  (report) =>
                    "<article><h3>" +
                    esc(report.title ?? report.goalTitle ?? "目标汇报") +
                    '</h3><p class="note">旧汇报，需由 Manager 核实当前进展</p>' +
                    goalCard(report) +
                    "</article>",
                )
                .join("") +
              "</details>"
            : "") +
          '<div class="team-goal-actions">' +
          button("查看执行明细", 'data-execution-team="' + esc(team.id) + '"') +
          button(
            "任务时间线",
            'data-view="timeline" data-team="' + esc(team.id) + '"',
          ) +
          "</div></section>"
        );
      })
      .join("") +
    '</div><p class="note">已纳入：当前明确关联的执行子项（包含已取消项）；已验收：Manager 已确认通过的子项；已取消：明确从执行范围移出的子项。跨轮次目标按明确关联统计，不按任务名称自动合并。</p>'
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
    Number(array(b.decisions).length > 0) -
      Number(array(a.decisions).length > 0) ||
    Number(array(b.blockers).length > 0) -
      Number(array(a.blockers).length > 0) ||
    timeValue(b.updatedAt) - timeValue(a.updatedAt) ||
    String(a.id).localeCompare(String(b.id))
  );
}
function renderGoalDecisions(teams) {
  const items = teams.flatMap((team) =>
    array(team.goals ?? team.managerReport?.goals ?? team.managerGoals?.goals)
      .filter(isCurrentGoal)
      .flatMap((goal) =>
        array(goal.decisions).map((text) => ({
          team: team.name,
          title: goal.title,
          text,
          at: goal.updatedAt,
          stale:
            goal.stateAdvanced ||
            goal.contentFreshness === "state-advanced" ||
            goal.stale,
        })),
      ),
  );
  return items.length
    ? '<section class="decision goal-decisions"><h2>' +
        items.length +
        " 项需要我决定</h2><ul>" +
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
              "</small></li>",
          )
          .join("") +
        "</ul></section>"
    : "";
}
