# VSignal Development

Setup and commands for the Phase 1 foundation. Every command below was run
during Phase 1 implementation.

## Prerequisites

- **Node.js 22** (tested with 22.23.2)
- **pnpm 11** (tested with 11.11.0) — `npm install -g pnpm`
- **Python 3.12** (tested with 3.12.6) — the engine requires `>=3.12`
- **PostgreSQL** — not required in Phase 1 (nothing connects yet). A running
  PostgreSQL instance and a `DATABASE_URL` become necessary from Phase 6.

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
pnpm dev                # start the dev server on http://localhost:3000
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
./.venv/bin/python -m uvicorn app.main:app --reload   # run the API (http://localhost:8000)
```

Health check:

```bash
curl -s localhost:8000/health
# {"status":"ok","service":"vsignal-engine"}
```

Market-data endpoint (Phase 2 — Binance Spot, no API key). `start` is inclusive,
`end` exclusive; both must be ISO-8601 UTC with an offset:

```bash
curl -s "localhost:8000/api/v1/market-data/BTCUSDT/candles?timeframe=H1&start=2024-01-01T00:00:00Z&end=2024-01-01T06:00:00Z"
```

Supported symbols: `BTCUSDT`, `ETHUSDT`, `BNBUSDT`, `SOLUSDT`. Supported
timeframes: `M15`, `H1`, `H4`. Set `BINANCE_BASE_URL` in `.env` only to override
the default `https://api.binance.com`.

Runtime dependency added in Phase 2: `httpx` (Binance HTTP client). `pytest` uses
`httpx.MockTransport` — the test suite never calls Binance.

## Full local check (mirrors CI)

```bash
# web
cd apps/web && pnpm install --frozen-lockfile && pnpm lint && pnpm typecheck && pnpm build

# engine
cd services/engine && ./.venv/bin/ruff check . && ./.venv/bin/pytest -q
```

CI runs the same steps: [`.github/workflows/ci.yml`](../.github/workflows/ci.yml).
