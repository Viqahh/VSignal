# R2A Review Checklist — Independent Full-Market Direction Dataset (`r2-full-market-dataset-v0.1`)

Starting reviewed HEAD: `715d0bc5008de9ffc1b5b7c5ac2544119203de5d` (Phase 12R acceptance
cleanup, accepted).

## Scope discipline
- [ ] R2A only — no R2B, no model trained (no sklearn/xgboost import, no fit()/predict()
      call anywhere in `research/r2_dataset/`).
- [ ] Candidate inclusion independent of Phase 4 (`evaluate_signal`) and Phase 5
      (`evaluate_risk`) — structurally (collector.py never imports them) and empirically
      (a real test breaks both and shows identical candidate rows).
- [ ] Model input X = exactly the frozen 23 `R2_FEATURE_COLUMNS_V0_1` + symbol/timeframe.
      `side`/`raw_score`/`technical_score`/`signal_strength` excluded.
- [ ] Direction label: next-bar-open reference, symmetric ±1.0 ATR14(t) first-touch
      barriers, BUY=upper first, SELL=lower first, NO_TRADE=neither within complete
      horizon, unresolved same-bar ambiguity → UNAVAILABLE (never SL-first, never a guess).
- [ ] Lower-timeframe resolution uses only complete/OHLC-consistent coverage.
- [ ] 2023 incident segmentation preserved exactly (SEGMENT_A/SEGMENT_B never
      concatenated or crossed).
- [ ] Only 2022–2024 development data built; no 2025 candles used to resolve late-2024
      labels (checked via `label_expires_at < 2025-01-01` before any horizon scan runs).
- [ ] No 2025 model-performance information computed or used; 2026 untouched.
- [ ] `app/`, `alembic/`, and all five prior accepted evidence dirs unmodified.
- [ ] No new migration; no DB schema change.

## Statistical/engineering correctness
- [ ] Candidate opportunity = feature-ready closed candle (`candidate_opportunity_count ==
      feature_ready_count` in every symbol/timeframe/segment reconciliation cell).
- [ ] Row schema separates identity/features/label/audit; feature key set exactly frozen;
      finite floats; boolean typing enforced.
- [ ] Truncated future horizon is always UNAVAILABLE_TRUNCATED, never silently NO_TRADE.
- [ ] Fold purge uses theoretical `label_expires_at`, not actual first-touch time; strict
      inequality boundaries throughout (no silent `<=`).
- [ ] Deterministic row IDs (SHA-256 over row_id_prefix/symbol/timeframe/analysis_open_time/
      feature_version/schema/label versions); asserted unique.
- [ ] Dataset identity hash reproducible: a real second build matches exactly (hash, row
      IDs, row order, class distribution, split manifest), including with source-symbol
      processing order reversed.
- [ ] Source Phase 8 v0.2 dataset identity re-derived from local snapshot files (reusing
      the accepted Phase 8 hashing code unmodified) and matches the frozen
      `SOURCE_PHASE8_DATASET_ID` before any row is built.
- [ ] 30-item leakage audit run on the real build; no critical FAIL (or R2A reports
      BLOCKED honestly if one occurs).

## Reporting
- [ ] `docs/R2_CANDIDATE_UNIVERSE_SPEC.md` created.
- [ ] `CURRENT_PHASE.md`, `README.md`, `docs/ROADMAP.md`, `docs/DECISIONS.md`,
      `docs/TESTING_STRATEGY.md`, `docs/DATA_SOURCES.md` updated with the real build's
      numbers.
- [ ] Final report matches the exact §51 structure; R2A marked `REVIEW_PENDING`, not
      `DONE`, pending external review; R2B remains `LOCKED`.
- [ ] CI green; no force push; `715d0bc...` not amended.
