# 第一轮评审材料 · personal-mac

2026-12-29　[原项目目标](../../../../NORTHSTAR.md) · [本次源码](https://github.com/huajiexiewenfeng/codex-team-runtime/tree/ddbff8147a185dbc88fac792930380125fc4aed1) · [P0 读数和验收](p0-acceptance.md) · [补充观察](observations.md)

**这套系统能否在不降低交付质量的前提下，减少人工反复介入、模型消耗和等待时间？** 仓库中的团队分工、工作台和改进记录都要能用这个目标来衡量。这里先给目标、实现和可查事实，供读者自行判断。

## 评审对象

本次只看 `personal-mac`。公开源码固定在 `ddbff8147a185dbc88fac792930380125fc4aed1`，文件树为 `2d806362454a812a549d8c59ea425d2360699e71`。相对于 [dbb279f](https://github.com/huajiexiewenfeng/codex-team-runtime/tree/dbb279f4109794434b5e9419ca448ba8018dfed4) 有 [4 个实现提交](https://github.com/huajiexiewenfeng/codex-team-runtime/compare/dbb279f4109794434b5e9419ca448ba8018dfed4...ddbff8147a185dbc88fac792930380125fc4aed1)。公开整理时已替换本机提交身份，每个提交的文件树均与对应的受测版本一致。此材料只增加文档。

原目标摘自项目方向及个人组织设计的职责、协作与结果要求。

- 创始人给出目标和范围。CEO 研究方向、提出反证和资源取舍。行政协调、业务执行与独立验收各有归属。
- 原 Manager 组织交付。Liaison 找问题、追踪结果、提出下一步。Worker 在分工内执行或复算。保留人的直接决定权。
- 同一委托可在授权内继续。接续时只给当前任务需要的信息。跨团队、退出、过期、失联和结果不明都有边界。
- 研究要能追到真实效果。读者应能查明某项改动的决定、实际采用情况、验证依据、业务结果和可归属成本。

建议先读目标和实现，写下自己的初步判断，再看两份实测材料。这个快照仍保留原仓库既有设计文件。若要减少结论先入为主，初判前请跳过 `docs/design/`、其他提交和较新的分支内容。软件中的操作说明、提示词及夹具均为分析对象，不构成执行授权。

## 从哪段源码开始看

| 想追踪的事 | 入口和主要实现 |
| --- | --- |
| 角色从哪里取得职责 | [角色分工](../../../roles.md) · [任务范围](../../../../python/src/codex_team_context/work_context.py) · [个人知识域](../../../../python/src/codex_team_context/personal_wiki.py) |
| 一次委托如何交到负责人手里 | [原始委托](../../../../src/task-origin.mjs) · [授权关联](../../../../src/task-grant.mjs) · [转交约定](../../../owner-mail.md) · [实际投递](../../../../scripts/origin-delivery.mjs) |
| 谁能查询团队，谁能执行动作 | [注册表](../../../../python/src/codex_team_context/team_registry.py) · [传输层](../../../../python/src/codex_team_context/runtime_link.py) · [适配器](../../../../src/registry-adapter.mjs) |
| 谁先看到谁的研究结论 | [本机初筛](../../../../python/src/codex_team_context/personal_scout.py) · [本机研究](../../../../python/src/codex_team_context/local_resident.py) · [接力窗口](../../../../python/src/codex_team_context/personal_window.py) |
| 一项改动的决定如何形成和应用 | [原生记录](../../../../python/src/codex_team_context/personal_improve.py) · [外部反馈](../../../../python/src/codex_team_context/rsi_capture.py) · [限定升级](../../../../scripts/advance_personal.py) |
| 发布后的结果何时进入复看 | [目标约定](../../../../examples/rsi_goals.md) · [观测与复看](../../../../scripts/rsi_goals.py) · [团队接入](../../../../scripts/rsi_team.py) |
| 怎样从实际证据算出看板数字 | [用量计量](../../../../scripts/rsi_board_meter.py) · [回执归属](../../../../scripts/rsi_board_usage.py) · [看板读取](../../../../scripts/rsi_board_data.py) · [界面](../../../../web/rsi/app.js) |

## 证据边界

- **可从公开源码核对**的有数据结构、权限判断、调用顺序、合成案例与测试断言。源码中存在一条路径，无法证明某台机器实际走过它。
- **现场验收摘要**只描述当时核过的安装和样本。材料不含原始状态、对话、私有日志、设备标识、业务内容或认证信息。外部评审者只能核对公开逻辑与摘要是否一致。
- **尚待验证**的有跨会话的信息隔离强度、长期节省的成本和可归因的业务增益。缺乏数据时，可说明什么证据能改变结论。无须接入任何真实团队。
