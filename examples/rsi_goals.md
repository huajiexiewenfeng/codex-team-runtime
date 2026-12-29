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
