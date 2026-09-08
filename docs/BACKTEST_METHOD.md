# VSignal Backtesting Methodology

Extracted from [`RESEARCH_AND_SYSTEM_SPEC.md`](RESEARCH_AND_SYSTEM_SPEC.md) §15,
§16, §17.

> **Backtesting is planned for Phase 7 and is not implemented in Phase 1.** No
> backtest code, dataset, or metric output exists yet. This document is the
> methodology contract for that phase.

## Signal timing

- Signals are generated from **closed candles only**. Features at decision time
  `t` use data through candle `t` and no later.
- **Execution happens after the signal is observable** — normally the next
  candle's open, plus configured slippage. A candle close is never used for both
  the decision and a fill that pretends to precede that close.

## Time-series integrity

- **Chronological splits** only: `TRAIN → VALIDATION → TEST`. For model
  development, walk-forward evaluation.
- **No random shuffle** of financial time-series observations for final
  evaluation.
- **No lookahead:** no centered rolling windows, no future extrema, no swing
  points that require future confirmation without delaying their availability, no
  normalization using future dataset statistics.

## Trading costs

Configurable, always printed in the backtest report:

- `fee_bps` — per side (research placeholder: 10)
- `slippage_bps` — per side (research placeholder: 2)
- `spread_bps`

These are assumptions, not universal Binance fees. Sensitivity analysis across
multiple cost settings is required before any production performance claim.

## Outcome classification — triple barrier

For a BUY signal: upper barrier = selected target, lower barrier = stop, time
barrier = maximum holding horizon (per trading style: Scalping M15 ≤ 12 bars,
Day Trade H1 ≤ 12 bars, Swing H4 ≤ 30 bars).

- target hit first → **WIN**
- stop hit first → **LOSS**
- neither within the horizon → **EXPIRED**

SELL is symmetric. Separate outcome records may be kept for TP1/2R, TP2/3R,
TP3/4R to compare exit policies.

## Ambiguous candles

If a single candle's high and low span both target and stop, OHLC alone cannot
show which came first. Resolve with a lower-timeframe dataset when available;
otherwise assume the **stop was hit first**. Never silently pick the profitable
ordering.

## Required metrics

Win rate alone is not acceptable. Minimum report output: number of signals;
market exposure / signal coverage; win / loss / expired rate; average R; median
R; gross expectancy; net expectancy after assumed costs; profit factor; maximum
drawdown in R; longest losing streak; results broken down by symbol, by
timeframe, and by BUY/SELL (and by regime when available).

For ML phases, additionally: ROC-AUC, PR-AUC (under class imbalance), log loss,
Brier score, probability calibration, and precision/recall at the actual trading
thresholds.

## Reproducibility

Same `strategy_version` + same `dataset_version` + same configuration must
produce identical results. `backtest_runs` records the strategy version, dataset
version, symbols, timeframes, date range, configuration JSON, and metrics JSON
(spec §23.4).

## Baseline evaluation gate (Phase 8)

Before ML is treated as useful, Phase 8 answers: enough signals to evaluate?
positive expectancy after costs? results concentrated in one symbol/timeframe?
performance across different market periods? drawdown size? driven by a few
outliers? does a naive benchmark do as well? any evidence of leakage? If the
baseline fails, investigate before adding complexity.
