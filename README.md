# VSignal

VSignal is a research-first trading-signal platform.

The project is intentionally built in phases. The first objective is not to produce a flashy AI trading UI; it is to create a reproducible market-data, signal, risk, outcome-tracking, and backtesting foundation before predictive ML or LLM features are introduced.

## Source of truth

Read first:

- `docs/RESEARCH_AND_SYSTEM_SPEC.md`

The current implementation task is:

- `prompts/PHASE_1_CLAUDE_PROMPT.md`

## Current phase

**Phase 8 — Baseline Evaluation** (research / evaluation — see [`CURRENT_PHASE.md`](CURRENT_PHASE.md) and [`docs/BASELINE_EVALUATION.md`](docs/BASELINE_EVALUATION.md)). Phases 1–7 accepted.

Phase 8 measures the frozen deterministic baseline (`trend-baseline-v0.1` under `backtest-v0.1`) honestly over the real Binance history — it changes **no** contract and develops **no** feature. The protocol, deterministic Phase-2-only acquisition, memory-bounded per-symbol evaluation, cost sensitivity, calendar-year stability, concentration/outlier analysis, a `mirror-direction-v0.1` naive benchmark, and a 15-item leakage review all live under `services/engine/research/phase8/` (67 deterministic tests).

`baseline-eval-v0.1` is **BLOCKED** — Binance never backfilled the 15-minute klines around the 2023-03-24 exchange-wide Spot trading interruption, so the exact-count contract (`736344` candles) cannot be met and Phase 8 forbids filling / interpolating / substituting. That blocked evidence is preserved. Externally-approved **`baseline-eval-v0.2`** is the active protocol: a fixed, H4-aligned **protocol exclusion** of `[2023-03-24T08:00Z, 2023-03-24T16:00Z)` and two clean contiguous segments (`SEGMENT_A` / `SEGMENT_B`), never concatenated — same outer 2022–2025 window, same Binance provider, `736176` included candles.

The v0.2 experiment **completed**: `186158` accepted signals; BASE-cost net expectancy ≈ **−0.27 R** and net profit factor ≈ **0.53** for every TP policy, negative in every symbol/timeframe/side/year; reconciliation all-ok; leakage review all-PASS. **Research disposition: `NOT_SUPPORTED`** (TP1/TP2/TP3 all NOT_SUPPORTED). A valid negative outcome — the frozen deterministic baseline has no historical evidence of positive net expectancy after costs. Not production readiness, financial advice, or a future-profitability claim. Evidence: `services/engine/research/phase8/results/baseline-eval-v0.2/`.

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
- [`docs/BASELINE_EVALUATION.md`](docs/BASELINE_EVALUATION.md) — Phase 8 baseline-evaluation protocol (`baseline-eval-v0.1`) and status pointer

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
