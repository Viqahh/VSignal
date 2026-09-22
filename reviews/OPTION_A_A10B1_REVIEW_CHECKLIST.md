# A10B1 — Historical Outcome Core Review Checklist

*(D133 implementation -> D134 external-review hardening -> D135 acceptance)*

**A10B1 is `DONE / ACCEPTED` (D135).** D133 submitted the implementation,
D134 closed the external-review findings, and D135 recorded the final
independent review verdict (PASS, P0=0/P1=0/P2=0) and accepted it. The
D133/D134 history below is preserved deliberately, not rewritten.

**This is an acceptance of the outcome core's runtime semantics only.**
No historical dataset exists, no historical performance has been
evaluated, and A10 overall is **not** complete.

Reference: `docs/A10B1_HISTORICAL_OUTCOME_CORE.md` and the accepted
`docs/A10_HISTORICAL_SIGNAL_EVALUATION_V2_DESIGN.md`.

## D133 submission — author-completed

- [x] Hard start gate verified: clean tree, HEAD exactly
      `d6238b21f7c7fa731269e75a240963000e75fd3e`, CI run `35695052426`
      `completed`/`success` on both `engine` and `web`.
- [x] Implementation only — the accepted A10A protocol was implemented,
      not redesigned.
- [x] Package created with four files (`__init__`, `domain`, `errors`,
      `outcomes`); no speculative scaffolding for later slices.
- [x] `ruff check .` passes; `pytest -q tests/historical_evaluation` 62
      passed; `pytest -q tests/test_historical_guard_scope.py` 14 passed;
      full engine `pytest -q` 2471 passed / 151 skipped / 0 failed.
- [x] Network: Binance live = 0, Alpha Vantage = 0, Gemini = 0,
      Vercel = 0. All tests offline and synthetic.
- [x] No dataset downloaded; no historical evaluation run; no performance
      number produced.

## D134 external-review hardening — findings closed

External review of D133 returned **P0 = 0 / P1 = 2 / P2 = 2**. All four
are closed below. D134 is a narrow correctness hardening: no scope
broadening, no A10B2 work, no dataset, no historical result, no Phase 7
change.

- [x] **P1-1 CLOSED — `AMBIGUOUS` must not assert a stop exit.** D133's
      `_scan()` could construct `TargetState.AMBIGUOUS` with
      `exit_reference = stop` when a lower-timeframe candle itself spanned
      both barriers. That fabricates an execution price that authoritative
      evidence does not establish. **Frozen invariant: every `AMBIGUOUS`
      result has `exit_reference is None`** — base-timeframe irreducible
      ambiguity, Mode A lower-timeframe ambiguity and Mode B
      lower-timeframe ambiguity alike. Enforced in
      `HistoricalTargetOutcome.__post_init__` so no code path can
      construct a violating result; the internal `_Hit.exit_reference` was
      narrowed to `Decimal | None` to carry it. `occurred_at` still
      records where ambiguity was established and `evidence_timeframe`
      still records the source timeframe. `AMBIGUOUS` is never converted
      to `SL_HIT`/`TP_HIT`, and resolved outcomes still carry a `Decimal`.
      Four regressions plus an invariant sweep across all three ambiguity
      sources.
- [x] **P1-2 CLOSED — UTC enforced at the pure boundary.** Every
      `open_time` and `close_time` of the base series and of every
      supplied lower-timeframe series is now validated as timezone-aware
      with an offset of exactly zero, raising the stable
      `NonUtcTimestampError`. Validation runs **once near the public
      boundary**, not repeatedly inside deeper helpers. Timestamps are
      never silently converted — an AST-based regression proves the
      resolver contains no `.astimezone(...)`/`.replace(...)` attribute
      call on a timestamp. `HistoricalTargetOutcome.__post_init__`
      additionally requires a non-`None` `occurred_at` to be UTC, as
      defence-in-depth for direct construction. Ordinary incomplete
      evidence remains `INSUFFICIENT_DATA` and never raises.
- [x] **P2-1 ACCEPTED / DOCUMENTED — Mode B close-time correction.**
      External review accepted D133's convention-aware expected count.
      `docs/A10_HISTORICAL_SIGNAL_EVALUATION_V2_DESIGN.md` now carries a
      clearly labelled **D134 implementation clarification** beside the
      Mode B rule, stating that it is a formula clarification and not a
      new outcome semantic, that Binance's current epsilon is 1 ms, that
      the runtime derives it from authoritative candles rather than
      hard-coding it, and that exact gap-free coverage remains mandatory.
      **No version identity was bumped** — `historical-evaluation-v0.2`,
      `historical-dataset-v0.1` and `historical-outcome-policy-v0.2` are
      unchanged. Accepted design history was not rewritten.
- [x] **P2-2 CLOSED — legacy parity coverage strengthened.** The nine
      required parity cases are retained unchanged. A representative
      cross-timeframe matrix now re-runs target intrabar, target gap, stop
      gap, expiration and insufficient data against the **public** Phase 7
      resolver on each of `M15`, `H1` and `H4`, proving shared behaviour
      is not accidentally `H1`-specific. Lower-timeframe ambiguity parity
      keeps the existing `H1 -> M15` target-first and stop-first cases —
      no lower-TF combination Phase 7 cannot support was manufactured.
      Every shared case still compares `state`, `exit_reference`,
      `occurred_at` and `resolution` directly against
      `app.backtest.barriers.resolve_target`, and a guard asserts the
      suite actually invokes the live public resolver rather than
      comparing against copied constants.

### D134 verification

- [x] `ruff check .` — all checks passed.
- [x] `pytest -q tests/historical_evaluation` — **97 passed** (62 at D133,
      +35 D134 regressions).
- [x] `pytest -q tests/test_historical_guard_scope.py` — **14 passed**,
      no baseline SHA moved.
- [x] Full engine `pytest -q` — **2506 passed / 151 skipped / 0 failed**.
- [x] Phase 7 and research byte-identical against the D133 SHA;
      `tests/test_historical_guard_scope.py` unmodified.
- [x] Binance live = 0, Alpha Vantage = 0, Gemini = 0, Vercel = 0. All
      tests offline and synthetic.
- [x] No dataset downloaded; no historical performance result generated;
      A10B2 not started.
- [x] All accepted D133 behaviour preserved — version identities,
      `EvidenceClass`, `TargetState`, the seven-timeframe universe, the
      finest-first map, open-first ordering, target-gap capping, stop-gap
      observed-open semantics, Mode A reconstruction, Mode B exact
      coverage, incomplete evidence => `INSUFFICIENT_DATA`, expanded
      timeframe support, Phase 7 public behaviour and the packaging
      boundary. Exactly the three accepted divergence classes remain; no
      fourth divergence.

## External review — COMPLETED (D135)

Independent external review of D133 + D134 is complete. Every item below
was confirmed by that review and is checked on its evidence.

### Seven-timeframe correctness
- [x] `SUPPORTED_BASE_TIMEFRAMES` matches the accepted seven and is
      derived from `TIMEFRAME_SECONDS_V2`, not the frozen v1 map.
- [x] Every base timeframe resolves deterministically, including
      ambiguity escalation on `M1`/`M5`/`M30`/`D1` where Phase 7 raises
      `KeyError`.
- [x] `M1` ambiguity is correctly irreducible.

### Phase 7 parity
- [x] All nine shared non-divergent cases agree exactly on normalized
      state, `exit_reference`, `occurred_at` and resolution code.
- [x] The normalization mapping from Phase 7 `Outcome`/`Resolution` to
      A10 `TargetState`/`HistoricalResolution` is faithful and does not
      hide a real difference.
- [x] Using `M15` evidence under an `H1` base for the lower-timeframe
      parity cases is the right choice, given Phase 7 candidates must come
      from its v1 map.
- [x] Open-first ordering, target-gap capping and stop-gap
      observed-open semantics are preserved exactly.

### Allowed divergence containment
- [x] Exactly three divergence classes exist: first-class `AMBIGUOUS`,
      expanded `M1`/`M5`/`M30`/`D1`, partial-horizon resolution.
- [x] Each divergence is explicit and test-isolated.
- [x] No fourth divergence has crept in.

### First-class ambiguity
- [x] Unresolved ordering returns `AMBIGUOUS` and is never coerced to
      `SL_HIT`.
- [x] Fully covering evidence that touches no barrier is treated
      honestly rather than falling back to stop-first.

### Mode A reconstruction
- [x] The exact OHLC reconstruction requirement matches Phase 7's
      accepted consistency rule.
- [x] The additional contiguity/same-symbol checks are acceptable, and
      the claim that they only reject contract-invalid input (and so
      cannot change outcomes for contract-valid data) is sound.
- [x] An unavailable or inconsistent candidate falls through to the next
      accepted candidate rather than aborting.

### Mode B partial-horizon coverage
- [x] Mode B triggers exactly when the base horizon is empty, so it
      cannot alter any case Phase 7 would have resolved.
- [x] Mode B correctly does **not** require reconstruction of an
      unfinished base candle.
- [x] Bar inclusion (`open_time >= entry_time AND
      close_time <= expires_at`) is implemented mechanically.
- [x] **The expected-count correction is sound.** The accepted design's
      `(expires_at - entry_time) / lower_seconds` is never a whole number
      against real candles, because `expires_at` derives from an
      inclusive `close_time` (`open + interval - 1ms`). The
      implementation recovers that epsilon from the candles themselves.
      Confirm this is an implementation correction to a formula and not a
      semantic change, and that the design text should be annotated
      accordingly.
- [x] Incomplete coverage yields `INSUFFICIENT_DATA`; exact coverage with
      no touch yields `EXPIRED`.
- [x] Lower-timeframe evidence never recomputes features, strategy,
      `AUTO`, or risk.

### Deterministic / Decimal / UTC semantics
- [x] Same input produces the same result.
- [x] No float can enter a price path; a float `exit_reference` raises.
- [x] Naive or non-UTC timestamps are rejected, never coerced — at the
      series boundary **and** in the domain model (D134 P1-2).
- [x] Validating once at the public boundary (rather than per-helper) is
      sufficient and does not leave an unvalidated path.
- [x] The lower-timeframe policy is immutable (`MappingProxyType`).
- [x] Every `AMBIGUOUS` result asserts no exit barrier (D134 P1-1), and
      the enforcement point (`__post_init__`) is the right one.

### Phase 7 non-modification
- [x] `services/engine/app/backtest` is byte-identical (tree hash
      `b08270aa6203264b0e1769783652437ab3fc01e4`).
- [x] `services/engine/tests/backtest` is byte-identical
      (`32eed2948c988ba24a1022122ecbea2a996a5936`).
- [x] No private Phase 7 function is imported or copied, and
      `TIMEFRAME_SECONDS` is never monkey-patched.
- [x] The AST-based structural guard is strong enough, and correctly
      ignores docstrings that merely mention Phase 7.

### Historical guard preservation
- [x] `tests/test_historical_guard_scope.py` passes and no baseline SHA
      moved.
- [x] `services/engine/research` is byte-identical
      (`75ac0359d1d6d3516872cc56f5b11ac3ad9f2b8c`).

### Package boundaries
- [x] Exactly one `pyproject.toml` package entry added; automatic
      discovery not introduced.
- [x] The offline packaging regression genuinely proves installed-package
      import outside the source tree.
- [x] No placeholder modules for later slices.

### Scope discipline
- [x] No dataset acquisition, opportunity generation, replay,
      aggregation, metrics, report, API, persistence, UI or deployment
      change is present.
- [x] No provider call anywhere; all tests offline and synthetic.
- [x] **No historical performance result was generated.**
- [x] Protected research untouched; A10B1 does not authorize
      predictive-model research.

## D135 — final external review verdict and acceptance

Independent external review of the D133 implementation and the D134
hardening is complete.

```
External review : PASS
P0 = 0
P1 = 0
P2 = 0
```

**A10B1 runtime semantics are accepted. No additional runtime hardening
is required.** The review independently confirmed the seven-timeframe
outcome resolver, the Phase 7 parity contract, exactly three intentional
divergence classes, first-class `AMBIGUOUS` semantics, Mode A exact
reconstruction, Mode B partial-horizon resolution, the convention-aware
Mode B close-time formula, `Decimal`-only price semantics, the UTC-only
timestamp boundary, Phase 7 non-modification, protected-research
isolation, the package boundary, and scope discipline.

**D134 CI run `35704197020` was green on `engine` and `web` for the exact
accepted implementation SHA `e6bfb736fb9552f6c924967ddfa5805d31612d84`** —
that run is the acceptance gate.

### Accepted D134 closures

- [x] **P1-1 CLOSED / ACCEPTED.** Frozen invariant: every
      `TargetState.AMBIGUOUS` result has `exit_reference is None`,
      covering base irreducible ambiguity, Mode A lower-timeframe
      ambiguity and Mode B lower-timeframe ambiguity. **No unknown
      ordering is represented as a stop or target execution.**
- [x] **P1-2 CLOSED / ACCEPTED.** The historical resolver validates every
      consumed base and lower candle timestamp as timezone-aware UTC and
      never silently normalizes them.
      `HistoricalTargetOutcome` additionally enforces UTC for a non-null
      `occurred_at`.
- [x] **P2-1 ACCEPTED.** The convention-aware Mode B expected-count
      implementation is a **formula clarification, not a new outcome
      semantic**. The accepted semantic remains exact, complete,
      gap-free authoritative coverage of the evaluation interval,
      otherwise `INSUFFICIENT_DATA`. **No version bump.**
- [x] **P2-2 CLOSED / ACCEPTED.** The original nine Phase 7 parity cases
      remain, plus the representative `M15`/`H1`/`H4` matrix. Shared
      cases compare `state`, `exit_reference`, `occurred_at` and
      `resolution` directly against the public
      `app.backtest.barriers.resolve_target`.

### Final acceptance gate — CLOSED (D135)

- [x] *(external review)* Independent read of the resolver against the
      accepted A10A design and the accepted Phase 7 semantics.
- [x] *(external review)* Independent confirmation of the parity evidence
      (not merely author-asserted).
- [x] *(external review)* Disposition of the Mode B expected-count
      correction: **accepted** as a formula clarification; the design
      document carries a labelled D134 annotation and no version was
      bumped.
- [x] *(external review)* Confirmed the D134 closures: the `AMBIGUOUS`
      no-exit invariant, the UTC boundary enforcement, the accepted Mode B
      clarification as documented, and the broadened parity matrix.
- [x] *(external review)* Final determination: **PASS**,
      P0 = 0 / P1 = 0 / P2 = 0.
- [x] **A10B1 — Historical Outcome Core = `DONE / ACCEPTED`** (D135), on
      the D133 implementation -> D134 external-review hardening -> D135
      acceptance lineage.
- [x] **A10B2 is `UNLOCKED / NEXT`** — and has **not** started. It must
      begin in a separate task after this acceptance commit is green.

### What this acceptance does NOT mean

A10B1 acceptance covers the historical evaluation domain identities,
`historical-outcome-policy-v0.2`, the seven-timeframe resolver,
`AMBIGUOUS` semantics, Mode A, Mode B, the deterministic/`Decimal`/UTC
boundary, Phase 7 parity, and package correctness.

It explicitly does **not** mean that a historical dataset exists, that
historical performance has been evaluated, that VSignal has a validated
win rate, that profitability has been demonstrated, that
forward-observed evidence exists, or that predictive ML research is
unlocked. **A10 overall remains `ACTIVE`, not complete.**
