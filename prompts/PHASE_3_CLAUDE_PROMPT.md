# VSignal — Phase 3 Claude Code Prompt

Use **Ponytail FULL**.

You are implementing **Phase 3 — Feature / Technical Indicator Engine** for VSignal.

Repository:
`Viqahh/VSignal`

Expected starting point:
- branch: `main`
- Phase 1 accepted
- Phase 2 accepted after the hardening patch
- accepted Phase 2 implementation commit: `6db27126dcb9382572d6120e8067778490e22e35`
- accepted Phase 2 hardening commit: `2ff60e60e15d9f2f7488f0dbcd6e9d3a4334a698`
- working tree must be clean before implementation

Phase 3 converts the already validated **closed Binance candles** into deterministic,
causal quantitative features that later phases will use for signal generation and ML.

This phase does **not** generate BUY/SELL/NO_TRADE, Entry/SL/TP, confidence,
backtests, ML predictions, Gemini explanations, or product UI.

Correct numerical definitions and lookahead prevention are more important than
feature count.

---

# 1. Mandatory reading order

Before modifying code, read completely:

1. `CLAUDE.md`
2. `CURRENT_PHASE.md`
3. `docs/RESEARCH_AND_SYSTEM_SPEC.md`
4. `docs/ARCHITECTURE.md`
5. `docs/DATA_SOURCES.md`
6. `docs/SIGNAL_SPEC.md`
7. `docs/TESTING_STRATEGY.md`
8. `docs/DECISIONS.md`
9. `docs/ROADMAP.md`
10. `AGENTS.md`
11. the existing Phase 2 market-data implementation and tests

At minimum inspect:

- `services/engine/app/market_data/models.py`
- `services/engine/app/market_data/validation.py`
- `services/engine/app/market_data/service.py`
- `services/engine/app/market_data/symbols.py`

Treat `docs/RESEARCH_AND_SYSTEM_SPEC.md` as source of truth.

This prompt provides the exact Phase 3 formula contract where the master
specification intentionally left implementation details open.

If there is a genuine conflict with the master specification, stop and report it
instead of silently choosing a different formula.

Before implementation, save this prompt into the repository as:

`prompts/PHASE_3_CLAUDE_PROMPT.md`

Also create:

`reviews/PHASE_3_REVIEW_CHECKLIST.md`

and the Phase 3 feature contract:

`docs/FEATURE_SPEC.md`

---

# 2. Phase transition

Phase 2 has now been externally reviewed and accepted.

Update status accurately:

- Phase 0 — DONE
- Phase 1 — DONE
- Phase 2 — DONE
- Phase 3 — ACTIVE during implementation
- Phase 4+ — LOCKED / FUTURE

Reference the Phase 2 hardening commit when useful:

`2ff60e6`

At completion, only if all Phase 3 acceptance criteria pass:

- Phase 3 — REVIEW_PENDING
- Phase 4 — LOCKED

Do not activate Phase 4 yourself.

Also correct any stale Phase 2 test-count statement such as `95 tests` if that
statement is touched: after the accepted hardening patch there were 106 tests
before Phase 3 additions.

---

# 3. Scope

Implement **Phase 3 only**.

Required baseline feature set:

## Trend
- EMA20
- EMA50
- EMA100
- EMA20 normalized slope
- EMA50 normalized slope
- close distance from EMA20
- close distance from EMA50
- close distance from EMA100

## Momentum
- RSI14

## Volatility
- ATR14
- ATR14 as percentage of close
- Bollinger Band middle/upper/lower
- Bollinger position
- Bollinger width
- rolling return volatility

## Trend strength
- ADX14
- +DI14
- -DI14

## Causal market structure
- prior rolling structure high
- prior rolling structure low
- distance to prior structure high
- distance to prior structure low
- breakout-above-prior-range flag
- breakdown-below-prior-range flag

## Volume
- one-bar volume change
- volume z-score against prior completed candles

## Returns
- return_1
- return_3
- return_12
- return_24h_equivalent

Required:
- deterministic formulas
- explicit warm-up behavior
- no lookahead
- finite output validation
- one canonical feature-row model
- feature versioning
- strong unit/reference tests
- integration with the existing normalized Candle input contract
- documentation

Do NOT implement:

- signal scoring
- BUY / SELL / NO_TRADE
- "bullish" or "bearish" decisions
- Entry
- Stop Loss
- TP1/TP2/TP3
- risk/reward
- signal persistence
- outcome tracking
- backtesting
- ML training
- Logistic Regression
- XGBoost
- probability calibration
- Gemini API
- chart vision
- daily scanner
- UI feature dashboards
- new public feature API unless there is a concrete Phase 3 requirement
- database tables
- caching
- WebSockets
- Redis
- queues
- order execution
- Futures/order-book/funding/open-interest data

Do not add TA-Lib, pandas-ta, `ta`, or another technical-analysis package as a
runtime dependency.

The VSignal feature formulas must remain under our control and be versioned.

---

# 4. Architectural direction

Add a small feature package under the engine, for example:

```text
services/engine/app/features/
├── __init__.py
├── models.py
├── engine.py
└── ... only additional small files that materially improve clarity
```

Do not mechanically create one file per indicator.

A compact split such as:

```text
models.py
trend.py
momentum.py
volatility.py
structure.py
engine.py
```

is acceptable only if the implementation is genuinely clearer than a smaller
layout.

Use Ponytail FULL.

Do not introduce:
- repository patterns
- indicator registries
- plugin systems
- strategy factories
- dynamic indicator discovery
- dependency-injection frameworks

A direct pure-function feature engine is preferred.

---

# 5. Numeric boundary: Decimal market data -> feature floats

Phase 2 intentionally preserves market-data price/volume precision as `Decimal`.

For technical features and future ML, Phase 3 may cross into ordinary Python
floating-point values at **one explicit feature-computation boundary**.

Policy:

1. Input Candles remain the canonical Phase 2 `Decimal` objects.
2. Validate all numeric inputs are finite and structurally valid before feature computation.
3. Convert validated Decimal price/volume values to Python `float` only inside
   the feature engine when required for indicator math.
4. All Phase 3 feature outputs must be finite `float` values or `None`.
5. Never emit `NaN`, `Infinity`, or `-Infinity`.
6. Warm-up/unavailable features use `None`, not NaN.
7. Do not convert the Phase 2 Candle model itself from Decimal to float.

Document this explicitly in `docs/FEATURE_SPEC.md`.

This is an intentional boundary:
- Decimal = authoritative market-data storage/transport precision
- float64-style feature values = numerical analysis / future ML representation

---

# 6. Canonical feature model

Create one canonical immutable/frozen model representing features for one candle.

A reasonable shape is:

```text
feature_version
symbol
timeframe
open_time

ema20
ema50
ema100
ema20_slope
ema50_slope
close_vs_ema20
close_vs_ema50
close_vs_ema100

rsi14

atr14
atr14_pct

bb_middle20
bb_upper20_2
bb_lower20_2
bb_position20
bb_width20

return_volatility20

adx14
plus_di14
minus_di14

structure_high20
structure_low20
distance_to_structure_high20
distance_to_structure_low20
breakout_high20
breakdown_low20

volume_change_1
volume_zscore20

return_1
return_3
return_12
return_24h_equivalent

is_ready
```

Use naming that is explicit and stable. If you choose slightly different field
names for clarity, document the exact mapping.

Suggested initial feature version:

`features-v0.1`

Do not add a "confidence" or "signal" field.

---

# 7. Input requirements

The feature engine receives:

```text
Sequence[Candle]
```

for exactly one:
- symbol
- timeframe

The input must already represent closed candles.

Validate defensively that:

- sequence is non-empty when feature calculation is requested
- all candles have the same symbol
- all candles have the same timeframe
- all candles are `is_closed == True`
- chronological order is strictly increasing
- no duplicate open times
- expected interval spacing is valid
- required numerical Candle fields are finite/valid

Reuse existing Phase 2 validation where sensible instead of duplicating it.

Do not silently sort malformed input if the contract expects chronological input.
Fail clearly.

Do not accept mixed-symbol or mixed-timeframe sequences.

---

# 8. Causality / no-lookahead rule

This is non-negotiable.

For feature row at candle `t`:

```text
feature[t]
```

may use only:

```text
candles[0..t]
```

and never:

```text
candles[t+1...]
```

No centered rolling windows.

No future-confirmed pivot points.

No future extrema.

No normalization using full-dataset mean/std.

No backfilling values from future rows.

No interpolation using future observations.

All rolling windows must end at the current candle or, where explicitly stated
below, use only **prior candles excluding the current candle**.

Add tests that prove prefix invariance:

If features are calculated on:

```text
candles[0:N]
```

then the feature values for those N rows must be unchanged when the same
function is later called on:

```text
candles[0:N+K]
```

for any future extension K.

This is one of the most important Phase 3 tests.

---

# 9. EMA contract

Periods:

```text
EMA20
EMA50
EMA100
```

Use standard recursive EMA:

```text
alpha = 2 / (period + 1)

EMA_t = alpha * close_t + (1 - alpha) * EMA_(t-1)
```

### Seed

Seed each EMA with the simple arithmetic mean of the first `period` closes.

Therefore:

```text
EMA(period) is None for indices 0 .. period-2
first EMA appears at index period-1
```

Do not seed from the first close.

Do not use a library default whose initialization differs silently.

### EMA normalized slope

For EMA20 and EMA50:

```text
ema_slope_t = EMA_t / EMA_(t-1) - 1
```

Only defined when both current and previous EMA are available and previous EMA
is non-zero.

Otherwise `None`.

Do not use absolute price-unit slope because BTC, ETH, BNB, and SOL have very
different price scales.

### Close distance from EMA

For each EMA:

```text
close_vs_ema = close_t / EMA_t - 1
```

Only defined when EMA is available and non-zero.

---

# 10. RSI14 contract

Use **Wilder RSI**, period 14.

For consecutive closes:

```text
change_t = close_t - close_(t-1)
gain_t = max(change_t, 0)
loss_t = max(-change_t, 0)
```

The first RSI requires 14 changes, therefore it first appears at index 14
(the 15th candle).

Initial averages:

```text
avg_gain_14 = mean(gain_1 .. gain_14)
avg_loss_14 = mean(loss_1 .. loss_14)
```

Subsequent Wilder smoothing:

```text
avg_gain_t = (prev_avg_gain * 13 + gain_t) / 14
avg_loss_t = (prev_avg_loss * 13 + loss_t) / 14
```

Then:

```text
RS = avg_gain / avg_loss
RSI = 100 - 100 / (1 + RS)
```

Required edge cases:

```text
avg_gain == 0 and avg_loss == 0 -> RSI = 50
avg_loss == 0 and avg_gain > 0  -> RSI = 100
avg_gain == 0 and avg_loss > 0  -> RSI = 0
```

RSI must stay within `[0, 100]` within numerical tolerance.

No future candles.

---

# 11. True Range and ATR14 contract

True Range:

For index 0:

```text
TR_0 = high_0 - low_0
```

For t > 0:

```text
TR_t = max(
    high_t - low_t,
    abs(high_t - close_(t-1)),
    abs(low_t - close_(t-1))
)
```

ATR14 uses Wilder smoothing.

Seed:

```text
ATR14 at index 13 = mean(TR_0 .. TR_13)
```

Before index 13:

```text
ATR14 = None
```

Subsequent:

```text
ATR_t = (prev_ATR * 13 + TR_t) / 14
```

### ATR percentage

```text
atr14_pct = ATR14 / close_t
```

Only defined when ATR exists and close is non-zero.

ATR cannot be negative.

---

# 12. ADX14 / +DI14 / -DI14 contract

Use the classic Wilder directional-movement calculation.

For t = 0:

```text
+DM_0 = 0
-DM_0 = 0
```

For t > 0:

```text
up_move   = high_t - high_(t-1)
down_move = low_(t-1) - low_t

+DM_t = up_move
        if up_move > down_move and up_move > 0
        else 0

-DM_t = down_move
        if down_move > up_move and down_move > 0
        else 0
```

Smooth TR, +DM, and -DM with the same Wilder-14 RMA convention used for ATR.

The first smoothed values occur at index 13:

```text
smoothed_TR14
smoothed_+DM14
smoothed_-DM14
```

Use the arithmetic mean seed over indices `0..13`, with `DM_0 = 0`.

Directional indicators:

```text
+DI14 = 100 * smoothed_+DM14 / smoothed_TR14
-DI14 = 100 * smoothed_-DM14 / smoothed_TR14
```

If smoothed TR is zero:

```text
+DI14 = 0
-DI14 = 0
```

Directional index:

```text
DX = 100 * abs(+DI14 - -DI14) / (+DI14 + -DI14)
```

If denominator is zero:

```text
DX = 0
```

ADX seed:

Take the arithmetic mean of the first 14 available DX values:

```text
DX indices 13 .. 26
```

Therefore:

```text
first ADX14 appears at index 26
```

Subsequent Wilder smoothing:

```text
ADX_t = (prev_ADX * 13 + DX_t) / 14
```

Required:
- +DI >= 0
- -DI >= 0
- ADX within `[0,100]` within numerical tolerance
- no future data

Do not use a library ADX with an undocumented seed convention.

---

# 13. Bollinger Bands contract

Period:

```text
20
```

Multiplier:

```text
2.0
```

For each current rolling window of the latest 20 closes **including current**:

```text
middle = arithmetic mean(close window)
sigma  = population standard deviation of close window
         sqrt(sum((x - mean)^2) / 20)

upper = middle + 2 * sigma
lower = middle - 2 * sigma
```

Use **population standard deviation (`ddof=0`)**, not sample standard deviation.

Before 20 closes are available:

```text
all Bollinger fields = None
```

### Bollinger position

```text
bb_position = (close - lower) / (upper - lower)
```

If:

```text
upper == lower
```

then define:

```text
bb_position = 0.5
```

This avoids NaN/Infinity in a zero-volatility window.

Do not clamp the normal position to `[0,1]`; values above 1 or below 0 can carry
useful breakout information.

### Bollinger width

```text
bb_width = (upper - lower) / middle
```

If middle is zero:

```text
bb_width = None
```

---

# 14. Rolling return volatility contract

Use simple one-bar returns:

```text
r_t = close_t / close_(t-1) - 1
```

Define:

```text
return_volatility20
```

as the **population standard deviation (`ddof=0`) of the latest 20 one-bar
returns, including the current one-bar return**.

This means the first value requires:
- 21 closes
- 20 returns

and first appears at index 20.

Do not annualize.

This is a dimensionless rolling market-volatility feature, not an annualized
volatility estimate.

If any required denominator close is zero, the corresponding return and window
are unavailable (`None`) rather than producing infinity.

---

# 15. Causal structure contract

Do **not** implement a future-confirmed pivot/swing algorithm.

For Phase 3, "swing high/low" means a causal rolling market-structure proxy
based only on **prior completed candles**.

Use lookback:

```text
20 prior candles
```

For current candle `t`:

```text
structure_high20_t = max(high_(t-20) .. high_(t-1))
structure_low20_t  = min(low_(t-20)  .. low_(t-1))
```

The current candle is explicitly excluded.

Before 20 prior candles exist:

```text
structure_high20 = None
structure_low20 = None
distance fields = None
breakout flags = False
breakdown flags = False
```

### Distances

When available and current close is non-zero:

```text
distance_to_structure_high20 =
    (structure_high20 - close_t) / close_t

distance_to_structure_low20 =
    (close_t - structure_low20) / close_t
```

These values are intentionally signed.

A breakout above prior structure may make distance-to-high negative.

### Breakout

```text
breakout_high20 =
    close_t > structure_high20
```

### Breakdown

```text
breakdown_low20 =
    close_t < structure_low20
```

Strict inequality.

Do not use current candle high/low in the prior structure window.

This exclusion must have direct unit tests.

---

# 16. Volume features contract

## One-bar volume change

```text
volume_change_1 =
    volume_t / volume_(t-1) - 1
```

First row is `None`.

If previous volume is zero:

```text
volume_change_1 = None
```

Never return infinity.

## Volume z-score 20

Compare the **current candle volume** against the **20 prior completed candle
volumes**, excluding current:

```text
baseline = volumes_(t-20) .. volumes_(t-1)

mean = arithmetic mean(baseline)
sigma = population standard deviation(baseline)

volume_zscore20 = (volume_t - mean) / sigma
```

First available at index 20.

If sigma is zero:

```text
volume_zscore20 = None
```

Do not return infinity and do not fabricate an arbitrary very large z-score.

Excluding current from the baseline is deliberate so the current observation does
not dilute its own anomaly score.

---

# 17. Return features contract

Use simple returns:

```text
return_k_t =
    close_t / close_(t-k) - 1
```

for:

```text
k = 1
k = 3
k = 12
```

If the denominator is zero:

```text
return = None
```

Warm-up:

```text
return_1  first available at index 1
return_3  first available at index 3
return_12 first available at index 12
```

## 24-hour equivalent return

Map the canonical timeframe to the number of bars representing 24 hours:

```text
M15 -> 96 bars
H1  -> 24 bars
H4  -> 6 bars
```

Then:

```text
return_24h_equivalent =
    close_t / close_(t-bars_24h) - 1
```

It becomes available only after that many prior bars.

Do not infer timeframe duration from arbitrary raw strings; reuse the canonical
timeframe mapping.

---

# 18. Feature readiness

Each feature row must expose:

```text
is_ready: bool
```

For Phase 3:

`is_ready == True`

only when **all numeric baseline features required by Phase 3** are available and
finite for that row.

Boolean breakout/breakdown flags do not block readiness.

This creates one strict analysis-ready state for later Phase 4.

Given the current feature set, the longest common warm-up is expected to be
driven by EMA100 / 24h-equivalent history depending on timeframe.

Do not hardcode readiness as:

```text
index >= 99
```

Instead derive readiness from the actual required feature values so formula
changes remain safe.

Test the earliest ready index for each timeframe.

Do not drop warm-up rows from the core calculation output.
Return one aligned FeatureRow per input Candle.

Warm-up values must be `None`.

This makes alignment explicit and prevents accidental row shifts.

---

# 19. Finite output guard

After calculating a feature row:

- every non-None numeric feature must be finite
- `NaN`, `Infinity`, and `-Infinity` are invalid
- reject internal calculation corruption with a typed feature-calculation error
  rather than silently serializing invalid values

Create a small Phase 3 error type if necessary, e.g.:

```text
FeatureCalculationError
FeatureInputError
```

Do not reuse `MarketDataInvalid` for bugs internal to feature computation unless
the failure is genuinely an invalid Candle input.

Keep error semantics clear.

---

# 20. Feature engine API

Provide a direct Python API such as:

```python
calculate_features(candles: Sequence[Candle]) -> list[FeatureRow]
```

or an equivalently simple `FeatureEngine.calculate(...)`.

Do not add a new internet-facing FastAPI feature endpoint in Phase 3 unless there
is a concrete requirement not already satisfied by the internal engine.

The Phase 4 signal engine will consume this feature output directly.

No database writes.

No network calls.

Phase 3 feature computation must be pure/deterministic for identical input.

---

# 21. Complexity / performance

Input range from Phase 2 is already bounded.

Avoid obviously quadratic algorithms over the full history.

Rolling 20-candle operations may use a simple bounded window because the window
is small.

Do not add a dataframe framework solely for performance.

A clear O(N * small_fixed_window) implementation is acceptable.

EMA / RSI / ATR / ADX should naturally be O(N).

Do not add caching before measured need.

---

# 22. Reference testing philosophy

Do not write tests that merely duplicate the production implementation line for
line.

Each formula needs independent verification through at least one of:

- small hand-computable sequences
- frozen expected values
- a separately derived reference fixture
- property/invariant tests

Do not add a technical-analysis library as a permanent dependency merely to make
tests pass.

If you temporarily use an external calculation tool/library during development
to cross-check values, do not make the final test suite depend on it. Record the
formula convention and fixed expected values in the tests/docs.

Formula conventions matter because different libraries use different seeds.
The VSignal formulas in this Phase 3 prompt are authoritative for Phase 3.

Use appropriate numeric tolerances.

Do not assert exact binary floating-point equality for recursive indicators
unless the value is mathematically exact.

---

# 23. Required tests — input and alignment

Test at minimum:

- empty input behavior
- one valid closed candle
- mixed symbol rejected
- mixed timeframe rejected
- open/unclosed candle rejected
- duplicate timestamps rejected
- out-of-order input rejected
- candle-gap input rejected
- output length equals input length
- output `open_time`, symbol, timeframe align exactly with source candle
- input Candle objects are not mutated

---

# 24. Required tests — no lookahead

Add explicit causality tests.

## Prefix invariance

For a deterministic candle series:

1. calculate features on first N candles
2. calculate features on first N+K candles
3. verify every feature in rows `0..N-1` is unchanged

Test with N large enough for all indicators to be ready.

## Structure exclusion

Construct a case where the current candle has a huge high/low.

Verify:
- `structure_high20` is computed from prior candles only
- `structure_low20` is computed from prior candles only
- current candle cannot move its own prior structure boundary

This test is mandatory.

---

# 25. Required tests — EMA

For EMA20 / EMA50 / EMA100:

- warm-up positions are `None`
- first EMA seed equals exact simple mean of initial period closes
- next EMA follows the recursive formula
- constant-price input stays constant once initialized
- slope is zero for constant-price input
- normalized close-vs-EMA is zero for constant price
- no future values affect prior EMA

Use a simple increasing sequence for at least one hand-calculated seed/update.

---

# 26. Required tests — RSI14

Test:

- first RSI appears at index 14
- strictly rising series -> RSI approaches/is 100 after seed
- strictly falling series -> RSI approaches/is 0
- flat series -> RSI = 50
- one hand/frozen reference sequence matches expected RSI values
- RSI always finite and within 0..100

---

# 27. Required tests — ATR14

Test:

- TR for first candle = high-low
- TR gap behavior uses previous close correctly
- ATR warm-up indices
- first ATR seed is mean of first 14 TR values
- next ATR uses Wilder update
- constant identical OHLC range produces expected stable ATR
- ATR >= 0
- ATR pct computed correctly

---

# 28. Required tests — ADX14

ADX deserves special attention.

Test:

- +DM / -DM directional rules
- equal up/down movement does not incorrectly set both DMs
- first DI values appear according to documented smoothing seed
- first ADX appears at index 26
- strong monotonic trend yields high directional dominance in the expected side
- flat market produces finite values, not NaN
- denominator-zero path gives DX = 0
- frozen expected values for a non-trivial deterministic series
- ADX within 0..100

Do not accept "the values look reasonable" as validation.

---

# 29. Required tests — Bollinger and volatility

Bollinger:

- unavailable before 20 closes
- middle = arithmetic mean
- population standard deviation (`ddof=0`)
- upper/lower use exactly 2 sigma
- flat 20-candle window -> upper == lower and position == 0.5
- breakout close may produce position > 1
- width finite or None by documented zero-middle rule

Rolling return volatility:

- unavailable before 20 returns / 21 closes
- uses population std
- constant-return sequence yields expected result
- no annualization
- zero denominator close does not produce infinity

---

# 30. Required tests — structure

Test:

- requires 20 prior candles
- current candle excluded
- correct prior high
- correct prior low
- signed distances
- breakout strict `>`
- exact equality is not breakout
- breakdown strict `<`
- exact equality is not breakdown
- warm-up flags remain False

---

# 31. Required tests — volume

Test:

- first volume change is None
- normal volume change correct
- previous volume zero -> None
- z-score unavailable before 20 prior volumes
- current volume excluded from z-score baseline
- hand-calculated z-score
- zero baseline standard deviation -> None
- no NaN/Infinity

---

# 32. Required tests — returns

Test:

- return_1
- return_3
- return_12
- warm-up locations
- denominator-zero behavior -> None
- 24h mapping:
  - M15 -> 96
  - H1 -> 24
  - H4 -> 6
- exact expected 24h-equivalent calculation for each timeframe

---

# 33. Required tests — readiness

For each timeframe:

- early rows are not ready
- latest row becomes ready only after every required numeric feature is available
- `is_ready` never becomes true while a required field is None
- all non-None numeric fields in a ready row are finite

Explicitly test expected earliest readiness based on the implemented formulas,
rather than relying only on a vague `>= N` assertion.

---

# 34. Integration with real-shape candles

Reuse Phase 2 fixture helpers where appropriate.

Also create a deterministic synthetic candle generator for feature tests.

Do not commit thousands of candles in JSON if a small deterministic generator can
create them more clearly.

For at least one integration test:

```text
raw Binance-shape rows
-> Phase 2 parsing/validation
-> Candle sequence
-> Phase 3 feature calculation
```

Verify the result is aligned and finite once ready.

No network required.

---

# 35. Feature documentation

Create:

`docs/FEATURE_SPEC.md`

This is now the canonical formula document for the Phase 3 feature engine.

Include:

- feature version
- input contract
- Decimal -> float boundary
- warm-up semantics
- no-lookahead policy
- exact EMA formula/seed
- RSI14 Wilder formula/seed
- ATR14 formula/seed
- ADX14/+DI/-DI formula/seed
- Bollinger 20/2 population std
- rolling return volatility20
- causal prior structure20
- volume change/z-score20
- return formulas
- 24h bar mapping
- readiness definition
- finite-value policy
- list of fields

Keep it technical and precise.

Do not copy the entire master specification.

---

# 36. Existing documentation updates

Review/update only where Phase 3 changes project truth:

- `CURRENT_PHASE.md`
- `README.md`
- `docs/ROADMAP.md`
- `docs/ARCHITECTURE.md`
- `docs/TESTING_STRATEGY.md`
- `docs/DECISIONS.md` only for actual Phase 3 decisions
- `docs/SIGNAL_SPEC.md` only if a pointer to `FEATURE_SPEC.md` improves clarity

Do not modify:
- Gemini-first decision
- future ML scope
- Phase 4 signal thresholds unless required for a documentation link

Do not create:
- `MODEL_CARD.md`
- ML training docs that pretend a model exists

---

# 37. Dependency policy

Prefer no new heavy runtime dependency.

Do not add:
- pandas
- numpy
- scipy
- TA-Lib
- pandas-ta
- `ta`

unless you can demonstrate a concrete Phase 3 need that cannot reasonably be
satisfied with the Python standard library and current dependencies.

If you believe a dependency is genuinely required, stop and explain why before
adding it.

Given the current fixed windows and four-symbol MVP, a clean standard-library
implementation should be sufficient.

---

# 38. CI

Existing engine CI already runs:

```text
ruff check .
pytest -q
```

All Phase 3 tests must run under ordinary pytest.

CI must:
- remain deterministic
- make no Binance network calls for Phase 3 tests
- require no API key
- require no Gemini key

Do not alter web CI unless the web app is actually changed, which should not be
necessary in Phase 3.

---

# 39. Phase 3 acceptance criteria

Phase 3 is complete only when all of the following are true.

## Status/scope
- Phase 2 marked DONE
- Phase 3 is REVIEW_PENDING at completion
- Phase 4 remains LOCKED
- no Phase 4+ functionality implemented

## Input integrity
- closed Candle sequence only
- one symbol/timeframe per calculation
- chronological/no duplicates/no gaps
- existing Phase 2 contract preserved

## Numeric policy
- Decimal Candle input remains unchanged
- explicit Decimal -> float feature boundary
- outputs are finite float or None
- no NaN/Infinity

## Trend
- EMA20/50/100 exact documented seed/recursion
- normalized EMA20/50 slopes
- normalized close distances

## Momentum
- Wilder RSI14 exact documented seed/smoothing
- edge cases 0/50/100 correct

## Volatility
- TR exact
- Wilder ATR14 exact
- ATR pct
- Bollinger 20/2 using population std
- BB position/width edge cases
- rolling 20-return population volatility

## Trend strength
- +DM/-DM exact
- +DI/-DI exact
- DX exact
- ADX14 exact seed at index 26 and Wilder smoothing

## Structure
- prior 20 candles only
- current candle excluded
- breakout/breakdown causal

## Volume
- volume_change_1
- zscore against 20 prior candles excluding current
- zero denominator/std handled without inf

## Returns
- 1/3/12 returns
- timeframe-specific 24h return

## Warm-up/readiness
- one FeatureRow per Candle
- unavailable = None
- strict `is_ready`
- alignment preserved

## No lookahead
- prefix-invariance tests pass
- no future pivots/windows
- no future normalization

## Tests
- deterministic unit/reference tests
- integration test from Binance-shape rows through features
- ruff passes
- pytest passes
- CI passes

---

# 40. Validation before commit

Run at minimum in `services/engine`:

```bash
./.venv/bin/ruff check .
./.venv/bin/pytest -q
```

Also verify:

```bash
./.venv/bin/python -c "from app.features.engine import calculate_features"
```

or the equivalent actual public feature API.

If you use a different feature entry point, verify that import.

Run a small deterministic local script that:
- creates enough valid closed candles
- calculates features
- prints only a compact summary:
  - number of candles
  - number of feature rows
  - first ready index
  - last row key feature values

Do not print huge datasets.

Repository checks:
- inspect git diff
- no secrets
- no generated artifacts
- no `.env`
- no Phase 4+ code
- docs consistent
- web unchanged unless justified

---

# 41. Independent numerical self-review before commit

Before committing, perform a focused self-review specifically for:

- EMA seed convention
- RSI Wilder seed
- ATR Wilder seed
- ADX seed/index alignment
- BB `ddof=0`
- current-vs-prior window inclusion
- volume z-score excluding current
- structure excluding current
- 24h bar mapping
- no lookahead/prefix invariance
- finite output handling

Do not merely say "tests pass."

If any formula is ambiguous, reconcile it against this Phase 3 contract before
committing.

---

# 42. Commit and push

After all acceptance criteria pass:

1. inspect `git status`
2. inspect `git diff`
3. ensure no secrets
4. ensure only Phase 3-related changes
5. commit

Preferred commit message:

```text
feat: implement VSignal phase 3 feature engine
```

Push to:

```text
origin/main
```

Do not amend/rewrite accepted Phase 1 or Phase 2 commits.

Do not force push.

After push:
- verify GitHub Actions
- report CI status
- keep Phase 4 locked

---

# 43. Required final report

Return exactly this structure:

# VSignal Phase 3 Report

## Status
PASS / FAIL / BLOCKED

## Implemented
Concise description.

## Files
Relevant new/modified files.

## Feature contract
Report:
- feature version
- numeric boundary
- EMA seed
- RSI seed/smoothing
- ATR seed/smoothing
- ADX first index + smoothing
- Bollinger std convention
- structure lookback/inclusion
- volume z-score baseline
- 24h timeframe mappings
- readiness rule

## Numerical validation
Describe independent/golden/hand-reference checks used.

## No-lookahead validation
Report prefix-invariance and structure-exclusion test results.

## Tests
Report:
- ruff
- pytest
- total test count
- Phase 3 test count if easy to determine
- integration test status

## Dependencies
List any new runtime/dev dependencies.
Expected if implementation follows the preferred design:
`None.`

## CI
GitHub Actions result after push.

## Git
- branch
- commit SHA
- commit message
- working tree

## GitHub
- repository URL
- push status

## Scope verification
Answer explicitly:

`Did you implement any Phase 4+ functionality?`

Expected:
`No.`

## Unresolved issues
Only real issues.

## Review handoff
End with:

`Phase 3 is ready for external numerical review. Phase 4 remains locked until review approval.`

---

# 44. Final instruction

Do not continue into Phase 4.

Do not add a BUY/SELL rule because the indicators now exist.

Phase 3 exists to produce **causal, reproducible numerical features**.
Signal interpretation belongs to Phase 4.
