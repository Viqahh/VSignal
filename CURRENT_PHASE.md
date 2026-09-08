# Current Phase

**Phase 4 — Rule-Based Signal Engine**

Primary implementation prompt:

- `prompts/PHASE_4_CLAUDE_PROMPT.md`

Strategy contract: `docs/SIGNAL_SPEC.md` (`trend-baseline-v0.1`)

## Status

- Phase 0 — DONE
- Phase 1 — DONE (accepted; commit `61d6ac0`)
- Phase 2 — DONE (accepted, incl. hardening `2ff60e6`)
- Phase 3 — DONE (accepted, incl. numerical hardening `3c96179`)
- Phase 4 — implementation complete, **REVIEW_PENDING**
- Phase 5 — LOCKED

Phase 4 acceptance checks pass locally:

- `ruff check .` — PASS
- `pytest -q` — PASS (372 engine tests; 162 new for the signal engine; CI
  makes no Binance calls, needs no keys/database)
- `python -c "from app.signals.engine import evaluate_signal"` — PASS
- deterministic smoke: strong bull → BUY/+8/+8/100, strong bear → SELL/-8/-8/100,
  weak → NO_TRADE, RSI-suppressed candidate → NO_TRADE/+4 raw/+3 technical
- combined Phase 3 + Phase 4 prefix-invariance test passes
- no Phase 5+ functionality (no Entry/SL/TP, risk, persistence, backtesting, ML,
  Gemini); no public HTTP endpoint added

Phase 5 (Risk Engine) remains **locked** until Phase 4 is reviewed and accepted.
Do not begin Phase 5 before then.
