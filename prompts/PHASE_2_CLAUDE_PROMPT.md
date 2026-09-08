# VSignal — Phase 2 Claude Code Prompt

Use **Ponytail FULL**.

You are implementing **Phase 2 — Binance Market Data** for VSignal.

Repository:
`Viqahh/VSignal`

Expected starting point:
- branch: `main`
- Phase 1 accepted
- Phase 1 commit: `61d6ac01936d0c4857897ef7e765d00c1cd4a1f8`
- working tree must be clean before implementation

This phase establishes VSignal's authoritative crypto market-data layer.
It does **not** implement trading signals, indicators, risk logic, ML, Gemini, chart vision, or product UI.

## 1. Mandatory reading order

Before modifying code, read:
1. `CLAUDE.md`
2. `CURRENT_PHASE.md`
3. `docs/RESEARCH_AND_SYSTEM_SPEC.md`
4. `docs/PRD.md`
5. `docs/ARCHITECTURE.md`
6. `docs/DATA_SOURCES.md`
7. `docs/TESTING_STRATEGY.md`
8. `docs/SECURITY.md`
9. `docs/ROADMAP.md`
10. `AGENTS.md`

Treat `docs/RESEARCH_AND_SYSTEM_SPEC.md` as source of truth.

If this prompt conflicts with the master specification, stop and report the conflict.

Before implementation, save this active Phase 2 prompt in the repository as:
`prompts/PHASE_2_CLAUDE_PROMPT.md`

Also create:
`reviews/PHASE_2_REVIEW_CHECKLIST.md`

The review checklist should mirror the acceptance criteria and focus on data correctness, provider behavior, scope discipline, and tests.

## 2. Phase transition

Phase 1 has been externally reviewed and accepted.

Update project status so that:
- Phase 0 = DONE
- Phase 1 = DONE
- Phase 2 = ACTIVE during implementation
- Phase 3+ remain LOCKED / FUTURE

At completion, if all Phase 2 acceptance criteria pass:
- Phase 2 = REVIEW_PENDING
- Phase 3 remains LOCKED

Do not activate Phase 3 yourself.

## 3. Scope

Implement **Phase 2 only**.

Required:
- Binance Spot public market-data provider
- normalized candle model
- supported symbol/timeframe validation
- historical kline pagination
- closed-candle filtering
- market-data validation
- bounded HTTP behavior
- Binance/provider error handling
- deterministic tests using fixtures/mocks
- a minimal FastAPI candle endpoint
- documentation updates
- CI coverage for Phase 2 tests
- live smoke verification when network access permits

Do NOT implement:
- EMA / RSI / ATR / ADX / Bollinger Bands
- technical feature calculations
- BUY / SELL / NO_TRADE
- scoring rules
- Entry / SL / TP
- signal persistence
- backtesting
- ML / Logistic Regression / XGBoost
- Gemini API or `GEMINI_API_KEY`
- OpenAI API
- chart image analysis
- daily scanner
- authentication
- payments/subscriptions
- order execution
- Binance private/account endpoints
- Binance trading keys
- Futures-specific data
- order book / funding / open interest
- WebSockets
- Redis / queues / Kafka
- Docker/Kubernetes unless a concrete Phase 2 requirement proves it necessary

No mock signals or trading UI.

## 4. Official Binance interface for this phase

Use **Binance Spot public REST market data**.

Primary REST base:
`https://api.binance.com`

Required kline endpoint:
`GET /api/v3/klines`

This endpoint is public market data and should not require a Binance API key.

Keep the base URL configurable so tests can use a mock server and development can switch to an appropriate Binance public-data base if needed.

Use a configuration name such as:
`BINANCE_BASE_URL`

with a safe default corresponding to the normal Binance Spot API base.

Do not add a Binance API key or secret.

### Supported VSignal symbols

Exactly:
- `BTCUSDT`
- `ETHUSDT`
- `BNBUSDT`
- `SOLUSDT`

No arbitrary symbol pass-through in Phase 2.

### Supported VSignal timeframes

Canonical internal values:
- `M15`
- `H1`
- `H4`

Map them explicitly:
- `M15` -> `15m`
- `H1` -> `1h`
- `H4` -> `4h`

Do not let raw unvalidated interval strings propagate through the application.

### Pagination

Binance Spot klines use bounded pages. Use a maximum page size of 1000.

Historical pagination must:
- request data in ascending chronological progression
- advance from the last returned candle without repeating it
- stop safely when the requested range is complete
- stop if the provider returns an empty page
- prevent infinite loops
- deduplicate on candle open time defensively
- return final data sorted oldest -> newest

Do not issue one request per candle.
Do not recursively paginate without a hard-safe termination condition.

## 5. Normalized candle model

Implement one canonical candle model.

Recommended fields:

```text
provider
market
symbol
timeframe
open_time
close_time
open
high
low
close
volume
quote_volume
trade_count
is_closed
fetched_at
```

Expected constants:

```text
provider = BINANCE
market = CRYPTO
```

### Precision

Binance prices and volumes arrive as decimal strings.

Do not immediately convert financial values to binary floating point.

Use `Decimal` internally for normalized price/volume values unless there is a concrete, documented reason not to.

### Time

Use timezone-aware UTC datetimes internally.
Binance timestamps are milliseconds.
Do not use naive datetimes.

## 6. Binance response parsing

For Spot `GET /api/v3/klines`, map at minimum:

```text
[0] open time
[1] open
[2] high
[3] low
[4] close
[5] volume
[6] close time
[7] quote asset volume
[8] number of trades
```

Fields beyond those may be ignored in Phase 2 if unused.

Parsing must fail clearly on malformed rows.
Do not silently pad or coerce invalid provider data.

## 7. Closed-candle policy

VSignal later calculations must use closed candles only.

When returning analysis-ready history:
- determine closure from candle close time relative to a fetch/reference time
- exclude the currently open/incomplete candle
- preserve historical closed candles
- make behavior deterministic and testable

Avoid an unnecessary network call solely to check closure if a validated fetch/reference time is sufficient.

## 8. Candle validation

Required invariants:

```text
high >= open
high >= close
low <= open
low <= close
high >= low
volume >= 0
quote_volume >= 0
trade_count >= 0
open_time < close_time
```

Also validate the sequence:
- chronological ordering
- duplicate open times
- expected timeframe spacing where appropriate

### Missing candles

Do not fabricate missing candles.

If a requested historical sequence contains gaps, detect them and fail safely for analysis-ready data unless the master spec strongly requires a different explicit contract.

Document the chosen behavior.

## 9. Error model

Use stable internal error concepts consistent with the master specification:

```text
UNSUPPORTED_SYMBOL
UNSUPPORTED_TIMEFRAME
MARKET_DATA_UNAVAILABLE
MARKET_DATA_INVALID
MARKET_DATA_STALE
PROVIDER_RATE_LIMITED
```

Do not expose raw Binance exceptions directly.
Do not leak stack traces through FastAPI.

Choose one coherent HTTP mapping and test it.

## 10. HTTP client policy

Use a small HTTP client implementation.

`httpx` is acceptable. If it becomes a runtime dependency, declare it appropriately.

Requirements:
- bounded timeout
- no infinite retries
- provider-specific error mapping
- safe HTTP 429 handling
- safe 5xx handling
- safe timeout/connection handling
- respect `Retry-After` if implementing a bounded 429 retry

Do not build a generic resilience framework.
Do not aggressively retry.

## 11. Provider design

Use a lean provider boundary.

A small protocol/interface is acceptable if it materially improves testability.

Do not create:
- plugin registries
- dynamic provider factories
- dependency-injection frameworks
- multiple abstract layers

Binance is the only implemented provider.

## 12. Minimal API endpoint

Add:

`GET /api/v1/market-data/{symbol}/candles`

Query parameters:
- `timeframe`
- `start`
- `end`

Prefer ISO-8601 UTC inputs.

The endpoint must:
1. validate symbol
2. validate timeframe
3. validate start/end ordering
4. call the Binance provider
5. return closed normalized candles
6. return a stable error response on failure

Do not expose raw Binance arrays.

## 13. Historical range semantics

Use one exact convention and document it.

Recommended:

```text
start = inclusive
end = exclusive
start <= candle.open_time < end
```

Reject:
- start >= end
- timezone-naive inputs if the API contract requires explicit timezone
- unreasonable/unbounded requests that would cause excessive provider calls

A simple maximum-range or max-pages safety guard is acceptable.
Do not silently truncate.

## 14. Tests

Normal CI must **not depend on live Binance**.

Use recorded JSON fixtures, mocked HTTP responses, and deterministic reference times.

Required test areas:

### Symbol/timeframe validation
- all four supported symbols
- unsupported symbol
- all three timeframes
- unsupported timeframe
- correct interval mapping

### Parsing
- valid row
- malformed row
- invalid decimal
- invalid timestamp
- normalized values
- UTC awareness

### Candle integrity
- valid OHLC
- high below open/close
- low above open/close
- high below low
- negative volume
- negative quote volume
- negative trade count
- invalid time ordering

### Closed candle filtering
- historical closed retained
- currently open removed
- boundary behavior deterministic

### Pagination
- one page
- multiple pages
- no duplicate boundary candle
- sorted result
- safe termination
- empty page
- range completion
- no infinite loop

### Gaps/duplicates
- duplicate detection
- missing expected interval detection

### Provider errors
- timeout
- connection error
- HTTP 429
- Retry-After behavior if retry exists
- HTTP 5xx
- malformed JSON

### FastAPI endpoint
- success
- unsupported symbol
- unsupported timeframe
- invalid date range
- provider unavailable
- no raw stack trace

## 15. Recorded fixtures

Use compact fixtures representing the real Binance Spot kline response shape.

Do not commit huge datasets.
Do not store secrets.

## 16. Live smoke verification

After deterministic tests pass, perform a small live smoke check if network access is available.

Cover all MVP symbols and all three timeframe categories with minimal request weight.

Verify:
- public access works
- no API key required
- normalized output
- closed-candle filtering
- chronological order

If `api.binance.com` is unavailable because of environment/network/geographic restrictions, document that accurately and test an appropriate configured Binance public-data base if available.

Do not bypass provider restrictions with questionable proxies.

Live smoke tests must not become CI dependencies.

## 17. CI

Keep CI lean.

Engine CI continues:
- `ruff check .`
- `pytest -q`

All Phase 2 tests must be part of pytest.
Do not call Binance from CI.

Keep web CI unchanged unless there is a real reason to touch the web app.

## 18. Documentation updates

Review/update:
- `CURRENT_PHASE.md`
- `docs/ROADMAP.md`
- `docs/ARCHITECTURE.md`
- `docs/DATA_SOURCES.md`
- `docs/DEVELOPMENT.md`
- `docs/TESTING_STRATEGY.md`
- `docs/DECISIONS.md` only if a real new decision exists
- `README.md` if commands/layout changed

Do not alter Gemini-first decisions.
Do not add `GEMINI_API_KEY`.
Do not create `MODEL_CARD.md`.
Do not write Phase 3 docs as if indicators exist.

## 19. Security/configuration

Phase 2 requires no Binance secret.

`.env.example` may add:

`BINANCE_BASE_URL=`

only if implementation reads it.

Do not add:
- `BINANCE_API_KEY`
- `BINANCE_SECRET_KEY`
- `GEMINI_API_KEY`
- `OPENAI_API_KEY`

Do not log full upstream payloads by default.

## 20. Ponytail discipline

Prefer:
- one normalized candle model
- one Binance provider
- one small validation layer
- one API route
- direct tests

Avoid:
- caching before measured need
- WebSockets
- background workers
- ORMs/database persistence
- Redis
- elaborate telemetry
- oversized fixture datasets

The goal is **correct market data**, not architecture volume.

## 21. Acceptance criteria

Phase 2 is complete only if:

### Repository/state
- Phase 1 marked DONE
- Phase 2 accurately represented
- Phase 3 remains locked

### Data contract
- normalized candle exists
- decimal precision preserved
- timestamps timezone-aware UTC
- symbols exactly BTCUSDT/ETHUSDT/BNBUSDT/SOLUSDT
- timeframes exactly M15/H1/H4

### Provider
- Binance Spot public klines implemented
- no Binance API key required
- base URL configurable/testable
- pagination works
- closed-candle filtering works
- bounded timeout/error behavior exists

### Integrity
- malformed candles rejected
- OHLC invariants enforced
- negative values rejected
- duplicates detected
- gaps detected
- no fake candles
- output chronological

### API
- normalized candle endpoint works
- validation errors stable
- provider failure does not leak stack traces

### Tests
- deterministic pytest suite passes
- provider behavior tested by mocks/fixtures
- CI does not depend on Binance
- ruff passes

### Live
- small live smoke verification performed where possible
- restrictions documented accurately

### Scope
- no indicators
- no signals
- no risk engine
- no backtesting
- no ML
- no Gemini integration
- no Phase 3+ functionality

## 22. Validation before commit

Run at minimum in `services/engine`:
- install/update dependencies
- `ruff check .`
- `pytest -q`
- verify FastAPI app import

If web is untouched, say so.
If web is modified, run lint/typecheck/build.

Repository checks:
- inspect git diff
- ensure no secrets
- ensure no generated artifacts
- ensure no `.env`
- verify docs consistency
- verify Phase 2 only

## 23. Commit and push

After all criteria pass:

Commit message:

`feat: implement VSignal phase 2 market data`

Push to:
`origin/main`

Do not rewrite the accepted Phase 1 commit.
Do not force push.

After push, inspect GitHub Actions and report the resulting CI status if accessible.

## 24. Required final report

Return:

# VSignal Phase 2 Report

## Status
PASS / FAIL / BLOCKED

## Implemented
Concise description.

## Architecture/files
Relevant files.

## Market-data contract
Report:
- provider
- endpoint
- symbols
- timeframes
- range semantics
- closed-candle policy
- numeric precision policy
- gap policy
- retry/rate-limit policy

## Tests
PASS / FAIL / NOT RUN for important categories.
Include commands and total pytest count.

## Live smoke test
Report:
- provider base
- symbols/timeframes checked
- API-key requirement
- result
- restrictions/errors

Do not include giant raw candle dumps.

## CI
Local result and GitHub CI status if available.

## Git
- branch
- commit SHA
- commit message
- working tree

## GitHub
- repository URL
- push status

## Scope verification
Answer:

`Did you implement any Phase 3+ functionality?`

Expected:
`No.`

## Unresolved issues
Only real issues.

## Review handoff

End with:

`Phase 2 is ready for external review. Phase 3 remains locked until review approval.`

## Final instruction

Do not continue into Phase 3.
Do not add indicators merely because market data is now available.

Correctness, temporal integrity, and testability are more important than feature count.
