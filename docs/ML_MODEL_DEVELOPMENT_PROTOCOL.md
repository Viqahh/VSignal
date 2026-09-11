# ML Model Development Protocol — Pre-registration for Phase 12

This is a **declaration, not an implementation**. No model is trained under
this document — it freezes the Phase 12 plan now, before any model result
can bias it.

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
