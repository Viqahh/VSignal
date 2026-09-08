# VSignal — Phase 5 Claude Code Prompt

Use **Ponytail FULL**.

You are implementing **Phase 5 — Deterministic Risk / Trade-Level Engine** for VSignal.

Repository:
`Viqahh/VSignal`

Expected starting point:
- branch: `main`
- Phases 0–4 accepted
- latest accepted Phase 4 hardening commit:
  `41817f3c4bf9fcef1df6d86b16d1fe0dfe3b491d`
- working tree must be clean before implementation

Phase 5 takes an already-audited Phase 4 directional decision plus its aligned
Phase 3 features and analysis candle, then deterministically calculates the
trade plan:

```text
Entry
Stop Loss
R
TP1 = 2R
TP2 = 3R
TP3 = 4R
```

It can also reject an otherwise valid BUY/SELL candidate when the required stop
is too wide or ATR cannot form a meaningful risk distance.

This phase is still a **research/risk baseline**. It does not persist signals,
track outcomes, backtest, train ML, call Gemini, fetch an execution quote, or
place orders.

## 1. Mandatory reading order

Before modifying code, read:

1. `CLAUDE.md`
2. `CURRENT_PHASE.md`
3. `docs/RESEARCH_AND_SYSTEM_SPEC.md`
4. `docs/FEATURE_SPEC.md`
5. `docs/SIGNAL_SPEC.md`
6. `docs/BACKTEST_METHOD.md`
7. `docs/ARCHITECTURE.md`
8. `docs/TESTING_STRATEGY.md`
9. `docs/DECISIONS.md`
10. `docs/ROADMAP.md`
11. Phase 2 Candle model/validation
12. Phase 3 FeatureRow model/engine
13. Phase 4 SignalDecision model/engine/strategy

At minimum inspect:

- `services/engine/app/market_data/models.py`
- `services/engine/app/features/models.py`
- `services/engine/app/signals/models.py`
- `services/engine/app/signals/engine.py`
- `services/engine/app/signals/strategy.py`

Treat `docs/RESEARCH_AND_SYSTEM_SPEC.md` as the product source of truth.

Important: the master research specification contains the more precise Phase 5
structure-stop convention:

```text
BUY structure stop = recent swing low - 0.25 * ATR14
BUY minimum stop   = entry - 1.25 * ATR14
```

with symmetric SELL logic.

If `docs/SIGNAL_SPEC.md` currently summarizes this more loosely, Phase 5 must
update the documentation to the exact implemented convention.

Before implementation, save this prompt as:

`prompts/PHASE_5_CLAUDE_PROMPT.md`

Also create:

`reviews/PHASE_5_REVIEW_CHECKLIST.md`

Create one canonical risk formula document:

`docs/RISK_SPEC.md`

Keep it technical and concise.

## 2. Phase transition

Phase 4 has been externally reviewed and accepted, including strategy-version
lock commit:

`41817f3`

Update status:

- Phase 0 — DONE
- Phase 1 — DONE
- Phase 2 — DONE
- Phase 3 — DONE
- Phase 4 — DONE
- Phase 5 — ACTIVE during implementation
- Phase 6+ — LOCKED / FUTURE

At completion, only if all Phase 5 acceptance criteria pass:

- Phase 5 — REVIEW_PENDING
- Phase 6 — LOCKED

Do not begin Phase 6.

## 3. Scope

Implement Phase 5 only.

Required:

- frozen `risk-v0.1`
- deterministic BUY/SELL risk calculation
- explicit analysis price vs executable entry price
- structure + ATR stop
- ATR minimum stop distance
- maximum stop-distance filter
- R
- TP1 / TP2 / TP3 at 2R / 3R / 4R
- BUY/SELL symmetry
- hard numerical invariants
- explicit NO_TRADE risk outcomes
- Decimal price/risk arithmetic
- metadata/version alignment validation
- deterministic audit fields/reasons
- tests
- documentation

Do NOT implement:

- fetching a live quote
- deriving next-candle execution from historical data
- slippage model
- spread model
- exchange fees
- position sizing
- leverage
- account balance risk %
- order placement
- broker/exchange execution
- signal persistence
- database tables
- lifecycle events
- outcome tracking
- backtesting
- ML
- calibration
- Gemini/OpenAI
- chart vision
- daily scanner
- frontend
- public Phase 5 HTTP endpoint

Phase 7 will own historical execution/cost assumptions.
A future live orchestration layer will own fresh executable-quote retrieval.

Phase 5 receives `entry_price` explicitly and must not invent where it came from.

## 4. Frozen risk identity

Implement exactly one risk formula version:

```text
risk_version = "risk-v0.1"
```

It is paired with the currently accepted:

```text
strategy_version = "trend-baseline-v0.1"
feature_version  = "features-v0.1"
```

The public production risk API must be locked to the frozen v0.1 risk config,
the same way Phase 4 locks `evaluate_signal(row)` to its strategy.

Changing any multiplier, target R multiple, or hard risk rule later requires a
new `risk_version`.

Do not expose runtime risk configuration through environment variables or the
public function.

## 5. Frozen `risk-v0.1` constants

Use exactly:

```text
STRUCTURE_BUFFER_ATR = 0.25
MIN_STOP_ATR         = 1.25
MAX_STOP_ATR         = 3.0

TP1_R = 2
TP2_R = 3
TP3_R = 4
```

These are research defaults, not claims of optimality.

The maximum stop rule is:

```text
required_risk_distance > 3.0 * ATR14 -> NO_TRADE
```

Exactly `3.0 * ATR14` is allowed.

No parameter tuning in Phase 5.

## 6. Public API

Use a simple pure internal API such as:

```python
evaluate_risk(
    signal: SignalDecision,
    features: FeatureRow,
    analysis_candle: Candle,
    entry_price: Decimal,
) -> RiskDecision
```

The exact function name may be `build_trade_plan` if clearer, but choose one
public entry point and document it.

The public API must **not** accept a `RiskConfig`.

It must always use the frozen `risk-v0.1` internally.

No network.
No database.
No current wall clock.
No random values.

Identical inputs must produce an identical result.

## 7. Why Phase 5 receives both an analysis candle and entry price

These are deliberately separate concepts.

`analysis_candle.close` is:

```text
analysis_price
```

It is the authoritative price of the closed candle from which the feature/signal
decision was produced.

`entry_price` is the executable/reference entry supplied by the caller.

Later:

- Phase 7 backtest will supply a next executable historical price plus costs.
- live orchestration will supply a fresh provider quote after signal generation.

Phase 5 must not fetch or infer either future source.

Store both values in the RiskDecision for auditability.

## 8. Input metadata alignment

Validate strict alignment between:

```text
SignalDecision
FeatureRow
analysis Candle
```

They must agree on:

```text
symbol
timeframe
analysis_open_time / open_time
feature_version
```

Required:

```text
signal.strategy_version == "trend-baseline-v0.1"
signal.feature_version  == "features-v0.1"
features.feature_version == "features-v0.1"
signal.analysis_open_time == features.open_time
signal.analysis_open_time == analysis_candle.open_time
signal.symbol == features.symbol == analysis_candle.symbol
signal.timeframe == features.timeframe == analysis_candle.timeframe
analysis_candle.is_closed == True
```

Canonical symbols/timeframes remain exactly the MVP allowlist.

Any mismatch is a typed `RiskInputError`.

Do not silently reconcile mismatched objects.

## 9. Numeric boundary and precision

Phase 2 prices are authoritative `Decimal`.

Phase 3 risk features such as:

```text
atr14
structure_low20
structure_high20
```

are finite floats.

For Phase 5:

1. Keep `analysis_price` and `entry_price` as `Decimal`.
2. Convert required finite FeatureRow floats with:

```python
Decimal(str(value))
```

not:

```python
Decimal(value)
```

3. Perform all stop/R/TP price arithmetic using `Decimal`.
4. Never use binary float for final trade-level arithmetic.
5. Never emit Decimal NaN/Infinity.
6. Do not arbitrarily round theoretical Phase 5 levels.

Do not hardcode Binance tick sizes in Phase 5.

Symbol/tick-size quantization belongs to an execution/provider-precision layer
when authoritative precision metadata is available. `docs/RISK_SPEC.md` must
state that Phase 5 produces exact theoretical Decimal levels and performs no
arbitrary display rounding.

## 10. Required Phase 3 fields

For BUY/SELL risk calculation Phase 5 needs:

```text
atr14
structure_low20
structure_high20
```

The aligned FeatureRow must be:

```text
is_ready == True
```

for a directional candidate.

Required fields used for the selected direction must be finite and non-None.

A corrupted ready FeatureRow is a `RiskInputError`.

## 11. Non-directional Phase 4 signals

If:

```text
signal.direction == NO_TRADE
```

Phase 5 must not calculate a stop or targets.

Return an explicit Phase 5 NO_TRADE result carrying:

```text
candidate_direction = NO_TRADE
direction = NO_TRADE
risk_version = risk-v0.1
analysis_price = analysis_candle.close
entry = None
stop = None
targets = empty / None
risk_distance = None
```

and risk reason:

```text
SIGNAL_NOT_DIRECTIONAL
```

Do not treat a normal upstream NO_TRADE as an exception.

Preserve the Phase 4 decision separately; do not mutate it.

## 12. Entry price validation

For a directional BUY/SELL:

`entry_price` must be:

- a `Decimal`
- finite
- strictly greater than zero

Invalid executable/reference entry is `RiskInputError`.

Do not silently coerce float input to Decimal.

Require the caller to supply Decimal explicitly.

This prevents hidden float precision loss at the execution boundary.

## 13. ATR validation

For directional risk calculation:

```text
ATR14 must be finite
ATR14 must be > 0
```

If the FeatureRow is structurally valid and ready but:

```text
ATR14 <= 0
```

return:

```text
direction = NO_TRADE
risk_reason = ATR_TOO_SMALL
```

Do not fabricate an epsilon stop.

Do not throw an internal calculation exception for a valid flat-market ATR of
zero.

A non-finite/None ATR on a ready row is corrupted input and raises
`RiskInputError`.

## 14. BUY stop formula

For a BUY candidate:

```text
recent_swing_low = structure_low20
atr              = ATR14

structure_stop =
    recent_swing_low - 0.25 * atr

minimum_stop =
    entry - 1.25 * atr
```

Final stop is the farther/safer of those below entry:

```text
stop = min(structure_stop, minimum_stop)
```

Equivalent risk-distance expression:

```text
structure_risk_distance = entry - structure_stop
minimum_risk_distance   = 1.25 * atr

risk_distance =
    max(structure_risk_distance, minimum_risk_distance)

stop =
    entry - risk_distance
```

The implementation may use either mathematically equivalent formulation, but
tests must prove exact equivalence.

Do not use current/future candle lows.
`structure_low20` is already the causal Phase 3 prior-window structure feature.

## 15. SELL stop formula

For a SELL candidate:

```text
recent_swing_high = structure_high20
atr               = ATR14

structure_stop =
    recent_swing_high + 0.25 * atr

minimum_stop =
    entry + 1.25 * atr
```

Final stop is the farther/safer of those above entry:

```text
stop = max(structure_stop, minimum_stop)
```

Equivalent:

```text
structure_risk_distance = structure_stop - entry
minimum_risk_distance   = 1.25 * atr

risk_distance =
    max(structure_risk_distance, minimum_risk_distance)

stop =
    entry + risk_distance
```

BUY and SELL implementations should be visibly symmetric.

## 16. Maximum stop-distance filter

After computing required `risk_distance`:

```text
max_allowed_risk_distance = 3.0 * ATR14
```

If:

```text
risk_distance > max_allowed_risk_distance
```

the otherwise directional candidate becomes:

```text
direction = NO_TRADE
```

with reason:

```text
STOP_TOO_WIDE
```

Exactly:

```text
risk_distance == 3.0 * ATR14
```

is allowed.

For STOP_TOO_WIDE:

- preserve audit diagnostics such as ATR, structure reference,
  structure stop, required risk distance, and max allowed risk distance;
- do not emit actionable TP targets;
- do not pretend the rejected plan is active.

Document the chosen optional-field contract clearly.

## 17. Risk distance R

For an accepted directional plan:

```text
R = abs(entry - stop)
```

It must equal the already calculated `risk_distance`.

Required:

```text
R > 0
R <= 3.0 * ATR14
```

If these invariants fail due to internal logic, raise `RiskCalculationError`.

Do not silently clamp.

## 18. Take-profit formulas

For BUY:

```text
TP1 = entry + 2R
TP2 = entry + 3R
TP3 = entry + 4R
```

For SELL:

```text
TP1 = entry - 2R
TP2 = entry - 3R
TP3 = entry - 4R
```

Represent each target with its R multiple.

A compact frozen model is recommended:

```text
Target:
- level: 1 | 2 | 3
- price: Decimal
- rr: Decimal/int
```

Expected:

```text
TP1 rr = 2
TP2 rr = 3
TP3 rr = 4
```

Target ordering must be deterministic.

## 19. Trade-level invariants

Accepted BUY must satisfy:

```text
stop < entry < TP1 < TP2 < TP3
```

Accepted SELL must satisfy:

```text
TP3 < TP2 < TP1 < entry < stop
```

Also:

```text
TP1 distance / R == 2
TP2 distance / R == 3
TP3 distance / R == 4
```

Validate these in code.

Broken internal invariants must raise:

```text
RiskCalculationError
```

not produce a malformed plan.

## 20. RiskDecision model

Create one frozen/immutable Phase 5 result model.

Recommended fields:

```text
risk_version
strategy_version
feature_version

symbol
timeframe
analysis_open_time

candidate_direction
direction

analysis_price
entry

atr14
structure_reference
structure_stop
minimum_stop
risk_distance
max_allowed_risk_distance
stop

targets

signal_strength
confidence

risk_reasons
```

Notes:

- `candidate_direction` is the Phase 4 direction.
- `direction` is the final post-risk direction.
- `signal_strength` is copied unchanged from Phase 4.
- `confidence` remains `None`.
- do not recompute the Phase 4 technical score.
- do not call signal strength probability/confidence.

For NO_TRADE paths, fields that were not legitimately computed should be `None`
or empty according to a documented stable contract.

Do not mutate or subclass the Phase 4 SignalDecision in a way that obscures
which layer changed the direction.

## 21. Risk reason codes

Use a small stable set.

At minimum:

```text
SIGNAL_NOT_DIRECTIONAL
ATR_TOO_SMALL
STOP_TOO_WIDE
```

Do not create speculative future reasons.

Invalid/mismatched/corrupted input uses `RiskInputError`, not a NO_TRADE reason.

Do not implement yet:

```text
RR_INVALID
SPREAD_TOO_WIDE
SLIPPAGE_TOO_HIGH
EXECUTION_DEVIATION
```

because Phase 5 v0.1 has no frozen spread/slippage/deviation policy.

The deterministic 2R/3R/4R formula itself guarantees RR multiples when the
trade plan is valid.

## 22. No execution-deviation rule in v0.1

The research spec mentions that execution price can materially deviate from the
analysis price, but no numerical Phase 5 threshold is frozen yet.

Therefore Phase 5 v0.1 must:

- record both `analysis_price` and `entry`;
- not hide their difference;
- not invent a deviation threshold;
- not reject based on an arbitrary percentage/ATR value.

Document this explicitly.

A later version may add a versioned execution-deviation policy after empirical
evaluation.

Do not silently introduce `0.5 ATR`, `1%`, or another made-up threshold.

## 23. Error hierarchy

Use a small risk-specific hierarchy:

```text
RiskError
RiskInputError
RiskCalculationError
```

`RiskInputError` examples:

- metadata mismatch
- unsupported/case-variant symbol/timeframe
- unsupported strategy/feature version
- directional signal with non-ready FeatureRow
- invalid/non-Decimal entry price
- non-finite entry
- corrupted required feature value
- non-closed/mismatched analysis Candle

`RiskCalculationError` examples:

- accepted risk distance <= 0
- R != abs(entry-stop)
- target ordering broken
- target multiple reconciliation broken
- impossible post-calculation invariant

Normal risk-quality rejection is a RiskDecision NO_TRADE, not an exception.

## 24. Frozen config / public API lock

A small frozen internal `RiskConfig` is acceptable.

The public evaluator must not accept it.

For example:

```python
evaluate_risk(signal, features, analysis_candle, entry_price)
```

not:

```python
evaluate_risk(..., config=...)
```

Private helpers may accept the config.

Tests must prove the public API is locked to `risk-v0.1`.

Do not recreate the Phase 4 versioning hole.

## 25. Determinism / no lookahead

Phase 5 must never inspect a future Candle.

It receives:

- one historical/current SignalDecision
- one aligned FeatureRow
- one aligned closed analysis Candle
- one explicitly supplied entry price

Add a combined causality test:

1. calculate Phase 3 features on prefix N
2. evaluate Phase 4 signal at row N-1
3. build Phase 5 risk result using the aligned analysis candle and a fixed
   explicit Decimal entry
4. append K future candles
5. recalculate Phase 3 on N+K
6. reevaluate the same historical Phase 4 row
7. rebuild Phase 5 using the same analysis candle + same explicit entry
8. assert Phase 5 results are identical

Phase 5 must not derive the entry from future bars in this test.
That belongs to Phase 7.

## 26. Required tests — BUY math

Use hand-computable Decimal cases.

Test at minimum:

### ATR-minimum dominates

Example concept:

```text
entry = 100
ATR = 4
structure_low = 99
structure_stop = 98
minimum_stop = 95
stop = 95
R = 5
TP1 = 110
TP2 = 115
TP3 = 120
```

because:

```text
0.25 ATR = 1
1.25 ATR = 5
```

Verify exact Decimal equality.

### Structure dominates

Choose a sufficiently distant structure low so:

```text
entry - structure_stop > 1.25 ATR
```

and verify the structure-derived risk wins.

## 27. Required tests — SELL math

Mirror BUY tests.

Verify:

- ATR-minimum dominated case
- structure-dominated case
- exact Decimal values
- symmetric target order

Do not only test BUY.

## 28. Required tests — structure buffer

Directly prove:

BUY:

```text
structure_stop == structure_low20 - 0.25 * ATR
```

SELL:

```text
structure_stop == structure_high20 + 0.25 * ATR
```

This is important because the older high-level SIGNAL_SPEC summary omitted the
explicit 0.25 ATR structure buffer.

## 29. Required tests — maximum stop filter

Test:

```text
risk_distance < 3 ATR -> accepted
risk_distance == 3 ATR -> accepted
risk_distance > 3 ATR -> NO_TRADE / STOP_TOO_WIDE
```

Cover BUY and SELL symmetry.

For rejected plans, verify no actionable targets are emitted.

## 30. Required tests — ATR zero / invalid

Test:

```text
ATR == 0 -> NO_TRADE / ATR_TOO_SMALL
```

If negative ATR is injected into a model copy/corrupted ready row:
- treat as corrupted input -> `RiskInputError`.

Test:
- None ATR on ready row -> RiskInputError
- NaN -> RiskInputError
- +Inf/-Inf -> RiskInputError

Do not emit Decimal NaN/Inf.

## 31. Required tests — entry boundary

Test:

- valid positive Decimal accepted
- zero Decimal rejected
- negative Decimal rejected
- Decimal NaN rejected
- Decimal Infinity rejected
- Python float rejected
- int rejected

Preferred production contract: Decimal only.

## 32. Required tests — alignment/versioning

Test:

- correct exact symbol/timeframe/version/alignment accepted
- signal/feature symbol mismatch -> RiskInputError
- signal/Candle timeframe mismatch -> RiskInputError
- open_time mismatch -> RiskInputError
- unclosed analysis Candle -> RiskInputError
- unsupported feature_version -> RiskInputError
- unsupported strategy_version -> RiskInputError
- non-canonical lowercase symbol/timeframe -> RiskInputError

## 33. Required tests — upstream NO_TRADE

Test Phase 4 NO_TRADE passthrough:

```text
candidate_direction = NO_TRADE
direction = NO_TRADE
risk_reasons contains SIGNAL_NOT_DIRECTIONAL
no stop
no R
no TP targets
confidence remains None
```

Do not force a risk plan for weak/non-ready signals.

## 34. Required tests — target invariants

For accepted BUY and SELL:

- exact ordering
- exact 2R/3R/4R distance
- `R == abs(entry-stop)`
- `risk_distance == R`
- all Decimal values finite
- direction remains candidate direction
- risk reasons empty

## 35. Required tests — precision

Use Decimal examples that would expose binary-float noise, e.g.:

```text
entry = Decimal("0.12345678")
ATR   = Decimal equivalent of feature float via Decimal(str(...))
```

Verify expected Decimal arithmetic according to the explicit conversion policy.

Do not compare rounded UI strings.

## 36. Required tests — risk version lock

Test:

- `risk_version == "risk-v0.1"`
- public evaluator has no `config` parameter
- runtime config injection positional/keyword is impossible
- frozen v0.1 constants match docs
- changing internal config would require a different version, but cannot be
  injected into the public production path

Do not create a risk registry.

## 37. Required integration test

Create one deterministic integration:

```text
Binance-shape rows
    ->
Phase 2 MarketDataService
    ->
closed Candle sequence
    ->
Phase 3 calculate_features
    ->
ready FeatureRow
    ->
Phase 4 evaluate_signal
    ->
Phase 5 evaluate_risk with explicit Decimal entry
```

Because an arbitrary synthetic series may produce NO_TRADE, it is acceptable
for this integration to validate the upstream NO_TRADE path.

Also keep direct controlled fixtures proving accepted BUY/SELL risk math.

No network.

## 38. Do not add position sizing

Phase 5 is trade-level risk geometry, not account money management.

Do not add:

```text
account balance
risk %
lot size
position size
leverage
margin
Kelly criterion
```

Those are separate concerns.

## 39. Documentation

Create:

`docs/RISK_SPEC.md`

Include:

- `risk-v0.1`
- inputs
- analysis price vs entry
- Decimal policy
- 0.25 ATR structure buffer
- 1.25 ATR minimum stop
- 3.0 ATR maximum stop
- exact BUY formula
- exact SELL formula
- R
- 2R/3R/4R targets
- risk NO_TRADE reasons
- no execution-deviation threshold
- no arbitrary rounding
- no position sizing
- versioning rule

Update:

- `docs/SIGNAL_SPEC.md`
- `CURRENT_PHASE.md`
- `README.md`
- `docs/ROADMAP.md`
- `docs/ARCHITECTURE.md`
- `docs/TESTING_STRATEGY.md`
- `docs/DECISIONS.md` only for real decisions

Clearly mark:

```text
IMPLEMENTED Phase 5:
Entry/stop/R/TP calculations and risk filters
```

and still planned:

```text
Phase 6 persistence/outcomes
Phase 7 backtest execution/slippage/spread/fees
Phase 13 calibrated confidence
```

Do not alter Gemini-first decisions.

Do not create `MODEL_CARD.md`.

## 40. Suggested package layout

Keep it lean.

Recommended:

```text
services/engine/app/risk/
├── __init__.py
├── errors.py
├── models.py
├── config.py
└── engine.py
```

Use fewer files if clearer.

Do not create:
- repository layer
- DB service
- generic risk plugin system
- strategy/risk registry
- expression DSL
- event bus
- quote provider abstraction in Phase 5

## 41. Dependency policy

Expected:

```text
No new runtime dependencies.
No new dev dependencies.
```

Use:
- Decimal
- existing Pydantic
- existing domain models

No NumPy/pandas needed.

## 42. CI

All Phase 5 tests must run in ordinary:

```bash
ruff check .
pytest -q
```

CI:
- no Binance live call
- no Gemini
- no database
- no API keys
- no web changes expected

## 43. Acceptance criteria

Phase 5 is complete only if:

### Status
- Phase 4 DONE
- Phase 5 REVIEW_PENDING at completion
- Phase 6 LOCKED

### Version
- exactly `risk-v0.1`
- public API locked to that risk config

### Input
- strict signal/feature/candle alignment
- explicit Decimal entry
- analysis price from aligned closed Candle
- canonical versions/symbol/timeframe

### Math
- 0.25 ATR structure buffer
- 1.25 ATR minimum stop
- exact symmetric BUY/SELL formula
- R exact
- TP1/TP2/TP3 exact 2R/3R/4R

### Filters
- ATR == 0 -> NO_TRADE (`ATR_TOO_SMALL`)
- negative/non-finite ATR -> RiskInputError
- risk > 3 ATR -> NO_TRADE (`STOP_TOO_WIDE`)
- exact 3 ATR allowed
- upstream NO_TRADE stays NO_TRADE

### Precision
- final price/risk math uses Decimal
- no arbitrary rounding
- no NaN/Infinity

### Auditability
- analysis price and entry stored separately
- risk version recorded
- candidate vs final direction explicit
- rejection reason stable

### Invariants
- BUY ordering
- SELL ordering
- target R multiples
- no targets for rejected plan

### Causality
- no future candle lookup
- no entry inference
- combined Phase 3+4+5 prefix invariance passes

### Scope
- no persistence
- no backtest
- no slippage/spread/fees
- no position sizing
- no ML
- no Gemini
- no Phase 6+

### Validation
- ruff passes
- pytest passes
- GitHub CI passes

## 44. Local validation before commit

Run in `services/engine`:

```bash
./.venv/bin/ruff check .
./.venv/bin/pytest -q
```

Verify public import, for example:

```bash
./.venv/bin/python -c "from app.risk.engine import evaluate_risk"
```

Run a compact deterministic smoke script with:

```text
BUY ATR-min dominated
BUY structure dominated
SELL ATR-min dominated
STOP_TOO_WIDE
```

Print only:

```text
candidate / final direction / entry / stop / R / TP1 / TP2 / TP3 / reason
```

Do not print huge fixtures.

## 45. Focused self-review

Before committing manually inspect:

- structure buffer is 0.25 ATR
- minimum stop is 1.25 ATR
- max risk is strict `> 3 ATR`
- exact 3 ATR is accepted
- BUY/SELL are symmetric
- no wrong min/max sign
- all final level arithmetic is Decimal
- `Decimal(str(feature_float))`, not `Decimal(feature_float)`
- analysis price is Candle close
- entry is explicit, not inferred
- target order/invariants
- no targets on STOP_TOO_WIDE
- public config lock
- no future Candle
- no Phase 6 code

## 46. Commit and push

After validation:

1. inspect `git status`
2. inspect `git diff`
3. verify no secrets/generated artifacts
4. verify Phase 5 only
5. commit

Preferred commit message:

```text
feat: implement VSignal phase 5 risk engine
```

Push:

```text
origin/main
```

Do not amend accepted earlier commits.
Do not force push.

Verify GitHub Actions.

## 47. Required final report

Return:

# VSignal Phase 5 Report

## Status
PASS / FAIL / BLOCKED

## Implemented
Concise description.

## Files
Relevant files.

## Risk contract
Report:
- risk version
- public API
- structure buffer
- minimum ATR stop
- maximum ATR stop
- BUY formula
- SELL formula
- R formula
- TP formulas
- Decimal policy
- analysis price vs entry policy
- risk reasons

## Controlled math examples
Show actual deterministic values for:
- BUY ATR-minimum dominated
- BUY structure dominated
- SELL case
- exact 3 ATR boundary
- STOP_TOO_WIDE rejection

## Precision / invariants
Report Decimal behavior and BUY/SELL target ordering.

## No-lookahead validation
Report combined Phase 3 + Phase 4 + Phase 5 prefix-invariance.

## Tests
Report:
- ruff
- pytest
- total test count
- Phase 5 test count
- Phase2->3->4->5 integration

## Dependencies
Expected:
`None.`

## CI
GitHub Actions result.

## Git
- branch
- SHA
- message
- working tree

## GitHub
- repository URL
- push status

## Scope verification
Answer explicitly:

`Did you implement any Phase 6+ functionality?`

Expected:
`No.`

## Unresolved issues
Only real issues.

## Review handoff

End with:

`Phase 5 is ready for external risk-math review. Phase 6 remains locked until review approval.`

## 48. Final instruction

Do not continue into Phase 6.

Phase 5 owns deterministic trade-level geometry only.

It must make:

```text
BUY / SELL candidate
      ↓
Entry
Stop
R
TP1 2R
TP2 3R
TP3 4R
```

reproducible and numerically safe.

Persistence belongs to Phase 6.
Historical execution and costs belong to Phase 7.
Predictive ML still comes later.
