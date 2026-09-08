# Current Phase

**Phase 6 — PostgreSQL Persistence & Signal Lifecycle**

Primary implementation prompt:

- `prompts/PHASE_6_CLAUDE_PROMPT.md`

Schema contract: `docs/PERSISTENCE_SPEC.md`

## Status

- Phase 0 — DONE
- Phase 1 — DONE (accepted; commit `61d6ac0`)
- Phase 2 — DONE (accepted, incl. hardening `2ff60e6`)
- Phase 3 — DONE (accepted, incl. numerical hardening `3c96179`)
- Phase 4 — DONE (accepted, incl. strategy-version lock `41817f3`)
- Phase 5 — DONE (accepted, incl. expiry patch `4842487` + repro hardening `813165b`)
- Phase 6 — implementation complete + persistence-contract hardening,
  **REVIEW_PENDING**
- Phase 7 — LOCKED

Phase 6 acceptance checks pass locally:

- `ruff check .` — PASS
- `pytest -q` — PASS: **587** with a PostgreSQL 18 test database
  (`VSIGNAL_TEST_DATABASE_URL`), **506 + 81 skipped** without one (integration
  tests skip cleanly; Phases 1–5 stay green either way)
- `alembic upgrade head` from an empty database + `downgrade base` round trip
  verified
- smoke: persist BUY → ACTIVE + atomic SIGNAL_CREATED; ACTIVE→TP1→TP2→SL_HIT with
  `closed_at` set and honest history; exact duplicate event idempotent;
  conflicting duplicate → `PersistenceConflict`; NO_TRADE → `generation_runs`
  only
- no Phase 7+ functionality (no future-candle evaluation, backtesting, costs, ML,
  Gemini); no HTTP endpoint

Phase 7 (Backtesting Engine) remains **locked** until Phase 6 is reviewed and
accepted. Do not begin Phase 7 before then.
