# VSignal Signal Specification

Canonical signal concepts extracted from
[`RESEARCH_AND_SYSTEM_SPEC.md`](RESEARCH_AND_SYSTEM_SPEC.md) §1.2, §10–§14, §25.

> **NOT IMPLEMENTED YET (as of Phase 3).** No signal, score, risk, or lifecycle
> code exists. This document is a reference contract for Phases 4–6.
>
> The deterministic score (Phase 4) will consume the Phase 3 feature engine —
> `calculate_features(candles) -> list[FeatureRow]`, formulas in
> [`FEATURE_SPEC.md`](FEATURE_SPEC.md) — reading only rows where
> `is_ready == True`. Phase 3 produces features only; it makes no directional
> call.

## Signal direction

| Value | Meaning |
|---|---|
| `BUY` | Long candidate; deterministic score `>= +4` (research default) and all quality filters pass. |
| `SELL` | Short candidate; deterministic score `<= -4` (research default) and all quality filters pass. |
| `NO_TRADE` | A real, expected result. Returned whenever the score is between the thresholds or any hard quality filter fails. VSignal never forces a BUY/SELL. |

Threshold values are research defaults; changing them requires a new
`strategy_version`.

## Trade levels (deterministic, Phase 5)

- **entry** — backtest: next candle open + configured slippage; live: a fresh
  provider price obtained after signal generation. Both the analysis reference
  price and the executable price are stored.
- **stop** — structure + ATR:
  `risk = max(1.25 * ATR14, entry - structure_stop)`, `stop = entry - risk`
  for BUY (symmetric for SELL). If the required stop exceeds `3.0 * ATR14`
  (configurable) → `NO_TRADE`.
- **R** — `R = abs(entry - stop)`.
- **TP1 / TP2 / TP3** — `entry ± 2R / 3R / 4R` (`+` for BUY, `−` for SELL).
- **2R / 3R / 4R** — the reward-to-risk multiples of TP1 / TP2 / TP3.

Invariants (must be validated):

- BUY: `stop < entry < TP1 < TP2 < TP3`
- SELL: `TP3 < TP2 < TP1 < entry < stop`

Numeric precision follows the symbol's precision rules, not arbitrary rounding.

## Signal strength vs confidence

- **signal strength** — a 0–100 value derived from deterministic rule quality.
  Shown before ML calibration. **Not** a probability of success.
- **calibrated confidence** — a percentage shown **only after** a calibrated
  probability model (Logistic Regression / XGBoost → calibration) is evaluated
  out-of-sample (Brier score, reliability curve). Until then, `confidence` is
  `null` (spec §12). The LLM layer (Gemini API) never produces this value.

## Strategy versioning

Every signal records the versions it was produced under: `strategy_version`
(e.g. `trend-baseline-v0.1`), `risk_version` (e.g. `risk-v0.1`), and later
`ml_model_version`, `llm_model`, `prompt_version`. Any change to score rules,
thresholds, or risk multipliers requires a version bump so historical signals
stay reproducible.

## Signal lifecycle (Phase 6)

Primary statuses: `ACTIVE`, `TP1_HIT`, `TP2_HIT`, `TP3_HIT`, `SL_HIT`,
`EXPIRED`, `INVALIDATED`, `CANCELLED`.

Immutable events are appended (e.g. `SIGNAL_CREATED`, `TP1_HIT`,
`SIGNAL_CLOSED`); outcome history is never deleted when the current status
changes (spec §14, §4.6).

## Data contract

The representative JSON payload is in spec §13. Machine-readable error codes
(e.g. `UNSUPPORTED_SYMBOL`, `MARKET_DATA_STALE`, `NO_TRADE`,
`INVALID_RISK_CONFIGURATION`) are in spec §25 and stay stable English
identifiers even when user-facing messages are localized.
