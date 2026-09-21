VSignal — D111 / A8A FINAL ACCEPTANCE CLOSEOUT

This is a docs/status-only acceptance closeout.

DO NOT implement A8B.
DO NOT implement A8C.

============================================================
1. HARD GATES
============================================================

Expected HEAD exactly:

e61aa38bbcab23bcf8eaf3727ed16a80789b6001

Expected CI run:

35562890238

Before editing:

git status --short
git rev-parse HEAD

Require:

- clean working tree;
- HEAD exactly equals the SHA above;
- CI run 35562890238 belongs to that exact SHA;
- web = completed / success;
- engine = completed / success;
- overall CI conclusion = success.

If CI is still running, failed, cancelled, or does not belong to that
exact SHA:

STOP.
Do not edit.
Do not commit.
Report status only.

Do not rerun tests or CI.

============================================================
2. ACCEPTANCE BASIS
============================================================

A8A design freeze:

D109
d0d9956148a9e2357184df084d2edd8a0038a4dc

External-review hardening:

D110
e61aa38bbcab23bcf8eaf3727ed16a80789b6001

External final review:

PASS

No remaining P0/P1/P2 A8A design blocker.

============================================================
3. ACCEPTED A8A CONTRACT
============================================================

Record A8A as accepted with the following frozen technical design:

A. Architecture

Future A8 runtime lives in the new sibling package:

services/engine/app/trading_modes/

Do not mutate accepted legacy:

app/market_data
app/features
app/signals
app/risk
app/backtest

A8B owns registering `app.trading_modes` and any Python subpackages it
creates in the engine's existing setuptools package configuration.

B. Canonical v2 universe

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

All 28 Style × Timeframe combinations are valid.

No compatibility matrix exists.

Symbols remain exactly:

BTCUSDT
ETHUSDT
BNBUSDT
SOLUSDT

C. History acquisition

required_closed_history_bars(timeframe) =

max(140, bars_per_24h(timeframe) + 1)

Targets:

M1  = 1441
M5  = 289
M15 = 140
M30 = 140
H1  = 140
H4  = 140
D1  = 140

A v2 acquisition layer may request the accepted +5 forming-candle
safety margin concept.

D. Version identities

feature_version:
features-v0.2

strategy_version:
trend-baseline-v0.2

risk_version:
risk-v0.2

contract_version:
decision-support-analysis-v0.2

Do not introduce a public `baseline_strategy_version` field.

E. Feature/signal compatibility

features-v0.2 preserves v0.1 feature formulas and field meanings.

trend-baseline-v0.2 is only the compatibility port of the accepted
baseline scoring logic.

No strategy-family implementation exists in A8.

A8 must provide parity evidence on the original
M15/H1/H4 domain.

F. Risk v0.2

Risk geometry remains:

structure buffer = 0.25 ATR
minimum stop = 1.25 ATR
maximum stop = 3.0 ATR
TP1 = 2R
TP2 = 3R
TP3 = 4R

TradingStyle is explicit and independent from Timeframe.

Frozen horizons:

SCALPING   = 10800 seconds
DAY_TRADE  = 43200 seconds
SWING      = 432000 seconds
POSITION   = 2592000 seconds

Frozen v2 fields:

trading_style
holding_horizon_seconds
expires_at

`horizon_bars` is not the v2 authoritative horizon identity.

Canonical risk parity must be mechanically tested for:

M15 + SCALPING
H1 + DAY_TRADE
H4 + SWING

including exact `expires_at` parity for equivalent inputs.

G. Authoritative reference entry

A8C reuses the accepted server-owned:

app.reference_quotes.ReferenceQuoteService

The client never supplies an authoritative entry price.

candle.close is never fabricated as the reference entry.

Gemini/AI/chart-image extraction never supplies the authoritative entry.

When no usable ReferenceQuote exists, deterministic analysis remains
available while the risk scenario degrades to the v2 equivalent of:

UNAVAILABLE_NO_REFERENCE_ENTRY

No entry/SL/TP is fabricated.

H. Analysis v2 HTTP boundary

New route:

GET /api/v2/analysis/{symbol}

Inputs:

symbol
timeframe
trading_style

No strategy parameter in A8.

Implement as a new sibling route/service surface and register through
app/main.py.

Do not modify:

GET /api/v1/analysis/{symbol}

Do not modify the historical-guard-frozen:

services/engine/app/api/__init__.py
services/engine/app/api/market_data.py

I. Explicit non-scope

A8 does not implement:

- strategy families;
- AUTO routing;
- Scanner v2 expansion;
- Gemini v2 integration;
- History v2;
- backtest-v0.2;
- forward outcome tracking;
- Performance UI;
- frontend Style/expanded-TF controls;
- authentication/production hardening.

============================================================
4. ACCEPTED IMPLEMENTATION SLICES
============================================================

Record the accepted A8 execution sequence:

A8B — Expanded-Timeframe Foundation

Owns:

- app/trading_modes package foundation;
- package registration;
- expanded Timeframe / TradingStyle domain;
- v2 Binance acquisition orchestration;
- dynamic history-window requirement;
- features-v0.2;
- M15/H1/H4 feature parity tests;
- offline packaging/import regression.

Does not own risk-v0.2 or HTTP analysis v2.

A8C — Trading-Style Risk + Analysis v2

Owns:

- trend-baseline-v0.2 compatibility evaluator;
- risk-v0.2;
- TradingStyle horizon contract;
- canonical risk parity;
- accepted ReferenceQuote reuse;
- decision-support-analysis-v0.2;
- GET /api/v2/analysis/{symbol};
- v1 regression proof.

A8 is not DONE until A8B and A8C are separately implemented, reviewed,
and accepted.

============================================================
5. STATUS AFTER D111
============================================================

A0-A7 = DONE / ACCEPTED

A8 = ACTIVE

A8A = DONE / ACCEPTED

A8B = UNLOCKED / NEXT

A8C = LOCKED pending A8B acceptance

A9-A14 = LOCKED / FUTURE

DO NOT start A8B in this task.

============================================================
6. RESEARCH STATE
============================================================

Preserve exactly:

R2C = LOCKED / DO NOT RUN
Phase 12B = LOCKED / DO NOT RUN
2025 MODEL PERFORMANCE = UNCONSUMED
2026 EXTERNAL HOLDOUT = UNTOUCHED

No protected research artifact may be read, changed, regenerated, or
consumed.

============================================================
7. DOCS / STATUS
============================================================

Update only the minimum acceptance/status documents required.

Expected:

docs/A8_EXPANDED_TIMEFRAME_TRADING_STYLE_DESIGN.md
reviews/OPTION_A_A8A_DESIGN_REVIEW_CHECKLIST.md
docs/DECISIONS.md
docs/ROADMAP.md
CURRENT_PHASE.md

README.md only if its current status would directly contradict:

A8A = DONE / ACCEPTED
A8B = UNLOCKED / NEXT

Create:

prompts/OPTION_A_A8A_ACCEPTANCE_CLOSEOUT_PROMPT.md

Append:

D111 — A8A final acceptance / A8B unlocked

to docs/DECISIONS.md.

Do not rewrite D109 or D110 history.

============================================================
8. CHECKLIST CLOSEOUT
============================================================

Close the remaining external-review boxes in:

reviews/OPTION_A_A8A_DESIGN_REVIEW_CHECKLIST.md

Record:

- D109 design evidence;
- D110 hardening evidence;
- external final review PASS;
- accepted A8A head =
  e61aa38bbcab23bcf8eaf3727ed16a80789b6001;
- CI run 35562890238 green;
- no remaining P0/P1/P2 design blocker.

============================================================
9. FORBIDDEN CHANGES
============================================================

No runtime implementation.

No test change.

No pyproject change.

No frontend.

No migration.

No CI/workflow.

No research change.

No A8B implementation.

No A8C implementation.

No Binance request.

No Gemini request.

============================================================
10. MECHANICAL VALIDATION
============================================================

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

Do not run the full test suite.

The green D110 CI is the regression evidence for this docs-only closeout.

============================================================
11. COMMIT / PUSH
============================================================

Commit directly on the D110 head.

Suggested commit message:

docs: accept A8 technical design

Push to origin/main.

Do not amend D109/D110.
Do not repeatedly poll CI.

============================================================
12. FINAL REPORT
============================================================

Return:

- starting SHA;
- accepted A8A head;
- D111 closeout SHA;
- CI run and engine/web conclusions;
- changed files;
- D109 + D110 acceptance basis;
- zero runtime/test/pyproject/research/frontend diff;
- A8A = DONE / ACCEPTED;
- A8B = UNLOCKED / NEXT;
- A8C = LOCKED;
- A9-A14 = LOCKED / FUTURE;
- protected research state unchanged;
- Binance = 0;
- Gemini = 0.

End exactly:

"A8A Technical Design Freeze is DONE / ACCEPTED.
A8B Expanded-Timeframe Foundation is UNLOCKED / NEXT.
No A8B/A8C runtime implementation was started during this closeout."

============================================================
FOLLOW-UP CI RE-CHECK (applied before proceeding)
============================================================

First check of CI run 35562890238 for exact HEAD
e61aa38bbcab23bcf8eaf3727ed16a80789b6001: web = success, engine =
in_progress -> STOPPED, reported status only, no edits made.

Second check (same run, later): web = success, engine = success,
overall run conclusion = success -> proceeded with the closeout below.
