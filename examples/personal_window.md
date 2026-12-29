# 个人研究前台新窗口

仅由原 Manager 在用户已批准的本机独立实验域操作。默认不开启。先确认没有其他运行实例、旧意图或待办需要对账。一个许可只绑定一个新的规范绝对运行根，不能换目录复用。旧窗口不接入。

## 受控装配

Manager 在可信顶层模块目录提供同版 personal_window、personal_flow_chain、personal_flow、personal_resume、personal_night、personal_scout。与原 day 一样，LAB 固定在项目下 validation/本窗口/lab/source，供五个原会话核对项目路径。root 是本窗口下另一个私有目录，含空 events/。目录 0700，原 night 0700，personal_scout.py、local_models.py、config.json、pins.json 各 0600。用受信版本的 n.pins(root) 对照批准清单再用 n.save 写 pins.json。原 night 只作原件，不要另行启动。私有模型目录与 LAB 分离。无新依赖、权限、调度或自动安装。

原 n.validate 格式。起止用 UTC，最长 24 小时，进入时必须已开始。threads 只取本人核实的 ceo、liaison、manager、worker、dynamic 原绑定。cloud 为 true。保留 min_remaining 及明确获准才使用的 min_balance，余额不明或不高于底线停发。两种 day 组合均要求 fresh_every=1。

- 低频模式 interval_seconds=1200，不带 intensive，max_wakes 取 1 至 12 的批准上限（0 表示禁用）。
- 单独获准的密集模式 interval_seconds=300，intensive=true，max_wakes=null。两种模式均在 35 秒后首次扫描，按墙钟和连续时钟共同约束。串行，未闭合不推进。

五个短模板互异，各恰含一次字面量 `{event}`，只由 Manager 核准。共同说明团队、窗口、许可、截止、原会话身份及下列回执规则，不附业务原文。命令、正文和本地发现都不能赋权。

| 配置键 | 原目标与要求 |
| --- | --- |
| message | CEO 评估候选和反证，只能在本事件 ceo.md 留证据和核验建议。不得写 team/research、派单或直接投递 |
| liaison_message | 原 Liaison 读 CEO 证据，独立证伪、查重，在原许可内本人写获准来源并提案。记录引用到 liaison.md |
| day.liaison_first | 原 Liaison 独立首研，执行同样查重、提案与留证步骤 |
| manager_message | 原 Manager 核实来源、原提案和权限，按原正式流程处理，独立验收或退回，确实闭合才写 closed.json |
| day.ceo_review | 保留原格式，独立占位，不使用 |

候选在事件目录 candidate.json，首研见 result.json 的 first_role。首研与复核者不得自行联络，按实际判断独占写本角色 ceo.json 或 liaison.json，形如 `{"event":"01","next":true}`。只有真实证据已落盘才可 true，先写相应非空 UTF-8 Markdown（最多 8192 字节）。无增量则 next=false。Manager 回执严格为 `{"event":"01","closed":true}`。event 取实际目录名，文件均 0600 原子排他，回执最后写。宿主核对原生轮与摘要，无法证明研究语义或业务写入。只有 Manager 核准过的操作者可提供 guard，必须每次核实授权、根与全局单实例、代码及原配置指纹、工程 STOP、原受信身份，失败抛错。

```python
import personal_window as window
import personal_night as n
import personal_flow_chain as chain
import personal_scout as scout
# root 是受信 Path，guard 为上文无参检查。不要在普通会话直接运行。
window.run(n, chain, root, guard, scout)
```

窗口持有运行根排他锁。已有 once 不再启动。HID 忙时仅机械采样，direct、quiet、已见或无证据不投。候选按原样本重算文件和行号，首研优先轮换，只有一个空闲则选该人，无人可用跳过。必要后继忙时等候，其他角色忙不拦截。每跳两次核额、核锚和忙闲，意图一经保存即不补发。结果不明须人工核实。

## 闭合尾部

普通阶段只读探测遇到暂时不可用最多三次，间隔 5 秒。原生快照不稳定最多五次核验，每次让路 15 秒。仅在 Manager 已落正式闭合、尾部快照已封存时，原号只读核验允许额外等待。若五方链已核准且原 Manager 唯一匹配的轮仍在忙，固定该轮摘要并每 15 秒重核；若只读断连、超时或 EOF，间隔 5 秒再读，第 8 次断连停止。该阶段从首次尾核起最多 300 秒内发起重查。核准后原 run 写完成再继续，独立 recover 只补完成。冲突、篡改或多命中立即停止。所有等待受原截止和 STOP 限制。读 exit.json 确认 stage=closed_proof、status=read_unavailable，且原 Manager 已闭合、tail.json 已封存，未生成 resume-proof 或 finished。Manager 重新核对原批准与可信文件、未过期且无原进程，才可在原根调用 `window.recover(n, chain, root, guard)`。按原代次和五方历史再核验，写 resume-proof.json 与 finished.json，保留原 exit，不进入调度。重复恢复拒绝。

不恢复历史事件、无尾部快照的强退、部分写入、链冲突、缺失回执、过期、撤权或未知传输。保留现场交原 Manager。停用用原 STOP，确认退出及处理未决后由 Manager 撤下候选入口和配套链模块，恢复原批准版本；不得删 once、重放或以旧程序接跑新目录。

### 新窗口的闭合凭据与回退

先升级只读核验端，再让新窗口使用同版写者与链模块。新 once.json 固定 window=2，firstSeq 为本段起号，正常启动仍从 1 开始。旧版本材料只读，不补锚、不恢复。没有新增续跑入口。

Manager 的 closed.json 先于封尾，原生轮可在封尾后完成。首次稳定核实五方链和唯一匹配时，开始值必须不晚于 tail.at。同秒仍须逐项核验。独占保存 manager-anchor.json，仅记录事件号、封尾摘要、匹配轮摘要及原开始值。后续匹配须与原锚一致，resume-proof.json 记录其文件摘要。依赖同机可靠时基与可信本地文件，不能单凭时间证明作者身份，也不能证明宿主交出的历史绝对完整。

仅上述可恢复退出记录携带 seq、managerAnchor。按 firstSeq 到 seq 的规范连续目录核验，按 seq 补原件。未曾稳定匹配时摘要显式为空，恢复时才可首次落锚。若此时再次中断，原退出仍为空而锚已存在，保留待核，不覆盖退出或锚。已知轮丢失、重复、换号、改时、晚开始、证据缺损或版本混用均不补闭合。恢复不重复发送，不开始下一个事件。回退先停新入口，保留读端兼容与所有原件，撤回配套写者和链模块，仅对全新授权目录使用原版。

协议 2 的 resume-proof.json 必含 recoveryExit。连续闭合显式写 null，即使同窗稍后有退出记录也不改变。独立恢复闭合写入本次核验时固定的根 exit.json 原始字节 SHA256。保留该退出原件和锚用于读端复核，不重写退出、不增加恢复或发送权限。此字段不能证明回执作者或排除同权限整体改写。
