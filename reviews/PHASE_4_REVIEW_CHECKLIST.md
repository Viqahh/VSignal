# VSignal — Phase 4 Review Checklist

Use after Phase 4 (Rule-Based Signal Engine). Mirrors
`prompts/PHASE_4_CLAUDE_PROMPT.md` §49. Strategy authority: `docs/SIGNAL_SPEC.md`
(`trend-baseline-v0.1`). Product source of truth: `docs/RESEARCH_AND_SYSTEM_SPEC.md`.

## Status / scope

- [ ] Phase 3 marked DONE; Phase 4 REVIEW_PENDING; Phase 5 LOCKED
- [ ] `prompts/PHASE_4_CLAUDE_PROMPT.md` saved; this checklist present;
      `docs/SIGNAL_SPEC.md` updated to the Phase 4 state
- [ ] No Entry / execution price / Stop Loss / TP1-3 / risk distance / RR
- [ ] No persistence, DB tables, lifecycle events, outcome tracking
- [ ] No backtesting, ML, Logistic/XGBoost, calibration, probability
- [ ] No Gemini / OpenAI, chart vision, daily scanner, UI, notifications
- [ ] No new public FastAPI endpoint
- [ ] No new runtime or dev dependency
- [ ] Working tree clean; single Phase 4 commit; earlier commits untouched

## Strategy

- [ ] Exactly one strategy: `strategy_version == "trend-baseline-v0.1"`
- [ ] Frozen `StrategyConfig` with the exact §5 defaults; not env-configurable
- [ ] Expects `feature_version == "features-v0.1"`
- [ ] `StrategyConfig` invariants (§43) enforced and tested

## Input contract

- [ ] Unsupported `feature_version` → `SignalInputError`
- [ ] Non-canonical / unsupported symbol or timeframe → `SignalInputError`
      (`"h1"`, `"btcusdt"`, `"D1"`, `"XRPUSDT"` all rejected)
- [ ] Ready row with a required scoring field `None` / `NaN` / `+Inf` / `-Inf`
      → `SignalInputError` (not silently `NO_TRADE`)
- [ ] `breakout_high20 and breakdown_low20` both true → `SignalInputError`
- [ ] `is_ready == False` → explicit `NO_TRADE` (raw/technical/strength `None`,
      `FEATURES_NOT_READY`), **not** an error

## Directional score

- [ ] Full bull stack (`ema20>ema50>ema100`) = `+3` only, no partial rules
- [ ] Full bear stack = `-3` only, no partial rules
- [ ] Partial trend: `ema20` vs `ema50` = `±1`; `close_vs_ema100` sign = `±1`;
      equality → 0; partials cap at `±2`
- [ ] EMA slope: **both** slopes strictly beyond `±0.0001` → `±1`; exact
      threshold or mixed → 0
- [ ] RSI zone inclusive `55..70` → `+1`, `30..45` → `-1`; RSI >75 / <25 is
      **not** a directional reversal
- [ ] ADX inclusive `>= 20.0` with EMA direction (`ema20` vs `ema50`) →
      `±1`; neutral EMA or ADX below threshold → 0
- [ ] Breakout `+1` / breakdown `-1` from the Phase 3 booleans
- [ ] Volume confirm requires breakout/breakdown **and** `volume_zscore20 > 1.0`
      (strict); `== 1.0` → nothing
- [ ] `raw_score` range invariant `-8..+8`; outside → `SignalCalculationError`

## RSI-extreme penalty & decision

- [ ] `raw > 0 and rsi14 > 75.0` → penalty `-1`; `raw < 0 and rsi14 < 25.0`
      → penalty `+1`; exact 75 / 25, or `raw == 0` → no penalty
- [ ] Penalty only moves toward zero, never past zero, never flips direction
- [ ] BUY `technical_score >= +4`, SELL `<= -4` (inclusive), else `NO_TRADE`
- [ ] Thresholds applied to `technical_score` (after penalty), not `raw_score`
- [ ] `raw +4 / rsi 80` → `technical +3` → `NO_TRADE` with
      `SCORE_BELOW_BUY_SELL_THRESHOLD` + `RSI_EXTREME_REDUCED_CANDIDATE`

## Strength & confidence

- [ ] `signal_strength = floor(abs(technical_score) * 100 / 8)` →
      `0,12,25,37,50,62,75,87,100`; symmetric for negatives
- [ ] Not inflated for BUY/SELL; not described as a probability
- [ ] `confidence` is always `None` (typed so a float cannot be set)
- [ ] Non-ready row → `signal_strength` / `confidence` `None`

## Auditability

- [ ] `Contribution` = `{rule_id, score}`; recommended stable IDs used
- [ ] A contribution is appended only when its rule fires; never score `0`;
      no duplicates
- [ ] `sum(directional contributions) == raw_score`
- [ ] `sum(all contributions incl. penalty) == technical_score`
- [ ] Deterministic order: trend → slope → RSI → ADX → breakout/breakdown →
      volume → RSI penalty (last)
- [ ] `quality_reasons` are machine-readable codes; no LLM-generated text

## Determinism / causality

- [ ] Pure function of one `FeatureRow` + strategy version; no wall clock,
      randomness, network, DB, LLM
- [ ] `analysis_open_time == row.open_time`; identical input → equal decision
- [ ] Combined Phase 3 + Phase 4 prefix-invariance test passes (row `N-1`
      decision identical for candle prefix `N` vs `N+K`)

## Tests / CI

- [ ] Controlled-`FeatureRow` unit tests for every rule and boundary
- [ ] Threshold, symmetry, contribution-reconciliation, NO_TRADE-class tests
- [ ] End-to-end Binance rows → Phase 2 → Phase 3 → Phase 4 integration test
- [ ] `ruff check .` passes; `pytest -q` passes; total + Phase 4 count recorded
- [ ] CI unchanged, deterministic, no network / keys / DB
- [ ] `apps/web` and web CI untouched

## Final decision

- [ ] PASS — ready for Phase 5
- [ ] FIX REQUIRED
