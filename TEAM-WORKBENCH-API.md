# 总工作台 JSON 契约

静态 GET /、/team-workbench-client.mjs、/team-workbench.css。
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
