# 双角色本机研究与一次前台交接

在可信 Mac 用户目录内运行。只投入已去敏且获准供 CEO 和 Liaison 共同研究的资料。禁止投入个人记录、对话、密钥、第三方原件。shared 是投料者的确认，程序不替人脱敏。自动步骤只请求已有回环本机模型，不调用 GPT、不写 Wiki、不发信。

## 准备与取回

由 Manager 在自己的原生会话中从源码根运行。HUB 为可信父目录下尚不存在的新内盘绝对路径，MODELS 是已有的本机私有模型目录，均使用规范路径，不经过链接。安装时自动绑定当前 CODEX_THREAD_ID，不修改它。安装器不会加载登录项。Apple 系统 Python 3.9 或以上，无新增依赖。

```sh
/usr/bin/python3 -IBS scripts/install_cycle.py --root "$HUB" --models "$MODELS"
C="$HUB/cycle"
"$C" status
echo '{"id":"check-a","shared":true,"role":"ceo","difficulty":"complex","conflict":true,"text":"合成对照中程序更快，人工复核次数却上升。怎样判断整体是否节省时间？"}' | "$C" offer
"$C" once --foreground
"$C" once --foreground
echo '{"id":"check-a"}' | "$C" read
```

id 为小写字母或数字开头，可含下划线和连字符，总长 1–64。正文非空，最多 16000 UTF-8 字节。difficulty 取 normal 或 complex，conflict 为证据冲突布尔值，可选 deadline 为未来 Unix 整秒。sha256 绑定完整投料（含编号和调度条件），同号相同请求幂等，冲突拒绝。不得用换号重复发送。read 返回原料、摘要、按时间追加的 results、前台反馈及交接号。结果仅供复核。核对实际模型和 token 时在原 MODELS/model-usage.jsonl 用角色、时间和 answer_sha256 联合查证。

每次 once 至多一步。默认 HID 空闲至少 180 秒，--foreground 仅跳过 HID。两端健康探测后再由 local_models.chat 持原端口锁复核。CEO 首选 Muse，Liaison 首选 Qwen4，首读允许另一空闲角色代读。新料优先，同级优先近截止，再处理前台反证、另一角色独立复核，六小时后可再追问。若反馈复看成功后已有两条有效输出且来自同一角色，下次可用的独立复核机会给另一角色，不必等六小时。该次占用第三个名额，短期限内可能比旧版多调用一次。通常每份至多三次有效输出，前台反馈另有一次复看机会。静默或重复即停。忙或失败时退出让路，推理错误退避 30 分钟。原工作优先，已开始的推理不能保证抢占。意外中断留下 pending，不自动再发，其他材料仍可运行。首次取锁和其他命令遇锁冲突立即让路。仅在本机模型返回或报错后，写回取锁遇忙时按单调钟最多等待 250 毫秒，每次休眠至多 10 毫秒。实际调度可能更晚。取得锁后重读当前账本，复核在途标记和截止时间。不会重做模型调用、账本读取或保存。持续竞争或存储故障仍可能留下 pending，先查状态，不凭异常猜测效果或重发。

## 前台判断和结算

仅原 Manager。先核准议题、目标角色、线程、云端可见范围和额度。把下列占位符替换为真实验证值，动态数据用 JSON 序列化。示例次数仅演示，不表示平台剩余额度、费用或授权。

```sh
echo '{"id":"check-a","sha256":"投料摘要","remaining":3,"reserve":2}' | "$C" route
echo '{"id":"check-a","sha256":"投料摘要","remaining":3,"reserve":2,"authorized":true,"role":"liaison","thread":"核实的目标UUID"}' | "$C" claim
```

remaining 是调用者刚核实的可用前台任务次数，扣除已结算消耗但尚未扣除本库未结票据。reserve 是给工作的预留次数。未知传 null。每次重新核定，不能沿用过时数值。程序只计本库未结和结清总数，不连接平台账单。remaining 必须大于 reserve 加未结占位。普通无冲突问题保留本机处理或延后。复杂或冲突议题先用本机，已有初判、已静默、明确双忙或距截止不超过 15 分钟均可建议前台。健康探测失败且无上述依据时延后（available 为 null，decision 为 defer），不占票。过期或本机效果不明时不发。route 仅建议。claim 重新判断，先落票再返回。仅 send 为 true 且许可仍有效时才可经可信宿主向指定既有会话发送一次原 prompt，切勿传模型或推理设置。其他输出一概无发送资格。

```sh
echo '{"ticket":"原票号","thread":"目标UUID","turn":"原生实际轮号"}' | "$C" bind
echo '{"ticket":"原票号"}' | "$C" inspect
echo '{"ticket":"原票号","thread":"目标UUID","turn":"原生实际轮号","verified":true,"answer_sha256":"完整可见回答原始UTF8小写SHA256","feedback":"核准的可共享反证与复看建议"}' | "$C" settle
"$C" status
echo '{"id":"check-a"}' | "$C" read
```

只有在 Manager 核对实际线程、原轮、原文摘要、完成状态和结果摘要后才结清。程序不自行认证原生回执。inspect 只看原票及结算摘要，不恢复发送权。同号重复结算只返回 replay。回执未知一直占位，严禁补发。反馈须去敏，可由下一次 once 复查。撤回使用下式，旧结果停止读取，迟到推理丢弃。原票仍可核账，不恢复原文。撤回不能取消已发请求或清除外部副本。

```sh
echo '{"id":"check-a","sha256":"投料摘要"}' | "$C" withdraw
```

## 登录项

仅由授权部署者操作。每个 HUB 一个标签，替换 LABEL 为安装器打印值。首次启用前核对私有目录，不覆盖已有文件。用户登录期间约每五分钟执行一次，不改变电源设置。下列命令仅在决定启用后使用。

```sh
: "${LABEL:?请指定安装标签}"
AGENT="$HOME/Library/LaunchAgents/$LABEL.plist"
( set -eu; umask 077
  test ! -L "$HOME/Library/LaunchAgents"
  mkdir -p "$HOME/Library/LaunchAgents"
  test ! -e "$AGENT" && test ! -L "$AGENT" || exit 1
  set -C
  cat "$HUB/$LABEL.plist" > "$AGENT"
  /bin/launchctl bootstrap "gui/$(id -u)" "$AGENT" )
/bin/launchctl print "gui/$(id -u)/$LABEL"
```

停用前确认作业路径。加载失败仍可能留有登录文件，须另核对。

```sh
cmp -s "$HUB/$LABEL.plist" "$AGENT" && /bin/launchctl bootout "gui/$(id -u)/$LABEL" && /bin/rm "$AGENT"
```

适用可信同账号小型资料库，账本上限 16 MiB。status 只显示计数，详情按编号读取。安装副本仅共享模型配置与锁，不读旧学习库。线程环境与目录依赖可信宿主，同账户可写文件或伪造环境，不能提供系统级隔离。不要回滚账本、手改票据或复制多个 HUB 重复发起。

## 安静声明

本机回答以独立的“安静”开头时，可以在句号、叹号或换行后附一句简短解释（正文至多 96 字符）。这会结束本轮本机研究，不新增候选，也不抹去已有结果。仅在正文提及“安静”、使用问号或附多句意见时保留原回答。需要提出新意见时，不要用独立的“安静”作为开场。明确结算的新反馈仍可触发原有复看机会，既往记录不重算。

本次调整沿用原命令与账本格式。已保存的未完事项在下一次调度时适用新条件，原票据不重发。安装副本不会随源码自动更新，已绑定摘要的入口须先按原流程退出、显式升级并重新安装。

### 在途项查询

同一项已有 pending 且无旧票时，route 与 claim 校验请求后直接沿用 hold、send=false，available 为 null 表示本次未探测。held 仍统计所有未结票据，urgent 仍按决策时距截止不超过 900 秒计算。旧票优先沿用原票号，不恢复发送权。查询不清除占位、不认定完成。其他项的健康探测仍可能持锁阻挡写回，250 毫秒等待上限不变。已安装入口必须继续匹配原精确摘要，升级须按原流程退出再安装。

### 反馈复看

`cycle read` 增加 `reviewed`。没有反馈时为 `null`。已收到反馈但复看尚未成功写回时为 `false`，包括在途、模型忙和失败退避。成功写回为 `true`，即使本次答复是静默或重复，结果条数也可能不变。该值仅说明反馈复看进度，不表示采纳、审批或保证再调度，不能作为重发依据。非法标记拒绝读取。
