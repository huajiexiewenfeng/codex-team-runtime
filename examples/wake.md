# 单次事件适配

在项目根执行 `sh examples/wake_test.sh` 查看端到端示例。可指定 CODEX_TEAM_CONTEXT_PYTHON 和 NODE 的绝对路径。仅使用全新临时 linked 团队、真实 Node inspect 和合成会话，不调用原生宿主。

可信宿主持有 discovery_front 的私有配置和单独批准的一次许可。仅在确认当前目标 G1-P01 第 1 版、本地配对、额外后台许可、数据源和消息后实例化 `Wake(config, permit)`。许可字段见 test_wake.py 中的 spec。configHash 为 discovery.digest 对配置对象的摘要，messageHash 为锁定消息原始字节的 SHA-256。授权期内同一 epoch 仅一件。控制目录的 wake-v1.json 在原探索锁内独立保存，最多 32 件。无调度、默认入口或安装动作。

1. Manager 端调用 operator("arm")，原生核对空闲后用 operator("event", payload) 冻结数值记录，再核空闲后以 messageHash、idleTurn 申请 intent。仅首次成功返回 sendNow 为真才有一次发送机会。发送前再次核对 status 和许可。中断、锁冲突、超时、未知均停止，原号只读核对。return 只存命令结果。
2. 受控 Liaison CLI 仅开放 claim 和 submit。宿主向 consume 传入独立取得的活动轮次及冻结的 {event, attempt}，不接受调用方指定身份或轮次。先领取，再用返回的 runId 提交原记录投影和判断，或明确 skip。只允许原轮次原内容重读。默认待原生复核。
3. Manager 核验来源、配对、轮次、内容和摘要后调用 confirm。另有研究许可才可 project。按原研究前台冻结、检查、决定，最后 link(package)；已有同一研究对应的提案再 link(package, proposal=True)。不自动批准、派工或验收。

宿主必须防止调用方自行改写环境、文件和进程。CODEX_THREAD_ID 和文件摘要只做一致性检查。持久化与外部发送无法一起提交，发送意图一经写入便不重发，可能漏发。失权后不再开放材料，已交付的副本无法收回。
