# A13C — Historical release implementation contract

**Status: implementation contract only; PUBLICATION BLOCKED pending A13B rights, product and security approvals.** Implement after the exact A13B allowlist and approval record are accepted. This does not change A10/A11/A12 calculations, the private PERF-DATA workflow, forward analytics, Gold Monitoring or production flags.

## Trust boundary and artifact

1. A private, offline build step opens only the accepted A10B5 report using the existing `verified_report()` size, file/core SHA-256 and contract checks. It calls the existing A12 historical slice for exactly `risk-v0.3/TP1`, `asset_class`, `CRYPTO`. No provider calls, fixtures, report regeneration or fresh calculation. If the report is absent or fails verification, stop.
2. Project only the approved A13B fields. Validate an exact, versioned schema with **no unknown keys**, one cell, fixed population/window and A12 rate invariants (`sample_size = denominator`, `numerator <= denominator`, suppressed means null). Copy A12 decimal strings exactly; never round or recompute rates. Validate paired TP-vs-SL/Resolution availability and mandatory warnings. Serialize canonical UTF-8 bytes and compute the release SHA-256.
3. A separately approved **private manifest** pins the source file/core hashes, source contract versions, exact cell, exact artifact SHA-256, rights evidence IDs, UI copy revision and authorized sign-offs. The build cannot approve itself. Compare artifact bytes/hash and every field against the manifest; refuse any missing, unapproved, unexpected or modified value. Keep the manifest and sealed source outside public assets, Git, logs and review bundles. A signed record or protected, independently controlled approval store must prevent a build operator from silently changing both artifact and approval; a self-hash in the artifact is insufficient.
4. Deploy only the finite approved public artifact and a server-side pinned release hash/ID. The dedicated public historical reader loads that fixed artifact with no client-selected parameters, checks the pinned hash and strict schema **before** rendering, and fails closed to Showcase/unavailable on any error. It never calls `/api/v1/performance`, reads `VSIGNAL_A10B5_REPORT_PATH`, or exposes a JSON analytics route. The browser receives only approved rendered content. No public engine URL, private provenance or raw payload enters HTML, RSC, source maps, telemetry or errors.
5. Keep existing private A12 gates and `/performance` restricted path unchanged. Public presentation must be an explicitly reviewed route/state within the existing page architecture, not a query/header bypass of restricted mode. An absent or revoked public release renders Showcase without evidence reads. No forward public data. WR3 remains N/A in every mode.

The public artifact is immutable; never overwrite a release ID. Any proposed replacement gets a new ID/hash, full rights and disclosure review, exact numeric reconciliation and approval. Default release cadence is **none**. Check overlapping dimensions and successive snapshots, including total-minus-partition and 30+1 examples, before allowing more cells. If a released cell becomes disallowed, remove the release pointer, invalidate cached pages/CDN and revert as needed; verify public absence and retain the approval/withdrawal audit trail. Cache invalidation is part of revocation, not proof by itself.

## Minimal file plan (subject to accepted A13B record)

| File or surface | Change |
| --- | --- |
| `services/engine/app/performance/historical.py` | **No change.** Reuse `verified_report()` and `historical_slice()` in the offline exporter. |
| `scripts/` dedicated one-shot exporter | Verify the sealed report, select the one A12 cell, project and hash exact approved bytes; input is an operator-mounted private path and private manifest. No network. |
| `apps/web/lib/contracts/publicHistoricalRelease.ts` | Strict versioned one-cell schema and display invariants; exclude A12 raw counts, source hashes and forward fields. |
| `apps/web/lib/server/publicHistoricalRelease.ts` | Fixed artifact reader with independently pinned approved hash/ID and fail-closed refusal. Never import the private A12 evidence loader. |
| `apps/web/app/performance/page.tsx` and one small presentation component | Render the approved static historical card within the existing page hierarchy while preserving gate-off and Showcase behavior. No dimension/query controls for this release. |
| Focused engine/web unit and browser boundary tests | Cover exact reconciliation, artifact/manifest refusal, output allowlist, gate-off, Showcase and no private fetch; add no synthetic rate publication. |
| Private release record outside Git | Store manifest, rights approvals, artifact identity, preview attestation, activation and withdrawal entries. Do not put restricted payloads in PR artifacts. |

No database, public API, provider, dynamic filter, feature-gate bypass or production configuration change is in this implementation plan. Before wiring the page, reconcile the proposed public state with `performanceGate.ts` and `proxy.ts` so the private real-mode gate still cannot be reached by anonymous query/header manipulation. The public release reader is a separate trust boundary; do not repurpose `VSIGNAL_PERFORMANCE_UI_ENABLED` as publication approval.

## Acceptance gates

| Gate | Required proof |
| --- | --- |
| Rights and owner approval | Missing/expired/revoked rights, product or security sign-off rejects build and rendering. Exact approved cell, copy, source identity and artifact hash are bound to the approval record. |
| Source identity | Wrong source byte length, file/core hash, `COMPLETE` state, class, version, window or reconciliation fails before extraction. No fixture fallback. |
| Artifact integrity | Missing, corrupted or modified bytes; wrong hash/version/ID; unknown field; extra row; changed population/window; numeric value in suppressed rate; unpaired rate all fail closed. Manifest and deployed hash are independently pinned. |
| Disclosure | Only one approved cell and fields reach public HTML/RSC. Reject raw report, source units, provider credentials, local/private URLs, A12 payloads and error details. Enumerate routes and bundled assets. |
| Numeric integrity | In an authorized isolated build, compare the exact approved artifact rate strings, numerator, denominator, sample size, Resolution Rate, warnings, population, window and contract versions with the exact verified A12 response. No browser computation. Do not print values in CI logs or review bundles. |
| Inference | Adversarial 30+1, complementary totals, small/suppressed child, overlapping instrument/timeframe and successive-release subtraction cases cannot be approved by the one-cell allowlist. Any future expansion needs a new review. |
| Existing boundaries | Gate-off still 404; Showcase still zero evidence/API fetch; query/header manipulation cannot enable restricted A12; protected engine analytics remain unreachable publicly; forward stays restricted/unavailable; WR3 is N/A; no Gold Monitoring outcome integration. |
| Presentation and operations | Mandatory `HISTORICAL_SIMULATED`, target, window, paired rate/resolution/sample/denominator, M1 caveat, warning and unavailable text are accessible at mobile/desktop widths. Production-like isolated preview, full web/engine CI and hash attestation pass before separate activation approval. Revocation disables public content and purges cache while Showcase remains safe. |

Failure at any gate blocks publication. A successful implementation PR, CI run or A10 verification does not by itself approve activation.
