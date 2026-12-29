# Codex Team Runtime

**把多个 Codex 会话组成一支团队。** Manager 拆分任务并独立验收，Worker 并行实现，Liaison 解释进度。提交、返工和验收都留有本地记录。隔天回来，打开工作台就能查到哪一版通过了、哪些事等你决定。

[English](docs/README.en.md) · [离线体验](#离线体验) · [安装与升级](#安装与升级) · [工作台图集](docs/workbench-tour.md) · [文档导航](docs/README.md) · [发布记录](https://github.com/huajiexiewenfeng/codex-team-runtime/releases)

## 离线体验

**为什么提交了两次，任务还在等验收？** 在自带的示例里，你可以沿着这六个事件找答案。

[![示例任务 T-2 的六次事件。Manager 分配，Worker 提交，Manager 审查并要求返工，Worker 再交，Manager 复验中。](docs/assets/review-trace.svg)](examples/team-workbench/state.json)

只需 Git 和 **Node.js 22+**。下载后可离线运行，无需安装依赖、登录 Codex 或调用模型。已有源码可在仓库根目录直接运行最后一行。

```sh
git clone --depth 1 --branch v0.3.0 https://github.com/huajiexiewenfeng/codex-team-runtime.git
cd codex-team-runtime
node src/cli.mjs workbench-serve examples/team-workbench/manifest.json --port 0
```

1. 打开终端打印的完整网址。链接含临时访问凭证，请勿分享。**“1/2 个团队可用”是预期结果**，示例特意让一支团队缺少数据。
2. 依次点开 **离线演示团队 → 查看执行明细 → 审查与返工闭环**，从下往上读“最近事件”。[对照示例截图](docs/assets/workbench-tasks.png)
3. 08:12，Manager 要求补齐时间未知时的处理。08:13，Worker 再次提交。08:14 只记录了复验开始，任务仍然待验收。按 `Ctrl+C` 停止演示。

## 什么时候值得组队

给订单页加退款功能，后端要防止重复退款，前端要显示退款状态，测试要覆盖重复点击。Manager 先定好接口，三项就能并行推进。

| 会话 | 在退款任务里做什么 |
| --- | --- |
| **Manager** | 先定接口和验收条件，划分文件范围，最后独立验证重复点击是否只产生一笔退款。 |
| **Worker** | 在约定范围内实现和测试，交回变更位置、复现步骤和未覆盖项。多个 Worker 可以分头负责不同模块。 |
| **Liaison** | 解释当前进度，把“首版要支持部分退款吗”这样的取舍交给你，再转交已确认的决定。 |

### 三项测试都过了，为什么还要返工？

退款金额缺失、空值、正数的用例都通过了。Manager 单独输入 `0`，页面却显示横线。于是原任务退回 Worker，补上零元用例，再由 Manager 复验。交付记录能告诉你哪一版修复了这个问题。

只改一处文案时，普通对话就够了。需要多人协作时，可以先看[并行分工图](docs/assets/team-flow.svg)和[固件升级项目复盘](docs/examples/firmware-upgrade-case-study.md)。

## 团队工作台

先看 **待我决定**。下图的订单团队已验收 9/12 项，剩下的工作需要确认部分退款的范围。点图可浏览完整图集。这里展示五支虚构团队，数据比上面的离线样本更丰富。

[![工作台概览。左侧列出五支团队，右侧展示退款任务的进度、卡点和下一步。](docs/assets/workbench/overview.png)](docs/workbench-tour.md)

### 成员与模型用量

[按成员或模型看用量](docs/workbench-tour.md#团队与成员) · [追溯任务时间线](docs/workbench-tour.md#任务时间线) · [查看异常处理](docs/workbench-tour.md#watchdog-监控)

成员和模型是同一批 Token 的两种分组，不能相加。没有归属证据的用量保留为未知。

[了解计量口径](docs/team-metrics.md) · [配置日报增量刷新](docs/workbench-metrics-refresh.md)

## 安装与升级

正式组队需要 Git、Node.js 22+、Python 3.11+ 和支持独立会话与 MCP 工具的 Codex 环境。建议在干净的 Git 工作区按上面的命令检出发布版 [v0.3.0](https://github.com/huajiexiewenfeng/codex-team-runtime/releases/tag/v0.3.0)。真实任务沿用宿主的权限和模型额度。只想看演示可跳过安装。

> [!IMPORTANT]
> [安装器](scripts/install-local.py)会读取 Git 跟踪的文件，包括本地修改。请先确认版本和工作区。它会创建独立运行目录和 Python 环境，配置 `team_context` MCP、安装 `manager-session` 与 Watchdog 包，并更新用户级 `hooks.json`。升级前请备份本机定制，待当前工作可以安全暂停时再切换。

在已核对的仓库根目录运行下面的命令，首次安装需联网获取 Python 依赖。Windows 上可将 `python3` 换成对应版本的 `python`。Node 不在 PATH 时追加 `--node` 和可执行文件绝对路径。

```sh
python3 scripts/install-local.py
```

1. 保存回执中的 `runtimeRoot` 和 `backup`。升级会保留原 Registry 路径和模型策略。
2. 在 Codex 的 Hooks 设置或 `/hooks` 中审核 `Team Runtime: preserve recipient model and reasoning`。信任后，该规则会过滤本用户所有 `send_message_to_thread` 直发调用中的模型和推理参数，包括团队外消息。
3. 在方便时重启 Codex，让已有 MCP 连接加载新版本。安装不会自动建队、派工或启动定时汇报。[Watchdog 后台服务](docs/watchdog-background-production-20261116.md)需单独接入或更新。

## 第一次组队

把下面这段话发到准备担任 Manager 的对话。**这一步会授权组队。**

> 使用 `$manager-session`，由当前会话担任 Manager。先核对已有团队，能复用就复用。首次建立最小团队，确认每位成员就绪后告诉我分工。先不派业务任务。

默认从一位 Manager、一位 Liaison 和一位 Worker 开始。成员在各自会话确认身份后，由 Manager 检查就绪状态。下面三句话分别适合不同阶段。

- **讨论**　“先讨论退款接口的幂等性，列出取舍，暂不派工。”
- **执行**　“按确认的契约实现，前后端分开做。验证重复点击只产生一笔退款，先不发布。”
- **接续**　“继续原退款任务。列出已验收项、缺少的证据和需要我决定的事。”

### 长期分工与临时并行

长期 Worker 可以持续负责一个模块。临时增加并行工作时，Manager 可[复用空闲成员或分批处理](docs/operations-guide.md#临时插活与动态池)。聊天窗口空闲时，成员仍可能有待验收任务。动态池每队默认上限 10 名，依赖 `pool_status`。旧环境可先用固定成员。

## 运行机制

[协作规则](skills/manager-session/SKILL.md)规定分工，[Team Context MCP](docs/team-context.md)按宿主和会话找回身份，[Node.js 运行层](docs/runtime-usage.md)保存任务与决定，[本机工作台](TEAM-WORKBENCH-API.md)只读展示。实际投递由宿主完成，送达不明时先[核对原回执](skills/manager-session/references/delivery-recovery.md)。

## 深入了解

- [操作手册](docs/operations-guide.md) · [Windows 桌面入口](docs/team-workbench-loading.md) · [故障排查与文档导航](docs/README.md)
- [设计目标](NORTHSTAR.md) · [L6 Liaison 设计](docs/design/liaison-l6/README.md) · [personal-mac 实验分支](https://github.com/huajiexiewenfeng/codex-team-runtime/tree/personal-mac)

长期自主研究与个人组织实验有各自的验证范围，安装 v0.3.0 不会启用这些能力。

[参与贡献](CONTRIBUTING.md) · [MIT 许可](LICENSE)
