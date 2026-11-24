# Phase 4B-2 — Native Demo Execution & Session-Bound Authorization (owner authorization, 24 Nov 2026)

Complete offline integration in one PR; no live Demo order, send-enabled EA activation,
live monitoring, runtime deployment or merge. Baseline main `34ed4e1b` (PR #91).

Owner-operated, time-bounded (≤ 90 min) MT5 Demo-only execution sessions from
`~/Applications/VSignal.app`: an owner-approved policy envelope the app cannot create,
an independent OS cutoff verified before any grant, a session grant narrower than the
policy, enforced independently by engine, host and EA; Pause / End / cutoff revocation
that never closes or forgets positions or uncertain intents; Gold Monitor session state
and engine/host/EA readiness (unknown never shown as verified). Static send capabilities
stay off in the default build. Added criterion: every Gold Monitor execution setting is
verified UI → persisted → risk engine → Demo adapter, and inactive settings are disabled
by mode. StarEA, VPS, 24/7, mobile push and production infrastructure out of scope.
