# 原业务经理准备一次 E04，原委托处统一投递

仅限受信 Mac 前台、新的独占工单和已有的直接授权。原经理决定具体内容并负责后续验收。开工前原委托处必须已经锁定本人原始消息、原轮和目标，先开启本次在线交接，确定自身获准唯一发送；若另有发件人、旧意图或权限不明，原号停住。经理不能自行发送，也不能把文件当作授权。

## 一次接线

使用原运行时的 Node 22+，在专用前台进程启动前设好 umask 077。固定经理本人所有的规范 0700 绝对目录 privateRoot，与发件方目录分开。python 是原 Registry 导出解释器绝对路径。只导入已验收的同树模块。以下读取能力由可信宿主提供，不受普通输入控制。

```js
import {bindManagerOrigin} from './scripts/manager-origin.mjs'
const owner = bindManagerOrigin(privateRoot, {python, readSession, readTask, readProof})
const r = await owner.prepare()
if (r.status === 'exported') {
  const finalText = [r.workId,r.taskId,r.attemptId,r.sha256].join('\n')
  // 核实前台仍有效，原经理本人本轮原生最终答复使用 finalText
}
```

readSession() 每次独立复核本人、原生委托、范围、暂停、目标、独占、原通道持续在线和完整历史。返回下列字段，不能有额外字段。布尔值仅在核准时为 true。任一未知就抛错。经理不可把自己的工具权限当成原委托处的许可。

```js
({hostId:'local', managerId, managerTurnId, workerId, originThreadId, originTurnId,
  originRef, teamId, roundId, workId, statePath, scopeExpiresAt, startedAt,
  active, inScope, exclusive, online, originOnly, history})
```

managerId 和 workerId 为本机线程号，managerTurnId 为经理本次准备轮。originRef 为 origin: 加原授权键的 64 位小写十六进制。workId 为预先冻结的具体业务号。statePath 是本队规范状态路径。startedAt 为原委托处已开启的前台起点，scopeExpiresAt 取许可及业务截止中较早者，二者用 UTC ISO，末尾 Z。prepare 只允许 history 为 fresh，须确证无历史尝试、无并行发件人，允许同次准备自身刚产生的 claim。不得从文件缺失推断。调用期间这组值须稳定。

readTask() 在真实工单冻结处读取原 buildDispatchInput 需要的对象，例如以下形状。memberId 是正式 Worker 登记成员号。expectedVersion、mode 和材料依据均来自原流程。真实状态、准入和认证仍由原桥接执行。

```js
({statePath, operationId:workId, caller:{hostId:'local',threadId:managerId},
  teamId, roundId, workerId:memberId, expectedVersion, mode, reason:'before_dispatch',
  title, required, brief:{text,scope,materialRefs,authorizationRef:originRef,dependencyRef},
  admission:{native:{host_id:'local',thread_id:workerId,status:'idle',evidence_ref:idleRef}},
  baseline:{outcome:'not-attempted',evidence_ref:historyRef}})
```

## 交接与核账

- 每队同一原授权独占一个目录，目录名取 JSON.stringify([originRef,teamId]) 的 UTF-8 SHA256。不可替换根目录、换号重做或清空占位。先核准新任务，再调用原 save 和 entry_prepare 各一次。只有同次返回的全新领取才导出该目录下 worker.json。保持原 E04 参数及原文，紧凑 UTF-8 无尾换行，整文件摘要可用 shasum -a 256 复核。最迟准备后 15 分钟且不超过原截止。
- 原经理最终答复中四个完整值各自独占一行、仅出现一次，不加引号、Markdown 或标点。原委托处按预先约定的路径和精确原生答复独立核实，只在原窗口当次有效时使用。发送结果未知不得补发。仅有 exported 说明准备完成。所有接口 sendNow 都为 false。
- 原处保存原始回执并回送整文件摘要后，原经理本人重新核实原生证据，沿同一目录重新绑定 owner，调用 `const booked = await owner.record()`。readSession 的 history 改为 attempted，仍指原准备轮，其他绑定不变。readProof() 仅在此阶段返回下列值。

```js
({originThreadId,originTurnId,managerId,managerTurnId,workId,
  workerSHA256,receiptFile,receiptSHA256,raw,verified})
```

verified 仅在两处原生身份、经理最终答复、原处本次唯一尝试、有效时间、目标、请求和工具结果逐一独立核对后为 true。workerSHA256 和 receiptSHA256 来自双方原生核对，raw 为独立核实的完整原始工具返回值。receiptFile 为原处私有 0700 目录中的 0600 独占紧凑 JSON，仅含 attemptId、inputFingerprint、raw。无独立凭据时不得从文件构造证明。原生结果如实交原 entry_result，accepted 只表示受理，denied 表示拒绝，unknown 保留未知。随后由原经理按 supervision-plan 实收并独立验收，不代 Worker 发通知。

任何 hold、失联、过期或不确定均保留原号和原证，停止自动推进。即使目录中有 worker.json 或 prepared 也不恢复发送。原流程只读对账由原经理处理。本模块不提供普通命令行、发送、改权、后台、补件、改号或清理占位。合成联验见 [测试](../test/manager-origin.test.mjs)。
