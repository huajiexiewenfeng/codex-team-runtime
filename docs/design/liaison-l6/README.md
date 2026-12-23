# L6 Liaison · 长期目标与自主研究

**当前版本为 [2.0 设计与验收方案](./codex-team-runtime-L6-Liaison-v2.md)，尚未实施。** 从其他机器接手时，先看 [Mac 交接与 P0.0 核查清单](./mac-handoff.md)。本目录记录设计和验证方法，不包含正在运行的团队数据，也不授权启动实验。

用户只给一次目标，例如“减少重复返工，保持现有验收标准”。Liaison 自己寻找原因，必要时独立调配一名获准的低成本研究 Worker 查反例。正式任务由 Manager 决定是否承接并独立验收。完成交付后，Liaison 继续观察真实反馈。

![研究与正式交付如何共享名额并保持独立](./figures/01-architecture.svg)

## 三个需要分别回答的问题

| 问题 | 什么才算有证据 | 读哪里 |
| --- | --- | --- |
| A · 不开聊天，能否继续？ | 真实新事件进入正确的 Liaison 会话，无需人工催办，完成一次自主选题、查证和决定。队列已接收只能证明其中一步 | [8 个场景](./codex-team-runtime-L6-Liaison-v2.md#autonomy) · [唤醒图](./figures/04-autonomy.svg) |
| V · 多派一名 Worker 是否值得？ | 用同一批获准材料比较程序、Liaison 自查和独立研究。分别核对新证据、实际决策、额外贡献与采用后的效果 | [4 层判定](./codex-team-runtime-L6-Liaison-v2.md#value) · [对照图](./figures/05-value.svg) |
| I · 研究失败会拖住交付吗？ | 注入研究故障后，正式派发、提交、提醒和验收仍正常。业务 Worker 启动、恢复、汇报零新增必做步骤 | [10 个场景](./codex-team-runtime-L6-Liaison-v2.md#isolation) · [隔离图](./figures/06-isolation.svg) |

**建议先做 P0.0 可行性核查。** 历史材料能否支持一个可证伪的问题，以及宿主是否能精确唤醒和限制研究会话，可以并行判断。不能把某台设备上的可用性推及另一台设备。

## 阅读与交接

- [逐镜头复验与用户决策边界](./codex-team-runtime-L6-Liaison-v2.md#quality) · [无人值守附加验收](./codex-team-runtime-L6-Liaison-v2.md#unattended)。区分用户离线、Manager 离线与宿主不可用，内部验收通过仍须遵守独立发布许可。

- [A-04 可靠领取与恢复](./codex-team-runtime-L6-Liaison-v2.md#claim) · [验收 A](./codex-team-runtime-L6-Liaison-v2.md#autonomy)。第 3.2、3.3 节规定原信封、持有者代次和完成游标。隔离验证只覆盖本地事务，外部效果不明时仅核对，未部署。

- [创建目标与权限](./codex-team-runtime-L6-Liaison-v2.md#goals) · [MCP 如何触发探索](./codex-team-runtime-L6-Liaison-v2.md#triggers) · [专用研究名额](./codex-team-runtime-L6-Liaison-v2.md#pool)
- [完整交接时序](./figures/02-sequence.svg) · [失联恢复](./figures/03-recovery.svg) · [内部与商业实验](./codex-team-runtime-L6-Liaison-v2.md#experiment) · [试点与回退](./codex-team-runtime-L6-Liaison-v2.md#release)
- [离线交互图解 2.0](./L6-review-v2.html) 直接用浏览器打开仓库里的本地文件。GitHub 网页适合阅读 Markdown 和 SVG，HTML 不需要启动应用或服务器。

## 设计沿革

1. [原任务书](./archive/brief.md) 提出长期目标与真实反馈。早期不允许 Liaison 派任何 Worker 的约束已修订。
2. [首版方案](./archive/v1/codex-team-runtime-L6-Liaison-design.md) 和 [首版图解](./archive/v1/L6-review.html) 保留借用业务成员的方案供追溯。2.0 先隔离会话，共享名额管理。
3. [Gemini 两轮评审与处理决定](./archive/gemini-review.md) 记录质疑、反例、撤回项和保留分歧。
4. [2.0 评审稿](./codex-team-runtime-L6-Liaison-v2.md) 将主动唤醒验证前置，保留业务独立验收。若档案意见有冲突，以本版为设计依据，实际可用能力以目标环境复核为准。

公开版去除了设备路径、部署快照、具体团队状态和对话原文。源码依据固定至 [973d89c](https://github.com/huajiexiewenfeng/codex-team-runtime/commit/973d89c5d9d23caeca34cebcf41a104103740648)，后续评审需记录相对于该版本的变化。
