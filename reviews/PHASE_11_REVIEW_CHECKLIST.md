# Phase 11 Review Checklist — ML Dataset Pipeline

Prompt: `prompts/PHASE_11_CLAUDE_PROMPT.md`
Evidence: `services/engine/research/ml_dataset/results/`

## Phase state
- [ ] Phase 0-8 DONE, R1 DONE (external review accepted
      `ABANDON_RULE_BASELINE_REDESIGN_AND_PROCEED_TO_ML_RESEARCH`).
- [ ] Phase 9 and Phase 10 recorded DEFERRED, not DONE.
- [ ] Phase 11 = REVIEW_PENDING at completion; Phase 12 = LOCKED.

## Frozen contracts / evidence preserved
- [ ] `git diff 0fb40e4 -- services/engine/app services/engine/alembic
      services/engine/research/phase8/results
      services/engine/research/baseline_diagnosis/results` is empty.
- [ ] `features-v0.1` / `trend-baseline-v0.1` / `risk-v0.1` / `backtest-v0.1` /
      `baseline-eval-v0.2` / `baseline-diagnosis-v0.1` / `mirror-direction-v0.1`
      unmodified.
- [ ] No migration `0003`; `0001`/`0002` unchanged.

## Candidate universe
- [ ] Exactly the accepted `trend-baseline-v0.1` + `risk-v0.1` candidate
      universe on the Phase 8 v0.2 discovery data — no Phase 4 `NO_TRADE`, no
      invented hypothetical plans.
- [ ] `candidate_row_count == 186158`.

## Label contract
- [ ] `LABEL_VERSION = "tp1-barrier-success-v0.1"`.
- [ ] TP1 `WIN -> 1`; `LOSS`/`EXPIRED -> 0`; `INSUFFICIENT_DATA ->` unlabeled
      (`label_available=False`), never a synthetic label.
- [ ] `labeled_row_count == 186075`, `unlabeled_insufficient_count == 83`.
- [ ] Every TP1/TP2/TP3 outcome is taken verbatim from the accepted
      `BacktestTrade` — no second barrier resolver.

## Causality boundary
- [ ] `MODEL_FEATURE_COLUMNS_V0_1` is exactly the frozen 26-column list; no
      absolute price-level field (`ema20`/`ema50`/`ema100`/`atr14`/
      `structure_high20`/`structure_low20`) is present.
- [ ] `symbol`/`timeframe`/`side` live only under `identity`, not one-hot
      encoded in Phase 11.
- [ ] No next-bar/entry/stop/target/risk-distance/expires_at/outcome/R/label
      field ever appears inside `row.features`.
- [ ] Every row's replayed `SignalDecision`/`RiskDecision` identity
      (raw_score/technical_score/signal_strength/stop/risk_distance/
      reference_entry/expires_at) exactly matches the accepted `BacktestTrade`.

## Row shape / identity
- [ ] Canonical row = `identity` / `features` / `label` / `audit`, kept
      explicitly separate; the loader never flattens the row.
- [ ] `row_id = vsignal-ml-row-v1:<64 hex>`, deterministic (no UUID/randomness),
      unique across all 186158 rows.

## Dataset serialization / manifest
- [ ] Canonical JSONL: sorted keys, stable row order
      (`analysis_open_time, symbol, timeframe, side`), content hash over
      uncompressed bytes; gzip metadata never affects the hash.
- [ ] `dataset_version = vsignal-ml-dataset-v1:<64 hex>`.
- [ ] `ML_DATASET_MANIFEST.json` includes every field listed in §19 of the
      prompt, incl. the eight Phase 7 per-symbol/segment dataset versions.
- [ ] Raw rows (`rows.jsonl.gz`) are gitignored; only manifests/reports
      committed.

## Chronological splits
- [ ] `ML_SPLIT_VERSION = "ml-chronological-split-v0.1"`.
- [ ] WF1 train `[2022-01-01,2023-01-01)` / validation `[2023-01-01,2024-01-01)`;
      WF2 train `[2022-01-01,2024-01-01)` / validation `[2024-01-01,2025-01-01)`.
- [ ] Internal final: refit `[2022-01-01,2025-01-01)` / test
      `[2025-01-01,2026-01-01)` — explicitly **not** the external holdout.
- [ ] Purging uses `expires_at` (maximum theoretical horizon), never actual
      `occurred_at`; purged rows remain in the master dataset, never deleted.
- [ ] `SPLIT_MANIFEST.json` carries eligible/purged counts and class/symbol/
      timeframe/side breakdowns per fold.

## No preprocessing
- [ ] No standardize/normalize/one-hot/impute/feature-selection/rebalance/
      SMOTE/under/oversample code anywhere in `research/ml_dataset/`.

## Leakage audit
- [ ] `LEAKAGE_AUDIT.md` reports all 17 items with PASS/FAIL + evidence.
- [ ] `has_fail=False`, `critical_fail=False` for the real build.

## 2026 holdout
- [ ] Runtime guard (`reject_holdout_timestamp`) refuses any timestamp
      on/after `2026-01-01T00:00:00Z`; tests cover it.
- [ ] `DATASET_BUILD_REPORT.md` states "2026 holdout accessed: NO" explicitly.

## Determinism
- [ ] A real second build from the same verified snapshots reproduces
      identical row count/ids/order/bytes/`dataset_version`.
- [ ] Symbol processing order does not change the dataset.

## Reconciliation
- [ ] `candidate_row_count`, `labeled_row_count`, `unlabeled_insufficient_count`,
      win/loss+expired counts, and symbol/timeframe/side totals exact-match
      the committed Phase 8 v0.2 evidence; R1's own reconciliation confirmed
      all-OK.

## Phase 12 preregistration
- [ ] `docs/ML_MODEL_DEVELOPMENT_PROTOCOL.md` declares (not executes): first
      model Logistic Regression, second XGBoost; primary target
      `label_tp1_success`; ROC AUC / PR AUC / log loss / Brier score; economic
      evaluation as a filter over Phase 7 economics; model-selection
      discipline (dev folds only, 2025 internal test read once after
      freezing, 2026 untouched, no "confidence" wording before Phase 13).

## Tests / dependencies
- [ ] `ruff check .` clean; full `pytest -q` green incl. `tests/ml_dataset/`.
- [ ] No new dependency (no pandas/NumPy/Polars/DuckDB/Spark).

## Git / CI
- [ ] New commit (not an amend of any R1/Phase 8 commit); pushed to
      `origin/main`; CI green.
- [ ] Phase 12 not begun; Logistic Regression/XGBoost not trained.
