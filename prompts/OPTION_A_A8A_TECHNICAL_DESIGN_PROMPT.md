VSignal — OPTION A / A8A TECHNICAL DESIGN FREEZE
Expanded-Timeframe + Trading-Style Engine v2

This is a DOCUMENTATION / ARCHITECTURE task only.

DO NOT implement runtime code.

The purpose of A8A is to freeze the technical design needed to implement
A8 safely without:
- mutating accepted v0.1 behavior;
- breaking historical research guards;
- reopening A0-A7;
- accidentally expanding A6 Scanner;
- mixing A8 with A9 strategy-family work;
- mixing A8 with A12 frontend/performance work.

============================================================
0. TOKEN / QUOTA DISCIPLINE
============================================================

Keep this task narrow.

Use targeted reads only.

Do NOT:
- reread the entire repository;
- run the full engine suite;
- run the web suite;
- run Playwright;
- build frontend;
- call Binance;
- call Gemini;
- access research holdouts/results;
- implement A8B/A8C;
- create runtime modules;
- change tests;
- change CI;
- add migrations.

This task is docs/status/design only.

============================================================
1. STARTING STATE
============================================================

Expected HEAD exactly:

f4a09d9290e2ac0f1025ba35cc39310142bc3965

This is D108:
A7 DONE / ACCEPTED
A8 UNLOCKED / NEXT

Before editing:

git status --short
git rev-parse HEAD

Require:
- clean working tree;
- exact HEAD above.

If either fails:
STOP.

============================================================
2. MINIMUM REQUIRED READS
============================================================

Read only:

- CURRENT_PHASE.md
- docs/ROADMAP.md
- docs/DECISIONS.md
- docs/A7_SUPERVISOR_ACCURACY_EXPANSION_SPEC.md

Runtime contracts relevant to A8:

- services/engine/app/market_data/symbols.py
- services/engine/app/market_data/binance.py
- services/engine/app/market_data/service.py
- services/engine/app/market_data/models.py
- services/engine/app/features/engine.py
- services/engine/app/features/models.py
- services/engine/app/signals/engine.py
- services/engine/app/risk/config.py
- services/engine/app/risk/engine.py
- services/engine/app/risk/models.py
- services/engine/app/analysis/models.py
- services/engine/app/analysis/service.py
- services/engine/app/api/analysis_service.py
- services/engine/app/api/analysis.py
- services/engine/app/api/scanner_service.py
- apps/web/lib/product/constants.ts
- services/engine/pyproject.toml

Historical guard shape:

- services/engine/research/r2_model/verify.py

Do NOT open research result artifacts.

============================================================
3. ACCEPTED BASELINE — NEVER REINTERPRET
============================================================

A0-A7 are DONE / ACCEPTED.

A7 froze:

Timeframes:
M1
M5
M15
M30
H1
H4
D1

TradingStyle:
SCALPING
DAY_TRADE
SWING
POSITION

Every 4 x 7 = 28 Style/Timeframe combination is valid.

There is NO compatibility matrix.

Style and primary Timeframe are independent.

A8 does NOT own:

- Trend Following family implementation;
- Mean Reversion;
- Breakout strategy;
- News strategy;
- Systematic Quant strategy;
- AUTO strategy router;
- performance analytics;
- historical backtest v2;
- forward outcome tracking;
- Performance UI;
- auth/production hardening.

Those remain A9+.

============================================================
4. CRITICAL REPOSITORY CONSTRAINT:
   DO NOT MUTATE FROZEN LEGACY ENGINE PATHS
============================================================

The accepted historical research guards still freeze legacy production
paths including:

services/engine/app/market_data
services/engine/app/features
services/engine/app/signals
services/engine/app/risk
services/engine/app/backtest

A8 must NOT solve its requirements by directly changing those accepted
v0.1 modules.

Do NOT weaken or move historical baseline SHAs.

Do NOT edit research guard files in A8A.

Freeze the A8 implementation architecture around a NEW product-track
sibling package:

services/engine/app/trading_modes/

The future package may reuse stable legacy primitives by import where
semantically safe, such as:

- Candle;
- BinanceSpotProvider;
- parsing helpers;
- candle integrity/sequence validation;
- indicator calculation primitives;
- stable error primitives where appropriate.

But it must not mutate the accepted v0.1 modules.

A8 implementations must be separately versioned and mechanically prove
legacy v0.1 behavior remains untouched.

============================================================
5. FUTURE V2 CANONICAL DOMAIN
============================================================

Freeze for A8 implementation:

TradingStyle:

SCALPING
DAY_TRADE
SWING
POSITION

Expanded primary Timeframe:

M1  -> Binance 1m  -> 60 seconds
M5  -> Binance 5m  -> 300 seconds
M15 -> Binance 15m -> 900 seconds
M30 -> Binance 30m -> 1800 seconds
H1  -> Binance 1h  -> 3600 seconds
H4  -> Binance 4h  -> 14400 seconds
D1  -> Binance 1d  -> 86400 seconds

Symbols remain exactly:

BTCUSDT
ETHUSDT
BNBUSDT
SOLUSDT

A8 does NOT expand the symbol universe.

All 28 Style/Timeframe combinations remain valid.

No combination may be rejected or normalized solely because it is
unconventional.

============================================================
6. BINANCE ACQUISITION FACTS
============================================================

Record as implementation constraints:

Binance Spot:
GET /api/v3/klines

supports all seven required intervals.

Maximum:
1000 klines per request.

Current VSignal BinanceSpotProvider already paginates chronologically
at 1000 rows/page.

V2 continues using UTC candles.

Do NOT introduce a configurable candle timezone in A8.

Do NOT introduce another exchange/provider in A8.

============================================================
7. FEATURE HISTORY / WARM-UP FIX
============================================================

The accepted v1 AnalysisHttpService always requests:

ANALYSIS_HISTORY_BARS = 140
plus 5 margin bars.

That is sufficient for current M15/H1/H4, but NOT for the expanded
universe because `features-v0.1` includes:

return_24h_equivalent

in READINESS_FIELDS.

A 24-hour return requires:

M1  -> 1440 interval steps -> at least 1441 closed candles
M5  -> 288 interval steps  -> at least 289 closed candles
M15 -> 96 interval steps
M30 -> 48 interval steps
H1  -> 24 interval steps
H4  -> 6 interval steps
D1  -> 1 interval step

Freeze this future v2 acquisition rule:

required_closed_history_bars(timeframe) =
    max(140, bars_per_24h(timeframe) + 1)

with the same operational forming-candle safety margin concept of 5
additional requested bars.

Therefore expected request-window closed-history targets are:

M1  = 1441
M5  = 289
M15 = 140
M30 = 140
H1  = 140
H4  = 140
D1  = 140

The acquisition layer may request +5 margin bars.

Do NOT weaken feature readiness by dropping `return_24h_equivalent`.

Do NOT manufacture missing history.

Do NOT silently mark a non-ready row ready.

============================================================
8. VERSIONING DESIGN
============================================================

Freeze future A8 version identities:

FEATURE_VERSION_V2 =
"features-v0.2"

BASELINE_STRATEGY_VERSION_V2 =
"trend-baseline-v0.2"

RISK_VERSION_V2 =
"risk-v0.2"

DECISION_SUPPORT_ANALYSIS_VERSION_V2 =
"decision-support-analysis-v0.2"

Important:

`trend-baseline-v0.2` is NOT an A9 StrategyFamily implementation.

It is only the A8 compatibility port of the already-accepted
trend-baseline scoring behavior onto the expanded v2 feature/timeframe
domain.

A8 must prove parity with v0.1 on the original domain:

M15
H1
H4

for identical market inputs.

Do not add:
TREND_FOLLOWING
MEAN_REVERSION
BREAKOUT
NEWS
SYSTEMATIC_QUANT
AUTO

as selectable strategies in A8.

That remains A9.

============================================================
9. FEATURE V2 SEMANTICS
============================================================

`features-v0.2` must preserve the same feature formulas/field meanings as
features-v0.1.

Its reason to exist is:

- expanded canonical timeframe input domain;
- independently versioned implementation;
- no mutation of frozen features-v0.1.

It may reuse the accepted indicator primitives without changing their
formulas.

Require future parity tests:

For equivalent M15/H1/H4 candle sequences, every feature field produced
by v0.2 must equal the corresponding v0.1 feature output, except the
version identity itself.

No retuning.
No new indicator.
No deleted indicator.
No ML.

============================================================
10. BASELINE SIGNAL V2 SEMANTICS
============================================================

`trend-baseline-v0.2` must preserve the exact existing deterministic
scoring logic.

A8 may port/adapt that baseline to consume features-v0.2, but must not:

- tune thresholds;
- add new rules;
- remove rules;
- claim increased accuracy;
- call Gemini;
- introduce StrategyFamily selection.

Require future parity tests on M15/H1/H4 proving:

direction
raw score
technical score
signal strength
contributions
quality reasons

match v0.1 for equivalent feature inputs.

============================================================
11. RISK V0.2 — STYLE-INDEPENDENT FROM TIMEFRAME
============================================================

risk-v0.1 remains frozen.

risk-v0.2 keeps the accepted risk geometry unless explicitly stated:

structure buffer:
0.25 ATR

minimum stop:
1.25 ATR

maximum stop:
3.0 ATR

TP1:
2R

TP2:
3R

TP3:
4R

No risk retuning occurs in A8.

The required v0.2 change is Style/Horizon identity.

TradingStyle is an explicit authoritative input.

It MUST NOT be derived from Timeframe.

Freeze VSignal v0.2 operational holding horizons:

SCALPING   = 3 hours
DAY_TRADE  = 12 hours
SWING      = 5 days
POSITION   = 30 days

These are VSignal product-policy horizons.

They are NOT represented as universal trading-industry definitions.

Rationale:

The first three preserve the exact effective durations of risk-v0.1's
accepted canonical mappings:

M15 + SCALPING:
12 x 15m = 3h

H1 + DAY_TRADE:
12 x 1h = 12h

H4 + SWING:
30 x 4h = 5d

POSITION has no v0.1 predecessor; 30d is the initial VSignal v0.2
operational policy.

Crucially:

v0.2 expiry is based on TradingStyle absolute duration, NOT on a
style/timeframe compatibility matrix.

Example:

SCALPING + D1 remains valid and receives the SCALPING holding horizon.

POSITION + M1 remains valid and receives the POSITION holding horizon.

Future authoritative expiry:

expires_at =
analysis_candle.close_time + trading_style_horizon_duration

Do NOT make `horizon_bars` the authoritative v0.2 identity.

Plan a v2 field such as:

holding_horizon_seconds

plus:

expires_at

The exact public field naming should be frozen in the A8A design doc.

============================================================
12. ANALYSIS V2 HTTP BOUNDARY
============================================================

Do NOT mutate the accepted endpoint:

GET /api/v1/analysis/{symbol}

It remains v0.1.

Freeze a new future v2 boundary:

GET /api/v2/analysis/{symbol}

Required client inputs:

symbol
timeframe
trading_style

Conceptual example:

GET /api/v2/analysis/BTCUSDT
    ?timeframe=D1
    &trading_style=SCALPING

No `strategy` client parameter in A8.

Strategy selection belongs to A9.

The v2 response must preserve authoritative:

symbol
primary timeframe
trading style
analysis timestamp
technical result
risk plan/status
feature version
baseline strategy version
risk version
analysis contract version

No user-authored candle/indicator/entry/stop/target/version field is
accepted as fact.

============================================================
13. V1 COEXISTENCE / NON-OVERLAP
============================================================

A8 must preserve these accepted surfaces exactly:

A1 Explanation v0.1
A2 Chart Review v0.1
A3 /api/v1/analysis
A5 History
A6 Scanner
backtest-v0.1

Specifically:

A6 Scanner remains its accepted v0.1 behavior:

M15
H1
H4

Do NOT silently make A6 Scanner accept M1/M5/M30/D1.

Do NOT route A6 through analysis-v0.2.

Do NOT add TradingStyle to A6 in A8.

A1/A2 Gemini functionality remains on the accepted v0.1 context.

Do NOT make Gemini explain/review v2 analyses in A8.

A5 History does not gain a new v2 artifact type in A8.

backtest-v0.1 remains untouched.

============================================================
14. FRONTEND BOUNDARY
============================================================

Do NOT implement user-facing frontend selection changes in A8.

A12 owns final Analyze-page selection enhancements and Performance UI.

Therefore A8 should establish/test the engine v2 HTTP boundary without:

- changing the current Analyze controls;
- replacing current frontend timeframe constants;
- exposing Style selector to production UI;
- changing History filters;
- changing Chart Review controls;
- changing Scanner controls.

A later phase will wire accepted v2 runtime into the product UI.

============================================================
15. IMPLEMENTATION SLICES AFTER A8A
============================================================

Freeze the future A8 execution plan as two non-overlapping slices.

A8B — Expanded-Timeframe Foundation

Owns:
- new `app/trading_modes/` package foundation;
- expanded timeframe/style domain enums/constants;
- v2 Binance/timeframe acquisition orchestration;
- dynamic history requirement;
- features-v0.2;
- offline tests;
- v0.1 feature parity proof.

Does NOT own:
- risk-v0.2;
- analysis-v0.2 HTTP route;
- strategy families;
- frontend.

A8C — Trading-Style Risk + Analysis v2

Owns:
- trend-baseline-v0.2 compatibility evaluator;
- risk-v0.2;
- independent TradingStyle horizon semantics;
- decision-support-analysis-v0.2;
- GET /api/v2/analysis/{symbol};
- server-side authoritative style/timeframe validation;
- v0.1 scoring/risk compatibility checks where applicable;
- API tests.

Does NOT own:
- A9 strategies/AUTO;
- Scanner expansion;
- Gemini v2 integration;
- History v2;
- historical backtest v2;
- forward outcome tracking;
- Performance frontend;
- auth/production hardening.

A8 is not DONE until both A8B and A8C are externally accepted.

============================================================
16. HISTORICAL RESEARCH ISOLATION
============================================================

Preserve exactly:

R2C = LOCKED / DO NOT RUN
Phase 12B = LOCKED / DO NOT RUN
2025 MODEL PERFORMANCE = UNCONSUMED
2026 EXTERNAL HOLDOUT = UNTOUCHED

A8A must read no protected result.

No accepted research output changes.

No historical guard baseline SHA moves.

============================================================
17. DOCUMENTS
============================================================

Create:

docs/A8_EXPANDED_TIMEFRAME_TRADING_STYLE_DESIGN.md

Create:

reviews/OPTION_A_A8A_DESIGN_REVIEW_CHECKLIST.md

Save this prompt as:

prompts/OPTION_A_A8A_TECHNICAL_DESIGN_PROMPT.md

Append a new decision:

D109 — A8A Expanded-Timeframe + Trading-Style technical design freeze

to:

docs/DECISIONS.md

Update only current/living status as necessary:

CURRENT_PHASE.md
docs/ROADMAP.md

README.md only if required to prevent a direct current-state contradiction.

============================================================
18. STATUS AFTER THIS TASK
============================================================

A0-A7:
DONE / ACCEPTED

A8:
ACTIVE

A8A:
REVIEW_PENDING

A8B:
LOCKED pending A8A acceptance

A8C:
LOCKED pending A8B acceptance

A9-A14:
LOCKED / FUTURE

Do not mark A8 or A8A accepted.

============================================================
19. MECHANICAL VALIDATION
============================================================

Because A8A is docs/design only, run only:

git diff --check
git diff --name-only
git status --short

Prove zero diff under:

services/engine/app/
services/engine/tests/
services/engine/research/
services/engine/alembic/
apps/web/
.github/

No full test suite.

No build.

No network.

============================================================
20. COMMIT / PUSH
============================================================

Commit this docs/design-only A8A slice.

Suggested commit:

docs: freeze A8 expanded-timeframe design

Push to origin/main.

Do not poll CI repeatedly.

============================================================
21. FINAL REPORT
============================================================

Return:

- exact starting SHA;
- exact new SHA;
- changed files;
- D109 summary;
- frozen v2 timeframe/style universe;
- frozen history-window rule;
- frozen version identities;
- frozen TradingStyle horizon policy;
- v2 API boundary;
- proof v1/A1/A2/A5/A6/backtest-v0.1 remain untouched;
- A8B/A8C ownership boundaries;
- zero executable/test/research/frontend diff;
- research state unchanged;
- Binance calls = 0;
- Gemini calls = 0;
- A8A = REVIEW_PENDING;
- A8B/A8C = LOCKED.

End:

"A8A technical design freeze is ready for external review.
No A8B/A8C runtime implementation has started."
