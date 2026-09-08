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
