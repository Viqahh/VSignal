VSignal — D131 / A10A FINAL DESIGN HARDENING
Historical Outcome Resolver + Population Semantics

DOCUMENTATION / DESIGN ONLY.

Do NOT implement A10 runtime.
Do NOT download historical data.
Do NOT run historical evaluation.
Do NOT modify Phase 7 runtime.

============================================================
1. HARD START GATE
============================================================

Expected HEAD exactly:

7a75a3b8881bb1f75ab54ee818eead58b033863a

Expected D130 CI:

35693340901

Require:

- clean working tree;
- exact HEAD;
- CI belongs to exact HEAD;
- engine = completed / success;
- web = completed / success;
- overall CI = success.

If any gate fails:

STOP.
Do not edit.

============================================================
2. REVIEW STATUS
============================================================

D130 successfully closed all seven D129 findings.

However final external review found:

P0 = 0
P1 = 4
P2 = 1

A10A remains NOT ACCEPTED.

This task closes those findings only.

No runtime implementation.

============================================================
3. P1-1 — F-1: DO NOT MODIFY FROZEN PHASE 7
============================================================

D130 correctly discovered:

app.backtest.barriers.resolve_target()

cannot support all seven A10 timeframes because it resolves interval
seconds from the frozen v1 TIMEFRAME_SECONDS map.

D130 proposed three options and preferred injecting a new mapping into
the Phase 7 resolver.

REJECT that option.

Reason:

services/engine/app/backtest

is explicitly part of the historical research guards'
_FROZEN_LEGACY_PRODUCTION_PATHS.

Phase 7 must remain byte-identical.

Do NOT change:

services/engine/app/backtest/
services/engine/tests/backtest/

Do NOT modify the historical guards or move their baseline SHAs.

============================================================
4. FREEZE AN A10-OWNED OUTCOME RESOLVER
============================================================

historical-outcome-policy-v0.2 must own its own seven-timeframe
historical resolver inside the future sibling package:

services/engine/app/historical_evaluation/

Preferred future module:

outcomes.py

This is now an intentional, versioned A10 policy component.

It is NOT an in-place change to backtest-v0.1.

The A10 resolver must support:

M1
M5
M15
M30
H1
H4
D1

using accepted:

TIMEFRAME_SECONDS_V2

from app.trading_modes.

It must preserve the accepted open-first barrier semantics where A10 has
not explicitly diverged.

Do NOT import private Phase 7 functions such as:

_scan
_covering_slice
_resolve_ambiguous

Do NOT monkey-patch TIMEFRAME_SECONDS.

Do NOT mutate Phase 7.

============================================================
5. PHASE 7 PARITY CONTRACT
============================================================

Because A10 now owns its resolver, freeze mechanical parity tests for the
overlapping legacy semantics.

For:

M15
H1
H4

and cases where no intentional A10 divergence applies, compare the A10
resolver against:

app.backtest.barriers.resolve_target()

Require exact parity for:

- BUY target intrabar;
- SELL target intrabar;
- stop intrabar;
- target gap;
- stop gap;
- expiration;
- insufficient data;
- lower-timeframe target resolution;
- lower-timeframe stop resolution.

Intentional differences must be explicit and test-isolated:

1. unresolved ambiguity:
   Phase 7 => AMBIGUOUS_SL_FIRST / LOSS
   A10 => AMBIGUOUS

2. expanded timeframes:
   A10 supports M1/M5/M30/D1

3. partial-horizon observation:
   A10 can resolve before a base candle closes.

No other semantic divergence is permitted.

If a future implementation cannot prove parity, it fails review.

============================================================
6. P1-2 — PARTIAL-HORIZON COVERAGE RULE
============================================================

D130 says partial-horizon evidence must satisfy the accepted Phase 7
OHLC reconstruction requirement.

That is not valid when expiry occurs before the base candle closes.

Freeze two separate evidence-validation modes.

A. FULL-BASE-CANDLE AMBIGUITY ESCALATION

When a complete base candle exists and contains both barriers:

lower-timeframe evidence may resolve it only when the lower series fully
reconstructs the complete base candle:

- exact temporal coverage;
- expected count;
- lower first open == base open;
- lower final close == base close;
- max lower high == base high;
- min lower low == base low.

This preserves Phase 7's accepted consistency rule.

B. PARTIAL-HORIZON OBSERVATION

When:

expires_at < first base candle close

there is intentionally NO complete base candle to reconstruct.

For this path do NOT require OHLC reconstruction against an unfinished
base candle.

Instead require authoritative lower-timeframe evidence to cover the
evaluation interval exactly.

Freeze:

first lower open_time == entry_time
last lower close_time == expires_at
every lower candle has canonical interval spacing
no gaps
no overlap
all candles belong to the same symbol/provider
expected_count =
  (expires_at - entry_time) / lower_timeframe_seconds

Use the finest accepted timeframe that can represent the interval
exactly, preferring M1.

If exact complete coverage is unavailable:

INSUFFICIENT_DATA.

The lower candles remain outcome evidence only.

They never affect:

features
strategy
AUTO
risk geometry

============================================================
7. P1-3 — FIX THE POPULATION DENOMINATORS
============================================================

D130 currently says:

warmup_excluded observations are NOT opportunities

but also:

total_candidate_opportunities =
warmup_excluded
+ warmup_excluded_gap
+ analysis_available
+ analysis_unavailable

Those statements contradict each other.

Freeze separate concepts.

A. PRE-OPPORTUNITY EVALUATION SLOTS

Optional diagnostic count:

total_evaluation_slots

This may include:

warmup_excluded
warmup_excluded_gap
candidate opportunities

Exact reconciliation:

total_evaluation_slots
=
warmup_excluded
+ warmup_excluded_gap
+ total_candidate_opportunities

B. HISTORICAL DECISION OPPORTUNITIES

Only feature-ready, post-warmup opportunities enter:

total_candidate_opportunities

Exact reconciliation:

total_candidate_opportunities
=
analysis_available
+ analysis_unavailable

This is the population used as the denominator for Signal Coverage.

Warm-up exclusions:

- remain auditable;
- are reported;
- are NOT decision opportunities;
- never enter Signal Coverage denominator;
- never enter TP-vs-SL denominator.

Use terminology consistently throughout the design, report contract,
tests and checklist.

============================================================
8. P1-4 — RISK REJECTION IS NOT RISK UNAVAILABLE
============================================================

D130 conflates:

a risk evaluation that legitimately rejects a directional setup

with:

risk unavailable.

Fix this.

Accepted risk-v0.3 may return a valid non-actionable result with stable
risk reasons such as:

ATR_TOO_SMALL
STOP_TOO_WIDE

This is an evaluated risk rejection.

It is NOT equivalent to:

RISK_SCENARIO_UNAVAILABLE.

Freeze the historical Stage-B categories.

For an analysis-available directional strategy decision:

1. If NEXT_BAR_OPEN does not exist:

REFERENCE_ENTRY_UNAVAILABLE

2. Else run accepted risk-v0.3.

If the final risk decision is directional and contains every required
authoritative field:

entry
stop
TP1
TP2
TP3
expires_at

then:

outcome_eligible = true

3. If risk-v0.3 returns a legitimate non-actionable plan:

final risk direction = NO_TRADE
and/or an accepted rejection reason such as
ATR_TOO_SMALL / STOP_TOO_WIDE

classify:

RISK_REJECTED

Preserve the exact accepted risk reason code.

This is:

analysis available
strategy directional
outcome ineligible
risk evaluated successfully

It is NOT "risk unavailable".

4. Manual NEWS / true analysis-unavailable remains separate.

NO_TRADE from the strategy itself also remains separate and must never be
misclassified as RISK_REJECTED.

============================================================
9. FREEZE SIMPLE POPULATION RECONCILIATION
============================================================

Use mutually-exclusive partitions.

Pre-opportunity:

total_evaluation_slots
=
warmup_excluded
+ warmup_excluded_gap
+ total_candidate_opportunities

Candidate opportunities:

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

Global outcome-ineligible count, if retained:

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

This identity must hold exactly.

Do not use:

RISK_SCENARIO_UNAVAILABLE

as a bucket unless a genuinely distinct deterministic failure mode exists
and is explicitly justified.

Do not create a bucket merely because the risk engine returned NO_TRADE.

Per target:

tp_hit
+ sl_hit
+ expired
+ ambiguous
+ insufficient_data
+ open
=
outcome_eligible

Outcome-ineligible observations have NO target state.

============================================================
10. SIGNAL COVERAGE
============================================================

Freeze exact product metric:

Signal Coverage
=
outcome_eligible / total_candidate_opportunities

or, if the accepted A7 wording requires a differently named numerator,
state the exact equivalent explicitly.

Zero denominator => null.

Always pair with:

numerator
denominator
sample size / count context.

Do not use total_evaluation_slots as the Signal Coverage denominator.

============================================================
11. P2-1 — TIME INTERVAL NOTATION
============================================================

Remove ambiguous wording such as:

"half-open [entry_time, expires_at]"

Freeze bar inclusion mechanically.

For lower-timeframe outcome evidence include a candle iff:

candle.open_time >= entry_time

AND

candle.close_time <= expires_at

For exact partial-horizon coverage:

first.open_time == entry_time
last.close_time == expires_at

This means evidence occurring within the final included candle up to its
close at expires_at is part of the frozen horizon.

Do not rely on ambiguous bracket notation.

============================================================
12. LOWER-TIMEFRAME ORDER
============================================================

Keep D130's finest-first policy.

Frozen map:

D1  -> (M1, M5, M15, M30, H1, H4)
H4  -> (M1, M5, M15, M30, H1)
H1  -> (M1, M5, M15, M30)
M30 -> (M1, M5, M15)
M15 -> (M1, M5)
M5  -> (M1,)
M1  -> ()

But this map belongs to:

historical-outcome-policy-v0.2

not Phase 7.

============================================================
13. KEEP ALL PREVIOUSLY ACCEPTED D130 DECISIONS
============================================================

Preserve:

- two-stage DecisionSnapshot / OutcomeSetup causality;
- HISTORICAL_SIMULATED only;
- uniform 2022-01-01Z -> 2025-01-01Z window;
- M1 full window, streaming/chunking later;
- first-class AMBIGUOUS;
- manual NEWS = HISTORICAL_NEWS_UNSUPPORTED;
- AUTO = explicit AUTO_NEWS_UNAVAILABLE degradation;
- signal-strength bins OUT OF SCOPE;
- date/time observation identity;
- deterministic ReportCore / optional non-authoritative envelope;
- gaps partition into contiguous validated segments;
- no global VSignal accuracy number;
- every rate paired with sample size;
- protected research isolation.

============================================================
14. UPDATE FUTURE IMPLEMENTATION TEST MATRIX
============================================================

Add design-only tests for:

A10 resolver seven-timeframe support

no KeyError for:
M1/M5/M30/D1 ambiguity cases

Phase 7 resolver byte-identical

historical research guard remains green

A10-vs-Phase7 parity on shared non-divergent cases

explicit AMBIGUOUS divergence

partial-horizon exact M1 coverage

partial-horizon incomplete coverage => INSUFFICIENT_DATA

partial horizon does NOT require reconstruction of unfinished base OHLC

warmup exclusions excluded from candidate-opportunity count

total_evaluation_slots reconciliation

candidate-opportunity reconciliation

risk STOP_TOO_WIDE => RISK_REJECTED

risk ATR_TOO_SMALL => RISK_REJECTED

strategy NO_TRADE != RISK_REJECTED

manual NEWS unavailable != risk rejection

outcome-ineligible => targets absent

target-state sum == outcome_eligible

Do NOT implement tests in D131.

============================================================
15. PACKAGE BOUNDARY
============================================================

Update the future package design accordingly:

services/engine/app/historical_evaluation/
  domain.py
  dataset.py
  opportunities.py
  replay.py
  outcomes.py
  aggregation.py
  report.py
  errors.py

outcomes.py owns historical-outcome-policy-v0.2.

It may reuse stable public primitives such as:

Candle
TIMEFRAME_SECONDS_V2
canonical Decimal serialization
accepted strategy/risk public contracts

It must not mutate or depend on private functions from the frozen
Phase 7 implementation.

============================================================
16. FILES
============================================================

Update:

docs/A10_HISTORICAL_SIGNAL_EVALUATION_V2_DESIGN.md
reviews/OPTION_A_A10A_DESIGN_REVIEW_CHECKLIST.md
docs/DECISIONS.md

Update:

docs/ROADMAP.md
CURRENT_PHASE.md
README.md

only if needed for truthful status/summary.

Create:

prompts/OPTION_A_A10A_FINAL_DESIGN_HARDENING_PROMPT.md

Save this prompt verbatim.

============================================================
17. STATUS
============================================================

After D131:

A9 = DONE / ACCEPTED

A10 = ACTIVE / DESIGN

A10A = FINAL_DESIGN_REVIEW_PENDING

A10 runtime = NOT STARTED

Do NOT mark A10A accepted.

A11-A14 remain LOCKED / FUTURE.

============================================================
18. PROTECTED PATHS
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

Do not alter historical guard baselines.

============================================================
19. NETWORK
============================================================

Alpha Vantage = 0
Binance live = 0
Gemini = 0
Vercel = 0

No secret inspection.

============================================================
20. VALIDATION
============================================================

Run:

git diff --check
git status --short
git diff --name-only

Mechanically prove documentation-only scope.

Also prove:

git diff <START_SHA> -- services/engine/app/backtest

is empty.

============================================================
21. COMMIT / PUSH
============================================================

Suggested commit:

docs: finalize A10 historical evaluation design

Push to origin/main.

Inspect resulting CI once.

Do not repeatedly poll.

============================================================
22. FINAL REPORT
============================================================

Return:

- starting SHA;
- D131 SHA;
- changed files;
- F-1 resolution;
- proof Phase 7/backtest remains untouched;
- final A10-owned resolver design;
- Phase 7 parity matrix;
- partial-horizon validation rule;
- final population equations;
- risk rejection semantics;
- Signal Coverage denominator;
- final lower-timeframe map;
- preserved D130 decisions;
- protected-research proof;
- provider calls = 0;
- runtime changes = 0;
- CI run/status after one check.

End exactly:

"A10A final design hardening is complete and submitted for acceptance.
Phase 7 remains frozen and byte-identical.
A10 runtime has not started.
No historical performance result was generated.
HISTORICAL_SIMULATED remains separate from FORWARD_OBSERVED.
Protected research remains untouched."
