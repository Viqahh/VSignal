# VSignal Baseline Evaluation (Phase 8)

Canonical pointer to the Phase 8 research result. Phase 8 is
**research/evaluation, not feature development** — it changes no accepted
contract (`features-v0.1`, `trend-baseline-v0.1`, `risk-v0.1`, `backtest-v0.1`,
migrations `0001`/`0002` are all frozen).

## Where the work lives

- Protocol + code: `services/engine/research/phase8/`
  (`protocol.py`, `dataset_io.py`, `acquire.py`, `benchmark.py`, `analysis.py`,
  `evaluate.py`, `report.py`).
- Tests: `services/engine/tests/phase8/` (42 deterministic tests; no live HTTP).
- Committed evidence: `services/engine/research/phase8/results/`.
- Raw candles: **never committed** (`services/engine/research/phase8/data/`,
  gitignored).

## Frozen evaluation protocol — `baseline-eval-v0.1`

- Official window: `2022-01-01T00:00:00Z` (incl) .. `2026-01-01T00:00:00Z`
  (excl) — four full calendar years, no partial 2026.
- Scope: BINANCE / CRYPTO; BTCUSDT ETHUSDT BNBUSDT SOLUSDT; M15 / H1 / H4.
- Exact expected candles: `M15 = 140256`, `H1 = 35064`, `H4 = 8766` per symbol
  (`184086`); `736344` total. Missing/gapped data is a failure — never filled,
  interpolated, or sourced elsewhere.
- Cost scenarios: `ZERO_COST_DIAGNOSTIC` (0/0/0), `BASE` (10/2/0, ==
  `BACKTEST_V0_1`), `STRESS_MEDIUM` (10/5/2), `STRESS_HIGH` (20/10/5).
- Calendar buckets 2022/2023/2024/2025; sample guardrails
  `MIN_OVERALL_EVALUATED = 100`, `MIN_SUBGROUP_EVALUATED = 30`.
- Naive benchmark `mirror-direction-v0.1`: same opportunities, entry, R,
  horizon, price path and costs; direction reversed and stop/targets mirrored
  around entry. It answers whether the VSignal directional choice beats the
  exact opposite at the same opportunities — **not** whether opportunity
  selection beats random entry.
- Reproducibility identity: `baseline-eval-v0.1` + `phase8-dataset-v1` manifest
  id + four per-symbol Phase 7 `dataset_version`s + frozen
  strategy/feature/risk/backtest versions + frozen protocol.
- Disposition rules (§31/§32 of the prompt) are frozen before results.

## Status: BLOCKED

The official empirical experiment has **not** been completed. Binance Spot
suspended all trading for ~90 minutes on **2023-03-24** and never backfilled the
15-minute klines, leaving a real 5-candle M15 gap (`12:45..13:45Z`) in **all
four** official symbols. The frozen exact-count contract cannot be met and
Phase 8's own rules forbid filling / interpolating / substituting.

No `BASELINE_EVALUATION.{md,json}` with empirical numbers exists. Full blocker
detail, exact command/error, what was completed, and the (protocol-changing,
externally-approved) unblock options are in:

`services/engine/research/phase8/results/DATASET_ACQUISITION_BLOCKED.md`

Phase 8 remains **ACTIVE**; Phase 9 remains **LOCKED**. A negative or blocked
baseline outcome is a valid result — Phase 8 is not required to make
`trend-baseline-v0.1` look profitable.
