# Option A / A8C Review Checklist — Trading-Style Risk + Analysis v2 Implementation

Starting reviewed HEAD: `5b08b0c6195e7d1411354dfd7b7125f8edea6fa6` (A8B
externally accepted, D113). **Status: DONE / ACCEPTED (D116).** Final
external review result: PASS, P0=0/P1=0/P2=0, no remaining A8C
implementation blocker. Accepted head:
`93eee7f1f3c8baad3d7f5e1c8b0b33e8d7478022` (D115 hardening head). CI run
`35572221413` completed with both `engine` and `web` jobs green for that
exact head. Acceptance basis: D114 implementation
(`833e0cff897aacdba9b15d78f1a582d336ea864d`) + D115 external-review
hardening (`93eee7f1f3c8baad3d7f5e1c8b0b33e8d7478022`, style-horizon
policy immutability, see the "D115 external-review hardening" section
below) + D116 final acceptance (docs-only closeout, this checklist
update). **Accepting A8C completes A8 as a whole and unlocks A9.**

This is an implementation task. External review boxes below are left
unchecked where they require a reviewer, not the author, to confirm.

## Scope discipline
- [x] Only `services/engine/app/trading_modes/` (extended),
      `services/engine/app/api/analysis_v2.py` (new),
      `services/engine/app/api/analysis_v2_service.py` (new),
      `services/engine/app/main.py` (intentional runtime registration),
      `services/engine/tests/trading_modes/` (extended), and
      `services/engine/tests/api/test_analysis_v2.py` (new) were changed
      in executable/test scope.
- [x] No accepted v1 API test file (`tests/api/test_analysis.py`,
      `tests/api/test_scanner.py`, `tests/api/test_history_capture_regression.py`)
      was modified.
- [x] No accepted A8B test file under `tests/trading_modes/` was modified
      (new A8C-specific files only, plus a new non-test `helpers_a8c.py`
      builder module).
- [x] No CI/workflow file changed.
- [x] No migration added or modified.
- [x] No `pyproject.toml` change (A8B already registered `app.trading_modes`).
- [x] Zero diff under `services/engine/app/market_data/`,
      `services/engine/app/features/`, `services/engine/app/signals/`,
      `services/engine/app/risk/`, `services/engine/app/backtest/`,
      `services/engine/app/persistence/`, `services/engine/app/config.py`,
      `services/engine/app/__init__.py`,
      `services/engine/app/api/analysis.py`,
      `services/engine/app/api/analysis_service.py`,
      `services/engine/app/api/__init__.py`,
      `services/engine/app/api/market_data.py`,
      `services/engine/alembic/`, `services/engine/research/`,
      `apps/web/`, and `.github/` (verified via `git diff --stat` against
      the starting HEAD).
- [x] No live Binance request. No live Gemini request. No research file
      read or touched; no previously-protected research result consumed.
- [x] No A9 scope implemented (no `StrategyFamily`, no `AUTO`, no Scanner
      expansion, no Gemini v2, no History v2, no `backtest-v0.2`, no
      forward outcome tracking, no Performance UI, no frontend selector).

## Starting state
- [x] `git status --short` was clean and `git rev-parse HEAD` exactly
      equaled `5b08b0c6195e7d1411354dfd7b7125f8edea6fa6` before any edit.

## A0–A8B preserved
- [x] A0–A7, A8A, and A8B status/acceptance text is unchanged in
      substance (all remain `DONE / ACCEPTED`).
- [x] `docs/A8_EXPANDED_TIMEFRAME_TRADING_STYLE_DESIGN.md` and
      `docs/A8B_EXPANDED_TIMEFRAME_FOUNDATION.md` (the accepted A8A/A8B
      documents) are not modified by this implementation slice.
- [x] No accepted decision entry in `docs/DECISIONS.md` was rewritten;
      only a new D114 entry was appended.

## Package extension
- [x] The already-accepted flat `app/trading_modes/` package was extended
      with exactly three new modules (`signal.py`/`risk.py`/`analysis.py`)
      — no nested subpackage introduced.
- [x] `acquisition.py`/`features.py` (accepted A8B) were not redesigned.
- [x] `domain.py` gained only style validation (`UnsupportedTradingStyle`,
      `validate_trading_style`) — the accepted `TradingStyle` enum itself
      is unchanged.

## Trading-style validation
- [x] `validate_trading_style()` accepts a `TradingStyle` directly or a
      string normalized for whitespace/case, matching
      `validate_timeframe_v2()`'s discipline.
- [x] `UnsupportedTradingStyle` carries a stable `code =
      "UNSUPPORTED_TRADING_STYLE"` and `http_status = 400`.
- [x] No compatibility matrix, no recommended-timeframe rejection, no
      style-to-timeframe normalization, no timeframe-to-style derivation
      — mechanically tested (all 28 combinations independently valid).

## Signal-v0.2
- [x] `BASELINE_STRATEGY_VERSION_V2 = "trend-baseline-v0.2"` frozen.
- [x] `evaluate_signal_v2()` reuses the accepted immutable
      `TREND_BASELINE_V0_1` configuration and the accepted
      `app.signals.models` result types unmodified — no threshold literal
      duplicated/retuned.
- [x] Does not call `app.signals.evaluate_signal()` and does not import
      any legacy private `_...` helper as a shortcut — the scoring
      orchestration is ported into `trading_modes/signal.py`'s own
      private helpers, preserving rule order/contribution IDs/scores/RSI
      penalty/thresholds/raw_score/technical_score/signal_strength/
      NO_TRADE reasons exactly.
- [x] Input contract preserved: `feature_version` must equal
      `features-v0.2`; canonical symbol/timeframe required; non-ready
      features yield `FEATURES_NOT_READY`; ready numeric fields must be
      finite.
- [x] No `TradingStyle` input enters technical scoring — mechanically
      tested via `evaluate_signal_v2`'s own signature (`row` only).

## Signal v0.1 parity gate (mandatory)
- [x] For equivalent M15/H1/H4 inputs, `direction`/`raw_score`/
      `technical_score`/`signal_strength`/`contributions`/
      `quality_reasons` match exactly between v1 and v2 paths (exact
      `model_dump()` equality after removing only
      `feature_version`/`strategy_version`) — no approximate comparison.
- [x] The test confirms at least one row with non-trivial contributions
      is present.

## Risk-v0.2 version / geometry
- [x] `RISK_VERSION_V2 = "risk-v0.2"` frozen.
- [x] Risk geometry reused unretuned from the accepted immutable
      `RISK_V0_1` (`structure_buffer_atr=0.25`/`min_stop_atr=1.25`/
      `max_stop_atr=3.0`/`tp1_r=2`/`tp2_r=3`/`tp3_r=4`) — mechanically
      tested by direct value assertion.
- [x] Does not call `app.risk.evaluate_risk()`; `risk-v0.1` remains
      frozen.

## `RiskDecisionV2`
- [x] All required shared fields present
      (`risk_version`/`strategy_version`/`feature_version`/`symbol`/
      `timeframe`/`analysis_open_time`/`candidate_direction`/`direction`/
      `analysis_price`/`entry`/`atr14`/`structure_reference`/
      `structure_stop`/`minimum_stop`/`risk_distance`/
      `max_allowed_risk_distance`/`stop`/`targets`/`signal_strength`/
      `confidence`/`risk_reasons`), reusing `app.risk.models.Target` and
      stable risk-reason constants.
- [x] `trading_style: TradingStyle` present; no legacy `style` or
      `horizon_bars` field — mechanically tested via
      `RiskDecisionV2.model_fields`.
- [x] `holding_horizon_seconds`/`expires_at` present, both `None` for
      `NO_TRADE`.

## Style horizons
- [x] Exact frozen values mechanically tested: SCALPING=10800,
      DAY_TRADE=43200, SWING=432000, POSITION=2592000.
- [x] `holding_horizon_seconds` = selected style's duration for an
      accepted plan; `expires_at = analysis_candle.close_time +
      timedelta(seconds=holding_horizon_seconds)` — mechanically tested.
- [x] `trading_style` always present, including for `NO_TRADE` —
      mechanically tested.
- [x] Never derived from `timeframe` — mechanically tested via all-28
      combination coverage.
- [x] (D115) The policy is exposed as a read-only `MappingProxyType`-backed
      `Mapping`, not a mutable `dict`, with no reachable mutable backing
      dictionary — mechanically tested (item assignment raises `TypeError`,
      values unchanged afterward).

## `evaluate_risk_v2`
- [x] Required v2 contract checks present: `strategy_version ==
      trend-baseline-v0.2`; `feature_version == features-v0.2` on both
      signal and features.
- [x] Canonical v2 timeframe validation used (not legacy
      `validate_timeframe`).
- [x] v0.1 alignment/integrity discipline preserved exactly (symbol
      equality, timeframe equality, open-time alignment, exact UTC
      timestamps, closed analysis candle, finite positive Decimal entry,
      ready directional FeatureRow, finite ATR/structure fields) —
      mechanically tested via wrong-version-rejection cases.
- [x] Shared risk-reason semantics preserved
      (`SIGNAL_NOT_DIRECTIONAL`/`ATR_TOO_SMALL`/`STOP_TOO_WIDE`).
- [x] No style/timeframe compatibility check exists.

## Risk parity — mandatory
- [x] Exact parity mechanically proven for M15+SCALPING/H1+DAY_TRADE/
      H4+SWING, both BUY and SELL, across candidate_direction/direction/
      entry/atr14/structure_reference/structure_stop/minimum_stop/
      risk_distance/max_allowed_risk_distance/stop/TP1-3 price+rr/
      risk_reasons.
- [x] `expires_at` matches exactly for these three canonical pairs.
- [x] Rejection-semantics parity proven for SIGNAL_NOT_DIRECTIONAL/
      ATR_TOO_SMALL/STOP_TOO_WIDE on H1+DAY_TRADE.
- [x] Allowed intentional differences confirmed as the only differences
      (risk_version; style/trading_style field name; horizon_bars/
      holding_horizon_seconds field name; model class identity).

## All 28 runtime combinations
- [x] A cheap deterministic risk-level test covers all 4×7=28
      combinations, all accepted as valid input.
- [x] SCALPING+D1 explicitly uses 10800 seconds; POSITION+M1 explicitly
      uses 2592000 seconds — mechanically tested.
- [x] No combination rejected solely for being unconventional.

## Analysis-v0.2 domain
- [x] `DECISION_SUPPORT_ANALYSIS_VERSION_V2 = "decision-support-analysis-v0.2"`
      frozen.
- [x] Reuses accepted, unmodified `ReferenceQuote`/`RiskScenarioStatus`/
      `MarketOverview`/`TechnicalAnalysis`/`AnalysisVersions` — `app/analysis/`
      files are not modified.
- [x] `RiskScenarioV2` (same field names as `RiskScenario`, `decision:
      RiskDecisionV2 | None`) and `DecisionSupportAnalysisV2`
      (`contract_version`/`trading_style`/`market_overview`/
      `technical_analysis`/`risk_scenario`/`versions`) are the only new
      v2-specific models.
- [x] Authoritative primary timeframe remains `market_overview.timeframe`;
      authoritative symbol remains `market_overview.symbol`; no duplicate
      top-level fields.
- [x] `trading_style` is top-level and present even when `risk_scenario`
      is unavailable — mechanically tested.

## Version provenance
- [x] Field names remain exactly `contract_version`/`feature_version`/
      `strategy_version`/`risk_version` — mechanically tested; no
      `baseline_strategy_version` field exists anywhere in the response.

## `build_analysis_snapshot_v2`
- [x] Pipeline matches the accepted A3A pipeline exactly, parameterized
      for v2: candles → `calculate_features_v2` → latest ready
      `FeatureRow` → `evaluate_signal_v2` → optional `evaluate_risk_v2`
      (only trusted `ReferenceQuote.price`) → `DecisionSupportAnalysisV2`.
- [x] No A1/A2 context-builder method exists on `AnalysisBuildResultV2`.
- [x] v1 analysis integrity semantics preserved: empty candles → explicit
      error; exact UTC candle timestamps required; latest feature/candle
      alignment enforced; insufficient readiness → explicit error;
      `ReferenceQuote` symbol misalignment → explicit error; deterministic
      technical result survives a missing reference quote — all
      mechanically tested.
- [x] Reuses accepted stable analysis error classes/codes.

## Authoritative reference entry
- [x] Reuses `app.reference_quotes.ReferenceQuoteService` and
      `BinanceReferenceQuoteProvider` unmodified — no `ReferenceQuoteV2`,
      no new provider, no fallback price source.
- [x] Client-supplied entry/current_price/reference_entry/stop/targets
      are never trusted — mechanically tested via extra-query-param
      regression at the API layer.
- [x] `candle.close`/next-candle-open/Gemini output/chart-image price/
      user-entered value never substituted as authoritative entry —
      mechanically tested.
- [x] Unusable quote → `200` with deterministic analysis still returned,
      `risk_scenario.status = UNAVAILABLE_NO_REFERENCE_ENTRY`,
      `reference_entry`/`entry_source`/`entry_as_of`/`decision` all
      `None`, `analysis_price` remains latest `candle.close` — mechanically
      tested.

## Style independence
- [x] A deterministic regression (same symbol/timeframe/candle
      history/reference quote, different `TradingStyle`) proves identical
      features/technical_bias/technical_score/signal_strength/
      contributions/quality_notes/reference entry/risk geometry before
      horizon metadata — present at both the `trading_modes`-module level
      and the API level.
- [x] Only `trading_style`/`holding_horizon_seconds`/`expires_at` differ
      between the two runs.

## V2 HTTP service
- [x] `AnalysisV2HttpService` composes only
      `TradingModeMarketDataService`, `ReferenceQuoteService`,
      `build_analysis_snapshot_v2`, and an injectable clock.
- [x] `symbol`/`timeframe`/`trading_style` are canonicalized before any
      provider call — mechanically tested (zero provider calls for each
      of the three invalid-input cases).
- [x] One `reference_time` from the injected clock used for both
      acquisition and quote-freshness evaluation.
- [x] Default production clock is `datetime.now(tz=UTC)`.
- [x] No Gemini, no DB, no History, no `strategy` parameter.

## V2 HTTP route
- [x] `GET /api/v2/analysis/{symbol}` with required query inputs
      `timeframe`/`trading_style`; no `strategy` query parameter.
- [x] Registered only through `app/main.py`.
- [x] `app/api/analysis.py`/`app/api/analysis_service.py`/
      `app/api/__init__.py`/`app/api/market_data.py` are not edited.

## V2 dependencies
- [x] Market history dependency constructs `BinanceSpotProvider` against
      `settings.binance_base_url` → `TradingModeMarketDataService`, closed
      after request completion.
- [x] Reference quote dependency constructs `BinanceReferenceQuoteProvider`
      against the same `settings.binance_base_url` →
      `ReferenceQuoteService`, closed after request completion.
- [x] Neither provider was redesigned; the legacy `MarketDataService` is
      not used for v2.

## HTTP error contract
- [x] Missing `timeframe`/`trading_style` → `422` — mechanically tested.
- [x] Unsupported `symbol`/`timeframe`/`trading_style` → `400` with the
      correct stable code — mechanically tested.
- [x] Market provider unavailable/rate-limited → accepted `MarketDataError`
      HTTP semantics preserved — mechanically tested.
- [x] Empty market data → `503`/`EMPTY_MARKET_DATA`; insufficient feature
      history → `503`/`INSUFFICIENT_FEATURE_HISTORY`; invalid market data
      (analysis layer) → `502`/`INVALID_MARKET_DATA` — mechanically
      tested, distinguished from the market-data-provider-layer
      `MarketDataInvalid` (`502`/`MARKET_DATA_INVALID`, also tested).
- [x] Unexpected internal error → sanitized `500`/`INTERNAL_ERROR`, no
      traceback/raw body — mechanically tested.
- [x] `ReferenceQuote` unavailability is not an HTTP error.

## Trust boundary tests
- [x] Client-authored lookalike values
      (current_price/reference_entry/entry/stop/tp1/risk_version/
      feature_version/strategy_version/technical_score/signal_strength/
      strategy=AUTO) are proven not to alter authoritative output.
- [x] A8 has no client strategy selector — proven directly (no `strategy`
      key in the response, `strategy_version` unaffected by a
      `strategy=AUTO` query value).

## No History v2 in A8
- [x] The v2 route does not call `sign_artifact(...)` and never emits
      `X-VSignal-History-Capture` — proven even with a signing key
      configured via `monkeypatch`.
- [x] v1 History behavior is not modified.

## No AI v2
- [x] `app/api/analysis_v2.py` and `app/trading_modes/analysis.py` import
      neither `app.explanations` nor `app.chart_review` nor Gemini
      provider code.

## API test coverage
- [x] `tests/api/test_analysis_v2.py` created; no accepted v1 API test
      modified; every `TestClient` test overrides the market-data,
      quote-service, and clock dependencies.
- [x] Coverage includes every item listed in the A8C implementation
      prompt's §26 checklist (success shape, exact provenance,
      authoritative top-level trading_style, all seven timeframes, style
      normalization, unconventional combinations, missing
      timeframe/style 422, invalid timeframe/style/symbol zero provider
      calls, available/unavailable quote, candle.close never becomes
      reference_entry, style independence, ignored fake authoritative
      values, non-authoritative strategy query, no History capture,
      sanitized errors, v1/v2 router coexistence).

## `trading_modes` test coverage
- [x] `test_signal_v2.py`, `test_signal_parity_v1.py`, `test_risk_v2.py`,
      `test_risk_parity_v1.py`, `test_analysis_v2.py` created under
      `tests/trading_modes/`, plus the shared non-test `helpers_a8c.py`
      builder module; no accepted A8B test file modified.
- [x] No network used anywhere in the new test suites.

## V1 coexistence regression
- [x] `pytest -q tests/signals tests/risk tests/analysis
      tests/api/test_analysis.py tests/api/test_scanner.py
      tests/api/test_history_capture_regression.py` run unchanged, all
      passing, with no accepted test modified.
- [x] `GET /api/v1/analysis/{symbol}` (M15/H1/H4 only), A6 Scanner, A1/A2,
      and History v1 behavior all proven unaffected.

## Mechanical validation
- [x] `ruff check` over all new/changed executable and test files — all
      checks passed.
- [x] `pytest -q tests/trading_modes tests/api/test_analysis_v2.py` — see
      `docs/DECISIONS.md` D114 for the exact count.
- [x] `pytest -q` (full engine suite, run once) — see `docs/DECISIONS.md`
      D114 for the exact result.
- [x] `git diff --check` / `git diff --name-only` / `git status --short`
      run from the repo root.
- [x] Zero diff proven under every frozen legacy production path plus
      the two accepted v1 API files, `services/engine/research/`,
      `services/engine/pyproject.toml`, `apps/web/`, and `.github/`.

## Research isolation
- [x] `R2C = LOCKED / DO NOT RUN`, `Phase 12B = LOCKED / DO NOT RUN`,
      `2025 MODEL PERFORMANCE = UNCONSUMED`, `2026 EXTERNAL HOLDOUT =
      UNTOUCHED` all restated unchanged.
- [x] No protected research result was read in A8C.
- [x] No historical guard baseline SHA moved.

## Final state
- [x] `docs/DECISIONS.md`, `docs/ROADMAP.md`, and `CURRENT_PHASE.md`
      stated **A8C = REVIEW_PENDING** (not accepted), **A8 = ACTIVE**
      (not `DONE`), and **A9 = LOCKED** (not started) through D115. As of
      D116, all three now state **A8C = DONE / ACCEPTED**, **A8 = DONE /
      ACCEPTED**, and **A9 = UNLOCKED / NEXT**.
- [x] No document in the D114/D115 tasks claimed A8C was accepted, that
      A8 was complete, or that any A9 runtime feature existed yet; no A9
      runtime implementation was started during the D116 acceptance
      closeout either.
- [x] *(external review, D116)* Confirmed the implementation and
      evidence above are sufficient for A8C acceptance — completed in
      this closeout.

## D115 external-review hardening (finding P1)

A first external review of the D114 A8C implementation found one
contract-integrity gap (P0=0, P1=1, P2=0), closed in one consolidated
docs/status + narrow-code hardening pass. See `docs/DECISIONS.md` D115
and the design doc's own D115 annotation (§4) for full detail.

- [x] **Finding P1** — `STYLE_HORIZON_SECONDS` was a plain mutable
      `dict[TradingStyle, int]`, violating the accepted A8 contract that
      the v0.2 `TradingStyle` holding-horizon values are a frozen runtime
      policy: a caller could mutate the mapping after import and change
      `holding_horizon_seconds`/`expires_at` while `risk_version ==
      "risk-v0.2"` stayed unchanged, breaking reproducibility/version
      integrity.
- [x] **Fix** — `services/engine/app/trading_modes/risk.py` now exposes
      `STYLE_HORIZON_SECONDS: Mapping[TradingStyle, int] =
      MappingProxyType({...})`, mirroring the accepted `risk-v0.1`
      precedent (`app.risk.config`'s `TIMEFRAME_STYLE`/
      `TIMEFRAME_HORIZON_BARS`, both exposed the same way). No reachable
      mutable backing dictionary exists.
- [x] **Mutation-proof regression** —
      `test_style_horizon_policy_is_mechanically_immutable`
      (`tests/trading_modes/test_risk_v2.py`) proves item assignment
      raises `TypeError`, the four values remain unchanged afterward (no
      manual test-teardown restoration — the mutation was impossible in
      the first place), and a normal `SCALPING` plan still evaluates to
      `holding_horizon_seconds == 10800`.
- [x] The four horizon values themselves are unchanged: `SCALPING=10800`,
      `DAY_TRADE=43200`, `SWING=432000`, `POSITION=2592000`.
- [x] No semantic change beyond enforcing the already-accepted frozen
      contract — `RiskDecisionV2` fields, the expiry formula, risk
      geometry, `TradingStyle`/timeframe semantics, and all four version
      identities (`risk_version`/`strategy_version`/`feature_version`/
      `contract_version`) are all unchanged.
- [x] Zero diff against the D114 head for every frozen legacy production
      path, the two accepted v1 API files, `services/engine/research/`,
      `services/engine/pyproject.toml`, `apps/web/`, and `.github/` — the
      only executable/test changes are
      `services/engine/app/trading_modes/risk.py` and
      `services/engine/tests/trading_modes/test_risk_v2.py`.
- [x] One consolidated hardening commit directly on
      `833e0cff897aacdba9b15d78f1a582d336ea864d`
      (`fix: freeze A8C style horizon policy`), pushed to `origin/main`.
- [x] `A8C` remained `REVIEW_PENDING` — **no acceptance decision was made
      in this hardening task.** `A8` remained `ACTIVE`, not `DONE`. `A9`
      remained `LOCKED`, not started.

## D116 final acceptance closeout

- [x] D114 implementation evidence: `docs/DECISIONS.md` D114,
      `833e0cff897aacdba9b15d78f1a582d336ea864d`.
- [x] D115 hardening evidence: `docs/DECISIONS.md` D115,
      `93eee7f1f3c8baad3d7f5e1c8b0b33e8d7478022`, style-horizon policy
      immutability finding (P1) closed (see above).
- [x] Final external review result: **PASS** — P0=0, P1=0, P2=0, no
      remaining A8C implementation blocker.
- [x] Exact accepted A8C head: `93eee7f1f3c8baad3d7f5e1c8b0b33e8d7478022`.
- [x] CI run `35572221413` for that exact head: `engine` = completed /
      success; `web` = completed / success; overall conclusion =
      success.
- [x] Docs-only closeout commit made directly on the D115 head; no
      executable/test/pyproject/API/CI/config/research file changed;
      zero diff under `services/engine/app/`, `services/engine/tests/`,
      `services/engine/pyproject.toml`, `services/engine/research/`,
      `services/engine/alembic/`, `apps/web/`, `.github/`.
- [x] D109–D115 commits/history not amended or rewritten.
- [x] **A8C = DONE / ACCEPTED.** Accepting A8C completes **A8 —
      Expanded-Timeframe + Trading-Style Engine v2 — DONE / ACCEPTED**
      as a whole (A8A + A8B + A8C all accepted). **A9 — Multi-Strategy
      Engine + Deterministic Auto Router — UNLOCKED / NEXT** (not yet
      implemented). A10–A14 remain `LOCKED / FUTURE`. Research isolation
      (R2C, Phase 12B, 2025 model performance, 2026 external holdout)
      unchanged. Binance requests = 0. Gemini requests = 0.
