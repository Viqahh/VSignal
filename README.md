# VSignal

VSignal is a research-first trading-signal platform.

The project is intentionally built in phases. The first objective is not to produce a flashy AI trading UI; it is to create a reproducible market-data, signal, risk, outcome-tracking, and backtesting foundation before predictive ML or LLM features are introduced.

## Source of truth

Read first:

- `docs/RESEARCH_AND_SYSTEM_SPEC.md`

The current implementation task is:

- `prompts/PHASE_1_CLAUDE_PROMPT.md`

## Current phase

**Phase 7 — Reproducible Historical Backtesting Engine** (implementation complete, review pending — see [`CURRENT_PHASE.md`](CURRENT_PHASE.md)). Phases 1–6 accepted.

Phase 7 replays validated historical candle datasets through the frozen Phase 3→4→5 pipeline: `run_backtest(datasets, config) -> BacktestReport`, pure and deterministic under `backtest-v0.1`. Decision on closed candle `t`, execution at `Candle[t+1].open`, Decimal fee/slippage/spread accounting (gross **and** net R), TP1/TP2/TP3 triple-barrier outcomes with a frozen `LOWER_TIMEFRAME_THEN_SL_FIRST` ambiguity policy, exact expiry, and per-policy metrics (expectancy, profit factor, signal-level max drawdown in R, losing streak) with symbol/timeframe/side breakdowns. A `vsignal-dataset-v1` SHA-256 hash makes runs reproducible. It reports **mechanics and metrics only** — no profitability or readiness verdict (Phase 8) — adds no HTTP endpoint and no dependency, stores only a `backtest_runs` summary (Alembic `0002`; `0001` frozen), and never writes simulated trades into the Phase 6 tables.

## Repository layout

```text
apps/web/                       Next.js + TypeScript app (App Router) — placeholder page
services/engine/                FastAPI service
  app/main.py                   app + GET /health
  app/api/market_data.py        GET /api/v1/market-data/{symbol}/candles
  app/market_data/              Binance Spot provider, Candle model, parsing, validation, service
  app/features/                 pure feature engine: calculate_features() -> list[FeatureRow]
  app/signals/                  pure signal engine: evaluate_signal(row) -> SignalDecision
  app/risk/                     pure risk engine: evaluate_risk(...) -> RiskDecision
  app/persistence/              PostgreSQL: db, schema, repository, lifecycle, service
  app/backtest/                 pure backtest engine: dataset, execution, barriers, metrics, engine (backtest-v0.1)
  alembic/                      migrations (0001_phase6_initial [frozen], 0002_phase7_backtest_runs)
  tests/{market_data,features,signals,risk,persistence,backtest}/   unit + reference + PG integration
docs/                           specification + project documentation
prompts/                        per-phase implementation prompts
reviews/                        per-phase review checklists
.github/workflows/              CI (web lint/typecheck/build; engine ruff + pytest w/ postgres:16)
```

## Getting started

See [`docs/DEVELOPMENT.md`](docs/DEVELOPMENT.md) for full setup. In short:

```bash
# web
cd apps/web && pnpm install && pnpm dev

# engine
cd services/engine && python3.12 -m venv .venv && ./.venv/bin/pip install -e ".[dev]"
./.venv/bin/uvicorn app.main:app --reload
# GET /health -> {"status":"ok","service":"vsignal-engine"}
# GET "/api/v1/market-data/BTCUSDT/candles?timeframe=H1&start=2024-01-01T00:00:00Z&end=2024-01-01T06:00:00Z"
```

Requires Node 22 + pnpm 11 and Python 3.12. The market-data endpoint uses Binance public data (no API key). The persistence layer (Phase 6) needs PostgreSQL 16+ — see [`docs/DEVELOPMENT.md`](docs/DEVELOPMENT.md).

## Documentation

- [`docs/RESEARCH_AND_SYSTEM_SPEC.md`](docs/RESEARCH_AND_SYSTEM_SPEC.md) — source of truth
- [`docs/PRD.md`](docs/PRD.md) — product requirements
- [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) — current vs planned architecture
- [`docs/ROADMAP.md`](docs/ROADMAP.md) — phase status
- [`docs/DECISIONS.md`](docs/DECISIONS.md) — decision log
- [`docs/DEVELOPMENT.md`](docs/DEVELOPMENT.md) — setup and commands
- [`docs/TESTING_STRATEGY.md`](docs/TESTING_STRATEGY.md) — what is tested
- [`docs/SECURITY.md`](docs/SECURITY.md) — security rules
- [`docs/DATA_SOURCES.md`](docs/DATA_SOURCES.md) — market-data provider strategy
- [`docs/FEATURE_SPEC.md`](docs/FEATURE_SPEC.md) — feature-engine formula contract (`features-v0.1`)
- [`docs/SIGNAL_SPEC.md`](docs/SIGNAL_SPEC.md) — signal-engine contract (`trend-baseline-v0.1`)
- [`docs/RISK_SPEC.md`](docs/RISK_SPEC.md) — risk-engine formula contract (`risk-v0.1`)
- [`docs/PERSISTENCE_SPEC.md`](docs/PERSISTENCE_SPEC.md) — PostgreSQL schema, lifecycle, duplicate/concurrency semantics, and `backtest_runs`
- [`docs/BACKTEST_METHOD.md`](docs/BACKTEST_METHOD.md) — backtest methodology contract (`backtest-v0.1`, Phase 7)

## Intended implementation workflow

1. ChatGPT maintains architecture/specification.
2. Claude Code is the primary implementation agent.
3. Ponytail FULL is used to keep implementation lean and avoid speculative architecture.
4. Codex may be used as an independent reviewer for high-risk phases.
5. Each phase must pass its acceptance criteria before the next phase starts.

## Frozen MVP direction

- Project: VSignal
- Market: Crypto only
- Symbols: BTCUSDT, ETHUSDT, BNBUSDT, SOLUSDT
- Timeframes: M15, H1, H4
- Initial provider: Binance
- Signal types: BUY / SELL / NO_TRADE
- Baseline first: deterministic quantitative engine
- Risk: structure + ATR
- Targets: 2R / 3R / 4R
- Backtest before ML
- Initial ML later: Logistic Regression + XGBoost (deterministic baseline → backtest → ML → calibration)
- Initial LLM / vision provider later: Gemini API (`gemini-3.7-flash` where available/appropriate) — technical explanation, chart-image interpretation later, optional research-only prediction benchmark; not the predictive model, not a confidence source
- OpenAI: possible future benchmark / alternative provider only
- Chart vision later

See the master specification for details.
