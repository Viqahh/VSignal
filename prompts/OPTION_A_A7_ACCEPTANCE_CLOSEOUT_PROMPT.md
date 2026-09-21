A7 FINAL ACCEPTANCE CLOSEOUT — D108

This is a docs/status-only acceptance closeout.

Do NOT implement A8.

============================================================
1. STARTING STATE / HARD GATES
============================================================

Expected HEAD exactly:

6a5fc03a5fd2639a706119b33c5fd94ddee89387

Expected CI run for this head:

35560096380

Before editing:

git status --short
git rev-parse HEAD

Require:

- clean working tree;
- HEAD exactly equals the SHA above.

Then verify the CI run for this exact SHA has completed successfully.

Both engine and web CI jobs must be green.

If CI is still running, cancelled, or failed:
STOP.
Do not edit.
Do not commit.
Report the current CI state.

Do not rerun CI unless explicitly requested.

============================================================
2. ACCEPTANCE BASIS
============================================================

A7 implementation/rebaseline evidence:

D106 / a2a712d0ea4f1009f8f2c27d4366293ccba39088

A7 external-review hardening evidence:

D107 / 6a5fc03a5fd2639a706119b33c5fd94ddee89387

External final review result:

PASS

No remaining P0/P1/P2 A7 contract blocker.

The accepted executable runtime remains exactly the pre-A7 runtime:
A7 itself is documentation/specification only.

============================================================
3. ACCEPTED A7 CONTRACT
============================================================

Record that A7 is accepted with these frozen product-level semantics:

1. Independent dimensions:

TradingStyle:
- SCALPING
- DAY_TRADE
- SWING
- POSITION

Timeframe:
- M1
- M5
- M15
- M30
- H1
- H4
- D1

StrategyFamily:
- AUTO
- TREND_FOLLOWING
- MEAN_REVERSION
- BREAKOUT
- NEWS
- SYSTEMATIC_QUANT

TradingStyle and primary Timeframe are fully independent.

All 4 x 7 = 28 style/timeframe combinations are valid product inputs.

No style/timeframe compatibility matrix exists.

Do not derive style from timeframe in the future v0.2 contract.

2. A8 scope:

A8 is named exactly:

Expanded-Timeframe + Trading-Style Engine v2

A8 expands the selectable PRIMARY timeframe universe.

A8 does NOT imply automatic cross-timeframe context, aggregation,
or consensus.

True multi-timeframe consensus remains separately-designed future work.

3. Evidence classes:

HISTORICAL_SIMULATED

FORWARD_OBSERVED

They are not interchangeable and must not be silently pooled.

FORWARD_OBSERVED means forward-observed SIGNAL OUTCOME performance,
not actual executed-account/trading performance.

4. Forward target outcomes:

OPEN
TP_HIT
SL_HIT
EXPIRED
AMBIGUOUS
INSUFFICIENT_DATA

TP1 / TP2 / TP3 remain separately measurable.

5. Primary supervisor metric:

TP-vs-SL Win Rate =
tp_hits / (tp_hits + sl_hits)

NO_TRADE, OPEN, EXPIRED, AMBIGUOUS and INSUFFICIENT_DATA do not
silently enter that denominator.

6. Population context:

Future analytics must preserve/expose:

- Analysis / Decision Opportunity Count
- Actionable Signal Count
- NO_TRADE Count
- Unavailable / Unevaluable Count
- Signal Coverage

A high win rate must not hide low signal coverage.

7. Sample-size integrity:

Every displayed rate requires sample-size context.

8. Forward measurement integrity:

Duplicate request/delivery/re-render/retry/capture of the same
authoritative generated signal observation must not inflate performance
sample size.

A11 owns the exact dedup/idempotency mechanism.

9. Strategy safety boundaries:

NEWS requires authoritative structured event/news data.

LLM/Gemini may not invent authoritative market events.

SYSTEMATIC_QUANT initially means deterministic/rules-based systematic
analysis, not a validated ML edge.

AUTO is deterministic/server-owned; an LLM may explain it but may not
be the authoritative selector.

10. Confidence terminology remains separated:

Signal Strength
!= model probability
!= historical win rate
!= forward-observed win rate

11. Versioning:

risk-v0.1 remains frozen.
backtest-v0.1 remains frozen.
Accepted A0-A6 behavior/history remains reproducible.

============================================================
4. PHASE ROADMAP AFTER ACCEPTANCE
============================================================

Record:

A0 = DONE / ACCEPTED
A1 = DONE / ACCEPTED
A2 = DONE / ACCEPTED
A3 = DONE / ACCEPTED
A4 = DONE / ACCEPTED
A5 = DONE / ACCEPTED
A6 = DONE / ACCEPTED
A7 = DONE / ACCEPTED

A8 = UNLOCKED / NEXT

A9 = LOCKED / FUTURE
A10 = LOCKED / FUTURE
A11 = LOCKED / FUTURE
A12 = LOCKED / FUTURE
A13 = LOCKED / FUTURE
A14 = LOCKED / FUTURE

Do NOT start A8.

============================================================
5. RESEARCH STATE MUST REMAIN EXACTLY
============================================================

R2C = LOCKED / DO NOT RUN
Phase 12B = LOCKED / DO NOT RUN
2025 MODEL PERFORMANCE = UNCONSUMED
2026 EXTERNAL HOLDOUT = UNTOUCHED

Do not read, regenerate, reinterpret, or consume protected research
evidence.

============================================================
6. DOCS TO UPDATE
============================================================

Update only the minimum living acceptance/status documents required.

Expected:

- docs/A7_SUPERVISOR_ACCURACY_EXPANSION_SPEC.md
- reviews/OPTION_A_A7_REBASELINE_REVIEW_CHECKLIST.md
- docs/DECISIONS.md
- docs/ROADMAP.md
- CURRENT_PHASE.md
- README.md only if its current status summary requires the A7
  acceptance / A8-next update

Append:

D108 — A7 final acceptance / A8 unlocked

to docs/DECISIONS.md.

Do not rewrite D106 or D107 history.

Do not rewrite accepted A0-A6 history.

Save this acceptance-closeout prompt as a NEW prompt file with an
appropriate A7 acceptance-closeout name.

Do not modify either prior A7 prompt.

============================================================
7. REVIEW CHECKLIST CLOSEOUT
============================================================

In the A7 review checklist, close the remaining external-review items
based on the final PASS.

Record:

- D106 rebaseline evidence;
- D107 hardening evidence;
- final review PASS;
- exact accepted A7 head = 6a5fc03a5fd2639a706119b33c5fd94ddee89387;
- CI run 35560096380 green;
- no remaining P0/P1/P2 blocker.

Mark A7 DONE / ACCEPTED only in this closeout commit.

============================================================
8. FORBIDDEN CHANGES
============================================================

No executable code.

No tests.

No migration.

No CI/workflow.

No config/env.

No research file.

No A8 implementation.

No Binance request.

No Gemini request.

No external market/news provider request.

============================================================
9. MECHANICAL VALIDATION
============================================================

Run only:

git diff --check
git diff --name-only
git status --short

Mechanically prove zero diff under:

services/engine/app/
services/engine/tests/
services/engine/research/
services/engine/alembic/
apps/web/app/
apps/web/components/
apps/web/lib/
apps/web/tests/
.github/

Do not run the full test suite again.
The green CI run on the accepted D107 head is the executable regression
evidence for this docs-only acceptance closeout.

============================================================
10. COMMIT / PUSH
============================================================

Commit directly on the D107 head.

Suggested commit message:

docs: accept A7 supervisor accuracy contract

Push to origin/main.

Do not amend or rewrite D106/D107 commits.

Do not repeatedly poll CI.

============================================================
11. FINAL REPORT
============================================================

Report:

- starting SHA;
- accepted executable/spec head:
  6a5fc03a5fd2639a706119b33c5fd94ddee89387;
- closeout commit SHA;
- changed files;
- CI run and final engine/web status;
- D106 + D107 acceptance basis;
- zero executable/test/config/research diff;
- A7 = DONE / ACCEPTED;
- A8 = UNLOCKED / NEXT;
- A9-A14 = LOCKED / FUTURE;
- protected research state unchanged;
- Binance = 0;
- Gemini = 0.

End exactly:

"A7 Product Contract Rebaseline is DONE / ACCEPTED.
A8 Expanded-Timeframe + Trading-Style Engine v2 is UNLOCKED / NEXT.
No A8 implementation was started during this acceptance closeout."

============================================================
FOLLOW-UP CI RE-CHECK EXCHANGES (applied before proceeding)
============================================================

Re-check CI run 35560096380 for exact HEAD
6a5fc03a5fd2639a706119b33c5fd94ddee89387.

If BOTH engine and web are completed / success, continue the existing
D108 A7 FINAL ACCEPTANCE CLOSEOUT exactly from the prompt already in
this conversation.

Do not restart the task.
Do not reread the whole repository.
Do not rerun tests.
Do not implement A8.

If either CI job is not successful, STOP and report the status only.

[First re-check: web = success, engine = in_progress -> STOPPED, reported
status only, no edits made.]

CI run 35560096380 should now be complete.

Re-check the exact run for HEAD:
6a5fc03a5fd2639a706119b33c5fd94ddee89387

If both:
- web = completed / success
- engine = completed / success

then continue and complete the existing D108 A7 FINAL ACCEPTANCE CLOSEOUT
from the prompt already in this conversation.

Do not restart the task.
Do not reread the whole repository.
Do not rerun tests.
Do not implement A8.

Complete only the D108 docs/status acceptance closeout, commit, push,
and return the final report.

If either CI job is not successful, STOP and report status only.

[Second re-check: web = success, engine = success, overall run
conclusion = success -> proceeded with the closeout below.]
