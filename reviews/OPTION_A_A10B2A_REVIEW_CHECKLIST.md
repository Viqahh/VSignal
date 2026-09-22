# A10B2A — Historical Dataset Core Review Checklist (D137 → D138 → D139, accepted D140)

**A10B2A is `DONE / ACCEPTED` (D140).** Independent external review of
the full D137 + D138 + D139 lineage is complete:

**External review = PASS · P0 = 0 · P1 = 0 · P2 = 0**

Every box below is now checked because the review was genuinely
performed, not because the boxes were tidied. The earlier findings and
their closures are preserved verbatim: the review history is part of the
evidence, and D140 does not rewrite or erase it.

Acceptance covers **the pure historical dataset protocol and core only**.
It does not mean the real dataset has been downloaded, that a real
dataset hash exists, that historical replay has run, that a win rate
exists, that profitability is demonstrated, that forward-observed
evidence exists, or that any protected research is unlocked. **No
historical dataset has been downloaded. No historical performance result
has been generated. No global "VSignal accuracy" number exists.**

Accepted head: `8d3eaf940818e9a0c4eaa25b9a253b8c837a1b50` (D139), with CI
run `35715529229` `completed`/`success` on both `engine` and `web` for
exactly that SHA as the acceptance gate.

## External review of D138 — verdict

**P0 = 0 · P1 = 2 · P2 = 0** (the D137 pass-2 finding was confirmed
CLOSED by that review)

- [x] **D139 P1-1 CLOSED** — `HistoricalDatasetManifest` is now itself
      the production trust boundary: frozen version, provider and exact
      `2022-01-01Z..2025-01-01Z` window; exactly the 28 canonical series
      in canonical order; every series non-empty; gaps and segments
      regrouped into `DatasetSeriesScan`s and re-validated; window-exact
      topology. Synthetic artifacts moved to the deliberately distinct
      `SyntheticDatasetManifest` (no `dataset_version` field, optional
      unsealed hash, not a subclass in either direction). **P1-1B**: the
      manifest is bound to a `_PassTwoSeal` minted only by a successful
      `HistoricalDatasetHasher.finalize()`, and `finalize_manifest` takes
      the hasher and nothing else — no window, provider or digest
      parameter remains.
- [x] **D139 P1-2 CLOSED** — exact segment span/count
      (`count == span/interval + 1`, on-grid boundaries), exact interior
      gap position and count (`expected_open_time == prev.last + interval`,
      `missing == separation/interval - 1`), and exact leading/trailing
      boundary structure. Aggregate coverage is demoted to a final
      cross-check that cannot substitute for any of them.

*Claimed by the author at the time; both were independently confirmed
closed by the final external review (D140).*

## D139 final hardening submission — author-completed

- [x] Hard start gate verified: clean tree, HEAD exactly
      `0b445169184108879f0369a8c88de37f7fc4d18f`, CI run `35713385824`
      `completed`/`success` on both `engine` and `web`, overall success.
- [x] Very narrow correctness hardening only: no version bump, no change
      to the canonical hash bytes or the hashed field set (the
      hash-emitting code has zero diff against D138), no new divergence.
- [x] The D138 P1-2 closure is fully preserved — shared
      `_SeriesTopologyTracker`, full candle re-validation in both passes,
      provider/market and UTC checks, `validate_candle`/`validate_sequence`
      reuse, exact pass-1/pass-2 topology comparison, bounded memory, no
      candle buffering.
- [x] `ruff check .` passed; `git diff --check` clean;
      `tests/historical_evaluation` **320 passed**;
      `test_historical_guard_scope` **14 passed**; full engine **2729
      passed / 151 skipped / 0 failed**.
- [x] Binance = 0, Alpha Vantage = 0, Gemini = 0, Vercel = 0. All tests
      offline and synthetic.
- [x] `app/backtest`, `tests/backtest`, `research/` and `apps/web`
      byte-identical to `0b44516`; Phase 7 tree hash unchanged; A10B1
      runtime unchanged.

### External review of the D139 fixes — CONFIRMED

- [x] A directly constructed `HistoricalDatasetManifest` genuinely cannot
      be anything but the accepted production dataset — check the type's
      own invariants, not the finalizer's.
- [x] The seal is a real binding: no production manifest before
      `finalize()`, none from a failed pass-2 run, no substituted digest,
      and the manifest's metadata is exactly the sealing hasher's scans.
- [x] `SyntheticDatasetManifest` cannot be mistaken for the production
      type by a reader or a type check, and carries no claim to be
      `historical-dataset-v0.1`.
- [x] The exact segment-span invariant is correct for single-bar,
      multi-bar and off-grid cases.
- [x] The exact interior-gap invariant rejects a right count at a wrong
      position, and a right position with a wrong count.
- [x] The exact leading/trailing invariants reject fabricated, missing,
      mispositioned and miscounted boundary gaps, including at the exact
      `first == window_start` and `expected_next == window_end` edges.
- [x] Aggregate coverage is genuinely a cross-check and not load-bearing
      — confirm the §12-I balanced-totals case is rejected structurally.
- [x] The regressions construct genuinely malformed metadata rather than
      asserting invariants on scanner-generated happy-path data, and no
      test hard-codes a fake digest to construct a production-final
      object.

## External review of D137 — verdict

**P0 = 0 · P1 = 2 · P2 = 0** — both closed by D138, and confirmed
closed by the D138 review.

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

*Claimed by the author at the time; both were independently confirmed
closed by the final external review (D140).*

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

### External review of the D138 fixes — CONFIRMED

- [x] `dataset_hash` cannot be omitted, and no hashless object can call
      itself a finalized manifest.
- [x] `finalize_manifest` genuinely cannot be pointed at a non-frozen
      window or a foreign provider, and `build_synthetic_manifest` can
      never be mistaken for it at a call site.
- [x] The relational invariants on `DatasetSeriesScan` are complete —
      segment ownership, indices, counts, ordering, non-overlap, boundary
      agreement, and gap topology.
- [x] Window-relative coverage (`candles + missing == window bars`) is
      the right finalizer-level check and is correctly derived.
- [x] Pass-2 candle re-validation is genuinely identical to pass 1, and
      the shared `_SeriesTopologyTracker` is a real single implementation
      rather than two that happen to agree.
- [x] The pass-1/pass-2 topology comparison would reject the §12
      counterexample and anything like it.
- [x] Bounded memory is preserved under the new pass-2 validation —
      confirm from the code, not only from the regression.
- [x] The §11 and §12 regressions construct genuinely malformed metadata
      and streams, and are not happy-path assertions.
- [x] Letting candle-level violations keep their precise accepted error
      type, with `DatasetHashStreamError` reserved for stream-shape and
      topology mismatches, is the right error contract.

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

## External review of the D137 implementation — CONFIRMED

### Frozen universe / window / provider identity
- [x] `FROZEN_WINDOW_START`/`END` are exactly `2022-01-01Z` inclusive to
      `2025-01-01Z` exclusive.
- [x] Symbols and timeframes are exactly the accepted four and seven; no
      cross-asset symbol leaked in.
- [x] `DATASET_PROVIDER_IDENTITY == "BINANCE_SPOT_PUBLIC_KLINES"`, while
      candles keep canonical `BINANCE`/`CRYPTO`, and both are enforced.
- [x] The documented canonical series order (symbol alphabetical, then
      timeframe by ascending interval) is correct and deterministic.
- [x] `TIMEFRAME_SECONDS_V2` is used; the frozen v1 map is not.

### Streaming scanner is truly bounded-memory
- [x] `scan_series()` consumes a one-pass `Iterable[Candle]` and holds
      only O(1) state plus metadata.
- [x] The `SinglePassStream` regression genuinely proves single-pass
      consumption (no `len`, no indexing, no re-iteration).
- [x] The AST guard is strong enough, and correctly permits `len()` on
      the small gap/segment metadata lists while forbidding it on the
      candle stream.
- [x] Order is verified, never repaired.

### Accepted market-data validation is reused
- [x] `validate_candle`/`validate_sequence` are imported unmodified and
      the OHLC/volume rules are not forked into A10.
- [x] Applying `validate_sequence` **pairwise** within a contiguous run
      is semantically identical to applying it to the whole segment, and
      is the right way to keep it authoritative under bounded memory.
- [x] It is never applied across a gap.

### UTC / Decimal semantics
- [x] `open_time`, `close_time` and `fetched_at` are all required to be
      timezone-aware UTC with zero offset.
- [x] Nothing is silently normalized; no `astimezone()` shortcut exists.
- [x] The canonical timestamp format is unambiguous, full-precision,
      locale-free and platform-independent.
- [x] Every hashed `Decimal` goes through the accepted public
      `canonical_decimal`, so the digest is context-independent.

### Gap detection
- [x] Leading, internal and trailing gaps are all detected, anchored to
      the frozen window rather than only to observed candle pairs.
- [x] `missing_bar_count` is exact for single and multi-bar gaps.
- [x] Duplicate / backwards / off-grid open times are errors.
- [x] On-grid validation relative to `window_start` is correct.
- [x] A gap is never an exception — it is manifest evidence.

### Contiguous segments
- [x] Partitioning at each gap is correct, with `N` gaps yielding the
      expected observed segment count.
- [x] A leading/trailing boundary gap does not fabricate an empty
      segment.
- [x] Every observed candle belongs to exactly one segment; indices are
      `0..N-1` chronologically.
- [x] Segments hold metadata only and never retain candles.

### No gap repair
- [x] Nothing is filled, interpolated, forward-filled, synthesized, or
      sourced from another provider, anywhere.

### Complete 28-series manifest requirement
- [x] `finalize_manifest()` rejects a missing, duplicate or wholly empty
      series; no series is silently omitted.
- [x] *(D138)* It also rejects a series that does not cover the declared
      window, and requires `dataset_hash`.
- [x] Collections are canonically sorted regardless of construction
      order, and all finalized state is tuples/frozen.
- [x] Segment-count and candle-count reconciliation is enforced, segment
      ranges do not overlap, and the hash format is validated.
- [x] No wall-clock value participates in dataset identity.

### Canonical hash bytes
- [x] The documented byte format is unambiguous, with field boundaries
      that no canonical value can forge.
- [x] The hash covers exactly the accepted §6.4 fields, and **only**
      `close_time`/`quote_volume`/`trade_count`/`fetched_at`/`is_closed`
      are omitted — confirm nothing else was dropped or added.
- [x] Omitting `fetched_at` is correct, so re-acquisition yields the same
      identity.
- [x] Determinism holds across mapping order, `decimal` context, and
      trailing-zero/signed-zero representations.
- [x] Changing any hashed field changes the digest.

### Incremental hasher stream integrity
- [x] Canonical 28-series ordering, no missing/duplicate/extra series.
- [x] Exact candle counts; first/last agree with the summary; symbol and
      timeframe agree; strictly ascending open times.
- [x] *(D138)* Full per-candle re-validation and exact segment/gap
      topology reconciliation at `end_series()`.
- [x] `finalize()` gating and post-finalize rejection are correct.
- [x] The hasher retains no candle collection.

### Two-pass architecture
- [x] The two-pass design is genuinely necessary given the accepted
      header-before-candles format, and is not faked by buffering.
- [x] The A10B2B persistence obligation is stated clearly enough to be
      actionable.

### Purity and scope
- [x] The module performs no I/O: no provider, socket, filesystem or wall
      clock (AST regression).
- [x] No research artifact was consumed; `research/` is byte-identical.
- [x] No provider call; no real dataset; no historical performance
      result.
- [x] Acquisition, pagination, persistence, replay, metrics, API, UI and
      deployment are absent.

### A10B1 unchanged
- [x] A10B1 runtime (`outcomes.py`, `domain.py`) is unchanged and its 97
      focused tests remain green.
- [x] **The A10B1 structural-guard narrowing is acceptable**: it was
      widened to permit only the public
      `app.backtest.canonical.canonical_decimal` (explicitly allowed by
      A10B2A scope §4) while still forbidding every other `app.backtest`
      import and now additionally rejecting private-helper access spelled
      through the module. Confirm this is a justified scope evolution and
      not a weakening.

## Final acceptance gate — COMPLETE (D140)

External review of D137 + D138 + D139 performed independently of the
author. Verdict **PASS**, **P0 = 0 · P1 = 0 · P2 = 0**. No further
runtime hardening is required.

- [x] *(external review)* Independent read of the dataset core against
      accepted design §6-§7.
- [x] *(external review)* Independent confirmation of the bounded-memory
      and determinism evidence (not merely author-asserted).
- [x] *(external review)* Confirmation that the canonical hash byte
      format is fully specified and reproducible from the document alone.
- [x] *(external review)* Independent confirmation that the production
      manifest trust boundary and the seal cannot be bypassed, and that
      the exact topology invariants are complete.
- [x] *(external review)* Final PASS/FAIL with P0/P1/P2 counts.
- [x] *(external review)* A10B2A is marked **`DONE / ACCEPTED`**, and
      **A10B2B (acquisition + persistence) is `UNLOCKED / NEXT`** — not
      started. A10B and A10 remain `ACTIVE / NOT COMPLETE`.

### Explicit external confirmations recorded at acceptance

- [x] **Frozen universe / window / provider** — `2022-01-01T00:00:00Z`
      inclusive to `2025-01-01T00:00:00Z` exclusive; exactly `BTCUSDT`,
      `ETHUSDT`, `BNBUSDT`, `SOLUSDT` × `M1`, `M5`, `M15`, `M30`, `H1`,
      `H4`, `D1` = 28 series; dataset provider identity
      `BINANCE_SPOT_PUBLIC_KLINES` with candle `BINANCE`/`CRYPTO`; seven
      timeframes resolved through `TIMEFRAME_SECONDS_V2`, never the
      frozen v1 map.
- [x] **Bounded-memory scanner** — genuinely one-pass over
      `Iterable[Candle]`, no materialization, no `len()`/indexing/sorting
      of the stream, O(1) state plus metadata; confirmed from the code,
      not only from the `SinglePassStream` regression.
- [x] **Accepted market-data validation reuse** — `validate_candle` and
      `validate_sequence` imported unmodified, never forked, never
      applied across a gap; the pairwise application within a contiguous
      run is semantically identical to its own internal rule.
- [x] **UTC / Decimal semantics** — `open_time`, `close_time` and
      `fetched_at` all required timezone-aware UTC with zero offset;
      nothing silently normalized; every hashed `Decimal` through the
      accepted public `canonical_decimal`, so the digest is
      context-independent.
- [x] **Gap detection** — leading, internal and trailing gaps all
      detected and anchored to the window; `missing_bar_count` exact;
      duplicate, backwards and off-grid open times are errors; a gap is
      evidence, never an exception.
- [x] **Segment correctness** — maximal contiguous runs, indices
      `0..N-1` chronologically, every observed candle in exactly one
      segment, metadata only, no retained candles.
- [x] **No gap repair** — nothing filled, interpolated, forward-filled,
      synthesized or sourced from another provider, anywhere.
- [x] **Deterministic canonical hash** — the byte format is fully
      specified and reproducible from the document alone; it covers
      exactly `open_time`/`open`/`high`/`low`/`close`/`volume` and omits
      exactly `close_time`/`quote_volume`/`trade_count`/`fetched_at`/
      `is_closed` (all of which are still validated); determinism holds
      across mapping order, `decimal` context, and trailing-zero and
      signed-zero representations; changing any hashed field changes the
      digest.
- [x] **Pass-2 stream integrity** — every pass-2 candle fully
      re-validated, and `end_series()` reconciles the derived segment and
      gap topology against pass 1; the `M30` counterexample (identical
      count, first and last, different topology) is rejected.
- [x] **Two-pass architecture** — genuinely necessary given the accepted
      header-before-candles format, not faked by buffering; both passes
      drive the single shared `_SeriesTopologyTracker`, so they cannot
      drift; the A10B2B persistence obligation is stated actionably.
- [x] **Production manifest trust boundary** — `HistoricalDatasetManifest`
      itself enforces the frozen version, provider and exact production
      window, the 28 canonical series in canonical order, every series
      non-empty, re-validated relational metadata, exact window topology,
      a valid dataset hash, and metadata equal to the scans the
      successful pass-2 hasher verified. The only supported production
      path is hasher → successful pass 2 → `finalize()` →
      `finalize_manifest()`; there is **no** supported production API
      that accepts an arbitrary raw digest as evidence.
- [x] **`SyntheticDatasetManifest` separation** — a distinct
      non-production type, a subclass of neither direction, carrying no
      `dataset_version` field, so it cannot claim
      `historical-dataset-v0.1` evidence and is not accepted where the
      production type is required.
- [x] **Exact segment / gap topology** — segment
      `candle_count == (last - first) / interval + 1` with grid-valid
      boundaries; interior gap
      `expected_open_time == previous.last_open_time + interval` and
      `missing_bar_count == (current.first - previous.last) / interval - 1`;
      leading and trailing gaps derived exactly from the window; the
      aggregate coverage identity retained as a **final cross-check
      only**, confirmed non-load-bearing by the balanced-totals case.
- [x] **A10B1 unchanged** — `outcomes.py` and `domain.py` byte-identical
      across D138 and D139; its 97 focused tests remain green; the
      structural-guard narrowing to permit only the public
      `app.backtest.canonical.canonical_decimal` is a justified scope
      evolution, not a weakening.
- [x] **Phase 7 unchanged** — `services/engine/app/backtest` and
      `services/engine/tests/backtest` byte-identical; tree hash remains
      `b08270aa6203264b0e1769783652437ab3fc01e4`; no guard baseline
      moved.
- [x] **Protected research untouched** — `services/engine/research/`
      byte-identical; `R2C = LOCKED / DO NOT RUN`;
      `Phase 12B = LOCKED / DO NOT RUN`;
      `2025 MODEL PERFORMANCE = UNCONSUMED`;
      `2026 EXTERNAL HOLDOUT = UNTOUCHED`.
- [x] **Provider calls = 0** — Binance 0, Alpha Vantage 0, Gemini 0,
      Vercel 0 across D137, D138 and D139. Every test offline and
      synthetic.
