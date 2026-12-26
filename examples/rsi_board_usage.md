# 为本机 RSI 看板接入专属 Codex 用量

可选功能。沿用原看板命令、注册表和原生组织配置。运行时将 scripts/rsi_board_usage.py、scripts/rsi_board_notes.py 和 scripts/rsi_board_data.py 放在同一可信源码目录。未启用用量源时旧数据包保持原约定。查看 [原看板说明](rsi_board.md)。

只有可信宿主已经提供两个独立核准的结构化导出时才开启。宿主在改善动作发生时核准专属归属，在该轮完成后独立核对宿主终态、实际操作者、时间和单轮用量，再从受信记录自动导出对应文件。不可从聊天或时间接近猜归属，不应由人逐条拼接或由模型自报。混合用途、计量不清或尚未完成的工作不入账。看板不读取原始日志、不请求账户、不发起调用，也不生成或认证宿主授权。

## 专属用量入口

旧配置不变，新增可选顶层 codexUsage。由可信本机宿主在配置外独立签收两类记录，原子更新两个不同的绝对路径，本人 0600、非链接 UTF-8 JSON，文件上限各 8 MiB。仅合成示例，实际由宿主自动导出，不需要逐项手工登记。
```json
{"codexUsage":{"bindings":"/ABS/assignments.json","receipts":"/ABS/usage.json","roles":{"demo":{"manager":"10000000-0000-4000-8000-000000000001"}}}}
```
roles 按已注册并接入原生组织的 team、角色（manager/ceo/liaison）给出当前受信 local threadId，小写规范 UUID。撤权应同步移除对应映射及归属，禁止继续独立发布同一号的旧包。bindings 文件示例
```json
{"bindings":[{"team":"demo","round":"round-1","id":"trial","op":"plan","actor":"manager","version":2,"at":"2026-01-01T00:01:00Z","hostId":"local","threadId":"10000000-0000-4000-8000-000000000001","turnId":"20000000-0000-4000-8000-000000000002","exclusive":true}]}
```
receipts 文件示例
```json
{"receipts":[{"team":"demo","round":"round-1","id":"trial","op":"plan","actor":"manager","version":2,"at":"2026-01-01T00:01:00Z","hostId":"local","threadId":"10000000-0000-4000-8000-000000000001","turnId":"20000000-0000-4000-8000-000000000002","exclusive":true,"status":"completed","startedAt":"2026-01-01T00:00:59Z","completedAt":"2026-01-01T00:01:05Z","usage":{"input_tokens":100,"cached_input_tokens":60,"output_tokens":20,"reasoning_output_tokens":10,"total_tokens":120}}]}
```
字段严格按示例，version 为原生 history 从 1 起的版本，at 为该行原始 ISO 时间（含时区），首九字段及 exclusive 一致，round 用 API 最终轮次。startedAt/completedAt 也是含时区 ISO，必须覆盖 at。usage 为本轮实际增量，五个非负安全整数，亦支持整套 camelCase：inputTokens、cachedInputTokens、outputTokens、reasoningOutputTokens、totalTokens。来源固定 Codex，始终 partial。重复与旧包按 sha256('codex-turn|'+threadId+'|'+turnId) 小写十六进制识别，不重复计费。不包含账号、密钥、消息或原始日志。看板不认证宿主或签发授权。

补充：与原 pack 重叠时，source 应统一为 Codex；旧包来源标签、归属或任意用量字段不符均按冲突处理。部分到达且没有重叠时不计缺失行。两个文件都移除后，仍在旧 pack 中的独立凭据继续按旧接口核算，因此撤权时须同步移除旧副本。禁止双写不同回执号。

## 校验和使用

- 配置中的 roles 是独立核定的当前角色绑定。一个线程只可对应一队一角色。两个文件每行必须同时给出相同的身份、原生动作、版本、时间和目标。只与通过来源和版本复核的原生记录关联，无法凭档案包内自造的 history 启用。若原生轮次在计划阶段才确定，宿主需按最终轮次刷新两端导出。
- 每个已核验的原生历史位置（团队、轮次、项目、版本）只能绑定一个专属轮次，且每个轮次只能属于一个动作。动作、角色和时间须与该位置一致。同一动作有多个有效绑定时，即使其中一份回执尚未到达，也排除全部竞争轮次及同号旧包并标记 conflict。独立步骤仍可计入下界，相同绑定与回执重放不增加用量。
- 每次刷新重读完整证据，不缓存旧归属。两个文件各自原子替换，不能保证跨文件同时更新。缺失或迟到的一方不提供费用。原生 decide 为 withdraw 或尚未 decide 时保留已经核对的消耗。Wiki 依据撤回或失效则对应原生项不再提供。停用时删除配置中的 codexUsage，并由来源管理者核对旧包及其独立授权。
- total 必须等于输入加输出。缓存是输入的子集，推理是输出的子集，均不另加。所有计数均不超过 9007199254740991，同项合计越界时整项不返回用量数值。相同轮次的重复证据只计一次，冲突号排除并标记 conflict，可保留其余确认的下界。未知不填零。专属回执只说明已核对部分，不证明整个项目用量完整。
- 两个文件的信任来自本机受控生产者和私有目录权限，文件模式无法防御同账户任意代码伪造。看板只核对证据间的一致性，不验证来源的数字签名。不同渠道必须共同遵守稳定编号，不能识别完全换号的重复费用。

从源码根执行隔离测试

```sh
env -i PATH=/usr/bin:/bin /usr/bin/python3 -IBS -m unittest discover -s python/tests -p 'test_rsi_board_usage.py' -v
```
