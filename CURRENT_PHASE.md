# Current Phase

**Phase 12R — Cost-Aware Economic Target: DONE / ACCEPTED** (walk-forward
regression development on WF1/WF2 only, target = realized TP1 BASE net R;
2025 model performance UNCONSUMED, 2026 external holdout UNTOUCHED; no
production inference). Phase 12A and Phase 12R are both externally reviewed
and **accepted** as valid negative results
(`NOT_SUPPORTED_FOR_INTERNAL_TEST`). **Phase 12B is LOCKED / DO NOT RUN.**
**Next research direction: R2 — Candidate Universe Redesign — is NEXT /
LOCKED pending external kickoff** (not yet defined or implemented).

Primary prompts:

- `prompts/PHASE_8_CLAUDE_PROMPT.md`
- `prompts/PHASE_8_PROTOCOL_V0_2_UNBLOCK.md`
- `prompts/R1_BASELINE_DIAGNOSIS_PROMPT.md`
- `prompts/PHASE_11_CLAUDE_PROMPT.md`
- `prompts/PHASE_11_ACCEPTANCE_CLEANUP.md`
- `prompts/PHASE_12A_CLAUDE_PROMPT.md`
- `prompts/PHASE_12R_CLAUDE_PROMPT.md`
- `prompts/PHASE_12R_ACCEPTANCE_CLEANUP.md`

Protocol / evidence: `services/engine/research/ml_model/` +
`docs/ML_MODEL_DEVELOPMENT_RESULTS.md` (Phase 12A, accepted); the newer
`services/engine/research/ml_economic_target/` + `docs/ML_ECONOMIC_TARGET_RESEARCH.md`
(Phase 12R).

## Status

- Phase 0–8 — **DONE** (accepted). `baseline-eval-v0.2` externally reviewed
  and accepted as a valid **`NOT_SUPPORTED`** result.
- Research Interlude R1 — **DONE** (accepted). External review decision:
  **`ABANDON_RULE_BASELINE_REDESIGN_AND_PROCEED_TO_ML_RESEARCH`**.
- Phase 9 (LLM Explanation) — **DEFERRED**, not implemented.
- Phase 10 (Chart Vision) — **DEFERRED**, not implemented.
- Phase 11 — **DONE / ACCEPTED** — externally reviewed, incl. the
  acceptance-cleanup pass (test-count documentation, explicit model-input
  contract, an explicit loader helper), with no dataset rebuild and no
  evidence change.
- Phase 12A — **DONE / ACCEPTED** — externally reviewed and accepted as a
  valid negative result: **`NOT_SUPPORTED_FOR_INTERNAL_TEST`**.
- Phase 12R — **DONE / ACCEPTED** — externally reviewed and accepted as a
  valid negative result: **`NOT_SUPPORTED_FOR_INTERNAL_TEST`**. A
  separately-versioned target/objective redesign (train directly on
  realized TP1 BASE net R instead of the binary TP1-success label), not an
  independent validation of Phase 12A.
- Phase 12B — **LOCKED / DO NOT RUN** — the one-shot 2025 `INTERNAL_TEST`
  has **not** been read.
- R2 — Candidate Universe Redesign — **NEXT / LOCKED pending external
  kickoff**. Direction only (move beyond meta-labeling/filtering of
  `trend-baseline-v0.1` candidates and design an independent full-market
  prediction candidate universe); label/horizon/model-family/direction-
  encoding/class-construction/sampling/target/dataset-version decisions are
  **not** made here and belong to a separate, externally reviewed R2
  prompt. R2 is **not** ACTIVE.
- Phase 13+ — **LOCKED / FUTURE**.
- `2025 MODEL PERFORMANCE` = **UNCONSUMED**. No 2025 target statistics,
  model predictions, regression/classification metrics, economic metrics,
  threshold/filter-policy selection, or model selection have been computed
  or used. The frozen Phase 11 dataset file may be parsed only for
  integrity / fold filtering.
- `2026 EXTERNAL HOLDOUT` = **UNTOUCHED**.

The roadmap order was deliberately changed: the deterministic baseline did
not justify building explanation/vision layers before a quantitative
predictive model exists, so quantitative ML work (Phase 11→12→13) is
prioritized first.

## Phase 8 — `baseline-eval-v0.1` BLOCKED (preserved)

Binance never backfilled the 15-minute klines around the 2023-03-24 exchange-wide
Spot trading interruption, so the M15 series has 5 absent kline opens
(`12:45..13:45Z`) for every official symbol and the exact-count contract
(`736344`) cannot be met. Phase 8 forbids filling / interpolating / substituting.
Preserved verbatim: `services/engine/research/phase8/results/DATASET_ACQUISITION_BLOCKED.md`.

## Phase 8 — `baseline-eval-v0.2` result: NOT_SUPPORTED (accepted)

`186158` accepted signals; BASE-cost net expectancy TP1 ≈ −0.278 R, TP2 ≈
−0.275 R, TP3 ≈ −0.274 R, negative for every symbol/timeframe/side/calendar
year. Overall disposition **`NOT_SUPPORTED`**. The deterministic baseline is
**not deleted** — it is the frozen benchmark predictive ML must beat. Full
evidence: `research/phase8/results/baseline-eval-v0.2/`.

**Post-acceptance correction (D54):** `leakage.py`'s frozen-code audit had a
repo-root path bug that made it report `PASS` unconditionally; fixed
(`c1684de`). Committed evidence/disposition unchanged. See `docs/DECISIONS.md`
D54.

## Research Interlude R1 — Baseline Diagnosis: accepted

`86/86` reconciliation checks OK. Cost drag large relative to R, concentrated
in the smallest risk-distance bins; M15 ≈76% of signals at the smallest
median R and largest cost drag; score monotonicity **MIXED**. Three rule
-redesign candidates each improved discovery net expectancy across all 4
symbols but stayed net-negative, improving 0/4 calendar years — all
`SECONDARY`. External review chose
**`ABANDON_RULE_BASELINE_REDESIGN_AND_PROCEED_TO_ML_RESEARCH`**: quantitative
ML research is prioritized over further rule-threshold tuning. Full evidence:
`research/baseline_diagnosis/results/`.

## Phase 11 — ML Dataset Pipeline (`ml-dataset-v0.1`) — DONE / ACCEPTED

A leakage-resistant meta-labeling dataset: given an accepted
`trend-baseline-v0.1` candidate + `risk-v0.1` plan at closed candle `t`,
predict whether TP1 is reached before SL within the frozen horizon. Reuses
the accepted Phase 3→4→5→7 pipeline and Phase 8's segmented snapshots;
every TP1/TP2/TP3 outcome is taken verbatim from the accepted `BacktestTrade`
— no second barrier resolver. `identity`/`features`/`label`/`audit` kept
explicitly separate. Chronological, purged walk-forward splits
(`ml-chronological-split-v0.1`); no preprocessing/scaler/encoder/rebalancing
in Phase 11. Frozen future holdout (`2026-01-01T00:00:00Z ..
2026-09-01T00:00:00Z`) reserved, never accessed. Changes no production
contract, no Phase 8/R1 evidence.

**Frozen Phase 12 model-input contract** (clarified during acceptance
cleanup, D57): the model input is **both**
- **A.** the 26 numeric/boolean causal columns in `row.features`
  (`MODEL_FEATURE_COLUMNS_V0_1`, no absolute price level), and
- **B.** the 3 categorical context fields in `row.identity` — `symbol`,
  `timeframe`, `side` — known at decision time and a valid model input even
  though they live outside `features`.

No future/audit/label field may enter either component. Categorical
encoding is a Phase 12 concern, fit on **TRAIN data only**; Phase 11 performs
no encoding. `load_labeled_model_rows(...)` (alongside the original
`load_labeled_feature_rows`) returns `(numeric_features, categorical_context,
label, row)` explicitly, so Phase 12 cannot accidentally drop the
categorical fields.

See `docs/ML_DATASET_SPEC.md`, `docs/ML_MODEL_DEVELOPMENT_PROTOCOL.md` (Phase
12 pre-registration, nothing executed), and
`services/engine/research/ml_dataset/results/` for the full methodology and
real-build evidence.

**Real build (42/42 reconciliation checks OK, leakage audit 17/17 PASS,
2026 holdout accessed: NO), unchanged by the acceptance cleanup:** `186158`
candidate rows; `186075` labeled (`83` unavailable — exact match to Phase 8);
positive (TP1 WIN) `22165` / negative `163910` (positive rate ≈ `0.119`, a
meaningfully imbalanced target — not model accuracy). WF1 train/validation
`49652`/`47318` (purged `75`/`38`); WF2 `97045`/`45566` (purged `38`/`58`);
internal refit/test `142649`/`43343` (purged `58`/`25`) — purged rows stay in
the master dataset. Dataset (unchanged):
`vsignal-ml-dataset-v1:2a0225b068e5d5da1e33ecbfe5dea749a409e21bbe026980cd7a7ff7bdfd5d78`.

## Phase 12A — Predictive Model Development (`ml-model-development-v0.1`) — DONE / ACCEPTED

Walk-forward (WF1/WF2) selection over the frozen 26 `MODEL_FEATURE_COLUMNS_V0_1`
+ 3 categorical context fields, reusing `load_labeled_model_rows(...)`
unchanged. Frozen LR grid (3 configs) and XGBoost grid (4 configs); fresh
preprocessing fit per fold (one-hot on frozen canonical categories,
`StandardScaler` TRAIN-only for LR, raw values for XGBoost); frozen
probability-threshold grid (8 values, `MIN_SELECTED_PER_VALIDATION_FOLD =
1000`); economics reuse the accepted Phase 7 `execute()` directly (BASE /
STRESS_MEDIUM, identical to Phase 8). An explicit runtime guard rejects any
row ≥ `2025-01-01T00:00:00Z`, in addition to Phase 11's own 2026 guard.

**Real result:** `BEST_LR_CONFIG = LR_C_10` (mean PR AUC ≈ 0.173);
`BEST_XGB_CONFIG = XGB_D3_LR005` (mean PR AUC ≈ 0.176); both winners' best
threshold = `0.20` (selecting 2149 / 1533 rows in WF1 / WF2 validation — all
thresholds ≥ `0.25` are `THRESHOLD_INELIGIBLE_LOW_SAMPLE`). Preferred:
**`LOGISTIC_REGRESSION` / `LR_C_10` / `0.20`**. The filter improves net
expectancy over the full unfiltered baseline in both folds (WF1 −0.241 vs
baseline −0.362; WF2 −0.131 vs baseline −0.253) but stays net-negative.
Development gate: A✓ E✓ F✓, **B✗ C✗ D✗** →
**`NOT_SUPPORTED_FOR_INTERNAL_TEST`** — a valid negative research outcome.
Leakage audit 23/23 PASS; a real second end-to-end run reproduced identical
selected configs/threshold/row-ids (`all_ok=True`). 2025 model performance
UNCONSUMED (no 2025 target/prediction/metric/economic/selection computed or
used; the frozen dataset file may be parsed only for integrity / fold
filtering); 2026 external holdout UNTOUCHED.

Per the Phase 11 preregistration, Phase 12A stops here — the 2025
`INTERNAL_TEST` is not read "to see what happens". Full evidence:
`research/ml_model/results/`, `docs/ML_MODEL_DEVELOPMENT_RESULTS.md`.

**Externally reviewed and accepted** as a valid negative classifier study.

## Phase 12R — Cost-Aware Economic Target (`ml-economic-target-v0.1`) — DONE / ACCEPTED

A separately-versioned target/objective redesign, not an independent
validation: reuses the same accepted `ml-dataset-v0.1` 2022–2024 development
history and the same frozen 26+3 model input as Phase 12A. New primary
target: realized TP1 **BASE net R** taken verbatim from
`row.audit["tp1_net_r_base"]` (`ECONOMIC_TARGET_VERSION =
"tp1-base-net-r-v0.1"`) — never recomputed, never a second cost formula.
Two preregistered regression families — Ridge (3 configs) and XGBoost
Regression (4 configs, same depth/learning-rate grid as Phase 12A's
classifier) — and four preregistered retention (filter) policies (`TOP_05`
/ `TOP_10` / `TOP_20` / `TOP_30`), with cutoffs fit from TRAIN predictions
only (`numpy.quantile(train_pred, 1-fraction, method="higher")`,
`MIN_SELECTED_PER_VALIDATION_FOLD = 1000`). Exact dependency versions
pinned and verified before the real run (`numpy==2.5.3`,
`scikit-learn==1.9.1`, `xgboost==3.4.1`).

**Real result:** `BEST_RIDGE_CONFIG = RIDGE_A_0_1` (mean MAE ≈ 0.829, mean
Spearman ≈ 0.166); `BEST_XGBR_CONFIG = XGBR_D3_LR005` (mean MAE ≈ 0.812,
mean Spearman ≈ 0.209). Both winners' best eligible retention policy is
`TOP_20` (`TOP_05`/`TOP_10` ineligible: < 1000 selected). Preferred:
**`RIDGE_REGRESSION` / `RIDGE_A_0_1` / `TOP_20`** (Ridge tied/edged XGBR on
the frozen ranking). BASE net expectancy stayed negative in both folds
(WF1 ≈ −0.134 R, WF2 ≈ −0.134 R) despite training directly on the after-cost target — net
profit factor < 1 in both folds. Development gate: A✓ E✓ F✓, **B✗ C✗ D✗** →
**`NOT_SUPPORTED_FOR_INTERNAL_TEST`** — a valid negative research outcome,
matching Phase 12A's conclusion under a different objective (the model has
real, positive rank correlation with realized net R — Spearman ≈ 0.19/0.15
in WF1/WF2 — but that ranking signal is not strong enough to produce a
profitable retained subset after costs). Leakage audit: 28 PASS, 1
`NOT_APPLICABLE` (probability calibration does not apply to regression), 0
FAIL, 0 critical FAIL; a real second end-to-end run reproduced identical
frozen selections (`all_ok=True`). 2025 model performance UNCONSUMED (no
2025 target statistics, model predictions, regression/classification
metrics, economic metrics, threshold/filter-policy selection, or model
selection were computed or used; the frozen Phase 11 dataset file may be
parsed only for integrity / fold filtering); 2026 external holdout
UNTOUCHED.

Per §24 of the Phase 12R prompt, a `NOT_SUPPORTED_FOR_INTERNAL_TEST`
disposition is a stop rule: the 2025 `INTERNAL_TEST` is not inspected, and
no further target/model/grid is added "to see what happens". Full
evidence: `research/ml_economic_target/results/`,
`docs/ML_ECONOMIC_TARGET_RESEARCH.md`.

**Externally reviewed and accepted** as a valid negative result, matching
Phase 12A's conclusion under a different objective. **Next research
direction (not yet defined or implemented): R2 — Candidate Universe
Redesign** — move beyond meta-labeling/filtering of `trend-baseline-v0.1`
candidates and design an independent full-market prediction candidate
universe. R2 is **NEXT / LOCKED pending external kickoff**, not ACTIVE.

## Frozen contracts

`git diff 98da38317bac1147b4c8da206c2a024b9001b52f -- services/engine/app
services/engine/alembic services/engine/research/phase8/results
services/engine/research/baseline_diagnosis/results
services/engine/research/ml_dataset/results
services/engine/research/ml_model/results` is **empty** (verified as part of
Phase 12R's leakage audit item 3/4). No new migration, no new HTTP endpoint,
no production inference code. New file:
`services/engine/research/constraints-ml-v0.1.txt` (exact pinned ML
dependency versions for the Phase 12R real experiment). No unrelated
production dependency changes.
