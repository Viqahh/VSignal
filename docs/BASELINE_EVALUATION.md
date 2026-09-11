# VSignal Baseline Evaluation (Phase 8)

Canonical pointer to the Phase 8 research result. Phase 8 is
**research/evaluation, not feature development** — it changes no accepted
contract (`features-v0.1`, `trend-baseline-v0.1`, `risk-v0.1`, `backtest-v0.1`,
migrations `0001`/`0002` are all frozen).

## Where the work lives

- Protocol + code: `services/engine/research/phase8/`
  (`protocol.py` [v0.1], `protocol_v0_2.py` [v0.2], `dataset_io.py`, `acquire.py`,
  `acquire_v0_2.py`, `benchmark.py`, `analysis.py`, `leakage.py`, `evaluate.py`,
  `evaluate_v0_2.py`, `report.py`).
- Tests: `services/engine/tests/phase8/` (67 deterministic tests; no live HTTP).
- Committed evidence:
  - v0.1 (BLOCKED): `research/phase8/results/DATASET_ACQUISITION_BLOCKED.md`
  - v0.2: `research/phase8/results/baseline-eval-v0.2/`
- Raw candles: **never committed** (`research/phase8/data/`, gitignored).

## `baseline-eval-v0.1` — BLOCKED (preserved)

Binance externally documented an exchange-wide Spot trading interruption on
2023-03-24; the VSignal acquisition additionally observed a concrete
provider-history discontinuity — Binance never backfilled the 15-minute klines,
so the M15 series has **5 absent kline opens** (`12:45..13:45Z`) for every
official symbol and a truncated pre-gap `12:30Z` M15 candle. The frozen
exact-count contract (`M15 140256` per symbol, `736344` total) cannot be met and
Phase 8 forbids filling / interpolating / substituting. Full blocker detail and
exact command/error: `research/phase8/results/DATASET_ACQUISITION_BLOCKED.md`
(kept verbatim; only the unsourced "duration" phrasing was corrected).

## `baseline-eval-v0.2` — active protocol

External review accepted v0.1 as legitimately BLOCKED and approved a **documented
exchange-halt exclusion with segmented evaluation**:

- **Incident** `BINANCE_SPOT_2023_03_24`; excluded interval
  `[2023-03-24T08:00:00Z, 2023-03-24T16:00:00Z)` — fixed and **H4-aligned** so
  M15/H1/H4 share segment boundaries and no H4 base candle straddles it; a
  protocol rule, not a data-cleaning heuristic. No candle inside it is ever
  supplied to Phase 7.
- **Two official segments**, never concatenated:
  `SEGMENT_A [2022-01-01T00:00:00Z, 2023-03-24T08:00:00Z)` and
  `SEGMENT_B [2023-03-24T16:00:00Z, 2026-01-01T00:00:00Z)`.
- Same outer 2022–2025 window, same Binance provider, unchanged
  `trend-baseline-v0.1` / `risk-v0.1` / `backtest-v0.1` and
  `mirror-direction-v0.1`, unchanged cost scenarios / guardrails / calendar
  buckets / TP gates. `BASELINE_EVALUATION_VERSION = "baseline-eval-v0.2"`;
  dataset identity prefix `phase8-dataset-v2`.
- **Frozen expected *included* counts** per symbol: `M15 140224`
  (42944 + 97280), `H1 35056` (10736 + 24320), `H4 8764` (2684 + 6080);
  `736176` total. The protocol-excluded 8 hours are **not** "missing data".
- Per symbol the accepted Phase 7 `run_backtest()` runs once per segment
  (M15+H1+H4 base, segment-internal lower-timeframe ambiguity data); **eight**
  Phase 7 `dataset_version`s (symbol × segment); trades aggregated
  deterministically (`analysis_open_time, symbol, timeframe, side`).
- **Segment-boundary effects are reported, not hidden**: Phase 3 warm-up
  restarts at SEGMENT_B (`post_incident_warmup_excluded_rows`), and SEGMENT_A
  signals whose holding horizon would cross the incident become
  `INSUFFICIENT_DATA`. Indicator state is never carried across the outage.
- Reproducibility identity: `baseline-eval-v0.2` + `phase8-dataset-v2` manifest
  id + eight per-symbol/segment Phase 7 `dataset_version`s + frozen
  strategy/feature/risk/backtest versions + frozen protocol (incident interval +
  both segment boundaries).

### Harness corrections applied before the official v0.2 run (research code only)

1. Outlier `expectancy_without_top_1pct_positive_trades` removes only
   `min(k, n_positive)` of the **highest positive** net-R observations
   (`k = max(1, ceil(n·0.01))`) — never a loss; equals the base expectancy when
   there are no positives.
2. Every empirical sign / threshold decision is Decimal-exact — no `float(...)`
   in `analysis` / `evaluate` / `report`.
3. One `LeakageEvidence` object (built from the run, including a live frozen-code
   audit vs `faf2569…`) is consumed by **both** the gate/disposition and
   `LEAKAGE_REVIEW.md`. A real leakage-critical FAIL makes `SUPPORTED` and a
   positive overall disposition impossible — no hardcoded Boolean.

## Result — `baseline-eval-v0.2` (completed)

Dataset `phase8-dataset-v2:d219eefa…`; `736176 / 736176` included candles across
24 series (4 symbols × 3 timeframes × 2 segments), no gaps, eight per-symbol/segment
Phase 7 `dataset_version`s. `733800` decision opportunities, `186158` accepted
signals (coverage ≈ `0.254`). Reconciliation: all 33 checks OK. Leakage review:
all 15 items PASS, no FAIL (live frozen-code audit vs `faf2569…` passed).

BASE-cost per policy (all Decimal-exact in the JSON; rounded here):

| TP | evaluated | net expectancy R | net profit factor | max drawdown R | positive-expectancy years |
|---|---|---|---|---|---|
| TP1 (2R) | 186 075 | ≈ **−0.278** | ≈ **0.52** | ≈ 51 759 | 0 / 4 |
| TP2 (3R) | 186 069 | ≈ **−0.275** | ≈ **0.53** | ≈ 51 226 | 0 / 4 |
| TP3 (4R) | 186 069 | ≈ **−0.274** | ≈ **0.54** | ≈ 50 936 | 0 / 4 |

W/L/E counts are identical across all four cost scenarios; net expectancy is
negative for every symbol, every timeframe, every side, and every calendar year
(2022 ≈ −0.22, 2023 ≈ −0.36, 2024 ≈ −0.25, 2025 ≈ −0.28 for TP1); the mirror
benchmark and outlier-trimmed expectancies do not change the sign.

### Research disposition: **NOT_SUPPORTED**

- **TP1 / TP2 / TP3**: `NOT_SUPPORTED` — each has `evaluated_signals >= 100` and
  `BASE net_expectancy_r <= 0` (and `net_profit_factor <= 1`), which is the
  frozen §31 `NOT_SUPPORTED` condition.
- **Overall**: `NOT_SUPPORTED` — all three policies `NOT_SUPPORTED`; no
  leakage-critical failure.

The frozen deterministic baseline `trend-baseline-v0.1` under `backtest-v0.1`
does **not** have historical evidence of positive net expectancy after the
predefined BASE costs over 2022–2025 (excluding the 2023-03-24 incident
interval). This is a valid negative research outcome — Phase 8 is not required to
make the baseline look profitable. It is **not** production readiness, financial
advice, a profitability statement about the future, or calibrated predictive
performance, and it selects **no** TP policy as a production default.

Full evidence: `research/phase8/results/baseline-eval-v0.2/BASELINE_EVALUATION.md`
(human), `.json` (machine), `RUN_MANIFEST.json`, `DATASET_MANIFEST.json`,
`LEAKAGE_REVIEW.md`.

### Post-acceptance correction (D54)

`leakage.py`'s frozen-code audit (leakage item 9, leakage-critical) had a
repo-root path bug that made it report `PASS` unconditionally regardless of
whether the frozen paths actually changed — see
[`docs/DECISIONS.md`](DECISIONS.md) D54. Fixed; the frozen paths genuinely have
not changed since `faf2569c76ed`, so the fix does not change the committed
evidence or the `NOT_SUPPORTED` disposition above.
