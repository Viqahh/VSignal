VSignal — D134 / A10B1 EXTERNAL-REVIEW HARDENING
Historical Outcome Core

This is a NARROW correctness hardening of D133.

Do NOT start A10B2.
Do NOT download historical data.
Do NOT run historical evaluation.
Do NOT produce performance numbers.
Do NOT modify Phase 7.

============================================================
1. HARD START GATE
============================================================

Expected HEAD exactly:

d3c9cf2200d0304338331807a86140b37104f0ee

Expected D133 CI:

35702185894

Require:

- clean working tree;
- exact HEAD;
- CI belongs to exact HEAD;
- engine = completed / success;
- web = completed / success;
- overall CI = success.

If any condition fails:

STOP.

============================================================
2. EXTERNAL REVIEW VERDICT
============================================================

D133 review:

P0 = 0
P1 = 2
P2 = 2

A10B1 is NOT accepted yet.

Close only the findings below.

Do not broaden scope.

============================================================
3. P1-1 — AMBIGUOUS MUST NOT ASSERT A STOP EXIT
============================================================

Current A10 `_scan()` behavior can construct:

TargetState.AMBIGUOUS
exit_reference = stop

when a lower-timeframe candle itself spans both target and stop.

That is semantically wrong for A10.

AMBIGUOUS means:

authoritative evidence proves both barriers occurred within the
evaluated interval/candle, but ordering cannot be established.

Therefore no authoritative exit barrier is known.

Freeze:

For EVERY `TargetState.AMBIGUOUS` result:

exit_reference = None

Do this consistently for:

- base-timeframe irreducible ambiguity;
- Mode A lower-timeframe ambiguity;
- Mode B lower-timeframe ambiguity.

`occurred_at` may remain the timestamp of the candle in which ambiguity
was established.

`evidence_timeframe` should remain the lower timeframe when lower
evidence was the source of the ambiguity.

Do NOT convert AMBIGUOUS into:

SL_HIT
TP_HIT

Do NOT invent an execution price.

Add invariant tests:

- every AMBIGUOUS result has exit_reference is None;
- Mode A lower-TF ambiguous candle => AMBIGUOUS + None;
- Mode B exact lower-TF coverage with an ambiguous candle =>
  AMBIGUOUS + None;
- irreducible base ambiguity remains AMBIGUOUS + None.

If the cleanest implementation is to allow the internal `_Hit`
exit_reference to be optional, do so narrowly.

Do not weaken Decimal checks for resolved outcomes.

============================================================
4. P1-2 — ENFORCE THE UTC CONTRACT AT THE PURE BOUNDARY
============================================================

D133 claims UTC-only semantics, but the runtime currently validates only
some timestamps.

The canonical `Candle` model itself does not mechanically guarantee UTC,
so the historical resolver must defend its own pure input boundary.

Add deterministic UTC validation for every candle timestamp that may be
consumed by the resolver:

base series:
- open_time
- close_time

supplied lower-timeframe series:
- open_time
- close_time

Require:

- timezone-aware;
- UTC offset exactly zero.

Reject:

- naive datetime;
- non-UTC offset datetime.

Use the existing stable:

NonUtcTimestampError

Do not silently convert timestamps.

Do not call astimezone() as a normalization shortcut.

The resolver may validate input series once near its public boundary;
avoid repeated per-candle validation deep inside every helper.

Also harden:

HistoricalTargetOutcome.__post_init__()

If `occurred_at is not None`, require timezone-aware UTC.

This domain invariant is defense-in-depth because callers may construct a
HistoricalTargetOutcome directly.

Add tests for at least:

- naive base open_time rejected;
- naive base close_time rejected;
- non-UTC base timestamp rejected;
- naive lower open_time rejected;
- naive lower close_time rejected;
- non-UTC lower timestamp rejected;
- direct HistoricalTargetOutcome with naive occurred_at rejected;
- direct HistoricalTargetOutcome with non-UTC occurred_at rejected;
- UTC outcome remains valid.

Preserve ordinary incomplete evidence as:

INSUFFICIENT_DATA

not an exception.

Timestamp contract violations are input-contract errors and may raise.

============================================================
5. P2-1 — ACCEPT AND DOCUMENT MODE-B CLOSE-TIME CORRECTION
============================================================

External review ACCEPTS D133's Mode B expected-count correction.

The accepted semantic remains:

exact authoritative lower-timeframe coverage of the entire evaluation
horizon, otherwise INSUFFICIENT_DATA.

The original A10A design formula:

(expires_at - entry_time) / lower_timeframe_seconds

was mechanically incomplete under Binance's inclusive close-time
convention.

Annotate:

docs/A10_HISTORICAL_SIGNAL_EVALUATION_V2_DESIGN.md

Do NOT rewrite accepted design history.

Add a clearly labeled D134 implementation clarification near Mode B:

For candle systems where:

close_time = open_time + interval - epsilon

exact count is convention-aware:

epsilon =
  lower_candle_interval
  - (first.close_time - first.open_time)

covered_duration =
  (expires_at - entry_time) + epsilon

Require:

covered_duration % lower_interval == 0

expected_count =
  covered_duration / lower_interval

plus the already-accepted structural requirements:

first.open_time == entry_time
last.close_time == expires_at
canonical spacing
no gaps
no overlap
same symbol/provider
observed count == expected count

State explicitly:

- this is a formula clarification, not a new outcome semantic;
- Binance's current epsilon is 1 ms;
- runtime derives it from authoritative candles rather than hard-coding
  1 ms;
- exact gap-free coverage remains mandatory.

Do NOT bump:

historical-evaluation-v0.2
historical-dataset-v0.1
historical-outcome-policy-v0.2

No version bump is required for this clarification.

============================================================
6. P2-2 — STRENGTHEN LEGACY PARITY COVERAGE
============================================================

Keep the existing nine required parity cases.

Do NOT replace them.

Add a compact representative cross-timeframe matrix proving that shared
non-divergent behavior is not accidentally H1-specific.

For each legacy base timeframe:

M15
H1
H4

mechanically cover at minimum:

- target intrabar;
- target gap;
- stop gap;
- expiration;
- insufficient data.

BUY/SELL mirror coverage already exists elsewhere; avoid an unnecessary
Cartesian explosion.

For lower-timeframe ambiguity parity:

keep the existing H1 -> M15 target-first and stop-first cases because
that is a valid common hierarchy for both resolvers.

Do NOT manufacture lower-TF parity combinations Phase 7 itself does not
support.

All shared cases must still compare:

state
exit_reference
occurred_at
resolution

directly against the public:

app.backtest.barriers.resolve_target

No copied Phase 7 expected constants as a substitute for actually running
the public resolver.

============================================================
7. PRESERVE ALL ACCEPTED D133 BEHAVIOR
============================================================

Do not change:

- version identities;
- EvidenceClass;
- TargetState vocabulary;
- seven-timeframe universe;
- finest-first map;
- open-first ordering;
- target-gap capping;
- stop-gap observed-open semantics;
- Mode A OHLC reconstruction;
- Mode B exact-coverage semantics;
- incomplete evidence => INSUFFICIENT_DATA;
- expanded timeframe support;
- Phase 7 public behavior;
- packaging boundary.

Exactly the accepted three divergence classes remain:

1. first-class AMBIGUOUS;
2. expanded timeframes;
3. partial-horizon resolution.

No fourth divergence.

============================================================
8. PHASE 7 / RESEARCH HARD BOUNDARY
============================================================

ZERO edits under:

services/engine/app/backtest/
services/engine/tests/backtest/
services/engine/research/

Do not move guard baseline hashes.

Do not modify:

tests/test_historical_guard_scope.py

unless an existing test itself genuinely fails for an unrelated reason;
do not weaken it.

Expected Phase 7 tree hash remains:

b08270aa6203264b0e1769783652437ab3fc01e4

============================================================
9. SCOPE
============================================================

Allowed runtime edits should remain narrowly inside:

services/engine/app/historical_evaluation/

Allowed tests:

services/engine/tests/historical_evaluation/

Documentation/status updates as required.

Do NOT implement:

dataset.py
opportunities.py
replay.py
aggregation.py
report.py

Do NOT implement:

dataset acquisition
Binance historical pagination
opportunity generation
AUTO replay
risk orchestration
metrics
Signal Coverage
ReportCore
API
database
UI
deployment

A10B2 remains NOT STARTED.

============================================================
10. NETWORK
============================================================

Binance live = 0
Alpha Vantage = 0
Gemini = 0
Vercel = 0

All tests synthetic/offline.

============================================================
11. TESTS
============================================================

Run focused tests first:

cd services/engine
ruff check .
pytest -q tests/historical_evaluation

Then:

pytest -q tests/test_historical_guard_scope.py

Then full engine:

pytest -q

Required new regressions:

- base AMBIGUOUS => exit_reference None;
- Mode A lower ambiguity => exit_reference None;
- Mode B lower ambiguity => exit_reference None;
- outcome domain naive occurred_at rejection;
- outcome domain non-UTC occurred_at rejection;
- naive/non-UTC base candle timestamps rejected;
- naive/non-UTC lower candle timestamps rejected;
- M15/H1/H4 representative parity matrix.

============================================================
12. REVIEW CHECKLIST
============================================================

Update:

reviews/OPTION_A_A10B1_REVIEW_CHECKLIST.md

Record:

P1-1 CLOSED
P1-2 CLOSED
P2-1 ACCEPTED / DOCUMENTED
P2-2 CLOSED

But leave FINAL A10B1 acceptance boxes unchecked.

D134 is hardening submission, not acceptance.

============================================================
13. DOCUMENTATION
============================================================

Update:

docs/A10B1_HISTORICAL_OUTCOME_CORE.md
docs/A10_HISTORICAL_SIGNAL_EVALUATION_V2_DESIGN.md
docs/DECISIONS.md

Update:

CURRENT_PHASE.md
README.md
docs/ROADMAP.md

only as needed for truthful status.

Create:

prompts/OPTION_A_A10B1_EXTERNAL_REVIEW_HARDENING_PROMPT.md

Save this prompt verbatim.

Expected status:

A10A = DONE / ACCEPTED
A10 = ACTIVE
A10B = ACTIVE / IMPLEMENTATION
A10B1 = EXTERNAL_REVIEW_HARDENED / REVIEW_PENDING
A10B2 = NOT STARTED
A11-A14 = LOCKED / FUTURE

============================================================
14. VALIDATION / PROTECTED-TREE PROOF
============================================================

Run:

git diff --check
git status --short
git diff --name-only

Prove against the D133 starting SHA:

git diff d3c9cf2200d0304338331807a86140b37104f0ee -- \
  services/engine/app/backtest \
  services/engine/tests/backtest \
  services/engine/research \
  tests/test_historical_guard_scope.py

must be empty.

============================================================
15. COMMIT / PUSH
============================================================

Suggested commit:

fix: harden A10 historical outcome core

Push to origin/main.

Inspect resulting CI once.

Do not repeatedly poll.

============================================================
16. FINAL REPORT
============================================================

Return:

- starting SHA;
- D134 SHA;
- changed files;
- closure of P1-1;
- closure of P1-2;
- disposition of P2-1;
- closure of P2-2;
- exact AMBIGUOUS invariant;
- UTC boundary behavior;
- convention-aware Mode B formula;
- updated parity matrix/results;
- focused test count;
- full engine result;
- historical guard result;
- proof Phase 7 unchanged;
- provider calls = 0;
- confirmation no dataset downloaded;
- confirmation no historical result generated;
- protected research status;
- CI run/status after one check.

End exactly:

"A10B1 external-review hardening is complete and submitted for final
acceptance.
A10A remains DONE / ACCEPTED.
A10 remains ACTIVE.
A10B2 has not started.
No historical dataset was downloaded.
No historical performance result was generated.
Phase 7 remains frozen and byte-identical.
Protected research remains untouched."
