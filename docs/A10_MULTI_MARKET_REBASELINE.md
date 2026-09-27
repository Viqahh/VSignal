# A10 Multi-Market Rebaseline — Design Gate

**A10B3A status: DONE / MERGED.** This document audits the
repository at `afc3ca8fcfd841ff0589314d2c66765af2952119` and records the pure
offline universe/session contract. It does not
change or extend any accepted A10 contract. No replay, dataset acquisition,
provider request, or performance calculation was run. A10 remains
**ACTIVE / NOT COMPLETE**.

**A10B3B status: IMPLEMENTED / LIVE PREFLIGHT COMPLETE / REVIEW PENDING.**
The one controlled old-window pass and its sanitized evidence are recorded in
`docs/A10B3B_HISTORICAL_PREFLIGHT.md`. Cross-assets remain `PARTIAL` or
`UNSUPPORTED`; `historical-dataset-v0.2` remains proposed and not materialized.

**A10B3C status: BLOCKED / PARTIAL MATERIALIZATION.** The exact 36-cell
acquisition/seal implementation and its offline gates are complete. A
checkpointed resumes continued without reacquiring completed prefixes. The
latest run completed AUDUSD M15/M30/H1, then stopped before commit when its
first H4 page exposed a midnight-grid assumption contradicted by the existing
A10B3B `03/07/11/15/19/23 UTC` evidence. One later request showed that a fixed
UTC phase also fails across Sydney DST. The final minimal regression now
validates Twelve Data's documented `Australia/Sydney` exchange-local H4 grid;
an offline hardening pass independently proved the same exchange timezone for
the XAU/USD Commodity Aggregate, covered every 2022–2024 DST transition, and
corrected the final request bound so a DST-shifted H4 open cannot be omitted.
No further live request was made and the external checkpoint was untouched.
Cumulative Twelve Data activity is 423
attempts / 419 checkpointed successes, with five cells complete and 1,464,569
committed external bars. No series/composite hash was accepted, no cross-asset
cell became replay-eligible, and FMP/Massive were not called. See
`docs/A10B3C_CROSS_ASSET_DATASET.md`.

## 1. Accepted state versus proposed extension

### Accepted existing contract

- A10A is `DONE / ACCEPTED`: `historical-evaluation-v0.2`, causal Stage A/B/C,
  `NEXT_BAR_OPEN`, opportunity identity/population, exact denominator rules,
  `HISTORICAL_SIMULATED`, and historical NEWS `UNSUPPORTED` are frozen.
- A10B1 is `DONE / ACCEPTED`: `historical-outcome-policy-v0.2`, all seven
  timeframes, first-class `AMBIGUOUS`, and lower-timeframe/partial-horizon
  outcome resolution are implemented.
- A10B2 is `DONE / ACCEPTED`: immutable `historical-dataset-v0.1` exists with
  28/28 Binance Spot crypto series, 8,342,336 candles, and hash
  `ff6c2b59af56f795953eeaf245a0f93dcdf8a6734e8fc9354163a2cb11706df7`.
- No historical replay or accepted historical performance result exists.

### New proposed extension

The multi-market extension is not accepted merely because live/runtime OHLC
was verified. The following identities are proposed, not frozen:

- `historical-dataset-v0.2` — a composite multi-market dataset that references
  the accepted crypto dataset immutably and adds independently sealed
  cross-asset series.
- `historical-evaluation-v0.3` — required because the accepted v0.2 evaluation
  universe, session model, risk provenance, and target shape are crypto-only.
- Keep `historical-outcome-policy-v0.2` only if the existing resolver remains
  byte-for-byte semantically unchanged; any barrier-policy change requires a
  new outcome-policy version.

These names remain **NEW / PROPOSED** until external review accepts them.

## 2. Exact accepted crypto dataset

Manifest identity:

| Field | Accepted value |
| --- | --- |
| Dataset version | `historical-dataset-v0.1` |
| Provider identity | `BINANCE_SPOT_PUBLIC_KLINES` |
| Window | `[2022-01-01T00:00:00Z, 2025-01-01T00:00:00Z)` |
| Series | 28 |
| Candles | 8,342,336 |
| Canonical hash | `ff6c2b59af56f795953eeaf245a0f93dcdf8a6734e8fc9354163a2cb11706df7` |
| Sidecar authority | Audit metadata only; provider-free two-pass verification is authoritative |

All series use the same provider and window:

| Symbol | TF | Candles | First open (UTC) | Last open (UTC) |
| --- | --- | ---: | --- | --- |
| BNBUSDT | M1 | 1,578,160 | 2022-01-01 00:00 | 2024-12-31 23:59 |
| BNBUSDT | M5 | 315,632 | 2022-01-01 00:00 | 2024-12-31 23:55 |
| BNBUSDT | M15 | 105,211 | 2022-01-01 00:00 | 2024-12-31 23:45 |
| BNBUSDT | M30 | 52,606 | 2022-01-01 00:00 | 2024-12-31 23:30 |
| BNBUSDT | H1 | 26,303 | 2022-01-01 00:00 | 2024-12-31 23:00 |
| BNBUSDT | H4 | 6,576 | 2022-01-01 00:00 | 2024-12-31 20:00 |
| BNBUSDT | D1 | 1,096 | 2022-01-01 00:00 | 2024-12-31 00:00 |
| BTCUSDT | M1 | 1,578,160 | 2022-01-01 00:00 | 2024-12-31 23:59 |
| BTCUSDT | M5 | 315,632 | 2022-01-01 00:00 | 2024-12-31 23:55 |
| BTCUSDT | M15 | 105,211 | 2022-01-01 00:00 | 2024-12-31 23:45 |
| BTCUSDT | M30 | 52,606 | 2022-01-01 00:00 | 2024-12-31 23:30 |
| BTCUSDT | H1 | 26,303 | 2022-01-01 00:00 | 2024-12-31 23:00 |
| BTCUSDT | H4 | 6,576 | 2022-01-01 00:00 | 2024-12-31 20:00 |
| BTCUSDT | D1 | 1,096 | 2022-01-01 00:00 | 2024-12-31 00:00 |
| ETHUSDT | M1 | 1,578,160 | 2022-01-01 00:00 | 2024-12-31 23:59 |
| ETHUSDT | M5 | 315,632 | 2022-01-01 00:00 | 2024-12-31 23:55 |
| ETHUSDT | M15 | 105,211 | 2022-01-01 00:00 | 2024-12-31 23:45 |
| ETHUSDT | M30 | 52,606 | 2022-01-01 00:00 | 2024-12-31 23:30 |
| ETHUSDT | H1 | 26,303 | 2022-01-01 00:00 | 2024-12-31 23:00 |
| ETHUSDT | H4 | 6,576 | 2022-01-01 00:00 | 2024-12-31 20:00 |
| ETHUSDT | D1 | 1,096 | 2022-01-01 00:00 | 2024-12-31 00:00 |
| SOLUSDT | M1 | 1,578,160 | 2022-01-01 00:00 | 2024-12-31 23:59 |
| SOLUSDT | M5 | 315,632 | 2022-01-01 00:00 | 2024-12-31 23:55 |
| SOLUSDT | M15 | 105,211 | 2022-01-01 00:00 | 2024-12-31 23:45 |
| SOLUSDT | M30 | 52,606 | 2022-01-01 00:00 | 2024-12-31 23:30 |
| SOLUSDT | H1 | 26,303 | 2022-01-01 00:00 | 2024-12-31 23:00 |
| SOLUSDT | H4 | 6,576 | 2022-01-01 00:00 | 2024-12-31 20:00 |
| SOLUSDT | D1 | 1,096 | 2022-01-01 00:00 | 2024-12-31 00:00 |

The 20 accepted gap records are the documented 2023-03-24 Binance Spot
interruption; no bar was filled or synthesized.

## 3. Current cross-asset capability audit

Runtime verification proves genuine recent OHLC shape for the exact listed
cells. It does **not** prove that the provider exposes the full A10 window, a
stable historical pagination contract, or a session-complete archive.

| Canonical instrument | Provider | Data kind | Runtime-verified OHLC TFs | Historical A10 range | Session/calendar | Volume |
| --- | --- | --- | --- | --- | --- | --- |
| EURUSD | Twelve Data | OHLC | M1/M5/M15/M30/H1/H4/D1 | Unproven | Spot-FX calendar not frozen | None; no consolidated exchange volume |
| GBPUSD | Twelve Data | OHLC | M1/M5/M15/M30/H1/H4/D1 | Unproven | Spot-FX calendar not frozen | None |
| USDJPY | Twelve Data | OHLC | M1/M5/M15/M30/H1/H4/D1 | Unproven | Spot-FX calendar not frozen | None |
| AUDUSD | Twelve Data | OHLC | M1/M5/M15/M30/H1/H4/D1 | Unproven | Spot-FX calendar not frozen | None |
| XAUUSD | Twelve Data; Massive D1 | OHLC | M1/M5/M15/M30/H1/H4; D1 | Unproven | Spot-metal calendar not frozen; D1 date-keyed | None |
| XAGUSD | Massive | OHLC; Alpha daily reference also exists | M1/M5/M15/M30/H1/H4/D1 | Unproven; Massive runtime adapter requests only a rolling 180-day range | Spot-metal calendar not frozen; D1 date-keyed | None |
| WTIUSD | Alpha Vantage | `DAILY_REFERENCE` only | None | Not OHLC | Reference publication dates only | None |
| BRENTUSD | Alpha Vantage | `DAILY_REFERENCE` only | None | Not OHLC | Reference publication dates only | None |
| SPX | FMP | Date-keyed D1 OHLC | D1 | Full endpoint exists, but the A10 window/completeness is unproven | US cash-index session calendar not frozen | None |
| DJI | FMP | Date-keyed D1 OHLC | D1 | Full endpoint exists, but the A10 window/completeness is unproven | US cash-index session calendar not frozen | None |
| NDX | Massive | OHLC | M1/M5/M15/M30/H1/H4/D1 | Unproven; runtime adapter requests only a rolling 180-day range | US cash-index timezone/DST/holidays not frozen; D1 date-keyed | None |
| DAX40 | None | Unavailable | None | Unavailable | Not applicable | Unknown |

No runtime adapter is currently a production historical-acquisition contract:
Twelve Data is capped to a recent `outputsize`, Massive uses a rolling 180-day
request, and FMP D1 has not been sealed against the A10 window. Runtime
capability evidence therefore cannot be copied into a historical manifest.

## 4. Proposed historical universe classification

| Class | Instrument | Classification now | Exact candidate cells | Reason |
| --- | --- | --- | --- | --- |
| Crypto | BTCUSDT/ETHUSDT/BNBUSDT/SOLUSDT | **ELIGIBLE** | M1/M5/M15/M30/H1/H4/D1 | Accepted immutable dataset and hash exist |
| Forex | EURUSD/GBPUSD/USDJPY/AUDUSD | **PARTIAL / NOT YET REPLAY-ELIGIBLE** | M1/M5/M15/M30/H1/H4/D1 | Genuine OHLC verified, historical window/session coverage unproven |
| Metals | XAUUSD | **PARTIAL / NOT YET REPLAY-ELIGIBLE** | M1/M5/M15/M30/H1/H4/D1 | Genuine OHLC verified across two providers, historical range/calendar unproven |
| Metals | XAGUSD | **PARTIAL / NOT YET REPLAY-ELIGIBLE** | M1/M5/M15/M30/H1/H4/D1 | Genuine OHLC verified, historical range/calendar unproven |
| Indices | SPX/DJI | **PARTIAL / NOT YET REPLAY-ELIGIBLE** | D1 only | Genuine date-keyed D1 OHLC verified, 2022–2024 completeness/calendar unproven |
| Indices | NDX | **PARTIAL / NOT YET REPLAY-ELIGIBLE** | M1/M5/M15/M30/H1/H4/D1 | Genuine OHLC verified, historical range/calendar unproven |
| Energy | WTIUSD/BRENTUSD | **UNSUPPORTED** | None | Daily reference values are not OHLC |
| Index | DAX40 | **UNSUPPORTED** | None | No accepted canonical OHLC capability |

“Candidate cells” are the only cells a later historical preflight may test.
They are not replay eligibility. A cell becomes eligible only after a new
historical dataset pass verifies its exact canonical identity, window, session
coverage, gaps, hash, and acquisition provenance.

## 5. Session and calendar boundary

Add a small, pure, versioned `MarketSessionPolicy` boundary. It answers whether
an expected bar/session key is open, closed, or unknown; it never creates a
bar.

- **Crypto:** continuous 24/7 UTC grid. Every absent on-grid bar is a gap.
- **Spot FX / metals:** provider-specific weekday session with explicit weekly
  close/reopen, provider daily rollover, holidays, and any documented
  exceptional closures. The live runtime's broad weekend freshness allowance
  is not a historical calendar and must not be reused as one.
- **Cash indices:** bind each instrument to a named, versioned exchange/session
  calendar, market timezone, DST rules, holidays, and early closes. D1 uses
  expected session dates; intraday uses expected opens within each session.

Verification compares observed keys with keys generated by the bound policy:

- an absent key outside an expected session is `EXPECTED_MARKET_CLOSURE` and
  is not a data gap;
- an absent expected in-session key is `MISSING_DATA_GAP` and is recorded;
- an unknown calendar interval fails closed and prevents sealing;
- no missing bar is filled, interpolated, carried forward, or synthesized.

`NEXT_BAR_OPEN` means the next observed, verified bar in the next eligible
session. A Friday FX decision may enter at the first genuine post-weekend bar;
an invented weekend bar is impossible. If the expected next-session bar is
missing, Stage B is `REFERENCE_ENTRY_UNAVAILABLE`, not shifted silently to a
later bar.

The policy belongs in `app.historical_evaluation`, not live adapters. Dataset
verification binds and applies it; replay consumes only sealed observed bars
and the manifest's session-policy identity.

## 6. Dataset v0.2 recommendation

Use immutable references rather than duplicating 3.1 GiB:

1. Keep `historical-dataset-v0.1` and every crypto byte unchanged.
2. Materialize cross-asset series under a separate external root.
3. Seal each source/series through bounded-memory two-pass verification.
4. Build a canonical `historical-dataset-v0.2` composite manifest containing
   the accepted v0.1 version/hash reference plus the new cross-asset manifests.
5. On every replay, re-verify the referenced v0.1 hash and each cross-asset
   hash before accepting the composite identity.

The v0.2 manifest must bind: version, half-open evaluation window, canonical
instrument, asset class, timeframe, provider/source identity, genuine data
kind, candle count, first/last key, market timezone, session-policy/calendar
identity and version, expected-session count, closure count, actual gap records,
canonical series hash, acquisition provenance, and exact capability-evidence
version. Absolute machine paths are operational metadata and never identity.

## 7. Cross-asset signal and calibration boundary

The current live cross-asset policy is independent, deterministic
`cross-asset-analysis-v0.1` / `cross-asset-features-v0.1` /
`cross-asset-risk-v0.1`. It does not import crypto feature, signal, AUTO-router,
or risk thresholds. It currently uses:

- MA20/MA50, MA slope, momentum, RSI-style, volatility, drawdown, z-score,
  and OHLC-only ATR/prior-range features;
- an independent deterministic AUTO selector;
- score thresholds of `>= 3` BUY and `<= -3` SELL;
- asset-class ATR risk multipliers and one take-profit;
- the latest observed close as the live reference entry.

These are deterministic heuristics, not independently historically calibrated
cross-asset policies. The policy may be evaluated as-is only as a frozen-policy
measurement, with that limitation stated. A10 must not tune it on the same data
and then describe the result as unbiased.

A separate calibration slice is **not required** to measure the current frozen
policy. It **is required before any retuning**. Such a slice must predeclare
non-overlapping temporal TRAIN/CALIBRATION, VALIDATION, and sealed FINAL
HOLDOUT partitions, version every changed policy, and evaluate the final policy
once on holdout. It may not touch the protected 2025/2026 research artifacts.

Full replay cannot begin as-is. First freeze and test a public replay seam that
preserves the current feature/signal/AUTO result at Stage A, then applies the
accepted historical `NEXT_BAR_OPEN` only at Stage B. The live endpoint remains
unchanged. Because cross-asset risk defines one target while accepted crypto
`risk-v0.3` defines TP1/TP2/TP3, `historical-evaluation-v0.3` must report target
policy/version explicitly: crypto keeps all three; cross-assets report only
their genuine primary target. No TP2/TP3 may be fabricated.

## 8. Replay architecture and causal guarantees

For each sealed eligible series, in canonical order:

```
closed observed prefix through candle k
  -> features
  -> requested strategy / deterministic AUTO select-once
  -> immutable Stage-A decision snapshot
  -> next genuine eligible-session bar open only
  -> Stage-B risk decision
  -> future-only outcome resolver
  -> HistoricalObservation
  -> streaming aggregation/report
```

Hard guarantees:

- Stage A sees only observations at or before `k`; prefix invariance is tested.
- Stage B receives the immutable Stage-A snapshot plus only the next eligible
  observed bar's open.
- Later OHLC/volume cannot alter features, strategy/AUTO, direction, strength,
  entry creation, or risk geometry.
- Stage C alone consumes future bars, using the accepted resolver and genuine
  finer-timeframe evidence where available.
- Session closures are skipped by policy; in-session gaps fail closed and are
  never treated as closures.
- NEWS remains `HISTORICAL_NEWS_UNSUPPORTED`.
- Every observation binds dataset/composite hash, source series hash, session
  policy, feature/strategy/risk/router/outcome/evaluation versions.

Execution is provider-free after materialization, streaming and bounded-memory.
Use deterministic shards keyed by
`(dataset_hash, instrument, timeframe, UTC calendar year)`; each completed
shard is atomically sealed with selection/version identity, observation count,
and content hash. Resume verifies and skips only exact completed shards.
Aggregation streams sealed shards and fails if counts/hashes/reconciliation do
not match. Interruption therefore loses at most the active shard, not the run.

## 9. Metrics and report contract

Preserve the accepted meanings and equations:

- opportunity and decision-opportunity counts;
- BUY, SELL, strategy `NO_TRADE`, risk rejected, risk/reference unavailable;
- outcome eligible; TP first, SL first, `AMBIGUOUS`, `EXPIRED`, and
  `INSUFFICIENT_DATA`;
- `Signal Coverage = outcome_eligible / total_candidate_opportunities`;
- `TP-vs-SL = tp_hits / (tp_hits + sl_hits)`, always paired with sample size;
- zero denominator is `null`, never zero or 100%;
- all accepted reconciliation equations must hold exactly.

Break down by asset class, instrument, timeframe, trading style, requested
strategy, selected strategy/AUTO result, direction, target policy/level, and
UTC date window. Never collapse crypto and cross-asset populations into one
“VSignal accuracy” number. Cross-asset primary-target results and crypto
TP1/TP2/TP3 remain distinct unless a future accepted contract proves them
comparable.

## 10. Proposed slice plan

All identifiers below are **NEW / PROPOSED**, because no post-A10B2 slice name
was previously accepted.

1. **A10B3A — Multi-Market Universe + Session Contract.** Pure domain,
   calendar/session classification, composite-manifest contract, and offline
   tests. No provider call or replay.
2. **A10B3B — Historical Capability Preflight.** Exact old-window requests for
   runtime-verified OHLC cells only; stop on quota/entitlement. External review
   decides the eligible matrix.
3. **A10B3C — Cross-Asset Acquisition + Dataset v0.2 Seal.** Restartable,
   bounded acquisition; two-pass verification; immutable v0.1 reference.
4. **A10B4 — Multi-Market Replay Core.** Public cross-asset replay seam,
   Stage-A parity/prefix tests, Stage-B `NEXT_BAR_OPEN`, provider-free shard
   checkpoints, and a tiny deterministic fixture proof only.
5. **A10B5 — Full Replay + Aggregation.** Run only after dataset/replay external
   acceptance; produce observation shards and deterministic report core.
6. **A10B6 — External Review + Acceptance.** Reconciliation, claim-boundary,
   reproducibility, and acceptance gate. A10 remains incomplete until then.

### Implemented first slice

Proposed **A10B3A** is implemented through the following minimal surface:

- add `services/engine/app/historical_evaluation/sessions.py`;
- add `services/engine/app/historical_evaluation/multimarket.py`;
- update `services/engine/app/historical_evaluation/__init__.py` exports;
- add `services/engine/tests/historical_evaluation/test_sessions.py`;
- add `services/engine/tests/historical_evaluation/test_multimarket.py`;
- update this design document and the minimum current-status pointer.

Do not edit accepted `dataset.py`, `outcomes.py`, v0.1 persistence/data, live
cross-asset runtime, providers, strategies, or protected research in A10B3A.
The session classifier consumes only market/session metadata, timeframe, and a
date or aware UTC timestamp. Non-crypto rollover, holiday, early-close, and
in-session decisions remain `UNVERIFIED_SESSION_POLICY` unless a future
accepted calendar supplies an explicit open/closed answer. Cross-assets remain
`PARTIAL` or `UNSUPPORTED`; no runtime evidence is promoted into historical
replay eligibility.

## 11. Future provider request budget

No request is authorized by this design task. A later A10B3B preflight is
required because historical range is unproven. Maximum new requests: **51**,
sequential, no retries, one earliest-window request per exact candidate cell:

- Twelve Data: 34 (four FX x seven timeframes, plus XAUUSD x six intraday
  timeframes);
- Massive: 15 (XAUUSD D1, XAGUSD x seven, NDX x seven);
- FMP: 2 (SPX D1, DJI D1).

Existing recent runtime evidence supplies the other end of the range. Stop a
provider immediately at auth, quota, entitlement, or paid-plan boundary. A
successful oldest-window sample remains preflight evidence only; full
materialization and session-aware verification establish dataset eligibility.

## 12. Status drift found, not corrected here

- `docs/ROADMAP.md` still contains an older sentence that A10 runtime code does
  not exist, although A10B1 and A10B2 are accepted.
- `CURRENT_PHASE.md` and `docs/ROADMAP.md` contain transitional wording calling
  A10B2 `ACTIVE / IMPLEMENTATION` before later text correctly marks it complete.
- Earlier D163A/D163B/D163C status paragraphs retain pending labels superseded
  by later accepted/implemented lineage.
- The older cross-asset roadmap row still describes a foundation with no
  signal and unresolved indices, while D163B/D163F/D163F.1 added runtime and
  verified SPX/DJI/NDX capabilities.

These are documentation-consistency debts, not authority to rewrite accepted
history. Reconcile them in the first accepted status closeout, preserving the
original milestone chronology.

## 13. This gate's negative evidence

- Provider requests: 0.
- Dataset files read or modified: 0; repository documentation/code evidence
  only.
- Dataset downloads/materialization: 0.
- Historical replay opportunities evaluated: 0.
- Performance, win-rate, Signal Coverage, accuracy, or profitability figures
  generated: 0.
- Accepted crypto artifacts modified: none.
- Protected research/holdout artifacts accessed or modified: none.
