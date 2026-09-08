# VSignal Data Sources

Reference: [`RESEARCH_AND_SYSTEM_SPEC.md`](RESEARCH_AND_SYSTEM_SPEC.md) §7, §8,
§37.

## Status

**Phase 1 does not fetch any market data.** There is no provider client, no
candle schema, and no network call to a data source. This document records the
intended provider strategy so Phase 2 can implement it.

## Current MVP provider (planned for Phase 2)

**Binance public market-data APIs.**

- Public endpoints only — no user API keys, no trading permissions, no order
  access (spec §7.1, §26.2).
- Signals will use **closed candles only**; the exact Spot vs derivatives
  endpoints are verified in Phase 2 against
  <https://developers.binance.com/>.
- Required normalized candle fields (spec §7.1): `provider`, `market`, `symbol`,
  `timeframe`, `open_time`, `close_time`, `open`, `high`, `low`, `close`,
  `volume`, optional `quote_volume`, optional `trade_count`, `is_closed`,
  `fetched_at`. All timestamps in UTC.
- Data-quality rules (spec §7.3): reject or quarantine duplicated timestamps,
  out-of-sequence candles, gaps beyond tolerance, `high < max(open, close)`,
  `low > min(open, close)`, `high < low`, negative volume, materially stale
  timestamps, unsupported symbol/timeframe, or unvalidatable payloads.

## Future candidate providers (not scheduled)

- **Twelve Data** — Forex, precious metals, US equities, extra crypto coverage.
  Pricing/tiers: <https://twelvedata.com/pricing>. Considered around Phase 16.
- **IDX licensed data / redistributor** — for Indonesian equities, via an
  IDX-licensed direct feed or authorized redistributor:
  <https://www.idx.id/en/products/idx-data-services/>. Not a free public web
  scrape.

## Licensing rules

- Phase 1 fetches nothing, so no license is engaged yet.
- Data licensing **must be re-checked before any commercial or public display or
  redistribution** of provider data (spec §8.3, §30).
- Free or personal API tiers must **not** be assumed suitable for commercial
  redistribution. Permitted use, display/redistribution rights, and
  historical-data rights are verified per provider before that provider is added
  (spec §8.3).
