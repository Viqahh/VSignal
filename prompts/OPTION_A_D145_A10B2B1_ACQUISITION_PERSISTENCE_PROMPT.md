# D145 — A10B2B1 Historical Dataset Acquisition + Persistence Foundation (verbatim prompt)

Recorded verbatim. Executed on 2026-09-22 against HEAD `d3b25ef3c444b20de76b6e4eedebc24d75a989be`.

```text
VSignal — D145 / A10B2B1 HISTORICAL DATASET ACQUISITION +
PERSISTENCE FOUNDATION

Use Ponytail throughout this task.

This is the first implementation slice of:

A10B2B — Historical Dataset Acquisition + Persistence.

This slice builds and tests the production acquisition/persistence
infrastructure OFFLINE.

DO NOT download the real 2022–2024 dataset in D145.
DO NOT run historical replay.
DO NOT calculate performance.
DO NOT access protected research.

The real production dataset materialization will be a later controlled
A10B2B2 step after this infrastructure has passed external review.

============================================================
1. HARD START GATE
============================================================

Expected HEAD exactly:

d3b25ef3c444b20de76b6e4eedebc24d75a989be

Expected D144 CI:

35728812575

Require ALL:

- clean working tree;
- HEAD exactly matches expected SHA;
- CI belongs to exact expected SHA;
- engine = completed / success;
- web = completed / success;
- overall CI = completed / success.

If ANY condition fails:

STOP.

Do not edit.
Do not commit.
Do not start A10B2B1.

============================================================
2. PONYTAIL DISCIPLINE
============================================================

Use Ponytail to keep this implementation focused.

Before reading a file, ask whether it is actually needed.

Do NOT recursively re-read unrelated VSignal history.

Relevant accepted surfaces are primarily:

docs/A10_HISTORICAL_SIGNAL_EVALUATION_V2_DESIGN.md
docs/A10B2A_HISTORICAL_DATASET_CORE.md

services/engine/app/historical_evaluation/dataset.py

services/engine/app/market_data/binance.py
services/engine/app/market_data/parsing.py
services/engine/app/market_data/models.py
services/engine/app/market_data/validation.py

services/engine/app/trading_modes/domain.py

Relevant tests under:

services/engine/tests/historical_evaluation/

Do not inspect research artifacts.

Do not create abstractions unless the acquisition/persistence contract
actually requires them.

============================================================
3. MILESTONE SPLIT
============================================================

Record:

A10B2B =
ACTIVE / IMPLEMENTATION

A10B2B1 =
Historical Acquisition + Persistence Foundation
IMPLEMENTATION / REVIEW_PENDING after this task

A10B2B2 =
Real Dataset Materialization
LOCKED pending A10B2B1 external acceptance

This split is deliberate.

D145 MUST NOT:

- download millions of Binance candles;
- produce the real production dataset;
- produce a real production dataset hash;
- run replay;
- run metrics;
- produce win rate;
- produce Signal Coverage.

============================================================
4. FROZEN DATASET CONTRACT — DO NOT CHANGE
============================================================

Dataset version:

historical-dataset-v0.1

Frozen window:

2022-01-01T00:00:00Z inclusive
2025-01-01T00:00:00Z exclusive

Symbols exactly:

BTCUSDT
ETHUSDT
BNBUSDT
SOLUSDT

Timeframes exactly:

M1
M5
M15
M30
H1
H4
D1

Provider identity exactly:

BINANCE_SPOT_PUBLIC_KLINES

Individual Candle identity remains:

provider = BINANCE
market = CRYPTO

Use the accepted seven-timeframe mapping from:

app.trading_modes.domain

including:

TIMEFRAME_SECONDS_V2
binance_interval_v2()
interval_ms_v2()

Do NOT modify the frozen v1 timeframe map.

============================================================
5. REUSE ACCEPTED CODE — DO NOT FORK SEMANTICS
============================================================

Reuse unchanged:

app.market_data.binance.BinanceSpotProvider

app.market_data.parsing.parse_kline_row

app.market_data.models.Candle

app.market_data.validation.validate_candle

app.trading_modes.domain.binance_interval_v2

app.trading_modes.domain.interval_ms_v2

A10B2A:

scan_series
HistoricalDatasetHasher
finalize_manifest
HistoricalDatasetManifest
CANONICAL_SERIES_KEYS
FROZEN_WINDOW_START
FROZEN_WINDOW_END
DATASET_PROVIDER_IDENTITY

Do NOT modify the accepted parsing rules.

Do NOT modify BinanceSpotProvider semantics.

Do NOT modify the A10B2A hash byte contract.

Do NOT modify dataset.py unless an actual correctness blocker is proven.

Expected:

dataset.py remains byte-identical.

============================================================
6. NEW A10B2B1 MODULES
============================================================

Prefer two focused sibling modules:

services/engine/app/historical_evaluation/acquisition.py

services/engine/app/historical_evaluation/persistence.py

Responsibilities:

acquisition.py
- deterministic Binance page orchestration;
- retry handling;
- frozen production universe traversal;
- resume coordination.

persistence.py
- snapshot metadata;
- Candle NDJSON encoding/decoding;
- checkpoint state;
- crash-safe writes;
- streaming re-read;
- pass-1/pass-2 persisted dataset verification;
- audit manifest sidecar.

Do not create replay.py, opportunities.py, aggregation.py or report.py.

Those are later A10 slices.

============================================================
7. PRODUCTION API
============================================================

Keep the public production surface small.

Conceptually provide equivalents of:

acquire_production_dataset(
    provider,
    root,
    *,
    clock=...,
    sleeper=...,
) -> None

verify_persisted_dataset(
    root,
) -> HistoricalDatasetManifest

iter_persisted_series(
    root,
    key,
) -> Iterator[Candle]

Exact names may follow existing repository style.

Critical:

The PUBLIC production acquisition function always owns the frozen:

- 28-series universe;
- 2022–2024 window;
- Binance provider identity.

Do NOT expose production parameters that silently permit:

- another provider;
- another production window;
- another production symbol universe;
- another production timeframe universe.

Private/internal helpers may accept injected short ranges for focused
offline testing.

============================================================
8. ACQUISITION PAGINATION
============================================================

The accepted protocol requires:

- ascending open-time acquisition;
- deterministic page size;
- half-open [start, end) request windows;
- next cursor derived from the last provider candle;
- re-requesting must not duplicate candles.

Use:

PAGE_CANDLES = BinanceSpotProvider.MAX_PAGE_SIZE

currently 1000.

For each request:

interval_ms = interval_ms_v2(timeframe)

request_start = cursor

request_end = min(
    request_start + PAGE_CANDLES * interval_ms,
    frozen_window_end
)

Call the accepted:

provider.fetch_klines(...)

with that bounded request range.

This deliberately means each A10 orchestration call spans no more than
one Binance page worth of expected intervals.

Do NOT call Binance once for an entire three-year M1 series.

============================================================
9. CURSOR RULE
============================================================

For a non-empty successful provider response:

next_cursor =
last provider open_time + interval_ms

For an empty response:

next_cursor =
request_end

The empty-page rule is required so a long historical exchange gap cannot
cause acquisition to stop permanently before later candles.

Require:

next_cursor > current_cursor

or fail loudly.

Never loop forever.

Never silently bridge a duplicate/backward cursor.

============================================================
10. RESPONSE ORDERING
============================================================

Provider response order is not dataset authority.

For each bounded page:

- parse through the accepted parser;
- establish canonical open-time order inside that bounded page;
- reject duplicate open times that survive the accepted provider layer;
- reject backwards/non-monotonic cross-page output;
- never hold more than one bounded provider page in memory.

A bounded sort of <= 1000 page records is acceptable.

Do NOT sort or materialize an entire series.

============================================================
11. CLOSED / WINDOW FILTER
============================================================

Before persistence retain only candles satisfying the accepted dataset
window/closed rules.

Required:

FROZEN_WINDOW_START <= candle.open_time < FROZEN_WINDOW_END

candle.close_time < FROZEN_WINDOW_END

candle.is_closed is True

A provider boundary row outside the production dataset must never leak
into persistence.

Do NOT invent candles for missing intervals.

Gaps remain gaps.

============================================================
12. FETCHED_AT
============================================================

Do not put wall-clock provenance into dataset identity.

For each successful provider page:

capture one UTC fetched_at value through an injected clock.

Use that value when parsing the page.

All candles from that page may share that fetched_at.

Requirements:

- timezone aware;
- UTC offset exactly zero;
- persisted faithfully;
- excluded from A10B2A dataset hashing exactly as already accepted.

Tests use an injected deterministic clock.

Production may use the real UTC clock later.

============================================================
13. RETRY POLICY
============================================================

Retry only transient accepted provider failures:

ProviderRateLimited
MarketDataUnavailable

Do NOT retry:

MarketDataInvalid
dataset validation failures
persistence corruption
programming errors

Use a small frozen bounded retry policy.

Recommended:

MAX_ATTEMPTS = 4

retry delays before attempts 2–4:

1s
2s
4s

Inject sleeper for tests.

Never retry forever.

After final transient failure:

raise an A10 acquisition error preserving the original cause.

No network retry should duplicate already committed candles.

============================================================
14. PERSISTENCE LAYOUT
============================================================

Use one streaming Candle file per canonical series.

Conceptual layout:

<root>/
  snapshot.json

  series/
    BTCUSDT/
      M1/
        candles.ndjson.partial
        candles.ndjson
        state.json
      M5/
        ...
    ETHUSDT/
      ...
    ...

  manifest.json

`manifest.json` exists only after a successful persisted-dataset
verification.

Do not place real dataset files in git.

D145 tests must use temporary directories.

============================================================
15. SNAPSHOT METADATA
============================================================

snapshot.json is operational persistence metadata.

It is NOT the HistoricalDatasetManifest.

It must record enough information to reject resuming an incompatible
snapshot:

storage_format_version = 1

dataset_version = historical-dataset-v0.1

provider_identity = BINANCE_SPOT_PUBLIC_KLINES

window_start

window_end

the exact 28 canonical series keys

Use deterministic explicit serialization.

On resume:

all frozen fields must match exactly.

A mismatch is corruption/incompatible snapshot.

Do not silently migrate or reinterpret it.

============================================================
16. NDJSON CANDLE RECORD
============================================================

Persist all fields needed to reconstruct the accepted Candle and allow
pass-2 full validation.

Each line must explicitly preserve:

provider
market
symbol
timeframe
open_time
close_time
open
high
low
close
volume
quote_volume
trade_count
is_closed
fetched_at

Rules:

- timestamps use the accepted A10 canonical UTC timestamp representation;
- all Decimal fields are strings using canonical Decimal formatting;
- trade_count remains integer;
- is_closed remains boolean;
- provider/market are explicit;
- fixed field naming;
- one Candle per LF-terminated JSON line;
- no pickle;
- no float conversion;
- no lossy numeric JSON.

Persistence bytes are an operational storage format.

They are NOT dataset identity.

The authoritative dataset hash remains exactly the existing A10B2A
canonical hash.

============================================================
17. STRICT ROUND-TRIP
============================================================

The persisted reader must reconstruct the exact Candle semantics.

Reject:

- invalid JSON;
- missing fields;
- extra/incompatible record shape when unsafe;
- malformed canonical timestamps;
- non-canonical/invalid Decimal strings;
- bool-as-int trade count;
- non-UTC timestamps;
- wrong provider;
- wrong market;
- symbol/timeframe mismatch.

Then let the accepted A10B2A scanner/hasher re-validate the Candle again.

Persistence decoding is not a substitute for dataset validation.

============================================================
18. CHECKPOINT STATE
============================================================

Each series state.json must minimally track:

storage_format_version
symbol
timeframe
status

where status is:

IN_PROGRESS
or
COMPLETE

Also record:

next_request_start_ms
committed_byte_offset
committed_candle_count
last_open_time or null

Do NOT put a trusted dataset hash in checkpoint state.

The checkpoint is operational recovery state only.

============================================================
19. CRASH-SAFE PAGE COMMIT
============================================================

For every successfully parsed page:

1. append only the new canonical Candle lines to
   candles.ndjson.partial;
2. flush;
3. fsync the Candle file;
4. determine the new committed byte offset;
5. write the new state.json to a temporary sibling file;
6. flush/fsync the state file;
7. atomically replace state.json.

The checkpoint must NEVER move ahead of durable Candle bytes.

A crash before checkpoint replacement must cause the page to be safely
replayed, not counted twice.

============================================================
20. RESUME / UNCOMMITTED TAIL
============================================================

On resume with status IN_PROGRESS:

If:

partial_file_size < committed_byte_offset

=> corruption: FAIL.

If:

partial_file_size > committed_byte_offset

=> bytes after committed_byte_offset are an uncommitted crash tail.

Truncate exactly to committed_byte_offset before resuming.

Then continue from:

next_request_start_ms.

Do not append after an unvalidated arbitrary tail.

This makes re-running acquisition idempotent at the page-commit boundary.

============================================================
21. SERIES COMPLETION
============================================================

When next_request_start reaches the frozen series end:

- Candle file must already be flushed/fsynced;
- atomically rename:
  candles.ndjson.partial
  ->
  candles.ndjson

- atomically update state to:
  COMPLETE

A recoverable crash may occur between rename and COMPLETE-state update.

Support exactly this recovery case:

If:

state == IN_PROGRESS
next_request_start_ms >= frozen end
final candles.ndjson exists
partial file does not exist
final size == committed_byte_offset

then finish the COMPLETE transition without re-fetching.

Do not invent broader ambiguous recovery rules.

============================================================
22. COMPLETE SERIES REUSE
============================================================

If state is COMPLETE:

- final candles.ndjson must exist;
- partial file must not contain uncommitted production data;
- state metadata must match symbol/timeframe;
- acquisition must not fetch that series again.

This is required for resumability across the 28-series run.

============================================================
23. CANONICAL SERIES ORDER
============================================================

Production acquisition traverses:

CANONICAL_SERIES_KEYS

in its existing accepted canonical order.

Do not create a second ordering policy.

Persisted verification also uses the same exact order.

============================================================
24. GAP SEMANTICS
============================================================

Persistence must preserve observed candles only.

Never:

- fill a missing candle;
- forward-fill;
- interpolate;
- synthesize OHLCV;
- replace Binance with another provider;
- join across a gap;
- treat an empty provider interval as “no evidence” while manufacturing
  continuity.

The accepted A10B2A scanner owns:

leading gaps
interior gaps
trailing gaps
contiguous segment metadata

Do not reimplement gap semantics differently in acquisition.

============================================================
25. TWO-PASS PERSISTED VERIFICATION
============================================================

Implement:

verify_persisted_dataset(root)

using the accepted A10B2A core.

PASS 1:

For each of the 28 canonical series:

iter_persisted_series(...)
    ->
scan_series(...)

Retain ONLY:

DatasetSeriesScan metadata

not Candle collections.

PASS 2:

Construct:

HistoricalDatasetHasher(
    provider_identity=DATASET_PROVIDER_IDENTITY,
    window_start=FROZEN_WINDOW_START,
    window_end=FROZEN_WINDOW_END,
    series_scans=all_pass1_scans,
)

Then canonical series order:

hasher.begin_series(scan)

stream the persisted series again:

hasher.add_candle(candle)

hasher.end_series()

Finally:

hasher.finalize()

then:

finalize_manifest(hasher)

The only trusted result is the resulting in-memory:

HistoricalDatasetManifest.

============================================================
26. MANIFEST SIDECAR IS NOT THE TRUST BOUNDARY
============================================================

After successful verification, write:

manifest.json

as an audit/readability sidecar.

It may contain:

dataset_version
provider_identity
window
dataset_hash
series summaries
gaps
segments

But:

DO NOT serialize the private pass-two seal.

DO NOT add an API that reconstructs a trusted
HistoricalDatasetManifest directly from manifest.json.

On any future load:

the persisted Candle files must be re-verified through pass 1 + pass 2.

If manifest.json already exists:

after re-verification compare its recorded:

dataset_hash
universe
window
summaries
gaps
segments

against the newly verified manifest.

Mismatch => FAIL.

The sidecar can report evidence.

It cannot create evidence.

============================================================
27. BOUNDED MEMORY
============================================================

This is load-bearing.

M1 is approximately 1.6 million candles per symbol.

At no point may production code:

list(all_series_candles)

tuple(all_series_candles)

sorted(all_series_candles)

or otherwise materialize a full series.

Allowed bounded materialization:

one Binance page
<= 1000 rows

Allowed metadata materialization:

the small gap/segment/scan metadata collections.

Pass 1 and pass 2 must both stream from disk.

============================================================
28. NO CONCURRENCY YET
============================================================

D145 uses sequential deterministic acquisition.

Do NOT add:

thread pools
async fan-out
multiprocessing
parallel symbol downloads

The later real run can be optimized only if operational evidence proves
it is necessary.

Correctness and restartability come first.

============================================================
29. NO CLI REQUIRED YET
============================================================

Do not add an acquisition CLI just to trigger the full download.

D145's production library path must be callable and testable.

The controlled A10B2B2 real materialization step may add the minimal
operator entrypoint after this layer is externally accepted.

Avoid a placeholder CLI.

============================================================
30. NO REAL PROVIDER CALLS IN D145
============================================================

All tests are OFFLINE.

Use deterministic fake providers.

Required counts for D145:

Binance = 0
Alpha Vantage = 0
Gemini = 0
Vercel = 0

Do not perform a “small smoke” in this task.

Live verification belongs after external review.

============================================================
31. REQUIRED TESTS — ACQUISITION
============================================================

Add focused tests proving at minimum:

1. production universe is exactly the frozen 28-series universe;

2. all seven timeframes use the accepted v2 Binance interval mapping;

3. request windows are half-open and bounded to <= 1000 expected bars;

4. a non-empty page advances from:
   last_open_time + interval;

5. an empty request window advances to request_end and does not end the
   whole series prematurely;

6. duplicate/backward cross-page data is rejected;

7. out-of-window/unclosed candles are not persisted;

8. one successful page writes one durable committed prefix;

9. transient rate limit is retried;

10. transient provider unavailable is retried;

11. MarketDataInvalid is not retried;

12. retry exhaustion fails without moving the checkpoint;

13. repeating after a committed page creates no duplicate Candle;

14. completed series is not fetched again.

============================================================
32. REQUIRED TESTS — PERSISTENCE / RESUME
============================================================

Prove:

15. every Candle field survives NDJSON round-trip exactly;

16. Decimal precision survives exactly;

17. canonical UTC timestamps survive exactly;

18. malformed/truncated JSON is rejected;

19. partial file smaller than committed offset is rejected;

20. uncommitted tail larger than committed offset is truncated;

21. resume continues exactly from checkpoint cursor;

22. a crash after final-file rename but before COMPLETE-state update is
    recovered without provider refetch;

23. incompatible snapshot metadata is rejected;

24. wrong symbol/timeframe in persisted record is rejected.

============================================================
33. REQUIRED TESTS — TWO-PASS INTEGRATION
============================================================

Using temporary files and synthetic/offline Candle fixtures:

25. write a tiny but structurally valid non-empty persisted series for
    each of the 28 canonical keys;

26. pass 1 streams them and produces all 28 scans;

27. pass 2 reopens every stream and produces a genuine
    HistoricalDatasetManifest through the accepted sealed finalization
    path;

28. repeated verification produces the same dataset hash;

29. persistence encoding differences that do not change Candle semantics
    cannot change the accepted dataset hash;

30. tampering with persisted Candle content between pass 1 and pass 2 is
    rejected;

31. tampering manifest.json after verification is detected on the next
    verification;

32. no Candle collections remain retained after a series stream is
    consumed.

The tiny test dataset may contain large recorded gaps.

Do NOT weaken production manifest invariants merely to make tests easy.

============================================================
34. TESTS MUST BITE
============================================================

For the highest-risk guarantees, demonstrate that the tests would fail for
at least:

- checkpoint-before-fsync ordering or equivalent unsafe commit simulation;
- resume without truncating an uncommitted tail;
- Entry of duplicate persisted Candle after retry;
- verifier that trusts manifest.json instead of re-reading Candle files.

Temporary deliberate breakage must be restored before commit.

Report which tests bit.

============================================================
35. ACCEPTED CORE MUST STAY FROZEN
============================================================

Prove zero intentional diff against D144 under:

services/engine/app/historical_evaluation/dataset.py
services/engine/app/historical_evaluation/domain.py
services/engine/app/historical_evaluation/outcomes.py

Also preserve unchanged:

services/engine/app/market_data/
services/engine/app/trading_modes/
services/engine/app/backtest/
services/engine/tests/backtest/
services/engine/research/
apps/web/

A10B2B1 is a sibling I/O layer.

Do not reopen accepted runtime semantics.

============================================================
36. PHASE 7 / RESEARCH GUARDS
============================================================

Protected state remains:

R2C = LOCKED / DO NOT RUN

Phase 12B = LOCKED / DO NOT RUN

2025 MODEL PERFORMANCE = UNCONSUMED

2026 EXTERNAL HOLDOUT = UNTOUCHED

Do not read or import protected research datasets/results.

No research path becomes an acquisition source.

A10 acquires fresh Binance Spot public history only.

============================================================
37. DOCUMENTATION
============================================================

Create:

docs/A10B2B1_HISTORICAL_ACQUISITION_PERSISTENCE.md

Document concisely:

- why A10B2B is split;
- frozen acquisition contract;
- page orchestration;
- persistence layout;
- checkpoint/crash recovery;
- two-pass persisted verification;
- manifest sidecar trust boundary;
- bounded-memory guarantees;
- explicit statement that no real dataset was downloaded.

Create:

reviews/OPTION_A_A10B2B1_REVIEW_CHECKLIST.md

Leave final external acceptance unchecked.

Create:

prompts/OPTION_A_D145_A10B2B1_ACQUISITION_PERSISTENCE_PROMPT.md

Save THIS prompt verbatim.

Update minimally:

CURRENT_PHASE.md
README.md
docs/ROADMAP.md
docs/DECISIONS.md

Status after D145:

A10A = DONE / ACCEPTED

A10B1 = DONE / ACCEPTED

A10B2A = DONE / ACCEPTED

A10B2B = ACTIVE / IMPLEMENTATION

A10B2B1 =
IMPLEMENTED / EXTERNAL_REVIEW_PENDING

A10B2B2 =
LOCKED / PENDING A10B2B1 ACCEPTANCE

A10 =
ACTIVE / NOT COMPLETE

============================================================
38. CLAIM BOUNDARIES
============================================================

After D145 it remains TRUE that:

- no real historical dataset has been downloaded;
- no real production dataset hash exists;
- historical replay has not run;
- no historical win rate exists;
- no Signal Coverage result exists;
- no profitability evidence exists;
- no forward-observed evidence exists;
- no global VSignal accuracy exists.

Do not write documentation implying otherwise.

Temporary unit-test hashes are test artifacts only.

============================================================
39. VALIDATION
============================================================

From:

services/engine

run:

ruff check .

pytest -q tests/historical_evaluation

pytest -q tests/test_historical_guard_scope.py

pytest -q

Then repo root:

git diff --check
git status --short
git diff --name-only

Prove frozen-scope diff is empty against:

d3b25ef3c444b20de76b6e4eedebc24d75a989be

for:

services/engine/app/market_data
services/engine/app/trading_modes
services/engine/app/backtest
services/engine/tests/backtest
services/engine/research
apps/web

Also prove the accepted A10B2A core files listed in §35 are unchanged.

============================================================
40. COMMIT / PUSH
============================================================

Suggested commit:

feat: add A10 historical acquisition persistence foundation

Push to origin/main.

Inspect resulting CI exactly once.

Do not repeatedly poll.

============================================================
41. REVIEW STATUS
============================================================

This is an implementation submission.

Do NOT self-accept A10B2B1.

Expected:

A10B2B1 =
IMPLEMENTED / EXTERNAL_REVIEW_PENDING

Do NOT start A10B2B2.

Do NOT run a live Binance smoke.

Do NOT download the real dataset.

============================================================
42. FINAL REPORT
============================================================

Return:

- starting SHA;
- D144 CI gate result;
- D145 implementation SHA;
- confirmation Ponytail used;
- changed files;
- production acquisition API;
- exact page-window algorithm;
- empty-page behavior;
- retry policy;
- persistence directory structure;
- NDJSON Candle schema;
- checkpoint schema;
- fsync/atomic-replace ordering;
- crash-tail recovery;
- completion recovery;
- bounded-memory proof;
- pass-1 persistence path;
- pass-2 persistence path;
- manifest-sidecar trust semantics;
- tests added;
- tests that were deliberately proven to bite;
- focused test result;
- full engine result;
- ruff result;
- git diff --check;
- frozen A10B2A-core diff proof;
- Phase 7/research/web diff proof;
- provider calls;
- confirmation no real dataset exists;
- confirmation no real production hash exists;
- A10 status;
- confirmation A10B2B2 not started;
- CI state after one check.

End exactly:

"A10B2B1 historical acquisition and persistence foundation is implemented
and submitted for external review.
Acquisition uses the accepted Binance Spot provider in bounded,
deterministic half-open page windows and persists only observed closed
candles.
Persistence is restartable at a durable page-commit boundary and streams
the canonical series without whole-series materialization.
Persisted data is verified through the accepted A10B2A pass-1 scanner and
pass-2 sealed hasher before a HistoricalDatasetManifest can exist.
The persisted manifest sidecar is audit metadata only and is never a
substitute for pass-2 verification.
No real historical dataset was downloaded and no real production dataset
hash or historical performance result exists.
No accepted market-data, trading-mode, Phase 7, research, web, strategy,
risk, NEWS, API, or historical-outcome semantics were changed.
A10B2A remains DONE / ACCEPTED.
A10B2B is ACTIVE / IMPLEMENTATION.
A10B2B1 is IMPLEMENTED / EXTERNAL_REVIEW_PENDING.
A10B2B2 remains LOCKED and has not started."```
