# 原委托处单次交接

仅在原用户明确指定本人当前会话可向该对象发送该原文、原有宿主政策允许时使用。原业务 Manager 选题、固定名单、准备新 E04 并负责入账和验收。发件方不能修改原文，文件、摘要、转述、回执和本模块返回值都不授予权限。拒发或来源不清停在原号，不改渠道、不代发成员回报。

## 原处受信前台

Node 22+ 同一在线进程。下例的 host 是已核验的宿主集成，须在外层接入。不能通过 CLI、环境变量或提交文件构造证明。没有持续前台和独立原生证据就停。离线可运行示例见 test/origin-delivery.test.mjs。

```js
import {openDelivery} from './scripts/origin-delivery.mjs';
const start = host.authorizedOriginalSession(); // 只取六个起始字段
const claim = openDelivery(host.fixedLedger, 'worker', start, q => host.verifyNow(q));
// 必须早于原经理本次新鲜准备。plan 同法，改为 plan 和 plan.json。
const file = await host.waitForCurrentManagerFinal(new Date(claim.startedAt).toISOString());
const once = claim(file);
const raw = await host.authorizedNativeTool(once.arguments); // 原处独立核准后立即一次
const receipt = once.record(raw);
```

- 固定本人私有账本根与来件父目录均为规范绝对路径、0700。文件名 plan.json 或 worker.json，0600、无链接，最大 1 MiB，UTF-8 紧凑 JSON.stringify 字节，无尾换行。B 建档须事前 umask 077。文件创建必须晚于起点且不晚于原经理最终答复（毫秒精度），无可靠 birthtime 不使用。经理答复以空白独立分隔完整 workId 与文件小写 SHA256，worker 还列 taskId、attemptId，各一次。
- 起始字段 originThreadId、originTurnId、originRef、teamId、managerId、expiresAt。原授权键取 origin: 加已核实 originKey。expiresAt 为原范围 UTC 秒或三位毫秒 Z 时间，含当日截止。scope 在原六项上加 liaisonId、workerId、workId。前四个角色标识为本机线程。两步使用同一 scope。
- verifyNow 同步接收 {kind,sha256,startedAt}。须按已核原用户轮次与确认、原业务 Manager 真实线程唯一对应轮和完整最终答复、最新登记代次和独占在途事实逐项核实。返回 {scope,hostId,actorThreadId,actorTurnId,managerId,managerTurnId,managerFinal,managerCompletedAt,expected,approved,bindings,available,allowed,unattempted,online,fresh}。hostId 仅 local。managerCompletedAt 为可信 UTC ISO 时点。expected 为受信原始计划或完整 E04 独立投影，不得回填待核文件。后七项严格为真，依次表示原任务和内容获准、全部当前角色与绑定相符、未暂停且有空无冲突、原生工具独立允许、无历史尝试、原处持续在线、仅当次新鲜独占（worker 还需核原 save 和 entry_prepare 新鲜结果及目标）。失联、拒发、未知、撤销或缺证不得重开。
- plan 仅含 teamId、managerId、liaisonId、workerId、workId、prompt。worker 使用原经理导出包，限 15 分钟并受原期限限制。只取原生 hostId、threadId、prompt。每队每原回执固定一个选题，每类一次，另按 attemptId 独占。仅原宿主可持有动作，不能缓存、打印、传出或重复调用。进程外无法从文件取回动作。
- record 仅保存原始 JSON 工具结果，独占生成 {attemptId,inputFingerprint,raw}。返回 path、sha256 和沿用 E04 的 accepted、denied 或 unknown。plan 使用 plan-加文件摘要和摘要本身作关联，不能作 E04 入账。worker 仅在另有凭据交接许可时交摘要给原经理，由其独立核对再走 entry_result。受理不等于验收。动作未返回即停，领取后无结果、落盘失败、进程中断一律保留未知，不删除占位或换号。仅限可信同机协作，不能约束同权恶意调用或替宿主防止复制参数。
