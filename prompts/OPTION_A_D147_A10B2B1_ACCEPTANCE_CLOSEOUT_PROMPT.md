# D147 — A10B2B1 Final Acceptance Closeout (verbatim prompt)

Recorded verbatim. Executed on 2026-09-22 against HEAD `36189f5192d1af755dad19173774e71910c9d433`.

```text
VSignal — D147 / A10B2B1 FINAL ACCEPTANCE CLOSEOUT

Use Ponytail throughout.

This is a DOCUMENTATION / STATUS ACCEPTANCE CLOSEOUT ONLY.

Do NOT change runtime.
Do NOT change tests.
Do NOT download historical data.
Do NOT make Binance provider calls.
Do NOT start A10B2B2.
Do NOT run replay or performance evaluation.
Do NOT touch protected research.

============================================================
1. HARD ACCEPTANCE GATE
============================================================

Expected HEAD exactly:

36189f5192d1af755dad19173774e71910c9d433

Expected D146 CI run:

35734836978

Require ALL:

- working tree clean;
- HEAD exactly matches expected SHA;
- CI run belongs to exact expected SHA;
- engine = completed / success;
- web = completed / success;
- overall CI = completed / success.

If ANY condition fails:

STOP.

Do not edit.
Do not commit.
Do not push.

Report only the failed gate.

============================================================
2. ACCEPTANCE BASIS
============================================================

Record the complete A10B2B1 review lineage accurately.

D145 implemented the offline Historical Dataset Acquisition +
Persistence Foundation.

D145 external review found:

P0 = 0
P1 = 2
P2 = 0

P1-1:

A COMPLETE checkpoint was not sufficiently bound to actual end-of-window
traversal and durable persisted-stream metadata.

Because historical gaps are legitimate, a prematurely completed series
could otherwise look like a valid trailing market gap.

P1-2:

Retained provider Candles were parsed and filtered but the accepted
per-Candle market-data validator was not applied before durable page
commit.

D146 closed both findings.

Independent source review of D146 now returns:

P0 = 0
P1 = 0
P2 = 0

============================================================
3. ACCEPTED D146 COMPLETION TRUST BOUNDARY
============================================================

Record as accepted:

A COMPLETE production series requires:

- status == COMPLETE;
- next_request_start_ms exactly equals the relevant window end;
- final candles.ndjson exists;
- candles.ndjson.partial does not exist;
- final file byte size equals committed_byte_offset;
- non-empty checkpoint has canonical last_open_time;
- empty checkpoint has last_open_time == null.

After pass 1:

- scan.summary.candle_count must equal committed_candle_count;
- checkpoint last_open_time must equal the stream-derived last open time.

All 28 production series must satisfy those conditions before pass 2 may
construct the HistoricalDatasetHasher.

This is operational completion evidence.

It does NOT replace A10B2A pass-1/pass-2 dataset validation.

============================================================
4. ACCEPTED CRASH / RESUME RULES
============================================================

Preserve:

- checkpoint never leads durable Candle bytes;
- bytes after committed_byte_offset are an uncommitted crash tail and are
  truncated before resume;
- bytes missing below committed_byte_offset are corruption;
- completed series are reused only after completion-state validation;
- broken COMPLETE series are not silently refetched or repaired;
- narrow completion-crash recovery requires:

  state == IN_PROGRESS
  exact end cursor
  final file exists
  no partial file
  final size == committed_byte_offset

- cursor past the window end is corruption, not normalization.

============================================================
5. ACCEPTED PRE-COMMIT VALIDATION
============================================================

Every retained Candle must pass the accepted unmodified:

app.market_data.validation.validate_candle

before durable append/checkpoint advancement.

Validation failures:

- are not transient provider failures;
- are not retried;
- do not advance committed_byte_offset;
- do not advance committed_candle_count;
- do not advance next_request_start_ms.

Do NOT add validate_sequence to page commit.

Gap and segment semantics remain exclusively owned by the accepted
A10B2A scanner/topology logic.

============================================================
6. ACCEPTED ACQUISITION CONTRACT
============================================================

Freeze A10B2B1 as accepted:

Dataset:

historical-dataset-v0.1

Window:

2022-01-01T00:00:00Z inclusive
2025-01-01T00:00:00Z exclusive

Universe:

BTCUSDT
ETHUSDT
BNBUSDT
SOLUSDT

×

M1
M5
M15
M30
H1
H4
D1

= 28 canonical series.

Provider identity:

BINANCE_SPOT_PUBLIC_KLINES

Candle identity:

provider = BINANCE
market = CRYPTO

Production acquisition:

- canonical series order;
- deterministic bounded half-open requests;
- <= Binance MAX_PAGE_SIZE expected intervals per orchestration range;
- non-empty response advances from last provider open + interval;
- empty response advances to request_end;
- no candle fabrication or gap repair;
- bounded transient retry only;
- sequential acquisition;
- restartable durable page commits;
- bounded memory.

============================================================
7. ACCEPTED PERSISTENCE CONTRACT
============================================================

Freeze:

snapshot.json

series/<symbol>/<timeframe>/
  candles.ndjson.partial
  candles.ndjson
  state.json

manifest.json

NDJSON preserves all Candle fields required for reconstruction.

Persistence bytes are operational storage only.

They are NOT dataset identity.

The authoritative production dataset identity remains the A10B2A
canonical SHA-256 generated only by:

persisted Candle streams
→ pass 1 scan
→ pass 2 sealed HistoricalDatasetHasher
→ finalize()
→ finalize_manifest()

============================================================
8. MANIFEST SIDECAR TRUST RULE
============================================================

manifest.json remains audit/readability metadata only.

It does NOT contain or reconstruct the private pass-two seal.

It can never create trusted HistoricalDatasetManifest evidence.

Future verification must re-read Candle files through pass 1 and pass 2.

An existing sidecar must agree with freshly verified evidence or fail.

============================================================
9. FINAL ACCEPTANCE STATUS
============================================================

Record:

A10B2B1 =
DONE / ACCEPTED

Final external review:

PASS
P0 = 0
P1 = 0
P2 = 0

A10B2B2 =
UNLOCKED / NEXT
NOT STARTED

A10B2B =
ACTIVE / IMPLEMENTATION

A10 =
ACTIVE / NOT COMPLETE

Acceptance of A10B2B1 is acceptance of the acquisition/persistence
infrastructure only.

It is NOT acceptance of a real historical dataset because one does not
exist yet.

============================================================
10. CLAIM BOUNDARIES
============================================================

After D147 it remains TRUE:

- no real production historical dataset has been downloaded;
- no real production dataset hash exists;
- replay has not run;
- historical performance has not been generated;
- no historical win rate exists;
- no Signal Coverage result exists;
- no profitability claim exists;
- no forward-observed evidence exists;
- no global VSignal accuracy number exists.

Temporary synthetic/unit-test hashes are not production evidence.

============================================================
11. PROTECTED RESEARCH
============================================================

Preserve:

R2C = LOCKED / DO NOT RUN

Phase 12B = LOCKED / DO NOT RUN

2025 MODEL PERFORMANCE = UNCONSUMED

2026 EXTERNAL HOLDOUT = UNTOUCHED

A10B2B2 may acquire fresh Binance Spot public history only.

Acceptance does not authorize consuming protected research artifacts.

============================================================
12. REQUIRED DOCUMENTATION UPDATES
============================================================

Update only the minimum relevant status/review surfaces.

At minimum inspect/update as needed:

CURRENT_PHASE.md
README.md
docs/ROADMAP.md
docs/DECISIONS.md
docs/A10B2B1_HISTORICAL_ACQUISITION_PERSISTENCE.md
reviews/OPTION_A_A10B2B1_REVIEW_CHECKLIST.md

Create:

prompts/OPTION_A_D147_A10B2B1_ACCEPTANCE_CLOSEOUT_PROMPT.md

Save THIS prompt verbatim.

Preserve D145 and D146 findings and their closure history.

Do NOT erase the earlier P1 findings.

============================================================
13. REVIEW CHECKLIST CLOSEOUT
============================================================

In:

reviews/OPTION_A_A10B2B1_REVIEW_CHECKLIST.md

record final independent review:

PASS
P0 = 0
P1 = 0
P2 = 0

Close the D146 external-review confirmation items.

Record:

D145 implementation
→ D146 external-review hardening
→ D147 acceptance closeout

Do not claim any live Binance dataset verification occurred.

============================================================
14. ZERO RUNTIME DIFF
============================================================

D147 must be docs/status/review/prompt only.

Prove zero diff introduced by D147 under:

services/engine/app
services/engine/tests
services/engine/research
apps/web

against:

36189f5192d1af755dad19173774e71910c9d433

No runtime/test modification is allowed.

============================================================
15. VALIDATION
============================================================

Run:

git diff --check
git status --short
git diff --name-only

Confirm all changed files are docs/status/review/prompt only.

No provider calls.

No need to rerun the full local test suite because runtime is unchanged
and D146 exact-SHA CI is the acceptance gate.

============================================================
16. COMMIT / PUSH
============================================================

Suggested commit:

docs: accept A10 historical acquisition persistence

Push to origin/main.

Inspect resulting CI exactly once.

Do not repeatedly poll.

============================================================
17. NEXT STEP — DO NOT EXECUTE
============================================================

After D147 acceptance:

A10B2B2 =
UNLOCKED / NEXT

Its purpose is controlled REAL DATASET MATERIALIZATION using the accepted
A10B2B1 infrastructure.

Do NOT implement or run A10B2B2 inside D147.

In particular:

do not download Binance history;
do not create the real dataset directory;
do not calculate the production dataset hash.

Those belong to the next separately reviewed task.

============================================================
18. FINAL REPORT
============================================================

Return:

- starting SHA;
- D146 CI gate;
- D147 acceptance SHA;
- Ponytail usage;
- changed files;
- confirmation docs/status-only;
- D145 findings retained;
- D146 closures recorded;
- final P0/P1/P2;
- A10B2B1 final status;
- A10B2B2 status;
- confirmation zero runtime/test diff;
- provider calls;
- protected-research state;
- confirmation no real dataset/hash/performance exists;
- CI after one check.

End exactly:

"A10B2B1 historical acquisition and persistence foundation is DONE /
ACCEPTED.
The D145 implementation and D146 external-review hardening are accepted as
one reviewed lineage.
Final external review: PASS — P0 = 0, P1 = 0, P2 = 0.
Production acquisition is bounded, deterministic, restartable and
streaming, and COMPLETE series are bound to exact end-of-window traversal
and their durable persisted streams.
Every retained Candle passes the accepted market-data validator before a
durable checkpoint can advance.
Persisted data still becomes trusted historical-dataset-v0.1 evidence
only through the accepted A10B2A pass-1 scanner and sealed pass-2 hasher.
No real historical dataset has been downloaded, no real production
dataset hash exists, and no historical performance result has been
generated.
No accepted dataset-core, historical-outcome, market-data, trading-mode,
Phase 7, research, web, strategy, risk, NEWS, API or BFF semantics were
changed by this acceptance closeout.
A10B2B1 is DONE / ACCEPTED.
A10B2B2 is UNLOCKED / NEXT and has not started.
A10 remains ACTIVE / NOT COMPLETE."```
