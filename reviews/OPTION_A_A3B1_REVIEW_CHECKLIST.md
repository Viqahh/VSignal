# Option A / A3B1 Review Checklist — Deterministic Decision-Support Analysis HTTP Boundary

Starting reviewed HEAD: `d8bb5a1f1ce2110d327e62d232bebc396fceb809` (A3A
externally accepted, D85).

## Scope discipline
- [ ] Executable changes limited to `services/engine/app/api/` and
      `services/engine/app/main.py`, plus tests/docs.
- [ ] No change to any accepted A3A/A1/A2/frozen engine file —
      `app/analysis/`, `app/features/`, `app/signals/`, `app/risk/`,
      `app/explanations/`, `app/chart_review/`, `app/persistence/`,
      `app/backtest/`, `services/engine/research/` all byte-for-byte
      unchanged (verified via `git diff`).
- [ ] `app/config.py` unchanged; `apps/web/` unchanged.
- [ ] No accepted research evidence modified; no historical guard
      baseline SHA moved.
- [ ] No live Binance request. No live Gemini request.
- [ ] No persistence write, DB migration, user, session, JWT, API key, or
      tenant ID added.
- [ ] No CORS/security/deployment configuration added beyond what the
      endpoint needs to function locally.

## Endpoint
- [ ] `GET /api/v1/analysis/{symbol}?timeframe=...` implemented in
      `services/engine/app/api/analysis.py`.
- [ ] Only public selection parameters (`symbol` path param,
      `timeframe` query param) are accepted — no `candles`, current
      price, indicators, technical score, signal strength, Technical
      Bias, risk entry/stop/targets, provider, timestamps, or
      feature/strategy/risk version accepted from the client.
- [ ] No separate `style` parameter introduced; the accepted engines'
      own timeframe -> style semantics remain authoritative.
- [ ] `response_model=DecisionSupportAnalysis` — the actual accepted A3A
      model, never a hand-constructed lookalike response dictionary.
- [ ] Registered in `app/main.py` via `app.include_router(analysis_router)`.
- [ ] Existing `/health` and `/api/v1/market-data/...` continue to work
      unchanged.

## Server-owned market-data acquisition
- [ ] The route/service calls `app.market_data.service.MarketDataService`
      — never `app.features`/`app.signals`/`app.risk` directly from
      request data, and never a hand-rolled Binance call.
- [ ] `app.market_data.binance.BinanceSpotProvider` is reused via the
      existing `app.api.market_data.get_service` dependency — no second
      provider/httpx client construction per layer.
- [ ] A frozen operational constant (`ANALYSIS_HISTORY_BARS = 140`,
      intentionally above `features-v0.1`'s EMA100-bound warm-up
      requirement) plus a small margin determines the requested history
      window.
- [ ] The requested time window is computed from
      `app.market_data.symbols.TIMEFRAME_SECONDS` — no duplicated
      timeframe-second literal.
- [ ] `A3B1` does not construct or mutate any `Candle` object itself —
      `MarketDataService` owns normalization, canonical symbol/timeframe
      handling, parsing, gap validation, and closed-candle filtering.
- [ ] Only candles `MarketDataService` itself returns (already filtered
      to closed) reach `build_analysis_snapshot()`.

## Clock / testability
- [ ] One injectable server-clock dependency (`get_clock`) controls
      `reference_time` — no bare `datetime.now()` scattered through the
      route/service.
- [ ] Production default is `datetime.now(tz=UTC)`
      (`app.api.analysis_service.default_clock`).
- [ ] Tests override the clock dependency with a fixed UTC datetime.
- [ ] The same `reference_time` controls the requested market-data
      range, `MarketDataService`'s own `reference_time` parameter, and
      closed-candle filtering semantics — all three derive from one
      value.
- [ ] No wall-clock sleep anywhere in the implementation or its tests.

## A3A reuse
- [ ] `app.analysis.build_analysis_snapshot()` is the only entry point
      into A3A — never a hand-rolled feature/signal/risk composition in
      `app/api/`.
- [ ] `reference_quote=None` is passed on every A3B1 request — no
      concrete `ReferenceQuote` source exists in this slice.
- [ ] `app/analysis/` (and every other accepted A1/A2/engine package) is
      byte-for-byte unchanged.

## Response
- [ ] The JSON response retains `contract_version`,
      `market_overview{symbol,timeframe,latest_closed_candle,features,
      market_data_as_of,market_data_provider}`,
      `technical_analysis{technical_bias,technical_score,signal_strength,
      contributions,quality_notes}`,
      `risk_scenario{status,analysis_price,reference_entry,entry_source,
      entry_as_of,decision}`, and `versions`.
- [ ] `signal_strength` is never renamed to `confidence`/`probability`/
      `win_rate`/`win_probability` anywhere in the response.
- [ ] No predictive-confidence field is added anywhere in the response
      shape.

## Risk behavior in A3B1
- [ ] Every successful request calls `build_analysis_snapshot(candles,
      reference_quote=None)`.
- [ ] `risk_scenario.status == "UNAVAILABLE_NO_REFERENCE_ENTRY"`,
      `reference_entry is None`, `entry_source is None`,
      `entry_as_of is None`, `decision is None` on every A3B1 response.
- [ ] `candle.close` is never substituted as `reference_entry` — proven
      by asserting `analysis_price == str(candle.close)` while
      `reference_entry is None` in the same response.
- [ ] No live/incomplete/next candle is used; no AI provider is called
      for price; no user-submitted current price is accepted; no Binance
      quote adapter is introduced in this task.

## Error contract
- [ ] Public error responses use the existing stable shape
      `{"detail": {"code": ..., "message": ...}}`.
- [ ] No stack trace, `repr(exception)`, raw Binance body, raw `httpx`
      error, secret/env value, or internal filesystem path ever appears
      in a response.
- [ ] `MarketDataError` subclasses map via their own existing
      `exc.http_status`/`exc.code` (reused, not reimplemented).
- [ ] A3A `AnalysisError` codes map to:
      `EMPTY_MARKET_DATA` -> 503, `INSUFFICIENT_FEATURE_HISTORY` -> 503,
      `INVALID_MARKET_DATA` -> 502, `MISALIGNED_ANALYSIS_INPUT` -> 500,
      `INVALID_REFERENCE_QUOTE` -> mapped safely though not normally
      reachable, `EXPLANATION_CONTEXT_UNREPRESENTABLE_RISK_STATE` ->
      mapped safely though not reachable (this route never calls
      `AnalysisBuildResult.build_analysis_context()`).
- [ ] An unexpected internal exception returns a generic sanitized 500
      (`{"code": "INTERNAL_ERROR", ...}`) — never `str(exception)`,
      the exception type name, or a traceback.

## Provider failure
- [ ] A Binance candle-acquisition failure returns the appropriate
      sanitized `MarketDataError`-derived HTTP failure — never a
      fabricated stale/synthetic analysis, never a Gemini fallback,
      never a second-exchange fallback.

## Resource lifecycle
- [ ] `BinanceSpotProvider`/its `httpx` client is closed after the
      request via the existing `get_service` generator dependency's
      `finally: provider.close()` — reused directly, not duplicated.
- [ ] No new `httpx.Client` is constructed per internal layer
      (`AnalysisHttpService` takes an already-constructed
      `MarketDataService`, never builds its own provider).

## No AI in A3B1
- [ ] No runtime reference to `ExplanationService`,
      `GeminiExplanationProvider`, `ChartReviewService`, or
      `GeminiChartVisionProvider` anywhere in `app/api/analysis.py` or
      `app/api/analysis_service.py`.
- [ ] No `GEMINI_API_KEY` dependency; no chart image accepted; no AI
      status field anywhere in the response.

## No persistence / auth yet
- [ ] No analysis-history write; no DB migration; no user/session/JWT/
      API-key/tenant-ID concept introduced.

## Offline tests
- [ ] `tests/api/` covers every item in this checklist.
- [ ] `tests/api/` and `tests/analysis/` remain fully green.
- [ ] `./.venv/bin/ruff check .` clean.
- [ ] No `GEMINI_API_KEY`, no `VSIGNAL_TEST_DATABASE_URL` dependency, and
      no real network call anywhere in `tests/api/`.
- [ ] **Known, disclosed exception:** six pre-existing historical
      "production code unchanged since my baseline" guards
      (`baseline_diagnosis`/`ml_dataset`/`ml_economic_target`/`ml_model`/
      `r2_dataset`/`r2_model`, 11 test functions total) now fail, because
      `services/engine/app/api`/`services/engine/app/main.py` — modified
      by this task, as explicitly required — are listed in each guard's
      own `_FROZEN_LEGACY_PRODUCTION_PATHS` and diffed against a
      pre-Option-A baseline SHA. This is the guard correctly detecting
      real production drift, not a leakage risk to any accepted research
      evidence/dataset/model artifact (independently verified unchanged)
      and not a defect introduced by this task's own scope. Resolving it
      requires a separate, explicitly authorized follow-up that adapts
      the guards' frozen-path lists inside `services/engine/research/`
      (mirroring D69's prior, narrower adaptation) — out of scope here,
      since this task was explicitly forbidden from modifying
      `services/engine/research/`. See `docs/DECISIONS.md` D86.

## Documentation
- [ ] `docs/A3_DECISION_SUPPORT_API.md` updated to document the A3B1
      endpoint, its trust boundary, the server-owned acquisition window,
      the injected clock, the response shape, the risk behavior, the
      error contract, and the offline test strategy.
- [ ] `CURRENT_PHASE.md`, `docs/ROADMAP.md`, `docs/DECISIONS.md` (new
      decision entry), `docs/TESTING_STRATEGY.md`, `README.md` updated
      to mark A3 = `ACTIVE`, A3B = `ACTIVE`, A3B1 = `REVIEW_PENDING`,
      A3B2 = `LOCKED / NEXT`, A3B3 = `LOCKED / FUTURE`.
- [ ] `prompts/OPTION_A_A3B1_ANALYSIS_HTTP_BOUNDARY_PROMPT.md` saved.
- [ ] Research status unchanged: R2C = `LOCKED / DO NOT RUN`; Phase 12B =
      `LOCKED / DO NOT RUN`; 2025 MODEL PERFORMANCE = `UNCONSUMED`; 2026
      EXTERNAL HOLDOUT = `UNTOUCHED`.

## Git
- [ ] One separate commit on top of
      `d8bb5a1f1ce2110d327e62d232bebc396fceb809`, preferred message
      `feat: add decision support analysis endpoint`.
- [ ] Pushed to `origin/main`, no amend, no force push.
- [ ] CI verified green.
- [ ] `A3B1` marked `REVIEW_PENDING` (not `DONE`/`ACCEPTED`) — this task
      does not itself constitute external acceptance.
