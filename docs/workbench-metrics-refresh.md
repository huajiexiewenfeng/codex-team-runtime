# 工作台本机增量日报

由本机维护者提供显式配置，浏览器仍只有原来的只读接口，不接收路径或写权限。程序不调用 LLM、Worker 或 MCP。

配置示例（所有路径须绝对路径）：

```json
{
  "schemaVersion": 1,
  "authorizationRef": "用户确认的本机工作台指标授权",
  "hostId": "local",
  "manifestPath": "C:/isolated/workbench.json",
  "registryPath": "C:/approved/registry.json",
  "indexPath": "C:/approved/state_5.sqlite",
  "sessionRoots": ["C:/approved/sessions"],
  "observationRoot": "C:/approved/observations/selected-root",
  "cacheRoot": "C:/isolated/metrics-cache",
  "from": "2026-09-06T16:00:00.000Z",
  "expiresAt": "2027-01-01T00:00:00.000Z"
}
```

旧工作台 manifest 可选添加 metricsRefreshConfigPath，指向上述配置，关联的 manifestPath 必须相同。原 Open-TeamWorkbench.ps1 不需新增参数即可启用；没有配置时仍只读。也可显式运行：

```powershell
node src/workbench-metrics-refresh.mjs --config C:/isolated/refresh.json --team team-id --as-of 2026-12-11T08:00:00.000Z
node src/cli.mjs workbench-serve C:/isolated/workbench.json --metrics-refresh-config C:/isolated/refresh.json
```

manifest 是团队白名单。隔离回填时复制 manifest，把 metricsReportPath 指向隔离目录，可复制旧日报作为基线；statePath 须仍对应 registry 中精确路径。状态、registry、SQLite、会话和观测只读，仅写 cacheRoot/teamId/refresh.json 与已配置的日报。

省略 --team 刷新白名单全部团队；省略 --as-of 使用当前 UTC。沿用 Asia/Shanghai 日历，最长 366 天。asOf 不早于台账更新时间、缓存或旧日报截止。后台按数据请求触发，合并重叠刷新并至少间隔一分钟，首屏不等待采集；复用既有导出队列。首次回填可能较长。

程序发现当前名册、registry 和历史轮次中的精确 host/thread，包含已退出成员，只采集配置 hostId。新来源下界取同 binding 的准入事件与精确派工更早的有效时间，受 from 限制；无历史证明从首次核验起算。同一来源后续不向前扩大。旧日报历史及 Unknown 作为固定基线保留，仅增补原 asOf 之后的数据。要完全重算日志历史，使用新的空隔离输出和 cacheRoot，不提供旧日报基线。

JSONL 使用 256 KiB 分块、允许字段投影和既有累计去重，超长正文不进缓存。持久化完整行偏移、身份与累计 checkpoint；尾半行下次重试，换文件或边界变化替换来源聚合。SQLite 原路径缺失时尝试同路径追加 .zst 并复核身份；两者同时存在仅选原路径。Node 须支持内置 zstd。压缩源首次或变化时流式重建，未变化复用缓存，不支持压缩帧内随机续读。

MCP 按 registryId + teamId 与时间窗筛选，日期动态发现。不可变事件按 eventId 去重，冲突拒绝发布；旧日目录未变不再读取全部历史。已发现的截止后事件保留下一轮。

输出仍为旧工作台可验证的 daily report.json，含 serverMcp。覆盖信息沿用 daily.limitations；扫描完成不证明所有活动完整。未知不算零。失败保留最近成功日报，尾半行及计数缺口标部分覆盖。每队指标实际截止与顶栏工作台快照分开，超过一天标逾期。输出与缓存限 16 MiB，超过上限拒绝发布。

旧覆盖证明：可在配置中设置 legacyCoveragePaths（teamId 到绝对 coverage.json 路径的映射），或将旧 coverage.json 放在 metricsReportPath 相邻目录。必须与固定基线的 teamId/asOf 相同，来源须有正数 records，memberId + threadId 精确匹配本机在册绑定。仅这些来源允许从 baselineAsOf + 1 ms 继续；即使没有轮次、派工或准入事件，也不会退回首次核验时间。已有错误 from 会使该源单独重建，身份与角色仍沿用原规则，可能为 Unknown。
