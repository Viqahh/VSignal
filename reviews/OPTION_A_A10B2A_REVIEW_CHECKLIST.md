# A10B2A — Historical Dataset Core Review Checklist (D137, hardened D138)

**Neither D137 nor D138 is acceptance.** A10B2A is
`EXTERNAL_REVIEW_HARDENED / REVIEW_PENDING`. The final acceptance boxes
at the end are deliberately left unchecked — the final reviewer must
independently verify the D138 fixes.

## External review of D137 — verdict

**P0 = 0 · P1 = 2 · P2 = 0**

- [x] **P1-1 CLOSED** *(D138)* — a finalized manifest must actually be
      final. `dataset_hash` is required; `finalize_manifest` is
      unparameterized over the frozen window/provider/28-series universe;
      `build_synthetic_manifest` is the separate, clearly named
      test/tooling path; every dataset type reconciles its own metadata
      relationally; the finalizer enforces window-relative coverage.
- [x] **P1-2 CLOSED** *(D138)* — pass 2 validates the actual hashed
      stream. Every pass-2 candle is re-validated in full, and
      `end_series()` reconciles the derived segment *and* gap topology
      against pass 1. Both passes drive the single shared
      `_SeriesTopologyTracker`, so they cannot drift.

*Closure claimed by the author; both require independent confirmation
below.*

## D138 hardening submission — author-completed

- [x] Hard start gate verified: clean tree, HEAD exactly
      `af3c21b0bcc73c234c76b43a3523abd7ff7a8991`, CI run `35709787878`
      `completed`/`success` on both `engine` and `web`.
- [x] Narrow correctness hardening only — the accepted protocol was not
      redesigned: no version bump, no new divergence, no change to the
      canonical hash bytes or the hashed field set.
- [x] `ruff check .` passed; `tests/historical_evaluation` **272
      passed**; `test_historical_guard_scope` **14 passed**; full engine
      **2681 passed / 151 skipped / 0 failed**.
- [x] P1-2 was **not** solved by buffering pass 1; no candle collection
      is retained by either pass.
- [x] Binance = 0, Alpha Vantage = 0, Gemini = 0, Vercel = 0. All tests
      offline and synthetic.
- [x] `app/backtest`, `tests/backtest`, `research/` and `apps/web`
      byte-identical to `af3c21b`; Phase 7 tree hash unchanged; A10B1
      runtime unchanged.

### Required external review of the D138 fixes

- [ ] `dataset_hash` cannot be omitted, and no hashless object can call
      itself a finalized manifest.
- [ ] `finalize_manifest` genuinely cannot be pointed at a non-frozen
      window or a foreign provider, and `build_synthetic_manifest` can
      never be mistaken for it at a call site.
- [ ] The relational invariants on `DatasetSeriesScan` are complete —
      segment ownership, indices, counts, ordering, non-overlap, boundary
      agreement, and gap topology.
- [ ] Window-relative coverage (`candles + missing == window bars`) is
      the right finalizer-level check and is correctly derived.
- [ ] Pass-2 candle re-validation is genuinely identical to pass 1, and
      the shared `_SeriesTopologyTracker` is a real single implementation
      rather than two that happen to agree.
- [ ] The pass-1/pass-2 topology comparison would reject the §12
      counterexample and anything like it.
- [ ] Bounded memory is preserved under the new pass-2 validation —
      confirm from the code, not only from the regression.
- [ ] The §11 and §12 regressions construct genuinely malformed metadata
      and streams, and are not happy-path assertions.
- [ ] Letting candle-level violations keep their precise accepted error
      type, with `DatasetHashStreamError` reserved for stream-shape and
      topology mismatches, is the right error contract.

## D137 submission — author-completed

Reference: `docs/A10B2A_HISTORICAL_DATASET_CORE.md` and the accepted
`docs/A10_HISTORICAL_SIGNAL_EVALUATION_V2_DESIGN.md` §6-§7.

## D137 submission — author-completed

- [x] Hard start gate verified: clean tree, HEAD exactly
      `596e44d4441533acecf2e2c29963a59f979f1f69`, CI run `35707264756`
      `completed`/`success` on both `engine` and `web`.
- [x] Implementation only — the accepted dataset protocol was
      implemented, not redesigned.
- [x] `ruff check .` passed; `tests/historical_evaluation` **192
      passed**; `test_historical_guard_scope` **14 passed**; full engine
      **2601 passed / 151 skipped / 0 failed**.
- [x] Binance = 0, Alpha Vantage = 0, Gemini = 0, Vercel = 0. All tests
      offline and synthetic.
- [x] No historical dataset downloaded; no historical performance result
      generated; no real dataset exists.
- [x] `app/backtest`, `tests/backtest`, `research/` and `apps/web`
      byte-identical to the starting SHA; no guard baseline moved.

## Required external review

### Frozen universe / window / provider identity
- [ ] `FROZEN_WINDOW_START`/`END` are exactly `2022-01-01Z` inclusive to
      `2025-01-01Z` exclusive.
- [ ] Symbols and timeframes are exactly the accepted four and seven; no
      cross-asset symbol leaked in.
- [ ] `DATASET_PROVIDER_IDENTITY == "BINANCE_SPOT_PUBLIC_KLINES"`, while
      candles keep canonical `BINANCE`/`CRYPTO`, and both are enforced.
- [ ] The documented canonical series order (symbol alphabetical, then
      timeframe by ascending interval) is correct and deterministic.
- [ ] `TIMEFRAME_SECONDS_V2` is used; the frozen v1 map is not.

### Streaming scanner is truly bounded-memory
- [ ] `scan_series()` consumes a one-pass `Iterable[Candle]` and holds
      only O(1) state plus metadata.
- [ ] The `SinglePassStream` regression genuinely proves single-pass
      consumption (no `len`, no indexing, no re-iteration).
- [ ] The AST guard is strong enough, and correctly permits `len()` on
      the small gap/segment metadata lists while forbidding it on the
      candle stream.
- [ ] Order is verified, never repaired.

### Accepted market-data validation is reused
- [ ] `validate_candle`/`validate_sequence` are imported unmodified and
      the OHLC/volume rules are not forked into A10.
- [ ] Applying `validate_sequence` **pairwise** within a contiguous run
      is semantically identical to applying it to the whole segment, and
      is the right way to keep it authoritative under bounded memory.
- [ ] It is never applied across a gap.

### UTC / Decimal semantics
- [ ] `open_time`, `close_time` and `fetched_at` are all required to be
      timezone-aware UTC with zero offset.
- [ ] Nothing is silently normalized; no `astimezone()` shortcut exists.
- [ ] The canonical timestamp format is unambiguous, full-precision,
      locale-free and platform-independent.
- [ ] Every hashed `Decimal` goes through the accepted public
      `canonical_decimal`, so the digest is context-independent.

### Gap detection
- [ ] Leading, internal and trailing gaps are all detected, anchored to
      the frozen window rather than only to observed candle pairs.
- [ ] `missing_bar_count` is exact for single and multi-bar gaps.
- [ ] Duplicate / backwards / off-grid open times are errors.
- [ ] On-grid validation relative to `window_start` is correct.
- [ ] A gap is never an exception — it is manifest evidence.

### Contiguous segments
- [ ] Partitioning at each gap is correct, with `N` gaps yielding the
      expected observed segment count.
- [ ] A leading/trailing boundary gap does not fabricate an empty
      segment.
- [ ] Every observed candle belongs to exactly one segment; indices are
      `0..N-1` chronologically.
- [ ] Segments hold metadata only and never retain candles.

### No gap repair
- [ ] Nothing is filled, interpolated, forward-filled, synthesized, or
      sourced from another provider, anywhere.

### Complete 28-series manifest requirement
- [ ] `finalize_manifest()` rejects a missing, duplicate or wholly empty
      series; no series is silently omitted.
- [ ] *(D138)* It also rejects a series that does not cover the declared
      window, and requires `dataset_hash`.
- [ ] Collections are canonically sorted regardless of construction
      order, and all finalized state is tuples/frozen.
- [ ] Segment-count and candle-count reconciliation is enforced, segment
      ranges do not overlap, and the hash format is validated.
- [ ] No wall-clock value participates in dataset identity.

### Canonical hash bytes
- [ ] The documented byte format is unambiguous, with field boundaries
      that no canonical value can forge.
- [ ] The hash covers exactly the accepted §6.4 fields, and **only**
      `close_time`/`quote_volume`/`trade_count`/`fetched_at`/`is_closed`
      are omitted — confirm nothing else was dropped or added.
- [ ] Omitting `fetched_at` is correct, so re-acquisition yields the same
      identity.
- [ ] Determinism holds across mapping order, `decimal` context, and
      trailing-zero/signed-zero representations.
- [ ] Changing any hashed field changes the digest.

### Incremental hasher stream integrity
- [ ] Canonical 28-series ordering, no missing/duplicate/extra series.
- [ ] Exact candle counts; first/last agree with the summary; symbol and
      timeframe agree; strictly ascending open times.
- [ ] *(D138)* Full per-candle re-validation and exact segment/gap
      topology reconciliation at `end_series()`.
- [ ] `finalize()` gating and post-finalize rejection are correct.
- [ ] The hasher retains no candle collection.

### Two-pass architecture
- [ ] The two-pass design is genuinely necessary given the accepted
      header-before-candles format, and is not faked by buffering.
- [ ] The A10B2B persistence obligation is stated clearly enough to be
      actionable.

### Purity and scope
- [ ] The module performs no I/O: no provider, socket, filesystem or wall
      clock (AST regression).
- [ ] No research artifact was consumed; `research/` is byte-identical.
- [ ] No provider call; no real dataset; no historical performance
      result.
- [ ] Acquisition, pagination, persistence, replay, metrics, API, UI and
      deployment are absent.

### A10B1 unchanged
- [ ] A10B1 runtime (`outcomes.py`, `domain.py`) is unchanged and its 97
      focused tests remain green.
- [ ] **The A10B1 structural-guard narrowing is acceptable**: it was
      widened to permit only the public
      `app.backtest.canonical.canonical_decimal` (explicitly allowed by
      A10B2A scope §4) while still forbidding every other `app.backtest`
      import and now additionally rejecting private-helper access spelled
      through the module. Confirm this is a justified scope evolution and
      not a weakening.

## Final acceptance gate — do NOT check until a genuine external review
## of this implementation has been performed

- [ ] *(external review)* Independent read of the dataset core against
      accepted design §6-§7.
- [ ] *(external review)* Independent confirmation of the bounded-memory
      and determinism evidence (not merely author-asserted).
- [ ] *(external review)* Confirmation that the canonical hash byte
      format is fully specified and reproducible from the document alone.
- [ ] *(external review)* Final PASS/FAIL with P0/P1/P2 counts.
- [ ] *(external review)* A10B2A may then be marked `DONE / ACCEPTED`,
      and only then may A10B2B (acquisition + persistence) be unlocked.
