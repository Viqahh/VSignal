# VSignal — R2B Claude Code Prompt
## Full-Market Predictive Model Development — Multiclass Direction v0.1

Use **Ponytail FULL**.

Repository:
`Viqahh/VSignal`

Expected starting HEAD:
`0226a2225bfb4e2a313ba83881ecb78b27029d10`

External review has accepted and frozen R2A.

Accepted R2A identity:

```text
dataset protocol = r2-full-market-dataset-v0.1
feature schema   = r2-market-features-v0.1
label            = r2-first-touch-direction-v0.1
split            = r2-chronological-split-v0.1

dataset =
vsignal-r2-dataset-v1:
4916fa68a3d1249b29ab9f5838c83b8e4969837950a6503c618b4d74f8d75c3c
```

Accepted R2A empirical facts:

```text
candidate opportunities = 549840
label available         = 545937
unavailable             = 3903

BUY      = 259532
SELL     = 267327
NO_TRADE = 19078

WF1 train      = 181128
WF1 validation = 180933

WF2 train      = 362277
WF2 validation = 183444
```

Project state:

```text
Phase 12A = DONE / ACCEPTED
            NOT_SUPPORTED_FOR_INTERNAL_TEST

Phase 12R = DONE / ACCEPTED
            NOT_SUPPORTED_FOR_INTERNAL_TEST

Phase 12B = LOCKED / DO NOT RUN

R2A = DONE / ACCEPTED
R2B = NEXT / LOCKED

2025 MODEL PERFORMANCE = UNCONSUMED
2026 EXTERNAL HOLDOUT = UNTOUCHED
```

This task begins **R2B only**.

R2B performs predictive-model development using only the accepted R2A
2022–2024 walk-forward development folds.

R2B does **not** perform the 2025 internal test.

R2B does **not** make a profitability claim.

If R2B shows repeatable predictive value, a later separately reviewed R2C
phase may define and test an economic execution mapping on development data
before any 2025 model-performance test is consumed.

---

# 1. R2B research question

R2A removed the economically unsupported `trend-baseline-v0.1` / `risk-v0.1`
candidate gate.

R2B asks:

> Can the frozen 23+2 causal market-state input predict the independent
> first-touch direction label (`BUY` / `SELL` / `NO_TRADE`) with repeatable
> walk-forward value on 2023 and 2024 development validation periods?

This is a predictive research question.

It is not yet:

```text
a production signal
a calibrated confidence
an economic trading strategy
a 2025 internal-test result
```

---

# 2. Mandatory reading

Before writing code, read completely:

1. `CLAUDE.md`
2. `AGENTS.md`
3. `CURRENT_PHASE.md`
4. `docs/RESEARCH_AND_SYSTEM_SPEC.md`
5. `docs/R2_CANDIDATE_UNIVERSE_SPEC.md`
6. `docs/FEATURE_SPEC.md`
7. `docs/BACKTEST_METHOD.md`
8. `docs/ML_MODEL_DEVELOPMENT_PROTOCOL.md`
9. `docs/ML_MODEL_DEVELOPMENT_RESULTS.md`
10. `docs/ML_ECONOMIC_TARGET_RESEARCH.md`
11. `docs/DECISIONS.md`
12. `docs/ROADMAP.md`
13. `docs/TESTING_STRATEGY.md`
14. `services/engine/research/r2_dataset/`
15. `services/engine/research/r2_dataset/results/`
16. `services/engine/research/ml_model/`
17. `services/engine/research/ml_economic_target/`

Save this exact prompt as:

```text
prompts/R2B_PREDICTIVE_MODEL_DEVELOPMENT_PROMPT.md
```

Create:

```text
reviews/R2B_REVIEW_CHECKLIST.md
```

---

# 3. Phase state

At start record:

```text
R2A = DONE / ACCEPTED

R2B = ACTIVE

R2C = LOCKED
Phase 12B = LOCKED / DO NOT RUN

2025 MODEL PERFORMANCE = UNCONSUMED
2026 EXTERNAL HOLDOUT = UNTOUCHED
```

At successful R2B completion:

```text
R2B = REVIEW_PENDING
R2C = LOCKED pending external review
```

Do not mark R2B DONE before external review.

---

# 4. Frozen accepted R2A dataset

Before training anything, verify exact accepted identity:

```text
vsignal-r2-dataset-v1:
4916fa68a3d1249b29ab9f5838c83b8e4969837950a6503c618b4d74f8d75c3c
```

Verify:

```text
R2_DATASET_PROTOCOL_VERSION = r2-full-market-dataset-v0.1
R2_FEATURE_SCHEMA_VERSION   = r2-market-features-v0.1
R2_LABEL_VERSION            = r2-first-touch-direction-v0.1
R2_SPLIT_VERSION            = r2-chronological-split-v0.1
```

Do not modify:

```text
services/engine/research/r2_dataset/results/
```

Do not regenerate accepted evidence.

If the raw gitignored R2A rows are missing, you may reconstruct the raw
2022–2024 row file using the frozen accepted R2A generator **only into a
temporary/gitignored location**, provided:

1. no R2A result artifact is rewritten;
2. the reconstructed canonical dataset hash equals the accepted hash exactly;
3. no 2025/2026 source is requested.

If exact identity cannot be reproduced, stop:

```text
R2B = BLOCKED
```

---

# 5. Allowed development data

Use only the already-frozen R2A walk-forward memberships.

```text
WF1_TRAIN      = 181128
WF1_VALIDATION = 180933

WF2_TRAIN      = 362277
WF2_VALIDATION = 183444
```

These counts are after:

```text
label_available == true
theoretical-expiry purge
```

Use the accepted R2A loader/split semantics.

Do not change membership.

---

# 6. 2025 / 2026 prohibition

Freeze:

```text
R2B_DEVELOPMENT_END = 2025-01-01T00:00:00Z
```

R2B may not:

```text
build R2 2025 labels
load a 2025 R2 model fold
compute 2025 class balance
compute 2025 model predictions
compute 2025 metrics
fit preprocessing on 2025
select hyperparameters from 2025
select action policy from 2025
inspect economic results from 2025
```

Add an explicit R2B development guard rejecting any model/evaluation row with:

```text
analysis_open_time >= 2025-01-01T00:00:00Z
```

2026 remains untouched.

Do not create `INTERNAL_TEST` / 2025 loaders in R2B.

---

# 7. R2B protocol versions

Freeze:

```text
R2_MODEL_PROTOCOL_VERSION  = "r2-multiclass-model-v0.1"
R2_PREPROCESS_VERSION      = "r2-multiclass-preprocess-v0.1"
R2_ACTION_POLICY_VERSION   = "r2-directional-margin-policy-v0.1"

SEED = 1729
```

Class order is frozen:

```text
R2_CLASS_ORDER = ("BUY", "SELL", "NO_TRADE")
```

Numeric encoding for model libraries:

```text
BUY      -> 0
SELL     -> 1
NO_TRADE -> 2
```

Do not use `UNAVAILABLE` as a training class.

---

# 8. Frozen model input

R2B model input is exactly the accepted R2A input:

## Numeric / boolean

Exactly the 23 `R2_FEATURE_COLUMNS_V0_1` fields:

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

## Categorical context

Exactly:

```text
symbol
timeframe
```

No new feature.
No dropped feature.

Explicitly forbidden in X:

```text
side
raw_score
technical_score
signal_strength

reference_entry
atr14 absolute value
barrier_distance
upper_barrier
lower_barrier
occurred_at
label_expires_at
direction_class
resolution

any future OHLC
any future return
```

Use an explicit allowlist.

---

# 9. Class-distribution facts

The accepted R2A development universe is approximately:

```text
BUY      ~47.2%
SELL     ~48.6%
NO_TRADE ~3.5%
```

`NO_TRADE` is especially rare on H4.

This is a known property of the frozen label.

Do not change:

```text
ATR multiple
horizon
label
sampling
class construction
```

because of the imbalance.

Do not oversample.
Do not undersample.
Do not use SMOTE.

For R2B v0.1 use:

```text
class_weight = None
```

and preserve the empirical prior.

Class weighting may only be considered under a new externally reviewed
protocol if v0.1 is insufficient.

---

# 10. Preprocessing

Canonical categorical orders:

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
```

Unknown official category = error.

Every fold must use fresh preprocessing.

## Logistic Regression

Use:

```text
TRAIN-only OneHotEncoder for symbol/timeframe
TRAIN-only StandardScaler for 23 numeric/boolean features
```

The fitted transform is then applied to validation.

## XGBoost

Use:

```text
TRAIN-only OneHotEncoder for symbol/timeframe
raw 23 numeric/boolean values without StandardScaler
```

No imputation.

Validation must never influence scaler/encoder fit.

---

# 11. Exact ML dependency versions for real experiment

Reuse the already-established research environment:

```text
Python        3.12.x
NumPy         2.5.3
scikit-learn  1.9.1
XGBoost       3.4.1
```

Use the existing research ML constraints mechanism.

Do not add a new ML library.

The real R2B run must record and verify the exact versions before execution.

If exact versions differ, stop rather than silently running a different
scientific experiment.

---

# 12. Model family A — multinomial Logistic Regression

Family ID:

```text
MULTINOMIAL_LOGISTIC_REGRESSION
```

Use scikit-learn `LogisticRegression`.

Frozen common settings:

```text
solver = "lbfgs"
max_iter = 3000
class_weight = None
```

Do not set a deprecated `multi_class` argument unless the installed API
strictly requires it.

Evaluate exactly:

```text
R2_LR_C_0_1   C = 0.1
R2_LR_C_1     C = 1.0
R2_LR_C_10    C = 10.0
```

No additional LR tuning.

---

# 13. Model family B — XGBoost multiclass

Family ID:

```text
XGBOOST_MULTICLASS
```

Frozen common settings:

```text
objective = "multi:softprob"
num_class = 3
eval_metric = "mlogloss"

n_estimators = 300
min_child_weight = 5
subsample = 0.8
colsample_bytree = 0.8
reg_lambda = 1.0
reg_alpha = 0.0

random_state = 1729
n_jobs = 1
tree_method = "hist"
```

Evaluate exactly:

```text
R2_XGB_D3_LR005
max_depth = 3
learning_rate = 0.05

R2_XGB_D3_LR010
max_depth = 3
learning_rate = 0.10

R2_XGB_D5_LR005
max_depth = 5
learning_rate = 0.05

R2_XGB_D5_LR010
max_depth = 5
learning_rate = 0.10
```

No early stopping.
No extra grid.
No Optuna.
No random search.
No GPU.

---

# 14. Per-fold classification metrics

For every config on both WF1 and WF2 validation report:

```text
multiclass log loss
accuracy
balanced accuracy
macro F1

per-class:
precision
recall
F1
PR AUC / average precision
ROC AUC where mathematically defined

macro one-vs-rest PR AUC
macro one-vs-rest ROC AUC

confusion matrix
validation class prevalence
```

Do not hide poor `NO_TRADE` performance.

Do not call raw probabilities "confidence."

Use:

```text
predicted_probability
raw_probability
```

---

# 15. Naive comparators

For every fold compute:

## A. Train-prevalence probability comparator

Prediction vector is constant:

```text
P(class) = TRAIN class prevalence
```

Report:

```text
multiclass log loss
per-class PR AUC
macro PR AUC
```

## B. Train-majority-class comparator

Always predict the most common TRAIN class.

Report:

```text
accuracy
balanced accuracy
macro F1
```

These are predictive comparators only.

No economic claim.

---

# 16. Hyperparameter selection within each family

Select one LR config and one XGBoost config using only WF1/WF2
classification results.

Primary:

```text
lowest mean multiclass log loss across WF1 + WF2
```

Tie-breakers:

```text
1. higher mean macro PR AUC
2. higher mean balanced accuracy
3. lower-complexity / lexicographically earlier frozen config ID
```

Freeze:

```text
BEST_R2_LR_CONFIG
BEST_R2_XGB_CONFIG
```

before action-policy selection.

Do not use action-policy metrics for hyperparameter selection.

---

# 17. Directional action score

R2B is allowed to study an **abstaining predictive policy**, but not trading
P&L.

For a row with probabilities:

```text
p_buy
p_sell
p_no_trade
```

let:

```text
predicted_class = argmax(p_buy, p_sell, p_no_trade)
```

Use frozen class-order tie-breaking.

A row is direction-eligible only if:

```text
predicted_class in {BUY, SELL}
```

For a direction-eligible row, define:

```text
directional_margin
=
p(predicted_direction)
-
max(
    p(opposite_direction),
    p(NO_TRADE)
)
```

This is a raw probability margin, not a calibrated confidence.

Rows predicted `NO_TRADE` are not action-eligible.

---

# 18. Frozen directional-retention policies

After `BEST_R2_LR_CONFIG` and `BEST_R2_XGB_CONFIG` are frozen, evaluate
exactly:

```text
TOP_05
TOP_10
TOP_20
TOP_30
```

For each fold/model/policy:

1. fit the model on TRAIN;
2. generate TRAIN probabilities;
3. keep TRAIN rows whose argmax class is BUY/SELL;
4. calculate their `directional_margin`;
5. derive the score cutoff from TRAIN only using:

```python
numpy.quantile(
    train_directional_margins,
    1 - retention_fraction,
    method="higher",
)
```

6. generate validation probabilities;
7. validation row is selected only if:
   - argmax is BUY or SELL; and
   - `directional_margin >= frozen_train_cutoff`.

Never fit a cutoff from validation predictions.

Ties may cause realized retention to differ from nominal retention.

Report actual retention.

---

# 19. Selected directional-prediction metrics

For every selected validation subset report:

```text
selected_count
actual_retention_rate

predicted_BUY_count
predicted_SELL_count

true_BUY_count
true_SELL_count
true_NO_TRADE_count

directional_hit_count
directional_hit_rate

directional_only_accuracy
  = accuracy after excluding selected true-NO_TRADE rows
  (diagnostic only)

NO_TRADE_contamination_rate
  = selected true-NO_TRADE / selected_count

95% Wilson interval for directional_hit_rate

by:
symbol
timeframe
predicted side
validation year/fold
```

Freeze:

```text
directional_hit =
1 when selected predicted BUY and true label BUY
or selected predicted SELL and true label SELL

directional_hit =
0 for:
wrong direction
or true NO_TRADE
```

This is deliberately strict.

A selected `NO_TRADE` truth is not counted as a successful direction call.

---

# 20. Minimum selected sample

A retention policy is eligible only if:

```text
MIN_SELECTED_PER_VALIDATION_FOLD = 1000
```

in both WF1 and WF2 validation.

Otherwise:

```text
POLICY_INELIGIBLE_LOW_SAMPLE
```

---

# 21. Policy selection within each model family

For the frozen family winner:

```text
BEST_R2_LR_CONFIG
BEST_R2_XGB_CONFIG
```

rank eligible policies using only development validation.

Primary:

```text
highest worst-fold directional_hit_rate
```

Tie-breakers:

```text
1. higher mean directional_hit_rate
2. higher mean Wilson 95% lower bound
3. lower mean NO_TRADE contamination
4. higher mean actual retention
5. smaller nominal retention fraction
```

Freeze:

```text
BEST_R2_LR_POLICY
BEST_R2_XGB_POLICY
```

No 2025 information may influence this.

---

# 22. Preferred R2 predictive family

Compare:

```text
BEST_R2_LR_CONFIG + BEST_R2_LR_POLICY

BEST_R2_XGB_CONFIG + BEST_R2_XGB_POLICY
```

using development folds only.

Primary:

```text
higher worst-fold directional_hit_rate
```

Tie-breakers:

```text
1. higher mean directional_hit_rate
2. higher mean Wilson lower bound
3. lower mean NO_TRADE contamination
4. lower mean multiclass log loss
5. exact tie -> prefer MULTINOMIAL_LOGISTIC_REGRESSION
```

Freeze exactly one:

```text
PREFERRED_R2_MODEL_FAMILY
PREFERRED_R2_MODEL_CONFIG
PREFERRED_R2_ACTION_POLICY
```

---

# 23. Predictive development gate

R2B does not gate directly to the 2025 internal test.

It gates only whether the model deserves a separately reviewed economic
research phase.

For the preferred model/policy, evaluate:

```text
A.
selected_count >= 1000
in BOTH WF1 and WF2 validation

B.
directional_hit_rate > 0.50
in BOTH validation folds

C.
Wilson 95% LOWER bound for directional_hit_rate > 0.50
in BOTH validation folds

D.
preferred model multiclass log loss
<
train-prevalence naive log loss
in BOTH validation folds

E.
BUY PR AUC > BUY validation prevalence
AND
SELL PR AUC > SELL validation prevalence
in BOTH validation folds

F.
no leakage-critical FAIL
```

If A–F all pass:

```text
R2B_DEVELOPMENT_DISPOSITION =
SUPPORTED_FOR_ECONOMIC_RESEARCH
```

If B/C/D/E fails:

```text
R2B_DEVELOPMENT_DISPOSITION =
NOT_SUPPORTED_FOR_ECONOMIC_RESEARCH
```

If data/reconciliation/leakage/reproducibility fails:

```text
R2B_DEVELOPMENT_DISPOSITION =
BLOCKED
```

---

# 24. Important interpretation

`SUPPORTED_FOR_ECONOMIC_RESEARCH` does **not** mean:

```text
profitable
positive expectancy
ready for 2025
production-ready
```

It means only:

> the independent full-market model shows repeatable directional predictive
> value on both development validation periods and justifies defining an
> economic trade/execution mapping under a separate preregistered protocol.

If supported:

```text
R2C = NEXT / LOCKED pending external review
```

If not supported:

```text
stop
do not open 2025
do not keep tuning models
```

---

# 25. No economic tuning in R2B

Do not define or optimize:

```text
stop loss
take profit
position sizing
fee-adjusted threshold
risk-reward
portfolio allocation
drawdown gate
profit factor
economic expectancy
```

The R2A ±1 ATR barriers define the research label only.

R2B is predictive-model development.

Economic strategy mapping belongs to a future R2C only if R2B is supported.

---

# 26. No calibration

Do not perform:

```text
Platt scaling
isotonic calibration
temperature scaling
```

Do not produce a field called:

```text
confidence
```

Probability calibration belongs to a later phase after a supported predictive
and economic protocol.

Raw model probabilities are allowed only for model metrics and the frozen
directional-margin policy.

---

# 27. No feature redesign

Do not:

```text
add indicators
drop features by importance
select features from validation
add baseline raw_score
add baseline side
add absolute prices
```

You may report descriptive:

```text
LR coefficients
XGBoost feature importance
```

but they may not trigger same-run retuning.

---

# 28. R2B research package

Create:

```text
services/engine/research/r2_model/
```

Suggested modules:

```text
__init__.py
protocol.py
data.py
preprocess.py
models.py
metrics.py
action_policy.py
selection.py
develop.py
verify.py
report.py
```

Tests:

```text
services/engine/tests/r2_model/
```

No production inference code under `app/`.

---

# 29. Raw predictions

Raw prediction rows must remain gitignored.

Recommended:

```text
services/engine/research/r2_model/data/
```

Prediction record may include:

```text
row_id
analysis_open_time
symbol
timeframe
true_class
predicted_class
p_buy
p_sell
p_no_trade
directional_margin
fold_id
model_family
config_id
```

Do not commit hundreds of thousands of prediction rows.

---

# 30. Committed R2B evidence

Create:

```text
services/engine/research/r2_model/results/
├── R2B_DEVELOPMENT_PROTOCOL.json
├── R2B_CLASSIFICATION_RESULTS.json
├── R2B_HYPERPARAMETER_SELECTION.json
├── R2B_ACTION_POLICY_RESULTS.json
├── R2B_MODEL_FAMILY_SELECTION.json
├── R2B_PREFERRED_MODEL_SPEC.json
├── R2B_LEAKAGE_AUDIT.md
└── R2B_DEVELOPMENT_REPORT.md
```

Do not create:

```text
2025_INTERNAL_TEST_RESULTS.json
R2B_ECONOMIC_RESULTS.json
```

---

# 31. Preferred model spec

`R2B_PREFERRED_MODEL_SPEC.json` must include:

```text
r2_model_protocol_version
preprocess_version
action_policy_version

accepted_r2_dataset_version
feature_schema_version
label_version
split_version

class_order

model_family
model_config_id
exact_hyperparameters

action_policy_id
nominal_retention_fraction
fold-specific TRAIN-derived margin cutoffs

development_fold_ids

development_disposition

seed
exact dependency versions
created_from_commit
```

No 2025 metric.

No 2026 metric.

No economic result.

---

# 32. Leakage audit

Generate at least these critical checks:

```text
1. accepted R2A dataset hash exact
2. accepted R2A schema/version exact
3. accepted R2A result evidence unchanged
4. prior accepted evidence unchanged
5. production app/Alembic unchanged

6. only WF1/WF2 development folds used
7. no 2025 model/evaluation rows
8. no 2026 access

9. X exactly frozen 23 + symbol/timeframe
10. side absent from X
11. raw_score absent from X
12. technical_score absent from X
13. signal_strength absent from X
14. R2A audit/future fields absent from X

15. UNAVAILABLE rows excluded from model matrices
16. class mapping/order frozen
17. no resampling
18. no class weighting
19. no imputation

20. preprocessing fit TRAIN-only
21. validation never influences encoder/scaler
22. no random CV / random split

23. LR grid exact
24. XGB grid exact
25. hyperparameter selection uses classification metrics only

26. action-policy grid exact
27. margin cutoff fit from TRAIN predictions only
28. validation never fits cutoff
29. policy selection occurs after hyperparameter freeze
30. family selection occurs after policy freeze

31. no economic optimization
32. no calibration
33. no feature selection/redesign

34. deterministic rerun
35. no model training on 2025
```

Any critical FAIL:

```text
R2B = BLOCKED
```

---

# 33. Reproducibility

Run the complete real R2B development twice.

Require identical:

```text
BEST_R2_LR_CONFIG
BEST_R2_XGB_CONFIG

BEST_R2_LR_POLICY
BEST_R2_XGB_POLICY

PREFERRED_R2_MODEL_FAMILY
PREFERRED_R2_MODEL_CONFIG
PREFERRED_R2_ACTION_POLICY

fold-specific TRAIN-derived cutoffs
selected validation row IDs
development disposition
```

Require metric equality within strict deterministic numerical tolerance.

For XGBoost keep:

```text
n_jobs = 1
```

If reproducibility fails, BLOCK.

---

# 34. Concentration diagnostics

For the preferred selected validation subsets report share by:

```text
symbol
timeframe
predicted BUY/SELL
```

Flag warnings if:

```text
>70% one symbol
>85% one timeframe
>70% one predicted direction
```

Warnings do not automatically fail the predictive gate.

Do not change the policy because of a warning.

---

# 35. Model-result honesty

Report all frozen configurations, including poor ones.

Do not suppress:

```text
bad NO_TRADE recall
negative/no improvement in log loss
low macro F1
weak PR AUC
concentration warnings
```

A valid outcome is:

```text
NOT_SUPPORTED_FOR_ECONOMIC_RESEARCH
```

If that happens, stop.

Do not add another model family in the same run.

---

# 36. Real R2B development run is mandatory

Using the accepted R2A raw development rows:

1. verify accepted dataset identity;
2. verify exact dependency versions;
3. load exact WF1 train/validation;
4. load exact WF2 train/validation;
5. verify row counts and class counts against accepted split manifest;
6. train all 3 LR configs on both folds;
7. train all 4 XGB configs on both folds;
8. calculate full classification metrics;
9. freeze BEST_R2_LR_CONFIG;
10. freeze BEST_R2_XGB_CONFIG;
11. generate TRAIN + validation probabilities for family winners;
12. evaluate TOP_05/TOP_10/TOP_20/TOP_30 directional-margin policies;
13. freeze one policy per family;
14. freeze one preferred model/config/policy;
15. apply predictive development gate;
16. generate evidence;
17. rerun the entire real development a second time;
18. verify reproducibility;
19. stop without 2025;
20. stop without economic trading optimization.

Synthetic tests alone are insufficient.

---

# 37. Required compact console summary

Print:

```text
R2B protocol:
r2-multiclass-model-v0.1

Dataset:
vsignal-r2-dataset-v1:4916fa...

WF1 train / validation:
181128 / 180933

WF2 train / validation:
362277 / 183444

BEST LR:
<config>
WF1 logloss / macro PR AUC
WF2 logloss / macro PR AUC
policy <TOP_xx>
WF1 hit rate / Wilson LB
WF2 hit rate / Wilson LB

BEST XGB:
...

PREFERRED:
<family/config/policy>

Development disposition:
SUPPORTED_FOR_ECONOMIC_RESEARCH
or
NOT_SUPPORTED_FOR_ECONOMIC_RESEARCH
or
BLOCKED

2025 model performance consumed:
NO

2026 external holdout accessed:
NO
```

---

# 38. Tests

Add deterministic focused tests for at least:

```text
accepted R2 dataset hash guard
accepted split counts
development-time guard
2025 injected row rejected
2026 guard preserved

23+2 model-input allowlist
prohibited future/baseline fields absent
UNAVAILABLE excluded

class order/mapping exact
canonical categorical order

TRAIN-only scaler
TRAIN-only encoder
unknown category rejection

LR grid exact
XGB grid exact

multiclass log loss
macro/per-class PR AUC
balanced accuracy
macro F1
confusion matrix
naive prevalence comparator
naive majority comparator

directional-margin formula
predicted-NO_TRADE is not action eligible
TRAIN-only quantile cutoff
retention tie handling
minimum selected sample

directional_hit semantics
true NO_TRADE selected -> miss
Wilson interval

hyperparameter ranking
policy ranking
family ranking
development gate

no economic metric/policy
no calibration
reproducibility
frozen evidence diff
```

Use synthetic fixtures in CI.

Do not run the full real R2B development in CI.

No live Binance in CI.

---

# 39. Documentation

Update:

```text
CURRENT_PHASE.md
README.md
docs/ROADMAP.md
docs/DECISIONS.md
docs/TESTING_STRATEGY.md
```

Create:

```text
docs/R2_PREDICTIVE_MODEL_DEVELOPMENT.md
```

Explain clearly:

```text
R2B is predictive development only.
R2A label is independent full-market first-touch direction.
No profitability claim is made.
2025 remains unconsumed.
R2C is allowed only if R2B is supported and externally accepted.
```

Do not create `MODEL_CARD.md`.

---

# 40. Frozen-code / accepted-evidence audit

Before commit compare against:

```text
0226a2225bfb4e2a313ba83881ecb78b27029d10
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
services/engine/research/r2_dataset/results/
```

R2B may add only its own research package/results/tests/docs and update project
status documentation.

---

# 41. Validation

Run:

```bash
./.venv/bin/ruff check .
./.venv/bin/pytest -q
```

Run real R2B development separately.

CI must remain green with PostgreSQL + ML extras.

No live HTTP.

---

# 42. Git

Only after:

```text
accepted R2A identity verified
real R2B development completed
reproducibility PASS
leakage audit PASS
2025 model performance unconsumed
2026 untouched
tests green
accepted evidence clean
production code clean
```

commit.

Preferred message:

```text
research: develop VSignal R2 full-market predictive model
```

Push:

```text
origin/main
```

No amend.
No force push.

Verify CI.

---

# 43. Required final report

Return:

# VSignal R2B Full-Market Predictive Model Development Report

## Status
PASS / FAIL / BLOCKED

## Phase state
Confirm:
- R2A DONE / ACCEPTED
- R2B REVIEW_PENDING
- R2C LOCKED
- Phase 12B LOCKED / DO NOT RUN
- 2025 model performance UNCONSUMED
- 2026 external holdout UNTOUCHED

## Protocol
- model protocol version
- preprocess version
- action-policy version
- class order
- seed
- exact dependency versions

## Dataset
- exact accepted hash
- feature/label/split versions
- WF1 counts
- WF2 counts
- class counts
- 23+2 input contract

## Logistic Regression
Show all 3 configs:
- WF1 metrics
- WF2 metrics
- means
Identify BEST_R2_LR_CONFIG.

## XGBoost
Show all 4 configs:
- WF1 metrics
- WF2 metrics
- means
Identify BEST_R2_XGB_CONFIG.

## Naive comparators
By fold.

## Per-class predictive quality
BUY / SELL / NO_TRADE:
- prevalence
- PR AUC
- precision
- recall
- F1
Include confusion matrix.

## Directional action policies
For TOP_05/TOP_10/TOP_20/TOP_30 for both family winners:
- TRAIN-derived cutoff
- selected validation count
- actual retention
- directional hit rate
- Wilson interval
- NO_TRADE contamination
- predicted BUY/SELL distribution
- eligibility

## Best LR predictive policy
WF1/WF2 details.

## Best XGB predictive policy
WF1/WF2 details.

## Preferred R2 model
- family
- config
- exact hyperparameters
- policy
- why selected under frozen ranking

## Predictive development gate
A–F individually PASS/FAIL.

## Development disposition
Exactly one:
- SUPPORTED_FOR_ECONOMIC_RESEARCH
- NOT_SUPPORTED_FOR_ECONOMIC_RESEARCH
- BLOCKED

## Interpretation
Explicitly state:
- no profitability claim;
- no economic strategy was optimized;
- `SUPPORTED_FOR_ECONOMIC_RESEARCH` does not authorize 2025.

## 2025
State exactly:

`2025 MODEL PERFORMANCE: UNCONSUMED`

## 2026
State:

`EXTERNAL HOLDOUT: UNTOUCHED`

## Leakage audit
All items.

## Reproducibility
Second full development run.

## Concentration diagnostics
By symbol/timeframe/predicted side.

## Files
Code/evidence/docs.

## Tests
- ruff
- local pytest
- PostgreSQL CI
- R2B test count

## Dependencies
No new ML library.
Show exact experiment versions.

## Frozen-code/evidence audit
Exact result from starting SHA.

## Git
- full SHA
- message
- push
- working tree

## CI
Exact result.

## Scope

`Did you use 2025 model performance?`
Expected: `No.`

`Did you access 2026?`
Expected: `No.`

`Did you change the accepted R2A dataset/evidence?`
Expected: `No.`

`Did you optimize trading P&L?`
Expected: `No.`

`Did you calibrate probabilities?`
Expected: `No.`

`Did you add/change features or labels?`
Expected: `No.`

## Review handoff

If SUPPORTED, end exactly:

`R2B predictive development is ready for external review. The independent full-market model is supported for a separately reviewed economic-research phase only; no profitability claim is made, 2025 model-performance remains unconsumed, and the 2026 external holdout remains untouched. R2C remains locked.`

If NOT_SUPPORTED, end exactly:

`R2B predictive development is ready for external review with a NOT_SUPPORTED_FOR_ECONOMIC_RESEARCH disposition. No profitability claim is made, 2025 model-performance remains unconsumed, and the 2026 external holdout remains untouched. R2C remains locked.`

If BLOCKED, end exactly:

`R2B is blocked and ready for external review. 2025 model-performance remains unconsumed, the 2026 external holdout remains untouched, and R2C remains locked.`

---

# 44. Final instruction

Do not keep tuning until the model looks predictive.

R2B has:

```text
one frozen dataset
one frozen feature schema
one frozen label
two model families
small frozen hyperparameter grids
four frozen abstention/retention policies
```

A valid result is:

```text
NOT_SUPPORTED_FOR_ECONOMIC_RESEARCH
```

If that happens, stop.

Do not open 2025.

The purpose is to determine whether removing the old deterministic candidate
gate created a genuinely learnable full-market directional prediction
problem before any economic strategy mapping or internal-test spending.
