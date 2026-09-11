# VSignal R1 — Candidate Hypotheses (`baseline-diagnosis-v0.1`)

Discovery-only. All metrics below were computed on the already-observed 2022-2025 `baseline-eval-v0.2` dataset and are optimistically biased. No candidate here is validated or implemented. Only the frozen, untouched 2026-01-01..2026-09-01 holdout may gate one reviewed candidate next.

## R1-CAND-A-SCORE-6 — A. strategy threshold change

- **exact rule**: Require |technical_score| >= 6 (raise the directional threshold from the frozen 4 to 6; strictly fewer, stronger-scored signals).
- **version impact**: strategy_version bump required (trend-baseline-v0.1 -> a new trend-baseline-vX; the acceptance rule itself changes).
- **why the diagnostic evidence motivates it**: The frozen score-monotonicity check (§12) is the direct evidence: if net expectancy at score 6/7/8 is higher than at 4/5, a stronger threshold removes the weakest-quality accepted signals.
- **discovery sample size**: 43845 (OK)

| TP | evaluated | discovery gross R | discovery BASE net R | beats baseline | symbols improved | years positive | side isolated | ranking |
|---|---|---|---|---|---|---|---|---|
| TP1 | 43818 | 0.0121989913203134059315266452 | -0.2034350798243246934597035667 | True | 4 | 0 | False | **SECONDARY** |
| TP2 | 43818 | 0.01335348166489048845905087758 | -0.2022895791247716470224199605 | True | 4 | 0 | False | **SECONDARY** |
| TP3 | 43818 | 0.01482850801436668584926853544 | -0.2008192833135098766459393395 | True | 4 | 0 | False | **SECONDARY** |

> This candidate rule was designed and evaluated on the same 2022-2025 discovery data whose Phase 8 failure motivated it; its discovery metrics are optimistically biased and it is NOT validated. It may only be gated against the frozen, untouched 2026-01-01..2026-09-01 holdout, once.

## R1-CAND-B-MIN-RISK-DISTANCE — B. risk/economic filter

- **exact rule**: Require risk_distance_bps >= 100 (skip trades whose stop distance is small relative to BASE modeled transaction costs).
- **version impact**: risk_version bump required (risk-v0.1 -> a new risk-vX; a new acceptance-time filter on risk geometry).
- **why the diagnostic evidence motivates it**: The cost-to-risk diagnosis (§13) is the direct evidence: BASE cost drag is largest, relative to R, for the smallest risk_distance_bps bins; a minimum-distance economic filter removes exactly those.
- **discovery sample size**: 97184 (OK)

| TP | evaluated | discovery gross R | discovery BASE net R | beats baseline | symbols improved | years positive | side isolated | ranking |
|---|---|---|---|---|---|---|---|---|
| TP1 | 97126 | 0.007108463153961227707841557577 | -0.1357065870361623062270627031 | True | 4 | 0 | False | **SECONDARY** |
| TP2 | 97120 | 0.009908647124914653580785797248 | -0.13291026765830335861975379 | True | 4 | 0 | False | **SECONDARY** |
| TP3 | 97120 | 0.01161190542822988740698925692 | -0.1312085416979983097911595752 | True | 4 | 0 | False | **SECONDARY** |

> This candidate rule was designed and evaluated on the same 2022-2025 discovery data whose Phase 8 failure motivated it; its discovery metrics are optimistically biased and it is NOT validated. It may only be gated against the frozen, untouched 2026-01-01..2026-09-01 holdout, once.

## R1-CAND-D-H1-H4-ONLY — D. supported-timeframe scope change

- **exact rule**: Restrict the supported product scope to H1 and H4 only (drop M15).
- **version impact**: no strategy/risk/backtest contract changes; this is a product/deployment scope decision (which timeframes VSignal researches further), not a new strategy_version.
- **why the diagnostic evidence motivates it**: The frequency diagnosis (§14) is the direct evidence: M15 contributes the majority of accepted signals at the smallest median R in basis points and the largest absolute cost drag.
- **discovery sample size**: 45389 (OK)

| TP | evaluated | discovery gross R | discovery BASE net R | beats baseline | symbols improved | years positive | side isolated | ranking |
|---|---|---|---|---|---|---|---|---|
| TP1 | 45323 | 0.01940501310286492527218072659 | -0.1231926955759345069849352732 | True | 4 | 0 | False | **SECONDARY** |
| TP2 | 45317 | 0.03048452142115181661906501964 | -0.112115462379569035047334862 | True | 4 | 0 | False | **SECONDARY** |
| TP3 | 45317 | 0.03926591667111058138035065556 | -0.1033379541936113630325921811 | True | 4 | 0 | False | **SECONDARY** |

> This candidate rule was designed and evaluated on the same 2022-2025 discovery data whose Phase 8 failure motivated it; its discovery metrics are optimistically biased and it is NOT validated. It may only be gated against the frozen, untouched 2026-01-01..2026-09-01 holdout, once.

## Proposed future holdout gate (not run in R1)

```text
2026 holdout evaluated trades >= 100
BASE net expectancy > 0
BASE net profit factor > 1
STRESS_MEDIUM net expectancy > 0
candidate BASE net expectancy > trend-baseline-v0.1 BASE net expectancy
  on the same holdout protocol
no leakage-critical fail
```

**Recommended next action**: `MORE_DIAGNOSIS_REQUIRED`
