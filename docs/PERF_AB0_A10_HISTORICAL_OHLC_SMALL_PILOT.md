# PERF-AB0 — A10 historical evidence + bounded OHLC feasibility pilot

**Status:** documentation / internal evidence handoff only. Source baseline: merged main `92262276b58b2c93e8ae055ff3b3752ddac1d51b`. This is **not** a Win Rate calculation, data acquisition, source-policy change, feature activation, publication approval, or implementation of PERF-WR2B. PRs #38–#40, unmerged when this briefing was written and since merged, remain separate references outside its source baseline.

## Objective and track selection

The owner selected **Option A + a small Option B**, rather than making Monex-Demo historical execution evidence a prerequisite for all performance work.

- **A — reuse accepted historical A10 evidence now:** no duplicate backend/API/dashboard. A12's existing historical performance presentation already implements the accepted read contract and stays gated/default-off under A13. Prepare an **internal evidence interpretation** for supervisor discussion, not a public claim or a replacement for A12.
- **B-small — bounded OHLC-based scenario feasibility only:** assess the feasibility of a separately versioned, clearly named **OHLC barrier-scenario outcome** based on existing historical reference candles. No actual execution fill, bid/ask, commission, slippage, net trading Win Rate, profitability, or performance publication is inferred. The existing A10 sealed report is immutable.

## A — accepted A10 facts to reuse, not recompute

Authoritative source: `docs/A10B5_PRODUCTION_RESULTS.md` and `docs/A10B6_EXTERNAL_REVIEW_PACKET.md`. Evidence class `HISTORICAL_SIMULATED`; window `[2022-01-01T00:00:00Z, 2025-01-01T00:00:00Z)`; reference provider Twelve Data `XAU/USD` Commodity Aggregate, **not** Monex `XAUUSD.m`. For the accepted **METAL** breakdown under `CROSS_ASSET_PRIMARY_TARGET/PRIMARY`:

| Field | Accepted A10 evidence | Interpretation |
| --- | --- | --- |
| TP-vs-SL | **32.7344% (1,974,448 / 6,031,728)** | Target-first among resolved target outcomes only, **not** a broker-fill trading Win Rate |
| Resolution rate | **98.1612% (6,031,728 / 6,144,716)** | Defined settled-population resolution, not data completeness or execution coverage |
| Sample size | **6,031,728 resolved** | Resolution denominator, not a count of filled net-positive trades |
| Outcome exceptions | Expired 109,760; Ambiguous 3,228; Insufficient data 291,786 | Show the distinctions and the accepted population denominator rules |

**Not permitted:** marketing an A10 target rate as 1:2 net trade Win Rate; claiming Monex fills, forward live performance, cost-adjusted profitability, global accuracy, or statistically proven future returns. The accepted metal risk target is 1:2 from `services/engine/app/cross_asset/runtime.py`, not evidence of execution. Do not pool historical and forward, crypto and cross-asset, or distinct policy targets. Always pair TP-vs-SL with Resolution Rate, sample size, evidence-class provenance and time window as specified in `docs/PRODUCT_DECISION_SUPPORT_SPEC.md` §13.1.

**Delivery now:** the facts above are the internal briefing; no new public UI/endpoint or duplicated report code is necessary. A controlled authorized preview can **reuse** existing A12 only after its actual deployment/access boundaries have been verified under A13; otherwise public Showcase remains UI-only without evidence.

## B-small — conservative OHLC feasibility, not real trade evaluation

1. Candidate scope: **XAUUSD M5 only**, within the accepted 2022–2024 historical reference cohort; M1/M15 are excluded **from this small study by scope**, not reclassified ineligible. XAUUSD M30/H1 remain `SEALED / REPLAY_INELIGIBLE / REPLAY_SESSION_CONTINUITY_UNVERIFIED`. Never access protected 2025 internal-test/2026 holdout or regenerate sealed A10 evidence.
2. Proposed question: given an accepted, immutable causal decision with one PRIMARY 1:2 target and OHLC observations, which barrier outcomes can be established without inventing intrabar order? Preserve `TP_HIT`, `SL_HIT`, `AMBIGUOUS`, `INSUFFICIENT_DATA`, `EXPIRED` as distinct; unknown stays unknown. Refer to A10's accepted policy instead of inventing alternate labels.
3. The instrument, source, bar-open/close timestamps, decision availability instant, no-lookahead cut, accepted session calendar, costs **not modelled**, and all omissions must be explicit. OHLC `NEXT_BAR_OPEN` is a **reference**, not broker Ask/Bid fill. Same-bar TP+SL has unknown order absent approved lower-timeframe resolution; bar gaps and incomplete candles fail closed.
4. Output of a later *separately authorized* bounded research read may be an **OHLC scenario target-outcome comparison** with numerator/denominator, resolved/ambiguous/insufficient/excluded counts and provenance. Do **not** name it `net_trade_win_rate` or infer currency PnL. It must not mutate or recompute A10 seals or be published through A12 without a new contract/A13 decision.
5. Before any code/data read: independent owner approval of exact policy and target population; source rights; safe read-only access to the sealed existing artifacts; privacy boundary; whether any statistic beyond accepted A10 offers scientific value. If duplicate of the accepted A10 analysis, **stop** rather than build a second evaluator.

## Acceptance and stop gates

- **This PR:** docs only, no tests or runtime execution claimed. Requires independent review and actual GitHub CI before merge, plus explicit owner approval.
- **Next possible implementation:** an isolated, bounded, offline **read-only** A10 evidence briefing/exporter that consumes accepted A12 evidence contracts (no new metrics), *only if a nonredundant output is identified*. A synthetic, offline B-small contract test is possible, but do not evaluate real historical values or open any UI until approval.
- **PERF-WR2B real execution:** remains independently **BLOCKED** until licensed executable-side historical quotes, venue-specific fill policy and dated costs are audited. A10 OHLC cannot remove this blocker.
