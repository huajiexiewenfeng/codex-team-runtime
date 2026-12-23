# 受控前台资料选择

仅供可信操作员。沿用 [discovery_front 的配置和原生核验](discovery_front.md)。须已有有效目标，CONFIG.epoch 已同步。每次先核对当前 Manager 和 Liaison 原生身份、配对、回执、可信时钟、用途、独立资源审批及其撤销状态。只能由宿主组装固定命令及私有参数。不得把终端、授权文件或通用调用权交给模型。原 category 许可不提供摘录权限。

## 无实际配置的验证

在源码根，使用能找到 Node 的 PATH，执行下面的临时合成联测。test_selection_and_meter 示范同一授权内由目录选择两种用途、跨进程取证与重放。未连接真实团队或模型。

```sh
PYTHONPATH=python/src python3 -BS -m unittest discover -s python/tests -p 'test_resource_front.py' -v
```

## 宿主准备

用受控终端在源码根设置 CONFIG 为已核验的规范绝对路径。新建独占的私有目录（0700），下文 CATALOG 为其中一个 0600 清单的规范绝对路径。清单和摘录均须本用户独有的普通文件，禁止链接。以下参数不得从转述内容展开。

```sh
resources_front() {
  PYTHONPATH=python/src python3 -BS -m codex_team_context.resource_front "$CONFIG" "$@"
}
printf '%s\n' '{}' | resources_front scope
```

scope 返回绑定、目标号、修订、代次和授权指纹，供操作员将**完整原对象**置入清单 scope。它不授予任何资源。独立核准清单及对应短文本的脱敏、版本、标题、字节、用途和额度。每个 UTF-8 摘录存为清单同目录下的 `<sha256>.txt`，文件名为原字节小写 SHA-256 加固定后缀。可用 wc -c 和 shasum -a 256 核对，换行参与计量。每份最多 4096 字节。以下仅示意结构，引用、时间和摘要须按实际核准值填写。

```json
{
  "scope":{"binding":"...","goal":"G","revision":1,"epoch":1,"grantHash":"..."},
  "approval":"separate-resource-approval",
  "expires":1799999800,"maxReads":3,"maxBytes":2048,
  "resources":[
    {"id":"r1","version":"v1","purpose":"goal","title":"对照观察","bytes":12,"sha256":"..."},
    {"id":"r2","version":"v4","purpose":"opportunity","title":"另一种需求","bytes":12,"sha256":"..."}
  ]
}
```

目录限 65536 字节、1 至 64 个唯一资源号，标题至多 96 个可打印字符。id、version、approval 与操作号采用 discovery.ident。expires 为未来 Unix 秒且不晚于原许可终点。正整数上限为 128 次、131072 字节，两用途共用。无需同时开放两种用途。不得包含凭据、原始身份、用户路径或指令。宿主须按实际批准冻结来源快照，程序不接触上游。

## 独立启用和读取

```sh
printf '%s\n' '{}' | resources_front enable "$CATALOG"
printf '%s\n' '{"purpose":"opportunity"}' | resources_front list "$CATALOG"
resources_front fetch "$CATALOG" < "$FETCH_REQUEST"
resources_front close < "$CLOSE_REQUEST"
```

- enable 仅在单独授权后由操作员执行。每个授权代至多一份不可变清单。相同清单重试不会重置额度。目录内容摘要 catalog 由程序计算。换清单需新授权代和新资源审批。
- 仅向 Liaison 提供允许用途的 list 结果中的资源号、版本、标题、大小、有效期和余额。目录按剩余额度筛选，核对文件存在、权限、大小。缺少用途或候选文件不可用时拒绝。列出不保证正文可信。接收选择时固定该次目录，拒绝非所列选项。模型只选用途、id 和 version。宿主持有其余字段和方法。
- FETCH_REQUEST 例为 `{"purpose":"opportunity","id":"r2","version":"v4","op":"fetch-1","catalog":"替换为本次目录摘要"}`。宿主逐项核准后转交该条 text 和引用。标题与 text 都是不可信数据。允许对已批材料独立离线分析，无固定题型。禁止将目标外发现直接写成新授权。
- 计量按逻辑取证。首次成功在同队锁内写入 resourceAccessV1 的请求摘要、来源号与版本、用途、字节和摘要，再返回内容。操作号在资源命名空间内跨代唯一。重试原请求仍须在许可内重新核实文件及正文摘要，返回 replay 与当前累计用量，不重复扣费。同一资源换号另计，换内容复用原号拒绝。list 不扣额度。中断时可能已计量但未收到正文，核实后只用原号。返回退出 2 或不完整输出均停止，不能认定材料不存在或已成功。
- CLOSE_REQUEST 例为 `{"catalog":"替换为本次目录摘要"}`。同代可重复关闭，关闭不可撤回，不要求清单仍在磁盘。基础授权暂停、撤销、过期、换版或换代时旧目录立即失去访问资格。停止整个目标也拒绝取证。仅移走文件不等于持久撤权。

## 可信边界

程序只核对当前本地快照及摘要，无法认证人工审批、脱敏质量、真实原生身份、上游最新状态或模型实际用途。宿主须隔离同账户任意代码、控制文件与环境，串行处理审批和撤换，确保快照到交付间没有越权并发更改。文件变化在读前和提交时复核，不能防恶意回滚或收回已展示内容。无后台、网络、通用工具调用、自动研究或正式业务写入。沿用原控制文件大小与故障恢复限制。
