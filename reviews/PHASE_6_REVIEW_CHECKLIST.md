# VSignal — Phase 6 Review Checklist

Use after Phase 6 (PostgreSQL persistence & signal lifecycle). Mirrors
`prompts/PHASE_6_CLAUDE_PROMPT.md` §67. Schema authority: `docs/PERSISTENCE_SPEC.md`.
Product source of truth: `docs/RESEARCH_AND_SYSTEM_SPEC.md`.

## Status / scope

- [ ] Phase 5 marked DONE; Phase 6 REVIEW_PENDING; Phase 7 LOCKED
- [ ] `prompts/PHASE_6_CLAUDE_PROMPT.md` saved; this checklist present;
      `docs/PERSISTENCE_SPEC.md` created
- [ ] No future-candle reading, TP/SL/expiry decision, triple-barrier,
      next-bar execution, slippage/spread/fees, backtesting, ML, Gemini
- [ ] No `backtest_runs` or other future-phase tables
- [ ] No public write/read HTTP endpoint; no auth
- [ ] No async SQLAlchemy / asyncpg / Redis / queues / generic repository framework
- [ ] Market-data / feature / signal / risk / expiry math unchanged
- [ ] Working tree clean; single Phase 6 commit; earlier commits untouched

## PostgreSQL & migrations

- [ ] SQLAlchemy 2.x + psycopg 3 + Alembic; synchronous
- [ ] `alembic upgrade head` works from an empty PostgreSQL database
- [ ] `downgrade base` removes only Phase 6 objects (trigger, function, 3 tables)
- [ ] downgrade → upgrade round trip tested
- [ ] `alembic.ini` / `env.py` / migration files contain **no** DB credentials;
      URL comes from `DATABASE_URL` (or an explicit test `sqlalchemy.url`)
- [ ] `Base.metadata.create_all()` is not the production mechanism
- [ ] Integration tests use real PostgreSQL (CI `postgres:16` service)

## Tables

- [ ] `signals`, `signal_events`, `generation_runs` — exactly these
- [ ] UUID primary keys (generated in app code)
- [ ] Frozen `signal_schema_version='vsignal-signal-v1'`, `market='CRYPTO'`,
      `provider='BINANCE'`
- [ ] No speculative ML/LLM columns

## Precision / time

- [ ] Prices are `NUMERIC` with **no scale**; `Numeric(asdecimal=True)`
- [ ] `Decimal → NUMERIC → Decimal` round-trips exactly; no float at the DB
      boundary; no UI/tick rounding
- [ ] All domain timestamps `timestamptz`; naive / non-UTC input rejected;
      read models return UTC
- [ ] `generated_at` is domain data (not DB `now()`); `created_at`/`updated_at`
      are DB audit; `updated_at` refreshes on lifecycle change

## `signals` constraints

- [ ] CHECKs: market/provider/schema, side, style, timeframe, status set,
      score ranges, `signal_strength 0..100`, positive prices
- [ ] BUY / SELL trade-level ordering CHECK
- [ ] `closed_at` NULL for `ACTIVE`/`TP1_HIT`/`TP2_HIT`, NOT NULL for terminal
- [ ] `generated_at >= market_data_as_of` and `generated_at < expires_at`
- [ ] `expires_at` NOT NULL for persisted accepted signals

## Signal creation

- [ ] Only accepted `BUY`/`SELL` (with entry/stop/3 targets/expires_at) create a
      `signals` row
- [ ] Final `NO_TRADE` (weak score, `ATR_TOO_SMALL`, `STOP_TOO_WIDE`) →
      `generation_runs` only, **no** signal, **no** event
- [ ] New signal starts `ACTIVE`, `closed_at IS NULL`
- [ ] `SIGNAL_CREATED` event created **atomically** in the same transaction
      (`occurred_at = generated_at`, `price = entry`)
- [ ] `market_data_as_of == analysis_candle.close_time` (caller cannot override)
- [ ] versions / style / expires_at / scores / `signal_strength` persisted;
      `confidence` NULL; contributions / reasons preserved with order

## Duplicate signals

- [ ] Unique identity `(symbol, timeframe, analysis_open_time,
      strategy_version, feature_version, risk_version)`
- [ ] Equivalent retry → returns the existing signal, one row, one
      `SIGNAL_CREATED`, new `generation_runs` row
- [ ] Conflicting material payload → `PersistenceConflict`, no overwrite

## Lifecycle & events

- [ ] Transition graph exactly as `docs/PERSISTENCE_SPEC.md`
- [ ] Terminal states reject any new non-duplicate event
- [ ] `TP1_HIT -> SL_HIT` and `TP2_HIT -> SL_HIT` allowed; earlier events not
      rewritten
- [ ] `closed_at = occurred_at` on terminal events only
- [ ] `signal_events` unique `(signal_id, event_type)`
- [ ] Exact duplicate event → idempotent (one row, same result, no error,
      status unchanged)
- [ ] Conflicting duplicate event → `PersistenceConflict`
- [ ] Append-only enforced at the **DB level** (BEFORE UPDATE/DELETE trigger);
      no service update/delete for events
- [ ] Temporal checks: before `generated_at`, backwards vs latest event,
      TP/SL after `expires_at`, `EXPIRED` before `expires_at` (exactly-at
      allowed); naive/non-UTC event time rejected

## Concurrency

- [ ] One transaction per lifecycle write; `SELECT … FOR UPDATE` on the signal
- [ ] Concurrent identical events → one row, others idempotent
- [ ] Concurrent conflicting events → one wins, one `PersistenceConflict`,
      no deadlock left hanging (test uses real PostgreSQL)

## Generation runs

- [ ] `result IN (SIGNAL, NO_TRADE, ERROR)` with the documented `signal_id` /
      `error_code` shape (CHECK)
- [ ] `error_code` short & machine-readable; no secrets / stack traces stored
- [ ] `data_as_of == analysis_candle.close_time`
- [ ] `record_generation_error` rejects empty error_code, negative duration,
      naive timestamp, non-canonical symbol/timeframe
- [ ] FK `generation_runs.signal_id -> signals.id` is nullable, `ON DELETE
      RESTRICT`; multiple runs per candle allowed; no signal-identity unique key
      on runs

## Retrieval

- [ ] `get_signal` / not-found; `get_signal_events` ordered / not-found
- [ ] `list_signals` filters: symbol, timeframe, side, status
- [ ] bounded limit (default 50, max 200); stable `generated_at DESC, id DESC`
- [ ] No `profitable_signals` view; unfiltered history includes `SL_HIT` etc.

## Quality

- [ ] `ruff check .` passes
- [ ] `pytest -q` passes with the CI PostgreSQL service; skips cleanly without
      `VSIGNAL_TEST_DATABASE_URL`
- [ ] Phases 1–5 tests still green
- [ ] `apps/web` unchanged (CI workflow may gain only the Postgres service)

## Final decision

- [ ] PASS — ready for Phase 7
- [ ] FIX REQUIRED
