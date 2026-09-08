# VSignal Architecture

Technical source of truth: [`RESEARCH_AND_SYSTEM_SPEC.md`](RESEARCH_AND_SYSTEM_SPEC.md)
(§5 architecture, §33 repository shape). This document describes what exists today
and what is planned, and why the repository stays small.

## Current vs planned

| Component | State | Notes |
|---|---|---|
| `apps/web` — Next.js + TypeScript (App Router) | CURRENT | Placeholder root page only. No product screens, no signal UI. |
| `services/engine` — Python 3.12 + FastAPI | CURRENT | `GET /health` + `GET /api/v1/market-data/{symbol}/candles`. Pydantic settings hold `DATABASE_URL` and `BINANCE_BASE_URL`. |
| PostgreSQL | CURRENT — Phase 6–7 | Alembic-migrated `signals` / `signal_events` / `generation_runs` (`0001`) and `backtest_runs` (`0002`). Activated only for persistence operations; `GET /health` still does not check it. |
| GitHub Actions CI | CURRENT | Web lint/typecheck/build; engine ruff + pytest with a `postgres:16` service (disposable `VSIGNAL_TEST_DATABASE_URL`). CI never calls Binance. |
| Market-data layer — `app/market_data/` (Binance Spot provider) | CURRENT — Phase 2 | Public `GET /api/v3/klines` only, no API key. Normalized `Candle` (Decimal + UTC), symbol/timeframe whitelist, chronological pagination, closed-candle filter, OHLC + sequence/gap validation, bounded HTTP with no retries. |
| Feature engine — `app/features/` | CURRENT — Phase 3 | Pure `calculate_features(candles) -> list[FeatureRow]`. EMA/RSI/ATR/ADX/Bollinger/structure/volume/returns, all causal (no lookahead), `features-v0.1`. Single Decimal→float boundary; `None` warm-up; finite-value guard. No signal logic, no network, no persistence. Formulas: `docs/FEATURE_SPEC.md`. |
| Signal engine — `app/signals/` | CURRENT — Phase 4 | Pure `evaluate_signal(row) -> SignalDecision` under frozen `trend-baseline-v0.1`. Directional score `-8..+8`, RSI-extreme quality penalty, threshold decision after penalty, deterministic `signal_strength`, `confidence = None`, stable contribution audit trail. No Entry/SL/TP/risk, no persistence, no network, no HTTP endpoint. Contract: `docs/SIGNAL_SPEC.md`. |
| Risk engine — `app/risk/` | CURRENT — Phase 5 | Pure `evaluate_risk(signal, features, analysis_candle, entry_price) -> RiskDecision` under frozen `risk-v0.1`. Explicit analysis-price vs entry; structure+ATR stop (0.25 ATR buffer, 1.25 ATR minimum), `>3 ATR` → `STOP_TOO_WIDE`, `ATR==0` → `ATR_TOO_SMALL`; exact `R` and 2R/3R/4R targets; all `Decimal`. No execution quote, slippage/spread/fees, position sizing, persistence, network, or HTTP endpoint. Contract: `docs/RISK_SPEC.md`. |
| Persistence & lifecycle — `app/persistence/` + `alembic/` | CURRENT — Phase 6 | SQLAlchemy Core + psycopg 3 + Alembic. `signals` / `signal_events` / `generation_runs`; exact `NUMERIC` Decimal + `timestamptz` UTC; atomic accepted-signal + `SIGNAL_CREATED`; deterministic duplicate-signal identity; frozen lifecycle transition graph; DB-level append-only events; `FOR UPDATE` concurrency-safe writes; honest filtered retrieval. Stores supplied facts only — no future-candle evaluation, no HTTP endpoint. Schema: `docs/PERSISTENCE_SPEC.md`. |
| Backtesting engine — `app/backtest/` | CURRENT — Phase 7 | Pure `run_backtest(datasets, config) -> BacktestReport` under frozen `backtest-v0.1`. Phase 2 dataset validation + `vsignal-dataset-v1` SHA-256 (excludes `fetched_at`); Phase 3→4→5 reused verbatim (features once per series); `NEXT_BAR_OPEN` reference entry; Decimal fee/slippage/spread → gross **and** net R; TP1/TP2/TP3 triple barrier (open-first, target-gap capped, stop-gap at open); `LOWER_TIMEFRAME_THEN_SL_FIRST` ambiguity (complete lower series only); exact expiry, truncated → `INSUFFICIENT_DATA` ≠ `EXPIRED`; per-policy metrics + symbol/timeframe/side breakdowns; deterministic ordering; no-lookahead audit. `backtest_runs` summary via `persist_backtest_run` (Alembic `0002`, `0001` frozen); simulated trades never enter Phase 6 tables. No HTTP endpoint, no new dependency, no Phase 8 verdict. Contract: `docs/BACKTEST_METHOD.md`. |
| ML dataset + model + calibration | PLANNED — Phases 11–13 | Logistic + XGBoost first. |
| LLM explanation / chart vision | PLANNED — Phases 9–10 | Gemini API (`gemini-3.7-flash` where available/appropriate). Explanation, later chart-image interpretation, and an optional research-only zero-shot benchmark. Cannot alter numeric fields; not the predictive model; not a confidence source. OpenAI = possible future alternative only. |

## High-level architecture (target)

```text
                       USER
                        |
                        v
                +----------------+
                |  VSignal Web   |   Next.js / TypeScript      [CURRENT: placeholder]
                +--------+-------+
                         |  HTTP
                         v
                +----------------------+
                |  VSignal Engine API  |   FastAPI / Python
                +----------+-----------+   [CURRENT: /health, /market-data candles]
                           |
        +------------------+------------------+
        |                  |                  |
        v                  v                  v
   Market Data         Feature            Signal    [CURRENT: Market Data (P2),
    Provider            Engine             Engine       Feature (P3), Signal (P4),
    (Binance Spot)    (features-v0.1)  (trend-baseline-v0.1)      Risk (P5)]
        |                  |                  |
        +------------------+------------------+
                           |
                           v
                     Risk Engine (risk-v0.1)              [CURRENT: Phase 5]
                           |
                           v
                     Signal Validator
                           |
              +------------+------------+
              |                         |
              v                         v
     PostgreSQL persistence      LLM Explainer / Vision    [PLANNED: Phases 9-10]
     signals / signal_events      Gemini API; never price authority,
     / generation_runs (P6)       never the predictive model
     + backtest_runs (P7)
              |
              v
      Backtesting engine -> BacktestReport / backtest_runs [CURRENT: Phase 7]
      deterministic replay; no Phase 6 table writes
              |
              v
      ML Dataset -> Calibrated Model                      [PLANNED: Phases 11-13]
```

## Why a small monorepo

The conceptual architecture has many modules, but during research they run as
**one FastAPI process and one Next.js app in one repository**:

- The modules share code (feature code must be identical between training and
  inference) and change together; separate services would add deployment and
  versioning overhead with no current benefit.
- There is no measured scaling, isolation, or team-boundary requirement that
  justifies independent deployables.
- Internal names in the spec (`VSignal Engine`, `VSignal Intelligence`,
  `VSignal Vision`) are naming, not a service-split instruction.

Modules become independently deployable only if a concrete operational
requirement appears (spec §5, §17 Phase 17). Directories for future modules are
created when their phase starts, not before.

## Repository layout

```text
vsignal/
├── apps/web/                    Next.js + TypeScript app (App Router)
├── services/engine/
│   ├── app/
│   │   ├── api/market_data.py   FastAPI candle route
│   │   ├── market_data/         Binance provider, Candle model, parsing, validation, service
│   │   ├── features/            pure feature engine: models, indicators, engine (features-v0.1)
│   │   ├── signals/             pure signal engine: models, strategy, engine (trend-baseline-v0.1)
│   │   ├── risk/                pure risk engine: models, config, engine (risk-v0.1)
│   │   ├── persistence/         PostgreSQL: db, schema, repository, lifecycle, service (Phase 6)
│   │   ├── backtest/            pure backtest: config, dataset, execution, barriers, metrics, engine, persistence (backtest-v0.1)
│   │   ├── config.py            Pydantic settings
│   │   └── main.py              app + /health
│   ├── alembic/                 migrations (0001_phase6_initial [frozen], 0002_phase7_backtest_runs); alembic.ini
│   └── tests/{market_data,features,signals,risk,persistence,backtest}/   unit + reference + PG integration
├── docs/                        specification + these documents
├── prompts/                     phase implementation prompts
├── reviews/                     phase review checklists
└── .github/workflows/           CI (engine job runs a postgres:16 service)
```

Recorded fixtures live under `services/engine/tests/market_data/fixtures/` (small
JSON samples only). A top-level `data/` tree is not needed yet — Phase 2 fetches
market data on demand and does not persist raw snapshots.
