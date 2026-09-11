# ML Economic Target Research — Phase 12R (`ml-economic-target-v0.1`)

Walk-forward (WF1/WF2) regression development over the accepted Phase 11
dataset (`vsignal-ml-dataset-v1:2a0225b068e5d5da1e33ecbfe5dea749a409e21bbe026980cd7a7ff7bdfd5d78`,
unchanged). Trains on WF1/WF2 development folds only. **2025 model
performance: UNCONSUMED** — no 2025 target statistics, model predictions,
regression/classification metrics, economic metrics, threshold/filter-policy
selection, or model selection were computed or used; the frozen Phase 11
dataset file may be parsed only for integrity / fold filtering. **2026
external holdout: UNTOUCHED.**

**Status: DONE / ACCEPTED.** Externally reviewed and accepted as a valid
negative research result (`NOT_SUPPORTED_FOR_INTERNAL_TEST`).

## Relationship to Phase 12A

Phase 12A trained a binary classifier on TP1-success and found real ranking
signal (PR AUC clearing the prevalence-based naive comparator in both
folds) but no positive after-cost expectancy at any eligible probability
threshold — externally reviewed and **accepted** as a valid negative
result (`NOT_SUPPORTED_FOR_INTERNAL_TEST`).

Phase 12R is **a separately-versioned target/objective redesign, not an
independent validation**: it reuses the *same* accepted Phase 11 dataset and
the *same* 2022–2024 development history (WF1/WF2) as Phase 12A, and the
*same* frozen 26-feature + symbol/timeframe/side model input. The only
thing that changes is what the model is trained to predict — instead of a
binary "did TP1 hit" label, Phase 12R trains directly on the realized,
already-cost-adjusted outcome: **TP1 BASE net R**
(`ECONOMIC_TARGET_VERSION = "tp1-base-net-r-v0.1"`), taken verbatim from
`row.audit["tp1_net_r_base"]` — never recomputed, never a second cost
formula. The hypothesis under test was whether training on the economic
quantity directly (rather than a proxy classification label) would surface
a subset of signals with positive after-cost expectancy that the classifier
missed.

Because both phases share the same development data, Phase 12R's result is
**research iteration**, not fresh out-of-sample confirmation of Phase 12A —
both are read together as two attempts against the same 2022–2024 evidence.

## Dependency versions (this run)

Pinned in `services/engine/research/constraints-ml-v0.1.txt` and verified
before the real run: NumPy `2.5.3`, scikit-learn `1.9.1`, XGBoost `3.4.1`.

## Target distribution (development, 2022–2024, `WF2_TRAIN ∪ WF2_VALIDATION`)

`142611` target-available rows (label_available, TP1 outcome ≠
`INSUFFICIENT_DATA`). Mean BASE net R ≈ `-0.278`, median ≈ `-0.392`, std ≈
`1.015`; positive-net-R rate ≈ `34.2%` (`48838 / 142611`). Full
overall/by-fold/by-symbol/by-timeframe/by-side breakdown:
`research/ml_economic_target/results/TARGET_DISTRIBUTION.json`.

## Target-alignment diagnosis (descriptive; target frozen before this ran)

Mean BASE net R when the old Phase 12A binary label = 1 (TP1 hit): `≈ 1.651`;
when = 0: `≈ -0.538`. Only `0.32%` of old-positive rows have BASE net R ≤ 0
(TP1 hitting but the trade still losing after costs is rare), while `25.4%`
of old-negative rows still have BASE net R > 0. Broken out by accepted TP1
resolution, that is explained entirely by `EXPIRED` outcomes: positive-net-R
rate ≈ `99.68%` for `WIN`, `0%` for `LOSS`, and ≈ `39.58%` for `EXPIRED`
(`80653` rows). In other words, a substantial share of TP1-negative rows are
still BASE-net-positive because `EXPIRED` outcomes can finish with positive
net R even though TP1 was not hit; `LOSS` outcomes show no positive-net-R
rows at all in the accepted development sample. The two targets are
correlated but not interchangeable; this motivated testing the economic
target directly, and is diagnostic only — it did not change the
(already-frozen) target.
Full detail: `research/ml_economic_target/results/TARGET_ALIGNMENT_DIAGNOSIS.json`.

## Ridge Regression development

| Config | WF1 MAE | WF2 MAE | mean MAE | WF1 Spearman | WF2 Spearman | mean Spearman |
|---|---|---|---|---|---|---|
| **RIDGE_A_0_1** | 0.8339 | 0.8236 | **0.8287** | 0.1857 | 0.1465 | 0.1661 |
| RIDGE_A_1 | 0.8344 | 0.8233 | 0.8288 | 0.1827 | 0.1460 | 0.1643 |
| RIDGE_A_10 | 0.8346 | 0.8232 | 0.8289 | 0.1816 | 0.1456 | 0.1636 |

**BEST_RIDGE_CONFIG = `RIDGE_A_0_1`** (lowest mean MAE).

## XGBoost Regression development

| Config | WF1 MAE | WF2 MAE | mean MAE | WF1 Spearman | WF2 Spearman | mean Spearman |
|---|---|---|---|---|---|---|
| **XGBR_D3_LR005** | 0.8025 | 0.8217 | **0.8121** | 0.2488 | 0.1695 | 0.2092 |
| XGBR_D3_LR010 | 0.8066 | 0.8225 | 0.8145 | 0.2374 | 0.1642 | 0.2008 |
| XGBR_D5_LR005 | 0.8071 | 0.8223 | 0.8147 | 0.2367 | 0.1636 | 0.2002 |
| XGBR_D5_LR010 | 0.8153 | 0.8248 | 0.8201 | 0.2170 | 0.1502 | 0.1836 |

**BEST_XGBR_CONFIG = `XGBR_D3_LR005`**.

## Naive mean comparator

Constant prediction = TRAIN-fold mean BASE net R: MAE = `0.8453` (WF1) /
`0.8225` (WF2). The two winning configs do **not** both beat the naive
comparator's MAE in both folds:

- **Ridge (`RIDGE_A_0_1`):** MAE `0.8339` (WF1) / `0.8236` (WF2) — beats
  naive in WF1 (`0.8339 < 0.8453`), but is **slightly worse** than naive in
  WF2 (`0.8236 > 0.8225`).
- **XGBoost Regression (`XGBR_D3_LR005`):** MAE `0.8025` (WF1) / `0.8217`
  (WF2) — beats naive in **both** folds.

Both winning configs have positive Spearman rank correlation with realized
net R in both folds — real, if modest, ranking signal (stronger for
XGBoost: mean Spearman ≈ `0.209` vs Ridge's `0.166`). It is this positive
Spearman correlation, not a clean win against the naive MAE comparator in
every fold, that is the evidence for real (if insufficient) ranking signal.

## Retention-policy (filter) economics — preregistered winners only

`TOP_05` and `TOP_10` are `FILTER_POLICY_INELIGIBLE_LOW_SAMPLE` for both
winners (< 1000 selected in at least one validation fold). `TOP_20` is the
best eligible policy for both families.

| Family | Policy | Fold | Selected | BASE net expectancy | BASE net PF | STRESS_MEDIUM net expectancy |
|---|---|---|---|---|---|---|
| RIDGE_A_0_1 | TOP_20 | WF1 | 6682 | −0.1342 | 0.700 | −0.1827 |
| RIDGE_A_0_1 | TOP_20 | WF2 | 8438 | −0.1336 | 0.715 | −0.1673 |
| XGBR_D3_LR005 | TOP_20 | WF1 | 4580 | −0.1540 | 0.671 | −0.1972 |
| XGBR_D3_LR005 | TOP_20 | WF2 | 8169 | −0.1300 | 0.729 | −0.1655 |

Both winners' `TOP_20` filter improves net expectancy over the full
unfiltered validation universe (Comparator A: WF1 ≈ `-0.362`, WF2 ≈
`-0.253`) — the ranking signal is real — but stays net-negative after
costs in both folds, with net profit factor < 1 in both.

## Model-family selection

**Preferred: `RIDGE_REGRESSION` / `RIDGE_A_0_1` / `TOP_20`.** Ridge and
XGBoost are close on the frozen ranking (higher worst-fold BASE net
expectancy → higher mean STRESS_MEDIUM expectancy → higher mean BASE PF →
higher mean Spearman → tie prefers Ridge); Ridge's worst-fold BASE net
expectancy (`-0.1342`) edges XGBoost's (`-0.1540`) despite XGBoost's
stronger Spearman, because the ranking rule prioritizes worst-fold economic
outcome first. Full ranking: `research/ml_economic_target/results/MODEL_FAMILY_SELECTION.json`.

**Comparator B (descriptive only, not used to alter the Phase 12R grid):**
Phase 12A's accepted preferred classifier —
`LOGISTIC_REGRESSION` / `LR_C_10` / threshold `0.20` — reached BASE net
expectancy ≈ `-0.241` (WF1) / `-0.131` (WF2), a comparable-magnitude,
still-negative result under the binary-label objective.

## Development gate

`A✓ E✓ F✓, B✗ C✗ D✗` → **`NOT_SUPPORTED_FOR_INTERNAL_TEST`**. Criterion A
(≥1000 selected in both folds): pass. Criterion E (Spearman > 0 in both
folds): pass — the model has real, positive rank correlation with realized
net R. Criteria B/C/D (positive BASE net expectancy, BASE net PF > 1,
positive STRESS_MEDIUM net expectancy, all in both folds): fail — the
retained subset's BASE net expectancy and profit factor stay negative/below
1 in both WF1 and WF2. Criterion F (no leakage-critical FAIL): pass — see
the leakage audit (28 PASS, 1 `NOT_APPLICABLE`, 0 FAIL, 0 critical FAIL).

## Reproducibility and leakage audit

A real, independent second end-to-end development run reproduced identical
`BEST_RIDGE_CONFIG`/`BEST_XGBR_CONFIG`, identical `TOP_20` policy selection
for both winners, an identical preferred family/config/policy, identical
selected validation row ids, identical TRAIN-derived cutoffs, and
regression metrics equal within `1e-9` (`all_ok=True`). The 29-item leakage
audit result is:

- 28 PASS
- 1 `NOT_APPLICABLE` (probability calibration does not apply to regression)
- 0 FAIL
- 0 critical FAIL

— including an empty `git diff` against the starting reviewed HEAD
(`98da38317bac1147b4c8da206c2a024b9001b52f`) for `app/`, `alembic/`, and all
four prior accepted evidence directories (including Phase 12A's own
`research/ml_model/results/`).

## 2025 / 2026 access

**2025 MODEL PERFORMANCE = UNCONSUMED.** No 2025 target statistics, model
predictions, regression/classification metrics, economic metrics,
threshold/filter-policy selection, or model selection were computed or
used. No `INTERNAL_REFIT` or `INTERNAL_TEST` fold spec was ever loaded;
every row reaching the target, model, or evaluation layer is guarded by
`reject_non_development_timestamp` (`< 2025-01-01T00:00:00Z`); the
target-distribution and alignment-diagnosis reports are built only from
`WF2_TRAIN ∪ WF2_VALIDATION` (`[2022-01-01, 2025-01-01)`), never from any
2025 row. The frozen Phase 11 dataset file may be, and is, parsed for
integrity / fold filtering (the loader reads the full file and applies
purged walk-forward fold membership before any 2025 row would ever reach
this package's target/model/evaluation layer) — that parsing is not a
model-performance access and is explicitly permitted.

**2026 EXTERNAL HOLDOUT = UNTOUCHED.** Phase 11's own
`reject_holdout_timestamp` guard remains active inside the shared loader.

## Conclusion and stop rule

Per §24 of the Phase 12R prompt, a `NOT_SUPPORTED_FOR_INTERNAL_TEST`
disposition is a stop rule, applied here exactly as it was for Phase 12A:
the 2025 `INTERNAL_TEST` is **not** inspected, Phase 12B is **not** begun,
and no additional target/model/grid is added "to see what happens". Two
independently-motivated objectives (binary TP1-success, and now realized
BASE net R) both produced real but insufficient ranking signal and stayed
net-negative after costs on the same 2022–2024 development data — a
consistent, cross-checked negative result.

**Status: DONE / ACCEPTED.** Externally reviewed and accepted as a valid
`NOT_SUPPORTED_FOR_INTERNAL_TEST` result. Phase 12B remains **LOCKED / DO
NOT RUN**.

**Next research direction (not yet defined or implemented): R2 — Candidate
Universe Redesign**, **NEXT / LOCKED pending external kickoff**, not
ACTIVE — move beyond meta-labeling/filtering of `trend-baseline-v0.1`
candidates and design an independent full-market prediction candidate
universe. Label, horizon, model family, direction encoding, class
construction, sampling, target, and dataset-version choices are not decided
here and belong to a separate, externally reviewed R2 prompt.

Full evidence: `services/engine/research/ml_economic_target/results/`.
