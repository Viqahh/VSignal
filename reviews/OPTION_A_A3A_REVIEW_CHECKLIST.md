# Option A / A3A Review Checklist — Decision-Support Analysis Orchestration Core (`decision-support-analysis-v0.1`)

Starting reviewed HEAD: `ee45d1ab0692c2fa3671480b3095f24eb921e885` (A2/A2B
externally accepted, D82).

## Scope discipline
- [ ] No public FastAPI route added; `app/main.py` unmodified.
- [ ] No A3B (public HTTP boundary) started.
- [ ] No frontend implementation.
- [ ] No authentication (users/sessions/JWT/OAuth/login pages/tenant
      tables).
- [ ] No persistence migration or history feature.
- [ ] No change to any accepted A1/A2 implementation file —
      `app/explanations/context.py`/`app/chart_review/context.py` (and
      every other A1/A2 file) byte-for-byte unchanged (verified via
      `git diff`).
- [ ] No change to `app/market_data/`, `app/features/`, `app/signals/`,
      `app/risk/`, `app/persistence/`, `app/backtest/`,
      `services/engine/research/`, `app/api/`, `app/main.py`,
      `app/config.py`, or `apps/web/`.
- [ ] No accepted research evidence modified; no historical guard baseline
      SHA moved.
- [ ] No live Binance request. No live Gemini request.

## Package layout
- [ ] A3A orchestration confined to `services/engine/app/analysis/`
      (`__init__.py`/`errors.py`/`models.py`/`service.py`).
- [ ] No A3A orchestration logic inside `app/api/`, `app/features/`,
      `app/signals/`, `app/risk/`, `app/explanations/`, or
      `app/chart_review/`.
- [ ] Tests confined to `services/engine/tests/analysis/`.

## Frozen existing engines — reused, not reimplemented
- [ ] `app.features.calculate_features` called directly, unmodified.
- [ ] `app.signals.evaluate_signal` called directly, unmodified.
- [ ] `app.risk.evaluate_risk` called directly, unmodified, and only when a
      `ReferenceQuote` is present.
- [ ] `app.explanations.context.build_analysis_context` and
      `app.chart_review.context.build_chart_review_context` are the
      canonical builders actually invoked — no hand-constructed lookalike
      dictionary anywhere in `app/analysis/`.
- [ ] `FEATURE_VERSION`/`STRATEGY_VERSION`/`RISK_VERSION` and A1/A2 version
      constants are imported from their owning packages, never duplicated
      as literals.

## Trust boundary
- [ ] No Pydantic HTTP/request DTO in `app/analysis/` that would let a
      client submit price/candles/features/indicator values/technical
      score/signal strength/risk levels/market-data timestamps/provider
      metadata/version fields and have them become authoritative.
- [ ] `app/analysis/` has no HTTP parser at all.
- [ ] A structural test confirms no class in `app/analysis/` is named or
      shaped like a client-facing request DTO.
- [ ] The frozen future pattern (`public symbol/timeframe -> server loads
      authoritative candles -> A3A builds analysis`) is documented; the
      rejected pattern (client resubmits previously-returned analysis
      JSON as authoritative) is documented as never to be implemented.

## Trusted analysis input
- [ ] `build_analysis_snapshot()` takes a non-empty ordered sequence of
      trusted, normalized, closed `Candle` objects and an optional
      `ReferenceQuote` — no raw Binance array, no user-submitted current
      price.
- [ ] No network access anywhere in `app/analysis/`.
- [ ] `symbol`/`timeframe`/latest closed candle/`market_data_as_of` are
      all derived from the trusted candles themselves (the final/latest
      candle is the analysis candle; `market_data_as_of =
      latest_candle.fetched_at`).
- [ ] Internally inconsistent domain objects (mixed symbol/timeframe, a
      non-closed candle, a non-canonical symbol/timeframe, a
      chronological gap) are rejected, never silently normalized.
- [x] Every candle's `open_time`/`close_time`/`fetched_at` is mechanically
      required to be exact, timezone-aware UTC
      (`utcoffset() == timedelta(0)`) before a snapshot is built — a naive
      or non-zero-offset timestamp is rejected with `INVALID_MARKET_DATA`,
      never mutated/normalized (D84, Finding 1).
- [x] A successful `build_analysis_snapshot()` mechanically guarantees
      `build_analysis_context()`/`build_chart_review_context()` cannot
      later fail merely because of timestamp timezone validity (D84,
      Finding 1).

## `ReferenceQuote`
- [ ] Frozen, provider-neutral, minimal shape: `symbol`, `price: Decimal`,
      `source`, `as_of: datetime`.
- [ ] Price validated finite and strictly `> 0`.
- [ ] Symbol validated as exactly one of the canonical
      `SUPPORTED_SYMBOLS` — never case-normalized.
- [ ] `as_of` validated as a timezone-aware, exact UTC (`+00:00`)
      datetime.
- [ ] No "authoritative" flag settable by a caller.
- [ ] No Binance live-quote adapter implemented in A3A.
- [ ] No freshness/staleness threshold invented in A3A.

## Analysis pipeline
- [ ] Candle sequence validated through the existing `calculate_features`
      engine contract; `FeatureInputError`/`FeatureCalculationError`
      mapped to `InvalidMarketDataError`, never re-exposed as their raw
      type.
- [ ] Latest `FeatureRow` selected by alignment (`open_time`) to the
      latest closed candle.
- [ ] An unready latest `FeatureRow` raises `InsufficientFeatureHistoryError`
      before `evaluate_signal()` is ever consulted for a product-level
      decision.
- [ ] `evaluate_signal(latest_feature)` is called exactly once per
      snapshot.
- [ ] When a `ReferenceQuote` is present: symbol alignment is checked
      first (`MisalignedAnalysisInputError` on mismatch), then
      `evaluate_risk(signal, latest_feature, latest_candle, quote.price)`
      is called — regardless of whether `signal.direction` is already
      `NO_TRADE`.
- [ ] When no `ReferenceQuote` is present: `evaluate_risk` is never
      called; `candle.close`/a next-bar open/an image-extracted/
      user-entered price is never substituted as the reference entry.
- [ ] The A1 `AnalysisContext` and A2 `ChartReviewContext` are built from
      the exact same candle/features/signal object identity the pipeline
      itself produced.
- [ ] No AI provider call occurs anywhere in the pipeline.

## Product analysis models
- [ ] `DecisionSupportAnalysis` shaped as
      `contract_version`/`market_overview`/`technical_analysis`/
      `risk_scenario`/`versions`.
- [ ] `MarketOverview` carries `symbol`/`timeframe`/`latest_closed_candle`/
      `features`/`market_data_as_of`/`market_data_provider`.
- [ ] `TechnicalAnalysis.technical_bias` is exactly
      `SignalDecision.direction` (renamed, not recomputed).
- [ ] `TechnicalAnalysis.quality_notes` is exactly
      `SignalDecision.quality_reasons` (renamed, not recomputed).
- [ ] `TechnicalAnalysis` has no field named/labeled `confidence`,
      `win_probability`, or `profit_probability` anywhere.
- [ ] `SignalDecision.confidence` (always `None`) is never surfaced as a
      user-facing confidence score.
- [ ] The mandatory semantic disclosure (Technical Bias is deterministic
      technical analysis, not a validated future-profit probability) is
      preserved structurally (no probability-shaped field exists) and
      documented for the future UX layer.

## Risk scenario model
- [ ] Product-level `RiskScenarioStatus` frozen to exactly `AVAILABLE` /
      `UNAVAILABLE_NO_REFERENCE_ENTRY`.
- [ ] No quote -> `status=UNAVAILABLE_NO_REFERENCE_ENTRY`,
      `analysis_price=latest closed candle.close`, `reference_entry=None`,
      `entry_source=None`, `entry_as_of=None`, `decision=None`.
- [ ] Valid quote -> `status=AVAILABLE`,
      `analysis_price=latest closed candle.close`,
      `reference_entry=quote.price`, `entry_source=quote.source`,
      `entry_as_of=quote.as_of`, `decision=` the real `RiskDecision`.
- [ ] A risk-v0.1 filter (or a signal-level `NO_TRADE`) reducing
      `decision.direction` to `NO_TRADE` still yields product-level
      `status=AVAILABLE` when a quote existed, with `decision.risk_reasons`
      carrying why.
- [ ] `reference_entry` (the quote price actually considered) is proven
      distinct from `decision.entry` (`None` on any `NO_TRADE`) in at
      least one test.
- [ ] No second/alternate risk calculation invented anywhere in
      `app/analysis/`.

## A1 / A2 server-owned context
- [ ] `AnalysisBuildResult.build_analysis_context()` calls A1's own
      `build_analysis_context()` and mirrors its `risk=None`-on-`NO_TRADE`
      invariant rather than forwarding a `RiskDecision` A1 would reject.
- [x] `AnalysisBuildResult.build_chart_review_context()` calls A2's own
      `build_chart_review_context()`, using only this result's own
      trusted `recent_candles` — it has **no parameter that accepts a
      caller-supplied `Candle` tuple** (D84, Finding 2); an optional
      `max_recent_bars: int | None` may only shrink that trusted window,
      never substitute a different one.
- [ ] No image ever enters `app/analysis/`.
- [ ] Both context builders are proven to use the exact same
      candle/features/signal object identity in at least one test.

## Versioning
- [ ] `DECISION_SUPPORT_ANALYSIS_VERSION = "decision-support-analysis-v0.1"`
      defined exactly once, in `app/analysis/models.py`.
- [ ] `FEATURE_VERSION`/`STRATEGY_VERSION`/`RISK_VERSION` imported from
      their owning packages — no duplicated literal, no accidental drift.
- [ ] `DecisionSupportAnalysis.versions` makes every version explicit.
- [ ] No A1/A2 contract version, and no
      `PRODUCT_POSITIONING_VERSION`-equivalent, changed by this task.

## Error contract
- [ ] Exactly these stable codes exist:
      `EMPTY_MARKET_DATA`/`INVALID_MARKET_DATA`/
      `INSUFFICIENT_FEATURE_HISTORY`/`MISALIGNED_ANALYSIS_INPUT`/
      `INVALID_REFERENCE_QUOTE`/
      `EXPLANATION_CONTEXT_UNREPRESENTABLE_RISK_STATE` (D84).
- [ ] No stack trace, bare `repr()`, raw third-party error body, or secret
      ever appears in an `app.analysis` error message.
- [ ] No HTTP status assigned inside `app/analysis/errors.py`.

## No AI failure coupling
- [ ] Zero runtime dependency on `GEMINI_API_KEY`,
      `ExplanationProvider`, or `GeminiChartVisionProvider` availability
      anywhere in `app/analysis/`.
- [x] A structural guard proves no `google`/`fastapi`/`starlette`/
      `httpx`/`requests`/`aiohttp`/`app.persistence` import exists
      anywhere in `app/analysis/` — checked by full dotted module path,
      not by a collapsed "root" that a nested import like
      `app.persistence` could never match (D84, Finding 4).
- [ ] A structural guard proves no `research`/`ml_model`/
      `ml_economic_target`/`r2_dataset`/`r2_model` import exists anywhere
      in `app/analysis/`.
- [ ] The deterministic snapshot (`market_overview`/`technical_analysis`/
      `risk_scenario`) is fully built and returned before any A1/A2
      provider could ever be invoked — structurally, not merely by
      convention.

## External-review hardening round 1 (D84)
- [x] Finding 1 (mechanical UTC enforcement, P1): `_require_utc()` added
      to `service.py`, checking every candle's `open_time`/`close_time`/
      `fetched_at` before composing a snapshot, using the exact same
      semantic rule (`utcoffset() == timedelta(0)`) A1's/A2's own
      accepted context builders enforce. Naive and non-zero-offset
      (`+07:00`/`+08:00`) timestamps on every one of the three fields
      rejected with `INVALID_MARKET_DATA`; exact `+00:00` accepted; a
      successful snapshot proven to mechanically guarantee neither
      context builder can later fail on timezone validity.
      `app.market_data` was not modified.
- [x] Finding 2 (recent-candle window no longer overridable):
      `build_chart_review_context()`'s `recent_candles` parameter removed
      entirely (verified via `inspect.signature`); replaced with an
      optional `max_recent_bars: int | None` that can only take a suffix
      of `self.recent_candles`, never accept a caller-supplied `Candle`
      tuple. The old override test
      (`test_chart_review_context_accepts_explicit_recent_candles_
      override`) was deleted and replaced with signature/suffix/
      negative-rejection tests. Docs updated to no longer describe an
      accepted override.
- [x] Finding 3 (A1-integration compatibility guard, P1, no A1 change):
      `AnalysisBuildResult.build_analysis_context()` now detects
      `signal.direction != NO_TRADE AND risk_scenario.status == AVAILABLE
      AND risk_decision is not None AND risk_decision.entry is None` and
      raises the new stable `ExplanationContextUnrepresentableRiskStateError`
      (`EXPLANATION_CONTEXT_UNREPRESENTABLE_RISK_STATE`) instead of
      silently building a misleading A1 context. `app/explanations/` was
      **not modified** — confirmed via empty `git diff` against the
      starting HEAD. All four specified test cases are covered
      (accepted plan succeeds normally; a `STOP_TOO_WIDE` rejection also
      succeeds normally since risk-v0.1 sets `entry=entry_price` even on
      rejection; a synthetically-constructed unrepresentable state raises
      the new error without altering the deterministic snapshot; the
      no-quote and `NO_TRADE` A1 behaviors are unchanged).
      **Reachability note, reported honestly:** under the current,
      accepted `risk-v0.1` implementation, the exact "directional +
      quote + entry=None" combination this guard defends against is
      **not reachable** through the real `build_analysis_snapshot()`
      pipeline — `evaluate_risk()` sets `entry=entry_price` for every
      originally-directional candidate regardless of accept/reject
      (`ATR_TOO_SMALL`/`STOP_TOO_WIDE` both pass `entry=entry_price`
      explicitly); `entry` is `None` only when the signal was already
      `NO_TRADE`, which A3A already routes to A1's own `NOT_APPLICABLE`
      path, never through this guard. The guard is implemented exactly as
      specified anyway, as defense-in-depth for the integration boundary
      against any future `risk-v0.1` revision or a hand-constructed
      `AnalysisBuildResult`, and is tested via a synthetically modified
      result (`dataclasses.replace` + `RiskDecision.model_copy(update=
      {"entry": None})`), since the real pipeline cannot produce this
      input today.
- [x] Finding 4 (structural persistence guard fixed): the boundary test
      now inspects full dotted module paths
      (`_imported_modules()`/`_imports_app_persistence()`) instead of
      collapsing to a "root" — `import app.persistence`, `from
      app.persistence import X`, and `from app.persistence.foo import Y`
      are all correctly detected. A dedicated test
      (`test_persistence_guard_helper_actually_detects_persistence_
      imports`) exercises the helper directly against synthetic source
      snippets, including proving the *old* root-based check would have
      missed a nested `app.persistence` import, so this guard cannot
      silently regress back to its ineffective shape.
- [x] No live Binance/Gemini request made during this hardening pass.
- [x] A3A remains `REVIEW_PENDING` after this pass — not marked accepted.

## Offline tests
- [x] `tests/analysis/` covers every item in this checklist (65 tests, 45
      pre-hardening + 20 for D84).
- [x] All prior A0/A1/A2/research tests remain green, unmodified.
- [x] Full engine suite passes (see final report for exact counts).
- [x] `./.venv/bin/ruff check .` clean.
- [x] No `GEMINI_API_KEY`, no `VSIGNAL_TEST_DATABASE_URL` dependency, and
      no real network call anywhere in `tests/analysis/`.

## Documentation
- [ ] `docs/A3_DECISION_SUPPORT_API.md` created, documenting purpose,
      trust boundary, trusted input, `ReferenceQuote`, the pipeline, the
      product models, the risk-scenario table, A1/A2 context integration,
      versioning, the error contract, the no-AI-coupling guarantee, and
      the offline test strategy.
- [ ] `CURRENT_PHASE.md`, `docs/ROADMAP.md`, `docs/PRODUCT_ARCHITECTURE.md`,
      `docs/DECISIONS.md` (new decision entry), `docs/TESTING_STRATEGY.md`,
      `README.md` updated to mark A3 = `ACTIVE`, A3A = `REVIEW_PENDING`,
      A3B = `LOCKED / NEXT`.
- [ ] `prompts/OPTION_A_A3A_DECISION_SUPPORT_ORCHESTRATION_PROMPT.md`
      saved.
- [ ] Research status unchanged: R2C = `LOCKED / DO NOT RUN`; Phase 12B =
      `LOCKED / DO NOT RUN`; 2025 MODEL PERFORMANCE = `UNCONSUMED`; 2026
      EXTERNAL HOLDOUT = `UNTOUCHED`.

## Git
- [x] One separate commit on top of
      `ee45d1ab0692c2fa3671480b3095f24eb921e885`, message `feat: add
      decision support analysis core` (implementation), followed by this
      hardening commit, `fix: harden decision support analysis core`, on
      top of `c47a1e001a5fab238b7e71ed89b3f0dd534e73ff`.
- [x] Pushed to `origin/main`, no amend, no force push.
- [x] CI verified green.
- [x] `A3A` marked `REVIEW_PENDING` (not `DONE`/`ACCEPTED`) — this task
      does not itself constitute external acceptance.
