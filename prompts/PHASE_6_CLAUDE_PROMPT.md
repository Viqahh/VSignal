# VSignal — Phase 6 Claude Code Prompt

Use **Ponytail FULL**.

You are implementing **Phase 6 — PostgreSQL Persistence & Signal Lifecycle** for VSignal.

Repository:
`Viqahh/VSignal`

Expected starting point:
- branch: `main`
- Phases 0–5 externally accepted
- latest accepted Phase 5 hardening commit:
  `813165bb5b7fda53cc3582d55e80dfff2c410e13`
- working tree must be clean

Phase 6 makes generated VSignal results durable and auditable.

The required persistence scope is:

```text
generation run
      ↓
accepted directional signal
      ↓
SIGNAL_CREATED event
      ↓
ACTIVE
      ↓
TP1_HIT / TP2_HIT / TP3_HIT
SL_HIT / EXPIRED / INVALIDATED / CANCELLED
```

Phase 6 stores lifecycle facts. It **does not decide from future candles which
barrier was hit**. Historical future-candle evaluation belongs to Phase 7.

---

# 1. Mandatory reading

Before writing code, read completely:

1. `CLAUDE.md`
2. `CURRENT_PHASE.md`
3. `docs/RESEARCH_AND_SYSTEM_SPEC.md`
4. `docs/FEATURE_SPEC.md`
5. `docs/SIGNAL_SPEC.md`
6. `docs/RISK_SPEC.md`
7. `docs/BACKTEST_METHOD.md`
8. `docs/ARCHITECTURE.md`
9. `docs/DEVELOPMENT.md`
10. `docs/TESTING_STRATEGY.md`
11. `docs/DECISIONS.md`
12. `docs/ROADMAP.md`
13. `AGENTS.md`
14. `services/engine/app/config.py`
15. Phase 2 `Candle`
16. Phase 4 `SignalDecision`
17. Phase 5 `RiskDecision`

Treat `docs/RESEARCH_AND_SYSTEM_SPEC.md` as the product source of truth.

The master spec currently defines the compact persistence shape:

```text
signals
signal_events
generation_runs
```

and Phase 6 exit criteria:

```text
Signal lifecycle persists correctly
and duplicate events are safely handled.
```

Do not implement `backtest_runs` in this phase. That belongs to Phase 7.

Before implementation save this prompt as:

`prompts/PHASE_6_CLAUDE_PROMPT.md`

Create:

`reviews/PHASE_6_REVIEW_CHECKLIST.md`
`docs/PERSISTENCE_SPEC.md`

---

# 2. Phase transition

Phase 5 is now externally accepted.

Update project state:

- Phase 0 — DONE
- Phase 1 — DONE
- Phase 2 — DONE
- Phase 3 — DONE
- Phase 4 — DONE
- Phase 5 — DONE
- Phase 6 — ACTIVE during implementation
- Phase 7+ — LOCKED / FUTURE

At implementation completion:

- Phase 6 — REVIEW_PENDING
- Phase 7 — LOCKED

Do not activate Phase 7.

---

# 3. Important Phase 6 / Phase 7 boundary

Phase 6 owns:

- PostgreSQL schema
- migrations
- persistence repositories/services
- durable accepted-signal history
- generation-run audit rows
- append-oriented signal events
- lifecycle transition validation
- retrieval
- idempotent duplicate-event handling
- concurrency-safe lifecycle writes

Phase 6 does **not** own:

- reading candles after signal generation
- deciding whether TP or SL was reached
- ambiguous intrabar TP/SL ordering
- triple-barrier classification
- next-bar execution
- slippage
- spread
- fees
- backtesting
- expectancy / win rate / drawdown
- ML labels

Phase 7 will produce lifecycle facts from future historical candles and call
the Phase 6 lifecycle persistence API.

Do not sneak Phase 7 logic into persistence.

---

# 4. Database

Phase 6 activates the existing server-side:

```text
DATABASE_URL
```

Use PostgreSQL.

The repository already documents PostgreSQL as the database from Phase 6.

Do not use SQLite as the production persistence implementation.

For persistence integration tests, test against **real PostgreSQL**, not SQLite,
because the schema requires PostgreSQL semantics such as UUID, JSONB,
transactional row locking, timestamptz, and numeric Decimal behavior.

---

# 5. Persistence technology

Use a conventional, maintainable PostgreSQL stack:

```text
SQLAlchemy 2.x
psycopg 3
Alembic
```

Preferred dependency ranges:

```text
sqlalchemy>=2.0,<3.0
psycopg[binary]>=3.2,<4.0
alembic>=1.13,<2.0
```

If the current environment requires a compatible minor adjustment, document it.

Do not add:
- async SQLAlchemy
- asyncpg
- ORM frameworks on top of SQLAlchemy
- repository-generation libraries
- Redis
- message queues

The existing engine is synchronous. Keep Phase 6 synchronous.

Use SQLAlchemy Core or a very small ORM mapping.
Choose the simpler approach after inspecting the repo.

Do not build a generic repository framework.

---

# 6. Migration policy

Add Alembic migration infrastructure under the engine.

Create one initial Phase 6 migration that creates only:

```text
signals
signal_events
generation_runs
```

Do not create future-phase tables.

Migration requirements:

- deterministic
- upgrade works from an empty PostgreSQL database
- downgrade removes only Phase 6 objects safely
- constraints/indexes explicitly named where practical
- no secrets in migration files

Test migration:

```text
empty DB
-> alembic upgrade head
-> expected schema exists
```

Also test a downgrade/upgrade round trip if practical.

Do not use `Base.metadata.create_all()` as the production migration mechanism.

Tests may use metadata helpers only for isolated unit setup if truly necessary,
but the integration path must exercise Alembic.

---

# 7. Decimal persistence policy

Phase 5 trade levels are `Decimal` and must remain exact.

PostgreSQL columns for:

```text
analysis_price
entry
stop_loss
tp1
tp2
tp3
event price
```

must use PostgreSQL `NUMERIC` / SQLAlchemy `Numeric` **without an arbitrary
scale that rounds Phase 5 theoretical values**.

Do not convert prices to float.

Round-trip tests must prove:

```text
Decimal -> PostgreSQL NUMERIC -> Decimal
```

without binary float conversion.

Do not apply UI formatting or tick-size rounding in Phase 6.

---

# 8. UTC timestamp policy

Use PostgreSQL:

```text
TIMESTAMP WITH TIME ZONE
```

for all domain timestamps.

Application boundary requires timezone-aware UTC datetimes.

Persisted/retrieved domain models must normalize/read as timezone-aware UTC.

Do not silently accept naive datetimes.

Relevant fields include:

```text
analysis_open_time
generated_at
market_data_as_of
expires_at
closed_at
event occurred_at
created_at
updated_at
generation run data_as_of
```

---

# 9. `signals` table

Create a compact durable signal record.

Required columns:

```text
id UUID PRIMARY KEY

signal_schema_version
market
provider
symbol
timeframe
style
side

analysis_open_time
analysis_price

entry
stop_loss
tp1
tp2
tp3

raw_score
technical_score
signal_strength
confidence

strategy_version
feature_version
risk_version

generated_at
market_data_as_of
expires_at
closed_at

status

contributions JSONB
quality_reasons JSONB
risk_reasons JSONB

generation_run_id UUID NULL

created_at
updated_at
```

Freeze:

```text
signal_schema_version = "vsignal-signal-v1"
market = "CRYPTO"
provider = "BINANCE"
```

`confidence` remains NULL in current phases.

Do not add fake ML/LLM fields just to populate them with placeholders.

The master design mentions future fields such as:

```text
ml_model_version
llm_model
prompt_version
summary
invalidation
```

but these do not exist yet.

Prefer **not** to add speculative columns until their phases unless there is a
clear schema compatibility reason documented in `PERSISTENCE_SPEC.md`.

---

# 10. Which Phase 5 outputs become rows in `signals`

Persist only an **accepted final directional plan**:

```text
risk.direction == BUY
or
risk.direction == SELL
```

and it must have:

```text
entry
stop
three targets
expires_at
```

Do not create a `signals` row for final:

```text
NO_TRADE
```

NO_TRADE generation attempts must remain auditable via `generation_runs`.

This aligns with the later daily scanner design:

```text
evaluate
-> filter NO_TRADE
-> store qualifying signal
```

Tracking all losses means never deleting or hiding losing directional signals.
It does not require representing NO_TRADE as a trade row.

---

# 11. `signals` constraints

Use DB constraints where they materially protect domain truth.

At minimum constrain:

```text
market = CRYPTO
provider = BINANCE

side IN (BUY, SELL)

style IN (SCALPING, DAY_TRADE, SWING)

status IN (
  ACTIVE,
  TP1_HIT,
  TP2_HIT,
  TP3_HIT,
  SL_HIT,
  EXPIRED,
  INVALIDATED,
  CANCELLED
)

signal_strength IS NULL OR signal_strength BETWEEN 0 AND 100

raw_score IS NULL OR raw_score BETWEEN -8 AND 8
technical_score IS NULL OR technical_score BETWEEN -8 AND 8

entry > 0
stop_loss > 0
tp1 > 0
tp2 > 0
tp3 > 0
```

For accepted BUY:

```text
stop_loss < entry < tp1 < tp2 < tp3
```

For accepted SELL:

```text
tp3 < tp2 < tp1 < entry < stop_loss
```

Use a check constraint if cleanly expressible.

`expires_at` must not be NULL for persisted accepted signals.

`closed_at`:

```text
NULL for ACTIVE / TP1_HIT / TP2_HIT
non-NULL for terminal status
```

Prefer enforcing this in service logic and, where practical, a DB check.

---

# 12. Duplicate signal protection

Prevent duplicate persisted signals for the same deterministic analysis setup.

Use a unique constraint conceptually equivalent to:

```text
(symbol,
 timeframe,
 analysis_open_time,
 strategy_version,
 risk_version)
```

Because `feature_version` also defines the analysis contract, include it if that
is cleaner:

```text
(symbol,
 timeframe,
 analysis_open_time,
 strategy_version,
 feature_version,
 risk_version)
```

Use the latter preferred form.

The intent:

Repeated processing of the exact same closed candle under the same versioned
pipeline must not create two trade signals.

Creation behavior:

- if the same unique key already exists **and persisted payload is equivalent**,
  treat it as an idempotent retry and return the existing signal;
- if the same unique key exists but material signal fields differ, raise a typed
  persistence conflict instead of silently overwriting.

Never use "last write wins" for a versioned deterministic signal.

---

# 13. Signal creation must be atomic

Creating a directional signal must atomically create:

1. the `signals` row
2. the first immutable event:

```text
SIGNAL_CREATED
```

If a generation run is being recorded in the same operation, it should also be
in the same transaction.

Never allow:

```text
signals row committed
but SIGNAL_CREATED event missing
```

or the reverse.

Use one DB transaction.

---

# 14. Initial signal status

Every newly persisted accepted BUY/SELL signal starts:

```text
status = ACTIVE
closed_at = NULL
```

Initial event:

```text
event_type = SIGNAL_CREATED
occurred_at = generated_at
price = entry
```

This event is part of durable audit history.

---

# 15. `signal_events` table

Required columns:

```text
id UUID PRIMARY KEY
signal_id UUID NOT NULL REFERENCES signals(id)

event_type
price NUMERIC NULL
occurred_at TIMESTAMPTZ NOT NULL
metadata JSONB NOT NULL DEFAULT '{}'

created_at TIMESTAMPTZ NOT NULL
```

Allowed event types for Phase 6:

```text
SIGNAL_CREATED
TP1_HIT
TP2_HIT
TP3_HIT
SL_HIT
EXPIRED
INVALIDATED
CANCELLED
```

Do not add future event taxonomy without need.

Events are append-oriented audit records.

Do not expose an event update operation.

Do not expose an event delete operation.

---

# 16. Signal-event duplicate protection

For this lifecycle, each event type can occur at most once per signal.

Use a unique constraint:

```text
UNIQUE(signal_id, event_type)
```

Duplicate event behavior:

### Exact retry

If the event already exists and the retry payload is semantically equivalent:

```text
same event_type
same occurred_at
same price
same metadata
```

return the existing event/result without inserting another row.

### Conflicting retry

If the event_type already exists but payload differs:

```text
raise PersistenceConflict
```

Do not silently accept conflicting historical facts.

This is the Phase 6 exit criterion:

```text
duplicate events are safely handled
```

---

# 17. Append-only event protection

Audit history must not be rewritten.

Prefer a PostgreSQL-level guard preventing:

```text
UPDATE signal_events
DELETE signal_events
```

after insertion.

A small PostgreSQL trigger is acceptable and encouraged if implemented cleanly.

Example concept:

```text
BEFORE UPDATE OR DELETE
-> raise exception
```

Do not block INSERT.

If you choose not to use a trigger, explain how DB-level immutability is still
protected. Application-only "we never call update" is weaker and requires
explicit justification.

Add integration tests proving persisted events cannot be updated/deleted through
ordinary SQL if the trigger approach is used.

---

# 18. Signal lifecycle statuses

Allowed primary status values:

```text
ACTIVE
TP1_HIT
TP2_HIT
TP3_HIT
SL_HIT
EXPIRED
INVALIDATED
CANCELLED
```

Interpretation:

```text
ACTIVE      = accepted signal, no target reached yet
TP1_HIT     = TP1 recorded; signal may continue
TP2_HIT     = TP1 and TP2 recorded; signal may continue
TP3_HIT     = final target reached; terminal
SL_HIT      = stop reached; terminal
EXPIRED     = time barrier reached before further terminal outcome; terminal
INVALIDATED = externally/domain-invalidated signal; terminal
CANCELLED   = explicitly cancelled; terminal
```

Do not compute these from candles in Phase 6.

They are recorded facts supplied to the persistence lifecycle service.

---

# 19. Allowed lifecycle transitions

Freeze this Phase 6 transition graph:

```text
ACTIVE
  -> TP1_HIT
  -> SL_HIT
  -> EXPIRED
  -> INVALIDATED
  -> CANCELLED

TP1_HIT
  -> TP2_HIT
  -> SL_HIT
  -> EXPIRED
  -> INVALIDATED
  -> CANCELLED

TP2_HIT
  -> TP3_HIT
  -> SL_HIT
  -> EXPIRED
  -> INVALIDATED
  -> CANCELLED
```

Terminal:

```text
TP3_HIT
SL_HIT
EXPIRED
INVALIDATED
CANCELLED
```

No transitions out of a terminal state.

Do not allow:

```text
ACTIVE -> TP2_HIT
ACTIVE -> TP3_HIT
TP1_HIT -> TP3_HIT
```

A future outcome evaluator that observes TP3 in a candle must record the
logically crossed target events in order:

```text
TP1_HIT
TP2_HIT
TP3_HIT
```

Phase 6 itself does not inspect the candle.

---

# 20. TP then SL is allowed

The lifecycle must preserve honest partial-target history.

These transitions are valid:

```text
TP1_HIT -> SL_HIT
TP2_HIT -> SL_HIT
```

The event history then shows that targets were reached before the stop.

Do not rewrite the old target event when a later stop happens.

This is important for later evaluation of exit policies.

---

# 21. Terminal closed_at

Set:

```text
closed_at = occurred_at
```

when recording:

```text
TP3_HIT
SL_HIT
EXPIRED
INVALIDATED
CANCELLED
```

Keep:

```text
closed_at = NULL
```

for:

```text
ACTIVE
TP1_HIT
TP2_HIT
```

Do not set closed_at on `SIGNAL_CREATED`.

---

# 22. Event occurrence ordering

For a new lifecycle event:

```text
occurred_at >= generated_at
```

and:

```text
occurred_at >= latest existing event.occurred_at
```

Reject events that move historical time backwards.

For target/stop events:

```text
occurred_at <= expires_at
```

For:

```text
EXPIRED
```

require:

```text
occurred_at >= expires_at
```

This validates temporal consistency only.

It does not inspect market data.

---

# 23. Event price policy

`price` is:

- Decimal
- finite
- strictly positive when supplied

Require a price for:

```text
TP1_HIT
TP2_HIT
TP3_HIT
SL_HIT
```

Allow `price = NULL` for:

```text
EXPIRED
INVALIDATED
CANCELLED
```

`SIGNAL_CREATED` uses:

```text
price = signal.entry
```

Do not require event price to equal theoretical target exactly.

Later Phase 7 may choose a barrier/reference price, and live systems may have
gaps or execution semantics.

Phase 6 stores the fact supplied by the outcome layer.

---

# 24. Concurrency safety

Lifecycle updates must be safe under concurrent workers.

Inside one transaction:

1. lock the signal row:

```sql
SELECT ... FOR UPDATE
```

2. inspect current status/events
3. validate transition
4. insert event
5. update signal status/closed_at
6. commit

Do not implement:

```text
read status
commit
later insert/update
```

across separate transactions.

Add an integration test demonstrating that two concurrent attempts to record the
same event cannot create duplicates or corrupt status.

The exact concurrent-test mechanics may be simple, but use real PostgreSQL.

---

# 25. `generation_runs` table

Required columns:

```text
id UUID PRIMARY KEY

provider
market
symbol
timeframe

data_as_of

strategy_version
feature_version
risk_version

result
error_code

duration_ms

signal_id UUID NULL REFERENCES signals(id)

created_at
```

Allowed `result` values:

```text
SIGNAL
NO_TRADE
ERROR
```

Rules:

### SIGNAL

```text
signal_id NOT NULL
error_code NULL
```

### NO_TRADE

```text
signal_id NULL
error_code NULL
```

### ERROR

```text
signal_id NULL
error_code NOT NULL
```

Use DB/service validation.

Do not store:
- secrets
- API keys
- raw authorization headers
- stack traces
- full HTTP headers

`error_code` must be a small machine-readable code, not a secret-bearing error
dump.

---

# 26. Generation result persistence service

Create one coherent application service for a completed deterministic
generation result.

A recommended API shape:

```python
persist_generation_result(
    *,
    signal_decision: SignalDecision,
    risk_decision: RiskDecision,
    analysis_candle: Candle,
    generated_at: datetime,
    duration_ms: int,
) -> PersistedGenerationResult
```

Required behavior:

### Accepted BUY/SELL

One transaction:

```text
insert generation_run result=SIGNAL
insert/reuse idempotent signal
insert/reuse SIGNAL_CREATED
link generation_run.signal_id
commit
```

### Final NO_TRADE

```text
insert generation_run result=NO_TRADE
do not insert signals row
do not insert signal_events row
```

The input objects must be strictly aligned/version compatible.

Do not persist an accepted signal if the Phase 4/5 objects disagree.

If this exact shape becomes awkward after inspecting the codebase, use an
equivalently simple service contract and document it.

---

# 27. Generation error audit

Provide a small explicit function for an orchestration layer to record a failed
generation attempt without fabricating a SignalDecision.

Example:

```python
record_generation_error(
    *,
    symbol,
    timeframe,
    data_as_of,
    strategy_version,
    feature_version,
    risk_version,
    error_code,
    duration_ms,
) -> GenerationRunRecord
```

Requirements:

- canonical symbol/timeframe
- timezone-aware UTC data_as_of
- non-empty safe machine-readable `error_code`
- duration >= 0
- no raw exception dump
- no signal row/event

Do not build retry logic here.

---

# 28. generated_at / created_at distinction

Keep these separate.

```text
generated_at
```

is domain data supplied by the generation/orchestration layer.

```text
created_at / updated_at
```

are database audit timestamps.

Do not replace `generated_at` with database NOW.

Require `generated_at` to be timezone-aware UTC.

For accepted signal persistence:

```text
generated_at >= market_data_as_of
generated_at < expires_at
```

Reject impossible timestamp relationships.

---

# 29. market_data_as_of

For persisted directional signals:

```text
market_data_as_of = analysis_candle.close_time
```

Do not let the caller provide a contradictory value.

For generation runs based on a completed pipeline use the same:

```text
data_as_of = analysis_candle.close_time
```

This is the authoritative closed market-data timestamp.

---

# 30. Persistence domain records

Return typed immutable domain/read models from persistence.

At minimum:

```text
SignalRecord
SignalEventRecord
GenerationRunRecord
```

They should expose:
- UUID IDs
- Decimal price values
- timezone-aware UTC datetimes
- typed status/direction where useful

Do not leak raw SQLAlchemy Row objects throughout the application.

Keep mapping code small.

---

# 31. Retrieval requirements

Implement internal retrieval for:

```python
get_signal(signal_id)
get_signal_events(signal_id)
list_signals(...)
```

`list_signals` must support honest filters useful for future Riwayat:

```text
symbol
timeframe
side
status
```

Use bounded pagination.

A simple initial contract is sufficient:

```text
limit default 50
limit max 200
```

Use stable ordering:

```text
generated_at DESC, id DESC
```

Cursor pagination is preferred if compact.
Offset pagination is acceptable for Phase 6 if documented and bounded.

Do not create a complex search DSL.

---

# 32. Honest history rule

Retrieval must never hide losing or terminal records.

Do not implement a query named:

```text
profitable_signals
winning_signals_only
```

as the primary history view.

Normal list/history returns all matching statuses unless explicitly filtered.

Supported statuses include:

```text
ACTIVE
TP1_HIT
TP2_HIT
TP3_HIT
SL_HIT
EXPIRED
INVALIDATED
CANCELLED
```

This is important for later honest performance evaluation.

---

# 33. No public write endpoints in Phase 6

Do not expose HTTP endpoints that allow an arbitrary client to:

```text
create a signal
mark TP hit
mark SL hit
cancel another user's signal
```

Phase 6 is internal persistence infrastructure.

A public read API is also **not required** in this phase.

The future product/API orchestration layer can expose appropriate endpoints when
authentication/authorization and frontend integration exist.

Test persistence at the service/repository layer.

Do not expand Phase 6 into auth.

---

# 34. Persistence error hierarchy

Create a small typed hierarchy, for example:

```text
PersistenceError
PersistenceConfigurationError
PersistenceInputError
PersistenceNotFound
PersistenceConflict
InvalidLifecycleTransition
```

Use:

### PersistenceConfigurationError
DATABASE_URL missing/invalid for a DB operation.

### PersistenceInputError
bad non-DB domain input.

### PersistenceNotFound
signal ID does not exist.

### PersistenceConflict
same deterministic identity/event but conflicting payload.

### InvalidLifecycleTransition
event is not allowed from current state.

Do not expose raw psycopg/SQLAlchemy exceptions as the normal domain API.

Preserve exception chaining internally.

---

# 35. DATABASE_URL behavior

Existing:

```python
Settings.require_database_url()
```

already provides a clear missing-config failure mode.

Reuse it.

Do not make application import fail merely because `DATABASE_URL` is unset.

Current `/health` must remain independent and not falsely claim database
health.

DB operations may fail clearly when persistence is called without config.

Do not turn `GET /health` into a DB health check in Phase 6.

---

# 36. DB connection policy

Use:
- one configured SQLAlchemy Engine
- connection pool defaults or conservative small defaults
- `pool_pre_ping=True` if useful

Do not create a new engine for every repository call.

Avoid global connection creation at import time.

A lazy cached engine keyed to current configured DATABASE_URL is acceptable.

Tests must be able to inject/use the test database cleanly.

Do not log the full connection URL if it contains credentials.

---

# 37. Alembic config and secrets

Alembic should obtain the URL through application/settings/environment config.

Do not hardcode passwords into:

```text
alembic.ini
env.py
migration files
```

`alembic.ini` may contain a harmless placeholder if necessary, but runtime
migration config must use `DATABASE_URL`.

`.env.example` can keep a documented non-secret example.

---

# 38. PostgreSQL CI service

Phase 6 integration tests require PostgreSQL.

Update the engine CI job to start a PostgreSQL service, preferably PostgreSQL
16.

Example concept:

```yaml
services:
  postgres:
    image: postgres:16
    env:
      POSTGRES_USER: postgres
      POSTGRES_PASSWORD: postgres
      POSTGRES_DB: vsignal_test
```

Set a CI-only test URL such as:

```text
postgresql+psycopg://postgres:postgres@localhost:<mapped-port>/vsignal_test
```

Use service health checks.

Do not commit production credentials.

The CI password is disposable localhost CI test data only.

Web CI should remain behaviorally unchanged.

---

# 39. Test isolation

PostgreSQL integration tests must not depend on execution order.

Use one of these simple patterns:

- transaction rollback per test where compatible, or
- truncate Phase 6 tables between tests, or
- isolated schema/database per test module

Keep it understandable.

Migration tests may need their own clean database/schema.

Do not make normal tests talk to external hosted databases.

---

# 40. Unit tests without DB

Lifecycle transition logic should be factored enough that core rules can be
unit-tested without requiring PostgreSQL for every case.

Unit test:

- allowed transitions
- rejected transitions
- terminal state behavior
- event price requirements
- UTC validation
- generation result input alignment
- duplicate-payload equivalence comparison

But also keep real PostgreSQL integration tests for transactional correctness.

Do not move all domain truth into SQL only.

---

# 41. Required migration/schema tests

Test at minimum:

- `alembic upgrade head` from empty PostgreSQL succeeds
- all 3 Phase 6 tables exist
- expected columns exist
- UUID PKs
- NUMERIC prices round-trip as Decimal
- JSONB audit fields round-trip
- timestamptz round-trip UTC
- important unique/check constraints work
- signal event append-only protection works if implemented
- downgrade/upgrade round trip if practical

---

# 42. Required signal creation tests

Accepted BUY:

- creates generation run
- creates signal
- creates exactly one SIGNAL_CREATED event
- status ACTIVE
- `closed_at is None`
- exact Decimal entry/SL/TP
- versions persisted
- style persisted
- expires_at persisted
- signal strength persisted
- confidence NULL
- contributions/reasons preserved
- `market_data_as_of == analysis_candle.close_time`

Mirror accepted SELL.

---

# 43. Required NO_TRADE tests

Test at least:

- Phase 4 weak-score NO_TRADE
- Phase 5 ATR_TOO_SMALL NO_TRADE
- Phase 5 STOP_TOO_WIDE NO_TRADE

Expected:

```text
generation_runs row exists with result=NO_TRADE
signals row not created
signal_events row not created
```

Do not pretend rejected trades are active signals.

---

# 44. Required duplicate signal tests

Call accepted-signal persistence twice with equivalent deterministic inputs.

Expected:

```text
one signals row
one SIGNAL_CREATED event
```

The second call returns/reuses the existing signal.

If you alter a material field while keeping the same deterministic unique
identity, expect:

```text
PersistenceConflict
```

Do not overwrite.

---

# 45. Required lifecycle tests

For one signal test:

```text
ACTIVE
-> TP1_HIT
-> TP2_HIT
-> TP3_HIT
```

Verify:
- events preserved in order
- statuses update
- `closed_at` only set on TP3
- historical events remain queryable

Test:

```text
ACTIVE -> SL_HIT
```

Test:

```text
ACTIVE -> TP1_HIT -> SL_HIT
```

Test:

```text
ACTIVE -> TP1_HIT -> TP2_HIT -> SL_HIT
```

Test terminal:

```text
SL_HIT -> any new non-duplicate event
```

is rejected.

Test invalid skips:

```text
ACTIVE -> TP2_HIT
ACTIVE -> TP3_HIT
TP1_HIT -> TP3_HIT
```

rejected.

---

# 46. Required duplicate event tests

Exact duplicate:

```text
record TP1_HIT
record same TP1_HIT same payload again
```

Expected:
- one DB event
- same returned event
- status unchanged after retry
- no error

Conflicting duplicate:

```text
same TP1_HIT
different occurred_at / price / metadata
```

Expected:

```text
PersistenceConflict
```

Test under real PostgreSQL.

---

# 47. Required temporal event tests

Test:

- event before `generated_at` rejected
- event time earlier than latest event rejected
- TP/SL after `expires_at` rejected
- EXPIRED before `expires_at` rejected
- EXPIRED exactly at `expires_at` allowed
- events use timezone-aware UTC
- naive/non-UTC timestamps rejected

Do not inspect candle highs/lows.

---

# 48. Required concurrent duplicate test

Using two independent database connections/transactions/workers, attempt to
record the same valid lifecycle event concurrently.

Acceptance:

- no duplicate signal events
- no invalid final status
- one canonical event wins
- retry/conflict behavior is deterministic
- no deadlock left hanging

Keep the test bounded with timeouts if necessary.

Do not build a distributed-lock system.

PostgreSQL row lock + unique constraint is sufficient.

---

# 49. Required retrieval tests

Test:

- `get_signal`
- not-found
- event ordering
- list all history
- filter by symbol
- timeframe
- side
- status
- bounded limit
- stable newest-first order

Ensure a `SL_HIT` record appears in unfiltered history.

No cherry-picking.

---

# 50. Required generation error tests

Record:

```text
result=ERROR
error_code="MARKET_DATA_UNAVAILABLE"
```

Expected:
- run persisted
- signal_id NULL
- no signal
- no signal events
- raw error/secret not stored

Reject:
- empty error_code
- negative duration
- naive timestamp
- unsupported symbol/timeframe

---

# 51. Generation run indexes

Add sensible indexes for operational audit queries:

```text
generation_runs(created_at)
generation_runs(symbol, timeframe, created_at)
```

Signals indexes:

```text
signals(generated_at)
signals(symbol, timeframe, generated_at)
signals(status, generated_at)
```

Events:

```text
signal_events(signal_id, occurred_at)
```

Do not over-index every column.

---

# 52. No update/delete for signal history

Phase 6 should not expose normal service functions to:

```text
delete_signal()
delete_event()
edit_signal_price()
change_old_event()
```

Signal current lifecycle fields:

```text
status
closed_at
updated_at
```

are mutable through the controlled lifecycle transition transaction.

Authoritative original analysis/trade-plan fields are not overwritten after
creation.

Do not implement arbitrary signal patch/update.

---

# 53. PostgreSQL foreign-key behavior

Use:

```text
signal_events.signal_id -> signals.id
```

Prefer:

```text
ON DELETE RESTRICT
```

or equivalent no-delete semantics.

For:

```text
generation_runs.signal_id
```

use a nullable FK.

Do not use cascading delete that erases signal audit history.

---

# 54. Generation run relationship and idempotency

Generation runs are attempt-level operational audit records, so multiple runs
for the same candle may legitimately exist.

Do not put the deterministic signal unique constraint onto generation runs.

The durable **signal** is de-duplicated.
Generation attempts may be multiple.

For an accepted retry that finds the same existing signal, the new
`generation_runs` row may link to the same signal.

Document this explicitly.

---

# 55. Contribution/reason persistence

Persist Phase 4 audit fields faithfully.

`contributions` JSONB should preserve deterministic ordered contribution data.

JSON array ordering must survive round trip.

Persist:

```text
quality_reasons
risk_reasons
```

as arrays.

Do not regenerate audit reasons from current code when retrieving an old row.

Historical records must reflect what was produced at generation time.

---

# 56. Persisted status is not predictive confidence

`signal_strength` remains deterministic Phase 4 strength.

`confidence` remains database NULL.

Do not fill confidence from:
- score
- target status
- win/loss history
- Gemini
- heuristics

Calibrated confidence remains Phase 13.

---

# 57. Schema documentation

Create:

`docs/PERSISTENCE_SPEC.md`

Document:

- dependency stack
- migration strategy
- table schemas
- DB column types
- constraints
- indexes
- Decimal policy
- UTC policy
- accepted-signal persistence rule
- NO_TRADE audit via generation_runs
- duplicate signal identity
- signal lifecycle transition graph
- event append-only policy
- duplicate event semantics
- concurrent update transaction policy
- retrieval ordering/filtering
- Phase 6 / Phase 7 boundary

Keep it authoritative and precise.

---

# 58. Other documentation updates

Update only where Phase 6 changes truth:

- `CURRENT_PHASE.md`
- `README.md`
- `docs/ROADMAP.md`
- `docs/ARCHITECTURE.md`
- `docs/DEVELOPMENT.md`
- `docs/TESTING_STRATEGY.md`
- `docs/DECISIONS.md`
- `.env.example` only if its DB example needs updating

Do not alter:
- Gemini-first decision
- Phase 7 backtest formulas
- Phase 11–13 ML design

Do not create `MODEL_CARD.md`.

---

# 59. Package layout

Keep it compact.

Recommended:

```text
services/engine/app/persistence/
├── __init__.py
├── db.py
├── errors.py
├── models.py
├── schema.py
├── repository.py
├── lifecycle.py
└── service.py
```

Use fewer files if cleaner.

Migration:

```text
services/engine/alembic.ini
services/engine/alembic/
├── env.py
├── script.py.mako
└── versions/
    └── <phase6_initial>.py
```

Do not create:
- generic DAO framework
- unit-of-work framework
- CQRS
- event bus
- message broker
- outbox
- microservice split

---

# 60. Typed lifecycle enums

Use small `StrEnum` values or equivalent for:

```text
SignalStatus
SignalEventType
GenerationResult
```

Persist stable uppercase string values.

Avoid PostgreSQL ENUM types unless there is a strong reason; text +
CHECK constraints are easier to migrate while still protecting values.

---

# 61. UUID policy

Use UUID primary keys.

Generate IDs in application code with:

```python
uuid.uuid4()
```

or PostgreSQL UUID defaults if chosen consistently.

Do not depend on a PostgreSQL extension merely to generate UUIDs unless needed.

Typed read models should use Python `UUID`.

---

# 62. created_at / updated_at

Prefer DB-side:

```text
CURRENT_TIMESTAMP
```

for audit timestamps.

For `signals.updated_at`, ensure lifecycle updates actually refresh it.

Do not use updated_at to infer event occurrence time.

Event facts use `occurred_at`.

---

# 63. Test database safety

Never run integration tests against an arbitrary production-looking URL.

Add a guard such as requiring:

```text
VSIGNAL_TEST_DATABASE_URL
```

for destructive integration-test reset/truncation operations.

CI sets this explicitly.

If only `DATABASE_URL` is available, do not automatically truncate it unless it
is clearly recognized as a test database.

Prefer:

```text
VSIGNAL_TEST_DATABASE_URL
```

for tests.

Production application continues using:

```text
DATABASE_URL
```

Document the distinction.

---

# 64. Migration URL

Migration CLI for normal application environments may use:

```text
DATABASE_URL
```

Tests may override Alembic configuration with:

```text
VSIGNAL_TEST_DATABASE_URL
```

through test code.

Do not add `VSIGNAL_TEST_DATABASE_URL` to production application settings unless
needed outside tests.

A test helper may read it directly from environment.

---

# 65. Local development

Update `docs/DEVELOPMENT.md` with a minimal local PostgreSQL example.

A small Docker command / compose file is acceptable.

Do not introduce a full container orchestration setup.

If adding a compose file, keep it development-only and only PostgreSQL.

Do not Dockerize the whole application in Phase 6.

---

# 66. CI preservation

Existing tests from Phases 1–5 must remain green.

Current baseline before Phase 6:

```text
460 engine tests
```

Phase 6 must not alter:
- market-data math
- feature math
- signal scoring
- risk math
- expiry math

Web should remain untouched except CI service configuration if workflow layout
requires editing the same workflow.

---

# 67. Required acceptance criteria

Phase 6 passes only when all are true.

## Phase status
- Phase 5 DONE
- Phase 6 REVIEW_PENDING
- Phase 7 LOCKED

## PostgreSQL
- DATABASE_URL activated only for persistence operations
- migration system works
- real PostgreSQL integration tests

## Tables
- signals
- signal_events
- generation_runs
- no future tables

## Precision
- prices NUMERIC/Decimal
- no float DB boundary
- exact round-trip

## Time
- timestamptz
- UTC input validation
- lifecycle chronology validation

## Signal creation
- accepted BUY/SELL persisted
- initial ACTIVE
- SIGNAL_CREATED atomically
- NO_TRADE not added to signals
- NO_TRADE generation run retained

## Duplicate signals
- deterministic unique identity
- equivalent retry reuses
- conflicting payload rejects

## Lifecycle
- exact transition graph
- terminal states locked
- TP->SL histories allowed
- closed_at correct

## Events
- append-oriented
- unique per signal/event type
- exact duplicate retry idempotent
- conflicting duplicate rejects
- immutable event history

## Concurrency
- row lock/transaction
- concurrent duplicate test passes

## Generation runs
- SIGNAL / NO_TRADE / ERROR
- safe error_code
- no secrets
- signal linkage

## Retrieval
- get
- events
- filtered list
- bounded stable ordering
- losses not hidden

## Scope
- no future candle evaluation
- no backtesting
- no trading costs
- no ML
- no Gemini
- no Phase 7+

## Quality
- ruff passes
- pytest passes
- migration tests pass
- GitHub CI passes

---

# 68. Local validation

Run at minimum:

```bash
./.venv/bin/ruff check .
./.venv/bin/pytest -q
```

Run migrations against a disposable PostgreSQL test DB:

```bash
alembic upgrade head
```

and verify schema.

Run a compact smoke sequence:

```text
persist BUY
-> ACTIVE
-> TP1_HIT
-> TP2_HIT
-> SL_HIT
-> retrieve event history

persist same event retry
-> no duplicate

persist conflicting duplicate
-> conflict

persist NO_TRADE
-> generation_runs only
```

Print only compact IDs/status/counts.
Do not dump credentials.

---

# 69. Focused self-review

Before commit manually inspect:

- migrations only create Phase 6 tables
- no float price columns
- no arbitrary Numeric scale
- timestamptz everywhere appropriate
- no naive datetime acceptance
- duplicate signal unique key
- signal creation/event transaction atomic
- event unique constraint
- append-only protection
- row-level lock for lifecycle writes
- transition graph exact
- TP1/TP2 then SL allowed
- terminal transitions rejected
- closed_at correct
- exact duplicate event semantics
- NO_TRADE not in signals
- generation_runs does retain NO_TRADE
- no secrets/logged DATABASE_URL
- no Phase 7 candle evaluation

---

# 70. Commit and push

After all acceptance checks:

1. inspect `git status`
2. inspect full `git diff`
3. ensure no DB credentials
4. ensure no generated local DB files
5. ensure only Phase 6 scope
6. commit

Preferred commit:

```text
feat: implement VSignal phase 6 persistence
```

Push to:

```text
origin/main
```

Do not amend accepted earlier commits.
Do not force push.

Verify GitHub Actions after push.

---

# 71. Required final report

Return exactly:

# VSignal Phase 6 Report

## Status
PASS / FAIL / BLOCKED

## Implemented
Concise description.

## Files
Relevant files.

## Persistence stack
- SQLAlchemy version
- psycopg version
- Alembic version
- PostgreSQL CI version

## Schema
Describe:
- signals
- signal_events
- generation_runs
- key constraints
- indexes
- Decimal types
- timestamptz policy

## Signal persistence
Report:
- accepted BUY/SELL behavior
- NO_TRADE behavior
- duplicate signal behavior
- atomic SIGNAL_CREATED behavior

## Lifecycle
Report:
- transition graph
- terminal states
- TP->SL behavior
- closed_at behavior
- duplicate event behavior
- append-only behavior
- concurrency behavior

## Generation runs
Report SIGNAL / NO_TRADE / ERROR behavior.

## Retrieval
Report filters/order/pagination.

## Precision / UTC
Report Decimal and datetime round-trip tests.

## Migration validation
Report upgrade/downgrade/schema result.

## Tests
- ruff
- pytest total
- Phase 6 test count
- PostgreSQL integration count
- concurrency test
- previous 460 tests status

## Dependencies
List exact new dependencies.

## CI
GitHub Actions exact result.

## Git
- branch
- commit SHA
- commit message
- working tree

## GitHub
- repo
- push result

## Scope verification
Answer explicitly:

`Did you implement any Phase 7+ functionality?`

Expected:

`No.`

## Unresolved issues
Only real issues.

## Review handoff

End exactly with:

`Phase 6 is ready for external persistence/lifecycle review. Phase 7 remains locked until review approval.`

---

# 72. Final instruction

Do not continue into Phase 7.

Phase 6 stores auditable facts.

It must **not** decide those facts by looking into future market data.

The division is:

```text
Phase 6:
store signal + lifecycle facts safely

Phase 7:
replay future candles and determine which lifecycle facts occurred
```

Keep that boundary strict.
