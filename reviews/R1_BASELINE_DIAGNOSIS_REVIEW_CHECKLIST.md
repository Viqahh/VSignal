# R1 Baseline Diagnosis Review Checklist

Prompt: `prompts/R1_BASELINE_DIAGNOSIS_PROMPT.md`
Evidence: `services/engine/research/baseline_diagnosis/results/`

## Status transition
- [ ] Phase 0–8 recorded DONE; `baseline-eval-v0.2 = NOT_SUPPORTED` recorded as
      a valid negative research result, not an implementation failure.
- [ ] `docs/ROADMAP.md` Phase 7 table row corrected to `DONE` (was
      `REVIEW_PENDING`); no Phase 7 code changed.
- [ ] Phase 9 remains LOCKED/FUTURE.

## Frozen contracts preserved
- [ ] `git diff a6382c16 -- services/engine/app services/engine/alembic` is
      empty.
- [ ] `features-v0.1` / `trend-baseline-v0.1` / `risk-v0.1` / `backtest-v0.1` /
      `baseline-eval-v0.2` / `mirror-direction-v0.1` unmodified.
- [ ] Phase 8 evidence files (`research/phase8/results/`) unchanged — except
      the D54 leakage-audit path bug fix, which is its own separate commit
      that does not alter any committed Phase 8 number or disposition.
- [ ] No Phase 8 result regenerated under altered logic.

## Diagnosis protocol identity
- [ ] `research/baseline_diagnosis/protocol.py`:
      `DIAGNOSIS_VERSION = "baseline-diagnosis-v0.1"`; discovery window equals
      the accepted v0.2 outer window; frozen holdout
      `2026-01-01T00:00:00Z .. 2026-09-01T00:00:00Z` (end exclusive) exactly
      abuts the discovery window's end.
- [ ] All predeclared bucket boundaries fixed before any result was seen:
      score `4..8`, strength `50/62/75/87/100`, ADX bins, risk-distance/ATR bps
      bins, R/ATR bins, resolutions, the 16 contribution IDs, the 5 allowed
      2-D interactions.
- [ ] `MIN_DIAGNOSTIC_COUNT = 100`, `MIN_CANDIDATE_COUNT = 1000`.
- [ ] Holdout guard: R1 research code refuses any diagnostic timestamp
      on/after `2026-01-01T00:00:00Z`
      (`research/baseline_diagnosis/protocol.reject_holdout_timestamp`), with
      a passing/failing test.

## Reconciliation with accepted Phase 8
- [ ] Local raw snapshot content hashes verified against the committed
      `DATASET_MANIFEST.json` before reuse.
- [ ] The accepted `baseline-eval-v0.2` evaluation is reproduced from the R1
      collector's own `SymbolRun`s (never a redundant second full segmented
      backtest) and diffed byte-for-byte against the committed
      `BASELINE_EVALUATION.json`: accepted-signal count `== 186158`, per-TP
      evaluated counts, and BASE net expectancy all exact-match.
- [ ] Per predeclared dimension (timeframe / symbol / side / abs score),
      subgroup evaluated-signal sums reconcile to the overall evaluated count,
      per TP policy.
- [ ] Any reconciliation failure → R1 = BLOCKED, no subgroup analysis run.

## Collector integrity
- [ ] Every `TargetOutcome` (outcome / resolution / gross R / net R) is taken
      verbatim from the accepted `BacktestTrade` — Phase 7's own outcome logic
      is never recomputed.
- [ ] Re-derived `SignalDecision` / `RiskDecision` (raw_score, technical_score,
      signal_strength, stop, risk_distance, reference_entry) are asserted
      identical to the accepted `BacktestTrade`; a mismatch raises
      `CollectorError`.
- [ ] `risk_distance_bps = risk_distance / reference_entry * 10000` and
      `atr_bps = atr14 / reference_entry * 10000` are exact Decimal formulas.
- [ ] `cost_drag_r = gross_r - net_r`; `None` for `INSUFFICIENT_DATA`, never a
      negative-only artifact.

## Predeclared diagnostics (§10-§19)
- [ ] Only the predeclared dimensions A-M are computed; no dynamically
      invented cut after seeing results.
- [ ] Only the 5 predeclared 2-D interactions are computed.
- [ ] Score-monotonicity verdict (YES/NO/MIXED) stated with numeric evidence,
      overall and by timeframe; signal_strength not interpreted as a
      calibrated probability.
- [ ] Cost-to-risk diagnosis: risk_distance_bps vs cost_drag_r, by bin and by
      timeframe, with an explicit YES/NO/MIXED verdict.
- [ ] Frequency diagnosis per timeframe (accepted signals, per-day rate, share,
      gross/net expectancy, median bps, median cost drag, expired rate);
      frequency itself not called "bad".
- [ ] Rule-contribution diagnosis is descriptive only — no causal claim from
      overlapping rules.
- [ ] Expiry diagnosis: near-flat vs meaningfully adverse, per timeframe/TP;
      no horizon changed.
- [ ] Gap/ambiguity diagnosis: STOP_GAP / TARGET_GAP_CAPPED /
      AMBIGUOUS_SL_FIRST / LOWER_TIMEFRAME_TARGET / LOWER_TIMEFRAME_STOP
      counts, shares, expectancy; Phase 7's outcome policy not modified.
- [ ] Sample-size flags (`LOW_SAMPLE` < 100) applied consistently; no
      significance claim implied.

## Candidate hypotheses (§20-§22)
- [ ] At most 3 candidates; each states exact rule, version impact, discovery
      sample size, discovery gross/net expectancy, cross-symbol/cross-year
      consistency, and a selection-bias warning.
- [ ] No candidate combines more than two changes.
- [ ] No candidate called profitable or validated.
- [ ] `PRIMARY` requires ≥1000 discovery trades, ≥3 symbols improved, ≥2
      calendar years positive, and no single-side isolation.
- [ ] No candidate implemented (no new strategy/risk/backtest code, no version
      bump performed in R1).

## Holdout protection (§23)
- [ ] No acquisition request references any date in
      `[2026-01-01, 2026-09-01)` or later.
- [ ] A runtime guard and tests exist proving R1 refuses such timestamps.

## Tests / audit
- [ ] `ruff check .` clean; full `pytest -q` green (incl. the new
      `tests/baseline_diagnosis/` suite); no live Binance in CI.
- [ ] `git diff a6382c16 -- services/engine/app services/engine/alembic` empty
      at completion.
- [ ] No new dependency.

## Git / CI
- [ ] Leakage-audit bug fix (`c1684de`) is its own commit, separate from R1.
- [ ] R1 delivery is a new commit (`research: diagnose VSignal baseline
      failure`), not an amend of any prior accepted commit.
- [ ] Pushed to `origin/main`; CI green.
- [ ] Phase 9 not begun.
