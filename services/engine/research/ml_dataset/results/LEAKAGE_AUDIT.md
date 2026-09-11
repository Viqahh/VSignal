# Phase 11 Leakage Audit (`ml-dataset-v0.1`)

has_fail: **False**
critical_fail: **False**

## 1. Every model feature is known at analysis candle close (CRITICAL)
**PASS** — MODEL_FEATURE_COLUMNS_V0_1 sourced only from the causal FeatureRow at index t; 186158 rows: features == exactly 26 frozen columns

## 2. No next-bar field is in features (CRITICAL)
**PASS** — reference_entry/entry_open_time/next-bar fields never read into `_features_dict`

## 3. No risk level derived from next-bar entry is in features (CRITICAL)
**PASS** — stop/risk_distance/targets are audit-only, never in MODEL_FEATURE_COLUMNS_V0_1

## 4. No outcome/R/label field is in features (CRITICAL)
**PASS** — outcome/resolution/gross_r/net_r/label_tp1_success are audit/label only; 186158 rows: features == exactly 26 frozen columns

## 5. FeatureRow is causal and from features-v0.1 (CRITICAL)
**PASS** — `app/features` unchanged; `calculate_features` reused verbatim. `git diff 0fb40e4c14ad -- <frozen paths>` is empty

## 6. Label comes only from the accepted Phase 7 TP1 outcome (CRITICAL)
**PASS** — 186158 rows: label derived only from the accepted TP1 outcome

## 7. Candidate identity matches the accepted Phase 8/R1 trade identity (CRITICAL)
**PASS** — collector asserts replayed raw_score/technical_score/signal_strength/stop/risk_distance/reference_entry/expires_at equal the accepted BacktestTrade for every row; a mismatch raises CollectorError

## 8. INSUFFICIENT_DATA never receives a synthetic label (CRITICAL)
**PASS** — 186158 rows: label derived only from the accepted TP1 outcome

## 9. No random split (CRITICAL)
**PASS** — splits.py is pure chronological window membership + conservative purging; no RNG, no shuffling

## 10. Fold windows are chronological (CRITICAL)
**PASS** — WALK_FORWARD_FOLDS / INTERNAL_FINAL are frozen calendar windows

## 11. Label windows are purged at fold boundaries (CRITICAL)
**PASS** — purge counts reproduced deterministically from label_end_time vs fold boundary

## 12. 2026 data is absent (CRITICAL)
**PASS** — 0/186158 rows at/after 2026-01-01T00:00:00+00:00

## 13. Dataset hash is deterministic (CRITICAL)
**PASS** — content hash over sorted-key canonical JSONL bytes excluding gzip metadata; verified by a real second build

## 14. Row ids are unique (CRITICAL)
**PASS** — 186158/186158 unique

## 15. Dataset build is order-independent (CRITICAL)
**PASS** — rows sorted by (analysis_open_time, symbol, timeframe, side) before hashing; symbol processing order does not affect the final sorted byte stream

## 16. No preprocessing/scaler is fit in Phase 11 (CRITICAL)
**PASS** — no standardize/normalize/impute/encode/rebalance code exists in this package

## 17. No target-aware feature selection occurs (CRITICAL)
**PASS** — MODEL_FEATURE_COLUMNS_V0_1 is frozen in protocol.py before any label is computed

