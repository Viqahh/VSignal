# VSignal — Phase 3 Review Checklist

Use after Phase 3 (Feature / Technical Indicator Engine). Mirrors
`prompts/PHASE_3_CLAUDE_PROMPT.md` §39. Formula authority for this phase:
`docs/FEATURE_SPEC.md`. Source of truth: `docs/RESEARCH_AND_SYSTEM_SPEC.md`.

## Status / scope

- [ ] Phase 2 marked DONE; Phase 3 REVIEW_PENDING; Phase 4 LOCKED
- [ ] `prompts/PHASE_3_CLAUDE_PROMPT.md` saved; this checklist present;
      `docs/FEATURE_SPEC.md` present
- [ ] No signal scoring / BUY / SELL / NO_TRADE / "bullish"/"bearish"
- [ ] No Entry / SL / TP / risk-reward
- [ ] No persistence, outcome tracking, backtesting, ML, calibration
- [ ] No Gemini, chart vision, daily scanner, UI, new public API
- [ ] No new TA library (TA-Lib / pandas-ta / `ta`); no pandas/numpy/scipy
- [ ] Working tree clean; single Phase 3 commit; Phase 1/2 commits untouched

## Input integrity

- [ ] `Sequence[Candle]` input; empty → `[]`
- [ ] One symbol + one timeframe enforced; mixed rejected
- [ ] All candles `is_closed`; unclosed rejected
- [ ] Chronological, no duplicates, no gaps (reuses Phase 2 validation)
- [ ] Input candles are not mutated
- [ ] Failures raise `FeatureInputError` (not raw `MarketDataInvalid`)

## Numeric policy

- [ ] Decimal `Candle` unchanged; single explicit `float()` boundary in the engine
- [ ] Every numeric output is finite `float` or `None`
- [ ] No `NaN` / `Infinity` / `-Infinity` ever emitted
- [ ] Warm-up / unavailable = `None`, never `NaN`
- [ ] Non-finite internal result raises `FeatureCalculationError`

## Formulas (against `docs/FEATURE_SPEC.md`)

- [ ] EMA20/50/100: simple-mean seed at index `period-1`; `alpha = 2/(period+1)`;
      recursive update; not seeded from first close
- [ ] EMA20/50 normalized slope = ratio − 1; `close_vs_ema` = ratio − 1;
      guarded for missing / zero
- [ ] RSI14 Wilder: first at index 14; seed = mean of first 14 gains/losses;
      `(prev*13 + x)/14`; edge cases 0 / 50 / 100
- [ ] TR: index 0 = high − low; else 3-term max with previous close
- [ ] ATR14 Wilder: seed mean(TR₀..TR₁₃) at index 13; `(prev*13+TR)/14`; ≥ 0
- [ ] `atr14_pct` = ATR / close, guarded
- [ ] +DM/-DM rules incl. equal up/down → neither; `DM_0 = 0`
- [ ] +DI/-DI first at index 13; zero smoothed-TR → 0
- [ ] DX zero-denominator → 0
- [ ] ADX14 first at index **26**; seed = mean(DX₁₃..DX₂₆); Wilder smoothing
- [ ] Bollinger 20 / 2 with **population** std (`ddof=0`); window includes current
- [ ] `bb_position20` = 0.5 when upper == lower; not clamped
- [ ] `bb_width20` = None when middle == 0
- [ ] `return_volatility20`: population std of 20 one-bar returns incl. current;
      first at index 20; not annualized
- [ ] Structure 20: prior window only, **current candle excluded**; signed
      distances; strict `>` / `<` for breakout / breakdown; warm-up flags `False`
- [ ] `volume_change_1`: None at index 0 and when previous volume 0
- [ ] `volume_zscore20`: baseline = 20 prior volumes **excluding current**;
      first at index 20; None when baseline std 0
- [ ] `return_1/3/12` warm-up at index 1/3/12; zero denominator → None
- [ ] 24h-equivalent bars derived from canonical timeframe (M15→96, H1→24, H4→6)

## Causality / no-lookahead

- [ ] Prefix-invariance test passes (rows `0..N-1` unchanged when `K` future
      candles are appended), with `N` large enough for ready rows
- [ ] Structure-exclusion test passes (a giant current wick cannot move its own
      prior structure boundary)
- [ ] No centered windows, future pivots, future extrema, or future-stat
      normalization anywhere

## Warm-up / readiness

- [ ] One `FeatureRow` per input `Candle`; warm-up rows kept with `None`
- [ ] `open_time` / `symbol` / `timeframe` align exactly with source candle
- [ ] `is_ready` derived from actual feature availability, not `index >= N`
- [ ] Earliest ready index tested per timeframe (expected 99, EMA100-bound)
- [ ] `is_ready` never true while a `READINESS_FIELDS` entry is `None`
- [ ] All non-`None` numeric fields in a ready row are finite

## Tests / CI

- [ ] Deterministic unit + reference tests (hand values / frozen values /
      invariants), not line-for-line copies of the implementation
- [ ] Integration test: Binance-shape rows → Phase 2 → Candles → features,
      aligned and finite once ready
- [ ] `ruff check .` passes
- [ ] `pytest -q` passes; total count recorded; Phase 3 count recorded
- [ ] CI unchanged, deterministic, no Binance calls, no keys
- [ ] Web CI / web app untouched

## Final decision

- [ ] PASS — ready for Phase 4
- [ ] FIX REQUIRED
