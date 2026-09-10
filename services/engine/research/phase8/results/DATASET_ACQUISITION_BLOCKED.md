# VSignal Phase 8 — Dataset Acquisition BLOCKED

`NON_OFFICIAL_DIAGNOSTIC` — this is not, and does not replace, the official
Phase 8 baseline report. No official `BASELINE_EVALUATION.{md,json}` exists
because the official dataset could not be validated.

## Status

**BLOCKED** — the real Binance Spot historical dataset for the frozen official
window is **not gap-free**, so the exact-count contract in the Phase 8 prompt
(§7: `M15 = 140256` per symbol, `736344` total; §37: "If exact dataset
validation fails, do not continue to an official assessment"; §45: "Fail loudly
on … gaps") cannot be satisfied, and Phase 8's own rules forbid filling,
interpolating, or substituting another source (§8).

Phase 8 remains **ACTIVE** (not `REVIEW_PENDING`). Phase 9 remains **LOCKED**.
No empirical baseline numbers were produced or fabricated.

## Blocker

Binance externally documented an exchange-wide Spot trading interruption on
**2023-03-24** (matching-engine incident); this project has not sourced its exact
duration. Separately and concretely, the VSignal acquisition observed its own
provider-history discontinuity around the incident: Binance never backfilled the
missing 15-minute klines, and the pre-gap M15 candle is truncated. The M15
series therefore has a real 5-candle gap of absent kline opens for **every
official symbol** — a quantity that must not be equated with the outage
duration:

```
BTCUSDT / ETHUSDT / BNBUSDT / SOLUSDT, interval 15m:
  last candle before gap : open 2023-03-24T12:30:00Z, close 2023-03-24T12:39:41.646Z  (truncated by the halt)
  next candle after gap   : open 2023-03-24T14:00:00Z
  missing open times      : 12:45, 13:00, 13:15, 13:30, 13:45  (5 candles)
```

`M15` actual count is `140256 - 5 = 140251` per symbol (`736324` total) — 20
candles short of the frozen expected `736344`. `H1` and `H4` open-time spacing
for that window is intact (Binance emits single rows for the partially-halted
hours), but the `M15` contract cannot be met.

### Exact command and error

```bash
cd services/engine
./.venv/bin/python -m research.phase8.acquire
```

```
ACQUISITION BLOCKED: BTCUSDT M15 chunk 2022-01-01T00:00:00+00:00..2023-04-14T18:00:00+00:00
failed: MarketDataInvalid: gap of 5 missing candle(s) between
2023-03-24T12:30:00+00:00 and 2023-03-24T14:00:00+00:00
```

Direct verification against `GET /api/v3/klines` (no VSignal code):

```
symbol   interval  candles in [2023-03-24T12:00Z, 2023-03-24T16:00Z)   expected
BTCUSDT  15m       12                                                   16   GAP
ETHUSDT  15m       12                                                   16   GAP
BNBUSDT  15m       12                                                   16   GAP
SOLUSDT  15m       12                                                   16   GAP
BTCUSDT  1h        4                                                    4
```

The gap is in the exchange's own history; it is not a defect in the Phase 2
provider or the Phase 8 chunking loop (both correctly refuse to fabricate the
missing candles).

## What was completed

- Full Phase 8 research package `services/engine/research/phase8/`
  (`protocol`, `dataset_io`, `acquire`, `benchmark`, `analysis`, `evaluate`,
  `report`) implementing the frozen `baseline-eval-v0.1` protocol: official
  window, four cost scenarios (`BASE == BACKTEST_V0_1`), calendar buckets,
  sample guardrails, concentration/outlier diagnostics, `mirror-direction-v0.1`
  benchmark, 15-item leakage review, and the JSON/Markdown/RUN_MANIFEST
  generators.
- Deterministic chunked acquisition against the accepted Phase 2
  `MarketDataService` / `BinanceSpotProvider` only — no second provider, no
  API key, fixed `reference_time = 2026-01-01T00:00:00Z`, ≤ 45000 candles per
  call, contiguous non-overlapping chunks, whole-series `validate_sequence`,
  exact-count validation, canonical gzipped-JSONL snapshots hashed over the
  uncompressed bytes, and a deterministic `phase8-dataset-v1` manifest identity.
- Memory-bounded per-symbol evaluation reusing `run_backtest` /
  `resolve_target` / `execute` / `group_metrics` / `canonical_decimal`
  verbatim, with cost re-pricing proven equivalent to a full
  `run_backtest(config=...)` rerun, plus all reconciliation checks (§38).
- 42 deterministic Phase 8 tests (`services/engine/tests/phase8/`), no live
  HTTP; full suite `803 passed`, `ruff` clean.
- Binance Spot reachability confirmed and the gap independently verified.
- Frozen-code audit: no change under `app/features`, `app/signals`, `app/risk`,
  `app/backtest`, or migrations `0001`/`0002`.

## What remains (to unblock)

Any one of the following, decided by external review — none of which Phase 8 may
choose unilaterally, because each changes the frozen protocol:

1. Accept a documented, externally-approved gap exception for the 2023-03-24
   Binance halt (still no fill/interpolation — the 5 M15 candles stay absent and
   the exact-count contract is amended to the observed `736324`). This is a
   protocol change and needs a new `baseline_evaluation_version`.
2. Move the official window to a gap-free interval (also a protocol change / new
   version).
3. Obtain a gap-free official M15 history from an approved authoritative source
   (currently disallowed by §8).

Until one of those is approved, no official Phase 8 baseline assessment can be
made.
