# A10B2B1 — Historical Acquisition + Persistence Review Checklist (D145)

**D145 is an implementation submission, NOT acceptance.** A10B2B1 is
`IMPLEMENTED / EXTERNAL_REVIEW_PENDING`. The final acceptance gate at the
end is deliberately left unchecked, and **A10B2B2 (real dataset
materialization) stays LOCKED until it is checked.**

Reference: `docs/A10B2B1_HISTORICAL_ACQUISITION_PERSISTENCE.md`.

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
- [x] Four deliberate breakages confirmed the highest-risk tests bite
      (see §34 below), and were restored before commit.

## Required external review

### Frozen acquisition contract
- [ ] `acquire_production_dataset` genuinely cannot be pointed at another
      provider, window, symbol universe or timeframe universe — check the
      signature, not just the docstring.
- [ ] The 28-series traversal reuses `CANONICAL_SERIES_KEYS` order, with
      no second ordering policy.
- [ ] All seven timeframes resolve through `binance_interval_v2` /
      `interval_ms_v2`; the frozen v1 map is untouched.

### Page orchestration
- [ ] Request windows are half-open, contiguous, and bounded to at most
      `PAGE_CANDLES * interval_ms`.
- [ ] A non-empty page advances to `last open_time + interval_ms`.
- [ ] An **empty** page advances to `request_end` — confirm this is
      correct and that a long exchange gap cannot end a series early.
- [ ] A non-advancing cursor fails loudly; no loop can run forever.
- [ ] Provider response order is not treated as authority, and the
      bounded per-page sort never becomes a series-wide sort.
- [ ] Duplicate and backwards open times are rejected within and across
      pages.
- [ ] Out-of-window, window-end-crossing and unclosed candles never reach
      persistence, and nothing is clipped or invented.
- [ ] Gaps remain gaps; acquisition does not reimplement gap semantics.

### `fetched_at` and retries
- [ ] One injected-clock UTC value per page, timezone-aware with zero
      offset, persisted faithfully and excluded from the hash.
- [ ] Only `ProviderRateLimited` and `MarketDataUnavailable` are retried,
      bounded at `MAX_ATTEMPTS = 4` with `1s/2s/4s`.
- [ ] `MarketDataInvalid`, dataset-validation failures and programming
      errors are never retried.
- [ ] Exhaustion raises `HistoricalAcquisitionError` preserving the cause
      and leaves the checkpoint unmoved.

### Storage format
- [ ] The NDJSON record carries every `Candle` field explicitly, with
      canonical timestamps and lossless decimal strings.
- [ ] Decoding rejects invalid JSON, wrong record shape, non-canonical
      timestamps, invalid/non-finite decimals, bool-as-int `trade_count`,
      non-boolean `is_closed`, foreign provider/market, and a
      symbol/timeframe mismatch.
- [ ] Decoding is confirmed **not** to substitute for dataset validation —
      candles still pass through `validate_candle` and the scanner.
- [ ] `snapshot.json` rejects an incompatible storage format, dataset
      version, provider, window or universe rather than migrating.

### Durability and recovery
- [ ] Candle bytes are flushed and fsynced **before** the checkpoint that
      describes them is atomically replaced, and the committed offset is
      read from the file rather than assumed.
- [ ] `partial_size < committed_offset` is treated as corruption.
- [ ] `partial_size > committed_offset` is truncated to the committed
      offset, so a crashed page is refetched and never double-counted.
- [ ] Re-running is idempotent at the page-commit boundary.
- [ ] The completion recovery case is exactly the narrow one specified,
      with no broader guesswork.
- [ ] A `COMPLETE` series is never refetched.
- [ ] The checkpoint carries no dataset hash.

### Two-pass verification and the sidecar
- [ ] Pass 1 retains only `DatasetSeriesScan` metadata.
- [ ] Pass 2 genuinely re-reads every candle from disk rather than reusing
      anything pass 1 held.
- [ ] A `HistoricalDatasetManifest` can only arise from the sealed
      `finalize_manifest(hasher)` path.
- [ ] `manifest.json` carries no seal, and no API reconstructs a trusted
      manifest from it.
- [ ] An existing sidecar is compared against freshly verified evidence,
      and any mismatch fails.

### Bounded memory
- [ ] No production path materializes a series — confirm from the code,
      not only from the regressions.
- [ ] Both passes stream; only bounded pages and small metadata
      collections are held.

### Scope
- [ ] Zero intentional change to the accepted A10B2A core, market-data,
      trading-modes, Phase 7, research or web surfaces.
- [ ] No protected research artifact was read, and no research path is an
      acquisition source.
- [ ] Tests verify behaviour, and the §34 bite evidence is genuine.

## Final acceptance gate — do NOT check until a genuine external review
## of this implementation has been performed

- [ ] *(external review)* Independent read of the acquisition and
      persistence layers against the accepted A10 design.
- [ ] *(external review)* Independent confirmation of the durability
      ordering and the crash/resume recovery cases.
- [ ] *(external review)* Independent confirmation of bounded memory and
      of the manifest trust boundary.
- [ ] *(external review)* Final PASS/FAIL with P0/P1/P2 counts.
- [ ] *(external review)* A10B2B1 may then be marked `DONE / ACCEPTED`,
      and **only then may A10B2B2 (real dataset materialization) be
      unlocked.**
