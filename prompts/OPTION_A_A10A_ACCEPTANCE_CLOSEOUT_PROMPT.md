VSignal — D132 / A10A FINAL ACCEPTANCE CLOSEOUT
+ REVIEW CHECKLIST RECONCILIATION

This task is DOCUMENTATION / STATUS ONLY.

Do NOT implement A10 runtime.
Do NOT download historical data.
Do NOT run historical evaluation.
Do NOT change Phase 7.
Do NOT call any provider.

============================================================
1. HARD START GATE
============================================================

Expected HEAD exactly:

d248a8fc98d2ac3c41ee8af5d3611e4d1371b08e

Expected D131 CI:

35694091890

Before editing:

git status --short
git rev-parse HEAD

Require:

- clean working tree;
- exact HEAD;
- CI belongs to exact HEAD;
- engine = completed / success;
- web = completed / success;
- overall CI = success.

If any condition fails:

STOP.

Do not edit.
Do not accept A10A.

============================================================
2. FINAL EXTERNAL REVIEW VERDICT
============================================================

D131 final design source review:

Architecture / semantics:

PASS.

P0 = 0
P1 = 0

One remaining issue is documentation consistency only:

P2 = 1

The review checklist's original "Required external review" section still
contains several D129-era statements that contradict the final D131
design.

This task must reconcile that checklist before acceptance.

No runtime design change is requested.

============================================================
3. ACCEPTED FINAL A10A DESIGN
============================================================

The final design to accept is the D131 design.

Freeze exactly:

Evidence class:

HISTORICAL_SIMULATED

Historical evaluation:

historical-evaluation-v0.2

Dataset protocol:

historical-dataset-v0.1

Outcome policy:

historical-outcome-policy-v0.2

Dataset window:

2022-01-01T00:00:00Z inclusive
2025-01-01T00:00:00Z exclusive

Uniform across all seven timeframes.

Accepted product universe:

4 symbols
7 timeframes
4 trading styles
6 requested strategy families

NEWS historical support:

UNSUPPORTED

Manual NEWS:

HISTORICAL_NEWS_UNSUPPORTED

AUTO historical NEWS path:

AUTO_NEWS_UNAVAILABLE

Signal-strength bins:

OUT OF SCOPE for v0.2

No global VSignal accuracy number.

============================================================
4. FINAL CAUSAL MODEL
============================================================

Accept the D131 three-stage interpretation.

Stage A — HistoricalDecisionSnapshot

At analysis candle close C_k.

May use only candles <= k.

Contains:

- feature row;
- requested strategy;
- selected strategy;
- manual/AUTO decision;
- routing audit;
- analysis candle identity;
- version provenance.

No k+1 field may influence Stage A.

Prefix invariance applies to Stage A.

Stage B — HistoricalOutcomeSetup

Created only after Stage A exists.

May additionally consume:

k+1.open only

as NEXT_BAR_OPEN historical reference entry.

Accepted risk-v0.3 is evaluated here.

Therefore the checklist MUST NOT say:

"No future candle can influence risk"

without qualification.

The correct final requirement is:

- no future candle influences Stage A;
- only k+1.open may influence Stage B risk geometry;
- k+1 high/low/close/volume and all later candles may not influence
  Stage A or Stage B;
- later candles belong only to Stage C outcome evidence.

Stage C — outcome resolution

Future authoritative market candles are outcome evidence only.

============================================================
5. FINAL OUTCOME RESOLVER DECISION
============================================================

Accept D131 F-1 resolution.

DO NOT modify:

services/engine/app/backtest/

DO NOT modify Phase 7 resolve_target().

DO NOT alter historical research guard baselines.

A10 owns a separate seven-timeframe resolver under:

services/engine/app/historical_evaluation/outcomes.py

in the future A10B implementation.

It uses:

TIMEFRAME_SECONDS_V2

It imports no private Phase 7 functions.

It does not monkey-patch Phase 7.

It must prove parity with Phase 7 on shared non-divergent cases.

Exact parity matrix:

- BUY target intrabar
- SELL target intrabar
- stop intrabar
- target gap
- stop gap
- expiration
- insufficient data
- lower-timeframe target resolution
- lower-timeframe stop resolution

over shared M15/H1/H4 semantics.

Exactly three intentional divergence classes:

1. first-class AMBIGUOUS;
2. expanded M1/M5/M30/D1 support;
3. partial-horizon resolution.

No other divergence.

============================================================
6. FINAL PARTIAL-HORIZON RULE
============================================================

Keep both D131 evidence-validation modes.

MODE A:
complete base-candle ambiguity escalation.

Require exact lower-timeframe reconstruction of the complete base OHLC.

MODE B:
expiry occurs before first complete base candle closes.

Do NOT require reconstruction of unfinished base candle.

Require exact lower-timeframe interval coverage:

- first.open_time == entry_time;
- last.close_time == expires_at;
- canonical spacing;
- no gaps;
- no overlap;
- same symbol/provider dataset;
- expected candle count exact.

Bar included iff:

candle.open_time >= entry_time
AND
candle.close_time <= expires_at

Incomplete authoritative coverage:

INSUFFICIENT_DATA

Lower-timeframe evidence never recomputes:

features
strategy
AUTO
risk

============================================================
7. FINAL POPULATION SEMANTICS
============================================================

Accept D131 population partitions.

Pre-opportunity diagnostics:

total_evaluation_slots
=
warmup_excluded
+ warmup_excluded_gap
+ total_candidate_opportunities

Historical decision opportunities:

total_candidate_opportunities
=
analysis_unavailable
+ analysis_available

Available analyses:

analysis_available
=
strategy_no_trade
+ strategy_directional

Directional strategy decisions:

strategy_directional
=
reference_entry_unavailable
+ risk_rejected
+ outcome_eligible

Outcome-ineligible:

outcome_ineligible
=
analysis_unavailable
+ strategy_no_trade
+ reference_entry_unavailable
+ risk_rejected

Therefore:

total_candidate_opportunities
=
outcome_eligible
+ outcome_ineligible

Per target level:

tp_hit
+ sl_hit
+ expired
+ ambiguous
+ insufficient_data
+ open
=
outcome_eligible

Warm-up exclusions are auditable but are NOT decision opportunities.

============================================================
8. FINAL RISK SEMANTICS
============================================================

Accept:

REFERENCE_ENTRY_UNAVAILABLE

when NEXT_BAR_OPEN does not exist.

Accept:

RISK_REJECTED

for a directional strategy decision whose accepted risk-v0.3 evaluation
returns a legitimate non-actionable result such as:

ATR_TOO_SMALL
STOP_TOO_WIDE

Preserve the exact accepted risk reason.

RISK_REJECTED means:

analysis available
strategy directional
risk evaluated successfully
outcome ineligible

It does NOT mean risk provider/runtime unavailable.

Strategy-level NO_TRADE remains distinct.

Manual NEWS unsupported remains distinct.

============================================================
9. FINAL METRIC SEMANTICS
============================================================

TP-vs-SL Win Rate:

tp_hits / (tp_hits + sl_hits)

separately for:

TP1
TP2
TP3

Excluded:

NO_TRADE
UNAVAILABLE
OPEN
EXPIRED
AMBIGUOUS
INSUFFICIENT_DATA
outcome-ineligible observations

Zero denominator:

null / unavailable

Never:

0%
100%
NaN

Every rate must be structurally paired with sample size.

Signal Coverage:

outcome_eligible / total_candidate_opportunities

Zero denominator => null.

Never use total_evaluation_slots as the Signal Coverage denominator.

============================================================
10. RECONCILE THE REVIEW CHECKLIST
============================================================

Update:

reviews/OPTION_A_A10A_DESIGN_REVIEW_CHECKLIST.md

The original "Required external review" section still contains stale
D129-era wording.

Replace or update stale requirements so they describe the FINAL D131
design.

At minimum fix:

A. No-lookahead

Remove/replace the stale statement that no future candle can influence
risk at all.

Freeze the Stage A / Stage B distinction from §4 above.

B. Phase 7 reuse

REMOVE the stale requirement:

"Reusing app.backtest.barriers.resolve_target() is correct, and no second
resolver is introduced."

Replace it with:

- Phase 7 remains frozen and byte-identical;
- A10 owns historical-outcome-policy-v0.2 resolver;
- Phase 7 parity is mandatory on shared non-divergent cases;
- only the three accepted divergence classes are permitted.

C. Package boundary

REMOVE stale language saying the package "forks nothing" if that wording
would prohibit the accepted A10-owned resolver.

Replace with:

- features, strategies, AUTO router and risk formulas are reused;
- Phase 7 is not modified;
- A10 owns only the separately-versioned historical outcome-policy logic
  required by the accepted divergences;
- no private Phase 7 implementation function is imported/copied as an
  accidental dependency.

D. M1 window

Remove the unresolved choice about narrowing M1.

The final accepted decision is:

full uniform 2022-2024 window.

E. Signal-strength bins

Remove any "if used" review ambiguity.

Bins are OUT OF SCOPE for historical-evaluation-v0.2.

F. Partial-horizon / structurally-unresolvable language

Reflect D131:

SCALPING H4/D1 is NOT inherently structurally unresolvable.

Partial-horizon lower-timeframe observation applies.

Expected structurally_unresolvable count in v0.2 = 0.

============================================================
11. FINAL EXTERNAL REVIEW CHECKS
============================================================

After reconciling stale wording, complete the external review checklist
against the final D131 design.

Mark accepted items [x] only when genuinely supported by the final
design.

The final acceptance section must explicitly record:

- evidence-class contract accepted;
- causal model accepted;
- dataset protocol accepted;
- NEXT_BAR_OPEN divergence accepted;
- A10-owned outcome resolver accepted;
- Phase 7 parity contract accepted;
- first-class AMBIGUOUS accepted;
- partial-horizon policy accepted;
- population equations accepted;
- risk rejection semantics accepted;
- TP-vs-SL denominator accepted;
- Signal Coverage denominator accepted;
- sample-size semantics accepted;
- temporal breakdown/observation stream accepted;
- NEWS historical UNSUPPORTED disposition accepted;
- AUTO_NEWS_UNAVAILABLE accepted;
- deterministic ReportCore accepted;
- protected research isolation accepted;
- claim boundaries accepted.

Record final review:

P0 = 0
P1 = 0
P2 = 0

============================================================
12. ACCEPTANCE STATUS
============================================================

After checklist reconciliation and acceptance:

A10A =
DONE / ACCEPTED

A10 =
ACTIVE

A10B =
UNLOCKED / NEXT

A10 runtime =
NOT STARTED

Do NOT say A10 overall is complete.

A11-A14 remain:

LOCKED / FUTURE

Protected research remains:

R2C = LOCKED / DO NOT RUN
Phase 12B = LOCKED / DO NOT RUN
2025 MODEL PERFORMANCE = UNCONSUMED
2026 EXTERNAL HOLDOUT = UNTOUCHED

============================================================
13. FILES
============================================================

Update:

docs/A10_HISTORICAL_SIGNAL_EVALUATION_V2_DESIGN.md

Only acceptance/status wording if required.
Do NOT change frozen design semantics.

Update:

reviews/OPTION_A_A10A_DESIGN_REVIEW_CHECKLIST.md

This is the main reconciliation file.

Update:

docs/DECISIONS.md
docs/ROADMAP.md
CURRENT_PHASE.md
README.md

Create:

prompts/OPTION_A_A10A_ACCEPTANCE_CLOSEOUT_PROMPT.md

Save this prompt verbatim.

============================================================
14. NO RUNTIME CHANGE
============================================================

ZERO changes under:

services/engine/app/
services/engine/tests/
services/engine/alembic/
services/engine/research/
apps/web/

Especially:

services/engine/app/backtest/

must remain byte-identical.

No dataset.
No migration.
No API.
No UI.
No historical evaluation.
No historical result.

============================================================
15. NETWORK
============================================================

Alpha Vantage = 0
Binance live = 0
Gemini = 0
Vercel = 0

No secret inspection.

============================================================
16. VALIDATION
============================================================

Run:

git diff --check
git status --short
git diff --name-only

Mechanically prove docs/status/review/prompt-only scope.

Prove:

git diff d248a8fc98d2ac3c41ee8af5d3611e4d1371b08e -- \
  services/engine/app \
  services/engine/tests \
  services/engine/alembic \
  services/engine/research \
  apps/web

is empty.

Also prove:

services/engine/app/backtest

is unchanged.

============================================================
17. COMMIT / PUSH
============================================================

Suggested commit:

docs: accept A10A historical evaluation design

Push to origin/main.

Inspect resulting CI once.

Do not repeatedly poll.

============================================================
18. FINAL REPORT
============================================================

Return:

- starting SHA;
- acceptance SHA;
- changed files;
- D131 CI gate result;
- stale checklist items reconciled;
- final external review P0/P1/P2;
- final accepted A10A protocol summary;
- confirmation Phase 7 unchanged;
- confirmation runtime changes = 0;
- provider calls = 0;
- protected research status;
- A10A status;
- A10B status;
- resulting CI run/status after one check.

End exactly:

"A10A Historical Signal Evaluation v2 design is DONE / ACCEPTED.
A10B implementation is UNLOCKED / NEXT.
A10 runtime implementation has not started yet.
No historical performance result has been generated.
HISTORICAL_SIMULATED remains separate from FORWARD_OBSERVED.
Phase 7 remains frozen and byte-identical.
Protected research remains untouched."
