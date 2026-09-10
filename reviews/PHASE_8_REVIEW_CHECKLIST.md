# Phase 8 Review Checklist — Baseline Evaluation

Prompt: [`prompts/PHASE_8_CLAUDE_PROMPT.md`](../prompts/PHASE_8_CLAUDE_PROMPT.md)
Evidence: `services/engine/research/phase8/results/`

## Frozen contracts
- [ ] No code diff vs `faf2569c76edef7e65054cbe48fa47c362f5c619` under
      `app/features/`, `app/signals/`, `app/risk/`, `app/backtest/`,
      `alembic/versions/0001_phase6_initial.py`, `alembic/versions/0002_phase7_backtest_runs.py`.
- [ ] `features-v0.1` / `trend-baseline-v0.1` / `risk-v0.1` / `backtest-v0.1`
      unchanged; migration freeze SHA-256 tests still green.
- [ ] Phase 8 lives only under `services/engine/research/phase8/` +
      `services/engine/tests/phase8/`. No new migration `0003`. No new dependency.
- [ ] No new HTTP endpoint. No Phase 9+ code (no ML, no Gemini, no calibration).

## Evaluation protocol identity
- [ ] `baseline_evaluation_version = "baseline-eval-v0.1"`; `benchmark_version =
      "mirror-direction-v0.1"`.
- [ ] Official window `2022-01-01T00:00:00Z` .. `2026-01-01T00:00:00Z` (start
      incl, end excl), four full calendar years; no partial 2026.
- [ ] Scope: BINANCE / CRYPTO; BTCUSDT ETHUSDT BNBUSDT SOLUSDT; M15 H1 H4.
- [ ] Period buckets 2022/2023/2024/2025; sample guardrails 100 / 30; four cost
      scenarios (ZERO_COST_DIAGNOSTIC / BASE / STRESS_MEDIUM / STRESS_HIGH) with
      BASE == `BACKTEST_V0_1` — all frozen in `protocol.py` before results.

## Dataset
- [ ] Acquisition uses only Phase 2 `MarketDataService` / `BinanceSpotProvider`;
      deterministic chunk loop ≤ 45000 candles/call; fixed
      `reference_time = 2026-01-01T00:00:00Z`; no overlap / gap; whole-series
      `validate_sequence`.
- [ ] Exactly 736344 candles: M15 140256, H1 35064, H4 8766 per symbol × 4.
- [ ] `DATASET_MANIFEST.json` committed; per-series identity + canonical content
      SHA-256; `phase8-dataset-v1:<hash>`; raw candles gitignored, not staged.
- [ ] Per-symbol Phase 7 `dataset_version` recorded (no fake single multi-symbol hash).

## Results
- [ ] TP1/TP2/TP3 shown in full (never only the best): evaluated, W/L/E,
      coverage, win/loss/expired rate, avg/median gross+net R, gross/net
      expectancy R, gross/net profit factor, max drawdown R, longest losing
      streak; plus by symbol/timeframe/side/year.
- [ ] Cost sensitivity: all 4 scenarios × 3 policies; **W/L/E identical across
      scenarios**.
- [ ] Period stability: 2022–2025 per policy; discussion of positive-year count
      and one-year dominance.
- [ ] Concentration: all symbols/timeframes/sides with count share, expectancy,
      total net R, +/- contribution share, sample flags.
- [ ] Outliers: best/worst, best-trade & top-5% share of positive R, expectancy
      without best / without top 1% positive.
- [ ] Benchmark: VSignal vs `mirror-direction-v0.1` at BASE, with the
      "not vs random entry" limitation stated.

## Integrity
- [ ] Numerical reconciliation: `wins+losses+expired == evaluated`; subgroup
      sums == overall; year sums == overall; cost-scenario W/L/E == BASE;
      benchmark count differences explained (invalid geometry + INSUFFICIENT_DATA).
- [ ] `LEAKAGE_REVIEW.md`: 15 checks, each PASS/FAIL/NOT_APPLICABLE + evidence;
      no leakage-critical FAIL.
- [ ] Decimal throughout; JSON uses `canonical_decimal`; no float / NaN / Infinity.
- [ ] No parameter/threshold tuning after seeing results; TP1/TP2/TP3 predefined.

## Disposition
- [ ] Per-policy classification SUPPORTED / NOT_SUPPORTED / INCONCLUSIVE by the
      frozen §31 criteria; overall disposition by §32.
- [ ] `SUPPORTED_FOR_FURTHER_RESEARCH` only if ≥1 policy SUPPORTED and no
      leakage-critical failure; a negative result is accepted as valid.

## Validation
- [ ] `ruff check .` clean; `pytest -q` green (Phase 6 concurrency, PostgreSQL
      migration + freeze tests, Phase 7 no-lookahead all preserved).
- [ ] Real experiment run outside pytest; committed evidence
      (BASELINE_EVALUATION.md/.json, RUN_MANIFEST.json, DATASET_MANIFEST.json,
      LEAKAGE_REVIEW.md); compact console summary.
- [ ] CI green (no live Binance in CI).
