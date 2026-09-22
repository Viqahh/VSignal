VSignal — D135 / A10B1 FINAL ACCEPTANCE CLOSEOUT
Historical Outcome Core

This task is ACCEPTANCE CLOSEOUT ONLY.

Do NOT change runtime semantics.
Do NOT start A10B2 implementation.
Do NOT download a historical dataset.
Do NOT run a historical performance evaluation.
Do NOT touch Phase 7 or protected research.

============================================================
1. HARD START GATE
============================================================

Expected HEAD exactly:

e6bfb736fb9552f6c924967ddfa5805d31612d84

Expected D134 CI run:

35704197020

Require ALL:

- working tree clean;
- HEAD exactly the expected D134 SHA;
- CI run belongs to that exact SHA;
- engine = completed / success;
- web = completed / success;
- overall CI successful.

If ANY condition fails or CI is still in progress:

STOP.

Do not create an acceptance commit.

============================================================
2. EXTERNAL REVIEW VERDICT
============================================================

Independent external review of D133 + D134 is complete.

Final verdict:

P0 = 0
P1 = 0
P2 = 0

A10B1 runtime semantics are accepted.

No additional runtime hardening is required.

The review independently confirmed:

- the seven-timeframe outcome resolver;
- the Phase 7 parity contract;
- exactly three intentional divergence classes;
- first-class AMBIGUOUS semantics;
- Mode A exact reconstruction;
- Mode B partial-horizon resolution;
- convention-aware Mode B close-time formula;
- Decimal-only price semantics;
- UTC-only timestamp boundary;
- Phase 7 non-modification;
- protected-research isolation;
- package boundary;
- scope discipline.

============================================================
3. ACCEPTED D134 CLOSURES
============================================================

Record the following as externally accepted.

P1-1:

CLOSED / ACCEPTED.

Frozen invariant:

every TargetState.AMBIGUOUS result has:

exit_reference is None

This includes:

- base irreducible ambiguity;
- Mode A lower-timeframe ambiguity;
- Mode B lower-timeframe ambiguity.

No unknown ordering is represented as a stop or target execution.

P1-2:

CLOSED / ACCEPTED.

The historical resolver validates consumed base/lower candle timestamps
as timezone-aware UTC and never silently normalizes them.

HistoricalTargetOutcome additionally enforces UTC for non-null
occurred_at.

P2-1:

ACCEPTED.

The convention-aware Mode B expected-count implementation is a formula
clarification, not a new outcome semantic.

The accepted semantic remains:

exact complete gap-free authoritative coverage of the evaluation
interval, otherwise INSUFFICIENT_DATA.

No version bump.

P2-2:

CLOSED / ACCEPTED.

The original nine Phase 7 parity cases remain, plus the representative
M15/H1/H4 matrix.

Shared cases compare directly against the public:

app.backtest.barriers.resolve_target

for:

- state;
- exit_reference;
- occurred_at;
- resolution.

============================================================
4. FINAL A10B1 ACCEPTANCE
============================================================

Mark:

A10B1 = DONE / ACCEPTED

This acceptance covers:

- historical evaluation domain identities;
- historical-outcome-policy-v0.2;
- seven-timeframe resolver;
- AMBIGUOUS semantics;
- Mode A;
- Mode B;
- deterministic/Decimal/UTC boundary;
- Phase 7 parity;
- package correctness.

This acceptance does NOT mean:

- historical dataset exists;
- historical performance has been evaluated;
- VSignal has a validated win rate;
- profitability has been demonstrated;
- forward-observed evidence exists;
- predictive ML research is unlocked.

A10 overall remains ACTIVE.

============================================================
5. UNLOCK NEXT SLICE
============================================================

After A10B1 acceptance:

A10B2 = UNLOCKED / NEXT

Do NOT implement A10B2 in this task.

The next implementation slice must begin in a separate task after this
acceptance commit is complete and green.

============================================================
6. REVIEW CHECKLIST
============================================================

Update:

reviews/OPTION_A_A10B1_REVIEW_CHECKLIST.md

Reconcile the external-review section based on the completed independent
review.

All valid A10B1 external-review items may now be checked.

Check the final acceptance gate and record:

External review:
PASS

P0 = 0
P1 = 0
P2 = 0

Record that D134 CI was green on the exact accepted implementation SHA.

Do not silently delete earlier findings or D133/D134 history.

Preserve the progression:

D133 implementation submission
→ D134 external-review hardening
→ D135 final acceptance.

============================================================
7. STATUS DOCUMENTS
============================================================

Update truthfully:

CURRENT_PHASE.md
README.md
docs/ROADMAP.md
docs/DECISIONS.md
docs/A10B1_HISTORICAL_OUTCOME_CORE.md

Status after D135:

A10A = DONE / ACCEPTED
A10B1 = DONE / ACCEPTED
A10B2 = UNLOCKED / NEXT
A10B = ACTIVE
A10 = ACTIVE
A11-A14 = LOCKED / FUTURE

State explicitly:

- no dataset downloaded;
- no historical performance result generated;
- HISTORICAL_SIMULATED remains distinct from FORWARD_OBSERVED;
- no global VSignal accuracy number exists;
- A10 overall is not complete.

============================================================
8. PROMPT RECORD
============================================================

Create:

prompts/OPTION_A_A10B1_ACCEPTANCE_CLOSEOUT_PROMPT.md

Save this prompt verbatim.

============================================================
9. ABSOLUTELY NO RUNTIME CHANGE
============================================================

D135 must be documentation/status/review/prompt only.

ZERO changes under:

services/engine/app/
services/engine/tests/
services/engine/alembic/
services/engine/research/
apps/web/

Also do not modify:

tests/test_historical_guard_scope.py

Phase 7 must remain frozen.

Do not move any guard baseline.

============================================================
10. PROTECTED RESEARCH
============================================================

Preserve:

R2C = LOCKED / DO NOT RUN
Phase 12B = LOCKED / DO NOT RUN
2025 MODEL PERFORMANCE = UNCONSUMED
2026 EXTERNAL HOLDOUT = UNTOUCHED

A10B1 acceptance is NOT authorization to resume predictive-model
research.

Do not inspect protected performance artifacts.

============================================================
11. NETWORK
============================================================

Provider calls = 0.

Do not call:

Binance live
Alpha Vantage
Gemini
Vercel

No deployment work.

============================================================
12. MECHANICAL VALIDATION
============================================================

Run:

git diff --check
git status --short
git diff --name-only

Before committing, prove runtime is unchanged from D134:

git diff e6bfb736fb9552f6c924967ddfa5805d31612d84 -- \
  services/engine/app \
  services/engine/tests \
  services/engine/alembic \
  services/engine/research \
  apps/web \
  tests/test_historical_guard_scope.py

Expected:

empty.

Do NOT rerun a historical evaluation.

Because this is a docs-only acceptance closeout and D134's exact
implementation CI is the acceptance gate, do not introduce unrelated
runtime activity.

============================================================
13. COMMIT / PUSH
============================================================

Suggested commit:

docs: accept A10B1 historical outcome core

Push to origin/main.

Inspect the resulting CI once.

Do not repeatedly poll.

============================================================
14. FINAL REPORT
============================================================

Return:

- starting D134 SHA;
- D134 CI run and exact green engine/web result;
- D135 acceptance SHA;
- changed files;
- confirmation changes are docs/status/review/prompt only;
- external review verdict P0/P1/P2;
- confirmation P1-1 accepted;
- confirmation P1-2 accepted;
- confirmation P2-1 accepted;
- confirmation P2-2 accepted;
- final A10B1 status;
- final A10B2 status;
- proof runtime unchanged;
- Phase 7 status;
- provider calls = 0;
- confirmation no dataset downloaded;
- confirmation no historical result generated;
- protected research status;
- D135 CI state after one check.

End exactly:

"A10B1 Historical Outcome Core is DONE / ACCEPTED.
A10A remains DONE / ACCEPTED.
A10 remains ACTIVE.
A10B2 is UNLOCKED / NEXT and has not started.
No historical dataset was downloaded.
No historical performance result was generated.
HISTORICAL_SIMULATED remains separate from FORWARD_OBSERVED.
Phase 7 remains frozen and byte-identical.
Protected research remains untouched."
