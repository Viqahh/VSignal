VSignal — D125 / A9C CONTROLLED LIVE ALPHA VANTAGE ACCEPTANCE SMOKE

This is a CONTROLLED ONE-REQUEST live-provider acceptance check.

This task is NOT A9C final acceptance.
This task does NOT start A10.

Maximum real Alpha Vantage HTTP requests in this task:

EXACTLY ONE.

No retry.

============================================================
1. HARD START GATE
============================================================

Expected HEAD exactly:

69d35466575ec6f7ac169f4bb7fd233ccf06a404

Expected CI run:

35616914091

Before doing anything:

git status --short
git rev-parse HEAD

Require:

- clean working tree;
- exact HEAD above;
- CI run 35616914091 belongs to that exact SHA;
- engine = completed / success;
- web = completed / success;
- overall conclusion = success.

If CI is still running, failed, cancelled, or belongs to another SHA:

STOP.

Do not call Alpha Vantage.
Do not edit.
Do not commit.
Report status only.

============================================================
2. ACCEPTANCE STATE
============================================================

D123 implemented A9C.

D124 closed the sole implementation-review finding.

Final implementation review result:

PASS

P0 = 0
P1 = 0
P2 = 0

A9C remains:

REVIEW_PENDING

The remaining concrete-provider acceptance gate is:

ONE controlled live Alpha Vantage NEWS_SENTIMENT smoke.

============================================================
3. API KEY SAFETY GATE
============================================================

From:

services/engine/

load the existing package-local:

NewsSettings

Require:

alpha_vantage_api_key is configured and non-empty.

Require the real acceptance endpoint exactly:

https://www.alphavantage.co/query

If:

- API key is missing;
- API key is blank;
- base URL is not exactly the official endpoint above;

STOP before any HTTP request.

Do NOT print:

- the API key;
- NewsSettings repr;
- environment variables;
- request URL containing the apikey query parameter.

Do NOT ask the user to paste the key into chat.

============================================================
4. EXACT LIVE SMOKE SCOPE
============================================================

Use:

symbol = BTCUSDT

Use exactly ONE:

reference_time = datetime.now(tz=UTC)

Create:

AlphaVantageNewsProvider(
    official_base_url,
    configured_api_key,
)

Wrap it with:

NewsService(provider)

Call exactly once:

result = service.fetch(
    symbol="BTCUSDT",
    reference_time=reference_time,
)

That single `service.fetch()` call is the ONLY permitted real Alpha
Vantage request in D125.

Then close the provider.

Do NOT:

- call provider.fetch_news() separately;
- call service.fetch() again;
- curl Alpha Vantage;
- call the v3 HTTP endpoint;
- call Binance;
- call ReferenceQuote;
- call Gemini;
- retry on failure.

============================================================
5. RECOMMENDED ONE-SHOT SCRIPT
============================================================

Run a one-off Python process from services/engine.

Use the existing application classes only.

Equivalent logic:

from datetime import UTC, datetime
import sys

from app.multi_strategy.news import (
    ALPHA_VANTAGE_NEWS_SENTIMENT,
    NewsRoutingStatus,
    NewsService,
    select_fresh_event,
)
from app.multi_strategy.news_provider import AlphaVantageNewsProvider
from app.multi_strategy.settings import NewsSettings

settings = NewsSettings()

if not settings.alpha_vantage_api_key:
    print("LIVE_ALPHA_VANTAGE_SMOKE=BLOCKED_NO_API_KEY")
    sys.exit(2)

if settings.alpha_vantage_base_url != "https://www.alphavantage.co/query":
    print("LIVE_ALPHA_VANTAGE_SMOKE=BLOCKED_NON_OFFICIAL_BASE_URL")
    sys.exit(2)

reference_time = datetime.now(tz=UTC)

provider = AlphaVantageNewsProvider(
    settings.alpha_vantage_base_url,
    settings.alpha_vantage_api_key,
)

try:
    service = NewsService(provider)
    result = service.fetch(
        symbol="BTCUSDT",
        reference_time=reference_time,
    )
finally:
    provider.close()

print("reference_time=" + reference_time.isoformat())
print("status=" + result.status.value)
print("event_count=" + str(len(result.events)))

if result.status is not NewsRoutingStatus.AVAILABLE:
    print("degradation_reason=" + str(result.degradation_reason))
    print("LIVE_ALPHA_VANTAGE_SMOKE=FAIL")
    sys.exit(3)

for event in result.events:
    assert event.symbol == "BTCUSDT"
    assert event.provider == ALPHA_VANTAGE_NEWS_SENTIMENT
    assert event.fetched_at == reference_time
    assert event.event_id
    assert event.source.strip()
    assert event.title.strip()

selected = select_fresh_event(
    result.events,
    symbol="BTCUSDT",
    reference_time=reference_time,
)

if selected is None:
    print("fresh_selected_event=NONE")
else:
    print("fresh_selected_event_id=" + selected.event_id)
    print("fresh_selected_published_at=" + selected.published_at.isoformat())
    print("fresh_selected_source=" + selected.source)

print("LIVE_ALPHA_VANTAGE_SMOKE=PASS")

Do not print the raw provider response.

Do not print the API key.

============================================================
6. PASS CRITERIA
============================================================

The live smoke PASSES only if:

result.status == AVAILABLE

This is true whether:

event_count > 0

or:

event_count == 0

because a valid live provider response with an empty `feed` is an
accepted AVAILABLE provider result.

When events are present, also require every normalized event to satisfy:

symbol == BTCUSDT

provider == ALPHA_VANTAGE_NEWS_SENTIMENT

fetched_at == the single smoke reference_time

valid deterministic event_id

non-empty source

non-empty title

Do NOT require a BUY/SELL NEWS signal.

Do NOT require a fresh selected event.

This smoke validates the concrete provider integration, not market
conditions or strategy profitability.

============================================================
7. FAILURE SEMANTICS
============================================================

If the one request produces:

NEWS_PROVIDER_RATE_LIMITED
NEWS_PROVIDER_UNAVAILABLE
NEWS_PROVIDER_INVALID_RESPONSE

or any other UNAVAILABLE result:

LIVE_ALPHA_VANTAGE_SMOKE = FAIL

STOP.

Do NOT retry.

Do NOT consume another API request.

Do NOT mark provider acceptance.

Report only the stable degradation reason.

We can retry in a later separately authorized task/day if necessary.

============================================================
8. AFTER A SUCCESSFUL SMOKE ONLY
============================================================

Only if:

LIVE_ALPHA_VANTAGE_SMOKE=PASS

make docs/evidence changes.

No runtime or test change.

Update:

docs/A9C_NEWS_RISK_ANALYSIS_V3.md

Record a D125 controlled-live-provider evidence section containing only:

- date/time UTC;
- symbol BTCUSDT;
- official Alpha Vantage endpoint identity;
- function NEWS_SENTIMENT;
- one request exactly;
- status AVAILABLE;
- event count;
- selected event_id/published_at/source if one fresh event exists;
- fetched_at == reference_time verification;
- raw response not retained;
- API key not logged;
- no retry;
- Binance live = 0;
- Gemini = 0.

Do not store:
- API key;
- raw provider payload;
- full request URL containing apikey;
- environment dump.

Update:

reviews/OPTION_A_A9C_REVIEW_CHECKLIST.md

Close ONLY the controlled live Alpha Vantage provider smoke evidence box.

Record:

D123 implementation
D124 hardening
final implementation review PASS
P0=0 / P1=0 / P2=0
D125 controlled live provider smoke PASS

Keep final A9C/A9 acceptance boxes unchecked.

Append:

D125 — A9C controlled live Alpha Vantage provider smoke

to:

docs/DECISIONS.md

Create:

prompts/OPTION_A_A9C_LIVE_PROVIDER_SMOKE_PROMPT.md

Save this prompt verbatim.

Update CURRENT_PHASE.md / docs/ROADMAP.md minimally:

A9C = REVIEW_PENDING
LIVE_ALPHA_VANTAGE_SMOKE = PASSED

Do NOT mark A9C accepted.
Do NOT mark A9 DONE.
Do NOT unlock A10.

README.md only if a direct contradiction exists.

============================================================
9. IF THE SMOKE FAILS
============================================================

If the real provider result is not AVAILABLE:

DO NOT edit documentation.

DO NOT commit.

Return only:

- starting SHA;
- D124 CI green confirmation;
- reference_time;
- status;
- stable degradation_reason;
- request count = 1;
- no retry performed;
- API key not exposed;
- Binance live = 0;
- Gemini = 0;
- A9C remains REVIEW_PENDING;
- LIVE_ALPHA_VANTAGE_SMOKE = FAILED;
- A10 remains LOCKED.

============================================================
10. SUCCESSFUL-SMOKE MECHANICAL VALIDATION
============================================================

If and only if the smoke passed and docs were updated:

git diff --check
git diff --name-only
git status --short

Prove ZERO executable/test/config diff under:

services/engine/app/
services/engine/tests/
services/engine/pyproject.toml
services/engine/research/
services/engine/alembic/
apps/web/
.github/

D125 after a successful smoke is evidence/docs only.

Do NOT rerun pytest.
Do NOT rerun CI locally.

D124 green CI is the executable regression evidence.

============================================================
11. NETWORK ACCOUNTING
============================================================

D125:

Alpha Vantage live calls = EXACTLY 1

Binance live calls = 0

Gemini calls = 0

No other external provider call.

============================================================
12. COMMIT / PUSH ON SUCCESS ONLY
============================================================

If the smoke passed:

Suggested commit:

docs: record A9C Alpha Vantage live smoke

Push to origin/main.

Do not amend D123 or D124.

After push inspect CI at most once.

Do not repeatedly poll.

If the smoke failed:

NO COMMIT.

============================================================
13. FINAL SUCCESS REPORT
============================================================

If PASS, return:

- starting SHA;
- D124 CI run status;
- live smoke reference_time UTC;
- symbol;
- endpoint/function;
- live request count;
- result.status;
- event_count;
- selected fresh event sanitized identity if any;
- fetched_at/reference_time equality proof;
- confirmation API key was never printed/stored;
- confirmation raw payload was not retained;
- confirmation no retry;
- changed docs/evidence files;
- D125 commit SHA;
- zero executable/test/config diff;
- Binance live = 0;
- Alpha Vantage live = 1;
- Gemini = 0;
- LIVE_ALPHA_VANTAGE_SMOKE = PASSED;
- A9C = REVIEW_PENDING;
- A9 = ACTIVE / NOT COMPLETE;
- A10 = LOCKED;
- pushed CI status after one check.

End exactly:

"A9C controlled live Alpha Vantage NEWS_SENTIMENT smoke PASSED.
Exactly one Alpha Vantage live request was performed.
A9C remains REVIEW_PENDING pending final acceptance closeout.
A9 is not yet complete.
A10 has not started."
