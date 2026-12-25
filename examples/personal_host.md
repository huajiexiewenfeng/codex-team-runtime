# 私有组织的三个独立会话

部署由 Manager 完成。先在可信本机核实三个不同的原生会话及其 UUID。CEO 使用 GPT 6.3 Astra Max，Liaison 使用 GPT 6.3 Astra 高，Manager 沿用原会话。安装器不创建会话、不改模型设置、不登记团队或全局 Skill。

## 一次部署

使用 Mac 系统 Python 3.9 及以上，无需安装包。下列变量由部署者在可信终端提供。ORG 为受控私有父目录下尚不存在的组织根，MODELS 为现有本机模型配置目录，均使用解析符号链接后的绝对路径。三个身份变量为已核实的小写规范 UUID。不要把真实参数写入源码。也可从其他工作目录用安装脚本的绝对路径启动。

```sh
/usr/bin/python3 -IB scripts/install_personal.py --root "$ORG" --models "$MODELS" \
  --ceo "$CEO" --liaison "$LIAISON" --manager "$MANAGER"
```

安装器只复制指定模块和三个 Skill，最后才开放 bin/wiki。组织目录权限 700，binding.json 权限 600，只保存线程映射和配置目录路径。data 为私有新库。入口使用隔离解释器和本组织 lib，不从当前目录或 PYTHONPATH 加载模块。失败保留现场，不在原路径重试覆盖。无自动升级、迁库或换绑。原库不可因换会话而直接重装。

## 持续使用

在对应独立会话的项目指令或首次提示中明确指定部署后的绝对路径，例如“每次开始和恢复时先读组织根下 skills/ceo-session/SKILL.md，核对身份，再按当前问题接续”。Liaison 改用 skills/liaison-session/SKILL.md。Manager 保留原流程，仅在记录获准事实时读 skills/personal-wiki/SKILL.md。后者也列出各操作示例。临时提示在新会话不保证保留，恢复时重读。不要把整个私有目录加入共享项目。

在各自可信会话中执行，每个管道仅处理一项请求。先查身份。第二条仅限 CEO 和 Liaison 在获准时执行。

```sh
printf '%s\n' '{"op":"status"}' | "$ORG/bin/wiki"
printf '%s\n' '{"op":"local","prompt":"如何检验重复检索是否减少？"}' | "$ORG/bin/wiki"
```

status 仅返回 ok 和 actor，无推理或健康探测。local 按角色调用已有 local_models.chat，使用原配置、锁和内置的当次忙闲检查，CEO 对应 Muse、Liaison 对应 Qwen4。无需同时探测另一端。需要双端健康诊断时由 Manager 在受控环境单独使用原 local_models.health。候选不写入 Wiki。Manager 可在原私有模型目录的 model-usage.jsonl 以 answer_sha256、角色、调用时间核对实际模型和可用 token 数。重复回答可能同摘要，需结合时间核对。入口 elapsed_ns 含状态检查，模型日志的耗时仅覆盖模型请求。两者都不代表人工节时。

单次输入 UTF-8 JSON 至多 1 MiB，本机问题去除首尾空白后 1–16000 字符。非零退出或 ok 为 false 时不推断成功；不盲重试，写入结果不明先查当前页。无定时、云回退、自动发信或后台 GPT。

## 如何读回结果

本机仅把模型连接器明确的忙提示映射为 `local_busy`，其他推理错误为 `local_unavailable`。两者都停止，均不能用来判断请求是否已投递，不自动重试或转云。不会返回原异常文本。

Wiki 失败只透传 `not_found`（核对编号）、`conflict`（读回合并）、`withdrawn`（停用来源）和 `unavailable`（结果未知）。其余核心拒绝统一为 `wiki_rejected`，身份、参数或异常等入口拒绝为 `request_rejected`。成功的 `needs_review` 表示该版本待复核，不能继续引用。id 须完整匹配 `[A-Za-z0-9][A-Za-z0-9_-]{0,79}`。具体处理见部署目录 skills/personal-wiki/SKILL.md。

## 信任边界

由可信宿主保证 CODEX_THREAD_ID 来源、程序完整性和目录权限。不同角色不得设置环境变量冒用或直接翻库。相同系统账户有能力改环境和文件，入口无法提供系统级身份隔离。资料进入终端可能对当前 GPT 会话可见，只使用兼获相应授权的材料。换线程须由 Manager 重新确认身份及数据承接方式，未知线程拒绝访问。
