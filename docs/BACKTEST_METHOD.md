# VSignal Backtesting Methodology

Extracted from [`RESEARCH_AND_SYSTEM_SPEC.md`](RESEARCH_AND_SYSTEM_SPEC.md) §15,
§16, §17, and frozen by **Phase 7** as `backtest-v0.1`.

> **Implemented in Phase 7** — `app/backtest/`, pure and deterministic, plus the
> `backtest_runs` summary table (Alembic `0002_phase7_backtest_runs`). Phase 7
> reports **mechanics and metrics only**; it draws no profitability or
> readiness conclusion — that is Phase 8.

Public API:

```python
from app.backtest import run_backtest, BACKTEST_V0_1

report = run_backtest(datasets, base_series=None, config=BACKTEST_V0_1)
```

`datasets` is a `Mapping[tuple[symbol, timeframe], Sequence[Candle]]`. No network
runs inside the engine. Supported keys: `BTCUSDT ETHUSDT BNBUSDT SOLUSDT`
× `M15 H1 H4`.

### Base series vs auxiliary lower-timeframe data

`base_series` is the explicit, deterministic selection of which
`(symbol, timeframe)` series **generate signals** — decision opportunities,
counters, `BacktestTrade`s, TP1/TP2/TP3 metrics, symbol/timeframe/side
breakdowns, and the reported `symbols` / `timeframes` / `start_date` /
`end_date`.

- `base_series = None` (default): every supplied series is a base series
  (backward compatible).
- `base_series` supplied: must be non-empty, canonical `(symbol, timeframe)`
  keys, no duplicates, every key present in `datasets`; used in canonical sorted
  order. Anything else in `datasets` is **auxiliary**.

An **auxiliary** series (e.g. `BTCUSDT M15` supplied alongside a selected
`BTCUSDT H4` base) is still fully validated and still included in
`dataset_version`, and it remains available to ambiguity resolution — but it
generates no signals, no counters, no trades, no breakdowns, and never widens
the reported base scope. An auxiliary lower-timeframe series can never affect a
higher-timeframe Phase 3/4/5 decision.

The selected base-series keys are recorded in the pure report
(`report.base_series`) and in `backtest_runs.configuration_json["base_series"]`.

## Frozen algorithm identifiers

```text
backtest_version = "backtest-v0.1"
entry_policy     = "NEXT_BAR_OPEN"
ambiguity_policy = "LOWER_TIMEFRAME_THEN_SL_FIRST"
```

Changing an algorithmic rule requires a new `backtest_version`. Cost values are
configurable and recorded in every report, so changing only a cost does not.

## Signal timing

- Decision uses **closed candle `t`**. Phase 3 features use data through `t` and
  no later. Warm-up rows (`is_ready == False`) are not decision opportunities.
- Phase 3 → Phase 4 → Phase 5 are **reused verbatim** (`calculate_features`,
  `evaluate_signal`, `evaluate_risk`). No formula is re-implemented in Phase 7.
- **Execution is after the signal is observable**: reference entry =
  `Candle[t+1].open`. The decision-candle close is never the entry. A directional
  signal with no `Candle[t+1]` is counted as `incomplete_signal_entries` and
  produces no fill.
- Phase 5 receives that exact next-bar open as its entry price and produces the
  theoretical stop / R / TP1(2R) / TP2(3R) / TP3(4R) geometry. Phase 7 never
  moves those barriers for costs.

## Dataset validation

Every supplied series is validated (Phase 2 rules reused): non-empty, canonical
`symbol`/`timeframe`, `BINANCE`/`CRYPTO`, each candle matches its key,
`is_closed`, UTC-aware open/close, relational OHLC, non-negative volume/trades,
strictly chronological, no duplicates, no gaps, exact interval spacing.

Phase 7 additionally hardens the numeric and timing boundary **before** any
relational comparison or feature math:

- `open`, `high`, `low`, `close` — must be a **finite** `Decimal`, strictly `> 0`;
- `volume`, `quote_volume` — must be a **finite** `Decimal`, `>= 0`
  (a Decimal `NaN` / `Infinity` never leaks as `decimal.InvalidOperation`);
- `close_time` must equal the canonical Binance shape
  `open_time + TIMEFRAME_SECONDS[timeframe] - 1ms`, so a malformed close
  timestamp cannot shift expiry / horizon behaviour even when open times are one
  interval apart.

Nothing is sorted, filled, deduplicated, fabricated, or repaired — a violation
is a typed `BacktestInputError`.

## Dataset version

```text
vsignal-dataset-v1:<64 lowercase hex>
```

SHA-256 over **all** supplied series (base and auxiliary) in deterministic order
(`symbol ASC`, `timeframe ASC`, `open_time ASC`) of the fields `provider, market,
symbol, timeframe, open_time, close_time, open, high, low, close, volume,
quote_volume, trade_count, is_closed`. `fetched_at` is **excluded**.

UTC timestamps and Decimal values are canonicalised. Decimal canonicalisation is
**context-independent**: it renders the exact fixed-point value from
`Decimal.as_tuple()` (never `normalize()` or any context-rounding operation),
strips only insignificant trailing fractional zeros, and maps signed zero to
`"0"`. So `100`, `100.0`, `100.000` and `1E+2` all serialise to `"100"`; a
Decimal with more than 28 significant digits is preserved exactly; and the
ambient `decimal` context precision cannot change the hash. Input dict order and
re-fetches do not change the hash; a change to any hashed market-data field does.
The same canonical policy is used for persisted `BacktestConfig` Decimal strings
and persisted Decimal metrics. A literal golden dataset hash is pinned in the
test suite to catch accidental hash-contract changes.

### Run identity

```text
same dataset_version
+ same base-series scope        (report.base_series)
+ same BacktestConfig
+ same frozen pipeline versions (strategy / feature / risk)
⇒ same BacktestReport
```

Frozen models compare by value; base-series selection is never hidden outside
persisted run metadata.

## Trading costs

`BacktestConfig` — Decimal only, finite, `>= 0`, `fee_bps < 10000`,
`slippage_bps + spread_bps/2 < 10000`. Frozen research placeholders:

```text
fee_bps      = 10   # per side
slippage_bps = 2    # per side
spread_bps   = 0    # OHLC history has no bid/ask
```

Every report exposes the exact assumptions used. Both a **gross** (pre-cost) and
a **net** (post-cost) result are computed per target:

```text
BPS = 10000
adverse_rate = (spread_bps / 2) / BPS + slippage_bps / BPS
fee_rate     = fee_bps / BPS
```

BUY:

```text
entry_fill = reference_entry * (1 + adverse_rate)
exit_fill  = exit_reference  * (1 - adverse_rate)
fee_cost   = entry_fill * fee_rate + exit_fill * fee_rate
gross_pnl  = exit_reference - reference_entry
net_pnl    = exit_fill - entry_fill - fee_cost
```

SELL mirrors it (`1 - adverse_rate` on entry, `1 + adverse_rate` on exit,
`gross_pnl = reference_entry - exit_reference`, `net_pnl = entry_fill -
exit_fill - fee_cost`). Then `gross_r = gross_pnl / risk_distance`,
`net_r = net_pnl / risk_distance`. All arithmetic is Decimal; a zero-cost config
gives `net_r == gross_r`.

## Outcome classification — triple barrier

Every accepted trade is evaluated **separately** for TP1 (2R), TP2 (3R), TP3
(4R). Holding horizon = candles with `close_time <= risk.expires_at`
(M15/H1/H4 → 12/12/30 bars). For each policy: target first → **WIN**, stop first
→ **LOSS**, neither through the full horizon → **EXPIRED** (exit at the final
horizon candle close). `INSUFFICIENT_DATA` is used **only** when the dataset ends
before the horizon is fully covered — a truncated dataset is never `EXPIRED` —
and is excluded from every evaluated denominator.

### Per-candle barrier logic (open first)

For each horizon candle, the **open** is processed before the range:

- BUY: `open <= stop` → LOSS at `open` (`STOP_GAP`); `open >= target` → WIN at
  `target` (`TARGET_GAP_CAPPED`); else `target_hit = high >= target`,
  `stop_hit = low <= stop`.
- SELL mirrors it (`open >= stop` → LOSS; `open <= target` → WIN; else
  `target_hit = low <= target`, `stop_hit = high >= stop`).
- target only → WIN at target (`TARGET_INTRABAR`); stop only → LOSS at stop
  (`STOP_INTRABAR`); neither → next candle; both → ambiguity policy.

Favorable target gaps are **capped at the target price**; adverse stop gaps use
the candle **open** and may be worse than −1R. All equality boundaries are
inclusive. A barrier on the final horizon candle wins over expiry; a barrier
after `expires_at` does not count.

### Outcome timestamps (`occurred_at`)

- **Gap** outcomes — `STOP_GAP`, `TARGET_GAP_CAPPED` — are observable at the
  open, so `occurred_at = candle.open_time`.
- **Intrabar / fallback** outcomes — `TARGET_INTRABAR`, `STOP_INTRABAR`,
  `AMBIGUOUS_SL_FIRST` — carry the deterministic `occurred_at = candle.close_time`.
- `TIME_EXPIRED` uses the final horizon candle's `close_time`;
  `INSUFFICIENT_DATA` has no `occurred_at`.
- For a lower-timeframe resolution the timestamp comes from the resolving
  **lower** candle: its `open_time` for a lower gap, its `close_time` for a
  lower intrabar touch.

Exit prices and classifications are unchanged by this convention.

## Ambiguous candles

If one candle's range spans both target and stop, OHLC cannot show the order.
Frozen policy `LOWER_TIMEFRAME_THEN_SL_FIRST`:

- Lower-timeframe hierarchy: `H4 → complete M15, else complete H1`;
  `H1 → complete M15`; `M15 → none`. This mapping is a module-level
  `MappingProxyType` over immutable tuples — genuinely read-only, part of frozen
  `backtest-v0.1`, with no registry, runtime configuration, or environment
  override; a caller cannot reassign or delete an entry.
- A lower series may be used only if it is **temporally complete** *and*
  **price-consistent** with the ambiguous candle:
  - temporal: first lower `open_time == base.open_time`, final lower
    `close_time == base.close_time`, contiguous, every lower candle contained,
    exact expected bar count;
  - price (exact `Decimal` equality, no volume aggregation):
    `lower[0].open == base.open`, `lower[-1].close == base.close`,
    `max(lower.high) == base.high`, `min(lower.low) == base.low`.
  Partial, misaligned, or OHLC-inconsistent lower data is **never** used — and a
  single inconsistent base candle never fails the whole backtest.
- If a temporally-complete lower timeframe is not price-consistent, resolution
  falls through to the next configured lower-timeframe preference
  (`H4 → M15 then H1`; `H1 → M15`), and otherwise to `AMBIGUOUS_SL_FIRST`.
- Consistent complete lower candles are scanned with the same open-first logic
  (including the gap-timestamp convention). A lower candle that is itself
  ambiguous, or the absence of consistent complete lower data, → **stop wins**.
- Resolution codes: `TARGET_INTRABAR`, `STOP_INTRABAR`, `TARGET_GAP_CAPPED`,
  `STOP_GAP`, `LOWER_TIMEFRAME_TARGET`, `LOWER_TIMEFRAME_STOP`,
  `AMBIGUOUS_SL_FIRST`, `TIME_EXPIRED`, `INSUFFICIENT_DATA`.
- Lower-timeframe data affects **only** future outcome order — never
  higher-timeframe features, signal score, or risk geometry.

## No lookahead

- No centered windows, no future extrema, no future dataset statistics (Phase 3
  guarantee, carried through).
- Future market data may change a Phase 7 **outcome**; it must never change the
  historical `FeatureRow` / `SignalDecision` / `RiskDecision`. Enforced by
  `tests/backtest/test_no_lookahead.py` (mutate candles strictly after the
  decision and entry, recompute, assert the decision is byte-for-byte identical).

## Required metrics

Per target policy (TP1 / TP2 / TP3), over evaluated trades
(`INSUFFICIENT_DATA` excluded):

```text
evaluated_signals, wins, losses, expired, insufficient_data
win_rate, loss_rate, expired_rate
average_gross_r, median_gross_r, average_net_r, median_net_r
gross_expectancy_r, net_expectancy_r          # mean R per evaluated signal
gross_profit_factor, net_profit_factor        # +sum / |−sum|; None if no losses
maximum_drawdown_r                            # running peak − cumulative net R
longest_losing_streak                         # longest run of net_r < 0
```

`wins + losses + expired == evaluated_signals`. Profit factor is `None` (never
`Infinity`) when there are no evaluated trades or no losses. Maximum drawdown is
**signal-level** cumulative net R, not account capital.

Report counters: `decision_opportunities`, `phase4_no_trade`,
`phase4_directional_candidates`, `phase5_no_trade`, `accepted_signals`,
`incomplete_signal_entries`; `signal_coverage = accepted_signals /
decision_opportunities` (None if the denominator is 0) — this is coverage, not
capital exposure.

## Breakdowns

For each TP policy, the same core counts / expectancy by **symbol**, by
**timeframe**, and by **side**, in canonical deterministic order. Each
breakdown's evaluated counts reconcile to the overall evaluated count. No
market-regime breakdown yet (Phase 8).

## Deterministic ordering

Accepted trades are sorted by `analysis_open_time ASC, symbol ASC,
timeframe ASC, side ASC`. Input mapping order never changes the output.

## Reproducibility

Run identity = `dataset_version` + `base_series` scope + `BacktestConfig` +
frozen pipeline versions ⇒ identical `BacktestReport`. `backtest_runs` records
`backtest_version`, `strategy_version`, `feature_version`, `risk_version`,
`dataset_version`, sorted `symbols` / `timeframes`, historical `start_date` /
`end_date`, the canonical configuration JSON (cost assumptions + policy
identifiers + `base_series` selection), and a compact metrics JSON: for each TP
policy an `overall` group **and** `by_symbol` / `by_timeframe` / `by_side`
breakdowns (deterministic `[[key, group], …]` array form so JSONB round-trips
preserve order), Decimals as context-independent canonical strings. This is
sufficient to reconstruct the report's breakdown summaries. Individual simulated
trades are **not** stored in the database, and never enter `signals` /
`signal_events` / `generation_runs`.

A zero-accepted-trade backtest still records the exact versions of the pipeline
it actually ran — `strategy_version` / `feature_version` / `risk_version` come
from the authoritative exported constants (`STRATEGY_VERSION`, `FEATURE_VERSION`,
`RISK_VERSION`), never hardcoded literals.

## Error boundary

Typed hierarchy: `BacktestError` → `BacktestInputError` (bad dataset / cost
config / base-series selection — malformed input, never repaired) →
`BacktestCalculationError` (an already-validated series unexpectedly made the
reused Phase 3/4/5 pipeline raise its own domain error — carries symbol,
timeframe, historical index / open_time, and phase; chaining preserved; the
signal is never silently skipped) → `BacktestPersistenceError`. **Every** failure
after entering `persist_backtest_run` — report-coherence validation, canonical
config serialization, canonical metrics serialization, database configuration, or
a SQLAlchemy / database write failure — becomes `BacktestPersistenceError`
(except an already-raised one), with chaining preserved and no secret or
database URL in the message. Before the insert it validates at minimum:
`backtest_version` / `strategy_version` / `feature_version` / `risk_version`
equal the authoritative constants; `base_series` non-empty with canonical keys;
`symbols` / `timeframes` exactly the unique canonical values derived from
`base_series`; `dataset_version` matches `^vsignal-dataset-v1:[0-9a-f]{64}$`
(the hash is **not** recomputed at persistence time); `start_date` / `end_date`
timezone-aware UTC with `start_date <= end_date`. A normal Phase 4 / Phase 5
`NO_TRADE` is control flow, not an error.

## Baseline evaluation gate (Phase 8)

Before ML is treated as useful, Phase 8 answers: enough signals to evaluate?
positive expectancy after costs? results concentrated in one symbol/timeframe?
performance across different market periods? drawdown size? driven by a few
outliers? does a naive benchmark do as well? any evidence of leakage? If the
baseline fails, investigate before adding complexity. **Phase 7 produces the
numbers; it does not make this call.**

For ML phases, additionally: ROC-AUC, PR-AUC (under class imbalance), log loss,
Brier score, probability calibration, and precision/recall at the actual trading
thresholds.
