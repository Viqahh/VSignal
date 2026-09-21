# A8C — Trading-Style Risk + Analysis v2 — Implementation

Status: **DONE / ACCEPTED (A8C, D116).** Implemented (D114), externally
reviewed and hardened (D115), then **accepted** on that combined evidence
(D116) — final external review PASS, P0=0/P1=0/P2=0, no remaining A8C
implementation blocker. Implements exactly A8C of the accepted A8A
technical design (`docs/A8_EXPANDED_TIMEFRAME_TRADING_STYLE_DESIGN.md`),
on top of the accepted A8B foundation
(`docs/A8B_EXPANDED_TIMEFRAME_FOUNDATION.md`). Does not implement A9. D115
closed one external-review finding (P1: the style-horizon policy must be
mechanically immutable — see §4) with no semantic change beyond enforcing
the already-accepted frozen contract. **Accepting A8C completes A8 —
Expanded-Timeframe + Trading-Style Engine v2 — as a whole (D116), and
unlocks A9 — Multi-Strategy Engine + Deterministic Auto Router — as
`UNLOCKED / NEXT`** (not yet implemented).

Starting reviewed HEAD: `5b08b0c6195e7d1411354dfd7b7125f8edea6fa6` (A8B DONE
/ ACCEPTED, A8C UNLOCKED / NEXT — D113). D115 hardened this implementation
on top of D114's `833e0cff897aacdba9b15d78f1a582d336ea864d`. D116 accepted
the implementation on the D114+D115 evidence at head
`93eee7f1f3c8baad3d7f5e1c8b0b33e8d7478022`, CI run `35572221413` green on
both `engine` and `web`.

## 1. Signal-v0.2 compatibility port

`app/trading_modes/signal.py` implements `evaluate_signal_v2(row) ->
SignalDecision`, freezing `BASELINE_STRATEGY_VERSION_V2 =
"trend-baseline-v0.2"`. It ports the exact deterministic scoring
orchestration of the accepted `trend-baseline-v0.1`
(`app.signals.engine.evaluate_signal`) — same rule order, contribution
IDs/scores, RSI-extreme penalty, thresholds, `raw_score`/`technical_score`/
`signal_strength` formulas, and `NO_TRADE` reasons — reusing the accepted
immutable `app.signals.strategy.TREND_BASELINE_V0_1` configuration and the
accepted `app.signals.models` result types (`SignalDecision`,
`Contribution`, `Direction`, quality-reason constants) unmodified. It does
not call `app.signals.evaluate_signal()` (frozen to `features-v0.1`) and
does not import any legacy private `_...` helper as a shortcut — the
scoring orchestration is ported into this module's own private helpers.
No `TradingStyle` input enters technical scoring (`evaluate_signal_v2`'s
signature takes only a `FeatureRow`). This is the A8C compatibility port
required to prove parity with v0.1 on the original `M15`/`H1`/`H4` domain
— it is **not** an A9 `StrategyFamily` implementation.

## 2. Exact scoring parity evidence

`tests/trading_modes/test_signal_parity_v1.py` builds equivalent synthetic
candle sequences for `M15`/`H1`/`H4`, runs both
`app.signals.engine.evaluate_signal()` (over `features-v0.1` rows) and
`evaluate_signal_v2()` (over `features-v0.2` rows) on every aligned row,
and asserts exact `model_dump()` equality after removing only
`strategy_version`/`feature_version` — no approximate comparison, and at
least one row with non-trivial contributions is confirmed present. All
three timeframes pass exactly (see §9 for the pass count).

## 3. `RiskDecisionV2`

`app/trading_modes/risk.py` defines a new immutable Pydantic model,
`RiskDecisionV2`, preserving every shared risk-decision field from the
accepted v0.1 `RiskDecision` (`risk_version`/`strategy_version`/
`feature_version`/`symbol`/`timeframe`/`analysis_open_time`/
`candidate_direction`/`direction`/`analysis_price`/`entry`/`atr14`/
`structure_reference`/`structure_stop`/`minimum_stop`/`risk_distance`/
`max_allowed_risk_distance`/`stop`/`targets`/`signal_strength`/
`confidence`/`risk_reasons`, reusing the accepted `app.risk.models.Target`
and stable risk-reason constants
`SIGNAL_NOT_DIRECTIONAL`/`ATR_TOO_SMALL`/`STOP_TOO_WIDE`), while replacing
the legacy timeframe-derived identity with `trading_style: TradingStyle`
(always present, even for a `NO_TRADE`/non-actionable plan) and
`holding_horizon_seconds`/`expires_at` (both `None` for `NO_TRADE`/
non-actionable plans). `RiskDecisionV2` never carries a legacy `style` or
`horizon_bars` field.

## 4. Exact style horizons

Frozen `STYLE_HORIZON_SECONDS: Mapping[TradingStyle, int]`:

```
SCALPING   = 10800
DAY_TRADE  = 43200
SWING      = 432000
POSITION   = 2592000
```

**Hardened (D115, external-review finding P1):** this policy is a
read-only `MappingProxyType`-backed `Mapping`, not a mutable `dict` —
mirroring the accepted `risk-v0.1` precedent
(`app.risk.config`'s `TIMEFRAME_STYLE`/`TIMEFRAME_HORIZON_BARS`, both
exposed the same way). There is no reachable mutable backing dictionary,
so a caller cannot mutate `holding_horizon_seconds`/`expires_at`
production policy at runtime while `risk_version == "risk-v0.2"` remains
unchanged — a mutation-proof regression
(`test_style_horizon_policy_is_mechanically_immutable`) proves item
assignment raises `TypeError` and the four values are unchanged
afterward, then exercises a normal `SCALPING` plan to confirm
`holding_horizon_seconds == 10800`. The four values themselves are
unchanged by this hardening.

For an accepted actionable plan: `holding_horizon_seconds` = the selected
`TradingStyle`'s duration; `expires_at = analysis_candle.close_time +
timedelta(seconds=holding_horizon_seconds)`. For a `NO_TRADE`/non-
actionable plan: both are `None`. `trading_style` is always present and
never derived from `timeframe`. `evaluate_risk_v2()` reuses the accepted
immutable `app.risk.config.RISK_V0_1` configuration unmodified — the risk
geometry (`structure_buffer_atr=0.25`, `min_stop_atr=1.25`,
`max_stop_atr=3.0`, `tp1_r=2`/`tp2_r=3`/`tp3_r=4`) is not retuned. It does
not call `app.risk.evaluate_risk()` (frozen to `trend-baseline-v0.1`/
`features-v0.1`).

## 5. Exact canonical risk parity

`tests/trading_modes/test_risk_parity_v1.py` mechanically proves
`risk-v0.2` parity against `risk-v0.1` for the three original canonical
pairs (`M15`+`SCALPING`, `H1`+`DAY_TRADE`, `H4`+`SWING`), for both `BUY`
and `SELL`, comparing `candidate_direction`/`direction`/`entry`/`atr14`/
`structure_reference`/`structure_stop`/`minimum_stop`/`risk_distance`/
`max_allowed_risk_distance`/`stop`/`targets`/`risk_reasons` exactly, plus
`expires_at` exactly (the absolute horizon duration for these three pairs
is deliberately identical to v0.1's `horizon_bars * timeframe_duration`).
It also proves rejection-semantics parity
(`SIGNAL_NOT_DIRECTIONAL`/`ATR_TOO_SMALL`/`STOP_TOO_WIDE`) on
`H1`+`DAY_TRADE`. `tests/trading_modes/test_risk_v2.py` separately proves
all 4×7=28 Style×Timeframe combinations are independently valid runtime
input, with explicit `SCALPING`+`D1` (10800s) and `POSITION`+`M1`
(2,592,000s) examples — no combination is rejected solely for being
unconventional. See §9 for exact pass counts.

## 6. `decision-support-analysis-v0.2` composition

`app/trading_modes/analysis.py` freezes
`DECISION_SUPPORT_ANALYSIS_VERSION_V2 = "decision-support-analysis-v0.2"`
and implements `build_analysis_snapshot_v2(candles, *, trading_style,
reference_quote=None) -> AnalysisBuildResultV2`, mirroring the accepted
A3A `build_analysis_snapshot()` pipeline exactly:

```
trusted closed candles
-> calculate_features_v2
-> latest ready FeatureRow
-> evaluate_signal_v2
-> optional evaluate_risk_v2 (only trusted ReferenceQuote.price)
-> DecisionSupportAnalysisV2
```

It reuses the accepted, unmodified v1 domain primitives
(`ReferenceQuote`/`RiskScenarioStatus`/`MarketOverview`/
`TechnicalAnalysis`/`AnalysisVersions`) and the accepted, unmodified v1
analysis error classes (`EmptyMarketDataError`/`InvalidMarketDataError`/
`InsufficientFeatureHistoryError`/`MisalignedAnalysisInputError`) — their
semantics are still exactly correct for v2 — without modifying
`app/analysis/` at all. Two new v2-specific models were added:
`RiskScenarioV2` (same field names as `RiskScenario`, `decision` typed as
`RiskDecisionV2 | None`) and `DecisionSupportAnalysisV2` (`contract_version`/
`trading_style`/`market_overview`/`technical_analysis`/`risk_scenario`/
`versions`). `trading_style` is always top-level and present, even when
`risk_scenario` is `UNAVAILABLE_NO_REFERENCE_ENTRY` — it is the explicit
authoritative selected style, not a risk-derived fact. The authoritative
primary timeframe/symbol remain `market_overview.timeframe`/
`market_overview.symbol`; no duplicate top-level fields were added. No
A1/A2 context-builder methods exist on `AnalysisBuildResultV2` — A8 does
not integrate v2 with Gemini.

## 7. Version provenance

The v2 response's version field names are exactly
`contract_version`/`feature_version`/`strategy_version`/`risk_version` —
the same names the accepted v1 `AnalysisVersions` model already uses,
reused unmodified. No `baseline_strategy_version` field was introduced.
Values: `contract_version = "decision-support-analysis-v0.2"`,
`feature_version = "features-v0.2"`, `strategy_version =
"trend-baseline-v0.2"`, `risk_version = "risk-v0.2"`.

## 8. Authoritative `ReferenceQuote` trust boundary

A8C reuses the accepted, unmodified `app.reference_quotes.ReferenceQuoteService`
and `BinanceReferenceQuoteProvider` — no `ReferenceQuoteV2`, no new
provider, no fallback price source. The client never supplies an
authoritative `entry`/`current_price`/`reference_entry`/`stop`/target;
`candle.close`, a next-candle open, Gemini output, chart-image price, or a
user-entered value are never substituted as the authoritative risk entry.
When `ReferenceQuoteService.fetch_reference_quote()` returns `None`
(unavailable/rate-limited/stale/invalid — it never raises), the v2
analysis route still returns `200` when deterministic market analysis
itself is valid: `risk_scenario.status =
UNAVAILABLE_NO_REFERENCE_ENTRY`, `reference_entry`/`entry_source`/
`entry_as_of`/`decision` are all `None`, and `analysis_price` remains the
latest candle's `close`.

## 9. API v2 route/error contract

New sibling modules — `app/api/analysis_v2_service.py`
(`AnalysisV2HttpService`, composing only `TradingModeMarketDataService`,
`ReferenceQuoteService`, `build_analysis_snapshot_v2`, and an injectable
clock) and `app/api/analysis_v2.py` (`GET
/api/v2/analysis/{symbol}?timeframe=&trading_style=`) — registered
**only** through `app/main.py`. `app/api/analysis.py`,
`app/api/analysis_service.py`, and the two historical-guard-frozen
`app/api/__init__.py`/`app/api/market_data.py` are all untouched. `symbol`/
`timeframe`/`trading_style` are all canonicalized before any market-data
or reference-quote provider call, so an invalid value in any of the three
causes zero provider traffic (proven directly for all three). One
`reference_time` from the injected clock is used for both v2 candle
acquisition and reference-quote freshness evaluation. No `strategy` query
parameter exists.

Error contract (all sanitized, no traceback/raw provider body/secret ever
exposed): missing `timeframe`/`trading_style` → `422` (FastAPI's own
required-query-parameter validation); unsupported `symbol` → `400` /
`UNSUPPORTED_SYMBOL`; unsupported `timeframe` → `400` /
`UNSUPPORTED_TIMEFRAME`; unsupported `trading_style` → `400` /
`UNSUPPORTED_TRADING_STYLE` (a new stable, sanitized domain error mirroring
`UnsupportedTimeframe`'s shape); market-provider unavailable/rate-limited
→ the accepted `MarketDataError` HTTP semantics preserved unchanged; empty
market data → `503` / `EMPTY_MARKET_DATA`; insufficient feature history →
`503` / `INSUFFICIENT_FEATURE_HISTORY`; invalid market data (analysis
layer) → `502` / `INVALID_MARKET_DATA`; unexpected internal error →
sanitized `500` / `INTERNAL_ERROR`. `ReferenceQuote` unavailability is
never an HTTP error — it only degrades `risk_scenario`.

## 10. Explicit no-History / no-Gemini boundary

The v2 route never calls `sign_artifact(...)` and never emits the
`X-VSignal-History-Capture` header — proven directly even with a signing
key configured (`VSIGNAL_HISTORY_SIGNING_KEY` set via `monkeypatch`). A5
History does not gain a v2 artifact contract in A8. `app/api/analysis_v2.py`
and `app/trading_modes/analysis.py` import neither `app.explanations` nor
`app.chart_review` nor any Gemini provider code — no AI explanation or
chart review is generated by A8C. Accepted v1 History behavior
(`app/api/history.py`) is untouched.

## 11. v1 coexistence

`GET /api/v1/analysis/{symbol}` (`M15`/`H1`/`H4` only), A6 Scanner, A1/A2,
and A5 History all remain exactly as accepted — proven by an unmodified
run of the accepted v1 regression set (`tests/signals`, `tests/risk`,
`tests/analysis`, `tests/api/test_analysis.py`, `tests/api/test_scanner.py`,
`tests/api/test_history_capture_regression.py`) plus a direct coexistence
test exercising both `/api/v1/analysis/{symbol}` and
`/api/v2/analysis/{symbol}` against the same running `app` instance in one
test, confirming `feature_version = "features-v0.1"` on the v1 response
and `"features-v0.2"` on the v2 response. See §12 for exact counts.

## 12. Test evidence

New test files under `services/engine/tests/trading_modes/`
(`test_signal_v2.py`, `test_signal_parity_v1.py`, `test_risk_v2.py`,
`test_risk_parity_v1.py`, `test_analysis_v2.py`, plus the shared
`helpers_a8c.py` builder module — none of the accepted A8B test files were
modified) and `services/engine/tests/api/test_analysis_v2.py` (no accepted
v1 API test file was modified). Results:

- `ruff check app/trading_modes app/api/analysis_v2.py
  app/api/analysis_v2_service.py tests/trading_modes
  tests/api/test_analysis_v2.py` — all checks passed.
- `pytest -q tests/trading_modes tests/api/test_analysis_v2.py` — **186
  passed**.
- `pytest -q tests/signals tests/risk tests/analysis
  tests/api/test_analysis.py tests/api/test_scanner.py
  tests/api/test_history_capture_regression.py` — **399 passed** (accepted
  v1 regressions unaffected, unmodified).
- `pytest -q` (full engine suite, run once) — see `docs/DECISIONS.md`
  D114 for the exact count/result.

No network is used anywhere in the new test suites — every test overrides
the v2 market-data dependency, the v2 quote-service dependency, and the
injectable clock dependency with deterministic fakes/stubs.

## 13. Zero protected-research impact

`R2C = LOCKED / DO NOT RUN`; `Phase 12B = LOCKED / DO NOT RUN`;
`2025 MODEL PERFORMANCE = UNCONSUMED`; `2026 EXTERNAL HOLDOUT =
UNTOUCHED`. No research file was read, changed, regenerated, or consumed.
The historical research guard and its frozen-path list/baseline SHA are
unchanged; zero diff exists under every frozen legacy production path
(`app/market_data/`, `app/features/`, `app/signals/`, `app/risk/`,
`app/backtest/`, `app/persistence/`, `app/config.py`, `app/__init__.py`,
the accepted v1 `app/api/analysis.py`/`app/api/analysis_service.py`, and
the historical-guard-frozen `app/api/__init__.py`/`app/api/market_data.py`)
— `app/main.py`'s new-router registration and the new sibling
`app/api/analysis_v2*.py` files are the only intentional `app/api/`
changes. `pyproject.toml` is unchanged (no packaging edit was needed;
`app.trading_modes` was already registered by A8B). Binance calls made
during this implementation: 0. Gemini calls: 0.
