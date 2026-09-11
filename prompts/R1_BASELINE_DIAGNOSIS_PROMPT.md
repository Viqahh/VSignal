# VSignal — Research Interlude R1: Baseline Diagnosis & Strategy-v0.2 Candidate Design

Use **Ponytail FULL**.

Repository:
`Viqahh/VSignal`

Expected starting HEAD:
`a6382c16cd06b774bffed1e06beaa08b77bbd8b1`

External research review has accepted Phase 8 `baseline-eval-v0.2` as a valid
negative result:

```text
TP1 = NOT_SUPPORTED
TP2 = NOT_SUPPORTED
TP3 = NOT_SUPPORTED
overall = NOT_SUPPORTED
```

The finding is scientifically valid. Do not reinterpret it as an implementation
failure.

The accepted evidence shows approximately:

```text
ZERO_COST gross expectancy
TP1 +0.0153 R
TP2 +0.0182 R
TP3 +0.0198 R

BASE-cost net expectancy
TP1 -0.2782 R
TP2 -0.2753 R
TP3 -0.2736 R
```

The directional baseline is slightly better than the exact mirror-direction
benchmark, but both remain negative after BASE costs.

This research interlude exists to answer:

> Why does the small pre-cost edge disappear after realistic modeled execution
> costs, and which *predeclared diagnostic subgroups* deserve consideration for
> a future `trend-baseline-v0.2` / `risk-v0.2` candidate?

This task is **diagnosis and candidate design only**.

Do NOT implement a new strategy yet.
Do NOT begin Phase 9.

---

## 1. Status transition

Phase 8 has now passed external review with the result `NOT_SUPPORTED`.

Update project status:

```text
Phase 0–8 = DONE
Research Interlude R1 — Baseline Diagnosis = ACTIVE
Phase 9+ = LOCKED/FUTURE
```

Record explicitly:

```text
Phase 8 DONE — valid negative research result
baseline-eval-v0.2 = NOT_SUPPORTED
```

The roadmap's Phase 7 table row currently still says `REVIEW_PENDING` while the
current-status section says DONE. Correct that documentation inconsistency only;
do not change Phase 7 code.

---

## 2. Freeze all accepted production/research contracts

Do not modify behavior under:

```text
services/engine/app/market_data/
services/engine/app/features/
services/engine/app/signals/
services/engine/app/risk/
services/engine/app/persistence/
services/engine/app/backtest/

services/engine/alembic/versions/0001_phase6_initial.py
services/engine/alembic/versions/0002_phase7_backtest_runs.py
```

Do not modify:

```text
features-v0.1
trend-baseline-v0.1
risk-v0.1
backtest-v0.1
baseline-eval-v0.2
mirror-direction-v0.1
```

Do not regenerate Phase 8 results under altered logic.

Any future change requires a new version and external review.

---

## 3. Preserve Phase 8 evidence

Do not overwrite:

```text
services/engine/research/phase8/results/baseline-eval-v0.2/
```

Treat these files as immutable evidence:

```text
DATASET_MANIFEST.json
RUN_MANIFEST.json
BASELINE_EVALUATION.json
BASELINE_EVALUATION.md
LEAKAGE_REVIEW.md
```

The v0.1 BLOCKED evidence also remains preserved.

Raw Phase 8 snapshots remain gitignored.

If local snapshots still exist, reuse them only after verifying their manifest
hashes.

If they are absent, reacquire the exact approved `baseline-eval-v0.2` segments
using the already-accepted Phase 8 acquisition protocol. Do not invent a new
dataset.

---

## 4. Research protocol identity

Freeze:

```text
diagnosis_version = "baseline-diagnosis-v0.1"
```

This protocol is exploratory diagnosis on the already-observed 2022–2025
dataset.

It may generate hypotheses, not evidence of a newly profitable strategy.

---

## 5. Critical statistical discipline

The 2022–2025 dataset is now discovery data because its results have already
been observed.

Therefore:

```text
2022–2025 = diagnosis / hypothesis-generation only
```

Do not call any subgroup found here out-of-sample.

Reserve a future untouched validation window:

```text
2026-01-01T00:00:00Z
to
2026-09-01T00:00:00Z
(end exclusive)
```

Do NOT acquire, inspect, backtest, summarize, or otherwise look at this 2026
holdout during R1.

The holdout is frozen now, before a v0.2 candidate exists.

A later reviewed task will:
1. freeze the candidate,
2. then acquire 2026 holdout data,
3. then evaluate it once.

Add a guard/test ensuring R1 research code refuses timestamps >= 2026-01-01 for
diagnosis inputs.

---

## 6. Why R1 is necessary

Current Phase 8 evidence indicates:

- ~186k accepted signals;
- ~25.4% signal coverage;
- pre-cost expectancy only slightly above zero;
- BASE modeled costs destroy that edge;
- M15 dominates trade count;
- all calendar years are negative after BASE costs;
- every symbol/timeframe/side bucket is negative after BASE costs;
- mirror-direction is worse, but still negative.

The research question is not:

```text
Which parameter combination makes the backtest green?
```

It is:

```text
Which measurable characteristics explain cost drag and weak trade quality?
```

---

## 7. Research-only diagnostic collector

Create research code under a new location such as:

```text
services/engine/research/baseline_diagnosis/
```

Suggested files:

```text
protocol.py
collector.py
analysis.py
report.py
verify.py
```

Tests:

```text
services/engine/tests/baseline_diagnosis/
```

Do not add logic to `app/signals`, `app/risk`, or `app/backtest`.

The collector may reuse the same Phase 8 segmented raw snapshots and replay the
accepted Phase 3 -> 4 -> 5 -> 7 pipeline.

Its purpose is to enrich each accepted historical trade with diagnostic fields
that `BacktestTrade` intentionally does not persist.

---

## 8. Required accepted-trade diagnostic record

For every accepted trade collect, without changing the decision:

### Identity

```text
symbol
timeframe
side
analysis_open_time
segment
```

### Signal quality

```text
raw_score
technical_score
signal_strength
contribution rule IDs
quality_reasons
```

### Feature context

At minimum:

```text
ema20
ema50
ema100
ema20_slope
ema50_slope
close_vs_ema100
rsi14
adx14
volume_zscore20
breakout_high20
breakdown_low20
atr14
structure_high20
structure_low20
```

Use the existing FeatureRow; do not invent indicators.

### Risk geometry

```text
reference_entry
risk_distance
risk_distance_bps
atr_bps
risk_distance_over_atr
structure_reference
structure_stop
minimum_stop
max_allowed_risk_distance
```

Definitions:

```text
risk_distance_bps =
    risk_distance / reference_entry * 10000

atr_bps =
    ATR14 / reference_entry * 10000
```

Use Decimal for all new research arithmetic.

### Phase 7 outcomes

For TP1 / TP2 / TP3:

```text
outcome
resolution
gross_r
net_r
cost_drag_r = gross_r - net_r
```

Do not recalculate outcome logic independently.

---

## 9. Mandatory reconciliation with accepted Phase 8

The R1 collector must prove that it is studying the exact same accepted trades
as Phase 8.

For each symbol + segment:

```text
accepted trade count == Phase 8 accepted count
```

Across all symbols/segments:

```text
accepted_signals == 186158
```

For TP policies, evaluated/insufficient counts must reconcile to the committed
Phase 8 evidence.

Aggregate BASE net expectancy produced from the diagnostic records must exactly
match the canonical Phase 8 JSON.

If any reconciliation fails:

```text
R1 = BLOCKED
```

Do not continue subgroup analysis.

---

## 10. Predeclared diagnostic dimensions

Analyze only the dimensions below in v0.1.

Do not dynamically create dozens of new cuts after seeing results.

### A. Timeframe

```text
M15
H1
H4
```

### B. Symbol

```text
BTCUSDT
ETHUSDT
BNBUSDT
SOLUSDT
```

### C. Side

```text
BUY
SELL
```

### D. Absolute technical score

Exact buckets:

```text
4
5
6
7
8
```

Do not merge/redefine buckets after seeing results.

### E. Signal-strength bucket

Derived directly from exact score:

```text
50
62
75
87
100
```

This is redundant by design and should reconcile with score.

### F. Full trend stack

```text
FULL_TREND_STACK
NO_FULL_TREND_STACK
```

Derive from contribution IDs:

```text
TREND_FULL_BULL
TREND_FULL_BEAR
```

### G. Breakout family

```text
BREAKOUT_OR_BREAKDOWN
NO_BREAKOUT_OR_BREAKDOWN
```

using:

```text
BREAKOUT_HIGH20
BREAKDOWN_LOW20
```

### H. Volume-confirmed breakout

```text
VOLUME_CONFIRMED_BREAKOUT
OTHER
```

using the existing volume confirmation contribution IDs.

### I. ADX bins

Freeze:

```text
ADX_LT_20
ADX_20_TO_LT_25
ADX_25_TO_LT_35
ADX_GE_35
```

### J. risk_distance_bps

Freeze:

```text
LT_25_BPS
25_TO_LT_50_BPS
50_TO_LT_100_BPS
100_TO_LT_200_BPS
GE_200_BPS
```

### K. ATR bps

Same bins:

```text
LT_25_BPS
25_TO_LT_50_BPS
50_TO_LT_100_BPS
100_TO_LT_200_BPS
GE_200_BPS
```

### L. risk_distance / ATR

Freeze:

```text
1.25_TO_LT_1.5
1.5_TO_LT_2.0
2.0_TO_LT_2.5
2.5_TO_3.0
```

Respect Phase 5 geometry.

### M. Outcome resolution

At minimum:

```text
TARGET_INTRABAR
STOP_INTRABAR
TARGET_GAP_CAPPED
STOP_GAP
LOWER_TIMEFRAME_TARGET
LOWER_TIMEFRAME_STOP
AMBIGUOUS_SL_FIRST
TIME_EXPIRED
```

---

## 11. Cost-drag diagnosis

For every diagnostic subgroup and TP policy compute:

```text
count
count_share
gross_expectancy_r
net_expectancy_r
cost_drag_r_mean
cost_drag_r_median
gross_profit_factor
net_profit_factor
expired_rate
win_rate
```

Primary quantity:

```text
cost_drag_r = gross_r - net_r
```

The goal is to determine whether the major problem is:

```text
A. almost no gross edge,
B. excessive cost relative to R,
C. excessive low-timeframe trade frequency,
D. weak score discrimination,
E. poor expiry/stop behavior,
or a combination.
```

---

## 12. Score monotonicity test

For score buckets 4..8 report:

```text
count
gross expectancy
BASE net expectancy
win rate
expired rate
mean risk_distance_bps
mean cost_drag_r
```

Do this overall and by timeframe.

Explicitly answer:

```text
Does signal_strength rank historical quality monotonically?
YES / NO / MIXED
```

with numeric evidence.

Do not interpret signal strength as calibrated probability.

---

## 13. Cost-to-risk diagnosis

Report the empirical relationship between:

```text
risk_distance_bps
```

and:

```text
cost_drag_r
```

At minimum:

- table by the fixed risk-distance bins;
- table by timeframe;
- median `risk_distance_bps`;
- median `cost_drag_r`.

Explicitly answer:

```text
Is BASE cost drag primarily large because R is small relative to transaction
costs?
YES / NO / MIXED
```

Do not fit an optimized threshold yet.

---

## 14. Frequency diagnosis

For each timeframe compute:

```text
accepted signals
signals per included calendar day
share of all accepted signals
gross expectancy
BASE net expectancy
median risk_distance_bps
median cost_drag_r
expired rate
```

Explicitly assess whether:

```text
M15 contributes disproportionate low-R/high-cost observations.
```

Do not call frequency itself bad.

---

## 15. Rule-contribution diagnosis

For every frozen signal contribution ID, report:

```text
trade count containing rule
gross expectancy
BASE net expectancy
cost drag
win rate
expired rate
```

At minimum include:

```text
TREND_FULL_BULL
TREND_FULL_BEAR
TREND_EMA20_ABOVE_EMA50
TREND_EMA20_BELOW_EMA50
PRICE_ABOVE_EMA100
PRICE_BELOW_EMA100
EMA_SLOPE_BULL
EMA_SLOPE_BEAR
RSI_BULL_ZONE
RSI_BEAR_ZONE
ADX_BULL_CONFIRM
ADX_BEAR_CONFIRM
BREAKOUT_HIGH20
BREAKDOWN_LOW20
VOLUME_BREAKOUT_CONFIRM
VOLUME_BREAKDOWN_CONFIRM
```

This is descriptive attribution only.
Do not claim causal contribution to profitability from overlapping rules.

---

## 16. Expiry diagnosis

For each timeframe and TP policy report:

```text
expired count
expired rate
mean gross R of expired
mean net R of expired
median gross R of expired
median net R of expired
```

Also report:

```text
expired positive gross R
expired zero gross R
expired negative gross R
```

Explicitly answer whether expiry is mostly:

```text
near-flat unfinished trades
or
meaningfully adverse trades
```

Do not change horizons in R1.

---

## 17. Gap / ambiguity diagnosis

Report separately:

```text
STOP_GAP
TARGET_GAP_CAPPED
AMBIGUOUS_SL_FIRST
LOWER_TIMEFRAME_TARGET
LOWER_TIMEFRAME_STOP
```

For each:

```text
count
share
gross expectancy
net expectancy
```

Purpose:

- ensure conservative ambiguity policy is not secretly dominating results;
- identify whether adverse gaps are material.

Do not modify Phase 7's outcome policy.

---

## 18. Predeclared interaction tables

Only these two-dimensional interactions are allowed in v0.1:

```text
timeframe × abs technical score
timeframe × risk_distance_bps bucket
timeframe × full-trend-stack flag
timeframe × breakout-family flag
side × abs technical score
```

Do not perform arbitrary combinatorial subset mining.

---

## 19. Sample-size rules

Freeze:

```text
MIN_DIAGNOSTIC_COUNT = 100
MIN_CANDIDATE_COUNT = 1000
```

Any diagnostic bucket below 100 gets:

```text
LOW_SAMPLE
```

Any potential candidate concept supported by fewer than 1000 discovery trades
must be labeled:

```text
INSUFFICIENT_FOR_PRIMARY_CANDIDATE
```

These are caution guardrails, not statistical-significance claims.

---

## 20. Candidate hypotheses — maximum three

After completing all predeclared diagnostics, propose at most:

```text
3 candidate changes
```

for future external review.

Allowed candidate families:

```text
A. strategy threshold change
   e.g. require stronger abs technical score

B. risk/economic filter
   e.g. minimum risk_distance_bps relative to modeled costs

C. rule-quality filter
   e.g. require full trend stack or another existing contribution family

D. supported-timeframe scope change
   e.g. research H1/H4 separately from M15
```

Do not invent new indicators in R1.

Do not combine more than two changes into one candidate.

Every candidate must state:

```text
candidate_id
proposed version impact
exact rule
why the diagnostic evidence motivates it
discovery sample size
2022–2025 discovery gross expectancy
2022–2025 discovery BASE net expectancy
known selection-bias warning
```

No candidate may be called profitable or validated.

---

## 21. Version-impact analysis

For each candidate specify which version(s) would need to change.

Examples:

```text
score threshold changes
-> strategy_version bump required

minimum risk_distance_bps filter
-> risk_version bump required

new execution assumption
-> backtest_version bump required (not expected here)

timeframe product scope only
-> explain whether strategy contract changes
```

Do not implement any version bump yet.

---

## 22. Candidate ranking

Freeze these qualitative criteria:

```text
1. materially improves BASE net expectancy on discovery data
2. retains >= 1000 discovery trades
3. improvement appears across >= 3 symbols
4. improvement appears across >= 2 calendar years
5. does not depend on one isolated side
6. has a simple economically interpretable rationale
```

Rank each:

```text
PRIMARY
SECONDARY
REJECT
```

A candidate may be REJECT even if its in-sample expectancy is positive.

---

## 23. Do not test combinations against 2026

R1 must not read the 2026 holdout.

No acquisition request may use dates in:

```text
[2026-01-01, 2026-09-01)
```

or later.

Add tests and a runtime guard.

This is the main protection against converting diagnosis into post-hoc
overfitting.

---

## 24. R1 evidence files

Generate:

```text
services/engine/research/baseline_diagnosis/results/
├── DIAGNOSIS_PROTOCOL.json
├── BASELINE_DIAGNOSIS.json
├── BASELINE_DIAGNOSIS.md
├── CANDIDATE_HYPOTHESES.md
└── RECONCILIATION.json
```

Do not overwrite Phase 8 results.
Do not commit raw candle snapshots.

---

## 25. Required report questions

`BASELINE_DIAGNOSIS.md` must answer with numbers:

```text
1. How much of the failure is cost drag vs weak gross edge?
2. Which timeframe contributes most of the negative net R?
3. Does technical score rank trade quality?
4. Is cost drag strongly associated with small R in basis points?
5. Are full-trend-stack trades materially different?
6. Are breakout/volume-confirmed trades materially different?
7. What role does expiry play?
8. Do gap/ambiguity resolutions materially drive losses?
9. Which diagnostic effects repeat across symbols and years?
10. What are the <=3 defensible candidate hypotheses for v0.2 research?
```

---

## 26. Reconciliation requirements

All must pass:

```text
diagnostic accepted count == 186158

Phase 8 TP1 evaluated count == diagnostic TP1 evaluated count
Phase 8 TP2 evaluated count == diagnostic TP2 evaluated count
Phase 8 TP3 evaluated count == diagnostic TP3 evaluated count

overall TP1/TP2/TP3 BASE net expectancy exact-match Phase 8 JSON
```

Also reconcile:

```text
sum exact-score buckets == total accepted/evaluated as applicable
sum timeframe buckets == overall
sum symbol buckets == overall
sum side buckets == overall
```

If not:

```text
Status = BLOCKED
```

---

## 27. Selection-bias warning

The report must explicitly state:

- all candidate hypotheses were generated from already-observed 2022–2025 data;
- discovery metrics are optimistically biased;
- none are validated;
- only the frozen 2026 holdout may be used for the next candidate gate;
- if a candidate fails the 2026 holdout, do not tune it against that same
  holdout and rerun.

---

## 28. Future holdout gate proposal

Do not run the holdout, but predeclare a proposed future gate for one reviewed
candidate:

```text
2026 holdout evaluated trades >= 100
BASE net expectancy > 0
BASE net profit factor > 1
STRESS_MEDIUM net expectancy > 0

candidate BASE net expectancy
> trend-baseline-v0.1 BASE net expectancy
on the same holdout protocol

no leakage-critical fail
```

If candidate changes opportunity selection, report both candidate and frozen
v0.1 comparator honestly.

Do not run this gate in R1.

---

## 29. Tests

Add deterministic tests for:

- R1 refuses 2026+ diagnostic data;
- collector reproduces accepted Phase 8 trade identities;
- contribution extraction deterministic;
- `risk_distance_bps` exact Decimal formula;
- `atr_bps` exact Decimal formula;
- `cost_drag_r = gross_r - net_r`;
- score buckets cover 4..8 exactly;
- risk-distance bins cover boundaries exactly;
- ADX bins exact;
- subgroup count reconciliation;
- sample flags;
- expiry diagnosis;
- resolution diagnosis;
- allowed interaction tables only;
- maximum 3 candidates;
- candidate requires >=1000 discovery trades for PRIMARY eligibility;
- no candidate implementation occurs;
- Phase 8 evidence files unchanged.

No live Binance in CI.

---

## 30. No production change

At completion explicitly run:

```bash
git diff a6382c16cd06b774bffed1e06beaa08b77bbd8b1 --   services/engine/app   services/engine/alembic
```

Expected:

```text
empty
```

Research code/docs/tests may change.

---

## 31. Documentation

Update:

```text
CURRENT_PHASE.md
README.md
docs/ROADMAP.md
docs/DECISIONS.md
docs/TESTING_STRATEGY.md
docs/BASELINE_EVALUATION.md
```

Add a canonical pointer such as:

```text
docs/BASELINE_DIAGNOSIS.md
```

Do not alter the Phase 8 empirical result.

Correct the roadmap Phase 7 status row to DONE.

Keep Phase 9 locked.

---

## 32. Validation

Run:

```bash
./.venv/bin/ruff check .
./.venv/bin/pytest -q
```

With PostgreSQL configured, all existing tests must remain green.

Also run the real 2022–2025 R1 diagnosis using the exact Phase 8 v0.2 dataset.

No live Binance is required if verified snapshots remain available.

If reacquisition is necessary, acquire only the exact v0.2 2022–2025 segments.

Never request 2026 data.

---

## 33. Git

After reconciliation, diagnosis, candidate generation, holdout protection,
production diff audit, and tests all pass:

```text
research: diagnose VSignal baseline failure
```

Push to:

```text
origin/main
```

Do not amend Phase 8.
Do not force push.

Verify CI.

---

## 34. Required final report

Return:

# VSignal R1 Baseline Diagnosis Report

## Status
PASS / FAIL / BLOCKED

## Phase state

## Frozen evidence
Confirm Phase 8 result remains unchanged.

## Diagnosis protocol
- diagnosis version
- discovery window
- frozen future holdout
- diagnostic dimensions
- sample thresholds

## Reconciliation
Exact counts and expectancy match vs Phase 8.

## Cost drag
- gross vs net
- cost_drag_r
- risk-distance relationship

## Timeframe diagnosis
M15 / H1 / H4.

## Score diagnosis
Score 4 / 5 / 6 / 7 / 8.
Answer monotonicity.

## Rule diagnosis
Full trend, breakout, volume, ADX, contribution families.

## Expiry / resolution diagnosis

## Cross-symbol / cross-year repeatability

## Candidate hypotheses
Maximum three.
For each:
- exact rule
- version impact
- sample size
- discovery metrics
- consistency
- caveat

## Recommended next action
Choose exactly one:
- FREEZE_ONE_CANDIDATE_FOR_2026_HOLDOUT
- MORE_DIAGNOSIS_REQUIRED
- ABANDON_RULE_BASELINE_REDESIGN_AND_PROCEED_TO_ML_RESEARCH

Do not implement the candidate in this task.

## 2026 holdout
Explicit proof it was not accessed.

## Tests
- ruff
- pytest
- R1 tests
- existing Phase 8 tests

## Frozen-code audit
Expected empty production diff.

## Dependencies
Expected: None.

## Git
- full SHA
- message
- working tree
- push

## CI

## Scope

`Did you implement a new strategy/risk/backtest version?`
Expected: `No.`

`Did you access the 2026 holdout?`
Expected: `No.`

`Did you begin Phase 9?`
Expected: `No.`

## Review handoff

End exactly:

`R1 baseline diagnosis is ready for external research review. No strategy candidate is implemented and the 2026 holdout remains untouched. Phase 9 remains locked.`

---

## 35. Final instruction

A valid R1 result may conclude:

```text
there is no defensible simple v0.2 candidate
```

That is acceptable.

Do not search until something profitable appears.

The objective is to understand why `trend-baseline-v0.1` failed and produce at
most a small number of falsifiable candidate hypotheses for a later, genuinely
out-of-sample 2026 test.
