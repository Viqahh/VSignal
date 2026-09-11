# VSignal — Phase 12A Claude Code Prompt
## Predictive Model Development — Walk-Forward Selection & Freeze

Use **Ponytail FULL**.

Repository:
`Viqahh/VSignal`

Expected starting HEAD:
`1978a2f4518118db2ab987f393870d174486c072`

Phase 11 and its acceptance cleanup have passed external review.

Current accepted state:

```text
Phase 0–8 = DONE
R1 Baseline Diagnosis = DONE
Phase 9 = DEFERRED
Phase 10 = DEFERRED
Phase 11 = DONE / ACCEPTED
Phase 12 = LOCKED / NEXT
2026 holdout = UNTOUCHED
```

This task starts **Phase 12A only**.

Phase 12 is deliberately split into:

```text
Phase 12A
  walk-forward model development on 2022–2024 only
  -> choose/freeze preferred model + threshold

external review

Phase 12B
  one-shot 2025 INTERNAL_TEST
```

Do **not** consume the 2025 INTERNAL_TEST in this task.

Do **not** access 2026.

Do **not** implement Phase 13 calibration.

---

# 1. Why Phase 12 is split

The Phase 11 preregistration says the 2025 `INTERNAL_TEST` may be read only
after model/hyperparameter/threshold selection is frozen using the two
walk-forward development folds.

Therefore Phase 12A must finish and commit:

```text
preferred model family
preferred hyperparameters
preprocessing contract
threshold
development metrics
development economic results
```

before any 2025 internal-test result exists.

This is a research-integrity boundary.

A later externally approved Phase 12B prompt will be the only task allowed to
perform the one-shot 2025 internal test.

---

# 2. Mandatory reading

Before writing code, read completely:

1. `CLAUDE.md`
2. `AGENTS.md`
3. `CURRENT_PHASE.md`
4. `docs/RESEARCH_AND_SYSTEM_SPEC.md`
   - §20 Predictive ML
   - §20.1 First model family
   - §20.2 ML target
   - §20.3 Dataset columns
   - §20.4 Training leakage controls
   - §21 Model Calibration
   - §32 Phase 11 / Phase 12 / Phase 13
5. `docs/ML_DATASET_SPEC.md`
6. `docs/ML_MODEL_DEVELOPMENT_PROTOCOL.md`
7. `docs/BASELINE_EVALUATION.md`
8. `docs/BASELINE_DIAGNOSIS.md`
9. `docs/BACKTEST_METHOD.md`
10. `docs/FEATURE_SPEC.md`
11. `docs/SIGNAL_SPEC.md`
12. `docs/RISK_SPEC.md`
13. `docs/DECISIONS.md`
14. `docs/ROADMAP.md`
15. `docs/TESTING_STRATEGY.md`
16. `services/engine/research/ml_dataset/`
17. `services/engine/research/phase8/`
18. `services/engine/app/backtest/`

Save this exact prompt as:

```text
prompts/PHASE_12A_CLAUDE_PROMPT.md
```

Create:

```text
reviews/PHASE_12A_REVIEW_CHECKLIST.md
```

---

# 3. Frozen Phase 11 dataset contract

Do not rebuild or change Phase 11 evidence.

Dataset:

```text
vsignal-ml-dataset-v1:
2a0225b068e5d5da1e33ecbfe5dea749a409e21bbe026980cd7a7ff7bdfd5d78
```

Source candidate universe:

```text
186158 candidate rows
186075 labeled
83 unavailable
```

Primary target:

```text
tp1-barrier-success-v0.1
label_tp1_success
```

Model input:

```text
26 MODEL_FEATURE_COLUMNS_V0_1
+
3 categorical context fields:
symbol
timeframe
side
```

Never use any audit/future/label field as X.

---

# 4. Phase state

At start update status to:

```text
Phase 11 = DONE / ACCEPTED
Phase 12A = ACTIVE
Phase 12B = LOCKED
Phase 13+ = LOCKED / FUTURE
Phase 9/10 = DEFERRED
```

Also explicitly record:

```text
2025 INTERNAL_TEST = LOCKED / UNCONSUMED
2026 EXTERNAL HOLDOUT = LOCKED / UNTOUCHED
```

At successful Phase 12A completion:

```text
Phase 12A = REVIEW_PENDING
Phase 12B = LOCKED pending external review
```

Do not mark Phase 12 DONE.

---

# 5. Development data allowed in Phase 12A

Use only these Phase 11 fold memberships:

```text
WF1_TRAIN
2022-01-01 <= t < 2023-01-01

WF1_VALIDATION
2023-01-01 <= t < 2024-01-01

WF2_TRAIN
2022-01-01 <= t < 2024-01-01

WF2_VALIDATION
2024-01-01 <= t < 2025-01-01
```

with the already-frozen conservative `expires_at` purging.

Allowed actual eligible counts:

```text
WF1 train      49652
WF1 validation 47318

WF2 train      97045
WF2 validation 45566
```

Do not alter those memberships.

---

# 6. 2025 and 2026 access prohibition

Freeze:

```text
PHASE12A_DEV_END = 2025-01-01T00:00:00Z
EXTERNAL_HOLDOUT_START = 2026-01-01T00:00:00Z
```

Phase 12A may not:

- compute any feature distribution on 2025;
- compute any label statistic on 2025;
- generate 2025 predictions;
- calculate 2025 classification metrics;
- calculate 2025 economic metrics;
- inspect 2025 model performance;
- use 2025 for early stopping or hyperparameters;
- access any 2026 row at all.

Do not call Phase 11:

```text
INTERNAL_REFIT
INTERNAL_TEST
```

loaders from model-development code.

Create an explicit runtime guard that rejects a development row with:

```text
analysis_open_time >= 2025-01-01T00:00:00Z
```

for all Phase 12A model-selection/evaluation functions.

This guard is **in addition** to Phase 11's 2026 holdout guard.

Tests must prove the 2025 boundary is rejected.

---

# 7. Model-development package

Create research code under:

```text
services/engine/research/ml_model/
```

Suggested shape:

```text
__init__.py
protocol.py
data.py
preprocess.py
models.py
classification.py
economics.py
selection.py
develop.py
verify.py
```

Tests:

```text
services/engine/tests/ml_model/
```

Do not create production inference code under `app/` yet.

This remains research.

---

# 8. Required dependencies

Phase 12 is the first phase allowed to add ML libraries.

Add an optional extra, preferably:

```toml
[project.optional-dependencies]
ml = [
    "scikit-learn>=1.6,<2.0",
    "xgboost>=2.1,<4.0"
]
```

Adjust exact lower bounds only if repository/runtime compatibility requires it.

Do not add pandas.

NumPy may arrive transitively and may be used because scikit-learn/XGBoost
require it.

Update engine CI so the model research tests install:

```text
.[dev,ml]
```

Record the exact resolved versions of:

```text
Python
NumPy
scikit-learn
XGBoost
```

in the Phase 12A run manifest.

No GPU dependency.

---

# 9. Reproducibility constants

Freeze:

```text
ML_MODEL_PROTOCOL_VERSION = "ml-model-development-v0.1"
PREPROCESS_VERSION = "ml-preprocess-v0.1"
THRESHOLD_POLICY_VERSION = "ml-filter-threshold-v0.1"
SEED = 1729
```

For XGBoost use deterministic settings:

```text
random_state = 1729
n_jobs = 1
tree_method = "hist"
objective = "binary:logistic"
eval_metric = "logloss"
```

Do not use GPU.

Do not use random CV.

---

# 10. Phase 12A model-input contract

Every model observation consists of:

## A. Numeric/boolean causal features

Exactly the 26:

```text
MODEL_FEATURE_COLUMNS_V0_1
```

from `row.features`.

## B. Categorical causal context

Exactly:

```text
symbol
timeframe
side
```

from the Phase 11 `categorical_context`.

No other field may enter X.

Use:

```text
load_labeled_model_rows(...)
```

or a wrapper around it.

Do not dynamically select numeric columns.

---

# 11. Preprocessing contract

Do not preprocess the entire dataset before splitting.

Every fold gets a fresh preprocessing fit.

## Categorical

Use one-hot encoding for:

```text
symbol
timeframe
side
```

Allowed canonical categories are frozen from the product contract:

```text
symbol:
BNBUSDT
BTCUSDT
ETHUSDT
SOLUSDT

timeframe:
H1
H4
M15

side:
BUY
SELL
```

Use deterministic column order.

Unknown category handling:

```text
error for official Phase 12A data
```

Do not silently learn a new category from validation.

## Logistic Regression numeric preprocessing

Fit `StandardScaler` on TRAIN numeric features only.

Apply the fitted scaler to the corresponding validation fold.

## XGBoost numeric preprocessing

No standard scaling.

Use the raw frozen numeric/boolean causal values.

## Encoder discipline

Even with canonical categories declared, preprocessing objects/pipelines must
be constructed/fitted from the TRAIN path only and then applied to validation.

Validation may never influence scaling statistics or learned preprocessing.

---

# 12. No imputation / no rebalancing

The Phase 11 data contract requires all model features finite and present.

Therefore do not use:

```text
imputation
SMOTE
oversampling
undersampling
```

Do not use `class_weight="balanced"` in the first Logistic Regression study.

Do not use XGBoost `scale_pos_weight` in v0.1.

Reason:

The first model study should preserve the empirical event prior. Threshold
selection handles filtering separately.

---

# 13. Frozen Logistic Regression candidate grid

Model family ID:

```text
LOGISTIC_REGRESSION
```

Use:

```text
solver = "lbfgs"
penalty = "l2"
max_iter = 3000
class_weight = None
random_state = 1729 where accepted by the selected sklearn API
```

Evaluate exactly:

```text
LR_C_0_1  C=0.1
LR_C_1    C=1.0
LR_C_10   C=10.0
```

No other LR hyperparameter search in Phase 12A.

---

# 14. Frozen XGBoost candidate grid

Model family ID:

```text
XGBOOST
```

Common settings:

```text
objective="binary:logistic"
eval_metric="logloss"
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
XGB_D3_LR005
max_depth=3
learning_rate=0.05

XGB_D3_LR010
max_depth=3
learning_rate=0.10

XGB_D5_LR005
max_depth=5
learning_rate=0.05

XGB_D5_LR010
max_depth=5
learning_rate=0.10
```

No early stopping.

No additional grid after seeing results.

No Bayesian optimization / Optuna / random search.

---

# 15. Classification metrics

For every model config and every validation fold report:

```text
ROC AUC
PR AUC
log loss
Brier score
validation prevalence
```

Also report a naive constant-probability comparator:

```text
probability = TRAIN positive rate
```

for:

```text
PR AUC reference
log loss
Brier score
```

Do not call raw model probability "confidence."

Use:

```text
raw_probability
```

or:

```text
predicted_probability
```

Phase 13 owns calibration.

---

# 16. Hyperparameter selection within each family

Select one LR config and one XGBoost config using **only WF1/WF2
classification metrics**.

Primary ranking:

```text
highest mean PR AUC across WF1 + WF2
```

Tie-breakers, in order:

```text
1. lower mean log loss
2. lower mean Brier score
3. lower-complexity / lexicographically earlier frozen config ID
```

Do not use any economic metric yet for hyperparameter selection.

Do not use 2025.

Freeze:

```text
BEST_LR_CONFIG
BEST_XGB_CONFIG
```

before threshold selection.

---

# 17. Out-of-fold development predictions

For each winning family config:

```text
BEST_LR_CONFIG
BEST_XGB_CONFIG
```

retain the two genuine validation prediction sets:

```text
WF1 validation predictions
WF2 validation predictions
```

Each prediction record must include only:

```text
row_id
analysis_open_time
symbol
timeframe
side
y_true
predicted_probability
fold_id
model_family
model_config_id
```

Economic audit joins may use row identity separately, but future economics
must never become model input.

Raw development prediction files should be gitignored.

Commit only aggregate evidence/manifests.

---

# 18. Frozen probability-threshold grid

After BEST_LR_CONFIG and BEST_XGB_CONFIG are fixed, evaluate exactly these raw
probability thresholds:

```text
0.10
0.12
0.14
0.16
0.18
0.20
0.25
0.30
```

No threshold outside this grid may be introduced after seeing results.

For a row:

```text
take_signal = predicted_probability >= threshold
```

Use `>=` exactly.

---

# 19. Minimum selected sample rule

A threshold is eligible only if it selects at least:

```text
MIN_SELECTED_PER_VALIDATION_FOLD = 1000
```

in **both** WF1 and WF2 validation.

If a threshold selects fewer than 1000 in either fold:

```text
THRESHOLD_INELIGIBLE_LOW_SAMPLE
```

Do not rank it as preferred.

---

# 20. Economic evaluation must reuse accepted machinery

The model is a filter over deterministic candidate signals.

Economic evaluation must reuse the accepted Phase 7 / Phase 8 economics
machinery.

Do not invent a second transaction-cost formula.

For each selected subset report:

```text
selected count
retention rate

BASE:
net expectancy R
net profit factor
max drawdown R

STRESS_MEDIUM:
net expectancy R
net profit factor

calendar-year / fold consistency
symbol concentration
timeframe concentration
side concentration
```

Use the same accepted cost assumptions as Phase 8:

```text
BASE
fee 10 bps/side
slippage 2 bps/side
spread 0 bps

STRESS_MEDIUM
fee 10 bps/side
slippage 5 bps/side
spread 2 bps
```

Join development probabilities back to the accepted Phase 7 trades by
deterministic identity.

Do not recompute barrier outcomes.

Do not mutate Phase 7 or Phase 8 code.

---

# 21. Frozen deterministic comparator

For each validation fold also compute economics for the full frozen baseline
candidate set in that exact fold.

Comparator:

```text
trend-baseline-v0.1
risk-v0.1
backtest-v0.1
```

The ML model must be evaluated as:

```text
filtered subset
vs
full deterministic candidate set
```

on the same fold and cost scenario.

Do not compare against a different market window.

---

# 22. Threshold ranking within each model family

For each of:

```text
BEST_LR_CONFIG
BEST_XGB_CONFIG
```

rank only eligible thresholds.

Primary criterion:

```text
highest worst-fold BASE net expectancy
=
max threshold of min(
    WF1_BASE_net_expectancy,
    WF2_BASE_net_expectancy
)
```

Tie-breakers:

```text
1. higher mean STRESS_MEDIUM net expectancy across WF1/WF2
2. higher mean BASE net profit factor
3. higher mean signal retention rate
4. lower numeric threshold
```

Freeze:

```text
BEST_LR_THRESHOLD
BEST_XGB_THRESHOLD
```

No 2025 data may influence this.

---

# 23. Model-family selection

Compare the finalized:

```text
BEST_LR_CONFIG + BEST_LR_THRESHOLD
BEST_XGB_CONFIG + BEST_XGB_THRESHOLD
```

using development folds only.

Rank:

```text
1. higher worst-fold BASE net expectancy
2. higher mean STRESS_MEDIUM net expectancy
3. higher mean BASE net profit factor
4. higher mean PR AUC
5. if exactly tied, prefer Logistic Regression
```

Freeze exactly one:

```text
PREFERRED_MODEL_FAMILY
PREFERRED_MODEL_CONFIG
PREFERRED_THRESHOLD
```

before Phase 12A ends.

---

# 24. Development gate

After the preferred model is frozen, evaluate this gate using only WF1/WF2
validation:

```text
A. selected >= 1000 rows in each validation fold

B. BASE net expectancy > 0
   in BOTH WF1 and WF2

C. BASE net profit factor > 1
   in BOTH WF1 and WF2

D. STRESS_MEDIUM net expectancy > 0
   in BOTH WF1 and WF2

E. PR AUC > validation prevalence
   in BOTH WF1 and WF2

F. no leakage-critical FAIL
```

If all pass:

```text
DEVELOPMENT_DISPOSITION = SUPPORTED_FOR_INTERNAL_TEST
```

If any B/C/D/E fail:

```text
DEVELOPMENT_DISPOSITION = NOT_SUPPORTED_FOR_INTERNAL_TEST
```

If data/reconciliation/leakage fails:

```text
DEVELOPMENT_DISPOSITION = BLOCKED
```

---

# 25. Critical rule about 2025 after a negative gate

If:

```text
DEVELOPMENT_DISPOSITION = NOT_SUPPORTED_FOR_INTERNAL_TEST
```

then Phase 12A must stop there.

Do **not** consume the 2025 INTERNAL_TEST merely to "see what happens."

External review will decide whether to:
- stop this model protocol;
- revise the dataset/model protocol under a new version;
- or run another separately preregistered research step.

This preserves the internal test.

---

# 26. If development gate passes

Even if:

```text
SUPPORTED_FOR_INTERNAL_TEST
```

Phase 12A still must **not** read 2025.

Instead commit the frozen model/threshold specification and request external
review.

Phase 12B will perform the one-shot 2025 test later.

---

# 27. No calibration

Do not:

```text
Platt scale
isotonic regress
temperature scale
```

Do not fit a calibrator.

Do not produce a field called:

```text
confidence
```

Brier score is allowed as a raw-probability diagnostic only.

Phase 13 handles calibration.

---

# 28. No feature importance-driven redesign

You may report:

```text
LR coefficients
XGBoost gain/importances
```

as descriptive diagnostics if deterministic and clearly labeled.

But do not:

- drop features because importance is low;
- add features because importance suggests it;
- rerun models after inspecting importance;
- redesign Phase 11 schema.

Feature selection is out of scope.

---

# 29. Research artifacts

Create:

```text
services/engine/research/ml_model/results/
├── DEVELOPMENT_PROTOCOL.json
├── CLASSIFICATION_RESULTS.json
├── HYPERPARAMETER_SELECTION.json
├── THRESHOLD_RESULTS.json
├── MODEL_FAMILY_SELECTION.json
├── PREFERRED_MODEL_SPEC.json
├── LEAKAGE_AUDIT.md
└── DEVELOPMENT_REPORT.md
```

Do not create:

```text
INTERNAL_TEST_RESULTS.json
```

in Phase 12A.

Do not commit raw prediction rows.

Suggested gitignored local path:

```text
services/engine/research/ml_model/data/
```

---

# 30. Preferred model spec

`PREFERRED_MODEL_SPEC.json` must include:

```text
model_protocol_version
model_family
model_config_id
exact_hyperparameters
preprocess_version

dataset_version
feature_schema_version
label_version
split_version

model_input:
  numeric feature names
  categorical context names

threshold_policy_version
raw_probability_threshold

development_fold_ids

development_disposition

exact dependency versions

seed

created_from_commit
```

No 2025 result.

No 2026 result.

---

# 31. Leakage audit

Generate Phase 12A leakage checks covering at minimum:

```text
1. Phase 11 dataset hash exact-match
2. Phase 11 schema exact-match
3. only frozen 26 + 3 input fields enter X
4. no audit/future/label field enters X
5. preprocessing fit on TRAIN only
6. validation never fit/transformed before train fit
7. no random split / random CV
8. only WF1/WF2 used in model selection
9. no INTERNAL_REFIT / INTERNAL_TEST loader call
10. no 2025 development row accepted
11. no 2026 data accepted
12. LR grid exactly frozen
13. XGBoost grid exactly frozen
14. threshold grid exactly frozen
15. hyperparameters selected before threshold optimization
16. threshold selected before preferred family freeze
17. no calibration
18. no feature selection
19. economic outcomes never model features
20. accepted Phase 7 outcomes reused; no relabeling
21. Phase 11 evidence unchanged
22. production code unchanged
```

Any critical FAIL:

```text
Phase 12A = BLOCKED
```

---

# 32. Development reproducibility

For the selected:

```text
BEST_LR_CONFIG
BEST_XGB_CONFIG
PREFERRED_MODEL
```

rerun development training/prediction from scratch with the same seed.

Require:

- same selected config IDs;
- same preferred family;
- same threshold;
- classification metrics equal within deterministic numerical tolerance;
- selected row IDs exactly equal;
- economic metrics exact/Decimal-equivalent where applicable.

Record library versions.

If XGBoost yields nondeterminism despite `n_jobs=1`, stop and report it rather
than loosening the reproducibility check silently.

---

# 33. No 2025 model artifact refit in Phase 12A

Do not refit on:

```text
2022–2024
```

for internal test yet.

Do not produce the final internal-test model.

Phase 12A only trains the fold-specific development models necessary to
select/freeze the model protocol.

Phase 12B performs refit + one-shot test.

---

# 34. Classification report requirements

`DEVELOPMENT_REPORT.md` must show for every frozen config:

```text
WF1 metrics
WF2 metrics
mean metrics
```

Then clearly identify:

```text
BEST_LR_CONFIG
BEST_XGB_CONFIG
```

Include train and validation prevalence.

Do not omit poor configs.

---

# 35. Threshold report requirements

For every threshold in the frozen grid and both winning family configs report:

```text
WF1 selected count
WF1 retention
WF1 BASE expectancy
WF1 BASE PF
WF1 STRESS_MEDIUM expectancy

WF2 selected count
WF2 retention
WF2 BASE expectancy
WF2 BASE PF
WF2 STRESS_MEDIUM expectancy

eligibility status
```

Do not hide thresholds that perform badly.

---

# 36. Concentration diagnostics

For each family-selected threshold report selected-trade share by:

```text
symbol
timeframe
side
calendar year / validation fold
```

Flag:

```text
>70% in one symbol
>85% in one timeframe
>70% in one side
```

as concentration warnings.

Warnings do not automatically fail the gate, but must be surfaced.

---

# 37. Naive comparator

For each validation fold report a constant model:

```text
p = training positive prevalence
```

Compare model vs naive on:

```text
PR AUC
log loss
Brier score
```

This is not a trading strategy.

Do not apply an economic threshold to the naive probability model.

---

# 38. Phase 12A results must not change Phase 11

Do not modify:

```text
services/engine/research/ml_dataset/results/
```

Do not change:

```text
vsignal-ml-dataset-v1:
2a0225b068e5d5da1e33ecbfe5dea749a409e21bbe026980cd7a7ff7bdfd5d78
```

Do not regenerate Phase 11 evidence.

---

# 39. No database migration

Do not add migration `0003`.

Phase 12A model-development evidence remains research artifacts.

Production model persistence/inference belongs to a later reviewed phase.

---

# 40. Documentation

Update:

```text
CURRENT_PHASE.md
README.md
docs/ROADMAP.md
docs/DECISIONS.md
docs/TESTING_STRATEGY.md
docs/ML_MODEL_DEVELOPMENT_PROTOCOL.md
```

Create:

```text
docs/ML_MODEL_DEVELOPMENT_RESULTS.md
```

Do not create `MODEL_CARD.md` yet.

The model is research-only and has not passed the 2025 internal test.

---

# 41. Tests

Add focused deterministic tests for at least:

```text
model-input contract 26 + 3
Phase12A 2025 guard
Phase11 2026 guard still enforced
train-only scaler fit
train-only encoder fit
canonical category order
unknown category rejection
LR grid exact
XGB grid exact
threshold grid exact
sample minimum
hyperparameter ranking
threshold ranking
model-family ranking
classification metrics
naive comparator
economic join identity
no audit field in X
no relabeling
no calibration
no INTERNAL_TEST access
dataset hash exact
preferred-spec serialization
reproducibility
frozen production/evidence diff
```

Use small synthetic fixtures in CI.

Do not run the full real model development in CI.

No live Binance.

---

# 42. Real Phase 12A development run is mandatory

Synthetic tests are insufficient.

Using the existing local Phase 11 dataset:

1. verify dataset hash;
2. load only the allowed WF1/WF2 memberships;
3. train all 3 LR configs on both folds;
4. train all 4 XGB configs on both folds;
5. compute all classification metrics;
6. freeze BEST_LR_CONFIG;
7. freeze BEST_XGB_CONFIG;
8. generate development validation predictions;
9. evaluate the 8 frozen thresholds for both family winners;
10. freeze one threshold per family;
11. freeze one preferred family/config/threshold;
12. apply the development gate;
13. generate evidence;
14. run the full development twice for reproducibility.

Do not load 2025 performance.

Do not access 2026.

---

# 43. Required console summary

Print a compact final development summary, for example:

```text
Phase 12A: ml-model-development-v0.1

Dataset:
vsignal-ml-dataset-v1:...

WF1 train/validation: 49652 / 47318
WF2 train/validation: 97045 / 45566

BEST LR:
<config>
mean PR AUC ...
threshold ...
WF1 BASE exp ...
WF2 BASE exp ...

BEST XGB:
<config>
mean PR AUC ...
threshold ...
WF1 BASE exp ...
WF2 BASE exp ...

PREFERRED:
<family/config/threshold>

Development disposition:
SUPPORTED_FOR_INTERNAL_TEST
or
NOT_SUPPORTED_FOR_INTERNAL_TEST
or
BLOCKED

2025 internal test accessed: NO
2026 external holdout accessed: NO
```

---

# 44. Frozen-code/evidence audit

Before commit compare against:

```text
1978a2f4518118db2ab987f393870d174486c072
```

Expected no changes under:

```text
services/engine/app/
services/engine/alembic/

services/engine/research/phase8/results/
services/engine/research/baseline_diagnosis/results/
services/engine/research/ml_dataset/results/
```

If accepted evidence changes, stop.

---

# 45. Validation

Run:

```bash
./.venv/bin/ruff check .
./.venv/bin/pytest -q
```

Run CI with PostgreSQL and ML extras installed.

Run the real Phase 12A development separately.

---

# 46. Git

Only after:

- real development complete;
- reproducibility pass;
- leakage audit PASS;
- 2025 untouched;
- 2026 untouched;
- full tests green;
- preferred model spec frozen;

commit.

Preferred message:

```text
research: develop VSignal phase 12A predictive models
```

Push to:

```text
origin/main
```

No force push.

Verify CI.

---

# 47. Required final report

Return:

# VSignal Phase 12A Predictive Model Development Report

## Status
PASS / FAIL / BLOCKED

## Phase state
Confirm:
- Phase 11 DONE/ACCEPTED
- Phase 12A REVIEW_PENDING
- Phase 12B LOCKED
- 2025 INTERNAL_TEST UNCONSUMED
- 2026 EXTERNAL HOLDOUT UNTOUCHED

## Protocol
- model protocol version
- preprocess version
- threshold policy version
- dataset/schema/label versions
- seed
- dependency versions

## Dataset
- exact hash
- WF1 counts
- WF2 counts
- input contract 26 + 3

## Logistic Regression development
For all 3 configs:
- WF1 metrics
- WF2 metrics
- mean
Then identify BEST_LR_CONFIG.

## XGBoost development
For all 4 configs:
- WF1 metrics
- WF2 metrics
- mean
Then identify BEST_XGB_CONFIG.

## Naive comparator
By fold.

## Threshold economics
Show all 8 thresholds for BEST LR and BEST XGB.

## Best LR filter
- threshold
- selected counts / retention
- BASE metrics by fold
- STRESS_MEDIUM expectancy by fold
- concentration

## Best XGB filter
Same.

## Preferred model
- family
- config
- exact hyperparameters
- threshold
- why selected under frozen ranking

## Development gate
A–F individually PASS/FAIL.

## Development disposition
Exactly one:
- SUPPORTED_FOR_INTERNAL_TEST
- NOT_SUPPORTED_FOR_INTERNAL_TEST
- BLOCKED

## 2025 internal test
Expected:
`NOT ACCESSED`

## 2026 external holdout
Expected:
`NOT ACCESSED`

## Leakage audit
All items.

## Reproducibility
- second run
- selected config equality
- threshold equality
- prediction/selected-ID equality
- metric equality/tolerance

## Files
Research code/evidence/docs.

## Tests
- ruff
- pytest local
- PostgreSQL CI
- ML test count

## Dependencies
List exact new dependencies.

## Frozen-code/evidence audit
Exact result from `1978a2f...`.

## Git
- full SHA
- message
- working tree
- push

## CI
Exact result.

## Scope
Answer:

`Did you use 2025 INTERNAL_TEST performance?`
Expected: `No.`

`Did you access 2026?`
Expected: `No.`

`Did you calibrate probability?`
Expected: `No.`

`Did you modify Phase 11 dataset evidence?`
Expected: `No.`

`Did you deploy or create production inference?`
Expected: `No.`

## Review handoff

If SUPPORTED:
End exactly:

`Phase 12A development is ready for external review. The preferred model and threshold are frozen, while the 2025 internal test and 2026 external holdout remain untouched. Phase 12B remains locked.`

If NOT_SUPPORTED:
End exactly:

`Phase 12A development is ready for external review with a NOT_SUPPORTED_FOR_INTERNAL_TEST disposition. The 2025 internal test and 2026 external holdout remain untouched. Phase 12B remains locked.`

If BLOCKED:
End exactly:

`Phase 12A is blocked and ready for external review. The 2025 internal test and 2026 external holdout remain untouched. Phase 12B remains locked.`

---

# 48. Final instruction

Do not keep tuning until a model looks profitable.

This task has a deliberately small, frozen search space.

A legitimate result is:

```text
NOT_SUPPORTED_FOR_INTERNAL_TEST
```

If that happens, preserve the 2025 internal test and stop.

The purpose of Phase 12A is to determine whether a simple Logistic Regression
or XGBoost filter shows repeatable value on genuine walk-forward development
folds without spending the internal or external holdouts.
