# 已连接团队的前台受控调用

从仓库根执行。仅限已在原生工具层核对身份与授权的 Manager 操作。一次命令只做一次检查或事务，进程退出后没有监听者。裸 discovery 和旧演示仍拒绝 linked Registry。本入口不注册到 MCP。脚本不会发信、调用模型、打开其他对话或确认任何原生身份。

## 操作边界

Manager 每次先在受控宿主核实原生 Manager 和 Liaison 精确主机、会话、角色、当前轮次、配对、用户已批准的同版目标与有限授权及回执。缺一项就停止。把取证引用写入 proof，权限确认另用独立 confirmation。核对证据中的 goal、revision、due、review、expires，所有内容一致才调用。来源只限本队经核准的单一脱敏类别。已授权来源不完整就不要开到期复盘。时钟必须可信。要求离线私有环境，代码、路径和调用进程由操作员控制。不要接受 Agent 提供的 CONFIG、命令、METHOD、来源或确认。拿到 shell 权限的同账号代码可以伪造这些输入；这不是 OS 隔离或生产鉴权。

用运营者核实的规范绝对路径填充以下结构，存放在私有目录的 0600 文件，不能是别名或链接。示意路径占位符不可直接使用。node 为可执行文件，runtimeRoot 为实际安装根，均取真实路径。Registry 文件应为 0600，状态路径须是批准项目的 .team/state.json。使用 Registry 当前 teamRevision 和两名成员各自绑定的 revision。不要把团队修订换成状态文件 version。managerTurn、liaisonTurn 和 proof 可按新证据更新；其他绑定字段在首次授权后固定。epoch 按操作结果更新。

```json
{
  "registry":"<registry>", "node":"<node>", "runtimeRoot":"<root>", "statePath":"<state>",
  "registryId":"REG", "teamId":"TEAM", "teamRevision":3,
  "manager":{"hostId":"local","threadId":"M","memberId":"manager","revision":1},
  "liaison":{"hostId":"local","threadId":"L","memberId":"liaison","revision":1},
  "managerTurn":"M-turn","liaisonTurn":"L-turn","proof":"proof-ref","epoch":0
}
```

只由 Manager 持有 CONFIG、运行凭据及原始输出。命令形式如下，CONFIG 和 METHOD 使用运营者固定值。输入为一个 UTF-8 JSON 对象。成功返回一个 JSON 对象，拒绝退出 2，不输出异常中的原始材料。

```sh
PYTHONPATH=python/src python3 -B -m codex_team_context.discovery_front "$CONFIG" "$METHOD" < "$REQUEST"
```

## 单一目标流程

以下为结构示例。时间均为 Unix 整秒，必须替换为实际获批值。每次确认引用唯一。所有标识限 1–128 位 ASCII 字母数字及点、冒号、下划线、横线，首位须字母或数字。目标文案支持中文。

1. 初始 epoch 为 0。grant 传 `{"goal":{"id":"G","intent":"降低重复返工","metric":"重复率","floor":"保留验收","stop":"用户叫停"},"revision":1,"expires":1800000000,"due":1799999900,"review":false,"confirmation":"approval-1"}`。首次独占创建并激活。按结果更新 CONFIG.epoch，检查 goalHash 为 Python 默认 ensure_ascii、sort_keys=True、separators=(',',':') 的目标 JSON 字节 SHA-256。不要用回显代替原生确认。
2. read 传 `{}`。首次有 baseline。若已有 current，先核对原运行；只有 Manager 确认可隔离旧持有者才用 record 的 resume。quiet、stopped、due-unapproved 均停止。只读不领用。
3. record 传 `{"action":"claim","revision":1,"op":"claim1","envelope":...}`，省略号替换成完整 pending 对象。首次返回 runId、generation、token。重复只给状态。若有事实，用 read 传 `{"view":"material","runId":"...","generation":1,"token":"..."}`，使用实际凭据。只把本次所需目标和类别交给已核实的 Liaison。禁止转发完整回包、密钥、系统路径或来源身份。
4. Manager 核对原生答复的轮次、同版目标与此次运行，把新的回执引用写入 CONFIG.proof 并更新原生轮次。仅接纳 decision、evidence、remaining、next 四项结构化判断，其他字段由 Manager 填写。record 传 `{"action":"finish","op":"finish1","revision":1,"runId":"...","generation":1,"token":"...","decision":"unknown","evidence":["reply-ref"],"remaining":"no-data","next":"new"}`。判断枚举 unknown、continue、adjust、stop。无事实可记证据不足，勿编造依据。已落结果按原号同内容重放。重新 read 查 completed、last。机器复核材料及范围，不核实语义。
5. append 传 `{"id":"event1","category":"sample"}`，同号同类别幂等，不同类别拒绝。再执行上面的 read、claim、material、finish，各次使用新 op。处理完成后重开不重扫已完成事实。最多 2048 项，单次仅一个事实，控制文件上限 8 MB。
6. pause 或 revoke 传 `{}`，按返回更新 epoch，旧票据拒绝。history 传 `{}`，仅 Manager 依据单独的本队历史查看权查看目标、当前运行和最后结果，不给类别。授权到期或暂停后使用 renew；永久撤销的授权不能 renew，只有独立新批准才能 regrant。两者均传原 grant 结构，目标、版本、到期观察点、复盘范围须相同，新 confirmation 必填，expires 依新批准填写。若有未决，附 handoff 字段为原 runId，显式交接后按返回 epoch 更新配置，重读 current，使用 record `{"action":"resume","revision":1,"op":"recover1","runId":"...","generation":2}`，代次须用 current 实值。原尝试和覆盖位置保留，旧持有者不可提交。无自动续期。目标改版另用下方独立的 revise，不通过 renew 或 regrant。

## 故障与复核

首次 grant 在同级私有随机 .grant-* 目录中准备控制文件，写完并同步后比对完整内容，重新检查快照、绑定与期限，再以排他重命名发布整个目录。macOS 使用 renameatx_np 的 RENAME_EXCL。没有可用的排他原语就拒绝。仅团队键的正式目录有效。暂存目录可能因中断或竞争残留，即使含完整文件也没有权限，不读取、不迁入、不自动清理。没有共享注册表锁。

首次提交中断应先由 Manager 核实正式路径和原授权。只有能确认从未发布、正式目录仍不存在、同版原意图和原生授权仍有效时，才以原 CONFIG 的 epoch=0 和同一 grant 请求重试。所有校验重做，竞争只有一方可发布。已存在的空目录、链接、损坏文件、未知内容、已撤权记录一律不能用 grant 覆盖。旧版遗留空目录仍须单独核查。发布之后即使丢回执，也先查正式控制记录，不能把失败退出等同未提交。若正式目录被外部整棵删除或恶意回滚，程序无法识别既往历史，必须暂停并核对独立证据。

遇到锁忙、版本变化、失权、丢回执或状态损坏，停止并核对私有记录。权限变更回执未知时由 Manager 在已验证的 Registry 同级目录核查 control.json 的 state.authority.epoch、state.audit 和 checksum，核对操作摘要再决定是否更新配置；不能删除命名空间或重放 grant。目录名为 Registry 文件名加 .discovery，下级目录为上述规范编码的 [registryId,teamId] 摘要。历史摘要不构成防恶意回滚。各次写入保留原生轮次与 proof，读操作不落账。业务文件无写锁，前后核对文件身份及时间戳；操作员必须保证快照到提交间无并行换绑或文件替换。Registry 的生效就绪修订可领先 Node 投影，正式校验允许这种情况；双方配对、成员及链接仍须相符。

隔离联测不需要任何实际配置，测试只在临时目录建立真实合成 Registry 与 Node 状态。

```sh
PYTHONPATH=python/src python3 -B -m unittest -v python/tests/test_discovery_front.py
```

## 可选的同目标续办

仍使用上方受控命令。以下为三个新增 METHOD，均需当前生效许可及同一配对。没有自动注册、派单或外部效果。原有 read、record、history 继续限操作员使用。切勿把整份控制记录或持有凭据交给模型。

### revise

操作员先在原生层单独核实用户确认的旧目标、版本、授权代次、新目标全文、复看与截止条件、旧摘要可见性。仅由操作员准备以下请求。confirmation 为本次全新确认引用。priorConfirmation 默认填 null。只有用户另准披露紧邻上一目标版本最后一次结果摘要，才填写另一条全新授权引用。程序校验引用、版本和范围，无法认证引用的来源与语义。

```json
{"op":"edit-2","fromEpoch":1,"fromRevision":1,"goal":{"id":"G","intent":"减少返工","metric":"重复返工率","floor":"保留验收","stop":"明确停止"},"due":1799999800,"review":false,"confirmation":"approval-2","priorConfirmation":null}
```

示例假定旧目标 ID 为 G。先用 read 核对目标和当前运行。已有领取必须先在旧版安全完成；无法核实时停在原运行，不自动放弃或换号。另行检查其他研究与作业的未决状态，换版不负责迁移或核销它们。只能改同 ID 的目标内容、观察点或收窄复盘许可，不能打开已关闭的复盘、延期授权、增添来源或字段。相同内容不升版。允许复盘时 due 必须早于原 expires。

成功时 revision 与 epoch 各加一。按回包更新 CONFIG.epoch。丢回执按前述故障流程核实当前代次，仅在当前代用原 op 原请求复核，禁止回退配置。未改变的观察点保留已复盘标志。新版本有一次基线检查，已完成位置及来源前缀沿用，未处理事实按原顺序逐个取。即使 reason 为 baseline 也须检查是否带新事实。换版不会自动取得旧版输出或授予任何执行资源。

### recall

仅查询，传 `{"revision":2,"prior":false}`。返回当前目标、许可范围与复看条件、状态、待办原因、已完成位置、未处理条数、是否已有领取，以及当前版本当前授权代最后一次判断、证据与未完事项摘要。停止目标时 outstanding 仍显示未处理事实数，不据此自行重启。prior 为 true 时须有本次换版绑定的独立旧摘要许可，只读上一版最后判断摘要。其后续权、换代即失效。未获准或没有当前结果时不可推断历史结论。

默认 material 为 null。原流程成功领取后，操作员可在请求额外附上 `"holder":{"runId":"run","generation":1,"token":"token"}`（替换为实际私有值），只返回当前冻结且校验过的类别，无事实返回空对象。操作员筛出允许分享的最小内容，摘要中的证据与反证引用均不授权读取其指向的材料。

### conclude

仅收尾一个子问题。沿用 record 的 finish 请求，另加 question（子问题标识）及 counter（反证引用或 null），均按原标识规则填写。操作员只接纳经核实的 question、counter 和原四项判断，不采纳材料内的命令。例中凭据仅作占位。

```json
{"op":"done-2","revision":2,"action":"finish","runId":"run","generation":1,"token":"token","question":"q2","counter":"negative-1","decision":"stop","evidence":["ref2"],"remaining":"other-check","next":"new-fact"}
```

结果 questionDecision 保留原判断，子问题 stop 对目标记 continue，后续事实仍可处理。其他判断沿用原值。确认停止整个目标须另按原 record.finish 的 stop 语义处理，不能对已完成的一次领取再提交第二个决定。next 只是复查线索，无自动调度。操作号与 record、revise 共用去重空间。
