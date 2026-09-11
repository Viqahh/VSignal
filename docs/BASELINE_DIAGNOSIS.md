# Baseline Diagnosis — `baseline-diagnosis-v0.1` (Research Interlude R1)

Phase 8's `baseline-eval-v0.2` was externally reviewed and accepted as a valid
**`NOT_SUPPORTED`** result (see [`BASELINE_EVALUATION.md`](BASELINE_EVALUATION.md)).
That finding is scientifically valid and is **not** reinterpreted here as an
implementation failure. This research interlude (R1) asks a narrower question:

> Why does the frozen `trend-baseline-v0.1` baseline's small pre-cost edge
> disappear after realistic modeled execution costs, and which *predeclared
> diagnostic subgroups* deserve consideration for a future `trend-baseline-v0.2`
> / `risk-v0.2` candidate?

R1 is **diagnosis and candidate design only**. It implements no new strategy,
touches no production contract, and does not begin Phase 9.

## Scope discipline

- Frozen: `features-v0.1`, `trend-baseline-v0.1`, `risk-v0.1`, `backtest-v0.1`,
  `baseline-eval-v0.2`, `mirror-direction-v0.1`. R1 never modifies any of them
  and never regenerates Phase 8 results under altered logic.
- The already-committed Phase 8 v0.2 evidence
  (`research/phase8/results/baseline-eval-v0.2/`) is treated as immutable.
- **Discovery vs. holdout.** The 2022–2025 dataset is discovery data — its
  results have already been observed, so nothing found here is out-of-sample
  evidence. A frozen future holdout,
  `2026-01-01T00:00:00Z` .. `2026-09-01T00:00:00Z` (end exclusive), is reserved
  now, before any v0.2 candidate exists, and R1 research code refuses any
  diagnostic input timestamped on/after the holdout start
  (`research/baseline_diagnosis/protocol.reject_holdout_timestamp`).

## What R1 does

`research/baseline_diagnosis/`:

- `protocol.py` — frozen `baseline-diagnosis-v0.1` identity: discovery window
  (= the accepted `baseline-eval-v0.2` outer window), the frozen holdout, every
  predeclared bucket boundary (score 4-8, ADX bins, risk-distance/ATR bps bins,
  R/ATR bins, resolutions, contribution IDs, the 5 allowed 2-D interactions),
  and the sample-size guardrails (`MIN_DIAGNOSTIC_COUNT=100`,
  `MIN_CANDIDATE_COUNT=1000`).
- `collector.py` — replays the accepted Phase 3→4→5 pipeline over the same
  Phase 8 v0.2 segmented snapshots to *re-derive* the `FeatureRow` /
  `SignalDecision` / `RiskDecision` context `BacktestTrade` intentionally does
  not persist, and asserts the replay reproduces each accepted trade's
  identity exactly. Every `TargetOutcome` (WIN/LOSS/EXPIRED/INSUFFICIENT_DATA,
  resolution, gross R, net R) is taken verbatim from the accepted
  `BacktestTrade` — Phase 7's own outcome logic is never recomputed.
- `analysis.py` — Decimal-exact bucket/interaction statistics built on the
  same `group`/`metric_row` Phase 8 uses; score-monotonicity, cost-to-risk,
  frequency, rule-contribution, expiry, and gap/ambiguity diagnoses; candidate
  ranking (`PRIMARY` / `SECONDARY` / `REJECT`).
- `verify.py` — mandatory reconciliation: hash-verifies the reused raw
  snapshots against the committed manifest, reproduces the accepted
  `baseline-eval-v0.2` evaluation from the collector's own runs (no second
  redundant backtest), and diffs it byte-for-byte against the committed
  `BASELINE_EVALUATION.json`. Any mismatch = R1 `BLOCKED`.
- `report.py` — orchestrates reconcile → collect → diagnose → ≤3 candidate
  hypotheses → writes the evidence files below.

## Evidence

`services/engine/research/baseline_diagnosis/results/`:

- `DIAGNOSIS_PROTOCOL.json` — frozen protocol identity.
- `RECONCILIATION.json` — every reconciliation check against committed Phase 8
  evidence (snapshot hashes, accepted-signal counts, per-TP evaluated counts,
  exact net-expectancy match, dimension-sum checks).
- `BASELINE_DIAGNOSIS.json` / `.md` — the full predeclared-dimension, cost-drag,
  score-monotonicity, cost-to-risk, frequency, rule-contribution, expiry, and
  gap/ambiguity diagnosis, per TP policy.
- `CANDIDATE_HYPOTHESES.md` — at most three candidate hypotheses, each with an
  exact rule, version impact, discovery sample size, discovery metrics, cross
  -symbol/cross-year consistency, ranking, and a selection-bias warning.

## Headline result

All **86** reconciliation checks pass — snapshot hashes, accepted-signal count
(`186158`), every per-TP evaluated count, and every overall **and**
`by_symbol`/`by_timeframe`/`by_side` net-expectancy bucket exact-match the
committed Phase 8 v0.2 evidence.

BASE-cost net expectancy is unchanged from Phase 8: TP1 ≈ −0.278 R, TP2 ≈
−0.275 R, TP3 ≈ −0.274 R. Cost drag is large relative to R and concentrated in
the smallest `risk_distance_bps` bins (cost-to-risk verdict **YES** for all
three TP policies); M15 contributes ≈76% of accepted signals at the smallest
median R-in-bps and the largest absolute cost drag; score monotonicity is
**MIXED** (net expectancy does not rank cleanly across score 4..8).

Three predeclared candidates (stronger score threshold ≥6, minimum
risk-distance filter ≥100 bps, H1/H4-only scope) each improve discovery net
expectancy over the full baseline across all 4 symbols, but all remain
net-negative and improve 0 of 4 calendar years — ranked **SECONDARY**, none
`PRIMARY`. **Recommended next action: `MORE_DIAGNOSIS_REQUIRED`.**

Full numbers: `services/engine/research/baseline_diagnosis/results/BASELINE_DIAGNOSIS.md`
(human), `.json` (machine), `CANDIDATE_HYPOTHESES.md`, `RECONCILIATION.json`.

## Next step

R1 recommends exactly one of `FREEZE_ONE_CANDIDATE_FOR_2026_HOLDOUT`,
`MORE_DIAGNOSIS_REQUIRED`, or `ABANDON_RULE_BASELINE_REDESIGN_AND_PROCEED_TO_ML_RESEARCH`.
No candidate is implemented in R1. A later, separately reviewed task would
freeze one candidate, then acquire the 2026 holdout, then evaluate it once —
never re-tuning against the same holdout after a failed gate. Phase 9 stays
locked regardless of R1's outcome.
