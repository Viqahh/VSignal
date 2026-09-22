VSignal — D133 / A10B1
HISTORICAL EVALUATION CORE + OUTCOME RESOLVER

This is the FIRST A10 runtime implementation slice.

Implement only the pure historical-evaluation foundation and the
seven-timeframe historical outcome resolver accepted in A10A.

Do NOT download the 2022-2024 dataset yet.
Do NOT run historical performance evaluation.
Do NOT produce any performance number.

============================================================
1. HARD START GATE
============================================================

Expected HEAD exactly:

d6238b21f7c7fa731269e75a240963000e75fd3e

Expected D132 CI:

35695052426

Before editing:

git status --short
git rev-parse HEAD

Require:

- clean working tree;
- exact HEAD;
- CI run belongs to exact HEAD;
- engine = completed / success;
- web = completed / success;
- overall CI = success.

If any condition fails:

STOP.

Do not implement A10B1.

============================================================
2. ACCEPTED DESIGN IS AUTHORITATIVE
============================================================

Read:

docs/A10_HISTORICAL_SIGNAL_EVALUATION_V2_DESIGN.md
reviews/OPTION_A_A10A_DESIGN_REVIEW_CHECKLIST.md

A10A is DONE / ACCEPTED.

Do not redesign the protocol while implementing it.

Frozen identities:

historical-evaluation-v0.2
historical-dataset-v0.1
historical-outcome-policy-v0.2

Evidence class:

HISTORICAL_SIMULATED

A10 overall remains ACTIVE.

A10B1 is implementation, not historical evaluation execution.

============================================================
3. HARD PROTECTED BOUNDARIES
============================================================

Phase 7 must remain byte-identical.

ZERO edits under:

services/engine/app/backtest/
services/engine/tests/backtest/

Do not modify historical guard baseline SHAs.

Do not modify:

services/engine/research/

Do not read protected performance/holdout result artifacts.

Keep:

R2C = LOCKED / DO NOT RUN
Phase 12B = LOCKED / DO NOT RUN
2025 MODEL PERFORMANCE = UNCONSUMED
2026 EXTERNAL HOLDOUT = UNTOUCHED

A10B1 does not authorize predictive-model research.

============================================================
4. IMPLEMENT PACKAGE FOUNDATION
============================================================

Create the sibling package:

services/engine/app/historical_evaluation/

Implement only what A10B1 requires.

Expected files:

__init__.py
domain.py
errors.py
outcomes.py

Do NOT create placeholder-heavy modules for:

dataset.py
opportunities.py
replay.py
aggregation.py
report.py

unless a tiny type boundary is strictly required by the implemented
resolver.

Avoid speculative scaffolding.

============================================================
5. DOMAIN CONTRACT
============================================================

Implement immutable domain types for the accepted A10A semantics.

At minimum freeze:

EvidenceClass.HISTORICAL_SIMULATED

version identities:

HISTORICAL_EVALUATION_VERSION
= "historical-evaluation-v0.2"

HISTORICAL_DATASET_VERSION
= "historical-dataset-v0.1"

HISTORICAL_OUTCOME_POLICY_VERSION
= "historical-outcome-policy-v0.2"

TargetState:

OPEN
TP_HIT
SL_HIT
EXPIRED
AMBIGUOUS
INSUFFICIENT_DATA

Implement only the minimum immutable result model required for outcome
resolution and parity testing.

Prices remain Decimal.

Times remain timezone-aware UTC.

Do not introduce floats into any price path.

Do not introduce mutable policy registries.

============================================================
6. SEVEN-TIMEFRAME OUTCOME POLICY
============================================================

Implement the A10-owned historical resolver in:

app/historical_evaluation/outcomes.py

It owns:

historical-outcome-policy-v0.2

Supported base timeframes:

M1
M5
M15
M30
H1
H4
D1

Use the accepted public:

app.trading_modes.domain.TIMEFRAME_SECONDS_V2

Do NOT use the frozen v1 TIMEFRAME_SECONDS for A10.

Do NOT:

- call private Phase 7 functions;
- copy/import `_scan`;
- copy/import `_covering_slice`;
- copy/import `_resolve_ambiguous`;
- monkey-patch Phase 7 globals.

The A10 implementation must be independently owned, but bounded by the
accepted parity contract.

============================================================
7. OPEN-FIRST BARRIER SEMANTICS
============================================================

For non-divergent behavior, preserve Phase 7 semantics exactly.

For BUY:

at candle open:
- open <= stop => SL_HIT at observed open;
- open >= target => TP_HIT, target-capped semantics.

then intrabar:
- high reaches target;
- low reaches stop.

For SELL:

at candle open:
- open >= stop => SL_HIT;
- open <= target => TP_HIT, target-capped semantics.

then intrabar:
- low reaches target;
- high reaches stop.

When only target is touched:

TP_HIT

When only stop is touched:

SL_HIT

When neither is touched through a fully covered horizon:

EXPIRED

Truncated/incomplete authoritative evidence:

INSUFFICIENT_DATA

Do not guess order inside an ambiguous candle.

============================================================
8. FIRST-CLASS AMBIGUOUS
============================================================

This is an intentional A10 divergence.

If one authoritative candle spans BOTH target and stop and no accepted
finer evidence establishes ordering:

A10 => AMBIGUOUS

Never coerce this to SL_HIT.

Phase 7 remains:

LOSS / AMBIGUOUS_SL_FIRST

That difference is intentional and must have an explicit regression test.

============================================================
9. FINEST-FIRST LOWER-TIMEFRAME MAP
============================================================

Own this immutable policy in A10:

D1  -> (M1, M5, M15, M30, H1, H4)
H4  -> (M1, M5, M15, M30, H1)
H1  -> (M1, M5, M15, M30)
M30 -> (M1, M5, M15)
M15 -> (M1, M5)
M5  -> (M1,)
M1  -> ()

Use immutable Mapping/tuple semantics.

This policy belongs to historical-outcome-policy-v0.2.

Do not modify Phase 7's map.

============================================================
10. MODE A — FULL BASE CANDLE AMBIGUITY
============================================================

When a complete base candle spans both barriers, a lower timeframe may
resolve ordering only if it fully reconstructs the base candle.

Require:

- exact expected lower bar count;
- first lower open_time == base open_time;
- final lower close_time == base close_time;
- lower first open == base open;
- lower final close == base close;
- max(lower highs) == base high;
- min(lower lows) == base low;
- canonical contiguous interval spacing;
- same symbol.

Use finest-first candidates.

If a finer candidate is unavailable or inconsistent, try the next
accepted candidate.

If a valid candidate establishes target-first:

TP_HIT

If it establishes stop-first:

SL_HIT

If ordering remains ambiguous at the finest authoritative evidence:

AMBIGUOUS

Do not silently apply Phase 7's SL-first fallback.

============================================================
11. MODE B — PARTIAL-HORIZON OUTCOME EVIDENCE
============================================================

Support expiry before the first complete base candle closes.

This specifically makes accepted combinations such as:

SCALPING + H4
SCALPING + D1

potentially resolvable.

Mode B must NOT reconstruct an unfinished base candle.

A lower-timeframe candle is outcome evidence iff:

candle.open_time >= entry_time
AND
candle.close_time <= expires_at

Exact coverage requires:

first.open_time == entry_time
last.close_time == expires_at
canonical interval spacing
no gaps
no overlap
same symbol
exact expected count:

(expires_at - entry_time) / lower_timeframe_seconds

Use the finest accepted timeframe capable of exact coverage, preferring
M1.

If exact complete evidence is not available:

INSUFFICIENT_DATA

Lower timeframe is outcome evidence only.

It must not recompute:

features
strategy
AUTO routing
risk geometry

============================================================
12. PARITY CONTRACT WITH PHASE 7
============================================================

Create mechanical parity tests against the PUBLIC:

app.backtest.barriers.resolve_target

for the shared legacy universe:

M15
H1
H4

Require parity for these nine NON-DIVERGENT cases:

1. BUY target intrabar
2. SELL target intrabar
3. stop intrabar
4. target gap
5. stop gap
6. expiration
7. insufficient data
8. lower-timeframe target resolution
9. lower-timeframe stop resolution

Normalize the result into comparable semantic fields if A10 uses its own
result type.

The parity tests must prove:

same target/stop outcome meaning
same exit reference semantics where applicable
same occurred_at semantics where applicable

Exactly THREE divergence classes are allowed:

- first-class AMBIGUOUS;
- M1/M5/M30/D1 expanded support;
- partial-horizon resolution.

No other divergence.

============================================================
13. EXPANDED-TIMEFRAME TESTS
============================================================

Add tests proving no KeyError and correct deterministic behavior for:

M1
M5
M30
D1

including ambiguity escalation cases where the old Phase 7 resolver
cannot support the timeframe.

Do not change Phase 7 to make these tests pass.

============================================================
14. CAUSAL BOUNDARY
============================================================

A10B1 does not implement full replay yet, but outcome APIs must not make
it easy to violate the accepted causal contract.

The resolver receives already-created:

side
stop
target
entry boundary
expiry boundary
authoritative outcome candles

It must not:

- compute features;
- call strategy logic;
- call AUTO;
- call risk;
- read wall clock;
- call providers.

Pure input => pure result.

============================================================
15. ERRORS
============================================================

Use a small stable A10-owned error surface only where needed.

Reject invalid deterministic inputs such as:

- unsupported timeframe;
- invalid side;
- naive/non-UTC required datetime;
- invalid stop/target geometry if the public resolver requires it;
- inconsistent lower-timeframe metadata that is an input-contract error.

Do not turn ordinary market-evidence insufficiency into exceptions.

Incomplete outcome evidence should normally resolve to:

INSUFFICIENT_DATA

not throw.

============================================================
16. PACKAGING
============================================================

Update:

services/engine/pyproject.toml

Add exactly one explicit package entry:

"app.historical_evaluation"

to the existing:

[tool.setuptools]
packages = [...]

Do not convert the repository to automatic package discovery.

Add an offline packaging/import regression mirroring accepted A8B/A9B
tests.

Prove the installed package can import:

app.historical_evaluation

without provider/network access.

============================================================
17. TEST LOCATION
============================================================

Create:

services/engine/tests/historical_evaluation/

Use focused files such as:

test_domain.py
test_outcomes.py
test_outcomes_parity.py
test_packaging.py

A small shared fixture/helper is fine if it reduces duplication.

Do not overbuild a fixture framework.

============================================================
18. MANDATORY A10B1 TEST COVERAGE
============================================================

Mechanically cover at minimum:

- exact version identities;
- fixed evidence class;
- immutable lower-timeframe policy;
- all seven base timeframes;
- BUY / SELL open-first behavior;
- target gap;
- stop gap;
- target intrabar;
- stop intrabar;
- expiration;
- truncated evidence => INSUFFICIENT_DATA;
- first-class AMBIGUOUS;
- finest-first ambiguity resolution;
- invalid finer candidate falls through;
- Mode A exact reconstruction requirement;
- Mode B exact M1 partial-horizon coverage;
- Mode B incomplete coverage => INSUFFICIENT_DATA;
- Mode B does not require unfinished base OHLC reconstruction;
- M1 irreducible ambiguity => AMBIGUOUS;
- M1/M5/M30/D1 no KeyError;
- nine-case Phase 7 parity;
- explicit Phase7-vs-A10 AMBIGUOUS divergence;
- UTC enforcement;
- Decimal-only price semantics;
- deterministic same input => same result;
- no private Phase 7 import/monkey-patch;
- Phase 7 files unchanged;
- historical guard scope still passes.

============================================================
19. DO NOT IMPLEMENT YET
============================================================

A10B1 must NOT implement:

dataset download
Binance historical pagination
dataset manifest/hash generation
opportunity generation
HistoricalDecisionSnapshot replay
AUTO historical replay
risk Stage-B orchestration
HistoricalObservation stream
aggregation
TP-vs-SL metrics
Signal Coverage
ReportCore
envelope
API endpoint
database persistence
UI
Vercel deployment changes

Those belong to later A10B slices.

Do not generate any historical performance number.

============================================================
20. NETWORK
============================================================

Network/provider calls:

Binance live = 0
Alpha Vantage = 0
Gemini = 0
Vercel = 0

All A10B1 tests must be offline/synthetic.

============================================================
21. DOCUMENTATION
============================================================

Create:

docs/A10B1_HISTORICAL_OUTCOME_CORE.md

Create:

reviews/OPTION_A_A10B1_REVIEW_CHECKLIST.md

Create:

prompts/OPTION_A_A10B1_IMPLEMENTATION_PROMPT.md

Save this prompt verbatim.

Append D133 to:

docs/DECISIONS.md

Update:

CURRENT_PHASE.md
README.md
docs/ROADMAP.md

only as needed for truthful status.

Expected status after D133:

A10A = DONE / ACCEPTED

A10 = ACTIVE

A10B = ACTIVE / IMPLEMENTATION

A10B1 = REVIEW_PENDING

A10B2+ = NOT STARTED

A11-A14 = LOCKED / FUTURE

============================================================
22. VALIDATION
============================================================

Run focused A10B1 tests first.

Then run:

cd services/engine

ruff check .
pytest -q tests/historical_evaluation
pytest -q tests/test_historical_guard_scope.py

Then run the full engine suite:

pytest -q

No web implementation changed, but CI will still provide the repository
web regression gate after push.

Also run:

git diff --check

Mechanically prove:

services/engine/app/backtest/
services/engine/tests/backtest/
services/engine/research/

have zero diff against the starting SHA.

============================================================
23. EXTERNAL-REVIEW CHECKLIST
============================================================

Leave final A10B1 acceptance boxes unchecked.

The checklist must require external review of:

- seven-timeframe correctness;
- Phase 7 parity;
- allowed divergence containment;
- first-class ambiguity;
- Mode A reconstruction;
- Mode B partial-horizon coverage;
- deterministic/Decimal/UTC semantics;
- Phase 7 non-modification;
- historical guard preservation;
- package boundaries;
- no provider calls;
- no historical result generation.

D133 is an implementation submission, NOT acceptance.

============================================================
24. COMMIT / PUSH
============================================================

Suggested commit:

feat: implement A10 historical outcome core

Push to origin/main.

Inspect resulting CI once.

Do not repeatedly poll.

============================================================
25. FINAL REPORT
============================================================

Return:

- starting SHA;
- D133 implementation SHA;
- changed files;
- package files created;
- exact version constants;
- outcome result/domain model;
- seven-timeframe map;
- Mode A behavior;
- Mode B behavior;
- Phase 7 parity results;
- explicit divergence tests;
- focused test counts;
- full engine test result;
- historical-guard result;
- proof Phase 7 unchanged;
- provider call counts = 0;
- protected research status;
- confirmation no dataset downloaded;
- confirmation no historical result generated;
- CI run/status after one check.

End exactly:

"A10B1 historical outcome core is implemented and submitted for external
review.
A10A remains DONE / ACCEPTED.
A10 remains ACTIVE.
No historical dataset was downloaded.
No historical performance result was generated.
Phase 7 remains frozen and byte-identical.
Protected research remains untouched."
