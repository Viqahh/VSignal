# A9C — NEWS + Risk/Analysis v3 Integration — Implementation

Status: **REVIEW_PENDING (D123, hardened D124, live provider smoke PASSED
D125, docs aligned D126).** Implements exactly A9C of the accepted
A9A technical design
(`docs/A9_MULTI_STRATEGY_AUTO_ROUTER_DESIGN.md`), on top of the accepted
A9B implementation (`docs/A9B_MULTI_STRATEGY_CORE_AUTO_ROUTER.md`,
`DONE / ACCEPTED`, D122). A9C is **not yet accepted** — this document
records the implementation for external review; acceptance is a separate
future decision. The accepted A9A contract's controlled real Alpha
Vantage `NEWS_SENTIMENT` smoke was performed in D125 and **PASSED**
(`LIVE_ALPHA_VANTAGE_SMOKE = PASSED` — see §29); final A9C acceptance
remains a separate future closeout.

Starting HEAD: `d44c8e9a4af07bf5f1954b4a79b9748d60313126` (A9B `DONE /
ACCEPTED`, A9C `UNLOCKED / NEXT` — D122), CI run `35589885939` green on
both `engine` and `web`.

## 1. Architecture

A9C adds five new files to the already-registered flat `app/multi_strategy/`
package (`news.py`, `news_provider.py`, `settings.py`, `risk.py`,
`analysis.py`) and two new sibling API modules
(`app/api/analysis_v3.py`/`app/api/analysis_v3_service.py`). No accepted
A9B file (`__init__.py`/`domain.py`/`models.py`/`errors.py`/
`strategies.py`/`router.py`) was modified — A9C consumes A9B exclusively
through its accepted public contracts: `StrategyFamily`,
`STRATEGY_VERSIONS`, `StrategyDecision`, `NewsRoutingStatus`,
`NewsRoutingContext`, `RoutingAudit`, `route_auto()`,
`evaluate_technical_strategy()`. `services/engine/pyproject.toml` was not
touched — `app.multi_strategy` was already registered by A9B.

## 2. Version identities

Reused exactly from A9B: `TREND_FOLLOWING_VERSION`/`MEAN_REVERSION_VERSION`/
`BREAKOUT_VERSION`/`NEWS_VERSION`/`SYSTEMATIC_QUANT_VERSION`/
`AUTO_ROUTER_VERSION`, and `features-v0.2`. New and frozen in A9C:
`RISK_VERSION_V3 = "risk-v0.3"` (`app/multi_strategy/risk.py`) and
`DECISION_SUPPORT_ANALYSIS_VERSION_V3 = "decision-support-analysis-v0.3"`
(`app/multi_strategy/analysis.py`). No `features-v0.3`, model version, ML
version, confidence-model version, or probability version exists.

## 3. Package-local NEWS settings

`app/multi_strategy/settings.py` defines `NewsSettings` (a frozen
`pydantic_settings.BaseSettings`) owning only `ALPHA_VANTAGE_API_KEY`/
`ALPHA_VANTAGE_BASE_URL` (default exactly
`https://www.alphavantage.co/query`). A missing key is a valid startup
state — it means the NEWS provider is unavailable, never an application
startup failure; a blank/whitespace-only key normalizes to `None` in
`model_post_init`. No NEWS threshold, lookback, ticker mapping, strategy
policy, risk policy, or `AUTO` policy is environment-configurable — all of
those remain frozen constants in `news.py`/`strategies.py`/`router.py`.
`app.config` was not modified.

## 4. Alpha Vantage trust boundary and symbol mapping

`app/multi_strategy/news.py` freezes `NEWS_LOOKBACK_SECONDS = 21_600` and
the read-only `NEWS_SYMBOL_MAP` (`BTCUSDT`→`CRYPTO:BTC`, `ETHUSDT`→
`CRYPTO:ETH`, `BNBUSDT`→`CRYPTO:BNB`, `SOLUSDT`→`CRYPTO:SOL`, a
`MappingProxyType` with no reachable mutable backing dict) and the
provider identity `ALPHA_VANTAGE_NEWS_SENTIMENT`. The client never
supplies the Alpha Vantage ticker, API key, or request window — all
server-owned. `app/multi_strategy/news_provider.py`'s
`AlphaVantageNewsProvider` issues one bounded-timeout `GET` (no retries)
with exactly `function=NEWS_SENTIMENT`, `tickers=<mapped ticker>`,
`time_from`/`time_to` (UTC, `YYYYMMDDTHHMM`, a 6-hour window ending at
`reference_time`), `sort=LATEST`, `limit=50`, `apikey=<server-owned key>`.

## 5. Response handling and stable degradation

HTTP `429` → `NEWS_PROVIDER_RATE_LIMITED`; HTTP `5xx`/any other non-200 →
`NEWS_PROVIDER_UNAVAILABLE`; invalid JSON, a non-object payload, a
missing/non-list `feed`, or a non-empty `feed` with zero normalizable
items → `NEWS_PROVIDER_INVALID_RESPONSE`. A top-level `"Note"`,
`"Information"` or `"Error Message"` is an in-band HTTP 200 refusal and is
classified by the vendor's own wording: a quota/frequency marker (`rate
limit`, `call frequency`, `higher api call volume`), or a `"Note"` at all,
→ `NEWS_PROVIDER_RATE_LIMITED`; any other in-band refusal →
`NEWS_PROVIDER_UNAVAILABLE`. The marker set is the one the accepted
cross-asset Alpha Vantage adapter already matches. Rationale: the standard
25-requests/day quota (A9 §13) is refused in-band under `"Information"`,
and reporting that as `NEWS_PROVIDER_UNAVAILABLE` made an exhausted quota
indistinguishable from a provider outage. The vendor message itself is
never surfaced. An empty `feed` is a valid `AVAILABLE`
result with zero events. No raw provider message, response body, or API
key is ever surfaced in a `NewsProviderError`'s public `reason`.

Each failure additionally emits one sanitized server log line,
`news_provider_failure provider=... class=... detail=...`, whose `class` is
one of `TIMEOUT`, `TRANSPORT_ERROR`, `HTTP_STATUS`, `INBAND_REFUSAL` or
`INVALID_RESPONSE` and whose `detail` is built only from this module's own
closed sets -- an HTTP status code, an exception *type* name, one of the
three vendor refusal key names, or a fixed payload-shape label. This is
diagnostic only: the reason codes above are unchanged, and the vendor
message, response body, request URL, query parameters and API key are
never logged. It exists because `NEWS_PROVIDER_UNAVAILABLE` alone is
reached by a timeout, a transport error, an HTTP 5xx, any other non-200
and a non-quota in-band refusal -- five operator facts with different
remedies.

## 6. Event normalization and deterministic identity

Each feed item is normalized using only its authoritative source fields
(`title`/`url`/`source`/`time_published`, parsed with the exact Alpha
Vantage format `%Y%m%dT%H%M%S` interpreted as UTC) — provider sentiment
fields (`overall_sentiment_*`/`ticker_sentiment_*`) are never consumed.
`compute_event_id()` is the one canonical helper: SHA-256 over
`"alpha-vantage-news-v0.1\n" + canonical_symbol + "\n" +
trimmed_provider_url + "\n" + published_at.astimezone(UTC).isoformat
(timespec="seconds")` — deterministic across separate fetches of the same
article regardless of `fetched_at`, never using `hash()`/UUID/response
index. `NewsEvent` (frozen, `app/multi_strategy/news.py`) mechanically
validates provider identity, canonical symbol, non-empty
source/title-after-trim, an `http(s)` URL with a host, exact UTC
timestamps, and that `event_id` matches the recomputed hash. Duplicate
`event_id`s from one provider response resolve deterministically via the
stable lexical tuple `(source, title, url)` — never "first response item
wins" — and normalized events are returned in deterministic
`(published_at, event_id)` order, independent of provider array order.

## 7. Deterministic fresh-event selection

`select_fresh_event()` is a pure function: eligible events are those
matching the canonical symbol with `reference_time - 6h <= published_at
<= reference_time` (no future-dated article); among eligible events, the
greatest `published_at` wins, ties broken by the lexicographically
smallest `event_id`. Provider array order never influences the result.

## 8. Provider degradation (`NewsService`)

`NewsService.fetch()` converts a concrete provider's outcome into an
explicit `NewsFetchResult` (frozen, `status`/`events`/
`degradation_reason`) and never raises to its own caller: `provider=None`
→ `UNAVAILABLE`/`NEWS_PROVIDER_NOT_CONFIGURED`; a `NewsProviderError` →
`UNAVAILABLE` with that error's own `reason`; any other unexpected
exception → `UNAVAILABLE`/`NEWS_PROVIDER_UNAVAILABLE` (a total safety
net). A successful call → `AVAILABLE` with the normalized events.

## 9. Post-publication reaction and the NEWS `StrategyDecision`

`evaluate_news()` (pure, no network, no settings read, no Gemini, no
provider sentiment) validates `features-v0.2`, canonical symbol/timeframe,
a ready `FeatureRow`, alignment across `features`/`analysis_candle`/
`history`, exact UTC timestamps, a closed analysis candle, and finite
non-negative `atr14_pct`/finite `volume_zscore20`. Branches: provider
`UNAVAILABLE` → no decision, `unavailable_reason` set (never a fabricated
`NO_TRADE`); no fresh eligible event → `AVAILABLE` NEWS `NO_TRADE`
(`NO_FRESH_RELEVANT_NEWS`); `event.published_at >=
analysis_candle.close_time` → `AVAILABLE` NEWS `NO_TRADE`
(`NEWS_AWAITING_POST_PUBLICATION_CANDLE`); no trusted closed candle with
`close_time <= published_at` → `AVAILABLE` NEWS `NO_TRADE`
(`INSUFFICIENT_NEWS_REACTION_HISTORY`); otherwise `news_reaction_return =
analysis_candle.close / reaction_anchor.close - 1` (`Decimal` arithmetic,
never `FeatureRow.return_1`), and direction is confirmed only when
`volume_zscore20 >= 1.0` **and** `abs(news_reaction_return) >= 0.5 *
atr14_pct` **and** the reaction is non-zero — `BUY`/`SELL` on the
reaction's sign, else `NO_TRADE`/`NEWS_WITHOUT_MARKET_REACTION_
CONFIRMATION`. The resulting `StrategyDecision` is always scoreless
(`strategy_score`/`max_abs_strategy_score`/`signal_strength`/`confidence`
all `None`) in every branch, mechanically enforced by A9B's own
`StrategyDecision` invariant. `NewsEvidence` (frozen) carries the
deterministic audit trail (`event`/`reaction_anchor_close_time`/
`reaction_anchor_close`/`news_reaction_return`) with no provider sentiment
as directional evidence.

## 10. NEWS → `AUTO` adaptation

For an `AVAILABLE` `NewsEvaluation`, `routing_context.eligible_for_auto`
is `True` only when the NEWS `StrategyDecision.direction` is `BUY`/`SELL`
— every NEWS `NO_TRADE` branch and every `UNAVAILABLE` branch produces
`eligible_for_auto=False`. This is exactly A9B's already-accepted
`NewsRoutingContext` interface — `route_auto()` itself is never modified.

## 11. `AUTO` reuse discipline (select-once, no double fetch)

For an `AUTO` analysis, A9C calls `evaluate_news()` **at most once**,
then calls the accepted `route_auto()` **exactly once** with that
evaluation's `routing_context`. If the selected family is `NEWS`, A9C
reuses the already-produced NEWS `StrategyDecision` — it never re-fetches
the provider, never re-evaluates NEWS, and never calls
`evaluate_technical_strategy(NEWS)`. If the selected family is technical,
A9C calls the accepted `evaluate_technical_strategy()` exactly once for
that family. No post-selection fallback exists — A9C never re-derives a
selection from the resulting `StrategyDecision`'s own direction.

## 12. `risk-v0.3`

`app/multi_strategy/risk.py`'s `evaluate_risk_v3(strategy_decision,
features, analysis_candle, entry_price, trading_style) -> RiskDecisionV3`
ports risk-v0.2's exact deterministic geometry independently (never calls
`evaluate_risk_v2()`, never imports an A8 private `_...` helper) —
reusing the accepted immutable `app.risk.config.RISK_V0_1`
(`structure_buffer_atr=0.25`/`min_stop_atr=1.25`/`max_stop_atr=3.0`/
`tp1_r=2`/`tp2_r=3`/`tp3_r=4`, unretuned) and the accepted
`app.trading_modes.risk.STYLE_HORIZON_SECONDS` mapping verbatim.
`RiskDecisionV3` preserves the full `RiskDecisionV2` risk contract and
adds concrete `strategy_family`/`strategy_version` identity (no legacy
`style`/`horizon_bars` field). Geometry depends only on direction/entry/
ATR/structure/`TradingStyle` — never on strategy-score magnitude — so a
directional NEWS decision (`signal_strength=None`) still receives a
fully valid risk plan.

## 13. TREND_FOLLOWING risk parity

`tests/multi_strategy/test_risk_v3_parity.py` proves, using the real
evaluators on both sides (`evaluate_signal_v2`+`evaluate_risk_v2` vs.
`evaluate_trend_following`+`evaluate_risk_v3`), that every shared risk
field (`candidate_direction`/`direction`/`entry`/`atr14`/
`structure_reference`/`structure_stop`/`minimum_stop`/`risk_distance`/
`max_allowed_risk_distance`/`stop`/`targets`/`signal_strength`/
`confidence`/`risk_reasons`) and `expires_at` match exactly for BUY, SELL,
and the three rejection reasons (`SIGNAL_NOT_DIRECTIONAL`/
`ATR_TOO_SMALL`/`STOP_TOO_WIDE`) — the only intentional differences are
`risk_version` (`risk-v0.2` vs. `risk-v0.3`) and strategy identity
(`trend-baseline-v0.2` vs. `StrategyFamily.TREND_FOLLOWING`/
`trend-following-v0.1`).

## 14. `decision-support-analysis-v0.3`

`app/multi_strategy/analysis.py`'s `build_analysis_snapshot_v3(...)` is a
pure, provider-neutral composition (no network access) reusing the
accepted `MarketOverview`/`ReferenceQuote` and
`calculate_features_v2()`/the accepted analysis error semantics. It
produces `DecisionSupportAnalysisV3` (`contract_version`/`trading_style`/
`requested_strategy_family`/`selected_strategy_family`/
`market_overview`/`strategy_analysis`/`risk_scenario`/`versions`) — no
`technical_analysis` field, since the v3 product surface is
`strategy_analysis` (not every family is trend-following technical
analysis). `StrategyAnalysisV3` (`status`/`decision`/
`unavailable_reason`/`routing_audit`/`news_evidence`) and
`RiskScenarioV3` (`AVAILABLE`/`UNAVAILABLE_NO_REFERENCE_ENTRY`/
`UNAVAILABLE_STRATEGY`) each mechanically enforce their own shape
invariants; `DecisionSupportAnalysisV3` itself mechanically enforces:
`selected_strategy_family` is never `AUTO`; a manual request requires
`requested == selected`, no `routing_audit`, `versions.router_version =
None`; an `AUTO` request requires a `routing_audit` and
`versions.router_version = auto-router-v0.1`; an `AVAILABLE`
`strategy_analysis` requires its decision's `strategy_family`/
`strategy_version` to match `selected_strategy_family`/
`versions.strategy_version`; an `UNAVAILABLE` `strategy_analysis`
requires `selected_strategy_family == NEWS` and `risk_scenario.status ==
UNAVAILABLE_STRATEGY`.

## 15. Manual / `AUTO` composition flows

Manual technical (`TREND_FOLLOWING`/`MEAN_REVERSION`/`BREAKOUT`/
`SYSTEMATIC_QUANT`): the NEWS provider never participates (a supplied
`NewsFetchResult` is ignored); `evaluate_technical_strategy()` runs once;
`strategy_analysis.status = AVAILABLE`, `routing_audit = None`,
`news_evidence = None`. Manual `NEWS`: requires a `NewsFetchResult`;
`evaluate_news()` runs once; `UNAVAILABLE` → `strategy_analysis.status =
UNAVAILABLE` (never a fabricated `NO_TRADE`) and `risk_scenario =
UNAVAILABLE_STRATEGY`, ignoring any supplied reference quote; `AVAILABLE`
(including a valid `NO_TRADE`) → `strategy_analysis.status = AVAILABLE`.
`AUTO`: requires a `NewsFetchResult`; `evaluate_news()` then `route_auto()`
each run exactly once (§11); `AUTO` itself always resolves `AVAILABLE`
even when the NEWS provider was unavailable — the technical fallback
still produces a complete analysis, and the degradation is recorded in
`routing_audit`.

## 16. Risk composition

Risk is evaluated only when `strategy_analysis.status == AVAILABLE`.
Strategy `UNAVAILABLE` → `risk_scenario = UNAVAILABLE_STRATEGY`,
ignoring any reference quote. Strategy `AVAILABLE` with no reference
quote → `UNAVAILABLE_NO_REFERENCE_ENTRY` (`candle.close` is never
substituted as a fabricated entry). Strategy `AVAILABLE` with a quote →
symbol-alignment validated, `evaluate_risk_v3()` runs, `risk_scenario =
AVAILABLE` — a `NO_TRADE` `StrategyDecision` still counts as a completed,
`AVAILABLE` risk evaluation.

## 17. HTTP boundary — `GET /api/v3/analysis/{symbol}`

`app/api/analysis_v3.py` registers exactly this route with required query
parameters `timeframe`/`trading_style`/`strategy_family` (no alternate
strategy parameter, no client-selected news ticker); a missing parameter
is FastAPI's own `422`. `AnalysisV3HttpService`
(`app/api/analysis_v3_service.py`, no FastAPI import) canonicalizes every
input via `validate_symbol`/`validate_timeframe_v2`/
`validate_trading_style`/`validate_strategy_family` **before** any
provider call — an invalid value in any of the four causes zero market-
data, zero NEWS, and zero reference-quote traffic — and uses one
`reference_time` from the injected clock for market acquisition, NEWS
query/freshness, reference-quote freshness, and analysis composition.
Provider call discipline: a manual technical family never calls the NEWS
provider; manual `NEWS`/`AUTO` each call it exactly once; Alpha Vantage
is never called twice in one request; the reference-quote call is skipped
entirely when manual `NEWS` is already `UNAVAILABLE` (no risk decision
could exist regardless).

## 18. Server-owned dependencies

`get_market_data_service()` mirrors the accepted v2 `BinanceSpotProvider`
construction unchanged. `get_news_service()` builds `NewsSettings()`;
with no configured API key it yields `NewsService(provider=None)` (never
an application startup failure); otherwise it constructs
`AlphaVantageNewsProvider` and closes its owned `httpx` client after the
request. `get_quote_service()` mirrors the accepted v2
`BinanceReferenceQuoteProvider`/`ReferenceQuoteService` dependency
exactly. `app.config` was not modified.

## 19. HTTP error contract

`UnsupportedStrategyFamilyError` → `400`/`UNSUPPORTED_STRATEGY_FAMILY`
(new, stable code — the only error this boundary maps that A9B's own
error class does not already carry an HTTP status for);
`UnsupportedTradingStyle`/`MarketDataError` subclasses → their own
accepted `http_status`/`code`; the accepted `AnalysisError` codes
(`EMPTY_MARKET_DATA`/`INSUFFICIENT_FEATURE_HISTORY` → `503`;
`INVALID_MARKET_DATA` → `502`; `MISALIGNED_ANALYSIS_INPUT`/
`INVALID_REFERENCE_QUOTE` → `500`) reused unmodified; NEWS provider/key/
rate-limit/parser failure is never an HTTP error — manual `NEWS`
degrades to `200` with `strategy_analysis.status=UNAVAILABLE`, `AUTO`
degrades to `200` with a technical fallback and recorded routing
degradation; any unexpected exception → sanitized `500`/`INTERNAL_ERROR`
(no traceback, provider response, or API key leaked).

## 20. Trust boundary

The client may supply only `symbol`/`timeframe`/`trading_style`/
`strategy_family`. Every other query value a client might send
(`selected_strategy_family`/`router_version`/`strategy_version`/
`risk_version`/`feature_version`/`current_price`/`reference_entry`/
`entry`/`stop`/`tp1`/`news_ticker`/`news_url`/`event_id`/`published_at`/
`news_reaction_return`/`news_sentiment`/`signal_strength`/
`strategy_score`, etc.) is silently ignored — mechanically proven by
`tests/api/test_analysis_v3.py::test_fake_authoritative_query_values_
ignored`.

## 21. `ReferenceQuote` boundary

A9C reuses the accepted `ReferenceQuoteService`/
`BinanceReferenceQuoteProvider` completely unmodified — no
`ReferenceQuoteV3`, no second provider. `candle.close` is never
substituted as a fabricated reference entry (mechanically tested); a
reference quote whose symbol does not match the analysis symbol raises
`MisalignedAnalysisInputError`.

## 22. Original A9C History / AI boundary

A9C does not add History v3: no `sign_artifact()` call, no
`X-VSignal-History-Capture` header. No Gemini import, no explanation-v3,
no chart-review-v3 (mechanically tested by
`test_no_history_capture_header`).

D165 supersedes this original product limitation without changing A9C's
deterministic contract: the dedicated v3 Explanation endpoint adapts the
exact `DecisionSupportAnalysisV3` fact set into the accepted grounded
Explanation boundary, and History validates/saves the exact artifact as
`ANALYSIS_V3`. The original analysis-only endpoint remains unchanged.

## 23. Test evidence

`tests/multi_strategy/` gained `test_news.py`, `test_news_provider.py`,
`test_news_settings.py`, `test_risk_v3.py`, `test_risk_v3_parity.py`,
`test_analysis_v3.py`, and a shared `helpers_a9c.py` — 278 tests in the
package total (154 accepted A9B + 124 new A9C), all offline and
deterministic. `tests/api/test_analysis_v3.py` — 33 tests, every v3
provider dependency overridden, no live Binance/Alpha Vantage call. The
accepted A8/v2 regression (`tests/trading_modes`,
`tests/api/test_analysis_v2.py` — 187 tests) remains green and
unmodified. The full engine `pytest -q` suite was run once after the
focused suites passed. `ruff check` on every new file passes with zero
findings.

## 24. Live Alpha Vantage smoke — performed in D125 (PASSED)

The accepted A9A contract requires one controlled real Alpha Vantage
`NEWS_SENTIMENT` smoke before A9C's final concrete-provider acceptance.
That smoke was deliberately **not** performed in the D123 implementation
task or the D124 hardening task; it was performed as its own separately
authorized task in **D125 and PASSED** —
`LIVE_ALPHA_VANTAGE_SMOKE = PASSED`, see §29 for the sanitized evidence.
A9C nevertheless remains `REVIEW_PENDING`: passing the provider smoke
satisfies the concrete-provider gate, not the final acceptance closeout.

## 25. A10 non-scope

A9C does not touch A10 (Historical Signal Evaluation v2) or any later
phase. No forward-outcome tracking, no Performance UI, no historical
accuracy/win-rate evaluation exists in this package.

## 26. Zero protected-research impact

`R2C = LOCKED / DO NOT RUN`, `Phase 12B = LOCKED / DO NOT RUN`, `2025
MODEL PERFORMANCE = UNCONSUMED`, `2026 EXTERNAL HOLDOUT = UNTOUCHED` —
all preserved exactly. No file under `services/engine/research/` is
imported. `SYSTEMATIC_QUANT` (A9B, unmodified) already contained no ML;
A9C introduces none either. Binance live calls = 0, Alpha Vantage live
calls = 0, Gemini calls = 0 — every A9C test is offline/deterministic.

## 27. Frozen-path proof

Zero diff against the starting SHA under the accepted A9B core
(`app/multi_strategy/__init__.py`/`domain.py`/`models.py`/`errors.py`/
`strategies.py`/`router.py`), every frozen legacy path
(`app/trading_modes/`, `app/market_data/`, `app/features/`,
`app/signals/`, `app/risk/`, `app/reference_quotes/`, `app/analysis/`,
`app/backtest/`, `app/persistence/`, `app/config.py`, `app/__init__.py`),
the accepted v1/v2 API files (`app/api/analysis.py`/
`app/api/analysis_service.py`/`app/api/analysis_v2.py`/
`app/api/analysis_v2_service.py`/`app/api/__init__.py`/
`app/api/market_data.py`), `services/engine/pyproject.toml`,
`services/engine/research/`, `services/engine/alembic/`, `apps/web/`,
and `.github/`. The only accepted existing-file change is
`services/engine/app/main.py` (v3 router import/registration and a
narrow docstring update). New executable scope is confined to five new
`app/multi_strategy/` files, two new `app/api/` files, and the
corresponding new test files.

## 28. D124 external-review hardening (single-clock determinism)

External review of the D123 implementation returned **P0=0/P1=1/P2=0**.
The one P1 finding: `AlphaVantageNewsProvider._normalize_item()`
constructed `NewsEvent.fetched_at` with an independent wall-clock call
(`datetime.now(tz=UTC)`), even though the v3 HTTP orchestration
intentionally freezes one injected `reference_time` for the whole
request. Since `fetched_at` is authoritative returned metadata reachable
through `NewsEvaluation` → `NewsEvidence` → `StrategyAnalysisV3` →
`DecisionSupportAnalysisV3`, two executions with the same injected
`reference_time`, the same Alpha Vantage response, and the same market
data could differ merely because the host wall clock advanced — a
single-request-clock discipline violation.

**Fix:** `fetch_news()` now passes its own `reference_time` parameter
through to `_normalize_item()`, which uses it directly as `fetched_at`
for every normalized event from that fetch — no second clock call
anywhere in `app/multi_strategy/news_provider.py`. The provider's
request time window (`time_from`/`time_to`) was already based on the
same `reference_time` and is unchanged. `compute_event_id()`'s material
(`symbol`/`url`/`published_at`) and every duplicate-identity/selection
rule are unchanged — `fetched_at` was already, and remains, excluded
from event identity.

**Closure evidence** (`tests/multi_strategy/test_news_provider.py`):
`test_fetched_at_equals_injected_reference_time` proves a normalized
event's `fetched_at` equals the injected `reference_time` exactly;
`test_repeated_fetch_with_same_response_is_fully_deterministic` proves
two independent fetches of the same response with the same
`reference_time` produce byte-identical `NewsEvent.model_dump()`
payloads, not merely the same `event_id`;
`test_duplicate_event_ids_resolve_deterministically` was hardened to
compare the full `model_dump()` of the selected event (not just its
`source`) between forward- and reverse-order duplicate provider input;
`test_news_provider_module_has_no_wall_clock_call` is a narrow
source-level guard against a future regression reintroducing an
independent `datetime.now()` call, backed by the behavioral proofs
above. No A9C strategy policy, event-identity contract, NEWS-direction
threshold, `AUTO` routing, `risk-v0.3`, `analysis-v0.3`, API v3, or v2
behavior changed. A9C remains `REVIEW_PENDING`, not accepted; the
required controlled live Alpha Vantage smoke was not performed in D124
either — it was performed separately in D125 (see §29).

## 29. D125 controlled live Alpha Vantage provider smoke (PASSED)

The accepted A9A concrete-provider acceptance gate — one controlled real
Alpha Vantage `NEWS_SENTIMENT` request — was executed as its own
separately authorized task and **passed**. Sanitized evidence:

| Field | Value |
| --- | --- |
| Date/time (UTC) | `2026-09-21T15:57:19.969686+00:00` (the single smoke `reference_time`) |
| Symbol | `BTCUSDT` |
| Endpoint | the official Alpha Vantage query endpoint (`https://www.alphavantage.co/query`), verified as an exact match before the request |
| Function | `NEWS_SENTIMENT` |
| Live requests | exactly **1** (`NewsService.fetch()` called once) |
| `result.status` | `AVAILABLE` |
| `event_count` | `12` |
| Selected fresh `event_id` | `066d9890a4dd664d0344d3dd098246e86427dabefa9695173fcece9645739df2` |
| Selected fresh `published_at` | `2026-09-21T15:08:17+00:00` |
| Selected fresh `source` | `Cointelegraph` |

Every one of the 12 normalized live events satisfied the accepted
contract: `symbol == BTCUSDT`, `provider ==
ALPHA_VANTAGE_NEWS_SENTIMENT`, a valid deterministic `event_id`, a
non-empty `source`, a non-empty `title`, and **`fetched_at` exactly equal
to the single smoke `reference_time`**. That last assertion is a direct
live validation of the D124 single-clock fix (§28): before D124, twelve
events normalized in one response would each have carried a slightly
different `datetime.now()` value; they are now all identical to the one
injected request clock.

The run used only the existing application classes
(`NewsSettings` → `AlphaVantageNewsProvider` → `NewsService`), and the
provider's `httpx` client was closed in a `finally` block. No retry was
performed. No BUY/SELL NEWS signal was required or asserted — this smoke
validates the concrete provider integration, not market conditions or
strategy profitability.

**Secret handling.** The API key was configured locally through the
accepted secret-configuration boundary (`NewsSettings`, which reads the
`ALPHA_VANTAGE_API_KEY` environment variable / local `.env`) — so it
does of course exist on the operator's machine; the claim here is
narrower and precise. Its **value** was never printed to output, never
written into any log or evidence artifact, never committed to this
repository, and never written into tracked documentation. The key was
read only through `NewsSettings` and passed directly to the provider
constructor; the safety gate evaluated only `bool(api_key)` and the
exact base-URL match before the request. Also deliberately **not**
retained: the raw provider payload, any request URL containing the
`apikey` parameter, and any environment dump. Binance live calls = 0.
Gemini calls = 0. Alpha Vantage live calls = 1.

`LIVE_ALPHA_VANTAGE_SMOKE = PASSED`. A9C remains `REVIEW_PENDING` — the
final acceptance closeout is a separate future decision, and A9 remains
`ACTIVE`/not complete.

## 30. D126 post-smoke documentation consistency hardening

The post-D125 documentation review returned **P0=0/P1=0/P2=2** — the
live smoke itself passed and was not re-litigated; both findings were
current-state consistency only, and both are closed:

- **P2-1 — stale `app/main.py` module docstring.** It still asserted
  that "the required controlled live Alpha Vantage smoke remains pending
  the A9C acceptance gate", which became false the moment D125 passed.
  The opening docstring now records the D124 single-clock closure, the
  D125 smoke PASS (exactly one real provider request), and the
  still-outstanding status: A9C `REVIEW_PENDING`, A9 `ACTIVE`/not
  complete, A10 locked. The change is confined to that docstring —
  mechanically verified as **zero diff from `from __future__ import
  annotations` onward**, so no import, router registration, version, or
  any other runtime statement moved.
- **P2-2 — over-absolute API-key retention wording.** The D125 evidence
  had claimed the key was "never stored" / "not retained anywhere",
  which overstates the real guarantee. The corrected wording (§29 above,
  plus the matching text in
  `reviews/OPTION_A_A9C_REVIEW_CHECKLIST.md` and the D125
  `docs/DECISIONS.md` entry) states what is actually true and
  defensible: the key **was** configured locally through the accepted
  secret-configuration boundary (`NewsSettings`), and its **value** was
  never printed to output, never written into any log or evidence
  artifact, never committed to this repository, and never written into
  tracked documentation — with no environment dump, no `apikey`-bearing
  request URL, and no raw provider payload retained.

D126 is documentation/docstring only: no runtime semantics changed, no
test/dependency/migration/packaging change, no additional provider call
(Alpha Vantage live calls in D126 = 0, Binance = 0, Gemini = 0), the
D125 smoke was not rerun, and the API key was neither read nor touched.
Every accepted D125 evidence fact in §29 is preserved verbatim. A9C
remains `REVIEW_PENDING`; A9 remains `ACTIVE`/not complete; A10 remains
`LOCKED`.

## 31. D127 final acceptance — A9C accepted, A9 complete, A10 unlocked

**A9C — NEWS + Risk/Analysis v3 Integration is `DONE / ACCEPTED`.**

**Accepted A9C head:** `e3ad6016722160c0fd526086b83739fb8bf387d7`
(D126). Its CI run `35624057945` was green on both `engine` and `web`
for that exact SHA, and is the final regression gate for the accepted
head. D127 itself is acceptance/status documentation only — no runtime,
test, dependency, migration, research, or frontend change.

**Acceptance lineage**

| Decision | Contribution |
| --- | --- |
| D123 | NEWS + Risk/Analysis v3 runtime implementation |
| D124 | external-review single-clock hardening |
| D125 | controlled live Alpha Vantage `NEWS_SENTIMENT` evidence (PASS) |
| D126 | post-smoke documentation consistency hardening |
| D127 | final acceptance closeout (this section) |

**Final implementation / external-review result: PASS —
P0 = 0 / P1 = 0 / P2 = 0.** No remaining A9C acceptance blocker.
**`LIVE_ALPHA_VANTAGE_SMOKE = PASSED`** (the single D125 request; see
§29 — its evidence is unchanged and is not re-litigated here).

**What the accepted A9C slice includes**

- the provider-neutral normalized NEWS domain (`app/multi_strategy/news.py`);
- the deterministic Alpha Vantage `NEWS_SENTIMENT` adapter
  (`news_provider.py`) behind that boundary;
- the exact immutable server-owned crypto ticker mapping
  (`NEWS_SYMBOL_MAP`);
- deterministic event identity (`compute_event_id()`, `fetched_at`
  excluded by contract);
- deterministic fresh-event selection;
- stable provider degradation semantics (`NEWS_PROVIDER_NOT_CONFIGURED`
  / `_RATE_LIMITED` / `_UNAVAILABLE` / `_INVALID_RESPONSE`) — never an
  HTTP error;
- the scoreless `NEWS` `StrategyDecision`;
- post-publication market-reaction confirmation
  (`news_reaction_return`);
- deterministic `NEWS` → `AUTO` adaptation;
- select-once / no-post-selection-fallback `AUTO` reuse;
- `risk-v0.3`, with exact TREND_FOLLOWING parity against `risk-v0.2`
  mechanically proven;
- `decision-support-analysis-v0.3`;
- `GET /api/v3/analysis/{symbol}`;
- the `ReferenceQuote` trust boundary (the accepted
  `ReferenceQuoteService` reused unmodified);
- v1/v2 coexistence, with the accepted v1/v2 surfaces untouched;
- the single injected request clock (D124);
- one controlled real Alpha Vantage provider smoke (D125).

**A9 as a whole is `DONE / ACCEPTED`.** With A9A (`DONE / ACCEPTED`,
D119), A9B (`DONE / ACCEPTED`, D122), and A9C (`DONE / ACCEPTED`, D127)
all accepted, **A9 — Multi-Strategy Engine + Deterministic AUTO Router**
is complete. This acceptance is integration/determinism/contract
correctness only. It is **not** validation of autonomous trading, **not**
a profitability claim, and **not** a claim about "VSignal accuracy" or
NEWS predictive accuracy.

**Preserved accepted product contract.** `StrategyFamily` remains
`AUTO`/`TREND_FOLLOWING`/`MEAN_REVERSION`/`BREAKOUT`/`NEWS`/
`SYSTEMATIC_QUANT`; `TradingStyle` remains separate from strategy; all 4
TradingStyles × 7 Timeframes remain valid with no compatibility matrix;
`AUTO` remains deterministic server-side routing; `NEWS` uses
authoritative provider data plus deterministic market-reaction
confirmation; `SYSTEMATIC_QUANT` remains deterministic rules-based, not
ML; `Signal Strength` is not a probability.

**Preserved version identities** (no new version was created by this
closeout): `features-v0.2`; `trend-following-v0.1`;
`mean-reversion-v0.1`; `breakout-v0.1`; `news-event-response-v0.1`;
`systematic-quant-rules-v0.1`; `auto-router-v0.1`; `risk-v0.3`;
`decision-support-analysis-v0.3`.

**Secret handling (unchanged from D126's precise wording).** The Alpha
Vantage API key was configured locally through the accepted
secret-configuration boundary (`NewsSettings`); its **value** was never
printed, never written into any log or evidence artifact, never
committed to this repository, and never written into tracked
documentation; no environment dump was produced, no `apikey`-bearing
request URL was retained, and the raw provider payload was not retained.
D127 did not read, print, or modify the key.

**A10 — Historical Signal Evaluation v2 is `UNLOCKED / NEXT`**, and is
**not** implemented by this closeout — no historical-evaluation runtime
was started. **A11–A14 remain `LOCKED / FUTURE`.** Unlocking A10 does
**not** authorize opening any protected research artifact: `R2C =
LOCKED / DO NOT RUN`; `Phase 12B = LOCKED / DO NOT RUN`; `2025 MODEL
PERFORMANCE = UNCONSUMED`; `2026 EXTERNAL HOLDOUT = UNTOUCHED`.

**D127 network:** Alpha Vantage live calls = 0 (the D125 smoke was not
rerun — that single request remains the accepted live provider
evidence); Binance live calls = 0; Gemini calls = 0.
