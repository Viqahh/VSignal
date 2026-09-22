# D140 — A10B2A Final Acceptance Closeout (verbatim prompt)

Recorded verbatim. Executed on 2026-09-22 against HEAD `8d3eaf940818e9a0c4eaa25b9a253b8c837a1b50`.

```text
VSignal — D140 / A10B2A FINAL ACCEPTANCE CLOSEOUT
Historical Dataset Core

This task is ACCEPTANCE CLOSEOUT ONLY.

Do NOT change runtime.
Do NOT start A10B2B.
Do NOT download historical data.
Do NOT call providers.
Do NOT run historical evaluation.
Do NOT modify Phase 7 or protected research.

============================================================
1. HARD START GATE
============================================================

Expected HEAD exactly:

8d3eaf940818e9a0c4eaa25b9a253b8c837a1b50

Expected D139 CI:

35715529229

Require ALL:

- clean working tree;
- exact HEAD;
- CI belongs to exact HEAD;
- engine = completed / success;
- web = completed / success;
- overall CI = success.

If any condition fails:

STOP.

Do not create an acceptance commit.

============================================================
2. EXTERNAL REVIEW VERDICT
============================================================

Independent external review of D137 + D138 + D139 is complete.

Final verdict:

P0 = 0
P1 = 0
P2 = 0

A10B2A runtime semantics and dataset-core trust boundaries are ACCEPTED.

No further runtime hardening is required.

============================================================
3. ACCEPTED IMPLEMENTATION LINEAGE
============================================================

Preserve the implementation history:

D137
Historical Dataset Core implementation

→

D138
Pass-2 stream validation + manifest relational integrity hardening

→

D139
Production manifest trust boundary + exact topology hardening

→

D140
Final acceptance closeout

Do not rewrite or erase prior findings.

============================================================
4. FINAL ACCEPTED A10B2A CONTRACT
============================================================

Accept:

historical-dataset-v0.1

Frozen production window:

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

Dataset provider identity:

BINANCE_SPOT_PUBLIC_KLINES

Candle provider / market:

BINANCE
CRYPTO

Production universe:

exactly 28 series.

============================================================
5. ACCEPTED DATASET SCANNER
============================================================

Accept the bounded-memory scanner.

Properties:

- one-pass Iterable[Candle>;
- no full series materialization;
- verifies chronological order;
- accepted market-data validators reused;
- UTC enforced;
- provider/market enforced;
- closed candles only;
- frozen-window enforcement;
- no gap repair;
- leading/internal/trailing gaps exposed;
- maximal contiguous segment metadata;
- seven-timeframe TIMEFRAME_SECONDS_V2 semantics.

============================================================
6. ACCEPTED TWO-PASS HASHING
============================================================

Accept:

Pass 1:
validation + summary + gap/segment metadata.

Pass 2:
re-read persisted ordered candles
+ full re-validation
+ exact topology match
+ incremental SHA-256.

Both passes use the shared topology algorithm.

No candle-stream buffering.

Accepted hash byte contract remains unchanged.

Hashed candle fields exactly:

open_time
open
high
low
close
volume

Validated but excluded from hash:

close_time
quote_volume
trade_count
fetched_at
is_closed

Decimal serialization:

accepted canonical_decimal

Timestamp serialization:

canonical A10 UTC representation.

============================================================
7. ACCEPTED PRODUCTION MANIFEST TRUST BOUNDARY
============================================================

HistoricalDatasetManifest is accepted as the production-final dataset
type.

It requires:

- historical-dataset-v0.1;
- BINANCE_SPOT_PUBLIC_KLINES;
- exact frozen production window;
- exact 28 canonical series;
- canonical ordering;
- every production series non-empty;
- exact relational metadata;
- exact window topology;
- valid dataset hash;
- metadata equal to the scans verified by the successful pass-2 hasher.

The supported/public production path is:

HistoricalDatasetHasher
→ successful pass 2
→ finalize()
→ finalize_manifest()

There is no supported production API that accepts an arbitrary raw digest
as evidence.

SyntheticDatasetManifest remains a distinct non-production type and does
not claim historical-dataset-v0.1 evidence.

============================================================
8. ACCEPTED EXACT TOPOLOGY
============================================================

Freeze the D139 invariants.

Segment:

candle_count
=
((last_open_time - first_open_time) / interval) + 1

with grid-valid boundaries.

Interior gap:

expected_open_time
=
previous_segment.last_open_time + interval

missing_bar_count
=
(
  current_segment.first_open_time
  - previous_segment.last_open_time
) / interval
- 1

Leading/trailing gaps are derived exactly from the dataset window.

Aggregate:

observed candles + missing candles == expected window bars

remains a final cross-check only.

============================================================
9. FINAL REVIEW CHECKLIST
============================================================

Update:

reviews/OPTION_A_A10B2A_REVIEW_CHECKLIST.md

Complete the genuine external-review items.

Record final:

External review = PASS

P0 = 0
P1 = 0
P2 = 0

Mark the final acceptance gate complete.

Explicitly record external confirmation of:

- frozen universe/window/provider;
- bounded-memory scanner;
- accepted market-data validation reuse;
- UTC/Decimal semantics;
- gap detection;
- segment correctness;
- no gap repair;
- deterministic canonical hash;
- pass-2 stream integrity;
- two-pass architecture;
- production manifest trust boundary;
- SyntheticDatasetManifest separation;
- exact segment/gap topology;
- A10B1 unchanged;
- Phase 7 unchanged;
- protected research untouched;
- provider calls = 0.

============================================================
10. STATUS
============================================================

After D140:

A10A =
DONE / ACCEPTED

A10B1 =
DONE / ACCEPTED

A10B2A =
DONE / ACCEPTED

A10B2B =
UNLOCKED / NEXT
NOT STARTED

A10B =
ACTIVE / IMPLEMENTATION

A10 =
ACTIVE / NOT COMPLETE

A11-A14 =
LOCKED / FUTURE

Do NOT mark A10 or A10B complete.

============================================================
11. IMPORTANT CLAIM BOUNDARIES
============================================================

Acceptance of A10B2A means only:

the pure historical dataset protocol/core is accepted.

It does NOT mean:

- the real historical dataset has been downloaded;
- a real dataset hash exists;
- historical replay has run;
- a win rate exists;
- profitability is demonstrated;
- forward-observed evidence exists;
- research is unlocked.

State explicitly:

No historical dataset has been downloaded.
No historical performance result has been generated.
No global VSignal accuracy number exists.

============================================================
12. PROTECTED RESEARCH
============================================================

Preserve:

R2C = LOCKED / DO NOT RUN
Phase 12B = LOCKED / DO NOT RUN
2025 MODEL PERFORMANCE = UNCONSUMED
2026 EXTERNAL HOLDOUT = UNTOUCHED

Do not inspect protected artifacts.

============================================================
13. DOCUMENTATION
============================================================

Update:

reviews/OPTION_A_A10B2A_REVIEW_CHECKLIST.md
docs/A10B2A_HISTORICAL_DATASET_CORE.md
docs/DECISIONS.md
CURRENT_PHASE.md
README.md
docs/ROADMAP.md

Create:

prompts/OPTION_A_A10B2A_ACCEPTANCE_CLOSEOUT_PROMPT.md

Save this prompt verbatim.

Do not alter accepted technical semantics.

============================================================
14. ZERO RUNTIME CHANGE
============================================================

D140 must be docs/status/review/prompt only.

ZERO changes under:

services/engine/app/
services/engine/tests/
services/engine/alembic/
services/engine/research/
apps/web/
tests/

Especially no change to:

app/historical_evaluation/
app/backtest/

============================================================
15. NETWORK
============================================================

Binance = 0
Alpha Vantage = 0
Gemini = 0
Vercel = 0

No deployment.

No historical acquisition.

============================================================
16. VALIDATION
============================================================

Run:

git diff --check
git status --short
git diff --name-only

Prove against D139:

git diff 8d3eaf940818e9a0c4eaa25b9a253b8c837a1b50 -- \
  services/engine/app \
  services/engine/tests \
  services/engine/alembic \
  services/engine/research \
  apps/web \
  tests

Expected:

empty.

============================================================
17. COMMIT / PUSH
============================================================

Suggested commit:

docs: accept A10B2A historical dataset core

Push to origin/main.

Inspect resulting CI once.

Do not repeatedly poll.

============================================================
18. FINAL REPORT
============================================================

Return:

- D139 starting SHA;
- D139 CI run and exact green engine/web result;
- D140 acceptance SHA;
- changed files;
- confirmation docs/status/review/prompt only;
- final external review P0/P1/P2;
- accepted scanner contract;
- accepted hash contract;
- accepted production-manifest contract;
- accepted topology contract;
- final A10B2A status;
- final A10B2B status;
- proof runtime unchanged;
- Phase 7 status;
- provider calls = 0;
- no dataset downloaded;
- no historical performance result generated;
- protected research status;
- D140 CI state after one check.

End exactly:

"A10B2A Historical Dataset Core is DONE / ACCEPTED.
A10A and A10B1 remain DONE / ACCEPTED.
A10 remains ACTIVE.
A10B2B is UNLOCKED / NEXT and has not started.
No historical dataset was downloaded.
No historical performance result was generated.
HISTORICAL_SIMULATED remains separate from FORWARD_OBSERVED.
Phase 7 remains frozen and byte-identical.
Protected research remains untouched."```
