# D146 — A10B2B1 External-Review Hardening: Completion Trust Boundary + Pre-Commit Candle Validation (verbatim prompt)

Recorded verbatim. Executed on 2026-09-22 against HEAD `729e14ac4a1a33038805f80f44f411f7185916bf`.

```text
VSignal — D146 / A10B2B1 EXTERNAL-REVIEW HARDENING
Completion Trust Boundary + Pre-Commit Candle Validation

Use Ponytail throughout this task.

This is a NARROW hardening of D145.

Do NOT redesign A10B2B1.
Do NOT download the real historical dataset.
Do NOT start A10B2B2.
Do NOT run historical replay or performance.
Do NOT touch protected research.

============================================================
1. HARD START GATE
============================================================

Expected HEAD exactly:

729e14ac4a1a33038805f80f44f411f7185916bf

Expected D145 CI run:

35732302597

Require ALL:

- clean working tree;
- exact expected HEAD;
- CI belongs to exact HEAD;
- engine = completed / success;
- web = completed / success;
- overall CI = completed / success.

If ANY condition fails:

STOP.

Do not edit.

============================================================
2. EXTERNAL REVIEW VERDICT
============================================================

D145 source review:

P0 = 0
P1 = 2
P2 = 0

Two findings must be closed without redesigning the accepted acquisition
or persistence architecture.

============================================================
3. P1-1 — COMPLETE STATE IS NOT YET A TRUSTWORTHY COMPLETION PROOF
============================================================

Current behavior is insufficient.

A SeriesState with:

status == COMPLETE

is currently treated as completed if the final Candle file merely exists.

The production verifier also checks only that:

state.status == COMPLETE

before scanning the persisted stream.

That is not enough.

Because the accepted dataset allows genuine leading/internal/trailing
gaps, a prematurely completed or truncated persisted file can look like
a legitimate market-data gap.

A production HistoricalDatasetManifest must never be sealed merely because
a checkpoint says COMPLETE.

============================================================
4. REQUIRED COMPLETE-STATE INVARIANTS
============================================================

For every production COMPLETE series require:

A. status == COMPLETE

B. next_request_start_ms equals EXACTLY:

frozen_window_end_ms

not:

>=

and not an arbitrary earlier cursor.

C. final candles.ndjson exists.

D. candles.ndjson.partial does NOT exist.

E. final file byte size equals:

state.committed_byte_offset

F. after pass-1 streaming scan:

scan.summary.candle_count ==
state.committed_candle_count

G. for a non-empty series:

state.last_open_time must be a valid canonical A10 timestamp

and must equal:

canonical_timestamp(scan.summary.last_open_time)

H. for an empty series:

state.last_open_time must be null

The accepted production manifest already rejects empty production series,
but the checkpoint model should still be internally coherent.

Do not weaken the production manifest to support bad state.

============================================================
5. ONE COMPLETION VALIDATION PATH
============================================================

Do not duplicate slightly different COMPLETE checks in acquisition and
verification.

Create the smallest coherent helper(s).

Conceptually, separation may be:

validate_complete_storage_state(...)
    cheap storage/checkpoint invariants:
    - exact end cursor
    - final exists
    - partial absent
    - final size == committed offset
    - state metadata valid

and after pass-1:

reconcile_complete_state_with_scan(...)
    - committed candle count
    - last open time

Exact names are your choice.

Do not create a generic persistence framework.

============================================================
6. ACQUISITION COMPLETE-SERIES REUSE
============================================================

When `_acquire_series()` encounters:

state.status == COMPLETE

it must validate the COMPLETE storage/checkpoint invariants BEFORE
returning without provider calls.

A valid completed series:

- makes zero provider calls;
- remains reusable.

An invalid completed series:

- fails loudly;
- is NOT refetched automatically;
- is NOT silently repaired;
- is NOT treated as a market gap.

Specifically reject:

- final file missing;
- leftover partial file;
- final file shorter than committed offset;
- final file longer than committed offset;
- next cursor before frozen end;
- next cursor after frozen end.

Do not guess recovery for arbitrary COMPLETE corruption.

============================================================
7. COMPLETION CRASH RECOVERY
============================================================

Preserve the one accepted narrow crash case:

state == IN_PROGRESS
AND
next_request_start_ms == frozen end
AND
final exists
AND
partial does not exist
AND
final size == committed_byte_offset

Then:

finish the COMPLETE transition without provider refetch.

Change any existing `>= frozen end` logic to exact equality.

If:

next_request_start_ms > frozen end

treat it as corrupted/incompatible checkpoint state.

Do not normalize it down.

============================================================
8. VERIFIER MUST BIND OPERATIONAL COMPLETION TO THE STREAM
============================================================

`verify_persisted_dataset(root)` must establish, for all 28 series:

1. snapshot is compatible;

2. checkpoint is a valid COMPLETE checkpoint with exact frozen-end cursor;

3. final file structure matches checkpoint byte metadata;

4. pass 1 re-reads the Candle stream using the accepted scanner;

5. pass-1 summary is reconciled against:
   - committed_candle_count;
   - last_open_time;

6. only after ALL 28 series satisfy those conditions may pass 2 construct
   the HistoricalDatasetHasher;

7. pass 2 remains unchanged in semantic authority:
   re-read, full A10B2A validation, topology reconciliation, sealed
   finalize, HistoricalDatasetManifest.

The checkpoint does not replace pass 1 or pass 2.

Pass 1/pass 2 do not excuse an impossible checkpoint.

Both layers must agree.

============================================================
9. FIX THE TWO-PASS INTEGRATION FIXTURE
============================================================

The current D145 integration fixture creates COMPLETE series with a
`next_request_start_ms` at the frozen WINDOW START.

That is an impossible production completion state.

Do NOT preserve that test shortcut.

Update the synthetic persisted-production fixture so each COMPLETE state
plausibly represents acquisition that traversed the entire frozen window:

next_request_start_ms =
FROZEN_WINDOW_END in milliseconds

The fixture may still contain one observed Candle and a huge legitimate
trailing gap.

That remains valid:

the provider traversal reached the end,
but only one market Candle was observed.

This distinction is load-bearing.

Do not weaken the production verifier to keep the old fixture passing.

============================================================
10. P1-2 — INVALID CANDLES CAN BE DURABLY COMMITTED
============================================================

Current `_page_candles()` parses provider rows and applies
window/closed filtering, but does not apply the accepted per-Candle market
validation before `append_page()` advances the durable checkpoint.

Close this.

Before any Candle can be persisted as part of a committed page:

run the accepted unmodified:

app.market_data.validation.validate_candle

on every retained Candle.

Do NOT implement a second OHLC validator.

Do NOT modify validate_candle.

Do NOT modify parse_kline_row.

============================================================
11. GAP SEMANTICS MUST REMAIN IN A10B2A
============================================================

Do NOT call the legacy whole-page `validate_sequence()` in a way that
rejects legitimate dataset gaps.

Historical gaps are legal evidence and are owned by:

A10B2A scan_series / _SeriesTopologyTracker.

Required split:

- `validate_candle()`:
  individual Candle integrity before durable commit;

- acquisition:
  bounded ordering / duplicate / backwards protection already accepted;

- A10B2A scanner:
  grid, gaps, contiguous segments, exact production topology;

- A10B2A pass 2:
  final re-validation and exact topology reconciliation.

Do not fork these semantics.

============================================================
12. INVALID PAGE MUST NOT ADVANCE CHECKPOINT
============================================================

Add a regression proving:

- provider returns one parseable but invalid Candle;
- example may use impossible OHLC or another case that the accepted
  validate_candle rejects;
- acquisition raises;
- no invalid Candle becomes committed;
- committed_byte_offset does not advance;
- committed_candle_count does not advance;
- next_request_start_ms does not advance.

No retry for validation failures.

============================================================
13. REQUIRED REGRESSION TESTS — P1-1
============================================================

Add focused tests proving at minimum:

1. valid COMPLETE series is reused with zero provider calls;

2. COMPLETE state with cursor BEFORE frozen/injected window end is rejected;

3. COMPLETE state with cursor AFTER window end is rejected;

4. COMPLETE state with final file missing is rejected;

5. COMPLETE state with leftover partial file is rejected;

6. COMPLETE state with final size < committed_byte_offset is rejected;

7. COMPLETE state with final size > committed_byte_offset is rejected;

8. verifier rejects COMPLETE checkpoint whose
   committed_candle_count disagrees with pass-1 summary;

9. verifier rejects COMPLETE checkpoint whose
   last_open_time disagrees with pass-1 summary;

10. verifier rejects malformed/non-canonical last_open_time;

11. the 28-series verification fixture uses exact frozen-end cursors;

12. a one-candle series with an exact end cursor may still produce a
    legitimate huge trailing gap after full verification.

That last case proves:

“market gap”

is distinct from:

“acquisition never traversed the rest of the window”.

============================================================
14. REQUIRED REGRESSION TESTS — P1-2
============================================================

Prove:

13. invalid OHLC Candle is rejected BEFORE persistence commit;

14. invalid per-Candle volume/price integrity is rejected through the
    accepted validator where applicable;

15. validation error is not retried;

16. validation error does not move checkpoint;

17. valid pages remain commit-able;

18. legitimate missing intervals are still represented as gaps and are
    NOT rejected merely because the series is discontinuous.

============================================================
15. TESTS MUST BITE
============================================================

Deliberately prove the new regressions catch at least:

A. removing the exact end-cursor check;

B. removing the COMPLETE final-size reconciliation;

C. removing pass-1 committed_candle_count reconciliation;

D. removing the pre-commit validate_candle call.

Restore all deliberate breakages before commit.

Report which tests fail for each deliberate break.

============================================================
16. STATE VALIDATION
============================================================

While touching SeriesState validation, ensure:

- `last_open_time`, when non-null, is parsed through the existing
  canonical A10 timestamp parser;
- malformed values raise PersistedDatasetError, not raw ValueError;
- no silent timezone normalization occurs.

Do NOT redesign SeriesState.

============================================================
17. DO NOT CHANGE ACCEPTED DATASET SEMANTICS
============================================================

Keep byte-identical unless a correctness blocker is proven:

services/engine/app/historical_evaluation/dataset.py
services/engine/app/historical_evaluation/domain.py
services/engine/app/historical_evaluation/outcomes.py

Do not alter:

historical-dataset-v0.1
frozen window
28-series universe
provider identity
canonical hash bytes
gap semantics
segment semantics
manifest seal
A10B1 outcome semantics.

============================================================
18. EXPECTED SCOPE
============================================================

Expected runtime changes primarily:

services/engine/app/historical_evaluation/acquisition.py
services/engine/app/historical_evaluation/persistence.py

Possibly:

services/engine/app/historical_evaluation/errors.py

only if a precise existing error is insufficient.

Expected tests:

services/engine/tests/historical_evaluation/test_acquisition.py
services/engine/tests/historical_evaluation/test_persistence.py
services/engine/tests/historical_evaluation/test_persisted_verification.py

Do not change:

app.market_data
app.trading_modes
app.backtest
research
apps/web

============================================================
19. REAL DATA REMAINS FORBIDDEN
============================================================

D146 is offline hardening.

Provider calls:

Binance = 0
Alpha Vantage = 0
Gemini = 0
Vercel = 0

Do NOT:

- run a Binance smoke;
- download a single production page;
- create a real dataset directory;
- create a real production dataset hash.

A10B2B2 remains locked.

============================================================
20. DOCUMENTATION
============================================================

Update:

docs/A10B2B1_HISTORICAL_ACQUISITION_PERSISTENCE.md
reviews/OPTION_A_A10B2B1_REVIEW_CHECKLIST.md
docs/DECISIONS.md

Record:

D145 external review:
P0 = 0
P1 = 2
P2 = 0

P1-1:
COMPLETE checkpoint/storage state was not fully bound to end-of-window
coverage and persisted file metadata.

P1-2:
accepted per-Candle validation was not applied before durable page commit.

Record their D146 closures.

Create:

prompts/OPTION_A_D146_A10B2B1_EXTERNAL_REVIEW_HARDENING_PROMPT.md

Save this prompt verbatim.

Do NOT mark A10B2B1 accepted.

Status after D146:

A10B2B1 =
EXTERNAL_REVIEW_HARDENED / REVIEW_PENDING

A10B2B2 =
LOCKED / PENDING A10B2B1 ACCEPTANCE

============================================================
21. VALIDATION
============================================================

From services/engine:

ruff check .

pytest -q tests/historical_evaluation

pytest -q tests/test_historical_guard_scope.py

pytest -q

Then:

git diff --check

Prove zero diff against D145 under:

services/engine/app/historical_evaluation/dataset.py
services/engine/app/historical_evaluation/domain.py
services/engine/app/historical_evaluation/outcomes.py
services/engine/app/market_data
services/engine/app/trading_modes
services/engine/app/backtest
services/engine/tests/backtest
services/engine/research
apps/web

============================================================
22. COMMIT / PUSH
============================================================

Suggested commit:

fix: harden A10 dataset persistence completion

Push to origin/main.

Inspect resulting CI exactly once.

Do not repeatedly poll.

============================================================
23. FINAL REPORT
============================================================

Return:

- starting SHA;
- D145 CI gate result;
- D146 SHA;
- Ponytail usage;
- changed files;
- P1-1 exact closure;
- COMPLETE-state invariant list;
- exact end-cursor rule;
- acquisition COMPLETE reuse behavior;
- completion-crash behavior;
- verifier checkpoint-to-pass1 reconciliation;
- updated 28-series fixture behavior;
- P1-2 exact closure;
- pre-commit validation path;
- proof invalid Candle cannot move checkpoint;
- gap semantics unchanged;
- tests added;
- deliberate tests-that-bite result;
- historical focused tests;
- full engine tests;
- ruff;
- diff check;
- frozen-core proof;
- provider calls;
- confirmation no real dataset/hash exists;
- A10 status;
- confirmation A10B2B2 remains locked;
- CI state after one check.

End exactly:

"A10B2B1 external-review hardening is implemented and submitted for final
review.
A COMPLETE series now proves exact end-of-window traversal and reconciles
its checkpoint with the durable persisted stream before production
verification can trust it.
Premature completion, final-file size drift, checkpoint count drift, and
last-open drift are rejected instead of being reinterpreted as legitimate
market gaps.
Every retained provider Candle now passes the accepted market-data Candle
validator before a durable page checkpoint can advance.
Gap and segment semantics remain owned by the accepted A10B2A scanner and
were not reimplemented.
No real historical dataset was downloaded and no real production dataset
hash or performance result exists.
No accepted dataset-core, historical-outcome, market-data, trading-mode,
Phase 7, research, web, strategy, risk, NEWS, API, or BFF semantics were
changed.
A10B2A remains DONE / ACCEPTED.
A10B2B1 is EXTERNAL_REVIEW_HARDENED / REVIEW_PENDING.
A10B2B2 remains LOCKED and has not started."```
