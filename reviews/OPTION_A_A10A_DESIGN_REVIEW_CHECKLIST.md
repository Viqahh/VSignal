# A10A — Historical Signal Evaluation v2 Design Review Checklist (D129)

Design submission for external review. **None of D129, D130 or D131 is
A10 acceptance.** A10A status after D131 is
`FINAL_DESIGN_REVIEW_PENDING`. The final acceptance boxes at the end are
deliberately left unchecked.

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

## D130 external-review hardening — findings closed

External design review of D129 returned **P0 = 0 / P1 = 4 / P2 = 3**.
All seven are closed below. D130 is documentation only: zero runtime,
test, migration, dataset, provider, or deployment change.

- [x] **P1-1 closed — causal decision snapshot vs `NEXT_BAR_OPEN`.**
      D129's single snapshot both claimed prefix invariance and carried
      risk geometry requiring `k+1.open`, which is not mechanically
      coherent. §4 now freezes two stages: `HistoricalDecisionSnapshot`
      (Stage A, at `C_k`, may use only candles `<= k` and must not
      consume any field of `k+1` or later) and `HistoricalOutcomeSetup`
      (Stage B, created only afterwards, receiving the immutable snapshot
      plus the `NEXT_BAR_OPEN` reference entry alone, where `risk-v0.3`
      is evaluated). Prefix invariance applies to Stage A only.
      Terminology is aligned throughout (§8, §14.1). Frozen tests:
      mutating `k+1` H/L/C/V or any later candle alters neither the
      snapshot nor the risk geometry; changing only `k+1.open` may alter
      risk geometry but never the strategy decision or `AUTO` selection.
- [x] **P1-2 closed — outcome eligibility / target-state reconciliation.**
      D129 simultaneously said a missing `k+1` was outcome-ineligible,
      that every target was `INSUFFICIENT_DATA`, and that target states
      sum to `outcome_eligible`. §10.3 now freezes stable eligibility
      reasons (`REFERENCE_ENTRY_UNAVAILABLE`,
      `RISK_SCENARIO_UNAVAILABLE`, `HISTORICAL_NEWS_UNSUPPORTED`);
      ineligible observations stay in the population and in coverage,
      enter `outcome_ineligible`, and have **absent** target outcomes
      contributing no target-state counts and no denominator.
      Target-level `INSUFFICIENT_DATA` is reserved for otherwise-eligible
      observations whose future evidence is incomplete. §10.5 freezes two
      mutually-possible reconciliation equations.
- [x] **P1-3 closed — date/time window breakdown.** §15 adds date/time
      window as a required breakdown/filter dimension, and §14.1 freezes
      a deterministic `HistoricalObservation` record retaining
      `analysis_candle_open_time`, `analysis_reference_time`,
      `entry_time` and `expires_at` in UTC. Aggregates derive from that
      stream, so arbitrary sub-windows can be aggregated later without
      rerunning the evaluation or changing any strategy decision. Fixed
      UTC calendar-year breakdowns (2022/2023/2024) are optional and
      explicitly not a substitute for per-observation timestamps. No A12
      UI was built.
- [x] **P1-4 closed — partial-horizon observation.** The claim that
      `SCALPING` + `H4`/`D1` is structurally unresolvable is **removed**;
      it was an artifact of Phase 7's base-candle scan, not an absence of
      evidence. §5.3 freezes the v0.2 rule: when expiry precedes the
      first complete base candle, resolve deterministically from
      authoritative lower-timeframe candles over
      `[entry_time, expires_at]` — outcome evidence only, never
      recomputing features/strategy/routing/risk. Full coverage resolves;
      incomplete coverage is `INSUFFICIENT_DATA`.
      `structurally_unresolvable` is reserved for the case where no
      accepted granularity can represent the horizon, which with `M1`
      available is expected to be **zero** in v0.2. Counts, tests and
      report language updated.
- [x] **P2-1 closed — finest-first lower-timeframe preference.** Verified
      against the source: `_resolve_ambiguous()` returns on the first
      fully-covering candidate — including when that candidate is itself
      ambiguous — and does not descend further, so coarse-first would
      forfeit resolution. §9.4 freezes the finest-first map
      (`D1 -> (M1, M5, M15, M30, H1, H4)` ... `M1 -> ()`), usable only
      when temporal coverage and accepted OHLC-consistency checks pass,
      with fall-through to the next candidate otherwise. Phase 7's frozen
      map is untouched.
- [x] **P2-2 closed — manual NEWS population semantics.** §17.2 freezes
      exact behaviour: manual `NEWS` still creates candidate
      opportunities with `analysis status = UNAVAILABLE`, stable reason
      `HISTORICAL_NEWS_UNSUPPORTED`, `selected_strategy_family = NEWS`,
      no directional decision, no risk scenario,
      `outcome_eligible = false`, no target outcomes and no `TP-vs-SL`
      contribution — while remaining visible in
      `total_candidate_opportunities`, `analysis_unavailable` and
      `outcome_ineligible` so coverage stays honest. `AUTO` uses the
      accepted `NewsRoutingContext` (`UNAVAILABLE`,
      `eligible_for_auto = false`, `HISTORICAL_NEWS_UNSUPPORTED`) and is
      labeled `AUTO_NEWS_UNAVAILABLE`. The accepted router is not
      modified.
- [x] **P2-3 closed — deterministic report vs `generated_at`.** §14.2/
      §14.3 split `HistoricalEvaluationReportCore` (deterministic
      canonical content) from an optional
      `HistoricalEvaluationEnvelope` carrying non-authoritative
      `generated_at`. `evaluation_identity` and every hash use **CORE
      only**; the byte-identical reproducibility assertion applies to
      CORE only; `generated_at` influences no identity, metric or hash,
      and may be omitted entirely.

## D129 open questions — now frozen decisions (§21)

- [x] **A — dataset window.** One uniform window for all seven
      timeframes, `2022-01-01Z` to `2025-01-01Z`; `M1` is **not**
      shortened. `M1` volume is handled by streaming/chunking/bounded
      memory — an engineering optimization only, semantics identical.
- [x] **B — `AMBIGUOUS`.** Accepted; excluded from `TP-vs-SL` rather than
      coerced into a loss. `backtest-v0.1` unchanged.
- [x] **C — lower-timeframe map.** Finest-first, per §9.4.
- [x] **D — structurally unresolvable.** Replaced by the partial-horizon
      rule, §5.3.
- [x] **E — signal-strength bins.** Out of scope for v0.2; bins removed.
- [x] **F — historical NEWS.** `UNSUPPORTED` accepted.

## D131 final hardening — findings closed

Final external review returned **P0 = 0 / P1 = 4 / P2 = 1**. All five are
closed below. D131 is documentation only.

- [x] **P1-1 closed — F-1 resolved without touching Phase 7.** D130's
      proposal to inject a `timeframe_seconds` mapping into
      `resolve_target()` is **rejected**: `services/engine/app/backtest`
      is an explicitly frozen legacy production path listed in
      `_FROZEN_LEGACY_PRODUCTION_PATHS`, asserted by six research guard
      modules and pinned by
      `services/engine/tests/test_historical_guard_scope.py`. Changing it
      would break those guards or force a baseline-SHA move. Instead,
      `historical-outcome-policy-v0.2` **owns its own seven-timeframe
      resolver** in `historical_evaluation/outcomes.py`, using the
      accepted `TIMEFRAME_SECONDS_V2`, importing no Phase 7 private
      functions, never monkey-patching `TIMEFRAME_SECONDS`, and never
      mutating Phase 7. A mechanical **parity contract** (§9.3.1) requires
      exact agreement with `resolve_target()` on nine shared cases over
      `M15`/`H1`/`H4`, with exactly three permitted divergences
      (`AMBIGUOUS`, expanded timeframes, partial horizon) and no others.
- [x] **P1-2 closed — two evidence-validation modes.** D130 wrongly
      required partial-horizon evidence to reconstruct a base candle that
      does not exist yet. §5.3.2 now separates **Mode A**
      (full-base-candle ambiguity escalation — retains Phase 7's exact
      OHLC-reconstruction rule) from **Mode B** (partial horizon —
      requires exact interval coverage: first open == `entry_time`, last
      close == `expires_at`, canonical spacing, no gaps, no overlap, same
      symbol/provider, exact expected count; finest timeframe that
      represents the interval exactly, preferring `M1`). Any shortfall is
      `INSUFFICIENT_DATA`.
- [x] **P1-3 closed — population denominators fixed.** Warm-up exclusions
      are no longer both "not opportunities" and summed into
      `total_candidate_opportunities`. §10.5 freezes a **pre-opportunity
      tier** (`total_evaluation_slots = warmup_excluded +
      warmup_excluded_gap + total_candidate_opportunities`, an optional
      diagnostic) separate from the decision-opportunity tier
      (`total_candidate_opportunities = analysis_unavailable +
      analysis_available`). Warm-up exclusions stay auditable and
      reported but never enter the Signal Coverage or `TP-vs-SL`
      denominators.
- [x] **P1-4 closed — risk rejection is not risk unavailable.** §10.3.1
      freezes Stage-B classification: no `NEXT_BAR_OPEN` =>
      `REFERENCE_ENTRY_UNAVAILABLE`; a directional `risk-v0.3` plan with
      all required fields => `outcome_eligible`; a legitimate
      non-actionable plan (risk direction `NO_TRADE` and/or an accepted
      reason such as `ATR_TOO_SMALL` / `STOP_TOO_WIDE`) =>
      **`RISK_REJECTED`**, preserving the exact accepted reason code —
      analysis available, strategy directional, risk **evaluated
      successfully**, outcome ineligible. Strategy `NO_TRADE` stays
      `strategy_no_trade` and is never misclassified as `RISK_REJECTED`;
      manual NEWS stays `HISTORICAL_NEWS_UNSUPPORTED`.
      `RISK_SCENARIO_UNAVAILABLE` is removed as a routine bucket.
- [x] **P2-1 closed — mechanical bar inclusion.** Ambiguous
      "half-open `[entry_time, expires_at]`" wording removed. §5.3.1
      freezes inclusion as `candle.open_time >= entry_time AND
      candle.close_time <= expires_at`, with exact partial-horizon
      coverage requiring `first.open_time == entry_time` and
      `last.close_time == expires_at`.

## Required external review — D131 additions

- [ ] Confirm A10 owning its resolver is the right resolution, and that
      the §9.3.1 parity contract is strong enough to prevent silent
      semantic drift from `backtest-v0.1`.
- [ ] Confirm Phase 7 and its tests remain byte-identical and every
      historical research guard stays green, with no baseline SHA moved.
- [ ] Confirm Mode A / Mode B evidence validation is correct and complete.
- [ ] Confirm reconciliation equations (1)-(7) in §10.5 are mutually
      possible, exhaustive, and mutually exclusive.
- [ ] Confirm `RISK_REJECTED` semantics, and that removing
      `RISK_SCENARIO_UNAVAILABLE` leaves no unrepresentable failure mode.
- [ ] Confirm `Signal Coverage = outcome_eligible /
      total_candidate_opportunities` matches the accepted A7 concept.

## Final acceptance gate — still OPEN after D131

D130 and D131 closed the findings from two external review rounds, but
A10A is **not** accepted by either hardening pass.

- [ ] *(external review)* Independent re-read of the hardened design
      against the accepted A7 metric contract and the accepted A8/A9
      runtime.
- [ ] *(external review)* Confirm the two-stage causal model (§4) is
      sufficient and that prefix invariance on Stage A alone is the right
      guarantee.
- [ ] *(external review)* Confirm the reconciliation equations (§10.5)
      are mutually possible and complete.
- [ ] *(external review)* Confirm F-1's resolution (A10-owned resolver)
      and the Phase 7 parity contract.
- [ ] *(external review)* Final PASS/FAIL with P0/P1/P2 counts.
- [ ] *(external review)* A10A may then be marked `DONE / ACCEPTED`, and
      only then may A10B implementation be unlocked.
