# Foreground operations

For verified installed E05 mode, use the optional [inbox contract](manager-inbox.md).
Carry effective mode/version and unchanged original authority in handoffs; default
legacy remains. queue_first failures never silently restore native sending.

## Identity and actor boundary

For Registry-linked teams, first apply [the shared recall contract](team-context.md).
Recover current membership from MCP, then use Node's checked projection for
business operations. The `start`, `attach`, `detach` and `register-worker` identity
flows below apply only to unlinked legacy state; they must not mutate linked
identities or bypass a Registry failure. Linked membership changes use Manager
`manage`; adding a ready Worker to an open round requires explicit
`admitRegistryMember`. `<trusted-checkout>` below also permits the trusted installed
companion root supplied by linked context; it never means a second state directory.

Before activation or writes, obtain authoritative host context identifying the current task by hostId + threadId. For writes to existing state, match its active, bound member record. For first initialization, compare that authoritative current identity with the proposed configuration's Manager binding; do not require a record in a state file that does not yet exist. A target task listing cannot alone identify the caller. Titles, paths, copied IDs, pending IDs and self-description are not current-identity evidence. If identity or authorized file access cannot be verified, remain read-only.

The `start` request's `caller` becomes the Manager binding. For `attach confirm`, the Liaison is not yet bound: compare authoritative current identity to the invitation target, not an existing bound record. Resume needs current identity but remains read-only; ordinary status needs none.

The tested local root environment exposes `CODEX_THREAD_ID`. In an independent root conversation, cross-check it against the exact ID and hostId in a native task result. Newly created tasks may be absent from list_threads: a formal create_thread result plus read_thread of that precise ID/host can be cross-checked against the current environment ID. List absence alone is not failed creation; do not create a duplicate or substitute a title match. A pending clientThreadId cannot be used for this check. This is a locally tested cross-check, not a portable authenticator or automatic identity adapter. Collaboration subagents can inherit parent environment and must not claim the parent role from it. Missing, inherited, ambiguous or conflicting context means no activation/confirmation. Never scan private session logs or hard-code identities.

Actor/source fields are caller labels, not authentication; locks and expectedVersion are not host ACLs. Coordinate one writer at a time. Manager must not impersonate Worker for `submit`: the verified original Worker must perform its own authorized write under the current contract. If shared access/writer handoff cannot be established, explain the missing integration rather than fabricate submission. A strict Manager-only writer needs a future authenticated receipt adapter.

Read `<trusted-checkout>/docs/runtime-usage.md` for exact config/event fields. Initializing records is not creating real tasks, hooks or schedules. It requires explicit activation authorization, verified intended Manager identity, honest bindings (unresolved members remain unresolved) and a new state path whose parent exists. Fixture IDs cannot represent real tasks.

## Ownership and continuation

One assigned unit of work has one orchestration and final-acceptance owner. Recover that owner from the user-authorized workflow, exact host/task bindings, and its verified state reference before dispatch or acceptance actions. For an active Manager Session assignment, that owner is its bound Manager. For an existing PDC Dispatch, retain its logical Manager and manifest; do not start a competing Manager Session. Merely reading this skill, finding a state file, or seeing a Manager-like title establishes neither role nor ownership.

On a new turn or context recovery, use the agreed Skill and [team-context recall](team-context.md) before the next role-dependent action. `resume` remains a read-only legacy recovery path, not a fallback around a linked Registry error. Missing or conflicting bindings stop that action, not ordinary status reads. Do not initialize replacement state to make recovery succeed. "继续" preserves the established authorized workflow without another skill invocation. A completed round does not exit the long-lived role; explicit exit remains required. Reading updated files is a foreground reload, not a persistent hook or proof that other tasks have refreshed them.

Within Manager-owned work, PDC owns scoped project context, implementation-stage guidance, local verification, and knowledge sync. The Manager still owns team assignment, rework and acceptance; a Worker using PDC remains a Worker. Local PDC lifecycle records are evidence, not a second orchestration control plane. Keep project quality gates and the current role's limits intact.

New `task-dispatch` and `project-task-dispatch` workflows require explicit user selection of that named skill. Generic requests to delegate and recommendations from another router do not activate them. `task-dispatch` stays delivery-only; `project-task-dispatch` has its own control plane. Do not use either as an implicit team-creation adapter or start a competing timer. An explicit call while another owner is active must have a clear non-overlapping scope or an intentional handover decision before conflicting mutations. Independent delivery is not automatically enrolled in the team.

Cross-runtime ownership transfer is not implemented. If requested, first agree the exact scope and verify the disposition of in-flight work, bindings, and monitoring; preserve historical evidence and report unsupported migration. Do not force-close unfinished work, rewrite state, or silently reinterpret an existing delivery as managed work. This is a scoped workflow agreement, not a global skill-priority hierarchy, host permission boundary, shared owner registry, or cross-runtime lock.

### Direct requests to a Worker

Classify by the outcome and current assignment, independently of membership.
“继续” follows that work's owner and delivery route. If the reference is
ambiguous, resolve only what affects the next action.

- **Question or quick read-only check.** Answer the user directly within the
  permitted scope. Keep the original work intact. Flag material delay.
- **Same goal.** Keep the task ID and original Manager. For changes to settled
  decisions, dependencies, priority or acceptance, coordinate the delta and
  impact through the authorized task channel before affected work. Do not ask
  the user to relay it again. Continue independent authorized parts. Verify
  and submit formally to that Manager for independent acceptance.
- **Independent small request.** With explicit user authorization, current
  evidence of no reservation or conflicting work, and safe write and delivery
  boundaries, handle it directly. Check shared files, artifacts, dependencies,
  priority and existing edits. Keep its changes, checks and delivery separate.
  Verify within scope and deliver directly to the user. No team submission,
  Manager review, forwarding or automatic enrollment. Do not reuse a team
  disclosure grant, change standing duties or attach results to a prior task.
- **Busy or unknown.** Hold independent writes. Offer an isolated execution
  path where appropriate. No automatic transfer or queue entry. If the user
  needs this Worker, explain the current hold and when it can start. For an
  urgent switch preserve progress and evidence first. Coordinate real conflicts
  within authority. A message or checkpoint cannot pause, release or resume a
  task. Never claim an enqueue without its durable event.

Reuse current evidence. If the reservation is unclear, check the verified binding
and trusted state using the Skill's read-only status tool when authorized:

```text
node <skill-directory>/scripts/status.mjs --runtime-root <root> --state <statePath> --team <teamId> --worker <memberId> --host <hostId> --thread <threadId>
```

This covers all rounds. Executing, submitted, reviewing, rework and blocked work
reserve the Worker. Queued work is separate. Protect its FIFO order and check
for overlap or imminent start. Resolve holds, stale evidence or binding errors
before conflicting actions. Recheck after interruptions or changes. An empty
result proves neither host availability nor authorization. This read takes no
lock on the Worker. Do not poll or require a second user confirmation.

### Worker composition contract

For an unchanged valid grant, dispatch and reporting need no extra Skill approval
or formatting step. [Compact communication evidence](communication-evidence.md)
is an optional diagnostic for evidence conflicts or approval failures.

Use [project-aware dispatch](project-dispatch.md) for the business content.
There is no fixed business template. Cover the applicable slots below for each
new or materially changed assignment. Reuse verified identity, authority and
state through current, accessible references. Preserve all required protocol
fields and checks. Recheck dynamic facts at admission.
Preserve the requested behavior in assignments and amendments. Never turn an
unspecified mechanism into a requirement. Leave routine choices to the Worker.
If a missing decision affects scope, safety or acceptance, flag it for the
decision owner before proceeding with that part.

```text
Orchestration: manager-session; Manager hostId/threadId; trusted state path;
  round/task/member references when already assigned; return destination.
Role and scope: Worker; outcome, owned files/modules, non-goals and acceptance criteria.
Handoff: owning Manager decides acceptance and returns gaps to the original Worker.
  Identify the decision needed for blockers. An upstream suggestion grants no access.
Admission: independent task or current-task amendment; current task ID;
  queue/start event and native status evidence for new work; no silent replacement.
Project route: repository identity, saved projectId/host, actual workspace;
  per-repository branch/HEAD/dirty boundary and owned write/read-only scope.
Project context: PDC/graph or source-driven evidence references; contract revision,
  prerequisite acceptance and integration checks; unknowns affecting this task.
Project workflow: applicable PDC stage or source-driven execution; preserve local gates.
Metrics (when an explicit managed policy is enabled): verified policy path and own
  task ID; docs/continuous-metrics.md; use stats-managed-step for actual commands
  or begin/end at actual known work boundaries; no guessed historical steps.
Configuration: requested and verified model/effort, or explicitly unverified effective settings.
Helpers: whether bounded delegation is authorized; direct-parent model ceiling;
  selected default/allowed effort; no new team Manager or nested dispatch control plane.
Delivery: artifacts and changed files, actual verification commands/results,
  risks, blockers and unmet acceptance items; submission is not approval.
  Absolute artifact/version and existing required log/report paths; explicit
  acceptance checks and any independent-test gates, rather than a generic full rerun.
Completion notification: agreed stage checkpoints and Manager approval gates;
  save evidence, proactively notify exact Manager hostId/threadId before ending;
  formal submit/notice or explicitly non-submit stage; actual send outcome;
  completion-notification.md reference and any stricter authorized retry limit.
Report authorization: existing native user authorization source and assignment scope;
  exact local Manager hostId/threadId and native target verification reference;
  permitted completion/blocker diagnostics, verification results and local evidence
  paths; no credentials, unrelated private material or bulk source/log disclosure.
```

Pass the trusted skill/operations path for applicable naming, model and ownership rules, or the relevant verified excerpt if the child cannot access it. Do not rely on absent parent-chat context. These slots are handoff text, not new runtime JSON fields or proof of identity. The Worker may read team state and perform its own explicitly authorized submission under the existing actor contract; it must not assign, approve, or impersonate the Manager. Its PDC finish/review evidence returns through the agreed delivery channel for Manager review.

Carry forward valid existing authorization rather than asking again for each report.
A missing new template slot does not invalidate a verifiable existing grant. Recover
its source; assess again only when recipient, scope or permitted data changes, the
grant is revoked, or evidence conflicts/is missing. These references are evidence,
not host-authenticated grants. Follow completion-notification.md before disclosure.

For existing Workers, preserve identity, state and model/effort. Send a scoped contract update only when coordination is authorized; do not recreate, rename or reconfigure them merely to refresh instructions. A refreshed Manager does not prove its Workers have loaded the update.

## Existing commands (identity writes: unlinked legacy only)

For explicit Manager activation, follow [activation routing](activation.md).
Default setup reuses the current Manager and creates/reuses one independent
Liaison and one Worker, subject to native creation permissions. On a genuinely
new team, `start` accepts optional `managerMemberId` / `liaisonMemberId`; choose
globally unique IDs before the first write. The documented fresh composition is
start, actual two-sided attach and Worker registration, adoption of that same
state, then each member's own read and Manager readiness confirmation. Do not
bootstrap the same Registry team first. These commands do not create windows.

```text
node <trusted-checkout>/src/cli.mjs init <config.json> <new-state.json> [UTC-ISO-time]
node <trusted-checkout>/src/cli.mjs start <request.json> <new-state.json> [UTC-ISO-time]
node <trusted-checkout>/src/cli.mjs attach <state.json> <request.json> <expectedVersion>
node <trusted-checkout>/src/cli.mjs detach <state.json> <request.json> <expectedVersion>
node <trusted-checkout>/src/cli.mjs register-worker <state.json> <request.json> <expectedVersion>
node <trusted-checkout>/src/cli.mjs resume <state.json> <caller.json> [UTC-ISO-time] [roundId]
node <trusted-checkout>/src/cli.mjs apply <state.json> <event.json> <expectedVersion>
node <trusted-checkout>/src/cli.mjs render <state.json> <new-output-directory> [UTC-ISO-time] [roundId]
```

Quote paths for the current shell. Create event/config files only in authorized locations. Read current version before apply; reconcile conflicts instead of blind replay. Preserve truthful provenance and canonical UTC times. Never auto-break a possibly active lock.

Independent tasks can have different writable roots. Keep request/caller JSON and Worker artifacts in that task's own writable output directory, using the available file-editing mechanism (apply_patch in this host). Pass their absolute paths to the CLI and request normal approval if the shared state write needs it. A shared-directory denial does not authorize changing ACLs, switching to shell file-writing tricks, relocating the authoritative state, or asking Manager to impersonate another role. If the actual state write is not authorized, report that blocker. Readers may inspect a Worker artifact in its original authorized location; shared state does not require every artifact to be copied beside it.

Approval may take time: recheck the current version and invitation expiry before an approved write. After an uncertain command result, inspect whether its unique event ID was recorded before deciding what to do next; do not replay blindly. After success, verify the expected actor and version in the original state.

Manager events include openRound, enqueue, startTask, cancelQueued, assign, review, rework, approve, block, unblock, observe, closeRound, reports, bindMember and exitMember. Only the original Worker can submit. Review actual artifact/version and independent evidence before approval. `reports` changes intent only; `reportReceipt` is offline simulation, never actual scheduler confirmation.

`start` creates Manager plus unbound Liaison records in a new local state, refusing any overwrite including exact replay. It does not create tasks. `attach` has two phases: Manager records an invite with target identity, unique ID and expiry; target Liaison confirms from its own context using invite ID and issued version plus the current expected state version. No automatic forwarding or confirmation on its behalf. Wrong, expired, superseded, repeated or conflicting requests fail without writes. Pairing is forbidden during open rounds. See runtime-usage for full JSON examples.

Before opening a session round, use `register-worker` to record an already identified Worker under Manager authorization. It neither creates nor sends a message to that task. Registration requires no open rounds, a unique member ID and distinct bound host/thread. Session openRound rejects absence of an active bound Worker. Existing round member snapshots remain frozen; do not register members by editing JSON.

`resume` returns active role, open rounds, snapshot and next actions without writes, messaging, timers or hooks. Liaison requires prior confirmed pairing; old unconfirmed Liaison records can still use status but cannot role-resume. Exited members cannot resume or reactivate. Session-aware Manager/Liaison bindings cannot use bindMember to bypass consent. exitMember rejects participants of open rounds: do not force-close unfinished work to bypass this. Respect a request to cease further Manager actions while reporting any unresolved persistent state.

## Native supervision contract

### Correcting a confirmed Liaison pairing (unlinked legacy only)

Follow the `detach` request schema in runtime-usage.md. Verify the current active Manager identity, no open rounds, reports disabled, and the exact confirmed invitation ID/version. Reconcile and stop any old host automation before detaching; local reports=false is not proof of a stopped scheduler. If its status is unresolved, stop at that boundary. This command does not read/migrate reporting ledgers or operate the host.

Use `detach` with the current expectedVersion. It archives the full old invitation/confirmation in the detach audit event and clears the current binding; historical rounds stay unchanged. Then the Manager issues a new unique invite to the user-chosen exact target, and that target confirms from its own context. Old confirmations and old role resume fail. Do not overwrite state, use bindMember, or call exitMember to bypass this sequence. Exited roles are not revived. Keep old reporting ledgers as evidence; automatic ownership migration and importing an existing timer are unsupported. Do not create a new ledger to bypass unresolved operations.

Re-pairing the same host/thread does not increment the reporting ledger's fixed bindingEpoch: that old ledger may still pass identity matching. Old-ledger reuse after re-pairing is unsupported, even for the same identity; do not claim permanent ledger revocation or scheduler migration.

### Delegation and model policy

Use long-lived independent tasks for Manager, Liaison and formal Workers. While acting as Manager, do not create or direct temporary collaboration subagents (`spawn_agent`, helper follow-ups or equivalent), including for investigation, testing and review. Delegated work goes to a registered formal Worker through existing admission and delivery flows. A temporary helper is not a formal Worker, even if named Worker. Liaison must not create or direct temporary subagents either.

Manager owns scope, coordination and independent acceptance; it must not directly implement business code, including small configuration fixes. It may inspect code read-only, maintain authorized coordination records and run authorized acceptance checks. Before turning a new business request into implementation, recover role/team context and select a formal Worker. If that Worker is busy, queue the work or select/create another authorized formal Worker; urgency, simplicity and missing registration do not authorize self-implementation or a helper bypass. Generic "develop" or "continue" preserves this role. Any explicit user-requested departure requires a clear scoped workflow change, not an inferred exception.

Only Workers may use authorized temporary helpers for bounded implementation, investigation, test analysis or review within their own assignment and host limits. Worker retains combined delivery and reporting responsibility. Assign non-overlapping file ownership, require evidence, and review results; avoid duplicated work or recursive delegation without concrete benefit. Helpers use short responsibility names, do not inherit the Worker's role identity, and are not automatically registered or renamed as team members.

Defaults and the explicit scheduling order live only in `../config/model-policy.json`; follow [model configuration and queries](model-configuration.md) before authorized creation. Use `model-policy.mjs resolve worker` or `resolve liaison` for new formal members, including the minimum-team Worker; use `resolve subagent --parent-model <verified-direct-parent-model>` for a temporary helper. Manager remains user-selected. Settings describe requested configuration, not a verified running model.

The configured model order is a user-defined scheduling ceiling, not a claim that every task has this quality ranking. The ceiling applies to temporary subagents relative to their **direct spawning parent**, at every nesting level. If the default is above that parent, the resolver selects the parent model and reports `ceilingAdjusted: true`, preserving effort. Do not promote a child above its parent through a helper chain. Models not in this policy need an explicit user mapping; do not guess their rank from names.

The spawning parent may autonomously choose a suitable configured lower model for bounded work within the ceiling. Keep reasoning effort at its configured default unless explicitly instructed otherwise; the model ceiling does not impose an effort ceiling. Preserve existing tasks' model/effort when reusing them; ask before changing their configuration. A reused temporary helper above the current parent's ceiling cannot receive new work under this policy without an explicit user exception or a supported compliant configuration change. User-specified settings take precedence over defaults; a requested higher-tier temporary helper requires an explicit exception to the ceiling, not an inferred upgrade.

Before spawning, obtain the actual parent model from authoritative host context/configuration and check the host's supported model/effort combinations. Set both values through the tool's supported fields, not only in the task prompt. For authorized Desktop task creation these are `model` and `thinking`; for collaboration spawning they are `model` and `reasoning_effort`. Some collaboration hosts disallow overrides with a full-history fork: use a supported limited/no-history fork and provide the necessary task brief and evidence. Fixed-model agent types must also satisfy the selected model/effort; do not choose one that silently replaces medium with another effort.

If the model cannot be set or the parent rank is unknown, do not silently substitute an older model, inherit, or claim the configured settings took effect. Inheritance is acceptable only when authoritative host behavior establishes that the inherited model/effort meet the selected configuration and ceiling; otherwise explain the limitation and seek a supported choice before that delegation. A tool accepting requested settings is not independent proof of the effective runtime model: retain the requested settings and any host confirmation, and mark effective settings unverified when the host exposes no confirmation. Do not retry creation merely to obtain model metadata.

These instructions neither change global Codex model configuration nor add model fields to business state. They do not authorize new user-visible tasks, bypass approvals, or lift host concurrency limits. The standalone query script validates configuration and computes default selection only; it does not intercept native creation calls, authenticate the parent model, or verify host support.

### Team task names

For a new [dynamic Worker](dynamic-pool.md), use its reserved team number
and stable short name, e.g. `动态Worker-01-一键升级`. Do not append a theme,
status or duplicate suffix. Existing titles and explicit user choices stay intact.
Use verified IDs for dispatch. Other roles follow the conventions below.

For authorized new user-visible team tasks, use `角色-项目简称-任务主题`, separated by single hyphens. Reuse the team's agreed project short name; if none exists, derive a concise recognizable name from the user-selected project, and keep it consistent within the team. Preserve a user's explicitly chosen title instead of overriding it.

| Role | Example title |
| --- | --- |
| Long-lived Manager | `Manager-一键升级` |
| Long-lived Liaison | `Liaison-一键升级` |
| Backend Worker | `后端开发-一键升级-fromVersion可选` |
| Frontend Worker | `前端开发-一键升级-升级进度展示` |
| Test Worker | `测试-一键升级-离线包回归` |
| Build/deployment Worker | `构建部署-一键升级-测试环境` |
| Review Worker | `代码审查-一键升级-版本校验` |

Manager/Liaison normally have no task theme. Execution tasks include a concise theme and a Chinese responsibility label matching their actual assignment; display labels do not add new runtime roles or permissions. Do not include changing statuses (进行中/已完成), timestamps or full IDs by default. If the intended title already exists among known team tasks, use the next unused suffix `-02`, `-03`, etc. This is a display convention, not a global uniqueness guarantee.

The initial minimum-team Worker may be created before any business assignment.
Use the stable title `开发-项目简称` in that case; no invented task theme or
changing idle status is required. Later assignments do not require renaming it.

Set the intended title in the authorized creation request (`create_thread.title` in this host). Treat that result as provisional: this host can display an optimistic title even when the creation-time save fails. A matching sidebar title or read result alone is not persistence evidence.

After each new task resolves to a verified exact hostId/threadId, explicitly call the native rename operation (`set_thread_title`) with the intended title, even if it already looks correct. This host's explicit rename requires persistence acknowledgement. Naming is complete only after that call succeeds and a subsequent native `read_thread` returns the intended title for the same formal task. Retain the acknowledgement with the original creation/activation evidence; do not add fields to runtime state. Pending client IDs must first resolve. Finalizing the requested name is part of authorized creation, not permission to rename unrelated tasks.

If renaming is unavailable, denied or uncertain, keep the original task and report naming as unconfirmed. For an explicit metadata-not-ready failure such as `rollout ... is empty`, retry the same rename at most once after setup is verified ready, or reconcile it on the next foreground continuation. Do not retry a denial or overwrite a later user-selected title. Never recreate a task, send a prompt to force metadata creation, edit app storage, or start a polling timer to repair naming. Pending naming does not change verified identity or block otherwise authorized work; do not claim the name was saved until the acknowledgement and read-back are confirmed.

Reuse existing tasks without renaming unless the user has approved bringing their titles into this convention. Never perform a silent bulk rename. Bindings, cursors, dispatch and acceptance always use exact hostId/threadId; a matching title is not identity evidence. Renaming neither changes stored member IDs/names nor authorizes editing historical snapshots or state JSON. This convention does not change host rules about when user-visible tasks may be created, and does not require spawning a separate task for a routine subagent.

### Busy Worker admission

Classify each incoming request before selecting a Worker or sending a follow-up:

For new independent work, first use [project-aware selection](project-dispatch.md)
to split project scope and choose a suitable Worker before enqueueing. A reserved
Worker does not force independent work onto its queue when a safe authorized
alternative exists. Existing queued/started tasks retain their recorded owner;
selection is not a reassignment or FIFO bypass mechanism.

- **Independent task:** a separately testable outcome, even in the same repository/files or with the same specialist. Persist it with `queue-task` in the Manager's existing trusted state. Do not send it to a busy Worker, including a message saying “finish T1 first, then do T2”. Queued work is not dispatched work; Worker must not start it merely because it appears in a snapshot.
- **Current-task amendment:** a correction or clarification of the same task's acceptance criteria, or scoped review/rework feedback. Use the original task ID and communicate the delta against the accessible version, retained limits, affected acceptance checks, impact and priority. Keep the original acceptance wording if a paraphrase could change its meaning. Leave unspecified triggers or constraints open. Supply any missing context. Preserve the immutable original brief and delivery record. For a scope-changing amendment, coordinate a checkpoint and acknowledgement before switching work; a narrowly scoped safety correction may need immediate delivery. Do not label an independent feature an amendment because context or files overlap. If classification materially changes scope and is unclear, retain current work and ask the user.
- **Explicit preemption request:** requires the user's deliberate priority change, saved checkpoint, Worker acknowledgement, and a supported pause/reassignment mechanism. This runtime does not implement general pause/reassignment for started work; keep the new work queued. Explicit withdrawal of already stopped initial execution has a separate narrow path under Stopped-task cancellation below; priority alone does not authorize it. Never fake approval, close a round, erase work or silently overwrite an assignment to free a Worker.

Select one route before writing. Keep the identity, occupancy, FIFO and
authorization checks below. For a new task on a verified fixed dispatch
installation, the [Manager entry](manager-supervision.md) handles brief storage,
enqueue and E04 preparation. Do not issue duplicate commands. For other
uniformly supported E04 operations use [E04 dispatch](dispatch-runtime.md).
Reconcile uncertainty through the original route without fallback.

Admission contract for independent work:

1. Recover verified Manager identity and all existing assignments across rounds. Any task in `executing`, `submitted`, `reviewing`, `rework` or `blocked` reserves that Worker until Manager approval. A native idle/completed result is not acceptance. Missing registration or unresolved historical ownership means no new dispatch, not permission to initialize a replacement state. Before enqueue, save the full approved task brief (scope, owned files, acceptance and constraints) in an authorized durable location and use the enqueue event's source.ref to reference it; a title or remembered chat alone is not a recoverable handoff. On resume, recover that brief from the enqueue audit reference and verify its authorized scope before starting; missing/changed material means hold for reconciliation.
2. Queue only; then read `dispatch-plan <state.json> <caller.json> <workerId>`. A `held` result means review/resolve the existing assignment without sending new work. `ready` identifies the oldest queued task but only certifies local readiness. `no-work` means no queued candidate. Never use raw native send to bypass a rejected admission event.
3. Before starting that FIFO head, use the [Manager-only readiness check](manager-supervision-reference.md#manager-only-pre-dispatch-readiness) for the exact native Worker. Its bounded snapshot can open a verified same-local-host notLoaded chat once and recheck once. Only ready permits this admission step; hold or unsupported keeps work queued. Confirm no untracked user-directed work. A stale idle result is not a promise that the task stays idle.
   An active [direct request](#direct-requests-to-a-worker) is untracked work.
   Hold conflicting dispatch even without a team reservation. Recheck before sending.
4. **Legacy attempts only.** With fresh state/version and confirmed native idle, use `start-task` to reserve the Worker under CAS. Before the initial native assignment send, follow [delivery recovery](delivery-recovery.md): verify exact non-delivery, persist a delivery claim, and recheck current state/native activity before at most one authorized message carrying the composition contract. If any check or send fails/is uncertain, retain the reservation and reconcile the original attempt; do not blindly resend, start another task or claim delivery. Local state and native send are not atomic; this Skill cannot intercept raw host APIs or messages the user sends directly.
5. On submission, perform independent review and approve/rework the existing task. After approval, the next queued task becomes eligible for a fresh admission pass during authorized Manager continuation. Approval does not automatically send work or start a timer. An in-flight legacy overlap remains visible and must be reconciled; new admissions stay blocked until outstanding tasks are accepted.

Read `<trusted-checkout>/docs/runtime-usage.md`, section “忙碌 Worker 与 Manager 侧队列”, for exact request JSON. Queue records preserve FIFO and queue-stage time across restarts; execution time begins only at start. Explicit queued cancellation is supported below; queue reordering and automatic dispatch are not implemented. Existing direct `assign` now rejects busy Workers and queue jumping as well. This is a local scheduling guard plus a foreground Skill contract, not a global host lock.

### Queued cancellation

Only after the user explicitly withdraws an exact unstarted task, the verified Manager may use `cancel-queued <state.json> <request.json> <expectedVersion>`; see runtime-usage.md “取消尚未启动的排队任务” for the request schema. Retain the user's withdrawal reference in source.ref and a meaningful reason in summary. Generic “continue”, urgency, queue length, an unavailable Worker or a desired round closure is not cancellation authority. Liaison may discuss the request but cannot write it into Manager state.

Re-read the exact task and current version; it must still be queued, with no actual dispatch or conflicting evidence. On success, verify cancelled status and the original cancelQueued audit event. Do not send a cancellation message to the Worker: this removes only undispatched work from the local active queue, preserving its record, other tasks and remaining FIFO order. Cancellation freezes queue time, is not acceptance, and does not start the next task or close the round. A separate closeRound may settle a round only after every task is approved or explicitly cancelled; describe an all-cancelled round as withdrawn, never delivered.

If start-task already won, even with an uncertain send, cancel-queued must fail. Preserve that reservation and reconcile; this command is not a rollback for dispatch failure and cannot cancel executing/submitted/reviewing/rework/blocked work. After version conflicts or uncertain writes, inspect the recorded event instead of blindly retrying. Cancelled records cannot be reopened or reused; a later renewed requirement needs fresh user authorization and a new task ID, not deletion of the cancellation history.

### Stopped-task cancellation

For explicit user withdrawal of an initial executing task, read
`<trusted-checkout>/docs/cancel-stopped.md` before `cancel-stopped`. Require exact
current Manager/Worker bindings, the original Worker's stop acknowledgement and
latest stop observation, independently checked fresh native idle and stopped
background execution/no in-flight messages, resolved delivered attempt and WIP
disposition. Preserve evidence references and use current expectedVersion under
the existing writer/Registry guards. These records are not host authentication.

This is the narrow exception to the started-task cancellation limitation in
busy admission and queued cancellation: only executing with zero submissions and
no prior blocked/review/rework stages. It is not stop/pause/preemption/reassignment.
Never mark approved to release a reservation, delete WIP, or mutate state JSON
directly. Cancellation preserves history, freezes time, and does not dispatch
queued work, close rounds, or change timers. Other reservations still block that
Worker. Install compatible readers before the first new cancellation event; old
runtimes cannot read `cancelStopped`. A maintenance task must not execute it for Manager.

### Supervision actions

Use available host tools only within user authorization:

1. Resolve exact project/task identities from authoritative results. Create user-visible tasks only when explicitly requested; routine subtasks follow host delegation rules. A pending clientThreadId is not a threadId; pending setup is not reason to duplicate creation.
2. Follow [Manager supervision](manager-supervision.md) for task reads, bounded native observations and diagnostic exceptions.
3. Return specific findings about the original task using send_message_to_thread within authorized supervision, applying busy Worker admission first. Native message delivery may affect the active turn; neither non-interruption nor an immediate interrupt is guaranteed. Native Worker completion only triggers a ledger check; formal submission requires a durable record and is not acceptance.
4. Record evidence with correct identity and timestamps. Separate latest observation from effective progress and native status from business approval. Do not force unsupported observations into misleading event fields.
5. User-requested opening may use native navigation after exact resolution; this neither enables standalone HTML buttons nor sends messages.

Apply [ownership and continuation](#ownership-and-continuation) before choosing a dispatch workflow, and include the [Worker composition contract](#worker-composition-contract) in authorized assignments.

### Executable supervision plan

After verifying the current independent Manager identity, run:

```text
node <trusted-checkout>/src/cli.mjs supervision-plan <state.json> <caller.json> [cursors.json] [--wait-batch=N] [--notifications]
```

This prints durable `taskChecks`, `pendingSubmissions.notices` and native `wait_threads` request batches; it does not call host tools. On each authorized foreground supervision pass, inspect the local review queue even if no Worker message arrived. For submitted work follow the [Manager receipt entry](manager-supervision.md#manager-only-named-operations-local-trial) with the current notice. Resume existing reviews and inspect recorded blockers. For execution or rework compare progress with permitted native observations under [Manager supervision](manager-supervision.md). No new submission or approval is inferred from a terminal Worker response.

`recoverySummary` counts valid pendingReview/reviewing/blocked work and separately
counts identityBlocked tasks. A task with `nextAction: reconcile-identity` has no
native target or actionable notice; `pendingSubmissions.blockedTaskIds` makes
excluded submissions explicit. Other valid tasks remain inspectable. Invalid team
authority, state or Registry projection still rejects the whole plan. Receipt and
mutation commands retain their existing strict validation.
Retained cursors for a task's isolated historical identity appear in
`ignoredCursors` and are not queried or transferred to its replacement. Unrelated,
duplicate and malformed cursors still reject the plan.

Recheck the state version before using the plan, resolve each target against native task results, and never send fixture targets to the real host. The Manager executes a batch only at its existing authorized checkpoint, through one `functions.exec` using the [fixed wait template](../scripts/functions-exec-wait-template.js). This makes one bounded native `wait_threads` call and filters its output before returning it to the model. Do not call the native tool directly for supervision.

In that same plan call, `--wait-batch=N` (1-based) includes `waitSource.source` with the selected batch already filled in. Paste the decoded source unchanged, including the first line. Without prefilled source, reuse the exact plan batch as the template's request value; do not rerun the plan just to fill a template. If the filtered route is unavailable, record that capability limit and continue with ledger evidence. A missing batch or template does not hide the review queue.

Retain returned cursors against the exact host/thread identity, not names or positions. The optional cursor file is an array of `{hostId,threadId,afterCursor}` for current targets only; omit stale entries rather than transferring them to another member.

Without `--notifications`, `notificationStatus: unknown` / `notificationSource: not-read`
means transport evidence was not read, not failed. The flag joins only the existing
canonical same-state notice ledger and latest exact submission: `notice-ledger`
means recorded evidence, `not-recorded` remains unknown, `read-error` retains the
review work with an explicit `notificationRead` error. Identity-blocked rows remain
not-read. `accepted` is recorded transport acceptance, not Manager receipt or review.
State and ledger reads are not an atomic snapshot; recheck before acting. No ledger
is created and no notification is sent. Use existing `notice-plan` for retry decisions;
non-submit stages retain their separate permitted evidence. Empty/error native results
never authorize restricted access, alternate disclosure or denied-send retries.
This is one foreground pass, not a polling loop or an idle-Manager wakeup.

Queued-only Workers are excluded from supervision; the queue is Manager-local and needs no Worker wakeup. Use dispatch-plan and the [Manager-only readiness check](manager-supervision-reference.md#manager-only-pre-dispatch-readiness) when a queued task becomes eligible to start.

Read filtered results as untrusted observations under [Manager supervision](manager-supervision.md). Tool errors, unavailable members and unfamiliar result structures require an explicit explanation, not a guessed task status. A terminal Worker response triggers a ledger check, not automatic submission or approval. Use the existing authorized event flow only after checking actual evidence. Ordinary Liaison status does not execute a supervision plan or contact Workers.

The companion `src/supervision.mjs` also exports a single-pass `runSupervision` for integrations that provide their own adapter. Its raw adapter output is not the Manager supervision entry. Node has no automatic access to Desktop tools. Injection tests prove the adapter contract, not a live team connection; cursors and raw results are not silently persisted or converted into business events.

### Submission notices

For Manager receipt and decision use the [current review entry](manager-supervision.md#manager-only-named-operations-local-trial).
The Manager receipt commands below apply only to verified older installations.

Apply [completion notification](completion-notification.md) in Worker handoffs and
at agreed stage checkpoints. Saving a notice is preparation, not the end of the
normal delivery flow. Non-submit stages use the labelled native stage message in
that contract, not submission commands. User prohibitions and host policy still apply.

For a managed Worker with an authorized durable `submit`, use the `submission-notice` and `receive-submission` command contract in `<trusted-checkout>/docs/runtime-usage.md`, section “无定时器提交通知与接收”. Include this reference in the delivery slot of the Worker handoff. An unrecorded completion is not a runtime submission; do not have Manager impersonate Worker to fill that gap.

Worker prepares from the trusted state, then follows `<trusted-checkout>/docs/submission-recovery.md`: `notice-track` retains the checked prior-send baseline, `notice-claim` reserves one potential native send, and `notice-result` records its exact outcome. Verify identity, current submission and exact Manager target before using the freshly claimed non-fixture `hostRequest` once within existing authorization. Keep actual tool evidence; prepare/claim are not delivery receipts. `notice-plan` enforces at most three claims and 5/15-second cooldowns only after verified transient terminal nonreceipt with no possible late delivery. Unknown/empty reads require reconciliation; policy-denied stops automatic retry and retains the denial. An absent ledger is not proof of no previous send. This is a foreground recovery contract, not a timer or a change to host approval rules.

During authorized foreground recovery, Manager may run `pending-submissions` with its own caller and trusted state to obtain durable notices directly, then use the same receiver below. This cannot wake an idle Manager. If Manager starts reviewing before Worker records the send result, Worker records the original attempt's actual result with the freshly read state version; it does not claim another send or change the review status.

Manager uses its own trusted state path and current verified identity, extracts only the notice JSON, and invokes `receive-submission` with the current state version. A changed result starts independent review only. Duplicate, superseded, blocked, rework or closed-round notices do not restart work. After a conflict or uncertain write, inspect the original state and recorded event before deciding a next action. Continue any existing review using its current submission and evidence; approval remains a separate Manager decision. This is local state-transition deduplication, not an authenticated inbox or exactly-once message delivery. Blocker messages still use the existing native evidence-bearing handoff; they do not create a submission.

## Unsupported long-running integration

### Timer authorization and expiry

Both Manager supervision and Liaison reporting timers default to OFF. Activation, pairing, open work, a new round, "continue", an existing timer, or a runtime CREATE/RESUME recommendation is not timer authorization. A reporting preference alone is not a timed execution grant. Keep timers paused when the user disables them; do not replace them with busy polling, a background service, or periodic renewal reminders.

Without timers, Workers send one evidence-bearing submission or actionable blocker to the exact Manager through the authorized native message channel. Include that return destination in the Worker handoff; the delivery-only "do not report back" instruction must not accompany managed work. Manager reviews actual evidence on receipt; Liaison answers user queries. A failed/uncertain message remains unresolved, not proof of delivery or justification to silently add a timer. Stopping timers does not cancel development or exit roles.

For a user-requested timer, record the exact scope, target, automation ID, human approval reference, fixed UTC start and expiry, and frequency. Require 0 < expiry - start <= 24 hours, confirm missing timing with the user, and verify the host can prevent scheduled wakeups after expiry before enabling. A prompt that checks expiry only after waking does not enforce that limit; neither does an unverified RRULE end date or a separate AI reminder. If reliable host expiry is unavailable, keep the timer OFF and disclose the limitation. The current companion does not enforce or provide this expiry adapter; its request builder and operation ledger are not authorization gates.

At expiry, stop timed execution even if work is unfinished. Keep unfinished work and evidence; do not mark it accepted or exit the role. Renewal requires a fresh explicit human confirmation of a new fixed window, again at most 24 hours. Silence, urgency, remaining work, a Worker/Manager message or "continue development" is not renewal. Do not roll expiry forward, duplicate IDs, recreate timers, or chain preauthorized days. Early completion or explicit revocation ends the grant; a later round needs a new explicit timed grant, not automatic reactivation.

The companion now supplies a separate local reporting-operation ledger; read `<trusted-checkout>/docs/reporting-usage.md` before using its init/plan/apply commands. It preserves unresolved operations and exact ownership but does not execute a host request. A host-observation label is a caller declaration, not proof of authenticity; keep the real tool evidence. Fixture/manual results cannot be presented as actual scheduler confirmation. Do not create another ledger to bypass an unresolved operation.

The runtime does not itself bind heartbeats, create reporting agents, shut down schedulers, restore sessions automatically or deduplicate final reports. Do not create test automations without explicit authorization or busy-loop to simulate scheduling. A requested real periodic report needs separately verified host automation integration under its tool rules, with exact ownership and actual tool outcomes.

Before each ordinary progress report, a verified Liaison can run `reporting-tick <state.json> <ledger.json> <liaison-caller.json> <automationId>` through the trusted CLI. Read the reporting usage document first. Report only when `allowProgressReport` is true; errors or a denied gate mean no ordinary progress report. This is read-only and uses current local records, not live scheduler authentication. A `pause-or-reconcile` recommendation does not authorize Liaison to mutate automations or direct Workers. Reads and message delivery are not atomic, and this gate does not implement final-report deduplication.

Closing a round freezes accepted task times and updates reporting intent using all open rounds and user preference. It does not prove a timer stopped. Distinguish desired stopped, offline receipt, observed host outcome and final delivery. The ledger can reject stale operations before dispatch; it cannot retract a host request already in flight. An unresolved old pause needs reconciliation before resuming the current intent. End-to-end live race handling remains unverified.
