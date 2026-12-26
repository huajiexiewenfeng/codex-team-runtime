# 共享研究的本机前台入口

在 source 根由安装 HUB 时的 Manager 使用原环境执行，ORG 已装四域 Wiki，HUB 是已核准的 cycle。安装不启动任何进程。

```sh
/usr/bin/python3 -IBS scripts/install_explore.py --org "$ORG" --hub "$HUB"
```

请分别把私有目录 skills/ceo-session/explore.md、skills/liaison-session/explore.md 指给原绑定会话。原 Skill 正文和 daily 不变。CEO 或 Liaison 经 bin/wiki put/get 整理核准供双方本机研究的 shared 页，核对版本。仅原作者能明确投入该版。两个角色均可查当前结果。每次向 "$ORG/bin/explore" 传一份 JSON。

```json
{"op":"offer","id":"contrast","revision":1,"shared":true,"focus":"找能推翻这个方法的反例","difficulty":"normal"}
{"op":"list"}
{"op":"read","id":"contrast","revision":1}
```

id 是 shared 页号，revision 必填，focus 可省略（默认自主选择），difficulty 可选 normal 或 complex，conflict 可选布尔，默认 false。首选本机角色取自身份。每版一个意图，重试须完全一致。仅投入标题、正文、取向及版本定位，不带来源文本、别名或历史。cycle 文本合计最多 16000 UTF-8 字节。

offer 返回 cycle 的 id 和 sha256，保存这两个字段供 Manager 按原协议撤回。list 列当前投送定位，read 取本机候选 results、feedback 和状态。需要审核后续前台交接时 Manager 先让原角色 read 核对现行，再按 B 的流程独立判断。此入口不运行模型或发信。正常等待原调度，或由 Manager 独立运行 "$HUB/cycle" once --foreground。撤回或换版前 Manager 用原 {"id":"cycle号","sha256":"原摘要"} 送 "$HUB/cycle" withdraw，再处理 Wiki。Wiki 单边失效后此入口拒绝旧内容，B 内副本仍须独立撤回。真实安装、运行、撤销仅由 Manager。

## 接入与使用

使用本人核准的内盘私有绝对路径。先暂停相关前台操作，核对四域库、原 Wiki、原 cycle、依赖、身份绑定、配置和角色目录。安装器只加 bin/explore 和两份 explore.md，同版重复安装不覆盖；未改动两份原 SKILL.md。请在两个既有会话各交接一次对应附页的位置，恢复时按需读取。旧会话不会自动发现新附页。撤销或升级任一依赖前先由原安装者在同版源码下移除入口和附页。状态保留。三个文件分别发布，遇中断用同一命令核对续办，入口最后发布。异物或版本漂移停用并独立核对。

```sh
/usr/bin/python3 -IBS scripts/install_explore.py --org "$ORG" --hub "$HUB" --rollback
```

在核对原生身份后，以下为合成页的端到端用法。材料须明确允许两角色在本机研究，不能夹带私人资料。已存在主题请先看当前页，不直接覆盖。原 Wiki 的 sources 与 aliases 不进入题目。focus 也只填获准共享的问题，最多 512 字单行。

```sh
printf '%s\n' '{"op":"put","scope":"shared","kind":"research","id":"contrast","title":"检查顺序","body":"交换两个步骤能否降低遗漏？","aliases":[],"sources":["synthetic:example"]}' | "$ORG/bin/wiki"
printf '%s\n' '{"op":"get","scope":"shared","id":"contrast"}' | "$ORG/bin/wiki"
printf '%s\n' '{"op":"offer","id":"contrast","revision":1,"shared":true,"focus":"找反例"}' | "$ORG/bin/explore"
printf '%s\n' '{"op":"list"}' | "$ORG/bin/explore"
printf '%s\n' '{"op":"read","id":"contrast","revision":1}' | "$ORG/bin/explore"
```

只对当前原件核实后提交。list 是本地意图目录，显示仍有现行共享页的定位，包含已预留但 B 尚未确认或已撤回的意图。read 才会核对 B 是否可读，results 为空不表示通过。pending 表示在途，quiet 可停止，handoff 只说明已有交接票，feedback 为待核摘要。遇 explore_unavailable 不使用旧缓存。首次投送前在 ORG/data/.explore.json 原子保存来源指纹及投送摘要，不保留原文。若中断，先 read，再按需用完全相同的 offer 恢复；同源不同意图拒绝。B 撤回后原编号不可重用。无新证据不反复改版。

`explore read` 的 `reviewed` 透传同项复看证据。未收到反馈或旧 cycle 没有该字段时为 `null`。有反馈但尚未成功写回（含在途、忙碌、失败）为 `false`。成功写回为 `true`，包括静默和重复答复。非法值拒绝读取。不从 pending、quiet 或结果数推断复看，不表示采纳、审批或保证再调度，不能据此重发。

复看时分开事实、推论、独立反例和下一步，先核实，后决定是否用 bin/wiki put 写本人新页，绝不自动同步。新证据经修订核实后可重新投入。若已安装 C，选择值得试用的现行页，由原角色送以下示例至 bin/improve。后续按 personal_improve.md 由 Manager 核准基线、实际试用和独立测量，角色再复看，不调用 C 也可照常使用本入口。

```json
{"op":"propose","id":"order-check","expected":0,"source":{"scope":"shared","id":"contrast","revision":1},"basis":"对照记录","hypothesis":"换序减少遗漏","risk":"可能增加误报"}
```

## 边界

- 仅识别原生会话绑定，依赖同一用户与可信目录。安装后固定两端程序、库、配置及身份绑定摘要。权限或指纹变化拒绝。不能抵御同账号篡改、直接操作独立 B 的能力或伪造系统环境。角色不能用 explore 代领前台额度、写反馈、发消息或启动推理。
- 只按 Wiki 当前锁内快照展示。已返回的内容不能远程收回。若来源已失效，立即停止使用并由 Manager 用保存的回执向 B 单独撤回。只传回执 id 和 sha256 两字段，确认 withdrawn。不得把 Wiki 撤回、移除入口或隐藏本地意图当成 B 已清除。B 原调度独立工作，未撤回前仍可能处理已投材料。若前台票据已有未决，按 B 协议核对，禁止重发。结果和前台摘要的真实性仍须原角色和 Manager 独立核验。

## 更换 cycle 或退回旧版

安装器接受当前源码生成的 cycle，以及五个完整正文摘要已固定的历史版本（摘要前缀 bb5db1af、8d083106、62277f66、aa2ccc41、e133fef4，完整值见安装器）。解释器首行须完全匹配。每次生成的 explore 仍只接受安装时的那一个完整可执行文件。

1. 由原安装者暂停相关入口及调度，核对没有在途或未结操作，保留原程序、权限、回执和账本备份。先在原依赖仍完整时执行上面的 --rollback。
2. 由获准维护者核验目标版本，在停用状态下按原升级流程替换 HUB/cycle。保留目录位置、权限、配置和账本。不要对已有 HUB 重跑新建安装器。
3. 用目标版本对应的可信源码重新安装 explore。核对原回执与 read、status 后再恢复。退回时同样先退出当前入口，再恢复已核验的旧程序并重装入口。若已发生意外漂移，先停用并独立核查，禁止改写绑定摘要或清空账本。

离线复验可将 EXPLORE_BASE_CYCLE 指向已核准的 aa2ccc41 版 personal_cycle.py 正文文件，运行下列命令。未提供该历史文件时仅跳过精确往返用例。

```sh
EXPLORE_BASE_CYCLE="$BASE_MODULE" /usr/bin/python3 -IBS -m unittest discover -s python/tests -p 'test_personal_explore*.py' -v
```

### 学习库兼容

安装时除当前源码外，仅兼容上一版 personal_learning.py 完整正文 SHA-256 `bce6210cfac834f5e7a8cb2dbdfafe2d5d559759eba5848f64c48688a2ece6e1`。已安装的 explore 仍绑定安装时的实际库。升级或回退须先在原绑定完好时按原流程撤下 explore，再换库并重新安装核对。不可直接替换已绑定的文件。留在旧库不会获得新版静默判断。
