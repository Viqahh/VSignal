VSignal — D119 / A9A FINAL ACCEPTANCE CLOSEOUT

This is a docs/status-only acceptance closeout.

DO NOT implement A9B.
DO NOT implement A9C.

============================================================
1. HARD GATES
============================================================

Expected HEAD exactly:

1209040138471a167827059402bf871a7ef98628

Expected CI run:

35579943712

Before editing:

git status --short
git rev-parse HEAD

Require:

- clean working tree;
- exact HEAD above;
- CI run 35579943712 belongs to that exact SHA;
- engine = completed / success;
- web = completed / success;
- overall conclusion = success.

If CI is still running, failed, cancelled, or belongs to another SHA:

STOP.
Do not edit.
Do not commit.
Report status only.

Do not rerun tests or CI.

============================================================
2. ACCEPTANCE BASIS
============================================================

A9A technical design:

D117
f902456a60848ec97d9d60b3a2f6e5075dcc6fc5

A9A external-review hardening:

D118
1209040138471a167827059402bf871a7ef98628

Final external review:

PASS

P0 = 0
P1 = 0
P2 = 0

No remaining A9A design blocker.

============================================================
3. ACCEPTED A9A CONTRACT
============================================================

Record A9A as DONE / ACCEPTED.

Accepted A9A head:

1209040138471a167827059402bf871a7ef98628

The accepted design includes:

A. Architecture

A9 runtime will live in:

services/engine/app/multi_strategy/

A8 remains frozen:

features-v0.2
trend-baseline-v0.2
risk-v0.2
decision-support-analysis-v0.2
GET /api/v2/analysis/{symbol}

No A8 semantic mutation.

B. StrategyFamily

Exactly:

AUTO
TREND_FOLLOWING
MEAN_REVERSION
BREAKOUT
NEWS
SYSTEMATIC_QUANT

StrategyFamily remains independent from:

TradingStyle
Timeframe

No compatibility matrix.

C. Requested vs selected identity

Manual:

requested_strategy_family ==
selected_strategy_family

AUTO:

requested_strategy_family = AUTO
selected_strategy_family = one concrete family

selected_strategy_family never equals AUTO.

Manual NEWS unavailable still preserves:

requested = NEWS
selected = NEWS

with strategy status UNAVAILABLE and no fabricated decision.

D. Versions

trend-following-v0.1
mean-reversion-v0.1
breakout-v0.1
news-event-response-v0.1
systematic-quant-rules-v0.1
auto-router-v0.1
risk-v0.3
decision-support-analysis-v0.3

feature_version remains:

features-v0.2

No ML/probability/calibrated-confidence version exists.

E. Score / strength semantics

For scored feature-ready strategies:

signal_strength =
abs(strategy_score) * 100 // max_abs_strategy_score

Maxima:

TREND_FOLLOWING = 8
MEAN_REVERSION = 5
BREAKOUT = 6
SYSTEMATIC_QUANT = 6

NEWS is scoreless:

strategy_score = None
max_abs_strategy_score = None
signal_strength = None
confidence = None

Signal Strength is not probability.

F. BREAKOUT

Accepted symmetric scoring:

Bull:
primary = +3
volume confirmation = +1
ADX confirmation = +1
DI confirmation = +1
fully confirmed = +6

Bear:
primary = -3
volume confirmation = -1
ADX confirmation = -1
DI confirmation = -1
fully confirmed = -6

BUY >= +4
SELL <= -4

G. NEWS authoritative-provider boundary

Initial provider:

Alpha Vantage NEWS_SENTIMENT

Server-owned symbol mapping.

Gemini/LLM never creates authoritative event facts.

Provider sentiment is not direction authority.

Provider/key/rate-limit/parser/transport failure means NEWS unavailable,
not fabricated NO_TRADE.

H. NEWS temporal contract

NEWS_LOOKBACK_SECONDS = 21600

published_at means article publication timestamp only.

NEWS direction uses a server-owned post-publication market move:

reaction_anchor =
latest authoritative closed candle whose close_time <= published_at

news_reaction_return =
analysis_candle.close / reaction_anchor_close - 1

No raw return_1 substitution.

No future candle.

If no closed post-publication evidence:

NEWS_AWAITING_POST_PUBLICATION_CANDLE

If no required anchor history:

INSUFFICIENT_NEWS_REACTION_HISTORY

Directional confirmation requires:

volume_zscore20 >= 1.0

AND

abs(news_reaction_return) >= 0.5 * atr14_pct

Provider sentiment remains non-authoritative for BUY/SELL.

I. Deterministic news identity

Authoritative normalized article requires valid:

source
title
url
published_at

event_id is deterministic SHA-256 from the accepted canonical material.

Multiple eligible articles:

greatest published_at wins;
tie -> lexicographically smallest event_id.

Provider array order is not authoritative.

J. AUTO

Frozen priority:

NEWS
BREAKOUT
TREND_FOLLOWING
MEAN_REVERSION
SYSTEMATIC_QUANT

AUTO is deterministic.

No Gemini.
No win-rate lookup.
No A10/A11 performance input.
No cross-strategy raw-score comparison.

Select once.
Evaluate selected family once.

If selected family returns NO_TRADE:

AUTO returns that NO_TRADE.

Do not fall through.

NEWS-provider unavailable is the one pre-selection degradation:
record it and continue technical routing.

K. Routing audit

For AUTO:

router_version
selection_reason
news_status
news_degradation_reason

Manual strategy:

router_version = None
routing audit = None

No performance metric in routing audit.

L. Mechanical policy immutability

Future implementation must mechanically freeze:

strategy threshold/config objects
NEWS symbol mapping
StrategyFamily -> strategy_version registry
AUTO priority tuple
NEWS_LOOKBACK_SECONDS
strategy scoring thresholds

No mutable runtime policy object may silently change behavior under the
same version identity.

============================================================
4. ACCEPTED IMPLEMENTATION SPLIT
============================================================

A9B — Multi-Strategy Core + AUTO Router

Owns:

- app/multi_strategy package foundation;
- StrategyFamily;
- StrategyDecision;
- common input discipline;
- TREND_FOLLOWING compatibility wrapper/parity;
- MEAN_REVERSION;
- BREAKOUT;
- SYSTEMATIC_QUANT;
- deterministic AUTO router;
- routing audit;
- provider-neutral synthetic NewsRoutingContext;
- policy immutability;
- package registration;
- deterministic offline tests.

A9B does NOT implement Alpha Vantage.

A9C — NEWS + Risk/Analysis v3 Integration

Owns:

- normalized authoritative news items;
- deterministic event_id;
- candidate selection;
- post-publication reaction calculation;
- Alpha Vantage NEWS_SENTIMENT adapter;
- package-local news settings;
- NEWS strategy;
- real provider -> NewsRoutingContext adaptation;
- risk-v0.3;
- decision-support-analysis-v0.3;
- GET /api/v3/analysis/{symbol};
- server-side provider composition;
- v2 regression proof;
- controlled live-provider smoke before final concrete NEWS acceptance.

A9 is not DONE until A9B and A9C are separately implemented,
externally reviewed, and accepted.

============================================================
5. STATUS AFTER D119
============================================================

A0-A8 = DONE / ACCEPTED

A9 = ACTIVE

A9A = DONE / ACCEPTED

A9B = UNLOCKED / NEXT

A9C = LOCKED pending A9B acceptance

A10-A14 = LOCKED / FUTURE

DO NOT implement A9B in this closeout.

============================================================
6. PROTECTED RESEARCH
============================================================

Preserve exactly:

R2C = LOCKED / DO NOT RUN
Phase 12B = LOCKED / DO NOT RUN
2025 MODEL PERFORMANCE = UNCONSUMED
2026 EXTERNAL HOLDOUT = UNTOUCHED

No protected research artifact may be read, changed, regenerated,
reinterpreted, or consumed.

============================================================
7. DOCUMENTATION / STATUS
============================================================

Update minimum living acceptance/status documents:

docs/A9_MULTI_STRATEGY_AUTO_ROUTER_DESIGN.md
reviews/OPTION_A_A9A_DESIGN_REVIEW_CHECKLIST.md
docs/DECISIONS.md
docs/ROADMAP.md
CURRENT_PHASE.md

README.md only if necessary to remove a direct current-state
contradiction.

Create:

prompts/OPTION_A_A9A_ACCEPTANCE_CLOSEOUT_PROMPT.md

Append:

D119 — A9A final acceptance / A9B unlocked

to docs/DECISIONS.md.

Do not rewrite D117 or D118 history.

============================================================
8. REVIEW CHECKLIST CLOSEOUT
============================================================

Close the genuine external-review boxes in:

reviews/OPTION_A_A9A_DESIGN_REVIEW_CHECKLIST.md

Record:

- D117 design evidence;
- D118 hardening evidence;
- final external review PASS;
- P0=0 / P1=0 / P2=0;
- accepted A9A head =
  1209040138471a167827059402bf871a7ef98628;
- CI run 35579943712 green;
- A9A accepted;
- A9B unlocked.

============================================================
9. FORBIDDEN
============================================================

No runtime code.
No tests.
No pyproject change.
No provider code.
No migration.
No frontend.
No CI/workflow.
No research change.
No A9B implementation.
No A9C implementation.

Binance = 0
Alpha Vantage = 0
Gemini = 0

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

Do not run tests.

The green D118 CI is the executable regression evidence.

============================================================
11. COMMIT / PUSH
============================================================

Suggested commit:

docs: accept A9 multi-strategy design

Push to origin/main.

Do not amend D117/D118.
Do not repeatedly poll CI.

============================================================
12. FINAL REPORT
============================================================

Return:

- starting SHA;
- accepted A9A head;
- D119 closeout SHA;
- CI run 35579943712 engine/web conclusions;
- changed files;
- D117 + D118 acceptance basis;
- final P0/P1/P2 result;
- zero runtime/test/pyproject/research/frontend diff;
- A9A = DONE / ACCEPTED;
- A9B = UNLOCKED / NEXT;
- A9C = LOCKED;
- A10-A14 = LOCKED / FUTURE;
- protected research unchanged;
- Binance = 0;
- Alpha Vantage = 0;
- Gemini = 0.

End exactly:

"A9A Multi-Strategy + Deterministic AUTO Technical Design Freeze is
DONE / ACCEPTED.
A9B Multi-Strategy Core + AUTO Router is UNLOCKED / NEXT.
No A9B/A9C runtime implementation was started during this closeout."
