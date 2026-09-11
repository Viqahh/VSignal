# ML Dataset Spec — `ml-dataset-v0.1` (Phase 11)

Phase 11 produces a leakage-resistant **meta-labeling** dataset: given a
deterministic `trend-baseline-v0.1` BUY/SELL candidate at closed candle `t`
(with its accepted `risk-v0.1` trade plan), predict whether its TP1 barrier
will be reached before SL within the frozen `risk-v0.1` horizon. This is
narrower than a full-market BUY/SELL generator and must not be described as
an independent market-direction predictor yet.

No model is trained in Phase 11. This is a research data pipeline.

## Candidate universe

Exactly the accepted Phase 8 v0.2 discovery universe: `trend-baseline-v0.1`
directional signal + accepted `risk-v0.1` trade plan, on the accepted Phase 8
snapshots (`phase8-dataset-v2:d219ee...`). No Phase 4 `NO_TRADE` rows; no
hypothetical plans the baseline never accepted. `candidate_row_count =
186158`.

## Label contract — `tp1-barrier-success-v0.1`

```text
label_tp1_success = 1   iff accepted Phase 7 TP1 outcome == WIN
label_tp1_success = 0   iff accepted Phase 7 TP1 outcome in {LOSS, EXPIRED}
label_tp1_success = null, label_available = false
                         iff accepted Phase 7 TP1 outcome == INSUFFICIENT_DATA
```

An `INSUFFICIENT_DATA` row stays in the candidate-audit dataset but is
excluded from every ML train/validation/test matrix. Every outcome is taken
**verbatim** from the accepted `BacktestTrade` — Phase 11 never recomputes a
barrier or re-labels from an ad hoc future scan. `TP2`/`TP3` outcomes are
audit metadata only, never an alternate training target without a new
label/dataset version and external review.

## Prediction timestamp and causality boundary

The model may use only information known at or before the close of analysis
candle `t`: Phase 3 causal features for row `t`, the Phase 4 deterministic
score/side/signal-strength derived from row `t`, and symbol/timeframe
context. Never: next-bar open, reference entry, stop, TP prices, risk
distance, `expires_at`, any future candle, outcome, `occurred_at`, gross/net
R, or any Phase 8/R1 diagnostic derived from future outcomes.

## Frozen model feature schema — `ml-features-v0.1`

`MODEL_FEATURE_COLUMNS_V0_1` (exactly these 26, causal/relative only — no
absolute price level), stored in `row.features`:

```text
close_vs_ema20, close_vs_ema50, close_vs_ema100, ema20_slope, ema50_slope,
rsi14, atr14_pct, bb_position20, bb_width20, return_volatility20, adx14,
plus_di14, minus_di14, distance_to_structure_high20,
distance_to_structure_low20, breakout_high20, breakdown_low20,
volume_change_1, volume_zscore20, return_1, return_3, return_12,
return_24h_equivalent, raw_score, technical_score, signal_strength
```

**Categorical context** — `symbol`, `timeframe`, `side` — is known at
decision time and lives in `row.identity`, not `row.features`. It is not
one-hot-encoded in Phase 11 (Phase 12 preprocessing fits encoders on
training data only).

## Phase 12 model-input contract

The frozen model input for Phase 12 consists of **both** components, never
just one:

```text
A. 26 numeric/boolean causal feature fields from MODEL_FEATURE_COLUMNS_V0_1
   (row.features)
+
B. 3 categorical causal context fields: symbol, timeframe, side
   (row.identity)
```

- Only the 26 fields in (A) live in `row.features`.
- The 3 fields in (B) live in `row.identity` — they are **not** to be
  discarded merely because they live outside `features`; both (A) and (B)
  are valid, causal model inputs known at prediction time.
- No future/audit/label field may enter either component.
- Categorical encoders (B) are fit on **TRAIN data only**, in Phase 12 —
  Phase 11 itself performs no encoding of any kind.
- `research.ml_dataset.loader.load_labeled_model_rows(...)` returns
  `(numeric_features, categorical_context, label, row)` explicitly, so a
  Phase 12 consumer cannot accidentally select only `row.features` and
  silently drop `symbol`/`timeframe`/`side`.

## Row shape

Every row keeps `identity` / `features` / `label` / `audit` explicitly
separate, so a loader cannot accidentally flatten future/audit fields into
the model input. Only `row.features` (A) and `row.identity`'s
`symbol`/`timeframe`/`side` (B) may become `X`; only `row.label_tp1_success`
may become the initial `y`. `row_id = vsignal-ml-row-v1:<sha256 of
symbol/timeframe/side/analysis_open_time/feature_version/strategy_version/
risk_version>`.

## Chronological, purged splits — `ml-chronological-split-v0.1`

The 2022-2025 dataset is already human-observed discovery data — the internal
2025 slice is not a pristine external holdout.

```text
WF1  train [2022-01-01,2023-01-01)  validation [2023-01-01,2024-01-01)
WF2  train [2022-01-01,2024-01-01)  validation [2024-01-01,2025-01-01)
INTERNAL_FINAL  refit [2022-01-01,2025-01-01)  test [2025-01-01,2026-01-01)
```

A row is eligible inside a window only if `window_start <= analysis_open_time
< window_end AND label_available AND expires_at < window_end` — the maximum
theoretical label horizon, not the actual early `occurred_at`, so purging is
conservative. Purged rows stay in the master candidate dataset.

External untouched holdout: `2026-01-01T00:00:00Z .. 2026-09-01T00:00:00Z` —
not part of any Phase 11 artifact; never acquired, read, inspected, hashed,
summarized, or labeled.

## No preprocessing in Phase 11

No standardization, normalization, one-hot encoding, imputation, feature
selection, or class rebalancing. Any learned transformation is fit on
training data only — that belongs to Phase 12.

## Headline result (real 2022-2025 build)

`186158` candidate rows; `186075` labeled, `83` unavailable (exact match to
Phase 8). Positive (TP1 WIN) `22165` / negative `163910` — positive rate ≈
`0.119`, a meaningfully imbalanced target, not model accuracy. WF1 train
`49652` / validation `47318` (purged `75`/`38`); WF2 train `97045` /
validation `45566` (purged `38`/`58`); internal refit `142649` / test
`43343` (purged `58`/`25`) — purged rows stay in the master dataset, never
deleted. `42/42` reconciliation checks OK; leakage audit `17/17` PASS; a
real second build from the same verified snapshots reproduced an identical
row count/order/hash/`dataset_version`; 2026 holdout accessed: **NO**.

Dataset: `vsignal-ml-dataset-v1:2a0225b068e5d5da1e33ecbfe5dea749a409e21bbe026980cd7a7ff7bdfd5d78`.

## Evidence

`services/engine/research/ml_dataset/results/`: `ML_DATASET_SCHEMA.json`,
`ML_DATASET_MANIFEST.json`, `SPLIT_MANIFEST.json`, `LABEL_DISTRIBUTION.json`,
`LEAKAGE_AUDIT.md`, `DATASET_BUILD_REPORT.md`. Raw rows are gitignored
(`research/ml_dataset/data/`).
