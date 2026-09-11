# VSignal — Phase 11 Claude Code Prompt
## ML Dataset Pipeline — Causal Meta-Label Dataset v0.1

Use **Ponytail FULL**.

Repository:
`Viqahh/VSignal`

Expected starting HEAD:
`0fb40e4c14ad156c9e27caa885deed12b1dab005`

External research review has accepted:

```text
Phase 0–8 = DONE
R1 Baseline Diagnosis = DONE
```

Key accepted findings:

```text
trend-baseline-v0.1 / backtest-v0.1
2022–2025 BASE-cost result = NOT_SUPPORTED

R1:
- accepted signals = 186158
- TP1 BASE net expectancy ≈ -0.278 R
- TP2 BASE net expectancy ≈ -0.275 R
- TP3 BASE net expectancy ≈ -0.274 R
- score monotonicity = MIXED
- cost-to-risk problem = YES
- 3 simple rule redesign candidates remained net-negative
- 0/4 positive calendar years for all 3 candidates
```

External review therefore chooses:

```text
ABANDON_RULE_BASELINE_REDESIGN_AND_PROCEED_TO_ML_RESEARCH
```

This does **not** mean the deterministic baseline is deleted.

It becomes the frozen benchmark against which predictive ML must be compared.

Phase 9 (LLM Explanation) and Phase 10 (Chart Vision) are intentionally
**DEFERRED**, not completed. Quantitative ML work is being prioritized first.

Implement **Phase 11 — ML Dataset Pipeline only**.

Do **not** begin Phase 12 model training.

Do **not** access the frozen 2026 holdout.

---

# 1. Mandatory reading

Before writing code, read completely:

1. `CLAUDE.md`
2. `AGENTS.md`
3. `CURRENT_PHASE.md`
4. `docs/RESEARCH_AND_SYSTEM_SPEC.md`
   - especially §20 Predictive ML
   - §20.2 ML target
   - §20.3 Dataset columns
   - §20.4 Training leakage controls
   - §32 Phase 11 / Phase 12
5. `docs/FEATURE_SPEC.md`
6. `docs/SIGNAL_SPEC.md`
7. `docs/RISK_SPEC.md`
8. `docs/BACKTEST_METHOD.md`
9. `docs/BASELINE_EVALUATION.md`
10. `docs/BASELINE_DIAGNOSIS.md`
11. `docs/DATA_SOURCES.md`
12. `docs/DECISIONS.md`
13. `docs/ROADMAP.md`
14. `docs/TESTING_STRATEGY.md`
15. `services/engine/app/features/`
16. `services/engine/app/signals/`
17. `services/engine/app/risk/`
18. `services/engine/app/backtest/`
19. `services/engine/research/phase8/`
20. `services/engine/research/baseline_diagnosis/`

Treat `docs/RESEARCH_AND_SYSTEM_SPEC.md` as the architectural source of truth.

Save this exact prompt into:

`prompts/PHASE_11_CLAUDE_PROMPT.md`

Create:

`reviews/PHASE_11_REVIEW_CHECKLIST.md`

---

# 2. Phase state

External review now accepts R1 as complete.

Update project state:

```text
Phase 0–8 = DONE
R1 Baseline Diagnosis = DONE

Phase 9 = DEFERRED
Phase 10 = DEFERRED

Phase 11 — ML Dataset Pipeline = ACTIVE
Phase 12+ = LOCKED / FUTURE
```

At successful completion:

```text
Phase 11 = REVIEW_PENDING
Phase 12 = LOCKED
```

Do not mark Phase 9/10 DONE.

The roadmap order is deliberately being changed because the deterministic
baseline did not justify building explanation/vision layers before a quantitative
predictive model exists.

---

# 3. Freeze accepted historical evidence and production contracts

Do not change behavior under:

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

Do not change:

```text
features-v0.1
trend-baseline-v0.1
risk-v0.1
backtest-v0.1
baseline-eval-v0.2
baseline-diagnosis-v0.1
mirror-direction-v0.1
```

Do not overwrite Phase 8 or R1 evidence.

The deterministic rule engine remains the frozen benchmark.

---

# 4. Frozen untouched holdout

The following period remains strictly untouched:

```text
2026-01-01T00:00:00Z
to
2026-09-01T00:00:00Z
(end exclusive)
```

Phase 11 must not:

- acquire it;
- read it;
- inspect it;
- hash it;
- summarize it;
- build features from it;
- create labels from it.

Add an explicit runtime guard and tests.

The current local Phase 8 snapshots end before 2026 and may be reused after
their manifest hashes are verified.

The 2026 holdout will only be acquired after the ML dataset schema, label,
split protocol, and model-development protocol are externally frozen.

---

# 5. Phase 11 goal

The master spec requires Phase 11 to deliver:

```text
historical feature matrix
labels
dataset versioning
chronological splits
```

with leakage checks passing.

For VSignal v0.1 ML research, freeze the first task as a **meta-labeling
problem**:

> Given a deterministic `trend-baseline-v0.1` BUY/SELL candidate at closed
> candle `t`, predict whether its TP1 barrier will be reached before SL within
> the frozen `risk-v0.1` horizon.

This is intentionally narrower than a full-market BUY/SELL generator.

The first ML model will learn whether an already-generated deterministic setup
is worth taking.

It must **not** be described as an independent market-direction predictor yet.

---

# 6. Candidate universe

The ML dataset universe is the frozen deterministic accepted-signal universe:

```text
trend-baseline-v0.1 directional signal
+
risk-v0.1 accepted trade plan
```

on the accepted Phase 8 v0.2 discovery data.

Expected audit universe:

```text
accepted candidate signals = 186158
```

Do not train on Phase 4 `NO_TRADE`.

Do not invent hypothetical BUY/SELL plans for rows the baseline never accepted.

This keeps Phase 11 labels exactly grounded in already-reviewed Phase 7 outcomes
and avoids introducing a second unreviewed risk simulator.

Future research may broaden the universe under a new dataset protocol, but not
in `ml-dataset-v0.1`.

---

# 7. Primary label contract

Freeze:

```text
LABEL_VERSION = "tp1-barrier-success-v0.1"
```

Primary binary target:

```text
label_tp1_success = 1
```

iff the accepted Phase 7 TP1 outcome is:

```text
WIN
```

Primary target:

```text
label_tp1_success = 0
```

iff TP1 outcome is:

```text
LOSS
or
EXPIRED
```

Reason:

The prediction question is:

```text
P(TP1 is reached before SL within the frozen horizon)
```

An expired setup did not achieve that success criterion and is therefore 0.

If outcome is:

```text
INSUFFICIENT_DATA
```

then:

```text
label_tp1_success = null
label_available = false
```

That row remains in the candidate-audit dataset but is excluded from every ML
train/validation/test matrix.

Expected from accepted Phase 8:

```text
all candidates = 186158
TP1 evaluated / labeled = 186075
TP1 insufficient = 83
```

Reconcile these exactly.

---

# 8. Auxiliary audit outcomes are not alternate ML targets

For every row preserve as **audit metadata only**:

```text
tp1_outcome
tp1_resolution
tp1_gross_r
tp1_net_r_base

tp2_outcome
tp2_gross_r
tp2_net_r_base

tp3_outcome
tp3_gross_r
tp3_net_r_base
```

They are useful later for economic evaluation.

But Phase 11 freezes exactly one initial training target:

```text
label_tp1_success
```

Do not let Phase 12 silently choose TP2/TP3 because their in-sample metrics look
better.

Any target change requires a new label/dataset version and external review.

---

# 9. Prediction timestamp and causality

Freeze the ML prediction timestamp as:

```text
after analysis candle t is closed
before candle t+1 is used as entry
```

Therefore model input may use only information known at or before the close of
analysis candle `t`.

Allowed:

- Phase 3 causal features for row `t`;
- Phase 4 deterministic score / side / signal-strength derived from row `t`;
- symbol/timeframe context.

Not allowed as model features:

- next-bar open;
- reference entry;
- stop price;
- TP prices;
- risk distance computed from next-bar entry;
- `expires_at` as a numeric feature;
- any future candle;
- TP/SL outcome;
- occurred_at;
- gross/net R;
- Phase 8/R1 diagnostics derived from future outcomes.

Risk geometry may be stored as audit metadata, but it is **not** part of
`MODEL_FEATURE_COLUMNS_V0_1`.

This causal boundary is mandatory.

---

# 10. Frozen model feature schema v0.1

Freeze:

```text
ML_FEATURE_SCHEMA_VERSION = "ml-features-v0.1"
```

## Categorical context

```text
symbol
timeframe
side
```

These are known at decision time.

Do not one-hot encode them in Phase 11.
Phase 12 preprocessing must fit encoders on training data only.

## Numeric/boolean causal feature columns

Use exactly:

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

raw_score
technical_score
signal_strength
```

Do not include absolute:

```text
ema20
ema50
ema100
atr14
structure_high20
structure_low20
raw price
```

in the v0.1 model matrix.

Reason:

The first feature set should prefer normalized/relative market-state variables
that are comparable across BTC/ETH/BNB/SOL and avoid making raw price level a
shortcut for symbol/time period.

Do not add new indicators.

---

# 11. Feature-schema invariants

For every labeled row:

- all selected numeric model features must be present;
- every float must be finite;
- booleans remain booleans;
- `symbol/timeframe/side` canonical;
- `technical_score` must be directional and consistent with `side`;
- `signal_strength` must be exactly the frozen Phase 4 value;
- feature version must be `features-v0.1`;
- strategy version must be `trend-baseline-v0.1`.

No imputation in Phase 11.

A missing/nonfinite causal feature is a dataset-generation error.

---

# 12. Explicit separation: features vs labels vs audit

Use a row structure that makes accidental leakage difficult.

Recommended canonical row shape:

```json
{
  "row_id": "...",
  "identity": {
    "analysis_open_time": "...",
    "analysis_close_time": "...",
    "symbol": "BTCUSDT",
    "timeframe": "H1",
    "side": "BUY",
    "segment": "SEGMENT_A"
  },
  "features": {
    "... exactly MODEL_FEATURE_COLUMNS_V0_1 ..."
  },
  "label": {
    "label_version": "tp1-barrier-success-v0.1",
    "label_available": true,
    "label_tp1_success": 1,
    "tp1_outcome": "WIN"
  },
  "audit": {
    "... future-derived / risk / economic fields ..."
  }
}
```

Only the nested:

```text
features
```

object may become `X`.

Only:

```text
label.label_tp1_success
```

may become the initial `y`.

The loader must not flatten the entire row and accidentally feed audit fields to
the model.

Add tests proving this.

---

# 13. Deterministic row identity

Create a deterministic row id.

Recommended input:

```text
ml-row-v1
symbol
timeframe
side
analysis_open_time
feature_version
strategy_version
risk_version
```

Canonicalize and SHA-256.

Format:

```text
vsignal-ml-row-v1:<64 lowercase hex>
```

Assert uniqueness across all 186158 candidate rows.

Do not use UUID/randomness.

---

# 14. Source data

Reuse only the accepted Phase 8 v0.2 snapshot dataset:

```text
phase8-dataset-v2:d219eefa267591d4fb1734fae364147c40c6e97122c07cfcb405cb47c17a73ec
```

Before building the ML dataset:

1. load committed Phase 8 `DATASET_MANIFEST.json`;
2. verify all local snapshot content hashes;
3. verify all 24 segmented series are present;
4. verify the manifest dataset identity;
5. verify the R1/Phase 8 evidence still reconciles.

If the snapshots are absent, reacquire only the exact approved Phase 8 v0.2
2022–2025 segments.

Never acquire 2026.

---

# 15. Dataset generation

Create research/data code under a dedicated location such as:

```text
services/engine/research/ml_dataset/
```

Recommended:

```text
__init__.py
protocol.py
collector.py
schema.py
serialize.py
splits.py
leakage.py
build.py
verify.py
```

Tests:

```text
services/engine/tests/ml_dataset/
```

Do not create `app/ml/` yet unless actual inference/model runtime exists.

Phase 11 is a research data pipeline, not model serving.

---

# 16. Reuse accepted pipeline, never recalculate labels independently

For each symbol/segment:

1. load accepted Phase 8 snapshot series;
2. run accepted Phase 7 `run_backtest()` exactly as Phase 8 did;
3. obtain accepted `BacktestTrade` rows;
4. replay Phase 3/4/5 at the exact analysis index only to retrieve causal
   FeatureRow + SignalDecision context;
5. assert replay identity matches the accepted `BacktestTrade`;
6. take TP1/TP2/TP3 outcomes directly from accepted Phase 7 trade output;
7. construct the ML row.

Do not write a second barrier resolver.
Do not write a second stop/TP engine.
Do not relabel using ad hoc future scans.

Reuse the accepted research logic where practical, including R1 helper code if
doing so remains clear and exact.

---

# 17. Dataset artifacts

Raw/generated ML row data must be gitignored.

Recommended local output:

```text
services/engine/research/ml_dataset/data/ml-dataset-v0.1/
    rows.jsonl.gz
```

Use deterministic gzip (`mtime=0`) where practical.

Commit only compact evidence/manifests:

```text
services/engine/research/ml_dataset/results/
├── ML_DATASET_SCHEMA.json
├── ML_DATASET_MANIFEST.json
├── SPLIT_MANIFEST.json
├── LABEL_DISTRIBUTION.json
├── LEAKAGE_AUDIT.md
└── DATASET_BUILD_REPORT.md
```

Do not commit 186k data rows.

---

# 18. Canonical row serialization

Freeze:

```text
ML_DATASET_VERSION_PREFIX = "vsignal-ml-dataset-v1"
```

Serialize rows deterministically:

- sorted field order;
- canonical UTC timestamps;
- finite float values only;
- deterministic Python-3.12-compatible float representation;
- canonical Decimal serializer for Decimal audit fields;
- booleans exact;
- UTF-8;
- one row per line;
- stable row ordering.

Stable row order:

```text
analysis_open_time ASC
symbol ASC
timeframe ASC
side ASC
```

Hash the **uncompressed canonical JSONL bytes**.

Dataset version:

```text
vsignal-ml-dataset-v1:<64 lowercase hex>
```

Gzip metadata must not affect dataset identity.

---

# 19. Dataset manifest identity

`ML_DATASET_MANIFEST.json` must include:

```text
dataset_version
feature_schema_version
label_version

source_phase8_dataset_id
source_phase8_manifest_sha256

feature_version
strategy_version
risk_version
backtest_version

candidate_row_count
labeled_row_count
unlabeled_insufficient_count

first_analysis_time
last_analysis_time

symbols
timeframes
sides

canonical_rows_sha256
schema_sha256
split_manifest_sha256
```

Also include all eight accepted Phase 7 per-symbol/segment dataset versions or a
canonical reference to the committed Phase 8 run manifest containing them.

No wall-clock field may participate in the dataset identity.

---

# 20. Chronological development protocol

The entire 2022–2025 dataset is already human-observed discovery data.

Do not call the internal 2025 split a pristine external holdout.

Freeze:

```text
ML_SPLIT_VERSION = "ml-chronological-split-v0.1"
```

## Walk-forward development fold 1

```text
TRAIN:
[2022-01-01, 2023-01-01)

VALIDATION:
[2023-01-01, 2024-01-01)
```

## Walk-forward development fold 2

```text
TRAIN:
[2022-01-01, 2024-01-01)

VALIDATION:
[2024-01-01, 2025-01-01)
```

## Internal final test

After Phase 12 model/hyperparameter selection is frozen using only the two
development folds:

```text
REFIT:
[2022-01-01, 2025-01-01)

INTERNAL_TEST:
[2025-01-01, 2026-01-01)
```

The internal 2025 test may be used once for the frozen Phase 12 comparison, but
it is not the external untouched holdout because Phase 8/R1 already examined
aggregate 2025 behavior.

External untouched holdout remains:

```text
2026-01-01 .. 2026-09-01
```

and is not part of Phase 11 artifacts.

---

# 21. Purged chronological boundaries

Labels use future candles through a finite Phase 5 horizon.

Therefore a training/validation row must not have a label window crossing the
end of its assigned fold window.

Use:

```text
label_end_time = risk.expires_at
```

For a row to be eligible inside a window:

```text
window_start <= analysis_open_time < window_end
AND
label_available == true
AND
label_end_time < window_end
```

Use the **maximum theoretical label horizon (`expires_at`)**, not actual early
TP/SL `occurred_at`, to enforce conservative purging.

This means some rows near:

```text
2023-01-01
2024-01-01
2025-01-01
2026-01-01
```

will be purged from particular fold membership.

Do not delete them from the master candidate dataset.

Record purged counts per fold and timeframe.

---

# 22. Segment-boundary handling

The accepted 2023 Binance incident segmentation remains unchanged.

Rows already marked `INSUFFICIENT_DATA` because a Phase 7 outcome could not
cross the incident boundary remain unlabeled.

Do not carry feature state across the exchange incident.

Do not concatenate Segment A/B before feature generation.

Do not invent labels across the excluded interval.

---

# 23. Split artifacts

`SPLIT_MANIFEST.json` must contain, for every fold:

```text
fold_id
train_start
train_end
validation_start
validation_end

eligible_train_rows
eligible_validation_rows

purged_train_rows
purged_validation_rows

class_counts_train
class_counts_validation

counts by symbol
counts by timeframe
counts by side
```

For internal final test plan include:

```text
refit_eligible_rows
internal_test_eligible_rows
purged counts
class counts
```

Do not train anything in Phase 11.

---

# 24. Training leakage controls

Phase 11 must explicitly verify:

1. Every model feature is known at analysis candle close.
2. No next-bar field is in `features`.
3. No risk level derived from next-bar entry is in `features`.
4. No outcome/R/label field is in `features`.
5. FeatureRow is causal and from `features-v0.1`.
6. Label comes only from accepted Phase 7 TP1 outcome.
7. Candidate identity matches accepted Phase 8/R1 trade identity.
8. `INSUFFICIENT_DATA` never receives a synthetic label.
9. No random split.
10. Fold windows are chronological.
11. Label windows are purged at fold boundaries.
12. 2026 data is absent.
13. Dataset hash is deterministic.
14. Row ids are unique.
15. Dataset build is order-independent.
16. No preprocessing/scaler is fit in Phase 11.
17. No target-aware feature selection occurs.

Generate `LEAKAGE_AUDIT.md` with PASS/FAIL + evidence for each.

Any leakage-critical FAIL:

```text
Phase 11 = BLOCKED
```

---

# 25. Feature/label separation tests

Mandatory tests:

```text
features.keys()
==
frozen MODEL_FEATURE_COLUMNS_V0_1
```

and assert prohibited fields cannot appear:

```text
entry
reference_entry
stop
tp1
tp2
tp3
risk_distance
risk_distance_bps
expires_at
outcome
resolution
gross_r
net_r
label_tp1_success
```

The exact prohibited set may be larger.

The training loader must explicitly select only the frozen feature schema rather
than "all columns except label".

---

# 26. No preprocessing in Phase 11

Do not:

- standardize;
- normalize;
- one-hot encode;
- calculate train-set means;
- impute;
- perform feature selection;
- rebalance classes;
- SMOTE;
- undersample;
- oversample.

Why:

Any learned transformation must be fit using training data only, which belongs
to Phase 12.

Phase 11 produces raw causal feature values and split membership only.

---

# 27. Class distribution report

Generate exact binary-label distribution:

```text
overall
by symbol
by timeframe
by side
by calendar year
by walk-forward fold
```

Report:

```text
positive count
negative count
positive rate
negative rate
```

Do not call positive rate model accuracy.

If severe imbalance exists, report it; do not fix it in Phase 11.

---

# 28. Dataset reconciliation

Mandatory exact reconciliation with accepted evidence.

Expected:

```text
candidate rows = 186158
TP1 labeled rows = 186075
TP1 unavailable = 83
```

Also reconcile:

```text
symbol counts
timeframe counts
side counts
```

to the accepted Phase 8/R1 evidence.

The label outcome counts must equal Phase 8 TP1:

```text
WIN
LOSS
EXPIRED
INSUFFICIENT_DATA
```

exactly.

Overall TP1 gross/net R may be rechecked for audit but are not ML labels.

If reconciliation fails:

```text
Phase 11 = BLOCKED
```

---

# 29. Determinism tests

Build the dataset at least twice from the same verified snapshots.

Assert identical:

```text
row count
row ids
row order
canonical JSONL bytes
dataset SHA-256
dataset_version
schema manifest
split manifest
label distribution
```

Also test:

- symbol processing order changed -> identical dataset;
- source dictionary order changed -> identical dataset;
- gzip metadata changed -> dataset version unchanged;
- one causal feature changed -> dataset version changes;
- one label changed -> dataset version changes.

---

# 30. Holdout-access guard

Create a reusable Phase 11 guard.

Any row/input with:

```text
analysis_open_time >= 2026-01-01T00:00:00Z
```

must fail the official dataset build.

Any acquisition range touching 2026 must fail.

The build report must explicitly state:

```text
2026 holdout accessed: NO
```

Do not inspect 2026 class balance.

---

# 31. Model-development contract for Phase 12 — declare, do not execute

Generate:

```text
docs/ML_MODEL_DEVELOPMENT_PROTOCOL.md
```

This is a **pre-registration for Phase 12**, not implementation.

Freeze:

```text
First model:
Logistic Regression

Second model:
XGBoost

Primary target:
label_tp1_success

Primary classification metrics:
ROC AUC
PR AUC
log loss
Brier score
(raw probability diagnostic only; calibration is Phase 13)

Economic evaluation:
apply model as a FILTER over deterministic candidate signals
and replay accepted Phase 7 economics on the selected candidate subset
```

Do not train either model in Phase 11.

---

# 32. Phase 12 model-selection discipline

Predeclare:

- model/hyperparameter decisions use only walk-forward development folds;
- 2025 INTERNAL_TEST is read only after the preferred model + threshold policy
  are frozen;
- 2026 external holdout remains untouched;
- no probability may be called "confidence" before Phase 13 calibration;
- deterministic baseline remains comparator.

Do not choose a probability threshold in Phase 11.

Phase 12 must predeclare threshold-selection logic before reading 2025
INTERNAL_TEST.

---

# 33. Economic model evaluation later

Classification metrics alone are insufficient.

Predeclare that Phase 12 must also compare selected model-filtered candidates
against frozen deterministic baseline using:

```text
accepted candidate count
signal retention rate
BASE net expectancy R
BASE net profit factor
STRESS_MEDIUM net expectancy R
max drawdown R
calendar-year stability
symbol/timeframe/side concentration
```

No such model result is produced in Phase 11.

---

# 34. Dataset report

Create:

```text
services/engine/research/ml_dataset/results/DATASET_BUILD_REPORT.md
```

It must answer:

```text
1. What exactly is one ML row?
2. What timestamp is the model allowed to know?
3. What is the prediction target?
4. Why are expired rows label 0?
5. Why are INSUFFICIENT_DATA rows unlabeled?
6. Which fields are model features?
7. Which fields are explicitly audit-only?
8. How many candidate/labeled rows exist?
9. What is class balance?
10. What are the chronological folds?
11. How many rows are purged at each fold boundary?
12. Was any 2026 data accessed?
13. Do source hashes match accepted Phase 8?
14. Does dataset reconciliation match Phase 8/R1?
15. What dataset version was produced?
```

Use exact numbers from the real build.

---

# 35. Dataset schema artifact

`ML_DATASET_SCHEMA.json` must explicitly list:

```text
identity fields
feature fields
feature types
label fields
audit fields
prohibited model-feature fields
versions
```

Phase 12 must load this artifact and fail if the generated row schema differs.

No dynamic "use every numeric field" behavior.

---

# 36. Local data loader

Provide a simple deterministic loader API, for example:

```python
load_ml_rows(path) -> iterator[MLDatasetRow]
load_labeled_feature_rows(path, fold_spec) -> ...
```

The loader must:

- validate schema version;
- validate label version;
- select only frozen feature fields;
- validate finite values;
- preserve chronological ordering;
- reject holdout rows.

No pandas dependency required.

---

# 37. Dataset generation performance

Do not hold unnecessary duplicate copies of all raw candles.

Process symbol/segment sequentially where practical.

186k candidate rows are manageable.

Do not optimize prematurely.

Do not introduce:

```text
Spark
DuckDB
Polars
pandas
NumPy
```

for Phase 11.

Expected new dependency:

```text
None
```

---

# 38. No new database schema

Do not create migration `0003`.

The ML dataset is a versioned research artifact in Phase 11.

Future model metadata/database tables belong to the predictive-model phase when
there is an actual model to persist.

Migrations 0001 and 0002 remain frozen.

---

# 39. Required tests

At minimum create focused tests for:

```text
tests/ml_dataset/
  test_protocol.py
  test_schema.py
  test_collector.py
  test_labels.py
  test_serialization.py
  test_dataset_version.py
  test_splits.py
  test_purge.py
  test_leakage.py
  test_loader.py
  test_reconciliation.py
  test_holdout_guard.py
  test_no_production_change.py
```

Exact filenames may differ.

Mandatory cases:

- exact candidate universe identity;
- TP1 WIN -> 1;
- TP1 LOSS -> 0;
- TP1 EXPIRED -> 0;
- TP1 INSUFFICIENT_DATA -> null/unavailable;
- model features use only candle-t information;
- future/audit fields absent from `features`;
- deterministic row id;
- duplicate row rejected;
- finite feature enforcement;
- chronological sort;
- fold boundary equality tests;
- `expires_at` crossing boundary -> purged;
- 2026 row rejected;
- label/class count reconciliation;
- deterministic dataset hash;
- gzip metadata does not change hash;
- production contract diff empty.

No live Binance in CI.

---

# 40. Real Phase 11 build is mandatory

Synthetic tests are insufficient.

Before Phase 11 can become REVIEW_PENDING:

1. verify the existing Phase 8 v0.2 raw snapshots;
2. build the real 2022–2025 ML candidate dataset;
3. generate all manifests;
4. reconcile to 186158 / 186075 / 83;
5. generate class distributions;
6. generate chronological split counts;
7. run leakage audit;
8. run deterministic second build/hash verification;
9. verify 2026 was never accessed.

If local snapshots are unavailable and exact reacquisition fails:

```text
Phase 11 = BLOCKED
```

Do not invent row counts.

---

# 41. Frozen production-code audit

At completion run a comparison against accepted R1 starting SHA:

```text
0fb40e4c14ad156c9e27caa885deed12b1dab005
```

Expected no semantic/code diff under:

```text
services/engine/app/
services/engine/alembic/
services/engine/research/phase8/results/
services/engine/research/baseline_diagnosis/results/
```

Phase 11 must not modify accepted empirical evidence.

If accepted evidence must change, stop and report before doing so.

---

# 42. Documentation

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
docs/ML_DATASET_SPEC.md
docs/ML_MODEL_DEVELOPMENT_PROTOCOL.md
```

Document clearly:

```text
Phase 9 and Phase 10 are DEFERRED, not implemented.
Phase 11 was intentionally prioritized after the negative deterministic baseline.
```

Do not create `MODEL_CARD.md`.

There is no trained model yet.

---

# 43. Validation

Run:

```bash
./.venv/bin/ruff check .
./.venv/bin/pytest -q
```

With PostgreSQL configured, preserve every existing test:

- Phase 6 concurrency;
- migrations;
- Phase 7 persistence;
- Phase 8;
- R1.

Run the real ML dataset build separately from pytest.

No live HTTP in CI.

---

# 44. Required compact build summary

The real build command should print something like:

```text
ML dataset protocol: ml-dataset-v0.1
Source: phase8-dataset-v2:d219...
Target: tp1-barrier-success-v0.1

Candidate rows: 186158
Labeled rows: ...
Unlabeled insufficient: ...

Positive: ...
Negative: ...
Positive rate: ...

WF1 train / validation: ...
WF2 train / validation: ...
Internal refit / test: ...
Purged at boundaries: ...

Dataset: vsignal-ml-dataset-v1:...

Leakage audit: PASS
2026 holdout accessed: NO
```

Do not dump rows.

---

# 45. Git

After:

- full tests green;
- real dataset build complete;
- reconciliation exact;
- deterministic rebuild hash identical;
- leakage audit PASS;
- 2026 holdout untouched;
- production/evidence diff audit clean;

create a new commit.

Preferred:

```text
feat: implement VSignal phase 11 ML dataset pipeline
```

Push:

```text
origin/main
```

Do not amend R1 commits.
Do not force push.

Verify GitHub Actions.

---

# 46. Required final report

Return exactly:

# VSignal Phase 11 Report

## Status
PASS / FAIL / BLOCKED

## Phase state
Confirm R1 DONE, Phase 9/10 deferred, Phase 11 REVIEW_PENDING, Phase 12 locked.

## Dataset protocol
- dataset protocol/version
- feature schema version
- label version
- source Phase 8 dataset
- candidate universe definition
- prediction timestamp

## Feature schema
List exact model features and explicit prohibited future/audit features.

## Label contract
- WIN mapping
- LOSS mapping
- EXPIRED mapping
- INSUFFICIENT_DATA behavior

## Real dataset build
- candidate rows
- labeled rows
- unavailable rows
- class counts/rate
- symbol/timeframe/side reconciliation
- dataset version/hash

## Chronological splits
- WF1
- WF2
- internal 2025 test plan
- purged counts
- label-window boundary rule

## Leakage audit
Report every critical result.

## 2026 holdout
Explicit proof it was not accessed.

## Determinism
- rebuild result
- row-order test
- hash equality

## Phase 12 preregistration
- Logistic Regression
- XGBoost
- metrics
- model selection discipline
- no confidence wording before Phase 13

## Files
Code + manifests + docs.

## Tests
- ruff
- pytest total
- Phase 11 test count
- PostgreSQL tests
- previous R1/Phase 8 tests

## Dependencies
Expected: None.

## Frozen-code/evidence audit
Exact diff result from `0fb40e4...`.

## Git
- branch
- full SHA
- message
- working tree
- push

## CI
Exact GitHub Actions result.

## Scope
Answer explicitly:

`Did you train Logistic Regression or XGBoost?`
Expected: `No.`

`Did you access the 2026 holdout?`
Expected: `No.`

`Did you implement Phase 9 or Phase 10?`
Expected: `No.`

`Did you begin Phase 12?`
Expected: `No.`

## Unresolved issues
Only real issues.

## Review handoff

End exactly:

`Phase 11 ML dataset pipeline is ready for external leakage/schema review. No predictive model has been trained and the 2026 holdout remains untouched. Phase 12 remains locked.`

---

# 47. Final instruction

Do not optimize a model in Phase 11.

The purpose of this phase is to create a dataset where a future model cannot
accidentally win because:

- a future field leaked into X;
- the split was random;
- label windows crossed split boundaries;
- TP target was chosen after seeing results;
- test/holdout data influenced preprocessing;
- audit/economic fields were flattened into model features.

A boring, deterministic, leakage-resistant dataset is the correct Phase 11
result.
