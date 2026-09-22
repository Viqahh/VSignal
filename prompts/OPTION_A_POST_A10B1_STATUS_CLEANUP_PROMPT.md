VSignal — D136 / POST-A10B1 STATUS CONSISTENCY CLEANUP

DOCUMENTATION / STATUS ONLY.

This is NOT another A10B1 runtime review.
A10B1 is already DONE / ACCEPTED.

Do NOT start A10B2 implementation in this task.

============================================================
1. HARD START GATE
============================================================

Expected HEAD exactly:

e8bfedfeef691d47450259217311b9ca3d4b5bb3

Expected D135 CI:

35705634672

Require:

- clean working tree;
- exact HEAD;
- CI run belongs to exact HEAD;
- engine = completed / success;
- web = completed / success;
- overall CI = success.

If any condition fails:

STOP.

============================================================
2. ACCEPTED STATE
============================================================

A9 = DONE / ACCEPTED

A10A = DONE / ACCEPTED

A10B1 = DONE / ACCEPTED

A10B = ACTIVE / IMPLEMENTATION

A10B2 = UNLOCKED / NEXT
A10B2 runtime = NOT STARTED

A10 = ACTIVE
A10 overall = NOT COMPLETE

A11-A14 = LOCKED / FUTURE

No historical dataset has been downloaded.
No historical performance result has been generated.

============================================================
3. STALE CURRENT-STATE WORDING
============================================================

External review of D135 found one documentation-consistency issue.

CURRENT_PHASE.md still contains an earlier current-state passage saying,
in substance:

- A10 = ACTIVE / DESIGN;
- A10B = UNLOCKED / NEXT;
- A10 runtime is NOT STARTED.

That is now stale because D133 implemented A10B1, D134 hardened it, and
D135 accepted it.

The same document later records the correct D133-D135 state.

Reconcile the stale earlier passage.

Do NOT rewrite D129-D132 historical narrative.

Clearly distinguish:

historical state at D132

from

current state after D135.

============================================================
4. A10A DESIGN DOCUMENT HEADER
============================================================

docs/A10_HISTORICAL_SIGNAL_EVALUATION_V2_DESIGN.md is an accepted D132
design artifact, so preserve its historical acceptance record.

However its header currently makes timeless/current-state assertions such
as:

"No A10 runtime exists"
"A10 runtime = NOT STARTED"
"A10B = UNLOCKED / NEXT"

Those statements became stale after D133-D135.

Do NOT rewrite the accepted design.

Instead annotate the header cleanly.

Preferred pattern:

- state explicitly that the statements describe the D132 acceptance
  point;
- add a short current-status annotation:
  A10B1 DONE / ACCEPTED (D135),
  A10B2 UNLOCKED / NEXT,
  A10 ACTIVE;
- state that the protocol semantics in this document remain accepted and
  unchanged.

Do not alter the frozen A10A protocol semantics.

============================================================
5. SEARCH FOR OTHER LIVE STATUS CONTRADICTIONS
============================================================

Check current-status surfaces only:

CURRENT_PHASE.md
README.md
docs/ROADMAP.md
docs/A10_HISTORICAL_SIGNAL_EVALUATION_V2_DESIGN.md
docs/A10B1_HISTORICAL_OUTCOME_CORE.md
reviews/OPTION_A_A10B1_REVIEW_CHECKLIST.md

Look specifically for live/current assertions equivalent to:

A10 runtime not started
A10B unlocked / next
A10 locked
A10 active / design
A10B1 review pending
A10B1 not accepted

Correct them only when they are current-state claims.

Do NOT alter preserved historical narratives/prompts/checklists merely
because an older phase correctly described the state at that time.

============================================================
6. DECISION RECORD
============================================================

Append a short D136 entry to:

docs/DECISIONS.md

Record:

- post-D135 status consistency cleanup only;
- zero runtime change;
- A10B1 acceptance unchanged;
- A10B2 remains UNLOCKED / NEXT and not started.

============================================================
7. FILE SCOPE
============================================================

Expected changes should be limited to the necessary status/docs files.

Create:

prompts/OPTION_A_POST_A10B1_STATUS_CLEANUP_PROMPT.md

Save this prompt verbatim.

ZERO changes under:

services/engine/app/
services/engine/tests/
services/engine/alembic/
services/engine/research/
apps/web/
tests/

No runtime.
No dataset.
No provider.
No deployment.

============================================================
8. PROTECTED RESEARCH
============================================================

Preserve:

R2C = LOCKED / DO NOT RUN
Phase 12B = LOCKED / DO NOT RUN
2025 MODEL PERFORMANCE = UNCONSUMED
2026 EXTERNAL HOLDOUT = UNTOUCHED

Do not inspect protected result artifacts.

============================================================
9. VALIDATION
============================================================

Run:

git diff --check
git status --short
git diff --name-only

Prove:

git diff e8bfedfeef691d47450259217311b9ca3d4b5bb3 -- \
  services/engine/app \
  services/engine/tests \
  services/engine/alembic \
  services/engine/research \
  apps/web \
  tests

is empty.

============================================================
10. COMMIT / PUSH
============================================================

Suggested commit:

docs: reconcile post-A10B1 status

Push to origin/main.

Inspect resulting CI once.

Do not repeatedly poll.

============================================================
11. FINAL REPORT
============================================================

Return:

- starting SHA;
- D136 SHA;
- changed files;
- stale current-state claims corrected;
- confirmation accepted historical narrative preserved;
- confirmation A10A protocol semantics unchanged;
- A10B1 final status;
- A10B2 final status;
- runtime changes = 0;
- provider calls = 0;
- protected research status;
- resulting CI run/status after one check.

End exactly:

"Post-A10B1 status documentation is consistent.
A10B1 remains DONE / ACCEPTED.
A10B2 remains UNLOCKED / NEXT and has not started.
A10 remains ACTIVE.
No historical dataset was downloaded.
No historical performance result was generated.
Protected research remains untouched."
