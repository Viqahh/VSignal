# VSignal — Phase 2 Review Checklist

Use after Phase 2 (Binance Market Data). Mirrors the acceptance criteria in
`prompts/PHASE_2_CLAUDE_PROMPT.md` §21. Source of truth:
`docs/RESEARCH_AND_SYSTEM_SPEC.md`.

## Repository / phase state

- [ ] Phase 1 marked DONE; Phase 2 marked REVIEW_PENDING; Phase 3 LOCKED
      (`CURRENT_PHASE.md`, `docs/ROADMAP.md`)
- [ ] `prompts/PHASE_2_CLAUDE_PROMPT.md` saved; this checklist present
- [ ] Working tree clean; single Phase 2 commit; Phase 1 commit not rewritten

## Data contract

- [ ] One normalized `Candle` model with the spec §7.1 fields
- [ ] `provider = BINANCE`, `market = CRYPTO` constants
- [ ] Prices/volumes are `Decimal` internally; never parsed straight to float
- [ ] JSON serializes decimals as strings (precision preserved)
- [ ] All datetimes timezone-aware UTC; Binance ms timestamps converted correctly
- [ ] Symbols exactly `BTCUSDT` / `ETHUSDT` / `BNBUSDT` / `SOLUSDT`; no pass-through
- [ ] Timeframes exactly `M15` / `H1` / `H4`; mapped to `15m` / `1h` / `4h`
- [ ] Raw interval strings never propagate through the app

## Provider behaviour

- [ ] Binance Spot `GET /api/v3/klines` only; no other endpoint
- [ ] No API key sent; no account/private/futures/order-book/WebSocket code
- [ ] Base URL configurable (`BINANCE_BASE_URL`), test transport injectable
- [ ] Pagination: ascending, page size 1000, advances without repeating the last
      candle, dedupes on open time, stops on empty/partial page and range end
- [ ] Hard page cap / no-progress guard prevents infinite loops
- [ ] Bounded timeout; **no** retry storm
- [ ] `429`/`418` → `PROVIDER_RATE_LIMITED`; `5xx`/timeout/connection →
      `MARKET_DATA_UNAVAILABLE`; non-JSON/non-array → `MARKET_DATA_INVALID`
- [ ] Raw Binance exceptions / stack traces never surface through FastAPI

## Temporal integrity

- [ ] Closed-candle filter excludes the forming candle; historical closed kept
- [ ] Closure is deterministic for a fixed reference time; no extra network call
- [ ] Range convention documented and enforced: `start` inclusive, `end`
      exclusive; naive datetimes rejected; `start >= end` rejected
- [ ] Oversized range rejected, not silently truncated

## Data integrity

- [ ] OHLC invariants enforced (`high >= open/close`, `low <= open/close`,
      `high >= low`, `open_time < close_time`)
- [ ] Negative volume / quote_volume / trade_count rejected
- [ ] Malformed rows / bad decimals / bad timestamps rejected, not coerced
- [ ] Duplicate open times detected; out-of-order detected
- [ ] Gaps detected and treated as an error; no fabricated candles
- [ ] Output sorted oldest → newest

## API

- [ ] `GET /api/v1/market-data/{symbol}/candles?timeframe=&start=&end=`
- [ ] Validates symbol, timeframe, and date-range ordering
- [ ] Returns normalized candles, never raw Binance arrays
- [ ] Error responses stable: `{"detail": {"code", "message"}}`, correct status
- [ ] `/health` unchanged and still does not imply DB/provider health

## Tests

- [ ] Deterministic `pytest` suite passes; CI runs `ruff check .` + `pytest -q`
- [ ] Provider behaviour covered by `httpx.MockTransport` / fixtures only
- [ ] CI does **not** call Binance; no live smoke test in CI
- [ ] Fixtures are compact; no huge datasets; no secrets committed

## Scope discipline

- [ ] No indicators (EMA/RSI/ATR/ADX/Bollinger), no feature calculations
- [ ] No BUY/SELL/NO_TRADE, scoring, or Entry/SL/TP
- [ ] No persistence/DB tables, no backtesting, no ML
- [ ] No Gemini/OpenAI code; no `GEMINI_API_KEY`/`OPENAI_API_KEY`
- [ ] No Redis/queues/WebSockets/Docker
- [ ] Gemini-first LLM decision docs unchanged; no `MODEL_CARD.md`

## Live smoke (where network permits)

- [ ] All four symbols on M15 / H1 / H4 checked against a Binance public base
- [ ] No API key required; output normalized; closed-candle + ordering correct
- [ ] Any restriction documented accurately in the report / `docs/DATA_SOURCES.md`

## Final decision

- [ ] PASS — ready for Phase 3
- [ ] FIX REQUIRED
