# ML Model Development Protocol — Pre-registration for Phase 12

This document's Phase 12A slice (walk-forward development on WF1/WF2 only —
first model family, primary metrics, economic-filter evaluation, and
model-selection discipline through the internal-test boundary) was executed
under `ml-model-development-v0.1`; see
[`docs/ML_MODEL_DEVELOPMENT_RESULTS.md`](ML_MODEL_DEVELOPMENT_RESULTS.md) for
the real, frozen outcome (`NOT_SUPPORTED_FOR_INTERNAL_TEST` — a valid
negative result). The Phase 12B one-shot 2025 internal test and Phase 13
calibration remain **declarations only, not executed**.

## Model input

The frozen model input is **both** of the following, never just one (see
`docs/ML_DATASET_SPEC.md` § Phase 12 model-input contract):

```text
A. 26 numeric/boolean causal feature fields from MODEL_FEATURE_COLUMNS_V0_1
   (row.features)
+
B. 3 categorical causal context fields: symbol, timeframe, side
   (row.identity)
```

Both are known at prediction time and both are valid inputs — the
categorical fields are **not** to be discarded merely because they live in
`row.identity` instead of `row.features`. No future/audit/label field may
enter either component. Categorical encoding (one-hot or otherwise) is a
Phase 12 concern and must be **fit on TRAIN data only**; Phase 11 performs
no encoding of any kind. Use
`research.ml_dataset.loader.load_labeled_model_rows(...)` to load
`(numeric_features, categorical_context, label, row)` explicitly rather than
selecting `row.features` alone.

## Models

- **First model:** Logistic Regression (simple benchmark).
- **Second model:** XGBoost.
- Not LSTM or a custom Transformer architecture in this round.

## Target

`label_tp1_success` (`tp1-barrier-success-v0.1`) only. Phase 12 must not
silently switch to TP2/TP3 because their in-sample metrics look better — that
requires a new label/dataset version and external review.

## Primary classification metrics

ROC AUC, PR AUC, log loss, Brier score — raw probability diagnostics only.
**No probability may be called "confidence" before Phase 13 calibration.**

## Economic evaluation

Apply the model as a **filter** over the deterministic candidate signals and
replay the accepted Phase 7 economics (BASE cost, `execute()`) on the
selected candidate subset. Classification metrics alone are insufficient;
Phase 12 must also report, against the frozen `trend-baseline-v0.1` /
`backtest-v0.1` comparator:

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

No such model result exists yet — Phase 11 produces none.

## Model-selection discipline

- Model and hyperparameter decisions use **only** the two walk-forward
  development folds (WF1, WF2).
- The 2025 `INTERNAL_TEST` slice is read **only once**, after the preferred
  model and threshold policy are frozen on the development folds — it is an
  *internal* final check, not the external untouched holdout, because Phase
  8/R1 already examined aggregate 2025 behavior.
- The external 2026 holdout (`2026-01-01T00:00:00Z ..
  2026-09-01T00:00:00Z`) remains untouched through all of Phase 12.
- Phase 12 must predeclare its threshold-selection logic **before** reading
  the 2025 `INTERNAL_TEST` slice.
- The deterministic baseline (`trend-baseline-v0.1` under `backtest-v0.1`,
  `NOT_SUPPORTED` per Phase 8) remains the frozen comparator — it is not
  deleted; ML must beat it, not replace the ability to compare against it.

## Out of scope for Phase 11

No model is trained, no preprocessing is fit, no threshold is chosen. This
document exists so Phase 12 cannot retroactively rewrite its own rules after
seeing results.
