# D139 — A10B2A Final External-Review Hardening (verbatim prompt)

Recorded verbatim. Executed on 2026-09-22 against HEAD `0b445169184108879f0369a8c88de37f7fc4d18f`.

```text
VSignal — D139 / A10B2A FINAL EXTERNAL-REVIEW HARDENING
Production Manifest Trust Boundary + Exact Metadata Topology

This is a VERY NARROW final correctness hardening of A10B2A.

Do NOT start A10B2B.
Do NOT download Binance history.
Do NOT call providers.
Do NOT run historical performance evaluation.
Do NOT touch Phase 7 or protected research.

============================================================
1. HARD START GATE
============================================================

Expected HEAD exactly:

0b445169184108879f0369a8c88de37f7fc4d18f

Expected D138 CI:

35713385824

Require ALL:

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

D138 review:

P0 = 0
P1 = 2
P2 = 0

D138 successfully CLOSED the original pass-2 validation finding.

The following final-manifest trust-boundary findings remain.

Do not redesign anything outside them.

============================================================
3. P1-1 — HISTORICALDATASETMANIFEST MUST BE A TRUE
PRODUCTION-FINAL TYPE
============================================================

Current problem:

HistoricalDatasetManifest can still be directly constructed with a valid:

- dataset_version;
- provider_identity;
- UTC window;
- 64-char lowercase hash;

while carrying:

- zero series;
- incomplete series;
- arbitrary short window;
- relationally invalid metadata.

That contradicts the meaning of a finalized production manifest.

Freeze:

HistoricalDatasetManifest itself represents ONLY the accepted production
historical-dataset-v0.1 dataset.

Its domain invariant must mechanically require:

dataset_version ==
historical-dataset-v0.1

provider_identity ==
BINANCE_SPOT_PUBLIC_KLINES

window_start ==
2022-01-01T00:00:00Z

window_end ==
2025-01-01T00:00:00Z

exactly all 28 canonical series

every series non-empty

canonical series ordering

all manifest gap / segment collections belonging to those series

all accepted cross-series reconciliation invariants

valid lowercase 64-character SHA-256 identity.

A directly constructed invalid HistoricalDatasetManifest must fail.

Do not rely solely on callers using finalize_manifest() correctly.

============================================================
4. SYNTHETIC MANIFEST MUST NOT USE THE PRODUCTION-FINAL TYPE
============================================================

Current:

build_synthetic_manifest(...)

returns HistoricalDatasetManifest.

That makes a short arbitrary-window synthetic artifact have the same type
as the accepted production dataset.

Fix this.

Introduce the minimum clearly distinct immutable type needed for tests /
tooling, for example:

SyntheticDatasetManifest

or a more generic non-production metadata manifest type.

The exact name is your choice.

Requirements:

- cannot be confused by type with HistoricalDatasetManifest;
- may use short injected windows for tests;
- must not claim to be historical-dataset-v0.1 production evidence;
- must not be accepted by future production A10B2B paths that require
  HistoricalDatasetManifest.

Do not create an elaborate parallel hierarchy.

============================================================
5. P1-1B — BIND FINAL MANIFEST TO A SUCCESSFUL PASS-2 HASH
============================================================

Current:

finalize_manifest(scans, dataset_hash=<arbitrary raw string>)

allows a caller to provide any syntactically-valid SHA-256 string.

That does not prove the digest came from the successful pass-2 stream
validated by HistoricalDatasetHasher.

The final production manifest must be mechanically bound to the actual
successful hasher execution.

Preferred design:

HistoricalDatasetHasher owns the accepted pass-1 scans.

After:

- all 28 series have been supplied;
- every pass-2 candle validated;
- every pass-2 topology matched pass 1;
- finalize() succeeded;

the finalized hasher becomes the authoritative source of the dataset
digest.

Provide a production finalization path that consumes the finalized
hasher state rather than accepting an arbitrary raw hash.

For example, conceptually:

hasher.finalize()
manifest = finalize_manifest(hasher)

or:

manifest = hasher.finalize_manifest()

Exact API is your choice.

Freeze these guarantees:

- cannot build production HistoricalDatasetManifest before hasher
  finalization;
- cannot substitute an arbitrary digest;
- manifest uses the exact scans owned/verified by that hasher;
- manifest window/provider must be the frozen production values;
- manifest.dataset_hash is exactly the digest produced by that successful
  pass-2 run.

Keep the canonical hash byte format unchanged.

No dataset-version bump.

Synthetic tests may retain a separate synthetic builder, but that builder
must return the distinct non-production type from §4.

============================================================
6. P1-2 — EXACT SEGMENT STRUCTURE
============================================================

DatasetSegment represents one maximal contiguous run.

Therefore freeze this invariant mechanically:

interval = TIMEFRAME_SECONDS_V2[timeframe]

candle_count
==
((last_open_time - first_open_time) / interval) + 1

Requirements:

- first/last must lie on the same accepted timeframe grid;
- difference must be an exact integral interval multiple;
- candle_count must equal the implied number of bars.

Examples to reject:

H1 segment:

first = 00:00
last  = 02:00
candle_count = 2

because 00:00, 01:00, 02:00 implies 3 candles.

Also reject off-grid segment boundaries.

Do not trust segment.candle_count merely because totals reconcile.

============================================================
7. P1-2 — EXACT INTERIOR GAP STRUCTURE
============================================================

For every adjacent segment pair:

previous
current

there must be exactly one interior DatasetGap.

Freeze:

expected_open_time
==
previous.last_open_time + interval

and:

missing_bar_count
==
(
  current.first_open_time
  - previous.last_open_time
) / interval
- 1

The segment separation must be an exact positive integer multiple of the
interval.

Reject metadata such as:

previous.last_open_time = 01:00
current.first_open_time = 04:00

gap.expected_open_time = 03:00
gap.missing_bar_count = 2

The count happens to be 2, but the expected first missing candle is
02:00, not 03:00.

The current "gap lies somewhere between the two segments" check is not
strong enough.

============================================================
8. EXACT LEADING / TRAILING GAP STRUCTURE
============================================================

At a boundary where the window is known:

If first observed candle == window_start:
  no leading gap.

If first observed candle > window_start:
  exactly one leading gap:

  expected_open_time = window_start

  missing_bar_count =
    (first_open_time - window_start) / interval

Likewise:

expected_next =
  last_open_time + interval

If expected_next == window_end:
  no trailing gap.

If expected_next < window_end:
  exactly one trailing gap:

  expected_open_time = expected_next

  missing_bar_count =
    (window_end - expected_next) / interval

No fake boundary gap.
No missing required boundary gap.
No incorrect boundary count.

A wholly empty synthetic scan may still represent the entire synthetic
window as one gap where explicitly allowed by the synthetic type/path.

A production HistoricalDatasetManifest still rejects empty series.

============================================================
9. DO NOT USE AGGREGATE COVERAGE AS A SUBSTITUTE
============================================================

Keep the useful reconciliation:

observed candles + missing candles == expected bars

but treat it as a FINAL cross-check only.

It must not substitute for the exact structural checks in §§6-8.

A malicious combination of wrong segment spans and wrong gap locations
must not pass merely because the totals add up.

============================================================
10. REQUIRED REGRESSION — DIRECT PRODUCTION MANIFEST
============================================================

Prove direct construction rejects:

- empty series_summaries;
- fewer than 28 series;
- arbitrary short window;
- non-frozen window with otherwise valid UTC values;
- non-canonical series order;
- empty accepted series;
- gaps / segments inconsistent with summaries.

A valid production manifest should only be obtainable from the accepted
production finalization path.

============================================================
11. REQUIRED REGRESSION — HASH BINDING
============================================================

Prove:

- production manifest cannot be created from arbitrary `"0" * 64`;
- production manifest cannot be created before pass-2 hasher finalization;
- a hasher whose pass-2 topology fails cannot produce a manifest;
- successful production hasher digest == manifest.dataset_hash;
- production manifest uses exactly the scans verified by that hasher;
- changing a hashed candle field changes the resulting production
  manifest hash;
- changing a hash-neutral valid field preserves the resulting production
  manifest hash.

Do not hard-code a fake digest to construct production-final objects in
tests.

============================================================
12. REQUIRED REGRESSION — TOPOLOGY
============================================================

Add deliberately malformed metadata tests:

A. segment span/count mismatch

first = 00:00
last = 02:00
count = 2

=> reject.

B. exact gap count but wrong expected_open_time

segments:
00:00..01:00
04:00..23:00

gap:
expected_open_time = 03:00
missing_bar_count = 2

=> reject because expected_open_time must be 02:00.

C. correct expected_open_time but wrong missing_bar_count

=> reject.

D. segment boundary off-grid

=> reject.

E. missing required leading gap

=> reject at the window-aware boundary.

F. wrong leading missing count

=> reject.

G. missing required trailing gap

=> reject.

H. wrong trailing missing count

=> reject.

I. aggregate candle+gap total happens to equal window bars while topology
is wrong

=> still reject.

============================================================
13. PRESERVE D138 PASS-2 FIX
============================================================

Do not regress the D138 P1-2 closure.

Keep:

- shared _SeriesTopologyTracker;
- full candle re-validation in both passes;
- provider/market checks;
- UTC checks;
- validate_candle reuse;
- validate_sequence reuse;
- pass-1/pass-2 exact topology comparison;
- bounded memory;
- no candle buffering.

============================================================
14. PRESERVE HASH CONTRACT
============================================================

Hash bytes remain exactly:

DATASET
PROVIDER
WINDOW_START
WINDOW_END
SERIES
C...
ENDSERIES
END

Hashed candle fields remain exactly:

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

No version bump.

============================================================
15. SCOPE
============================================================

Allowed runtime:

services/engine/app/historical_evaluation/

Allowed tests:

services/engine/tests/historical_evaluation/

Allowed docs/status/prompt updates.

ZERO changes:

services/engine/app/backtest/
services/engine/tests/backtest/
services/engine/research/
apps/web/

A10B1 runtime unchanged.

Do NOT implement A10B2B.

============================================================
16. NETWORK
============================================================

Binance = 0
Alpha Vantage = 0
Gemini = 0
Vercel = 0

No historical dataset download.

============================================================
17. DOCUMENTATION
============================================================

Update:

docs/A10B2A_HISTORICAL_DATASET_CORE.md
reviews/OPTION_A_A10B2A_REVIEW_CHECKLIST.md
docs/DECISIONS.md

Update status surfaces only as needed.

Create:

prompts/OPTION_A_A10B2A_FINAL_EXTERNAL_REVIEW_HARDENING_PROMPT.md

Save this prompt verbatim.

Expected status:

A10B2A =
FINAL_EXTERNAL_REVIEW_HARDENED / REVIEW_PENDING

A10B2B =
LOCKED / NOT STARTED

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

Prove zero diff against D138 under:

services/engine/app/backtest/
services/engine/tests/backtest/
services/engine/research/
apps/web/

============================================================
19. CHECKLIST
============================================================

Record the two D139 findings as CLOSED by implementation.

Do NOT mark final A10B2A acceptance.

Leave final acceptance gate unchecked.

============================================================
20. COMMIT / PUSH
============================================================

Suggested commit:

fix: finalize A10 dataset trust boundary

Push to origin/main.

Inspect resulting CI once.

Do not repeatedly poll.

============================================================
21. FINAL REPORT
============================================================

Return:

- D138 starting SHA;
- D139 SHA;
- changed files;
- production manifest type guarantees;
- synthetic manifest separation;
- hash/hasher binding;
- exact segment-span invariant;
- exact interior-gap invariant;
- exact leading/trailing-gap invariant;
- pass-2 D138 closure preserved;
- bounded-memory proof;
- focused tests;
- full engine tests;
- guard result;
- frozen-path proof;
- provider calls = 0;
- no dataset downloaded;
- no performance result;
- CI status after one check.

End exactly:

"A10B2A final external-review hardening is complete and submitted for
acceptance.
A10A and A10B1 remain DONE / ACCEPTED.
A10 remains ACTIVE.
A10B2B has not started.
No historical dataset was downloaded.
No historical performance result was generated.
Phase 7 remains frozen and byte-identical.
Protected research remains untouched."```
