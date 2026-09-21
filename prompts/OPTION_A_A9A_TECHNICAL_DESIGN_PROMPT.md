VSignal — OPTION A / A9A TECHNICAL DESIGN FREEZE
Multi-Strategy Engine + Deterministic Auto Router

DOCUMENTATION / ARCHITECTURE ONLY.

DO NOT implement A9B or A9C runtime code.

============================================================
0. HARD START GATE
============================================================

Expected starting HEAD exactly:

da784cd70e7bececb22c956a4d95a7c4bf9840e0

Expected CI run for this exact head:

35576878450

Before editing:

git status --short
git rev-parse HEAD

Require:

- clean working tree;
- exact HEAD above;
- CI run 35576878450 belongs to that SHA;
- engine = completed / success;
- web = completed / success;
- overall conclusion = success.

If any condition fails:

STOP.
Do not edit.
Do not commit.
Report status only.

============================================================
1. CURRENT ACCEPTED STATE
============================================================

A0-A8 = DONE / ACCEPTED

A9 — Multi-Strategy Engine + Deterministic Auto Router
= UNLOCKED / NEXT

A10-A14 = LOCKED / FUTURE

Protected research remains exactly:

R2C = LOCKED / DO NOT RUN
Phase 12B = LOCKED / DO NOT RUN
2025 MODEL PERFORMANCE = UNCONSUMED
2026 EXTERNAL HOLDOUT = UNTOUCHED

A9 must not read or consume protected research results.

============================================================
2. TOKEN / READ DISCIPLINE
============================================================

Use targeted reads only.

Required contract/status:

- CURRENT_PHASE.md
- docs/ROADMAP.md
- docs/A7_SUPERVISOR_ACCURACY_EXPANSION_SPEC.md
- docs/A8_EXPANDED_TIMEFRAME_TRADING_STYLE_DESIGN.md
- docs/A8B_EXPANDED_TIMEFRAME_FOUNDATION.md
- docs/A8C_TRADING_STYLE_RISK_ANALYSIS_V2.md

Accepted A8 runtime references:

- services/engine/app/trading_modes/domain.py
- services/engine/app/trading_modes/features.py
- services/engine/app/trading_modes/signal.py
- services/engine/app/trading_modes/risk.py
- services/engine/app/trading_modes/analysis.py
- services/engine/app/trading_modes/acquisition.py

Relevant accepted primitives:

- services/engine/app/features/models.py
- services/engine/app/signals/models.py
- services/engine/app/signals/strategy.py
- services/engine/app/risk/config.py
- services/engine/app/reference_quotes/
- services/engine/app/api/analysis_v2.py
- services/engine/app/api/analysis_v2_service.py
- services/engine/app/config.py
- services/engine/pyproject.toml

Do NOT read research result artifacts.

============================================================
3. CORE ARCHITECTURAL RULE:
   A8 V2 IS NOW FROZEN
============================================================

A8 is DONE / ACCEPTED.

Do not design A9 by mutating the semantic contract of:

GET /api/v2/analysis/{symbol}

or by changing the accepted meanings of:

features-v0.2
trend-baseline-v0.2
risk-v0.2
decision-support-analysis-v0.2

The accepted A8 implementation must remain reproducible.

Freeze A9 around a NEW sibling product package:

services/engine/app/multi_strategy/

Future A9 may reuse accepted A8 primitives by import where their
semantics remain exactly correct.

Do not copy or rewrite stable feature acquisition unnecessarily.

============================================================
4. STRATEGY FAMILY DOMAIN
============================================================

Freeze exactly:

StrategyFamily:

AUTO
TREND_FOLLOWING
MEAN_REVERSION
BREAKOUT
NEWS
SYSTEMATIC_QUANT

TradingStyle remains separately:

SCALPING
DAY_TRADE
SWING
POSITION

Primary Timeframe remains separately:

M1
M5
M15
M30
H1
H4
D1

Never merge these three dimensions.

Every strategy family is valid with every accepted Style × Timeframe
configuration.

No StrategyFamily/Style/Timeframe compatibility matrix.

============================================================
5. REQUESTED VS SELECTED STRATEGY
============================================================

A9 must remove ambiguity around AUTO.

Freeze both identities:

requested_strategy_family
selected_strategy_family

Rules:

Manual request:
requested = selected

Example:
requested = BREAKOUT
selected = BREAKOUT

AUTO request:
requested = AUTO
selected = one concrete strategy family

selected_strategy_family MUST NEVER equal AUTO.

The selected concrete family is the strategy identity later consumed by
A10/A11/A12 performance attribution.

AUTO itself is routing provenance, not the executed strategy family.

============================================================
6. VERSION IDENTITIES
============================================================

Freeze proposed A9 identities:

TREND_FOLLOWING_VERSION =
"trend-following-v0.1"

MEAN_REVERSION_VERSION =
"mean-reversion-v0.1"

BREAKOUT_VERSION =
"breakout-v0.1"

NEWS_VERSION =
"news-event-response-v0.1"

SYSTEMATIC_QUANT_VERSION =
"systematic-quant-rules-v0.1"

AUTO_ROUTER_VERSION =
"auto-router-v0.1"

RISK_VERSION_V3 =
"risk-v0.3"

ANALYSIS_VERSION_V3 =
"decision-support-analysis-v0.3"

Feature version remains:

features-v0.2

Do not create:
- an ML model version;
- probability model;
- calibrated confidence;
- profitability model.

============================================================
7. COMMON STRATEGY DECISION MODEL
============================================================

Freeze a new A9 strategy result model, conceptually:

StrategyDecision

Required identity:

strategy_family
strategy_version
feature_version
symbol
timeframe
analysis_open_time

Decision:

direction
strategy_score
max_abs_strategy_score
signal_strength
confidence

Audit:

contributions
quality_reasons

Rules:

confidence remains None.

Signal Strength is NOT probability.

Each strategy may use its own score scale.

Do not compare raw scores between strategies in AUTO routing.

AUTO routing uses explicit deterministic regime rules, not whichever
strategy has the numerically largest score.

============================================================
8. TREND_FOLLOWING
============================================================

TREND_FOLLOWING v0.1 is the family-form compatibility wrapper around the
accepted:

trend-baseline-v0.2

Do not redesign or retune its scoring.

A future A9 implementation should call/reuse the accepted
evaluate_signal_v2 behavior and map it into the A9 StrategyDecision
contract.

It must mechanically preserve:

direction
technical score semantics
signal strength
contributions
quality reasons

for identical input.

This provides a clean StrategyFamily identity without rewriting A8's
accepted evaluator.

============================================================
9. MEAN_REVERSION V0.1 POLICY
============================================================

Freeze this deterministic product-policy baseline.

Regime gate:

ADX14 < 20

Directional contributions:

bb_position20 <= 0.10
    -> BB_LOW_EXTREME = +2

bb_position20 >= 0.90
    -> BB_HIGH_EXTREME = -2

rsi14 <= 35
    -> RSI_OVERSOLD = +2

rsi14 >= 65
    -> RSI_OVERBOUGHT = -2

close_vs_ema20 < 0
    -> PRICE_BELOW_EMA20 = +1

close_vs_ema20 > 0
    -> PRICE_ABOVE_EMA20 = -1

Maximum absolute score:
5

BUY:
score >= +4

SELL:
score <= -4

Otherwise:
NO_TRADE

If ADX14 >= 20:
NO_TRADE with a stable reason indicating trend strength is too high for
the mean-reversion baseline.

These thresholds are initial deterministic VSignal product policy,
NOT claims of optimality.

A10 will measure them honestly later.

============================================================
10. BREAKOUT V0.1 POLICY
============================================================

Freeze this deterministic baseline.

Primary directional event:

breakout_high20:
+3

breakdown_low20:
-3

If both are true:
invalid strategy input / invariant failure.

Confirmation in the breakout direction:

volume_zscore20 >= 1.0:
+1

adx14 >= 20:
+1

Directional DI confirmation:

bull breakout and plus_di14 > minus_di14:
+1

bear breakdown and minus_di14 > plus_di14:
-1

Maximum absolute score:
6

BUY:
score >= +4

SELL:
score <= -4

Otherwise:
NO_TRADE

Without a breakout/breakdown primary event:
NO_TRADE.

No future candle confirmation.

============================================================
11. SYSTEMATIC_QUANT V0.1 POLICY
============================================================

SYSTEMATIC_QUANT is explicitly deterministic/rules-based.

It is NOT:
- R2B;
- XGBoost production inference;
- an ML signal;
- calibrated probability;
- validated quant alpha.

Freeze six equal-weight directional factors:

return_3 > 0        -> +1
return_3 < 0        -> -1

return_12 > 0       -> +1
return_12 < 0       -> -1

return_24h_equivalent > 0 -> +1
return_24h_equivalent < 0 -> -1

close_vs_ema50 > 0 -> +1
close_vs_ema50 < 0 -> -1

plus_di14 > minus_di14 -> +1
minus_di14 > plus_di14 -> -1

bb_position20 > 0.5 -> +1
bb_position20 < 0.5 -> -1

ties contribute zero.

Maximum absolute score:
6

BUY:
score >= +4

SELL:
score <= -4

Otherwise:
NO_TRADE.

This is a transparent multi-factor rule set only.

============================================================
12. NEWS V0.1 — PROVIDER BOUNDARY
============================================================

A7 requires authoritative structured news/event data.

Freeze the initial concrete provider candidate:

Alpha Vantage
NEWS_SENTIMENT

Official documentation establishes:

- cryptocurrency coverage;
- crypto ticker filtering such as CRYPTO:BTC;
- time_from/time_to filtering;
- latest/relevance sorting;
- API-key authentication.

A9 must not assume an unlimited free quota.

The standard free service is currently documented as limited to 25 API
requests/day, so provider unavailability/rate-limit must be a normal,
explicit product state.

Do NOT use Gemini/LLM to:
- invent events;
- decide whether an event exists;
- invent timestamps;
- invent source/relevance;
- determine authoritative event facts.

A9 NEWS v0.1 deliberately does NOT use provider sentiment as its
direction authority.

Provider supplies authoritative event existence/time/source/relevance.

Market reaction from VSignal's trusted features supplies direction.

============================================================
13. NEWS SYMBOL MAPPING
============================================================

Freeze initial product mapping:

BTCUSDT -> CRYPTO:BTC
ETHUSDT -> CRYPTO:ETH
BNBUSDT -> CRYPTO:BNB
SOLUSDT -> CRYPTO:SOL

This mapping is server-owned.

The browser/client never sends an Alpha Vantage ticker.

============================================================
14. NEWS EVENT MODEL
============================================================

Freeze a normalized internal event concept containing at minimum:

event_id
symbol
provider
source
title
url
published_at
fetched_at

event_id must be deterministic from stable provider-owned article
identity fields.

Do not persist events in A9.

Do not add a DB migration.

Do not copy/store full article bodies.

No LLM summarization in A9.

============================================================
15. NEWS FRESHNESS + DIRECTION POLICY
============================================================

Freeze:

NEWS_LOOKBACK_SECONDS = 21600
# 6 hours

A news item is eligible only when:

reference_time - 6h <= published_at <= reference_time

No future-dated article may become authoritative.

Successful provider response but no fresh relevant item:

NEWS is AVAILABLE but returns NO_TRADE with:

NO_FRESH_RELEVANT_NEWS

Provider/key/rate-limit/transport/parser unavailability:

NEWS strategy evaluation is explicitly UNAVAILABLE.

Do not silently convert provider unavailability into NO_TRADE.

Directional NEWS setup requires BOTH:

volume_zscore20 >= 1.0

and

abs(return_1) >= 0.5 * atr14_pct

If confirmed:

return_1 > 0 -> BUY
return_1 < 0 -> SELL

Otherwise:

NO_TRADE with:
NEWS_WITHOUT_MARKET_REACTION_CONFIRMATION

Provider sentiment is not used to decide BUY/SELL in v0.1.

============================================================
16. AUTO ROUTER V0.1
============================================================

AUTO is deterministic and server-owned.

No LLM/Gemini.

No performance/win-rate lookup.

No A10/A11 data.

Freeze deterministic priority:

1. NEWS
   only if fresh authoritative news exists AND the NEWS market-reaction
   rule is directionally confirmed.

2. BREAKOUT
   if breakout_high20 or breakdown_low20 is true
   AND volume_zscore20 >= 1.0.

3. TREND_FOLLOWING
   if adx14 >= 20
   AND there is a full EMA stack:
       ema20 > ema50 > ema100
   OR:
       ema20 < ema50 < ema100.

4. MEAN_REVERSION
   if adx14 < 20
   AND:
       bb_position20 <= 0.10 and rsi14 <= 35
   OR:
       bb_position20 >= 0.90 and rsi14 >= 65.

5. SYSTEMATIC_QUANT
   deterministic fallback.

Important:

AUTO does not compare strategy scores.

AUTO does not claim to choose "the most profitable strategy."

It routes by frozen observable regime rules only.

If NEWS data is unavailable:
skip NEWS eligibility and continue the technical routing chain.

Record that degradation in routing audit metadata.

============================================================
17. NEWS CALL DISCIPLINE
============================================================

Manual requests for:

TREND_FOLLOWING
MEAN_REVERSION
BREAKOUT
SYSTEMATIC_QUANT

must cause ZERO news-provider calls.

Manual NEWS:
news provider is required.

AUTO:
news provider may be consulted to determine NEWS eligibility.

If the news provider is unavailable/rate-limited/misconfigured:

AUTO continues deterministically through technical families.

AUTO itself remains available.

============================================================
18. RISK-V0.3
============================================================

A8 risk-v0.2 is accepted and strategy-version-specific.

Do NOT mutate it.

A9 therefore needs a separately-versioned:

risk-v0.3

risk-v0.3 preserves exactly the accepted risk geometry:

0.25 ATR structure buffer
1.25 ATR minimum stop
3.0 ATR maximum stop
TP1 = 2R
TP2 = 3R
TP3 = 4R

Reuse the immutable accepted config.

Reuse the accepted immutable A8 style-horizon mapping.

Do not retune risk.

RiskDecisionV3 must additionally preserve the concrete:

strategy_family
strategy_version

used to generate the directional decision.

TradingStyle remains explicit and independent from Timeframe.

Require future TREND_FOLLOWING parity against A8 risk-v0.2 for
equivalent inputs.

============================================================
19. ANALYSIS-V0.3
============================================================

Do NOT mutate:

GET /api/v2/analysis/{symbol}

Freeze future new endpoint:

GET /api/v3/analysis/{symbol}

Required query inputs:

timeframe
trading_style
strategy_family

No client-authored:
- feature values;
- signal scores;
- news ticker;
- news event;
- entry;
- stop;
- TP;
- strategy version;
- risk version;
- router decision.

Freeze:

contract_version =
decision-support-analysis-v0.3

feature_version =
features-v0.2

risk_version =
risk-v0.3

strategy_version =
the selected concrete strategy evaluator version

For AUTO additionally return:

router_version =
auto-router-v0.1

For manual strategy:

router_version = None

============================================================
20. ANALYSIS-V0.3 PRODUCT IDENTITY
============================================================

Freeze top-level authoritative identity:

trading_style
requested_strategy_family
selected_strategy_family

selected_strategy_family is always a concrete family, never AUTO,
when an evaluation is available.

Introduce a new:

strategy_analysis

surface rather than falsely calling every family
"technical_analysis."

It should carry:

availability/status
direction
strategy score/scale when applicable
signal_strength
contributions
quality reasons
routing metadata when AUTO was requested
normalized news evidence metadata when NEWS participated

Market overview continues to use the accepted A8:

features-v0.2
seven-timeframe market acquisition.

============================================================
21. NEWS / STRATEGY UNAVAILABILITY
============================================================

Freeze separate concepts:

NO_TRADE
!=
STRATEGY_UNAVAILABLE

A valid NEWS evaluation with no qualifying setup may be NO_TRADE.

A missing/unusable required authoritative news provider means NEWS is
UNAVAILABLE.

For a manual NEWS request that is unavailable:

- deterministic market overview still succeeds;
- strategy analysis explicitly says unavailable;
- no strategy decision is fabricated;
- no risk decision is fabricated.

For AUTO:

NEWS unavailable does not make AUTO unavailable.

The router records the news degradation and selects from the remaining
technical families.

============================================================
22. REFERENCE QUOTE
============================================================

Continue to reuse the accepted:

ReferenceQuoteService
BinanceReferenceQuoteProvider

No new entry-price provider.

No candle-close fallback.

No AI-derived entry.

Risk is evaluated only after an available concrete strategy decision
exists.

ReferenceQuote absence degrades only the risk scenario as already
established by A8.

============================================================
23. A9 CONFIGURATION BOUNDARY
============================================================

Do NOT modify the accepted legacy:

services/engine/app/config.py

for Alpha Vantage configuration.

Future A9 implementation should own package-local settings under:

app/multi_strategy/

for server-only values such as:

ALPHA_VANTAGE_API_KEY
ALPHA_VANTAGE_BASE_URL

Default base URL:

https://www.alphavantage.co/query

API key is optional at process startup.

Missing key means NEWS unavailable, not engine startup failure.

Tests must never depend on a real key.

============================================================
24. FUTURE PACKAGE
============================================================

Freeze the new package:

services/engine/app/multi_strategy/

Keep it reasonably flat.

Proposed logical ownership:

domain.py
models.py
strategies.py
router.py

A9C may add:

news.py
news_provider.py
settings.py
risk.py
analysis.py

Exact filenames may be adjusted during implementation review if a
smaller layout is clearer, but ownership boundaries must not change.

The package must be registered using the repository's existing explicit
setuptools package configuration.

============================================================
25. A9 IMPLEMENTATION SLICES
============================================================

Freeze A9 into two bounded implementation slices.

A9B — Multi-Strategy Core + AUTO Router

Owns:

- app/multi_strategy package foundation;
- StrategyFamily;
- StrategyDecision model;
- TREND_FOLLOWING wrapper/parity;
- MEAN_REVERSION;
- BREAKOUT;
- SYSTEMATIC_QUANT;
- deterministic AUTO router;
- optional synthetic News routing context interface;
- package registration;
- deterministic offline tests.

A9B does NOT own:

- concrete Alpha Vantage traffic;
- analysis-v0.3 HTTP route;
- risk-v0.3;
- live provider smoke;
- frontend.

A9C — NEWS + Risk/Analysis v3 Integration

Owns:

- normalized news event model;
- Alpha Vantage NEWS_SENTIMENT adapter;
- package-local news settings;
- NEWS strategy;
- AUTO integration with real provider context;
- risk-v0.3;
- decision-support-analysis-v0.3;
- GET /api/v3/analysis/{symbol};
- server-side provider composition;
- v2 regression proof;
- controlled real-provider smoke before final NEWS acceptance.

A9 is not DONE until A9B and A9C are separately implemented,
externally reviewed, and accepted.

============================================================
26. LIVE PROVIDER ACCEPTANCE
============================================================

A9A:
Alpha Vantage calls = 0.

A9B:
Alpha Vantage calls = 0.

A9C implementation tests:
Alpha Vantage calls = 0.

Before final A9C acceptance:

require ONE controlled live Alpha Vantage NEWS_SENTIMENT smoke using the
real concrete provider and a server-owned API key.

The smoke is integration evidence only.

It must not be interpreted as:
- strategy performance evidence;
- profitability evidence;
- provider SLA evidence.

If no usable API key exists:
do not fake the smoke and do not claim concrete-provider acceptance.

============================================================
27. EXPLICIT NON-SCOPE
============================================================

A9 does NOT own:

- historical win-rate evaluation;
- A10 backtest-v0.2;
- forward signal lifecycle/outcomes;
- A11 persistence;
- Performance analytics/UI;
- frontend strategy selector;
- scanner-v2;
- background scheduler;
- notification delivery;
- auth;
- caching/rate limiting;
- provider SLA/failover;
- Gemini strategy selection;
- ML inference;
- R2B model deployment.

These remain A10-A14 or outside the accepted product plan.

============================================================
28. PROTECTED RESEARCH
============================================================

Preserve exactly:

R2C = LOCKED / DO NOT RUN
Phase 12B = LOCKED / DO NOT RUN
2025 MODEL PERFORMANCE = UNCONSUMED
2026 EXTERNAL HOLDOUT = UNTOUCHED

SYSTEMATIC_QUANT must not import:

services/engine/research/

or any frozen model artifact.

No strategy may claim evidence from R2B.

============================================================
29. DOCS TO CREATE
============================================================

Create:

docs/A9_MULTI_STRATEGY_AUTO_ROUTER_DESIGN.md

Create:

reviews/OPTION_A_A9A_DESIGN_REVIEW_CHECKLIST.md

Save this prompt verbatim as:

prompts/OPTION_A_A9A_TECHNICAL_DESIGN_PROMPT.md

Append:

D117 — A9A Multi-Strategy + AUTO technical design freeze

to:

docs/DECISIONS.md

Update:

CURRENT_PHASE.md
docs/ROADMAP.md

Update README.md only as necessary to reflect:

A9 = ACTIVE
A9A = REVIEW_PENDING
A9B/A9C = LOCKED

Also fix the stale README statement:

"The current implementation task is:
prompts/PHASE_1_CLAUDE_PROMPT.md"

so it no longer falsely identifies Phase 1 as the current task.

Do not rewrite historical phase entries.

============================================================
30. STATUS AFTER A9A DESIGN COMMIT
============================================================

A0-A8 = DONE / ACCEPTED

A9 = ACTIVE

A9A = REVIEW_PENDING

A9B = LOCKED pending A9A acceptance

A9C = LOCKED pending A9B acceptance

A10-A14 = LOCKED / FUTURE

Do NOT mark A9A accepted.

============================================================
31. VALIDATION
============================================================

A9A is docs/design only.

Run only:

git diff --check
git diff --name-only
git status --short

Prove zero diff under:

services/engine/app/
services/engine/tests/
services/engine/research/
services/engine/alembic/
services/engine/pyproject.toml
apps/web/
.github/

No tests.

No builds.

No Binance call.

No Alpha Vantage call.

No Gemini call.

============================================================
32. COMMIT / PUSH
============================================================

Suggested commit:

docs: freeze A9 multi-strategy design

Push to origin/main.

Do not implement A9B/A9C.

Do not repeatedly poll CI.

============================================================
33. FINAL REPORT
============================================================

Return:

- starting SHA;
- new SHA;
- changed files;
- D117 summary;
- frozen StrategyFamily enum;
- requested vs selected strategy semantics;
- five concrete strategy policies;
- deterministic AUTO priority;
- NEWS authoritative-provider design;
- Alpha Vantage quota/degradation boundary;
- version identities;
- risk-v0.3 design;
- analysis-v0.3/API-v3 design;
- A9B/A9C split;
- proof A8 runtime untouched;
- protected research unchanged;
- Binance = 0;
- Alpha Vantage = 0;
- Gemini = 0;
- A9A = REVIEW_PENDING;
- A9B/A9C = LOCKED.

End exactly:

"A9A Multi-Strategy + Deterministic AUTO technical design freeze is
ready for external review.
No A9B/A9C runtime implementation has started."
