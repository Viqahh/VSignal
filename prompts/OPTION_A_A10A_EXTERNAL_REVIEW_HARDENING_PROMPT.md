VSignal — D130 / A10A EXTERNAL REVIEW HARDENING
Historical Signal Evaluation v2 Design

This is DOCUMENTATION / DESIGN HARDENING ONLY.

Do NOT implement A10 runtime.
Do NOT download historical data.
Do NOT run historical evaluation.
Do NOT call Binance, Alpha Vantage, Gemini, or production Vercel.

============================================================
1. HARD START GATE
============================================================

Expected HEAD exactly:

3240e4b3c3d8141ef5283cf9ebc58566a73aed72

Expected D129 CI run:

35692341375

Before editing:

git status --short
git rev-parse HEAD

Require:

- clean tree;
- exact HEAD;
- CI run belongs to exact HEAD;
- engine = completed / success;
- web = completed / success;
- overall CI = success.

If any condition fails:

STOP.

Do not edit.

============================================================
2. REVIEW VERDICT
============================================================

D129 mechanical scope review:

PASS.

Exactly one docs/design commit.
No runtime/test/migration/research changes.

External design review:

P0 = 0
P1 = 4
P2 = 3

A10A is NOT accepted yet.

This task must close the findings below without starting runtime work.

============================================================
3. P1-1 — CAUSAL DECISION SNAPSHOT VS NEXT_BAR_OPEN
============================================================

D129 currently states:

- reference_time = C_k;
- immutable simulated analysis snapshot is produced first;
- prefix invariance compares dataset truncated at k with full dataset;
- risk creation is at C_k;
- historical reference entry = k+1.open.

These statements are not mechanically compatible if the "analysis
snapshot" already contains risk geometry requiring k+1.open.

Freeze TWO distinct causal stages.

A. HistoricalDecisionSnapshot

Produced at C_k.

May use only:

candles <= k
FeatureRow at k
manual strategy evaluation or AUTO routing
strategy decision
requested_strategy_family
selected_strategy_family
routing audit when AUTO
analysis candle identity
versions

MUST NOT consume:

k+1.open
k+1.high
k+1.low
k+1.close
k+1.volume
or any later candle.

Prefix invariance applies to THIS snapshot.

Dataset truncated immediately after candle k must produce the exact same
HistoricalDecisionSnapshot as the full dataset.

B. HistoricalOutcomeSetup

Created only after HistoricalDecisionSnapshot exists.

It receives:

the immutable HistoricalDecisionSnapshot
AND
the authoritative historical NEXT_BAR_OPEN reference entry only.

For a contiguous series:

entry_time = k+1.open_time = C_k

but this is still a second logical stage.

Risk v0.3 is evaluated at this stage from:

accepted historical decision context
accepted analysis features/candle
NEXT_BAR_OPEN reference entry
accepted trading-style horizon

Do not call this future information part of the Decision Snapshot.

Freeze a test:

- mutating k+1 high/low/close/volume and every later candle cannot alter
  HistoricalDecisionSnapshot or risk geometry;
- changing only k+1.open may alter risk geometry/reference entry but must
  never alter the already-produced strategy decision or AUTO selection.

Update terminology everywhere consistently.

============================================================
4. P1-2 — OUTCOME ELIGIBILITY / TARGET STATE RECONCILIATION
============================================================

D129 currently says:

missing k+1 =>
not outcome eligible

but also:

every target = INSUFFICIENT_DATA

while reconciliation says target states sum to outcome_eligible.

Fix this.

Freeze:

If required reference entry or required risk fields do not exist:

outcome_eligible = false

reason includes an explicit stable eligibility reason such as:

REFERENCE_ENTRY_UNAVAILABLE
RISK_SCENARIO_UNAVAILABLE
or another design-frozen equivalent.

Such an observation:

- remains part of the historical opportunity population;
- remains visible in coverage counts;
- enters outcome_ineligible;
- MUST NOT have TP1/TP2/TP3 outcome states;
- MUST NOT contribute INSUFFICIENT_DATA target counts;
- MUST NOT enter any TP-vs-SL or target-state denominator.

Represent target outcomes as absent / None for outcome-ineligible
observations.

Reserve target-level INSUFFICIENT_DATA for an observation where:

- the historical decision exists;
- reference entry exists;
- risk scenario / target geometry exists;
- the observation is otherwise outcome eligible;
- but future authoritative market evidence is incomplete for resolution.

Then freeze exact reconciliation equations for:

candidate opportunity population

and

target outcome population.

The equations must be mutually possible.

============================================================
5. P1-3 — DATE/TIME WINDOW BREAKDOWN
============================================================

Accepted A7 requires performance breakdown/filtering by date/time window.

D129 omitted it from §15.

Add it.

Do not build A12 UI.

Freeze an A10 observation-level temporal identity sufficient for future
A12 filtering.

At minimum every historical observation must retain:

analysis_candle_open_time
analysis/reference time

in UTC.

The future A10 artifact/report design must make it possible to aggregate
the same frozen observations over arbitrary sub-windows without rerunning
or changing strategy decisions.

Prefer:

a deterministic HistoricalObservation record/stream used as the source
for aggregate reports

rather than attempting to pre-materialize every possible time-window
combination.

The summary report may additionally include fixed UTC calendar-year
breakdowns:

2022
2023
2024

but those are not a substitute for retaining observation timestamps.

Add date/time window to the required breakdown/filter contract.

============================================================
6. P1-4 — PARTIAL-HORIZON OUTCOME OBSERVATION
============================================================

Remove the statement that:

SCALPING + H4
SCALPING + D1

are inherently / structurally unresolvable.

That is an artifact of Phase 7's base-candle
close_time <= expires_at scan, not an absence of authoritative market
evidence.

A8 accepts every TradingStyle × Timeframe pair.

A10 has lower-timeframe authoritative datasets available.

Freeze a historical v0.2 rule:

If expiry occurs before the first complete BASE-timeframe candle closes,
A10 must attempt deterministic lower-timeframe observation over:

[entry_time, expires_at]

using authoritative accepted lower-timeframe candles.

Do NOT recompute:

features
strategy
AUTO routing
risk geometry

on the lower timeframe.

Lower-timeframe candles are outcome evidence only.

If sufficiently granular authoritative data fully covers the partial
horizon:

resolve barriers from that evidence.

If it does not fully cover the horizon:

INSUFFICIENT_DATA.

Only call something structurally_unresolvable if no accepted
authoritative observation granularity can represent the frozen horizon.

With accepted M1 data, SCALPING H4/D1 must therefore NOT be globally
classified as structurally unresolvable.

Update counts/tests/report language accordingly.

============================================================
7. P2-1 — LOWER-TIMEFRAME PREFERENCE
============================================================

Phase 7 resolve_target() does not recursively descend through finer
timeframes once a fully covering lower candidate has been chosen and is
itself ambiguous.

Therefore freeze A10's candidate order finest-first.

Use:

D1  -> (M1, M5, M15, M30, H1, H4)
H4  -> (M1, M5, M15, M30, H1)
H1  -> (M1, M5, M15, M30)
M30 -> (M1, M5, M15)
M15 -> (M1, M5)
M5  -> (M1,)
M1  -> ()

This order is for outcome evidence only.

A candidate is usable only when temporal coverage and accepted OHLC
consistency requirements pass.

If the finest candidate is unavailable/inconsistent, the next candidate
may be tried.

Do not modify Phase 7's frozen map.

============================================================
8. P2-2 — MANUAL NEWS POPULATION SEMANTICS
============================================================

Keep the D129 disposition:

historical NEWS = UNSUPPORTED in historical-evaluation-v0.2.

But remove ambiguity created by saying every 4×7×4×6 combination is
evaluated while manual NEWS metrics are absent.

Freeze exact behavior:

Manual NEWS requests still create candidate historical opportunities.

For those opportunities:

requested_strategy_family = NEWS

analysis status = UNAVAILABLE

stable reason =
HISTORICAL_NEWS_UNSUPPORTED
(or another exact design-frozen identifier)

selected_strategy_family = NEWS if that is required by the accepted
manual-request identity contract

no directional decision
no risk scenario
outcome_eligible = false
no target outcomes
no TP-vs-SL metric contribution

They remain visible in:

total candidate opportunities
analysis unavailable
outcome ineligible

so coverage remains honest.

AUTO:

uses the accepted provider-neutral NewsRoutingContext with:

status = UNAVAILABLE
eligible_for_auto = false
degradation_reason = HISTORICAL_NEWS_UNSUPPORTED

and remains explicitly labeled:

AUTO_NEWS_UNAVAILABLE.

Do not modify the accepted AUTO router.

============================================================
9. P2-3 — DETERMINISTIC REPORT VS generated_at
============================================================

D129 requires:

same input => byte-identical report

but also allows a non-deterministic generated_at field.

Separate these concepts.

Freeze:

HistoricalEvaluationReportCore

= deterministic canonical content

and, if needed:

HistoricalEvaluationEnvelope

= core + non-authoritative operational metadata such as generated_at.

evaluation_identity and dataset/report hashes use CORE only.

Same input must produce byte-identical CORE serialization.

generated_at:

- must never influence evaluation identity;
- must never influence any metric;
- must never influence any hash;
- is not part of the deterministic reproducibility assertion.

Alternatively remove generated_at entirely.

============================================================
10. RESOLVE D129 OPEN QUESTIONS NOW
============================================================

Freeze these external-review decisions.

A. Dataset window

KEEP the same uniform window for ALL seven timeframes:

2022-01-01T00:00:00Z inclusive
2025-01-01T00:00:00Z exclusive

Do NOT shorten M1 separately.

Reason:

- same evidence window across timeframes;
- no result-dependent narrowing;
- avoids incomparable timeframe populations.

Future implementation must use streaming/chunking/bounded-memory
aggregation for M1.

Do not materialize the Cartesian fan-out unnecessarily in memory.

This is an engineering optimization only; semantics stay identical.

B. AMBIGUOUS

ACCEPT the first-class AMBIGUOUS divergence.

Unknown ordering is excluded from TP-vs-SL rather than coerced into a
loss.

backtest-v0.1 remains unchanged.

C. Lower-timeframe map

Use the finest-first map from §7 of this hardening task.

D. Structurally unresolvable

Replace the H4/D1 Scalping classification per §6.

E. Signal-strength bins

OUT OF SCOPE for historical-evaluation-v0.2.

Remove the proposed bins.

A later separately-reviewed version may add them before seeing results
for that version.

Do not add signal-strength breakdown to v0.2.

F. Historical NEWS

UNSUPPORTED = ACCEPTED DESIGN DECISION.

Manual NEWS is unavailable as specified above.
AUTO uses explicit historical NEWS degradation.

============================================================
11. GAP / SEGMENT CLARIFICATION
============================================================

D129 correctly forbids filling/interpolation.

Clarify how accepted market-data sequence validation coexists with
recorded gaps.

The A10 dataset builder must:

- discover and record discontinuities;
- partition a symbol/timeframe series into contiguous validated segments
  when needed;
- run accepted candle validation within each contiguous segment;
- never concatenate across a gap for feature warm-up;
- never let an opportunity warm-up span a gap;
- never pretend a later candle is the missing next bar.

Outcome evaluation crossing a gap:

if the missing interval could contain unobserved barrier evidence before
the outcome resolves, return INSUFFICIENT_DATA.

Do not fabricate what happened inside the gap.

============================================================
12. UPDATE THE FUTURE TEST MATRIX
============================================================

Update the design-only tests to include:

- DecisionSnapshot prefix invariance independent of k+1;
- risk geometry depends only on snapshot + k+1.open;
- k+1 H/L/C/V mutation cannot alter decision/risk geometry;
- outcome-ineligible observations have no target outcomes;
- target-state reconciliation excludes ineligible observations;
- arbitrary time-window aggregation from retained UTC analysis times;
- H4/D1 Scalping partial-horizon resolution using lower-TF evidence;
- incomplete partial-horizon coverage => INSUFFICIENT_DATA;
- finest-first lower-timeframe preference;
- manual NEWS opportunity unavailable semantics;
- AUTO_NEWS_UNAVAILABLE semantics;
- deterministic ReportCore despite envelope generated_at;
- contiguous-segment/gap handling;
- full uniform 2022-2024 window identity.

No tests implemented in D130.

============================================================
13. FILES TO UPDATE
============================================================

Update:

docs/A10_HISTORICAL_SIGNAL_EVALUATION_V2_DESIGN.md
reviews/OPTION_A_A10A_DESIGN_REVIEW_CHECKLIST.md
docs/DECISIONS.md

Update ROADMAP / CURRENT_PHASE / README only if needed for truthful status
or to remove a now-invalid D129 design statement.

Create:

prompts/OPTION_A_A10A_EXTERNAL_REVIEW_HARDENING_PROMPT.md

Save this prompt verbatim.

============================================================
14. STATUS
============================================================

After D130:

A9 = DONE / ACCEPTED

A10 = ACTIVE / DESIGN

A10A = EXTERNAL_REVIEW_HARDENED / REVIEW_PENDING
or equivalent.

A10A is NOT yet finally accepted by this task.

A10 runtime = NOT STARTED

A11-A14 = LOCKED / FUTURE

Protected research unchanged.

============================================================
15. PROTECTED PATHS
============================================================

ZERO changes under:

services/engine/app/
services/engine/tests/
services/engine/alembic/
services/engine/research/
apps/web/

No migration.
No API.
No UI.
No dataset.
No historical result.

============================================================
16. NETWORK
============================================================

Alpha Vantage = 0
Binance live = 0
Gemini = 0
Vercel = 0

No secret inspection.

============================================================
17. VALIDATION
============================================================

Run:

git diff --check
git status --short
git diff --name-only

Mechanically prove documentation-only scope.

============================================================
18. COMMIT / PUSH
============================================================

Suggested commit:

docs: harden A10 historical evaluation design

Push to origin/main.

Inspect resulting CI once.

Do not repeatedly poll.

============================================================
19. FINAL REPORT
============================================================

Return:

- starting SHA;
- hardening SHA;
- changed files;
- closure of P1-1 through P1-4;
- closure of P2-1 through P2-3;
- final causal two-stage model;
- final outcome eligibility/reconciliation equations;
- final partial-horizon rule;
- final lower-timeframe map;
- final manual NEWS/AUTO NEWS semantics;
- final deterministic report/envelope rule;
- final uniform dataset window;
- signal-strength-bin disposition;
- gap/segment semantics;
- protected-research proof;
- provider call counts = 0;
- runtime changes = 0;
- CI run/status after one check.

End exactly:

"A10A external-review hardening is complete and submitted for final
design acceptance.
A10 runtime has not started.
No historical performance result was generated.
HISTORICAL_SIMULATED remains separate from FORWARD_OBSERVED.
Protected research remains untouched."
