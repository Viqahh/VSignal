# A10B2A — Historical Dataset Core (D137)

**Status: implemented, `REVIEW_PENDING` — submitted for external review,
not accepted.**

A10B2A is the first A10B2 slice: the **pure, offline** dataset core for
`historical-dataset-v0.1`. **No provider was called, no historical
dataset was downloaded, and no historical performance result was
produced.** This module performs no I/O at all.

`A10A = DONE / ACCEPTED` · `A10B1 = DONE / ACCEPTED` ·
`A10B = ACTIVE / IMPLEMENTATION` · `A10B2 = ACTIVE / IMPLEMENTATION` ·
`A10B2A = REVIEW_PENDING` · `A10B2B = LOCKED / NOT STARTED` ·
`A10 = ACTIVE / NOT COMPLETE`

## 1. What was implemented

```
services/engine/app/historical_evaluation/
  dataset.py     frozen universe, scanner, gaps/segments, manifest, hasher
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
  immutable summaries, gaps and segments.
- **Pass 2** — the persisted ordered stream is re-read and fed to the
  hasher.

A10B2A implements the pure scanner and hasher. **Persistence is A10B2B**,
and buffering a whole series to fake one-pass hashing is deliberately not
done.

```python
hasher = HistoricalDatasetHasher(
    provider_identity=..., window_start=..., window_end=...,
    series_summaries=[...],           # all 28, any order
)
for summary in canonical_order:
    hasher.begin_series(summary)
    for candle in second_pass_stream:
        hasher.add_candle(candle)
    hasher.end_series()
dataset_hash = hasher.finalize()
```

Enforced: all 28 series present, no missing/duplicate/extra series;
series supplied in canonical order (the constructor canonicalizes the
summaries it is given, so their insertion order cannot change the
digest); exactly `summary.candle_count` candles; first/last open times
agree with the summary; candle symbol/timeframe agree; strictly ascending
open times; `finalize()` only after every series is ended and never with
an open series; adding after `finalize()` fails. The hasher retains **no
candle collection** — a regression inspects its state to prove it.

## 11. Manifest invariants

`finalize_manifest()` requires every accepted series to be present and
**non-empty** — a wholly empty series is not a valid finalized dataset
and is never silently omitted — and canonically sorts all collections
regardless of construction order. Enforced invariants:

- `sum(segment.candle_count) == series_summary.candle_count` per series;
- `len(segments) == summary.segment_count` per series;
- segment ranges within a series never overlap;
- every gap has `missing_bar_count >= 1`;
- every segment has `candle_count >= 1` and `first <= last`;
- `dataset_hash`, when present, is lowercase 64-char SHA-256 hex;
- all finalized collections are tuples, and every domain type is frozen.

No wall-clock `generated_at` participates in dataset identity.

## 12. Verification

- `ruff check .` — all checks passed
- `pytest -q tests/historical_evaluation` — **192 passed** (97 A10B1 +
  95 A10B2A)
- `pytest -q tests/test_historical_guard_scope.py` — **14 passed**
- `pytest -q` (full engine) — **2601 passed, 151 skipped**, 0 failed
- `services/engine/app/backtest`, `services/engine/tests/backtest`,
  `services/engine/research` and `apps/web` all **byte-identical** to the
  starting SHA; no research-guard baseline moved
- A10B1's runtime (`outcomes.py`, `domain.py`) is unchanged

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

**No real historical dataset exists after D137.**

## 14. Protected research

`R2C = LOCKED / DO NOT RUN`; `Phase 12B = LOCKED / DO NOT RUN`;
`2025 MODEL PERFORMANCE = UNCONSUMED`; `2026 EXTERNAL HOLDOUT =
UNTOUCHED`. No prior research dataset, Phase 8 result, ML dataset or R2
artifact was read or consumed, and `services/engine/research/` is
byte-identical. A10B2A does not authorize predictive-model research.
