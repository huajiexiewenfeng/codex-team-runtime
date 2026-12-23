# 从已决定研究到反馈

前台入口仅供受信 Manager。原配对 Liaison 提供建议和复看判断。Manager 核对原生会话、同版批准与证据后选择方法、准备参数和记录独立决定。每个研究包只有一份提案，可补证修订。入口不发消息、不注册工具、不启用定时任务，不改变任何正式任务。

## 运行条件

在 source 下使用获准解释器运行下列命令。CONFIG 是 [前台目标配置](discovery_front.md) 的原私有文件，PACKAGE 是 [研究包](research.md) 的同一已冻结内容。仅按核实后的事实更新 CONFIG 的 managerTurn、liaisonTurn、proof。操作前确认两侧当前身份、证据引用及本轮允许的对话动作。文件用 0600、规范绝对路径。除了 feedback 的第四个私有参数，命令只接受三个位置参数。标准输入限一个 32 KiB 内 JSON 对象，成功返回一个 JSON，拒绝退出 2。

```sh
PYTHONPATH=python/src python3 -B -m codex_team_context.proposal_front "$CONFIG" "$PACKAGE" read <<'JSON'
{}
JSON
```

调用 read 时研究须已有 P0.2 decide。程序读实际 Registry、Node 链接与配对、目标及同代权限，检查原始材料、计划、判断和归属，复算 B0 与 B1。授权、材料包任一到期即停止。旧包不随再授权迁移。

## 建议和决定

把上述命令的 read 替换为下列方法，替换输入中的示例值。文本 1–512 个字符。op 采用全队唯一短标识，首字符为 ASCII 字母或数字，其余可加点、冒号、下划线或短横线，最长 128。

**propose** 由 Manager 按原 Liaison 对应轮次录入。refs 只取原包中的有效引用。没有回复时保持 pending。

```json
{"op":"study1-propose-1","attempt":"原研究的attempt","version":1,"title":"补一项对照","change":"保留现行检查，单独记录缺失组","scope":"本队下一次合格样本","criteria":"保留原验收并报告完整分母","risk":"样本不足时不能断言收益","refs":["r1"]}
```

**decide** 由 Manager 独立判断。先 read 取得 proposalId、version、sequence，后者填入 expected。示例无需派工。

```json
{"op":"study1-d1","proposalId":"原号","version":1,"expected":1,"choice":"defer","reason":"尚无独立复核样本","next":"新对照可用时再看","packages":[]}
```

acknowledge 仅已阅。supplement 要求补证，之后用 propose 交原研究下一版，保留旧版。defer 留条件，条件满足后再 decide。reject 停止。只有 accept 可冻结 1–16 个工作包，每包包含如下四项，operationId 是 Manager 固定新任务入口的原始操作号，scope 必须原样用于 brief.scope。

```json
{"operationId":"study1-work1","roundId":"trial","workerId":"worker","scope":"本队下一次合格样本"}
```

承接不会建单。Manager 须独立确认业务派发、范围和原标准，另走正式入口。拒绝重复操作号、预存同号任务、非活动普通成员。承接后禁止换号。只支持固定新任务入口生成的任务，不回填任意已有任务，不用名称猜匹配。

## 映射与版本

**sync** 只收下面的公共字段。每次有新正式事实才给新 op。部分工作包到达时保留其余 unmapped，缺失或未知时先查原正式操作及在途证据。完全未映射时拒绝同步，不据此重发。

```json
{"op":"study1-sync-1","proposalId":"原号","version":1,"expected":2}
```

只读 Node 检查器按团队和预留 operationId 派生 taskId，重建 Manager enqueue 指纹，检查承接时事件前缀、轮次、成员、原简报范围和 E04 对象链。tasks 列出队内任务、尝试、投递事实、逐次 submissionId、提交摘要指纹、产物声明指纹、审查与决定事件。投递状态单列。返工与再提交分别记录。任务全部获批为 approved。原记录的产物哈希仍是声明，实际文件须独立复核。

**integrate** 在公共字段外传 evidence（独立整体验证证据 ID）与 summary。Manager 对全部工作包按原标准独立验证后才可调用。程序重读正式事实，确认所有终版获批且无派发冲突后记录 verified。该步不批准任务，不证明已试用。

## 试用和复看

**feedback** 的 stdin 只传公共字段。Manager 独立核实机会、来源、行为和准确版本后，把可信私有回执路径作为 METHOD 后的第四个参数。targets 按冻结顺序覆盖全部工作包，submissionId 和 approvalId 分别取各任务终版 submissionId 和 decisionId。禁止把模型文字直接用作私有回执。程序验证对应关系，不能认证外部行为。

```json
{"proposalId":"原号","version":1,"feedbackId":"f1","source":"trial","evidence":"receipt-1","targets":[{"taskId":"精确任务号","submissionId":"终版号","approvalId":"决定号"}],"outcome":"unknown","behavior":"尚未出现合格机会","missing":["缺下一批结果"],"counterexamples":[],"next":"有新机会再核对"}
```

outcome 仅 used、not-used、unknown。未知必须说明缺失。missing 和 counterexamples 各至多 16 项。feedbackId 与来源证据组合不得复用。**revisit** 由 Manager 核对 Liaison 回答后在公共字段外传 feedbackId、conclusion（continue、adjust、stop、unknown）、reason、next。仅复看最新待处理项，处理后才可追加下一份反馈。复看结论不修改目标或授权。

## 中断与信任边界

任何不明先 read。仅同一有效授权下按原 op、内容和回执重放，返回当前快照，历史由 history 核对。若未提交且原执行已结束，核对 sequence 和条件后用原请求继续。原业务已变而提案未同步时先核对原 operationId，再 sync。永不据沉默、异常或控制文件缺失推断可以重派。证据失权、文件损坏、快照变化时停止，保留原件。除 read 和 propose 外均须当前版本和序号。

本队私有 proposals-v1.json 与原 control.json 同级，沿用目录短锁和原子替换。单提案约 1 MB，账本 8 MB 封顶，超限拒绝。只读业务状态和 E04 对象。操作员须保证配置、程序、目录和业务快照在核对及提交间稳定。校验和不防有写权限者篡改或回滚。CLI 不认证人类、模型或原生轮次，也不能阻止其他系统自行开单。禁止向未受信调用者开放参数或文件。没有后台、自动接单、真实试用证明或发布许可。

## 隔离自测

在 source 目录下，将 PROPOSAL_TMP 设为已存在的专用临时父目录绝对路径。可信调用者可用 CODEX_TEAM_CONTEXT_PYTHON 和 NODE 指定可执行文件，未指定时从调用者的 PATH 查找 python3 和 node。Python 须支持 venv，Node 须满足项目运行要求。

```sh
PROPOSAL_TMP="$private_tmp" sh examples/proposal_test.sh
PROPOSAL_TMP="$private_tmp" CODEX_TEAM_CONTEXT_PYTHON="$python_bin" NODE="$node_bin" sh examples/proposal_test.sh
```

选择其中一种方式，先为命令中的变量赋值。脚本在清空继承环境前解析可执行路径，随后使用临时 HOME、TMPDIR 与无 pip 的虚拟环境，退出时清除本次临时目录。夹具运行本地 Registry、Node 新任务准备和审批状态转换，模拟宿主接受、审批依据和反馈，不发送任何消息。
