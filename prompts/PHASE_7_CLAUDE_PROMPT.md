# VSignal — Phase 7 Claude Code Prompt

Use **Ponytail FULL**.

Implement **Phase 7 — Reproducible Historical Backtesting Engine** for repository:

`Viqahh/VSignal`

Expected starting HEAD:

`6b8254bf2cb67e077c73b278565ea8ec79dbe38f`

Phases 0–6 are externally accepted. Working tree must be clean.

**Important:** `services/engine/alembic/versions/0001_phase6_initial.py` is now a
frozen migration baseline. Do not edit it. Any Phase 7 schema change must be a
new migration, beginning with `0002_phase7_backtest_runs.py`.

Save this prompt into the repository as:

`prompts/PHASE_7_CLAUDE_PROMPT.md`

Create:

`reviews/PHASE_7_REVIEW_CHECKLIST.md`

Do not begin Phase 8.

---

## 1. Read first

Before implementation, read:

- `CLAUDE.md`
- `AGENTS.md`
- `CURRENT_PHASE.md`
- `docs/RESEARCH_AND_SYSTEM_SPEC.md`
- `docs/BACKTEST_METHOD.md`
- `docs/FEATURE_SPEC.md`
- `docs/SIGNAL_SPEC.md`
- `docs/RISK_SPEC.md`
- `docs/PERSISTENCE_SPEC.md`
- `docs/ARCHITECTURE.md`
- `docs/DEVELOPMENT.md`
- `docs/TESTING_STRATEGY.md`
- `docs/DECISIONS.md`
- `docs/ROADMAP.md`
- Phase 2 Candle + validation
- Phase 3 feature engine
- Phase 4 signal engine
- Phase 5 risk engine
- Phase 6 persistence/migrations

Treat `docs/RESEARCH_AND_SYSTEM_SPEC.md` as source of truth.

The existing methodology already freezes these principles:

- decision uses closed candle `t`
- features use no future data
- execution happens after the signal is observable
- normal historical reference entry is next candle open
- fees/slippage/spread are configurable and always reported
- outcome uses triple barrier
- ambiguous OHLC: lower timeframe if available, otherwise Stop Loss first
- minimum metrics include counts/rates, R expectancy, profit factor, drawdown,
  losing streak, and symbol/timeframe/side breakdown
- same strategy + dataset + config must reproduce identical output

---

## 2. Phase state

Update:

```text
Phase 0–6 = DONE
Phase 7   = ACTIVE during implementation
Phase 8+  = LOCKED/FUTURE
```

At completion:

```text
Phase 7 = REVIEW_PENDING
Phase 8 = LOCKED
```

Do not implement Phase 8 interpretation or research-gate conclusions.

---

## 3. Scope

Implement only:

- deterministic historical replay
- validated historical candle datasets
- deterministic dataset version hash
- Phase 3 -> Phase 4 -> Phase 5 historical wiring
- next-bar-open entry policy
- Decimal fee/slippage/spread accounting
- TP1/TP2/TP3 triple-barrier outcomes
- BUY/SELL symmetry
- gap behavior
- expiry
- lower-timeframe ambiguity resolution
- conservative SL-first fallback
- insufficient-future-data handling
- deterministic per-trade results
- aggregate metrics
- symbol/timeframe/side breakdowns
- `backtest_runs` persistence
- migration `0002`
- docs/tests

Do NOT implement:

- Phase 8 profitability/robustness verdicts
- parameter tuning or grid search
- strategy optimization
- position sizing, leverage, margin, portfolio capital allocation
- ML datasets/labels/models/calibration
- Gemini/OpenAI
- chart vision
- daily scanner
- product frontend
- new public HTTP endpoints

Phase 7 is a **signal-level research backtest**, not a portfolio simulator.
Overlapping historical signals are allowed and are evaluated independently.

---

## 4. Frozen backtest algorithm

Freeze:

```text
backtest_version = "backtest-v0.1"
entry_policy = "NEXT_BAR_OPEN"
ambiguity_policy = "LOWER_TIMEFRAME_THEN_SL_FIRST"
```

Changing algorithmic rules later requires a new backtest version.

Cost values are configurable and recorded in the run, so changing only a cost
value does not require a new backtest version.

Create a frozen `BacktestConfig`.

Default research assumptions:

```text
fee_bps      = Decimal("10")   # per side
slippage_bps = Decimal("2")    # per side
spread_bps   = Decimal("0")    # placeholder; OHLC has no bid/ask history
```

Validate all cost inputs:

- Decimal only
- finite
- >= 0
- `fee_bps < 10000`
- `slippage_bps + spread_bps / 2 < 10000`

No float cost inputs. No env-configured hidden backtest assumptions.

Every report must expose the exact assumptions used.

---

## 5. Public API

Use a pure API such as:

```python
run_backtest(
    datasets: Mapping[tuple[str, str], Sequence[Candle]],
    *,
    config: BacktestConfig = BACKTEST_V0_1,
) -> BacktestReport
```

No network inside the backtest engine.

Supported base datasets remain only:

```text
BTCUSDT ETHUSDT BNBUSDT SOLUSDT
M15 H1 H4
```

The same supplied mapping may also contain lower-timeframe series used only for
ambiguity resolution.

---

## 6. Dataset validation

Validate every supplied series:

- non-empty
- canonical symbol/timeframe
- BINANCE / CRYPTO
- each Candle matches the series key
- `is_closed == True`
- UTC-aware open/close times
- valid OHLC and nonnegative volume/trade data
- strictly chronological
- no duplicates
- no gaps
- exact interval spacing

Reuse Phase 2 validation.

Do not sort, fill, deduplicate, fabricate, or repair malformed data.

Raise typed `BacktestInputError`.

---

## 7. Dataset version

Create deterministic SHA-256:

```text
vsignal-dataset-v1:<64 lowercase hex>
```

Hash all supplied series in deterministic order:

```text
symbol ASC
timeframe ASC
open_time ASC
```

Include:

```text
provider
market
symbol
timeframe
open_time
close_time
open
high
low
close
volume
quote_volume
trade_count
is_closed
```

Exclude:

```text
fetched_at
```

Canonicalize UTC timestamps and Decimal strings.

Input dict insertion order must not change the hash.
Changing only `fetched_at` must not change it.
Changing actual market data must change it.

---

## 8. Replay pipeline

For each base `(symbol, timeframe)` series:

1. calculate Phase 3 features **once**
2. pair `FeatureRow[i]` with `Candle[i]`
3. ignore warm-up rows where `is_ready == False`
4. each ready row is one `decision_opportunity`
5. evaluate existing `evaluate_signal(row)`
6. Phase 4 NO_TRADE -> count and continue
7. directional signal requires `Candle[i+1]`
8. reference entry = `Candle[i+1].open`
9. call existing Phase 5 `evaluate_risk(...)` with that exact next-bar open
10. Phase 5 NO_TRADE -> count and continue
11. accepted BUY/SELL -> evaluate future outcome from `Candle[i+1]`

Never duplicate Phase 3/4/5 formulas in Phase 7.

Never use decision-candle close as the backtest entry.

If a directional signal has no next candle, record/count insufficient entry
data; do not invent a fill.

---

## 9. Theoretical plan and modeled execution costs

Phase 5 uses the raw next-bar open as the **reference entry** and creates the
theoretical stop/R/TP geometry.

Do not move stop/TP barriers because of costs.

For reporting, calculate both:

```text
gross result before fee/spread/slippage
net result after modeled fee/spread/slippage
```

Let:

```text
BPS = Decimal("10000")
half_spread_rate = (spread_bps / 2) / BPS
slippage_rate = slippage_bps / BPS
fee_rate = fee_bps / BPS
adverse_rate = half_spread_rate + slippage_rate
```

BUY:

```text
entry_fill = reference_entry * (1 + adverse_rate)
exit_fill  = exit_reference * (1 - adverse_rate)

fee_cost = entry_fill * fee_rate + exit_fill * fee_rate
gross_pnl = exit_reference - reference_entry
net_pnl   = exit_fill - entry_fill - fee_cost
```

SELL:

```text
entry_fill = reference_entry * (1 - adverse_rate)
exit_fill  = exit_reference * (1 + adverse_rate)

fee_cost = entry_fill * fee_rate + exit_fill * fee_rate
gross_pnl = reference_entry - exit_reference
net_pnl   = entry_fill - exit_fill - fee_cost
```

Normalize:

```text
gross_r = gross_pnl / risk_distance
net_r   = net_pnl / risk_distance
```

All trade arithmetic must remain Decimal.

Zero-cost config must satisfy:

```text
net_r == gross_r
```

---

## 10. Triple-barrier target policies

Evaluate every accepted trade separately under:

```text
TP1 = 2R
TP2 = 3R
TP3 = 4R
```

For each target policy:

```text
target first -> WIN
stop first   -> LOSS
neither through horizon -> EXPIRED
```

Also use:

```text
INSUFFICIENT_DATA
```

only when future data is truncated before a valid entry/horizon can be evaluated.

Never classify a truncated dataset as EXPIRED.

Store target outcomes deterministically in order TP1, TP2, TP3.

---

## 11. BUY barrier logic

For each future candle, process **open first**.

BUY:

```text
if open <= stop:
    LOSS
    exit_reference = open
    resolution = STOP_GAP

elif open >= target:
    WIN
    exit_reference = target
    resolution = TARGET_GAP_CAPPED

else:
    target_hit = high >= target
    stop_hit   = low <= stop
```

Then:

```text
target only -> WIN at target
stop only   -> LOSS at stop
neither     -> continue
both        -> ambiguous policy
```

Favorable target gaps are capped at the target price.
Adverse stop gaps use the candle open and may be worse than -1R.

All equality boundaries are inclusive.

---

## 12. SELL barrier logic

Mirror BUY exactly.

SELL:

```text
if open >= stop:
    LOSS at open      # STOP_GAP

elif open <= target:
    WIN at target     # TARGET_GAP_CAPPED

else:
    target_hit = low <= target
    stop_hit   = high >= stop
```

Then use the same target-only / stop-only / both / neither logic.

Add direct BUY/SELL symmetry tests.

---

## 13. Ambiguous OHLC policy

If one candle spans both target and stop, OHLC does not reveal event order.

Frozen policy:

```text
LOWER_TIMEFRAME_THEN_SL_FIRST
```

Supported lower-timeframe hierarchy:

```text
H4 -> prefer complete M15; otherwise complete H1
H1 -> complete M15
M15 -> no supported lower timeframe
```

A lower series may resolve an ambiguous candle only if it **fully covers** that
base candle:

- first lower open == base open_time
- final lower close == base close_time
- contiguous
- every lower candle fully contained
- exact expected bar count from timeframe ratio

Never infer from partial lower-timeframe coverage.

Scan complete lower candles chronologically using the same open-first barrier
logic.

If a lower candle is still ambiguous and no finer complete data exists, Stop
Loss wins.

If no complete lower data exists, Stop Loss wins.

Record a stable resolution code such as:

```text
TARGET_INTRABAR
STOP_INTRABAR
TARGET_GAP_CAPPED
STOP_GAP
LOWER_TIMEFRAME_TARGET
LOWER_TIMEFRAME_STOP
AMBIGUOUS_SL_FIRST
TIME_EXPIRED
INSUFFICIENT_DATA
```

Lower-timeframe data may resolve only future outcome order. It must never affect
higher-timeframe features, signal score, or risk geometry.

---

## 14. Expiry

Use the Phase 5:

```text
risk.expires_at
```

Scan only the allowed holding horizon.

If a barrier is hit on the final horizon candle, the barrier outcome wins.

If neither barrier is hit by the final horizon candle:

```text
EXPIRED
exit_reference = final horizon candle.close
```

EXPIRED may have positive or negative gross/net R.

A barrier after `expires_at` must not count.

If the dataset ends before full horizon coverage:

```text
INSUFFICIENT_DATA
```

---

## 15. Trade models

Create frozen typed models.

Recommended `BacktestTrade` fields:

```text
backtest_version
dataset_version
symbol
timeframe
style
side
analysis_open_time
analysis_close_time
entry_open_time
reference_entry
stop
risk_distance
expires_at
strategy_version
feature_version
risk_version
raw_score
technical_score
signal_strength
target_outcomes
```

Recommended target outcome:

```text
target_level
target_rr
target_price
outcome: WIN | LOSS | EXPIRED | INSUFFICIENT_DATA
occurred_at
exit_reference
resolution
entry_fill
exit_fill
fee_cost
gross_pnl
net_pnl
gross_r
net_r
```

No random UUID or current time inside the pure report.

---

## 16. Report counters

At minimum track:

```text
decision_opportunities
phase4_no_trade
phase4_directional_candidates
phase5_no_trade
accepted_signals
incomplete_signal_entries
```

Define:

```text
signal_coverage = accepted_signals / decision_opportunities
```

if denominator > 0, else None.

Do not call this capital exposure.

Warm-up rows are not decision opportunities.

---

## 17. Metrics

Produce metrics separately for TP1, TP2, TP3.

Exclude INSUFFICIENT_DATA from evaluated denominators.

For each policy:

```text
evaluated_signals
wins
losses
expired
insufficient_data
win_rate
loss_rate
expired_rate
average_gross_r
median_gross_r
average_net_r
median_net_r
gross_expectancy_r
net_expectancy_r
gross_profit_factor
net_profit_factor
maximum_drawdown_r
longest_losing_streak
```

Require:

```text
wins + losses + expired == evaluated_signals
```

Profit factor:

```text
positive_sum / abs(negative_sum)
```

Return None if no evaluated trades or no losses; never serialize Infinity.

Maximum drawdown uses chronological cumulative **net R**:

```text
equity = cumulative sum(net_r)
drawdown = running_peak - equity
```

This is signal-level drawdown, not account-capital drawdown.

Longest losing streak = longest consecutive sequence where:

```text
net_r < 0
```

Use Decimal for rates/R metrics where practical.

---

## 18. Breakdowns

For each TP policy, provide the same core counts/expectancy metrics by:

```text
symbol
timeframe
side
```

Canonical deterministic keys/order.

Verify reconciliation:

```text
sum(by_symbol evaluated) == overall evaluated
sum(by_timeframe evaluated) == overall evaluated
sum(by_side evaluated) == overall evaluated
```

Do not add market-regime breakdown yet.

---

## 19. Deterministic ordering

Sort accepted trades by:

```text
analysis_open_time ASC
symbol ASC
timeframe ASC
side ASC
```

Input mapping order must not change output.

---

## 20. No-lookahead audit

Add a mandatory high-value test.

For a historical signal at index N:

1. capture Phase 3 FeatureRow
2. capture Phase 4 SignalDecision
3. capture Phase 5 RiskDecision
4. mutate candles strictly after decision/entry so eventual outcome changes
5. recompute
6. assert FeatureRow/SignalDecision/RiskDecision for that historical signal are unchanged
7. assert only Phase 7 outcome/metrics change

Future market data may affect outcomes, never the historical decision.

Also preserve all earlier prefix-invariance tests.

---

## 21. Dataset/reproducibility tests

Test:

- same data/config -> equal BacktestReport
- dictionary insertion order changed -> equal report/hash
- `fetched_at` changed -> same dataset hash
- OHLC changed -> different dataset hash
- cost config changed -> same dataset hash, different config and net metrics
- no wall-clock/random fields in pure report

---

## 22. Required golden tests

Add hand-computable tests for:

### Entry
- next candle open is used
- decision candle close is never used

### Costs
Use example:

```text
entry = 100
exit = 110
fee_bps = 10
slippage_bps = 2
spread_bps = 4
```

Assert exact BUY Decimal fills/fees/net PnL/net R.
Mirror SELL.
Zero costs -> net R == gross R.

### Barriers
BUY and SELL:
- target intrabar
- stop intrabar
- target gap capped
- stop gap
- exact equality boundaries
- both hit / no lower data -> SL first
- complete lower data resolves target first
- complete lower data resolves stop first
- partial lower data never used
- final-horizon barrier
- expiry
- truncated horizon

### Metrics
Known sequence, e.g.:

```text
net_r = [+2, -1, -1, +0.5, -0.25]
```

Assert exact mean/median/profit factor/drawdown/losing streak.

---

## 23. Performance

Do not recompute Phase 3 features per signal.

For each base series:

```text
calculate_features(candles)
```

once.

Outcome scans are naturally bounded by Phase 5 horizons:

```text
12 / 12 / 30 bars
```

A straightforward implementation is sufficient.

No pandas/NumPy/backtrader/vectorbt.

Expected new dependencies: **None**.

---

## 24. Backtest persistence

Add new Alembic migration:

```text
0002_phase7_backtest_runs.py
down_revision = "0001_phase6_initial"
```

**Do not modify migration 0001.**

Create only:

```text
backtest_runs
```

Required fields:

```text
id UUID PK
backtest_version
strategy_version
feature_version
risk_version
dataset_version
symbols JSONB
timeframes JSONB
start_date TIMESTAMPTZ
end_date TIMESTAMPTZ
configuration_json JSONB
metrics_json JSONB
created_at TIMESTAMPTZ
```

If `app/persistence/schema.py` is the migrated-schema mirror, add the Phase 7
table there, but do not change existing Phase 6 table semantics.

Recommended DB checks:

```text
backtest_version = 'backtest-v0.1'
start_date <= end_date
symbols/timeframes non-empty
```

Do not create `backtest_trades`, ML-label, model, or future tables.

---

## 25. Persist completed reports only

Provide an internal API such as:

```python
persist_backtest_run(report: BacktestReport) -> BacktestRunRecord
```

Store:

- versions
- dataset hash
- sorted symbols/timeframes
- historical date range
- canonical config JSON
- compact metrics JSON

Do not store every historical trade in DB in Phase 7.

Serialize Decimal config/metric values as canonical strings in JSON.

The pure backtest engine must work without PostgreSQL.

Historical simulated trades must **never** be inserted into:

```text
signals
signal_events
generation_runs
```

Those remain actual generated-signal/lifecycle audit tables.

---

## 26. Migration validation

With real PostgreSQL:

1. empty DB -> upgrade to `0001_phase6_initial`
2. assert `backtest_runs` absent
3. upgrade head
4. assert `backtest_runs` present
5. downgrade to `0001_phase6_initial`
6. assert Phase 6 tables remain and `backtest_runs` removed
7. upgrade head again

Also explicitly verify git diff shows:

```text
0001_phase6_initial.py unchanged
```

---

## 27. Suggested package

Keep it small:

```text
app/backtest/
  __init__.py
  config.py
  errors.py
  models.py
  dataset.py
  execution.py
  barriers.py
  metrics.py
  engine.py
  persistence.py
```

Use fewer modules if clearer.

Do not build:
- plugin systems
- portfolio engine
- broker simulator framework
- generic quant framework
- event bus

---

## 28. CI

Existing engine CI already provides PostgreSQL 16.

All Phase 7 tests run in the normal engine job.

No live Binance calls.
No Gemini.
No external DB.
No API keys.

All previous **587 tests** must remain green.

---

## 29. Documentation

Update:

- `docs/BACKTEST_METHOD.md` to the exact Phase 7 implementation contract
- `docs/PERSISTENCE_SPEC.md` for `0002` / `backtest_runs`
- `CURRENT_PHASE.md`
- `README.md`
- `docs/ROADMAP.md`
- `docs/ARCHITECTURE.md`
- `docs/DEVELOPMENT.md` if needed
- `docs/TESTING_STRATEGY.md`
- `docs/DECISIONS.md`

Do not change Phase 3/4/5 formulas, Phase 6 lifecycle semantics, Gemini-first
decision, or future ML plan.

Do not create `MODEL_CARD.md`.

---

## 30. Scope boundary

Phase 7 reports mechanics and metrics only.

It may output:

```text
net_expectancy_r = ...
maximum_drawdown_r = ...
```

It must not conclude:

```text
strategy is profitable
strategy passes baseline gate
ready for ML
production-ready
```

Those judgments are Phase 8.

Do not optimize thresholds or costs.

---

## 31. Acceptance criteria

Phase 7 is complete only if:

- Phase 6 marked DONE
- Phase 7 ends REVIEW_PENDING
- Phase 8 LOCKED
- `backtest-v0.1` frozen
- deterministic dataset hash
- next-bar-open entry
- no lookahead into decisions
- existing Phase 3/4/5 reused
- TP1/TP2/TP3 evaluated
- complete lower timeframe used for ambiguity
- incomplete lower timeframe ignored
- fallback is SL-first
- target gaps capped
- stop gaps use open
- expiry exact
- truncated future data != EXPIRED
- Decimal costs/R
- gross + net results
- assumptions visible
- metrics/count reconciliation
- symbol/timeframe/side breakdown
- deterministic output
- migration 0002 only
- migration 0001 untouched
- simulated trades do not contaminate Phase 6 tables
- no Phase 8+
- ruff / pytest / PostgreSQL migration tests / CI green

---

## 32. Local validation

Run:

```bash
./.venv/bin/ruff check .
./.venv/bin/pytest -q
```

With disposable PostgreSQL:

```bash
alembic upgrade head
```

Run a small deterministic smoke and print only:

```text
dataset_version
accepted_signals
cost assumptions
TP1 W/L/E + gross/net expectancy + max DD
TP2 ...
TP3 ...
```

Run it twice and assert equal reports.

Before commit inspect the full diff and verify migration 0001 has no changes.

---

## 33. Git

Create a new commit:

```text
feat: implement VSignal phase 7 backtesting
```

Push to:

```text
origin/main
```

Do not amend previous commits.
Do not force push.

Verify GitHub Actions.

---

## 34. Required final report

Return:

# VSignal Phase 7 Report

## Status
PASS / FAIL / BLOCKED

## Implemented

## Files

## Backtest contract
- backtest version
- dataset hash format
- entry policy
- ambiguity policy
- costs
- gap policy
- expiry policy
- insufficient-data policy
- TP1/TP2/TP3 policies

## Cost formulas
Exact BUY and SELL formulas.

## Controlled outcomes
- BUY win
- SELL loss
- target gap
- stop gap
- ambiguity SL-first
- lower-timeframe resolved case
- expiry
- insufficient horizon

## Dataset / no-lookahead
- validation
- fetched_at exclusion
- deterministic hash
- future-data mutation test

## Metrics
- policy summaries
- gross/net expectancy
- profit factor
- max drawdown
- losing streak
- breakdowns
- coverage

## Persistence
- migration 0002
- explicit confirmation 0001 unchanged
- backtest_runs
- explicit confirmation no simulated signals/events/runs

## Tests
- ruff
- pytest total
- Phase 7 count
- PostgreSQL integration count
- migration test
- no-lookahead
- deterministic repeat
- previous 587 tests status

## Dependencies
Expected: None.

## CI
Exact GitHub Actions result.

## Git
- branch
- SHA
- message
- working tree

## Scope verification

`Did you implement any Phase 8+ functionality?`

Expected:

`No.`

## Unresolved issues

## Review handoff

End exactly:

`Phase 7 is ready for external backtest-methodology review. Phase 8 remains locked until review approval.`

Do not begin Phase 8.
