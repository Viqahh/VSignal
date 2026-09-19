# Option A / A3B1 Review Checklist — Deterministic Decision-Support Analysis HTTP Boundary

Starting reviewed HEAD: `d8bb5a1f1ce2110d327e62d232bebc396fceb809` (A3A
externally accepted, D85).

## Scope discipline
- [x] Executable changes limited to `services/engine/app/api/` and
      `services/engine/app/main.py`, plus tests/docs.
- [x] No change to any accepted A3A/A1/A2/frozen engine file —
      `app/analysis/`, `app/features/`, `app/signals/`, `app/risk/`,
      `app/explanations/`, `app/chart_review/`, `app/persistence/`,
      `app/backtest/`, `services/engine/research/` all byte-for-byte
      unchanged (verified via `git diff`).
- [x] `app/config.py` unchanged; `apps/web/` unchanged.
- [x] No accepted research evidence modified; no historical guard
      baseline SHA moved.
- [x] No live Binance request. No live Gemini request.
- [x] No persistence write, DB migration, user, session, JWT, API key, or
      tenant ID added.
- [x] No CORS/security/deployment configuration added beyond what the
      endpoint needs to function locally.

## Endpoint
- [x] `GET /api/v1/analysis/{symbol}?timeframe=...` implemented in
      `services/engine/app/api/analysis.py`.
- [x] Only public selection parameters (`symbol` path param,
      `timeframe` query param) are accepted — no `candles`, current
      price, indicators, technical score, signal strength, Technical
      Bias, risk entry/stop/targets, provider, timestamps, or
      feature/strategy/risk version accepted from the client.
- [x] No separate `style` parameter introduced; the accepted engines'
      own timeframe -> style semantics remain authoritative.
- [x] `response_model=DecisionSupportAnalysis` — the actual accepted A3A
      model, never a hand-constructed lookalike response dictionary.
- [x] Registered in `app/main.py` via `app.include_router(analysis_router)`.
- [x] Existing `/health` and `/api/v1/market-data/...` continue to work
      unchanged.

## Server-owned market-data acquisition
- [x] The route/service calls `app.market_data.service.MarketDataService`
      — never `app.features`/`app.signals`/`app.risk` directly from
      request data, and never a hand-rolled Binance call.
- [x] `app.market_data.binance.BinanceSpotProvider` is reused via the
      existing `app.api.market_data.get_service` dependency — no second
      provider/httpx client construction per layer.
- [x] A frozen operational constant (`ANALYSIS_HISTORY_BARS = 140`,
      intentionally above `features-v0.1`'s EMA100-bound warm-up
      requirement) plus a small margin determines the requested history
      window.
- [x] The requested time window is computed from
      `app.market_data.symbols.TIMEFRAME_SECONDS` — no duplicated
      timeframe-second literal.
- [x] `A3B1` does not construct or mutate any `Candle` object itself —
      `MarketDataService` owns normalization, canonical symbol/timeframe
      handling, parsing, gap validation, and closed-candle filtering.
- [x] Only candles `MarketDataService` itself returns (already filtered
      to closed) reach `build_analysis_snapshot()`.

## Clock / testability
- [x] One injectable server-clock dependency (`get_clock`) controls
      `reference_time` — no bare `datetime.now()` scattered through the
      route/service.
- [x] Production default is `datetime.now(tz=UTC)`
      (`app.api.analysis_service.default_clock`).
- [x] Tests override the clock dependency with a fixed UTC datetime.
- [x] The same `reference_time` controls the requested market-data
      range, `MarketDataService`'s own `reference_time` parameter, and
      closed-candle filtering semantics — all three derive from one
      value.
- [x] No wall-clock sleep anywhere in the implementation or its tests.

## A3A reuse
- [x] `app.analysis.build_analysis_snapshot()` is the only entry point
      into A3A — never a hand-rolled feature/signal/risk composition in
      `app/api/`.
- [x] `reference_quote=None` is passed on every A3B1 request — no
      concrete `ReferenceQuote` source exists in this slice.
- [x] `app/analysis/` (and every other accepted A1/A2/engine package) is
      byte-for-byte unchanged.

## Response
- [x] The JSON response retains `contract_version`,
      `market_overview{symbol,timeframe,latest_closed_candle,features,
      market_data_as_of,market_data_provider}`,
      `technical_analysis{technical_bias,technical_score,signal_strength,
      contributions,quality_notes}`,
      `risk_scenario{status,analysis_price,reference_entry,entry_source,
      entry_as_of,decision}`, and `versions`.
- [x] `signal_strength` is never renamed to `confidence`/`probability`/
      `win_rate`/`win_probability` anywhere in the response.
- [x] No predictive-confidence field is added anywhere in the response
      shape.

## Risk behavior in A3B1
- [x] Every successful request calls `build_analysis_snapshot(candles,
      reference_quote=None)`.
- [x] `risk_scenario.status == "UNAVAILABLE_NO_REFERENCE_ENTRY"`,
      `reference_entry is None`, `entry_source is None`,
      `entry_as_of is None`, `decision is None` on every A3B1 response.
- [x] `candle.close` is never substituted as `reference_entry` — proven
      by asserting `analysis_price == str(candle.close)` while
      `reference_entry is None` in the same response.
- [x] No live/incomplete/next candle is used; no AI provider is called
      for price; no user-submitted current price is accepted; no Binance
      quote adapter is introduced in this task.

## Error contract
- [x] Public error responses use the existing stable shape
      `{"detail": {"code": ..., "message": ...}}`.
- [x] No stack trace, `repr(exception)`, raw Binance body, raw `httpx`
      error, secret/env value, or internal filesystem path ever appears
      in a response.
- [x] `MarketDataError` subclasses map via their own existing
      `exc.http_status`/`exc.code` (reused, not reimplemented).
- [x] A3A `AnalysisError` codes map to:
      `EMPTY_MARKET_DATA` -> 503, `INSUFFICIENT_FEATURE_HISTORY` -> 503,
      `INVALID_MARKET_DATA` -> 502, `MISALIGNED_ANALYSIS_INPUT` -> 500,
      `INVALID_REFERENCE_QUOTE` -> mapped safely though not normally
      reachable, `EXPLANATION_CONTEXT_UNREPRESENTABLE_RISK_STATE` ->
      mapped safely though not reachable (this route never calls
      `AnalysisBuildResult.build_analysis_context()`).
- [x] An unexpected internal exception returns a generic sanitized 500
      (`{"code": "INTERNAL_ERROR", ...}`) — never `str(exception)`,
      the exception type name, or a traceback.

## Provider failure
- [x] A Binance candle-acquisition failure returns the appropriate
      sanitized `MarketDataError`-derived HTTP failure — never a
      fabricated stale/synthetic analysis, never a Gemini fallback,
      never a second-exchange fallback.

## Resource lifecycle
- [x] `BinanceSpotProvider`/its `httpx` client is closed after the
      request via the existing `get_service` generator dependency's
      `finally: provider.close()` — reused directly, not duplicated.
- [x] No new `httpx.Client` is constructed per internal layer
      (`AnalysisHttpService` takes an already-constructed
      `MarketDataService`, never builds its own provider).

## No AI in A3B1
- [x] No runtime reference to `ExplanationService`,
      `GeminiExplanationProvider`, `ChartReviewService`, or
      `GeminiChartVisionProvider` anywhere in `app/api/analysis.py` or
      `app/api/analysis_service.py`.
- [x] No `GEMINI_API_KEY` dependency; no chart image accepted; no AI
      status field anywhere in the response.

## No persistence / auth yet
- [x] No analysis-history write; no DB migration; no user/session/JWT/
      API-key/tenant-ID concept introduced.

## Offline tests
- [x] `tests/api/` covers every item in this checklist.
- [x] `tests/api/` and `tests/analysis/` remain fully green.
- [x] `./.venv/bin/ruff check .` clean.
- [x] No `GEMINI_API_KEY`, no `VSIGNAL_TEST_DATABASE_URL` dependency, and
      no real network call anywhere in `tests/api/`.
- [x] **Historical-guard compatibility fix applied (D87):** the six
      pre-existing historical "production code unchanged since my
      baseline" guards
      (`baseline_diagnosis`/`ml_dataset`/`ml_economic_target`/`ml_model`/
      `r2_dataset`/`r2_model`, 11 test functions total) that initially
      failed because their `_FROZEN_LEGACY_PRODUCTION_PATHS` listed the
      *whole* `services/engine/app/api` directory and
      `services/engine/app/main.py` have been refined: narrowed to
      exactly `app/api/__init__.py`/`app/api/market_data.py` (mechanically
      verified byte-for-byte unchanged across all six historical baseline
      SHAs before editing), with `app/main.py` removed entirely (router
      composition, not a research-relevant engine). All 11 previously
      failing test functions now pass. No baseline SHA moved, no accepted
      research evidence changed, no leakage-gate logic/item/criticality
      changed. See `docs/DECISIONS.md` D86/D87 and the dedicated
      "Historical-guard compatibility fix (D87)" section below.

## Historical-guard compatibility fix (D87)
- [x] Six historical baseline SHAs mechanically confirmed unmoved:
      `a6382c16cd06b774bffed1e06beaa08b77bbd8b1` (baseline_diagnosis),
      `0fb40e4c14ad156c9e27caa885deed12b1dab005` (ml_dataset),
      `1978a2f4518118db2ab987f393870d174486c072` (ml_model),
      `98da38317bac1147b4c8da206c2a024b9001b52f` (ml_economic_target),
      `715d0bc5008de9ffc1b5b7c5ac2544119203de5d` (r2_dataset),
      `0226a2225bfb4e2a313ba83881ecb78b27029d10` (r2_model).
- [x] `git ls-tree -r --name-only <sha> -- services/engine/app/api/`
      mechanically confirmed to list exactly `__init__.py`/
      `market_data.py` (no other file) at every one of the six baselines,
      *before* any guard file was edited.
- [x] `git diff --stat <sha> -- services/engine/app/api/__init__.py
      services/engine/app/api/market_data.py` mechanically confirmed
      empty for all six baselines against this task's starting HEAD.
- [x] All six guards' `_FROZEN_LEGACY_PRODUCTION_PATHS` (or equivalent)
      tuples updated identically: `services/engine/app/api` (whole
      directory) replaced with the two explicit files;
      `services/engine/app/main.py` removed.
- [x] No baseline SHA constant changed in any of the six files.
- [x] No leakage/verify item count, title, index, or `critical` flag
      changed in any of the six files.
- [x] No research algorithm, feature set, dataset, label, fold, or model
      logic changed.
- [x] No accepted result/evidence artifact under
      `services/engine/research/*/results/` changed (verified via empty
      `git diff` against this task's starting HEAD on each `results/`
      directory).
- [x] `tests/test_historical_guard_scope.py` rewritten (6 -> 10 tests),
      proving: (A) all six guards share the identical refined allowlist;
      (B) no baseline SHA moved; (C) a frozen-engine-path mutation is
      still detected; (D) a mutation to the retained
      `app/api/market_data.py` is still detected; (E) a brand-new product
      API file (`app/api/analysis.py`) does not invalidate the guard; (F)
      an `app/main.py`-only change does not invalidate the guard; (G) a
      new product API file plus a frozen-path mutation in the same commit
      still fails the guard; (H) an Alembic mutation is still detected.
- [x] All 11 previously-failing test functions now pass, with their
      underlying leakage/verify item semantics otherwise unchanged.
- [x] `services/engine/app/api/analysis.py`/`analysis_service.py`/
      `app/main.py` and every accepted A1/A2/A3A/frozen-engine file
      remain byte-for-byte unchanged by this task (verified via empty
      `git diff` against this task's starting HEAD).
- [x] No live Binance/Gemini request made during this task; the D86
      disclosure of one prior ad-hoc development sanity check is
      preserved, not rewritten.

## Documentation
- [x] `docs/A3_DECISION_SUPPORT_API.md` updated to document the A3B1
      endpoint, its trust boundary, the server-owned acquisition window,
      the injected clock, the response shape, the risk behavior, the
      error contract, and the offline test strategy.
- [x] `CURRENT_PHASE.md`, `docs/ROADMAP.md`, `docs/DECISIONS.md` (new
      decision entry), `docs/TESTING_STRATEGY.md`, `README.md` updated
      to mark A3 = `ACTIVE`, A3B = `ACTIVE`, A3B1 = `REVIEW_PENDING`,
      A3B2 = `LOCKED / NEXT`, A3B3 = `LOCKED / FUTURE`.
- [x] `prompts/OPTION_A_A3B1_ANALYSIS_HTTP_BOUNDARY_PROMPT.md` saved.
- [x] Research status unchanged: R2C = `LOCKED / DO NOT RUN`; Phase 12B =
      `LOCKED / DO NOT RUN`; 2025 MODEL PERFORMANCE = `UNCONSUMED`; 2026
      EXTERNAL HOLDOUT = `UNTOUCHED`.

## Git
- [x] One separate commit on top of
      `d8bb5a1f1ce2110d327e62d232bebc396fceb809`, message `feat: add
      decision support analysis endpoint` (D86 implementation), followed
      by `test: refine historical guards for product api` (D87
      compatibility fix) on top of
      `2c442e1911e36a623d072d880fc10097211128e7`.
- [x] Pushed to `origin/main`, no amend, no force push.
- [x] CI verified green (run 35437743008 — `engine`/`web` both
      `success`, 1726 passed, 0 failed).
- [x] `A3B1` marked `DONE / ACCEPTED` (D88) — external review confirmed
      the endpoint's trust boundary, risk behavior, error contract, and
      coexistence with the refined historical research guards.

## Acceptance closeout (D88)

- [x] External review accepted A3B1 after the D86 implementation
      (`2c442e1911e36a623d072d880fc10097211128e7`) and the D87
      historical-guard compatibility fix
      (`bd574bbf870b649abb476da14e4444d1656a7d68`).
- [x] Every item in this checklist holds as of the accepted state,
      including the D87 historical-guard compatibility fix section
      above.
- [x] This acceptance closeout itself is docs/status only — no
      executable production, test, or research code was changed to
      reach it (verified via empty `git diff` against
      `bd574bbf870b649abb476da14e4444d1656a7d68` on every
      executable/test/research path).
- [x] `A3B1` is now marked `DONE / ACCEPTED` (D88); `A3B2` is `UNLOCKED /
      NEXT`.
- [x] This acceptance does **not** prove a live/current authoritative
      `ReferenceQuote`, reference-quote freshness, a live Risk Scenario
      entry, AI Explanation HTTP orchestration, chart-upload HTTP
      security, auth/session, multi-user isolation, persistence/history,
      rate limiting, production HTTPS/deployment, or load/concurrency
      readiness — those remain A3B2/A3B3/A4-A7 responsibilities.
- [x] D86/D87 historical evidence was not rewritten by this closeout —
      only forward-looking status pointers were added.
