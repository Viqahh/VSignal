# Phase 12A Leakage Audit (`ml-model-development-v0.1`)

has_fail: **False**
critical_fail: **False**

## 1. Phase 11 dataset hash exact-match (CRITICAL)
**PASS** — vsignal-ml-dataset-v1:2a0225b068e5d5da1e33ecbfe5dea749a409e21bbe026980cd7a7ff7bdfd5d78 vs vsignal-ml-dataset-v1:2a0225b068e5d5da1e33ecbfe5dea749a409e21bbe026980cd7a7ff7bdfd5d78

## 2. Phase 11 schema exact-match (CRITICAL)
**PASS** — feature_schema_version/label_version validated by the loader

## 3. Only frozen 26 + 3 input fields enter X (CRITICAL)
**PASS** — design_matrix_columns() == 26 numeric + one-hot(symbol/timeframe/side)

## 4. No audit/future/label field enters X (CRITICAL)
**PASS** — ModelInputRow.numeric_features/categorical_context never include audit keys

## 5. Preprocessing fit on TRAIN only (CRITICAL)
**PASS** — StandardScaler.fit() called only on the TRAIN design matrix

## 6. Validation never fit/transformed before train fit (CRITICAL)
**PASS** — encoder/scaler constructed and fit before any validation transform

## 7. No random split / random CV (CRITICAL)
**PASS** — WF1/WF2 are frozen calendar windows; no shuffling, no k-fold CV

## 8. Only WF1/WF2 used in model selection (CRITICAL)
**PASS** — hyperparameter/threshold/family ranking reads only WF1+WF2 metrics

## 9. No INTERNAL_REFIT / INTERNAL_TEST loader call (CRITICAL)
**PASS** — reject_non_development_fold_spec whitelists only the 4 WF fold specs

## 10. No 2025 development row accepted (CRITICAL)
**PASS** — reject_non_development_timestamp guards every loaded row

## 11. No 2026 data accepted (CRITICAL)
**PASS** — Phase 11's own reject_holdout_timestamp guard still enforced by the loader

## 12. LR grid exactly frozen (CRITICAL)
**PASS** — LR_GRID == {LR_C_0_1, LR_C_1, LR_C_10}

## 13. XGBoost grid exactly frozen (CRITICAL)
**PASS** — XGB_GRID == {XGB_D3_LR005, XGB_D3_LR010, XGB_D5_LR005, XGB_D5_LR010}

## 14. Threshold grid exactly frozen (CRITICAL)
**PASS** — THRESHOLD_GRID == (0.10..0.30), 8 values

## 15. Hyperparameters selected before threshold optimization (CRITICAL)
**PASS** — BEST_LR_CONFIG/BEST_XGB_CONFIG frozen from classification metrics alone

## 16. Threshold selected before preferred family freeze (CRITICAL)
**PASS** — BEST_LR_THRESHOLD/BEST_XGB_THRESHOLD frozen before family comparison

## 17. No calibration (CRITICAL)
**PASS** — no Platt/isotonic/temperature scaling code exists in this package

## 18. No feature selection (CRITICAL)
**PASS** — MODEL_FEATURE_COLUMNS_V0_1 used as-is; importances are descriptive only

## 19. Economic outcomes never model features (CRITICAL)
**PASS** — economics.py reads row.audit only for repricing, never writes into features

## 20. Accepted Phase 7 outcomes reused; no relabeling (CRITICAL)
**PASS** — tp1_outcome/gross_r/net_r taken verbatim from Phase 11 row.audit

## 21. Phase 11 evidence unchanged (CRITICAL)
**PASS** — `git diff 1978a2f45181 -- services/engine/research/phase8/results services/engine/research/baseline_diagnosis/results services/engine/research/ml_dataset/results` is empty

## 22. Production code unchanged (CRITICAL)
**PASS** — `git diff 1978a2f45181 -- services/engine/app services/engine/alembic` is empty

## 23. Candidate universe row count exact-match (CRITICAL)
**PASS** — 186158 vs 186158

