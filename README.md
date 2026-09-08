# VSignal

VSignal is a research-first trading-signal platform.

The project is intentionally built in phases. The first objective is not to produce a flashy AI trading UI; it is to create a reproducible market-data, signal, risk, outcome-tracking, and backtesting foundation before predictive ML or LLM features are introduced.

## Source of truth

Read first:

- `docs/RESEARCH_AND_SYSTEM_SPEC.md`

The current implementation task is:

- `prompts/PHASE_1_CLAUDE_PROMPT.md`

## Current phase

**Phase 1 — Project Foundation** (implementation complete, review pending — see [`CURRENT_PHASE.md`](CURRENT_PHASE.md)).

Phase 1 is infrastructure only. It does not implement market-data logic, indicators, signals, risk, ML, LLM analysis, or chart vision.

## Repository layout

```text
apps/web/            Next.js + TypeScript app (App Router) — placeholder page
services/engine/     FastAPI service — GET /health only
docs/                specification + project documentation
prompts/             per-phase implementation prompts
reviews/             per-phase review checklists
.github/workflows/   CI (web lint/typecheck/build, engine ruff + pytest)
```

## Getting started

See [`docs/DEVELOPMENT.md`](docs/DEVELOPMENT.md) for full setup. In short:

```bash
# web
cd apps/web && pnpm install && pnpm dev

# engine
cd services/engine && python3.12 -m venv .venv && ./.venv/bin/pip install -e ".[dev]"
./.venv/bin/uvicorn app.main:app --reload   # GET /health -> {"status":"ok","service":"vsignal-engine"}
```

Requires Node 22 + pnpm 11 and Python 3.12. PostgreSQL is not needed until a later phase.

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
- [`docs/SIGNAL_SPEC.md`](docs/SIGNAL_SPEC.md) — signal contract (not yet implemented)
- [`docs/BACKTEST_METHOD.md`](docs/BACKTEST_METHOD.md) — backtest methodology (not yet implemented)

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
