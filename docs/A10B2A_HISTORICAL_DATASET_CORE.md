# A10B2A — Historical Dataset Core (D137 → D138 → D139, accepted D140)

**Status: `DONE / ACCEPTED` (D140).**

Independent external review of the full D137 + D138 + D139 lineage
returned **PASS, P0 = 0 · P1 = 0 · P2 = 0**. No further runtime hardening
is required. Accepted head `8d3eaf940818e9a0c4eaa25b9a253b8c837a1b50`
(D139), with CI run `35715529229` `completed`/`success` on both `engine`
and `web` for exactly that SHA as the acceptance gate. **D140 changed no
runtime**: it is documentation, status, review-checklist and prompt only.

Accepting A10B2A accepts **the pure historical dataset protocol and core**
— and nothing else. See §17.

D138 closed the two P1 findings from the external review of D137:
**P1-1 (manifest integrity)** and **P1-2 (pass-2 stream validation)**.
D139 closed the two remaining P1 findings from the review of D138:
**P1-1 (production manifest trust boundary, including binding the
manifest to a successful pass-2 run)** and **P1-2 (exact segment and gap
topology)**. See §14 and §15. Across both rounds the accepted dataset
protocol was **not** redesigned: no version bump, no new divergence, and
no change to the canonical hash bytes.

A10B2A is the first A10B2 slice: the **pure, offline** dataset core for
`historical-dataset-v0.1`. **No provider was called, no historical
dataset was downloaded, and no historical performance result was
produced.** This module performs no I/O at all.

`A10A = DONE / ACCEPTED` · `A10B1 = DONE / ACCEPTED` ·
`A10B = ACTIVE / IMPLEMENTATION` · `A10B2 = ACTIVE / IMPLEMENTATION` ·
`A10B2A = DONE / ACCEPTED` · `A10B2B = UNLOCKED / NEXT, NOT STARTED` ·
`A10 = ACTIVE / NOT COMPLETE`

## 1. What was implemented

```
services/engine/app/historical_evaluation/
  dataset.py     frozen universe, scanner, gaps/segments, manifest, hasher
                 (D138: shared `_SeriesTopologyTracker`, validating pass 2,
                 frozen production finalizer; D139: sealed production
                 manifest type, distinct SyntheticDatasetManifest, exact
                 segment/gap topology)
  errors.py      (extended) dataset-core error surface
  __init__.py    (extended) public exports
```

`domain.py` was **not** changed: `HISTORICAL_DATASET_VERSION` already
existed there, and the dataset-specific types live with the dataset core.
No placeholder modules were created for `replay.py`, `opportunities.py`,
`aggregation.py` or `report.py`.

## 2. Frozen constants

```python
FROZEN_WINDOW_START       = 2022-01-01T00:00:00Z   # inclusive
FROZEN_WINDOW_END         = 2025-01-01T00:00:00Z   # exclusive
DATASET_SYMBOLS           = ("BTCUSDT", "ETHUSDT", "BNBUSDT", "SOLUSDT")
DATASET_TIMEFRAMES        = ("M1", "M5", "M15", "M30", "H1", "H4", "D1")
DATASET_PROVIDER_IDENTITY = "BINANCE_SPOT_PUBLIC_KLINES"
CANONICAL_SERIES_KEYS     # the 28 accepted series, canonical order
```

`DATASET_PROVIDER_IDENTITY` is the **manifest's acquisition-source**
identity. Individual candles keep the accepted canonical
`provider = "BINANCE"` / `market = "CRYPTO"`, and both are enforced.

No cross-asset symbol (gold, silver, oil, forex) appears — that is a
future expansion, not A10B2, and a regression asserts their absence.

**Canonical series order** is symbol ascending alphabetically, then
timeframe ascending by **interval length** (`M1 < M5 < M15 < M30 < H1 <
H4 < D1`). Alphabetical timeframe ordering would be meaningless
(`D1 < H1 < M1`), so interval length is the documented tiebreak.

## 3. Scanner API and bounded memory

```python
scan_series(
    candles: Iterable[Candle], *, symbol, timeframe,
    window_start=FROZEN_WINDOW_START, window_end=FROZEN_WINDOW_END,
) -> DatasetSeriesScan            # summary + gaps + segments
```

`M1` is ~6.3 M candles across four symbols, so the scanner consumes a
**one-pass iterable** and holds only O(1) state — the previous candle,
counters, and the current segment's start — plus the returned metadata.
It never calls `len()`, indexes, sorts, or materializes the stream.

Two regressions enforce this: a `SinglePassStream` that supports neither
`len()` nor indexing and raises if re-iterated, and an AST guard that
asserts no `len`/`sorted`/`list`/`tuple`/`reversed`/`set` call and no
subscript is ever applied to the `candles` parameter. (Small lists of
returned gap/segment **metadata** are explicitly allowed, so the guard
targets the stream parameter by name rather than banning those builtins.)

Order is **verified, never repaired**: duplicate, backwards, and off-grid
open times are errors. A10B2B is responsible for delivering canonically
ordered persisted streams.

## 4. Gap algorithm

Expected spacing comes from `TIMEFRAME_SECONDS_V2` (never the frozen v1
map). A gap is recorded exactly as
`(symbol, timeframe, expected_open_time, missing_bar_count)`.

| Situation | Result |
| --- | --- |
| first candle opens after `window_start` | **leading gap** at `window_start`, `missing = (first − window_start) / interval` |
| `delta == interval` | contiguous |
| `delta > interval`, exact multiple | gap at `previous + interval`, `missing = delta/interval − 1`; current segment closed |
| `delta == 0` | `DuplicateCandleError` |
| `delta < 0` | `OutOfOrderCandleError` |
| `delta > 0`, non-integral | `OffGridCandleError` |
| grid continues past the last candle | **trailing gap** at `last + interval`, `missing = (window_end − that) / interval` |
| wholly empty series | one gap covering the entire window |

Detection is **not** limited to gaps between two observed candles: the
leading and trailing boundaries are anchored to the frozen window. Every
candle is additionally required to sit exactly on the window's grid.

Nothing is ever filled, interpolated, forward-filled, synthesized, or
sourced from another provider.

## 5. Segment model

Each series is partitioned at every detected gap into maximal contiguous
runs. `DatasetSegment` carries
`(symbol, timeframe, segment_index, first_open_time, last_open_time,
candle_count)` — **metadata boundaries only**, never candle tuples, so a
1.6 M-candle series produces a handful of small records.

Indices are `0..N-1` chronologically; every observed candle belongs to
exactly one segment; a leading or trailing boundary gap does **not**
fabricate an empty segment.

## 6. Reuse of accepted market-data validation

`validate_candle` and `validate_sequence` are imported unmodified from
`app.market_data.validation`; their OHLC/volume integrity rules are never
re-implemented in A10 with different semantics.

Because `validate_sequence` correctly rejects a gap, the scanner detects
the gap boundary **first**, closes the segment, and applies the accepted
sequence validator **only within a contiguous run**. It is applied
**pairwise** — semantically identical to its own internal pairwise loop —
so it remains the authority for interval spacing while the scanner stays
O(1) in memory. It is never applied across a gap.

## 7. Strict UTC / metadata boundary

For every consumed candle, `open_time`, `close_time` and `fetched_at`
must be timezone-aware with an offset of exactly zero; `provider`,
`market`, `symbol` and `timeframe` must match the series; and
`is_closed` must be `True`. Nothing is silently normalized — there is no
`astimezone()` shortcut anywhere, and a regression proves the module
never calls `now`/`utcnow`/`today`.

A retained candle must satisfy
`window_start <= open_time < window_end` **and**
`close_time < window_end`. An already-materialized input series is never
silently clipped; invalid input fails loudly. Filtering provider
responses before dataset construction is A10B2B's responsibility.

## 8. Canonical timestamp format

```
YYYY-MM-DDTHH:MM:SS.ffffffZ
```

Full microsecond precision, always six fractional digits, always `Z`,
fields formatted explicitly (not via `strftime`) so output cannot vary by
platform or locale. Input must already be UTC. The same serializer is
used for window bounds, series first/last open times, and candle open
times, and equivalent UTC values (`UTC` vs `timezone(timedelta(0))`)
produce byte-identical output.

## 9. Canonical dataset hash

UTF-8, one LF-terminated record per line, TAB-separated fields (no
canonical field alphabet contains TAB or LF):

```
DATASET<TAB>historical-dataset-v0.1
PROVIDER<TAB>BINANCE_SPOT_PUBLIC_KLINES
WINDOW_START<TAB><canonical timestamp>
WINDOW_END<TAB><canonical timestamp>
SERIES<TAB><symbol><TAB><timeframe><TAB><count><TAB><first open><TAB><last open>
C<TAB><open time><TAB><open><TAB><high><TAB><low><TAB><close><TAB><volume>
...
ENDSERIES<TAB><symbol><TAB><timeframe>
...
END<TAB><series count>
```

Per accepted §6.4 the candle content is exactly `open_time`, `open`,
`high`, `low`, `close`, `volume`. **`close_time`, `quote_volume`,
`trade_count`, `fetched_at` and `is_closed` are validated during scanning
but are deliberately not hashed**, so re-acquiring the same market
history at a different `fetched_at` yields the same dataset identity.

Every `Decimal` is rendered with the accepted public `canonical_decimal`,
making the digest independent of ambient `decimal` context and of
trailing-zero or signed-zero representation. No `repr()`, no `pickle`, no
Python object hashing, no uncontrolled JSON. The digest is lowercase
64-character SHA-256 hex.

## 10. Two-pass architecture and the incremental hasher

The accepted format places a series' `count`/`first`/`last` **before** its
candles, and those are unknown until the series has been scanned — so
hashing is a genuine **two-pass** operation:

- **Pass 1** — `scan_series()` validates the ordered stream and produces
  an immutable `DatasetSeriesScan` (summary + gaps + segments).
- **Pass 2** — the persisted ordered stream is re-read, **fully
  re-validated**, and fed to the hasher.

A10B2A implements the pure scanner and hasher. **Persistence is A10B2B**,
and buffering a whole series to fake one-pass hashing is deliberately not
done.

```python
hasher = HistoricalDatasetHasher(
    provider_identity=..., window_start=..., window_end=...,
    series_scans=[...],               # all 28 pass-1 scans, any order
)
for scan in canonical_order:
    hasher.begin_series(scan)
    for candle in second_pass_stream:
        hasher.add_candle(candle)
    hasher.end_series()
dataset_hash = hasher.finalize()
```

### D138 P1-2 — pass 2 is a trust boundary, not a formality

D137's hasher took only `DatasetSeriesSummary` objects and checked count,
first and last. That treated the persisted stream as trusted: a stream
that had been silently corrupted, re-ordered around a gap, written with
an unclosed bar, or written from another provider could still reproduce
count/first/last and be hashed as if valid.

Two changes close this:

1. **Every pass-2 candle is re-validated in full** — UTC on `open_time`,
   `close_time` *and* `fetched_at`; canonical `BINANCE`/`CRYPTO`;
   symbol/timeframe belonging to the series; closed-ness; window
   membership (including `close_time` not crossing the window end);
   on-grid placement relative to `window_start`; the accepted
   `validate_candle`; and pairwise `validate_sequence` within a
   contiguous run. These are exactly the pass-1 rules, because both
   passes drive the **same** `_SeriesTopologyTracker`.
2. **`end_series()` reconciles the derived topology against pass 1** —
   summary (count, first, last, segment count), every segment (index,
   boundaries, candle count, order) and every gap (`expected_open_time`
   and `missing_bar_count`) must match exactly.

The reconciliation is what count/first/last cannot do. The §12
counterexample makes this concrete: at `M30`, pass 1 seeing
`00:00, 01:00, 02:00, 03:00` and pass 2 seeing
`00:00, 00:30, 02:30, 03:00` share candle count, first open **and** last
open, yet are different datasets — four one-bar segments versus two
two-bar segments. Comparing topology rejects it; comparing boundaries
would not.

### One algorithm, two passes

The gap/segment algorithm now has exactly **one** implementation,
`_SeriesTopologyTracker`. `scan_series()` is a thin loop over it, and the
hasher drives the same class. The two passes therefore *cannot* drift
into subtly different semantics — a second implementation that agreed
with the first only on the cases someone thought to test would be the
real risk here.

### Still bounded memory

The tracker retains the previous candle, a handful of counters and the
small gap/segment metadata lists — never the candle stream. **P1-2 was
not solved by buffering pass 1**: no candle tuple, list or other
collection is retained by either pass, and a regression inspects the
hasher's live state to prove no `Candle` accumulates in it.

Also enforced: all 28 series present, no missing/duplicate/extra series;
series supplied in canonical order (the constructor canonicalizes the
scans it is given, so their insertion order cannot change the digest);
never more than `summary.candle_count` candles; `begin_series()` only
after the previous series ended; `add_candle`/`end_series` only inside a
series; `finalize()` only after every series is ended and never with an
open series; and no reuse at all after `finalize()`.

Candle-level violations keep their **precise** accepted error type
(`CandleNotClosedError`, `OffGridCandleError`, `DuplicateCandleError`,
…); only stream-shape and topology mismatches raise
`DatasetHashStreamError`. Both derive from `HistoricalDatasetError`, so a
caller that only cares *that* pass 2 was rejected can catch the base.

## 11. Manifest invariants and the production trust boundary

### D138 P1-1 — a finalized manifest must actually be final

Three gaps in D137 let a `HistoricalDatasetManifest` exist in a state the
scanner would never produce: `dataset_hash` defaulted to `None`;
`finalize_manifest()` took the window and provider as parameters; and the
domain types validated themselves but not each other. D138 made the hash
required, made the production finalizer unparameterized, and gave
`DatasetSeriesScan` full relational reconciliation — segment and gap
ownership, indices exactly `0..N-1` in chronological order,
`len(segments) == summary.segment_count`,
`sum(segment.candle_count) == summary.candle_count`, chronological
non-overlapping ranges, and first/last segment boundaries equal to the
summary's.

### D139 P1-1 — the type itself is the boundary

D138 fixed the *finalizer*, which still left `HistoricalDatasetManifest`
itself constructible with a valid version, provider, UTC window and
well-formed hash while carrying zero series, an arbitrary short window,
or relationally invalid metadata. Relying on callers to use the finalizer
correctly is not a trust boundary.

`HistoricalDatasetManifest` now means exactly one thing — **the accepted
production `historical-dataset-v0.1` dataset** — and its `__post_init__`
enforces that mechanically. A directly constructed instance that is not
the production dataset fails to exist:

- `dataset_version == "historical-dataset-v0.1"`;
- `provider_identity == "BINANCE_SPOT_PUBLIC_KLINES"`;
- `window_start == 2022-01-01T00:00:00Z` and
  `window_end == 2025-01-01T00:00:00Z` — **exactly**, not merely valid
  UTC;
- exactly the 28 canonical series, **in canonical order**;
- every series non-empty;
- every gap and segment belongs to a summarized series;
- the flat collections are regrouped back into `DatasetSeriesScan`
  objects and re-validated, so edited, moved or dropped metadata cannot
  survive the round trip;
- window-exact topology per series (§§6-8 rules below);
- a lowercase 64-character SHA-256 identity;
- the seal described next.

### D139 P1-1B — bound to a successful pass-2 run

A syntactically valid hex string is not evidence that a pass-2 stream was
validated, so `dataset_hash` is no longer something a caller supplies.
`HistoricalDatasetHasher.finalize()` mints a module-private
`_PassTwoSeal` carrying that run's digest and the scans it verified, and
the production manifest requires it:

```python
hasher = HistoricalDatasetHasher(
    provider_identity=..., window_start=..., window_end=...,
    series_scans=[...],               # all 28 pass-1 scans
)
for scan in canonical_order:
    hasher.begin_series(scan)
    for candle in second_pass_stream:
        hasher.add_candle(candle)
    hasher.end_series()
hasher.finalize()
manifest = finalize_manifest(hasher)     # or hasher.finalize_manifest()
```

Frozen guarantees: a production manifest **cannot** be built before
`finalize()` succeeds; a hasher whose pass-2 topology failed can never
produce one; the digest is exactly that run's digest; the series metadata
is exactly the scans that run verified; and the window and provider are
the frozen production values. `finalize_manifest` takes the hasher and
nothing else — there is no window, provider or digest parameter left to
weaken.

### D139 §4 — synthetic artifacts are a different type

`build_synthetic_manifest()` used to return `HistoricalDatasetManifest`,
which gave a short arbitrary-window test artifact the same type as the
accepted production dataset. It now returns **`SyntheticDatasetManifest`**:
a separate immutable type, not a subclass in either direction, carrying
**no `dataset_version` field at all** so it cannot claim to be
`historical-dataset-v0.1` evidence, with an optional unsealed
`dataset_hash`. It permits short injected windows, partial universes and
empty series — and future A10B2B production paths, which require
`HistoricalDatasetManifest`, will not accept one. It still enforces every
*structural* rule against its own window, so it remains a faithful
rehearsal.

### D139 P1-2 — exact segment structure (§6)

A segment is a maximal contiguous run, so its span and its count are not
independent facts:

```
candle_count == (last_open_time - first_open_time) / interval + 1
```

`DatasetSegment` enforces this directly, and boundaries must additionally
sit on the timeframe grid relative to the window start. An `H1` segment
claiming `00:00..02:00` with `candle_count = 2` is self-contradictory —
three bars open in that range — and is rejected even when every total in
the manifest reconciles.

### D139 P1-2 — exact interior gap structure (§7)

"The gap lies somewhere between the two segments" is not strong enough: a
gap's position **and** its count are both implied by the segments it
separates. For each adjacent pair the separation must be an exact
positive multiple of the interval, and there must be exactly one gap
with:

```
expected_open_time  == previous.last_open_time + interval
missing_bar_count   == (current.first_open_time - previous.last_open_time) / interval - 1
```

So segments `00:00..01:00` and `04:00..05:00` require a gap **at 02:00**
of two bars. A two-bar gap at `03:00` has the right count and the wrong
position, and is rejected. Gaps must also be in chronological order.

### D139 §8 — exact leading and trailing gap structure

Pinned wherever the window is known (both manifest types):

- first observed candle `== window_start` ⇒ **no** leading gap; otherwise
  exactly one, with `expected_open_time == window_start` and
  `missing_bar_count == (first_open_time - window_start) / interval`;
- `expected_next = last_open_time + interval`; `== window_end` ⇒ **no**
  trailing gap; `< window_end` ⇒ exactly one, with
  `expected_open_time == expected_next` and
  `missing_bar_count == (window_end - expected_next) / interval`.

No fabricated boundary gap, no missing required one, no wrong count and
no wrong position. A wholly empty series is representable only on the
synthetic path, as exactly one gap covering the whole window; the
production manifest rejects empty series outright.

### D139 §9 — coverage is a cross-check, not a substitute

The aggregate reconciliation is retained:

```
candle_count + Σ gap.missing_bar_count == (window_end - window_start) / interval
```

but it is explicitly a **final** cross-check. The exact structural rules
above are what reject a malicious combination of wrong segment spans and
wrong gap positions whose arithmetic happens to balance; a regression
constructs exactly that case and confirms the totals add up while the
metadata is still rejected. In practice the structural rules fire first
on every case tried, and on every structurally valid series the aggregate
holds by construction.

No wall-clock `generated_at` participates in dataset identity.

## 12. Verification

D139 (final hardening):

- `ruff check .` — all checks passed
- `pytest -q tests/historical_evaluation` — **320 passed**
- `pytest -q tests/test_historical_guard_scope.py` — **14 passed**
- `pytest -q` (full engine) — **2729 passed, 151 skipped**, 0 failed
- `git diff --check` — clean
- `services/engine/app/backtest`, `services/engine/tests/backtest`,
  `services/engine/research` and `apps/web` all **byte-identical** to the
  D138 SHA `0b445169184108879f0369a8c88de37f7fc4d18f`; Phase 7 tree hash
  remains `b08270aa6203264b0e1769783652437ab3fc01e4`; no guard baseline
  moved
- A10B1's runtime (`outcomes.py`, `domain.py`) is unchanged
- the hash-emitting code (`_write` records, separators, `_decimal`,
  `canonical_decimal`) has **zero diff** against D138, so the canonical
  bytes and every digest are unchanged

Lineage: D137 was 192 focused / 2601 full-engine; D138 272 / 2681; D139
320 / 2729. The new tests are the D139 §10 production-manifest, §11
hash-binding and §12 topology regressions, all of which construct
deliberately malformed metadata or deliberately corrupted streams and
require rejection.

All tests are offline and synthetic. **Binance = 0, Alpha Vantage = 0,
Gemini = 0, Vercel = 0.**

### One accepted A10B1 test-guard narrowing

A10B1's structural guard (D133) forbade **every** `app.backtest` import.
A10B2A §4 explicitly permits reusing the stable **public**
`app.backtest.canonical.canonical_decimal` rather than forking it, so the
guard was narrowed to forbid Phase 7 **internals** — any other
`app.backtest` module, above all `app.backtest.barriers` and its private
`_scan`/`_covering_slice`/`_resolve_ambiguous` helpers — while allowing
that one accepted primitive. **No A10B1 runtime code or outcome semantic
changed**, and the guard is strictly stronger in the ways that matter
(it now also rejects private-helper access spelled through the module).

## 13. Deliberately not implemented

Binance HTTP calls, pagination, rate limiting, retry, download
checkpointing, snapshot file formats, provider page dedup, an acquisition
CLI, a real dataset manifest, a real dataset hash, historical replay,
opportunity generation, strategy/`AUTO` evaluation, risk orchestration,
target evaluation over real history, metrics, win rates, Signal Coverage,
`ReportCore`, database, API, web UI and deployment — all later slices.

**No real historical dataset existed at D140.** Acceptance of the core
did not create one — see §17. *(**D151 has since materialized the
production dataset** under A10B2B2B; that is D151 evidence, outside this
acceptance — see `docs/A10B2B2_REAL_DATASET_MATERIALIZATION.md`.)*

## 14. D138 external-review hardening — what changed

External review of D137 returned **P0 = 0, P1 = 2, P2 = 0**. Both P1s are
closed:

| Finding | Closure |
| --- | --- |
| **P1-1** — a "finalized" manifest could be unhashed, built over an arbitrary window, or internally inconsistent | `dataset_hash` is required; `finalize_manifest(scans, *, dataset_hash)` is unparameterized and frozen; `build_synthetic_manifest` is the clearly-named test/tooling path; every dataset type now reconciles its own metadata relationally; the finalizer enforces window-relative coverage (§11) |
| **P1-2** — pass 2 trusted the persisted stream, checking only count/first/last | every pass-2 candle is fully re-validated, and `end_series()` reconciles the derived topology (segments *and* gaps) against pass 1, via the single shared `_SeriesTopologyTracker` (§10) |

What deliberately did **not** change:

- the accepted `historical-dataset-v0.1` protocol — no version bump;
- the canonical hash byte format, and therefore every digest;
- the set of hashed fields, and the five deliberately excluded ones;
- the three accepted A10 divergences from `backtest-v0.1` — no fourth
  divergence was introduced;
- bounded memory — P1-2 was **not** solved by buffering pass 1;
- A10B1's runtime and outcome semantics;
- Phase 7, which remains frozen and byte-identical.

Both closures were independently confirmed by the D138 review, which
raised the two further findings D139 then closed.

## 15. D139 final external-review hardening — what changed

External review of D138 confirmed the pass-2 closure and returned
**P0 = 0, P1 = 2, P2 = 0** on the remaining manifest trust boundary. Both
are closed:

| Finding | Closure |
| --- | --- |
| **P1-1** — `HistoricalDatasetManifest` could still be directly constructed with zero/incomplete series, an arbitrary window, or relationally invalid metadata, and `dataset_hash` could be any valid-looking hex string | the type now *is* the production boundary (frozen version/provider/window, exactly 28 canonical series in order, all non-empty, regrouped and re-validated metadata), synthetic artifacts moved to the distinct `SyntheticDatasetManifest`, and the manifest is bound to a `_PassTwoSeal` minted only by a successful `HistoricalDatasetHasher.finalize()` |
| **P1-2** — segment counts and gap positions were only loosely constrained ("a gap lies somewhere between the segments") | exact segment span/count, exact interior gap position and count, and exact leading/trailing boundary structure, with aggregate coverage demoted to a final cross-check |

What deliberately did **not** change:

- the accepted `historical-dataset-v0.1` protocol — no version bump;
- the canonical hash byte format
  (`DATASET`/`PROVIDER`/`WINDOW_START`/`WINDOW_END`/`SERIES`/`C`/
  `ENDSERIES`/`END`) and therefore every digest;
- the hashed candle fields (`open_time`, `open`, `high`, `low`, `close`,
  `volume`) and the five excluded ones (`close_time`, `quote_volume`,
  `trade_count`, `fetched_at`, `is_closed`);
- the three accepted A10 divergences from `backtest-v0.1`;
- **the entire D138 P1-2 closure** — the shared `_SeriesTopologyTracker`,
  full candle re-validation in both passes, provider/market and UTC
  checks, `validate_candle`/`validate_sequence` reuse, exact pass-1/pass-2
  topology comparison, bounded memory and no candle buffering;
- A10B1's runtime and outcome semantics;
- Phase 7, which remains frozen and byte-identical.

Both closures were independently confirmed by the final external review
and accepted in D140.

## 16. Acceptance (D140) — what is and is not accepted

**External review = PASS · P0 = 0 · P1 = 0 · P2 = 0.**

Accepted, as frozen contracts:

- **Identity and universe** — `historical-dataset-v0.1`; the window
  `2022-01-01T00:00:00Z` inclusive to `2025-01-01T00:00:00Z` exclusive;
  `BTCUSDT`/`ETHUSDT`/`BNBUSDT`/`SOLUSDT` × `M1`/`M5`/`M15`/`M30`/`H1`/
  `H4`/`D1` = exactly 28 production series; dataset provider identity
  `BINANCE_SPOT_PUBLIC_KLINES` with candle `BINANCE`/`CRYPTO`; seven
  timeframes via `TIMEFRAME_SECONDS_V2`.
- **The bounded-memory scanner** — one-pass `Iterable[Candle]`, no
  materialization, verified (never repaired) chronological order, reused
  accepted market-data validators, UTC and provider/market enforced,
  closed candles only, frozen-window enforcement, no gap repair,
  leading/internal/trailing gaps exposed as evidence, maximal contiguous
  segment metadata.
- **Two-pass hashing** — pass 1 validation and metadata; pass 2 re-read,
  full re-validation, exact topology match and incremental SHA-256; both
  passes on the shared topology algorithm; no candle-stream buffering;
  the canonical byte contract unchanged, hashing exactly `open_time`,
  `open`, `high`, `low`, `close`, `volume` and excluding — while still
  validating — `close_time`, `quote_volume`, `trade_count`, `fetched_at`
  and `is_closed`; `canonical_decimal` and the canonical A10 UTC
  timestamp for serialization.
- **The production manifest trust boundary** — `HistoricalDatasetManifest`
  as the production-final type, with the only supported production path
  being hasher → successful pass 2 → `finalize()` →
  `finalize_manifest()`, and **no** supported production API accepting an
  arbitrary raw digest as evidence; `SyntheticDatasetManifest` remaining
  a distinct non-production type that never claims
  `historical-dataset-v0.1` evidence.
- **Exact topology** — the D139 segment, interior-gap and boundary-gap
  invariants, with aggregate coverage as a final cross-check only.

## 17. Claim boundaries

Acceptance of A10B2A means the pure historical dataset protocol and core
are accepted. It does **not** mean:

- the real historical dataset has been downloaded;
- a real dataset hash exists;
- historical replay has run;
- a win rate exists;
- profitability is demonstrated;
- forward-observed evidence exists;
- any protected research is unlocked.

**At D140 no historical dataset had been downloaded, and A10B2B
(acquisition + persistence) was `UNLOCKED / NEXT` and had not started.**
Both have since changed: A10B2B1 was accepted in D147, A10B2B2A in D150,
and **D151 materialized the production dataset**. What has *not* changed
is the claim boundary this section exists to state: **no historical
performance result has been generated and no global "VSignal accuracy"
number exists.** `HISTORICAL_SIMULATED` remains distinct from
`FORWARD_OBSERVED`; A10B and A10 remain `ACTIVE / NOT COMPLETE`.

## 18. Protected research

`R2C = LOCKED / DO NOT RUN`; `Phase 12B = LOCKED / DO NOT RUN`;
`2025 MODEL PERFORMANCE = UNCONSUMED`; `2026 EXTERNAL HOLDOUT =
UNTOUCHED`. No prior research dataset, Phase 8 result, ML dataset or R2
artifact was read or consumed, and `services/engine/research/` is
byte-identical. A10B2A does not authorize predictive-model research.
