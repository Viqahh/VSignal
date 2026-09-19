# A3B2 — Concrete Authoritative ReferenceQuote Integration (task prompt)

Use Ponytail FULL.

Repository:
Viqahh/VSignal

Starting reviewed HEAD:
bbd89aeefde615b1d329fcaf6b2163cf44a5ee9e

Implement:

A3B2 — Concrete Authoritative ReferenceQuote Integration

Status before: A0=DONE/ACCEPTED, A1=DONE/ACCEPTED, A2=DONE/ACCEPTED,
A3A=DONE/ACCEPTED, A3B1=DONE/ACCEPTED, A3B=ACTIVE. This task is A3B2 ONLY.

Status after implementation: A3=ACTIVE, A3A=DONE/ACCEPTED, A3B=ACTIVE,
A3B1=DONE/ACCEPTED, A3B2=REVIEW_PENDING, A3B3=LOCKED/NEXT. A4-A7 remain
LOCKED/FUTURE.

Top-level DO NOTs: DO NOT start A3B3; DO NOT call Gemini; DO NOT add
auth, persistence, history, frontend, or deployment; DO NOT make live
Binance requests during implementation/testing.

## §1 Purpose

Give the accepted A3B1 endpoint (`GET /api/v1/analysis/{symbol}
?timeframe=...`) a real, server-owned, authoritative `ReferenceQuote` so
Risk Scenario can be evaluated from a fresh Binance Spot market
reference. Client still supplies ONLY `symbol`/`timeframe`. Client MUST
NOT submit `current_price`, `reference_entry`, quote price/timestamp/
source, stop, target, indicators, Technical Bias, signal strength, or
version values and have them treated as authoritative.

## §2 Do not modify frozen legacy market_data

Do NOT add this functionality to
`services/engine/app/market_data/binance.py`. Do NOT modify executable
code anywhere under `services/engine/app/market_data/` (part of the D87-
refined historical frozen legacy research surface). Create a sibling
package, preferably `services/engine/app/reference_quotes/` with
recommended structure: `__init__.py`, `errors.py`, `models.py`,
`provider.py`, `binance.py`, `service.py` (exact split may differ if
justified).

## §3 Authoritative source

Use Binance Spot public `GET /api/v3/trades` with exactly
`symbol=<canonical symbol>&limit=1`. No API key required. Use existing
`settings.binance_base_url` (never hardcode another base URL). Freeze
source identity: `BINANCE_SPOT_LAST_TRADE` or equivalently explicit
stable constant. Semantics: `ReferenceQuote.price` = latest executed
trade price; `ReferenceQuote.as_of` = Binance trade `time`; source
identifies Binance Spot last trade. It is a market reference price —
NOT a guaranteed executable fill price, NOT a bid/ask quote, NOT a
prediction. Do NOT use `/api/v3/ticker/price` (no trade-event timestamp
for the freshness contract). Do NOT use candle.close. Do NOT use Gemini/
image extraction.

## §4 Provider contract

Provider-neutral internal quote boundary. Recommended model:
`QuoteObservation` (symbol, price: Decimal, source, as_of: UTC datetime)
and protocol/service equivalent to `ReferenceQuoteProvider.fetch_latest
(symbol)`. Concrete Binance adapter responsible ONLY for: one public
HTTP GET; status/error mapping; strict payload parsing; converting
Binance price/time to trusted typed observation. Service layer
responsible for: canonical symbol validation; freshness; future-clock-
skew validation; constructing accepted A3A `ReferenceQuote` through its
canonical builder. Do NOT deserialize a ReferenceQuote from user input.

## §5 Binance response contract

Expected shape `[{"id":..., "price":"...", "qty":"...",
"quoteQty":"...", "time": <ms>, ...}]`. Strictly require: top-level JSON
array; at least one item; selected item is an object; `price` parseable
to Decimal, finite and > 0; `time` is an integer millisecond epoch; bool
NOT accepted as integer time; resulting timestamp exact timezone-aware
UTC. Do not depend on qty/quoteQty/isBuyerMaker/isBestMatch for
semantics. Never put raw response payload into an exception returned
upward.

## §6 HTTP error mapping inside provider

Sanitized provider-layer errors, at minimum distinguish internally:
`REFERENCE_QUOTE_UNAVAILABLE`, `REFERENCE_QUOTE_RATE_LIMITED`,
`REFERENCE_QUOTE_INVALID`, `REFERENCE_QUOTE_STALE` (or comparably
precise). Provider HTTP behavior: timeout/connection failure ->
unavailable; HTTP 429 or 418 -> rate limited; HTTP 5xx -> unavailable;
other non-200 -> unavailable; malformed JSON -> invalid; malformed/
empty payload -> invalid. Do not leak raw body/repr(exception)/
filesystem path/env value/stack trace. No retries in A3B2 (A7 owns
production retry/backoff/circuit-breaker policy).

## §7 Freshness contract

Freeze `REFERENCE_QUOTE_MAX_AGE_SECONDS = 30` and
`REFERENCE_QUOTE_MAX_FUTURE_SKEW_SECONDS = 5`. Use the same injectable
server clock already present in the analysis HTTP flow. `age =
reference_time - quote.as_of`. Accepted: `quote.as_of <= reference_time
+ 5s` AND `age <= 30s`. Boundary semantics: exactly 30s old -> accepted;
older than 30s -> stale; exactly 5s in future -> accepted; more than 5s
in future -> unusable. Do NOT silently rewrite `quote.as_of` to server
receipt time — authoritative `as_of` remains Binance's trade-event
timestamp.

## §8 Graceful risk degradation (CRITICAL PRODUCT BEHAVIOR)

Failure to obtain a usable ReferenceQuote must NOT destroy deterministic
Technical Analysis if candles are otherwise valid. If quote fetch is
unavailable/rate-limited/stale/invalid, continue with
`reference_quote=None` and call `build_analysis_snapshot(candles,
reference_quote=None)`. Result remains HTTP 200 if candle analysis
succeeded. Expected risk: `status=UNAVAILABLE_NO_REFERENCE_ENTRY`,
`reference_entry=null`, `entry_source=null`, `entry_as_of=null`,
`decision=null`. Never fall back to candle.close/next candle/current
incomplete candle/average price/AI price/client price. Quote failure
degrades ONLY Risk Scenario availability. Market-data candle failure
still follows A3B1's existing public HTTP error behavior.

## §9 Available risk path

When a valid fresh quote exists, construct accepted A3A
`ReferenceQuote(symbol=canonical_symbol, price=latest_trade_price,
source=BINANCE_SPOT_LAST_TRADE, as_of=binance_trade_time_utc)`. Prefer
accepted canonical helper `build_reference_quote(...)`. Then
`build_analysis_snapshot(candles, reference_quote=reference_quote)`.
Expected: `risk_scenario.status=AVAILABLE`, `analysis_price=latest
closed candle.close`, `reference_entry=actual last trade price`,
`entry_source=BINANCE_SPOT_LAST_TRADE`, `entry_as_of=Binance trade
timestamp`. RiskDecision may itself still be NO_TRADE — does NOT change
product status AVAILABLE since a valid reference quote existed and
evaluate_risk() ran. Do not rewrite risk-v0.1.

## §10 Analysis service integration

Update A3B1's product API layer only as needed. `AnalysisHttpService`
should now receive `MarketDataService`, `ReferenceQuoteService`, `clock`.
Capture one UTC `reference_time` for the request. Recommended order: 1.
`reference_time = clock()`; 2. resolve fresh ReferenceQuote using symbol
+ reference_time; 3. fetch closed candles using the same reference_time;
4. `build_analysis_snapshot(candles,
reference_quote=resolved_quote_or_none)`. Symbol validation must occur
before a quote network request. Invalid symbol must never cause Binance
quote traffic. Do not allow quote-provider failure to bypass candle
validation.

## §11 FastAPI dependency

Add a server-owned quote-service dependency to `app/api/analysis.py`. Do
NOT modify the frozen legacy `app/api/market_data.py`. The quote
dependency should: use `settings.binance_base_url`; create the concrete
Binance reference-quote provider; yield `ReferenceQuoteService`; close
its owned HTTP client reliably. No API key. No new public endpoint is
required — A3B2 enriches the existing `GET /api/v1/analysis/{symbol}
?timeframe=...`.

## §12 Test network safety (VERY IMPORTANT because of the D86 incident)

NO TEST may accidentally instantiate a real live quote dependency.
Update the API test helper/fixtures so ALL A3B1/A3B2 TestClient tests
override the quote-service dependency by default. Default test quote
stub may return `None` unless a test explicitly supplies an available
quote. Concrete provider tests must use `httpx.MockTransport` or
equivalent fully local transport. Add a structural/offline test proving
the focused API suite cannot reach the real Binance base URL. No ad-hoc
curl. No manual live sanity request. No live Binance request in this
task.

## §13 Required provider tests (fully offline)

GET path exactly `/api/v3/trades`; query includes canonical symbol;
query has `limit=1`; no API-key header; successful one-item response
parsed exactly; Decimal precision preserved; millisecond timestamp
converted to UTC exactly; 429->rate-limited; 418->rate-limited; 5xx-
>unavailable; timeout->unavailable; connection error->unavailable;
malformed JSON->invalid; top-level non-array->invalid; empty array-
>invalid; item non-object->invalid; missing price->invalid; invalid/
non-finite/non-positive price->invalid; missing time->invalid; bool
time->invalid; negative/out-of-range timestamp->invalid; raw provider
body never leaked.

## §14 Required freshness tests (fixed UTC clock)

Quote age 0 sec accepted; age exactly 30 sec accepted; age 30sec+1μs
rejected stale; quote 5 sec future accepted; quote >5 sec future
rejected; exact quote timestamp preserved, never replaced with receipt
time; naive/non-UTC candidate cannot become accepted ReferenceQuote.

## §15 Required analysis HTTP tests

Valid fresh quote -> endpoint remains 200; risk status AVAILABLE;
reference_entry exact Binance trade price; entry_source exact;
entry_as_of exact; analysis_price remains candle close and is separate;
evaluate_risk receives quote price through accepted A3A. Quote provider
unavailable -> endpoint remains 200 if candle analysis valid; Technical
Analysis unchanged; risk becomes UNAVAILABLE_NO_REFERENCE_ENTRY. Quote
rate-limited/stale/invalid -> same graceful degradation. Client attempts
(`?current_price=1`, `?reference_entry=1`, `?quote_price=1`,
`?entry_source=fake`) must never affect the trusted ReferenceQuote. No
quote-provider failure may cause candle.close to become reference_entry.
Existing A3B1 tests remain green.

## §16 Boundary tests

Prove new `app/reference_quotes/`: no FastAPI import; no persistence
import; no research import; no Gemini/google-genai import; no chart-
review/explanation dependency; no DB dependency; no client HTTP DTO;
does not modify accepted `app.analysis` models. Prove A3B2 does NOT
change executable code in: `app/analysis/`, `app/market_data/`,
`app/features/`, `app/signals/`, `app/risk/`, `app/explanations/`,
`app/chart_review/`, `app/persistence/`, `app/backtest/`, `research/`.
No frontend modification.

## §17 Public semantics (must be documented)

`reference_entry` now means: latest validated Binance Spot executed
trade used as the risk-calculation reference entry. It does NOT mean
guaranteed fill price, bid, ask, predicted future price, or personalized
trade recommendation. `analysis_price` remains: latest CLOSED candle
close used by deterministic analysis. These two values may differ and
MUST remain separate.

## §18 Docs

Create `docs/A3B2_REFERENCE_QUOTE.md`,
`reviews/OPTION_A_A3B2_REVIEW_CHECKLIST.md`. Save prompt:
`prompts/OPTION_A_A3B2_REFERENCE_QUOTE_PROMPT.md`. Update as necessary:
`CURRENT_PHASE.md`, `docs/A3_DECISION_SUPPORT_API.md`, `docs/ROADMAP.md`,
`docs/DECISIONS.md`, `docs/TESTING_STRATEGY.md`, `README.md`. Add next
sequential decision: D89 — A3B2 Binance Spot last-trade ReferenceQuote
implementation. Do NOT mark A3B2 accepted.

## §19 Validation (fully offline)

`cd services/engine`; `./.venv/bin/ruff check .`; `./.venv/bin/pytest -q
tests/reference_quotes`; `./.venv/bin/pytest -q tests/api`;
`./.venv/bin/pytest -q`. Push and verify normal GitHub CI. Required:
`engine=success`, `web=success`. No live Binance request. No Gemini
request.

## §20 Git

One implementation commit directly on top of
`bbd89aeefde615b1d329fcaf6b2163cf44a5ee9e`. Preferred: `feat: add
authoritative reference quote integration`.

## §21 Final report — exact required format

```
# VSignal A3B2 Authoritative ReferenceQuote Report

Status: PASS / FAIL

Git: exact SHA, commit message, changed files, push status, working tree
Provider: exact Binance endpoint, exact query, source constant, API-key requirement, HTTP/error mapping
Freshness: max age, future-skew tolerance, exact boundary behavior, proof exchange timestamp preserved
Integration: proof ReferenceQuote built server-side, proof valid quote reaches A3A, proof Risk Scenario AVAILABLE with valid quote, proof analysis_price/reference_entry remain separate
Graceful degradation: unavailable/rate limited/stale/invalid, proof all degrade only Risk Scenario to UNAVAILABLE_NO_REFERENCE_ENTRY, proof no candle.close fallback
Trust boundary: proof client cannot submit current/reference price, proof no client quote metadata trusted
Tests: focused reference-quote count, focused API count, full local count, ruff, exact CI run, engine result, web result, actual CI pytest count
Scope: frozen app/market_data unchanged, accepted A3A/A1/A2/feature/signal/risk unchanged, research evidence unchanged, frontend/DB/auth unchanged, no live Binance/Gemini request

Phase: A3=ACTIVE, A3A=DONE/ACCEPTED, A3B=ACTIVE, A3B1=DONE/ACCEPTED, A3B2=REVIEW_PENDING, A3B3=LOCKED/NEXT
```

Must end EXACTLY: "A3B2 implementation is ready for external review. The
existing analysis endpoint now uses a fresh server-owned Binance Spot
last-trade ReferenceQuote when available and degrades Risk Scenario
safely when it is not; A3B2 remains REVIEW_PENDING and A3B3 has not
started."
