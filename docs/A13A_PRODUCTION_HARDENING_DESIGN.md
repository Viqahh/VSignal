# A13A — Production hardening: source audit and phased design

**Status: DESIGN / INDEPENDENT REVIEW PENDING.** Audited at merged main
`df4b03e1baf89d891bc3f89f079c567a982db398`. This is a focused,
read-only source audit and implementation proposal, **not** a penetration
test, deployment attestation, publication approval, or authorization to
implement A13B. A10 and A11 are accepted; A12B–A12F are merged. Older
phase labels in `CURRENT_PHASE.md`, `docs/PRD.md`, `docs/ARCHITECTURE.md`
and `docs/SECURITY.md` describe their historical writing time, not the
merged implementation.

## Existing boundaries and gaps

| Surface | Source-backed protection | Remaining boundary |
| --- | --- | --- |
| Performance engine | `app/main.py` mounts `/api/v1/performance` only when the process flag is exactly `true`; `app/api/performance.py` emits sanitized errors. Historical reads verify the sealed A10B5 report's size and two hashes on each load. Forward reads use a read-only, repeatable-read transaction and A11 `rebuild()`, never raw event counts (`app/performance/`). | The flag is availability, **not** authentication or publication approval. A publicly reachable engine with the flag on could serve real data directly. Deployment reachability and flag state are not established by source. |
| Performance web | `performanceGate.ts` independently defaults to off, refuses ambiguous real/showcase flags and dotenv activation; `/performance` is server-rendered and has no public JSON proxy. Showcase returns before either evidence loader, so interactions alter UI state only (`app/performance/page.tsx`). | An operator-set real-mode flag on a public web deployment still exposes real aggregates. The UI gate cannot prove network restriction. Never treat the “Internal preview” badge as access control. |
| Disclosure | `forward.py` refuses populations below 30, all narrowing filters, and entire breakdowns containing a sub-floor child; suppressed rates serialize as null. | A floor is not mathematical anonymity. Repeated releases, changing cohorts, overlapping populations and dimensions can reveal deltas. A12's dynamic response must not be relabelled public merely because today's unfiltered slice passes. |
| Identity and storage | History uses a 32-byte HttpOnly/SameSite cookie, server-derived owner hash, signed capture tokens and idempotent saves (`historySession.ts`, `app/history/`). A11 writes are separately default-off and use immutable event facts. | The cookie is a browser capability, **not** account authentication, tenant identity, revocation or cross-device ownership. Account migration/claim requires an explicit safe policy. No A13 schema change is approved. |
| Traffic and providers | Server-only provider keys, bounded transport timeouts, sanitized BFF errors and `cache: "no-store"` exist. Scanner is on-demand, one timeframe, sequential, and degrades failed items; Gemini has bounded fallback. `/health` is liveness only. | No accepted global rate/quota policy, provider SLO, synthetic readiness signal, alerting, autonomous scheduler, notification delivery or production cache. Source does not establish host firewall, deployment secret scopes, provider licensing, backup/restore or incident procedures. |

These are **design risks / facts needing operational validation**, not claims
that an external attacker has reached protected data. No live endpoint,
provider, database or control plane was probed for A13A. A12D's real-artifact
and disposable-PostgreSQL evidence remains the accepted integration proof;
this audit neither reproduces nor replaces it.

## Minimal trust architecture

1. **Classify data before choosing access.** Keep raw A10 reports, A11 rows,
   History artifacts, signed tokens and unrestricted analytics private.
   Treat `HISTORICAL_SIMULATED` and `FORWARD_OBSERVED` as different products.
   The public may eventually read *approved aggregate releases* without
   login; user-specific and restricted resources require identity and
   object-level authorization. A disclosure floor is never an auth layer.
2. **Separate publication from calculation.** The existing A12 endpoints
   remain restricted and default-off. First public release should be a
   finite, operator-reviewed historical aggregate artifact derived from
   the verified A10B5 source, with a release ID, exact population/window,
   source hashes, permitted fields, warnings, licensing check and approval
   record. A public renderer reads only that artifact, not a client-selected
   query against the protected engine. No A10 result is recomputed or
   silently substituted. A later forward release needs its *own* cohort,
   update cadence and cross-release differencing review; otherwise publish
   no forward figures. Revoke by removing the approved release, not by
   assuming a cached page disappears.
3. **Use identity only where needed.** Choose one established session/identity
   provider after threat, cost and deployment review; BFF and engine must
   agree on a verified principal and authorize each History/restricted
   resource by owner at the last trusted boundary. Anonymous History must
   remain isolated until a deliberate, one-time claim flow is reviewed;
   never infer an account from a cookie or accept a client-supplied tenant ID.
   Session expiry, rotation, CSRF posture, logout/revocation and recovery
   need explicit tests. Public aggregate viewing stays anonymous.
4. **Put abuse controls before expensive work.** Start with platform-edge
   limits for public analysis, chart upload, Scanner and AI routes, plus
   server-side budget/concurrency checks where provider credits are spent.
   Do not key security limits to forgeable client headers. Preserve current
   timeout, stale-data and fail-closed semantics; no retry/circuit breaker
   may turn unknown market evidence into a valid candle or outcome.
5. **Observe before automating.** Define route/provider latency and
   availability SLOs, quota headroom, database failure/lag, error-class
   counters and alert owners using metadata only. `/health` remains
   liveness; readiness must be separately named and must not log secrets.
   Schedule scans and forward advancement only after a durable, idempotent
   job/lease and backpressure design is reviewed; notifications use only
   accepted results and must not turn an unavailable observation into a
   recommendation. Cache only immutable approved releases initially;
   live market data and mutable outcomes need separate measured policy.

## Independently reviewable sequence

Every phase requires an explicit scope review before implementation. No
later phase is unlocked by this proposal alone.

| Phase | Scope / dependency | Acceptance and CI gate | Operational risk / rollback |
| --- | --- | --- | --- |
| **A13B — publication contract** | Design-only owner decisions on public fields, A10 claims, market-data redistribution rights, approval/revocation, release cadence and forward differencing. Depends on A13A review. **No endpoint or enablement.** | Signed-off allowlist and release checklist; adversarial examples for 30+1, overlapping dimensions and successive releases; A10 §13.1 pairing preserved. | Wrong claim or license decision: keep Showcase only; withdraw approval. |
| **A13C — public historical release** | Implement the approved, finite A10 aggregate artifact and renderer; no protected engine proxy, forward data, or login requirement. Depends on A13B approval. | Exact approved bytes/hash and UI copy; forbidden fields absent; source/report corruption fails closed; route enumeration, zero protected fetches, accessibility, engine/web CI and production-like isolated preview. | Accidental publication/caching: disable public release pointer, invalidate public cache, revert deployment; protected gates remain off. |
| **A13D — identity and protected resources** | Authenticated sessions and owner authorization for History and any separately approved restricted surface; anonymous-history claim is a separate reviewed substep. Depends on identity/retention choices. **No public aggregate login.** | Two-principal cross-owner read/write denial, CSRF/session fixation/revocation tests, forged tenant/header rejection, disposable-DB migration and rollback review if schema is later approved. | Lockout or cross-tenant exposure: turn off new protected route, preserve anonymous data, revert; never bulk-reassign ownership. |
| **A13E — forward publication decision** | Only if enough forward observations and a non-differencing cohort/cadence are accepted. Public release separate from restricted dynamic A12 API; no per-signal or narrow-query channel. | Repeated-release and overlapping-query attack tests, settled/open denominator semantics, provenance and Historical/Forward separation; authorized owner sign-off and CI. | Small-cohort inference: withdraw forward release; retain Showcase/historical release. |
| **A13F — abuse and observability** | Edge and server budgets, secret-safe telemetry, provider/DB SLOs and alert runbooks, measured load/quota tests; evaluate existing fallback and circuit-breaker behavior before changing it. No new provider or outcome policy. | 429/timeout/failure isolation; no secret-bearing logs; rate-limit bypass and concurrency tests; rollout canary with cost ceiling and alert owner. | False blocks or provider spend: disable new limiter independently; keep existing fail-closed data checks. |
| **A13G — operational runtime** | Only after A13F capacity evidence: durable scheduled Scanner/forward advancement, idempotent persistence, opt-in notification delivery, then measured caching. Personalized watchlists depend on A13D. | Duplicate/crash/restart, missed candle, stale/gap, quota exhaustion, delivery dedupe and restore drills; full engine/web CI plus bounded staging run. | Double sends or writes: stop scheduler/notifications, retain event log and manual on-demand flows; never roll back by deleting source facts. |

Phase-specific security invariants and non-goals:

| Phase | Invariant / explicit non-goal |
| --- | --- |
| A13B | No artifact is public merely because a metric is computed or a flag exists; no code, login or deployment. |
| A13C | Only approved, immutable historical aggregate bytes cross the public boundary; no forward or dynamic protected API exposure. |
| A13D | Every protected object is authorized by verified principal at the engine boundary; no mandatory account for public aggregates or implicit anonymous-cookie claim. |
| A13E | No public query can select a small or reconstructable forward cohort; no raw event, per-signal or overlapping-release disclosure. |
| A13F | Limits and telemetry never log credentials or convert provider uncertainty into evidence; no strategy or provider entitlement expansion. |
| A13G | Only one durable execution per due key and no notification without an accepted result; no trade execution or synthetic market data. |

**Across all phases:** no trading execution, new strategy, fabricated data,
ETF/proxy substitution, historical/forward blending, A10/A11 contract change
or performance promise. A feature gate alone does not establish public safety.
All production enablement requires separate owner approval and deployment
verification; implementation and publication are distinct decisions.

## Decisions required before A13B implementation

- Which exact historical cells and fields may be licensed and approved for
  anonymous publication, by whom, and with what withdrawal procedure?
- Should forward aggregates ever be public, and what minimum cohort,
  release interval and overlap controls would make that defensible?
- Which deployment boundary is actually private for protected analytics,
  and who verifies engine reachability, flags and secret scopes?
- Which identity provider, retention/deletion policy and anonymous History
  claim rules are acceptable? These do not gate anonymous aggregate viewing.
- What provider quotas/budget, service targets and alert ownership are
  available before scheduling or automatic notifications?
