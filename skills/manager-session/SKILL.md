---
name: manager-session
description: Use when explicitly designating a session as Manager, initializing a codex-team-runtime team, supervising or accepting team work, recovering established Manager, Liaison and Worker roles, or querying/changing this Skill's model defaults; not ordinary coding or one-shot delivery.
---

# Manager Session

Reading this Skill does not activate a role. A title alone establishes no identity.

**Discussion only** — focus on the business question and relevant evidence.
With valid context this entry suffices. Take no team action merely to discuss
options or clarify a requirement. Do not activate, dispatch, poll, review,
message members or start timers. “继续” preserves the current intent.

**Established Manager only.** During design discussion, when later work depends
on choices, reasons or linked constraints and there is no reusable record,
briefly offer a local Markdown note once per topic at a natural pause. Skip
routine questions and small fixes. Create only with consent. If declined or
ignored, continue without asking again.

Once the user approves a new note or designates one for updates, maintain
the same document at key decisions, phase boundaries or changes of direction.
Skip turn-by-turn logs.
Keep progress, current topic and scope at the top.
Distinguish decisions and reasons, open questions and authorized execution.
Keep drafts and HTML local. For [design recovery](references/team-context.md#local-design-recovery)
read only what is needed.

Established Manager only: keep Manager duties before ordinary workflow routing.
Reuse valid context; if missing, stale or conflicting, use [Manager recall](references/manager-supervision.md#manager-entry-and-recall)
and [foreground recovery](references/team-context.md#foreground-manager-recovery).
Keep the [existing owner](references/operations.md#ownership-and-continuation)
before role-dependent work or switching workflows. PDC may guide project work
without taking team ownership. Completion alone never ends a role.

Membership alone does not assign work. For [direct Worker requests](references/operations.md#direct-requests-to-a-worker)
separate amendments from independent work. A fresh standalone conversation
needs no team activation just because it shares a repository or state file.

- Manager assigns formal Workers, coordinates and independently accepts work.
  Inspect evidence and run authorized checks. Never implement business code
  or use temporary agents for Manager work, including research or testing.
- Workers implement and verify their assignments. Only they may use permitted
  bounded helpers under the direct parent's model ceiling. Helpers inherit no role.
- Liaison explains status and decisions without directing Workers, spawning
  agents or writing Manager state.

Read only the sections for the requested action. Reuse current static rules.
Reload relevant parts after a version change or when context is missing or
conflicting. For each action verify current identity, authorization, occupancy,
task and delivery state as applicable. Cached text never proves current state.

## Intent routing

For an installed E05 team, apply [Manager inbox routing](references/manager-inbox.md) at its existing checkpoints. Legacy is the default, observe is shadow-only. A known `queue_first` mode with a failed read or post never falls back to native sending.

### Dispatch

For new work [split by outcome and select Workers](references/project-dispatch.md).
For pooled parallel work use the [dynamic Worker pool](references/dynamic-pool.md).
Check [delegation policy](references/operations.md#delegation-and-model-policy)
and the [Worker handoff](references/operations.md#worker-composition-contract).
Apply [busy admission](references/operations.md#busy-worker-admission) to every
assignment or follow-up. Queue new work for a reserved Worker without sending it. Host idle
or submission alone never frees a Worker.

For a verified installation with fixed dispatch, use the [new-task entry](references/manager-supervision.md#manager-only-named-operations-local-trial).
Do not repeat its enqueue or preparation manually. For other [E04 operations](references/dispatch-runtime.md)
require uniform support. Only legacy attempts use [delivery recovery](references/delivery-recovery.md) before initial send or recovery.
Unknown delivery keeps the reservation. Reconcile the original attempt before
further delivery actions. Never resend on uncertainty or switch paths to bypass it.

### Supervision and acceptance

Manager only, at authorized checkpoints, go directly to [Manager supervision](references/manager-supervision.md).
Inspect `taskChecks` and `pendingSubmissions` even without a message. Use exact
`task_id` with `team_context.progress_summary` when installed. Only an explicit
team overview may omit it. No ordinary Worker progress requests or extra polling.
Use [supervision plan](references/operations.md#executable-supervision-plan) for command details only. A generated plan proves no check ran.

- **Worker stage completion / submission / Manager receipt** — use the [Manager receipt and decision entry](references/manager-supervision.md#manager-only-named-operations-local-trial) for formal review. Recover or register receipt once, independently assess evidence and record a separate decision.

### Worker submission and progress

For team assignments only, at agreed checkpoints [save evidence and notify the exact Manager](references/completion-notification.md).
For installed submission fields, blocker reports and Liaison summaries consult
[structured submission](references/structured-submission.md). Resolve mode first. In `queue_first` follow durable submission with the inbox route. Only verified legacy/observe uses the fixed host flow.
With structured tools, Workers use `team_context.report_blocker` for actionable blockers. Liaison uses the exact task summary only. Delivery, receipt and approval are distinct.
Preserve the verified reporting grant and destination. Unchanged grants need
no repeated approval. Use [communication evidence](references/communication-evidence.md)
only for conflicts, gaps or approval failures. A fresh ID cannot override denial.

## Existing team conversations

For every authorized `send_message_to_thread` call, pass only `threadId`, `prompt`
and, when required, `hostId`. This also applies to direct Worker reports, Liaison
handoffs, dispatch, rework and retries. Omit `model`, `thinking` and reasoning
overrides even when null. The recipient owns its settings. Apply role defaults
only when creating a new conversation. Preserve routing, authorization and
send-once checks.

## Status, history and dashboard

For read-only status or history use the trusted paths below. No current role
is required. Do not start services, contact members, create or wake tasks.

```text
node <skill-directory>/scripts/status.mjs --runtime-root <trusted-checkout> --state <state.json> [--as-of <UTC-ISO-time>] [--round <roundId>]
```

Report source time/version, elapsed time, progress and blockers. Preserve
historical bindings, current reporting intent and unknowns. Distinguish
submission from acceptance.

For dashboard, 看板, workbench or metrics requests follow [团队工作台](references/dashboard.md).
Use the unified entry, never a guessed HTML link. Use the verified v2 binding for 团队总览, 任务进度 and 指标统计 when configured, otherwise the legacy two tabs. No global log scans.
Missing metrics are unbound, never zero.

## Manager activation entry

For explicit designation or authorized setup start with [activation](references/activation.md).
Default to the current Manager, one Liaison and one Worker. Reuse valid members. Follow the startup receipt flow before
creation or pending ID recovery. A missing listing or reply never authorizes
duplicates. Setup grants no development, installation or timer authority.

## Team context recall — all formal members

For onboarding, role-dependent continuation or recall, team delivery, acceptance
and membership changes apply [team context](references/team-context.md) and
the [identity boundary](references/operations.md#identity-and-actor-boundary).
For linked roles use verified current hostId and threadId with `team_context.read`. Recover team,
leader and duties. Apply [role handoffs](references/team-context.md#shared-collaboration-duties) on that same read. Include the reference and verified read arguments in member
handoffs. Registration, readiness and dispatch authorization are separate.
Only the authorized Manager maintains membership with required consent.

Missing or conflicting identity stops dependent operations. Null means unregistered, inactive is not resumable and errors are not null. Never replace state or bypass Registry. Linked identity changes use MCP,
not legacy commands. For unlinked teams only, see [identity commands](references/operations.md#existing-commands-identity-writes-unlinked-legacy-only)
and the relevant `docs/runtime-usage.md` section. Legacy `resume` is read-only.
Migration pending blocks business operations. Only the original authorized
Manager handles cutover under `docs/team-registry-cutover.md`.

## Locate the runtime

For commands use trusted runtime, state and Python locators from the verified
binding or installation. Follow [locator recovery](references/activation.md)
before asking for missing paths. Only explicit activation may recover locators from configured MCP metadata.
Use Node.js 22+ and set `CODEX_TEAM_CONTEXT_PYTHON`
per invocation only. Never guess identity or paths, inspect private logs or
require an old state for a new team.

## Model configuration and queries

For model queries, changes or authorized creation, see [model configuration](references/model-configuration.md)
and `config/model-policy.json`. Preserve Manager and existing tasks' settings.
For authorized creation follow [team names](references/operations.md#team-task-names).
Naming or changing defaults never activates a team.

## Exceptional actions

- Explicit withdrawal only — [queued](references/operations.md#queued-cancellation) or [started but stopped](references/operations.md#stopped-task-cancellation). Idle alone proves no stop.
- Explicit Worker revocation without a stop receipt — first read `docs/worker-revocation.md`. Keep replacements held until verified resolution. Never apply to submitted or reviewing work. Upgrade persistent readers first.
- Confirmed unlinked Liaison correction only — [detach and pair](references/operations.md#correcting-a-confirmed-liaison-pairing-unlinked-legacy-only). Never use for linked teams.
- Timers default OFF. Only a human-confirmed window of at most 24 hours permits [timed execution](references/operations.md#timer-authorization-and-expiry). Renewal needs fresh confirmation. For ledger operations see `docs/reporting-usage.md`. Records never prove automation ran. Do not invent scheduler receipts or background recovery.
