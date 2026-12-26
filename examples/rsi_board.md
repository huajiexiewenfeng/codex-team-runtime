# 本机 RSI 只读看板

从可信源码根运行，使用系统 Python 3.9 以上。需同时具备 scripts 下两个 rsi_board 模块、源码中的 personal_improve.py 和 personal_wiki.py、web/rsi 下 index.html、style.css 和 app.js。服务不加载运行环境的业务模块。

```sh
/usr/bin/python3 -IBS scripts/rsi_board.py --config "$CONFIG"
```

CONFIG 是已由操作人准备的本人 0600 文件的规范绝对路径。浏览器直接打开打印的 127.0.0.1 地址，不用 localhost、反向代理或跨站嵌入。用 Ctrl+C 退出。仅提供 GET /、/style.css、/app.js、/api/rsi，不接受查询串，不记录请求。每次请求 API 都重新核对配置和数据。变更端口须重启。服务不加载登录项、不写库、不外发。启动前确保同机其他进程可信，回环接口没有用户认证，不能阻止同机进程直接访问。

## 配置模板

下列路径仅为占位符。必填 port（1024 至 65535）、registry、runtimeTeam。未启用的可选字段直接省略。配置、注册文件、事件、回执包使用本人 0600 普通 UTF-8 JSON 文件，无链接。采用同目录隐藏临时文件原子替换，专用目录建议 0700。单个普通 JSON 输入最多 8 MiB，Wiki 和改进原件还受原权限约束。

```json
{
  "port":18765,
  "registry":"/ABS/registry.json",
  "runtimeTeam":"example",
  "org":"/ABS/organization",
  "window":"/ABS/run",
  "roots":{"lab":"/ABS/lab-events"},
  "pack":"/ABS/packages",
  "overrides":{"demo":{"round":"round-1","title":"重测","sample":"十项","unit":"项","scope":"隔离试验"}}
}
```

registry 仅读取 teams 数组里的 id 和 name，不跟随注册的路径。org 指个人组织根，按只读共享锁核验 data/.improve 下记录的校验和、角色转换、来源当前修订及撤回状态。只接受 team 或 shared 的 research 页，不投影页面、提案正文和原始证据路径。记录损坏、过时或失权时不显示旧内容。轮次默认取计划 proof 路径首个安全段，缺失回退 id。overrides 按原生 id 可指定 round、title、unit、sample、scope、change、metric、reason 的公开摘要，不更改数值和决定。原生 id 预留，不要在包中重建同名项目。

window 指单日 run 目录。只核对 events/01 至 192 已有的扫描、结果、首角色核验及闭合元数据。first 为有首角色 verified 记录的次数，closed 需要结束状态和同号闭合确认。观测缺失或不可核时为 null，不由扫描数推断采纳。issues 是读取或核对时发现的问题数，不等于失败改进数。

## 去敏事件和回执

roots 按队指定独立目录，每个文件只能属于该队。pack 可指一个文件或共用目录。目录只读一层非隐藏 .json。每个文件按下例提供 items、receipts 中至少一个数组。只接受受信入口事先去敏、核实的结构化记录。禁止放会话、原始材料、路径、账号、密钥或指令。字段长度限制和敏感模式过滤无法取代人工核对。

```json
{
  "items":[{
    "team":"lab","round":"round-1","id":"item-1","title":"缩短等待",
    "at":"2026-01-01T01:00:00Z","change":"调整重试间隔","scope":"历史核验",
    "stage":"decide","decision":"keep","reason":"核验后保留",
    "metric":"等待","unit":"秒","before":4,"after":2,"sample":"十项","direction":"lower","guard":"pass",
    "metrics":[{"name":"等待","unit":"秒","before":4,"after":2,"direction":"lower","denominator":10}],
    "history":[{"op":"decide","actor":"manager","at":"2026-01-01T01:00:00Z","ref":"核验 v1","note":"保留"}]
  }],
  "receipts":[{
    "team":"lab","round":"round-1","id":"item-1","receiptId":"usage-1","source":"本地",
    "input":2400,"cached":1300,"output":700,"total":3100,"coverage":"partial"
  }]
}
```

每项必填 team、round、id、title、带时区的 ISO 时间 at。标识符为 1–128 个 ASCII 字母、数字、点、下划线或短横，首位仅字母数字。同队同轮同号只显示一次，互相矛盾的版本不展示。数值可为 null。方向 higher 或 lower。同一项附加指标使用 metrics，不另造迭代。只有 stage 为 decide、历史末条为 manager 的 decide 且有安全 ref 才显示决定，可选 keep、withdraw、stop、retry、expired 或 not_adopted。其余待定。仅有历史的包可用以“历史”开头的 scope 标记。

用量只取 receipts。用同一稳定匿名 receiptId 标识同一次用量，即使跨来源也不得换号。source 是安全短标签。total 可由 input 和 output 之和推导，cached 已含于 input，分量不知道就用 null。重复回执只计一次，跨项或数值冲突排除该号并标记 conflict。仅在整项完整且所有分量确知时给每行 complete，否则用 partial。部分数值只代表已知下界，缺失不是零。不会用日总量分摊，也不能识别错误分配的新号或验证导出者身份。

## 离线验证

```sh
env -i PATH=/usr/bin:/bin /usr/bin/python3 -IBS python/tests/test_rsi_board.py -v
```

测试只在临时目录写合成输入及静态替身，短时启动本机回环子进程并清理。实际授权、私密目录安全、同机进程可信与原件原子更新由部署者确认。多文件刷新不提供跨目录事务。

## 多个独立原生组织

保留原来的 org 与 runtimeTeam，可在同一配置增加可选字段

```json
{"orgs":{"lab":"/ABS/approved-lab-organization"}}
```

每项明确绑定一个已注册队与已获准的独立组织根。只用规范绝对路径。不会跟随注册记录中的路径去寻找组织。原 org 仍绑定 runtimeTeam，overrides 也只作用于该队。两队绑定同一目录，或同一队指向两个不同组织时，冲突方停止读取。目录缺失、占锁、来源撤销或记录损坏时核对相应队的 issues。只有注册且已配置的组织才会读取。应用不读取身份配置，映射的批准与正确归属由维护者核准。

各角色照常在各自组织的 bin/wiki 维护研究来源，通过 bin/improve 提案、立基线、提交测量、复看并由 Manager 决定。记录过程不需要启动看板。下一次 GET 自动投影当前有效记录，跨队同号分别保存，迟到决定随原件刷新，来源失效不再返回旧内容。未开始提案的组织检查私有目录与两个可执行入口的权限，不执行它们。专属 roots 空目录仍未接入，明确的空包 `{"items":[]}` 表示已有输入端暂无项目。仅历史记录保留 historical 标签，不因设置专属根而变为实时成果。公开标识不应包含 UUID、长摘要、凭据或路径。回执号仅在内部去重。

观察按事件目录名核对首角色签收的原始字节 SHA-256、事件号、推进值与核验轮次。闭合还要求两个不同轮次的签收均核验并同意推进、时间顺序一致、同事件 closed 回执及 finished 终态。证据矛盾时观察不可用。这些本机记录不提供独立身份认证，不能说明改进已获采纳。

复验请在源码根执行以下命令。测试在临时目录创建两个新组织，使用合成角色和真实本地命令，不向在用组织安装。

```sh
env -i PATH=/usr/bin:/bin /usr/bin/python3 -IBS -m unittest discover -s python/tests -p 'test_rsi_board*.py' -v
```

退出新增来源只需由维护者原子移除 orgs 对应条目，另行核对独立 pack 和 roots 的授权。回退程序时先停止看板、还原不含 orgs 的旧配置和匹配版本的看板文件，再重启。不要回滚组织、票据或来源记录。
