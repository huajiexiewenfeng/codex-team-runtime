# 一项任务一次授权

本机正式前台按 [受信读端](task-authority.md) 核实后使用。入口是 [bindHandoff](../scripts/task-handoff.mjs)。原委托处记录一次，经授权的内部步骤核对同一个任务。CEO 只交给点名团队的原 Manager。各队 Manager 组织本队 Liaison 研究、Worker 实施或返工、本人验收后向 CEO 回报。创始人直接委托本队 Manager 仍限本队。

## 可信调用方

从受信进程中绑定四个读取函数。调用者只提交要核对的动作。授权记录、角色、正文、消息投递许可都由独立读取函数取得。不可把来件、文件路径、环境变量、角色自述或转发内容直接当作这些读取函数的实现。

```js
import {bindHandoff} from './scripts/task-handoff.mjs'
import {mergeGaps} from './src/task-origin.mjs'

const preflight = bindHandoff(privateRoot, {readMandate, readContext, readOrigin, readDelivery})
const result = await preflight(operation)
const pendingAtOrigin = mergeGaps([result], alreadyHandledOriginKeys)
```

- `readMandate()` 只取原委托处预核的本项决定。含 decision、taskId、principal、role、origin、scopeDigest、teams、actions、confirmation 和 expiresAt。原话的摘要与精确范围摘要独立核对。principal 是当时原 CEO 或原 Manager 的本机绑定和代次。仅 approved 可进入范围内检查。内部动作限 handoff、research、dispatch、rework、report 的已授权子集。确认形式与原生来源见 [原始证据](task-origin.md)，确认用完整选项版本，直接委托用 null。身份和原项都已核实、唯独任务范围缺信息时，才用 missing 并提供缺失字段名。
- `readContext()` 在每步用真实本人核验、当下有效的团队名单和原工单独立构造 active、inScope、当前原授权人 principal 及 role、当前执行人 actor、teams 和 operation。active 和 inScope 必须明确为 true。当前动作应由原流程冻结的目标和内容重建，主体、范围、有效期及权限都要核实。发布、付费、改权限、新增定时、新任务及超范围操作不得标作普通内部工作。涉及缺口归并时，handledKeys 取原委托处已经处理的原始消息键，重启后沿用该记录。
- `readOrigin(locator)` 仅按已获准的原始线程、轮次及条目返回 [限定投影](task-origin.md)。使用原生原件，分页不全、重复命中或来源存疑即停。原生 agentMessage 的 phase 等额外元数据由可信读取端先核对再投影。投影后不得保留正文副本。
- `readDelivery()` 仅对 check 读取原生投递依据和原始权限。核对 originRef、actor、operation、status 和 explicitUserPermission。只有同一具体操作、独立核到用户明确允许此次发送且尚未尝试，才可能返回 reuse。未知、拒绝和已接受都禁止重发。缺宿主许可时保留原号，不能另找通道。

只对可信调用方开放。四项读取能力均须有实际受信来源，隔离测试替身不能带进运行环境。同权限任意本地代码不能靠本模块相互认证。审批语义由原角色与宿主确定，模块不猜测用户意图。结构、顺序和版本必须稳定，直接用低层入口生成的其他范围摘要不可混用。

## 每一步

1. 原委托处用 `{action:'issue',taskId}` 建一项。绑定名单、原始回执、时限和动作范围。只记录标识与摘要。关闭、撤销、状态检查由原委托人用同样形状及 close、revoke、status 调用。
2. 每步用 `{action:'check',taskId,teamId,step,toThreadId,workId,workDigest}`。workId 对应本队实际工单或原操作号。workDigest 对应独立冻结的动作内容。对照前后均以原工单与消息投递记录为准，不替代原流程的冻结、锁、去重和验收。
3. 仅 ok、reuse 和 active 同时成立才可把 authorizationRef 引用到原流程。同一原始回执键由 originKey 生成。此引用不证明原生发送权限。所有返回都保持 sendNow 与 askUser 为 false。发送前仍要按原入口再次检查本人、在途、权限、内容与投递状态，不能将 reuse 赋给 hostSendAuthorized。
4. 原始 scope、teams、actions、expiry 确有缺项才在原委托处汇总。交给原委托处按原既有记录去重。没有宿主权限、送达不明、任务被拒、超期和身份漂移均不能转成重复追问。发现不一致时停止对应动作，不动其他队。用户在原委托处撤销或闭合后，不能再用同号或更换任务号继续。

## 验收与边界

[双队流程测试](../test/task-handoff.test.mjs)可从源码根用 `node --test test/task-handoff.test.mjs` 复验。原始账本与故障恢复约束见 [任务清单](task-grant.md)。入口不启动自动化。每个接收端还须验证真实宿主能在接收方独立识别本次用户明确指定的派工范围和发送许可，并核验原任务对应的授权与投递回执。无法证实的路径一律保留原号等待，不触发业务。
