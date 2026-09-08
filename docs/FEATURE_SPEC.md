# VSignal Feature Specification

Canonical formula contract for the Phase 3 feature engine
(`services/engine/app/features/`). Where the master specification
([`RESEARCH_AND_SYSTEM_SPEC.md`](RESEARCH_AND_SYSTEM_SPEC.md) §9) left formulas
open, the definitions here are authoritative for Phase 3. These formulas are
**VSignal's own** — no TA library is used, and different libraries use different
seeds.

- **Feature version:** `features-v0.1`
- **Entry point:** `calculate_features(candles: Sequence[Candle]) -> list[FeatureRow]`
- **Not in scope:** any BUY/SELL/NO_TRADE, Entry/SL/TP, confidence, scoring,
  persistence, ML, or network behaviour.

## Input contract

The engine receives a `Sequence[Candle]` (the Phase 2 normalized model) for
exactly one symbol and one timeframe. It validates, defensively:

- non-empty (an empty sequence returns `[]`);
- the symbol is **exactly** one of `BTCUSDT` / `ETHUSDT` / `BNBUSDT` / `SOLUSDT`
  and the timeframe **exactly** one of `M15` / `H1` / `H4` — canonical normalized
  Phase 2 values, not a case variant (`"h1"` is rejected). Validated with the
  Phase 2 `validate_symbol` / `validate_timeframe` and an equality check;
- every candle has that same `symbol` and `timeframe`;
- every candle has `is_closed == True`;
- `open`, `high`, `low`, `close`, `volume`, `quote_volume` are **finite**
  `Decimal` values — `NaN`, `sNaN`, `Infinity`, `-Infinity` are rejected
  (`Decimal.is_finite()`);
- Phase 2 `validate_candle` passes for each candle (OHLC invariants, non-negative
  volume/quote_volume/trade_count, `open_time < close_time`);
- Phase 2 `validate_sequence` passes: strictly increasing `open_time`, no
  duplicates, exact timeframe spacing (no gaps).

Any violation raises `FeatureInputError` (never `decimal.InvalidOperation`,
`OverflowError`, `ValueError`, or `KeyError`). The engine never sorts, de-dupes,
or fabricates candles. Input `Candle` objects are not mutated.

## Numeric boundary — Decimal → float

Phase 2 keeps market-data prices/volumes as `Decimal`. Phase 3 crosses to
ordinary Python `float` at **one place**: the top of `calculate_features`, where
validated `close`, `high`, `low`, `volume` are converted with `float(...)` for
indicator math.

- The `Candle` model itself is never converted.
- The input Decimals are checked finite before conversion (above), and each
  converted `float` is checked finite too: a finite Decimal whose magnitude
  overflows `float` (e.g. `1e400 → inf`) is rejected as `FeatureInputError`
  before any indicator math.
- Every numeric feature output is a **finite `float` or `None`**.
- `NaN`, `Infinity`, `-Infinity` are never emitted. A computed non-finite value
  raises `FeatureCalculationError` (a bug guard, distinct from
  `FeatureInputError`).
- Warm-up / not-yet-available features are `None`, never `NaN`.

Rationale: `Decimal` is authoritative storage/transport precision; float64 is the
analysis / future-ML representation.

## No-lookahead policy

For the feature row at candle `t`, only `candles[0..t]` may be used. No centered
windows, no future-confirmed pivots, no future extrema, no full-dataset
normalization, no backfilling or interpolation from later rows. Rolling windows
end at `t`, except where a definition explicitly uses only prior candles
(`t-1` and earlier).

**Prefix invariance** is enforced by tests: features for rows `0..N-1` computed
on `candles[0:N]` are identical to those rows when computed on `candles[0:N+K]`
for any `K`.

## Warm-up & alignment

Exactly one `FeatureRow` is returned per input `Candle`, aligned by `open_time`
(also carrying `symbol`, `timeframe`, `feature_version`). Warm-up rows are
returned with `None` values — never dropped.

## Formulas

Notation: `close_t`, `high_t`, `low_t`, `volume_t` are the float values at index
`t`; `mean` is arithmetic; `pop_std(x)` is population standard deviation
`sqrt(sum((x_i - mean(x))^2) / len(x))` (`ddof = 0`).

### EMA20 / EMA50 / EMA100

```
alpha  = 2 / (period + 1)
EMA[period-1] = mean(close_0 .. close_(period-1))        # simple-mean seed
EMA[t]       = alpha * close_t + (1 - alpha) * EMA[t-1]  for t >= period
EMA[0 .. period-2] = None
```

Not seeded from the first close.

**Normalized slope** (EMA20, EMA50 only):
`ema_slope_t = EMA_t / EMA_(t-1) - 1`, defined only when both are available and
`EMA_(t-1) != 0`, else `None`. Ratio form is used because BTC/ETH/BNB/SOL prices
differ by orders of magnitude.

**Close distance:** `close_vs_ema_t = close_t / EMA_t - 1`, defined when `EMA_t`
is available and non-zero.

### RSI14 — Wilder

```
change_t = close_t - close_(t-1)
gain_t   = max(change_t, 0)
loss_t   = max(-change_t, 0)

avg_gain[14] = mean(gain_1 .. gain_14)      # first RSI at index 14
avg_loss[14] = mean(loss_1 .. loss_14)
avg_gain[t]  = (avg_gain[t-1] * 13 + gain_t) / 14   for t > 14
avg_loss[t]  = (avg_loss[t-1] * 13 + loss_t) / 14

RS  = avg_gain / avg_loss
RSI = 100 - 100 / (1 + RS)
```

Edge cases: `avg_gain == avg_loss == 0 → 50`; `avg_loss == 0 & avg_gain > 0 →
100`; `avg_gain == 0 & avg_loss > 0 → 0`. RSI stays within `[0, 100]`.

### True Range & ATR14 — Wilder

```
TR_0 = high_0 - low_0
TR_t = max(high_t - low_t, |high_t - close_(t-1)|, |low_t - close_(t-1)|)

ATR[13] = mean(TR_0 .. TR_13)                 # first ATR at index 13
ATR[t]  = (ATR[t-1] * 13 + TR_t) / 14         for t >= 14
ATR[0 .. 12] = None
```

`atr14_pct = ATR_t / close_t` when ATR is available and `close_t != 0`. ATR ≥ 0.

### ADX14 / +DI14 / -DI14 — Wilder

```
+DM_0 = -DM_0 = 0
up_move   = high_t - high_(t-1)
down_move = low_(t-1) - low_t
+DM_t = up_move   if (up_move > down_move and up_move > 0)   else 0
-DM_t = down_move if (down_move > up_move and down_move > 0) else 0
```

`TR`, `+DM`, `-DM` are each smoothed with the same Wilder running average as ATR
(arithmetic-mean seed over indices `0..13`, `DM_0 = 0` included), so the first
smoothed values are at index 13.

```
+DI14 = 100 * smoothed_+DM / smoothed_TR      (0 if smoothed_TR == 0)
-DI14 = 100 * smoothed_-DM / smoothed_TR      (0 if smoothed_TR == 0)
DX    = 100 * |+DI14 - -DI14| / (+DI14 + -DI14)   (0 if denominator == 0)

ADX[26] = mean(DX_13 .. DX_26)               # first ADX at index 26
ADX[t]  = (ADX[t-1] * 13 + DX_t) / 14         for t >= 27
```

`+DI ≥ 0`, `-DI ≥ 0`, `ADX` within `[0, 100]`.

### Bollinger Bands 20 / 2

Window = latest 20 closes **including current**; population std (`ddof = 0`);
multiplier 2.0. `None` for all five fields before 20 closes.

```
bb_middle20  = mean(window)
sigma        = pop_std(window)
bb_upper20_2 = bb_middle20 + 2 * sigma
bb_lower20_2 = bb_middle20 - 2 * sigma
bb_position20 = (close_t - bb_lower20_2) / (bb_upper20_2 - bb_lower20_2)
                = 0.5   when bb_upper20_2 == bb_lower20_2
bb_width20    = (bb_upper20_2 - bb_lower20_2) / bb_middle20
                = None  when bb_middle20 == 0
```

`bb_position20` is **not** clamped to `[0, 1]` — values outside carry breakout
information.

### Rolling return volatility 20

```
r_t = close_t / close_(t-1) - 1                 (None if close_(t-1) == 0)
return_volatility20[t] = pop_std(r_(t-19) .. r_t)   # 20 returns, incl. current
```

First value at index 20 (needs 21 closes / 20 returns). Not annualized. `None`
if any return in the window is undefined.

### Causal market structure 20 (prior candles only)

The window is the 20 candles **before** `t` — the current candle is excluded.
`None` / `False` before 20 prior candles exist.

```
structure_high20_t = max(high_(t-20) .. high_(t-1))
structure_low20_t  = min(low_(t-20)  .. low_(t-1))

distance_to_structure_high20 = (structure_high20 - close_t) / close_t   (signed)
distance_to_structure_low20  = (close_t - structure_low20) / close_t    (signed)

breakout_high20  = close_t > structure_high20     (strict)
breakdown_low20  = close_t < structure_low20      (strict)
```

Distances require `close_t != 0`. This is a rolling proxy, **not** a
future-confirmed pivot algorithm.

### Volume

```
volume_change_1_t = volume_t / volume_(t-1) - 1
                    None for index 0 or when volume_(t-1) == 0

baseline = volume_(t-20) .. volume_(t-1)          # 20 prior, current excluded
volume_zscore20_t = (volume_t - mean(baseline)) / pop_std(baseline)
                    None when pop_std(baseline) == 0
```

`volume_zscore20` first available at index 20. Current volume is excluded from
its own baseline so an anomaly is not diluted.

### Returns

```
return_k_t = close_t / close_(t-k) - 1     (None if close_(t-k) == 0)
```

`return_1` / `return_3` / `return_12` first available at index 1 / 3 / 12.

**24-hour equivalent.** Bars per 24h are derived from the canonical timeframe
length (`86400 // TIMEFRAME_SECONDS[timeframe]`), not parsed from strings:

| timeframe | bars per 24h |
|---|---|
| M15 | 96 |
| H1  | 24 |
| H4  | 6  |

`return_24h_equivalent_t = close_t / close_(t - bars_24h) - 1`, first available
after that many prior bars.

## Readiness

`is_ready` is `True` only when **every** numeric field in
`models.READINESS_FIELDS` (all numeric features except the two boolean breakout
flags) is non-`None` for that row. It is derived from the actual values, never
hardcoded as `index >= N`, so formula changes stay safe. The boolean flags do
not affect readiness.

For the current feature set the binding warm-up is **EMA100** (first value at
index 99) for all three timeframes — the 24h-equivalent return needs at most 96
prior bars (M15) — so the earliest ready row is index **99**.

## Finite-value policy

Every non-`None` numeric feature is finite. Division-by-zero and zero-variance
cases are handled by returning `None` (or `0.5` for `bb_position20` in a
zero-width band) — never `NaN` or `Infinity`. Internal corruption raises
`FeatureCalculationError`.

## FeatureRow fields

`feature_version`, `symbol`, `timeframe`, `open_time`;
`ema20`, `ema50`, `ema100`, `ema20_slope`, `ema50_slope`,
`close_vs_ema20`, `close_vs_ema50`, `close_vs_ema100`;
`rsi14`;
`atr14`, `atr14_pct`,
`bb_middle20`, `bb_upper20_2`, `bb_lower20_2`, `bb_position20`, `bb_width20`,
`return_volatility20`;
`adx14`, `plus_di14`, `minus_di14`;
`structure_high20`, `structure_low20`,
`distance_to_structure_high20`, `distance_to_structure_low20`,
`breakout_high20` (bool), `breakdown_low20` (bool);
`volume_change_1`, `volume_zscore20`;
`return_1`, `return_3`, `return_12`, `return_24h_equivalent`;
`is_ready` (bool).

All numeric fields are `float | None`. The model is frozen (immutable).
