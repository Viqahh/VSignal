# A10B2B1 — Historical Acquisition + Persistence Review Checklist (D145 → D146 → D147)

**Status: `DONE / ACCEPTED` (D147).**

**Final external review: PASS · P0 = 0 · P1 = 0 · P2 = 0.**

*At this acceptance (D147), A10B2B2 was `UNLOCKED / NEXT` and had not
started. **D151 has since materialized the real dataset** — see
`reviews/OPTION_A_A10B2B2B_MATERIALIZATION_REVIEW_CHECKLIST.md`.*

D145 and D146 were implementation and hardening submissions, not
acceptance; until D147 this slice was `EXTERNAL_REVIEW_HARDENED /
REVIEW_PENDING` with its final acceptance gate deliberately unchecked and
A10B2B2 locked. **D147 completed that gate.** Those earlier states are
history, recorded below and not erased — what follows the "Final
acceptance gate — COMPLETE (D147)" heading is the current state.

Acceptance covers **the acquisition and persistence infrastructure only**.
It was not acceptance of a real historical dataset, because at D147 none
existed: no production dataset had been downloaded, no production hash
existed, and **no live Binance dataset verification occurred** — every
test in this lineage ran offline against a deterministic fake provider.
(**D151 has since materialized the production dataset**; that is D151
evidence, not part of this acceptance.)

Accepted head `36189f5192d1af755dad19173774e71910c9d433` (D146), with CI
run `35734836978` `completed`/`success` on both `engine` and `web` for
exactly that SHA as the acceptance gate.

Reference: `docs/A10B2B1_HISTORICAL_ACQUISITION_PERSISTENCE.md`.

## External review of D145 — verdict

**P0 = 0 · P1 = 2 · P2 = 0**

- [x] **P1-1 CLOSED** *(D146)* — a `COMPLETE` checkpoint was treated as
      completion if the final file merely existed, and the verifier
      checked only `status == COMPLETE`. Because the accepted dataset
      allows genuine gaps, a prematurely completed or truncated series was
      indistinguishable from a market with no candles. Completion now has
      one shared definition: exact frozen-end cursor (`==`, never `>=`),
      final file present with no leftover partial, file size equal to the
      committed offset, coherent `last_open_time`, and — after pass 1 has
      actually read the stream — reconciliation of candle count and last
      open time. Acquisition validates it before reusing a series; the
      verifier validates all 28 before pass 2 may begin.
- [x] **P1-2 CLOSED** *(D146)* — the accepted `validate_candle` now runs,
      unmodified, on every retained candle before `append_page` can
      advance a durable checkpoint. The failure is not retried and the
      checkpoint does not move. Deliberately per-candle: the whole-page
      `validate_sequence` would reject the legitimate gaps the A10B2A
      scanner owns.
- [x] The D145 integration fixture, which wrote `COMPLETE` states with a
      cursor at the frozen window **start**, was corrected rather than
      preserved — the production verifier was not weakened to keep it
      passing.

*Claimed by the author at the time; both were independently confirmed
closed by the final external review (D147).*

### External review of the D146 fixes — CONFIRMED

- [x] `validate_complete_storage_state` and
      `reconcile_complete_state_with_scan` are one shared definition, not
      two slightly different checks in acquisition and verification.
- [x] The end-cursor rule is exact equality in **both** the COMPLETE path
      and the narrow completion-crash recovery, and a cursor past the end
      is treated as corruption rather than normalized down.
- [x] A broken `COMPLETE` series fails loudly and is never refetched,
      repaired, or reinterpreted as a market gap.
- [x] The verifier establishes all 28 series' checkpoint and stream
      agreement **before** constructing the hasher, and pass 2 retains its
      full semantic authority.
- [x] The corrected fixture is a plausible completion, and the one-candle
      series with a multi-million-bar trailing gap is genuinely
      distinguishable from a premature completion.
- [x] `validate_candle` is the accepted validator, unmodified, applied
      before any durable commit — and `validate_sequence` is *not* used in
      a way that would reject legitimate gaps.
- [x] `last_open_time` parses through the canonical timestamp parser,
      raising `PersistedDatasetError` with no silent timezone
      normalization.

## D145 submission — author-completed

- [x] Hard start gate verified: clean tree, HEAD exactly
      `d3b25ef3c444b20de76b6e4eedebc24d75a989be`, CI run `35728812575`
      `completed`/`success` on both `engine` and `web`.
- [x] **No real dataset downloaded.** Binance = 0, Alpha Vantage = 0,
      Gemini = 0, Vercel = 0. Every test is offline against a
      deterministic fake provider with an injected clock and sleeper.
- [x] No replay, no metrics, no win rate, no Signal Coverage, and no real
      production dataset hash was produced.
- [x] Two focused sibling modules only — `acquisition.py` and
      `persistence.py`. No `replay.py`, `opportunities.py`,
      `aggregation.py` or `report.py`; no CLI; no new dependency.
- [x] `ruff check .` passed; `tests/historical_evaluation` **392
      passed**; `test_historical_guard_scope` **14 passed**; full engine
      **2801 passed / 151 skipped / 0 failed**.
- [x] `dataset.py`, `domain.py` and `outcomes.py` are **byte-identical**
      to D144; `market_data/`, `trading_modes/`, `backtest/`,
      `tests/backtest/`, `research/` and `apps/web/` unchanged; Phase 7
      tree hash still `b08270aa6203264b0e1769783652437ab3fc01e4`.
- [x] Sequential and deterministic: no threads, async fan-out or
      multiprocessing.
- [x] Four deliberate breakages confirmed the D145 highest-risk tests bite,
      and were restored before commit.
- [x] *(D146)* Four further breakages confirmed the new tests bite —
      removing the exact end-cursor check (3 failures), the COMPLETE
      final-size reconciliation (2), the pass-1 count reconciliation (1),
      and the pre-commit `validate_candle` (3) — all restored.
- [x] *(D146)* `ruff check .` clean; `tests/historical_evaluation`
      **414 passed**; `test_historical_guard_scope` **14 passed**; full
      engine **2823 passed / 151 skipped / 0 failed**. `errors.py` was not
      touched: the existing errors were precise enough.

## External review of the D145 implementation — CONFIRMED

### Frozen acquisition contract
- [x] `acquire_production_dataset` genuinely cannot be pointed at another
      provider, window, symbol universe or timeframe universe — check the
      signature, not just the docstring.
- [x] The 28-series traversal reuses `CANONICAL_SERIES_KEYS` order, with
      no second ordering policy.
- [x] All seven timeframes resolve through `binance_interval_v2` /
      `interval_ms_v2`; the frozen v1 map is untouched.

### Page orchestration
- [x] Request windows are half-open, contiguous, and bounded to at most
      `PAGE_CANDLES * interval_ms`.
- [x] A non-empty page advances to `last open_time + interval_ms`.
- [x] An **empty** page advances to `request_end` — confirm this is
      correct and that a long exchange gap cannot end a series early.
- [x] A non-advancing cursor fails loudly; no loop can run forever.
- [x] Provider response order is not treated as authority, and the
      bounded per-page sort never becomes a series-wide sort.
- [x] Duplicate and backwards open times are rejected within and across
      pages.
- [x] Out-of-window, window-end-crossing and unclosed candles never reach
      persistence, and nothing is clipped or invented.
- [x] Gaps remain gaps; acquisition does not reimplement gap semantics.

### `fetched_at` and retries
- [x] One injected-clock UTC value per page, timezone-aware with zero
      offset, persisted faithfully and excluded from the hash.
- [x] Only `ProviderRateLimited` and `MarketDataUnavailable` are retried,
      bounded at `MAX_ATTEMPTS = 4` with `1s/2s/4s`.
- [x] `MarketDataInvalid`, dataset-validation failures and programming
      errors are never retried.
- [x] Exhaustion raises `HistoricalAcquisitionError` preserving the cause
      and leaves the checkpoint unmoved.

### Storage format
- [x] The NDJSON record carries every `Candle` field explicitly, with
      canonical timestamps and lossless decimal strings.
- [x] Decoding rejects invalid JSON, wrong record shape, non-canonical
      timestamps, invalid/non-finite decimals, bool-as-int `trade_count`,
      non-boolean `is_closed`, foreign provider/market, and a
      symbol/timeframe mismatch.
- [x] Decoding is confirmed **not** to substitute for dataset validation —
      candles still pass through `validate_candle` and the scanner.
- [x] `snapshot.json` rejects an incompatible storage format, dataset
      version, provider, window or universe rather than migrating.

### Durability and recovery
- [x] Candle bytes are flushed and fsynced **before** the checkpoint that
      describes them is atomically replaced, and the committed offset is
      read from the file rather than assumed.
- [x] `partial_size < committed_offset` is treated as corruption.
- [x] `partial_size > committed_offset` is truncated to the committed
      offset, so a crashed page is refetched and never double-counted.
- [x] Re-running is idempotent at the page-commit boundary.
- [x] The completion recovery case is exactly the narrow one specified,
      with no broader guesswork.
- [x] A `COMPLETE` series is never refetched.
- [x] The checkpoint carries no dataset hash.

### Two-pass verification and the sidecar
- [x] Pass 1 retains only `DatasetSeriesScan` metadata.
- [x] Pass 2 genuinely re-reads every candle from disk rather than reusing
      anything pass 1 held.
- [x] A `HistoricalDatasetManifest` can only arise from the sealed
      `finalize_manifest(hasher)` path.
- [x] `manifest.json` carries no seal, and no API reconstructs a trusted
      manifest from it.
- [x] An existing sidecar is compared against freshly verified evidence,
      and any mismatch fails.

### Bounded memory
- [x] No production path materializes a series — confirm from the code,
      not only from the regressions. *(Evidence: code review plus the
      bounded-memory regressions; no production-scale run was executed,
      since no real dataset exists.)*
- [x] Both passes stream; only bounded pages and small metadata
      collections are held.

### Scope
- [x] Zero intentional change to the accepted A10B2A core, market-data,
      trading-modes, Phase 7, research or web surfaces.
- [x] No protected research artifact was read, and no research path is an
      acquisition source.
- [x] Tests verify behaviour, and the §34 bite evidence is genuine.

## Final acceptance gate — COMPLETE (D147)

Independent source review of the D145 + D146 lineage returned **PASS**,
**P0 = 0 · P1 = 0 · P2 = 0**. No further hardening is required.

- [x] *(external review)* Independent read of the acquisition and
      persistence layers against the accepted A10 design.
- [x] *(external review)* Independent confirmation of the durability
      ordering and the crash/resume recovery cases.
- [x] *(external review)* Independent confirmation of bounded memory and
      of the manifest trust boundary.
- [x] *(external review)* **Final result: PASS — P0 = 0, P1 = 0, P2 = 0.**
- [x] *(product owner)* **A10B2B1 = `DONE / ACCEPTED`**, and **A10B2B2
      (real dataset materialization) is now `UNLOCKED / NEXT`** — not
      started.

### Evidence, stated precisely

- Every test in D145 and D146 ran **offline** against a deterministic fake
  provider with an injected clock and sleeper. Binance = 0, Alpha
  Vantage = 0, Gemini = 0, Vercel = 0 across the whole lineage.
- **No live Binance dataset verification occurred**, and none is claimed.
  Any hash produced by these tests covers a handful of synthetic candles
  and is a test artifact, never production evidence.
- Eight deliberate breakages (four in D145, four in D146) were introduced
  and reverted to demonstrate the highest-risk regressions genuinely bite.

## Frozen accepted contracts

**Dataset identity** — `historical-dataset-v0.1`; window
`2022-01-01T00:00:00Z` inclusive to `2025-01-01T00:00:00Z` exclusive;
`BTCUSDT`/`ETHUSDT`/`BNBUSDT`/`SOLUSDT` × `M1`/`M5`/`M15`/`M30`/`H1`/
`H4`/`D1` = 28 canonical series; provider identity
`BINANCE_SPOT_PUBLIC_KLINES`; candle identity `BINANCE`/`CRYPTO`.

**Acquisition** — canonical series order; deterministic bounded half-open
requests of at most `MAX_PAGE_SIZE` expected intervals; a non-empty
response advances from the last provider open plus one interval, an empty
one to `request_end`; no candle fabrication and no gap repair; bounded
transient retry only; sequential; restartable at durable page commits;
bounded memory throughout.

**Completion trust boundary** — a `COMPLETE` production series requires
`status == COMPLETE`, `next_request_start_ms` exactly equal to the window
end, `candles.ndjson` present, no `candles.ndjson.partial`, file size
equal to `committed_byte_offset`, a canonical `last_open_time` when
non-empty and `null` when empty; and after pass 1,
`scan.summary.candle_count == committed_candle_count` with the
checkpoint's `last_open_time` equal to the stream-derived value. All 28
must satisfy this before pass 2 constructs the hasher. This is
**operational completion evidence** and does not replace A10B2A pass-1 /
pass-2 dataset validation.

**Crash and resume** — the checkpoint never leads durable candle bytes;
bytes after `committed_byte_offset` are an uncommitted crash tail and are
truncated before resume; bytes missing below it are corruption; a
completed series is reused only after completion-state validation; a
broken `COMPLETE` series is never silently refetched or repaired; the
narrow completion-crash recovery requires `IN_PROGRESS`, an exact end
cursor, the final file present, no partial file, and a size equal to the
committed offset; a cursor past the window end is corruption, not
something to normalize.

**Pre-commit validation** — every retained candle passes the accepted,
unmodified `app.market_data.validation.validate_candle` before any
durable append or checkpoint advance. A validation failure is not a
transient provider fault, is not retried, and moves none of
`committed_byte_offset`, `committed_candle_count` or
`next_request_start_ms`. `validate_sequence` is deliberately **not** used
at page commit; gap and segment semantics remain exclusively owned by the
accepted A10B2A scanner and topology logic.

**Persistence** — `snapshot.json`, `series/<symbol>/<timeframe>/`
(`candles.ndjson.partial`, `candles.ndjson`, `state.json`) and
`manifest.json`. NDJSON preserves every field needed to reconstruct the
accepted candle. **Persistence bytes are operational storage only and are
not dataset identity.** The authoritative production identity remains the
A10B2A canonical SHA-256, produced only by persisted candle streams →
pass-1 scan → sealed pass-2 hasher → `finalize()` →
`finalize_manifest()`.

**Manifest sidecar** — `manifest.json` is audit/readability metadata. It
neither contains nor reconstructs the private pass-two seal, and can never
create trusted `HistoricalDatasetManifest` evidence. Future verification
re-reads the candle files through both passes, and an existing sidecar
must agree with freshly verified evidence or fail.
