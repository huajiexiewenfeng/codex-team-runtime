# 总工作台 JSON 契约

## 团队与成员

`GET /api/workbench/details?teamId=…&view=members` 使用同一 Bearer 和 manifest 团队校验。返回 `{asOf,teams:[team]}`，仅此投影带 `team.roster`。团队状态校验失败时 `available=false` 且 `roster=null`。

- `roster.members` 是 `{name,role,life,thread,days}[]`。成员来自已校验的团队快照，`life` 为 `active`、`exited` 或 `unknown`。
- `roster.models` 是 `{name,days}[]`。模型名支持普通标识和单层 `provider/model`，缺失或不符合展示规则的名称合并为“未知模型”。模型和成员分别汇总同一批记录，不重复相加。
- `roster.days` 为团队合计，`roster.unassigned` 为其中无法可靠归属成员的部分。所有 `days` 和 `unassigned` 均按日期升序，行格式为 `[YYYY-MM-DD,total,net,cachedInput,nonCachedInput,output,records]`。无记录不补行，未知值为 `null`，已知零值保留为 `0`。
- `roster.partial` 标记已知缺口。该视图的日报元数据同时保存在 `team.sources.roster` 和 `team.sources.metrics`，合并视图后使用 `team.sources.roster.status` 读取日报状态。日报缺失或不可信时保留名册，所有用量数组为空。
- `roster.registryName` 为快照中的团队名称，工作台展示名仍为 `team.name`。`roster.asOf`、`from`、`to`、`timeZone` 来自日报，无日报时均为 `null`。
- 成员 `thread` 仅在团队和事件均来自 `manual` 或 `host-observation`、绑定状态为 `bound`、主机为 `local` 且 ID 为受支持的规范 UUID 时提供，其他情况为 `null`。聊天入口是否可用不改变历史用量归属。未退出且绑定尚未确定的成员标为 `unknown`。
- 日报不含逐条会话绑定。仅当成员 ID、角色与历史轮次中的唯一主机和会话绑定一致时才归入其名下。未匹配、已换绑或存在歧义的用量只保留在团队总量、未归属和模型统计内。已退出成员仍保留匹配的历史用量。该视图不触发日志刷新，`team.metrics` 为 `null`。

## 通用接口

静态 GET /、/team-workbench-client.mjs、/team-workbench.css、/team-workbench-studio.mjs、/team-workbench-members.mjs、/team-workbench-members.css。
启动 url = origin + /#token=<hex>；请求 Authorization: Bearer <token>。GET /api/workbench 不接受 query。
GET /api/workbench/watchdog 支持 teamId 与 taskId；taskId 必须伴随 teamId，均不得为空。

/api/workbench: {asOf, teams:[{id,name,managerThreadId:null|string,updatedAt:null|string,available:boolean,tasks,metrics:null|object}]}
任务: {id,title,status,updatedAt,events:[{type,at}],blocker?:{needsUser:boolean,summary:string},timeline?:object}
metrics: {status:'ready',asOf,from,to,timeZone,sourceVersion,coverage:'unverified',days:[{date,records,totals:MetricSet,byRole:[{role,metrics:MetricSet}],mcp:null|{date,observedCalls,byRole,byReason,byOutcome}}],mcp:{source,coverage:'unverified',calls:[{at,role,tool,reason,result,durationMs:null|number,taskId:null|string}],unattributedCalls},taskAttribution:'explicit-only',taskTokens:null}
MetricSet: input,cachedInput,nonCachedInput,output,reasoningOutput,net,total 每项均为 {known:null|number,knownRecords,missingRecords}。
timeline: {status:'ready',coverage:'partial',association:'analyst-scoped',endToEndMs:null|number,observedToolUnionMs:null|number,stages:[{status,startAt,endAt,durationMs}],tools:Interval[],asyncSpans:Interval[],processSpans:Interval[],gaps:Interval[],missing:string[],stale:boolean}；读取失败为 {status:'unavailable'}。
Interval: {kind,startAt:null|string,endAt:null|string,durationMs:null|number,completionKnown:null|boolean,missingReason:null|string,tool:null|string,role:null|string}。
未配置 timeline 时不带该字段；无日报时 metrics=null。未知保持 null。工具区间、异步区间、进程区间和日志间隔不可相加。


## Manager 首页增量契约
team 新增 managerReport 与 rounds；已有 tasks 保留供默认隐藏的技术明细。
managerReport: {status:'ready'|'not_configured'|'missing'|'unavailable'|'stale_binding',updatedAt:null|string,stale:boolean,stateAdvanced:boolean,goals:Goal[]}。
Goal: {id,title,userRequest,status:'active'|'completed'|'paused'|'cancelled',updatedAt,current:string[],recentCompleted:string[],blockers:string[],decisions:string[],roundIds:string[],taskIds:string[],counts:null|Counts,stale:boolean,stateAdvanced:boolean,sourceVersion:number,stateVersion:number,contentFreshness:string,association:'explicit'}。
Counts: {approved,denominator,cancelled,total}，按 roundIds 和 taskIds 并集去重；denominator=total-cancelled；未关联时 counts=null，不推算完成率。
rounds: {open:Round[],recentClosed:Round[]}，closed 仅最近 5 条。
Round: {id,title,status,openedAt,closedAt,taskIds:string[],counts:Counts}。
没有有效 Manager 汇报时用 rounds 展示真实轮次，明确标注不是用户原话或目标映射。stale=true 仅表示绑定/关联已失效或来源版本倒退；台账已更新但目标仍有效时 stateAdvanced=true，文字待复核，关联计数仍由当前台账计算。
本地更新 CLI：node src/cli.mjs workbench-report <manifest.json> <request.json>；请求使用 team_id、actor_host_id、actor_thread_id、reason:'manual'、goal:{上述 Goal 人工字段，counts/stale/association/updatedAt 不接受输入}。manifest 每队新增 managerReportPath。按 goal.id upsert，保留其它目标。

每队 sources: {state:{status,asOf?},metrics:{status,asOf?,coverage?,freshness?},timeline:{status,configuredTasks?,coverage?},managerReport:{status,asOf?,stale?}}。status 区分 ready/not_configured/unavailable/unknown；state 不可读时辅助来源保持 unknown，不能当作零。日报 ready 仅表示可信绑定报告成功解析，freshness=historical、coverage=unverified，不代表实时或完整。MCP source 保留已验证 sourceKind（fixture/mcp-server 或 usage-record-observation）。

GET /api/workbench/identity: {schemaVersion:1,teamIds:string[]}。需要同一 Bearer，拒绝 query，不重读 state/report，teamIds 精确对应本次启动的已验证 manifest（最多100队）。用于启动器同源身份比对，不代表业务数据可用或覆盖完整。

重要语义修订：goal.stale 仅表示 Manager 绑定失效、显式关联失效或来源版本倒退；普通 Worker/业务事件使 sourceVersion 落后时，目标继续有效，stale=false、stateAdvanced=true、contentFreshness="state-advanced"。提供 sourceVersion/stateVersion；关联计数始终按当前台账实时计算。managerReport 同时提供 stateAdvanced。前端保留目标，给文字添加“台账已更新，Manager 汇报文字待复核”提示；不能因普通事件把目标放入历史区。contentFreshness 还可为 current/invalid-binding/invalid-association/future-version。
