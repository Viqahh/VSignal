# ML Model Development Results — Phase 12A (`ml-model-development-v0.1`)

Walk-forward (WF1/WF2) model selection and freeze over the accepted Phase 11
dataset (`vsignal-ml-dataset-v1:2a0225b068e5d5da1e33ecbfe5dea749a409e21bbe026980cd7a7ff7bdfd5d78`,
unchanged). Trains on WF1/WF2 development folds only; the 2025
`INTERNAL_TEST` and the 2026 external holdout were **not accessed**.

## Dependency versions (this run)

Python `3.12.6`, NumPy `2.5.3`, scikit-learn `1.9.1`, XGBoost `3.4.1`.

## Logistic Regression development

| Config | WF1 PR AUC | WF2 PR AUC | mean PR AUC | mean log loss | mean Brier |
|---|---|---|---|---|---|
| LR_C_0_1 | 0.1639 | 0.1813 | 0.1726 | 0.3606 | 0.1043 |
| LR_C_1 | 0.1642 | 0.1812 | 0.1727 | 0.3606 | 0.1043 |
| **LR_C_10** | 0.1642 | 0.1812 | **0.1727** | 0.3606 | 0.1043 |

**BEST_LR_CONFIG = `LR_C_10`** (highest mean PR AUC; near-tied with `LR_C_1`,
broken by the frozen tie-break).

## XGBoost development

| Config | WF1 PR AUC | WF2 PR AUC | mean PR AUC | mean log loss | mean Brier |
|---|---|---|---|---|---|
| **XGB_D3_LR005** | 0.1599 | 0.1914 | **0.1757** | 0.3582 | 0.1040 |
| XGB_D3_LR010 | 0.1574 | 0.1897 | 0.1735 | 0.3604 | 0.1047 |
| XGB_D5_LR005 | 0.1567 | 0.1867 | 0.1717 | 0.3610 | 0.1048 |
| XGB_D5_LR010 | 0.1535 | 0.1796 | 0.1665 | 0.3672 | 0.1063 |

**BEST_XGB_CONFIG = `XGB_D3_LR005`**.

## Naive comparator

Validation prevalence ≈ 0.121 (WF1) / 0.119 (WF2); both model families'
PR AUC (~0.16–0.19) clear the naive constant-probability comparator (≈ the
prevalence itself) in both folds.

## Threshold economics (both winners tie on the selected threshold)

`BEST_LR_THRESHOLD = BEST_XGB_THRESHOLD = 0.20` — thresholds 0.25/0.30 are
`THRESHOLD_INELIGIBLE_LOW_SAMPLE` (select < 1000 in WF1 validation). At 0.20
(LR_C_10):

| Fold | Selected | Retention | BASE net exp | BASE PF | STRESS_MEDIUM net exp |
|---|---|---|---|---|---|
| WF1 | 2149 / 47318 | 4.5% | −0.241 | 0.654 | −0.337 |
| WF2 | 1533 / 45566 | 3.4% | −0.131 | 0.800 | −0.176 |

Full threshold grid (all 8 values, both families): `THRESHOLD_RESULTS.json`.

## Baseline comparator (full frozen candidate set, same fold, same cost)

| Fold | Total candidates | BASE net exp | BASE PF |
|---|---|---|---|
| WF1 | 47318 | −0.362 | 0.430 |
| WF2 | 45566 | −0.253 | 0.553 |

The LR_C_10 @ 0.20 filter **improves** net expectancy and profit factor over
the unfiltered deterministic baseline in both development folds (e.g. WF1
−0.241 vs −0.362) — but never turns it positive.

## Concentration

No `>70%` symbol/side or `>85%` timeframe concentration warning in either
fold at the preferred threshold.

## Preferred model

**`LOGISTIC_REGRESSION` / `LR_C_10` / threshold `0.20`** — ranked by the
frozen rule (higher worst-fold BASE net expectancy, then mean STRESS_MEDIUM,
then mean BASE PF, then mean PR AUC; `LOGISTIC_REGRESSION` beat `XGBOOST` on
worst-fold BASE net expectancy: −0.241 vs XGBoost's own worse figure).

## Development gate

| Criterion | WF1 | WF2 | Result |
|---|---|---|---|
| A: selected ≥ 1000 both folds | 2149 | 1533 | **PASS** |
| B: BASE net expectancy > 0 both folds | −0.241 | −0.131 | **FAIL** |
| C: BASE net profit factor > 1 both folds | 0.654 | 0.800 | **FAIL** |
| D: STRESS_MEDIUM net expectancy > 0 both folds | −0.337 | −0.176 | **FAIL** |
| E: PR AUC > prevalence both folds | 0.164>0.121 | 0.181>0.119 | **PASS** |
| F: no leakage-critical FAIL | — | — | **PASS** |

**Development disposition: `NOT_SUPPORTED_FOR_INTERNAL_TEST`.**

This is a valid, legitimate research outcome. A simple Logistic Regression
filter discriminates somewhat better than chance (PR AUC clears prevalence)
and meaningfully reduces the baseline's net-expectancy deficit, but does not
turn the frozen baseline's economics positive within the frozen, preregistered
search space. Per the Phase 11 preregistration, Phase 12A stops here: the
2025 `INTERNAL_TEST` is **not** read "to see what happens", preserving it for
a future, separately reviewed decision (stop this protocol, revise it under a
new version, or run another preregistered step).

## Leakage audit

All 23 items **PASS** (`has_fail=False`, `critical_fail=False`). Full detail:
`research/ml_model/results/LEAKAGE_AUDIT.md`.

## Reproducibility

A real second end-to-end development run (same seed, same snapshots)
reproduced identical `BEST_LR_CONFIG`/`BEST_XGB_CONFIG`, identical preferred
family/config/threshold, identical selected row ids in both folds, and
classification metrics equal within `1e-9` — confirmed (`all_ok=True`).

## Evidence

`services/engine/research/ml_model/results/`: `DEVELOPMENT_PROTOCOL.json`,
`CLASSIFICATION_RESULTS.json`, `HYPERPARAMETER_SELECTION.json`,
`THRESHOLD_RESULTS.json`, `MODEL_FAMILY_SELECTION.json`,
`PREFERRED_MODEL_SPEC.json`, `LEAKAGE_AUDIT.md`, `DEVELOPMENT_REPORT.md`. Raw
development predictions are gitignored (`research/ml_model/data/`).
