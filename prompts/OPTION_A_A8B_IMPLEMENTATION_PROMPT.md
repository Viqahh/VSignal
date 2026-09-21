VSignal — OPTION A / A8B IMPLEMENTATION
Expanded-Timeframe Foundation

This task implements ONLY A8B.

DO NOT implement A8C.

============================================================
0. HARD START GATE
============================================================

Expected starting HEAD exactly:

5ce35bdba14c9de3a478e345520590e91c39c6af

D111:
A8A = DONE / ACCEPTED
A8B = UNLOCKED / NEXT
A8C = LOCKED

Known CI for this exact starting head:

35564296177

engine = completed / success
web = completed / success
overall = success

Before editing:

git status --short
git rev-parse HEAD

Require:
- clean working tree;
- exact HEAD above.

If either fails:
STOP.

Do not rerun old CI.

============================================================
1. TOKEN / CONTEXT DISCIPLINE
============================================================

Do not reread the repository.

Read only what is needed for A8B:

- docs/A8_EXPANDED_TIMEFRAME_TRADING_STYLE_DESIGN.md
- CURRENT_PHASE.md
- docs/ROADMAP.md

Implementation references:

- services/engine/pyproject.toml

- services/engine/app/market_data/models.py
- services/engine/app/market_data/binance.py
- services/engine/app/market_data/parsing.py
- services/engine/app/market_data/validation.py
- services/engine/app/market_data/symbols.py
- services/engine/app/market_data/errors.py

- services/engine/app/features/engine.py
- services/engine/app/features/models.py
- services/engine/app/features/indicators.py
- services/engine/app/features/errors.py

Relevant existing tests only as patterns:

- services/engine/tests/features/conftest.py
- services/engine/tests/features/test_input.py
- services/engine/tests/features/test_readiness.py
- services/engine/tests/features/test_integration.py
- services/engine/tests/market_data/test_service.py

Historical guard shape only if needed:

- services/engine/research/r2_model/verify.py

Do NOT open protected research result artifacts.

============================================================
2. A8B SCOPE
============================================================

A8B owns exactly:

1. new `app/trading_modes/` foundation;
2. expanded seven-timeframe canonical domain;
3. TradingStyle domain;
4. v2 Binance history acquisition orchestration;
5. dynamic history-window requirement;
6. `features-v0.2`;
7. v0.1 feature parity proof for M15/H1/H4;
8. package registration;
9. offline package/import regression;
10. focused documentation/review/status evidence.

A8B does NOT own:

- trend-baseline-v0.2;
- risk-v0.2;
- holding-horizon execution logic;
- ReferenceQuote orchestration;
- analysis-v0.2;
- `/api/v2/analysis`;
- FastAPI routes;
- app/main.py changes;
- StrategyFamily;
- AUTO;
- Scanner expansion;
- Gemini;
- History v2;
- backtest-v0.2;
- forward outcome tracking;
- frontend;
- Performance UI;
- production hardening.

Do not pre-implement A8C.

============================================================
3. FROZEN LEGACY PATHS — ZERO MODIFICATION
============================================================

Do NOT modify:

services/engine/app/market_data/
services/engine/app/features/
services/engine/app/signals/
services/engine/app/risk/
services/engine/app/backtest/
services/engine/app/persistence/
services/engine/app/config.py
services/engine/app/__init__.py
services/engine/app/api/__init__.py
services/engine/app/api/market_data.py

Do NOT change the historical research guard.

Do NOT move its baseline SHA.

Do NOT edit accepted research evidence.

The new implementation must live beside those paths, not inside them.

============================================================
4. PACKAGE LAYOUT
============================================================

Create a small, flat sibling package:

services/engine/app/trading_modes/
    __init__.py
    domain.py
    acquisition.py
    features.py

Keep it flat.

Do NOT introduce nested subpackages unless genuinely necessary.

Do NOT create abstractions/interfaces/factories merely for possible
future phases.

A8B should be small and deterministic.

============================================================
5. DOMAIN — SEVEN TIMEFRAMES
============================================================

In `domain.py`, define the v2 canonical primary-timeframe universe.

Exact mapping:

M1  -> 1m  -> 60
M5  -> 5m  -> 300
M15 -> 15m -> 900
M30 -> 30m -> 1800
H1  -> 1h  -> 3600
H4  -> 4h  -> 14400
D1  -> 1d  -> 86400

Use fresh v2 constants, for example:

TIMEFRAME_TO_BINANCE_V2
TIMEFRAME_SECONDS_V2

Do not edit the legacy dictionaries.

Provide small v2 helpers analogous to the accepted v1 helpers:

validate_timeframe_v2()
binance_interval_v2()
interval_ms_v2()

Public-request-style validation may normalize whitespace/case just as
the accepted v1 validator does.

No arbitrary interval pass-through.

Symbols remain exactly:

BTCUSDT
ETHUSDT
BNBUSDT
SOLUSDT

Reuse the accepted legacy symbol validator/universe rather than
duplicating a divergent symbol policy.

If a v2 symbol constant is useful, it should reference the accepted
universe, not redefine a different one.

============================================================
6. DOMAIN — TRADING STYLE
============================================================

Define:

TradingStyle

with exactly:

SCALPING
DAY_TRADE
SWING
POSITION

Python 3.12 is available, so a small `StrEnum` is appropriate.

This phase does NOT associate any style with any timeframe.

All:

4 TradingStyles x 7 Timeframes = 28

combinations are valid.

Do not create:
- a compatibility matrix;
- recommended timeframe restrictions;
- auto-normalization from style to timeframe;
- timeframe-derived style.

A8B does NOT implement the style horizon.

That is A8C.

============================================================
7. DYNAMIC HISTORY CONTRACT
============================================================

Freeze these A8B runtime constants/helpers:

SECONDS_PER_DAY = 86400
ANALYSIS_HISTORY_FLOOR_BARS_V2 = 140
HISTORY_MARGIN_BARS_V2 = 5

Define:

bars_per_24h_v2(timeframe)

and:

required_closed_history_bars(timeframe)

with exact semantics:

required_closed_history_bars(timeframe) =
    max(
        140,
        bars_per_24h_v2(timeframe) + 1
    )

Required exact values:

M1  = 1441
M5  = 289
M15 = 140
M30 = 140
H1  = 140
H4  = 140
D1  = 140

The acquisition request window uses:

required_closed_history_bars(timeframe)
+ HISTORY_MARGIN_BARS_V2

The +5 is an operational forming-candle margin.

It is NOT part of feature readiness itself.

============================================================
8. V2 MARKET-DATA ACQUISITION
============================================================

Implement a small service in `acquisition.py`.

Use a clear name such as:

TradingModeMarketDataService

with a boundary equivalent to:

get_analysis_history(
    *,
    symbol: str,
    timeframe: str,
    reference_time: datetime,
) -> list[Candle]

No internal production clock is required in A8B.

A8C will own analysis-request clock orchestration later.

A8B receives explicit `reference_time`, keeping the service deterministic
and easily testable.

Implementation rules:

1. validate symbol before provider traffic;
2. validate v2 timeframe before provider traffic;
3. require timezone-aware `reference_time`;
4. normalize it to UTC, matching accepted market-data semantics;
5. compute the dynamic target and +5 request margin;
6. calculate the server-owned start/end range;
7. reuse unmodified:

   app.market_data.binance.BinanceSpotProvider
   app.market_data.parsing.parse_kline_row
   app.market_data.validation.validate_candle
   app.market_data.validation.validate_sequence
   app.market_data.validation.filter_closed
   app.market_data.models.Candle

8. call the existing provider with the v2 Binance interval and v2
   interval milliseconds;
9. normalize raw rows to Candle objects;
10. reject invalid OHLC / duplicates / sequence gaps using the accepted
    validation primitives;
11. remove forming candles using the accepted closed-candle rule.

Do not use the legacy `MarketDataService` itself for expanded
timeframes because its public validation is intentionally frozen to:

M15 / H1 / H4.

Do not mutate it.

Do not duplicate Binance HTTP logic.

The existing BinanceSpotProvider already owns pagination.

For M1, the approximately 1446-bar requested window is intentionally
allowed to require two provider pages.

Do not add a second provider.

Do not add retries.

Do not add caching.

Do not add concurrency.

Those are not A8B.

Mirror v1's window semantics:

request the target + margin range,
filter forming candles,
return the resulting validated closed-candle sequence.

Do NOT:
- pad history;
- synthesize candles;
- silently repair gaps;
- fabricate missing bars;
- truncate solely to force an exact target count.

============================================================
9. FEATURES-V0.2
============================================================

Implement in:

app/trading_modes/features.py

Freeze:

FEATURE_VERSION_V2 = "features-v0.2"

Create a new entry point such as:

calculate_features_v2(
    candles: Sequence[Candle]
) -> list[FeatureRow]

IMPORTANT:

Do NOT modify:
app.features.calculate_features()

Do NOT make the legacy feature engine accept new timeframes.

Do NOT delegate M15/H1/H4 to legacy `calculate_features()` as the v2
implementation shortcut.

There must be ONE features-v0.2 calculation path for all seven
timeframes.

That makes the old-domain parity test meaningful.

============================================================
10. FEATURE SCHEMA / MATH REUSE
============================================================

Do NOT unnecessarily duplicate the 30-field FeatureRow schema.

Because features-v0.2 intentionally preserves exactly the same feature
field meanings as features-v0.1, reuse by import:

app.features.models.FeatureRow
app.features.models.READINESS_FIELDS

The difference is the authoritative `feature_version` value:

features-v0.2

Reuse the accepted pure indicator primitives from:

app.features.indicators

including the same implementations currently used by features-v0.1.

Do not modify those primitives.

Port only the deterministic orchestration needed to support the new v2
timeframe domain.

Preserve exactly the existing formulas for:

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

No new feature.

No deleted feature.

No retuning.

No ML.

No AI.

No future-candle lookahead.

============================================================
11. FEATURES-V0.2 INPUT BOUNDARY
============================================================

Preserve the accepted feature-input discipline:

- empty input -> [];
- one FeatureRow per input Candle;
- input not mutated;
- all candles same canonical symbol;
- all candles same canonical v2 timeframe;
- Candle values themselves must use canonical uppercase timeframe and
  symbol identity;
- every candle must be closed;
- numeric Decimal input must be finite;
- conversion to float occurs only at the feature-math boundary;
- values overflowing float are rejected;
- candle integrity validation reused;
- chronological sequence validation reused;
- duplicate/gap/out-of-order data rejected;
- numeric outputs are finite or None;
- is_ready is derived from the accepted READINESS_FIELDS.

Use the existing feature exceptions by import where semantically
appropriate rather than inventing a parallel error hierarchy.

============================================================
12. READINESS EXPECTATIONS
============================================================

The first ready FeatureRow index must be mechanically tested.

Expected:

M1  -> 1440
M5  -> 288
M15 -> 99
M30 -> 99
H1  -> 99
H4  -> 99
D1  -> 99

Reason:

M1/M5 are driven by return_24h_equivalent.

The remaining timeframes are driven by EMA100 readiness.

For a sequence whose length equals:

required_closed_history_bars(timeframe)

the LAST feature row must be ready for every supported timeframe.

Specifically assert:

return_24h_equivalent is non-None on that latest ready row.

============================================================
13. V0.1 FEATURE PARITY
============================================================

This is a mandatory A8B acceptance gate.

For equivalent synthetic Candle sequences on:

M15
H1
H4

run BOTH:

app.features.calculate_features()
app.trading_modes.calculate_features_v2()

Compare every row.

The outputs must be exactly identical field-for-field except:

feature_version

Expected:

v1 feature_version = "features-v0.1"
v2 feature_version = "features-v0.2"

After removing only that field from comparison:

model_dump() equality must be exact.

Do not use approximate equality when the exact same indicator primitives
and formulas should yield the same values.

Test enough rows to include fully-ready observations.

Do not make the parity test pass by calling v1 from inside v2.

============================================================
14. NEW-TIMEFRAME FEATURE TESTS
============================================================

Create tests under:

services/engine/tests/trading_modes/

Keep all new test helpers in this new test package.

Do NOT modify accepted `tests/features/`.

At minimum cover:

- exact seven-timeframe domain mapping;
- exact TradingStyle enum;
- all 28 combinations are independently valid;
- history target values;
- provider arguments for the seven timeframes;
- M1 maps to `1m` / 60000ms;
- M5 maps to `5m` / 300000ms;
- M30 maps to `30m`;
- D1 maps to `1d`;
- invalid timeframe causes zero provider calls;
- unsupported symbol causes zero provider calls;
- forming candle filtered;
- provider gap remains an error;
- v2 feature empty input;
- output alignment;
- `features-v0.2` identity;
- canonical Candle timeframe enforcement;
- mixed timeframe rejection;
- unclosed Candle rejection;
- gap/duplicate rejection;
- at least one non-finite / float-overflow input regression;
- first-ready index for all seven timeframes;
- latest row ready at required history length;
- finite numeric values on ready rows;
- prefix/causality invariance on at least one expanded timeframe;
- exact M15/H1/H4 v0.1 parity.

No network is allowed in these tests.

Use a fake/recording provider.

============================================================
15. PACKAGING
============================================================

The current repository uses an explicit setuptools package list.

Edit ONLY the necessary package-registration line(s) in:

services/engine/pyproject.toml

Add:

app.trading_modes

Do not reorganize packaging.

Do not change project dependencies.

Do not add a dependency.

Do NOT "fix" unrelated accepted packages that may not currently appear
in the explicit package list.

That is outside A8B.

Because A8B remains a flat package, no nested trading_modes package
entries should be necessary.

============================================================
16. PACKAGING REGRESSION
============================================================

Add an offline regression proving BOTH:

1. `services/engine/pyproject.toml` explicitly registers:

   app.trading_modes

2. the installed engine environment can import:

   app.trading_modes

   when the subprocess working directory is OUTSIDE the repository and
   PYTHONPATH does not point at the source tree.

This is specifically to prove the import is not succeeding merely
because tests happen to run from `services/engine`.

Keep this lightweight.

Do NOT build/publish/upload a package.

Before running the tests locally after the pyproject edit, refresh only
the editable local installation without resolving/downloading
dependencies:

python -m pip install -e . --no-deps --no-build-isolation

Run it from:

services/engine

This is local packaging work, not an external network operation.

============================================================
17. EXPLICIT NON-GOALS
============================================================

Do NOT add any of the following in A8B:

trend-baseline-v0.2 implementation
BASELINE strategy evaluator code
risk-v0.2
RiskDecision v2
holding_horizon_seconds behavior
expires_at behavior
ReferenceQuoteService wiring
decision-support-analysis-v0.2
/api/v2/analysis
FastAPI
app/main.py changes
scanner changes
Gemini
StrategyFamily
AUTO
database schema
migration
history persistence
backtest-v0.2
frontend
web constants
M1/M5/M30/D1 frontend controls

A8C remains LOCKED.

============================================================
18. REQUIRED FILE SCOPE
============================================================

Expected executable/config additions/changes are limited to:

services/engine/app/trading_modes/
services/engine/tests/trading_modes/
services/engine/pyproject.toml

Documentation/status:

docs/A8B_EXPANDED_TIMEFRAME_FOUNDATION.md
reviews/OPTION_A_A8B_REVIEW_CHECKLIST.md
prompts/OPTION_A_A8B_IMPLEMENTATION_PROMPT.md
docs/DECISIONS.md
docs/ROADMAP.md
CURRENT_PHASE.md

README.md only if required to prevent a direct current-state
contradiction.

Do not modify the accepted A8A design document in this implementation
slice.

============================================================
19. DOCUMENTATION / STATUS
============================================================

Create:

docs/A8B_EXPANDED_TIMEFRAME_FOUNDATION.md

Document:

- package architecture;
- timeframe mapping;
- TradingStyle domain;
- acquisition window formula;
- reuse of BinanceSpotProvider/parsing/validation;
- features-v0.2 implementation;
- old-domain parity evidence;
- package registration;
- test evidence;
- explicit A8C non-scope;
- zero protected-research impact.

Create:

reviews/OPTION_A_A8B_REVIEW_CHECKLIST.md

Leave genuine external-review acceptance boxes unchecked.

Save this prompt verbatim as:

prompts/OPTION_A_A8B_IMPLEMENTATION_PROMPT.md

Append:

D112 — A8B Expanded-Timeframe Foundation implementation

to:

docs/DECISIONS.md

Update living status:

A0-A7 = DONE / ACCEPTED
A8 = ACTIVE
A8A = DONE / ACCEPTED
A8B = REVIEW_PENDING
A8C = LOCKED
A9-A14 = LOCKED / FUTURE

Do NOT mark A8B accepted.

============================================================
20. RESEARCH ISOLATION
============================================================

Preserve exactly:

R2C = LOCKED / DO NOT RUN
Phase 12B = LOCKED / DO NOT RUN
2025 MODEL PERFORMANCE = UNCONSUMED
2026 EXTERNAL HOLDOUT = UNTOUCHED

No research result file may be changed.

No protected result should be opened or consumed.

The historical frozen production paths must remain byte-for-byte
unchanged.

============================================================
21. VALIDATION — RUN IN THIS ORDER
============================================================

From `services/engine`:

1. Refresh local editable package metadata:

python -m pip install -e . --no-deps --no-build-isolation

2. Focused lint:

ruff check app/trading_modes tests/trading_modes

3. Focused A8B suite:

pytest -q tests/trading_modes

Fix any A8B failures before continuing.

4. Existing focused regressions:

pytest -q tests/features tests/market_data

These must remain green without modifying those tests or production
packages.

5. Full engine regression ONCE:

pytest -q

Do not repeatedly run the full suite.

Then from repo root:

git diff --check
git diff --name-only
git status --short

============================================================
22. HISTORICAL-GUARD MECHANICAL PROOF
============================================================

Prove there is zero A8B diff inside every frozen legacy production path.

Against the A8B starting SHA:

5ce35bdba14c9de3a478e345520590e91c39c6af

there must be zero diff under:

services/engine/app/market_data/
services/engine/app/features/
services/engine/app/signals/
services/engine/app/risk/
services/engine/app/backtest/
services/engine/app/persistence/
services/engine/app/config.py
services/engine/app/__init__.py
services/engine/app/api/__init__.py
services/engine/app/api/market_data.py
services/engine/alembic/

Also prove zero diff under:

services/engine/research/
apps/web/
.github/

The only permitted existing config modification is the narrow
`services/engine/pyproject.toml` package-list addition.

============================================================
23. NETWORK / PROVIDER RULE
============================================================

Binance calls during A8B implementation:

0

Gemini calls:

0

No external market provider call.

No live smoke is required for A8B.

The frozen BinanceSpotProvider's behavior is already accepted; this
phase is tested with deterministic fake providers.

============================================================
24. COMMIT / PUSH
============================================================

Only after all required local checks pass:

commit directly on the D111 head.

Suggested commit message:

feat: add A8B expanded-timeframe foundation

Push to origin/main.

Do not amend D109/D110/D111.

After push, inspect CI at most once.

Do not repeatedly poll.

If CI is still running, report the run ID/status and stop.

============================================================
25. FINAL REPORT
============================================================

Return:

- exact starting SHA;
- exact new SHA;
- changed files;
- package layout;
- exact seven-timeframe mapping;
- exact TradingStyle domain;
- exact history targets;
- features-v0.2 implementation summary;
- v0.1 M15/H1/H4 parity result;
- first-ready-index results for all seven timeframes;
- packaging/import regression result;
- focused A8B test count/result;
- legacy features/market-data regression result;
- full engine pytest count/result;
- ruff result;
- proof frozen production paths unchanged;
- proof research/frontend/CI unchanged;
- protected research state;
- Binance calls = 0;
- Gemini calls = 0;
- A8B = REVIEW_PENDING;
- A8C = LOCKED;
- CI run/status if available after one check.

End exactly:

"A8B Expanded-Timeframe Foundation is implemented and ready for
external review.
A8B is not yet accepted.
A8C has not started."
