# 把已有试验入口接入 RSI 看板

适用于没有独立四域组织的团队。由有权维护试验入口的宿主一次性接线。选择本队专属的本机绝对路径，提前建好仅本人可访问的 0700 目录，在看板配置 roots 中把已注册团队号指向该目录。不要同时投递已有原生改进。无需新服务、轮询、回填表格或额外模型调用。

## 在已有执行器中接线

Python 3.9，项目 python/src 在受信导入路径中。以下名称对应宿主已有的任务、受控执行器和验证器。通过已有稳定编号关联，不能用当前时间或标题猜测。

```python
from codex_team_context.rsi_capture import Capture

capture = Capture(event_root, team_id, round_id, feedback=verified_history)

def execute(job):
    def trial():
        result = runner.run(job)
        return dict(change=result.change_label, metric=result.measure_name,
                    before=result.baseline, after=result.observed, unit=result.unit,
                    sample=result.sample_label, direction=result.direction,
                    ref=result.public_evidence_id)
    return capture.run(job.iteration_id, job.public_title, trial)

def on_metered_response(job, receipt):
    capture.usage(job.iteration_id, receipt.stable_anonymous_id,
                  receipt.source_label, receipt.usage, complete=receipt.all_calls_covered)

def on_verified_feedback(job):
    capture.sync(job.iteration_id)
```

运行前先持久化未决项，阶段为 plan。run 返回投影条目。结果只要求去敏的 change，可加 scope、guard、指标、样本和测量 ref。数值未知传 None。direction 用 lower 或 higher。metrics 可含多组 name、unit、before、after、direction 和可选 denominator。省略主指标时用第一组。历史核验用已核实的 scope 标明。看板的 at 记录本机写入时刻。禁止放原始响应、文件路径、身份、密钥或自由日志。仅受信适配层能访问对象和目录，文本检查无法替代宿主脱敏。

同一团队、轮次、迭代号对应一份快照。不同改动必须有独立稳定编号。重放同号同标题只读原记录，不调用试验；异标题拒绝。试验抛错、进程退出或写回中断时原号保留，禁止重跑。仅已有可信测量结果时由宿主调用 capture.finish(原编号, 原去敏结果) 补齐。若反馈源出错，测量可能已经落盘，恢复后调用 sync。保留整个目录，禁止通过删除、复制、换号或并行写入其他根绕开占位。

## 正式证据和计量

verified_history(team, round_id, item_id) 必须独立核对原始来源、角色绑定、作用域及该项证据，按发生顺序返回经认证的事件，无事件返回空列表。它由宿主提供，不接收试验输出。完成测量后自动读取，迟到事件通过已有反馈回调触发同步。每条事件含唯一稳定短 ref、去敏 note，以及下列字段。

- 独立复看使用 op 为 review、actor 为 reviewer，不带决定。
- 已正式决定使用 op 为 decide、actor 为 manager、decision 为 keep、withdraw、stop、retry、expired 或 not_adopted。原决定后仅可另有新证据的 withdraw。历史不得覆盖，原 ref 重复必须一致。

库不认证会话、不代办审批。禁止把模型回答或调用方自报的角色直接传给验证器。没有可信反馈源时省略 feedback，仅保留未决。普通返回中的 decision、history、tokens 均不采信。

在实际调用响应处绑定用量。receipt_id 使用稳定匿名请求号，同请求跨项目和来源保持一致，不混入项目号。支持 input_tokens、output_tokens 或 prompt_tokens、completion_tokens，以及 total_tokens。缓存接受 cached_input_tokens 或 cached_tokens，可在顶层、input_tokens_details 或 prompt_tokens_details 给出。推理接受 reasoning_output_tokens 或 reasoning_tokens，可在顶层、output_tokens_details 或 completion_tokens_details 给出。非空计数须为非负安全整数，同一计数的多个非空值须相等。缓存和推理分别包含在输入和输出内，不得超过母项或重复相加。例如输入 100 含缓存 70，输出 40 含推理 12，总计 140。缺失不填零。complete 默认 False，只有能证明整项所有调用覆盖时才显式确认。同项同号不同值拒绝，跨项重复由看板统一标冲突并排除。无凭据即未知。

仅适用于受信单用户私有本机目录和配合使用目录锁的写者。无防同账户恶意改写、丢盘恢复或跨主机 exactly-once 保证。入口未接线的团队不会被扫描。

## 合成复验

在源码根运行，使用临时账本和看板只读投影，不启动服务。

```sh
/usr/bin/python3 -IBS -m unittest discover -s python/tests -p test_rsi_capture.py -v
```
