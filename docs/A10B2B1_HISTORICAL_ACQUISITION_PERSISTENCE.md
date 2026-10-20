# A10B2B1 — Historical Acquisition + Persistence Foundation (D145 → D146, accepted D147)

**Status: `DONE / ACCEPTED` (D147).**

The lineage — **D145** implementation, **D146** external-review hardening
(which closed the two P1 findings; see §10) — is accepted as one reviewed
unit. **Final external review: PASS, P0 = 0 · P1 = 0 · P2 = 0.** Accepted
head `36189f5192d1af755dad19173774e71910c9d433` with CI run `35734836978`
green on `engine` and `web`.

**Acceptance covers this infrastructure only.** It is not acceptance of a
real historical dataset, because none exists — and no live Binance
dataset verification occurred. The frozen accepted contracts and the
exact evidence behind the verdict are recorded in
`reviews/OPTION_A_A10B2B1_REVIEW_CHECKLIST.md`. *At this acceptance
(D147), A10B2B2 was `UNLOCKED / NEXT` and had not started; **D151 has
since materialized the real dataset** — see
`docs/A10B2B2_REAL_DATASET_MATERIALIZATION.md`.*

**No real historical dataset was downloaded by this slice, and no
production dataset hash existed at D147.** Every test in this slice is
offline against a deterministic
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
- **A10B2B2** — the controlled real materialization run, held **LOCKED**
  until A10B2B1 was externally accepted. That acceptance landed in D147,
  which unlocked A10B2B2. It has since run: A10B2B2A was accepted in
  D150 and **D151 materialized the real dataset**, now
  `REAL DATASET MATERIALIZED / EXTERNAL_REVIEW_PENDING` — see
  `docs/A10B2B2_REAL_DATASET_MATERIALIZATION.md`.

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

**Window/closed filter, then validation.** Only candles with
`FROZEN_WINDOW_START <= open_time < FROZEN_WINDOW_END`,
`close_time < FROZEN_WINDOW_END` and `is_closed` reach persistence. A
provider boundary row outside the dataset is dropped, never clipped.
Every retained candle then passes the accepted, unmodified
`app.market_data.validation.validate_candle` **before** it can be part of
a durably committed page (D146 P1-2), so an impossible OHLC row or a
negative volume can never move the checkpoint. A validation failure is not
transient and is never retried.

This is deliberately the **per-candle** validator, not the whole-page
`validate_sequence`: the latter treats a missing interval as an error,
and historical gaps are legal evidence owned by the A10B2A scanner. The
split stays: `validate_candle` for individual integrity before commit,
acquisition for bounded ordering and duplicate protection, the A10B2A
scanner for grid, gaps and segments, and pass 2 for final re-validation
and topology reconciliation. None of it is forked.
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
recovery covers a crash in between: `IN_PROGRESS`, cursor **exactly** at
the window end, final file present at exactly the committed size, no
partial file — the `COMPLETE` transition finishes without refetching. No
broader guesswork. A `COMPLETE` series is never fetched again, which is
what makes a 28-series run resumable — but only after it proves itself,
per §5b.

### 5b. What `COMPLETE` has to prove (D146 P1-1)

`status == COMPLETE` is not evidence of completion. Because the accepted
dataset allows genuine leading, interior and trailing gaps, **a series
abandoned halfway looks exactly like a series whose market simply had no
candles** — unless completion also proves the traversal reached the end of
the window and that the file on disk is the one the checkpoint describes.

`validate_complete_storage_state` enforces the cheap half:

- `status == COMPLETE`;
- `next_request_start_ms` **exactly** equals the window end in
  milliseconds — not `>=`, and not any earlier cursor. Short of the end
  means the rest of the window was never requested; past it means the
  checkpoint describes a window this dataset does not have;
- `candles.ndjson` exists and `candles.ndjson.partial` does not;
- the final file's byte size equals `committed_byte_offset`;
- a non-empty series records a `last_open_time`, an empty one records
  `null`.

`reconcile_complete_state_with_scan` enforces the other half, after pass 1
has actually read the candles:

- `scan.summary.candle_count == state.committed_candle_count`;
- `state.last_open_time == canonical_timestamp(scan.summary.last_open_time)`.

Both helpers are shared: acquisition calls the storage half before reusing
a `COMPLETE` series, and the verifier calls both for all 28 series before
pass 2 may begin. There is one completion definition, not two slightly
different ones. **Neither layer excuses the other** — a plausible
checkpoint over a truncated file and a valid file under an impossible
checkpoint are both rejected.

A broken `COMPLETE` series fails loudly. It is never refetched
automatically, never silently repaired, and never reinterpreted as a
market gap. `last_open_time` is parsed through the canonical timestamp
parser, so a malformed value raises `PersistedDatasetError` rather than a
raw `ValueError`, with no silent timezone normalization.

## 6. Two-pass persisted verification

`verify_persisted_dataset(root)` is the only way a manifest comes into
existence:

- **Pass 1** — for each of the 28 series in canonical order: the snapshot
  is checked, the checkpoint must be a valid `COMPLETE` checkpoint with an
  exact frozen-end cursor and matching file metadata (§5b), then
  `iter_persisted_series(...)` streams into the accepted `scan_series(...)`,
  and the derived summary is reconciled against the checkpoint's committed
  count and last open time. Only `DatasetSeriesScan` metadata is retained.
  **All 28 must satisfy every one of those conditions before pass 2
  begins** — an impossible checkpoint never reaches the hasher.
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

## 10. D146 external-review hardening

External review of D145 returned **P0 = 0, P1 = 2, P2 = 0**. Both closed:

| Finding | Closure |
| --- | --- |
| **P1-1** — the `COMPLETE` checkpoint/storage state was not bound to end-of-window coverage or to the persisted file's metadata, so a prematurely completed or truncated series could be sealed into a production manifest while looking like a legitimate market gap | one shared completion definition (§5b): exact frozen-end cursor, file presence and size, and post-pass-1 reconciliation of candle count and last open time — enforced by both acquisition and the verifier |
| **P1-2** — the accepted per-candle validation was not applied before a durable page commit, so a parseable but invalid candle could be persisted and advance the checkpoint | `validate_candle` runs, unmodified, on every retained candle before `append_page`; the failure is not retried and the checkpoint does not move |

The D145 integration fixture was also corrected rather than kept: it had
written `COMPLETE` states whose cursor sat at the frozen window **start**,
which is an impossible production completion. It now uses the exact frozen
window end, with one observed candle and a genuine multi-million-bar
trailing gap — which is precisely the distinction P1-1 makes enforceable:
*a market gap is not the same as a traversal that never happened*.

Unchanged: the accepted dataset core (`dataset.py`, `domain.py`,
`outcomes.py` are byte-identical), `historical-dataset-v0.1`, the frozen
window, the 28-series universe, the provider identity, the canonical hash
bytes, gap and segment semantics, the manifest seal, and A10B1 outcome
semantics.

## 11. Claim boundaries

As of D145 — the state this slice documents — no real historical dataset
had been downloaded and no real production dataset hash existed. **D151
has since materialized the production dataset** (28/28 series, 8,342,336
candles, hash
`ff6c2b59af56f795953eeaf245a0f93dcdf8a6734e8fc9354163a2cb11706df7`), so
that part is no longer current. What this slice never claimed is historical
replay output. A10B5 has since produced it -- the production replay is
`COMPLETE / ACCEPTED` over 2,886 / 2,886 execution units, so historical
TP-vs-SL, Resolution and Signal Coverage figures now exist per target
policy (see `docs/A10B5_PRODUCTION_RESULTS.md`). What still does not exist,
and is not derivable from that evidence, is any win rate, PnL, Sharpe,
expectancy, profit factor, profitability, forward-observed evidence or
global "VSignal accuracy" number.
