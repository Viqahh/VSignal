# VSignal — Phase 4 Claude Code Prompt

Use **Ponytail FULL**.

You are implementing **Phase 4 — Rule-Based Signal Engine** for VSignal.

Repository:
`Viqahh/VSignal`

Expected starting point:
- branch: `main`
- Phase 1 accepted
- Phase 2 accepted
- Phase 3 accepted after numerical hardening
- latest accepted Phase 3 hardening commit:
  `3c961792c6bea3290cabcfcba3526049e4cd89fd`
- working tree must be clean before implementation

Phase 4 is the first phase that turns causal technical features into an explicit
directional trading decision:

```text
BUY
SELL
NO_TRADE
```

This is a **deterministic research baseline**, not the final predictive ML model.
Its purpose is to create an auditable benchmark that can later be backtested and
compared with Logistic Regression / XGBoost.

Phase 4 does **not** calculate Entry, Stop Loss, TP1/TP2/TP3, execution price,
risk/reward, backtest outcomes, ML probabilities, calibrated confidence, Gemini
explanations, or chart vision.

---

# 1. Mandatory reading order

Before modifying code, read completely:

1. `CLAUDE.md`
2. `CURRENT_PHASE.md`
3. `docs/RESEARCH_AND_SYSTEM_SPEC.md`
4. `docs/FEATURE_SPEC.md`
5. `docs/SIGNAL_SPEC.md`
6. `docs/ARCHITECTURE.md`
7. `docs/TESTING_STRATEGY.md`
8. `docs/DECISIONS.md`
9. `docs/ROADMAP.md`
10. `AGENTS.md`
11. current Phase 3 feature-engine implementation and tests

At minimum inspect:

- `services/engine/app/features/models.py`
- `services/engine/app/features/engine.py`
- `services/engine/app/features/errors.py`
- `services/engine/tests/features/`

Treat `docs/RESEARCH_AND_SYSTEM_SPEC.md` as the product source of truth.

This Phase 4 prompt freezes the exact `trend-baseline-v0.1` rule conventions
where the research document previously used phrases such as "configured
threshold" or "quality penalty".

If there is a genuine conflict with the master specification, stop and report
the conflict before implementation.

Before implementation, save this prompt in the repository as:

`prompts/PHASE_4_CLAUDE_PROMPT.md`

Also create:

`reviews/PHASE_4_REVIEW_CHECKLIST.md`

Do not create unnecessary new documentation if `docs/SIGNAL_SPEC.md` can carry
the canonical Phase 4 contract cleanly.

---

# 2. Phase transition

Phase 3 has now been externally numerically reviewed and accepted, including
hardening commit:

`3c961792`

Update repository status accurately:

- Phase 0 — DONE
- Phase 1 — DONE
- Phase 2 — DONE
- Phase 3 — DONE
- Phase 4 — ACTIVE during implementation
- Phase 5+ — LOCKED / FUTURE

At completion, only if all Phase 4 acceptance criteria pass:

- Phase 4 — REVIEW_PENDING
- Phase 5 — LOCKED

Do not activate or implement Phase 5 yourself.

---

# 3. Phase 4 scope

Implement **Phase 4 only**.

Required:

- deterministic rule-based signal evaluator
- versioned strategy configuration
- BUY / SELL / NO_TRADE
- raw directional score
- final technical score after the documented RSI-extreme quality penalty
- deterministic 0–100 `signal_strength`
- `confidence = None`
- structured contribution/audit trail
- structured NO_TRADE / quality reasons
- strict FeatureRow input validation
- deterministic tests
- no-lookahead integration tests
- documentation update
- CI coverage through normal pytest

Do NOT implement:

- Entry
- execution price
- Stop Loss
- TP1 / TP2 / TP3
- risk distance
- RR calculation
- spread/slippage calculations
- live quotes
- signal persistence
- database tables
- lifecycle events
- outcome tracking
- backtesting
- ML training
- Logistic Regression
- XGBoost
- calibration
- probability / win probability
- fake "AI confidence"
- Gemini API
- OpenAI API
- chart vision
- daily scanner
- UI
- signal publication
- exchange order execution
- notifications

No new public FastAPI endpoint is required in Phase 4.

The signal engine should be an internal Python API consumed by later phases.

---

# 4. Baseline identity

Implement exactly one strategy:

```text
strategy_version = "trend-baseline-v0.1"
```

Expected feature version:

```text
feature_version = "features-v0.1"
```

The baseline is **trend-following**.

Changing any score rule, threshold, penalty, or interpretation must require a
future `strategy_version` bump.

Do not make these rules silently configurable through environment variables.

For reproducibility, keep the research defaults as code-level immutable
configuration.

A small frozen dataclass/Pydantic model is acceptable.

Do not build a strategy registry or plugin framework.

---

# 5. Frozen research defaults for `trend-baseline-v0.1`

Use these exact defaults.

```text
BUY_SCORE_THRESHOLD = +4
SELL_SCORE_THRESHOLD = -4

EMA_SLOPE_NOISE_THRESHOLD = 0.0001
ADX_TREND_THRESHOLD = 20.0
VOLUME_Z_CONFIRM_THRESHOLD = 1.0

RSI_BULL_MIN = 55.0
RSI_BULL_MAX = 70.0

RSI_BEAR_MIN = 30.0
RSI_BEAR_MAX = 45.0

RSI_LONG_EXTREME = 75.0
RSI_SHORT_EXTREME = 25.0

RSI_EXTREME_PENALTY = 1

MAX_ABS_DIRECTIONAL_SCORE = 8
```

Interpretation:

- slope threshold `0.0001` means 0.01% normalized EMA change per candle
- ADX `20.0` is the research trend-strength threshold
- volume z-score confirmation must be **strictly greater than `1.0`**
- these are initial benchmark parameters, not claims of optimality

Document that these values must later be evaluated out-of-sample.

Do not tune them using future Phase 7 backtest results during this phase.

---

# 6. Canonical signal decision model

Create one frozen/immutable signal decision model.

A recommended contract:

```text
strategy_version
feature_version

symbol
timeframe
analysis_open_time

direction

raw_score
technical_score
signal_strength
confidence

contributions
quality_reasons
```

Where:

```text
direction ∈ BUY | SELL | NO_TRADE
```

For a fully evaluated ready row:

```text
raw_score: int
technical_score: int
signal_strength: int  # 0..100
confidence: None
```

For a non-ready FeatureRow:

```text
direction = NO_TRADE
raw_score = None
technical_score = None
signal_strength = None
confidence = None
```

This avoids pretending a score was calculated when required indicators were not
ready.

Do not include:

```text
entry
stop
tp1
tp2
tp3
risk_reward
```

in the Phase 4 signal model.

Those belong to Phase 5.

---

# 7. Structured audit trail

Every applied scoring rule must be auditable.

Create a compact contribution model such as:

```text
rule_id
score
```

Optional small metadata/detail fields are acceptable if they materially improve
auditability, but avoid free-form prose bloat.

Stable rule IDs should be English machine-readable identifiers.

Use the following recommended IDs exactly unless there is a strong documented
reason not to:

```text
TREND_FULL_BULL
TREND_FULL_BEAR

TREND_EMA20_ABOVE_EMA50
TREND_EMA20_BELOW_EMA50
PRICE_ABOVE_EMA100
PRICE_BELOW_EMA100

EMA_SLOPE_BULL
EMA_SLOPE_BEAR

RSI_BULL_ZONE
RSI_BEAR_ZONE

ADX_BULL_CONFIRM
ADX_BEAR_CONFIRM

BREAKOUT_HIGH20
BREAKDOWN_LOW20

VOLUME_BREAKOUT_CONFIRM
VOLUME_BREAKDOWN_CONFIRM

RSI_LONG_EXTREME_PENALTY
RSI_SHORT_EXTREME_PENALTY
```

Only append a contribution when that rule actually fires.

The sum of all non-penalty directional contributions must equal `raw_score`.

The final `technical_score` includes the applicable RSI-extreme penalty.

The contribution list must make that reconciliation obvious and testable.

Do not ask an LLM to generate reasons.

---

# 8. Trend structure score

Use Phase 3 fields:

```text
ema20
ema50
ema100
close_vs_ema100
```

## Full bullish stack

If:

```text
ema20 > ema50 > ema100
```

apply exactly:

```text
TREND_FULL_BULL = +3
```

Do **not** additionally add the partial trend rules in this case.

## Full bearish stack

If:

```text
ema20 < ema50 < ema100
```

apply exactly:

```text
TREND_FULL_BEAR = -3
```

Do **not** additionally add the partial trend rules in this case.

## If neither full stack is present

Evaluate the partial trend rules independently.

If:

```text
ema20 > ema50
```

apply:

```text
TREND_EMA20_ABOVE_EMA50 = +1
```

If:

```text
ema20 < ema50
```

apply:

```text
TREND_EMA20_BELOW_EMA50 = -1
```

If equal:

```text
0
```

Use:

```text
close_vs_ema100 > 0
```

as the canonical equivalent of:

```text
close > EMA100
```

Then:

```text
PRICE_ABOVE_EMA100 = +1
```

If:

```text
close_vs_ema100 < 0
```

apply:

```text
PRICE_BELOW_EMA100 = -1
```

If exactly zero:

```text
0
```

The partial trend structure therefore contributes at most `+2` or `-2`.

---

# 9. EMA direction

Some later rules need a simple EMA direction.

Define:

```text
ema20 > ema50 -> BULLISH
ema20 < ema50 -> BEARISH
ema20 == ema50 -> NEUTRAL
```

Do not infer EMA direction from future slope or from BUY/SELL output.

This is used only for ADX confirmation.

---

# 10. EMA slope score

Use Phase 3:

```text
ema20_slope
ema50_slope
```

The threshold is:

```text
0.0001
```

Bullish slope confirmation requires **both**:

```text
ema20_slope > +0.0001
ema50_slope > +0.0001
```

Then:

```text
EMA_SLOPE_BULL = +1
```

Bearish slope confirmation requires **both**:

```text
ema20_slope < -0.0001
ema50_slope < -0.0001
```

Then:

```text
EMA_SLOPE_BEAR = -1
```

At exact threshold:

```text
0
```

Mixed slopes:

```text
0
```

Do not use `>=` / `<=` for the slope noise threshold.

The research spec says "beyond" the threshold.

---

# 11. RSI directional score

Use Phase 3:

```text
rsi14
```

Bull zone is inclusive:

```text
55.0 <= RSI <= 70.0
```

Then:

```text
RSI_BULL_ZONE = +1
```

Bear zone is inclusive:

```text
30.0 <= RSI <= 45.0
```

Then:

```text
RSI_BEAR_ZONE = -1
```

Otherwise:

```text
0
```

Do not interpret:

```text
RSI > 75
```

as a SELL rule.

Do not interpret:

```text
RSI < 25
```

as a BUY rule.

Extreme RSI is handled only as the candidate-direction quality penalty defined
later.

---

# 12. ADX confirmation score

Use:

```text
adx14
ema20
ema50
```

Threshold:

```text
ADX >= 20.0
```

If ADX meets the threshold and EMA direction is BULLISH:

```text
ADX_BULL_CONFIRM = +1
```

If ADX meets the threshold and EMA direction is BEARISH:

```text
ADX_BEAR_CONFIRM = -1
```

If EMA direction is neutral:

```text
0
```

If ADX is below threshold:

```text
0
```

At exactly:

```text
ADX == 20.0
```

the rule is active.

---

# 13. Breakout / breakdown score

Use Phase 3 booleans:

```text
breakout_high20
breakdown_low20
```

These are already causal and current-candle-safe.

If:

```text
breakout_high20 == True
```

apply:

```text
BREAKOUT_HIGH20 = +1
```

If:

```text
breakdown_low20 == True
```

apply:

```text
BREAKDOWN_LOW20 = -1
```

A valid `features-v0.1` row should not contain both simultaneously.

If both are somehow `True`, treat the input as corrupted and raise a typed
`SignalInputError`.

Do not "cancel them out" silently.

---

# 14. Volume confirmation score

Use:

```text
volume_zscore20
breakout_high20
breakdown_low20
```

Threshold is strict:

```text
volume_zscore20 > 1.0
```

If bullish breakout and threshold exceeded:

```text
VOLUME_BREAKOUT_CONFIRM = +1
```

If bearish breakdown and threshold exceeded:

```text
VOLUME_BREAKDOWN_CONFIRM = -1
```

At exactly:

```text
volume_zscore20 == 1.0
```

do not award a point.

High volume without breakout/breakdown:

```text
0
```

Breakout/breakdown without sufficient z-score:

```text
0
```

---

# 15. Raw directional score

`raw_score` is the sum of these directional components only:

```text
trend structure
EMA slope
RSI directional zone
ADX confirmation
breakout / breakdown
volume confirmation
```

With the full trend-stack convention above, the theoretical range is:

```text
-8 <= raw_score <= +8
```

Assert or validate this invariant.

If code produces a raw score outside that range, raise a typed internal signal
calculation error rather than silently clamping.

Do not normalize raw score before the candidate rule.

---

# 16. RSI extreme quality penalty

The research specification says extreme RSI should penalize same-direction entry
quality, but must **not** automatically imply reversal.

Freeze the Phase 4 convention as follows.

Start with:

```text
technical_score = raw_score
```

## Long-side penalty

If:

```text
raw_score > 0
and
rsi14 > 75.0
```

apply:

```text
RSI_LONG_EXTREME_PENALTY = -1
technical_score = raw_score - 1
```

## Short-side penalty

If:

```text
raw_score < 0
and
rsi14 < 25.0
```

apply:

```text
RSI_SHORT_EXTREME_PENALTY = +1
technical_score = raw_score + 1
```

This always moves the score **toward zero**.

At exactly RSI 75 or RSI 25:

```text
no extreme penalty
```

because the research text uses `>` and `<`.

If raw score is zero:

```text
no penalty
```

Important:

The penalty can cause a threshold candidate to become NO_TRADE.

Example:

```text
raw_score = +4
RSI = 80
technical_score = +3
direction = NO_TRADE
```

But it never creates the opposite direction.

Example:

```text
raw_score = +1
RSI = 90
technical_score = 0
```

not SELL.

---

# 17. Decision rule

Apply BUY/SELL thresholds to **technical_score after the RSI penalty**.

```text
technical_score >= +4 -> BUY
technical_score <= -4 -> SELL
otherwise             -> NO_TRADE
```

Thresholds are inclusive.

Never force BUY/SELL.

NO_TRADE is expected and should be common.

---

# 18. Signal strength

Phase 4 may expose deterministic:

```text
signal_strength
```

but must **not** call it confidence.

For a ready/evaluated row:

```text
signal_strength =
    floor(abs(technical_score) * 100 / 8)
```

Where maximum absolute directional score is 8.

Expected mapping:

```text
score 0 -> 0
score 1 -> 12
score 2 -> 25
score 3 -> 37
score 4 -> 50
score 5 -> 62
score 6 -> 75
score 7 -> 87
score 8 -> 100
```

Use integer arithmetic where practical.

Do not inflate BUY/SELL candidates to an arbitrary minimum strength.

Do not treat signal strength as historical win probability.

For a non-ready row that was not evaluated:

```text
signal_strength = None
```

---

# 19. Confidence policy

Phase 4 has no calibrated ML probability.

Therefore:

```text
confidence = None
```

always.

Do not populate:

```text
60%
70%
85%
```

or any other percentage as "confidence".

Do not derive confidence from:
- signal strength
- score
- Gemini
- LLM text
- RSI
- ADX

Actual calibrated confidence belongs to Phase 13 after out-of-sample probability
calibration.

---

# 20. Feature readiness quality rule

Phase 3 produces one aligned `FeatureRow` per Candle.

If:

```text
row.is_ready == False
```

return a deterministic:

```text
direction = NO_TRADE
```

with:

```text
raw_score = None
technical_score = None
signal_strength = None
confidence = None
```

and a stable quality reason:

```text
FEATURES_NOT_READY
```

Do not try to score partial warm-up features.

This satisfies the master rule that insufficient indicator warm-up becomes
NO_TRADE.

---

# 21. Phase 4 quality reasons

Use a small structured machine-readable quality-reason model/list.

At minimum support:

```text
FEATURES_NOT_READY
SCORE_BELOW_BUY_SELL_THRESHOLD
```

The second reason represents a ready row whose final technical score is between
-4 and +4.

If the RSI penalty itself causes a candidate to fall below threshold, include:

```text
RSI_EXTREME_REDUCED_CANDIDATE
```

in addition to the score-below-threshold reason.

Do not create dozens of speculative reason codes.

Phase 5 will add risk-related NO_TRADE reasons.

Do not falsely implement Phase 5 reasons such as:

```text
ATR_TOO_SMALL
STOP_TOO_WIDE
RR_INVALID
EXECUTION_DEVIATION
```

yet.

---

# 22. Input contract

Provide one direct internal entry point such as:

```python
evaluate_signal(row: FeatureRow) -> SignalDecision
```

or an equivalently simple class API.

For non-empty evaluation, require:

```text
feature_version == "features-v0.1"
```

If another version is supplied:

```text
raise SignalInputError
```

Do not silently evaluate an unknown feature contract.

Require canonical:

```text
symbol:
BTCUSDT
ETHUSDT
BNBUSDT
SOLUSDT

timeframe:
M15
H1
H4
```

Use/reuse Phase 2 validation semantics and require canonical exact values.

If a ready row contains any required signal numeric field that is:
- None
- NaN
- Infinity
- -Infinity

raise:

```text
SignalInputError
```

Do not silently turn a corrupted ready row into NO_TRADE.

If `is_ready == False`, warm-up `None` values are expected and should produce
the explicit non-ready NO_TRADE result, not an error.

---

# 23. Numeric fields required for scoring

For a ready row, Phase 4 directly relies on:

```text
ema20
ema50
ema100
ema20_slope
ema50_slope
close_vs_ema100
rsi14
adx14
volume_zscore20
breakout_high20
breakdown_low20
```

Validate the numeric fields as finite before scoring.

Other Phase 3 fields may remain available for audit/future strategy versions but
must not accidentally affect `trend-baseline-v0.1`.

No hidden use of:
- Bollinger
- ATR
- returns
- structure distance
- DI

in Phase 4 scoring unless this prompt explicitly defines it.

ATR will matter in Phase 5 risk.

---

# 24. Error model

Use a small Phase 4 error hierarchy.

For example:

```text
SignalError
SignalInputError
SignalCalculationError
```

Use `SignalInputError` for:
- unsupported feature version
- non-canonical symbol/timeframe
- corrupted ready FeatureRow
- both breakout and breakdown true
- non-finite numeric scoring input

Use `SignalCalculationError` for internal impossible invariants such as:
- score outside -8..+8
- contribution reconciliation failure

Do not reuse market-data transport errors for signal logic.

No stack-trace exposure issue exists yet because Phase 4 adds no public HTTP
endpoint.

---

# 25. Contribution reconciliation

Tests and implementation must make score reconciliation exact.

For ready rows:

```text
raw_score
==
sum(scores of all directional contributions before RSI extreme penalty)
```

Then:

```text
technical_score
==
sum(scores of all contributions including an applicable RSI extreme penalty)
```

No contribution may be duplicated.

No contribution may be emitted with score zero.

A full bullish/bearish EMA stack must not also emit its partial trend rules.

Contribution ordering should be deterministic.

Recommended order:

```text
trend structure
EMA slope
RSI directional
ADX
breakout/breakdown
volume confirmation
RSI extreme penalty
```

This improves snapshot/audit consistency.

---

# 26. Determinism

For identical `FeatureRow` input and strategy version:

```text
evaluate_signal(row)
```

must return an identical result every time.

No:
- current wall clock
- random values
- network call
- database call
- LLM call

may influence Phase 4.

The signal decision is tied to:

```text
row.open_time
```

through:

```text
analysis_open_time
```

Do not add a generated-at timestamp inside the pure evaluator if doing so would
break deterministic equality.

A later orchestration/persistence layer may record runtime timestamps separately.

---

# 27. No-lookahead

Phase 4 must not fetch or inspect future candles.

It receives a single already-calculated `FeatureRow`.

Add an integration causality test:

1. create causal Candle history long enough to be ready
2. calculate Phase 3 features on prefix N
3. evaluate the last ready row in prefix N
4. append K future candles
5. recalculate features on N+K
6. evaluate the same historical row N-1
7. assert the Phase 4 decision objects are identical

This proves Phase 3 + Phase 4 combined prefix invariance.

No future signal confirmation is allowed.

---

# 28. Strategy examples

Create direct unit cases where fields are intentionally controlled.

Do not rely only on one synthetic market series.

At minimum build ready FeatureRow fixtures/factory helpers that let tests specify
the relevant fields.

## Strong bullish example

Construct fields causing:

```text
TREND_FULL_BULL +3
EMA_SLOPE_BULL +1
RSI_BULL_ZONE +1
ADX_BULL_CONFIRM +1
BREAKOUT_HIGH20 +1
VOLUME_BREAKOUT_CONFIRM +1
```

Expected:

```text
raw_score = +8
technical_score = +8
direction = BUY
signal_strength = 100
confidence = None
```

## Strong bearish example

Symmetric expected:

```text
raw_score = -8
technical_score = -8
direction = SELL
signal_strength = 100
confidence = None
```

## Neutral example

Construct:

```text
technical_score between -3 and +3
```

Expected:

```text
NO_TRADE
```

---

# 29. Required tests — version and input boundary

Test:

- accepted `features-v0.1`
- unsupported feature version rejected
- canonical supported symbol/timeframe accepted
- lowercase symbol rejected
- lowercase timeframe rejected
- unsupported symbol rejected
- unsupported timeframe rejected
- ready row with NaN scoring field rejected
- ready row with +Inf scoring field rejected
- ready row with -Inf scoring field rejected
- ready row with required field None rejected
- both breakout and breakdown true rejected

All as typed Phase 4 errors.

---

# 30. Required tests — trend structure

Test:

- full bullish stack = +3 only
- full bearish stack = -3 only
- full stack does not double-count partial rules
- partial ema20 > ema50 = +1
- partial ema20 < ema50 = -1
- price above EMA100 via positive `close_vs_ema100` = +1
- price below EMA100 via negative `close_vs_ema100` = -1
- equality gives zero
- mixed partial signals can offset

---

# 31. Required tests — slope

Test exact boundary behavior:

```text
both slopes > +0.0001 -> +1
both slopes < -0.0001 -> -1
exactly +0.0001 -> 0
exactly -0.0001 -> 0
one above and one below -> 0
one above and one inside noise -> 0
```

---

# 32. Required tests — RSI

Test directional zones:

```text
55 -> +1
70 -> +1
between -> +1

30 -> -1
45 -> -1
between -> -1

54.999... -> 0
70.000...+ -> 0
29.999... -> no directional score
45.000...+ -> 0
```

Test extreme penalty:

- positive raw score + RSI >75 -> minus 1 toward zero
- negative raw score + RSI <25 -> plus 1 toward zero
- RSI exactly 75 -> no penalty
- RSI exactly 25 -> no penalty
- raw score zero -> no penalty
- penalty never flips direction past zero

---

# 33. Required tests — ADX

Test:

- bullish EMA direction + ADX 20.0 -> +1
- bearish EMA direction + ADX 20.0 -> -1
- ADX just below 20 -> 0
- neutral EMA direction + high ADX -> 0
- ADX high does not itself decide direction

---

# 34. Required tests — breakout and volume

Test:

- breakout -> +1
- breakdown -> -1
- neither -> 0
- both true -> SignalInputError

Volume:

- breakout + z >1.0 -> additional +1
- breakdown + z >1.0 -> additional -1
- z exactly 1.0 -> no volume point
- z high with no breakout -> 0
- breakout with low z -> breakout point only
- breakdown with low z -> breakdown point only

---

# 35. Required tests — score thresholds

Directly cover final technical scores:

```text
+3 -> NO_TRADE
+4 -> BUY
+5 -> BUY

-3 -> NO_TRADE
-4 -> SELL
-5 -> SELL
```

Also cover:

```text
raw +4, RSI >75 -> technical +3 -> NO_TRADE
raw -4, RSI <25 -> technical -3 -> NO_TRADE
```

Thresholds must be applied **after** quality penalty.

---

# 36. Required tests — signal strength

Test exact mapping:

```text
0 -> 0
1 -> 12
2 -> 25
3 -> 37
4 -> 50
5 -> 62
6 -> 75
7 -> 87
8 -> 100
```

and symmetric negatives.

Test:

```text
confidence is None
```

for BUY, SELL, and evaluated NO_TRADE.

Test non-ready result:

```text
signal_strength is None
confidence is None
```

---

# 37. Required tests — contribution auditability

Test:

- raw contribution sum equals raw_score
- full trend stack not double-counted
- penalty contribution appears only when applied
- sum including penalty equals technical_score
- deterministic contribution order
- contribution rule IDs stable
- no zero-score contributions

Use direct expected lists in at least some tests, not only set comparisons.

---

# 38. Required tests — NO_TRADE

Test two distinct NO_TRADE classes.

## Features not ready

Expected:

```text
direction = NO_TRADE
raw_score = None
technical_score = None
signal_strength = None
quality_reasons contains FEATURES_NOT_READY
```

## Ready but weak score

Expected:

```text
direction = NO_TRADE
raw_score is int
technical_score is int
signal_strength is int
quality_reasons contains SCORE_BELOW_BUY_SELL_THRESHOLD
```

If RSI extreme reduces a candidate under threshold:

```text
quality_reasons also contains RSI_EXTREME_REDUCED_CANDIDATE
```

---

# 39. Required tests — symmetry

Where rule semantics are naturally symmetric, create paired tests.

Examples:

```text
full bull +3 <-> full bear -3
bull slope +1 <-> bear slope -1
bull RSI +1 <-> bear RSI -1
bull ADX +1 <-> bear ADX -1
breakout +1 <-> breakdown -1
volume confirm +1 <-> -1
BUY threshold +4 <-> SELL threshold -4
```

This is valuable for detecting accidental long-side bias in implementation.

Do not force false symmetry where definitions are deliberately asymmetric.

---

# 40. Required integration test

Create at least one deterministic end-to-end engine test:

```text
Binance-shape kline rows
    ->
Phase 2 MarketDataService / parsing
    ->
closed Candle sequence
    ->
Phase 3 calculate_features
    ->
latest ready FeatureRow
    ->
Phase 4 evaluate_signal
```

Verify:

- no network
- aligned symbol/timeframe/open_time
- strategy version
- feature version
- valid direction enum
- technical score invariant
- signal strength range
- confidence None

The test does not need to guarantee BUY/SELL if the synthetic market series
naturally produces NO_TRADE, as long as the result is deterministic and valid.

Use separate controlled-unit fixtures to prove exact BUY/SELL scoring.

---

# 41. Combined no-lookahead integration

Mandatory:

```text
Candles prefix N
-> features
-> signal at N-1

Candles prefix N+K
-> features
-> signal again at historical row N-1
```

The two `SignalDecision` objects must be identical.

Use N sufficiently large that the target row is ready.

This test must remain independent of wall-clock time.

---

# 42. Model validation

Prefer literal direction typing or a small enum:

```text
BUY
SELL
NO_TRADE
```

Prevent arbitrary strings.

`signal_strength` when present must be:

```text
0 <= signal_strength <= 100
```

`confidence` must be typed so Phase 4 cannot accidentally populate a float.

A field such as:

```python
confidence: None = None
```

is acceptable and intentionally strict.

The decision model should be frozen/immutable.

---

# 43. Strategy configuration validation

If implementing a frozen `StrategyConfig`, validate invariants such as:

```text
sell_threshold < 0 < buy_threshold
buy_threshold <= MAX_ABS_DIRECTIONAL_SCORE
abs(sell_threshold) <= MAX_ABS_DIRECTIONAL_SCORE
EMA slope threshold >= 0
ADX threshold >= 0
volume z threshold >= 0
RSI short extreme < RSI bear zone
RSI bear zone < RSI bull zone
RSI bull zone < RSI long extreme
```

Do not build user-configurable strategies in Phase 4.

Tests may instantiate an internal config only if needed for isolated boundary
testing, but production should use the frozen v0.1 config.

---

# 44. Suggested package layout

Keep it lean.

A good layout is:

```text
services/engine/app/signals/
├── __init__.py
├── errors.py
├── models.py
├── strategy.py
└── engine.py
```

If fewer files are cleaner, use fewer.

Do not create:
- signal repository
- persistence service
- strategy registry
- plugin loader
- rule DSL
- generic expression engine
- event bus
- policy engine framework

Plain Python rules are preferred.

---

# 45. Public API policy

Do not create a public FastAPI signal endpoint in Phase 4 unless an existing
repository requirement clearly demands it.

The expected Phase 4 interface is an internal Python API:

```python
evaluate_signal(feature_row)
```

Later phases can orchestrate:
- live market data
- features
- signal
- risk
- persistence
- UI response

Keeping Phase 4 pure makes backtesting and ML comparison safer.

---

# 46. Documentation

Update `docs/SIGNAL_SPEC.md` from "not implemented yet" to an accurate Phase 4
state.

Clearly distinguish:

```text
IMPLEMENTED NOW:
- deterministic directional score
- BUY/SELL/NO_TRADE
- signal strength
- audit contributions
```

from:

```text
PHASE 5:
- Entry
- SL
- TP1/2/3
- RR
- execution/risk filters
```

and:

```text
PHASE 13:
- calibrated confidence
```

Document:
- strategy version
- exact defaults
- score rules
- penalty convention
- signal-strength formula
- NO_TRADE semantics
- confidence None
- audit trail

Also review/update:

- `CURRENT_PHASE.md`
- `README.md`
- `docs/ROADMAP.md`
- `docs/ARCHITECTURE.md`
- `docs/TESTING_STRATEGY.md`
- `docs/DECISIONS.md`

Only add real Phase 4 decisions.

Do not modify Gemini-first decisions.

Do not create `MODEL_CARD.md`.

---

# 47. Dependency policy

Expected:

```text
No new runtime dependency.
No new dev dependency.
```

Use:
- Python standard library
- existing Pydantic if useful
- existing Phase 3 models

Do not add:
- numpy
- pandas
- TA libraries
- ML libraries
- rule-engine libraries

for Phase 4.

---

# 48. CI

Existing engine CI runs:

```text
ruff check .
pytest -q
```

All Phase 4 tests must be ordinary deterministic pytest tests.

CI must:
- make no network requests
- require no API keys
- require no Gemini
- require no database

Web CI should remain unchanged because Phase 4 does not touch UI.

---

# 49. Acceptance criteria

Phase 4 is complete only when all apply.

## Status
- Phase 3 marked DONE
- Phase 4 REVIEW_PENDING at completion
- Phase 5 remains LOCKED

## Strategy
- only `trend-baseline-v0.1`
- exact defaults documented
- exact scoring rules implemented
- exact threshold boundaries implemented

## Input
- only `features-v0.1`
- canonical symbol/timeframe
- non-ready -> explicit NO_TRADE
- corrupted ready input -> typed error

## Score
- raw score directional rules only
- range -8..+8
- no full-stack double counting
- exact contribution reconciliation

## Penalty
- RSI >75 penalizes positive score by 1
- RSI <25 penalizes negative score by 1
- penalty only toward zero
- threshold applied after penalty

## Direction
- >= +4 BUY
- <= -4 SELL
- otherwise NO_TRADE

## Strength/confidence
- signal strength deterministic 0..100
- exact floor mapping based on /8
- confidence always None

## Auditability
- stable rule IDs
- deterministic contribution order
- quality reasons machine-readable
- no LLM reasoning involved

## Causality
- no network/future candle input
- combined Phase 3+4 prefix invariance passes

## Tests
- unit boundary tests
- threshold tests
- symmetry tests
- contribution tests
- end-to-end Phase2->Phase3->Phase4 integration
- ruff passes
- pytest passes
- GitHub CI passes

## Scope
- no Entry/SL/TP
- no risk engine
- no persistence
- no backtesting
- no ML
- no Gemini
- no Phase 5+ functionality

---

# 50. Local validation before commit

Run in `services/engine`:

```bash
./.venv/bin/ruff check .
./.venv/bin/pytest -q
```

Verify import:

```bash
./.venv/bin/python -c "from app.signals.engine import evaluate_signal"
```

or the equivalent actual public signal entry point.

Run one compact deterministic smoke script with controlled ready FeatureRows that
prints only:

```text
strong bull -> direction / raw / technical / strength
strong bear -> direction / raw / technical / strength
weak/neutral -> direction / raw / technical / strength
```

Expected conceptually:

```text
BUY / +8 / +8 / 100
SELL / -8 / -8 / 100
NO_TRADE / ... / ... / ...
```

Do not print giant fixtures.

---

# 51. Focused self-review before commit

Before committing, manually inspect:

- full trend stack not double-counted
- slope strict boundary
- RSI zone inclusive boundaries
- RSI extreme strict >75 / <25
- ADX inclusive >=20
- volume strict >1
- thresholds after penalty
- raw score vs technical score reconciliation
- strength floor mapping
- confidence None
- non-ready behavior
- contribution order
- no future data
- no Phase 5 fields

Do not merely report that tests passed.

---

# 52. Commit and push

After all acceptance criteria pass:

1. inspect `git status`
2. inspect `git diff`
3. ensure no secrets
4. ensure only Phase 4-related changes
5. commit

Preferred message:

```text
feat: implement VSignal phase 4 signal engine
```

Push to:

```text
origin/main
```

Do not amend accepted earlier commits.

Do not force push.

After push:
- verify GitHub Actions
- report exact CI result
- keep Phase 5 locked

---

# 53. Required final report

Return exactly this structure:

# VSignal Phase 4 Report

## Status
PASS / FAIL / BLOCKED

## Implemented
Concise description.

## Files
Relevant new/modified files.

## Strategy contract
Report:
- strategy version
- expected feature version
- thresholds
- slope threshold
- ADX threshold
- volume z threshold
- RSI zones
- RSI extreme penalty
- score range
- decision thresholds
- signal strength formula
- confidence policy

## Scoring examples
Report actual controlled test/smoke outputs for:
- strongest BUY
- strongest SELL
- one NO_TRADE
- one RSI-penalty threshold suppression

## Auditability
Report:
- contribution model
- contribution reconciliation
- quality reasons
- deterministic ordering

## No-lookahead validation
Report combined Phase 3 + Phase 4 prefix-invariance test result.

## Tests
Report:
- ruff
- pytest
- total test count
- Phase 4 test count
- Phase2->3->4 integration status

## Dependencies
Expected:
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

`Did you implement any Phase 5+ functionality?`

Expected:
`No.`

## Unresolved issues
Only real issues.

## Review handoff

End with:

`Phase 4 is ready for external signal-logic review. Phase 5 remains locked until review approval.`

---

# 54. Final instruction

Do not continue into Phase 5.

Phase 4 is the **deterministic benchmark signal engine**.

It is intentionally not yet the final AI/ML prediction layer.

The job of this phase is to make BUY/SELL/NO_TRADE:
- reproducible,
- auditable,
- causal,
- testable,
- versioned.

Risk levels belong to Phase 5.
Backtest measurement belongs to Phase 7.
Predictive ML belongs to Phases 11–13.
