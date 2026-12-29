# Codex Team Runtime

> **personal-mac · 个人 Mac 开发分支**
> 本分支的长期目标、主动建议和反馈复看仅供受控前台按需调用。检出分支不会安装、部署或启用后台任务。下方发布版安装与升级说明不用于启用这些实验能力。

首次体验请在独立的 `personal-mac` 检出目录运行 `git branch --show-current` 确认分支。已有 Python 3.10+ 与 Node.js 22+ 时，直接运行 `python3 -IBS examples/initiative_demo.py`。示例使用临时合成团队，无需凭据。详见[试用步骤与权限边界](examples/initiative.md)。个人配置、Wiki、凭据及运行数据请放在仓库外。

**让多个 Codex 会话一起交付一项任务。** 你和 Manager 定方案，Worker 分头执行，Manager 核对结果、安排返工并验收。下次打开对话，团队可以从已有记录找回分工和进度。

[角色职责与交接](docs/roles.md) · [验收示例](#三项测试都过了为什么还要返工) · [成员与模型用量](#成员与模型用量) · [工作台图集](docs/workbench-tour.md) · [离线体验](#离线体验) · [安装与升级](#安装与升级) · [第一次组队](#第一次组队) · [操作手册](docs/operations-guide.md) · [发布版本](https://github.com/huajiexiewenfeng/codex-team-runtime/releases)

需要自动更新用量日报时，可在本机[配置工作台增量刷新](docs/workbench-metrics-refresh.md)。默认关闭，配置文件和会话数据留在本机。

![一次退款功能迭代中，Manager 拆解任务，前端、后端、测试 Worker 并行执行，再交回同一位 Manager 独立验收。](docs/assets/team-flow.svg)

## 什么时候值得组队

假设你要给订单页增加退款功能。后端要定义退款状态，前端要展示处理中和失败原因，测试还要覆盖重复点击。几个会话可以同时工作，但必须有人决定接口、处理冲突、检查整个流程。

| 你关心的问题 | 团队怎样处理 |
| --- | --- |
| 谁可以改哪些文件？ | Manager 先确定接口、各自的修改范围和验收条件，再把可以独立推进的部分交给 Worker。 |
| Worker 说测完了，能合并吗？ | Worker 提交变更位置、测试结果和未覆盖项。Manager 检查重复点击是否只产生一笔退款，缺证据就补验或退回。 |
| 隔天继续，怎么知道还差什么？ | 成员从登记信息找回身份，再查原任务和验收记录。工作台区分执行中、受阻、待验收和已验收。 |

只想查一个接口、改一处文案，直接在普通对话里做就好。需要找回项目背景时，可以单独用 [Project Develop Copilot](https://github.com/huajiexiewenfeng/role-copilot-skills/tree/project-develop-copilot-v0.3.0/project-agent-copilot/project-develop-copilot)。

## 三项测试都过了，为什么还要返工？

订单页应该把零元退款显示为 `0`。Worker 提交了三个通过的测试，覆盖了金额缺失、空值和正数，唯独漏掉了用户反馈的零元退款。

Manager 用 `0` 单独验证，页面仍显示横线。**这次提交被退回**，Worker 需要修正显示逻辑，并补上零元退款的测试。

## 团队工作台

**五个团队同时推进，今天哪件事需要你决定？** 图里的退款功能已验收 9 项，还有 3 项。Manager 把需要你确认的范围放在最上方。点「打开 Manager」就能回到对应对话，决定首版是否支持部分退款。

[![工作概览展示五个团队的进度、退款功能的验收情况和一项待决定的问题](docs/assets/workbench/overview.png)](docs/workbench-tour.md)

### 成员与模型用量

**哪个团队用得最多，具体是哪位成员？** 在这组演示数据里，5 个团队共有 23 名成员。订单服务端占总 Token 的 31.7%。按团队和角色筛选，就能对比每位 Manager、Worker 和 Liaison 的每日趋势、净 Token 和缓存输入。

[![成员明细按总 Token 排序，展示每位成员的团队、角色、每日趋势和缓存输入](docs/assets/workbench/members.png)](docs/assets/workbench/members.png)

**哪些团队在用同一个模型？** 切到「模型用量」，同一批记录按 6 个模型汇总。示例中，5 个团队都在用 Atlas Pro，它占总 Token 的 48.5%。

[![模型用量展示六个模型的使用团队、每日趋势和 Token 明细](docs/assets/workbench/models.png)](docs/assets/workbench/models.png)

[查看六页完整图集](docs/workbench-tour.md) · [任务时间线](docs/workbench-tour.md#任务时间线) · [异常处理台账](docs/workbench-tour.md#watchdog-监控)

截图来自 `main` 分支，使用虚构的演示数据。配置好 [Windows 桌面入口](docs/team-workbench-loading.md) 后，**双击「我的团队总工作台」会按需启动后端，然后打开浏览器。**

## 离线体验

在仓库根目录运行以下命令。只需 **Node.js 22+**，无需配置 Codex 或连接真实团队。

```sh
node src/cli.mjs workbench-serve examples/team-workbench/manifest.json --port 0
```

1. 在本机打开终端打印的完整网址。链接含临时访问凭证，请勿分享。
2. 在「离线演示团队」选择「查看执行明细」，点开「审查与返工闭环」。你能看到第一次提交、返工、再次提交，任务仍在待验收。
3. 「缺数据隔离示例」故意缺少文件，用于演示一支团队的数据不可用时，其他团队仍可查看。用 `Ctrl+C` 停止服务。

![离线示例选中了「审查与返工闭环」，右侧列出两次提交、审查和返工记录](docs/assets/workbench-tasks.png)

*离线工作台实景。待验收表示 Worker 已提交，Manager 还没有批准。*

## 安装与升级

需要 Git、Node.js 22+、Python 3.11+，以及能提供独立会话和 MCP 工具的 Codex 环境。以下命令安装发布版 `v0.3.0`。如果已有可信的 Git 工作副本，在目标版本的仓库根目录执行最后一条命令即可。

```sh
git clone --branch v0.3.0 --depth 1 https://github.com/huajiexiewenfeng/codex-team-runtime.git
cd codex-team-runtime
python scripts/install-local.py
```

如果你的 Python 命令是 `python3`，请用 `python3 scripts/install-local.py`。若 Node 不在 PATH，传入 `--node` 和可执行文件绝对路径。

**运行前请了解影响范围。** [安装器](scripts/install-local.py)读取 Git 跟踪的文件，包括这些文件的本地修改。它创建独立运行目录和 Python 环境，配置 `team_context` MCP，安装 `manager-session` 和 Watchdog 包，并更新用户级 `hooks.json`。升级时保留原 Registry 路径和模型策略。请保留安装回执中的备份位置。

- 在 Codex 设置的 Hooks 页面或 CLI 的 `/hooks` 中审核 `Team Runtime: preserve recipient model and reasoning`。该规则覆盖本用户所有 `send_message_to_thread` 调用，包括团队外消息。信任后才能对直发路径强制过滤模型和推理参数。
- 重启 Codex 让已有 MCP 连接加载新版本。安装不会自动创建团队或启动日常派工。[Watchdog 后台服务](docs/watchdog-background-production-20261116.md)需要单独接入，已经运行的服务需按部署说明更新。

## 第一次组队

先在准备担任 Manager 的对话里发送下面这段话。**这一步会授权组队**，只想看看效果请用上面的离线示例。

> 使用 `$manager-session`，由当前会话担任 Manager。先核对是否已有团队，能复用就复用。首次组队按默认配置建立团队，确认每位成员就绪后告诉我分工。先不派业务任务。

默认最小团队有三个独立会话。你可以直接和 **Manager** 讨论方案。**Liaison** 负责解释进展、转交已确认的决定。**Worker** 在约定范围内实现和验证。登记后，每位成员要在自己的会话确认身份，由 Manager 核对就绪。详见[组队与恢复](skills/manager-session/references/activation.md)。

| 阶段 | 可以直接这样说 |
| --- | --- |
| 讨论 | “我们先讨论退款接口的幂等性，只给方案和待确认问题，先别派工。” |
| 执行 | “按刚才确认的契约实现。前后端分开做，保留旧客户端兼容性。你负责验收，先不发布。” |
| 续接 | “继续原来的退款任务。告诉我哪些已验收、哪些在等我决定，哪些还缺证据。” |

### 长期分工与临时并行

长期 Worker 可以一直负责同一模块。对相互独立的一批工作，例如把五段素材分别剪好再由 Manager 合片，在支持[动态 Worker 池](docs/operations-guide.md#临时插活与动态池)的版本中，Manager 优先复用合适的空闲成员，名额不足时分批执行。

- 动态成员也要正式登记和验收。默认名称如 `动态Worker-01-视频`，编号跨任务保留。每队 `maxDynamicWorkers` 默认 10，已登记的动态成员和未兑现的预留都占名额。完成一段工作后可以复用，退出和归档需另行处理。
- 可以把独立小修直接交给空闲 Worker。它先核对任务占用与冲突，符合条件就直接向你交付。原任务的补充要求仍由原 Manager 验收。窗口显示空闲时，台账上可能仍有待验收任务。

> **模型兼容性**　v0.3.0 适用于能区分角色、使用 MCP 工具并核对任务状态的 Codex 模型。动态池需要已接入的团队和支持 `pool_status` 的服务。旧环境可先用固定成员试运行，或保留 [v0.2.0](https://github.com/huajiexiewenfeng/codex-team-runtime/releases/tag/v0.2.0)。尚未逐型号验证。

## 运行机制

| 组件 | 保存或提供什么 |
| --- | --- |
| [manager-session](skills/manager-session/SKILL.md) | 规定何时组队、怎样分工、谁负责验收。 |
| [team_context MCP](docs/team-context.md) | 通过宿主和会话 ID 找回成员、上级和职责。未登记的会话不会自动加入。 |
| [Node.js 运行层](docs/runtime-usage.md) | 持久记录轮次、任务占用、提交和验收决定，供恢复时核对。 |
| [本机工作台](TEAM-WORKBENCH-API.md) | 只读展示已接入的团队状态。时间线和用量取决于已有数据，缺失值保留为未知。 |

PDC 可以帮 Worker 查清退款契约，Superpowers 可以辅助调试和验证。两者都可选。团队启用后，调度与最终验收仍归原 Manager。默认没有常驻 Agent 轮询，能恢复状态也不保证消息一定送达。

## 深入了解

- **使用团队**　[操作手册](docs/operations-guide.md) · [项目分派](skills/manager-session/references/project-dispatch.md) · [提交证据](docs/submission-evidence.md) · [投递恢复](skills/manager-session/references/delivery-recovery.md)
- **看进度**　[Manager 汇报](docs/team-workbench-manager-report.md) · [Windows 桌面入口](docs/team-workbench-loading.md) · [用量口径](docs/team-metrics.md)
- **参与开发**　[设计目标](NORTHSTAR.md) · [真实项目复盘](docs/examples/firmware-upgrade-case-study.md) · [优化记录](docs/optimization/README.md) · [MIT 许可](LICENSE)
- **设计评审**　[L6 Liaison · 长期目标与自主研究](docs/design/liaison-l6/README.md) · [Mac 接手与可行性核查](docs/design/liaison-l6/mac-handoff.md)（方案待验证，尚未实施）
