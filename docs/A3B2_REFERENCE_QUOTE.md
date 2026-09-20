# A3B2 — Concrete Authoritative ReferenceQuote Integration

Status: **DONE / ACCEPTED (D91).** See `docs/DECISIONS.md` D89 (initial
implementation), D90 (external-review symbol-integrity and
sanitization hardening), and D91 (acceptance closeout, including one
controlled live-provider smoke), and
`reviews/OPTION_A_A3B2_REVIEW_CHECKLIST.md` for the accepted checklist.

## Purpose

A3B1 (accepted, D88) exposed `GET /api/v1/analysis/{symbol}
?timeframe=...` with `reference_quote=None` on every request, since no
concrete authoritative quote source existed yet — every response's
`risk_scenario.status` was always `UNAVAILABLE_NO_REFERENCE_ENTRY`. A3B2
gives that endpoint a real, server-owned, authoritative `ReferenceQuote`
so Risk Scenario can be evaluated from a fresh Binance Spot market
reference, **without** weakening any A3B1 trust-boundary guarantee: the
client still supplies only `symbol`/`timeframe`. It cannot submit
`current_price`, `reference_entry`, quote price/timestamp/source, stop,
target, indicators, Technical Bias, or signal strength and have any of
it trusted.

## New package: `app/reference_quotes/`

A sibling package to `app/analysis/`, `app/explanations/`, and
`app/chart_review/` — not part of the frozen legacy `app/market_data/`
research surface, and does not modify it.

- `models.py` — `QuoteObservation` (frozen dataclass: `symbol`, `price:
  Decimal`, `source`, `as_of: datetime`), `BINANCE_SPOT_LAST_TRADE`
  source constant, and the two frozen contract constants
  `REFERENCE_QUOTE_MAX_AGE_SECONDS = 30` /
  `REFERENCE_QUOTE_MAX_FUTURE_SKEW_SECONDS = 5`.
- `errors.py` — sanitized, stable error codes:
  `REFERENCE_QUOTE_UNAVAILABLE`, `REFERENCE_QUOTE_RATE_LIMITED`,
  `REFERENCE_QUOTE_INVALID`, `REFERENCE_QUOTE_STALE`.
- `provider.py` — `ReferenceQuoteProvider` protocol: `fetch_latest(symbol)
  -> QuoteObservation`, raising a `ReferenceQuoteError` subclass on
  failure, never a fabricated/partial observation.
- `binance.py` — `BinanceReferenceQuoteProvider`, the concrete adapter.
- `service.py` — `check_freshness()` and `ReferenceQuoteService`, the
  provider-neutral service layer.

## Authoritative source

`GET /api/v3/trades` on Binance Spot's existing configured base URL
(`settings.binance_base_url` — never a second hardcoded base URL), with
exactly `symbol=<canonical symbol>&limit=1`. No API key. Source identity
is frozen as `BINANCE_SPOT_LAST_TRADE`. `ReferenceQuote.price` is the
latest executed trade price; `ReferenceQuote.as_of` is Binance's own
trade-event `time` (millisecond epoch, converted to exact UTC) — **not**
server receipt time. This is a market reference price: not a guaranteed
executable fill price, not a bid/ask quote, not a prediction.
`/api/v3/ticker/price` is deliberately not used (no trade-event
timestamp for the freshness contract), and `candle.close` is never used
as a substitute.

## Request/response contract and error mapping

Strict parsing of the expected Binance shape (`[{"price": "...", "time":
<ms>, ...}]`): top-level array, at least one item, item is an object,
`price` a finite `Decimal > 0` string, `time` an integer millisecond
epoch (a `bool` is explicitly rejected even though `bool` is a Python
`int` subclass). Never depends on `qty`/`quoteQty`/`isBuyerMaker`/
`isBestMatch`. Raw response bodies and exception internals never appear
in a raised error's message. **Hardened after external review (D90):**
per-field validation errors (invalid price, invalid/out-of-range time)
previously interpolated the raw malformed field value into the error
message (`f"...got {raw!r}"`); every such message is now a fixed
diagnostic string (`"Binance trade price must be finite and > 0"`,
`"Binance trade time is out of supported range"`) that never echoes the
raw provider-controlled field value, a raw response body, `repr()` of
any provider content, or an arbitrary provider exception message — only
non-sensitive metadata (HTTP status code, the stable error code, the
provider name) is retained. Proven via dedicated secret-marker tests
covering an invalid price, an invalid/malformed time value, and a very
large malformed time value.

HTTP mapping inside the provider: timeout/connection failure ->
`ReferenceQuoteUnavailable`; HTTP `429`/`418` -> `ReferenceQuoteRateLimited`;
HTTP `5xx` or any other non-`200` -> `ReferenceQuoteUnavailable`;
malformed JSON or a malformed/empty payload -> `ReferenceQuoteInvalid`. No
retries in A3B2 — production retry/backoff/circuit-breaker policy is an
A7 responsibility.

## Freshness contract

Frozen: `REFERENCE_QUOTE_MAX_AGE_SECONDS = 30`,
`REFERENCE_QUOTE_MAX_FUTURE_SKEW_SECONDS = 5`. Using the same injectable
server clock already present in the A3B1 analysis HTTP flow,
`age = reference_time - quote.as_of`. Accepted when `quote.as_of <=
reference_time + 5s` **and** `age <= 30s` — both boundaries inclusive
(exactly 30s old accepted, 30s+1μs stale; exactly 5s in the future
accepted, 5s+1μs future-invalid). `check_freshness()` never rewrites
`quote.as_of` — the authoritative timestamp is always Binance's own
trade-event time, proven by a dedicated test.

## Graceful risk degradation

Any quote failure — unavailable, rate limited, stale, or invalid — never
destroys deterministic Technical Analysis. `ReferenceQuoteService.
fetch_reference_quote()` **never raises**; every failure mode (provider
error, staleness, an unexpected raw exception) resolves to `None`.
`AnalysisHttpService` then calls
`build_analysis_snapshot(candles, reference_quote=None)` exactly as A3B1
already did — the endpoint stays HTTP `200` if candle analysis
succeeded, `risk_scenario.status = UNAVAILABLE_NO_REFERENCE_ENTRY`,
`reference_entry = null`, `entry_source = null`, `entry_as_of = null`,
`decision = null`. There is no fallback to `candle.close`, the next/
in-progress candle, an average price, an AI price, or a client-submitted
price. Quote failure degrades only Risk Scenario availability — a
candle/market-data failure still follows A3B1's existing HTTP error
behavior unchanged.

## Available risk path

When a fresh, valid observation exists,
`ReferenceQuoteService.fetch_reference_quote()` builds the accepted A3A
`ReferenceQuote` through the canonical `build_reference_quote(symbol,
price, source=BINANCE_SPOT_LAST_TRADE, as_of=...)` helper — never a
hand-constructed lookalike. `build_analysis_snapshot(candles,
reference_quote=reference_quote)` then yields
`risk_scenario.status = AVAILABLE`, with `analysis_price` remaining the
latest **closed candle's** close and `reference_entry` holding the
actual last trade price — the two values are proven to stay separate.
`risk-v0.1` itself may still return `NO_TRADE`; that does not change the
product-level `AVAILABLE` status, since a valid reference quote existed
and `evaluate_risk()` actually ran.

## Analysis service integration

`AnalysisHttpService.build_analysis()` order:

1. `canonical_symbol = validate_symbol(symbol)` — **before** any quote
   network request, so an invalid symbol can never cause Binance quote
   traffic.
2. `canonical_timeframe = validate_timeframe(timeframe)`.
3. `reference_time = self._clock()` — one UTC timestamp captured once
   per request, reused for both the quote freshness check and the
   candle acquisition window.
4. Resolve the `ReferenceQuote` (or `None`) via `ReferenceQuoteService`.
5. Fetch closed candles via `MarketDataService`, using the same
   `reference_time`.
6. `build_analysis_snapshot(candles, reference_quote=resolved_or_none)`.

A quote-provider failure never bypasses candle validation, and an
invalid symbol/timeframe is rejected before any quote or candle network
call.

## Symbol-integrity boundary (external-review hardening, D90)

`AnalysisHttpService.build_analysis()`'s own `validate_symbol()` call
prevents an *invalid* symbol from ever reaching the quote service. It
does not, by itself, prevent a *provider-neutral* quote source from
returning an observation for a different, individually-valid supported
symbol (e.g. requested `BTCUSDT`, provider reports `ETHUSDT`) — both are
supported symbols, so the original implementation's
`build_reference_quote(observation.symbol, ...)` call would happily
accept the wrong one, and A3A's own symbol-alignment guard would then
correctly reject the resulting mismatched `ReferenceQuote` with
`MISALIGNED_ANALYSIS_INPUT` — turning a quote-provider integrity fault
into a full HTTP `500`, in violation of A3B2's core contract that a
quote failure must degrade *only* Risk Scenario.

`ReferenceQuoteService` now owns this provider-neutral symbol-integrity
boundary directly, defense-in-depth alongside (never replacing)
`AnalysisHttpService`'s own pre-network `validate_symbol()` call:

1. `fetch_reference_quote()` canonicalizes the requested `symbol` via
   the existing, reused `app.market_data.symbols.validate_symbol()`
   **before** the provider is ever called — an unsupported symbol
   causes zero provider calls.
2. The provider is called with the canonical symbol.
3. The returned `observation.symbol` must exactly equal the canonical
   requested symbol. A mismatch is never silently normalized or
   accepted — it raises the internal `ReferenceQuoteInvalid` and is
   treated exactly like any other provider fault: caught by the
   service's existing never-raises contract and degraded to `None`.

A mismatched observation therefore never reaches
`build_reference_quote()`/A3A at all, so it can never produce
`MISALIGNED_ANALYSIS_INPUT` at the HTTP boundary. The accepted A3A
symbol-alignment check itself is unchanged and still guards the (now
unreachable through this path) case directly.

## FastAPI dependency

`app/api/analysis.py` adds `get_quote_service()` — a generator dependency
that constructs `BinanceReferenceQuoteProvider(settings.binance_base_url)`,
yields a `ReferenceQuoteService` wrapping it, and closes the owned HTTP
client in a `finally` block, mirroring the existing `get_service`
lifecycle pattern for market data. No API key. No new public endpoint —
A3B2 enriches the existing `GET /api/v1/analysis/{symbol}` route. The
frozen legacy `app/api/market_data.py` is not modified.

## Public semantics

- `reference_entry` now means: the latest validated Binance Spot
  executed trade used as the risk-calculation reference entry. It does
  **not** mean a guaranteed fill price, a bid, an ask, a predicted
  future price, or a personalized trade recommendation.
- `analysis_price` remains: the latest **closed** candle's close used by
  deterministic Technical Analysis.

These two values may differ and are always kept structurally and
semantically separate.

## Test network safety

Every `TestClient`-based test in `tests/api/` overrides the
`get_quote_service` FastAPI dependency by default (`_use()`'s default is
`StubQuoteService(result=None)`), so no test can accidentally construct
the real `BinanceReferenceQuoteProvider` against the real Binance base
URL — the same class of mistake disclosed in D86 must not repeat. A
dedicated structural test
(`test_no_test_can_reach_the_real_binance_base_url`) asserts both
`get_quote_service` and `get_service` are present in
`app.dependency_overrides` for every request the focused suite makes.
Concrete provider tests use `httpx.MockTransport` exclusively — no ad-hoc
curl, no manual live sanity request, no live Binance request anywhere in
this task.

## Test coverage

- `tests/reference_quotes/` (68 tests, fully offline — 59 from the
  initial implementation + 9 from D90 hardening): request shape,
  Decimal precision, UTC timestamp conversion, every HTTP/payload error
  mapping (§13 of the implementation prompt), freshness boundary
  semantics (§14), and service-level graceful degradation including an
  unexpected raw provider exception. D90 additions: a requested symbol
  is canonicalized (lower-case/whitespace) before the provider is
  called; an unsupported symbol causes zero provider calls; an
  observation whose symbol matches the canonical requested symbol is
  accepted; an observation for a different, individually-supported
  symbol degrades to `None`; the provider is proven to receive the
  canonical symbol exactly; and four secret-marker tests (invalid
  price, invalid/malformed time, a very large malformed time value, an
  out-of-range time value) prove no raw provider-controlled field value
  ever appears in a raised error's message.
- `tests/api/test_analysis.py` (49 tests total — 48 pre-existing +
  1 new): valid fresh quote -> `AVAILABLE` with exact
  `reference_entry`/`entry_source`/`entry_as_of`, separate from
  `analysis_price`; real end-to-end composition through
  `MarketDataService` + `ReferenceQuoteService` together; quote
  unavailable/rate-limited/stale/invalid all degrade identically to
  `UNAVAILABLE_NO_REFERENCE_ENTRY` with Technical Analysis unchanged;
  client-submitted spoof params (`current_price`, `reference_entry`,
  `quote_price`, `entry_source`) proven never to reach or affect the
  trusted quote; no quote failure ever substitutes `candle.close` for
  `reference_entry`; the structural no-live-Binance guard. D90 addition:
  `test_wrong_symbol_quote_observation_never_reaches_a3a_misalignment`
  — a real `MarketDataService` (BTC candles) plus a real
  `ReferenceQuoteService` wired to a provider that wrongly reports an
  `ETHUSDT` observation still returns HTTP `200` with an unchanged
  `technical_analysis` and `risk_scenario.status =
  UNAVAILABLE_NO_REFERENCE_ENTRY` — never `MISALIGNED_ANALYSIS_INPUT` or
  a generic `500`.

## Acceptance (D91)

External review accepted A3B2 after the D89 implementation, the D90
symbol-integrity/sanitization hardening, and one controlled
live-provider smoke authorized specifically for acceptance validation —
run at the unchanged final HEAD
(`252b80779f0fc6ba1fcd7f1be45cd7a45e829e41`), never repeated. Exactly
one real `GET /api/v3/trades?symbol=BTCUSDT&limit=1` request through the
actual `BinanceReferenceQuoteProvider`/`settings.binance_base_url`
returned `LIVE_QUOTE_SMOKE = PASS`: a real executed-trade observation
(`OBSERVATION_SYMBOL = BTCUSDT`, `SOURCE = BINANCE_SPOT_LAST_TRADE`, a
finite positive `PRICE`, an exact-UTC `AS_OF`, `AGE_SECONDS ≈ 0.86`)
that the unmodified `ReferenceQuoteService` — fed the already-fetched
observation through a local in-memory stub provider, so no second
network request occurred — built into a valid `ReferenceQuote`
(`REFERENCE_QUOTE_BUILT = True`). This confirms the concrete adapter and
service contract hold against a genuine Binance Spot response, not only
mocked ones. No retry, no Binance klines/Gemini request, and no
repository modification occurred during that smoke.

## Scope discipline

No modification to `app/market_data/` (including `app/api/market_data.py`),
`app/analysis/`, `app/features/`, `app/signals/`, `app/risk/`,
`app/explanations/`, `app/chart_review/`, `app/persistence/`,
`app/backtest/`, `services/engine/research/`, or `apps/web/`. No auth, no
persistence, no history, no frontend, no deployment change. No Gemini
request anywhere in this slice; the committed offline test suite makes
no live Binance request, and the single controlled live smoke recorded
above under "Acceptance (D91)" is the only live Binance request made in
the course of A3B2's implementation, hardening, and acceptance. **A3B2
is `DONE / ACCEPTED` (D91).** A3B3 (AI Explanation + Chart Review HTTP
orchestration) is now `UNLOCKED / NEXT`.
