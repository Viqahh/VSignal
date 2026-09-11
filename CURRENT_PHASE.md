# Current Phase

**Research Interlude R1 — Baseline Diagnosis** (diagnosis / candidate design,
not feature development)

Primary prompts:

- `prompts/PHASE_8_CLAUDE_PROMPT.md`
- `prompts/PHASE_8_PROTOCOL_V0_2_UNBLOCK.md`
- `prompts/R1_BASELINE_DIAGNOSIS_PROMPT.md`

Protocol / evidence: `services/engine/research/baseline_diagnosis/` and
`docs/BASELINE_DIAGNOSIS.md`.

## Status

- Phase 0–8 — **DONE** (accepted). Phase 8's `baseline-eval-v0.2` was
  externally reviewed and accepted as a valid **`NOT_SUPPORTED`** result.
- Research Interlude R1 — **ACTIVE**
- Phase 9 — **LOCKED**

## Phase 8 — `baseline-eval-v0.1` BLOCKED (preserved)

Binance never backfilled the 15-minute klines around the 2023-03-24 exchange-wide
Spot trading interruption, so the M15 series has 5 absent kline opens
(`12:45..13:45Z`) for every official symbol and the exact-count contract
(`736344`) cannot be met. Phase 8 forbids filling / interpolating / substituting.
Preserved verbatim: `services/engine/research/phase8/results/DATASET_ACQUISITION_BLOCKED.md`.

## Phase 8 — `baseline-eval-v0.2` result: NOT_SUPPORTED (accepted)

Externally approved fixed, H4-aligned protocol exclusion
`[2023-03-24T08:00:00Z, 2023-03-24T16:00:00Z)` and two clean contiguous
segments (`SEGMENT_A [2022-01-01T00:00:00Z, 2023-03-24T08:00:00Z)`,
`SEGMENT_B [2023-03-24T16:00:00Z, 2026-01-01T00:00:00Z)`), never concatenated.
`733800` decision opportunities → `186158` accepted signals (coverage ≈ 0.254).
BASE-cost per policy: TP1 net expectancy ≈ −0.278 R / PF ≈ 0.52; TP2 ≈ −0.275 /
0.53; TP3 ≈ −0.274 / 0.54, negative for every symbol / timeframe / side /
calendar year. Frozen §31/§32 gate: every TP `NOT_SUPPORTED`; overall
**`NOT_SUPPORTED`** — the frozen `trend-baseline-v0.1` under `backtest-v0.1` has
no historical evidence of positive net expectancy after BASE costs over
2022–2025 (incident interval excluded). Full evidence:
`research/phase8/results/baseline-eval-v0.2/`.

**Post-acceptance correction (D54):** `leakage.py`'s frozen-code audit
(leakage item 9, leakage-critical) had a repo-root path bug that made it
report `PASS` unconditionally; fixed (`c1684de`). The frozen paths genuinely
have not changed since `faf2569c76ed`, so the committed evidence and
disposition above are unchanged. See `docs/DECISIONS.md` D54.

## Research Interlude R1 — Baseline Diagnosis (`baseline-diagnosis-v0.1`) — completed

Diagnosis / hypothesis-generation only, on the already-observed 2022-2025
`baseline-eval-v0.2` dataset. Reuses the accepted Phase 3→4→5→7 pipeline and
Phase 8's segmented snapshots; enriches every accepted trade with score /
feature / risk-geometry / outcome diagnostics `BacktestTrade` does not
persist; predeclared dimensions + 5 allowed interactions; ≤3 candidate
hypotheses (never implemented). A frozen future holdout
(`2026-01-01T00:00:00Z .. 2026-09-01T00:00:00Z`) is reserved and was never
accessed. Changes no production contract and no `baseline-eval-v0.2` result.

**Real result (86/86 reconciliation checks OK, exact match to the committed
Phase 8 evidence incl. every `by_symbol`/`by_timeframe`/`by_side` bucket):**
`186158` accepted signals; BASE net expectancy TP1 ≈ −0.278 R, TP2 ≈ −0.275 R,
TP3 ≈ −0.274 R (unchanged from Phase 8). Cost drag is large relative to R and
concentrated in the smallest `risk_distance_bps` bins (cost-to-risk verdict
**YES** for all 3 TP policies); M15 contributes ≈76% of accepted signals at
the smallest median R-in-bps and the largest cost drag; score monotonicity is
**MIXED**. Three candidates (score ≥6, risk-distance ≥100bps, H1/H4-only)
each improve discovery net expectancy across all 4 symbols but stay
net-negative and improve 0/4 calendar years — all **SECONDARY**, none
`PRIMARY`. **Recommended next action: `MORE_DIAGNOSIS_REQUIRED`.** No
candidate implemented; 2026 holdout not accessed.

A real bug was found and fixed along the way (Decimal summation-order
sensitivity in the R1 collector's multi-symbol aggregation) — see
`docs/DECISIONS.md` D55. A separate, unrelated Phase 8 v0.2 leakage-audit bug
(D54) was also found and fixed.

See `docs/BASELINE_DIAGNOSIS.md` and
`services/engine/research/baseline_diagnosis/results/` for the full
methodology and evidence.

## Frozen contracts

`git diff faf2569c76edef7e65054cbe48fa47c362f5c619 --` is **empty** under
`app/features`, `app/signals`, `app/risk`, `app/backtest`, and migrations
`0001` / `0002`. No new migration, no new dependency, no HTTP endpoint.
