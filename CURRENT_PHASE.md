# Current Phase

**Phase 8 — Baseline Evaluation** (research / evaluation, not feature development)

Primary prompts:

- `prompts/PHASE_8_CLAUDE_PROMPT.md`
- `prompts/PHASE_8_PROTOCOL_V0_2_UNBLOCK.md`

Protocol / evidence: `services/engine/research/phase8/` and
`docs/BASELINE_EVALUATION.md`.

## Status

- Phase 0–6 — DONE (accepted)
- Phase 7 — DONE (accepted, incl. hardening `0c420de` + methodology integrity `faf2569`)
- Phase 8 — **REVIEW_PENDING** — `baseline-eval-v0.1` BLOCKED (evidence
  preserved); the externally-approved `baseline-eval-v0.2` segmented experiment
  **completed**: `736176 / 736176` included candles, reconciliation all-ok,
  leakage review all-PASS, and a valid **NOT_SUPPORTED** research disposition
  (TP1/TP2/TP3 all NOT_SUPPORTED). Committed evidence in
  `research/phase8/results/baseline-eval-v0.2/`.
- Phase 9 — LOCKED

## `baseline-eval-v0.1` — BLOCKED (preserved)

Binance never backfilled the 15-minute klines around the 2023-03-24 exchange-wide
Spot trading interruption, so the M15 series has 5 absent kline opens
(`12:45..13:45Z`) for every official symbol and the exact-count contract
(`736344`) cannot be met. Phase 8 forbids filling / interpolating / substituting.
Preserved verbatim (minor §12 wording correction only):
`services/engine/research/phase8/results/DATASET_ACQUISITION_BLOCKED.md`.

## `baseline-eval-v0.2` — active protocol

Externally approved: a fixed, H4-aligned **protocol exclusion** of
`[2023-03-24T08:00:00Z, 2023-03-24T16:00:00Z)` and two clean contiguous segments,
never concatenated:

- `SEGMENT_A [2022-01-01T00:00:00Z, 2023-03-24T08:00:00Z)`
- `SEGMENT_B [2023-03-24T16:00:00Z, 2026-01-01T00:00:00Z)`

Same outer 2022–2025 window, same Binance provider, unchanged
`trend-baseline-v0.1` / `risk-v0.1` / `backtest-v0.1` / `mirror-direction-v0.1`.
`BASELINE_EVALUATION_VERSION = "baseline-eval-v0.2"`, `phase8-dataset-v2`.
Frozen expected *included* counts per symbol: `M15 140224`, `H1 35056`,
`H4 8764`; total `736176` (protocol-excluded bars are **not** "missing data").

Per symbol, the accepted Phase 7 `run_backtest()` runs once per segment
(M15+H1+H4 base, segment-internal lower-timeframe ambiguity data); eight Phase 7
`dataset_version`s (symbol × segment); trades aggregated deterministically.
Segment-boundary effects are reported, not hidden — Phase 3 warm-up restarts at
SEGMENT_B, and SEGMENT_A signals whose horizon would cross the incident become
`INSUFFICIENT_DATA`; indicator state is never carried across the outage.

## Harness corrections applied before the official run (research code only)

- Outlier `expectancy_without_top_1pct_positive_trades` removes only
  `min(k, n_positive)` of the **highest positive** net-R observations, never a
  loss; equals the base expectancy when there are no positives.
- All empirical sign / threshold decisions are Decimal-exact — no `float(...)`
  in `analysis` / `evaluate` / `report`.
- One `LeakageEvidence` object (derived from the run, incl. a live frozen-code
  audit vs `faf2569…`) is consumed by **both** the gate/disposition and
  `LEAKAGE_REVIEW.md`; a real FAIL makes `SUPPORTED` and a positive overall
  disposition impossible. No hardcoded Boolean.

## v0.2 official result — NOT_SUPPORTED

`733800` decision opportunities → `186158` accepted signals (coverage ≈ 0.254).
BASE-cost per policy: TP1 net expectancy ≈ −0.278 R / PF ≈ 0.52; TP2 ≈ −0.275 /
0.53; TP3 ≈ −0.274 / 0.54. Negative net expectancy for every symbol, timeframe,
side, and calendar year (2022 ≈ −0.22, 2023 ≈ −0.36, 2024 ≈ −0.25,
2025 ≈ −0.28). W/L/E identical across all four cost scenarios; reconciliation all
33 checks OK; leakage review all 15 items PASS.

Frozen §31 gate: TP1/TP2/TP3 each `NOT_SUPPORTED` (evaluated ≥ 100 and BASE net
expectancy ≤ 0). §32 overall: **NOT_SUPPORTED**. A valid negative research
outcome — the frozen `trend-baseline-v0.1` under `backtest-v0.1` has no
historical evidence of positive net expectancy after BASE costs over 2022–2025
(incident interval excluded). Not production readiness, financial advice, or a
future-profitability statement; selects no TP policy as a default.

## Frozen contracts

`git diff faf2569c76edef7e65054cbe48fa47c362f5c619 --` is **empty** under
`app/features`, `app/signals`, `app/risk`, `app/backtest`, and migrations
`0001` / `0002`. No new migration, no new dependency, no HTTP endpoint. Full
suite: `828 passed`; `ruff` clean.
