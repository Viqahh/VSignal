# VSignal Development

Setup and commands for the Phase 1 foundation. Every command below was run
during Phase 1 implementation.

## Prerequisites

- **Node.js 22** (tested with 22.23.2)
- **pnpm 11** (tested with 11.11.0) — `npm install -g pnpm`
- **Python 3.12** (tested with 3.12.6) — the engine requires `>=3.12`
- **PostgreSQL 16+** — needed from Phase 6 for the persistence layer and its
  integration tests (developed on PostgreSQL 18). See "Local PostgreSQL" below.

`uv` is not used (not available in the reference environment); the engine uses
the standard library `venv` plus `pip`.

## Environment

```bash
cp .env.example .env
# Phase 1: DATABASE_URL may be left blank. Set it once persistence lands.
```

`.env` is git-ignored. `.env.example` contains placeholders only.

## Web (`apps/web`)

```bash
cd apps/web
pnpm install            # install dependencies (uses apps/web/pnpm-lock.yaml)
pnpm dev                # start the dev server on http://localhost:3017
pnpm lint               # eslint (eslint-config-next)
pnpm typecheck          # tsc --noEmit
pnpm build              # production build
pnpm start              # serve the production build
```

## Engine (`services/engine`)

```bash
cd services/engine
python3.12 -m venv .venv
./.venv/bin/python -m pip install --upgrade pip
./.venv/bin/python -m pip install -e ".[dev]"   # runtime + dev deps from pyproject.toml

./.venv/bin/ruff check .                        # lint
./.venv/bin/pytest -q                           # tests
./.venv/bin/python -c "import app.main"         # verify the app imports
./.venv/bin/python -m uvicorn app.main:app --reload --port 8018   # one local platform engine
```

Health check:

```bash
curl -s localhost:8018/health
# {"status":"ok","service":"vsignal-engine"}
```

Market-data endpoint (Phase 2 — Binance Spot, no API key). `start` is inclusive,
`end` exclusive; both must be ISO-8601 UTC with an offset:

```bash
curl -s "localhost:8018/api/v1/market-data/BTCUSDT/candles?timeframe=H1&start=2024-01-01T00:00:00Z&end=2024-01-01T06:00:00Z"
```

Supported symbols: `BTCUSDT`, `ETHUSDT`, `BNBUSDT`, `SOLUSDT`. Supported
timeframes: `M15`, `H1`, `H4`. Set `BINANCE_BASE_URL` in `.env` only to override
the default `https://api.binance.com`.

Runtime dependency added in Phase 2: `httpx` (Binance HTTP client). `pytest` uses
`httpx.MockTransport` — the test suite never calls Binance.

## Local PostgreSQL (Phase 6)

The engine's persistence layer needs PostgreSQL. Either use a local server (e.g.
Postgres.app / Homebrew) or a throwaway container:

```bash
docker run -d --name vsignal-pg -p 5432:5432 \
  -e POSTGRES_USER=vsignal -e POSTGRES_PASSWORD=vsignal -e POSTGRES_DB=vsignal \
  postgres:16
```

Then, in `.env`:

```
DATABASE_URL=postgresql+psycopg://vsignal:vsignal@localhost:5432/vsignal
```

Apply the schema:

```bash
cd services/engine
DATABASE_URL=postgresql+psycopg://vsignal:vsignal@localhost:5432/vsignal \
  ./.venv/bin/alembic upgrade head
```

**Tests** use a *separate, disposable* database via `VSIGNAL_TEST_DATABASE_URL`
(not read by the app; migrations + `TRUNCATE` run against it). If it is unset the
persistence integration tests are skipped:

```bash
createdb vsignal_test
export VSIGNAL_TEST_DATABASE_URL=postgresql+psycopg://vsignal:vsignal@localhost:5432/vsignal_test
./.venv/bin/pytest -q
```

Phase 6 runtime dependencies: `sqlalchemy`, `psycopg[binary]`, `alembic`.

## Backtesting (Phase 7)

`app/backtest/` is pure and needs **no** database:

```python
from app.backtest import run_backtest, BACKTEST_V0_1

report = run_backtest(datasets, config=BACKTEST_V0_1)   # datasets: {(symbol, timeframe): [Candle]}
```

`alembic upgrade head` now applies `0001_phase6_initial` **and**
`0002_phase7_backtest_runs` (adds only `backtest_runs`). `0001` is a frozen
baseline — never edit it; new schema is always a new migration.
`persist_backtest_run(report)` writes one `backtest_runs` summary row and needs
`DATABASE_URL`. No new dependency was added in Phase 7.

## Full local check (mirrors CI)

```bash
# web
cd apps/web && pnpm install --frozen-lockfile && pnpm lint && pnpm typecheck && pnpm build

# engine (CI also starts a postgres:16 service and sets VSIGNAL_TEST_DATABASE_URL)
cd services/engine && ./.venv/bin/ruff check . && ./.venv/bin/pytest -q
```

CI runs the same steps: [`.github/workflows/ci.yml`](../.github/workflows/ci.yml).
