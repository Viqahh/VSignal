VSignal — D126 / A9C POST-SMOKE DOCUMENTATION CONSISTENCY HARDENING

This is a SMALL documentation/source-docstring consistency task.

NO live provider request.
DO NOT accept A9C yet.
DO NOT start A10.

============================================================
1. HARD START GATE
============================================================

Expected HEAD exactly:

d305824a255ca329047cda646c16a19e653de25b

Expected CI run:

35622844193

Before editing:

git status --short
git rev-parse HEAD

Require:

- clean working tree;
- exact HEAD above;
- CI run 35622844193 belongs to that SHA;
- engine = completed / success;
- web = completed / success;
- overall conclusion = success.

If any condition fails:

STOP.
Do not edit.
Do not commit.
Do not call any provider.
Report status only.

============================================================
2. REVIEW RESULT
============================================================

D123 implementation + D124 hardening:

final implementation review PASS
P0=0 / P1=0 / P2=0

D125 controlled live Alpha Vantage smoke:

PASS

Exactly one live Alpha Vantage request was performed.

No additional live provider request is authorized.

Post-D125 documentation review found:

P0 = 0
P1 = 0
P2 = 2

Both findings are documentation/current-state consistency only.

============================================================
3. P2-1 — STALE APP.MAIN MODULE DOCSTRING
============================================================

Current:

services/engine/app/main.py

still says:

"The required controlled live Alpha Vantage smoke remains
pending the A9C acceptance gate."

That became false after D125.

Update ONLY the opening module docstring.

It must say in substance:

- D123 implemented A9C;
- D124 closed the single-clock finding;
- D125 controlled live Alpha Vantage NEWS_SENTIMENT smoke PASSED;
- exactly one real Alpha Vantage request was used;
- A9C remains REVIEW_PENDING pending final acceptance;
- A9 is still ACTIVE / not complete;
- A10 remains locked.

Do not change any executable statement.

The diff in app/main.py must remain entirely above:

from __future__ import annotations

No import/router/version/runtime change.

============================================================
4. P2-2 — API KEY RETENTION WORDING
============================================================

The D125 evidence currently uses wording equivalent to:

"API key was never stored"
or
"API key was not retained anywhere."

That is too absolute.

The real security claim is:

- API key was configured locally through the accepted secret
  configuration boundary;
- its VALUE was never printed;
- its VALUE was never included in logs/evidence;
- it was never committed to the repository;
- it was never written into tracked documentation;
- no environment dump was produced;
- no apikey-bearing request URL was retained;
- raw Alpha Vantage payload was not retained.

The task must NOT claim that the key literally existed nowhere or was
never stored locally.

Update this wording wherever it appears as current D125 evidence in:

docs/A9C_NEWS_RISK_ANALYSIS_V3.md
reviews/OPTION_A_A9C_REVIEW_CHECKLIST.md
docs/DECISIONS.md

Do not expose the actual key.

Do not read or print the actual key.

Do not modify `.env`.

============================================================
5. PRESERVE D125 EVIDENCE
============================================================

Do NOT change these accepted facts:

reference_time:
2026-09-21T15:57:19.969686+00:00

symbol:
BTCUSDT

endpoint:
https://www.alphavantage.co/query

function:
NEWS_SENTIMENT

live request count:
1

result.status:
AVAILABLE

event_count:
12

selected event_id:
066d9890a4dd664d0344d3dd098246e86427dabefa9695173fcece9645739df2

selected published_at:
2026-09-21T15:08:17+00:00

selected source:
Cointelegraph

all live event fetched_at values matched the single reference_time.

No retry.

Binance live = 0.
Gemini = 0.
Alpha Vantage live total for D125 = 1.

============================================================
6. STATUS
============================================================

Preserve:

A0-A8 = DONE / ACCEPTED

A9 = ACTIVE / NOT COMPLETE

A9A = DONE / ACCEPTED
A9B = DONE / ACCEPTED
A9C = REVIEW_PENDING

LIVE_ALPHA_VANTAGE_SMOKE = PASSED

A10-A14 = LOCKED / FUTURE

Do NOT mark A9C accepted.
Do NOT mark A9 DONE.
Do NOT unlock A10.

============================================================
7. REVIEW EVIDENCE
============================================================

Update:

reviews/OPTION_A_A9C_REVIEW_CHECKLIST.md

Append a D126 section:

- D125 provider smoke itself passed;
- post-smoke review found P0=0/P1=0/P2=2;
- P2-1 stale app.main module docstring closed;
- P2-2 API-key retention wording corrected;
- no runtime semantics changed;
- no additional provider call occurred;
- A9C remains REVIEW_PENDING.

Update:

docs/A9C_NEWS_RISK_ANALYSIS_V3.md

with a short D126 documentation-consistency closure note.

Append:

D126 — A9C post-smoke documentation consistency hardening

to:

docs/DECISIONS.md

Create:

prompts/OPTION_A_A9C_POST_SMOKE_DOC_HARDENING_PROMPT.md

Save this prompt verbatim.

README.md / CURRENT_PHASE.md / docs/ROADMAP.md:

do not modify unless an actual direct contradiction is found.

============================================================
8. FORBIDDEN
============================================================

No change to:

services/engine/app/multi_strategy/
services/engine/app/api/
services/engine/tests/
services/engine/pyproject.toml
services/engine/research/
services/engine/alembic/
apps/web/
.github/

Exception:

services/engine/app/main.py

may change ONLY inside the opening module docstring.

No runtime logic.
No tests.
No dependency.
No migration.
No provider implementation.
No strategy/risk/analysis change.

============================================================
9. NETWORK
============================================================

Alpha Vantage live calls in D126 = 0
Binance live calls = 0
Gemini calls = 0

Do NOT rerun the D125 smoke.

Do NOT touch the API key.

============================================================
10. VALIDATION
============================================================

Run:

git diff --check
git diff --name-only
git status --short

Inspect:

git diff -- services/engine/app/main.py

Require the ONLY main.py hunk to be inside the initial module docstring.

There must be zero diff after:

from __future__ import annotations

Do not rerun pytest.

Do not rerun the provider smoke.

Optionally run:

ruff check app/main.py

No other executable validation is needed.

============================================================
11. COMMIT / PUSH
============================================================

Suggested commit:

docs: align A9C post-smoke evidence

Push to origin/main.

Do not amend D123-D125.

After push inspect CI at most once.

Do not repeatedly poll.

============================================================
12. FINAL REPORT
============================================================

Return:

- starting SHA;
- new SHA;
- changed files;
- D125 CI green confirmation;
- stale main.py statement corrected;
- API-key wording corrected;
- confirmation no actual secret value was printed/read into output;
- confirmation `.env` untouched;
- zero runtime-semantic/test/config diff;
- Alpha Vantage live calls = 0;
- Binance live calls = 0;
- Gemini = 0;
- LIVE_ALPHA_VANTAGE_SMOKE = PASSED;
- A9C = REVIEW_PENDING;
- A9 = ACTIVE / NOT COMPLETE;
- A10 = LOCKED;
- pushed CI status after one check.

End exactly:

"A9C post-smoke documentation consistency hardening is complete.
No runtime semantics changed.
No additional live provider request was performed.
A9C remains REVIEW_PENDING pending final acceptance.
A9 is not yet complete.
A10 has not started."
