# A8 — Expanded-Timeframe + Trading-Style Engine v2 — Technical Design (A8A)

Status: **REVIEW_PENDING (A8A, D109).** This is a documentation/architecture
freeze only — zero executable/test/migration/research change. It defines
*how* A8 will be implemented without mutating accepted v0.1 behavior,
without reopening A0–A7, and without mixing A8 scope with A9 (strategy
families / AUTO router) or A12 (frontend / performance UI) scope.

Starting reviewed HEAD: `f4a09d9290e2ac0f1025ba35cc39310142bc3965` (A7 DONE
/ ACCEPTED, A8 UNLOCKED / NEXT — D108).

See `docs/A7_SUPERVISOR_ACCURACY_EXPANSION_SPEC.md` for the accepted A7
product contract this design implements against, and `docs/DECISIONS.md`
D106/D107/D108/D109.

============================================================

## 1. Purpose and scope

A8A freezes the technical design needed to implement A8 — "Expanded-
Timeframe + Trading-Style Engine v2" — safely. It exists to prevent A8 from:

- mutating accepted v0.1 behavior (`app/market_data`, `app/features`,
  `app/signals`, `app/risk`, `app/backtest` remain byte-for-byte frozen for
  existing callers);
- breaking the historical research guards (`services/engine/research/
  r2_model/verify.py`'s `_FROZEN_LEGACY_PRODUCTION_PATHS`);
- reopening A0–A7 (all remain `DONE / ACCEPTED` exactly as accepted);
- accidentally expanding A6 Scanner (remains `M15`/`H1`/`H4` only, no
  `TradingStyle`, no analysis-v0.2 routing);
- mixing A8 with A9 strategy-family work (no `StrategyFamily` selection,
  no `AUTO` router, no Trend Following/Mean Reversion/Breakout/News/
  Systematic Quant implementation);
- mixing A8 with A12 frontend/performance work (no Analyze-page selection
  change, no Style selector in production UI, no Performance UI).

A8A does not implement A8. A8 is not `DONE` until both A8B and A8C
(defined in §8 below) are externally accepted.

## 2. Accepted baseline this design builds on (never reinterpreted)

A0–A7 are `DONE / ACCEPTED`. A7 froze the following product contract
(`docs/A7_SUPERVISOR_ACCURACY_EXPANSION_SPEC.md`):

- `Timeframe`: `M1` / `M5` / `M15` / `M30` / `H1` / `H4` / `D1`.
- `TradingStyle`: `SCALPING` / `DAY_TRADE` / `SWING` / `POSITION`.
- Every 4×7 = 28 Style/Timeframe combination is a valid product input.
  There is **no** compatibility matrix. Style and primary Timeframe are
  fully independent — a v0.2 contract must never derive one from the
  other.

A8 does **not** own: Trend Following, Mean Reversion, Breakout, News, or
Systematic Quant strategy-family implementation; the `AUTO` router;
performance analytics; historical backtest v2; forward outcome tracking;
Performance UI; or auth/production hardening. All of those remain A9+.

## 3. Critical repository constraint: do not mutate frozen legacy engine paths

The accepted historical research guard (`research/r2_model/verify.py`,
`_FROZEN_LEGACY_PRODUCTION_PATHS`) freezes:

```
services/engine/app/__init__.py
services/engine/app/api/__init__.py
services/engine/app/api/market_data.py
services/engine/app/backtest
services/engine/app/config.py
services/engine/app/features
services/engine/app/market_data
services/engine/app/persistence
services/engine/app/risk
services/engine/app/signals
services/engine/alembic/env.py
services/engine/alembic/script.py.mako
services/engine/alembic/versions/0001_phase6_initial.py
services/engine/alembic/versions/0002_phase7_backtest_runs.py
```

A8 must **not** solve its requirements by directly changing those
accepted v0.1 modules, and must not weaken or move historical baseline
SHAs (`GIT_STARTING_SHA` and the frozen-path list itself are research
guard machinery, not A8 scope).

**Architecture decision:** A8's implementation lives in a new,
separately-versioned product-track sibling package:

```
services/engine/app/trading_modes/
```

This mirrors the precedent already accepted by the research guard's own
refinement note for A3B: "a new, separately reviewed product-track
package (e.g. `app/explanations/`) added beside these paths is not a
production-integrity violation." `app/trading_modes/` is exactly such a
sibling package — new, additive, and outside every frozen path above.

The future package may **reuse by import** stable legacy primitives where
semantically safe:

- `app.market_data.models.Candle`;
- `app.market_data.binance.BinanceSpotProvider`;
- `app.market_data.parsing` helpers;
- `app.market_data.validation` (candle integrity/sequence validation);
- stable indicator calculation primitives from `app.features.indicators`;
- stable error primitives (`app.market_data.errors`, etc.) where
  appropriate.

It must **not** mutate any accepted v0.1 module to add v2 behavior (no new
branches inside `app/market_data/symbols.py`'s frozen dicts, no v2 fields
bolted onto `app/features/models.py`'s `FeatureRow`, no v2 config injected
into `app/risk/config.py`'s `RiskConfig`). A8 implementations must be
separately versioned (§6) and must mechanically prove — via parity tests
in A8B/A8C, and via the unchanged research-guard diff — that legacy v0.1
behavior remains untouched.

## 4. Future v2 canonical domain

Frozen for A8 implementation:

**TradingStyle** (unchanged from A7):

```
SCALPING
DAY_TRADE
SWING
POSITION
```

**Expanded primary Timeframe** (v2 acquisition mapping):

| Canonical | Binance interval | Seconds |
|---|---|---|
| `M1`  | `1m`  | 60     |
| `M5`  | `5m`  | 300    |
| `M15` | `15m` | 900    |
| `M30` | `30m` | 1800   |
| `H1`  | `1h`  | 3600   |
| `H4`  | `4h`  | 14400  |
| `D1`  | `1d`  | 86400  |

This is the v2 equivalent of the frozen v0.1
`TIMEFRAME_TO_BINANCE`/`TIMEFRAME_SECONDS` in
`app/market_data/symbols.py` (`M15`/`H1`/`H4` only) — defined fresh inside
`app/trading_modes/`, never by editing the v0.1 dicts.

**Symbols remain exactly**: `BTCUSDT`, `ETHUSDT`, `BNBUSDT`, `SOLUSDT`. A8
does **not** expand the symbol universe.

All 28 Style/Timeframe combinations remain valid. No combination may be
rejected or normalized solely because it is unconventional (e.g.
`SCALPING` + `D1`, or `POSITION` + `M1`, are both valid product inputs).

## 5. Binance acquisition facts

- Binance Spot `GET /api/v3/klines` supports all seven required intervals.
- Maximum 1000 klines per request (`BinanceSpotProvider.MAX_PAGE_SIZE`,
  unchanged/reused).
- The existing `BinanceSpotProvider.fetch_klines()` already paginates
  chronologically at 1000 rows/page, deduplicates on open time, and is
  provider-agnostic with respect to interval string — it is reused
  unmodified by v2 acquisition orchestration.
- v2 continues using UTC candles. A8 does **not** introduce a configurable
  candle timezone.
- A8 does **not** introduce another exchange/provider.

## 6. Versioning design

Frozen future A8 version identities (all string literals, defined inside
`app/trading_modes/`, never overwriting a v0.1 constant):

```
FEATURE_VERSION_V2                    = "features-v0.2"
BASELINE_STRATEGY_VERSION_V2          = "trend-baseline-v0.2"
RISK_VERSION_V2                       = "risk-v0.2"
DECISION_SUPPORT_ANALYSIS_VERSION_V2  = "decision-support-analysis-v0.2"
```

`trend-baseline-v0.2` is explicitly **not** an A9 `StrategyFamily`
implementation. It is only the A8 compatibility port of the
already-accepted `trend-baseline-v0.1` scoring behavior onto the expanded
v2 feature/timeframe domain. A8 must prove parity with v0.1 on the
original domain (`M15`/`H1`/`H4`) for identical market inputs (§7, §8).

A8 must **not** add `TREND_FOLLOWING`, `MEAN_REVERSION`, `BREAKOUT`,
`NEWS`, `SYSTEMATIC_QUANT`, or `AUTO` as selectable strategies. That
remains A9.

`risk-v0.1` and `backtest-v0.1` remain frozen exactly as accepted; nothing
in this design reinterprets `features-v0.1`, `trend-baseline-v0.1`,
`risk-v0.1`, or `decision-support-analysis-v0.1`.

## 7. Feature history / warm-up fix

The accepted v1 `AnalysisHttpService` (`app/api/analysis_service.py`)
always requests `ANALYSIS_HISTORY_BARS = 140` plus `_HISTORY_MARGIN_BARS =
5`. That is sufficient for the current `M15`/`H1`/`H4` domain, but **not**
sufficient for the expanded universe, because `features-v0.1` includes
`return_24h_equivalent` in `READINESS_FIELDS` (`app/features/models.py`),
and `calculate_features()` computes it as `return_k_series(closes,
_bars_per_24h(timeframe))` (`app/features/engine.py`).

A 24-hour return requires this many interval steps (and therefore closed
candles, plus one for the return-k lookback):

| Timeframe | Interval steps / 24h | Minimum closed candles |
|---|---|---|
| `M1`  | 1440 | 1441 |
| `M5`  | 288  | 289  |
| `M15` | 96   | 140 (v0.1 floor dominates) |
| `M30` | 48   | 140 (v0.1 floor dominates) |
| `H1`  | 24   | 140 (v0.1 floor dominates) |
| `H4`  | 6    | 140 (v0.1 floor dominates) |
| `D1`  | 1    | 140 (v0.1 floor dominates) |

Frozen future v2 acquisition rule (lives in `app/trading_modes/`, never in
`app/api/analysis_service.py`):

```
required_closed_history_bars(timeframe) =
    max(140, bars_per_24h(timeframe) + 1)
```

with the same operational forming-candle safety margin concept as v0.1's
`_HISTORY_MARGIN_BARS = 5` additional requested bars.

Frozen expected request-window closed-history targets:

```
M1  = 1441
M5  = 289
M15 = 140
M30 = 140
H1  = 140
H4  = 140
D1  = 140
```

The v2 acquisition layer may request +5 margin bars on top of each target
above (mirroring v0.1's margin concept, not its literal constant).

A8 must **not**:

- weaken feature readiness by dropping `return_24h_equivalent` from a v2
  readiness contract;
- manufacture missing history (e.g. padding, extrapolating, or
  backfilling candles that were not actually fetched);
- silently mark a non-ready row `is_ready = True`.

## 8. Feature v2 semantics (`features-v0.2`)

`features-v0.2` must preserve the same feature formulas/field meanings as
`features-v0.1` (`app/features/engine.py`, `app/features/models.py`,
`app/features/indicators.py`). Its reason to exist is exclusively:

- an expanded canonical timeframe input domain (§4);
- an independently versioned implementation identity (§6);
- zero mutation of frozen `features-v0.1`.

It may reuse the accepted indicator primitives (`ema_series`, `rsi_series`,
`wilder_rma`, `atr_pct_series`, `bollinger_series`,
`return_volatility_series`, `adx_series`, `structure_series`,
`volume_change_series`, `volume_zscore_series`, `return_k_series`, etc.)
**without changing their formulas**.

**Required future parity tests (A8B):** for equivalent `M15`/`H1`/`H4`
candle sequences, every `FeatureRow` field produced by `features-v0.2`
must equal the corresponding `features-v0.1` output field-for-field,
except the version identity itself (`feature_version`). No retuning, no
new indicator, no deleted indicator, no ML.

## 9. Baseline signal v2 semantics (`trend-baseline-v0.2`)

`trend-baseline-v0.2` must preserve the exact existing deterministic
scoring logic of `trend-baseline-v0.1` (`app/signals/engine.py`,
`app/signals/strategy.py`). A8 may port/adapt that baseline to consume
`features-v0.2` `FeatureRow`s, but must not:

- tune thresholds (e.g. `rsi_bull_min`/`adx_trend_threshold`/etc.);
- add new scoring rules;
- remove scoring rules;
- claim increased accuracy;
- call Gemini or any LLM;
- introduce `StrategyFamily` selection.

**Required future parity tests (A8C):** on `M15`/`H1`/`H4` equivalent
feature inputs, `trend-baseline-v0.2` must match `trend-baseline-v0.1` on:
`direction`, `raw_score`, `technical_score`, `signal_strength`,
`contributions`, `quality_reasons`.

## 10. Risk v0.2 — style-independent from timeframe

`risk-v0.1` remains frozen. `risk-v0.2` keeps the accepted risk geometry
unless explicitly stated otherwise here — no retuning occurs in A8:

```
structure buffer:  0.25 ATR
minimum stop:      1.25 ATR
maximum stop:      3.0 ATR
TP1: 2R
TP2: 3R
TP3: 4R
```

The required v0.2 change is **Style/Horizon identity**. `TradingStyle` is
an explicit, authoritative caller input to `risk-v0.2` — it must **not**
be derived from `Timeframe` (unlike `risk-v0.1`'s frozen
`TIMEFRAME_STYLE`/`TIMEFRAME_HORIZON_BARS` mappings in
`app/risk/config.py`, which remain untouched and used only by the
still-accepted v0.1 pathway).

Frozen VSignal v0.2 operational holding horizons:

```
SCALPING   = 3 hours
DAY_TRADE  = 12 hours
SWING      = 5 days
POSITION   = 30 days
```

These are VSignal product-policy horizons, not represented as universal
trading-industry definitions.

**Rationale** — the first three preserve the exact effective durations of
`risk-v0.1`'s accepted canonical mappings:

- `M15` + `SCALPING`: 12 × 15m = 3h (`TIMEFRAME_HORIZON_BARS["M15"] = 12`);
- `H1` + `DAY_TRADE`: 12 × 1h = 12h (`TIMEFRAME_HORIZON_BARS["H1"] = 12`);
- `H4` + `SWING`: 30 × 4h = 5d (`TIMEFRAME_HORIZON_BARS["H4"] = 30`).

`POSITION` has no v0.1 predecessor; 30d is the initial VSignal v0.2
operational policy.

**Crucially:** v0.2 expiry is based on `TradingStyle` absolute duration,
**not** on a style/timeframe compatibility matrix. Example: `SCALPING` +
`D1` remains valid and receives the `SCALPING` holding horizon (3 hours,
even though `D1` candles are 24h each); `POSITION` + `M1` remains valid
and receives the `POSITION` holding horizon (30 days).

Frozen future authoritative expiry formula:

```
expires_at = analysis_candle.close_time + trading_style_horizon_duration
```

This replaces v0.1's `horizon_bars * timeframe_duration` formula
(`app/risk/engine.py`'s `_expiry()`), which stays exactly as accepted for
the v0.1 pathway. `horizon_bars` is **not** the authoritative v0.2
identity — a v0.2 field such as `holding_horizon_seconds` (an integer
count of seconds derived from the `TradingStyle` duration table above)
plus `expires_at` are the frozen v0.2 public fields. The exact public
field naming (`holding_horizon_seconds` is the working name; A8C's design
review may finalize it) is frozen at that level of detail here and must
not silently become `horizon_bars` reused with a new meaning.

## 11. Analysis v2 HTTP boundary

The accepted endpoint `GET /api/v1/analysis/{symbol}` is **not** mutated.
It remains v0.1 exactly as accepted (`app/api/analysis.py`,
`app/api/analysis_service.py`).

Frozen new future v2 boundary:

```
GET /api/v2/analysis/{symbol}
```

Required client inputs: `symbol`, `timeframe`, `trading_style`.

Conceptual example:

```
GET /api/v2/analysis/BTCUSDT?timeframe=D1&trading_style=SCALPING
```

No `strategy` client parameter in A8 — strategy selection belongs to A9.

The v2 response must preserve authoritative: `symbol`, primary
`timeframe`, `trading_style`, analysis timestamp, technical result, risk
plan/status, `feature_version` (v2), `baseline_strategy_version` (v2),
`risk_version` (v2), analysis contract version (v2). No user-authored
candle/indicator/entry/stop/target/version field is ever accepted from
the request and trusted as fact — mirroring the exact trust-boundary
discipline of the accepted `GET /api/v1/analysis/{symbol}` route and
`AnalysisHttpService`/`build_analysis_snapshot()`.

## 12. v1 coexistence / non-overlap

A8 must preserve these accepted surfaces exactly:

- A1 Explanation v0.1;
- A2 Chart Review v0.1;
- A3 `GET /api/v1/analysis/{symbol}`;
- A5 History;
- A6 Scanner;
- `backtest-v0.1`.

Specifically:

- A6 Scanner (`app/api/scanner_service.py`) remains its accepted v0.1
  behavior: `M15`/`H1`/`H4` only. A8 must **not** silently make A6 Scanner
  accept `M1`/`M5`/`M30`/`D1`, must **not** route A6 through
  analysis-v0.2, and must **not** add `TradingStyle` to A6.
- A1/A2 Gemini functionality remains on the accepted v0.1 context
  (`app.explanations.context`/`app.chart_review.context`). A8 must **not**
  make Gemini explain/review v2 analyses.
- A5 History does not gain a new v2 artifact type in A8.
- `backtest-v0.1` remains untouched.

## 13. Frontend boundary

A8 must **not** implement user-facing frontend selection changes. A12
owns final Analyze-page selection enhancements and Performance UI.

A8 therefore establishes/tests the engine v2 HTTP boundary without:

- changing the current Analyze controls;
- replacing the current frontend timeframe constants
  (`apps/web/lib/product/constants.ts`'s `SUPPORTED_TIMEFRAMES`/
  `TIMEFRAME_STYLE_LABEL`, which remain exactly `M15`/`H1`/`H4` and their
  derived style labels);
- exposing a Style selector to production UI;
- changing History filters;
- changing Chart Review controls;
- changing Scanner controls.

A later phase (A12) wires the accepted v2 runtime into the product UI.

## 14. Implementation slices after A8A

The future A8 execution plan is frozen as two non-overlapping slices.
A8 is not `DONE` until both are externally accepted.

### A8B — Expanded-Timeframe Foundation

Owns:

- new `app/trading_modes/` package foundation;
- expanded timeframe/style domain enums/constants (§4);
- v2 Binance/timeframe acquisition orchestration (§5, §7);
- dynamic history requirement (§7);
- `features-v0.2` (§8);
- offline tests;
- v0.1 feature parity proof (§8).

Does **not** own: `risk-v0.2`; `analysis-v0.2` HTTP route; strategy
families; frontend.

### A8C — Trading-Style Risk + Analysis v2

Owns:

- `trend-baseline-v0.2` compatibility evaluator (§9);
- `risk-v0.2` (§10);
- independent `TradingStyle` horizon semantics (§10);
- `decision-support-analysis-v0.2` (§6, §11);
- `GET /api/v2/analysis/{symbol}` (§11);
- server-side authoritative style/timeframe validation;
- v0.1 scoring/risk compatibility checks where applicable;
- API tests.

Does **not** own: A9 strategies/`AUTO`; Scanner expansion; Gemini v2
integration; History v2; historical backtest v2; forward outcome
tracking; Performance frontend; auth/production hardening.

## 15. Historical research isolation

Preserved exactly, unchanged by this design:

```
R2C = LOCKED / DO NOT RUN
Phase 12B = LOCKED / DO NOT RUN
2025 MODEL PERFORMANCE = UNCONSUMED
2026 EXTERNAL HOLDOUT = UNTOUCHED
```

A8A read no protected research result. No accepted research output
changes. No historical guard baseline SHA moves. The new
`app/trading_modes/` sibling package sits entirely outside
`_FROZEN_LEGACY_PRODUCTION_PATHS` (§3) and requires no change to
`research/r2_model/verify.py`.

## 16. Status after this design freeze

```
A0-A7: DONE / ACCEPTED
A8:    ACTIVE
A8A:   REVIEW_PENDING
A8B:   LOCKED pending A8A acceptance
A8C:   LOCKED pending A8B acceptance
A9-A14: LOCKED / FUTURE
```

A8 and A8A are not marked accepted by this document. Acceptance requires
a separate external-review closeout, exactly as A7's D106→D107→D108
pattern.
