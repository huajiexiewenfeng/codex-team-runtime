# codex-team-runtime 第三轮专项架构与代码评审报告

**评审范围**　个人 Mac，`personal-mac`，固定快照 [1108c3e8e5bdc9d2768b0a25f9bd62a06184ee19][snap]。只读技术意见，不构成开发、切换、部署或业务试验授权。

## 1. 执行摘要

**裁决 B，有条件通过。** 第二轮要求修的三个核心反例在指定条件下均已消除。当前版本可在既有授权、单根、同版装配、可人工核对的范围内继续使用。扩大自动恢复、管理写入或根据闭合数自动推广，证据仍不足。

| 问题 | 裁决 | 直接依据 |
|---|---|---|
| A04 | 原反例通过，完整条款部分解决 | 合法提前回执不再误拒，已记录的晚开始不能闭合。但写者正在发布文件时仍可短暂误拒，最后一整个目录消失还可能漏报缺口 |
| A05 | 已稳定绑定的原轮通过，未绑定的首次认定有条件通过 | 锚定 A 后换 B、改开始值、丢失、双匹配均停。退出时没有锚，恢复只能证明当下唯一可见的匹配。零新增投递和正确归属需要分别举证 |
| 续窗定位 | 通过限定验收 | 37→37、37→39、99→99/100/101、286→288、288→288 七组恢复正确。生产仍从 1 起，无任意续跑和跨根合并 |
| 稳定运行 | 保持原范围，未发现需要整套回退的证据 | 问题主要影响证据判读或造成保守停机。未核实 Mac 真实 v2 中断恢复成功、长期故障率或业务回报 |
| 进入 P1 | 可以准备一个窄项的验收，本轮不启动 | 先补第 3 节的窗口边界，保留 A07 对管理写路径的限制。无须人为制造线上事故或等待一次偶然中断 |

**如果只选下一项，我选 F09/A21。** 让一条复看意见只消除复核者当时看过的那版结果。这个错误只需要两次合法操作交错，我在固定版复现了 12% 达标变成 7% 未达标后，旧意见把新结果的待办清空。它会让团队漏掉一次应该改变判断的机会。

### 版本与方法

GitHub 查询的 `personal-mac` 分支头与固定 SHA 一致。[第二轮基线][base] → [55d65f5 读端][one] → [b7bc45d 写端][two] → [1108c3e][snap] 各相邻比较均前进 1 个提交、落后 0 个。[两次修复合计][compare] 8 个文件，含 4 个产品文件、2 个测试和 2 个示例。最后一提交只涉及评审目录的 README 和验收报告。未用 main 或后续版本。下载的关键源码、指定测试和文档按 Git 文件对象摘要核对。

按源码与差异、测试与接口、[原设计][org]和[第二轮设计][design]、[验收矩阵][matrix]及[独立评审][r2]、最后[第三轮脱敏报告][accept]的顺序审阅。指定公开材料均可读取。回归和补充反例使用临时目录、模拟身份、合成 RPC、时钟和队列。没有连接真实线程、模型、服务或私人仓库。未改项目源码、未提交、未部署、未启动 P1。

下文行号均对应固定快照。W 为 [personal_window.py][W]，C 为 [personal_flow_chain.py][C]，N 为 [personal_night.py][N]，D 为 [scripts/rsi_board_data.py][D]，UI 为 [web/rsi/app.js][UI]。Python 模块位于 `python/src/codex_team_context/`。

## 2. 上轮 F12 及相邻问题复核

| 原问题与反例 | 当前实现与验证 | 结论 | 剩余边界 |
|---|---|---|---|
| A01–03 两种首研路径、旧协议、192/288 | D 369–446、648–820 按协议和实际路由读取。新旧写读对照及 [窗口集成测试][T3] 通过 | 已解决 | 限已声明格式和当前根，历史普遍兼容仍需逐样本判断 |
| A04 三跳角色在传输返回前已写说明或回执，旧版误拒 | W 218–256 先意图再调用，D 554–609 识别合法前缀。[test_inflight][T3] 505–543 三次均拒绝 0、待完成 1、闭合 0 | 已解决 | 正在发布的临时文件另见 R32 |
| A04 单有 closed、错事件、缺锚带证明、越级验证、伪终件 | D 539–645 核文件集和摘要。错误只丢弃该件候选计数，验证失败前的 `closed += 1` 未进入总数。[T3][T3] 505–645、705–797 | 已解决 | 当前合法前缀尚不能区分慢写与永久缺件。全件一致重造超出本地摘要的证明能力 |
| A04/A05 封尾后才开始仍闭合，反向担心合法迟完成被拒 | W 159–194、D 459–485、621–645。独立对照晚 0.5 秒开始报 `wrong_turn`，封尾已开始、晚 5 秒完成可恢复。v1/v2 读端也有 0、1、5 秒对照 | 已解决 | 比较的是记录值。相同整数秒及真实写回执者不能由此证明 |
| A05 已见 pending A，8 次断读后仅有同文异号 B | C 245–311，W 71–75、159–194、329–390。持久原轮锚跨恢复保存。独测 B 拒绝，A 成功，缺 A 报 `missing_target`，双匹配报 `unexpected_target`，各组新增发送 0 | 已解决 | 须先有稳定匹配，单页上出现过 A 还不足以绑定 |
| A05 同 ID 改开始时间、历史不全、第一次稳定匹配前断连 | [原轮测试][T2] 151–216，C 253–311 拒改值、缺链、超限或冲突。空锚恢复时只给符合时间的 B 可闭合 | 部分解决 | 当前历史可证唯一，不足以排除从未可见的 A。见 R34 |
| A05 再次中断、证明与终件分离 | W 57–58、315–349。[T2][T2] 216–236、345–419 和独立断点均显示停住，无重发 | 原判断不成立 | 若把“拒绝自动补齐”定为缺陷，[写端约定][spec] 39–51 已明确限定可恢复条件。可用性有代价 |
| A05 正常与恢复证明混用 | W 322–325、390，D 519–536、640–645。连续为显式 null，恢复核根退出原字节、事件号、封尾、锚和双钟。同尾可恢复退出不能声称连续完成 | 已解决 | 读者对缺失或不可读退出仍允许无依赖的普通件。整体改写多份文件无法靠摘要排除 |
| 续段从 37 起却按目录数量找 01 或 03 | W 37–56、280–304、334–342 用起号、退出号和规范目录。七组正控及双进程对照通过 | 已解决 | 恢复检查前序终件，未复演每件全部历史。看板尾缺另见 R31 |
| A04 所有异常都能按件准确显示 | D 821–932 两次核修订，普通坏件通常隔离。缺尾与发布中误拒已复现 | 部分解决 | 根信任材料发生变化可使本次整窗不可核。重复轮次和间隔依赖也会波及后件 |
| A07 Python 与 Node 对同一状态原件的解码不同 | [runtime_link.py][link] 47–85、[store.mjs][store] 9、[team_registry.py][registry] 184–210 未随本次改变。独测 BOM 差异仍在 | 仍然存在 | 未证明本机有异常原件或本次引入回归 |
| 真实 v2 中断后跨进程恢复，及业务提效 | 公开材料仅有隔离运行和旧窗实数 | 证据不足 | 不以已安装、回归成功替代现场事实 |

### 写入与读取的实际顺序

1. W 23–80 先锁规范根，校验外部 guard、配置、指纹、身份与时间。新根独占写 `once.json`。恢复走专门分支。W 393–464 依次写扫描、结果，必要时保存候选。无上送以 `no_send` 结束。首研为 CEO 时经过 Liaison，首研为 Liaison 时直接衔接 Manager。
2. 每跳在 W 206–256 核额度、目标和快照，保存意图后才投递。角色可能先落说明和回执，传输记录等调用返回才写。研究角色须经 [personal_resume._receipt][resume] 33–38、[personal_flow._snapshot][flow] 9–13 和原生链核验后写 verified。静默写 `quiet` 结束。
3. Manager 先写 `closed.json`。W 258–269 将当时的文件摘要、once 摘要、双钟封成 tail。C 133–164、245–311 核五个线程、每角色最多含锚 32 轮、分页连续、首尾快照稳定、消息唯一和各时点顺序。首次可信 pending 或已完成匹配落 `manager-anchor.json`。最后先写 `resume-proof.json` 再写 `finished.json`。
4. W 112–138、169–196 只重查读操作。封尾后可识别断读累计第 8 次停止，间隔 5 秒，不稳定结果最多 5 次，合法 pending 每 15 秒重查。300 秒约束的是发起重查，原授权截止始终有效。恢复只认 v2 的 `closed_proof / read_unavailable`，保留原 exit，补核最后一件后返回。
5. [读端约定][spec2] 与 D 827–932 先在事件局部累积，再复查目录修订后汇总。D 1063–1072 的旧 `observations` 在拒绝、缺号、越界时置空。UI 677–694 展示 `windowCoverage` 的已核数和缺口。统计只解释接力，不替代正式决定、生产生效、独立验证或业务结果。

## 3. 新发现与最小处置

本轮没有证据表明现有授权范围必须整体停机。下面的“重要”表示影响某项结论可信度，应限制该结论的用途。“建议”表示有规避办法或风险受限。模拟反例说明判据有缺口，不能据此推算现场频率。

### R31　重要，已复现。可恢复的最后一件整目录丢失，看板仍报完整覆盖

- **位置与前提**　D `_window` 436–446、`_coverage` 838–860、925–937，W `segment_snapshot` 280–304。稳定可读的 v2 退出指向 39，37、38 已完成。
- **最短对照**　原根 37–39，退出为 `closed_proof/read_unavailable`。隔离移走整个 39 目录，保留 exit。恢复报 `changed`。看板给出 37–38、闭合 2、缺号 0、`partial=false`，旧 observations 仍返回四项各 2。移回原目录即可按 39 恢复。
- **期望与影响**　37、38 应保留，39 应列为已知缺失。没有多算闭合，但少了已知分母，且可能隐藏一次待核。根因为覆盖终点来自 `max(slots)`，退出只在对应证明存在时使用。
- **最小修正**　对通过结构、范围、时钟核验的这类退出，把 seq 作为预期末号的附加证据。末件缺失、退出后多号、同号错尾均提示矛盾。无目录时同样能给出缺口。不要据普通退出猜测计划中尚未发生的编号。
- **验收和回退**　测丢末件、全空、段内缺号、尾后追加、合法恢复、普通退出和损坏退出。保留无依赖前件。若正常窗口被抹掉，撤下新增覆盖判断，受影响窗口标范围待核。不得补目录。

### R32　建议，已复现。单文件发布中的合法暂态仍会被拒绝

- **位置与前提**　N `save` 155–164，D `read` 77–87、`_relay.take` 548–553、`_single` 652–659、`_coverage` 868–905、923。看板读取期间写者恰好暂停。
- **最短对照**　在真实保存函数向事件目录发布 finished 时，分别停在 link 前、link 后 unlink 前。两次均得到拒绝 1、待完成 0、闭合 0，后者链接数为 2。保存完成后恢复闭合 1、拒绝 0。另测到期后稳定空目录仍为 pending。
- **期望与影响**　发布中的可疑状态应暂缓认定，若附件持续非法再拒绝。空目录单列未成件，不可算扫描。影响是短时红灯或旧概况消失，没有误投递。进程被杀也可能让临时残件长期存在。
- **最小修正**　复用现有读取节奏和写者锁状态，对疑似发布中的异常只做一次有界复读或下次刷新再判。持续异常仍报错，不放宽硬链接、未知文件或权限校验。空目录到期从待完成移至未成件。
- **验收和回退**　覆盖两个暂停点、恢复、永久残留、无关文件和过期空目录。稳定非法件若被接受，恢复保守拒绝，保留原件。

### R33　重要，已复现。前序角色可以出现“先核验、后完成”的矛盾

- **位置与前提**　W `send` 243–253、`proof` 185–194、`restore` 379–386，C `_validate` 216–236，D 584–590、645、504–515。需要原生读端对同一研究轮返回改变后的完成值，或最终链记录存在同类矛盾。
- **最短对照**　CEO 完成并核验均在 T+35，Liaison 意图为 T+43，Manager 已锚定后断读。恢复时只将合成 RPC 中同一 CEO 轮的完成值改到 T+40。原有文件不变，返回 `recovered_closed`，看板闭合 1、拒绝 0、覆盖完整，新增发送 0。改到 T+44 会触发 `stale_snapshot`。连续路径亦可复现。
- **期望与影响**　已核验的完成轮不应在核验之后才完成。当前只核到下一跳意图的上界，未使用更早的 verified.at。影响是前序矛盾未拦截，不能据此说已绑定 Manager 被替换。尚无真实宿主改史证据。
- **最小修正**　复用已保存的 verified 时间，在连续、恢复和读端比较每个已核角色匹配轮的 completedAt 与 verified.at。先核实宿主精度。确定矛盾不计闭合，精度不足单列未知，无须给每个角色再增锚文件。
- **验收和回退**　CEO、Liaison 各测等于、晚于验证但早于下一意图、晚于下一意图，含两种首研。若误拒合法同秒记录，先停该项强判，保留对照，不改写旧账。

### R34　建议，信任边界与保守误拒。空锚首次认定和时间表示

- **位置与前提**　C 25–39、245–311，W 159–167、344–352，D 459–463、519–536、625–630。区分已稳定绑定和尚未形成完整匹配。
- **最短对照**　首次读全断导致 exit 锚为 null。恢复只给同文、合时、不同 ID 的 B，模拟不可见 A 被替换，结果闭合 1。已有 A 锚则 B 报 `wrong_turn`。报告的开始值晚于 tail 0.01 秒会拒绝，物理晚 0.8 秒但只报告同一整数秒的输入可通过。另将已锚定的整数时刻从浮点表示改为同值整数，写端因重新编码后摘要不同而拒绝。
- **期望与影响**　空锚只足以支持“恢复时首次核定”。B 需要历史缺失或替换的假设，不能描述为真实换轮。JSON 数值表示漂移只导致停机。双钟漂移小于 5 秒约束本机计时，不是原生轮的 5 秒宽限。开始不晚于封尾也不能证明该轮写了此前的回执。
- **最小处置**　区分“退出前已绑定”和“恢复时首次匹配”，用现有 exit 字段即可。确认时间单位、精度及历史可见性。若宿主可能切换整数与浮点，核过原始锚摘要后按类型安全的数值比较，保留原字节。不要模糊匹配或扩大时间容差。
- **验收和回退**　查同秒、跨秒、同值不同表示、改值、断页、双匹配和 A 消失。若不能证明同源，保留待核，暂停依赖强身份的后续动作。

### R35　重要，已复现。坏的本地包向外部同键项传递了目标资格

- **位置与前提**　D `snapshot` 1078–1137、`outcomes` 994–1036，[rsi_goals.anchor][G] 106–107。配置同时有团队 roots 和额外 pack，双方存在相同团队、轮次和改动 ID。
- **最短对照**　创建原项并冻结目标。外包同键但改标题、首历史时间及测量值。两包均合法时冲突项被排除。仅给本地包加一条缺 receiptId 的回执后，看板报 1 条问题，却给外包项套用原目标，出现 `met / 0`。完全拿掉本地包，外包仍在但没有该目标。
- **期望与影响**　失败包不得提供目标关联。`local[k]` 在整包检查完成前已写入，而 `batch` 未被接纳。可误报目标达标，理论上也可影响计量候选资格。未证明发生实际计费或正式决定变更。这是既有跨账问题，与 v2 窗口无因果证据。
- **最小修正**　把本地锚与本包 items、receipts 一起暂存并在整包通过后合并，最终选中项再核来源与锚。冲突键不可继承资格。
- **验收和回退**　合法双包冲突、坏本地包、缺本地包、不同键和正常原包交叉测试。回退时只停有歧义的目标关联，保留原账。

## 4. 可靠性、并发和复杂度

| 机制或中断点 | 能保证的行为 | 不能保证的行为 |
|---|---|---|
| 同根目录 flock，W 23–27、79–80、306–313 | 独立双进程对照中，先入者在模拟 RPC 内持锁，后入者报 BlockingIOError。先入者完成后再次进入 blocked，仅新增 39 的证明与终件，旧文件改动 0 | 锁针对合作进程和同一目录对象。跨根单实例、授权原件和代码指纹依赖受信 guard，不能由该锁证明 |
| 文件摘要和段快照，W 95–110、271–313 | once、退出、尾件与已记文件可检测持续改动。段内要求规范目录集合，比较目录身份和前序 finished 身份、摘要，允许指定工作目录但不采信其内容 | 前序只验终件和基本时间，不重审全部历史。摘要不证明作者，不防同权限整套替换。读端按目录修订复核，仍无跨文件同一时刻快照 |
| 排他发布，N 155–164 | 临时文件 flush、文件 fsync、硬链接独占创建，已有同名文件不被覆盖 | 无多文件事务、无父目录持久化承诺。检查后到发布前仍有时间差。首次写锚也早于两个最终提交点 |
| 意图后、传输前后或 closed 后无 tail | 未知结果不自动重投，旧根不能再次启动 | 不证明外部没有执行。交原 Manager 查原生记录，禁止靠新号重发 |
| tail 或锚已在，未写可恢复 exit | 强杀不必然产生退出记录，不能自动恢复。已知锚且原 exit 有效才可能再次核验 | 不是通用断点续跑。空锚退出后首次恢复落锚再断，旧退出与新锚不匹配，按契约停住 |
| proof 已在但 finished 不在 | 注入中断后再次恢复 blocked，看板闭合 0。finished 已在也不重做 | 不自动补齐半提交。完成后即使原 exit 仍在，恢复也不能继续调度 |
| STOP、过期、额度或用户工作插入 | N 368–398 校验 STOP、身份和双钟，W 140–145、206–231 两次核额和目标快照，W 419–447 HID 忙时机械采样。必要角色忙时等待或换首研 | HID 不是连续抢占，额度不是预留，已发动作无法撤回。发送和落盘前仍有最后间隙。恢复不新增模型投递，也不重新执行新投递的额度门槛 |

**版本组合。** 实际加载基线读写模块和固定版做了离线对照。v1 正常样本在两代读者均闭合 5 件。新读者对 v1 加强开始时间约束，不能承诺所有旧件计数恒等。旧读者遇 v2 直接拒绝解析，不能以旧读者兜底。新写者配旧链遇 pending 时缺 `startedAt`，在三跳已投后报 KeyError，未闭合。旧写者配新链在该样本能走完，仍无持久锚。保持先读端、再同版写者与链模块。旧普通协议上限 192，合规旧密集协议与 v1/v2 上限 288。未知版本不降级。

**续段与回退。** 按整数集合与规范名字定位，目录顺序无关。缺起号、布尔、越界或起号漂移破坏绑定时停止。01 与 001、超界、额外文件和段内缺号不可用目录数量抵消。恢复不扫描父级或其他根，配置根是否确属原授权由 guard 保证。单根读取符合当前授权和产品范围。没有跨根业务报表需求时不增加自动发现或合并。回退先停新入口、核清在途，保留 v2 兼容读者，旧程序只使用全新批准根。不删 once，不改编号，不补造锚或重发。

**复杂度裁决。** 保留一次性入口、原轮锚、退出摘要、两次写前复核和独立读者。两次复核中间确实有一次落盘。优先共享协议字段定义、时间关系表和正反样本，让读写两端分别验证。复用既有 verified、exit 和原生回执。最多 288 件的线性段检查只在恢复入口和两个提交点运行，暂不值得引入数据库、事务协调器、常驻守护进程或新增审批席。

**组织与隔离。** 这条研究路由不要求所有团队复制五席组织。CEO 管战略和例外，行政总监汇总依赖与异常，Manager 对交付负责，Liaison 跟踪业务证据，Worker 按授权执行或复算。CEO 先研、Liaison 读其说明后质疑属于顺序复核，五线程身份不同不能证明盲判。高影响结论才需同版中性输入、先分别记录再披露。闭合统计不改变授权、独立性或正式采纳。

## 5. 现场证据和仍待核实事项

**读开发验收报告之后，我调整了对兼容性和装配状态的置信度，未改变 B 的裁决。** 独立初判是三个原反例已修，单根覆盖、前序时间和未绑定身份仍有限制。[验收报告第 3–4 节][accept] 的跨进程正反例、旧数据四组对照和正式读取证据增强了前半项。第 6 节明确了同秒、同权限、跨文件和宿主历史前提。报告没有解决 R31–R35。第 5 行“在对应隔离样本中均未再现”成立，扩大为所有合法中间状态或所有历史均已证实则不成立。

| 层级 | 可支持的结论 | 空白 |
|---|---|---|
| 已实现、已测试 | 我在 Linux、Python 3.12.16 跑指定六组，依用户列序 21、17、30、18、25、10，合计 121 项通过。Node 24.24.0 页面脚本语法通过。附加合成对照另计 | 未执行全仓回归，未独立做页面视觉验收。团队另报 912 项及另测 20 项，不能相加。一次准备超时根因未定 |
| 已安装 | 团队报告称新版写者与配套模块已安装，两版 Python 装配检查通过 | 未登录 Mac 复核文件及真实 guard |
| 进程已加载 | 团队报告正式看板已加载新读者，写者可按需装配 | 不等于某个真实 v2 窗口正在使用该版本 |
| 真实数据对照 | 团队称三段旧样本的扫描/本地完成/首研/闭合为 42/8/42/6、36/3/1/0、28/12/0/0，共 106 次扫描。42、64 仍未闭合。仅首段正式绑定 | 后两段为副本。未取得私有原件，不能证明全历史或真实 v2 恢复。无需为此人为打断线上工作 |
| 业务价值 | 报告称 7 队、61 轮、88 项改进、10 条历史核验记录在所选对照中一致。69 项用量部分覆盖，19 项缺回执 | 缺少同质量对照、完整成本、人工投入和真实平台结果，不能宣称节省或增收 |

**测试充分性。** [原写者夹具][T1] 58–150 的 RPC、时间、队列和 guard 都有替身。[T2][T2] 71–108、115–166、345–419 检查了原字节绑定、停机时文件存在性和投递列表。[T3][T3] 505–543 在传输返回前实际读取，明显强于逆序删除文件。局限包括成功路径部分断言只比发送数与总量，v1/v2 有些样本由同一生成器转换，夹具常给三跳完全相同的时间，不能发现 R33，普通断点也错过 N.save 内部间隙。[旧流程][T4]、[匹配链][T5]、[旧看板][T6] 补充原路径，不替代真实宿主验证。

**自然出现真实中断时**，在既有授权内按原件复核版本、起止号、退出前是否已锚定、原生轮和时基、证明及终件变化、新增发送为零、再入不产生副作用及页面显示。首次恢复才绑定须单标。无此样本前可做不依赖自动恢复的工作，不宜宣传线上恢复已验收或扩大无人值守权限。

## 6. 下一阶段排序和验收条件

下表按当前个人 Mac 场景的行动收益排序。可能性为触发条件判断，不是线上概率。成本与维护列越低越有利。R31–R33 属本次验收补证，未折算为新平台项目。

| 排序与方向 | 严重度 | 发生可能性 | 业务价值 | 实现成本 | 维护复杂度 | 证据充分性 |
|---|---|---|---|---|---|---|
| 1 F09/A21 复看绑定 | 高，漏掉反证 | 中高，合法交错即可 | 很高 | 低至中 | 低 | 当前版双会话复现 |
| 2 文章或视频单渠道验证 | 高，投资方向可能错误 | 效果未知，证据缺口确定 | 最高 | 开发低，采样中 | 低 | 缺实际对照 |
| 3 F16/A17 用量冲突 | 高，可能误导预算 | 中，需来源重合 | 高 | 中 | 中 | 当前版组件复现，现场比例未知 |
| 4 F08/A10、A11、A16 历史与跨账 | 高，错误关联或失去追溯 | 来源变化中，坏包同键低 | 高 | 局部低，全面中高 | 中高 | R35 已复现，历史事实未查 |
| 5 A07 原件一致性 | 高，管理入口分歧 | 规范生成时低 | 当前中，扩写前高 | 低至中 | 低 | 解码差异实测，安装差异未知 |
| 6 F14 队列结算 | 启用后高，可能阻断交付 | 本机模式未知 | 启用后很高 | 核实低，修改中 | 中 | 代码明确，上轮 CLI 对照，本机未知 |

1. **F09/A21。** [rsi_goals.py][G] 75–92、123–157、302–349。`pending` 没有返回复核者所见版本，`follow` 在写锁内以提交时的全部观测更新 reviewed。目标 10%，A=12%、B=7%。先对 A 提交 hold 再入 B，得到 miss 和一条 review。先入 B 再提交对 A 的旧 hold，仍 miss 却待办为空。建议读取时返回目标修订、有效观测、口径、保护及冲突状态的事实版本，提交时在原锁内复核。旧意见可留史，不能清掉新版本。两种顺序均应保留 B 一次，复看 B 后重放为零，无关补录不重开，有效新反证重开。旧端无法证明所见版本时保留待核。回退只撤自动清账，不改历史决定。
2. **真实业务验证。** 先核哪个平台能提供同口径发布版本、时点、分子和分母。优先一个平台、一种内容，只改一个变量。视频可测前三秒留存，保护每千播放新增关注。若视频没有可靠数据，改选公众号打开率与每千阅读新增关注。事前固定窗口、基线、样本和停止条件，按作品分列，记录同质验收、返工、人工分钟、交付时长、云端用量及覆盖、本地机时。样本不足或保护项恶化不扩大。自然流量只支持观察，不能据此证明因果。
3. **F16/A17。** [rsi_board_usage.merge][U] 109–137 剔除争议回执后仅返回受影响的键。D 1125–1156 再调用 [rsi_board_meter.group_costs][M] 711–738。固定版组件组合复现同号 650 与 120 冲突，独立 8 保留，再引入自动 125 后变成 `conflict/133`。没有 8 时由未知变 125。UI 658–662 的冲突已排除提示过强。传递争议整轮和切片集合，最终只保留 8 或未知。互换输入、迟到、切源、重放、共享组和整轮汇总必须一致。异常时撤争议汇总，不能推论真实扣款错误。
4. **F08。** 先处理 R35。D 180–185、222–240 已有来源失效后停止使用且保留原生键的保护。保留当前准入和历史审计两种语义。D 132–149 的外部决定依据末步角色、引用和顶层决定，不能当作原生全链复算。验收覆盖变更、撤销、坏包、正式选择冲突、跨队同号、半写。撤权不回显原文，缺权不建副本，撤下投影不影响交付。
5. **A07。** 本轮使用简化 JSON 实测 Python `read_state` 接受普通 UTF-8、带 BOM UTF-8 和 UTF-16，Node 按原件 UTF-8 解码再解析，后两者 SyntaxError。本轮仅重验解码层，完整合法关联状态见[第二轮第 2 节][r2]。应先明确同一字节契约，错误原件一致拒绝，无写回，无静默转码。保留大状态小回执，不扩展管理写操作，A08 锁等待与内存另测。若要扩大管理写路径，A07 升为前置条件。
6. **F14。** [runtime.mjs][RT] 332 以任务处置判关轮，[manager-inbox.mjs][I] 77–86、96–98、115–126、138–164 在领取和结算时仍要求开放轮次。队列默认初始化为 shadow 且暂停。启用 queue_first 后，批准先关轮再 settle 可能遇 IDENTITY_CONFLICT，留下占用。未核 Mac 模式。如已启用且存在该交错，立即优先于 F09。验收要证明两种顺序均能安全结束或提前拒绝关轮，下一轮可领取，批准只发生一次。不能靠清空队列恢复。

## 7. 最终架构裁决

**B，有条件通过，补少量验证后进入下一阶段。** 接受第二轮指定反例的修复，保留真实现场的证据等级。条件是把已知末号与实际目录对照、前序验证时点与原生完成时点对照、发布过程误拒纳入回归。在相应判读修正前，缺尾不作为已全覆盖依据，时间矛盾不作为自动推广依据，瞬时拒绝先复核。保留 v2 兼容读者和原件。

未发现值得引入跨根调度、通用事务系统或新增管理角色的收益。当前最值得修的决策是旧复看不能清掉新反证。之后用一个真实业务样本检验同样交付质量下是否减少人工、时间和可信成本，并改善业务结果。三者均需独立证据。

本报告到此为止，未启动开发、现场验证或部署。

[snap]: https://github.com/huajiexiewenfeng/codex-team-runtime/tree/1108c3e8e5bdc9d2768b0a25f9bd62a06184ee19
[base]: https://github.com/huajiexiewenfeng/codex-team-runtime/tree/398ff7c8104c5f74b7fb8f090eff8baf7809a2c4
[one]: https://github.com/huajiexiewenfeng/codex-team-runtime/commit/55d65f5a0f9067da4c13541ea5000e628dbb9f00
[two]: https://github.com/huajiexiewenfeng/codex-team-runtime/commit/b7bc45d55c715bdf700a376aa0c91dcbc257f816
[compare]: https://github.com/huajiexiewenfeng/codex-team-runtime/compare/398ff7c8104c5f74b7fb8f090eff8baf7809a2c4...b7bc45d55c715bdf700a376aa0c91dcbc257f816
[org]: https://github.com/huajiexiewenfeng/codex-team-runtime/blob/1108c3e8e5bdc9d2768b0a25f9bd62a06184ee19/docs/design/personal-mac-organization-context-rsi.md
[design]: https://github.com/huajiexiewenfeng/codex-team-runtime/blob/1108c3e8e5bdc9d2768b0a25f9bd62a06184ee19/docs/reviews/personal-mac-20261229/round-2/02-design.md
[matrix]: https://github.com/huajiexiewenfeng/codex-team-runtime/blob/1108c3e8e5bdc9d2768b0a25f9bd62a06184ee19/docs/reviews/personal-mac-20261229/round-2/03-acceptance.md
[r2]: https://github.com/huajiexiewenfeng/codex-team-runtime/blob/1108c3e8e5bdc9d2768b0a25f9bd62a06184ee19/docs/reviews/personal-mac-20261229/round-2/04-independent-architecture-review.md
[accept]: https://github.com/huajiexiewenfeng/codex-team-runtime/blob/1108c3e8e5bdc9d2768b0a25f9bd62a06184ee19/docs/reviews/personal-mac-20261229/round-3/01-window-acceptance.md
[W]: https://github.com/huajiexiewenfeng/codex-team-runtime/blob/1108c3e8e5bdc9d2768b0a25f9bd62a06184ee19/python/src/codex_team_context/personal_window.py
[C]: https://github.com/huajiexiewenfeng/codex-team-runtime/blob/1108c3e8e5bdc9d2768b0a25f9bd62a06184ee19/python/src/codex_team_context/personal_flow_chain.py
[N]: https://github.com/huajiexiewenfeng/codex-team-runtime/blob/1108c3e8e5bdc9d2768b0a25f9bd62a06184ee19/python/src/codex_team_context/personal_night.py
[resume]: https://github.com/huajiexiewenfeng/codex-team-runtime/blob/1108c3e8e5bdc9d2768b0a25f9bd62a06184ee19/python/src/codex_team_context/personal_resume.py
[flow]: https://github.com/huajiexiewenfeng/codex-team-runtime/blob/1108c3e8e5bdc9d2768b0a25f9bd62a06184ee19/python/src/codex_team_context/personal_flow.py
[D]: https://github.com/huajiexiewenfeng/codex-team-runtime/blob/1108c3e8e5bdc9d2768b0a25f9bd62a06184ee19/scripts/rsi_board_data.py
[UI]: https://github.com/huajiexiewenfeng/codex-team-runtime/blob/1108c3e8e5bdc9d2768b0a25f9bd62a06184ee19/web/rsi/app.js
[spec]: https://github.com/huajiexiewenfeng/codex-team-runtime/blob/1108c3e8e5bdc9d2768b0a25f9bd62a06184ee19/examples/personal_window.md
[link]: https://github.com/huajiexiewenfeng/codex-team-runtime/blob/1108c3e8e5bdc9d2768b0a25f9bd62a06184ee19/python/src/codex_team_context/runtime_link.py
[store]: https://github.com/huajiexiewenfeng/codex-team-runtime/blob/1108c3e8e5bdc9d2768b0a25f9bd62a06184ee19/src/store.mjs
[registry]: https://github.com/huajiexiewenfeng/codex-team-runtime/blob/1108c3e8e5bdc9d2768b0a25f9bd62a06184ee19/python/src/codex_team_context/team_registry.py
[G]: https://github.com/huajiexiewenfeng/codex-team-runtime/blob/1108c3e8e5bdc9d2768b0a25f9bd62a06184ee19/scripts/rsi_goals.py
[U]: https://github.com/huajiexiewenfeng/codex-team-runtime/blob/1108c3e8e5bdc9d2768b0a25f9bd62a06184ee19/scripts/rsi_board_usage.py
[M]: https://github.com/huajiexiewenfeng/codex-team-runtime/blob/1108c3e8e5bdc9d2768b0a25f9bd62a06184ee19/scripts/rsi_board_meter.py
[I]: https://github.com/huajiexiewenfeng/codex-team-runtime/blob/1108c3e8e5bdc9d2768b0a25f9bd62a06184ee19/src/manager-inbox.mjs
[RT]: https://github.com/huajiexiewenfeng/codex-team-runtime/blob/1108c3e8e5bdc9d2768b0a25f9bd62a06184ee19/src/runtime.mjs
[T1]: https://github.com/huajiexiewenfeng/codex-team-runtime/blob/1108c3e8e5bdc9d2768b0a25f9bd62a06184ee19/python/tests/test_personal_window.py
[T2]: https://github.com/huajiexiewenfeng/codex-team-runtime/blob/1108c3e8e5bdc9d2768b0a25f9bd62a06184ee19/python/tests/test_personal_window_anchor.py
[T3]: https://github.com/huajiexiewenfeng/codex-team-runtime/blob/1108c3e8e5bdc9d2768b0a25f9bd62a06184ee19/python/tests/test_rsi_window.py
[T4]: https://github.com/huajiexiewenfeng/codex-team-runtime/blob/1108c3e8e5bdc9d2768b0a25f9bd62a06184ee19/python/tests/test_personal_flow.py
[T5]: https://github.com/huajiexiewenfeng/codex-team-runtime/blob/1108c3e8e5bdc9d2768b0a25f9bd62a06184ee19/python/tests/test_personal_flow_chain.py
[T6]: https://github.com/huajiexiewenfeng/codex-team-runtime/blob/1108c3e8e5bdc9d2768b0a25f9bd62a06184ee19/python/tests/test_rsi_board_observations.py
[spec2]: https://github.com/huajiexiewenfeng/codex-team-runtime/blob/1108c3e8e5bdc9d2768b0a25f9bd62a06184ee19/examples/rsi_window.md
