# Phase 12R Acceptance Cleanup Checklist

Starting HEAD: `6e9ea30e3cab1f6dcfbf215a59430fe229652987`. Documentation-only.

- [ ] Correction A (naive comparator): Ridge beats naive MAE in WF1 only,
      slightly worse in WF2; XGBoost Regression beats naive in both folds —
      wording no longer claims both winners beat naive in both folds.
- [ ] Correction B (2025 wording): replaced with `2025 MODEL PERFORMANCE =
      UNCONSUMED` + explicit note that the frozen dataset file may be parsed
      for integrity/fold filtering, in CURRENT_PHASE.md, README.md,
      docs/ML_ECONOMIC_TARGET_RESEARCH.md, docs/ROADMAP.md, docs/DECISIONS.md.
- [ ] Correction C (old-negative explanation): TP2/TP3/slippage speculation
      replaced with accepted evidence (WIN≈99.68%, LOSS=0%, EXPIRED≈39.58%
      positive-net-R rate).
- [ ] Leakage-audit wording: "28 PASS, 1 NOT_APPLICABLE, 0 FAIL, 0 critical
      FAIL" replacing "29/29 PASS" everywhere it appeared for Phase 12R.
- [ ] Phase 12R marked DONE / ACCEPTED; Phase 12A already DONE / ACCEPTED.
- [ ] Phase 12B marked LOCKED / DO NOT RUN.
- [ ] R2 recorded as NEXT / LOCKED pending external kickoff, not ACTIVE, no
      protocol detail defined.
- [ ] All 10 Phase 12R result artifacts byte-identical (SHA-256 verified
      before/after).
- [ ] No research selection/model code changed under
      services/engine/research/ml_economic_target/ (only results/ readers,
      docs).
- [ ] Frozen-code diff against 98da38317bac1147b4c8da206c2a024b9001b52f for
      app/, alembic/, and all five accepted evidence dirs remains empty.
- [ ] Real Phase 12R experiment not rerun; no 2025 access; no 2026 access;
      Phase 12B not begun; R2 not begun.
- [ ] ruff clean; pytest green (existing test count preserved).
- [ ] New commit (not amending 6e9ea30...); pushed to origin/main; CI green.
