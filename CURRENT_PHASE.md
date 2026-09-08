# Current Phase

**Phase 2 — Binance Market Data**

Primary implementation prompt:

- `prompts/PHASE_2_CLAUDE_PROMPT.md`

## Status

- Phase 0 — DONE
- Phase 1 — DONE (externally reviewed and accepted; commit `61d6ac0`)
- Phase 2 — implementation complete, **REVIEW_PENDING**
- Phase 3 — LOCKED

Phase 2 acceptance checks pass locally:

- `ruff check .` — PASS
- `pytest -q` — PASS (95 engine tests; CI does not call Binance)
- FastAPI app imports; `GET /health` and
  `GET /api/v1/market-data/{symbol}/candles` work
- live smoke check against `https://api.binance.com` for all four MVP symbols
  on M15 / H1 / H4 — PASS, no API key required
- `.env.example` contains no secrets; no `.env` tracked
- no Phase 3+ functionality (no indicators, signals, risk, backtesting, ML,
  Gemini)

Phase 3 (Feature Engine) remains **locked** until Phase 2 is reviewed and
accepted. Do not begin Phase 3 before then.
