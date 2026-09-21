VSignal — OPTION A / A8C IMPLEMENTATION
Trading-Style Risk + Analysis v2

Implement ONLY A8C.

Do NOT start A9.

============================================================
0. HARD START GATE
============================================================

Expected starting HEAD exactly:

5b08b0c6195e7d1411354dfd7b7125f8edea6fa6

Expected CI run for this exact HEAD:

35567854885

Before editing:

git status --short
git rev-parse HEAD

Require:

- clean working tree;
- exact HEAD above;
- CI run 35567854885 belongs to that SHA;
- web = completed / success;
- engine = completed / success;
- overall conclusion = success.

If CI is still running, failed, cancelled, or belongs to another SHA:

STOP.
Do not edit.
Do not commit.
Report status only.

============================================================
1. TOKEN / CONTEXT DISCIPLINE
============================================================

Do not reread the repository.

Read only:

Accepted A8 contract/evidence:

- docs/A8_EXPANDED_TIMEFRAME_TRADING_STYLE_DESIGN.md
- docs/A8B_EXPANDED_TIMEFRAME_FOUNDATION.md
- CURRENT_PHASE.md
- docs/ROADMAP.md

Accepted A8B runtime:

- services/engine/app/trading_modes/__init__.py
- services/engine/app/trading_modes/domain.py
- services/engine/app/trading_modes/acquisition.py
- services/engine/app/trading_modes/features.py

Frozen v0.1 compatibility references:

- services/engine/app/signals/engine.py
- services/engine/app/signals/models.py
- services/engine/app/signals/strategy.py
- services/engine/app/signals/errors.py

- services/engine/app/risk/config.py
- services/engine/app/risk/engine.py
- services/engine/app/risk/models.py
- services/engine/app/risk/errors.py

Accepted analysis/reference-quote/API patterns:

- services/engine/app/analysis/models.py
- services/engine/app/analysis/service.py
- services/engine/app/analysis/errors.py

- services/engine/app/reference_quotes/service.py
- services/engine/app/reference_quotes/binance.py
- services/engine/app/reference_quotes/__init__.py

- services/engine/app/api/analysis.py
- services/engine/app/api/analysis_service.py
- services/engine/app/main.py

Tests only as implementation patterns:

- services/engine/tests/risk/conftest.py
- services/engine/tests/api/test_analysis.py
- services/engine/tests/api/conftest.py
- existing services/engine/tests/trading_modes/

Do NOT open protected research result artifacts.

============================================================
2. A8C SCOPE
============================================================

A8C owns exactly:

1. trend-baseline-v0.2 compatibility evaluator;
2. risk-v0.2;
3. explicit independent TradingStyle horizon behavior;
4. RiskDecision v2;
5. decision-support-analysis-v0.2;
6. accepted ReferenceQuoteService reuse;
7. GET /api/v2/analysis/{symbol};
8. v2 server-side symbol/timeframe/style validation;
9. scoring parity with v0.1;
10. risk parity with v0.1 on canonical pairs;
11. v1 API regression proof;
12. focused docs/review/status evidence.

A8C does NOT own:

- StrategyFamily;
- AUTO;
- Trend Following as an A9 strategy family;
- Mean Reversion;
- Breakout;
- News;
- Systematic Quant;
- Scanner expansion;
- Gemini v2;
- Chart Review v2;
- Explanation v2;
- History v2;
- backtest-v0.2;
- forward signal persistence/outcomes;
- Performance analytics;
- frontend selectors;
- authentication/production hardening.

============================================================
3. FROZEN LEGACY PATHS
============================================================

Do NOT modify:

services/engine/app/market_data/
services/engine/app/features/
services/engine/app/signals/
services/engine/app/risk/
services/engine/app/backtest/
services/engine/app/persistence/
services/engine/app/config.py
services/engine/app/__init__.py

Do NOT modify accepted v1 HTTP files:

services/engine/app/api/analysis.py
services/engine/app/api/analysis_service.py

Do NOT modify historical-guard-frozen API files:

services/engine/app/api/__init__.py
services/engine/app/api/market_data.py

Do NOT change:

services/engine/research/
services/engine/alembic/
apps/web/
.github/

Do NOT move historical baseline SHAs.

============================================================
4. A8C PACKAGE EXTENSION
============================================================

Keep A8's already-accepted flat package.

Extend:

services/engine/app/trading_modes/

with only the necessary A8C modules.

Expected minimal shape:

__init__.py          existing, may update exports
domain.py             existing, may add style validation only
acquisition.py       accepted A8B — do not redesign
features.py          accepted A8B — do not redesign
signal.py            NEW
risk.py              NEW
analysis.py          NEW

Do not introduce nested packages.

No pyproject.toml change is needed:
`app.trading_modes` is already registered.

============================================================
5. TRADING STYLE VALIDATION
============================================================

Keep the accepted enum exactly:

SCALPING
DAY_TRADE
SWING
POSITION

Add a small server-boundary helper such as:

validate_trading_style(...)

Semantics:

- accept a TradingStyle directly;
- string inputs normalize whitespace + case;
- canonical result is TradingStyle;
- unsupported value raises a stable sanitized domain error.

Freeze the error code:

UNSUPPORTED_TRADING_STYLE

HTTP mapping:

400

Do not introduce:
- compatibility matrix;
- recommended-TF rejection;
- style-to-timeframe normalization;
- timeframe-to-style derivation.

All 28 combinations remain valid.

============================================================
6. TREND-BASELINE-V0.2
============================================================

In `trading_modes/signal.py` freeze:

BASELINE_STRATEGY_VERSION_V2 =
"trend-baseline-v0.2"

Implement:

evaluate_signal_v2(
    row: FeatureRow
) -> SignalDecision

The returned model may reuse the accepted:

app.signals.models.SignalDecision
Contribution
Direction
quality reason constants

Reuse the accepted immutable strategy configuration:

app.signals.strategy.TREND_BASELINE_V0_1

Do NOT duplicate/tune threshold literals.

Do NOT call legacy:

app.signals.evaluate_signal()

as the v2 implementation shortcut.

The legacy evaluator rejects features-v0.2/new timeframes and must remain
frozen.

Do NOT import legacy private `_...` helper functions as the v2 engine.

Port the deterministic scoring orchestration into the v2 module using
the same public config/model semantics.

Preserve exactly:

- directional scoring rules;
- rule order;
- contribution IDs;
- contribution scores;
- RSI penalty;
- thresholds;
- raw_score calculation;
- technical_score calculation;
- signal-strength calculation;
- NO_TRADE reasons.

Input contract:

- feature_version must equal features-v0.2;
- symbol must remain canonical accepted symbol;
- timeframe must be canonical v2 timeframe;
- non-ready features yield the same FEATURES_NOT_READY semantics;
- ready numeric scoring fields must be finite.

No style input enters technical scoring.

============================================================
7. SIGNAL V0.1 PARITY GATE
============================================================

For identical underlying M15/H1/H4 market inputs:

v1 path:
features-v0.1 -> trend-baseline-v0.1

v2 path:
features-v0.2 -> trend-baseline-v0.2

Require exact parity on:

direction
raw_score
technical_score
signal_strength
contributions
quality_reasons

Allowed differences:

feature_version
strategy_version

No approximate comparisons.

Ensure the test contains fully-ready rows and actual non-trivial
contributions.

============================================================
8. RISK-V0.2 VERSION / GEOMETRY
============================================================

In `trading_modes/risk.py` freeze:

RISK_VERSION_V2 =
"risk-v0.2"

Reuse the accepted immutable risk geometry/configuration from v0.1.

Do not retune:

structure_buffer_atr = 0.25
min_stop_atr = 1.25
max_stop_atr = 3.0

TP1 = 2R
TP2 = 3R
TP3 = 4R

Prefer reuse by import of the accepted immutable RiskConfig/RISK_V0_1
rather than copying a second set of numeric policy literals.

Do NOT call legacy `evaluate_risk()` as the v2 implementation shortcut.

risk-v0.1 remains frozen.

============================================================
9. RISKDECISION V2
============================================================

Create a new immutable Pydantic model:

RiskDecisionV2

It must preserve shared risk semantics while replacing the old
timeframe-derived style/horizon identity.

Required fields:

risk_version
strategy_version
feature_version

symbol
timeframe
analysis_open_time

trading_style: TradingStyle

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

holding_horizon_seconds: int | None
expires_at: datetime | None

signal_strength
confidence

risk_reasons

Reuse accepted:

app.risk.models.Target

and accepted stable risk-reason constants where appropriate.

Do NOT put these legacy fields in RiskDecisionV2:

style
horizon_bars

`trading_style` replaces the legacy `style` identity.

============================================================
10. STYLE HORIZONS
============================================================

Freeze exactly:

SCALPING   = 10800
DAY_TRADE  = 43200
SWING      = 432000
POSITION   = 2592000

Represent this as immutable runtime policy.

For an accepted actionable plan:

holding_horizon_seconds =
the selected TradingStyle's duration

expires_at =
analysis_candle.close_time
+ timedelta(seconds=holding_horizon_seconds)

For final NO_TRADE / non-actionable risk decisions:

holding_horizon_seconds = None
expires_at = None

But:

trading_style is ALWAYS present and remains the explicitly-selected
authoritative style.

Never derive style from timeframe.

============================================================
11. EVALUATE_RISK_V2
============================================================

Implement:

evaluate_risk_v2(
    signal: SignalDecision,
    features: FeatureRow,
    analysis_candle: Candle,
    entry_price: Decimal,
    trading_style: TradingStyle,
) -> RiskDecisionV2

Required v2 contracts:

signal.strategy_version ==
trend-baseline-v0.2

signal.feature_version ==
features-v0.2

features.feature_version ==
features-v0.2

Use canonical v2 timeframe validation.

Preserve v0.1 alignment/integrity discipline:

- symbol equality;
- timeframe equality;
- open-time alignment;
- exact UTC timestamps;
- closed analysis candle;
- finite positive Decimal entry;
- ready directional FeatureRow;
- finite ATR / structure fields.

Preserve shared risk reason semantics:

SIGNAL_NOT_DIRECTIONAL
ATR_TOO_SMALL
STOP_TOO_WIDE

No style/timeframe compatibility check exists.

============================================================
12. RISK PARITY — MANDATORY
============================================================

Mechanically prove parity against risk-v0.1 for:

M15 + SCALPING
H1  + DAY_TRADE
H4  + SWING

For equivalent v1/v2 semantic inputs, compare exactly:

candidate_direction
direction
entry
atr14
structure_reference
structure_stop
minimum_stop
risk_distance
max_allowed_risk_distance
stop
TP1 price + rr
TP2 price + rr
TP3 price + rr
risk_reasons
expires_at

Require accepted-plan parity for BOTH:

BUY
SELL

Also prove equivalent rejection semantics for at least:

SIGNAL_NOT_DIRECTIONAL
ATR_TOO_SMALL
STOP_TOO_WIDE

on one canonical pair.

Allowed intentional differences:

risk_version
legacy style vs trading_style field
legacy horizon_bars vs holding_horizon_seconds
model class identity

For canonical accepted plans:

expires_at MUST match exactly.

============================================================
13. ALL 28 RUNTIME COMBINATIONS
============================================================

Add a cheap deterministic risk-level test covering:

4 TradingStyles x 7 Timeframes = 28 combinations

All must be accepted as valid input configuration.

No combination may be rejected solely because it is unconventional.

Explicitly test examples:

SCALPING + D1
POSITION + M1

For a valid actionable risk fixture:

SCALPING + D1 must use 10800 seconds.

POSITION + M1 must use 2592000 seconds.

============================================================
14. ANALYSIS-V0.2 DOMAIN
============================================================

In `trading_modes/analysis.py` freeze:

DECISION_SUPPORT_ANALYSIS_VERSION_V2 =
"decision-support-analysis-v0.2"

Reuse accepted generic v1 domain primitives where their semantics are
still exactly correct, rather than duplicating them:

ReferenceQuote
RiskScenarioStatus
MarketOverview
TechnicalAnalysis
AnalysisVersions

Do NOT modify their owning v1 files.

Create only the v2-specific models required because the risk decision
type/style identity changed.

Expected minimal additions:

RiskScenarioV2

with the same field names:

status
analysis_price
reference_entry
entry_source
entry_as_of
decision: RiskDecisionV2 | None

DecisionSupportAnalysisV2

with:

contract_version
trading_style
market_overview
technical_analysis
risk_scenario
versions

The authoritative primary timeframe remains:

market_overview.timeframe

The authoritative symbol remains:

market_overview.symbol

The analysis candle/time identity remains grounded in:

market_overview.latest_closed_candle

Do not add unnecessary duplicate symbol/timeframe/time fields at the
top level.

`trading_style` MUST be top-level and present even when the risk scenario
is unavailable.

============================================================
15. VERSION PROVENANCE
============================================================

V2 response provenance must be exactly:

contract_version =
decision-support-analysis-v0.2

feature_version =
features-v0.2

strategy_version =
trend-baseline-v0.2

risk_version =
risk-v0.2

Field names remain exactly:

contract_version
feature_version
strategy_version
risk_version

Never add:

baseline_strategy_version

============================================================
16. BUILD_ANALYSIS_SNAPSHOT_V2
============================================================

Implement a deterministic provider-neutral builder such as:

build_analysis_snapshot_v2(
    candles,
    *,
    trading_style,
    reference_quote=None,
)

Return an AnalysisBuildResultV2 carrying at minimum:

analysis
candle
features
signal
risk_decision
market_data_as_of
recent_candles

Do NOT add A1/A2 context-builder methods.

A8 does not integrate v2 with Gemini.

Pipeline:

trusted closed candles
-> calculate_features_v2
-> latest ready FeatureRow
-> evaluate_signal_v2
-> optional evaluate_risk_v2 using ONLY trusted ReferenceQuote.price
-> DecisionSupportAnalysisV2

Preserve v1 analysis integrity semantics:

- empty candles -> explicit analysis error;
- exact UTC candle timestamps;
- latest feature/candle alignment;
- insufficient latest feature readiness -> explicit error;
- ReferenceQuote symbol must align;
- no user-authored market facts;
- deterministic technical result survives missing reference quote.

Reuse accepted stable analysis error classes/codes where their semantics
still match.

============================================================
17. AUTHORITATIVE REFERENCE ENTRY
============================================================

A8C MUST reuse:

app.reference_quotes.ReferenceQuoteService

and the accepted:

BinanceReferenceQuoteProvider

Do not create:

ReferenceQuoteV2
a new quote provider
a fallback price source

The client NEVER supplies authoritative:

entry
current_price
reference_entry
stop
targets

Never substitute:

candle.close
next candle open
Gemini output
chart-image price
user-entered value

as authoritative risk entry.

If ReferenceQuoteService returns None:

analysis still returns 200 when deterministic market analysis itself is
valid.

Risk scenario:

status =
UNAVAILABLE_NO_REFERENCE_ENTRY

reference_entry = None
entry_source = None
entry_as_of = None
decision = None

analysis_price remains latest candle.close.

============================================================
18. STYLE MUST NOT ALTER TECHNICAL ANALYSIS
============================================================

Add a deterministic regression:

same symbol
same timeframe
same candle history
same reference quote

but different TradingStyle

must produce identical:

features
technical_bias
technical_score
signal_strength
contributions
quality_notes
reference entry
risk geometry before horizon metadata

Only style-dependent identity/horizon may differ:

trading_style
holding_horizon_seconds
expires_at

This proves style remains independent from the technical strategy.

============================================================
19. V2 HTTP SERVICE
============================================================

Create a new sibling service module under:

services/engine/app/api/

Use a clear name such as:

analysis_v2_service.py

Create:

AnalysisV2HttpService

It composes ONLY:

TradingModeMarketDataService
ReferenceQuoteService
build_analysis_snapshot_v2
injectable server clock

Before ANY market/quote provider call, canonicalize/validate:

symbol
timeframe
trading_style

An invalid symbol/timeframe/style must result in zero provider traffic.

Use ONE reference_time from the injected clock for:

- v2 candle acquisition;
- reference-quote freshness evaluation.

Default production clock:

datetime.now(tz=UTC)

No Gemini.
No DB.
No History.
No strategy parameter.

============================================================
20. V2 HTTP ROUTE
============================================================

Create a NEW sibling route module such as:

services/engine/app/api/analysis_v2.py

Route exactly:

GET /api/v2/analysis/{symbol}

Required query inputs:

timeframe
trading_style

No strategy query parameter exists in the A8 contract.

Register the new router ONLY through:

services/engine/app/main.py

Do NOT edit:

app/api/analysis.py
app/api/analysis_service.py
app/api/__init__.py
app/api/market_data.py

============================================================
21. V2 DEPENDENCIES
============================================================

The new route owns independent composition dependencies.

Market history dependency:

BinanceSpotProvider(settings.binance_base_url)
-> TradingModeMarketDataService

Close the owned BinanceSpotProvider after request completion.

Reference quote dependency:

BinanceReferenceQuoteProvider(settings.binance_base_url)
-> ReferenceQuoteService

Close the owned BinanceReferenceQuoteProvider after request completion.

Do not redesign either provider.

Do not use the legacy MarketDataService for v2.

============================================================
22. HTTP ERROR CONTRACT
============================================================

Preserve sanitized stable errors.

Required behavior:

missing timeframe
-> 422

missing trading_style
-> 422

unsupported symbol
-> 400 / UNSUPPORTED_SYMBOL

unsupported timeframe
-> 400 / UNSUPPORTED_TIMEFRAME

unsupported trading_style
-> 400 / UNSUPPORTED_TRADING_STYLE

market provider unavailable/rate limited
-> preserve accepted MarketDataError HTTP semantics

empty market data
-> 503 / EMPTY_MARKET_DATA

insufficient feature history
-> 503 / INSUFFICIENT_FEATURE_HISTORY

invalid market data
-> 502 / INVALID_MARKET_DATA

unexpected internal error
-> sanitized 500 / INTERNAL_ERROR

Never expose traceback/raw provider bodies/secrets.

ReferenceQuote unavailability is NOT an HTTP error.
It only degrades the risk scenario.

============================================================
23. TRUST BOUNDARY TESTS
============================================================

Prove that client-authored lookalike values are ignored/not trusted.

Examples:

current_price
reference_entry
entry
stop
tp1
risk_version
feature_version
strategy_version
technical_score
signal_strength
strategy=AUTO

None may alter authoritative output.

A8 has no client strategy selector.

============================================================
24. NO HISTORY V2 IN A8
============================================================

Very important:

Do NOT call:

sign_artifact(...)

from the v2 analysis route.

Do NOT emit:

X-VSignal-History-Capture

for `/api/v2/analysis`.

A5 History does not gain a v2 artifact contract in A8.

Add a regression proving the v2 route does not invoke the History signing
boundary.

Do not modify v1 History behavior.

============================================================
25. NO AI V2
============================================================

The v2 analysis endpoint must not import/call:

app.explanations
app.chart_review
Gemini provider code

No AI explanation or chart review is generated by A8C.

Those accepted v1 surfaces remain unchanged.

============================================================
26. API TEST COVERAGE
============================================================

Create a new test file:

services/engine/tests/api/test_analysis_v2.py

Do not modify accepted v1 API tests.

All TestClient v2 tests must override the new:

- market-data dependency;
- quote-service dependency;
- clock dependency;

so tests can never reach live Binance.

Cover at minimum:

- successful v2 response shape;
- exact four provenance versions;
- authoritative top-level trading_style;
- all seven timeframes supported;
- style normalization;
- unconventional style/timeframe accepted;
- missing timeframe 422;
- missing style 422;
- invalid timeframe zero provider calls;
- invalid style zero provider calls;
- invalid symbol zero provider calls;
- available reference quote;
- unavailable quote -> risk unavailable only;
- candle.close never becomes reference_entry;
- style does not alter technical result;
- extra fake authoritative query values ignored;
- strategy query is not authoritative;
- no History capture/signing;
- sanitized market/analysis/internal errors;
- v2 router coexists with v1 router.

============================================================
27. TRADING_MODES TEST COVERAGE
============================================================

Add focused tests under:

services/engine/tests/trading_modes/

Do not modify existing accepted A8B test files unless absolutely
necessary; prefer new A8C-specific files.

Expected new coverage:

test_signal_v2.py
test_signal_parity_v1.py
test_risk_v2.py
test_risk_parity_v1.py
test_analysis_v2.py

Exact filenames may vary slightly if a smaller layout is clearer.

Mandatory coverage:

- signal v2 contract;
- signal exact parity;
- risk geometry;
- risk all-28 combination validity;
- exact horizons;
- canonical risk parity;
- risk rejection parity;
- analysis composition;
- version provenance;
- reference-quote/no-reference behavior;
- style independence.

No network.

============================================================
28. V1 COEXISTENCE REGRESSION
============================================================

A8C must prove accepted v1 behavior remains green.

Run, unchanged:

pytest -q \
  tests/signals \
  tests/risk \
  tests/analysis \
  tests/api/test_analysis.py \
  tests/api/test_scanner.py \
  tests/api/test_history_capture_regression.py

Do NOT modify those accepted tests just to make A8C pass.

Specifically preserve:

GET /api/v1/analysis/{symbol}

M15/H1/H4 only.

A6 Scanner remains v1.

A1/A2 remain v1.

History remains v1 artifact behavior.

============================================================
29. FILE SCOPE
============================================================

Expected runtime changes only:

services/engine/app/trading_modes/
services/engine/app/api/analysis_v2.py
services/engine/app/api/analysis_v2_service.py
services/engine/app/main.py

Expected tests only:

services/engine/tests/trading_modes/
services/engine/tests/api/test_analysis_v2.py

No pyproject.toml change.

Docs/status:

docs/A8C_TRADING_STYLE_RISK_ANALYSIS_V2.md
reviews/OPTION_A_A8C_REVIEW_CHECKLIST.md
prompts/OPTION_A_A8C_IMPLEMENTATION_PROMPT.md
docs/DECISIONS.md
docs/ROADMAP.md
CURRENT_PHASE.md

README.md only if needed to remove a direct current-state contradiction.

Do NOT edit accepted A8A/A8B historical design/implementation docs except
if a direct factual typo prevents correct current-state documentation.
Prefer new A8C documentation instead.

============================================================
30. STATUS AFTER IMPLEMENTATION
============================================================

After D114:

A0-A7 = DONE / ACCEPTED

A8 = ACTIVE

A8A = DONE / ACCEPTED
A8B = DONE / ACCEPTED
A8C = REVIEW_PENDING

A9-A14 = LOCKED / FUTURE

Do NOT mark:

A8C accepted
A8 DONE
A9 unlocked

============================================================
31. DOCUMENTATION
============================================================

Create:

docs/A8C_TRADING_STYLE_RISK_ANALYSIS_V2.md

Document:

- signal-v0.2 compatibility port;
- exact scoring parity evidence;
- RiskDecisionV2;
- exact style horizons;
- exact canonical risk parity;
- analysis-v0.2 composition;
- authoritative ReferenceQuote trust boundary;
- API v2 route/error contract;
- explicit no-History/no-Gemini boundary;
- v1 coexistence;
- test evidence;
- protected research isolation.

Create:

reviews/OPTION_A_A8C_REVIEW_CHECKLIST.md

Leave real external-review acceptance boxes unchecked.

Save this prompt verbatim as:

prompts/OPTION_A_A8C_IMPLEMENTATION_PROMPT.md

Append:

D114 — A8C Trading-Style Risk + Analysis v2 implementation

to:

docs/DECISIONS.md

============================================================
32. RESEARCH ISOLATION
============================================================

Preserve exactly:

R2C = LOCKED / DO NOT RUN
Phase 12B = LOCKED / DO NOT RUN
2025 MODEL PERFORMANCE = UNCONSUMED
2026 EXTERNAL HOLDOUT = UNTOUCHED

No protected research artifact may be read or changed.

No historical guard change.

============================================================
33. VALIDATION ORDER
============================================================

From services/engine:

1. Focused lint:

ruff check \
  app/trading_modes \
  app/api/analysis_v2.py \
  app/api/analysis_v2_service.py \
  tests/trading_modes \
  tests/api/test_analysis_v2.py

2. Focused A8 suite:

pytest -q tests/trading_modes tests/api/test_analysis_v2.py

3. Accepted v1 regression set:

pytest -q \
  tests/signals \
  tests/risk \
  tests/analysis \
  tests/api/test_analysis.py \
  tests/api/test_scanner.py \
  tests/api/test_history_capture_regression.py

4. Full engine suite ONCE:

pytest -q

Do not repeatedly rerun the full suite.

Then repo root:

git diff --check
git diff --name-only
git status --short

============================================================
34. MECHANICAL FROZEN-PATH PROOF
============================================================

Against starting SHA:

5b08b0c6195e7d1411354dfd7b7125f8edea6fa6

prove zero diff under:

services/engine/app/market_data/
services/engine/app/features/
services/engine/app/signals/
services/engine/app/risk/
services/engine/app/backtest/
services/engine/app/persistence/
services/engine/app/config.py
services/engine/app/__init__.py
services/engine/app/api/analysis.py
services/engine/app/api/analysis_service.py
services/engine/app/api/__init__.py
services/engine/app/api/market_data.py
services/engine/alembic/
services/engine/research/
services/engine/pyproject.toml
apps/web/
.github/

`app/main.py` is the intentional existing-file runtime modification.

New sibling `app/api/analysis_v2*.py` files are intentional.

============================================================
35. NETWORK
============================================================

Binance live calls during implementation/testing:

0

Gemini calls:

0

No live smoke is required.

Both concrete provider implementations were already separately accepted;
A8C is testing their composition with deterministic fakes.

============================================================
36. COMMIT / PUSH
============================================================

Only after all required checks pass:

commit directly on D113 head.

Suggested commit:

feat: add A8C trading-style analysis v2

Push to origin/main.

Do not amend/rewrite D109-D113.

After push, inspect CI at most once.

If CI remains running:
report run ID/status and stop.

============================================================
37. FINAL REPORT
============================================================

Return:

- exact starting SHA;
- exact new SHA;
- changed files;
- signal-v0.2 implementation summary;
- M15/H1/H4 scoring parity result;
- RiskDecisionV2 field contract;
- exact style horizon values;
- canonical BUY/SELL risk parity result;
- rejection parity result;
- all-28 runtime combination result;
- decision-support-analysis-v0.2 response shape;
- ReferenceQuote trust-boundary result;
- /api/v2 analysis tests/result;
- v1 focused regression result;
- full pytest count/result;
- ruff result;
- zero frozen legacy diff;
- zero pyproject/research/frontend/CI diff;
- protected research state unchanged;
- Binance = 0;
- Gemini = 0;
- A8C = REVIEW_PENDING;
- A8 = ACTIVE / not yet accepted;
- A9 = LOCKED;
- pushed CI run/status after one check.

End exactly:

"A8C Trading-Style Risk + Analysis v2 is implemented and ready for
external review.
A8C is not yet accepted.
A8 is not yet complete.
A9 has not started."
