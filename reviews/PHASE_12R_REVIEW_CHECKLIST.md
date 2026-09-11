# Phase 12R Review Checklist — Cost-Aware Economic Target (`ml-economic-target-v0.1`)

Starting reviewed HEAD: `98da38317bac1147b4c8da206c2a024b9001b52f` (Phase 12A, accepted,
`NOT_SUPPORTED_FOR_INTERNAL_TEST`).

## Scope discipline
- [ ] Exactly one new primary target: realized TP1 BASE net R (`ECONOMIC_TARGET_VERSION =
      "tp1-base-net-r-v0.1"`), taken verbatim from `row.audit["tp1_net_r_base"]`.
- [ ] Exactly two preregistered model families: Ridge Regression, XGBoost Regression.
- [ ] Exactly four preregistered retention policies: TOP_05/TOP_10/TOP_20/TOP_30.
- [ ] Model input X unchanged: exactly the frozen 26 `MODEL_FEATURE_COLUMNS_V0_1` +
      symbol/timeframe/side. No new indicator, no economic/audit/future field in X.
- [ ] Phase 12A evidence (`research/ml_model/results/`) unmodified.
- [ ] Production `app/`, `alembic/`, and all four prior accepted evidence dirs unmodified.
- [ ] `ml-dataset-v0.1` reused unchanged (`vsignal-ml-dataset-v1:2a0225...`); no refit of folds.
- [ ] WF1/WF2 development data only; no `INTERNAL_REFIT`/`INTERNAL_TEST`; no 2025
      model-performance result computed or reported; 2026 external holdout untouched.
- [ ] Phase 12B not begun.
- [ ] Target never switched after seeing results — one target, frozen before execution.

## Statistical/engineering correctness
- [ ] Retention cutoff = `numpy.quantile(train_predictions, 1-fraction, method="higher")`,
      fit on TRAIN predictions only; validation selection uses `predicted >= cutoff`.
- [ ] `MIN_SELECTED_PER_VALIDATION_FOLD = 1000` enforced in both WF1 and WF2 for eligibility.
- [ ] Preprocessing fit on TRAIN only per fold (fresh encoder/scaler); validation never
      influences fit.
- [ ] Hyperparameter selection (lowest mean MAE) precedes filter-policy selection, which
      precedes family selection — in that order, on development metrics only.
- [ ] Regression metrics (MAE/RMSE/R²/Spearman/Pearson) reported per config/fold; negative
      R² never hidden; naive mean comparator reported.
- [ ] Economics (BASE + STRESS_MEDIUM) reuse `research.ml_model.economics` unmodified — no
      second cost formula, no relabeling of Phase 7 outcomes.
- [ ] Development gate (A-F) evaluated only on WF1/WF2 validation; disposition matches
      criteria exactly.
- [ ] Real development run executed twice; reproducibility verified (identical frozen
      selections, row ids, cutoffs, metrics within tolerance).
- [ ] Exact dependency versions (numpy 2.5.3 / scikit-learn 1.9.1 / xgboost 3.4.1) verified
      before the real run; constraints file present.
- [ ] 29-item leakage audit run against real `git diff` evidence; no critical FAIL unless the
      real result requires BLOCKED.

## Reporting
- [ ] `docs/ML_ECONOMIC_TARGET_RESEARCH.md` created documenting Phase 12A vs 12R relationship.
- [ ] `CURRENT_PHASE.md`, `README.md`, `docs/ROADMAP.md`, `docs/DECISIONS.md`,
      `docs/TESTING_STRATEGY.md` updated with the real disposition.
- [ ] Final report matches the exact §41/§36 structure and closing sentence for whichever
      disposition (SUPPORTED / NOT_SUPPORTED / BLOCKED) the real run actually produced.
- [ ] CI green (PostgreSQL + ML extra) on the new commit; no force push; Phase 12A commit
      not amended.
