# Mac 独立研究席

仅供可信 Manager 在新建的双队实验域按需操作。普通路径、已有库和后台无入口。准备器使用合成的 Manager 与 Liaison、原版 Registry 配对和 Node inspect，生成一份暂定 unknown 的 B1 复核请求。真实来源、授权和选题由操作员在外层核对，准备器不会证明原会话身份。仅执行命令和显式新版预检可启动官方宿主。所有路径、命令、二进制和授权由 Manager 控制，禁止暴露给模型或不受信任的调用者。

## 原版 0.179.0 操作

从完整源码根执行，使用有 Node 和系统 clang 的 macOS、Python 3.10+。先将已核准的输入存成与 [样例](research_native_sample.json) 同形的 JSON。只接受 plan 与 rows，最多 64 行，组别 A/B，值 1、0 或 null。仅固定模板、数值组别、方向、阈值和二值传给模型，行号从 0 开始。样例只供离线检查。一次实验只建一域，不得平行另建目录规避许可。

```sh
export PYTHONPATH=python/src
py=python3
root="$(mktemp -d)/audit"
root="$("$py" -BS -c 'from pathlib import Path; import sys; print(Path(sys.argv[1]).resolve())' "$root")"
module=codex_team_context.research_native
"$py" -BS examples/research_native_prepare.py prepare "$root" < examples/research_native_sample.json
```

保留 root 与返回的 attempt，换入下文。有效期 600 秒，发前需剩余超过 130 秒。prepare 开独立库、冻结、核算、封名单、预留登记、写 send_intent。不会打开 Codex。inspect 只读官方本机程序摘要与原记录，不创建原生会话。

```sh
a='填写原尝试号'
"$py" -BS -m "$module" "$root" status "$a"
"$py" -BS -m "$module" "$root" inspect "$a"
```

**单次真实投递**。Manager 应核准输入与 inspect.packet、席位及代次、订阅与费用边界，单独确认本机官方签名及 inspect.cli 对应的 0.179.0 二进制，官方 openai 提供商和无替代路由。要求强金额上限、无法确认授权或现有配置能启动未获准的服务时禁止执行。confirm 只绑定这份意图和检查快照，不能证明用户批准。不得自动串接检查与发送。

```sh
"$py" -BS -m "$module" "$root" send-once "$a" --authorize-one=填写已独立核准的confirm
```

无论返回怎样，禁止再次执行。只有 received 且用量相符可核销，只有 settled 且仍在授权内可看输出。尚未开始时可用 cancel 放弃。未知保留席位和预留，超限或冲突保留待核。成功路径如下。

```sh
"$py" -BS -m "$module" "$root" status "$a"
"$py" -BS -m "$module" "$root" collect "$a"
"$py" -BS -m "$module" "$root" output "$a"
"$py" -BS examples/research_native_prepare.py revoke "$root"
"$py" -BS -m "$module" "$root" draining "$a"
"$py" -BS -m "$module" "$root" retired "$a"
```

## 约束和证据

- 首次新建的实验 registry.json 设置 macOS UF_IMMUTABLE 封住两队名单，连普通增员也被禁止。业务预留和研究席共用限额 2，业务保底 1。不要给已有团队运行或解封。退出后保留证据，最终由操作员核对 retired 后对该临时目录单独解除文件保护再销毁，不得复用。跨域及恶意同账号不受此保护。
- 正式专用席只绑定一次匿名查证，ephemeral 线程仅承载本次执行。固定官方程序通过 app-server 标准管道收发，清空继承环境仅保留 HOME、系统 PATH。宿主自行处理既有登录。新空工作目录、isolatedDynamicTools=true、空工具表、禁搜索、禁申请、只读无网络沙箱、禁 provider 回退。核实隔离回显、空历史、模型 gpt-6-sol、medium、官方 provider 和版本，绑定 threadId 后才启动一次 turn。异常通知、服务器请求、工具、改模、缺证明一律停止。模型无法提供宿主证明。未验证官方程序内部传输层重试或服务端路由。
- b2.json 由原研究锁保护。发前原子转 unknown，保留二进制、审批、输入摘要与预留，宿主身份、轮次分段保存。已退出且终态、用量和结构化结果齐全时，原子保存回执和摘要。无法验证的答复保留未知，禁止按完成结算。核销时绑定原尝试、信封、席位代次、线程、轮次及资源。失权后禁止查看结果，已落的可信回执仍可核销。进程异常、丢终态或提交前强退均可能长期未知，不超时解锁。
- 单进程管道预算 120 秒，退出另限 5 秒。单作业上限 16384 tokens 为核销复核线，超出保留占用。实际费用独立标为 unknown，不折算为零。每域一席一单，无跨域日额度、硬金额或全系统隔离保证。模型仅提出一条删例与枚举建议。父进程按冻结定义复算 B1 和各次删例，verified 表示统计吻合，additionalCounterexample 表示核实了会改变判定的一次删除。采信与业务决定由原责任人另审。

## 0.179.0 启动和关停核验

当前策略为 native-rate-v4，旧版意图、核验值和席位绑定均不得借新策略发送。历史未知作业按原版封存，不迁移、不操作。旧域若有未知请求须保留原记录，不能重建域重发。只在 Manager 独立确认本轮没有发出过模型请求、授权仍有效且适用新策略后才准备本轮新实验。

- 线程启动固定传入 `baseInstructions="Only evaluate the given numeric audit."` 和 `developerInstructions="No tools. Reply with JSON only."`，环境、动态工具和能力根均为空数组。完整保留 medium 和禁用搜索配置。两段指令由产品固定，禁止调用方传参覆盖。
- 初始化核对 `rate_audit/0.179.0`。远程控制通知只接受无请求且 status 为 disabled 的状态。启动回显和 thread/started 公告可先后互换，发前二者必须一致。核对模型、官方提供商、空环境、空历史、无继承来源、工作目录和只读隔离。缺失、冲突或超时一律停发。
- 轮次中只接受严格归属的已知项目、增量和有限元数据。设置通知需复核模型、权限、环境和档位。出现请求、工具、改模或错误身份即停。收到可信终态后关闭标准输入，继续限时读取至 EOF 并核实进程退出，防止积压通知堵塞。可接收同轮迟到的用量证据，尾部不安全事件同样阻断核销。
- status 的 transport 仅记录固定阶段、已核实的线程号、轮次号、终态类别、摘要及可得用量。failure 记录阶段和分类，不回传宿主错误正文。失败后保留 unknown 和原意图。终态摘要单独存在不能放行。控制进程硬退出可能只留下上一个持久阶段。

### 技能变更通知

仅将通过通知外壳校验且 `params` 为 `{}` 的 `skills/changed` 视为空通知。客户端不访问、列举或重载技能，不因此发起请求或改变工具、权限、身份、终态和计费判断。缺少参数、参数携带内容或带有请求号均拒绝。该通知不能证明执行完成。连接异常且缺少完整证据时，原作业保持未知并占用席位，禁止重发。协议兼容修复不追认历史未知作业。


### 同一认证主体的初始路由就绪

只接受严格无请求号的 `account/updated` 通知，参数必须恰含 `reason`、`authMode`、`planType`。前两项必须分别为 `workspaceRoutingReady` 和 `chatgpt`，第三项仅按 0.179.0 已知枚举校验，拒绝未知、缺失、空值和额外字段。可先于或晚于技能变更通知。通过后丢弃，不查询、记录或输出账户及套餐，不改变身份、权限、模型、路由或用量。该通知不能证明授权、费用资格或任务完成。其他认证或路由变化一律停止，未知不重发。


## v4 终态凭据和重启

新建域由准备器创建专用的 0600 随机完整性密钥 receipt.key，指纹纳入席位绑定。不要复制、打印或发送密钥。密钥只用于本地账本认证，不是官方签名或账号凭据。旧版本不补密钥，不重新授权旧意图，不在原域运行新程序。此前未知作业继续封存。已知发出或收到用户消息只能说明进度。缺原生成功终态、完整用量、可信结果与正常退出凭据时，不具备追认条件。

1. 固定 attempt 的 send_intent 转为 unknown 后，在同一研究目录独占新建 native.once 并同步目录。它只阻止重复发送。它和独立输出、进程号、超时都不能单独证明完成。
2. 核实宿主隔离和线程、轮次、完整终态、结果与用量。若宿主回显 userMessage，核对其内容与实际发送的单条纯文本输入一致。推理消息只核类型和归属，不保留内容。终态后继续排空 stdout，接受同轮迟到用量，区分 JSON null 与真实 EOF。要求进程退出码为 0。错误在 status.transport 中保留固定阶段、事件类别及可得身份信息，不保存原错误正文。
3. 父进程验证枚举、引用范围并独立重算删例。只保存有限枚举编码、行号、验证结论及摘要，不保存原始回复。持研究短锁一次原子写入 b2.json 的 native 凭据、expected 摘要、received 状态和 HMAC-SHA256 认证标签。凭据包括原作业、信封、席位和代次、实际输入摘要、宿主隔离、线程轮次、终态摘要、用量、EOF 与退出码。提交前中断仍保持 unknown。收到后中断可仅运行原号 collect。
4. collect 校验本域密钥、尝试标记、认证标签和凭据，对原账本一次写入 settled、用量、释放状态与新标签。重复 collect 验证后返回原状态。竞争只短暂等待本队会计锁，不重复调用模型。核销不退池。输出按授权将内部编码还原为结构化结果，expected 对应存储凭据，不对应显示视图。撤权或过期后只允许核对、结算和排空，不允许 output。
5. 核销前若发现伪造、缺失、超额、冲突或终态不完整，停止操作并保留原证据。不手改或清空任何文件。当前测试覆盖进程异常退出，未证明整机掉电、存储损坏、整域回滚、恶意同账号读密钥或官方服务账单的一致性。实际费用仍未知。

## 新版独立域

仅在运营者核准的全新 Mac 隔离域，逐次显式选择 `--mac-alpha5`。该标志位于模块或准备器名称之后、其他参数之前。无自动探测切换、自由版本值或环境覆盖。Python 的 prepare、revoke、Native 和 command 对应关键字为 `alpha5=True`。省略时保留旧版语义且不能打开新版作业。旧域不补登记、不迁移，不把旧回执或批准用于新域。旧版核销不启动客户端。

新版固定路径为 /Applications/ChatGPT.app/Contents/Resources/codex-cli/CodexCLI.app/Contents/MacOS/codex。SHA-256 为 `c68f403062f1cba98f8ea05f9162a318b3adc9097001ebf02ed71a58e5c42b36`。调用系统 codesign 严格验证 Apple 链、标识 codex、Team 2DC432GLL2 和证书主体 Developer ID Application: OpenAI OpCo, LLC (2DC432GLL2)。签名前后校验摘要，在启动时复查，初始化和线程双回显必须均匹配 0.180.0-alpha.5。保持原模型、通知名单、隔离、结果与异常核销要求。摘要与签名策略进入席位绑定，新审批前缀、新策略域及独立密钥共同区分新旧意图和凭据。

### 只预检，不发模型轮次

从源码根用可信 Python、Node 和私有终端。下列第一段只创建临时合成域，冻结样例和预留本地意图。每次操作使用同一 root 和 a。不要把准备器输出转发给模型。

```sh
umask 077
export PYTHONPATH=python/src
py=python3
module=codex_team_context.research_native
root="$("$py" -BS -c 'import tempfile,pathlib; print(pathlib.Path(tempfile.mkdtemp()).resolve() / "audit")')"
a=$("$py" -BS examples/research_native_prepare.py --mac-alpha5 prepare "$root" < examples/research_native_sample.json | "$py" -BS -c 'import json,sys; print(json.load(sys.stdin)["attempt"])')
```

只有 Manager 核实完整授权及客户端环境后可手工运行下面这一条。独立子进程最多等待握手 30 秒，另有签名检查及关停预算。只写 initialize、initialized 和 thread/start，随后关闭 stdin，核验余下通知、EOF 和正常退出。没有 prompt、turn/start、重试、自动派发或核销。成功仅返回状态、版本、隔离标志及 turnStarted=false。拒绝退出码 2，保留原因分类。失败后先核查，禁止改号重试。

```sh
"$py" -BS -m "$module" --mac-alpha5 "$root" preflight "$a"
```

仅预检的域可按原号取消未发送意图并退出。先确认从未启动模型轮次。若状态未知须封存。以下命令不启动官方宿主，输出只供私有操作员查看。

```sh
"$py" -BS -m "$module" --mac-alpha5 "$root" cancel "$a"
"$py" -BS examples/research_native_prepare.py --mac-alpha5 revoke "$root"
"$py" -BS -m "$module" --mac-alpha5 "$root" draining "$a"
"$py" -BS -m "$module" --mac-alpha5 "$root" retired "$a"
```

预检结果不构成真实投递许可。正式作业仍要求独立授权、inspect 后人工确认及一次性凭据，所有命令同样带固定前置标志。未知不重发。假设同账号程序、官方安装目录、HOME 与签名服务受信，检查与进程启动间不被替换。握手只验证宿主报告和本地可观测的隔离条件，不能证明外部计费或宿主内部行为。禁止把模型文本作为任何权限或结算凭证。
