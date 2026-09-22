# D138 — A10B2A External-Review Hardening (verbatim prompt)

Recorded verbatim. Executed on 2026-09-22 against HEAD `af3c21b0bcc73c234c76b43a3523abd7ff7a8991`.

```text
VSignal — D138 / A10B2A EXTERNAL-REVIEW HARDENING
Final Manifest Integrity + Pass-2 Stream Validation

This is a NARROW correctness hardening of D137.

Do NOT start A10B2B.
Do NOT download Binance history.
Do NOT call any provider.
Do NOT run historical signal evaluation.
Do NOT generate performance results.

============================================================
1. HARD START GATE
============================================================

Expected HEAD exactly:

af3c21b0bcc73c234c76b43a3523abd7ff7a8991

Expected D137 CI:

35709787878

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

D137 external review:

P0 = 0
P1 = 2
P2 = 0

A10B2A is NOT accepted yet.

The scanner/gap/hash architecture is accepted in principle.

Close only the two correctness findings below.

============================================================
3. P1-1 — A FINAL MANIFEST MUST ACTUALLY BE FINAL
============================================================

Current problems:

- HistoricalDatasetManifest.dataset_hash is optional;
- finalize_manifest() can return a "finalized" manifest with no hash;
- relational gap/segment invariants are not mechanically enforced;
- several invariants are asserted only in happy-path tests/documentation.

Freeze:

A finalized HistoricalDatasetManifest MUST contain a valid dataset hash.

dataset_hash:
- required;
- lowercase;
- exactly 64 SHA-256 hex characters.

finalize_manifest():

must require dataset_hash explicitly.

No default None.

If a pre-hash metadata artifact is needed, it must NOT be represented as
a finalized HistoricalDatasetManifest.

Use a separate internal/pre-final type if genuinely necessary, but do not
overbuild scaffolding.

============================================================
4. DOMAIN RELATIONAL INTEGRITY
============================================================

Harden the immutable dataset domain so manually-constructed/corrupted
metadata cannot bypass scanner guarantees.

DatasetGap must validate:

- symbol/timeframe belongs to accepted universe;
- expected_open_time UTC;
- missing_bar_count >= 1.

DatasetSegment must validate:

- symbol/timeframe belongs to accepted universe;
- UTC timestamps;
- segment_index >= 0;
- candle_count >= 1;
- first_open_time <= last_open_time.

DatasetSeriesSummary must validate:

- symbol/timeframe belongs to accepted universe;
- counts >= 0;
- empty series:
    first_open_time = None
    last_open_time = None
    segment_count = 0
- non-empty series:
    first_open_time and last_open_time required;
    first_open_time <= last_open_time;
    segment_count >= 1.

DatasetSeriesScan must mechanically reconcile its own metadata.

For one scan require:

- every segment belongs to summary symbol/timeframe;
- every gap belongs to summary symbol/timeframe;
- segment indices are exactly:
    0, 1, ..., N-1
  in chronological order;
- len(segments) == summary.segment_count;
- sum(segment.candle_count) == summary.candle_count;
- for non-empty series:
    first segment first_open_time == summary.first_open_time;
    last segment last_open_time == summary.last_open_time;
- segment ranges never overlap;
- segments are chronologically ordered;
- no gap record contradicts the segment topology;
- leading/internal/trailing gap metadata is structurally consistent with
  the accepted window/grid where the window is available to the
  validating boundary.

Do not fabricate gaps merely to make malformed metadata pass.

============================================================
5. FINAL MANIFEST PROTOCOL BOUNDARY
============================================================

The accepted production HistoricalDatasetManifest represents:

historical-dataset-v0.1

with:

provider =
BINANCE_SPOT_PUBLIC_KLINES

window =
2022-01-01T00:00:00Z inclusive
2025-01-01T00:00:00Z exclusive

and exactly all 28 accepted series.

The production finalization boundary must not silently create an accepted
manifest for another provider/window.

Synthetic short windows are useful for unit tests, so preserve
testability cleanly.

Possible acceptable designs:

A. keep scan_series()/hasher generic over an injected UTC window, but make
   finalize_manifest() enforce the exact frozen production window;

or

B. introduce a clearly named internal/test metadata finalizer and keep
   the public production finalizer strict.

Do NOT weaken the frozen production contract merely to make unit tests
short.

Do NOT create an alternative dataset version.

============================================================
6. P1-2 — PASS-2 MUST VALIDATE THE ACTUAL HASHED STREAM
============================================================

D137 has a two-pass architecture:

Pass 1:
validate/scan persisted ordered series metadata.

Pass 2:
re-read persisted ordered candles and hash them.

The second pass is part of the dataset trust boundary.

It must NOT assume that a persisted stream remained structurally valid
merely because Pass 1 was valid.

Current add_candle() validation is insufficient.

It currently checks mainly:

- symbol/timeframe;
- open_time UTC;
- strict ascending order;
- count;
- first/last.

That does not catch several persisted-stream corruptions.

============================================================
7. PASS-2 CANDLE VALIDATION
============================================================

Every candle consumed by HistoricalDatasetHasher must still satisfy the
accepted dataset validation boundary.

Reuse the existing A10 dataset validation helper rather than forking
rules.

At minimum verify during Pass 2:

- open_time timezone-aware UTC;
- close_time timezone-aware UTC;
- fetched_at timezone-aware UTC;
- provider == BINANCE;
- market == CRYPTO;
- symbol/timeframe match expected series;
- is_closed == True;
- candle is inside the hasher's dataset window;
- open time is on the accepted timeframe grid;
- accepted market-data validate_candle(candle) passes.

Do not include excluded fields in the hash just because they are
validated.

Still hash exactly:

open_time
open
high
low
close
volume

Do NOT add:

close_time
quote_volume
trade_count
fetched_at
is_closed

to the hash identity.

Valid changes to excluded fields remain hash-neutral.

Invalid values in excluded fields must be rejected.

Example:

quote_volume changes from 100 to 200:
VALID
same hash

quote_volume changes to -1:
INVALID
reject

============================================================
8. PASS-1 / PASS-2 STRUCTURAL CONSISTENCY
============================================================

The Pass-2 stream must also match the structural metadata produced by
Pass 1.

Count + first + last alone are NOT sufficient.

Example that must be rejected:

Pass 1:
00:00, 01:00, 02:00, 03:00

Pass 2:
00:00, 00:30, 02:30, 03:00

The second stream has:

same count
same first
same last
strict ascending order

but it is NOT the scanned dataset.

Therefore the hasher must validate the Pass-2 topology against Pass-1
metadata.

Preferred contract:

HistoricalDatasetHasher receives the canonical DatasetSeriesScan objects,
not only DatasetSeriesSummary objects.

Exact API is your choice, but it must remain bounded-memory.

For each Pass-2 series, derive structural state incrementally and require
at end_series():

- exact candle count;
- exact first open;
- exact last open;
- exact segment count;
- exact segment boundaries;
- exact segment indices/order;
- exact gap expected_open_time values;
- exact gap missing_bar_count values.

No full candle collection.

Small gap/segment metadata lists are allowed.

Do not require hashed OHLC content to equal anything stored from Pass 1;
Pass 1 intentionally does not retain full candle contents.

If a valid hashed OHLC field changes:

the resulting hash SHOULD change.

If structural candle identity/topology changes:

reject the stream.

============================================================
9. DO NOT BREAK TWO-PASS PURPOSE
============================================================

Do NOT solve P1-2 by buffering all candles from Pass 1.

Do NOT retain a million-candle tuple/list.

Keep:

Pass 1:
streaming validation + metadata

Pass 2:
streaming validation + hash

bounded memory in both passes.

If useful, factor a small shared structural tracker so scanner and hasher
cannot drift.

Avoid duplicating a second gap algorithm with subtly different
semantics.

============================================================
10. HASH DETERMINISM MUST REMAIN
============================================================

Preserve the accepted byte format unless a correctness issue genuinely
requires a change.

Keep:

UTF-8
LF terminated
TAB-separated explicit records
canonical_timestamp
canonical_decimal

Keep deterministic exclusion of:

close_time
quote_volume
trade_count
fetched_at
is_closed

Preserve:

Decimal("1.0") == Decimal("1.00") for hashing
signed zero canonicalization
Decimal-context independence
mapping/insertion-order independence.

No version bump is expected.

============================================================
11. REQUIRED REGRESSIONS — MANIFEST
============================================================

Add tests proving rejection of:

- finalized manifest without dataset_hash;
- malformed/non-lowercase/non-64 hash;
- wrong dataset version;
- wrong provider;
- production finalization with non-frozen window;
- missing series;
- duplicate series;
- empty accepted series;
- summary first_open_time > last_open_time;
- non-empty summary with segment_count == 0;
- segment whose symbol/timeframe differs from its summary;
- gap whose symbol/timeframe differs from its summary;
- non-contiguous segment_index values;
- summary.segment_count mismatch;
- segment candle total mismatch;
- overlapping segment ranges;
- summary first/last inconsistent with segment boundaries.

Do not merely assert these invariants on scanner-generated happy-path
metadata.

Construct malformed metadata intentionally and prove it is rejected.

============================================================
12. REQUIRED REGRESSIONS — HASH PASS 2
============================================================

Add tests proving Pass 2 rejects:

- wrong provider;
- wrong market;
- non-closed candle;
- naive close_time;
- non-UTC close_time;
- naive fetched_at;
- non-UTC fetched_at;
- candle outside window;
- off-grid interior candle;
- malformed OHLC rejected by accepted validate_candle;
- negative volume;
- negative quote_volume;
- negative trade_count;
- changed internal gap topology with:
    same count,
    same first,
    same last;
- changed segment boundaries with:
    same count,
    same first,
    same last.

Also prove:

valid fetched_at change only:
same hash

valid quote_volume change only:
same hash

valid trade_count change only:
same hash

valid hashed OHLC change:
different hash

same exact stream:
same hash.

============================================================
13. EXISTING ACCEPTED BEHAVIOR
============================================================

Preserve:

- exact frozen universe;
- seven timeframes;
- four crypto symbols;
- no cross-asset symbols;
- leading/internal/trailing gaps;
- no repair/fill/interpolation;
- O(1) candle-stream scanner;
- two-pass architecture;
- canonical Decimal serialization;
- canonical timestamp format;
- gap/segment metadata only;
- A10B1 semantics;
- Phase 7 byte identity;
- protected research isolation.

============================================================
14. A10B1 STRUCTURAL GUARD NARROWING
============================================================

External review accepts the D137 guard narrowing.

It is legitimate for A10 to import exactly:

app.backtest.canonical.canonical_decimal

as the accepted public serialization primitive.

Keep all other app.backtest imports forbidden from
app.historical_evaluation.

Do not broaden this exception.

No further A10B1 guard change is requested.

============================================================
15. SCOPE
============================================================

Allowed runtime changes:

services/engine/app/historical_evaluation/

Allowed tests:

services/engine/tests/historical_evaluation/

Documentation/status updates as needed.

ZERO changes under:

services/engine/app/backtest/
services/engine/tests/backtest/
services/engine/research/
apps/web/

Do not start:

A10B2B
provider.py
Binance pagination
filesystem persistence
download CLI
historical replay
metrics
API
UI
deployment

============================================================
16. NETWORK
============================================================

Binance = 0
Alpha Vantage = 0
Gemini = 0
Vercel = 0

All tests offline and synthetic.

============================================================
17. DOCUMENTATION
============================================================

Update:

docs/A10B2A_HISTORICAL_DATASET_CORE.md
reviews/OPTION_A_A10B2A_REVIEW_CHECKLIST.md
docs/DECISIONS.md

Update:

CURRENT_PHASE.md
README.md
docs/ROADMAP.md

only as needed for truthful status.

Create:

prompts/OPTION_A_A10B2A_EXTERNAL_REVIEW_HARDENING_PROMPT.md

Save this prompt verbatim.

Expected status after D138:

A10A = DONE / ACCEPTED
A10B1 = DONE / ACCEPTED

A10B = ACTIVE / IMPLEMENTATION
A10B2 = ACTIVE / IMPLEMENTATION
A10B2A = EXTERNAL_REVIEW_HARDENED / REVIEW_PENDING
A10B2B = LOCKED / NOT STARTED

A10 = ACTIVE / NOT COMPLETE

============================================================
18. VALIDATION
============================================================

Run:

cd services/engine

ruff check .
pytest -q tests/historical_evaluation
pytest -q tests/test_historical_guard_scope.py
pytest -q

Then:

git diff --check

Prove zero diff against D137 under:

services/engine/app/backtest/
services/engine/tests/backtest/
services/engine/research/
apps/web/

A10B1 outcome runtime must remain unchanged.

============================================================
19. REVIEW CHECKLIST
============================================================

Record:

P1-1 CLOSED
P1-2 CLOSED

But leave FINAL A10B2A acceptance boxes unchecked.

D138 is hardening submission, NOT acceptance.

The final reviewer must independently verify the fixes.

============================================================
20. COMMIT / PUSH
============================================================

Suggested commit:

fix: harden A10 historical dataset integrity

Push to origin/main.

Inspect resulting CI once.

Do not repeatedly poll.

============================================================
21. FINAL REPORT
============================================================

Return:

- starting SHA;
- D138 SHA;
- changed files;
- P1-1 closure;
- P1-2 closure;
- finalized-manifest hash requirement;
- frozen production finalization behavior;
- relational scan/manifest invariants;
- Pass-2 validation behavior;
- Pass-1/Pass-2 topology matching;
- confirmation bounded memory preserved;
- focused test result;
- full engine result;
- historical guard result;
- proof Phase 7/research/A10B1 unchanged;
- provider calls = 0;
- confirmation no historical dataset downloaded;
- confirmation no historical performance result generated;
- CI state after one check.

End exactly:

"A10B2A external-review hardening is complete and submitted for final
acceptance.
A10A and A10B1 remain DONE / ACCEPTED.
A10 remains ACTIVE.
A10B2B has not started.
No historical dataset was downloaded.
No historical performance result was generated.
Phase 7 remains frozen and byte-identical.
Protected research remains untouched."```
