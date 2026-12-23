# P0.2 前台自查

默认未注册。只有 [P0.1 受控操作员](discovery_front.md) 在原生工具层独立确认用户授权、同版目标、双方身份与 Liaison 原生回复后，才能从仓库根调用。禁止让模型选择命令、配置、路径、输入和批准凭据。凭本机文件不能证明真实用户意图，具备同账号任意代码执行权限者不在隔离边界内。

```sh
PYTHONPATH=python/src python3 -B -m codex_team_context.research_front "$CONFIG" "$PACKAGE" "$METHOD" < "$REQUEST"
```

CONFIG 沿用当前已激活目标的私有配置。每次独立检查原生会话与轮次，更新 managerTurn、liaisonTurn、proof。PACKAGE 由 Manager 对照另行批准的一批本队类别事实制作，0600、绝对规范非链接路径。示例中的值全部是合成占位值，expires 为 Unix 秒，不能超过原许可。权限不明确时不得创建。组别、事件定义、截止点和独立计数规则必须事先核准，approval 指向已核实的这个包，不能把文本或路径藏入代号。按独立事件去重并保留反例。没有可比对照就报告未知。

```json
{"teamId":"legacy-team","goalId":"G","revision":1,"epoch":1,"approval":"confirm-1","expires":1800000000,"study":"X1","rows":[{"ref":"r1","group":"A","value":1},{"ref":"r2","group":"B","value":0},{"ref":"r3","group":"B","value":null}]}
```

只允 1–128 行，ref 唯一，1–64 个 ASCII 字母数字、下划线、横线，首位字母数字。group 为 A 或 B。value 为整数 0、1 或 null。其他标识按 P0.1。任何多余字段、未知方法、错队、失权、停止、改包均拒绝，退出码 2。Manager 在公开样本结果之前取得 Liaison 的方案。输入必须是严格 JSON，四个 METHOD 如下。

1. freeze 固定问题、方向、适用范围、反面解释、失败条件、原本决定和门槛。五段非空文案各不超过 512 个字符。由 Manager 核实语义和同版批准。返回 attempt、planHash、inputHash、binding 等。每个权限代次最多四项，全队最多 64 项。
2. check 只传 `{"attempt":"原号"}`。B0 返回两组总数、已知分母、阴阳性引用、缺失以及已知率。B1 是固定门槛辅助，方向 A>B 或 B>A，minKnown 每组 1–128，minGapBps 1–10000。以指定前组率减后组率，未知分别作最不利和最有利分配；下界达到门槛才 supports，上界仍不足才 against，分母不足或其余情况为 unknown。使用整数交叉乘积判定。counterexamples 为高组阴性及低组阳性，不能单凭单例否定总体差。usage 仅计本次确定性代码的行数、次数与计算耗时，不含人工、宿主和模型对话成本。真实 B2 固定为 not-run。
3. decide 由 Manager 核对原生答复并补入原号。verdict 为 accept、reject 或 unknown。reason 记录证据与替代解释，next 记录下次条件，refs 非空且只引用该批。程序核对结构和引用，不能证明语义正确。结果不代替业务决定。
4. read 只传 `{}`。需要相同授权和原包。持久记录在团队私有 control.json 同级 research-v1.json。使用同队短锁与原子替换，不改控制文件或推进业务游标。同一研究的重复请求读回原结果，冲突拒绝。授权切换后旧包失效，不自动续办。

freeze 示例

```json
{"template":"binary-rate-v1","question":"A 组事件率是否足够高","hypothesis":"A 比 B 至少高 10 个百分点","alternative":"样本来源不同","falsifier":"缺失全按有利方向分配仍低于门槛","baseline":"保留全部验收项","direction":"A>B","minKnown":2,"minGapBps":1000}
```

decide 示例

```json
{"attempt":"替换为原号","verdict":"unknown","reason":"A 组分母不足，无法排除样本来源差异","next":"有新的独立样本时再核对","refs":["r1"]}
```

## 独立验证

```sh
PYTHONPATH=python/src python3 -B examples/research_lab.py
PYTHONPATH=python/src python3 -B -m unittest -v python/tests/test_research.py python/tests/test_research_lab.py
```

[隔离实验](research_lab.py) 只能自己创建临时 SQLite，固定单队、角色、输入与本地模板。输出按原样保留冻结样本和合成判断。B2 不读前两项的判断，用分数法和逐一删例查敏感性。用量为计算步数，每次至多 8 步，窗口总额 16 步，最多 4 个作业号，单绑定并发 1。接收、结束、费用分别核实。用量或投递状态未知即保留，不超时换号重发。临时数据库随实验结束清理。人工模拟时钟、池和回执只演示本地状态机。没有真实研究身份、强制 OS 隔离、旧池兼容认证、真实发送或计费能力，故真实供给与派发始终不可用。实际前台结果不得归因于 B2。

### 隔离实验室的无产物核对

仅限本机合成实验。固定接收端在写入意图时同时登记接收门。执行器必须先在同一 SQLite 写事务中把 ready 切到 running 并递增启动数，方可进入计算。超时只标未知，不证明未执行。以下两步由实验宿主调用，不提供给模型和前台。

```python
from research_lab import Lab
l = Lab()
try:
    l.supply(1)
    l.register(2)
    a = l.reserve("lost")
    l.intent("lost", a)
    l.now = 31
    l.expire("lost", a)
    assert l.terminal("lost", a, None) == "usage-unknown"
    proof = l.host_fence("lost", a)
    assert not l.status()["jobs"]["lost"]["released"]
    assert l.settle_fenced("lost", a, proof) == "no-valid-result"
    assert l.settle_fenced("lost", a, proof) == "duplicate"
finally:
    l.close()
```

host_fence 必须在接收端找到同一意图、绑定、尝试、零启动且确无产物，原子封住迟到启动。settle_fenced 重读接收表和作业摘要、检查产物表与回执，确认唯一执行入口已关闭，才能按零次计算核销。接收记录丢失、已开始但终态不明或证明矛盾时仍待核。明确执行异常另有终止记录，按核实的实际用量处理。用量冲突后 usageAudit 保留原值与后报值，本版没有独立更正能力，只冻结不自动放行。已结清旧作业的矛盾回执只在旧作业留痕，不能触碰新预留。

独立性限于受控本地接收记录和必经启动门，不提供外部进程认证、远程未执行证明、实际计费能力或防同账号篡改。
