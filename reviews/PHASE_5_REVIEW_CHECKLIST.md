# VSignal — Phase 5 Review Checklist

Use after Phase 5 (Deterministic Risk / Trade-Level Engine). Mirrors
`prompts/PHASE_5_CLAUDE_PROMPT.md` §43. Formula authority: `docs/RISK_SPEC.md`
(`risk-v0.1`). Product source of truth: `docs/RESEARCH_AND_SYSTEM_SPEC.md`.

## Status / scope

- [ ] Phase 4 marked DONE; Phase 5 REVIEW_PENDING; Phase 6 LOCKED
- [ ] `prompts/PHASE_5_CLAUDE_PROMPT.md` saved; this checklist present;
      `docs/RISK_SPEC.md` created; `docs/SIGNAL_SPEC.md` updated to the exact
      0.25 ATR structure-buffer convention
- [ ] No live/next-bar quote, slippage, spread, fees, position sizing, leverage,
      account risk %, order placement
- [ ] No persistence, DB tables, lifecycle events, outcome tracking, backtesting,
      ML, calibration, Gemini/OpenAI, chart vision, scanner, frontend
- [ ] No public Phase 5 HTTP endpoint
- [ ] No new runtime or dev dependency
- [ ] Working tree clean; single Phase 5 commit; earlier commits untouched

## Version

- [ ] `risk_version == "risk-v0.1"`, recorded on every `RiskDecision`
- [ ] Frozen `RiskConfig` singleton; `evaluate_risk` has **no `config`**
      parameter (positional / keyword injection → `TypeError`)
- [ ] Frozen constants match `docs/RISK_SPEC.md` (`0.25` / `1.25` / `3.0` ATR;
      `2/3/4 R`); config immutable
- [ ] Changing internal config cannot reach the public production path
      (does not recreate the Phase 4 versioning hole)

## Input

- [ ] `evaluate_risk(signal, features, analysis_candle, entry_price)`
- [ ] Strict alignment enforced: `strategy_version` / `feature_version` /
      `symbol` / `timeframe` / `analysis_open_time` == `open_time` across
      signal + features + candle; `analysis_candle.is_closed`
- [ ] Canonical symbol/timeframe exactly (`BTC/ETH/BNB/SOLUSDT`, `M15/H1/H4`);
      lowercase / unsupported → `RiskInputError`
- [ ] `entry_price` is an explicit finite positive `Decimal`; `float` / `int` /
      `str` / `bool` / `NaN` / `Inf` / `<= 0` → `RiskInputError` (no coercion)
- [ ] Directional candidate with non-ready or corrupted FeatureRow →
      `RiskInputError`
- [ ] `analysis_price` = `analysis_candle.close`, stored separately from `entry`

## Math

- [ ] BUY: `structure_stop = structure_low20 − 0.25·ATR14`
- [ ] SELL: `structure_stop = structure_high20 + 0.25·ATR14`
- [ ] `minimum_risk_distance = 1.25·ATR14`
- [ ] `risk_distance = max(structure_risk_distance, minimum_risk_distance)`;
      `stop = entry ∓ risk_distance` — equals `min`/`max(structure_stop,
      minimum_stop)` (both formulations proven equivalent)
- [ ] BUY and SELL implementations are visibly symmetric; no reversed min/max sign
- [ ] Structure reference is the **causal** Phase 3 `structure_low20` /
      `structure_high20` — no current/future candle high/low
- [ ] `R = abs(entry − stop) == risk_distance`, `R > 0`, `R <= 3·ATR14`
- [ ] `TP1/TP2/TP3 = entry ± 2R/3R/4R`, each with `rr` 2/3/4, ordered by level

## Filters

- [ ] `ATR14 == 0` → `NO_TRADE` / `ATR_TOO_SMALL` (no epsilon stop, no exception)
- [ ] `None` / `NaN` / `±Inf` / negative `ATR14` on a ready row → `RiskInputError`
- [ ] `risk_distance > 3·ATR14` → `NO_TRADE` / `STOP_TOO_WIDE`; `== 3·ATR14`
      accepted
- [ ] `STOP_TOO_WIDE`: diagnostics kept (`atr14`, `structure_reference`,
      `structure_stop`, `minimum_stop`, `risk_distance`,
      `max_allowed_risk_distance`, `stop`, `entry`); **no targets**;
      `direction = NO_TRADE`
- [ ] Upstream `signal.direction == NO_TRADE` → passthrough
      (`SIGNAL_NOT_DIRECTIONAL`, no `entry`/`stop`/`R`/targets); Phase 4
      `SignalDecision` not mutated

## Precision

- [ ] `analysis_price` / `entry` / all stop / R / target math is `Decimal`
- [ ] Feature floats converted with `Decimal(str(value))`, not `Decimal(value)`
- [ ] No arbitrary rounding; no tick-size quantization; no Decimal `NaN` / `Inf`
      emitted

## Auditability / invariants

- [ ] `candidate_direction` (Phase 4) vs final `direction` explicit
- [ ] `signal_strength` copied unchanged from Phase 4; `confidence` is `None`
- [ ] Stable `risk_reasons` set: only `SIGNAL_NOT_DIRECTIONAL` / `ATR_TOO_SMALL`
      / `STOP_TOO_WIDE` (no `RR_INVALID` / `SPREAD_TOO_WIDE` / … yet)
- [ ] Broken internal invariant → `RiskCalculationError` (not a malformed plan,
      not a silent clamp)
- [ ] `RiskDecision` frozen

## Causality

- [ ] No future candle lookup; entry is supplied, never inferred
- [ ] Combined Phase 3 + 4 + 5 prefix-invariance test passes (row `N-1` risk
      decision identical for candle prefix `N` vs `N+K`)

## Tests / CI

- [ ] Hand-computable Decimal BUY and SELL cases (ATR-min and structure
      dominated); structure-buffer, max-stop, ATR, entry, alignment,
      upstream-NO_TRADE, target-invariant, precision, version-lock tests
- [ ] End-to-end Binance rows → Phase 2 → 3 → 4 → 5 integration
- [ ] `ruff check .` passes; `pytest -q` passes; counts recorded
- [ ] CI unchanged, deterministic, no network / keys / DB
- [ ] `apps/web` and web CI untouched

## Final decision

- [ ] PASS — ready for Phase 6
- [ ] FIX REQUIRED
