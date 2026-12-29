# codex-team-runtime 第二轮独立架构评审

**评审建议 · 保留组织分工和两处 P0 的有效修复，重新打开窗口闭合的时序验收。P1 继续暂停整包实施。**

这次改变优先级的证据来自三个交错顺序。Manager 的匹配轮次可以晚于封尾才开始，旧的复看意见可以清掉新观测的待办，已判冲突的同一笔 Token 可以经另一入口重新计入。三组现象都能在固定源码的隔离样本上重现。它们分别影响“是否已经闭合”“还有谁需要复看”和“多少消耗可以相信”。

| 供 Runtime Manager 决策 | 建议 |
| --- | --- |
| 今天保留什么 | 现有岗位、原委托及原单、正式验收、未知结果停发、两处限定读取修复、分域事实源和只读看板 |
| 先复核什么 | 按第 2 节复验 A04/A05。只要无法把封尾证据绑定到同一次 Manager 工作，就不把该类记录用作已核闭合依据 |
| 哪些能力暂不扩大 | `queue_first` 跨轮自动接续、基于当前成本下界的收益判断、高风险推广、新的自动复看。各自的进入条件见第 4 节 |
| 如果只做一件事 | 先验证并守住同一条规则。每次报告接力闭合，都能指回唯一、时序成立、恢复前后一致的 Manager 轮次。反例和停止条件见文末 |

本文件只给出评审意见。没有更改运行逻辑、安装、配置或生产数据，没有调用真实会话、发送、调度、推广或发布。以下建议不构成实施授权。

## 1. 评审依据与结论变化

[评审导航](../README.md) 指定的原方案为 [原方案 L3–15][r1]（`dbb279f`），实现为 [ddbff81](https://github.com/huajiexiewenfeng/codex-team-runtime/tree/ddbff8147a185dbc88fac792930380125fc4aed1)，第一轮材料为 `e8fbed2`，第二轮为 [e469a69](https://github.com/huajiexiewenfeng/codex-team-runtime/tree/e469a69f41d4da28131fcf2e7369164682009e0b/docs/reviews/personal-mac-20261229/round-2)。[两轮差异](https://github.com/huajiexiewenfeng/codex-team-runtime/compare/e8fbed2aeaab0e7ff8793c2c948b8011732a3f48...e469a69f41d4da28131fcf2e7369164682009e0b) 只有导航与三份文档。已核对原方案、[01 核验 L5–21][r2]、[02 设计 L7–21][r3] 和 [03 验收 L48–56][r4]。**A01–A22 是验收场景，P1 的设计没有获得实现或部署证据。** T、B 两个样板中的签署、业务和用量数字均属假设。

沿用第一轮 F01–F17，下面重述原判断，便于单独阅读。“实测”均指本轮固定代码、临时合成数据，模拟时钟、宿主、模型或传输会在相关处说明。“现场摘要”指项目组脱敏材料，未独立接触 Mac 的安装、会话、私有账与平台数据。文中的 E01–E53 为核验证据号。E04 派工、E05 收件箱另指运行协议。Python 包内文件名均相对于 `python/src/codex_team_context/`，链接指向完整路径。

### F01–F04　目标、组织与判断独立性

**F01 · 保留。方向对齐，效率结论仍缺证据。** [NORTHSTAR.md L34–45][r5] 要求同质量对照，[src/task-eval.mjs L37–48][r6] 明示单一样本、部分覆盖。[01 核验 L17–21][r7] 新增现场口径，初查 72 项中 61 项有内部试验目标，11 项缺目标投影，41 项内部达标。它支持技术进展，不能给出业务成功率或单一顶级 Agent 的对照结果。[02 设计 L243–250][r8] 四类效率指标可用于找问题。另需冻结同范围输入、权限和隐去执行者的验收标准，保留失败任务与返工，才能判净收益。

**F02 · 保留，收窄对管理层冗余的质疑。** [docs/roles.md L22–24][r9] 的正式注册角色仍为 Manager、Liaison、Worker。[原方案 L53–71][r10] 已将行政与研究支持限定为按需，[02 设计 L27–42][r11] 进一步明确战略预测、反证、预算和复看。没有理由仅因岗位数删除行政总监，也不应新增常驻复核岗。CEO 若为原始发件方仍要在原处履职，见 [CEO 会话 L54–62][r12]。核日常唤醒分钟、跨队阻塞解决量、到期预测偏差和实际资源调整，才能评价战略时间是否被保护。

**F03 · 修正“隔离有效”的适用范围。** [work_context.py L33–48][r13] 证明身份与任务关联，[personal_wiki.py L14–23][r14] 给出知识域权限，[skills/manager-session/references/dynamic-pool.md L67–76][r15] 允许复用保留历史的原会话。[02 设计 L48–54][r16] 承认同账号共享工具、记忆与历史的边界。采纳“受控交接，隔离未证”。本机 Wiki 的共同输入并不证明正式角色越权。A12 应核实际可见的工具结果、旧附件、摘要和检索。跨域无权则停止，域内有权但无法证明干净只算互评。

**F04 · 保留并提高举证要求。** [local_wiki.py L98–107][r17] 有真实的当轮并行初判，[local_wiki.py L148–164][r18] 仍共享历史。[personal_scout.py L283–311][r19] 和 [local_resident.py L114–125][r20] 是顺序质疑。新增实测发现，按 [python/tests/test_personal_improve.py L15–23][r21] 走原生流程，Liaison 在复核前正常 `get` 第 3 版已见 `better` 和实测值，提案者先评后，第 4 版还能看到提案者的 `keep` 和理由，后续异角色复核和 Manager 决定均成功。[personal_improve.py L153–158][r22]、[personal_improve.py L227–236][r23] 返回原历史符合接口。**合规读取也可能提前暴露答案。** 这证明可见性，尚未证明实际从众率。A13 应加入“为了取版本而读全账”的反例，按 [02 设计 L58–70][r24] 在披露前分别交初判，不能把角色不同当作独立复算。

### F05–F06　授权与恢复

**F05 · 修正。一次授权可复用，但分队继续有附加前提。** [02 设计 L78–92][r25]、[03 验收 L71–74][r26] 期望无依赖步骤可继续。[scripts/task-foreground.mjs L18–39][r27] 逐一验证冻结名单中的所有队及其成员。合成双队委托中，甲队原 Manager 核甲队 Worker 的派工本为 `reuse`，只改乙队修订或让其成员回执缺失就变为 `hold`。另用正式成员退出造成乙队修订变化也可复现。各次 `sendNow=false`。[src/task-grant.mjs L175–184][r28]、[src/task-grant.mjs L205–216][r29] 的撤销粒度为整项。**全名单校验有意防止旧名单继续生效。实验未发现越权。**

A14 须分三组。全单撤销一律停。若仅一队的宿主通道不可用，其他队须有独立有效的动作证据。若冻结名单已变，当前协议可能整项停，不能忽略修订继续。将来若要分队续办，须在首授时明确可分离的队、动作和依赖，整单撤销始终优先。缺证不拆号、不换原始发件人。文章、视频专用上限仍按 [docs/owner-mail.md L18–30][r30]。

**F06 · 保留防重复结论，修正恢复等价性。** [src/dispatch-runtime.mjs L37–52][r31]、[src/dispatch-runtime.mjs L71–98][r32] 的隔离对照中，未知和拒绝均禁止原尝试重发，登记终止未达并满足条件后，新尝试只给一次发送资格。真实“未送达、不会迟到、没有工作观察”由受信调用者核实，见 [docs/owner-mail.md L34–40][r33]。研究尾部恢复是另一个协议。[02 设计 L94][r34] 的条件尚不足以证明断连与连续读取结论一致，见下文 A05。发送次数为零也不能证明历史归属正确。

### F07–F10　RSI、历史与成本

**F07 · 保留，明确反对强制重签历史。** [01 核验 L39–45][r35]、[02 设计 L196–207][r36] 正确区分意见、正式决定、独立性和应用。[personal_improve.py L90–114][r37] 允许提案者首评，[rsi_capture.py L190–211][r38] 可同步外部决定且允许后续撤回，[scripts/advance_personal.py L64–98][r39] 要求至少一位异于提案人的研究角色，并限制可修改模板。既有程序的附加检查不能证明材料隔离。风险扩大时才要求独立复算和回退证明。独立失败、保护未知、反证未解均阻止扩大。原生签署、Worker 调查、Manager 验收各留原义。A09 增加“调查有效但无原生签署”和“先保留后撤回”两例。

**F08 · 扩大影响范围，分开处理来源、存储和展示。** [01 核验 L47–51][r40] 已解释当前来源失效。此次单独只改正文并升版，原账字节不变，`get` 仍是 `stale / closed / v5`。[personal_improve.py L132–149][r41]、[personal_improve.py L222–225][r42] 支持这一行为。原决定不应重新获得执行资格。下列三种现象需要分别验收。

- [scripts/rsi_goals.py L326–349][r43] 的 `pending` 会因同轮来源失效整批抛错。新对照把同队**旧轮**目标文件截断到无法解析，新轮健康项从 `review/met` 变成查询报 `JSONDecodeError`，看板仍见新项 `met`。原因是先解析再按轮筛。可解析的其他轮失效记录不能据此一概判为跨轮阻断。
- [scripts/rsi_goals.py L351–374][r44] 和 [rsi_capture.py L136–175][r45] 仍有先落锚点、后落测量包的中断窗口。[02 设计 L161–166][r46] 对新增附属记录的对账设计不能消除原两文件之间的半写。A10、A16 需加新旧轮混合及两个落盘边界。
- [scripts/rsi_board_data.py L909–918][r47] 的历史方法授权精确绑定记录与目标文档。合成样本中，合法 `follow` 改变目标文档后，即使原决定不变，旧许可也不再匹配。A11 应保留此拒绝。私有 Manager 候选列表不授予公开展示权。

**F09 · 推翻对复看可靠性的强推论。算术回流成立，新证据仍可能漏复看。** [01 核验 L53–57][r48] 和 [02 设计 L211–231][r49] 已把发布时钟交给业务适配器，冻结即达标可能来自合法历史回填。新的问题是 `follow` 与实际看过的版本没有绑定。[scripts/rsi_goals.py L75–92][r50] 不收预期观测版本，[scripts/rsi_goals.py L302–349][r51] 在落笔时对全部观测计算已审摘要。单次持锁无法覆盖人的查阅与判断时间。第 3 节给出 A21 的漏复看和多余复看对照。

**F10 · 保留“不能证明节省”，撤回对下界的无条件信任。** [P0 验收 L30–38][r52] 的切换样本为 49 轮、72 项，其中 53 项部分覆盖，19 项缺数，完整为 0/72。[01 核验 L17–21][r7] 的目标初查是另一观察时点，不按相同数量逐项联结。F16 证明，只有能排除争议并确认互斥的已知用量才可称为下界。不能由此反推现场这 53 项均算错。全任务集 Token、货币、人工分钟、端到端历时和用户纠偏次数分开报，失败与 RSI 成本留在分子，合格交付为零时不算比率。

### F11–F13　P0 与简化范围

**F11 · 收窄通过范围。保留 P0-B 的容量修复，A07 仍有组合差异。** [01 核验 L31–37][r53] 纠正了容易混淆的一点，旧版身份读取已支持小回执，真正消除大状态回显瓶颈的是 `pool_status`。[team_registry.py L184–210][r54]、[team_registry.py L327–342][r55]、[src/registry-adapter.mjs L12–22][r56] 仍核完整输入。[python/tests/test_registry_pool_status.py L86–108][r57]、[python/tests/test_registry_pool_status.py L181–199][r58] 对输出阈值和管理写边界有正反例。6 项专项通过，不能推出大状态写入也成功。新增跨端编码对照见第 2 节。暂不扩大管理动作，不提高上限。

**F12 · 修正验收结论。两种合法路径已恢复可见，但 A04/A05 不能整体通过。** [01 核验 L23–29][r59] 的旧读者问题与代码一致。[python/tests/test_rsi_window.py L28–64][r60] 等 24 项窗口专项通过。[scripts/rsi_board_data.py L788–806][r61] 仅统计已发现区间，稳定空目录在过期后仍可待核，按 [02 设计 L120–129][r62] 不应凭空认作扫描。更重要的缺口是原生轮次开始与封尾的顺序，以及断连后能否继续证明同一个 Manager。下节把**原写者的限制、读者可识别的矛盾、宿主必须担保的前提**分开。

**F13 · 修正简化对象。** [原方案 L12–15][r63] 与 [02 设计 L7–21][r3] 已排除常驻全权代理、统一新账和轮询。第一轮提到的逐单 CEO 汇报等只能算应避免的做法，没有证据表明每项任务实际都在做。可以直接从首批计划去掉跨根汇总、通用索引服务、全量历史回填、全量盲审和新审批席。保留不同的原生账与 Capture、强制核权与简短岗位说明。先复用同一组正反例，验证各入口语义一致，再考虑抽公共实现。

### F14–F17　第一轮新增问题的再次验证

**F14 · 加强确认。仓库 CLI 可达，现场模式未知。** 上轮用状态事务构造关轮顺序。本轮另用合成的关联团队、正式就绪、真实注册表导出和 [src/cli.mjs L66–81][r64]、[src/cli.mjs L313][r65] 的 `run` 入口。正式提交缺通知时由检查点找回，Manager 领取、接审并批准。两组均只发生一次审查和一次批准。

| `queue_first` 下的顺序 | 第一轮 | 第二轮 |
| --- | --- | --- |
| 先 `resolve(settle)` 再 `closeRound` | 领取已释放 | 新提交可领取 |
| 先 `closeRound` 再 `resolve(settle)` | 关轮成功，结清返回 `IDENTITY_CONFLICT`。检查点 `settled=1, pending=0`，仍持有领取 | 新提交已入队，领取返回 `CONSUMER_BUSY` |

[src/runtime.mjs L329–332][r66] 核业务工单终态，未核收件箱占用，[src/manager-inbox.mjs L77–86][r67] 可把条目标结清，但实际释放要走 [src/manager-inbox.mjs L153–164][r68]，此时要求轮次仍开放。[src/manager-inbox.mjs L120–126][r69] 接管保留领取，[src/manager-inbox.mjs L138–144][r70] 因此阻止下一次领取。A15 现有消息与重试用例不足。建议先验证实际模式，启用前增加双顺序、批准后崩溃和换实例用例。可拒绝带未决领取的关轮。旧残留只凭同一身份、代次、原提交及明确决定做幂等清算，无法核实则保留待核。不可删锁、切旧通道或重审一遍。

**F15 · 修正去重建议。相同样本不保证相同研究输入。** [personal_scout.py L190–200][r71] 先算样本键，[personal_scout.py L266–274][r72] 随后才加入反馈并按序号选顺序。[personal_night.py L356–365][r73] 与 [personal_window.py L322–355][r74] 仅据原键去重。第一轮五个样本忙后恢复未首研，在 [examples/personal_window.md L35][r75] 的机会式契约下不能直接定为违反保证。但本轮发现**全程空闲也可能漏掉新反馈形成的候选**。

复用 [python/tests/test_personal_window.py L19–54][r76] 的时钟和模型接口，四个短模块、五次扫描，第 1 和第 5 次样本、角色顺序均相同。模型替身只在该目标模块有反馈时给候选。全无反馈时首研 0，首轮就有反馈时首研 1、闭合 1，第 5 次才加入相同反馈时从静默变为候选，仍首研 0、闭合 0。这证明选路行为，不能据此推算有多少有效商机被漏掉。

撤回仅凭样本键把去重前移到推理前的建议。复用诊断须同时核相关反馈、输入、方法和顺序版本。已记发送意图的防重键保持原义。只在从未尝试、原授权和预算都有效时考虑新判断，无关变化不再叫醒模型。A02 的正确计数不能替代这个写端对照。

**F16 · 推翻“仅显示一致性问题”的定性。争议值会重新进入汇总。** [scripts/rsi_board_usage.py L110–137][r77] 从直接回执与专属用量中剔除冲突，只把受影响的改动键返回。[scripts/rsi_board_data.py L1057–1088][r78] 随后再调用自动计量。[scripts/rsi_board_meter.py L711–738][r79] 只看到剩余回执，原争议号已经消失。[scripts/rsi_board_data.py L264–295][r80] 的 `conflict` 标签可以保留，但数值混入了同号的自动计量。第 3 节给出三路对照。未发现真实计费错误的现场证据。

**F17 · 保留潜在风险，补实契约差异。** [team_registry.py L652–685][r81] 和 [team_policy.py L79–110][r82] 按当前政策重算，[python/tests/test_registry_cutover.py L199–227][r83] 覆盖旧政策回执。用合成注册数据构造旧版回执，注册表为 `pending`。按 [docs/task-foreground.md L37–47][r84] 的最小投影，将原存量值传给 [scripts/task-foreground.mjs L25–38][r85] 返回 `reuse`，按有效就绪状态将其置空则 `hold`，均 `sendNow=false`。这证明两层判据不同，未证明真实宿主放行。先核实 `readLive` 的提供者。若已按有效就绪过滤，只需契约测试。若未过滤，应由受信投影提供当前有效结果，前台不得把历史回执非空当作有效就绪。

## 2. P0 需要重新打开哪些验收

### P0-A · A04/A05 增加真实写入顺序及中断组合

**测试边界。** 用 [python/tests/test_personal_window.py L84–104][r86]、[python/tests/test_personal_window.py L122–161][r87] 的合成 RPC、虚拟时钟和传输替身。调用原 `personal_window` 写者、`personal_flow_chain` 与看板 `_coverage`。控制变量为模拟历史何时出现、轮次身份是否变化，或在哪个合法写入点读取。没有修改落盘后的完成凭据，没有访问真实线程。

| 合成对照 | 实际结果 | 第二轮建议判据 |
| --- | --- | --- |
| 正常同轮，首件封尾为相对时刻 0 秒，最终完成件在 +10 秒 | 整窗闭合 5/5 | 保持通过 |
| 匹配 Manager 在 0 秒已开始，+5 秒完成，其间等待原生可读 | 5/5 | 合法。不能要求轮次必须先于封尾结束 |
| 其他条件相同，唯一匹配 Manager 在 +5 秒才开始，也在 +5 秒完成 | 仍 5/5，拒绝 0，`partial=false` | 时钟可比时该轮无法证明先前回执，矛盾项不计已核闭合。不能判断时标待核 |
| 首件三跳分别在角色回执已落盘、调用尚未返回传输结果时读 | 每个时点均为拒绝 1、待完成 0。返回后整窗正常 | 核宿主允许顺序。合法进行中标暂态，确证矛盾仍拒绝，不能先算完成 |
| Manager 首次匹配在途轮 A，随后只见同文异号 B | 连续读报 `wrong_turn`，闭合 0 | 保持拒绝 |
| 与上行相同，改为连续 8 次读断连，退出再恢复，只见 B | `recovered_closed`，闭合 1、拒绝 0，新增投递 0 | 已知 A 必须继续指向 A。不能证明原轮时待核 |
| 断连后仍是原 A，或 A 和 B 都可见 | 原 A 恢复成功，双匹配报 `unexpected_target`，均无新增投递 | 保留两项现有保护 |

**第一处是时序检查。** [examples/personal_window.md L19–24][r88] 要求原 Manager 确实闭合才写回执。[personal_window.py L204–247][r89] 先封尾再核原生链，本身合理。[personal_flow_chain.py L282–310][r90] 检查不早于意图并唯一匹配。[scripts/rsi_board_data.py L434–476][r91]、[scripts/rsi_board_data.py L559–581][r92] 核对最终完成时点，未把匹配轮的开始时刻与已经包含回执的封尾时刻作必要比较。当两者来自同一可信时基时，匹配轮至少应在封尾前或同一允许精度内已开始。这个必要条件本身仍不能证明谁实际写了回执。不同时间源的精度和偏差须有依据，不自定几秒宽限。

**第二处是中断前后的身份连续性。** [personal_window.py L138–161][r93] 的 `pending` 只在当次核验中有效，[personal_window.py L251–294][r94] 恢复时重建的是非 Manager 的已核轮次。旧尾部没有携带后来首次观测到的 A。读者独自无法找回从未落盘的事实。若宿主能证明历史不可替换且完整，这组同文换号反例的现场前提可被排除。否则优先复用现有可持久化原生凭据。必要时只为新窗口保留最小绑定，先评审保留权限和兼容性，不给旧窗补造身份。

**第三处是过渡状态。** [personal_window.py L186–204][r95] 等到发送函数返回才写传输件。[scripts/rsi_board_data.py L511–525][r96] 在缺传输时要求文件集恰好等于既定前缀。[python/tests/test_rsi_window.py L114–125][r97] 从完成集合按固定顺序倒删，覆盖不了原夹具内的暂停点。该例属于暂态误报风险，优先级低于把矛盾证据当成闭合。

**决定。** A01–A03 已验证部分继续认可。A04/A05 增加上述组合，未通过前不承认“任意闭合都已经证明同一轮”，也不把该计数用于提权、推广或成本归因。尚无证据指向 Mac 现场发生了错误闭合，不能按合成例直接推算发生率或要求整套回退。

### P0-B · A07 增加原件解码一致性

以 [python/tests/test_registry_pool_status.py L25–42][r98] 的同一合法关联状态 v5 为对照，只改变原件编码。UTF-8、带 BOM 的 UTF-8 和带 BOM 的 UTF-16 经 Python 均得到 `active`、池可用数 10，查询前后原状态和注册表字节不变。Node [src/store.mjs L9–10][r99] 直接读原件仅标准 UTF-8 返回 v5，其余两例均报 `SyntaxError`。

[runtime_link.py L47–85][r100] 先用 `json.loads(raw)` 接收字节，再以 UTF-8 序列化给适配器。严格解码传输和严格检查原件是两层约束。**未证明这是小回执改动引入的回归。** [01 核验 L17–20][r101] 还说明实装与公开版存在差异。A06 保留容量正控，A07 将同一原件分别交给两端，A08 另量锁等待、峰值内存和写入。扩大管理写路径前应明确统一的受支持编码及拒绝口径。不得自动改写原状态来“修复”样本。

## 3. 两个会改变 RSI 决策的交错顺序

### A21 · 复核者看到的结果和写入时的结果不同

以 [python/tests/test_rsi_goals.py L17–26][r102]、[python/tests/test_rsi_goals.py L66–85][r103] 的团队夹具为基础，两个会话对象共用同一目标。目标 10%，最小样本数 3，窗口标签 24 小时。A 的样本 4、读数 12%，B 的样本 6、读数 7%。两个输入按顺序产生，模拟复核者只看过 A。两组唯一差异为旧意见与 B 的落盘先后。

| 输入顺序 | 当前计算 | `pending()` | 判断 |
| --- | --- | --- | --- |
| 读 A → 对 A 提交 `hold` → 写 B | `miss / 7%` | 一条 `review` | 正控通过 |
| 读 A → 写 B → 提交针对 A 的同一 `hold` | `miss / 7%` | 空 | B 未被审过却被消除 |
| B 已复看后，原引用原内容重放 | `miss / 7%` | 空 | 正控通过 |
| B 已复看后，补录时点在 A、B 之间的 11% | `miss / 7%` | 又一条 `review` | 最新判断未变。若无新冲突，仅因列表变长便重开 |

[scripts/rsi_goals.py L123–157][r104] 取最新观测，`reviewed` 却绑定写入时的完整列表，两个口径会分叉。现象已在查询层复现，尚未证明真实角色漏办或被反复唤醒。若某业务入口保证查阅到提交的完整串行化，须以该入口的证据缩小适用范围。

**最小修正建议。** 受信读取返回“本次待复核的事实版本”，包括目标修订、有效观测引用与值、保护项及冲突状态。提交处在原锁内比较实际看过的版本，旧意见可按原许可留痕，不能清掉新版本的待办。旧协议缺少版本证明时，不将其解释为已审核新证据。不要只在看板显示前再查一次。若拟用附属记录，应证明旧写入口不会抢先清账，否则该记录只能作提示。到期无采集与新证据复看分开，仍用既有入库、收件或前台恢复触发。

### A17 · 多个计量入口必须共享争议范围

用 [python/tests/test_rsi_board_usage.py L15–21][r105] 和 [python/tests/test_rsi_board_meter.py L25–63][r106]、[python/tests/test_rsi_board_meter.py L130–155][r107] 构造临时 SQLite、回执与整轮专属声明，走完整 `snapshot`。同团队、同轮、同改动、同一 Manager 线程与原生轮次。直接记录 650、`codexUsage` 专属记录 120、自动 `meter` 记录 125，三者使用相同的整轮标识，另有独立本地 8。[scripts/rsi_board_usage.py L29–34][r108]、[scripts/rsi_board_meter.py L669–696][r109] 可核对标识生成规则。数字是刻意设置的冲突输入。

| 开启来源 | 单项覆盖 / 数值 | 整轮及自动采集 | 应如何使用 |
| --- | --- | --- | --- |
| 仅自动 125，无本地 8 | `partial / 125` | `partial / 125`，`ready` | 单来源对照 |
| 直接 650、专属 120、本地 8 | `conflict / 8` | 未启用自动汇总 | 冲突对剔除，8 可独立核实 |
| 直接 650、自动 125、本地 8 | `complete / 658` | `complete / 658`，`limited` | 手工优先避免相加，但单项不应给出无争议完整的印象 |
| 三路及本地 8 | `conflict / 133` | `conflict / 133`，`ready` | 125 重新进入。交换包内记录顺序仍为 133，可信下界仅 8 |
| 三路，无本地 8 | `conflict / 125` | `conflict / 125`，`ready` | 没有独立可信数值，应留空，不能填零 |

[examples/rsi_meter.md L12–14][r110] 的优先保留原回执与 [03 验收 L75–77][r111] 的冲突剔除，需要明确适用条件。自动采集器 `ready` 只能说明采集本身正常。[web/rsi/app.js L199–204][r112] 采用已知数聚合，[web/rsi/app.js L658–662][r113] 还提示“冲突回执未计入”。第三路回流使这条提示失去依据。这里验证的是看板数据和前端逻辑，未检查真实扣款或现场展示。

**最小修正建议。** 在一次读取内保留每个来源的原始标识、整轮与分片关系及争议集合。可比同值只认一次，可比异值隔离争议范围，不可比较就标待核。后续入口、共享组和轮次汇总都不得重新引入争议量。保留独立第三笔，不把整个团队成本清零。A17 在三路开关、输入顺序、迟到、撤掉任一来源和重新启用时核逐键结果。冲突没有解除前，不据此证明节省或扩大预算。

## 4. 架构裁决与验收顺序

### 保留组织，收紧会改变结果的几个地方

1. **一项业务交付只由原 Manager 验收。** CEO 保留方向、资源、反证和预测回看，行政总监只介入失约、依赖冲突或缺证。Liaison 主动发现问题并追踪真实效果，Worker 执行或另单复算。普通交付不加 CEO 审批。每队仅一张全新工单的入口若已用于实施，不能再假设一定存在独立调查单。无合格席就记录独立性不足，暂停需要它的扩大动作。A13 与 A14 必须联测。
2. **按任务选择材料，按问题决定是否需要盲判。** 身份、读取、操作、宿主发件分别核。低成本探索保留顺序质疑。高影响决策先给同版中性事实，两份初判封存后才打开原账比较。对战略预测核事前区间、期限和事后偏差，对数值主张核独立复算。无法量化的战略判断不冒称已复算。仅有提示词隔离不能提高证据等级。
3. **坚持四个独立结论。** 采用 [02 设计 L194–207][r114] 的正式决定、实际生效、独立验证、业务结果，成本另列。普通决定照旧。扩大影响时明确要求原决定允许、关键量独立复算通过、保护项明确通过、版本与授权匹配、回退可验证。扩大业务投入再核同龄业务证据与预算。“无冲突”仍可能是未知。独立失败不能靠其他人多数支持覆盖。门槛作用于新动作，原判断不改写。
4. **沿用原账，读端只作解释。** 同一改动可有多张合法工单。原生 ID 与展示轮次分开，Capture 按受信团队和原锚点关联。原账提交后才增加有必要的引用。先查原件，跨账只完成一半标待对账。遇到可归属单项异常，保留其他健康结果并显式标部分。原根、身份或整段授权失信则整段停用。无权条目不得通过计数差分恢复。
5. **业务闭环先验证可测性。** 一个团队、一个平台、一个主指标和一个保护项已足够。按 [02 设计 L269–281][r115] 的视频假设，留存 56% 超过 55% 目标，每千播放新增关注 7 低于下限 9，应停止扩大。这个样板只检验决策规则。未核发布版本、真实截止、分子分母与同龄对照时，保留原算术，业务效果待核。多个作品应分列作品数和播放数，不能把同一作品的万次播放当成万次独立发布。自然流量只支持观察性结论。

### 对 A01–A22 的处置

下表调整 [03 验收 L13–24][r116] 的实施顺序。先选有失败样本且与当前入口有关的一项，复现后再决定改动范围。各行均为建议，未安排开发。

| 原场景 | 评审处置 | 进入或退出条件 |
| --- | --- | --- |
| A01–A03 | 保留单根、合法双路与 192/288 边界 | 已核旧格式继续有效。无真实多根读取需求则删除拼接计划 |
| A04–A05 | **先复核** | 加入第 2 节时序和身份组合。写端、恢复和读端对同一证据结论一致，新增投递为零 |
| A06–A08 | 保留小回执，收窄到读操作 | 两端原件一致、异常拒绝、锁时延和内存有实测前，管理写入口不扩围 |
| A09–A11 | 拆成资格与可见性两类 | 历史决定不重判。新增正文修订、跨轮损坏、方法许可在合法反馈后失配的用例。无审计保留权则不建历史副本 |
| A12–A15 | 现有入口优先补证 | 盲判前取全账、旧政策回执、异队名单变化、批准后先关轮均要有对照。若 Mac 实际已启用且能触发 F14，先处理当前交付阻塞 |
| A16–A18 | 不等完整索引，先验跨账与冲突 | 半写只能对账，争议不回流。禁用投影后原交付仍能走，环境生效与回退各有回读 |
| A19–A22 | 先做 A21 的旧意见交错，保留单渠道样板 | 发布、窗口与保护证据齐备才评业务结果。拿不到分母或触发条件就停在可测性缺口，禁止用内部成绩补齐 |

**切换与回退。** 接受 [03 验收 L40–46][r117]、[03 验收 L85–98][r118] 的同批只读对照、先读后写、逐项撤下。观测错误先撤受影响的判读，保留原件、当前工作和可解释的最后兼容读者。恢复能力缺证则停止相应新动作，不把缺证降为允许。任何回退均不得覆盖新任务状态、重新发送、补开旧窗或把未核回退显示为完成。新增历史保留或可见范围、跨队授权粒度、额外算力与定时、真实业务试验和新增预算分别由 Founder 在有必要时决定。当前评审无需这些投入。

## 5. 复验范围

- 固定公开实现，对照 GitHub 文件对象核过关键文件。Linux、Python 3.12.16、Node.js 24.24.0。未跑全仓测试。第一轮的通过数不计入本轮。
- Python 共 **91 项通过**。池查询 6、窗口读取 24、业务目标 13、自动计量 17、用量归属 10、研究窗口 21。首次池查询在夹具准备阶段因子进程解析到缺包的基础解释器而失败，改用独立复制的虚拟环境解释器后重跑通过，未改测试和实现。
- Node 共 **66 项通过，0 跳过**。范围为 `task-foreground`、`task-eval`、`manager-inbox`、`manager-operations` 四个测试文件。前端只执行了 `node --check web/rsi/app.js`。
- 表中交错、三路计量、CLI 两轮、身份与编码组合等均为另做的隔离对照，不计入上述测试数。未将临时实验程序放进仓库。公开资料均可读。未核 Mac 实际启用模式、宿主的历史完整性与时钟保证、原始回执、业务对象及真实收益。验收日已经切换的范围仅转述项目组说明。

## 6. 如果下一阶段只能做一件事

**先把 A04/A05 合成一次“同一 Manager 轮次能否经受中断”的验收，暂不启动通用 P1。** 第一轮建议优先跨两轮做同质量交付对照。现在将其后移，因为 F14 仍依赖具体启用模式，而第二轮明确把窗口的错误闭合作为应复核的条件。可信的完成证据也是随后计算效率所需的分母。

- **冻结对照。** 同一批原写者样本，固定配置、事件、输入和逻辑时钟。只改变 Manager 开始与封尾的相对顺序、原生身份可见性和是否中断。先核实际受信入口能否排除这些条件。
- **可衡量目标。** 在所列反例中，时序矛盾或已见身份变化被判为已核闭合的次数为 0。正常同轮与合法迟完成全部保留，连续读与恢复结论一致。证据不足单列待核，不能以拒绝全部样本换取零误判。
- **保护与停止。** 新增发送、改写旧窗、重复完成和原决定或用量的非预期变化均为 0。若可核宿主保证已排除反例，保留该条件及回归对照，零新增运行机制。若不能排除，才评估最小的时间核对与身份留证。出现误放或损害合法恢复即停止扩大，沿现有授权复核，禁止重放。

Mac 端复核只需先回答三个事实。受检窗口的时间源能否比较，首次见到的 Manager 轮次在断连后能否被唯一找回，以及当前团队是否启用 `queue_first`。任何一项未知都保留未知。本报告不启动后续任务。

[r1]: https://github.com/huajiexiewenfeng/codex-team-runtime/blob/dbb279f4109794434b5e9419ca448ba8018dfed4/docs/design/personal-mac-organization-context-rsi.md#L3-L15
[r2]: https://github.com/huajiexiewenfeng/codex-team-runtime/blob/e469a69f41d4da28131fcf2e7369164682009e0b/docs/reviews/personal-mac-20261229/round-2/01-verification.md#L5-L21
[r3]: https://github.com/huajiexiewenfeng/codex-team-runtime/blob/e469a69f41d4da28131fcf2e7369164682009e0b/docs/reviews/personal-mac-20261229/round-2/02-design.md#L7-L21
[r4]: https://github.com/huajiexiewenfeng/codex-team-runtime/blob/e469a69f41d4da28131fcf2e7369164682009e0b/docs/reviews/personal-mac-20261229/round-2/03-acceptance.md#L48-L56
[r5]: https://github.com/huajiexiewenfeng/codex-team-runtime/blob/ddbff8147a185dbc88fac792930380125fc4aed1/NORTHSTAR.md#L34-L45
[r6]: https://github.com/huajiexiewenfeng/codex-team-runtime/blob/ddbff8147a185dbc88fac792930380125fc4aed1/src/task-eval.mjs#L37-L48
[r7]: https://github.com/huajiexiewenfeng/codex-team-runtime/blob/e469a69f41d4da28131fcf2e7369164682009e0b/docs/reviews/personal-mac-20261229/round-2/01-verification.md#L17-L21
[r8]: https://github.com/huajiexiewenfeng/codex-team-runtime/blob/e469a69f41d4da28131fcf2e7369164682009e0b/docs/reviews/personal-mac-20261229/round-2/02-design.md#L243-L250
[r9]: https://github.com/huajiexiewenfeng/codex-team-runtime/blob/ddbff8147a185dbc88fac792930380125fc4aed1/docs/roles.md#L22-L24
[r10]: https://github.com/huajiexiewenfeng/codex-team-runtime/blob/dbb279f4109794434b5e9419ca448ba8018dfed4/docs/design/personal-mac-organization-context-rsi.md#L53-L71
[r11]: https://github.com/huajiexiewenfeng/codex-team-runtime/blob/e469a69f41d4da28131fcf2e7369164682009e0b/docs/reviews/personal-mac-20261229/round-2/02-design.md#L27-L42
[r12]: https://github.com/huajiexiewenfeng/codex-team-runtime/blob/ddbff8147a185dbc88fac792930380125fc4aed1/skills/ceo-session/SKILL.md#L54-L62
[r13]: https://github.com/huajiexiewenfeng/codex-team-runtime/blob/ddbff8147a185dbc88fac792930380125fc4aed1/python/src/codex_team_context/work_context.py#L33-L48
[r14]: https://github.com/huajiexiewenfeng/codex-team-runtime/blob/ddbff8147a185dbc88fac792930380125fc4aed1/python/src/codex_team_context/personal_wiki.py#L14-L23
[r15]: https://github.com/huajiexiewenfeng/codex-team-runtime/blob/ddbff8147a185dbc88fac792930380125fc4aed1/skills/manager-session/references/dynamic-pool.md#L67-L76
[r16]: https://github.com/huajiexiewenfeng/codex-team-runtime/blob/e469a69f41d4da28131fcf2e7369164682009e0b/docs/reviews/personal-mac-20261229/round-2/02-design.md#L48-L54
[r17]: https://github.com/huajiexiewenfeng/codex-team-runtime/blob/ddbff8147a185dbc88fac792930380125fc4aed1/python/src/codex_team_context/local_wiki.py#L98-L107
[r18]: https://github.com/huajiexiewenfeng/codex-team-runtime/blob/ddbff8147a185dbc88fac792930380125fc4aed1/python/src/codex_team_context/local_wiki.py#L148-L164
[r19]: https://github.com/huajiexiewenfeng/codex-team-runtime/blob/ddbff8147a185dbc88fac792930380125fc4aed1/python/src/codex_team_context/personal_scout.py#L283-L311
[r20]: https://github.com/huajiexiewenfeng/codex-team-runtime/blob/ddbff8147a185dbc88fac792930380125fc4aed1/python/src/codex_team_context/local_resident.py#L114-L125
[r21]: https://github.com/huajiexiewenfeng/codex-team-runtime/blob/ddbff8147a185dbc88fac792930380125fc4aed1/python/tests/test_personal_improve.py#L15-L23
[r22]: https://github.com/huajiexiewenfeng/codex-team-runtime/blob/ddbff8147a185dbc88fac792930380125fc4aed1/python/src/codex_team_context/personal_improve.py#L153-L158
[r23]: https://github.com/huajiexiewenfeng/codex-team-runtime/blob/ddbff8147a185dbc88fac792930380125fc4aed1/python/src/codex_team_context/personal_improve.py#L227-L236
[r24]: https://github.com/huajiexiewenfeng/codex-team-runtime/blob/e469a69f41d4da28131fcf2e7369164682009e0b/docs/reviews/personal-mac-20261229/round-2/02-design.md#L58-L70
[r25]: https://github.com/huajiexiewenfeng/codex-team-runtime/blob/e469a69f41d4da28131fcf2e7369164682009e0b/docs/reviews/personal-mac-20261229/round-2/02-design.md#L78-L92
[r26]: https://github.com/huajiexiewenfeng/codex-team-runtime/blob/e469a69f41d4da28131fcf2e7369164682009e0b/docs/reviews/personal-mac-20261229/round-2/03-acceptance.md#L71-L74
[r27]: https://github.com/huajiexiewenfeng/codex-team-runtime/blob/ddbff8147a185dbc88fac792930380125fc4aed1/scripts/task-foreground.mjs#L18-L39
[r28]: https://github.com/huajiexiewenfeng/codex-team-runtime/blob/ddbff8147a185dbc88fac792930380125fc4aed1/src/task-grant.mjs#L175-L184
[r29]: https://github.com/huajiexiewenfeng/codex-team-runtime/blob/ddbff8147a185dbc88fac792930380125fc4aed1/src/task-grant.mjs#L205-L216
[r30]: https://github.com/huajiexiewenfeng/codex-team-runtime/blob/ddbff8147a185dbc88fac792930380125fc4aed1/docs/owner-mail.md#L18-L30
[r31]: https://github.com/huajiexiewenfeng/codex-team-runtime/blob/ddbff8147a185dbc88fac792930380125fc4aed1/src/dispatch-runtime.mjs#L37-L52
[r32]: https://github.com/huajiexiewenfeng/codex-team-runtime/blob/ddbff8147a185dbc88fac792930380125fc4aed1/src/dispatch-runtime.mjs#L71-L98
[r33]: https://github.com/huajiexiewenfeng/codex-team-runtime/blob/ddbff8147a185dbc88fac792930380125fc4aed1/docs/owner-mail.md#L34-L40
[r34]: https://github.com/huajiexiewenfeng/codex-team-runtime/blob/e469a69f41d4da28131fcf2e7369164682009e0b/docs/reviews/personal-mac-20261229/round-2/02-design.md#L94
[r35]: https://github.com/huajiexiewenfeng/codex-team-runtime/blob/e469a69f41d4da28131fcf2e7369164682009e0b/docs/reviews/personal-mac-20261229/round-2/01-verification.md#L39-L45
[r36]: https://github.com/huajiexiewenfeng/codex-team-runtime/blob/e469a69f41d4da28131fcf2e7369164682009e0b/docs/reviews/personal-mac-20261229/round-2/02-design.md#L196-L207
[r37]: https://github.com/huajiexiewenfeng/codex-team-runtime/blob/ddbff8147a185dbc88fac792930380125fc4aed1/python/src/codex_team_context/personal_improve.py#L90-L114
[r38]: https://github.com/huajiexiewenfeng/codex-team-runtime/blob/ddbff8147a185dbc88fac792930380125fc4aed1/python/src/codex_team_context/rsi_capture.py#L190-L211
[r39]: https://github.com/huajiexiewenfeng/codex-team-runtime/blob/ddbff8147a185dbc88fac792930380125fc4aed1/scripts/advance_personal.py#L64-L98
[r40]: https://github.com/huajiexiewenfeng/codex-team-runtime/blob/e469a69f41d4da28131fcf2e7369164682009e0b/docs/reviews/personal-mac-20261229/round-2/01-verification.md#L47-L51
[r41]: https://github.com/huajiexiewenfeng/codex-team-runtime/blob/ddbff8147a185dbc88fac792930380125fc4aed1/python/src/codex_team_context/personal_improve.py#L132-L149
[r42]: https://github.com/huajiexiewenfeng/codex-team-runtime/blob/ddbff8147a185dbc88fac792930380125fc4aed1/python/src/codex_team_context/personal_improve.py#L222-L225
[r43]: https://github.com/huajiexiewenfeng/codex-team-runtime/blob/ddbff8147a185dbc88fac792930380125fc4aed1/scripts/rsi_goals.py#L326-L349
[r44]: https://github.com/huajiexiewenfeng/codex-team-runtime/blob/ddbff8147a185dbc88fac792930380125fc4aed1/scripts/rsi_goals.py#L351-L374
[r45]: https://github.com/huajiexiewenfeng/codex-team-runtime/blob/ddbff8147a185dbc88fac792930380125fc4aed1/python/src/codex_team_context/rsi_capture.py#L136-L175
[r46]: https://github.com/huajiexiewenfeng/codex-team-runtime/blob/e469a69f41d4da28131fcf2e7369164682009e0b/docs/reviews/personal-mac-20261229/round-2/02-design.md#L161-L166
[r47]: https://github.com/huajiexiewenfeng/codex-team-runtime/blob/ddbff8147a185dbc88fac792930380125fc4aed1/scripts/rsi_board_data.py#L909-L918
[r48]: https://github.com/huajiexiewenfeng/codex-team-runtime/blob/e469a69f41d4da28131fcf2e7369164682009e0b/docs/reviews/personal-mac-20261229/round-2/01-verification.md#L53-L57
[r49]: https://github.com/huajiexiewenfeng/codex-team-runtime/blob/e469a69f41d4da28131fcf2e7369164682009e0b/docs/reviews/personal-mac-20261229/round-2/02-design.md#L211-L231
[r50]: https://github.com/huajiexiewenfeng/codex-team-runtime/blob/ddbff8147a185dbc88fac792930380125fc4aed1/scripts/rsi_goals.py#L75-L92
[r51]: https://github.com/huajiexiewenfeng/codex-team-runtime/blob/ddbff8147a185dbc88fac792930380125fc4aed1/scripts/rsi_goals.py#L302-L349
[r52]: https://github.com/huajiexiewenfeng/codex-team-runtime/blob/e8fbed2aeaab0e7ff8793c2c948b8011732a3f48/docs/reviews/personal-mac-20261229/round-1/p0-acceptance.md#L30-L38
[r53]: https://github.com/huajiexiewenfeng/codex-team-runtime/blob/e469a69f41d4da28131fcf2e7369164682009e0b/docs/reviews/personal-mac-20261229/round-2/01-verification.md#L31-L37
[r54]: https://github.com/huajiexiewenfeng/codex-team-runtime/blob/ddbff8147a185dbc88fac792930380125fc4aed1/python/src/codex_team_context/team_registry.py#L184-L210
[r55]: https://github.com/huajiexiewenfeng/codex-team-runtime/blob/ddbff8147a185dbc88fac792930380125fc4aed1/python/src/codex_team_context/team_registry.py#L327-L342
[r56]: https://github.com/huajiexiewenfeng/codex-team-runtime/blob/ddbff8147a185dbc88fac792930380125fc4aed1/src/registry-adapter.mjs#L12-L22
[r57]: https://github.com/huajiexiewenfeng/codex-team-runtime/blob/ddbff8147a185dbc88fac792930380125fc4aed1/python/tests/test_registry_pool_status.py#L86-L108
[r58]: https://github.com/huajiexiewenfeng/codex-team-runtime/blob/ddbff8147a185dbc88fac792930380125fc4aed1/python/tests/test_registry_pool_status.py#L181-L199
[r59]: https://github.com/huajiexiewenfeng/codex-team-runtime/blob/e469a69f41d4da28131fcf2e7369164682009e0b/docs/reviews/personal-mac-20261229/round-2/01-verification.md#L23-L29
[r60]: https://github.com/huajiexiewenfeng/codex-team-runtime/blob/ddbff8147a185dbc88fac792930380125fc4aed1/python/tests/test_rsi_window.py#L28-L64
[r61]: https://github.com/huajiexiewenfeng/codex-team-runtime/blob/ddbff8147a185dbc88fac792930380125fc4aed1/scripts/rsi_board_data.py#L788-L806
[r62]: https://github.com/huajiexiewenfeng/codex-team-runtime/blob/e469a69f41d4da28131fcf2e7369164682009e0b/docs/reviews/personal-mac-20261229/round-2/02-design.md#L120-L129
[r63]: https://github.com/huajiexiewenfeng/codex-team-runtime/blob/dbb279f4109794434b5e9419ca448ba8018dfed4/docs/design/personal-mac-organization-context-rsi.md#L12-L15
[r64]: https://github.com/huajiexiewenfeng/codex-team-runtime/blob/ddbff8147a185dbc88fac792930380125fc4aed1/src/cli.mjs#L66-L81
[r65]: https://github.com/huajiexiewenfeng/codex-team-runtime/blob/ddbff8147a185dbc88fac792930380125fc4aed1/src/cli.mjs#L313
[r66]: https://github.com/huajiexiewenfeng/codex-team-runtime/blob/ddbff8147a185dbc88fac792930380125fc4aed1/src/runtime.mjs#L329-L332
[r67]: https://github.com/huajiexiewenfeng/codex-team-runtime/blob/ddbff8147a185dbc88fac792930380125fc4aed1/src/manager-inbox.mjs#L77-L86
[r68]: https://github.com/huajiexiewenfeng/codex-team-runtime/blob/ddbff8147a185dbc88fac792930380125fc4aed1/src/manager-inbox.mjs#L153-L164
[r69]: https://github.com/huajiexiewenfeng/codex-team-runtime/blob/ddbff8147a185dbc88fac792930380125fc4aed1/src/manager-inbox.mjs#L120-L126
[r70]: https://github.com/huajiexiewenfeng/codex-team-runtime/blob/ddbff8147a185dbc88fac792930380125fc4aed1/src/manager-inbox.mjs#L138-L144
[r71]: https://github.com/huajiexiewenfeng/codex-team-runtime/blob/ddbff8147a185dbc88fac792930380125fc4aed1/python/src/codex_team_context/personal_scout.py#L190-L200
[r72]: https://github.com/huajiexiewenfeng/codex-team-runtime/blob/ddbff8147a185dbc88fac792930380125fc4aed1/python/src/codex_team_context/personal_scout.py#L266-L274
[r73]: https://github.com/huajiexiewenfeng/codex-team-runtime/blob/ddbff8147a185dbc88fac792930380125fc4aed1/python/src/codex_team_context/personal_night.py#L356-L365
[r74]: https://github.com/huajiexiewenfeng/codex-team-runtime/blob/ddbff8147a185dbc88fac792930380125fc4aed1/python/src/codex_team_context/personal_window.py#L322-L355
[r75]: https://github.com/huajiexiewenfeng/codex-team-runtime/blob/ddbff8147a185dbc88fac792930380125fc4aed1/examples/personal_window.md#L35
[r76]: https://github.com/huajiexiewenfeng/codex-team-runtime/blob/ddbff8147a185dbc88fac792930380125fc4aed1/python/tests/test_personal_window.py#L19-L54
[r77]: https://github.com/huajiexiewenfeng/codex-team-runtime/blob/ddbff8147a185dbc88fac792930380125fc4aed1/scripts/rsi_board_usage.py#L110-L137
[r78]: https://github.com/huajiexiewenfeng/codex-team-runtime/blob/ddbff8147a185dbc88fac792930380125fc4aed1/scripts/rsi_board_data.py#L1057-L1088
[r79]: https://github.com/huajiexiewenfeng/codex-team-runtime/blob/ddbff8147a185dbc88fac792930380125fc4aed1/scripts/rsi_board_meter.py#L711-L738
[r80]: https://github.com/huajiexiewenfeng/codex-team-runtime/blob/ddbff8147a185dbc88fac792930380125fc4aed1/scripts/rsi_board_data.py#L264-L295
[r81]: https://github.com/huajiexiewenfeng/codex-team-runtime/blob/ddbff8147a185dbc88fac792930380125fc4aed1/python/src/codex_team_context/team_registry.py#L652-L685
[r82]: https://github.com/huajiexiewenfeng/codex-team-runtime/blob/ddbff8147a185dbc88fac792930380125fc4aed1/python/src/codex_team_context/team_policy.py#L79-L110
[r83]: https://github.com/huajiexiewenfeng/codex-team-runtime/blob/ddbff8147a185dbc88fac792930380125fc4aed1/python/tests/test_registry_cutover.py#L199-L227
[r84]: https://github.com/huajiexiewenfeng/codex-team-runtime/blob/ddbff8147a185dbc88fac792930380125fc4aed1/docs/task-foreground.md#L37-L47
[r85]: https://github.com/huajiexiewenfeng/codex-team-runtime/blob/ddbff8147a185dbc88fac792930380125fc4aed1/scripts/task-foreground.mjs#L25-L38
[r86]: https://github.com/huajiexiewenfeng/codex-team-runtime/blob/ddbff8147a185dbc88fac792930380125fc4aed1/python/tests/test_personal_window.py#L84-L104
[r87]: https://github.com/huajiexiewenfeng/codex-team-runtime/blob/ddbff8147a185dbc88fac792930380125fc4aed1/python/tests/test_personal_window.py#L122-L161
[r88]: https://github.com/huajiexiewenfeng/codex-team-runtime/blob/ddbff8147a185dbc88fac792930380125fc4aed1/examples/personal_window.md#L19-L24
[r89]: https://github.com/huajiexiewenfeng/codex-team-runtime/blob/ddbff8147a185dbc88fac792930380125fc4aed1/python/src/codex_team_context/personal_window.py#L204-L247
[r90]: https://github.com/huajiexiewenfeng/codex-team-runtime/blob/ddbff8147a185dbc88fac792930380125fc4aed1/python/src/codex_team_context/personal_flow_chain.py#L282-L310
[r91]: https://github.com/huajiexiewenfeng/codex-team-runtime/blob/ddbff8147a185dbc88fac792930380125fc4aed1/scripts/rsi_board_data.py#L434-L476
[r92]: https://github.com/huajiexiewenfeng/codex-team-runtime/blob/ddbff8147a185dbc88fac792930380125fc4aed1/scripts/rsi_board_data.py#L559-L581
[r93]: https://github.com/huajiexiewenfeng/codex-team-runtime/blob/ddbff8147a185dbc88fac792930380125fc4aed1/python/src/codex_team_context/personal_window.py#L138-L161
[r94]: https://github.com/huajiexiewenfeng/codex-team-runtime/blob/ddbff8147a185dbc88fac792930380125fc4aed1/python/src/codex_team_context/personal_window.py#L251-L294
[r95]: https://github.com/huajiexiewenfeng/codex-team-runtime/blob/ddbff8147a185dbc88fac792930380125fc4aed1/python/src/codex_team_context/personal_window.py#L186-L204
[r96]: https://github.com/huajiexiewenfeng/codex-team-runtime/blob/ddbff8147a185dbc88fac792930380125fc4aed1/scripts/rsi_board_data.py#L511-L525
[r97]: https://github.com/huajiexiewenfeng/codex-team-runtime/blob/ddbff8147a185dbc88fac792930380125fc4aed1/python/tests/test_rsi_window.py#L114-L125
[r98]: https://github.com/huajiexiewenfeng/codex-team-runtime/blob/ddbff8147a185dbc88fac792930380125fc4aed1/python/tests/test_registry_pool_status.py#L25-L42
[r99]: https://github.com/huajiexiewenfeng/codex-team-runtime/blob/ddbff8147a185dbc88fac792930380125fc4aed1/src/store.mjs#L9-L10
[r100]: https://github.com/huajiexiewenfeng/codex-team-runtime/blob/ddbff8147a185dbc88fac792930380125fc4aed1/python/src/codex_team_context/runtime_link.py#L47-L85
[r101]: https://github.com/huajiexiewenfeng/codex-team-runtime/blob/e469a69f41d4da28131fcf2e7369164682009e0b/docs/reviews/personal-mac-20261229/round-2/01-verification.md#L17-L20
[r102]: https://github.com/huajiexiewenfeng/codex-team-runtime/blob/ddbff8147a185dbc88fac792930380125fc4aed1/python/tests/test_rsi_goals.py#L17-L26
[r103]: https://github.com/huajiexiewenfeng/codex-team-runtime/blob/ddbff8147a185dbc88fac792930380125fc4aed1/python/tests/test_rsi_goals.py#L66-L85
[r104]: https://github.com/huajiexiewenfeng/codex-team-runtime/blob/ddbff8147a185dbc88fac792930380125fc4aed1/scripts/rsi_goals.py#L123-L157
[r105]: https://github.com/huajiexiewenfeng/codex-team-runtime/blob/ddbff8147a185dbc88fac792930380125fc4aed1/python/tests/test_rsi_board_usage.py#L15-L21
[r106]: https://github.com/huajiexiewenfeng/codex-team-runtime/blob/ddbff8147a185dbc88fac792930380125fc4aed1/python/tests/test_rsi_board_meter.py#L25-L63
[r107]: https://github.com/huajiexiewenfeng/codex-team-runtime/blob/ddbff8147a185dbc88fac792930380125fc4aed1/python/tests/test_rsi_board_meter.py#L130-L155
[r108]: https://github.com/huajiexiewenfeng/codex-team-runtime/blob/ddbff8147a185dbc88fac792930380125fc4aed1/scripts/rsi_board_usage.py#L29-L34
[r109]: https://github.com/huajiexiewenfeng/codex-team-runtime/blob/ddbff8147a185dbc88fac792930380125fc4aed1/scripts/rsi_board_meter.py#L669-L696
[r110]: https://github.com/huajiexiewenfeng/codex-team-runtime/blob/ddbff8147a185dbc88fac792930380125fc4aed1/examples/rsi_meter.md#L12-L14
[r111]: https://github.com/huajiexiewenfeng/codex-team-runtime/blob/e469a69f41d4da28131fcf2e7369164682009e0b/docs/reviews/personal-mac-20261229/round-2/03-acceptance.md#L75-L77
[r112]: https://github.com/huajiexiewenfeng/codex-team-runtime/blob/ddbff8147a185dbc88fac792930380125fc4aed1/web/rsi/app.js#L199-L204
[r113]: https://github.com/huajiexiewenfeng/codex-team-runtime/blob/ddbff8147a185dbc88fac792930380125fc4aed1/web/rsi/app.js#L658-L662
[r114]: https://github.com/huajiexiewenfeng/codex-team-runtime/blob/e469a69f41d4da28131fcf2e7369164682009e0b/docs/reviews/personal-mac-20261229/round-2/02-design.md#L194-L207
[r115]: https://github.com/huajiexiewenfeng/codex-team-runtime/blob/e469a69f41d4da28131fcf2e7369164682009e0b/docs/reviews/personal-mac-20261229/round-2/02-design.md#L269-L281
[r116]: https://github.com/huajiexiewenfeng/codex-team-runtime/blob/e469a69f41d4da28131fcf2e7369164682009e0b/docs/reviews/personal-mac-20261229/round-2/03-acceptance.md#L13-L24
[r117]: https://github.com/huajiexiewenfeng/codex-team-runtime/blob/e469a69f41d4da28131fcf2e7369164682009e0b/docs/reviews/personal-mac-20261229/round-2/03-acceptance.md#L40-L46
[r118]: https://github.com/huajiexiewenfeng/codex-team-runtime/blob/e469a69f41d4da28131fcf2e7369164682009e0b/docs/reviews/personal-mac-20261229/round-2/03-acceptance.md#L85-L98
