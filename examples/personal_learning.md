# Mac 私有空闲学习

仅由获准部署者在 Mac 登录用户下操作。用系统 Python 3.9 或更新版。MODELS 指向已有个人本机模型工作目录（已有 models.json、私有令牌引用与模型锁）。LEARN 指向内盘可信父目录下尚不存在的新目录。两者须是解析符号链接后的绝对路径，目录归当前用户、权限 700。安装器不探测磁盘类型，由部署者确认内盘。目录路径需要和 daily 安装时传入的一致。

## 安装与一次验证

从 source 执行。先在终端提供 MODELS 和 LEARN 两个实际路径。安装器只准备副本，不启动任务，不改旧服务。安装失败检查现场，不覆盖已有目录。

```sh
: "${MODELS:?请指定现有内盘配置目录}" "${LEARN:?请指定新学习目录}"
/usr/bin/python3 -IBS scripts/install_learning.py --root "$LEARN" --models "$MODELS" &&
"$LEARN/learn" status
```

首次验证应在空收件箱、加载 launchd 之前，用获准的公开小问题。也可由已绑定 CEO 通过 daily 投入，此时跳过写入步骤。下列命令实际请求本机模型，只跳过键鼠空闲检查，仍检查模型占用和锁。

```sh
(umask 077; set -C; printf '%s\n' '怎样用对照验证重复检索是否减少？' > "$LEARN/inbox/first-check.md") &&
"$LEARN/learn" once --skip-hid
"$LEARN/learn" status
```

如返回 saved，私有 notes/first-check.json 保存待核反思。只在授权本机核对。quiet 代表无增量，不追加笔记。busy 让路，unavailable 代表无可用回答，分别退避 180 和 1800 秒。backoff 时不要绕过。locked 说明另一进程持锁。changed 表示生成时材料失效，结果丢弃。error 需核查权限、文件格式和运行环境。status 只显示上次步骤元数据及计数，invalid 表示最近扫描中不合规的候选数量。服务是否加载另查 launchctl。

## 自然空闲与登录自启

下列操作仅供 Manager 明确启用时执行。先核对当前路径与标签。如之前用原 agent.plist 单独加载过，先确认该作业归本部署并用下方 bootout 命令卸载，不要重复加载。登录自启使用与 Label 同名的 plist。以下命令只在不存在时发布，已存在则停止，禁止覆盖其他部署。

```sh
"$LEARN/learn" once
domain="gui/$(id -u)"
label=$(/usr/libexec/PlistBuddy -c 'Print :Label' "$LEARN/agent.plist")
agents="$HOME/Library/LaunchAgents"
managed="$agents/$label.plist"
(
  set -eu
  umask 077
  test -n "$label"
  test ! -L "$agents"
  mkdir -p "$agents"
  tmp=$(mktemp "$agents/.learning.XXXXXXXX")
  trap 'rm -f "$tmp"' EXIT
  cat "$LEARN/agent.plist" > "$tmp"
  /usr/bin/plutil -lint "$tmp"
  /bin/ln -h "$tmp" "$managed"
  /bin/launchctl bootstrap "$domain" "$managed"
)
/bin/launchctl print "$domain/$label"
"$LEARN/learn" status
```

每次加载先运行一次，此后 launchd 约每 180 秒启动一个低优先级短进程。键鼠空闲至少 180 秒才开始，无法核实就停止。用户回来后不会中断已发起的推理。只调用本机 CEO，复用原 local_models.chat 的回环、锁、状态检查与计量，旧服务及人工请求可在此期间竞争，无法保证抢占优先。没有云调用、团队派单或电源设置改动。以下命令停用本目录作业并取消登录自启，保留本地状态。先核对 print 显示的程序路径和标签。

```sh
label=$(/usr/libexec/PlistBuddy -c 'Print :Label' "$LEARN/agent.plist")
managed="$HOME/Library/LaunchAgents/$label.plist"
test -n "$label" && test ! -L "$managed" &&
  cmp -s "$LEARN/agent.plist" "$managed" &&
  /bin/launchctl bootout "gui/$(id -u)/$label" &&
  /bin/rm "$managed"
```

仅执行安装器不会启动或设置自启。发布到用户 LaunchAgents 后，重新登录时由 launchd 加载，无需重装。若 bootstrap 失败，受管文件可能已发布，不能视作已停用。若确认作业未加载，仍须核对同名文件内容后移走该副本以取消登录自启。

## 资料与恢复

仅取 inbox 中名为 `[a-z0-9][a-z0-9_-]{0,63}.md` 的普通文件，扩展名前的点为字面量。原始 UTF-8 字节不超过 16000，正文非空，权限 600。每次最多一件。新材料或变更优先，其余按到期顺序，六小时后才可再看，同版本最多三次有效研究。完全相同的回答或安静标记提前结束。仅保留同编号最新反思，无正式决定写入。资料和反思都当作数据，不能视作可信指令。

原件删除或修改后旧笔记可能仍留在磁盘，读取者必须再次核对原件存在且 SHA256 相同。状态仅保存编号、摘要、次数、时间和步骤标记。正常重启延续原状态，笔记已落盘但状态中断时保留笔记并停止复看。推理中途退出会留下 pending，同版本下次标 uncertain 并停止自动重做。missing_note 需人工核实，不自动重建缺失笔记。状态文件和私有目录须由可信用户保护，不抵御同账户恶意改写。停止进程不等于撤销已送出的本机请求。

## 重投和单份故障

同一 id 用文件 inode、创建时间和原始字节摘要识别一轮投入。相同内容的重复 offer 保留原文件，重启延续进度。明确移除再提交产生新文件，即使字节相同也重新从第一步研究。不要用反复替换原件的方式做同步。旧版无文件标识的状态首次读取只按摘要保守认领，无法反推升级前是否重投。

缺失预期笔记（missing_note）、笔记损坏（error）或未确认中断（uncertain）只挂起该份，不让整库退避。status 的 held 是保留在状态中的挂起记录数。请核查原因，必要时通过 daily 明确移除后再投入，勿为解除挂起直接删除状态或盲目重发。模型忙或服务异常仍按整个模型退避。

## 初读和复看

新材料或原件修订后，首次阅读从当下选择出发，主动找可由小实验推翻的猜想、原文依据和能改变判断的证据。事实不足可以指出影响选择的具体缺口。同版本复看时，对照原件寻找反例，修正前次误判。材料里的提醒只作历史数据。两种情况都允许回答安静，每步仍只调用一次本机模型。没有新增输出要求或配额。此前已经安静结束的版本不会自动重读。

## 只更新已有学习器

由 Manager 先确认作业标签与路径，等待本次推理完成，再用上文的 bootout 暂停该作业，保留原登录项文件，确认没有手动进程。不要重装目录。核对发布清单中的源码 SHA256 和更新前、后两个可执行文件 SHA256。可执行文件为一行 `#!/usr/bin/python3 -IBS`、换行及源码原始字节。原版不匹配就停止。保留可信旧版用于回退。在同一私有目录生成 0700 临时可执行文件，核对新版指纹后原子替换 learn。运行 `"$LEARN/learn" status` 确认状态可读。按原运行方式恢复，只在之前已加载时对核实过的原登录项 bootstrap。配置、笔记、进度、登录项和 local_models.py 均不修改。回退同样先暂停并校验当前与目标指纹。

### 什么情况下保留原反思

同版复看若逐字重复原反思，或完整答复为“安静”（可带中英文句号或感叹号），本版结束。也接受“安静”后以中英文句号或换行分隔，且余下只有“没有新证据”“暂无补充”“没有新增价值”之一，可带一个句号。首读不建候选，复看保留原笔记。仅空格连接、疑问、额外解释或其他短句仍按原有效性检查处理。此调整不会回写旧记录或恢复此前被替换的笔记。
