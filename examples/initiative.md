# 在 Mac 离线试用主动建议

在可信的 `personal-mac` 仓库根目录执行。使用已有的 Python 3.10+ 和 PATH 上的 Node.js 22+。需保留仓库中的测试夹具。无需安装项目、登录或提供配置。

```sh
git branch --show-current
python3 --version
node --version
python3 -IBS examples/initiative_demo.py
```

确认分支和依赖后再执行最后一行。脚本在临时目录建立合成 Registry 与 Node 团队，模拟两种角色的身份和许可，退出时清理。它检查同一团队的以下过程。

1. 受信端用 `grant` 建立长期目标，重新创建入口后用 `recall` 读回第一版。
2. 出现类别事实，Liaison 可直接建议、继续观察或静默。示例提交一条目标外建议，Manager 明确答复试用，目标仍为原版。
3. 新增试读事实后，Manager 将反馈关联到原提案。Liaison 将证据不足记为未知，同号重读仍只有一条复看记录。没有新反馈时，主动建议收件箱返回 `quiet`。它独立于原发现游标。
4. 另给模拟批准后才执行 `revise`，读回第二版。旧建议在新许可下不可读。若断言失败，程序以非零状态退出。

## 实际接入前

[目标与许可](discovery_front.md)由可信宿主管理。宿主独立核验身份、配对、当前轮次、授权和材料来源，按角色构造 `Initiative(config, actor=..., turn=..., proof=...)`。禁止把配置、操作入口或角色交给不可信输入。示例中的模拟身份只用于测试，同一账号下的文件无法提供强制隔离。

- 两种角色可通过 `inbox`、`fact`、`reference` 和 `view` 核对本代事实和建议。Liaison 使用 `decide` 记录 quiet、observe 或 suggest；意外机会仅可建议。
- Manager 用 `reply` 明确答复。只有获准复看且答复为 trial，才可用 `feedback` 绑定答复后追加、尚未处理的事实。Liaison 用 `review` 记录结论和后续条件。无反馈不假定有效，效果未知先核原号，禁止换号重发。
- 已决定的二组统计研究继续走[研究提案流程](proposal.md)。两条路径都不会隐式授权、发送消息、派工、验收、部署或启动定时任务。正式业务仍由 Manager 独立决策和验收。
