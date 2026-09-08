# VSignal Testing Strategy

Full testing requirements are in
[`RESEARCH_AND_SYSTEM_SPEC.md`](RESEARCH_AND_SYSTEM_SPEC.md) §28. This file states
what is tested now and what is planned.

## Principles

- Tests check **behaviour and invariants**, not a mirror of the implementation.
- No test depends on a live external API; providers are exercised through
  recorded fixtures (from Phase 2).
- Numerical code is compared against independently verified reference values.
- Time-series evaluation never randomly shuffles observations.

## Current — Phase 1

| Area | Test | Location |
|---|---|---|
| Engine — health endpoint | `GET /health` returns `200` and the exact payload `{"status":"ok","service":"vsignal-engine"}`; response is identical across calls | `services/engine/tests/test_health.py` |
| Engine — configuration | `DATABASE_URL` defaults to `None`; `require_database_url()` raises `RuntimeError` when unset and returns the value from the environment when set | `services/engine/tests/test_config.py` |
| Engine — app import | `import app.main` succeeds | run in CI / dev (`python -c "import app.main"`) |
| Engine — symbol/timeframe validation | four supported symbols accepted, unsupported rejected; `M15`/`H1`/`H4` accepted, others rejected; exact `15m`/`1h`/`4h` mapping | `tests/market_data/test_symbols.py` |
| Engine — kline parsing | real-shape fixture parses; `Decimal` + UTC preserved; precision not lost to float; malformed row / bad decimal / bad timestamp / bool values rejected | `tests/market_data/test_parsing.py` |
| Engine — candle integrity | OHLC invariants (high/low vs open/close, high≥low), negative volume/quote_volume/trade_count, bad time ordering; sequence order, duplicates, gaps | `tests/market_data/test_validation.py` |
| Engine — closed-candle filter | historical closed retained, forming candle removed, boundary deterministic | `tests/market_data/test_closed_candle.py` |
| Engine — pagination | one page; multi-page with no duplicate boundary candle; sorted result; empty page / partial page / range completion termination; no-progress guard; hard page cap; non-integer open time rejected | `tests/market_data/test_pagination.py` |
| Engine — provider errors | timeout, connection error, `429`/`418`, `5xx`, unexpected status, non-JSON, non-array body; no retry on `429` | `tests/market_data/test_provider_errors.py` |
| Engine — market-data service | happy path normalization; exclusive-end/interval forwarded; unsupported symbol/timeframe; naive datetime; `start >= end`; oversized range rejected (not truncated); provider gap / broken OHLC rejected; forming candle excluded | `tests/market_data/test_service.py` |
| Engine — candle endpoint | success returns normalized candles (string decimals, no raw arrays); error → stable `{"detail":{"code","message"}}`, correct status, no stack trace; naive query param → 400; missing query param → 422; non-finite upstream number → 502 `MARKET_DATA_INVALID`, not 500 | `tests/market_data/test_api.py` |
| Engine — feature input/alignment | empty → `[]`; one row per candle; `open_time`/symbol/timeframe aligned; input not mutated; mixed symbol/timeframe, unclosed, duplicate, out-of-order, gap all rejected as `FeatureInputError`; non-finite Decimal (`NaN`/`sNaN`/`±Infinity`) and float-overflowing finite Decimal rejected as `FeatureInputError`; non-canonical (`"h1"`, `"btcusdt"`) and unsupported symbol/timeframe rejected as `FeatureInputError` | `tests/features/test_input.py` |
| Engine — feature causality | prefix invariance (rows `0..N-1` unchanged when `K` future candles appended); a huge current wick cannot move its own prior structure boundary | `tests/features/test_causality.py` |
| Engine — EMA / RSI / ATR / ADX | hand-computed seeds and recursion; constant-price / rising / falling / flat behaviour; frozen reference values; ADX first at index 26; bounds `[0,100]`; prefix invariance; a 30-bar non-trivial ADX **golden** sequence with independently-derived frozen `+DI14` / `-DI14` / first `ADX14` / subsequent `ADX14` values | `tests/features/test_ema.py`, `test_rsi.py`, `test_atr.py`, `test_adx.py` |
| Engine — Bollinger / volatility / structure / volume / returns | population std (`ddof=0`), 2σ, position 0.5 / >1 edge cases, width None on zero middle; return-vol population std, no annualization; structure excludes current, strict breakout `>`; volume z-score excludes current, None on zero std; returns 1/3/12 warm-up and zero-denominator; 24h mapping M15→96 / H1→24 / H4→6 | `tests/features/test_bollinger.py`, `test_structure.py`, `test_volume.py`, `test_returns.py` |
| Engine — feature readiness | earliest ready index is 99 (EMA100-bound) for each timeframe; `is_ready` never true while a required field is `None`; ready rows are all-finite; warm-up rows kept with `None` | `tests/features/test_readiness.py` |
| Engine — feature integration | Binance-shape rows → Phase 2 parse/validate → `Candle` sequence → `calculate_features`; aligned, finite once ready | `tests/features/test_integration.py` |
| Web — lint | `pnpm lint` (eslint-config-next) passes | CI + local |
| Web — typecheck | `pnpm typecheck` (`tsc --noEmit`) passes | CI + local |
| Web — build | `pnpm build` (`next build`) succeeds | CI + local |

Runner: `pytest` for the engine (config in `services/engine/pyproject.toml`);
**210 tests** (106 after the Phase 2 hardening patch, +72 for the Phase 3
feature engine, +32 for the Phase 3 boundary-hardening patch). HTTP is faked
with `httpx.MockTransport`, feature tests use a
small deterministic synthetic-candle generator, and all reference times are
fixed, so the suite is deterministic and **never calls Binance**. A live smoke
check against `api.binance.com` is run manually and is not a CI dependency.
There is no web test runner yet — the web app is a placeholder page, so lint,
typecheck, and build are the meaningful checks.

## Planned (later phases)

Marked planned — not implemented.

- **Unit tests** — score rules; SL/TP calculations; RR validation; expiration;
  outcome classification; ambiguous-bar policy. (Phases 4–5) — candle validation
  and provider fixture tests are done (Phase 2); indicator/feature reference
  tests are done (Phase 3).
- **Signal tests** — deterministic fixtures; symmetric BUY/SELL; no forced trade;
  data-quality failure yields no signal. (Phase 4)
- **Risk calculation tests** — every numeric invariant
  (`SL < entry < TP1 < TP2 < TP3` for BUY, symmetric for SELL; max-stop rule).
  (Phase 5)
- **Persistence / integration tests** — FastAPI routes, PostgreSQL signal
  persistence, lifecycle, duplicate-event safety. (Phase 6)
- **Backtest regression tests** — a small frozen dataset: same strategy version +
  same dataset + same config produces identical results. (Phase 7)
- **ML leakage tests** — train/test time boundaries; no null/inf feature
  leakage; deterministic seed; saved-model load/inference; feature-order
  consistency; probability bounds; calibration. (Phases 11–13)
- **LLM schema tests** — for the Gemini API explanation layer: schema validity;
  prohibited numeric mutation; symbol/timeframe consistency; response length;
  graceful failure/fallback. Ordinary CI does not call the live API or depend on
  exact natural-language wording. A zero-shot LLM prediction benchmark, if run,
  is research-only and is not a CI gate. (Phase 9)
