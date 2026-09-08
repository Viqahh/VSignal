# VSignal Data Sources

Reference: [`RESEARCH_AND_SYSTEM_SPEC.md`](RESEARCH_AND_SYSTEM_SPEC.md) §7, §8,
§37.

## Status

**Phase 2 — implemented.** The engine fetches authoritative crypto candles from
Binance Spot public REST. No indicators, signals, persistence, or scheduling yet.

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

## Future candidate providers (not scheduled)

- **Twelve Data** — Forex, precious metals, US equities, extra crypto coverage.
  Pricing/tiers: <https://twelvedata.com/pricing>. Considered around Phase 16.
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
