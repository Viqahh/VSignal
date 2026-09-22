VSignal — D129 / A10A HISTORICAL SIGNAL EVALUATION v2
DESIGN + PROTOCOL FREEZE

This task is DESIGN / SPECIFICATION ONLY.

Do NOT implement A10 runtime yet.

The purpose of D129 is to freeze the exact historical-evaluation
protocol before any historical result is produced.

============================================================
1. HARD START GATE
============================================================

Expected HEAD exactly:

fdfe2d74c3d260fa8d9dafaa192f7f175869f6e8

Expected CI run:

35690673052

Before editing:

git status --short
git rev-parse HEAD

Verify CI run 35690673052 belongs to the exact expected HEAD.

Require:

- working tree clean;
- exact HEAD;
- engine = completed / success;
- web = completed / success;
- overall CI successful.

If any condition fails:

STOP.

Do not edit.
Do not start A10.
Do not run historical evaluation.
Do not access protected research.

============================================================
2. ACCEPTED CURRENT STATE
============================================================

A0-A9 = DONE / ACCEPTED.

A9:
Multi-Strategy Engine + Deterministic AUTO Router

Accepted runtime families:

AUTO
TREND_FOLLOWING
MEAN_REVERSION
BREAKOUT
NEWS
SYSTEMATIC_QUANT

Accepted symbols:

BTCUSDT
ETHUSDT
BNBUSDT
SOLUSDT

Accepted timeframes:

M1
M5
M15
M30
H1
H4
D1

Accepted TradingStyle:

SCALPING
DAY_TRADE
SWING
POSITION

All Style × Timeframe combinations are valid.

There is NO compatibility matrix.

StrategyFamily is independent from TradingStyle and Timeframe.

Accepted evidence classes:

HISTORICAL_SIMULATED
FORWARD_OBSERVED

A10 owns HISTORICAL_SIMULATED only.

A10 does NOT own FORWARD_OBSERVED.

A10 = UNLOCKED / NEXT.

A11-A14 remain LOCKED / FUTURE.

============================================================
3. PROTECTED RESEARCH — HARD BOUNDARY
============================================================

The following remain protected:

R2C = LOCKED / DO NOT RUN
Phase 12B = LOCKED / DO NOT RUN
2025 MODEL PERFORMANCE = UNCONSUMED
2026 EXTERNAL HOLDOUT = UNTOUCHED

Do NOT:

- run R2C;
- run Phase 12B;
- open or inspect protected 2025 performance artifacts;
- open or inspect the 2026 external holdout;
- use a protected research result as A10 input;
- copy research-generated performance numbers into A10;
- consume any protected holdout because A10 was unlocked.

Do not read files under:

services/engine/research/

for this task.

A10 is a PRODUCT historical-evaluation protocol.

It is not authorization to resume predictive-model research.

============================================================
4. REQUIRED SOURCE REVIEW
============================================================

Read only what is necessary from accepted product/runtime sources.

Required:

docs/ROADMAP.md
CURRENT_PHASE.md
docs/A7_SUPERVISOR_ACCURACY_EXPANSION_SPEC.md

A8 accepted design/spec docs
A9 accepted design/spec docs
docs/BACKTEST_METHOD.md

Relevant accepted runtime interfaces under:

services/engine/app/features/
services/engine/app/signals/
services/engine/app/risk/
services/engine/app/backtest/
services/engine/app/trading_modes/
services/engine/app/multi_strategy/
services/engine/app/market_data/

Relevant tests may be inspected.

Do NOT modify runtime code in D129.

============================================================
5. A10 PURPOSE
============================================================

A10 must answer:

"If VSignal's accepted product analysis logic had been applied
historically under a frozen, causal, reproducible protocol, what
historical simulated signal outcomes would have resulted?"

A10 is NOT:

- forward-observed performance;
- actual trading performance;
- realized account P&L;
- proof of profitability;
- validation of an autonomous trading system;
- a global VSignal accuracy number;
- ML research;
- probability calibration;
- A12 Performance UI.

The evidence label must always be:

HISTORICAL_SIMULATED

============================================================
6. SEPARATE HISTORICAL EVALUATION VERSION
============================================================

Design a separately-versioned A10 protocol.

Do NOT silently reuse the name:

backtest-v0.1

as if A10 were merely Phase 7.

A10 may reuse accepted Phase 7 primitives where semantically correct,
but A10 must have its own product-evaluation identity.

The design must freeze:

- historical evaluation protocol version;
- dataset identity/version protocol;
- outcome-policy version;
- strategy versions;
- feature version;
- risk version;
- router version when AUTO applies.

Do not create runtime version constants yet.

Freeze their intended names in the design document first.

============================================================
7. NO-LOOKAHEAD HISTORICAL REPLAY
============================================================

Freeze the causal replay rule.

For every evaluation opportunity:

- the analysis decision may use only information available at its
  historical analysis/reference time;
- the analysis candle must already be closed;
- no future candle may influence features, strategy selection, signal,
  risk geometry, or eligibility;
- outcome evaluation happens only AFTER the immutable simulated
  analysis snapshot has been produced;
- future bars are outcome evidence only.

Explicitly define the historical equivalent of:

analysis/reference time

analysis candle

feature history cutoff

strategy evaluation time

risk creation time

outcome observation start

expiry time

No future-news, future-price, or future-indicator contamination.

============================================================
8. HISTORICAL OPPORTUNITY POPULATION
============================================================

A7 requires A10 to define its exact HISTORICAL_SIMULATED population.

Freeze exactly what counts as one historical opportunity.

The design must answer:

- which closed candles become candidate analysis opportunities;
- warm-up requirements;
- insufficient-history handling;
- unsupported/unavailable analyses;
- whether every accepted Symbol × Timeframe × TradingStyle ×
  StrategyFamily combination is evaluated;
- how duplicate logical opportunities are prevented;
- whether requested AUTO and manually requested strategy observations
  are separate populations;
- how selected_strategy_family is preserved for AUTO.

Do not let repeated evaluation of the same logical opportunity silently
inflate sample size.

Define a deterministic opportunity identity.

This is historical-evaluation identity only.

Do NOT design the A11 production forward-signal database identity here.

============================================================
9. DATASET PROTOCOL
============================================================

Design a NEW product historical-evaluation dataset protocol.

It must not consume protected research datasets or protected results.

Prefer fresh authoritative Binance Spot historical candle acquisition.

Freeze:

- symbols;
- timeframes;
- UTC date boundaries;
- closed-candle-only rule;
- pagination;
- normalization;
- validation;
- gap/discontinuity handling;
- dataset hashing;
- deterministic ordering;
- source/provider identity.

Do NOT silently:

- fill missing candles;
- interpolate;
- forward-fill;
- manufacture synthetic OHLCV;
- substitute a different provider.

If a discontinuity exists, the protocol must expose it honestly.

Do not read existing protected research data to shortcut dataset
generation.

The chosen date window must NOT consume:

2025 protected model performance
or
2026 external holdout.

If proposing a pre-2025 window, state the exact UTC interval and why.

D129 does NOT download the dataset.

Design only.

============================================================
10. HISTORICAL REFERENCE ENTRY POLICY
============================================================

A10 must freeze the historical reference-entry semantics.

Inspect the accepted Phase 7 NEXT_BAR_OPEN policy.

Prefer reusing an already-reviewed historical execution/reference
primitive when semantically compatible.

Do NOT duplicate a second ad-hoc barrier/execution resolver.

The design must explicitly state:

- analysis happens at what timestamp;
- reference entry is determined at what future boundary;
- whether NEXT_BAR_OPEN is reused;
- what happens if the next bar is unavailable;
- how gaps are treated;
- how Decimal price arithmetic is preserved.

Do NOT imply the simulated reference entry is an actual user fill.

============================================================
11. RISK GEOMETRY
============================================================

A10 must evaluate the currently accepted A9/A8 risk semantics.

Do NOT retune risk.

Do NOT optimize:

stop distance
ATR buffers
TP multiples
holding horizons
strategy thresholds

because historical results look better or worse.

Historical evaluation is measurement, not parameter optimization.

Preserve the accepted strategy/risk/version provenance on every
historical observation.

============================================================
12. OUTCOME MODEL
============================================================

A7 already freezes target-level outcome semantics.

The A10 design must support TP1, TP2 and TP3 separately.

Allowed target-level states:

OPEN
TP_HIT
SL_HIT
EXPIRED
AMBIGUOUS
INSUFFICIENT_DATA

Freeze exact transition/evaluation semantics for historical simulation.

For example, define explicitly:

- TP1-before-SL;
- TP2-before-SL;
- TP3-before-SL;
- SL hit before target;
- expiry without target/SL;
- same-bar target + stop ambiguity;
- truncated history;
- missing lower-timeframe evidence.

Reuse the accepted Phase 7 barrier-resolution machinery where
semantically compatible.

If A10 must diverge from Phase 7, document the divergence and rationale
explicitly.

No guessed ambiguity resolution.

============================================================
13. TP-vs-SL WIN RATE
============================================================

The accepted A7 semantic is:

TP-vs-SL Win Rate =
tp_hits / (tp_hits + sl_hits)

Preserve that exact meaning.

It is NOT:

accuracy
model accuracy
prediction probability
profitability probability
confidence

The design must define separate TP1-vs-SL, TP2-vs-SL and TP3-vs-SL
statistics if all three targets are reported.

Do NOT force these states into the TP-vs-SL denominator:

NO_TRADE
UNAVAILABLE
OPEN
EXPIRED
AMBIGUOUS
INSUFFICIENT_DATA
non-outcome-eligible analyses

Zero denominator must produce:

null / unavailable

never:

0%
100%
NaN
division by zero

============================================================
14. PERFORMANCE POPULATION / COVERAGE
============================================================

Freeze explicit counts sufficient to audit every displayed rate.

At minimum the design must distinguish:

total candidate opportunities

analysis available

analysis unavailable

NO_TRADE

actionable directional signals

outcome eligible

outcome ineligible

TP_HIT

SL_HIT

EXPIRED

AMBIGUOUS

INSUFFICIENT_DATA

OPEN if legitimately applicable

Every displayed rate must be paired directly with its sample size.

A high rate with a tiny sample must never be visually or semantically
presented as equivalent to a large-sample result.

A12 will own the final presentation, but A10 must produce enough counts
to make honest presentation possible.

============================================================
15. REQUIRED BREAKDOWNS
============================================================

Design deterministic breakdown aggregation by the accepted product
dimensions.

At minimum:

symbol
timeframe
trading_style
requested_strategy_family
selected_strategy_family
direction
target level (TP1 / TP2 / TP3)

AUTO must retain both:

requested_strategy_family = AUTO

and

selected_strategy_family = <actual selected family>

Never collapse selected AUTO observations into an opaque "AUTO"
strategy bucket that hides what actually executed.

Do not invent one global "VSignal accuracy".

============================================================
16. AUTO HISTORICAL SEMANTICS
============================================================

Historical AUTO evaluation must preserve the accepted A9 router:

NEWS
→ BREAKOUT
→ TREND_FOLLOWING
→ MEAN_REVERSION
→ SYSTEMATIC_QUANT

with the accepted select-once / evaluate-once semantics.

NO_TRADE from a selected available family does not fall through.

NEWS unavailable is the accepted degradation exception.

The design must freeze how historical AUTO records:

router_version
selection_reason
news_status
news_degradation_reason
requested strategy
selected strategy

No LLM may select a strategy historically.

============================================================
17. NEWS — HISTORICAL REPLAY IS A SPECIAL CASE
============================================================

Do NOT assume the current live Alpha Vantage NEWS API automatically
provides a reproducible historical event archive suitable for A10.

D129 must make an explicit NEWS historical-support disposition.

NEWS historical evaluation may be declared SUPPORTED only if A10 can
freeze a reproducible authoritative event dataset containing, at
minimum:

provider identity
event identity
source
title
URL
published_at
symbol relevance
fetch/snapshot provenance

and prove that historical analysis at time T sees only events whose
publication time was <= T.

Never use an LLM to invent historical news.

Never use current provider sentiment as future direction.

If a reproducible historical authoritative NEWS archive cannot be
guaranteed, freeze an honest unsupported/degraded disposition.

In that case:

- manual NEWS historical metrics must NOT be fabricated;
- AUTO historical evaluation may use the accepted NEWS-unavailable
  degradation path if the design explicitly labels that population;
- such AUTO results must NOT be presented as equivalent to a historical
  replay with fully available NEWS.

D129 performs ZERO Alpha Vantage requests.

============================================================
18. SYSTEMATIC_QUANT CLAIM BOUNDARY
============================================================

SYSTEMATIC_QUANT remains:

deterministic / rules-based systematic analysis.

A10 historical results must NOT rename it:

AI model
ML model
validated quant edge
predictive profitability model

Historical TP/SL outcomes do not transform SYSTEMATIC_QUANT into a
validated ML strategy.

============================================================
19. SIGNAL STRENGTH
============================================================

Signal Strength is NOT a probability.

A10 may break historical observations down by signal strength only if
the design finds that useful and defines deterministic bins.

If included:

- bins must be predeclared;
- NEWS null strength must remain null/not applicable;
- bins must not imply calibrated probabilities.

Do not tune bins after seeing results.

============================================================
20. ECONOMIC / PROFITABILITY BOUNDARY
============================================================

A10's primary product evidence is signal outcome performance.

Do not make profitability the headline metric.

Do not claim:

real account return
realized user P&L
guaranteed profit
expected future profit
validated trading edge

If any simulated R/economic statistic is retained from reused Phase 7
machinery, it must be explicitly labeled simulated and secondary.

No optimization may be performed against it in A10.

============================================================
21. FORWARD OBSERVED — OUT OF SCOPE
============================================================

Do NOT implement:

forward signal persistence
forward outcome workers
forward observation scheduler
forward lifecycle database
production signal dedup
FORWARD_OBSERVED metrics

Those belong to A11.

A10 output must never be labeled FORWARD_OBSERVED.

============================================================
22. PERFORMANCE UI — OUT OF SCOPE
============================================================

Do NOT build the final user-facing Performance page.

Do NOT redesign /signal-ai in D129.

A12 owns historical + forward performance analytics/UI.

A10 may define future API/report contracts needed by A12, but D129
must not implement the UI.

============================================================
23. DESIGN THE A10 PACKAGE BOUNDARY
============================================================

Propose the runtime boundary for the future implementation.

Preferred conceptual sibling:

services/engine/app/historical_evaluation/

unless repository inspection shows a materially cleaner accepted
boundary.

Do not implement it in D129.

The design should define future modules such as:

domain/models
dataset protocol
opportunity generation
historical replay
outcome evaluation
aggregation
report contract
errors

but avoid over-engineering.

Reuse accepted primitives by import whenever possible.

Do not fork/copy:

feature formulas
strategy formulas
AUTO router
risk formulas
barrier resolution

unless an explicit, externally reviewable incompatibility requires it.

============================================================
24. FUTURE REPORT CONTRACT
============================================================

Design a deterministic report model.

At minimum it should carry:

evidence_class = HISTORICAL_SIMULATED

historical_evaluation_version
dataset_version/hash
generated_at or evaluation identity
evaluation window
symbols
timeframes
trading styles
requested strategies
strategy/feature/risk/router/outcome versions

population counts

TP1-vs-SL metrics + sample size
TP2-vs-SL metrics + sample size
TP3-vs-SL metrics + sample size

coverage counts

required breakdowns

warnings/degradations

NEWS historical-support disposition

Do not implement serialization yet.

============================================================
25. DETERMINISM / REPRODUCIBILITY
============================================================

The future A10 implementation must be reproducible.

Freeze requirements for:

stable iteration order
stable hashing
stable dataset identity
UTC-only timestamps
Decimal-safe price math
no wall-clock dependence in pure evaluation
injectable/frozen evaluation reference boundaries
same input => same output

No provider response ordering may become authoritative accidentally.

============================================================
26. TEST PLAN — DESIGN ONLY
============================================================

Create a future A10 implementation test matrix.

It must include at minimum:

causality / prefix invariance

no future candle use

dataset hash determinism

opportunity identity determinism

all 4 symbols

all 7 timeframes

all 4 trading styles

all technical strategy families

AUTO requested vs selected identity

NEWS unavailable/degraded historical semantics

NO_TRADE exclusion

UNAVAILABLE exclusion

TP1/TP2/TP3 outcomes

SL-first outcomes

expiry

ambiguity

insufficient data

zero denominator

sample-size pairing

breakdown reconciliation

sum-of-breakdowns reconciliation

deterministic ordering

same-input/same-output reproducibility

protected research guard

No tests are implemented in D129.

============================================================
27. SECURITY / NETWORK
============================================================

D129 network/provider calls:

Alpha Vantage = 0
Binance live = 0
Gemini = 0

Do not run a historical download.

Do not hit production Vercel.

Do not change deployment configuration.

Do not inspect secret values.

============================================================
28. DOCUMENTATION DELIVERABLES
============================================================

Create:

docs/A10_HISTORICAL_SIGNAL_EVALUATION_V2_DESIGN.md

Create:

reviews/OPTION_A_A10A_DESIGN_REVIEW_CHECKLIST.md

Create:

prompts/OPTION_A_A10A_HISTORICAL_EVALUATION_DESIGN_PROMPT.md

Save this prompt verbatim.

Append D129 to:

docs/DECISIONS.md

Update status only where necessary:

docs/ROADMAP.md
CURRENT_PHASE.md
README.md

Expected state after D129:

A9 = DONE / ACCEPTED

A10 = ACTIVE / DESIGN
or equivalent clearly non-accepted design status

A10 runtime = NOT STARTED

A11-A14 = LOCKED / FUTURE

D128 production demo remains deployed and accepted operationally.

============================================================
29. DESIGN REVIEW CHECKLIST
============================================================

The new review checklist must require external review of:

- evidence-class correctness;
- historical population definition;
- denominator semantics;
- sample-size semantics;
- dataset boundaries;
- no-lookahead guarantees;
- entry/reference policy;
- outcome resolution;
- reuse vs divergence from Phase 7;
- AUTO replay semantics;
- NEWS historical availability;
- version provenance;
- breakdown dimensions;
- determinism;
- protected-research isolation;
- non-profitability claims.

Leave final acceptance boxes unchecked.

D129 is a design submission, not A10 acceptance.

============================================================
30. NO RUNTIME CHANGES
============================================================

D129 must have zero runtime implementation changes.

No edits under:

services/engine/app/
services/engine/tests/
apps/web/
services/engine/alembic/
services/engine/research/

No migrations.

No API route.

No UI.

No dataset.

No provider call.

No evaluation result.

============================================================
31. VALIDATION
============================================================

Run:

git diff --check
git status --short

Mechanically prove the diff contains documentation/status/prompt/review
files only.

No full runtime test suite is required because runtime must not change.

If any runtime file changed accidentally:

STOP and revert only the accidental D129 runtime change.

Do not rewrite accepted history.

============================================================
32. COMMIT / PUSH
============================================================

Suggested commit:

docs: design A10 historical signal evaluation v2

Push to origin/main.

Inspect the resulting GitHub CI once.

Do not repeatedly poll.

============================================================
33. FINAL REPORT
============================================================

Return:

- starting SHA;
- design commit SHA;
- changed files;
- exact A10 scope;
- proposed historical evaluation version identity;
- proposed dataset protocol/window;
- reference-entry policy;
- outcome policy;
- TP-vs-SL denominator semantics;
- opportunity/population semantics;
- required breakdowns;
- AUTO historical semantics;
- NEWS historical-support disposition;
- Phase 7 reuse decisions;
- protected-research proof;
- confirmation provider calls = 0;
- confirmation runtime changes = 0;
- CI run/status after one check;
- remaining design-review questions if any.

End exactly:

"A10 Historical Signal Evaluation v2 design is submitted for external
review.
No A10 runtime implementation has started.
No historical performance result was generated.
HISTORICAL_SIMULATED remains separate from FORWARD_OBSERVED.
Protected research remains untouched."
