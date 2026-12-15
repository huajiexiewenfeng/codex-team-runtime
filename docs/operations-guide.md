# Codex Team Runtime 操作手册

[返回首页](../README.md) · [身份与召回](#长期角色记忆与召回) · [任务状态](#任务闭环与忙碌保护) · [本机总工作台](#本机总工作台)

本页供已安装的团队查询操作细节。命令以仓库或已安装的 Runtime 根目录为起点。首次体验和安装请从[首页](../README.md)开始。

## 总体架构

![Manager Session Runtime 总体架构：团队角色协作，Python MCP 与 Registry 身份记忆，Node 业务状态，以及 Codex 宿主和只读 HTML](assets/runtime-architecture-20260910.png)

图为当前设计概览，分组表示职责而非部署机器；连线不构成完整执行时序。用户仍可直接与 Manager 或 Worker 沟通。Node 的身份校验通过 Python 只读 exporter 完成；state 到 HTML 表示经运行层读取并派生视图，可用于离线导出或最新工作台。

| 层 | 组成 | 职责 |
| --- | --- | --- |
| 协作契约 | `manager-session` Skill / references | 全员召回、角色边界、委派、占用保护、回报与验收约定 |
| 身份与角色记忆 | Python Team Context MCP / Team Registry | 确定性身份访问、正式名册、精确 leader、规则版本、入队确认 |
| 业务运行层 | Node.js CLI / 状态机 / `state.json` | 轮次、任务、队列、提交、验收、历史与审计 |
| 宿主执行与展示 | Codex 原生工具 / 派生 HTML | 宿主执行真实任务与消息操作；页面只读展示 |

**模型负责判断，代码负责校验已编码的不变量，宿主负责真实动作。**

已链接团队的当前身份以 Registry 为权威；Node 维护业务历史并读取经校验的成员投影。宿主实际状态以原生工具证据为准，HTML 不拥有第二份可写状态。裸 `state.json` 内的成员缓存不一定是最新身份，应通过正式读取入口查询。

详细说明：[总体架构设计](design/manager-session-runtime-architecture.md) · [长期角色记忆与召回](design/long-term-role-memory-and-recall.md)。

## PDC 与团队协作场景

![PDC 与 codex-team-runtime 组合：两个独立业务项目分别维护项目知识和团队，每个团队由 Liaison、Manager 与多个 Worker 协作，并在各自代码仓库工作](assets/pdc-team-business-projects-20260911.png)

这张图描述 PDC 与 `codex-team-runtime` 的实际组合场景，不是必须依次调用的处理流水线，也不新增跨团队 Manager。

- **PDC 提供项目知识与范围**：独立业务项目 A、B 分别维护自己的 `.llm-wiki` 与项目图谱，默认不互读、不互写；单个业务项目内部可以包含多个代码仓库。
- **Team 负责执行与验收**：各自的 Manager 根据项目证据拆分任务，安排 Worker 到对应工作区开发；Liaison 负责沟通与进度解释。初始一个 Worker 是最小配置，不是数量上限。
- **复用能力，不混合状态**：两边使用同一套协作软件，但按 `teamId` 维护各自的身份和任务，互不接管调度与验收。这是工作流边界，不代表操作系统或文件访问权限的安全隔离。
- **PDC 是可选增强**：没有 PDC / Base Graph 时，团队仍能依据需求、文档和源码完成拆分、开发与验收，不要求先安装 PDC 或初始化 Wiki。

具体规则见 [项目感知分派与可选 PDC 集成](../skills/manager-session/references/project-dispatch.md)。

## 角色分工

| 角色 | 主要职责 | 边界 |
| --- | --- | --- |
| 用户 | 目标、范围、重大取舍、授权与必要的人工作业验收 | 可直接进入成员任务交流；直接消息仍可能干扰正在执行的工作 |
| Manager | 需求确认、拆解派发、成员登记、协调、监督、返工与独立验收 | 默认委派实现；不能代 Worker submit，不把完成声明当作已验收 |
| Liaison | 日常沟通、只读进度解释、问题讨论、转交已确认决定 | 不派工、不指挥 Worker、不代验收；工作关闭后停止普通进度汇报 |
| Worker | 在明确范围与文件所有权内实现、测试、构建或部署，提供证据并回报 | 不扩大授权，不自行更换 leader，交付前恢复自身团队身份 |
| 临时 Subagent | 有界探索、实现或审查辅助 | 不因继承上下文成为正式成员，不冒用父任务身份 |

用户可直接与 Manager 定方案，也可以通过 Liaison 了解进度。拆分窗口旨在减少干扰，不保证所有交互绝不打断。“已转交”“已收到”“已执行”必须分别核对；前台收件与续办见 [E05 契约](manager-inbox.md)，是否启用以实际团队模式为准，不能把持久入队当作已经执行。

## 长期角色记忆与召回

Skill 是按需加载的规则，不是持久数据库。MCP 提供独立记忆入口，确定性 Python 代码维护 Team Registry，不调用 LLM，不依赖 AGC、hook 或定时轮询。

`team_context.read({host_id, thread_id})` 按**当前独立任务经核对的精确身份**返回自己、team、leader、版本化职责和入队状态。active Manager 额外获得正式名册；已链接团队还能恢复原 state、runtime 与 Python 定位。

- `active`：恢复角色，随后核对接入、当前工作与授权；不代表宿主在线或空闲。
- `null`：未登记，不自动注册；普通工作照常，已知团队先找回原定位。
- `inactive`：已退出，不从旧摘要重新恢复角色。
- 错误或不可用：暂停受影响的角色操作，不当作 null，不创建空表或绕回旧身份权威。

**全员使用同一契约**：首次入队、前台续接或上下文丢失、身份/规则冲突，以及交付、接收、验收前进行召回；其他协调动作在上下文缺失或过时时恢复。不在每次文件读写前重复调用。

角色记忆不等于任务记忆：先恢复“我是谁、向谁负责”，再从原业务状态和 brief 恢复“当前获授权做什么”。工具描述可能仍进入其他对话目录，未登记返回 null 不等于零 prompt 开销。

> 持久记忆可恢复，不等于 Agent 必然主动想起。当前没有强制注入或自动触发保证，自然召回率是下一阶段的重点指标。

## 成员登记与业务准入

1. 用户授权启用团队或加入正式成员，Manager 核对原生 host/thread 身份与授权。
2. Manager 维护团队及成员登记；Worker/Liaison 不自行注册或选择 leader，Liaison 还需本人同意。
3. 每位成员在自己的任务加载共同规则并 read，回传 `onboardingReceipt` 和职责理解。
4. Manager 核对真实回复来源并 `confirm_ready`；Manager 自己也需本人 read/确认。
5. 复读当前状态，再检查工作授权、成员占用、FIFO、宿主状态和投递条件。

**registered ≠ ready ≠ 工作授权。** 回执不是身份认证、理解能力或未来召回证明；`dispatchAllowed=false` 表示 context read 不授予或执行派工，并不需要将它改为 true。

未链接团队为 `not-connected`，只提供身份上下文；已链接为 `connected`，仍需通过业务准入；`migration-pending` 阻止普通业务操作。新成员不会自动加入旧轮次。

## 任务闭环与忙碌保护

主路径是 `queued → executing → submitted → reviewing → approved`。审查可进入 `rework → submitted`；仅未启动的 queued 任务可以明确取消为 `cancelled`。执行、提交、审查和返工阶段可阻塞，恢复遵循原状态记录。

- Worker 本人持久化 submit 后，准备并核对通知，再通过获授权的原生消息向精确 Manager 回报。
- Manager 接收提交并核对实际证据，独立验收或要求返工。通知准备不等于已发送，原生最终回答不等于已验收。
- 未验收任务持续占用 Worker。Manager 接管的独立新需求进入持久 FIFO 队列，不发送“做完后顺便做任务2”来代替排队。
- 原生 idle、相同技术领域或紧急程度都不自动释放占用；当前任务的窄范围澄清与返工不等于独立新需求。
- 投递结果 unknown 时保留占用并对账。只有确认未送达且不会迟到，才能领取新的发送尝试；不盲重发、不换 ID 绕过。

完成轮次不退出长期角色；角色退出也不等于停止、取消或归档原生 Worker。详见 [运行层接口](runtime-usage.md)、[投递恢复契约](../skills/manager-session/references/delivery-recovery.md)。

### 临时插活与动态池

独立请求先查[Worker 当前占用](../skills/manager-session/references/operations.md)。只有 Manager 接管并登记的请求才能声称已排队。

动态池规则见 [Manager 动态池指南](../skills/manager-session/references/dynamic-pool.md)。扩容前由已登记的 Manager 查询 `pool_status`，核对本队名额、绑定与就绪状态。如果服务不支持查询，继续使用现有成员，分批完成。

例如上限为 10，已登记 7 名动态 Worker，其中 2 名可用，另有 1 个待注册预留。现在要处理 6 段互相独立的素材，首批最多安排 4 段，复用 2 人并新增 2 人。其余 2 段等成员释放后再处理。

## Watchdog：待审与阻塞提醒

Worker 已正式提交而 Manager 空闲时，独立运行的 Watchdog 可以检查台账并按配置提醒。正常巡检不调用模型，Worker 无需另写进度报告。

- **何时提醒：** 接入后只监控新登记的任务，不追补旧任务。开放轮次中，任务保持 `submitted` 或 `blocked` 满 30 分钟仍未处理，下一次巡检会记录异常。只有已验证提醒通道的团队才会向对应 Manager 排队发送提醒；仅观察模式不会发送。
- **谁来验收：** Watchdog 不派工、不打断 Worker、不自动批准。提醒入队不等于送达；程序按回执核对，结果未知时不盲目重发。Manager 收到提醒后仍要检查提交物，决定通过或返工。
- **如何接入：** 团队开关默认开启，不代表后台进程已启动。需显式登记目标团队并启动巡检服务。从 Runtime 目录运行 `node src/cli.mjs watchdog-status <state.json>` 查看团队状态；开关和后台进程管理见 [Watchdog Skill](../skills/watchdog/SKILL.md) 和[部署说明](watchdog-background-production-20261116.md)。

**已验证的边界：** 在一次隔离实测中，已加载的 Manager 空闲后 Worker 才提交，且普通通知未发送。Watchdog 在提交后 **30 分 2 秒**发现异常，只提醒一次；Manager 被唤醒，独立复核并批准。这个结果不覆盖 Worker 只在聊天里说“等验收”却没有正式提交，也不保证唤醒未加载的 Manager。

## 监督与汇报：默认无定时器

默认推进来自 Worker 完成/阻塞通知、用户主动续接与查询。Manager 进行前台有界检查，Liaison 从可信快照解释进度，不为每次询问唤醒团队。下文的定时器指会话定时汇报，与 Watchdog 的程序巡检是两套机制；启用 Watchdog 不会开启定时汇报。

定时器默认关闭；启用必须由人确认固定窗口，**最多24小时，续期再次确认**。没有已验证的宿主到期停止能力时不启用。新任务、新轮次、角色恢复或“继续”都不自动恢复定时器。5/15分钟仅是获授权后可选节奏。

相关工作关闭后停止普通进度汇报，保留历史问答与角色；停止汇报、静音、角色退出和取消执行是不同操作。[汇报账本](reporting-usage.md) 记录操作及未知结果，不等于真实调度器或原生送达证据。

## 模型策略与 Skill 组合

- Manager 的模型与强度由用户指定，保留用户配置。
- 默认模型和强度统一维护在 [model-policy.json](../skills/manager-session/config/model-policy.json)，不再散落在多份说明中；复用成员不擅自改模型。临时 Subagent 不超过直接父 Agent 的模型等级。
- 可要求 Skill“查询模型配置”或“修改 Worker / subagent 的默认模型与强度”，由 [配置入口](../skills/manager-session/references/model-configuration.md) 查询、定点修改并校验。`node skills/manager-session/scripts/model-policy.mjs show` 可只读查看配置。
- 查询脚本确定性校验配置并计算默认模型选择；实际模型仍由宿主执行，不拦截原生调用，也不证明会话已使用该模型。
- 同一受管工作只有一个调度与最终验收所有者。PDC 可提供项目知识与阶段方法，不隐式接管既有团队。
- `task-dispatch` 保留投递即止语义；`project-task-dispatch` 有自己的控制状态。本契约下需用户明确选择，遇到已有所有者先确认非重叠范围或交接。
- 本项目不依赖修改其他 Skill，不保证外部 Skill 自动遵守契约，也未实现跨运行层自动迁移。

成员命名采用 `角色-项目简称-任务主题`；长期 Manager/Liaison 可省略主题。名称帮助识别，不能代替精确 host/thread 绑定。

## 单团队看板与离线指标

需要可信运行代码与 Node.js 22+；MCP 需要 Python 3.10+ 及官方 MCP Python SDK。单独复制 Skill 不会携带运行层。

先体验不接入真实团队的离线演示：

```text
node src/cli.mjs demo artifacts/demo
```

输出目录必须是新目录，示例明确标记模拟来源，不连接真实任务或自动化。已有可信状态可导出只读工作台：

```text
node src/cli.mjs dashboard <state.json> <新输出目录> [asOf] [--codex-links]
```

统一团队工作台入口：任务进度自动同步；指标统计按需读取绑定的日报快照（内部保留 Token / MCP 页签）。缺失指标不按零处理；任务同步不会自动采集 Token。见 [统一入口说明](dashboard-portal.md)。

```text
node src/cli.mjs dashboard-serve <state.json> [--port <0..65535>] [--codex-links] [--metrics-report <report.json>]
```

打开返回的完整启动链接，页面可见时每 5 秒检查，隐藏 / 暂停 / 关闭后停止请求。服务只监听本机，Ctrl+C 停止；不启用 Agent 定时器、不消耗 Agent Token。Registry 链接团队需配置匹配的 Python 读取环境。旧静态页面不会自行变成最新页；职责、凭据与停止方法见 [最新工作台与历史快照](live-dashboard.md)。

单页可用 `snapshot <state.json> <新输出目录> [asOf] [roundId]`。工作台支持总览、历史轮次、任务筛选、成员、历时与证据展开；对话链接需显式启用，仅为本机兼容入口，不保证跨主机定位。历时包含排队、等待与审查，不等于模型计算耗时。

已有明确授权、明确指定的单个 Codex JSONL 来源时，可用离线 Team Metrics 导入与导出：

```text
node src/cli.mjs metrics-import <ledger.json> <source.json> <new-ledger.json>
node src/cli.mjs metrics <state.json> <ledger.json> [asOf]
node src/cli.mjs metrics-export <state.json> <ledger.json> <新输出目录> [asOf]
```

来源必须是普通文件；分块逐行导入，64 MiB 为单行保护上限，不限制整个长期日志的总大小。v2 账本保留脱敏活动元数据，兼容 v1；离线报告可从输入/非缓存输入/输出排行下钻来源行、工具结果体积、压缩节点与重复候选。原生响应与 Token 通知唯一匹配时标注 `counter-match`，不把关联当作因果，也不把 `net` 当作账单。不扫描目录、自动接入其他任务或保存对话正文。格式、合成样例与安全边界见 [Team Metrics 使用说明](team-metrics.md)。

团队接入从 [manager-session Skill](../skills/manager-session/SKILL.md) 和 [MCP 使用说明](team-context.md) 开始。读取 Skill 不激活角色，不授权安装、创建任务或定时器。

长期使用应安装稳定、同版本的非 editable Python 环境、Node companion 与 Skill，将 Registry/state 与代码分开。更新保留原数据路径，不复制第二份团队；安装完成后仍需逐任务确认 MCP 已加载新版。

旧团队由**原 Manager 获授权后显式迁入**，保留正式名册、备份与业务历史，迁入后全员本人重新确认。不自动扫描历史协作者、恢复旧任务或启动定时器。未链接 legacy 的 `start/attach/resume` 仍有其限定用途；不能用旧身份写入绕过已链接 Registry 的错误。

## 本机总工作台

运行 `node src/cli.mjs workbench-serve <manifest.json> [--port N]`，打开终端输出的本机 URL。URL fragment 是本次服务随机访问凭证；服务关闭后失效。仅监听 127.0.0.1，所有 API 需要 Bearer 凭证，只支持 GET。

可信本地 manifest 示例（路径相对 manifest 所在目录）：

```json
{
  "schemaVersion": 1,
  "teams": [
    {"teamId": "demo-team", "name": "示例团队", "statePath": "state.json", "metricsReportPath": "daily/report.json", "timelineIndexPath": "timeline/index.json"}
  ]
}
```

`metricsReportPath`、`timelineIndexPath`、顶层 `controlRoot` 均可省略；Registry v2 团队可通过顶层 `pythonExecutable` 或环境变量 `CODEX_TEAM_CONTEXT_PYTHON` 指定现有 runtime Python。使用正式 runtime 与 Registry 只读投影，不修改团队。manifest 是启动时固定的可信配置；每次 API 请求重读持久状态与绑定报告，单队失败不会替换成其他团队，也不保留旧快照冒充当前数据。更改 manifest 后重启服务。

日报复用原 dashboard 绑定的 `report.json`，保留按天/角色 Token、已观测 MCP、原因及结果；未知与未归属保持 null / explicit-only，不按任务负责人分摊。只接受日报 teamId 与当前团队一致的报告。时间线索引 schemaVersion:1、teamId、reports:[{taskId,path}] 复用已有格式，仅展示已归档观测区间与未归因间隔，不采集聊天或日志。辅助源出错时任务状态仍可用。

本地启动器可 `import {startTeamWorkbench} from "./src/team-workbench-server.mjs"` 并调用 `await startTeamWorkbench({manifestPath,port})`，返回 `{url,origin,close}`；`await close()` 关闭服务。API 详细白名单字段见 [TEAM-WORKBENCH-API.md](../TEAM-WORKBENCH-API.md)。Watchdog 页面读取专用只读投影，不执行 status/check 或修复动作。

纯夹具验收：运行 `node src/cli.mjs workbench-serve examples/team-workbench/manifest.json --port 0`。示例包含一个正常团队与一个缺数据团队，均不关联真实工作记录。

Manager 首页汇报：每队可配置独立的 `managerReportPath`。在原 Manager 会话既有目标变化、阻塞/解除与验收检查点，使用 `node src/cli.mjs workbench-report <manifest.json> <request.json>` 按目标 upsert；完整 JSON、caller 核对和归组口径见 [Manager 汇报说明](team-workbench-manager-report.md)。页面没有有效汇报时显示明确标注的真实 open/最近 closed 轮次，不编造用户原话或目标完成率。

## 从桌面打开「我的团队总工作台」

**双击「我的团队总工作台」会按需启动后端，然后打开浏览器。** 在 Windows 上配置好团队清单和桌面快捷方式后，就可以从同一个入口查看各团队正在推进的目标、最近完成的工作和当前卡点。

启动器会先核验已有的本机工作台服务。服务正在运行时直接复用；需要启动时，在后台启动 Node.js，等身份校验通过后再打开页面。关闭浏览器标签页后，后台服务可以继续运行。端口可能随重启变化，日常从桌面快捷方式进入即可。

首页按团队逐个显示已核实的进度。刷新期间保留当前选择，尚未读到的团队显示为待核实。任务时间线、Token 使用量、MCP 调用和 Watchdog 统计仍可按需查看。

[Windows 启动脚本](../scripts/Open-TeamWorkbench.ps1) · [加载机制与实测](team-workbench-loading.md)

单团队视图的固定来源配置见 [Dashboard v2](dashboard-ui-v2.md)。如需在 Windows 登录时恢复后台服务，请查看[安装、注册与禁用](watchdog-login-recovery.md)。

## 设计和历史验证

- [协作优化设计总索引](design/optimization-designs.md)：近期方案、前序 E03/E04/E05、实现状态与共同验收边界。
- [Manager 新旧入口统一](design/manager-entry-unification-20261106.md)：receive/decision 流程图、三处规则修改及兼容回退。

- [轻量 RSI 闭环方案](design/team-rsi-lightweight-20261029.md)：用户确认后的个人使用口径，含流程图、安装试用与暂停回退边界。

- [优化说明与本地观测](optimization/README.md)：持续优化索引，区分已合并基础、本地候选、业务采用与待验证收益。
- [总体架构设计](design/manager-session-runtime-architecture.md)：分层、权威、全员召回、任务闭环、迁入与安全边界。
- [长期角色记忆与召回](design/long-term-role-memory-and-recall.md)：问题、MCP 选择、恢复节点与自然召回验证。
- [E05 Manager 收件与续办设计稿](design/e05-manager-inbox-runtime.md)：保留 U12 历史设计；已实现接口与启用边界以现行契约为准。
- [E05 源码使用契约](manager-inbox.md)：U13 核心/CLI/MCP，显式启用、前台续办与失败边界；默认未启用，不代表全局安装或真实 Agent 灰度。
- [运行层使用说明](runtime-usage.md) / [MCP 接口](team-context.md) / [汇报账本](reporting-usage.md)。
- [Team Metrics 使用说明](team-metrics.md) / [观测设计口径](design/team-metrics.md) / [消耗原因与证据链](design/team-metrics-explain.md)。
- [只读工作台设计](design/dashboard.md)。
- [固件升级团队案例](examples/firmware-upgrade-case-study.md)：脱敏的跨项目协作复盘，展示任务拆分、返工、验收分层与 Dashboard 指标边界。
- [原始设计草案](design/manager-session.md) / [V1 范围与验证门槛](v1-scope.md)：保留阶段性设计与验收上下文。
- [Registry cutover 说明](team-registry-cutover.md) / [迁入验证](team-registry-cutover-validation.md)：历史团队迁入流程与证据边界。
