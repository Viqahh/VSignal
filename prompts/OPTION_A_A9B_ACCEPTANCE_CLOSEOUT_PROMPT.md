VSignal — D122 / A9B FINAL ACCEPTANCE CLOSEOUT

This is a docs/status-only acceptance closeout.

DO NOT implement A9C.

============================================================
1. HARD GATES
============================================================

Expected HEAD exactly:

c84620a95ac63f90bf19fb2e9953c7371efc701c

Expected CI run:

35586234913

Before editing:

git status --short
git rev-parse HEAD

Require:

- clean working tree;
- exact HEAD above;
- CI run 35586234913 belongs to that exact SHA;
- engine = completed / success;
- web = completed / success;
- overall conclusion = success.

If any condition fails:

STOP.
Do not edit.
Do not commit.
Report status only.

Do not rerun tests or CI.

============================================================
2. ACCEPTANCE BASIS
============================================================

A9A design:

D117 — technical design freeze
D118 — external-review hardening
D119 — A9A acceptance

A9B implementation:

D120
c8407a83e7c42897096248ee61ca0c2b79369b8d

A9B external-review docs hardening:

D121
c84620a95ac63f90bf19fb2e9953c7371efc701c

Final external review:

PASS

P0 = 0
P1 = 0
P2 = 0

No remaining A9B implementation/documentation blocker.

============================================================
3. ACCEPT A9B
============================================================

Record:

A9B — Multi-Strategy Core + Deterministic AUTO Router
= DONE / ACCEPTED

Accepted A9B implementation lineage:

D120 runtime implementation
D121 documentation-state hardening

The accepted current head is:

c84620a95ac63f90bf19fb2e9953c7371efc701c

Runtime semantics remain those from D120.

============================================================
4. ACCEPTED STRATEGY DOMAIN
============================================================

StrategyFamily exactly:

AUTO
TREND_FOLLOWING
MEAN_REVERSION
BREAKOUT
NEWS
SYSTEMATIC_QUANT

No compatibility matrix with:

TradingStyle
Timeframe

AUTO remains routing provenance, not a concrete evaluator.

============================================================
5. ACCEPTED VERSION IDENTITIES
============================================================

TREND_FOLLOWING =
trend-following-v0.1

MEAN_REVERSION =
mean-reversion-v0.1

BREAKOUT =
breakout-v0.1

NEWS =
news-event-response-v0.1

SYSTEMATIC_QUANT =
systematic-quant-rules-v0.1

AUTO_ROUTER =
auto-router-v0.1

Feature identity remains:

features-v0.2

The concrete StrategyFamily -> strategy_version registry is
mechanically immutable.

============================================================
6. ACCEPTED STRATEGYDECISION CONTRACT
============================================================

Accepted StrategyDecision:

- immutable;
- never uses AUTO as concrete strategy_family;
- strategy_version must match selected concrete family;
- feature_version = features-v0.2;
- confidence = None;
- Signal Strength is not probability.

Scored technical families:

TREND_FOLLOWING max score = 8
MEAN_REVERSION max score = 5
BREAKOUT max score = 6
SYSTEMATIC_QUANT max score = 6

For scored evaluations:

signal_strength =
abs(strategy_score) * 100 // max_abs_strategy_score

NEWS remains scoreless in the common contract:

strategy_score = None
max_abs_strategy_score = None
signal_strength = None
confidence = None

A9B does NOT implement NEWS evaluation.

============================================================
7. ACCEPTED TECHNICAL STRATEGIES
============================================================

TREND_FOLLOWING:

- compatibility wrapper around accepted evaluate_signal_v2;
- does not duplicate or retune trend-baseline-v0.2;
- exact wrapper parity proven across all seven v2 timeframes.

MEAN_REVERSION:

- ADX regime gate < 20;
- exact frozen BB / RSI / EMA contribution rules;
- max abs score 5;
- BUY >= +4;
- SELL <= -4.

BREAKOUT:

- symmetric directional scoring;
- fully-confirmed bull = +6;
- fully-confirmed bear = -6;
- BUY >= +4;
- SELL <= -4.

SYSTEMATIC_QUANT:

- deterministic six-factor rules only;
- max abs score 6;
- BUY >= +4;
- SELL <= -4;
- no ML;
- no XGBoost;
- no sklearn inference;
- no research artifact.

============================================================
8. ACCEPTED AUTO ROUTER
============================================================

Accepted immutable priority:

NEWS
BREAKOUT
TREND_FOLLOWING
MEAN_REVERSION
SYSTEMATIC_QUANT

AUTO is deterministic family selection only.

No:
- score comparison;
- win-rate lookup;
- performance optimization;
- Gemini;
- ML;
- A10/A11 data.

Accepted behavior:

select exactly one family once.

Do not fall through after the selected evaluator later returns NO_TRADE.

NEWS-provider degradation is the only pre-selection skip case.

============================================================
9. ACCEPTED NEWSROUTINGCONTEXT BOUNDARY
============================================================

A9B contains only provider-neutral:

NewsRoutingStatus
NewsRoutingContext

Statuses:

AVAILABLE
UNAVAILABLE

A9B contains no:

- Alpha Vantage HTTP;
- provider parsing;
- API key;
- news article model;
- event_id;
- publication-time parsing;
- post-publication reaction calculation;
- NEWS evaluator.

Those remain A9C scope.

============================================================
10. ACCEPTED ROUTING AUDIT
============================================================

Accepted AUTO audit identity:

router_version
selection_reason
news_status
news_degradation_reason

router_version:

auto-router-v0.1

Manual technical evaluation has no AUTO routing audit.

No performance metrics participate in routing.

============================================================
11. ACCEPTED POLICY IMMUTABILITY
============================================================

Mechanically accepted immutable behavior includes:

- frozen strategy configs;
- MappingProxyType strategy-version registry;
- MappingProxyType score-scale registry;
- tuple AUTO priority;
- frozen StrategyDecision;
- frozen NewsRoutingContext;
- frozen RoutingAudit;
- frozen AutoRoutingDecision.

Behavior cannot silently change under the same version identity through
runtime mutation.

============================================================
12. ACCEPTED PACKAGING
============================================================

Accepted flat package:

services/engine/app/multi_strategy/

__init__.py
domain.py
models.py
errors.py
strategies.py
router.py

pyproject.toml contains exactly the additional package registration:

app.multi_strategy

No dependency change.
No project-version change.
No nested package.

Installed import regression passed outside the source tree with
PYTHONPATH removed.

============================================================
13. ACCEPTED TEST EVIDENCE
============================================================

Record D120 local evidence:

ruff check app/multi_strategy tests/multi_strategy
= PASS

pytest -q tests/multi_strategy
= 154 passed

accepted A8/strategy regression:

pytest -q \
  tests/signals \
  tests/trading_modes \
  tests/api/test_analysis_v2.py

= 355 passed

full engine:

pytest -q
= 2249 passed, 151 skipped, 0 failed

Record D120 pushed CI:

35585064533
= engine success / web success

Record D121 pushed CI:

35586234913
= engine success / web success

Do not rerun tests in D122.

============================================================
14. A9C UNLOCK
============================================================

After accepting A9B:

A9C — NEWS + Risk/Analysis v3 Integration
= UNLOCKED / NEXT

A9C is still NOT implemented.

A9 remains ACTIVE and NOT complete.

A9 becomes DONE only after A9C is separately implemented, reviewed,
hardened if necessary, and accepted.

============================================================
15. A9C SCOPE REMINDER
============================================================

A9C owns future work for:

- normalized authoritative news event model;
- deterministic event_id;
- deterministic candidate selection;
- Alpha Vantage NEWS_SENTIMENT adapter;
- package-local news settings;
- post-publication reaction calculation;
- NEWS evaluator;
- provider -> NewsRoutingContext adaptation;
- risk-v0.3;
- RiskDecisionV3;
- decision-support-analysis-v0.3;
- GET /api/v3/analysis/{symbol};
- ReferenceQuote composition;
- v2 coexistence/regression;
- controlled real Alpha Vantage smoke before concrete-provider
  acceptance.

Do NOT implement any of that in D122.

============================================================
16. STATUS AFTER D122
============================================================

A0-A8 = DONE / ACCEPTED

A9 = ACTIVE

A9A = DONE / ACCEPTED
A9B = DONE / ACCEPTED
A9C = UNLOCKED / NEXT

A10-A14 = LOCKED / FUTURE

Do NOT mark A9 DONE.

============================================================
17. PROTECTED RESEARCH
============================================================

Preserve exactly:

R2C = LOCKED / DO NOT RUN
Phase 12B = LOCKED / DO NOT RUN
2025 MODEL PERFORMANCE = UNCONSUMED
2026 EXTERNAL HOLDOUT = UNTOUCHED

No protected research artifact may be read or modified.

============================================================
18. DOCS / STATUS ONLY
============================================================

Update minimum living acceptance/status documentation:

docs/A9B_MULTI_STRATEGY_CORE_AUTO_ROUTER.md
reviews/OPTION_A_A9B_REVIEW_CHECKLIST.md
docs/DECISIONS.md
docs/ROADMAP.md
CURRENT_PHASE.md
README.md

Create:

prompts/OPTION_A_A9B_ACCEPTANCE_CLOSEOUT_PROMPT.md

Append:

D122 — A9B final acceptance / A9C unlocked

to:

docs/DECISIONS.md

Do not rewrite D117-D121 history.

============================================================
19. REVIEW CHECKLIST CLOSEOUT
============================================================

Close genuine final external-review boxes.

Record:

- D120 implementation evidence;
- D121 documentation hardening;
- final review PASS;
- P0=0 / P1=0 / P2=0;
- accepted current head =
  c84620a95ac63f90bf19fb2e9953c7371efc701c;
- D120 CI 35585064533 green;
- D121 CI 35586234913 green;
- A9B accepted;
- A9C unlocked.

============================================================
20. FORBIDDEN
============================================================

No runtime code.
No test changes.
No pyproject changes.
No API.
No provider implementation.
No migration.
No frontend.
No workflow/CI changes.
No research changes.
No A9C implementation.

Binance = 0
Alpha Vantage = 0
Gemini = 0

============================================================
21. MECHANICAL VALIDATION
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

The green D120/D121 CI runs are the executable regression evidence.

============================================================
22. COMMIT / PUSH
============================================================

Suggested commit:

docs: accept A9B multi-strategy core

Push to origin/main.

Do not amend D120/D121.
Do not repeatedly poll CI.

============================================================
23. FINAL REPORT
============================================================

Return:

- starting SHA;
- accepted A9B head;
- D122 closeout SHA;
- D120 CI status;
- D121 CI status;
- changed files;
- D120 + D121 acceptance basis;
- final P0/P1/P2;
- zero runtime/test/pyproject/research/frontend diff;
- A9B = DONE / ACCEPTED;
- A9C = UNLOCKED / NEXT;
- A9 = ACTIVE / NOT COMPLETE;
- A10-A14 locked;
- protected research unchanged;
- Binance = 0;
- Alpha Vantage = 0;
- Gemini = 0.

End exactly:

"A9B Multi-Strategy Core + Deterministic AUTO Router is DONE / ACCEPTED.
A9C NEWS + Risk/Analysis v3 Integration is UNLOCKED / NEXT.
A9 is still ACTIVE and not yet complete.
No A9C runtime implementation was started during this closeout."
