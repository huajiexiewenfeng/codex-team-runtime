# personal-mac · 交付与架构评审

本系列始于 2026-12-29。第四轮材料更新于 2026-12-31，仅涉及 `personal-mac`。其余 P1 暂停，待独立评审后再决定。

## 第四轮 · 记录归属、复看依据与职责交接

建议先读[本轮差异](https://github.com/huajiexiewenfeng/codex-team-runtime/compare/6cdf74b9e21f43120221d5412cb04a00ce3e9d1d...a648783f12414a2e919a119d8aa7e0341065e9d4)和随附测试，独立推演失败场景，再对照历史报告与维护者的验收结论。第四轮外部意见尚待提交。

| 先查什么 | 固定变更 | 再看什么 |
| --- | --- | --- |
| 一条被拒的记录会不会把目标、复看或 Token 转给同号项目 | [R35 · 46aeabf](https://github.com/huajiexiewenfeng/codex-team-runtime/commit/46aeabf181d2d344a452b4ab381068f59abbb48d) | [来源归属验收](round-4/01-source-acceptance.md) |
| 复核人看完一版后，另一版先到，哪一版仍需复看 | [F09/A21 · b1fd6e3](https://github.com/huajiexiewenfeng/codex-team-runtime/commit/b1fd6e33d5c02f2416130bc7c33d82fce26183f0) | [复看验收、发布试点与恢复边界](round-4/02-review-acceptance.md) |
| 谁判断、谁跟进、谁能派工和签收，忙时或中断后怎样接续 | [职责分工 · a648783](https://github.com/huajiexiewenfeng/codex-team-runtime/commit/a648783f12414a2e919a119d8aa7e0341065e9d4) | [职责表](../../roles.md)及 [CEO 入口](../../../skills/ceo-session/SKILL.md) |

比较基线为[第三轮独立评审](round-3/02-independent-window-review.md)所在的 [6cdf74b](https://github.com/huajiexiewenfeng/codex-team-runtime/tree/6cdf74b9e21f43120221d5412cb04a00ce3e9d1d)。本轮没有改研究窗口的写入与恢复策略。R31、R33 的覆盖与时序问题仍需处理，R32、R34 保留原有证据边界。窗口恢复与新版复看是两套不同的协议。

## 第三轮 · 窗口专项复核

1. 先看[两次修复的差异](https://github.com/huajiexiewenfeng/codex-team-runtime/compare/398ff7c8104c5f74b7fb8f090eff8baf7809a2c4...b7bc45d55c715bdf700a376aa0c91dcbc257f816)，分别推演写入、只读看板与中断恢复对同一件事的判定。
2. 对照[第二轮独立评审第 2 节](round-2/04-independent-architecture-review.md#L83-L106)和[原验收表](round-2/03-acceptance.md#L63-L64)，检查真实写入顺序、同文异轮与非 01 起号。
3. 最后核对[第三轮脱敏验收报告](round-3/01-window-acceptance.md)，区分公开测试、隔离对照、真实旧窗和仍缺少的现场证据。

## 前两轮怎么读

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
| 第二轮材料 | [e469a69](https://github.com/huajiexiewenfeng/codex-team-runtime/tree/e469a69f41d4da28131fcf2e7369164682009e0b) | 相对第一轮只增加评审索引和三份第二轮文档，程序、测试与运行策略均未变 |
| 第二轮独立评审 | [398ff7c](https://github.com/huajiexiewenfeng/codex-team-runtime/tree/398ff7c8104c5f74b7fb8f090eff8baf7809a2c4) | 新增 F01–F17 复审报告。此版用作第三轮比较基线 |
| 第三轮受审代码 | [b7bc45d](https://github.com/huajiexiewenfeng/codex-team-runtime/tree/b7bc45d55c715bdf700a376aa0c91dcbc257f816) | 含读端与写端两次修复。随后只更新本索引和专项验收报告 |

公开版只保留去标识的观察、样本规模、对照结果和公开测试步骤。涉及实际安装时，以验收日和受检入口为限。不能凭源码证明某个进程已加载，不能用一次接力完成推断已采用，也不能把技术测试结果换算成发布后的业务增量。缺失用量保留未知，部分覆盖只给下界。

## 希望得到的决定

- P0 是否仍有需要先处理的错误。每项应给出源码位置、可证伪的输入和影响范围。
- 继续开发、缩小范围或暂缓，分别需要什么证据。明确哪些旧能力已经够用，哪些需要补测试或补真实样本。
- 如果只能改一件事，给出能衡量价值的目标、保护项、可复验的对照和停止条件。没有足够证据时可以建议零新增。
