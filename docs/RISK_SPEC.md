# VSignal Risk Specification

Canonical formula contract for the Phase 5 risk / trade-level engine
(`services/engine/app/risk/`). Product source of truth:
[`RESEARCH_AND_SYSTEM_SPEC.md`](RESEARCH_AND_SYSTEM_SPEC.md) §11, §13. Where that
document was loose ("configurable", "quality penalty"), the definitions here are
authoritative for Phase 5.

- **Risk version:** `risk-v0.1`
- **Paired with:** `strategy_version = "trend-baseline-v0.1"`,
  `feature_version = "features-v0.1"`
- **Public API:** `evaluate_risk(signal, features, analysis_candle, entry_price) -> RiskDecision`
- **Not in scope:** live/next-bar execution price, slippage, spread, fees,
  position sizing, leverage, order placement, persistence, backtesting, ML,
  Gemini. No HTTP endpoint.

The public evaluator takes **no config parameter**; it always uses the frozen
`risk-v0.1` constants. Any change to a multiplier, target R multiple, or hard
risk rule requires a new `risk_version`. These are research defaults, not claims
of optimality — they must be evaluated out-of-sample (Phase 7/8).

## Inputs

| Input | Meaning |
|---|---|
| `signal: SignalDecision` | the audited Phase 4 decision (not mutated) |
| `features: FeatureRow` | the aligned Phase 3 row (`is_ready == True` for a directional candidate) |
| `analysis_candle: Candle` | the closed candle the decision was produced from |
| `entry_price: Decimal` | the executable / reference entry, **supplied explicitly** by the caller |

### `analysis_price` vs `entry`

`analysis_price = analysis_candle.close` — the authoritative price of the closed
candle the feature/signal decision came from. `entry` is the caller-supplied
executable/reference price. They are **separate concepts** and both are stored in
`RiskDecision`. Phase 5 does not fetch or infer either:

- Phase 7 (backtest) will pass a next executable historical price plus costs.
- A future live orchestration layer will pass a fresh provider quote.

**No execution-deviation rule in v0.1.** The research spec notes that `entry` can
materially deviate from `analysis_price`, but no numerical threshold is frozen
yet. Phase 5 records both, never hides the difference, and never rejects on an
invented `0.5 ATR` / `1%` cutoff. A later `risk_version` may add a versioned
policy after empirical evaluation.

## Alignment / input validation → `RiskInputError`

- `signal.strategy_version == "trend-baseline-v0.1"`
- `signal.feature_version == features.feature_version == "features-v0.1"`
- `signal.symbol == features.symbol == analysis_candle.symbol`, and it is exactly
  one of `BTCUSDT / ETHUSDT / BNBUSDT / SOLUSDT` (canonical, not a case variant)
- `signal.timeframe == features.timeframe == analysis_candle.timeframe`, exactly
  one of `M15 / H1 / H4`
- `signal.analysis_open_time == features.open_time == analysis_candle.open_time`
- `analysis_candle.is_closed is True`
- for a directional candidate: `features.is_ready is True`; `entry_price` is a
  `Decimal` (not float/int), finite, and `> 0`; `atr14` / `structure_low20`
  (BUY) / `structure_high20` (SELL) are non-`None` and finite

Any mismatch or corruption is a `RiskInputError` — never a silent reconcile,
never a `NO_TRADE` reason.

## Numeric / precision policy

1. `analysis_price` and `entry` stay `Decimal`.
2. Required finite `FeatureRow` floats are converted with `Decimal(str(value))`
   — **not** `Decimal(value)` (which would carry binary-float noise).
3. All stop / R / target arithmetic is `Decimal`. No binary float in final
   trade-level math.
4. Output never contains Decimal `NaN` / `Infinity`.
5. Phase 5 produces **exact theoretical Decimal levels** and performs **no
   arbitrary display rounding**. Symbol tick-size quantization belongs to an
   execution/provider-precision layer when authoritative precision metadata is
   available.

## Frozen `risk-v0.1` constants

| Name | Value |
|---|---|
| `structure_buffer_atr` | `0.25` |
| `min_stop_atr` | `1.25` |
| `max_stop_atr` | `3.0` |
| `tp1_r` / `tp2_r` / `tp3_r` | `2` / `3` / `4` |

## BUY trade geometry

```
recent_swing_low = structure_low20
atr              = ATR14

structure_stop           = recent_swing_low - 0.25 * atr
minimum_stop             = entry - 1.25 * atr

structure_risk_distance  = entry - structure_stop
minimum_risk_distance    = 1.25 * atr
risk_distance            = max(structure_risk_distance, minimum_risk_distance)

stop = entry - risk_distance          # == min(structure_stop, minimum_stop)
```

## SELL trade geometry (mirror of BUY)

```
recent_swing_high = structure_high20
atr               = ATR14

structure_stop           = recent_swing_high + 0.25 * atr
minimum_stop             = entry + 1.25 * atr

structure_risk_distance  = structure_stop - entry
minimum_risk_distance    = 1.25 * atr
risk_distance            = max(structure_risk_distance, minimum_risk_distance)

stop = entry + risk_distance          # == max(structure_stop, minimum_stop)
```

`structure_low20` / `structure_high20` are already the **causal** Phase 3
prior-window structure features — Phase 5 never touches the current or a future
candle's high/low.

## Maximum stop-distance filter

```
max_allowed_risk_distance = 3.0 * ATR14
risk_distance >  max_allowed_risk_distance  -> NO_TRADE, reason STOP_TOO_WIDE
risk_distance == max_allowed_risk_distance  -> allowed
```

For a `STOP_TOO_WIDE` rejection the `RiskDecision` keeps the diagnostics
(`atr14`, `structure_reference`, `structure_stop`, `minimum_stop`,
`risk_distance`, `max_allowed_risk_distance`, `stop`, `entry`), emits **no
targets**, and sets `direction = NO_TRADE`.

## R and take-profit targets (accepted plan)

```
R = abs(entry - stop)          # must equal risk_distance, be > 0 and <= 3 * ATR14

BUY :  TP1 = entry + 2R,  TP2 = entry + 3R,  TP3 = entry + 4R
SELL:  TP1 = entry - 2R,  TP2 = entry - 3R,  TP3 = entry - 4R
```

Each target is `{level: 1|2|3, price: Decimal, rr: 2|3|4}`, ordered by level.

### Trade-level invariants (checked in code → `RiskCalculationError` if broken)

- BUY: `stop < entry < TP1 < TP2 < TP3`
- SELL: `TP3 < TP2 < TP1 < entry < stop`
- `abs(TPk.price - entry) == R * TPk.rr` for every target
- `R == risk_distance`, `R > 0`, `R <= 3 * ATR14`

## Expiry horizon (accepted plan)

Frozen MVP holding horizons, part of `risk-v0.1` (a change requires a new
`risk_version`; no runtime configuration). The style/horizon mappings are
read-only `MappingProxyType` objects with no reachable backing dict, so a caller
cannot mutate the production contract at runtime. `style` is derived **only**
from the canonical timeframe, so they can never disagree; durations use the
canonical `TIMEFRAME_SECONDS` mapping.

| timeframe | `style` | `horizon_bars` | duration |
|---|---|---|---|
| `M15` | `SCALPING` | 12 | 3 hours |
| `H1` | `DAY_TRADE` | 12 | 12 hours |
| `H4` | `SWING` | 30 | 5 days |

```
expires_at = analysis_candle.close_time + horizon_bars * timeframe_duration
```

Timezone-aware UTC arithmetic. Computed from `close_time`, **not** `open_time`;
no wall clock; no future-candle lookup. This is **time-barrier metadata only** —
Phase 7 will decide whether TP / SL / expiry occurred first.

The Phase 5 input boundary enforces this: `analysis_candle.open_time`,
`analysis_candle.close_time`, `signal.analysis_open_time`, and
`features.open_time` must each be timezone-aware with `utcoffset() ==
timedelta(0)` — a naive or non-UTC-offset timestamp is a `RiskInputError`, never
silently reinterpreted.

- Accepted BUY/SELL: `style` set, `horizon_bars` set, `expires_at` set.
- Every final `NO_TRADE` (`SIGNAL_NOT_DIRECTIONAL` / `ATR_TOO_SMALL` /
  `STOP_TOO_WIDE`): `style` still set (from the timeframe), `horizon_bars = None`,
  `expires_at = None`.

## Risk NO_TRADE reasons (stable set)

| Reason | When |
|---|---|
| `SIGNAL_NOT_DIRECTIONAL` | `signal.direction == NO_TRADE` — no stop/targets computed; `entry` / `stop` / `risk_distance` `None`; `targets` empty |
| `ATR_TOO_SMALL` | ready row, structurally valid, but `ATR14 == 0` — no stop/targets; `entry` and `atr14` kept for audit |
| `STOP_TOO_WIDE` | required `risk_distance > 3 * ATR14` — diagnostics kept, no targets |

`RR_INVALID` / `SPREAD_TOO_WIDE` / `SLIPPAGE_TOO_HIGH` / `EXECUTION_DEVIATION`
are **not** implemented — Phase 5 v0.1 has no frozen spread/slippage/deviation
policy, and the deterministic 2R/3R/4R formula already guarantees the RR
multiples of a valid plan.

## `RiskDecision` fields

`risk_version`, `strategy_version`, `feature_version`; `symbol`, `timeframe`,
`analysis_open_time`; `style` (always set, from the timeframe);
`candidate_direction` (Phase 4 direction), `direction` (final post-risk
direction); `analysis_price`, `entry`; `atr14`, `structure_reference`,
`structure_stop`, `minimum_stop`, `risk_distance`, `max_allowed_risk_distance`,
`stop`; `targets` (tuple of `Target`); `horizon_bars` / `expires_at`
(accepted plan only, else `None`); `signal_strength` (copied unchanged from
Phase 4), `confidence` (typed `None`); `risk_reasons` (tuple of the codes above,
empty for an accepted plan).

The model is frozen. Phase 5 does not recompute the Phase 4 technical score and
never calls `signal_strength` a probability or confidence.

## Errors

- `RiskInputError` — metadata/version/alignment mismatch, non-canonical
  symbol/timeframe, directional signal with a non-ready or corrupted FeatureRow,
  non-closed analysis candle, non-`Decimal`/non-finite/non-positive `entry_price`,
  `None`/`NaN`/`±Inf`/negative `atr14` on a ready row.
- `RiskCalculationError` — `risk_distance <= 0`, `R != abs(entry - stop)`, broken
  target ordering, broken target R-multiple, `R` exceeding the max after
  acceptance. Never a malformed plan, never a silent clamp.

Normal risk-quality rejection is a `RiskDecision` with `direction = NO_TRADE`,
not an exception.

## Position sizing — out of scope

No account balance, risk %, lot/position size, leverage, margin, or Kelly. Phase
5 is trade-level geometry only.

## Versioning

Phase 5 owns the geometry above. Persistence is Phase 6; historical execution
price, slippage, spread, and fees are Phase 7; calibrated confidence is Phase 13.
