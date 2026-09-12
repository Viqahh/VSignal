# R2B Review Checklist — Full-Market Predictive Model Development (`r2-multiclass-model-v0.1`)

Starting reviewed HEAD: `0226a2225bfb4e2a313ba83881ecb78b27029d10` (R2A accepted, frozen).

## Scope discipline
- [ ] R2B only — no R2C started, no economic strategy defined/optimized.
- [ ] Uses only the accepted R2A dataset
      (`vsignal-r2-dataset-v1:4916fa68a3d1249b29ab9f5838c83b8e4969837950a6503c618b4d74f8d75c3c`)
      and only the frozen WF1/WF2 development folds (181128/180933/362277/183444).
- [ ] Model input = exactly the accepted 23 `R2_FEATURE_COLUMNS_V0_1` + symbol/timeframe.
      `side`/`raw_score`/`technical_score`/`signal_strength`/all R2A audit-future fields absent.
- [ ] Labels exactly `BUY`/`SELL`/`NO_TRADE`; `UNAVAILABLE` never a training class.
- [ ] Exactly two model families (multinomial Logistic Regression, XGBoost multiclass), only the
      frozen hyperparameter grids.
- [ ] `class_weight = None`; no resampling/SMOTE; empirical class prior preserved.
- [ ] Preprocessing TRAIN-only (encoder + scaler for LR; encoder only, raw values for XGBoost).
- [ ] Exactly the frozen `TOP_05`/`TOP_10`/`TOP_20`/`TOP_30` directional-margin abstention
      policies; cutoffs fit from TRAIN predictions only.
- [ ] No trading P&L optimization; no economic metric (expectancy/profit-factor/stop-loss/
      take-profit/position-sizing) anywhere in this package.
- [ ] No probability calibration; no field named `confidence`.
- [ ] No feature/label change; R2A protocol/schema/label/split versions unmodified.
- [ ] No 2025 model-performance computed or used; no 2026 access.
- [ ] No accepted R2A evidence modified (`services/engine/research/r2_dataset/results/`
      byte-identical before/after).

## Statistical/engineering correctness
- [ ] Accepted R2A dataset identity re-verified from the local raw rows file before any row is
      used; real fold row counts match the accepted split manifest exactly.
- [ ] Canonical categorical orders frozen (symbol: BNBUSDT/BTCUSDT/ETHUSDT/SOLUSDT; timeframe:
      H1/H4/M15); unknown category raises.
- [ ] Hyperparameter selection (lowest mean multiclass log loss, frozen tie-breaks) uses only
      classification metrics, precedes action-policy evaluation.
- [ ] `directional_margin` computed with the frozen formula and BUY/SELL/NO_TRADE tie-break
      order; a row predicted `NO_TRADE` is never action-eligible.
- [ ] Retention cutoff = `numpy.quantile(train_margins, 1-fraction, method="higher")` over
      TRAIN-eligible rows only; validation never influences the cutoff.
- [ ] `directional_hit` is strict: a selected true-`NO_TRADE` row is always a miss.
- [ ] Policy ranking, then family ranking, occur strictly after hyperparameter freeze, in that
      order; development gate (A–F) evaluated only on WF1/WF2 validation.
- [ ] Real development run executed twice; reproducibility verified (identical frozen
      selections, cutoffs, selected row IDs, metrics within tolerance).
- [ ] Exact dependency versions (numpy 2.5.3 / scikit-learn 1.9.1 / xgboost 3.4.1) verified
      before the real run.
- [ ] 35-item leakage audit run against real `git diff` evidence and the real development run's
      own data; no critical FAIL unless the real result requires BLOCKED.
- [ ] Concentration diagnostics reported (warnings only, never alter the frozen policy).

## Reporting
- [ ] `docs/R2_PREDICTIVE_MODEL_DEVELOPMENT.md` created.
- [ ] `CURRENT_PHASE.md`, `README.md`, `docs/ROADMAP.md`, `docs/DECISIONS.md`,
      `docs/TESTING_STRATEGY.md` updated with the real disposition.
- [ ] Final report matches the exact §43 structure and closing sentence for whichever
      disposition (SUPPORTED / NOT_SUPPORTED / BLOCKED) the real run actually produced.
- [ ] R2B marked `REVIEW_PENDING`, not `DONE`, pending external review; R2C remains `LOCKED`.
- [ ] CI green (PostgreSQL + ML extra) on the new commit; no force push; R2A commit not amended.
