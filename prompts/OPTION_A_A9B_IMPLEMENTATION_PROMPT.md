VSignal — OPTION A / A9B IMPLEMENTATION
Multi-Strategy Core + Deterministic AUTO Router

Implement ONLY A9B.

DO NOT implement A9C.
DO NOT implement Alpha Vantage.
DO NOT create API v3.

============================================================
0. HARD START GATE
============================================================

Expected starting HEAD exactly:

242199dea9b7a97088cb1cabc6a7f9741ee66f61

Expected CI run:

35581326381

Before editing:

git status --short
git rev-parse HEAD

Require:

- clean working tree;
- exact HEAD above;
- CI run 35581326381 belongs to that exact SHA;
- engine = completed / success;
- web = completed / success;
- overall conclusion = success.

If CI is still running, failed, cancelled, or belongs to another SHA:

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
Accepted A9A head: 1209040138471a167827059402bf871a7ef98628
A9B = UNLOCKED / NEXT
A9C = LOCKED
A10-A14 = LOCKED / FUTURE

Protected research remains:
R2C = LOCKED / DO NOT RUN
Phase 12B = LOCKED / DO NOT RUN
2025 MODEL PERFORMANCE = UNCONSUMED
2026 EXTERNAL HOLDOUT = UNTOUCHED

============================================================
2. TOKEN / READ DISCIPLINE
============================================================

Do not reread the repository.

Read only the minimum required references:

Accepted A9 contract:
- docs/A9_MULTI_STRATEGY_AUTO_ROUTER_DESIGN.md
- CURRENT_PHASE.md
- docs/ROADMAP.md

Packaging:
- services/engine/pyproject.toml

Accepted A8 primitives:
- services/engine/app/features/models.py
- services/engine/app/signals/models.py
- services/engine/app/signals/errors.py
- services/engine/app/signals/strategy.py
- services/engine/app/trading_modes/domain.py
- services/engine/app/trading_modes/features.py
- services/engine/app/trading_modes/signal.py
- services/engine/app/market_data/symbols.py

Useful test patterns only:
- services/engine/tests/trading_modes/helpers_a8c.py
- services/engine/tests/trading_modes/test_signal_v2.py
- services/engine/tests/trading_modes/test_signal_parity_v1.py
- services/engine/tests/trading_modes/test_packaging.py

Do NOT open protected research result artifacts.

============================================================
3. A9B SCOPE
============================================================

A9B owns exactly:
1. new app/multi_strategy/ package foundation;
2. StrategyFamily domain;
3. immutable strategy-version registry;
4. StrategyDecision;
5. common feature-input discipline;
6. TREND_FOLLOWING compatibility wrapper;
7. MEAN_REVERSION v0.1;
8. BREAKOUT v0.1;
9. SYSTEMATIC_QUANT v0.1;
10. deterministic AUTO family router;
11. routing audit models;
12. provider-neutral immutable NewsRoutingContext;
13. mechanical immutability of A9B policy;
14. package registration;
15. deterministic offline tests;
16. focused docs/review/status evidence.

A9B does NOT own: Alpha Vantage; network news traffic; Alpha Vantage
response parsing; normalized authoritative news articles; event_id
generation; post-publication news reaction calculation; NEWS strategy
evaluation; risk-v0.3; RiskDecisionV3; decision-support-analysis-v0.3;
GET /api/v3/analysis/{symbol}; app/main.py changes; ReferenceQuote
wiring; Gemini; History; Scanner expansion; backtest-v0.2;
database/migrations; frontend; A10/A11/A12 analytics/outcomes.

A9C remains LOCKED.

============================================================
4. FROZEN A8 / LEGACY PATHS
============================================================

Do NOT modify:
services/engine/app/trading_modes/
services/engine/app/market_data/
services/engine/app/features/
services/engine/app/signals/
services/engine/app/risk/
services/engine/app/backtest/
services/engine/app/persistence/
services/engine/app/reference_quotes/
services/engine/app/api/
services/engine/app/main.py
services/engine/app/config.py
services/engine/app/__init__.py

Do NOT modify:
services/engine/research/
services/engine/alembic/
apps/web/
.github/

A8 remains fully reproducible and unchanged.

============================================================
5. PACKAGE LAYOUT
============================================================

Create a small flat package:
services/engine/app/multi_strategy/
    __init__.py
    domain.py
    models.py
    errors.py
    strategies.py
    router.py

Keep it flat. No nested strategy packages.

Do not introduce: plugin architecture; strategy factories;
dependency-injection framework; abstract base-class hierarchy; registry
framework beyond the small immutable version mapping required by the
accepted design.

============================================================
6. STRATEGY FAMILY DOMAIN
============================================================

In domain.py, define exactly StrategyFamily: AUTO, TREND_FOLLOWING,
MEAN_REVERSION, BREAKOUT, NEWS, SYSTEMATIC_QUANT. Use StrEnum.

Add validate_strategy_family(...): accept StrategyFamily directly;
string input may normalize trim+case; return canonical StrategyFamily;
unsupported value raises a small package-owned input error.

Do not create any compatibility matrix with TradingStyle/Timeframe. A9B
itself is style-independent.

============================================================
7. VERSION IDENTITIES
============================================================

Freeze exactly:
TREND_FOLLOWING_VERSION = "trend-following-v0.1"
MEAN_REVERSION_VERSION = "mean-reversion-v0.1"
BREAKOUT_VERSION = "breakout-v0.1"
NEWS_VERSION = "news-event-response-v0.1"
SYSTEMATIC_QUANT_VERSION = "systematic-quant-rules-v0.1"
AUTO_ROUTER_VERSION = "auto-router-v0.1"

Create a read-only mapping StrategyFamily -> concrete strategy_version
for TREND_FOLLOWING, MEAN_REVERSION, BREAKOUT, NEWS, SYSTEMATIC_QUANT
using collections.abc.Mapping / types.MappingProxyType. Do not include
AUTO in the concrete evaluator-version mapping. No mutable backing
mapping may be publicly reachable.

============================================================
8. ERRORS
============================================================

Keep package errors minimal. At minimum: MultiStrategyError,
MultiStrategyInputError, UnsupportedStrategyFamilyError. No HTTP status
logic in A9B. A9C will own the future HTTP error mapping. Do not expose
raw internals or implement provider errors here.

============================================================
9. STRATEGYDECISION
============================================================

In models.py, create immutable StrategyDecision with fields:
strategy_family: StrategyFamily
strategy_version: str
feature_version: str
symbol: str
timeframe: str
analysis_open_time: datetime
direction: Direction
strategy_score: int | None
max_abs_strategy_score: int | None
signal_strength: int | None
confidence: None
contributions: tuple[Contribution, ...]
quality_reasons: tuple[str, ...]

Reuse app.signals.models.Direction and app.signals.models.Contribution.
Do not create duplicate Direction/Contribution enums/models. Model must
be frozen.

============================================================
10. STRATEGYDECISION INVARIANTS
============================================================

Mechanically enforce:
- strategy_family can never be AUTO;
- strategy_version must equal the frozen version registered for that
  concrete strategy family;
- feature_version must equal features-v0.2;
- confidence must always be None;
- signal_strength is either None or within 0..100.

For NEWS: strategy_score=None, max_abs_strategy_score=None,
signal_strength=None.

For scored technical families, max_abs_strategy_score must match:
TREND_FOLLOWING = 8, MEAN_REVERSION = 5, BREAKOUT = 6,
SYSTEMATIC_QUANT = 6.

When strategy_score is present: abs(strategy_score) <=
max_abs_strategy_score and signal_strength =
abs(strategy_score) * 100 // max_abs_strategy_score.

When strategy_score is None: signal_strength must be None.

A non-ready technical decision still keeps its family's known
max_abs_strategy_score while strategy_score=None, signal_strength=None.

============================================================
11. COMMON FEATURE INPUT CONTRACT
============================================================

All A9B technical strategy evaluators use accepted FeatureRow and
require: feature_version == features-v0.2; canonical accepted symbol;
canonical A8-v2 timeframe; no client-authored feature values.

Reuse: app.market_data.symbols.validate_symbol,
app.trading_modes.domain.validate_timeframe_v2,
app.trading_modes.features.FEATURE_VERSION_V2.

For non-ready FeatureRow: direction=NO_TRADE, strategy_score=None,
signal_strength=None, quality_reasons includes FEATURES_NOT_READY. Do
not require warm-up numeric fields to be present when is_ready==False.

For a ready FeatureRow: every numeric field actually used by that
evaluator must be non-None and finite. Reject NaN/Infinity. Do not
silently coerce invalid values.

============================================================
12. IMMUTABLE STRATEGY CONFIG
============================================================

Create small frozen Pydantic config models or equivalent immutable
objects. No strategy threshold is environment-configurable.

MEAN_REVERSION exact policy:
adx gate: adx14 < 20
bb_position20 <= 0.10: BB_LOW_EXTREME = +2
bb_position20 >= 0.90: BB_HIGH_EXTREME = -2
rsi14 <= 35: RSI_OVERSOLD = +2
rsi14 >= 65: RSI_OVERBOUGHT = -2
close_vs_ema20 < 0: PRICE_BELOW_EMA20 = +1
close_vs_ema20 > 0: PRICE_ABOVE_EMA20 = -1
max abs score = 5
BUY >= +4 / SELL <= -4

BREAKOUT exact policy:
primary: breakout_high20 = +3 / breakdown_low20 = -3
bull confirmation: volume_zscore20 >= 1.0 = +1; adx14 >= 20 = +1;
  plus_di14 > minus_di14 = +1
bear confirmation: volume_zscore20 >= 1.0 = -1; adx14 >= 20 = -1;
  minus_di14 > plus_di14 = -1
max abs score = 6
BUY >= +4 / SELL <= -4

SYSTEMATIC_QUANT exact policy:
return_3 > 0 = +1 / < 0 = -1
return_12 > 0 = +1 / < 0 = -1
return_24h_equivalent > 0 = +1 / < 0 = -1
close_vs_ema50 > 0 = +1 / < 0 = -1
plus_di14 > minus_di14 = +1 / minus_di14 > plus_di14 = -1
bb_position20 > 0.5 = +1 / < 0.5 = -1
ties contribute zero
max abs score = 6
BUY >= +4 / SELL <= -4

============================================================
13. TREND_FOLLOWING WRAPPER
============================================================

Implement evaluate_trend_following(row: FeatureRow) -> StrategyDecision.
This is a compatibility wrapper. It MUST call/reuse accepted
app.trading_modes.signal.evaluate_signal_v2. Do NOT copy or port its
scoring again.

Map the accepted result exactly:
strategy_family = TREND_FOLLOWING
strategy_version = trend-following-v0.1
feature_version = features-v0.2
direction = accepted SignalDecision.direction
strategy_score = accepted SignalDecision.technical_score
max_abs_strategy_score = 8
signal_strength = accepted SignalDecision.signal_strength
confidence = None
contributions = accepted SignalDecision.contributions
quality_reasons = accepted SignalDecision.quality_reasons

Preserve symbol/timeframe/open-time exactly. Future A9B parity tests
must prove the wrapper does not alter the accepted A8 signal result.

============================================================
14. MEAN_REVERSION EVALUATOR
============================================================

Implement evaluate_mean_reversion(row: FeatureRow) -> StrategyDecision.

For non-ready row: use the common non-ready contract.

For ready row: first enforce finite required fields: adx14,
bb_position20, rsi14, close_vs_ema20.

If adx14 >= 20, return direction=NO_TRADE, strategy_score=0,
max_abs_strategy_score=5, signal_strength=0, contributions=(),
quality_reasons=("TREND_TOO_STRONG_FOR_MEAN_REVERSION",). Do NOT
calculate directional mean-reversion contributions after the regime
gate fails.

Otherwise calculate contributions in exact deterministic order:
1. Bollinger extreme, 2. RSI extreme, 3. EMA20 relation.

Compute strategy_score = sum(contribution scores).
signal_strength = abs(strategy_score) * 100 // 5.

Direction: score >= +4 -> BUY; score <= -4 -> SELL; otherwise NO_TRADE.
For threshold-miss NO_TRADE use SCORE_BELOW_BUY_SELL_THRESHOLD (reuse
the accepted stable code from app.signals.models).

Expected fully-confirmed: bull = +5, bear = -5.

============================================================
15. BREAKOUT EVALUATOR
============================================================

Implement evaluate_breakout(row: FeatureRow) -> StrategyDecision.

Non-ready: common non-ready contract. Ready required finite fields:
volume_zscore20, adx14, plus_di14, minus_di14. Require breakout flags
are bool.

If BOTH breakout_high20 and breakdown_low20: raise
MultiStrategyInputError.

If NEITHER: direction=NO_TRADE, strategy_score=0,
max_abs_strategy_score=6, signal_strength=0, contributions=(),
quality_reasons=("NO_BREAKOUT_EVENT",).

For bull breakout, contribution order: 1. BREAKOUT_HIGH20 = +3,
2. VOLUME_BREAKOUT_CONFIRM = +1 when volume_zscore20 >= 1.0,
3. ADX_BREAKOUT_CONFIRM = +1 when adx14 >= 20,
4. DI_BREAKOUT_CONFIRM = +1 when plus_di14 > minus_di14.

For bear breakdown: 1. BREAKDOWN_LOW20 = -3,
2. VOLUME_BREAKDOWN_CONFIRM = -1 when volume_zscore20 >= 1.0,
3. ADX_BREAKDOWN_CONFIRM = -1 when adx14 >= 20,
4. DI_BREAKDOWN_CONFIRM = -1 when minus_di14 > plus_di14.

Compute strength: abs(score) * 100 // 6.
Direction: score >= +4 -> BUY; score <= -4 -> SELL; otherwise NO_TRADE.
Threshold miss: SCORE_BELOW_BUY_SELL_THRESHOLD.

Mandatory exact acceptance evidence: fully confirmed bull = +6, fully
confirmed bear = -6.

============================================================
16. SYSTEMATIC_QUANT EVALUATOR
============================================================

Implement evaluate_systematic_quant(row: FeatureRow) -> StrategyDecision.

Non-ready: common non-ready contract. Required finite fields: return_3,
return_12, return_24h_equivalent, close_vs_ema50, plus_di14,
minus_di14, bb_position20.

Evaluate factors in exact order: 1. return_3, 2. return_12,
3. return_24h_equivalent, 4. close_vs_ema50, 5. plus_di14 vs
minus_di14, 6. bb_position20 vs 0.5. Each factor contributes +1, -1, or
0. Use stable rule IDs that clearly preserve factor identity +
direction. Zero-valued/tied factor: no Contribution row.

Compute: score = sum(contributions). strength = abs(score) * 100 // 6.
Direction: score >= +4 -> BUY; score <= -4 -> SELL; otherwise NO_TRADE.
Threshold miss: SCORE_BELOW_BUY_SELL_THRESHOLD.

Expected fully aligned: bull = +6, bear = -6.

This implementation must contain NO ML, NO model loading, NO
scikit-learn inference, NO XGBoost inference, NO research import.

============================================================
17. TECHNICAL STRATEGY DISPATCH
============================================================

Add evaluate_technical_strategy(row: FeatureRow, strategy_family:
StrategyFamily) -> StrategyDecision. It may dispatch ONLY
TREND_FOLLOWING, MEAN_REVERSION, BREAKOUT, SYSTEMATIC_QUANT. Use a
simple match/if structure. Do not create a mutable evaluator registry.

For AUTO/NEWS, raise a clear MultiStrategyInputError because AUTO is a
router request, not a concrete evaluator, and NEWS evaluation belongs
to A9C. Do NOT implement evaluate_news().

============================================================
18. PROVIDER-NEUTRAL NEWS ROUTING CONTEXT
============================================================

A9B must NOT know Alpha Vantage.

Create immutable NewsRoutingStatus with exactly: AVAILABLE,
UNAVAILABLE.

Create immutable NewsRoutingContext, minimum fields: status:
NewsRoutingStatus, eligible_for_auto: bool, degradation_reason: str |
None.

Invariants: if status == UNAVAILABLE, eligible_for_auto must be False
and degradation_reason must be non-empty. If status == AVAILABLE,
degradation_reason must be None. AVAILABLE + eligible_for_auto=False is
valid (a news source was available but NEWS is not eligible for AUTO).

The future A9C layer will compute this context from authoritative
provider data and the accepted post-publication reaction policy. A9B
must not carry Alpha Vantage payloads, article bodies, parse
publication timestamps, generate event_id, or calculate
news_reaction_return.

============================================================
19. ROUTING AUDIT MODELS
============================================================

Create immutable AutoSelectionReason with stable values equivalent to:
NEWS_ELIGIBLE, BREAKOUT_REGIME, TREND_FOLLOWING_REGIME,
MEAN_REVERSION_REGIME, SYSTEMATIC_QUANT_FALLBACK.

Create immutable RoutingAudit with exactly the accepted minimum
identity: router_version, selection_reason, news_status,
news_degradation_reason. router_version must equal auto-router-v0.1.

Create immutable AutoRoutingDecision with: requested_strategy_family,
selected_strategy_family, audit.

Invariants: requested_strategy_family == AUTO; selected_strategy_family
is concrete; selected_strategy_family != AUTO. Manual requests do not
construct AutoRoutingDecision.

============================================================
20. IMMUTABLE AUTO PRIORITY
============================================================

Freeze as an immutable tuple:
AUTO_PRIORITY = (NEWS, BREAKOUT, TREND_FOLLOWING, MEAN_REVERSION,
SYSTEMATIC_QUANT)

No mutable list. Do not make priority environment-configurable.

============================================================
21. AUTO ROUTER
============================================================

Implement a pure deterministic route_auto(row: FeatureRow,
news_context: NewsRoutingContext) -> AutoRoutingDecision.

A9B AUTO is FAMILY SELECTION ONLY. It does NOT evaluate NEWS. It does
NOT return StrategyDecision. It does NOT call any provider.

Router requires: features-v0.2, canonical symbol, canonical v2
timeframe, row.is_ready == True. If row is not ready: raise
MultiStrategyInputError. The future analysis layer must resolve
insufficient-feature history before AUTO routing.

For ready rows, require finite router fields: volume_zscore20, adx14,
ema20, ema50, ema100, bb_position20, rsi14. Require breakout flags
bool.

============================================================
22. AUTO PRIORITY LOGIC
============================================================

Select once in this exact order:

1. NEWS: If news_context.status == AVAILABLE AND
   news_context.eligible_for_auto == True, select NEWS.

2. BREAKOUT: If (breakout_high20 OR breakdown_low20) AND
   volume_zscore20 >= 1.0, select BREAKOUT.

3. TREND_FOLLOWING: If adx14 >= 20 AND either ema20 > ema50 > ema100 OR
   ema20 < ema50 < ema100, select TREND_FOLLOWING.

4. MEAN_REVERSION: If adx14 < 20 AND either (bb_position20 <= 0.10 AND
   rsi14 <= 35) OR (bb_position20 >= 0.90 AND rsi14 >= 65), select
   MEAN_REVERSION.

5. SYSTEMATIC_QUANT: Otherwise select SYSTEMATIC_QUANT.

No score comparison. No historical win rate. No profitability input.
No Gemini. No ML. No A10/A11 data.

============================================================
23. AUTO NEWS DEGRADATION
============================================================

If news_context.status == UNAVAILABLE, NEWS is not eligible. Continue
technical routing. RoutingAudit must preserve news_status =
UNAVAILABLE, news_degradation_reason = news_context.degradation_reason.
AUTO itself remains available.

If news_context.status == AVAILABLE, then news_degradation_reason =
None whether eligible_for_auto is True or False.

============================================================
24. SELECT-ONCE / NO POST-SELECTION FALLBACK
============================================================

Very important acceptance test.

AUTO performs family selection once. A selected concrete evaluator
returning NO_TRADE must NEVER cause the router to select a
lower-priority family. A9B must prove this with a deterministic test.

Construct a ready row such that:
- AUTO routing selects TREND_FOLLOWING because ADX/full EMA stack
  satisfy the routing rule;
- accepted trend-following evaluation returns NO_TRADE (for example via
  an RSI-extreme penalty reducing a threshold-edge trend result);

Then prove: selected_strategy_family remains TREND_FOLLOWING. Do NOT
rerun route_auto after seeing NO_TRADE. Do NOT fall through to
SYSTEMATIC_QUANT.

============================================================
25. MANUAL REQUEST CALL DISCIPLINE
============================================================

A9B has no news provider. Manual calls to evaluate_trend_following,
evaluate_mean_reversion, evaluate_breakout, evaluate_systematic_quant
must not require NewsRoutingContext. Manual technical evaluation has
zero news/provider side effects by construction. Manual NEWS evaluation
is not implemented in A9B.

============================================================
26. POLICY IMMUTABILITY TESTS
============================================================

Mechanically prove: strategy config models reject mutation; concrete
strategy-version registry rejects item assignment; AUTO_PRIORITY is a
tuple; caller cannot mutate AUTO_PRIORITY in place; NewsRoutingContext
is frozen; StrategyDecision is frozen; RoutingAudit is frozen;
AutoRoutingDecision is frozen. Do not expose a mutable backing dict for
any accepted policy mapping.

============================================================
27. REQUIRED A9B TEST PACKAGE
============================================================

Create services/engine/tests/multi_strategy/. Keep new helpers/tests
entirely there. Suggested compact layout: __init__.py, conftest.py,
test_domain.py, test_models.py, test_strategies.py, test_trend_parity.py,
test_router.py, test_policy_immutability.py, test_packaging.py. Exact
grouping may differ slightly if clearer. Do not modify accepted A8
tests.

============================================================
28. MANDATORY STRATEGY TESTS
============================================================

At minimum prove:

Domain: exact StrategyFamily members; case/whitespace normalization;
invalid family rejection; concrete version mapping exact values;
mapping is immutable.

StrategyDecision: frozen; AUTO forbidden; wrong strategy_version
rejected; wrong feature_version rejected; signal_strength invariant;
NEWS scoreless invariant; technical family max score invariant.

Common input: wrong feature_version rejected; non-canonical symbol
rejected; non-canonical timeframe rejected; non-ready semantics;
NaN/Infinity rejected for required fields.

TREND_FOLLOWING: exact wrapper parity with evaluate_signal_v2; test
ready BUY; ready SELL; ready NO_TRADE; non-ready; across all seven v2
timeframes; only strategy_version/family/score-field naming changes.

MEAN_REVERSION: fully-confirmed bull = +5 / BUY / strength 100;
fully-confirmed bear = -5 / SELL / strength 100; ADX >= 20 gate returns
zero-score NO_TRADE with stable reason; partial score produces NO_TRADE
with deterministic strength; contribution order stable.

BREAKOUT: fully-confirmed bull = +6; fully-confirmed bear = -6; exact
symmetric contribution signs; no event -> zero-score NO_TRADE; both
event flags true -> input error; primary-only +/-3 -> NO_TRADE; >=
threshold direction behavior.

SYSTEMATIC_QUANT: full bull = +6; full bear = -6; mixed factors;
zero/tie factors contribute nothing; threshold behavior; signal-strength
formula.

All technical strategies: supported across M1/M5/M15/M30/H1/H4/D1; no
TradingStyle input exists.

============================================================
29. MANDATORY ROUTER TESTS
============================================================

Prove exact priority: NEWS over everything when eligible; BREAKOUT over
trend when NEWS not eligible; TREND_FOLLOWING over mean/fallback;
MEAN_REVERSION over fallback; SYSTEMATIC_QUANT final fallback.

Prove: NEWS unavailable skips NEWS and records degradation; NEWS
available but ineligible is not degradation; router never compares
strategy scores; selected family never AUTO; selection_reason exact;
router version exact; non-ready row rejected; invalid/NaN routing
values rejected; select-once/no-fallback after selected strategy
returns NO_TRADE.

============================================================
30. PACKAGE REGISTRATION
============================================================

Modify only the necessary list in services/engine/pyproject.toml. Add
exactly app.multi_strategy. Do not reorganize packaging. Do not change
dependencies. Do not change project version. Do not add Alpha Vantage
dependency. No nested package registration required because A9B is
flat.

============================================================
31. PACKAGING REGRESSION
============================================================

Mirror the accepted A8B packaging proof. Add tests proving:
1. pyproject.toml explicitly contains app.multi_strategy;
2. installed engine can import app.multi_strategy from a subprocess
   whose working directory is OUTSIDE the source tree, with PYTHONPATH
   removed.

Before local tests after editing pyproject, refresh the editable
install: cd services/engine; python -m pip install -e . --no-deps
--no-build-isolation. No package publishing. No network dependency
resolution.

============================================================
32. NO NEWS IMPLEMENTATION
============================================================

A9B MUST NOT add: news.py, news_provider.py, settings.py, Alpha Vantage
base URL, ALPHA_VANTAGE_API_KEY, NEWS_SENTIMENT HTTP calls, event_id
SHA-256 implementation, article parsing, published_at parsing,
news_reaction_return, NEWS strategy evaluator. Those belong to A9C.

The only NEWS artifact allowed in A9B is the small provider-neutral
NewsRoutingContext plus StrategyFamily.NEWS / NEWS_VERSION identities
required by the accepted common domain.

============================================================
33. DOCUMENTATION
============================================================

Create docs/A9B_MULTI_STRATEGY_CORE_AUTO_ROUTER.md documenting: package
architecture; StrategyFamily domain; immutable strategy
versions/config; StrategyDecision contract; common input discipline;
TREND_FOLLOWING wrapper/parity; MEAN_REVERSION; corrected symmetric
BREAKOUT; SYSTEMATIC_QUANT; NewsRoutingContext boundary; deterministic
AUTO priority; select-once/no-fallback semantics; policy immutability;
package registration; test evidence; explicit A9C non-scope; zero
protected-research impact.

Create reviews/OPTION_A_A9B_REVIEW_CHECKLIST.md — leave genuine
external-review boxes unchecked.

Save this prompt verbatim: prompts/OPTION_A_A9B_IMPLEMENTATION_PROMPT.md.

Append "D120 — A9B Multi-Strategy Core + AUTO Router implementation" to
docs/DECISIONS.md.

Update living status: A0-A8 = DONE / ACCEPTED, A9 = ACTIVE, A9A = DONE
/ ACCEPTED, A9B = REVIEW_PENDING, A9C = LOCKED, A10-A14 = LOCKED /
FUTURE.

README.md only if needed to remove a direct contradiction.

Do NOT mark A9B accepted. Do NOT unlock A9C.

============================================================
34. RESEARCH ISOLATION
============================================================

Preserve exactly: R2C = LOCKED / DO NOT RUN; Phase 12B = LOCKED / DO
NOT RUN; 2025 MODEL PERFORMANCE = UNCONSUMED; 2026 EXTERNAL HOLDOUT =
UNTOUCHED. Do not import services/engine/research/ from
app/multi_strategy. No model artifact. No R2B/XGBoost production
usage.

============================================================
35. VALIDATION ORDER
============================================================

From services/engine:
1. Refresh editable package registration: python -m pip install -e .
   --no-deps --no-build-isolation
2. Focused lint: ruff check app/multi_strategy tests/multi_strategy
3. Focused A9B suite: pytest -q tests/multi_strategy (fix focused
   failures before continuing)
4. Accepted A8/strategy regression: pytest -q tests/signals
   tests/trading_modes tests/api/test_analysis_v2.py (do NOT modify
   those accepted tests to make A9B pass)
5. Full engine regression ONCE: pytest -q (do not repeatedly run)

Then repo root: git diff --check; git diff --name-only; git status
--short.

============================================================
36. MECHANICAL FROZEN-PATH PROOF
============================================================

Against starting SHA 242199dea9b7a97088cb1cabc6a7f9741ee66f61, prove
zero diff under: services/engine/app/trading_modes/,
services/engine/app/market_data/, services/engine/app/features/,
services/engine/app/signals/, services/engine/app/risk/,
services/engine/app/backtest/, services/engine/app/persistence/,
services/engine/app/reference_quotes/, services/engine/app/api/,
services/engine/app/main.py, services/engine/app/config.py,
services/engine/app/__init__.py, services/engine/alembic/,
services/engine/research/, apps/web/, .github/.

The only accepted existing executable/config change is
services/engine/pyproject.toml, only for adding app.multi_strategy.

Expected new executable/test scope: services/engine/app/multi_strategy/,
services/engine/tests/multi_strategy/.

============================================================
37. NETWORK
============================================================

Binance live calls = 0. Alpha Vantage calls = 0. Gemini calls = 0. No
live smoke in A9B. All tests are deterministic/offline.

============================================================
38. COMMIT / PUSH
============================================================

Only after all checks pass: commit directly on D119 head. Suggested
commit: "feat: add A9B multi-strategy core". Push to origin/main. Do
not amend D117-D119. After push inspect CI at most once. If CI remains
running: report run ID/status and stop. Do not repeatedly poll.

============================================================
39. FINAL REPORT
============================================================

Return: exact starting SHA; exact new SHA; changed files; package
layout; StrategyFamily enum; immutable version-registry result;
StrategyDecision contract; TREND_FOLLOWING parity result; MEAN_REVERSION
bull/bear/gate results; BREAKOUT +6/-6 result; SYSTEMATIC_QUANT +6/-6
result; NewsRoutingContext contract; exact AUTO priority;
select-once/no-fallback test result; policy-immutability result;
package/import regression result; focused A9B test count/result;
accepted A8/strategy regression result; full engine pytest result;
ruff result; zero frozen-A8/legacy diff; zero research/frontend/CI
diff; protected research state unchanged; Binance = 0; Alpha Vantage =
0; Gemini = 0; A9B = REVIEW_PENDING; A9C = LOCKED; A9 = ACTIVE / not
complete; pushed CI run/status after one check.

End exactly:

"A9B Multi-Strategy Core + Deterministic AUTO Router is implemented and
ready for external review.
A9B is not yet accepted.
A9C has not started."
