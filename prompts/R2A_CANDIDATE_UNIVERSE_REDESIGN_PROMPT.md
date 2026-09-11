# VSignal — R2A Claude Code Prompt
## Candidate Universe Redesign — Independent Full-Market Direction Dataset v0.1

Use **Ponytail FULL**.

Repository:
`Viqahh/VSignal`

Expected starting HEAD:
`715d0bc5008de9ffc1b5b7c5ac2544119203de5d`

External review has accepted:

```text
Phase 12A = DONE / ACCEPTED
Phase 12A disposition = NOT_SUPPORTED_FOR_INTERNAL_TEST

Phase 12R = DONE / ACCEPTED
Phase 12R disposition = NOT_SUPPORTED_FOR_INTERNAL_TEST

Phase 12B = LOCKED / DO NOT RUN
2025 MODEL PERFORMANCE = UNCONSUMED
2026 EXTERNAL HOLDOUT = UNTOUCHED
```

External review now chooses:

```text
R2 — Candidate Universe Redesign
```

R2 hypothesis:

> The ML studies may be constrained because they only rank/filter candidates
> already selected by `trend-baseline-v0.1`, whose candidate universe itself
> is economically unsupported.

This prompt implements **R2A only**:

```text
R2A — Independent Full-Market Direction Dataset
```

R2A builds and freezes a new candidate universe and dataset.
It does **not** train a predictive model.
R2B remains locked pending external schema/leakage review.

---

# 1. Research objective

Build a new development dataset where **every eligible closed market candle**
is a prediction opportunity.

Do not require:

```text
trend-baseline-v0.1 BUY
trend-baseline-v0.1 SELL
risk-v0.1 accepted plan
```

for row inclusion.

The R2A dataset asks:

> After candle `t` closes, using the next candle open as the label reference,
> which meaningful ATR-normalized direction is reached first within the
> frozen horizon: upward, downward, or neither?

The direction class is:

```text
BUY
SELL
NO_TRADE
```

This is a research label, not a production recommendation.

---

# 2. New dataset versions

Do not modify accepted Phase 11 data/evidence.

Freeze:

```text
R2_DATASET_PROTOCOL_VERSION = "r2-full-market-dataset-v0.1"
R2_FEATURE_SCHEMA_VERSION   = "r2-market-features-v0.1"
R2_LABEL_VERSION            = "r2-first-touch-direction-v0.1"
R2_SPLIT_VERSION            = "r2-chronological-split-v0.1"
R2_DATASET_PREFIX           = "vsignal-r2-dataset-v1"
```

---

# 3. Mandatory reading

Read completely before implementation:

1. `CLAUDE.md`
2. `AGENTS.md`
3. `CURRENT_PHASE.md`
4. `docs/RESEARCH_AND_SYSTEM_SPEC.md`
   - §7 Market Data Strategy
   - feature-engine sections
   - backtesting sections
   - §20 Predictive ML
   - §20.2 ML target
   - §20.3 dataset columns
   - §20.4 leakage controls
5. `docs/FEATURE_SPEC.md`
6. `docs/SIGNAL_SPEC.md`
7. `docs/RISK_SPEC.md`
8. `docs/BACKTEST_METHOD.md`
9. `docs/BASELINE_EVALUATION.md`
10. `docs/BASELINE_DIAGNOSIS.md`
11. `docs/ML_DATASET_SPEC.md`
12. `docs/ML_MODEL_DEVELOPMENT_PROTOCOL.md`
13. `docs/ML_MODEL_DEVELOPMENT_RESULTS.md`
14. `docs/ML_ECONOMIC_TARGET_RESEARCH.md`
15. `docs/DATA_SOURCES.md`
16. `docs/DECISIONS.md`
17. `docs/ROADMAP.md`
18. `docs/TESTING_STRATEGY.md`
19. `services/engine/app/features/`
20. `services/engine/app/backtest/barriers.py`
21. `services/engine/research/phase8/`
22. `services/engine/research/ml_dataset/`
23. `services/engine/research/ml_model/`
24. `services/engine/research/ml_economic_target/`

Save this exact prompt as:

```text
prompts/R2A_CANDIDATE_UNIVERSE_REDESIGN_PROMPT.md
```

Create:

```text
reviews/R2A_REVIEW_CHECKLIST.md
```

---

# 4. Phase state

At start:

```text
Phase 12A = DONE / ACCEPTED
Phase 12R = DONE / ACCEPTED
Phase 12B = LOCKED / DO NOT RUN

R2A = ACTIVE
R2B = LOCKED

2025 MODEL PERFORMANCE = UNCONSUMED
2026 EXTERNAL HOLDOUT = UNTOUCHED
```

At successful completion:

```text
R2A = REVIEW_PENDING
R2B = LOCKED pending external review
```

Do not mark R2A DONE before external review.

---

# 5. Frozen accepted evidence / production

Do not change behavior under:

```text
services/engine/app/
services/engine/alembic/
```

Do not change accepted evidence under:

```text
services/engine/research/phase8/results/
services/engine/research/baseline_diagnosis/results/
services/engine/research/ml_dataset/results/
services/engine/research/ml_model/results/
services/engine/research/ml_economic_target/results/
```

Do not change accepted versions:

```text
features-v0.1
trend-baseline-v0.1
risk-v0.1
backtest-v0.1
baseline-eval-v0.2
baseline-diagnosis-v0.1
ml-dataset-v0.1
ml-model-development-v0.1
ml-economic-target-v0.1
```

R2A is additive research code only.

---

# 6. Source data

Reuse only the accepted Binance Spot Phase 8 v0.2 segmented snapshot source:

```text
phase8-dataset-v2:
d219eefa267591d4fb1734fae364147c40c6e97122c07cfcb405cb47c17a73ec
```

Symbols:

```text
BTCUSDT
ETHUSDT
BNBUSDT
SOLUSDT
```

Timeframes:

```text
M15
H1
H4
```

Preserve the accepted 2023 Binance incident exclusion and segmentation exactly.

No interpolation.
No synthetic candles.
No alternate provider.

---

# 7. Development period

R2A may build only:

```text
2022-01-01T00:00:00Z
<= analysis_open_time
<
2025-01-01T00:00:00Z
```

Do not build/evaluate a 2025 R2 dataset yet.

Do not compute:

```text
2025 class balance
2025 target distribution
2025 labels
2025 predictions
2025 performance
```

The 2025 period remains reserved for future one-shot R2 internal testing.

2026 remains untouched.

---

# 8. Full-market candidate universe

A candidate opportunity exists when:

1. the analysis candle is closed;
2. `features-v0.1` returns `FeatureRow.is_ready == true`;
3. the row belongs to an approved 2022–2024 source segment;
4. the next base candle exists for the label reference;
5. the label horizon remains inside allowed source/time boundaries.

Do **not** call `evaluate_signal()` to decide whether a row exists.

Do **not** require Phase 4 direction.

Do **not** require Phase 5 risk acceptance.

This is the defining R2 change.

---

# 9. Prediction timestamp

Freeze:

```text
prediction happens after candle t closes
and before candle t+1 opens
```

Only information available through candle `t` may enter X.

The following are label/audit only:

```text
next-bar open
future candles
barriers
future outcome
direction label
resolution
```

---

# 10. Label entry reference

For label construction only:

```text
reference_entry = next base candle open
```

This matches the accepted Phase 7 next-bar-open convention.

`reference_entry` is future information relative to prediction time and must
never be a model feature.

---

# 11. ATR directional barrier

Use only causal:

```text
ATR14(t)
```

Freeze:

```text
R2_DIRECTION_BARRIER_ATR = 1.0
```

Compute:

```text
D = ATR14(t) * 1.0

upper_barrier = reference_entry + D
lower_barrier = reference_entry - D
```

Require:

```text
ATR14(t) > 0
reference_entry > 0
lower_barrier > 0
```

This is a **direction-label barrier**, not a `risk-v0.1` stop/target.

Do not tune the ATR multiple after seeing class distribution.

Any future change requires a new label version.

---

# 12. Frozen horizon

Reuse the accepted temporal style horizon:

```text
M15 -> 12 bars
H1  -> 12 bars
H4  -> 30 bars
```

Compute deterministic:

```text
label_expires_at
```

from the analysis candle close.

The first evaluated future candle is the next-bar entry candle.

Do not tune the horizon.

---

# 13. Label contract

Freeze exactly:

```text
BUY
SELL
NO_TRADE
UNAVAILABLE
```

### BUY

Upper barrier is reached before lower barrier within the complete horizon.

### SELL

Lower barrier is reached before upper barrier within the complete horizon.

### NO_TRADE

Neither barrier is reached before expiry and the full horizon is present.

### UNAVAILABLE

No defensible class can be assigned because of one of:

```text
missing next-bar entry
truncated horizon
unresolved same-bar ambiguity
forbidden 2023-segment crossing
forbidden 2025-boundary crossing
invalid source coverage
```

`UNAVAILABLE` is audit-only and not a future training class.

---

# 14. Critical ambiguity policy

Do **not** use Phase 7's terminal `AMBIGUOUS_SL_FIRST` fallback for direction
labels.

That fallback is appropriate for conservative trade P&L, but would bias a
symmetric direction label.

Freeze R2 policy:

```text
LOWER_TIMEFRAME_THEN_UNAVAILABLE
```

If one base candle touches both barriers:

1. attempt approved complete/OHLC-consistent lower-timeframe resolution;
2. if order is defensible -> BUY or SELL;
3. if finest usable candle is still ambiguous -> `UNAVAILABLE_AMBIGUOUS`;
4. never guess direction.

---

# 15. Lower-timeframe hierarchy

Reuse the accepted hierarchy:

```text
H4 -> M15, then H1
H1 -> M15
M15 -> none
```

Lower-timeframe coverage must reconstruct the base candle exactly:

```text
first lower open == base open
last lower close == base close
max(lower.high) == base.high
min(lower.low) == base.low
full temporal coverage
```

Do not modify `app/backtest/barriers.py`.

Implement a research-only R2 resolver.

For unambiguous cases, add cross-check tests against accepted Phase 7 scan
semantics.

Where Phase 7 would fall back to SL-first, R2 must diverge to UNAVAILABLE.

---

# 16. Gap and intrabar semantics

Evaluate every future candle open first.

If open:

```text
>= upper_barrier
```

label BUY.

If open:

```text
<= lower_barrier
```

label SELL.

Then evaluate high/low intrabar touches.

Use deterministic occurrence timestamps following existing Phase 7 conventions:

```text
gap -> candle.open_time
intrabar -> candle.close_time
```

---

# 17. Complete vs truncated horizon

Use only future candles with:

```text
close_time <= label_expires_at
```

If no barrier is touched:

```text
complete horizon -> NO_TRADE
truncated horizon -> UNAVAILABLE_TRUNCATED
```

Never convert incomplete future data into NO_TRADE.

---

# 18. 2023 incident boundary

Do not resolve labels across the approved 2023 exchange-incident exclusion.

Do not carry feature state across the incident.

A row near Segment A end whose future horizon cannot complete before the
segment boundary is unavailable.

Never use Segment B to finish a Segment A label.

---

# 19. 2025 boundary

R2A must not use 2025 candles to label December 2024 rows.

Require for label availability:

```text
label_expires_at < 2025-01-01T00:00:00Z
```

If the theoretical horizon reaches or crosses the boundary:

```text
UNAVAILABLE_BOUNDARY
```

Do not inspect 2025 future candles.

---

# 20. Independent R2 model feature schema

Freeze:

```text
R2_FEATURE_SCHEMA_VERSION = "r2-market-features-v0.1"
```

Categorical context:

```text
symbol
timeframe
```

Numeric/boolean causal features — exactly 23:

```text
close_vs_ema20
close_vs_ema50
close_vs_ema100

ema20_slope
ema50_slope

rsi14

atr14_pct
bb_position20
bb_width20
return_volatility20

adx14
plus_di14
minus_di14

distance_to_structure_high20
distance_to_structure_low20
breakout_high20
breakdown_low20

volume_change_1
volume_zscore20

return_1
return_3
return_12
return_24h_equivalent
```

No absolute raw price.

---

# 21. Exclude deterministic-baseline-derived fields

These must not be part of R2 X:

```text
side
raw_score
technical_score
signal_strength
```

Reason:

R2 is specifically testing whether the old baseline-gated candidate universe
was the bottleneck.

Reintroducing baseline score/side into X would weaken that independence.

Prefer not to call Phase 4 at all during R2A dataset generation.

If baseline metadata is ever added later for comparison, it must be audit-only.

---

# 22. Prohibited model fields

Explicitly prohibit from X:

```text
side
raw_score
technical_score
signal_strength

reference_entry
upper_barrier
lower_barrier
barrier_distance
label_expires_at
direction_class
resolution
occurred_at

any future OHLC value
any future return
```

The loader must use an allowlist.

Never use "all numeric columns except label."

---

# 23. Row schema

Recommended structure:

```json
{
  "row_id": "vsignal-r2-row-v1:...",
  "identity": {
    "analysis_open_time": "...",
    "analysis_close_time": "...",
    "symbol": "BTCUSDT",
    "timeframe": "H1",
    "segment": "SEGMENT_A"
  },
  "features": {
    "... exactly the frozen 23 fields ..."
  },
  "label": {
    "label_version": "r2-first-touch-direction-v0.1",
    "label_available": true,
    "direction_class": "BUY",
    "resolution": "UPPER_FIRST",
    "label_expires_at": "..."
  },
  "audit": {
    "reference_entry": "...",
    "atr14": "...",
    "barrier_distance": "...",
    "upper_barrier": "...",
    "lower_barrier": "...",
    "occurred_at": "..."
  }
}
```

---

# 24. Deterministic row ID

Create from:

```text
r2-row-v1
symbol
timeframe
analysis_open_time
feature_version
r2_feature_schema_version
r2_label_version
```

Canonical SHA-256.

Format:

```text
vsignal-r2-row-v1:<64 lowercase hex>
```

No UUID/randomness.

Assert uniqueness.

---

# 25. Resolution contract

At minimum support:

```text
UPPER_GAP
LOWER_GAP
UPPER_INTRABAR
LOWER_INTRABAR
LOWER_TIMEFRAME_UPPER
LOWER_TIMEFRAME_LOWER
TIME_EXPIRED
UNAVAILABLE_AMBIGUOUS
UNAVAILABLE_TRUNCATED
UNAVAILABLE_NO_ENTRY
UNAVAILABLE_BOUNDARY
```

Resolution is label/audit metadata, never X.

---

# 26. Chronological splits

Freeze:

```text
R2_SPLIT_VERSION = "r2-chronological-split-v0.1"
```

WF1:

```text
TRAIN      [2022-01-01, 2023-01-01)
VALIDATION [2023-01-01, 2024-01-01)
```

WF2:

```text
TRAIN      [2022-01-01, 2024-01-01)
VALIDATION [2024-01-01, 2025-01-01)
```

Fold eligibility requires:

```text
analysis_open_time in window
label_available == true
label_expires_at < window_end
```

Use theoretical expiry for purging, not actual first-touch time.

---

# 27. Future internal test

Reserve:

```text
2025-01-01 <= t < 2026-01-01
```

for future R2 one-shot internal testing.

Do not build the 2025 R2 dataset in R2A.

Do not report 2025 class distribution.

The same frozen generator may be applied later only after R2 model-selection
protocol is frozen and externally reviewed.

---

# 28. External holdout

Keep:

```text
2026-01-01T00:00:00Z
to
2026-09-01T00:00:00Z
```

untouched.

No acquisition.
No labels.
No inspection.

---

# 29. Package structure

Create:

```text
services/engine/research/r2_dataset/
```

Suggested modules:

```text
__init__.py
protocol.py
schema.py
resolver.py
collector.py
splits.py
serialize.py
loader.py
leakage.py
build.py
verify.py
report.py
```

Tests:

```text
services/engine/tests/r2_dataset/
```

No production inference code.

---

# 30. Raw and committed artifacts

Raw rows are gitignored:

```text
services/engine/research/r2_dataset/data/r2-full-market-dataset-v0.1/
    rows.jsonl.gz
```

Commit:

```text
services/engine/research/r2_dataset/results/
├── R2_DATASET_PROTOCOL.json
├── R2_DATASET_SCHEMA.json
├── R2_DATASET_MANIFEST.json
├── R2_SPLIT_MANIFEST.json
├── R2_CLASS_DISTRIBUTION.json
├── R2_UNAVAILABLE_REASONS.json
├── R2_RECONCILIATION.json
├── R2_LEAKAGE_AUDIT.md
└── R2_DATASET_BUILD_REPORT.md
```

Do not commit raw row data.

---

# 31. Canonical serialization

Use deterministic canonical JSONL:

```text
UTF-8
sorted keys
canonical UTC
finite feature values
canonical Decimal strings for audit
one object per line
```

Sort rows:

```text
analysis_open_time ASC
symbol ASC
timeframe ASC
```

Hash the uncompressed canonical JSONL bytes.

Dataset version:

```text
vsignal-r2-dataset-v1:<sha256>
```

Gzip metadata must not change dataset identity.

---

# 32. Manifest fields

Include:

```text
dataset_protocol_version
dataset_version
feature_schema_version
label_version
split_version

source_phase8_dataset_id
source_snapshot_hashes
feature_version

development_start
development_end

candidate_opportunity_count
label_available_count
unavailable_count

BUY_count
SELL_count
NO_TRADE_count

symbols
timeframes
first_analysis_time
last_analysis_time

barrier_atr_multiple
horizon_mapping

canonical_rows_sha256
schema_sha256
split_manifest_sha256

2025_model_performance_consumed = false
2026_holdout_accessed = false
```

Wall-clock metadata must not affect dataset identity.

---

# 33. Candidate-universe reconciliation

For every symbol/timeframe/segment report:

```text
source candle count
feature-ready count
candidate opportunities
missing-next-entry count
boundary-unavailable count
truncated count
ambiguous count
label-available count
BUY count
SELL count
NO_TRADE count
```

There must be no Phase 4 accepted-signal reconciliation because Phase 4 no
longer defines the universe.

---

# 34. Class distribution

Report:

```text
overall
by symbol
by timeframe
by calendar year
by symbol × timeframe
by WF1/WF2 membership
```

For:

```text
BUY
SELL
NO_TRADE
UNAVAILABLE
```

Also report:

```text
BUY/SELL ratio
directional share
NO_TRADE share
unavailable share
```

Do not rebalance or change the label after seeing these numbers.

---

# 35. Phase 4 / Phase 5 independence test

Add a high-value test proving candidate inclusion is independent of:

```text
evaluate_signal()
risk-v0.1
```

For example, make Phase 4 evaluation unavailable/fail in the test environment
and prove R2A still creates the same candidate rows.

R2A collector must not import Phase 4 for inclusion.

R2A collector must not call Phase 5 for inclusion.

---

# 36. Causality tests

Prove:

1. future candle changes may alter label;
2. future candle changes cannot alter FeatureRow(t);
3. next-bar open never appears in X;
4. barrier prices never appear in X;
5. label/resolution never appear in X;
6. features depend only on history through t;
7. Phase 4 output cannot alter R2 row inclusion.

---

# 37. Resolver tests

Mandatory cases:

```text
upper gap -> BUY
lower gap -> SELL
upper-only intrabar -> BUY
lower-only intrabar -> SELL
neither -> NO_TRADE
truncated -> UNAVAILABLE
missing next entry -> UNAVAILABLE
both barriers M15 -> UNAVAILABLE_AMBIGUOUS
both barriers H1 resolved by valid M15 -> correct direction
both barriers H4 resolved by valid M15/H1 -> correct direction
incomplete lower-TF coverage -> UNAVAILABLE
OHLC-inconsistent lower-TF coverage -> UNAVAILABLE
2023 incident boundary cannot be crossed
2025 boundary cannot be crossed
```

No unresolved case may silently become BUY or SELL.

---

# 38. Determinism

Build the real R2A dataset twice.

Require identical:

```text
row count
row IDs
row order
features
labels
resolutions
unavailable reasons
canonical bytes
dataset hash
class distribution
split manifest
```

Also reorder source symbol processing and require identical output.

---

# 39. Boundary tests

Use strict inequalities:

```text
analysis_open_time < 2025-01-01T00:00:00Z

label available only when:
label_expires_at < 2025-01-01T00:00:00Z

fold eligibility only when:
label_expires_at < fold_end
```

Add equality boundary tests.

Do not silently use `<=`.

---

# 40. No model training in R2A

Do not:

```text
train Logistic Regression
train XGBoost
train Ridge
fit a scaler for model training
fit an encoder for model training
calculate ROC/PR AUC
choose threshold
choose class weight
choose retention policy
calibrate probability
```

R2A ends at a reviewed dataset.

---

# 41. No profitability claim

The R2A label means:

```text
first ±1 ATR direction within horizon
```

It does not mean a production strategy is profitable.

Do not claim:

```text
profitable
validated edge
positive expectancy
```

from class balance.

---

# 42. Leakage audit

Generate at least:

```text
1. Phase 8 source identity exact
2. approved symbols/timeframes only
3. only 2022–2024 R2A opportunities
4. no 2025 labels/statistics
5. no 2026 access
6. candidate inclusion independent of Phase 4
7. candidate inclusion independent of Phase 5
8. X exactly 23 + symbol/timeframe
9. raw_score absent from X
10. technical_score absent from X
11. signal_strength absent from X
12. side absent from X
13. next-bar entry absent from X
14. barriers absent from X
15. labels/resolution absent from X
16. FeatureRow(t) causal only
17. next-bar open used only by labeler
18. barrier uses ATR14(t) only
19. unresolved ambiguity -> UNAVAILABLE
20. lower-TF resolution requires full OHLC consistency
21. incident segmentation preserved
22. truncated horizon != NO_TRADE
23. 2025 boundary does not use 2025 candles
24. fold purge uses theoretical expiry
25. deterministic dataset hash
26. deterministic row IDs
27. input-order independence
28. accepted prior evidence unchanged
29. production code unchanged
30. no model training
```

Any critical FAIL:

```text
R2A = BLOCKED
```

---

# 43. Real R2A build

Synthetic tests are insufficient.

Run the real build using approved 2022–2024 snapshots for:

```text
4 symbols × M15/H1/H4
```

Generate all manifests/evidence.

Run a second real build for determinism.

Do not build a 2025 dataset.

---

# 44. Required console summary

Print:

```text
R2A protocol:
r2-full-market-dataset-v0.1

Source:
phase8-dataset-v2:d219...

Period:
2022-01-01 .. 2025-01-01 exclusive

Candidate opportunities: ...
Label available: ...
Unavailable: ...

BUY: ...
SELL: ...
NO_TRADE: ...

Ambiguous unavailable: ...
Truncated unavailable: ...
Boundary unavailable: ...

WF1 train / validation: ...
WF2 train / validation: ...

Dataset:
vsignal-r2-dataset-v1:...

Leakage audit:
PASS

2025 model performance consumed:
NO

2026 external holdout accessed:
NO
```

---

# 45. Dependencies

Expected:

```text
None
```

Use existing project dependencies.

Do not add pandas.

---

# 46. No DB migration

Do not create migration `0003`.

R2A is a research dataset only.

---

# 47. Documentation

Update:

```text
CURRENT_PHASE.md
README.md
docs/ROADMAP.md
docs/DECISIONS.md
docs/TESTING_STRATEGY.md
docs/DATA_SOURCES.md
```

Create:

```text
docs/R2_CANDIDATE_UNIVERSE_SPEC.md
```

Document:

```text
R2A removes Phase 4/Phase 5 gating.
R2A uses every eligible feature-ready candle.
R2A has a new independent first-touch direction label.
R2A uses only 2022–2024 development data.
2025 model performance remains unconsumed.
2026 remains untouched.
```

Do not create a model card.

---

# 48. Frozen-code/evidence audit

Before commit compare against:

```text
715d0bc5008de9ffc1b5b7c5ac2544119203de5d
```

Expected no changes under:

```text
services/engine/app/
services/engine/alembic/

services/engine/research/phase8/results/
services/engine/research/baseline_diagnosis/results/
services/engine/research/ml_dataset/results/
services/engine/research/ml_model/results/
services/engine/research/ml_economic_target/results/
```

---

# 49. Validation

Run:

```bash
./.venv/bin/ruff check .
./.venv/bin/pytest -q
```

Preserve PostgreSQL integration coverage.

Run the real R2A dataset build separately.

No live HTTP in CI.

---

# 50. Git

Only after:

```text
real build complete
source hashes verified
reconciliation PASS
leakage audit PASS
second build deterministic
2025 model performance unconsumed
2026 untouched
tests green
frozen production/evidence diff clean
```

commit.

Preferred message:

```text
research: build VSignal R2 full-market direction dataset
```

Push to:

```text
origin/main
```

No amend.
No force push.

Verify CI.

---

# 51. Required final report

Return:

# VSignal R2A Candidate Universe Redesign Report

## Status
PASS / FAIL / BLOCKED

## Phase state
Confirm:
- Phase 12A DONE/ACCEPTED
- Phase 12R DONE/ACCEPTED
- Phase 12B LOCKED
- R2A REVIEW_PENDING
- R2B LOCKED
- 2025 model performance UNCONSUMED
- 2026 external holdout UNTOUCHED

## Protocol
- dataset protocol version
- feature schema version
- label version
- split version
- ATR barrier multiple
- horizon mapping

## Candidate universe
Explain exactly why every feature-ready candle is an opportunity and why
Phase 4 / Phase 5 do not gate inclusion.

## Model-input schema
List:
- 23 market-state numeric/boolean features
- symbol/timeframe categorical context

Confirm absence of:
- side
- raw_score
- technical_score
- signal_strength
- future/audit fields

## Direction label
Explain:
- next-bar-open reference
- ±1.0 ATR barriers
- BUY / SELL / NO_TRADE
- UNAVAILABLE behavior

## Ambiguity policy
Explain:
- lower timeframe first
- unresolved ambiguity -> UNAVAILABLE
- never SL-first direction assignment

## Real dataset build
- source identity
- candidate opportunities
- available labels
- unavailable
- BUY count/rate
- SELL count/rate
- NO_TRADE count/rate
- unavailable reason counts
- dataset hash/version

## Reconciliation
By symbol/timeframe/segment.

## Class distribution
Overall and subgroup observations.
No post-hoc retuning.

## Chronological splits
- WF1 counts
- WF2 counts
- purged counts
- theoretical-horizon purge

## 2025
State:

`2025 MODEL PERFORMANCE: UNCONSUMED`

Confirm no 2025 candles were used to resolve late-2024 labels.

## 2026
State:

`EXTERNAL HOLDOUT: UNTOUCHED`

## Leakage audit
All items.

## Determinism
- second build
- hash equality
- row ID equality
- input-order independence

## Files
Code/evidence/docs.

## Tests
- ruff
- local pytest
- PostgreSQL CI
- R2A test count

## Dependencies
Expected: None.

## Frozen-code/evidence audit
Exact diff result from starting SHA.

## Git
- full SHA
- message
- working tree
- push

## CI
Exact GitHub Actions result.

## Scope

`Did you train any R2 model?`
Expected: `No.`

`Did Phase 4 determine candidate inclusion?`
Expected: `No.`

`Did Phase 5 determine candidate inclusion?`
Expected: `No.`

`Did you compute/use 2025 model-performance information?`
Expected: `No.`

`Did you use 2025 candles to label late-2024 rows?`
Expected: `No.`

`Did you access 2026?`
Expected: `No.`

`Did you begin R2B?`
Expected: `No.`

## Review handoff

If PASS, end exactly:

`R2A full-market candidate-universe dataset is ready for external schema/leakage review. No R2 predictive model has been trained, 2025 model-performance remains unconsumed, and the 2026 external holdout remains untouched. R2B remains locked.`

If BLOCKED, end exactly:

`R2A is blocked and ready for external review. No R2 predictive model has been trained, 2025 model-performance remains unconsumed, and the 2026 external holdout remains untouched. R2B remains locked.`

---

# 52. Final instruction

Do not optimize the label after seeing class distribution.

R2A freezes one independent directional question:

```text
At next-bar-open reference,
which ±1.0 ATR barrier is reached first
within the frozen timeframe horizon?
```

The purpose is to create a candidate universe no longer constrained by the
economically unsupported deterministic baseline.

A boring, deterministic, auditable dataset is the correct result.

Do not train a model until this new universe is externally reviewed.
