You are working in the VSignal repository:

https://github.com/Viqahh/VSignal

TASK
D106 / A7 — Supervisor Accuracy & Trading-Mode Expansion:
PRODUCT-CONTRACT REBASELINE ONLY.

This is a DOCUMENTATION / STATUS task.

DO NOT implement runtime functionality.

The goal is to rebaseline the future VSignal product roadmap after the
supervisor requested:

- signal accuracy / win-rate statistics;
- TP / SL outcome statistics;
- M1 / M5 / M15 / M30 / H1 / H4 / D1;
- Scalping / Day Trading / Swing Trading / Position Trading;
- Trend Following;
- Mean Reversion / Counter-Trend;
- Breakout;
- News Trading;
- Algo / Quantitative trading;
- performance statistics inside the application.

The specification must remove ambiguity before any implementation begins.

============================================================
0. TOKEN / QUOTA DISCIPLINE
============================================================

Keep this task narrow.

Do NOT:
- scan or reread the entire repository;
- run the full engine test suite;
- run the full web test suite;
- run Playwright;
- run builds unless a documentation-only mechanical check makes it necessary;
- call Binance;
- call Gemini;
- access any external provider;
- rebuild datasets;
- run research;
- inspect unconsumed holdout results;
- implement any A8+ functionality.

Use targeted reads/searches only.

Do not create speculative implementation detail where this task only needs
a product contract.

Do not duplicate accepted documentation unnecessarily.

============================================================
1. STARTING STATE — VERIFY BEFORE EDITING
============================================================

Expected starting HEAD:

abc4c583768a2025b191ca4a8bd88bad8d4ab169

This is the D105 A6 acceptance-closeout head.

Before doing anything:

1. Run:
   git status --short
   git rev-parse HEAD

2. Require:
   - clean working tree;
   - HEAD exactly equals the SHA above.

If either condition fails:
STOP.
Do not edit.
Report the mismatch.

A0–A6 are already DONE / ACCEPTED.

A6 acceptance history D103/D104/D105 must remain historically true.

No A7 executable implementation has started.

Current A7 was only a future/unimplemented
"Production Hardening" roadmap phase.

============================================================
2. READ ONLY THE MINIMUM RELEVANT BASELINE
============================================================

Read these first:

- CURRENT_PHASE.md
- README.md
- docs/ROADMAP.md
- docs/DECISIONS.md
- docs/A6_DAILY_SCANNER.md

Then inspect only the specific existing contracts needed to prevent
contradiction:

- services/engine/app/market_data/symbols.py
- services/engine/app/risk/config.py
- services/engine/app/backtest/config.py
- services/engine/app/backtest/models.py
- services/engine/app/backtest/metrics.py
- apps/web/lib/product/constants.ts

You may use targeted grep/search for exact references to:
- A7
- Production Hardening
- TIMEFRAME_SECONDS
- TIMEFRAME_STYLE
- backtest-v0.1
- win_rate
- R2C
- Phase 12B
- 2025 MODEL PERFORMANCE
- 2026 EXTERNAL HOLDOUT

Do NOT broad-read research result files.

Do NOT open or consume any previously protected holdout result.

============================================================
3. FACTS THAT MUST BE PRESERVED
============================================================

Current accepted implementation supports only:

M15 / H1 / H4

Current accepted style behavior is derived from timeframe:

M15 -> SCALPING
H1  -> DAY_TRADE
H4  -> SWING

This is frozen behavior of the accepted v0.1 contracts.

Do NOT modify those runtime contracts in A7.

`risk-v0.1` remains frozen.

`backtest-v0.1` remains frozen.

Existing backtest semantics remain historically unchanged.

In particular, do NOT retroactively redefine the meaning of the existing
backtest `win_rate`.

A7 defines the successor product contract only.

============================================================
4. EXTERNAL RESEARCH BASIS ALREADY ESTABLISHED
============================================================

Do NOT perform additional web research for this task.

Use these already-established facts as design inputs:

1. Binance Spot Kline API supports all requested provider intervals:
   1m, 5m, 15m, 30m, 1h, 4h, 1d.

2. Historical/simulated performance and actually observed forward
   performance must be presented as different evidence classes.

This separation is an evidence-integrity/product principle.

Do NOT make jurisdiction-specific legal-compliance claims.

============================================================
5. D106 DECISION
============================================================

Append a new D106 decision to docs/DECISIONS.md.

D106 must state that a NEW supervisor requirement arrived only after
A6 had been accepted.

Therefore:

A0–A6 remain untouched and accepted.

The future product roadmap is rebaselined BEFORE A7 executable work begins.

The previously planned but unimplemented
"A7 — Production Hardening"
is resequenced to A13.

Historical documents that accurately said
"A7 Production Hardening"
before D106 are historical evidence and MUST NOT be rewritten merely
to pretend that they always used the new numbering.

Living/current roadmap/status documents may be updated to the new sequence.

The new sequence is:

A7  — Product Contract Rebaseline:
      Accuracy, Trading Modes & Evidence Semantics

A8  — Multi-Timeframe + Trading-Style Engine v2

A9  — Multi-Strategy Engine + Deterministic Auto Router

A10 — Historical Signal Evaluation v2

A11 — Forward Signal Lifecycle & Outcome Tracking

A12 — Performance Analytics + Product UI

A13 — Production Hardening & Operational Runtime

A14 — Supervisor UAT / Final Product Acceptance

A7 is documentation/specification only.

After this task:
A7 = REVIEW_PENDING

Do NOT mark A7 DONE / ACCEPTED.
External review is required first.

A8+ = LOCKED / FUTURE pending A7 acceptance.

============================================================
6. CREATE THE A7 CONTRACT SPEC
============================================================

Create:

docs/A7_SUPERVISOR_ACCURACY_EXPANSION_SPEC.md

Use a compact but precise structure.

The document must define all of the following.

------------------------------------------------------------
6.1 Product purpose
------------------------------------------------------------

State that the supervisor wants VSignal to answer TWO separate questions:

1. What signal / trade setup is VSignal producing?
2. How have comparable VSignal signals actually performed?

The second question must be evidence-based.

Do not describe VSignal as a validated autonomous predictor.

Do not create a profitability claim.

------------------------------------------------------------
6.2 Three independent dimensions
------------------------------------------------------------

Explicitly separate:

A. Trading Style
B. Timeframe
C. Strategy Family

They are NOT synonyms.

Examples:

DAY_TRADE + M15 + BREAKOUT = valid concept.

SWING + H4 + TREND_FOLLOWING = valid concept.

SCALPING and BREAKOUT must never appear as sibling values of one enum.

------------------------------------------------------------
6.3 Future canonical timeframe universe
------------------------------------------------------------

Specify the requested VSignal v0.2 timeframe universe:

M1
M5
M15
M30
H1
H4
D1

Document provider mappings:

M1  -> Binance 1m
M5  -> Binance 5m
M15 -> Binance 15m
M30 -> Binance 30m
H1  -> Binance 1h
H4  -> Binance 4h
D1  -> Binance 1d

This is a FUTURE v0.2 contract.

Do NOT modify current `TIMEFRAME_SECONDS` in A7.

------------------------------------------------------------
6.4 TradingStyle v0.2
------------------------------------------------------------

[SUPERSEDED MID-TASK — see the correction appended at the end of this
file. The corrected authoritative rule is: TradingStyle and Timeframe
are fully independent dimensions, with NO compatibility matrix and ALL
4x7 combinations valid. The compatibility-matrix text originally here
is intentionally omitted from this saved prompt's body since it was
superseded before being applied to any artifact — see the correction.]

------------------------------------------------------------
6.5 StrategyFamily v0.2
------------------------------------------------------------

Define:

AUTO
TREND_FOLLOWING
MEAN_REVERSION
BREAKOUT
NEWS
SYSTEMATIC_QUANT

Required semantic boundaries:

TREND_FOLLOWING:
technical strategy family for following an established trend.

MEAN_REVERSION:
technical strategy family for reversion/counter-trend conditions.

BREAKOUT:
technical strategy family for confirmed support/resistance/range escape.

NEWS:
event-aware strategy family.

A future NEWS implementation MUST rely on an authoritative structured
event/news provider.

Gemini/LLM must never invent the existence, timestamp, importance,
asset impact, or contents of a market event and make it authoritative.

If required authoritative news/event data are unavailable,
NEWS must degrade explicitly rather than silently becoming an LLM guess.

SYSTEMATIC_QUANT:
initial v0.2 meaning is deterministic/rules-based systematic analysis.

It must NOT be described as:
- a validated ML trading model;
- AI-predicted profitability;
- a validated quantitative edge.

Existing R2 research does not support such a claim.

AUTO:
future deterministic strategy-family router.

AUTO must select among eligible implemented strategy families using
server-owned deterministic state/rules.

LLM may EXPLAIN the selected strategy later.

LLM must NOT be the authoritative strategy selector.

Do NOT define the actual formulas for these strategies in A7.
That belongs to A9.

------------------------------------------------------------
6.6 Historical vs forward evidence
------------------------------------------------------------

Define TWO non-interchangeable evidence classes:

HISTORICAL_SIMULATED

and

FORWARD_OBSERVED

HISTORICAL_SIMULATED:
signals/setups evaluated using past market data under a versioned
historical evaluation protocol.

FORWARD_OBSERVED:
an immutable signal was generated first, then subsequent real market
data was observed to determine its later outcome.

These MUST NOT be silently pooled into one global "win rate".

The UI must eventually label them separately.

Historical results must never be presented as if they were actual
forward-observed signal performance.

Do not describe this rule as jurisdiction-specific legal compliance.

It is an evidence-integrity requirement.

------------------------------------------------------------
6.7 Forward signal identity
------------------------------------------------------------

Specify that future A11 signals require an immutable server-owned
snapshot identity.

At minimum the future conceptual snapshot must preserve:

signal_id
symbol
timeframe
trading_style
strategy_family
direction
analysis/reference timestamp
entry/reference-entry data when applicable
stop loss when applicable
TP1
TP2
TP3
expires_at / horizon identity when applicable
strategy version
feature version
risk version
outcome-policy version

Do NOT design the database schema in A7.

Do NOT decide exact column types.

Do NOT add a migration.

The requirement is semantic identity, not storage implementation.

------------------------------------------------------------
6.8 Outcome semantics
------------------------------------------------------------

Do not reduce a multi-target signal to one vague WIN/LOSS field.

Future measurement must support TP1 / TP2 / TP3 separately.

Example:

TP1 may be reached,
then price may reverse and hit SL before TP2.

Therefore a signal may have:

TP1 = TP_HIT
TP2 = SL_HIT
TP3 = SL_HIT

For FORWARD_OBSERVED measurement, define conceptual target states:

OPEN
TP_HIT
SL_HIT
EXPIRED
AMBIGUOUS
INSUFFICIENT_DATA

Important:

If available data proves both TP and SL occurred in one interval but
does not prove their ordering, do NOT invent which came first.

The future evaluator should seek sufficiently granular authoritative
market data where possible.

If ordering still cannot be established:
AMBIGUOUS is valid forward-observation evidence.

Do not rewrite the accepted `backtest-v0.1`
LOWER_TIMEFRAME_THEN_SL_FIRST policy.

Historical v0.1 remains frozen.

A10 will define a separately-versioned historical v0.2 ambiguity policy.

------------------------------------------------------------
6.9 Metric semantics
------------------------------------------------------------

The word "accuracy" is too ambiguous to be a metric name by itself.

Freeze explicit future product metrics.

Primary supervisor metric:

TP-vs-SL Win Rate

Formula:

tp_hits / (tp_hits + sl_hits)

Only resolved TP-vs-SL outcomes belong in that denominator.

OPEN, EXPIRED, AMBIGUOUS, and INSUFFICIENT_DATA are excluded from the
TP-vs-SL denominator and reported separately.

Also define:

Resolution Rate =
(tp_hits + sl_hits) /
(tp_hits + sl_hits + expired + ambiguous)

Expired Rate =
expired /
(tp_hits + sl_hits + expired + ambiguous)

Ambiguous Rate =
ambiguous /
(tp_hits + sl_hits + expired + ambiguous)

Forward Open Count =
currently unresolved forward-observed target outcomes

Insufficient Data Count =
target outcomes that cannot be evaluated due to missing/incomplete
required market evidence

If a denominator is zero:
return/display unavailable/null,
never divide by zero,
never manufacture 0%.

Do not silently reinterpret existing `backtest-v0.1.win_rate`.

The new product metric must use an explicit new name.

------------------------------------------------------------
6.10 Mandatory sample size
------------------------------------------------------------

Every displayed rate must include or be directly paired with its
sample size.

Example:

TP-vs-SL Win Rate: 64.8%
Resolved sample: n=216

Never show a percentage with no sample-size context.

------------------------------------------------------------
6.11 Required future breakdown dimensions
------------------------------------------------------------

A12 must eventually support performance breakdown by:

- evidence class;
- symbol;
- timeframe;
- trading style;
- strategy family;
- BUY / SELL;
- TP1 / TP2 / TP3;
- date/time window.

The product must support filters for these dimensions.

Do not implement queries or UI in A7.

------------------------------------------------------------
6.12 Confidence terminology
------------------------------------------------------------

Do NOT conflate:

- Signal Strength
- model confidence/probability
- historical win rate
- forward-observed win rate

Historical performance is not the probability that the current signal
will win.

VSignal must not turn a historical 64% win rate into:

"64% confidence this trade will win."

------------------------------------------------------------
6.13 Research isolation
------------------------------------------------------------

Preserve exactly:

R2C = LOCKED / DO NOT RUN
Phase 12B = LOCKED / DO NOT RUN
2025 MODEL PERFORMANCE = UNCONSUMED
2026 EXTERNAL HOLDOUT = UNTOUCHED

A10 future historical product evaluation must not silently consume those
protected research boundaries.

A7 must state that any historical product-evaluation dataset/protocol
will be separately specified in A10.

If development-period historical data are reused later, results must be
labeled descriptive/simulated and must not be misrepresented as an
independent validation.

No research result is changed by D106/A7.

------------------------------------------------------------
6.14 Versioning rule
------------------------------------------------------------

Accepted v0.1 runtime behavior remains reproducible.

Future implementation must version incompatible contracts rather than
silently mutate historical meaning.

In particular:

- do not mutate risk-v0.1 semantics in place;
- do not mutate backtest-v0.1 semantics in place;
- do not reinterpret accepted A6 results;
- do not rewrite A0–A6 acceptance history.

The exact future runtime version identifiers may be finalized in their
own implementation phases.

A7 only freezes the requirement that incompatible semantics are
separately versioned.

------------------------------------------------------------
6.15 Future UX contract
------------------------------------------------------------

Document future Analyze input structure:

Symbol
Trading Style
Timeframe
Strategy

Timeframe options must be validated against Trading Style.

[SUPERSEDED MID-TASK — see correction: Trading Style and Timeframe are
independent; no timeframe option is disabled/hidden based on style.]

Strategy is independent from both.

AUTO is available only when the deterministic router exists.

Future result presentation may include:

Direction
Selected Strategy
Trading Style
Timeframe
Entry / reference entry
Stop Loss
TP1
TP2
TP3
Signal Strength

Historical Performance must appear as a separately labeled evidence
section.

Do not implement frontend changes in A7.

Future navigation may include:

Analyze
Scanner
History
Performance

Again:
planning/specification only.

------------------------------------------------------------
6.16 Future Performance page contract
------------------------------------------------------------

Specify that A12 should eventually provide:

Overall Performance
Performance by Timeframe
Performance by Trading Style
Performance by Strategy
Performance by Symbol
Performance by Side
Performance by TP level
Historical vs Forward evidence toggle/filter
Recent Signal Outcomes

All percentages require sample size.

Historical/simulated and forward-observed data must remain visibly
distinguishable.

Do NOT design the final visual styling in A7.

------------------------------------------------------------
6.17 A5 History non-overlap
------------------------------------------------------------

A5 History / Journal remains accepted and semantically separate.

Do NOT redefine `HistoryArtifactType` in A7.

Do not assume future Signal Outcome persistence belongs inside A5's
history tables.

Future signal measurement is a separate domain responsibility.

Exact persistence design belongs to A11.

------------------------------------------------------------
6.18 A6 Scanner non-overlap
------------------------------------------------------------

A6 remains DONE / ACCEPTED exactly as D105 accepted it.

Do not reopen A6.

Do not modify the current A6 scanner.

A future A8/A9-compatible scanner expansion may be specified separately
only after the new underlying timeframe/strategy contracts exist.

A7 must not pretend A6 already supports M1/M5/M30/D1 or multiple
strategy families.

------------------------------------------------------------
6.19 Production-hardening scope preservation
------------------------------------------------------------

The old planned A7 Production Hardening scope is NOT deleted.

It is moved intact to A13.

At minimum A13 retains:

- real authentication/session identity;
- tenant/owner isolation;
- personalized watchlists;
- scheduled/background scanning;
- notification delivery;
- scanner operational persistence;
- outcome-evaluator production scheduling;
- caching;
- production rate limiting;
- provider availability and latency SLOs;
- metrics/monitoring/observability;
- circuit-breaker evaluation;
- provider/model fallback evaluation;
- stable Gemini fallback-candidate evaluation where applicable;
- Binance/Gemini/provider quota management;
- concurrency testing;
- load/capacity testing;
- scheduler reliability;
- deployment/HTTPS/runtime hardening;
- production failure recovery.

Do not implement any of these in A7.

------------------------------------------------------------
6.20 Explicit non-goals
------------------------------------------------------------

A7 must explicitly say it does NOT implement:

- new timeframes;
- new strategies;
- trading-style runtime parameters;
- risk-v0.2;
- backtest-v0.2;
- market-data changes;
- News provider;
- strategy router;
- database tables;
- migrations;
- forward tracking;
- outcome evaluator;
- scheduler;
- Performance page;
- UI changes;
- auth;
- production hardening;
- notifications;
- ML model;
- predictive-probability calibration;
- profitability claims.

============================================================
7. PHASE BOUNDARIES — MUST BE NON-OVERLAPPING
============================================================

In the A7 spec and ROADMAP, define these ownership boundaries.

A8 — Multi-Timeframe + Trading-Style Engine v2
OWNS:
- M1/M5/M15/M30/H1/H4/D1 canonical runtime support;
- style as an independent validated input/domain value;
- style/timeframe compatibility;
- required versioned risk/horizon adaptation;
- dependent market-data/timeframe plumbing.

[SUPERSEDED MID-TASK — see correction: A8's ownership list below is the
authoritative one, replacing "style/timeframe compatibility" with
independence + full 4x7 coverage.]

DOES NOT OWN:
- new strategy-family implementations;
- News integration;
- historical-performance analytics;
- forward outcome persistence;
- Performance UI;
- production hardening.

A9 — Multi-Strategy Engine + Deterministic Auto Router
OWNS:
- Trend Following;
- Mean Reversion;
- Breakout;
- News strategy integration contract/runtime;
- Systematic Quant rules-based mode;
- deterministic AUTO routing;
- strategy-specific tests/versioning.

DOES NOT OWN:
- backtest performance dashboard;
- forward outcome tracking;
- production scheduler;
- final UI analytics.

A10 — Historical Signal Evaluation v2
OWNS:
- separately-versioned historical evaluation;
- historical/simulated TP/SL outcomes;
- historical performance metrics;
- historical breakdown data;
- explicit historical evidence labeling;
- protected-research-boundary discipline.

DOES NOT OWN:
- forward observed signal tracking;
- final user-facing Performance UI;
- production scheduler.

A11 — Forward Signal Lifecycle & Outcome Tracking
OWNS:
- immutable generated-signal identity;
- forward state lifecycle;
- TP1/TP2/TP3 outcome evaluation;
- OPEN/TP_HIT/SL_HIT/EXPIRED/AMBIGUOUS/INSUFFICIENT_DATA semantics;
- versioned outcome policy;
- persistence semantics required for observed outcomes.

DOES NOT OWN:
- final aggregate analytics UI;
- full production-hardening infrastructure.

A12 — Performance Analytics + Product UI
OWNS:
- analytics API/aggregation;
- TP-vs-SL Win Rate;
- required breakdowns;
- sample sizes;
- historical vs forward separation;
- Analyze-page selection enhancements;
- Performance page;
- recent-outcome presentation.

DOES NOT OWN:
- auth/runtime hardening;
- production scheduler resilience;
- provider SLO/circuit breakers.

A13 — Production Hardening & Operational Runtime
OWNS:
the complete old-A7 production-hardening scope plus production operation
of new scanner/outcome capabilities.

A14 — Supervisor UAT / Final Product Acceptance
OWNS:
- end-to-end supervisor acceptance;
- regression verification;
- evidence that requested supervisor functionality is covered;
- release-readiness decision.

A14 must not become another feature-development bucket.

============================================================
8. ROADMAP / STATUS UPDATES
============================================================

Update living status documentation only.

Required:

CURRENT_PHASE.md
README.md
docs/ROADMAP.md
docs/DECISIONS.md

They must communicate:

A0 = DONE / ACCEPTED
A1 = DONE / ACCEPTED
A2 = DONE / ACCEPTED
A3 = DONE / ACCEPTED
A4 = DONE / ACCEPTED
A5 = DONE / ACCEPTED
A6 = DONE / ACCEPTED

A7 = REVIEW_PENDING

A8–A14 = LOCKED / FUTURE

A13 explicitly carries the old Production Hardening scope.

Do not falsely say A7 is accepted.

Do not imply any new runtime feature exists yet.

============================================================
9. DO NOT REWRITE ACCEPTED HISTORY
============================================================

Do NOT modify merely for renumbering:

- docs/A6_DAILY_SCANNER.md
- reviews/OPTION_A_A6_REVIEW_CHECKLIST.md
- accepted A0–A6 review checklists;
- accepted historical implementation prompts;
- old decision text that was accurate when written.

Historical statements such as:

"A7 Production Hardening is NEXT"

were true before D106.

They can remain as historical evidence.

D106 and the living roadmap explain the resequencing.

Do not manufacture a fake historical narrative.

============================================================
10. CREATE A7 REVIEW CHECKLIST
============================================================

Create:

reviews/OPTION_A_A7_REBASELINE_REVIEW_CHECKLIST.md

Checklist should be concise and verify:

- docs/status only;
- starting HEAD correct;
- A0–A6 preserved;
- D106 added;
- new A7–A14 roadmap explicit;
- old A7 production-hardening scope preserved at A13;
- timeframe universe complete;
- style/timeframe matrix exact;
- strategy taxonomy complete;
- AUTO deterministic / not LLM authority;
- News requires authoritative event data;
- Systematic Quant makes no unsupported ML claim;
- historical vs forward evidence separated;
- target-level outcomes defined;
- metric denominators explicit;
- sample size mandatory;
- existing backtest-v0.1 metric meaning untouched;
- risk-v0.1 untouched;
- A5 non-overlap;
- A6 non-overlap;
- protected research state unchanged;
- no executable/config/test changes;
- A7 ends REVIEW_PENDING;
- A8+ remain locked.

Leave review acceptance boxes unchecked where they require external review.

============================================================
11. SAVE THIS IMPLEMENTATION PROMPT
============================================================

Save the task prompt used for this work as:

prompts/OPTION_A_A7_SUPERVISOR_ACCURACY_REBASELINE_PROMPT.md

Do not modify old prompts.

============================================================
12. ALLOWED CHANGED FILES
============================================================

Prefer exactly these changes:

NEW:
- docs/A7_SUPERVISOR_ACCURACY_EXPANSION_SPEC.md
- reviews/OPTION_A_A7_REBASELINE_REVIEW_CHECKLIST.md
- prompts/OPTION_A_A7_SUPERVISOR_ACCURACY_REBASELINE_PROMPT.md

MODIFIED:
- docs/DECISIONS.md
- docs/ROADMAP.md
- CURRENT_PHASE.md
- README.md

Do NOT modify executable code.

Do NOT modify tests.

Do NOT modify CI.

Do NOT modify migrations.

Do NOT modify env/config files.

Do NOT modify research files.

Do NOT modify accepted A0–A6 spec/review/history documents merely to
propagate new numbering.

If another living document MUST change to avoid a direct current-state
contradiction, explain why before changing it and keep the change minimal.

============================================================
13. MECHANICAL VALIDATION ONLY
============================================================

Because this is docs/status only, do NOT run expensive suites.

Run:

git diff --check
git status --short
git diff --name-only

Then mechanically prove zero diff under at least:

services/engine/app/
services/engine/tests/
services/engine/research/
services/engine/alembic/
apps/web/app/
apps/web/components/
apps/web/lib/
apps/web/tests/
.github/

Also targeted-search the changed living docs to ensure there is no
current-state contradiction such as:

A7 = Production Hardening / NEXT

where the text is intended to describe the post-D106 CURRENT roadmap.

Historical references are allowed when clearly historical.

============================================================
14. GIT
============================================================

After all mechanical checks pass:

commit the docs/status-only rebaseline.

Suggested commit message:

docs: rebaseline supervisor accuracy expansion

Push to origin/main.

Do not amend D105.

Do not squash/rewrite historical accepted commits.

Do not repeatedly poll CI.

If CI status is immediately available, report it.
Otherwise report the pushed SHA and stop.

============================================================
15. FINAL REPORT
============================================================

Return a concise report containing:

1. Exact starting SHA.
2. Exact new commit SHA.
3. Changed files.
4. Confirmation that executable/test/config/research paths have zero diff.
5. Summary of D106.
6. Exact A7–A14 roadmap.
7. Confirmation:
   - risk-v0.1 unchanged;
   - backtest-v0.1 unchanged;
   - A5 unchanged;
   - A6 unchanged;
   - R2C locked;
   - Phase 12B locked;
   - 2025 model performance unconsumed;
   - 2026 external holdout untouched.
8. Mechanical checks performed.
9. Network use:
   Binance = 0
   Gemini = 0
10. Final state:
    A7 = REVIEW_PENDING
    A8–A14 = LOCKED / FUTURE

Do not claim A7 is accepted.

End with:

"A7 Product Contract Rebaseline is ready for external review.
No A8 implementation has started."

============================================================
MID-TASK SUPERVISOR CORRECTION (applied before any commit)
============================================================

STOP before commit/push.

There is one supervisor requirement correction to the A7 contract.

Do NOT discard otherwise-correct work already completed.

The previous prompt's TradingStyle/timeframe compatibility matrix is
NO LONGER valid.

NEW AUTHORITATIVE REQUIREMENT:

Trading Style and Timeframe are fully independent product dimensions.

Trading Styles:
- SCALPING
- DAY_TRADE
- SWING
- POSITION

Supported timeframes:
- M1
- M5
- M15
- M30
- H1
- H4
- D1

ALL 4 x 7 combinations are valid VSignal product inputs.

Examples:
SCALPING + M1 = valid
SCALPING + H1 = valid
SCALPING + D1 = valid
DAY_TRADE + D1 = valid
SWING + M5 = valid
POSITION + M1 = valid
POSITION + D1 = valid

Do NOT implement a style/timeframe compatibility matrix.

Do NOT reject or normalize a combination merely because it is
unconventional under textbook definitions.

Do NOT derive Trading Style from Timeframe.

Preserve the user's selected Trading Style and selected Timeframe as
separate authoritative dimensions.

The product does NOT claim that every combination is a universally
standard trading-industry definition. VSignal allows the combinations
so their actual historical/forward performance can later be measured.

Update the A7 spec accordingly.

Also update the A8 roadmap boundary accordingly:

A8 owns:
- M1/M5/M15/M30/H1/H4/D1 runtime support;
- Trading Style as independent first-class input;
- support for every style with every timeframe;
- removal of the v0.1 invariant where timeframe uniquely determines style;
- separately-versioned holding-horizon/expiry semantics;
- required versioned risk adaptation;
- preservation of selected style + selected timeframe in analysis identity.

A8 does NOT own:
- strategy-family implementations;
- AUTO routing;
- performance analytics;
- forward outcome tracking;
- production hardening.

Important:
Do NOT yet freeze automatic multi-timeframe aggregation/context logic.
A7 only establishes that every style can be analyzed at every supported
primary timeframe. Multi-timeframe context/consensus will be separately
designed before A8 implementation so performance attribution stays clear.

Everything else in the original D106/A7 prompt remains authoritative:
- docs/status only;
- A0-A6 untouched;
- historical vs forward evidence separation;
- explicit TP/SL metrics;
- TP1/TP2/TP3 outcomes;
- News authoritative-data requirement;
- Systematic Quant is rules-based, not unsupported ML;
- research isolation;
- A13 retains old Production Hardening scope;
- no executable/test/config/research changes.

Before proceeding, inspect your current uncommitted diff and adjust only
what is necessary for this correction.

Do NOT restart the task from scratch.
Do NOT reread the whole repository.
Do NOT run expensive tests.
Do NOT commit or push until the corrected contract is internally consistent.

Then continue the original A7 task.
