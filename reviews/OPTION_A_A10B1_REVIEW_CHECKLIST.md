# A10B1 — Historical Outcome Core Review Checklist (D133)

**D133 is an implementation submission, NOT acceptance.** A10B1 is
`REVIEW_PENDING`. The final acceptance boxes at the end are deliberately
left unchecked.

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
- [ ] Naive or non-UTC timestamps are rejected, never coerced.
- [ ] The lower-timeframe policy is immutable (`MappingProxyType`).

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
- [ ] *(external review)* Disposition of the Mode B expected-count
      correction, including whether the accepted design text should be
      annotated.
- [ ] *(external review)* Final PASS/FAIL with P0/P1/P2 counts.
- [ ] *(external review)* A10B1 may then be marked `DONE / ACCEPTED`, and
      only then may A10B2 be unlocked.
