# VSignal Decision Log

Lightweight architectural decision record. Each entry: decision, reason, status,
date. Rationale is limited to what
[`RESEARCH_AND_SYSTEM_SPEC.md`](RESEARCH_AND_SYSTEM_SPEC.md) supports.

Status values: **ACCEPTED** (in force), **SUPERSEDED**, **PROPOSED**.

---

### D1 — Project name: VSignal
- **Decision:** the project and web app are named VSignal; internal module names
  (VSignal Engine / Intelligence / Vision) are naming only, not a service split.
- **Reason:** spec §1.1, §36.
- **Status:** ACCEPTED
- **Date:** 2026-09-07

### D2 — Crypto-only MVP
- **Decision:** first MVP covers crypto only — BTCUSDT, ETHUSDT, BNBUSDT,
  SOLUSDT on M15 / H1 / H4.
- **Reason:** narrow, reproducible scope; Forex/Gold/IDX/US equities explicitly
  out of scope (spec §3, §3.2, §36).
- **Status:** ACCEPTED
- **Date:** 2026-09-07

### D3 — Binance as first market-data provider
- **Decision:** use Binance public market-data endpoints; no user API keys, no
  trading permissions.
- **Reason:** spec §7.1, §26.2. Public data is sufficient for the baseline.
- **Status:** ACCEPTED
- **Date:** 2026-09-07

### D4 — Next.js + TypeScript frontend
- **Decision:** `apps/web` is Next.js (App Router) with TypeScript; no component
  or state-management library until framework-native features are insufficient.
- **Reason:** spec §6.1; Ponytail FULL (minimal dependencies).
- **Status:** ACCEPTED
- **Date:** 2026-09-08

### D5 — Python + FastAPI signal engine
- **Decision:** `services/engine` is Python 3.12+ with FastAPI and Pydantic.
- **Reason:** spec §6.2.
- **Status:** ACCEPTED
- **Date:** 2026-09-08

### D6 — PostgreSQL as the database
- **Decision:** PostgreSQL for application entities and signal records; no
  TimescaleDB/Redis/Kafka until a measured need appears. Phase 1 prepares the
  connection string only and creates no tables.
- **Reason:** spec §6.3, §23, §16 database policy; Phase 1 prompt.
- **Status:** ACCEPTED
- **Date:** 2026-09-08

### D7 — Deterministic baseline before ML
- **Decision:** a versioned deterministic trend-following score produces
  BUY/SELL/NO_TRADE before any predictive model is introduced.
- **Reason:** spec §0, §4.2, §10, §20.
- **Status:** ACCEPTED
- **Date:** 2026-09-07

### D8 — Backtesting before predictive ML
- **Decision:** the backtesting engine and a baseline evaluation gate (Phases
  7–8) come before ML work (Phases 11+).
- **Reason:** spec §16, §17, §20.
- **Status:** ACCEPTED
- **Date:** 2026-09-07

### D9 — Logistic Regression + XGBoost as first ML candidates
- **Decision:** first predictive models are logistic regression (benchmark) and
  XGBoost; no LSTM/Transformer.
- **Reason:** spec §20.1 — tabular gradient boosting fits the feature
  representation and is easier to inspect.
- **Status:** ACCEPTED
- **Date:** 2026-09-07

### D10 — LLM used only for explanation initially
- **Decision:** the first LLM role is generating a user-readable explanation of
  deterministic output; it may not modify entry, stop, targets, or probability.
- **Reason:** spec §4.3, §18.1.
- **Status:** ACCEPTED
- **Date:** 2026-09-07

### D10a — Initial LLM / vision provider: Gemini API (supersedes OpenAI-first)
- **Decision:** the initial LLM and vision provider is the **Gemini API**, model
  direction `gemini-3.7-flash` where available and appropriate for the current
  Gemini API / free-tier setup. Primary initial uses: technical explanation,
  chart-image interpretation (later), and an optional zero-shot LLM prediction
  **benchmark for research only**. Gemini is **not** the authoritative or
  primary predictive trading model and **must not** be described as the source
  of calibrated trading confidence. The prediction architecture is unchanged:
  deterministic quantitative baseline → backtesting → Logistic Regression /
  XGBoost → probability calibration. OpenAI (e.g. GPT-5.6 Terra) is retained
  only as a **possible future benchmark / alternative provider**.
- **Reason:** project decision, 2026-09-08 (fits the current Gemini API
  free-tier setup). Documentation-only; no Gemini integration is built and no
  `GEMINI_API_KEY` is added in Phase 1.
- **Status:** ACCEPTED — supersedes the earlier "OpenAI initial benchmark"
  wording in spec §18.2 (now revised to Gemini; spec v0.1.1).
- **Date:** 2026-09-08

### D11 — Chart vision is a later phase
- **Decision:** screenshot analysis (Phase 10) comes after the numeric engine
  works; an image is never an authoritative price source.
- **Reason:** spec §4.1, §19.
- **Status:** ACCEPTED
- **Date:** 2026-09-07

### D12 — Coding style: Ponytail FULL
- **Decision:** all implementation uses Ponytail FULL — minimal architecture and
  dependencies, current requirements only — without simplifying away validation,
  security, tests, numerical correctness, data integrity, auditability, or
  leakage protection.
- **Reason:** spec §31, §31.1; `CLAUDE.md`.
- **Status:** ACCEPTED
- **Date:** 2026-09-07

### D13 — Claude Code is the primary builder
- **Decision:** ChatGPT maintains the specification; Claude Code + Ponytail FULL
  implements each phase.
- **Reason:** spec §31, §36.
- **Status:** ACCEPTED
- **Date:** 2026-09-07

### D14 — Codex is an independent reviewer for selected high-risk phases
- **Decision:** Codex may perform independent review when phase risk justifies
  it; two agents do not build the same phase in parallel except as a deliberate
  benchmark.
- **Reason:** spec §31.
- **Status:** ACCEPTED
- **Date:** 2026-09-07

---

## Phase 1 implementation decisions

### D15 — pnpm for web, venv + pip for the engine
- **Decision:** `apps/web` uses pnpm (present in the environment). The engine
  uses a standard `python3.12 -m venv` virtualenv with `pip install -e ".[dev]"`
  driven by `pyproject.toml`.
- **Reason:** spec §6.5 recommends pnpm and `uv` but states consistency with the
  available toolchain matters more. `uv` is not installed in this environment, so
  the engine uses the Python standard `venv` + `pip` path with a PEP 621
  `pyproject.toml`; switching to `uv` later needs no metadata changes.
- **Status:** ACCEPTED
- **Date:** 2026-09-08

### D16 — Health endpoint does not check the database
- **Decision:** `GET /health` returns a fixed `{"status":"ok","service":
  "vsignal-engine"}` and performs no database check. `Settings.require_database_url()`
  raises a clear `RuntimeError` for future operations that need persistence.
- **Reason:** Phase 1 prompt — the health endpoint must not falsely imply
  database health; a clear failure mode must exist when a database is required.
- **Status:** ACCEPTED
- **Date:** 2026-09-08

### D17 — No migration tooling in Phase 1
- **Decision:** no Alembic or other migration framework is added yet.
- **Reason:** Phase 1 creates no business tables (spec §16 database policy, Phase
  1 prompt). Migration tooling is added in Phase 6 when the first tables exist.
- **Status:** ACCEPTED
- **Date:** 2026-09-08

---

## Phase 2 implementation decisions

### D18 — `httpx` as the Binance HTTP client
- **Decision:** `httpx` becomes a runtime dependency of the engine; the provider
  accepts an injected `httpx.Client` so tests use `httpx.MockTransport` (no new
  mocking library such as `respx`).
- **Reason:** Phase 2 prompt §10 (httpx acceptable); Ponytail (reuse the client
  already pulled in transitively, no extra test dependency).
- **Status:** ACCEPTED
- **Date:** 2026-09-08

### D19 — No HTTP retries in Phase 2
- **Decision:** one bounded timeout, zero retries. `429`/`418` →
  `PROVIDER_RATE_LIMITED`; `5xx`/timeout/connection error →
  `MARKET_DATA_UNAVAILABLE`. `Retry-After` is not consulted.
- **Reason:** Phase 2 prompt §10 makes retry optional and warns against a
  resilience framework. A retry/backoff policy belongs with the signal-generation
  reliability work (spec §27), not the raw data layer.
- **Status:** ACCEPTED
- **Date:** 2026-09-08

### D20 — Range convention: start inclusive, end exclusive
- **Decision:** `start <= candle.open_time < end`. Both bounds must be
  timezone-aware; naive input and `start >= end` are rejected
  (`MARKET_DATA_INVALID`).
- **Reason:** Phase 2 prompt §13 recommended convention; avoids off-by-one
  duplication when callers page adjacent windows.
- **Status:** ACCEPTED
- **Date:** 2026-09-08

### D21 — Oversized ranges are rejected, not truncated
- **Decision:** a request spanning more than 50,000 candles of the requested
  timeframe raises `MARKET_DATA_INVALID`. The provider also has an absolute
  page-count safety cap.
- **Reason:** Phase 2 prompt §13 (a max-range guard is acceptable; do not
  silently truncate) and §4 (prevent infinite pagination).
- **Status:** ACCEPTED
- **Date:** 2026-09-08

### D22 — Gaps are errors; missing candles are never fabricated
- **Decision:** analysis-ready history must be contiguous. Any missing expected
  candle in the requested sequence raises `MARKET_DATA_INVALID`.
- **Reason:** Phase 2 prompt §8; spec §4.7, §7.3. A signal must not be computed
  over silently-patched data.
- **Status:** ACCEPTED
- **Date:** 2026-09-08

### D23 — Decimal internally, string in JSON
- **Decision:** prices and volumes are `Decimal` in the `Candle` model;
  serialized to JSON as strings (`PlainSerializer` on `json` mode only).
- **Reason:** Phase 2 prompt §5 (use `Decimal`, do not convert to float); keeps
  full precision across the API boundary while leaving in-process values exact.
- **Status:** ACCEPTED
- **Date:** 2026-09-08

### D24 — `MARKET_DATA_STALE` defined but not raised in Phase 2
- **Decision:** the `MarketDataStale` error is defined for a shared vocabulary
  but nothing raises it yet.
- **Reason:** Phase 2 has no live-freshness reference; staleness enforcement
  belongs to the signal path (spec §27). Adding an unused, hard-to-test code path
  now would violate Ponytail.
- **Status:** ACCEPTED
- **Date:** 2026-09-08

---

## Phase 3 implementation decisions

### D25 — Standard-library-only feature engine (no numpy/pandas/TA lib)
- **Decision:** all Phase 3 indicators are implemented as pure Python functions
  over `list[float]` in `app/features/indicators.py`. No `numpy`, `pandas`,
  `scipy`, TA-Lib, `pandas-ta`, or `ta`.
- **Reason:** Phase 3 prompt §3, §37; spec §6.2, §9.2. Fixed small windows and a
  four-symbol MVP make a stdlib implementation sufficient, and the formulas stay
  under our control and versioned.
- **Status:** ACCEPTED
- **Date:** 2026-09-08

### D26 — One explicit Decimal → float boundary
- **Decision:** the `Candle` model stays `Decimal`. `calculate_features`
  converts validated `close/high/low/volume` to `float` once, at the top of the
  engine; every feature output is a finite `float` or `None`.
- **Reason:** Phase 3 prompt §5. `Decimal` = authoritative transport precision;
  float64 = analysis / future-ML representation.
- **Status:** ACCEPTED
- **Date:** 2026-09-08

### D27 — Feature version `features-v0.1`; formulas fixed by `docs/FEATURE_SPEC.md`
- **Decision:** the `FeatureRow` carries `feature_version = "features-v0.1"`.
  Seeds and conventions (EMA simple-mean seed, Wilder RSI/ATR/ADX, ADX first at
  index 26, Bollinger population std, current-vs-prior window inclusion) are
  defined in `docs/FEATURE_SPEC.md` and are authoritative for Phase 3.
- **Reason:** Phase 3 prompt §6, §22, §35; spec §4.5 (auditability),
  §9.2 (deterministic, unit-tested against references).
- **Status:** ACCEPTED
- **Date:** 2026-09-08

### D28 — Causal structure proxy, not future-confirmed pivots
- **Decision:** `structure_high20` / `structure_low20` are the max/min of the 20
  candles **before** `t` (current excluded). No swing/pivot algorithm that needs
  future confirmation.
- **Reason:** Phase 3 prompt §8, §15; spec §4.7, §16.2 (no lookahead).
- **Status:** ACCEPTED
- **Date:** 2026-09-08

### D29 — Readiness derived from feature availability, not a fixed index
- **Decision:** `is_ready` is `all(field is not None)` over
  `models.READINESS_FIELDS` (numeric features, excluding the boolean breakout
  flags). Not hardcoded as `index >= 99`. Warm-up rows are returned aligned with
  `None` values, never dropped.
- **Reason:** Phase 3 prompt §18. Formula changes must not silently shift the
  ready boundary. (Currently EMA100 binds it to index 99 for all timeframes.)
- **Status:** ACCEPTED
- **Date:** 2026-09-08

### D30 — Feature engine is an internal Python API (no new HTTP endpoint)
- **Decision:** Phase 3 exposes `calculate_features(candles) -> list[FeatureRow]`
  only. No new FastAPI route.
- **Reason:** Phase 3 prompt §20. The Phase 4 signal engine consumes the feature
  output directly in-process; there is no external consumer yet.
- **Status:** ACCEPTED
- **Date:** 2026-09-08

### D31 — Feature-input boundary is strict and self-defending (hardening patch)
- **Decision:** `calculate_features` no longer trusts upstream validation. Before
  any indicator math it (a) requires the symbol/timeframe to be **exactly**
  canonical (`BTCUSDT/ETHUSDT/BNBUSDT/SOLUSDT`, `M15/H1/H4` — `"h1"` is rejected,
  not normalized) and uses that canonical value everywhere (no `KeyError` path);
  (b) rejects non-finite `Decimal` price/volume fields (`NaN`/`sNaN`/`±Infinity`)
  via `Decimal.is_finite()`; (c) rejects a finite `Decimal` that overflows
  `float` (`1e400 → inf`) at the conversion boundary. All three raise
  `FeatureInputError`, never `InvalidOperation` / `OverflowError` / `ValueError`
  / `KeyError`.
- **Reason:** external review of `ff33671`. Phase 3 prompt §5 (explicit finite
  numeric input boundary), §7 (canonical input contract); spec §4.5. Supersedes
  the looser boundary in D26 without changing the Decimal→float model.
- **Status:** ACCEPTED
- **Date:** 2026-09-08

---

## Phase 4 implementation decisions

### D32 — One frozen strategy: `trend-baseline-v0.1`, locked to the public API
- **Decision:** exactly one strategy is implemented, as a frozen Pydantic
  `StrategyConfig` singleton (`TREND_BASELINE_V0_1`) with the research defaults
  baked in as code (`app/signals/strategy.py`). No strategy registry, plugin
  loader, rule DSL, or environment-variable tuning. Any rule/threshold/penalty
  change requires a new `strategy_version`. The public evaluator is
  `evaluate_signal(row) -> SignalDecision` with **no `config` parameter** — it
  always uses `TREND_BASELINE_V0_1`, so no altered threshold set can produce a
  decision carrying `strategy_version = "trend-baseline-v0.1"`. Private helpers
  still take a `StrategyConfig` for clean implementation and isolated invariant
  tests.
- **Reason:** Phase 4 prompt §4, §5, §43, §44; external review of `6494535`
  (a `config` parameter let two rule sets share one `strategy_version`); spec
  §4.5 (auditability), §10.2, §31.1. Reproducibility beats configurability for a
  benchmark.
- **Status:** ACCEPTED
- **Date:** 2026-09-08

### D33 — Thresholds apply to `technical_score` (after the RSI-extreme penalty)
- **Decision:** `raw_score` is the sum of directional rule contributions
  (`-8..+8`). `technical_score = raw_score + RSI-extreme penalty`, where the
  penalty is `-1` when `raw_score > 0 and rsi14 > 75.0`, `+1` when
  `raw_score < 0 and rsi14 < 25.0`, else `0`. BUY/SELL thresholds (`+4` / `-4`,
  inclusive) are checked against `technical_score`. The penalty only moves the
  score toward zero and can turn a candidate into `NO_TRADE`, but never creates
  the opposite direction.
- **Reason:** Phase 4 prompt §15–§17; spec §10.1 ("quality penalty"), §10.2,
  §4.4. Freezes the previously loose "quality penalty" wording.
- **Status:** ACCEPTED
- **Date:** 2026-09-08

### D34 — `signal_strength` is `floor(abs(technical_score) * 100 / 8)`; `confidence` is always `None`
- **Decision:** `signal_strength` is a deterministic integer `0..100`
  (`0,12,25,37,50,62,75,87,100`), presented as rule quality, never as a win
  probability, and not inflated for BUY/SELL candidates. `SignalDecision.confidence`
  is typed `None` so Phase 4 cannot set a float. A non-ready row yields
  `signal_strength = confidence = None`.
- **Reason:** Phase 4 prompt §18, §19, §42; spec §12 (strength vs calibrated
  confidence — the latter is Phase 13).
- **Status:** ACCEPTED
- **Date:** 2026-09-08

### D35 — Signal engine is a pure internal Python API with its own error types
- **Decision:** `evaluate_signal(row) -> SignalDecision` only — no FastAPI
  endpoint. It performs no network, database, LLM, randomness, or wall-clock
  work; `analysis_open_time` comes from `row.open_time`, so identical input
  gives an identical (equatable) decision. `SignalInputError` /
  `SignalCalculationError` are distinct from market-data and feature errors;
  a non-ready `FeatureRow` is an explicit `NO_TRADE`, not an error, while a
  corrupted *ready* row (missing / non-finite scoring field, or both breakout
  and breakdown true) raises `SignalInputError`.
- **Reason:** Phase 4 prompt §20 (readiness rule), §22, §24, §26, §45; spec
  §4.2, §4.4, §4.7.
- **Status:** ACCEPTED
- **Date:** 2026-09-08

---

## Phase 5 implementation decisions

### D36 — One frozen risk formula: `risk-v0.1`, locked to the public API
- **Decision:** exactly one risk config is implemented, as a frozen Pydantic
  `RiskConfig` singleton (`RISK_V0_1`, `app/risk/config.py`) with `Decimal`
  multipliers (`0.25` / `1.25` / `3.0` ATR; targets `2/3/4 R`). The public
  evaluator is `evaluate_risk(signal, features, analysis_candle, entry_price)`
  with **no `config` parameter** — it always uses `RISK_V0_1`. No risk registry,
  no env configuration. Any multiplier / target-multiple / hard-rule change
  requires a new `risk_version`.
- **Reason:** Phase 5 prompt §4, §24, §36; the same reproducibility hole the
  Phase 4 lock (D32) closed. Spec §4.5.
- **Status:** ACCEPTED
- **Date:** 2026-09-08

### D37 — Explicit 0.25 ATR structure buffer, 1.25 ATR minimum, strict 3.0 ATR max
- **Decision:** BUY `structure_stop = structure_low20 − 0.25·ATR14`;
  `risk_distance = max(entry − structure_stop, 1.25·ATR14)`; `stop = entry −
  risk_distance`. SELL is the mirror. `risk_distance > 3.0·ATR14` → `NO_TRADE`
  (`STOP_TOO_WIDE`); exactly `3.0·ATR14` is allowed. `ATR14 == 0` → `NO_TRADE`
  (`ATR_TOO_SMALL`); `None` / `NaN` / `±Inf` / negative ATR on a ready row →
  `RiskInputError`. The distance form and the `stop = min/max(structure_stop,
  minimum_stop)` price form are proven equivalent in tests.
- **Reason:** master spec §11.2 (the precise structure-stop convention the
  earlier `SIGNAL_SPEC` summary omitted); Phase 5 prompt §5, §14–§16.
- **Status:** ACCEPTED
- **Date:** 2026-09-08

### D38 — `analysis_price` and `entry` are separate; no execution-deviation rule in v0.1
- **Decision:** `analysis_price = analysis_candle.close` (authoritative closed
  candle) and `entry` (caller-supplied executable/reference price) are distinct
  fields, both stored on `RiskDecision`. Phase 5 fetches or infers neither.
  `entry_price` must be an explicit finite positive `Decimal` — `float` / `int`
  are rejected (`RiskInputError`), never silently coerced. No execution-deviation
  threshold (no invented `0.5 ATR` / `1%`); a later `risk_version` may add a
  versioned policy after empirical evaluation.
- **Reason:** Phase 5 prompt §7, §12, §22; spec §11.1, §10.3. Phase 7 owns
  historical execution price + costs; live orchestration owns a fresh quote.
- **Status:** ACCEPTED
- **Date:** 2026-09-08

### D39 — Exact theoretical Decimal levels; no rounding, no tick-size quantization
- **Decision:** all stop / R / target arithmetic is `Decimal`; required finite
  `FeatureRow` floats are converted with `Decimal(str(value))` (not
  `Decimal(value)`). Phase 5 emits exact theoretical levels and performs no
  display rounding. Symbol tick-size quantization is deferred to an
  execution/provider-precision layer with authoritative precision metadata.
  Output never contains Decimal `NaN` / `Infinity`.
- **Reason:** Phase 5 prompt §9, §35; spec §4.2. Precision must not be lost or
  faked at the risk boundary.
- **Status:** ACCEPTED
- **Date:** 2026-09-08

### D40 — Separate `RiskDecision` model; Phase 4 `SignalDecision` untouched
- **Decision:** Phase 5 returns a new frozen `RiskDecision` carrying both
  `candidate_direction` (Phase 4) and `direction` (final post-risk), the trade
  levels and diagnostics, `risk_reasons` (`SIGNAL_NOT_DIRECTIONAL` /
  `ATR_TOO_SMALL` / `STOP_TOO_WIDE` only), `signal_strength` copied unchanged,
  and `confidence` typed `None`. It does not mutate or subclass
  `SignalDecision`, recompute the technical score, or add speculative future
  reasons (`RR_INVALID`, `SPREAD_TOO_WIDE`, …). No position sizing.
- **Reason:** Phase 5 prompt §20, §21, §38; spec §4.4, §4.5.
- **Status:** ACCEPTED
- **Date:** 2026-09-08

### D41 — Frozen expiry horizon in `risk-v0.1`
- **Decision:** each `RiskDecision` carries a `style` derived only from the
  canonical timeframe (`M15 → SCALPING`, `H1 → DAY_TRADE`, `H4 → SWING`). For an
  accepted plan it also carries `horizon_bars` (12 / 12 / 30) and
  `expires_at = analysis_candle.close_time + horizon_bars * timeframe_duration`
  (`+3h` / `+12h` / `+5d`), using timezone-aware UTC arithmetic from the
  canonical `TIMEFRAME_SECONDS` mapping. Every `NO_TRADE` keeps `style` but has
  `horizon_bars = expires_at = None`. Computed from `close_time` (not
  `open_time`), no wall clock, no future-candle lookup. Frozen under
  `risk-v0.1`; no caller-supplied `style`/`horizon`/`expires_at`; a change needs
  a new `risk_version`. **Reproducibility hardening:** the style/horizon
  mappings are read-only `MappingProxyType` with no reachable backing dict
  (runtime mutation raises `TypeError`), and the Phase 5 input boundary rejects a
  naive or non-UTC-offset `analysis_candle.open_time` / `close_time` /
  `signal.analysis_open_time` / `features.open_time` with `RiskInputError`.
- **Reason:** master spec §3.1 (trading-style horizon mapping), §15.1 (time
  barrier); Phase 5 prompt §5 (expiry horizon deliverable) + expiry
  reproducibility-hardening review (immutable contract, enforced UTC boundary).
  This is time-barrier metadata only — Phase 7 decides which barrier hit first.
- **Status:** ACCEPTED
- **Date:** 2026-09-08

---

## Phase 6 implementation decisions

### D42 — Persistence stack: SQLAlchemy Core + psycopg 3 + Alembic (synchronous)
- **Decision:** `app/persistence/` uses SQLAlchemy 2.x **Core** `Table`
  definitions for queries, hand-written Alembic migrations for DDL, and psycopg 3
  as the driver. No async SQLAlchemy / asyncpg, no ORM framework on top, no
  generic repository / DAO / unit-of-work / event-bus / outbox. New runtime
  dependencies: `sqlalchemy>=2.0,<3.0`, `psycopg[binary]>=3.2,<4.0`,
  `alembic>=1.13,<2.0`.
- **Reason:** Phase 6 prompt §5, §6, §59; the existing engine is synchronous
  (spec §6.2). Alembic is the production migration mechanism — never
  `metadata.create_all()`.
- **Status:** ACCEPTED
- **Date:** 2026-09-08

### D43 — Exact `NUMERIC` prices, `timestamptz` UTC, DB-side audit timestamps
- **Decision:** price columns are unbounded PostgreSQL `NUMERIC`
  (`Numeric(asdecimal=True)`, no scale) → exact `Decimal` round trip, no float at
  the DB boundary, no display/tick rounding (`confidence` stays `NULL`). All
  domain timestamps are `timestamptz`; the application boundary rejects naive /
  non-UTC datetimes and read models return UTC. `generated_at` / `data_as_of` /
  `occurred_at` are domain data; `created_at` / `updated_at` are DB `now()` audit
  fields and are never used to infer event time.
- **Reason:** Phase 6 prompt §7, §8, §28; spec §4.2, §4.5. Phase 5 Decimal
  precision must survive persistence.
- **Status:** ACCEPTED
- **Date:** 2026-09-08

### D44 — Only accepted BUY/SELL become `signals` rows; NO_TRADE is `generation_runs` audit
- **Decision:** `persist_generation_result` writes a `signals` row (+ atomic
  `SIGNAL_CREATED` event + linked `generation_runs` SIGNAL, one transaction) only
  for a final `RiskDecision` direction of `BUY`/`SELL` with entry, stop, three
  targets, and `expires_at`. Every final `NO_TRADE` (weak score,
  `ATR_TOO_SMALL`, `STOP_TOO_WIDE`) is recorded as a `generation_runs`
  `NO_TRADE` row with no signal and no event. `market_data_as_of` /
  `data_as_of` are forced to `analysis_candle.close_time`.
- **Reason:** Phase 6 prompt §10, §13, §26, §29; spec §4.6, §22 (scanner design).
  Honest history means never hiding a losing *directional* signal — not turning
  `NO_TRADE` into a trade row.
- **Status:** ACCEPTED
- **Date:** 2026-09-08

### D45 — Deterministic signal identity; idempotent reuse vs typed conflict
- **Decision:** unique index `uq_signals_identity` on `(symbol, timeframe,
  analysis_open_time, strategy_version, feature_version, risk_version)`. A retry
  with an equivalent material payload returns the existing signal (adding a fresh
  `generation_runs` row, no new event); a retry whose material fields differ
  raises `PersistenceConflict`. Never "last write wins". Generation runs carry
  **no** signal-identity unique key — multiple attempts per candle are allowed.
- **Reason:** Phase 6 prompt §12, §44, §54; spec §4.5 (reproducibility).
- **Status:** ACCEPTED
- **Date:** 2026-09-08

### D46 — Frozen lifecycle graph; DB-level append-only events; row-lock concurrency
- **Decision:** the transition graph in `docs/PERSISTENCE_SPEC.md` is frozen for
  Phase 6 (`ACTIVE → TP1 → TP2 → TP3`, any non-terminal state → `SL_HIT` /
  `EXPIRED` / `INVALIDATED` / `CANCELLED`; no transitions out of a terminal
  state; `TP1/TP2 → SL_HIT` allowed and earlier events never rewritten).
  `signal_events` is append-only enforced by a `BEFORE UPDATE OR DELETE` trigger
  (`vsignal_signal_events_no_change`), with unique `(signal_id, event_type)`.
  Each lifecycle write is one transaction that locks the signal row
  (`SELECT … FOR UPDATE`) before validating, inserting the event, and updating
  `status` / `closed_at` / `updated_at`. Exact duplicate events are idempotent;
  conflicting ones raise `PersistenceConflict`. Phase 6 never inspects a candle.
- **Reason:** Phase 6 prompt §16–§24, §46, §48; spec §14, §4.6, §4.7.
- **Status:** ACCEPTED
- **Date:** 2026-09-08

### D47 — Test database is separate and disposable (`VSIGNAL_TEST_DATABASE_URL`)
- **Decision:** persistence integration tests run Alembic and `TRUNCATE` against
  `VSIGNAL_TEST_DATABASE_URL` — a variable **not read by the application**, which
  only ever uses `DATABASE_URL`. If it is unset, the integration tests are
  skipped (the pure lifecycle unit tests still run), so `pytest` stays green for
  developers without PostgreSQL. CI's engine job starts a `postgres:16` service
  and sets it to a throwaway localhost credential.
- **Reason:** Phase 6 prompt §4, §38, §39, §63, §64; spec §28.2 (avoid live
  external databases in the normal suite).
- **Status:** ACCEPTED
- **Date:** 2026-09-08

### D48 — Phase 6 persistence-contract hardening
- **Decision:** four narrow tightenings of the Phase 6 persistence boundary,
  no redesign:
  1. **Accepted-plan coherence** — before a durable write, an accepted BUY/SELL
     plan must satisfy `risk.direction == signal.direction ==
     risk.candidate_direction`, `risk.risk_reasons == ()`, and the deterministic
     Phase 5 lifecycle metadata (`style`, `horizon_bars`, and
     `expires_at == close_time + horizon_bars * TIMEFRAME_SECONDS[timeframe]`);
     any violation is `PersistenceInputError` with nothing written. Persistence
     reuses the frozen Phase 5 mappings and does not recompute stop/R/TP.
  2. **Audit payload is material** — `contributions`, `quality_reasons`, and
     `risk_reasons` join the duplicate-signal equivalence check, compared
     order-sensitively and element-exactly. Equivalent retry stays idempotent; a
     changed audit payload under the same identity is `PersistenceConflict` and
     never overwrites the original.
  3. **Lifecycle graph genuinely immutable** — `ALLOWED_TRANSITIONS` and
     `_STATUS_FOR_EVENT` are `MappingProxyType` over `frozenset` values with no
     reachable backing dict. Graph and terminal states unchanged; no registry.
  4. **Machine-readable `error_code`** — `record_generation_error` enforces
     `^[A-Z][A-Z0-9_]{0,99}$`; the column is `VARCHAR(100)` as a DB backstop.
     Rejects prose, token-bearing text, URLs, stack-trace fragments, lowercase.
- **Reason:** external Phase 6 review — persistence-boundary / reproducibility
  gaps. Hardening patch §1–§4.
- **Status:** ACCEPTED
- **Date:** 2026-09-09

### D49 — Phase 7 backtesting: frozen `backtest-v0.1`, pure engine, summary-only persistence
- **Decision:**
  1. **Frozen algorithm** `backtest-v0.1` with `entry_policy = NEXT_BAR_OPEN`
     and `ambiguity_policy = LOWER_TIMEFRAME_THEN_SL_FIRST`. Cost values
     (`fee_bps`/`slippage_bps`/`spread_bps`, Decimal, finite, `>= 0`) are
     configurable and recorded in every report, so a cost change does **not**
     bump the version; an algorithm-rule change does.
  2. **Pure engine, Phase 3/4/5 reused verbatim.** `run_backtest(datasets,
     config) -> BacktestReport` — no network, no DB, no wall clock, no
     randomness. Features are computed once per base series; `evaluate_signal` /
     `evaluate_risk` are called unchanged. Reference entry is `Candle[t+1].open`;
     the decision-candle close is never the entry.
  3. **Deterministic dataset hash** `vsignal-dataset-v1:<sha256>` over ordered
     series, excluding `fetched_at`, canonicalising UTC timestamps and Decimals —
     input mapping order and re-fetches do not change it.
  4. **Triple barrier, open-first.** TP1/TP2/TP3 evaluated separately; favorable
     target gaps capped at the target, adverse stop gaps taken at the candle
     open; equality boundaries inclusive; both-hit resolved by a *fully covering*
     lower-timeframe series (H4→M15 then H1; H1→M15) else stop-first. Truncated
     future data is `INSUFFICIENT_DATA`, never `EXPIRED`, and is excluded from
     evaluated denominators. All execution/R arithmetic is Decimal; a zero-cost
     config gives `net_r == gross_r`.
  5. **Summary-only persistence.** Migration `0002_phase7_backtest_runs`
     (`down_revision = 0001_phase6_initial`) adds only `backtest_runs` — a
     metrics summary. `0001` is a frozen baseline (dedicated git-diff test).
     `persist_backtest_run` stores versions, dataset hash, sorted
     symbols/timeframes, date range, canonical config JSON, and compact metrics
     JSON (Decimals as strings). Individual simulated trades are **not** stored
     in the DB and **never** enter `signals` / `signal_events` /
     `generation_runs`.
  6. **Mechanics only.** Phase 7 emits `net_expectancy_r`,
     `maximum_drawdown_r`, etc.; it makes **no** profitability, baseline-gate, or
     readiness judgment — that is Phase 8. No parameter tuning, no position
     sizing / portfolio, no ML, no new dependency, no HTTP endpoint.
- **Reason:** Phase 7 prompt §§3-6, §§8-25, §30; master spec §§15-17, §23.4.
- **Status:** ACCEPTED
- **Date:** 2026-09-09

### D50 — Phase 7 backtest contract / reproducibility hardening
- **Decision:** seven narrow tightenings before `backtest-v0.1` is externally
  accepted; no engine redesign, no change to execution / cost / TP-SL /
  ambiguity-ordering / metrics formulas or to migration `0001`:
  1. **Base vs auxiliary series.** `run_backtest(datasets, *, base_series=None,
     config=...)`. `base_series` explicitly selects the signal-generating
     series; `None` keeps "all series are base". A non-selected series is still
     validated and hashed and still feeds ambiguity resolution, but generates no
     signals/counters/trades/breakdowns and never widens the reported scope. The
     canonical base-series selection is part of the run identity — in
     `report.base_series` and `backtest_runs.configuration_json["base_series"]`.
  2. **Frozen ambiguity hierarchy.** `LOWER_TIMEFRAME_PREFERENCE` is a
     `MappingProxyType` over immutable tuples — read-only at runtime, no
     registry / env override. Hierarchy unchanged (H4→M15,H1; H1→M15; M15→none).
  3. **Dataset numeric + timing boundary.** Before any relational / feature
     math: `open/high/low/close` finite Decimal `> 0`; `volume/quote_volume`
     finite Decimal `>= 0` (no `decimal.InvalidOperation` leak); `close_time`
     must be `open_time + TIMEFRAME_SECONDS[tf] - 1ms`.
  4. **Context-independent canonical Decimal.** `canonical_decimal` renders the
     exact fixed-point value from `Decimal.as_tuple()` — never `normalize()` or
     any context-rounding op — strips insignificant trailing zeros, maps signed
     zero to `"0"`. Used for the dataset hash, persisted config, and persisted
     Decimal metrics. `>28`-digit Decimals are preserved; the ambient context
     precision cannot change a hash. A literal golden dataset hash is pinned.
  5. **Full typed error boundary.** Added `BacktestCalculationError`
     (unexpected Phase 3/4/5 domain failure on an already-validated series, with
     symbol/timeframe/index/open_time/phase context, chained, never silently
     skipped) and `BacktestPersistenceError` (`persist_backtest_run` wraps a
     bad/corrupted report, missing DB config, or DB failure; no raw
     SQLAlchemy / `PersistenceError` as the public API; no secret/URL in the
     message).
  6. **Authoritative empty-report versions.** A zero-accepted-trade report uses
     `STRATEGY_VERSION` / `FEATURE_VERSION` / `RISK_VERSION` constants, not
     hardcoded strings.
  7. **Migration-0001 freeze test.** Replaced the `git diff HEAD` guard (empty
     on a clean checkout even if the current commit changed the file) with a
     git-history-independent SHA-256 content check against a literal digest
     (`03ca82ea…d84484`); works in a shallow checkout and with no `.git`.
- **Reason:** external Phase 7 review — reproducibility / input-boundary /
  run-scope gaps. Hardening patch §§1-7.
- **Status:** ACCEPTED
- **Date:** 2026-09-09

### D51 — Phase 7 final methodology-integrity patch
- **Decision:** four narrow correctness / audit-completeness closures before
  `backtest-v0.1` is externally accepted; no engine redesign, no change to
  entry / cost / TP-SL / preference-order / metric formulas or to migrations
  `0001` / `0002`:
  1. **Lower-timeframe price consistency.** A lower slice may resolve an
     ambiguous base candle only if — on top of every temporal-completeness rule
     — it reconstructs the base OHLC exactly (`lower[0].open == base.open`,
     `lower[-1].close == base.close`, `max(lower.high) == base.high`,
     `min(lower.low) == base.low`, exact `Decimal`, no volume aggregation). An
     inconsistent-but-complete lower timeframe falls through to the next
     preference (`H4 → M15 then H1`; `H1 → M15`), else `AMBIGUOUS_SL_FIRST`. One
     inconsistent base candle never fails the whole backtest.
  2. **Gap outcome timestamps.** `STOP_GAP` / `TARGET_GAP_CAPPED` →
     `occurred_at = candle.open_time` (observable at the open); `TARGET_INTRABAR`
     / `STOP_INTRABAR` / `AMBIGUOUS_SL_FIRST` keep `candle.close_time`; a
     lower-timeframe gap uses that lower candle's `open_time`. Exit prices and
     classifications unchanged.
  3. **Persisted policy breakdowns.** `backtest_runs.metrics_json` now stores,
     per TP policy, `overall` **and** `by_symbol` / `by_timeframe` / `by_side`
     as deterministic `[[key, group], …]` arrays (JSONB-order-stable), Decimals
     as canonical strings — sufficient to reconstruct the report's breakdown
     summaries. No migration change; no per-trade rows.
  4. **Strengthened persistence boundary.** Every failure after entering
     `persist_backtest_run` (report-coherence validation, canonical config /
     metrics serialization, DB configuration, SQLAlchemy / DB write) becomes
     `BacktestPersistenceError` except an already-raised one; chaining
     preserved; no secret / URL in the message. Pre-insert validation now also
     checks the four pipeline versions against the authoritative constants,
     canonical `base_series` keys, `symbols`/`timeframes` derived exactly from
     `base_series`, the `dataset_version` format (never recomputed), and
     timezone-aware UTC `start_date <= end_date`.
- **Reason:** external Phase 7 review — two methodology-correctness issues + two
  persistence/audit-completeness gaps. Final integrity patch §§1-4.
- **Status:** ACCEPTED
- **Date:** 2026-09-10

### D52 — Phase 8 baseline evaluation: frozen protocol; official experiment BLOCKED by real Binance gap
- **Decision:**
  1. **Frozen evaluation protocol** `baseline-eval-v0.1`
     (`services/engine/research/phase8/protocol.py`): official window
     `2022-01-01T00:00:00Z .. 2026-01-01T00:00:00Z`, four calendar years,
     BINANCE/CRYPTO, BTCUSDT/ETHUSDT/BNBUSDT/SOLUSDT × M15/H1/H4, exact expected
     counts (`M15 140256`, `H1 35064`, `H4 8766` per symbol; `736344` total),
     four cost scenarios (`ZERO_COST_DIAGNOSTIC`/`BASE`/`STRESS_MEDIUM`/
     `STRESS_HIGH`, `BASE == BACKTEST_V0_1`), calendar buckets 2022–2025, sample
     guardrails 100/30, `mirror-direction-v0.1` naive benchmark, 15-item leakage
     review, and the §31/§32 disposition rules — all fixed before any result.
  2. **Research-only code** under `services/engine/research/phase8/` +
     `services/engine/tests/phase8/` (42 deterministic tests, no live HTTP).
     Acquisition uses **only** the accepted Phase 2 `MarketDataService` /
     `BinanceSpotProvider` (deterministic ≤ 45000-candle chunks, fixed
     `reference_time = 2026-01-01T00:00:00Z`, whole-series `validate_sequence` +
     exact-count check, canonical gzipped-JSONL snapshots hashed over the
     uncompressed bytes, `phase8-dataset-v1` manifest). Evaluation is
     memory-bounded per symbol and reuses `run_backtest` / `resolve_target` /
     `execute` / `group_metrics` / `canonical_decimal` verbatim; cost
     re-pricing is proven equivalent to a full `run_backtest(config=...)` rerun.
     No new migration, no new dependency, no HTTP endpoint. Frozen-code audit vs
     `faf2569c76edef7e65054cbe48fa47c362f5c619` is clean under `app/features`,
     `app/signals`, `app/risk`, `app/backtest`, migrations `0001`/`0002`.
  3. **Official experiment BLOCKED, not fabricated.** Binance Spot halted all
     trading for ~90 minutes on 2023-03-24 and never backfilled the 15-minute
     klines, leaving a real 5-candle M15 gap (`12:45..13:45Z`) in every official
     symbol. The frozen exact-count contract cannot be satisfied, and Phase 8's
     rules forbid filling / interpolating / substituting a source. Per the
     prompt (§34/§37/§45/§52) the result is `Status: BLOCKED` with the exact
     command/error recorded; **no empirical baseline numbers were produced**.
     Phase 8 stays ACTIVE; Phase 9 stays LOCKED. Any unblock (documented gap
     exception, different window, or an approved gap-free source) is a protocol
     change requiring a new `baseline_evaluation_version` and external approval.
- **Reason:** Phase 8 prompt §§4-52; master spec §17 baseline-evaluation gate.
  A blocked/negative baseline outcome is a valid scientific result.
- **Status:** ACCEPTED (protocol + code); experiment BLOCKED
- **Date:** 2026-09-11

### D53 — Phase 8 v0.2: documented exchange-halt exclusion, segmented evaluation
- **Decision:** external review accepted `baseline-eval-v0.1` as legitimately
  BLOCKED and approved a **new** protocol `baseline-eval-v0.2` — a documented,
  predeclared **exchange-halt exclusion with segmented evaluation** — rather than
  filling candles, interpolating, substituting a provider/exchange, or shortening
  the multi-year window.
  1. **Versioned, not mutated.** v0.1 is preserved verbatim
     (`research/phase8/protocol.py` + `results/DATASET_ACQUISITION_BLOCKED.md`,
     BLOCKED); v0.2 lives in `research/phase8/protocol_v0_2.py`.
     `BASELINE_EVALUATION_VERSION = "baseline-eval-v0.2"`,
     `PHASE8_DATASET_PREFIX = "phase8-dataset-v2"`. `mirror-direction-v0.1`, the
     outer 2022–2025 window, symbols, timeframes, cost scenarios, guardrails,
     calendar buckets, and the TP gates are inherited **unchanged**.
  2. **Frozen incident exclusion** `BINANCE_SPOT_2023_03_24`, interval
     `[2023-03-24T08:00Z, 2023-03-24T16:00Z)` — fixed, H4-aligned (so M15/H1/H4
     share segment boundaries and no H4 base candle straddles it), and
     deliberately broader than the raw missing-open set. It is a protocol rule,
     not a data-cleaning heuristic; no candle inside it is ever supplied to
     Phase 7.
  3. **Two official segments** `SEGMENT_A [2022-01-01, 2023-03-24T08:00)` and
     `SEGMENT_B [2023-03-24T16:00, 2026-01-01)`, each independently satisfying
     Phase 7 (gap-free, canonical close-time, exact spacing), **never
     concatenated**. Frozen expected *included* counts: `M15 140224`, `H1 35056`,
     `H4 8764` per symbol; `736176` total. Protocol-excluded bars are not
     described as "missing data".
  4. **Segmented Phase 7 run.** Per symbol, `run_backtest()` runs twice (one per
     segment, M15+H1+H4 base); eight Phase 7 `dataset_version`s
     (symbol × segment); trades aggregated deterministically. Segment-boundary
     consequences are reported, not hidden: Phase 3 warm-up restarts at
     SEGMENT_B; SEGMENT_A signals whose holding horizon would cross the incident
     become `INSUFFICIENT_DATA`; indicator state is never carried across the
     outage.
  5. **Three pre-run corrections** to the Phase 8 harness (research code only,
     no production contract touched):
     - outlier `expectancy_without_top_1pct_positive_trades` removes only
       `min(k, n_positive)` of the **highest positive** net-R observations
       (`k = max(1, ceil(n·0.01))`), never a loss; equals the base expectancy
       when there are no positives;
     - all empirical sign / threshold decisions are Decimal-exact — no
       `float(...)` in `analysis` / `evaluate` / `report`;
     - one `LeakageEvidence` object, derived from the run (official counts,
       per-series + per-symbol/segment Phase 7 hashes, a live frozen-code audit
       vs `faf2569…`, no parameter search, the accepted no-lookahead test, no
       forbidden source), is consumed by **both** the gate/disposition and
       `LEAKAGE_REVIEW.md` — no hardcoded `leakage_has_fail=False`.
  6. **Mandatory real run.** v0.2 is only `REVIEW_PENDING` after the official
     segmented acquisition + evaluation actually completes and evidence is
     generated. Another unexpected in-segment provider gap → BLOCKED again, with
     no new exception invented.
- **Result:** the official v0.2 experiment completed — `736176 / 736176`
  included candles, reconciliation all 33 checks OK, leakage review all 15 items
  PASS (live frozen-code audit vs `faf2569…` passed). `186158` accepted signals;
  BASE net expectancy ≈ −0.27 R and net profit factor ≈ 0.53 for every TP
  policy, negative in every symbol / timeframe / side / calendar year. Per §31
  every TP policy is `NOT_SUPPORTED`; per §32 the overall research disposition is
  **`NOT_SUPPORTED`** — a valid negative outcome: `trend-baseline-v0.1` under
  `backtest-v0.1` has no historical evidence of positive net expectancy after
  the predefined BASE costs. This is not production readiness, financial advice,
  or a future-profitability statement, and it selects no TP policy as a default.
  Evidence: `research/phase8/results/baseline-eval-v0.2/`.
- **Reason:** Phase 8 v0.2 unblock prompt §§1-27; master spec §17 baseline gate.
- **Status:** ACCEPTED (protocol + code + harness corrections); v0.2 experiment
  completed with a `NOT_SUPPORTED` disposition.
- **Date:** 2026-09-11

### D54 — Phase 8 v0.2 leakage frozen-code audit: repo-root path bug fix
- **Decision:** fix a real correctness bug found in already-accepted
  `research/phase8/leakage.py` (part of `baseline-eval-v0.2`, commit
  `a6382c16`): `_REPO_ROOT` was computed as `Path(__file__).resolve().parents[3]`
  = `.../VSignal/services` instead of the actual git repo root
  `.../VSignal`. Since `_frozen_code_audit()`'s pathspecs
  (`services/engine/app/features/`, …) are repo-root-relative, running
  `git diff` with that wrong `cwd` meant the pathspecs never matched anything
  under `.../VSignal/services/services/...`; Git silently treats an unmatched
  pathspec as "no changes" and exits `0` with empty output rather than erroring
  — so leakage item 9 ("Strategy/risk/backtest code not changed to improve
  metrics"), a **leakage-critical** item, reported `PASS` unconditionally,
  never because a real audit ran. Verified directly: appending a real line to
  a frozen file (`app/features/__init__.py`) and calling
  `_frozen_code_audit()` still returned `PASS` before the fix, and correctly
  returned `FAIL` with the actual diff after changing `parents[3]` to
  `parents[4]`; a clean tree still returns `PASS`. Added
  `tests/phase8/test_leakage_frozen_audit.py` (repo-root identity +
  real-diff-detection regression, always restores the file, never
  git add/commit).
- **Why no evidence regeneration:** the fix does not change the audit's output
  message format, and the frozen production paths genuinely have not changed
  since `faf2569c76ed` — re-running the full official `baseline-eval-v0.2`
  evaluation would reproduce byte-identical committed evidence (same PASS, same
  message text). The already-committed `BASELINE_EVALUATION.json` /
  `LEAKAGE_REVIEW.md` and the `NOT_SUPPORTED` disposition are therefore
  unchanged and not regenerated; only the audit's future correctness (it can
  now actually detect a real frozen-path diff) is fixed.
- **Reason:** found while independently re-verifying Phase 8 v0.2's leakage
  machinery ahead of Research Interlude R1; a leakage-critical check that can
  never fail is a real defect regardless of whether it happened to report the
  right answer this run.
- **Status:** ACCEPTED
- **Date:** 2026-09-11

### D55 — Research Interlude R1: baseline diagnosis, ≤3 candidate hypotheses
- **Decision:** diagnose why the accepted `baseline-eval-v0.2` baseline's small
  pre-cost edge disappears after BASE costs, using only the already-observed
  2022-2025 dataset (discovery only), and propose at most three candidate
  hypotheses for a future `trend-baseline-v0.2` / `risk-v0.2` — diagnosis and
  candidate design only, no new strategy implemented.
  `research/baseline_diagnosis/` (`baseline-diagnosis-v0.1`): reuses the
  accepted Phase 3→4→5→7 pipeline and the Phase 8 v0.2 segmented snapshots;
  replays each accepted trade to re-derive the score/feature/risk-geometry
  context `BacktestTrade` does not persist, asserting the replay reproduces
  the accepted identity exactly; every outcome (WIN/LOSS/EXPIRED/
  INSUFFICIENT_DATA, resolution, gross R, net R) is taken verbatim from the
  accepted trade, never recomputed. A frozen future holdout
  (`2026-01-01T00:00:00Z .. 2026-09-01T00:00:00Z`) is reserved and a runtime
  guard refuses any diagnostic timestamp on/after it.
- **Reconciliation discipline:** the accepted `baseline-eval-v0.2` evaluation
  is reproduced from the collector's own runs (never a second redundant
  segmented backtest) and diffed byte-for-byte against the committed
  `BASELINE_EVALUATION.json` — 86 checks, all OK, including every `by_symbol`
  / `by_timeframe` / `by_side` net-expectancy bucket, not just the overall
  figure.
- **Real bug found and fixed during this work (Decimal summation order):**
  ``Decimal`` addition rounds to the ambient 28-significant-digit context
  precision on every step, so a sequential mean over ~186k trades is
  summation-order-dependent at that boundary. The collector's first
  multi-symbol aggregate (symbol-major insertion order) reproduced every
  individual trade's outcome correctly (verified directly, 0/186158
  mismatches against Phase 8's own repriced values) yet still diverged from
  the committed overall `net_expectancy_r` once combined — because it wasn't
  sorted the same way Phase 8's own `evaluate_from_runs` sorts before
  aggregating. Fixed by sorting `collect()`'s combined records by Phase 8's
  own `(analysis_open_time, symbol, timeframe, side)` key; added a
  regression test and extended reconciliation to check every breakdown
  bucket's net expectancy exactly, not just its count.
- **Separately found and fixed (not an R1 result, a Phase 8 v0.2 audit bug):**
  `research/phase8/leakage.py`'s frozen-code audit had a repo-root path bug
  that made it report `PASS` unconditionally; see D54. CI's `actions/checkout`
  was also shallow (`fetch-depth: 1`), which would have made the same audit
  report `NOT_APPLICABLE` in CI (unable to resolve the ancestor SHA) — fixed
  by fetching full history for the engine job.
- **Result:** `186158` accepted signals (unchanged from Phase 8); BASE net
  expectancy TP1 ≈ −0.278 R, TP2 ≈ −0.275 R, TP3 ≈ −0.274 R (exact match to
  the committed evidence). Cost drag is large relative to R (cost-to-risk
  verdict **YES** for all three TP policies) and concentrated in the smallest
  `risk_distance_bps` bins; M15 contributes ~76% of accepted signals at the
  smallest median R-in-bps and the largest absolute cost drag; score
  monotonicity is **MIXED** (net expectancy does not rank cleanly across
  score 4..8). Three candidates (stronger score threshold, minimum
  risk-distance-bps filter, H1/H4-only scope) each improve discovery net
  expectancy over the full baseline and improve across all 4 symbols, but
  remain net-negative and improve 0/4 calendar years — all ranked
  `SECONDARY`, none `PRIMARY`. **Recommended next action:**
  `MORE_DIAGNOSIS_REQUIRED`. No candidate implemented; the 2026 holdout was
  not accessed.
- **Reason:** R1 prompt §§1-35; master spec §17 baseline gate; the
  discovery/holdout separation exists specifically to prevent turning this
  diagnosis into post-hoc overfitting.
- **Status:** ACCEPTED (protocol + code + real diagnosis run completed)
- **Date:** 2026-09-11

### D56 — Phase 11: leakage-resistant ML dataset pipeline (`ml-dataset-v0.1`)
- **Decision:** following R1's external review decision
  `ABANDON_RULE_BASELINE_REDESIGN_AND_PROCEED_TO_ML_RESEARCH`, build Phase
  11 — a leakage-resistant meta-labeling dataset only, no model trained.
  Phase 9 (LLM Explanation) and Phase 10 (Chart Vision) recorded DEFERRED,
  not DONE. `research/ml_dataset/` (`ml-dataset-v0.1`): candidate universe
  is exactly the accepted `trend-baseline-v0.1` + `risk-v0.1` signals on the
  Phase 8 v0.2 discovery data (no Phase 4 `NO_TRADE`, no invented plans);
  label `tp1-barrier-success-v0.1` (TP1 `WIN->1`, `LOSS`/`EXPIRED->0`,
  `INSUFFICIENT_DATA->` unlabeled) taken verbatim from the accepted
  `BacktestTrade` — no second barrier resolver; 26 frozen causal feature
  columns (`ml-features-v0.1`, no absolute price level); `identity`/
  `features`/`label`/`audit` kept explicitly separate so a loader cannot
  flatten future fields into `X`; deterministic `row_id`
  (`vsignal-ml-row-v1:<sha256>`); canonical sorted-key JSONL hashing
  (`vsignal-ml-dataset-v1:<sha256>`); chronological, purged walk-forward
  splits (`ml-chronological-split-v0.1`) using the maximum theoretical
  label horizon (`expires_at`), never actual early `occurred_at`; no
  preprocessing/scaler/encoder/rebalancing; 17-item leakage audit; frozen
  2026-01-01..2026-09-01 holdout reserved and never accessed; Phase 12
  model-development protocol pre-registered in
  `docs/ML_MODEL_DEVELOPMENT_PROTOCOL.md` (declared, not executed).
- **Result:** the real 2022-2025 build completed — `186158` candidate rows,
  `186075` labeled (`83` unavailable, exact match to Phase 8); positive
  (TP1 WIN) `22165` / negative `163910` (positive rate ≈ 0.119); WF1
  train/validation `49652`/`47318` (purged 75/38); WF2 `97045`/`45566`
  (purged 38/58); internal refit/test `142649`/`43343` (purged 58/25).
  42/42 reconciliation checks OK against committed Phase 8 evidence;
  leakage audit 17/17 PASS; 2026 holdout not accessed. Dataset:
  `vsignal-ml-dataset-v1:2a0225b068e5d5da1e33ecbfe5dea749a409e21bbe026980cd7a7ff7bdfd5d78`.
  A real second build from the same verified snapshots reproduced an
  identical row count/order/hash/`dataset_version` (§29 determinism).
- **Reason:** Phase 11 prompt §§1-47; master spec §20 predictive ML;
  R1's accepted recommendation to proceed to ML research.
- **Status:** ACCEPTED (protocol + code + real dataset build completed)
- **Date:** 2026-09-11

### D57 — Phase 11 acceptance cleanup: model-input contract + test-count fix
- **Decision:** following Phase 11's external leakage/schema review
  acceptance, apply two documentation/contract cleanups, with **no** Phase 11
  dataset rebuild and **no** evidence change:
  1. **Test-count correction.** The PostgreSQL CI total was stale (`944`);
     the actual GitHub Actions result for `a8d8a240...` is `946`. The two
     post-acceptance leakage-audit regression tests
     (`tests/phase8/test_leakage_frozen_audit.py`, added alongside D54) were
     always collected and counted by pytest, but the Phase 8 subtotal used
     in the documentation's manual arithmetic had omitted them (`67` instead
     of `69`); `docs/TESTING_STRATEGY.md`, `docs/ROADMAP.md`, and
     `docs/BASELINE_EVALUATION.md` corrected
     (`460+127+174+69+54+62=946` for `a8d8a240...` itself). This very
     cleanup then adds 6 more tests (item 4 below), so the documentation
     reflects the resulting current total:
     `460+127+174+69+54+68=952` with PostgreSQL; locally
     `863 passed + 89 skipped` without one.
  2. **Explicit Phase 12 model-input contract.** The frozen model input is
     **both** the 26 `MODEL_FEATURE_COLUMNS_V0_1` numeric/boolean fields in
     `row.features` **and** the 3 categorical context fields
     (`symbol`/`timeframe`/`side`) in `row.identity` — the latter are known
     at prediction time and are a valid model input despite living outside
     `features`; they must not be discarded. Categorical encoding remains a
     Phase 12 concern, fit on **TRAIN data only**; Phase 11 performs no
     encoding. Clarified in `docs/ML_DATASET_SPEC.md` and
     `docs/ML_MODEL_DEVELOPMENT_PROTOCOL.md`.
  3. **Unambiguous loader contract.** Added
     `research.ml_dataset.loader.load_labeled_model_rows(...)` (alongside the
     existing `load_labeled_feature_rows`), returning an explicit
     `ModelInputRow(numeric_features, categorical_context, label, row)` so a
     Phase 12 consumer cannot accidentally select only `row.features` and
     silently drop `symbol`/`timeframe`/`side`. Also added
     `categorical_context_of(row)`. Both reuse the existing fold-eligibility
     (`_eligible`) and holdout-rejection logic unchanged.
  4. **Tests.** 6 new tests (`tests/ml_dataset/test_loader.py`,
     `test_dataset_version.py`) proving: categorical context is exactly
     `{symbol, timeframe, side}`; the full model-input contract never
     contains a future/audit/label field; fold eligibility via the new
     loader matches `SPLIT_MANIFEST.json`'s own counts; the new loader still
     rejects a holdout row; and the **committed** dataset hash
     (`vsignal-ml-dataset-v1:2a0225b068e5d5da1e33ecbfe5dea749a409e21bbe026980cd7a7ff7bdfd5d78`)
     is read from the existing manifest file and asserted unchanged (no
     rebuild).
- **Reason:** Phase 11 Acceptance Cleanup prompt; external review found the
  documentation stale and the model-input contract implicit enough that a
  Phase 12 implementation could accidentally drop the categorical fields.
- **Status:** ACCEPTED
- **Date:** 2026-09-11

### D58 — Phase 12A: walk-forward predictive model development (`ml-model-development-v0.1`)
- **Decision:** build and freeze a preferred predictive-model filter over
  the accepted `trend-baseline-v0.1`/`risk-v0.1` candidate universe, trained
  and selected on the Phase 11 WF1/WF2 development folds **only** — the 2025
  `INTERNAL_TEST` and the 2026 external holdout are never read in Phase 12A.
  `research/ml_model/`: frozen model input (26 `MODEL_FEATURE_COLUMNS_V0_1`
  + 3 categorical context fields via `load_labeled_model_rows`, unchanged);
  fresh preprocessing fit per fold (one-hot on the frozen canonical
  categories with `handle_unknown="error"`, `StandardScaler` TRAIN-only for
  Logistic Regression, raw values for XGBoost; no imputation/SMOTE/
  rebalancing; `class_weight`/`scale_pos_weight` not used in v0.1); frozen LR
  grid (`LR_C_0_1`/`LR_C_1`/`LR_C_10`) and XGBoost grid (4 `max_depth`/
  `learning_rate` configs, `n_jobs=1`, `tree_method="hist"`,
  `random_state=1729`, no early stopping); hyperparameters selected on
  WF1+WF2 classification metrics alone (mean PR AUC, then log loss/Brier/
  lexicographic id) — no economic metric, no 2025; frozen 8-value threshold
  grid with a 1000-row-per-fold minimum-sample eligibility rule; threshold
  and then model-family ranked by worst-fold BASE net expectancy, then mean
  STRESS_MEDIUM, then mean BASE profit factor (then mean PR AUC for family,
  retention for threshold), frozen strictly in that order before the next
  freeze; economics reuse the accepted Phase 7 `execute()` directly — BASE
  net R taken verbatim from the Phase 11 audit, STRESS_MEDIUM repriced by
  reconstructing the exact theoretical exit price from the committed
  `gross_r` (the exact algebraic inverse of Phase 7's own
  `gross_pnl = exit_reference - reference_entry`) and re-pricing through
  that same `execute()` — never a second cost formula; the full unfiltered
  fold candidate set reported as the frozen comparator; concentration
  diagnostics with the frozen 70%/85%/70% warning thresholds (warnings only,
  never auto-failing); naive constant-probability comparator per fold, never
  given an economic threshold; no calibration, no field named `confidence`,
  no feature-selection redesign; an explicit 2025-development-boundary guard
  (`reject_non_development_timestamp`) enforced in addition to, never
  instead of, Phase 11's own 2026 holdout guard; a 23-item leakage audit (all
  items leakage-critical); a real second end-to-end development run required
  to reproduce identical selected configs/family/threshold/row-ids and
  metrics within tolerance.
- **Dependencies:** added the optional `ml` extra
  (`scikit-learn>=1.6,<2.0`, `xgboost>=2.1,<4.0`) — the first ML libraries in
  the project, research-only, no production inference code under `app/`, no
  pandas. CI installs `.[dev,ml]`; full history fetch already required for
  the Phase 8 leakage audit covers the Phase 12A audit's own `git diff`
  starting SHA too.
- **Result:** the real WF1/WF2 development run completed (reproducible — a
  second independent run matched exactly). `BEST_LR_CONFIG = LR_C_10` (mean
  PR AUC ≈ 0.173), `BEST_XGB_CONFIG = XGB_D3_LR005` (mean PR AUC ≈ 0.176);
  both winners' best eligible threshold = `0.20` (selecting 2149/1533 rows in
  WF1/WF2 validation; thresholds ≥ 0.25 are
  `THRESHOLD_INELIGIBLE_LOW_SAMPLE`). Preferred:
  **`LOGISTIC_REGRESSION` / `LR_C_10` / `0.20`**. The filter improves BASE
  net expectancy over the unfiltered baseline in both folds (WF1 −0.241 vs
  baseline −0.362; WF2 −0.131 vs baseline −0.253) and clears the naive
  comparator on PR AUC (> prevalence in both folds), but stays net-negative
  and PF < 1 in both folds. Development gate: A/E/F PASS, B/C/D FAIL →
  **`NOT_SUPPORTED_FOR_INTERNAL_TEST`** — a valid negative research outcome,
  not an implementation failure. Leakage audit 23/23 PASS. No concentration
  warning. 2025 `INTERNAL_TEST` and the 2026 holdout were not accessed; per
  the Phase 11 preregistration, Phase 12A stops here rather than reading 2025
  "to see what happens" after a negative gate.
- **Reason:** Phase 12A prompt §§1-48; Phase 11's own preregistration
  requiring model/threshold selection to be frozen on WF1/WF2 alone before
  any 2025 result can exist; master spec §20 predictive ML, §21 calibration
  (deferred to Phase 13).
- **Status:** ACCEPTED (protocol + code + real development run completed;
  Phase 12B remains locked pending external review)
- **Date:** 2026-09-11

### D59 — Phase 12R: cost-aware economic target (`ml-economic-target-v0.1`)

- **Decision:** with Phase 12A externally reviewed and accepted as a valid
  negative result, test whether training directly on the realized,
  already-cost-adjusted TP1 BASE net R — instead of Phase 12A's binary
  TP1-success label — produces positive after-cost expectancy on the same
  WF1/WF2 development data. New package
  `research/ml_economic_target/`: `ECONOMIC_MODEL_PROTOCOL_VERSION =
  "ml-economic-target-v0.1"`, `ECONOMIC_TARGET_VERSION =
  "tp1-base-net-r-v0.1"`. Primary target `y_base_net_r =
  Decimal(row.audit["tp1_net_r_base"])` taken verbatim — never recomputed,
  never a second cost formula, never a new execution formula; a row is
  target-available only under the same `label_available` rule Phase 11/12A
  already enforce (TP1 outcome ≠ `INSUFFICIENT_DATA`). Model input X
  unchanged: exactly the frozen 26 `MODEL_FEATURE_COLUMNS_V0_1` + 3
  categorical context fields, reused via Phase 12A's own
  `design_matrix_columns()`/`fit_categorical_encoder`/`fit_numeric_scaler`
  unmodified — no economic/audit/future field ever enters X. Same
  2025-development-boundary guard (`reject_non_development_timestamp`)
  wired into the target-extraction layer, in addition to Phase 11's own
  2026 holdout guard. Frozen Ridge Regression grid
  (`RIDGE_A_0_1`/`RIDGE_A_1`/`RIDGE_A_10`, fresh per-fold TRAIN-only
  `StandardScaler`) and XGBoost Regression grid (`XGBR_D3_LR005`/
  `XGBR_D3_LR010`/`XGBR_D5_LR005`/`XGBR_D5_LR010`, same depth/learning-rate
  grid as Phase 12A's classifier, `objective="reg:squarederror"`,
  `n_jobs=1`, `random_state=1729`, no early stopping); hyperparameters
  selected on WF1+WF2 regression metrics alone (lowest mean MAE, then
  RMSE/Spearman/lexicographic id) — no economic metric, no 2025. Frozen
  retention-policy grid `TOP_05`/`TOP_10`/`TOP_20`/`TOP_30`: TRAIN
  predicted-score cutoff via `numpy.quantile(train_predictions,
  1-retention_fraction, method="higher")`, applied to validation as
  `predicted_net_r >= cutoff`, with the same 1000-row-per-fold minimum
  eligibility rule as Phase 12A's threshold grid — validation predictions
  never influence the cutoff. Retention-policy and then model-family ranked
  by worst-fold BASE net expectancy, then mean STRESS_MEDIUM, then mean
  BASE profit factor, then mean Spearman (Ridge preferred on an exact tie),
  frozen strictly in that order before the next freeze. Economics reused by
  identity from `research.ml_model.economics` (`reprice_row`,
  `economics_for_subset`, `concentration_for_subset`, `retention_rate`,
  `BASE_CONFIG`/`STRESS_MEDIUM_CONFIG`) — not a copy, never a second cost
  formula. Comparator A: the full unfiltered fold candidate set. Comparator
  B: Phase 12A's accepted preferred classifier result, read directly from
  its committed `MODEL_FAMILY_SELECTION.json` — descriptive only, never used
  to alter the Phase 12R grid. A 29-item leakage audit (all items
  leakage-critical except the `NOT_APPLICABLE` no-calibration item: 28 PASS,
  1 `NOT_APPLICABLE`, 0 FAIL, 0 critical FAIL), including
  an empty `git diff` against the Phase 12A starting SHA
  (`98da38317bac1147b4c8da206c2a024b9001b52f`) for `app/`, `alembic/`, and
  all four prior accepted evidence directories (now including Phase 12A's
  own `research/ml_model/results/`); a real second end-to-end development
  run required to reproduce identical selected configs/policy/family/row-ids
  and metrics within tolerance.
- **Dependencies:** added
  `services/engine/research/constraints-ml-v0.1.txt` pinning the exact
  versions the real Phase 12A run used (`numpy==2.5.3`,
  `scikit-learn==1.9.1`, `xgboost==3.4.1`); `verify_dependency_versions()`
  checks these exactly and raises before the real run proceeds — no new ML
  library, no unrelated production dependency change.
- **Result:** the real WF1/WF2 development run completed (reproducible — a
  second independent run matched exactly). `BEST_RIDGE_CONFIG =
  RIDGE_A_0_1` (mean MAE ≈ 0.829, mean Spearman ≈ 0.166),
  `BEST_XGBR_CONFIG = XGBR_D3_LR005` (mean MAE ≈ 0.812, mean Spearman ≈
  0.209); both winners' best eligible retention policy = `TOP_20`
  (`TOP_05`/`TOP_10` ineligible: < 1000 selected in at least one
  validation fold). Preferred: **`RIDGE_REGRESSION` / `RIDGE_A_0_1` /
  `TOP_20`**. The `TOP_20` filter improves BASE net expectancy over the
  unfiltered baseline in both folds (Ridge: WF1 −0.134 vs baseline −0.362;
  WF2 −0.134 vs baseline −0.253) and both winners show real positive
  Spearman rank correlation with realized net R in both folds, but BASE net
  expectancy stays negative and BASE net profit factor stays < 1 in both
  folds. Development gate: A/E/F PASS, B/C/D FAIL →
  **`NOT_SUPPORTED_FOR_INTERNAL_TEST`** — a second, consistent valid
  negative research outcome under a different training objective, not an
  implementation failure. Both winning configs do not uniformly beat the
  naive TRAIN-mean MAE comparator: XGBoost Regression beats it in both
  folds, but Ridge beats it only in WF1 and is slightly worse than naive in
  WF2 — the evidence for real ranking signal is the positive Spearman
  correlation in both folds, not a clean naive-MAE win in every fold.
  Leakage audit: 28 PASS, 1 `NOT_APPLICABLE`, 0 FAIL, 0 critical FAIL. 2025
  model performance: `UNCONSUMED` (no 2025 target statistics, model
  predictions, regression/classification metrics, economic metrics,
  threshold/filter-policy selection, or model selection computed or used;
  the frozen Phase 11 dataset file may be parsed only for integrity / fold
  filtering); 2026 external holdout: `UNTOUCHED`. Per the Phase 12R
  prompt's own stop rule (§24), Phase 12R stops here rather than reading
  2025 "to see what happens" after a negative gate, and does not begin
  Phase 12B.
- **Reason:** Phase 12R prompt §§1-42; Phase 12A's classifier had real
  ranking signal (PR AUC > prevalence) but no positive expectancy, raising
  the question of whether the proxy classification objective — rather than
  the underlying economics — was the limiting factor; testing the economic
  quantity directly, on the same frozen development data, isolates that
  variable while changing nothing else (same features, same folds, same
  cost model, same 2025/2026 guards).
- **Status:** DONE / ACCEPTED (protocol + code + real development run
  completed with disposition `NOT_SUPPORTED_FOR_INTERNAL_TEST`; externally
  reviewed and accepted; Phase 12B remains `LOCKED / DO NOT RUN`)
- **Date:** 2026-09-11

### D60 — Phase 12R acceptance cleanup: documentation corrections, R2 next-step recorded

- **Decision:** following external review, correct three Phase 12R
  documentation wording issues that do not change the accepted evidence,
  model selection, development gate, or disposition — (A) the naive
  MAE-comparator claim overstated both winners as beating naive in both
  folds (Ridge is slightly worse than naive in WF2); (B) "2025/2026 not
  accessed" was too broad, since the frozen Phase 11 dataset file may be,
  and is, parsed for integrity/fold filtering — replaced with `2025 MODEL
  PERFORMANCE = UNCONSUMED` (no 2025 target statistics/predictions/metrics/
  selection computed or used) + `2026 EXTERNAL HOLDOUT = UNTOUCHED`; (C) an
  unsupported "TP2/TP3/partial paths and stop slippage" explanation for
  old-negative-but-net-positive rows was replaced with the accepted
  evidence: positive-net-R rate ≈ `99.68%` for `WIN`, `0%` for `LOSS`, ≈
  `39.58%` for `EXPIRED` — the effect is fully explained by `EXPIRED`
  outcomes. Leakage-audit wording corrected from "29/29 PASS" to "28 PASS,
  1 `NOT_APPLICABLE`, 0 FAIL, 0 critical FAIL" throughout. Phase 12R marked
  `DONE / ACCEPTED`; Phase 12B remains `LOCKED / DO NOT RUN`. The external
  review's next research direction is recorded as a pointer only — **R2 —
  Candidate Universe Redesign**, **NEXT / LOCKED pending external
  kickoff**, not `ACTIVE` — without defining or implementing any R2
  protocol detail (label/horizon/model-family/direction-encoding/
  class-construction/sampling/target/dataset-version remain undecided,
  reserved for a separate externally reviewed R2 prompt).
- **Scope:** documentation only. No Phase 12R accepted result artifact
  under `services/engine/research/ml_economic_target/results/` was
  modified (verified byte-identical by SHA-256 before/after); no research
  selection/model code changed; the Phase 12R real experiment was not
  rerun; 2025 model performance was not computed or used; 2026 was not
  accessed; Phase 12B was not begun; R2 was not begun.
- **Reason:** Phase 12R Acceptance Cleanup prompt; external review found
  the three wording issues during its review of D59's evidence.
- **Status:** ACCEPTED (documentation-only cleanup commit)
- **Date:** 2026-09-11

### D61 — R2A: independent full-market direction dataset (`r2-full-market-dataset-v0.1`)

- **Decision:** with Phase 12A and Phase 12R both externally reviewed and
  accepted as valid negative results, test the R2 hypothesis that the ML
  studies may have been constrained not by the model/target but by
  `trend-baseline-v0.1`'s own candidate universe, which `baseline-eval-v0.2`
  already found economically unsupported. Implement **R2A only**: build and
  freeze a new, independent candidate universe and dataset. **No model is
  trained in R2A**; R2B (model development on this dataset) remains locked
  pending external schema/leakage review. New package
  `research/r2_dataset/`: `R2_DATASET_PROTOCOL_VERSION =
  "r2-full-market-dataset-v0.1"`, `R2_FEATURE_SCHEMA_VERSION =
  "r2-market-features-v0.1"`, `R2_LABEL_VERSION =
  "r2-first-touch-direction-v0.1"`, `R2_SPLIT_VERSION =
  "r2-chronological-split-v0.1"`. Candidate universe: every closed,
  feature-ready (`FeatureRow.is_ready`) candle in the approved 2022–2024
  segments is a prediction opportunity —
  `trend-baseline-v0.1`/`risk-v0.1` never gate row inclusion, the defining
  R2 change; `research/r2_dataset/collector.py` never imports or calls
  `app.signals.evaluate_signal()` or `app.risk.evaluate_risk()`, verified
  both by source inspection and by a real test that breaks both in the test
  environment and shows identical candidate rows still result. New,
  independent model input: exactly 23 causal market-state features
  (`R2_FEATURE_COLUMNS_V0_1`, no absolute price level) + symbol/timeframe
  categorical context — `side`/`raw_score`/`technical_score`/
  `signal_strength` explicitly excluded (R2 is specifically testing whether
  the old baseline-gated universe was the bottleneck; reintroducing
  baseline score/side into X would weaken that independence), enforced by
  an allowlist loader, never "all numeric columns except label." New
  first-touch direction label: for label construction only,
  `reference_entry = next base candle open` (the accepted Phase 7
  next-bar-open convention, future information relative to prediction time,
  never a model feature); a symmetric causal-ATR barrier
  (`D = ATR14(t) * R2_DIRECTION_BARRIER_ATR`, `R2_DIRECTION_BARRIER_ATR =
  1.0`, requiring `ATR14(t) > 0`/`reference_entry > 0`/`lower_barrier > 0`);
  the accepted temporal-style horizon (`M15`/`H1`→12 bars, `H4`→30 bars,
  reused as an independent frozen R2 constant so a future
  `risk-v0.1` change can never silently move this label's horizon);
  `BUY`/`SELL`/`NO_TRADE`/`UNAVAILABLE` classes, open-first gap/intrabar
  evaluation with the identical gap/intrabar-timestamp convention as the
  accepted Phase 7 scan. A dedicated research-only resolver
  (`research/r2_dataset/resolver.py`), never modifying
  `app/backtest/barriers.py`: unresolved same-bar ambiguity uses the exact
  accepted lower-timeframe hierarchy (`H4`→`M15`,`H1`; `H1`→`M15`) and the
  identical temporal-completeness + exact-OHLC-reconstruction coverage
  contract, but deliberately diverges from Phase 7's `AMBIGUOUS_SL_FIRST`
  fallback — appropriate for conservative trade P&L but would bias a
  symmetric label — into `UNAVAILABLE_AMBIGUOUS`; **never a guessed
  direction**. A truncated future horizon is always
  `UNAVAILABLE_TRUNCATED`, never silently `NO_TRADE`. Reuses only the
  accepted Phase 8 v0.2 segmented snapshots
  (`phase8-dataset-v2:d219eefa267591d4fb1734fae364147c40c6e97122c07cfcb405cb47c17a73ec`),
  re-deriving the source identity directly from the local snapshot files
  with the accepted Phase 8 hashing code unmodified and comparing it to the
  frozen id before any row is built; the 2023-03-24 incident segmentation
  (`SEGMENT_A`/`SEGMENT_B`, never concatenated or crossed) is preserved
  exactly. Builds only `2022-01-01T00:00:00Z <= analysis_open_time <
  2025-01-01T00:00:00Z`; a row's `label_expires_at` is checked against that
  boundary *before* any horizon scan runs, so a row whose deterministic
  expiry would reach 2025-01-01 is marked `UNAVAILABLE_BOUNDARY` without
  ever reading a 2025 candle. Chronological, purged `r2-chronological-split
  -v0.1` WF1/WF2 folds (no 2025 fold — that period is reserved for a
  future, separately reviewed R2 protocol), purging on theoretical
  `label_expires_at`, strict inequalities throughout. A 30-item leakage
  audit (all items leakage-critical), including an empty `git diff` against
  the R2A starting SHA (`715d0bc5008de9ffc1b5b7c5ac2544119203de5d`) for
  `app/`, `alembic/`, and all five prior accepted evidence directories; a
  real second end-to-end build — with source-symbol processing order
  reversed (§38) — required to reproduce an identical dataset hash, row
  IDs, row order, class distribution, and split manifest.
- **Dependencies:** none added — R2A uses only existing project
  dependencies (no pandas, no new ML library; no model is trained).
- **Result:** the real build completed (twice, reproducibly, with reversed
  source-symbol order on the second run — identical dataset hash both
  times). `549840` candidate opportunities (== the feature-ready count in
  every symbol/timeframe/segment reconciliation cell); `545937`
  label-available (`99.29%`), `3903` unavailable (`3611` ambiguous, `216`
  boundary, `64` truncated, `12` missing-entry, `0` invalid-barrier).
  `BUY=259532` / `SELL=267327` / `NO_TRADE=19078` — roughly balanced
  BUY/SELL, as expected from a symmetric barrier; directional share ≈
  `95.8%`. WF1 train/validation `181128`/`180933`; WF2 train/validation
  `362277`/`183444`. Dataset:
  `vsignal-r2-dataset-v1:38cd94a2ad85c26dd103b487dafcce2499b2f4f21d9c4237f20887781dfeecac`.
  Leakage audit 30/30 PASS. 2025 model performance not computed or used;
  2026 not accessed. **No model trained** — R2A stops at a reviewed, frozen
  dataset per the prompt; R2B (label/horizon/model-family/direction-
  encoding/class-construction/sampling/target/dataset-version decisions)
  is not defined here and awaits a separate, externally reviewed R2B
  prompt after schema/leakage review of R2A.
- **Reason:** R2A prompt §§1-52; `baseline-eval-v0.2`'s
  `NOT_SUPPORTED` disposition on the deterministic candidate universe,
  combined with Phase 12A/12R both failing to find positive after-cost
  expectancy when ranking/filtering that same universe, raised the
  question of whether the universe itself — not the ranking/filtering
  objective — was the limiting factor; an independent full-market universe
  isolates that variable.
- **Status:** REVIEW_PENDING (protocol + code + real dataset build
  completed; no model trained; R2B remains locked pending external
  schema/leakage review)
- **Date:** 2026-09-12
- **Post-acceptance correction (D62):** `collector.py::_build_row()` read
  the next-bar entry candle before checking the 2025 boundary, so a
  late-2024 `UNAVAILABLE_BOUNDARY` row's audit could contain values derived
  from a 2025 candle; fixed, dataset regenerated
  (`vsignal-r2-dataset-v1:4916fa68a3d1249b29ab9f5838c83b8e4969837950a6503c618b4d74f8d75c3c`).
  The candidate/class-distribution numbers in this entry (`549840` /
  `545937` / `259532`/`267327`/`19078`) are unchanged by the fix — only the
  audit contents of `UNAVAILABLE_BOUNDARY` rows and the resulting dataset
  hash changed. See D62.

### D62 — R2A boundary hardening: 2025 boundary guard moved before next-bar entry read

- **Decision:** external review found a critical R2A boundary-integrity
  bug: `research/r2_dataset/collector.py::_build_row()` called
  `_reference_entry_and_atr()` — which reads `series[index + 1]`, the
  next-bar entry candle — *before* computing/checking whether the row's
  deterministic `label_expires_at` crosses the frozen 2025 development
  boundary. For a late-2024 analysis row, `series[index + 1]` can already
  be a 2025 candle, so the pre-fix code could read a forbidden 2025 open
  price and record audit values derived from it
  (`reference_entry`/`upper_barrier`/`lower_barrier`/`barrier_distance`)
  on a row that was then marked `UNAVAILABLE_BOUNDARY` anyway — contradicting
  the frozen R2A contract ("R2A must not use 2025 candles to label late-2024
  rows") and making the prior leakage-audit item 23 and build-report claim
  ("no 2025 candle is ever read to resolve a label") too strong. Fixed by
  reordering `_build_row()`: `label_expires_at` is now computed from the
  analysis candle's own close time and the frozen horizon (pure, causal,
  no future read) immediately after loading the analysis `FeatureRow`, and
  compared against `DEVELOPMENT_END` *before* `series[index + 1]`,
  `reference_entry`, `_reference_entry_and_atr()`, or `resolve_direction()`
  are ever touched. A `UNAVAILABLE_BOUNDARY` row's audit now stores
  `reference_entry`/`upper_barrier`/`lower_barrier`/`barrier_distance`/
  `occurred_at` as `null`; `atr14` is retained only because it is already
  causally available from the analysis `FeatureRow` itself (a new
  `_causal_atr14()` helper reads only `row.atr14`, never touching
  `series[index + 1]`). No frozen label/feature/split/horizon protocol
  constant changed (`r2-full-market-dataset-v0.1`, `r2-market-features-v0.1`,
  `r2-first-touch-direction-v0.1`, `r2-chronological-split-v0.1`, `±1.0`
  ATR, `M15`/`H1`→12 bars, `H4`→30 bars, `LOWER_TIMEFRAME_THEN_UNAVAILABLE`
  all unchanged) — this is an implementation/integrity correction, not a
  new label experiment. Leakage-audit item 23 rewritten to assert the
  corrected control-flow order and to empirically verify (a new
  `_boundary_rows_carry_no_future_audit()` check) that every
  `UNAVAILABLE_BOUNDARY` row's audit contains no non-null future-derived
  field — not just trusted control flow.
- **Regression tests** (`tests/r2_dataset/test_boundary_hardening.py`,
  would fail against `98e2c81e0cd5e3221d620b9d52dc4e4b5c4d6dee`): (A) a
  late-2024 row with `_reference_entry_and_atr` monkeypatched to raise
  still resolves `UNAVAILABLE_BOUNDARY` without the patched helper ever
  being called; (B) a boundary row's audit has `reference_entry`/
  `upper_barrier`/`lower_barrier`/`barrier_distance`/`occurred_at` all
  `None` (`atr14` retained, causal); (C) a sentinel object standing in for
  the forbidden 2025 next-bar candle (raises on any attribute access) is
  never touched; (D) strict-inequality boundary semantics preserved
  (`label_expires_at == DEVELOPMENT_END` → unavailable;
  one microsecond earlier → eligible).
- **Real dataset regeneration:** the full real R2A build was rerun (twice,
  with source-symbol processing order reversed on the second run,
  identical dataset hash both times). Candidate/label-available/unavailable
  counts and the BUY/SELL/NO_TRADE class distribution are **unchanged**
  from the pre-fix build (`549840` / `545937` / `3903`; `259532`/`267327`/
  `19078`; `216` boundary-unavailable) — the fix only changes what is
  *stored in the audit* for `UNAVAILABLE_BOUNDARY` rows, not which rows are
  classified as boundary-unavailable. The canonical row bytes and dataset
  hash changed as expected because the removed audit fields are part of
  the canonical row:
  - Old (contaminated): `vsignal-r2-dataset-v1:38cd94a2ad85c26dd103b487dafcce2499b2f4f21d9c4237f20887781dfeecac`
  - New (hardened): `vsignal-r2-dataset-v1:4916fa68a3d1249b29ab9f5838c83b8e4969837950a6503c618b4d74f8d75c3c`
  Leakage audit 30/30 PASS (0 FAIL, 0 critical FAIL). 2025 model
  performance not computed or used, including audit metadata for
  boundary-unavailable rows; 2026 not accessed. Empty `git diff` against
  the R2A starting SHA (`715d0bc5008de9ffc1b5b7c5ac2544119203de5d`) for
  `app/`, `alembic/`, and all five prior accepted evidence directories —
  unchanged.
- **Scope:** R2A research code/results/tests/docs only. No model trained;
  R2B not begun; no 2025 candle value used in any regenerated R2A row,
  including boundary-row audit metadata; 2026 not accessed.
- **Reason:** external review of D61's evidence found the ordering bug
  before external acceptance of R2A; R2A was still `REVIEW_PENDING`, so
  this is a pre-acceptance correction to the same phase, not a
  post-acceptance amendment.
- **Status:** REVIEW_PENDING (R2A remains pending external review; the
  hardened dataset supersedes the D61 build for review purposes)
- **Date:** 2026-09-12

### D63 — R2A acceptance: hardened full-market dataset accepted, R2B next

- **Decision:** external review accepted the hardened R2A dataset produced
  by D62. Accepted identity:
  - `dataset protocol: r2-full-market-dataset-v0.1`
  - `feature schema: r2-market-features-v0.1`
  - `label: r2-first-touch-direction-v0.1`
  - `split: r2-chronological-split-v0.1`
  - `dataset: vsignal-r2-dataset-v1:4916fa68a3d1249b29ab9f5838c83b8e4969837950a6503c618b4d74f8d75c3c`
  The earlier
  `vsignal-r2-dataset-v1:38cd94a2ad85c26dd103b487dafcce2499b2f4f21d9c4237f20887781dfeecac`
  hash is explicitly **superseded and not accepted** (D62's pre-fix build,
  whose `UNAVAILABLE_BOUNDARY` rows could carry 2025-derived audit values).
  R2A is marked `DONE / ACCEPTED`. R2B (predictive-model development over
  this accepted dataset) is recorded as a pointer only — `NEXT / LOCKED
  pending explicit external kickoff`, not `ACTIVE` — with no model
  family/decomposition/loss/class-weighting/threshold/trade-mapping/
  economic-gate/hyperparameter decision made here; those belong to a
  separate, externally reviewed R2B prompt. This is a documentation-only
  acceptance cleanup: no R2A rebuild, no evidence regeneration, no research
  code or test change beyond what D62 already made.
- **Accepted empirical facts (frozen, not recomputed):** candidate
  opportunities `549840`; label-available `545937`; unavailable `3903`;
  `BUY=259532` / `SELL=267327` / `NO_TRADE=19078`;
  `UNAVAILABLE_BOUNDARY=216`. WF1 train `181128` / validation `180933`; WF2
  train `362277` / validation `183444`.
- **Accepted methodological contract (frozen, unchanged by this cleanup):**
  candidate universe = every eligible closed feature-ready candle in
  2022–2024; no Phase 4 or Phase 5 gating; model input = 23 causal
  market-state features + symbol/timeframe, excluding
  side/raw_score/technical_score/signal_strength and all future/audit/label
  fields; label reference = next-bar open; direction barriers = entry ±
  1.0 × ATR14(t); horizon M15/H1→12 bars, H4→30 bars; labels
  BUY/SELL/NO_TRADE/UNAVAILABLE; ambiguity = lower timeframe first,
  unresolved → UNAVAILABLE, never SL-first; 2023 incident segmentation
  preserved; 2025 boundary guard runs before any next-bar read (D62); 2026
  untouched.
- **2025/2026 wording:** `2025 MODEL PERFORMANCE = UNCONSUMED` — no 2025
  candle value enters any accepted R2A development feature/label/audit row,
  and no 2025 target statistics, model predictions, model metrics,
  threshold selection, filter-policy selection, or model selection have
  been computed or used. This is a claim about the accepted R2A row
  generator specifically, not a broader claim that the Phase 8 v0.2 source
  snapshot file itself can never be parsed in an integrity/fold-filtering
  workflow (it is, for horizon lookups and for Phase 12A/12R's own reuse of
  the Phase 11 dataset file — see D59/D60 for that distinction). `2026
  EXTERNAL HOLDOUT = UNTOUCHED`.
- **Leakage:** `30/30 PASS`, `0 FAIL`, `0 critical FAIL`. Item 23
  (corrected in D62) is preserved verbatim: the theoretical-expiry 2025
  boundary guard executes before `series[index + 1]`, `reference_entry`,
  entry-derived barriers, and the future horizon scan; all 216
  `UNAVAILABLE_BOUNDARY` rows contain null `reference_entry`/
  `upper_barrier`/`lower_barrier`/`barrier_distance`/`occurred_at`.
- **Evidence immutability:** nothing under
  `services/engine/research/r2_dataset/results/` was modified by this
  cleanup (verified byte-identical by SHA-256 before/after); no prior
  accepted evidence
  (`phase8`/`baseline_diagnosis`/`ml_dataset`/`ml_model`/
  `ml_economic_target` `results/`) changed; no production/Alembic drift.
- **Scope:** documentation only. R2A dataset not rebuilt; no R2 model
  trained; R2B not begun; no 2025 model performance computed or used; 2026
  not accessed.
- **Reason:** R2A Acceptance Cleanup prompt; external review's verdict on
  the D62 hardened evidence.
- **Status:** ACCEPTED (documentation-only cleanup commit; R2A is now
  `DONE / ACCEPTED`; R2B is `NEXT / LOCKED` pending explicit kickoff)
- **Date:** 2026-09-12

### D64 — R2B: full-market predictive model development (`r2-multiclass-model-v0.1`)

- **Decision:** with R2A externally reviewed, accepted, and frozen
  (`vsignal-r2-dataset-v1:4916fa68a3d1249b29ab9f5838c83b8e4969837950a6503c618b4d74f8d75c3c`),
  implement **R2B only** — predictive-model development testing whether the
  frozen 23-causal-feature + symbol/timeframe input predicts the
  independent R2A first-touch direction label (`BUY`/`SELL`/`NO_TRADE`)
  with repeatable walk-forward value on the WF1/WF2 development validation
  periods. **R2B does not perform the 2025 internal test and makes no
  profitability claim.** New package `research/r2_model/`:
  `R2_MODEL_PROTOCOL_VERSION = "r2-multiclass-model-v0.1"`,
  `R2_PREPROCESS_VERSION = "r2-multiclass-preprocess-v0.1"`,
  `R2_ACTION_POLICY_VERSION = "r2-directional-margin-policy-v0.1"`,
  `R2_CLASS_ORDER = (BUY, SELL, NO_TRADE) -> (0, 1, 2)` — `UNAVAILABLE` is
  never a training class, excluded from every model matrix (the accepted
  R2A loader already filters to `label_available` rows only; re-verified
  defensively). Model input is exactly the accepted R2A input: the 23
  `R2_FEATURE_COLUMNS_V0_1` fields + `symbol`/`timeframe`, with
  `side`/`raw_score`/`technical_score`/`signal_strength` and every R2A
  audit/future field explicitly prohibited via an allowlist loader — no
  feature added, none dropped. Two preregistered families: multinomial
  Logistic Regression (`lbfgs`, `max_iter=3000`, `class_weight=None`;
  `R2_LR_C_0_1`/`R2_LR_C_1`/`R2_LR_C_10`) and XGBoost multiclass
  (`multi:softprob`, `num_class=3`, same fixed params/grid shape as Phase
  12A's classifier; `R2_XGB_D3_LR005`/`R2_XGB_D3_LR010`/`R2_XGB_D5_LR005`/
  `R2_XGB_D5_LR010`); `class_weight=None` throughout, no resampling/SMOTE —
  the empirical class prior (`BUY≈47.2%`/`SELL≈48.7%`/`NO_TRADE≈3.7%`) is
  preserved by design. Fresh TRAIN-only preprocessing per fold (frozen
  canonical `symbol`/`timeframe` categories, `OneHotEncoder` for both
  families, `StandardScaler` for Logistic Regression only); hyperparameters
  selected on WF1+WF2 classification metrics alone (lowest mean multiclass
  log loss, then macro PR AUC/balanced accuracy/lexicographic id) — no
  action-policy metric, no 2025. A frozen, abstaining directional-margin
  policy (`directional_margin = p(predicted_direction) -
  max(p(opposite_direction), p(NO_TRADE))`, frozen `BUY`/`SELL`/`NO_TRADE`
  tie-break order, a row predicted `NO_TRADE` never action-eligible) with
  four frozen retention policies (`TOP_05`/`TOP_10`/`TOP_20`/`TOP_30`),
  cutoffs fit via `numpy.quantile(train_margins, 1-fraction,
  method="higher")` on TRAIN-eligible rows only, `MIN_SELECTED_PER_
  VALIDATION_FOLD = 1000`. `directional_hit` is strict: a selected true-
  `NO_TRADE` row is always a miss, never a successful direction call.
  Retention-policy and then model-family ranked by worst-fold
  `directional_hit_rate`, then mean hit rate, mean Wilson 95% lower bound,
  mean `NO_TRADE` contamination (LR preferred on an exact family tie),
  frozen strictly in that order before the next freeze. A 35-item leakage
  audit (all items leakage-critical), including an empty `git diff` against
  the R2B starting SHA (`0226a2225bfb4e2a313ba83881ecb78b27029d10`) for
  `app/`, `alembic/`, and all six prior accepted evidence directories
  (including R2A's own `research/r2_dataset/results/`); a real second
  end-to-end development run required to reproduce identical selected
  configs/policy/family/cutoffs/row-ids and metrics within tolerance. No
  economic optimization (no stop-loss/take-profit/position-sizing/
  fee-threshold/risk-reward/portfolio-allocation/drawdown-gate/profit-
  factor/economic-expectancy anywhere in this package) and no probability
  calibration (no field named "confidence").
- **Dependencies:** none added — reuses the already-established research ML
  environment (`numpy==2.5.3`, `scikit-learn==1.9.1`, `xgboost==3.4.1`,
  verified exactly before the real run, same as Phase 12A/12R/R2A).
- **Result:** the real WF1/WF2 development run completed (reproducible — a
  second independent run matched exactly). `BEST_R2_LR_CONFIG = R2_LR_C_10`
  (mean log loss ≈ 0.8192), `BEST_R2_XGB_CONFIG = R2_XGB_D3_LR005` (mean log
  loss ≈ 0.8181) — both narrowly clear the TRAIN-prevalence naive
  comparator's log loss in both folds. `NO_TRADE` recall is 0 in every
  evaluated configuration — reported honestly, not hidden (`NO_TRADE`
  prevalence is only ≈3-4%, and no model ever predicts it). Preferred:
  **`XGBOOST_MULTICLASS` / `R2_XGB_D3_LR005` / `TOP_10`** — WF1: `18388`
  selected (`10.16%` retention), directional hit rate `50.51%`, Wilson 95%
  LB `49.78%`; WF2: `14956` selected (`8.15%` retention), hit rate `51.38%`,
  Wilson LB `50.58%`. Development gate: A✓ B✓ **C✗** D✓ E✓ F✓ →
  **`NOT_SUPPORTED_FOR_ECONOMIC_RESEARCH`** — the point-estimate directional
  hit rate clears 50% in both folds, but WF1's Wilson 95% lower bound
  (`49.78%`) does not, so the apparent edge is not statistically
  distinguishable from chance at the frozen confidence level; a close but
  genuine negative result, reported without further tuning. Leakage audit
  35/35 PASS. Concentration diagnostics raised no warnings (best-effort
  spread across symbol/timeframe; M15 ≈66% by volume, under the 85%
  threshold). 2025 model performance not computed or used; 2026 not
  accessed. Per the prompt's stop rule, R2B stops here: the 2025 internal
  test is not opened, no additional model family/grid/class-weighting
  scheme is added "to see what happens," and R2C (economic trade/execution
  mapping) is not opened.
- **Reason:** R2B prompt §§1-44; R2A's `baseline-eval-v0.2`-motivated
  hypothesis (an independent full-market candidate universe might reveal
  learnable directional structure the old baseline-gated universe
  couldn't) required a predictive test before any economic mapping could
  be justified; this isolates the predictive question from the economic
  question, per the project's standing discipline of never optimizing
  trading P&L before a predictive result is reviewed.
- **Status:** DONE / ACCEPTED (protocol + code + real development run
  completed with disposition `NOT_SUPPORTED_FOR_ECONOMIC_RESEARCH`;
  externally reviewed and accepted — see D65 for the predicted-side
  concentration acceptance-cleanup fix; R2C is `LOCKED / DO NOT RUN`)
- **Date:** 2026-09-12

### D65 — R2B acceptance cleanup: predicted-side concentration diagnostic hardening

- **Decision:** following external review, fix one non-blocking
  protocol-compliance omission in R2B's concentration diagnostics before
  final acceptance — `build_concentration_report()` computed `by_symbol`
  and `by_timeframe` for the preferred selected validation subsets, and
  imported `CONCENTRATION_WARN_SIDE = 0.70`, but never actually computed
  `by_predicted_side` or applied that threshold. The fix reuses the
  already-computed preferred fold-policy metrics
  (`predicted_BUY_count`/`predicted_SELL_count`/`selected_count`, already
  present in every `PolicyFoldResult.selected` dict) to compute
  `by_predicted_side = {"BUY": predicted_BUY_count / selected_count,
  "SELL": predicted_SELL_count / selected_count}` and warn only when a
  share is strictly greater than `0.70` — no new research choice, no
  change to model selection, policy selection, or the development gate. A
  defensive assertion (`selected["selected_count"] == len(selected_rows)`)
  and five new regression tests were added
  (`tests/r2_model/test_concentration.py`): predicted-side shares emitted;
  the strict `>70%` boundary (exactly `0.70` does not warn); an
  above-threshold case warns; real-count reconciliation; and the new
  assertion firing on a mismatch. A protocol-compliance note was added to
  `R2B_LEAKAGE_AUDIT.md` without inventing a new leakage item (still
  35/35 PASS).
- **Result:** regenerating R2B evidence with the fix applied reproduced
  every previously frozen result exactly — `BEST_R2_LR_CONFIG = R2_LR_C_10`,
  `BEST_R2_XGB_CONFIG = R2_XGB_D3_LR005`, both winners' preferred policy
  `TOP_10`, preferred `XGBOOST_MULTICLASS`/`R2_XGB_D3_LR005`/`TOP_10`,
  development gate A✓ B✓ **C✗** D✓ E✓ F✓ →
  `NOT_SUPPORTED_FOR_ECONOMIC_RESEARCH`, `NO_TRADE` recall `0`,
  reproducibility `all_ok=True`, and leakage audit 35/35 PASS. The new
  `by_predicted_side` evidence: WF1 predicted BUY `6938` / SELL `11450` of
  `18388` selected (`≈37.73%`/`≈62.27%`); WF2 predicted BUY `5573` / SELL
  `9383` of `14956` selected (`≈37.26%`/`≈62.74%`) — neither fold exceeds
  the `>70%` threshold, so no side-concentration warning fires in either
  fold, exactly as external review anticipated from the already-recorded
  action-policy counts.
- **Scope:** `services/engine/research/r2_model/develop.py` (concentration
  report only) and `services/engine/research/r2_model/report.py`
  (leakage-audit note + a concentration-diagnostics section in the
  development report), plus the regenerated R2B evidence files under
  `services/engine/research/r2_model/results/` and the new test file. No
  change to `services/engine/app/`, `services/engine/alembic/`, any prior
  accepted evidence directory (R2A, Phase 8, baseline diagnosis, ML
  dataset/model/economic-target), or the accepted R2A dataset hash
  (`vsignal-r2-dataset-v1:4916fa68a3d1249b29ab9f5838c83b8e4969837950a6503c618b4d74f8d75c3c`)
  — verified via an empty `git diff` against the R2B starting SHA
  (`8980ac3516fc64ea58b7a6e9085e91a5b542e223`) on all of those paths. 2025
  model performance not computed or used; 2026 not accessed; R2C not
  begun; no other model family added; no retuning of label/features/
  policies.
- **Reason:** VSignal R2B Predicted-Side Concentration Hardening +
  Acceptance Cleanup prompt; external review accepted the substantive
  `NOT_SUPPORTED_FOR_ECONOMIC_RESEARCH` result but required the
  already-specified predicted-side concentration diagnostic to actually be
  computed before marking R2B `DONE / ACCEPTED`.
- **Status:** ACCEPTED (R2B is now `DONE / ACCEPTED,
  NOT_SUPPORTED_FOR_ECONOMIC_RESEARCH`; R2C is `LOCKED / DO NOT RUN` — not
  next, since the preregistered gate failed; any future predictive
  redesign requires a separate research decision and a new externally
  reviewed protocol)
- **Date:** 2026-09-12

### D66 — Research Decision Checkpoint accepted; Option A Product Track A0 specified (`decision-support-v0.1`)

- **Decision:** with R2B's `NOT_SUPPORTED_FOR_ECONOMIC_RESEARCH` result
  accepted and every predictive research effort to date (Phase 8, R1,
  Phase 12A, Phase 12R, R2A, R2B) producing a negative or statistically
  inconclusive result, a Research Decision Checkpoint
  (`docs/RESEARCH_DECISION_CHECKPOINT.md`) synthesized that evidence into a
  three-option decision matrix and was externally accepted with the
  recommendation: **Primary — Option A**, pivot VSignal's product toward
  AI-assisted decision support; **Secondary — Option C**, pause predictive
  research; **Option B**, a genuinely new predictive hypothesis, only under
  a separate, preregistered, externally reviewed protocol. Following that
  acceptance, Product Track A0 (`decision-support-v0.1`) was specified —
  documentation only, no implementation. A0 freezes: the canonical product
  statement and forbidden-claims list (no guaranteed BUY/SELL, no validated
  profit probability/confidence, no claim AI knows future price, no proven
  edge, no personalized investment advice); a five-layer information model
  (observed data / deterministic technical analysis / user-defined scenario
  / LLM explanation / unvalidated directional research — the last never a
  product feature); terminology redesign (`Technical Bias` replaces
  "signal"/"prediction" for `signals/` `direction`; `Signal Strength` never
  relabeled "confidence"/"win probability"/"probability of profit"); seven
  product modules (Market Overview, Technical Analysis, Risk Planner, AI
  Explanation, Chart Review, Scanner, History/Journal) each mapped to
  specific frozen production engines (`features-v0.1`, `trend-baseline-v0.1`,
  `risk-v0.1`) or marked research-only; a migration table from the original
  Indonesian product concepts (Analisa Sendiri -> Technical Analysis /
  Market Analysis; Analisa Chart -> AI Chart Review; Signal Harian -> Daily
  Market Scanner / Watchlist; Riwayat -> Analysis History / Journal); a
  Chart Review reconciliation contract (`MATCH`/`SYMBOL_MISMATCH`/
  `TIMEFRAME_MISMATCH`/`STALE_CHART`/`UNREADABLE_CHART`/`MISSING_CONTEXT`/
  `DATA_CONFLICT`); a structured AI Explanation contract with five frozen
  grounding principles, a required-sections list, a six-value status enum
  (`AVAILABLE`/`UNAVAILABLE`/`TIMEOUT`/`INVALID_RESPONSE`/
  `GROUNDING_FAILURE`/`PROVIDER_ERROR`), and numeric-immutability
  enforcement requirements; a provider abstraction
  (`ExplanationProvider`/`ChartVisionProvider`, no vendor integrated); a
  proposed (unimplemented) API boundary
  (`GET /api/v1/analysis/{symbol}`, `POST /api/v1/explanations`,
  `POST /api/v1/chart-review`, `POST /api/v1/risk-plans`,
  `GET /api/v1/history`) with AI prose always in a response object separate
  from authoritative numeric fields; mandatory product/research runtime
  separation (product code never imports `research/ml_model`,
  `research/ml_economic_target`, `research/r2_dataset`, `research/r2_model`);
  Indonesian disclosure copy for technical analysis, AI explanation, chart
  review, system risk scenario, and the daily scanner; allowed product KPIs
  (analysis completion rate, AI explanation availability, AI latency,
  schema-validation failure rate, chart mismatch rate, save-to-history
  rate, scanner usage, provider error rate, data freshness failures) with
  profitability/win-rate/prediction-accuracy explicitly excluded; and the
  **A0–A7** product roadmap (A1 = old Phase 9, A2 = old Phase 10, A4 = old
  Phase 15, A6 = old Phase 14, A7 = old Phase 17; Phase 13 Probability
  Calibration remains `LOCKED / FUTURE` — there is no accepted predictive
  probability model to calibrate).
- **Scope:** documentation only. No file under `services/engine/app/`,
  `services/engine/alembic/`, `services/engine/research/*/results/`, or
  `apps/web/` was modified (verified via empty `git diff` against the
  starting reviewed HEAD, `8f51add0668ca95de9574359a49c295e10dda4a4`, on
  each of those paths). No LLM/vision provider was called or integrated; no
  frontend component was implemented; no database migration was added; no
  model was trained or retuned; R2C was not begun; Phase 12B was not run;
  2025 predictive-model performance was not accessed; 2026 was not
  accessed.
- **Reason:** VSignal Option A Product Pivot Kickoff (Product Track A0)
  prompt; the externally accepted Research Decision Checkpoint recommended
  beginning the product track, and A0 is the specification step that must
  precede any A1+ implementation.
- **Status:** A0 = `REVIEW_PENDING` (documentation complete, awaiting
  external review — not marked `DONE` before that review, per the prompt).
  A1 = `LOCKED pending external review of A0`. A2–A7 = `LOCKED / FUTURE`.
  Research status unchanged: R2A = `DONE / ACCEPTED`; R2B = `DONE /
  ACCEPTED, NOT_SUPPORTED_FOR_ECONOMIC_RESEARCH`; R2C = `LOCKED / DO NOT
  RUN`; Phase 12B = `LOCKED / DO NOT RUN`; 2025 MODEL PERFORMANCE =
  `UNCONSUMED`; 2026 EXTERNAL HOLDOUT = `UNTOUCHED`.
- **Date:** 2026-09-14

### D67 — A0 contract hardening: authoritative-input trust, risk-entry sourcing, chart numeric semantics, UX copy consistency

- **Decision:** external review found four specification inconsistencies in
  A0 that had to be corrected before A0 could be marked `DONE / ACCEPTED`
  or A1 implementation could start. All four are fixed as documentation
  hardening, with no implementation change:
  1. **Authoritative-input trust boundary.** A0's original
     `POST /api/v1/explanations` proposal allowed a client to resubmit a
     copy of `GET /api/v1/analysis/{symbol}`'s structured facts and called
     that copy "authoritative," even though a normal HTTP client can edit
     any field before resubmitting it. Frozen invariant: the explanation
     layer never trusts client-supplied authoritative facts merely because
     their JSON shape matches a server response. A1 now consumes an
     internal, server-built `AnalysisContext` via `ExplanationService` and
     requires no public `/explanations` endpoint; a future A3 public
     endpoint, if any, must resolve input via a server-resolved
     `analysis_id` snapshot or server recomputation, never arbitrary
     client-authored numbers. User-entered numbers (`POST /api/v1/
     risk-plans`) are explicitly classified `USER_DEFINED_SCENARIO`, never
     `AUTHORITATIVE_MARKET_DATA`.
  2. **System risk-scenario entry source.** `risk-v0.1` requires an
     explicit `entry_price` argument (`docs/RISK_SPEC.md`: supplied by the
     caller), but A0's `GET /api/v1/analysis/{symbol}` proposal listed only
     `symbol`/`timeframe`/`style` as input while claiming it always returns
     a system Risk Scenario — with no frozen source for `entry_price`, this
     would have forced a silent substitution (candle close, next-bar open,
     an AI-extracted price, or an arbitrary client price). Frozen rule:
     Technical Analysis renders fully without a risk scenario; a system
     Risk Scenario is produced only when an authoritative fresh reference
     quote is explicitly passed as `entry_price`, and the response records
     `analysis_price`/`reference_entry`/`entry_source`/`entry_as_of`; absent
     a suitable quote, `risk_scenario.status =
     UNAVAILABLE_NO_REFERENCE_ENTRY` and Market Overview + Technical
     Analysis still render normally. `risk-v0.1` itself is unmodified; no
     execution-deviation cutoff is invented; sourcing the actual live quote
     is deferred to a future A3 (or another explicitly approved) component.
  3. **Split numeric grounding by layer.** `AI_EXPLANATION_CONTRACT.md`
     stated globally that every AI-mentioned number must be traceable to
     the structured input — correct for A1 text explanation, but in direct
     conflict with A2 Chart Review, whose entire purpose is extracting
     numbers from an image the server did not produce. A1's strict rule
     (every number traceable to the server-owned `AnalysisContext`; an
     unknown/mutated number is a `GROUNDING_FAILURE`) is kept unweakened.
     A2's distinct rule: image-extracted numbers exist only inside
     `ai_chart_reading`, carrying `source = IMAGE_EXTRACTION` /
     `authoritative = false`, are reconciled against authoritative backend
     data (`docs/PRODUCT_DECISION_SUPPORT_SPEC.md` §7), any material
     conflict surfaces as `DATA_CONFLICT`, and an unreconciled number stays
     a labeled image-derived observation, never promoted to a backend fact.
  4. **UX copy contradiction.** `PRODUCT_UX_CONTENT_GUIDE.md` both required
     disclosures containing "jaminan"/"pasti" (denying a guarantee) and a
     style rule banning those same words outright — a literal
     self-contradiction. Corrected to a semantic rule: "jaminan"/"pasti"/
     "profit tervalidasi" (or equivalent) are forbidden only as an
     affirmative/promotional claim; the same words remain required in
     negative safety disclosures that explicitly deny certainty or a
     guarantee.
  Additionally, `quality_reasons` (Phase 4's own-scoring caveats —
  `FEATURES_NOT_READY`/`SCORE_BELOW_BUY_SELL_THRESHOLD`/
  `RSI_EXTREME_REDUCED_CANDIDATE`) is now labeled "Quality Notes," not
  "Invalidation Conditions" — the latter is reserved exclusively for the
  system Risk Scenario's actual stop/invalidation logic, so a Phase 4
  scoring caveat is never conflated with a tradeable invalidation trigger.
- **Scope:** documentation only. No file under `services/engine/app/`,
  `services/engine/alembic/`, `services/engine/research/*/`, or
  `apps/web/` was modified (verified via empty `git diff` against the
  starting reviewed HEAD, `31b0273a8dff064a04f42ba40a9e77233045d3ce`, on
  each of those paths). No LLM/vision provider was integrated or called; A1
  was not implemented; no database migration was added; no model was
  trained or retuned; R2C was not begun; Phase 12B was not run; 2025
  predictive-model performance was not accessed; 2026 was not accessed;
  `risk-v0.1` was not modified.
- **Reason:** VSignal Option A A0 Contract Hardening prompt; external
  review found the trust-boundary ambiguity, the undefined risk-entry
  source, the numeric-grounding conflict, and the UX copy contradiction
  during its review of D66's A0 specification, and required all four fixed
  before A0 could be marked `DONE / ACCEPTED`.
- **Status:** A0 remains `REVIEW_PENDING` (hardening applied, still awaiting
  external review — not marked `DONE` before that review). A1 remains
  `LOCKED pending external review of A0`. Research status unchanged: R2A =
  `DONE / ACCEPTED`; R2B = `DONE / ACCEPTED,
  NOT_SUPPORTED_FOR_ECONOMIC_RESEARCH`; R2C = `LOCKED / DO NOT RUN`; Phase
  12B = `LOCKED / DO NOT RUN`; 2025 MODEL PERFORMANCE = `UNCONSUMED`; 2026
  EXTERNAL HOLDOUT = `UNTOUCHED`.
- **Date:** 2026-09-14

### D68 — A0 accepted; A1A structured explanation core implemented (`ai-explanation-v0.1`)

- **Decision:** with A0 externally accepted after the D67 contract-hardening
  pass, begin the product track's first implementation slice: **A1A —
  Structured AI Explanation Core**, a new production package
  `services/engine/app/explanations/` that makes A0's guarantees
  mechanically executable, without connecting to any external LLM/vision
  provider (a concrete adapter is deferred to a separately reviewed A1B).
  Freezes four new versions distinct from every predictive-model version
  name: `ANALYSIS_CONTEXT_VERSION = "analysis-context-v0.1"`,
  `EXPLANATION_CONTRACT_VERSION = "ai-explanation-v0.1"`,
  `EXPLANATION_SCHEMA_VERSION = "ai-explanation-schema-v0.1"`,
  `EXPLANATION_PROMPT_VERSION = "decision-support-explanation-v0.1"`. The
  package implements: a server-owned, immutable `AnalysisContext`
  (`build_analysis_context`) built only from already-trusted domain objects
  (a closed `Candle`, aligned `FeatureRow`/`SignalDecision`, an optional
  `RiskDecision`) — never from client-supplied JSON — with alignment
  validation (symbol/timeframe/analysis-open-time/feature_version/
  strategy_version/risk_version, UTC-aware timestamps, closed-candle
  requirement) and the hardened D67 risk-scenario semantics
  (`AVAILABLE`/`UNAVAILABLE_NO_REFERENCE_ENTRY`/`NOT_APPLICABLE`, an
  `AVAILABLE` scenario requiring explicit `entry_source`/`entry_as_of`
  provenance); an explicit, deterministically-ordered fact catalog
  (`build_fact_catalog`) drawn only from an allowlist of
  `market.*`/`feature.*`/`technical.*`/`risk.*` identifiers, with no
  research metric, future candle, or backtest outcome ever reachable; a
  deterministic, provider-neutral `ExplanationProviderRequest`
  (`build_provider_request`) carrying only versions, Technical Bias
  terminology, the fact catalog, the allowed-fact-id allowlist, required
  output sections, and a fixed set of prompt constraints; an
  `ExplanationProvider` `Protocol` with no concrete implementation; a strict
  `extra="forbid"` `ProviderExplanationOutput` schema (`market_context`,
  `why_technical_bias_exists`, `supporting_evidence`,
  `contradicting_evidence` — a required field — `risk_invalidation`,
  `what_would_change_interpretation`, `limitations`) that structurally
  cannot carry `confidence`/`probability`/`win_rate`/`expected_profit`/
  `predicted_price`/new entry-stop-target values; two independent grounding
  checks (`validate_fact_references`, `validate_numeric_grounding` — the
  latter via a regex requiring a standalone number not adjacent to a word
  character or leading period, so identifiers like `EMA20`/`RSI14`/`M15`/
  `H1`/`H4`/`risk-v0.1` are never treated as numeric claims, with numeric
  equivalence via `Decimal` equality and no "magical" percent conversion for
  a unit not present in the catalog); a deliberately narrow, deterministic
  unsupported-claim checker (`claims.py`) that rejects literal affirmative
  phrases (`guaranteed profit`, `pasti naik`, `win probability`, etc.)
  without flagging negative safety disclosures that merely contain
  "guarantee"/"jaminan"/"pasti"; and an `ExplanationService` orchestrating a
  bounded timeout (`TIMEOUT_SECONDS = 10.0`) and retry
  (`MAX_ATTEMPTS = 2`, retrying only a timeout or an explicitly retryable
  `ProviderError`, never a schema/grounding/claims failure) into the six
  frozen statuses (`AVAILABLE`/`UNAVAILABLE`/`TIMEOUT`/`INVALID_RESPONSE`/
  `GROUNDING_FAILURE`/`PROVIDER_ERROR`), always carrying a deterministic,
  never-partial `ExplanationProvenance` and never carrying `sections` on any
  non-`AVAILABLE` result.
- **Dependencies:** none added — no LLM/vision SDK
  (`google-generativeai`/`google-genai`/`openai`/`anthropic`), existing
  Pydantic v2 + stdlib only.
- **Tests:** `services/engine/tests/explanations/` — 65 new tests, all
  offline (every provider is a deterministic fake; `HangingProvider`/
  `RaisingProvider`/`FlakyThenSucceedsProvider`/`FakeProvider` cover
  timeout-exhausted, non-retryable/retryable-exhausted/retry-then-succeed
  provider errors, invalid schema, grounding failure, and unsupported-claim
  paths without a single network call), plus a structural guard
  (`test_boundaries.py`) proving no module under `app/explanations/`
  imports `research`/`ml_model`/`ml_economic_target`/`r2_dataset`/
  `r2_model`, and that `app/main.py` registers no explanation route. Full
  engine suite: 1164 passed, 89 skipped (was 1099 passed before this task).
  Ruff clean.
- **Scope:** `services/engine/app/explanations/` (new),
  `services/engine/tests/explanations/` (new),
  `services/engine/pyproject.toml` (added `"app.explanations"` to the
  packages list only), plus docs/prompts/reviews. No change to
  `services/engine/app/market_data|features|signals|risk|persistence|
  backtest/`, no change to `services/engine/alembic/`, no change to
  `services/engine/research/`, no change to `apps/web/` — verified via
  empty `git diff` against the starting reviewed HEAD,
  `963bd34e28f1f78a6c28704c618188045980216a`, on each of those paths. No
  LLM API called; no provider credential required; no DB migration; no
  frontend; no model trained or retuned; R2C not begun; Phase 12B not run;
  2025 predictive-model performance not accessed; 2026 not accessed.
- **Reason:** VSignal Option A Product Track A1A prompt; A0's external
  acceptance (after D67 hardening) unblocked the first product
  implementation slice, scoped narrowly to the provider-neutral core so a
  concrete external-provider integration can be reviewed separately (A1B)
  once the trust/grounding/fallback mechanics are independently verified.
- **Status:** A0 = `DONE / ACCEPTED`. A1 = `ACTIVE`. A1A = `REVIEW_PENDING`
  (implementation + tests complete, awaiting external review — not marked
  `DONE` before that review). A1B = `LOCKED pending external review of
  A1A`. A2–A7 = `LOCKED / FUTURE`. Research status unchanged: R2A = `DONE /
  ACCEPTED`; R2B = `DONE / ACCEPTED, NOT_SUPPORTED_FOR_ECONOMIC_RESEARCH`;
  R2C = `LOCKED / DO NOT RUN`; Phase 12B = `LOCKED / DO NOT RUN`; 2025 MODEL
  PERFORMANCE = `UNCONSUMED`; 2026 EXTERNAL HOLDOUT = `UNTOUCHED`.
- **Date:** 2026-09-14

### D69 — Historical research guards scoped to the frozen legacy production surface

- **Decision:** six pre-existing "production unchanged since my baseline"
  regression guards (`tests/baseline_diagnosis/test_no_production_change.py`,
  `tests/ml_dataset/test_no_production_change.py`,
  `research/ml_model/verify.py`, `research/ml_economic_target/verify.py`,
  `research/r2_dataset/leakage.py`, `research/r2_model/verify.py`) diffed the
  *entire* `services/engine/app` tree against their own historical baseline
  SHA — an assumption valid only because no phase between Phase 8 and R2B
  ever added anything under `app/`. D68's A1A commit added
  `services/engine/app/explanations/`, a new, separately reviewed
  product-track package, which correctly-by-old-logic but incorrectly-by-
  intent tripped all six guards and cascaded into `R2A = BLOCKED` in CI
  (11 failing tests, CI run `34821096044`). Externally authorized as a
  compatibility fix: replace each guard's whole-tree path with an identical,
  explicit `_FROZEN_LEGACY_PRODUCTION_PATHS` allowlist (`app/__init__.py`,
  `app/api`, `app/backtest`, `app/config.py`, `app/features`, `app/main.py`,
  `app/market_data`, `app/persistence`, `app/risk`, `app/signals`,
  `alembic`) — verified via `git ls-tree` to be byte-for-byte identical
  across all six historical baseline SHAs, so one allowlist correctly
  applies to every guard. The invariant that remains protected: the
  production engines/infrastructure each accepted research phase actually
  depended on remain byte-for-byte unchanged relative to that phase's
  frozen baseline. The invariant that is explicitly *not* asserted: no new
  production package may ever be added after research acceptance — the
  whole point of the Option A pivot is that new product-track packages will
  keep being added beside these frozen modules.
- **Not changed:** no historical baseline SHA was moved (all six remain
  exactly as before); no accepted research result, disposition, or
  `results/` artifact was touched or regenerated; the R2A/R2B/Phase 12A/
  Phase 12R/R1 leakage-item *titles* and counts are unchanged (only the
  path list each already-existing "production unchanged" check diffs
  against was narrowed); `services/engine/app/explanations/` (A1A) itself
  was not modified by this task.
- **New coverage:** `tests/test_historical_guard_scope.py` (6 tests) proves,
  in a self-contained temporary git repository, that (a) all six guards
  share the identical frozen-legacy allowlist, (b) none of the six baseline
  SHAs were moved, (c) a mutation inside a frozen legacy path (including
  `alembic/`) is still detected as a non-empty diff even alongside an
  unrelated new sibling package in the same commit, and (d) a new sibling
  product package's mere existence does not produce a diff against the
  frozen allowlist.
- **Scope:** the six files listed above, plus the new regression test file.
  No change to `services/engine/research/*/results/`,
  `services/engine/alembic/`, `apps/web/`, `services/engine/app/
  explanations/`, or the frozen engines (`market_data`/`features`/
  `signals`/`risk`/`persistence`/`backtest`) — verified via empty `git diff`
  against the starting HEAD, `9b45a57ce2ec303bf3c925c32cdd8408671f1321`, on
  each of those paths. Full engine suite: 1170 passed, 89 skipped (was 1164
  passed before this task, +6 new). Ruff clean. No 2025/2026 access; R2C
  not begun; A1B not begun.
- **Reason:** VSignal Historical Research Guard Scope Adaptation prompt;
  external review authorized narrowing these six guards' scope so the
  Option A product track can keep adding new `app/` packages without
  perpetually blocking every previously-accepted research package's CI
  check, while keeping the actual frozen engines those packages depended on
  fully protected.
- **Status:** ACCEPTED (compatibility fix). A0 = `DONE / ACCEPTED`. A1 =
  `ACTIVE`. A1A = `REVIEW_PENDING` (unchanged by this task). A1B = `LOCKED
  pending external review of A1A`. Research status unchanged: R2A = `DONE /
  ACCEPTED`; R2B = `DONE / ACCEPTED, NOT_SUPPORTED_FOR_ECONOMIC_RESEARCH`;
  R2C = `LOCKED / DO NOT RUN`; Phase 12B = `LOCKED / DO NOT RUN`; 2025 MODEL
  PERFORMANCE = `UNCONSUMED`; 2026 EXTERNAL HOLDOUT = `UNTOUCHED`.
- **Date:** 2026-09-14

### D70 — A1A external-review hardening: UTC correctness, risk alignment, evidence grounding, provider-failure safety

- **Decision:** external review of A1A (D68) found nine gaps between the
  documented A0/A1A contract and its actual mechanical enforcement, fixed
  as an A1A hardening pass with no new provider, no public endpoint, and no
  scope broadening:
  1. **UTC correctness.** `_require_utc()` previously accepted any
     timezone-aware datetime (checking only that `utcoffset()` was not
     `None`), so a `+07:00`/`+08:00` timestamp would pass despite the
     contract requiring UTC. Now enforces `utcoffset() == timedelta(0)`
     exactly, checked on `candle.open_time`/`close_time`/`fetched_at`,
     `features.open_time`, `signal.analysis_open_time`,
     `market_data_as_of`, `entry_as_of` (when risk is present),
     `risk.analysis_open_time` (when a risk object is supplied), and
     `risk.expires_at` (when an `AVAILABLE` risk scenario's `RiskDecision`
     carries one).
  2. **Risk alignment.** Validation previously checked risk symbol/
     timeframe/open-time/strategy/feature versions but not that the
     `RiskDecision` actually belongs to the same Technical Bias, and
     skipped alignment entirely when `risk.entry is None`. New
     `_validate_risk_alignment()` additionally checks
     `risk.candidate_direction == signal.direction` (the frozen Phase 4
     direction copied into `risk-v0.1` — deliberately not
     `risk.direction`, which may legitimately be `NO_TRADE` for a
     directional candidate risk-v0.1 rejected on its own rules) and
     `risk.risk_version == app.risk.config.RISK_VERSION` (the production
     constant, not a duplicated magic string), and runs for **every**
     supplied risk object — including one whose `entry` is `None` — before
     deriving whether the scenario is `AVAILABLE` or
     `UNAVAILABLE_NO_REFERENCE_ENTRY`.
  3. **Evidence fact-reference requirement.** `EvidenceItem.fact_refs`
     previously defaulted to `()` and an empty list passed schema
     validation, so an evidence statement with zero citations could reach
     the grounding checker undetected as ungrounded. Now
     `Field(min_length=1)` — a zero-reference evidence item is a schema
     failure (`INVALID_RESPONSE`), never reaching grounding.
  4. **Non-empty contradicting evidence.** `contradicting_evidence` was
     required as a field but could be an empty list, satisfying presence
     while asserting nothing. Now `Field(min_length=1)` — the provider must
     state at least one grounded item, e.g. that no material contradiction
     is present, never an empty list; no synthetic contradiction fact is
     invented on the provider's behalf.
  5. **Market-data provenance.** `ExplanationProvenance` recorded
     timestamps/versions but not the authoritative market-data source. New
     `market_data_provider` field, populated directly from the trusted
     `Candle.provider` (never restated or invented by the LLM), present on
     every result status.
  6. **Provider-failure boundary.** `_generate_with_retry()` previously
     handled only `TimeoutError`/`ProviderError`; an unexpected ordinary
     `Exception` from a future provider adapter could escape `explain()` as
     an application exception. Now caught and converted to a non-retryable
     `PROVIDER_ERROR` with no partial AI prose;
     `BaseException` (cancellation, `KeyboardInterrupt`, `SystemExit`) is
     deliberately not caught.
  7. **Retry-configuration validation.** `ExplanationService.__init__`
     previously accepted any `timeout_seconds`/`max_attempts`, including
     `0` or negative. Now fails fast with `ValueError` unless
     `timeout_seconds > 0` and `max_attempts >= 1`; frozen defaults
     (`TIMEOUT_SECONDS = 10.0`, `MAX_ATTEMPTS = 2`) unchanged.
  8. **Scientific-notation grounding.** The numeric-grounding regex ignored
     scientific notation (`1e-5`, `9E9`), which `FeatureRow` floats may
     naturally serialize as — a blind spot an invented scientific-notation
     number could exploit. The regex now matches an optional
     `[eE][+-]?\d+` exponent suffix and grounds it via the same `Decimal`
     equality as every other numeric claim; identifier exclusions
     (`EMA20`/`RSI14`/`M15`/`H1`/`H4`/`risk-v0.1`) remain unaffected.
  9. **Negation-aware claim checking.** The unsupported-claim checker could
     misflag a denial whose wording happens to contain a prohibited phrase
     as a literal substring (e.g. "this is not guaranteed profit" contains
     "guaranteed profit"). `find_unsupported_claim` now performs a small,
     local 24-character lookback for a negation word ("not"/"never"/"no"/
     "bukan"/"tidak") immediately before each match; a genuinely separate
     affirmative claim elsewhere in the same text is still caught. Bare
     affirmative claims (`guaranteed profit`, `pasti profit`, etc.) remain
     rejected exactly as before.
- **Scope:** `services/engine/app/explanations/` (`claims.py`,
  `context.py`, `grounding.py`, `models.py`, `service.py`) and
  `services/engine/tests/explanations/` (31 new tests; all prior 65
  retained and passing unchanged in behavior). No new dependency. No change
  to `services/engine/app/risk/` (only a read-only import of the existing
  `RISK_VERSION` constant from `app.risk.config`), `services/engine/
  research/*/results/`, `services/engine/alembic/`, `apps/web/`, or the
  other frozen engines (`market_data`/`features`/`signals`/`persistence`/
  `backtest`) — verified via empty `git diff` against the starting HEAD,
  `41c4ea6897570993ff327ef5552f9b22a484689c`, on each of those paths. No
  historical guard baseline SHA moved (D69's six SHAs unchanged). No
  public endpoint added; no LLM/vision provider integrated; no A1B begun;
  no DB migration; no frontend; no 2025/2026 access.
- **Tests:** `tests/explanations/` grew from 65 to 96 tests (all offline,
  deterministic fake providers only). Full engine suite: 1201 passed, 89
  skipped (was 1170 passed before this task). Ruff clean.
- **Reason:** VSignal A1A External Review Hardening prompt; external review
  of the D68 A1A commit found these nine gaps between the documented
  contract and its mechanical enforcement, each with a concrete failure
  scenario (a `+07:00` timestamp passing as "UTC"; an unaligned risk object
  silently accepted because its entry happened to be `None`; an ungrounded
  evidence statement or an empty contradiction list passing schema
  validation; the market-data source silently absent from provenance; an
  unexpected provider exception crashing the caller; a zero/negative
  timeout silently accepted; an invented scientific-notation number
  bypassing grounding; and a safety denial being misflagged as an
  affirmative claim) — all fixed before A1A can be marked accepted.
- **Status:** A1A remains `REVIEW_PENDING` (hardening applied, still
  awaiting external review — not marked `DONE` before that review). A1B
  remains `LOCKED pending external review of A1A`. A0 = `DONE / ACCEPTED`.
  A1 = `ACTIVE`. Research status unchanged: R2A = `DONE / ACCEPTED`; R2B =
  `DONE / ACCEPTED, NOT_SUPPORTED_FOR_ECONOMIC_RESEARCH`; R2C = `LOCKED / DO
  NOT RUN`; Phase 12B = `LOCKED / DO NOT RUN`; 2025 MODEL PERFORMANCE =
  `UNCONSUMED`; 2026 EXTERNAL HOLDOUT = `UNTOUCHED`.
- **Date:** 2026-09-14

### D71 — A1A accepted; A1B Gemini provider adapter implemented (`gemini-interactions-v0.1`)

- **Decision:** with A1A externally accepted after the D70 hardening pass,
  implement **A1B — Gemini Explanation Provider Adapter**: the first
  concrete `ExplanationProvider` behind the unchanged, accepted A1A
  provider-neutral core. Freezes the provider choice as **Google Gemini
  API**, SDK `google-genai==2.23.0`, the **Interactions API**
  (`client.aio.interactions.create`, not the legacy `generateContent`
  path), model `gemini-3.8-flash`. New versions:
  `GEMINI_PROVIDER_VERSION = "gemini-interactions-v0.1"`,
  `GEMINI_MODEL = "gemini-3.8-flash"`, `GEMINI_THINKING_LEVEL = "low"`,
  `GEMINI_STORE_INTERACTION = false`, `GEMINI_SDK_RETRY_ATTEMPTS = 1`,
  `GEMINI_MAX_OUTPUT_TOKENS = 4096`. Before writing any adapter code, the
  pinned SDK version was downloaded and its actual wheel inspected
  directly (not assumed from training knowledge, since this SDK release
  postdates the assistant's knowledge cutoff) — confirming a genuine
  `interactions` resource, `gemini-3.8-flash` as a real `Model` literal,
  and `HttpRetryOptions(attempts=1)` as the real SDK-retry-disable
  mechanism (`"if 0 or 1, it means no retries"`), all verified by
  constructing real (offline, no-network) SDK objects in a Python REPL
  before design.
  New files: `services/engine/app/explanations/gemini_config.py` (frozen
  constants; `GeminiSettings` resolves `GEMINI_API_KEY` as a
  `pydantic.SecretStr`, masked by construction, never relied on ambiguous
  SDK environment auto-detection), `gemini_prompt.py`
  (`GEMINI_SYSTEM_INSTRUCTION` — reinforces but never replaces A1A's
  mechanical validation; `build_gemini_input()` — canonical sorted-key,
  compact-separator JSON serialization of only the eight already-approved
  `ExplanationProviderRequest` fields), and `gemini.py`
  (`GeminiExplanationProvider` implementing the `ExplanationProvider`
  protocol; `build_gemini_provider()` factory returning `None` when
  unconfigured, compatible with A1A's existing
  `ExplanationService(None) -> UNAVAILABLE` path). Every call sets
  `store=false` (never `previous_interaction_id`/`background=true`); no
  Gemini tool is ever enabled (no Search/URL Context/Code Execution/File
  Search/Maps/function calling/Computer Use) — VSignal's own backend
  market data remains the sole authoritative source; uses Gemini's native
  structured-JSON output (`response_format` with
  `ProviderExplanationOutput.model_json_schema()`), with A1A's full schema/
  grounding/claims validation still running on the result afterward — the
  adapter never bypasses it. SDK-level HTTP retries are disabled at client
  construction (`http_options=types.HttpOptions(retry_options=types.
  HttpRetryOptions(attempts=1))`) so A1A's frozen `MAX_ATTEMPTS=2`/
  `TIMEOUT_SECONDS=10.0` remain the single retry policy — the default SDK
  behavior (up to 5 total attempts on 408/409/429/5xx) would otherwise
  silently multiply A1A's own retries. Gemini failures are mapped to A1A's
  `ProviderError(message, retryable=...)` by HTTP status
  (`google.genai._gaos.errors.GenAiError.status_code`): 408/429/5xx
  retryable; 400/401/403/404 non-retryable; `httpx.TimeoutException`/
  `httpx.TransportError` retryable. Every `ProviderError.message` is a
  stable, sanitized string (e.g. `"gemini rate limited (429)"`) — never
  the raw response body, headers, request payload, API key, or full
  exception repr. An unexpected ordinary exception beyond this mapping is
  already caught by A1A's D70 safety boundary. `GeminiExplanationProvider`
  owns one reused `AsyncClient` reference (`client.aio`) with an explicit
  `aclose()`; holds no mutable per-request state, so concurrent
  `generate()` calls cannot cross-contaminate request payload, model
  metadata, token accounting, or output.
- **Live smoke:** `scripts/smoke_gemini_explanation.py` — a manual, opt-in
  script outside `testpaths=["tests"]`, never collected by pytest or run
  in normal CI. Requires a real `GEMINI_API_KEY`; builds a synthetic,
  trusted `AnalysisContext` (no live Binance call); confirms
  `ExplanationStatus.AVAILABLE`, `provider == "GEMINI"`,
  `model == "gemini-3.8-flash"`; prints no secret and no full request
  payload. No `GEMINI_API_KEY` was available in this session — the script
  was run once and correctly reported `LIVE_SMOKE = NOT_RUN_NO_KEY` (exit
  code 0); no key was fabricated, and normal CI was not affected.
- **Tests:** `services/engine/tests/explanations/` grew from 96 to 139
  tests — 43 new (`test_gemini_config.py`, `test_gemini_prompt.py`,
  `test_gemini_provider.py`, `gemini_fakes.py`), all fully offline via a
  `FakeGeminiClient`/`FakeInteractionsResource` dependency-injection double
  (including a real, offline-constructible
  `google.genai._gaos.errors.GenAiError` built from a locally-constructed
  `httpx.Response` — no network call) — no `GEMINI_API_KEY` and no real
  SDK network call anywhere in the test suite. Full engine suite: 1244
  passed, 89 skipped (was 1201 passed before this task); the `google-genai`
  install's `websockets` downgrade (17.1 → 16.1.1) did not break any
  existing test. Ruff clean.
- **Scope:** `services/engine/app/explanations/`
  (`gemini.py`/`gemini_config.py`/`gemini_prompt.py`, new),
  `services/engine/tests/explanations/` (4 new files),
  `services/engine/scripts/smoke_gemini_explanation.py` (new),
  `services/engine/pyproject.toml` (added `"google-genai==2.23.0"` as a
  real, non-optional dependency), plus docs/prompts/reviews. No change to
  `services/engine/app/market_data|features|signals|risk|persistence|
  backtest|api/`, `app/main.py`, `app/config.py`, `services/engine/
  alembic/`, `services/engine/research/*/results/`, or `apps/web/` —
  verified via empty `git diff` against the starting HEAD,
  `6bb17ca6b6ef9abbbee3c1e13f5c04f82595492d`, on each of those paths. No
  historical guard baseline SHA moved. No public endpoint added; no
  frontend; no DB migration; no user authentication; A2 not begun; no
  2025/2026 access; `risk-v0.1` not modified.
- **Reason:** VSignal Option A Product Track A1B prompt; A1A's external
  acceptance unblocked the first concrete provider integration, scoped
  narrowly to the adapter itself (stateless, tool-free, retry-owned by
  A1A, sanitized failures) so the public orchestration/auth boundary (A3)
  can be designed and reviewed separately once a working provider exists
  behind the already-hardened core.
- **Status:** A0 = `DONE / ACCEPTED`. A1 = `ACTIVE`. A1A = `DONE /
  ACCEPTED`. A1B = `REVIEW_PENDING` (implementation + offline tests
  complete, live smoke `NOT_RUN_NO_KEY`, awaiting external review — not
  marked `DONE` before that review). A2 = `LOCKED pending A1 completion/
  review`. Research status unchanged: R2A = `DONE / ACCEPTED`; R2B =
  `DONE / ACCEPTED, NOT_SUPPORTED_FOR_ECONOMIC_RESEARCH`; R2C = `LOCKED /
  DO NOT RUN`; Phase 12B = `LOCKED / DO NOT RUN`; 2025 MODEL PERFORMANCE =
  `UNCONSUMED`; 2026 EXTERNAL HOLDOUT = `UNTOUCHED`.
- **Date:** 2026-09-14

### D72 — A1B external review hardening: real SDK exception surface, verified zero-retry mechanism

- **Decision:** an external review of D71's A1B implementation surfaced two
  confirmed defects, both fixed without touching any frozen A1A contract or
  the provider choice/model/version freezes.
  1. **Wrong exception surface.** The adapter caught a raw `GenAiError`
     (plus raw `httpx.TimeoutException`/`httpx.TransportError`), but
     `client.aio.interactions.create(...)` never actually lets those reach
     a caller — the SDK's own `async_wrap_sdk_call` (in
     `_gaos/google_genai.py`) translates every failure first, via
     `google.genai._gaos.lib.compat_errors` (read in full: 610 lines).
     Confirmed empirically with `httpx.MockTransport` against the real
     `genai.Client`: a 429 response raises `compat_errors.RateLimitError`
     (an `APIStatusError`/`APIError` subclass with `.status_code`), a
     connect timeout raises `APITimeoutError`, a connection failure raises
     `APIConnectionError` — never the types the adapter was catching. This
     meant every previously-written "error mapping" test exercised a code
     path the real SDK could never trigger. Fixed: `gemini.py` now imports
     and catches `APITimeoutError` / `APIConnectionError` / `APIError` (the
     latter branching on `.status_code`), extending the retryable/non-
     retryable policy to explicitly cover 409 (non-retryable) and 422
     (non-retryable) alongside the existing 400/401/403/404 (non-retryable)
     and 408/429/5xx (retryable).
  2. **SDK retry-disable did not work.** `HttpRetryOptions(attempts=1)` was
     believed (per the SDK's own docstring, `"if 0 or 1, it means no
     retries"`) to disable SDK-level retries for the Interactions bridge.
     Empirically false: `attempts=1` resolves to
     `RetryConfig.max_retries=1` (one retry) for `client.aio.interactions`,
     confirmed via `httpx.MockTransport` call counting (2 actual HTTP
     attempts on a 429, not 1). Attempting the documented "zero retries"
     value, `attempts=0`, does not fix it either — a genuine
     `google-genai==2.23.0` defect: `_api_client.py`'s `retry_args()`
     helper (written for the legacy tenacity-based `Models`/`Files` retry
     path, but called unconditionally during `BaseApiClient.__init__`)
     mutates the *shared* `HttpRetryOptions` object in place, silently
     coercing `attempts=0` → `attempts=1`, before the lazily-constructed
     Interactions bridge (`client.aio.interactions`, built via
     `_translate_retry_config()` on first access) ever reads it. The only
     verified fix: correct `client._api_client._http_options.retry_
     options.attempts` back to `0` *after* `genai.Client()` construction
     (once the SDK's one-time coercion has already run) and *before*
     `.interactions` is ever accessed — exploiting that the property is
     lazy. Verified end-to-end: `client.aio.interactions.sdk_configuration.
     retry_config.max_retries == 0`, and exactly 1 actual HTTP attempt
     occurs under a mocked 429/timeout response. `GEMINI_SDK_RETRY_ATTEMPTS`
     is now `0` (was `1`), with `build_gemini_provider()` applying the
     post-construction correction and a detailed comment explaining the
     verified SDK defect. A1A's `MAX_ATTEMPTS=2`/`TIMEOUT_SECONDS=10.0`
     remain the sole retry owner, unchanged.
  Also fixed per this review: `scripts/smoke_gemini_explanation.py` no
  longer prints raw `result.failure_detail` on a non-`AVAILABLE` result
  (that field can embed provider-generated text — e.g. an unsupported
  claim's own sentence, taken verbatim from Gemini's output, via
  `service.py`'s `f"unsupported claim: {claim_hit}"` — which must never be
  dumped to terminal/CI logs); it now reports only the status category and
  the detail's presence/length.
- **Unchanged:** `google-genai==2.23.0`, the Interactions API, `gemini-3.8-
  flash`, `thinking_level="low"`, `store=false`, `max_output_tokens=4096`,
  native structured JSON output, no tools/external grounding, no
  `previous_interaction_id`, no background mode, `SecretStr` API-key
  handling, one reused `AsyncClient` with explicit `aclose()`, no public
  endpoint. A1A's schema/grounding/claims validation is never weakened or
  bypassed.
- **Tests:** all previously-accepted A1A (96) and prior A1B (43) tests
  retained; `gemini_fakes.py`'s `make_genai_error()` (raw, untranslated)
  replaced with `make_status_error()`/`make_timeout_error()`/
  `make_connection_error()` (constructing the REAL translated
  `compat_errors` types via `APIError.generate(...)`, the same call the
  SDK's own `wrap_sdk_error()` makes); added 409/422 status-mapping cases;
  added a new `test_gemini_sdk_compat.py` with real-SDK-offline
  compatibility tests (not just fakes) per the review's requirement: (A)
  status-code translation for 400/401/403/404/408/409/422/429/500/502/503/
  504 through the real compat layer via `httpx.MockTransport`; (B) real
  transport timeout/connection-error translation; (C) the Interactions
  bridge's own resolved `sdk_configuration.retry_config.max_retries == 0`;
  (D) exactly one actual SDK HTTP attempt per `generate()` call under both
  a retryable status failure and a transport failure. `services/engine/
  tests/explanations/` grew from 139 to 160 tests (21 new — 2 in
  `test_gemini_config.py`, 19 in the new `test_gemini_sdk_compat.py` plus
  409/422 parametrization in `test_gemini_provider.py`). Full engine
  suite: 1265 passed, 89 skipped (was 1244 passed before this task). Ruff
  clean.
- **Live smoke:** no `GEMINI_API_KEY` available in this session — the
  (now-sanitized) script was run once and correctly reported
  `LIVE_SMOKE = NOT_RUN_NO_KEY` (exit code 0); no key was fabricated, and
  normal CI was not affected. **A1B remains `REVIEW_PENDING`** — this
  hardening pass does not itself constitute acceptance, which still
  requires the live Gemini smoke gate to pass and be externally accepted.
- **Scope:** `services/engine/app/explanations/gemini.py`/
  `gemini_config.py` (modified, no new files), `services/engine/tests/
  explanations/gemini_fakes.py`/`test_gemini_config.py`/
  `test_gemini_provider.py` (modified) + `test_gemini_sdk_compat.py` (new),
  `services/engine/scripts/smoke_gemini_explanation.py` (modified), plus
  docs/prompts/reviews. No change to `services/engine/app/market_data|
  features|signals|risk|persistence|backtest|api/`, `app/main.py`,
  `app/config.py`, `services/engine/alembic/`, `services/engine/
  research/*/results/`, or `apps/web/` — verified via empty `git diff`
  against the starting HEAD, `d3100492c511bd0ea77d1c58e869ff00502de8c9`, on
  each of those paths. No historical guard baseline SHA moved. No public
  endpoint added; no frontend; no DB migration; no user authentication; A2
  not begun; no 2025/2026 access; `risk-v0.1` not modified. A1A's semantics
  are unchanged — only its consumer (`gemini.py`) was corrected.
- **Reason:** an external review of D71's A1B implementation identified
  that the adapter's exception handling could never fire against a real
  Gemini call (wrong exception types) and that the SDK-retry-disable
  configuration silently left one extra SDK-level retry enabled — both
  would have caused either every real Gemini failure to escape as an
  unhandled exception, or the SDK to retry independently of and in
  addition to A1A's own retry loop, undermining "A1A is the sole retry
  owner." Fixing this before external acceptance keeps the review process
  meaningful: A1B is not marked accepted while these gaps exist, and the
  fix is grounded in direct inspection of the pinned SDK's real source and
  empirical `httpx.MockTransport` verification, not assumption.
- **Status:** A0 = `DONE / ACCEPTED`. A1 = `ACTIVE`. A1A = `DONE /
  ACCEPTED`. **A1B = `REVIEW_PENDING`** (hardening applied, offline +
  real-SDK-compat tests complete, live smoke `NOT_RUN_NO_KEY`, still
  awaiting external review — not marked `DONE` before that review). A2 =
  `LOCKED pending A1 completion/review`. Research status unchanged: R2A =
  `DONE / ACCEPTED`; R2B = `DONE / ACCEPTED,
  NOT_SUPPORTED_FOR_ECONOMIC_RESEARCH`; R2C = `LOCKED / DO NOT RUN`; Phase
  12B = `LOCKED / DO NOT RUN`; 2025 MODEL PERFORMANCE = `UNCONSUMED`; 2026
  EXTERNAL HOLDOUT = `UNTOUCHED`.
- **Date:** 2026-09-14

### D73 — A1B: align Gemini provider prose with the accepted numeric-grounding contract

- **Decision:** a real live-smoke run (`GEMINI_API_KEY` available outside
  this environment) reached Gemini successfully but failed with
  `ExplanationStatus.GROUNDING_FAILURE`, `failure_detail = "unsupported
  numeric claim"`. A local, offline-first diagnostic (reusing the existing
  synthetic smoke `AnalysisContext`, at most one additional live Gemini
  request, no `GEMINI_API_KEY` printed/inspected, no full response/prose
  printed) found that the fact catalog built by `build_fact_catalog()`
  carries zero `unit="percent"` facts — for any `AnalysisContext`, not
  just this one — so `validate_numeric_grounding()`'s percent pool is
  always empty and any `%`-suffixed prose number is unconditionally
  rejected.
  **External review corrected the diagnosis's framing**: this is not an
  A1A defect. It is the accepted A1A contract, deliberately: a
  percent-suffixed numeric claim is checked only against facts explicitly
  carrying `unit="percent"`; the catalog intentionally has none; a
  percent transformation of a plain/fractional value (`5 -> "5%"`) must
  therefore be rejected even when the bare digits match a plain fact —
  proven by the pre-existing regression test
  `test_unsupported_percent_conversion_rejected`. The real integration gap
  is that A1B's `GEMINI_SYSTEM_INSTRUCTION` never told Gemini this
  mechanically, so the model naturally rendered a supplied number (RSI14,
  `bb_position20`, a `return_*` fraction, or `signal_strength` are the
  likely candidates given this fact catalog) in a rescaled/percent form
  that A1A's grounding then — correctly — rejected.
  **Fix, scoped to the provider prompt only:** `GEMINI_SYSTEM_INSTRUCTION`
  (`gemini_prompt.py`) now explicitly instructs the model: every prose
  number must already exist, unchanged, in `fact_catalog`; never rescale/
  round/convert/normalize/change the unit of a supplied number; never
  convert a fraction/ratio into a percentage; never append `%` unless the
  specific cited fact itself has `unit="percent"` (none currently do, so
  no percent-suffixed claim should ever be produced); keep digit-bearing
  identifiers (`EMA20`/`RSI14`/`M15`/`H1`/`H4`) as identifiers, never
  rewritten as period-length prose (`"20-period"`, `"14-period"`,
  `"15-minute"`, `"1-hour"`, `"4-hour"`); `signal_strength` is a
  deterministic score, not a confidence/probability/percentage; when a
  natural explanation would require transforming a number, omit the
  transformed number and describe the point qualitatively via its
  `fact_id` instead.
- **NOT changed (deliberately):** `grounding.py` (`validate_numeric_
  grounding()`/`_matches_any()`/`_NUMBER_PATTERN` byte-for-byte unchanged),
  `facts.py` (`build_fact_catalog()` byte-for-byte unchanged — no fact
  gains `unit="percent"`, no derived percent fact added for `return_*`/
  `rsi14`/`bb_position20`/`signal_strength`), the accepted A1A numeric-
  grounding contract, or any other A1A mechanical-validation behavior.
  `test_unsupported_percent_conversion_rejected` and every other existing
  grounding/claims test pass unchanged, byte-for-byte, with no test
  modification.
- **Tests:** `test_gemini_prompt.py` gained 5 new deterministic, fully
  offline tests: the system instruction contains every numeric-rendering
  constraint verbatim; `EMA20`/`RSI14`/`M15`/`H1`/`H4` are named as
  identifiers to preserve and their forbidden period-length rewrites are
  named explicitly; `signal_strength` is declared non-percent;
  the synthetic fact catalog is asserted to carry zero `unit="percent"`
  facts (a standing guard on the premise this hardening depends on, so a
  future change cannot silently "fix" the diagnostic by adding percent
  facts); `technical.signal_strength` itself is asserted to carry no unit.
  `services/engine/tests/explanations/` grew from 160 to 165 tests (+5).
  Full engine suite: 1270 passed, 89 skipped (was 1265 passed before this
  task). Ruff clean. **No live Gemini request was made during this
  implementation task** — this is a prompt-text change plus static
  string-content tests only.
- **Scope:** `services/engine/app/explanations/gemini_prompt.py` (system
  instruction only, no serialization/version-freeze change), `services/
  engine/tests/explanations/test_gemini_prompt.py` (5 new tests, no
  existing test modified), plus docs/reviews. No change to `gemini.py`,
  `gemini_config.py`, `grounding.py`, `facts.py`, `service.py`, `claims.py`,
  `context.py`, `models.py`, `provider.py`, `prompt.py`, or any file
  outside `services/engine/app/explanations/`/`services/engine/tests/
  explanations/`/docs/reviews — verified via `git diff` against the
  starting HEAD, `82f63302f9b1c6336b4335a8fce1ec4e4bd161e8`. No historical
  guard baseline SHA moved. No public endpoint added; no frontend; no DB
  migration; no user authentication; A2 not begun; no 2025/2026 access;
  `risk-v0.1` not modified.
- **Reason:** a real live-smoke run surfaced a grounding failure that
  looked, on first (uncorrected) diagnosis, like it might indicate an A1A
  gap — but the accepted A1A contract already covers this case
  intentionally and correctly (its own regression test proves it). The
  actual gap was that A1B's prompt never told Gemini about A1A's numeric-
  grounding contract mechanically, so the model had no reason not to
  naturally rescale/convert a number when writing prose. Fixing this at
  the prompt layer — rather than loosening grounding to tolerate
  transformed numbers — keeps A1A's byte-for-byte numeric fidelity
  guarantee intact while giving the provider a real chance to comply with
  it, since a non-compliant response still correctly fails as
  `GROUNDING_FAILURE` regardless of what the instruction says.
- **Status:** A0 = `DONE / ACCEPTED`. A1 = `ACTIVE`. A1A = `DONE /
  ACCEPTED`. **A1B = `REVIEW_PENDING`** (prompt hardening applied, offline
  tests complete, live smoke gate still not satisfied — the actual
  outstanding requirement is a subsequent live-smoke re-run confirming
  Gemini's prose now complies, which is out of scope for this
  implementation-only task; not marked `DONE` before that re-run and
  external review). A2 = `LOCKED pending A1 completion/review`. Research
  status unchanged: R2A = `DONE / ACCEPTED`; R2B = `DONE / ACCEPTED,
  NOT_SUPPORTED_FOR_ECONOMIC_RESEARCH`; R2C = `LOCKED / DO NOT RUN`; Phase
  12B = `LOCKED / DO NOT RUN`; 2025 MODEL PERFORMANCE = `UNCONSUMED`; 2026
  EXTERNAL HOLDOUT = `UNTOUCHED`.
- **Date:** 2026-09-14

### D74 — A1 timeout-policy hardening: TIMEOUT_SECONDS 10.0 -> 15.0 on real-latency evidence

- **Decision:** two prior real-provider diagnostics established the
  evidence for this change. First, a live smoke run at the default
  production `TIMEOUT_SECONDS=10.0` failed with `ExplanationStatus.
  TIMEOUT`. Second, a controlled diagnostic — real
  `GeminiExplanationProvider`, the same synthetic smoke `AnalysisContext`,
  a diagnostic-only `ExplanationService(provider, timeout_seconds=30.0,
  max_attempts=1)` (never the frozen production constants), exactly one
  real Gemini request, no `GEMINI_API_KEY` printed/inspected, no full
  response printed, no live Binance — observed:
  ```
  DIAGNOSTIC_STATUS: COMPLETED
  ELAPSED_MS: 10947.2
  FINAL_STATUS: AVAILABLE
  PROVIDER: GEMINI
  MODEL: gemini-3.8-flash
  TOKEN_USAGE: 2434
  ```
  This is direct, real-provider evidence that the accepted A1A/A1B
  validation path works end-to-end (a genuine Gemini call reached
  `AVAILABLE`, through A1B's adapter and A1A's full grounding/schema/claims
  validation, unmodified) and that the prior `TIMEOUT_SECONDS=10.0`
  per-attempt budget was demonstrably below a valid real Gemini response
  latency (`10.947s` observed vs. a `10.0s` limit).
  `services/engine/app/explanations/service.py`'s `TIMEOUT_SECONDS` is
  raised from `10.0` to `15.0` — giving the observed latency bounded
  headroom without raising the per-attempt budget as far as the two-
  attempt worst case would allow if pushed higher (e.g. to `30.0`).
  `MAX_ATTEMPTS` is unchanged at `2`, keeping the worst-case service budget
  near `30s` (`2 x 15.0s`).
- **NOT changed (deliberately):** `MAX_ATTEMPTS` (still `2`);
  `GEMINI_SDK_RETRY_ATTEMPTS`/the SDK-level zero-retry mechanism
  (`gemini.py`/`gemini_config.py` untouched — A1A remains the sole retry
  owner); the Gemini model/prompt/system instruction
  (`gemini_prompt.py` untouched — the D73 numeric-rendering hardening
  stands as-is); `grounding.py`/`facts.py` (A1A's numeric-grounding
  contract untouched); provider error mapping
  (`compat_errors`-based translation in `gemini.py` untouched); the
  per-attempt timeout is not raised beyond `15.0` (a full `30.0s` per
  attempt was considered and explicitly rejected, to keep worst-case
  service latency bounded rather than doubling it).
- **Tests:** `test_frozen_defaults_unchanged`
  (`tests/explanations/test_service.py`) updated to assert
  `TIMEOUT_SECONDS == 15.0`/`MAX_ATTEMPTS == 2` (was `10.0`/`2`). No test
  relies on the *default* timeout for hang/latency behavior —
  `test_timeout_exhausted_yields_timeout` and every other timeout-path
  test already override `timeout_seconds` explicitly (e.g. `0.01`), so
  they are unaffected by the constant change and continue to prove
  `TIMEOUT` is still returned safely under a bounded timeout. SDK-retry-
  zero tests (`test_configured_provider_resolves_zero_max_retries_for_
  interactions`, `test_real_sdk_interactions_resolved_max_retries_is_
  zero`) and the single-call-per-`generate()` test
  (`test_adapter_does_not_independently_retry`) pass unchanged, confirming
  A1A remains the sole retry owner and SDK retries remain zero.
  `services/engine/tests/explanations/` test count is unchanged at 165
  (two existing tests' assertions updated, no test added or removed). Full
  engine suite: 1270 passed, 89 skipped (unchanged from before this task —
  no test count delta). Ruff clean. **No live Gemini request was made
  during this implementation task** — the two diagnostics that produced
  the evidence above were separate, prior, user-run steps; this task only
  changes a constant, a doc set, and two test assertions.
- **Scope:** `services/engine/app/explanations/service.py` (`TIMEOUT_
  SECONDS` constant and its comment only — no other change to
  `ExplanationService`'s orchestration logic), `services/engine/tests/
  explanations/test_service.py` (one test's assertion updated), plus
  docs/reviews. No change to `gemini.py`, `gemini_config.py`,
  `gemini_prompt.py`, `grounding.py`, `facts.py`, `claims.py`,
  `context.py`, `models.py`, `provider.py`, `prompt.py`, or any research
  path — verified via `git diff` against the starting HEAD,
  `da69133cc0176c8555bacceec6e4ec617fe5a179`. No historical guard baseline
  SHA moved. No public endpoint added; no frontend; no DB migration; no
  user authentication; A2 not begun; no 2025/2026 access; `risk-v0.1` not
  modified.
- **Reason:** the prior `TIMEOUT_SECONDS=10.0` value was set before any
  real Gemini latency data existed for this adapter; the first real
  live-smoke attempt at that value failed with `TIMEOUT`, and a controlled
  diagnostic at a higher timeout confirmed the underlying request/response/
  validation path is correct and simply needed more time per attempt. A
  narrow, evidence-based timeout increase — bounded well below the
  diagnostic's permissive `30.0s`/`max_attempts=1` setting, and without
  touching retry ownership, SDK behavior, prompt, or grounding — is the
  minimal change that makes the production path viable for real Gemini
  latency while preserving every other reviewed guarantee.
- **Status:** A0 = `DONE / ACCEPTED`. A1 = `ACTIVE`. A1A = `DONE /
  ACCEPTED` (timeout constant adjusted per this decision; no other A1A
  contract element changed). **A1B = `REVIEW_PENDING`** (this timeout
  adjustment does not itself constitute acceptance; a subsequent live-smoke
  re-run at the new timeout, and external review, remain outstanding). A2 =
  `LOCKED pending A1 completion/review`. Research status unchanged: R2A =
  `DONE / ACCEPTED`; R2B = `DONE / ACCEPTED,
  NOT_SUPPORTED_FOR_ECONOMIC_RESEARCH`; R2C = `LOCKED / DO NOT RUN`; Phase
  12B = `LOCKED / DO NOT RUN`; 2025 MODEL PERFORMANCE = `UNCONSUMED`; 2026
  EXTERNAL HOLDOUT = `UNTOUCHED`.
- **Date:** 2026-09-14

### D75 — A1/A1B acceptance closeout: accepted on real-provider integration evidence, not an availability SLA

- **Decision:** external review accepts **A1B — Gemini Explanation
  Provider Adapter** (`gemini-interactions-v0.1`), and with it closes out
  **A1 — Structured AI Explanation** (A1A + A1B), on the accumulated
  real-provider evidence from the D72/D73/D74 hardening passes and their
  diagnostics:
  - **Success evidence:** a controlled real Gemini request — the real
    `GeminiExplanationProvider`, the existing synthetic smoke
    `AnalysisContext`, no live Binance — reached `provider == "GEMINI"`,
    `model == "gemini-3.8-flash"`, `FINAL_STATUS == AVAILABLE`,
    `10947.2ms` elapsed, `token_usage == 2434`, completing A1A's full
    schema/grounding/claims validation path end-to-end with no bypass.
  - **Failure/resilience evidence:** the default production smoke has also
    observed `TIMEOUT` (the trigger for D74's timeout-policy hardening); a
    Gemini high-demand HTTP `500` was observed directly; and a controlled
    single-request diagnostic observed `FINAL_STATUS == PROVIDER_ERROR` /
    `SANITIZED_PROVIDER_ERROR == "gemini transient server error (500)"`.
    In every failure case, the adapter's sanitized `ProviderError` ->
    `ExplanationResult` path surfaced the failure safely — no escaped
    exception, no raw Gemini payload/headers/API key exposed, no break in
    deterministic (non-AI) analysis.
  - **Acceptance interpretation, stated explicitly:** this acceptance
    establishes A1B's **integration correctness and graceful-failure
    behavior** — the adapter correctly reaches Gemini, correctly completes
    A1A's validation on success, and correctly/safely degrades on Gemini
    failure or overload. **It is not, and does not establish, a claim that
    external Gemini provider availability meets any SLA; 100% external
    provider availability is explicitly not required for A1B acceptance.**
    Provider reliability at production scale is a separate, deferred
    concern (see below).
- **Deferred, NOT implemented by this closeout** (documentation-only
  decision, no executable change):
  - **A3 must:** expose deterministic (non-AI) analysis independently of
    AI provider availability; gracefully represent AI explanation as
    temporarily unavailable rather than blocking the rest of the response
    on it; never expose raw internal `failure_detail`/`ProviderError` text
    to public clients.
  - **A7 must, before public launch:** define provider availability/
    latency SLOs; add monitoring/metrics for provider failures and
    latency; evaluate circuit-breaker behavior; evaluate provider/model
    fallback; evaluate stable Gemini fallback model candidates separately;
    perform concurrency/load/quota testing.
  These are recorded as mandatory forward requirements on A3/A7, not
  implemented here — this closeout is documentation/status only.
- **NOT changed (deliberately):** no executable production logic —
  `service.py` (timeout/retry constants), `gemini.py`, `gemini_config.py`,
  `gemini_prompt.py`, `grounding.py`, `facts.py`, `claims.py`,
  `context.py`, `models.py`, `provider.py`, `prompt.py` are all
  byte-for-byte unchanged by this task. No new Gemini API request was made
  during this closeout — the evidence above was gathered across the prior
  D72/D73/D74 diagnostics (each already recorded in its own decision
  entry) and is only being formally recorded as the acceptance basis here.
- **Tests:** the existing offline suite is unaffected — no test added,
  removed, or modified by this closeout. Full engine suite unchanged at
  1270 passed, 89 skipped. `ruff check .` clean. No live external request
  in CI or in this task.
- **Scope:** `CURRENT_PHASE.md`, `docs/ROADMAP.md`, `docs/
  A1_STRUCTURED_AI_EXPLANATION.md`, `docs/A1B_GEMINI_PROVIDER.md`, `docs/
  DECISIONS.md` (this entry), `reviews/OPTION_A_A1B_REVIEW_CHECKLIST.md` —
  documentation and status only. No change to any file under `services/
  engine/app/`, `services/engine/tests/`, `services/engine/scripts/`,
  `services/engine/research/*/results/`, `services/engine/alembic/`, or
  `apps/web/` — verified via `git diff` against the starting HEAD,
  `08f3556b1fe3a8316563445e2229ec46708a723e`. No historical guard baseline
  SHA moved. No public endpoint added; no frontend; no DB migration; no
  user authentication; A2 not begun (only unlocked); no 2025/2026 access;
  `risk-v0.1` not modified.
- **Reason:** A1B's remaining open item before this closeout was external
  acceptance itself — its integration correctness (real request reaching
  `AVAILABLE` through the full validation path) and its failure-handling
  safety (multiple real failure modes surfaced sanitized, without breaking
  deterministic analysis) are now both demonstrated with real-provider
  evidence, not merely offline fakes. Accepting on this evidence, while
  explicitly scoping the acceptance to integration correctness rather than
  provider availability, keeps the review honest: it does not claim
  something not yet tested (production-scale reliability), and it
  explicitly hands the reliability work to A3/A7 as mandatory forward
  requirements rather than leaving it implicit.
- **Status:** A0 = `DONE / ACCEPTED`. **A1 = `DONE / ACCEPTED`** (A1A +
  A1B). A1A = `DONE / ACCEPTED`. **A1B = `DONE / ACCEPTED`** (accepted on
  integration-correctness and graceful-failure evidence; not an
  availability SLA — see interpretation above). **A2 = `UNLOCKED / NEXT`**
  — A1 completion/review is satisfied; A2 has not been started. A3–A7
  remain `LOCKED / FUTURE`, with the A3/A7 forward requirements above now
  recorded. Research status unchanged: R2A = `DONE / ACCEPTED`; R2B =
  `DONE / ACCEPTED, NOT_SUPPORTED_FOR_ECONOMIC_RESEARCH`; R2C = `LOCKED /
  DO NOT RUN`; Phase 12B = `LOCKED / DO NOT RUN`; 2025 MODEL PERFORMANCE =
  `UNCONSUMED`; 2026 EXTERNAL HOLDOUT = `UNTOUCHED`.
- **Date:** 2026-09-18

### D76 — A2A: provider-neutral Chart Review domain + deterministic reconciliation core

- **Decision:** with A1 (A1A + A1B) externally accepted (D75), begin
  **A2 — AI Chart Review / Vision** — the old deferred Chart Vision phase,
  reopened under the accepted "AI Chart Review" positioning (never "AI
  Prediction"/"AI Confidence"/"Guaranteed Signal"). Split into two
  reviewed slices, mirroring the A1A/A1B pattern: **A2A** (this task —
  provider-neutral Chart Review domain + deterministic reconciliation
  core) and **A2B** (a future, separately reviewed concrete Gemini
  multimodal adapter + real vision smoke, `LOCKED`). New package:
  `services/engine/app/chart_review/`
  (`models.py`/`image.py`/`context.py`/`provider.py`/`prompt.py`/
  `reconciliation.py`/`claims.py`/`service.py`). New frozen versions:
  `CHART_REVIEW_CONTEXT_VERSION = "chart-review-context-v0.1"`,
  `CHART_READING_SCHEMA_VERSION = "chart-reading-schema-v0.1"`,
  `CHART_REVIEW_CONTRACT_VERSION = "chart-review-v0.1"`,
  `CHART_RECONCILIATION_VERSION = "chart-reconciliation-v0.1"`,
  `CHART_REVIEW_PROMPT_VERSION = "chart-review-prompt-v0.1"`.
- **Domain boundary.** `ChartReviewContext` (`context.py`) is the only
  trusted input, built exclusively from `app.market_data`/`app.features`/
  `app.signals` objects — no research package imported, no client JSON
  deserializer for authoritative facts. It validates exact symbol/
  timeframe/analysis-open-time/feature-version alignment and UTC-only
  timestamps (candle, features, signal, market_data_as_of, and every
  optional `recent_candles` entry), mirroring A1A's `AnalysisContext`
  discipline. Every image-derived value is wrapped in a generic
  `ImageObservation[T]` (`models.py`) whose `source="IMAGE_EXTRACTION"`/
  `authoritative=False` are fixed `Literal`s — pydantic rejects any
  attempt to construct one with `authoritative=True`, so a chart
  screenshot can never overwrite or mutate authoritative backend market
  data by construction, not merely by convention. The raw provider-output
  schema `ChartReading` is `extra=forbid` and never decides final
  reconciliation status; every field but `readable` is nullable/empty — a
  provider is never forced to invent information it did not see.
  `ChartReviewResult` keeps `authoritative_market_snapshot` (populated on
  every result, including every failure, before the provider is ever
  invoked) and `ai_chart_reading` (populated only on `AVAILABLE`)
  structurally separate — never flattened into one merged object. A1A's
  `GROUNDING_FAILURE` status is deliberately never reused: a valid
  image-derived number that merely differs from backend data is a
  reconciliation classification (`DATA_CONFLICT`), not a service-level
  grounding failure — `status` (did the AI layer mechanically succeed) and
  `classification` (how the successfully-obtained reading compares to
  authoritative data) are kept distinct.
- **Image validation (`image.py`).** Frozen
  `ALLOWED_CHART_IMAGE_MIME_TYPES = {"image/png","image/jpeg","image/webp"}`,
  `MAX_CHART_IMAGE_BYTES = 8 * 1024 * 1024`. `build_chart_image_input()`
  rejects a zero-byte input, an over-limit input, and an unsupported MIME
  type — in that order, before any provider invocation. `ChartImageInput`
  never holds raw bytes, only `mime_type`/`byte_length`/`content_digest`
  (SHA-256, deterministic); raw bytes exist only as a transient local
  function argument and never appear in a model's `repr()`, an error
  message, or result provenance — verified directly with an embedded
  marker-string test. EXIF/filename metadata is never inspected or
  trusted. Since `ChartReviewService.review()` only ever accepts an
  already-validated `ChartImageInput`, provider invocation is structurally
  gated behind successful image validation.
- **Provider abstraction (`provider.py`, `prompt.py`).**
  `ChartVisionProvider` is a provider-neutral `async` Protocol, distinct
  from A1A's `ExplanationProvider` by design — A2A does **not** reuse A1's
  "every number must already exist in backend facts" numeric-grounding
  rule, since image extraction is inherently new, non-authoritative
  information rather than a restatement of supplied facts.
  `ChartVisionProviderRequest` carries only frozen versions, positioning
  constraints, the byte-free image envelope, optional non-binding
  user-selected symbol/timeframe hints, and the required output-section
  list. No `google.genai`/OpenAI/Anthropic/image-generation SDK/external
  OCR library is imported anywhere in the package — no live provider
  exists in A2A.
- **Reconciliation (`reconciliation.py`).** One documented, deterministic
  precedence order: `UNREADABLE_CHART` > `MISSING_CONTEXT` >
  `SYMBOL_MISMATCH` > `TIMEFRAME_MISMATCH` > `STALE_CHART` >
  `DATA_CONFLICT` > `MATCH`. Symbol/timeframe normalization uses only the
  explicit aliases named in the accepted A0 contract
  (`"btc/usdt"`/`"BTC-USDT"` -> `"BTCUSDT"`; `"15m"`/`"1h"`/`"4h"` ->
  `"M15"`/`"H1"`/`"H4"`) — never a fuzzy mapper; an unrecognized value
  normalizes to a mismatch, never a guess. Two previously-undetermined
  numeric thresholds are frozen as explicit v0.1 rules (the accepted A0
  contract said "materially older"/"materially disagree" without a
  number):
  ```
  STALE_AFTER_BARS = 2
  chart_visible_timestamp < latest_closed_candle_open_time - 2*timeframe_duration
      => STALE_CHART (strict <, exact boundary is NOT stale)

  CURRENT_PRICE_CONFLICT_ATR_MULTIPLIER = 1.0
  abs(visible_current_price - reference_close) > atr14 * 1.0
      => DATA_CONFLICT (strict >, exactly 1.0 ATR is NOT a conflict)
  ```
  The price-conflict reference candle is resolved only by an exact
  chart-visible-timestamp match against `context.candle` or
  `context.recent_candles`; no candle is ever invented. ATR14 is only
  known for `context.candle` itself (the sole supplied `FeatureRow`) — if
  the resolved reference candle is not `context.candle`, or ATR is
  `None`/non-finite/non-positive, the comparison is recorded as
  unavailable (no conflict, no warning), never guessed. v0.1 deliberately
  does **not** compare support/resistance levels or trend structure to
  backend data — those remain descriptive, non-authoritative observations,
  since support/resistance may legitimately sit far from price and no
  directly comparable "visual trend" field exists on the deterministic
  Technical Bias engine. When multiple problems exist simultaneously,
  every detected warning is preserved while the top-level classification
  still follows the precedence above.
- **Claims (`claims.py`).** A narrow, deterministic phrase check —
  self-contained, does not import `app.explanations` — rejects guaranteed
  profit/buy/sell, win probability, probability of profit, validated
  confidence, certain to rise/fall, and pasti profit/naik/turun, with the
  same short negation-lookback technique as A1A's claims checker so a
  denial (e.g. "not guaranteed profit") is never misclassified as an
  affirmative claim. A safe screenshot annotation that passes this check
  remains a labeled `IMAGE_EXTRACTION` observation — never promoted into
  VSignal's own interpretation.
- **Service (`service.py`).** Frozen A2A offline-core policy
  `MAX_ATTEMPTS = 1`, `TIMEOUT_SECONDS = 20.0` — deliberately not copied
  from A1's values: chart-vision requests are heavier than text
  explanation, A1's own live evidence already showed Gemini text latency
  can exceed 10s, and A2B will collect real vision-latency evidence before
  this is revised; no second A2A application-level retry, to avoid
  duplicate image-model cost during initial vision integration. An
  unexpected ordinary exception from a provider adapter is caught (never
  `BaseException`) and safely becomes a non-retryable `PROVIDER_ERROR`,
  exactly like A1A's D70 safety boundary. Provider failure never damages
  or mutates the authoritative context.
- **Tests:** `services/engine/tests/chart_review/` — 96 new tests, fully
  offline (no `GEMINI_API_KEY`, no network call, no live Binance):
  domain/provenance (`test_models.py`), image validation (`test_image.py`),
  context alignment (`test_context.py`, incl. the research-import
  structural guard), reconciliation precedence/boundary rules
  (`test_reconciliation.py`), service orchestration
  (`test_service.py`), and claims (`test_claims.py`). Full engine suite:
  1366 passed, 89 skipped (was 1270 passed before this task). Ruff clean.
- **Scope:** `services/engine/app/chart_review/` (new package),
  `services/engine/tests/chart_review/` (new test package),
  `docs/A2_CHART_REVIEW.md` (new), `reviews/OPTION_A_A2A_REVIEW_CHECKLIST.md`
  (new), plus updates to `CURRENT_PHASE.md`, `docs/ROADMAP.md`, `docs/
  PRODUCT_DECISION_SUPPORT_SPEC.md`, `docs/PRODUCT_ARCHITECTURE.md`, `docs/
  AI_EXPLANATION_CONTRACT.md`, `docs/DECISIONS.md` (this entry), `docs/
  TESTING_STRATEGY.md`, `README.md`, and `prompts/
  OPTION_A_A2A_CHART_REVIEW_CORE_PROMPT.md` (new). No change to
  `services/engine/app/explanations/`, `services/engine/app/market_data|
  features|signals|risk|persistence|backtest|api/`, `app/main.py`,
  `app/config.py`, `services/engine/alembic/`, `services/engine/
  research/*/results/`, or `apps/web/` — verified via empty `git diff`
  against the starting HEAD, `3e1f684667997e5161d64809550914072c905598`,
  on each of those paths. No historical guard baseline SHA moved. No
  public endpoint added; no frontend; no DB migration; no user
  authentication; A2B not begun; no 2025/2026 access.
- **Reason:** A1's acceptance (D75) unblocked the next product-track
  slice. Splitting A2 into A2A/A2B mirrors the A1A/A1B pattern that worked
  well for A1 — a provider-neutral, fully offline-testable domain core
  reviewed and accepted on its own merits before any real vision provider
  or its real-latency/real-failure evidence exists, so the deterministic
  reconciliation contract (precedence order, stale/conflict thresholds,
  non-authoritative image-observation guarantee) can be reviewed
  independently of any one vendor's behavior.
- **Status:** A0 = `DONE / ACCEPTED`. A1 = `DONE / ACCEPTED` (A1A + A1B).
  **A2 = `ACTIVE`.** **A2A = `REVIEW_PENDING`** (implementation + offline
  tests complete, awaiting external review — not marked `DONE` before that
  review). **A2B = `LOCKED`.** A3–A7 remain `LOCKED / FUTURE`. Research
  status unchanged: R2A = `DONE / ACCEPTED`; R2B = `DONE / ACCEPTED,
  NOT_SUPPORTED_FOR_ECONOMIC_RESEARCH`; R2C = `LOCKED / DO NOT RUN`; Phase
  12B = `LOCKED / DO NOT RUN`; 2025 MODEL PERFORMANCE = `UNCONSUMED`; 2026
  EXTERNAL HOLDOUT = `UNTOUCHED`.
- **Date:** 2026-09-18

### D77 — A2A external review hardening: provider image boundary, timestamp validation, sanitized failures, version alignment, claim scope

- **Decision:** an external review of D76's A2A implementation found five
  blocking/high-priority issues, all fixed without starting A2B, adding
  Gemini, making a network call, adding a public route, or touching A1/
  research/DB-Alembic/`apps/web`. A2A remains `REVIEW_PENDING`.
  1. **P0 — the provider request had no actual image
     (`gemini.py`-equivalent problem, but for A2).** `build_chart_image_
     input()` computed metadata and discarded the raw bytes;
     `ChartVisionProviderRequest` carried only that metadata — a future
     A2B adapter would have nothing to send to a real vision API. Fixed by
     introducing `ChartImagePayload` (`image.py`): an ephemeral
     `@dataclass(frozen=True)` carrying `envelope: ChartImageInput` +
     `data: bytes`, with `data: bytes = field(repr=False)` — a mechanical
     guarantee (verified empirically: `repr()`/`str()` of a payload built
     from a marker-containing byte string never contain the marker) that
     the raw bytes never leak into logs. `ChartVisionProvider.generate()`
     now takes `(request, payload)` as two separate arguments — the
     payload is deliberately never merged into the pydantic
     `ChartVisionProviderRequest`, so that request stays byte-free and
     safe to serialize (`model_dump_json()`) while a concrete adapter
     still receives the real bytes via the second argument. No
     base64/other obfuscation is used — the bytes are simply never placed
     on any logged/serialized object. `ChartReviewService.review()` now
     takes a `ChartImagePayload`; only `payload.envelope` ever reaches
     `ChartReviewResult`/`ChartReviewProvenance`; `payload` itself is
     discarded at the end of the call, never stored.
  2. **P1 — provider timestamp validation / MISSING_CONTEXT.**
     `ChartReading.visible_timestamp` accepted an arbitrary datetime,
     including naive or non-UTC-offset ones, which could reach
     `reconcile()` and risk an unsafe naive-vs-aware comparison. Fixed
     with a pydantic `field_validator` on `ChartReading` rejecting
     anything but exactly UTC (`utcoffset() != timedelta(0)`) at
     schema-validation time — safely contained as `INVALID_RESPONSE`,
     never a crash. Separately, `reconcile()`'s minimum MATCH-capable
     context previously excluded the visible timestamp from its
     `MISSING_CONTEXT` bar, so a readable chart with no visible timestamp
     silently reconciled as `MATCH` — contradicting the A2A spec's own
     frozen rule ("an absent visible timestamp contributes to
     `MISSING_CONTEXT` and is never guessed"). Fixed: the minimum bar now
     requires a visible timestamp alongside symbol/timeframe/price
     context. `STALE_AFTER_BARS = 2` and the strict-`<`-exact-boundary-
     not-stale rule are unchanged.
  3. **P1 — `failure_detail` could leak raw provider content.** The
     original code stored `str(provider_error)`,
     `f"unexpected provider exception: {exc!r}"`, and
     `str(ValidationError)` directly — a concrete SDK exception can embed
     request/response bodies or internal IDs, and pydantic's
     `ValidationError` echoes back the raw (possibly provider-supplied)
     value it rejected. Fixed: `ChartReviewResult.failure_detail` is now
     `models.FailureDetail`, a pydantic `Literal` type covering exactly
     four fixed strings (`"provider produced no response"`, `"chart
     vision provider error"`, `"invalid chart vision response"`, `"chart
     vision response violates content policy"`) — a mechanical guarantee,
     since pydantic itself rejects `ChartReviewResult` construction with
     any other string. Every `service.py` call site now uses one of these
     fixed constants regardless of the underlying cause; the unexpected-
     exception branch in `_generate_with_retry()` no longer embeds
     `repr(exc)` into the `ChartVisionProviderError` it raises. A future
     A2B may add its own provider-specific sanitized error classification
     (analogous to A1B's status-code mapping), but A2A itself must never
     trust arbitrary provider exception messages.
  4. **Authoritative version alignment.** `ChartReviewContext` construction
     checked `signal.feature_version == features.feature_version` (mutual
     agreement) but never verified either was the *accepted* production
     version. Fixed: added
     `features.feature_version == app.features.models.FEATURE_VERSION`,
     `signal.feature_version == FEATURE_VERSION`, and
     `signal.strategy_version == app.signals.STRATEGY_VERSION` — reusing
     the canonical production constants (no duplicated literal version
     strings). `app.features`/`app.signals` implementations unmodified.
  5. **Screenshot annotations are observations, not claims.** The claims
     validator scanned `visible_indicators`/`annotations` alongside
     `trend_structure`/`limitations`, so a literal screenshot annotation
     like `"win probability 95%"` — the user's/chart's own content, not a
     VSignal claim — rejected the entire response. Fixed:
     `validate_chart_reading_claims()` now scans only `trend_structure`
     and `limitations` (the provider's own interpretive prose).
     `visible_indicators`/`annotations` are never scanned, are preserved
     verbatim, stay `source=IMAGE_EXTRACTION`/`authoritative=False`, and
     (independently, via `reconcile()` never reading them and
     `authoritative=True` remaining mechanically impossible) can never be
     promoted into `trend_structure`, the authoritative snapshot,
     Technical Bias, or reconciliation interpretation. A provider-authored
     `trend_structure = "guaranteed buy"` is still rejected.
  - **Additional hardening (mechanical model validation, not scope
    creep):** `ImageObservation` now carries `extra="forbid"` — a provider
    can no longer smuggle an extra field (`confidence`/`verified`)
    alongside a legitimate observation, including nested inside
    `ChartReading`; it is rejected as `INVALID_RESPONSE`, not silently
    ignored. `authoritative=True` remains mechanically impossible (a fixed
    `Literal`, unchanged). `ChartReviewResult` gained a
    `model_validator(mode="after")` status invariant: `AVAILABLE` requires
    both `ai_chart_reading` and `classification`; every other status
    forbids both — enforced at construction by pydantic, not left to
    service-code convention.
- **NOT changed (deliberately):** A2B not started; no Gemini/OpenAI/
  Anthropic/image-generation/OCR SDK added; no network call made anywhere
  in this task; no public upload/API route added; `app/explanations/`
  (A1), `app/market_data/`, `app/features/`, `app/signals/`, `app/risk/`,
  `app/api/`, `app/main.py`, `app/config.py`,
  `services/engine/alembic/`, `services/engine/research/`, and `apps/web/`
  are all byte-for-byte unchanged. The accepted A0 reconciliation
  classification set (`MATCH`/`SYMBOL_MISMATCH`/`TIMEFRAME_MISMATCH`/
  `STALE_CHART`/`UNREADABLE_CHART`/`MISSING_CONTEXT`/`DATA_CONFLICT`) and
  its precedence order are unchanged; `CURRENT_PRICE_CONFLICT_
  ATR_MULTIPLIER=1.0` (strict `>`), `STALE_AFTER_BARS=2` (strict `<`),
  `MAX_ATTEMPTS=1`, `TIMEOUT_SECONDS=20.0` are all unchanged.
- **Tests:** `services/engine/tests/chart_review/` grew from 96 to 127
  tests (+31): real image bytes proven to reach a fake
  `ChartVisionProvider` and a sentinel byte marker proven absent from
  request/payload repr, request JSON serialization, and result
  repr/JSON/provenance; a naive/non-UTC `visible_timestamp` proven
  rejected at schema-validation time before it can reach `reconcile()`; an
  absent visible timestamp proven `MISSING_CONTEXT` (regression on the
  prior, now-corrected `MATCH` behavior); sentinel-secret tests proving a
  `ChartVisionProviderError` message, an unexpected exception's text, and
  a `ValidationError`'s rejected input value cannot appear in
  `failure_detail` or `repr(result)`; an unsupported `feature_version`/
  `strategy_version` proven rejected even when internally self-consistent,
  and the accepted frozen production versions proven to pass; a literal
  `annotations`/`visible_indicators` observation containing a prohibited
  phrase proven preserved and non-rejecting, contrasted with a
  provider-authored `trend_structure` still being rejected; a nested
  `ImageObservation` extra field proven rejected; `ChartReviewResult`'s
  status invariants and `FailureDetail`'s fixed-`Literal` type proven to
  reject invalid construction. Full engine suite: 1397 passed, 89 skipped
  (was 1366 passed before this task). Ruff clean. No live external request
  made during this task.
- **Scope:** `services/engine/app/chart_review/` (all 8 modules touched;
  no new module beyond the 2 additions the D76 implementation already
  made — `image.py`, `claims.py`), `services/engine/tests/chart_review/`
  (all 6 test files touched, no new file), plus
  `docs/A2_CHART_REVIEW.md`, `docs/DECISIONS.md` (this entry),
  `docs/TESTING_STRATEGY.md`, `CURRENT_PHASE.md`,
  `reviews/OPTION_A_A2A_REVIEW_CHECKLIST.md`. No change to any file under
  `services/engine/app/explanations|market_data|features|signals|risk|
  persistence|backtest|api/`, `app/main.py`, `app/config.py`,
  `services/engine/alembic/`, `services/engine/research/*/results/`, or
  `apps/web/` — verified via empty `git diff` against the starting HEAD,
  `e2b8a8b79ac1e6a07a086b8bc8ae81ae6fac7ccc`, on each of those paths. No
  historical guard baseline SHA moved.
- **Reason:** the P0 image-payload gap was a genuine hard blocker — A2B
  could not have been built on the D76 design at all, since the adapter
  would have had no image to send. The P1 timestamp and failure-detail
  findings are both instances of the same underlying discipline A1B's own
  D72/D73 hardening passes established: trust nothing from a provider or
  an exception without translating it through an explicit, reviewed,
  sanitized boundary first. The version-alignment and claims-scope
  findings correct two places where the original v0.1 freeze was either
  under-specified (version alignment) or over-broad (claims scope in a way
  that would have silently destroyed legitimate non-authoritative
  observations) relative to the accepted A0 contract's own intent.
- **Status:** A0 = `DONE / ACCEPTED`. A1 = `DONE / ACCEPTED` (A1A + A1B).
  **A2 = `ACTIVE`.** **A2A = `REVIEW_PENDING`** (hardening applied,
  offline tests complete, awaiting external review — not marked `DONE`
  before that review). **A2B = `LOCKED`.** A3–A7 remain `LOCKED / FUTURE`.
  Research status unchanged: R2A = `DONE / ACCEPTED`; R2B = `DONE /
  ACCEPTED, NOT_SUPPORTED_FOR_ECONOMIC_RESEARCH`; R2C = `LOCKED / DO NOT
  RUN`; Phase 12B = `LOCKED / DO NOT RUN`; 2025 MODEL PERFORMANCE =
  `UNCONSUMED`; 2026 EXTERNAL HOLDOUT = `UNTOUCHED`.
- **Date:** 2026-09-18

### D78 — A2A external review hardening, round 2: payload validation bypass, canonical product universe, price-comparison-unavailable surfacing

- **Decision:** a second, final external review of A2A (after D77's
  hardening pass) found three P1 issues, all fixed without starting A2B,
  adding Gemini, making a network call, adding a public route, or
  touching A1/research/DB-Alembic/`apps/web`. A2A remains `REVIEW_PENDING`.
  1. **P1 — `ChartImagePayload` validation could be bypassed by direct
     construction.** D77 introduced `ChartImagePayload(envelope, data)` as
     a frozen dataclass to carry the raw bytes a future A2B adapter needs
     — but `envelope` was a plain constructor field, so a caller could
     construct `ChartImagePayload(envelope=..., data=...)` with an
     envelope describing different bytes than `data`, making the claim
     "provider invocation structurally happens only after validation" not
     mechanically true. Fixed: `envelope` is now `field(init=False)` — not
     a constructor parameter at all — and `__post_init__` (which runs
     unconditionally, on every construction path) calls
     `build_chart_image_input(self.data, mime_type=self.mime_type)` and
     assigns the result via `object.__setattr__` (required since the
     dataclass is frozen). `build_chart_image_payload()` is now a
     one-line wrapper (`ChartImagePayload(mime_type=mime_type,
     data=data)`) — direct construction and the builder are equivalent,
     and both validate and self-derive their envelope identically. A
     metadata/data mismatch is now impossible by construction, not merely
     discouraged. `ChartImageInput.model_config` also gained
     `extra="forbid"`.
  2. **P1 — context did not enforce the canonical product universe.**
     `ChartReviewContext` validated cross-object equality
     (candle/features/signal all agreeing) and, since D77, the accepted
     production feature/strategy versions — but never checked that the
     selected `symbol`/`timeframe` themselves were within the actual
     supported product universe. A manually constructed but internally
     self-consistent trusted-domain object set (e.g.
     `symbol="DOGEUSDT"`, `timeframe="D1"`) could satisfy every prior
     check. Worse, `reconciliation._is_stale()` performs a bare
     `TIMEFRAME_SECONDS[context.selected_timeframe]` lookup, so an
     unsupported timeframe could have escaped as an unhandled `KeyError`
     at reconciliation time. Fixed: `build_chart_review_context()` now
     requires `symbol in app.market_data.symbols.SUPPORTED_SYMBOLS` and
     `timeframe in app.market_data.symbols.TIMEFRAME_SECONDS` — reusing
     those canonical constants, not duplicating the literal sets.
     Deliberately does not call `validate_symbol()`/`validate_timeframe()`
     (those normalize case/whitespace before checking membership) — a
     lowercase or otherwise non-canonical selection is rejected outright,
     never silently normalized. Because every `ChartReviewContext` a
     correctly-written caller passes to `reconcile()` is built through
     this function, an unsupported timeframe can now never reach the
     `TIMEFRAME_SECONDS[...]` lookup — the `KeyError` class of bug is
     closed structurally.
  3. **P1 — an unreconcilable current price could silently produce
     `MATCH` with no warning.** The prior current-price check returned a
     bare `bool` (`price_conflict`), overloading `False` to mean both
     "compared and found no conflict" and "could not compare at all" (no
     exact reference candle; a recent-candle match with no ATR at that
     time; `atr14` unavailable/invalid) — contradicting the A2A spec's own
     explicit rule to "preserve a warning" / "record that the comparison
     was unavailable" in exactly those cases. Fixed: the internal check
     (`reconciliation._compare_current_price()`) now returns one of four
     explicit `_PriceComparison` outcomes (`NOT_APPLICABLE`/`NO_CONFLICT`/
     `CONFLICT`/`UNAVAILABLE`). `UNAVAILABLE` appends a new warning,
     `CHART_PRICE_COMPARISON_UNAVAILABLE`, alongside whatever
     `classification` the unchanged, frozen precedence order produces —
     **no new `ReconciliationClassification` value was added.** A result
     of `classification=MATCH`, `warnings=
     ("CHART_PRICE_COMPARISON_UNAVAILABLE",)` is now a legitimate,
     explicitly documented outcome meaning: no mismatch/conflict was
     detected by the checks that could run, but current-price consistency
     was specifically NOT verified — recorded in `docs/A2_CHART_REVIEW.md`
     so future A4 UI work does not render this as a fully verified match.
     `NOT_APPLICABLE` (no `visible_current_price` supplied at all) never
     manufactures the warning — a chart with only support/resistance
     levels is not penalized for lacking a current-price marker to begin
     with.
- **NOT changed (deliberately):** the accepted seven-value reconciliation
  classification set and its precedence order
  (`UNREADABLE_CHART`>`MISSING_CONTEXT`>`SYMBOL_MISMATCH`>
  `TIMEFRAME_MISMATCH`>`STALE_CHART`>`DATA_CONFLICT`>`MATCH`);
  `STALE_AFTER_BARS=2` (strict `<`); `CURRENT_PRICE_CONFLICT_ATR_
  MULTIPLIER=1.0` (strict `>`); `MAX_ATTEMPTS=1`; `TIMEOUT_SECONDS=20.0`;
  `source=IMAGE_EXTRACTION`/`authoritative=False` on every image
  observation; the D77 sanitized-`failure_detail`/claims-scope/version-
  alignment fixes. A2B not started; no Gemini/OpenAI/Anthropic/image-
  generation/OCR SDK added; no network call made anywhere in this task;
  no public upload/API route added; `app/explanations/` (A1),
  `app/market_data/` (imported from only — `SUPPORTED_SYMBOLS`/
  `TIMEFRAME_SECONDS` reused, not modified), `app/features/`,
  `app/signals/`, `app/risk/`, `app/api/`, `app/main.py`, `app/config.py`,
  `services/engine/alembic/`, `services/engine/research/`, and
  `apps/web/` are all byte-for-byte unchanged.
- **Tests:** `services/engine/tests/chart_review/` grew from 127 to 149
  tests (+22): direct `ChartImagePayload` construction proven to still
  reject empty/over-8-MiB/unsupported-MIME bytes; `envelope` proven
  rejected as a constructor keyword argument (`TypeError`); the resolved
  digest/length proven always derived from the payload's own actual
  bytes; an end-to-end test proving the bytes a fake provider actually
  receives hash/length exactly to `request.image`; an unsupported
  selected symbol/timeframe proven rejected even when candle/features/
  signal are all internally self-consistent with it; a lowercase/non-
  canonical selection proven rejected rather than normalized; all four
  canonical symbols and all three canonical timeframes proven accepted;
  an unsupported timeframe proven to never reach `reconcile()`'s
  `TIMEFRAME_SECONDS[...]` lookup; every `CHART_PRICE_COMPARISON_
  UNAVAILABLE` trigger (no exact reference candle, a recent-candle match
  with no ATR at that time, `atr14=None`/non-finite/`<=0`) proven to
  surface the warning; the exact-boundary/no-conflict/support-resistance-
  alone cases proven to carry no such warning; a higher-precedence
  problem proven to still preserve the warning alongside it. Full engine
  suite: 1419 passed, 89 skipped (was 1397 passed before this task). Ruff
  clean. No live external request made during this task.
- **Scope:** `services/engine/app/chart_review/context.py`/`image.py`/
  `reconciliation.py` (modified, no new module), `services/engine/tests/
  chart_review/test_context.py`/`test_image.py`/`test_reconciliation.py`/
  `test_service.py` (modified, no new file), plus
  `docs/A2_CHART_REVIEW.md`, `docs/DECISIONS.md` (this entry),
  `docs/TESTING_STRATEGY.md`, `CURRENT_PHASE.md`,
  `reviews/OPTION_A_A2A_REVIEW_CHECKLIST.md`. No change to any file under
  `services/engine/app/explanations|market_data|features|signals|risk|
  persistence|backtest|api/`, `app/main.py`, `app/config.py`,
  `services/engine/alembic/`, `services/engine/research/*/results/`, or
  `apps/web/` — verified via empty `git diff` against the starting HEAD,
  `83121ed76b8400152195d2a9b069744f6d67a7e4`, on each of those paths. No
  historical guard baseline SHA moved.
- **Reason:** the payload-bypass finding closes a genuine gap between what
  the D77 docstrings claimed ("provider invocation structurally happens
  only after validation") and what the type system actually enforced —
  closing it at the type boundary (no constructor parameter for
  `envelope`) rather than relying on callers to only ever use the builder
  function is the same discipline D77 itself established for
  `authoritative=True`. The canonical-universe finding closes a real,
  concrete crash class (`KeyError` on an unsupported timeframe reaching
  reconciliation) that a hand-built trusted-domain object set could
  trigger, even though no such object is currently produced by the
  accepted market-data/signal engines — defense in depth against a
  parameter-construction mistake, not a defect in those frozen engines
  themselves. The price-comparison finding corrects a case where A2A's
  own mechanical rigor (documented in D76/D77) was undermined by a single
  overloaded boolean silently collapsing "verified consistent" and
  "never checked" into the same observable result — exactly the kind of
  gap that would mislead a future A4 UI into showing unverified data as
  confirmed.
- **Status:** A0 = `DONE / ACCEPTED`. A1 = `DONE / ACCEPTED` (A1A + A1B).
  A2 = `ACTIVE`. **A2A = `REVIEW_PENDING`** (both hardening rounds
  applied, offline tests complete, awaiting external review — not marked
  `DONE` before that review). **A2B = `LOCKED`.** A3–A7 remain
  `LOCKED / FUTURE`. Research status unchanged: R2A = `DONE / ACCEPTED`;
  R2B = `DONE / ACCEPTED, NOT_SUPPORTED_FOR_ECONOMIC_RESEARCH`; R2C =
  `LOCKED / DO NOT RUN`; Phase 12B = `LOCKED / DO NOT RUN`; 2025 MODEL
  PERFORMANCE = `UNCONSUMED`; 2026 EXTERNAL HOLDOUT = `UNTOUCHED`.
- **Date:** 2026-09-18

### D79 — A2A acceptance closeout: accepted on the provider-neutral domain, privacy boundary, and reconciliation guarantees, not real-provider evidence

- **Decision:** external review accepts **A2A — Provider-Neutral Chart
  Review Core** (`chart-review-v0.1`) after two hardening rounds (D77,
  D78), on the accepted guarantees the accumulated D76/D77/D78 work
  establishes:
  - Every image-derived observation remains mechanically
    `source=IMAGE_EXTRACTION`/`authoritative=False` (a fixed `Literal`
    pair pydantic enforces at construction, not a convention).
  - Authoritative backend data (`AuthoritativeMarketSnapshot`) and AI
    image observations (`ai_chart_reading`) remain structurally separate
    — never flattened into one merged object.
  - Raw chart bytes reach the provider only through the ephemeral
    `ChartImagePayload`; its metadata (`envelope`) is derived from its
    own actual bytes on every normal construction path (`__post_init__`
    runs unconditionally; `envelope` is `field(init=False)`, not a
    constructor parameter) and cannot accept a caller-supplied envelope
    describing different bytes (D78).
  - Raw image bytes never enter `ChartReviewResult`/provenance/request
    serialization/error surfaces — verified directly with sentinel-marker
    tests (D77).
  - The canonical production symbol/timeframe universe
    (`app.market_data.symbols.SUPPORTED_SYMBOLS`/`TIMEFRAME_SECONDS`) is
    enforced at `build_chart_review_context()`, never silently normalized
    (D78) — closing a real `KeyError` risk at
    `reconciliation._is_stale()`'s `TIMEFRAME_SECONDS[...]` lookup.
  - Frozen `app.features.models.FEATURE_VERSION`/`app.signals.
    STRATEGY_VERSION` remain enforced, reused rather than duplicated
    (D77).
  - Image-visible timestamps require exact UTC, rejected at
    schema-validation time before ever reaching `reconcile()` (D77).
  - The seven reconciliation classifications
    (`MATCH`/`SYMBOL_MISMATCH`/`TIMEFRAME_MISMATCH`/`STALE_CHART`/
    `UNREADABLE_CHART`/`MISSING_CONTEXT`/`DATA_CONFLICT`) and their
    precedence order are exact and unchanged since D76.
  - `STALE_AFTER_BARS=2` (strict `<`) and `CURRENT_PRICE_CONFLICT_ATR_
    MULTIPLIER=1.0` (strict `>`) remain frozen and unchanged.
  - Current-price reconciliation explicitly distinguishes
    `NOT_APPLICABLE`/`NO_CONFLICT`/`CONFLICT`/`UNAVAILABLE` (D78);
    `CHART_PRICE_COMPARISON_UNAVAILABLE` is surfaced whenever a visible
    current price cannot actually be compared, and is documented
    (`docs/A2_CHART_REVIEW.md`) as never implying a verified price
    match — a `MATCH` carrying it means no conflict was *detected*, not
    that current price was *verified*.
  - Screenshot annotations/visible-indicator labels remain literal,
    non-authoritative image observations, never scanned as claims (D77).
  - `failure_detail` is always one of a small fixed, sanitized `Literal`
    set — never `str(exc)`/`repr(exc)`/raw validation input/raw claims
    text (D77).
  - A provider failure can never mutate or replace authoritative market
    data — `authoritative_market_snapshot` is built before the provider
    is ever invoked and is identical across every failure mode.
  - A2A contains no concrete Gemini provider, public upload endpoint,
    auth, frontend, DB migration, or research integration.
  - **Validation evidence accepted:** focused A2A 149 passed; full local
    1419 passed, 89 skipped, 33 warnings; CI run `35340583758`
    (`engine`=success, `web`=success), actual CI pytest 1508 passed, 33
    warnings.
- **Acceptance interpretation, stated explicitly:** this acceptance
  proves the provider-neutral domain, the privacy boundary,
  non-authoritative image semantics, deterministic reconciliation, and
  safe failure behavior — entirely offline, entirely against deterministic
  fake providers. **It does NOT prove:** Gemini Vision correctness (no
  concrete vision model has been exercised); real screenshot extraction
  accuracy (every test uses a fake `ChartVisionProvider`); real-provider
  latency/reliability (`MAX_ATTEMPTS=1`/`TIMEOUT_SECONDS=20.0` is a frozen
  placeholder policy, not evidence — contrast with A1B's D75 acceptance,
  which had real Gemini request evidence); public upload security (no
  upload endpoint exists); or multi-user isolation (no auth/per-user
  boundary exists). These remain **A2B** (concrete provider + real
  vision-latency evidence, analogous to A1B) and **A3/A7** (public
  orchestration, upload security, auth, SLOs, monitoring, fallback, load
  testing) responsibilities.
- **Deferred, NOT implemented by this closeout** (documentation-only
  decision, no executable change): A2B's concrete Gemini multimodal
  adapter and real vision smoke; A3's public upload/auth/orchestration
  boundary; A7's provider reliability/SLO/monitoring/fallback/load
  requirements (mirroring A1B's D75 A3/A7 forward requirements).
- **NOT changed (deliberately):** no executable production logic —
  `services/engine/app/chart_review/` is byte-for-byte unchanged by this
  task. No new Gemini API/network request was made during this closeout.
- **Tests:** the existing offline suite is unaffected — no test added,
  removed, or modified by this closeout. Full engine suite unchanged at
  1419 passed, 89 skipped. `ruff check .` clean. No live external request
  in CI or in this task.
- **Scope:** `CURRENT_PHASE.md`, `docs/ROADMAP.md`, `docs/
  A2_CHART_REVIEW.md`, `docs/DECISIONS.md` (this entry),
  `reviews/OPTION_A_A2A_REVIEW_CHECKLIST.md` — documentation and status
  only. No change to any file under `services/engine/app/`,
  `services/engine/tests/`, `services/engine/research/*/results/`,
  `services/engine/alembic/`, or `apps/web/` — verified via `git diff`
  against the starting HEAD, `8b0029ab8748f3201964369376203377859be1c0`.
  No historical guard baseline SHA moved. No public endpoint added; no
  frontend; no DB migration; no user authentication; A2B not begun (only
  unlocked); no 2025/2026 access; `risk-v0.1` not modified.
- **Reason:** A2A's remaining open item before this closeout was external
  acceptance itself. Two hardening rounds closed every P0/P1 finding an
  external review raised — a real, structural image-byte gap that would
  have blocked A2B outright; a mechanical bypass of the boundary meant to
  guarantee "validation happens before provider invocation"; a version-
  alignment and claims-scope gap relative to the accepted A0 contract; a
  canonical-universe gap with a concrete crash-class consequence; and a
  silently-overloaded boolean that could have misrepresented an
  unverified price comparison as a verified match. With those closed, the
  provider-neutral domain and reconciliation core are sound on their own
  terms — accepting now, while being explicit that this says nothing
  about a real vision provider's behavior, keeps the review meaningful
  and sets the correct expectation for A2B rather than implying more
  confidence than offline-only evidence supports.
- **Status:** A0 = `DONE / ACCEPTED`. A1 = `DONE / ACCEPTED` (A1A + A1B).
  A2 = `ACTIVE`. **A2A = `DONE / ACCEPTED`** (accepted on provider-neutral
  domain, privacy boundary, and deterministic reconciliation evidence; not
  real-provider evidence — see interpretation above). **A2B = `UNLOCKED /
  NEXT`** — A2A completion/review is satisfied; A2B has not been started.
  A3–A7 remain `LOCKED / FUTURE`. Research status unchanged: R2A = `DONE /
  ACCEPTED`; R2B = `DONE / ACCEPTED,
  NOT_SUPPORTED_FOR_ECONOMIC_RESEARCH`; R2C = `LOCKED / DO NOT RUN`; Phase
  12B = `LOCKED / DO NOT RUN`; 2025 MODEL PERFORMANCE = `UNCONSUMED`; 2026
  EXTERNAL HOLDOUT = `UNTOUCHED`.
- **Date:** 2026-09-18

### D80 — A2B: concrete Gemini chart vision provider adapter (implementation only, not accepted)

- **Decision:** with A2A externally accepted (D79) and A2B unlocked,
  implement **A2B — Gemini Chart Vision Provider Adapter**: the first
  concrete `ChartVisionProvider` behind the unchanged, accepted A2A
  provider-neutral core. No accepted A2A file
  (`context.py`/`image.py`/`models.py`/`provider.py`/`prompt.py`/
  `reconciliation.py`/`service.py`/`claims.py`/`__init__.py`) was
  modified — verified via `git diff`; the accepted contract
  (`ChartVisionProvider.generate(request, payload) ->
  ChartVisionProviderResponse`) was implementable exactly as specified,
  with no SDK constraint forcing a redesign. New files:
  `services/engine/app/chart_review/gemini_config.py` (frozen constants;
  `GeminiChartSettings` resolves `GEMINI_API_KEY` — the **same**
  environment variable name A1B uses, not a second key — as a
  `pydantic.SecretStr`, via an independent settings class deliberately
  not importing `app.explanations`, matching A2A's own self-contained
  pattern), `gemini_prompt.py` (`GEMINI_CHART_SYSTEM_INSTRUCTION` —
  establishes the model as a chart-reading extractor/reviewer, never a
  predictor; `build_gemini_chart_text_prompt()` — canonical sorted-key,
  compact-separator JSON serialization of only the already-approved
  `ChartVisionProviderRequest` fields; `build_gemini_chart_content()` —
  the frozen text-then-image Interactions `input` content list), and
  `gemini.py` (`GeminiChartVisionProvider` implementing the
  `ChartVisionProvider` protocol + `build_gemini_chart_vision_provider()`
  factory).
- **Image transport — inline base64 only, frozen order.** A2A already
  bounds screenshots to `<= MAX_CHART_IMAGE_BYTES` (8 MiB) and the image
  is transient, one-request input — no Gemini Files API, no GCS, no
  external URL. `base64.b64encode(payload.data)` happens only inside
  `gemini_prompt.py`, immediately before use in one content list, whose
  frozen order is **text, then exactly one image** content item
  (`resolution="high"`, exact `payload.envelope.mime_type` preserved, no
  `file_id`/`uri`/`url` key). The base64 string and raw bytes are never
  returned from any helper intended for logging and never appear in an
  exception message — verified directly with marker-byte tests. A2A's own
  `ChartImagePayload` already guarantees `payload.data` never appears in
  `repr()`/`str()` (D78); this task adds the equivalent guarantee for the
  derived base64 string.
- **Structured output — A2A's own schema, unmodified.**
  `response_format = {"type": "text", "mime_type": "application/json",
  "schema": ChartReading.model_json_schema()}` — taken directly from
  A2A's accepted `ChartReading` model with **no Gemini-specific
  translation layer**, since the real SDK's request construction does not
  locally validate the schema shape (it only serializes and transmits it)
  — confirmed by the offline `httpx.MockTransport` tests exercising real
  request construction without a live call. `ChartReading` was not
  weakened to satisfy Gemini. The adapter never reconciles, never decides
  a classification, and never sets `authoritative=true` — `ChartReading`
  validation, claims validation, and reconciliation remain
  `ChartReviewService`'s exclusive responsibility, exactly as before.
- **Retry ownership — independently re-verified, not shared code with
  A1B.** The same `google-genai==2.23.0` defect A1B's D72 verified
  (`_api_client.py`'s `retry_args()` helper mutates the shared
  `HttpRetryOptions` object in place at `Client.__init__`, coercing
  `attempts=0` -> `attempts=1` before the lazily-built Interactions
  bridge reads it) was independently re-confirmed for the chart-vision
  client and worked around identically: `client._api_client._http_
  options.retry_options.attempts = GEMINI_CHART_SDK_RETRY_ATTEMPTS` (0)
  applied after `genai.Client()` construction, before `.interactions` is
  first accessed. Verified directly: the constructed client's resolved
  `attempts == 0`; the Interactions bridge's own
  `sdk_configuration.retry_config.max_retries == 0`; a real
  `genai.Client` + `httpx.MockTransport` test proves exactly one actual
  HTTP attempt occurs under both a retryable status failure and a
  transport failure. `ChartReviewService`'s frozen `MAX_ATTEMPTS=1` is
  unchanged and remains the sole retry owner.
- **Error mapping mirrors A1B's translated exception surface,
  independently implemented.** The adapter catches
  `google.genai._gaos.lib.compat_errors.APITimeoutError`/
  `APIConnectionError`/`APIError` (never a raw `GenAiError`/raw `httpx`
  exception) and maps by `.status_code` to a sanitized
  `ChartVisionProviderError`: 408/429/5xx/timeout/connection retryable;
  400/401/403/404/409/422/other-4xx non-retryable. A completed-but-
  non-`"completed"` interaction status, a missing/empty `output_text`,
  and malformed JSON each map to a sanitized non-retryable error. No raw
  response body/headers/request body ever appears in an exception
  message. `ChartReviewService`'s own existing fixed `failure_detail`
  mapping (`"chart vision provider error"`, etc.) is unchanged by this
  task — the adapter's own sanitized message only affects the
  `retryable` flag and adapter-level debugging.
- **Timeout/retry policy deliberately not revised.** A2A's frozen
  `MAX_ATTEMPTS=1`/`TIMEOUT_SECONDS=20.0` are unchanged — real A2B vision
  latency has not yet been measured (no live call was made in this task),
  exactly mirroring how A1B's own `TIMEOUT_SECONDS` was only revised
  (D74) after real-latency evidence existed, not before.
- **Live smoke prepared, not executed.**
  `services/engine/scripts/smoke_gemini_chart_review.py` accepts a local
  image path and runs it through the real `ChartReviewService` against
  one synthetic, deterministic, trusted `ChartReviewContext` (used only
  for reconciliation plumbing, never described as live market data, no
  live Binance call). Prints no API key, no raw image, no base64, no raw
  SDK exception, no full raw provider response; on failure prints only
  the safe status and the fixed sanitized `failure_detail`. **This
  script was not executed against the real API during this
  implementation task** — the first real invocation is a separately
  authorized step after external code review, using the existing default
  `TIMEOUT_SECONDS=20.0`/`MAX_ATTEMPTS=1` (not preemptively raised).
- **Tests:** `services/engine/tests/chart_review/` grew from 149 to 239
  tests (+90): `test_gemini_config.py` (frozen constants, secret
  handling, SDK retry-zero resolution), `test_gemini_prompt.py`
  (deterministic text prompt, frozen content order, base64 fidelity, MIME
  preservation, `resolution="high"`, exactly-one-image, no File API/URI,
  hint-vs-fact system-instruction requirements), `test_gemini.py` (fake-
  client tests for request shape/structured-response/error-
  mapping/lifecycle/concurrency, plus real-SDK `httpx.MockTransport`
  tests independently confirming status-code translation, transport-
  failure translation, `max_retries == 0` resolution, and
  exactly-one-actual-HTTP-attempt behavior; sentinel-secret tests proving
  a fake secret embedded in a translated SDK exception's raw body never
  leaks through the sanitized adapter exception; a structural guard
  proving none of the three new modules imports `research`/`ml_model`/
  `ml_economic_target`/`r2_dataset`/`r2_model` or `app.explanations`).
  Full engine suite: 1509 passed, 89 skipped (was 1419 passed before this
  task). Ruff clean. **No live Gemini request was made during this
  implementation task.**
- **Scope:** `services/engine/app/chart_review/gemini.py`/
  `gemini_config.py`/`gemini_prompt.py` (new),
  `services/engine/tests/chart_review/gemini_fakes.py`/
  `test_gemini_config.py`/`test_gemini_prompt.py`/`test_gemini.py` (new),
  `services/engine/scripts/smoke_gemini_chart_review.py` (new), plus
  `docs/A2B_GEMINI_VISION_PROVIDER.md` (new),
  `reviews/OPTION_A_A2B_REVIEW_CHECKLIST.md` (new), and updates to
  `CURRENT_PHASE.md`, `docs/ROADMAP.md`, `docs/A2_CHART_REVIEW.md`,
  `docs/DECISIONS.md` (this entry), `docs/TESTING_STRATEGY.md`,
  `README.md`, `prompts/OPTION_A_A2B_GEMINI_VISION_PROVIDER_PROMPT.md`
  (new). No change to any accepted A2A implementation file, to
  `services/engine/app/explanations/` (A1/A1B), `app/market_data/`,
  `app/features/`, `app/signals/`, `app/risk/`, `app/api/`,
  `app/main.py`, `app/config.py`, `services/engine/alembic/`,
  `services/engine/research/*/results/`, or `apps/web/` — verified via
  empty `git diff` against the starting HEAD,
  `350c65d65de537b14272049dd5695b2fa5a0d715`, on each of those paths. No
  historical guard baseline SHA moved. No public endpoint added; no
  frontend; no DB migration; no user authentication; A3 not begun; no
  2025/2026 access.
- **Reason:** A2A's acceptance (D79) unblocked the next A2 slice, exactly
  as A1A's acceptance unblocked A1B. Implementing A2B as an isolated,
  fully offline-testable adapter — never touching accepted A2A code,
  never making a live call — lets the concrete provider be reviewed for
  correctness and safety on its own merits before any real-provider
  evidence exists, mirroring the A1A/A1B split that worked well
  previously and the D75 acceptance pattern that scoped A1B's acceptance
  honestly to what offline+real-provider evidence actually supported.
- **Status:** A0 = `DONE / ACCEPTED`. A1 = `DONE / ACCEPTED` (A1A + A1B).
  A2 = `ACTIVE`. A2A = `DONE / ACCEPTED`. **A2B = `REVIEW_PENDING`**
  (implementation + offline tests complete, no live Gemini request made,
  awaiting external code review AND a separately authorized real-image
  smoke — not marked `DONE` before both). A3–A7 remain `LOCKED / FUTURE`.
  Research status unchanged: R2A = `DONE / ACCEPTED`; R2B = `DONE /
  ACCEPTED, NOT_SUPPORTED_FOR_ECONOMIC_RESEARCH`; R2C = `LOCKED / DO NOT
  RUN`; Phase 12B = `LOCKED / DO NOT RUN`; 2025 MODEL PERFORMANCE =
  `UNCONSUMED`; 2026 EXTERNAL HOLDOUT = `UNTOUCHED`.
- **Date:** 2026-09-18

### D81 — A2B external-review hardening: sanitized Gemini schema, base64 repr redaction, smoke token-usage wrapper

- **Decision:** with A2B implemented but `REVIEW_PENDING` (D80), apply one
  narrow hardening pass addressing three external-review findings, without
  reopening A2A or changing any accepted A2A implementation file, and
  without making a live Gemini request.
- **Findings addressed:**
  1. The raw `ChartReading.model_json_schema()` sent as Gemini's
     structured-output schema contained JSON-Schema keywords outside
     Gemini's documented Interactions subset (`const`/`default` from
     `ImageObservation` `Literal` fields with defaults; `pattern` from the
     Decimal string-validation branch) — offline `MockTransport` tests
     only proved google-genai could serialize/send the request, not that
     Gemini's Interactions service would accept those keywords. Added
     `build_gemini_chart_response_schema()` in `gemini_prompt.py`, which
     recursively strips exactly `{"const", "default", "pattern"}` from a
     copy of `ChartReading.model_json_schema()` — `ChartReading` itself is
     never modified, and every other structural keyword (`$defs`/`$ref`/
     `type`/`format`/`title`/`description`/`enum`/`items`/`prefixItems`/
     `minItems`/`maxItems`/`minimum`/`maximum`/`anyOf`/`oneOf`/
     `properties`/`additionalProperties`/`required`) is preserved
     verbatim. `ChartReviewService`'s `ChartReading.model_validate()`
     remains the sole authoritative validator of whatever Gemini actually
     returns.
  2. `build_gemini_chart_content()` placed a plain `str` containing the
     full base64-encoded screenshot into the image content dict, so
     `repr(content)`/`repr(kwargs)` exposed the encoded image (existing
     tests checked only raw bytes, never the encoded form). Added
     `_SensitiveBase64(str)` in `gemini_prompt.py`, overriding only
     `__repr__()` to return `"<redacted-inline-image>"` — equality,
     hashing, `str()`, `isinstance()`, and `json.dumps()` are all
     unaffected, so the real transmitted bytes are unchanged.
  3. The live smoke script printed a fixed placeholder,
     `"TOKEN_USAGE: not exposed by ChartReviewResult"`, even though the
     A2B provider already receives `token_usage` on
     `ChartVisionProviderResponse` — A2A's `ChartReviewResult`/
     `AiChartReading` just doesn't surface it, and that gap is not being
     closed by modifying any accepted A2A model. Added
     `_TokenUsageCapturingProvider` to `scripts/smoke_gemini_chart_review.py`
     only — a narrow diagnostic decorator around the real
     `GeminiChartVisionProvider` that delegates `generate()` unchanged and
     retains only `last_provider`/`last_model`/`last_token_usage`, never
     the output dict, image bytes, base64, request, or raw SDK
     interaction. Also fixed in the same script: the synthetic candle's
     `close_time` was always `open_time + 1 hour` regardless of the
     selected `--timeframe`; `_synthetic_context()` now derives the
     duration from `app.market_data.symbols.TIMEFRAME_SECONDS`
     (M15/H1/H4), guarded by a new `_validate_timeframe()`.
- **Verification:** the schema-sanitization and base64-redaction proofs
  both go beyond fake-double inspection — `test_gemini.py`'s
  `test_real_sdk_transmits_sanitized_schema_and_exact_image_bytes` wires a
  real `google.genai.Client` to `httpx.MockTransport`, captures the actual
  serialized outbound HTTP request body, and asserts (a) no
  `const`/`default`/`pattern` keyword appears anywhere in the transmitted
  schema, (b) the transmitted schema equals
  `build_gemini_chart_response_schema()`'s output, (c) the raw
  `ChartReading.model_json_schema()` still contains those keywords
  (proving `ChartReading` is unmodified and the sanitizer does real work),
  and (d) the transmitted base64 image data decodes to the exact original
  screenshot bytes. `test_gemini_prompt.py` adds a recursive schema-walk
  test, a raw-vs-sanitized keyword-presence test, and fake-resource +
  JSON-round-trip tests proving the base64 string is absent from every
  `repr()` while still serializing identically to a plain `str`. A new
  `tests/chart_review/test_smoke_gemini_chart_review.py` (loaded by file
  path via `importlib`, since the smoke script lives outside `testpaths`,
  same pattern the script itself uses for its own imports) tests the
  wrapper's token-usage capture and the corrected candle duration for all
  three timeframes. Full engine suite and CI both green (see report for
  exact counts). Ruff clean. **No live Gemini request was made during
  this task.**
- **Scope:** `services/engine/app/chart_review/gemini.py`/
  `gemini_prompt.py` (modified — schema/content construction only, no
  change to `gemini_config.py`),
  `services/engine/tests/chart_review/test_gemini.py`/
  `test_gemini_prompt.py` (modified),
  `services/engine/tests/chart_review/test_smoke_gemini_chart_review.py`
  (new), `services/engine/scripts/smoke_gemini_chart_review.py`
  (modified), plus `docs/A2B_GEMINI_VISION_PROVIDER.md`,
  `docs/DECISIONS.md` (this entry), `docs/TESTING_STRATEGY.md`,
  `CURRENT_PHASE.md`, `reviews/OPTION_A_A2B_REVIEW_CHECKLIST.md`. No
  change to any accepted A2A implementation file
  (`context.py`/`image.py`/`models.py`/`provider.py`/`reconciliation.py`/
  `service.py`/`claims.py`, all byte-for-byte unchanged — verified via
  `git diff --stat`), to `app/explanations/` (A1/A1B), `app/market_data/`,
  `app/features/`, `app/signals/`, `app/risk/`, `app/api/`, `app/main.py`,
  `app/config.py`, `services/engine/alembic/`,
  `services/engine/research/*/results/`, or `apps/web/`. No historical
  guard baseline SHA moved. No public endpoint added; no frontend; no DB
  migration; no user authentication; A3 not begun.
- **Reason:** external review flagged that the offline `MockTransport`
  suite proved google-genai could serialize a request, not that Gemini's
  Interactions service would accept the raw Pydantic schema's
  provider-irrelevant keywords, and separately flagged a base64-in-repr
  privacy gap and a smoke script that silently discarded already-available
  token-usage metadata. All three are narrow, mechanically verifiable
  fixes that harden the existing A2B implementation without expanding its
  scope, reopening A2A's accepted contract, or requiring a live call —
  consistent with the A2A D77/D78 hardening-round pattern (external review
  -> narrow fix -> re-verify -> still not accepted) applied one level up.
- **Status:** A0 = `DONE / ACCEPTED`. A1 = `DONE / ACCEPTED` (A1A + A1B).
  A2 = `ACTIVE`. A2A = `DONE / ACCEPTED`. **A2B = `REVIEW_PENDING`**
  (hardened, still awaiting external code review AND a separately
  authorized real-image smoke — not marked `DONE` before both). A3–A7
  remain `LOCKED / FUTURE`. Research status unchanged: R2A = `DONE /
  ACCEPTED`; R2B = `DONE / ACCEPTED, NOT_SUPPORTED_FOR_ECONOMIC_RESEARCH`;
  R2C = `LOCKED / DO NOT RUN`; Phase 12B = `LOCKED / DO NOT RUN`; 2025
  MODEL PERFORMANCE = `UNCONSUMED`; 2026 EXTERNAL HOLDOUT = `UNTOUCHED`.
- **Date:** 2026-09-18

### D82 — A2B / A2 acceptance closeout: real-image Gemini Vision evidence accepted

- **Decision:** with A2B implemented (D80) and hardened (D81), external
  review accepts A2B — and therefore A2 as a whole — on the strength of a
  successful real-image live-provider run through the actual Gemini
  Interactions API, at HEAD `3a9d38ee314748af5bc5d873934e5809b037654d`. No
  executable production code or test was changed to reach this decision —
  acceptance is a docs/status closeout only, recording evidence that
  already exists.
- **Offline evidence reaffirmed at this HEAD:** focused chart-review suite
  262 passed; full local suite 1532 passed, 89 skipped; CI run
  [35360536791](https://github.com/Viqahh/VSignal/actions/runs/35360536791)
  green on both `engine` and `web` jobs, actual CI pytest count 1621
  passed, 33 warnings.
- **Live evidence — quota-blocked probes (recorded, not treated as
  provider-latency failures):** two earlier real-image diagnostics against
  the production-default `TIMEOUT_SECONDS=20.0`/`MAX_ATTEMPTS=1` and a
  runtime-only `timeout_seconds=30.0` both returned `STATUS=TIMEOUT`
  (elapsed 20015.3ms and 30005.6ms respectively). A subsequent text-only
  control call returned a `RateLimitError` at 1389.1ms, and Google AI
  Studio independently confirmed the project's Free Tier quota was
  exceeded (`RPM 9/5`, `RPD 21/20`; TPM within limit). **These two timeouts
  are therefore recorded as Free Tier request/rate-quota exhaustion during
  repeated development probing, not as evidence that the A2B vision
  adapter is defective or that the frozen 20-second production timeout is
  necessarily insufficient** — the quota context was discovered after the
  fact and must not be retroactively reinterpreted as a code defect.
- **Live evidence — successful real-image run (the acceptance evidence):**
  after the daily quota reset, exactly one new real-image diagnostic ran,
  using a runtime-only `timeout_seconds=60.0`/`max_attempts=1`/SDK
  retries=0 (no production constant changed), a real BTC chart screenshot,
  `user_selected_symbol_hint=BTCUSDT`, `user_selected_timeframe_hint=H1`:
  ```
  STATUS: AVAILABLE
  ELAPSED_MS: 15513.2
  LIVE_SMOKE = PASS
  PROVIDER: GEMINI
  MODEL: gemini-3.8-flash
  TOKEN_USAGE: 1774
  CLASSIFICATION: MISSING_CONTEXT
  WARNINGS: ['CHART_CONTEXT_INCOMPLETE']
  READABLE: True
  SYMBOL_PRESENT: False
  TIMEFRAME_PRESENT: True
  TIMESTAMP_PRESENT: False
  CURRENT_PRICE_PRESENT: False
  IMAGE_DIGEST_PREFIX: 1d1b1825b18e
  ```
  `AVAILABLE` + `LIVE_SMOKE = PASS` proves the real multimodal provider
  path completed end-to-end through the actual Interactions API, with
  `ChartReviewService` accepting the response safely and capturing real
  provider/model/token metadata. Observed latency (15.5132s) is below the
  frozen 20-second production `TIMEOUT_SECONDS` — this single successful
  sample is **not** treated as grounds to change `TIMEOUT_SECONDS`;
  provider latency/SLO characterization remains an A7 responsibility.
  `CLASSIFICATION=MISSING_CONTEXT` (not `MATCH`) is expected and is **not**
  an acceptance failure — the smoke uses a synthetic authoritative backend
  context against a real, arbitrary screenshot, exactly as documented for
  the smoke procedure since D80.
- **Extraction-quality observation (backlog, not a defect):**
  `readable=true` and a correctly extracted `visible_timeframe` prove
  Gemini could inspect the image; `visible_symbol`/`visible_timestamp`
  absent are both consistent with the frozen contract (the screenshot
  lacked a clear authoritative BTCUSDT label, so the model correctly
  declined to copy the non-binding hint; no safely-UTC-interpretable
  timestamp was visible, so `visible_timestamp` correctly stayed `null`
  rather than being guessed). The screenshot visually contained a
  current-price marker that Gemini did not extract as
  `visible_current_price` — **recorded as an A2B live extraction-quality
  observation for the backlog, not as an adapter failure, not as a
  reconciliation bug, not as justification to weaken any A2A validation,
  and not as justification to tune the Gemini prompt from a single
  sample.** Extraction-quality evaluation across multiple representative
  screenshots is deferred to later UAT / production-quality validation.
- **What this acceptance proves:** a real screenshot reaches Gemini;
  Gemini returns structured chart-reading output; the concrete adapter
  works against the real Interactions API; `ChartReviewService` accepts
  the response safely; real provider/model/token-usage metadata is
  captured; A2A's accepted validation and deterministic reconciliation
  execute against a real response; image-derived observations remain
  non-authoritative (`source=IMAGE_EXTRACTION`/`authoritative=false`) on a
  real response, not just in offline fakes; no live-provider integration
  blocker remains for continuing product work.
- **What this acceptance does NOT prove:** perfect OCR/extraction accuracy
  for every screenshot; that every screenshot will expose
  symbol/timeframe/timestamp/current price; that Gemini latency is always
  <=20 seconds; provider uptime/SLO; quota sufficiency for production
  traffic; public upload security; multi-user isolation; production
  concurrency capacity. These remain A3/A7/UAT responsibilities.
- **Quota note (provider/project evidence, not a code defect):** the
  Google AI Studio Free Tier used for this validation was insufficient for
  repeated development probing — `RPM 5` and `RPD 20` were both exceeded
  during the two quota-blocked probes above. **Production launch must not
  rely on this Free Tier quota.**
- **Scope:** docs/status only —
  `CURRENT_PHASE.md`/`docs/A2B_GEMINI_VISION_PROVIDER.md`/`docs/DECISIONS.md`
  (this entry)/`reviews/OPTION_A_A2B_REVIEW_CHECKLIST.md`. No executable
  production code changed, no test changed, no live Gemini request made
  during this closeout task itself.
- **Reason:** A2B's D80 implementation and D81 hardening pass left exactly
  one deferred acceptance requirement outstanding — real evidence that an
  actual image reaches Gemini and a structured chart reading returns
  safely. That evidence now exists, obtained after the Free Tier daily
  quota reset, and is unambiguous: `AVAILABLE`/`PASS` with real
  provider/model/token metadata, at a latency inside the frozen production
  timeout, with A2A's accepted guarantees intact end-to-end. Per the A1A
  -> A1B acceptance pattern (D75) and the A2A acceptance pattern (D79),
  acceptance is recorded honestly on what this evidence actually supports
  — the concrete Gemini adapter is live-integration-proven — not on
  claims about extraction accuracy, latency guarantees, or quota capacity
  that this evidence does not establish.
- **Status:** A0 = `DONE / ACCEPTED`. A1 = `DONE / ACCEPTED` (A1A + A1B).
  **A2 = `DONE / ACCEPTED`. A2A = `DONE / ACCEPTED`. A2B = `DONE /
  ACCEPTED`.** **A3 (Decision-Support API Orchestration) = `UNLOCKED /
  NEXT`.** A4–A7 remain `LOCKED / FUTURE`. Research status unchanged: R2A
  = `DONE / ACCEPTED`; R2B = `DONE / ACCEPTED,
  NOT_SUPPORTED_FOR_ECONOMIC_RESEARCH`; R2C = `LOCKED / DO NOT RUN`; Phase
  12B = `LOCKED / DO NOT RUN`; 2025 MODEL PERFORMANCE = `UNCONSUMED`; 2026
  EXTERNAL HOLDOUT = `UNTOUCHED`.
- **Date:** 2026-09-19

### D83 — A3A: Decision-Support Analysis Orchestration Core (implementation only, not accepted)

- **Decision:** with A2 fully accepted (D82) and A3 now unlocked, split
  A3 into **A3A** (provider-neutral/internal decision-support analysis
  orchestration core) and **A3B** (public FastAPI boundary + AI/
  chart-review HTTP orchestration), and implement A3A only. A3A composes
  the already-accepted, unmodified production engines — `app.features.
  calculate_features()` -> `app.signals.evaluate_signal()` -> optional
  `app.risk.evaluate_risk()` — into one deterministic
  `DecisionSupportAnalysis` (`decision-support-analysis-v0.1`), and
  retains the exact candle/features/signal/risk objects needed to build
  A1's `AnalysisContext` and A2's `ChartReviewContext` via their own
  accepted canonical builders. No public FastAPI endpoint; `app/main.py`
  unchanged; no live Binance/Gemini request; no accepted A1/A2
  implementation file modified.
- **Package:** `services/engine/app/analysis/` (`__init__.py`/
  `errors.py`/`models.py`/`service.py`) — a new, self-contained package;
  no A3A orchestration logic inside `app/api/`/`app/features/`/
  `app/signals/`/`app/risk/`/`app/explanations/`/`app/chart_review/`.
- **Trust boundary:** A3A has no HTTP parser and defines no Pydantic
  request DTO that would let a client submit price/candles/features/
  indicator values/technical score/signal strength/risk levels/
  market-data timestamps/provider metadata/version fields and have them
  become authoritative. The only trusted inputs are a non-empty ordered
  sequence of already-trusted, normalized, closed `Candle` objects and an
  optional trusted `ReferenceQuote` — `symbol`/`timeframe`/the latest
  closed candle/`market_data_as_of` are all derived from the candles
  themselves, never supplied as separately-trusted parameters that could
  disagree with them. The frozen future pattern is `public symbol/
  timeframe -> server loads authoritative candles -> A3A builds analysis`
  — never `client resubmits previously-returned analysis JSON -> server
  trusts it`.
- **`ReferenceQuote`:** a small frozen dataclass (`symbol`/`price:
  Decimal`/`source`/`as_of: datetime`), validated at construction —
  price must be a finite `Decimal` strictly `> 0`; `symbol` must be
  exactly one of the canonical `SUPPORTED_SYMBOLS` (never
  case-normalized); `as_of` must be a timezone-aware, exact UTC
  (`+00:00`) datetime — raising the stable `InvalidReferenceQuoteError`
  on any violation. No "authoritative" flag exists on the model; no
  Binance live-quote adapter and no freshness/staleness threshold are
  implemented here (deferred to A3B / a concrete quote-source review).
- **Risk scenario:** A3A's own product-level `RiskScenarioStatus` is
  frozen to exactly `AVAILABLE`/`UNAVAILABLE_NO_REFERENCE_ENTRY` —
  deliberately coarser than `RiskDecision.direction`. Absent a
  `ReferenceQuote`, `evaluate_risk()` is never called and `candle.close`/
  a next-bar open/an image-extracted/user-entered price is never silently
  substituted as the reference entry (status stays
  `UNAVAILABLE_NO_REFERENCE_ENTRY`). Given a valid quote, `evaluate_risk()`
  is called with exactly `quote.price` regardless of whether
  `signal.direction` is already `NO_TRADE`, and status is `AVAILABLE`
  even when risk-v0.1's own filters (or a non-directional signal) reduce
  `decision.direction` to `NO_TRADE` — the risk evaluation itself still
  ran, and `decision.risk_reasons` carries why. `reference_entry` (the
  quote price actually considered) is recorded independently of
  `decision.entry` (the *accepted* plan's entry, `None` on any
  `NO_TRADE`).
- **A1/A2 context integration:** `AnalysisBuildResult.
  build_analysis_context()`/`build_chart_review_context()` call A1's/A2's
  own accepted `build_analysis_context()`/`build_chart_review_context()`
  — never a hand-constructed lookalike dictionary — from the exact
  candle/features/signal identity A3A itself produced.
  `build_analysis_context()` mirrors A1's own invariant that `risk=None`
  whenever the Technical Bias is `NO_TRADE` (A1's builder raises
  `ContextAlignmentError` otherwise, since risk-v0.1's fast path carries
  no meaningful trade-level data for a non-directional signal) rather
  than forwarding a `RiskDecision` A1 would reject.
  `build_chart_review_context()` defaults its `recent_candles` window to
  A3A's own trusted input candles. No image ever enters A3A.
- **Naming/versioning:** `TechnicalAnalysis.technical_bias`/
  `quality_notes` rename, but never recompute,
  `SignalDecision.direction`/`quality_reasons`; `signal_strength` (the
  frozen Phase 4 `trend-baseline-v0.1` scoring magnitude) is never
  labeled `confidence`/`win_probability`/`profit_probability`, and
  `SignalDecision.confidence` (always `None`) is never surfaced.
  `DECISION_SUPPORT_ANALYSIS_VERSION = "decision-support-analysis-v0.1"`
  is A3A's own contract version; `FEATURE_VERSION`/`STRATEGY_VERSION`/
  `RISK_VERSION` and every A1/A2 contract version are imported from their
  owning packages, never duplicated as literals — `DecisionSupportAnalysis.
  versions` makes every one of them explicit.
- **Error contract:** five stable, sanitized codes —
  `EMPTY_MARKET_DATA`/`INVALID_MARKET_DATA`/
  `INSUFFICIENT_FEATURE_HISTORY`/`MISALIGNED_ANALYSIS_INPUT`/
  `INVALID_REFERENCE_QUOTE` — never a stack trace, a bare `repr()`, a raw
  third-party error body, or a secret. No HTTP status is assigned inside
  `app/analysis/errors.py`; that mapping is deferred to A3B.
- **No AI failure coupling:** A3A never calls Gemini — deterministic
  analysis has zero runtime dependency on `GEMINI_API_KEY`,
  `ExplanationProvider`, or `GeminiChartVisionProvider` availability. A
  structural test guard proves no `google`/`fastapi`/`starlette`/
  `httpx`/`requests`/`aiohttp`/persistence/`research` import exists
  anywhere in `app/analysis/`. The deterministic snapshot is fully built
  and returned before any A1/A2 provider could ever be invoked — a
  structural guarantee, not merely a convention.
- **Tests:** `services/engine/tests/analysis/` — 45 tests, fully offline,
  exercising the **real** `calculate_features`/`evaluate_signal`/
  `evaluate_risk` engines end-to-end over synthetic candle sequences
  (never a hand-built `FeatureRow`/`SignalDecision` fixture) — mirroring
  `tests/features/`/`tests/risk/`'s own "prove real composition"
  discipline. Covers every item in `reviews/OPTION_A_A3A_REVIEW_
  CHECKLIST.md`: empty/mixed-symbol/mixed-timeframe/non-closed/
  non-canonical/gapped candle sequences all rejected through the existing
  engine contracts; deterministic latest-candle selection;
  `calculate_features`/`evaluate_signal` proven actually reused
  (byte-for-byte equal to a direct call); an unready latest `FeatureRow`
  producing `InsufficientFeatureHistoryError`; `technical_bias`/
  `technical_score`/`signal_strength`/`quality_notes` proven to mirror
  `SignalDecision` exactly, with no `confidence`/`probability`-named
  field anywhere on `TechnicalAnalysis`; the no-quote/valid-quote/
  mismatched-quote/invalid-quote/risk-filtered-`NO_TRADE`/
  signal-level-`NO_TRADE` risk-scenario behaviors above; both server-owned
  contexts proven built from the exact same candle/features/signal object
  identity; a structural guard against any client-shaped request-DTO-
  looking class; canonical version-constant equality; and the full
  boundary guard above. Full engine suite: see report for exact counts.
  Ruff clean. **No live Binance/Gemini request was made during this
  implementation task.**
- **Scope:** `services/engine/app/analysis/` (new),
  `services/engine/tests/analysis/` (new), plus
  `docs/A3_DECISION_SUPPORT_API.md` (new),
  `reviews/OPTION_A_A3A_REVIEW_CHECKLIST.md` (new),
  `prompts/OPTION_A_A3A_DECISION_SUPPORT_ORCHESTRATION_PROMPT.md` (new),
  and updates to `CURRENT_PHASE.md`, `docs/ROADMAP.md`,
  `docs/PRODUCT_ARCHITECTURE.md`, `docs/DECISIONS.md` (this entry),
  `docs/TESTING_STRATEGY.md`, `README.md`. No change to any accepted
  A1/A2 implementation file, to `app/market_data/`, `app/features/`,
  `app/signals/`, `app/risk/`, `app/persistence/`, `app/backtest/`,
  `services/engine/research/`, `app/api/`, `app/main.py`,
  `app/config.py`, or `apps/web/` — verified via empty `git diff` against
  the starting HEAD, `ee45d1ab0692c2fa3671480b3095f24eb921e885`, on each
  of those paths. No historical guard baseline SHA moved. No public
  endpoint added; no frontend; no auth; no persistence migration or
  history; no 2025/2026 access.
- **Reason:** A2's full acceptance (D82) unblocked A3, exactly as A1's
  acceptance unblocked A2 and A0's acceptance unblocked A1. Splitting A3
  into an isolated, fully offline-testable internal orchestration core
  (A3A) and a separate public HTTP boundary (A3B) mirrors the A1A/A1B and
  A2A/A2B pattern that worked well previously — the trust-boundary and
  composition decisions can be reviewed on their own merits before any
  public endpoint, request-DTO shape, or concrete data-source adapter is
  designed.
- **Status:** A0 = `DONE / ACCEPTED`. A1 = `DONE / ACCEPTED` (A1A + A1B).
  A2 = `DONE / ACCEPTED` (A2A + A2B). **A3 = `ACTIVE`. A3A =
  `REVIEW_PENDING` (implementation + offline tests complete, no live
  Binance/Gemini request made, awaiting external code review — not
  marked `DONE` before it). A3B = `LOCKED / NEXT`.** A4–A7 remain
  `LOCKED / FUTURE`. Research status unchanged: R2A = `DONE / ACCEPTED`;
  R2B = `DONE / ACCEPTED, NOT_SUPPORTED_FOR_ECONOMIC_RESEARCH`; R2C =
  `LOCKED / DO NOT RUN`; Phase 12B = `LOCKED / DO NOT RUN`; 2025 MODEL
  PERFORMANCE = `UNCONSUMED`; 2026 EXTERNAL HOLDOUT = `UNTOUCHED`.
- **Date:** 2026-09-19

### D84 — A3A external-review hardening: mechanical UTC enforcement, non-overridable recent-candle window, A1-integration compatibility guard, persistence-guard fix

- **Decision:** with A3A implemented but `REVIEW_PENDING` (D83), apply one
  narrow hardening pass addressing four external-review findings, without
  starting A3B, without adding any HTTP route, and without making a live
  Binance/Gemini request.
- **Findings addressed:**
  1. **Mechanical UTC enforcement (P1).** `build_analysis_snapshot()`
     previously produced a `DecisionSupportAnalysis` from candles whose
     timestamps could be naive or carry a non-zero UTC offset, because
     neither `Candle` nor `calculate_features()`'s sequence validation
     enforces canonical UTC, and A3A added no such check of its own — yet
     A1's/A2's own accepted context builders both require exact UTC
     (`utcoffset() == timedelta(0)`). A snapshot could therefore build
     successfully and only later fail when `build_analysis_context()`/
     `build_chart_review_context()` was called, violating A3A's purpose
     as the trusted orchestration boundary. Fixed by adding
     `_require_utc()` to `service.py`, checking every trusted candle's
     `open_time`/`close_time`/`fetched_at` — using the identical semantic
     rule A1's/A2's own `_require_utc()` helpers already use — before any
     snapshot is composed. A naive timestamp or a non-zero offset fails
     immediately with the stable `INVALID_MARKET_DATA`, never
     mutated/normalized. `app.market_data` was not modified.
  2. **Trusted recent-candle window was caller-overridable.**
     `AnalysisBuildResult.build_chart_review_context(recent_candles=...)`
     previously accepted an arbitrary explicit `Candle` tuple, which
     violated the A3A contract that A2's reconciliation window must be
     derived from the same trusted candle input used to build the
     snapshot. The `recent_candles` parameter is removed entirely; the
     method now always derives its window from `self.recent_candles`
     (the exact input `build_analysis_snapshot()` was given), with an
     optional `max_recent_bars: int | None` sizing option that can only
     take a suffix of that same trusted window — it can never accept a
     caller-supplied `Candle` object.
  3. **A1-integration mismatch between A3A risk state and A1 (P1) — no
     A1 change.** A1's `build_analysis_context()` (v0.1) interprets a
     supplied `RiskDecision` whose `entry is None` as "no reference entry
     was ever supplied" (`RiskContextStatus.UNAVAILABLE_NO_REFERENCE_
     ENTRY`) — semantically false in the specific case where the
     Technical Bias is directional, A3A's own `risk_scenario.status` is
     `AVAILABLE` (a trusted `ReferenceQuote` existed and `evaluate_risk()`
     actually ran), yet `risk_decision.entry` happens to be `None`. Added
     a narrow compatibility guard entirely inside
     `AnalysisBuildResult.build_analysis_context()`: it now detects
     exactly `signal.direction != NO_TRADE AND risk_scenario.status ==
     AVAILABLE AND risk_decision is not None AND risk_decision.entry is
     None`, and raises the new stable
     `ExplanationContextUnrepresentableRiskStateError`
     (`EXPLANATION_CONTEXT_UNREPRESENTABLE_RISK_STATE`) instead of
     silently building the misleading A1 context. This never invalidates
     the deterministic snapshot itself (`market_overview`/
     `technical_analysis`/`risk_scenario` are unaffected) — only building
     A1's own context for a subsequent AI Explanation call is refused. A
     future A3B must catch this and degrade *only* AI Explanation to
     unavailable for that analysis. **`app.explanations` was not
     modified.**
  4. **Structural persistence guard was ineffective.** The original
     boundary test reduced every import to its first dotted component
     ("root"), so `from app.persistence import X` reduced to `"app"` —
     the check `"persistence" not in roots` could never fail regardless
     of what `app/analysis/` actually imported. Fixed by inspecting full
     dotted module paths (`_imported_modules()`/
     `_imports_app_persistence()`) instead of a collapsed root, correctly
     detecting `import app.persistence`, `from app.persistence import
     X`, and `from app.persistence.foo import Y`. A dedicated test of the
     inspection helper itself — including a direct demonstration that the
     *old* root-based check would have missed a nested `app.persistence`
     import — guards against this regressing silently again. The
     unrelated bare-root checks (`sqlalchemy`/`alembic`/`asyncpg`/
     `psycopg`/`psycopg2`/`research`/etc.) were already correct.
- **Reachability note on Finding 3, reported honestly:** empirical
  verification against the current, accepted `risk-v0.1` implementation
  shows the exact "directional Technical Bias + valid quote +
  `risk_decision.entry is None`" combination this guard defends against
  is **not reachable** through the real `build_analysis_snapshot()`
  pipeline today — `evaluate_risk()` sets `entry=entry_price` for *every*
  originally-directional candidate regardless of whether the resulting
  plan is accepted, `ATR_TOO_SMALL`, or `STOP_TOO_WIDE` (all three
  branches pass `entry=entry_price` explicitly in
  `app/risk/engine.py`'s `_no_trade()` calls); `entry` is `None` only
  when `signal.direction` was already `NO_TRADE` *before* risk
  evaluation, and that case is already routed to A1's own
  `NOT_APPLICABLE` path by the pre-existing `Direction.NO_TRADE` check,
  never through this new guard. The guard is nonetheless implemented
  exactly as externally specified, as defense-in-depth for the A1
  integration boundary against any future `risk-v0.1` revision or a
  hand-constructed `AnalysisBuildResult` that could produce this
  combination, and is tested by synthetically modifying a real,
  successful `AnalysisBuildResult` (`dataclasses.replace()` +
  `RiskDecision.model_copy(update={"entry": None})`), since the real
  pipeline cannot construct this input today.
- **Verification:** `tests/analysis/test_candle_timezone.py` (new, 12
  tests) proves every naive/`+07:00`/`+08:00` `open_time`/`close_time`/
  `fetched_at` rejected with `INVALID_MARKET_DATA`, exact `+00:00`
  accepted, and a successful snapshot mechanically guaranteeing both
  context builders will not later fail on timezone validity.
  `tests/analysis/test_context_integrity.py` gained a signature-based
  proof that `build_chart_review_context()` has no `recent_candles`
  parameter and that its window is always a suffix of the trusted input,
  plus a negative-`max_recent_bars` rejection test; the old override test
  was deleted. `tests/analysis/test_explanation_context_compatibility.py`
  (new, 5 tests) covers all four specified integration cases. `tests/
  analysis/test_boundaries.py` gained a full-module-path persistence
  check and a direct test of its own inspection helper. Focused suite:
  65 tests (45 pre-hardening, +20). Full engine suite and CI both green
  (see report for exact counts). Ruff clean. **No live Binance/Gemini
  request was made during this hardening pass.**
- **Scope:** `services/engine/app/analysis/errors.py`/`__init__.py`/
  `service.py` (modified), `services/engine/tests/analysis/
  test_boundaries.py`/`test_context_integrity.py`/`conftest.py`
  (modified), `services/engine/tests/analysis/test_candle_timezone.py`/
  `test_explanation_context_compatibility.py` (new), plus
  `docs/A3_DECISION_SUPPORT_API.md`, `docs/DECISIONS.md` (this entry),
  `reviews/OPTION_A_A3A_REVIEW_CHECKLIST.md`. No change to any accepted
  A1/A2 implementation file (including `app/explanations/`, confirmed via
  empty `git diff`), to `app/market_data/`, `app/features/`,
  `app/signals/`, `app/risk/`, `app/persistence/`, `app/backtest/`,
  `services/engine/research/`, `app/api/`, `app/main.py`,
  `app/config.py`, or `apps/web/` — verified via empty `git diff` against
  the starting HEAD, `c47a1e001a5fab238b7e71ed89b3f0dd534e73ff`, on each
  of those paths. No historical guard baseline SHA moved. No public
  endpoint added; A3B not started; no frontend; no persistence migration
  or history; no 2025/2026 access.
- **Reason:** external review flagged a real integration gap (A3A could
  build a snapshot from timestamps its own A1/A2 context builders would
  later reject), a trust-boundary leak (an arbitrary `Candle` override
  reaching A2's reconciliation window), a genuine — if not currently
  reachable — semantic mismatch between A3A's and A1's risk-availability
  vocabularies, and a structural test that could never have caught the
  violation it was written to catch. All four are narrow, mechanically
  verifiable fixes that harden A3A's own trust boundary without
  expanding its scope, starting A3B, or touching any accepted A1/A2 file
  — consistent with the A2A D77/D78 and A2B D81 hardening-round pattern
  (external review -> narrow fix -> re-verify -> still not accepted)
  applied one level up.
- **Status:** A0 = `DONE / ACCEPTED`. A1 = `DONE / ACCEPTED` (A1A + A1B).
  A2 = `DONE / ACCEPTED` (A2A + A2B). **A3 = `ACTIVE`. A3A =
  `REVIEW_PENDING`** (hardened, still awaiting external code review — not
  marked `DONE` before it). **A3B = `LOCKED / NEXT`.** A4–A7 remain
  `LOCKED / FUTURE`. Research status unchanged: R2A = `DONE / ACCEPTED`;
  R2B = `DONE / ACCEPTED, NOT_SUPPORTED_FOR_ECONOMIC_RESEARCH`; R2C =
  `LOCKED / DO NOT RUN`; Phase 12B = `LOCKED / DO NOT RUN`; 2025 MODEL
  PERFORMANCE = `UNCONSUMED`; 2026 EXTERNAL HOLDOUT = `UNTOUCHED`.
- **Date:** 2026-09-19

### D85 — A3A acceptance closeout: Decision-Support Analysis Orchestration Core accepted; A3B unlocked

- **Decision:** external review accepts A3A — `services/engine/app/
  analysis/`, contract version `decision-support-analysis-v0.1` — after
  the D83 implementation commit
  (`c47a1e001a5fab238b7e71ed89b3f0dd534e73ff`) and the D84 external-review
  hardening commit (`8f1e2f0e08c708cdab698ef1f48c0d97bdaf4a7b`). This is a
  docs/status closeout only — no executable production code or test was
  changed to reach this decision.
- **Accepted contract:** A3A composes the accepted engines
  (`calculate_features()` -> `evaluate_signal()` -> optional
  `evaluate_risk()` using only a trusted `ReferenceQuote`) into one
  deterministic `DecisionSupportAnalysis`. A3A performs no network
  access, exposes no HTTP, trusts no client-authored authoritative fact,
  calls no Gemini/AI provider, accesses no persistence, imports no
  research, and modifies no A1/A2/frozen engine.
- **Accepted trust boundary:** A3A receives trusted internal `Candle`
  objects only; no client-shaped authoritative request DTO exists;
  symbol/timeframe/the latest candle are derived from the trusted candle
  sequence itself; `ReferenceQuote` is trusted/server-owned; no quote
  means `UNAVAILABLE_NO_REFERENCE_ENTRY` with `candle.close` never
  silently substituted as the reference entry; the valid quote price is
  the only entry ever passed to `evaluate_risk()`; `analysis_price` and
  `reference_entry` remain separate fields; quote provenance
  (`entry_source`/`entry_as_of`) is retained verbatim.
- **Accepted A1/A2 context integration:** A1's `AnalysisContext` and A2's
  `ChartReviewContext` are both built through their own canonical
  accepted builders, from the exact same authoritative
  candle/features/signal objects A3A itself used. A2's recent-candle
  window can never be replaced with caller-supplied `Candle` objects
  (D84, Finding 2); `max_recent_bars` can only shrink the snapshot's own
  trusted window.
- **Accepted D84 external-review hardening**, all four findings:
  1. **Mechanical UTC enforcement.** Every trusted candle's
     `open_time`/`close_time`/`fetched_at` is required to satisfy
     `utcoffset() == timedelta(0)` before a snapshot builds; a
     naive/non-zero-offset timestamp fails with `INVALID_MARKET_DATA`.
     This closes the prior gap where A3A could build a snapshot that
     A1's/A2's own context builders would later reject on timestamp
     validity.
  2. **Non-overridable recent-candle window.** The raw `recent_candles`
     override was removed from `AnalysisBuildResult.
     build_chart_review_context()`; only `max_recent_bars: int | None`
     may control window size, and the resulting window is always derived
     from the snapshot's own trusted `recent_candles`.
  3. **`EXPLANATION_CONTEXT_UNREPRESENTABLE_RISK_STATE` compatibility
     guard, accepted with its reachability caveat recorded accurately.**
     A3A refuses to construct a misleading A1 context when the Technical
     Bias is directional, A3A's own risk status is `AVAILABLE`,
     `evaluate_risk()` ran, and `RiskDecision.entry` is `None` — the
     deterministic `DecisionSupportAnalysis` itself remains valid
     regardless; a future A3B must degrade AI Explanation only, for this
     compatibility condition specifically. **Recorded accurately, not as
     a currently observed production state:** under the current,
     accepted `risk-v0.1` implementation this guard is defense-in-depth
     only — for an originally directional candidate, both
     `ATR_TOO_SMALL` and `STOP_TOO_WIDE` preserve `entry=entry_price`;
     `entry=None` occurs only on the upstream `NO_TRADE` path, which A1
     already maps to `NOT_APPLICABLE` before this guard is ever reached.
  4. **Structural `app.persistence` guard fixed.** The guard now checks
     complete dotted module paths and carries a self-test proving it
     catches `import app.persistence`, `from app.persistence import
     ...`, and `from app.persistence.foo import ...` — the collapsed-root
     check it replaced could never have caught any of these.
- **Test/CI evidence:** A3A initial focused tests 45 passed; after D84
  hardening, 65 passed; full local suite after hardening 1597 passed, 89
  skipped; ruff clean. CI run
  [35432695955](https://github.com/Viqahh/VSignal/actions/runs/35432695955)
  at exact head SHA `8f1e2f0e08c708cdab698ef1f48c0d97bdaf4a7b` — `engine`
  and `web` jobs both `success`; actual CI pytest count 1686 passed, 33
  warnings. No live Binance/Gemini request occurred in either the A3A
  implementation or its hardening pass.
- **What this acceptance proves:** the server has one deterministic
  decision-support analysis composition; existing feature/signal/risk
  engines are reused rather than duplicated; Technical Bias remains
  deterministic, not predictive confidence; the risk scenario never
  silently invents a reference entry; server-owned A1/A2 contexts can be
  built from trusted analysis state; exact UTC requirements are enforced
  before snapshot creation; deterministic analysis has no Gemini
  dependency; no client can directly author authoritative analysis facts
  through A3A; no public route or persistence dependency exists in this
  slice.
- **What this acceptance does NOT prove:** public HTTP security; public
  upload security; auth/session behavior; rate limiting; live quote
  freshness policy; HTTP error mapping; Gemini graceful-degradation
  behavior at the public API boundary; production deployment; HTTPS;
  multi-user isolation; concurrency/load readiness. Those remain
  A3B/A4-A7 responsibilities.
- **Scope:** docs/status only —
  `CURRENT_PHASE.md`/`docs/A3_DECISION_SUPPORT_API.md`/`docs/ROADMAP.md`/
  `docs/DECISIONS.md` (this entry)/
  `reviews/OPTION_A_A3A_REVIEW_CHECKLIST.md`/`README.md`. No executable
  production code changed, no test changed, no live Binance/Gemini
  request made during this closeout task itself. No frontend,
  persistence schema, auth, or research change.
- **Reason:** A3A's D83 implementation and D84 hardening pass left
  exactly the deferred acceptance requirement outstanding — external
  confirmation that the trust boundary, the A1/A2 context integration,
  and the four external-review findings all hold as specified. That
  review is now complete and the evidence is unambiguous. Per the A1A ->
  A1B (D75), A2A (D79), and A2B (D82) acceptance patterns, acceptance is
  recorded honestly on what this evidence actually supports — a
  provider-neutral, network-free, trust-boundary-correct orchestration
  core — not on claims about public HTTP security, auth, or load
  readiness that this evidence does not establish and that belong to
  A3B/A4-A7.
- **Status:** A0 = `DONE / ACCEPTED`. A1 = `DONE / ACCEPTED` (A1A + A1B).
  A2 = `DONE / ACCEPTED` (A2A + A2B). **A3 = `ACTIVE`. A3A = `DONE /
  ACCEPTED`. A3B = `UNLOCKED / NEXT`.** A4 = `LOCKED / FUTURE`. A5 =
  `LOCKED / FUTURE`. A6 = `LOCKED / FUTURE`. A7 = `LOCKED / FUTURE`.
  Research status unchanged: R2A = `DONE / ACCEPTED`; R2B = `DONE /
  ACCEPTED, NOT_SUPPORTED_FOR_ECONOMIC_RESEARCH`; R2C = `LOCKED / DO NOT
  RUN`; Phase 12B = `LOCKED / DO NOT RUN`; 2025 MODEL PERFORMANCE =
  `UNCONSUMED`; 2026 EXTERNAL HOLDOUT = `UNTOUCHED`.
- **Date:** 2026-09-19

### D86 — A3B1: Deterministic Decision-Support Analysis HTTP Boundary (implementation only, not accepted)

- **Decision:** with A3A fully accepted (D85) and A3 now including an
  active A3B, split A3B into **A3B1** (deterministic analysis HTTP
  boundary), **A3B2** (concrete authoritative `ReferenceQuote`
  integration), and **A3B3** (AI Explanation + Chart Review HTTP
  orchestration), and implement A3B1 only. A3B1 exposes the accepted A3A
  `DecisionSupportAnalysis` through `GET /api/v1/analysis/{symbol}
  ?timeframe=...` — the first public FastAPI endpoint built on top of A3.
  No live `ReferenceQuote` source, no AI call, no persistence write, no
  auth layer, and no client-trusted authoritative input.
- **Endpoint:** `services/engine/app/api/analysis.py` (thin FastAPI
  route) + `services/engine/app/api/analysis_service.py`
  (`AnalysisHttpService`, no FastAPI import), registered in
  `services/engine/app/main.py` alongside the existing market-data
  router (`app.include_router(analysis_router)`; app version bumped
  `0.2.0` -> `0.3.0`). Only `symbol` (path) and `timeframe` (query) are
  accepted — no candle/current-price/indicator/technical-score/
  signal-strength/Technical-Bias/risk-entry/stop/target/provider/
  timestamp/feature-strategy-risk-version can be submitted by a client
  and trusted; there is deliberately no separate `style` parameter (the
  accepted engines' own timeframe -> style mapping remains
  authoritative). `response_model=DecisionSupportAnalysis` — the actual
  accepted A3A model is returned directly, never a hand-constructed
  lookalike response dictionary; `signal_strength` is never renamed to
  `confidence`/`probability`/`win_rate`/`win_probability`, and no new
  predictive-confidence field is added anywhere in the response.
- **Server-owned market-data acquisition:** `AnalysisHttpService` never
  touches Binance or `app.features`/`app.signals`/`app.risk` directly. It
  reuses the existing, accepted `app.market_data.service.
  MarketDataService` via the existing `app.api.market_data.get_service`
  dependency (imported directly, not reimplemented — no second
  `BinanceSpotProvider`/`httpx.Client` is constructed per layer), and
  computes its acquisition window from one injectable clock dependency
  (`get_clock`; production default `datetime.now(tz=UTC)` via
  `default_clock()`, tests inject a fixed UTC datetime). The window is
  `[reference_time - (ANALYSIS_HISTORY_BARS + margin) * interval_seconds,
  reference_time)`, with `interval_seconds` read from the canonical,
  reused `app.market_data.symbols.TIMEFRAME_SECONDS` (never a duplicated
  literal). `ANALYSIS_HISTORY_BARS = 140` is a frozen A3B1 *operational*
  constant, intentionally above `features-v0.1`'s EMA100-bound warm-up
  requirement — not a feature-engine contract value. The same
  `reference_time` also becomes `MarketDataService`'s own
  `reference_time` parameter, so closed-candle filtering is driven by
  the identical clock value used to compute the request range.
  `MarketDataService` remains solely responsible for normalization,
  canonical symbol/timeframe handling, parsing, gap validation, and
  closed-candle filtering — A3B1 never constructs or mutates a `Candle`
  itself, and only candles `MarketDataService` itself returns (already
  filtered to closed) ever reach `build_analysis_snapshot()`.
- **A3A reuse:** `app.analysis.build_analysis_snapshot()` is the only
  entry point into A3A; `reference_quote=None` is passed on every A3B1
  request, since no concrete authoritative live quote source exists yet.
  Per the accepted A3A contract, this always yields
  `risk_scenario.status = UNAVAILABLE_NO_REFERENCE_ENTRY`,
  `reference_entry = null`, `entry_source = null`, `entry_as_of = null`,
  `decision = null`, while `analysis_price` still holds the latest closed
  candle's `.close` — `candle.close` is never promoted into
  `reference_entry`, and no in-progress/next candle, AI provider, or
  user-submitted price is ever substituted. `app/analysis/` (and every
  other accepted A1/A2/engine package) is byte-for-byte unchanged.
- **Error contract:** public error responses keep the existing stable
  shape, `{"detail": {"code": ..., "message": ...}}` — never a stack
  trace, `repr(exception)`, raw Binance body, raw `httpx` error,
  secret/env value, or filesystem path.
  `app.market_data.errors.MarketDataError` subclasses map via their own
  existing `exc.http_status`/`exc.code` (reused verbatim, not
  reimplemented). A3A's `AnalysisError` codes are mapped explicitly:
  `EMPTY_MARKET_DATA`/`INSUFFICIENT_FEATURE_HISTORY` -> `503`,
  `INVALID_MARKET_DATA` -> `502`, `MISALIGNED_ANALYSIS_INPUT` -> `500`,
  and `INVALID_REFERENCE_QUOTE`/
  `EXPLANATION_CONTEXT_UNREPRESENTABLE_RISK_STATE` -> `500` (mapped
  safely though not reachable in this slice — A3B1 never builds a
  `ReferenceQuote` and never calls
  `AnalysisBuildResult.build_analysis_context()`). Any other unexpected
  exception returns a generic sanitized `500`
  (`{"code": "INTERNAL_ERROR", ...}`) — never the exception's own
  message, type name, or a traceback. A Binance acquisition failure
  returns the sanitized `MarketDataError`-derived HTTP failure — never a
  fabricated stale/synthetic analysis, a Gemini fallback, or a
  second-exchange fallback.
- **No AI, no persistence, no auth:** no runtime reference to
  `ExplanationService`/`GeminiExplanationProvider`/`ChartReviewService`/
  `GeminiChartVisionProvider` anywhere in the two new modules; no
  `GEMINI_API_KEY` dependency; no chart image accepted; no AI status
  field anywhere in the response; no analysis-history write, DB
  migration, user/session/JWT/API-key/tenant-ID concept introduced.
- **Resource lifecycle:** the existing `get_service` generator
  dependency (`BinanceSpotProvider` construction +
  `finally: provider.close()`) is imported and reused directly as the
  analysis route's own market-data dependency — proven via a structural
  test that `app.api.analysis.get_market_data_service is
  app.api.market_data.get_service` — rather than duplicated.
- **Verification:** `services/engine/tests/api/test_analysis.py` (new,
  36 tests), fully offline — every test overrides the `MarketDataService`
  dependency (a `StubMarketDataService` recording exact `get_candles()`
  kwargs, or a real `MarketDataService` wired to a fake
  `WavyKlineProvider` returning real-shaped kline rows) and the
  injectable clock dependency; none makes a real network call. Covers
  the full response shape across supported symbol/timeframe
  combinations; an unsupported symbol/timeframe each rejected with the
  correct sanitized code; extra client-supplied query params proven
  ignored; `MarketDataService` proven to be the only thing called from
  request data; the fixed injected clock proven to determine the exact
  acquisition window; a currently-forming extra candle proven filtered
  out before reaching A3A; response `symbol`/`timeframe` proven to
  originate from the server-owned candles' own canonical fields;
  `build_analysis_snapshot()` proven actually used (byte-for-byte equal
  to a direct call); versions/latest-candle/technical-bias all proven;
  `signal_strength` proven present under its own name only; the
  `reference_quote=None` risk behavior proven; every error-mapping case
  exercised, including a secret-bearing unexpected exception proven
  never to leak into the generic 500; the existing market-data route and
  `/health` proven unaffected; structural guards proving no
  `google`/`research`/`app.persistence`/`app.explanations`/
  `app.chart_review` import and no AI-service-class reference anywhere in
  the two new modules. Ruff clean. **A necessary, disclosed side effect:**
  modifying `services/engine/app/main.py`/adding
  `services/engine/app/api/analysis.py`/`analysis_service.py` — required
  by this task to register the new endpoint — trips six pre-existing
  historical "production code unchanged since my baseline" guards
  (`tests/baseline_diagnosis/test_no_production_change.py`,
  `tests/ml_dataset/test_no_production_change.py`,
  `tests/ml_economic_target/test_verify.py`,
  `tests/ml_model/test_verify.py`, `tests/r2_dataset/test_leakage.py` +
  `test_build_integration.py`, `tests/r2_model/test_verify.py` — 11 test
  functions total), because `services/engine/app/api` and
  `services/engine/app/main.py` are both listed in every one of those
  six guards' own `_FROZEN_LEGACY_PRODUCTION_PATHS` (defined inside
  `services/engine/research/*/leakage.py`/`verify.py`, each diffed
  against its own historical pre-Option-A baseline SHA). This is the
  guard mechanism working exactly as designed — it correctly detects
  that production code changed since those baselines — not a bug in
  A3B1 and not a leakage risk to the frozen research evidence itself
  (every accepted research *result*/dataset/model artifact is untouched;
  only the "has production drifted" check trips). Per this task's own
  scope rules, `services/engine/research/` was **not modified** to
  adapt these guards' path lists (unlike D69's prior, narrower
  adaptation for a new sibling package) — that would itself touch
  accepted, externally-reviewed leakage-check code and requires a
  separate, explicitly authorized decision, mirroring D69's own
  precedent. Full engine suite: **1622 passed, 11 failed (all six
  historical guards above, root-caused as described), 89 skipped.**
  `tests/api` and `tests/analysis` (this task's own focus) are both
  fully green. **No live Binance/Gemini request was made during this
  implementation task's committed test/production code** (one manual,
  unmocked, ad-hoc sanity check during development did reach live
  Binance before the
  offline test suite was written — flagged transparently here and in the
  task report; no committed test or production code path makes a live
  call, and no other live call occurred).
- **Scope:** `services/engine/app/api/analysis.py`/
  `analysis_service.py` (new), `services/engine/app/main.py` (modified
  — router registration + version bump only),
  `services/engine/tests/api/` (new: `__init__.py`/`conftest.py`/
  `test_analysis.py`), plus `docs/A3_DECISION_SUPPORT_API.md`,
  `reviews/OPTION_A_A3B1_REVIEW_CHECKLIST.md` (new),
  `prompts/OPTION_A_A3B1_ANALYSIS_HTTP_BOUNDARY_PROMPT.md` (new), and
  updates to `CURRENT_PHASE.md`, `docs/ROADMAP.md`, `docs/DECISIONS.md`
  (this entry), `docs/TESTING_STRATEGY.md`, `README.md`. No change to
  any accepted A3A/A1/A2/frozen-engine implementation file, to
  `app/market_data/`, `app/features/`, `app/signals/`, `app/risk/`,
  `app/explanations/`, `app/chart_review/`, `app/persistence/`,
  `app/backtest/`, `services/engine/research/`, `app/config.py`, or
  `apps/web/` — verified via empty `git diff` against the starting HEAD,
  `d8bb5a1f1ce2110d327e62d232bebc396fceb809`, on each of those paths. No
  historical guard baseline SHA moved, and `services/engine/research/`
  itself is untouched — but `app/api`/`app/main.py` being frozen legacy
  production paths inside six pre-existing historical guards means this
  task's required `app/main.py`/`app/api` change is now flagged by those
  guards as production drift since their own pre-Option-A baseline SHAs
  (see "Verification" above) — a known, disclosed, follow-up item, not a
  defect in this task's own scope discipline. No persistence migration
  or history; no user authentication; no 2025/2026 access.
- **Reason:** A3A's full acceptance (D85) unblocked A3B, exactly as A2's
  acceptance unblocked A3 and A0's acceptance unblocked A1. Splitting
  A3B into an isolated, fully offline-testable deterministic HTTP
  boundary (A3B1), a separate concrete-quote integration (A3B2), and a
  separate AI/chart-review HTTP orchestration slice (A3B3) mirrors the
  A1A/A1B, A2A/A2B, and A3A-internal-then-HTTP pattern that worked well
  previously — the public trust boundary and error contract can be
  reviewed on their own merits before any live quote source or AI-facing
  endpoint is designed.
- **Follow-up required (not resolved by this task):** the six historical
  "production unchanged since my baseline" guards
  (`baseline_diagnosis`/`ml_dataset`/`ml_economic_target`/`ml_model`/
  `r2_dataset`/`r2_model`) now correctly report drift in
  `app/api`/`app/main.py` since their respective pre-Option-A baseline
  SHAs, because A3B1 legitimately added a new endpoint there. This does
  **not** put any accepted research *evidence*/dataset/model artifact at
  risk — those all remain untouched and separately verified — it is only
  the drift-detection check itself now (correctly) firing. Resolving the
  11 failing test functions requires a deliberate, explicitly authorized
  follow-up decision to adapt each guard's `_FROZEN_LEGACY_PRODUCTION_
  PATHS`/baseline SHA (inside `services/engine/research/*/leakage.py`/
  `verify.py`), mirroring D69's prior narrower adaptation — out of scope
  for this task, which was explicitly forbidden from modifying
  `services/engine/research/`.
- **Status:** A0 = `DONE / ACCEPTED`. A1 = `DONE / ACCEPTED` (A1A + A1B).
  A2 = `DONE / ACCEPTED` (A2A + A2B). A3A = `DONE / ACCEPTED`. **A3 =
  `ACTIVE`. A3B = `ACTIVE`. A3B1 = `REVIEW_PENDING`** (implementation +
  offline tests complete — `tests/api`/`tests/analysis` fully green; 11
  pre-existing historical-guard test functions now fail as a disclosed,
  expected side effect described above; no live Binance/Gemini request
  in any committed test/production path; awaiting external code review —
  not marked `DONE` before it, and not before the historical-guard
  follow-up is separately resolved). **A3B2 = `LOCKED / NEXT`. A3B3 =
  `LOCKED / FUTURE`.** A4–A7 remain `LOCKED / FUTURE`. Research status
  unchanged: R2A = `DONE / ACCEPTED`; R2B = `DONE / ACCEPTED,
  NOT_SUPPORTED_FOR_ECONOMIC_RESEARCH`; R2C = `LOCKED / DO NOT RUN`;
  Phase 12B = `LOCKED / DO NOT RUN`; 2025 MODEL PERFORMANCE =
  `UNCONSUMED`; 2026 EXTERNAL HOLDOUT = `UNTOUCHED`.
- **Date:** 2026-09-19

### D87 — Historical research guards refined for intentional A3B HTTP surface

- **Decision:** refine the six historical "production code unchanged
  since my baseline" guards
  (`tests/baseline_diagnosis/test_no_production_change.py`,
  `tests/ml_dataset/test_no_production_change.py`,
  `research/ml_model/verify.py`, `research/ml_economic_target/verify.py`,
  `research/r2_dataset/leakage.py`, `research/r2_model/verify.py`) so
  A3B1's intentional, accepted-scope addition of
  `app/api/analysis.py`/`analysis_service.py` and its required
  `app/main.py` router registration (D86) no longer register as
  historical-research production drift. This is a narrow compatibility
  fix to the guards' own scope, not a weakening of what they protect —
  the same category of fix as D69's original scope adaptation
  (commit `41c4ea6897570993ff327ef5552f9b22a484689c`), refined one level
  further now that the product track has intentionally introduced a
  public API layer.
- **Why D69's `app/api`/`app/main.py` inclusion became too broad:** D69
  adapted these six guards from diffing the whole `services/engine/app`
  tree to an explicit `_FROZEN_LEGACY_PRODUCTION_PATHS` allowlist, so a
  new *sibling* product package (e.g. `app/explanations/`) alongside the
  frozen paths would not trip them. That allowlist still named the
  *whole* `services/engine/app/api` directory and
  `services/engine/app/main.py` wholesale. At the time, `app/api/`
  contained only the two files the historical research pipeline could
  have depended on (`__init__.py`/`market_data.py`), so freezing the
  whole directory was equivalent to freezing exactly those two files —
  the distinction was latent, not yet exercised. A3B1 exercised it: it
  legitimately added a new, unrelated route (`analysis.py`) *inside*
  that same directory, and the directory-level freeze could not
  distinguish "a new sibling route file was added" from "the legacy
  `market_data.py` route itself was mutated." Freezing the whole
  directory therefore meant no future product endpoint could ever be
  added again without permanently breaking historical research
  integrity checks — the opposite of what Option A's product track
  requires.
- **What remains frozen (unchanged in effect):**
  `services/engine/app/__init__.py`,
  `services/engine/app/backtest`, `services/engine/app/config.py`,
  `services/engine/app/features`, `services/engine/app/market_data`,
  `services/engine/app/persistence`, `services/engine/app/risk`,
  `services/engine/app/signals`, `services/engine/alembic`. None of
  these were touched by this task; their protection is unchanged.
- **`services/engine/app/api` narrowed, not removed:** replaced with
  exactly `services/engine/app/api/__init__.py` and
  `services/engine/app/api/market_data.py` — mechanically verified (see
  "Mechanical baseline verification" below) to be the *only* two files
  that existed under `app/api/` at every one of the six historical
  baseline SHAs, and byte-for-byte unchanged from each of those SHAs
  through this task's own starting HEAD
  (`2c442e1911e36a623d072d880fc10097211128e7`). `market_data.py` remains
  protected because Phase 2's market-data endpoint is a legacy surface
  the historical research pipeline's own test suite (e.g.
  `tests/market_data/`) could plausibly interact with; a mutation to it
  is still real production drift and the guard still catches it. A new
  sibling file such as `app/api/analysis.py` is a *different* file, was
  never part of the legacy surface at any baseline, and is therefore
  correctly excluded — its existence is not evidence that anything the
  historical research depended on has changed.
- **`services/engine/app/main.py` removed entirely:** it is application
  composition/router registration — the file whose entire purpose is to
  grow over time as new product routers are registered — not an engine
  any accepted Phase 8/R1/11/12/R2 research artifact was derived from or
  could depend on. Freezing it forever would mean the FastAPI app could
  never register a second route without breaking historical-research
  integrity checks, which was never these guards' purpose. Removing it
  from this allowlist does **not** mean `app/main.py` is untested or
  unprotected in general — its behavior (which routes are registered,
  that `/health` and existing endpoints keep working) is covered by
  product/API regression tests (`tests/api/`, `tests/market_data/`), not
  by a diff against a historical research baseline SHA.
- **Mechanical baseline verification (performed before editing
  anything):** for each of the six baseline SHAs
  (`a6382c16cd06b774bffed1e06beaa08b77bbd8b1`,
  `0fb40e4c14ad156c9e27caa885deed12b1dab005`,
  `1978a2f4518118db2ab987f393870d174486c072`,
  `98da38317bac1147b4c8da206c2a024b9001b52f`,
  `715d0bc5008de9ffc1b5b7c5ac2544119203de5d`,
  `0226a2225bfb4e2a313ba83881ecb78b27029d10`),
  `git ls-tree -r --name-only <sha> -- services/engine/app/api/` was
  confirmed to list exactly `services/engine/app/api/__init__.py` and
  `services/engine/app/api/market_data.py` (no other file existed under
  that directory at any of the six baselines), and
  `git diff --stat <sha> -- services/engine/app/api/__init__.py
  services/engine/app/api/market_data.py` was confirmed empty for all
  six against this task's starting HEAD. Only after this verification
  passed were the six guards' `_FROZEN_LEGACY_PRODUCTION_PATHS`/
  equivalent tuples edited.
- **New allowlist** (identical across all six guards, mechanically
  proven via `tests/test_historical_guard_scope.py`):
  ```text
  services/engine/app/__init__.py
  services/engine/app/api/__init__.py
  services/engine/app/api/market_data.py
  services/engine/app/backtest
  services/engine/app/config.py
  services/engine/app/features
  services/engine/app/market_data
  services/engine/app/persistence
  services/engine/app/risk
  services/engine/app/signals
  services/engine/alembic
  ```
  (previously: the same list with `services/engine/app/api` (whole
  directory) and `services/engine/app/main.py` in place of the two
  explicit API files.)
- **Not changed by this task:** any of the six baseline SHA constants;
  research algorithms, feature sets, datasets, labels, folds, or model
  logic; any leakage/verify gate logic, item count, item title, item
  index, or criticality flag; any accepted result/evidence artifact
  under `services/engine/research/*/results/`; any accepted disposition
  (R2A `DONE / ACCEPTED`, R2B `DONE / ACCEPTED,
  NOT_SUPPORTED_FOR_ECONOMIC_RESEARCH`, etc.); R2C/Phase 12B remain
  `LOCKED / DO NOT RUN`; 2025 MODEL PERFORMANCE remains `UNCONSUMED`;
  2026 EXTERNAL HOLDOUT remains `UNTOUCHED`. A3B1's own executable code
  (`app/api/analysis.py`/`analysis_service.py`/`app/main.py`) was not
  modified by this task — verified via empty `git diff` against this
  task's starting HEAD.
- **Regression proof:** `tests/test_historical_guard_scope.py` (rewritten
  from 6 to 10 tests) proves, via a self-contained temporary git repo:
  all six guards share the identical refined allowlist; none of the six
  baseline SHAs moved; a mutation under a frozen engine path
  (`app/features/`) is still detected; a mutation to the retained legacy
  `app/api/market_data.py` is still detected; a brand-new product API
  file (`app/api/analysis.py`) does not invalidate the guard; a change to
  `app/main.py` alone does not invalidate the guard; a new sibling
  product package plus an unrelated frozen-path mutation in the same
  commit still fails the guard; a new product API file plus a frozen
  engine-path mutation in the same commit still fails the guard
  (A3B1's own real-world shape); an Alembic mutation is still detected.
- **Research integrity re-verified, not re-generated:** the six
  previously-failing test functions (`test_no_production_code_change_
  since_phase8_v0_2`, `test_no_production_code_change_since_r1`, and the
  `test_verify`/`test_leakage`/`test_build_integration` suites for
  `ml_economic_target`/`ml_model`/`r2_dataset`/`r2_model`) all now pass
  with their existing item counts, titles, indices, and criticality
  flags unchanged — the "production code unchanged" leakage item (e.g.
  R2A's item 29) now reports `PASS` because it correctly checks the
  refined, research-relevant legacy surface, not because it was deleted,
  demoted, hardcoded, or special-cased for this commit. No leakage item
  was deleted; no `critical=True` was changed to `False`; no baseline SHA
  moved; no result was regenerated.
- **No live network call:** all validation in this task was offline. No
  live Binance or Gemini request was made. The prior disclosed incident
  in D86 (one ad-hoc, unmocked development sanity check that reached
  live Binance before A3B1's offline test harness existed) is preserved
  as historical record and not rewritten or retracted here.
- **Scope:** `services/engine/tests/baseline_diagnosis/
  test_no_production_change.py`,
  `services/engine/tests/ml_dataset/test_no_production_change.py`,
  `services/engine/research/ml_model/verify.py`,
  `services/engine/research/ml_economic_target/verify.py`,
  `services/engine/research/r2_dataset/leakage.py`,
  `services/engine/research/r2_model/verify.py` (all six: only their
  `_FROZEN_LEGACY_PRODUCTION_PATHS` tuple changed),
  `services/engine/tests/test_historical_guard_scope.py` (rewritten),
  plus `docs/DECISIONS.md` (this entry) and updates to
  `CURRENT_PHASE.md`, `docs/A3_DECISION_SUPPORT_API.md`,
  `docs/TESTING_STRATEGY.md`,
  `reviews/OPTION_A_A3B1_REVIEW_CHECKLIST.md`. No change to
  `services/engine/app/api/analysis.py`/`analysis_service.py`,
  `services/engine/app/main.py`,
  `services/engine/app/analysis/`, `app/features/`, `app/signals/`,
  `app/risk/`, `app/explanations/`, `app/chart_review/`,
  `app/market_data/`, `app/persistence/`, `app/backtest/`, or
  `apps/web/` — verified via empty `git diff` against this task's
  starting HEAD, `2c442e1911e36a623d072d880fc10097211128e7`, on each of
  those paths. No historical baseline SHA moved. No accepted research
  evidence modified — verified via empty `git diff` against every
  `services/engine/research/*/results/` directory.
- **Reason:** A3B1 (D86) surfaced a real, disclosed gap between D69's
  scope adaptation and the accepted Option A product track's actual
  trajectory — the product track was always going to add new HTTP
  routes over time, and D69's directory/file-level freeze on
  `app/api`/`app/main.py` did not anticipate that. Refining the guards'
  scope now, narrowly and mechanically verified against all six
  baselines before editing anything, restores the guards to their
  actual purpose (proving historical research results do not depend on
  later production drift in the specific engines/legacy surface they
  could have touched) without ever weakening protection of the engines
  those results were actually built on, and without touching any
  baseline SHA or accepted evidence.
- **Status:** A0 = `DONE / ACCEPTED`. A1 = `DONE / ACCEPTED` (A1A + A1B).
  A2 = `DONE / ACCEPTED` (A2A + A2B). A3A = `DONE / ACCEPTED`. **A3 =
  `ACTIVE`. A3B = `ACTIVE`. A3B1 = `REVIEW_PENDING`** (this compatibility
  fix is itself pending independent review; A3B1 is not marked `DONE`
  by this task). **A3B2 = `LOCKED / NEXT`. A3B3 = `LOCKED / FUTURE`.**
  A4–A7 remain `LOCKED / FUTURE`. Research status unchanged: R2A = `DONE
  / ACCEPTED`; R2B = `DONE / ACCEPTED,
  NOT_SUPPORTED_FOR_ECONOMIC_RESEARCH`; R2C = `LOCKED / DO NOT RUN`;
  Phase 12B = `LOCKED / DO NOT RUN`; 2025 MODEL PERFORMANCE =
  `UNCONSUMED`; 2026 EXTERNAL HOLDOUT = `UNTOUCHED`.
- **Date:** 2026-09-19

### D88 — A3B1 acceptance closeout: Deterministic Decision-Support Analysis HTTP Boundary accepted; A3B2 unlocked

- **Decision:** external review accepts A3B1 — `GET /api/v1/analysis/
  {symbol}?timeframe=...` (`services/engine/app/api/analysis.py`/
  `analysis_service.py`, registered in `app/main.py`) — after the D86
  implementation commit (`2c442e1911e36a623d072d880fc10097211128e7`) and
  the D87 historical-guard compatibility commit
  (`bd574bbf870b649abb476da14e4444d1656a7d68`). This is a docs/status
  closeout only — no executable production code, test, or research code
  was changed to reach this decision.
- **Accepted contract:** the endpoint accepts only client-selectable
  `symbol`/`timeframe`; no client-authored candle, current price,
  indicator, Technical Bias, technical score, signal strength, risk
  entry/stop/target, provider metadata, timestamp, or feature/strategy/
  risk version is ever trusted. It returns the accepted A3A
  `DecisionSupportAnalysis`, composed via `MarketDataService` -> trusted
  server-owned closed candles -> the unmodified
  `build_analysis_snapshot(candles, reference_quote=None)`.
- **Accepted server-owned data acquisition:** the existing
  `MarketDataService`/`BinanceSpotProvider` dependency is reused, with no
  duplicated Binance parsing in the API layer; `ANALYSIS_HISTORY_BARS =
  140` plus the existing margin, with the timeframe duration read from
  the canonical `TIMEFRAME_SECONDS`; one injectable UTC clock controls
  both the acquisition window and `MarketDataService`'s own
  `reference_time`; `MarketDataService` alone owns closed-candle
  filtering; A3A derives `symbol`/`timeframe`/the latest candle from the
  trusted candles it is actually given — no user-supplied current price
  ever reaches A3A.
- **Accepted risk behavior:** with no concrete authoritative
  `ReferenceQuote` source in this slice, `reference_quote=None` on every
  request is accepted as correct — `risk_scenario.status =
  UNAVAILABLE_NO_REFERENCE_ENTRY`, `reference_entry`/`entry_source`/
  `entry_as_of`/`decision` all `null`. `analysis_price` may still report
  the latest closed candle's `.close` as analysis context, but that
  value is never promoted to `reference_entry`. A3B2 owns the concrete
  authoritative `ReferenceQuote` integration.
- **Accepted HTTP/error behavior:** `response_model=
  DecisionSupportAnalysis` (the real accepted model); `MarketDataError`
  subclasses use their own existing stable sanitized code/status; A3A's
  stable `AnalysisError` codes are explicitly mapped
  (`EMPTY_MARKET_DATA`/`INSUFFICIENT_FEATURE_HISTORY` -> 503,
  `INVALID_MARKET_DATA` -> 502, `MISALIGNED_ANALYSIS_INPUT` -> 500,
  `INVALID_REFERENCE_QUOTE`/
  `EXPLANATION_CONTEXT_UNREPRESENTABLE_RISK_STATE` mapped safely though
  unreachable in this slice); an unexpected exception returns a generic
  sanitized `INTERNAL_ERROR`/500, never a traceback, exception `repr()`,
  provider body, filesystem path, or secret; `/health` and
  `/api/v1/market-data/...` remain working unchanged.
- **Accepted boundary:** no runtime dependency on `ExplanationService`,
  `GeminiExplanationProvider`, `ChartReviewService`, or
  `GeminiChartVisionProvider`; no chart image endpoint; no persistence
  write, history save, DB migration, auth/session, JWT, tenant ID, or
  frontend change introduced in this slice.
- **Accepted D87 historical-guard compatibility:** the six historical
  research guards now freeze exactly the research-relevant legacy
  surface —
  ```text
  services/engine/app/__init__.py
  services/engine/app/api/__init__.py
  services/engine/app/api/market_data.py
  services/engine/app/backtest
  services/engine/app/config.py
  services/engine/app/features
  services/engine/app/market_data
  services/engine/app/persistence
  services/engine/app/risk
  services/engine/app/signals
  services/engine/alembic
  ```
  shared identically across all six guards; all six historical baseline
  SHAs unchanged; no leakage item deleted, demoted, hardcoded, skipped,
  or marked non-critical; every accepted research result/evidence
  artifact unchanged. `app/api/analysis.py`/`analysis_service.py` sit
  correctly outside the historical research guards, and `app/main.py`
  router composition is correctly outside the historical research
  integrity definition, remaining covered by current API/product
  regression tests instead.
- **Process disclosure preserved:** D86's disclosure — one ad-hoc manual
  sanity check during A3B1 development accidentally reached the public
  read-only Binance API before the offline test harness was in place —
  is preserved verbatim, not rewritten or removed. That incident
  modified no research evidence or repository state and was not, and is
  not, an acceptance blocker. No additional live request was made during
  D87's compatibility hardening or during this closeout.
- **Test/CI evidence:** A3B1 focused API suite 36 passed; historical-guard
  focused suite after D87 10 passed; full local after D87 1637 passed, 89
  skipped; ruff clean. CI run
  [35437743008](https://github.com/Viqahh/VSignal/actions/runs/35437743008)
  at head SHA `bd574bbf870b649abb476da14e4444d1656a7d68` — `engine` and
  `web` jobs both `success`; actual CI pytest count 1726 passed, 33
  warnings, 0 failed.
- **What this acceptance proves:** deterministic `DecisionSupportAnalysis`
  has a working FastAPI boundary; authoritative candles are acquired
  server-side; client input cannot become authoritative analysis facts;
  accepted A3A is reused rather than reimplemented; closed-candle
  analysis reaches the HTTP response; deterministic analysis does not
  depend on Gemini; risk correctly remains unavailable until a trusted
  `ReferenceQuote` exists; public errors are sanitized; existing
  health/market-data routes remain intact; historical research
  integrity guards and current product API can coexist; full repository
  CI is green.
- **What this acceptance does NOT prove:** a live/current authoritative
  `ReferenceQuote`; reference quote freshness; a live Risk Scenario
  entry; AI Explanation HTTP orchestration; chart upload HTTP security;
  auth/session; multi-user isolation; persistence/history; rate
  limiting; production HTTPS/deployment; load/concurrency readiness.
  Those remain A3B2/A3B3/A4-A7 responsibilities.
- **Scope:** docs/status only —
  `CURRENT_PHASE.md`/`docs/A3_DECISION_SUPPORT_API.md`/`docs/ROADMAP.md`/
  `docs/DECISIONS.md` (this entry)/
  `reviews/OPTION_A_A3B1_REVIEW_CHECKLIST.md`/`README.md`. No executable
  production code, test, or research code changed; no live
  Binance/Gemini request made during this closeout task itself; no
  research result, baseline SHA, frontend, DB schema, auth, or
  persistence behavior modified.
- **Reason:** A3B1's D86 implementation and D87 historical-guard
  compatibility fix left exactly the deferred acceptance requirement
  outstanding — external confirmation that the deterministic HTTP
  boundary, its trust boundary, its risk behavior, its error contract,
  and its coexistence with historical research integrity guards all hold
  as specified, with full CI green. That review is now complete. Per
  the A1A -> A1B (D75), A2A (D79), A2B (D82), and A3A (D85) acceptance
  patterns, acceptance is recorded honestly on what this evidence
  actually supports — a working, trust-boundary-correct, deterministic
  public HTTP endpoint with zero AI/persistence/auth dependency — not on
  claims about live quote freshness, AI orchestration, or production
  readiness that this evidence does not establish and that belong to
  A3B2/A3B3/A4-A7.
- **Status:** A0 = `DONE / ACCEPTED`. A1 = `DONE / ACCEPTED` (A1A + A1B).
  A2 = `DONE / ACCEPTED` (A2A + A2B). A3A = `DONE / ACCEPTED`. **A3 =
  `ACTIVE`. A3B = `ACTIVE`. A3B1 = `DONE / ACCEPTED`. A3B2 = `UNLOCKED /
  NEXT`. A3B3 = `LOCKED / FUTURE`.** A4 = `LOCKED / FUTURE`. A5 =
  `LOCKED / FUTURE`. A6 = `LOCKED / FUTURE`. A7 = `LOCKED / FUTURE`.
  Research status unchanged: R2A = `DONE / ACCEPTED`; R2B = `DONE /
  ACCEPTED, NOT_SUPPORTED_FOR_ECONOMIC_RESEARCH`; R2C = `LOCKED / DO NOT
  RUN`; Phase 12B = `LOCKED / DO NOT RUN`; 2025 MODEL PERFORMANCE =
  `UNCONSUMED`; 2026 EXTERNAL HOLDOUT = `UNTOUCHED`.
- **Date:** 2026-09-19
### D89 — A3B2: Concrete Authoritative ReferenceQuote Integration (implementation only, not accepted)

- **Decision:** with A3B1 fully accepted (D88), implement A3B2 — a
  concrete, server-owned, authoritative `ReferenceQuote` source for the
  existing `GET /api/v1/analysis/{symbol}?timeframe=...` endpoint — as
  the only in-scope A3B2 work. A3B3 (AI Explanation + Chart Review HTTP
  orchestration) remains untouched and unstarted.
- **New sibling package:** `services/engine/app/reference_quotes/`
  (`__init__.py`/`errors.py`/`models.py`/`provider.py`/`binance.py`/
  `service.py`) — never added to the frozen legacy
  `services/engine/app/market_data/` package (including
  `app/api/market_data.py`, which remains unmodified). `errors.py`
  defines four stable sanitized codes:
  `ReferenceQuoteUnavailable`/`RateLimited`/`Invalid`/`Stale`.
  `models.py` defines the frozen dataclass `QuoteObservation` (`symbol`,
  `price: Decimal`, `source`, `as_of: datetime`), the frozen source
  constant `BINANCE_SPOT_LAST_TRADE`, and the frozen freshness constants
  `REFERENCE_QUOTE_MAX_AGE_SECONDS = 30` /
  `REFERENCE_QUOTE_MAX_FUTURE_SKEW_SECONDS = 5`. `provider.py` defines
  the `ReferenceQuoteProvider` protocol (`fetch_latest(symbol) ->
  QuoteObservation`).
- **Concrete provider:** `BinanceReferenceQuoteProvider` (`binance.py`)
  calls Binance Spot's public `GET /api/v3/trades?symbol=<canonical
  symbol>&limit=1` on the existing `settings.binance_base_url` (never a
  second hardcoded base URL) — no API key. Strict payload parsing:
  top-level array with >=1 item, the selected item an object, `price` a
  finite `Decimal > 0` parsed from a string (non-string, non-decimal,
  `"0"`, negative, `"NaN"`/`"Infinity"`, and a raw float all rejected),
  `time` an integer millisecond epoch converted to exact UTC (a `bool`
  is explicitly rejected before the `int` check, since `bool` subclasses
  `int` in Python; an out-of-range/negative value is rejected). Only the
  first of multiple returned items is used;
  `qty`/`quoteQty`/`isBuyerMaker`/`isBestMatch` never influence
  semantics. HTTP/error mapping: timeout/connection failure ->
  `ReferenceQuoteUnavailable`; HTTP `429`/`418` ->
  `ReferenceQuoteRateLimited`; HTTP `5xx` or any other non-`200` ->
  `ReferenceQuoteUnavailable`; malformed JSON or a malformed/empty
  payload -> `ReferenceQuoteInvalid`. No retry logic in A3B2 (A7 owns
  production retry/backoff/circuit-breaker policy). Raw response
  bodies/`repr(exception)`/filesystem paths/env values never appear in a
  raised error's message — proven with embedded-secret-marker tests.
  `/api/v3/ticker/price` is deliberately not used (no trade-event
  timestamp for the freshness contract); `candle.close` is never used as
  a quote substitute; no Gemini/image extraction is involved anywhere in
  this package.
- **Freshness contract (`service.py`):** `check_freshness(observation,
  reference_time)` uses the same injectable server clock already present
  in the A3B1 analysis HTTP flow. `age = reference_time -
  observation.as_of`; accepted when `observation.as_of <= reference_time
  + 5s` **and** `age <= 30s` — both boundaries inclusive (exactly 30s old
  accepted, `30s + 1μs` raises `ReferenceQuoteStale`; exactly 5s in the
  future accepted, `5s + 1μs` raises `ReferenceQuoteStale`). A naive or
  non-UTC-offset observation or reference timestamp raises
  `ReferenceQuoteInvalid`. `check_freshness()` never mutates or rewrites
  `observation.as_of` — the authoritative timestamp always remains
  Binance's own trade-event time, proven directly by a dedicated test.
- **Service layer (`ReferenceQuoteService.fetch_reference_quote()`):**
  never raises to its caller. On success it builds the accepted A3A
  `ReferenceQuote` through the canonical `build_reference_quote(symbol,
  price, source=..., as_of=...)` helper (never a hand-constructed
  lookalike); on any `ReferenceQuoteError` subclass,
  `InvalidReferenceQuoteError`, or unexpected raw exception (e.g. a bare
  `RuntimeError` from a misbehaving provider), it returns `None`. No
  `ReferenceQuote` is ever deserialized from user input.
- **Analysis service integration
  (`app/api/analysis_service.py`):**
  `AnalysisHttpService.build_analysis()` now: (1) validates the
  canonical symbol via the existing, reused `validate_symbol()` —
  strictly before any quote network request, so an invalid symbol never
  causes Binance quote traffic; (2) validates the canonical timeframe;
  (3) captures one `reference_time = self._clock()`; (4) resolves the
  `ReferenceQuote` (or `None`) via the optional injected
  `ReferenceQuoteService`; (5) fetches closed candles via
  `MarketDataService` using the same `reference_time`; (6) calls
  `build_analysis_snapshot(candles, reference_quote=resolved_or_none)`.
  A quote-provider failure never bypasses candle validation.
- **FastAPI dependency (`app/api/analysis.py`):** a new
  `get_quote_service()` generator dependency constructs
  `BinanceReferenceQuoteProvider(settings.binance_base_url)`, yields a
  `ReferenceQuoteService` wrapping it, and closes the owned HTTP client
  in a `finally` block — mirroring the existing `get_service` market-data
  dependency's construct/yield/close lifecycle, not duplicating it. No
  API key. No new public endpoint — A3B2 enriches the existing `GET
  /api/v1/analysis/{symbol}?timeframe=...` route only. The frozen legacy
  `app/api/market_data.py` is not modified.
- **Graceful degradation (unchanged product contract):** on
  unavailable/rate-limited/stale/invalid quote, the endpoint stays HTTP
  `200` if candle analysis succeeded — `risk_scenario.status =
  UNAVAILABLE_NO_REFERENCE_ENTRY`, `reference_entry = null`,
  `entry_source = null`, `entry_as_of = null`, `decision = null`, exactly
  reproducing A3B1's original no-quote behavior. Technical Analysis is
  never affected. There is no fallback to `candle.close`, a next/
  in-progress candle, an average price, an AI price, or a client-
  submitted price. A candle/market-data failure still follows A3B1's
  existing HTTP error behavior unchanged — quote failure never masks or
  overrides a candle failure.
- **Available risk path:** a fresh, valid quote yields
  `risk_scenario.status = AVAILABLE`, `reference_entry` exactly the
  Binance last-trade price, `entry_source = "BINANCE_SPOT_LAST_TRADE"`,
  `entry_as_of` exactly the trade timestamp — with `analysis_price`
  (the latest closed candle's close) proven to remain separate. A
  `NO_TRADE` `risk-v0.1` decision does not change the product-level
  `AVAILABLE` status, since a valid reference quote existed and
  `evaluate_risk()` actually ran. `risk-v0.1` itself is not modified.
- **Trust boundary:** client-submitted `?current_price=`,
  `?reference_entry=`, `?quote_price=`, `?entry_source=` query params
  are proven never to reach or affect the trusted quote-service call or
  the response.
- **Test network safety (per the D86 incident):** every `TestClient`
  test in `tests/api/test_analysis.py` overrides `get_quote_service` by
  default via `_use()`'s `StubQuoteService(result=None)` default,
  preventing any accidental construction of the real
  `BinanceReferenceQuoteProvider`. A new structural test,
  `test_no_test_can_reach_the_real_binance_base_url`, proves both
  `get_quote_service` and `get_service` are present in
  `app.dependency_overrides` for every request the focused suite makes.
  Concrete provider tests use `httpx.MockTransport` exclusively — no
  ad-hoc curl, no manual live sanity request. All empirical verification
  performed during this task's development (freshness boundary
  semantics, provider parsing behavior) used standalone
  `httpx.MockTransport`-backed REPL scripts only, never a real Binance
  base URL — **no live Binance/Gemini request was made anywhere in this
  task**, unlike the D86 incident this task was explicitly warned about.
- **Verification:** `tests/reference_quotes/` (new, 59 tests, fully
  offline) covers every item in §13/§14 of the implementation prompt —
  request shape, Decimal precision, UTC timestamp conversion, every
  HTTP/payload error mapping, freshness boundary semantics, and
  service-level graceful degradation including an unexpected raw
  provider exception. `tests/api/test_analysis.py` grew from 36 to 48
  tests (12 new, all 36 pre-existing A3B1 tests unchanged and still
  green): valid fresh quote -> `AVAILABLE` with exact
  `reference_entry`/`entry_source`/`entry_as_of` separate from
  `analysis_price`; a real end-to-end run through `MarketDataService` +
  `ReferenceQuoteService` together (not just stubs); quote unavailable/
  rate-limited/stale/invalid all degrading identically; client
  spoof-param rejection; no-`candle.close`-substitution proof; the
  structural no-live-Binance guard. `./.venv/bin/ruff check .` clean.
  Full local suite: **1708 passed, 89 skipped** (up from 1637 passed, 89
  skipped at D88, +71 for A3B2: +59 `tests/reference_quotes/` + 12 new
  `tests/api/test_analysis.py` tests). CI run and result recorded in the
  A3B2 task's final report rather than duplicated here.
- **Scope:** executable changes limited to the new
  `services/engine/app/reference_quotes/` package plus
  `services/engine/app/api/analysis.py`/`analysis_service.py`, plus
  their tests. `services/engine/app/market_data/` (including
  `app/api/market_data.py`), `app/analysis/`, `app/features/`,
  `app/signals/`, `app/risk/`, `app/explanations/`, `app/chart_review/`,
  `app/persistence/`, `app/backtest/`, `services/engine/research/`, and
  `apps/web/` all byte-for-byte unchanged (verified via empty `git diff`
  against the starting HEAD `bbd89aeefde615b1d329fcaf6b2163cf44a5ee9e`).
  No auth, persistence, history, frontend, or deployment change. No
  live Binance/Gemini request.
- **What this implementation is expected to demonstrate (pending
  external review):** a working, trust-boundary-correct authoritative
  reference-quote integration that never destroys deterministic
  Technical Analysis on quote failure, never substitutes a candle close
  for a reference entry, keeps `analysis_price`/`reference_entry`
  structurally separate, and cannot be reached by any test against the
  real Binance API.
- **What this implementation does NOT prove:** live Binance quote
  reliability/latency/rate-limit behavior in production; AI Explanation
  HTTP orchestration; chart-upload HTTP security; auth/session;
  multi-user isolation; persistence/history; rate limiting; production
  HTTPS/deployment; load/concurrency readiness; or that A3B2 has been
  externally accepted — it has not. Those remain A3B3/A4-A7
  responsibilities, or (for acceptance) a separate future decision.
- **Status:** A0 = `DONE / ACCEPTED`. A1 = `DONE / ACCEPTED` (A1A + A1B).
  A2 = `DONE / ACCEPTED` (A2A + A2B). A3A = `DONE / ACCEPTED`. **A3 =
  `ACTIVE`. A3B = `ACTIVE`. A3B1 = `DONE / ACCEPTED`. A3B2 =
  `REVIEW_PENDING`. A3B3 = `LOCKED / NEXT`.** A4 = `LOCKED / FUTURE`. A5
  = `LOCKED / FUTURE`. A6 = `LOCKED / FUTURE`. A7 = `LOCKED / FUTURE`.
  Research status unchanged: R2A = `DONE / ACCEPTED`; R2B = `DONE /
  ACCEPTED, NOT_SUPPORTED_FOR_ECONOMIC_RESEARCH`; R2C = `LOCKED / DO NOT
  RUN`; Phase 12B = `LOCKED / DO NOT RUN`; 2025 MODEL PERFORMANCE =
  `UNCONSUMED`; 2026 EXTERNAL HOLDOUT = `UNTOUCHED`.
- **Date:** 2026-09-19

### D90 — A3B2 external-review symbol-integrity and sanitization hardening

- **Decision:** external review of the D89 A3B2 implementation
  (`0a3aedeeab51d5e913a12b40f7e35a5ae8885db8`) found two issues, both
  fixed in this task. A3B2 remains `REVIEW_PENDING` — this is a
  hardening pass, not an acceptance. A3B3 was not started.
- **Finding 1 (P1) — provider observation symbol not aligned with the
  requested canonical symbol:** the original `ReferenceQuoteService.
  fetch_reference_quote()` called `provider.fetch_latest(symbol)` and
  then trusted `observation.symbol` verbatim when constructing the
  accepted A3A `ReferenceQuote`. A provider-neutral implementation could
  (accidentally or maliciously) return an observation for a different,
  individually valid supported symbol — e.g. requested `BTCUSDT`,
  observation `ETHUSDT` — which `build_reference_quote()` would accept
  on its own terms (both are individually valid), and A3A's own
  symbol-alignment guard would then correctly raise
  `MISALIGNED_ANALYSIS_INPUT` once BTC candles and an ETH
  `ReferenceQuote` reached `build_analysis_snapshot()` together. At the
  HTTP boundary that turns a quote-provider integrity fault into a full
  analysis failure (HTTP `500`), violating A3B2's core contract that a
  quote failure must degrade *only* Risk Scenario while deterministic
  Technical Analysis stays available.
  **Fix:** `ReferenceQuoteService` now owns the provider-neutral
  symbol-integrity boundary directly, as defense-in-depth alongside
  (never replacing) `AnalysisHttpService`'s own pre-network
  `validate_symbol()` call: `fetch_reference_quote()` canonicalizes the
  requested `symbol` via the existing, reused
  `app.market_data.symbols.validate_symbol()` **before** the provider is
  ever called (an unsupported symbol now causes zero provider calls),
  calls the provider with the canonical symbol, and requires
  `observation.symbol == canonical_symbol` exactly. A mismatch is never
  silently normalized — it raises the internal `ReferenceQuoteInvalid`,
  caught by the service's pre-existing never-raises contract and
  degraded to `None` exactly like any other provider fault, so it can
  never reach `build_reference_quote()`/A3A with a foreign symbol. The
  accepted A3A symbol-alignment check itself is unchanged, remaining
  defense-in-depth for a path this fix makes unreachable through
  `ReferenceQuoteService`.
- **Finding 2 (P2) — sanitized provider errors echo raw field values:**
  `app/reference_quotes/binance.py`'s `_parse_price`/`_parse_trade_time`
  previously interpolated the raw malformed field value into their
  `ReferenceQuoteInvalid` messages (`f"...got {raw!r}"`,
  `f"...out of range: {raw!r}"`). Although
  `ReferenceQuoteService.fetch_reference_quote()` already swallows these
  errors before they reach the HTTP boundary, the error objects
  themselves were not fully sanitized and could later be logged/
  observed. **Fix:** both messages are now fixed diagnostic strings
  (`"Binance trade price must be finite and > 0"`, `"Binance trade time
  is out of supported range"`) that never include the raw field string,
  a raw response body, `repr()` of provider content, or an arbitrary
  provider exception message — only non-sensitive metadata (HTTP status
  code, the stable error code, provider name) remains where already
  present.
- **Graceful-degradation invariant (explicit end-to-end proof):** a new
  `tests/api/test_analysis.py` test
  (`test_wrong_symbol_quote_observation_never_reaches_a3a_misalignment`)
  wires a real `MarketDataService` (server-owned BTC candles) and a real
  `ReferenceQuoteService` to a provider-neutral fake that structurally
  reports a valid `ETHUSDT` observation for a `BTCUSDT` request, through
  the actual HTTP route. Result: HTTP `200`; `market_overview.symbol ==
  "BTCUSDT"`; `technical_analysis` identical to the no-quote case;
  `risk_scenario.status == "UNAVAILABLE_NO_REFERENCE_ENTRY"`,
  `reference_entry`/`entry_source`/`entry_as_of`/`decision` all `null`.
  No `MISALIGNED_ANALYSIS_INPUT`, no `INTERNAL_ERROR`, no HTTP `500`.
- **Verification:** `tests/reference_quotes/` grew from 59 to 68 tests
  (+9: canonicalization-before-provider-call, unsupported-symbol-skips-
  provider, matching-symbol-accepted, mismatched-symbol-degrades-to-
  None, provider-receives-canonical-symbol, plus four secret-marker
  tests for the sanitized price/time error messages — invalid price,
  invalid/malformed time, a very large malformed time value, and an
  out-of-range time value). `tests/api/test_analysis.py` grew from 48 to
  49 tests (+1, the wrong-symbol HTTP invariant above); all 48
  pre-existing tests remain green unchanged. `./.venv/bin/ruff check .`
  clean. Full local suite: **1718 passed, 89 skipped** (up from 1708
  passed, 89 skipped at D89, +9 for the `tests/reference_quotes/`
  additions and +1 for the new `tests/api/test_analysis.py` invariant
  test). CI run and result recorded in the D90 task's final report
  rather than duplicated here, per the same convention as D89.
- **Scope:** executable changes limited to
  `services/engine/app/reference_quotes/binance.py`/`service.py` plus
  `tests/reference_quotes/test_binance.py`/`test_service.py` and
  `tests/api/test_analysis.py`. No change to
  `app/api/analysis.py`/`analysis_service.py` was needed. No change to
  `app/analysis/`, `app/market_data/` (only its existing
  `symbols.validate_symbol`/`errors.MarketDataError` are imported —
  never modified), `app/features/`, `app/signals/`, `app/risk/`,
  `app/explanations/`, `app/chart_review/`, `app/persistence/`,
  `app/backtest/`, `services/engine/research/`, `apps/web/` — verified
  via `git diff` against the D89 starting HEAD
  `0a3aedeeab51d5e913a12b40f7e35a5ae8885db8`. No auth, persistence,
  history, frontend, or deployment change. No live Binance/Gemini
  request. A3B3 not started.
- **What this hardening pass demonstrates:** the symbol-integrity
  boundary between a provider-neutral quote source and A3A is now
  mechanically enforced inside `ReferenceQuoteService` itself, so a
  wrong-symbol provider fault can never escalate into an HTTP `500` via
  `MISALIGNED_ANALYSIS_INPUT`; sanitized provider errors no longer echo
  raw provider-controlled field content, closing a latent
  logging/observability exposure even though it was already unreachable
  from the public HTTP response.
- **What this hardening pass does NOT prove:** that A3B2 has been
  externally accepted — it has not; live Binance quote reliability/
  latency in production; AI Explanation HTTP orchestration; chart-upload
  HTTP security; auth/session; multi-user isolation; persistence/
  history; rate limiting; production HTTPS/deployment; load/concurrency
  readiness. Those remain A3B3/A4-A7 responsibilities, or (for A3B2's
  own acceptance) a separate future decision. The D89 implementation
  evidence above is preserved, not rewritten, by this entry.
- **Status:** A0 = `DONE / ACCEPTED`. A1 = `DONE / ACCEPTED` (A1A + A1B).
  A2 = `DONE / ACCEPTED` (A2A + A2B). A3A = `DONE / ACCEPTED`. **A3 =
  `ACTIVE`. A3B = `ACTIVE`. A3B1 = `DONE / ACCEPTED`. A3B2 =
  `REVIEW_PENDING`. A3B3 = `LOCKED / NEXT`.** A4 = `LOCKED / FUTURE`. A5
  = `LOCKED / FUTURE`. A6 = `LOCKED / FUTURE`. A7 = `LOCKED / FUTURE`.
  Research status unchanged: R2A = `DONE / ACCEPTED`; R2B = `DONE /
  ACCEPTED, NOT_SUPPORTED_FOR_ECONOMIC_RESEARCH`; R2C = `LOCKED / DO NOT
  RUN`; Phase 12B = `LOCKED / DO NOT RUN`; 2025 MODEL PERFORMANCE =
  `UNCONSUMED`; 2026 EXTERNAL HOLDOUT = `UNTOUCHED`.
- **Date:** 2026-09-20

### D91 — A3B2 acceptance closeout: Concrete Authoritative ReferenceQuote Integration accepted; A3B3 unlocked

- **Decision:** external review accepts A3B2 after the D89 implementation
  (`0a3aedeeab51d5e913a12b40f7e35a5ae8885db8`), the D90 external-review
  hardening (`6076a06aabab7563d21ffebdb0183bc0216a323f`, symbol-integrity
  boundary + provider-error sanitization) and its docs-placeholder
  cleanup (`252b80779f0fc6ba1fcd7f1be45cd7a45e829e41`), and one
  controlled live-provider smoke run at that unchanged final HEAD. This
  closeout is docs/status only — no executable production, test, or
  research code was changed to reach it.
- **Accepted contract:** A3B2 gives the existing `GET /api/v1/analysis/
  {symbol}?timeframe=...` a concrete, server-owned, authoritative
  `ReferenceQuote` source. The client still supplies only `symbol`/
  `timeframe` and cannot author current/reference price, quote
  timestamp/source, risk entry, stop, targets, Technical Bias,
  indicators, signal strength, or authoritative version values.
- **Accepted authoritative source:** Binance Spot `GET /api/v3/trades?
  symbol=<canonical>&limit=1`, no API key, stable source identity
  `BINANCE_SPOT_LAST_TRADE`. `ReferenceQuote.price` is the latest
  returned executed-trade price; `ReferenceQuote.as_of` is Binance's own
  trade-event timestamp — a market reference price, never a guaranteed
  fill, bid, ask, prediction, or personalized advice. The frozen legacy
  `app/market_data/` was not modified anywhere across D89/D90/D91.
- **Accepted freshness contract:** `REFERENCE_QUOTE_MAX_AGE_SECONDS =
  30`, `REFERENCE_QUOTE_MAX_FUTURE_SKEW_SECONDS = 5`, both boundaries
  inclusive (exactly 30s old accepted, older rejected; exactly 5s future
  accepted, further rejected); Binance's own trade timestamp is
  preserved, never replaced by local receipt time.
- **Accepted symbol-integrity hardening (D90):** `ReferenceQuoteService`
  canonicalizes/validates the requested symbol before any provider
  call, an unsupported symbol causes zero provider calls, the provider
  is called with the canonical symbol, `observation.symbol` must equal
  that canonical symbol exactly, and a mismatch degrades to `None` — a
  wrong-symbol provider result can no longer reach A3A and become
  `MISALIGNED_ANALYSIS_INPUT` at the HTTP boundary. The accepted A3A
  symbol-alignment check remains unchanged as defense-in-depth.
- **Accepted provider-error sanitization hardening (D90):** malformed
  provider price/time fields are never interpolated into
  `ReferenceQuoteError` messages; no raw response body, raw malformed
  field value, `repr()` of provider content, arbitrary provider
  exception detail, traceback, or secret is exposed by the concrete
  provider's stable errors. Dedicated secret-marker tests cover
  provider-controlled price/time data.
- **Accepted graceful-degradation contract:** for an unavailable
  provider, rate limit, malformed response, stale quote, excessive
  future skew, wrong-symbol observation, or any other unexpected
  provider failure, analysis continues with `reference_quote=None` if
  candle analysis itself is valid — HTTP `200`, Technical Analysis
  available, `risk_scenario.status = UNAVAILABLE_NO_REFERENCE_ENTRY`,
  `reference_entry`/`entry_source`/`entry_as_of`/`decision` all `null`.
  No fallback to `candle.close`, an incomplete/next candle, a
  user-submitted price, or an AI-generated price.
- **Accepted available-risk path:** a fresh, valid Binance last-trade
  quote drives `build_analysis_snapshot(candles, reference_quote=
  <trusted quote>)`, yielding `risk_scenario.status = AVAILABLE`,
  `analysis_price` (latest closed candle close) and `reference_entry`
  (Binance last-trade price) kept explicitly separate, `entry_source =
  BINANCE_SPOT_LAST_TRADE`, `entry_as_of` the Binance trade-event time.
  A `NO_TRADE` `risk-v0.1` decision does not change `risk_scenario.status`
  from `AVAILABLE`, since a valid reference quote existed and risk
  evaluation ran.
- **Controlled live-provider evidence:** external review authorized
  exactly one live Binance request after all offline code/CI review
  passed, run at the unchanged HEAD
  `252b80779f0fc6ba1fcd7f1be45cd7a45e829e41` via a diagnostic script
  outside the repository (never committed) that: (1) recorded
  `reference_time = datetime.now(tz=UTC)` immediately before the one
  request; (2) constructed the real `BinanceReferenceQuoteProvider(
  settings.binance_base_url)`; (3) called `fetch_latest("BTCUSDT")`
  exactly once; (4) closed the provider in a `finally` block; (5) wrapped
  the already-fetched observation in a local in-memory stub provider and
  called the unmodified `ReferenceQuoteService.fetch_reference_quote()`
  against it, causing no second network request. Result:
  `LIVE_QUOTE_SMOKE = PASS`, `REQUEST_COUNT = 1`, `REQUEST_SYMBOL =
  BTCUSDT`, `OBSERVATION_SYMBOL = BTCUSDT`, `SOURCE =
  BINANCE_SPOT_LAST_TRADE`, `PRICE = 80380.01000000`, `AS_OF =
  2026-09-20T07:51:50.045000+00:00`, `REFERENCE_TIME =
  2026-09-20T07:51:50.904840+00:00`, `AGE_SECONDS ≈ 0.85984`,
  `REFERENCE_QUOTE_BUILT = True`. No error occurred; the one real
  observation satisfied the exact requested symbol, a finite positive
  Decimal price, the accepted source identity, an exact-UTC exchange
  timestamp, the 30-second freshness contract, and canonical
  `ReferenceQuote` construction. No retry, no Binance klines request, no
  Gemini request, no API key, and no repository modification occurred.
  `git status --short` was empty and `git rev-parse HEAD` remained
  `252b80779f0fc6ba1fcd7f1be45cd7a45e829e41` immediately after the
  smoke. This live request is not repeated by this closeout and must
  not be treated as ongoing/automatic live testing.
- **Test/CI evidence (unchanged since D90, not re-run for this
  docs-only closeout):** `tests/reference_quotes/` 68 passed;
  `tests/api/` 49 passed; full local suite 1718 passed, 89 skipped;
  ruff clean. Final CI run
  [35497028217](https://github.com/Viqahh/VSignal/actions/runs/35497028217)
  at head SHA `252b80779f0fc6ba1fcd7f1be45cd7a45e829e41` — `engine` and
  `web` jobs both `success`; actual CI pytest count 1807 passed, 0
  failed, 33 warnings.
- **Test/CI evidence (docs-only closeout itself, verified before this
  entry's own push):** no executable/test/research file was changed by
  this closeout task; scope verified via empty `git diff` against
  `252b80779f0fc6ba1fcd7f1be45cd7a45e829e41` on every executable/test/
  research path.
- **What this acceptance proves:** the analysis endpoint has a real,
  server-owned `ReferenceQuote` source; Binance last-trade price/time
  are parsed into trusted typed data; freshness and future-clock-skew
  are mechanically enforced; the client cannot author the risk reference
  price; provider symbol mismatch is mechanically contained; quote
  failures do not destroy deterministic Technical Analysis;
  `candle.close` is never silently promoted to `reference_entry`; Risk
  Scenario becomes `AVAILABLE` only with a valid trusted quote; provider
  errors are sanitized; concrete provider transport/parser tests are
  fully offline; full repository CI is green; one controlled real
  Binance provider request succeeded end-to-end through the provider +
  `ReferenceQuoteService` contract.
- **What this acceptance does NOT prove:** AI Explanation HTTP
  orchestration; chart-image upload HTTP orchestration; Gemini
  production availability; auth/session; tenant isolation; persistent
  history; scanner/watchlist; frontend; production HTTPS; rate limiting;
  circuit-breaker/retry strategy; load/concurrency readiness. Those
  remain A3B3/A4-A7 responsibilities.
- **Scope:** docs/status only —
  `CURRENT_PHASE.md`/`README.md`/`docs/A3B2_REFERENCE_QUOTE.md`/
  `docs/A3_DECISION_SUPPORT_API.md`/`docs/ROADMAP.md`/`docs/DECISIONS.md`
  (this entry)/`reviews/OPTION_A_A3B2_REVIEW_CHECKLIST.md`. No
  executable production code, test, or research code changed; no
  additional live Binance/Gemini request made during this closeout
  itself; no research result, baseline SHA, frontend, DB schema, auth,
  or persistence behavior modified. The D89/D90 historical implementation
  evidence above is preserved, not rewritten, by this entry.
- **Reason:** the D90 hardening pass left exactly the deferred
  acceptance requirement outstanding — external confirmation, including
  against one genuine live Binance Spot response, that the concrete
  adapter, the freshness contract, the symbol-integrity boundary, the
  sanitized error contract, and the graceful-degradation guarantee all
  hold as specified. That review, plus the authorized live smoke, is now
  complete. Per the A1A -> A1B (D75), A2A (D79), A2B (D82), A3A (D85),
  and A3B1 (D88) acceptance patterns, acceptance is recorded honestly on
  what this evidence actually supports — a working, trust-boundary-
  correct, provider-integrity-hardened authoritative reference-quote
  integration confirmed against one real Binance observation — not on
  claims about production Binance reliability, AI orchestration, or
  production readiness that this evidence does not establish and that
  belong to A3B3/A4-A7.
- **Status:** A0 = `DONE / ACCEPTED`. A1 = `DONE / ACCEPTED` (A1A + A1B).
  A2 = `DONE / ACCEPTED` (A2A + A2B). A3A = `DONE / ACCEPTED`. **A3 =
  `ACTIVE`. A3B = `ACTIVE`. A3B1 = `DONE / ACCEPTED`. A3B2 = `DONE /
  ACCEPTED`. A3B3 = `UNLOCKED / NEXT`.** A4 = `LOCKED / FUTURE`. A5 =
  `LOCKED / FUTURE`. A6 = `LOCKED / FUTURE`. A7 = `LOCKED / FUTURE`.
  Research status unchanged: R2A = `DONE / ACCEPTED`; R2B = `DONE /
  ACCEPTED, NOT_SUPPORTED_FOR_ECONOMIC_RESEARCH`; R2C = `LOCKED / DO NOT
  RUN`; Phase 12B = `LOCKED / DO NOT RUN`; 2025 MODEL PERFORMANCE =
  `UNCONSUMED`; 2026 EXTERNAL HOLDOUT = `UNTOUCHED`.
- **Date:** 2026-09-20

### D92 — A3B3: AI Explanation + Chart Review HTTP orchestration (implementation only, not accepted)

- **Decision:** with A3B2 fully accepted (D91), implement A3B3 —
  the complete AI Explanation + Chart Review HTTP orchestration slice,
  including the defensive hardening that would normally be found during
  external review, in one task. A4-A7 remain untouched and unstarted.
- **New public routes:** `POST /api/v1/explanations/{symbol}?
  timeframe=...` (no authoritative request body) and
  `POST /api/v1/chart-review/{symbol}?timeframe=...` (raw chart-image
  bytes as the request body, no `multipart/form-data`, no filename).
  Neither accepts a request DTO carrying current/quote price, quote
  timestamp/source, `FeatureRow`, indicator values, technical score,
  signal strength, Technical Bias, `RiskDecision`, entry/stop/targets,
  or feature/strategy/risk version — none of that can be authored by a
  client and trusted.
- **New package layout:** `services/engine/app/api/ai_models.py`
  (`PublicExplanationResult`/`ExplanationReasonCode`/
  `ExplanationHttpResponse`/the explicit allowlist mapper),
  `ai_dependencies.py` (provider *factory* dependencies only),
  `ai_service.py` (`ExplanationHttpService`/`ChartReviewHttpService`, no
  FastAPI import), `chart_upload.py` (bounded streaming + MIME +
  signature validation), `errors.py` (a small independent copy of
  A3B1's own deterministic-error -> HTTP mapping, not an import of its
  private dict — A3B1/A3B2 needed no modification), `explanations.py`/
  `chart_review.py` (the two FastAPI routes). `app/api/__init__.py` and
  `app/api/market_data.py` (the D87-refined historical-guard legacy
  surface) are untouched.
- **Server recomputation semantics:** no immutable persisted
  `analysis_id` exists yet, so both routes recompute deterministically
  on every request: `symbol`/`timeframe` -> the reused
  `AnalysisHttpService.build_analysis()` -> the exact resulting
  `AnalysisBuildResult` -> A1's `build_analysis_context()`/A2's
  `build_chart_review_context()` on that *same* object -> the AI
  provider (if any). The Explanation response always includes the exact
  `DecisionSupportAnalysis` the explanation was actually grounded
  against — a later `GET /analysis` may legitimately observe a
  different authoritative quote; the frontend must treat the
  explanation endpoint's own included analysis as the authoritative
  pair for that explanation. A5 may later replace recomputation with a
  server-resolved immutable analysis/history record.
- **No `failure_detail` in the public Explanation model:**
  `PublicExplanationResult` has no `failure_detail` field at all —
  built field-by-field via an explicit allowlist
  (`map_internal_explanation_allowlist()`), never
  `internal.model_dump(exclude={"failure_detail"})` or any other
  denylist projection, so a future new internal A1 diagnostic field
  cannot silently become public. New API-layer `ExplanationReasonCode`:
  `PROVIDER_UNAVAILABLE`, `CONTEXT_UNAVAILABLE` (A3B3's own code, no A1
  equivalent, for A3A's `ExplanationContextUnrepresentableRiskStateError`
  guard), `TIMEOUT`, `INVALID_RESPONSE`, `GROUNDING_FAILURE`,
  `PROVIDER_ERROR`. Mechanical invariants: `AVAILABLE` requires
  `sections`/`provenance` and forbids `reason_code`; every other status
  requires `reason_code` and forbids `sections`/`provider`/`model`.
- **`ChartReviewResult` reused directly** as the chart-review
  `response_model` — its `authoritative_market_snapshot`/
  `ai_chart_reading` separation and its already-mechanically-restricted
  `failure_detail` `Literal` set (never `str(exc)`) make a wrapper
  unnecessary; never flattened into a merged "best guess" object.
- **AI failure is a feature status, never an HTTP failure:** whenever
  deterministic analysis itself succeeds, every A1 outcome
  (`UNAVAILABLE`/`TIMEOUT`/`INVALID_RESPONSE`/`GROUNDING_FAILURE`/
  `PROVIDER_ERROR`, plus A3A's `CONTEXT_UNAVAILABLE`) and every A2
  outcome (`AVAILABLE`/`UNAVAILABLE`/`TIMEOUT`/`INVALID_RESPONSE`/
  `PROVIDER_ERROR`) returns HTTP `200` with the deterministic result
  (`analysis`/`authoritative_market_snapshot`) fully present. Only
  deterministic market/analysis acquisition failures use A3B1's
  existing sanitized `MarketDataError`/`AnalysisError` HTTP mapping.
  A3A's `ExplanationContextUnrepresentableRiskStateError` guard never
  returns 500, never rewrites A1, never drops the known reference quote
  — it returns the original valid `DecisionSupportAnalysis` with
  `ai_explanation.status=UNAVAILABLE`/`reason_code=CONTEXT_UNAVAILABLE`,
  zero provider constructions.
- **Deferred, defensive provider construction:**
  `get_explanation_provider_factory()`/
  `get_chart_vision_provider_factory()` return the accepted concrete
  builder *function itself* (`build_gemini_provider`/
  `build_gemini_chart_vision_provider`) — resolving the dependency never
  constructs a client or makes a network request. The factory is
  invoked only after deterministic analysis succeeded and the
  corresponding A1/A2 context built successfully; an invalid symbol/
  timeframe, a market-data failure, or A3A's compatibility guard all
  cause zero provider constructions and zero Gemini requests. If the
  factory raises an ordinary `Exception` (configuration, SDK-client
  construction), it degrades to "provider unavailable" exactly like a
  missing key — never failing the request; `BaseException` is never
  caught anywhere in `ai_service.py`.
- **Resource lifecycle:** exactly one provider per request; `await
  provider.aclose()` in a `finally` block for every outcome — success,
  every AI failure status, and cleanup itself. A cleanup exception from
  `aclose()` is swallowed, never replacing an already-valid response,
  and its details are never exposed.
- **Async/blocking boundary:** the synchronous, `httpx`-based
  `AnalysisHttpService.build_analysis()` is always offloaded to
  Starlette's worker thread pool via `run_in_threadpool` — never called
  directly on the asyncio event loop, so it never blocks on Binance REST
  acquisition while Gemini async work runs normally.
- **Chart Review never requests a `ReferenceQuote`:**
  `get_chart_review_analysis_service()` always constructs
  `AnalysisHttpService(market_data_service, quote_service=None,
  clock=clock)` — `get_quote_service` is not part of this route's
  dependency graph at all, mechanically guaranteeing zero Binance
  last-trade provider calls, proven directly by wiring an exploding
  stub to `get_quote_service` and confirming the route still succeeds.
- **Raw chart-image upload contract:** the body is raw bytes (no
  `multipart/form-data`); `chart_upload.py`'s
  `read_bounded_chart_image()` streams via `Request.stream()`, aborting
  as soon as more than `MAX_CHART_IMAGE_BYTES` has been received — never
  `await request.body()` first, so an oversized body is never fully
  materialized. A present `Content-Length` is an additional
  defense-in-depth check (invalid/negative -> `400`, `> max` -> `413`
  before any body iteration, `0` -> `422`); the streaming byte counter
  remains authoritative regardless of whether `Content-Length` is
  absent, understates the real size, or lies. `Content-Type` is
  normalized (strip `; charset=...` parameters, ASCII-case-fold) against
  the frozen MIME allowlist (`415` on mismatch), then a minimal
  PNG/JPEG/WEBP magic-byte signature is checked against the declared
  MIME (`422 INVALID_IMAGE_CONTENT` on mismatch — no Pillow/image-
  decoding dependency added). Only after all of that does the accepted
  A2 `build_chart_image_payload()` validator run (defense in depth,
  never bypassed). Symbol/timeframe are validated before any image byte
  is read. Raw bytes never appear in a response, error, exception repr,
  provider metadata, or provenance — the only safe image identity is the
  existing SHA-256 `content_digest`; no persistence anywhere in A3B3.
- **OpenAPI documentation:** because `Request.stream()` bypasses
  FastAPI's automatic request-body schema generation, the chart-review
  route's `openapi_extra` manually declares the raw binary body
  (`image/png`/`image/jpeg`/`image/webp`).
- **Test network safety:** every `TestClient` test overrides both new
  AI provider-factory dependencies in addition to the existing A3B1/
  A3B2 market-data/quote-service overrides — a dedicated structural
  test proves both are present in `app.dependency_overrides` for every
  request the focused suite makes, and that `GET /api/v1/analysis/
  {symbol}` never even resolves them (both factories wired to explode,
  `GET /analysis` still succeeds). No `GEMINI_API_KEY`/live Binance/live
  Gemini request anywhere in the automated suite, verified directly
  (confirmed the app starts and `GET /analysis` works regardless of
  whatever `GEMINI_API_KEY` state the host environment happens to have,
  since neither concrete builder is ever called at import/app-startup
  time). No live provider request was made anywhere in this task —
  A1B/A2B/A3B2's concrete providers are already separately accepted on
  real-provider evidence; A3B3 tests HTTP orchestration only.
- **Pre-commit self-review (per the task's own §52):** all eleven listed
  failure-isolation scenarios (Gemini builder throws; Gemini `generate()`
  throws; A1 validation/grounding fails; A3A compatibility guard fires;
  oversized chart upload; MIME/signature mismatch; wrong-symbol vision
  reading; client price/Technical-Bias spoofing; `GEMINI_API_KEY`
  absent; provider `aclose()` raising; no live provider reachable from
  tests) were verified directly against the actual implementation
  before this commit — see `reviews/OPTION_A_A3B3_REVIEW_CHECKLIST.md`'s
  "Pre-commit self-review" section for the itemized proof.
- **Verification:** `tests/api/` grew from 49 to 106 tests (+57: 14 new
  `test_explanations.py`, 15 new `test_chart_review.py`, 23 new
  `test_chart_upload.py`, 6 new `test_ai_boundaries.py`), fully offline,
  every pre-existing A3B1/A3B2 test unchanged and still green.
  `tests/test_historical_guard_scope.py` (10 tests) still green — no
  frozen legacy path expansion/rewrite required.
  `./.venv/bin/ruff check .` clean. Full local suite: **1775 passed, 89
  skipped** (up from 1718 passed, 89 skipped at D90, +57 for A3B3's new
  `tests/api/` tests). CI run and result recorded in the A3B3 task's
  final report rather than duplicated here, per the same convention as
  D89/D90.
- **Scope:** executable changes limited to the new
  `services/engine/app/api/ai_models.py`/`ai_dependencies.py`/
  `ai_service.py`/`chart_upload.py`/`errors.py`/`explanations.py`/
  `chart_review.py` plus `services/engine/app/main.py` (router
  registration + version bump), plus their tests. `app/analysis/`,
  `app/explanations/`, `app/chart_review/`, `app/reference_quotes/`,
  `app/market_data/` (including `app/api/market_data.py`),
  `app/features/`, `app/signals/`, `app/risk/`, `app/persistence/`,
  `app/backtest/`, `services/engine/research/`, and `apps/web/` all
  byte-for-byte unchanged (verified via empty `git diff` against the
  starting HEAD `ba8188d6afb7796f6469d80c1f24d4f4d3bbcaf5`). No frontend,
  auth, history persistence, DB migration, rate limiting, CORS, or
  public analysis ID added. No `python-multipart`/image-decoding
  dependency added; no `pyproject.toml` change. No live Binance/Gemini
  request anywhere in this task.
- **What this implementation is expected to demonstrate (pending
  external review):** a working, trust-boundary-correct AI-orchestration
  layer where AI/provider/upload failure can never replace or mutate
  authoritative deterministic analysis, where Gemini/Binance-quote
  network traffic is strictly gated behind successful deterministic
  acquisition and context construction, where raw image bytes are
  bounded and never persisted or leaked, and where the existing
  deterministic `GET /analysis` endpoint remains entirely unaffected.
- **What this implementation does NOT prove:** that A3B3 has been
  externally accepted — it has not; Gemini production availability;
  chart-upload security against a determined attacker beyond the
  bounded-streaming/MIME/signature checks implemented; auth/session;
  multi-user isolation; persistence/history; rate limiting; production
  HTTPS/deployment; load/concurrency readiness. Those remain A4-A7
  responsibilities, or (for acceptance) a separate future decision.
- **Status:** A0 = `DONE / ACCEPTED`. A1 = `DONE / ACCEPTED` (A1A + A1B).
  A2 = `DONE / ACCEPTED` (A2A + A2B). A3A = `DONE / ACCEPTED`. **A3 =
  `ACTIVE`. A3B = `ACTIVE`. A3B1 = `DONE / ACCEPTED`. A3B2 = `DONE /
  ACCEPTED`. A3B3 = `REVIEW_PENDING`.** A4 = `LOCKED / FUTURE`. A5 =
  `LOCKED / FUTURE`. A6 = `LOCKED / FUTURE`. A7 = `LOCKED / FUTURE`.
  Research status unchanged: R2A = `DONE / ACCEPTED`; R2B = `DONE /
  ACCEPTED, NOT_SUPPORTED_FOR_ECONOMIC_RESEARCH`; R2C = `LOCKED / DO NOT
  RUN`; Phase 12B = `LOCKED / DO NOT RUN`; 2025 MODEL PERFORMANCE =
  `UNCONSUMED`; 2026 EXTERNAL HOLDOUT = `UNTOUCHED`.
- **Date:** 2026-09-20

### D93 — A3B3 acceptance closeout: AI Explanation + Chart Review HTTP orchestration accepted; A3B complete; A3 complete; A4 unlocked

- **Decision:** external review accepts the A3B3 executable
  implementation at `9cc903b9b1553e8f1d4ec64b463da97fb98baf48` (parent
  `ba8188d6afb7796f6469d80c1f24d4f4d3bbcaf5`, commit `feat: add AI
  explanation and chart review HTTP orchestration`). No executable
  hardening was required. Because A3B3 is A3B's final slice, and A3A
  was already accepted (D85), accepting A3B3 also completes A3B (all
  three slices — A3B1 D88, A3B2 D91, A3B3 D93 — now accepted) and
  completes A3 as a whole. This closeout is docs/status only — no
  executable production, test, or research code was changed to reach
  it.
- **Reviewed implementation, externally verified:** scope limited to
  new A3B3 `app/api/` code, `app/main.py` registration, tests, and
  docs; the accepted executable packages
  (`app/analysis/`/`app/explanations/`/`app/chart_review/`/
  `app/reference_quotes/`/`app/market_data/`/`app/features/`/
  `app/signals/`/`app/risk/`/`app/persistence/`/`app/backtest/`/
  `services/engine/research/`/`apps/web/`) remain unchanged; no accepted
  deterministic/AI domain engine was rewritten merely to fit the HTTP
  layer; no live Binance/Gemini request occurred during A3B3
  implementation.
- **Accepted public endpoints:** `POST /api/v1/explanations/{symbol}
  ?timeframe=H1` and `POST /api/v1/chart-review/{symbol}?timeframe=H1`.
  The existing deterministic `GET /api/v1/analysis/{symbol}
  ?timeframe=H1` remains unchanged and AI-free.
- **Accepted Explanation orchestration:** client symbol/timeframe ->
  `AnalysisHttpService` -> server-owned `AnalysisBuildResult` ->
  `AnalysisBuildResult.build_analysis_context()` -> `ExplanationService`
  -> the public allowlisted `PublicExplanationResult`. The client never
  authors authoritative candles, price, quote, indicators, Technical
  Bias, signal strength, `RiskDecision`, entry/stop/targets, feature/
  strategy/risk versions, or `AnalysisContext` — the endpoint recomputes
  authoritative analysis server-side on every request. Because there is
  no persisted immutable `analysis_id` yet, the Explanation response
  includes the exact `DecisionSupportAnalysis` the explanation was
  grounded against; this is not documented as guaranteed to describe an
  earlier client-side `GET /analysis` response.
- **Accepted public Explanation security:** the internal A1
  `ExplanationResult` is never returned publicly; `PublicExplanationResult`
  is an explicit allowlist with no `failure_detail` field and no
  denylist/`exclude` projection; provider/validation diagnostic text is
  never exposed; malicious provider markers never reach public JSON.
  Accepted statuses remain `AVAILABLE`/`UNAVAILABLE`/`TIMEOUT`/
  `INVALID_RESPONSE`/`GROUNDING_FAILURE`/`PROVIDER_ERROR`; A3B3 adds the
  public reason `CONTEXT_UNAVAILABLE` for A3A's
  `EXPLANATION_CONTEXT_UNREPRESENTABLE_RISK_STATE` — HTTP 200,
  deterministic analysis preserved, AI Explanation unavailable, zero
  Gemini provider construction, no deterministic state rewritten merely
  to make A1 context-compatible.
- **Accepted AI graceful degradation:** if deterministic analysis
  succeeded, provider-not-configured, provider-factory-construction
  failure, AI timeout, provider error, invalid structured response,
  numeric/fact grounding failure, and A3A's explanation-context
  incompatibility are all product feature statuses, never
  endpoint-fatal errors — the deterministic analysis remains present
  and AI never replaces or mutates authoritative market/technical/risk
  state.
- **Accepted provider lifecycle/async boundary:** provider dependencies
  return factories, not already-created clients; construction occurs
  only after authoritative analysis/context succeeded, so invalid
  deterministic input causes zero Gemini construction; the synchronous
  `AnalysisHttpService.build_analysis()` runs through Starlette's
  worker-thread boundary rather than directly on the asyncio event
  loop; actual constructed providers are closed in `finally` blocks;
  ordinary cleanup failure never replaces an otherwise valid response;
  `BaseException` is never swallowed.
- **Accepted Chart Review request contract:** raw image bytes (no
  `multipart/form-data`), `image/png`/`image/jpeg`/`image/webp`
  allowed, no authoritative/required filename. Chart Review accepts
  only symbol, timeframe, raw screenshot bytes, and the declared HTTP
  image media type — no client-authored authoritative market fact.
- **Accepted image upload hardening:** `Request.stream()` used, never
  `request.body()` to materialize an arbitrary body before enforcing
  limits; the accepted A2 `MAX_CHART_IMAGE_BYTES` (8 MiB) is reused;
  `Content-Length` is defense-in-depth only, the stream counter remains
  authoritative; over-limit -> 413, empty -> 422, unsupported media
  type -> 415, malformed `Content-Length` -> 400; MIME
  parameters/case normalized; MIME checked against basic PNG/JPEG/WEBP
  byte signatures (minimal format-consistency validation, explicitly
  not full image decoding), mismatch -> 422; the accepted A2
  `build_chart_image_payload()` is still called; raw bytes are never
  returned/persisted/logged — only the SHA-256 image digest crosses
  into result provenance.
- **Accepted Chart Review orchestration:** validated image + server-owned
  symbol/timeframe -> `AnalysisHttpService` with `quote_service=None` ->
  `AnalysisBuildResult` -> `build_chart_review_context()` ->
  `ChartReviewService` -> `ChartReviewResult`. Chart Review intentionally
  performs no `ReferenceQuote`/Binance last-trade request — risk-entry
  quote data is unnecessary for A2 reconciliation. Accepted Chart Review
  statuses remain `AVAILABLE`/`UNAVAILABLE`/`TIMEOUT`/`INVALID_RESPONSE`/
  `PROVIDER_ERROR`; accepted reconciliation classifications remain
  exactly `MATCH`/`SYMBOL_MISMATCH`/`TIMEFRAME_MISMATCH`/`STALE_CHART`/
  `UNREADABLE_CHART`/`MISSING_CONTEXT`/`DATA_CONFLICT` — `GROUNDING_FAILURE`
  was not added to A2. Image-derived values remain `source =
  IMAGE_EXTRACTION`/`authoritative = false` and never overwrite
  authoritative backend market data.
- **Test/CI acceptance evidence:** A3B3 added 57 tests. Focused
  `tests/api/` 106 passed; historical guard 10 passed; full local 1775
  passed, 89 skipped; ruff clean. GitHub CI run
  [35500974821](https://github.com/Viqahh/VSignal/actions/runs/35500974821)
  at head SHA `9cc903b9b1553e8f1d4ec64b463da97fb98baf48` — `engine` and
  `web` both `success`; actual CI pytest count 1864 passed, 0 failed,
  33 warnings. No additional live provider smoke was necessary for this
  acceptance because A1B, A2B, and A3B2's concrete providers had
  already been separately accepted on controlled real-provider
  evidence; A3B3 validates HTTP orchestration fully offline.
- **Documentation reconciliation (this closeout):**
  `docs/PRODUCT_ARCHITECTURE.md` — the "A0 — REVIEW_PENDING" header
  corrected to `DONE / ACCEPTED`; the "AI Explanation (internal, A1 —
  no public endpoint)" and "If/when A3 exposes a public
  explanation-triggering endpoint" sections replaced with the accepted
  `POST /api/v1/explanations/{symbol}` contract (still server-
  recomputed, still never accepting client-authored `AnalysisContext`
  JSON); the "`POST /api/v1/chart-review` ... Not yet implemented"
  section replaced with the accepted contract; the stale claim that
  `GET /api/v1/analysis/{symbol}` accepts an optional `style` parameter
  corrected (the accepted A3B1 endpoint accepts only `symbol`/
  `timeframe`, per D86). `docs/AI_EXPLANATION_CONTRACT.md` — the header
  corrected from "A1A REVIEW_PENDING, no concrete provider integrated,
  A2 proposal-only, no public endpoint" to the accepted history (A0/A1A/
  A1B/A1/A2A/A2B/A2 all `DONE / ACCEPTED`, A3B3 publicly orchestrating
  both, `DONE / ACCEPTED` D93); the "A1 therefore requires no public
  `POST /api/v1/explanations` endpoint" statement corrected to describe
  the accepted A3B3 endpoint while preserving the underlying trust-
  boundary principle (client never submits `AnalysisContext` JSON). The
  five frozen grounding principles (LLM never authoritative numeric
  source; no mutation of entry/stop/target/indicators; no manufactured
  missing data; A1 numeric grounding; A2 `IMAGE_EXTRACTION` containment;
  graceful AI failure; no confidence/probability claim) were preserved
  verbatim — only stale implementation-status/public-surface language
  was corrected, no principle was weakened or rewritten. D89/D90/D91/D92
  historical implementation evidence in this file was not rewritten.
- **A3/A3B/A3B3 acceptance meaning:** proves A1 Structured AI
  Explanation and A2 Chart Review each have a public HTTP orchestration
  boundary reusing accepted server-owned contexts; client-resubmitted
  analysis facts never become authoritative; AI Explanation public
  output is explicitly sanitized; Chart Review screenshot bytes are
  bounded and ephemeral; AI/provider failure never replaces
  deterministic analysis; provider construction is deferred; provider
  lifecycle cleanup exists; synchronous market acquisition never blocks
  the async event loop; Chart Review never wastes a `ReferenceQuote`
  call; `GET /analysis` remains deterministic and AI-free; all
  automated A3B3 validation is offline; full repository CI is green.
- **What this acceptance does NOT prove:** frontend UX; login/auth/
  session; tenant isolation; saved history/journal; scanner/watchlist;
  public deployment; HTTPS; rate limiting; abuse controls; Gemini
  production SLO; caching; circuit breaker; load/concurrency readiness.
  Those remain A4-A7 responsibilities.
- **Scope:** docs/status only —
  `CURRENT_PHASE.md`/`README.md`/`docs/A3B3_AI_HTTP_ORCHESTRATION.md`/
  `docs/A3_DECISION_SUPPORT_API.md`/`docs/PRODUCT_ARCHITECTURE.md`/
  `docs/AI_EXPLANATION_CONTRACT.md`/`docs/ROADMAP.md`/`docs/DECISIONS.md`
  (this entry)/`reviews/OPTION_A_A3B3_REVIEW_CHECKLIST.md`. No
  executable production code, test, or research code changed; no live
  Binance/Gemini request made during this closeout itself; no research
  result, baseline SHA, frontend, DB schema, auth, or persistence
  behavior modified. The D92 historical implementation evidence above is
  preserved, not rewritten, by this entry.
- **A3/A3B/A3B3 phase completion; A4 unlocked:** A3B3 is A3B's final
  slice; A3A was already accepted (D85); therefore A3B (D93) and A3 as
  a whole (D93) are now `DONE / ACCEPTED`. **A4 — Full Product
  Frontend** is now `UNLOCKED / NEXT`. A4 implementation was not
  started in this closeout.
- **Status:** A0 = `DONE / ACCEPTED`. A1 = `DONE / ACCEPTED` (A1A + A1B).
  A2 = `DONE / ACCEPTED` (A2A + A2B). **A3 = `DONE / ACCEPTED`. A3A =
  `DONE / ACCEPTED`. A3B = `DONE / ACCEPTED`. A3B1 = `DONE / ACCEPTED`.
  A3B2 = `DONE / ACCEPTED`. A3B3 = `DONE / ACCEPTED`. A4 = `UNLOCKED /
  NEXT`.** A5 = `LOCKED / FUTURE`. A6 = `LOCKED / FUTURE`. A7 =
  `LOCKED / FUTURE`. Research status unchanged: R2A = `DONE / ACCEPTED`;
  R2B = `DONE / ACCEPTED, NOT_SUPPORTED_FOR_ECONOMIC_RESEARCH`; R2C =
  `LOCKED / DO NOT RUN`; Phase 12B = `LOCKED / DO NOT RUN`; 2025 MODEL
  PERFORMANCE = `UNCONSUMED`; 2026 EXTERNAL HOLDOUT = `UNTOUCHED`.
- **Date:** 2026-09-20

### D94 — Post-D93 architecture-document consistency correction

- **Decision:** external review found the D93 documentation
  reconciliation incomplete: `docs/PRODUCT_ARCHITECTURE.md`'s §3
  ("Authoritative-input trust boundary") still carried stale
  future/historical wording — "a future A1/A3 implementation may use...",
  "A1 does not require, and should not expose, a public
  `POST /api/v1/explanations` endpoint", and "If/when a future A3
  exposes a public explanation endpoint..." — that directly contradicted
  §7 of the same document, which already correctly states A3B3's
  accepted, implemented `POST /api/v1/explanations/{symbol}` and
  `POST /api/v1/chart-review/{symbol}` contracts. **D93's executable
  acceptance remains valid — no executable defect was found; this is a
  documentation-only correction of one stale architecture passage.**
- **Fix:** §3 rewritten to explicitly distinguish two layers, both now
  implemented and accepted (A3B3, D93): **A1's internal domain layer**
  (`services/engine/app/explanations/`) uses pattern A (a server-owned
  `AnalysisContext` passed internally) and always will, regardless of
  what public HTTP surface calls it — A1 itself does not accept, parse,
  or trust client-authored `AnalysisContext` JSON, and there is no
  client-facing request DTO for it anywhere in that package. **A3B3's
  public HTTP orchestration layer**
  (`services/engine/app/api/explanations.py`) exposes
  `POST /api/v1/explanations/{symbol}?timeframe=...` publicly using
  pattern D (server recomputation from the client's authoritative
  `symbol`/`timeframe` selection) — since no immutable, persisted
  `analysis_id` exists yet, the route independently recomputes the
  deterministic A3A `AnalysisBuildResult` on every request and builds
  A1's `AnalysisContext` from that exact result; pattern B (an
  `analysis_id` resolved server-side to an immutable snapshot) is noted
  explicitly as a possible future **A5** evolution (e.g. a History/
  Journal record), not the current implementation. The public route is
  stated explicitly to never accept or trust a client-resubmitted
  analysis snapshot as authoritative, regardless of whether its JSON
  shape matches an earlier `GET /api/v1/analysis/{symbol}` response —
  the trust-boundary principle itself is unchanged and was not
  weakened, only the stale future-tense wording around it.
- **Secondary corrections in the same pass (§4):** "a future live
  orchestration would supply a fresh provider quote" corrected to
  record that A3B2 (`DONE / ACCEPTED`, D91) now supplies a fresh
  Binance Spot last-trade provider quote; "is a future A3 (or another
  explicitly approved) product component's decision, not frozen in A0"
  corrected to record that this mechanism was implemented and accepted
  as A3B2 (pointer to `docs/A3B2_REFERENCE_QUOTE.md` added). Both were
  the same class of stale-future-tense error as the primary §3 fix,
  found while scanning the rest of the file per this task's own
  instruction to check for current-state contradictions.
- **Verified elsewhere in the file:** remaining "not implemented"/
  "future"/"target, not implemented" phrases (§6's "not implemented in
  A0" for concrete LLM providers, §7's "At A0 authoring time..." framing,
  §8's UX hierarchy "target, not implemented", the A5 History section's
  "A5, not implemented in A0") are all correctly scoped historical
  narration or genuinely still-future work (A4/A5 remain not started) —
  left unchanged, per this task's own instruction not to rewrite
  historical documents merely because they correctly describe their own
  phase.
- **`docs/AI_EXPLANATION_CONTRACT.md`:** not modified in this task — its
  D93 reconciliation was reviewed and found substantially correct; no
  truly contradictory current-state sentence remained.
- **Scope:** `docs/PRODUCT_ARCHITECTURE.md` and `docs/DECISIONS.md`
  (this entry) only. Zero changes under `services/engine/app/`,
  `services/engine/tests/`, `services/engine/research/`, or `apps/web/`
  — verified via empty `git diff` against the starting HEAD
  `63e1bc03bab196bddc865e5433167099b335e3bf`. No live Binance/Gemini
  request. No A4 implementation started.
- **What this correction does NOT change:** A3B3's accepted executable
  implementation and contract (D92/D93 unchanged, not rewritten); A3's
  acceptance status; A4's unlocked-but-not-started status; any frozen
  grounding/trust-boundary principle (unweakened, only its future-tense
  wording corrected to present-tense accepted-state wording).
- **Status:** A0 = `DONE / ACCEPTED`. A1 = `DONE / ACCEPTED` (A1A + A1B).
  A2 = `DONE / ACCEPTED` (A2A + A2B). **A3 = `DONE / ACCEPTED`. A3A =
  `DONE / ACCEPTED`. A3B = `DONE / ACCEPTED`. A3B1 = `DONE / ACCEPTED`.
  A3B2 = `DONE / ACCEPTED`. A3B3 = `DONE / ACCEPTED`. A4 = `UNLOCKED /
  NEXT`.** A5 = `LOCKED / FUTURE`. A6 = `LOCKED / FUTURE`. A7 =
  `LOCKED / FUTURE`. Research status unchanged: R2A = `DONE / ACCEPTED`;
  R2B = `DONE / ACCEPTED, NOT_SUPPORTED_FOR_ECONOMIC_RESEARCH`; R2C =
  `LOCKED / DO NOT RUN`; Phase 12B = `LOCKED / DO NOT RUN`; 2025 MODEL
  PERFORMANCE = `UNCONSUMED`; 2026 EXTERNAL HOLDOUT = `UNTOUCHED`.
- **Date:** 2026-09-20

### D95 — A4 Full Product Frontend implementation (implementation only, not accepted)

- **Decision:** with A3 fully accepted (D93/D94), implement A4 — the
  complete Full Product Frontend slice, including the defensive
  hardening that would normally be found during external review, in one
  task. A5-A7 remain untouched and unstarted.
- **Baseline replaced:** the old Phase-1 foundation placeholder
  (`apps/web/app/page.tsx`/`layout.tsx`/`globals.css`) is fully replaced
  by the real product frontend — not preserved for compatibility.
- **Frontend stack:** Next.js 16.3.4, React 19.2.8, TypeScript, App
  Router, pnpm (unchanged from the starting baseline). New runtime
  dependency: `zod` only. New test dependencies: `vitest`, `jsdom`,
  `@testing-library/react`/`jest-dom`/`user-event`, `@playwright/test` —
  exactly the allowlisted set; no Tailwind, Redux, React Query, Zustand,
  chart library, UI component suite, or animation library added.
- **Routes:** `/` (the Analysis workbench — Market Overview -> Technical
  Analysis -> System Risk Scenario -> AI Explanation, no marketing gate)
  and `/chart-review` (a dedicated, non-modal raw-image-upload flow).
  Business/state logic lives in dedicated hooks
  (`components/analysis/useAnalysisWorkflow.ts`,
  `components/chart-review/useChartReviewWorkflow.ts`), not inline in
  `page.tsx`.
- **Same-origin BFF architecture:** `app/api/analysis/[symbol]/route.ts`,
  `app/api/explanations/[symbol]/route.ts`,
  `app/api/chart-review/[symbol]/route.ts` are the only network path
  from the browser to the accepted A3 engine — no client component ever
  calls FastAPI directly (A3 deliberately added no broad CORS policy).
  `VSIGNAL_ENGINE_BASE_URL` is a server-only environment variable
  (never `NEXT_PUBLIC_*`), resolved at request time inside
  `lib/server/engineFetch.ts` — never at module load/build time, so
  `next build` succeeds with no engine running and with no
  `GEMINI_API_KEY` configured (verified directly), and the value never
  reaches a client bundle (verified directly: it appears only in
  `.next/server/`, never in `.next/static/`, after a real production
  build). `apps/web/.env.example` documents the variable with no
  secret. `GEMINI_API_KEY` is never read or referenced anywhere in
  `apps/web/` — the engine remains the sole holder of that secret.
- **Trust boundary enforced by the BFF:** every route forwards only the
  canonical `symbol` (route segment, validated/canonicalized against
  the exact frontend constants) and `timeframe` (query string) — and,
  for chart review, the raw bounded body plus the canonical
  `Content-Type` — to the engine. A spoofed `current_price`/
  `reference_entry`/`quote_price`/`technical_bias`/`signal_strength`/
  `confidence`/`provider`/`risk_version`/`style` query parameter or JSON
  body is silently dropped, never forwarded and never trusted (proven
  directly by BFF route tests inspecting the exact upstream request).
- **Cache policy:** every upstream `fetch()` uses `cache: "no-store"`;
  every BFF response sets `Cache-Control: no-store`. Trading/analysis
  data and AI responses are never served from an accidental Next cache.
- **BFF upstream error boundary:** the engine's own stable
  `{"detail":{"code","message"}}` shape is validated and passed through
  as-is; a malformed/non-JSON upstream body becomes a fixed
  `ENGINE_UPSTREAM_ERROR`/502; a network failure becomes a sanitized
  502; a request exceeding a 20-second frontend-only safety-ceiling
  timeout (explicitly documented as not a provider availability/latency
  SLO — A7 owns formal SLOs) becomes a sanitized
  `ENGINE_UPSTREAM_TIMEOUT`/504. The engine URL, any traceback, and any
  raw provider/Gemini/Binance content are never included in a BFF error
  (proven with a rejected-fetch test asserting the response body never
  contains the configured host/port).
- **Runtime response validation:** every upstream success response is
  validated by a hand-written Zod schema under `lib/contracts/`
  (`analysis.ts`/`explanation.ts`/`chartReview.ts`/`common.ts`) before
  ever being exposed to a component; TypeScript types are derived via
  `z.infer<...>`, never hand-maintained separately. Every schema mirrors
  the actual accepted backend model by direct inspection of
  `services/engine/app/analysis/models.py`,
  `market_data/models.py`, `features/models.py`, `signals/models.py`,
  `risk/models.py`, `api/ai_models.py`, `explanations/models.py`, and
  `chart_review/models.py` — no field guessed. Every schema is
  `.strict()` so an unexpected new field fails parsing rather than being
  silently ignored.
- **Decimal-string discipline:** every pydantic `Decimal`/`DecimalStr`
  field (prices, quantities, stop/target levels) was verified
  empirically to serialize as a JSON **string** under pydantic v2's own
  default JSON-mode behavior — every such field uses the `decimalString`
  Zod schema and is never parsed to a JS number as the canonical value;
  `lib/format/decimal.ts` formats a display copy (thousands separators,
  trimmed trailing zeros) without ever mutating the source string
  (tested against `"80380.01000000"`, `"0.000012340000"`, large and
  negative values).
- **Supported market selection:** exactly `BTCUSDT`/`ETHUSDT`/
  `BNBUSDT`/`SOLUSDT` and `M15`/`H1`/`H4`, matching the accepted backend
  `SUPPORTED_SYMBOLS`/`TIMEFRAME_SECONDS` exactly. "Style" (Scalping/Day
  Trade/Swing) is display metadata derived client-side from timeframe —
  never sent to the backend as a separate `style` parameter (the
  accepted A3B1 endpoint accepts only `symbol`/`timeframe`, per D86).
  Default `BTCUSDT`/`H1`; no automatic market or AI request on initial
  page load.
- **Product positioning / disclosures:** `signal_strength` renders only
  as "N / 100", never Confidence/Win Probability/Probability of Profit/
  AI Confidence — enforced by a repository-wide copy-regression test
  that still permits the required negative "jaminan" disclosures (a
  naive word-ban would otherwise fail the mandatory safety copy). All
  four mandatory Indonesian disclosures (Technical Analysis, AI
  Explanation, System Risk Scenario, Chart Review) render
  unconditionally, in the same view, never behind a tooltip/settings/
  first-use modal — verbatim from `docs/PRODUCT_UX_CONTENT_GUIDE.md`
  §2.
- **AI Explanation — manual trigger, snapshot replacement:**
  `POST /api/v1/explanations/{symbol}` is never called automatically
  after analysis — only via an explicit "Jelaskan dengan AI" click,
  enabled only once a valid deterministic analysis exists. On every
  successful Explanation response, the displayed deterministic analysis
  is replaced with `response.analysis` — even when AI status is
  non-`AVAILABLE` — before the AI result is shown, since the endpoint
  recomputes analysis server-side and may observe a different fresh
  `ReferenceQuote` than an earlier `GET /analysis` call; a visible note
  appears when the snapshot actually changed. Proven end-to-end
  (component test with `analysisEntry: X` vs. `Y`, and a matching
  Playwright E2E scenario). `PublicExplanationResult`'s Zod schema has
  no `failure_detail` field at all, mirroring the accepted public
  backend model exactly.
- **Risk Scenario correctness:** `UNAVAILABLE_NO_REFERENCE_ENTRY` never
  fabricates an entry/stop/targets from `candle.close`; `AVAILABLE` +
  `direction = NO_TRADE` (the accepted A3A edge case where a valid
  reference quote existed and `evaluate_risk()` ran but still rejected
  the trade) is rendered as a completed evaluation, never as "risk
  unavailable" — both proven with explicit tests.
- **Chart Review — bounded upload, authoritative-first display:** the
  request body is raw bytes (no `multipart/form-data`, no filename);
  client-side pre-validation (MIME allowlist, 8 MiB ceiling, zero-byte
  rejection) runs before any BFF request, with the backend remaining
  authoritative regardless. `lib/server/boundedBody.ts` mirrors the
  accepted engine's own `app/api/chart_upload.py` hardening exactly:
  never `await request.arrayBuffer()` on an unbounded body — a present
  `Content-Length` is an early defense-in-depth check (invalid/negative
  -> 400, `> 8 MiB` -> 413 **before any chunk is read**, `0` -> 422),
  and the body is otherwise read via its own `ReadableStream` in bounded
  chunks, aborting once more than `MAX_CHART_IMAGE_BYTES` has been
  received — the streaming counter remains authoritative regardless of
  whether `Content-Length` is absent, understates the real size, or
  lies (proven directly, including a fake body whose `getReader` is
  proven never called when `Content-Length` alone already exceeds the
  limit). MIME/byte-signature consistency (PNG/JPEG/WEBP magic bytes)
  is checked before forwarding upstream. Display order is always
  `authoritative_market_snapshot` -> reconciliation classification/
  warnings -> AI chart reading (proven via DOM position assertions in
  Playwright); every image-derived group is tagged "Dari gambar ·
  non-authoritative"; `MATCH` is never described as "fully verified",
  and non-empty `warnings` are always surfaced, even alongside `MATCH`.
- **Request race safety:** every async workflow carries a monotonically
  increasing request ID per resource and an `AbortController`; a
  response is only applied if its ID still matches the latest request,
  and every in-flight request is aborted on symbol/timeframe change.
  `AbortError` never surfaces as a user-visible error. Proven directly:
  a BTC/H1 analysis request left in flight, then ETHUSDT/H4 selected and
  re-analyzed, then the late BTC response resolved — the ETH view is
  never overwritten. Chart Review state is completely isolated from
  Analysis-page state.
- **No hidden production mocks:** no runtime code path falls back to
  fixture/demo data when the engine is unavailable — a backend failure
  always renders a sanitized error. Fixtures exist only under `tests/`.
- **Accessibility/responsive:** semantic `header`/`main`/`nav`, one
  `h1` per page, labeled controls, visible focus rings, `aria-live`/
  `aria-busy` on async state, BUY/SELL/NO_TRADE always text-labeled
  (color supplemental only), `aria-disabled="true"` future nav items
  (Riwayat/Scanner — no fake routes, no fake data), `prefers-reduced-
  motion` honored, the result heading focused after a successful
  analysis, 44px minimum touch targets. Audited at 320/375/768/1024/
  1440px with no horizontal overflow (Playwright-verified at 320/375px
  via `scrollWidth`/`clientWidth`).
- **Verification:** `apps/web/tests/unit/` — 88 Vitest tests across 9
  files (contract parsing incl. strict-extra-field rejection and
  Decimal-stays-string, formatting helpers, copy mapping + copy-
  regression, source/network boundaries, 3 BFF route suites, 2 full-page
  component suites covering the required matrices). `apps/web/tests/
  e2e/` — 8 Playwright scenarios (desktop analysis success, AI
  unavailable, Explanation snapshot refresh, Chart Review mismatch,
  320px/375px responsive, keyboard navigation), every network call
  intercepted via `page.route` against local fixtures — no real
  FastAPI/Binance/Gemini call is possible and no developer `.env` can
  make these tests hit a real engine. `pnpm lint`/`pnpm typecheck`/
  `pnpm build` all clean. CI run and result recorded in the A4 task's
  final report rather than duplicated here, per the same convention as
  D89/D90/D92.
- **CI hardening:** `.github/workflows/ci.yml`'s `web` job extended with
  `pnpm test:run`, `pnpm build`, `pnpm exec playwright install --with-
  deps chromium`, `pnpm test:e2e` — the existing `install`/`lint`/
  `typecheck` steps and the entire `engine` job are unchanged.
- **Scope:** executable changes limited to `apps/web/` plus the `web`
  job of `.github/workflows/ci.yml`, plus tests/docs.
  `services/engine/app/` and `services/engine/research/` are
  byte-for-byte unchanged (verified via empty `git diff` against the
  starting HEAD `fa6830a5dedc6c030731dc8e39570d029b7b7788`). No auth,
  A5 History, A6 Scanner, or user-defined risk-calculator functionality
  implemented. No live Binance/Gemini request anywhere in this task —
  every automated test is fully offline.
- **What this implementation is expected to demonstrate (pending
  external review):** a working, trust-boundary-correct product
  frontend where the browser never learns the engine's location or
  calls it directly, where every upstream response is runtime-validated
  against the actual accepted backend contract, where AI is always
  manually triggered and visually secondary to deterministic data, where
  a stale in-flight request can never overwrite a newer selection, and
  where no production code path can silently substitute mock data for a
  real backend response.
- **What this implementation does NOT prove:** that A4 has been
  externally accepted — it has not; production deployment; auth/
  session; multi-user isolation; persistence/history; a Daily Scanner;
  rate limiting; abuse controls; formal Gemini/Binance availability
  SLOs (the BFF's 20s timeout is a frontend safety ceiling only); visual
  design review beyond this task's own self-review. Those remain
  A5-A7 responsibilities, or (for A4's own acceptance) a separate future
  decision.
- **Status:** A0 = `DONE / ACCEPTED`. A1 = `DONE / ACCEPTED` (A1A + A1B).
  A2 = `DONE / ACCEPTED` (A2A + A2B). A3 = `DONE / ACCEPTED` (A3A + A3B,
  all three A3B slices). **A4 = `REVIEW_PENDING`.** A5 = `LOCKED /
  FUTURE`. A6 = `LOCKED / FUTURE`. A7 = `LOCKED / FUTURE`. Research
  status unchanged: R2A = `DONE / ACCEPTED`; R2B = `DONE / ACCEPTED,
  NOT_SUPPORTED_FOR_ECONOMIC_RESEARCH`; R2C = `LOCKED / DO NOT RUN`;
  Phase 12B = `LOCKED / DO NOT RUN`; 2025 MODEL PERFORMANCE =
  `UNCONSUMED`; 2026 EXTERNAL HOLDOUT = `UNTOUCHED`.
- **Date:** 2026-09-20

### D96 — A4 external-review hardening: BFF timeout alignment, Chart extraction completeness, production engine-config fail-closed, Playwright server isolation

- **Decision:** external review of D95's A4 implementation surfaced four
  findings, all fixed in this single hardening task on top of D95
  (`195c8843df4d4b1229e15f0c9106ebb069f292b2`). A4 remains
  `REVIEW_PENDING` — this task hardens the D95 implementation, it does
  not accept A4.
- **Finding 1 (P1) — BFF timeout preempted accepted backend AI
  degradation:** D95's `apps/web/lib/server/engineFetch.ts` used one
  shared `BFF_UPSTREAM_TIMEOUT_MS = 20_000` for every route. A1's
  accepted `ExplanationService` (`MAX_ATTEMPTS=2`/`TIMEOUT_SECONDS=15.0`)
  and A2's accepted `ChartReviewService`
  (`MAX_ATTEMPTS=1`/`TIMEOUT_SECONDS=20.0`) can each legitimately take
  longer than 20s in provider waiting alone, plus deterministic analysis
  acquisition beforehand — a 20s BFF ceiling could fire before the
  backend's own accepted graceful degradation (HTTP 200,
  `ai_explanation.status=TIMEOUT`/`chart_review.status=TIMEOUT` with
  deterministic/authoritative data intact), turning a legitimate
  degradation into a sanitized BFF 504 and destroying the accepted
  invariant that AI/provider failure must never destroy deterministic
  data. **Fix:** `callEngine(...)` now takes a mandatory, route-specific
  `timeoutMs` — no shared default. Three frozen constants:
  `ANALYSIS_BFF_TIMEOUT_MS = 30_000`, `EXPLANATION_BFF_TIMEOUT_MS =
  60_000`, `CHART_REVIEW_BFF_TIMEOUT_MS = 45_000` — frontend transport
  safety ceilings only, not provider SLOs or A7's future deployment
  timeout policy. A1/A2 timeout values and retry policy are untouched;
  no frontend retries were added.
- **Finding 2 (P1/P2) — Chart Review UI silently dropped valid
  extraction fields:** the accepted `ChartReading` contract's
  `visible_price_levels`, `support_candidates`, `resistance_candidates`,
  `visible_indicators`, and `annotations` were parsed correctly by the
  D95 Zod schema but never rendered by
  `ChartReviewResultView.tsx`. **Fix:** all five now render when
  non-empty, using the existing Decimal display formatter for the three
  Decimal-array fields, under the existing "Dari gambar ·
  non-authoritative" extraction section — never promoted into the
  authoritative snapshot section, never fabricating rows for empty
  arrays.
- **Finding 3 (P2) — production engine config didn't fail closed:**
  `resolveEngineBaseUrl()` always fell back to `http://127.0.0.1:8000`
  when `VSIGNAL_ENGINE_BASE_URL` was absent, which is a reasonable local
  dev/test convenience but a dangerous silent production fallback.
  **Fix:** if configured and non-blank, use it; else if
  `NODE_ENV !== "production"`, use the documented localhost default;
  else throw a sanitized `BffError("ENGINE_UPSTREAM_ERROR", 503, "engine
  configuration is unavailable")` *before* any `AbortController`/
  `fetch()` is constructed — a production deployment with missing or
  blank configuration now performs zero upstream network calls rather
  than quietly trying (and failing against) `localhost`. Resolution
  remains request-time; `pnpm build` still succeeds with no
  `VSIGNAL_ENGINE_BASE_URL` set.
- **Finding 4 (P2, test-integrity) — Playwright could reuse an
  unrelated local server:** directly motivated by a real incident in
  this session where a Browser-pane preview tool resolved a stale
  launch config from a fixed session root and surfaced an unrelated
  local app instead of VSignal. `playwright.config.ts`'s
  `reuseExistingServer: !process.env.CI` meant a local `pnpm test:e2e`
  run could silently test whatever unrelated process already held port
  3155. **Fix:** `reuseExistingServer: false` — a local port collision
  now fails the test setup visibly. Port kept at 3155. Added
  `apps/web/tests/e2e/identity.spec.ts`, an explicit mechanical
  assertion that the launched app's title is "VSignal — Trading
  Decision Support", that the Analysis workbench's "Analisis Sekarang"
  control exists, and that no "smartin" text appears anywhere on the
  page — so a wrong/reused server fails this assertion rather than
  silently passing.
- **No regression:** same-origin BFF; the browser never learns
  `VSIGNAL_ENGINE_BASE_URL`; no direct browser Binance/Gemini calls; no
  arbitrary query forwarding; `cache: "no-store"`/`Cache-Control:
  "no-store"`; strict Zod contract validation; Decimal values stay
  strings end-to-end; 8 MiB bounded chart streaming with MIME/signature
  checks; object-URL cleanup; `AbortController` race cancellation;
  Explanation-response analysis replacing the prior snapshot; risk-
  unavailable and risk-AVAILABLE-with-NO_TRADE semantics; mandatory
  disclosures; Signal Strength never conflated with confidence; no
  production mocks; no auth/history/scanner/risk-calculator
  fabrication.
- **Scope:** executable changes limited to `apps/web/` (three BFF route
  files, `lib/server/engineFetch.ts`, `ChartReviewResultView.tsx`,
  `playwright.config.ts`, and tests/fixtures). Zero executable changes
  under `services/engine/app/`, `services/engine/tests/`, or
  `services/engine/research/` (verified via empty `git diff` against
  the starting HEAD `195c8843df4d4b1229e15f0c9106ebb069f292b2`). Backend
  A1/A2/A3 contracts were not modified to make frontend tests pass. No
  live Binance/Gemini request anywhere in this task — every new test is
  fully offline (fake timers / mocked or delayed `fetch`, `process.env`
  manipulation with save/restore, or Playwright `page.route`
  interception).
- **Verification:** `apps/web/tests/unit/` — 101 Vitest tests across 11
  files (88 pre-existing D95 tests unchanged, plus 13 new: 7 fake-timer
  BFF-timeout-ceiling tests proving each route's ceiling and proving a
  delayed backend `TIMEOUT` payload reaches the browser as HTTP 200
  with deterministic/authoritative data intact rather than a premature
  504; 4 production-fail-closed tests with `NODE_ENV`/
  `VSIGNAL_ENGINE_BASE_URL` stubbed and restored per test; 2 Chart
  Review extraction-completeness component tests). `apps/web/tests/
  e2e/` — 10 Playwright scenarios (the 8 D95 scenarios plus a full-
  extraction DOM-order/non-promotion Chart Review spec and the new
  server-identity spec), every network call intercepted via
  `page.route` against local fixtures. `pnpm lint`/`pnpm typecheck`/
  `pnpm test:run`/`pnpm build`/`pnpm test:e2e` all clean, run from
  `apps/web`.
- **Status:** A0-A3 unchanged (`DONE / ACCEPTED`). **A4 =
  `REVIEW_PENDING`** (hardened per this task, not accepted). A5-A7 =
  `LOCKED / FUTURE`, untouched. Research status unchanged from D95.
- **Date:** 2026-09-20

### D97 — end-to-end BFF transport deadline hardening

- **Decision:** external review of D96's per-route BFF safety ceilings
  found one remaining transport-deadline bypass in
  `apps/web/lib/server/engineFetch.ts`: the timeout timer was cleared
  in a `finally` block attached only to the `fetch()` call, i.e.
  *before* `response.text()` (body consumption) ran. A server that
  returns response headers promptly and then stalls or slow-streams the
  body would have its body read run entirely outside the route's
  30s/60s/45s safety ceiling, able to hang indefinitely — violating
  D96's own invariant that each BFF route has a *finite end-to-end*
  transport safety ceiling. Fixed in this single, narrowly-scoped task
  on top of D96
  (`c38801e89f6219e44b80a0cc3e6dd8805035f727`). A4 remains
  `REVIEW_PENDING` — this task hardens D96's implementation further, it
  does not accept A4.
- **Fix:** `callEngine(...)` now performs `fetch()` *and*
  `response.text()` inside the same `try` block guarded by the single
  `AbortController`/`setTimeout` pair, clearing the timer only in the
  shared `finally` once both steps have settled (successfully or not).
  The same `AbortSignal` already passed to `fetch()` also governs the
  body-read step, since `response.text()` observes the request's own
  abort signal per the Fetch/Streams spec — so a single abort now
  correctly interrupts either a stalled connection or a stalled body,
  and is mapped to a sanitized `ENGINE_UPSTREAM_TIMEOUT`/504 exactly as
  before. The three frozen ceilings
  (`ANALYSIS_BFF_TIMEOUT_MS=30_000`/`EXPLANATION_BFF_TIMEOUT_MS=60_000`/
  `CHART_REVIEW_BFF_TIMEOUT_MS=45_000`) are unchanged; no retry was
  added; A1/A2 engine timeout/retry policy is untouched; malformed JSON
  is still sanitized to `ENGINE_UPSTREAM_ERROR`/502; production
  fail-closed engine-config resolution (D96 Finding 3) is unchanged and
  still performs zero fetch calls when misconfigured; same-origin
  BFF/`cache: "no-store"` behavior is unchanged.
- **Required missing test proven:** extended
  `apps/web/tests/unit/bff-timeouts.test.ts` with a new
  `stalledBodyFetchMock` helper — distinct from D96's existing
  `delayedFetchMock` (which only stalls `fetch()` itself resolving) —
  that resolves `fetch()` immediately with headers/status, then stalls
  the response's `ReadableStream` body until after the route's
  deadline, erroring the stream (mirroring real fetch/undici behavior)
  when the `AbortSignal` fires. Verified empirically that these new
  tests **fail against the pre-D97 code** (200 instead of the expected
  504, by temporarily reverting only `engineFetch.ts` and re-running),
  proving they exercise the exact gap this task closes. Proves: a
  stalled Explanation body past 60s, a stalled Chart Review body past
  45s, and a stalled Analysis body past 30s all resolve to a sanitized
  `ENGINE_UPSTREAM_TIMEOUT`/504 with no raw upstream URL/body leaked;
  an Analysis body completing within 30s still returns HTTP 200. All of
  D96's existing timeout tests (route-specific ceilings frozen;
  Explanation/Chart Review backend `TIMEOUT` payloads arriving within
  ceiling still reach the browser as HTTP 200 with
  deterministic/authoritative data intact) are preserved unchanged and
  still pass.
- **No regression:** BFF route contracts, Zod response schemas, Chart
  Review rendering, Playwright server isolation, production fail-closed
  behavior, Decimal handling, image-upload hardening, Analysis/
  Explanation race handling, and risk semantics are all unchanged and
  unaffected — this task touches only `callEngine`'s internal timer
  lifecycle and its accompanying test coverage.
- **Scope:** executable changes limited to exactly two files:
  `apps/web/lib/server/engineFetch.ts` and
  `apps/web/tests/unit/bff-timeouts.test.ts`, plus this documentation.
  Zero executable changes under `services/engine/` (verified via empty
  `git diff` against the starting HEAD
  `c38801e89f6219e44b80a0cc3e6dd8805035f727`). No live Binance/Gemini
  request anywhere in this task — the new tests are fully offline
  (fake timers, mocked `fetch`, a hand-constructed `ReadableStream`).
- **Verification:** `apps/web/tests/unit/` — 105 Vitest tests across 11
  files (101 pre-existing D96 tests unchanged, plus 4 new D97
  stalled-body tests). `apps/web/tests/e2e/` — 10 Playwright scenarios,
  unchanged (D97 has no E2E-observable surface — it hardens BFF-internal
  timer lifecycle only). `pnpm lint`/`pnpm typecheck`/`pnpm test:run`/
  `pnpm build`/`pnpm test:e2e` all clean, run from `apps/web`; `pnpm
  build` verified green with no `VSIGNAL_ENGINE_BASE_URL` set
  (production fail-closed regression check).
- **Status:** A0-A3 unchanged (`DONE / ACCEPTED`). **A4 =
  `REVIEW_PENDING`** (hardened further per this task, not accepted).
  A5-A7 = `LOCKED / FUTURE`, untouched. Research status unchanged from
  D95/D96.
- **Date:** 2026-09-20

### D98 — A4 Full Product Frontend accepted; A5 unlocked

- **Decision:** external review of A4's full implementation history
  has completed with result **PASS** — no remaining P0/P1/P2 A4
  acceptance blocker was found after D97. **A4 (Full Product Frontend)
  is now `DONE / ACCEPTED`.** This is a docs/status-only closeout: no
  executable, test, or research code changed in this task — zero diff
  under `apps/web/app/`, `apps/web/components/`, `apps/web/lib/`,
  `apps/web/tests/`, `services/engine/app/`, and
  `services/engine/research/`, verified before commit.
- **Acceptance basis (three-round history, none rewritten):**
  - **D95 implementation** — `195c8843df4d4b1229e15f0c9106ebb069f292b2`
    (`feat: build decision-support frontend`): the full decision-support
    frontend over `apps/web/`.
  - **D96 external-review hardening** —
    `c38801e89f6219e44b80a0cc3e6dd8805035f727`
    (`fix: harden frontend integration boundaries`): per-route BFF
    safety ceilings (30s/60s/45s) replacing one shared 20s timeout;
    complete Chart Review extraction rendering; production fail-closed
    engine configuration; Playwright server isolation
    (`reuseExistingServer: false`) plus a server-identity E2E spec.
  - **D97 end-to-end BFF deadline hardening** —
    `0333c5f7fd42cc9ac363847b4ece925c72baca4d`
    (`fix: bound complete BFF response lifecycle`): closed the
    remaining gap where the safety-ceiling timer was cleared before
    response-body consumption completed — each route ceiling now
    covers the complete `fetch()` + body-read lifecycle, proven with a
    stalled-body test that fails against the pre-D97 code.
  - **Exact accepted implementation head:**
    `0333c5f7fd42cc9ac363847b4ece925c72baca4d`.
  - **External review result:** PASS.
- **Accepted frontend architecture:** browser -> same-origin Next.js
  BFF (`app/api/analysis/[symbol]`/`explanations/[symbol]`/
  `chart-review/[symbol]`) -> FastAPI engine. `VSIGNAL_ENGINE_BASE_URL`
  is server-only, resolved at request time, never reaches the client
  bundle. Browser components never call the engine, Binance, or Gemini
  directly; no broad CORS change was required.
- **Accepted trust boundary:** the browser supplies only `symbol`,
  `timeframe`, and Chart Review screenshot bytes. Market price, quote,
  Technical Bias, Signal Strength, indicators, risk levels, entry,
  stop, targets, provider identity, and versions are never made
  client-authoritative — analysis is always recomputed server-side. No
  production mock/fixture fallback exists; backend/network failure
  surfaces as an error/degraded state, never fake market data.
- **Accepted runtime contract validation:** every consumed backend
  success response is validated with Zod at runtime (TypeScript typing
  alone is not treated as sufficient); Decimal strings remain strings
  end-to-end and are never made canonical as a JS float.
- **Accepted degraded AI behavior:** AI Explanation and Chart Review
  are manually triggered only, never automatic. A backend AI/provider
  degradation (`TIMEOUT`/`PROVIDER_ERROR`/etc.) preserves and displays
  the deterministic/authoritative analysis; no raw provider failure
  detail is ever shown. The Explanation endpoint's own returned
  `analysis` (the snapshot AI actually explained) always replaces the
  prior displayed snapshot, preventing AI prose from pairing with a
  stale analysis. `AVAILABLE + NO_TRADE` remains a valid evaluated risk
  state, never mislabeled as unavailable;
  `UNAVAILABLE_NO_REFERENCE_ENTRY` never fabricates a reference
  entry/stop/target/risk distance from `candle.close`.
- **Accepted Chart Review authority separation:** authoritative backend
  market snapshot first, then reconciliation result/warnings, then
  image-derived AI extraction — the complete accepted non-empty
  `ChartReading` surface (symbol/timeframe/timestamp/current
  price/price levels/trend structure/support and resistance
  candidates/indicators/annotations/limitations) renders, always
  tagged "Dari gambar · non-authoritative", never overwriting
  authoritative data. `MATCH` is never presented as "fully verified";
  warnings stay visible regardless of classification.
- **Accepted timeout lifecycle:** frozen frontend transport safety
  ceilings — Analysis 30s, Explanation 60s, Chart Review 45s — are
  transport safety ceilings only, not provider SLOs, latency
  guarantees, or retry budgets (formal SLO/deployment timeout policy
  remains A7 scope). Each ceiling covers the complete upstream
  lifecycle (request initiation -> fetch/headers -> response-body
  consumption, D97); no frontend retry was added.
- **Accepted Playwright isolation:** `reuseExistingServer: false` so a
  local port collision fails the test setup visibly rather than
  silently testing an unrelated application; the E2E suite mechanically
  verifies the launched product identity is "VSignal — Trading Decision
  Support". The earlier Smartin Browser-pane preview incident (recorded
  during D95 implementation) was tooling/session contamination only —
  it did not alter VSignal source or any A4 evidence, and Claude
  Browser preview output was never treated as automated acceptance
  evidence.
- **Exact final CI run:** [35508560212](https://github.com/Viqahh/VSignal/actions/runs/35508560212)
  at head `0333c5f7fd42cc9ac363847b4ece925c72baca4d` — `web` = success,
  `engine` = success. Actual counts: 105 Vitest tests passed (11
  files), 10 Playwright scenarios passed, lint/typecheck/build all
  success; engine 1864 passed, 33 warnings, 0 failed. No live Binance
  request and no live Gemini request were made for any D95/D96/D97
  frontend automated validation.
- **Scope / non-claims (unchanged, restated for the acceptance
  record):** A4 acceptance means the frontend product surface over the
  accepted A3 APIs is implemented with deterministic authority
  preserved, AI degraded states preserved, network contracts validated,
  frontend race safety, upload boundaries, production fail-closed
  config, finite end-to-end BFF transport deadlines, isolated browser
  E2E tests, and a responsive/accessibility baseline. A4 acceptance
  does **not** prove or implement user login/register, authentication/
  session, tenant isolation, persisted per-user history, journal
  persistence, a scanner/watchlist, deployment hardening, production
  HTTPS, production rate limiting, production abuse controls,
  production AI/market-data SLOs, or production concurrency/load
  capacity — all remain future phases (A5-A7).
- **Status:** A0 = `DONE / ACCEPTED`. A1 = `DONE / ACCEPTED`. A2 =
  `DONE / ACCEPTED`. A3 = `DONE / ACCEPTED`. **A4 = `DONE / ACCEPTED`
  (D98).** **A5 (History / Journal) = `UNLOCKED / NEXT`** — not yet
  implemented; no A5 code was started during this acceptance closeout.
  A6 = `LOCKED / FUTURE`. A7 = `LOCKED / FUTURE`. Research status
  unchanged: R2A = `DONE / ACCEPTED`; R2B = `DONE / ACCEPTED,
  NOT_SUPPORTED_FOR_ECONOMIC_RESEARCH`; R2C = `LOCKED / DO NOT RUN`;
  Phase 12B = `LOCKED / DO NOT RUN`; 2025 MODEL PERFORMANCE =
  `UNCONSUMED`; 2026 EXTERNAL HOLDOUT = `UNTOUCHED`.
- **Date:** 2026-09-20

### D99 — A5 Analysis History / Journal implementation

- **Decision:** implement A5 (Analysis History / Journal) as a single
  combined implementation + self-hardening task on top of A4's
  acceptance (`65f5796f056db716bbca24f10155b5c26cb980d2`, D98). A5 is
  **not** the accepted Phase 6 `signals`/`signal_events`/
  `generation_runs`/`backtest_runs` schema reused or extended — that
  schema cannot represent NO_TRADE, risk-unavailable snapshots, AI
  Explanation, AI Chart Review, or an owner key, and its lifecycle
  semantics remain fully frozen. A5 lives entirely in a new sibling
  engine package, `services/engine/app/history/`, with its own tables
  (migration `0003_a5_history_journal`), never modifying
  `app/persistence/`.
- **Trust boundary — engine-signed History Capture Tokens:** a
  malicious browser must not be able to save fabricated JSON into
  History merely by matching a public DTO's shape, but recomputing a
  fresh Analysis at save time would break historical fidelity (a save-
  time recomputation can legitimately differ from what was displayed,
  and would violate the Explanation endpoint's own accepted
  `response.analysis`-is-the-exact-explained-snapshot invariant). A5
  therefore signs the exact accepted public response
  (`DecisionSupportAnalysis`/`ExplanationHttpResponse`/
  `ChartReviewResult`) with an HMAC-SHA256 capture token
  (`v1.<TYPE>.<sha256-digest-hex>.<mac-base64url>`, domain-separated,
  Python stdlib `hashlib`/`hmac`/`base64` only — no new dependency),
  emitted as an optional `X-VSignal-History-Capture` response header on
  the three existing accepted A3 routes *after* their response bodies
  are fully built — the response body/status contract is unchanged,
  proven by explicit before/after regression tests
  (`tests/api/test_history_capture_regression.py`). On save, the
  engine re-validates the submitted artifact against the exact accepted
  public model, canonicalizes the *validated model* (never raw client
  JSON), and verifies the token against that canonical payload — a
  mutated byte, a swapped artifact type (cross-type replay, including a
  hand-forged token with the type label itself changed), a truncated
  token, or a wrong/missing key all fail closed before any database
  write. `VSIGNAL_HISTORY_SIGNING_KEY` (server-only, ≥32 bytes,
  `app/history/config.py`, deliberately not added to the frozen
  `app/config.py`) absent or malformed never affects the underlying
  Analysis/Explanation/Chart Review response (no header is emitted; no
  500; application import/startup still succeeds) — only History save
  degrades to `HISTORY_UNAVAILABLE`.
- **Anonymous browser-scoped isolation — explicitly NOT full auth:** an
  HttpOnly `vsignal_history_session` cookie (32 random bytes,
  base64url, `SameSite=Lax`, `Path=/`, `Secure` in production, a
  documented 180-day lifetime) is owned entirely by the Next.js BFF,
  generated on first use, and never readable by browser JavaScript. The
  BFF forwards its raw value server-to-server only, as
  `X-VSignal-History-Session`; the engine never stores the raw value —
  only a one-way `owner_key = SHA-256(domain_separator ||
  raw_session_bytes)`. Every History query is `owner_key`-scoped; a
  cross-owner and a nonexistent lookup both return an identical `404
  HISTORY_NOT_FOUND`, never revealing whether another owner's id
  exists. **This is not accepted as real account authentication, tenant
  identity, cross-device sync, account recovery, a session revocation
  system, or enterprise tenant security** — A7 must introduce real
  authenticated identity and an anonymous-history claim/migration
  strategy. Product copy states this honestly ("Riwayat ini tersimpan
  untuk browser ini dan belum terhubung ke akun"), never "Akun saya"/
  "Riwayat akun".
- **Append-only history:** `history_entries`/`history_note_revisions`
  (migration `0003_a5_history_journal`, `down_revision =
  "0002_phase7_backtest_runs"`, `0001`/`0002` untouched) each carry a
  `BEFORE UPDATE OR DELETE` trigger mirroring the accepted
  `signal_events` technique — proven via direct SQL `UPDATE`/`DELETE`
  raising a database error, not merely absent repository methods. No
  service function updates or deletes a row; A5 ships no delete/archive
  UI. `payload_json` is `TEXT`, not `JSONB`, preserving the exact
  canonical bytes the capture-token digest was computed over. Retention/
  legal deletion is explicitly documented as A7 policy scope — A5's
  lack of delete is an auditability choice, not a permanent-retention
  claim.
- **Idempotency and concurrency:** History save requires an
  `Idempotency-Key` (UUID); the same key + identical artifact returns
  the existing entry, the same key + a different artifact returns
  `HISTORY_IDEMPOTENCY_CONFLICT`/409, via `INSERT ... ON CONFLICT DO
  NOTHING RETURNING` — proven with five real concurrent threads against
  a real Postgres converging on one durable row. Journal notes use
  optimistic concurrency (`expected_revision`, `SELECT ... FOR UPDATE`
  row-locking, `HISTORY_NOTE_CONFLICT`/409 on staleness, idempotent
  retry returns the same revision) — proven with five concurrent
  writers, exactly one winning revision 1.
- **Historical-guard refinement (scope adaptation, not a research-
  baseline rewrite):** the six historical research guards previously
  froze the whole `services/engine/alembic` directory wholesale —
  correct before any product-track migration existed, but too broad the
  moment A5 legitimately needed `0003_a5_history_journal.py`. Narrowed
  identically across all six guards to exactly the four legacy files
  that existed at every historical baseline
  (`alembic/env.py`/`alembic/script.py.mako`/
  `alembic/versions/0001_phase6_initial.py`/
  `alembic/versions/0002_phase7_backtest_runs.py`) — a mutation to any
  of those four, or to any other frozen engine path, is still detected;
  a brand-new migration file alone is not. All six historical baseline
  SHAs unchanged (`baseline_diagnosis=a6382c16...`,
  `ml_dataset=0fb40e4c...`, `ml_model=1978a2f4...`,
  `ml_economic_target=98da3831...`, `r2_dataset=715d0bc5...`,
  `r2_model=0226a222...`). `tests/test_historical_guard_scope.py`
  grew from 8 to 14 tests proving the refined tuple, the frozen-mutation
  detection, and the new-migration allowance. No research result/
  evidence file changed (verified via empty `git diff` against
  `services/engine/research/phase8/results/`); 2025 predictive-model
  performance remains unconsumed; the 2026 external holdout remains
  untouched.
- **Engine History API:** `POST/GET /api/v1/history`, `GET
  /api/v1/history/{id}`, `POST /api/v1/history/{id}/notes` — no
  `PATCH`/`DELETE`/`PUT`. Bounded streaming JSON reader
  (`MAX_HISTORY_ARTIFACT_BYTES = 1 MiB`, `MAX_HISTORY_NOTE_BODY_BYTES =
  16 KiB`, streaming counter authoritative, mirroring the accepted
  `app/api/chart_upload.py` technique). Keyset pagination only
  (`saved_at DESC, id DESC`, default 20/max 50, opaque cursor encoding
  only `(saved_at, id)`, never owner identity). Detail re-validates the
  stored artifact against its `artifact_type`'s current accepted schema
  on every read, returning a fixed `HISTORY_DATA_INTEGRITY_ERROR` rather
  than partial data on an unexpected mismatch. Ten stable sanitized
  error codes; none ever includes `DATABASE_URL`, the signing key, a
  raw session token, `owner_key`, SQL text, a psycopg exception, a
  stack trace, or a raw HMAC. `/health`/analysis/explanations/chart-
  review never depend on PostgreSQL or signing-key availability — only
  History degrades.
- **Next.js BFF:** `app/api/history/route.ts` (list/save), `app/api/
  history/[id]/route.ts` (detail), `app/api/history/[id]/notes/
  route.ts` (notes) — same-origin only; the browser never calls engine
  History routes directly. `lib/server/historySession.ts` owns the
  cookie end to end; list forwards only the five allowlisted query
  parameters. `HISTORY_BFF_TIMEOUT_MS = 15_000` reuses the accepted D97
  `callEngine()` lifecycle exactly (timeout covers `fetch()` and
  response-body consumption, no alternative fetch helper);
  `EngineFetchResult` gained exactly one new field
  (`captureHeader: string | null`, syntax-checked, the only upstream
  header this mechanism ever surfaces). Bounded body reading mirrors
  `boundedBody.ts`'s technique; `Cache-Control: no-store` on every
  response including error paths.
- **Frontend:** `useAnalysisWorkflow`/`useChartReviewWorkflow` track a
  savable artifact + capture token + idempotency key; a successful
  Explanation replaces the prior Analysis-only savable with the paired
  `{analysis, ai_explanation}` artifact (even when AI status is
  degraded) — mirroring A4's existing `response.analysis`-replaces-the-
  displayed-snapshot invariant, so `Simpan ke Riwayat` after Explanation
  always saves the exact explained pair, never a stale earlier
  snapshot. Any selection change invalidates the previous savable
  artifact and generates a fresh idempotency key; a `saveRequestId` ref
  makes a stale save completion unable to mark a newer artifact as
  saved. Capture tokens live only in React state — never `localStorage`/
  `sessionStorage`/`IndexedDB`/cookies/URL. `Riwayat` navigation
  activated (desktop + mobile); `Scanner — Segera hadir` remains
  disabled. `/history` (list, filters, keyset "Muat lebih banyak") and
  `/history/[id]` (detail) render **only** the persisted artifact —
  proven to make zero calls to `/api/analysis`/`/api/explanations`/
  `/api/chart-review` while open. `ChartReviewResultView` gained an
  optional `historical` flag (hides the meaningless retry action,
  surfaces `image_digest` as audit metadata) without changing its live-
  result rendering. Journal notes render as plain `<textarea>` content
  — never `dangerouslySetInnerHTML` — proven inert against a literal
  `<script>` payload.
- **Scope:** executable changes limited to
  `services/engine/app/history/` (new), `services/engine/app/api/
  history.py`/`history_body.py` (new), `services/engine/app/main.py`
  (router registration), `services/engine/alembic/versions/
  0003_a5_history_journal.py` (new), `services/engine/pyproject.toml`
  (added `app.history` to the package list), the three A3 route files
  (three-line optional header emission each), the six historical guard
  files (identical path-tuple refinement), and `apps/web/`'s BFF/
  contracts/workflow/UI additions. Zero intentional behavior change
  under `services/engine/app/persistence/`, `app/features/`,
  `app/signals/`, `app/risk/`, `app/market_data/`,
  `app/reference_quotes/`, `app/analysis/`, `app/explanations/`,
  `app/chart_review/` (verified via empty `git diff` against the
  starting HEAD). No live Binance/Gemini request anywhere in this task.
- **Verification:** engine `ruff check .` clean; `pytest -q` — **1962
  passed** (was 1864), 0 failed, against a real disposable PostgreSQL 16
  container (`tests/history/` 85 new tests, `tests/api/` 115 total (+9),
  `tests/test_historical_guard_scope.py` 14 total (+6)). Web `pnpm
  lint`/`pnpm typecheck` clean, `pnpm test:run` — **156 passed** (15
  files, was 105), `pnpm build` succeeds with no
  `VSIGNAL_ENGINE_BASE_URL`/`VSIGNAL_HISTORY_SIGNING_KEY` set, `pnpm
  test:e2e` — **15 passed** (was 10, +5 History scenarios plus a mobile-
  nav addition to the existing responsive sweep).
- **Status:** A0-A4 unchanged (`DONE / ACCEPTED`). **A5 (Analysis
  History / Journal) = `REVIEW_PENDING`** — implemented and self-
  hardened in this task, **not accepted**. A6 = `LOCKED / FUTURE`. A7 =
  `LOCKED / FUTURE` — still owns real authentication, account identity,
  cross-device History, an anonymous-history claim/migration strategy,
  session revocation, retention/deletion policy, rate limiting, and
  deployment hardening. Research status unchanged: R2A = `DONE /
  ACCEPTED`; R2B = `DONE / ACCEPTED, NOT_SUPPORTED_FOR_ECONOMIC_RESEARCH`;
  R2C = `LOCKED / DO NOT RUN`; Phase 12B = `LOCKED / DO NOT RUN`; 2025
  MODEL PERFORMANCE = `UNCONSUMED`; 2026 EXTERNAL HOLDOUT = `UNTOUCHED`.
- **Date:** 2026-09-20

### D100 — A5 external-review hardening: history retry and validation boundaries

- **Decision:** a first external review of D99's A5 implementation
  confirmed the Git lineage, CI, and overall architecture as sound, but
  found seven concrete correctness/resilience/contract gaps. All seven
  are fixed in this single consolidated hardening task, self-reviewed
  together, directly on the D99 head
  (`d73d9c1d4f385c2db00ee6e36c625a7f3096e907`). **A5 remains
  `REVIEW_PENDING` — this task makes no acceptance decision.**
- **Finding 1 (BLOCKER) — signing-config vs. capture-token error
  conflation.** `verify_capture_token()` deliberately returns `False`
  for both "signing unavailable" and "token invalid" (a correct, narrow
  contract from D99: it never raises). The bug was at the
  `save_artifact()` call site, which did not distinguish the two before
  raising. Fixed by adding an explicit check —
  `if get_history_signing_key() is None: raise HistoryUnavailable(...)`
  — as the first statement in `save_artifact()`, before the missing-
  token and verification-failure branches, reusing the existing helper
  (no duplicated env parsing). A server misconfiguration now always
  yields `503 HISTORY_UNAVAILABLE`, never `400 INVALID_HISTORY_CAPTURE`,
  even when the client's token was genuinely valid under a previously-
  configured key; a client's own missing/invalid token still yields
  `400` when signing *is* available. Zero DB write on any failure
  branch, proven directly (`_count_history_entries()` unchanged across
  all new failure-path tests). Analysis/Explanation/Chart Review routes
  are unaffected — unmodified in this task.
- **Finding 2 (BLOCKER) — idempotency-key churn on note-save retry.**
  `JournalNote.tsx`'s `handleSave()` called `crypto.randomUUID()` fresh
  on every invocation, so a transport-failure retry of the *same*
  logical edit submitted a *different* idempotency key each time —
  defeating server-side idempotent-replay recognition and risking
  duplicate note revisions or manufactured conflicts under retry. Fixed
  with a `useRef<PendingNoteSave | null>` tracking `{entryId,
  expectedRevision, noteText, idempotencyKey}`; a save reuses the
  pending key only when `entryId`+`expectedRevision`+`noteText` are
  unchanged from the last attempt, and generates a fresh key otherwise
  (draft edited, different entry, or after a prior save resolved/
  conflicted). The ref is cleared on success and on a genuine
  `HISTORY_NOTE_CONFLICT`, so neither ever carries a stale key forward.
- **Finding 3 (BLOCKER) — stale filter state leakage.** The existing
  `requestId` guard in `useHistoryListWorkflow.ts` already prevented a
  stale response's *data* from overwriting a newer filter's state, but
  `setFilters()` itself did not reset `items`/`nextCursor`/
  `loadingMore` synchronously — so old rows, a stale cursor, or a
  load-more button stuck disabled (because the stale in-flight request's
  own `finally` block is guarded by the same `requestId` check and
  therefore never fires) could all leak into a new filter selection,
  regardless of whether the new request succeeded, failed, or was still
  pending. Fixed by having `setFilters()` synchronously call
  `setItems([])`, `setNextCursor(null)`, and `setLoadingMore(false)` —
  in addition to the existing `status`/`errorCode` resets — before
  issuing the new request, independent of what any stale in-flight
  load-more's own cleanup does or doesn't do.
- **Finding 4 (HARDENING) — lenient capture-token MAC decoding.**
  `signing.py` had its own base64url encode/decode pair, more lenient
  than `principal.py`'s existing strict/canonical decoder (it did not
  reject the standard alphabet, padding, or non-canonical re-encodings
  of the same bytes). Extracted the existing correct decoder into a new
  shared module, `app/history/_strict_b64url.py`
  (`b64url_encode`/`strict_b64url_decode`), and switched `signing.py`,
  `cursor.py`, and `principal.py` all to import from it — a single
  source of truth instead of three independent implementations. The
  token format, emitted encoding, and HMAC verification logic are
  unchanged; only malformed/non-canonical *input* is now rejected
  earlier and more strictly.
- **Finding 5 (HARDENING) — cursor timestamp offset normalization.**
  `decode_cursor()` silently normalized any timezone-aware timestamp via
  `.astimezone(UTC)`, so a cursor carrying a non-UTC offset (e.g.
  `+07:00`) was accepted rather than rejected. Fixed with an explicit
  `saved_at.utcoffset() != timedelta(0)` check (in addition to the
  existing naive-timestamp rejection), so only an exact UTC offset (or a
  `Z` suffix, which Python 3.12's `datetime.fromisoformat` treats as
  UTC) is accepted; any other offset is rejected outright, never
  normalized. `decode_cursor()` also now uses the same strict decoder as
  Finding 4. The cursor continues to encode only `(saved_at, id)`.
- **Finding 6 (BOUNDARY HARDENING) — BFF-side Idempotency-Key syntax
  gap.** `app/api/history/route.ts` and `app/api/history/[id]/notes/
  route.ts` previously forwarded the `Idempotency-Key` header to the
  engine unchecked, relying entirely on the engine's own validation. A
  new `lib/server/idempotencyKey.ts` (`isValidIdempotencyKey`) adds a
  syntax-only UUID check *before* any upstream engine `fetch()`,
  returning a sanitized `400 INVALID_HISTORY_ARTIFACT` with zero engine
  calls for a missing/malformed key — defense-in-depth on top of, never
  a replacement for, the engine's own authoritative idempotency
  semantics.
- **Finding 7 (RESILIENCE HARDENING) — non-self-healing session
  cookie.** `lib/server/historySession.ts` previously reused whatever
  `vsignal_history_session` cookie value it found, with no syntax check
  — the reviewer noted the existing unit tests even used a value like
  `"abc123"` as a stand-in "existing session," which the engine's own
  principal parser would reject, meaning a corrupted/tampered/foreign-
  format cookie would stall every subsequent History request with
  `INVALID_HISTORY_SESSION` indefinitely. Fixed by adding
  `isValidHistorySessionCookieValue()` (canonical unpadded base64url,
  exactly 32 decoded bytes) and having `resolveHistorySession()` reuse
  an existing cookie only if it passes that check, otherwise **rotating**
  to a freshly generated valid value (`isNew: true`) — never attempting
  to repair or decode a malformed value into an identity.
- **Tests:** all seven findings ship with dedicated new/updated tests,
  each verified to fail against the pre-fix code (temporarily reverted)
  and pass against the fix, confirming they are meaningful rather than
  vacuous: engine — `tests/history/test_http_api.py` (+3),
  `tests/history/test_service_storage.py` (+4),
  `tests/history/test_signing.py` (+4), `tests/history/test_cursor.py`
  (+7); web — `tests/unit/historyDetailPage.test.tsx` (+3),
  `tests/unit/historyPage.test.tsx` (+4), `tests/unit/bff-history.test.ts`
  (+3 new, 3 existing fixtures corrected from invalid `abc123`/
  `super-secret-raw-value` session values to a genuinely valid one),
  `tests/unit/historySession.test.ts` (new file, 10 tests).
- **Scope:** zero diff against the D99 head for every frozen path —
  `app/persistence/`, `app/features/`, `app/signals/`, `app/risk/`,
  `app/market_data/`, `app/reference_quotes/`, `app/analysis/`,
  `app/explanations/`, `app/chart_review/`, `0001_phase6_initial.py`,
  `0002_phase7_backtest_runs.py`, and the three A3 route files
  (`app/api/analysis.py`/`explanations.py`/`chart_review.py`, untouched
  — no test-only import adjustment was needed). All 22 D99 frozen
  invariants (append-only tables, no raw image/session persistence,
  indistinguishable cross-owner 404, exact response-body preservation,
  anonymous-capability-not-auth, etc.) hold unchanged.
- **Verification:** engine `ruff check .` clean; full `pytest -q` —
  **1980 passed** (was 1962), 0 failed, 33 warnings, against a real
  disposable PostgreSQL 16 container (`tests/history/` 103 total (+18),
  `tests/api/` 115 unchanged, `tests/test_historical_guard_scope.py` 14
  unchanged). Web `pnpm lint`/`pnpm typecheck` clean, `pnpm test:run` —
  **179 passed** (16 files, was 156), `pnpm build` succeeds with no
  `VSIGNAL_ENGINE_BASE_URL`/`VSIGNAL_HISTORY_SIGNING_KEY` set, `pnpm
  test:e2e` — **15 passed** (unchanged). No live Binance/Gemini request
  anywhere in this task.
- **Git:** one consolidated hardening commit directly on
  `d73d9c1d4f385c2db00ee6e36c625a7f3096e907`
  (`fix: harden history retry and validation boundaries`), pushed to
  `origin/main`. CI green on both `engine` and `web` jobs.
- **Status:** A0-A4 unchanged (`DONE / ACCEPTED`). **A5 (Analysis
  History / Journal) = `REVIEW_PENDING`** — implemented (D99) and now
  externally-review-hardened (D100), **still not accepted**. A6 =
  `LOCKED / FUTURE`. A7 = `LOCKED / FUTURE`. Research status unchanged
  from D99: R2A = `DONE / ACCEPTED`; R2B = `DONE / ACCEPTED,
  NOT_SUPPORTED_FOR_ECONOMIC_RESEARCH`; R2C = `LOCKED / DO NOT RUN`;
  Phase 12B = `LOCKED / DO NOT RUN`; 2025 MODEL PERFORMANCE =
  `UNCONSUMED`; 2026 EXTERNAL HOLDOUT = `UNTOUCHED`.
- **Date:** 2026-09-21

### D101 — A5 external-review hardening: history HTTP concurrency and UUID boundary

- **Decision:** a second external review of A5 (after D100) found two
  further concrete gaps, both closed in this single consolidated
  hardening task, directly on the D100 head
  (`734095ff35aeb9f2db88ec637a5b316e185e9c1c`). **A5 remains
  `REVIEW_PENDING` — this task makes no acceptance decision.**
- **Finding A — blocking synchronous DB I/O inside async FastAPI
  routes.** `save_history_entry`/`save_history_note` in
  `app/api/history.py` are `async def` (required for bounded streaming
  request-body consumption via `read_bounded_json`), but after body
  validation they called the synchronous `service.save_artifact`/
  `service.save_note` directly on the route coroutine. Those service
  functions run a synchronous SQLAlchemy/PostgreSQL transaction;
  calling them directly from an `async def` route blocks the single
  event-loop thread for the full duration of that DB work, so a slow
  save, a row-lock wait, or a delayed transaction would stall every
  other concurrent async HTTP request the process was serving — not
  acceptable for a multi-request HTTP boundary. Fixed by offloading
  only the DB call itself through
  `starlette.concurrency.run_in_threadpool` — the same worker-thread
  mechanism FastAPI already uses to execute a plain sync `def` route —
  so `service.save_artifact`/`service.save_note` now run on a worker
  thread while the event loop stays free: `await run_in_threadpool(
  service.save_artifact, ...)` and `await run_in_threadpool(
  service.save_note, ...)`. Request-body streaming, size enforcement,
  session validation, and UUID/header validation all remain on the
  event loop, unchanged. No async-SQLAlchemy migration; no rewrite of
  `app/history`; `GET` list/detail remain plain sync `def` handlers
  (FastAPI's own automatic threadpool dispatch already covered them
  correctly, so they were left untouched).
- **Finding B — BFF History path parameter not validated.**
  `app/api/history/[id]/route.ts` and `app/api/history/[id]/notes/
  route.ts` forwarded an arbitrary client-supplied path `id` straight
  to `callEngine()`. The engine already rejects a malformed id safely,
  but the same-origin BFF should reject it before spending an upstream
  request — mirroring the D100 Finding 6 rationale for `Idempotency-Key`.
  Fixed with a new shared `lib/server/uuid.ts` (`isCanonicalUuid`:
  canonical, unpadded `xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx` hex,
  case-insensitive, not a permissive parser) applied before any
  `callEngine()` call in both routes, returning `404
  HISTORY_NOT_FOUND` with zero upstream fetch for a malformed id —
  the exact code the engine itself would eventually return for an
  unknown id, so a malformed id remains indistinguishable from a
  well-formed-but-unknown one. `lib/server/idempotencyKey.ts` (D100
  Finding 6) now delegates to the same shared helper instead of keeping
  a second, independently-maintained UUID regex.
- **Tests:** both findings ship with dedicated tests, each verified to
  fail against the pre-D101 code and pass against the fix. Finding A:
  a structural proof that `run_in_threadpool` is actually invoked with
  `service.save_artifact`/`service.save_note` (a mock spy wrapping the
  real `run_in_threadpool`, asserting the exact function object was
  passed through it — this fails against the pre-D101 route, which
  never touches `run_in_threadpool` at all); and one deterministic,
  non-sleep-based behavioral concurrency test — a synchronous
  `service.save_artifact` is deliberately blocked mid-flight via a
  `threading.Event`, and an unrelated concurrent `GET
  /api/v1/history` on the same event loop (via `httpx.AsyncClient` +
  `ASGITransport`) is proven to complete promptly; against the pre-D101
  route, the entire request pipeline deadlocks until the blocking call's
  own timeout fires, causing the test to fail
  (`tests/history/test_http_api.py`, +3). Finding B: a malformed/junk
  detail id and a malformed note-path id (with an otherwise-valid
  Idempotency-Key/body) both return `404` with the fetch mock never
  called; a valid canonical UUID (including mixed-case) still forwards
  normally for both routes; all existing D100 `Idempotency-Key` tests
  still pass unmodified (`tests/unit/bff-history.test.ts`, +5).
- **Scope:** zero diff against the D100 head for every frozen path —
  `app/persistence/`, `app/features/`, `app/signals/`, `app/risk/`,
  `app/market_data/`, `app/reference_quotes/`, `app/analysis/`,
  `app/explanations/`, `app/chart_review/`, both frozen Alembic
  migrations, migration `0003_a5_history_journal.py` (no defect found,
  none modified), and the three A3 route files. Executable changes are
  limited to `services/engine/app/api/history.py`,
  `services/engine/tests/history/test_http_api.py`,
  `apps/web/app/api/history/[id]/route.ts`,
  `apps/web/app/api/history/[id]/notes/route.ts`,
  `apps/web/lib/server/uuid.ts` (new), `apps/web/lib/server/
  idempotencyKey.ts` (refactored to delegate), and
  `apps/web/tests/unit/bff-history.test.ts`.
- **Verification:** engine `ruff check .` clean; `pytest -q
  tests/history` — **106 passed** (was 103, +3); `pytest -q tests/api`
  — **115 passed** (unchanged); `pytest -q
  tests/test_historical_guard_scope.py` — **14 passed** (unchanged);
  full `pytest -q` — **1983 passed** (was 1980), 0 failed, 33 warnings,
  against a real disposable PostgreSQL 16 container. Web `pnpm lint`/
  `pnpm typecheck` clean, `pnpm test:run` — **184 passed** (16 files,
  was 179), `pnpm build` succeeds with no `VSIGNAL_ENGINE_BASE_URL`/
  `VSIGNAL_HISTORY_SIGNING_KEY` set, `pnpm test:e2e` — **15 passed**
  (unchanged). No live Binance/Gemini request anywhere in this task.
- **Git:** one consolidated hardening commit directly on
  `734095ff35aeb9f2db88ec637a5b316e185e9c1c`
  (`fix: harden history http concurrency boundary`), pushed to
  `origin/main`. CI green on both `engine` and `web` jobs.
- **Status:** A0-A4 unchanged (`DONE / ACCEPTED`). **A5 (Analysis
  History / Journal) = `REVIEW_PENDING`** — implemented (D99), hardened
  once (D100), and now hardened a second time (D101), **still not
  accepted**. A6 = `LOCKED / FUTURE`. A7 = `LOCKED / FUTURE`. Research
  status unchanged: R2A = `DONE / ACCEPTED`; R2B = `DONE / ACCEPTED,
  NOT_SUPPORTED_FOR_ECONOMIC_RESEARCH`; R2C = `LOCKED / DO NOT RUN`;
  Phase 12B = `LOCKED / DO NOT RUN`; 2025 MODEL PERFORMANCE =
  `UNCONSUMED`; 2026 EXTERNAL HOLDOUT = `UNTOUCHED`.
- **Date:** 2026-09-21

### D102 — A5 Analysis History / Journal accepted; A6 unlocked

- **Decision:** the final external review of A5's implementation
  history has completed with result **PASS** — no remaining P0/P1/P2 A5
  acceptance blocker was found after D101. **A5 (Analysis History /
  Journal) is now `DONE / ACCEPTED`.** This is a docs/status-only
  closeout: no executable, test, migration, or research code changed in
  this task — zero diff under `apps/web/app/`, `apps/web/components/`,
  `apps/web/lib/`, `apps/web/tests/`, `services/engine/app/`,
  `services/engine/tests/`, `services/engine/research/`, and
  `services/engine/alembic/`, verified before commit.
- **Acceptance basis (three-round history, none rewritten):**
  - **D99 implementation** — `d73d9c1d4f385c2db00ee6e36c625a7f3096e907`
    (`feat: add auditable analysis history and journal`): the full A5
    implementation — engine-signed History Capture Tokens, anonymous
    browser-scoped isolation, append-only `history_entries`/
    `history_note_revisions`, idempotent save, optimistic-concurrency
    journal notes, keyset pagination, and the History BFF/UI over
    `apps/web/`.
  - **D100 external-review hardening** —
    `734095ff35aeb9f2db88ec637a5b316e185e9c1c`
    (`fix: harden history retry and validation boundaries`): seven
    findings closed — the signing-unavailable/capture-error 503-vs-400
    distinction; note-save idempotency-key retry reuse instead of a
    fresh key on every attempt; synchronous `items`/`nextCursor`/
    `loadingMore` reset on filter change; a shared strict/canonical
    base64url decoder for both the capture-token MAC and the list
    cursor; exact-UTC cursor timestamp enforcement; BFF-side
    `Idempotency-Key` UUID syntax validation before any upstream fetch;
    and session-cookie rotation (never repair) on a malformed value.
  - **D101 final hardening** —
    `83e3df4c60504799e164aef3155633195a332af5`
    (`fix: harden history http concurrency boundary`): the two
    remaining gaps — `service.save_artifact`/`service.save_note`
    offloaded off the FastAPI event loop via
    `starlette.concurrency.run_in_threadpool` (proven with a
    deterministic `threading.Event`-based concurrency test, not a
    sleep-based one), and the BFF's History path `id` validated as a
    canonical UUID before any upstream engine fetch (`404
    HISTORY_NOT_FOUND`, zero engine calls, for a malformed id).
  - **Exact accepted implementation head:**
    `83e3df4c60504799e164aef3155633195a332af5`.
  - **External review result:** PASS.
- **Accepted product capability:** users can manually save an Analysis
  snapshot, the exact Analysis+AI Explanation paired artifact, or a
  Chart Review result; browse, filter, and cursor-paginate History; open
  historical detail (which replays the persisted artifact verbatim); and
  add/edit journal notes via append-only revisions. Historical detail
  never recomputes Binance candles, `ReferenceQuote`, Technical Bias,
  risk, Gemini Explanation, or Gemini Chart Review.
- **Accepted history fidelity model:** historical records preserve the
  exact accepted public artifact (`ANALYSIS`/`EXPLANATION`/
  `CHART_REVIEW`) produced at save time. A new analysis creates a new
  record; existing historical artifacts are never retroactively
  rewritten when `feature_version`/`strategy_version`/`risk_version`/AI
  provider-model-prompt-schema/reconciliation logic changes. Storage
  remains canonical JSON text + payload digest.
- **Accepted capture-token trust boundary:** a browser cannot fabricate
  arbitrary authoritative Analysis JSON merely by matching a DTO shape.
  `v1.<ARTIFACT_TYPE>.<payload_digest_hex>.<mac_base64url>`, a
  domain-separated HMAC-SHA256 over the canonical serialized artifact,
  server-only signing key with an enforced minimum size and no default;
  absent/malformed signing configuration never breaks an A3 route (the
  capture header is simply omitted) but makes History save fail closed
  as `HISTORY_UNAVAILABLE`/503 (D100 Finding 1); one mutated byte or a
  cross-artifact-type replay fails verification; strict canonical
  unpadded base64url required (D100 Finding 4); constant-time HMAC
  comparison throughout. The capture token is explicitly not
  authentication.
- **Accepted A3 route compatibility:** `GET /api/v1/analysis/{symbol}`,
  `POST /api/v1/explanations/{symbol}`, `POST
  /api/v1/chart-review/{symbol}` remain body-compatible; A5 adds only
  the optional successful-response header `X-VSignal-History-Capture`.
  No accepted A3 response body, AI, or risk semantics were rewritten,
  and missing History signing configuration never fails a valid A3
  response.
- **Accepted anonymous History isolation:** `vsignal_history_session`
  (HttpOnly, `SameSite=Lax`, `Path=/`, `Secure` in production, finite
  lifetime), owned end to end by the BFF, never readable by browser
  JavaScript, forwarded server-to-server only as
  `X-VSignal-History-Session`. The engine stores only
  `SHA-256(domain_separator || session_bytes)` as `owner_key`; the raw
  session is never persisted. A malformed cookie is rotated, never
  repeatedly forwarded (D100 Finding 7). Cross-owner History/detail/note
  access returns an indistinguishable `404 HISTORY_NOT_FOUND`. **This
  anonymous capability is accepted only as browser-scoped History
  isolation — explicitly not full authentication, user accounts, tenant
  identity, cross-device sync, account recovery, session revocation, or
  enterprise authorization.** A7 still owns real identity/auth/session
  design and an anonymous-history claim/migration strategy.
- **Accepted persistence design:** a new sibling `app/history/` package,
  never a repurposing of the frozen Phase 6 `signals`/`signal_events`/
  `generation_runs`/`backtest_runs` schema. Migration
  `0003_a5_history_journal.py` adds `history_entries`/
  `history_note_revisions` only; `0001_phase6_initial.py`/
  `0002_phase7_backtest_runs.py` remain frozen and unchanged.
- **Accepted append-only guarantees:** `UPDATE`/`DELETE` are rejected at
  the database level (trigger-enforced) on both `history_entries` and
  `history_note_revisions`; a mutation always creates a new record/note
  revision instead. A5 does not implement Delete/Clear/Archive History —
  this is not a permanent legal-retention policy; retention/deletion
  policy remains A7 scope.
- **Accepted note concurrency/idempotency:** `expected_revision`
  optimistic concurrency (first revision = 1, a stale
  `expected_revision` yields `HISTORY_NOTE_CONFLICT`/409); retries of
  the same logical mutation reuse the same `Idempotency-Key` (D100
  Finding 2 fixed the frontend regenerating a fresh UUID on every
  attempt, which could turn a successful-but-lost first request into a
  false conflict); the same key with a different payload yields
  `HISTORY_IDEMPOTENCY_CONFLICT`; concurrent writers cannot both create
  the same next revision.
- **Accepted History save idempotency:** same owner + same
  `Idempotency-Key` + same artifact yields the same durable entry; the
  same key with a different artifact yields
  `HISTORY_IDEMPOTENCY_CONFLICT`/409. A second intentional save uses a
  new key and may create a second record — History is not globally
  deduplicated by payload digest.
- **Accepted list/cursor contract:** `symbol`/`timeframe`/
  `artifact_type` filters; keyset (not offset) pagination ordered
  `saved_at DESC, id DESC`; default limit 20, maximum 50. The cursor
  encodes only `saved_at`/`id`, requires bounded length, strict
  canonical base64url (D100 Finding 4/5), exact expected JSON keys,
  exact UTC offset (D100 Finding 5), and a valid UUID. Owner identity is
  applied independently server-side, never taken from the cursor.
- **Accepted request size boundaries:** History artifact save max 1 MiB;
  journal note request max 16 KiB; note text max 4000 Unicode
  characters. Both the engine and the Next BFF enforce these via an
  authoritative streaming counter — `Content-Length` is defense in
  depth only; no arbitrary multi-megabyte request is ever fully
  materialized before the limit is enforced.
- **Accepted History BFF:** same-origin `GET`/`POST /api/history`,
  `GET /api/history/[id]`, `POST /api/history/[id]/notes`. Accepted
  responsibilities: the anonymous HttpOnly session cookie;
  server-to-server session/capture-token forwarding;
  `Idempotency-Key` validation (D100 Finding 6); History-id UUID
  validation (D101 Finding B); Zod response validation; bounded bodies;
  `Cache-Control: no-store`; sanitized upstream failures; the
  15-second D97-compatible complete transport lifecycle timeout. A
  malformed History id or `Idempotency-Key` is rejected as a sanitized
  error before any engine fetch.
- **Accepted HTTP concurrency boundary:** the History save/note routes
  remain `async def` (required for bounded streaming body reads), but
  their synchronous PostgreSQL service calls are offloaded via
  `starlette.concurrency.run_in_threadpool` (D101 Finding A) so a slow
  save can never block the event loop; `GET` list/detail remain plain
  sync `def`, automatically dispatched through FastAPI's own worker
  threadpool. External review verified, via a deterministic blocked-save
  test, that an unrelated concurrent History `GET` still completes
  promptly.
- **Accepted frontend History UX:** `Riwayat` navigation active; manual-
  only `Simpan ke Riwayat` on Analysis and Chart Review (no automatic
  persistence); after a successful AI Explanation, the EXPLANATION
  artifact (the exact `response.analysis` snapshot paired with the AI
  result) becomes the savable artifact, replacing the stale prior
  standalone Analysis token. `/history` (filters, keyset "Muat lebih
  banyak", correct filter-state reset per D100 Finding 3) and
  `/history/[id]` (renders only the stored artifact, zero live
  Analysis/Explanation/Chart Review/Binance/Gemini calls). Journal notes
  render as plain text, never `dangerouslySetInnerHTML`. Chart Review
  History stores `ChartReviewResult` + `image_digest` only — never
  screenshot bytes, base64, a `File` object, or an object URL — and
  preserves the authoritative-snapshot-first rendering hierarchy.
- **Historical research-guard acceptance:** the six historical guards'
  frozen Alembic path was refined (from the whole directory to
  `alembic/env.py`, `alembic/script.py.mako`,
  `0001_phase6_initial.py`, `0002_phase7_backtest_runs.py`) only enough
  to allow the new `0003_a5_history_journal.py` migration —
  `app/persistence/` remains fully frozen, all six baseline SHAs
  unchanged. This is a compatibility refinement, not a research baseline
  rewrite.
- **Final automated evidence:** exact final accepted executable head
  `83e3df4c60504799e164aef3155633195a332af5`; GitHub Actions run
  `35525954221` — `engine` = success, `web` = success. Final engine:
  **1983 passed**, 33 warnings, 0 failed, against a real disposable
  PostgreSQL 16 container. Final web: **184 Vitest passed** (16 files),
  **15 Playwright passed**, lint/typecheck/build all clean. No live
  Binance request. No live Gemini request.
- **Acceptance scope / non-claims:** A5 acceptance proves exact
  historical artifact capture, engine-produced-artifact trust via HMAC
  capture token, browser-scoped anonymous isolation, append-only
  history/notes, idempotent save/retry, optimistic note concurrency,
  cursor pagination, no historical market/AI recomputation, no raw
  screenshot storage, bounded History requests, a same-origin History
  BFF, DB work that no longer blocks the FastAPI event loop, and
  protected historical research baselines. **A5 acceptance does NOT
  prove or implement:** real login/register, user accounts,
  authenticated identity, tenant authorization, cross-device sync,
  anonymous-to-account migration, session revocation, retention/legal
  deletion policy, production rate limiting, production
  deployment/HTTPS, or production load/concurrency capacity/SLOs. Those
  remain A7 or later production-hardening scope.
- **Status:** A0-A5 all `DONE / ACCEPTED`. **A6 (Daily Scanner /
  Watchlist) is now `UNLOCKED / NEXT`** — not yet implemented in this
  task. A7 = `LOCKED / FUTURE`. Research status unchanged: R2A = `DONE /
  ACCEPTED`; R2B = `DONE / ACCEPTED,
  NOT_SUPPORTED_FOR_ECONOMIC_RESEARCH`; R2C = `LOCKED / DO NOT RUN`;
  Phase 12B = `LOCKED / DO NOT RUN`; 2025 MODEL PERFORMANCE =
  `UNCONSUMED`; 2026 EXTERNAL HOLDOUT = `UNTOUCHED`.
- **Date:** 2026-09-21

### D103 — A6 Daily Market Scanner / Watchlist implementation

- **Decision:** implement A6 (Daily Market Scanner / Watchlist) as a
  single combined implementation + self-hardening task directly on A5's
  acceptance (`1d1070b785497506847c6d4a7e098261dfe02bb5`, D102). **A6 =
  `REVIEW_PENDING` — this task makes no acceptance decision.**
- **On-demand design, explicit no-scheduler boundary:** historical
  Phase 14 described a *scheduled* candle-close scanner. A6 v0.1
  deliberately implements only the product scanner capability — an
  **on-demand** scan the user explicitly triggers — adding no cron/
  APScheduler/Celery/Redis/Kafka/background daemon/Next.js or Vercel
  cron config/scanner-publication database table. Background
  scheduling, dedup, rate limiting, monitoring, and provider-quota
  management remain A7 scope; `DailyScannerService` is designed so a
  future A7 scheduler can call it directly without rewriting scanner
  logic.
- **No personalized watchlist:** "Watchlist" means the fixed VSignal
  market universe, never a user-editable saved list — no Add/Remove
  Watchlist, favorite/star persistence, watchlist database/
  `localStorage`, or per-user custom symbol list. Real personalized
  watchlists require identity/persistence semantics intentionally
  outside A6.
- **Fixed four-symbol universe, one timeframe per scan:** exactly
  `BTCUSDT`/`ETHUSDT`/`BNBUSDT`/`SOLUSDT`, an explicit ordered tuple
  (`app.scanner.CANONICAL_SCANNER_UNIVERSE`, never a `frozenset`
  iteration order), each member asserted against
  `app.market_data.symbols.SUPPORTED_SYMBOLS` at import time. The
  public endpoint accepts no `symbols`/`markets`/`universe` parameter.
  Exactly one timeframe (`M15`/`H1`/`H4`) is scanned per request — never
  4×3=12 analyses — keeping network fanout, latency, and UI complexity
  bounded.
- **Exact v0.1 condition enum, no invented thresholds:** four frozen
  conditions only — `TECHNICAL_BIAS_BUY`/`TECHNICAL_BIAS_SELL`/
  `BREAKOUT_HIGH20`/`BREAKDOWN_LOW20` — derived exclusively from facts
  the accepted A3A `DecisionSupportAnalysis` already emits. No new ADX/
  volatility/change-window threshold was invented (e.g. no `ADX >= 20`
  cutoff) merely because such conventions are common; a high-ADX
  condition, a volatility-change condition, and a Technical-Bias-
  transition condition are explicitly **deferred**, not heuristically
  approximated. `RSI14`/`ADX14` are displayed as context only, never a
  match condition. No R2B model output/probability/calibration/research
  ADX bin is used; no research code is imported into `app/scanner`.
  `qualifies = matched_conditions is non-empty` — never a trade-quality
  or recommendation claim; a `NO_TRADE`-biased market can still qualify
  via breakout/breakdown alone without a trade direction being inferred.
  All four canonical markets are always returned, never only qualifying
  ones.
- **No risk/`ReferenceQuote` use, no AI, no DB:** every internal
  `AnalysisHttpService` construction inside a scan uses
  `quote_service=None` — proven by a structural spy test asserting this
  across every one of the four per-scan constructions, so a scan
  performs zero `ReferenceQuote`/Binance-last-trade calls. A6 makes zero
  Gemini/AI provider calls (structural AST-based import guard, mirroring
  A3B1/A3B2's own `test_no_forbidden_imports_in_analysis_api_modules`).
  A6 creates no table, no migration, and has no PostgreSQL/
  `DATABASE_URL` dependency at all — proven with `DATABASE_URL` unset;
  no `app.history`/`app.persistence` import exists in the scanner domain
  or API modules.
- **No A5 artifact/schema modification:** `SCANNER` was not added to
  A5's `HistoryArtifactType`; `history_entries`/
  `history_note_revisions`/`0003_a5_history_journal.py`/capture-token
  format/History signing/the History session cookie are all untouched.
  The `/scanner` page offers no "Simpan ke Riwayat" for scanner results
  — A5 accepts only `ANALYSIS`/`EXPLANATION`/`CHART_REVIEW`, and A6 does
  not quietly extend that accepted contract. Opening `/scanner` makes
  zero requests to `/api/history` and needs no
  `vsignal_history_session` cookie.
- **Partial-failure model, single scan reference time, sequential
  bounded acquisition:** one market's failure degrades only that item to
  `UNAVAILABLE` with a fixed sanitized `unavailable_reason`
  (`MARKET_DATA_UNAVAILABLE`/`INSUFFICIENT_HISTORY`/
  `INVALID_MARKET_DATA`/`SCANNER_ITEM_ERROR`) — never a raw exception,
  provider body, URL, or stack trace — and the whole scan still returns
  `200`; an all-four-unavailable scan is still a valid `200` result with
  no fabricated market value. The injected server clock is called
  exactly once per scan (never once per symbol); every symbol's analysis
  shares that same `scan_reference_time` via a frozen wrapper clock
  passed into each `AnalysisHttpService`. Four symbols are scanned
  **sequentially inside one worker thread** — no async fanout, no
  per-symbol thread pool, no per-symbol provider client.
- **Event-loop offload:** `GET /api/v1/scanner` is `async def`, but the
  whole synchronous `DailyScannerService.scan()` call is offloaded via
  `starlette.concurrency.run_in_threadpool` — exactly like A5 D101's
  `service.save_artifact`/`service.save_note` offload. Proven with both
  a structural spy test (asserting `run_in_threadpool` is invoked with
  exactly `DailyScannerService.scan`) and a deterministic (non-sleep,
  `threading.Event`-based) concurrency test showing an unrelated
  concurrent `/health` request completes in ~15ms while a scan is
  deliberately blocked mid-flight — both verified to fail against a
  route that calls `service.scan()` directly (the unthreaded route
  deadlocks the whole request pipeline for 5+ seconds).
- **Same-origin BFF, manual scanner UI:** `GET /api/scanner` forwards
  only `timeframe` (explicit allowlist, never generic query forwarding)
  after validating it against the same `M15`/`H1`/`H4` contract; a
  `symbols`/`confidence`/`min_score`/`sort`/`provider`/`current_price`
  spoof parameter is silently ignored and proven never forwarded.
  `cache: "no-store"` upstream, `Cache-Control: no-store` to the
  browser; `SCANNER_BFF_TIMEOUT_MS = 60_000` reuses the accepted D97
  `callEngine()` complete fetch+body lifecycle — no alternative fetch
  helper. `/scanner` activates the `Scanner` nav item (desktop +
  mobile); no scan on initial mount; no auto-polling/refresh timer.
  `useScannerWorkflow` mirrors `useAnalysisWorkflow`'s race-safety
  pattern exactly (monotonic request ID + `AbortController`); changing
  timeframe aborts the in-flight request and clears the incompatible
  result, so a stale response can never overwrite a newer one — verified
  to fail when the request-ID guard is removed. All four canonical cards
  always render in canonical order, never sorted by Signal Strength/
  Technical Score/BUY-first/condition count. The mandatory scanner
  disclosure renders unconditionally with every result.
- **Tests:** engine — `tests/scanner/test_engine.py` (15 pure
  condition-evaluation tests) and `tests/api/test_scanner.py` (26
  service/HTTP/structural/concurrency tests), 41 new, fully offline, no
  PostgreSQL dependency. Web — `tests/unit/scanner-contracts.test.ts`
  (14), `tests/unit/bff-scanner.test.ts` (14),
  `tests/unit/scannerPage.test.tsx` (13), plus 5 new scanner-specific
  `copyRegression.test.ts` cases (46 new Vitest tests total) and 6 new
  Playwright scenarios in `tests/e2e/scanner.spec.ts`. No live Binance/
  Gemini request anywhere in this task.
- **Scope:** zero diff against the A5 head for
  `services/engine/app/persistence/`, `app/features/`, `app/signals/`,
  `app/risk/`, `app/market_data/`, `app/reference_quotes/`,
  `app/analysis/`, `app/explanations/`, `app/chart_review/`,
  `app/history/`, `services/engine/alembic/`, and
  `services/engine/research/`. `pyproject.toml` change limited to
  adding `app.scanner` to the package list.
  `tests/test_historical_guard_scope.py` ran unchanged and green — no
  guard scope loosening was required or performed.
- **Verification:** engine `ruff check .` clean; full `pytest -q` —
  **2024 passed** (was 1983), 0 failed, 33 warnings, against a real
  disposable PostgreSQL 16 container. Web `pnpm lint`/`pnpm typecheck`
  clean, `pnpm test:run` — **230 passed** (19 files, was 184), `pnpm
  build` succeeds, `pnpm test:e2e` — **21 passed** (was 15). No live
  Binance/Gemini request anywhere in this task.
- **Git:** one implementation + self-hardening commit directly on
  `1d1070b785497506847c6d4a7e098261dfe02bb5`
  (`feat: add deterministic daily market scanner`), pushed to
  `origin/main`. CI green on both `engine` and `web` jobs.
- **Status:** A0-A5 unchanged (`DONE / ACCEPTED`). **A6 (Daily Market
  Scanner / Watchlist) = `REVIEW_PENDING`** — implemented and
  self-hardened in this task, **not accepted**. A7 = `LOCKED / FUTURE`.
  Research status unchanged: R2A = `DONE / ACCEPTED`; R2B = `DONE /
  ACCEPTED, NOT_SUPPORTED_FOR_ECONOMIC_RESEARCH`; R2C = `LOCKED / DO NOT
  RUN`; Phase 12B = `LOCKED / DO NOT RUN`; 2025 MODEL PERFORMANCE =
  `UNCONSUMED`; 2026 EXTERNAL HOLDOUT = `UNTOUCHED`.
- **Date:** 2026-09-21

### D104 — A6 response-contract and scanner-state UI hardening

- **Decision:** an external review of A6's D103 implementation found
  two remaining gaps, both closed in this single consolidated hardening
  task directly on the D103 head
  (`9c392fde73ad846fa9084e09ab5062069f4af9af`). **A6 remains
  `REVIEW_PENDING` — this task makes no acceptance decision.**
- **Finding 1 — response-contract invariants under-validated.** The
  original scanner response contract required semantic invariants
  (exact universe/order, AVAILABLE/UNAVAILABLE field-presence
  consistency, condition/qualification agreement, exact counts), but
  `services/engine/app/scanner/models.py`'s Pydantic models and
  `apps/web/lib/contracts/scanner.ts`'s Zod schemas only checked
  plausible primitive types — a wrong universe order, a duplicated
  symbol, an `UNAVAILABLE` item carrying stale technical data, a
  `qualifies=True` with empty `matched_conditions`, or an inconsistent
  count would all have been silently accepted. Fixed: `ScannerItem`/
  `DailyScannerResult` now use `@model_validator(mode="after")` to
  mechanically reject every one of these contradictions — `symbol`/
  `timeframe` are now `Literal` types (not bare `str`); an `AVAILABLE`
  item must carry every analysis-derived fact and no
  `unavailable_reason`; an `UNAVAILABLE` item must carry
  `unavailable_reason` and no stale analysis value, matched condition,
  `qualifies=True`, or non-empty `quality_notes`; `matched_conditions`
  must exactly equal the frozen v0.1 mapping in deterministic order and
  `qualifies` must agree with it; `universe`/item order must be exactly
  canonical; every item's `timeframe` must equal the result's own; and
  every summary count must be exactly consistent with `items`. Both
  models are now `extra="forbid"`. This is scanner-owned hardening
  only — no scanner calculation was duplicated or altered, and all 76
  pre-existing scanner service/API/domain tests pass unchanged,
  confirming the real builder already produced valid objects.
  `apps/web/lib/contracts/scanner.ts` mirrors every invariant via Zod
  `.superRefine()`, so a semantically malformed (but structurally valid
  JSON, HTTP 200) upstream scanner response is rejected by the BFF's
  runtime contract and mapped to a sanitized `502
  ENGINE_UPSTREAM_ERROR` — never silently transformed into a valid
  shape, never forwarded to the browser.
- **Finding 2 — breakout/breakdown state not visible.** The original
  market-card contract required AVAILABLE cards to show breakout/
  breakdown state, but `ScannerMarketCard.tsx` only surfaced a `true`
  value indirectly via a matched-condition tag under "Kondisi
  Scanner" — a `false` value simply had no visible representation,
  making "explicitly false" indistinguishable from "not displayed."
  Fixed: every `AVAILABLE` card now also renders explicit "Breakout
  20-bar" / "Breakdown 20-bar" facts (`Terdeteksi`/`Tidak terdeteksi`),
  alongside the unchanged matched-condition tags — so a `true` breakout
  appears both as a raw state fact and, separately, as its
  matched-condition tag, while `false` is now explicitly shown. Factual
  state display only — never "Strong Buy"/"Strong Sell"/bullish-
  bearish/recommendation language, and no trade direction is inferred
  from either value.
- **A6/A7 non-overlap:** this task implemented no scheduler, cron,
  `setInterval`, background task, notification, personalized-watchlist
  table, watchlist add/remove button, scanner persistence, scanner
  History save, scanner capture token, authentication, account
  ownership, rate limiter, cache, or monitoring/deployment
  infrastructure — the hardening ends exactly at the scanner
  contract/UI boundary. A5 History remains closed and untouched.
- **Tests:** every new/modified test verified to fail against the
  pre-D104 code and pass against the fix. Engine —
  `tests/scanner/test_model_invariants.py` (35 new tests: every listed
  `ScannerItem`/`DailyScannerResult` invariant, plus proof a genuinely
  valid object of each shape still constructs). Web —
  `tests/unit/scanner-contracts.test.ts` (+25), `tests/unit/
  bff-scanner.test.ts` (+5, proving semantic corruption → sanitized
  502, universe/order/count/cross-status contradictions all covered),
  `tests/unit/scannerPage.test.tsx` (+4, true/false breakout/breakdown
  rendering including a `NO_TRADE` market, no recommendation wording),
  plus the existing Playwright Scenario 1 extended to assert the
  visible breakout state at browser level.
- **Scope:** zero diff against the D103 head for
  `app/analysis/`, `app/features/`, `app/signals/`, `app/risk/`,
  `app/market_data/`, `app/reference_quotes/`, `app/explanations/`,
  `app/chart_review/`, `app/history/`, `app/persistence/`, `alembic/`,
  and `research/`. `app/api/scanner_service.py` untouched — no scanner
  builder defect was found or needed fixing. Executable changes limited
  to `services/engine/app/scanner/models.py`,
  `services/engine/tests/scanner/test_model_invariants.py` (new),
  `apps/web/lib/contracts/scanner.ts`,
  `apps/web/components/scanner/ScannerMarketCard.tsx`, and the scanner
  test files (`scanner-contracts.test.ts`, `bff-scanner.test.ts`,
  `scannerPage.test.tsx`, `scanner.spec.ts`).
- **Verification:** engine `ruff check .` clean; `pytest -q
  tests/scanner tests/api/test_scanner.py tests/
  test_historical_guard_scope.py` — **90 passed** (41 pre-existing
  scanner service/API + 35 new model-invariant + 14 historical guard,
  all unchanged/green); full `pytest -q` — **2059 passed** (was 2024),
  0 failed, against a real disposable PostgreSQL 16 container. Web
  `pnpm lint`/`pnpm typecheck` clean, `pnpm test:run` — **264 passed**
  (19 files, was 230), `pnpm build` succeeds, `pnpm test:e2e` — **21
  passed** (unchanged, one scenario extended). No live Binance/Gemini
  request anywhere in this task.
- **Git:** one consolidated hardening commit directly on
  `9c392fde73ad846fa9084e09ab5062069f4af9af`
  (`fix: harden scanner response contract`), pushed to `origin/main`.
  CI green on both `engine` and `web` jobs.
- **Status:** A0-A5 unchanged (`DONE / ACCEPTED`). **A6 (Daily Market
  Scanner / Watchlist) = `REVIEW_PENDING`** — implemented (D103) and now
  externally-review-hardened (D104), **still not accepted**. A7 =
  `LOCKED / FUTURE`. Research status unchanged: R2A = `DONE /
  ACCEPTED`; R2B = `DONE / ACCEPTED,
  NOT_SUPPORTED_FOR_ECONOMIC_RESEARCH`; R2C = `LOCKED / DO NOT RUN`;
  Phase 12B = `LOCKED / DO NOT RUN`; 2025 MODEL PERFORMANCE =
  `UNCONSUMED`; 2026 EXTERNAL HOLDOUT = `UNTOUCHED`.
- **Date:** 2026-09-21

### D105 — A6 Daily Market Scanner accepted; A7 unlocked

- **Decision:** the final external review of A6's implementation
  history has completed with result **PASS** — no remaining P0/P1/P2
  A6 acceptance blocker was found after D104. **A6 (Daily Market
  Scanner / Watchlist) is now `DONE / ACCEPTED`.** This is a
  docs/status-only closeout: no executable, test, configuration, or
  research code changed in this task — zero diff under
  `services/engine/app/`, `services/engine/tests/`,
  `services/engine/research/`, `services/engine/alembic/`,
  `apps/web/app/`, `apps/web/components/`, `apps/web/lib/`,
  `apps/web/tests/`, and `.github/`, verified before commit.
- **Acceptance basis (two-round history, none rewritten):**
  - **D103 implementation** —
    `9c392fde73ad846fa9084e09ab5062069f4af9af`
    (`feat: add deterministic daily market scanner`): the full A6
    implementation — new sibling engine package `app.scanner`, the
    `GET /api/v1/scanner`/`GET /api/scanner` HTTP boundary reusing the
    accepted `AnalysisHttpService`, and the `/scanner` frontend.
  - **D104 external-review hardening** —
    `dd9f00bf381466bb40ea6381aeaf001a732db219`
    (`fix: harden scanner response contract`): mechanical
    response-contract semantic invariants at both the engine (Pydantic
    `@model_validator`) and BFF (Zod `.superRefine()`) boundaries, and
    explicit visible "Breakout 20-bar"/"Breakdown 20-bar" state
    (`Terdeteksi`/`Tidak terdeteksi`) on every AVAILABLE market card.
  - **Exact accepted implementation head:**
    `dd9f00bf381466bb40ea6381aeaf001a732db219`.
  - **External review result:** PASS.
- **Accepted A6 product:** the accepted v0.1 capability is specifically
  an **on-demand** deterministic market-condition scanner —
  `GET /api/v1/scanner?timeframe=...` (engine) /
  `GET /api/scanner?timeframe=...` (same-origin BFF) / `/scanner`
  (frontend route) — never a scheduled/background scanner. Supported
  timeframes `M15`/`H1`/`H4`; the fixed canonical universe
  `BTCUSDT`/`ETHUSDT`/`BNBUSDT`/`SOLUSDT` in that exact order; the user
  cannot submit a custom symbol universe.
- **Accepted orchestration:** reuses the accepted `AnalysisHttpService`
  once per canonical symbol — no reimplementation of Binance candle
  acquisition, feature calculation, Technical Bias, Technical Score, or
  Signal Strength. Every scan captures one `scan_reference_time`,
  shared by all four symbols. The scan is sequential and bounded to
  four markets, offloaded through `run_in_threadpool` so it never
  blocks the asyncio event loop. One failed market degrades only that
  item to `UNAVAILABLE`; the whole scan remains a valid `200`; an
  all-`UNAVAILABLE` scan is also valid.
- **No ReferenceQuote/risk/AI:** `quote_service=None` — zero Binance
  last-trade `ReferenceQuote` requests. A6 produces no
  `reference_entry`/stop/TP1-3/Risk Scenario/Gemini Explanation/Chart
  Review/predictive probability/confidence — market-condition scanning
  only.
- **Accepted condition contract:** frozen `daily-scanner-v0.1`; frozen
  conditions `TECHNICAL_BIAS_BUY`/`TECHNICAL_BIAS_SELL`/
  `BREAKOUT_HIGH20`/`BREAKDOWN_LOW20`. `qualifies` means only "at least
  one frozen v0.1 condition matched" — never a recommended/high-
  confidence/profitable/predicted/ranked trade. No weighting/ranking
  layer exists; canonical result order remains
  `BTCUSDT`/`ETHUSDT`/`BNBUSDT`/`SOLUSDT` — the scanner is never
  documented as sorting "best opportunities."
- **Accepted D104 response hardening:** engine `ScannerItem`/
  `DailyScannerResult` and frontend `scannerItemSchema`/
  `dailyScannerResultSchema` mechanically enforce: symbol/timeframe
  restricted to the fixed canonical sets; `AVAILABLE` items carry every
  required technical/market field and no `unavailable_reason`;
  `UNAVAILABLE` items carry `unavailable_reason`, no stale technical
  field, empty `matched_conditions`, `qualifies=False`, and empty
  `quality_notes`; `matched_conditions` exactly agrees with the frozen
  v0.1 mapping and `qualifies` exactly agrees with it; `universe` and
  `items` are exactly the canonical universe in canonical order; every
  item's `timeframe` equals the result's own; `total_markets=4` and
  every count is exactly consistent with `items`; extra fields are
  rejected. A semantically malformed upstream response is rejected by
  the BFF as a sanitized `502 ENGINE_UPSTREAM_ERROR`, never silently
  repaired or forwarded.
- **Validation vs. business-logic distinction:** the accepted scanner
  condition calculation lives exclusively in `app.scanner.engine`,
  orchestrated by `app.api.scanner_service`. D104 did not create a
  second scanner calculation engine — the Pydantic/Zod condition
  mirrors exist only to verify that an already-constructed/transmitted
  scanner artifact is internally consistent; they are never an
  independent Technical Bias calculation or a second recommendation
  engine.
- **Accepted UI semantics:** every `AVAILABLE` card visibly shows
  Technical Bias, Signal Strength (a deterministic rule score, never a
  probability/confidence), RSI14, ADX14, latest closed-candle
  information, relevant quality notes, matched-condition tags, and
  explicit "Breakout 20-bar"/"Breakdown 20-bar" state
  (`Terdeteksi`/`Tidak terdeteksi` for both true and false). No
  recommendation language ("Strong Buy"/"Strong Sell"/"Best Trade"/
  "Bullish Recommendation"/"Bearish Recommendation"/"High Confidence")
  is used anywhere.
- **Accepted same-origin BFF and race safety:** the browser calls only
  `/api/scanner`, never the engine base URL directly; the BFF validates
  timeframe, forwards only accepted input, uses `no-store`, validates
  the response with Zod, sanitizes malformed upstream responses, and
  preserves the accepted D97 complete response-lifecycle timeout. The
  frontend requires an explicit manual trigger (no scan on mount, no
  polling), shows loading/error state, and discards a stale request via
  monotonic request ID + `AbortController` — an old timeframe's result
  can never overwrite a newer scan.
- **Manual-only, no background scanning:** A6 v0.1 executes only after
  explicit user action. It contains no cron, scheduler, APScheduler,
  Celery, Redis worker, Kafka worker, `setInterval` polling, background
  daemon, or notification system — "Daily Scanner" is the product
  feature name; its v0.1 implementation is on-demand only.
- **A5 non-overlap:** A6 does not modify or extend the accepted A5
  History trust boundary. Scanner results are not saved to history, not
  given History capture tokens, not added to `HistoryArtifactType`, and
  not persisted in `history_entries`/`history_note_revisions`; no
  "Simpan ke Riwayat" is offered for scanner results. A5 remains
  unchanged and accepted.
- **A7 non-overlap:** this acceptance does not include login/register,
  real auth/session identity, tenant isolation, personalized user
  watchlists, background scheduled scanner jobs, notification delivery,
  scanner persistence, a distributed queue, Redis, production caching,
  rate limiting, abuse controls, monitoring/metrics, provider SLOs, load
  testing, production deployment, HTTPS configuration, secret rotation,
  or production retention/legal controls. Those remain A7 scope or
  future separately-approved work; none was implemented in this
  closeout.
- **Final automated evidence:** exact final accepted executable head
  `dd9f00bf381466bb40ea6381aeaf001a732db219`; GitHub Actions run
  `35533901803` — `engine` = success, `web` = success. Final engine:
  **2059 passed**, 33 warnings, 0 failed, against a real disposable
  PostgreSQL 16 container (scanner-focused: 50 domain tests, 26 API
  tests, 14 historical-guard tests). Final web: **264 Vitest passed**
  (19 files), **21 Playwright passed**, lint/typecheck/build all clean.
  No live Binance request. No live Gemini request.
- **Acceptance meaning:** A6 acceptance proves a fixed four-market
  on-demand scanner exists, is deterministic, reuses the accepted A3
  analysis, shares one reference time across scan items, degrades
  per-market failure locally, has an explicit/frozen condition mapping,
  mechanically validates response semantics at both engine and BFF
  boundaries, makes breakout/breakdown true/false state visible, adds
  no recommendation/confidence semantics, has a working race-safe
  frontend/BFF, is fully offline-tested, and passes full repository CI.
  **A6 acceptance does NOT prove:** scanner profitability, predictive
  edge, scheduled operation, notification delivery, personalized
  watchlists, production scalability, production reliability/SLOs, or
  authenticated multi-user operation.
- **Status:** A0-A6 all `DONE / ACCEPTED`. **A7 (Production Hardening)
  is now `UNLOCKED / NEXT`** — not yet implemented in this task.
  Research status unchanged: R2A = `DONE / ACCEPTED`; R2B = `DONE /
  ACCEPTED, NOT_SUPPORTED_FOR_ECONOMIC_RESEARCH`; R2C = `LOCKED / DO NOT
  RUN`; Phase 12B = `LOCKED / DO NOT RUN`; 2025 MODEL PERFORMANCE =
  `UNCONSUMED`; 2026 EXTERNAL HOLDOUT = `UNTOUCHED`.
- **Date:** 2026-09-21

### D106 — Supervisor accuracy/trading-mode expansion: product roadmap rebaseline; old A7 resequenced to A13

- **Decision:** a new supervisor requirement arrived only *after* A6 had
  already been accepted (D105) — signal accuracy/win-rate statistics,
  TP/SL outcome statistics, a wider timeframe universe
  (`M1`/`M5`/`M15`/`M30`/`H1`/`H4`/`D1`), a wider trading-style universe
  (Scalping/Day Trading/Swing/Position), multiple strategy families
  (Trend Following/Mean Reversion/Breakout/News/Algo-Quant), and an
  in-app Performance surface. **A0–A6 remain untouched and accepted —
  nothing about their acceptance is revisited or reopened by this
  decision.** Because this new requirement changes the shape of the
  *future* product roadmap, the roadmap is rebaselined **before** any
  A7 executable work begins — this task is documentation/specification
  only, with zero executable/test/config/research diff.
- **Resequencing:** the previously planned but never-implemented
  **"A7 — Production Hardening"** roadmap phase is resequenced to
  **A13**, intact — none of its scope is deleted (see A13 below).
  Historical documents that accurately described "A7 — Production
  Hardening" as the next phase *before* this decision (e.g. `docs/
  ROADMAP.md`'s D105-era prose, and this file's own D96/D97/D98/D102/
  D105 entries) are historical evidence of what was true when written
  and are **not** rewritten to pretend they always used the new
  numbering. Only living/current roadmap and status documents
  (`CURRENT_PHASE.md`, `README.md`, `docs/ROADMAP.md`'s live-status
  rows) are updated to the new sequence.
- **Trading Style and Timeframe are fully independent dimensions
  (mid-task supervisor correction, incorporated before this decision was
  finalized):** the originally-drafted style↔timeframe compatibility
  matrix (a restrictive subset of valid pairs) is **not** the accepted
  A7 contract. The accepted contract is: `TradingStyle`
  (`SCALPING`/`DAY_TRADE`/`SWING`/`POSITION`) and `Timeframe`
  (`M1`/`M5`/`M15`/`M30`/`H1`/`H4`/`D1`) are independent product
  dimensions with **no compatibility matrix** — all 4×7 = 28
  combinations are valid VSignal product inputs (e.g. `SCALPING`+`D1`
  and `POSITION`+`M1` are both valid), never rejected or silently
  normalized for being unconventional under textbook trading
  definitions. VSignal does not claim every combination is a
  universally standard industry definition — it allows every
  combination specifically so its actual historical/forward performance
  can later be measured (A10/A11/A12). The v0.1 invariant where
  `Timeframe` mechanically determines `TradingStyle` is removed in this
  future v0.2 contract (frozen v0.1 runtime behavior itself is
  unchanged — see "Preserved facts" below). Automatic multi-timeframe
  aggregation/context/consensus logic is explicitly **not** frozen by
  A7 — it will be separately designed before A8 implementation so
  performance attribution stays clear; A7 only establishes that every
  style can be analyzed at every supported primary timeframe.
- **New sequence (A7 documentation/specification only; A8–A14 all
  `LOCKED / FUTURE` pending A7's own external review and acceptance):**
  - **A7 — Product Contract Rebaseline: Accuracy, Trading Modes &
    Evidence Semantics.** Documentation/specification only — see
    `docs/A7_SUPERVISOR_ACCURACY_EXPANSION_SPEC.md` for the full
    contract. Defines: the future `M1`/`M5`/`M15`/`M30`/`H1`/`H4`/`D1`
    timeframe universe and its Binance interval mapping; the future
    `TradingStyle` v0.2 enum (`SCALPING`/`DAY_TRADE`/`SWING`/
    `POSITION`) as fully independent from timeframe (no compatibility
    matrix, all 28 combinations valid, never mechanically derived from
    timeframe); the future `StrategyFamily` v0.2 enum (`AUTO`/
    `TREND_FOLLOWING`/`MEAN_REVERSION`/`BREAKOUT`/`NEWS`/
    `SYSTEMATIC_QUANT`) with explicit semantic boundaries (`NEWS`
    requires an authoritative structured event/news provider and must
    degrade explicitly rather than let an LLM invent an event;
    `SYSTEMATIC_QUANT` is deterministic/rules-based only, never
    described as a validated ML model or edge; `AUTO` is a deterministic
    server-owned router, never an LLM-authoritative selector); the
    non-interchangeable `HISTORICAL_SIMULATED`/`FORWARD_OBSERVED`
    evidence classes (an evidence-integrity requirement, not a
    jurisdiction-specific legal-compliance claim); the future immutable
    forward-signal snapshot identity (semantic only — no schema, no
    column types, no migration); target-level (`TP1`/`TP2`/`TP3`)
    outcome semantics (`OPEN`/`TP_HIT`/`SL_HIT`/`EXPIRED`/`AMBIGUOUS`/
    `INSUFFICIENT_DATA`, including that unprovable TP/SL ordering within
    one interval must resolve to `AMBIGUOUS` rather than an invented
    order); the explicitly-named `TP-vs-SL Win Rate` metric (and
    `Resolution Rate`/`Expired Rate`/`Ambiguous Rate`/`Forward Open
    Count`/`Insufficient Data Count`), every one paired with a mandatory
    sample size and never dividing by zero; the confidence-terminology
    boundary (Signal Strength/model confidence/historical win rate/
    forward win rate are never conflated, and a historical win rate is
    never presented as "N% confidence this trade will win"); the
    research-isolation requirement (A10's future historical evaluation
    must not silently consume the still-protected R2C/Phase 12B/2025/
    2026 boundaries, and any reused development-period data must be
    labeled descriptive/simulated, never an independent validation);
    the versioning rule (incompatible future contracts are separately
    versioned, never a silent in-place mutation of `risk-v0.1`/
    `backtest-v0.1` or a reinterpretation of accepted A6 results); the
    future Analyze-page input/result and Performance-page contracts
    (planning only, no frontend change); A5/A6 non-overlap (no
    `HistoryArtifactType` change, no A6 scanner reopening, A6 does not
    yet support the wider timeframe/trading-style/strategy universe);
    and the complete, unabridged preservation of the old A7
    production-hardening scope at A13. Ends `REVIEW_PENDING` — external
    review is required before any A8 work starts.
  - **A8 — Expanded-Timeframe + Trading-Style Engine v2.** Owns: full
    `M1`/`M5`/`M15`/`M30`/`H1`/`H4`/`D1` canonical runtime support;
    `TradingStyle` as an independent, first-class validated domain
    value; support for every style with every timeframe (no
    compatibility matrix); removal of the v0.1 invariant where timeframe
    uniquely determines style; separately-versioned holding-horizon/
    expiry semantics; required versioned risk adaptation; preservation
    of the selected style + selected timeframe as separate authoritative
    fields in analysis identity; dependent market-data/timeframe
    plumbing. Does not own new strategy-family implementations, `AUTO`
    routing, News integration, historical/forward performance
    analytics, forward outcome persistence, the Performance UI, or
    production hardening.
  - **A9 — Multi-Strategy Engine + Deterministic Auto Router.** Owns:
    Trend Following, Mean Reversion, Breakout, the News strategy
    integration contract/runtime, Systematic Quant's rules-based mode,
    deterministic `AUTO` routing, and strategy-specific tests/
    versioning. Does not own the performance dashboard, forward outcome
    tracking, a production scheduler, or final UI analytics.
  - **A10 — Historical Signal Evaluation v2.** Owns: a separately-
    versioned historical evaluation protocol; historical/simulated
    TP/SL outcomes, performance metrics, and breakdown data; explicit
    historical evidence labeling; protected-research-boundary
    discipline. Does not own forward-observed signal tracking, the
    final user-facing Performance UI, or a production scheduler.
  - **A11 — Forward Signal Lifecycle & Outcome Tracking.** Owns:
    immutable generated-signal identity; the forward state lifecycle;
    `TP1`/`TP2`/`TP3` outcome evaluation; `OPEN`/`TP_HIT`/`SL_HIT`/
    `EXPIRED`/`AMBIGUOUS`/`INSUFFICIENT_DATA` semantics; a versioned
    outcome policy; and the persistence semantics required for observed
    outcomes. Does not own the final aggregate analytics UI or the full
    production-hardening infrastructure.
  - **A12 — Performance Analytics + Product UI.** Owns: the analytics
    API/aggregation; `TP-vs-SL Win Rate` and the other required rates;
    required breakdowns (evidence class, symbol, timeframe, trading
    style, strategy family, BUY/SELL, TP1/TP2/TP3, date/time window);
    mandatory sample sizes; historical-vs-forward separation;
    Analyze-page selection enhancements; the Performance page; and
    recent-outcome presentation. Does not own auth/runtime hardening,
    production scheduler resilience, or provider SLOs/circuit breakers.
  - **A13 — Production Hardening & Operational Runtime.** Owns the
    complete, intact old-A7 production-hardening scope — real
    authentication/session identity, tenant/owner isolation,
    personalized watchlists, scheduled/background scanning, notification
    delivery, scanner operational persistence, outcome-evaluator
    production scheduling, caching, production rate limiting, provider
    availability/latency SLOs, metrics/monitoring/observability,
    circuit-breaker evaluation, provider/model fallback evaluation
    (including stable Gemini fallback candidates where applicable),
    Binance/Gemini/provider quota management, concurrency testing,
    load/capacity testing, scheduler reliability, deployment/HTTPS/
    runtime hardening, and production failure recovery — plus
    production operation of the new scanner/outcome capabilities added
    by A8–A12.
  - **A14 — Supervisor UAT / Final Product Acceptance.** Owns end-to-end
    supervisor acceptance, regression verification, evidence that the
    requested supervisor functionality is actually covered, and the
    release-readiness decision. Must not become another
    feature-development bucket.
- **What A7 explicitly does not implement:** new timeframes, new
  strategies, trading-style runtime parameters, `risk-v0.2`,
  `backtest-v0.2`, market-data changes, a News provider, a strategy
  router, database tables, migrations, forward tracking, an outcome
  evaluator, a scheduler, the Performance page, UI changes, auth,
  production hardening, notifications, an ML model, predictive-
  probability calibration, or any profitability claim.
- **Preserved facts (unchanged by this decision):** `risk-v0.1` and
  `backtest-v0.1` remain frozen and reproducible exactly as accepted —
  in particular, the existing `backtest-v0.1` `win_rate` field's meaning
  is not retroactively redefined; the new `TP-vs-SL Win Rate` product
  metric (A12) is an explicitly new name, never a silent reinterpretation
  of the old field. The accepted v0.1 runtime continues to support only
  `M15`/`H1`/`H4`, with style mechanically derived from timeframe
  (`M15`→`SCALPING`, `H1`→`DAY_TRADE`, `H4`→`SWING`) — this frozen v0.1
  behavior is not modified in A7 (the future v0.2 independence of style
  from timeframe is a specification for A8 to later implement, not a
  change to today's runtime). A5 History (`HistoryArtifactType`,
  `history_entries`/`history_note_revisions`) is untouched; A6's Daily
  Market Scanner is not reopened or modified, and does not yet support
  the wider timeframe/trading-style/strategy universe A7 specifies as a
  future contract only.
- **Scope:** docs/status only — zero diff under `services/engine/app/`,
  `services/engine/tests/`, `services/engine/research/`,
  `services/engine/alembic/`, `apps/web/app/`, `apps/web/components/`,
  `apps/web/lib/`, `apps/web/tests/`, and `.github/`. No live Binance
  request. No live Gemini request. No research file touched; no
  previously protected research result was read or consumed for this
  decision.
- **Status:** A0-A6 unchanged (`DONE / ACCEPTED`). **A7 (Product
  Contract Rebaseline: Accuracy, Trading Modes & Evidence Semantics) =
  `REVIEW_PENDING`** — documentation/specification only, **not
  accepted**; external review is required before any A8 executable work
  starts. **A8–A14 = `LOCKED / FUTURE`** pending A7's acceptance.
  Research status unchanged: R2A = `DONE / ACCEPTED`; R2B = `DONE /
  ACCEPTED, NOT_SUPPORTED_FOR_ECONOMIC_RESEARCH`; R2C = `LOCKED / DO NOT
  RUN`; Phase 12B = `LOCKED / DO NOT RUN`; 2025 MODEL PERFORMANCE =
  `UNCONSUMED`; 2026 EXTERNAL HOLDOUT = `UNTOUCHED`.
- **Date:** 2026-09-21

### D107 — A7 external-review hardening: performance evidence contract

- **Decision:** external review of A7's product-contract spec (D106)
  found four contract-hardening findings, all closed in this single
  docs/status-only hardening pass directly on the D106 head
  (`a2a712d0ea4f1009f8f2c27d4366293ccba39088`). **A7 remains
  `REVIEW_PENDING` — this task makes no acceptance decision.** Zero
  executable/test/config/migration/research change.
- **Finding 1 — performance population/coverage.** The D106 spec
  defined `TP-vs-SL Win Rate` correctly but did not define which
  decisions are *eligible* for TP/SL measurement, so a high win rate
  could hide extremely low signal coverage. Hardened
  (`docs/A7_SUPERVISOR_ACCURACY_EXPANSION_SPEC.md` §6.9): `TP-vs-SL`
  metrics apply only to actionable directional signals carrying every
  authoritative field the applicable versioned outcome protocol
  requires; `NO_TRADE` is neither a win nor a loss and never enters a
  `TP-vs-SL` denominator; `UNAVAILABLE`/incomplete/non-outcome-eligible
  analyses are never silently converted into a win or loss. Freezes the
  future population concepts A12 must expose alongside every
  `TP-vs-SL Win Rate`: Analysis/Decision Opportunity Count, Actionable
  Signal Count, `NO_TRADE` Count, Unavailable/Unevaluable Count, and
  Signal Coverage. `HISTORICAL_SIMULATED`/`FORWARD_OBSERVED` are not
  forced onto one universal denominator — A10/A11 each define their own
  evidence-class-specific exact population protocol; A12 only must
  expose enough of both. Does not alter `backtest-v0.1`.
- **Finding 2 — forward-observation dedup/idempotency principle.** The
  D106 immutable signal identity (§6.7) was insufficient alone: a
  retry, duplicate request, UI re-render, or repeated capture of the
  same generated-signal observation could silently inflate sample size
  and skew win/loss statistics. Hardened (§6.7, new "Forward observation
  deduplication / idempotency principle" subsection): forward
  performance observations require a stable dedup/idempotency identity;
  duplicate delivery/capture must not inflate aggregate statistics;
  distinct legitimately-generated signals must remain distinguishable.
  A7 freezes only this semantic requirement — no database column or
  exact dedup key is designed; **A11** owns the exact mechanism.
- **Finding 3 — `FORWARD_OBSERVED` is not executed trading
  performance.** Hardened (§6.6): `FORWARD_OBSERVED` means only that a
  VSignal signal was immutably generated first and later authoritative
  market data was observed to determine its TP/SL/expiry outcome. By
  itself it does not prove an order was placed, the user entered the
  trade, the reference entry was actually filled, spread/slippage
  matched assumptions, liquidity was available, a partial fill did or
  did not occur, fees/funding/execution costs matched any modeled
  value, or that an account realized the shown result. `FORWARD_OBSERVED`
  results must be labeled "forward-observed signal outcome performance"
  (or equivalent) — never "actual trading performance," "real account
  performance," "realized user P&L," or equivalent, unless a future,
  separately-reviewed execution/account integration actually supplies
  that evidence. This is an evidence-integrity clarification, not a
  jurisdiction-specific legal claim; neither evidence class is a
  profitability guarantee.
- **Finding 4 — ambiguous "Multi-Timeframe" phase name.** The D106
  phase title "A8 — Multi-Timeframe + Trading-Style Engine v2" could be
  misread as A8 already owning automatic cross-timeframe consensus,
  which A7 explicitly defers. Renamed everywhere in current living
  roadmap/status documentation created or modified by D106 (this file's
  own D106 entry above, `docs/A7_SUPERVISOR_ACCURACY_EXPANSION_SPEC.md`,
  `docs/ROADMAP.md`, `CURRENT_PHASE.md`, and
  `reviews/OPTION_A_A7_REBASELINE_REVIEW_CHECKLIST.md`) to **"A8 —
  Expanded-Timeframe + Trading-Style Engine v2.”** Meaning: VSignal
  expands its canonical selectable *primary* timeframe universe to
  `M1`/`M5`/`M15`/`M30`/`H1`/`H4`/`D1`; every `TradingStyle` can use
  every primary timeframe; style and primary timeframe are independent;
  A8 does **not** automatically mean one signal combines multiple
  timeframes — true automatic multi-timeframe context/aggregation/
  consensus remains explicitly deferred, to be separately designed and
  reviewed before any implementation. Accepted historical A0–A6
  documents are not retroactively rewritten for this rename — this is a
  correction within D106's own still-`REVIEW_PENDING`, not-yet-accepted
  living contract, not a rewrite of already-accepted history.
- **Scope:** docs/status only — zero diff under
  `services/engine/app/`, `services/engine/tests/`,
  `services/engine/research/`, `services/engine/alembic/`,
  `apps/web/app/`, `apps/web/components/`, `apps/web/lib/`,
  `apps/web/tests/`, and `.github/`. No live Binance request. No live
  Gemini request. No research file touched; no previously protected
  research result read or consumed.
- **Status:** A0-A6 unchanged (`DONE / ACCEPTED`). **A7 (Product
  Contract Rebaseline: Accuracy, Trading Modes & Evidence Semantics) =
  `REVIEW_PENDING`** — hardened in this task, **still not accepted**.
  **A8 (now "Expanded-Timeframe + Trading-Style Engine v2")–A14 =
  `LOCKED / FUTURE`** pending A7's acceptance. Research status
  unchanged: R2A = `DONE / ACCEPTED`; R2B = `DONE / ACCEPTED,
  NOT_SUPPORTED_FOR_ECONOMIC_RESEARCH`; R2C = `LOCKED / DO NOT RUN`;
  Phase 12B = `LOCKED / DO NOT RUN`; 2025 MODEL PERFORMANCE =
  `UNCONSUMED`; 2026 EXTERNAL HOLDOUT = `UNTOUCHED`.
- **Date:** 2026-09-21

### D108 — A7 final acceptance; A8 unlocked

- **Decision:** the final external review of A7's product-contract
  history has completed with result **PASS** — no remaining P0/P1/P2
  A7 contract blocker was found after D107. **A7 (Product Contract
  Rebaseline: Accuracy, Trading Modes & Evidence Semantics) is now
  `DONE / ACCEPTED`.** This is a docs/status-only closeout: no
  executable, test, migration, or research code changed in this task —
  zero diff under `services/engine/app/`, `services/engine/tests/`,
  `services/engine/research/`, `services/engine/alembic/`,
  `apps/web/app/`, `apps/web/components/`, `apps/web/lib/`,
  `apps/web/tests/`, and `.github/`, verified before commit. The
  accepted executable runtime remains exactly the pre-A7 runtime — A7
  itself is, and remains, documentation/specification only.
- **Acceptance basis (two-round history, none rewritten):**
  - **D106 rebaseline** — `a2a712d0ea4f1009f8f2c27d4366293ccba39088`
    (`docs: rebaseline supervisor accuracy expansion`): the A7 product
    contract — future timeframe/trading-style/strategy-family
    dimensions, evidence-class separation, target-level outcome
    semantics, the `TP-vs-SL Win Rate` metric family, and the A8–A14
    roadmap resequencing (old "A7 — Production Hardening" moved intact
    to A13).
  - **D107 external-review hardening** —
    `6a5fc03a5fd2639a706119b33c5fd94ddee89387`
    (`docs: harden A7 performance evidence contract`): performance
    population/coverage semantics, forward-observation dedup/
    idempotency principle, the `FORWARD_OBSERVED`-is-signal-outcome-not-
    executed-trading clarification, and the A8 "Expanded-Timeframe"
    naming correction.
  - **Exact accepted executable/spec head:**
    `6a5fc03a5fd2639a706119b33c5fd94ddee89387`.
  - **External review result:** PASS. CI run `35560096380` on this
    exact head: `engine` = success, `web` = success (both jobs
    completed green — this run is the executable regression evidence
    for this docs-only closeout; no test suite was rerun).
- **Accepted A7 contract (frozen product-level semantics):**
  1. **Independent dimensions** — `TradingStyle`
     (`SCALPING`/`DAY_TRADE`/`SWING`/`POSITION`), `Timeframe`
     (`M1`/`M5`/`M15`/`M30`/`H1`/`H4`/`D1`), and `StrategyFamily`
     (`AUTO`/`TREND_FOLLOWING`/`MEAN_REVERSION`/`BREAKOUT`/`NEWS`/
     `SYSTEMATIC_QUANT`) are three independent product dimensions.
     `TradingStyle` and primary `Timeframe` are fully independent — all
     4×7=28 combinations are valid product inputs, no compatibility
     matrix, never mechanically derived from each other in the future
     v0.2 contract.
  2. **A8 scope** — named exactly "Expanded-Timeframe + Trading-Style
     Engine v2"; expands the selectable *primary* timeframe universe;
     does **not** imply automatic cross-timeframe context/aggregation/
     consensus, which remains separately-designed future work.
  3. **Evidence classes** — `HISTORICAL_SIMULATED` and
     `FORWARD_OBSERVED` are non-interchangeable and must never be
     silently pooled; `FORWARD_OBSERVED` means forward-observed
     **signal outcome** performance, never actual executed-account/
     trading performance.
  4. **Forward target outcomes** —
     `OPEN`/`TP_HIT`/`SL_HIT`/`EXPIRED`/`AMBIGUOUS`/
     `INSUFFICIENT_DATA`, with `TP1`/`TP2`/`TP3` separately measurable.
  5. **Primary supervisor metric** — `TP-vs-SL Win Rate =
     tp_hits / (tp_hits + sl_hits)`; `NO_TRADE`/`OPEN`/`EXPIRED`/
     `AMBIGUOUS`/`INSUFFICIENT_DATA` never silently enter that
     denominator.
  6. **Population context** — future analytics must preserve/expose
     Analysis/Decision Opportunity Count, Actionable Signal Count,
     `NO_TRADE` Count, Unavailable/Unevaluable Count, and Signal
     Coverage, so a high win rate can never hide low signal coverage.
  7. **Sample-size integrity** — every displayed rate requires
     sample-size context.
  8. **Forward measurement integrity** — duplicate request/delivery/
     re-render/retry/capture of the same authoritative generated-signal
     observation must not inflate performance sample size; A11 owns the
     exact dedup/idempotency mechanism.
  9. **Strategy safety boundaries** — `NEWS` requires authoritative
     structured event/news data (an LLM/Gemini may never invent an
     authoritative market event); `SYSTEMATIC_QUANT` initially means
     deterministic/rules-based systematic analysis, not a validated ML
     edge; `AUTO` is deterministic/server-owned (an LLM may explain it
     but is never the authoritative selector).
  10. **Confidence terminology** — Signal Strength, model probability,
      historical win rate, and forward-observed win rate remain
      separated concepts, never conflated.
  11. **Versioning** — `risk-v0.1` and `backtest-v0.1` remain frozen;
      accepted A0–A6 behavior/history remains reproducible and is not
      reinterpreted.
- **Phase roadmap after acceptance:** A0–A7 all `DONE / ACCEPTED`.
  **A8 (Expanded-Timeframe + Trading-Style Engine v2) is now `UNLOCKED
  / NEXT`** — not yet implemented in this task. **A9–A14 remain `LOCKED
  / FUTURE`.**
- **Research isolation preserved exactly:** `R2C = LOCKED / DO NOT
  RUN`; `Phase 12B = LOCKED / DO NOT RUN`; `2025 MODEL PERFORMANCE =
  UNCONSUMED`; `2026 EXTERNAL HOLDOUT = UNTOUCHED`. No protected
  research evidence was read, regenerated, reinterpreted, or consumed
  by D108.
- **Network:** no live Binance request. No live Gemini request. No
  external market/news provider request.
- **Git:** one docs/status-only acceptance-closeout commit directly on
  the D107 head (`6a5fc03a5fd2639a706119b33c5fd94ddee89387`)
  (`docs: accept A7 supervisor accuracy contract`), pushed to
  `origin/main`. D106/D107 commits are not amended or rewritten.
- **Status:** A0-A7 all `DONE / ACCEPTED`. **A8 = `UNLOCKED / NEXT`**
  — not yet implemented in this task. **A9–A14 = `LOCKED / FUTURE`.**
  Research status unchanged: R2A = `DONE / ACCEPTED`; R2B = `DONE /
  ACCEPTED, NOT_SUPPORTED_FOR_ECONOMIC_RESEARCH`; R2C = `LOCKED / DO
  NOT RUN`; Phase 12B = `LOCKED / DO NOT RUN`; 2025 MODEL PERFORMANCE =
  `UNCONSUMED`; 2026 EXTERNAL HOLDOUT = `UNTOUCHED`.
- **Date:** 2026-09-21

## D109 — A8A Expanded-Timeframe + Trading-Style technical design freeze

- **Decision:** freeze the technical design needed to implement A8 —
  "Expanded-Timeframe + Trading-Style Engine v2" — safely, without
  mutating any accepted v0.1 behavior, without breaking the historical
  research guards, without reopening A0–A7, without accidentally
  expanding A6 Scanner, and without mixing A8 scope with A9
  (strategy-family/`AUTO` router) or A12 (frontend/Performance UI)
  scope. This is documentation/architecture only — zero executable/
  test/migration/research change. See
  `docs/A8_EXPANDED_TIMEFRAME_TRADING_STYLE_DESIGN.md` for the full
  design and `reviews/OPTION_A_A8A_DESIGN_REVIEW_CHECKLIST.md` for the
  review checklist.
- **Starting state:** clean working tree, HEAD exactly
  `f4a09d9290e2ac0f1025ba35cc39310142bc3965` (D108 — A7 `DONE /
  ACCEPTED`, A8 `UNLOCKED / NEXT`) before any edit.
- **Repository-safety architecture decision:** the historical research
  guard (`services/engine/research/r2_model/verify.py`,
  `_FROZEN_LEGACY_PRODUCTION_PATHS`) freezes `app/market_data`,
  `app/features`, `app/signals`, `app/risk`, `app/backtest`,
  `app/config.py`, `app/persistence`, two narrow `app/api/` files, and
  four alembic files. A8 must not solve its requirements by editing any
  of those. The design freezes A8's implementation into a new,
  separately versioned, additive sibling package,
  `services/engine/app/trading_modes/` — outside every frozen path,
  consistent with the precedent the guard's own A3B refinement note
  already established for `app/explanations/`. The future package may
  reuse stable legacy primitives by import (`Candle`,
  `BinanceSpotProvider`, parsing/validation helpers, indicator
  primitives, stable error primitives) without mutating them. No
  historical baseline SHA or frozen-path list was moved or weakened.
- **Frozen future v2 canonical domain:**
  - `TradingStyle` unchanged from A7: `SCALPING`/`DAY_TRADE`/`SWING`/
    `POSITION`.
  - Expanded primary `Timeframe` → Binance interval → seconds: `M1`→
    `1m`→60; `M5`→`5m`→300; `M15`→`15m`→900; `M30`→`30m`→1800; `H1`→
    `1h`→3600; `H4`→`4h`→14400; `D1`→`1d`→86400.
  - Symbols remain exactly `BTCUSDT`/`ETHUSDT`/`BNBUSDT`/`SOLUSDT` — no
    symbol-universe expansion in A8.
  - All 28 Style/Timeframe combinations remain valid; none may be
    rejected/normalized solely for being unconventional.
- **Binance acquisition facts recorded:** `GET /api/v3/klines` supports
  all seven intervals; 1000-kline page cap; the accepted
  `BinanceSpotProvider` already paginates chronologically and is reused
  unmodified; UTC candles only, no configurable timezone; no second
  exchange/provider.
- **Feature history / warm-up fix:** `features-v0.1`'s
  `return_24h_equivalent` (in `READINESS_FIELDS`) requires more closed
  history on shorter timeframes than the accepted v1
  `ANALYSIS_HISTORY_BARS = 140` (+5 margin) provides. Frozen future v2
  rule: `required_closed_history_bars(timeframe) = max(140,
  bars_per_24h(timeframe) + 1)`, with the same +5 margin-bar concept.
  Frozen targets: `M1=1441`, `M5=289`, `M15=140`, `M30=140`, `H1=140`,
  `H4=140`, `D1=140`. A8 must not drop `return_24h_equivalent`,
  manufacture missing history, or silently mark a non-ready row ready.
- **Frozen version identities:** `FEATURE_VERSION_V2 = "features-v0.2"`;
  `BASELINE_STRATEGY_VERSION_V2 = "trend-baseline-v0.2"`;
  `RISK_VERSION_V2 = "risk-v0.2"`; `DECISION_SUPPORT_ANALYSIS_VERSION_V2
  = "decision-support-analysis-v0.2"`. `trend-baseline-v0.2` is
  explicitly a v0.1 compatibility port, **not** an A9 `StrategyFamily`
  implementation — A8 must not add `TREND_FOLLOWING`/
  `MEAN_REVERSION`/`BREAKOUT`/`NEWS`/`SYSTEMATIC_QUANT`/`AUTO` as
  selectable strategies.
- **Feature v2 / baseline signal v2 semantics:** `features-v0.2` and
  `trend-baseline-v0.2` must preserve the exact formulas/scoring logic
  of `features-v0.1`/`trend-baseline-v0.1` — only the timeframe domain
  and version identity change. Required future parity tests (A8B for
  features, A8C for the baseline signal) must prove field-for-field
  equality against v0.1 on equivalent `M15`/`H1`/`H4` inputs. No
  retuning, no new/deleted indicator or rule, no ML, no Gemini.
- **Risk v0.2 — style-independent from timeframe:** `risk-v0.1` remains
  frozen; `risk-v0.2` keeps the accepted risk geometry (0.25/1.25/3.0
  ATR; TP1/TP2/TP3 = 2R/3R/4R) with no retuning. `TradingStyle` becomes
  an explicit authoritative v0.2 input, never derived from `Timeframe`.
  Frozen VSignal v0.2 operational holding horizons (product policy, not
  a universal industry definition): `SCALPING = 3h`, `DAY_TRADE = 12h`,
  `SWING = 5d`, `POSITION = 30d` — the first three preserve the exact
  effective durations of `risk-v0.1`'s accepted `M15`+`SCALPING`
  (12×15m=3h), `H1`+`DAY_TRADE` (12×1h=12h), and `H4`+`SWING`
  (30×4h=5d) mappings; `POSITION` has no v0.1 predecessor. v0.2 expiry
  is based on `TradingStyle` absolute duration, not a compatibility
  matrix (e.g. `SCALPING`+`D1` and `POSITION`+`M1` both remain valid).
  Frozen formula: `expires_at = analysis_candle.close_time +
  trading_style_horizon_duration`. `horizon_bars` is not reused as the
  v0.2 authoritative identity; a new field (working name
  `holding_horizon_seconds`) plus `expires_at` are frozen as the public
  v0.2 fields, final naming deferred to A8C.
- **Analysis v2 HTTP boundary:** the accepted `GET
  /api/v1/analysis/{symbol}` is not mutated and remains v0.1. A new `GET
  /api/v2/analysis/{symbol}` is frozen, requiring `symbol`/`timeframe`/
  `trading_style` (no `strategy` parameter — that is A9), preserving the
  same authoritative-response / no-client-trusted-fact discipline as
  the accepted v1 route.
- **v1 coexistence / non-overlap:** A1 Explanation v0.1, A2 Chart
  Review v0.1, A3 `/api/v1/analysis`, A5 History, A6 Scanner, and
  `backtest-v0.1` all remain exactly as accepted. A6 Scanner
  specifically stays `M15`/`H1`/`H4` only, with no `TradingStyle` and no
  routing through analysis-v0.2.
- **Frontend boundary:** no user-facing frontend selection change in
  A8 — A12 owns Analyze-page selection enhancements and Performance UI.
  `apps/web/lib/product/constants.ts`'s `SUPPORTED_TIMEFRAMES`
  (`M15`/`H1`/`H4`) and `TIMEFRAME_STYLE_LABEL` are unchanged.
- **A8B/A8C ownership boundaries frozen** (A8 is not `DONE` until both
  are externally accepted): **A8B — Expanded-Timeframe Foundation**
  owns the new `app/trading_modes/` package foundation, expanded
  timeframe/style domain constants, v2 acquisition orchestration,
  dynamic history requirement, `features-v0.2`, offline tests, and
  v0.1 feature parity proof — it does not own `risk-v0.2`,
  analysis-v0.2's HTTP route, strategy families, or frontend. **A8C —
  Trading-Style Risk + Analysis v2** owns `trend-baseline-v0.2`,
  `risk-v0.2`, independent `TradingStyle` horizon semantics,
  `decision-support-analysis-v0.2`, `GET /api/v2/analysis/{symbol}`,
  server-side authoritative style/timeframe validation, and API tests —
  it does not own A9 strategies/`AUTO`, Scanner expansion, Gemini v2
  integration, History v2, historical backtest v2, forward outcome
  tracking, Performance frontend, or auth/production hardening.
- **Research isolation preserved exactly:** `R2C = LOCKED / DO NOT
  RUN`; `Phase 12B = LOCKED / DO NOT RUN`; `2025 MODEL PERFORMANCE =
  UNCONSUMED`; `2026 EXTERNAL HOLDOUT = UNTOUCHED`. No protected
  research evidence was read, regenerated, reinterpreted, or consumed.
  No historical guard baseline SHA moved.
- **Network:** no live Binance request. No live Gemini request. No
  external market/news provider request.
- **Documents:** created
  `docs/A8_EXPANDED_TIMEFRAME_TRADING_STYLE_DESIGN.md`,
  `reviews/OPTION_A_A8A_DESIGN_REVIEW_CHECKLIST.md`, and
  `prompts/OPTION_A_A8A_TECHNICAL_DESIGN_PROMPT.md` (this task's own
  prompt, saved verbatim); appended this D109 entry to
  `docs/DECISIONS.md`; updated only living status in
  `CURRENT_PHASE.md` and `docs/ROADMAP.md`. D106/D107/D108 and all
  accepted A0–A7 history are not rewritten.
- **Status:** A0–A7 all `DONE / ACCEPTED`. **A8 = `ACTIVE`. A8A =
  `REVIEW_PENDING`** (not accepted by this task). **A8B = `LOCKED`
  pending A8A acceptance. A8C = `LOCKED` pending A8B acceptance. A9–A14
  = `LOCKED / FUTURE`.** No A8B/A8C runtime implementation was started.
- **Date:** 2026-09-21

## D110 — A8A external-review hardening

- **Decision:** harden the D109 A8A technical design freeze on six
  external-review findings, all closed in one consolidated docs/
  design-only pass. D109 remains authoritative except where explicitly
  hardened here; A8A is still not accepted by this task. Zero
  executable/test/migration/research change. See
  `docs/A8_EXPANDED_TIMEFRAME_TRADING_STYLE_DESIGN.md`'s own D110
  annotations and `reviews/OPTION_A_A8A_DESIGN_REVIEW_CHECKLIST.md`'s
  "D110 external-review hardening" section for full detail.
- **Starting state:** clean working tree, HEAD exactly
  `d0d9956148a9e2357184df084d2edd8a0038a4dc` (D109 — A8A `REVIEW_PENDING`)
  before any edit.
- **Finding 1 — A8B package/distribution ownership.**
  `services/engine/pyproject.toml` uses an explicit
  `[tool.setuptools] packages` list, not automatic discovery, so the
  future `app/trading_modes/` package would not be picked up merely by
  existing on disk. A8B now explicitly owns registering
  `app.trading_modes` (and any nested subpackage) in that existing list,
  plus an offline packaging/import regression proving it imports in the
  same installed execution model the engine uses. This is in scope for
  A8B (not A8A, which remains docs-only) because `pyproject.toml` is not
  part of `_FROZEN_LEGACY_PRODUCTION_PATHS`. A8B may not broaden this
  into a repository-wide packaging cleanup or reorganize any other
  accepted package's configuration. `pyproject.toml` itself is unchanged
  by D110 (verified via `git diff --stat`).
- **Finding 2 — authoritative reference entry for analysis v2.** A8C
  must reuse the accepted `app.reference_quotes.ReferenceQuoteService`/
  Binance Spot reference-quote provider as the sole authoritative
  reference-entry source for `risk-v0.2` — the same trust principle as
  v1: the client never supplies an entry price, `candle.close` is never
  substituted, and AI/Gemini/image extraction can never create the
  authoritative entry. An unusable quote degrades only the risk scenario
  to the v2 equivalent of `UNAVAILABLE_NO_REFERENCE_ENTRY`; deterministic
  technical analysis v2 still succeeds. A8 does not redesign the
  reference-quote provider or add another price provider.
- **Finding 3 — version-provenance field names.** The v2 provenance
  structure keeps the exact accepted vocabulary —
  `contract_version`/`feature_version`/`strategy_version`/`risk_version`
  — never a new `baseline_strategy_version` field. For A8:
  `contract_version = "decision-support-analysis-v0.2"`,
  `feature_version = "features-v0.2"`,
  `strategy_version = "trend-baseline-v0.2"`,
  `risk_version = "risk-v0.2"`. `trend-baseline-v0.2` remains only the
  A8 baseline compatibility evaluator; A9 may later extend the
  strategy-family dimension under its own contract without an A8 field
  rename.
- **Finding 4 — mechanical risk-v0.2 parity.** For the three original
  canonical pairs (`M15`+`SCALPING`, `H1`+`DAY_TRADE`, `H4`+`SWING`),
  given equivalent `SignalDecision`/`FeatureRow`/analysis `Candle`/
  reference-entry inputs, `risk-v0.2` must match `risk-v0.1` exactly on:
  candidate direction, final direction, entry, ATR used, structure
  reference/stop, minimum stop, risk distance, max allowed risk
  distance, stop, TP1/TP2/TP3 price+R, rejection/no-trade reason
  semantics, and `expires_at`. Only version/style-input/horizon-field
  differences are allowed. A8C must contain explicit parity tests. This
  does not extend to unconventional combinations with no v0.1 equivalent
  (e.g. `SCALPING`+`D1`).
- **Finding 5 — v2 horizon field names frozen now.** No longer a
  "working name" deferred to A8C. Frozen exactly: `trading_style:
  TradingStyle`, `holding_horizon_seconds: int | None`, `expires_at:
  datetime | None`; `expires_at = analysis_candle.close_time +
  holding_horizon_seconds`; both may be `None` for `NO_TRADE`.
  `horizon_bars` remains not a v2 field. Frozen duration values in
  seconds: `SCALPING = 10800`, `DAY_TRADE = 43200`, `SWING = 432000`,
  `POSITION = 2592000`. No compatibility matrix introduced; all 28
  Style/Timeframe combinations remain valid.
- **Finding 6 — v2 API integration boundary.** A8C creates a new sibling
  v2 route/service module (no mandated exact filename) registered via
  `app/main.py`, without editing `app/api/analysis.py`/
  `app/api/analysis_service.py` or the historical-guard-frozen
  `app/api/__init__.py`/`app/api/market_data.py`, and without modifying
  `GET /api/v1/analysis/{symbol}`. The new route remains exactly `GET
  /api/v2/analysis/{symbol}` with `symbol`/`timeframe`/`trading_style`.
  A8C tests must prove the existing v1 route's accepted `M15`/`H1`/`H4`
  behavior is unchanged.
- **Mechanical validation:** zero diff under `services/engine/app/`,
  `services/engine/tests/`, `services/engine/research/`,
  `services/engine/alembic/`, `apps/web/`, and `.github/`;
  `services/engine/pyproject.toml` itself unchanged in D110 (verified —
  A8B, not A8A, owns the eventual packaging edit).
- **Research isolation preserved exactly:** `R2C = LOCKED / DO NOT
  RUN`; `Phase 12B = LOCKED / DO NOT RUN`; `2025 MODEL PERFORMANCE =
  UNCONSUMED`; `2026 EXTERNAL HOLDOUT = UNTOUCHED`. No protected
  research evidence was read, regenerated, reinterpreted, or consumed.
  No historical guard baseline SHA moved.
- **Network:** no live Binance request. No live Gemini request. No
  external market/news provider request.
- **Documents:** hardened
  `docs/A8_EXPANDED_TIMEFRAME_TRADING_STYLE_DESIGN.md` and
  `reviews/OPTION_A_A8A_DESIGN_REVIEW_CHECKLIST.md` in place; created
  `prompts/OPTION_A_A8A_EXTERNAL_REVIEW_HARDENING_PROMPT.md` (this
  task's own prompt, saved verbatim); appended this D110 entry to
  `docs/DECISIONS.md`; updated only living status in `CURRENT_PHASE.md`/
  `docs/ROADMAP.md` as needed. The original D109 prompt
  (`prompts/OPTION_A_A8A_TECHNICAL_DESIGN_PROMPT.md`) is not modified;
  D106–D109 and all accepted A0–A7 history are not rewritten.
- **Status:** A0–A7 all `DONE / ACCEPTED`. **A8 = `ACTIVE`. A8A =
  `REVIEW_PENDING`** (not accepted by this task). **A8B = `LOCKED`
  pending A8A acceptance. A8C = `LOCKED` pending A8B acceptance. A9–A14
  = `LOCKED / FUTURE`.** No A8B/A8C runtime implementation was started.
- **Date:** 2026-09-21

## D111 — A8A final acceptance / A8B unlocked

- **Decision:** final external review of the A8A technical design
  (D109 design freeze, D110 external-review hardening) returned PASS
  with no remaining P0/P1/P2 blocker. Accept A8A on that evidence and
  unlock **A8B — Expanded-Timeframe Foundation** as `UNLOCKED / NEXT`.
  This is a docs/status-only closeout — zero executable/test/migration/
  research/pyproject change. The accepted runtime remains exactly the
  pre-A8 runtime: A8A itself is documentation/architecture only. See
  `docs/A8_EXPANDED_TIMEFRAME_TRADING_STYLE_DESIGN.md` for the full
  accepted design and `reviews/OPTION_A_A8A_DESIGN_REVIEW_CHECKLIST.md`
  for the closed checklist.
- **CI re-check history:** a first check of CI run `35562890238` for
  head `e61aa38bbcab23bcf8eaf3727ed16a80789b6001` found `web = success`
  but `engine = in_progress` — the task stopped, made no edit, and
  reported status only, per the hard-gate instruction. A second check
  of the same run found `web = success` and `engine = success` (overall
  conclusion `success`), so the closeout proceeded.
- **Starting state:** clean working tree, HEAD exactly
  `e61aa38bbcab23bcf8eaf3727ed16a80789b6001` (D110 — A8A
  `REVIEW_PENDING`, hardened) before any edit.
- **Acceptance basis:** D109 design freeze
  (`d0d9956148a9e2357184df084d2edd8a0038a4dc`) + D110 external-review
  hardening (`e61aa38bbcab23bcf8eaf3727ed16a80789b6001`, six findings
  closed) + external final review PASS + CI run `35562890238` green on
  both `engine` and `web` for the accepted head
  `e61aa38bbcab23bcf8eaf3727ed16a80789b6001`.
- **Accepted A8A contract (frozen technical design), recorded here per
  the closeout prompt's own structure:**
  1. **Architecture** — future A8 runtime lives in the new sibling
     package `services/engine/app/trading_modes/`; accepted legacy
     `app/market_data`/`app/features`/`app/signals`/`app/risk`/
     `app/backtest` are not mutated; A8B owns registering
     `app.trading_modes` (and any subpackages) in the engine's existing
     setuptools package configuration.
  2. **Canonical v2 universe** — Timeframes `M1`/`M5`/`M15`/`M30`/`H1`/
     `H4`/`D1`; `TradingStyle` `SCALPING`/`DAY_TRADE`/`SWING`/
     `POSITION`; all 28 Style×Timeframe combinations valid, no
     compatibility matrix; symbols remain exactly `BTCUSDT`/`ETHUSDT`/
     `BNBUSDT`/`SOLUSDT`.
  3. **History acquisition** — `required_closed_history_bars(timeframe)
     = max(140, bars_per_24h(timeframe) + 1)`; targets `M1=1441`,
     `M5=289`, `M15=140`, `M30=140`, `H1=140`, `H4=140`, `D1=140`; a v2
     acquisition layer may request the accepted +5 margin-bar concept.
  4. **Version identities** — `feature_version = "features-v0.2"`,
     `strategy_version = "trend-baseline-v0.2"`, `risk_version =
     "risk-v0.2"`, `contract_version =
     "decision-support-analysis-v0.2"`; no public
     `baseline_strategy_version` field is introduced.
  5. **Feature/signal compatibility** — `features-v0.2` preserves v0.1
     feature formulas/field meanings; `trend-baseline-v0.2` is only the
     compatibility port of the accepted baseline scoring logic; no
     strategy-family implementation exists in A8; parity evidence is
     required on the original `M15`/`H1`/`H4` domain.
  6. **Risk v0.2** — risk geometry unchanged (0.25/1.25/3.0 ATR;
     TP1/TP2/TP3 = 2R/3R/4R); `TradingStyle` explicit and independent
     from `Timeframe`; frozen horizons in seconds — `SCALPING=10800`,
     `DAY_TRADE=43200`, `SWING=432000`, `POSITION=2592000`; frozen v2
     fields `trading_style`/`holding_horizon_seconds`/`expires_at`;
     `horizon_bars` is not the v2 authoritative horizon identity;
     canonical risk parity mechanically tested for
     `M15`+`SCALPING`/`H1`+`DAY_TRADE`/`H4`+`SWING`, including exact
     `expires_at` parity.
  7. **Authoritative reference entry** — A8C reuses the accepted
     server-owned `app.reference_quotes.ReferenceQuoteService`; the
     client/`candle.close`/Gemini/AI/chart-image extraction never
     supply the authoritative entry; an unusable quote degrades only
     the risk scenario to the v2 equivalent of
     `UNAVAILABLE_NO_REFERENCE_ENTRY`, with no fabricated entry/SL/TP.
  8. **Analysis v2 HTTP boundary** — new route `GET
     /api/v2/analysis/{symbol}` with `symbol`/`timeframe`/
     `trading_style` inputs, no `strategy` parameter, implemented as a
     new sibling route/service surface registered through
     `app/main.py`; `GET /api/v1/analysis/{symbol}` and the historical-
     guard-frozen `app/api/__init__.py`/`app/api/market_data.py` are not
     modified.
  9. **Explicit non-scope** — A8 does not implement strategy families,
     `AUTO` routing, Scanner v2 expansion, Gemini v2 integration,
     History v2, `backtest-v0.2`, forward outcome tracking, Performance
     UI, frontend Style/expanded-TF controls, or auth/production
     hardening.
- **Accepted implementation slices:** **A8B — Expanded-Timeframe
  Foundation** owns the `app/trading_modes` package foundation and its
  package registration, the expanded Timeframe/TradingStyle domain, v2
  Binance acquisition orchestration, the dynamic history-window
  requirement, `features-v0.2`, `M15`/`H1`/`H4` feature parity tests,
  and an offline packaging/import regression — it does not own
  `risk-v0.2` or HTTP analysis v2. **A8C — Trading-Style Risk +
  Analysis v2** owns the `trend-baseline-v0.2` compatibility evaluator,
  `risk-v0.2`, the `TradingStyle` horizon contract, canonical risk
  parity, the accepted `ReferenceQuote` reuse, `decision-support-
  analysis-v0.2`, `GET /api/v2/analysis/{symbol}`, and v1 regression
  proof. A8 is not `DONE` until A8B and A8C are separately implemented,
  reviewed, and accepted.
- **Phase roadmap after acceptance:** A0–A7 all `DONE / ACCEPTED`. **A8A
  = `DONE / ACCEPTED`. A8B = `UNLOCKED / NEXT`** — not yet implemented
  in this task. **A8C = `LOCKED`** pending A8B's own acceptance. **A9–
  A14 remain `LOCKED / FUTURE`.**
- **Research isolation preserved exactly:** `R2C = LOCKED / DO NOT
  RUN`; `Phase 12B = LOCKED / DO NOT RUN`; `2025 MODEL PERFORMANCE =
  UNCONSUMED`; `2026 EXTERNAL HOLDOUT = UNTOUCHED`. No protected
  research evidence was read, regenerated, reinterpreted, or consumed
  by D111.
- **Network:** no live Binance request. No live Gemini request. No
  external market/news provider request.
- **Mechanical validation:** zero diff under `services/engine/app/`,
  `services/engine/tests/`, `services/engine/research/`,
  `services/engine/alembic/`, `services/engine/pyproject.toml`,
  `apps/web/`, and `.github/`.
- **Git:** one docs/status-only acceptance-closeout commit directly on
  the D110 head (`e61aa38bbcab23bcf8eaf3727ed16a80789b6001`)
  (`docs: accept A8 technical design`), pushed to `origin/main`.
  D109/D110 commits are not amended or rewritten.
- **Status:** A0-A7 all `DONE / ACCEPTED`. **A8A = `DONE / ACCEPTED`.
  A8B = `UNLOCKED / NEXT`** — not yet implemented in this task. **A8C =
  `LOCKED`. A9–A14 = `LOCKED / FUTURE`.** Research status unchanged:
  R2C = `LOCKED / DO NOT RUN`; Phase 12B = `LOCKED / DO NOT RUN`; 2025
  MODEL PERFORMANCE = `UNCONSUMED`; 2026 EXTERNAL HOLDOUT =
  `UNTOUCHED`.
- **Date:** 2026-09-21

## D112 — A8B Expanded-Timeframe Foundation implementation

- **Decision:** implement exactly A8B of the accepted A8A technical
  design (`docs/A8_EXPANDED_TIMEFRAME_TRADING_STYLE_DESIGN.md`) — the
  new sibling package `services/engine/app/trading_modes/`, the expanded
  seven-timeframe canonical domain, `TradingStyle`, v2 Binance history
  acquisition orchestration, the dynamic history-window requirement, and
  `features-v0.2` with mandatory v0.1 parity evidence on `M15`/`H1`/`H4`.
  A8C (`trend-baseline-v0.2`, `risk-v0.2`, `decision-support-analysis-
  v0.2`, `GET /api/v2/analysis/{symbol}`) is explicitly not implemented.
  See `docs/A8B_EXPANDED_TIMEFRAME_FOUNDATION.md` for the full
  implementation record and `reviews/OPTION_A_A8B_REVIEW_CHECKLIST.md`
  for the review checklist.
- **Starting state:** clean working tree, HEAD exactly
  `5ce35bdba14c9de3a478e345520590e91c39c6af` (D111 — A8A `DONE /
  ACCEPTED`, A8B `UNLOCKED / NEXT`) before any edit.
- **Package architecture:** a new, flat, additive sibling package
  (`__init__.py`/`domain.py`/`acquisition.py`/`features.py`) living
  entirely outside the historical research guard's
  `_FROZEN_LEGACY_PRODUCTION_PATHS`; no accepted v0.1 module was
  mutated; no nested subpackage was needed.
- **Timeframe/TradingStyle domain:** fresh v2 constants
  (`TIMEFRAME_TO_BINANCE_V2`/`TIMEFRAME_SECONDS_V2`) for `M1`(1m/60s),
  `M5`(5m/300s), `M15`(15m/900s), `M30`(30m/1800s), `H1`(1h/3600s),
  `H4`(4h/14400s), `D1`(1d/86400s), with `validate_timeframe_v2`/
  `binance_interval_v2`/`interval_ms_v2` helpers mirroring the accepted
  v1 pattern; symbols reused unchanged from `app.market_data.symbols`.
  `TradingStyle` is a `StrEnum` with exactly `SCALPING`/`DAY_TRADE`/
  `SWING`/`POSITION`; all 28 combinations independently valid, no
  compatibility matrix, no timeframe-derived style; the holding-horizon
  contract remains A8C.
- **Dynamic history contract:** `required_closed_history_bars(timeframe)
  = max(140, bars_per_24h_v2(timeframe) + 1)` with
  `ANALYSIS_HISTORY_FLOOR_BARS_V2 = 140` and `HISTORY_MARGIN_BARS_V2 =
  5`; exact targets M1=1441, M5=289, M15=140, M30=140, H1=140, H4=140,
  D1=140 — all mechanically tested.
- **V2 acquisition:** `TradingModeMarketDataService.get_analysis_history()`
  reuses unmodified `BinanceSpotProvider`/`parse_kline_row`/
  `validate_candle`/`validate_sequence`/`filter_closed`/`Candle`; never
  uses or mutates `app.market_data.service.MarketDataService` (frozen to
  M15/H1/H4); no second provider, retries, caching, or concurrency;
  `reference_time` is an explicit caller input; M1's ~1446-bar window is
  proven to span more than one provider page via the existing
  pagination; forming candles filtered and provider gaps rejected as
  errors — never padded, synthesized, or repaired.
- **`features-v0.2`:** `calculate_features_v2()` is the single
  calculation path for all seven v2 timeframes (no delegation to
  `app.features.calculate_features()` for any timeframe); reuses
  `FeatureRow`/`READINESS_FIELDS` and every indicator primitive from
  `app.features.indicators` unmodified; `FEATURE_VERSION_V2 =
  "features-v0.2"` is the only version-identity difference from v0.1; no
  feature added/removed/retuned, no ML/AI, no lookahead (verified by a
  prefix-causality test on M30); the accepted feature-input discipline
  is preserved exactly.
- **Readiness:** first-ready index mechanically tested and matches the
  A8A design exactly — M1=1440, M5=288, M15=99, M30=99, H1=99, H4=99,
  D1=99; the last row is ready at exactly
  `required_closed_history_bars(timeframe)` candles for every timeframe,
  with `return_24h_equivalent` explicitly asserted non-`None`.
- **V0.1 parity (mandatory gate):** for equivalent synthetic candle
  sequences on M15/H1/H4, `calculate_features()` and
  `calculate_features_v2()` outputs are exactly identical field-for-field
  (`model_dump()` equality, no approximation) except `feature_version` —
  all three timeframes pass exactly.
- **Packaging:** `services/engine/pyproject.toml`'s existing
  `[tool.setuptools] packages` list gained exactly one entry,
  `"app.trading_modes"` — no dependency change, no reorganization, no
  unrelated package "fixed." An offline regression proves both the
  registration and that `import app.trading_modes` succeeds in a
  subprocess run outside the repository with `PYTHONPATH` stripped.
- **Test evidence:** new tests live only under
  `services/engine/tests/trading_modes/`; no accepted test under
  `tests/features/`/`tests/market_data/` was modified;
  `pytest -q tests/trading_modes` — 78 passed;
  `pytest -q tests/features tests/market_data` — 205 passed (accepted
  regressions unaffected); `ruff check app/trading_modes
  tests/trading_modes` — all checks passed; full engine `pytest -q` run
  once — see this task's final report for the exact count/result.
- **Mechanical validation:** zero diff under
  `services/engine/app/market_data/`, `services/engine/app/features/`,
  `services/engine/app/signals/`, `services/engine/app/risk/`,
  `services/engine/app/backtest/`, `services/engine/app/persistence/`,
  `services/engine/app/config.py`, `services/engine/app/__init__.py`,
  `services/engine/app/api/__init__.py`,
  `services/engine/app/api/market_data.py`, `services/engine/alembic/`,
  `services/engine/research/`, `apps/web/`, and `.github/`; the only
  permitted config change is the narrow `pyproject.toml` package-list
  addition.
- **Research isolation preserved exactly:** `R2C = LOCKED / DO NOT
  RUN`; `Phase 12B = LOCKED / DO NOT RUN`; `2025 MODEL PERFORMANCE =
  UNCONSUMED`; `2026 EXTERNAL HOLDOUT = UNTOUCHED`. No protected
  research evidence was read, regenerated, reinterpreted, or consumed.
  No historical guard baseline SHA moved.
- **Network:** Binance calls during implementation = 0 (deterministic
  fake providers only). Gemini calls = 0.
- **Documents:** created
  `docs/A8B_EXPANDED_TIMEFRAME_FOUNDATION.md`,
  `reviews/OPTION_A_A8B_REVIEW_CHECKLIST.md`, and
  `prompts/OPTION_A_A8B_IMPLEMENTATION_PROMPT.md` (this task's own
  prompt, saved verbatim); appended this D112 entry to
  `docs/DECISIONS.md`; updated only living status in
  `CURRENT_PHASE.md` and `docs/ROADMAP.md`. The accepted A8A design
  document (`docs/A8_EXPANDED_TIMEFRAME_TRADING_STYLE_DESIGN.md`) was
  not modified. D109/D110/D111 and all accepted A0–A7 history are not
  rewritten.
- **Status:** A0–A7 all `DONE / ACCEPTED`. **A8 = `ACTIVE`. A8A = `DONE
  / ACCEPTED`. A8B = `REVIEW_PENDING`** (not accepted by this task).
  **A8C = `LOCKED`. A9–A14 = `LOCKED / FUTURE`.** No A8C runtime
  implementation was started.
- **Date:** 2026-09-21

## D113 — A8B final acceptance / A8C unlocked

- **Decision:** external review of the A8B implementation (D112)
  returned PASS with no remaining P0/P1/P2 blocker. Accept A8B on that
  evidence and unlock **A8C — Trading-Style Risk + Analysis v2** as
  `UNLOCKED / NEXT`. This is a docs/status-only closeout — zero
  executable/test/pyproject/CI/research change. See
  `docs/A8B_EXPANDED_TIMEFRAME_FOUNDATION.md` for the full accepted
  implementation record and
  `reviews/OPTION_A_A8B_REVIEW_CHECKLIST.md` for the closed checklist.
- **Starting state:** clean working tree, HEAD exactly
  `f991fdf4a28ef7109f326063e35f35f4dfd515fa` (D112 — A8B
  `REVIEW_PENDING`) before any edit.
- **Acceptance basis:** D112 implementation
  (`f991fdf4a28ef7109f326063e35f35f4dfd515fa`) + external review PASS
  + CI run `35566777206` green on both `engine` and `web` for the
  accepted head `f991fdf4a28ef7109f326063e35f35f4dfd515fa`.
- **Accepted A8B implementation, recorded here per the closeout
  prompt's own structure:**
  1. **New additive runtime package** — `services/engine/app/trading_modes/`
     with the flat layout `__init__.py`/`domain.py`/`acquisition.py`/
     `features.py`; no accepted frozen v0.1 runtime package modified.
  2. **Expanded timeframe domain** — `M1`(1m/60s), `M5`(5m/300s),
     `M15`(15m/900s), `M30`(30m/1800s), `H1`(1h/3600s), `H4`(4h/14400s),
     `D1`(1d/86400s); symbols remain exactly `BTCUSDT`/`ETHUSDT`/
     `BNBUSDT`/`SOLUSDT`.
  3. **`TradingStyle`** — `SCALPING`/`DAY_TRADE`/`SWING`/`POSITION`; all
     28 Style×Timeframe combinations remain valid, no compatibility
     matrix; A8B does not implement style horizons.
  4. **Dynamic history targets** —
     `required_closed_history_bars(timeframe) = max(140,
     bars_per_24h_v2(timeframe) + 1)`; exact targets M1=1441, M5=289,
     M15=140, M30=140, H1=140, H4=140, D1=140;
     `HISTORY_MARGIN_BARS_V2 = 5` operational acquisition margin.
  5. **V2 acquisition** — `TradingModeMarketDataService` reuses accepted,
     unmodified `BinanceSpotProvider`/`parse_kline_row`/`validate_candle`/
     `validate_sequence`/`filter_closed`/`Candle`/`validate_symbol`;
     does not mutate or expand legacy `MarketDataService`; no new
     provider, retry, cache, or concurrency; no fabricated/missing
     candles.
  6. **`features-v0.2`** — `calculate_features_v2()` is the single v2
     calculation path for all seven canonical v2 timeframes, no
     delegation of original timeframes to v1; reuses accepted
     `FeatureRow`/`READINESS_FIELDS`/feature indicator primitives
     without formula changes; no feature added/removed, no retuning, no
     ML, no AI.
  7. **Readiness** — first-ready indexes M1=1440, M5=288, M15=99,
     M30=99, H1=99, H4=99, D1=99; at exactly the required history
     length, the latest `FeatureRow` is ready for every timeframe.
  8. **V0.1 parity** — for `M15`/`H1`/`H4`, `features-v0.2` matches
     `features-v0.1` exactly field-for-field after excluding only
     `feature_version`, no approximate comparison.
  9. **Packaging** — `services/engine/pyproject.toml` contains the
     narrow additional package `app.trading_modes`; no dependency
     change, no repository-wide packaging cleanup; offline
     installed-import regression passed.
- **Accepted test evidence (D112 local, not rerun in D113):**
  `ruff check app/trading_modes tests/trading_modes` = PASS;
  `pytest -q tests/trading_modes` = 78 passed;
  `pytest -q tests/features tests/market_data` = 205 passed;
  `pytest -q` = 1986 passed, 151 skipped, exit 0. CI run `35566777206`
  is the authoritative pushed-head regression gate, both jobs green.
- **Multi-page review note:** the A8B M1 acquisition test establishes
  only that the requested M1 window exceeds
  `BinanceSpotProvider.MAX_PAGE_SIZE` and delegates pagination to the
  accepted provider — sufficient because the existing accepted provider
  regression suite separately proves `BinanceSpotProvider` multi-page
  pagination, ordering, deduplication, cursor progress, range
  completion, and page limits. No additional A8B pagination
  implementation or hardening is required.
- **A8C remains unimplemented:** A8B acceptance does not imply
  `trend-baseline-v0.2`, `risk-v0.2`, `holding_horizon_seconds` runtime
  behavior, `ReferenceQuoteService` v2 wiring, `decision-support-
  analysis-v0.2`, `GET /api/v2/analysis/{symbol}`, `StrategyFamily`,
  `AUTO`, Scanner v2, Gemini v2, History v2, `backtest-v0.2`, forward
  outcomes, or Performance UI exist — none do.
- **Phase roadmap after acceptance:** A0–A7 all `DONE / ACCEPTED`. **A8A
  = `DONE / ACCEPTED`. A8B = `DONE / ACCEPTED`. A8C = `UNLOCKED /
  NEXT`** — not yet implemented in this task. **A9–A14 remain `LOCKED /
  FUTURE`.**
- **Research isolation preserved exactly:** `R2C = LOCKED / DO NOT
  RUN`; `Phase 12B = LOCKED / DO NOT RUN`; `2025 MODEL PERFORMANCE =
  UNCONSUMED`; `2026 EXTERNAL HOLDOUT = UNTOUCHED`. No protected
  research evidence was read, regenerated, reinterpreted, or consumed
  by D113.
- **Network:** no live Binance request. No live Gemini request. No
  external market/news provider request.
- **Mechanical validation:** zero diff under `services/engine/app/`,
  `services/engine/tests/`, `services/engine/pyproject.toml`,
  `services/engine/research/`, `services/engine/alembic/`, `apps/web/`,
  and `.github/`.
- **Git:** one docs/status-only acceptance-closeout commit directly on
  the D112 head (`f991fdf4a28ef7109f326063e35f35f4dfd515fa`)
  (`docs: accept A8B expanded-timeframe foundation`), pushed to
  `origin/main`. D109–D112 commits are not amended or rewritten.
- **Status:** A0–A7 all `DONE / ACCEPTED`. **A8A = `DONE / ACCEPTED`.
  A8B = `DONE / ACCEPTED`. A8C = `UNLOCKED / NEXT`** — not yet
  implemented in this task. **A9–A14 = `LOCKED / FUTURE`.** Research
  status unchanged: R2C = `LOCKED / DO NOT RUN`; Phase 12B = `LOCKED /
  DO NOT RUN`; 2025 MODEL PERFORMANCE = `UNCONSUMED`; 2026 EXTERNAL
  HOLDOUT = `UNTOUCHED`.
- **Date:** 2026-09-21

## D114 — A8C Trading-Style Risk + Analysis v2 implementation

- **Decision:** implement exactly A8C of the accepted A8A technical
  design (`docs/A8_EXPANDED_TIMEFRAME_TRADING_STYLE_DESIGN.md`), on top
  of the accepted A8B foundation
  (`docs/A8B_EXPANDED_TIMEFRAME_FOUNDATION.md`) — the
  `trend-baseline-v0.2` compatibility evaluator, `risk-v0.2` with
  explicit independent `TradingStyle` horizon behavior, `RiskDecisionV2`,
  `decision-support-analysis-v0.2`, reuse of the accepted
  `ReferenceQuoteService`, and the new `GET /api/v2/analysis/{symbol}`
  HTTP boundary. A9 (`StrategyFamily`/`AUTO`) is explicitly not
  implemented. See `docs/A8C_TRADING_STYLE_RISK_ANALYSIS_V2.md` for the
  full implementation record and
  `reviews/OPTION_A_A8C_REVIEW_CHECKLIST.md` for the review checklist.
- **Starting state:** clean working tree, HEAD exactly
  `5b08b0c6195e7d1411354dfd7b7125f8edea6fa6` (D113 — A8B `DONE /
  ACCEPTED`, A8C `UNLOCKED / NEXT`) before any edit. CI run `35567854885`
  confirmed green on both `engine` and `web` for that exact head before
  editing.
- **Package extension:** the already-accepted flat `app/trading_modes/`
  package gained exactly three new modules — `signal.py`, `risk.py`,
  `analysis.py` — plus a small style-validation addition to `domain.py`
  (`UnsupportedTradingStyle`/`validate_trading_style`). `acquisition.py`/
  `features.py` (accepted A8B) were not redesigned.
- **Signal-v0.2:** `BASELINE_STRATEGY_VERSION_V2 = "trend-baseline-v0.2"`;
  `evaluate_signal_v2()` ports the exact `trend-baseline-v0.1` scoring
  orchestration (rule order, contribution IDs/scores, RSI-extreme
  penalty, thresholds, `raw_score`/`technical_score`/`signal_strength`
  formulas, `NO_TRADE` reasons) reusing the accepted immutable
  `TREND_BASELINE_V0_1` config and `app.signals.models` types unmodified;
  does not call `app.signals.evaluate_signal()`; no `TradingStyle` input
  enters technical scoring. Exact parity with v1 proven on `M15`/`H1`/
  `H4` (`model_dump()` equality except `feature_version`/
  `strategy_version`, no approximation).
- **Risk-v0.2:** `RISK_VERSION_V2 = "risk-v0.2"`; reuses the accepted
  immutable `RISK_V0_1` geometry unretuned
  (`structure_buffer_atr=0.25`/`min_stop_atr=1.25`/`max_stop_atr=3.0`/
  `tp1_r=2`/`tp2_r=3`/`tp3_r=4`); does not call
  `app.risk.evaluate_risk()`. New immutable `RiskDecisionV2` model
  preserves every shared v0.1 field, replacing `style`/`horizon_bars`
  with `trading_style: TradingStyle` (always present, even for
  `NO_TRADE`) and `holding_horizon_seconds`/`expires_at` (both `None`
  for `NO_TRADE`). Frozen style horizons: `SCALPING=10800`,
  `DAY_TRADE=43200`, `SWING=432000`, `POSITION=2592000` seconds; never
  derived from `timeframe`. Mechanical parity against `risk-v0.1` proven
  exactly for `M15`+`SCALPING`/`H1`+`DAY_TRADE`/`H4`+`SWING` (BUY and
  SELL, including exact `expires_at`), plus rejection-semantics parity
  (`SIGNAL_NOT_DIRECTIONAL`/`ATR_TOO_SMALL`/`STOP_TOO_WIDE`) on
  `H1`+`DAY_TRADE`. All 4×7=28 Style×Timeframe combinations proven
  independently valid, with `SCALPING`+`D1`=10800s and
  `POSITION`+`M1`=2,592,000s explicitly tested.
- **Analysis-v0.2:** `DECISION_SUPPORT_ANALYSIS_VERSION_V2 =
  "decision-support-analysis-v0.2"`; `build_analysis_snapshot_v2()`
  mirrors the accepted A3A pipeline exactly
  (`calculate_features_v2` → latest ready `FeatureRow` →
  `evaluate_signal_v2` → optional `evaluate_risk_v2` →
  `DecisionSupportAnalysisV2`), reusing the accepted, unmodified
  `ReferenceQuote`/`RiskScenarioStatus`/`MarketOverview`/
  `TechnicalAnalysis`/`AnalysisVersions` from `app.analysis` (never
  modified) plus two new v2-specific models, `RiskScenarioV2` and
  `DecisionSupportAnalysisV2` (with top-level `trading_style`, always
  present even when the risk scenario is unavailable). No A1/A2
  context-builder methods — A8 does not integrate v2 with Gemini.
  Version-provenance field names remain exactly `contract_version`/
  `feature_version`/`strategy_version`/`risk_version` — no
  `baseline_strategy_version` field was introduced.
- **Authoritative reference entry:** reuses the accepted, unmodified
  `app.reference_quotes.ReferenceQuoteService`/
  `BinanceReferenceQuoteProvider` — no `ReferenceQuoteV2`, no new
  provider. Client-supplied entry/current_price/stop/target values are
  never trusted; `candle.close`/next-candle-open/AI output/user-entered
  values are never substituted as authoritative. An unusable quote
  yields `200` with `risk_scenario.status =
  UNAVAILABLE_NO_REFERENCE_ENTRY`, never an HTTP error.
- **API v2 route/error contract:** new sibling modules
  `app/api/analysis_v2_service.py` (`AnalysisV2HttpService`, composing
  only `TradingModeMarketDataService`/`ReferenceQuoteService`/
  `build_analysis_snapshot_v2`/an injectable clock) and
  `app/api/analysis_v2.py` (`GET
  /api/v2/analysis/{symbol}?timeframe=&trading_style=`), registered only
  through `app/main.py`; `app/api/analysis.py`/
  `app/api/analysis_service.py` and the historical-guard-frozen
  `app/api/__init__.py`/`app/api/market_data.py` are untouched.
  `symbol`/`timeframe`/`trading_style` are canonicalized before any
  provider call (zero provider traffic on any invalid input, proven for
  all three). Error contract: missing `timeframe`/`trading_style` →
  `422`; unsupported `symbol`/`timeframe`/`trading_style` → `400` with
  `UNSUPPORTED_SYMBOL`/`UNSUPPORTED_TIMEFRAME`/
  `UNSUPPORTED_TRADING_STYLE` (the last a new stable, sanitized domain
  error); market-provider unavailable/rate-limited → accepted
  `MarketDataError` semantics preserved; empty market data → `503`/
  `EMPTY_MARKET_DATA`; insufficient feature history → `503`/
  `INSUFFICIENT_FEATURE_HISTORY`; invalid market data (analysis layer)
  → `502`/`INVALID_MARKET_DATA`; unexpected internal error → sanitized
  `500`/`INTERNAL_ERROR`. `ReferenceQuote` unavailability is never an
  HTTP error.
- **No History v2 / no AI v2:** the v2 route never calls
  `sign_artifact(...)` and never emits `X-VSignal-History-Capture` —
  proven even with a signing key configured; A5 History gains no v2
  artifact contract. Neither `app/api/analysis_v2.py` nor
  `app/trading_modes/analysis.py` imports `app.explanations`,
  `app.chart_review`, or any Gemini provider code.
- **v1 coexistence:** `GET /api/v1/analysis/{symbol}` (M15/H1/H4 only),
  A6 Scanner, A1/A2, and A5 History v1 behavior all proven unaffected —
  the accepted v1 regression set (`tests/signals`, `tests/risk`,
  `tests/analysis`, `tests/api/test_analysis.py`,
  `tests/api/test_scanner.py`,
  `tests/api/test_history_capture_regression.py`) ran unmodified and
  green (399 passed), plus a direct coexistence test exercising both
  `/api/v1/analysis/{symbol}` and `/api/v2/analysis/{symbol}` against the
  same running `app` instance.
- **Test evidence:** new files only under
  `services/engine/tests/trading_modes/` (`test_signal_v2.py`,
  `test_signal_parity_v1.py`, `test_risk_v2.py`,
  `test_risk_parity_v1.py`, `test_analysis_v2.py`, plus the shared
  non-test `helpers_a8c.py` builder module) and
  `services/engine/tests/api/test_analysis_v2.py` — no accepted A8B or
  v1 test file modified. `pytest -q tests/trading_modes
  tests/api/test_analysis_v2.py` — 186 passed. `pytest -q tests/signals
  tests/risk tests/analysis tests/api/test_analysis.py
  tests/api/test_scanner.py tests/api/test_history_capture_regression.py`
  — 399 passed. Full engine `pytest -q` run once — 2094 passed, 151
  skipped, exit 0. `ruff check` over all new/changed files — all checks
  passed.
- **Mechanical validation:** zero diff under
  `services/engine/app/market_data/`, `services/engine/app/features/`,
  `services/engine/app/signals/`, `services/engine/app/risk/`,
  `services/engine/app/backtest/`, `services/engine/app/persistence/`,
  `services/engine/app/config.py`, `services/engine/app/__init__.py`,
  the accepted v1 `app/api/analysis.py`/`app/api/analysis_service.py`,
  the historical-guard-frozen `app/api/__init__.py`/
  `app/api/market_data.py`, `services/engine/alembic/`,
  `services/engine/research/`, `services/engine/pyproject.toml`,
  `apps/web/`, and `.github/`. `app/main.py`'s new-router registration
  and the new sibling `app/api/analysis_v2*.py` files are the only
  intentional `app/api/` changes.
- **Research isolation preserved exactly:** `R2C = LOCKED / DO NOT
  RUN`; `Phase 12B = LOCKED / DO NOT RUN`; `2025 MODEL PERFORMANCE =
  UNCONSUMED`; `2026 EXTERNAL HOLDOUT = UNTOUCHED`. No protected
  research evidence was read, regenerated, reinterpreted, or consumed.
  No historical guard baseline SHA moved.
- **Network:** Binance calls during implementation/testing = 0
  (deterministic fakes/stubs only). Gemini calls = 0.
- **Documents:** created
  `docs/A8C_TRADING_STYLE_RISK_ANALYSIS_V2.md`,
  `reviews/OPTION_A_A8C_REVIEW_CHECKLIST.md`, and
  `prompts/OPTION_A_A8C_IMPLEMENTATION_PROMPT.md` (this task's own
  prompt, saved verbatim); appended this D114 entry to
  `docs/DECISIONS.md`; updated only living status in
  `CURRENT_PHASE.md`/`docs/ROADMAP.md`. The accepted A8A/A8B documents
  were not modified. D109–D113 and all accepted A0–A7 history are not
  rewritten.
- **Status:** A0–A7 all `DONE / ACCEPTED`. **A8 = `ACTIVE`. A8A =
  `DONE / ACCEPTED`. A8B = `DONE / ACCEPTED`. A8C = `REVIEW_PENDING`**
  (not accepted by this task). **A9–A14 = `LOCKED / FUTURE`.** No A9
  runtime implementation was started.
- **Date:** 2026-09-21

## D115 — A8C external-review hardening: immutable style-horizon policy

- **Decision:** close one external-review finding (P1) on the D114 A8C
  implementation — the v0.2 `TradingStyle` holding-horizon policy
  (`STYLE_HORIZON_SECONDS`) must be mechanically immutable, not a plain
  mutable `dict`, per the accepted A8 contract that it is a frozen
  runtime policy. This is a small, targeted hardening pass — one narrow
  code file plus its test, with no semantic change beyond enforcing the
  already-accepted frozen contract. A8C remains `REVIEW_PENDING`; no
  acceptance decision is made here.
- **Starting state:** clean working tree, HEAD exactly
  `833e0cff897aacdba9b15d78f1a582d336ea864d` (D114 — A8C
  `REVIEW_PENDING`) before any edit. CI run `35570414189` confirmed
  green on both `engine` and `web` for that exact head before editing.
- **Finding P1 (external review of D114):** `STYLE_HORIZON_SECONDS` was
  defined as a plain mutable `dict[TradingStyle, int]`. A caller could
  mutate the mapping after import and change
  `holding_horizon_seconds`/`expires_at` while `risk_version ==
  "risk-v0.2"` remained unchanged, breaking reproducibility/version
  integrity — the accepted A8 contract requires the v0.2 style-horizon
  values to be a frozen runtime policy, mirroring `risk-v0.1`'s own
  frozen `TIMEFRAME_STYLE`/`TIMEFRAME_HORIZON_BARS` mappings.
- **Fix:** `services/engine/app/trading_modes/risk.py` now defines
  `STYLE_HORIZON_SECONDS: Mapping[TradingStyle, int] =
  MappingProxyType({...})`, exposed as a read-only mapping with no
  reachable mutable backing dictionary — the same pattern
  `app.risk.config`'s accepted `risk-v0.1` mappings already use. The
  four values themselves are unchanged: `SCALPING=10800`,
  `DAY_TRADE=43200`, `SWING=432000`, `POSITION=2592000`.
- **Mutation-proof regression:**
  `test_style_horizon_policy_is_mechanically_immutable`
  (`tests/trading_modes/test_risk_v2.py`) proves item assignment raises
  `TypeError`, the four values remain unchanged afterward (no
  test-teardown restoration — the mutation was impossible in the first
  place), and a normal `SCALPING` plan still evaluates to
  `holding_horizon_seconds == 10800`. All existing exact-value and
  all-28-combination tests were kept unchanged.
- **No semantic change beyond the frozen-contract enforcement:**
  `RiskDecisionV2` fields, the expiry formula, risk geometry,
  `TradingStyle`/timeframe semantics, and all four version identities
  (`risk_version`/`strategy_version`/`feature_version`/
  `contract_version`) are all unchanged.
- **Test evidence:** `ruff check app/trading_modes/risk.py
  tests/trading_modes/test_risk_v2.py` — all checks passed; `pytest -q
  tests/trading_modes/test_risk_v2.py tests/trading_modes/test_risk_parity_v1.py
  tests/trading_modes/test_analysis_v2.py tests/api/test_analysis_v2.py`
  — 92 passed; full engine `pytest -q` run once — see this entry's
  closing status for the exact count/result.
- **Mechanical validation:** zero diff under
  `services/engine/app/market_data/`, `services/engine/app/features/`,
  `services/engine/app/signals/`, `services/engine/app/risk/`,
  `services/engine/app/backtest/`, `services/engine/app/persistence/`,
  `services/engine/app/config.py`, `services/engine/app/__init__.py`,
  the accepted v1 `app/api/analysis.py`/`app/api/analysis_service.py`,
  the historical-guard-frozen `app/api/__init__.py`/
  `app/api/market_data.py`, `services/engine/app/trading_modes/signal.py`/
  `analysis.py`/`features.py`/`acquisition.py`,
  `services/engine/app/api/analysis_v2.py`/`analysis_v2_service.py`,
  `services/engine/app/main.py`, `services/engine/alembic/`,
  `services/engine/research/`, `services/engine/pyproject.toml`,
  `apps/web/`, and `.github/`. The only executable/test changes are
  `services/engine/app/trading_modes/risk.py` and
  `services/engine/tests/trading_modes/test_risk_v2.py`.
- **Research isolation preserved exactly:** `R2C = LOCKED / DO NOT
  RUN`; `Phase 12B = LOCKED / DO NOT RUN`; `2025 MODEL PERFORMANCE =
  UNCONSUMED`; `2026 EXTERNAL HOLDOUT = UNTOUCHED`. No protected
  research evidence was read, regenerated, reinterpreted, or consumed.
  No historical guard baseline SHA moved.
- **Network:** Binance calls during implementation/testing = 0. Gemini
  calls = 0.
- **Documents:** hardened
  `docs/A8C_TRADING_STYLE_RISK_ANALYSIS_V2.md` (§4) and
  `reviews/OPTION_A_A8C_REVIEW_CHECKLIST.md` in place; created
  `prompts/OPTION_A_A8C_EXTERNAL_REVIEW_HARDENING_PROMPT.md` (this
  task's own prompt, saved verbatim); appended this D115 entry to
  `docs/DECISIONS.md`; updated only living status in
  `CURRENT_PHASE.md`/`docs/ROADMAP.md` as needed. The original D114
  prompt (`prompts/OPTION_A_A8C_IMPLEMENTATION_PROMPT.md`) is not
  modified; D109–D114 and all accepted A0–A7 history are not rewritten.
- **Status:** A0–A7 all `DONE / ACCEPTED`. **A8 = `ACTIVE`. A8A =
  `DONE / ACCEPTED`. A8B = `DONE / ACCEPTED`. A8C = `REVIEW_PENDING`**
  (not accepted by this task — the style-horizon policy is now
  mechanically immutable). **A9–A14 = `LOCKED / FUTURE`.** No A9 runtime
  implementation was started.
- **Date:** 2026-09-21

## D116 — A8C final acceptance / A8 complete / A9 unlocked

- **Decision:** final external review of the A8C implementation (D114
  implementation, D115 external-review hardening) returned PASS with
  P0=0/P1=0/P2=0 — no remaining A8C implementation blocker. Accept A8C
  on that evidence. Because A8A (D111), A8B (D113), and A8C (this
  entry) are all now `DONE / ACCEPTED`, **A8 — Expanded-Timeframe +
  Trading-Style Engine v2 — is complete as a whole and is `DONE /
  ACCEPTED`.** Accepting A8 unlocks **A9 — Multi-Strategy Engine +
  Deterministic Auto Router** as `UNLOCKED / NEXT`. This is a
  docs-only closeout — zero executable/test/pyproject/API/CI/config/
  research change. See `docs/A8C_TRADING_STYLE_RISK_ANALYSIS_V2.md` for
  the full accepted A8C record and
  `reviews/OPTION_A_A8C_REVIEW_CHECKLIST.md` for the closed checklist.
- **Starting state:** clean working tree, HEAD exactly
  `93eee7f1f3c8baad3d7f5e1c8b0b33e8d7478022` (D115 — A8C
  `REVIEW_PENDING`, hardened) before any edit. CI run `35572221413`
  confirmed green on both `engine` and `web` for that exact head before
  editing.
- **Acceptance basis:** D114 implementation
  (`833e0cff897aacdba9b15d78f1a582d336ea864d`) + D115 external-review
  hardening (`93eee7f1f3c8baad3d7f5e1c8b0b33e8d7478022`, style-horizon
  policy immutability finding closed) + final external review PASS
  (P0=0/P1=0/P2=0) + CI run `35572221413` green on both `engine` and
  `web` for the accepted head
  `93eee7f1f3c8baad3d7f5e1c8b0b33e8d7478022`.
- **Accepted A8C runtime contract:** the `trend-baseline-v0.2`
  compatibility evaluator with exact `M15`/`H1`/`H4` scoring parity
  against `trend-baseline-v0.1`; `risk-v0.2` with `RiskDecisionV2`,
  explicit `TradingStyle` independent from `Timeframe`, all 28
  Style×Timeframe combinations valid, exact canonical risk parity
  against `risk-v0.1` (`M15`+`SCALPING`/`H1`+`DAY_TRADE`/`H4`+`SWING`,
  BUY/SELL, exact `expires_at`), and the immutable
  `MappingProxyType`-backed style-horizon runtime policy (D115);
  `decision-support-analysis-v0.2` reusing the accepted v1 domain
  primitives and `ReferenceQuoteService` unmodified; `GET
  /api/v2/analysis/{symbol}`; no History v2; no Gemini v2; no Scanner
  expansion; no `StrategyFamily`/`AUTO`; every accepted v1 surface
  (`GET /api/v1/analysis/{symbol}`, A6 Scanner, A1/A2, A5 History)
  unchanged.
- **Accepted style-horizon policy (D115 final form):**
  `STYLE_HORIZON_SECONDS` is a read-only `MappingProxyType`-backed
  `Mapping`. Exact values: `SCALPING=10800`, `DAY_TRADE=43200`,
  `SWING=432000`, `POSITION=2592000` — the policy cannot be mutated at
  runtime without a code/version change. For actionable plans,
  `expires_at = analysis_candle.close_time + holding_horizon_seconds`;
  for non-actionable/`NO_TRADE` plans, `holding_horizon_seconds` and
  `expires_at` are both `None`, while `trading_style` remains present.
- **Accepted version identities:** `contract_version =
  "decision-support-analysis-v0.2"`, `feature_version =
  "features-v0.2"`, `strategy_version = "trend-baseline-v0.2"`,
  `risk_version = "risk-v0.2"` — no `baseline_strategy_version` field
  exists.
- **Accepted v2 domain:** Timeframes `M1`/`M5`/`M15`/`M30`/`H1`/`H4`/
  `D1`; TradingStyles `SCALPING`/`DAY_TRADE`/`SWING`/`POSITION`; all 28
  combinations valid, no compatibility matrix; symbols remain exactly
  `BTCUSDT`/`ETHUSDT`/`BNBUSDT`/`SOLUSDT`.
- **Accepted HTTP/trust boundary:** `GET /api/v2/analysis/{symbol}`
  requires `timeframe`/`trading_style`; no `strategy` selector exists in
  A8. The authoritative reference entry comes only from the accepted
  server-owned `ReferenceQuoteService` →
  `BinanceReferenceQuoteProvider` — never client input, `candle.close`
  fallback, Gemini, a chart image, a next-candle open, or an arbitrary
  user price. When no usable quote exists, deterministic analysis
  remains available and `risk_scenario.status =
  UNAVAILABLE_NO_REFERENCE_ENTRY`.
- **Accepted A8C test evidence (D114, not rerun in D116):** focused
  A8C — 186 passed; accepted v1 regression set — 399 passed; full
  engine — 2094 passed, 151 skipped; `ruff` — PASS. **D115 hardening
  evidence (not rerun in D116):** focused hardening — 92 passed; full
  engine — 2095 passed, 151 skipped; `ruff` — PASS. CI run
  `35572221413` is the pushed-head regression evidence, both jobs
  confirmed green.
- **A8 closure:** because A8A, A8B, and A8C are all `DONE / ACCEPTED`,
  **A8 — Expanded-Timeframe + Trading-Style Engine v2 — is `DONE /
  ACCEPTED`.** A8 delivered: seven canonical primary timeframes;
  independent `TradingStyle`; all 28 Style×Timeframe configurations; v2
  history acquisition; `features-v0.2`; the `trend-baseline-v0.2`
  compatibility evaluator; `risk-v0.2`; style-driven absolute holding
  horizons; `decision-support-analysis-v0.2`; `GET
  /api/v2/analysis/{symbol}`; v0.1 compatibility/parity evidence; and
  preserved legacy/research boundaries. A8 did **not** deliver, and does
  not claim to deliver: multiple `StrategyFamily` implementations;
  `AUTO`; historical accuracy/win-rate evaluation v2; forward outcome
  tracking; Performance UI; or production hardening — those remain
  future phases.
- **A9 identity (unlocked, not started):** **A9 — Multi-Strategy Engine
  + Deterministic Auto Router** owns future implementation of
  `TREND_FOLLOWING`/`MEAN_REVERSION`/`BREAKOUT`/`NEWS`/
  `SYSTEMATIC_QUANT`/`AUTO`. None of these were implemented during this
  closeout.
- **Research isolation preserved exactly:** `R2C = LOCKED / DO NOT
  RUN`; `Phase 12B = LOCKED / DO NOT RUN`; `2025 MODEL PERFORMANCE =
  UNCONSUMED`; `2026 EXTERNAL HOLDOUT = UNTOUCHED`. No protected
  research evidence was read, regenerated, reinterpreted, or consumed
  by D116.
- **Network:** no live Binance request. No live Gemini request. No
  external market/news provider request.
- **Mechanical validation:** zero diff under `services/engine/app/`,
  `services/engine/tests/`, `services/engine/pyproject.toml`,
  `services/engine/research/`, `services/engine/alembic/`, `apps/web/`,
  and `.github/`.
- **Git:** one docs/status-only acceptance-closeout commit directly on
  the D115 head (`93eee7f1f3c8baad3d7f5e1c8b0b33e8d7478022`)
  (`docs: accept A8 trading-style engine v2`), pushed to `origin/main`.
  D109–D115 commits are not amended or rewritten.
- **Status:** A0–A8 all `DONE / ACCEPTED`. **A9 = `UNLOCKED / NEXT`**
  — not yet implemented in this task. **A10–A14 = `LOCKED / FUTURE`.**
  Research status unchanged: R2C = `LOCKED / DO NOT RUN`; Phase 12B =
  `LOCKED / DO NOT RUN`; 2025 MODEL PERFORMANCE = `UNCONSUMED`; 2026
  EXTERNAL HOLDOUT = `UNTOUCHED`.
- **Date:** 2026-09-21

## D117 — A9A Multi-Strategy + AUTO technical design freeze

- **Decision:** freeze the technical design needed to implement A9 —
  "Multi-Strategy Engine + Deterministic Auto Router" — safely, without
  mutating any accepted A8 v2 behavior, without reopening A0–A8, and
  without merging the `StrategyFamily`/`TradingStyle`/`Timeframe`
  dimensions. This is documentation/architecture only — zero
  executable/test/migration/research change. See
  `docs/A9_MULTI_STRATEGY_AUTO_ROUTER_DESIGN.md` for the full design and
  `reviews/OPTION_A_A9A_DESIGN_REVIEW_CHECKLIST.md` for the review
  checklist.
- **Starting state:** clean working tree, HEAD exactly
  `da784cd70e7bececb22c956a4d95a7c4bf9840e0` (D116 — A8 `DONE /
  ACCEPTED`, A9 `UNLOCKED / NEXT`) before any edit.
- **Repository-safety architecture decision:** A8's accepted v2 contract
  (`GET /api/v2/analysis/{symbol}`, `features-v0.2`,
  `trend-baseline-v0.2`, `risk-v0.2`, `decision-support-analysis-v0.2`)
  is not mutated. The design freezes A9's implementation into a new,
  separately versioned, additive sibling package,
  `services/engine/app/multi_strategy/` — outside `app/trading_modes/`'s
  own frozen v2 contract, mirroring the precedent A8's own design
  already established for `app/trading_modes/`. The future package may
  reuse accepted A8 primitives by import (`TradingStyle`,
  `validate_timeframe_v2`, `validate_trading_style`,
  `calculate_features_v2`, `evaluate_signal_v2`, the immutable risk/
  style-horizon config shapes, `ReferenceQuoteService`/
  `BinanceReferenceQuoteProvider`) without mutating them.
- **Frozen `StrategyFamily` domain:** `AUTO`/`TREND_FOLLOWING`/
  `MEAN_REVERSION`/`BREAKOUT`/`NEWS`/`SYSTEMATIC_QUANT`. `TradingStyle`
  and primary `Timeframe` remain separate dimensions, never merged with
  `StrategyFamily`; every family is valid with every Style×Timeframe
  configuration; no compatibility matrix.
- **Requested vs. selected strategy:** `requested_strategy_family`/
  `selected_strategy_family` frozen as distinct identities. Manual
  request: requested == selected. `AUTO` request: selected is always a
  concrete family, never `AUTO` — `AUTO` is routing provenance, not the
  executed strategy family; the selected concrete family is what A10/
  A11/A12 performance attribution will consume.
- **Frozen version identities:** `TREND_FOLLOWING_VERSION =
  "trend-following-v0.1"`, `MEAN_REVERSION_VERSION =
  "mean-reversion-v0.1"`, `BREAKOUT_VERSION = "breakout-v0.1"`,
  `NEWS_VERSION = "news-event-response-v0.1"`,
  `SYSTEMATIC_QUANT_VERSION = "systematic-quant-rules-v0.1"`,
  `AUTO_ROUTER_VERSION = "auto-router-v0.1"`, `RISK_VERSION_V3 =
  "risk-v0.3"`, `ANALYSIS_VERSION_V3 =
  "decision-support-analysis-v0.3"`; `feature_version` remains
  `"features-v0.2"` unchanged. No ML model version, probability model,
  calibrated confidence, or profitability model introduced.
- **Common `StrategyDecision` model:** identity/decision/audit fields
  frozen; `confidence` remains `None`; `signal_strength` is never a
  probability; each family may use its own score scale; AUTO routing
  must never compare raw scores across families.
- **Frozen concrete strategy policies (v0.1, initial deterministic
  product policy, not claims of optimality):** `TREND_FOLLOWING` is the
  family-form compatibility wrapper around the accepted
  `trend-baseline-v0.2` (no redesign/retuning, must mechanically
  preserve direction/score/strength/contributions/quality_reasons for
  identical input); `MEAN_REVERSION` (regime gate `adx14 < 20`, exact
  directional contributions, max abs score 5, BUY≥+4/SELL≤-4);
  `BREAKOUT` (primary event ±3, both-true guarded as invariant failure,
  confirmation contributions, max abs score 6, BUY≥+4/SELL≤-4, no
  primary event → NO_TRADE); `SYSTEMATIC_QUANT` (six equal-weight
  directional factors, ties contribute zero, max abs score 6,
  BUY≥+4/SELL≤-4, explicitly not R2B/ML/calibrated probability/validated
  alpha).
- **NEWS v0.1 provider boundary:** Alpha Vantage `NEWS_SENTIMENT` frozen
  as the initial concrete provider candidate (crypto coverage/ticker
  filtering/time filtering/sorting/API-key auth); free-tier quota (25
  requests/day) not assumed unlimited, provider unavailability/rate-
  limit is a normal explicit product state; Gemini/LLM barred from
  inventing events/timestamps/source/relevance or deciding authoritative
  event facts; provider sentiment is not the direction authority —
  market reaction from trusted features supplies direction. Server-owned
  symbol→ticker mapping frozen for all four canonical symbols; normalized
  event model frozen with minimum fields; no persistence, no DB
  migration, no article-body copying, no LLM summarization.
- **NEWS freshness + direction policy:** `NEWS_LOOKBACK_SECONDS = 21600`
  (6h); successful-but-no-fresh-item (`AVAILABLE`/`NO_TRADE` with
  `NO_FRESH_RELEVANT_NEWS`) explicitly distinguished from provider-
  unavailable (`UNAVAILABLE`, never silently `NO_TRADE`); directional
  confirmation requires both `volume_zscore20 >= 1.0` AND
  `abs(return_1) >= 0.5 * atr14_pct`, otherwise `NO_TRADE` with
  `NEWS_WITHOUT_MARKET_REACTION_CONFIRMATION`; provider sentiment not
  used to decide BUY/SELL in v0.1.
- **AUTO router v0.1:** deterministic, server-owned, no LLM/Gemini, no
  performance/win-rate lookup, no A10/A11 data. Frozen priority: NEWS →
  BREAKOUT → TREND_FOLLOWING → MEAN_REVERSION → SYSTEMATIC_QUANT
  (deterministic fallback), each with exact regime conditions. Does not
  compare strategy scores or claim to select "the most profitable
  strategy." NEWS-unavailable does not block AUTO — router continues
  through technical families, degradation recorded in routing audit
  metadata. Manual `TREND_FOLLOWING`/`MEAN_REVERSION`/`BREAKOUT`/
  `SYSTEMATIC_QUANT` requests cause zero news-provider calls; manual
  `NEWS` requires the provider; `AUTO` may consult it for eligibility
  only.
- **`risk-v0.3`:** `risk-v0.2` not mutated; `risk-v0.3` is a separately-
  versioned reuse of the exact accepted risk geometry (0.25/1.25/3.0
  ATR, TP1/TP2/TP3 = 2R/3R/4R) and the immutable A8 style-horizon
  mapping, no retuning. `RiskDecisionV3` additionally preserves
  `strategy_family`/`strategy_version`; `TradingStyle` remains explicit
  and independent from `Timeframe`. A future `TREND_FOLLOWING` parity
  test against A8 `risk-v0.2` is required.
- **`analysis-v0.3`:** `GET /api/v2/analysis/{symbol}` not mutated; new
  `GET /api/v3/analysis/{symbol}` frozen, requiring `timeframe`/
  `trading_style`/`strategy_family`; no client-authored feature/score/
  entry/stop/TP/version/router value ever trusted. Provenance frozen:
  `contract_version = "decision-support-analysis-v0.3"`,
  `feature_version = "features-v0.2"`, `risk_version = "risk-v0.3"`,
  `strategy_version` = selected evaluator's version; `router_version =
  "auto-router-v0.1"` for AUTO, `None` for manual. Top-level
  `trading_style`/`requested_strategy_family`/`selected_strategy_family`
  frozen; a new `strategy_analysis` surface introduced (not reusing
  `technical_analysis`'s name for every family); `market_overview`
  continues using the accepted A8 `features-v0.2` acquisition unchanged.
  `NO_TRADE` explicitly distinguished from `STRATEGY_UNAVAILABLE`.
  Continues reusing `ReferenceQuoteService`/
  `BinanceReferenceQuoteProvider` unmodified.
- **A9 configuration boundary:** `services/engine/app/config.py` not
  modified for Alpha Vantage configuration; package-local settings
  (`ALPHA_VANTAGE_API_KEY`/`ALPHA_VANTAGE_BASE_URL`) frozen under
  `app/multi_strategy/`; default base URL
  `https://www.alphavantage.co/query`; API key optional at startup,
  missing key means NEWS unavailable not startup failure; tests must
  never depend on a real key.
- **Accepted implementation slices:** **A9B — Multi-Strategy Core +
  AUTO Router** owns the `app/multi_strategy` package foundation,
  `StrategyFamily`, `StrategyDecision`, the `TREND_FOLLOWING` wrapper/
  parity, `MEAN_REVERSION`, `BREAKOUT`, `SYSTEMATIC_QUANT`, the
  deterministic `AUTO` router, an optional synthetic News routing
  context interface, package registration, and deterministic offline
  tests — it does not own concrete Alpha Vantage traffic, the
  `analysis-v0.3` HTTP route, `risk-v0.3`, a live provider smoke, or
  frontend. **A9C — NEWS + Risk/Analysis v3 Integration** owns the
  normalized news event model, the Alpha Vantage `NEWS_SENTIMENT`
  adapter, package-local news settings, the `NEWS` strategy, `AUTO`
  integration with real provider context, `risk-v0.3`,
  `decision-support-analysis-v0.3`, `GET /api/v3/analysis/{symbol}`,
  server-side provider composition, a v2 regression proof, and a
  controlled real-provider smoke before final NEWS acceptance. A9 is not
  `DONE` until A9B and A9C are separately implemented, externally
  reviewed, and accepted.
- **Live provider acceptance:** A9A/A9B/A9C-implementation-tests all at
  Alpha Vantage calls = 0; exactly one controlled live Alpha Vantage
  smoke required before final A9C acceptance, scoped as integration
  evidence only (not performance/profitability/SLA evidence); no faked
  smoke without a real key.
- **Explicit non-scope:** A9 does not own historical win-rate
  evaluation, `backtest-v0.2`, forward lifecycle/outcomes, A11
  persistence, Performance analytics/UI, frontend strategy selector,
  Scanner v2, background scheduler, notification delivery, auth,
  caching/rate limiting, provider SLA/failover, Gemini strategy
  selection, ML inference, or R2B model deployment.
- **Research isolation preserved exactly:** `R2C = LOCKED / DO NOT
  RUN`; `Phase 12B = LOCKED / DO NOT RUN`; `2025 MODEL PERFORMANCE =
  UNCONSUMED`; `2026 EXTERNAL HOLDOUT = UNTOUCHED`. `SYSTEMATIC_QUANT`
  must not import `services/engine/research/` or any frozen model
  artifact; no strategy may claim evidence from R2B. A9A read no
  protected research result. No historical guard baseline SHA moved.
- **Network:** no live Binance request. No live Alpha Vantage request.
  No live Gemini request.
- **Documents:** created
  `docs/A9_MULTI_STRATEGY_AUTO_ROUTER_DESIGN.md`,
  `reviews/OPTION_A_A9A_DESIGN_REVIEW_CHECKLIST.md`, and
  `prompts/OPTION_A_A9A_TECHNICAL_DESIGN_PROMPT.md` (this task's own
  prompt, saved verbatim); appended this D117 entry to
  `docs/DECISIONS.md`; updated only living status in
  `CURRENT_PHASE.md`/`docs/ROADMAP.md`/`README.md` (including fixing the
  stale "current implementation task: prompts/PHASE_1_CLAUDE_PROMPT.md"
  statement). D106–D116 and all accepted A0–A8 history are not
  rewritten.
- **Status:** A0–A8 all `DONE / ACCEPTED`. **A9 = `ACTIVE`. A9A =
  `REVIEW_PENDING`** (not accepted by this task). **A9B = `LOCKED`
  pending A9A acceptance. A9C = `LOCKED` pending A9B acceptance. A10–
  A14 = `LOCKED / FUTURE`.** No A9B/A9C runtime implementation was
  started.
- **Date:** 2026-09-21

## D118 — A9A external-review hardening

- **Decision:** close six external-review findings on the D117 A9A
  design (P0=0, P1=4, P2=2), all in one consolidated docs/design-only
  hardening pass. D117 remains authoritative except where explicitly
  hardened here; A9A is still not accepted by this task. Zero
  executable/test/migration/research change. See
  `docs/A9_MULTI_STRATEGY_AUTO_ROUTER_DESIGN.md`'s own D118 annotations
  and `reviews/OPTION_A_A9A_DESIGN_REVIEW_CHECKLIST.md`'s "D118
  external-review hardening" section for full detail.
- **Starting state:** clean working tree, HEAD exactly
  `f902456a60848ec97d9d60b3a2f6e5075dcc6fc5` (D117 — A9A
  `REVIEW_PENDING`) before any edit.
- **Finding P1 — BREAKOUT score symmetry.** The original D117 policy
  gave positive volume/ADX confirmation regardless of breakout
  direction, pulling a strongly-confirmed bearish breakdown toward zero.
  Corrected: bull breakout confirmation (volume/ADX/+DI) now all
  positive; bear breakdown confirmation (volume/ADX/-DI) now all
  negative. Max abs score unchanged at 6. A future A9B test must prove
  a fully-confirmed bull scores exactly `+6` and a fully-confirmed bear
  exactly `-6`.
- **Finding P1 — score/strength semantics.** `max_abs_strategy_score`
  frozen as `int | None`. `signal_strength = abs(strategy_score) * 100
  // max_abs_strategy_score` frozen for every scored, feature-ready
  strategy, with exact per-family maxima: `TREND_FOLLOWING=8`
  (inherited from `trend-baseline-v0.2`'s `max_abs_directional_score`,
  `strategy_score` = the accepted `technical_score`),
  `MEAN_REVERSION=5`, `BREAKOUT=6`, `SYSTEMATIC_QUANT=6`. A fully-
  evaluated `NO_TRADE` may still carry its computed score/strength,
  consistent with accepted A8 behavior. A non-ready `FeatureRow` yields
  `strategy_score = None`/`signal_strength = None` with
  `FEATURES_NOT_READY`. `NEWS v0.1` is frozen intentionally scoreless
  (`strategy_score`/`max_abs_strategy_score`/`signal_strength`/
  `confidence` all `None`) — no invented 100% strength for a directional
  NEWS setup.
- **Common input discipline (explicit).** Frozen for every A9 strategy
  evaluator: `feature_version == "features-v0.2"`, canonical symbol/
  timeframe, server-owned `FeatureRow` identity, finite required numeric
  inputs, no client-authored feature values, non-ready semantics per
  above. `TREND_FOLLOWING` continues to inherit the accepted
  `evaluate_signal_v2()` behavior unmodified.
- **Finding P1 — NEWS temporal/causal alignment.** The original D117
  policy used the latest `FeatureRow`'s raw `return_1` directly as
  "reaction to news," which could attribute a pre-publication price move
  to the article, especially on `H4`/`D1`. Corrected: a server-owned
  `news_reaction_return` is now computed from the closed candle anchored
  at/before `published_at` (`reaction_anchor_close`) against the latest
  closed `analysis_candle`, with explicit `NEWS_AWAITING_POST_PUBLICATION_CANDLE`
  (not yet closed post-publication evidence) and
  `INSUFFICIENT_NEWS_REACTION_HISTORY` (no anchor found) `NO_TRADE`
  reasons for the two edge cases. No future candle is ever read.
  Directional confirmation now requires `volume_zscore20 >= 1.0` AND
  `abs(news_reaction_return) >= 0.5 * atr14_pct`. Explicitly documented
  as a deterministic post-publication market-move rule, not proof the
  article caused the move.
- **Finding P1 — AUTO post-selection semantics.** `AUTO` routing is
  frozen as a family-selection step, not a search for an actionable
  result: apply the priority list once, select exactly one concrete
  family, evaluate it once, and return that result even if `NO_TRADE` —
  never falling through to a lower-priority family merely because the
  selected evaluator returned `NO_TRADE`. The one pre-selection
  exception remains NEWS-provider-unavailable (NEWS is simply not
  eligible for the check, not "selected then found NO_TRADE").
  `SYSTEMATIC_QUANT` as final fallback may itself return `NO_TRADE` as a
  completed selection.
- **Routing audit contract (explicit).** Frozen minimum routing audit
  for `AUTO`: `router_version`/`selection_reason`/`news_status`/
  `news_degradation_reason` (the last `None` when no degradation
  occurred). Manual requests carry `router_version = None` and no
  routing audit. No performance/win-rate data in routing audit.
- **Finding P2 — NEWS item identity/selection.** Exact deterministic
  `event_id` formula frozen: SHA-256 over `"alpha-vantage-news-v0.1\n" +
  symbol + "\n" + trimmed URL + "\n" + published_at (UTC ISO-8601)` — no
  `hash()`, no random UUID. Deterministic candidate selection frozen:
  greatest `published_at`, ties broken by lexicographically smallest
  `event_id`; provider array order never authoritative.
- **Finding P2 — mechanical policy immutability.** All A9 policy
  configuration (strategy thresholds, the NEWS symbol mapping, the
  `StrategyFamily -> strategy_version` registry, the `AUTO` priority
  order, `NEWS_LOOKBACK_SECONDS`, scoring thresholds) frozen to be
  mechanically immutable (frozen Pydantic models, `MappingProxyType`,
  immutable tuples) and not environment-configurable, mirroring A8's
  accepted `RISK_V0_1`/`STYLE_HORIZON_SECONDS` precedent.
- **Requested/selected unavailable semantics (explicit).** Manual `NEWS`
  request with provider unavailable: `requested_strategy_family = NEWS`,
  `selected_strategy_family = NEWS` (unchanged), `strategy_analysis.status
  = UNAVAILABLE`, `decision = None`, risk decision `= None`. `AUTO` with
  NEWS unavailable: `selected_strategy_family` is the selected technical
  family, never `AUTO`, with degradation recorded in the routing audit.
- **A9B/A9C ownership hardening.** A9B explicitly frozen to use only a
  synthetic/provider-neutral `NewsRoutingContext` interface to exercise
  router behavior under NEWS-eligible/NEWS-unavailable conditions — A9B
  must not implement Alpha Vantage parsing/network traffic. A9C
  explicitly owns adapting the real provider into that same interface,
  never redesigning the router's deterministic priority logic. This
  keeps A9B and A9C non-overlapping.
- **Mechanical validation:** zero diff under `services/engine/app/`,
  `services/engine/tests/`, `services/engine/research/`,
  `services/engine/alembic/`, `services/engine/pyproject.toml`,
  `apps/web/`, and `.github/`.
- **Research isolation preserved exactly:** `R2C = LOCKED / DO NOT
  RUN`; `Phase 12B = LOCKED / DO NOT RUN`; `2025 MODEL PERFORMANCE =
  UNCONSUMED`; `2026 EXTERNAL HOLDOUT = UNTOUCHED`. No protected
  research evidence was read, regenerated, reinterpreted, or consumed.
  No historical guard baseline SHA moved.
- **Network:** no live Binance request. No live Alpha Vantage request.
  No live Gemini request.
- **Documents:** hardened
  `docs/A9_MULTI_STRATEGY_AUTO_ROUTER_DESIGN.md` and
  `reviews/OPTION_A_A9A_DESIGN_REVIEW_CHECKLIST.md` in place; created
  `prompts/OPTION_A_A9A_EXTERNAL_REVIEW_HARDENING_PROMPT.md` (this
  task's own prompt, saved verbatim); appended this D118 entry to
  `docs/DECISIONS.md`; updated only living status in `CURRENT_PHASE.md`/
  `docs/ROADMAP.md` as needed. The original D117 prompt
  (`prompts/OPTION_A_A9A_TECHNICAL_DESIGN_PROMPT.md`) is not modified;
  D106–D117 and all accepted A0–A8 history are not rewritten.
- **Status:** A0–A8 all `DONE / ACCEPTED`. **A9 = `ACTIVE`. A9A =
  `REVIEW_PENDING`** (not accepted by this task). **A9B = `LOCKED`.
  A9C = `LOCKED`. A10–A14 = `LOCKED / FUTURE`.** No A9B/A9C runtime
  implementation was started.
- **Date:** 2026-09-21

## D119 — A9A final acceptance / A9B unlocked

- **Decision:** external review of the A9A design (D117 design freeze,
  D118 external-review hardening) returned PASS with P0=0/P1=0/P2=0 —
  no remaining A9A design blocker. Accept A9A on that evidence and
  unlock **A9B — Multi-Strategy Core + AUTO Router** as `UNLOCKED /
  NEXT`. This is a docs-only closeout — zero executable/test/pyproject/
  API/CI/config/research change. See
  `docs/A9_MULTI_STRATEGY_AUTO_ROUTER_DESIGN.md` for the full accepted
  design and `reviews/OPTION_A_A9A_DESIGN_REVIEW_CHECKLIST.md` for the
  closed checklist.
- **Starting state:** clean working tree, HEAD exactly
  `1209040138471a167827059402bf871a7ef98628` (D118 — A9A
  `REVIEW_PENDING`, hardened) before any edit. CI run `35579943712`
  confirmed green on both `engine` and `web` for that exact head before
  editing.
- **Acceptance basis:** D117 design freeze
  (`f902456a60848ec97d9d60b3a2f6e5075dcc6fc5`) + D118 external-review
  hardening (`1209040138471a167827059402bf871a7ef98628`, four P1 and
  two P2 findings closed) + final external review PASS
  (P0=0/P1=0/P2=0) + CI run `35579943712` green on both `engine` and
  `web` for the accepted head
  `1209040138471a167827059402bf871a7ef98628`.
- **Accepted A9A contract, recorded here per the closeout prompt's own
  structure:**
  1. **Architecture** — A9 runtime lives in
     `services/engine/app/multi_strategy/`; A8 remains frozen
     (`features-v0.2`/`trend-baseline-v0.2`/`risk-v0.2`/
     `decision-support-analysis-v0.2`/`GET /api/v2/analysis/{symbol}`),
     no A8 semantic mutation.
  2. **`StrategyFamily`** — exactly `AUTO`/`TREND_FOLLOWING`/
     `MEAN_REVERSION`/`BREAKOUT`/`NEWS`/`SYSTEMATIC_QUANT`, independent
     from `TradingStyle`/`Timeframe`, no compatibility matrix.
  3. **Requested vs. selected identity** — manual: requested ==
     selected; `AUTO`: selected is a concrete family, never `AUTO`;
     manual NEWS-unavailable preserves requested=selected=`NEWS` with
     status `UNAVAILABLE` and no fabricated decision.
  4. **Version identities** — `trend-following-v0.1`/
     `mean-reversion-v0.1`/`breakout-v0.1`/`news-event-response-v0.1`/
     `systematic-quant-rules-v0.1`/`auto-router-v0.1`/`risk-v0.3`/
     `decision-support-analysis-v0.3`; `feature_version` stays
     `features-v0.2`; no ML/probability/calibrated-confidence version.
  5. **Score/strength semantics** —
     `signal_strength = abs(strategy_score) * 100 //
     max_abs_strategy_score` for scored feature-ready strategies; maxima
     `TREND_FOLLOWING=8`/`MEAN_REVERSION=5`/`BREAKOUT=6`/
     `SYSTEMATIC_QUANT=6`; `NEWS` scoreless (all four fields `None`);
     Signal Strength is not probability.
  6. **`BREAKOUT`** — accepted symmetric scoring: bull fully confirmed
     = `+6`, bear fully confirmed = `-6`; BUY≥+4/SELL≤-4.
  7. **NEWS provider boundary** — Alpha Vantage `NEWS_SENTIMENT`,
     server-owned symbol mapping, Gemini/LLM never creates authoritative
     event facts, provider sentiment not direction authority, provider
     failure means `NEWS` unavailable (not fabricated `NO_TRADE`).
  8. **NEWS temporal contract** — `NEWS_LOOKBACK_SECONDS = 21600`;
     `published_at` is article publication time only; direction uses a
     server-owned post-publication `news_reaction_return` from a closed
     `reaction_anchor` candle (`close_time <= published_at`) against
     `analysis_candle.close`, never raw `return_1`, never a future
     candle; explicit `NEWS_AWAITING_POST_PUBLICATION_CANDLE`/
     `INSUFFICIENT_NEWS_REACTION_HISTORY` edge cases; confirmation
     requires `volume_zscore20 >= 1.0` AND
     `abs(news_reaction_return) >= 0.5 * atr14_pct`; provider sentiment
     non-authoritative for BUY/SELL.
  9. **Deterministic news identity** — authoritative article requires
     valid `source`/`title`/`url`/`published_at`; `event_id` is a
     deterministic SHA-256; candidate selection by greatest
     `published_at`, tie-broken by smallest `event_id`; provider array
     order never authoritative.
  10. **`AUTO`** — frozen priority `NEWS`→`BREAKOUT`→
      `TREND_FOLLOWING`→`MEAN_REVERSION`→`SYSTEMATIC_QUANT`;
      deterministic, no Gemini/win-rate/A10-A11 input, no cross-strategy
      score comparison; selects once, evaluates once, returns that
      result even if `NO_TRADE` (no fallback); NEWS-provider-
      unavailable is the sole pre-selection degradation.
  11. **Routing audit** — `router_version`/`selection_reason`/
      `news_status`/`news_degradation_reason` for `AUTO`; `None`/`None`
      for manual requests; no performance metric in routing audit.
  12. **Mechanical policy immutability** — strategy threshold/config
      objects, the NEWS symbol mapping, the
      `StrategyFamily -> strategy_version` registry, the `AUTO` priority
      tuple, `NEWS_LOOKBACK_SECONDS`, and scoring thresholds all frozen
      immutable and not environment-configurable.
- **Accepted implementation split:** **A9B — Multi-Strategy Core + AUTO
  Router** owns the `app/multi_strategy` package foundation,
  `StrategyFamily`, `StrategyDecision`, common input discipline, the
  `TREND_FOLLOWING` wrapper/parity, `MEAN_REVERSION`, `BREAKOUT`,
  `SYSTEMATIC_QUANT`, the deterministic `AUTO` router, routing audit,
  the provider-neutral synthetic `NewsRoutingContext`, policy
  immutability, package registration, and deterministic offline tests —
  it does not implement Alpha Vantage. **A9C — NEWS + Risk/Analysis v3
  Integration** owns normalized authoritative news items, deterministic
  `event_id`, candidate selection, the post-publication reaction
  calculation, the Alpha Vantage `NEWS_SENTIMENT` adapter, package-local
  news settings, the `NEWS` strategy, real-provider→
  `NewsRoutingContext` adaptation, `risk-v0.3`,
  `decision-support-analysis-v0.3`, `GET /api/v3/analysis/{symbol}`,
  server-side provider composition, a v2 regression proof, and a
  controlled live-provider smoke before final concrete NEWS acceptance.
  A9 is not `DONE` until A9B and A9C are separately implemented,
  externally reviewed, and accepted.
- **Research isolation preserved exactly:** `R2C = LOCKED / DO NOT
  RUN`; `Phase 12B = LOCKED / DO NOT RUN`; `2025 MODEL PERFORMANCE =
  UNCONSUMED`; `2026 EXTERNAL HOLDOUT = UNTOUCHED`. No protected
  research evidence was read, regenerated, reinterpreted, or consumed
  by D119.
- **Network:** no live Binance request. No live Alpha Vantage request.
  No live Gemini request.
- **Mechanical validation:** zero diff under `services/engine/app/`,
  `services/engine/tests/`, `services/engine/research/`,
  `services/engine/alembic/`, `services/engine/pyproject.toml`,
  `apps/web/`, and `.github/`.
- **Git:** one docs/status-only acceptance-closeout commit directly on
  the D118 head (`1209040138471a167827059402bf871a7ef98628`)
  (`docs: accept A9 multi-strategy design`), pushed to `origin/main`.
  D109–D118 commits are not amended or rewritten.
- **Status:** A0–A8 all `DONE / ACCEPTED`. **A9A = `DONE / ACCEPTED`.
  A9B = `UNLOCKED / NEXT`** — not yet implemented in this task. **A9C =
  `LOCKED`. A10–A14 = `LOCKED / FUTURE`.** Research status unchanged:
  R2C = `LOCKED / DO NOT RUN`; Phase 12B = `LOCKED / DO NOT RUN`; 2025
  MODEL PERFORMANCE = `UNCONSUMED`; 2026 EXTERNAL HOLDOUT =
  `UNTOUCHED`.
- **Date:** 2026-09-21

## D120 — A9B Multi-Strategy Core + AUTO Router implementation

- **Decision:** implement exactly A9B of the accepted A9A technical
  design (`docs/A9_MULTI_STRATEGY_AUTO_ROUTER_DESIGN.md`) — the new
  sibling package `services/engine/app/multi_strategy/`,
  `StrategyFamily`, the immutable strategy-version registry,
  `StrategyDecision`, common feature-input discipline, the
  `TREND_FOLLOWING` compatibility wrapper, `MEAN_REVERSION`/`BREAKOUT`/
  `SYSTEMATIC_QUANT` v0.1, the deterministic `AUTO` family router,
  routing audit models, the provider-neutral `NewsRoutingContext`, and
  mechanical policy immutability. A9C (Alpha Vantage, the `NEWS`
  strategy, `risk-v0.3`, `decision-support-analysis-v0.3`,
  `GET /api/v3/analysis/{symbol}`) is explicitly not implemented. See
  `docs/A9B_MULTI_STRATEGY_CORE_AUTO_ROUTER.md` for the full
  implementation record and
  `reviews/OPTION_A_A9B_REVIEW_CHECKLIST.md` for the review checklist.
- **Starting state:** clean working tree, HEAD exactly
  `242199dea9b7a97088cb1cabc6a7f9741ee66f61` (D119 — A9A `DONE /
  ACCEPTED`, A9B `UNLOCKED / NEXT`) before any edit. CI run
  `35581326381` confirmed green on both `engine` and `web` for that
  exact head before editing.
- **Package architecture:** a new, flat, additive sibling package
  (`__init__.py`/`domain.py`/`models.py`/`errors.py`/`strategies.py`/
  `router.py`) living entirely outside every frozen legacy path and
  outside A8's own `app/trading_modes/` package; no plugin
  architecture, strategy-factory pattern, dependency-injection
  framework, or abstract base-class hierarchy; dispatch is a plain
  `if`/`elif` chain.
- **`StrategyFamily`:** exactly `AUTO`/`TREND_FOLLOWING`/
  `MEAN_REVERSION`/`BREAKOUT`/`NEWS`/`SYSTEMATIC_QUANT`, independent of
  `TradingStyle`/`Timeframe`, no compatibility matrix.
  `validate_strategy_family()` accepts a `StrategyFamily` directly or a
  strip+case-normalized string.
  `STRATEGY_VERSIONS` (`trend-following-v0.1`/`mean-reversion-v0.1`/
  `breakout-v0.1`/`news-event-response-v0.1`/
  `systematic-quant-rules-v0.1`, `AUTO` deliberately excluded) is a
  `MappingProxyType`-backed registry that rejects item assignment.
- **`StrategyDecision`:** frozen, reuses `app.signals.models.Direction`/
  `Contribution` unmodified; mechanically enforces `strategy_family !=
  AUTO`, exact `strategy_version`/`feature_version` match, `0..100`
  `signal_strength`, `NEWS` full scorelessness, per-family frozen
  `max_abs_strategy_score` (`TREND_FOLLOWING=8`/`MEAN_REVERSION=5`/
  `BREAKOUT=6`/`SYSTEMATIC_QUANT=6`, itself `MappingProxyType`-backed),
  and the exact `signal_strength = abs(score)*100//max_abs_strategy_score`
  formula.
- **`TREND_FOLLOWING` wrapper:** `evaluate_trend_following()` calls the
  accepted, unmodified `evaluate_signal_v2()` and remaps its result —
  no scoring re-ported. Exact parity proven for ready BUY/SELL/NO_TRADE,
  non-ready, and all seven v2 timeframes.
- **`MEAN_REVERSION` v0.1:** `adx14 >= 20` regime gate returns a
  zero-score `NO_TRADE` (`TREND_TOO_STRONG_FOR_MEAN_REVERSION`);
  otherwise Bollinger→RSI→EMA20 contributions in that exact order.
  Fully-confirmed bull `= +5`/`BUY`/strength `100`; fully-confirmed bear
  `= -5`/`SELL`/strength `100` — mechanically proven.
- **`BREAKOUT` v0.1 (symmetric, D118-hardened):** both flags true is an
  input error; neither true is a zero-score `NO_TRADE`
  (`NO_BREAKOUT_EVENT`); bull/bear confirmation contributions are
  exactly sign-symmetric. Fully-confirmed bull `= +6`, fully-confirmed
  bear `= -6` — mechanically proven.
- **`SYSTEMATIC_QUANT` v0.1:** six ordered factors, each `+1`/`-1`/no
  contribution on a tie; no ML, no model loading, no
  `services/engine/research/` import. Full bull `= +6`, full bear `=
  -6` — mechanically proven.
- **`NewsRoutingContext`:** provider-neutral, carries no Alpha Vantage
  knowledge; `UNAVAILABLE` requires `eligible_for_auto=False` and a
  non-empty `degradation_reason`; `AVAILABLE` requires
  `degradation_reason=None` regardless of `eligible_for_auto`
  (available-but-ineligible is explicitly valid).
- **`AUTO` router:** `AUTO_PRIORITY = (NEWS, BREAKOUT, TREND_FOLLOWING,
  MEAN_REVERSION, SYSTEMATIC_QUANT)`, an immutable tuple. `route_auto()`
  is pure family-selection only — never evaluates `NEWS`, never returns
  a `StrategyDecision`, never calls a provider; requires a ready row and
  finite router fields; no score/win-rate/profitability/Gemini/ML input.
  **Select-once/no-fallback mechanically proven:** a row where the
  router selects `TREND_FOLLOWING` via the regime rule, while the
  accepted evaluator independently returns `NO_TRADE` on that same row
  (RSI-extreme-penalty threshold-edge case), still routes to
  `TREND_FOLLOWING` — no fallback to `SYSTEMATIC_QUANT`.
- **Mechanical policy immutability:** strategy config models, both
  `MappingProxyType` registries, `AUTO_PRIORITY`, and every A9B result
  model (`NewsRoutingContext`/`StrategyDecision`/`RoutingAudit`/
  `AutoRoutingDecision`) proven to reject mutation.
- **Packaging:** `services/engine/pyproject.toml` gained exactly one
  entry, `"app.multi_strategy"`; an offline regression proves both the
  registration and that `import app.multi_strategy` succeeds in a
  subprocess run outside the repository with `PYTHONPATH` stripped,
  mirroring the accepted A8B proof.
- **Test evidence:** new tests live only under
  `services/engine/tests/multi_strategy/`; no accepted test under
  `tests/signals/`/`tests/trading_modes/`/`tests/api/test_analysis_v2.py`
  was modified; `pytest -q tests/multi_strategy` — 154 passed;
  `pytest -q tests/signals tests/trading_modes
  tests/api/test_analysis_v2.py` — 355 passed (accepted regressions
  unaffected); `ruff check app/multi_strategy tests/multi_strategy` —
  all checks passed; full engine `pytest -q` run once — see this task's
  final report for the exact count/result.
- **Mechanical validation:** zero diff under
  `services/engine/app/trading_modes/`,
  `services/engine/app/market_data/`, `services/engine/app/features/`,
  `services/engine/app/signals/`, `services/engine/app/risk/`,
  `services/engine/app/backtest/`, `services/engine/app/persistence/`,
  `services/engine/app/reference_quotes/`, `services/engine/app/api/`,
  `services/engine/app/main.py`, `services/engine/app/config.py`,
  `services/engine/app/__init__.py`, `services/engine/alembic/`,
  `services/engine/research/`, `apps/web/`, and `.github/`; the only
  permitted config change is the narrow `pyproject.toml` package-list
  addition.
- **Research isolation preserved exactly:** `R2C = LOCKED / DO NOT
  RUN`; `Phase 12B = LOCKED / DO NOT RUN`; `2025 MODEL PERFORMANCE =
  UNCONSUMED`; `2026 EXTERNAL HOLDOUT = UNTOUCHED`. No protected
  research evidence was read, regenerated, reinterpreted, or consumed.
- **Network:** Binance calls = 0. Alpha Vantage calls = 0. Gemini calls
  = 0. All tests deterministic/offline.
- **Documents:** created
  `docs/A9B_MULTI_STRATEGY_CORE_AUTO_ROUTER.md`,
  `reviews/OPTION_A_A9B_REVIEW_CHECKLIST.md`, and
  `prompts/OPTION_A_A9B_IMPLEMENTATION_PROMPT.md` (this task's own
  prompt, saved verbatim); appended this D120 entry to
  `docs/DECISIONS.md`; updated only living status in `CURRENT_PHASE.md`
  and `docs/ROADMAP.md`. The accepted A9A design document
  (`docs/A9_MULTI_STRATEGY_AUTO_ROUTER_DESIGN.md`) was not modified.
  D109–D119 and all accepted A0–A8 history are not rewritten.
- **Status:** A0–A8 all `DONE / ACCEPTED`. **A9 = `ACTIVE`. A9A = `DONE
  / ACCEPTED`. A9B = `REVIEW_PENDING`** (not accepted by this task).
  **A9C = `LOCKED`. A10–A14 = `LOCKED / FUTURE`.** No A9C runtime
  implementation was started. Research status unchanged: R2C =
  `LOCKED / DO NOT RUN`; Phase 12B = `LOCKED / DO NOT RUN`; 2025 MODEL
  PERFORMANCE = `UNCONSUMED`; 2026 EXTERNAL HOLDOUT = `UNTOUCHED`.
- **Date:** 2026-09-21

## D121 — A9B external-review hardening: README/current-state consistency

- **Decision:** external review of the D120 A9B implementation
  (`docs/A9B_MULTI_STRATEGY_CORE_AUTO_ROUTER.md`,
  `reviews/OPTION_A_A9B_REVIEW_CHECKLIST.md`) returned `P0=0`/`P1=0`/
  `P2=1`. The executable A9B implementation itself passed review with
  no change required. The sole P2 finding was documentation/current-
  state drift: `README.md`'s "Source of truth" block still named the
  A9A technical-design-freeze prompt as the current implementation
  task and stated A9B was `UNLOCKED / NEXT`/not yet implemented — both
  false after D120 — while `CURRENT_PHASE.md`/`docs/ROADMAP.md` already
  correctly stated A9B `REVIEW_PENDING`. This is a small
  documentation/status-only hardening task: no A9B runtime code
  changed, no test changed, A9C is not implemented.
- **Starting state:** clean working tree, HEAD exactly
  `c8407a83e7c42897096248ee61ca0c2b79369b8d` (D120 — A9B implemented,
  `REVIEW_PENDING`) before any edit. CI run `35585064533` confirmed
  green on both `engine` and `web` for that exact head before editing.
- **Fix:** `README.md`'s "Source of truth" block replaced with a
  current-state form pointing at
  `docs/A9B_MULTI_STRATEGY_CORE_AUTO_ROUTER.md`,
  `reviews/OPTION_A_A9B_REVIEW_CHECKLIST.md`, and
  `prompts/OPTION_A_A9B_IMPLEMENTATION_PROMPT.md`, stating A9B was
  implemented in D120 and is currently `REVIEW_PENDING` — without
  claiming A9B accepted or calling A9C next. `README.md`'s "Current
  phase" A9 sentence updated in place (A9B now "implemented (D120) and
  `REVIEW_PENDING`" instead of "now `UNLOCKED / NEXT`, not yet
  implemented"); no other historical phase material in that paragraph
  was rewritten. `CURRENT_PHASE.md` and `docs/ROADMAP.md` were
  confirmed already canonical and were not rewritten.
- **Review evidence recorded:** `reviews/OPTION_A_A9B_REVIEW_CHECKLIST.md`
  gained a "D121 external-review hardening" section recording the
  D120 review result (`P0=0`/`P1=0`/`P2=1`), the sole finding (stale
  README current-state text), that the executable implementation
  required no change, and that README is now aligned to the canonical
  `CURRENT_PHASE.md` state.
  `docs/A9B_MULTI_STRATEGY_CORE_AUTO_ROUTER.md` gained a short new
  section (§21) recording the same closure with zero runtime/test
  semantic change; its status line now reads `REVIEW_PENDING (D120,
  hardened D121)`.
- **Mechanical validation:** `git diff --check`, `git diff --name-only`,
  and `git status --short` confirm zero diff under
  `services/engine/app/`, `services/engine/tests/`,
  `services/engine/pyproject.toml`, `services/engine/research/`,
  `services/engine/alembic/`, `apps/web/`, and `.github/` against the
  starting SHA. No pytest/ruff rerun — the green D120 CI
  (`35585064533`) is the executable regression evidence for this
  docs-only pass.
- **Research isolation preserved exactly:** `R2C = LOCKED / DO NOT
  RUN`; `Phase 12B = LOCKED / DO NOT RUN`; `2025 MODEL PERFORMANCE =
  UNCONSUMED`; `2026 EXTERNAL HOLDOUT = UNTOUCHED`. No protected
  research evidence was read, regenerated, reinterpreted, or consumed.
- **Network:** Binance calls = 0. Alpha Vantage calls = 0. Gemini calls
  = 0.
- **Documents:** created
  `prompts/OPTION_A_A9B_EXTERNAL_REVIEW_HARDENING_PROMPT.md` (this
  task's own prompt, saved verbatim); appended this D121 entry to
  `docs/DECISIONS.md`; updated `README.md`,
  `reviews/OPTION_A_A9B_REVIEW_CHECKLIST.md`, and
  `docs/A9B_MULTI_STRATEGY_CORE_AUTO_ROUTER.md`. `CURRENT_PHASE.md` and
  `docs/ROADMAP.md` were not modified (already canonical). D109–D120
  and all accepted A0–A9A history are not rewritten.
- **Git:** one docs/status-only hardening commit directly on the D120
  head (`c8407a83e7c42897096248ee61ca0c2b79369b8d`)
  (`docs: align A9B review status`), pushed to `origin/main`.
- **Status:** A0–A8 all `DONE / ACCEPTED`. **A9 = `ACTIVE`. A9A = `DONE
  / ACCEPTED`. A9B = `REVIEW_PENDING`** (not accepted by this task).
  **A9C = `LOCKED`. A10–A14 = `LOCKED / FUTURE`.** Research status
  unchanged: R2C = `LOCKED / DO NOT RUN`; Phase 12B = `LOCKED / DO NOT
  RUN`; 2025 MODEL PERFORMANCE = `UNCONSUMED`; 2026 EXTERNAL HOLDOUT =
  `UNTOUCHED`.
- **Date:** 2026-09-21

## D122 — A9B final acceptance / A9C unlocked

- **Decision:** external review of the A9B implementation (D120
  runtime implementation, D121 documentation-consistency hardening)
  returned PASS with P0=0/P1=0/P2=0 — no remaining A9B implementation
  or documentation blocker. Accept A9B on that evidence and unlock
  **A9C — NEWS + Risk/Analysis v3 Integration** as `UNLOCKED / NEXT`.
  This is a docs/status-only closeout — zero executable/test/pyproject/
  API/CI/config/research change. See
  `docs/A9B_MULTI_STRATEGY_CORE_AUTO_ROUTER.md` for the full accepted
  implementation record and
  `reviews/OPTION_A_A9B_REVIEW_CHECKLIST.md` for the closed checklist.
- **Starting state:** clean working tree, HEAD exactly
  `c84620a95ac63f90bf19fb2e9953c7371efc701c` (D121 — A9B
  `REVIEW_PENDING`, documentation-hardened) before any edit. CI run
  `35586234913` confirmed green on both `engine` and `web` for that
  exact head before editing.
- **Acceptance basis:** D120 implementation
  (`c8407a83e7c42897096248ee61ca0c2b79369b8d`, CI run `35585064533`
  green on both `engine` and `web`) + D121 documentation-consistency
  hardening (`c84620a95ac63f90bf19fb2e9953c7371efc701c`, one P2 finding
  closed — stale `README.md` current-state text, zero runtime/test
  change — CI run `35586234913` green on both `engine` and `web`) +
  final external review PASS (P0=0/P1=0/P2=0). Accepted head:
  `c84620a95ac63f90bf19fb2e9953c7371efc701c`. Runtime semantics remain
  exactly those delivered in D120.
- **Accepted A9B contract, recorded here per the closeout prompt's own
  structure:**
  1. **`StrategyFamily`** — exactly `AUTO`/`TREND_FOLLOWING`/
     `MEAN_REVERSION`/`BREAKOUT`/`NEWS`/`SYSTEMATIC_QUANT`, no
     compatibility matrix with `TradingStyle`/`Timeframe`; `AUTO`
     remains routing provenance, never a concrete evaluator.
  2. **Version identities** — `trend-following-v0.1`/
     `mean-reversion-v0.1`/`breakout-v0.1`/`news-event-response-v0.1`/
     `systematic-quant-rules-v0.1`/`auto-router-v0.1`; `feature_version`
     stays `features-v0.2`; the concrete
     `StrategyFamily -> strategy_version` registry is mechanically
     immutable (`MappingProxyType`).
  3. **`StrategyDecision` contract** — immutable; never uses `AUTO` as
     a concrete `strategy_family`; `strategy_version` must match the
     selected concrete family; `feature_version = features-v0.2`;
     `confidence = None` (Signal Strength is not probability); scored
     technical-family maxima `TREND_FOLLOWING=8`/`MEAN_REVERSION=5`/
     `BREAKOUT=6`/`SYSTEMATIC_QUANT=6`;
     `signal_strength = abs(strategy_score) * 100 //
     max_abs_strategy_score` for scored evaluations; `NEWS` scoreless
     in the common contract (`strategy_score`/`max_abs_strategy_score`/
     `signal_strength`/`confidence` all `None`); A9B does not implement
     `NEWS` evaluation.
  4. **Technical strategies** — `TREND_FOLLOWING` is a compatibility
     wrapper around the accepted `evaluate_signal_v2` (no duplication/
     retuning of `trend-baseline-v0.2`), exact wrapper parity proven
     across all seven v2 timeframes; `MEAN_REVERSION` (ADX regime gate
     `< 20`, exact frozen BB/RSI/EMA contribution rules, max abs score
     5, BUY≥+4/SELL≤-4); `BREAKOUT` (symmetric directional scoring,
     fully-confirmed bull `+6`/bear `-6`, BUY≥+4/SELL≤-4);
     `SYSTEMATIC_QUANT` (deterministic six-factor rules only, max abs
     score 6, BUY≥+4/SELL≤-4, no ML/XGBoost/sklearn inference/research
     artifact).
  5. **`AUTO` router** — accepted immutable priority `NEWS`→`BREAKOUT`→
     `TREND_FOLLOWING`→`MEAN_REVERSION`→`SYSTEMATIC_QUANT`; deterministic
     family selection only, no score comparison/win-rate lookup/
     performance optimization/Gemini/ML/A10-A11 data; selects exactly
     one family once and does not fall through after the selected
     evaluator later returns `NO_TRADE`; NEWS-provider degradation is
     the only pre-selection skip case.
  6. **`NewsRoutingContext` boundary** — only provider-neutral
     `NewsRoutingStatus` (`AVAILABLE`/`UNAVAILABLE`) and
     `NewsRoutingContext` exist in A9B; no Alpha Vantage HTTP, provider
     parsing, API key, news article model, `event_id`,
     publication-time parsing, post-publication reaction calculation,
     or `NEWS` evaluator — all remain A9C scope.
  7. **Routing audit** — accepted `AUTO` audit identity
     `router_version`/`selection_reason`/`news_status`/
     `news_degradation_reason`; `router_version = auto-router-v0.1`;
     manual technical evaluation has no `AUTO` routing audit; no
     performance metrics participate in routing.
  8. **Policy immutability** — frozen strategy configs;
     `MappingProxyType` strategy-version registry; `MappingProxyType`
     score-scale registry; tuple `AUTO` priority; frozen
     `StrategyDecision`/`NewsRoutingContext`/`RoutingAudit`/
     `AutoRoutingDecision` — behavior cannot silently change under the
     same version identity through runtime mutation.
  9. **Packaging** — accepted flat package
     `services/engine/app/multi_strategy/` (`__init__.py`/`domain.py`/
     `models.py`/`errors.py`/`strategies.py`/`router.py`);
     `pyproject.toml` contains exactly the additional registration
     `app.multi_strategy`; no dependency/project-version change, no
     nested package; installed import regression passed outside the
     source tree with `PYTHONPATH` removed.
- **Test evidence (recorded from D120, not rerun in D122):** `ruff
  check app/multi_strategy tests/multi_strategy` PASS; `pytest -q
  tests/multi_strategy` — 154 passed; accepted A8/strategy regression
  (`pytest -q tests/signals tests/trading_modes
  tests/api/test_analysis_v2.py`) — 355 passed; full engine `pytest -q`
  — 2249 passed, 151 skipped, 0 failed. Pushed CI: D120 run
  `35585064533` (`engine`/`web` both success); D121 run `35586234913`
  (`engine`/`web` both success).
- **Research isolation preserved exactly:** `R2C = LOCKED / DO NOT
  RUN`; `Phase 12B = LOCKED / DO NOT RUN`; `2025 MODEL PERFORMANCE =
  UNCONSUMED`; `2026 EXTERNAL HOLDOUT = UNTOUCHED`. No protected
  research evidence was read, regenerated, reinterpreted, or consumed
  by D122.
- **Network:** no live Binance request. No live Alpha Vantage request.
  No live Gemini request.
- **Mechanical validation:** zero diff under `services/engine/app/`,
  `services/engine/tests/`, `services/engine/pyproject.toml`,
  `services/engine/research/`, `services/engine/alembic/`,
  `apps/web/`, and `.github/`.
- **Git:** one docs/status-only acceptance-closeout commit directly on
  the D121 head (`c84620a95ac63f90bf19fb2e9953c7371efc701c`)
  (`docs: accept A9B multi-strategy core`), pushed to `origin/main`.
  D120–D121 commits are not amended or rewritten.
- **Status:** A0–A8 all `DONE / ACCEPTED`. **A9A = `DONE / ACCEPTED`.
  A9B = `DONE / ACCEPTED`.** A9 = `ACTIVE` — not yet complete. **A9C =
  `UNLOCKED / NEXT`** — not yet implemented in this task. **A10–A14 =
  `LOCKED / FUTURE`.** Research status unchanged: R2C = `LOCKED / DO
  NOT RUN`; Phase 12B = `LOCKED / DO NOT RUN`; 2025 MODEL PERFORMANCE =
  `UNCONSUMED`; 2026 EXTERNAL HOLDOUT = `UNTOUCHED`.
- **Date:** 2026-09-21

## D123 — A9C NEWS + Risk/Analysis v3 implementation

- **Decision:** implement exactly A9C of the accepted A9A technical
  design (`docs/A9_MULTI_STRATEGY_AUTO_ROUTER_DESIGN.md`) — the
  normalized provider-neutral NEWS domain, the deterministic Alpha
  Vantage `NEWS_SENTIMENT` adapter, `risk-v0.3`, `decision-support-
  analysis-v0.3`, and the new `GET /api/v3/analysis/{symbol}` boundary —
  on top of the accepted A9B implementation
  (`docs/A9B_MULTI_STRATEGY_CORE_AUTO_ROUTER.md`, `DONE / ACCEPTED`,
  D122). This is the final A9 implementation slice, but this task does
  not accept A9C and does not mark A9 complete; A10 is not started. See
  `docs/A9C_NEWS_RISK_ANALYSIS_V3.md` for the full implementation
  record and `reviews/OPTION_A_A9C_REVIEW_CHECKLIST.md` for the review
  checklist.
- **Starting state:** clean working tree, HEAD exactly
  `d44c8e9a4af07bf5f1954b4a79b9748d60313126` (D122 — A9B `DONE /
  ACCEPTED`, A9C `UNLOCKED / NEXT`) before any edit. CI run
  `35589885939` confirmed green on both `engine` and `web` for that
  exact head before editing.
- **A9B consumption discipline:** no accepted A9B file
  (`__init__.py`/`domain.py`/`models.py`/`errors.py`/`strategies.py`/
  `router.py`) or test was modified; A9C consumes A9B exclusively
  through its accepted public contracts (`StrategyFamily`,
  `STRATEGY_VERSIONS`, `StrategyDecision`, `NewsRoutingStatus`,
  `NewsRoutingContext`, `RoutingAudit`, `route_auto()`,
  `evaluate_technical_strategy()`); `route_auto()` itself was never
  modified.
- **Version identities:** `RISK_VERSION_V3 = "risk-v0.3"` and
  `DECISION_SUPPORT_ANALYSIS_VERSION_V3 =
  "decision-support-analysis-v0.3"` frozen; `feature_version` stays
  `features-v0.2`; `AUTO_ROUTER_VERSION` stays `auto-router-v0.1`; no
  `features-v0.3`/ML/confidence/probability version exists.
- **Package-local NEWS settings:** `NewsSettings`
  (`app/multi_strategy/settings.py`, frozen `pydantic_settings.
  BaseSettings`) owns only `alpha_vantage_api_key`/
  `alpha_vantage_base_url` (default `https://www.alphavantage.co/query`);
  a missing key is a valid startup state (NEWS provider unavailable,
  never a startup failure); a blank/whitespace-only key normalizes to
  `None`. `app.config` was not modified.
- **NEWS domain:** `NEWS_LOOKBACK_SECONDS = 21_600` and the frozen
  `NEWS_SYMBOL_MAP` (`BTCUSDT`/`ETHUSDT`/`BNBUSDT`/`SOLUSDT` →
  `CRYPTO:BTC`/`CRYPTO:ETH`/`CRYPTO:BNB`/`CRYPTO:SOL`, `MappingProxyType`,
  no reachable mutable backing dict) — the client never supplies the
  ticker. `compute_event_id()` is the one canonical SHA-256 helper over
  `symbol`/`url`/`published_at` (not `fetched_at`, not sentiment, not
  response-array index) — deterministic across separate fetches. `NewsEvent`
  mechanically validates canonical symbol, provider identity, non-empty
  source/title, an `http(s)` URL with a host, exact UTC timestamps, and
  event-id correctness. Duplicate provider items resolve deterministically
  via `(source, title, url)`, never "first response item wins";
  `select_fresh_event()` picks the greatest `published_at` within the
  6-hour window, ties broken by smallest `event_id`, independent of
  provider array order.
- **Alpha Vantage provider:** `AlphaVantageNewsProvider`
  (`app/multi_strategy/news_provider.py`) uses the already-installed
  `httpx` (no new dependency), one bounded timeout, no retries; exact
  request contract (`function=NEWS_SENTIMENT`, mapped `tickers`,
  `time_from`/`time_to` UTC `YYYYMMDDTHHMM`, `sort=LATEST`, `limit=50`,
  `apikey`); `429`→`NEWS_PROVIDER_RATE_LIMITED`, `5xx`/other non-200→
  `NEWS_PROVIDER_UNAVAILABLE`, invalid JSON/missing or non-list
  `feed`/all-malformed non-empty `feed`→`NEWS_PROVIDER_INVALID_RESPONSE`,
  top-level `"Note"`→rate-limited, `"Information"`/`"Error Message"`→
  unavailable; only `title`/`url`/`source`/`time_published` consumed,
  never sentiment fields; no raw provider message or API key ever
  surfaced.
- **`NewsService`:** converts provider outcome to an explicit
  `NewsFetchResult` and never raises to its caller — `provider=None` →
  `NEWS_PROVIDER_NOT_CONFIGURED`.
- **Pure NEWS evaluator:** `evaluate_news()` (no network, no settings,
  no Gemini, no provider sentiment) validates `features-v0.2`, canonical
  symbol/timeframe, readiness, alignment, exact UTC timestamps, a closed
  analysis candle, and finite/non-negative required fields. Provider
  `UNAVAILABLE` never fabricates `NO_TRADE`. No fresh event →
  `NO_FRESH_RELEVANT_NEWS`. `published_at >= analysis_candle.close_time`
  → `NEWS_AWAITING_POST_PUBLICATION_CANDLE`. No trusted anchor →
  `INSUFFICIENT_NEWS_REACTION_HISTORY`. Otherwise
  `news_reaction_return = analysis_candle.close / reaction_anchor.close
  - 1` (`Decimal`, never `FeatureRow.return_1`); direction confirmed only
  when `volume_zscore20 >= 1.0` **and** `abs(news_reaction_return) >=
  0.5 * atr14_pct` **and** the reaction is non-zero. NEWS is scoreless
  in every branch (A9B's own `StrategyDecision` invariant, reused
  unmodified).
- **NEWS → `AUTO` adaptation and select-once reuse:** `eligible_for_auto`
  is `True` only for a directional NEWS decision; for one `AUTO`
  analysis, `evaluate_news()` runs at most once and the accepted
  `route_auto()` runs exactly once — a selected `NEWS` reuses the
  precomputed decision (no second fetch/evaluation, no
  `evaluate_technical_strategy(NEWS)` call); a selected technical family
  calls the accepted `evaluate_technical_strategy()` exactly once; no
  post-selection fallback.
- **`risk-v0.3`:** `evaluate_risk_v3()` ports risk-v0.2's exact
  deterministic geometry independently (no call to `evaluate_risk_v2()`,
  no A8 private helper import), reusing `RISK_V0_1`/
  `STYLE_HORIZON_SECONDS` unmodified; `RiskDecisionV3` preserves the
  full `RiskDecisionV2` contract plus concrete `strategy_family`/
  `strategy_version` (no legacy `style`/`horizon_bars`); a directional
  NEWS decision with `signal_strength=None` still receives a valid,
  complete risk plan. **TREND_FOLLOWING risk parity mechanically
  proven** against `risk-v0.2` for BUY/SELL and all three rejection
  reasons using the real evaluators on both sides — only `risk_version`
  and strategy identity intentionally differ.
- **`decision-support-analysis-v0.3`:** `build_analysis_snapshot_v3()`
  is pure/provider-neutral, reusing `MarketOverview`/`ReferenceQuote`/
  `calculate_features_v2` unmodified; `DecisionSupportAnalysisV3` has no
  `technical_analysis` field (`strategy_analysis` is the v3 surface) and
  mechanically enforces every top-level identity invariant (selected
  never `AUTO`; manual requested==selected/no audit/`router_version`
  `None`; `AUTO` audit+`router_version` present; `AVAILABLE`/
  `UNAVAILABLE` strategy-analysis/risk-scenario coupling). Manual
  technical never touches the NEWS provider; manual `NEWS` never
  fabricates `NO_TRADE` on provider failure; `AUTO` remains `AVAILABLE`
  even when NEWS is unavailable, with degradation recorded in the
  routing audit. Risk composition: strategy unavailable →
  `UNAVAILABLE_STRATEGY`; strategy available + no quote →
  `UNAVAILABLE_NO_REFERENCE_ENTRY` (`candle.close` never substituted);
  strategy available + quote → `AVAILABLE` (even for `NO_TRADE`).
- **HTTP boundary:** `GET /api/v3/analysis/{symbol}` requires
  `timeframe`/`trading_style`/`strategy_family` (missing → `422`); every
  input canonicalized before any provider call (invalid input → zero
  market-data/NEWS/quote traffic); one `reference_time` for market/NEWS/
  quote/composition; manual technical → zero NEWS calls, manual
  `NEWS`/`AUTO` → exactly one NEWS call each, Alpha Vantage never called
  twice; `UnsupportedStrategyFamilyError` → `400`/
  `UNSUPPORTED_STRATEGY_FAMILY`; accepted `MarketDataError`/
  `UnsupportedTradingStyle`/`AnalysisError` codes reused unmodified; NEWS
  provider failure is never an HTTP error; unexpected exception →
  sanitized `500`/`INTERNAL_ERROR`. Trust boundary: only
  `symbol`/`timeframe`/`trading_style`/`strategy_family` are client-
  supplied — every other fake authoritative query value is ignored
  (mechanically tested). Reuses the accepted `ReferenceQuoteService`/
  `BinanceReferenceQuoteProvider` unmodified. No History v3, no
  `sign_artifact()`, no `X-VSignal-History-Capture` header, no Gemini.
- **Packaging:** `services/engine/pyproject.toml` untouched —
  `app.multi_strategy` was already registered by A9B; no new dependency
  (reuses `httpx`).
- **Test evidence:** new tests live only under
  `services/engine/tests/multi_strategy/` (`test_news.py`/
  `test_news_provider.py`/`test_news_settings.py`/`test_risk_v3.py`/
  `test_risk_v3_parity.py`/`test_analysis_v3.py`/`helpers_a9c.py`) and
  `services/engine/tests/api/test_analysis_v3.py`; no accepted A9B/A8/v2
  test was modified; `pytest -q tests/multi_strategy` — 278 passed (154
  accepted A9B unchanged + 124 new A9C); `pytest -q
  tests/api/test_analysis_v3.py` — 33 passed; accepted A8/v2 regression
  `pytest -q tests/trading_modes tests/api/test_analysis_v2.py` — 187
  passed, unaffected; `ruff check` on every new file — all checks
  passed; full engine `pytest -q` run once — see this task's final
  report for the exact count/result.
- **Mechanical validation:** zero diff under the accepted A9B core
  (`app/multi_strategy/__init__.py`/`domain.py`/`models.py`/`errors.py`/
  `strategies.py`/`router.py`), every frozen legacy path
  (`app/trading_modes/`, `app/market_data/`, `app/features/`,
  `app/signals/`, `app/risk/`, `app/reference_quotes/`, `app/analysis/`,
  `app/backtest/`, `app/persistence/`, `app/config.py`,
  `app/__init__.py`), the accepted v1/v2 API files, `pyproject.toml`,
  `services/engine/research/`, `services/engine/alembic/`, `apps/web/`,
  and `.github/`; the only permitted existing-file change is
  `services/engine/app/main.py` (v3 router registration + a narrow
  docstring update).
- **Research isolation preserved exactly:** `R2C = LOCKED / DO NOT
  RUN`; `Phase 12B = LOCKED / DO NOT RUN`; `2025 MODEL PERFORMANCE =
  UNCONSUMED`; `2026 EXTERNAL HOLDOUT = UNTOUCHED`. No protected
  research evidence was read, regenerated, reinterpreted, or consumed.
- **Network:** Binance live calls = 0. Alpha Vantage live calls = 0.
  Gemini calls = 0. All A9C tests are deterministic/offline.
- **Live Alpha Vantage smoke:** `LIVE_ALPHA_VANTAGE_SMOKE =
  PENDING_ACCEPTANCE_GATE` — the accepted A9A contract requires one
  controlled real Alpha Vantage `NEWS_SENTIMENT` smoke before A9C's
  final concrete-provider acceptance; deliberately not performed in
  this implementation task.
- **Documents:** created `docs/A9C_NEWS_RISK_ANALYSIS_V3.md`,
  `reviews/OPTION_A_A9C_REVIEW_CHECKLIST.md`, and
  `prompts/OPTION_A_A9C_IMPLEMENTATION_PROMPT.md` (this task's own
  prompt, saved verbatim); appended this D123 entry to
  `docs/DECISIONS.md`; updated only living status in `CURRENT_PHASE.md`
  and `docs/ROADMAP.md`. The accepted A9A/A9B design/implementation
  documents were not modified. D109–D122 and all accepted A0–A9B
  history are not rewritten.
- **Status:** A0–A8 all `DONE / ACCEPTED`. **A9 = `ACTIVE` / NOT
  COMPLETE. A9A = `DONE / ACCEPTED`. A9B = `DONE / ACCEPTED`. A9C =
  `REVIEW_PENDING`** (not accepted by this task). **A10–A14 = `LOCKED /
  FUTURE`.** No A10 runtime implementation was started. Research status
  unchanged: R2C = `LOCKED / DO NOT RUN`; Phase 12B = `LOCKED / DO NOT
  RUN`; 2025 MODEL PERFORMANCE = `UNCONSUMED`; 2026 EXTERNAL HOLDOUT =
  `UNTOUCHED`.
- **Date:** 2026-09-21

## D124 — A9C external-review single-clock hardening

- **Decision:** external review of the D123 A9C implementation returned
  P0=0/P1=1/P2=0. The one P1 finding: the v3 HTTP orchestration
  intentionally freezes one injected `reference_time` per request, but
  `AlphaVantageNewsProvider._normalize_item()` constructed
  `NewsEvent.fetched_at` with an independent wall-clock call
  (`datetime.now(tz=UTC)`) — making normalized NEWS evidence
  non-deterministic under an injected clock and violating A9C's
  single-request-clock discipline. This is load-bearing because
  `fetched_at` is authoritative metadata reachable through
  `NewsEvaluation` → `NewsEvidence` → `StrategyAnalysisV3` →
  `DecisionSupportAnalysisV3`. See `docs/A9C_NEWS_RISK_ANALYSIS_V3.md`
  §28 for the full closure record and
  `reviews/OPTION_A_A9C_REVIEW_CHECKLIST.md` for the closed checklist
  section.
- **Starting state:** clean working tree, HEAD exactly
  `a7b1a3fead42059405d708f4a943f9a6b29982ea` (D123 — A9C
  `REVIEW_PENDING`) before any edit. CI run `35598924261` confirmed
  green on both `engine` and `web` for that exact head before editing.
- **Fix:** `services/engine/app/multi_strategy/news_provider.py`'s
  `fetch_news()` now passes its own `reference_time` parameter through
  to `_normalize_item()`, which uses it directly as `fetched_at` for
  every normalized event from that fetch — no independent clock call
  remains anywhere in the module. The provider's request time window
  (`time_from`/`time_to`) was already based on the same `reference_time`
  and is unchanged. `compute_event_id()`'s material and every
  duplicate-identity/selection rule are unchanged — `fetched_at` was
  already, and remains, excluded from event identity.
- **Test evidence:** `services/engine/tests/multi_strategy/
  test_news_provider.py` gained `test_fetched_at_equals_injected_
  reference_time` (fetched_at equals the injected reference_time
  exactly), `test_repeated_fetch_with_same_response_is_fully_
  deterministic` (two independent fetches of the same response with the
  same reference_time produce byte-identical `NewsEvent.model_dump()`
  payloads), a hardened `test_duplicate_event_ids_resolve_
  deterministically` (compares the full selected event's `model_dump()`
  between forward/reverse provider order, not just its `source`), and
  `test_news_provider_module_has_no_wall_clock_call` (a narrow
  source-level guard). Focused suite (`test_news_provider.py`/
  `test_news.py`/`test_analysis_v3.py`/`tests/api/test_analysis_v3.py`)
  — 105 passed. `ruff check` on both changed files — all checks passed.
  Full engine `pytest -q` run once — see this task's final report for
  the exact count/result.
- **Mechanical validation:** zero diff under
  `services/engine/app/multi_strategy/news.py`/`settings.py`/`risk.py`/
  `analysis.py`, the accepted A9B core
  (`__init__.py`/`domain.py`/`models.py`/`errors.py`/`strategies.py`/
  `router.py`), `services/engine/app/api/` (no change), every frozen
  legacy path, `services/engine/app/main.py`/`config.py`/`__init__.py`,
  `services/engine/pyproject.toml`, `services/engine/research/`,
  `services/engine/alembic/`, `apps/web/`, and `.github/`. The only
  executable/test diff is
  `services/engine/app/multi_strategy/news_provider.py` and
  `services/engine/tests/multi_strategy/test_news_provider.py`.
- **Research isolation preserved exactly:** `R2C = LOCKED / DO NOT
  RUN`; `Phase 12B = LOCKED / DO NOT RUN`; `2025 MODEL PERFORMANCE =
  UNCONSUMED`; `2026 EXTERNAL HOLDOUT = UNTOUCHED`.
- **Network:** Binance live calls = 0. Alpha Vantage live calls = 0.
  Gemini calls = 0. The controlled live Alpha Vantage smoke was not
  performed in this task.
- **Documents:** created
  `prompts/OPTION_A_A9C_EXTERNAL_REVIEW_HARDENING_PROMPT.md` (this
  task's own prompt, saved verbatim); updated
  `docs/A9C_NEWS_RISK_ANALYSIS_V3.md` (§28) and
  `reviews/OPTION_A_A9C_REVIEW_CHECKLIST.md` (D124 section); appended
  this D124 entry to `docs/DECISIONS.md`. D109–D123 and all accepted
  A0–A9B history are not rewritten.
- **Status:** A0–A8 all `DONE / ACCEPTED`. **A9 = `ACTIVE` / NOT
  COMPLETE. A9A = `DONE / ACCEPTED`. A9B = `DONE / ACCEPTED`. A9C =
  `REVIEW_PENDING`** (not accepted by this task). **A10–A14 = `LOCKED /
  FUTURE`.** `LIVE_ALPHA_VANTAGE_SMOKE = PENDING_ACCEPTANCE_GATE`
  unchanged. Research status unchanged: R2C = `LOCKED / DO NOT RUN`;
  Phase 12B = `LOCKED / DO NOT RUN`; 2025 MODEL PERFORMANCE =
  `UNCONSUMED`; 2026 EXTERNAL HOLDOUT = `UNTOUCHED`.
- **Date:** 2026-09-21

## D125 — A9C controlled live Alpha Vantage provider smoke

- **Decision:** execute the accepted A9A concrete-provider acceptance
  gate — **exactly one** controlled real Alpha Vantage `NEWS_SENTIMENT`
  request — as its own separately authorized task, and record its
  sanitized evidence. The smoke **PASSED**. This task is **not** A9C
  final acceptance and does **not** start A10; it is evidence/docs only
  after the single live call. See
  `docs/A9C_NEWS_RISK_ANALYSIS_V3.md` §29 for the full evidence record
  and `reviews/OPTION_A_A9C_REVIEW_CHECKLIST.md` for the closed
  live-smoke box.
- **Starting state:** clean working tree, HEAD exactly
  `69d35466575ec6f7ac169f4bb7fd233ccf06a404` (D124 — A9C
  `REVIEW_PENDING`, single-clock hardened) before anything. CI run
  `35616914091` confirmed green on both `engine` and `web` for that
  exact head before the live call.
- **Acceptance state entering D125:** D123 implemented A9C; D124 closed
  the sole implementation-review finding; final implementation review
  result **PASS, P0=0/P1=0/P2=0**; the only remaining concrete-provider
  gate was this live smoke.
- **API-key safety gate:** `NewsSettings` was loaded from
  `services/engine/`; the gate confirmed only `bool(alpha_vantage_api_key)`
  and that `alpha_vantage_base_url` exactly equals the official
  `https://www.alphavantage.co/query` endpoint, then proceeded. (An
  earlier attempt at this task on the same head was **blocked** at this
  gate with `BLOCKED_NO_API_KEY` — no HTTP request was made then, and
  the one-request budget was left unspent.) The API key was configured
  locally through the accepted secret-configuration boundary
  (`NewsSettings`, reading `ALPHA_VANTAGE_API_KEY` from the environment
  / a local `.env`); its **value** was never printed to output, never
  written into any log or evidence artifact, never committed to this
  repository, and never written into tracked documentation. No
  `NewsSettings` repr, environment dump, or `apikey`-bearing request URL
  was emitted anywhere.
- **Live smoke evidence (sanitized):** `reference_time =
  2026-09-21T15:57:19.969686+00:00` (one clock value, used for the whole
  call); `symbol = BTCUSDT`; official Alpha Vantage query endpoint;
  `function = NEWS_SENTIMENT`; **exactly one** `NewsService.fetch()`
  call; `result.status = AVAILABLE`; `event_count = 12`; selected fresh
  event `066d9890a4dd664d0344d3dd098246e86427dabefa9695173fcece9645739df2`
  (`published_at = 2026-09-21T15:08:17+00:00`, `source = Cointelegraph`).
  Every one of the 12 normalized live events satisfied `symbol ==
  BTCUSDT`, `provider == ALPHA_VANTAGE_NEWS_SENTIMENT`, a valid
  deterministic `event_id`, a non-empty `source`, a non-empty `title`,
  and **`fetched_at` exactly equal to the single smoke
  `reference_time`** — a direct live validation of the D124 single-clock
  fix, since twelve events normalized from one response would otherwise
  each carry a distinct `datetime.now()` value.
- **Discipline observed:** only the existing application classes were
  used (`NewsSettings` → `AlphaVantageNewsProvider` → `NewsService`),
  with the provider's `httpx` client closed in a `finally` block. No
  retry. No second `service.fetch()`. No separate
  `provider.fetch_news()`. No `curl`. No v3 HTTP endpoint call. No
  Binance, `ReferenceQuote`, or Gemini call. The raw provider payload
  was not printed or retained.
- **Mechanical validation:** zero executable/test/config diff under
  `services/engine/app/`, `services/engine/tests/`,
  `services/engine/pyproject.toml`, `services/engine/research/`,
  `services/engine/alembic/`, `apps/web/`, and `.github/` — D125 after a
  successful smoke is evidence/docs only. No pytest rerun and no local
  CI rerun: D124's green CI (`35616914091`) remains the executable
  regression evidence.
- **Research isolation preserved exactly:** `R2C = LOCKED / DO NOT
  RUN`; `Phase 12B = LOCKED / DO NOT RUN`; `2025 MODEL PERFORMANCE =
  UNCONSUMED`; `2026 EXTERNAL HOLDOUT = UNTOUCHED`.
- **Network:** Alpha Vantage live calls = **1** (exactly the authorized
  budget). Binance live calls = 0. Gemini calls = 0. No other external
  provider call.
- **Documents:** created
  `prompts/OPTION_A_A9C_LIVE_PROVIDER_SMOKE_PROMPT.md` (this task's own
  prompt, saved verbatim); updated
  `docs/A9C_NEWS_RISK_ANALYSIS_V3.md` (§24 and the new §29 evidence
  section) and `reviews/OPTION_A_A9C_REVIEW_CHECKLIST.md` (live-smoke
  box closed, final acceptance boxes deliberately left unchecked);
  appended this D125 entry to `docs/DECISIONS.md`; updated only living
  status in `CURRENT_PHASE.md` and `docs/ROADMAP.md`. D109–D124 and all
  accepted A0–A9B history are not rewritten.
- **Status:** A0–A8 all `DONE / ACCEPTED`. **A9 = `ACTIVE` / NOT
  COMPLETE. A9A = `DONE / ACCEPTED`. A9B = `DONE / ACCEPTED`. A9C =
  `REVIEW_PENDING`** (**not** accepted by this task — passing the
  provider smoke satisfies the concrete-provider gate, not the final
  acceptance closeout). **A10–A14 = `LOCKED / FUTURE`.**
  **`LIVE_ALPHA_VANTAGE_SMOKE = PASSED`.** Research status unchanged:
  R2C = `LOCKED / DO NOT RUN`; Phase 12B = `LOCKED / DO NOT RUN`; 2025
  MODEL PERFORMANCE = `UNCONSUMED`; 2026 EXTERNAL HOLDOUT =
  `UNTOUCHED`.
- **Date:** 2026-09-21

## D126 — A9C post-smoke documentation consistency hardening

- **Decision:** the post-D125 documentation review returned
  **P0=0/P1=0/P2=2**. The D125 controlled live Alpha Vantage smoke
  itself **passed** and is not re-litigated; both findings were
  documentation/current-state consistency only, and both are closed
  here. This is a small documentation/source-docstring task: no live
  provider request, no runtime logic change, A9C not accepted, A10 not
  started. See `docs/A9C_NEWS_RISK_ANALYSIS_V3.md` §30 and
  `reviews/OPTION_A_A9C_REVIEW_CHECKLIST.md`'s D126 section.
- **Starting state:** clean working tree, HEAD exactly
  `d305824a255ca329047cda646c16a19e653de25b` (D125 — A9C
  `REVIEW_PENDING`, `LIVE_ALPHA_VANTAGE_SMOKE = PASSED`) before any
  edit. CI run `35622844193` confirmed green on both `engine` and `web`
  for that exact head before editing.
- **P2-1 closed — stale `app/main.py` module docstring.** The opening
  docstring still asserted that "The required controlled live Alpha
  Vantage smoke remains pending the A9C acceptance gate", which became
  false after D125. It now records: D123 implemented A9C; D124 closed
  the single-clock finding (the provider propagates the one injected
  request `reference_time` into every normalized
  `NewsEvent.fetched_at`); D125's controlled live Alpha Vantage
  `NEWS_SENTIMENT` smoke PASSED using exactly one real provider
  request; A9C remains `REVIEW_PENDING` pending final acceptance; A9 is
  still `ACTIVE`/not complete; A10 remains locked. The change is
  confined to the opening module docstring — mechanically verified as
  **zero diff from `from __future__ import annotations` onward** (the
  file's tail was extracted from both the D125 blob and the working
  tree and compared byte-for-byte), so no import, router registration,
  app version, or other runtime statement changed. `ruff check
  app/main.py` passes.
- **P2-2 closed — over-absolute API-key retention wording.** The D125
  evidence had claimed the key was "never stored" / "not retained
  anywhere", which overstates the real guarantee: the key legitimately
  exists on the operator's machine via the accepted secret-configuration
  boundary. All three current-evidence locations
  (`docs/A9C_NEWS_RISK_ANALYSIS_V3.md` §29,
  `reviews/OPTION_A_A9C_REVIEW_CHECKLIST.md`'s live-smoke box, and the
  D125 entry above) now state the precise, defensible claim: the key
  **was** configured locally through `NewsSettings`
  (`ALPHA_VANTAGE_API_KEY` from the environment / a local `.env`), and
  its **value** was never printed to output, never written into any log
  or evidence artifact, never committed to this repository, and never
  written into tracked documentation; no environment dump, no
  `apikey`-bearing request URL, and no raw provider payload was
  retained. Runtime-sanitization statements elsewhere (the provider
  never leaks the key into an error message or HTTP response — D123
  scope) were reviewed and deliberately left unchanged, being accurate
  and not D125 retention claims.
- **D125 evidence preserved verbatim:** `reference_time =
  2026-09-21T15:57:19.969686+00:00`; `symbol = BTCUSDT`; endpoint
  `https://www.alphavantage.co/query`; `function = NEWS_SENTIMENT`; live
  request count `1`; `result.status = AVAILABLE`; `event_count = 12`;
  selected `event_id =
  066d9890a4dd664d0344d3dd098246e86427dabefa9695173fcece9645739df2`;
  selected `published_at = 2026-09-21T15:08:17+00:00`; selected
  `source = Cointelegraph`; all live `fetched_at` values equal to the
  single `reference_time`; no retry.
- **Mechanical validation:** `git diff --check` clean; the only
  executable-path file touched is `services/engine/app/main.py`, and
  only inside its opening docstring. Zero diff under
  `services/engine/app/multi_strategy/`, `services/engine/app/api/`,
  `services/engine/tests/`, `services/engine/pyproject.toml`,
  `services/engine/research/`, `services/engine/alembic/`, `apps/web/`,
  and `.github/`. No pytest rerun and no provider-smoke rerun — D125's
  green CI (`35622844193`) remains the executable regression evidence.
- **Research isolation preserved exactly:** `R2C = LOCKED / DO NOT
  RUN`; `Phase 12B = LOCKED / DO NOT RUN`; `2025 MODEL PERFORMANCE =
  UNCONSUMED`; `2026 EXTERNAL HOLDOUT = UNTOUCHED`.
- **Network:** Alpha Vantage live calls = **0** (the D125 smoke was not
  rerun). Binance live calls = 0. Gemini calls = 0. The API key was not
  read, printed, or touched; `.env` was not modified.
- **Documents:** created
  `prompts/OPTION_A_A9C_POST_SMOKE_DOC_HARDENING_PROMPT.md` (this
  task's own prompt, saved verbatim); updated
  `services/engine/app/main.py` (docstring only),
  `docs/A9C_NEWS_RISK_ANALYSIS_V3.md` (§29 wording + new §30 closure
  note), and `reviews/OPTION_A_A9C_REVIEW_CHECKLIST.md` (D126 section;
  final acceptance boxes deliberately left unchecked); appended this
  D126 entry and corrected the D125 entry's key wording in
  `docs/DECISIONS.md`. `README.md`/`CURRENT_PHASE.md`/`docs/ROADMAP.md`
  were reviewed and left unmodified — no direct contradiction was
  present in them. D109–D125 history is otherwise not rewritten.
- **Status:** A0–A8 all `DONE / ACCEPTED`. **A9 = `ACTIVE` / NOT
  COMPLETE. A9A = `DONE / ACCEPTED`. A9B = `DONE / ACCEPTED`. A9C =
  `REVIEW_PENDING`** (not accepted by this task). **A10–A14 = `LOCKED /
  FUTURE`.** **`LIVE_ALPHA_VANTAGE_SMOKE = PASSED`** unchanged.
  Research status unchanged: R2C = `LOCKED / DO NOT RUN`; Phase 12B =
  `LOCKED / DO NOT RUN`; 2025 MODEL PERFORMANCE = `UNCONSUMED`; 2026
  EXTERNAL HOLDOUT = `UNTOUCHED`.
- **Date:** 2026-09-22

## D127 — A9C + A9 final acceptance / A10 unlocked

- **Decision:** **A9C — NEWS + Risk/Analysis v3 Integration is `DONE /
  ACCEPTED`**, and with A9A (D119) and A9B (D122) already accepted,
  **A9 — Multi-Strategy Engine + Deterministic AUTO Router is `DONE /
  ACCEPTED`** as a whole. **A10 — Historical Signal Evaluation v2 is
  `UNLOCKED / NEXT`** and is **not** implemented here. This task is
  acceptance/status documentation only: no A9C runtime semantics
  changed, no Alpha Vantage request was made, and no A10 runtime
  implementation was started. See `docs/A9C_NEWS_RISK_ANALYSIS_V3.md`
  §31 and the closed final acceptance gate in
  `reviews/OPTION_A_A9C_REVIEW_CHECKLIST.md`.
- **Starting state:** clean working tree, HEAD exactly
  `e3ad6016722160c0fd526086b83739fb8bf387d7` (D126) before any edit. CI
  run `35624057945` verified for that exact `headSha` with both
  `engine` and `web` `completed`/`success` and overall conclusion
  `success` — the final regression gate for the accepted head.
- **Accepted A9C head:** `e3ad6016722160c0fd526086b83739fb8bf387d7`.
  **Acceptance lineage:** D123 runtime implementation → D124
  external-review single-clock hardening → D125 controlled live provider
  evidence → D126 post-smoke documentation consistency hardening. D127
  itself is acceptance/status documentation only.
- **Final implementation / external-review result: PASS —
  P0 = 0 / P1 = 0 / P2 = 0.** No remaining A9C acceptance blocker.
  **`LIVE_ALPHA_VANTAGE_SMOKE = PASSED`.**
- **Accepted A9C scope:** the provider-neutral normalized NEWS domain;
  the deterministic Alpha Vantage `NEWS_SENTIMENT` adapter; the exact
  immutable server-owned crypto ticker mapping; deterministic event
  identity; deterministic fresh-event selection; stable provider
  degradation semantics; the scoreless `NEWS` `StrategyDecision`;
  post-publication reaction confirmation; deterministic `NEWS` → `AUTO`
  adaptation; select-once / no-fallback `AUTO` reuse; `risk-v0.3`;
  TREND_FOLLOWING `risk-v0.2` parity; `decision-support-analysis-v0.3`;
  `GET /api/v3/analysis/{symbol}`; the `ReferenceQuote` trust boundary;
  v1/v2 coexistence; the single injected request clock; and one
  controlled real Alpha Vantage provider smoke.
- **D125 live-provider evidence (recorded, unchanged):** `reference_time
  = 2026-09-21T15:57:19.969686+00:00`; `symbol = BTCUSDT`; endpoint
  `https://www.alphavantage.co/query`; `function = NEWS_SENTIMENT`;
  Alpha Vantage live request count `1`; `result.status = AVAILABLE`;
  `event_count = 12`; selected fresh `event_id =
  066d9890a4dd664d0344d3dd098246e86427dabefa9695173fcece9645739df2`;
  selected fresh `published_at = 2026-09-21T15:08:17+00:00`; selected
  fresh `source = Cointelegraph`; all 12 normalized events satisfied
  `fetched_at ==` the one injected `reference_time`; no retry; Binance
  live during D125 = 0; Gemini during D125 = 0. This is concrete-provider
  integration evidence only — **no** profitability claim and **no** NEWS
  predictive-accuracy claim is made from it.
- **Scope of the acceptance:** integration, determinism, and contract
  correctness. It does **not** imply autonomous-trading validation,
  profitability, or a global "VSignal accuracy" claim.
- **Preserved accepted product contract:** `StrategyFamily` =
  `AUTO`/`TREND_FOLLOWING`/`MEAN_REVERSION`/`BREAKOUT`/`NEWS`/
  `SYSTEMATIC_QUANT`; `TradingStyle` stays separate from strategy; all 4
  TradingStyles × 7 Timeframes remain valid with no compatibility
  matrix; `AUTO` is deterministic server-side routing; `NEWS` uses
  authoritative provider data plus deterministic market-reaction
  confirmation; `SYSTEMATIC_QUANT` is deterministic rules-based, not ML;
  `Signal Strength` is not a probability.
- **Preserved version identities (no new version created):**
  `features-v0.2`; `trend-following-v0.1`; `mean-reversion-v0.1`;
  `breakout-v0.1`; `news-event-response-v0.1`;
  `systematic-quant-rules-v0.1`; `auto-router-v0.1`; `risk-v0.3`;
  `decision-support-analysis-v0.3`.
- **Secret handling (D126 wording preserved):** the Alpha Vantage API
  key was configured locally through the accepted secret-configuration
  boundary (`NewsSettings`); its **value** was never printed, never
  written into any log or evidence artifact, never committed to this
  repository, and never written into tracked documentation; no
  environment dump was produced; no `apikey`-bearing request URL was
  retained; the raw provider payload was not retained. D127 did not
  read, print, or modify the key, and `.env` was not touched.
- **Mechanical validation:** `git diff --check` clean. Zero diff against
  `e3ad6016722160c0fd526086b83739fb8bf387d7` under
  `services/engine/app/multi_strategy/`, `services/engine/app/api/`,
  `services/engine/tests/`, `services/engine/pyproject.toml`,
  `services/engine/research/`, `services/engine/alembic/`, `apps/web/`,
  and `.github/`. The only executable-path file touched is
  `services/engine/app/main.py`, and only inside its opening module
  docstring — mechanically verified as zero diff from `from __future__
  import annotations` onward. No pytest rerun, no provider-test rerun,
  and no live smoke: D126's green CI (`35624057945`) is the executable
  regression evidence for the accepted head.
- **Research isolation preserved exactly:** `R2C = LOCKED / DO NOT
  RUN`; `Phase 12B = LOCKED / DO NOT RUN`; `2025 MODEL PERFORMANCE =
  UNCONSUMED`; `2026 EXTERNAL HOLDOUT = UNTOUCHED`. Unlocking A10 does
  not authorize opening any of those protected artifacts.
- **Network:** Alpha Vantage live calls = **0** (the D125 smoke was not
  rerun; that single request remains the accepted live provider
  evidence). Binance live calls = 0. Gemini calls = 0.
- **Documents:** created
  `prompts/OPTION_A_A9C_A9_ACCEPTANCE_CLOSEOUT_PROMPT.md` (this task's
  own prompt, saved verbatim); updated
  `docs/A9C_NEWS_RISK_ANALYSIS_V3.md` (new §31 acceptance section),
  `reviews/OPTION_A_A9C_REVIEW_CHECKLIST.md` (final acceptance gate
  closed on genuine review + live-smoke evidence),
  `services/engine/app/main.py` (opening module docstring only),
  `docs/ROADMAP.md`, `CURRENT_PHASE.md`, and `README.md`; appended this
  D127 entry to `docs/DECISIONS.md`. D117–D126 history is not rewritten.
- **Status:** **A0–A9 all `DONE / ACCEPTED`** — specifically A9A =
  `DONE / ACCEPTED`, A9B = `DONE / ACCEPTED`, A9C = `DONE / ACCEPTED`,
  and A9 complete. **A10 = `UNLOCKED / NEXT`** (not implemented).
  **A11–A14 = `LOCKED / FUTURE`.**
  **`LIVE_ALPHA_VANTAGE_SMOKE = PASSED`.** Research status unchanged:
  R2C = `LOCKED / DO NOT RUN`; Phase 12B = `LOCKED / DO NOT RUN`; 2025
  MODEL PERFORMANCE = `UNCONSUMED`; 2026 EXTERNAL HOLDOUT =
  `UNTOUCHED`.
- **Date:** 2026-09-22

## D128 — Supervisor Signal AI demo surface + Vercel deployment preparation

- **Decision:** add a new sibling supervisor-demo surface, `/signal-ai`,
  over the already-accepted A9 v3 analysis boundary
  (`GET /api/v3/analysis/{symbol}`), plus a same-origin v3 BFF and the
  Vercel deployment configuration for both services, so the accepted A9
  multi-strategy Signal AI becomes genuinely testable by the supervisor
  through a public web URL. **This is an operational/deployment
  decision, not a phase acceptance.** It is explicitly **not A10**: no
  Historical Signal Evaluation v2 runtime was started. See
  `docs/SUPERVISOR_SIGNAL_AI_DEMO_DEPLOYMENT.md` and
  `prompts/OPTION_A_SUPERVISOR_SIGNAL_AI_VERCEL_DEPLOYMENT_PROMPT.md`.
- **Starting state:** clean working tree, HEAD exactly
  `2141f07cac5d2916b0dd82702b44342c1c7a7c4b` (D127 — A9C and A9 accepted,
  A10 unlocked) before any edit. CI run `35685112543` verified for that
  exact `headSha` with both `engine` and `web` `completed`/`success` and
  overall conclusion `success`.
- **Why a new surface, not a change to the accepted page.** The accepted
  A4 Analysis page (`/`) selects only symbol + the three-timeframe v1
  subset, consumes the v1 `DecisionSupportAnalysis` contract via
  `/api/analysis/{symbol}`, and exposes neither `trading_style` nor
  `strategy_family` nor requested-vs-selected strategy identity — it does
  not exercise A9 at all. Rather than silently redefine that accepted
  page's semantics, D128 adds `/signal-ai` alongside it. `/`, `/scanner`,
  `/history`, and `/chart-review` are unchanged and still pass their
  accepted regressions.
- **Frontend v3 contract** (`apps/web/lib/contracts/analysisV3.ts`):
  a strict (`.strict()`) mirror of the accepted engine
  `DecisionSupportAnalysisV3` — `StrategyDecision`, `RoutingAudit`,
  `NewsEvent`/`NewsEvidence`, `RiskDecisionV3`, `RiskScenarioV3`,
  `AnalysisVersionsV3`. Nothing is cast from unknown JSON; an unexpected
  field is a validation failure, not a silent drop. `selected_strategy_family`
  is typed to exclude `AUTO`, mirroring the accepted A9A/A9B invariant.
  Authoritative prices stay `decimalString` (never parsed to a JS float
  as the canonical value). The v3 artifact is kept separate from the v1
  schema and is never forced through it.
- **Same-origin BFF** (`apps/web/app/api/v3/analysis/[symbol]/route.ts`):
  validates `symbol`/`timeframe`/`trading_style`/`strategy_family`
  against the accepted domain **before** any upstream fetch, forwards
  exactly those four canonical values and nothing else, validates the
  upstream body against the strict v3 schema, and sanitizes upstream
  errors. The browser never calls the engine directly and never learns
  the engine origin; the engine base URL stays server-only (no
  `NEXT_PUBLIC_` form) and is read at request time inside
  `lib/server/engineFetch.ts`. A new route-specific transport ceiling,
  `ANALYSIS_V3_BFF_TIMEOUT_MS = 45_000`, sits above the v1 analysis
  ceiling because a `NEWS`/`AUTO` request additionally performs one
  server-side provider acquisition — a frontend safety ceiling only, not
  an SLO, deliberately generous enough that a legitimate graceful NEWS
  degradation (HTTP 200 with a recorded reason) reaches the browser
  instead of being masked by a premature sanitized 504. No History
  capture header is forwarded: v1/v3 artifact compatibility is unproven.
- **Demo UX invariants:** `NO_TRADE` is rendered as `NO_TRADE`, never
  relabeled "HOLD"; `NEWS` is scoreless by accepted contract, so a null
  `strategy_score`/`max_abs_strategy_score`/`signal_strength` renders as
  an explicit "tidak berlaku" state and **never** as a fabricated `0`;
  provider news sentiment is never displayed and never presented as the
  trade direction; an unavailable risk scenario shows its real stable
  status (`UNAVAILABLE_NO_REFERENCE_ENTRY`/`UNAVAILABLE_STRATEGY`) rather
  than a fabricated entry derived from the candle close; an `AUTO`
  request explicitly shows `Auto selected: <family>` with the selection
  reason and router version. Race safety reuses the accepted A4
  discipline (monotonic request id + `AbortController`); any of the four
  selections changing aborts the in-flight request and invalidates the
  displayed result. The mandatory non-dismissible disclosure is always
  visible, and no validated-profitability, guaranteed-accuracy,
  autonomous-trading, or global-win-rate claim is made anywhere.
- **Engine deployment preparation only:** `services/engine/pyproject.toml`
  gained `[tool.vercel] entrypoint = "app.main:app"`, pointing Vercel's
  native FastAPI runtime at the one canonical accepted application
  object — no second FastAPI application, no duplicated router
  registration, no deployment wrapper module. `services/engine/.vercelignore`
  keeps `research/`, `tests/`, `scripts/`, `alembic/`, `.venv/`, `.env*`,
  and build caches out of the production bundle. `.vercel/` was added to
  `.gitignore`. **Zero engine runtime change:** no strategy, risk, NEWS,
  router, analysis, or route logic was touched, and no new version
  identity was created.
- **Validation:** `pnpm lint` PASS; `pnpm typecheck` PASS;
  `pnpm test:run` **313 passed** (22 files, including 49 new v3 tests —
  contract, BFF, and page); `pnpm build` PASS (`/signal-ai` and
  `/api/v3/analysis/[symbol]` both present); `pnpm test:e2e` **29
  passed** (8 new `/signal-ai` scenarios plus every accepted legacy
  scenario still green). New coverage proves: all 4 symbols / 7
  timeframes / 4 trading styles / 6 strategy families offered; exact BFF
  query forwarding with spoofed authoritative parameters rejected;
  invalid symbol/timeframe/style/family rejected before any engine
  fetch; malformed or extra-field engine responses rejected as sanitized
  502; `selected_strategy_family` never `AUTO`; `AUTO` requested !=
  selected accepted; NEWS nullable-score semantics; loading state and
  CTA disabling; a stale in-flight response unable to overwrite a newer
  selection; BUY/SELL/NO_TRADE rendering; risk-unavailable rendering;
  and the mandatory disclosure. Engine suite deliberately not rerun —
  no engine runtime file changed.
- **Deployment status: `BLOCKED_PENDING_OPERATOR_VERCEL_AUTH`.** The
  Vercel CLI is not installed on the task machine (`vercel --version` /
  `vercel whoami` -> command not found), and authenticating requires an
  interactive browser login unavailable to this session. Per the D128
  prompt's own stop rule, deployment halted **before any deploy
  attempt**: no Vercel project was created, no environment variable was
  configured, no production URL exists, and none was invented. Required
  operator steps are recorded in
  `docs/SUPERVISOR_SIGNAL_AI_DEMO_DEPLOYMENT.md` §9.
- **Secrets:** no API key value was read, printed, echoed, committed,
  written into documentation, or placed in a command line. Only
  environment variable **names** are documented
  (`ALPHA_VANTAGE_API_KEY`, `GEMINI_API_KEY`, `VSIGNAL_ENGINE_BASE_URL`).
  `ALPHA_VANTAGE_API_KEY` remains server-side only and must be entered by
  the operator directly in Vercel; it is never exposed to the web project
  and never prefixed `NEXT_PUBLIC_`. `DATABASE_URL` and
  `VSIGNAL_HISTORY_SIGNING_KEY` were not invented — History is not part
  of this demo surface. No `.env` file is tracked; no `.vercel/`
  directory is tracked.
- **Network:** Alpha Vantage live calls performed by D128 = **0**; the
  D125 smoke was not rerun. Binance live = 0 and Gemini = 0 (every test
  stubs the engine at the BFF boundary). The planned production smoke is
  `TREND_FOLLOWING` only — `NEWS`/`AUTO` are deliberately excluded from
  the automated deployment smoke so it cannot trigger a live Alpha
  Vantage request.
- **Research isolation preserved exactly:** `R2C = LOCKED / DO NOT
  RUN`; `Phase 12B = LOCKED / DO NOT RUN`; `2025 MODEL PERFORMANCE =
  UNCONSUMED`; `2026 EXTERNAL HOLDOUT = UNTOUCHED`. No protected
  research artifact was read, modified, or deployed; `research/` is
  excluded from the engine deployment bundle.
- **Status unchanged by this task:** A0-A9 remain `DONE / ACCEPTED` —
  **A9 accepted semantics are not altered by D128**. **A10 remains
  `UNLOCKED / NEXT` and was NOT started.** A11-A14 remain `LOCKED /
  FUTURE`. `LIVE_ALPHA_VANTAGE_SMOKE = PASSED` unchanged. D128 is an
  operational/deployment decision and must not be described as A10.
- **Date:** 2026-09-22

## D128 (continued) — deployment executed

This continues the D128 entry above rather than replacing it; that
entry's `BLOCKED_PENDING_OPERATOR_VERCEL_AUTH` status is now superseded.
The operator authenticated the Vercel CLI and deployment proceeded from
the committed implementation head.

- **`D128_DEPLOYMENT_STATUS = DEPLOYED`.**
- **Gate re-verified before deploying:** clean tree, HEAD exactly
  `9e6b85987b4ef94420c8ebad9cbfb681a489ce3d`, GitHub CI run
  `35687724466` `completed`/`success` on both `engine` and `web`.
  Vercel CLI 59.25.0 authenticated as `viqahh`, team
  `viqahhs-projects` (Hobby).
- **Deployed surfaces:** engine `vsignal-engine` ->
  `https://vsignal-engine.vercel.app` (root `services/engine`, framework
  preset `FastAPI`, canonical `app.main:app`, no second application);
  web `vsignal-web` -> `https://vsignal-web.vercel.app` (root
  `apps/web`). Supervisor demo URL:
  `https://vsignal-web.vercel.app/signal-ai`. Both are permanent
  production aliases.
- **Deployment-only region fix (the one change made during deployment).**
  The first production deploy landed in Vercel's default `iad1` (US
  East) and Binance geo-blocks US egress, so the smoke returned the
  engine's own sanitized `MARKET_DATA_UNAVAILABLE` / `unexpected Binance
  status (HTTP 451)`. This was a genuine deployment-compatibility
  issue, resolved by adding `services/engine/vercel.json` with
  `{"regions": ["sin1"]}` and redeploying. It is deployment
  configuration only: **zero** runtime-logic, strategy, risk, NEWS,
  router, analysis, route, test, or version change, and no accepted A9
  semantics were touched. `services/engine/.gitignore` (`.vercel`,
  `.env*`) was generated by `vercel link` and is committed as a
  protective ignore file.
- **Production verification, all PASS:**
  `GET https://vsignal-engine.vercel.app/health` ->
  `{"status":"ok","service":"vsignal-engine"}`; the single
  `TREND_FOLLOWING` deployment smoke
  (`BTCUSDT`/`H1`/`DAY_TRADE`/`TREND_FOLLOWING`) returned a valid
  `decision-support-analysis-v0.3` with `strategy_analysis.status =
  AVAILABLE`, `direction = BUY`, `strategy_score = 6` of
  `max_abs_strategy_score = 8` -> `signal_strength = 75`,
  `risk_scenario.status = AVAILABLE`; `GET /signal-ai` returned `200`
  publicly; and the full browser -> Next.js BFF -> deployed FastAPI
  engine flow succeeded in ~1.4 s, rendered in a real browser from a
  clean context as `BUY`, requested = selected = `Trend Following`,
  strength `75 / 100`, with the mandatory disclosure visible.
- **NEWS/AUTO were NOT used for the deployment smoke**, and
  **Alpha Vantage live calls performed by D128 = 0** — mechanically
  evidenced by the smoke response itself carrying `routing_audit = null`
  and `news_evidence = null`, so neither the `AUTO` router nor the NEWS
  provider participated. The D125 smoke was not rerun. Gemini calls = 0.
- **Deployment Protection:** Vercel SSO applies only to the immutable
  per-deployment URLs; the production aliases are public by default, so
  **no protection setting was weakened and team-wide security was not
  touched**. Public access was verified unauthenticated (`200`, no
  redirect to `vercel.com/sso-api`).
- **Outstanding operator action:** `ALPHA_VANTAGE_API_KEY` is **not yet
  configured** on `vsignal-engine`. Per the task's own stop rule,
  NEWS-capable deployment verification was **not** performed. The
  technical families (`TREND_FOLLOWING`/`MEAN_REVERSION`/`BREAKOUT`/
  `SYSTEMATIC_QUANT`) are fully working in production; `NEWS`/`AUTO`
  will degrade honestly as `NEWS_PROVIDER_NOT_CONFIGURED` until the key
  is added. Exact dashboard location is recorded in
  `docs/SUPERVISOR_SIGNAL_AI_DEMO_DEPLOYMENT.md` §9.
- **Secrets:** no API key value was read, printed, echoed, committed,
  documented, or placed on a command line. Only names are recorded
  (`ALPHA_VANTAGE_API_KEY`, `GEMINI_API_KEY`,
  `VSIGNAL_ENGINE_BASE_URL`). `VSIGNAL_ENGINE_BASE_URL` was set on
  `vsignal-web` for Production as a server-only secret via stdin, never
  as a command-line argument and never with a `NEXT_PUBLIC_` prefix. The
  `.vercel/` directories and the CLI-generated `.env.local` files
  (short-lived `VERCEL_OIDC_TOKEN`) are git-ignored and uncommitted.
- **Research isolation preserved exactly:** `R2C = LOCKED / DO NOT
  RUN`; `Phase 12B = LOCKED / DO NOT RUN`; `2025 MODEL PERFORMANCE =
  UNCONSUMED`; `2026 EXTERNAL HOLDOUT = UNTOUCHED`. `research/` is
  excluded from the deployed engine bundle by `.vercelignore`.
- **Status unchanged:** **A9 remains `DONE / ACCEPTED`** with its
  accepted semantics unaltered. **A10 remains `UNLOCKED / NEXT` and was
  NOT started.** A11-A14 remain `LOCKED / FUTURE`.
  `LIVE_ALPHA_VANTAGE_SMOKE = PASSED` unchanged. Deploying a demo of an
  accepted engine implies **no** predictive-accuracy, win-rate, or
  profitability claim.
- **Date:** 2026-09-22

## D128 (continued) — production NEWS provider verification

- **`ALPHA_VANTAGE_API_KEY` is configured** on `vsignal-engine`
  (Production, type `Secret`, value Hidden — never read, printed,
  echoed, or passed on a command line by this task; no environment dump
  was produced), and the engine was redeployed by the operator.
- **One controlled manual NEWS verification against the deployed engine**
  (`BTCUSDT`/`H1`/`DAY_TRADE`/`strategy_family=NEWS`) plus **one through
  the public page**. `AUTO` was **not** run and the historical D125
  smoke was **not** repeated.
- **Result:** `strategy_analysis.status = AVAILABLE`,
  `unavailable_reason = null`, decision `strategy_family = NEWS`,
  `direction = NO_TRADE`, `quality_reasons = ["NO_FRESH_RELEVANT_NEWS"]`.
  **The provider is configured and answered** — the state is the
  accepted reason code `NO_FRESH_RELEVANT_NEWS`, **not**
  `NEWS_PROVIDER_NOT_CONFIGURED`; by the accepted A9C contract the
  engine cannot report an `AVAILABLE` NEWS analysis without a successful
  provider fetch.
- **NEWS remained scoreless** exactly as the accepted contract requires:
  `strategy_score = null`, `max_abs_strategy_score = null`,
  `signal_strength = null`, `confidence = null`.
- **Evidence fields satisfy the accepted A9C contract:**
  `news_evidence = null`, correct because no fresh relevant event was
  selected, so no event identity/publication/reaction claim is asserted.
  `routing_audit = null` and `versions.router_version = null` prove the
  `AUTO` router did not participate. `risk_scenario.status = AVAILABLE`
  on a real `BINANCE_SPOT_LAST_TRADE` reference entry, with
  `risk.decision.direction = NO_TRADE` and
  `risk_reasons = ["SIGNAL_NOT_DIRECTIONAL"]`.
- **Provider sentiment was not used as the trade direction** — the
  response contains no sentiment field at all, and the page states
  direction is derived from the post-publication market reaction. The
  raw provider payload was not retained; the response body was discarded
  after sanitized fields were extracted.
- **One presentation defect found and fixed** (commit
  `53e6562284c1278ecef4be211b0123bd71f37ac0`). The demo page reported
  `Status penyedia berita: UNAVAILABLE` for a healthy provider, because
  it inferred availability from the presence of `news_evidence`; the v3
  artifact exposes an explicit `news_status` only inside `routing_audit`
  (AUTO only). Provider status is now derived from
  `strategy_analysis.status`; `AUTO` still uses the authoritative
  `routing_audit.news_status`. Alongside it, NEWS reason codes arriving
  in `quality_reasons` rendered verbatim as `No Fresh Relevant News` and
  now fall back to the NEWS copy map for safe Indonesian copy.
  **Presentation only** — no engine call, contract, schema, BFF,
  validation, routing, or version change, and no accepted A9 semantics
  touched. Two regressions added. `pnpm lint` PASS, `typecheck` PASS,
  `test:run` **315 passed**, `build` PASS, `test:e2e` **29 passed**.
  Re-verified in production after redeploy: provider status renders
  `AVAILABLE`, direction `NO_TRADE`, Signal Strength shown as "Tidak
  berlaku — strategi NEWS tidak memakai skor.", no `AUTO` line, no raw
  machine code.
- **Deployment packaging:** a root `.vercelignore` was added because
  `vsignal-web`'s Vercel Root Directory is `apps/web`, so a root-initiated
  deploy uploads the repository. It excludes `/services`, `/docs`,
  `/prompts`, `/reviews`, `/.github` — keeping the bundle under Vercel's
  100 MB limit and guaranteeing the ~717 MB
  `services/engine/research/` tree is **never** uploaded to any
  deployment. Redundant `.vercel`/`.env*` lines appended to the root
  `.gitignore` by `vercel link` were removed: the trailing `.env*` would
  have overridden the deliberate `!.env.example` negation.
- **Protected research unchanged:** `R2C = LOCKED / DO NOT RUN`;
  `Phase 12B = LOCKED / DO NOT RUN`; `2025 MODEL PERFORMANCE =
  UNCONSUMED`; `2026 EXTERNAL HOLDOUT = UNTOUCHED`. Nothing under
  `research/` was read, modified, or deployed.
- **Status unchanged:** **A9 remains `DONE / ACCEPTED`** with its
  accepted semantics unaltered. **A10 remains `UNLOCKED / NEXT` and was
  NOT started.** A11-A14 remain `LOCKED / FUTURE`. A working NEWS
  integration implies **no** predictive-accuracy, win-rate, or
  profitability claim.
- **Date:** 2026-09-22

## D129 — A10A Historical Signal Evaluation v2 design + protocol freeze

- **Decision:** freeze the exact A10 historical-evaluation protocol
  **before** any historical result is produced. This is a **design /
  specification submission for external review**, not A10 acceptance and
  not A10 implementation. See
  `docs/A10_HISTORICAL_SIGNAL_EVALUATION_V2_DESIGN.md` and
  `reviews/OPTION_A_A10A_DESIGN_REVIEW_CHECKLIST.md`.
- **Starting state:** clean working tree, HEAD exactly
  `fdfe2d74c3d260fa8d9dafaa192f7f175869f6e8` before any edit; CI run
  `35690673052` verified `completed`/`success` on both `engine` and
  `web` for that exact SHA.
- **Scope.** A10 owns `HISTORICAL_SIMULATED` only. It answers what
  historical *simulated* signal outcomes the accepted product analysis
  logic would have produced under a frozen, causal, reproducible
  protocol. It is explicitly **not** forward-observed performance, actual
  trading performance, realized P&L, proof of profitability, validation
  of autonomous trading, a global "VSignal accuracy" number, ML research,
  probability calibration, or the A12 Performance UI.
- **Frozen version identities (names only — no runtime constant created):**
  `historical-evaluation-v0.2` (A10's own product identity, deliberately
  **not** `backtest-v0.1`); `historical-dataset-v0.1` plus a per-build
  content hash; `historical-outcome-policy-v0.2`. Reused unchanged:
  `features-v0.2`, the five accepted strategy versions,
  `auto-router-v0.1`, `risk-v0.3`.
- **Causal replay frozen.** `reference_time = close_time` of the analysis
  candle `k`; feature cutoff `[k-W+1 .. k]` with the accepted
  `W = max(140, bars_per_24h+1)`; strategy evaluation and risk creation
  both at `C_k`; outcome observation starts at candle `k+1`;
  `expires_at = C_k + STYLE_HORIZON_SECONDS[style]`. No candle after `k`
  may touch features, selection, signal, risk, or eligibility; the
  immutable snapshot is produced before any outcome evaluation; future
  bars are outcome evidence only. **Prefix invariance** is the mechanical
  proof.
- **Population.** One opportunity = `(symbol, timeframe, trading_style,
  requested_strategy_family, analysis_candle_open_time)`, with a
  deterministic SHA-256 identity that includes `dataset_hash` and
  deliberately **excludes** `selected_strategy_family` (an output of
  routing, not an input). All 4x7x4x6 accepted combinations are
  evaluated. Requested `AUTO` and manually requested families are
  **separate populations**, never pooled.
- **Honest finding — structurally unresolvable combinations.** Where the
  style horizon is shorter than one bar interval (`SCALPING` on `H4` and
  `D1` with the accepted 10 800 s horizon), the outcome horizon contains
  zero candles and every target is necessarily `INSUFFICIENT_DATA`. These
  are still generated, counted, and flagged
  `structurally_unresolvable` — never silently dropped and never counted
  as a loss.
- **Dataset protocol.** A new product dataset acquired fresh from
  authoritative Binance Spot history; it consumes no protected research
  dataset or result. Frozen window
  **`2022-01-01T00:00:00Z` inclusive to `2025-01-01T00:00:00Z`
  exclusive** — three full UTC calendar years, ending strictly before the
  protected 2025 model-performance material and far clear of the 2026
  external holdout. Closed candles only, deterministic pagination and
  ordering, accepted `app.market_data` normalization/validation, SHA-256
  dataset hash over canonical `Decimal` serialization. Gaps are
  **exposed, never filled, interpolated, forward-filled, synthesized, or
  papered over by a provider substitution**. **D129 downloaded nothing.**
- **Reference entry.** The accepted Phase 7 **`NEXT_BAR_OPEN`** policy is
  reused unchanged — analysis at `C_k`, reference entry at the open of
  candle `k+1`. A missing next bar makes the opportunity
  outcome-ineligible (`reference_entry_unavailable`); `candle.close` is
  never substituted and a gap is never bridged. `Decimal` end to end. The
  simulated reference entry is explicitly **not** a user fill, and the
  divergence from the live `ReferenceQuote` path is labeled in every
  report.
- **Outcome policy.** TP1/TP2/TP3 resolve independently over
  `OPEN`/`TP_HIT`/`SL_HIT`/`EXPIRED`/`AMBIGUOUS`/`INSUFFICIENT_DATA`,
  reusing `app.backtest.barriers.resolve_target()` rather than forking a
  second resolver. **Two documented divergences from `backtest-v0.1`
  require A10's own outcome-policy version:** (1) Phase 7 collapses
  unresolvable ambiguity into `LOSS` carrying
  `Resolution.AMBIGUOUS_SL_FIRST`; A10 maps that to a first-class
  **`AMBIGUOUS`** state excluded from the win-rate denominator, because
  coercing "we do not know" into "a loss" would bias a product statistic
  and violate A7's rule that an unevaluable result is never converted
  into a resolved outcome; (2) Phase 7's frozen
  `LOWER_TIMEFRAME_PREFERENCE` covers only `H4`/`H1`/`M15`, so A10
  declares its own seven-timeframe map, with `M1` ambiguity irreducible
  and therefore honestly `AMBIGUOUS`. **`backtest-v0.1` is not modified
  and its `win_rate` is not reinterpreted.** A7 §6.8 explicitly
  anticipated this.
- **Metrics.** `TP-vs-SL Win Rate = tp_hits / (tp_hits + sl_hits)`
  preserved exactly, reported separately for TP1/TP2/TP3 with their own
  sample sizes. `NO_TRADE`, `UNAVAILABLE`, `OPEN`, `EXPIRED`,
  `AMBIGUOUS`, `INSUFFICIENT_DATA` and any non-outcome-eligible analysis
  are excluded from that denominator. A zero denominator returns
  **`null`/unavailable** — never `0%`, `100%`, `NaN`, or a division by
  zero. Every rate is structurally paired with its `sample_size` so a
  percentage can never be emitted without its `n`, and reconciliation of
  counts and of breakdown sums is mandatory.
- **Breakdowns:** symbol, timeframe, trading_style,
  requested_strategy_family, selected_strategy_family, direction, and
  target level. `AUTO` always retains **both** requested (`AUTO`) and
  selected (`<actual family>`) identity and is never collapsed into an
  opaque bucket. **No global "VSignal accuracy" number is produced.**
- **AUTO historical semantics** preserve the accepted A9B router
  (`NEWS -> BREAKOUT -> TREND_FOLLOWING -> MEAN_REVERSION ->
  SYSTEMATIC_QUANT`) with select-once/evaluate-once and no fallback on a
  selected family's `NO_TRADE`; `router_version`, `selection_reason`,
  `news_status`, `news_degradation_reason`, requested and selected
  families are all recorded. No LLM participates in historical routing.
- **NEWS historical-support disposition: `UNSUPPORTED` in
  `historical-evaluation-v0.2`.** A reproducible authoritative historical
  event archive cannot be guaranteed: the live provider is a current-news
  API rather than a frozen archive; the accepted `event_id`
  (`symbol + url + published_at`) is destabilized by URL changes;
  `fetched_at` could not be honest for a historical window under the
  accepted single-clock contract; and the `published_at <= T` visibility
  guarantee cannot be proven from a current API. Consequently manual
  NEWS historical metrics are **not fabricated and not reported**, while
  `AUTO` proceeds down the accepted NEWS-unavailable degradation path as
  an explicitly labeled `AUTO_NEWS_UNAVAILABLE` population that must
  never be presented as equivalent to a full-NEWS replay. An upgrade to
  `SUPPORTED` would require a new dataset/outcome version and a separate
  external review. **Zero Alpha Vantage requests were made in D129.**
- **Claim boundaries preserved:** `SYSTEMATIC_QUANT` stays deterministic
  rules-based systematic analysis and is never renamed an AI/ML/validated
  edge; Signal Strength is not a probability and any bins must be
  predeclared and never re-tuned after seeing results; profitability is
  never the headline metric and any retained simulated R statistic is
  labeled simulated and secondary with no optimization against it. Risk
  geometry is **measured, not optimized** — no threshold, stop, ATR
  buffer, TP multiple, or horizon may be retuned because results look
  better or worse.
- **Package boundary (design only):** a new sibling
  `services/engine/app/historical_evaluation/` reusing accepted
  primitives **by import** (`app.market_data`, `app.trading_modes`,
  `app.multi_strategy`, `app.backtest.barriers`/`canonical`) and forking
  nothing. A 30-case test matrix is specified, including prefix
  invariance, zero-denominator, reconciliation, determinism, and a
  structural protected-research import guard. **No module, no test, and
  no runtime constant was implemented in D129.**
- **Validation:** `git diff --check` clean; the diff contains
  documentation, status, prompt, and review files only. Zero changes
  under `services/engine/app/`, `services/engine/tests/`, `apps/web/`,
  `services/engine/alembic/`, and `services/engine/research/`. No
  migration, API route, UI, dataset, provider call, or evaluation result.
  The full runtime suite was not rerun because runtime did not change.
- **Protected research untouched:** `R2C = LOCKED / DO NOT RUN`;
  `Phase 12B = LOCKED / DO NOT RUN`; `2025 MODEL PERFORMANCE =
  UNCONSUMED`; `2026 EXTERNAL HOLDOUT = UNTOUCHED`. No file under
  `services/engine/research/` was read while producing this design, and
  unlocking A10 is explicitly **not** authorization to resume
  predictive-model research.
- **Network:** Alpha Vantage = 0, Binance live = 0, Gemini = 0. No
  historical download, no production Vercel request, no deployment
  configuration change, no secret inspected.
- **Status:** **A9 = `DONE / ACCEPTED`** (unchanged). **A10 = `ACTIVE /
  DESIGN`** — A10A design submitted, **not accepted**; **A10 runtime =
  NOT STARTED**. **A11-A14 = `LOCKED / FUTURE`.** The D128 production
  supervisor demo remains deployed and operationally accepted.
- **Open questions for the reviewer** (§21 of the design): `M1` window
  size; confirmation of the `AMBIGUOUS` divergence; the seven-timeframe
  lower-timeframe preference map; whether structurally unresolvable
  combinations should be generated-and-flagged or excluded; whether
  signal-strength bins are in scope for v0.2; and confirmation of the
  NEWS `UNSUPPORTED` disposition.
- **Date:** 2026-09-22

## D130 — A10A external-review hardening (Historical Signal Evaluation v2 design)

- **Decision:** close the external design-review findings against the
  D129 A10A design freeze. **Documentation/design hardening only** — no
  A10 runtime, no dataset download, no historical evaluation, no provider
  call. **A10A is NOT accepted by this task**; it moves to
  `EXTERNAL_REVIEW_HARDENED / REVIEW_PENDING`, submitted for final design
  acceptance.
- **Starting state:** clean working tree, HEAD exactly
  `3240e4b3c3d8141ef5283cf9ebc58566a73aed72` before any edit; CI run
  `35692341375` verified `completed`/`success` on both `engine` and `web`
  for that exact SHA.
- **Review verdict acted on:** D129 mechanical scope PASS (one docs
  commit, no runtime/test/migration/research change). External design
  review **P0 = 0 / P1 = 4 / P2 = 3** — all seven closed below.
- **P1-1 closed — causal decision snapshot vs `NEXT_BAR_OPEN`.** D129's
  single "analysis snapshot" both claimed prefix invariance and carried
  risk geometry requiring `k+1.open`, which is not mechanically coherent.
  Design §4 now freezes **two stages**: `HistoricalDecisionSnapshot`
  (Stage A, produced at `C_k`, may use only candles `<= k`, the
  `FeatureRow` at `k`, the strategy/`AUTO` decision, requested/selected
  family, routing audit, candle identity and versions — and must not
  consume `k+1.open/high/low/close/volume` or any later candle), and
  `HistoricalOutcomeSetup` (Stage B, created only afterwards, receiving
  the immutable snapshot **plus the `NEXT_BAR_OPEN` reference entry
  alone**, where `risk-v0.3` is evaluated). Prefix invariance applies to
  Stage A only. Frozen invariants/tests: mutating `k+1` H/L/C/V or any
  later candle alters neither the snapshot nor the risk geometry;
  changing only `k+1.open` may alter reference entry/risk geometry but
  **never** the already-produced strategy decision or `AUTO` selection.
  Terminology aligned across §8 and §14.
- **P1-2 closed — outcome eligibility / target-state reconciliation.**
  D129 was self-contradictory (missing `k+1` was both "not outcome
  eligible" and "every target `INSUFFICIENT_DATA`", while target states
  were required to sum to `outcome_eligible`). §10.3 now freezes stable
  eligibility reasons — `REFERENCE_ENTRY_UNAVAILABLE`,
  `RISK_SCENARIO_UNAVAILABLE`, `HISTORICAL_NEWS_UNSUPPORTED`. An
  outcome-ineligible observation remains in the population and in
  coverage, enters `outcome_ineligible`, and has **absent** TP1/TP2/TP3
  states contributing **no** target-state counts and **no**
  `TP-vs-SL`/target-state denominator. Target-level `INSUFFICIENT_DATA`
  is reserved for observations that are otherwise eligible (decision,
  reference entry and risk geometry all exist) but whose future
  authoritative evidence is incomplete. §10.5 freezes two
  mutually-possible reconciliation equations for the candidate
  opportunity population and, independently per target level, the target
  outcome population.
- **P1-3 closed — date/time window breakdown.** §15 adds date/time window
  as a required breakdown/filter dimension, and §14.1 freezes a
  deterministic `HistoricalObservation` record retaining
  `analysis_candle_open_time`, `analysis_reference_time`, `entry_time`
  and `expires_at` in UTC. Aggregate reports derive **from that
  observation stream**, so arbitrary UTC sub-windows can be aggregated
  later without rerunning the evaluation and without changing any
  strategy decision; the Cartesian set of possible windows is never
  pre-materialized. Optional fixed calendar-year breakdowns
  (2022/2023/2024) are a convenience, explicitly not a substitute for
  per-observation timestamps. No A12 UI was built.
- **P1-4 closed — partial-horizon outcome observation.** The D129 claim
  that `SCALPING` + `H4`/`D1` is *structurally* unresolvable is
  **removed**: it described an artifact of Phase 7's base-candle
  `close_time <= expires_at` scan, not an absence of authoritative
  evidence. §5.3 freezes the v0.2 rule — when expiry precedes the first
  complete base candle, resolve deterministically from authoritative
  **lower-timeframe** candles over `[entry_time, expires_at]`, as
  **outcome evidence only**, never recomputing features, strategy, `AUTO`
  routing or risk geometry on the finer series. Full coverage resolves
  the barriers; incomplete coverage is `INSUFFICIENT_DATA`, never a
  guess. `structurally_unresolvable` is reserved for the case where no
  accepted granularity can represent the horizon — with `M1` available
  and `SCALPING` (10 800 s) the shortest accepted horizon, that category
  is expected to be **zero** in v0.2. Counts, tests and report language
  updated accordingly.
- **P2-1 closed — finest-first lower-timeframe preference.** Verified
  against the source: `_resolve_ambiguous()` returns on the **first
  fully-covering candidate**, including when that candidate is itself
  ambiguous (yielding `AMBIGUOUS_SL_FIRST`), and does **not** descend
  further — so D129's coarse-first order would have locked in the
  coarsest usable granularity and forfeited resolution. §9.4 freezes the
  finest-first map (`D1 -> (M1, M5, M15, M30, H1, H4)` through
  `M1 -> ()`), used for outcome evidence only, with a candidate usable
  only when temporal coverage and the accepted OHLC-consistency checks
  pass and fall-through to the next candidate otherwise. Phase 7's frozen
  map is untouched.
- **P2-2 closed — manual NEWS population semantics.** §17.2 freezes exact
  behaviour: manual `NEWS` still creates candidate historical
  opportunities, with `requested_strategy_family = NEWS`,
  `selected_strategy_family = NEWS` (required by the accepted
  manual-request identity contract), `analysis status = UNAVAILABLE`,
  stable reason `HISTORICAL_NEWS_UNSUPPORTED`, no directional decision,
  no risk scenario, `outcome_eligible = false`, no target outcomes and no
  `TP-vs-SL` contribution — while remaining visible in
  `total_candidate_opportunities`, `analysis_unavailable` and
  `outcome_ineligible` so coverage stays honest. `AUTO` uses the accepted
  provider-neutral `NewsRoutingContext` (`status = UNAVAILABLE`,
  `eligible_for_auto = false`,
  `degradation_reason = HISTORICAL_NEWS_UNSUPPORTED`) and stays labeled
  `AUTO_NEWS_UNAVAILABLE`. **The accepted AUTO router is not modified.**
- **P2-3 closed — deterministic report vs `generated_at`.** §14.2/§14.3
  split `HistoricalEvaluationReportCore` (deterministic canonical
  content) from an optional `HistoricalEvaluationEnvelope` carrying
  non-authoritative operational metadata. `evaluation_identity` and every
  dataset/report hash are computed over **CORE only**; the
  byte-identical reproducibility assertion applies to CORE only;
  `generated_at` may never influence identity, any metric, or any hash,
  and may be omitted entirely.
- **D129 open questions frozen as decisions (§21):** **(A)** one uniform
  dataset window for all seven timeframes, `2022-01-01T00:00:00Z`
  inclusive to `2025-01-01T00:00:00Z` exclusive — `M1` is **not**
  shortened separately, since a single evidence window avoids
  result-dependent narrowing and incomparable per-timeframe populations;
  `M1` volume is handled by streaming/chunking/bounded-memory
  aggregation, an engineering optimization with identical semantics.
  **(B)** the first-class `AMBIGUOUS` divergence is **accepted**;
  `backtest-v0.1` unchanged. **(C)** finest-first lower-timeframe map.
  **(D)** partial-horizon rule replaces the structurally-unresolvable
  classification. **(E)** signal-strength bins are **out of scope** for
  `historical-evaluation-v0.2` and the D129 proposal is removed; a later
  separately-reviewed version may add predeclared bins before seeing that
  version's results. **(F)** historical NEWS `UNSUPPORTED` is an accepted
  design decision.
- **Gap / segment semantics clarified (§6.3).** The accepted
  `app.market_data` sequence validation requires exact interval spacing,
  which a recorded gap would violate. The dataset builder must therefore
  discover and record every discontinuity, **partition each
  `(symbol, timeframe)` series into contiguous validated segments**, run
  accepted candle validation **within each segment**, never concatenate
  across a gap for feature warm-up, never let an opportunity's warm-up
  span a gap, and never treat a later candle as the missing next bar. An
  opportunity whose reference entry falls in a gap is outcome-ineligible;
  for outcome evaluation, if a missing interval could contain unobserved
  barrier evidence before resolution the target state is
  `INSUFFICIENT_DATA`. What happened inside a gap is never fabricated and
  a gap is never silently read as "no touch".
- **New integration finding F-1 (open, requires reviewer decision).**
  Discovered while hardening: `services/engine/app/backtest/barriers.py`
  resolves `base_seconds = TIMEFRAME_SECONDS[base_timeframe]` from the
  frozen **v1 three-timeframe** map (`M15`/`H1`/`H4`), so
  `resolve_target()` raises `KeyError` for `M1`/`M5`/`M30`/`D1` — as base
  or as lower candidate — the moment ambiguity escalation triggers.
  "Reuse `resolve_target()` unchanged across all seven timeframes" is
  therefore **not achievable as-is**. The design records three options
  and **recommends injecting an optional `timeframe_seconds` mapping
  defaulting to the current v1 map** (backwards compatible, every
  existing caller byte-identical), while noting this touches an accepted
  frozen module and so needs explicit external review plus a Phase 7
  regression proof before A10B. **No code was changed in D130.** See
  design §9.6 and §21.7.
- **Test matrix updated** (design only, none implemented): DecisionSnapshot
  prefix invariance independent of `k+1`; risk geometry depends only on
  snapshot + `k+1.open`; `k+1` H/L/C/V mutation inert; outcome-ineligible
  observations carry no target outcomes; target-state reconciliation
  excludes ineligibles; arbitrary time-window aggregation from retained
  UTC analysis times; `H4`/`D1` `SCALPING` partial-horizon resolution;
  incomplete partial-horizon coverage => `INSUFFICIENT_DATA`;
  finest-first preference honoured; manual NEWS opportunity semantics;
  `AUTO_NEWS_UNAVAILABLE` semantics; deterministic `ReportCore` despite
  envelope `generated_at`; contiguous-segment/gap handling; full uniform
  2022-2024 window identity.
- **Validation:** `git diff --check` clean; the diff contains
  documentation, status, prompt and review files only. **Zero changes**
  under `services/engine/app/`, `services/engine/tests/`,
  `services/engine/alembic/`, `services/engine/research/`, and
  `apps/web/`. No migration, API, UI, dataset, or historical result. The
  runtime suite was not rerun because runtime did not change.
- **Protected research untouched:** `R2C = LOCKED / DO NOT RUN`;
  `Phase 12B = LOCKED / DO NOT RUN`; `2025 MODEL PERFORMANCE =
  UNCONSUMED`; `2026 EXTERNAL HOLDOUT = UNTOUCHED`. No file under
  `services/engine/research/` was read.
- **Network:** Alpha Vantage = 0, Binance live = 0, Gemini = 0,
  Vercel = 0. No secret inspected.
- **Status:** **A9 = `DONE / ACCEPTED`** (unchanged). **A10 = `ACTIVE /
  DESIGN`; A10A = `EXTERNAL_REVIEW_HARDENED / REVIEW_PENDING`** — not
  accepted by this task. **A10 runtime = NOT STARTED.** **A11-A14 =
  `LOCKED / FUTURE`.** The D128 production supervisor demo remains
  deployed and operationally accepted.
- **Date:** 2026-09-22

## D131 — A10A final design hardening (historical outcome resolver + population semantics)

- **Decision:** close the final external design-review findings against
  A10A. **Documentation/design only** — no A10 runtime, no dataset, no
  historical evaluation, no provider call, and **no change to Phase 7**.
  **A10A is NOT accepted by this task**; it moves to
  `FINAL_DESIGN_REVIEW_PENDING`.
- **Starting state:** clean working tree, HEAD exactly
  `7a75a3b8881bb1f75ab54ee818eead58b033863a`; CI run `35693340901`
  verified `completed`/`success` on both `engine` and `web` for that
  exact SHA.
- **Review verdict acted on:** D130 closed all seven D129 findings; final
  review returned **P0 = 0 / P1 = 4 / P2 = 1**, all five closed here.
- **P1-1 closed — F-1 resolved WITHOUT touching Phase 7; D130's
  recommendation is rejected.** D130 preferred injecting an optional
  `timeframe_seconds` mapping into
  `app.backtest.barriers.resolve_target()`. That was **wrong**:
  `services/engine/app/backtest` is an explicitly frozen legacy
  production path listed in `_FROZEN_LEGACY_PRODUCTION_PATHS`, asserted
  identically by six research guard modules
  (`research/ml_model/verify.py`, `research/r2_model/verify.py`,
  `research/ml_economic_target/verify.py`,
  `research/r2_dataset/leakage.py`, and the `baseline_diagnosis` /
  `ml_dataset` no-production-change guards) and pinned by
  `services/engine/tests/test_historical_guard_scope.py`. Changing it
  would break those guards or force a baseline-SHA move. **Frozen
  resolution:** `historical-outcome-policy-v0.2` owns its **own
  seven-timeframe historical resolver** in
  `historical_evaluation/outcomes.py`, using the accepted
  `app.trading_modes` `TIMEFRAME_SECONDS_V2`, preserving accepted
  open-first barrier semantics, importing **no** Phase 7 private
  functions (`_scan`, `_covering_slice`, `_resolve_ambiguous`), never
  monkey-patching `TIMEFRAME_SECONDS`, and never mutating Phase 7. No
  change to `services/engine/app/backtest/` or
  `services/engine/tests/backtest/`; no guard or baseline SHA altered;
  Phase 7 stays byte-identical.
- **Phase 7 parity contract frozen (§9.3.1).** Because A10 owns the
  resolver, the future implementation must prove exact differential
  parity with `resolve_target()` over `M15`/`H1`/`H4` for nine shared
  cases — BUY target intrabar, SELL target intrabar, stop intrabar,
  target gap, stop gap, expiration, insufficient data, lower-timeframe
  target resolution, lower-timeframe stop resolution. Exactly **three**
  intentional divergences are permitted and each must be test-isolated:
  (1) unresolved ambiguity — Phase 7 `AMBIGUOUS_SL_FIRST`/`LOSS` vs A10
  `AMBIGUOUS`; (2) expanded timeframes `M1`/`M5`/`M30`/`D1`; (3)
  partial-horizon observation. **No other semantic divergence is
  permitted**, and an implementation that cannot prove parity fails
  review.
- **P1-2 closed — two distinct evidence-validation modes (§5.3.2).** D130
  wrongly required partial-horizon evidence to satisfy Phase 7's OHLC
  reconstruction rule, which is invalid when expiry precedes the base
  candle's close — there is no complete base candle to reconstruct.
  **Mode A (full-base-candle ambiguity escalation)** keeps the accepted
  reconstruction requirement exactly (exact temporal coverage and
  expected count, first open/last close match, `max high`/`min low`
  match). **Mode B (partial-horizon observation)** requires instead exact
  interval coverage: `first.open_time == entry_time`,
  `last.close_time == expires_at`, canonical interval spacing, no gaps,
  no overlap, same symbol/provider, and an observed count equal to
  `(expires_at - entry_time) / lower_timeframe_seconds`, using the finest
  accepted timeframe that represents the interval exactly, preferring
  `M1`. Any shortfall is `INSUFFICIENT_DATA`. Lower candles remain
  outcome evidence only and never affect features, strategy, `AUTO`, or
  risk geometry.
- **P1-3 closed — population denominators fixed (§10.5).** D130
  contradicted itself by declaring warm-up exclusions "not
  opportunities" while summing them into
  `total_candidate_opportunities`. Two tiers are now frozen: an
  **optional diagnostic pre-opportunity tier**,
  `total_evaluation_slots = warmup_excluded + warmup_excluded_gap +
  total_candidate_opportunities`; and the **decision-opportunity tier**,
  `total_candidate_opportunities = analysis_unavailable +
  analysis_available`. Warm-up exclusions remain auditable and reported
  but are **not** decision opportunities and never enter the Signal
  Coverage or `TP-vs-SL` denominators.
- **P1-4 closed — risk rejection is not risk unavailable (§10.3.1).**
  D130 conflated a `risk-v0.3` evaluation that legitimately rejects a
  setup with risk being unavailable. Frozen Stage-B classification for an
  analysis-available directional decision: (1) no `NEXT_BAR_OPEN` =>
  `REFERENCE_ENTRY_UNAVAILABLE`; (2) a directional risk decision carrying
  every required authoritative field (`entry`, `stop`, `TP1`, `TP2`,
  `TP3`, `expires_at`) => `outcome_eligible = true`; (3) a legitimate
  non-actionable plan — final risk direction `NO_TRADE` and/or an
  accepted reason such as `ATR_TOO_SMALL` / `STOP_TOO_WIDE` =>
  **`RISK_REJECTED`**, preserving the exact accepted risk reason code;
  this is analysis available, strategy directional, risk **evaluated
  successfully**, outcome ineligible — **not** "risk unavailable". (4)
  manual `NEWS` / true analysis-unavailable remains separate, and
  strategy-level `NO_TRADE` stays `strategy_no_trade` and is never
  misclassified as `RISK_REJECTED`. **`RISK_SCENARIO_UNAVAILABLE` is
  removed as a routine bucket** and may return only if a genuinely
  distinct deterministic failure mode is identified and justified.
- **Frozen population reconciliation (§10.5), mutually exclusive
  partitions, all exact:** `total_evaluation_slots = warmup_excluded +
  warmup_excluded_gap + total_candidate_opportunities`;
  `total_candidate_opportunities = analysis_unavailable +
  analysis_available`; `analysis_available = strategy_no_trade +
  strategy_directional`; `strategy_directional =
  reference_entry_unavailable + risk_rejected + outcome_eligible`;
  `outcome_ineligible = analysis_unavailable + strategy_no_trade +
  reference_entry_unavailable + risk_rejected`; the closing identity
  `total_candidate_opportunities = outcome_eligible +
  outcome_ineligible`; and, per target level independently,
  `tp_hit + sl_hit + expired + ambiguous + insufficient_data + open =
  outcome_eligible`. Outcome-ineligible observations carry **no** target
  state.
- **Signal Coverage frozen (§10.6):** `Signal Coverage = outcome_eligible
  / total_candidate_opportunities` — the accepted A7 concept expressed in
  A10's exact names. Zero denominator returns `null`, and the metric is
  always reported with its explicit numerator, denominator and count
  context. **`total_evaluation_slots` must never be the denominator.**
- **P2-1 closed — mechanical bar inclusion (§5.3.1).** Ambiguous
  "half-open `[entry_time, expires_at]`" wording is removed. A
  lower-timeframe candle is included as outcome evidence **iff**
  `candle.open_time >= entry_time AND candle.close_time <= expires_at`;
  exact partial-horizon coverage additionally requires
  `first.open_time == entry_time` and `last.close_time == expires_at`.
  Evidence inside the final included candle up to its close at
  `expires_at` is part of the frozen horizon.
- **Lower-timeframe map unchanged but re-homed:** the finest-first map
  (`D1 -> (M1, M5, M15, M30, H1, H4)` through `M1 -> ()`) belongs to
  `historical-outcome-policy-v0.2`, **not** Phase 7, whose own frozen map
  is untouched.
- **Package boundary updated (§13):** `outcomes.py` owns
  `historical-outcome-policy-v0.2`. A10 reuses stable **public**
  primitives by import (`Candle`, `TIMEFRAME_SECONDS_V2`, canonical
  `Decimal` serialization, accepted strategy/risk public contracts) and
  still forks no feature, strategy, router, or risk formula. Barrier
  resolution is now the **one explicitly justified exception** to the
  no-fork rule — forced by the frozen-path guard, and bounded by the
  §9.3.1 parity contract.
- **All D130 decisions preserved:** two-stage
  `HistoricalDecisionSnapshot`/`HistoricalOutcomeSetup` causality;
  `HISTORICAL_SIMULATED` only; the uniform
  `2022-01-01Z -> 2025-01-01Z` window with the full `M1` window and
  streaming/chunking as an engineering concern; first-class `AMBIGUOUS`;
  manual NEWS `HISTORICAL_NEWS_UNSUPPORTED`; `AUTO_NEWS_UNAVAILABLE`
  degradation; signal-strength bins out of scope; date/time observation
  identity; deterministic `ReportCore` with an optional
  non-authoritative envelope; gaps partitioned into contiguous validated
  segments; no global "VSignal accuracy" number; every rate paired with
  its sample size; protected-research isolation.
- **Test matrix extended** (design only, none implemented): seven-timeframe
  resolver support with no `KeyError` for `M1`/`M5`/`M30`/`D1`; Phase 7
  byte-identical; historical research guards green; A10-vs-Phase 7 parity
  on shared non-divergent cases; explicit `AMBIGUOUS` divergence; no
  private Phase 7 imports; partial-horizon exact `M1` coverage;
  incomplete coverage => `INSUFFICIENT_DATA`; partial horizon requires no
  unfinished-base reconstruction while Mode A still does; warm-up
  excluded from candidate opportunities; both reconciliation tiers;
  `STOP_TOO_WIDE` and `ATR_TOO_SMALL` => `RISK_REJECTED`; strategy
  `NO_TRADE` != `RISK_REJECTED`; manual NEWS != risk rejection;
  ineligible => targets absent; target-state sum == `outcome_eligible`;
  Signal Coverage denominator.
- **Validation:** `git diff --check` clean; the diff contains
  documentation, status, prompt and review files only. **Zero changes**
  under `services/engine/app/`, `services/engine/tests/`,
  `services/engine/alembic/`, `services/engine/research/`, and
  `apps/web/` — and `git diff 7a75a3b8881bb1f75ab54ee818eead58b033863a --
  services/engine/app/backtest` is **empty**, proving Phase 7 remains
  byte-identical. No migration, API, UI, dataset, or historical result.
  The runtime suite was not rerun because runtime did not change.
- **Protected research untouched:** `R2C = LOCKED / DO NOT RUN`;
  `Phase 12B = LOCKED / DO NOT RUN`; `2025 MODEL PERFORMANCE =
  UNCONSUMED`; `2026 EXTERNAL HOLDOUT = UNTOUCHED`. No research result
  artifact was read; the guard source was inspected only to verify which
  production paths are frozen.
- **Network:** Alpha Vantage = 0, Binance live = 0, Gemini = 0,
  Vercel = 0. No secret inspected.
- **Status:** **A9 = `DONE / ACCEPTED`** (unchanged). **A10 = `ACTIVE /
  DESIGN`; A10A = `FINAL_DESIGN_REVIEW_PENDING`** — not accepted.
  **A10 runtime = NOT STARTED.** **A11-A14 = `LOCKED / FUTURE`.** The
  D128 production supervisor demo remains deployed and operationally
  accepted.
- **Date:** 2026-09-22

## D132 — A10A final acceptance closeout + review checklist reconciliation

- **Decision:** **accept the A10A Historical Signal Evaluation v2 design**
  (the final D131 design) and reconcile the stale D129-era wording in its
  review checklist. **Documentation/status only** — no A10 runtime, no
  dataset, no historical evaluation, no provider call, no Phase 7 change.
  **A10A = `DONE / ACCEPTED`; A10B = `UNLOCKED / NEXT` and NOT started.
  A10 overall remains `ACTIVE`, not complete.**
- **Starting state:** clean working tree, HEAD exactly
  `d248a8fc98d2ac3c41ee8af5d3611e4d1371b08e`; CI run `35694091890`
  verified `completed`/`success` on both `engine` and `web` for that
  exact SHA.
- **Final external review verdict:** architecture/semantics **PASS**,
  **P0 = 0 / P1 = 0**. The single **P2** was documentation consistency
  only — the checklist's original "Required external review" section
  still carried D129-era statements contradicting the final design. That
  is closed here. **No runtime design change was requested or made**, and
  the frozen design semantics in
  `docs/A10_HISTORICAL_SIGNAL_EVALUATION_V2_DESIGN.md` are unchanged by
  D132. **Final review: P0 = 0 / P1 = 0 / P2 = 0.**
- **Six stale checklist statements reconciled**, each called out
  explicitly rather than silently deleted:
  **(A) No-lookahead** — "no future candle can influence features,
  selection, signal, risk, or eligibility" was wrong without
  qualification, since the historical reference entry is `k+1.open`.
  Replaced by the Stage A / Stage B distinction: no future candle
  influences Stage A; only `k+1.open` may influence Stage B risk
  geometry; `k+1` high/low/close/volume and all later candles influence
  neither; later candles are Stage C outcome evidence only.
  **(B) Phase 7 reuse** — "reusing `resolve_target()` is correct, and no
  second resolver is introduced" removed; replaced by Phase 7 frozen and
  byte-identical, A10 owning the `historical-outcome-policy-v0.2`
  resolver, mandatory parity on shared non-divergent cases, and only the
  three accepted divergence classes.
  **(C) Package boundary** — "forks nothing" removed; replaced by
  features/strategies/`AUTO` router/risk formulas reused by import,
  Phase 7 unmodified, A10 owning only the separately-versioned historical
  outcome-policy logic, and no private Phase 7 function imported or
  copied.
  **(D) `M1` window** — the unresolved narrowing choice removed; the
  accepted decision is the full uniform 2022-2024 window.
  **(E) Signal-strength bins** — the "if used" ambiguity removed; bins
  are **out of scope** for `historical-evaluation-v0.2`.
  **(F) Structurally unresolvable** — replaced by the partial-horizon
  rule; `SCALPING` on `H4`/`D1` is **not** inherently unresolvable and
  the expected `structurally_unresolvable` count in v0.2 is **0**.
- **Accepted A10A protocol (frozen).** Evidence class
  `HISTORICAL_SIMULATED`; `historical-evaluation-v0.2`;
  `historical-dataset-v0.1`; `historical-outcome-policy-v0.2`; uniform
  dataset window `2022-01-01T00:00:00Z` inclusive to
  `2025-01-01T00:00:00Z` exclusive across all seven timeframes; the
  accepted product universe of 4 symbols x 7 timeframes x 4 trading
  styles x 6 requested strategy families; NEWS historical support
  `UNSUPPORTED` with manual NEWS `HISTORICAL_NEWS_UNSUPPORTED` and the
  `AUTO_NEWS_UNAVAILABLE` degradation path; signal-strength bins out of
  scope; and **no global "VSignal accuracy" number**.
- **Accepted causal model:** three stages — Stage A
  `HistoricalDecisionSnapshot` at `C_k` using only candles `<= k` (prefix
  invariance applies here), Stage B `HistoricalOutcomeSetup` consuming
  only `k+1.open` as the `NEXT_BAR_OPEN` reference entry and evaluating
  `risk-v0.3`, Stage C outcome resolution where later candles are
  evidence only.
- **Accepted outcome resolver:** Phase 7 is **not** modified;
  `services/engine/app/backtest/` stays byte-identical and no historical
  research guard baseline is altered. A10 owns a separate seven-timeframe
  resolver at `historical_evaluation/outcomes.py` using
  `TIMEFRAME_SECONDS_V2`, importing no private Phase 7 function and never
  monkey-patching Phase 7, under a mandatory parity contract over nine
  shared cases (BUY/SELL target intrabar, stop intrabar, target gap, stop
  gap, expiration, insufficient data, lower-timeframe target and stop
  resolution) on `M15`/`H1`/`H4`, with exactly three intentional
  divergence classes — first-class `AMBIGUOUS`, expanded
  `M1`/`M5`/`M30`/`D1`, and partial-horizon resolution — and no others.
- **Accepted partial-horizon rule:** Mode A (complete base candle)
  requires exact lower-timeframe reconstruction of the base OHLC; Mode B
  (expiry before the first complete base candle closes) does **not**
  require reconstructing an unfinished candle and instead requires exact
  interval coverage (`first.open_time == entry_time`,
  `last.close_time == expires_at`, canonical spacing, no gaps, no
  overlap, same symbol/provider, exact expected count). A bar is included
  iff `open_time >= entry_time AND close_time <= expires_at`. Incomplete
  authoritative coverage is `INSUFFICIENT_DATA`, and lower-timeframe
  evidence never recomputes features, strategy, `AUTO`, or risk.
- **Accepted population semantics:** `total_evaluation_slots =
  warmup_excluded + warmup_excluded_gap + total_candidate_opportunities`;
  `total_candidate_opportunities = analysis_unavailable +
  analysis_available`; `analysis_available = strategy_no_trade +
  strategy_directional`; `strategy_directional =
  reference_entry_unavailable + risk_rejected + outcome_eligible`;
  `outcome_ineligible = analysis_unavailable + strategy_no_trade +
  reference_entry_unavailable + risk_rejected`; therefore
  `total_candidate_opportunities = outcome_eligible +
  outcome_ineligible`; and per target level `tp_hit + sl_hit + expired +
  ambiguous + insufficient_data + open = outcome_eligible`. Warm-up
  exclusions remain auditable but are **not** decision opportunities.
- **Accepted risk semantics:** `REFERENCE_ENTRY_UNAVAILABLE` when
  `NEXT_BAR_OPEN` does not exist; `RISK_REJECTED` for a directional
  strategy decision whose accepted `risk-v0.3` evaluation returns a
  legitimate non-actionable result (e.g. `ATR_TOO_SMALL`,
  `STOP_TOO_WIDE`), preserving the exact accepted reason — analysis
  available, strategy directional, risk **evaluated successfully**,
  outcome ineligible, and **not** risk provider/runtime unavailable.
  Strategy-level `NO_TRADE` and manual NEWS unsupported remain distinct.
- **Accepted metric semantics:** `TP-vs-SL Win Rate = tp_hits /
  (tp_hits + sl_hits)` separately for TP1/TP2/TP3, excluding `NO_TRADE`,
  `UNAVAILABLE`, `OPEN`, `EXPIRED`, `AMBIGUOUS`, `INSUFFICIENT_DATA` and
  every outcome-ineligible observation; zero denominator returns
  `null`/unavailable, never `0%`, `100%` or `NaN`; every rate is
  structurally paired with its sample size. `Signal Coverage =
  outcome_eligible / total_candidate_opportunities`, zero denominator
  `null`, and `total_evaluation_slots` is **never** its denominator.
- **Validation:** `git diff --check` clean; the diff contains
  documentation, status, review and prompt files only.
  `git diff d248a8fc98d2ac3c41ee8af5d3611e4d1371b08e -- services/engine/app
  services/engine/tests services/engine/alembic services/engine/research
  apps/web` is **empty**, and `services/engine/app/backtest` retains tree
  hash `b08270aa6203264b0e1769783652437ab3fc01e4` — Phase 7 is provably
  byte-identical. No dataset, migration, API, UI, historical evaluation,
  or historical result. The runtime suite was not rerun because runtime
  did not change.
- **Protected research untouched:** `R2C = LOCKED / DO NOT RUN`;
  `Phase 12B = LOCKED / DO NOT RUN`; `2025 MODEL PERFORMANCE =
  UNCONSUMED`; `2026 EXTERNAL HOLDOUT = UNTOUCHED`. Accepting A10A is a
  design acceptance and is **not** authorization to resume
  predictive-model research.
- **Network:** Alpha Vantage = 0, Binance live = 0, Gemini = 0,
  Vercel = 0. No secret inspected.
- **Status:** **A9 = `DONE / ACCEPTED`** (unchanged). **A10 = `ACTIVE`**
  — **A10A = `DONE / ACCEPTED`** (design only), **A10B = `UNLOCKED /
  NEXT`**, **A10 runtime = NOT STARTED**, and **A10 overall is not
  complete**. **A11-A14 = `LOCKED / FUTURE`.** The D128 production
  supervisor demo remains deployed and operationally accepted.
- **Date:** 2026-09-22

## D133 — A10B1 historical evaluation core + outcome resolver

- **Decision:** implement the **first A10 runtime slice** — the pure
  historical-evaluation foundation and the seven-timeframe historical
  outcome resolver accepted in A10A. **Implementation submission, NOT
  acceptance**: A10B1 is `REVIEW_PENDING`. **No dataset was downloaded,
  no historical evaluation was run, and no performance number was
  produced.** See `docs/A10B1_HISTORICAL_OUTCOME_CORE.md` and
  `reviews/OPTION_A_A10B1_REVIEW_CHECKLIST.md`.
- **Starting state:** clean working tree, HEAD exactly
  `d6238b21f7c7fa731269e75a240963000e75fd3e`; CI run `35695052426`
  verified `completed`/`success` on both `engine` and `web`.
- **Package created:** `services/engine/app/historical_evaluation/` with
  exactly four files — `__init__.py`, `domain.py`, `errors.py`,
  `outcomes.py`. No placeholder modules were created for `dataset.py`,
  `opportunities.py`, `replay.py`, `aggregation.py` or `report.py`;
  speculative scaffolding was deliberately avoided.
- **Frozen identities implemented:**
  `HISTORICAL_EVALUATION_VERSION = "historical-evaluation-v0.2"`,
  `HISTORICAL_DATASET_VERSION = "historical-dataset-v0.1"`,
  `HISTORICAL_OUTCOME_POLICY_VERSION = "historical-outcome-policy-v0.2"`,
  and `EvidenceClass.HISTORICAL_SIMULATED`. `EvidenceClass` has exactly
  one member — `FORWARD_OBSERVED` is A11's and is deliberately absent, so
  no A10 code path can label its output as forward-observed. `TargetState`
  is the accepted six-state vocabulary.
- **Result model:** frozen `HistoricalTargetOutcome(state,
  exit_reference, occurred_at, resolution, evidence_timeframe)` —
  `Decimal`-only (a float `exit_reference` raises `TypeError`), UTC-only.
  `HistoricalResolution` mirrors the accepted Phase 7 vocabulary
  one-for-one for shared cases so parity is directly comparable, plus
  three A10-owned codes for the accepted divergences.
- **A10 owns its resolver (the implemented F-1 resolution).** Phase 7
  resolves interval seconds from the frozen **v1**
  `TIMEFRAME_SECONDS` (`M15`/`H1`/`H4` only) and `app/backtest` is a
  guard-frozen legacy path, so it cannot be extended and must not be
  modified. The A10 resolver uses the accepted public
  `TIMEFRAME_SECONDS_V2`, imports **no** Phase 7 symbol, and never
  monkey-patches anything. A parity test proves Phase 7 raises `KeyError`
  on a `D1` ambiguity while A10 resolves it deterministically.
- **Open-first semantics preserved exactly:** stop gap reports the
  observed open at `open_time`; target gap is capped at the target at
  `open_time`; intrabar touches are timestamped at `close_time`;
  truncated evidence is `INSUFFICIENT_DATA`, never `EXPIRED`.
- **Accepted divergence 1 implemented:** a candle spanning both barriers
  with no accepted finer evidence returns **`AMBIGUOUS`**, never coerced
  to `SL_HIT`, with an explicit Phase7-vs-A10 divergence regression.
- **Finest-first lower-timeframe policy** implemented as a read-only
  `MappingProxyType` over immutable tuples (mutation raises `TypeError`),
  owned by `historical-outcome-policy-v0.2`; Phase 7's map untouched.
- **Mode A** requires full base-candle reconstruction (exact count,
  temporal coverage, `open`/`close`/`max high`/`min low` match) plus
  contiguity and a single symbol; an unavailable or inconsistent
  candidate falls through to the next accepted candidate. The two extra
  checks only reject input that already violates the accepted dataset
  contract, so they cannot change outcomes for contract-valid data.
- **Mode B** resolves a partial horizon from lower-timeframe evidence
  without reconstructing an unfinished base candle, making `SCALPING` +
  `H4`/`D1` resolvable. Bar inclusion is mechanical
  (`open_time >= entry_time AND close_time <= expires_at`); exact
  coverage requires first-open/last-close alignment, canonical spacing,
  no gaps/overlap, one symbol and an exact count; anything short is
  `INSUFFICIENT_DATA`.
- **Implementation correction to a Mode B formula (flagged for review).**
  The accepted design expressed the expected count as
  `(expires_at - entry_time) / lower_timeframe_seconds`. Taken literally
  that is **never** satisfiable against real candles: the accepted
  `expires_at` is `analysis_candle.close_time + horizon` and Binance
  klines close at `open + interval - 1ms`, so a 3-hour SCALPING horizon
  spans `10799.999s` and `10799.999 / 60` is not a whole number. The
  implementation recovers that epsilon **from the candles themselves**
  (`epsilon = interval - (first.close_time - first.open_time)`; require
  `((expires_at - entry_time) + epsilon) % interval == 0` and a matching
  slice length) rather than hard-coding 1 ms, so it stays correct under
  either close-time convention. This is a correction to a formula, not a
  semantic change — the accepted rule (exact, complete, gap-free coverage
  else `INSUFFICIENT_DATA`) is unchanged. Recorded as an explicit
  reviewer item, including whether the design text should be annotated.
- **Phase 7 parity contract: all nine shared non-divergent cases PASS**
  with exact agreement on normalized state, `exit_reference`,
  `occurred_at` and resolution code — BUY target intrabar, SELL target
  intrabar, stop intrabar, target gap, stop gap, expiration, insufficient
  data, lower-timeframe target resolution, lower-timeframe stop
  resolution — asserted across the shared `M15`/`H1`/`H4` universe.
  Lower-timeframe parity uses `M15` evidence under an `H1` base, the
  finest granularity *both* resolvers can express since Phase 7's
  candidates must come from its v1 map. Only the three accepted
  divergence classes exist, each test-isolated.
- **Causal boundary:** the resolver is pure input to pure result — no
  feature computation, no strategy/`AUTO`/risk call, no wall clock, no
  provider. The entry boundary is derived from
  `series[entry_index].open_time` so it cannot disagree with the series
  it resolves against.
- **Errors:** only input-contract violations raise
  (`UnsupportedHistoricalTimeframeError`, `InvalidBarrierSideError`,
  `InvalidBarrierGeometryError`, `NonUtcTimestampError`,
  `InconsistentLowerTimeframeInputError`). Ordinary evidence
  insufficiency resolves to `INSUFFICIENT_DATA` and never throws;
  coverage shortfalls cause candidate fall-through, not an error.
- **Packaging:** exactly one entry, `"app.historical_evaluation"`, added
  to the existing explicit `[tool.setuptools] packages` list; automatic
  discovery was **not** introduced. An offline packaging regression
  mirrors the accepted A8B/A9B proofs (subprocess import with `cwd`
  outside the repository and `PYTHONPATH` stripped).
- **Validation:** `ruff check .` all checks passed;
  `pytest -q tests/historical_evaluation` **62 passed**;
  `pytest -q tests/test_historical_guard_scope.py` **14 passed**; full
  engine `pytest -q` **2471 passed / 151 skipped / 0 failed** (+62,
  exactly the new tests); `git diff --check` clean. A structural
  AST-based guard proves no A10 module imports any `app.backtest` symbol,
  never uses the frozen v1 `TIMEFRAME_SECONDS`, and never monkey-patches
  — inspecting real import statements and executable text only, so a
  docstring explaining why A10 owns its resolver is not mistaken for a
  dependency.
- **Phase 7 and research provably byte-identical** against the starting
  SHA: `services/engine/app/backtest` tree
  `b08270aa6203264b0e1769783652437ab3fc01e4`,
  `services/engine/tests/backtest` tree
  `32eed2948c988ba24a1022122ecbea2a996a5936`, and
  `services/engine/research` tree
  `75ac0359d1d6d3516872cc56f5b11ac3ad9f2b8c` — all unchanged. No guard
  baseline SHA was moved.
- **Deliberately not implemented** (later A10B slices): dataset download,
  Binance historical pagination, manifest/hash generation, opportunity
  generation, `HistoricalDecisionSnapshot` replay, `AUTO` historical
  replay, risk Stage-B orchestration, the `HistoricalObservation` stream,
  aggregation, `TP-vs-SL` metrics, Signal Coverage, `ReportCore`, the
  envelope, any API endpoint, persistence, UI, and deployment changes.
- **Network:** Binance live = 0, Alpha Vantage = 0, Gemini = 0,
  Vercel = 0. Every A10B1 test is offline and synthetic.
- **Protected research untouched:** `R2C = LOCKED / DO NOT RUN`;
  `Phase 12B = LOCKED / DO NOT RUN`; `2025 MODEL PERFORMANCE =
  UNCONSUMED`; `2026 EXTERNAL HOLDOUT = UNTOUCHED`. No protected
  performance/holdout artifact was read. A10B1 does not authorize
  predictive-model research.
- **Status:** **A9 = `DONE / ACCEPTED`** (unchanged). **A10A = `DONE /
  ACCEPTED`. A10 = `ACTIVE`. A10B = `ACTIVE / IMPLEMENTATION`. A10B1 =
  `REVIEW_PENDING`** (not accepted by this task). **A10B2+ = NOT
  STARTED.** **A11-A14 = `LOCKED / FUTURE`.** The D128 production
  supervisor demo remains deployed and operationally accepted.
- **Date:** 2026-09-22

## D134 — A10B1 external-review hardening (historical outcome core)

- **Decision:** close the external-review findings against the D133 A10B1
  implementation. **Narrow correctness hardening only** — no scope
  broadening, no A10B2 work, no dataset, no historical evaluation, no
  provider call, no Phase 7 change. **A10B1 is NOT accepted by this
  task**; it moves to `EXTERNAL_REVIEW_HARDENED / REVIEW_PENDING`.
- **Starting state:** clean working tree, HEAD exactly
  `d3c9cf2200d0304338331807a86140b37104f0ee`; CI run `35702185894`
  verified `completed`/`success` on both `engine` and `web`.
- **Review verdict acted on:** **P0 = 0 / P1 = 2 / P2 = 2** — all four
  closed below.
- **P1-1 CLOSED — `AMBIGUOUS` must not assert a stop exit.** D133's
  `_scan()` could construct `TargetState.AMBIGUOUS` with
  `exit_reference = stop` when a lower-timeframe candle itself spanned
  both barriers. That is semantically wrong: `AMBIGUOUS` means
  authoritative evidence proves both barriers occurred within the
  evaluated interval but **cannot establish their order**, so no
  authoritative exit barrier is known and asserting one fabricates an
  execution price. **Frozen invariant: every `AMBIGUOUS` result has
  `exit_reference is None`** — for base-timeframe irreducible ambiguity,
  Mode A lower-timeframe ambiguity and Mode B lower-timeframe ambiguity
  alike. Enforced in `HistoricalTargetOutcome.__post_init__` so **no**
  code path can construct a violating result; the internal
  `_Hit.exit_reference` was narrowed to `Decimal | None` to carry it.
  `occurred_at` still records the candle in which ambiguity was
  established and `evidence_timeframe` still records the source
  timeframe. `AMBIGUOUS` is never converted to `SL_HIT`/`TP_HIT`, and
  `Decimal` checks for resolved outcomes were not weakened.
- **P1-2 CLOSED — UTC enforced at the pure input boundary.** The
  canonical `Candle` model does not mechanically guarantee UTC, so the
  resolver now defends its own boundary: **every** `open_time` and
  `close_time` of the base series and of every supplied lower-timeframe
  series is validated as timezone-aware with an offset of exactly zero,
  raising the stable `NonUtcTimestampError` otherwise. Validation runs
  **once near the public boundary**, not repeatedly inside deeper
  helpers. Timestamps are **never silently converted** — an AST-based
  regression proves the resolver contains no `.astimezone(...)` or
  `.replace(...)` attribute call on a timestamp.
  `HistoricalTargetOutcome.__post_init__` additionally requires a
  non-`None` `occurred_at` to be timezone-aware UTC, as defence-in-depth
  for callers that construct a result directly. Timestamp contract
  violations raise; ordinary incomplete evidence remains
  `INSUFFICIENT_DATA` and never raises.
- **P2-1 ACCEPTED / DOCUMENTED — Mode B close-time correction.** External
  review **accepted** D133's convention-aware expected count.
  `docs/A10_HISTORICAL_SIGNAL_EVALUATION_V2_DESIGN.md` now carries a
  clearly labelled **D134 implementation clarification** beside the Mode B
  rule: for candle systems where
  `close_time = open_time + interval - epsilon`, the exact count is
  `epsilon = lower_interval - (first.close_time - first.open_time)`,
  `covered_duration = (expires_at - entry_time) + epsilon`, requiring
  `covered_duration % lower_interval == 0` and
  `expected_count = covered_duration / lower_interval`, alongside the
  already-accepted structural requirements. It states explicitly that
  this is a **formula clarification, not a new outcome semantic**, that
  Binance's current epsilon is **1 ms**, that the runtime **derives** it
  from authoritative candles rather than hard-coding it, and that exact
  gap-free coverage remains mandatory. **No version identity was
  bumped** — `historical-evaluation-v0.2`, `historical-dataset-v0.1` and
  `historical-outcome-policy-v0.2` are unchanged, and accepted design
  history was not rewritten.
- **P2-2 CLOSED — legacy parity coverage strengthened.** The nine
  required parity cases are **retained unchanged**. A representative
  cross-timeframe matrix now re-runs target intrabar, target gap, stop
  gap, expiration and insufficient data against the **public** Phase 7
  resolver on each of `M15`, `H1` and `H4`, proving the shared
  non-divergent behaviour is not accidentally `H1`-specific. BUY/SELL
  mirror coverage was not duplicated into a Cartesian explosion.
  Lower-timeframe ambiguity parity keeps the existing `H1 -> M15`
  target-first and stop-first cases; no lower-TF combination Phase 7
  cannot support was manufactured. Every shared case still compares
  `state`, `exit_reference`, `occurred_at` and `resolution` directly
  against `app.backtest.barriers.resolve_target`, and a guard asserts the
  suite actually invokes the live public resolver rather than comparing
  against copied constants.
- **All accepted D133 behaviour preserved:** version identities,
  `EvidenceClass`, the `TargetState` vocabulary, the seven-timeframe
  universe, the finest-first map, open-first ordering, target-gap
  capping, stop-gap observed-open semantics, Mode A OHLC reconstruction,
  Mode B exact-coverage semantics, incomplete evidence =>
  `INSUFFICIENT_DATA`, expanded timeframe support, Phase 7 public
  behaviour, and the packaging boundary. Exactly the three accepted
  divergence classes remain — first-class `AMBIGUOUS`, expanded
  timeframes, partial-horizon resolution. **No fourth divergence.**
- **Validation:** `ruff check .` all checks passed;
  `pytest -q tests/historical_evaluation` **97 passed** (62 at D133, +35
  D134 regressions); `pytest -q tests/test_historical_guard_scope.py`
  **14 passed** with no baseline SHA moved; full engine `pytest -q`
  **2506 passed / 151 skipped / 0 failed**; `git diff --check` clean.
- **Phase 7 and research provably byte-identical** against the D133 SHA:
  `services/engine/app/backtest`
  (`b08270aa6203264b0e1769783652437ab3fc01e4`),
  `services/engine/tests/backtest`, `services/engine/research`, and
  `tests/test_historical_guard_scope.py` all unchanged. The guard was not
  weakened.
- **Network:** Binance live = 0, Alpha Vantage = 0, Gemini = 0,
  Vercel = 0. All tests offline and synthetic. **No dataset downloaded;
  no historical performance result generated.**
- **Protected research untouched:** `R2C = LOCKED / DO NOT RUN`;
  `Phase 12B = LOCKED / DO NOT RUN`; `2025 MODEL PERFORMANCE =
  UNCONSUMED`; `2026 EXTERNAL HOLDOUT = UNTOUCHED`.
- **Status:** **A9 = `DONE / ACCEPTED`. A10A = `DONE / ACCEPTED`. A10 =
  `ACTIVE`. A10B = `ACTIVE / IMPLEMENTATION`. A10B1 =
  `EXTERNAL_REVIEW_HARDENED / REVIEW_PENDING`** (not accepted by this
  task). **A10B2 = NOT STARTED. A11-A14 = `LOCKED / FUTURE`.**
- **Date:** 2026-09-22

## D135 — A10B1 final acceptance closeout (historical outcome core)

- **Decision:** **A10B1 — Historical Outcome Core is `DONE / ACCEPTED`**,
  and **A10B2 is `UNLOCKED / NEXT`**. Acceptance closeout only:
  documentation/status/review/prompt, **zero runtime change**, no
  dataset, no historical evaluation, no provider call, no Phase 7 or
  protected-research change. A10B2 was **not** implemented here.
- **Starting state:** clean working tree, HEAD exactly
  `e6bfb736fb9552f6c924967ddfa5805d31612d84` (D134); **CI run
  `35704197020` verified `completed`/`success` on both `engine` and
  `web` for that exact SHA** — that run is the acceptance gate.
- **Final external review verdict: PASS — P0 = 0 / P1 = 0 / P2 = 0.**
  A10B1 runtime semantics are accepted and no further runtime hardening
  is required. The review independently confirmed the seven-timeframe
  outcome resolver, the Phase 7 parity contract, exactly three
  intentional divergence classes, first-class `AMBIGUOUS` semantics,
  Mode A exact reconstruction, Mode B partial-horizon resolution, the
  convention-aware Mode B close-time formula, `Decimal`-only price
  semantics, the UTC-only timestamp boundary, Phase 7 non-modification,
  protected-research isolation, the package boundary, and scope
  discipline.
- **P1-1 CLOSED / ACCEPTED.** Frozen invariant: every
  `TargetState.AMBIGUOUS` result has `exit_reference is None`, covering
  base irreducible ambiguity, Mode A lower-timeframe ambiguity and Mode B
  lower-timeframe ambiguity. **No unknown ordering is represented as a
  stop or target execution.**
- **P1-2 CLOSED / ACCEPTED.** The historical resolver validates every
  consumed base and lower candle timestamp as timezone-aware UTC and
  never silently normalizes them; `HistoricalTargetOutcome` additionally
  enforces UTC for a non-null `occurred_at`.
- **P2-1 ACCEPTED.** The convention-aware Mode B expected-count
  implementation is a **formula clarification, not a new outcome
  semantic**. The accepted semantic remains exact, complete, gap-free
  authoritative coverage of the evaluation interval, otherwise
  `INSUFFICIENT_DATA`. **No version bump** —
  `historical-evaluation-v0.2`, `historical-dataset-v0.1` and
  `historical-outcome-policy-v0.2` are unchanged.
- **P2-2 CLOSED / ACCEPTED.** The original nine Phase 7 parity cases
  remain, plus the representative `M15`/`H1`/`H4` matrix. Shared cases
  compare `state`, `exit_reference`, `occurred_at` and `resolution`
  directly against the public `app.backtest.barriers.resolve_target`.
- **Acceptance lineage preserved, not rewritten:** D133 implementation
  submission → D134 external-review hardening → D135 final acceptance.
  Earlier findings and history remain recorded in
  `reviews/OPTION_A_A10B1_REVIEW_CHECKLIST.md`.
- **What A10B1 acceptance covers:** the historical evaluation domain
  identities, `historical-outcome-policy-v0.2`, the seven-timeframe
  resolver, `AMBIGUOUS` semantics, Mode A, Mode B, the
  deterministic/`Decimal`/UTC boundary, Phase 7 parity, and package
  correctness.
- **What it explicitly does NOT mean:** that a historical dataset exists;
  that historical performance has been evaluated; that VSignal has a
  validated win rate; that profitability has been demonstrated; that
  forward-observed evidence exists; or that predictive ML research is
  unlocked. **`HISTORICAL_SIMULATED` remains distinct from
  `FORWARD_OBSERVED`, no global "VSignal accuracy" number exists, and A10
  overall is not complete.**
- **Mechanical validation:** `git diff --check` clean; the diff contains
  documentation, status, review and prompt files only.
  `git diff e6bfb736fb9552f6c924967ddfa5805d31612d84 --
  services/engine/app services/engine/tests services/engine/alembic
  services/engine/research apps/web
  services/engine/tests/test_historical_guard_scope.py` is **empty** —
  runtime is provably unchanged from the accepted D134 implementation. No
  historical evaluation was rerun and no unrelated runtime activity was
  introduced, because D134's implementation CI is the acceptance gate.
- **Phase 7 frozen and byte-identical:** `services/engine/app/backtest`
  tree `b08270aa6203264b0e1769783652437ab3fc01e4`,
  `services/engine/tests/backtest` tree
  `32eed2948c988ba24a1022122ecbea2a996a5936`; no guard baseline moved and
  `tests/test_historical_guard_scope.py` unmodified.
- **Network:** Binance live = 0, Alpha Vantage = 0, Gemini = 0,
  Vercel = 0. No deployment work. **No dataset downloaded; no historical
  performance result generated.**
- **Protected research untouched:** `R2C = LOCKED / DO NOT RUN`;
  `Phase 12B = LOCKED / DO NOT RUN`; `2025 MODEL PERFORMANCE =
  UNCONSUMED`; `2026 EXTERNAL HOLDOUT = UNTOUCHED`
  (`services/engine/research` tree
  `75ac0359d1d6d3516872cc56f5b11ac3ad9f2b8c`). **A10B1 acceptance is NOT
  authorization to resume predictive-model research**, and no protected
  performance artifact was inspected.
- **Status:** **A9 = `DONE / ACCEPTED`. A10A = `DONE / ACCEPTED`. A10B1 =
  `DONE / ACCEPTED`. A10B2 = `UNLOCKED / NEXT`** (not started — it must
  begin in a separate task after this acceptance commit is green).
  **A10B = `ACTIVE`. A10 = `ACTIVE`, not complete. A11-A14 = `LOCKED /
  FUTURE`.**
- **Date:** 2026-09-22

## D136 — Post-A10B1 status consistency cleanup

- **Decision:** reconcile stale current-state wording left behind by the
  D133-D135 lineage. **Documentation/status only — zero runtime change**,
  no dataset, no historical evaluation, no provider call, no deployment.
  This is **not** another A10B1 runtime review: **A10B1 remains `DONE /
  ACCEPTED` (D135)** and that acceptance is unchanged. **A10B2 remains
  `UNLOCKED / NEXT` and was not started.**
- **Starting state:** clean working tree, HEAD exactly
  `e8bfedfeef691d47450259217311b9ca3d4b5bb3`; CI run `35705634672`
  verified `completed`/`success` on both `engine` and `web` for that
  exact SHA.
- **Stale current-state claims corrected:**
  - **`CURRENT_PHASE.md`** opened its A10 passage with the D132-era claim
    "**A10 ... is ACTIVE / DESIGN**; **A10B is `UNLOCKED / NEXT`** — and
    **A10 runtime is NOT STARTED**", which D133 (implementation), D134
    (hardening) and D135 (acceptance) made false. The opening clause now
    states the current status — A10 `ACTIVE`, A10A `DONE / ACCEPTED`,
    A10B `ACTIVE / IMPLEMENTATION`, A10B1 `DONE / ACCEPTED` (D135), A10B2
    `UNLOCKED / NEXT` and not started, A10 overall not complete — and an
    explicit note marks the D129-D132 account that follows as the
    design-freeze lineage *as it stood at each decision point*, with the
    current status being the opening line and the D133-D135 record below.
  - **`docs/ROADMAP.md`** carried the same stale narrative header
    ("ACTIVE / DESIGN ... A10B = `UNLOCKED / NEXT` ... runtime NOT
    STARTED"); it now records A10 `ACTIVE`, A10A `DONE / ACCEPTED`
    (design only), A10B `ACTIVE / IMPLEMENTATION` with A10B1 `DONE /
    ACCEPTED` and A10B2 `UNLOCKED / NEXT`, and still states that A10
    overall is not complete, that no dataset has been downloaded, and
    that no historical performance result has been generated.
  - **`docs/A10_HISTORICAL_SIGNAL_EVALUATION_V2_DESIGN.md`** is an
    accepted D132 artifact whose header made timeless assertions ("No A10
    runtime exists", "`A10 runtime = NOT STARTED`", "`A10B = UNLOCKED /
    NEXT`"). **The accepted design was not rewritten.** Those statements
    are now explicitly scoped as *the state at the D132 acceptance
    point*, and a separate, clearly labelled **current-status annotation
    (added D136, not part of the accepted design)** records A10B1 `DONE /
    ACCEPTED` (D135), A10B2 `UNLOCKED / NEXT` and not started, and A10
    `ACTIVE`. The annotation states that **the protocol semantics in that
    document remain accepted and unchanged**, and the status line was
    updated to match.
- **Historical narrative preserved:** the D129-D132 design lineage,
  earlier review findings, saved prompts and prior checklists were **not**
  rewritten or deleted. Only live/current-state assertions were
  corrected; passages that correctly described the state at their own
  decision point were left intact and, where needed, explicitly labelled
  as historical.
- **A10A protocol semantics unchanged.** No frozen identity, rule,
  equation, map or divergence class was touched, and no version was
  bumped: `historical-evaluation-v0.2`, `historical-dataset-v0.1` and
  `historical-outcome-policy-v0.2` are unchanged.
- **Mechanical validation:** `git diff --check` clean; the diff contains
  status/docs/prompt files only. `git diff
  e8bfedfeef691d47450259217311b9ca3d4b5bb3 -- services/engine/app
  services/engine/tests services/engine/alembic services/engine/research
  apps/web tests` is **empty** — runtime is provably unchanged, and Phase
  7 remains frozen and byte-identical with no guard baseline moved.
- **Network:** Binance live = 0, Alpha Vantage = 0, Gemini = 0,
  Vercel = 0. **No historical dataset was downloaded and no historical
  performance result was generated.**
- **Protected research untouched:** `R2C = LOCKED / DO NOT RUN`;
  `Phase 12B = LOCKED / DO NOT RUN`; `2025 MODEL PERFORMANCE =
  UNCONSUMED`; `2026 EXTERNAL HOLDOUT = UNTOUCHED`. No protected result
  artifact was inspected.
- **Status (unchanged by this task):** **A9 = `DONE / ACCEPTED`. A10A =
  `DONE / ACCEPTED`. A10B1 = `DONE / ACCEPTED`. A10B2 = `UNLOCKED /
  NEXT`** (runtime NOT STARTED). **A10B = `ACTIVE / IMPLEMENTATION`.
  A10 = `ACTIVE`, not complete. A11-A14 = `LOCKED / FUTURE`.**
  `HISTORICAL_SIMULATED` remains distinct from `FORWARD_OBSERVED`, and no
  global "VSignal accuracy" number exists.
- **Date:** 2026-09-22

## D137 — A10B2A historical dataset core (manifest, hash, gap/segment logic)

- **Decision:** implement the **first A10B2 slice** — the pure, offline
  dataset core for `historical-dataset-v0.1`. **Implementation
  submission, NOT acceptance**: A10B2A is `REVIEW_PENDING`. **No provider
  was called, no historical dataset was downloaded, and no historical
  performance result was produced.** The module performs no I/O at all.
  See `docs/A10B2A_HISTORICAL_DATASET_CORE.md` and
  `reviews/OPTION_A_A10B2A_REVIEW_CHECKLIST.md`.
- **Starting state:** clean working tree, HEAD exactly
  `596e44d4441533acecf2e2c29963a59f979f1f69`; CI run `35707264756`
  verified `completed`/`success` on both `engine` and `web`.
- **Added:** `services/engine/app/historical_evaluation/dataset.py`, with
  `errors.py` and `__init__.py` extended. `domain.py` was **not** changed
  (`HISTORICAL_DATASET_VERSION` already lived there). No placeholder
  modules were created for `replay.py`, `opportunities.py`,
  `aggregation.py` or `report.py`.
- **Frozen constants:** window `2022-01-01T00:00:00Z` inclusive to
  `2025-01-01T00:00:00Z` exclusive; symbols `BTCUSDT`/`ETHUSDT`/
  `BNBUSDT`/`SOLUSDT`; timeframes `M1`/`M5`/`M15`/`M30`/`H1`/`H4`/`D1`;
  manifest provider identity **`BINANCE_SPOT_PUBLIC_KLINES`**, while
  individual candles keep the accepted canonical `provider = "BINANCE"` /
  `market = "CRYPTO"` (both enforced). No cross-asset symbol was added,
  and a regression asserts their absence. Canonical series order is
  symbol alphabetical, then timeframe by **ascending interval length**
  (alphabetical would give the meaningless `D1 < H1 < M1`).
- **Streaming scanner:** `scan_series()` consumes a **one-pass**
  `Iterable[Candle]` and holds only O(1) state plus metadata — never
  `len()`, indexing, sorting, or materialization. Enforced by a
  `SinglePassStream` that supports neither `len()` nor indexing and
  raises on re-iteration, and by an AST guard targeting the `candles`
  parameter by name (so `len()` on the small gap/segment metadata lists
  stays legal). Order is **verified, never repaired**.
- **Gap algorithm:** leading gaps anchored to `window_start`, internal
  gaps at `previous + interval` with `missing = delta/interval - 1`, and
  trailing gaps running to `window_end` — detection is not limited to
  gaps between two observed candles. Every candle must sit exactly on the
  window grid. Duplicate (`delta == 0`), backwards (`delta < 0`) and
  off-grid (non-integral) steps are errors; a gap never is. **Nothing is
  filled, interpolated, forward-filled, synthesized, or sourced from
  another provider.**
- **Segments:** each series is partitioned at every gap into maximal
  contiguous runs, indexed `0..N-1` chronologically, holding **metadata
  only** and never candle tuples. A boundary gap does not fabricate an
  empty segment.
- **Accepted validation reused:** `validate_candle` and
  `validate_sequence` are imported unmodified from
  `app.market_data.validation`. Because `validate_sequence` rejects a
  gap, the scanner detects the boundary first, closes the segment, and
  applies the accepted validator **pairwise within a contiguous run** —
  semantically identical to its own internal pairwise loop, keeping it
  authoritative for interval spacing in O(1) memory. It is never applied
  across a gap.
- **Strict boundary:** `open_time`/`close_time`/`fetched_at` must all be
  timezone-aware UTC with zero offset; provider/market/symbol/timeframe
  must match; `is_closed` must be true; a retained candle must satisfy
  `window_start <= open_time < window_end` **and**
  `close_time < window_end`. Nothing is silently normalized (no
  `astimezone()`) and nothing is silently clipped.
- **Canonical timestamp:** `YYYY-MM-DDTHH:MM:SS.ffffffZ`, full
  microsecond precision, fields formatted explicitly rather than via
  `strftime` so output cannot vary by platform or locale. Equivalent UTC
  values (`UTC` vs `timezone(timedelta(0))`) serialize identically.
- **Canonical hash:** UTF-8, one LF-terminated TAB-separated record per
  line, with `DATASET`/`PROVIDER`/`WINDOW_START`/`WINDOW_END` header,
  then per series a `SERIES` record (symbol, timeframe, count, first
  open, last open), its `C` candle records, and `ENDSERIES`, closed by
  `END`. Per accepted §6.4 the candle content is exactly `open_time`,
  `open`, `high`, `low`, `close`, `volume`; **`close_time`,
  `quote_volume`, `trade_count`, `fetched_at` and `is_closed` are
  validated but deliberately not hashed**, so re-acquiring the same
  history at a different `fetched_at` yields the same identity. Every
  `Decimal` goes through the accepted public `canonical_decimal`, making
  the digest independent of ambient `decimal` context and of
  trailing-zero/signed-zero representation. No `repr()`, `pickle`, Python
  object hashing, or uncontrolled JSON. Digest is lowercase 64-char hex.
- **Two-pass architecture:** the accepted format places a series'
  count/first/last **before** its candles, which are unknown until the
  series is scanned — so pass 1 scans and summarizes, and pass 2 re-reads
  the persisted ordered stream into the incremental hasher. **Persistence
  is A10B2B**; buffering a whole series to fake one-pass hashing was
  deliberately not done. The hasher enforces canonical 28-series
  ordering, no missing/duplicate/extra series, exact candle counts,
  first/last agreement, matching symbol/timeframe, strictly ascending
  open times, finalize gating, and post-finalize rejection — and retains
  **no candle collection** (a regression inspects its state).
- **Manifest:** `finalize_manifest()` requires all 28 series present and
  **non-empty** (a wholly empty series is not a valid finalized dataset
  and is never silently omitted), canonically sorts every collection
  regardless of construction order, and enforces segment/candle count
  reconciliation, non-overlapping segment ranges, `missing_bar_count >=
  1`, `candle_count >= 1`, `first <= last`, and lowercase-hex hash
  format. No wall-clock value participates in dataset identity.
- **Validation:** `ruff check .` all checks passed;
  `pytest -q tests/historical_evaluation` **192 passed** (97 A10B1 + 95
  A10B2A); `pytest -q tests/test_historical_guard_scope.py` **14
  passed**; full engine `pytest -q` **2601 passed / 151 skipped / 0
  failed**; `git diff --check` clean. An AST regression proves the module
  imports no network/filesystem module and never calls
  `open`/`now`/`utcnow`/`today`.
- **Protected trees byte-identical** against the starting SHA:
  `services/engine/app/backtest`, `services/engine/tests/backtest`,
  `services/engine/research` and `apps/web`. No research-guard baseline
  moved. **A10B1's runtime (`outcomes.py`, `domain.py`) is unchanged.**
- **One accepted A10B1 test-guard narrowing.** A10B1's structural guard
  (D133) forbade **every** `app.backtest` import. A10B2A scope §4
  explicitly permits reusing the stable **public**
  `app.backtest.canonical.canonical_decimal` rather than forking it, so
  the guard was narrowed to forbid Phase 7 **internals** — every other
  `app.backtest` module, above all `app.backtest.barriers` and its
  private `_scan`/`_covering_slice`/`_resolve_ambiguous` helpers — while
  allowing that one accepted primitive, and it now additionally rejects
  private-helper access spelled through the module. **No A10B1 runtime
  code or outcome semantic changed**, and the guard is stronger in the
  ways that matter. Recorded as an explicit reviewer item.
- **Deliberately not implemented:** Binance HTTP, pagination, rate
  limiting, retry, checkpointing, snapshot formats, page dedup, an
  acquisition CLI, a real manifest or hash, replay, opportunity
  generation, strategy/`AUTO` evaluation, risk orchestration, target
  evaluation over real history, metrics, win rates, Signal Coverage,
  `ReportCore`, database, API, UI and deployment. **No real historical
  dataset exists after D137.**
- **Network:** Binance = 0, Alpha Vantage = 0, Gemini = 0, Vercel = 0.
  All tests offline and synthetic.
- **Protected research untouched:** `R2C = LOCKED / DO NOT RUN`;
  `Phase 12B = LOCKED / DO NOT RUN`; `2025 MODEL PERFORMANCE =
  UNCONSUMED`; `2026 EXTERNAL HOLDOUT = UNTOUCHED`. No prior research
  dataset, Phase 8 result, ML dataset or R2 artifact was read or
  consumed. A10B2A does not authorize predictive-model research.
- **Status:** **A10A = `DONE / ACCEPTED`. A10B1 = `DONE / ACCEPTED`.
  A10B = `ACTIVE / IMPLEMENTATION`. A10B2 = `ACTIVE / IMPLEMENTATION`.
  A10B2A = `REVIEW_PENDING`** (not accepted by this task). **A10B2B =
  `LOCKED / NOT STARTED`. A10 = `ACTIVE`, not complete. A11-A14 =
  `LOCKED / FUTURE`.**
- **Date:** 2026-09-22

## D138 — A10B2A external-review hardening (manifest integrity + pass-2 stream validation)

- **Decision:** close the two P1 findings from the external review of
  D137 (**P0=0 / P1=2 / P2=0**) as a **narrow correctness hardening**.
  **Hardening submission, NOT acceptance**: A10B2A is
  `EXTERNAL_REVIEW_HARDENED / REVIEW_PENDING`. The accepted
  `historical-dataset-v0.1` protocol was **not** redesigned — no version
  bump, no new divergence, and **no change to the canonical hash byte
  format or the hashed field set**, so every digest is unchanged. **No
  provider was called, no historical dataset was downloaded, and no
  historical performance result was produced.** See
  `docs/A10B2A_HISTORICAL_DATASET_CORE.md` §10/§11/§14 and
  `reviews/OPTION_A_A10B2A_REVIEW_CHECKLIST.md`.
- **Starting state:** clean working tree, HEAD exactly
  `af3c21b0bcc73c234c76b43a3523abd7ff7a8991`; CI run `35709787878`
  verified `completed`/`success` on both `engine` and `web`.
- **P1-1 CLOSED — a finalized manifest must actually be final.** Three
  holes are shut. (1) `dataset_hash` was `str | None = None`, so a
  hashless object could call itself a finalized manifest; it is now a
  **required** lowercase 64-character SHA-256 hex `str`, and a pre-hash
  metadata artifact is a `DatasetSeriesScan` collection — a different
  type, by design. (2) `finalize_manifest()` took `window_start`,
  `window_end` and `provider_identity` as parameters, so a manifest built
  over a convenient short window was indistinguishable from the
  production one; the production finalizer is now **unparameterized** —
  `finalize_manifest(scans, *, dataset_hash)` — over the frozen window,
  provider identity and 28-series universe, with the separate, clearly
  named `build_synthetic_manifest()` for tests and tooling. (3) The
  domain types validated themselves but not each other; `DatasetGap`,
  `DatasetSegment` and `DatasetSeriesSummary` now all check universe
  membership, and `DatasetSeriesScan.__post_init__` performs full
  relational reconciliation — segment/gap ownership, indices exactly
  `0..N-1` in chronological order, `len(segments) == segment_count`,
  `sum(segment.candle_count) == candle_count`, non-overlapping
  chronological segment ranges, first/last segment boundaries equal to
  the summary's, and gap topology with exactly `N-1` interior gaps, no
  gap inside an observed segment, and at most one leading and one
  trailing boundary gap.
- **Window-relative coverage:** the scan does not carry its window, so
  the finalizer — which does — now requires each series to account for
  every bar of the declared window
  (`candle_count + sum(gap.missing_bar_count) == window_bars`). This is
  what stops scans taken over some *other* window from being finalized as
  a manifest for this one.
- **P1-2 CLOSED — pass 2 validates the actual hashed stream.** D137's
  hasher took only `DatasetSeriesSummary` objects and checked count,
  first and last, which treated the persisted stream as trusted. The
  hasher now takes the pass-1 `DatasetSeriesScan` objects; **every**
  pass-2 candle is re-validated in full (UTC on `open_time`,
  `close_time` *and* `fetched_at`; canonical `BINANCE`/`CRYPTO`;
  symbol/timeframe ownership; closed-ness; window membership including
  `close_time` not crossing the window end; on-grid placement; the
  accepted `validate_candle`; pairwise `validate_sequence` within a
  contiguous run), and `end_series()` reconciles the **derived** topology
  against pass 1 — summary, every segment (index, boundaries, count,
  order) and every gap (`expected_open_time`, `missing_bar_count`).
- **One algorithm, two passes:** the gap/segment algorithm was extracted
  into a single `_SeriesTopologyTracker`. `scan_series()` is a thin loop
  over it and the hasher drives the same class, so the two passes
  **cannot** drift into subtly different semantics — a second
  implementation agreeing only on the cases someone thought to test was
  the real risk.
- **Why count/first/last is insufficient:** the recorded counterexample.
  At `M30`, pass 1 seeing `00:00, 01:00, 02:00, 03:00` and pass 2 seeing
  `00:00, 00:30, 02:30, 03:00` share candle count, first open **and**
  last open, yet are different datasets — four one-bar segments versus
  two two-bar segments. Topology comparison rejects it; boundary
  comparison would not. A second case holds count, first, last **and**
  segment count equal while moving the boundaries.
- **Bounded memory preserved:** P1-2 was **not** solved by buffering pass
  1. The tracker retains the previous candle, a few counters and the
  small gap/segment metadata lists — never the candle stream — and no
  candle tuple, list or other collection is retained by either pass; a
  regression inspects the hasher's live state to prove it.
- **Error contract:** candle-level violations keep their **precise**
  accepted error type (`CandleNotClosedError`, `OffGridCandleError`,
  `DuplicateCandleError`, …); `DatasetHashStreamError` is reserved for
  stream-shape and topology mismatches. Both derive from
  `HistoricalDatasetError`.
- **Regressions:** 80 new tests — the §11 manifest-integrity set (33
  cases) and the §12 pass-2 set (47 cases), every one of which
  constructs deliberately malformed metadata or a deliberately corrupted
  second pass and requires rejection, plus the hash-neutrality
  (`fetched_at`, `quote_volume`, `trade_count`) and hash-difference
  (`open_time`, OHLCV) proofs and same-stream determinism. `validate_candle`
  is still applied to fields the hash ignores — hash-neutral is not
  unvalidated.
- **Verification:** `ruff check .` clean;
  `pytest -q tests/historical_evaluation` **272 passed**;
  `pytest -q tests/test_historical_guard_scope.py` **14 passed**;
  `pytest -q` (full engine) **2681 passed / 151 skipped / 0 failed**.
- **Unchanged:** `services/engine/app/backtest`,
  `services/engine/tests/backtest`, `services/engine/research` and
  `apps/web` are **byte-identical** to `af3c21b`; the Phase 7 tree hash
  remains `b08270aa6203264b0e1769783652437ab3fc01e4`; A10B1's runtime
  (`outcomes.py`, `domain.py`) is untouched and its outcome semantics are
  unchanged; no guard baseline moved.
- **Network:** Binance = 0, Alpha Vantage = 0, Gemini = 0, Vercel = 0.
  All tests offline and synthetic.
- **Protected research:** `R2C = LOCKED / DO NOT RUN`;
  `Phase 12B = LOCKED / DO NOT RUN`;
  `2025 MODEL PERFORMANCE = UNCONSUMED`;
  `2026 EXTERNAL HOLDOUT = UNTOUCHED`.
- **Status after D138:** `A10A = DONE / ACCEPTED`;
  `A10B1 = DONE / ACCEPTED`; `A10B = ACTIVE / IMPLEMENTATION`;
  `A10B2 = ACTIVE / IMPLEMENTATION`;
  `A10B2A = EXTERNAL_REVIEW_HARDENED / REVIEW_PENDING`;
  `A10B2B = LOCKED / NOT STARTED`; `A10 = ACTIVE / NOT COMPLETE`.
  **No real historical dataset exists after D138.**
- **Prompt:** `prompts/OPTION_A_A10B2A_EXTERNAL_REVIEW_HARDENING_PROMPT.md`

## D139 — A10B2A final external-review hardening (production manifest trust boundary + exact metadata topology)

- **Decision:** close the two remaining P1 findings from the external
  review of D138 (**P0=0 / P1=2 / P2=0**; that review confirmed D138's
  pass-2 closure) as a **very narrow final correctness hardening**.
  **Hardening submission, NOT acceptance**: A10B2A is
  `FINAL_EXTERNAL_REVIEW_HARDENED / REVIEW_PENDING`. The accepted
  `historical-dataset-v0.1` protocol was **not** redesigned — no version
  bump, and **no change to the canonical hash byte format or the hashed
  field set** (the hash-emitting code has zero diff against D138), so
  every digest is unchanged. **No provider was called, no historical
  dataset was downloaded, and no historical performance result was
  produced.** See `docs/A10B2A_HISTORICAL_DATASET_CORE.md` §11/§12/§15
  and `reviews/OPTION_A_A10B2A_REVIEW_CHECKLIST.md`.
- **Starting state:** clean working tree, HEAD exactly
  `0b445169184108879f0369a8c88de37f7fc4d18f`; CI run `35713385824`
  verified `completed`/`success` on both `engine` and `web`, overall
  success.
- **P1-1 CLOSED — the manifest type *is* the production trust boundary.**
  D138 hardened the finalizer, which still left
  `HistoricalDatasetManifest` directly constructible with a valid
  version, provider, UTC window and well-formed hash while carrying zero
  series, an arbitrary short window, or relationally invalid metadata.
  Relying on callers to use the finalizer correctly is not a boundary.
  The type now means exactly one thing — the accepted production dataset
  — and enforces it mechanically: frozen `dataset_version` and
  `provider_identity`; the window **exactly**
  `2022-01-01T00:00:00Z`..`2025-01-01T00:00:00Z`, not merely valid UTC;
  exactly the 28 canonical series **in canonical order**; every series
  non-empty; every gap and segment owned by a summarized series; the flat
  collections regrouped back into `DatasetSeriesScan` objects and
  re-validated, so edited, moved or dropped metadata cannot survive the
  round trip; window-exact topology per series; and a lowercase
  64-character SHA-256 identity.
- **Synthetic manifests are a different type.** `build_synthetic_manifest`
  returned `HistoricalDatasetManifest`, giving a short arbitrary-window
  test artifact the same type as the accepted production dataset. It now
  returns **`SyntheticDatasetManifest`** — a separate immutable type, not
  a subclass in either direction, carrying **no `dataset_version` field
  at all** so it cannot claim to be `historical-dataset-v0.1` evidence,
  with an optional unsealed `dataset_hash`, permitting short injected
  windows, partial universes and empty series. Production A10B2B paths
  require `HistoricalDatasetManifest` and will not accept one. It still
  enforces every structural rule against its own window.
- **P1-1B CLOSED — the manifest is bound to a successful pass-2 run.** A
  syntactically valid hex string is not evidence that a stream was
  validated, so `dataset_hash` is no longer caller-supplied.
  `HistoricalDatasetHasher.finalize()` mints a module-private
  `_PassTwoSeal` carrying that run's digest and the scans it verified,
  and the production manifest requires it. `finalize_manifest(hasher)`
  (equivalently `hasher.finalize_manifest()`) takes the hasher and
  nothing else — no window, provider or digest parameter remains. Frozen
  guarantees: no production manifest before `finalize()` succeeds; none
  from a hasher whose pass-2 topology failed; the digest is exactly that
  run's digest; the metadata is exactly that run's scans; the window and
  provider are the frozen production values.
- **P1-2 CLOSED — exact segment structure.** A segment is a maximal
  contiguous run, so its span and its count are not independent facts:
  `candle_count == (last_open_time - first_open_time) / interval + 1`,
  with boundaries required to sit on the timeframe grid relative to the
  window start. An `H1` segment claiming `00:00..02:00` with
  `candle_count = 2` is self-contradictory — three bars open in that
  range — and is now rejected even when every total reconciles.
- **P1-2 CLOSED — exact interior gap structure.** "The gap lies somewhere
  between the two segments" was not strong enough: a gap's position and
  its count are both implied by the segments it separates. For each
  adjacent pair the separation must be an exact positive interval
  multiple, and there must be exactly one gap with
  `expected_open_time == previous.last_open_time + interval` and
  `missing_bar_count == (current.first_open_time - previous.last_open_time) / interval - 1`.
  Segments `00:00..01:00` and `04:00..05:00` therefore require a gap **at
  02:00** of two bars; a two-bar gap at `03:00` has the right count and
  the wrong position and is rejected. Gaps must also be chronological.
- **Exact leading/trailing gap structure.** Pinned wherever the window is
  known: first observed candle `== window_start` ⇒ no leading gap, else
  exactly one at `window_start` with
  `(first_open_time - window_start) / interval` missing bars;
  `expected_next = last_open_time + interval` equal to `window_end` ⇒ no
  trailing gap, else exactly one at `expected_next` with
  `(window_end - expected_next) / interval` missing bars. No fabricated
  boundary gap, no missing required one, no wrong count or position. A
  wholly empty series is representable only on the synthetic path, as one
  gap covering the whole window; production rejects empty series.
- **Coverage is a cross-check, not a substitute.** The aggregate
  `candle_count + Σ missing == window bars` is retained but explicitly
  demoted to a final cross-check; a regression constructs a balanced-total
  case with wrong gap positions and confirms it is still rejected
  structurally.
- **D138's closure preserved:** shared `_SeriesTopologyTracker`, full
  candle re-validation in both passes, provider/market and UTC checks,
  `validate_candle`/`validate_sequence` reuse, exact pass-1/pass-2
  topology comparison, bounded memory, no candle buffering — all intact
  and still covered by their regressions.
- **Regressions:** 48 new tests. §10 proves direct construction of the
  production type rejects empty/partial/misordered universes, arbitrary
  and non-frozen windows, empty series, and inconsistent gap/segment
  metadata. §11 proves the hash binding — no arbitrary `"0" * 64`, no
  manifest before finalization, none from a failed pass-2 run, digest and
  scans exactly the hasher's, hashed-field changes propagate and
  hash-neutral changes do not. §12 covers every listed topology case
  (A-I). No test hard-codes a fake digest to build a production-final
  object: they run a genuine sparse two-pass over the real frozen window.
- **Verification:** `ruff check .` clean; `git diff --check` clean;
  `pytest -q tests/historical_evaluation` **320 passed**;
  `pytest -q tests/test_historical_guard_scope.py` **14 passed**;
  `pytest -q` (full engine) **2729 passed / 151 skipped / 0 failed**.
- **Unchanged:** `services/engine/app/backtest`,
  `services/engine/tests/backtest`, `services/engine/research` and
  `apps/web` are **byte-identical** to `0b44516`; the Phase 7 tree hash
  remains `b08270aa6203264b0e1769783652437ab3fc01e4`; A10B1's runtime
  (`outcomes.py`, `domain.py`) is untouched; no guard baseline moved.
- **Network:** Binance = 0, Alpha Vantage = 0, Gemini = 0, Vercel = 0.
  All tests offline and synthetic.
- **Protected research:** `R2C = LOCKED / DO NOT RUN`;
  `Phase 12B = LOCKED / DO NOT RUN`;
  `2025 MODEL PERFORMANCE = UNCONSUMED`;
  `2026 EXTERNAL HOLDOUT = UNTOUCHED`.
- **Status after D139:** `A10A = DONE / ACCEPTED`;
  `A10B1 = DONE / ACCEPTED`; `A10B = ACTIVE / IMPLEMENTATION`;
  `A10B2 = ACTIVE / IMPLEMENTATION`;
  `A10B2A = FINAL_EXTERNAL_REVIEW_HARDENED / REVIEW_PENDING`;
  `A10B2B = LOCKED / NOT STARTED`; `A10 = ACTIVE / NOT COMPLETE`.
  **No real historical dataset exists after D139.**
- **Prompt:** `prompts/OPTION_A_A10B2A_FINAL_EXTERNAL_REVIEW_HARDENING_PROMPT.md`

## D140 — A10B2A final acceptance closeout (historical dataset core)

- **Decision:** **accept A10B2A — `DONE / ACCEPTED`.** Independent
  external review of the full D137 + D138 + D139 lineage is complete:
  **PASS, P0 = 0 / P1 = 0 / P2 = 0**. A10B2A's runtime semantics and
  dataset-core trust boundaries are accepted and no further runtime
  hardening is required. **Acceptance closeout only — zero runtime
  change**: D140 touches documentation, status surfaces, the review
  checklist and the verbatim prompt, and nothing else. See
  `docs/A10B2A_HISTORICAL_DATASET_CORE.md` §16/§17 and
  `reviews/OPTION_A_A10B2A_REVIEW_CHECKLIST.md`.
- **Starting state / acceptance gate:** clean working tree, HEAD exactly
  `8d3eaf940818e9a0c4eaa25b9a253b8c837a1b50`; CI run `35715529229`
  verified `completed`/`success` on both `engine` and `web` for exactly
  that SHA, overall success.
- **Accepted lineage, preserved not erased:** **D137** implemented the
  historical dataset core; **D138** closed the first review round
  (P0=0/P1=2/P2=0) with pass-2 stream validation and manifest relational
  integrity; **D139** closed the second round (P0=0/P1=2/P2=0) with the
  production manifest trust boundary and exact metadata topology;
  **D140** is the acceptance closeout. The earlier findings and their
  closures remain recorded verbatim — the review history is part of the
  evidence.
- **Accepted identity and universe:** `historical-dataset-v0.1`; window
  `2022-01-01T00:00:00Z` inclusive to `2025-01-01T00:00:00Z` exclusive;
  symbols `BTCUSDT`/`ETHUSDT`/`BNBUSDT`/`SOLUSDT`; timeframes
  `M1`/`M5`/`M15`/`M30`/`H1`/`H4`/`D1`; dataset provider identity
  `BINANCE_SPOT_PUBLIC_KLINES` with candle `BINANCE`/`CRYPTO`; exactly 28
  production series, resolved through `TIMEFRAME_SECONDS_V2`.
- **Accepted scanner:** bounded-memory and one-pass over
  `Iterable[Candle]`, no full-series materialization, chronological order
  **verified and never repaired**, accepted market-data validators reused
  unmodified, UTC and provider/market enforced, closed candles only,
  frozen-window enforcement, **no gap repair**, leading/internal/trailing
  gaps exposed as evidence, and maximal contiguous segment metadata.
- **Accepted two-pass hashing:** pass 1 validation plus summary and
  gap/segment metadata; pass 2 re-reads the persisted ordered candles,
  fully re-validates them, requires an exact topology match against pass
  1, and folds them into an incremental SHA-256. Both passes drive the
  shared topology algorithm; there is no candle-stream buffering. The
  canonical hash byte contract is unchanged: hashed fields are exactly
  `open_time`, `open`, `high`, `low`, `close`, `volume`, while
  `close_time`, `quote_volume`, `trade_count`, `fetched_at` and
  `is_closed` are validated but excluded. Serialization uses the accepted
  `canonical_decimal` and the canonical A10 UTC timestamp.
- **Accepted production manifest trust boundary:**
  `HistoricalDatasetManifest` is the production-final dataset type and
  requires `historical-dataset-v0.1`, `BINANCE_SPOT_PUBLIC_KLINES`, the
  exact frozen production window, exactly the 28 canonical series in
  canonical order, every production series non-empty, exact relational
  metadata, exact window topology, a valid dataset hash, and metadata
  equal to the scans verified by the successful pass-2 hasher. The
  supported public production path is **hasher → successful pass 2 →
  `finalize()` → `finalize_manifest()`**, and there is **no supported
  production API that accepts an arbitrary raw digest as evidence**.
  `SyntheticDatasetManifest` remains a distinct non-production type that
  never claims `historical-dataset-v0.1` evidence.
- **Accepted exact topology (frozen):** segment
  `candle_count == (last_open_time - first_open_time) / interval + 1`
  with grid-valid boundaries; interior gap
  `expected_open_time == previous.last_open_time + interval` and
  `missing_bar_count == (current.first_open_time - previous.last_open_time) / interval - 1`;
  leading and trailing gaps derived exactly from the dataset window; and
  the aggregate identity `observed + missing == expected window bars`
  retained as a **final cross-check only**.
- **Zero runtime change, proven:**
  `git diff 8d3eaf940818e9a0c4eaa25b9a253b8c837a1b50 -- services/engine/app services/engine/tests services/engine/alembic services/engine/research apps/web tests`
  is **empty**; `git diff --check` clean. The Phase 7 tree hash remains
  `b08270aa6203264b0e1769783652437ab3fc01e4`. No change to
  `app/historical_evaluation/` or `app/backtest/`.
- **Network:** Binance = 0, Alpha Vantage = 0, Gemini = 0, Vercel = 0. No
  deployment, no historical acquisition.
- **Protected research:** `R2C = LOCKED / DO NOT RUN`;
  `Phase 12B = LOCKED / DO NOT RUN`;
  `2025 MODEL PERFORMANCE = UNCONSUMED`;
  `2026 EXTERNAL HOLDOUT = UNTOUCHED`. No protected artifact was
  inspected.
- **Claim boundaries:** accepting A10B2A accepts the **pure historical
  dataset protocol and core** only. It does **not** mean the real
  historical dataset has been downloaded, that a real dataset hash
  exists, that historical replay has run, that a win rate exists, that
  profitability is demonstrated, that forward-observed evidence exists,
  or that research is unlocked. **No historical dataset has been
  downloaded. No historical performance result has been generated. No
  global "VSignal accuracy" number exists.** `HISTORICAL_SIMULATED`
  remains distinct from `FORWARD_OBSERVED`.
- **Status after D140:** `A10A = DONE / ACCEPTED`;
  `A10B1 = DONE / ACCEPTED`; **`A10B2A = DONE / ACCEPTED`**;
  **`A10B2B = UNLOCKED / NEXT`, not started**;
  `A10B = ACTIVE / IMPLEMENTATION`; `A10B2 = ACTIVE / IMPLEMENTATION`;
  `A10 = ACTIVE / NOT COMPLETE`; `A11`-`A14 = LOCKED / FUTURE`. Neither
  A10 nor A10B is complete.
- **Prompt:** `prompts/OPTION_A_A10B2A_ACCEPTANCE_CLOSEOUT_PROMPT.md`

## D141 — Full product UI clarity & consistency pass (frontend only)

- **Decision:** refine the clarity, consistency, responsive behaviour and
  accessibility of **every current user-facing VSignal page** without
  changing any product semantics. **Implementation submission, NOT
  acceptance**: D141 is `IMPLEMENTED / EXTERNAL_REVIEW_PENDING`.
  Frontend only — no engine, strategy, AUTO, risk, NEWS, scanner,
  history, chart-review, historical-evaluation, API-contract or
  BFF-validation semantics changed, and no provider was called. See
  `docs/D141_PRODUCT_UI_REFINEMENT.md` and
  `reviews/D141_PRODUCT_UI_REVIEW_CHECKLIST.md`.
- **Starting state:** clean working tree, HEAD exactly
  `954963498e8a7d802ea44819391db29fd7be7dd5`; CI run `35717715213`
  verified `completed`/`success` on both `engine` and `web`.
- **Audit finding driving the work:** pages hand-rolled their own
  headings and state blocks, spacing was done with inline spacer divs,
  and nearly every field rendered as an equal-weight `.vs-stat` in a
  `.vs-grid` — so nothing on a page dominated anything else. The Signal
  AI risk block was the clearest symptom: Entry, Stop Loss, TP1, TP2 and
  TP3 competed as five identical stats.
- **Shared language first:** one spacing ramp (`--s1`…`--s6` =
  4/8/12/16/24/32), a small type scale, and `--success`/`--unavailable`
  added across all three theme scopes; tabular numerals for trading
  values; nothing rendering below 12px; a calm loading pulse replacing
  the running shimmer. Three primitives were created — `PageHeader`,
  `StateCard`/`LoadingCard`, `Stat`/`DefinitionRow` — each with five or
  more call sites. `PrimaryMetric`, `StatusBadge` and `DataGrid` were
  deliberately **not** created (one-file use, or already covered by
  `.vs-badge`/`.vs-grid`).
- **Signal AI risk redesign (mandatory):** the primary presentation is
  now exactly **Entry / Stop Loss (SL) / Take Profit (TP)**. The
  displayed TP comes from
  `risk.decision.targets.find((target) => target.level === 1)` — never
  recomputed, averaged, strategy-chosen or taken from the highest
  target. **TP2 and TP3 remain in the backend contract and are simply
  not displayed.** A missing level-1 target renders `—`; a Take Profit
  is never fabricated.
- **Bias separated from setup:** the risk block states both
  `Arah rencana risiko` and `Trade Setup` (*Dapat digunakan* / *Tidak
  dapat digunakan*). When the risk engine rejects the plan — a `BUY`
  bias with a `NO_TRADE` risk decision — the three prominent values are
  not shown; the page shows the unusable setup, the authoritative
  `riskReasonCopy(...)` reason, and the Entry/Stop numbers demoted to
  quiet rows labelled *(diagnostik)*, so it can never read as "BUY @
  entry, SL, TP". An unavailable risk scenario still shows its real
  stable status and never a price derived from the candle close.
- **Page hierarchy:** Signal AI reordered to Market → Strategy → Signal
  → Risk → NEWS → Metadata Teknis, with the three version strings moved
  out of the Strategy card into the final metadata section (still
  contract-sourced). Scanner's nine-stat cards became one scannable
  record per market — a real `<table>` with column headers on wide
  viewports, recomposed into stacked labelled records at ≤900px, with a
  wide table scrolling inside its own card rather than the page. History
  gained a real empty state; Chart Review gained an explicit idle state.
- **Accepted semantics preserved:** every market still rendered in
  canonical order with no hiding; D104 Finding 2 intact (breakout **and**
  breakdown each explicitly visible and labelled per market); a market
  with no detected conditions still says so; `NO_TRADE` never relabelled
  "HOLD"; disclosures intact and consistent.
- **Accessibility:** active navigation now carries `aria-current="page"`
  plus weight and an inset rule rather than colour alone; the scanner
  uses real `scope="col"` headers, row headers and a screen-reader
  caption; visually-hidden headings use a proper `clip` utility instead
  of `left: -9999px`; only genuine errors announce as `role="alert"`, so
  an unavailable provider or a `NO_TRADE` outcome is not styled or
  announced as a failure.
- **Responsive audit:** all six pages measured at 375/768/1024/1440 —
  no horizontal page overflow, no element past the viewport, exactly one
  `<h1>`, both nav landmarks present, at all twenty combinations.
  Populated Signal AI (usable and rejected risk) and Scanner states were
  captured and reviewed at the same widths.
- **Verification:** `pnpm lint`, `pnpm typecheck`, `pnpm build` clean;
  `pnpm test:run` **323 passed**; `pnpm test:e2e` **29 passed**.
  `git diff` against the starting SHA over `services/engine/app`,
  `services/engine/tests` and `services/engine/research` is empty.
- **Network:** Binance = 0, Alpha Vantage = 0, Gemini = 0, Vercel = 0.
  No deployment, no historical acquisition.
- **Tooling note:** the installed UI UX Pro Max skill provides only
  `SKILL.md` in this environment — its `scripts/search.py`,
  `references/` and CSV design database are absent — so its built-in
  priority framework was applied and **no** recommendation here is
  database-backed. Its trend-oriented style suggestions would in any case
  have been rejected under the D141 no-AI-slop constraint.
- **Status after D141:** `D141 = IMPLEMENTED / EXTERNAL_REVIEW_PENDING`;
  `A10A`, `A10B1`, `A10B2A` remain `DONE / ACCEPTED`;
  `A10B2B = UNLOCKED / NEXT`, not started; `A10 = ACTIVE / NOT
  COMPLETE`.
- **Prompt:** `prompts/OPTION_A_D141_FULL_PRODUCT_UI_REFINEMENT_PROMPT.md`

## D142 — D141 external-review micro-hardening (nested navigation active state)

- **Decision:** close the single P2 from the external review of D141
  (**P0=0 / P1=0 / P2=1**) as a very small frontend UX/accessibility fix.
  **Hardening submission, NOT acceptance**: D141 is
  `EXTERNAL_REVIEW_HARDENED / REVIEW_PENDING`. Nothing was redesigned, the
  design system was not reopened, and no page CSS or component other than
  the shared AppShell changed. See `docs/D141_PRODUCT_UI_REFINEMENT.md`
  and `reviews/D141_PRODUCT_UI_REVIEW_CHECKLIST.md`.
- **Starting state:** clean working tree, HEAD exactly
  `5912ed78b52ab0fdc0dbd1f3aae74fcb21f18483`; CI run `35721859840`
  verified `completed`/`success` on both `engine` and `web`.
- **P2-1 CLOSED — the section stays current on nested routes.** The
  AppShell computed active state as `pathname === item.href`. That is
  correct for `/history` and wrong for `/history/[id]`, which D141
  explicitly covers: viewing a history detail page left **neither** nav
  marking Riwayat as the current section, so the accessibility contract
  ("the current product section remains clear") was not met there.
- **The rule**, shared by both navs so the two cannot drift:

  ```ts
  isNavItemActive(pathname, href) =
    href === "/" ? pathname === "/"
                 : pathname === href || pathname.startsWith(`${href}/`);
  ```

  `/` stays exact — under a prefix rule it would match every route. Every
  other destination owns its own subtree. The trailing slash is
  load-bearing: a bare `startsWith` would let `/history-other` activate
  `/history`, which the regressions now forbid.
- **Both navs, unchanged contract:** desktop and mobile call the same
  function for both `data-active` and `aria-current="page"`, so the
  active destination is still announced rather than conveyed by colour
  alone. The five accepted destinations are untouched.
- **Regressions:** the AppShell suite grew from 3 to 11 tests — a
  table-driven case per destination asserting exactly one current item
  **in each nav**, plus `/history/abc-123` and
  `/history/some/deeper/path` (Riwayat current on desktop and mobile),
  `/history-other` (nothing current), and the existing
  colour-independence check. Both wrong implementations were confirmed to
  fail them: an unsafe `startsWith` fails the boundary case, and the
  pre-D142 exact equality fails both nested cases.
- **Verification:** `pnpm lint`, `pnpm typecheck`, `pnpm build` clean;
  `pnpm test:run` **331 passed**; `pnpm test:e2e` **29 passed**;
  `git diff --check` clean.
- **Unchanged:** `services/engine/app`, `services/engine/tests` and
  `services/engine/research` are byte-identical to D141. No engine, API,
  strategy, AUTO, risk, NEWS, scanner, history-persistence,
  chart-review, historical-evaluation or A10 semantics changed.
- **Network:** Binance = 0, Alpha Vantage = 0, Gemini = 0, Vercel = 0.
- **Status after D142:** `D141 = EXTERNAL_REVIEW_HARDENED /
  REVIEW_PENDING`; `A10A`, `A10B1`, `A10B2A` remain `DONE / ACCEPTED`;
  `A10B2B = UNLOCKED / NEXT`, not started; `A10 = ACTIVE / NOT COMPLETE`.
- **Prompt:** `prompts/OPTION_A_D142_D141_NAV_HARDENING_PROMPT.md`

## D143 — D141 external-visual-review hardening (legacy analysis presentation)

- **Decision:** close the single P1 from the independent **visual** review
  of D141+D142 (**P0=0 / P1=1 / P2=0**; the source review had already
  passed). **Hardening submission, NOT acceptance**: D141 is
  `EXTERNAL_VISUAL_REVIEW_HARDENED / REVIEW_PENDING`. Presentation only —
  no engine, API, BFF, risk-calculation, target-calculation, strategy,
  NEWS, AUTO, history-persistence, chart-review or A10 semantics changed,
  and no provider was called. See `docs/D141_PRODUCT_UI_REFINEMENT.md`
  §6b and `reviews/D141_PRODUCT_UI_REVIEW_CHECKLIST.md`.
- **Starting state:** clean working tree, HEAD exactly
  `05e60f5340041a8ee02e38de9a5e123838771119`; CI run `35724585803`
  verified `completed`/`success` on both `engine` and `web`.
- **Finding:** `/signal-ai` read clearly after D141, but the main `/`
  Analisis result still used the older flat-stat presentation —
  `MarketOverviewCard` rendered ten equal-weight stats,
  `RiskScenarioCard` twelve plus a TP1/TP2/TP3 list, and both misused
  `.vs-notice` as list chrome. That contradicted D141's product-wide goal
  of one coherent decision-support workspace.
- **Market Overview:** now primary context (symbol, timeframe, trading
  style, latest close), then compact secondary candle data
  (open/high/low/volume/trade count) as definition rows, then a quiet
  `.vs-meta` provenance strip (candle open/close, market-data timestamp,
  provider). **No contract field was dropped** to simplify the card.
- **Technical Analysis:** the decision summary — Technical Bias, Signal
  Strength, Technical Score — now reads as one line before any indicator.
  Contributions and quality notes became plain lists. The disclosure is
  unchanged and Signal Strength is still never presented as a
  probability.
- **Risk Scenario:** `Bias Kandidat` and `Trade Setup` are stated as two
  different claims, followed by the primary trio **Entry / Stop Loss (SL)
  / Take Profit (TP)**. Exact sources: Entry is the authoritative
  `riskScenario.reference_entry`, SL is `decision.stop`, TP is
  `decision.targets.find((target) => target.level === 1)` — never
  recomputed, averaged, or replaced by a higher level. `analysis_price`
  stays visible as diagnostic context and is **never** promoted into
  Entry, preserving the accepted authoritative-entry boundary. **TP2 and
  TP3 remain in the contract and in stored history artifacts and are not
  displayed**; a missing level-1 target renders `—`.
- **NO_TRADE:** a final direction of `NO_TRADE` withholds the primary
  trio entirely — the card shows the unusable setup, the authoritative
  `riskReasonCopy(...)` reason, and the levels as quiet rows labelled
  *(diagnostik)*, so it cannot read as an actionable plan. When no
  reference entry exists, no Entry is rendered in any form.
- **History detail:** `/history/[id]` reuses these components, so stored
  snapshots gained the same hierarchy with **no data mutation** — a
  regression asserts the card leaves the artifact's three targets intact
  — and no change to history persistence.
- **Contracts kept separate:** the v1 analysis contract was not made to
  pretend to be v3; no `StrategyFamily`/`AUTO`/`NEWS` semantics were
  ported into the legacy page. Visual consistency, not contract
  unification.
- **Ponytail:** the only structural addition was moving the existing
  `Metric` out of `SignalAiResultView` into `components/ui/Stat.tsx`,
  once a second risk view genuinely needed it. Everything else reused
  `Stat`, `DefinitionRow`, `.vs-setup`, `.vs-defs`, `.vs-metrics` and
  `.vs-meta`. Two small shared rules (`.vs-subheading`, `.vs-empty-note`)
  replaced repeated inline font sizes. No new dependency, no new page.
- **Regressions:** a new `riskScenarioCard.test.tsx` covers all twelve
  required semantics — authoritative entry, SL source, TP from level 1,
  TP2/TP3 labels and prices absent, contract targets left intact, missing
  TP1 as `—`, NO_TRADE non-actionable, candidate vs final direction,
  risk reasons visible, unavailable entry never fabricated, and
  `analysis_price` never substituted. Both wrong implementations were
  confirmed to fail them (entry from `analysis_price`: 2 failures; TP as
  highest target: 3 failures).
- **Visual QA:** Analisis at 375/768/1024/1440 and history detail at 375
  and 1440, plus the NO_TRADE risk case — no horizontal overflow, no
  element past the viewport, no clipped numbers.
- **Verification:** `pnpm lint`, `pnpm typecheck`, `pnpm build` clean;
  `pnpm test:run` **343 passed**; `pnpm test:e2e` **29 passed**;
  `git diff --check` clean.
- **Unchanged:** `services/engine/app`, `services/engine/tests` and
  `services/engine/research` are byte-identical to D142.
- **Network:** Binance = 0, Alpha Vantage = 0, Gemini = 0, Vercel = 0.
- **Status after D143:** `D141 = EXTERNAL_VISUAL_REVIEW_HARDENED /
  REVIEW_PENDING`; `A10A`, `A10B1`, `A10B2A` remain `DONE / ACCEPTED`;
  `A10B2B = UNLOCKED / NEXT`, not started; `A10 = ACTIVE / NOT COMPLETE`.
- **Prompt:** `prompts/OPTION_A_D143_ANALYSIS_UI_HARDENING_PROMPT.md`

## D144 — Full product UI final acceptance closeout (D141 + D142 + D143)

- **Decision:** **accept the UI-refinement lineage — `DONE / ACCEPTED`.**
  **D141** (full-product UI clarity and consistency pass), **D142**
  (nested-navigation active state) and **D143** (legacy-analysis
  presentation) are accepted as one reviewed unit. **Final review result:
  PASS, P0 = 0 / P1 = 0 / P2 = 0.** **Acceptance closeout only — zero
  runtime change**: D144 touches documentation, status surfaces, the
  review checklist and the verbatim prompt, and nothing else. See
  `docs/D141_PRODUCT_UI_REFINEMENT.md` and
  `reviews/D141_PRODUCT_UI_REVIEW_CHECKLIST.md`.
- **Starting state / acceptance gate:** clean working tree, HEAD exactly
  `dbc7aef9e8443fbec66108222a468e306d63faf6`; CI run `35727342430`
  verified `completed`/`success` on both `engine` and `web` for exactly
  that SHA, overall success.
- **Lineage, preserved not erased:** D141's external source review
  returned **P0=0/P1=0/P2=1** — navigation active state used exact
  pathname equality, so `/history/[id]` marked no section current; **D142**
  closed it with a segment-safe rule shared by both navs and returned
  **P0=0/P1=0/P2=0**. A subsequent production **visual** review raised
  **P0=0/P1=1/P2=0** — the legacy `/` Analisis result still read as a flat
  stat wall, with Market Overview at one weight throughout, a weaker
  Technical Analysis hierarchy than Signal AI, and a Risk Scenario showing
  many equal diagnostics plus TP1/TP2/TP3. **D143** closed it and returned
  **P0=0/P1=0/P2=0**. Every finding and closure stays recorded.
- **Evidence behind the verdict, stated precisely:** implementer
  responsive/visual QA covered the required widths (all six pages at
  375/768/1024/1440, plus D143's Analisis and history-detail
  re-measurement); independent external source review verified the
  semantics and the hierarchy implementation across three rounds; the user
  manually **spot-checked** the updated Signal AI surface in production and
  accepted the presentation; the final product-owner decision is ACCEPTED.
  **No independent reviewer stepped through all 24 page × viewport
  screenshots, and no such evidence is claimed.**
- **Frozen accepted UI decisions:** a restrained, information-first
  trading decision-support workspace — useful density rather than a sparse
  SaaS layout, restrained semantic colour, no AI-dashboard aesthetic, no
  decorative gradients/neon/glassmorphism/gratuitous animation. Navigation
  stays Analisis · Signal AI · Review Chart · Riwayat · Scanner with
  segment-safe active routing shared by desktop and mobile, and
  `/history/[id]` under Riwayat. **Signal AI risk:** Entry / Stop Loss (SL)
  / Take Profit (TP) as the primary actionable values, TP from the
  `level === 1` target, TP2/TP3 in the contract but not displayed, a
  rejected setup explicitly non-actionable, strategy bias never an
  actionable recommendation by implication, missing TP1 as `—`, versions
  dynamically sourced. **Legacy Analisis risk:** Entry is the
  authoritative `reference_entry` with `analysis_price` diagnostic, SL is
  `decision.stop`, TP is the `level === 1` target, TP2/TP3 in
  contract/history but not user-facing, `NO_TRADE` withholds the
  actionable metrics, candidate and final direction stay distinct, history
  snapshots unmutated. **Scanner:** comparison-oriented — semantic table
  wide, stacked records narrow, breakout and breakdown separate, no
  cherry-picking. **States:** unavailable is not automatically an error,
  `NO_TRADE` is not an error and is never renamed "HOLD", and only genuine
  failures get error treatment.
- **Zero runtime change, proven:** `git diff dbc7aef` over `apps/web`,
  `services/engine/app`, `services/engine/tests` and
  `services/engine/research` is **empty**; `git diff --check` clean. The
  accepted D141/D142/D143 runtime stands exactly as reviewed.
- **Network:** Binance = 0, Alpha Vantage = 0, Gemini = 0, Vercel = 0. No
  new live smoke was required or run.
- **Claim boundaries:** acceptance is presentation only. It changes no
  engine, strategy, AUTO, NEWS, risk-calculation, ReferenceQuote,
  scanner-backend, history-persistence, chart-review, API, BFF,
  historical-evaluation or predictive-research semantics, and introduces
  no claim of guaranteed return, guaranteed TP, validated probability,
  autonomous execution, global accuracy or profitability. VSignal remains
  a decision-support product.
- **Protected research:** `R2C = LOCKED / DO NOT RUN`;
  `Phase 12B = LOCKED / DO NOT RUN`;
  `2025 MODEL PERFORMANCE = UNCONSUMED`;
  `2026 EXTERNAL HOLDOUT = UNTOUCHED`. D144 unlocks no research.
- **Status after D144:** UI refinement **CLOSED** — no further UI phase
  unless a concrete defect is reported. `A10A = DONE / ACCEPTED`;
  `A10B = ACTIVE / IMPLEMENTATION`; `A10B1 = DONE / ACCEPTED`;
  `A10B2A = DONE / ACCEPTED`; `A10B2B = UNLOCKED / NEXT`, **not started**;
  `A10 = ACTIVE / NOT COMPLETE`. No historical dataset downloaded, no
  historical performance result generated, `HISTORICAL_SIMULATED` still
  distinct from `FORWARD_OBSERVED`, and no global "VSignal accuracy"
  number exists. Next engineering work is **A10B2B — Historical Dataset
  Acquisition + Persistence**.
- **Prompt:** `prompts/OPTION_A_D144_UI_FINAL_ACCEPTANCE_CLOSEOUT_PROMPT.md`

## D145 — A10B2B1 historical acquisition + persistence foundation

- **Decision:** implement the **first A10B2B slice** — the offline
  acquisition and persistence infrastructure for the accepted historical
  dataset. **Implementation submission, NOT acceptance**: A10B2B1 is
  `IMPLEMENTED / EXTERNAL_REVIEW_PENDING`. **No real historical dataset
  was downloaded, no real production dataset hash exists, no replay ran
  and no performance result was produced.** See
  `docs/A10B2B1_HISTORICAL_ACQUISITION_PERSISTENCE.md` and
  `reviews/OPTION_A_A10B2B1_REVIEW_CHECKLIST.md`.
- **Starting state:** clean working tree, HEAD exactly
  `d3b25ef3c444b20de76b6e4eedebc24d75a989be`; CI run `35728812575`
  verified `completed`/`success` on both `engine` and `web`.
- **Why the split:** acquiring ~1.6 M `M1` candles per symbol across 28
  series is a one-way, hours-long, rate-limited operation. Running it
  before the code that writes and verifies it has been reviewed would mean
  discovering a storage or checkpoint defect only after the download. So
  **A10B2B1** builds and proves the infrastructure offline, and
  **A10B2B2** (the controlled real materialization) stays **LOCKED** until
  A10B2B1 is externally accepted.
- **Added:** `services/engine/app/historical_evaluation/acquisition.py` and
  `persistence.py`, with `errors.py` extended by
  `HistoricalAcquisitionError` and `PersistedDatasetError`. No
  `replay.py`, `opportunities.py`, `aggregation.py`, `report.py` or CLI —
  those are later slices. No new dependency.
- **Frozen production entry point:**
  `acquire_production_dataset(provider, root, *, clock, sleeper)` takes no
  universe, window or provider-identity parameter — those are frozen
  protocol constants, so there is no production argument that could
  quietly acquire something other than the accepted dataset. Internal
  `_acquire_series` accepts an injected range for focused offline tests.
  Traversal reuses `CANONICAL_SERIES_KEYS`; no second ordering policy.
- **Page orchestration:** `request_end = min(cursor + PAGE_CANDLES *
  interval_ms, frozen_window_end)` with `PAGE_CANDLES =
  BinanceSpotProvider.MAX_PAGE_SIZE` (1000), so each call spans at most one
  page worth of expected intervals and requests are half-open and
  contiguous. A non-empty page advances to `last open_time + interval_ms`;
  an **empty** page advances to `request_end`, which is what lets
  acquisition cross a long exchange outage instead of stopping
  permanently before later candles. A non-advancing cursor fails loudly.
- **Ordering and filtering:** provider response order is not authority —
  each bounded page is sorted (≤ 1000 rows, never a series) and duplicate
  or backwards open times are rejected within and across pages. Only
  in-window, window-end-respecting, closed candles reach persistence; a
  boundary row is dropped, never clipped. **Gaps stay gaps** — nothing is
  filled, interpolated or synthesized, and the accepted A10B2A scanner
  remains the sole owner of gap semantics.
- **Retries:** only `ProviderRateLimited` and `MarketDataUnavailable` are
  transient — `MAX_ATTEMPTS = 4` with `1s/2s/4s` through an injected
  sleeper. `MarketDataInvalid`, dataset-validation failures and
  programming errors are never retried. Exhaustion raises
  `HistoricalAcquisitionError` preserving the cause and leaves the
  checkpoint unmoved.
- **Storage:** one NDJSON file per series carrying every `Candle` field
  explicitly, with canonical A10 UTC timestamps and decimals written via
  `str()` so the exact value and exponent survive. `snapshot.json` records
  the frozen contract and refuses an incompatible resume rather than
  migrating. Decoding rejects invalid JSON, wrong record shape,
  non-canonical timestamps, invalid or non-finite decimals, bool-as-int
  `trade_count`, non-boolean `is_closed`, foreign provider/market, and a
  symbol/timeframe mismatch — and is explicitly **not** a substitute for
  the accepted dataset validation that still follows.
- **Durability:** candle bytes are flushed and **fsynced before** the
  checkpoint that describes them is atomically replaced, and the committed
  offset is read from the file rather than assumed — so the checkpoint can
  never lead the durable data. A shorter-than-committed file is
  corruption; a longer one is an uncommitted crash tail that is truncated
  away, making a re-run idempotent at the page-commit boundary. Completion
  renames the partial file first, then marks `COMPLETE`, with exactly one
  narrow recovery for a crash in between. A `COMPLETE` series is never
  refetched. The checkpoint carries **no dataset hash**.
- **Two-pass verification:** `verify_persisted_dataset(root)` streams each
  series into the accepted `scan_series` (pass 1, metadata only), then
  **re-reads every candle from disk** through the A10B2A hasher (pass 2)
  and produces a manifest only via the sealed `finalize_manifest(hasher)`
  path. The `manifest.json` sidecar is audit metadata: it carries **no
  seal**, no API reconstructs a trusted manifest from it, and an existing
  sidecar is compared against freshly verified evidence with any mismatch
  failing. The sidecar reports evidence; it cannot create it.
- **Bounded memory:** no production path materializes a series. Writes
  hold one bounded page; `iter_persisted_series` is a generator; both
  passes stream from disk.
- **Tests (92 new, all offline):** acquisition (25) covers the frozen
  universe and signature, the v2 interval mapping for all seven
  timeframes, bounded half-open windows, both cursor rules, ordering and
  duplicate rejection, the window/closed filter, durable commits, the
  retry matrix, and completed-series reuse. Persistence/resume (37) covers
  exact round-trip including decimal exponents, every rejection case,
  checkpoint reconciliation, resume, and completion-crash recovery.
  Two-pass integration (10) builds all 28 series, produces a genuine
  sealed manifest, proves hash stability and hash-neutrality, and rejects
  candle and sidecar tampering.
- **Tests proven to bite:** four deliberate breakages were introduced and
  reverted — an unsafe commit that advances the checkpoint before fsync (5
  failures), a resume that skips truncating the crash tail (1), a
  `COMPLETE` series refetched instead of reused (2), and a verifier that
  short-circuits on the sidecar instead of re-reading candles (4).
- **Verification:** `ruff check .` clean;
  `pytest -q tests/historical_evaluation` **392 passed**;
  `pytest -q tests/test_historical_guard_scope.py` **14 passed**;
  `pytest -q` (full engine) **2801 passed / 151 skipped / 0 failed**;
  `git diff --check` clean.
- **Unchanged:** `dataset.py`, `domain.py` and `outcomes.py` are
  **byte-identical** to D144; `services/engine/app/market_data`,
  `app/trading_modes`, `app/backtest`, `tests/backtest`, `research/` and
  `apps/web/` are unchanged; Phase 7 tree hash remains
  `b08270aa6203264b0e1769783652437ab3fc01e4`.
- **Network:** Binance = 0, Alpha Vantage = 0, Gemini = 0, Vercel = 0. No
  smoke was run: live verification belongs after external review.
- **Protected research:** `R2C = LOCKED / DO NOT RUN`;
  `Phase 12B = LOCKED / DO NOT RUN`;
  `2025 MODEL PERFORMANCE = UNCONSUMED`;
  `2026 EXTERNAL HOLDOUT = UNTOUCHED`. No research artifact was read and
  no research path is an acquisition source — A10 acquires fresh Binance
  Spot public history only.
- **Status after D145:** `A10A = DONE / ACCEPTED`;
  `A10B1 = DONE / ACCEPTED`; `A10B2A = DONE / ACCEPTED`;
  `A10B2B = ACTIVE / IMPLEMENTATION`;
  `A10B2B1 = IMPLEMENTED / EXTERNAL_REVIEW_PENDING`;
  `A10B2B2 = LOCKED / PENDING A10B2B1 ACCEPTANCE`;
  `A10 = ACTIVE / NOT COMPLETE`. No historical dataset downloaded, no
  production hash, no replay, no win rate, no Signal Coverage, no
  profitability or forward-observed evidence, and no global "VSignal
  accuracy" number.
- **Prompt:** `prompts/OPTION_A_D145_A10B2B1_ACQUISITION_PERSISTENCE_PROMPT.md`

## D146 — A10B2B1 external-review hardening (completion trust boundary + pre-commit candle validation)

- **Decision:** close the two P1 findings from the external review of D145
  (**P0=0 / P1=2 / P2=0**) as a narrow hardening. **Hardening submission,
  NOT acceptance**: A10B2B1 is `EXTERNAL_REVIEW_HARDENED /
  REVIEW_PENDING`. The accepted acquisition and persistence architecture
  was not redesigned, and **no real dataset was downloaded, no production
  hash exists, and no replay or performance result was produced.** See
  `docs/A10B2B1_HISTORICAL_ACQUISITION_PERSISTENCE.md` §5b/§10 and
  `reviews/OPTION_A_A10B2B1_REVIEW_CHECKLIST.md`.
- **Starting state:** clean working tree, HEAD exactly
  `729e14ac4a1a33038805f80f44f411f7185916bf`; CI run `35732302597`
  verified `completed`/`success` on both `engine` and `web`.
- **P1-1 CLOSED — `COMPLETE` must prove completion.** A checkpoint saying
  `COMPLETE` was treated as completion if the final file merely existed,
  and the verifier checked only `status == COMPLETE` before scanning.
  Because the accepted dataset allows genuine leading, interior and
  trailing gaps, **a series abandoned halfway was indistinguishable from a
  market that simply had no candles** — so a truncated file could be
  sealed into a production manifest as a legitimate gap. Completion now
  has one shared definition, enforced by both acquisition and the
  verifier: `validate_complete_storage_state` requires `status ==
  COMPLETE`, `next_request_start_ms` **exactly** equal to the window end
  in milliseconds (never `>=`, never an earlier cursor), the final file
  present with no leftover partial, a file size equal to
  `committed_byte_offset`, and a coherent `last_open_time` (set when
  non-empty, `null` when empty); `reconcile_complete_state_with_scan`
  then requires, after pass 1 has actually read the stream,
  `summary.candle_count == committed_candle_count` and
  `last_open_time == canonical_timestamp(summary.last_open_time)`.
- **Neither layer excuses the other:** a plausible checkpoint over a
  truncated file and a valid file under an impossible checkpoint are both
  rejected, and all 28 series must satisfy every condition before pass 2
  may construct the hasher. Pass 2 retains its full semantic authority.
- **Acquisition reuse:** a `COMPLETE` series is validated before it is
  reused, so a valid one still makes zero provider calls while a broken
  one fails loudly — never refetched automatically, never silently
  repaired, never reinterpreted as a market gap. The narrow
  completion-crash recovery now requires the cursor to be **exactly** at
  the window end; a cursor past it is corruption rather than something to
  normalize down.
- **Fixture corrected, not preserved:** the D145 integration fixture wrote
  `COMPLETE` states whose cursor sat at the frozen window **start** — an
  impossible production completion. It now uses the exact frozen window
  end, with one observed candle and a genuine multi-million-bar trailing
  gap. That is exactly the distinction P1-1 makes enforceable: **a market
  gap is not the same as a traversal that never happened.** The verifier
  was not weakened to keep the old fixture passing.
- **P1-2 CLOSED — validation before durable commit.** `_page_candles`
  parsed and window-filtered but never applied the accepted per-candle
  validation, so a parseable but invalid candle (impossible OHLC, negative
  volume) could be persisted and advance the checkpoint. The accepted,
  unmodified `app.market_data.validation.validate_candle` now runs on
  every retained candle before `append_page`. A validation failure is not
  transient: it is not retried, nothing invalid reaches disk, and
  `committed_byte_offset`, `committed_candle_count` and
  `next_request_start_ms` all stay put.
- **Gap semantics untouched:** deliberately the per-candle validator, not
  the whole-page `validate_sequence`, which treats a missing interval as
  an error. The split stands — `validate_candle` for individual integrity
  before commit, acquisition for bounded ordering and duplicate
  protection, the A10B2A scanner for grid/gaps/segments, and pass 2 for
  final re-validation and topology reconciliation. A regression proves a
  discontinuous series is still accepted and recorded as gaps.
- **State validation:** `last_open_time` now parses through the canonical
  A10 timestamp parser, so a malformed or non-canonical value raises
  `PersistedDatasetError` rather than a raw `ValueError`, with no silent
  timezone normalization. `SeriesState` was not redesigned, and
  `errors.py` was not touched — the existing errors were precise enough.
- **Regressions:** 22 new tests — the COMPLETE invariants (valid reuse
  with zero calls; cursor before and after the end; missing final;
  leftover partial; final file shorter and longer than the committed
  offset; loud failure without refetch; exact-equality crash recovery),
  the verifier reconciliation (count drift, last-open drift, malformed
  last-open, premature cursor, fixture cursor assertions, and the
  legitimate one-candle-plus-huge-gap case), and the pre-commit validation
  set (invalid OHLC, negative volume, no retry, no checkpoint movement,
  valid pages still commit, gapped series still accepted).
- **Tests proven to bite:** four deliberate breakages, all reverted —
  removing the exact end-cursor check (3 failures), the COMPLETE
  final-size reconciliation (2), the pass-1 count reconciliation (1), and
  the pre-commit `validate_candle` (3).
- **Verification:** `ruff check .` clean;
  `pytest -q tests/historical_evaluation` **414 passed**;
  `pytest -q tests/test_historical_guard_scope.py` **14 passed**;
  `pytest -q` (full engine) **2823 passed / 151 skipped / 0 failed**;
  `git diff --check` clean.
- **Unchanged:** `dataset.py`, `domain.py` and `outcomes.py` are
  **byte-identical** to D145; `app/market_data`, `app/trading_modes`,
  `app/backtest`, `tests/backtest`, `research/` and `apps/web/` unchanged;
  Phase 7 tree hash remains
  `b08270aa6203264b0e1769783652437ab3fc01e4`. `historical-dataset-v0.1`,
  the frozen window, the 28-series universe, the provider identity, the
  canonical hash bytes, gap and segment semantics, the manifest seal and
  A10B1 outcome semantics are all untouched.
- **Network:** Binance = 0, Alpha Vantage = 0, Gemini = 0, Vercel = 0. No
  smoke, no production page, no real dataset directory, no real hash.
- **Protected research:** `R2C = LOCKED / DO NOT RUN`;
  `Phase 12B = LOCKED / DO NOT RUN`;
  `2025 MODEL PERFORMANCE = UNCONSUMED`;
  `2026 EXTERNAL HOLDOUT = UNTOUCHED`.
- **Status after D146:** `A10B2B1 = EXTERNAL_REVIEW_HARDENED /
  REVIEW_PENDING`; `A10B2B2 = LOCKED / PENDING A10B2B1 ACCEPTANCE`;
  `A10A`, `A10B1`, `A10B2A` remain `DONE / ACCEPTED`;
  `A10B2B = ACTIVE / IMPLEMENTATION`; `A10 = ACTIVE / NOT COMPLETE`.
- **Prompt:** `prompts/OPTION_A_D146_A10B2B1_EXTERNAL_REVIEW_HARDENING_PROMPT.md`

## D147 — A10B2B1 final acceptance closeout (historical acquisition + persistence)

- **Decision:** **accept A10B2B1 — `DONE / ACCEPTED`.** The **D145**
  implementation and **D146** external-review hardening are accepted as
  one reviewed lineage. **Final external review: PASS, P0 = 0 / P1 = 0 /
  P2 = 0.** **Acceptance closeout only — zero runtime change**: D147
  touches documentation, status surfaces, the review checklist and the
  verbatim prompt, and nothing else. See
  `docs/A10B2B1_HISTORICAL_ACQUISITION_PERSISTENCE.md` and
  `reviews/OPTION_A_A10B2B1_REVIEW_CHECKLIST.md`.
- **Starting state / acceptance gate:** clean working tree, HEAD exactly
  `36189f5192d1af755dad19173774e71910c9d433`; CI run `35734836978`
  verified `completed`/`success` on both `engine` and `web` for exactly
  that SHA, overall success.
- **Lineage, preserved not erased:** D145 built the offline acquisition
  and persistence foundation; its external review returned
  **P0=0/P1=2/P2=0**. **P1-1** — a `COMPLETE` checkpoint was not bound to
  actual end-of-window traversal or to the durable stream's metadata, so
  because historical gaps are legitimate, a prematurely completed series
  could pass as a valid trailing market gap. **P1-2** — retained provider
  candles were parsed and filtered but the accepted per-candle validator
  never ran before a durable page commit. **D146** closed both, and its
  independent source review returned **P0=0/P1=0/P2=0**. Both findings and
  their closures remain recorded.
- **Evidence, stated precisely:** every test across D145 and D146 ran
  **offline** against a deterministic fake provider with an injected clock
  and sleeper. **No live Binance dataset verification occurred and none is
  claimed.** Eight deliberate breakages (four per slice) were introduced
  and reverted to prove the highest-risk regressions genuinely bite.
- **Accepted completion trust boundary:** a `COMPLETE` production series
  requires `status == COMPLETE`, `next_request_start_ms` **exactly** equal
  to the window end, `candles.ndjson` present, no
  `candles.ndjson.partial`, a file size equal to `committed_byte_offset`,
  a canonical `last_open_time` when non-empty and `null` when empty; and
  after pass 1, `scan.summary.candle_count == committed_candle_count` with
  the checkpoint's `last_open_time` equal to the stream-derived value. All
  28 series must satisfy this before pass 2 constructs the hasher. It is
  **operational completion evidence** and does not replace A10B2A pass-1 /
  pass-2 dataset validation.
- **Accepted crash/resume rules:** the checkpoint never leads durable
  candle bytes; bytes after `committed_byte_offset` are an uncommitted
  crash tail and are truncated before resume; bytes missing below it are
  corruption; a completed series is reused only after completion-state
  validation; a broken `COMPLETE` series is never silently refetched or
  repaired; the narrow completion-crash recovery requires `IN_PROGRESS`,
  an exact end cursor, the final file present, no partial file, and a size
  equal to the committed offset; a cursor past the window end is
  corruption, not something to normalize.
- **Accepted pre-commit validation:** every retained candle passes the
  accepted, unmodified `app.market_data.validation.validate_candle` before
  any durable append or checkpoint advance. A validation failure is not a
  transient provider fault, is not retried, and moves none of
  `committed_byte_offset`, `committed_candle_count` or
  `next_request_start_ms`. `validate_sequence` is deliberately **not** used
  at page commit — gap and segment semantics remain exclusively owned by
  the accepted A10B2A scanner and topology logic.
- **Accepted acquisition contract:** `historical-dataset-v0.1` over
  `2022-01-01T00:00:00Z`..`2025-01-01T00:00:00Z` across the 28 canonical
  series from `BINANCE_SPOT_PUBLIC_KLINES` with candle identity
  `BINANCE`/`CRYPTO`; canonical series order; deterministic bounded
  half-open requests of at most `MAX_PAGE_SIZE` expected intervals; a
  non-empty response advancing from the last provider open plus one
  interval and an empty one to `request_end`; no candle fabrication and no
  gap repair; bounded transient retry only; sequential; restartable at
  durable page commits; bounded memory.
- **Accepted persistence contract:** `snapshot.json`,
  `series/<symbol>/<timeframe>/{candles.ndjson.partial, candles.ndjson,
  state.json}` and `manifest.json`, with NDJSON preserving every field
  needed to reconstruct the accepted candle. **Persistence bytes are
  operational storage only and are not dataset identity.** The
  authoritative production identity remains the A10B2A canonical SHA-256,
  produced only by persisted candle streams → pass-1 scan → sealed pass-2
  hasher → `finalize()` → `finalize_manifest()`.
- **Accepted sidecar rule:** `manifest.json` stays audit/readability
  metadata. It neither contains nor reconstructs the private pass-two
  seal, and can never create trusted `HistoricalDatasetManifest` evidence;
  future verification re-reads the candle files through both passes, and
  an existing sidecar must agree with freshly verified evidence or fail.
- **Zero runtime change, proven:** `git diff 36189f5` over
  `services/engine/app`, `services/engine/tests`,
  `services/engine/research` and `apps/web` is **empty**;
  `git diff --check` clean. The accepted D145/D146 runtime stands exactly
  as reviewed, so the local suite was not re-run — D146's exact-SHA CI is
  the acceptance gate.
- **Network:** Binance = 0, Alpha Vantage = 0, Gemini = 0, Vercel = 0.
- **Claim boundaries:** acceptance covers the acquisition/persistence
  infrastructure **only**. **No real production historical dataset has
  been downloaded, no real production dataset hash exists, replay has not
  run, no historical performance result, win rate, Signal Coverage,
  profitability claim, forward-observed evidence or global "VSignal
  accuracy" number exists.** Synthetic unit-test hashes are test
  artifacts, never production evidence.
- **Protected research:** `R2C = LOCKED / DO NOT RUN`;
  `Phase 12B = LOCKED / DO NOT RUN`;
  `2025 MODEL PERFORMANCE = UNCONSUMED`;
  `2026 EXTERNAL HOLDOUT = UNTOUCHED`. A10B2B2 may acquire fresh Binance
  Spot public history only; this acceptance authorizes consuming no
  protected artifact.
- **Status after D147:** `A10B2B1 = DONE / ACCEPTED`;
  **`A10B2B2 = UNLOCKED / NEXT`, not started** — controlled real dataset
  materialization using the accepted infrastructure; `A10B2B = ACTIVE /
  IMPLEMENTATION`; `A10A`, `A10B1`, `A10B2A` remain `DONE / ACCEPTED`;
  `A10 = ACTIVE / NOT COMPLETE`.
- **Prompt:** `prompts/OPTION_A_D147_A10B2B1_ACCEPTANCE_CLOSEOUT_PROMPT.md`

## D148 — A10B2B1 acceptance documentation consistency fix

- **Decision:** close the single documentation-consistency P2 raised
  against D147 (**P0=0 / P1=0 / P2=1**). **Documentation only — zero
  runtime, test, provider, dataset, replay, performance or research
  change.**
- **Starting state:** clean working tree, HEAD exactly
  `ca93ca10c339885cc607ef2b0fe23575a4702be7`; CI run `35736493136`
  verified `completed`/`success` on both `engine` and `web`.
- **The contradiction:** D147's header replacement in
  `reviews/OPTION_A_A10B2B1_REVIEW_CHECKLIST.md` silently failed to
  match, so the file kept its D146 opening — "Neither D145 nor D146 is
  acceptance", `EXTERNAL_REVIEW_HARDENED / REVIEW_PENDING`, "the final
  acceptance gate at the end is deliberately left unchecked", and
  "A10B2B2 stays LOCKED" — while the same file's later sections correctly
  recorded the completed acceptance gate, PASS with P0=0/P1=0/P2=0,
  `A10B2B1 = DONE / ACCEPTED` and `A10B2B2 = UNLOCKED / NEXT`. A reader
  hitting the top would have taken a superseded state as the current one.
- **The fix:** the checklist header now states the current state first —
  `DONE / ACCEPTED`, PASS, P0=0/P1=0/P2=0, A10B2B2 `UNLOCKED / NEXT`, not
  started — and then records, in the past tense, that D145 and D146 were
  implementation and hardening submissions rather than acceptance, that
  the slice was `EXTERNAL_REVIEW_HARDENED / REVIEW_PENDING` with its gate
  unchecked until D147 completed it, and that those earlier states remain
  below as history. **No historical review state was erased**: the D145
  P1-1/P1-2 findings, their D146 closures, and every confirmation item
  stay exactly as recorded.
- **Swept the other D147-touched surfaces:** `CURRENT_PHASE.md`,
  `README.md` and `docs/ROADMAP.md` already carried the correct current
  state. `docs/DECISIONS.md`'s matches are all historical decision
  entries describing their own moment, which is correct and was left
  alone. One borderline line in
  `docs/A10B2B1_HISTORICAL_ACQUISITION_PERSISTENCE.md` §1 still read
  "A10B2B2 — the controlled real materialization run, **LOCKED** until
  A10B2B1 is externally accepted" as though currently locked; it now says
  that acceptance landed in D147 and A10B2B2 is `UNLOCKED / NEXT`. The
  section's rationale for splitting the work is unchanged.
- **Zero runtime diff, proven:** `git diff ca93ca1` over
  `services/engine/app`, `services/engine/tests`,
  `services/engine/research` and `apps/web` is **empty**;
  `git diff --check` clean. No test rerun was needed.
- **Network:** Binance = 0, Alpha Vantage = 0, Gemini = 0, Vercel = 0.
- **Status after D148:** unchanged from D147 —
  `A10B2B1 = DONE / ACCEPTED` with final review PASS,
  **P0 = 0 / P1 = 0 / P2 = 0**; `A10B2B2 = UNLOCKED / NEXT`, not started;
  `A10B2B = ACTIVE / IMPLEMENTATION`; `A10 = ACTIVE / NOT COMPLETE`. No
  real dataset, production hash or performance result exists, and
  protected research is untouched.
- **Prompt:** `prompts/OPTION_A_D148_A10B2B1_ACCEPTANCE_DOC_FIX_PROMPT.md`

## D149 — A10B2B2A controlled real-data preflight (operator runner + one live Binance request)

- **Decision:** begin **A10B2B2** with its first slice — a thin operator
  runner over the accepted A10B2B1 functions plus **exactly one**
  controlled live Binance historical-klines request. **Implementation
  submission, NOT acceptance**: A10B2B2A is `LIVE PREFLIGHT COMPLETE /
  EXTERNAL_REVIEW_PENDING`. **The full dataset was NOT materialized.**
  See `docs/A10B2B2_REAL_DATASET_MATERIALIZATION.md` and
  `reviews/OPTION_A_A10B2B2A_PREFLIGHT_REVIEW_CHECKLIST.md`.
- **Starting state:** clean working tree, HEAD exactly
  `e89f4703ee4dbeba7878eb7d8162f9759d69c92f`; CI run `35738812438`
  verified `completed`/`success` on both `engine` and `web`.
- **Why the split:** the accepted dataset is ~1.6 M `M1` candles per
  symbol across 28 series and three years — a long, one-way,
  externally-rate-limited download. **A10B2B2A** proves the operator path
  and this machine's actual Binance connectivity first; **A10B2B2B** (the
  real materialization run) stays **LOCKED** until A10B2B2A is externally
  accepted.
- **Added:** `services/engine/scripts/materialize_a10_historical_dataset.py`
  and `services/engine/tests/historical_evaluation/test_operator_runner.py`
  — the only executable additions. No new dependency, no CLI framework,
  no second resume implementation.
- **Operator commands:** `preflight` (one live request, persists
  nothing), `materialize --root`, `verify --root`, `status --root`. A
  command is required: there is no implicit action, least of all a
  download.
- **Root safety (load-bearing):** `--root` is required on every root
  command with **no default**. `resolve_root` resolves the path and
  refuses the repository root and anything beneath it — which covers
  `services/engine`, `apps/`, `services/` and `research/` by construction
  rather than by a list that could go stale. A pre-existing root is
  adopted only when empty or already holding `snapshot.json`; an
  unrelated non-empty directory is refused rather than adopted. There is
  no `--force`, no destructive reset, and no deletion path — recovery
  runs through the accepted checkpoints alone. Recommended operator
  location for the later run is `../VSignal-data/a10/historical-dataset-v0.1`,
  **deliberately not created in D149**.
- **Orchestration:** `materialize` calls the accepted
  `acquire_production_dataset` and then the accepted
  `verify_persisted_dataset`, in that order, and computes nothing of its
  own — materialization means acquisition plus dataset verification, not
  replay, metrics or win rate. `verify` calls only the accepted two-pass
  verifier and never constructs a provider. `KeyboardInterrupt` is
  deliberately **not** caught, so an interrupted run exits interrupted
  rather than as success, leaving the durable checkpoint to resume from.
  The accepted `acquire_production_dataset` signature was not reopened for
  progress callbacks.
- **Status is not verification:** `status` reads `snapshot.json`, the 28
  `state.json` checkpoints and file sizes to answer *how far did the
  download get* — per series `NOT_STARTED`/`IN_PROGRESS`/`COMPLETE` with
  counts, offsets, cursor and last open time. It prints **`OPERATIONAL
  STATUS — NOT DATASET VERIFICATION`** and cannot infer validity, the
  dataset hash, gap correctness or performance; a test asserts it never
  calls the verifier and never constructs a provider.
- **Live preflight — PASS.** One request through
  `settings.binance_base_url` (`https://api.binance.com`), no API key, no
  account/futures/order/WebSocket endpoint. *(Wording corrected in D150:
  the accepted `settings.binance_base_url` surface is a Pydantic
`BaseSettings` field, so configuration *is* loaded from the environment and
`.env` as normal — the narrower true claim is that the operator never
manually opens or dumps `.env`, never prints environment variables,
database URLs, API keys, cookies or auth headers, and displays only the
public Binance base URL.)* `BTCUSDT`/`M1` over
  `[2022-01-01T00:00:00Z, 2022-01-01T00:05:00Z)` — far below the 1000-row
  page cap, so the accepted provider made exactly one HTTP page request.
  **5 rows**, first open `2022-01-01T00:00:00Z`, last open
  `2022-01-01T00:04:00Z`; all 5 accepted by `parse_kline_row` and by
  `validate_candle`, and additionally checked for `BINANCE`/`CRYPTO`,
  `BTCUSDT`/`M1`, closed-ness, containment in the requested half-open
  range, and ascending unique open times. **Nothing was persisted** — no
  `snapshot.json`, `state.json`, `candles.ndjson` or `manifest.json` was
  created anywhere, verified by a repository-wide search afterwards.
- **Offline tests:** 23 new, zero network — root safety (repository
  rejection, the recommended external path, unrelated non-empty
  directory, absence of any force/reset/delete path), orchestration order,
  `verify` without a provider, `status` never verifying and never
  implying evidence, the three series states, preflight using the
  configured base URL with no second hardcoded production URL, empty
  response, invalid OHLC, out-of-range rows, non-ascending opens, exactly
  one bounded request, preflight creating no files, and an interrupted
  materialization not claiming success.
- **Tests proven to bite:** four deliberate breakages, all reverted —
  removing repository-root safety (1 failure), making `status` verify (2),
  skipping preflight candle validation (1), and allowing `materialize`
  without an explicit root (3).
- **Verification:** `ruff check .` clean;
  `pytest -q tests/historical_evaluation` **437 passed**;
  `pytest -q tests/test_historical_guard_scope.py` **14 passed**;
  `pytest -q` (full engine) **2846 passed / 151 skipped / 0 failed**;
  `git diff --check` clean.
- **Unchanged:** `services/engine/app/historical_evaluation/`,
  `app/market_data/`, `app/trading_modes/`, `app/backtest/`,
  `tests/backtest/`, `research/` and `apps/web/` are **byte-identical** to
  D148. No correctness blocker was found in the accepted A10B2B1
  foundation, so none was quietly fixed here.
- **Network:** Binance historical klines = **1** (the preflight); Alpha
  Vantage = 0, Gemini = 0, Vercel = 0. No second request was made "for
  confidence", no alternate hostname, proxy or mirror was used.
- **Protected research:** `R2C = LOCKED / DO NOT RUN`;
  `Phase 12B = LOCKED / DO NOT RUN`;
  `2025 MODEL PERFORMANCE = UNCONSUMED`;
  `2026 EXTERNAL HOLDOUT = UNTOUCHED`.
- **Status after D149:** `A10B2B2 = ACTIVE / IMPLEMENTATION`;
  `A10B2B2A = LIVE PREFLIGHT COMPLETE / EXTERNAL_REVIEW_PENDING`;
  `A10B2B2B = LOCKED / PENDING A10B2B2A REVIEW`; `A10A`, `A10B1`,
  `A10B2A`, `A10B2B1` remain `DONE / ACCEPTED`; `A10 = ACTIVE / NOT
  COMPLETE`. **No real production dataset exists, no production dataset
  hash exists, none of the 28 production series has been materialized,
  replay has not run, and no historical metrics exist.**
- **Prompt:** `prompts/OPTION_A_D149_A10B2B2A_PREFLIGHT_PROMPT.md`

## D150 — A10B2B2A final acceptance closeout (operator runner + live preflight)

- **Decision:** **accept A10B2B2A — `DONE / ACCEPTED`.** The D149 operator
  runner and its controlled live Binance historical-data preflight are
  accepted on an independent external review returning **PASS, P0 = 0 /
  P1 = 0 / P2 = 0**; no additional runtime hardening is required.
  **Acceptance closeout only — zero executable change**: D150 touches
  documentation, status surfaces, the review checklist and the verbatim
  prompt. See `docs/A10B2B2_REAL_DATASET_MATERIALIZATION.md` and
  `reviews/OPTION_A_A10B2B2A_PREFLIGHT_REVIEW_CHECKLIST.md`.
- **Starting state / acceptance gate:** clean working tree, HEAD exactly
  `674d2230c8a7ebc97e94794a2d3054cbdc979ef3`; CI run `35744715400`
  verified `completed`/`success` on both `engine` and `web` for exactly
  that SHA, overall success.
- **Accepted operator surface:** `preflight`, `materialize --root`,
  `verify --root`, `status --root`. No implicit command, no default
  dataset root, no `--force`, no destructive reset.
- **Accepted root safety:** the root is explicitly supplied and must
  resolve outside the repository — the repository root and every
  descendant are rejected, an external path is accepted, an unrelated
  non-empty external directory with no `snapshot.json` is rejected, and
  an empty external directory or an existing resumable A10 snapshot root
  is allowed. Recommended real-run root
  `../VSignal-data/a10/historical-dataset-v0.1`. **No production dataset
  root exists yet.**
- **Accepted orchestration:** `materialize` does exactly the accepted
  `acquire_production_dataset(...)` then the accepted
  `verify_persisted_dataset(...)`. It owns no dataset, pagination,
  checkpoint, gap or hash semantics, and no replay, TP/SL outcome, win
  rate, Signal Coverage, performance or accuracy computation — the
  accepted A10B2B1 layer remains authoritative.
- **Accepted verify/status distinction:** `verify` performs the accepted
  two-pass persisted verification, makes no Binance fetch, and can produce
  trusted `HistoricalDatasetManifest` evidence only through the accepted
  sealed path. `status` reads operational checkpoint and file metadata
  only, labels itself **OPERATIONAL STATUS — NOT DATASET VERIFICATION**,
  may show progress counts and bytes, and never establishes validity,
  hash, gap correctness or performance.
- **Accepted interruption/resume:** `KeyboardInterrupt` is not converted
  into success; an interrupted real materialization leaves the accepted
  A10B2B1 durable checkpoint as the recovery boundary, and re-running the
  same command against the same external root uses the accepted resume
  behaviour. The operator owns no second resume implementation.
- **Live preflight evidence (D149), recorded as observed:** Binance Spot
  public historical klines via `settings.binance_base_url`
  (`https://api.binance.com`), no API key. `BTCUSDT`/`M1` over
  `[2022-01-01T00:00:00Z, 2022-01-01T00:05:00Z)`. **HTTP requests = 1**;
  **rows = 5**; first open `2022-01-01T00:00:00Z`, last open
  `2022-01-01T00:04:00Z`; `parse_kline_row` PASS for all 5;
  `validate_candle` PASS for all 5; provider/market `BINANCE`/`CRYPTO`;
  symbol/timeframe `BTCUSDT`/`M1`; all rows closed, all inside the
  requested range, ascending and unique; **dataset persistence created =
  NO**. Result: **PASS**.
- **Evidence limit, stated explicitly:** the preflight proves only that
  this operator's local environment could reach the accepted endpoint at
  that moment and that the tiny returned sample satisfied the accepted
  parser/validator boundary. It does **not** prove the full 2022-2024
  dataset exists locally, that all 28 series will download successfully,
  uninterrupted Binance availability, dataset completeness, a production
  dataset hash, replay correctness or historical performance. **A
  one-request preflight is not a provider SLA**, and the five rows are
  disposable connectivity evidence, not the production dataset.
- **Wording corrected:** D149 recorded that "no `.env` or environment
  variable is read or printed", which overclaimed —
  `settings.binance_base_url` is a Pydantic `BaseSettings` field, so
  configuration **is** loaded from the environment and `.env` in the
  normal way. The narrower true claim now stands in both the decision
  record and the checklist: the operator never manually opens or dumps
  `.env`, never prints environment variables, database URLs, API keys,
  cookies or auth headers, Binance public klines need no API key, and the
  only configuration value intentionally displayed is the public Binance
  base URL.
- **Zero executable change, proven:** `git diff 674d223` over
  `services/engine/app`, `services/engine/scripts`,
  `services/engine/tests`, `services/engine/research` and `apps/web` is
  **empty**; `git diff --check` clean. No test rerun was needed — D149's
  exact-SHA CI is the acceptance gate.
- **Frozen contracts unchanged:** `historical-dataset-v0.1`, the
  `[2022-01-01T00:00:00Z, 2025-01-01T00:00:00Z)` window, the 28 canonical
  series, `BINANCE_SPOT_PUBLIC_KLINES`, `BINANCE`/`CRYPTO`, the A10B2A
  dataset core, the A10B2B1 acquisition/persistence layer, `market_data`,
  `trading_modes`, Phase 7, research and web.
- **Network:** Binance = 0, Alpha Vantage = 0, Gemini = 0, Vercel = 0 in
  D150 itself.
- **Claim boundaries:** **no full production historical dataset exists,
  no production dataset hash exists, none of the 28 production series has
  been materialized, historical replay has not run, and no win rate,
  Signal Coverage, historical performance, profitability evidence or
  global "VSignal accuracy" number exists.**
- **Protected research:** `R2C = LOCKED / DO NOT RUN`;
  `Phase 12B = LOCKED / DO NOT RUN`;
  `2025 MODEL PERFORMANCE = UNCONSUMED`;
  `2026 EXTERNAL HOLDOUT = UNTOUCHED`. A10B2B2B may use only fresh
  Binance Spot public historical data.
- **Status after D150:** `A10B2B1 = DONE / ACCEPTED`;
  `A10B2B2 = ACTIVE / IMPLEMENTATION`; **`A10B2B2A = DONE / ACCEPTED`**;
  **`A10B2B2B = UNLOCKED / NEXT`, not started** — the controlled full
  production dataset materialization, which will use the accepted
  operator and an explicit external root, acquire all 28 series with
  checkpointed resume, run the accepted two-pass verification, and
  produce the first real production dataset hash if and only if
  verification passes. Replay and performance remain later slices.
  `A10 = ACTIVE / NOT COMPLETE`.
- **Prompt:** `prompts/OPTION_A_D150_A10B2B2A_ACCEPTANCE_CLOSEOUT_PROMPT.md`

## D151 — A10B2B2B controlled full production dataset materialization

- **Decision:** materialize the real `historical-dataset-v0.1` production
  dataset using the accepted operator and the accepted A10B2B1 layer, and
  verify it twice. **Evidence submission, NOT acceptance**: A10B2B2B is
  `REAL DATASET MATERIALIZED / EXTERNAL_REVIEW_PENDING`. **Zero
  executable change** — the Git commit carries documentation, review,
  status and the prompt record only. See
  `docs/A10B2B2_REAL_DATASET_MATERIALIZATION.md` §8 and
  `reviews/OPTION_A_A10B2B2B_MATERIALIZATION_REVIEW_CHECKLIST.md`.
- **Starting state:** clean working tree, HEAD exactly
  `ac07f48e6c90d59b6d4341ffe020bd05754a091d`; CI run `35747709136`
  verified `completed`/`success` on both `engine` and `web`; repository
  status confirmed `A10B2B1 = DONE / ACCEPTED`,
  `A10B2B2A = DONE / ACCEPTED`, `A10B2B2B = UNLOCKED / NEXT`,
  `A10 = ACTIVE / NOT COMPLETE`.
- **A first D151 execution halted at the pre-run disk gate** with 2.74 GiB
  available against the accepted 15.00 GiB threshold. It started nothing —
  no dataset root, no Binance request, no file change, no commit. The
  user freed space; this resumed execution re-checked the **same
  unchanged threshold**, observed **15.59 GiB**, and proceeded. Both
  prompts are recorded together with that history.
- **Root safety:** one production root,
  `../VSignal-data/a10/historical-dataset-v0.1` relative to the
  repository root, resolved outside the repository, not a symlink back
  into it, absent beforehand. No alternate, retry, backup or parallel
  root was created. An earlier path reading relative to
  `services/engine/` would have resolved *inside* the repository — the
  accepted `resolve_root` guard would have refused it, and the corrected
  reading was used.
- **Acquisition:** one `materialize` invocation under foreground
  `caffeinate`, a single process with no parallelism,
  `2026-09-22T16:04:50Z` → `2026-09-22T17:00:49Z` (~56 minutes), exit 0.
  **No interruption and no resume occurred**, so no resume history is
  claimed. Provider: Binance Spot public historical klines through
  `settings.binance_base_url` (`https://api.binance.com`), no API key, no
  mirror, no alternate hostname, no futures, no private endpoint, no
  WebSocket. Alpha Vantage = 0, Gemini = 0, Vercel = 0.
- **Success required both accepted steps** inside that invocation:
  `acquire_production_dataset` returned, then `verify_persisted_dataset`
  returned an accepted `HistoricalDatasetManifest`. Neither the 28
  COMPLETE checkpoints nor `manifest.json` was treated as sufficient
  alone.
- **Final operational status:** 28/28 COMPLETE, 0 in progress, 0 not
  started; **8,342,336 candles**; 3,235,539,223 committed bytes; 3.1 GiB
  on disk; 13.63 GiB free afterwards. Root inspected read-only: 28 series
  directories, 28 `candles.ndjson`, 28 `state.json`, `snapshot.json`,
  `manifest.json`, and **0 `*.partial` files**. Nothing was repaired or
  hand-edited.
- **Two matching verifications:** the verification inside `materialize`
  and a second, provider-free `verify`
  (`2026-09-22T17:01:14Z` → `17:17:06Z`, ~16 minutes, **zero additional
  Binance requests**) produced identical `dataset_version`,
  `provider_identity`, window, series count (28), candle count
  (8,342,336) and hash.
- **REAL PRODUCTION DATASET HASH =
  `ff6c2b59af56f795953eeaf245a0f93dcdf8a6734e8fc9354163a2cb11706df7`** —
  **dataset identity under the accepted protocol only.** It is not
  accuracy, win rate, Signal Coverage, profitability or historical
  performance.
- **Sidecar:** `manifest.json` records the same hash, carries **no
  pass-two seal**, and was read as audit metadata only — the second
  `verify` is the authority, and the sidecar agreed with it.
- **Gap evidence:** 20 gap records and 48 contiguous segments across the
  28 series. They are **one genuine exchange-wide outage on 2023-03-24,
  roughly 12:40-14:00 UTC**, consistent across all four symbols with
  magnitudes scaling exactly by interval — 80 missing `M1` bars, 16 `M5`,
  5 `M15`, 2 `M30`, 1 `H1`, and none on `H4`/`D1` because the outage was
  shorter than one bar there. That internal consistency is what makes it
  market evidence rather than an acquisition defect. Nothing was filled,
  interpolated or repaired, and gaps are not a performance signal.
- **Repository cleanliness:** no dataset file or raw candle entered Git.
  The repository was searched for `candles.ndjson`,
  `candles.ndjson.partial`, `snapshot.json` and production manifest
  copies and is clean; the working tree shows no dataset paths. The
  executable diff against D150 over `services/engine/app`,
  `services/engine/scripts`, `services/engine/tests`,
  `services/engine/research` and `apps/web` is **empty**.
- **Protected research:** `R2C = LOCKED / DO NOT RUN`;
  `Phase 12B = LOCKED / DO NOT RUN`;
  `2025 MODEL PERFORMANCE = UNCONSUMED`;
  `2026 EXTERNAL HOLDOUT = UNTOUCHED`. The dataset came from fresh
  Binance Spot public history alone; no protected artifact was read or
  used as a source.
- **No replay:** no `HistoricalDecisionSnapshot` replay, Stage A/B/C
  evaluation, `risk-v0.3` replay, TP-vs-SL evaluation, aggregation, win
  rate, Signal Coverage, profitability or performance report was created
  or run. Those remain later A10 slices, still locked behind their own
  review.
- **Status after D151:** `A10B2B1 = DONE / ACCEPTED`;
  `A10B2B2A = DONE / ACCEPTED`;
  **`A10B2B2B = REAL DATASET MATERIALIZED / EXTERNAL_REVIEW_PENDING`**;
  `A10B2B2 = ACTIVE / IMPLEMENTATION`; `A10 = ACTIVE / NOT COMPLETE`.
  The dataset exists and has a verified identity hash; **no historical
  performance, win rate, Signal Coverage, profitability or global
  "VSignal accuracy" number exists.**
- **Prompt:** `prompts/OPTION_A_D151_A10B2B2B_FULL_MATERIALIZATION_PROMPT.md`

## D152 — A10B2B2B external-review hardening (documentation status consistency)

- **Decision:** close the single P1 finding from the external review of
  D151 (**P0=0 / P1=1 / P2=0**). **Documentation only — zero executable,
  test, dataset, provider or research change.** No status was upgraded:
  A10B2B2B remains `REAL DATASET MATERIALIZED / EXTERNAL_REVIEW_PENDING`
  and historical replay remains locked. See
  `reviews/OPTION_A_A10B2B2B_MATERIALIZATION_REVIEW_CHECKLIST.md`.
- **Starting state:** clean working tree, HEAD exactly
  `a361df98e4cccd326e288735027d7de0ed5d9d01`; CI run `35760079934`
  verified `completed`/`success` on both `engine` and `web`.
- **P1-1 CLOSED — stale and self-contradictory current-state claims.**
  D151 recorded the materialization correctly but left pre-D151 status
  text standing alongside it, in three places the review named:
  - `CURRENT_PHASE.md` summarised **`A10B2 = UNLOCKED / NEXT and not
    started`**, and the A10 paragraph that correctly described the D151
    materialization ended with a pile-up that literally contradicted
    itself — "The production dataset now exists and carries a verified
    hash (D151)" immediately followed by "**No real historical dataset
    has been downloaded**".
  - `README.md` carried a stale **`A10B2B2 (controlled real dataset
    materialization) = UNLOCKED / NEXT, NOT STARTED`** line (with a
    mangled `; no` fragment) plus the same contradicting tail.
  - `docs/A10B2B2_REAL_DATASET_MATERIALIZATION.md` §1 still said
    A10B2B2B **"is now `UNLOCKED / NEXT` and has not started"**, directly
    against its own header and §8.
- **Also found and fixed** while auditing: the same stale D147-era block
  survived deeper in `CURRENT_PHASE.md`, and `docs/ROADMAP.md` ended its
  A10 narrative with the present-tense "no historical dataset has been
  downloaded". Both now state the post-D151 position.
- **Sibling records time-qualified, not rewritten:**
  `docs/A10B2B1_HISTORICAL_ACQUISITION_PERSISTENCE.md`,
  `reviews/OPTION_A_A10B2B1_REVIEW_CHECKLIST.md` and
  `reviews/OPTION_A_A10B2B2A_PREFLIGHT_REVIEW_CHECKLIST.md` each asserted
  the superseded state in the present tense; each gained a one-line "at
  this acceptance (D147 / D150) … D151 has since materialized the real
  dataset" qualifier. Their findings, closures and evidence are untouched.
- **Historical truth preserved.** The audit swept
  `"No real historical dataset"`, `"no historical dataset has been
  downloaded"`, `"UNLOCKED / NEXT"`, `"NOT STARTED"` and `"no production
  dataset hash"` across the repository and classified every hit. Archived
  prompts under `prompts/`, historical entries in `docs/DECISIONS.md`,
  per-slice acceptance records and explicitly time-qualified earlier-state
  evidence were **deliberately left intact** — including the
  `A10B2B2B = UNLOCKED / NEXT` line inside §8.1 of the materialization
  doc, which records the status **at the D151 start gate** and is correct
  as history. D149/D150 had no production dataset; D150 unlocked
  A10B2B2B; D151 materialized it — that lineage is intact.
- **Gap wording tightened.** The evidence now states that the **observed
  persisted-data gap** runs approximately **12:40-14:00 UTC on
  2023-03-24**, is consistent across all four symbols, and carries
  interval-scaled missing-bar counts per symbol (`M1` 80, `M5` 16, `M15`
  5, `M30` 2, `H1` 1, `H4` 0, `D1` 0). Binance publicly documented a Spot
  trading interruption that day **beginning 11:27 UTC with normal spot
  trading resuming 14:00 UTC**; the observed gap is described as
  **consistent with** that outage, with an explicit note that the
  missing-candle interval starts later than the documented start and
  therefore **does not establish the exact full maintenance duration**.
- **Zero executable diff, proven:** `git diff a361df9` over
  `services/engine/app`, `services/engine/scripts`,
  `services/engine/tests`, `services/engine/research` and `apps/web` is
  **empty**; `git diff --check` clean.
- **No provider calls, no dataset mutation:** Binance = 0, Alpha
  Vantage = 0, Gemini = 0, Vercel = 0. The external dataset root was not
  read, edited, re-acquired or re-verified. No replay, TP-vs-SL
  evaluation, Signal Coverage, win rate, profitability or performance
  work was performed, and protected research remains untouched —
  `R2C = LOCKED / DO NOT RUN`, `Phase 12B = LOCKED / DO NOT RUN`,
  `2025 MODEL PERFORMANCE = UNCONSUMED`,
  `2026 EXTERNAL HOLDOUT = UNTOUCHED`.
- **Status after D152:** `A10B2B1 = DONE / ACCEPTED`;
  `A10B2B2A = DONE / ACCEPTED`;
  **`A10B2B2B = REAL DATASET MATERIALIZED / EXTERNAL_REVIEW_PENDING`**
  with the D151 documentation finding recorded as closed;
  `A10B2B2 = ACTIVE / IMPLEMENTATION`; `A10 = ACTIVE / NOT COMPLETE`.
  The production dataset exists with verified hash
  `ff6c2b59af56f795953eeaf245a0f93dcdf8a6734e8fc9354163a2cb11706df7`;
  **no historical performance result exists and replay remains locked.**

### D153 — A10B2B2B final documentation-consistency hardening (residual current-state claims only)

- **Start gate:** clean tree, HEAD exactly
  `441fbacaf26a805ebdfebc3d8b53214951fd9249`, CI run `35767785410`
  `completed`/`success` on both `engine` and `web` for that exact SHA.
- **Why D153 exists.** D152's author report claimed P1-1 closed.
  Independent review of the actual D152 repository returned
  **P0 = 0 / P1 = 1 / P2 = 0** — P1-1 remained **OPEN**, because residual
  pre-D151 current-state claims survived D152's edits. The checklist entry
  that marked P1-1 closed in D152 has been corrected; **D152 did not
  independently close it.**
- **Residual finding A — `README.md`.** The current A10 summary still
  ended the D151 sentence with "no historical dataset has been downloaded,
  and no historical performance result has been generated", directly
  contradicting the `REAL DATASET MATERIALIZED / EXTERNAL_REVIEW_PENDING`
  clause preceding it. Replaced with the production dataset's existence
  (`historical-dataset-v0.1`, 28/28 series, 8,342,336 candles, the frozen
  window and the production hash), its pending external review, and the
  still-true limit that no replay and no historical performance result
  exist.
- **Residual finding B — `CURRENT_PHASE.md` / A10B2B1.** A deeper current
  A10 block still called A10B2B1 `EXTERNAL_REVIEW_HARDENED /
  REVIEW_PENDING`, not accepted. Corrected to
  **`A10B2B1 = DONE / ACCEPTED` (D147)**, with the earlier state kept as
  explicit D145 history and the D146 hardening and D147 acceptance gate
  (`35734836978`, SHA `36189f5192d1af755dad19173774e71910c9d433`)
  recorded.
- **Residual finding C — `CURRENT_PHASE.md` / dataset existence.** A later
  current-state paragraph still asserted "No historical dataset was
  downloaded", immediately after the paragraph recording the D151
  materialization. Replaced with the correct distinction: **the dataset
  exists** (28/28 series, 8,342,336 candles, 3.1 GiB, production hash,
  second provider-free verification); what does **not** exist is
  historical replay output — no `HistoricalDecisionSnapshot` replay, no
  Stage A/B/C evaluation, no TP-vs-SL result, no win rate, no Signal
  Coverage, no profitability, no historical performance and no global
  "VSignal accuracy" number.
- **Further current-state hits found by the D153 audit, not named in the
  finding list.** The D150 acceptance sentence "the preflight is not a
  provider SLA and no dataset exists" appeared verbatim in both
  `README.md` and `CURRENT_PHASE.md` and was time-qualified to "no dataset
  existed at that point"; `docs/A10B2A_HISTORICAL_DATASET_CORE.md` carried
  two present-tense claims (§13 "No real historical dataset exists after
  D140" and §17 "No historical dataset has been downloaded … A10B2B is
  `UNLOCKED / NEXT` and has not started"), both rewritten as D140-state
  history with the post-D151 correction stated;
  `docs/A10B2B1_HISTORICAL_ACQUISITION_PERSISTENCE.md` §1 and §11, and the
  A10B2B1 and A10B2B2A review checklists, were time-qualified the same
  way. Every edit preserves the original finding, evidence and verdict.
- **Historical truth preserved.** Archived prompts under `prompts/`,
  historical entries in `docs/DECISIONS.md`, and explicitly time-qualified
  earlier-state evidence (including §7 of the materialization doc and the
  `A10B2B2B = UNLOCKED / NEXT` line in its §8.1 D151 start-gate record)
  were left intact. The chronology D145 → D146 → D147 acceptance → D149 →
  D150 acceptance and unlock → D151 materialization → D152 first
  documentation pass → D153 residual hardening stands as written.
- **Gap wording unchanged.** The accepted evidence — observed
  persisted-data gap ~12:40-14:00 UTC on 2023-03-24, per-symbol counts
  `M1` 80, `M5` 16, `M15` 5, `M30` 2, `H1` 1, `H4` 0, `D1` 0, described as
  consistent with the Binance Spot interruption that day and explicitly
  not proof of the exact full outage duration — was neither broadened nor
  altered.
- **Zero executable diff, proven:** `git diff 441fbac` over
  `services/engine/app`, `services/engine/scripts`,
  `services/engine/tests`, `services/engine/research` and `apps/web` is
  **empty**; `git diff --check` clean.
- **No provider calls, no dataset access:** Binance = 0, Alpha
  Vantage = 0, Gemini = 0, Vercel = 0. The external production dataset
  root was not opened, read, mutated, re-acquired or re-verified, no hash
  was regenerated and no second dataset root was created. No replay,
  Stage A/B/C evaluation, TP-vs-SL outcome, Signal Coverage, win rate,
  profitability or performance aggregation was run or created.
  `R2C = LOCKED / DO NOT RUN`, `Phase 12B = LOCKED / DO NOT RUN`,
  `2025 MODEL PERFORMANCE = UNCONSUMED`,
  `2026 EXTERNAL HOLDOUT = UNTOUCHED`.
- **Status after D153 (unchanged by D153):** `A10B2B1 = DONE / ACCEPTED`
  (D147); `A10B2B2A = DONE / ACCEPTED` (D150);
  **`A10B2B2B = REAL DATASET MATERIALIZED / EXTERNAL_REVIEW_PENDING`** —
  **not** accepted; `A10B2B = ACTIVE / IMPLEMENTATION`;
  `A10 = ACTIVE / NOT COMPLETE`. The production dataset exists with hash
  `ff6c2b59af56f795953eeaf245a0f93dcdf8a6734e8fc9354163a2cb11706df7`;
  **no historical performance result exists and historical replay remains
  locked pending final external acceptance.**

### D154 — A10B2B2B final single-residual documentation fix

- **Start gate:** clean tree, HEAD exactly
  `a412a6f7cc6c763faaf2b97893ed89b2746ca0e6`, CI run `35812070188`
  `completed`/`success` on both `engine` and `web` for that exact SHA.
- **Independent review of D153:** **P0 = 0 / P1 = 1 / P2 = 0.** `README.md`
  carries **two** A10 current-state surfaces. D153 corrected the opening
  Source-of-Truth summary but left the later duplicated "Current phase" A10
  paragraph describing **A10B2B1 (D145)** as
  `EXTERNAL_REVIEW_HARDENED / REVIEW_PENDING` — stale as current state,
  because **D147 accepted A10B2B1**.
- **Correction.** That single clause now reads D145 built the
  acquisition/persistence foundation → **D146** hardened it (P0=0/P1=2/P2=0,
  both closed) → **D147 accepted it** (final external review PASS,
  P0=0/P1=0/P2=0, D146 CI `35734836978` on SHA
  `36189f5192d1af755dad19173774e71910c9d433`), stating
  **`A10B2B1 = DONE / ACCEPTED` (D147)** and retaining the earlier state
  only as the explicit qualifier "At D145, before D147 acceptance, it was
  `EXTERNAL_REVIEW_HARDENED / REVIEW_PENDING`."
- **Two one-clause consistency edits in the same file**, so both README
  current-state surfaces assert the identical facts: the duplicated
  paragraph's A10 header now reads `ACTIVE / NOT COMPLETE` (it previously
  said only `ACTIVE`), and the opening summary now names
  **A10B2B2A = `DONE / ACCEPTED` (D150)** explicitly rather than
  "accepted D150".
- **Read-back proof.** Both README A10 sections were re-read and mechanically
  checked: each asserts `A10B2B1 = DONE / ACCEPTED`,
  `A10B2B2A = DONE / ACCEPTED`,
  `REAL DATASET MATERIALIZED / EXTERNAL_REVIEW_PENDING`, the production
  dataset's existence (8,342,336 candles), that no replay has run, that no
  historical performance result exists, and `A10 = ACTIVE / NOT COMPLETE`.
  No surviving `A10B2B1 … is EXTERNAL_REVIEW_HARDENED / REVIEW_PENDING`
  current-state claim remains in either section.
- **Scope.** `README.md`,
  `reviews/OPTION_A_A10B2B2B_MATERIALIZATION_REVIEW_CHECKLIST.md` and this
  log only. No broad repository rewrite; archived prompts and historical
  decision entries untouched.
- **Zero executable diff, proven:** `git diff a412a6f` over
  `services/engine/app`, `services/engine/scripts`,
  `services/engine/tests`, `services/engine/research` and `apps/web` is
  **empty**; `git diff --check` clean.
- **No provider calls, no dataset access:** Binance = 0, Alpha Vantage = 0,
  Gemini = 0, Vercel = 0. The external production dataset root was not
  opened, read or mutated; no hash regenerated. No replay, Stage A/B/C
  evaluation, TP-vs-SL outcome, Signal Coverage, win rate, profitability or
  performance aggregation. `R2C = LOCKED / DO NOT RUN`,
  `Phase 12B = LOCKED / DO NOT RUN`,
  `2025 MODEL PERFORMANCE = UNCONSUMED`,
  `2026 EXTERNAL HOLDOUT = UNTOUCHED`.
- **Status after D154 (unchanged by D154):** `A10B2B1 = DONE / ACCEPTED`
  (D147); `A10B2B2A = DONE / ACCEPTED` (D150);
  **`A10B2B2B = REAL DATASET MATERIALIZED / EXTERNAL_REVIEW_PENDING`** —
  **not** accepted; `A10B2B = ACTIVE / IMPLEMENTATION`;
  `A10 = ACTIVE / NOT COMPLETE`. Historical replay remains locked pending
  final external acceptance.

### D155 — A10B2B2B final acceptance closeout

- **Start gate:** clean tree, HEAD exactly
  `c01e3c9f3e895519e3bf4d29df656f93c4948107`, CI run `35812884723`
  `completed`/`success` on both `engine` and `web` for that exact SHA.
- **Independent final external review: PASS — P0 = 0 / P1 = 0 / P2 = 0.**
  The D151 materialization evidence and the D152/D153/D154 documentation
  corrections were reviewed together; P1-1 (documentation consistency) is
  independently confirmed closed. No further hardening is required.
- **Accepted statuses.** **A10B2B1 = `DONE / ACCEPTED` (D147)**;
  **A10B2B2A = `DONE / ACCEPTED` (D150)**;
  **A10B2B2B = `DONE / ACCEPTED` (D155)**, which completes **A10B2B2**,
  **A10B2B** and **A10B2 = `DONE / ACCEPTED`**. **A10 remains
  `ACTIVE / NOT COMPLETE`.**
- **What is accepted.** The production dataset `historical-dataset-v0.1`:
  **28/28 canonical series**, **8,342,336 candles**, window
  `[2022-01-01T00:00:00Z, 2025-01-01T00:00:00Z)`, production hash
  `ff6c2b59af56f795953eeaf245a0f93dcdf8a6734e8fc9354163a2cb11706df7`,
  materialized in one uninterrupted D151 run and reproduced by a second
  provider-free verification.
- **What the hash is not.** The hash is **dataset identity under the
  accepted protocol only**. It is not accuracy, TP-vs-SL outcome, win
  rate, Signal Coverage, profitability, historical performance or a global
  "VSignal accuracy" number. **No replay has run and no historical
  performance result exists.**
- **Next slice unlocked, not started.** The next A10B implementation slice
  — **historical replay over the accepted dataset**, including the causal
  no-lookahead replay timeline and the opportunity population/identity
  frozen by A10A — is now **`UNLOCKED / NEXT`** and **has not started**.
  No slice number beyond `A10B2` is defined in this repository, so none is
  asserted. **D155 implemented and ran nothing**: no
  `HistoricalDecisionSnapshot` replay, no Stage A/B/C evaluation, no
  TP-vs-SL outcome evaluation, no Signal Coverage, no win rate, no
  profitability and no performance aggregation.
- **Scope.** `reviews/OPTION_A_A10B2B2B_MATERIALIZATION_REVIEW_CHECKLIST.md`,
  `CURRENT_PHASE.md`, `README.md`, `docs/ROADMAP.md`,
  `docs/A10B2B2_REAL_DATASET_MATERIALIZATION.md`, the D136 status
  annotation in `docs/A10_HISTORICAL_SIGNAL_EVALUATION_V2_DESIGN.md` (the
  accepted protocol semantics in that document are unchanged) and this
  log. Documentation only.
- **Zero executable diff, proven:** `git diff c01e3c9` over
  `services/engine/app`, `services/engine/scripts`,
  `services/engine/tests`, `services/engine/research` and `apps/web` is
  **empty**; `git diff --check` clean.
- **No provider calls, no dataset access:** Binance = 0, Alpha Vantage = 0,
  Gemini = 0, Vercel = 0. The external production dataset root was not
  opened, read, mutated or re-verified, and no hash was regenerated.
  Protected research untouched — `R2C = LOCKED / DO NOT RUN`,
  `Phase 12B = LOCKED / DO NOT RUN`,
  `2025 MODEL PERFORMANCE = UNCONSUMED`,
  `2026 EXTERNAL HOLDOUT = UNTOUCHED`.

### D156 — Cross-Asset Supervisor MVP: market universe foundation

- **Start gate:** clean tree, HEAD exactly
  `9a4c86d883e6613afbbda68ea0a5fc956690baaf`, CI run `35814110245`
  `completed`/`success` on both `engine` and `web` for that exact SHA.
- **Why now.** The supervisor asked for FOREX, Gold, Silver, Oil and stock
  indices. D156 is a **controlled priority insertion before historical
  replay**, not a cancellation of it: the next A10B slice stays
  `UNLOCKED / NEXT` and is recorded as `PAUSED`. Nothing here invalidates
  the accepted crypto dataset — `A10B2` remains `DONE / ACCEPTED` (D155),
  `historical-dataset-v0.1` and its hash are untouched, and **A10 remains
  `ACTIVE / NOT COMPLETE`**.
- **Canonical universe (12 instruments).** `FOREX`: `EURUSD`, `GBPUSD`,
  `USDJPY`, `AUDUSD`. `METAL`: `XAUUSD`, `XAGUSD`. `ENERGY`: `WTIUSD`,
  `BRENTUSD`. `INDEX`: `SPX`, `NDX`, `DJI`, `DAX40`. Identity is VSignal's
  and never a vendor's spelling: `validate_instrument("EUR/USD")` raises.
  The accepted crypto universe is untouched and disjoint; `app/market_data/`
  was not modified or broadened; the seven canonical timeframes are
  **reused** from the accepted v2/v3 contract, not redefined.
- **Architecture.** A sibling package `services/engine/app/cross_asset/`
  (`domain`, `providers`, `twelve_data`, `settings`, `catalog`, `errors`)
  with an immutable registry, a `CrossAssetProvider` protocol and a
  `CrossAssetCandle` DTO carrying `Decimal` prices, an aware-UTC
  `open_time` (a naive timestamp is rejected, not assumed) and an optional
  `volume`. Credentials live in a **package-local** `CrossAssetSettings`;
  the accepted `app/config.py` was not touched.
- **Provider assumptions deliberately NOT frozen.** Only six Twelve Data
  tickers are frozen (`EUR/USD`, `GBP/USD`, `USD/JPY`, `AUD/USD`,
  `XAU/USD`, `XAG/USD`). **Energy and index mappings are explicitly
  unresolved** — `provider=None, provider_ticker=None` with a recorded
  reason — because a guessed crude ticker can resolve to a different
  contract or benchmark, and no index vendor or entitlement has been
  verified. **No ETF is substituted for an index**: no `SPY`-for-`SPX`, no
  `QQQ`-for-`NDX`. Membership in `CrossAssetProviderId` is not an
  entitlement claim.
- **Volume is never fabricated.** Spot FX and spot metals are
  `NO_EXCHANGE_VOLUME` and their candles carry `volume = None`; the
  adapter discards the vendor's field rather than relabelling a tick count
  as exchange volume, and `None` is never coerced to `0`. Energy and index
  semantics are `UNKNOWN` while no vendor is frozen.
- **Fail closed.** An unresolved mapping, an absent or empty credential, a
  transport fault, a non-200 status, the vendor's in-band `status: error`
  under HTTP 200, a malformed body and a non-ascending page each raise a
  typed error. No synthesized bar, no proxy instrument, no substituted
  ticker. A credential is never logged or echoed into an error message.
- **API.** `GET /api/v1/cross-assets` (catalog),
  `GET /api/v1/cross-assets/{instrument}` and
  `GET /api/v1/cross-assets/{instrument}/candles`. **No cross-asset signal
  endpoint** — no BUY/SELL, direction, strength, entry, stop loss, take
  profit or risk level anywhere, because cross-asset calibration is
  unvalidated. No API key, vendor base URL or vendor ticker is serialized.
  The accepted v1/v2/v3 analysis, market-data, scanner, history,
  explanation and chart-review routes are unchanged.
- **UI.** `/signal-ai` now shows five groups — Crypto, Forex, Logam,
  Energi, Indeks Saham — in one native grouped `<select>`, identical on
  mobile and desktop, sourced from the server catalog. Cross-asset
  selection shows **"Data pasar terhubung"** vs **"Penyedia data belum
  tersedia"**, no price, no win rate or accuracy, and on Analyze only
  *"Analisis sinyal lintas aset sedang dikalibrasi. Data pasar tersedia
  terpisah dari validasi performa."* The assets are **not** labelled
  "coming soon". The Analyze action returns early unless the selection is
  `CRYPTO`, so a cross-asset instrument can never reach the crypto-only v3
  semantics. If the catalog cannot be loaded the page degrades to the
  accepted crypto universe rather than inventing an instrument list.
- **No crypto-threshold reuse**, enforced mechanically on both sides:
  cross-asset instruments are rejected by `/api/v*/analysis/{symbol}` with
  `UNSUPPORTED_SYMBOL`, and the web selection is a tagged union the
  compiler will not let through a crypto-typed call.
- **Sessions and calendars documented, not assumed.** FX/metals close at
  weekends with a daily rollover break, energy follows contract-roll
  calendars, and cash indices trade only in their own regional session
  (`DAX40` in `EUR`). A bar missing outside a session is not a gap, and
  bar counts are not comparable across asset classes. D156 implements no
  session model.
- **Tests: 66 new** — 55 engine (`tests/cross_asset/`) and 11 web
  (`tests/unit/crossAssetMarkets.test.tsx`) — covering single resolution,
  arbitrary-instrument rejection, registry immutability, ticker-vs-identity
  separation, explicit unresolved mappings, the no-ETF rule, all four asset
  classes, the untouched crypto universe, timeframe reuse, Decimal
  precision through a 25-significant-digit round trip, UTC normalization
  including offset conversion, optional volume without fabrication,
  fail-closed credential/provider/payload handling, credential
  non-disclosure, catalog completeness, the absence of any signal route,
  crypto route regression in both directions, the cross-asset analyze
  block, and mobile/desktop selector behaviour.
- **Checks run.** `ruff check .` clean; full engine suite **2901 passed /
  151 skipped / 0 failed**; web `vitest run` **354 passed** (343
  pre-existing + 11 new); `eslint` clean; `tsc --noEmit` clean;
  `next build` succeeded with `/api/cross-assets` registered;
  `git diff --check` clean. Five deliberate breakages — removing the
  cross-asset analyze gate, guessing a Brent ticker, fabricating spot-FX
  volume, allowing arbitrary instrument pass-through, and ignoring a
  missing credential — each produced failures (1, 3, 1, 14 and 2
  respectively) and were restored.
- **Boundaries held.** No provider call of any kind: Binance = 0, Alpha
  Vantage = 0, Gemini = 0, Twelve Data = 0 (every adapter test uses a
  mocked `httpx` transport), Vercel = 0. The external production dataset
  root was not opened, read or mutated. No replay, Stage A/B/C evaluation,
  TP-vs-SL outcome, Signal Coverage, win rate, profitability or
  performance aggregation. No model trained. `services/engine/research/`
  untouched — `R2C = LOCKED / DO NOT RUN`,
  `Phase 12B = LOCKED / DO NOT RUN`,
  `2025 MODEL PERFORMANCE = UNCONSUMED`,
  `2026 EXTERNAL HOLDOUT = UNTOUCHED`. No API key committed, no `.env`
  read or printed.
- **Status after D156.** **Cross-Asset Supervisor MVP =
  `ACTIVE / IMPLEMENTATION`** — foundation submitted, **not accepted**.
  Historical replay = `PAUSED / STILL UNLOCKED`. `A10B2 = DONE / ACCEPTED`
  (D155). `A10 = ACTIVE / NOT COMPLETE`. Accepted A0-A9 behaviour
  unchanged. Provider entitlement setup and cross-asset signal calibration
  are **not** started and are out of scope for D156.

### D157 — Cross-Asset foundation external-review hardening

- **Start gate:** clean tree, HEAD exactly
  `13401ef8d83c697e72ca6998fdf07dc3c9f4e17f`. D156 CI `35817257207`:
  **`engine` = success**; `web` = failure, confirmed from the run log to be
  the single expected Playwright break —
  `getByLabel('Simbol') … resolved to 0 elements` in A9 Scenario 1 — and
  nothing else.
- **D156 external review: P0 = 0 / P1 = 7 / P2 = 2.** All nine closed here.
  **This is the author-side response; external review remains required and
  the Cross-Asset MVP is NOT accepted.**
- **P1-1 — web E2E regression.** D156 deliberately replaced the crypto-only
  "Simbol" dropdown with the grouped "Pasar" selector; the accepted A9 E2E
  still queried the old label. The **E2E contract was updated, not the UI
  reverted**. Scenario 1 now proves the Pasar selector exists, the Crypto
  group still holds exactly BTC/ETH/BNB/SOL in order, and each cross-asset
  group's exact membership, with the accepted timeframe/style/strategy
  universes unchanged. Scenarios 9-11 were added (crypto still reaches the
  accepted v3 flow after visiting a cross-asset; a cross-asset never calls
  `/api/v3/analysis`; the calibration and status copy render with no
  "coming soon", no connectivity claim and no quoted level), and Scenario 8
  now exercises the grouped selector at phone width. **A real defect was
  found doing this**: the notice section's `aria-label="Status data pasar"`
  collided with the "Pasar" selector for accessible-name lookups, so two
  regions announced the same name; it is now "Status penyedia data".
- **P1-2 — canonical candle invariants.** `CrossAssetCandle` moved to a
  **model-level** validator. D156's `high >= low` check lived in a field
  validator, which sees only fields declared before it and would silently
  do nothing if field order changed — a test now asserts exactly that
  bypass fails. The model now guarantees canonical instrument, matching
  `asset_class`, canonical timeframe, aware **and UTC-normalized**
  `open_time`, finite OHLC decimals (`NaN` survives `Decimal(str)` and then
  fails every ordering comparison silently), `low <= open <= high`,
  `low <= close <= high`, `high >= low`, finite non-negative volume when
  present, and `volume is None` for every `NO_EXCHANGE_VOLUME` instrument.
  The requested regression asserts the **stored representation** of a
  `+02:00` input — zero offset and UTC wall-clock fields — not merely
  instant equality, which an unconverted value would also satisfy.
- **P1-3 — Twelve Data D1 time semantics.** D156 assumed `timezone=UTC`
  made `1day` timestamps UTC; the vendor documents that parameter as
  **intraday-only**, so a daily row's `datetime` is a session date with no
  verified exchange, session-close convention or effective instant.
  **Product timeframe and provider fetch capability are now distinct**:
  `D1` stays canonical and advertised in `supported_timeframes`, while the
  adapter fails closed on it with the new typed
  `ProviderTimeframeUnsupported`
  (`CROSS_ASSET_PROVIDER_TIMEFRAME_UNSUPPORTED`, 503) **before any
  request**. No UTC is invented for a daily vendor timestamp. The six
  intraday timeframes remain provider-capable.
- **P1-4 — closed-bar truth.** D156 set `is_closed=True` unconditionally,
  which would have labelled the vendor's running bar complete. Policy
  chosen and implemented: closedness is derived from
  `open_time + canonical interval <= reference_time` against a **clock
  injected into the adapter**, and any not-yet-closed bar is **dropped**.
  Tested for a closed historical bar, the current incomplete bar, and the
  exact boundary (closed at `open_time + interval`, open one second
  earlier). No wall clock is read inside any parsing test.
- **P1-5 — catalog status truthfulness.** Credential presence is not
  connectivity. `DATA_CONNECTED` was **removed** in favour of
  `PROVIDER_CONFIGURED`, and the UI copy changed from "Data pasar
  terhubung" to "Penyedia data sudah dikonfigurasi". Engine enum, web zod
  schema, UI copy and tests moved together; tests assert no status value
  contains "CONNECT" and that the rendered page never says "terhubung". A
  live status can only come from a later controlled slice that performs a
  real successful request.
- **P1-6 — cash index volume.** `SPX`/`NDX`/`DJI`/`DAX40` moved from
  `UNKNOWN` to `NO_EXCHANGE_VOLUME` and now reject a non-`None` volume
  (including `0`, which is still a fabricated figure). A cash index is a
  computed level, not a traded instrument: constituent share volume belongs
  to the constituents and index-future/ETF volume belongs to a different
  instrument. `ENERGY` stays `UNKNOWN` until its benchmark/provider
  contract is frozen.
- **P1-7 / P2 — settings and error narrowing.** A whitespace-only
  `TWELVE_DATA_API_KEY` now counts as **missing** — it is a mis-set
  variable, not a credential, and treating it as present would report a
  provider as configured and then fail at the vendor with an opaque auth
  error. `validate_cross_asset_timeframe` catches only the accepted
  `UnsupportedTimeframe` instead of bare `Exception`, so a genuine
  `AttributeError`/`TypeError` inside the accepted validator can no longer
  be disguised as "unsupported timeframe".
- **Checks run.** `ruff check .` clean; **focused `tests/cross_asset`: 101
  passed** (55 D156 + 46 D157); **full engine `pytest -q`: 2947 passed /
  151 skipped / 0 failed**; web `vitest run` **354 passed**; `eslint`
  clean; `tsc --noEmit` clean; `next build` succeeded; **full Playwright
  suite: 32 passed / 0 failed** (29 pre-existing incl. the rewritten
  Scenarios 1 and 8, plus 3 new); `git diff --check` clean. The local
  Playwright chromium binary was missing and was installed before the
  suite could run — a tooling step, not a product change.
- **Boundaries held.** No provider call: Binance = 0, Alpha Vantage = 0,
  Gemini = 0, Twelve Data = 0 (mocked `httpx` transport throughout),
  Vercel = 0. No API-key setup. The external production dataset root was
  not opened, read or mutated. No replay, Stage A/B/C evaluation, TP-vs-SL
  outcome, Signal Coverage, win rate, profitability or performance work.
  `services/engine/app/market_data/`, `app/analysis/`, `app/trading_modes/`,
  `app/multi_strategy/`, `app/api/analysis*.py`, `app/config.py`,
  `app/backtest/` and `services/engine/research/` are **byte-identical** to
  the starting SHA. The canonical 12-instrument universe, the frozen vendor
  mappings, the no-ETF-as-index rule and the absence of any cross-asset
  signal are unchanged. `R2C = LOCKED / DO NOT RUN`,
  `Phase 12B = LOCKED / DO NOT RUN`,
  `2025 MODEL PERFORMANCE = UNCONSUMED`,
  `2026 EXTERNAL HOLDOUT = UNTOUCHED`.
- **Status after D157.** **Cross-Asset Supervisor MVP =
  `ACTIVE / IMPLEMENTATION`** — hardened, **not accepted**; external review
  required. Historical replay = `PAUSED / STILL UNLOCKED`.
  `A10B2 = DONE / ACCEPTED` (D155). `A10 = ACTIVE / NOT COMPLETE`.

### D158 — Cross-Asset Supervisor MVP Foundation: acceptance closeout

- **Start gate:** clean tree, HEAD exactly
  `be6b746829f1960a96df8e9b9bf5d15a248be874`, CI run `35819269901`
  `completed`/`success` on both `engine` and `web` for that exact SHA.
- **Independent final external review of D156 + D157: PASS — P0 = 0 /
  P1 = 0 / P2 = 0.** No further hardening is required.
- **Accepted lineage.** **D156** implemented the foundation — the canonical
  cross-asset identities, the provider-neutral data boundary, the catalog
  API and the supervisor-visible UI. **D157** closed the D156 external
  review (P0=0/P1=7/P2=2, all nine: the A9 E2E contract, model-level
  `CrossAssetCandle` invariants, Twelve Data D1 time semantics, closed-bar
  truth, catalog status truthfulness, cash-index volume, and the
  settings/error-narrowing pair). **D158 is the acceptance.**
  **Cross-Asset Supervisor MVP Foundation = `DONE / ACCEPTED` (D158).**
- **What is accepted.** The **canonical 12-instrument universe, unchanged**
  — `EURUSD`, `GBPUSD`, `USDJPY`, `AUDUSD`, `XAUUSD`, `XAGUSD`, `WTIUSD`,
  `BRENTUSD`, `SPX`, `NDX`, `DJI`, `DAX40` — and the **provider-neutral
  boundary**: canonical identity independent of any vendor spelling, the
  `CrossAssetProvider` protocol, the `CrossAssetCandle` invariants, and
  fail-closed behaviour on every unresolved mapping, absent credential,
  unverified provider capability and provider fault.
- **What is NOT accepted, stated explicitly.**
  - **No cross-asset BUY/SELL signal exists** — no direction, strength,
    entry, stop loss, take profit or risk level for any cross-asset
    instrument. Cross-asset strategy and risk calibration remains
    unvalidated, and no accepted crypto threshold is reused.
  - **No cross-asset historical performance exists** — no replay, TP-vs-SL
    outcome, win rate, Signal Coverage, profitability or accuracy figure.
  - **Twelve Data live connectivity has NOT been tested or accepted.**
    Every test in this lineage ran against a mocked transport and made
    **zero** provider requests, so `PROVIDER_CONFIGURED` remains a
    configuration statement and never a connectivity claim.
- **Next slice unlocked, not started.** **Forex / Gold / Silver provider
  setup and connectivity = `UNLOCKED / NEXT`.** That slice owns the Twelve
  Data credential setup and the first controlled live request, and is the
  only thing that may ever introduce a live data status. **D158 performed
  no provider call and no API-key access or setup.**
- **Unresolved by design, not a defect.** `WTIUSD`, `BRENTUSD`, `SPX`,
  `NDX`, `DJI` and `DAX40` keep `provider=None` until a benchmark/vendor
  contract is verified. **No ETF may ever substitute for an index.** This
  acceptance does not close that gap and must not be read as doing so.
- **Unchanged by this acceptance.** Historical replay =
  `PAUSED / STILL UNLOCKED`; `A10B2 = DONE / ACCEPTED` (D155);
  `A10 = ACTIVE / NOT COMPLETE`. The accepted crypto production dataset
  `historical-dataset-v0.1` — 28/28 canonical series, 8,342,336 candles,
  hash `ff6c2b59af56f795953eeaf245a0f93dcdf8a6734e8fc9354163a2cb11706df7`
  — remains **untouched**, as do the accepted A0-A9 behaviours, the crypto
  `market_data` layer and the v1/v2/v3 analysis semantics.
- **Scope.** `CURRENT_PHASE.md`, `README.md`,
  `docs/CROSS_ASSET_SUPERVISOR_MVP.md`, `docs/ROADMAP.md` (one row, for
  consistency) and this log. Documentation and status only.
- **Zero executable diff, proven:** `git diff be6b746` over
  `services/engine/app`, `services/engine/scripts`,
  `services/engine/tests`, `services/engine/research` and `apps/web` is
  **empty**; `git diff --check` clean.
- **Boundaries held.** No provider call: Binance = 0, Alpha Vantage = 0,
  Gemini = 0, Twelve Data = 0, Vercel = 0. No API-key access or setup. The
  external production dataset root was not opened, read or mutated. No
  replay, evaluation or performance work. `R2C = LOCKED / DO NOT RUN`,
  `Phase 12B = LOCKED / DO NOT RUN`,
  `2025 MODEL PERFORMANCE = UNCONSUMED`,
  `2026 EXTERNAL HOLDOUT = UNTOUCHED`.

### D159 — Zero-cost cross-asset data capability

- **Start gate:** clean tree, HEAD exactly
  `b6c924890fe2a58753ccb66fc25495522089f6b6`, CI run `35820274932`
  `completed`/`success` on both `engine` and `web`.
- **Status: `ZERO-COST DATA CAPABILITY = IMPLEMENTED / REVIEW_PENDING`** —
  **not accepted**, external review required. The Cross-Asset Foundation
  stays `DONE / ACCEPTED` (D158) with its canonical 12-instrument universe
  and every accepted semantic unchanged.
- **$0/month, mechanically.** Every probe targets a provider **free
  tier**. No paid plan was added, activated, recommended or required, and
  a provider refusal is typed as `ENTITLEMENT_UNAVAILABLE` and **recorded
  as a limitation**, never bypassed or upgraded.
- **Honest data types.** `ProviderQuote` (one reference price) and
  `ReferenceSeriesPoint` (a **date** + one value) are new and carry **no
  OHLC fields at all**, so nothing can be silently widened into a bar.
  `open = high = low = close = value` is never constructed, no volume is
  fabricated, and a daily benchmark keeps a `date` rather than an invented
  UTC instant. The accepted `CrossAssetCandle` invariants are untouched.
- **Capability model.** `DataKind`
  (`INTRADAY_CANDLES`/`D1_CANDLES`/`SPOT_QUOTE`/`DAILY_REFERENCE`/
  `UNAVAILABLE`) and `CapabilityStatus`
  (`PASS`/`ENTITLEMENT_UNAVAILABLE`/`BLOCKED`/`CREDENTIAL_MISSING`/
  `NOT_PROBED`), recorded per provider × instrument × data kind, and per
  timeframe for candles. **Product support and provider capability are
  separate**: the seven canonical timeframes remain the product universe,
  and a `PASS` at `M15` records "M15 only; other timeframes are not
  implied". `VERIFIED_CAPABILITIES` is populated **only** by a real
  request that returned real data; the catalog reads it and **performs no
  provider request**.
- **Candidates, not mappings.** Closed registries for Twelve Data (the
  four FX majors plus `XAU/USD`, `XAG/USD`, `WTI/USD`, `XBR/USD`), Alpha
  Vantage (`XAU`, `XAG`, `WTI`, `BRENT`) and FMP (`^GSPC`, `^NDX`, `^DJI`,
  `^GDAXI`). **No arbitrary provider ticker can be supplied**, by a caller
  or on the command line, and nothing is promoted into the accepted
  `PROVIDER_MAPPINGS` — energy and index mappings there remain
  `provider=None` after D159. **No ETF or future substitution**:
  `SPY`/`QQQ`/`DIA`/`IVV`/`VOO`/`ES`/`NQ`/`YM`/`FDAX` are asserted absent
  from every registry, and FMP rejects a response whose returned symbol
  differs from the one requested.
- **Adapters.** Twelve Data gained `probe_candidate()` reusing the **same
  transport and parser** as the accepted production fetch (no duplicate
  parser), plus in-band 401/403/429 classification. New minimal Alpha
  Vantage adapter (metals spot, metals daily, WTI/Brent benchmarks) reads
  `ALPHA_VANTAGE_API_KEY` through this package's **own** settings and does
  not touch the accepted A9 NEWS provider or its semantics; it yields a
  candle only when all four OHLC fields are genuinely supplied and skips a
  `"."` non-publication marker rather than carrying a value forward. New
  minimal FMP cash-index EOD adapter requires full OHLC and **discards**
  any vendor volume. All three: typed errors, bounded timeouts, sanitized
  messages, no key or raw body in any error, no identity-changing
  fallback.
- **Operator preflight.** `scripts/preflight_free_cross_asset_data.py`
  with `plan` (offline, zero requests) and `preflight-free`. Sequential,
  **one request per probe, no retries**, no polling, no loops, no bulk
  download. Credentials come only from package settings — the script never
  opens, reads or prints `.env` and never dumps the environment. Output is
  instrument, provider, data kind, status, count and date only.
- **Controlled live pass — exactly one, 6 requests total.** Alpha
  Vantage 6, **Twelve Data 0, FMP 0**.
  - **PASS:** `WTIUSD` and `BRENTUSD` = `DAILY_REFERENCE` (5 points each,
    latest 2026-09-09). A published daily benchmark: **not OHLC, not
    intraday, not historical evidence**, and recorded as no kind of candle.
  - **BLOCKED (inconclusive, not denied):** `XAUUSD` and `XAGUSD` spot and
    daily. The Alpha Vantage **free daily request budget was exhausted**
    mid-run — that key is shared with the accepted A9 NEWS provider — so
    these were blocked *before* any entitlement verdict. Nothing is
    recorded for them; re-probing needs a fresh daily budget, **not** a
    paid plan.
  - **CREDENTIAL_MISSING (zero requests):** all eight Twelve Data probes
    and all four FMP index probes.
  - **Free credentials still needed, both free tier:**
    `TWELVE_DATA_API_KEY` and `FMP_API_KEY`.
- **UI.** One capability sentence per cross-asset instrument from the
  server catalog — "Data intraday tersedia" / "Data harian tersedia" /
  "Harga referensi tersedia" / "Provider belum tersedia". A daily
  benchmark reads as a **reference price**, never as daily candle data.
  **No raw provider price is displayed**, no BUY/SELL, entry, stop loss,
  take profit, win rate, accuracy or Signal Coverage appears, and catalog
  rendering makes **no provider HTTP call** — asserted over every `fetch`
  the page issues.
- **Checks run.** `ruff check .` clean; **focused `tests/cross_asset`: 139
  passed** (101 accepted D156/D157 unchanged + 38 new); **full engine
  `pytest -q`: 2985 passed / 151 skipped / 0 failed**; web `vitest run`
  **356 passed**; `eslint` clean; `tsc --noEmit` clean; `next build`
  succeeded; **full Playwright: 32 passed / 0 failed**;
  `git diff --check` clean. Four deliberate breakages were caught and
  restored: attaching vendor volume to a cash index (2 failures),
  substituting `SPY` for `SPX` (5), recording a crude benchmark as
  `D1_CANDLES` (1), and widening a close-only metals row into a candle (1).
- **Boundaries held.** $0 spend, no provider upgrade, no Vercel secret
  change, no API-key setup. Binance = 0, Gemini = 0. No dataset
  acquisition, no A10 replay, no cross-asset signal calibration, no model
  training, no historical performance. `services/engine/research/`,
  `app/market_data/`, `app/analysis/`, `app/trading_modes/`,
  `app/multi_strategy/`, `app/api/analysis*.py`, `app/config.py`,
  `app/backtest/` and `app/historical_evaluation/` are **byte-identical**
  to the starting SHA. `R2C = LOCKED / DO NOT RUN`,
  `Phase 12B = LOCKED / DO NOT RUN`,
  `2025 MODEL PERFORMANCE = UNCONSUMED`,
  `2026 EXTERNAL HOLDOUT = UNTOUCHED`. Historical replay remains
  `PAUSED / STILL UNLOCKED`; `A10 = ACTIVE / NOT COMPLETE`.

### D160 — Zero-cost cross-asset capability hardening

- **Start gate:** clean tree, HEAD exactly
  `e01b9efeacfc698d835e3efa61f03347a4bea986`. D159 CI `35823664390`
  `completed`/`success` on both `engine` and `web` (engine was still
  running at first inspection; waited rather than guessing).
- **D159 external review: P0 = 0 / P1 = 4 / P2 = 1.** All five closed
  here. **D159 + D160 remain `IMPLEMENTED / REVIEW_PENDING`** until
  independent review. **D160 made zero live provider requests**, added no
  paid plan and changed no accepted D158 semantic.
- **P1-1 — Alpha Vantage metals used the wrong APIs.** D159 routed gold
  and silver through `CURRENCY_EXCHANGE_RATE` and `FX_DAILY` — the **FX**
  surface. A metal is a commodity, not a currency pair. Both now use the
  dedicated `GOLD_SILVER_SPOT` (`symbol=XAU|XAG`) and
  `GOLD_SILVER_HISTORY` (`symbol=XAU|XAG`, `interval=daily`) functions,
  with tests asserting the exact path and query of each **and** that
  neither FX function is ever requested for a metal.
  `GOLD_SILVER_HISTORY` is a daily close/reference series, so it yields
  `ReferenceSeriesPoint` only — **no `CrossAssetCandle` is built from it**,
  proven even for a row carrying OHLC-looking fields. Spot stays
  `ProviderQuote`.
- **P1-2 — date-only data must stay date-only.** New immutable
  `DailyOhlcBar` (`provider`, `instrument`, `session_date`, OHLC, optional
  volume) with canonical-instrument validation, finite decimals,
  `low <= open/close <= high`, and `volume is None` for every
  `NO_EXCHANGE_VOLUME` instrument. It exists because FMP's cash-index EOD
  supplies **genuine OHLC but only a session date**: the session's open
  and close instants depend on an exchange calendar VSignal has not
  frozen, so forcing that date into `CrossAssetCandle.open_time` would
  invent an instant — the mistake D157 closed for Twelve Data's D1.
  `D1_CANDLES` stays a real capability without needing one.
  **`CrossAssetCandle` was not weakened**; its naive/non-UTC rejections
  and volume rules are unchanged and retested.
- **P1-3 — FMP legacy v3 path.** Replaced with the current dedicated
  stable endpoint `/stable/historical-price-eod/full?symbol=<candidate>`;
  the old `/api/v3/historical-price-full` path and its `serietype`
  parameter are gone, asserted on exact path and query. The closed
  candidate registry (`^GSPC`, `^NDX`, `^DJI`, `^GDAXI`) is unchanged and
  those remain **candidates until live-verified**. Full OHLC required;
  symbol mismatch rejected in **both** the envelope and each row; volume
  discarded. **No ETF or future substitution** — still asserted against
  `SPY`/`QQQ`/`DIA`/`IVV`/`VOO`/`ES`/`NQ`/`YM`/`FDAX`.
- **P1-4 — capability evidence was lossy.** `instrument -> tuple[DataKind]`
  dropped **which provider** served the data and **which timeframe** was
  probed; the second invites reading one `M15` response as "intraday
  works". Replaced with immutable `CapabilityEvidence` records carrying
  `provider`, `instrument`, `data_kind`, `timeframe | None`, `scope`
  (`CONTROLLED_PREFLIGHT`) and `verified_in`, serialized truthfully by the
  catalog and API. The D159 WTI/Brent observation is **preserved as
  historical preflight evidence** in the new shape; **no new request was
  made** to re-derive it.
- **P2-1 — UI wording contradicted the evidence.** Production provider
  mapping and verified capability are different facts that can legitimately
  disagree — WTI has no frozen production provider *and* a verified daily
  reference series. They are now worded apart: **"Provider produksi belum
  ditetapkan"** for the mapping, **"Harga referensi harian terverifikasi"**
  for the capability. Capability labels keep timeframe specificity — an M15
  verification renders **"Data M15 terverifikasi"**, never a blanket "Data
  intraday tersedia" — and with nothing verified the line reads "Belum ada
  kapabilitas terverifikasi". No price, no BUY/SELL, no performance figure.
- **Checks run.** `ruff check .` clean; **focused `tests/cross_asset`: 159
  passed** (138 carried forward + 21 new D160 regressions); **full engine
  `pytest -q`: 3005 passed / 151 skipped / 0 failed**; web `vitest run`
  **359 passed**; `eslint` clean; `tsc --noEmit` clean; `next build`
  succeeded; **full Playwright: 32 passed / 0 failed** (run because
  supervisor-facing capability copy changed); `git diff --check` clean.
- **Boundaries held.** **Zero live provider requests in D160** — every
  adapter test uses a mocked `httpx` transport and the operator preflight
  was not run. No credential setup or readout, no `.env` access, $0 spend,
  no provider upgrade, no Vercel secret change. No dataset acquisition, no
  A10 replay, no cross-asset signal calibration, no model training, no
  historical performance. `services/engine/research/`, `app/market_data/`,
  `app/analysis/`, `app/trading_modes/`, `app/multi_strategy/`,
  `app/api/analysis*.py`, `app/config.py`, `app/backtest/` and
  `app/historical_evaluation/` are **byte-identical** to the starting SHA.
  `R2C = LOCKED / DO NOT RUN`, `Phase 12B = LOCKED / DO NOT RUN`,
  `2025 MODEL PERFORMANCE = UNCONSUMED`,
  `2026 EXTERNAL HOLDOUT = UNTOUCHED`. Cross-Asset Foundation remains
  `DONE / ACCEPTED` (D158); historical replay remains
  `PAUSED / STILL UNLOCKED`; `A10 = ACTIVE / NOT COMPLETE`.

### D161 — Zero-cost capability evidence contract sealing

- **Start gate:** clean tree, HEAD exactly
  `1ddf3c388410554f84242736a0e018d8a8c5a012`, D160 CI `35825473392`
  `completed`/`success` on both `engine` and `web`.
- **D160 external review: P0 = 0 / P1 = 2 / P2 = 1.** All three closed
  here. **D159, D160 and D161 all remain `IMPLEMENTED / REVIEW_PENDING`**
  — not accepted. **D161 made zero live provider requests**, added no paid
  plan, promoted no candidate and changed no accepted D158 semantic.
- **P1-1 — Gold/Silver spot response contract.** The endpoint and
  parameters were correct, but the parser assumed a nested `data` envelope
  and a parseable UTC timestamp; the vendor documents neither.
  `fetch_metal_spot` now routes the **flat top-level record, the nested
  `data` object and a single-element `data` list through one strict
  parser**, so no envelope relaxes another's rules and an unrecognized
  body is a typed error rather than a guess. Price must be a finite
  **positive** Decimal, and symbol identity is checked on the envelope
  **and** the record. `ProviderQuote.as_of` became `datetime | None`: an
  aware timestamp with an explicit offset normalizes to UTC; a **naive**
  one — whose timezone this endpoint does not establish — stays `None`
  rather than being labelled UTC and silently shifted; an absent or
  unparsable one stays `None`. **The local wall clock is never
  substituted.** Preflight accepts `latest_observation = None` for a spot
  quote, and operator output still carries no price.
- **P1-2 — result and evidence invariants.** `CapabilityResult` now
  carries `timeframe: str | None` as **structured data** — a timeframe
  living only in `note` cannot be validated or copied without manual
  re-typing. `CapabilityEvidence` validates relationally: canonical
  instrument; provider in `KNOWN_PROVIDER_IDS`; non-blank `verified_in`;
  `scope` an `EvidenceScope`; `INTRADAY_CANDLES` requires one of
  `M1/M5/M15/M30/H1/H4` (never `None`, never `D1`), `D1_CANDLES` requires
  exactly `D1`, and `SPOT_QUOTE`/`DAILY_REFERENCE` require `None`.
  **`UNAVAILABLE` can never be stored as verified evidence.** New pure
  `evidence_from_result(result, verified_in=...)` copies
  provider/instrument/data_kind/timeframe field by field and is **refused
  for any status other than `PASS`** — a blocked, rate-limited,
  unentitled or unconfigured probe observed nothing; the relational rules
  still apply after conversion, so a malformed `PASS` cannot smuggle bad
  evidence through. The catalog asserts every record's `instrument`
  matches the entry it is served under, so a mis-keyed record cannot
  attribute one market's capability to another. The web Zod contract
  **mirrors** all of it — provider enum rather than a free string, exact
  `CONTROLLED_PREFLIGHT` scope, non-empty `verified_in`, and the same
  timeframe/data-kind relationship — and a catalog carrying one malformed
  record is rejected whole, so it cannot reach the UI.
- **P2-1 — stale doc comment.** The `capability.py` note claiming metals
  go through the FX surface is removed; they use the dedicated
  `GOLD_SILVER_SPOT`/`GOLD_SILVER_HISTORY` commodity endpoints (D160).
- **Checks run.** `ruff check .` clean; **focused `tests/cross_asset`: 197
  passed** (159 carried forward + 38 new D161 regressions); **full engine
  `pytest -q`: 3043 passed / 151 skipped / 0 failed**; web `vitest run`
  **372 passed**; `eslint` clean; `tsc --noEmit` clean; `next build`
  succeeded; **full Playwright: 32 passed / 0 failed** (run because the
  stricter Zod contract sits on the rendered BFF path);
  `git diff --check` clean.
- **Boundaries held.** **Zero live provider requests in D161** — every
  adapter test drives a mocked `httpx` transport and the operator
  preflight was not run. Binance = 0, Alpha Vantage = 0, Twelve Data = 0,
  FMP = 0, Gemini = 0, Vercel = 0. No API-key setup or readout, no `.env`
  access, $0 spend, no provider upgrade. No candidate was promoted into
  `PROVIDER_MAPPINGS`. No signal work, no dataset acquisition, no A10
  replay, no performance work, no model training.
  `services/engine/research/`, `app/market_data/`, `app/analysis/`,
  `app/trading_modes/`, `app/multi_strategy/`, `app/api/analysis*.py`,
  `app/config.py`, `app/backtest/` and `app/historical_evaluation/` are
  **byte-identical** to the starting SHA. `R2C = LOCKED / DO NOT RUN`,
  `Phase 12B = LOCKED / DO NOT RUN`,
  `2025 MODEL PERFORMANCE = UNCONSUMED`,
  `2026 EXTERNAL HOLDOUT = UNTOUCHED`. Cross-Asset Foundation remains
  `DONE / ACCEPTED` (D158); historical replay remains
  `PAUSED / STILL UNLOCKED`; `A10 = ACTIVE / NOT COMPLETE`.

### D166 — A10B5 full replay + aggregation: production closure

> Numbering note: first logged as `D162`, which was already taken by the
> Zero-Cost Cross-Asset Data Capability closure. `D162`-`D165` were all in
> use (`D163A`-`D163G.2`, `D164` Gemini reliability, `D165` Signal AI
> parity), so this entry is `D166`. The decision log had not been updated
> since `D161`, which is how the collision arose.

- **Decision:** record **`A10B5 = COMPLETE / ACCEPTED`**. The authorized
  production replay completed **2,886 / 2,886** declared execution units
  (CROSS_ASSET 870, CRYPTO 2,016) over 2022-2024 and sealed a `COMPLETE`
  report, which `verify_full_replay_report` re-verified against the sealed
  observation shards, A10B4 checkpoints and aggregate-unit seals on disk.
  This entry and the docs it names are **documentation only** — no sealed
  production artifact, dataset, evaluation/replay/outcome version or
  executable file was changed to produce them.
- **Production evidence:**
  - root `/Users/viqahhh/VSignal-data/a10b5-production-v04`, report
    `report.json`;
  - `run_identity =
    39241ffb95606686e0c6207f1f4a49806913ba549bde2d5abc45f0c03dd65eaf`;
  - `report_hash =
    bcb7d477dd09154f94e097efc4c7cdbd0039560771fd01cec5722504a0ea8973`;
  - `declared_units_digest =
    688bd11b129f80e35b41e4ed3b038f9b15f8300b4d2b4f14d3212fb02e043013`
    and `plan_identity =
    4778230ca14c24f080d1dc5f0b1873e63814b4997397e905eda417dfdf20a88d`,
    both **frozen and unchanged** across the correction below;
  - 263,533,606 sealed observation rows; reconciliation **PASS** (412 of
    412 equations); evidence verification **PASS**
    (`OBSERVATIONS+CHECKPOINTS+UNIT_SEALS`);
  - finalization was a **resume, not a replay**: **2,886 reused / 0
    replayed / 0 blocked / 0 tracebacks**, preserving every unit sealed
    during the multi-day run;
  - finalization SHA `832dacc530ac67a9189b1709ce804102dbb08b1f`; CI run
    `39355802507` **SUCCESS** on `engine` and `web`.
- **Finalization-ordering defect and its accepted correction.** The final
  `COMPLETE` gate refused a genuinely complete run.
  `_require_complete` hashed the completed unit IDs with
  `sorted(identifiers)` and compared that to `declared_units_digest`,
  which hashes the plan in `PlannedUnit.sort_key()` order — selection
  before year. `canonical_id` carries the year as a path segment and the
  selection only as a trailing SHA-256, so a lexicographic sort of the ID
  string orders year before selection and the same 2,886 identities
  produced two different digests. Proven read-only before any edit: the
  canonically ordered digest equalled the accepted `688bd11b…043013`, the
  lexicographic one gave `c8ba854de82d7c628394b06734f06452aaa8679ed8e92f6866d1d701b1bb7d2c`,
  the completed and declared **sets were identical**, and 0 seals were
  missing. The correction orders completed units by the same key the plan
  declared and hashes the identifiers exactly as the report lists them,
  binding the declared set **and** that order — strictly stronger than
  the previous set-only check, with the count, duplicate, family-count,
  observation-shard and reconciliation checks unchanged.
  `declared_units_digest` and `plan_identity` were deliberately **not**
  redefined, since that would mutate the accepted identity of a completed
  multi-day run. A regression covering several years *and* several
  selections (where the orderings genuinely diverge), plus reordered,
  substituted, missing and duplicated units, now guards it; the earlier
  tests declared a single year or selection, where the orderings coincide.
- **Unrelated CI fix in the same push.** CI installed the engine `ml`
  extra without `-c research/constraints-ml-v0.1.txt`, so numpy resolved
  freely; numpy 2.5.4 was published after the last green run and tripped
  the Phase 12R / R2B pinned-version protocols (11 failures, none in
  `historical_evaluation`). CI now installs under that existing
  constraints file. **No pinned version was changed and no reproducibility
  gate was relaxed.**
- **Claim boundaries:** historical TP-vs-SL, Resolution, Expired,
  Ambiguous, Insufficient-Data and Signal Coverage figures now exist and
  are recorded in `docs/A10B5_PRODUCTION_RESULTS.md`, **strictly per
  target policy** — crypto `risk-v0.3` TP1/TP2/TP3 and cross-asset
  `CROSS_ASSET_PRIMARY_TARGET` PRIMARY are never merged into one rate.
  TP-vs-SL is denominated on *resolved* outcomes and is **not** a win
  rate. **No PnL, Sharpe, expectancy, profit factor, win rate or global
  "VSignal accuracy" number exists or is derivable from this evidence.**
- **Protected research:** `R2C = LOCKED / DO NOT RUN`;
  `Phase 12B = LOCKED / DO NOT RUN`;
  `2025 MODEL PERFORMANCE = UNCONSUMED`;
  `2026 EXTERNAL HOLDOUT = UNTOUCHED`.
- **Still open:** A10B6 (external review + acceptance) has not started, so
  `A10 = ACTIVE / NOT COMPLETE`. PR #15 and PR #16 remain open and
  unmerged.

### D167 — A10B6 external review + A10 acceptance

- **Decision:** **`A10B6 = COMPLETE / ACCEPTED`** and, with it,
  **`A10 (Historical Signal Evaluation v2) = COMPLETE / ACCEPTED`**. The
  external review of the A10B6 evidence packet returned **`PASS WITH
  DOCUMENTATION FIX`** and accepted the sealed A10B5 evidence itself:
  reconciliation PASS, reproducibility PASS, metric recomputation PASS,
  claim-boundary architecture PASS, **no production rerun** and no
  evidence, runtime or version change required. **Documentation only — no
  source, runtime, dataset, sealed artifact, version or threshold changed.**
- **Read-only audit evidence** (`docs/A10B6_EXTERNAL_REVIEW_PACKET.md`):
  2,886 declared / 2,886 completed / 2,886 unique unit identities; family
  counts recounted from `source_units` as CROSS_ASSET 870 and CRYPTO 2,016;
  declared and completed digests equal and reproduced by hashing the IDs in
  listed order; every unit carrying a sealed observation shard; per-unit
  observation counts summing to the reported 263,533,606; **412 of 412**
  reconciliation equations holding; all four target populations reconciling
  to their own policy's eligible count; **541 published metrics recomputed
  from their own counts with 0 discrepancies**; and
  `verify_full_replay_report` re-run to `OBSERVATIONS+CHECKPOINTS+UNIT_SEALS`.
- **Documentation fixes applied** (the `PASS WITH DOCUMENTATION FIX`
  condition):
  - `docs/A10B5_PRODUCTION_RESULTS.md` — the `direction` breakdown now
    states that the dimension is populated over `strategy_directional`
    rather than candidate opportunities, so `candidates = 0` and
    `no-trade = 0` are structurally correct and Signal Coverage is
    undefined there; purely additive, **no metric value changed**.
  - `docs/A10B6_EXTERNAL_REVIEW_PACKET.md` — the claim that resolution
    "degrades monotonically" at coarser timeframes was inaccurate across
    both populations and is corrected: crypto `risk-v0.3/TP1` is monotonic,
    but cross-asset PRIMARY falls to 77.34% at M15 and **rises** to 92.39%
    at M30. "All four identity-bearing contract versions" contradicted the
    six it listed and now reads "Every identity-bearing contract version".
    Table values unchanged.
  - `docs/PRODUCT_DECISION_SUPPORT_SPEC.md` **§13.1** — new: freezes the
    A10B5 historical-simulated evidence boundary. Allowed are Signal
    Coverage, TP-vs-SL, Resolution Rate, sample size and supporting
    expiry/ambiguity/insufficient-data context. Required are the
    `HISTORICAL_SIMULATED` label, the 2022-2024 window, an explicit target
    population, crypto TP1/TP2/TP3 and cross-asset PRIMARY kept separate,
    and TP-vs-SL always accompanied by Resolution Rate and sample size.
    Forbidden are a global "VSignal Accuracy", win rate, profitability,
    predictive accuracy, future-performance claims, PnL/Sharpe/expectancy/
    profit factor derived from A10B5, and presenting candidate-weighted
    global figures as representative of each timeframe. **No product UI or
    API was implemented.**
- **Open questions decided by the review:** multiple producing SHAs are
  acceptable for this run (identity/version contracts unchanged,
  serial/parallel equivalence proven, all 2,886 units re-verified and
  reused at finalization), with the SHA lineage to be recorded explicitly
  for future runs and a single-SHA run preferable but **not** an acceptance
  invariant; the transitive `httpx`/provider import is a **non-blocking
  P2** hardening, not fixed in A10B6, since provider-free means no provider
  or network call occurs during replay; the `< 10,000` resolved-outcome
  threshold stays a conservative **display warning**, explicitly not a
  claim of statistical significance; and XAUUSD M30/H1 remain `SEALED /
  REPLAY_INELIGIBLE / REPLAY_SESSION_CONTINUITY_UNVERIFIED` with no
  session-policy change.
- **Claim boundaries.** This acceptance covers historical-simulated
  evidence quality and claim discipline **only**. It is **not** acceptance
  of profitability, live or forward-observed performance, autonomous
  trading, or any global "VSignal accuracy" number — none of which exists
  or is derivable from this evidence. TP-vs-SL is denominated on *resolved*
  outcomes and is not a win rate. Global rates are candidate-weighted and
  ~76% M1, so they are not per-timeframe expectations.
- **Gates:** `git diff --check` clean; consistency search passed; branch CI
  run `39455908274` **green on both `engine` and `web`** for the
  documentation-correction commit before this acceptance was recorded.
- **Protected research:** `R2C = LOCKED / DO NOT RUN`;
  `Phase 12B = LOCKED / DO NOT RUN`;
  `2025 MODEL PERFORMANCE = UNCONSUMED`;
  `2026 EXTERNAL HOLDOUT = UNTOUCHED`. No 2025/2026 artifact was opened.
- **Still open:** PR #15, #16 and #17 remain open and unmerged. A11
  (forward-observed tracking) and A12 (Performance UI) are not started, and
  no product surface displays A10B5 metrics.

### D168 — A11A forward signal lifecycle design freeze: acceptance

- **Decision:** **`A11A = COMPLETE / ACCEPTED`**. External review returned
  **CORE CONTRACT = PASS** on the revision-4 design and accepted it after one
  documentation-consistency pass. This is a **design and contract acceptance
  only** — documentation only, with **no runtime code, migration, job, API,
  UI or provider request** in existence, and it does **not** authorize
  implementation to begin. **`A11B = NOT STARTED / NEXT`**,
  **`A11 = ACTIVE / NOT COMPLETE`**, **`A12` and `A13` remain
  `LOCKED / FUTURE`**.
- **Gates:** `git diff --check` clean; documentation consistency search
  passed; branch CI run `39585343604` **green on both `engine` and `web`**
  for head `4c6d6963d12e7f251e948a65573410816ccb6761` before acceptance was
  recorded. `A10 = COMPLETE / ACCEPTED` (D167) untouched throughout — the
  sealed `report.json` digest is unchanged.
- **What the contract freezes** (`docs/A11_FORWARD_SIGNAL_LIFECYCLE_DESIGN.md`):
  - **Trackable surfaces**, derived from the runtime rather than assumed:
    actionable crypto `decision-support-analysis-v0.3`/`risk-v0.3`
    (TP1/TP2/TP3) and actionable `cross-asset-analysis-v0.1` **intraday OHLC
    only** (a single target named `PRIMARY`). Scanner is informational by
    contract; `DAILY_REFERENCE`, date-keyed `D1`, legacy v1/v2, chart
    review, explanations and `NO_TRADE` are all out of v0.1.
  - **Causality:** `causal_cut = max(sealed_at, analysis_bar_close_time)`
    and `first_admissible_market_key` as the **only** admissibility
    threshold; whole bars only, so a bar straddling T0 is rejected and
    pre-seal price action can never decide a forward outcome. No partial
    bars, no slicing.
  - **Identity:** `forward-signal-v0.1` binding real target **prices**, and
    `forward-opportunity-v0.1` with source-native `BAR_OPEN_UTC` /
    `SESSION_DATE` / `OBSERVED_DATE` anchors so **no date is converted to
    midnight**; one canonical decimal format so scale-equivalent prices
    cannot mint two identities; a per-surface version adapter using literal
    `NONE` where the runtime genuinely exposes no field.
  - **Lifecycle:** six states, with `CANCELLED`/`INVALID` deliberately
    **not** defined because no runtime case exists. Resolution follows
    **market-time order**, never arrival order; absence is split into
    `WAITING / NOT_DUE`, `EVIDENCE_UNAVAILABLE` and `CERTIFIED_GAP`, so a
    provider outage can never become a negative trading outcome.
  - **Session policy:** A11's own `forward-session-policy-v0.1`. A10's
    `historical_session_expectation()` is **not** the forward authority, as
    it is backed by calendars frozen to 2022-2024 and cannot define a 2026
    session; A10 retains its exact accepted wrapper, version and behaviour.
  - **Outcome policy:** `forward-outcome-policy-v0.1` resolves on the
    tracked signal's **own timeframe only**; a base bar containing both TP
    and SL with indeterminable order is `AMBIGUOUS`, with no extra provider
    request and no inferred order. This deliberately differs from
    `historical-outcome-policy-v0.2`, whose sealed corpus could do
    finest-first disambiguation.
  - **Persistence:** three durable stores —
    `forward_decision_opportunities`, `forward_signals`,
    `forward_outcome_events` — so A12 can reconstruct a forward coverage
    denominator from facts rather than inference. `forward_signal_state`
    deferred. Event-only rebuild with no provider access reproduces every
    persisted `TargetState`, lifecycle state, first-touch ordering,
    `EVIDENCE_UNAVAILABLE`, `CERTIFIED_GAP`, `SESSION_UNVERIFIED` and the
    `ACQUISITION_COVERAGE` behind each `GAP_RECORDED`; `WAITING / NOT_DUE`
    is ephemeral and deliberately unpersisted.
  - **Separation:** `FORWARD_OBSERVED` lives in A11's own package so
    `historical_evaluation` can never emit it; forward identity carries no
    `dataset_hash`; separate tables and policy versions. **No historical
    record may ever be relabeled, and no combined aggregate is permitted.**
- **Review lineage:** five revisions. Revision 1 design; revision 2
  P1-1..P1-4 plus OQ-1..OQ-5 decisions; revision 3 P1-5..P1-8 plus decimal
  canonicalisation and the three-store model; revision 4 P1-9..P1-12,
  including an authoritative reversal of the earlier P1-5 regression;
  revision 5 documentation consistency. Four of the twelve findings were
  genuine defects in the design as authored — P1-3 (arrival order could
  define first-touch), P1-6 (a stated coverage contract with no store
  behind it), P1-9 (a bar straddling T0 was admissible, the most serious of
  the four) and the revision-3 rebuild overclaim. Each is recorded in the
  design's own revision log rather than quietly fixed.
- **Claim boundaries:** A11 records raw forward facts and **computes no
  rate**. No TP-vs-SL, Signal Coverage, Resolution Rate, win rate,
  profitability, PnL, Sharpe, expectancy or global accuracy figure is
  produced by A11, and the A10B6 boundary plus
  `docs/PRODUCT_DECISION_SUPPORT_SPEC.md` §13.1 are preserved. A12 owns all
  numerator/denominator semantics and must extend §13.1 to
  `FORWARD_OBSERVED` before displaying anything.
- **Protected research:** `R2C = LOCKED / DO NOT RUN`;
  `Phase 12B = LOCKED / DO NOT RUN`;
  `2025 MODEL PERFORMANCE = UNCONSUMED`;
  `2026 EXTERNAL HOLDOUT = UNTOUCHED`.
- **Still open:** PR #18 remains open and unmerged, awaiting merge
  authorization. The A10B6 Caveat R2 provider-import isolation remains a
  standalone P2, recommended before A12 and explicitly not an A11B
  prerequisite.

### D169 — A11B forward identity + persistence core

- **Decision:** **`A11B = IMPLEMENTATION COMPLETE / REVIEW_PENDING`**. The
  pure, offline identity and persistence core of the accepted A11A contract
  (D168). **Not self-accepted.** `A11A` stays `COMPLETE / ACCEPTED`,
  `A11` stays `ACTIVE / NOT COMPLETE`, `A11C`/`A11D`/`A11E` have not
  started, and `A12`/`A13` remain `LOCKED / FUTURE`.
- **Starting state:** `main` at
  `5b3c4465ab26e5685305dcc888575667fa1c7539` (PR #18's merge commit), CI run
  `39592479679` green, clean tree. Branch
  `a11b-forward-identity-persistence` cut from that exact commit; the merged
  A11A branch was not reused.
- **New package** `services/engine/app/forward_tracking/` —
  `domain.py`, `identity.py`, `models.py`, `schema.py`, `repository.py`,
  `__init__.py`. Nothing outside it changed.
- **Implemented:**
  - `FORWARD_OBSERVED` as A11's own evidence class.
    `historical_evaluation.EvidenceClass` is **untouched** and still has
    `HISTORICAL_SIMULATED` as its only member, asserted by test.
  - `forward_signal_id()` and `tracking_slot_key()` in the frozen field
    order. Identity binds the **actual target prices**, not just the level
    labels, so two plans over one slot differing only in target cannot
    collide. `generated_at`/`sealed_at` are not parameters at all, which is
    how retry idempotency is guaranteed rather than merely intended.
  - `canonical_decimal()`: no exponent, no insignificant trailing zeros, no
    trailing point, no rounding, non-finite rejected.
    `Decimal("1")`/`("1.0")`/`("1.00")` all serialise to `1`.
    `str(Decimal)` is deliberately not relied on, since it carries the
    constructing scale.
  - Per-surface version adapter: crypto uses its real runtime versions;
    cross-asset emits the literal `NONE` for `strategy_version` and
    `router_version`, which `app/cross_asset/runtime.py` genuinely does not
    expose (asserted by scanning the module).
  - `forward_opportunity_id()` with the three frozen anchor kinds. A
    `SESSION_DATE`/`OBSERVED_DATE` anchor stays an ISO date and a datetime
    is **refused**, so no midnight instant is ever fabricated.
  - `first_admissible_market_key()` from
    `causal_cut = max(sealed_at, analysis_bar_close_time)` — the **only**
    live admissibility threshold. The deprecated
    `first_admissible_close_time` is absent, asserted by test.
  - Frozen disposition vocabulary (`TRACKED_SIGNAL`, `NO_TRADE`,
    `ANALYSIS_UNAVAILABLE`, `SURFACE_NOT_TRACKABLE`,
    `PLAN_ALREADY_EXPIRED`) and the twelve-member event vocabulary. Legacy
    v1/v2 is absent from both, because A11 v0.1 never observes it.
  - **Three** source-of-truth stores with one additive migration
    `0006_a11b_forward_tracking` (revises `0005_us100_history_symbol`).
    `forward_signals` is directional-only, `OHLC`-only, `FORWARD_OBSERVED`
    only, `tracking_slot_key` UNIQUE, `expires_at > sealed_at`, and carries
    **no `dataset_hash`** column — its absence is the structural
    discriminator from historical identity.
    `forward_decision_opportunities` enforces that
    `disposition = 'TRACKED_SIGNAL'` holds exactly when
    `forward_signal_id` is set. `forward_outcome_events` is append-only with
    `UNIQUE(forward_signal_id, sequence)` and
    `UNIQUE(forward_signal_id, idempotency_key)`, and a CHECK that only
    `ACQUISITION_COVERAGE` may carry a `coverage_watermark` so a failed
    acquisition can never certify a gap.
  - `forward_signal_state` is **not** created (OQ-4).
- **Provider-free by structure, and one real defect found in doing so.**
  The first draft imported `app.cross_asset.runtime` to reuse a version
  string, which transitively pulled in the provider adapters and `httpx` —
  recreating the A10B6 Caveat R2 defect in brand-new code. The two analysis
  contract versions are therefore declared in `domain.py` with that
  rationale recorded, and a test pins them to the runtime values so they
  cannot drift silently while production code stays provider-free. A
  clean-subprocess boundary test proves the package reaches no HTTP client
  and no `historical_evaluation` module.
- **Scope held:** no resolver, lifecycle engine, session policy, provider
  call, acquisition job, runtime ingestion, API route, BFF, UI, metric,
  Signal Coverage, TP-vs-SL, Resolution Rate, state cache, A12 or A13 work,
  lower-timeframe disambiguation, or historical replay change. Asserted by a
  per-module scan that strips docstrings and comments, so prose explaining
  an absence cannot trip it and cannot excuse one either.
- **Tests:** 105 focused (identity 47, models 15, boundaries 14, persistence
  24, migration 5). Full engine suite **4,017 passed, 0 skipped** with a
  disposable Postgres attached — the 151 DB tests that normally skip were
  exercised. `ruff check .` clean, `git diff --check` clean. Migration
  upgrade **and** downgrade verified, with a round-trip proving only the
  three forward tables move and the accepted A5 History/Journal tables
  survive.
- **Two implementation bugs fixed during the slice**, both mine: a
  constraint name of 67 characters exceeded Postgres's 63-character
  identifier limit and broke the migration, and the first boundary tests
  scanned raw file text so they flagged the prose *explaining* why `httpx`
  is avoided. The first was renamed; the second now scans code with
  docstrings and comments stripped rather than weakening the assertion.
- **Untouched:** `historical_evaluation`, History/Journal semantics,
  strategy, router, risk, feature formulas, cross-asset runtime semantics,
  and all A10 sealed evidence. No A10 rerun and **zero provider requests**.
- **Protected research:** `R2C = LOCKED / DO NOT RUN`;
  `Phase 12B = LOCKED / DO NOT RUN`;
  `2025 MODEL PERFORMANCE = UNCONSUMED`;
  `2026 EXTERNAL HOLDOUT = UNTOUCHED`.

### D170 — A11B external-review hardening (P1-13..P1-19)

- **Decision:** close all seven findings from the external review of D169.
  **A11B stays `IMPLEMENTATION COMPLETE / REVIEW_PENDING` and is not
  self-accepted.** No scope was added: still identity and persistence only,
  on the same branch and the same PR #19.
- **P1-13 — decimal canonicalisation could round.** `canonical_decimal()`
  used `Decimal.normalize()`, which applies the active `decimal` context.
  Verified empirically: a 34-significant-digit price was silently rounded to
  28, violating "preserve exact numeric value -- never round". Rewritten to
  render the original object with positional `f` and strip only
  insignificant fractional zeros; `normalize()`, `quantize()` and unary plus
  are now absent, asserted by a source check. The global context was **not**
  raised, since that would be a workaround. Regressions cover 34- and
  50-digit values and prove identity stability at context precisions 9, 28
  and 50.
- **P1-14 — the stored causal key could violate P1-9.** The model and DB
  required only `>= analysis_bar_close_time`, so analysis close 10:00 with
  seal 10:06 and key 10:05 was storable -- admitting a bar whose interval
  began before the signal existed. Now `ForwardSignal` carries
  `timeframe_seconds` and **recomputes** the key, accepting only the exact
  derivation rather than any later timestamp, and the DB adds
  `first_admissible_market_key >= sealed_at` as defence in depth.
- **P1-15 — the trust boundary was bypassable.** `repository.py` took
  `dict[str, Any]`, so callers could store a well-shaped but unrelated
  64-hex id, a slot key unrelated to the decision slot, a geometry
  inconsistent with its level list, or an anchor value inconsistent with its
  bar open. Writes now take **validated models**, and the models recompute
  `forward_signal_id`, `tracking_slot_key`, `target_geometry`,
  `first_admissible_market_key`, `forward_opportunity_id` and the canonical
  `anchor_value` from the row's own fields. A caller-supplied digest is
  never trusted. Date anchors must have **both** bar timestamps NULL, so no
  midnight is manufactured. Negative tests cover each wrong-but-well-shaped
  id.
- **P1-16 — the source-of-truth tables were not append-only.** Direct
  `UPDATE`/`DELETE` was permitted on all three. Migration-owned functions
  and triggers now protect each table, following the accepted pattern in
  `0003_a5_history_journal.py`, with short identifiers well inside
  Postgres's 63-character limit. `TRUNCATE` remains available for test
  cleanup. Real-Postgres tests prove `UPDATE` and `DELETE` fail on all
  three, and a downgrade test proves all 6 triggers and 3 functions are
  removed cleanly and restored on re-upgrade.
- **P1-17 — the target-state vocabulary was unenforced.** `target_state`
  was a free `str` with no CHECK, so `WIN` or `CANCELLED` could enter the
  stream and corrupt A11C rebuild and later A12 aggregates. Added a local
  `ForwardTargetState` with exactly the six accepted values plus a DB CHECK.
  It is **declared, not imported**, so production forward code stays free of
  `historical_evaluation`; a **test-only** parity assertion pins it to
  `historical_evaluation.domain.TargetState`.
- **P1-18 — the frozen payload was optional.** `EVIDENCE_INGESTED` could be
  stored with no market key, OHLC, digest or provider, and
  `ACQUISITION_COVERAGE` with a NULL watermark -- rows that could not
  support the event-only rebuild invariant the contract promises. Both now
  require their full payload at model **and** DB level, with
  `requested_window_start <= requested_window_end`.
  `acquisition_request_id` stays optional per A11A's "when available", and
  `EVIDENCE_EVALUATED` only has to **reference** an already-admitted market
  key rather than duplicate the OHLC -- the smallest contract sufficient for
  rebuild.
- **P1-19A — target order was not canonical.** `target_geometry()`
  preserved caller order, so `2=110;1=105;3=115` and `1=105;2=110;3=115`
  minted different ids for one semantic geometry. Added
  `canonical_target_levels()`, which reorders to the frozen per-family order
  (crypto `1,2,3`; cross-asset `PRIMARY`) and refuses an unknown, duplicated
  or partial level set. Canonicalising was chosen over failing closed
  because it preserves retry idempotency. A permutation regression proves
  one geometry gives one identity.
- **P1-19B — the event sequence was not gapless.** `append_event()`
  accepted any positive integer, so `sequence=3` could be a signal's first
  event. The signal row is now locked `SELECT ... FOR UPDATE`, serialising
  writers per signal; inside the lock the next sequence is either allocated
  or the supplied one is checked to equal it exactly. The idempotency check
  runs **before** the sequence rule, so replaying an existing event stays a
  no-op rather than being refused for proposing a used number. Real-Postgres
  tests cover first-event-3 refused, 1-then-3 refused, 1-then-2 accepted,
  and two concurrency cases proving writers can neither duplicate nor skip a
  number.
- **Tests:** 169 focused (identity 47, hardening 57, persistence 29,
  boundaries 14, models 14, migration 6, concurrency 2). Full engine suite
  **4,081 passed, 0 skipped** with a disposable Postgres attached.
  `ruff check .` clean, `git diff --check` clean. Migration upgrades and
  downgrades cleanly with the accepted History/Journal tables preserved.
- **Seven existing tests were rewritten rather than relaxed.** After P1-15
  they built records from hand-written dictionaries that validation now
  correctly refuses; they were moved onto shared factories that construct
  valid records so each negative test perturbs exactly one field. That the
  old tests broke is the hardening working.
- **Scope unchanged:** the provider-import decision stands (two locally
  declared contract versions plus the parity test); the standalone A10B6
  Caveat R2 refactor was **not** performed here. No resolver, lifecycle
  logic, session logic, acquisition, ingestion, API, UI, metrics or
  scheduler. `historical_evaluation`, History/Journal semantics, strategy,
  router, risk, feature formulas and cross-asset runtime semantics are
  untouched. No A10 rerun, **zero provider requests**, no protected research
  access.

### D171 — A11B final implementation-consistency hardening (P1-20..P1-24)

- **Decision:** close the five remaining persistence/identity invariants
  from the second external review of A11B. **A11B stays
  `IMPLEMENTATION COMPLETE / REVIEW_PENDING` and is not self-accepted.**
  P1-13..P1-19 were verified closed and are untouched. No scope was added:
  still identity and persistence only, on the same branch and PR #19.
- **P1-20 — the bar duration was caller-controlled.** D170 added a
  `timeframe_seconds` field so the model could recompute the causal key, but
  accepted it independently of `timeframe`. `timeframe="M5"` with
  `timeframe_seconds=600` was internally consistent to the model and
  semantically wrong: with analysis close 10:10 and seal 10:11 it derived
  10:20 where canonical M5 admits 10:15. Worse, the duration is **not**
  hashed into `forward_signal_id`, so one signal identity could carry two
  different causal-key derivations — which breaks retry determinism and
  P1-9 causality — and A11A §7.1 never declared such a column. The
  parameter, the model field and the column are all **removed**;
  `first_admissible_market_key()` now takes `timeframe` and derives the
  duration through a new `timeframe_seconds()` helper reading
  `TIMEFRAME_SECONDS_V2` — the same accepted v2/v3 mapping
  `app.cross_asset.domain.interval_seconds` reads, so there is no second
  source of truth for bar length. Importing `app.trading_modes.domain`
  reaches no provider adapter and therefore no HTTP client, unlike
  `app.cross_asset.runtime`, so the Caveat R2 boundary is preserved and the
  constant was reused rather than redeclared. A regression proves the
  600-second reading is unrequestable at every layer, and the migrated table
  has no such column.
- **P1-21 — the frozen tracked-surface matrix was not enforced.**
  `ForwardSignal` checked only `direction` and `data_shape`, so a
  `CROSS_ASSET` signal on date-keyed `D1`, a cross-asset plan carrying
  crypto's `1/2/3`, a crypto plan carrying `PRIMARY`, and a surface paired
  with the other surface's analysis contract or asset family were all
  constructible — each forbidden by A11A §1.4, and each would force a
  resolver to invent a verdict the surface cannot support. Added
  `TRACKED_SURFACE_MATRIX` (§1.4 transcribed, **not** a new matrix) and
  `require_tracked_surface()`, enforced in the model, plus a DB CHECK
  `ck_forward_signals_tracked_surface_matrix`. The canonical
  `target_geometry` ordering from P1-19A is what makes the level set
  checkable in SQL as a pattern.
- **P1-22 — an opportunity's signal link could be semantically wrong.** The
  FK proved the referenced signal existed, not that it was **this
  decision's**: a BTC opportunity pointing at a valid ETH signal satisfied
  it, which would corrupt the durable relationship A12 later reads to
  attribute an outcome back to the decision population. Two fixes. First,
  `surface_anchor_rule()` freezes the surface-anchor matrix — crypto and
  intraday cross-asset OHLC are `BAR_OPEN_UTC`, date-keyed `D1` is
  `SESSION_DATE`, `DAILY_REFERENCE` is `OBSERVED_DATE`, and the latter two
  are never trackable — so `SURFACE_NOT_TRACKABLE` can no longer be emitted
  for a trackable cell and `TRACKED_SIGNAL` requires a `BAR_OPEN_UTC`
  trackable one. Second, `record_opportunity()` now fetches the referenced
  signal and **fails closed** unless all sixteen shared immutable facts
  agree and the signal's `tracking_slot_key` equals the opportunity's
  decision slot. Checked against the stored row, before the insert, so a
  mismatched link is never durable. Validating only the anchor *rendering*
  previously left the **choice** of anchor to the caller.
- **P1-23 — source-of-truth events could still be semantically empty.**
  P1-18 hardened the two richest payloads and left the rest: a
  `TARGET_RESOLVED` with no level and no state, a `STATE_CHANGED` with no
  state, a `GAP_RECORDED`/`EVIDENCE_UNAVAILABLE`/`SESSION_UNVERIFIED` with
  no market key, an `EVIDENCE_CONFLICT` with no digest. None can reproduce
  the event-only rebuild invariant — a replay would have to guess which
  target resolved or where the gap was. Each now requires its minimum
  payload at model **and** DB level, and `TARGET_RESOLVED` must carry a
  **terminal** state: `OPEN` is a live state, so resolving to it would
  record a resolution that did not happen. The SQL `IS NOT NULL` in that
  CHECK is load-bearing — `x IN (...)` evaluates to NULL rather than FALSE
  for a NULL `x`, and a CHECK passes on NULL. `WAITING` remains ephemeral
  and unpersisted; no resolver, transition engine or lower-timeframe logic
  was added, and gap certification stays A11C's.
- **P1-24 — a version stamp could contradict its digest.**
  `forward_signal_id()` always hashes under `forward-signal-v0.1` and
  `forward_opportunity_id()` under `forward-opportunity-v0.1`, but the rows
  accepted an arbitrary stamp — a record whose digest was produced by one
  algorithm while its metadata claimed another, so a later reader deciding
  how to verify it would choose the wrong rule. Exact equality is now
  enforced at model and DB level. **Neither version was bumped.**
- **Tests:** 242 focused forward-tracking tests (up from 169), including a
  new `test_final_hardening.py` and the matching real-Postgres proofs in
  `test_persistence.py`. Full engine suite **4,154 passed, 0 skipped** with
  a disposable Postgres attached. `ruff check .` clean, `git diff --check`
  clean. The migration upgrades, downgrades and re-upgrades cleanly; all six
  append-only triggers and three functions disappear on downgrade and are
  restored, and the accepted History/Journal tables are preserved
  throughout.
- **Three existing tests were adapted rather than relaxed.** Two enumerated
  the frozen disposition and event vocabularies with empty rows, and one
  built a `DAILY_REFERENCE` opportunity on the crypto surface. All three now
  record those cases where they actually occur, with the payload a replay
  needs. The vocabularies are unchanged; only dishonest rows are gone.
  `ForwardTrackingError` also became a `ValueError` subclass, so a refusal
  raised by an identity helper inside a model validator is collected as a
  validation error instead of escaping the constructor as an unrelated type.
- **Scope unchanged:** exact decimal canonicalisation, append-only triggers,
  the local `ForwardTargetState` with its test-only A10 parity pin, the
  provider-free import boundary, the locally declared analysis contract
  versions with their parity tests, the gapless sequence lock, the
  three-table architecture and the absence of `forward_signal_state` all
  stand. The standalone A10B6 Caveat R2 refactor was **not** performed here;
  it remains recommended before A12 and is not an A11B prerequisite. No
  resolver, lifecycle engine, session policy, provider call, acquisition,
  ingestion, API, BFF, UI, metric, scheduler, A10 replay or protected
  research access was added. **A11 = ACTIVE / NOT COMPLETE;
  A11C/A11D/A11E = NOT STARTED; A12/A13 = LOCKED / FUTURE.** Zero provider
  requests; the A10 sealed report remains byte-identical at
  `6c362468c130a0d4201b9fc8717b5b5f1b07e531131e795ef9ef5c091d912a8c`.

### D172 — A11B external acceptance: forward identity + persistence core

- **Decision:** record the external acceptance of A11B against the exact
  reviewed implementation. **A11B = `COMPLETE / ACCEPTED`.** The verdict was
  **PASS WITH DOCUMENTATION FIX**, `P0 = 0 / P1 = 0 / P2 = 1`, with
  P1-13..P1-24 verified closed and no remaining runtime, identity,
  persistence, migration or concurrency finding. This decision changes
  **documentation and status only** — no executable, test or migration file
  was touched.
- **Accepted implementation head:**
  `00df9e9b1a3f9e52756b1fd1ebebc234164aa738` (base
  `5b3c4465ab26e5685305dcc888575667fa1c7539`).
- **Acceptance gate:** CI run **39627738317**, completed / success —
  `engine` success (**4,154 passed, 32 warnings, 0 skipped**), `web`
  success, Vercel engine and web both success.
- **What this acceptance covers.** Identity and persistence only: the
  `FORWARD_OBSERVED` ownership boundary; the `forward-signal-v0.1` and
  `forward-opportunity-v0.1` identities; exact context-independent decimal
  canonicalisation; canonical target geometry; source-native opportunity
  anchors; the frozen trackable-surface matrix; the canonical
  timeframe-derived causal cut; the per-surface version adapter; the three
  source-of-truth stores; immutable/append-only database protection; the
  validated identity trust boundary; tracked opportunity-to-signal
  integrity; the frozen `TargetState` and event vocabularies; the durable
  evidence and acquisition-coverage payloads; gapless event sequencing under
  concurrency; migration upgrade/downgrade/re-upgrade integrity; and the
  provider-free, historical-free production import boundary.
- **What this acceptance does NOT cover.** Outcome resolver correctness,
  lifecycle transition semantics, session policy implementation, provider
  acquisition, runtime ingestion, controlled live forward evidence,
  analytics, Signal Coverage, TP-vs-SL, Resolution Rate, UI, scheduler or
  production operations, profitability, and live predictive accuracy. Those
  remain later slices, and nothing here authorizes them.
- **P2 — canonical status documentation was stale.** The implementation was
  ready for acceptance while the status surfaces still carried pre-A11B
  claims. Corrected:
  - `docs/ROADMAP.md` — the A11 row said "Not yet implemented.", credited
    A11B with only 105 focused tests, and asserted "No runtime code,
    migration, job, API, UI or provider request exists for A11." All three
    were false after D169/D170/D171. The row now records
    `app/forward_tracking/`, migration `0006_a11b_forward_tracking`, the
    three stores, 242 focused tests and the 4,154-passed suite, and keeps
    the genuinely absent items explicit: no resolver, lifecycle transition
    engine, forward session implementation, acquisition or provider
    execution, runtime ingestion, API, UI, analytics/metrics or scheduler. A
    second ROADMAP bullet still called A11 `LOCKED / FUTURE`; it is now
    `ACTIVE / NOT COMPLETE` with the per-slice status.
  - `docs/A11_FORWARD_SIGNAL_LIFECYCLE_DESIGN.md` — the status header said
    `A11B = NOT STARTED / NEXT`. Only the **status pointer** was updated;
    the frozen contract body is unchanged, with an added note that its
    "not implemented" statements describe the design-freeze moment rather
    than today.
  - `CURRENT_PHASE.md` and `README.md` — the A11A paragraph's "no runtime
    code, migration, job, API, UI or provider request exists" and
    "**A11B = `NOT STARTED / NEXT`**" read as present-day claims; both are
    now explicitly what was true **at D168**, with the current status stated
    alongside. The headline summary said A11B was "complete and under
    review". A ledger bullet still called A11 `LOCKED / FUTURE`. A malformed
    `D171**` bold span from the D171 edit was repaired.
  - The clearly-marked historical D129-D132 account's "A11–A14 remain
    LOCKED / FUTURE" was **preserved**: it is explicitly labelled as the
    lineage as it stood at each decision point.
- **Review lineage preserved:** D168 design acceptance, D169 implementation,
  D170 hardening P1-13..P1-19, D171 final hardening P1-20..P1-24, D172 this
  external acceptance.
- **Resulting status.** A10 = `COMPLETE / ACCEPTED` (D167). A11A =
  `COMPLETE / ACCEPTED` (D168). A11B = `COMPLETE / ACCEPTED` (D172). A11C =
  `NOT STARTED / NEXT`. A11D and A11E = `NOT STARTED`. A11 = `ACTIVE / NOT
  COMPLETE` — **not** marked complete. A12 and A13 remain `LOCKED /
  FUTURE` — **not** unlocked. A11C implementation was not started in this
  commit, and PR #19 remains open and unmerged pending merge authorization.
- **Zero executable diff:** `git diff` against the accepted head over
  `services/engine/app`, `services/engine/scripts`, `services/engine/tests`,
  `services/engine/research`, `services/engine/alembic` and `apps/web` is
  empty. Zero provider requests. The A10 sealed report remains byte-identical
  at `6c362468c130a0d4201b9fc8717b5b5f1b07e531131e795ef9ef5c091d912a8c`.

### D173 — A11C pure resolver + lifecycle + forward session semantics

- **Decision:** implement the accepted A11C slice —
  `forward-outcome-policy-v0.1`, the frozen lifecycle graph and
  `forward-session-policy-v0.1` — as pure functions over the A11B
  foundation. **A11C = `IMPLEMENTATION COMPLETE / REVIEW_PENDING`, not
  self-accepted.** A11A (D168) and A11B (D172) are unchanged; **no
  migration and no schema change was required**, which is itself part of the
  proof that the three-store architecture was right.
- **Files:** `app/forward_tracking/{resolver,lifecycle,policy}.py`, the new
  provider-neutral `app/market_sessions.py`, and six test modules.
- **`forward-session-policy-v0.1` (§6.4a, OQ-2).** A11 does **not** reuse
  `historical_session_expectation()` as the forward authority: it is backed
  by `_NYSE_HOLIDAYS_2022_2024`, calendars frozen to the A10 window, and a
  2022-2024 calendar cannot define a 2026 session. The forward policy knows
  only universal weekend closures and whatever `VerifiedCalendarState` is
  explicitly supplied; everything else is `UNVERIFIED_SESSION_POLICY`, which
  **fails closed** — it blocks progression like a gap but is never a gap,
  and never a closure. Crypto stays 24/7.
  **OQ-2's narrow extraction was taken, as a pure move.** `SessionFamily`,
  `SessionExpectation`, `VerifiedCalendarState` and `classify_session_time()`
  moved verbatim to `app.market_sessions`; `historical_evaluation.sessions`
  re-exports them and keeps its own wrapper, its frozen calendars and
  `a10-cross-asset-session-policy-v0.2` untouched. All 955 A10 tests stay
  green, and a boundary test asserts the objects are **identical**, not
  copies free to drift. The extraction was needed because forward production
  code may not import `historical_evaluation`, and re-declaring the
  classifier would have left two copies of subtle logic.
- **Causal admissibility (P1-9).** `first_admissible_market_key` is the only
  threshold; `first_admissible_close_time` does not exist. A bar is
  admissible iff `open_time >= first_admissible_market_key`, it is closed,
  and `close_time <= reference_time` — open-vs-open for the cut,
  close-vs-reference for closedness, never mixed, and never sliced.
  Regressions: sealed 10:02 rejects the straddling 10:00-10:05 M5 bar;
  sealed exactly 10:05:00 admits 10:05-10:10; sealed 10:05:00.001 makes
  10:10 the first admissible open; and a pre-cut bar carrying **both**
  barriers leaves every target `OPEN`.
- **Market-time order, never arrival order (P1-3).** Evaluation walks the
  exact UTC bar clock; `sequence` is arrival order for audit only. The frozen
  counterexample is a regression: SL at market key 10:05 and TP at 10:10
  with the TP bar handed to the resolver **first** still resolves `SL_HIT`,
  and feeding the same two bars in either order gives an identical snapshot.
- **Base timeframe only (P1-11).** One admissible own-timeframe bar holding
  both barriers resolves `AMBIGUOUS`. No finer timeframe is fetched or
  inferred, and a boundary test asserts the resolver's code contains no
  lower-timeframe path at all. `historical-outcome-policy-v0.2` is **not**
  modified; its sealed corpus genuinely supported finest-first
  disambiguation and forward has no such corpus.
- **Three-way absence (P1-7).** `WAITING / NOT_DUE` emits nothing and is
  **recomputed** from the supplied `reference_time` — proven by rebuilding
  one event stream under two clocks and getting two different answers.
  `EVIDENCE_UNAVAILABLE` blocks as uncertainty. `GAP_RECORDED` requires a
  coverage watermark proving coverage **beyond** the key; a watermark merely
  reaching the key does not certify it, and a failed acquisition carries no
  watermark, so a provider outage can never become a market gap or a loss.
- **Gap blocking and resumption.** A later bar past an unresolved key is
  `EVIDENCE_INGESTED` and **not** `EVIDENCE_EVALUATED`; when the missing key
  fills, the gap clears and evaluation resumes chronologically, and an
  earlier barrier still wins. Duplicate evidence for one key is idempotent —
  including a rescaled restatement, because the canonical decimal rendering
  is reused — while a differing digest raises `EVIDENCE_CONFLICT` and fails
  closed. Neither copy is chosen, averaged or overwritten.
- **Expiry vs insufficient data (§6.5c).** A wall clock past `expires_at`
  can never produce `EXPIRED`: that requires no open gap **and** progression
  past every key whose bar closes within the horizon. Otherwise the answer
  is `INSUFFICIENT_DATA`, including after a certified gap. The
  `PARTIALLY_RESOLVED → INSUFFICIENT_DATA` edge (P1-4) is exercised: TP1
  stays `TP_HIT` while TP2/TP3 become `INSUFFICIENT_DATA`.
- **Event-only rebuild.** `rebuild()` reproduces target states, the lifecycle
  state, first-touch ordering, `EVIDENCE_UNAVAILABLE`, certified gaps,
  `SESSION_UNVERIFIED` and the expected-next pointer from the stream alone,
  with no provider and no candle source. Expected market closures are
  re-derived from the provider-neutral policy, since a closure records no
  event. `forward_signal_state` is still **not** created — OQ-4 stays
  deferred, and the rebuild is what makes that safe.
- **Three defects were found by the tests and fixed, not papered over.**
  (1) The resolver transitioned `SEALED → RESOLVED`, which the frozen graph
  does not contain; it now routes through `ACTIVE` and records **both** real
  transitions. (2) A filled gap never cleared, so a resolvable signal
  stalled forever. (3) `derive_lifecycle_state` counted the expiry fallback
  as a resolution, reporting `RESOLVED` for a plan whose evidence had simply
  run out — now only `TP_HIT`/`SL_HIT`/`AMBIGUOUS` count as decided.
- **One implementation decision worth review.** §4.4 freezes the event
  idempotency key as a digest of `(forward_signal_id, target_level,
  event_type, evidence_candle_close_time)`. That tuple cannot distinguish
  the two legitimate `STATE_CHANGED` rows one bar produces when the first
  admissible bar both activates and resolves a signal, so `STATE_CHANGED`
  additionally keys on the lifecycle state entered — a value already on the
  row. Evidence events keep the frozen tuple exactly. The alternative was to
  hide one genuine transition. Row ids are `uuid5` of the key rather than
  random, so a retry regenerates byte-identical events (asserted).
- **Tests:** 343 focused forward-tracking tests (up from 242) — resolver 21,
  gaps/sessions 24, lifecycle 30, rebuild 13, A11C persistence 4, plus the
  A11B set and six new boundary proofs. Full engine suite **4,255 passed, 0
  skipped** with a disposable Postgres attached. `ruff check .` clean,
  `git diff --check` clean. The A11B boundary test's forbidden-token list
  dropped `def resolve`, which A11C now legitimately owns, and gained
  `lower_evidence`/`finer_timeframe`/`def fetch`/`def acquire`.
- **Scope:** no provider or network call, no acquisition, no runtime
  ingestion, no route, scheduler, worker, API, BFF, UI, metric, Signal
  Coverage, TP-vs-SL, Resolution Rate, PnL or profitability. No strategy,
  risk, feature, router or analysis semantics changed; no historical replay
  behaviour changed; no A10 rerun; no protected 2025 research or 2026
  holdout access. The A10 sealed report remains byte-identical at
  `6c362468c130a0d4201b9fc8717b5b5f1b07e531131e795ef9ef5c091d912a8c`.
- **Status:** A11A = `COMPLETE / ACCEPTED` (D168); A11B = `COMPLETE /
  ACCEPTED` (D172); **A11C = `IMPLEMENTATION COMPLETE / REVIEW_PENDING`**;
  A11D stays `NOT STARTED` and is **not** authorized until A11C is
  externally accepted; A11E `NOT STARTED`; A11 = `ACTIVE / NOT COMPLETE`;
  A12 and A13 remain `LOCKED / FUTURE`.

### D174 — A11C external-review hardening (P1-25..P1-30, P2)

- **Decision:** close all six P1 findings plus the P2 contract reconciliation
  from the external review of D173. **A11C stays `IMPLEMENTATION COMPLETE /
  REVIEW_PENDING` and is not self-accepted.** Same branch, same PR #20. No
  migration or schema change; **no identity or policy version bumped.**
- **P1-25 — crypto `D1` was trackable but its key could not be classified.**
  §1.4 accepts *any* crypto timeframe, so A11B seals crypto `D1`, whose
  `first_admissible_market_key` is an aware-UTC bar open. The extracted
  generic `validate_session_key()` keys `D1` by `date`, so the first due
  `D1` key would have raised "D1 session keys must be dates". That rule is
  right for cross-asset (P1-2: no midnight may be invented for a date-keyed
  surface) and wrong for Binance's real daily candle.
  `forward_session_expectation()` now classifies `CRYPTO_24_7` against its
  own canonical UTC grid for every accepted timeframe including `D1`,
  without routing it through the date-keyed validation. **The cross-asset
  rule was not weakened** and `app/market_sessions.py` and A10 are
  untouched. Regressions: a crypto `D1` bar resolves; a future `D1` key is
  `WAITING` with no event; a due one with no proof is
  `EVIDENCE_UNAVAILABLE`; durable coverage certifies a `D1` gap; an off-grid
  `D1` key is still refused; cross-asset `D1` is still refused from forward
  tracking at both the policy and the A11B model.
- **P1-26 — a certified gap was not backed by durable coverage.** `resolve()`
  took `coverage_watermark: datetime | None`, so a bare in-memory instant
  could manufacture `GAP_RECORDED` with no `ACQUISITION_COVERAGE` event, no
  provider, no requested series and nothing for a rebuild to reproduce.
  That path is **removed**. Certification now consumes durable
  `ACQUISITION_COVERAGE` events validated for `forward_signal_id`,
  `event_type`, `requested_timeframe == signal.timeframe`,
  `requested_window_start <= key`, `coverage_watermark > key` and the
  provider stamps. The snapshot carries `coverage_watermarks`, so a rebuild
  shows the justification, not merely the gap.
  **One ambiguity was documented rather than invented, as instructed.**
  §7.2b calls `requested_window_start`/`requested_window_end` only "the
  bounded request scope" and never freezes whether the end is an inclusive
  market key, an exclusive bound or a close time; A11B constrains only
  `start <= end`. A11C therefore **does not consult the end bound at all**
  and takes the upper side from the watermark, which §7.2b does define. The
  rule is strictly conservative, and §7.2b now records the ambiguity and
  states that external review must freeze the convention before any rule
  uses the end bound.
- **P1-27 — resumption was not actually incremental.** `resolve()` always
  started from `_initial_progress`, so it could not continue a persisted
  lifecycle, and the old "gap fills" test passed both bars in one
  invocation — which, because the batch is ingested before evaluation,
  never exercised the real two-call sequence. Worse, `rebuild()` set
  `open_gap_at` from a past `EVIDENCE_UNAVAILABLE`/`GAP_RECORDED`/
  `SESSION_UNVERIFIED` and never cleared it when the key later arrived, so a
  durable stream could stay blocked forever. `resolve()` now takes
  `prior_events` and rehydrates the already-ingested bars **from their own
  frozen `EVIDENCE_INGESTED` payloads**, the coverage facts, the audit
  history, the seen idempotency keys and the next `sequence`; the
  caller-controlled `start_sequence` is gone. The chain is re-walked from
  `first_admissible_market_key` and every re-derived event deduplicates, so
  returns are **delta only**, a stale blocker clears itself, and
  **`rebuild()` is literally `resolve()` with no new bars** — the rebuild
  reproducing the live snapshot is structural rather than two
  implementations agreeing by inspection. Proven against real Postgres: call
  1 leaves K0 overdue and K1 ingested-unevaluated, call 2 is handed only K0
  and evaluates K0 then K1 without K1 being re-supplied, the audit
  `EVIDENCE_UNAVAILABLE` survives, the stored sequence stays gapless, and
  the combined stream rebuilds to the exact live snapshot.
- **P1-28 — `EVIDENCE_CONFLICT` was emitted then lost.** The resolver raised
  after `builder.emit(...)`, so a frozen source-of-truth event never reached
  the caller and an event-only rebuild could not reproduce the blocked
  condition. "Fail closed" does not mean "lose the event": the conflict is
  now returned for persistence, neither copy is evaluated, chosen, averaged
  or overwritten, the key blocks progression via a derived `conflict_keys`
  collection (no `forward_signal_state`), and an unresolved conflict at
  expiry is `INSUFFICIENT_DATA`, never `EXPIRED`. A real-Postgres test
  proves the row is durable and that the blocked condition rebuilds from the
  stream alone.
- **P1-29 — the evidence trust boundary was incomplete.** Timestamps were
  only checked as aware, so an `+05:30` instant would have shifted every
  market key off the canonical grid; `close_time` was unchecked, so an `M5`
  plan could evaluate a malformed one-minute bar sharing its open key — a
  barrier decided by a twelfth of the interval it claimed; and
  `canonical_digest` was taken on trust, so two different payloads could
  share one digest and be mistaken for an idempotent duplicate. Now: exact
  UTC for `market_key`, `close_time`, `provider_as_of` and `reference_time`;
  `close_time == market_key + interval(signal.timeframe)`; `market_key` on
  the canonical grid; finite, internally valid OHLC; and the digest
  **derived** from the frozen payload, with a supplied value accepted only
  if it matches. Scale-equivalent decimals still give one digest.
- **P1-30 — a partial own-timeframe horizon could be falsely `EXPIRED`.** The
  old rule accepted "the next owed bar closes after expiry", which is not
  sufficient: if `expires_at` falls strictly inside an own-timeframe bar,
  the interval from that bar's open to expiry contains unresolved market
  activity, and v0.1 forbids partial-bar slicing, finer-timeframe
  resolution and tick reconstruction — so "no full bar closed before expiry"
  does not prove TP/SL was never touched. The accepted runtime case is real:
  crypto `SCALPING` has a 3h horizon and `H4` is a 4h bar, so a signal can
  expire before its first admissible bar ever closes. **Frozen for v0.1:**
  `EXPIRED` requires `expires_at` to land exactly on the signal's own
  canonical bar grid, every owed key behind the pointer, and nothing
  blocking; anything else is `INSUFFICIENT_DATA`. Regressions cover
  `SCALPING`+`H4` (with and without the straddling bar present), a `D1`
  plan with a shorter style horizon, a grid-aligned expiry with full
  coverage, and a gap inside an otherwise grid-aligned horizon. **No
  lower-timeframe path was added.**
- **P2 — `STATE_CHANGED` idempotency reconciled in the contract.** §4.4's
  four-tuple cannot distinguish `SEALED → ACTIVE` from `ACTIVE → RESOLVED`
  when both occur on one candle close, which §4.2 makes routine. New §4.4a
  freezes the split: evidence and outcome events keep the four-tuple
  unchanged; `STATE_CHANGED` additionally binds the lifecycle state entered
  — already a column, so nothing new is stored — and no genuine transition
  may be dropped. A new §19 records this and all six P1 corrections.
  **No version was bumped**, and this was a judgement, not an assumption:
  A11A revisions 2–5 corrected the contract across P1-1..P1-12
  **pre-acceptance** without bumping any identity, A11C is likewise not yet
  accepted, and no persisted value or digest preimage outside
  `STATE_CHANGED` changes.
- **Stale status wording** in `README.md` and `CURRENT_PHASE.md` still said
  `A11C = NOT STARTED / NEXT` inside the A11B paragraph; corrected to
  `IMPLEMENTATION COMPLETE / REVIEW_PENDING`.
- **Tests:** 382 focused forward-tracking tests (up from 343), including a
  new `test_a11c_hardening.py` (33) and four new real-Postgres proofs. A10
  historical suite **955 passed** — the OQ-2 extraction and A10's wrapper,
  calendars and version are untouched. `ruff check .` clean, `git diff
  --check` clean.
- **Accepted work preserved:** the P1-9 causal cut, market-time ordering,
  own-timeframe ambiguity, target independence, the frozen lifecycle
  vocabulary, `PARTIALLY_RESOLVED → INSUFFICIENT_DATA`, the OQ-2
  provider-neutral extraction, A10's historical wrapper/calendars/version,
  no provider or network import, no `historical_evaluation` import from
  production forward code, no lower-timeframe fetch, no metrics, no
  migration. The A10B6 Caveat R2 cleanup was **not** performed here.
- **Scope:** no provider acquisition, runtime route, scheduler, worker,
  API, BFF, UI, metric, A12, A13, A11D, A11E, A10 replay or protected
  research access. Zero provider requests. The A10 sealed report remains
  byte-identical at
  `6c362468c130a0d4201b9fc8717b5b5f1b07e531131e795ef9ef5c091d912a8c`.
- **Status unchanged:** A11A = `COMPLETE / ACCEPTED` (D168); A11B =
  `COMPLETE / ACCEPTED` (D172); **A11C = `IMPLEMENTATION COMPLETE /
  REVIEW_PENDING`**; A11D **not authorized** until A11C is externally
  accepted; A11E `NOT STARTED`; A11 = `ACTIVE / NOT COMPLETE`; A12 and A13
  `LOCKED / FUTURE`.

### D175 — A11C final hardening (P1-31..P1-35 + conflict provenance)

- **Decision:** close the five remaining invariants and the audit-quality
  issue from the external re-review of D174. **A11C stays `IMPLEMENTATION
  COMPLETE / REVIEW_PENDING` and is not self-accepted.** Same branch, same
  PR #20. No migration or schema change; **no identity or policy version
  bumped** — no persisted digest preimage changes, and
  `requested_window_end` gains a frozen *meaning* rather than a new
  representation.
- **P1-31 — session semantics were caller-controlled.** `resolve()` and
  `rebuild()` took `session_family` without checking it against the sealed
  signal, so a crypto M5 plan could be handed `OTC_WEEKDAY` and a missing
  Saturday bar would be read as an expected market closure even though
  crypto is 24/7 — silently altering expected-next progression, gap
  classification, session uncertainty, expiry completeness and the final
  lifecycle verdict, and letting one signal and one event stream rebuild two
  different ways. The argument is **removed**; `session_family_for_signal()`
  derives it from the sealed surface and asset family: `CRYPTO_V3`/`CRYPTO`
  → `CRYPTO_24_7`; `FOREX`/`METAL`/`ENERGY` → `OTC_WEEKDAY`; `INDEX` →
  `CASH_INDEX_EXCHANGE`. Provider-neutral; `VerifiedCalendarState` remains
  an explicit input where a weekday answer is genuinely needed. §6.4a
  records the mapping.
- **P1-32 — there was no upper causal boundary.** Bars were evaluated before
  `_apply_expiry`, so a bar with `open_time < expires_at < close_time`, or
  one opening at or after expiry, could decide TP/SL. P1-30 had fixed the
  terminal *classification* while leaving that path open. v0.1 forbids
  slicing, lower-timeframe inference and tick reconstruction, so a touch
  inside such a bar is undatable — the accepted case being crypto
  `SCALPING`'s 3h horizon on a 4h `H4` bar. **Frozen:** a bar may be
  evaluated only if `close_time <= signal.expires_at`, in addition to the
  P1-9 lower cut and closedness. It may still be ingested and audited but
  produces no `EVIDENCE_EVALUATED`, `TARGET_RESOLVED` or `STOP_HIT`. The
  boundary is inclusive on the close side, so the last bar whose
  `close_time == expires_at` is eligible, while a bar opening exactly at
  `expires_at` never is. Regressions cover TP-only, SL-only and both-barrier
  straddling bars. The P1-30 completeness rule and this one agree rather
  than one patching the other: a plan expiring mid-bar now stops with the
  pointer on that bar, so `complete` is already false.
- **P1-33 — `rebuild()` invented durable state.** It was literally
  `resolve(prior_events=events).snapshot` with the delta discarded, so
  advancing the clock fabricated exactly the states that are supposed to be
  persisted: a stream ending with `K1` merely not due would, replayed later,
  report an `EVIDENCE_UNAVAILABLE` no event backed. Replay and continuation
  are now separated. A rebuild runs in `replay_only` mode: emission is the
  gate, every state mutation happens *after* its event is admitted, and an
  event the stream does not contain halts the walk via a private
  `_StreamExhausted` — so the derived state stops exactly where the durable
  record does. Only `WAITING / NOT_DUE` and expected market closures are
  recomputed from the clock, because neither is ever persisted. `resolve()`
  remains the only function that advances the clock and it returns the delta
  for the caller to persist. Proven for both uncertainty and expiry, and
  against real Postgres.
- **P1-34 — restored evidence skipped the trust boundary.**
  `_require_own_timeframe` ran on `new_bars` but not on bars rebuilt from
  `EVIDENCE_INGESTED`, and `ForwardEvidenceBar` cannot know the signal's
  timeframe — so a stored row for an M5 signal with `close_time = key + 1
  minute` passed construction and became evaluable on rebuild or
  continuation. The accepted event shape does not forbid that relationship
  by itself. The same boundary now runs on every reconstructed bar, and two
  stored `EVIDENCE_INGESTED` rows for one market key with **different**
  canonical digests fail closed rather than one silently overwriting the
  other — picking a winner is exactly what the contract refuses to do.
  Same-key same-digest stays idempotent.
- **P1-35 — the coverage window is now frozen, and D174's reasoning was
  wrong.** External review resolved the ambiguity D174 documented:
  `requested_window_start` and `requested_window_end` are the **first and
  last canonical bar-open keys requested, both inclusive** — normalized
  VSignal facts, not raw provider HTTP parameter semantics, with A11D
  translating each provider's own convention into this representation. A
  coverage event is internally usable only if
  `start <= watermark <= end` with all three on the signal's canonical grid,
  and a missing key `k` is certified only if `start <= k <= end` and
  `watermark > k`. **D174's claim that ignoring the end bound was "strictly
  conservative" was false** for an internally inconsistent row:
  `start = end = K0` with `watermark = K2` would have certified `K1`, a key
  the request never claimed to cover. Such a row is now refused in full at
  the resolver boundary. §7.2b is corrected. No migration: A11B's stored
  shape is unchanged and admission fails closed.
- **Conflict provenance.** `EVIDENCE_CONFLICT` carried
  `stored.canonical_digest`, which the same key's `EVIDENCE_INGESTED` row
  already holds — so the audit stream announced a conflict while showing
  only the original. It now carries the **incoming** digest; the stored one
  stays recoverable from the earlier row, and the conflicting copy is still
  neither admitted nor evaluated. A Postgres regression asserts the two
  stored digests differ.
- **Tests:** 415 focused forward-tracking tests (up from 382), including a
  new `test_a11c_final_hardening.py` (28), three new real-Postgres proofs
  and two new boundary proofs. A10 historical suite **955 passed** — the
  OQ-2 extraction and A10's wrapper, calendars and version remain
  untouched. Full engine suite **4,327 passed, 0 skipped** with a disposable
  Postgres attached. `ruff check .` clean, `git diff --check` clean.
- **Two existing expectations were corrected, not relaxed.** One asserted a
  straddling H4 bar *was* evaluated, which P1-32 now correctly forbids; one
  built a coverage window off the canonical grid, which P1-35 now correctly
  refuses. Both were written before the rules they violate.
- **Accepted work preserved:** P1-25 crypto D1, P1-26 durable coverage,
  P1-27 incremental continuation, P1-28 durable conflict blocking, P1-29 the
  UTC/digest/grid trust boundary, P1-30 partial-horizon
  `INSUFFICIENT_DATA`, the P1-9 lower causal cut, market-time ordering,
  own-timeframe ambiguity, target independence, the lifecycle vocabulary,
  `PARTIALLY_RESOLVED → INSUFFICIENT_DATA`, the OQ-2 provider-neutral
  extraction, A10's wrapper/calendars/version, the §4.4a `STATE_CHANGED`
  discriminator, no provider or network import, no `historical_evaluation`
  import from production forward code, no lower-timeframe fetch, no metrics.
  The A10B6 Caveat R2 cleanup was **not** performed here.
- **Scope:** no provider acquisition, runtime route, scheduler, worker, API,
  BFF, UI, metric, A12, A13, A11D, A11E, A10 replay or protected research
  access. Zero provider requests. The A10 sealed report remains
  byte-identical at
  `6c362468c130a0d4201b9fc8717b5b5f1b07e531131e795ef9ef5c091d912a8c`.
- **Status unchanged:** A11A = `COMPLETE / ACCEPTED` (D168); A11B =
  `COMPLETE / ACCEPTED` (D172); **A11C = `IMPLEMENTATION COMPLETE /
  REVIEW_PENDING`**; A11D **not authorized** until A11C is externally
  accepted; A11E `NOT STARTED`; A11 = `ACTIVE / NOT COMPLETE`; A12 and A13
  `LOCKED / FUTURE`.

### D176 — A11C acceptance hardening (P1-36..P1-38 + stale docs)

- **Decision:** close the three remaining invariants and the documentation
  issue from the external acceptance review of D175. **A11C stays
  `IMPLEMENTATION COMPLETE / REVIEW_PENDING` and is not self-accepted.**
  Same branch, same PR #20. No migration or schema change; **no identity or
  policy version bumped** — no persisted preimage changes, and the fix for
  P1-36 deliberately validates payload *separately* from identity.
- **P1-36 — replay did not actually reproduce persisted target states.** In
  replay mode `_Builder.emit()` checked only whether the re-derived event's
  idempotency key was in a set. The frozen §4.4 preimage binds
  `(forward_signal_id, target_level, event_type, reference instant)` and
  **not** `target_state`, so a row saying `TARGET_RESOLVED(TP_HIT)` over
  frozen OHLC that implies `SL_HIT` shares its key with the correct event:
  replay saw "present", then mutated the snapshot to `SL_HIT` while
  claiming to have reproduced the stream. The mirror case was worse — a
  persisted `TARGET_RESOLVED(TP_HIT)` over OHLC touching nothing could be
  silently ignored and the level returned as `OPEN`.
  Persisted events are now **indexed by idempotency key**, and whenever the
  resolver expects an already-persisted event the stored row is located and
  every field the resolver itself derived is compared; a disagreement raises
  `ForwardTrackingError`. Incidental fields — row UUID, `sequence`,
  `recorded_at` — are never compared. Verification runs in continuation mode
  too, since a contradictory stream is contradictory either way.
  **`target_state` was deliberately not added to the preimage**: widening
  identity would make the two rows different events and hide the
  contradiction rather than surface it. A regression asserts the flipped row
  still carries the original key.
  The second half is an **unconsumed-verdict check**: after a replay, any
  persisted `EVIDENCE_EVALUATED`, `TARGET_RESOLVED`, `STOP_HIT`,
  `STATE_CHANGED` or `EXPIRED` the evidence never produced fails closed.
  `GAP_RECORDED`, `EVIDENCE_UNAVAILABLE` and `SESSION_UNVERIFIED` are
  **excluded on purpose**: they record what was true of a key at the time of
  observation, and P1-27 establishes that a later arrival legitimately
  supersedes them, so requiring their consumption would make correct audit
  history look contradictory. That distinction was found by the P1-27
  regressions failing against a first, over-broad version of this rule.
- **P1-37 — proof could arrive after the event it justified.**
  `_admit_coverage()` scanned the whole prior collection, so

      seq 1: GAP_RECORDED(K0)
      seq 2: ACQUISITION_COVERAGE(watermark > K0)

  replayed as though the gap had been proven — backwards causality in an
  append-only audit stream, with a later acquisition retroactively
  licensing an earlier certification. §7.2b freezes the proof as **prior**.
  `_validate_stream_causality()` now requires, for every persisted
  `GAP_RECORDED` at sequence S, a qualifying `ACQUISITION_COVERAGE` at a
  **lower** sequence passing every P1-35 window, timeframe and signal
  check. The same relationship is enforced for `EVIDENCE_CONFLICT`, which
  means "a differing canonical digest arrived for an already-stored key" and
  is therefore impossible without a lower-sequence `EVIDENCE_INGESTED` for
  that key carrying a **different** digest. Pure sequence arithmetic: no
  provider access, no schema change, and the gapless repository sequence
  behaviour is unchanged.
- **P1-38 — the sealed instrument/asset-family relation was unproven.**
  `ForwardSignal` checked that a cross-asset `asset_family` was one of the
  four and that `instrument` was non-empty, but never that they matched — so
  `instrument="SPX"` with `asset_family="FOREX"` was a constructible sealed
  plan, and it would derive `OTC_WEEKDAY` instead of
  `CASH_INDEX_EXCHANGE`. P1-31 removed the caller's `session_family`
  argument, but an invalid seal put session semantics back under caller
  control indirectly. The relation is now enforced at **both** the model
  trust boundary (`require_tracked_surface`) and the derivation
  (`session_family_for_signal`), so such a plan cannot be sealed at all.
  Three A11C fixtures were pairing `METAL`/`ENERGY` with `EURUSD` and were
  proving the wrong thing; they now use `XAUUSD`/`WTIUSD`.
  **Reported dependency, as instructed.** `app.cross_asset.domain` cannot be
  imported without executing `app/cross_asset/__init__.py`, which pulls in
  `app.cross_asset.providers`. That module is the provider-neutral
  *protocol* and reaches **no HTTP client today** — verified in a clean
  interpreter — but it sits one import statement from the adapters
  (`twelve_data`, `alpha_vantage`, `fmp`, `massive`, `ctrader`) that do, and
  that is precisely the fragility A10B6 recorded as Caveat R2. Rather than
  take that dependency, the thirteen-entry instrument→asset-class relation
  is **declared locally** with a **test-only parity assertion** against
  `CANONICAL_INSTRUMENTS` — the same pattern D169 accepted for the analysis
  contract versions, for the same reason. Production forward code stays
  provider-free by structure and the mapping cannot drift. **This is not
  provider capability verification**, which remains A11D's.
- **Stale documentation corrected.** `CURRENT_PHASE.md` and `README.md` still
  carried `A11C is NOT STARTED / NEXT` as a current-facing claim inside the
  A11A paragraph. `docs/ROADMAP.md` still presented A11C as D173 with 343
  focused tests and a 4,255 suite. Both now state the current implementation
  state and name the full review lineage D173/D174/D175/D176, which is
  preserved rather than erased.
  `docs/A11_FORWARD_SIGNAL_LIFECYCLE_DESIGN.md` no longer calls
  `forward-outcome-policy-v0.1` "(proposed)": it is implemented and under
  acceptance review, **not** marked accepted. The same stale "(proposed)" on
  `forward-signal-v0.1` was corrected to record its A11B acceptance (D172).
- **Tests:** 446 focused forward-tracking tests (up from 415), including a
  new `test_a11c_acceptance_hardening.py` (31). A10 historical suite **955
  passed** — the OQ-2 extraction and A10's wrapper, calendars and version
  remain untouched. Full engine suite **4,358 passed, 0 skipped** with a
  disposable Postgres attached. `ruff check .` clean, `git diff --check`
  clean.
- **Accepted work preserved:** P1-25 crypto D1, P1-26 durable coverage,
  P1-27 incremental continuation, P1-28 durable conflict, P1-29 the
  UTC/digest/grid trust boundary, P1-30 the partial-horizon rule, P1-31 the
  derived session family, P1-32 the expiry upper causal boundary, P1-33 the
  rebuild/continuation separation, P1-34 restored-evidence validation,
  P1-35 the normalized inclusive coverage window, the incoming conflict
  digest, the §4.4a `STATE_CHANGED` correction, market-time ordering,
  own-timeframe ambiguity, target independence,
  `PARTIALLY_RESOLVED → INSUFFICIENT_DATA`, and the OQ-2 provider-neutral
  extraction.
- **Scope:** no provider call, acquisition, runtime analysis hook, route,
  scheduler, worker, API, BFF, UI, metric, A11D, A11E, A12, A13, A10 replay
  or protected research access. The A10 sealed report remains byte-identical
  at `6c362468c130a0d4201b9fc8717b5b5f1b07e531131e795ef9ef5c091d912a8c`.
- **Status unchanged:** A11A = `COMPLETE / ACCEPTED` (D168); A11B =
  `COMPLETE / ACCEPTED` (D172); **A11C = `IMPLEMENTATION COMPLETE /
  REVIEW_PENDING`**; A11D **not authorized** until A11C is externally
  accepted; A11E `NOT STARTED`; A11 = `ACTIVE / NOT COMPLETE`; A12 and A13
  `LOCKED / FUTURE`.

### D177 — A11C event-stream hardening (P1-39, P1-40)

- **Decision:** close the two remaining event-stream trust-boundary
  findings from the external final review of D176. **A11C stays
  `IMPLEMENTATION COMPLETE / REVIEW_PENDING` and is not self-accepted.**
  Same branch, same PR #20. No migration or schema change; **no version
  bumped** — the frozen §4.4/§4.4a preimage is unchanged and remains the
  lookup key.
- **P1-39 — one event type could stand in for another.** P1-36 made replay
  verify payload as well as identity, but `_verify_persisted()` never
  compared `event_type`, and the A11B `ForwardOutcomeEvent` model does not
  forbid `target_level`/`target_state` from appearing on a different event
  type. A storable row could therefore read
  `event_type = EVIDENCE_EVALUATED` while carrying the idempotency key and
  the whole target payload the resolver expects for `TARGET_RESOLVED`. With
  the genuine `EVIDENCE_EVALUATED` row present under its own key, replay
  consumed that one, derived `TARGET_RESOLVED`, found the masquerading row
  by the expected key, matched every compared field and treated it as the
  resolution — the append-only stream asserting one event type while the
  derived snapshot acted on another, which breaks the frozen event
  vocabulary.
  The expected `event_type` is now passed into `_verify_persisted()` and
  must match the stored row **before any payload is applied**.
  `target_level` is compared **exactly, including the NULL case**: comparing
  only when the expectation was non-null left the other direction open, so a
  signal-scoped event could be backed by a target-scoped row. Regressions
  cover the full masquerade with the genuine row still present, a
  `STATE_CHANGED` key backed by another type, a signal-scoped row carrying a
  target level, an evaluation row carrying one, a target row naming the
  wrong level, and that all three mutations leave the idempotency key
  unchanged — proving identity was not widened.
- **P1-40 — the verdict-consumption invariant ran in only one entry
  point.** D176 added it to `rebuild()` and D176's own note claimed
  "verification runs in continuation mode too". **That claim was only half
  right**: the payload verification did run in both, but the
  unconsumed-verdict check did not, so `resolve(prior_events=...)` would
  carry a contradictory `TARGET_RESOLVED` forward and keep appending to a
  stream whose authoritative verdict its own evidence denies. Since A11D
  will use continuation almost exclusively, that was the path that mattered.
  The invariant is now `_validate_consumed_persisted_verdicts()` and runs at
  the end of **both** `rebuild()` and `resolve()`. Only pre-existing rows
  are checked — a key this call emitted holds the `_NOT_STORED` sentinel and
  is already consumed, so it can never be mistaken for a stale persisted
  row. The required set stays exactly the verdict events
  (`EVIDENCE_EVALUATED`, `TARGET_RESOLVED`, `STOP_HIT`, `STATE_CHANGED`,
  `EXPIRED`), asserted by a test, and the deliberate exclusion of
  `GAP_RECORDED`, `EVIDENCE_UNAVAILABLE` and `SESSION_UNVERIFIED` stands:
  P1-27 makes a later arrival legitimately supersede their blocking
  condition while the original observation remains true audit history.
  Regressions prove `rebuild()` and the continuation reject the **same**
  contradictory `TARGET_RESOLVED`, `STATE_CHANGED`, `EVIDENCE_EVALUATED`,
  `STOP_HIT` and `EXPIRED` streams, that all three superseded audit facts
  still continue cleanly, and that a normal two-call continuation and a
  fresh multi-verdict `resolve()` are untouched.
- **Stale current-facing counts corrected.** The A11C paragraph in
  `README.md` and `CURRENT_PHASE.md` still carried D173's 343 focused and
  4,255 suite numbers as current status; they now state the D173 figures as
  explicitly historical and give the current **463 focused
  forward-tracking tests / 4,375 full suite**, with the lineage
  D173 → D174 → D175 → D176 → D177 preserved. `docs/ROADMAP.md` and the
  design-doc status pointer carry the same lineage.
- **Tests:** 463 focused forward-tracking tests (up from 446), including a
  new `test_a11c_event_stream.py` (17). A10 historical suite **955 passed**.
  Full engine suite **4,375 passed, 0 skipped** with a disposable Postgres
  attached. `ruff check .` clean, `git diff --check` clean.
- **One test expectation corrected, not relaxed.** The superseded-certified-gap
  regression asserted `open_gap_at is None` after the gap filled; with the
  clock moved on, a *new* blocker legitimately stands at the next unproven
  key. It now asserts the filled key was evaluated, the audit history
  survives, and the new blocker is where it belongs.
- **Accepted work preserved:** P1-9, P1-25..P1-38, the `STATE_CHANGED`
  lifecycle-state discriminator, the incoming conflict digest, the
  provider-neutral OQ-2 extraction, no lower-timeframe resolution, no
  provider or network import, no `historical_evaluation` import from
  production forward code, no `forward_signal_state`, no migration.
- **Scope:** no provider call, acquisition, runtime route, scheduler,
  worker, API, BFF, UI, metric, A11D, A11E, A12, A13, A10 replay or
  protected research access. The A10 sealed report remains byte-identical at
  `6c362468c130a0d4201b9fc8717b5b5f1b07e531131e795ef9ef5c091d912a8c`.
- **Status unchanged:** A11A = `COMPLETE / ACCEPTED` (D168); A11B =
  `COMPLETE / ACCEPTED` (D172); **A11C = `IMPLEMENTATION COMPLETE /
  REVIEW_PENDING`**; A11D **not authorized** until A11C is externally
  accepted; A11E `NOT STARTED`; A11 = `ACTIVE / NOT COMPLETE`; A12 and A13
  `LOCKED / FUTURE`.

### D178 — A11C crypto trust-boundary hardening (P1-41)

- **Decision:** close the symmetric crypto half of the P1-38 instrument
  binding. **A11C stays `IMPLEMENTATION COMPLETE / REVIEW_PENDING` and is
  not self-accepted.** Same branch, same PR #20. No migration, no schema
  change, **no identity or preimage change and no policy-version bump** —
  `instrument` was already part of `forward_signal_id`; this only validates
  that its value belongs to the already-accepted universe.
- **P1-41 — the crypto instrument was unvalidated.** P1-38 froze the
  cross-asset `instrument ↔ asset_family` relation, but the crypto side
  required only `asset_family == "CRYPTO"` and a non-empty `instrument`. A
  semantically impossible sealed plan — `surface = CRYPTO_V3`,
  `asset_family = CRYPTO`, `instrument = SPX` or `EURUSD` — was therefore
  constructible, and `session_family_for_signal()` would grant it
  `CRYPTO_24_7`. That is the same class of defect P1-38 closed: session
  semantics reachable through an invalid immutable seal.
  The `ForwardSignal` trust boundary now requires, for `CRYPTO_V3`, both
  `asset_family == "CRYPTO"` **and** `instrument in SUPPORTED_SYMBOLS`, and
  `session_family_for_signal()` repeats the instrument check as defence in
  depth so a malformed object reaching policy cannot obtain 24/7 semantics
  either. The P1-38 cross-asset validation is unchanged.
- **Reused, not redeclared.** `app.market_data.symbols.SUPPORTED_SYMBOLS`
  is imported directly. This is materially unlike the cross-asset Caveat R2
  case: `app.market_data.__init__` is inert and `app.market_data.symbols`
  imports only its own errors, so no Binance client and no HTTP library
  comes with it. Verified in a clean interpreter — the module graph is
  exactly `app`, `app.market_data`, `app.market_data.errors`,
  `app.market_data.symbols`. It was in fact already in the forward
  package's graph, since `app.trading_modes.domain` re-exports it and
  `forward_tracking.identity` imports that module for
  `TIMEFRAME_SECONDS_V2`, so the import adds nothing new. A boundary test
  asserts `app.market_data.binance` is **not** loaded, that no
  `httpx`/`requests`/`urllib3`/`aiohttp` is reachable, and that no second
  copy of the symbol list exists anywhere in the forward package.
- **Tests:** 475 focused forward-tracking tests (up from 463). Valid:
  `BTCUSDT`, `ETHUSDT`, `BNBUSDT`, `SOLUSDT` each derive `CRYPTO_24_7`.
  Invalid and unsealable: `SPX`, `EURUSD`, `DOGEUSDT` and an empty
  instrument. The policy's independent refusal is proven by bypassing the
  model constructor, and the two universes are asserted disjoint. A10
  historical suite **955 passed**. Full engine suite **4,387 passed, 0
  skipped** with a disposable Postgres attached. `ruff check .` clean,
  `git diff --check` clean.
- **P1-39/P1-40 behaviour untouched**, along with exact persisted
  `event_type` verification, exact `target_level` including NULL, the shared
  consumed-verdict validation in both `rebuild()` and `resolve()`, P1-37
  prior-proof ordering, P1-38 cross-asset binding, the derived session
  family, crypto `D1`, both causal bounds, durable coverage, incremental
  continuation, conflict blocking and provenance, event-only rebuild,
  own-timeframe-only resolution and the provider-neutral OQ-2 extraction.
- **Scope:** no provider call, acquisition, runtime route, scheduler,
  worker, API, BFF, UI, metric, A11D, A11E, A12, A13, A10 replay or
  protected research access. The A10 sealed report remains byte-identical at
  `6c362468c130a0d4201b9fc8717b5b5f1b07e531131e795ef9ef5c091d912a8c`.
- **Status unchanged:** A11A = `COMPLETE / ACCEPTED` (D168); A11B =
  `COMPLETE / ACCEPTED` (D172); **A11C = `IMPLEMENTATION COMPLETE /
  REVIEW_PENDING`**; A11D **not authorized** until A11C is externally
  accepted; A11E `NOT STARTED`; A11 = `ACTIVE / NOT COMPLETE`; A12 and A13
  `LOCKED / FUTURE`.

### D179 — A11C external acceptance: pure forward resolver, lifecycle and session policy

- **Decision:** record the external acceptance of A11C against the exact
  reviewed implementation. **A11C = `COMPLETE / ACCEPTED`.** Verdict
  **PASS**, `P0 = 0 / P1 = 0 / P2 = 0`, with P1-25..P1-41 closed. This
  decision changes **documentation and status only** — no executable, test,
  migration or schema file was touched, and no version was bumped.
- **Accepted implementation head:**
  `4704258ea7ccb2b2f3bac8514d8add62002014b0` (base
  `a4039281507e7f48161b2adcd2d4590b93ba0adf`).
- **Acceptance gate:** CI run **40089673773**, completed / success — engine
  success (**4,387 passed, 0 skipped**), web success (**463 unit tests, 55
  Playwright tests**), Vercel engine and web both success.
- **What this acceptance covers.** The pure, offline forward resolver,
  lifecycle and session-policy semantics built on the accepted A11B
  persistence core: `forward-outcome-policy-v0.1` and
  `forward-session-policy-v0.1`; own-timeframe-only resolution with **no
  lower-timeframe inference or fetch**; the exact causal lower boundary
  through `first_admissible_market_key` and the exact upper boundary at
  `expires_at`; whole-bar-only evaluation; same-own-timeframe TP+SL →
  `AMBIGUOUS`; per-target crypto `1/2/3` and cross-asset `PRIMARY`
  resolution; market-time ordering independent of arrival order; the frozen
  six-state lifecycle graph (`SEALED`, `ACTIVE`, `PARTIALLY_RESOLVED`,
  `RESOLVED`, `EXPIRED`, `INSUFFICIENT_DATA`) with terminal states never
  reopening and `PARTIALLY_RESOLVED → INSUFFICIENT_DATA`;
  `WAITING / NOT_DUE` remaining ephemeral; durable `EVIDENCE_UNAVAILABLE`
  and `SESSION_UNVERIFIED`; certified `GAP_RECORDED` only from a prior
  qualifying `ACQUISITION_COVERAGE`; the normalized inclusive
  coverage-window semantics; provider-neutral session classification with
  `CRYPTO_24_7`, `OTC_WEEKDAY` and `CASH_INDEX_EXCHANGE`; crypto `D1` UTC-bar
  semantics with cross-asset `D1` remaining non-trackable; verified-calendar
  fail-closed behaviour; event-only rebuild with no provider access;
  incremental continuation from a prior event stream; frozen evidence
  reconstruction from `EVIDENCE_INGESTED`; exact own-timeframe validation on
  new **and** restored evidence; durable `EVIDENCE_CONFLICT` with
  conflicting evidence never selected or averaged and incoming-digest
  provenance; the expiry vs `INSUFFICIENT_DATA` distinction including
  partial own-timeframe horizons; persisted event **payload** and
  **event-type** verification with exact target-level scope including NULL;
  prior-proof sequence ordering; the shared unconsumed-verdict validation in
  both rebuild and continuation; the `STATE_CHANGED` lifecycle-state
  idempotency discriminator correction; the immutable cross-asset
  instrument ↔ asset-family and crypto instrument-universe bindings; the
  provider-free OQ-2 generic session extraction with A10 historical session
  behaviour unchanged; no `forward_signal_state`; and no migration or schema
  change in A11C.
- **What this acceptance does NOT cover.** Provider acquisition; real
  Binance/Twelve Data/etc forward acquisition behaviour; runtime analysis
  hooks; automatic opportunity capture; signal sealing integrated into live
  routes; any background worker, scheduler or runtime polling; forward
  provider availability or SLOs; live-provider session and calendar
  correctness; a controlled forward smoke; API, BFF or UI; analytics; Signal
  Coverage; TP-vs-SL; Resolution Rate; PnL; expectancy; Sharpe;
  profitability; any global VSignal accuracy number; live predictive
  accuracy; and A11D, A11E, A12 or A13. Those remain later slices, and
  nothing here authorizes them.
- **Review lineage preserved:** D173 A11C implementation · D174
  P1-25..P1-30 · D175 P1-31..P1-35 · D176 P1-36..P1-38 · D177
  P1-39..P1-40 · D178 P1-41 · **D179 external acceptance**.
- **Resulting status.** A10 = `COMPLETE / ACCEPTED` (D167). A11A =
  `COMPLETE / ACCEPTED` (D168). A11B = `COMPLETE / ACCEPTED` (D172). **A11C
  = `COMPLETE / ACCEPTED` (D179).** **A11D = `NOT STARTED / NEXT`** — the
  next authorized slice, but only once this acceptance record is committed
  and its exact-head CI is green, and **not implemented in this commit**.
  A11E = `NOT STARTED`. A11 = `ACTIVE / NOT COMPLETE` — **not** marked
  complete. A12 and A13 remain `LOCKED / FUTURE` — **not** unlocked.
- **Current implementation counts:** 475 focused forward-tracking tests;
  full engine suite 4,387 passed, 0 skipped. D173's original 343 / 4,255
  figures are retained only where explicitly labelled as the D173 state.
- **Zero executable diff:** `git diff` against the accepted head over
  `services/engine/app`, `services/engine/tests`, `services/engine/alembic`
  and `apps/web` is empty. Zero provider requests. No A10 rerun, no
  protected 2025 research access, no 2026 holdout access. The A10 sealed
  report remains byte-identical at
  `6c362468c130a0d4201b9fc8717b5b5f1b07e531131e795ef9ef5c091d912a8c`.

### D180 — A11C post-acceptance documentation consistency

- **Documentation consistency only.** This decision **does not redefine,
  reopen, qualify or extend the D179 acceptance**, which stands as recorded:
  A11C = `COMPLETE / ACCEPTED`, verdict PASS with `P0 = 0 / P1 = 0 / P2 = 0`
  against `4704258ea7ccb2b2f3bac8514d8add62002014b0` on CI run 40089673773.
  No executable, test, migration or schema file was touched, and the frozen
  design body is unchanged.
- **Stale current-facing claim in `README.md` and `CURRENT_PHASE.md`.** The
  opening summary still read "A11C is implemented and under review (D173),
  and A11D/A11E and A12 have not started" — true before D179 and false
  after it. Both now state the authoritative status: A11A =
  `COMPLETE / ACCEPTED` (D168), A11B = `COMPLETE / ACCEPTED` (D172), A11C =
  `COMPLETE / ACCEPTED` (D179), A11D = `NOT STARTED / NEXT`, A11E =
  `NOT STARTED`, A11 overall `ACTIVE / NOT COMPLETE`, A12 and A13
  `LOCKED / FUTURE`. D173 wording survives only where it is explicitly
  described as the state **at D173**.
- **Stale scope description in `docs/ROADMAP.md`.** The A11 scope column
  still read "Partially implemented: the identity and persistence core
  exists; outcome resolution, ingestion and operations do not." The first
  clause became false at D179: A11C's pure outcome resolver, lifecycle graph
  and forward session policy exist and are externally accepted. The column
  now records both accepted slices — the A11B identity and persistence core
  and the A11C pure resolver, lifecycle and forward session policy — and
  keeps the genuinely absent list explicit: provider acquisition, runtime
  opportunity/signal ingestion, runtime route integration, any
  worker/scheduler/polling, the controlled forward smoke and operational
  runtime. It states plainly that **A11 overall is not complete**.
- **Files:** `README.md`, `CURRENT_PHASE.md`, `docs/ROADMAP.md`,
  `docs/DECISIONS.md`.
- **Status unchanged by this decision:** A10 = `COMPLETE / ACCEPTED` (D167);
  A11A = `COMPLETE / ACCEPTED` (D168); A11B = `COMPLETE / ACCEPTED` (D172);
  **A11C = `COMPLETE / ACCEPTED` (D179)**; **A11D = `NOT STARTED / NEXT`**,
  not implemented; A11E = `NOT STARTED`; A11 = `ACTIVE / NOT COMPLETE`; A12
  and A13 `LOCKED / FUTURE`. The A10 sealed report remains byte-identical at
  `6c362468c130a0d4201b9fc8717b5b5f1b07e531131e795ef9ef5c091d912a8c`.

### D181 — A11D forward runtime ingestion: capture + acquisition

- **Decision:** implement the accepted A11D slice — automatic forward
  decision/opportunity and signal sealing at the two accepted runtime
  analysis surfaces, plus provider-backed evidence acquisition feeding the
  accepted A11C resolver. **A11D = `IMPLEMENTATION COMPLETE /
  REVIEW_PENDING`, not self-accepted.** A11A (D168), A11B (D172) and A11C
  (D179) are unchanged. **No migration and no schema change**: the accepted
  three stores carried the slice, and a test asserts no `0007` revision
  exists.
- **Files:** `app/forward_tracking/runtime/{__init__,capture,tracking,
  acquisition,ingestion,hook,settings}.py`; the two accepted routes
  `app/api/analysis_v3.py` and `app/api/cross_asset_analysis.py` gained an
  internal side-effect call only; eight test modules.
- **Surfaces integrated.** `GET /api/v3/analysis/{symbol}` through its
  accepted `AnalysisV3HttpService`, and `POST /api/v1/cross-assets/analysis`
  (both the `/deterministic` and explanation endpoints) through the single
  `_deterministic_analysis` boundary they already share. Tracking happens
  **after** the authoritative artifact exists, and the explanation one
  endpoint adds afterwards is not part of the frozen opportunity identity,
  so both endpoints collapse onto one durable row. Legacy v1/v2, the
  scanner, chart review, AI explanation and History actions are untouched,
  asserted mechanically.
- **Capture is pure and re-derives nothing.** `crypto_capture()` and
  `cross_asset_capture()` read the published artifact — `RiskDecisionV3`,
  `MarketOverview`, the accepted version adapter, `CrossAssetAnalysis`, the
  accepted `interval_seconds()` and `STYLE_HORIZON_SECONDS` — and map it
  onto the five frozen dispositions. Features, strategy evaluation, AUTO
  routing and risk evaluation are never re-run, asserted by a source check.
  No client-authored identity field enters the tracker, and `sealed_at` is
  the server clock, never `generated_at`.
- **Crypto mapping:** unavailable strategy → `ANALYSIS_UNAVAILABLE`; genuine
  `NO_TRADE` → `NO_TRADE`; risk unavailable → `ANALYSIS_UNAVAILABLE`;
  incomplete plan (missing entry, stop, targets or `expires_at`) →
  `ANALYSIS_UNAVAILABLE`; `expires_at <= sealed_at` →
  `PLAN_ALREADY_EXPIRED`; otherwise `TRACKED_SIGNAL`. A plan is never
  manufactured to avoid an unavailable disposition.
- **Cross-asset mapping:** `NO_TRADE` first (so a date-keyed no-trade is
  still `NO_TRADE`); actionable date-keyed `D1` OHLC or `DAILY_REFERENCE` →
  `SURFACE_NOT_TRACKABLE` with a `SESSION_DATE`/`OBSERVED_DATE` anchor and
  **no manufactured midnight**; missing levels → `ANALYSIS_UNAVAILABLE`;
  derived expiry already passed → `PLAN_ALREADY_EXPIRED`; intraday
  `M1/M5/M15/M30/H1/H4` → `TRACKED_SIGNAL`. Expiry is derived from the
  analysis bar per §5.3, proven invariant under a later seal.
- **Atomicity and idempotency.** `capture_forward_decision()` checks the
  frozen opportunity identity **first**, then seals and records inside the
  caller's one transaction. A retry, a refresh, a later seal over the same
  slot and four concurrent identical requests each yield exactly one
  opportunity and one signal; a rollback leaves nothing; and no
  `TRACKED_SIGNAL` row can exist without its signal (asserted by a SQL
  left-join count).
  **The contract collision the prompt warned about is unreachable**, not
  merely guarded: every field of the `forward-opportunity-v0.1` preimage
  that the frozen §1.4 matrix permits to vary is also a `tracking_slot_key`
  field, and the non-shared fields (surface, analysis contract version, data
  shape, anchor kind) are each pinned to one accepted value by the A11B
  trust boundary. A changed opportunity identity therefore always implies a
  changed slot. The guard remains as defence in depth and is exercised
  directly; **no disposition was invented and no first plan is replaced.**
- **Acquisition adds no provider.** Crypto reuses the accepted
  `get_analysis_history` callable; cross-asset selects only the verified
  `INTRADAY_CANDLES` cell for the exact instrument/timeframe from the
  accepted registry and dispatches through the accepted gateway. An
  unverified cell contacts no provider at all and fails closed. No
  instrument, ticker or timeframe is substituted, and evidence is always at
  `signal.timeframe` — there is no lower-timeframe path, asserted by source
  check.
- **A real convention mismatch was found and normalized.** The accepted
  Binance `Candle` carries the provider's **inclusive** end,
  `open + interval - 1ms`, while A11C's frozen evidence contract is the
  exclusive canonical boundary `open + interval`. Copying the provider value
  across would have failed A11C's own-timeframe check on every real bar, so
  A11D normalizes it and still uses the provider's own value to decide
  whether the bar has closed. The cross-asset `is_closed` flag is likewise
  honoured.
- **Normalized coverage window.** `requested_window_start`/`_end` are the
  first and last canonical bar-open keys requested, both inclusive; the
  watermark is the **newest returned** key, clamped into the window, never
  the requested end. An empty response proves nothing. Timeout, rate limit,
  auth failure, malformed payload and service unavailability each yield no
  watermark, so no `ACQUISITION_COVERAGE` is emitted, no gap is certified
  and the resolver ends at `EVIDENCE_UNAVAILABLE`. Repeated failures leave
  every target `OPEN`.
- **Causal ordering (P1-37).** `advance_forward_signal()` performs the
  provider call **outside** any transaction, then opens one transaction,
  re-reads the signal and stream, appends the successful coverage event
  **first**, includes it in the resolver's `prior_events`, and appends the
  resolver delta — all committed atomically. A real-Postgres test asserts
  the coverage sequence is lower than the `GAP_RECORDED` it justifies. The
  resolver is never called with an in-memory watermark, and no network call
  is made while holding the signal row lock. A11B's `FOR UPDATE` gapless
  sequencing is reused unchanged and proven gapless across cycles.
- **Callable, not autonomous.** No scheduler, worker or polling loop exists,
  asserted by source check for `while True`, `sleep`, `APScheduler`,
  `BackgroundTasks` and `celery`. A11E can invoke the service for a
  controlled smoke later.
- **Two design decisions worth review.** (1) Tracking is gated on an
  explicit, default-off `VSIGNAL_FORWARD_TRACKING_ENABLED`, in this
  package's own settings object. It is **not** inferred from a configured
  `DATABASE_URL`: treating a connection string as consent would start
  durable writes in any environment that has one, including a test run or a
  developer machine whose `.env` points at production. `app.config` is
  frozen legacy production code pinned by the research guards and was not
  modified. (2) A tracking failure fails closed as a sanitized
  `FORWARD_TRACKING_UNAVAILABLE` 500, sanitized **at the route boundary**
  rather than only inside the hook, so no connection string, driver message
  or traceback can reach a response.
- **Public contracts unchanged.** A byte-comparison test asserts the v3
  response is identical with tracking on and off, and that no
  `forward_signal_id`, `forward_opportunity_id`, `tracking_slot_key` or
  `disposition` appears in the body. The accepted v3 error codes still
  surface unchanged.
- **Tests:** 591 focused forward-tracking tests (up from 475; A11D adds 116
  across capture 27, acquisition 18, ingestion 17, tracking 9, routes 7 and
  boundaries 39). Every provider transport is a **fake** — zero live
  requests and zero quota consumed; the controlled real smoke is A11E's.
  Crypto v3 / cross-asset / multi-strategy regression **830 passed**; A10
  historical **955 passed**; full engine suite **4,507 passed, 0 skipped**
  with a disposable Postgres attached. `ruff check .` clean, `git diff
  --check` clean. One conditional skip was removed so the suite has no
  hidden branch.
- **Scope:** no analytics, metric, UI, public performance API, scheduler,
  polling worker, provider SLO or controlled live smoke; no A12 or A13; no
  A10 replay; no protected 2025 research or 2026 holdout access. No
  strategy, risk, feature or router behaviour changed, and Stage A is never
  re-run during outcome resolution. The A10 sealed report remains
  byte-identical at
  `6c362468c130a0d4201b9fc8717b5b5f1b07e531131e795ef9ef5c091d912a8c`.
- **Status:** A11A = `COMPLETE / ACCEPTED` (D168); A11B = `COMPLETE /
  ACCEPTED` (D172); A11C = `COMPLETE / ACCEPTED` (D179); **A11D =
  `IMPLEMENTATION COMPLETE / REVIEW_PENDING`**; A11E `NOT STARTED` and
  **not authorized** until A11D is externally accepted; A11 = `ACTIVE / NOT
  COMPLETE`; A12 and A13 `LOCKED / FUTURE`.

### D182 — A11D external-review hardening (P1-1..P1-4, P2-1..P2-2)

- **Decision:** close the four P1 findings and both P2 findings from the
  external review of D181. **A11D stays `IMPLEMENTATION COMPLETE /
  REVIEW_PENDING` and is not self-accepted.** Same branch, same PR #21. No
  migration, no schema change, no new disposition, lifecycle state or event
  type, no new provider adapter, no identity bump. The accepted
  A11A/A11B/A11C semantics are untouched.
- **P1-1 — coverage described a scope the provider never proved.** D181
  computed a desired key range and persisted it as
  `requested_window_start`/`_end`, but the underlying calls were not
  range-bounded. `get_analysis_history()` requests its **own** rolling
  analysis window and accepts no caller range, so when a signal's next owed
  key was older than that window Binance was never asked for it — yet a
  recent bar's watermark could then certify the old key as `GAP_RECORDED`.
  The same class of defect existed through count-capped cross-asset
  adapters (Twelve Data's `outputsize` clamp, cTrader's fixed trendbar
  count, Massive's own date range).
  Two fixes. First, an **additive** `get_bounded_history()` was added to the
  accepted `TradingModeMarketDataService`, reusing the same
  `BinanceSpotProvider`, `parse_kline_row`, `validate_candle`,
  `validate_sequence`, `filter_closed` and canonical timeframe mapping —
  **no second Binance adapter**, and `get_analysis_history()` is unchanged.
  `app/market_data/` is frozen legacy production code and was not touched.
  Second, and more important: **the requested range is not evidence even
  when the request was genuinely bounded.** A bounded call can still be
  answered with less than it asked for, and nothing in the response
  distinguishes "no bar existed at this key" from "this key was never
  served". So the proven window is now `[oldest returned key, newest
  returned key]` for **both** surfaces, with the watermark the newest
  returned key, and the desired range is kept separately as audit only
  (`desired_window_start`/`_end`) and never persisted as coverage.
  A certified gap therefore requires a key **strictly inside the returned
  span** — a hole between two bars the provider did return, the only shape
  in which it has demonstrated the key was skipped. An older owed key stays
  `EVIDENCE_UNAVAILABLE`. **Provider limitations now produce uncertainty,
  not false market evidence.** An empty response proves nothing at all.
  This is strictly more conservative than the review asked for, and it
  changes no A11C P1-35 semantics.
  **Correction, recorded at D183 — the last two sentences above were
  wrong, and so was the fix they describe.** Writing the returned span into
  `requested_window_start`/`_end` did not merely add conservatism: it
  **redefined frozen A11A/A11C source-of-truth fields**, whose accepted
  meaning is the first and last canonical bar-open keys *requested*, both
  inclusive. It therefore did change P1-35 semantics, and the D182 claim
  that it did not was incorrect. D183 restores the frozen meaning and
  reaches the same conservative outcome the right way — by emitting **no**
  `ACQUISITION_COVERAGE` when an adapter cannot prove its real request
  scope. The D182 statement that a key strictly inside the returned span is
  proven skipped is also withdrawn for the generic cross-asset boundary:
  `CrossAssetCandle` plus `ensure_ascending_unique()` prove only ascending,
  duplicate-free timestamps, never that the missing key was requested. The
  P1-1 diagnosis itself stands; only that implementation of it was wrong.
- **P1-2 — the write transaction read before it locked.** `_load()` issued
  ordinary SELECTs and the signal row was only locked later inside
  `append_event()`, so the D181 comment claiming a re-read under the lock
  was false. Two cycles could each read the same prior stream; the second
  would then treat its bar as new evidence instead of seeing the first's
  persisted bar and deriving `EVIDENCE_CONFLICT` — a gapless sequence over
  a semantically wrong stream. An additive
  `repository.lock_signal_for_update()` now takes the **existing**
  `forward_signals` row lock first, before the signal and the whole event
  stream are reloaded; no second locking architecture was added, and the
  provider call still happens outside the transaction. A structural test
  asserts the lock precedes the read so the ordering cannot silently
  regress.
- **P1-3 — coverage was one row per *result*, not per acquisition.** §7.2b
  freezes "one row per acquisition", but `_coverage_key()` bound only
  provider, timeframe, window and watermark, so two genuinely distinct
  successful calls returning the same bars collapsed into one row and the
  audit fact that a second acquisition occurred was lost
  (`acquisition_request_id` was always `None`). A server-owned
  `acquisition_request_id` is now minted **once immediately before each real
  provider call**, carried on `AcquisitionOutcome`, persisted on the event,
  and is the sole basis of coverage idempotency. Reusing one outcome —
  retrying its persistence — keeps the id and stays a no-op; a new call
  mints a new one. No schema change: the column already existed.
- **P1-4 — the write switch was readable from a shared `.env`.** The
  original incident was caused by local test runs sharing a `.env` whose
  `DATABASE_URL` pointed at production. The default-off flag reduced the
  blast radius but `ForwardTrackingSettings` still declared
  `env_file=".env"`, so once an operator put
  `VSIGNAL_FORWARD_TRACKING_ENABLED=true` into that same file, unrelated
  API suites could again perform real tracking writes. **The flag now reads
  the process environment only** (`env_file=None`). A subprocess regression
  runs from a directory containing a `.env` with the flag set to `true` and
  a sentinel `DATABASE_URL`, and asserts `tracking_enabled()` is `False`;
  explicit process-env `true` enables it and `false`/unset does not. Nothing
  detects pytest, and permission is still never inferred from
  `DATABASE_URL`.
- **P2-1 — cross-asset route proofs added.** Both accepted endpoints
  (`/deterministic` and the explanation endpoint) now have tracking-on
  proofs over fake providers and disposable Postgres: tracking off writes
  nothing; tracking on records exactly one opportunity and one signal; a
  repeated call does not inflate the population; **both endpoints over one
  decision collapse onto the same opportunity**; the `CrossAssetAnalysis`
  body is byte-identical with tracking on and off with no `forward_*` leak;
  a tracking failure is the sanitized `FORWARD_TRACKING_UNAVAILABLE`; and a
  date-keyed `D1` decision records an opportunity with **no** signal.
- **P2-2 — genuine mixed provenance proved.** The old test asserted
  `providers == {"BINANCE"}`, which showed provenance was present rather
  than that mixed provenance is legal. A real regression now stamps cycle
  one with provider A and a later valid cycle with provider B over the same
  signal: both values remain visible on one stream, two distinct market
  keys keep two distinct `EVIDENCE_INGESTED` facts, nothing is overwritten,
  no digest is bypassed, no spurious conflict appears, and the stream
  replays deterministically.
- **Three test expectations were corrected, not relaxed**, each because the
  new truthful rule is stricter: the gap-ordering regression now uses a hole
  **between** two returned bars (a single later bar legitimately certifies
  nothing); the window assertions moved from the desired range to the real
  outbound bounds; and the cross-asset route fixture now uses a current
  analysis bar, since the route seals with the real server clock and a 2024
  bar is honestly `PLAN_ALREADY_EXPIRED`.
- **Tests:** 629 focused forward-tracking tests (up from 591), including a
  new `test_hardening.py` and the cross-asset route module. Crypto v3 /
  cross-asset / multi-strategy / trading-modes regression **984 passed**;
  A10 historical **955 passed**; the research guards **122 passed**; full
  engine suite **4,541 passed, 0 skipped** with a disposable Postgres
  attached. `ruff check .` clean, `git diff --check` clean. Every provider
  transport remains a fake: **zero live requests, zero quota consumed, and
  no production database contacted.**
- **Credential note.** The production Neon `DATABASE_URL`/password that was
  exposed in terminal scrollback during D181 implementation is **not**
  printed, logged, quoted or committed here, and no such value appears in
  the diff. Rotation is the owner's separate action. The P1-4 fix is what
  prevents ordinary test execution from ever becoming a production write
  because a local `.env` carries production database configuration.
- **Preserved:** A11B persistence and identity; A11C P1-25..P1-41; the
  crypto close-time normalization; the five frozen dispositions; signal +
  `TRACKED_SIGNAL` atomicity; the first-sealed-plan invariant; default-off
  behaviour; route error sanitization; the provider call outside the
  transaction; coverage-before-`GAP_RECORDED` ordering; own-timeframe-only
  acquisition; same-bar ambiguity; durable conflict semantics; no
  manufactured midnight; and cross-asset `D1`/`DAILY_REFERENCE`
  non-trackability.
- **Scope:** no live provider request, no A11E smoke, no scheduler, worker
  or autonomous polling, no A12/A13, no analytics, UI or metrics, no
  protected research or holdout access, no A10 replay. The A10 sealed
  report remains byte-identical at
  `6c362468c130a0d4201b9fc8717b5b5f1b07e531131e795ef9ef5c091d912a8c`.
- **Status unchanged:** A11A = `COMPLETE / ACCEPTED` (D168); A11B =
  `COMPLETE / ACCEPTED` (D172); A11C = `COMPLETE / ACCEPTED` (D179);
  **A11D = `IMPLEMENTATION COMPLETE / REVIEW_PENDING`**; A11E `NOT STARTED`
  and not authorized; A11 = `ACTIVE / NOT COMPLETE`; A12 and A13 `LOCKED /
  FUTURE`.

### D183 — A11D coverage-contract hardening (P1-1..P1-2, P2-1)

- **Decision:** restore the frozen meaning of `requested_window_start` /
  `requested_window_end`, fix a real production-path bound-translation bug
  in the additive bounded Binance method, and correct the stale
  current-facing A11D status text. **A11D stays `IMPLEMENTATION COMPLETE /
  REVIEW_PENDING` and is not self-accepted.** Same branch
  `a11d-forward-runtime-ingestion`, same PR #21, no new PR, not merged. No
  migration, no schema change, no new disposition, lifecycle state or event
  type, no new provider adapter, no identity bump, no lower timeframe. A11C
  P1-25..P1-41 and A11C P1-35 are untouched.
- **P1-1 — D182 redefined frozen source-of-truth fields.** The accepted
  A11A/A11C contract is explicit: `requested_window_start` and
  `requested_window_end` are the **first and last canonical bar-open keys
  requested, both inclusive** — the normalized VSignal representation of
  the *actual provider request scope*. They are not the oldest returned
  key, not the newest returned key and not the observed response span.
  D182 set them to `min(returned keys)` / `max(returned keys)`, which
  silently changed what those fields mean, and the D182 record's claim that
  this altered no P1-35 semantics was wrong; a correction note is attached
  to D182 rather than rewriting it.
  D183 separates four concepts and lets only the second reach those
  fields: (1) the **desired** range, kept as `desired_window_start`/`_end`
  for audit; (2) the **actual normalized provider-request** range; (3) the
  **returned bars**; (4) the **coverage watermark**. The returned span may
  decide *whether* an acquisition proves anything, but is never written
  into a field named `requested_window_*`.
  **Crypto** is the one surface whose accepted provider boundary genuinely
  supports an explicit bounded range, so there the desired range *is* the
  real request: `get_bounded_history()` sends exactly those two inclusive
  canonical keys, they are persisted verbatim, and `coverage_watermark`
  stays the newest key the response actually proves (`fetch_klines()` can
  stop on a partial page and truncate the tail, so nothing beyond it is
  claimed). A response with no bar proves no watermark, so it emits no
  coverage and certifies no gap.
  **Cross-asset** cannot express its request as a bounded canonical-key
  interval at all. Every accepted candle adapter is count-only —
  `CrossAssetMarketDataGateway.fetch(capability, instrument=, limit=)`
  reaches `fetch_candles(instrument=, timeframe=, limit=)` on Twelve Data
  (an `outputsize` clamp), cTrader (a fixed trendbar count) and Massive (its
  own internal lookback) — so A11D does not invent one. The conservative
  answer the review specified is now the implemented one: genuine returned
  bars still become `EVIDENCE_INGESTED` with their provider provenance,
  **no `ACQUISITION_COVERAGE` is emitted**, and every owed key the response
  did not answer stays `EVIDENCE_UNAVAILABLE`. No cross-asset
  `GAP_RECORDED` can be certified from such an acquisition. This becomes
  expressible only if an accepted adapter ever exposes a real bounded
  canonical request scope; no provider-specific assumption was added
  without evidence already present in the accepted adapters.
  **A returned-span hole certifies nothing on that boundary.** The D182
  claim that a key strictly between two returned bars is proven skipped is
  withdrawn for cross-asset: `CrossAssetCandle` plus
  `ensure_ascending_unique()` prove only ascending, duplicate-free
  timestamps — never that the middle key was requested, that the page was a
  complete contiguous one, or that the hole is a market gap rather than
  partial provider output. A regression drives K0 returned, K1 absent, K2
  returned and asserts no coverage, no `GAP_RECORDED`, no certified gap,
  and K1 left `EVIDENCE_UNAVAILABLE`.
  On crypto the equivalent shape cannot even arrive: the accepted
  `validate_sequence()` refuses a non-contiguous candle sequence at the
  provider boundary, and that validation was **not** weakened to allow a
  missing-middle page. A regression proves the refusal. Where a genuinely
  bounded crypto request returns a later bar and nothing for the owed key,
  certifying that key is correct and is the only shape A11C ever allowed to
  certify a gap.
- **P1-2 — a real production-path bug: the inclusive final bar was never
  requested.** `BinanceSpotProvider.fetch_klines()` is frozen as
  `[start_ms, end_ms)`, **end exclusive**: it paginates `while cursor <
  end_ms` and discards every row whose `open_time >= end_ms`. D182's
  `get_bounded_history()` documented `start_key`/`end_key` as inclusive
  bar-open keys but passed `end_ms = end_key`, so the last wanted bar was
  silently dropped — and when `start_key == end_key` the loop condition was
  false immediately and the provider issued **zero requests**, returning an
  empty history where a bar existed. The fix translates the inclusive
  canonical range into the provider's own convention at the call site:
  `end_ms = end_key + one canonical timeframe interval`.
  `BinanceSpotProvider` and its `[start, end)` semantics are **not**
  changed; the provider-neutral persisted window remains `K_start` ..
  `K_end`, inclusive.
  These proofs are driven against the **real** `BinanceSpotProvider` over
  an `httpx.MockTransport` — the accepted provider-fake pattern from
  `tests/market_data` — because a fake whose `fetch_klines()` returns
  whatever rows a test hands it never runs the pagination or the exclusive
  discard and so cannot catch this class of bug. New
  `tests/trading_modes/test_bounded_history.py` proves: a single-key
  bounded request issues **one real request** and returns K0; a three-key
  request sends `start = K0` with exclusive end `K3` and returns K0/K1/K2;
  K3 is excluded; a forming final bar is still excluded; a missing middle
  key is refused rather than repaired; and `get_analysis_history()`'s own
  outbound bound still ends exactly at `reference_time`. A separate
  forward-tracking proof asserts the durable facts are `K0`..`K2`
  inclusive, never `K3`. Reverting the one-interval translation fails three
  of these, so the bug was real and is now covered.
- **P2-1 — stale current-facing A11D status.** `CURRENT_PHASE.md` opened
  correctly with `A11D = IMPLEMENTATION COMPLETE / REVIEW_PENDING`, but
  three deeper current-facing paragraphs and the phase inventory still said
  `A11D = NOT STARTED / NEXT`. Corrected, with the genuinely historical
  statements preserved and time-qualified ("At D179, A11D was `NOT STARTED
  / NEXT`...") rather than rewritten. Current status: A11A = `COMPLETE /
  ACCEPTED` (D168); A11B = `COMPLETE / ACCEPTED` (D172); A11C = `COMPLETE /
  ACCEPTED` (D179); **A11D = `IMPLEMENTATION COMPLETE / REVIEW_PENDING`**;
  A11E = `NOT STARTED`; A11 = `ACTIVE / NOT COMPLETE`; A12 and A13 =
  `LOCKED / FUTURE`. **A11D acceptance is not recorded.**
- **The `RollingWindowBinance` test fake was deleted.** It modelled a
  transport that silently serves less than a bounded request asked for,
  which no accepted adapter now behind `get_bounded_history()` does, and
  keeping it would have invited false confidence about a shape production
  cannot produce. Two test expectations built on it were replaced by the
  honest cases: the no-watermark case (certifies nothing) and the genuinely
  bounded case (certifies its own proven gap).
- **Preserved:** `lock_signal_for_update()` before the stream reload; the
  provider call outside the write transaction; one `acquisition_request_id`
  per real acquisition and the retry-idempotent coverage identity;
  process-env-only `VSIGNAL_FORWARD_TRACKING_ENABLED` with no permission
  inferred from `DATABASE_URL`; the route-level sanitized
  `FORWARD_TRACKING_UNAVAILABLE`; the cross-asset endpoint route proofs;
  genuine mixed provenance; signal/opportunity atomicity; the
  provider-failure/no-watermark semantics; own-timeframe-only acquisition;
  and cross-asset `D1`/`DAILY_REFERENCE` non-trackability.
- **Tests:** 634 focused forward-tracking (up from 629, 0 skipped); 160
  `tests/trading_modes` including the six new real-provider bounded proofs;
  990 crypto v3 / cross-asset / multi-strategy / trading-modes; 955 A10
  historical (`tests/historical_evaluation`); 83 research guards
  (`tests/phase8` + `tests/test_historical_guard_scope.py`) and 140 for the
  wider no-production-change guard selection; full engine suite **4,552
  passed, 0 skipped** against a real disposable Postgres. `ruff check .`
  clean, `git diff --check` clean. Every provider transport remains a fake
  or a mock HTTP transport: **zero live provider requests, zero quota
  consumed, and no production database contacted.**
- **Scope:** no live provider request, no A11E smoke, no scheduler, worker
  or polling, no A12/A13, no analytics, UI or metrics, no protected
  research or holdout access, no A10 replay, no migration or schema change.
  The A10 sealed report remains byte-identical at
  `6c362468c130a0d4201b9fc8717b5b5f1b07e531131e795ef9ef5c091d912a8c`. The
  production Neon credential exposed in D181 scrollback is not printed,
  quoted or committed here and does not appear in the diff; rotation
  remains the owner's separate action.

### D184 — A11D waiting-state hardening (P1-1, P2-1)

- **Decision:** a market key that is not due yet must produce **zero**
  provider calls. **A11D stays `IMPLEMENTATION COMPLETE / REVIEW_PENDING`
  and is not self-accepted.** Same branch
  `a11d-forward-runtime-ingestion`, same PR #21, no new PR, not merged. No
  migration, no schema change, no new event type, lifecycle state or
  disposition, no new provider, no lower timeframe. A11C is untouched.
- **P1-1 — a not-due key still reached a provider.** `_window()` began at
  `end_key = start_key` and advanced only while *later* bars were closed,
  so it returned the degenerate window `[start, start]` whenever the owed
  key's own bar had not closed. With `next_market_key = 10:00`, `H1` and
  `reference_time = 10:30`, the 10:00 bar closes at 11:00 and is not due —
  yet crypto called `get_bounded_history()` for it and cross-asset called
  `gateway.fetch(..., limit=1)`. The forming row was filtered out
  afterwards, so the **durable event stream stayed correct**; the request
  itself was the defect. It contradicted A11C's `WAITING / NOT_DUE`, spent
  provider quota before evidence could exist, added avoidable rate-limit
  pressure, and meant an A11E controlled poll a minute before bar close
  would make a request that could not possibly advance state.
  **Fix (the reviewer's option A, the smaller one).**
  `advance_forward_signal()` returns immediately after its initial
  rebuild when `snapshot.waiting_for_market_key is not None`. The rule is
  **A11C's own** — `classify_absence()` returns `WAITING_NOT_DUE` exactly
  when `expected_close_time(key, timeframe) > reference_time` — so it is
  read from the snapshot rather than re-derived in A11D, and nothing in
  the resolver, policy or lifecycle was modified.
  **A non-call is not modelled as a failed call.** No
  `acquisition_request_id` is minted, because none was ever needed, and
  `failure` stays absent because nothing failed. `IngestionResult.acquisition`
  is therefore `AcquisitionOutcome | None`, with `None` meaning "no
  provider call occurred" and a `provider_called` property reading it;
  inventing a placeholder outcome would have required a fabricated
  `provider_as_of` instant for an observation that never happened. No
  coverage event, no evidence event, no `EVIDENCE_UNAVAILABLE`, no
  lifecycle event, and no second transaction: the `WAITING` result stays
  ephemeral and unpersisted exactly as A11A §6.5b requires, which is why
  no `WAITING` event type exists in the frozen vocabulary.
  **Defence in depth:** `_window()` now refuses a start key whose bar has
  not closed instead of silently returning `[start, start]`.
  `advance_forward_signal()` never reaches it, so this only fires for a
  caller that bypasses the `WAITING` check — a programming error, not a
  market condition — and it makes "no provider call for a not-due key"
  structural rather than a downstream consequence of the forming-bar
  filter. Regressions assert the provider/gateway fake recorded **zero**
  calls, not merely that no event was written.
  **Both sides of the boundary are proved with exact UTC instants.** The
  crypto fixture's first admissible key is `2024-06-01T01:00:00Z` on an H1
  grid, closing `02:00:00Z`: at `01:59:59.999Z` there is no provider call,
  no `acquisition_request_id`, no coverage, no evidence event, the stored
  event count is unchanged and `waiting_for_market_key` equals that key;
  at `02:00:00Z` exactly the normal acquisition path runs and asks for
  that one key, inclusive on both ends. At the acquisition boundary the
  reviewer's own instants are used directly — an H1 bar opening
  `2024-06-03T10:00:00Z` closes `11:00:00Z`, so `10:59:59.999Z` is refused
  with the gateway untouched and `11:00:00Z` is allowed. Cross-asset has
  the same pair, and at the close instant the conservative
  bars-without-coverage semantics are unchanged. An early poll followed by
  a due poll yields exactly **one** provider call, one coverage row and a
  gapless sequence.
- **One existing proof's clock was moved, not its claim.** D182's
  three-acquisitions-three-rows regression used `reference_time = key +
  H1`, which leaves the signal in `WAITING` once the first cycle has
  ingested `key`; cycles two and three would now correctly short-circuit.
  The reference time moved to `key + 3 * H1` so a **due** key is still
  owed, and the test proves the same thing: three genuine acquisitions
  record three coverage rows with three distinct ids, one
  `EVIDENCE_INGESTED`, and a gapless replay.
- **P2-1 — contradictory current-facing statements in the `docs/ROADMAP.md`
  A11 row.** It still said "still absent are provider acquisition, runtime
  opportunity/signal ingestion, runtime route integration..." and, later,
  "Still correctly absent for A11: no acquisition or provider execution, no
  runtime ingestion, no API...". Both were stale after A11D. The row now
  separates **implemented in A11D / review-pending** — automatic
  opportunity/signal capture at the accepted runtime analysis boundaries,
  provider-backed callable acquisition, forward evidence ingestion, the
  runtime route integration side effects and atomic resolver/event
  persistence — from **still absent**: any autonomous scheduler, worker or
  polling loop, the controlled A11E live smoke, provider SLO and
  operational hardening, analytics, metrics, UI, the public performance API
  and all A12/A13 functionality. The D179-era sentence is now time-qualified
  rather than deleted. **A11 = `ACTIVE / NOT COMPLETE`; A11D =
  `IMPLEMENTATION COMPLETE / REVIEW_PENDING`; A11E = `NOT STARTED`.
  Acceptance is not recorded.**
- **Preserved:** the frozen `requested_window_start`/`_end` meaning; the
  Binance `[start, end)` translation; cross-asset count-only bars yes /
  coverage no; crypto `validate_sequence()` gap rejection;
  `lock_signal_for_update()` before the stream reload; concurrent conflict
  handling; one `acquisition_request_id` per **real** provider call and
  retry idempotency; process-env-only `VSIGNAL_FORWARD_TRACKING_ENABLED`;
  sanitized route failures; the cross-asset endpoint route proofs; mixed
  provider provenance; signal/opportunity atomicity; own-timeframe-only
  acquisition with no lower-timeframe path; the
  provider-failure/no-watermark semantics; and the provider call staying
  outside the write transaction whenever one actually occurs.
- **Tests:** 642 focused forward-tracking (up from 634, 0 skipped); 160
  `tests/trading_modes`; 990 crypto v3 / cross-asset / multi-strategy /
  trading-modes; 955 A10 historical; the research guards unchanged; full
  engine suite **4,560 passed, 0 skipped** against a real disposable
  Postgres. `ruff check .` clean, `git diff --check` clean. Every provider
  transport remains a fake or a mock HTTP transport: **zero live provider
  requests, zero quota consumed, and no production database contacted.**
- **Scope:** no live provider request, no A11E smoke, no scheduler, worker
  or autonomous polling, no A12/A13, no analytics, UI or metrics, no
  protected research or holdout access, no A10 replay, no migration or
  schema change. The A10 sealed report remains byte-identical at
  `6c362468c130a0d4201b9fc8717b5b5f1b07e531131e795ef9ef5c091d912a8c`. The
  Neon credential exposed in D181 scrollback is not printed, quoted or
  committed here and does not appear in the diff; rotation remains the
  owner's separate action.

### D185 — A11D external acceptance: forward runtime capture, acquisition and ingestion

> **Superseded in part by D186.** This record is retained as written. An
> independent source re-review after it was committed found three
> unresolved issues (one P1, two P2), so **the PASS recorded below is not
> technically valid as it stands** and A11D is **not** accepted on the
> strength of it. The findings are fixed in D186 and A11D is
> `IMPLEMENTATION COMPLETE / ACCEPTANCE PENDING RE-REVIEW`. The scope and
> exclusion statements below remain the intended shape of an A11D
> acceptance; the verdict does not.

- **Decision:** record the external acceptance of A11D. **A11D =
  `COMPLETE / ACCEPTED`.** Docs-only: no executable, test, migration or
  schema change, and the executable diff against the reviewed head is
  **zero**. PR #21 stays open and unmerged; merge authorization is a
  separate owner action.
- **Reviewed implementation head:**
  `f4c375759fee47862a092c2ff4aea1fd49ceada7`, base
  `cdf7bb93f0d5f403fc5fa3a0f77e76d447d5e908`, branch
  `a11d-forward-runtime-ingestion`.
- **Acceptance gate:** CI run **40351708180 = completed / success** for
  that exact SHA — engine **4,560 passed / 0 skipped**, web **463 unit
  tests** and **55 Playwright tests** passed, Vercel engine and web both
  success.
- **Verdict:** **PASS**, `P0 = 0 / P1 = 0 / P2 = 0`. Every A11D finding
  through D184 is closed.
- **Implementation evidence at acceptance:** 642 focused
  `forward_tracking` tests; 160 `tests/trading_modes` in the stated
  acquisition selection; 990 crypto v3 / cross-asset / multi-strategy /
  trading-modes regression; 955 A10 historical; **4,560** full engine
  tests, **0 skipped**.

**What the acceptance covers** — the runtime wiring from the
already-accepted A11 pure and persistence core into the two A11 v0.1
observed analysis surfaces, plus the controlled callable
evidence-ingestion boundary:

1. **Automatic decision capture** at crypto v3
   `decision-support-analysis-v0.3` and the current
   `cross-asset-analysis-v0.1`: server-owned capture *after* the
   authoritative artifact exists, with no re-running of features,
   strategy evaluation, AUTO routing or risk, no client-authored forward
   identity, and only the five frozen opportunity dispositions. Legacy
   crypto v1/v2 remain outside A11 v0.1.
2. **Signal/opportunity atomicity:** one durable opportunity per frozen
   opportunity identity; retries do not inflate the population;
   concurrent equivalent requests stay idempotent; a `TRACKED_SIGNAL`
   opportunity and its `ForwardSignal` commit together, so no successful
   `TRACKED_SIGNAL` opportunity can exist without its matching signal;
   the first sealed tracking-slot plan still wins; and no
   `SLOT_ALREADY_SEALED` disposition was invented.
3. **Crypto runtime capture mapping:** actionable complete plan →
   `TRACKED_SIGNAL`; genuine `NO_TRADE` → `NO_TRADE`;
   unavailable/incomplete strategy or risk plan →
   `ANALYSIS_UNAVAILABLE`; already expired at seal →
   `PLAN_ALREADY_EXPIRED`. The sealed signal is derived from the
   already-produced runtime artifact.
4. **Cross-asset runtime capture:** actionable intraday
   `M1/M5/M15/M30/H1/H4` → `TRACKED_SIGNAL`; actionable `D1` OHLC and
   `DAILY_REFERENCE` → `SURFACE_NOT_TRACKABLE`; `NO_TRADE` → `NO_TRADE`;
   unavailable/incomplete plan → `ANALYSIS_UNAVAILABLE`; already expired
   → `PLAN_ALREADY_EXPIRED`; and **no manufactured midnight timestamp**.
5. **Internal route integration** on `GET /api/v3/analysis/{symbol}`,
   `POST /api/v1/cross-assets/analysis/deterministic` and `POST
   /api/v1/cross-assets/analysis`: public response contracts unchanged, no
   forward identity or outcome field exposed, and a tracking failure
   sanitized as `FORWARD_TRACKING_UNAVAILABLE` with no raw database error
   or connection text returned.
6. **Write-enable trust boundary:** `VSIGNAL_FORWARD_TRACKING_ENABLED` is
   default-off, read from the **process environment only**, never
   inferred from `DATABASE_URL`, so a shared local `.env` cannot silently
   enable durable tracking writes. **This acceptance does not assert that
   any deployment currently has the flag enabled.**
7. **Callable forward ingestion:** `advance_forward_signal()` as one
   controlled acquisition/ingestion attempt — no scheduler, no worker, no
   autonomous polling loop. The provider call occurs outside the durable
   write transaction. The write phase locks the existing `forward_signals`
   row **first**, reloads the current signal and event stream under that
   lock, appends a qualifying `ACQUISITION_COVERAGE` first, feeds the
   current durable stream to the accepted A11C resolver, appends the
   resolver delta atomically, and preserves gapless event sequencing.
8. **`WAITING / NOT_DUE` (D184):** when the A11C snapshot reports
   `waiting_for_market_key`, A11D performs zero provider calls, creates
   zero acquisition identity, and emits zero `ACQUISITION_COVERAGE`, zero
   `EVIDENCE_UNAVAILABLE` and zero evidence or lifecycle events, with no
   second write transaction. `WAITING` remains ephemeral. At the exact
   canonical bar-close instant the key becomes due and normal acquisition
   is allowed.
9. **Crypto acquisition:** reuses the existing Binance Spot acquisition
   stack and adds **no second Binance provider adapter**; uses the
   signal's own timeframe only, with no lower-timeframe inference or
   fetch, no tick resolution, no synthetic candle, no interpolation and
   no forward fill. The additive bounded history boundary translates the
   provider-neutral inclusive canonical keys `[K_start, K_end]` into the
   accepted provider convention `[start_ms, end_ms)` with `end_ms =
   K_end + one canonical timeframe interval`, while the persisted
   normalized facts remain `requested_window_start = K_start` and
   `requested_window_end = K_end`, both inclusive.
10. **Binance close-time normalization:** the provider's `open + interval
    - 1ms` convention is normalized to the A11 evidence contract `open +
    interval` for `ForwardEvidenceBar`, and the provider's own closedness
    is still respected.
11. **Crypto coverage:** for crypto only, the bounded provider request can
    yield a durable `ACQUISITION_COVERAGE` under the frozen P1-35
    request-window semantics. The request window is the **actual
    normalized provider request scope** — not a desired range
    masquerading as a request, not the oldest returned bar, not the newest
    returned bar, and not the response span. `coverage_watermark` is the
    latest successfully covered canonical key the response proves. An
    empty or failed response yields no coverage. The accepted Binance
    sequence validator remains gap-rejecting.
12. **Cross-asset acquisition:** genuine returned bars may become
    `EVIDENCE_INGESTED` for the exact verified instrument/timeframe
    capability only, with no instrument or timeframe substitution, no
    unverified capability promotion and no new provider. Because the
    accepted count-only adapters expose no bounded canonical-key request
    interval, **no `ACQUISITION_COVERAGE` is emitted from those
    acquisitions**, so a returned `K0`/`K2` pair cannot itself certify a
    missing `K1` as a market gap; unproven keys remain
    `EVIDENCE_UNAVAILABLE`, or session-policy uncertainty as applicable.
    This conservative behaviour is accepted for A11D v0.1.
13. **Provider failure:** a timeout, rate limit, auth or config failure,
    malformed response or provider unavailability advances no coverage,
    emits no `ACQUISITION_COVERAGE`, cannot certify `GAP_RECORDED`, and
    cannot manufacture a TP, SL or `EXPIRED` verdict through fake
    completeness.
14. **One row per acquisition:** each real provider call receives one
    server-owned `acquisition_request_id`; a new call gets a new id;
    retrying the persistence of the **same** outcome reuses its id and
    stays idempotent. Coverage idempotency is one row per *acquisition*,
    not one row per distinct returned result.
15. **Concurrent ingestion:** the existing `forward_signals` row lock is
    reused and taken **before** the stream reload in the durable phase,
    with no second locking architecture; concurrent writers cannot both
    resolve against a stale stream; the event sequence stays gapless;
    differing evidence for the same owed key cannot silently become two
    unconflicted source-of-truth facts; and the accepted
    `EVIDENCE_CONFLICT` semantics remain authoritative.
16. **Provider provenance:** one signal's event stream may legitimately
    carry mixed provider provenance, and a later provider cannot
    overwrite a different digest for an already-stored market key.
17. **Route/API compatibility:** proven for crypto v3, the cross-asset
    deterministic endpoint and the cross-asset explanation endpoint.
    Tracking remains an invisible internal persistence side effect, and no
    A12 performance surface is introduced.
18. **Database/schema:** no new migration;
    `0006_a11b_forward_tracking` remains the forward persistence revision;
    no `forward_signal_state`; no new table or column.

**What the acceptance explicitly does NOT cover** — and must not be
overstated: a live provider smoke; real Binance availability in the
current deployment; real Twelve Data, cTrader or other cross-asset
provider availability in the current deployment; provider latency or
SLOs; production provider quota behaviour; production entitlement
behaviour; any scheduler; any worker; autonomous polling; automatic
lifecycle advancement over time; deployment operational monitoring;
circuit breakers; production caching; notification delivery; controlled
forward-observation evidence; A11E; analytics; Signal Coverage
calculation; TP-vs-SL analytics; Resolution Rate analytics; PnL;
expectancy; Sharpe; profitability; any global VSignal accuracy number;
live predictive accuracy; UI; a public performance API; A12; A13.

**A11D acceptance says the runtime capture/acquisition/ingestion
machinery is correct enough to proceed to controlled A11E validation. It
does not say forward performance has been established.**

- **Resulting status:** A10 = `COMPLETE / ACCEPTED` (D167); A11A =
  `COMPLETE / ACCEPTED` (D168); A11B = `COMPLETE / ACCEPTED` (D172);
  A11C = `COMPLETE / ACCEPTED` (D179); **A11D = `COMPLETE / ACCEPTED`
  (D185)**; A11E = `NOT STARTED / NEXT`; **A11 = `ACTIVE / NOT
  COMPLETE`**; A12 = `LOCKED / FUTURE`; A13 = `LOCKED / FUTURE`. A11
  overall is **not** complete and A12 is **not** unlocked.
- **Scope of this pass:** documentation only — `docs/DECISIONS.md`,
  `CURRENT_PHASE.md`, `README.md`, `docs/ROADMAP.md` and
  `docs/A11_FORWARD_SIGNAL_LIFECYCLE_DESIGN.md`. No executable, test,
  migration or schema change; no version bump; no provider request; no
  production database contact; no A11E smoke; no A10 replay; no protected
  research or holdout access. The D181/D182/D183/D184 records are left
  intact and this acceptance is recorded after them. The A10 sealed
  evidence remains byte-identical at
  `6c362468c130a0d4201b9fc8717b5b5f1b07e531131e795ef9ef5c091d912a8c`. The
  Neon credential exposed in D181 scrollback is not printed, inspected or
  recorded here, and no secret value appears in this record; its rotation
  remains an owner action if not already completed.

### D186 — A11D post-acceptance correction (P1-1, P2-1, P2-2)

- **Decision:** an independent source re-review of the D185 acceptance
  found three unresolved issues. They are fixed here, **D185's record is
  retained** with a superseding note rather than rewritten, and
  **A11D = `IMPLEMENTATION COMPLETE / ACCEPTANCE PENDING RE-REVIEW`**: the
  D185 PASS is **not** technically valid as it stands and is not claimed
  to be. Not self-accepted. Same branch
  `a11d-forward-runtime-ingestion`, same PR #21, no new PR, not merged.
  A11A/A11B/A11C stay frozen; no new provider, schema, migration,
  scheduler, live smoke or UI, and no unrelated change.
- **P1-1 — a terminal signal re-polled at the resolving instant raised.**
  This is a defect **introduced by D184**. That pass short-circuited on
  `snapshot.waiting_for_market_key`, which the resolver sets from
  `classify_absence()`. But `_resolve_forward()` returns at a **terminal**
  lifecycle state *before* it classifies the next key, so a resolved
  signal reports **no** waiting key while `expected_next_market_key` has
  already advanced past the bar that resolved it. Calling
  `advance_forward_signal()` again at that same `reference_time` therefore
  skipped the short-circuit, reached `_window()` with an undue K1, and
  raised `ForwardTrackingError` — turning a harmless duplicate poll into
  an error. Nothing was wrong: the owed key simply was not due.
  **Fix:** the guard now tests the condition itself —
  `expected_close_time(expected_next_market_key, timeframe) >
  reference_time` — rather than the resolver field that expresses it. The
  two coincide for a live signal and diverge only for a terminal one, so
  this is one rule, the same predicate `classify_absence()` and
  `_window()` already use, and A11C is untouched. The retry is now a
  genuine no-op: no provider request, no `acquisition_request_id`, no
  event, no second transaction, event count and gapless sequence
  unchanged, lifecycle still `RESOLVED`.
  **Legitimate due late-evidence ingestion is preserved**, and proved
  separately: once K1 has closed it is due, the normal path runs, the
  provider is asked, and A11C's own terminal rule — late evidence never
  reopens a terminal state — is what ignores the bar, exactly as before.
  Regression against **real disposable Postgres**.
- **P2-1 — a rejection reported a provider call that never happened.**
  `CrossAssetForwardAcquisition.acquire()` minted
  `acquisition_request_id = uuid4().hex` *before* resolving the
  capability, so an unverified instrument/timeframe cell — which fails
  closed without touching any transport — still returned an outcome
  stamped with an acquisition identity, and
  `IngestionResult.provider_called` reported `True` while the gateway had
  recorded **zero** calls. The id names a real outbound call; this
  manufactured one for a request that never left the process.
  **Fix:** the id is minted only immediately before the real
  `gateway.fetch(...)` call, the capability-rejection outcome carries
  `acquisition_request_id=None`, and `provider_called` reads the id rather
  than mere presence of an outcome. **A genuine failed provider call keeps
  its id** — a call that was issued and then timed out, was rate limited
  or returned a malformed payload is a real acquisition, and that is
  proved alongside the rejection case. Coverage identity is unaffected:
  `_coverage_key()` is only reached when a watermark was proven, which a
  rejection never does.
  The regression also stopped hardcoding an instrument name: the
  unverified cell is now chosen dynamically from the registry, because
  every EURUSD intraday cell is verified and other instruments are
  verified through cTrader or Massive, so a fixed name silently stops
  exercising the rejection path as the registry grows. XAGUSD M5, for
  instance, is a verified cTrader cell today.
- **P2-2 — the A11D gate contradicted the accepted behaviour.** The A11D
  gate in `docs/A11_FORWARD_SIGNAL_LIFECYCLE_DESIGN.md` still required
  that "sealing failure must not fail the user-facing analysis response" —
  degrade-open — while the implemented and reviewed behaviour is
  deliberately the opposite: a successfully computed decision must not
  escape tracking, so a tracking failure **fails closed** as HTTP 500 with
  the sanitized `FORWARD_TRACKING_UNAVAILABLE` and no raw database error
  or connection text. The gate now records that, noting that the
  compatibility property which does hold is the **byte-identical response
  body and schema** of a successful analysis with tracking on and off,
  proven by test. **No runtime policy changed**, and every other surface
  already described the fail-closed behaviour correctly.
- **D184's record is left as written.** Its diagnosis and its
  `WAITING / NOT_DUE` requirements all stand; only the *implementation
  predicate* was too narrow, and that correction is recorded here rather
  than by editing D184.
- **Tests:** 647 focused forward-tracking (up from 642, 0 skipped),
  including the real-Postgres terminal-retry regression, the due
  late-evidence counterpart, the capability-rejection and
  issued-then-failed provider-call pair, and the `provider_called`
  semantics. 160 `tests/trading_modes`; 990 crypto v3 / cross-asset /
  multi-strategy / trading-modes; 955 A10 historical; 83 research guards;
  full engine suite **4,565 passed, 0 skipped** against a real disposable
  Postgres. `ruff check .` clean, `git diff --check` clean. Every provider
  transport remains a fake or a mock HTTP transport: **zero live provider
  requests and zero quota consumed.**
- **Scope:** no live provider request, no A11E smoke, no scheduler, worker
  or autonomous polling, no A12/A13, no analytics, UI or metrics, no
  protected research or holdout access, no A10 replay, no migration or
  schema change, no version bump. Disposable Postgres only; **no
  production database was contacted.** The A10 sealed report remains
  byte-identical at
  `6c362468c130a0d4201b9fc8717b5b5f1b07e531131e795ef9ef5c091d912a8c`. The
  Neon credential exposed in D181 scrollback is not printed, quoted or
  committed here and does not appear in the diff; rotation remains the
  owner's separate action.
- **Resulting status:** A11A = `COMPLETE / ACCEPTED` (D168); A11B =
  `COMPLETE / ACCEPTED` (D172); A11C = `COMPLETE / ACCEPTED` (D179);
  **A11D = `IMPLEMENTATION COMPLETE / ACCEPTANCE PENDING RE-REVIEW`**
  (D181 implementation; D182/D183/D184 hardening; D185 acceptance recorded
  then corrected; D186 closes the three re-review findings); **A11E =
  `NOT STARTED`** and not authorized until A11D acceptance is re-recorded;
  **A11 = `ACTIVE / NOT COMPLETE`**; A12 and A13 = `LOCKED / FUTURE`.

### D187 — A11D final external acceptance: forward runtime capture, acquisition and ingestion

- **Decision:** record the final external acceptance of A11D. **A11D =
  `COMPLETE / ACCEPTED`.** This is the authoritative acceptance record and
  supersedes the corrected D185 one. Docs-only: zero executable, test,
  migration, schema or research change. PR #21 stays open and unmerged;
  merge authorization is a separate owner action.
- **Accepted implementation SHA:**
  `aff1bd175d20d2ffcf67027a8178c52447f926f4`, branch
  `a11d-forward-runtime-ingestion`, verified to still be PR #21's head at
  the time of recording.
- **Acceptance gate:** CI run **40361926603 = completed / success** for
  that exact SHA — engine **4,565 passed, 0 skipped**; web **463 unit
  tests**; **55 Playwright tests**; `Vercel – vsignal-engine` success and
  `Vercel – vsignal-web` success (combined commit status `success`).
- **Verdict:** **PASS**, `P0 = 0 / P1 = 0 / P2 = 0`.
- **The three D186 findings passed external source re-review:**
  1. a terminal immediate retry is a no-op when the next canonical bar is
     not due, while genuinely due late evidence remains admissible for
     ingestion without reopening a terminal outcome;
  2. a cross-asset capability rejection no longer creates a false
     acquisition identity or reports a provider call, and actual failed
     provider requests retain their ids;
  3. the A11D gate correctly documents the sanitized fail-closed tracking
     failure behaviour.
- **Accepted scope** — the runtime wiring from the already-accepted A11
  pure and persistence core into the two A11 v0.1 observed analysis
  surfaces, plus the controlled callable evidence-ingestion boundary, as
  enumerated in the D185 record's eighteen items, which remain the
  intended shape of an A11D acceptance and are now carried by this
  verdict: automatic decision capture at crypto v3
  `decision-support-analysis-v0.3` and `cross-asset-analysis-v0.1` with no
  re-running of features, strategy, AUTO routing or risk and only the five
  frozen dispositions; signal/opportunity atomicity with first-sealed-plan
  precedence; both capture mappings, including cross-asset `D1` and
  `DAILY_REFERENCE` as `SURFACE_NOT_TRACKABLE` and no manufactured
  midnight; the internal route side effects on the three endpoints with
  unchanged public contracts, no forward field exposed and a tracking
  failure sanitized as a fail-closed `FORWARD_TRACKING_UNAVAILABLE`
  carrying no raw database error or connection text; the default-off,
  process-env-only write-enable boundary never inferred from
  `DATABASE_URL`; the callable `advance_forward_signal()` with the
  provider call outside the durable write transaction,
  lock-before-reload, coverage-first ordering, an atomic resolver delta
  and gapless sequencing; `WAITING / NOT_DUE` and a terminal immediate
  retry both costing zero provider calls, with the exact canonical
  bar-close instant due; crypto acquisition reusing the accepted Binance
  Spot stack with no second adapter, own-timeframe-only, no
  lower-timeframe inference, tick resolution, synthetic candle,
  interpolation or forward fill; the inclusive `[K_start, K_end]` →
  `[start_ms, end_ms)` translation with `end_ms = K_end + one canonical
  interval` and inclusive persisted request facts; Binance close-time
  normalization to `open + interval` with the provider's own closedness
  respected; crypto coverage under the frozen P1-35 request-window
  semantics with a gap-rejecting sequence validator; the conservative
  count-only cross-asset behaviour where genuine bars become
  `EVIDENCE_INGESTED` but **no `ACQUISITION_COVERAGE` is emitted**, so a
  returned `K0`/`K2` pair cannot certify a missing `K1`; provider-failure
  containment; one row per acquisition with retry idempotency; concurrent
  ingestion with authoritative `EVIDENCE_CONFLICT`; mixed provider
  provenance with no digest overwrite; route/API compatibility with no A12
  surface introduced; and no new migration, no `forward_signal_state`, and
  no new table or column.
- **Explicit exclusions — this acceptance does NOT cover:** a controlled
  live provider smoke; production provider reliability or availability
  (Binance, Twelve Data, cTrader, Massive, FMP or any other); provider
  quotas, latency or SLOs; production entitlement behaviour; autonomous
  polling; any scheduler; any worker; automatic lifecycle advancement over
  time; deployment operational monitoring; circuit breakers; production
  caching; notification delivery; controlled forward-observation evidence;
  A11E; metrics; analytics; Signal Coverage; TP-vs-SL; Resolution Rate;
  PnL; expectancy; Sharpe; profitability; any global VSignal accuracy
  number; live predictive accuracy; forward performance of any kind; UI;
  any public performance API; A12; and A13.
- **No claim is made that production forward tracking is enabled.**
  `VSIGNAL_FORWARD_TRACKING_ENABLED` is default-off and read from the
  process environment only; this acceptance says nothing about whether any
  deployment currently sets it.
- **A11D acceptance says the runtime capture/acquisition/ingestion
  machinery is correct enough to proceed to controlled A11E validation. It
  does not say forward performance has been established.**
- **Historical records preserved:** D181 (implementation), D182, D183 and
  D184 (hardening), **D185 (the first acceptance, retained with its
  superseding note)** and D186 (the post-acceptance correction) are all
  left as written. D187 is appended after them as the authoritative
  acceptance; the D185 note stands, since that verdict was genuinely not
  valid as it stood.
- **Resulting status:** A10 = `COMPLETE / ACCEPTED` (D167); A11A =
  `COMPLETE / ACCEPTED` (D168); A11B = `COMPLETE / ACCEPTED` (D172);
  A11C = `COMPLETE / ACCEPTED` (D179); **A11D = `COMPLETE / ACCEPTED`
  (D187)**; **A11E = `NOT STARTED / NEXT`**, authorized by this
  acceptance; **A11 = `ACTIVE / NOT COMPLETE`**; A12 = `LOCKED / FUTURE`;
  A13 = `LOCKED / FUTURE`. A11 overall is **not** complete and A12 is
  **not** unlocked.
- **Scope of this pass:** documentation only — `docs/DECISIONS.md`,
  `CURRENT_PHASE.md`, `README.md`, `docs/ROADMAP.md` and
  `docs/A11_FORWARD_SIGNAL_LIFECYCLE_DESIGN.md`. No executable, test,
  migration, schema or research change; no version bump; no provider
  request; no production database contact; no A11E smoke; no A10 replay;
  no protected research or holdout access; no manual production runtime
  deployment. The A10 sealed evidence remains byte-identical at
  `6c362468c130a0d4201b9fc8717b5b5f1b07e531131e795ef9ef5c091d912a8c`. The
  Neon credential exposed in D181 scrollback is not printed, inspected or
  recorded here, and no secret value appears in this record; its rotation
  remains an owner action if not already completed.

### D188 — A11E controlled forward smoke: bounded operator, partial live evidence

- **Decision:** implement the A11E controlled-forward-smoke operator, run
  the single authorized bounded live smoke, and record its evidence
  honestly. **A11E = `IMPLEMENTATION / REVIEW PENDING`, and the live run
  is `BLOCKED — EVIDENCE INCOMPLETE`.** Not self-accepted. A11A/A11B/A11C
  frozen; **A11D stays `COMPLETE / ACCEPTED` (D187)**. No new provider, no
  migration, no schema change, no scheduler, worker or polling, no UI,
  analytics, metric or public API, no A12/A13.
- **Entry gate:** post-merge `main` CI run **40367277320 =
  completed/success** for exact
  `f312c24602b06829207d2f71ed38825d84ffefca` (engine and web), the merge
  commit of PR #21. Branch `a11e-controlled-forward-smoke`, Issue #22; no
  duplicate branch, issue or PR.
- **Operator:** `services/engine/scripts/a11e_controlled_forward_smoke.py`
  with five subcommands — `plan`, `preflight` and `replay` offline and
  making **zero** requests, `observe` and `advance` live. The safety
  primitives are in the new `app/forward_tracking/runtime/smoke.py` so
  they are directly testable, and a boundary test asserts **no accepted
  `app/forward_tracking` module imports them**, so A11A–D behaviour is
  unchanged.
  The operator reuses the accepted A11D `crypto_capture`,
  `cross_asset_capture`, `capture_forward_decision`,
  `CryptoForwardAcquisition`, `CrossAssetForwardAcquisition`,
  `advance_forward_signal` and `rebuild`. It adds no provider adapter: the
  accepted `BinanceSpotProvider` and `TwelveDataCrossAssetProvider` are
  given an injected counted client, the same injection their existing
  tests use.
- **The budget is enforced at the transport, not estimated.**
  `CountingTransport.handle_request()` charges **before** the request is
  sent, so a 429, a timeout and each internal Binance pagination page all
  cost budget; counting resolved events would undercount exactly the cases
  that burn quota. The ceiling is `MAX_SMOKE_REQUESTS = 12` for the whole
  run and cannot be raised — a larger cap is refused at construction.
  Spend is persisted to a ledger file, because each subcommand is its own
  process and an in-memory counter would hand every invocation a fresh
  ceiling.
  **One defect was found by test and fixed:** `BudgetExhausted` was an
  `Exception`, so the accepted acquisition's `except Exception` handler
  absorbed it and recorded a durable `EVIDENCE_UNAVAILABLE` event claiming
  the market could not be observed, when in truth the operator's own
  ceiling had stopped the request. It is now a `BaseException` — like
  `KeyboardInterrupt` — so it passes through the accepted handler, unwinds
  the attempt and leaves no event behind. A regression asserts an empty
  event stream after exhaustion.
- **Database isolation.** The target is read **only** from
  `VSIGNAL_SMOKE_DATABASE_URL`; the ambient `DATABASE_URL`, which points
  at managed production on this machine, is never read for the run, so
  production cannot be reached even by misconfiguration. The smoke URL is
  classified by **host alone** against an allow-list (`localhost`,
  `127.0.0.1`, `::1`, `*.localhost`, `*.test`) and refused otherwise —
  allow-list, not block-list, so an unknown managed host is protected by
  default. An empty or unparseable URL fails closed. The refusal message
  contains neither the URL nor the password, and the production host is
  printed nowhere: `preflight` reports its **classification** only.
- **Redaction.** The ledger records method, host, path, outcome and
  timestamp — no query string (where Twelve Data and Alpha Vantage keys
  travel), no header, no body, no payload. A provider exception is
  recorded by class name only, because its message can quote the full URL
  and therefore the key; a regression uses a deliberately leaky message.
- **Crypto v3 is BLOCKED: the provider is unreachable.**
  `api.binance.com` resolves and general egress works
  (`api.github.com` → 200), but TLS to `api.binance.com:443` fails
  immediately with `SSL_ERROR_SYSCALL`, and the operator's own attempt
  raised `ConnectError` in 0.23 s. This is a network-level block, not a
  defect in the accepted stack and not a credential problem. Crypto v3
  needs Binance for both its analysis history and its reference quote, so
  the entire crypto surface is unobservable in this environment.
  **No endpoint was substituted.** Binance publishes regional mirrors and
  pointing the accepted configuration at one would probably have worked —
  that is exactly the capability substitution A11E forbids, so crypto is
  recorded as untested rather than quietly re-routed.
  `demo.ctraderapi.com` is also unreachable, so the cTrader-verified
  cross-asset cells are untested for the same reason.
- **Cross-asset produced one genuine sealed signal.** `EURUSD M5`, a
  **verified** `INTRADAY_CANDLES` Twelve Data cell in the accepted
  registry (asserted by test, not assumed), with FX open on a Monday.
  One live decision through the accepted `CrossAssetAnalysisService`
  sealed opportunity `cc6609fd…6950510` as **`TRACKED_SIGNAL`** and signal
  **`581375efdcccd3823743405ffc232fd55838d1bcea40bc89c03d0979ffcf8a63`**
  (`forward-signal-v0.1`). The causal cut is observable and correct: the
  analysis bar opens 17:35 and closes 17:40, the seal is at 17:44:31, so
  the first admissible canonical key is the next whole bar open,
  **17:45:00** — never the bar the decision was made on — and `expires_at`
  is the SCALPING three-hour horizon, 20:40.
- **The `WAITING / NOT_DUE` rule was confirmed live.** An `advance` at
  17:45:03, with the owed bar still forming, made **zero** provider
  requests, wrote **zero** events, left the budget untouched and reported
  `waiting for 17:45:00`. That invocation appears nowhere in the ledger,
  because it correctly made no request. This is the D184/D186 behaviour
  demonstrated against a real provider rather than a fake.
- **No real bar was ingested, and no outcome was resolved.** Two
  `advance` attempts after the bar closed (17:51:31 and 17:52:11) each
  made exactly one request and each got `HTTP 200`, but the responses
  contained **no closed bar at 17:45**. The accepted resolver therefore
  recorded `SESSION_UNVERIFIED` for that key and nothing else. Every
  conservative property held: **no** `ACQUISITION_COVERAGE` (correct — the
  count-only cross-asset adapters may never emit one, per D183), **no**
  `GAP_RECORDED`, **no** fabricated bar, coverage, outcome or resolution,
  fail-closed rather than guessing the session, and the retry appended
  **0** events, so it was idempotent. A plausible but **unverified**
  explanation is that the Twelve Data tier in use lags the newest one or
  two intraday bars; confirming it would have required requests beyond the
  ceiling, so it is recorded as an open question, not a conclusion.
- **Replay satisfies the reconstructibility gate.** Every observed state
  is rebuilt offline from the append-only stream with no provider access;
  the sequence is gapless; the stream digest is
  `ee7e65ee8f8075589df67620280d9835dc503436f22042c0dfc5e06f65f728ec`
  (`4f53cda1…202b945` at seal, before any event). Because no bar was
  ingested, the replay legitimately shows no ingested key, no evaluated
  key, no coverage watermark and no provenance.
- **Budget: 12 of 12, never exceeded, then failed closed.** One crypto
  attempt, eight environment diagnostics and three Twelve Data requests.
  Entries 2–9 were made with `curl` during diagnosis, before the
  cross-asset path existed, and were appended to the ledger **by hand** so
  it accounts for every outbound attempt to a provider host rather than
  only the transport-charged ones; that is disclosed in the evidence
  report rather than omitted. None carried an API key or returned market
  data.
- **Gates NOT met, recorded as limitations and not as passes:** crypto v3
  live observation; a real closed bar ingested on any surface; a bar
  evaluated against barriers; any resolved forward outcome (TP, SL,
  `EXPIRED`, `AMBIGUOUS`); `ACQUISITION_COVERAGE` observed live;
  `GAP_RECORDED`, `EVIDENCE_CONFLICT` or mixed provenance observed live;
  cTrader cells exercised; the Twelve Data lag hypothesis confirmed; and
  the route-level hook exercised live — deliberately not run, because it
  resolves its engine from the protected production database, and the
  route seam is already covered by the A11D route tests.
- **A complete A11E still needs** a second authorized run with a fresh,
  explicitly re-authorized budget, plus either egress to
  `api.binance.com` or a cross-asset tier that publishes the just-closed
  intraday bar. A full observation realistically costs more than 12
  requests: one seal, several advances spaced one bar apart, then a
  resolution.
- **Tests:** 32 focused A11E tests covering transport-level budget
  accounting (including failures, exceptions and pagination), ledger
  persistence across invocations, the frozen ceiling, dry-run zero calls,
  the positive-budget requirement, database-target acceptance and refusal
  including unparseable input, redaction of query strings, headers and
  exception messages, the frozen plans' immutability from the command
  line, the cross-asset shim's refusal of every other provider, the
  import boundary against accepted code, and the operator's own
  observe/advance/replay wiring against a mock HTTP transport and real
  disposable PostgreSQL. 683 focused `forward_tracking`; 160
  `tests/trading_modes`; 830 crypto v3 / cross-asset / multi-strategy;
  955 A10 historical; full engine suite **4,601 passed, 0 skipped**.
  `ruff check .` clean, `git diff --check` clean.
- **Scope and safety:** no trade, order or position and no trading
  endpoint; no production runtime flag, deployment or configuration
  changed and `VSIGNAL_FORWARD_TRACKING_ENABLED` never set; no production
  database contacted; no research dataset or holdout access; no A10
  replay; no migration — `0006_a11b_forward_tracking` remains the forward
  revision. The A10 sealed report remains byte-identical at
  `6c362468c130a0d4201b9fc8717b5b5f1b07e531131e795ef9ef5c091d912a8c`, and
  the D167/D187 records are preserved. **No accuracy, profitability, PnL,
  TP-vs-SL, Resolution Rate or Signal Coverage figure is published.** The
  Neon credential exposed in D181 scrollback was not printed, inspected,
  logged or committed; its rotation remains an owner action.
- **Resulting status:** A10 = `COMPLETE / ACCEPTED` (D167); A11A =
  `COMPLETE / ACCEPTED` (D168); A11B = `COMPLETE / ACCEPTED` (D172);
  A11C = `COMPLETE / ACCEPTED` (D179); A11D = `COMPLETE / ACCEPTED`
  (D187); **A11E = `IMPLEMENTATION / REVIEW PENDING` with the live smoke
  `BLOCKED — EVIDENCE INCOMPLETE`**; **A11 = `ACTIVE / NOT COMPLETE`**;
  A12 and A13 = `LOCKED / FUTURE`. A11E must **not** be marked complete
  because the offline tests or CI pass.

### D189 — A11E external-review hardening (P1-1, P1-2, P2-1, P2-2)

- **Decision:** close the four findings from the external review of D188.
  **A11E stays `IMPLEMENTATION / REVIEW PENDING` with the live run
  `BLOCKED — EVIDENCE INCOMPLETE`.** Not self-accepted. Same branch
  `a11e-controlled-forward-smoke`, same PR #23, no new PR, not merged.
  **D188 is preserved as written.** A11A–A11D stay frozen; A11D remains
  `COMPLETE / ACCEPTED` (D187). No new provider, migration, schema change,
  scheduler, worker, polling, UI, analytics, metric or public API.
  **No further live provider request was made, and the exhausted 12/12
  budget was neither reset nor replenished.**
- **P1-1 — the budget reservation was not durable, and was not safe
  across processes.** D188 appended each charge to an in-memory list and
  wrote the ledger in a `finally` block. Two defects followed. A process
  killed mid-request lost its reservation entirely, so the next invocation
  was handed that budget again and the ceiling could be exceeded by
  however many attempts had been interrupted. Worse, two operator
  processes started together each read the same spent count and each
  believed the same remaining budget was theirs, so a pair could spend up
  to twice the ceiling — the ledger was consulted, but never under a lock.
  The reservation is now appended, `fsync`ed and committed **before** the
  transport is allowed to run, and the whole check-and-append executes
  under an exclusive `flock` on a sibling lock file, so it is one atomic
  step across processes. The ledger is written through a temporary file
  and renamed, so a crash mid-write cannot leave a truncated file that
  would read back as *less* spend than was really made. `spent` is always
  re-read from the ledger, never from memory, and `flush()` is gone
  because there is nothing left to flush. The ledger is now a **required**
  constructor argument rather than an optional one, closing the loophole
  where an in-memory budget could be constructed at all.
  An entry left `PENDING` means the process died in flight and **still
  costs budget** — the conservative reading, since the request may well
  have reached the provider. Each reservation carries a server-owned id so
  its outcome can be settled without relying on a sequence number that
  concurrent processes could race on.
  **Failed-attempt accounting is preserved**, and now survives a restart:
  a 429 and a transport exception are both recorded and both still cost
  budget. The accepted A11D behaviour is untouched, including
  `BudgetExhausted` remaining a `BaseException` so the accepted
  `except Exception` acquisition handler cannot absorb it into a false
  `EVIDENCE_UNAVAILABLE` event.
  **Proofs:** the ledger is read from disk *while* a request is in flight
  and already contains the `PENDING` reservation; a real subprocess is
  killed with `os._exit(9)` after reserving and before settling, and a
  restarted budget still counts it; four real subprocesses contend for a
  six-request ledger and spend **exactly** six between them, with no
  duplicate id and a contiguous sequence; and the exact-cap and
  failed-attempt cases are re-asserted after a restart. Removing the lock
  makes the concurrency proof fail, so it is load-bearing rather than
  decorative.
- **P1-2 — a local hostname is not evidence that an instance is
  disposable.** D188's only database gate was a host allow-list, and
  `127.0.0.1:5432` is exactly what an SSH tunnel, a `pgbouncer` or a cloud
  SQL proxy forwarding to managed production looks like from inside the
  process. The host check is now explicitly documented as **necessary and
  not sufficient**, and a second gate verifies the instance itself before
  any write and before any outbound provider request. Three independent
  facts are required, each failing closed:
  the server must expose **no** `neon.*` settings, which positively
  identifies a managed endpoint on the other end of a local-looking
  socket; the operator must have **stamped** the instance with an
  `a11e_disposable_marker` table that **no migration creates**, so an
  unstamped database — including a production one reached through a local
  forward — is refused; and the accepted production stores
  (`analysis_history`, `signal_journal`) must be **empty**, so even a
  stamped database holding real history is refused. A probe that fails for
  any reason is fatal rather than assumed benign.
  Stamping is a separate, explicit `init-marker` operator step, and it
  re-checks the managed-provider and production-data facts first, so the
  marker cannot be used to bless a database that should never carry one.
  The facts are gathered by `probe_instance()` into an `InstanceProbe`
  and judged by the pure `verify_disposable_instance()`, so every verdict
  is unit-testable — including the managed-endpoint case, which a real
  container cannot be made to exhibit.
  **Proofs:** the legitimate case against the real disposable PostgreSQL
  is refused while unstamped and accepted once stamped; a tunnelled
  managed instance passes the host gate and is refused by the instance
  gate; an unstamped instance, an instance holding production rows and a
  failed probe are each refused; no refusal message discloses a URL or a
  password; and `_verified_begin()` is shown to refuse before any client
  is constructed.
- **P2-1 — the evidence digest did not bind the evidence.** D188's digest
  covered only the sequence, event type, target level, market key,
  lifecycle state and idempotency key. A changed evidence open, high, low
  or close, a changed provider, a changed coverage window or watermark, a
  changed target state and a changed data semantics therefore all produced
  an **identical** digest — the digest could not do the one job an audit
  digest exists for. It is now built from the event model's **own field
  list**, so a field the accepted contract adds later is covered
  automatically rather than silently falling outside, with decimals
  rendered exactly (so `1` and `1.00` are not the same evidence) and
  `recorded_at` the single deliberate exclusion, being an append
  wall-clock rather than an evidence fact.
  **This changes no A11C resolution semantics and no historical event**;
  it only widens what the operator hashes.
  **Consequence recorded honestly:** the two digests published in the D188
  evidence report were produced by the narrower formula and **will not
  reproduce** under the current one. They are **not** recomputed, because
  the disposable instance that held that stream was destroyed at the end
  of the run and re-deriving them would require another live provider
  request — not authorized, and beyond the exhausted budget. The evidence
  report now says so in place of silently restating them, and the replayed
  *state* is unaffected; only the hash of it is.
  **Proof:** a regression asserts that changing each material field in
  turn alters the digest, that the digest is stable for the same stream
  and independent of input ordering, and that the excluded-field set is
  exactly `{recorded_at}`.
- **P2-2 — preflight read the ambient configuration for no safety
  reason, and the documentation overclaimed.** `preflight` classified
  `settings.database_url` purely to print a reassuring line; that access
  had no safety value and has been removed, so the operator now touches
  the ambient target nowhere.
  The claim that the ambient `DATABASE_URL` is "never read" was
  **inaccurate** and is corrected in the evidence report and the review
  checklist: `app.config.settings` loads it at import, as it does for any
  engine command. What is true, and what the isolation actually rests on,
  is that **no engine, session or connection is ever created from it** —
  every database call in the operator is scoped to the explicitly verified
  smoke URL. The corrected wording says that rather than the stronger
  thing that was not true.
- **Tests:** 47 focused A11E tests, up from 32 — the fifteen new ones
  covering in-flight durability, interruption after reservation,
  concurrent multi-process contention with an exact cap, failed-attempt
  accounting across a restart, the five instance-verification verdicts
  plus the real-PostgreSQL stamped and unstamped cases, the gate running
  before any client exists, refusal-message redaction, and the digest's
  material-change, stability and exclusion properties. 698 focused
  `forward_tracking`; full engine suite **4,616 passed, 0 skipped**
  against disposable PostgreSQL. `ruff check .` clean, `git diff --check`
  clean.
- **Still blocked, unchanged by this pass:** the live-evidence gates from
  D188 remain unmet — crypto v3 was never observed because
  `api.binance.com` is unreachable from the authorized environment and no
  endpoint was substituted; no real closed bar was ingested, evaluated or
  resolved; and no `ACQUISITION_COVERAGE`, `GAP_RECORDED`,
  `EVIDENCE_CONFLICT` or mixed provenance was observed live. A second
  authorized run with a fresh, explicitly re-authorized budget is still
  required, and **this pass did not run one**.
- **Scope and safety:** no live provider request; the ledger still holds
  exactly its 12 entries and was neither reset nor replenished; no
  production database contacted; disposable PostgreSQL only; no trade,
  order or trading endpoint; no production runtime flag, deployment or
  configuration changed; no research or holdout access; no A10 replay; no
  migration — `0006_a11b_forward_tracking` remains the forward revision.
  The A10 sealed report remains byte-identical at
  `6c362468c130a0d4201b9fc8717b5b5f1b07e531131e795ef9ef5c091d912a8c`, and
  the D167/D187/D188 records are preserved. **No accuracy, profitability,
  PnL, TP-vs-SL, Resolution Rate or Signal Coverage figure is published.**
- **Resulting status:** A11A–A11C `COMPLETE / ACCEPTED`; A11D
  `COMPLETE / ACCEPTED` (D187); **A11E `IMPLEMENTATION / REVIEW PENDING`
  with the live smoke `BLOCKED — EVIDENCE INCOMPLETE`**; **A11
  `ACTIVE / NOT COMPLETE`**; A12 and A13 `LOCKED / FUTURE`. Awaiting
  independent external re-review.
