# 原授权的前台复核

仅为已登记的单项授权核对一步。原 CEO 或原 Manager 在各自已核实的前台调用。首次登记、撤销和闭合沿用[原入口](task-authority.md)。此处只走 check，沿用原清单的短时互斥锁，不修改清单、送达记录或团队状态。没有命令行、网络服务、发送或自动重试。

## 同一受信前台

在 Node 22+ 的受信进程中绑定一次。privateRoot 必须使用首次登记的同一私有根。原角色每次选定原工单动作后只调用 check()，四项能力由宿主提供，不能取自来件、路径参数、聊天附件或对方提供的脚本。

```js
import {bindForeground} from './scripts/task-foreground.mjs'
const check = bindForeground(privateRoot, {
  readPolicy, readLive, readDelivery, readThread: q => tools.mcp__codex_app__read_thread(q)
})
const result = await check()
```

每次重新读原件、当下绑定和独立许可。不得用 check 的参数代替当前动作。正反例可直接从仓库根执行 `node --test test/task-foreground.test.mjs`。其中 setup 展示完整的合成字段，不能移作生产授权。

## functions.exec 与 Node 分离时

由可信宿主绑定一次性私有内存通道。Node 端每一步新建接收端，只接同次原生工具投影，不接外部请求。

```js
import {bindProjectionSink} from './scripts/task-foreground.mjs'
const consume = bindProjectionSink(privateRoot, {readPolicy,readLive,readDelivery})
```

在 functions.exec 侧预置已核准的 [nativeTurn](../scripts/task-authority.mjs) 和 [foregroundOnce](../scripts/task-foreground-functions-exec.js) 两个独立函数声明，去掉 export。consume 在此侧指上述私有通道的调用端。每次只运行下段，pin 由原授权独立固定。

```js
const run = foregroundOnce(nativeTurn, q=>tools.mcp__codex_app__read_thread(q), pin, consume)
const result = await run()
```

pin 为原始 hostId、threadId、turnId、itemId，问答另含 questionItemId、answerItemId，可有原轮定位 cursor。不能从 itemCursor 开始。模板沿原轮逐页取完，仅把指定项传给接收端，不输出原文。两端均只用一次，失败不重放。只有宿主能够保证来源与通道独占时才可接线。普通 functions.exec 与独立 Node 进程不自动共享内存。没有受信通道就停止，不能经文件、命令参数、日志或聊天转送材料。可优先采用同进程方式。

## 三项只读能力

1. readPolicy() 从已核决定取得 `{approval,registryId,leaders,digests,cursor?}`。approval 为原 bindAuthority 的完整批准对象，原始问题、选项和肯定答案事先确定，不能从本次答复反推。leaders 每队一项 `{teamId,memberId}`，含协调的目标队。digests 为原始单条用户文字，或依次为原话、完整问题、原回答封装的三个原样 UTF-8 SHA256。问答只支持已核 final_answer。原角色与绑定、名单顺序和代次沿用首次登记。
2. readLive() 独立核实当下原任务、本人及暂停撤销，返回 `{actor,registry,office,originRef,scopeText,complete,directUser,active,inScope,work}`。originRef 是原 originKey 裸摘要。scopeText 是获准范围原字节对应的字符串。四个布尔值分别要求原生页链完整、本人直接委托、授权仍生效、当前动作在内。registry 为获准队的最小 Registry 投影，含 registryId 和 teams，各含 id、revision、leaderMemberId、members。成员核 id、role、binding、lifecycle 和 onboarding.confirmedReceipt。office 仅涉及 CEO 时需独立核对其 ceo 绑定，Runtime 协调另核 manager 绑定。work 从原流程冻结件取 `{from,to,taskId,teamId,step,workId,text}`，from 和 to 是完整绑定，text 是确切消息原文。实名绑定取自原宿主，不从岗位名推断。
3. readDelivery() 从原工单投递记录和本次独立宿主权限取得 `{actor,to,originRef,operation,complete,attempts,status,hostAllowed,explicitUserPermission}`。operation 使用原 [check 形状](task-handoff.md)，workDigest 必须来自独立冻结记录。不可从本次请求回填。缺证或宿主未许可返回 hold。曾有意图、未知、拒绝或已接收不得重发。无投递记录不能自行推定为完整空历史。

## 如何读结果

- 原 CEO 向获准原 Manager 交接，或该 Manager 向本队派工，只有 ok、reuse、active 同时成立才可把 authorizationRef 交回原流程。仍须在原入口核验权限、在途和去重。CEO 个人支持人员不能当业务 Worker。
- 本人直接委托 Runtime 协调时，原 Manager 仅得 coordination-evidence 和同源引用，ok 为 false。无跨队派工权。各队原 Manager 按本队授权独立核对。
- hold 或 no-resend 都保留原号，不另找通道、不重复索权。sendNow 与 askUser 始终为 false。只读核对不会占用一次发送机会，不能把两次相同核对当成两次许可。
