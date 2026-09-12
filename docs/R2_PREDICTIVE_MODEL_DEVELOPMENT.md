# R2B Full-Market Predictive Model Development (`r2-multiclass-model-v0.1`)

**Status: DONE / ACCEPTED — `NOT_SUPPORTED_FOR_ECONOMIC_RESEARCH`** (externally
reviewed and accepted, including the predicted-side concentration
acceptance-cleanup fix below). **R2C is LOCKED / DO NOT RUN.**

Predictive-model development over the accepted, frozen R2A full-market
dataset
(`vsignal-r2-dataset-v1:4916fa68a3d1249b29ab9f5838c83b8e4969837950a6503c618b4d74f8d75c3c`).
Trains on WF1/WF2 development folds only. **R2B does not perform the 2025
internal test and makes no profitability claim.**

## R2B is predictive development only

R2A removed the economically unsupported `trend-baseline-v0.1`/`risk-v0.1`
candidate gate and built an independent full-market direction label. R2B
asks a narrower, purely predictive question: can the frozen 23-feature +
symbol/timeframe causal input predict that independent first-touch
direction label (`BUY`/`SELL`/`NO_TRADE`) with repeatable walk-forward value
on the 2023 and 2024 development validation periods? R2B is not a
production signal, not a calibrated confidence, not an economic trading
strategy, and not a 2025 internal-test result.

## R2A label is independent full-market first-touch direction

The label predicted here is exactly the accepted R2A label: after candle
`t` closes, using the next-bar open as the reference, which symmetric
±1.0 ATR14(t) barrier is reached first within the frozen horizon (`M15`/
`H1`→12 bars, `H4`→30 bars) — `BUY` (upper first), `SELL` (lower first), or
`NO_TRADE` (neither). `UNAVAILABLE` rows are excluded from all R2B model
matrices; they are never a training class. R2B does not modify this label,
its ATR multiple, its horizon, or its ambiguity policy in any way.

## Frozen protocol

```text
R2_MODEL_PROTOCOL_VERSION = r2-multiclass-model-v0.1
R2_PREPROCESS_VERSION     = r2-multiclass-preprocess-v0.1
R2_ACTION_POLICY_VERSION  = r2-directional-margin-policy-v0.1
SEED = 1729
R2_CLASS_ORDER = (BUY, SELL, NO_TRADE) -> (0, 1, 2)
```

Model input: exactly the accepted R2A 23 causal market-state features
(`R2_FEATURE_COLUMNS_V0_1`) + `symbol`/`timeframe` categorical context.
`side`, `raw_score`, `technical_score`, `signal_strength`, and every R2A
audit/future field (`reference_entry`, `atr14` absolute value,
`barrier_distance`, `upper_barrier`, `lower_barrier`, `occurred_at`,
`label_expires_at`, `direction_class`, `resolution`) are explicitly
prohibited via an allowlist loader — never "all numeric columns except
label." `class_weight = None` throughout; the empirical class prior
(`BUY ≈ 47.2%`, `SELL ≈ 48.7%`, `NO_TRADE ≈ 3.7%` on the accepted R2A
development universe) is preserved — no resampling, no SMOTE, no class
weighting.

## Model families and grids

Two preregistered families only, on the accepted WF1/WF2 folds:

- **Multinomial Logistic Regression** (`lbfgs`, `max_iter=3000`,
  `class_weight=None`) — `R2_LR_C_0_1` / `R2_LR_C_1` / `R2_LR_C_10`.
- **XGBoost multiclass** (`multi:softprob`, `num_class=3`, `n_estimators=300`,
  `min_child_weight=5`, `subsample=0.8`, `colsample_bytree=0.8`,
  `reg_lambda=1.0`, `reg_alpha=0.0`, `random_state=1729`, `n_jobs=1`,
  `tree_method=hist`) — `R2_XGB_D3_LR005` / `R2_XGB_D3_LR010` /
  `R2_XGB_D5_LR005` / `R2_XGB_D5_LR010`.

Preprocessing is fit fresh per fold, TRAIN-only: a `OneHotEncoder` on the
frozen canonical `symbol`/`timeframe` categories for both families, plus a
`StandardScaler` on the 23 numeric/boolean features for Logistic Regression
only (XGBoost uses raw values). Unknown categories raise rather than being
silently learned.

## Real result

**Logistic Regression** (mean over WF1+WF2): `R2_LR_C_0_1` log loss
`0.8193`, `R2_LR_C_1` `0.8192`, `R2_LR_C_10` `0.8192` — essentially flat
across the C grid. `BEST_R2_LR_CONFIG = R2_LR_C_10` (lowest mean log loss,
tie-broken by marginally higher mean macro PR AUC).

**XGBoost multiclass** (mean over WF1+WF2): `R2_XGB_D3_LR005` log loss
`0.8181`, `R2_XGB_D3_LR010` `0.8184`, `R2_XGB_D5_LR005` `0.8184`,
`R2_XGB_D5_LR010` `0.8213`. `BEST_R2_XGB_CONFIG = R2_XGB_D3_LR005`.

Both winners clear the TRAIN-prevalence naive comparator's log loss in both
folds (naive ≈ `0.837` WF1 / `0.813` WF2), but by a narrow margin. **NO_TRADE
recall is 0 in every configuration** — with NO_TRADE prevalence only
`~3-4%`, no evaluated model ever predicts it; this is reported honestly, not
hidden, per §35.

**Directional action policy (TOP_10, the eligible policy for both
winners):** XGBoost — WF1 `18388` selected (`10.16%` retention), directional
hit rate `50.51%`, Wilson 95% LB `49.78%`; WF2 `14956` selected (`8.15%`
retention), hit rate `51.38%`, Wilson LB `50.58%`. Logistic Regression —
WF1 `17240` selected, hit rate `49.93%`, Wilson LB `49.18%`; WF2 `13730`
selected, hit rate `50.31%`, Wilson LB `49.47%`. `TOP_05` was also eligible
for both families; `TOP_20`/`TOP_30` were eligible too, all clustering
around the same ~50% hit rate — retention does not meaningfully change the
directional accuracy, which is the central negative finding.

**Preferred: `XGBOOST_MULTICLASS` / `R2_XGB_D3_LR005` / `TOP_10`** (higher
worst-fold directional hit rate than the Logistic Regression winner).

## Predicted-side concentration diagnostic (acceptance-cleanup fix)

External review found that the required concentration diagnostics for the
preferred selected validation subsets computed `by_symbol` and
`by_timeframe`, but never `by_predicted_side`, even though
`CONCENTRATION_WARN_SIDE = 0.70` was already defined and the action-policy
evidence already recorded the predicted BUY/SELL counts needed to compute
it. This did not change the negative disposition, but was fixed before
final acceptance by reusing the already-computed preferred fold-policy
`predicted_BUY_count`/`predicted_SELL_count`/`selected_count` — no new
research choice, no change to selection or gate logic.

For the preferred (`XGBOOST_MULTICLASS`/`R2_XGB_D3_LR005`/`TOP_10`) selected
validation subsets:

```text
WF1: predicted BUY=6938, SELL=11450, total selected=18388  (BUY≈37.73%, SELL≈62.27%)
WF2: predicted BUY=5573, SELL=9383,  total selected=14956  (BUY≈37.26%, SELL≈62.74%)
```

Neither fold's predicted-side share exceeds the frozen `>70%` warning
threshold, so no side-concentration warning fires in either fold. See
`R2B_MODEL_FAMILY_SELECTION.json`'s `concentration` field for the full
`by_symbol`/`by_timeframe`/`by_predicted_side`/`warnings` evidence.

## Predictive development gate

```text
A. selected_count >= 1000 in both folds:        PASS  (18388 / 14956)
B. directional_hit_rate > 0.50 in both folds:   PASS  (0.5051 / 0.5138)
C. Wilson 95% LOWER bound > 0.50 in both folds: FAIL  (0.4978 WF1 / 0.5058 WF2)
D. log loss < naive prevalence log loss:        PASS  (both folds)
E. BUY/SELL PR AUC > their validation prevalence: PASS (both folds)
F. no leakage-critical FAIL:                    PASS  (35/35 PASS)
```

**Development disposition: `NOT_SUPPORTED_FOR_ECONOMIC_RESEARCH`.** The
point-estimate directional hit rate is narrowly above 50% in both folds,
but WF1's Wilson 95% lower bound (`49.78%`) does not clear 50% — the
apparent edge is not statistically distinguishable from chance at the
frozen confidence level. This is close to the boundary, not a resounding
negative, but the frozen gate requires both folds to clear the lower bound,
and WF1 does not.

## No profitability claim

`SUPPORTED_FOR_ECONOMIC_RESEARCH` was **not** reached, so no separately
reviewed economic-research phase (R2C) is opened. Even had the gate passed,
`SUPPORTED_FOR_ECONOMIC_RESEARCH` would mean only that the model shows
repeatable directional predictive value justifying an economic
trade/execution mapping under a future preregistered protocol — never
"profitable," "positive expectancy," "ready for 2025," or
"production-ready." No stop-loss, take-profit, position-sizing, fee
threshold, risk-reward ratio, portfolio allocation, drawdown gate, profit
factor, or economic expectancy was defined or optimized anywhere in this
package. No probability calibration was performed; no field named
"confidence" exists anywhere in this package.

## 2025 remains unconsumed

No 2025 R2 labels, class balance, model predictions, or metrics were
computed. No `INTERNAL_TEST`/2025 loader exists in R2B. Every fold-loading
call re-verifies `analysis_open_time < 2025-01-01T00:00:00Z` in addition to
R2A's own guard. The 2026 external holdout remains untouched — no allowed
fold-spec window reaches `2026-01-01T00:00:00Z`.

## R2C is LOCKED / DO NOT RUN

Because R2B's disposition is `NOT_SUPPORTED_FOR_ECONOMIC_RESEARCH` and the
preregistered gate failed, R2C is not next — per the frozen stop rule this
phase halts here: the 2025 internal test is not opened; R2C is not started;
no additional model family, grid, or class-weighting scheme is added "to
see what happens"; and the label/features/policies are not retuned on the
same development history merely to search for a passing result. A valid
outcome of R2B is exactly this — `NOT_SUPPORTED_FOR_ECONOMIC_RESEARCH` — and
this result is accepted. Any future predictive redesign requires a separate
research decision and a new externally reviewed protocol.

Full evidence: `services/engine/research/r2_model/results/`.
