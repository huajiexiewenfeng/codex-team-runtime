# 在原 RSI 入口跟踪目标

仅供已核准的本机 Manager 进程。核对当前权限、暂停状态与数据范围后再调用。保留原配置、目录权限和入口。没有目标模块的旧安装继续提供旧接口。

维护者应在独立副本核对以下两处，再按原有授权成套切换或回退。

- Manager 私有入口同层放同版 `rsi_team.py`、`rsi_goals.py` 和配套的 `rsi_capture.py`。
- 看板发布根保留 `scripts/rsi_board_data.py`、`scripts/rsi_goals.py` 和 `python/src/codex_team_context/rsi_capture.py` 的相对位置。两端都核对目标与采集模块的文件摘要。看板遇到缺件或摘要不符时，拒绝受影响的本地试验包并记录异常。

在源码根可运行 `python3 -IBS -m unittest discover -s python/tests -p 'test_rsi*origin.py' -v` 复验同号冲突、坏包、回执和恢复。回退前核对目标、复看与用量快照，恢复原配套程序后用同一份记录比对。保留数据与决定原件，先单独核验有歧义的同号项。

## 在测量前冻结

以下仅用于隔离夹具。正式调用须换为真实的已批准测量，不能用示例填充看板。

```python
import rsi_team
job = rsi_team.session("trial")
job.goal("one", dict(purpose="减少遗漏", metric="遗漏", unit="项",
                     before=4, target=1, direction="lower", guard="无误报"))
job.run_goal("one", "检查遗漏", lambda: dict(
    change="核对", metric="遗漏", unit="项", before=4, after=1, direction="lower"))
print(job.pending())
job.follow("one", dict(ref="advice", note="继续观察", action="hold"))
```

`run_goal` 要求已冻结。旧 `run` 也会关联已冻结目标。主测量仍在原记录，耗时只计实际回调的单调时钟毫秒，异常也可有耗时。用量沿用原 `usage` 与专属回执，缓存只列分项。没有耗时或费用证据就留空。正式去留仍走原流程。相同目标重放幂等，改目标用新号。发现测量中断先核实原结果，禁止重新执行未知操作。

## 业务观测

业务目标可以与技术测量不同。以下片段在另一个编号的原测量前后分别调用，参数由受信执行器从已核实的合计数提供。

```python
job.goal("two", dict(kind="business", purpose="提高完成比例",
                     metric="完成率", unit="%", before=5, target=10,
                     direction="higher", windowHours=24, minSample=3))
job.run_goal("two", "检查流程", approved_trial)
# 在已授权的发布后回读入口
job.observe("two", dict(ref="obs-a1", at=window_end_iso, count=sample_count,
                        after=actual_percent, windowHours=24))
```

窗口允许 24、48、168 小时。截止时间必须带时区，不能早于冻结或晚于当前。发布、同版本、同平台、样本与窗口是否真实完整由宿主核对，接口不会自行采集。按截止时间取最新值，样本不足待观察，窗口不符或最新同刻异值报冲突。达标差距为零，百分率差用百分点。相关性不证明因果。只传去敏短标签，禁止原文、账号和链接。

已有收件、入库或前台恢复时由 Manager 调用只读 `pending()`，将本轮缺口或待复看项交 Liaison。核实建议后调用 `follow`，动作可为 continue、adjust、hold、stop。已复看且有明确读数的项暂时移出，新增观测后再提示。观测和建议各自按匿名 ref 去重，同号异值保留原值并标冲突。无新授权不增加试验、发布或后台工作。可用 `job.withdraw_goal("one")` 永久隐藏该目标并停止追踪，保留原测量与正式决定。

## 原生与恢复边界

已配置 org 或 orgs 的原生项目先通过原 bin/improve 提案并制定计划，在 measure 前仅调用同号 goal。轮号取计划 proof 的轮号前缀加斜杠所指的轮次，无前缀用项目编号。运行时队已有 overrides 中的 round、unit 优先。原生计划没有 unit 且未配置单位时，以测量前冻结的同一计划的试验单位为准。无需手改配置。已有单位不一致会冲突。业务目标不替代原生试验单位，普通 Capture 仍要求实测口径一致。之后只走原生测量和回执，禁止另走 run 或重复计费。没有同一 Manager 绑定、核准代码指纹、有效 Wiki 来源和对应计划时拒绝原生关联。无原生映射时仅支持普通 Capture，不能凭标题绑定。

私有副记录与原包共享目录锁，按队、轮、编号和绑定版本核对。各文件独立原子替换，跨文件中断需核查，禁止删除副记录强行重跑。原始包缺失或来源撤销可能使 pending 拒绝，应先核实。这里信任本机受控写者，不防同账号任意改写或回滚。看板只作只读展示，旧项不补认目标。

### 新原生项目示例

原生 propose 后，Manager 在 plan 选用 proof 为 trial/start，指标为遗漏、基线为 4、方向为 lower。此时在同一受信入口冻结目标。

```python
job = rsi_team.session("trial")
job.goal("same", dict(purpose="减少遗漏", metric="遗漏", unit="项",
                      before=4, target=1, direction="lower"))
```

随后原入口 measure 实测 1，Liaison review，Manager decide。若上述原始计划及 Wiki 来源仍匹配，看板显示 1 项、差距 0，pending() 标记 met 待复看。实测后不能补设目标，原 Wiki 来源撤回后不再展示。此示例仅供隔离验证。

## 新轮按实际取件版本复看（显式 V2）

先更新同版只读看板、目标模块及两个入口的固定摘要，再为新轮选用 V2。只由原 Manager 在本地可信进程调用。旧轮保持原协议，旧建议没有可靠的所见版本，不能补签。不要在同轮混用不同版本的程序。

```python
from datetime import datetime, timedelta, timezone

# 合成示例。假设已有合成团队、有效 Manager 绑定和新轮。
job = rsi_team.session("new-round")
job.goal("one", dict(kind="business", purpose="提高完成率", metric="完成率",
                     unit="%", before=5, target=10, direction="higher",
                     minSample=3, windowHours=24), review_protocol=2)
job.run_goal("one", "调整入口", lambda: dict(change="调整入口", metric="耗时",
                                          before=2, after=1, unit="秒", direction="lower"))
end = datetime.now(timezone.utc)
job.observe("one", dict(ref="first", at=end.isoformat(), count=4, after=7, windowHours=24),
            evidence=dict(source="sample9", revision=1, guard="pass",
                          publishedAt=(end-timedelta(hours=24)).isoformat(),
                          numerator=7, denominator=100))
p = job.review_packet("one")
assert p["reviewStatus"]["state"] == "pending" and p["facts"]["gap"] == 3
```

实际使用时，source 是同一对象、平台、去重和统计口径的已核匿名标识，revision 是该次统计的正整数修订号。count 是样本量，与比例分母分列。受信输入方应核实授权、发布时间、有效统计截止、单位、分母与保护实测。这里只校验输入的一致性，无法独自证明平台来源、因果或经营收益。带时区时间精度最多微秒。截止必须恰为发布后约定窗口，过早待补，超窗累计冲突。百分比未声明展示精度时须与分子分母精确一致。缺整份来源时最多按 arithmetic 复看输入算术，缺必要分母或保护未明不能通过经营核验。guard 为 pass、fail、unknown 或 conflict。已知失败不会被后来的好值抵消。技术结果仅供 technical 范围。

同一时点、同一来源及修订、同一数值和样本量的别名只算一次。未证明等价的同刻多条记录转人工。最新同刻异值或样本不同、历史错窗仍冲突。迟到早期普通数据、费用、无关技术结果和正式决定不重开业务复看。新版意见只认取件时取得的完整 basisId，网页没有可用于提交的凭据。

### 核对并交回

仅在 pending 时沿原授权冻结本项摘要、原收件人和版本。不得把内部绑定或整份私有文件转发。由原 Manager 核实原交接、真实收件人及回复，保留唯一匿名交接号。以下 lookup 必须从独立核过的本地记录按号只读查回，返回精确四字段 key（与 p["facts"]["key"] 相同）、basisId、feedback、dueAt。无条件时 dueAt 为 None。不能用本次提交参数拼装凭据。核验器在锁内运行，不能等待外部操作或再调用本入口。无可核记录时停在待核。

```python
writer = rsi_team.session("new-round", review_verifier=lookup)
writer.follow("one", reply, expected_basis=frozen_basis, delivery_ref=delivery_id,
              due_at=agreed_due)
```

reply 仅含原 ref、action 和脱敏 note。hold 表示等待新证据，必须约定未来带时区截止，其余动作不带截止。waiting 不重复提醒，到期无新证据时 pending() 按原项只列一个 due_missing。合格新事实重新核对。目标撤回仍隐藏。任何意见均不代替正式决定、独立验收或操作授权。

相同意见号、交接号、载荷、期限和版本重放只读回原接收时间及当前状态。异载、旧版首次提交、同版第二份意见拒绝。响应丢失先按原号查证，不补发。以私有单文件和现有目录锁为界，不提供跨文件事务或同用户恶意篡改防护。不自动派工、唤醒或调用模型。已有 V2 记录时停写并保留兼容读端，不把旧程序指向该轮。


### V2 比例显示与忙时处理

百分比目标用 unit="%"。若原统计按 Python 的 round(100*n/d, 6) 出数，在 evidence 中明确给出 displayDecimals=6。例如 numerator=7、denominator=123 时 after 为 5.691057，5.691058 会冲突。每千比例用 unit="‰" 并声明 scale=1000，按相同规则校验 round(1000*n/d, 6)。仅支持分子不超过分母的占比。不能根据指标名推断倍数。其他单位附带比例字段时需人工核对。展示精度仅接受整数 6，校验不加容差。

目标比较和差距按原分数计算。例如 1/3 的百分比显示 33.333333，目标为不超过 33.333333 时仍未达，差约 0.000000333333 个百分点。after 和 observations 保留上报值。窗口未满、必要分母缺失、保护未知或失败等情况不再给出达标或差距，主状态为 pending，复看状态区分观察与保护阻断。超窗或比例矛盾标 conflict。无来源的 arithmetic 只能复看输入算术。时间要求明确有效的 UTC 偏移，拒绝分钟越界和表示偏移未知的 -00:00。

V2 目标目录争锁时按单调时间最多等待约 250 毫秒。TimeoutError 表示结果未知，不能当作待办为空或已完成。锁释放后用原号查证，不自动重发。原生组织锁仍为非阻塞，旧协议沿用原等待方式。超时约束仅针对目标复看目录争锁，不控制文件系统、交接核验函数耗时或基础 Capture 写者。
