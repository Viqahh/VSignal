# VSignal Persistence Specification

Authoritative reference for the Phase 6 persistence layer
(`services/engine/app/persistence/`, `services/engine/alembic/`). Product source
of truth: [`RESEARCH_AND_SYSTEM_SPEC.md`](RESEARCH_AND_SYSTEM_SPEC.md) §14, §23.

Phase 6 stores **facts**: an accepted directional signal, its append-oriented
lifecycle events, and attempt-level generation runs. It never reads market data
after generation and never decides which barrier was hit — that is Phase 7.

Phase 7 adds one migration (`0002_phase7_backtest_runs`) and one table
(`backtest_runs`, a metrics summary); it does not change any Phase 6 table and
never writes simulated trades into `signals` / `signal_events` /
`generation_runs`. See "`backtest_runs`" below and
[`BACKTEST_METHOD.md`](BACKTEST_METHOD.md).

## Dependency stack

| Purpose | Package | Range |
|---|---|---|
| ORM / Core | `sqlalchemy` | `>=2.0,<3.0` (synchronous) |
| Driver | `psycopg[binary]` | `>=3.2,<4.0` |
| Migrations | `alembic` | `>=1.13,<2.0` |

PostgreSQL only (16+ in CI; developed on 18). No async SQLAlchemy, asyncpg,
Redis, or queues. SQLAlchemy **Core** table definitions + hand-written Alembic
migrations — no generic repository / DAO / unit-of-work framework.

## Migration strategy

- `alembic.ini` holds only a non-secret placeholder URL. `alembic/env.py`
  resolves the real URL from an explicitly set `sqlalchemy.url` (tests) or the
  `DATABASE_URL` environment variable, normalised to the `postgresql+psycopg`
  driver. No secret in any migration file.
- `0001_phase6_initial` creates exactly `signals`, `signal_events`,
  `generation_runs` (plus indexes and the append-only trigger). It is a **frozen
  baseline** from Phase 7 onward — never edited; a dedicated test asserts its
  git diff is empty.
- `0002_phase7_backtest_runs` (`down_revision = "0001_phase6_initial"`) adds
  **only** `backtest_runs`. No Phase 6 table semantics change.
- `alembic upgrade head` works from an empty database; `downgrade base` removes
  only Phase 6 objects (trigger, function, three tables); `downgrade
  0001_phase6_initial` removes only `backtest_runs` and leaves every Phase 6
  table intact; both round trips are tested.
- `Base.metadata.create_all()` is **not** the production mechanism. Tests always
  exercise Alembic.

## Numeric / Decimal policy

Price columns — `analysis_price`, `entry`, `stop_loss`, `tp1`, `tp2`, `tp3`,
`confidence`, and `signal_events.price` — are PostgreSQL `NUMERIC` **with no
precision or scale**, mapped to SQLAlchemy `Numeric(asdecimal=True)`. Values
round-trip `Decimal → NUMERIC → Decimal` exactly, with no binary-float
conversion and no UI / tick-size rounding. `confidence` is always `NULL`.

## UTC timestamp policy

All domain timestamps are `TIMESTAMP WITH TIME ZONE`. The application boundary
**requires** timezone-aware UTC datetimes — `generated_at`, `data_as_of`,
`analysis_open_time`, `occurred_at`, and the analysis candle's `open_time` /
`close_time` are validated (`utcoffset() == timedelta(0)`); naive or non-UTC
values raise `PersistenceInputError`. Read models normalise every datetime to
UTC. `created_at` / `updated_at` are DB audit timestamps (`now()` /
lifecycle-refreshed) and are **not** used to infer event time — event facts use
`occurred_at`.

## `signals`

Compact durable record of an **accepted** directional plan. Frozen values:
`signal_schema_version = 'vsignal-signal-v1'`, `market = 'CRYPTO'`,
`provider = 'BINANCE'`.

Columns: `id` (UUID PK, generated in app code), `signal_schema_version`,
`market`, `provider`, `symbol`, `timeframe`, `style`, `side`,
`analysis_open_time`, `analysis_price`, `entry`, `stop_loss`, `tp1`, `tp2`,
`tp3`, `raw_score`, `technical_score`, `signal_strength`, `confidence` (NULL),
`strategy_version`, `feature_version`, `risk_version`, `generated_at`,
`market_data_as_of`, `expires_at` (NOT NULL), `closed_at` (NULL until terminal),
`status`, `contributions` / `quality_reasons` / `risk_reasons` (JSONB),
`generation_run_id` (nullable UUID, informational), `created_at`, `updated_at`.

Speculative future fields (`ml_model_version`, `llm_model`, `prompt_version`,
`summary`, `invalidation`) are **not** added — they belong to their own phases.

### CHECK constraints (named `ck_signals_*`)

- `market = 'CRYPTO'`, `provider = 'BINANCE'`,
  `signal_schema_version = 'vsignal-signal-v1'`
- `side IN ('BUY','SELL')`, `style IN ('SCALPING','DAY_TRADE','SWING')`,
  `timeframe IN ('M15','H1','H4')`
- `status IN` the eight lifecycle values
- `signal_strength` NULL or `0..100`; `raw_score` / `technical_score` NULL or
  `-8..8`
- `entry/stop_loss/tp1/tp2/tp3 > 0`
- **trade-level ordering**: BUY `stop_loss < entry < tp1 < tp2 < tp3`;
  SELL `tp3 < tp2 < tp1 < entry < stop_loss`
- **closed_at vs status**: NULL for `ACTIVE`/`TP1_HIT`/`TP2_HIT`; NOT NULL for
  the five terminal statuses
- **timestamp ordering**: `generated_at >= market_data_as_of` and
  `generated_at < expires_at`

### Duplicate-signal identity

Unique index `uq_signals_identity` on
`(symbol, timeframe, analysis_open_time, strategy_version, feature_version,
risk_version)`. Re-processing the exact same closed candle under the same
versioned pipeline must not create two trade signals. On creation:

- unique key absent → insert (`ON CONFLICT DO NOTHING`) + `SIGNAL_CREATED` event
  + a `generation_runs` row, one transaction;
- unique key present, **material payload equivalent** → idempotent reuse: return
  the existing signal, add a fresh `generation_runs` row linked to it, add no
  event;
- unique key present, payload differs → `PersistenceConflict` (never
  "last write wins").

The **material payload** is: `side`, `style`, all prices (`analysis_price`,
`entry`, `stop_loss`, `tp1`/`tp2`/`tp3`), `raw_score`, `technical_score`,
`signal_strength`, `generated_at`, `market_data_as_of`, `expires_at`, **and the
stored audit payload** — `contributions`, `quality_reasons`, `risk_reasons`.
Audit comparison is **order-sensitive and element-exact**: a reordered
`contributions` list, a changed `{rule_id, score}`, or any change to the reason
lists under the same deterministic identity is a `PersistenceConflict`, and the
original row is never overwritten.

### Indexes

`ix_signals_generated_at`, `ix_signals_symbol_timeframe_generated_at`,
`ix_signals_status_generated_at`.

### What becomes a row

Only `risk.direction ∈ {BUY, SELL}` with `entry`, `stop`, three targets, and
`expires_at`. A final `NO_TRADE` (upstream weak score, `ATR_TOO_SMALL`,
`STOP_TOO_WIDE`) creates **no** `signals` row and **no** `signal_events` row —
it is audited only via `generation_runs`. Tracking every loss means never
deleting or hiding a losing *directional* signal; it does not mean representing
`NO_TRADE` as a trade row.

**Accepted-plan coherence** — before a durable write, an accepted plan must
satisfy (else `PersistenceInputError`, nothing written):

- `risk.direction == signal.direction` and `risk.direction == risk.candidate_direction`
- `risk.risk_reasons == ()`
- `risk.style == TIMEFRAME_STYLE[timeframe]`
- `risk.horizon_bars == TIMEFRAME_HORIZON_BARS[timeframe]`
- `risk.expires_at == analysis_candle.close_time + horizon_bars * TIMEFRAME_SECONDS[timeframe]`

These reuse the frozen Phase 5 mappings and the canonical timeframe duration;
persistence does **not** recompute stop / R / TP geometry.

## `signal_events`

Append-oriented audit records. Columns: `id` (UUID PK), `signal_id` (UUID NOT
NULL, FK → `signals.id` `ON DELETE RESTRICT`), `event_type`, `price` (NUMERIC
NULL), `occurred_at` (NOT NULL), `metadata` (JSONB NOT NULL DEFAULT `'{}'`),
`created_at`.

- CHECK `event_type IN` the eight event types; `price IS NULL OR price > 0`.
- Unique index `uq_signal_events_signal_id_event_type` — **each event type
  occurs at most once per signal**.
- Index `ix_signal_events_signal_id_occurred_at`.
- **Append-only at the database level**: a `BEFORE UPDATE OR DELETE` row trigger
  (`trg_signal_events_append_only` → `vsignal_signal_events_no_change()`) raises
  an exception. `INSERT` is not blocked. There is no service function to update
  or delete an event.

### Event types & price

`SIGNAL_CREATED` (written atomically with the signal; `price = signal.entry`);
`TP1_HIT` / `TP2_HIT` / `TP3_HIT` / `SL_HIT` (**price required**, positive
Decimal); `EXPIRED` / `INVALIDATED` / `CANCELLED` (`price` may be NULL).
`price` need not equal the theoretical target — Phase 7 / live systems supply
the observed reference.

### Duplicate-event semantics (Phase 6 exit criterion)

Recording an event that already exists for `(signal_id, event_type)`:

- **exact retry** — same `event_type`, `occurred_at`, `price`, `metadata` →
  return the existing event, insert nothing, status unchanged, no error;
- **conflicting retry** — any of those differ → `PersistenceConflict`.

## Lifecycle

`record_lifecycle_event(signal_id, event_type, occurred_at, price, metadata)`
runs one transaction: `SELECT … FOR UPDATE` on the signal row → duplicate check →
temporal check → transition check → insert event → update `status` /
`closed_at` / `updated_at`.

### Statuses

`ACTIVE`, `TP1_HIT`, `TP2_HIT`, `TP3_HIT`, `SL_HIT`, `EXPIRED`, `INVALIDATED`,
`CANCELLED`. New accepted signals start `ACTIVE` with `closed_at = NULL`.

### Transition graph (frozen)

```
ACTIVE  -> TP1_HIT | SL_HIT | EXPIRED | INVALIDATED | CANCELLED
TP1_HIT -> TP2_HIT | SL_HIT | EXPIRED | INVALIDATED | CANCELLED
TP2_HIT -> TP3_HIT | SL_HIT | EXPIRED | INVALIDATED | CANCELLED
```

The graph and the event→status map are module-level `MappingProxyType` objects
over `frozenset` values with no reachable backing dict — production code cannot
mutate the transition contract at runtime (item assignment, deletion, and
`frozenset.add` all raise). There is no lifecycle registry and no runtime
configuration.

Terminal (no transitions out): `TP3_HIT`, `SL_HIT`, `EXPIRED`, `INVALIDATED`,
`CANCELLED`. Skips such as `ACTIVE -> TP2_HIT`, `ACTIVE -> TP3_HIT`,
`TP1_HIT -> TP3_HIT` are rejected (`InvalidLifecycleTransition`). A future
evaluator that sees TP3 in a candle must record `TP1_HIT`, `TP2_HIT`, `TP3_HIT`
in order — Phase 6 does not inspect the candle.

`TP1_HIT -> SL_HIT` and `TP2_HIT -> SL_HIT` are **allowed**; the earlier target
events are never rewritten, so honest partial-target history is preserved.

### `closed_at`

Set to `occurred_at` when recording `TP3_HIT` / `SL_HIT` / `EXPIRED` /
`INVALIDATED` / `CANCELLED`; stays `NULL` for `ACTIVE` / `TP1_HIT` / `TP2_HIT`
and is never set on `SIGNAL_CREATED`.

### Temporal validation (no market-data inspection)

- `occurred_at >= generated_at`
- `occurred_at >= latest existing event.occurred_at` (no backwards time)
- `occurred_at <= expires_at` for `TP*_HIT` / `SL_HIT`
- `occurred_at >= expires_at` for `EXPIRED` (exactly at `expires_at` is allowed)
- `occurred_at` must be timezone-aware UTC

## Concurrency

Lifecycle updates are safe under concurrent workers: one transaction per call,
row lock first, then validate → insert → update → commit (never read-then-commit
across transactions). Two concurrent identical events → exactly one row, the
other returns idempotently. Two concurrent conflicting events → one wins, one
`PersistenceConflict`; the `(signal_id, event_type)` unique index is the
backstop. No distributed lock system.

## `generation_runs`

Attempt-level operational audit. Columns: `id` (UUID PK), `provider`, `market`,
`symbol`, `timeframe`, `data_as_of` (= `analysis_candle.close_time`),
`strategy_version`, `feature_version`, `risk_version`, `result`, `error_code`
(NULL unless ERROR), `duration_ms` (`>= 0`), `signal_id` (nullable FK →
`signals.id` `ON DELETE RESTRICT`), `created_at`.

`result` shape (CHECK `ck_generation_runs_result_shape`):

| result | signal_id | error_code |
|---|---|---|
| `SIGNAL` | NOT NULL | NULL |
| `NO_TRADE` | NULL | NULL |
| `ERROR` | NULL | NOT NULL |

`error_code` is a **stable machine-readable identifier**, enforced against
`^[A-Z][A-Z0-9_]{0,99}$` (SCREAMING_SNAKE_CASE, ASCII, ≤ 100 chars) — e.g.
`MARKET_DATA_UNAVAILABLE`, `PROVIDER_RATE_LIMITED`, `DATABASE_TIMEOUT`. Prose
(`provider timed out`), token-bearing strings (`timeout: Bearer abc123`),
`HTTP 500 /foo`, stack-trace fragments, lowercase, a leading digit, and hyphens
are all rejected (`PersistenceInputError`). The column is `VARCHAR(100)` as a
DB-level backstop. **No** secrets, API keys, authorization headers, stack
traces, or full HTTP headers are stored. Multiple runs for the same candle may
legitimately exist — the
deterministic unique constraint is on **signals**, not runs; an accepted retry
that finds the existing signal still writes a new run linked to that signal.
Indexes: `ix_generation_runs_created_at`,
`ix_generation_runs_symbol_timeframe_created_at`.

### `record_generation_error(...)`

Records a failed generation attempt (`result = ERROR`) with a canonical
symbol/timeframe, UTC `data_as_of`, a machine-readable `error_code` matching
`^[A-Z][A-Z0-9_]{0,99}$`, `duration_ms >= 0`, and no signal / event. No retry
logic.

## Retrieval

- `get_signal(id)` → `SignalRecord` or `PersistenceNotFound`
- `get_signal_events(id)` → ordered `[SignalEventRecord]`
  (`occurred_at ASC, created_at ASC`) or `PersistenceNotFound`
- `list_signals(symbol=, timeframe=, side=, status=, limit=50 (max 200),
  offset=0)` → `[SignalRecord]`, ordered `generated_at DESC, id DESC`

**Honest history**: there is no `profitable_signals` / `winning_signals_only`
view. Unfiltered `list_signals()` returns every matching status, including
`SL_HIT`, `EXPIRED`, `INVALIDATED`, `CANCELLED`.

## Read models

`SignalRecord`, `SignalEventRecord`, `GenerationRunRecord`,
`PersistedGenerationResult` — frozen Pydantic models with `UUID` ids, `Decimal`
prices, timezone-aware UTC datetimes, typed status/direction/result enums. Raw
SQLAlchemy rows never leave the repository. `PersistedGenerationResult` also
carries `created_signal: bool` (False for an idempotent reuse and for NO_TRADE).

Historical `contributions` / `quality_reasons` / `risk_reasons` are stored
verbatim as JSON (array order preserved) and returned as-is — never regenerated
from current code. `signal_strength` is the deterministic Phase 4 value;
`confidence` is always `NULL` (calibrated confidence is Phase 13).

## Errors

`PersistenceError` → `PersistenceConfigurationError` (`DATABASE_URL`
missing / not PostgreSQL for a DB op), `PersistenceInputError` (bad non-DB
input), `PersistenceNotFound`, `PersistenceConflict`,
`InvalidLifecycleTransition`. Raw psycopg / SQLAlchemy exceptions are never the
normal API (chaining preserved). A normal risk-quality rejection is a
`RiskDecision` `NO_TRADE` upstream — persisted as a `generation_runs` row, not
an exception.

## Configuration

`Settings.require_database_url()` (Phase 1) is reused for the missing-config
failure mode. Importing `app.persistence` never requires `DATABASE_URL`;
`GET /health` is unchanged and does not check the database. `DATABASE_URL` may
be `postgresql://…` or `postgresql+psycopg://…` (normalised to the latter).

Tests use a **separate** disposable database via `VSIGNAL_TEST_DATABASE_URL`
(never `DATABASE_URL`) — integration tests run Alembic against it and
`TRUNCATE` Phase 6 tables between tests; if it is unset they are skipped. The
production application only ever uses `DATABASE_URL`.

## No public write endpoints

Phase 6 adds no HTTP endpoint. Persistence is exercised at the service /
repository layer. A future product/orchestration layer will expose endpoints
once auth exists. Phase 7 adds no HTTP endpoint either.

## `backtest_runs` (Phase 7, migration `0002`)

One row per **completed** backtest report — a metrics summary, not per-trade
history. Columns: `id` (UUID PK), `backtest_version`, `strategy_version`,
`feature_version`, `risk_version`, `dataset_version`, `symbols` (JSONB array),
`timeframes` (JSONB array), `start_date` / `end_date` (`timestamptz`),
`configuration_json` (JSONB — canonical cost assumptions + policy identifiers +
the deterministic **`base_series`** run-scope selection, Decimals as
context-independent canonical strings), `metrics_json` (JSONB — `counters`,
`signal_coverage`, and for each of `tp1` / `tp2` / `tp3` an `overall` group
**plus** `by_symbol` / `by_timeframe` / `by_side` breakdowns as deterministic
`[[key, group], …]` arrays — enough to reconstruct the report's breakdown
summaries; Decimals as canonical strings), `created_at` (`timestamptz`, DB
default). CHECK: `backtest_version = 'backtest-v0.1'`, `start_date <= end_date`,
`jsonb_array_length(symbols) > 0`, `jsonb_array_length(timeframes) > 0`. Index
`ix_backtest_runs_created_at`. Migration `0002` is unchanged by this — no
migration change is required.

`app/backtest/persistence.py::persist_backtest_run(report)` inserts one row and
returns a frozen `BacktestRunRecord`. **Every** failure after entering it —
report-coherence validation, canonical config / metrics serialization, missing
database configuration, or a SQLAlchemy / database write failure — is re-raised
as `BacktestPersistenceError` (except an already-raised one), chaining
preserved, no secret or database URL in the message; no raw SQLAlchemy / Phase 6
`PersistenceError` escapes. Before the insert it validates: the four pipeline
versions equal the authoritative constants; `base_series` non-empty with
canonical keys; `symbols` / `timeframes` exactly the canonical unique values
derived from `base_series`; `dataset_version` matches
`^vsignal-dataset-v1:[0-9a-f]{64}$` (never recomputed here); `start_date` /
`end_date` timezone-aware UTC with `start_date <= end_date`. The pure
`run_backtest` engine imports no database. Individual simulated `BacktestTrade`s
are **never** written to the database, and **never** to `signals` /
`signal_events` / `generation_runs` — those remain the real generated-signal /
lifecycle audit tables. `backtest_runs` mirrors into
`app/persistence/schema.py` (query layer) without changing any Phase 6 table.

## Phase 6 / Phase 7 boundary

Phase 6 owns: schema, migrations, durable accepted-signal history,
generation-run audit, append-oriented events, lifecycle transition validation,
retrieval, idempotent duplicate handling, concurrency-safe writes.

Phase 6 does **not** own: reading candles after generation, deciding whether TP
or SL was reached, ambiguous intrabar ordering, triple-barrier classification,
next-bar execution, slippage / spread / fees, backtesting, expectancy / win
rate / drawdown, ML labels.

Phase 7 (`app/backtest/`, `backtest_runs`) owns the historical replay: dataset
validation + hashing, next-bar-open execution, Decimal cost accounting,
triple-barrier outcomes, ambiguity resolution, metrics, and the `backtest_runs`
summary. It does **not** write to the Phase 6 tables and draws no
profitability / readiness conclusion (that is Phase 8).
