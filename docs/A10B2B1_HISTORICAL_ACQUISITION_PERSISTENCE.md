# A10B2B1 — Historical Acquisition + Persistence Foundation (D145)

**Status: `IMPLEMENTED / EXTERNAL_REVIEW_PENDING`.**

**No real historical dataset was downloaded. No real production dataset
hash exists.** Every test in this slice is offline against a deterministic
fake provider: Binance = 0, Alpha Vantage = 0, Gemini = 0, Vercel = 0. Any
hash appearing in a test is a test artifact over a handful of synthetic
candles, never the production dataset.

## 1. Why A10B2B is split

Acquiring the accepted dataset means ~1.6 M `M1` candles per symbol across
28 series and three years. Downloading that is a one-way, hours-long,
externally-rate-limited operation, and doing it *before* the code that
writes and verifies it has been reviewed would mean discovering a storage
or checkpoint defect only after the download.

So the work is two milestones:

- **A10B2B1 (this slice)** — build and prove the acquisition and
  persistence infrastructure offline.
- **A10B2B2** — the controlled real materialization run, **LOCKED** until
  A10B2B1 is externally accepted.

## 2. Frozen acquisition contract

The public entry point is deliberately unparameterized:

```python
acquire_production_dataset(provider, root, *, clock=..., sleeper=...) -> None
```

The universe (28 canonical series), the window
(`2022-01-01T00:00:00Z` inclusive to `2025-01-01T00:00:00Z` exclusive) and
the provider identity (`BINANCE_SPOT_PUBLIC_KLINES`) are frozen protocol
constants, not arguments — there is no production parameter that could
quietly acquire a different provider, window, symbol set or timeframe set.
Internal `_acquire_series` accepts an injected range so offline tests can
drive a few hours instead of three years; that is private.

Series are traversed in the existing `CANONICAL_SERIES_KEYS` order. No
second ordering policy exists.

Everything below the orchestration is the **accepted** layer, reused
unchanged: `BinanceSpotProvider`, `parse_kline_row`, `Candle`,
`validate_candle`, `binance_interval_v2`, `interval_ms_v2`, and the whole
A10B2A core. `dataset.py`, `domain.py` and `outcomes.py` are byte-identical
to D144.

## 3. Page orchestration

```
interval_ms   = interval_ms_v2(timeframe)
request_start = cursor
request_end   = min(cursor + PAGE_CANDLES * interval_ms, frozen_window_end)
```

`PAGE_CANDLES` is `BinanceSpotProvider.MAX_PAGE_SIZE` (1000), so one
orchestration call spans at most one page worth of expected intervals —
a three-year `M1` series is ~1.6k bounded requests, never one impossible
one. Requests are half-open and contiguous: each begins exactly where the
previous ended.

**Cursor rule.** A non-empty page advances to
`last provider open_time + interval_ms`. An **empty** page advances to
`request_end` — required so a long exchange outage cannot stop acquisition
permanently before later candles exist. A cursor that fails to advance
raises rather than looping.

**Ordering.** Provider response order is not authority: each bounded page
is parsed and sorted (at most 1000 rows — never a series), and a duplicate
or backwards open time, within a page or across pages, is an error.

**Window/closed filter.** Only candles with
`FROZEN_WINDOW_START <= open_time < FROZEN_WINDOW_END`,
`close_time < FROZEN_WINDOW_END` and `is_closed` reach persistence. A
provider boundary row outside the dataset is dropped, never clipped.
**Gaps stay gaps** — nothing is filled, interpolated or synthesized, and
the accepted A10B2A scanner remains the sole owner of leading, interior
and trailing gap semantics.

**`fetched_at`.** One UTC value is captured per successful page through an
injected clock and shared by that page's candles. It is persisted
faithfully and, as already accepted, excluded from the dataset hash — so
re-acquisition yields the same identity.

**Retries.** Only `ProviderRateLimited` and `MarketDataUnavailable` are
transient: `MAX_ATTEMPTS = 4` with delays `1s, 2s, 4s` through an injected
sleeper. `MarketDataInvalid`, dataset-validation failures and programming
errors are never retried — re-requesting data that is wrong just fetches it
again. Exhaustion raises `HistoricalAcquisitionError` with the original
cause attached, and leaves the checkpoint where it was.

Acquisition is sequential and deterministic. No threads, no async fan-out,
no parallel symbols: correctness and restartability first.

## 4. Persistence layout

```
<root>/
  snapshot.json
  series/<SYMBOL>/<TIMEFRAME>/
      candles.ndjson.partial     # in progress
      candles.ndjson             # published on completion
      state.json                 # checkpoint
  manifest.json                  # audit sidecar, written after verification
```

`snapshot.json` is operational metadata, **not** the manifest. It records
the storage format version, dataset version, provider identity, window and
the exact 28 series keys; resuming into a snapshot that differs in any of
them fails rather than silently migrating.

**NDJSON record.** One candle per LF-terminated JSON line, carrying every
field explicitly: `provider`, `market`, `symbol`, `timeframe`, `open_time`,
`close_time`, `open`, `high`, `low`, `close`, `volume`, `quote_volume`,
`trade_count`, `is_closed`, `fetched_at`. Timestamps use the accepted
canonical A10 UTC representation; decimals are strings written with `str()`
— the accepted model's own JSON serializer — so the exact value *and* its
exponent survive. No floats, no pickle, no lossy numbers.

The decoder rejects invalid JSON, a wrong record shape (missing or unknown
fields), non-canonical timestamps, non-string or non-finite decimals,
bool-as-int `trade_count`, a non-boolean `is_closed`, a foreign
provider/market, and a record whose symbol/timeframe disagrees with the
series it was read from. Decoding is a storage check only — every candle
still goes through `validate_candle` and the A10B2A scanner afterwards.

**Persistence bytes are not dataset identity.** The authoritative identity
is the existing A10B2A canonical hash, and a storage-level difference that
does not change candle semantics cannot move it.

## 5. Checkpoint and crash recovery

`state.json` carries `storage_format_version`, `symbol`, `timeframe`,
`status` (`IN_PROGRESS` / `COMPLETE`), `next_request_start_ms`,
`committed_byte_offset`, `committed_candle_count` and `last_open_time`. It
deliberately carries **no dataset hash**: a checkpoint says where writing
stopped, never what the data means.

**Commit order, per page** — this is the load-bearing part:

1. append the new candle lines to `candles.ndjson.partial`;
2. flush;
3. **fsync the candle file**;
4. read the new committed offset from the file itself;
5. write the new checkpoint to a temporary sibling;
6. flush and fsync it;
7. `os.replace` it over `state.json`.

The checkpoint therefore never leads the durable bytes. A crash before
step 7 leaves an uncommitted tail, not a lost commit.

**Resume.** `partial_size < committed_offset` is unrecoverable corruption
and fails. `partial_size > committed_offset` is a crash tail: the file is
truncated back to the committed offset before appending, so the page is
refetched rather than double-counted. Re-running is idempotent at the
page-commit boundary.

**Completion.** `candles.ndjson.partial` is atomically renamed to
`candles.ndjson`, then the checkpoint becomes `COMPLETE`. One narrow
recovery covers a crash in between: `IN_PROGRESS`, cursor at or past the
window end, final file present at exactly the committed size, no partial
file — the `COMPLETE` transition finishes without refetching. No broader
guesswork. A `COMPLETE` series is never fetched again, which is what makes
a 28-series run resumable.

## 6. Two-pass persisted verification

`verify_persisted_dataset(root)` is the only way a manifest comes into
existence:

- **Pass 1** — for each of the 28 series in canonical order,
  `iter_persisted_series(...)` streams into the accepted `scan_series(...)`,
  retaining `DatasetSeriesScan` metadata only.
- **Pass 2** — a `HistoricalDatasetHasher` is built from those scans, then
  every series is **re-read from disk** and fed through
  `begin_series` / `add_candle` / `end_series`, followed by `finalize()`
  and `finalize_manifest(hasher)`.

The only trusted result is the in-memory `HistoricalDatasetManifest`, which
by the accepted D139 trust boundary can only exist with the seal minted by
that successful pass-2 run.

## 7. The manifest sidecar is not the trust boundary

`manifest.json` is written after verification as audit/readability
metadata. It carries the dataset version, provider, window, hash,
summaries, gaps and segments — and **deliberately not the pass-two seal.**
There is no API that reconstructs a trusted manifest from it.

On every later verification the candles are re-read through both passes,
and an existing sidecar is compared against what was just derived; any
mismatch fails. The sidecar can report evidence. It cannot create it.

## 8. Bounded memory

No production path materializes a series — no `list`, `tuple` or `sorted`
over a whole series anywhere. Writes hold one bounded page (≤ 1000 rows);
`iter_persisted_series` is a generator yielding one candle at a time; both
verification passes stream from disk. The only retained collections are the
small gap/segment/scan metadata the accepted core already defines.

## 9. Claim boundaries

After D145 it remains true that no real historical dataset has been
downloaded, no real production dataset hash exists, historical replay has
not run, and no win rate, Signal Coverage, profitability, forward-observed
evidence or global "VSignal accuracy" number exists.
