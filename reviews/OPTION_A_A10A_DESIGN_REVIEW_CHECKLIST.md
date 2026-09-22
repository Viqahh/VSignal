# A10A — Historical Signal Evaluation v2 Design Review Checklist (D129)

Design submission for external review. **D129 is not A10 acceptance.**
The final acceptance boxes at the end are deliberately left unchecked.

Reference: `docs/A10_HISTORICAL_SIGNAL_EVALUATION_V2_DESIGN.md`.

## D129 submission — author-completed

- [x] Design/specification only: zero runtime implementation, zero
      dataset, zero provider call, zero historical result.
- [x] Hard start gate verified: clean tree, HEAD exactly
      `fdfe2d74c3d260fa8d9dafaa192f7f175869f6e8`, CI run `35690673052`
      `completed`/`success` on both `engine` and `web`.
- [x] No file under `services/engine/research/` was read.
- [x] Network: Alpha Vantage = 0, Binance live = 0, Gemini = 0.
- [x] No deployment configuration changed; production not touched.
- [x] A9 accepted semantics unchanged; no new runtime version constant
      created.

## Required external review

### Evidence-class correctness
- [ ] `evidence_class = HISTORICAL_SIMULATED` is fixed on every output and
      cannot be set to `FORWARD_OBSERVED`.
- [ ] No A10 output can be read as forward-observed, actual trading, or
      realized-account performance.
- [ ] `HISTORICAL_SIMULATED` and `FORWARD_OBSERVED` are never pooled.

### Historical population definition
- [ ] The opportunity tuple (§5.1) is the right unit of measurement.
- [ ] Warm-up/eligibility rules exclude correctly and are counted, not
      silently dropped.
- [ ] Opportunity identity (§5.4) genuinely prevents duplicate inflation.
- [ ] Excluding `selected_strategy_family` from identity is correct.
- [ ] AUTO and manual populations are correctly kept separate (§5.5).
- [ ] Structurally unresolvable combinations (§5.3) are handled honestly.

### Denominator semantics
- [ ] `TP-vs-SL Win Rate = tp_hits / (tp_hits + sl_hits)` preserved exactly.
- [ ] `NO_TRADE`, `UNAVAILABLE`, `OPEN`, `EXPIRED`, `AMBIGUOUS`,
      `INSUFFICIENT_DATA` all excluded from that denominator.
- [ ] Zero denominator yields `null`/unavailable — never `0%`, `100%`,
      `NaN`, or a division by zero.
- [ ] TP1/TP2/TP3 have separate statistics and separate denominators.
- [ ] The metric is never labeled accuracy/probability/confidence.

### Sample-size semantics
- [ ] Every rate is structurally paired with its sample size (§14).
- [ ] A rate cannot be emitted or transported without its `n`.
- [ ] Coverage counts (§10.3) are sufficient to audit every rate.
- [ ] Reconciliation requirements are strong enough to catch miscounting.

### Dataset boundaries
- [ ] The frozen window `2022-01-01Z .. 2025-01-01Z` consumes neither the
      2025 protected model performance nor the 2026 external holdout.
- [ ] Fresh authoritative Binance acquisition; no protected research
      dataset or result is consumed.
- [ ] Gaps are exposed, never filled/interpolated/forward-filled/
      synthesized, and no provider substitution is permitted.
- [ ] Dataset hashing and canonical ordering are deterministic.
- [ ] `M1` volume (§7, §21.1) is acceptable, or a narrower `M1` sub-window
      must be frozen **before** any run.

### No-lookahead guarantees
- [ ] The timeline in §4 is complete and correct.
- [ ] Prefix invariance is a sufficient mechanical proof of causality.
- [ ] No future candle can influence features, selection, signal, risk, or
      eligibility.
- [ ] Outcome evaluation strictly follows snapshot production.

### Entry / reference policy
- [ ] Reusing Phase 7 `NEXT_BAR_OPEN` is semantically correct for A10.
- [ ] The missing-next-bar and gap paths never substitute a price.
- [ ] `Decimal` arithmetic is preserved end to end.
- [ ] The divergence from the live `ReferenceQuote` path (§8) is labeled
      clearly enough that the simulated entry is never read as a user fill.

### Outcome resolution
- [ ] The six target states and the transition table (§9.2) are complete.
- [ ] TP1/TP2/TP3 resolve independently against the same stop.
- [ ] No ambiguity is ever resolved by guess, model, or LLM.

### Reuse vs divergence from Phase 7
- [ ] Reusing `app.backtest.barriers.resolve_target()` is correct, and no
      second resolver is introduced.
- [ ] **Divergence 1** — mapping `AMBIGUOUS_SL_FIRST` to `AMBIGUOUS`
      instead of `SL_HIT` is the right product semantic, and its effect on
      the reported win rate versus the research convention is acceptable
      and clearly disclosed.
- [ ] **Divergence 2** — the seven-timeframe lower-timeframe preference
      map (§9.4) is correct, including irreducible `M1` ambiguity.
- [ ] `backtest-v0.1` is provably unmodified and its `win_rate` field is
      not reinterpreted.
- [ ] A separate `historical-outcome-policy-v0.2` is justified rather than
      reusing `backtest-v0.1`.

### AUTO replay semantics
- [ ] The accepted priority order and select-once/evaluate-once semantics
      are preserved.
- [ ] A selected family's `NO_TRADE` never falls through.
- [ ] `router_version`, `selection_reason`, `news_status`,
      `news_degradation_reason`, requested and selected families are all
      recorded.
- [ ] AUTO is never collapsed into an opaque bucket hiding what executed.
- [ ] No LLM participates in historical routing.

### NEWS historical availability
- [ ] The `UNSUPPORTED` disposition (§17) and its four reasons are sound.
- [ ] Manual NEWS historical metrics are absent, not fabricated and not
      emitted as a misleading zero.
- [ ] The `AUTO_NEWS_UNAVAILABLE` labeled population is the right
      fallback, and that label travels with the numbers.
- [ ] Such AUTO results can never be read as a full-NEWS historical replay.
- [ ] The upgrade path is a genuinely separate future review.

### Version provenance
- [ ] The frozen identities in §3 are correct and sufficient.
- [ ] `historical-evaluation-v0.2` is properly distinct from
      `backtest-v0.1`.
- [ ] Every observation carries feature/strategy/risk/router/outcome/
      dataset provenance.

### Breakdown dimensions
- [ ] The dimensions in §15 are sufficient for honest presentation.
- [ ] Both requested and selected strategy identity survive aggregation.
- [ ] No global "VSignal accuracy" number is produced at any level.
- [ ] Breakdown sums reconcile to totals.

### Determinism
- [ ] The eight requirements in §12 are sufficient for byte-identical
      reproducibility.
- [ ] `evaluation_identity` excludes wall-clock input.
- [ ] Provider response ordering can never become authoritative.

### Protected-research isolation
- [ ] R2C / Phase 12B / 2025 / 2026 remain untouched by this design.
- [ ] A10 cannot consume a protected dataset or result.
- [ ] The structural import guard (§20 test 27) is sufficient.
- [ ] Unlocking A10 is correctly **not** treated as authorization to
      resume predictive-model research.

### Non-profitability claims
- [ ] No profitability, expected-return, validated-edge, or realized-P&L
      claim is made or implied.
- [ ] Any retained simulated R/economic statistic is explicitly labeled
      simulated and secondary, with no optimization against it.
- [ ] `SYSTEMATIC_QUANT` is not renamed an AI/ML/validated-edge strategy.
- [ ] Signal Strength is not presented as a probability; bins, if used,
      are predeclared and never re-tuned after seeing results.

### Scope discipline
- [ ] No `FORWARD_OBSERVED` work is designed here (A11).
- [ ] No Performance UI is designed here (A12).
- [ ] The package boundary (§13) reuses accepted primitives by import and
      forks nothing.

## Open questions requiring a reviewer decision

- [ ] §21.1 — `M1` window: full 3 years, or a frozen narrower sub-window?
- [ ] §21.2 — confirm the `AMBIGUOUS` divergence.
- [ ] §21.3 — confirm the lower-timeframe preference map vs. accepting
      more `AMBIGUOUS`.
- [ ] §21.4 — confirm structurally unresolvable combinations are generated
      and flagged rather than excluded.
- [ ] §21.5 — confirm whether signal-strength bins are in scope for v0.2.
- [ ] §21.6 — confirm the NEWS `UNSUPPORTED` disposition.

## Final acceptance gate — do NOT check until a genuine external review
## of this design has been performed

- [ ] *(external review)* Independent read of the full design against the
      accepted A7 metric contract and the accepted A8/A9 runtime.
- [ ] *(external review)* Final PASS/FAIL with P0/P1/P2 counts.
- [ ] *(external review)* All open questions in §21 resolved and frozen.
- [ ] *(external review)* A10A may then be marked `DONE / ACCEPTED`, and
      only then may A10B implementation be unlocked.
