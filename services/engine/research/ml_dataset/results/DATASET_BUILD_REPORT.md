# VSignal Phase 11 — Dataset Build Report (`ml-dataset-v0.1`)

1. **What exactly is one ML row?** One accepted `trend-baseline-v0.1` directional candidate signal (+ its accepted `risk-v0.1` trade plan) from the Phase 8 v0.2 discovery universe, identified by `(symbol, timeframe, side, analysis_open_time)`, carrying its causal features, its TP1 barrier-success label, and future-derived audit fields, kept in three separate nested objects.
2. **What timestamp is the model allowed to know?** Information known at or before the close of analysis candle `t` only — the causal `FeatureRow` and the deterministic Phase 4 score/side/strength derived from row `t`. Next-bar entry, stop, targets, `expires_at`, and every outcome field are excluded.
3. **What is the prediction target?** `label_tp1_success` — whether the accepted Phase 7 TP1 outcome was `WIN` (reach TP1 before SL within the frozen `risk-v0.1` horizon).
4. **Why are expired rows label 0?** An expired setup did not reach TP1 before SL within the horizon — it did not satisfy the success criterion, so it is a negative example, like an explicit `LOSS`.
5. **Why are `INSUFFICIENT_DATA` rows unlabeled?** Phase 7 could not resolve a barrier outcome (series truncation at the segment boundary) — there is no ground truth to assign; a synthetic label would be fabricated evidence.
6. **Which fields are model features?** Exactly the frozen `MODEL_FEATURE_COLUMNS_V0_1` (26 columns) — see `ML_DATASET_SCHEMA.json`.
7. **Which fields are explicitly audit-only?** `tp1_resolution`, `tp1_gross_r`, `tp1_net_r_base`, `tp2_*`, `tp3_*`, `reference_entry`, `stop`, `risk_distance`, `expires_at` — present only under `row.audit`, never under `row.features`.
8. **How many candidate/labeled rows exist?** candidate=186158, labeled=186075, unavailable=83.
9. **What is class balance?** positive=22165 (0.119119), negative=163910 (0.880881) over all labeled rows. Not model accuracy.
10. **What are the chronological folds?** WF1 train [2022-01-01,2023-01-01) / validation [2023-01-01,2024-01-01); WF2 train [2022-01-01,2024-01-01) / validation [2024-01-01,2025-01-01); internal refit [2022-01-01,2025-01-01) / internal test [2025-01-01,2026-01-01) — not the external 2026 holdout.
11. **How many rows are purged at each fold boundary?** WF1: train=75 validation=38; WF2: train=38 validation=58; INTERNAL_FINAL: refit=58 test=25.
12. **Was any 2026 data accessed?** No. Guarded at collection time (`reject_holdout_timestamp`, start 2026-01-01T00:00:00+00:00) and verified by the leakage audit.
13. **Do source hashes match accepted Phase 8?** Yes — every local raw snapshot's content hash was re-verified against the committed `DATASET_MANIFEST.json` before reuse.
14. **Does dataset reconciliation match Phase 8/R1?** Yes — candidate, labeled, and unavailable row counts, win/loss+expired counts, and symbol/timeframe/side totals all exact-match the committed Phase 8 v0.2 evidence; R1's own `RECONCILIATION.json` is confirmed all-OK.
15. **What dataset version was produced?** `vsignal-ml-dataset-v1:2a0225b068e5d5da1e33ecbfe5dea749a409e21bbe026980cd7a7ff7bdfd5d78`.

Leakage audit: has_fail=False, critical_fail=False.
