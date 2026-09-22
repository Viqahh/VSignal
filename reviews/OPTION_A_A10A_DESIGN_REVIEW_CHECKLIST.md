# A10A — Historical Signal Evaluation v2 Design Review Checklist

*(D129 submission -> D130/D131 hardening -> D132 acceptance)*

**A10A is `DONE / ACCEPTED` (D132).** D129 froze the design, D130 and
D131 closed two external-review rounds, and D132 reconciled the stale
D129-era wording in this checklist and accepted the final D131 design.

**A10A acceptance is a DESIGN acceptance only. A10 runtime has not
started, no historical evaluation was run, and no historical performance
result exists.** A10 overall is **not** complete.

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

## External review against the FINAL D131 design (reconciled D132)

This section was originally written against D129 and contained several
statements that the final D131 design superseded. **D132 reconciles it.**
Every item below describes the final accepted design, and each `[x]` is
checked only where the final design genuinely supports it. Superseded
D129-era wording is called out explicitly rather than silently deleted.

### Evidence-class correctness
- [x] `evidence_class = HISTORICAL_SIMULATED` is a fixed `Literal` on
      every output and cannot be set to `FORWARD_OBSERVED`.
- [x] No A10 output can be read as forward-observed, actual trading, or
      realized-account performance.
- [x] `HISTORICAL_SIMULATED` and `FORWARD_OBSERVED` are never pooled.

### Historical population definition
- [x] The opportunity tuple (§5.1) is the right unit of measurement.
- [x] Warm-up exclusions are counted and auditable, never silently
      dropped — and, per D131, they sit in the **pre-opportunity tier**
      (`total_evaluation_slots`) rather than inside
      `total_candidate_opportunities` (§10.5).
- [x] Opportunity identity (§5.4) genuinely prevents duplicate inflation.
- [x] Excluding `selected_strategy_family` from identity is correct — it
      is an output of routing, not an input.
- [x] AUTO and manual populations are correctly kept separate (§5.5).
- [x] **(Superseded D129 wording — "structurally unresolvable
      combinations are handled honestly".)** D131 establishes that
      `SCALPING` on `H4`/`D1` is **not** inherently structurally
      unresolvable; that was an artifact of Phase 7's base-candle scan.
      Partial-horizon lower-timeframe observation applies (§5.3), and the
      expected `structurally_unresolvable` count in
      `historical-evaluation-v0.2` is **0**, the category being retained
      only as a defensive bucket.

### Denominator semantics
- [x] `TP-vs-SL Win Rate = tp_hits / (tp_hits + sl_hits)` preserved
      exactly.
- [x] `NO_TRADE`, `UNAVAILABLE`, `OPEN`, `EXPIRED`, `AMBIGUOUS`,
      `INSUFFICIENT_DATA` and every outcome-ineligible observation are
      excluded from that denominator.
- [x] Zero denominator yields `null`/unavailable — never `0%`, `100%`,
      `NaN`, or a division by zero.
- [x] TP1/TP2/TP3 have separate statistics and separate denominators.
- [x] The metric is never labeled accuracy, probability, or confidence.
- [x] `Signal Coverage = outcome_eligible / total_candidate_opportunities`
      (§10.6); `total_evaluation_slots` is never its denominator.

### Sample-size semantics
- [x] Every rate is structurally paired with its sample size (§14.2).
- [x] A rate cannot be emitted or transported without its `n`.
- [x] Population and coverage counts (§10.4) are sufficient to audit every
      rate.
- [x] The reconciliation equations (§10.5, equations 1-7) are strong
      enough to catch miscounting, and are mutually exclusive and
      exhaustive.

### Dataset boundaries
- [x] The frozen window `2022-01-01Z .. 2025-01-01Z` consumes neither the
      2025 protected model performance nor the 2026 external holdout.
- [x] Fresh authoritative Binance acquisition; no protected research
      dataset or result is consumed.
- [x] Gaps are exposed, never filled/interpolated/forward-filled/
      synthesized, and no provider substitution is permitted; series are
      partitioned into contiguous validated segments (§6.3).
- [x] Dataset hashing and canonical ordering are deterministic.
- [x] **(Superseded D129 wording — "`M1` volume is acceptable, or a
      narrower `M1` sub-window must be frozen".)** The final accepted
      decision is the **full uniform 2022-2024 window for all seven
      timeframes**; `M1` is **not** narrowed. `M1` volume is handled by
      streaming/chunking/bounded-memory aggregation, an engineering
      concern with identical semantics (§21 decision A).

### No-lookahead guarantees
- [x] The two-stage timeline in §4 is complete and correct.
- [x] Prefix invariance on **Stage A** is a sufficient mechanical proof of
      decision causality.
- [x] **(Superseded D129 wording — "no future candle can influence
      features, selection, signal, risk, or eligibility".)** That is
      wrong without qualification, because the historical reference entry
      is `k+1.open`. The final accepted requirement is:
      **(a)** no future candle influences Stage A;
      **(b)** only `k+1.open` may influence Stage B risk geometry;
      **(c)** `k+1.high/low/close/volume` and all later candles influence
      neither Stage A nor Stage B;
      **(d)** later candles belong only to Stage C outcome evidence.
- [x] Outcome evaluation strictly follows snapshot production
      (Stage A -> Stage B -> Stage C).

### Entry / reference policy
- [x] Reusing the Phase 7 `NEXT_BAR_OPEN` **policy** is semantically
      correct for A10.
- [x] The missing-next-bar and gap paths never substitute a price;
      `REFERENCE_ENTRY_UNAVAILABLE` is recorded instead.
- [x] `Decimal` arithmetic is preserved end to end.
- [x] The divergence from the live `ReferenceQuote` path (§8) is labeled
      clearly enough that the simulated entry is never read as a user
      fill.

### Outcome resolution
- [x] The six target states and the transition table (§9.2) are complete.
- [x] TP1/TP2/TP3 resolve independently against the same stop.
- [x] No ambiguity is ever resolved by guess, model, or LLM.
- [x] Bar inclusion is frozen mechanically — `open_time >= entry_time AND
      close_time <= expires_at` (§5.3.1) — with no ambiguous bracket
      notation.
- [x] **Mode A** (complete base candle) requires exact lower-timeframe
      reconstruction of the base OHLC; **Mode B** (partial horizon) does
      **not** require reconstruction of an unfinished base candle and
      instead requires exact interval coverage (§5.3.2). Incomplete
      authoritative coverage is `INSUFFICIENT_DATA`.
- [x] Lower-timeframe evidence never recomputes features, strategy,
      `AUTO`, or risk.

### Phase 7: frozen, with an A10-owned resolver
- [x] **(Superseded D129 wording — "reusing
      `app.backtest.barriers.resolve_target()` is correct, and no second
      resolver is introduced".)** That is not achievable: Phase 7
      resolves interval seconds from the frozen **v1 three-timeframe**
      `TIMEFRAME_SECONDS`, and `services/engine/app/backtest` is an
      explicitly frozen legacy production path in
      `_FROZEN_LEGACY_PRODUCTION_PATHS`. The final accepted position is:
      - **Phase 7 remains frozen and byte-identical**; `resolve_target()`
        is not modified and no guard baseline is altered;
      - **A10 owns the `historical-outcome-policy-v0.2` resolver** in
        `historical_evaluation/outcomes.py`, using
        `TIMEFRAME_SECONDS_V2`;
      - **Phase 7 parity is mandatory** on the nine shared non-divergent
        cases over `M15`/`H1`/`H4` (§9.3.1);
      - **only the three accepted divergence classes** are permitted.
- [x] **Divergence 1** — first-class `AMBIGUOUS` instead of Phase 7's
      `AMBIGUOUS_SL_FIRST`/`LOSS` collapse is the right product semantic;
      its effect on the reported win rate versus the research convention
      is acceptable and clearly disclosed (§9.4).
- [x] **Divergence 2** — expanded `M1`/`M5`/`M30`/`D1` support, with the
      finest-first lower-timeframe map (§9.4) and irreducible `M1`
      ambiguity resolving honestly to `AMBIGUOUS`.
- [x] **Divergence 3** — partial-horizon resolution (§5.3).
- [x] No other semantic divergence is permitted, and an implementation
      that cannot prove parity fails review.
- [x] `backtest-v0.1` is provably unmodified and its `win_rate` field is
      not reinterpreted.
- [x] A separate `historical-outcome-policy-v0.2` is justified rather than
      reusing or extending `backtest-v0.1`.

### Risk semantics (D131)
- [x] `REFERENCE_ENTRY_UNAVAILABLE` is used when `NEXT_BAR_OPEN` does not
      exist.
- [x] `RISK_REJECTED` covers a directional strategy decision whose
      accepted `risk-v0.3` evaluation returns a legitimate non-actionable
      result (e.g. `ATR_TOO_SMALL`, `STOP_TOO_WIDE`), preserving the exact
      accepted risk reason. It means analysis available, strategy
      directional, risk **evaluated successfully**, outcome ineligible —
      **not** risk provider/runtime unavailable.
- [x] Strategy-level `NO_TRADE` remains distinct from `RISK_REJECTED`.
- [x] Manual NEWS unsupported remains distinct from both.
- [x] `RISK_SCENARIO_UNAVAILABLE` is not used as a routine bucket.

### AUTO replay semantics
- [x] The accepted priority order and select-once/evaluate-once semantics
      are preserved.
- [x] A selected family's `NO_TRADE` never falls through.
- [x] `router_version`, `selection_reason`, `news_status`,
      `news_degradation_reason`, requested and selected families are all
      recorded.
- [x] AUTO is never collapsed into an opaque bucket hiding what executed.
- [x] No LLM participates in historical routing.

### NEWS historical availability
- [x] The `UNSUPPORTED` disposition (§17) and its four reasons are sound.
- [x] Manual NEWS historical metrics are absent — not fabricated and not
      emitted as a misleading zero — while the opportunities stay visible
      in coverage (§17.2).
- [x] The `AUTO_NEWS_UNAVAILABLE` labeled population is the right
      fallback, and that label travels with the numbers.
- [x] Such AUTO results can never be read as a full-NEWS historical
      replay.
- [x] The upgrade path is a genuinely separate future review.

### Version provenance
- [x] The frozen identities in §3 are correct and sufficient.
- [x] `historical-evaluation-v0.2` is properly distinct from
      `backtest-v0.1`.
- [x] Every observation carries feature/strategy/risk/router/outcome/
      dataset provenance.

### Breakdown dimensions and temporal identity
- [x] The dimensions in §15 are sufficient for honest presentation.
- [x] Date/time window is a required breakdown dimension, satisfied by
      the retained `HistoricalObservation` stream (§14.1) so arbitrary
      UTC sub-windows aggregate later without rerunning or changing any
      decision.
- [x] Both requested and selected strategy identity survive aggregation.
- [x] No global "VSignal accuracy" number is produced at any level.
- [x] Breakdown sums reconcile to totals.

### Determinism
- [x] The requirements in §12 are sufficient for byte-identical
      reproducibility.
- [x] The reproducibility assertion applies to `ReportCore`; the optional
      envelope's `generated_at` influences no identity, metric, or hash
      (§14.3).
- [x] `evaluation_identity` excludes wall-clock input.
- [x] Provider response ordering can never become authoritative.

### Protected-research isolation
- [x] R2C / Phase 12B / 2025 / 2026 remain untouched by this design.
- [x] A10 cannot consume a protected dataset or result.
- [x] The structural import guard (§20 test 27) is sufficient, and the
      historical research guards stay green with no baseline SHA moved
      (§20 test 32).
- [x] Unlocking A10 is correctly **not** treated as authorization to
      resume predictive-model research.

### Non-profitability claims
- [x] No profitability, expected-return, validated-edge, or realized-P&L
      claim is made or implied.
- [x] Any retained simulated R/economic statistic is explicitly labeled
      simulated and secondary, with no optimization against it.
- [x] `SYSTEMATIC_QUANT` is not renamed an AI/ML/validated-edge strategy.
- [x] **(Superseded D129 wording — "bins, if used, are predeclared".)**
      Signal Strength is not presented as a probability, and
      signal-strength bins are **OUT OF SCOPE** for
      `historical-evaluation-v0.2` — there is no "if used" ambiguity
      (§18). A later separately-reviewed version may add predeclared bins
      before seeing that version's results.

### Scope discipline
- [x] No `FORWARD_OBSERVED` work is designed here (A11).
- [x] No Performance UI is designed here (A12).
- [x] **(Superseded D129 wording — the package "forks nothing".)** The
      final accepted boundary (§13) is:
      - features, strategy formulas, the `AUTO` router and risk formulas
        are **reused by import**, never forked;
      - **Phase 7 is not modified**;
      - A10 owns **only** the separately-versioned historical
        outcome-policy logic required by the three accepted divergences;
      - **no private Phase 7 implementation function** (`_scan`,
        `_covering_slice`, `_resolve_ambiguous`) is imported, copied, or
        depended on, and `TIMEFRAME_SECONDS` is never monkey-patched.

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

## Required external review — D131 additions (confirmed D132)

- [x] A10 owning its resolver is the right resolution, and the §9.3.1
      parity contract is strong enough to prevent silent semantic drift
      from `backtest-v0.1`.
- [x] Phase 7 and its tests remain byte-identical and every historical
      research guard stays green, with no baseline SHA moved — proven
      mechanically in D131 and re-proven in D132.
- [x] Mode A / Mode B evidence validation is correct and complete.
- [x] Reconciliation equations (1)-(7) in §10.5 are mutually possible,
      exhaustive, and mutually exclusive.
- [x] `RISK_REJECTED` semantics are correct, and removing
      `RISK_SCENARIO_UNAVAILABLE` leaves no unrepresentable failure mode
      (it may return only if a genuinely distinct deterministic failure
      mode is later identified and justified).
- [x] `Signal Coverage = outcome_eligible / total_candidate_opportunities`
      matches the accepted A7 concept — "the proportion of decision
      opportunities that actually produced an actionable,
      outcome-eligible signal".

## D132 — final review verdict and acceptance

Final design source review of D131:

```
Architecture / semantics : PASS
P0 = 0
P1 = 0
P2 = 0
```

The one D131-era P2 was documentation consistency only — this
checklist's original "Required external review" section still carried
D129-era statements contradicting the final design. That is reconciled
above (six superseded statements are called out explicitly). **No runtime
design change was requested or made.**

### Accepted final A10A protocol

- [x] **Evidence-class contract accepted** — `HISTORICAL_SIMULATED` only,
      never `FORWARD_OBSERVED`.
- [x] **Causal model accepted** — three stages: Stage A
      `HistoricalDecisionSnapshot` (candles `<= k` only, prefix
      invariance), Stage B `HistoricalOutcomeSetup` (`k+1.open` only,
      `risk-v0.3` evaluated here), Stage C outcome evidence.
- [x] **Dataset protocol accepted** — `historical-dataset-v0.1`, uniform
      `2022-01-01T00:00:00Z` inclusive to `2025-01-01T00:00:00Z`
      exclusive across all seven timeframes.
- [x] **`NEXT_BAR_OPEN` divergence accepted** — the simulated reference
      entry is not a user fill, and the divergence from the live
      `ReferenceQuote` path is labeled.
- [x] **A10-owned outcome resolver accepted** —
      `historical_evaluation/outcomes.py`, `TIMEFRAME_SECONDS_V2`, no
      private Phase 7 imports, no monkey-patching, Phase 7 unmodified.
- [x] **Phase 7 parity contract accepted** — exact parity on the nine
      shared non-divergent cases over `M15`/`H1`/`H4`; exactly three
      divergence classes (first-class `AMBIGUOUS`, expanded
      `M1`/`M5`/`M30`/`D1`, partial-horizon) and no others.
- [x] **First-class `AMBIGUOUS` accepted** — excluded from the `TP-vs-SL`
      denominator rather than coerced into a loss.
- [x] **Partial-horizon policy accepted** — Mode A / Mode B evidence
      validation, mechanical bar inclusion, incomplete coverage =>
      `INSUFFICIENT_DATA`, expected `structurally_unresolvable` = 0.
- [x] **Population equations accepted** — §10.5 equations 1-7, mutually
      exclusive and exhaustive; warm-up exclusions auditable but not
      decision opportunities.
- [x] **Risk rejection semantics accepted** —
      `REFERENCE_ENTRY_UNAVAILABLE` vs `RISK_REJECTED` (risk evaluated
      successfully, outcome ineligible) vs strategy `NO_TRADE` vs manual
      NEWS, all distinct.
- [x] **`TP-vs-SL` denominator accepted** —
      `tp_hits / (tp_hits + sl_hits)` per target level, with the full
      exclusion set and `null` on a zero denominator.
- [x] **Signal Coverage denominator accepted** — `outcome_eligible /
      total_candidate_opportunities`, never `total_evaluation_slots`.
- [x] **Sample-size semantics accepted** — every rate structurally paired
      with its `n`.
- [x] **Temporal breakdown / observation stream accepted** — date/time
      window as a required dimension over the retained
      `HistoricalObservation` records.
- [x] **NEWS historical `UNSUPPORTED` disposition accepted** — manual
      NEWS metrics absent, not fabricated.
- [x] **`AUTO_NEWS_UNAVAILABLE` accepted** — explicitly labeled, never
      equivalent to a full-NEWS replay.
- [x] **Deterministic `ReportCore` accepted** — identity and hashes over
      CORE only; `generated_at` non-authoritative.
- [x] **Protected research isolation accepted** — R2C / Phase 12B / 2025
      / 2026 untouched; unlocking A10 is not authorization to resume
      predictive-model research.
- [x] **Claim boundaries accepted** — no profitability or validated-edge
      claim, `SYSTEMATIC_QUANT` not renamed, Signal Strength not a
      probability, signal-strength bins out of scope for v0.2, no global
      "VSignal accuracy" number.

### Final acceptance gate — CLOSED (D132)

- [x] *(external review)* Independent read of the final D131 design
      against the accepted A7 metric contract and the accepted A8/A9
      runtime.
- [x] *(external review)* Two-stage causal model confirmed sufficient,
      with prefix invariance on Stage A the correct guarantee.
- [x] *(external review)* Reconciliation equations confirmed mutually
      possible and complete.
- [x] *(external review)* F-1 resolved — A10 owns its resolver; Phase 7
      stays frozen and byte-identical.
- [x] *(external review)* Final determination: **PASS**, P0=0/P1=0/P2=0.
- [x] **A10A — Historical Signal Evaluation v2 design = `DONE /
      ACCEPTED`.**
- [x] **A10B implementation is `UNLOCKED / NEXT`** — and is **not**
      started. A10 overall remains `ACTIVE`, not complete.
