# Current Phase

**Phase 3 — Feature / Technical Indicator Engine**

Primary implementation prompt:

- `prompts/PHASE_3_CLAUDE_PROMPT.md`

Formula contract: `docs/FEATURE_SPEC.md`

## Status

- Phase 0 — DONE
- Phase 1 — DONE (accepted; commit `61d6ac0`)
- Phase 2 — DONE (accepted, incl. hardening commit `2ff60e6`)
- Phase 3 — implementation complete, **REVIEW_PENDING**
- Phase 4 — LOCKED

Phase 3 acceptance checks pass locally:

- `ruff check .` — PASS
- `pytest -q` — PASS (178 engine tests; 72 new for the feature engine;
  CI makes no Binance calls)
- `python -c "from app.features.engine import calculate_features"` — PASS
- deterministic feature summary script (M15 / H1 / H4) — aligned rows, first
  ready index 99, all finite
- no Phase 4+ functionality (no scoring, BUY/SELL/NO_TRADE, Entry/SL/TP, risk,
  persistence, backtesting, ML, Gemini)

Phase 4 (Rule-Based Signal Engine) remains **locked** until Phase 3 is reviewed
and accepted. Do not begin Phase 4 before then.
