# Current Phase

**Phase 7 — Reproducible Historical Backtesting Engine**

Primary implementation prompt:

- `prompts/PHASE_7_CLAUDE_PROMPT.md`

Methodology contract: `docs/BACKTEST_METHOD.md`
Schema addition: `docs/PERSISTENCE_SPEC.md` (`0002` / `backtest_runs`)

## Status

- Phase 0 — DONE
- Phase 1 — DONE (accepted; commit `61d6ac0`)
- Phase 2 — DONE (accepted, incl. hardening `2ff60e6`)
- Phase 3 — DONE (accepted, incl. numerical hardening `3c96179`)
- Phase 4 — DONE (accepted, incl. strategy-version lock `41817f3`)
- Phase 5 — DONE (accepted, incl. expiry patch `4842487` + repro hardening `813165b`)
- Phase 6 — DONE (accepted, incl. persistence-contract hardening `6b8254b`)
- Phase 7 — implementation complete + backtest-contract hardening + final
  methodology-integrity patch, **REVIEW_PENDING**
- Phase 8 — LOCKED

Phase 7 acceptance checks pass locally:

- `ruff check .` — PASS
- `pytest -q` — PASS: **761** with a PostgreSQL 18 test database
  (`VSIGNAL_TEST_DATABASE_URL`), **672 + 89 skipped** without one (integration
  tests skip cleanly; Phases 1–6 stay green either way)
- `python -c "from app.backtest import run_backtest, persist_backtest_run,
  BacktestCalculationError, BacktestPersistenceError"` — OK
- `alembic upgrade head` applies `0001_phase6_initial` then
  `0002_phase7_backtest_runs`; `downgrade 0001_phase6_initial` drops only
  `backtest_runs` and every Phase 6 table survives; migrations `0001` /
  `0002` are byte-for-byte unchanged — frozen SHA-256
  `03ca82ea…d84484` / `180e2022…ec80a9` (git-history-independent content tests)
- deterministic smoke: same `(datasets, config)` → identical `BacktestReport`;
  TP1/TP2/TP3 W/L/E + gross/net expectancy + max drawdown printed
- no Phase 8+ functionality (no profitability/readiness verdict, no tuning, no
  position sizing/portfolio, no ML, no Gemini); no HTTP endpoint; no new
  dependency

Phase 8 (Baseline Evaluation) remains **locked** until Phase 7 is reviewed and
accepted. Do not begin Phase 8 before then.
