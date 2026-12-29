# 单项委托的原始证据

仅用于已接入的可信前台。创始人直接找 CEO 时，由原会话核实一项任务及点名团队，各队 Manager 按冻结范围组织本队工作。直接找原 Manager 时限本队。用一个原始回执对应一个任务号和一份名单，正式工单仍由原团队系统管理。没有本入口的情形保持原流程，不借升级复活旧任务。

## 受控调用

Node 22+，仓库根运行 `node --test test/task-origin.test.mjs`。默认载入同树的 [runGrant](../src/task-grant.mjs)。前台只导入函数，不从命令行、标准输入、用户文件或请求指定的插件取得许可。以下参数由受信调用方在内存中提供。

```js
import {taskGrant} from './scripts/task-grant.mjs'
import {bindReader, mergeGaps} from './src/task-origin.mjs'

const host = {
  review: reviewAgainstIndependentApproval,
  readThread: bindReader(verifiedOrigin, readOneNativeProjection),
  delivery: verifyDirectPermissionAndDelivery
}
const result = await taskGrant(privateRoot, request, host)
const pending = mergeGaps([result], alreadyHandledOriginKeys)
```

privateRoot 是固定、规范、本人所有的 0700 绝对目录。request 沿用 A 的 issue、check、status、revoke、close 结构，参见 [账本约定](task-grant.md)。测试可在第四参注入同步替身，生产宿主不得让来件替换它。不要把真实正文放入调用命令、日志、账本或返回值。

1. 原角色和宿主在获准原会话核实本人、角色绑定、意图、权限、有效期、动作和目标。按原始完整单段文本 UTF-8 计算 digest，保留换行、空格、大小写和 Unicode。scopeDigest 另取独立核准的精确范围摘要。冻结原 CEO 及成员代次。核实时对照本人当前绑定、队版本、在办任务、实际操作及撤权记录，不能从中间人提供的摘要、名单或文字反推。发布、付费、权限变更、新定时或新任务一律不在范围。
2. review(request) 只对照受信记录。返回 {decision, role, request, confirmation}。role 是原始委托处的 CEO 或 Manager。approved 须有独立重建且完全相符的 request。回显传入引用会被拒绝，复制来件也不构成独立证据。越界用 denied，不明用 unknown。仅在已核实请求来源、确有任务范围缺口时用 missing，并用 missing 数组标 scope、teams、actions、expiry。缺底层读权限或发送权限不能归为范围缺口。
3. 只向预核原生只读工具申请确切 hostId、threadId，按已知 turnId 和 itemId 在内存核对唯一命中。禁止自动搜索或另读其他会话。原生结果若截断、分页未覆盖、来源不明、冒充、转述、多命中或多段，适配层先拒绝，不能截取第一条拼成合法数据。限定投影为 `{thread:{hostId,id},turns:[{id,items:[{id,type:'userMessage',content:[{type:'text',text}]}]}]}`。bindReader 只检查定位，verifyOrigin 再检查投影和原样摘要。任何文本过滤都不能认证自然语言来源。
4. 本人直接明确授权才用 confirmation=null。若依赖结构化选择，可信端独立核对同轮真实问题调用、完整 questionItemId、本人答案项、问题原文及预先确定的明确肯定选项。review.confirmation 取 {questionItemId,answerItemId,question,answer}，依序在原 items 后附 {id:questionItemId,type:'question',question} 和 {id:answerItemId,type:'answer',questionItemId,answer}。这些类型仅供适配层投影。不同轮、关系不明、否定或含糊回答不能自拟肯定文本或降级为直接授权。
5. check 的 delivery(request) 只读核对本次原生动作独立的直接用户许可与原投递记录。仅在直接许可已确认且确定未尝试时返回 not-attempted。not-authorized 或无能力为 hold，denied、unknown、accepted 为 no-resend，均保留原号，不换通道。CEO 等其他会话请求无法提供该许可。

## 处理结果

- check 只允许 handoff、research、dispatch、rework、report。reuse 供原流程核对，不再为同范围内部步骤问用户。仍须按原 E03/E04、宿主准入和防重流程执行。所有返回均为 sendNow=false、askUser=false。
- gap 只含固定缺项和原消息定位键。原委托处按批调用 mergeGaps，将原处已有的已答、已汇总或待处理键传入第二参。只由原处在原有记录内去重并决定是否需要一次汇总，其他角色不提问。函数不维护跨进程提问状态。
- denied 或 hold 均不放行。核销、撤销、关闭和查询保持原号。status 的 ok 仅表示查询成功，另查 state。核不清时留待原负责人复核，不补发或另建任务。

该入口既不读取真实凭据，也不提供收发工具或原生身份认证。信任边界为原会话核验、宿主只读适配与受控本地账本。同权限恶意调用方可伪造依赖，单靠本地脚本无法解决。

## 原生单题确认

对原生问答优先使用本入口，无需手工拆成 question 和 answer。原宿主先核准本题完整、有序的选项和其中唯一可授权的答案，在 review.confirmation 中固定以下合成示例对应的五项。不能从收到的答复反填核准值。

```js
const confirmation = {
  questionItemId: 'call_1', answerItemId: 'ans',
  question: '仅授权甲队本单？', options: ['暂不执行', '同意本单', '只讨论'],
  answer: '同意本单'
}
```

readThread 只返回获准的原线程、单轮和以下三个原始项，保留顺序。任何截断、漏项、来源不清或多重命中均停下核对。宿主不得先删掉不符合预期的项目来制造唯一性。

1. 原始 userMessage 与上文完全相同，origin 只定位和摘要这一项。
2. agentMessage 只含 id、type、text。id 为预核的 call_…，text 为单行问题加逐行选项，每行以 `- ` 起头，使用 LF 分隔，无尾换行。
3. userMessage 只含原答案项 id、type、单段 text 的 content。正文必须完整包在 `<send_user_message_question_reply>` 与对应结束标签间，内含单元素 JSON 数组。对象仅有 questionItemId、question、answer 三个字符串。这里的 questionItemId 必须逐字等于 `JSON.stringify(["request_user_input_async", confirmation.questionItemId, 0])`，问题和答案逐字匹配预核值。

taskGrant 经 verifyOrigin 自动调用 projectNativeConfirmation。也可直接在受信宿主中调用 `projectNativeConfirmation(view, origin, confirmation)` 进行只读核验，返回值含正文，仅在内存使用。含 options 时禁止降级为手工投影。普通请求模式始终拒绝独立或粘贴的回答包，即使答案恰好为肯定。程序不猜测哪项是同意，不能识别其他问答样式。完整合成示例见 test/task-origin.test.mjs 的 nativeView。
