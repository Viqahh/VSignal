VSignal — D124 / A9C EXTERNAL-REVIEW CLOCK HARDENING

This is a SMALL targeted runtime hardening pass.

DO NOT run the live Alpha Vantage smoke yet.
DO NOT accept A9C.
DO NOT start A10.

============================================================
1. HARD START GATE
============================================================

Expected HEAD exactly:

a7b1a3fead42059405d708f4a943f9a6b29982ea

Expected CI run:

35598924261

Before editing:

git status --short
git rev-parse HEAD

Require:

- clean tree;
- exact HEAD above;
- CI run 35598924261 belongs to that SHA;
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
2. EXTERNAL REVIEW RESULT
============================================================

D123 external implementation review:

P0 = 0
P1 = 1
P2 = 0

Everything reviewed outside the finding below remains unchanged.

The one P1 finding is:

The v3 HTTP orchestration intentionally freezes one injected
`reference_time`, but the concrete Alpha Vantage adapter creates
`NewsEvent.fetched_at` with a second wall-clock call:

datetime.now(tz=UTC)

inside `_normalize_item()`.

This makes normalized NEWS evidence non-deterministic under an injected
clock and violates A9C's single-request-clock discipline.

============================================================
3. EXACT REQUIRED FIX
============================================================

Modify only:

services/engine/app/multi_strategy/news_provider.py

in executable scope.

The provider must use the already-supplied:

reference_time

as the authoritative `fetched_at` timestamp for every normalized event
from that provider fetch.

Do NOT call a second wall clock.

Preferred shape:

- capture/use the canonical request `reference_time` once;
- pass it explicitly into `_normalize_item(...)`;
- construct every `NewsEvent` from that response with:

fetched_at=reference_time

Do not introduce another clock dependency.

After the fix there must be NO:

datetime.now(...)

inside:

app/multi_strategy/news_provider.py

The provider request time window remains based on the same
`reference_time`.

============================================================
4. WHY THIS IS LOAD-BEARING
============================================================

`NewsEvent.fetched_at` is authoritative returned metadata.

It can be surfaced through:

NewsEvaluation
-> NewsEvidence
-> StrategyAnalysisV3
-> DecisionSupportAnalysisV3

Therefore two executions with:

- the same injected reference_time;
- the same Alpha Vantage response;
- the same market data;

must not differ merely because the host wall clock advanced.

This fix changes no strategy policy.

It changes no event identity because fetched_at is intentionally excluded
from event_id.

============================================================
5. PRESERVE EVENT-ID CONTRACT
============================================================

Do NOT change:

event_id =
SHA-256(
  "alpha-vantage-news-v0.1\n"
  + canonical_symbol + "\n"
  + trimmed_provider_url + "\n"
  + canonical published_at
)

`fetched_at` remains excluded from event identity.

Do not change URL/published_at canonicalization.

Do not change duplicate identity semantics.

============================================================
6. REQUIRED REGRESSION TESTS
============================================================

Modify only the relevant new A9C provider test:

services/engine/tests/multi_strategy/test_news_provider.py

Add a regression proving:

1. With:

REFERENCE_TIME =
2024-06-01T12:00:00+00:00

a valid normalized provider event has exactly:

event.fetched_at == REFERENCE_TIME

2. Repeating the same provider response with the same reference_time
produces the same complete normalized NewsEvent payload, not merely the
same event_id.

For example compare:

event.model_dump()

between two independent fetches.

3. Reverse-order duplicate-provider input remains deterministic for the
FULL chosen event payload, including fetched_at.

The existing duplicate test currently proves only the lexical winner;
harden it or add a dedicated test so the entire selected event is stable.

4. A source-level or behavioral regression must prove
`news_provider.py` has no independent `datetime.now()` wall-clock call.

Prefer behavioral proof plus a narrowly-scoped source assertion only if
consistent with existing project testing style.

Do not use sleeps or real time.

============================================================
7. NO OTHER RUNTIME CHANGE
============================================================

Do NOT modify:

services/engine/app/multi_strategy/news.py
services/engine/app/multi_strategy/settings.py
services/engine/app/multi_strategy/risk.py
services/engine/app/multi_strategy/analysis.py

Do NOT modify accepted A9B:

services/engine/app/multi_strategy/__init__.py
services/engine/app/multi_strategy/domain.py
services/engine/app/multi_strategy/models.py
services/engine/app/multi_strategy/errors.py
services/engine/app/multi_strategy/strategies.py
services/engine/app/multi_strategy/router.py

Do NOT modify:

services/engine/app/api/analysis_v3.py
services/engine/app/api/analysis_v3_service.py
services/engine/app/main.py

unless an actual compile/import issue caused strictly by this fix makes
it unavoidable.

Expected executable/test diff is ONLY:

services/engine/app/multi_strategy/news_provider.py
services/engine/tests/multi_strategy/test_news_provider.py

plus narrow docs/review/prompt/status evidence.

============================================================
8. PRESERVE ALL ACCEPTED A9C SEMANTICS
============================================================

Do not change:

NEWS_LOOKBACK_SECONDS

NEWS_SYMBOL_MAP

Alpha Vantage query parameters

provider degradation codes

event selection

post-publication reaction calculation

NEWS direction thresholds

NEWS scoreless semantics

NewsRoutingContext

AUTO routing

risk-v0.3

analysis-v0.3

API v3

ReferenceQuote behavior

v2 behavior

============================================================
9. DOCUMENTATION / REVIEW EVIDENCE
============================================================

Update:

docs/A9C_NEWS_RISK_ANALYSIS_V3.md

Record that D124 closes the single-clock external-review finding:

- one request reference_time;
- Alpha Vantage NewsEvent.fetched_at now equals that reference_time;
- no independent provider wall clock;
- no event-id or strategy semantic change.

Update:

reviews/OPTION_A_A9C_REVIEW_CHECKLIST.md

Append a D124 hardening section recording:

D123 external review:
P0 = 0
P1 = 1
P2 = 0

Finding:

provider-level NewsEvent.fetched_at used datetime.now() instead of the
injected request reference_time.

Closure evidence:

- provider now propagates reference_time into fetched_at;
- repeated normalized response is fully deterministic;
- reverse duplicate response order produces identical complete selected
  event;
- no independent wall-clock call remains.

Keep genuine final external-review and live-smoke acceptance boxes
unchecked.

Append:

D124 — A9C external-review single-clock hardening

to:

docs/DECISIONS.md

Create:

prompts/OPTION_A_A9C_EXTERNAL_REVIEW_HARDENING_PROMPT.md

Save this prompt verbatim.

Update CURRENT_PHASE.md / docs/ROADMAP.md only minimally if necessary to
record D124.

README.md only if a direct contradiction exists.

============================================================
10. STATUS AFTER D124
============================================================

A0-A8 = DONE / ACCEPTED

A9 = ACTIVE / NOT COMPLETE

A9A = DONE / ACCEPTED
A9B = DONE / ACCEPTED
A9C = REVIEW_PENDING

A10-A14 = LOCKED / FUTURE

LIVE_ALPHA_VANTAGE_SMOKE =
PENDING_ACCEPTANCE_GATE

Do NOT accept A9C.
Do NOT mark A9 DONE.
Do NOT unlock A10.

============================================================
11. VALIDATION
============================================================

From services/engine:

ruff check \
  app/multi_strategy/news_provider.py \
  tests/multi_strategy/test_news_provider.py

pytest -q \
  tests/multi_strategy/test_news_provider.py \
  tests/multi_strategy/test_news.py \
  tests/multi_strategy/test_analysis_v3.py \
  tests/api/test_analysis_v3.py

Then run the full engine suite ONCE:

pytest -q

Do not run any live provider call.

Then repo root:

git diff --check
git diff --name-only
git status --short

============================================================
12. MECHANICAL DIFF PROOF
============================================================

Against:

a7b1a3fead42059405d708f4a943f9a6b29982ea

prove zero diff under:

services/engine/app/multi_strategy/news.py
services/engine/app/multi_strategy/settings.py
services/engine/app/multi_strategy/risk.py
services/engine/app/multi_strategy/analysis.py

services/engine/app/multi_strategy/__init__.py
services/engine/app/multi_strategy/domain.py
services/engine/app/multi_strategy/models.py
services/engine/app/multi_strategy/errors.py
services/engine/app/multi_strategy/strategies.py
services/engine/app/multi_strategy/router.py

services/engine/app/api/
except NO changes are expected there

services/engine/app/trading_modes/
services/engine/app/market_data/
services/engine/app/features/
services/engine/app/signals/
services/engine/app/risk/
services/engine/app/reference_quotes/
services/engine/app/analysis/
services/engine/app/backtest/
services/engine/app/persistence/

services/engine/app/main.py
services/engine/app/config.py
services/engine/app/__init__.py

services/engine/pyproject.toml
services/engine/research/
services/engine/alembic/
apps/web/
.github/

============================================================
13. NETWORK
============================================================

Binance live = 0
Alpha Vantage live = 0
Gemini = 0

Do NOT perform the controlled live Alpha Vantage smoke yet.

============================================================
14. COMMIT / PUSH
============================================================

Suggested commit:

fix: make A9C news fetch timestamp deterministic

Push to origin/main.

Do not amend D123.

After push inspect CI at most once.

Do not repeatedly poll.

============================================================
15. FINAL REPORT
============================================================

Return:

- starting SHA;
- new SHA;
- changed files;
- exact P1 finding closure;
- new fetched_at semantics;
- proof no independent datetime.now remains;
- repeated-provider-response determinism result;
- reverse-order duplicate full-event determinism result;
- event_id unchanged;
- focused tests;
- full engine pytest result;
- ruff result;
- zero unrelated runtime diff;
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

"A9C external-review single-clock hardening is implemented and ready for
final implementation review.
A9C is not yet accepted.
The controlled live Alpha Vantage smoke has not been run.
A9 is not yet complete.
A10 has not started."
