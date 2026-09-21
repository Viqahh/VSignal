VSignal — D121 / A9B EXTERNAL-REVIEW DOCS HARDENING

This is a SMALL documentation/status-only hardening task.

DO NOT change A9B runtime code.
DO NOT change tests.
DO NOT implement A9C.

============================================================
1. HARD START GATE
============================================================

Expected HEAD exactly:

c8407a83e7c42897096248ee61ca0c2b79369b8d

Expected CI run:

35585064533

Before editing:

git status --short
git rev-parse HEAD

Require:

- clean working tree;
- exact HEAD above;
- CI run 35585064533 belongs to that exact SHA;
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
2. EXTERNAL REVIEW RESULT
============================================================

D120 implementation review found:

P0 = 0
P1 = 0
P2 = 1

The executable A9B implementation itself passed review.

The single P2 finding is documentation/current-state drift.

============================================================
3. P2 — README CURRENT STATE IS STALE
============================================================

Canonical living status in CURRENT_PHASE.md correctly says:

A9 = ACTIVE

A9A = DONE / ACCEPTED

A9B = implemented in D120
A9B = REVIEW_PENDING

A9C = LOCKED

But README.md still says:

- the current implementation task is A9A technical design freeze;
- A9B is UNLOCKED / NEXT;
- A9B is not yet implemented.

Those statements became false after D120.

Fix README.md so it accurately reflects the D120 state.

============================================================
4. README SOURCE-OF-TRUTH BLOCK
============================================================

Replace the stale:

"The current implementation task is A9A — Multi-Strategy Engine +
Deterministic Auto Router technical design freeze"

section.

Use a current-state form such as:

"The current product slice is A9B — Multi-Strategy Core +
Deterministic AUTO Router. D120 implemented A9B and it is currently
REVIEW_PENDING."

Point to the current useful artifacts:

docs/A9B_MULTI_STRATEGY_CORE_AUTO_ROUTER.md

reviews/OPTION_A_A9B_REVIEW_CHECKLIST.md

prompts/OPTION_A_A9B_IMPLEMENTATION_PROMPT.md

Do not claim A9B accepted.

Do not call A9C next yet.

============================================================
5. README CURRENT-PHASE PARAGRAPH
============================================================

Update only the stale A9 section.

It must say exactly in substance:

A9 = ACTIVE

A9A = DONE / ACCEPTED

A9B = implemented D120 / REVIEW_PENDING

A9C = LOCKED pending A9B acceptance

A9 is NOT complete.

A10-A14 remain LOCKED / FUTURE.

Do not rewrite unrelated historical phase material.

============================================================
6. REVIEW / DECISION EVIDENCE
============================================================

Update:

reviews/OPTION_A_A9B_REVIEW_CHECKLIST.md

Add a D121 external-review hardening section recording:

- D120 external review;
- P0=0;
- P1=0;
- P2=1;
- the sole finding was stale README current-state text;
- executable implementation required no change;
- README aligned to canonical CURRENT_PHASE.md;
- A9B remains REVIEW_PENDING;
- A9C remains LOCKED.

Update:

docs/A9B_MULTI_STRATEGY_CORE_AUTO_ROUTER.md

only enough to record that D121 closed the documentation consistency
finding with zero runtime/test semantic change.

Append to:

docs/DECISIONS.md

D121 — A9B external-review hardening: README/current-state consistency

Create:

prompts/OPTION_A_A9B_EXTERNAL_REVIEW_HARDENING_PROMPT.md

Save this prompt verbatim.

CURRENT_PHASE.md and docs/ROADMAP.md are already canonical and should
not be rewritten unless a direct inconsistency is found.

============================================================
7. FORBIDDEN CHANGES
============================================================

No change under:

services/engine/app/
services/engine/tests/
services/engine/pyproject.toml
services/engine/research/
services/engine/alembic/
apps/web/
.github/

No runtime code.
No test change.
No package change.
No dependency change.
No migration.
No API.
No A9C.
No Alpha Vantage.
No Binance.
No Gemini.

============================================================
8. STATUS AFTER D121
============================================================

A0-A8 = DONE / ACCEPTED

A9 = ACTIVE

A9A = DONE / ACCEPTED

A9B = REVIEW_PENDING

A9C = LOCKED

A10-A14 = LOCKED / FUTURE

Do NOT accept A9B in this task.
Do NOT unlock A9C.

============================================================
9. MECHANICAL VALIDATION
============================================================

Run only:

git diff --check
git diff --name-only
git status --short

Against:

c8407a83e7c42897096248ee61ca0c2b79369b8d

prove zero diff under:

services/engine/app/
services/engine/tests/
services/engine/pyproject.toml
services/engine/research/
services/engine/alembic/
apps/web/
.github/

Do not rerun pytest.
Do not rerun ruff.

The green D120 CI is the executable regression evidence.

============================================================
10. COMMIT / PUSH
============================================================

Commit directly on D120.

Suggested commit:

docs: align A9B review status

Push to origin/main.

Do not amend D120.

After push inspect CI at most once.

Do not repeatedly poll.

============================================================
11. FINAL REPORT
============================================================

Return:

- starting SHA;
- new SHA;
- changed files;
- exact README stale statements corrected;
- confirmation CURRENT_PHASE/ROADMAP canonical state was preserved;
- zero runtime/test/pyproject/research/frontend diff;
- P2 finding closure;
- protected research unchanged;
- Binance = 0;
- Alpha Vantage = 0;
- Gemini = 0;
- A9B = REVIEW_PENDING;
- A9C = LOCKED;
- pushed CI run/status after one check.

End exactly:

"A9B documentation-state hardening is complete and ready for final
acceptance review.
No A9B runtime semantics changed.
A9B is not yet accepted.
A9C has not started."
