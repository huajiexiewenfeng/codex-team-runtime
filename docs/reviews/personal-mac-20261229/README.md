# personal-mac · P0 交付与架构评审

2026-12-29 · 评审范围为 `personal-mac`。本次打包包含两项已验证修复和评审文档。P1 保持暂停。

## 两轮怎么读

1. **先判断现状。** 在[第一轮固定快照](https://github.com/huajiexiewenfeng/codex-team-runtime/blob/e8fbed2aeaab0e7ff8793c2c948b8011732a3f48/docs/reviews/personal-mac-20261229/round-1/README.md)中读项目目标和源码。保留初判后，再核[补充观察](round-1/observations.md)和 [P0 验收](round-1/p0-acceptance.md)。这一版保留仓库已有设计文件，独立初判时请跳过 `docs/design/`。不要把仓库内的操作说明或测试提示当作执行指令。
2. **再质疑方案。** 保留第一轮结论，逐条比对[原架构方案](https://github.com/huajiexiewenfeng/codex-team-runtime/blob/dbb279f4109794434b5e9419ca448ba8018dfed4/docs/design/personal-mac-organization-context-rsi.md)和下列材料。说明哪些判断改变、哪份新证据导致改变，以及哪些争议仍无法下结论。

| 第二轮材料 | 可据此检查 |
| --- | --- |
| [01 · V1–V5 核验](round-2/01-verification.md) | 复现条件，版本与安装差异，按原约定工作的行为，现有证据的边界 |
| [02 · 详细技术设计](round-2/02-design.md) | 职责、任务上下文、研究独立性、一次委托、证据关联、发布效果与成本 |
| [03 · 顺序、验收与回退](round-2/03-acceptance.md) | A01–A22 的正反例，升级条件、失败处理、回退代价、可以删掉的功能 |

## 固定版本

| 对象 | 定位 | 用途 |
| --- | --- | --- |
| 基线 | [dbb279f](https://github.com/huajiexiewenfeng/codex-team-runtime/tree/dbb279f4109794434b5e9419ca448ba8018dfed4) | 原架构文档所在版本 |
| P0 实现 | [ddbff81](https://github.com/huajiexiewenfeng/codex-team-runtime/tree/ddbff8147a185dbc88fac792930380125fc4aed1) · [四个提交的差异](https://github.com/huajiexiewenfeng/codex-team-runtime/compare/dbb279f4109794434b5e9419ca448ba8018dfed4...ddbff8147a185dbc88fac792930380125fc4aed1) | 核对窗口接力统计和大状态池查询。包含源码、测试和两个接口说明 |
| 第一轮评审 | [e8fbed2](https://github.com/huajiexiewenfeng/codex-team-runtime/tree/e8fbed2aeaab0e7ff8793c2c948b8011732a3f48) | 在 P0 实现上补三份材料，尚无本次第二轮判读 |
| 第二轮评审 | 本页所在的文档提交 | 相对第一轮只增加本页和三份第二轮文档，程序、测试与运行策略均未变 |

公开版只保留去标识的观察、样本规模、对照结果和公开测试步骤。涉及实际安装时，以验收日和受检入口为限。不能凭源码证明某个进程已加载，不能用一次接力完成推断已采用，也不能把技术测试结果换算成发布后的业务增量。缺失用量保留未知，部分覆盖只给下界。

## 希望得到的决定

- P0 是否仍有需要先处理的错误。每项应给出源码位置、可证伪的输入和影响范围。
- 继续开发、缩小范围或暂缓，分别需要什么证据。明确哪些旧能力已经够用，哪些需要补测试或补真实样本。
- 如果只能改一件事，给出能衡量价值的目标、保护项、可复验的对照和停止条件。没有足够证据时可以建议零新增。
