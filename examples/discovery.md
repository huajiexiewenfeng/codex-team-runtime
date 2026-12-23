# Foreground discovery

Run from the source root on macOS with Python 3, using only the standard library.

```sh
PYTHONPATH=python/src:examples python3 -B examples/discovery_demo.py
PYTHONPATH=python/src python3 -B -m unittest python/tests/test_discovery.py python/tests/test_delegation_boundary_unittest.py
```

The [example](discovery_demo.py) creates a temporary, disconnected Registry and an explicitly synthetic host. The only expected material is a category. The final read is quiet with completed position 1 and one new decision after the baseline. No command takes a registry path, credentials, data or a role.

## Trust boundary

The module-level read and record reject all calls. Never register these tools globally. A trusted application must own the process and expose only the two bound JSON methods of one privately constructed _Session to the authenticated consumer. Python objects, filesystem access and arbitrary code execution are outside that boundary. The separate [operator console](discovery_front.md) is opt-in. The fixture is test code, never an authentication mechanism. This original fixture and default session explicitly refuse a linked runtime. Do not point the example at an existing team.

Before opening a session the host must independently attest the principal, private canonical Registry path and expected target (registry, team, Liaison, native pair, binding generation, leader and leader binding). It must serialize namespace, policy, authenticated caller and append-only source snapshots under guard through commit, enforce monotonic authorization epochs, prevent snapshot rollback, and provide authoritative clock and confirmation. The module independently replays Registry validation, checks readiness and rechecks identity and the exact grant before publishing. A host unable to prevent local file substitution or arbitrary caller access must leave this feature disabled. Initial provisioning uses _provision once on a new host-owned private namespace. Never recreate missing storage to recover a failed read.

The fixture shows the exact host interface. confirmed supplies the immutable goal and a separate permission snapshot with a confirmation reference. Only active, unexpired category-only checks are accepted. Pause and revoke at the authority first, increment epoch, and deny stale sessions. A new activation requires the next goal revision and a higher permission epoch. Source or permission changes require reconfirmation. history_allowed is a separate, bounded read grant. can_resume must explicitly approve fencing the previous generation. There is no external transport, worker capacity, model call or background work.

## JSON contract

* read({}) reports current, last, pending, discovered (observed high water) and completed (durable contiguous prefix). A read alone never checkpoints. Index metadata must be complete, contiguous from 1, with at most 2048 entries and SHA-256 of canonical category objects. Unknown coverage stops before review. Duplicate, summary and self entries may be covered with the next actionable record. Repeated facts must have identical kind and digest. An initial baseline may include the first historical fact. Each later claim covers at most one new fact. Deadline review follows outstanding facts once per approved revision.
* record requires action, unique op and confirmed revision. activate points to the host version. claim echoes pending unchanged. A stale unclaimed envelope requires a fresh read. resume requires runId and generation. Only a new claim or approved resume returns token. Duplicate claims return status only. Use read with view=material, runId, generation and token. finish requires these same three holder fields, decision (unknown, continue, adjust or stop), evidence (1–16 reference IDs), remaining and next (IDs). The covered range comes from the frozen envelope. Evidence references are declarations, not independently checked outcomes. A stop decision freezes new checks until revision. read with view=history and revision returns the goal and last result under independent permission.
* Denied means stop and reconcile. Lock contention fails fast. After an uncertain commit check current and last or replay the original operation without changing content. Never treat timeout as confirmation. No token is persisted in plaintext.
* One private control.json per Registry/team embeds version history, immutable goal snapshots, operation receipts, source fingerprints and results, with no raw source payload. Exclusive directory locking, synced temporary write and atomic replacement keep effects and cursor together. Unreferenced files after interruption have no authority. At 8 MB or on mismatch, freeze for operator review. The checksum detects damage, not malicious host edits. This bounded prototype has no compaction, path migration, system power-loss guarantee, automatic scheduler or production authorization provider.

### Completion evidence

A material preview never advances progress or authorizes completion. Under the same host guard and team lock, finish rechecks the frozen prefix, fact position, current holder and authority, obtains the category again and checks its exact shape and digest. A missing or changed payload leaves the operation uncommitted. Restore the authorized material before retrying the same operation. A completed replay returns its stored result without a material read. materialSha256 is the verified payload digest, or null for a range with no fact. It does not attest to the reasoning, meaning of evidence IDs or human review. The trusted host must keep its index and material snapshot consistent throughout the guard.
