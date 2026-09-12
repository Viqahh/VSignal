# R2B Leakage Audit (`r2-multiclass-model-v0.1`)

has_fail: **False**
critical_fail: **False**

**Protocol-compliance note:** the predicted-side concentration diagnostic (§34 — `by_symbol`/`by_timeframe`/`by_predicted_side`, `>70%` predicted-direction warning threshold) is complete; see `R2B_MODEL_FAMILY_SELECTION.json`'s `concentration` field for the preferred selected subsets' `by_predicted_side` shares and any warnings.

## 1. Accepted R2A dataset hash exact (CRITICAL)
**PASS** — vsignal-r2-dataset-v1:4916fa68a3d1249b29ab9f5838c83b8e4969837950a6503c618b4d74f8d75c3c vs vsignal-r2-dataset-v1:4916fa68a3d1249b29ab9f5838c83b8e4969837950a6503c618b4d74f8d75c3c

## 2. Accepted R2A schema/version exact (CRITICAL)
**PASS** — research.r2_dataset.protocol re-exported unmodified; no R2A version redefined

## 3. Accepted R2A result evidence unchanged (CRITICAL)
**PASS** — `git diff 0226a2225bfb -- services/engine/research/phase8/results services/engine/research/baseline_diagnosis/results services/engine/research/ml_dataset/results services/engine/research/ml_model/results services/engine/research/ml_economic_target/results services/engine/research/r2_dataset/results` is empty

## 4. Prior accepted evidence unchanged (CRITICAL)
**PASS** — `git diff 0226a2225bfb -- services/engine/research/phase8/results services/engine/research/baseline_diagnosis/results services/engine/research/ml_dataset/results services/engine/research/ml_model/results services/engine/research/ml_economic_target/results services/engine/research/r2_dataset/results` is empty

## 5. Production app/Alembic unchanged (CRITICAL)
**PASS** — `git diff 0226a2225bfb -- services/engine/app services/engine/alembic` is empty

## 6. Only WF1/WF2 development folds used (CRITICAL)
**PASS** — data.load_development_fold() only accepts the 4 frozen WF1/WF2 fold-part specs

## 7. No 2025 model/evaluation rows (CRITICAL)
**PASS** — reject_non_development_timestamp() re-checked on every loaded row

## 8. No 2026 access (CRITICAL)
**PASS** — R2A's own reject_holdout_timestamp guard remains active in the shared loader

## 9. X exactly frozen 23 + symbol/timeframe (CRITICAL)
**PASS** — design_matrix_columns() == 2 one-hot categorical fields + 23 frozen numeric/boolean columns

## 10. side absent from X (CRITICAL)
**PASS** — R2DatasetRow carries no side field; MODEL_FEATURE_COLUMNS excludes it

## 11. raw_score absent from X (CRITICAL)
**PASS** — not in MODEL_FEATURE_COLUMNS

## 12. technical_score absent from X (CRITICAL)
**PASS** — not in MODEL_FEATURE_COLUMNS

## 13. signal_strength absent from X (CRITICAL)
**PASS** — not in MODEL_FEATURE_COLUMNS

## 14. R2A audit/future fields absent from X (CRITICAL)
**PASS** — PROHIBITED_MODEL_FEATURE_FIELDS (13 fields) disjoint from MODEL_FEATURE_COLUMNS

## 15. UNAVAILABLE rows excluded from model matrices (CRITICAL)
**PASS** — all 907782 rows have label_available and direction_class in ('BUY', 'SELL', 'NO_TRADE')

## 16. Class mapping/order frozen (CRITICAL)
**PASS** — R2_CLASS_ORDER == ('BUY', 'SELL', 'NO_TRADE')

## 17. No resampling (CRITICAL)
**PASS** — no oversample/undersample/SMOTE code exists in this package

## 18. No class weighting (CRITICAL)
**PASS** — LR_FIXED_PARAMS/XGB_FIXED_PARAMS never set class_weight/scale_pos_weight

## 19. No imputation (CRITICAL)
**PASS** — no imputer code exists in this package

## 20. Preprocessing fit TRAIN-only (CRITICAL)
**PASS** — fit_categorical_encoder/fit_numeric_scaler called on train_rows only

## 21. Validation never influences encoder/scaler (CRITICAL)
**PASS** — build_design_matrix() only ever calls .transform() on validation rows

## 22. No random CV / random split (CRITICAL)
**PASS** — WF1/WF2 are frozen calendar windows inherited from the accepted R2A split; no shuffling, no k-fold CV

## 23. LR grid exact (CRITICAL)
**PASS** — LR_GRID == ['R2_LR_C_0_1', 'R2_LR_C_1', 'R2_LR_C_10']

## 24. XGB grid exact (CRITICAL)
**PASS** — XGB_GRID == ['R2_XGB_D3_LR005', 'R2_XGB_D3_LR010', 'R2_XGB_D5_LR005', 'R2_XGB_D5_LR010']

## 25. Hyperparameter selection uses classification metrics only (CRITICAL)
**PASS** — select_best_config() reads only log_loss/macro_pr_auc/balanced_accuracy

## 26. Action-policy grid exact (CRITICAL)
**PASS** — RETENTION_POLICIES == ['TOP_05', 'TOP_10', 'TOP_20', 'TOP_30']

## 27. Margin cutoff fit from TRAIN predictions only (CRITICAL)
**PASS** — action_policy.train_cutoff() is called only with TRAIN-fold margins

## 28. Validation never fits cutoff (CRITICAL)
**PASS** — validation margins are used only for selection, never passed to numpy.quantile

## 29. Policy selection occurs after hyperparameter freeze (CRITICAL)
**PASS** — develop.py calls select_best_config() before evaluate_policies_for_winner()

## 30. Family selection occurs after policy freeze (CRITICAL)
**PASS** — develop.py calls select_best_policy() per family before select_preferred_family()

## 31. No economic optimization (CRITICAL)
**PASS** — no stop-loss/take-profit/position-sizing/expectancy/profit-factor code exists in this package

## 32. No calibration (CRITICAL)
**PASS** — no Platt/isotonic/temperature-scaling code exists; no field named 'confidence' anywhere in this package

## 33. No feature selection/redesign (CRITICAL)
**PASS** — MODEL_FEATURE_COLUMNS reused verbatim from the accepted R2A schema

## 34. Deterministic rerun (CRITICAL)
**PASS** — a real second independent development run reproduced identical frozen selections

## 35. No model training on 2025 (CRITICAL)
**PASS** — every fold-loading call rejects analysis_open_time >= 2025-01-01

