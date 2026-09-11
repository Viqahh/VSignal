# Current Phase

**Phase 11 — ML Dataset Pipeline: DONE / ACCEPTED** (research data pipeline,
no model trained). **Phase 12 is LOCKED / NEXT** — not yet started.

Primary prompts:

- `prompts/PHASE_8_CLAUDE_PROMPT.md`
- `prompts/PHASE_8_PROTOCOL_V0_2_UNBLOCK.md`
- `prompts/R1_BASELINE_DIAGNOSIS_PROMPT.md`
- `prompts/PHASE_11_CLAUDE_PROMPT.md`
- `prompts/PHASE_11_ACCEPTANCE_CLEANUP.md`

Protocol / evidence: `services/engine/research/ml_dataset/` and
`docs/ML_DATASET_SPEC.md`.

## Status

- Phase 0–8 — **DONE** (accepted). `baseline-eval-v0.2` externally reviewed
  and accepted as a valid **`NOT_SUPPORTED`** result.
- Research Interlude R1 — **DONE** (accepted). External review decision:
  **`ABANDON_RULE_BASELINE_REDESIGN_AND_PROCEED_TO_ML_RESEARCH`**.
- Phase 9 (LLM Explanation) — **DEFERRED**, not implemented.
- Phase 10 (Chart Vision) — **DEFERRED**, not implemented.
- Phase 11 — **DONE / ACCEPTED** — externally reviewed; a small
  acceptance-cleanup pass (test-count documentation, explicit model-input
  contract, an explicit loader helper) followed, with no dataset rebuild and
  no evidence change.
- Phase 12 — **LOCKED / NEXT** — not started.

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

## Frozen contracts

`git diff a8d8a240ca6a5fc205aeaf86a3dd2b182a081e68 -- services/engine/app
services/engine/alembic services/engine/research/phase8/results
services/engine/research/baseline_diagnosis/results
services/engine/research/ml_dataset/results` is **empty**. No new migration,
no new dependency, no HTTP endpoint.
