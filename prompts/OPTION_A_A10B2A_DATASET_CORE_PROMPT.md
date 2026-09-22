VSignal — D137 / A10B2A
HISTORICAL DATASET CORE
Manifest + Deterministic Hash + Gap/Segment Logic

This is the FIRST A10B2 implementation slice.

Implement the PURE/OFFLINE historical dataset core only.

DO NOT download Binance historical data.
DO NOT call any provider.
DO NOT run historical signal evaluation.
DO NOT produce any historical performance result.

============================================================
1. HARD START GATE
============================================================

Expected HEAD exactly:

596e44d4441533acecf2e2c29963a59f979f1f69

Expected D136 CI:

35707264756

Require ALL:

- clean working tree;
- exact expected HEAD;
- CI run belongs to exact expected SHA;
- engine = completed / success;
- web = completed / success;
- overall CI = success.

If any condition fails or CI is still in progress:

STOP.

Do not edit.

============================================================
2. ACCEPTED STATUS
============================================================

A10A = DONE / ACCEPTED
A10B1 = DONE / ACCEPTED

A10B = ACTIVE / IMPLEMENTATION
A10B2 = UNLOCKED / NEXT

This task starts:

A10B2A = ACTIVE / IMPLEMENTATION

A10B2B remains NOT STARTED / LOCKED pending A10B2A acceptance.

A10 overall remains ACTIVE / NOT COMPLETE.

============================================================
3. AUTHORITATIVE DESIGN
============================================================

Read:

docs/A10_HISTORICAL_SIGNAL_EVALUATION_V2_DESIGN.md

Especially:

§6 Dataset protocol
§6.1 frozen window
§6.2 acquisition rules
§6.3 gaps / contiguous segments
§6.4 dataset identity
§7 volume expectations

Do not redesign the accepted protocol.

Frozen identity:

historical-dataset-v0.1

Evidence class remains:

HISTORICAL_SIMULATED

============================================================
4. HARD RESEARCH / PHASE-7 BOUNDARY
============================================================

Do NOT read or modify:

services/engine/research/

Do NOT consume any prior research dataset.

Do NOT consume:

2025 model performance
2026 external holdout
Phase 8 result artifacts
ML dataset artifacts
R2 artifacts

Keep:

R2C = LOCKED / DO NOT RUN
Phase 12B = LOCKED / DO NOT RUN
2025 MODEL PERFORMANCE = UNCONSUMED
2026 EXTERNAL HOLDOUT = UNTOUCHED

ZERO edits under:

services/engine/app/backtest/
services/engine/tests/backtest/

Phase 7 remains byte-identical.

The only accepted reusable Phase-7 primitive for this slice is the
stable PUBLIC canonical Decimal serialization discipline:

app.backtest.canonical.canonical_decimal
(or its public export)

Do not copy/fork canonical_decimal.

============================================================
5. FROZEN DATASET UNIVERSE
============================================================

Freeze exact constants in the historical_evaluation package.

Window:

2022-01-01T00:00:00Z inclusive
2025-01-01T00:00:00Z exclusive

Symbols:

BTCUSDT
ETHUSDT
BNBUSDT
SOLUSDT

Timeframes:

M1
M5
M15
M30
H1
H4
D1

Canonical provider identity for the A10 dataset manifest:

BINANCE_SPOT_PUBLIC_KLINES

Individual Candle objects must still carry the accepted canonical:

provider = BINANCE
market = CRYPTO

Do not add Gold / Silver / Oil / Forex here.
Those are a future cross-asset expansion, not A10B2.

============================================================
6. PACKAGE SCOPE
============================================================

Add only the minimum dataset-core implementation under:

services/engine/app/historical_evaluation/

Expected:

dataset.py

Modify:

domain.py
errors.py
__init__.py

only where genuinely needed for public immutable dataset-core types.

Do NOT implement yet:

provider acquisition
HTTP pagination
snapshot file writing
dataset download CLI
replay.py
opportunities.py
aggregation.py
report.py

Do not create empty placeholder modules.

============================================================
7. IMMUTABLE DATASET DOMAIN
============================================================

Implement frozen immutable types sufficient for A10B2A.

At minimum design clean equivalents of:

DatasetSeriesKey
DatasetGap
DatasetSegment
DatasetSeriesSummary
HistoricalDatasetManifest

Exact naming may differ slightly if clearer.

Required semantics:

DatasetSeriesKey:
- symbol
- timeframe

DatasetGap:
- symbol
- timeframe
- expected_open_time
- missing_bar_count

DatasetSegment:
- symbol
- timeframe
- segment_index
- first_open_time
- last_open_time
- candle_count

DatasetSeriesSummary:
- symbol
- timeframe
- candle_count
- first_open_time
- last_open_time
- segment_count

HistoricalDatasetManifest:
- dataset_version
- provider_identity
- window_start
- window_end
- canonical series summaries
- canonical gaps
- canonical segments
- dataset_hash when finalized

All timestamp fields:

timezone-aware UTC only.

All collections that are part of finalized immutable state should be
tuples / read-only structures, not mutable registries.

No wall-clock generated_at inside the deterministic dataset identity.

============================================================
8. DATASET-CORE ERROR SURFACE
============================================================

Add a small stable A10-owned dataset error hierarchy only as needed.

Distinguish at least:

- invalid dataset metadata / universe;
- non-UTC timestamps;
- out-of-order candles;
- duplicate candle open time;
- off-grid / non-integral interval discontinuity;
- wrong symbol/timeframe/provider/market;
- candle outside frozen window;
- non-closed candle;
- incomplete/mismatched hash stream.

Do not turn an ordinary detected GAP into an exception.

A gap is legitimate manifest evidence.

============================================================
9. REUSE ACCEPTED MARKET-DATA VALIDATION
============================================================

Reuse unmodified:

app.market_data.validation.validate_candle
app.market_data.validation.validate_sequence

Do not fork their price/OHLC integrity rules.

For each candle:

call the accepted single-candle validator.

Within a contiguous segment:

the accepted sequence validator must remain the authority for exact
interval spacing.

Because validate_sequence correctly rejects a gap, A10B2A must detect the
gap boundary first, close the current segment, then validate only within
each contiguous segment.

Do NOT call validate_sequence across a known gap.

Use:

TIMEFRAME_SECONDS_V2

for the accepted seven-timeframe interval domain.

Do not use frozen v1 TIMEFRAME_SECONDS.

============================================================
10. STRICT UTC / METADATA BOUNDARY
============================================================

Do not trust Candle's type annotation alone.

For every consumed candle require:

open_time:
  timezone-aware
  UTC offset exactly zero

close_time:
  timezone-aware
  UTC offset exactly zero

fetched_at:
  timezone-aware
  UTC offset exactly zero

Never silently normalize via astimezone().

Require:

candle.provider == "BINANCE"
candle.market == "CRYPTO"
candle.symbol == expected series symbol
candle.timeframe == expected series timeframe

Require:

candle.is_closed is True

Dataset core validates accepted materialized data;
it does not silently repair malformed candles.

============================================================
11. FROZEN WINDOW VALIDATION
============================================================

A candle retained in historical-dataset-v0.1 must belong to the accepted
window.

Require at minimum:

window_start <= candle.open_time < window_end

and:

candle.close_time < window_end

and candle must be closed.

No included candle may cross outside the accepted end boundary.

Do not silently clip an already-materialized input series.

B2B acquisition will be responsible for filtering provider responses
before final dataset construction.

Invalid supplied dataset-core input should fail loudly.

============================================================
12. CANONICAL ORDER
============================================================

The final dataset order is:

(symbol, timeframe, open_time) ascending.

Provider response order is not authoritative.

For A10B2A:

- series keys have one deterministic canonical order;
- candles inside each series must reach the scanner in ascending
  open_time order;
- duplicate and backwards timestamps are errors.

Do NOT call list(...).sort(...) on a multi-million candle stream inside
the core.

A10B2B will be responsible for delivering canonically ordered persisted
streams from provider acquisition.

A10B2A must VERIFY order, not repair order.

============================================================
13. GAP DETECTION
============================================================

Detect gaps using expected OPEN-TIME interval spacing from:

TIMEFRAME_SECONDS_V2[timeframe]

A gap is represented exactly as:

(symbol, timeframe, expected_open_time, missing_bar_count)

Record:

- leading gap from frozen window start;
- internal gaps;
- trailing gap before frozen window end.

Do not limit detection to gaps between two observed candles.

For an internal delta:

delta == interval:
  contiguous

delta > interval AND delta is an exact integer multiple:
  record missing candles

delta == 0:
  duplicate => error

delta < 0:
  out-of-order => error

delta > 0 but not an exact integral interval multiple:
  off-grid dataset => error

Never:

fill
interpolate
forward-fill
synthesize
substitute another provider

============================================================
14. CONTIGUOUS SEGMENTS
============================================================

Partition every series at each detected gap.

A DatasetSegment must describe one maximal contiguous observed run.

Examples:

no gaps:
  one segment

one internal gap:
  two segments

leading/trailing gap:
  does NOT create an empty fake segment;
  record the boundary gap plus the actual observed segment(s).

Each observed candle belongs to exactly one segment.

Segment indices:

0..N-1

in chronological order.

Do not retain millions of Candle objects inside DatasetSegment metadata.

Segments are metadata boundaries, not giant in-memory candle tuples.

============================================================
15. EMPTY SERIES
============================================================

A final complete A10 dataset requires every accepted symbol × timeframe
series to contain authoritative candles.

For a complete HistoricalDatasetManifest:

all 4 × 7 = 28 canonical series keys must exist.

A wholly empty series is NOT a valid finalized historical dataset.

Unit-level scanning helpers may represent/test an empty stream if useful,
but final manifest construction must reject an incomplete/empty accepted
universe.

No missing series is silently omitted.

============================================================
16. STREAMING / BOUNDED-MEMORY REQUIREMENT
============================================================

This is load-bearing.

M1 is approximately 6.3 million candles across four symbols.

Do NOT design the dataset core around:

all_candles: list[Candle]

for the entire dataset.

Series scanning must accept a one-pass Iterable[Candle].

It must be possible to derive:

count
first open
last open
gaps
segments

while holding only bounded state plus manifest metadata.

Do not use:

len(candles)
candles[index]
sorted(candles)
list(candles)

inside the streaming scanner.

A small list for returned gaps/segment METADATA is acceptable.

Add a regression using a deliberately single-pass iterable that does not
support len/index/reiteration.

============================================================
17. TWO-PASS HASH ARCHITECTURE
============================================================

The accepted hash format places per-series:

candle count
first open
last open

before the serialized candles.

Those summary values are not known until the series has been scanned.

Therefore freeze a bounded-memory TWO-PASS architecture:

PASS 1:
scan/validate the ordered candle stream and produce immutable series
summary + gaps + segment metadata.

PASS 2:
re-read the persisted ordered candle stream and feed it into the
canonical dataset hasher.

A10B2A implements the pure scanner and incremental hasher.

It does NOT implement persistence yet.

A10B2B will persist acquisition output so a second streaming pass is
possible without holding the full dataset in RAM.

Do not fake one-pass hashing by buffering an entire M1 series.

============================================================
18. CANONICAL DATASET HASH
============================================================

Implement deterministic SHA-256 according to accepted §6.4.

Hash identity includes, in this semantic order:

historical-dataset-v0.1
provider identity
window start
window end

then for every (symbol, timeframe) in canonical sorted order:

symbol
timeframe
candle_count
first_open_time
last_open_time

then every candle in ascending open_time order:

open_time
open
high
low
close
volume

Use:

canonical_decimal(...)

for every Decimal field.

Do NOT include fields not frozen by §6.4 in candle-content hashing:

close_time
quote_volume
trade_count
fetched_at
is_closed

Those fields are still validated where applicable; they simply are not
part of the accepted hash formula.

Provider identity appears in the dataset header.

Use an exact documented canonical byte serialization with unambiguous
field boundaries.

Recommended:

UTF-8
one canonical scalar per line
explicit series/candle record markers

but the exact implementation must be:

- deterministic;
- documented;
- covered by golden-vector tests;
- independent of dict order;
- independent of Decimal context;
- independent of acquisition fetched_at.

Do not use:

repr()
pickle
Python object hashing
JSON with uncontrolled key/order/number formatting.

============================================================
19. CANONICAL TIMESTAMP SERIALIZATION
============================================================

Define exactly one A10 dataset timestamp serializer.

Requirements:

- input must already be UTC;
- preserve the complete timestamp precision;
- one canonical textual representation;
- no locale;
- no wall-clock;
- no silent timezone conversion.

Use the same serializer for:

window bounds
series first/last open time
candle open time
gap/segment manifest serialization where serialized.

Golden tests must prove equivalent UTC data has byte-identical output.

============================================================
20. INCREMENTAL HASHER CONTRACT
============================================================

Prefer a small stateful incremental hasher rather than requiring all
candles in memory.

It should be possible to do conceptually:

hasher = HistoricalDatasetHasher(manifest_without_hash)

for each canonical SeriesSummary:
    hasher.begin_series(summary)
    for candle in second_pass_stream:
        hasher.add_candle(candle)
    hasher.end_series()

dataset_hash = hasher.finalize()

Exact API may differ, but enforce:

- canonical 28-series ordering;
- no missing series;
- no duplicate series;
- exactly summary.candle_count candles;
- first/last candle open times agree with summary;
- candle symbol/timeframe agree;
- strict ascending open times;
- finalize only after every required series is supplied;
- adding after finalize fails;
- finalization is deterministic.

Hasher keeps no full-candle collection.

============================================================
21. MANIFEST FINALIZATION
============================================================

A finalized HistoricalDatasetManifest must contain:

version
provider
window
28 series summaries
all gaps
all segments
dataset_hash

Canonical sort manifest collections regardless of construction order.

Invariant tests:

sum(segment.candle_count for one series)
==
series_summary.candle_count

Every gap:
missing_bar_count >= 1

Every segment:
candle_count >= 1
first_open_time <= last_open_time

segment ranges for one series do not overlap.

Manifest hash must be lowercase 64-character SHA-256 hex.

============================================================
22. DETERMINISM TESTS
============================================================

Test at minimum:

same candle content => same hash

different mapping/insertion order => same hash

different Decimal context precision => same hash

Decimal("1.0") vs Decimal("1.00")
=> same canonical hash

signed Decimal zero variants
=> same canonical hash

different fetched_at only
=> same hash

different quote_volume only
=> same hash

different trade_count only
=> same hash

change open/high/low/close/volume
=> different hash

change one candle open_time
=> different hash or validation failure

change provider identity
=> different hash

change window
=> different hash

missing/duplicate/reordered series
=> rejected

missing/duplicate/reordered candle in hash stream
=> rejected

Do not weaken validation merely to create hash tests.

============================================================
23. GAP / SEGMENT TESTS
============================================================

Cover at minimum:

no gap => one segment

one missing candle =>
one DatasetGap
two segments

multiple consecutive missing candles =>
one gap with exact missing_bar_count

multiple gaps =>
N+1 observed segments as appropriate

leading gap recorded

trailing gap recorded

leading + internal + trailing gaps

duplicate open time rejected

backwards open time rejected

off-grid timestamp rejected

gap is NOT repaired

scanner never bridges segment validation across gap

single-pass generator works

M1/M5/M15/M30/H1/H4/D1 interval logic works

============================================================
24. MARKET-DATA VALIDATION TESTS
============================================================

Prove A10B2A still uses the accepted market-data validation behavior.

Cover malformed candle examples such as:

high below open/close
low above open/close
negative volume
open_time >= close_time

and show dataset scanning rejects them via accepted validation.

Do not duplicate these rules in A10 with subtly different semantics.

============================================================
25. SCOPE — DO NOT IMPLEMENT YET
============================================================

A10B2A must NOT implement:

Binance HTTP calls
Binance pagination
rate limiting
retry
download checkpointing
filesystem snapshot format
gzip/parquet/jsonl materialization
provider page dedup
acquisition CLI
real dataset manifest
real dataset hash
historical replay
opportunity generation
strategy/AUTO evaluation
risk orchestration
target evaluation over real history
metrics
win rates
Signal Coverage
ReportCore
database
API
web UI
Vercel

No real historical dataset should exist after D137.

============================================================
26. PROVIDER CALL BUDGET
============================================================

Binance = 0
Alpha Vantage = 0
Gemini = 0
Vercel = 0

Everything synthetic and offline.

============================================================
27. TEST / FILE SCOPE
============================================================

Create focused tests under:

services/engine/tests/historical_evaluation/

Suggested:

test_dataset_domain.py
test_dataset_scan.py
test_dataset_hash.py

Keep helpers small.

Do not modify accepted A10B1 outcome semantics unless a genuine
regression is discovered.

A10B1's 97 focused tests must remain green.

============================================================
28. DOCUMENTATION
============================================================

Create:

docs/A10B2A_HISTORICAL_DATASET_CORE.md

Create:

reviews/OPTION_A_A10B2A_REVIEW_CHECKLIST.md

Create:

prompts/OPTION_A_A10B2A_DATASET_CORE_PROMPT.md

Save this prompt verbatim.

Append D137 to:

docs/DECISIONS.md

Update:

CURRENT_PHASE.md
README.md
docs/ROADMAP.md

only as required for truthful status.

Expected status after D137:

A10A = DONE / ACCEPTED
A10B1 = DONE / ACCEPTED

A10B = ACTIVE / IMPLEMENTATION
A10B2 = ACTIVE / IMPLEMENTATION
A10B2A = REVIEW_PENDING
A10B2B = LOCKED / NOT STARTED

A10 = ACTIVE / NOT COMPLETE
A11-A14 = LOCKED / FUTURE

============================================================
29. VALIDATION
============================================================

Run:

cd services/engine

ruff check .

pytest -q tests/historical_evaluation

pytest -q tests/test_historical_guard_scope.py

pytest -q

Then from repo root:

git diff --check
git status --short
git diff --name-only

Prove ZERO diff against starting SHA under:

services/engine/app/backtest/
services/engine/tests/backtest/
services/engine/research/
apps/web/

Do not move research-guard baselines.

============================================================
30. REVIEW CHECKLIST
============================================================

Leave final A10B2A external-review acceptance boxes UNCHECKED.

The checklist must ask an external reviewer to verify:

- exact frozen universe/window/provider identity;
- streaming scanner is truly bounded-memory;
- accepted market-data validation is reused;
- UTC/Decimal semantics;
- leading/internal/trailing gap detection;
- contiguous segment correctness;
- no gap repair;
- complete 28-series manifest requirement;
- exact deterministic canonical hash bytes;
- incremental hasher stream integrity;
- context-independent canonical Decimal behavior;
- hash excludes only the fields omitted by accepted §6.4;
- no research artifact consumed;
- no provider call;
- no real dataset;
- A10B1 unchanged.

D137 is implementation submission, NOT acceptance.

============================================================
31. COMMIT / PUSH
============================================================

Suggested commit:

feat: implement A10 historical dataset core

Push to origin/main.

Inspect resulting CI exactly once.

Do not repeatedly poll.

============================================================
32. FINAL REPORT
============================================================

Return:

- starting SHA;
- D137 SHA;
- changed files;
- package/domain additions;
- frozen dataset constants;
- exact provider identity;
- scanner API and bounded-memory explanation;
- gap algorithm including leading/trailing behavior;
- segment model;
- exact canonical timestamp format;
- exact dataset hash byte format;
- incremental hasher behavior;
- manifest invariants;
- focused test counts;
- full engine test result;
- historical guard result;
- proof A10B1 / Phase 7 / research unchanged;
- provider calls = 0;
- confirmation no historical dataset downloaded;
- confirmation no historical performance result generated;
- protected research status;
- resulting CI run/status after one check.

End exactly:

"A10B2A historical dataset core is implemented and submitted for
external review.
A10A and A10B1 remain DONE / ACCEPTED.
A10 remains ACTIVE.
A10B2B has not started.
No historical dataset was downloaded.
No historical performance result was generated.
Phase 7 remains frozen and byte-identical.
Protected research remains untouched."
