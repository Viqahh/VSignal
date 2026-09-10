# VSignal — Phase 8 Claude Code Prompt

Use **Ponytail FULL**.

You are implementing **Phase 8 — Baseline Evaluation** for VSignal.

Repository: `Viqahh/VSignal`

Expected starting point:
- branch: `main`
- Phases 0–7 externally accepted
- latest accepted Phase 7 methodology-integrity commit: `faf2569c76edef7e65054cbe48fa47c362f5c619`
- working tree clean
- `backtest-v0.1` accepted/frozen
- migrations `0001_phase6_initial.py` and `0002_phase7_backtest_runs.py` frozen

Phase 8 is **research/evaluation**, not feature development.

The master specification requires Phase 8 to run experiments and deliver a full baseline report, per-symbol/timeframe results, cost sensitivity, drawdown, and a leakage review. It must answer whether there are enough signals, positive expectancy after costs, concentration, period stability, drawdown, outlier dependence, similarity to a naive benchmark, and evidence of leakage.

Do not change the baseline to make the answers look better.

---

## 1. Read first

Read completely:

- `CLAUDE.md`
- `AGENTS.md`
- `CURRENT_PHASE.md`
- `docs/RESEARCH_AND_SYSTEM_SPEC.md`
- `docs/BACKTEST_METHOD.md`
- `docs/PERSISTENCE_SPEC.md`
- `docs/DATA_SOURCES.md`
- `docs/FEATURE_SPEC.md`
- `docs/SIGNAL_SPEC.md`
- `docs/RISK_SPEC.md`
- `docs/ARCHITECTURE.md`
- `docs/ROADMAP.md`
- `docs/DECISIONS.md`
- `docs/TESTING_STRATEGY.md`
- `services/engine/app/market_data/`
- `services/engine/app/features/`
- `services/engine/app/signals/`
- `services/engine/app/risk/`
- `services/engine/app/backtest/`
- migrations `0001` and `0002`

Treat `docs/RESEARCH_AND_SYSTEM_SPEC.md` as source of truth.

Save this prompt as:

`prompts/PHASE_8_CLAUDE_PROMPT.md`

Create:

`reviews/PHASE_8_REVIEW_CHECKLIST.md`

Do not begin Phase 9.

---

## 2. Phase state

Phase 7 is accepted.

During work:

```text
Phase 0–7 = DONE
Phase 8   = ACTIVE
Phase 9+  = LOCKED/FUTURE
```

At completion, only if the **real historical experiment** is completed and reproducible:

```text
Phase 8 = REVIEW_PENDING
Phase 9 = LOCKED
```

If real historical data cannot be acquired or validated, leave Phase 8 BLOCKED/ACTIVE. Never fabricate empirical results.

---

## 3. Freeze accepted contracts

Phase 8 must not change:

```text
features-v0.1
trend-baseline-v0.1
risk-v0.1
backtest-v0.1
```

Do not change Phase 3 formulas, Phase 4 rules, Phase 5 stop/R/TP/horizon, Phase 7 next-bar-open, cost formulas, ambiguity policy, gap behavior, dataset hash, metric formulas, overlapping-signal policy, or migrations 0001/0002.

If a correctness bug is discovered in accepted code, stop and report it for external review rather than silently fixing it inside Phase 8.

---

## 4. No feature development

The master spec explicitly says:

```text
No feature development.
Run experiments.
```

Keep Phase 8 code in a research area, e.g.:

```text
services/engine/research/phase8/
├── __init__.py
├── protocol.py
├── dataset_io.py
├── acquire.py
├── evaluate.py
├── benchmark.py
├── analysis.py
└── report.py
```

Use fewer files if cleaner. Tests may live in `services/engine/tests/phase8/`.

Do not build a generic research framework.

---

## 5. Evaluation protocol identity

Freeze:

```text
baseline_evaluation_version = "baseline-eval-v0.1"
```

This identifies the evaluation protocol, not the trading strategy.

Changing official dates, period buckets, cost scenarios, sample guardrails, outlier diagnostics, benchmark definition, or disposition rules requires a new evaluation version.

---

## 6. Official historical window

Freeze before seeing results:

```text
start inclusive = 2022-01-01T00:00:00Z
end exclusive   = 2026-01-01T00:00:00Z
```

Use four complete calendar years:

```text
2022
2023
2024
2025
```

Do not include partial 2026 in the official first report.

Official scope:

```text
provider = BINANCE
market   = CRYPTO
symbols  = BTCUSDT, ETHUSDT, BNBUSDT, SOLUSDT
timeframes = M15, H1, H4
```

---

## 7. Exact expected candle counts

The 2022–2025 interval contains 1461 days.

Expected per symbol:

```text
M15 = 140256
H1  = 35064
H4  = 8766
Total per symbol = 184086
```

Expected all four symbols:

```text
736344 candles
```

The official dataset must match these counts exactly. Missing/gapped data is a failure. Do not fill or interpolate gaps.

---

## 8. Historical acquisition

Use the existing Phase 2 Binance Spot public REST provider and `MarketDataService` only.

Do not add another market-data provider, ccxt, yfinance, scraping, or API keys.

The Phase 2 service rejects requests spanning more than 50,000 candles. Build a research-only deterministic chunking loop with at most:

```text
45000 candles per MarketDataService.get_candles call
```

Use:

```text
reference_time = 2026-01-01T00:00:00Z
```

for every historical request so acquisition does not depend on wall clock.

Chunk requirements:
- start inclusive / end exclusive
- no overlap
- no skipped interval
- chronological concatenation
- final whole-series validation
- exact count validation

Do not change the Phase 2 provider retry/pagination contract.

If rate-limited/unavailable, fail clearly. Safe manual resume is acceptable. Never silently substitute another source.

---

## 9. Raw snapshot storage

Do not commit 736k raw candles.

Use a gitignored local directory:

```text
services/engine/research/phase8/data/
```

Recommended deterministic files:

```text
BTCUSDT_M15.jsonl.gz
BTCUSDT_H1.jsonl.gz
...
SOLUSDT_H4.jsonl.gz
```

Canonical line serialization:
- stable field order
- UTC ISO timestamps
- Decimal values as exact strings
- one candle per line

If gzip is used, use deterministic metadata where practical (`mtime=0`). Hash the **uncompressed canonical JSONL bytes**, not gzip metadata.

---

## 10. Dataset manifest

Generate and commit:

`services/engine/research/phase8/results/DATASET_MANIFEST.json`

Per series record:

```text
provider
market
symbol
timeframe
requested_start
requested_end
candle_count
first_open_time
last_open_time
last_close_time
canonical_content_sha256
```

Also include:

```text
baseline_evaluation_version
official_window
expected_total_candles
actual_total_candles
```

Create a Phase 8 manifest identity:

```text
phase8-dataset-v1:<64 lowercase hex>
```

Compute it deterministically from sorted per-series identities. Exclude fetched_at, local paths, gzip timestamps, and machine information.

This does not replace Phase 7 `vsignal-dataset-v1` hashes.

---

## 11. Memory-bounded evaluation

Do not require all ~736k Candle objects in memory at once.

Process one symbol at a time. For each symbol load M15/H1/H4 and run:

```python
run_backtest(
    {
        (symbol, "M15"): m15,
        (symbol, "H1"): h1,
        (symbol, "H4"): h4,
    },
    base_series=[
        (symbol, "M15"),
        (symbol, "H1"),
        (symbol, "H4"),
    ],
    config=BASE_CONFIG,
)
```

This lets M15/H1 serve their accepted lower-timeframe ambiguity roles while still being real base timeframes themselves.

Collect accepted trade/result evidence and release raw candles before loading the next symbol where practical.

Do not modify Phase 7 to optimize memory.

---

## 12. Reproducibility identity

Record for each symbol:

```text
Phase 7 dataset_version
backtest_version
strategy_version
feature_version
risk_version
base_series
range
counters
```

Official Phase 8 result identity is:

```text
baseline-eval-v0.1
+ phase8-dataset-v1 manifest ID
+ four per-symbol Phase 7 dataset_version values
+ frozen strategy/feature/risk/backtest versions
+ frozen Phase 8 protocol
```

Do not invent a fake single Phase 7 hash for a memory-bounded multi-symbol run.

---

## 13. Official cost scenarios

Predefine these before the experiment.

### ZERO_COST_DIAGNOSTIC

```text
fee_bps      = 0
slippage_bps = 0
spread_bps   = 0
```

Diagnostic only; never present as realistic trading performance.

### BASE

```text
fee_bps      = 10
slippage_bps = 2
spread_bps   = 0
```

### STRESS_MEDIUM

```text
fee_bps      = 10
slippage_bps = 5
spread_bps   = 2
```

### STRESS_HIGH

```text
fee_bps      = 20
slippage_bps = 10
spread_bps   = 5
```

These are predefined sensitivity assumptions, not claims about universal Binance execution costs.

Do not add scenarios after seeing results.

---

## 14. Efficient cost sensitivity

Under accepted `backtest-v0.1`, costs do not alter signals, barriers, or WIN/LOSS/EXPIRED classification; they only alter fills, fees, net PnL, and net R.

Preferred approach:
1. run Phase 7 once per symbol at BASE;
2. reuse accepted trade outcome/reference prices;
3. call the existing Phase 7 `execute(...)` for other cost configs;
4. recompute metrics with existing Phase 7 metric functions.

Do not duplicate execution formulas.

Mandatory equivalence test: on a controlled synthetic dataset, Phase 8 repricing under an alternate cost config must exactly match a full `run_backtest(..., config=that_config)` for fills, fees, net PnL, net R, and aggregate net metrics.

---

## 15. Calendar-period stability

Evaluate BASE-cost results by the signal `analysis_open_time` from the full run.

Predefined buckets:

```text
2022 = [2022-01-01, 2023-01-01)
2023 = [2023-01-01, 2024-01-01)
2024 = [2024-01-01, 2025-01-01)
2025 = [2025-01-01, 2026-01-01)
```

Do not rerun each year separately; that would reset Phase 3 warm-up at year boundaries.

For TP1/TP2/TP3 report per year:

```text
evaluated_signals
wins
losses
expired
insufficient_data
net_expectancy_r
net_profit_factor
maximum_drawdown_r
longest_losing_streak
```

---

## 16. Sample-size guardrails

Freeze:

```text
MIN_OVERALL_EVALUATED = 100
MIN_SUBGROUP_EVALUATED = 30
```

These are evidence/caution guardrails, not statistical guarantees.

Flag:

```text
LOW_OVERALL_SAMPLE
LOW_SUBGROUP_SAMPLE
```

where applicable. Never hide low-count groups.

---

## 17. Concentration analysis

For each TP policy at BASE cost compute signal count shares by symbol/timeframe/side and performance contribution by the same dimensions.

Per bucket report:

```text
evaluated_count
count_share
net_expectancy_r
total_net_r
share_of_total_positive_net_r
share_of_total_negative_net_r
```

Also identify largest positive and negative contribution symbol/timeframe.

Handle zero denominators as None.

Do not call this portfolio diversification/exposure; it is signal-level concentration.

---

## 18. Outlier analysis

For each TP policy at BASE cost report:

```text
evaluated_signals
total_net_r
best_trade_net_r
worst_trade_net_r
best_trade_share_of_positive_r
top_5pct_trade_count
top_5pct_share_of_positive_r
expectancy_without_best_trade
expectancy_without_top_1pct_positive_trades
```

Definitions:

```text
best trade share = best positive net_r / sum(all positive net_r)
```

For top 5%:

```text
k = max(1, ceil(evaluated_signals * 0.05))
```

For removing top 1% positive trades:

```text
k = max(1, ceil(evaluated_signals * 0.01))
```

Remove only the highest positive observations. Never trim losses to improve results.

---

## 19. Naive benchmark

Freeze:

```text
benchmark_version = "mirror-direction-v0.1"
```

For every accepted VSignal opportunity, keep the same analysis time, entry time, reference entry, risk distance R, horizon, future price path, and costs. Reverse only direction and mirror stop/targets around entry.

If VSignal BUY:

```text
benchmark SELL
stop = entry + R
TP1 = entry - 2R
TP2 = entry - 3R
TP3 = entry - 4R
```

If VSignal SELL:

```text
benchmark BUY
stop = entry - R
TP1 = entry + 2R
TP2 = entry + 3R
TP3 = entry + 4R
```

Reuse accepted Phase 7 barrier resolver, lower-timeframe ambiguity logic, execution, and metrics. Do not copy those formulas.

This benchmark answers:

```text
Does VSignal directional choice outperform the exact opposite direction at the same selected opportunities?
```

It does **not** prove that opportunity selection itself beats random entry. State that limitation prominently.

No RNG. No benchmark swapping after seeing results.

If mirrored stop/target becomes non-positive, count that benchmark observation invalid; do not fabricate a price and do not remove the corresponding VSignal trade.

---

## 20. Leakage review

Generate:

`services/engine/research/phase8/results/LEAKAGE_REVIEW.md`

Required checks:

1. Features use data only through closed candle t.
2. Historical entry is next candle open.
3. Future mutation cannot change historical FeatureRow/SignalDecision/RiskDecision.
4. Lower-timeframe auxiliary data affects outcome ambiguity only.
5. Official window frozen before results.
6. Calendar buckets frozen before results.
7. Cost scenarios frozen before results.
8. Benchmark frozen before results.
9. Strategy/risk/backtest code not changed to improve metrics.
10. No parameter search/grid search.
11. Losses/expired outcomes retained.
12. INSUFFICIENT_DATA handled exactly by Phase 7.
13. Acquisition uses authoritative Phase 2 Binance normalization.
14. Dataset gap/count validation passed.
15. Dataset and per-symbol Phase 7 hashes recorded.

Each item:

```text
PASS / FAIL / NOT_APPLICABLE
Evidence: exact test/file/metric reference
```

Any leakage-critical FAIL prevents a positive final disposition.

---

## 21. Freeze critical production code during Phase 8

Do not edit:

```text
services/engine/app/features/
services/engine/app/signals/
services/engine/app/risk/
services/engine/app/backtest/
services/engine/alembic/versions/0001_phase6_initial.py
services/engine/alembic/versions/0002_phase7_backtest_runs.py
```

Research code may import accepted internals where necessary.

Before commit compare against starting SHA `faf2569c76edef7e65054cbe48fa47c362f5c619` and explicitly verify those paths have no semantic/code diff.

If a real correctness bug is found there, stop the official experiment and report it.

---

## 22. Committed evidence files

Generate and commit:

```text
services/engine/research/phase8/results/BASELINE_EVALUATION.md
services/engine/research/phase8/results/BASELINE_EVALUATION.json
services/engine/research/phase8/results/RUN_MANIFEST.json
services/engine/research/phase8/results/DATASET_MANIFEST.json
services/engine/research/phase8/results/LEAKAGE_REVIEW.md
```

Do not commit raw candle data.

The Markdown report must be understandable without opening code. JSON is the machine-readable evidence.

---

## 23. Baseline report header

Record:

```text
baseline_evaluation_version
benchmark_version
strategy_version
feature_version
risk_version
backtest_version
provider
market
symbols
timeframes
official start/end
phase8 dataset ID
four per-symbol Phase 7 dataset versions
git commit/worktree used for experiment
Python version
cost scenarios
```

Do not omit assumptions.

---

## 24. Required baseline metrics

For TP1/TP2/TP3 at BASE cost include:

```text
decision opportunities
accepted signals
signal coverage
evaluated signals
insufficient data
wins
losses
expired
win rate
loss rate
expired rate
average gross R
median gross R
average net R
median net R
gross expectancy R
net expectancy R
gross profit factor
net profit factor
maximum drawdown R
longest losing streak
```

Then include by symbol, timeframe, side, and calendar year.

Never report only the best target.

---

## 25. Cost sensitivity table

For every TP policy show ZERO_COST_DIAGNOSTIC, BASE, STRESS_MEDIUM, STRESS_HIGH.

Columns:

```text
evaluated signals
net expectancy R
net profit factor
maximum drawdown R
longest losing streak
```

Optionally total net R / win rate.

Assert:

```text
WIN/LOSS/EXPIRED counts are identical across cost scenarios
```

If not, treat as a bug.

---

## 26. Period stability table

For each TP policy show 2022/2023/2024/2025 with:

```text
evaluated
W/L/E
net expectancy R
net profit factor
maximum drawdown R
```

Discuss number of positive-expectancy years, best/worst year, and whether one year explains most performance.

---

## 27. Concentration table

Show all:

```text
Symbols: BTCUSDT ETHUSDT BNBUSDT SOLUSDT
Timeframes: M15 H1 H4
Sides: BUY SELL
```

Include count, count share, expectancy, total net R, positive/negative contribution share, and sample-size caution flags.

---

## 28. Outlier table

Per TP policy show:

```text
best trade R
worst trade R
best-trade share of positive R
top-5%-trade share of positive R
base net expectancy R
net expectancy without best trade
net expectancy without top 1% positive trades
```

Never omit this section because it weakens the result.

---

## 29. Benchmark table

At BASE cost compare TP1/TP2/TP3:

```text
VSignal
vs
MIRROR_DIRECTION_V0_1
```

Show:

```text
evaluated signals
win rate
net expectancy R
net profit factor
maximum drawdown R
longest losing streak
VSignal expectancy - benchmark expectancy
```

State the benchmark limitation clearly.

---

## 30. Research disposition

At the end choose exactly one:

```text
SUPPORTED_FOR_FURTHER_RESEARCH
NOT_SUPPORTED
INCONCLUSIVE
```

This is not production readiness, financial advice, a profitability guarantee, or calibrated predictive performance.

It only says whether the deterministic baseline has enough historical evidence to justify continued quantitative research without first rewriting the baseline.

---

## 31. Policy-level evidence classification

Classify TP1, TP2, TP3 separately as:

```text
SUPPORTED
NOT_SUPPORTED
INCONCLUSIVE
```

A TP policy is `SUPPORTED` only if all hold:

```text
1. evaluated_signals >= 100
2. BASE net_expectancy_r > 0
3. BASE net_profit_factor > 1
4. net_expectancy_r > 0 in at least 3 of 4 calendar years
5. STRESS_MEDIUM net_expectancy_r > 0
6. VSignal BASE net_expectancy_r > mirror-direction benchmark net_expectancy_r
7. leakage review has no FAIL
```

A policy is `NOT_SUPPORTED` when:

```text
evaluated_signals >= 100
AND
(BASE net_expectancy_r <= 0 OR BASE net_profit_factor <= 1)
```

Otherwise:

```text
INCONCLUSIVE
```

Do not change these criteria after seeing results.

---

## 32. Overall disposition

`SUPPORTED_FOR_FURTHER_RESEARCH` only when at least one TP policy is SUPPORTED and there is no leakage-critical failure. Discuss concentration/outlier cautions explicitly.

This does **not** select that TP policy as a new production default.

`NOT_SUPPORTED` when all three policies are NOT_SUPPORTED, or a leakage-critical flaw invalidates the empirical result.

Otherwise use `INCONCLUSIVE`.

Do not force a positive result just to keep the roadmap moving.

---

## 33. No cherry-picking or tuning

TP1/TP2/TP3 were predefined. Show all three.

Do not change or optimize score threshold, RSI, ADX, EMA rules, ATR stop, TP levels, or horizon in response to Phase 8 results.

If one target looks best, call it an observed result, not an optimal/new production target.

---

## 34. Actual empirical run is mandatory

Synthetic tests alone cannot complete Phase 8.

Before REVIEW_PENDING, actually:

1. acquire official Binance dataset;
2. validate exact 736344 candles;
3. write dataset manifest;
4. run accepted Phase 7 backtests;
5. run cost sensitivity;
6. run annual stability;
7. run concentration/outlier analysis;
8. run mirror benchmark;
9. run leakage review;
10. generate Markdown + JSON evidence.

If live Binance is unavailable, report BLOCKED. Do not invent numbers.

---

## 35. Tests must not use live Binance

CI must stay deterministic.

Use synthetic candles/mock provider/temp files. No live HTTP in pytest.

Acquisition tests should cover chunk boundaries, max 45k, no overlap/gap, deterministic reference_time, safe resume, exact-count validation, malformed/gapped data failure, snapshot round-trip, content hashing, and deterministic manifest order.

---

## 36. Evaluation tests

Cover:

- sequential symbol aggregation determinism;
- all TP policies preserved;
- annual filtering by analysis timestamp;
- warm-up not reset by year;
- sample caution flags;
- concentration reconciliation;
- outlier formulas;
- zero-denominator behavior;
- cost-repricing equivalence to full Phase 7 rerun;
- cost changes do not change outcomes;
- higher adverse costs cannot improve the same trade net R;
- benchmark BUY/SELL mirror geometry;
- benchmark deterministic repeat;
- benchmark cannot mutate VSignal result;
- no-lookahead tests remain green.

Use Decimal throughout performance calculations.

---

## 37. Real-data sanity checks

Before trusting official metrics, record:

```text
total candles = 736344
12 series present
all series exact expected count
no gaps
all closed
all UTC
all finite positive OHLC
provider BINANCE
market CRYPTO
```

For each symbol record its Phase 7 dataset_version, decision opportunities, accepted signals, and signal coverage.

If exact dataset validation fails, do not continue to an official assessment.

---

## 38. Numerical reconciliation

For each policy:

```text
wins + losses + expired == evaluated_signals
```

For each breakdown:

```text
sum subgroup evaluated == overall evaluated
```

Across years, year counts must reconcile to the official range.

Cost-scenario W/L/E counts must equal BASE.

Benchmark count differences must only come from explicit invalid mirror geometry and must be reported.

Any reconciliation failure blocks Phase 8.

---

## 39. Decimal / JSON policy

Keep R, expectancy, contribution, cost, and benchmark arithmetic in Decimal where practical.

Serialize with accepted Phase 7 `canonical_decimal`.

No float performance values, NaN, or Infinity in machine-readable output.

Markdown may round for display only; JSON preserves canonical exact strings.

---

## 40. Run manifest

Generate `RUN_MANIFEST.json` containing:

```text
baseline_evaluation_version
phase8_dataset_id
strategy_version
feature_version
risk_version
backtest_version
benchmark_version
git_starting_sha
experiment worktree/commit state
Python version
official dates
symbols
timeframes
cost scenarios
sample guardrails
period buckets
report file hashes
```

Exclude credentials, username, home directory, and DB password.

---

## 41. No new DB schema

Phase 8 needs no migration `0003`.

Existing `backtest_runs` may be used optionally for local audit, but committed Phase 8 evidence is the manifest + JSON + Markdown report.

Do not edit migrations 0001/0002.

---

## 42. No new dependency expected

Prefer stdlib + existing dependencies: gzip, hashlib, json, pathlib, Decimal, datetime, existing httpx/Pydantic/VSignal code.

Do not add pandas/NumPy/scipy just for Phase 8.

---

## 43. Documentation

Update only where Phase 8 changes truth:

- `CURRENT_PHASE.md`
- `README.md`
- `docs/ROADMAP.md`
- `docs/BACKTEST_METHOD.md` only to reference completed evaluation, not alter backtest-v0.1
- `docs/DECISIONS.md`
- `docs/TESTING_STRATEGY.md`
- `docs/DATA_SOURCES.md` if needed

Create `docs/BASELINE_EVALUATION.md` or a canonical pointer to the research result.

Do not rewrite prior formulas to fit results.

---

## 44. Suggested CLI

Provide simple commands such as:

```bash
cd services/engine
python -m research.phase8.acquire
python -m research.phase8.evaluate
```

Optional `python -m research.phase8.verify`.

`acquire` validates/writes snapshot + manifest. `evaluate` refuses an incomplete/invalid manifest and writes reports.

No complex CLI framework.

---

## 45. Failure behavior

Fail loudly on missing series, count mismatch, gaps, corrupt candle, manifest mismatch, version mismatch, reconciliation failure, leakage failure, or non-official date/protocol configuration.

A partial diagnostic may be labeled `NON_OFFICIAL_DIAGNOSTIC`, but it must never replace the official report.

---

## 46. Eight-question narrative

For each master question include:

```text
Answer: YES / NO / MIXED / INCONCLUSIVE
Evidence: exact metrics
Caveat: if applicable
```

Questions:
1. Enough signals?
2. Positive expectancy after costs?
3. Concentrated in one symbol/timeframe?
4. Survives different periods?
5. Drawdown size?
6. Driven by outliers?
7. Naive benchmark similar?
8. Leakage evidence?

Do not replace metrics with vague prose.

---

## 47. Interpretation language

Allowed:

```text
historically positive net expectancy under predefined BASE assumptions
did not survive STRESS_MEDIUM
evidence concentrated in BTCUSDT H1
mirror-direction benchmark performed similarly
baseline evidence is inconclusive
```

Do not say:

```text
guaranteed profitable
93% accurate
predicts the market
safe to trade
production ready
```

---

## 48. Frozen-code audit

Before commit compare against starting SHA:

`faf2569c76edef7e65054cbe48fa47c362f5c619`

Verify no code changes under:

```text
app/features/
app/signals/
app/risk/
app/backtest/
alembic/versions/0001_phase6_initial.py
alembic/versions/0002_phase7_backtest_runs.py
```

Document the audit in the final report.

---

## 49. Validation

Run:

```bash
./.venv/bin/ruff check .
./.venv/bin/pytest -q
```

Preserve PostgreSQL migration tests, Phase 6 concurrency, and Phase 7 tests.

Run focused Phase 8 tests as appropriate.

Run the official live-data experiment separately from pytest.

No live Binance in CI.

---

## 50. Compact real-run console summary

Print only something like:

```text
Evaluation: baseline-eval-v0.1
Dataset: phase8-dataset-v1:...
Window: 2022-01-01 -> 2026-01-01
Candles: 736344 / 736344

TP1 BASE: evaluated=..., expectancy=..., PF=..., maxDD=...
TP2 BASE: ...
TP3 BASE: ...

TP1 gate: ...
TP2 gate: ...
TP3 gate: ...
Overall disposition: ...
Reports written: ...
```

Do not dump all trades.

---

## 51. Git discipline

After tests, real dataset validation, evaluation, reports, and frozen-code audit:

- inspect `git status` and full diff;
- ensure raw data is ignored/not staged;
- create a new commit.

Preferred message:

```text
research: evaluate VSignal phase 8 baseline
```

Push to `origin/main`.

Do not amend Phase 7. Do not force push. Verify CI.

---

## 52. If empirical run is blocked

If Binance cannot be reached or official data is incomplete:

```text
Status: BLOCKED
Blocker:
Exact command/error:
What was completed:
What remains:
```

Do not mark Phase 8 REVIEW_PENDING and do not write fake baseline results.

---

## 53. Required final report

Return:

# VSignal Phase 8 Report

## Status
PASS / FAIL / BLOCKED

## Phase state

## Frozen contracts
Confirm Phase 3/4/5/7 code unchanged.

## Evaluation protocol
- baseline_evaluation_version
- official date window
- symbols/timeframes
- period buckets
- sample guardrails
- cost scenarios
- benchmark version

## Dataset
- provider
- expected/actual total candles
- per-series counts
- phase8 dataset ID
- four per-symbol Phase 7 dataset versions
- manifest path
- raw-data git status

## Baseline results
TP1/TP2/TP3: evaluated, W/L/E, coverage, net expectancy, net PF, max drawdown R, losing streak.

## Cost sensitivity
All four scenarios × all three TP policies.

## Period stability
2022/2023/2024/2025.

## Concentration
Symbol/timeframe/side + warnings.

## Outliers
Best/worst, contribution shares, trimmed expectancy.

## Naive benchmark
VSignal vs mirror-direction-v0.1.

## Leakage review
Eight-question/checklist conclusion.

## Research disposition
- TP1 classification
- TP2 classification
- TP3 classification
- overall disposition
- evidence
- caveats

## Files
Research code + committed evidence.

## Tests
- ruff
- pytest total
- Phase 8 tests
- PostgreSQL tests
- no-lookahead
- frozen migration tests
- Phase 6 concurrency

## Dependencies
Expected: None.

## Frozen-code audit
Explicit diff result from `faf2569...`.

## Git
- branch
- full SHA
- message
- working tree
- raw data ignored

## CI
Exact GitHub Actions result.

## Scope
`Did you implement any Phase 9+ functionality?`
Expected: `No.`

## Unresolved issues
Only real issues.

## Review handoff

End exactly:

`Phase 8 baseline evaluation is ready for external research review. Phase 9 remains locked until review approval.`

---

## 54. Final instruction

Do not continue into Phase 9.

Phase 8 must be willing to produce an unfavorable result.

The goal is not to make VSignal look profitable. The goal is to measure
`trend-baseline-v0.1` honestly under the accepted `backtest-v0.1` contract and
decide whether historical evidence supports further research.

A negative baseline result is a valid scientific outcome.
