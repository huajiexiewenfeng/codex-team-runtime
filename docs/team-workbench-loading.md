# Workbench verified first content and loading contract

The complete authenticated GET /api/workbench remains available. New authenticated, read-only routes require an exact manifest-bound teamId:

- /api/workbench/overview?teamId=<id>: verified Manager goals/reports, real rounds/counts, basic task identity/status and the existing current-blocker projection; skips metrics and timeline archives.
- /api/workbench/details?teamId=<id>&view=tasks|metrics|timeline: business events, metrics or archived timeline data only when demanded by the corresponding view.

Each response has the existing {asOf,teams} envelope, exactly one scoped team, plus projection, verifiedAt, sourceVersion and registryRevision. Every new completed read revalidates through the original readState/Registry path and runtime validation. Same-service equivalent active reads may merge; no successful identity cache or stale server fallback is introduced. Manager links require the same active, ready Manager binding as the complete route. Complete and lightweight blocker facts share taskProgress from progress-summary.mjs; no new blocker business rules.

The identity route keeps its original strict {schemaVersion:1,teamIds} contract. The current host advertises per-team reads using the X-Workbench-Projections: per-team-v1 response header. For a host without that header, the client probes support first. An unsupported route falls back to the complete API; authentication failures never trigger fallback. In-flight old projection responses are invalidated when falling back or refreshing.

Client state distinguishes:

- loading:true, available:null: never returned a verified business projection; counts/decisions remain unknown, not zero or fault.
- refreshing:true, currentVerified:false: retain the last verified body, original time and user selection while the replacement is pending; clearly mark it as the previous verification. Failure or manifest removal removes old business data and Manager links.
- currentVerified:true: the response completed the current verification.
- sources.metrics/timeline.status=not_loaded: not requested, distinct from missing, zero or failed evidence.

The desktop overview uses a compact header. Pending detail panels show an explicit loading state. Refresh generation and projection epoch checks prevent prior-scope details or Watchdog responses from overwriting newer data. Return progress is not described as successful verification; warning notices set data-tone=warning.

## Intermediate measurements before interpreter reuse, 2026-12-01

Measurements used the same installed three-team manifest without writing any team or reading member conversations. Independent runs vary with host load.

| Measurement | Observed |
| --- | --- |
| Original complete API, all teams before first business render | 89.497 s |
| Total formal state reads in that run | 88.985 s |
| Other metrics/archive/projection work combined | about 0.512 s |
| Separate first-team raw state/dispatch validation | 0.403 s |
| Separate first-team Registry projection | 36.560 s |
| New scoped API, first verified real business payload (1 goal, 13 rounds) | 35.531 s |
| New scoped API, all three overview payloads | 105.303 s |

The measured first business payload arrived about 60% earlier than the complete-API baseline, and a deterministic held-second-team integration test verifies that the first real round can render before the remaining team resolves. This does not claim faster total reads: Registry export dominates, and the second run's aggregate was slower. Deferred metrics/archives avoid unnecessary work but were not the main measured bottleneck.

## Installed Windows workbench, 2026-12-01

The workbench now reuses one Python interpreter when configured with an absolute interpreter path. Each read still runs the installed registry export. In separate Edge measurements with the same three local teams, first verified task visibility changed from 36.9 s to 15.1 s, all three teams from 36.9 s to 15.8 s, and manual refresh from 3.6 s to 1.0 s. These are observations on one machine.
