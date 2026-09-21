VSignal — OPTION A / A9C IMPLEMENTATION
NEWS + Risk/Analysis v3 Integration

Implement ONLY A9C.

This is the final implementation slice of A9, but this task does NOT
accept A9C and does NOT mark A9 complete.

No A10 work.

============================================================
0. HARD START GATE
============================================================

Expected starting HEAD exactly:

d44c8e9a4af07bf5f1954b4a79b9748d60313126

Expected CI run:

35589885939

Before editing:

git status --short
git rev-parse HEAD

Require:

- clean working tree;
- exact HEAD above;
- CI run 35589885939 belongs to that exact SHA;
- engine = completed / success;
- web = completed / success;
- overall conclusion = success.

If any condition fails:

STOP.
Do not edit.
Do not commit.
Report status only.

Do not rerun old CI.

============================================================
1. ACCEPTED STARTING STATE
============================================================

A0-A8 = DONE / ACCEPTED

A9 = ACTIVE

A9A = DONE / ACCEPTED

A9B = DONE / ACCEPTED

Accepted A9B implementation lineage:

D120
c8407a83e7c42897096248ee61ca0c2b79369b8d

D121 docs hardening
c84620a95ac63f90bf19fb2e9953c7371efc701c

Accepted D122 closeout:
d44c8e9a4af07bf5f1954b4a79b9748d60313126

A9C = UNLOCKED / NEXT

A10-A14 = LOCKED / FUTURE

Protected research remains:

R2C = LOCKED / DO NOT RUN
Phase 12B = LOCKED / DO NOT RUN
2025 MODEL PERFORMANCE = UNCONSUMED
2026 EXTERNAL HOLDOUT = UNTOUCHED

============================================================
2. TARGETED READ DISCIPLINE
============================================================

Do not reread the whole repository.

Read only what is required.

Accepted design/status:

- docs/A9_MULTI_STRATEGY_AUTO_ROUTER_DESIGN.md
- docs/A9B_MULTI_STRATEGY_CORE_AUTO_ROUTER.md
- CURRENT_PHASE.md
- docs/ROADMAP.md

Accepted A9B runtime:

- services/engine/app/multi_strategy/domain.py
- services/engine/app/multi_strategy/models.py
- services/engine/app/multi_strategy/errors.py
- services/engine/app/multi_strategy/strategies.py
- services/engine/app/multi_strategy/router.py

Accepted A8 primitives:

- services/engine/app/trading_modes/domain.py
- services/engine/app/trading_modes/features.py
- services/engine/app/trading_modes/acquisition.py
- services/engine/app/trading_modes/risk.py
- services/engine/app/trading_modes/analysis.py

Risk primitives:

- services/engine/app/risk/config.py
- services/engine/app/risk/models.py
- services/engine/app/risk/errors.py

Reference quote:

- services/engine/app/reference_quotes/service.py
- services/engine/app/reference_quotes/binance.py

HTTP patterns:

- services/engine/app/api/analysis_v2.py
- services/engine/app/api/analysis_v2_service.py
- services/engine/app/main.py

Analysis primitives:

- services/engine/app/analysis/models.py
- services/engine/app/analysis/errors.py

Packaging:

- services/engine/pyproject.toml

Tests only as needed:

- services/engine/tests/multi_strategy/
- services/engine/tests/api/test_analysis_v2.py
- services/engine/tests/trading_modes/test_risk_v2.py
- services/engine/tests/trading_modes/test_risk_parity_v1.py
- services/engine/tests/trading_modes/test_analysis_v2.py

Do NOT open protected research result artifacts.

============================================================
3. FREEZE ACCEPTED A9B
============================================================

A9B is DONE / ACCEPTED.

Do NOT modify:

services/engine/app/multi_strategy/__init__.py
services/engine/app/multi_strategy/domain.py
services/engine/app/multi_strategy/models.py
services/engine/app/multi_strategy/errors.py
services/engine/app/multi_strategy/strategies.py
services/engine/app/multi_strategy/router.py

Do NOT modify any existing A9B test.

A9C must consume A9B through its accepted public module contracts.

In particular:

- reuse StrategyFamily;
- reuse STRATEGY_VERSIONS;
- reuse StrategyDecision;
- reuse NewsRoutingStatus;
- reuse NewsRoutingContext;
- reuse RoutingAudit;
- reuse route_auto();
- reuse evaluate_technical_strategy();

Do not redesign or patch A9B to make A9C easier.

============================================================
4. FREEZE A8 / LEGACY
============================================================

Do NOT modify:

services/engine/app/trading_modes/
services/engine/app/market_data/
services/engine/app/features/
services/engine/app/signals/
services/engine/app/risk/
services/engine/app/reference_quotes/
services/engine/app/analysis/
services/engine/app/backtest/
services/engine/app/persistence/
services/engine/app/config.py
services/engine/app/__init__.py

Do NOT modify accepted API files:

services/engine/app/api/analysis.py
services/engine/app/api/analysis_service.py
services/engine/app/api/analysis_v2.py
services/engine/app/api/analysis_v2_service.py
services/engine/app/api/__init__.py
services/engine/app/api/market_data.py

A8/v1/v2 semantics stay reproducible.

============================================================
5. A9C FILE SCOPE
============================================================

Add new A9C runtime files under the already-registered flat package:

services/engine/app/multi_strategy/news.py
services/engine/app/multi_strategy/news_provider.py
services/engine/app/multi_strategy/settings.py
services/engine/app/multi_strategy/risk.py
services/engine/app/multi_strategy/analysis.py

Add new API sibling modules:

services/engine/app/api/analysis_v3.py
services/engine/app/api/analysis_v3_service.py

Modify:

services/engine/app/main.py

ONLY for:
- v3 router import;
- include_router();
- narrowly accurate A9C docstring/status text.

Do NOT modify:

services/engine/pyproject.toml

`app.multi_strategy` is already registered.
There is no nested package.

============================================================
6. VERSION IDENTITIES
============================================================

Reuse accepted A9B strategy identities exactly.

Add/freeze:

RISK_VERSION_V3 =
"risk-v0.3"

DECISION_SUPPORT_ANALYSIS_VERSION_V3 =
"decision-support-analysis-v0.3"

Feature version remains:

features-v0.2

AUTO router remains:

auto-router-v0.1

No:
- features-v0.3;
- model version;
- ML version;
- confidence model;
- probability version.

============================================================
7. PACKAGE-LOCAL NEWS SETTINGS
============================================================

In:

app/multi_strategy/settings.py

create a small package-owned, immutable settings model using the already
installed pydantic-settings dependency.

Own only:

ALPHA_VANTAGE_API_KEY
ALPHA_VANTAGE_BASE_URL

Semantic fields:

alpha_vantage_api_key: str | None

alpha_vantage_base_url:
default exactly

https://www.alphavantage.co/query

Requirements:

- missing API key is valid at process startup;
- blank/whitespace-only API key normalizes to None;
- missing key means NEWS provider unavailable, not application startup
  failure;
- settings object is frozen/immutable;
- no NEWS threshold, lookback, ticker mapping, strategy policy, risk
  policy, or AUTO policy may be environment-configurable;
- tests must never require a real key.

Do NOT modify app/config.py.

============================================================
8. NEWS FROZEN POLICY
============================================================

In:

app/multi_strategy/news.py

freeze:

NEWS_LOOKBACK_SECONDS = 21600

Do NOT make it environment-configurable.

Freeze a read-only MappingProxyType:

BTCUSDT -> CRYPTO:BTC
ETHUSDT -> CRYPTO:ETH
BNBUSDT -> CRYPTO:BNB
SOLUSDT -> CRYPTO:SOL

No reachable mutable backing dict.

Freeze provider identity:

ALPHA_VANTAGE_NEWS_SENTIMENT

The browser/client never supplies the Alpha Vantage ticker.

============================================================
9. STABLE NEWS RESULT / REASON CODES
============================================================

Define stable package-owned constants at minimum:

NO_FRESH_RELEVANT_NEWS
NEWS_AWAITING_POST_PUBLICATION_CANDLE
INSUFFICIENT_NEWS_REACTION_HISTORY
NEWS_WITHOUT_MARKET_REACTION_CONFIRMATION

Provider degradation reasons at minimum:

NEWS_PROVIDER_NOT_CONFIGURED
NEWS_PROVIDER_RATE_LIMITED
NEWS_PROVIDER_UNAVAILABLE
NEWS_PROVIDER_INVALID_RESPONSE

Never surface:
- API keys;
- raw response bodies;
- tracebacks;
- provider exception reprs;
- arbitrary Alpha Vantage error text

as authoritative product reason strings.

============================================================
10. NORMALIZED NEWS EVENT
============================================================

Create immutable:

NewsEvent

Required fields:

event_id: str
symbol: str
provider: str
source: str
title: str
url: str
published_at: datetime
fetched_at: datetime

Requirements:

- symbol canonical;
- provider exactly ALPHA_VANTAGE_NEWS_SENTIMENT;
- source/title/url non-empty after trim;
- URL must be HTTP or HTTPS with a host;
- published_at exact timezone-aware UTC;
- fetched_at exact timezone-aware UTC;
- no article body;
- no summary required;
- no provider sentiment used as directional fact.

============================================================
11. EVENT ID
============================================================

Implement one canonical helper.

For event identity use SHA-256 over UTF-8 material exactly:

"alpha-vantage-news-v0.1\n"
+ canonical_symbol + "\n"
+ trimmed_provider_url + "\n"
+ canonical_published_at

For canonical_published_at use exactly:

published_at.astimezone(UTC).isoformat(timespec="seconds")

This yields the canonical `+00:00` UTC representation.

Do not:
- use Python hash();
- use UUID;
- include fetched_at;
- include provider sentiment;
- include response-array index.

Identical provider article identity across separate fetches must produce
the same event_id even if fetched_at differs.

============================================================
12. NEWS FETCH RESULT
============================================================

Create immutable:

NewsFetchResult

Fields:

status: NewsRoutingStatus
events: tuple[NewsEvent, ...]
degradation_reason: str | None

Invariants:

AVAILABLE:
- degradation_reason is None.

UNAVAILABLE:
- events == ();
- degradation_reason is non-empty.

This is provider availability only.

It does not itself decide BUY/SELL.

============================================================
13. PROVIDER PROTOCOL + SERVICE
============================================================

In `news.py`, define a minimal provider Protocol such as:

fetch_news(
    *,
    symbol: str,
    reference_time: datetime,
) -> tuple[NewsEvent, ...]

Then create:

NewsService

The service accepts:

provider: NewsProvider | None

Behavior:

provider is None
-> NewsFetchResult(
     UNAVAILABLE,
     (),
     NEWS_PROVIDER_NOT_CONFIGURED,
   )

Successful provider call
-> AVAILABLE with normalized events.

Provider rate-limit
-> UNAVAILABLE / NEWS_PROVIDER_RATE_LIMITED

Transport/server/provider outage
-> UNAVAILABLE / NEWS_PROVIDER_UNAVAILABLE

Malformed unusable provider response
-> UNAVAILABLE / NEWS_PROVIDER_INVALID_RESPONSE

NewsService must convert concrete-provider failures to explicit
degradation and never leak them as HTTP exceptions.

============================================================
14. ALPHA VANTAGE PROVIDER
============================================================

In:

app/multi_strategy/news_provider.py

implement:

AlphaVantageNewsProvider

Use existing:

httpx

No new dependency.

Constructor should support an injected `httpx.Client` for fully offline
tests, plus an owned-client production path.

One bounded timeout.

No retries.

Provide close() semantics matching accepted provider patterns.

============================================================
15. ALPHA VANTAGE REQUEST
============================================================

Use HTTP GET to the configured base URL with parameters:

function=NEWS_SENTIMENT

tickers=<server-owned NEWS symbol mapping>

time_from=<reference_time - 6h, UTC, YYYYMMDDTHHMM>

time_to=<reference_time, UTC, YYYYMMDDTHHMM>

sort=LATEST

limit=50

apikey=<server-owned API key>

The provider request must never receive:
- client ticker;
- client publication time;
- client article;
- client sentiment.

`reference_time` must be exact UTC.

============================================================
16. ALPHA VANTAGE RESPONSE HANDLING
============================================================

Handle:

HTTP 429:
rate-limited

HTTP 5xx:
provider unavailable

other non-200:
provider unavailable

invalid JSON:
invalid response

Top-level:

"Note"
-> rate-limited

"Information"
-> provider unavailable

"Error Message"
-> provider unavailable

Do not expose the text values publicly.

Normal successful payload must contain:

feed: list

Each article may use only these authoritative source fields:

title
url
source
time_published

Do NOT consume:

overall_sentiment_score
overall_sentiment_label
ticker_sentiment_score
ticker_sentiment_label

for strategy direction.

============================================================
17. ALPHA VANTAGE TIMESTAMP PARSING
============================================================

Parse:

time_published

using exact Alpha Vantage format:

%Y%m%dT%H%M%S

Interpret it as UTC.

Reject malformed timestamps for that item.

No local timezone assumption.

No event-occurrence timestamp may be inferred.

`published_at` means article publication time only.

============================================================
18. MALFORMED PROVIDER ITEMS
============================================================

Do not let provider response array order become authoritative.

For each feed item:

- normalize only if title/source/url/time_published are valid;
- invalid individual items may be skipped;
- if feed == []:
  provider call is valid and returns AVAILABLE with zero events;
- if feed was non-empty but ZERO items can be normalized:
  raise provider-invalid-response so NewsService returns
  UNAVAILABLE / NEWS_PROVIDER_INVALID_RESPONSE.

For duplicate event_id values:

deduplicate deterministically.

If conflicting duplicates share the same event_id, choose one using a
stable lexical tuple such as:

(source, title, url)

Never "first response item wins."

Return normalized events in deterministic order.

============================================================
19. FRESH EVENT SELECTION
============================================================

Create a pure deterministic helper.

Eligible event window:

reference_time - 6h
<= published_at
<= reference_time

No future-dated article.

Filter to exact canonical symbol.

When multiple eligible items exist:

1. greatest published_at;
2. if tied, lexicographically smallest event_id.

Any exact duplicate tie after that must still resolve deterministically
without using provider array order.

============================================================
20. NEWS EVIDENCE
============================================================

Create immutable:

NewsEvidence

Fields at minimum:

event: NewsEvent
reaction_anchor_close_time: datetime | None
reaction_anchor_close: Decimal | None
news_reaction_return: Decimal | None

This is deterministic audit evidence.

Do not include provider sentiment as directional evidence.

============================================================
21. NEWS EVALUATION RESULT
============================================================

Create immutable internal:

NewsEvaluation

Fields:

status: NewsRoutingStatus
decision: StrategyDecision | None
routing_context: NewsRoutingContext
evidence: NewsEvidence | None
unavailable_reason: str | None

Invariants:

UNAVAILABLE:
- decision is None;
- evidence is None;
- unavailable_reason non-empty;
- routing_context.status == UNAVAILABLE;
- eligible_for_auto == False;
- routing degradation reason matches unavailable_reason.

AVAILABLE:
- decision is not None;
- unavailable_reason is None;
- routing_context.status == AVAILABLE;
- routing_context.degradation_reason is None.

============================================================
22. PURE NEWS EVALUATOR
============================================================

Implement a pure deterministic:

evaluate_news(...)

Inputs:

NewsFetchResult
FeatureRow
analysis Candle
trusted chronological candle history
reference_time

No network.

No settings read.

No Gemini.

No provider sentiment.

Validate:

- features-v0.2;
- canonical symbol;
- canonical v2 timeframe;
- ready FeatureRow;
- FeatureRow / analysis candle / history identity alignment;
- exact UTC timestamps;
- analysis candle closed;
- finite volume_zscore20;
- finite atr14_pct;
- atr14_pct >= 0.

============================================================
23. NEWS UNAVAILABLE
============================================================

If NewsFetchResult.status == UNAVAILABLE:

return NewsEvaluation:

status = UNAVAILABLE

decision = None

routing_context =
NewsRoutingContext(
    status=UNAVAILABLE,
    eligible_for_auto=False,
    degradation_reason=<stable provider reason>,
)

evidence = None

unavailable_reason = same stable provider reason.

Do not fabricate NO_TRADE.

============================================================
24. NO FRESH NEWS
============================================================

If provider is AVAILABLE but no fresh eligible normalized event exists:

construct a NEWS StrategyDecision:

strategy_family = NEWS
strategy_version = news-event-response-v0.1
feature_version = features-v0.2
direction = NO_TRADE
strategy_score = None
max_abs_strategy_score = None
signal_strength = None
confidence = None
contributions = ()
quality_reasons =
(NO_FRESH_RELEVANT_NEWS,)

routing context:

AVAILABLE
eligible_for_auto=False
degradation_reason=None

evidence = None.

============================================================
25. POST-PUBLICATION REACTION
============================================================

For the selected fresh event:

Let analysis_candle be the latest authoritative closed candle used by the
analysis.

If:

event.published_at >= analysis_candle.close_time

return available NEWS NO_TRADE:

NEWS_AWAITING_POST_PUBLICATION_CANDLE

Evidence contains the selected event but no reaction anchor/return.

Otherwise find the latest trusted closed candle whose:

close_time <= event.published_at

Call it reaction_anchor.

If none exists:

return available NEWS NO_TRADE:

INSUFFICIENT_NEWS_REACTION_HISTORY

Evidence contains the event but reaction values are None.

Otherwise:

news_reaction_return =
analysis_candle.close / reaction_anchor.close - 1

Use Decimal arithmetic for candle-price reaction evidence.

No future candle.

No `FeatureRow.return_1` substitution.

============================================================
26. NEWS DIRECTION
============================================================

Directional confirmation requires BOTH:

features.volume_zscore20 >= 1.0

and:

abs(news_reaction_return)
>=
0.5 * Decimal(str(features.atr14_pct))

Also require:

news_reaction_return != 0

If all pass:

news_reaction_return > 0 -> BUY
news_reaction_return < 0 -> SELL

Construct scoreless NEWS StrategyDecision:

strategy_score = None
max_abs_strategy_score = None
signal_strength = None
confidence = None
contributions = ()
quality_reasons = ()

If not confirmed:

NO_TRADE
quality_reasons =
(NEWS_WITHOUT_MARKET_REACTION_CONFIRMATION,)

NEWS remains scoreless in every branch.

============================================================
27. NEWS -> AUTO ADAPTATION
============================================================

For an AVAILABLE NewsEvaluation:

routing_context.eligible_for_auto is True
ONLY when its NEWS StrategyDecision.direction is BUY or SELL.

For every NEWS NO_TRADE branch:

eligible_for_auto = False.

For provider UNAVAILABLE:

eligible_for_auto = False with degradation reason.

A9C must use this already-accepted A9B interface.

Do not modify route_auto().

============================================================
28. AUTO NEWS REUSE
============================================================

For AUTO analysis:

evaluate NEWS context at most once.

Then call accepted:

route_auto(features, news_evaluation.routing_context)

exactly once.

If selected family == NEWS:

reuse the already-produced NEWS StrategyDecision.

Do NOT:
- fetch provider again;
- evaluate NEWS again;
- call evaluate_technical_strategy(NEWS).

If selected family is technical:

call accepted evaluate_technical_strategy() exactly for that selected
technical family.

No post-selection fallback.

============================================================
29. RISK-V0.3
============================================================

In:

app/multi_strategy/risk.py

freeze:

RISK_VERSION_V3 = "risk-v0.3"

Create immutable:

RiskDecisionV3

Fields must preserve the full accepted RiskDecisionV2 risk contract and
add concrete strategy identity.

Required fields:

risk_version
strategy_family
strategy_version
feature_version

symbol
timeframe
analysis_open_time

trading_style

candidate_direction
direction

analysis_price
entry

atr14
structure_reference
structure_stop
minimum_stop
risk_distance
max_allowed_risk_distance
stop

targets

holding_horizon_seconds
expires_at

signal_strength
confidence

risk_reasons

No legacy:

style
horizon_bars

============================================================
30. RISK-V0.3 INPUT
============================================================

Implement:

evaluate_risk_v3(
    strategy_decision: StrategyDecision,
    features: FeatureRow,
    analysis_candle: Candle,
    entry_price: Decimal,
    trading_style: TradingStyle,
) -> RiskDecisionV3

Reuse accepted immutable:

app.risk.config.RISK_V0_1

and:

app.trading_modes.risk.STYLE_HORIZON_SECONDS

and accepted:

Target
SIGNAL_NOT_DIRECTIONAL
ATR_TOO_SMALL
STOP_TOO_WIDE

Do NOT mutate those objects.

Do NOT call evaluate_risk_v2() from production A9C risk code.

Do NOT import A8 private `_...` helpers as a shortcut.

Port the deterministic geometry in the new A9C module.

============================================================
31. RISK GEOMETRY
============================================================

Preserve exactly:

structure_buffer_atr = 0.25

min_stop_atr = 1.25

max_stop_atr = 3.0

TP1 = 2R
TP2 = 3R
TP3 = 4R

Expiry:

holding_horizon_seconds =
STYLE_HORIZON_SECONDS[trading_style]

expires_at =
analysis_candle.close_time
+ holding_horizon_seconds

For any NO_TRADE/rejected plan:

holding_horizon_seconds = None
expires_at = None

trading_style remains present.

strategy_family / strategy_version always preserve the concrete decision
identity.

============================================================
32. RISK-V0.3 NEWS SUPPORT
============================================================

Risk-v0.3 must support a directional NEWS StrategyDecision even though:

signal_strength is None.

Do not require score or strength for directional risk.

Geometry depends on:

direction
entry
ATR
structure
TradingStyle

not strategy score magnitude.

============================================================
33. TREND RISK PARITY
============================================================

Mandatory parity test:

For equivalent TREND_FOLLOWING inputs compare:

A8:

evaluate_signal_v2(...)
evaluate_risk_v2(...)

against A9:

evaluate_trend_following(...)
evaluate_risk_v3(...)

Shared risk semantics must be exact.

Expected intentional differences only:

risk_version:
risk-v0.2 vs risk-v0.3

strategy identity:
trend-baseline-v0.2 vs
StrategyFamily.TREND_FOLLOWING /
trend-following-v0.1

All geometry fields, final direction, analysis price, entry, ATR,
structure values, risk distance, stop, targets, TradingStyle, horizon,
expires_at, signal strength, confidence, and risk reasons must match.

Prove BUY and SELL.

Also prove representative rejection parity:

SIGNAL_NOT_DIRECTIONAL
ATR_TOO_SMALL
STOP_TOO_WIDE

============================================================
34. ANALYSIS-V0.3 MODELS
============================================================

In:

app/multi_strategy/analysis.py

freeze:

DECISION_SUPPORT_ANALYSIS_VERSION_V3 =
"decision-support-analysis-v0.3"

Reuse accepted:

MarketOverview
ReferenceQuote

where semantics remain correct.

Create new v3-specific product models.

============================================================
35. STRATEGY ANALYSIS STATUS
============================================================

Create:

StrategyAnalysisStatus

exactly:

AVAILABLE
UNAVAILABLE

Create immutable:

StrategyAnalysisV3

Fields:

status: StrategyAnalysisStatus
decision: StrategyDecision | None
unavailable_reason: str | None
routing_audit: RoutingAudit | None
news_evidence: NewsEvidence | None

Invariants:

AVAILABLE:
- decision must exist;
- unavailable_reason is None.

UNAVAILABLE:
- decision is None;
- unavailable_reason non-empty.

Manual requests:
routing_audit = None.

AUTO:
routing_audit must exist.

============================================================
36. RISK SCENARIO V3
============================================================

Create:

RiskScenarioStatusV3

exactly:

AVAILABLE
UNAVAILABLE_NO_REFERENCE_ENTRY
UNAVAILABLE_STRATEGY

Create immutable:

RiskScenarioV3

Fields:

status
analysis_price
reference_entry
entry_source
entry_as_of
decision: RiskDecisionV3 | None

Semantics:

strategy unavailable
-> UNAVAILABLE_STRATEGY
-> no fabricated risk decision.

strategy available but no trusted ReferenceQuote
-> UNAVAILABLE_NO_REFERENCE_ENTRY.

strategy available + trusted quote + evaluate_risk_v3 ran
-> AVAILABLE

even if risk decision final direction is NO_TRADE.

Never substitute candle.close as reference entry.

============================================================
37. ANALYSIS VERSIONS V3
============================================================

Create immutable:

AnalysisVersionsV3

Fields:

contract_version
feature_version
strategy_version
risk_version
router_version: str | None

Freeze:

contract_version =
decision-support-analysis-v0.3

feature_version =
features-v0.2

strategy_version =
STRATEGY_VERSIONS[selected_strategy_family]

risk_version =
risk-v0.3

AUTO:
router_version =
auto-router-v0.1

manual:
router_version = None

No `baseline_strategy_version`.

============================================================
38. TOP-LEVEL ANALYSIS V3
============================================================

Create immutable:

DecisionSupportAnalysisV3

Fields:

contract_version

trading_style

requested_strategy_family
selected_strategy_family

market_overview
strategy_analysis
risk_scenario
versions

No `technical_analysis` field in v3.

The v3 product surface is:

strategy_analysis

because not every family is trend-following technical analysis.

============================================================
39. TOP-LEVEL IDENTITY INVARIANTS
============================================================

Mechanically enforce:

selected_strategy_family != AUTO

Manual request:

requested == selected

routing_audit == None
versions.router_version == None

AUTO request:

requested == AUTO
routing_audit exists
versions.router_version == auto-router-v0.1

When strategy is AVAILABLE:

strategy_analysis.decision.strategy_family
==
selected_strategy_family

strategy_analysis.decision.strategy_version
==
versions.strategy_version

When strategy is UNAVAILABLE:

selected_strategy_family must be NEWS

and risk_scenario.status must be:

UNAVAILABLE_STRATEGY

============================================================
40. BUILD_ANALYSIS_SNAPSHOT_V3
============================================================

Implement a pure, provider-neutral:

build_analysis_snapshot_v3(...)

No network access.

Inputs at minimum:

candles
trading_style
requested_strategy_family
reference_time
reference_quote: ReferenceQuote | None
news_fetch_result: NewsFetchResult | None

It owns deterministic composition only.

============================================================
41. MARKET / FEATURE PIPELINE
============================================================

Reuse:

calculate_features_v2

and accepted analysis error semantics.

Require:

- non-empty candles;
- exact UTC timestamps;
- valid chronological closed candle sequence;
- latest FeatureRow aligns to latest candle;
- latest FeatureRow ready.

Map FeatureInputError / FeatureCalculationError to the accepted sanitized
analysis invalid-market-data error, as v2 already does.

MarketOverview remains based on:

latest authoritative closed candle
features-v0.2
server-owned fetched_at/provider.

============================================================
42. MANUAL TECHNICAL STRATEGY FLOW
============================================================

For manual:

TREND_FOLLOWING
MEAN_REVERSION
BREAKOUT
SYSTEMATIC_QUANT

Require:

news_fetch_result is not used.

Set:

requested_strategy_family =
selected_strategy_family =
requested family

Evaluate:

evaluate_technical_strategy(
    features,
    requested family,
)

strategy status = AVAILABLE

routing audit = None

news evidence = None

No NEWS provider fact participates.

============================================================
43. MANUAL NEWS FLOW
============================================================

For requested NEWS:

require a NewsFetchResult.

Call pure evaluate_news() exactly once.

Set:

requested_strategy_family = NEWS
selected_strategy_family = NEWS

If NEWS evaluation UNAVAILABLE:

strategy_analysis.status = UNAVAILABLE
decision = None
unavailable_reason = provider degradation reason
routing_audit = None
news_evidence = None

risk_scenario =
UNAVAILABLE_STRATEGY

Do not fabricate NO_TRADE.

If NEWS is AVAILABLE:

strategy_analysis.status = AVAILABLE
decision = NEWS StrategyDecision
routing_audit = None
news_evidence = NewsEvaluation.evidence

NO_TRADE from valid NEWS evaluation remains AVAILABLE strategy analysis.

============================================================
44. AUTO FLOW
============================================================

For requested AUTO:

require a NewsFetchResult.

Call evaluate_news() once.

Then:

route_decision =
route_auto(
    features,
    news_evaluation.routing_context,
)

Set:

requested_strategy_family = AUTO
selected_strategy_family =
route_decision.selected_strategy_family

routing_audit =
route_decision.audit

If selected NEWS:

reuse news_evaluation.decision.

It must exist and must be directional.

If selected technical family:

call accepted evaluate_technical_strategy() for that family.

AUTO itself remains AVAILABLE even if NEWS provider was unavailable.

news provider degradation remains recorded in routing audit.

news_evidence may be included whenever a fresh authoritative event was
selected/evaluated, even if AUTO ultimately selected a technical family.

Do not re-route based on the resulting StrategyDecision direction.

============================================================
45. RISK COMPOSITION
============================================================

Risk is evaluated only if:

strategy_analysis.status == AVAILABLE

If strategy unavailable:

RiskScenarioV3 =
UNAVAILABLE_STRATEGY

and ignore any reference quote for risk decision construction.

If strategy available and reference_quote is None:

RiskScenarioV3 =
UNAVAILABLE_NO_REFERENCE_ENTRY

If strategy available and quote exists:

validate quote symbol alignment.

Call:

evaluate_risk_v3(...)

RiskScenarioV3 =
AVAILABLE

A StrategyDecision that is NO_TRADE still counts as an available strategy
evaluation.

============================================================
46. BUILD RESULT
============================================================

Create frozen dataclass:

AnalysisBuildResultV3

At minimum:

analysis
candle
features
strategy_decision: StrategyDecision | None
risk_decision: RiskDecisionV3 | None
market_data_as_of
recent_candles
news_evaluation: NewsEvaluation | None

No Gemini context builders.

No History signing helpers.

============================================================
47. HTTP SERVICE
============================================================

Create:

app/api/analysis_v3_service.py

with:

AnalysisV3HttpService

Dependencies:

TradingModeMarketDataService
ReferenceQuoteService
NewsService
injectable clock

No FastAPI imports in the service.

============================================================
48. VALIDATE BEFORE PROVIDERS
============================================================

Before ANY provider call, canonicalize:

symbol
timeframe
trading_style
strategy_family

Use accepted:

validate_symbol
validate_timeframe_v2
validate_trading_style
validate_strategy_family

Invalid any input:

ZERO market-data calls
ZERO news calls
ZERO reference-quote calls.

Use ONE clock value:

reference_time

for:

market acquisition
news query/freshness
reference quote freshness
analysis composition.

============================================================
49. PROVIDER CALL DISCIPLINE
============================================================

Manual technical family:

market-data provider: yes
news provider: ZERO
reference quote: yes

Manual NEWS:

market data first.

Then NEWS once.

If NEWS fetch status is UNAVAILABLE:

the service MAY skip the reference-quote call because no risk decision can
exist.

If NEWS available:

reference quote may be fetched once.

AUTO:

market data once
NEWS once
reference quote once

Never call Alpha Vantage twice in one analysis request.

Never call NEWS for manual technical families.

No Gemini.

============================================================
50. HTTP V3 ROUTE
============================================================

Create:

app/api/analysis_v3.py

Exact route:

GET /api/v3/analysis/{symbol}

Required query parameters:

timeframe
trading_style
strategy_family

Response model:

DecisionSupportAnalysisV3

No alternate strategy parameter.

No client-selected news ticker.

============================================================
51. SERVER-OWNED DEPENDENCIES
============================================================

Create v3-owned dependencies.

Market data:

BinanceSpotProvider
-> TradingModeMarketDataService

Reference quote:

BinanceReferenceQuoteProvider
-> ReferenceQuoteService

NEWS:

NewsSettings

if API key absent:
NewsService(provider=None)

if API key present:
AlphaVantageNewsProvider
-> NewsService

Close every owned HTTP client.

Do not modify app.config.

============================================================
52. HTTP ERROR CONTRACT
============================================================

Missing required query parameter:
FastAPI 422.

Unsupported symbol:
400 with accepted stable MarketDataError code.

Unsupported timeframe:
400 with accepted stable MarketDataError code.

Unsupported trading style:
400 with:
UNSUPPORTED_TRADING_STYLE

Unsupported strategy family:
400 with stable code:

UNSUPPORTED_STRATEGY_FAMILY

NEWS provider/key/rate-limit/parser failure:
NOT an HTTP error.

Manual NEWS:
200 with strategy_analysis.status=UNAVAILABLE.

AUTO:
200 with technical fallback and routing degradation.

Market-data unavailable/rate-limited:
preserve accepted HTTP semantics.

Empty market data:
503.

Insufficient feature history:
503.

Invalid market data:
502.

Unexpected internal exception:
500 with sanitized:

INTERNAL_ERROR

Do not leak traceback/provider response/API key.

============================================================
53. TRUST BOUNDARY
============================================================

The client may supply ONLY:

symbol
timeframe
trading_style
strategy_family

Ignore extra fake query values such as:

selected_strategy_family
router_version
strategy_version
risk_version
feature_version
current_price
reference_entry
entry
stop
tp1
news_ticker
news_url
event_id
published_at
news_reaction_return
news_sentiment
signal_strength
strategy_score

None may become authoritative.

============================================================
54. V3 HISTORY / AI BOUNDARY
============================================================

A9C does NOT add History v3.

Do not call:

sign_artifact()

Do not emit:

X-VSignal-History-Capture

Do not import Gemini.

Do not add explanation-v3.

Do not add chart-review-v3.

============================================================
55. APP REGISTRATION
============================================================

Modify app/main.py only to:

import analysis_v3 router

include analysis_v3 router

and narrowly update explanatory docstring text.

Do not alter existing router registration order/behavior except adding v3.

============================================================
56. REQUIRED NEWS TESTS
============================================================

Add new A9C tests without modifying accepted A9B tests.

Suggested new files under:

services/engine/tests/multi_strategy/

test_news.py
test_news_provider.py
test_news_settings.py
test_risk_v3.py
test_risk_v3_parity.py
test_analysis_v3.py

A small helpers_a9c.py is allowed.

Prove:

- exact immutable symbol mapping;
- mapping mutation raises;
- NEWS_LOOKBACK_SECONDS == 21600;
- event_id exact deterministic SHA-256;
- fetched_at does not affect event_id;
- URL/published_at normalization;
- invalid event identity rejected;
- fresh-window lower/upper bounds;
- future event excluded;
- latest published event selected;
- tie -> smallest event_id;
- provider order never changes selection;
- duplicate provider items resolve deterministically.

============================================================
57. PROVIDER TESTS
============================================================

Use:

httpx.MockTransport
or injected fake httpx.Client.

NO live Alpha Vantage.

Prove exact query:

NEWS_SENTIMENT
correct CRYPTO ticker
time_from
time_to
sort=LATEST
limit=50
apikey

Prove:

200 feed parses;
empty feed is AVAILABLE / zero events;
HTTP 429 -> RATE_LIMITED;
HTTP 5xx -> UNAVAILABLE;
bad JSON -> INVALID_RESPONSE;
top-level Note -> RATE_LIMITED;
Information -> UNAVAILABLE;
Error Message -> UNAVAILABLE;
missing/non-list feed -> INVALID_RESPONSE;
all malformed non-empty feed -> INVALID_RESPONSE;
one malformed + one valid item still yields deterministic valid event;
time_published parsed as exact UTC.

No raw provider message or API key in public degradation reason.

============================================================
58. NEWS STRATEGY TESTS
============================================================

Prove:

provider unavailable:
decision None / UNAVAILABLE

no fresh relevant news:
AVAILABLE + NO_TRADE + NO_FRESH_RELEVANT_NEWS

published_at == analysis_candle.close_time:
NEWS_AWAITING_POST_PUBLICATION_CANDLE

published_at > analysis close:
NEWS_AWAITING_POST_PUBLICATION_CANDLE

no anchor:
INSUFFICIENT_NEWS_REACTION_HISTORY

anchor selection uses latest close_time <= published_at

reaction uses:

analysis close / anchor close - 1

and NOT FeatureRow.return_1.

positive confirmed reaction:
BUY

negative confirmed reaction:
SELL

insufficient volume:
NO_TRADE

reaction below ATR threshold:
NO_TRADE

zero reaction:
NO_TRADE

provider sentiment fields never affect direction.

NEWS always:

strategy_score None
max_abs_strategy_score None
signal_strength None
confidence None.

============================================================
59. AUTO INTEGRATION TESTS
============================================================

Prove:

directional eligible NEWS
-> route_auto selects NEWS
-> precomputed NEWS decision reused.

Available but NEWS NO_TRADE:
-> eligible_for_auto False
-> technical routing continues.

Provider unavailable:
-> AUTO remains available
-> technical family selected
-> routing audit has UNAVAILABLE + stable degradation reason.

Exactly one NEWS fetch/evaluation per AUTO request.

No second NEWS evaluation after NEWS selection.

No post-selection fallback.

============================================================
60. RISK-V0.3 TESTS
============================================================

Prove:

RiskDecisionV3 frozen.

Correct version:

risk-v0.3.

Concrete strategy family/version preserved.

All four TradingStyle horizons exact.

No style/timeframe compatibility matrix.

BUY geometry.

SELL geometry.

SIGNAL_NOT_DIRECTIONAL.

ATR_TOO_SMALL.

STOP_TOO_WIDE.

NEWS directional decision with signal_strength=None can still receive a
valid risk plan.

No risk retuning.

============================================================
61. RISK PARITY TESTS
============================================================

TREND_FOLLOWING parity against risk-v0.2:

BUY + SELL.

Use equivalent:

features
analysis candle
entry
TradingStyle

Compare every shared semantic field.

Also compare representative rejection behavior.

Only expected provenance differences are allowed.

============================================================
62. ANALYSIS-V3 TESTS
============================================================

Pure builder tests must prove:

manual technical:
requested == selected
no routing audit
no news evidence
available StrategyDecision

manual NEWS provider unavailable:
requested NEWS
selected NEWS
strategy status UNAVAILABLE
decision None
risk status UNAVAILABLE_STRATEGY

manual NEWS valid NO_TRADE:
strategy status AVAILABLE
decision NEWS / NO_TRADE

AUTO news unavailable:
requested AUTO
selected technical
strategy AVAILABLE
routing degradation recorded

AUTO news directional:
selected NEWS
decision NEWS
routing audit NEWS_ELIGIBLE

AUTO technical:
selected family exact.

versions.strategy_version always selected concrete family version.

router_version:
AUTO exact
manual None.

contract:
decision-support-analysis-v0.3

feature:
features-v0.2

risk:
risk-v0.3

No technical_analysis field.

============================================================
63. REFERENCE QUOTE TESTS
============================================================

Prove:

strategy unavailable:
risk status UNAVAILABLE_STRATEGY

available strategy + missing quote:
UNAVAILABLE_NO_REFERENCE_ENTRY

available strategy + quote:
AVAILABLE

candle.close never substituted.

reference quote symbol mismatch rejected.

Risk entry remains accepted server-owned ReferenceQuote only.

============================================================
64. API V3 TESTS
============================================================

Create:

services/engine/tests/api/test_analysis_v3.py

Override ALL v3 provider dependencies.

No live Binance.
No live Alpha Vantage.

Prove:

success response shape.

required:
timeframe
trading_style
strategy_family.

strategy-family normalization.

style normalization.

all seven timeframes accepted.

representative unconventional Style x Timeframe accepted.

manual technical -> zero NEWS calls.

manual NEWS -> NEWS call.

AUTO -> NEWS call.

invalid symbol -> zero all provider calls.

invalid timeframe -> zero all provider calls.

invalid style -> zero all provider calls.

invalid strategy family -> zero all provider calls.

manual NEWS unavailable -> HTTP 200 strategy UNAVAILABLE.

AUTO NEWS unavailable -> HTTP 200 technical selected + degradation.

quote unavailable degrades only risk for available strategy.

fake authoritative query values ignored.

no History capture header.

unexpected error sanitized.

============================================================
65. V2 COEXISTENCE REGRESSION
============================================================

A9C must not change v2.

Run accepted v2 regressions, including:

tests/trading_modes
tests/api/test_analysis_v2.py

The response from:

GET /api/v2/analysis/{symbol}

must remain untouched.

No strategy_family requirement appears on v2.

============================================================
66. PACKAGE / DEPENDENCY CHECK
============================================================

Do NOT modify:

services/engine/pyproject.toml

A9B already registered:

app.multi_strategy

Do not add:
- Alpha Vantage SDK;
- requests;
- crypto-news library;
- ML dependency.

Use existing httpx.

============================================================
67. LIVE NETWORK POLICY
============================================================

During D123 implementation/testing:

Binance live calls = 0
Alpha Vantage live calls = 0
Gemini calls = 0

All provider tests use mocks/fakes.

IMPORTANT:

The accepted A9A contract requires ONE controlled real Alpha Vantage
NEWS_SENTIMENT smoke BEFORE FINAL A9C ACCEPTANCE.

Do NOT perform that smoke in D123.

Instead record:

LIVE_ALPHA_VANTAGE_SMOKE = PENDING_ACCEPTANCE_GATE

Do not claim concrete NEWS provider acceptance yet.

============================================================
68. DOCUMENTATION
============================================================

Create:

docs/A9C_NEWS_RISK_ANALYSIS_V3.md

Document:

- architecture;
- Alpha Vantage trust boundary;
- exact symbol mapping;
- event normalization/id;
- deterministic selection;
- provider degradation;
- post-publication reaction;
- NEWS StrategyDecision;
- AUTO reuse;
- risk-v0.3;
- risk parity;
- analysis-v0.3;
- API v3;
- ReferenceQuote boundary;
- settings;
- call discipline;
- no History/AI;
- tests;
- live Alpha Vantage smoke still pending;
- A10 non-scope;
- protected research untouched.

Create:

reviews/OPTION_A_A9C_REVIEW_CHECKLIST.md

Leave genuine external-review and live-smoke acceptance boxes unchecked.

Save this prompt verbatim:

prompts/OPTION_A_A9C_IMPLEMENTATION_PROMPT.md

Append:

D123 — A9C NEWS + Risk/Analysis v3 implementation

to:

docs/DECISIONS.md

Update:

CURRENT_PHASE.md
docs/ROADMAP.md

README.md only if required to remove a direct contradiction.

============================================================
69. STATUS AFTER D123
============================================================

A0-A8 = DONE / ACCEPTED

A9 = ACTIVE / NOT COMPLETE

A9A = DONE / ACCEPTED
A9B = DONE / ACCEPTED
A9C = REVIEW_PENDING

A10-A14 = LOCKED / FUTURE

LIVE_ALPHA_VANTAGE_SMOKE =
PENDING_ACCEPTANCE_GATE

Do NOT mark A9C accepted.
Do NOT mark A9 DONE.
Do NOT unlock A10.

============================================================
70. VALIDATION ORDER
============================================================

From services/engine:

1. Focused lint:

ruff check \
  app/multi_strategy/news.py \
  app/multi_strategy/news_provider.py \
  app/multi_strategy/settings.py \
  app/multi_strategy/risk.py \
  app/multi_strategy/analysis.py \
  app/api/analysis_v3.py \
  app/api/analysis_v3_service.py \
  tests/multi_strategy \
  tests/api/test_analysis_v3.py

2. A9 package tests:

pytest -q tests/multi_strategy

3. API v3:

pytest -q tests/api/test_analysis_v3.py

4. Accepted A8/v2 regression:

pytest -q \
  tests/trading_modes \
  tests/api/test_analysis_v2.py

5. Accepted A9B regression is already included through:

tests/multi_strategy

Do not edit accepted A9B tests.

6. Full engine ONCE:

pytest -q

Do not repeatedly run full pytest.

Then from repo root:

git diff --check
git diff --name-only
git status --short

============================================================
71. MECHANICAL DIFF PROOF
============================================================

Against starting SHA:

d44c8e9a4af07bf5f1954b4a79b9748d60313126

Allowed executable changes:

NEW:
services/engine/app/multi_strategy/news.py
services/engine/app/multi_strategy/news_provider.py
services/engine/app/multi_strategy/settings.py
services/engine/app/multi_strategy/risk.py
services/engine/app/multi_strategy/analysis.py

NEW:
services/engine/app/api/analysis_v3.py
services/engine/app/api/analysis_v3_service.py

MODIFIED:
services/engine/app/main.py

NEW A9C test files only.

Plus docs/review/prompt/status evidence.

Prove ZERO diff under accepted A9B core:

services/engine/app/multi_strategy/__init__.py
services/engine/app/multi_strategy/domain.py
services/engine/app/multi_strategy/models.py
services/engine/app/multi_strategy/errors.py
services/engine/app/multi_strategy/strategies.py
services/engine/app/multi_strategy/router.py

Prove zero diff under:

services/engine/app/trading_modes/
services/engine/app/market_data/
services/engine/app/features/
services/engine/app/signals/
services/engine/app/risk/
services/engine/app/reference_quotes/
services/engine/app/analysis/
services/engine/app/backtest/
services/engine/app/persistence/
services/engine/app/config.py
services/engine/app/__init__.py

services/engine/app/api/analysis.py
services/engine/app/api/analysis_service.py
services/engine/app/api/analysis_v2.py
services/engine/app/api/analysis_v2_service.py
services/engine/app/api/__init__.py
services/engine/app/api/market_data.py

services/engine/pyproject.toml

services/engine/research/
services/engine/alembic/
apps/web/
.github/

============================================================
72. RESEARCH ISOLATION
============================================================

Preserve exactly:

R2C = LOCKED / DO NOT RUN
Phase 12B = LOCKED / DO NOT RUN
2025 MODEL PERFORMANCE = UNCONSUMED
2026 EXTERNAL HOLDOUT = UNTOUCHED

No import from:

services/engine/research/

No production XGBoost/ML inference.

Do not claim profitability or validated predictive performance.

============================================================
73. COMMIT / PUSH
============================================================

Only after all checks pass.

Commit directly on D122.

Suggested commit:

feat: add A9C news risk analysis v3

Push to origin/main.

Do not amend D120-D122.

After push inspect CI at most once.

If CI is still running:
report status and stop.

Do not repeatedly poll.

============================================================
74. FINAL REPORT
============================================================

Return:

- exact starting SHA;
- exact new SHA;
- changed files;
- A9C package/file layout;
- news settings result;
- immutable symbol mapping;
- exact event_id contract;
- Alpha Vantage request contract;
- provider degradation result;
- deterministic event-selection result;
- NEWS reaction/evaluator result;
- AUTO integration result;
- risk-v0.3 identity;
- TREND_FOLLOWING risk parity result;
- NEWS directional-risk result;
- analysis-v0.3 response contract;
- requested/selected semantics;
- manual NEWS unavailable semantics;
- AUTO news-degradation semantics;
- ReferenceQuote trust-boundary result;
- API v3 result;
- v2 regression result;
- focused test counts/results;
- full pytest count/result;
- ruff result;
- zero A9B/A8/legacy diff;
- zero pyproject/research/frontend/CI diff;
- protected research unchanged;
- Binance live = 0;
- Alpha Vantage live = 0;
- Gemini = 0;
- LIVE_ALPHA_VANTAGE_SMOKE = PENDING_ACCEPTANCE_GATE;
- A9C = REVIEW_PENDING;
- A9 = ACTIVE / NOT COMPLETE;
- A10 = LOCKED;
- pushed CI run/status after one check.

End exactly:

"A9C NEWS + Risk/Analysis v3 Integration is implemented and ready for
external review.
A9C is not yet accepted.
A9 is not yet complete.
The required controlled live Alpha Vantage smoke remains pending the
acceptance gate.
A10 has not started."
