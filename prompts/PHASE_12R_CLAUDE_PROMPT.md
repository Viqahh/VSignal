# VSignal — Phase 12R Claude Code Prompt
## Cost-Aware Economic Target Research — BASE Net-R Regression v0.1

Use **Ponytail FULL**.

Repository:
`Viqahh/VSignal`

Expected starting HEAD:
`98da38317bac1147b4c8da206c2a024b9001b52f`

External review has accepted Phase 12A as an implementation/research run, with the empirical disposition:

```text
NOT_SUPPORTED_FOR_INTERNAL_TEST
```

Accepted Phase 12A facts:

```text
BEST_LR_CONFIG   = LR_C_10
BEST_XGB_CONFIG  = XGB_D3_LR005
preferred filter = LOGISTIC_REGRESSION / LR_C_10 / threshold 0.20

WF1 preferred BASE net expectancy ≈ -0.241 R
WF2 preferred BASE net expectancy ≈ -0.131 R

WF1 BASE PF < 1
WF2 BASE PF < 1

WF1 STRESS_MEDIUM expectancy < 0
WF2 STRESS_MEDIUM expectancy < 0
```

The TP1-success classifier showed real ranking signal (PR AUC > prevalence) and reduced losses versus the unfiltered baseline, but it did not produce positive after-cost expectancy.

External review therefore chooses a new, explicitly versioned research step:

```text
Phase 12R — Cost-Aware Economic Target Research
```

The purpose is to test whether the main target was misaligned with the actual economic objective.

Do **not** open Phase 12B.
Do **not** consume 2025 model-performance results.
Do **not** access 2026.
Do **not** calibrate probabilities.
Do **not** create production inference.

---

# 1. Research question

The previous Phase 12A target was:

```text
P(TP1 reached before SL within horizon)
```

but the trading objective is:

```text
positive after-cost expectancy
```

These are not equivalent because transaction costs and realized R magnitude vary materially across candidates.

Phase 12R asks:

> Can a model trained directly on realized TP1 BASE net R rank the frozen deterministic candidate signals well enough to produce positive after-cost expectancy on both walk-forward development validation folds?

This is a **target/objective redesign**, not a new feature-mining exercise.

---

# 2. Mandatory reading

Before writing code, read completely:

1. `CLAUDE.md`
2. `AGENTS.md`
3. `CURRENT_PHASE.md`
4. `docs/RESEARCH_AND_SYSTEM_SPEC.md`
5. `docs/ML_DATASET_SPEC.md`
6. `docs/ML_MODEL_DEVELOPMENT_PROTOCOL.md`
7. `docs/ML_MODEL_DEVELOPMENT_RESULTS.md`
8. `docs/BASELINE_EVALUATION.md`
9. `docs/BASELINE_DIAGNOSIS.md`
10. `docs/BACKTEST_METHOD.md`
11. `docs/FEATURE_SPEC.md`
12. `docs/SIGNAL_SPEC.md`
13. `docs/RISK_SPEC.md`
14. `docs/DECISIONS.md`
15. `docs/ROADMAP.md`
16. `docs/TESTING_STRATEGY.md`
17. `services/engine/research/ml_dataset/`
18. `services/engine/research/ml_model/`
19. `services/engine/app/backtest/`
20. accepted Phase 8/R1/Phase 11/Phase 12A evidence

Save this exact prompt as:

`prompts/PHASE_12R_CLAUDE_PROMPT.md`

Create:

`reviews/PHASE_12R_REVIEW_CHECKLIST.md`

---

# 3. Phase state

At start record:

```text
Phase 11  = DONE / ACCEPTED
Phase 12A = DONE / ACCEPTED
Phase 12A disposition = NOT_SUPPORTED_FOR_INTERNAL_TEST

Phase 12R = ACTIVE

Phase 12B = LOCKED
Phase 13+ = LOCKED / FUTURE

Phase 9  = DEFERRED
Phase 10 = DEFERRED

2025 INTERNAL_TEST MODEL PERFORMANCE = UNCONSUMED
2026 EXTERNAL HOLDOUT = UNTOUCHED
```

Important wording correction:

The Phase 11 raw dataset file includes 2025 rows and may be parsed for file integrity / fold filtering by the existing loader. Therefore do **not** claim that no 2025 bytes were ever read.

The research-integrity claim is:

```text
No 2025 model predictions, target statistics, classification/regression
metrics, economic metrics, threshold/policy selection, or model selection
may be computed or used in Phase 12R.
```

At successful completion:

```text
Phase 12R = REVIEW_PENDING
Phase 12B remains LOCKED
```

---

# 4. Frozen production/evidence contracts

Do not modify behavior under:

```text
services/engine/app/
services/engine/alembic/
```

Do not modify accepted evidence under:

```text
services/engine/research/phase8/results/
services/engine/research/baseline_diagnosis/results/
services/engine/research/ml_dataset/results/
services/engine/research/ml_model/results/
```

Do not change:

```text
features-v0.1
trend-baseline-v0.1
risk-v0.1
backtest-v0.1
baseline-eval-v0.2
baseline-diagnosis-v0.1
ml-dataset-v0.1
ml-model-development-v0.1
```

Do not rewrite the Phase 11 label:

`tp1-barrier-success-v0.1`

Phase 12R creates a separate target overlay.

---

# 5. Frozen source dataset and candidate universe

Reuse exactly:

```text
dataset:
vsignal-ml-dataset-v1:
2a0225b068e5d5da1e33ecbfe5dea749a409e21bbe026980cd7a7ff7bdfd5d78
```

Frozen candidate universe:

```text
186158 candidate rows
186075 TP1-evaluable rows
83 TP1 INSUFFICIENT_DATA rows
```

Phase 12R model-development data remains only the existing purged development folds:

```text
WF1_TRAIN      = 49652
WF1_VALIDATION = 47318

WF2_TRAIN      = 97045
WF2_VALIDATION = 45566
```

Do not change fold membership or purging.

---

# 6. Frozen Phase 12R target

Freeze:

```text
ECONOMIC_TARGET_VERSION = "tp1-base-net-r-v0.1"
```

Primary continuous regression target:

```text
y_base_net_r = Decimal(row.audit["tp1_net_r_base"])
```

Interpretation:

> Realized TP1-policy net R after the accepted Phase 8 BASE transaction-cost scenario.

This is directly aligned to the economic outcome the filter is trying to rank.

Do not create an alternative primary target after seeing results.

Do not switch to TP2, TP3, gross R, zero-cost R, STRESS_MEDIUM R, or binary TP1 success because another target looks better.

---

# 7. Target availability and provenance

A row is target-available only if the accepted TP1 outcome is not `INSUFFICIENT_DATA`.

Do not synthesize or impute a target.

For audit only, derive:

```text
economic_positive = (y_base_net_r > 0)
```

but this is **not** a training target in v0.1.

The target must come verbatim from:

```text
row.audit["tp1_net_r_base"]
```

Do not recompute BASE transaction costs.
Do not write a new execution formula.
Do not reconstruct the TP1 outcome.

For model-library input only, convert Decimal target to finite `float64`.

Economic evaluation must continue using original Decimal audit values.

---

# 8. Prediction-time feature contract remains frozen

Model input remains exactly:

```text
26 MODEL_FEATURE_COLUMNS_V0_1
+
3 categorical context fields:
symbol
timeframe
side
```

No new indicator.
No dropped feature.
No target-aware feature selection.

No risk/audit/future fields may enter X, including:

```text
reference_entry
entry
stop
tp1
tp2
tp3
risk_distance
risk_distance_bps
expires_at
tp1_outcome
tp1_gross_r
tp1_net_r_base
economic_positive
any future candle field
```

The cost-aware information belongs in y/evaluation only, never X.

---

# 9. Development time boundary

Phase 12R may use only:

```text
analysis_open_time < 2025-01-01T00:00:00Z
```

for target extraction, model fitting, predictions, diagnostics, and economics.

Reuse or extend:

`reject_non_development_timestamp(...)`

so any 2025 row reaching the Phase 12R target/model/evaluation layer raises.

Do not call:

```text
INTERNAL_REFIT
INTERNAL_TEST
```

Do not compute the 2025 target distribution.
Do not compute 2025 mean/median net R.
Do not generate 2025 predictions.

2026 remains prohibited by the Phase 11 holdout guard.

---

# 10. Research package

Create a separate package:

```text
services/engine/research/ml_economic_target/
```

Suggested modules:

```text
__init__.py
protocol.py
data.py
preprocess.py
models.py
regression.py
economics.py
selection.py
develop.py
verify.py
report.py
```

Tests:

```text
services/engine/tests/ml_economic_target/
```

Do not overwrite `research/ml_model/`.

---

# 11. Reuse existing dependencies, but pin experiment versions

Do not add a new ML library.

Phase 12A used:

```text
NumPy        2.5.3
scikit-learn 1.9.1
XGBoost      3.4.1
```

Phase 12R real experiment must use these same exact versions.

Add an explicit research constraints file, for example:

```text
services/engine/research/constraints-ml-v0.1.txt
```

with:

```text
numpy==2.5.3
scikit-learn==1.9.1
xgboost==3.4.1
```

Do not unnecessarily pin unrelated production dependencies.

The real Phase 12R experiment manifest must verify these exact versions before execution.

If exact versions are not available locally, stop and report rather than silently run a different scientific experiment.

---

# 12. Reproducibility constants

Freeze:

```text
ECONOMIC_MODEL_PROTOCOL_VERSION = "ml-economic-target-v0.1"
ECONOMIC_TARGET_VERSION = "tp1-base-net-r-v0.1"
ECONOMIC_PREPROCESS_VERSION = "ml-economic-preprocess-v0.1"
ECONOMIC_FILTER_POLICY_VERSION = "ml-economic-filter-v0.1"

SEED = 1729
```

No random CV.
No shuffled split.
No GPU.

---

# 13. Model families

Phase 12R uses one simple linear regressor and one tree regressor.

## Ridge Regression

Family:

`RIDGE_REGRESSION`

Fresh per-fold one-hot categorical encoding plus TRAIN-only `StandardScaler` for numeric inputs.

Evaluate exactly:

```text
RIDGE_A_0_1  alpha=0.1
RIDGE_A_1    alpha=1.0
RIDGE_A_10   alpha=10.0
```

No robust/winsorized target transform.
No target clipping.

## XGBoost Regression

Family:

`XGBOOST_REGRESSION`

No numeric scaling.

Common parameters:

```text
objective="reg:squarederror"
eval_metric="rmse"
n_estimators=300
min_child_weight=5
subsample=0.8
colsample_bytree=0.8
reg_lambda=1.0
reg_alpha=0.0
random_state=1729
n_jobs=1
tree_method="hist"
```

Evaluate exactly:

```text
XGBR_D3_LR005  max_depth=3 learning_rate=0.05
XGBR_D3_LR010  max_depth=3 learning_rate=0.10
XGBR_D5_LR005  max_depth=5 learning_rate=0.05
XGBR_D5_LR010  max_depth=5 learning_rate=0.10
```

No early stopping.
No additional grid.
No Optuna/random search.

---

# 14. Preprocessing

Use the same frozen categorical context:

```text
symbol
timeframe
side
```

Canonical category order remains exactly the accepted Phase 12A order.

Unknown official category = error.

For each fold:

```text
fit preprocessing on TRAIN only
transform TRAIN
transform VALIDATION
```

Validation may not influence:

```text
scaling mean/std
encoder categories
model fitting
filter-policy cutoff
```

No imputation.
No oversampling.
No feature selection.

---

# 15. Regression metrics

For every config and validation fold report:

```text
MAE
RMSE
R²
Spearman rank correlation
Pearson correlation
actual target mean
predicted target mean
actual target median
```

Also report a naive constant regressor:

```text
prediction = TRAIN mean BASE net R
```

with:

```text
MAE
RMSE
```

Do not hide negative R².
Do not call regression score a confidence.

---

# 16. Hyperparameter selection within each family

Select exactly one Ridge config and one XGBoost-regression config using only WF1/WF2 regression metrics.

Primary:

```text
lowest mean MAE across WF1 + WF2
```

Tie-breakers:

```text
1. lowest mean RMSE
2. highest mean Spearman correlation
3. lower-complexity / lexicographically earlier frozen config id
```

Do not use economic subset performance for hyperparameter selection.

Freeze:

```text
BEST_RIDGE_CONFIG
BEST_XGBR_CONFIG
```

before filter-policy selection.

---

# 17. Frozen rank/retention filter policy

Raw regression scale can shift between periods, so Phase 12R will not tune arbitrary predicted-R thresholds.

Evaluate exactly:

```text
TOP_05 = top 5%
TOP_10 = top 10%
TOP_20 = top 20%
TOP_30 = top 30%
```

For each model/fold/policy:

1. compute TRAIN predicted-net-R scores;
2. derive cutoff from TRAIN only;
3. apply the frozen cutoff to validation predictions;
4. select validation rows with predicted score >= cutoff.

Use exactly:

```text
numpy.quantile(
    train_predictions,
    1 - retention_fraction,
    method="higher"
)
```

Selection uses:

```text
predicted_net_r >= cutoff
```

Ties may cause realized validation retention to exceed nominal retention.
Report actual retention.

Do not derive cutoff from validation predictions.

---

# 18. Minimum selected sample

A retention policy is eligible only if validation selected count is at least:

```text
MIN_SELECTED_PER_VALIDATION_FOLD = 1000
```

in both WF1 and WF2.

Otherwise:

`FILTER_POLICY_INELIGIBLE_LOW_SAMPLE`

---

# 19. Economic evaluation

For every selected validation subset report accepted TP1 economics under:

```text
BASE
STRESS_MEDIUM
```

Reuse accepted economics helpers where possible.

BASE values come from accepted audit evidence.

STRESS_MEDIUM must reuse the same accepted execution machinery already reviewed in Phase 12A.

Report:

```text
selected count
actual retention rate

BASE:
net expectancy R
net profit factor
max drawdown R
mean gross R
mean net R

STRESS_MEDIUM:
net expectancy R
net profit factor
max drawdown R

win/loss/expired rates

concentration:
symbol
timeframe
side
```

Do not recompute barrier outcomes.

---

# 20. Frozen comparators

For each validation fold compare against:

```text
A. full deterministic candidate universe in the same fold

B. accepted Phase 12A preferred TP1-success classifier result:
   LOGISTIC_REGRESSION / LR_C_10 / threshold 0.20
```

Comparator B is descriptive only because it is already observed development evidence.

Do not use Comparator B to alter the Phase 12R grid after results.

---

# 21. Retention-policy selection within each family

For `BEST_RIDGE_CONFIG` and `BEST_XGBR_CONFIG`, rank only eligible retention policies.

Primary:

`highest worst-fold BASE net expectancy`

Tie-breakers:

```text
1. higher mean STRESS_MEDIUM net expectancy
2. higher mean BASE net profit factor
3. higher mean Spearman correlation
4. higher mean actual validation retention
5. smaller nominal retention percentage
```

Freeze:

```text
BEST_RIDGE_POLICY
BEST_XGBR_POLICY
```

---

# 22. Preferred model-family selection

Compare:

```text
BEST_RIDGE_CONFIG + BEST_RIDGE_POLICY
BEST_XGBR_CONFIG + BEST_XGBR_POLICY
```

using development folds only.

Rank:

```text
1. higher worst-fold BASE net expectancy
2. higher mean STRESS_MEDIUM net expectancy
3. higher mean BASE net profit factor
4. higher mean Spearman correlation
5. exact tie -> prefer RIDGE_REGRESSION
```

Freeze exactly one:

```text
PREFERRED_ECONOMIC_MODEL_FAMILY
PREFERRED_ECONOMIC_MODEL_CONFIG
PREFERRED_ECONOMIC_FILTER_POLICY
```

No 2025 performance may influence this.

---

# 23. Development gate

Evaluate the preferred economic model on WF1/WF2 validation only.

Criteria:

```text
A. selected >= 1000 in BOTH validation folds

B. BASE net expectancy > 0
   in BOTH validation folds

C. BASE net profit factor > 1
   in BOTH validation folds

D. STRESS_MEDIUM net expectancy > 0
   in BOTH validation folds

E. Spearman(predicted_net_r, actual_BASE_net_r) > 0
   in BOTH validation folds

F. no leakage-critical FAIL
```

Disposition:

`SUPPORTED_FOR_INTERNAL_TEST`

only if A–F all pass.

If B/C/D/E fail:

`NOT_SUPPORTED_FOR_INTERNAL_TEST`

If data/reconciliation/leakage/reproducibility fails:

`BLOCKED`

---

# 24. Stop rule

If `NOT_SUPPORTED_FOR_INTERNAL_TEST`, do not inspect 2025 performance.

Do not run Phase 12B "just to see."

Do not immediately add another target/model/grid.

Return the negative result for external review.

If `SUPPORTED_FOR_INTERNAL_TEST`, still do not inspect 2025. Freeze the model/config/filter policy and request external review first.

---

# 25. 2025 performance guard

Create a Phase 12R-specific API boundary.

Any function that:

```text
extracts y
fits a model
produces a prediction
computes a regression metric
computes economics
fits a retention cutoff
```

must reject a row with:

```text
analysis_open_time >= 2025-01-01T00:00:00Z
```

The existing full-file parser may parse the raw frozen file for integrity/fold filtering, but no Phase 12R target/performance function may consume such a row.

Tests must inject a 2025 row and verify rejection before target/evaluation use.

---

# 26. 2026 holdout guard

The existing Phase 11 holdout guard remains mandatory.

No acquisition/read/model calculation involving:

```text
2026-01-01 .. 2026-09-01
```

is permitted.

Report:

```text
2025 model-performance data: UNCONSUMED
2026 external holdout: UNTOUCHED
```

---

# 27. Target-distribution report

For development data only (2022–2024), report target distribution:

```text
overall
by fold
by symbol
by timeframe
by side
```

Metrics:

```text
count
mean
median
std
p05
p25
p75
p95
positive-net-R count
positive-net-R rate
```

Do not compute or report 2025 target distribution.

This is descriptive and may not trigger a new feature/target change inside the same run.

---

# 28. Target-alignment diagnosis

On 2022–2024 development rows only, report:

```text
mean BASE net R when old label_tp1_success = 1
mean BASE net R when old label_tp1_success = 0

distribution of BASE net R by:
WIN
LOSS
EXPIRED

fraction of old TP1-positive rows with BASE net R <= 0
fraction of old TP1-negative rows with BASE net R > 0
```

This is diagnosis only.

Do not change target based on this result; the net-R target is already frozen before execution.

---

# 29. No target transformations

Do not:

```text
winsorize
clip
standardize y
log-transform y
bucket y
drop large-loss rows
weight by outcome
weight by symbol/timeframe
```

Use realized BASE net R verbatim.

---

# 30. Reproducibility

Run the full real Phase 12R development twice.

Require identical:

```text
BEST_RIDGE_CONFIG
BEST_XGBR_CONFIG
BEST_RIDGE_POLICY
BEST_XGBR_POLICY
PREFERRED_ECONOMIC_MODEL_FAMILY
PREFERRED_ECONOMIC_MODEL_CONFIG
PREFERRED_ECONOMIC_FILTER_POLICY

selected validation row IDs
cutoff values within strict numerical tolerance
regression metrics within 1e-9 where deterministic
economic Decimal metrics exactly
development disposition
```

XGBoost must use `n_jobs=1`.

If reproducibility fails, BLOCK.

---

# 31. Leakage audit

Generate an explicit audit covering at least:

```text
1. Phase 11 dataset identity unchanged
2. Phase 11 schema unchanged
3. Phase 12A evidence unchanged
4. production code unchanged
5. model X remains exactly frozen 26 + 3
6. BASE net R appears only as y/evaluation, never X
7. no risk/audit/future field enters X
8. target comes verbatim from tp1_net_r_base
9. no cost formula recomputation for target
10. only WF1/WF2 folds used
11. target/model/performance layer rejects 2025 rows
12. no 2025 target statistics
13. no 2025 prediction/economic metrics
14. 2026 holdout guard remains active
15. Ridge grid exact
16. XGBRegressor grid exact
17. retention grid exact
18. train-only preprocessing
19. retention cutoff fit on TRAIN predictions only
20. validation does not influence cutoff
21. hyperparameter selection precedes filter selection
22. filter selection precedes family selection
23. no target transformation
24. no feature selection
25. no calibration
26. no relabeling of accepted Phase 7 outcomes
27. no INTERNAL_TEST loader call
28. exact dependency versions verified for real experiment
29. reproducibility pass
```

Any critical FAIL => `BLOCKED`.

---

# 32. Research artifacts

Create:

```text
services/engine/research/ml_economic_target/results/
├── ECONOMIC_TARGET_PROTOCOL.json
├── TARGET_DISTRIBUTION.json
├── TARGET_ALIGNMENT_DIAGNOSIS.json
├── REGRESSION_RESULTS.json
├── HYPERPARAMETER_SELECTION.json
├── FILTER_POLICY_RESULTS.json
├── MODEL_FAMILY_SELECTION.json
├── PREFERRED_ECONOMIC_MODEL_SPEC.json
├── LEAKAGE_AUDIT.md
└── DEVELOPMENT_REPORT.md
```

Do not create 2025/internal-test result artifacts.

Raw predictions stay gitignored under:

`services/engine/research/ml_economic_target/data/`

---

# 33. Preferred economic model spec

`PREFERRED_ECONOMIC_MODEL_SPEC.json` must include:

```text
economic_model_protocol_version
economic_target_version
preprocess_version
filter_policy_version

dataset_version
feature_schema_version

model_family
model_config_id
exact_hyperparameters

filter_policy_id
nominal_retention_fraction
fold-specific TRAIN-derived score cutoffs

development_fold_ids
development_disposition

seed
exact dependency versions
created_from_commit
```

No 2025 or 2026 metric.

---

# 34. Tests

Add focused tests for at least:

```text
target extracted exactly from tp1_net_r_base
Decimal -> finite float model boundary
target unavailable handling
2025 target extraction rejected
2025 prediction rejected
2025 metric/economic evaluation rejected
2026 guard preserved

26 + 3 X contract
no audit field in X

Ridge grid exact
XGBRegressor grid exact
retention grid exact

train-only scaler
train-only encoder
TRAIN-only score cutoff
validation never fits cutoff

deterministic quantile definition
tie behavior
minimum selected sample rule

regression metrics
naive mean comparator
Spearman calculation

hyperparameter ranking
filter-policy ranking
family ranking
development gate

economic identity join
accepted BASE net R reused
STRESS_MEDIUM accepted repricing reused

target distribution excludes 2025
alignment diagnosis excludes 2025

reproducibility
frozen evidence diff
```

Synthetic fixtures only in CI.

No live Binance.
No real full development run in CI.

---

# 35. Real Phase 12R run is mandatory

Using the existing Phase 11 local raw dataset:

1. verify accepted dataset identity;
2. verify exact dependency versions;
3. load only WF1/WF2 eligible memberships for research;
4. derive `y_base_net_r` only for allowed development rows;
5. generate target-distribution + alignment evidence;
6. train all 3 Ridge configs on both folds;
7. train all 4 XGBoost-regression configs on both folds;
8. evaluate regression metrics;
9. freeze BEST_RIDGE_CONFIG;
10. freeze BEST_XGBR_CONFIG;
11. generate TRAIN + validation predictions for winners;
12. fit each frozen retention cutoff from TRAIN predictions only;
13. evaluate selected validation subsets economically;
14. freeze one policy per family;
15. freeze one preferred economic model;
16. apply development gate;
17. generate leakage audit;
18. rerun the full development a second time;
19. verify reproducibility;
20. stop without 2025 performance.

Synthetic tests alone are insufficient.

---

# 36. Required console summary

Print:

```text
Phase 12R: ml-economic-target-v0.1

Target:
tp1-base-net-r-v0.1

Dataset:
vsignal-ml-dataset-v1:...

Development only:
WF1 train/validation = 49652 / 47318
WF2 train/validation = 97045 / 45566

BEST RIDGE:
<config>
WF1 MAE / Spearman
WF2 MAE / Spearman
policy <TOP_xx>
WF1 BASE exp / PF / STRESS exp
WF2 BASE exp / PF / STRESS exp

BEST XGBR:
...

PREFERRED:
<family/config/policy>

Development disposition:
SUPPORTED_FOR_INTERNAL_TEST
or
NOT_SUPPORTED_FOR_INTERNAL_TEST
or
BLOCKED

2025 model-performance consumed: NO
2026 external holdout accessed: NO
```

---

# 37. Documentation

Update:

```text
CURRENT_PHASE.md
README.md
docs/ROADMAP.md
docs/DECISIONS.md
docs/TESTING_STRATEGY.md
```

Create:

`docs/ML_ECONOMIC_TARGET_RESEARCH.md`

Document clearly:

```text
Phase 12A was a valid negative classifier study.
Phase 12R is a separately versioned target/objective redesign.
The same 2022–2024 development history is reused, so Phase 12R is research iteration, not independent validation.
2025 model-performance remains unconsumed.
```

Do not create `MODEL_CARD.md`.

---

# 38. Frozen-code/evidence audit

Before commit compare against:

`98da38317bac1147b4c8da206c2a024b9001b52f`

Expected no changes under:

```text
services/engine/app/
services/engine/alembic/

services/engine/research/phase8/results/
services/engine/research/baseline_diagnosis/results/
services/engine/research/ml_dataset/results/
services/engine/research/ml_model/results/
```

If accepted evidence changes, stop.

---

# 39. Validation

Run:

```bash
./.venv/bin/ruff check .
./.venv/bin/pytest -q
```

Run real Phase 12R separately.

CI must remain green with PostgreSQL + ML extra.

No live HTTP.

---

# 40. Git

Only after:

```text
real Phase 12R development completed
reproducibility PASS
leakage audit PASS
2025 model-performance unconsumed
2026 untouched
tests green
frozen evidence clean
```

create a new commit.

Preferred message:

`research: test VSignal cost-aware economic target`

Push to:

`origin/main`

No force push.
Do not amend Phase 12A.

Verify CI.

---

# 41. Required final report

Return:

# VSignal Phase 12R Cost-Aware Economic Target Report

## Status
PASS / FAIL / BLOCKED

## Phase state
Confirm:
- Phase 12A DONE / ACCEPTED
- Phase 12R REVIEW_PENDING
- Phase 12B LOCKED
- 2025 model-performance UNCONSUMED
- 2026 external holdout UNTOUCHED

## Protocol
- economic model protocol
- target version
- preprocess version
- filter-policy version
- seed
- exact dependency versions

## Target
Explain exact `tp1_net_r_base` provenance and why it is y, never X.

## Target alignment diagnosis
Report old TP1-success vs BASE-net-R alignment statistics.

## Dataset
- exact hash
- WF1 counts
- WF2 counts
- 26 + 3 input contract

## Ridge development
All 3 configs:
- WF1 metrics
- WF2 metrics
- means
Identify BEST_RIDGE_CONFIG.

## XGBoost regression development
All 4 configs:
- WF1 metrics
- WF2 metrics
- means
Identify BEST_XGBR_CONFIG.

## Naive mean comparator
By fold.

## Filter policies
Show TOP_05/TOP_10/TOP_20/TOP_30 for both family winners:
- TRAIN-derived cutoff
- validation selected count
- actual retention
- BASE expectancy/PF
- STRESS_MEDIUM expectancy
- eligibility

## Best Ridge economic filter
Full WF1/WF2 result.

## Best XGBR economic filter
Full WF1/WF2 result.

## Preferred economic model
- family
- config
- exact params
- filter policy
- why selected under frozen rule

## Comparator
Compare development economics to:
- full deterministic baseline
- accepted Phase 12A preferred classifier
No post-hoc retuning.

## Development gate
A–F individually PASS/FAIL.

## Development disposition
Exactly one:
- SUPPORTED_FOR_INTERNAL_TEST
- NOT_SUPPORTED_FOR_INTERNAL_TEST
- BLOCKED

## 2025 internal test
State exactly:

`2025 MODEL PERFORMANCE: NOT CONSUMED`

Also disclose if the full frozen dataset file was parsed only for integrity / fold filtering.

## 2026 external holdout
Expected:
`UNTOUCHED`

## Leakage audit
All items.

## Reproducibility
Second real run results.

## Files
Code/evidence/docs.

## Tests
- ruff
- local pytest
- PostgreSQL CI
- Phase 12R test count

## Dependencies
No new ML library.
Show experiment version pins.

## Frozen-code/evidence audit
Exact diff result from `98da383...`.

## Git
- full SHA
- message
- working tree
- push

## CI
Exact result.

## Scope

`Did you compute/use 2025 model performance?`
Expected: `No.`

`Did you access 2026?`
Expected: `No.`

`Did you modify Phase 12A evidence?`
Expected: `No.`

`Did you add new indicators/features?`
Expected: `No.`

`Did you change target after seeing Phase 12R results?`
Expected: `No.`

`Did you begin Phase 12B?`
Expected: `No.`

## Review handoff

If SUPPORTED, end exactly:

`Phase 12R is ready for external review. The cost-aware economic model is supported on both development folds, while 2025 model-performance and the 2026 external holdout remain unconsumed. Phase 12B remains locked.`

If NOT_SUPPORTED, end exactly:

`Phase 12R is ready for external review with a NOT_SUPPORTED_FOR_INTERNAL_TEST disposition. 2025 model-performance and the 2026 external holdout remain unconsumed. Phase 12B remains locked.`

If BLOCKED, end exactly:

`Phase 12R is blocked and ready for external review. 2025 model-performance and the 2026 external holdout remain unconsumed. Phase 12B remains locked.`

---

# 42. Final instruction

Do not keep changing the target until one looks profitable.

This phase gets exactly one new primary target:

`realized TP1 BASE net R`

and exactly two preregistered model families:

```text
Ridge Regression
XGBoost Regression
```

with exactly four preregistered retention policies.

A valid outcome is:

`NOT_SUPPORTED_FOR_INTERNAL_TEST`

If that happens, stop.

The purpose is to test whether direct economic-target alignment fixes the core problem without spending the 2025 internal-test performance or the 2026 external holdout.
