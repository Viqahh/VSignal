# VSignal Data Sources

Reference: [`RESEARCH_AND_SYSTEM_SPEC.md`](RESEARCH_AND_SYSTEM_SPEC.md) §7, §8,
§37.

## Status

**Phase 2 — implemented.** The engine fetches authoritative crypto candles from
Binance Spot public REST. No indicators, signals, persistence, or scheduling yet.

That label describes Phase 2 only. A second provider, **Twelve Data**, was added
later for cross-asset reference candles and is implemented in the code today;
see its section below. Its **licensing, commercial display, redistribution and
broker-data rights remain UNVERIFIED**.

## Current MVP provider — Binance Spot public REST

- **Base URL:** `https://api.binance.com` (configurable via `BINANCE_BASE_URL`;
  tests use an `httpx.MockTransport`).
- **Endpoint:** `GET /api/v3/klines` only — public market data, **no API key**,
  no trading permissions, no account/private endpoints (spec §7.1, §26.2).
- **Symbols (exact allowlist):** `BTCUSDT`, `ETHUSDT`, `BNBUSDT`, `SOLUSDT`.
  No arbitrary symbol pass-through.
- **Timeframes:** canonical `M15` / `H1` / `H4`, mapped to Binance `15m` / `1h` /
  `4h`. Raw interval strings never propagate through the app.
- **Normalized `Candle` fields** (spec §7.1): `provider` (`BINANCE`), `market`
  (`CRYPTO`), `symbol`, `timeframe`, `open_time`, `close_time`, `open`, `high`,
  `low`, `close`, `volume`, `quote_volume`, `trade_count`, `is_closed`,
  `fetched_at`.

### Contract

| Aspect | Behaviour |
|---|---|
| Range semantics | `start` inclusive, `end` exclusive: `start <= open_time < end`. Both bounds must be timezone-aware; naive input is rejected. `start >= end` rejected. |
| Range guard | A request spanning more than 50,000 candles of the timeframe is rejected (not truncated). |
| Numeric precision | Prices/volumes kept as `Decimal` internally; serialized to JSON as strings. Never parsed straight to float. |
| Time | Timezone-aware UTC everywhere. Binance ms timestamps → UTC datetimes. |
| Closed-candle policy | Only candles with `close_time <= reference_time` are returned; the currently forming candle is dropped. Deterministic for a fixed reference time; no extra network call. |
| Pagination | Ascending, page size 1000, advances past the last candle without repeating it, dedupes on open time, stops on empty/partial page or range completion, hard page cap prevents infinite loops. |
| Gap policy | A gap in the requested sequence (missing expected candle) is an error (`MARKET_DATA_INVALID`). Missing candles are never fabricated. |
| Integrity | Per-candle OHLC invariants (`high >= open/close`, `low <= open/close`, `high >= low`, non-negative volume/quote_volume/trade_count, `open_time < close_time`) and sequence checks (order, duplicates, spacing). Malformed provider rows are rejected, never coerced. |
| HTTP policy | One bounded timeout, **no retries**. `429`/`418` → `PROVIDER_RATE_LIMITED`; `5xx`/timeout/connection error → `MARKET_DATA_UNAVAILABLE`; non-JSON/non-array body → `MARKET_DATA_INVALID`. Raw Binance exceptions never surface. |

### Live smoke check

Verified against `https://api.binance.com` for all four symbols on M15 / H1 / H4:
public access works, no API key required, output normalized, closed-candle
filtering and chronological order correct. Live checks are **not** part of CI.
If `api.binance.com` is unreachable (network/geographic restriction), set
`BINANCE_BASE_URL` to an appropriate Binance public-data base; do not use
questionable proxies.

## Twelve Data — implemented, rights UNVERIFIED

Forex, precious metals and extra coverage for cross-asset reference candles.
Pricing/tiers: <https://twelvedata.com/pricing>.

- **Implemented in code.** `app/cross_asset/providers.py` freezes the intraday
  mapping, including `XAUUSD` to `TWELVE_DATA / XAU/USD`;
  `app/cross_asset/twelve_data.py` is the adapter and sends a configured
  `twelve_data_api_key`; `app/cross_asset/capability.py` records the verified
  timeframes. This entry previously described Twelve Data as a future candidate
  "considered around Phase 16", which the code had already overtaken.
- **Rights are UNVERIFIED.** Nothing in this repository records a permitted-use,
  commercial-display, redistribution or historical-data rights check for this
  provider, so the per-provider verification required by the licensing rules
  below has not been evidenced. Implementation is not approval.
- **Broker data rights are UNVERIFIED too.** The owner-local Gold path compares
  these candles with `Monex-Demo` `XAUUSD.m` evidence; no record establishes the
  broker's position on relaying its demo quotes. See
  `docs/LOCAL_GOLD_MVP1.md`, where `source_rights_id` remains an unmet gate.

## Future candidate providers (not scheduled)

- **IDX licensed data / redistributor** — for Indonesian equities, via an
  IDX-licensed direct feed or authorized redistributor:
  <https://www.idx.id/en/products/idx-data-services/>. Not a free public web
  scrape.

## Licensing rules

- Phase 2 uses only Binance **public** market data for internal research; no
  redistribution or public display is built yet.
- Data licensing **must be re-checked before any commercial or public display or
  redistribution** of provider data (spec §8.3, §30).
- Free or personal API tiers must **not** be assumed suitable for commercial
  redistribution. Permitted use, display/redistribution rights, and
  historical-data rights are verified per provider before that provider is added
  (spec §8.3).
- **Outstanding against that rule:** Twelve Data is in use with no recorded
  rights verification, and no broker-data rights record exists for the
  owner-local Gold comparison. Both are `UNVERIFIED` and need owner action; no
  permission is claimed or implied anywhere in this repository.

## Historical discontinuities (Phase 8)

- **2023-03-24 Binance Spot exchange halt** — Binance externally documented an
  exchange-wide Spot trading interruption on 2023-03-24 (matching-engine
  incident; exact duration not sourced by this project). The VSignal acquisition
  additionally observed a concrete provider-history discontinuity around it:
  Binance never backfilled the 15-minute klines, so the M15 series has **5
  absent kline opens** (`12:45..13:45Z`) for **every official symbol**
  (BTCUSDT/ETHUSDT/BNBUSDT/SOLUSDT) and the pre-gap `12:30Z` M15 candle is
  truncated. H1/H4 open-time spacing for that window is intact.
- **`baseline-eval-v0.1`** requires the exact gap-free official counts and is
  therefore **BLOCKED** by this discontinuity — Phase 8 never fills,
  interpolates, or substitutes a source.
  (`services/engine/research/phase8/results/DATASET_ACQUISITION_BLOCKED.md`).
- **`baseline-eval-v0.2`** (externally approved) uses a fixed, H4-aligned
  **protocol exclusion** of `[2023-03-24T08:00Z, 2023-03-24T16:00Z)` and
  evaluates two clean contiguous segments (`SEGMENT_A` / `SEGMENT_B`), never
  concatenated. The excluded 8 hours are a protocol rule, not "missing data"
  (`docs/BASELINE_EVALUATION.md`).
- **Phase 11** (`ml-dataset-v0.1`) acquires **no new data**. It reuses the
  exact same accepted `phase8-dataset-v2` segmented snapshots, re-verifying
  every local raw snapshot's content hash against the committed
  `DATASET_MANIFEST.json` before reuse (`docs/ML_DATASET_SPEC.md`).
- **R2A** (`r2-full-market-dataset-v0.1`) also acquires **no new data**. It
  reuses the exact same accepted `phase8-dataset-v2` segmented snapshots as
  Phase 11/12A/12R, re-deriving the Phase 8 v0.2 dataset identity directly
  from the local snapshot files (using the accepted Phase 8 hashing code
  unmodified) and comparing it to the frozen `SOURCE_PHASE8_DATASET_ID`
  before any row is built. The same 2023-03-24 incident segmentation
  (`SEGMENT_A`/`SEGMENT_B`, never concatenated) is preserved exactly — see
  `docs/R2_CANDIDATE_UNIVERSE_SPEC.md`.
