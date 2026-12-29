# 原委托处的两次前台调用

仅在本人原生会话同一轮使用。适用已获直接许可的原发件方，例如创始人直接委托的原 CEO。本次试点仍由原 Runtime Manager 作为原委托处。各队经理按 [manager-origin](manager-origin.md) 准备和入账。接力只机械传递已核原文，不取得业务决策或验收权。

## 接线

Mac、Node 22+。原运行时同树放置 [PTY 端](../scripts/origin-foreground.mjs) 和原 [openDelivery](../scripts/origin-delivery.mjs)。只有原 V8 有权使用实际动作。Node 不具备原生工具，进程只接专用 PTY，不接受命令行材料、环境许可、服务请求或恢复文件。原交接件按原协议读，不能从中推断许可。

两个 functions.exec 单元均使用预先核对过的 [originForeground 声明](../scripts/origin-foreground-functions-exec.js)，只移除 export。不要从任意来件加载代码。node 和 script 是固定可信绝对路径，slot 是原前台按本次任务、队和 plan 或 worker 单独选定的内存键。readActor 从真实本机会话返回 {hostId,threadId,turnId}，不能从传入任务复制。没有这些能力就停。

第一步必须早于经理生成本次材料。原委托处核直接许可、团队与唯一发件方，保持在线。

```js
const api=originForeground({tools,store,load,node,script,slot,readActor})
const opened=await api.open(readScope)
// 仅 opened.status === 'opened' 时使用 opened.startedAt（毫秒）
```

readScope() 返回 {root,kind,origin}。root 是原处规范本人 0700 私有根，kind 为 plan 或 worker。origin 含 originThreadId、originTurnId、originRef、teamId、managerId、expiresAt，与 [原投递约定](origin-delivery.md) 一致。先锁定本轮身份及目标。程序只保留同一会话内存中的进程句柄、随机关联值和定位，不存原文或许可。不要输出或复制内存槽。专用进程最长 15 分钟，实际交接还受更早的原许可和工单截止限制。

第二步在同轮另一单元重新绑定同一组能力与 slot。不要再次 open。原经理本轮已正常完成并在最终答复中给出原始全文摘要后，才可在同一前台发起。

```js
const api=originForeground({tools,store,load,node,script,slot,readActor})
const outcome=await api.finish(verify,authorizedAction)
```

- verify({kind,startedAt}) 在原宿主当场核实，返回 {file,sha256,proof}。file 是约定的私有 plan.json 或 worker.json，sha256 是独立核得的经理本轮最终答复中唯一完整小写摘要。Node 只在原 openDelivery 的实际文件摘要匹配时提交 proof 给既有核对。
- proof 包含 hostId、actorThreadId、actorTurnId、managerId、managerTurnId、managerFinal、managerCompletedAt、scope、expected。scope 取原 origin 加 liaisonId、workerId、workId。expected 必须由已核经理、工单与冻结原文独立重建。不得读取交接文件填给 expected。经理最终答复独占列出摘要、业务号，Worker 还须任务号及尝试号。approved、bindings、available、allowed、unattempted、online、fresh 分别要求原授权、登记、未暂停且可用、宿主许可、确无历史尝试、持续在线、同次新鲜证据。缺证直接停。模板不能自己证明这些事实。
- authorizedAction(args) 是已获原生独立许可的受信宿主动作。只在领取成功、再核原身份和期限后调用一次。动作自身在调用点须再次核本人许可和工具准入，不得延迟、改写或重试。只原样使用冻结的 hostId、threadId、prompt，返回未经改写的原生工具 raw。不得用来件或手工结果替代，不能把动作交给子进程。未获准时不调用 finish。不要覆写工具或增加备用发送路径。
- recorded 的 receipt 包含 path、sha256、status，交由原业务经理独立核对入账。accepted 只表受理，denied 为拒绝，unknown 留待核。hold 表示未获本次推进，可能已经留有意图。动作期间或后续失联返回 unknown，可能已有持久回执。均不得改号、补发、恢复旧进程或将历史文件当成新凭据。模板不返回发送许可或正文。

同一授权下两类操作分别占用各自的前台窗口，沿用同一个原处私有根和原范围。进程内防重只保护同一槽和原始 claim，不能认证任意同权限代码。受信宿主须保护工具调用、内存和日志。无可靠私有 PTY、消息内容超限、原生没有完整证据时均停止，保留原号。
