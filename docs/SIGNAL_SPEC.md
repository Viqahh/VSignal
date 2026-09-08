# VSignal Signal Specification

Canonical signal concepts extracted from
[`RESEARCH_AND_SYSTEM_SPEC.md`](RESEARCH_AND_SYSTEM_SPEC.md) §1.2, §10–§14, §25.

**Status (as of Phase 5):**

| Area | State |
|---|---|
| Deterministic directional score, `BUY` / `SELL` / `NO_TRADE`, `signal_strength`, audit contributions | **IMPLEMENTED** (Phase 4) — `services/engine/app/signals/`, `evaluate_signal(row) -> SignalDecision` |
| Entry / Stop Loss / R / TP1–TP3 (2R/3R/4R) calculations and the ATR / max-stop risk filters | **IMPLEMENTED** (Phase 5) — `services/engine/app/risk/`, `evaluate_risk(signal, features, analysis_candle, entry_price) -> RiskDecision`; formulas in [`RISK_SPEC.md`](RISK_SPEC.md). Kept on the separate `RiskDecision` model; the Phase 4 `SignalDecision` is unchanged. |
| Signal persistence, lifecycle statuses, immutable events, outcome tracking | **Phase 6** — not implemented |
| Historical execution price, slippage, spread, fees | **Phase 7** — not implemented |
| Calibrated `confidence` (a real probability) | **Phase 13** — `confidence` is always `None` until then |

The signal engine is a pure internal Python API. It consumes one Phase 3
`FeatureRow` (`is_ready == True`) and does no network, database, LLM, or
wall-clock work. There is no public HTTP endpoint in Phase 4.

---

## `trend-baseline-v0.1` — the implemented Phase 4 strategy

A deterministic **trend-following research benchmark**, not the predictive model.
Its purpose is an auditable baseline to backtest (Phase 7) and compare against
Logistic Regression / XGBoost (Phase 12). Any change to a rule, threshold, or
penalty requires a new `strategy_version`. Config is code-level immutable
(`app/signals/strategy.py`), never environment-configurable. **These defaults are
initial benchmark values, not claims of optimality, and must be evaluated
out-of-sample before any performance claim.**

`evaluate_signal(row)` always evaluates `trend-baseline-v0.1`: the strategy
config is **not** a parameter of the public API. Phase 4 has no runtime strategy
configuration, so a `SignalDecision` carrying
`strategy_version = "trend-baseline-v0.1"` is always produced by exactly the
rules below — no altered threshold set can share that version. (Private helpers
take a `StrategyConfig` only for clean implementation and isolated
invariant tests.)

### Frozen defaults

| Name | Value |
|---|---|
| `buy_score_threshold` | `+4` (inclusive) |
| `sell_score_threshold` | `-4` (inclusive) |
| `ema_slope_noise_threshold` | `0.0001` (strict `>` / `<`) |
| `adx_trend_threshold` | `20.0` (inclusive `>=`) |
| `volume_z_confirm_threshold` | `1.0` (strict `>`) |
| RSI bull zone | `55.0 <= rsi14 <= 70.0` (inclusive) |
| RSI bear zone | `30.0 <= rsi14 <= 45.0` (inclusive) |
| RSI long extreme | `rsi14 > 75.0` (strict) |
| RSI short extreme | `rsi14 < 25.0` (strict) |
| `rsi_extreme_penalty` | `1` |
| `max_abs_directional_score` | `8` |

### FeatureRow fields used (v0.1)

`ema20`, `ema50`, `ema100`, `close_vs_ema100`, `ema20_slope`, `ema50_slope`,
`rsi14`, `adx14`, `volume_zscore20`, `breakout_high20`, `breakdown_low20`. No
hidden use of Bollinger / ATR / returns / structure distance / DI (ATR belongs to
Phase 5 risk).

### Directional score (raw_score, range `-8..+8`)

Rules are evaluated in this fixed order; a contribution is recorded only when its
rule fires (never with score `0`), and the sum of directional contributions
equals `raw_score`.

1. **Trend structure** — `ema20 > ema50 > ema100` → `TREND_FULL_BULL +3`;
   `ema20 < ema50 < ema100` → `TREND_FULL_BEAR -3`. Otherwise the partials are
   evaluated independently (max ±2): `ema20 > ema50` → `TREND_EMA20_ABOVE_EMA50
   +1` / `ema20 < ema50` → `TREND_EMA20_BELOW_EMA50 -1`; `close_vs_ema100 > 0` →
   `PRICE_ABOVE_EMA100 +1` / `< 0` → `PRICE_BELOW_EMA100 -1`. A full stack never
   also emits its partials.
2. **EMA slope** — both `ema20_slope` and `ema50_slope` `> +0.0001` →
   `EMA_SLOPE_BULL +1`; both `< -0.0001` → `EMA_SLOPE_BEAR -1`. Exact threshold
   or mixed → nothing.
3. **RSI directional zone** — bull zone → `RSI_BULL_ZONE +1`; bear zone →
   `RSI_BEAR_ZONE -1`.
4. **ADX confirmation** — `adx14 >= 20.0` and EMA direction (`ema20` vs `ema50`)
   bullish → `ADX_BULL_CONFIRM +1`; bearish → `ADX_BEAR_CONFIRM -1`; neutral or
   ADX below threshold → nothing.
5. **Breakout / breakdown** — `breakout_high20` → `BREAKOUT_HIGH20 +1`;
   `breakdown_low20` → `BREAKDOWN_LOW20 -1`. Both true → `SignalInputError`
   (corrupted input; never silently cancelled).
6. **Volume confirmation** — breakout and `volume_zscore20 > 1.0` →
   `VOLUME_BREAKOUT_CONFIRM +1`; breakdown and `> 1.0` →
   `VOLUME_BREAKDOWN_CONFIRM -1`. `== 1.0` awards nothing.

### RSI-extreme quality penalty

`technical_score = raw_score`, then: if `raw_score > 0` and `rsi14 > 75.0` →
`RSI_LONG_EXTREME_PENALTY -1`; if `raw_score < 0` and `rsi14 < 25.0` →
`RSI_SHORT_EXTREME_PENALTY +1`. The penalty always moves the score **toward
zero** by exactly 1, never past zero, and never creates the opposite direction.
It can turn a threshold candidate into `NO_TRADE` (e.g. `raw +4`, `RSI 80` →
`technical +3` → `NO_TRADE`). Exactly `RSI == 75` / `25`, or `raw_score == 0` →
no penalty. The penalty contribution is last in the audit trail, and
`sum(all contributions) == technical_score`.

### Decision (applied to `technical_score`, i.e. after the penalty)

`technical_score >= +4` → `BUY`; `<= -4` → `SELL`; otherwise `NO_TRADE`.
Thresholds are inclusive. `NO_TRADE` is expected and common; BUY/SELL are never
forced.

### Signal strength

`signal_strength = floor(abs(technical_score) * 100 / 8)` →
`0,12,25,37,50,62,75,87,100` for `|score| = 0..8`. It is deterministic rule
quality, **not** a probability of success, and BUY/SELL candidates are not
inflated to a minimum. `None` for a non-ready row.

### `SignalDecision` model

Frozen. Fields: `strategy_version`, `feature_version`, `symbol`, `timeframe`,
`analysis_open_time` (= `row.open_time`), `direction` (`BUY`/`SELL`/`NO_TRADE`
enum), `raw_score`, `technical_score`, `signal_strength` (int `0..100` or
`None`), `confidence` (typed `None`, never a float in Phase 4),
`contributions` (tuple of `{rule_id, score}`, no zeros, no duplicates,
deterministic order), `quality_reasons` (tuple of stable codes). No
`entry`/`stop`/`tp*`/`risk_reward` — those are Phase 5.

### Quality reasons

`FEATURES_NOT_READY` (row not ready → `NO_TRADE`, all scores `None`),
`SCORE_BELOW_BUY_SELL_THRESHOLD` (ready row, `-4 < technical_score < +4`),
`RSI_EXTREME_REDUCED_CANDIDATE` (added alongside the score-below reason when the
RSI penalty is what pushed a raw-threshold candidate below the line). Phase 5
adds risk reasons (`ATR_TOO_SMALL`, `STOP_TOO_WIDE`, `RR_INVALID`, …) — not
implemented yet.

### Input contract and errors

`SignalInputError` — unsupported `feature_version` (must be `features-v0.1`),
non-canonical `symbol`/`timeframe` (must be exactly `BTC/ETH/BNB/SOLUSDT` and
`M15/H1/H4`), a ready row with a required scoring field `None`/`NaN`/`±Inf`, or
both breakout and breakdown true. `SignalCalculationError` — score outside
`-8..+8` or contribution reconciliation failure. A non-ready row is **not** an
error: it returns the explicit non-ready `NO_TRADE`.

---

## Signal direction

| Value | Meaning |
|---|---|
| `BUY` | Long candidate; `technical_score >= +4` (research default). |
| `SELL` | Short candidate; `technical_score <= -4` (research default). |
| `NO_TRADE` | A real, expected result — score between the thresholds, features not ready, or (Phase 5) a hard risk filter fails. VSignal never forces a BUY/SELL. |

Threshold values are research defaults; changing them requires a new
`strategy_version`.

## Trade levels — `risk-v0.1` (implemented Phase 5)

Full formula contract: [`RISK_SPEC.md`](RISK_SPEC.md). Summary:

- **analysis_price vs entry** — `analysis_price = analysis_candle.close` (the
  closed candle the decision came from); `entry` is supplied explicitly by the
  caller. Phase 5 does not fetch or infer either; both are stored. There is no
  execution-deviation threshold in v0.1.
- **structure stop** — BUY: `structure_stop = structure_low20 - 0.25 * ATR14`;
  SELL: `structure_stop = structure_high20 + 0.25 * ATR14`. (The **0.25 ATR
  buffer** is explicit — earlier summaries here omitted it.)
- **stop** — BUY: `risk_distance = max(entry - structure_stop, 1.25 * ATR14)`,
  `stop = entry - risk_distance`. SELL is the mirror. If
  `risk_distance > 3.0 * ATR14` → `NO_TRADE` (`STOP_TOO_WIDE`); exactly
  `3.0 * ATR14` is allowed. `ATR14 == 0` → `NO_TRADE` (`ATR_TOO_SMALL`).
- **R** — `R = abs(entry - stop)` = `risk_distance`.
- **TP1 / TP2 / TP3** — `entry ± 2R / 3R / 4R` (`+` for BUY, `−` for SELL), each
  carrying its `rr` multiple (2 / 3 / 4).
- **expiry horizon** — for an accepted plan: `style` (`SCALPING` M15 /
  `DAY_TRADE` H1 / `SWING` H4, from the timeframe), `horizon_bars` (12 / 12 /
  30), and `expires_at = analysis_candle.close_time + horizon_bars *
  timeframe_duration` (→ `+3h` / `+12h` / `+5d`). Time-barrier metadata only;
  every `NO_TRADE` keeps `style` but has `horizon_bars = expires_at = None`.
- All arithmetic is `Decimal`; feature floats are converted with
  `Decimal(str(value))`; levels are exact and unrounded (no tick-size
  quantization in Phase 5).

Invariants (validated in code; violation → `RiskCalculationError`):

- BUY: `stop < entry < TP1 < TP2 < TP3`
- SELL: `TP3 < TP2 < TP1 < entry < stop`
- `abs(TPk - entry) == R * rr_k`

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
