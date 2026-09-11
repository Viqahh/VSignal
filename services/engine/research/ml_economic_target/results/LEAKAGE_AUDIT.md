# Phase 12R Leakage Audit (`ml-economic-target-v0.1`)

has_fail: **False**
critical_fail: **False**

## 1. Phase 11 dataset identity unchanged (CRITICAL)
**PASS** — dataset_version vsignal-ml-dataset-v1:2a0225b068e5d5da1e33ecbfe5dea749a409e21bbe026980cd7a7ff7bdfd5d78 vs vsignal-ml-dataset-v1:2a0225b068e5d5da1e33ecbfe5dea749a409e21bbe026980cd7a7ff7bdfd5d78; row_count 186158 vs 186158

## 2. Phase 11 schema unchanged (CRITICAL)
**PASS** — loader/schema reused unmodified from research.ml_dataset/ml_model

## 3. Phase 12A evidence unchanged (CRITICAL)
**PASS** — `git diff 98da38317bac -- services/engine/research/phase8/results services/engine/research/baseline_diagnosis/results services/engine/research/ml_dataset/results services/engine/research/ml_model/results` is empty

## 4. Production code unchanged (CRITICAL)
**PASS** — `git diff 98da38317bac -- services/engine/app services/engine/alembic` is empty

## 5. Model X remains exactly frozen 26 + 3 (CRITICAL)
**PASS** — preprocess.py re-exports research.ml_model.preprocess.design_matrix_columns unmodified

## 6. BASE net R appears only as y/evaluation, never X (CRITICAL)
**PASS** — extract_target() reads row.audit only; build_design_matrix() never touches row.audit

## 7. No risk/audit/future field enters X (CRITICAL)
**PASS** — design matrix built from ModelInputRow.numeric_features/categorical_context only

## 8. Target comes verbatim from tp1_net_r_base (CRITICAL)
**PASS** — extract_target(): Decimal(row.row.audit['tp1_net_r_base']), no arithmetic

## 9. No cost-formula recomputation for target (CRITICAL)
**PASS** — no execute()/reprice_row() call in data.py's target extraction path

## 10. Only WF1/WF2 folds used (CRITICAL)
**PASS** — develop.py's _FOLDS tuple enumerates exactly WF1/WF2 train+validation

## 11. Target/model/performance layer rejects 2025 rows (CRITICAL)
**PASS** — extract_target() and old_label_array() call reject_non_development_timestamp() on every row

## 12. No 2025 target statistics computed (CRITICAL)
**PASS** — target distribution/diagnosis built only from WF2_TRAIN ∪ WF2_VALIDATION (< 2025-01-01)

## 13. No 2025 prediction/economic metrics computed (CRITICAL)
**PASS** — run_development() never calls INTERNAL_REFIT/INTERNAL_TEST fold specs

## 14. 2026 external holdout guard remains active (CRITICAL)
**PASS** — load_labeled_model_rows() still enforces Phase 11's reject_holdout_timestamp

## 15. Ridge grid exactly frozen (CRITICAL)
**PASS** — RIDGE_GRID == ['RIDGE_A_0_1', 'RIDGE_A_1', 'RIDGE_A_10']

## 16. XGBoost Regression grid exactly frozen (CRITICAL)
**PASS** — XGBR_GRID == ['XGBR_D3_LR005', 'XGBR_D3_LR010', 'XGBR_D5_LR005', 'XGBR_D5_LR010']

## 17. Retention-policy grid exactly frozen (CRITICAL)
**PASS** — RETENTION_POLICIES == ['TOP_05', 'TOP_10', 'TOP_20', 'TOP_30']

## 18. Train-only preprocessing (CRITICAL)
**PASS** — fit_categorical_encoder/fit_numeric_scaler called on train_rows only

## 19. Retention cutoff fit on TRAIN predictions only (CRITICAL)
**PASS** — numpy.quantile(train_pred, 1-fraction, method='higher') uses train_pred

## 20. Validation never influences the cutoff (CRITICAL)
**PASS** — val_pred used only for selection, never passed to numpy.quantile

## 21. Hyperparameter selection precedes filter-policy selection (CRITICAL)
**PASS** — select_hyperparameters() runs before evaluate_policies_for_winner()

## 22. Filter-policy selection precedes family selection (CRITICAL)
**PASS** — select_best_policy() per family runs before select_preferred_family()

## 23. No target transformation (CRITICAL)
**PASS** — targets_float64() applies only a Decimal->float64 cast, no scaling/clipping

## 24. No feature selection (CRITICAL)
**PASS** — MODEL_FEATURE_COLUMNS_V0_1 used as-is via the unmodified design matrix

## 25. No calibration (CRITICAL)
**NOT_APPLICABLE** — regression targets have no probability calibration step

## 26. No relabeling of accepted Phase 7 outcomes (CRITICAL)
**PASS** — tp1_outcome/tp1_net_r_base taken verbatim from Phase 11 row.audit

## 27. No INTERNAL_TEST loader call (CRITICAL)
**PASS** — reject_non_development_fold_spec whitelists only the 4 WF fold specs

## 28. Exact dependency versions verified before the real run (CRITICAL)
**PASS** — verify_dependency_versions() checked numpy/scikit-learn/xgboost

## 29. Reproducibility pass (CRITICAL)
**PASS** — two independent real development runs produced identical frozen selections

