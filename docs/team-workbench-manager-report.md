# Manager goals in the local Team Workbench

The web service stays read-only. An already-bound Manager can update only its configured standalone Manager report through the local CLI. This records presentation evidence, not business acceptance or user approval.

Use the verified installed runtime and manifest locators in the installation's local team-workbench/active.json. In the private manifest configure a distinct managerReportPath for each team; paths are relative to the manifest. All report outputs must be separate from every team's state, metrics, timeline index/archive, Registry and manifest sources. Existing non-report files are never overwritten. Registry v2 uses the manifest pythonExecutable or CODEX_TEAM_CONTEXT_PYTHON.

Run in the original bound Manager context, only for a material goal/stage change, blocker/clearance or acceptance completion:

~~~text
node <runtime-root>/src/cli.mjs workbench-report <manifest.json> <request.json>
~~~

Request example (replace the existing verified identity and explicit IDs):

~~~json
{
  "team_id":"demo-team",
  "actor_host_id":"fixture-host",
  "actor_thread_id":"fixture-manager",
  "reason":"manual",
  "goal":{
    "id":"offline-release",
    "title":"准备离线升级包",
    "userRequest":"把这次离线升级包准备好，给我可验收的结果",
    "status":"active",
    "current":["正在核对打包输入"],
    "recentCompleted":["已完成独立状态持久化验收"],
    "blockers":[],
    "decisions":[],
    "roundIds":["round-demo"],
    "taskIds":["T-1"]
  }
}
~~~

The command checks the current active ready Manager binding, exact team and existing round/task scope. Host-supplied CODEX_THREAD_ID and CODEX_HOST_ID must match the declared caller when present. Self-filled JSON fields are not authentication; never copy another team's identity or a Worker receipt. A missing or conflicting current identity holds the write. No extra role read, Worker dialogue, Worker step, Agent timer or polling is introduced.

Each request upserts one stable goal ID, preserving other goals. The standalone report has schemaVersion:1, a monotonically increasing version and UTC update time. Identical same-state goal updates return unchanged and do not rewrite. User request text is Manager-declared; do not invent or paraphrase it into a different goal. Status is active/completed/paused/cancelled; completion here is a Manager report, distinct from runtime-approved task evidence.

Only explicit roundIds/taskIds associate tasks. Counts deduplicate their union: approved, denominator (all associated tasks except cancelled), cancelled and total. No explicit association yields counts:null. The same task may appear under two explicitly overlapping goals, so per-goal counts are not additive across goals. Runtime-approved counts stay derived from current state; a Manager status cannot override them.

A saved sourceVersion behind the current ledger marks stateAdvanced=true (contentFreshness: state-advanced): the original business goal remains valid, its explicit task counts use the current ledger, and only Manager wording awaits review. Ordinary Worker events must not make the goal disappear. stale=true is reserved for invalid Manager binding, invalid explicit scope or a saved sourceVersion ahead of a rolled-back state. Worker-authored or foreign-team files are rejected. No valid report means the homepage shows explicitly labelled actual open rounds and the five most recently closed rounds; it does not infer user wording, goal mapping or a completion percentage. Unknown coverage remains unknown. HTTP redacts local paths/credentials and excludes caller metadata and source/log bodies.
