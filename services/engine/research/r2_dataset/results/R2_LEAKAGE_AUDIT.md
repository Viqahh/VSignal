# R2A Leakage Audit (`r2-full-market-dataset-v0.1`)

has_fail: **False**
critical_fail: **False**

## 1. Phase 8 source identity exact (CRITICAL)
**PASS** — phase8-dataset-v2:d219eefa267591d4fb1734fae364147c40c6e97122c07cfcb405cb47c17a73ec vs phase8-dataset-v2:d219eefa267591d4fb1734fae364147c40c6e97122c07cfcb405cb47c17a73ec

## 2. Approved symbols/timeframes only (CRITICAL)
**PASS** — all 549840 rows use only ('BTCUSDT', 'ETHUSDT', 'BNBUSDT', 'SOLUSDT') x ('M15', 'H1', 'H4')

## 3. Only 2022-2024 R2A opportunities (CRITICAL)
**PASS** — all 549840 rows have analysis_open_time in the frozen 2022-2024 window

## 4. No 2025 labels/statistics (CRITICAL)
**PASS** — 0 labeled rows cross the 2025 boundary; 216 rows explicitly marked UNAVAILABLE_BOUNDARY instead

## 5. No 2026 access (CRITICAL)
**PASS** — 0/549840 rows at/after 2026-01-01T00:00:00+00:00 (development window ends earlier)

## 6. Candidate inclusion independent of Phase 4 (CRITICAL)
**PASS** — collector.py never imports app.signals.evaluate_signal

## 7. Candidate inclusion independent of Phase 5 (CRITICAL)
**PASS** — collector.py never imports app.risk.evaluate_risk

## 8. X exactly 23 + symbol/timeframe (CRITICAL)
**PASS** — 549840 rows: features == exactly 23 + symbol/timeframe

## 9. raw_score absent from X (CRITICAL)
**PASS** — raw_score not in R2_FEATURE_COLUMNS_V0_1 and Phase 4 is never called

## 10. technical_score absent from X (CRITICAL)
**PASS** — technical_score not in R2_FEATURE_COLUMNS_V0_1 and Phase 4 is never called

## 11. signal_strength absent from X (CRITICAL)
**PASS** — signal_strength not in R2_FEATURE_COLUMNS_V0_1 and Phase 4 is never called

## 12. side absent from X (CRITICAL)
**PASS** — R2DatasetRow carries no side field at all; not in identity or features

## 13. Next-bar entry absent from X (CRITICAL)
**PASS** — reference_entry is audit-only; _features_dict() reads only R2_FEATURE_COLUMNS_V0_1

## 14. Barriers absent from X (CRITICAL)
**PASS** — upper_barrier/lower_barrier/barrier_distance are audit-only

## 15. Labels/resolution absent from X (CRITICAL)
**PASS** — direction_class/resolution/label_expires_at live under row.label, never row.features

## 16. FeatureRow(t) causal only (CRITICAL)
**PASS** — app/features/ unchanged (see item 29); calculate_features() reused verbatim

## 17. Next-bar open used only by the labeler (CRITICAL)
**PASS** — reference_entry = series[index+1].open, read only inside collector's barrier computation, never written into features

## 18. Barrier uses ATR14(t) only (CRITICAL)
**PASS** — upper/lower barrier = reference_entry +/- Decimal(row.atr14) * 1.0, no other volatility source

## 19. Unresolved ambiguity -> UNAVAILABLE (CRITICAL)
**PASS** — every UNAVAILABLE_AMBIGUOUS/UNAVAILABLE_TRUNCATED row has direction_class=UNAVAILABLE

## 20. Lower-TF resolution requires full OHLC consistency (CRITICAL)
**PASS** — resolver._covering_slice() requires exact bar count, exact temporal bounds, and exact open/close/high/low reconstruction of the base candle

## 21. Incident segmentation preserved (CRITICAL)
**PASS** — collector iterates research.phase8.protocol_v0_2.SEGMENTS exactly; SEGMENT_A and SEGMENT_B series are never concatenated or crossed

## 22. Truncated horizon != NO_TRADE (CRITICAL)
**PASS** — no row converts a truncated future horizon into NO_TRADE

## 23. 2025 boundary does not use 2025 candles to resolve labels (CRITICAL)
**PASS** — label_expires_at is checked against DEVELOPMENT_END before series[index + 1], reference_entry, _reference_entry_and_atr(), or resolve_direction() is ever read/called (research/r2_dataset/collector.py::_build_row — hardened; see tests.r2_dataset.test_boundary_hardening for the regression proof that _reference_entry_and_atr is never invoked for a boundary-crossing row); a row whose deterministic expiry reaches 2025-01-01 is marked UNAVAILABLE_BOUNDARY before any next-bar/future read. 0 labeled rows cross the 2025 boundary; 216 rows explicitly marked UNAVAILABLE_BOUNDARY instead. 216 UNAVAILABLE_BOUNDARY row(s) checked: reference_entry, upper_barrier, lower_barrier, barrier_distance, occurred_at are all null (verified empirically, per tests.r2_dataset.test_boundary_hardening)

## 24. Fold purge uses theoretical expiry (CRITICAL)
**PASS** — purge counts reproduced deterministically from label_expires_at vs fold boundary

## 25. Deterministic dataset hash (CRITICAL)
**PASS** — a real second independent build reproduced an identical dataset hash and row set

## 26. Deterministic row IDs (CRITICAL)
**PASS** — 549840/549840 unique

## 27. Input-order independence (CRITICAL)
**PASS** — a real second independent build reproduced an identical dataset hash and row set

## 28. Accepted prior evidence unchanged (CRITICAL)
**PASS** — `git diff 715d0bc5008d -- services/engine/research/phase8/results services/engine/research/baseline_diagnosis/results services/engine/research/ml_dataset/results services/engine/research/ml_model/results services/engine/research/ml_economic_target/results` is empty

## 29. Production code unchanged (CRITICAL)
**PASS** — `git diff 715d0bc5008d -- services/engine/app services/engine/alembic` is empty

## 30. No model training (CRITICAL)
**PASS** — r2_dataset/ contains no sklearn/xgboost import and no fit()/predict() call

