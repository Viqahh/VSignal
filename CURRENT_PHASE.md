# Current Phase

**Phase 5 — Deterministic Risk / Trade-Level Engine**

Primary implementation prompt:

- `prompts/PHASE_5_CLAUDE_PROMPT.md`

Formula contract: `docs/RISK_SPEC.md` (`risk-v0.1`)

## Status

- Phase 0 — DONE
- Phase 1 — DONE (accepted; commit `61d6ac0`)
- Phase 2 — DONE (accepted, incl. hardening `2ff60e6`)
- Phase 3 — DONE (accepted, incl. numerical hardening `3c96179`)
- Phase 4 — DONE (accepted, incl. strategy-version lock `41817f3`)
- Phase 5 — implementation complete, **REVIEW_PENDING**
- Phase 6 — LOCKED

Phase 5 acceptance checks pass locally:

- `ruff check .` — PASS
- `pytest -q` — PASS (460 engine tests; 82 for the risk engine incl. the
  expiry-horizon + reproducibility-hardening patches; CI makes no Binance calls,
  needs no keys/database)
- `python -c "from app.risk.engine import evaluate_risk"` — PASS
- deterministic smoke: BUY ATR-min dominated (R=5, TP 110/115/120), BUY
  structure dominated (R=11), SELL ATR-min dominated (R=5), exact 3 ATR boundary
  accepted, `STOP_TOO_WIDE` rejection with no targets
- expiry horizon: M15→SCALPING/12/+3h, H1→DAY_TRADE/12/+12h, H4→SWING/30/+5d
  from `analysis_candle.close_time`; every `NO_TRADE` → `horizon_bars` /
  `expires_at` `None`
- combined Phase 3 + Phase 4 + Phase 5 prefix-invariance test passes
- no Phase 6+ functionality (no persistence, DB tables, lifecycle events,
  outcome tracking, backtesting, slippage/spread/fees, position sizing, ML,
  Gemini); no public HTTP endpoint added

Phase 6 (Persistence & Outcome Tracking) remains **locked** until Phase 5 is
reviewed and accepted. Do not begin Phase 6 before then.
