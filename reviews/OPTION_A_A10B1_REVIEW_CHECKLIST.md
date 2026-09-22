# A10B1 — Historical Outcome Core Review Checklist

*(D133 implementation -> D134 external-review hardening)*

**Neither D133 nor D134 is acceptance.** A10B1 status after D134 is
`EXTERNAL_REVIEW_HARDENED / REVIEW_PENDING`. The final acceptance boxes
at the end are deliberately left unchecked.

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

## Required external review

### Seven-timeframe correctness
- [ ] `SUPPORTED_BASE_TIMEFRAMES` matches the accepted seven and is
      derived from `TIMEFRAME_SECONDS_V2`, not the frozen v1 map.
- [ ] Every base timeframe resolves deterministically, including
      ambiguity escalation on `M1`/`M5`/`M30`/`D1` where Phase 7 raises
      `KeyError`.
- [ ] `M1` ambiguity is correctly irreducible.

### Phase 7 parity
- [ ] All nine shared non-divergent cases agree exactly on normalized
      state, `exit_reference`, `occurred_at` and resolution code.
- [ ] The normalization mapping from Phase 7 `Outcome`/`Resolution` to
      A10 `TargetState`/`HistoricalResolution` is faithful and does not
      hide a real difference.
- [ ] Using `M15` evidence under an `H1` base for the lower-timeframe
      parity cases is the right choice, given Phase 7 candidates must come
      from its v1 map.
- [ ] Open-first ordering, target-gap capping and stop-gap
      observed-open semantics are preserved exactly.

### Allowed divergence containment
- [ ] Exactly three divergence classes exist: first-class `AMBIGUOUS`,
      expanded `M1`/`M5`/`M30`/`D1`, partial-horizon resolution.
- [ ] Each divergence is explicit and test-isolated.
- [ ] No fourth divergence has crept in.

### First-class ambiguity
- [ ] Unresolved ordering returns `AMBIGUOUS` and is never coerced to
      `SL_HIT`.
- [ ] Fully covering evidence that touches no barrier is treated
      honestly rather than falling back to stop-first.

### Mode A reconstruction
- [ ] The exact OHLC reconstruction requirement matches Phase 7's
      accepted consistency rule.
- [ ] The additional contiguity/same-symbol checks are acceptable, and
      the claim that they only reject contract-invalid input (and so
      cannot change outcomes for contract-valid data) is sound.
- [ ] An unavailable or inconsistent candidate falls through to the next
      accepted candidate rather than aborting.

### Mode B partial-horizon coverage
- [ ] Mode B triggers exactly when the base horizon is empty, so it
      cannot alter any case Phase 7 would have resolved.
- [ ] Mode B correctly does **not** require reconstruction of an
      unfinished base candle.
- [ ] Bar inclusion (`open_time >= entry_time AND
      close_time <= expires_at`) is implemented mechanically.
- [ ] **The expected-count correction is sound.** The accepted design's
      `(expires_at - entry_time) / lower_seconds` is never a whole number
      against real candles, because `expires_at` derives from an
      inclusive `close_time` (`open + interval - 1ms`). The
      implementation recovers that epsilon from the candles themselves.
      Confirm this is an implementation correction to a formula and not a
      semantic change, and that the design text should be annotated
      accordingly.
- [ ] Incomplete coverage yields `INSUFFICIENT_DATA`; exact coverage with
      no touch yields `EXPIRED`.
- [ ] Lower-timeframe evidence never recomputes features, strategy,
      `AUTO`, or risk.

### Deterministic / Decimal / UTC semantics
- [ ] Same input produces the same result.
- [ ] No float can enter a price path; a float `exit_reference` raises.
- [ ] Naive or non-UTC timestamps are rejected, never coerced — at the
      series boundary **and** in the domain model (D134 P1-2).
- [ ] Validating once at the public boundary (rather than per-helper) is
      sufficient and does not leave an unvalidated path.
- [ ] The lower-timeframe policy is immutable (`MappingProxyType`).
- [ ] Every `AMBIGUOUS` result asserts no exit barrier (D134 P1-1), and
      the enforcement point (`__post_init__`) is the right one.

### Phase 7 non-modification
- [ ] `services/engine/app/backtest` is byte-identical (tree hash
      `b08270aa6203264b0e1769783652437ab3fc01e4`).
- [ ] `services/engine/tests/backtest` is byte-identical
      (`32eed2948c988ba24a1022122ecbea2a996a5936`).
- [ ] No private Phase 7 function is imported or copied, and
      `TIMEFRAME_SECONDS` is never monkey-patched.
- [ ] The AST-based structural guard is strong enough, and correctly
      ignores docstrings that merely mention Phase 7.

### Historical guard preservation
- [ ] `tests/test_historical_guard_scope.py` passes and no baseline SHA
      moved.
- [ ] `services/engine/research` is byte-identical
      (`75ac0359d1d6d3516872cc56f5b11ac3ad9f2b8c`).

### Package boundaries
- [ ] Exactly one `pyproject.toml` package entry added; automatic
      discovery not introduced.
- [ ] The offline packaging regression genuinely proves installed-package
      import outside the source tree.
- [ ] No placeholder modules for later slices.

### Scope discipline
- [ ] No dataset acquisition, opportunity generation, replay,
      aggregation, metrics, report, API, persistence, UI or deployment
      change is present.
- [ ] No provider call anywhere; all tests offline and synthetic.
- [ ] **No historical performance result was generated.**
- [ ] Protected research untouched; A10B1 does not authorize
      predictive-model research.

## Final acceptance gate — do NOT check until a genuine external review
## of this implementation has been performed

- [ ] *(external review)* Independent read of the resolver against the
      accepted A10A design and the accepted Phase 7 semantics.
- [ ] *(external review)* Independent confirmation of the parity evidence
      (not merely author-asserted).
- [ ] *(external review)* Confirm the D134 closures: the `AMBIGUOUS`
      no-exit invariant, the UTC boundary enforcement, the accepted Mode B
      clarification as documented, and the broadened parity matrix.
- [ ] *(external review)* Final PASS/FAIL with P0/P1/P2 counts.
- [ ] *(external review)* A10B1 may then be marked `DONE / ACCEPTED`, and
      only then may A10B2 be unlocked.
