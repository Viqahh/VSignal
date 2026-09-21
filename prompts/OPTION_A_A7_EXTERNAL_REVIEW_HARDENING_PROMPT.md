A7 external review found four contract-hardening findings.

Do NOT restart A7.
Do NOT reset or amend a2a712d.
Do NOT implement A8.
Create one small docs/status-only hardening commit on top of a2a712d.

Starting HEAD must be exactly:
a2a712d0ea4f1009f8f2c27d4366293ccba39088

If HEAD differs or the working tree is dirty, STOP.

Keep all accepted D106 decisions unless explicitly corrected below.

============================================================
FINDING 1 — DEFINE PERFORMANCE POPULATION / COVERAGE
============================================================

The current A7 spec defines TP-vs-SL Win Rate correctly, but it does
not sufficiently define which decisions are eligible for TP/SL
performance measurement.

Harden the contract.

Explicitly state:

- TP-vs-SL metrics apply only to ACTIONABLE DIRECTIONAL SIGNALS that
  have the complete authoritative fields required by the applicable
  versioned outcome protocol.

- NO_TRADE is neither a WIN nor a LOSS and must never enter a TP-vs-SL
  denominator.

- UNAVAILABLE / incomplete / non-outcome-eligible analyses must never
  be silently converted into losses or wins.

Future Performance analytics must preserve enough population context
to prevent a high win rate from hiding extremely low signal coverage.

At minimum freeze these future concepts:

Analysis / Decision Opportunity Count
Actionable Signal Count
NO_TRADE Count
Unavailable / Unevaluable Count
Signal Coverage

Do not force one universal denominator across HISTORICAL_SIMULATED and
FORWARD_OBSERVED if their opportunity populations differ.

A10 and A11 may define their evidence-class-specific exact population
protocols, but A12 must expose enough counts/coverage context that
TP-vs-SL Win Rate cannot be interpreted without knowing how selective
the system was.

Do not alter backtest-v0.1.

============================================================
FINDING 2 — FORWARD OBSERVATION DEDUP / IDEMPOTENCY PRINCIPLE
============================================================

The A7 immutable signal identity is insufficient by itself.

Add a measurement-integrity requirement:

A retry, duplicate request, UI re-render, repeated delivery, or repeated
capture of the same authoritative generated signal observation must not
silently create additional independent performance observations.

Otherwise repeated Analyze clicks could inflate the sample size and
win/loss statistics.

A7 must freeze only the semantic requirement:

- forward performance observations require a stable deduplication /
  idempotency identity;
- duplicate delivery/capture must not inflate aggregate statistics;
- distinct legitimately-generated signals must remain distinguishable.

Do NOT design database columns or the exact dedup key in A7.

A11 owns the exact signal identity/idempotency/persistence mechanism.

============================================================
FINDING 3 — FORWARD_OBSERVED IS NOT EXECUTED TRADING PERFORMANCE
============================================================

Clarify the evidence contract.

FORWARD_OBSERVED means:

a VSignal signal was immutably generated first, and later authoritative
market data was observed to determine the signal's TP/SL/expiry outcome.

It does NOT by itself prove:

- an order was actually placed;
- the user entered the trade;
- the quoted/reference entry was actually filled;
- executable spread/slippage matched assumptions;
- liquidity was available;
- partial fills did or did not occur;
- fees/funding/execution costs matched any modeled values;
- an account realized the shown result.

Therefore:

FORWARD_OBSERVED must be described as
"forward-observed signal outcome performance"
or equivalent.

It must NOT be labeled:
"actual trading performance",
"real account performance",
"realized user P&L",
or equivalent,
unless a future separately-reviewed execution/account integration
actually supplies that evidence.

HISTORICAL_SIMULATED and FORWARD_OBSERVED remain separate evidence
classes.

Neither class by itself is a profitability guarantee.

No jurisdiction-specific legal claim is being added.

============================================================
FINDING 4 — REMOVE THE AMBIGUOUS "MULTI-TIMEFRAME" PHASE NAME
============================================================

A7 correctly defers automatic multi-timeframe aggregation/context/
consensus.

However the phase title:

A8 — Multi-Timeframe + Trading-Style Engine v2

is ambiguous and could incorrectly imply that A8 already owns
cross-timeframe consensus.

Rename the future phase everywhere in CURRENT living roadmap/status
documentation created/modified by D106 to:

A8 — Expanded-Timeframe + Trading-Style Engine v2

Meaning:

- VSignal expands its canonical selectable primary timeframe universe
  to M1/M5/M15/M30/H1/H4/D1;
- every TradingStyle can use every primary timeframe;
- style and primary timeframe are independent;
- A8 does NOT automatically mean one signal combines multiple
  timeframes.

Preserve the existing A7 statement that true automatic
multi-timeframe context/aggregation/consensus must be separately
designed before implementation.

Do NOT retroactively rewrite accepted historical A0-A6 documents.

============================================================
FILES / SCOPE
============================================================

Update only what is necessary, expected primarily:

- docs/A7_SUPERVISOR_ACCURACY_EXPANSION_SPEC.md
- reviews/OPTION_A_A7_REBASELINE_REVIEW_CHECKLIST.md
- docs/DECISIONS.md
- docs/ROADMAP.md
- CURRENT_PHASE.md
- README.md only if its current roadmap text requires the A8 rename

Save this hardening prompt as a new prompt file with an appropriate
A7 external-review-hardening name.

Do NOT edit the original A7 implementation prompt.

No executable code.
No tests.
No config.
No CI.
No migrations.
No research files.
No Binance request.
No Gemini request.
No protected holdout access.

Append D107 to docs/DECISIONS.md describing these four external-review
hardening findings.

After the edits:

A7 remains REVIEW_PENDING.
Do NOT mark it accepted.
A8-A14 remain LOCKED / FUTURE.

Run only mechanical docs checks:

git diff --check
git diff --name-only
git status --short

Prove zero diff under:

services/engine/app/
services/engine/tests/
services/engine/research/
services/engine/alembic/
apps/web/app/
apps/web/components/
apps/web/lib/
apps/web/tests/
.github/

Commit and push as one new docs/status-only commit.

Suggested commit message:

docs: harden A7 performance evidence contract

Do not repeatedly poll CI.

Final report must give:
- exact starting SHA;
- exact new SHA;
- changed files;
- Finding 1–4 changes;
- zero executable/test/config/research diff confirmation;
- research boundaries unchanged;
- A7 = REVIEW_PENDING;
- A8-A14 = LOCKED / FUTURE;
- Binance = 0;
- Gemini = 0.

End:

"A7 external-review hardening is ready for final acceptance review.
No A8 implementation has started."
