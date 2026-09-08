# Phase 7 Review Checklist — Reproducible Historical Backtesting Engine

Prompt: [`prompts/PHASE_7_CLAUDE_PROMPT.md`](../prompts/PHASE_7_CLAUDE_PROMPT.md)
Contract: [`docs/BACKTEST_METHOD.md`](../docs/BACKTEST_METHOD.md)

## Frozen algorithm
- [ ] `backtest_version = "backtest-v0.1"`, `entry_policy = "NEXT_BAR_OPEN"`,
      `ambiguity_policy = "LOWER_TIMEFRAME_THEN_SL_FIRST"` frozen in
      `app/backtest/config.py`.
- [ ] `BacktestConfig` frozen; Decimal-only cost inputs; finite; `>= 0`;
      `fee_bps < 10000`; `slippage_bps + spread_bps/2 < 10000`; no float, no env.
- [ ] Cost values are recorded in the run and changing one does **not** require a
      new backtest version.

## Dataset + reproducibility
- [ ] `validate_datasets` reuses Phase 2 checks; rejects non-canonical keys,
      unclosed candles, gaps, duplicates, bad OHLC, naive datetimes; never sorts,
      fills, dedups, or repairs; raises `BacktestInputError`.
- [ ] `dataset_version` → `vsignal-dataset-v1:<64 hex>`; deterministic over
      `symbol, timeframe, open_time`; excludes `fetched_at`; input mapping order
      irrelevant; numerically-equal Decimals hash equal; market-data change flips it.
- [ ] Same `(datasets, config)` → identical `BacktestReport` (frozen models, `==`).

## Replay pipeline (no lookahead)
- [ ] Phase 3 features computed **once** per base series; `FeatureRow[i]` paired
      with `Candle[i]`; warm-up rows skipped and not counted.
- [ ] Existing `evaluate_signal` / `evaluate_risk` reused verbatim — no Phase 3/4/5
      formula duplicated in `app/backtest/`.
- [ ] Reference entry = `Candle[i+1].open`; decision-candle close is never the entry.
- [ ] Directional signal with no `Candle[i+1]` → `incomplete_signal_entries`, no fill.
- [ ] `test_no_lookahead.py`: future-candle mutation changes outcome/metrics but
      not the historical FeatureRow / SignalDecision / RiskDecision.

## Execution costs (§9)
- [ ] BUY/SELL formulas exactly as the prompt; all Decimal; gross **and** net
      reported; barriers never moved for costs.
- [ ] Zero-cost config → `net_r == gross_r` (unit + engine test).

## Triple barrier (§§10-14)
- [ ] TP1/TP2/TP3 evaluated separately; outcomes stored ordered TP1, TP2, TP3.
- [ ] Open-first per candle; favorable target gap capped at target; adverse stop
      gap uses candle open and may exceed −1R; equality boundaries inclusive.
- [ ] Ambiguous candle → complete lower-timeframe series resolves order
      (H4→M15 then H1; H1→M15); partial/misaligned lower data never used;
      otherwise / lower still ambiguous → SL-first.
- [ ] Lower-timeframe data only affects outcome order, never features/score/risk.
- [ ] Expiry uses `risk.expires_at`; barrier on the final horizon candle wins;
      otherwise `EXPIRED` at final horizon close; barrier after `expires_at` ignored.
- [ ] Truncated future data → `INSUFFICIENT_DATA`, never `EXPIRED`; excluded from
      evaluated denominators.
- [ ] Stable resolution codes recorded.

## Metrics + breakdowns (§§16-19)
- [ ] Counters: `decision_opportunities`, `phase4_no_trade`,
      `phase4_directional_candidates`, `phase5_no_trade`, `accepted_signals`,
      `incomplete_signal_entries`; `signal_coverage` = accepted / opportunities
      (None if 0). Not called capital exposure.
- [ ] Per policy: counts, rates, avg/median gross & net R, gross/net expectancy,
      gross/net profit factor (None w/o losses; never Infinity), max drawdown in
      net R (signal-level), longest losing streak.
- [ ] `wins + losses + expired == evaluated_signals`.
- [ ] symbol / timeframe / side breakdowns reconcile to overall evaluated.
- [ ] Trades sorted `analysis_open_time, symbol, timeframe, side`; input order
      irrelevant to output.

## Persistence
- [ ] `alembic/versions/0002_phase7_backtest_runs.py`,
      `down_revision = "0001_phase6_initial"`; migration 0001 **unchanged**
      (git diff clean, dedicated test).
- [ ] Only `backtest_runs` added; DB checks `backtest_version = 'backtest-v0.1'`,
      `start_date <= end_date`, non-empty `symbols`/`timeframes`.
- [ ] `persist_backtest_run(report)` stores versions, dataset hash, sorted
      symbols/timeframes, date range, canonical config JSON, compact metrics JSON;
      Decimals serialized as canonical strings; no per-trade rows in DB.
- [ ] Simulated trades never touch `signals` / `signal_events` /
      `generation_runs` (explicit test).
- [ ] Pure engine imports no database.

## Scope
- [ ] No Phase 8 verdicts, no tuning/optimization, no position sizing/portfolio,
      no ML, no Gemini/OpenAI, no chart vision, no scanner, no frontend, no new
      HTTP endpoint. Expected new dependencies: none.
- [ ] `Phase 6 = DONE`, `Phase 7 = REVIEW_PENDING`, `Phase 8 = LOCKED`.

## Validation
- [ ] `ruff check .` clean; `pytest -q` green (with and without PostgreSQL).
- [ ] PostgreSQL migration tests pass; CI green.
- [ ] All previous 587 tests still pass.
