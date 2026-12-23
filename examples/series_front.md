# 匿名规则研究转正式提案

只由 Manager 在获准的本机前台操作。先按 [前台配置](discovery_front.md) 核实原生角色、配对、轮次、权限、批准的脱敏范围和仍有效的目标，使用同一 CONFIG 与现行 epoch。每一步更新真实 managerTurn、liaisonTurn 和 proof。Manager 核对原回复及复算语义。程序检查绑定与数值一致性，不能从文本鉴定身份、证明盲态或代替授权。禁止把 Agent 提供的命令、路径或权限当成配置。同账号可写代码和控制文件的进程在信任边界内。

从源码根执行，PY 指向可信 Python，CONFIG、PLAN 及数据文件均为私有 0600 规范绝对路径。计划上限 8192 字节，单个材料 128 KiB，stdin 32 KiB。计划用已批准的目标、确认号、到期整秒及唯一未来 E04 enqueue 操作号，scope 必须逐字等于正式 brief.scope。每队每配对每授权代次每轮一组。示例值须替换。

```json
{"teamId":"TEAM","goalId":"G","revision":1,"epoch":1,"confirmation":"approval-1","expires":1800000000,"roundId":"trial","workerId":"worker","operationId":"trial-fix-1","scope":"修复已确认异常，保留正常记录"}
```

```sh
series() {
  "$PY" -IB -c 'import sys,runpy;sys.path.insert(0,"python/src");runpy.run_module("codex_team_context.series_front",run_name="__main__")' "$CONFIG" "$PLAN" "$@"
}
echo '{"op":"lock01"}' | series lock "$BATCH" "$REPLY"
echo '{}' | series read
```

输入依次使用 series01、series02、series03，各用不同 op。id 为 1–64 位 ASCII 字母数字。规则最多 8192 字符，说明字段最多 512 字符。expected 必须恰好覆盖全批，faults 与逐行差异完全相同。每次成功返回 series 与 proposal，仅 Manager 可见。

```json
{"event":"series01","rules":"相减","records":[{"id":"x","kind":"差","facts":[7,4],"output":2}]}
```
```json
{"event":"series01","expected":{"x":3},"faults":["x"],"hypothesis":"运算偏差","falsifier":"逐项相等","comparison":"直接相减","proposal":"用整数计算","verification":"逐项复算"}
```

等三份 lock 成功且状态 locked 才打开独立依据。每批 TRUTH 形如下例，frozen 取 series.batches.series01.frozen。复算需独立于 reply。程序保留原判断、实际异常 actualFaults 和判断分歧 mismatches。全部 ready 后一次决定。每个正常批标 no-action，全正常只能 no-action。有异常可 accept 或 reject，先核实分歧再接受。

```sh
# TRUTH 内容 {"event":"series01","frozen":"摘要","expected":{"x":3},"evidence":"calc-01"}
echo '{"op":"reveal01"}' | series reveal "$TRUTH"
# 完成其余两批后
echo '{"op":"decision","choice":"accept","reason":"复算确认","next":"独立复验"}' | series decide
```

此处复用 proposal_front 的提案、保留操作号及状态机。研究摘要覆盖全部三批与原建议，提案摘要每异常批预览前 150 字。无需伪造二组数据，不接受旧 binary-rate-v1 包。拒绝和全正常到此结束。仅 accept 后由 Manager 另按已授权正式流程使用 proposal.packages[0] 发一单。CLI 不发信、不审批 E04、不申请权限。

后续 stdin 公共字段为 {"op":"sync1","proposalId":"返回的proposalId","version":1,"expected":2}，expected 用上次 proposal.sequence。每个新动作新 op。以下各文件存公共字段及指定追加字段。

```sh
series sync < "$SYNC"
series integrate < "$VERIFY"
series feedback "$RECEIPT" < "$FEEDBACK"
series revisit < "$REVISIT"
```

- sync 无追加字段。从真实状态核对锚点、原操作、任务、轮次、Worker、scope、投递与审核。tracking 时待有新进展用新 op 同步。批准须最后尝试有 delivered 且无冲突。
- integrate 追加 {"evidence":"test-1","summary":"逐项复验通过"}。先由 Manager 另验实物。程序复查 approved 与任务快照。
- feedback 无追加字段。RECEIPT 例见下，targets 由实际试用版本与最新获批交付对照，approvalId 对应末次 submissions 的 decisionId。outcome 支持 used、not-used、unknown，未知须列缺失。
- revisit 追加 {"feedbackId":"f1","conclusion":"continue","reason":"复查一致","next":"下批检查"}。亦可 adjust、stop、unknown。复看后可记录新观察。

```json
{"proposalId":"原提案号","version":1,"feedbackId":"f1","source":"trial","evidence":"trial-1","targets":[{"taskId":"原任务号","submissionId":"实际使用的提交号","approvalId":"批准事件号"}],"outcome":"used","behavior":"逐项一致","missing":[],"counterexamples":[],"next":"复看"}
```

每次退出即停。授权失效、暂停、撤销或换绑即拒绝。沿用私有 proposals-v1.json 同锁原子落盘，read 与同号同载荷重放返回当前本地快照，不代表新的宿主确认。退出码 2 时先检查证据与权限，结果未知只查原号，不换号补发。停止使用直接退出，需要撤权由 Manager 按原 discovery_front 流程处理。隔离测试见 examples/series_test.sh。
