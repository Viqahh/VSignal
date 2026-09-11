# Phase 12A Review Checklist — Predictive Model Development

Prompt: `prompts/PHASE_12A_CLAUDE_PROMPT.md`
Evidence: `services/engine/research/ml_model/results/`

## Phase state
- [ ] Phase 11 DONE/ACCEPTED unchanged.
- [ ] Phase 12A = REVIEW_PENDING; Phase 12B = LOCKED pending external review.
- [ ] 2025 INTERNAL_TEST = LOCKED/UNCONSUMED; 2026 EXTERNAL HOLDOUT = LOCKED/UNTOUCHED.
- [ ] Phase 9/10 remain DEFERRED.

## Frozen Phase 11 contract preserved
- [ ] Dataset hash unchanged:
      `vsignal-ml-dataset-v1:2a0225b068e5d5da1e33ecbfe5dea749a409e21bbe026980cd7a7ff7bdfd5d78`.
- [ ] `git diff 1978a2f -- services/engine/app services/engine/alembic
      services/engine/research/phase8/results
      services/engine/research/baseline_diagnosis/results
      services/engine/research/ml_dataset/results` is empty.
- [ ] No migration `0003`.

## Development data scope
- [ ] Only WF1_TRAIN/WF1_VALIDATION/WF2_TRAIN/WF2_VALIDATION used; exact
      counts 49652/47318/97045/45566.
- [ ] No `INTERNAL_REFIT`/`INTERNAL_TEST` loader call anywhere in
      `research/ml_model/`.
- [ ] Explicit runtime guard rejects any row >= 2025-01-01T00:00:00Z, on top
      of (never instead of) Phase 11's own 2026 holdout guard.

## Model input
- [ ] Exactly 26 `MODEL_FEATURE_COLUMNS_V0_1` (numeric/boolean) + 3
      categorical context fields (`symbol`/`timeframe`/`side`); no
      dynamically selected columns; no audit/future/label field in `X`.

## Preprocessing
- [ ] Fresh fit per fold; one-hot encoder uses the frozen canonical
      categories with `handle_unknown="error"`; `StandardScaler` (LR only)
      fit on TRAIN, applied to validation; XGBoost uses raw values; no
      imputation/SMOTE/over/undersampling; `class_weight`/`scale_pos_weight`
      not used in v0.1.

## Frozen grids
- [ ] LR: exactly `LR_C_0_1`/`LR_C_1`/`LR_C_10`; fixed
      solver/penalty/max_iter/class_weight/random_state.
- [ ] XGBoost: exactly `XGB_D3_LR005`/`XGB_D3_LR010`/`XGB_D5_LR005`/`XGB_D5_LR010`;
      fixed common settings incl. `n_jobs=1`, `tree_method="hist"`,
      `random_state=1729`; no early stopping.
- [ ] Threshold grid exactly `0.10..0.30` (8 values); `>=` comparison.

## Selection discipline
- [ ] Hyperparameters selected on WF1+WF2 classification metrics only (mean
      PR AUC, tie-break log loss/Brier/lexicographic id) — no economic
      metric, no 2025.
- [ ] Threshold eligibility requires >=1000 selected in both WF1 and WF2
      validation; ineligible thresholds never ranked preferred.
- [ ] Threshold ranking: worst-fold BASE net expectancy, then mean
      STRESS_MEDIUM, then mean BASE PF, then mean retention, then lower
      threshold.
- [ ] Model-family ranking: worst-fold BASE net expectancy, mean
      STRESS_MEDIUM, mean BASE PF, mean PR AUC, tie -> Logistic Regression.
- [ ] Hyperparameters frozen strictly before threshold optimization;
      threshold frozen strictly before family comparison.

## Economics
- [ ] Reuses the accepted Phase 7 `execute()` directly (BASE/STRESS_MEDIUM
      cost scenarios identical to Phase 8); no second cost formula.
- [ ] Full frozen baseline candidate set reported per fold as the comparator
      (filtered subset vs full deterministic candidate set, same fold, same
      cost scenario).
- [ ] Concentration diagnostics (symbol/timeframe/side) reported with the
      frozen >70%/>85%/>70% warning thresholds — warnings surfaced, not
      auto-failing.

## Naive comparator
- [ ] Constant `p = TRAIN positive rate` reported per fold (PR AUC/log
      loss/Brier only); no economic threshold ever applied to it.

## No calibration / no feature-selection redesign
- [ ] No Platt/isotonic/temperature scaling; no field named `confidence`;
      Brier score used only as a raw-probability diagnostic.
- [ ] Feature importances (if reported) are descriptive only — no
      feature dropped/added from importance; no rerun after inspecting them.

## Development gate (§24)
- [ ] A-F each individually evaluated; disposition exactly one of
      `SUPPORTED_FOR_INTERNAL_TEST` / `NOT_SUPPORTED_FOR_INTERNAL_TEST` /
      `BLOCKED`.
- [ ] If `NOT_SUPPORTED_FOR_INTERNAL_TEST`, Phase 12A stops — 2025 is not
      read "to see what happens".

## Leakage audit
- [ ] All 22+ items reported PASS/FAIL with evidence; any critical FAIL ->
      BLOCKED.

## Reproducibility
- [ ] A real second end-to-end run from the same snapshots reproduces:
      identical selected config ids, identical preferred family/threshold,
      identical selected row ids, classification metrics equal within
      tolerance. Any XGBoost nondeterminism despite `n_jobs=1` is reported,
      not silently loosened.

## Dependencies
- [ ] `scikit-learn`, `xgboost` added as the `ml` optional extra only; no
      pandas; CI installs `.[dev,ml]`; exact resolved versions recorded in
      `PREFERRED_MODEL_SPEC.json` / `DEVELOPMENT_PROTOCOL.json`.

## Tests / Git / CI
- [ ] `ruff check .` clean; full `pytest -q` green incl. `tests/ml_model/`
      (synthetic fixtures only, no live Binance, no real development run in
      CI).
- [ ] New commit (not an amend); pushed to `origin/main`; CI green with ML
      extras installed.
- [ ] No production inference code under `app/`; no migration `0003`; Phase
      12B not begun.
