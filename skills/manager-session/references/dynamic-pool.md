# Dynamic Worker pool

Manager only, on demand for independent parallel work. A dynamic Worker
is a formal Worker. Membership comes exclusively from Registry pool records.
Leave existing roles, user titles, long-term duties and old team assignments
alone. Do not infer type or identity from names or missing domain records.

## Select before creating

Use `team_context.manage` as the verified active Manager. Request
`{"action":"pool_status","team_id":"<id>"}`. Require version 1, matching
Registry and team, and a connected active runtime with compatible startup
and registration. Unsupported, missing, conflicting or unknown evidence
blocks expansion. Continue existing work under its original rules. Never
fall back to ordinary registration, an unrelated permanent Worker or a raw
native create to bypass pool limits.

Reuse suitable members first. Check current bindings, readiness, open rounds,
all task reservations, FIFO, outstanding risk, direct work and native idle
under [busy admission](operations.md#busy-worker-admission). Recheck workspace,
dependencies, authority, write boundaries and acceptance for the new outcome.
Previous grants and prior task context do not carry over. A new member cannot
join a frozen round. Use an authorized subsequent round when needed.

For profitable parallel work, add only the shortfall within creation
authority, host limits and `available`. Otherwise batch or wait. For example,
7 of 10 members, 2 usable, 6 units of work means reuse 2, create at most 3,
defer 1. Never pre-create to reach the limit.

## Registry operations

Pass the verified actor host/thread separately. Every write requires
`team_id`, a durable unique `operation_id`, `authorization_ref` and the current
`expected_revision` (teamRevision). Except for registration, also supply
`expected_pool_revision` (poolRevision). The following are the additional
request fields for each `action`. A reference records external authority.
It does not grant it. Retry an uncertain operation with identical arguments.
After a confirmed conflict refresh state and reassess the gap.

- `configure_pool` takes `maxDynamicWorkers`, a nonnegative integer, default
  10 per team. Change only on explicit user instruction. Zero closes new
  reservations. Lowering keeps members and prior reservations, without
  interrupting or archiving anyone. Existing reservations can be redeemed.
- `reserve_dynamic` takes `team_short_name`, fixed at first reservation.
  Count every active member (idle, busy or pending acceptance) and every
  outstanding reservation once. Use the returned `reservationId`, `memberId`
  and `title`. Keep the number across tasks. The default title is
  `动态Worker-01-一键升级` with at least two digits, no task or status.
  Follow [title persistence](operations.md#team-task-names) and preserve an
  explicit user title. A replay (`newReservation: false`) grants no new create.
- With a live reservation, follow [formal startup](team-context.md).
  Use its reservationId as the startup operation_id and its exact memberId,
  role Worker. Prepare then claim once. Only a fresh `claimed: true` permits
  one authorized native creation. Record its result, reconcile pending IDs,
  verify the exact receipt and actual host/thread. Never repeat an uncertain
  creation. After interruption check pending slots and the original plan.
- `register_dynamic` takes `reservation_id`, `target_host_id` and
  `target_thread_id`. Use a distinct registration operation_id. This redeems
  the reserved slot instead of `register_member`. Keep ordinary own-read,
  onboarding receipt, Manager confirmation and dispatch checks. The receipt
  and title are not scheduling authority.
- `release_dynamic` is only for an unregistered reservation. Supply
  `reservation_id`, `evidence_ref` and `outcome` of `not_created` or
  `closed_unregistered` after verifying the host outcome. Pending, timeout
  or unknown results keep the slot. Reconcile the original operation.

## Retain across tasks

Prefer the original Worker for follow-up on its segment. A finished chat or
delivered fragment does not release occupied work. After acceptance and
resolution of other holds, the member returns to reuse and still counts
toward capacity. Retain the session, binding, number and title by default.
Only review retirement for excess size, harmful context or an unhealthy
session. Check dependencies and actual release first. Use the existing
authorized `exit_member` path. Native archival requires separate authority.
No timeout, automatic exit or automatic reassignment.

The team pool journal beside the Registry, Registry itself and original
startup evidence must be backed up and restored together. Never reset a
missing or damaged journal to regain capacity.
