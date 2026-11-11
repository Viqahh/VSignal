# A13B — Historical analytics publication decision

**Decision: PUBLICATION BLOCKED.** A10B5 is accepted historical evidence; neither that acceptance nor the private PERF-DATA smoke establishes public display rights or publication approval. This document proposes one release for review. It authorizes no public activation. Publication-bound A13C work requires **Approval to Implement** below; the owner-authorized local-only engineering exception is recorded at the end. Public activation separately requires **Approval to Publish**.

## Evidence and claim boundary

The source is the exact `COMPLETE` A10B5 sealed report accepted in `A10B5_PRODUCTION_RESULTS.md` and independently reconciled in `A10B6_EXTERNAL_REVIEW_PACKET.md`. The A12 historical reader verifies its exact byte length, file SHA-256, core SHA-256, window, evidence class and reconciliation before returning published values. PERF-DATA proved restricted loopback rendering; PERF-UI displays A12 values without calculating rates. Neither workflow is a public authorization.

Only `HISTORICAL_SIMULATED` A12 values from `[2022-01-01T00:00:00Z, 2025-01-01T00:00:00Z)` are candidates. A public TP-vs-SL value must always sit beside its Resolution Rate, resolved sample size and numerator/denominator, one explicitly named target population, the 2022–2024 window, frozen policy and warnings. Its label is **TP Hit Rate (TP-vs-SL)**; it is not Trading Win Rate, predictive accuracy or future performance. The separate Simulated Trade Win Rate stays **N/A — execution and cost evidence not independently validated**. No PnL, profitability, recommendation or global “VSignal Accuracy” claim is supported. The historical aggregate is candidate-weighted and dominated by M1; it cannot stand for each timeframe. Forward evidence remains restricted and absent from this release. These rules follow `PRODUCT_DECISION_SUPPORT_SPEC.md` §13.1 and A10B6 §6.

## Recommended first allowlist

**One immutable aggregate cell:** A12 `population = risk-v0.3/TP1`, `dimension = asset_class`, `key = CRYPTO`. This is one named crypto TP1 population for the full accepted window, with no public selector, instrument/timeframe charts or forward metrics. The public artifact may contain only:

| Field | Release rule |
| --- | --- |
| Release identity | `schema_version` and opaque `release_id` in the artifact; the SHA-256 of its exact bytes is pinned separately and may be displayed by the renderer. |
| Evidence identity | Literal `HISTORICAL_SIMULATED`; named `risk-v0.3/TP1` and `CRYPTO`; exact fixed window; accepted aggregation and outcome policy versions. |
| Paired outcomes | A12-published `tp_vs_sl` and `resolution_rate` decimal strings, each with its published numerator, denominator and sample size; retain published null/suppression state, never fill it. |
| Warnings | Only applicable A12 warning labels and required explanatory copy, including the M1 weighting caveat. A suppression or missing rate displays unavailable, never a reconstructed number. |
| Provenance | Public release ID, release hash, evidence class, accepted contract/policy versions and a human-readable “verified sealed A10B5 evaluation” label. |

After the exporter exists, the **private publication manifest** binds the report file/core hashes, source contract/version, exact cell identity, exact public bytes/hash, rights evidence IDs, approved UI copy, approvers and revocation contact. It is an Approval-to-Publish input, not an Approval-to-Implement prerequisite. Source hashes belong in the private build/approval record, not the public payload. The artifact contains no raw report, local path, source-unit ID, provider credential or protected endpoint URL.

Resolution Rate and TP-vs-SL must be released together or neither. The resolved denominator is the TP-vs-SL sample size; do not substitute `settled` or candidate count. This initial scope omits Signal Coverage because it needs a separate candidate denominator and funnel explanation. It omits expiry/ambiguity/insufficient-data counts, all other target levels, year rows, instrument rows and timeframe rows. An explicit “breakdowns unavailable in this public release” state is acceptable; do not imply a filter exists. A13C should leave the existing restricted dashboard and Showcase intact and add only a fixed public historical card if approved.

Instrument **or** timeframe breakdowns are A12-published separately and could be reviewed for a later finite release, with each row's own TP-vs-SL/Resolution/sample/warnings. They are **not approved now**. Publishing both complete partitions alongside totals, any small or suppressed row, or successive changed cohorts can expose differences; an instrument × timeframe intersection is never published. The A12 low-sample warning below 10,000 is a display caution, not an anonymity guarantee. A disclosure review must test complement sizes, overlap with already public facts, rare instruments, row suppression, release-to-release subtraction and whether a row plus totals reconstructs an omitted cell. “30+1” is still reconstructable even if the visible cell passes a floor. No automatic cadence is approved: a later artifact is a new A13B-style review and owner approval, not a mutable feed.

## Rights and approval gate

The source lineage includes Binance Spot crypto and Twelve Data, Massive and FMP cross-asset material (`DATA_SOURCES.md`, A10B3C). Restricting the first cell to crypto does **not** prove Binance-derived aggregates may be publicly displayed. Public API access is not a redistribution grant. Current provider guidance reinforces that rights depend on the agreement and use: [Twelve Data's commercial-use guidance](https://support.twelvedata.com/en/articles/5332349-commercial-and-personal-usage), [Massive's redistribution guidance](https://massive.com/knowledge-base/article/how-can-i-redistribute-massives-market-data), and [FMP's public-app guidance](https://site.financialmodelingprep.com/insights/platform/can-you-use-fmp-data-in-a-public-app-website-or-client-dashboard). These are research pointers, not VSignal's executed licenses or legal approval. The Binance agreement applicable to the acquired crypto candles and this proposed derived public display has not been produced here. Rights for cross-asset cells also remain unverified. Terms can change; evaluate executed terms and upstream exchange restrictions at approval time.

### Approval to Implement — required before publication-bound A13C work

- [ ] Name the legal entity, intended public site/audience, commercial use, geography, retention and exact display/download format.
- [ ] Obtain the applicable executed Binance terms or written permission covering historical derived TP-vs-SL and Resolution aggregates, public web display, counts, and attribution. Record document/version, effective date, permitted scope and any exchange or downstream restrictions. For any later cross-asset cell, repeat separately for Twelve Data, Massive, FMP and relevant upstream licensors.
- [ ] Have the accountable rights reviewer (owner's counsel or delegated licensing authority) record `PERMITTED` for the exact allowlist and copy, or `BLOCKED` with reason. Silence and an internal research license mean `BLOCKED`.
- [ ] Have the product owner approve the exact single cell/fields, mandatory A10 wording and exclusions; have the security owner approve the `PUBLIC_HISTORICAL_RELEASE` architecture and disclosure boundary. Record responsible approvers, identities, date, rights evidence IDs and review trigger in a private, immutable implementation approval. **No final artifact hash is required at this stage.**

### Approval to Publish — required after A13C implementation

- [ ] Produce and independently approve the private manifest binding the verified source, exact final artifact SHA-256/bytes, approved cell/fields and copy, rights evidence IDs and responsible approvers.
- [ ] Pass exact A12 reconciliation, disclosure and security tests, and production-like deployment/reachability review. Confirm the protected A12 endpoint remains unreachable publicly and Showcase remains zero-fetch.
- [ ] Have the release owner record explicit authorization for this exact release ID/hash and deployment. Name the on-call revocation contact and approve the stop procedure: disable the public release pointer, purge/invalidate caches and CDN, revert if needed, verify public absence, and record withdrawal. Withdrawal or expired rights triggers immediate removal.

Missing rights block **publication-bound implementation** under the accepted policy. Missing, contradictory or withdrawn publication approval keeps **PUBLICATION BLOCKED** and Showcase safe. No release may be inferred from an enabled A12 flag, the accepted report, or a screenshot.

## Owner-authorized local engineering exception — LOCAL ONLY

**Owner decision recorded 2026-11-11 in the task instruction:** local, non-public A13C engineering and testing may proceed before licensing clearance. This permits the fixed crypto TP1 exporter, private preview artifact/manifest, strict reader and disabled-by-default release mode **only in an isolated, loopback-bound local process**. The preview manifest must say `ENGINEERING_PREVIEW`, cannot satisfy publication approval, and must remain outside Git, public assets and review bundles. No provider request, new metric, public endpoint or production flag is authorized. This records the owner's limited authorization only; it does not assert a signature, rights determination, product approval or security approval from another responsible party.

This exception does **not** authorize a final `APPROVED` manifest, public artifact distribution, public-mode activation, deployment, or any real-data exposure beyond the local loopback preview. Verified rights, product/security Approval to Implement for release use, exact artifact reconciliation, independently controlled manifest and separate Approval to Publish remain mandatory. **PUBLICATION BLOCKED** remains in force.

**Additional owner direction recorded 2026-11-11:** the same local-only exception now includes offline engineering and loopback testing of a finite Crypto TP1/TP2/TP3 and Cross-Asset PRIMARY instrument/timeframe artifact from the accepted A10B5/A12 evidence. This expands the private preview only. The proposed first public release remains the single fixed Crypto TP1 cell above; no expanded cell has publication approval.
