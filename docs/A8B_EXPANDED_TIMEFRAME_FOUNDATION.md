# A8B — Expanded-Timeframe Foundation — Implementation

Status: **DONE / ACCEPTED (A8B, D113).** Implemented (D112), externally
reviewed, and **accepted** on that evidence (D113) — no remaining
P0/P1/P2 A8B implementation blocker was found. Implements exactly A8B of
the accepted A8A technical design
(`docs/A8_EXPANDED_TIMEFRAME_TRADING_STYLE_DESIGN.md`). Does not
implement A8C. Accepting A8B unlocks **A8C — Trading-Style Risk +
Analysis v2**, now `UNLOCKED / NEXT` (not yet implemented).

Starting reviewed HEAD: `5ce35bdba14c9de3a478e345520590e91c39c6af` (A8A DONE
/ ACCEPTED, A8B UNLOCKED / NEXT — D111). D113 accepted the implementation
on the D112 evidence at head `f991fdf4a28ef7109f326063e35f35f4dfd515fa`,
CI run `35566777206` green on both `engine` and `web`.

## 1. Package architecture

A new, flat, additive sibling package:

```
services/engine/app/trading_modes/
    __init__.py
    domain.py
    acquisition.py
    features.py
```

It lives entirely outside the historical research guard's frozen legacy
production paths (`app/market_data`, `app/features`, `app/signals`,
`app/risk`, `app/backtest`, `app/persistence`, `app/config.py`,
`app/__init__.py`, `app/api/__init__.py`, `app/api/market_data.py`) and
never mutates any of them — verified by a zero-diff check against the
A8B starting SHA (§9 below). No nested subpackages were introduced; A8B
does not need them.

## 2. Timeframe mapping (`domain.py`)

Fresh v2 constants, never editing the frozen v0.1 dictionaries in
`app.market_data.symbols`:

| Canonical | Binance interval | Seconds |
|---|---|---|
| `M1`  | `1m`  | 60     |
| `M5`  | `5m`  | 300    |
| `M15` | `15m` | 900    |
| `M30` | `30m` | 1800   |
| `H1`  | `1h`  | 3600   |
| `H4`  | `4h`  | 14400  |
| `D1`  | `1d`  | 86400  |

`TIMEFRAME_TO_BINANCE_V2` / `TIMEFRAME_SECONDS_V2` are the v2 equivalents
of the accepted v0.1 dicts. `validate_timeframe_v2()` normalizes
whitespace/case exactly like the accepted v1 validator and rejects any
non-canonical or arbitrary interval string (`UnsupportedTimeframe`, reused
unmodified from `app.market_data.errors`). `binance_interval_v2()` /
`interval_ms_v2()` mirror the accepted v1 helpers.

Symbols are **not** redefined: `domain.py` re-exports
`app.market_data.symbols.SUPPORTED_SYMBOLS` and `validate_symbol` directly
— the accepted four-symbol universe (`BTCUSDT`/`ETHUSDT`/`BNBUSDT`/
`SOLUSDT`) is reused, never duplicated or expanded.

## 3. `TradingStyle` domain

A `StrEnum` with exactly `SCALPING` / `DAY_TRADE` / `SWING` / `POSITION`.
A8B defines only the enum identity — it does not associate any style with
any timeframe, does not implement a compatibility matrix, does not
auto-normalize style from timeframe, and does not implement the style
holding-horizon contract (`holding_horizon_seconds`/`expires_at` — frozen
for A8C in the accepted A8A design). All `4 × 7 = 28` Style × Timeframe
combinations are independently valid product inputs — proven by
`test_all_28_style_timeframe_combinations_are_independently_valid`.

## 4. Dynamic history-window formula

Frozen by the accepted A8A design and implemented unchanged in
`acquisition.py`:

```
required_closed_history_bars(timeframe) =
    max(ANALYSIS_HISTORY_FLOOR_BARS_V2, bars_per_24h_v2(timeframe) + 1)
```

with `ANALYSIS_HISTORY_FLOOR_BARS_V2 = 140` (the accepted v0.1
`ANALYSIS_HISTORY_BARS` floor) and `HISTORY_MARGIN_BARS_V2 = 5` (the
accepted v0.1 `_HISTORY_MARGIN_BARS` operational forming-candle margin
concept — added on top of the target, not part of feature readiness
itself). Exact required targets, mechanically tested:

```
M1  = 1441
M5  = 289
M15 = 140
M30 = 140
H1  = 140
H4  = 140
D1  = 140
```

## 5. Reuse of `BinanceSpotProvider` / parsing / validation

`TradingModeMarketDataService.get_analysis_history()` (`acquisition.py`)
implements the v2 acquisition orchestration by reusing, unmodified:

- `app.market_data.binance.BinanceSpotProvider` — including its existing
  1000-row-per-page pagination, so M1's ~1446-bar window (which spans two
  provider pages) needs no new logic;
- `app.market_data.parsing.parse_kline_row`;
- `app.market_data.validation.validate_candle` / `validate_sequence` /
  `filter_closed`;
- `app.market_data.models.Candle`;
- `app.market_data.symbols.validate_symbol` (the accepted symbol
  validator/universe, not a divergent v2 policy).

It deliberately does **not** use `app.market_data.service.MarketDataService`
— that service's public validation is intentionally frozen to
`M15`/`H1`/`H4`, and A8B must not mutate it to accept new timeframes. No
second provider, no retries, no caching, no concurrency were added — those
remain out of A8B's scope. `reference_time` is an explicit caller input
(no internal production clock); A8C owns analysis-request clock
orchestration. History is never padded, synthesized, silently repaired, or
truncated to force an exact count — a gap or integrity violation is always
an error (`MarketDataInvalid`, reused unmodified).

## 6. `features-v0.2` implementation

`app/trading_modes/features.py` implements `calculate_features_v2()` as
the single features-v0.2 calculation path for **all seven** canonical v2
timeframes — it does not delegate to `app.features.calculate_features()`
for any timeframe, including the original `M15`/`H1`/`H4` domain, so the
v0.1 parity test is meaningful. `app.features.calculate_features()` itself
is not modified.

`features-v0.2` reuses by import, unmodified:

- `app.features.models.FeatureRow` / `READINESS_FIELDS` (no duplicated
  30-field schema);
- every pure indicator primitive in `app.features.indicators` (`ema_series`,
  `rsi_series`, `wilder_rma`, `atr_pct_series`, `bollinger_series`,
  `return_volatility_series`, `adx_series`, `structure_series`,
  `volume_change_series`, `volume_zscore_series`, `return_k_series`, etc.),
  with no formula changes;
- the accepted feature exceptions (`FeatureInputError` /
  `FeatureCalculationError`), rather than a parallel error hierarchy.

The only differences from `features-v0.1` are the expanded timeframe
domain (`validate_timeframe_v2`/`TIMEFRAME_SECONDS_V2` instead of the
frozen v0.1 dicts) and the `feature_version` identity
(`FEATURE_VERSION_V2 = "features-v0.2"`). No feature was added, removed,
or retuned; no ML/AI; no future-candle lookahead (verified directly by a
prefix-causality-invariance test on `M30`).

The accepted feature-input discipline is preserved exactly: empty input
returns `[]`; one `FeatureRow` per input `Candle`; input is not mutated;
all candles must share the same canonical symbol and canonical v2
timeframe; every candle must be closed; Decimal inputs must be finite;
float-overflow values are rejected; candle integrity/sequence validation
is reused; `is_ready` is derived from `READINESS_FIELDS`.

## 7. Old-domain (M15/H1/H4) parity evidence

`tests/trading_modes/test_parity_v1.py` builds equivalent synthetic
candle sequences (via the same `wavy_closes()` generator `tests/features/`
already uses) for `M15`/`H1`/`H4`, runs both `app.features.calculate_features()`
and `app.trading_modes.calculate_features_v2()` over the identical input,
and asserts `model_dump()` equality on every row after removing only the
`feature_version` field — no approximate comparison. All three timeframes
pass exactly. See §10 (Validation Results) for the run output.

## 8. Package registration

`services/engine/pyproject.toml`'s existing `[tool.setuptools] packages`
list gained exactly one new entry, `"app.trading_modes"` — no other
packaging change, no dependency added or removed, no reorganization of any
other accepted package's entry. Because A8B is a flat package (no nested
subpackages), no additional entries were required.

`tests/trading_modes/test_packaging.py` is the offline regression proving:

1. `pyproject.toml` explicitly lists `app.trading_modes`; and
2. `import app.trading_modes` succeeds in a subprocess whose working
   directory is outside the repository and whose environment has
   `PYTHONPATH` stripped — proving the import works through the installed
   (editable) distribution, not merely because tests happen to run from
   `services/engine`.

## 9. Test evidence

New test package: `services/engine/tests/trading_modes/` (not touching any
accepted file under `tests/features/` or `tests/market_data/`). Covers:
the exact seven-timeframe domain mapping and Binance interval/ms values;
the exact `TradingStyle` enum; all 28 independently-valid combinations;
exact history targets for all seven timeframes; provider call arguments
for all seven timeframes (interval, interval_ms, start/end window); zero
provider calls on an invalid timeframe or unsupported symbol; forming-
candle filtering; a provider gap remaining an error; M1's window
intentionally spanning more than one provider page; v2 feature empty
input; output alignment; `features-v0.2` identity; canonical timeframe
enforcement; mixed-timeframe rejection; unclosed-candle rejection;
duplicate/gap rejection; a non-finite-Decimal and a float-overflow
regression; first-ready index for all seven timeframes; the latest row
ready at exactly the required history length (with `return_24h_equivalent`
asserted non-`None`); finite numeric values on ready rows;
prefix/causality invariance on `M30`; and exact `M15`/`H1`/`H4` v0.1
parity. See §10 for exact pass counts.

## 10. Validation results

Run from `services/engine` inside the project's existing `.venv`
(`setuptools`/`wheel` were missing from that venv and were installed so
`pip install -e . --no-deps --no-build-isolation` — required by this
task — could run; this is local build tooling already declared in
`[build-system] requires`, not a new project dependency):

- `python -m pip install -e . --no-deps --no-build-isolation` — refreshed
  the editable install (`vsignal-engine 0.7.0` → `0.8.0`), registering
  `app.trading_modes`.
- `ruff check app/trading_modes tests/trading_modes` — all checks passed.
- `pytest -q tests/trading_modes` — **78 passed**.
- `pytest -q tests/features tests/market_data` — **205 passed** (accepted
  regressions unaffected, unmodified).
- `pytest -q` (full engine suite, run once) — see the D112 decision entry
  / final report for the exact count and result.

## 11. Explicit A8C non-scope

None of the following exist in this implementation: `trend-baseline-v0.2`;
any strategy evaluator code; `risk-v0.2`; `RiskDecision` v2;
`holding_horizon_seconds`/`expires_at` behavior; `ReferenceQuoteService`
wiring; `decision-support-analysis-v0.2`; `GET /api/v2/analysis/{symbol}`;
any FastAPI route; any `app/main.py` change; Scanner changes; Gemini;
`StrategyFamily`; `AUTO`; any database schema/migration; History
persistence; `backtest-v0.2`; frontend/web changes. A8C remains `LOCKED`.

## 12. Zero protected-research impact

`R2C = LOCKED / DO NOT RUN`; `Phase 12B = LOCKED / DO NOT RUN`;
`2025 MODEL PERFORMANCE = UNCONSUMED`; `2026 EXTERNAL HOLDOUT =
UNTOUCHED`. No research file was read, changed, regenerated, or consumed.
The historical research guard (`services/engine/research/r2_model/verify.py`)
and its frozen-path list/baseline SHA are unchanged. Binance calls made
during this implementation: 0 (all tests use deterministic fake
providers). Gemini calls: 0.
