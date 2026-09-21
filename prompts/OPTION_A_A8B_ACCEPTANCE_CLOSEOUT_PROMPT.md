VSignal — D113 / A8B FINAL ACCEPTANCE CLOSEOUT

This is a docs/status-only acceptance closeout.

DO NOT implement A8C.

============================================================
1. HARD GATES
============================================================

Expected HEAD exactly:

f991fdf4a28ef7109f326063e35f35f4dfd515fa

Expected CI run:

35566777206

Before editing:

git status --short
git rev-parse HEAD

Require:

- clean working tree;
- HEAD exactly equals the SHA above;
- CI run 35566777206 belongs to that exact SHA;
- web = completed / success;
- engine = completed / success;
- overall CI conclusion = success.

If CI is still running, failed, cancelled, or belongs to another SHA:

STOP.
Do not edit.
Do not commit.
Report status only.

Do not rerun tests or CI.

============================================================
2. ACCEPTANCE BASIS
============================================================

A8A accepted design:

D109 — technical design freeze
D110 — external-review hardening
D111 — A8A final acceptance

A8B implementation:

D112
f991fdf4a28ef7109f326063e35f35f4dfd515fa

External A8B implementation review result:

PASS

No remaining P0/P1/P2 A8B implementation blocker.

============================================================
3. ACCEPTED A8B IMPLEMENTATION
============================================================

Record A8B as accepted with the following implementation evidence.

A. New additive runtime package

services/engine/app/trading_modes/

with the accepted flat A8B layout:

__init__.py
domain.py
acquisition.py
features.py

No accepted frozen v0.1 runtime package was modified.

B. Expanded timeframe domain

Exact canonical mapping:

M1  -> 1m  -> 60 seconds
M5  -> 5m  -> 300 seconds
M15 -> 15m -> 900 seconds
M30 -> 30m -> 1800 seconds
H1  -> 1h  -> 3600 seconds
H4  -> 4h  -> 14400 seconds
D1  -> 1d  -> 86400 seconds

Symbols remain exactly:

BTCUSDT
ETHUSDT
BNBUSDT
SOLUSDT

C. TradingStyle

SCALPING
DAY_TRADE
SWING
POSITION

All 28 Style x Timeframe combinations remain valid.

No compatibility matrix exists.

A8B does not implement style horizons.

D. Dynamic history targets

required_closed_history_bars(timeframe) =
max(140, bars_per_24h_v2(timeframe) + 1)

Exact targets:

M1  = 1441
M5  = 289
M15 = 140
M30 = 140
H1  = 140
H4  = 140
D1  = 140

Operational acquisition margin:

HISTORY_MARGIN_BARS_V2 = 5

E. V2 acquisition

TradingModeMarketDataService reuses accepted, unmodified:

BinanceSpotProvider
parse_kline_row
validate_candle
validate_sequence
filter_closed
Candle
validate_symbol

It does not mutate or expand legacy MarketDataService.

No new provider.
No retry.
No cache.
No concurrency.
No fabricated/missing candles.

F. features-v0.2

Accepted version:

features-v0.2

`calculate_features_v2()` is the single v2 calculation path for all
seven canonical v2 timeframes.

It does not delegate original timeframes to v1.

It reuses the accepted:

FeatureRow
READINESS_FIELDS
feature indicator primitives

without formula changes.

No feature added.
No feature removed.
No retuning.
No ML.
No AI.

G. Readiness

Accepted first-ready indexes:

M1  = 1440
M5  = 288
M15 = 99
M30 = 99
H1  = 99
H4  = 99
D1  = 99

At exactly the required history length, the latest FeatureRow is ready
for every supported timeframe.

H. V0.1 parity

For:

M15
H1
H4

features-v0.2 matches features-v0.1 exactly field-for-field after
excluding only:

feature_version

No approximate comparison.

I. Packaging

services/engine/pyproject.toml contains the narrow additional package:

app.trading_modes

No dependency change.

No repository-wide packaging cleanup.

Offline installed-import regression passed.

============================================================
4. ACCEPTED TEST EVIDENCE
============================================================

Record the D112 local evidence:

ruff check app/trading_modes tests/trading_modes
= PASS

pytest -q tests/trading_modes
= 78 passed

pytest -q tests/features tests/market_data
= 205 passed

pytest -q
= 1986 passed, 151 skipped, exit 0

Also record CI run 35566777206 as the authoritative pushed-head
regression gate once both jobs are green.

Do not rerun these tests in D113.

============================================================
5. MULTI-PAGE REVIEW NOTE
============================================================

Record external review conclusion:

The A8B M1 acquisition test establishes that the requested M1 window is
greater than BinanceSpotProvider.MAX_PAGE_SIZE and delegates pagination
to the accepted provider.

This is sufficient because the existing accepted provider regression
suite separately proves BinanceSpotProvider multi-page pagination,
ordering, deduplication, cursor progress, range completion, and page
limits.

No additional A8B pagination implementation or hardening is required.

============================================================
6. A8C REMAINS UNIMPLEMENTED
============================================================

A8B acceptance does NOT imply any of the following exists:

trend-baseline-v0.2
risk-v0.2
holding_horizon_seconds runtime behavior
ReferenceQuoteService v2 wiring
decision-support-analysis-v0.2
GET /api/v2/analysis/{symbol}
StrategyFamily
AUTO
Scanner v2
Gemini v2
History v2
backtest-v0.2
forward outcomes
Performance UI

============================================================
7. STATUS AFTER D113
============================================================

A0-A7 = DONE / ACCEPTED

A8 = ACTIVE

A8A = DONE / ACCEPTED
A8B = DONE / ACCEPTED
A8C = UNLOCKED / NEXT

A9-A14 = LOCKED / FUTURE

DO NOT implement A8C in this task.

============================================================
8. PROTECTED RESEARCH STATE
============================================================

Preserve exactly:

R2C = LOCKED / DO NOT RUN
Phase 12B = LOCKED / DO NOT RUN
2025 MODEL PERFORMANCE = UNCONSUMED
2026 EXTERNAL HOLDOUT = UNTOUCHED

No research artifact may be read, changed, regenerated, or consumed.

============================================================
9. DOCS / STATUS ONLY
============================================================

Update only minimum acceptance/status documentation.

Expected:

docs/A8B_EXPANDED_TIMEFRAME_FOUNDATION.md
reviews/OPTION_A_A8B_REVIEW_CHECKLIST.md
docs/DECISIONS.md
docs/ROADMAP.md
CURRENT_PHASE.md

README.md only if necessary to remove a direct current-state
contradiction.

Create:

prompts/OPTION_A_A8B_ACCEPTANCE_CLOSEOUT_PROMPT.md

Append:

D113 — A8B final acceptance / A8C unlocked

to docs/DECISIONS.md.

Do not rewrite D109-D112 history.

============================================================
10. REVIEW CHECKLIST CLOSEOUT
============================================================

Close remaining external-review boxes in:

reviews/OPTION_A_A8B_REVIEW_CHECKLIST.md

Record:

- D112 implementation evidence;
- external review PASS;
- accepted A8B head =
  f991fdf4a28ef7109f326063e35f35f4dfd515fa;
- CI run 35566777206 green;
- no remaining P0/P1/P2 blocker.

============================================================
11. FORBIDDEN CHANGES
============================================================

No runtime code.

No test change.

No pyproject change.

No API route.

No app/main.py change.

No frontend.

No migration.

No CI/workflow.

No research change.

No A8C implementation.

No Binance request.

No Gemini request.

============================================================
12. MECHANICAL VALIDATION
============================================================

Run only:

git diff --check
git diff --name-only
git status --short

Prove zero diff under:

services/engine/app/
services/engine/tests/
services/engine/pyproject.toml
services/engine/research/
services/engine/alembic/
apps/web/
.github/

The green D112 CI is the executable regression evidence.

============================================================
13. COMMIT / PUSH
============================================================

Commit directly on the D112 head.

Suggested commit message:

docs: accept A8B expanded-timeframe foundation

Push to origin/main.

Do not amend D112.

Do not repeatedly poll CI.

============================================================
14. FINAL REPORT
============================================================

Return:

- starting SHA;
- accepted A8B head;
- D113 closeout SHA;
- CI run 35566777206 engine/web status;
- changed files;
- D112 + external-review acceptance basis;
- exact A8B test evidence;
- zero runtime/test/pyproject/research/frontend diff;
- A8B = DONE / ACCEPTED;
- A8C = UNLOCKED / NEXT;
- A9-A14 = LOCKED / FUTURE;
- protected research state unchanged;
- Binance = 0;
- Gemini = 0.

End exactly:

"A8B Expanded-Timeframe Foundation is DONE / ACCEPTED.
A8C Trading-Style Risk + Analysis v2 is UNLOCKED / NEXT.
No A8C runtime implementation was started during this closeout."
