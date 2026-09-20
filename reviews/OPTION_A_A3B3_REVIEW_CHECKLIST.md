# Option A / A3B3 Review Checklist — AI Explanation + Chart Review HTTP Orchestration

Starting reviewed HEAD: `ba8188d6afb7796f6469d80c1f24d4f4d3bbcaf5` (A3B2
externally accepted, D91). Implementation: D92
(`9cc903b9b1553e8f1d4ec64b463da97fb98baf48`). **Status: DONE / ACCEPTED
(D93)** — see "External-review acceptance (D93)" below.

## Scope discipline
- [x] Executable changes limited to new `services/engine/app/api/
      ai_models.py`/`ai_dependencies.py`/`ai_service.py`/`chart_upload.py`/
      `errors.py`/`explanations.py`/`chart_review.py`, plus
      `services/engine/app/main.py`, plus tests/docs.
- [x] `app/api/__init__.py` and `app/api/market_data.py` (refined
      historical-guard legacy surface, D87) untouched.
- [x] No change to `app/analysis/`, `app/explanations/`,
      `app/chart_review/`, `app/reference_quotes/`, `app/market_data/`,
      `app/features/`, `app/signals/`, `app/risk/`, `app/persistence/`,
      `app/backtest/`, `services/engine/research/`, `apps/web/` —
      verified via empty `git diff` against the starting HEAD.
- [x] No Gemini prompt/model/thinking-level, A1 numeric-grounding/retry/
      timeout, A2 reconciliation/retry/timeout/image-size-contract, A3A
      risk-semantics, or A3B2 quote-freshness value changed.
- [x] No frontend, auth, history persistence, DB migration, rate
      limiting, CORS, or public analysis ID added.
- [x] No `python-multipart`/image-decoding dependency added; no
      `pyproject.toml` change.
- [x] No live Binance/Gemini request anywhere in this task.

## Endpoints
- [x] `POST /api/v1/explanations/{symbol}?timeframe=H1` — no
      authoritative request body.
- [x] `POST /api/v1/chart-review/{symbol}?timeframe=H1` — raw
      image-byte request body, no `multipart/form-data`, no filename.
- [x] No request DTO accepts current/quote price, quote timestamp/
      source, `FeatureRow`, indicator values, technical score, signal
      strength, Technical Bias, `RiskDecision`, entry/stop/targets,
      feature/strategy/risk version, `AnalysisContext`/
      `ChartReviewContext`, or the authoritative market snapshot
      (`test_no_client_facing_request_dto_accepts_authoritative_fields`).
- [x] `GET /api/v1/analysis/{symbol}` and `GET /api/v1/market-data/
      {symbol}/candles` and `GET /health` all unaffected.

## Explanation server flow
- [x] Uses `AnalysisHttpService` (reused, never reimplemented) to
      independently resolve authoritative candles + a fresh
      `ReferenceQuote` when available.
- [x] Uses the *exact* resulting `AnalysisBuildResult` — calls
      `result.build_analysis_context()` directly, never reconstructs
      `AnalysisContext` fields manually.
- [x] Response includes the deterministic `DecisionSupportAnalysis` the
      explanation was actually grounded against (not an earlier
      client-side `GET /analysis` snapshot).
- [x] Provider is never constructed before the context has been built
      successfully (`get_explanation_provider_factory` returns the
      builder *function*, never a pre-constructed provider).

## Public explanation model — no `failure_detail`
- [x] `PublicExplanationResult`/`ExplanationHttpResponse`
      (`app/api/ai_models.py`) never carry `failure_detail` — the field
      does not exist on the class at all.
- [x] Constructed via an explicit field-by-field allowlist
      (`map_internal_explanation_allowlist()`), never
      `model_dump(exclude=...)` or any denylist projection.
- [x] `test_explanation_schemas_never_declare_failure_detail` proves
      the OpenAPI schema for both models has no `failure_detail`
      property.

## Public status / reason contract
- [x] Reuses the accepted `ExplanationStatus` values exactly.
- [x] `ExplanationReasonCode`: `PROVIDER_UNAVAILABLE`,
      `CONTEXT_UNAVAILABLE`, `TIMEOUT`, `INVALID_RESPONSE`,
      `GROUNDING_FAILURE`, `PROVIDER_ERROR`.
- [x] `AVAILABLE` -> `reason_code=null`, sections present, provenance
      returned.
- [x] Gemini not configured / provider construction fails ->
      `UNAVAILABLE` / `PROVIDER_UNAVAILABLE`.
- [x] A3A refuses to build a context -> `UNAVAILABLE` /
      `CONTEXT_UNAVAILABLE`.
- [x] No internal provider message, stack trace, `repr(exception)`, raw
      Gemini response, pydantic validation text, or secret/env value is
      ever exposed (secret-marker tests for provider-factory exception,
      `PROVIDER_ERROR`, and `INVALID_RESPONSE`).

## A3A explanation compatibility guard
- [x] `ExplanationContextUnrepresentableRiskStateError` -> HTTP 200,
      `analysis` = original valid `DecisionSupportAnalysis`,
      `ai_explanation.status=UNAVAILABLE`,
      `reason_code=CONTEXT_UNAVAILABLE`, `sections=null`.
- [x] Provider construction/call count proven `== 0` for this branch
      (`test_context_unavailable_preserves_deterministic_analysis_zero_provider_calls`).
- [x] Never HTTP 500, never rewrites A1, never drops the known
      reference quote, never synthesizes a false
      `UNAVAILABLE_NO_REFERENCE_ENTRY`.

## AI failure never fails the explanation HTTP response
- [x] `UNAVAILABLE`/`TIMEOUT`/`INVALID_RESPONSE`/`GROUNDING_FAILURE`/
      `PROVIDER_ERROR` all return HTTP 200 with deterministic `analysis`
      fully present, when deterministic analysis itself succeeded.
- [x] Only deterministic market/analysis acquisition errors use A3B1's
      existing sanitized HTTP error semantics
      (`app/api/errors.py`, reused mapping).

## Provider initialization also degrades
- [x] `build_gemini_provider()`/`build_gemini_chart_vision_provider()`
      raising an ordinary `Exception` is treated as provider-unavailable
      (`ExplanationService(None)`/`ChartReviewService(None)`), never
      failing deterministic analysis — proven with a secret-marker
      exception.
- [x] Builder exception details never exposed.
- [x] `BaseException` is never caught anywhere in `ai_service.py`.

## Provider created only after authoritative analysis/context
- [x] `get_explanation_provider_factory()`/
      `get_chart_vision_provider_factory()` return the builder
      *function* itself — resolving the dependency never constructs a
      client or makes a network request.
- [x] Invalid symbol/timeframe, market-data failure, and A3A's context
      compatibility guard all cause zero provider constructions and
      zero provider calls (proven structurally by code order and by the
      `CONTEXT_UNAVAILABLE`/deterministic-error tests' `calls == 0`
      assertions).

## Provider resource lifecycle
- [x] Exactly one provider object per request; `await provider.aclose()`
      in a `finally` block for every outcome — success, every AI
      failure status, and cleanup itself.
- [x] A cleanup exception from `aclose()` never replaces an
      already-valid response and its details are never exposed
      (secret-marker tests for both routes).
- [x] `BaseException` is never caught.

## Async / blocking boundary
- [x] `AnalysisHttpService.build_analysis()` is always offloaded to
      Starlette's worker thread pool via `run_in_threadpool` — never
      called directly on the event loop.
- [x] Gemini async work runs on the event loop normally.

## Chart Review server flow
- [x] Symbol/timeframe canonicalized and validated before any image
      byte is read (`test_symbol_validated_before_image_processing`).
- [x] HTTP upload metadata validated, bytes bounded-streamed, format/
      MIME integrity validated, all before market-data/AI work.
- [x] Accepted A2 `ChartImagePayload` constructed via
      `build_chart_image_payload()` — never bypassed.
- [x] Authoritative candle analysis acquired server-side; `result.
      build_chart_review_context()` used directly — `ChartReviewContext`
      never hand-built.
- [x] Chart-vision provider constructed only after context succeeds.
- [x] `ChartReviewService.review(context, payload,
      user_selected_symbol=<canonical server selection>,
      user_selected_timeframe=<canonical server selection>)` — hints are
      the canonical server selection, never a separate client body
      field.
- [x] Accepted `ChartReviewResult` returned directly.

## Chart Review does not need ReferenceQuote
- [x] `get_chart_review_analysis_service()` always constructs
      `AnalysisHttpService(..., quote_service=None, ...)` —
      `get_quote_service` is not part of this route's dependency graph.
- [x] `test_chart_review_never_resolves_reference_quote_service` proves
      zero reference-quote provider calls (an exploding stub wired to
      `get_quote_service` is never invoked).

## Raw image bounded before full materialization
- [x] `app/api/chart_upload.py`'s `read_bounded_chart_image()` streams
      via `request.stream()`, aborting as soon as more than
      `MAX_CHART_IMAGE_BYTES` has been received — never
      `await request.body()` first.
- [x] Works even when `Content-Length` is absent, lies smaller than the
      actual body, or is otherwise untrustworthy — the streaming byte
      counter remains authoritative
      (`test_stream_counter_catches_oversized_body_even_without_content_length`,
      `test_lying_content_length_smaller_than_actual_body_still_rejected`).

## Content-Length defense in depth
- [x] Negative/malformed -> `400 INVALID_CONTENT_LENGTH`.
- [x] `> MAX_CHART_IMAGE_BYTES` -> `413 IMAGE_TOO_LARGE` before any body
      iteration (`test_content_length_over_max_rejected_before_body_processing`
      proves the body is never read in this case).
- [x] `0` -> `422 EMPTY_IMAGE`.
- [x] Raw `Content-Length` header value never echoed in an error.

## MIME validation
- [x] `; charset=...`-style parameters stripped; whitespace/ASCII case
      normalized.
- [x] Missing/unsupported -> `415 UNSUPPORTED_IMAGE_MEDIA_TYPE`.
- [x] No filename is ever present or trusted in this raw-body contract.
- [x] Malicious MIME marker never echoed.

## MIME / byte-signature consistency
- [x] PNG/JPEG/WEBP magic-byte checks implemented; mismatch ->
      `422 INVALID_IMAGE_CONTENT`.
- [x] No Pillow/image-decoding dependency added — signature check only.
- [x] No raw bytes ever appear in a signature-mismatch error.

## Empty image
- [x] Zero bytes -> `422 EMPTY_IMAGE`; zero market/Gemini calls proven.

## A2 validator remains the final image-payload contract
- [x] `build_chart_image_payload()` still called after all HTTP-layer
      checks — never bypassed.
- [x] `ChartImageValidationError` mapped to a sanitized `422` with a
      fixed message, never `str(exc)`.

## Raw image privacy / ephemerality
- [x] Raw bytes never appear in response/error JSON, provider metadata,
      `DecisionSupportAnalysis`, `ChartReviewResult`/provenance, DB,
      filesystem, or a temp repo file — proven via embedded-marker
      tests; only the SHA-256 `content_digest` ever identifies an
      image (`test_available_returns_200_with_authoritative_snapshot_and_reading`
      asserts the exact digest).
- [x] No persistence anywhere in A3B3.

## Chart Review AI failure HTTP semantics
- [x] `AVAILABLE`/`UNAVAILABLE`/`TIMEOUT`/`INVALID_RESPONSE`/
      `PROVIDER_ERROR` all HTTP 200 — never 5xx.
- [x] Reconciliation classification remains one of the accepted seven
      values, never renamed/merged/extended; `GROUNDING_FAILURE` (an A1
      status) is never added to A2.

## Chart Review response model
- [x] `ChartReviewResult` used directly as `response_model` — never
      flattened, never a merged "best guess" field.

## Image validation precedes provider / market work
- [x] Unsupported MIME, empty body, MIME/signature mismatch each proven
      to cause zero market-data/provider calls
      (`stub.calls == []` assertions in `test_chart_review.py`).
- [x] Symbol/timeframe validated before image processing and before any
      network request.

## Public HTTP error shape
- [x] `{"detail": {"code", "message"}}` throughout; no traceback,
      `repr(exception)`, raw SDK error, Gemini raw response, Binance raw
      body, image bytes, client MIME header, secret/env value, or
      filesystem path ever exposed.

## Deterministic analysis error semantics
- [x] `app/api/errors.py` mirrors A3B1's own mapping exactly
      (`EMPTY_MARKET_DATA`/`INSUFFICIENT_FEATURE_HISTORY` -> 503,
      `INVALID_MARKET_DATA` -> 502, `MISALIGNED_ANALYSIS_INPUT` -> 500,
      `INVALID_REFERENCE_QUOTE` mapped safely, unexpected -> 500
      `INTERNAL_ERROR`) — a small independent copy, not an import of
      A3B1's private dict, so A3B1/A3B2 needed no modification.

## GET /analysis remains AI-free
- [x] `test_get_analysis_unaffected_by_exploding_ai_provider_factories`
      wires both AI provider factories to explode if called, then
      proves `GET /api/v1/analysis/{symbol}` still returns 200 without
      an `ai_explanation` field.
- [x] `app/api/analysis.py`/`analysis_service.py` byte-for-byte
      unchanged (verified via `git diff`).

## Import / boundary
- [x] No A3B3 module imports `services/engine/research/`,
      `app.persistence`, `sqlalchemy`, `alembic`, `psycopg`/`psycopg2`,
      `asyncpg` (`test_no_forbidden_imports_in_a3b3_modules`).
- [x] No history/DB write; no user/account/auth dependency.
- [x] No Gemini SDK type imported into a public response model.

## OpenAPI / route documentation
- [x] Explanation route: no authoritative JSON body schema; symbol
      path; timeframe query; safe response model documented.
- [x] Chart route: `openapi_extra` manually documents the raw binary
      request body (`image/png`/`image/jpeg`/`image/webp`) since
      `Request.stream()` bypasses automatic schema generation.
- [x] `test_all_four_routes_present_with_expected_methods_and_response_models`
      proves all four routes are exposed with the intended methods/body
      media types.

## Main application
- [x] `app/main.py` registers the explanation and chart-review routers
      alongside the existing market-data/analysis routers and `/health`.
- [x] No CORS/auth/rate-limiting/deployment config added.

## Test network safety
- [x] Every `TestClient` test overrides both AI provider-factory
      dependencies (in addition to the existing market-data/quote-
      service overrides) — no automated test can use a real
      `GEMINI_API_KEY`, real Binance, or real Gemini, even if the
      developer machine's `.env` has a valid key.
- [x] `test_no_test_can_reach_real_gemini_or_binance_providers`
      structurally proves both factory dependencies are present in
      `app.dependency_overrides` for every request the suite makes.
- [x] No live Gemini/Binance smoke, no curl, anywhere in this task.

## Regression
- [x] `/health`, `/api/v1/market-data/{symbol}/candles`,
      `/api/v1/analysis/{symbol}` all proven unaffected.
- [x] Historical research guards (`tests/test_historical_guard_scope.py`)
      still green — no frozen legacy path expansion/rewrite required.

## Pre-commit self-review (per §52 of the implementation prompt)
- [x] A. Gemini builder throws -> deterministic response survives.
- [x] B. Gemini `generate()` throws (unexpected) -> deterministic
      response survives (delegates to A1/A2's own already-accepted
      internal safety net).
- [x] C. A1 validation/grounding fails -> deterministic response
      survives.
- [x] D. A3A explanation-context compatibility guard fires ->
      deterministic response survives.
- [x] E. Oversized chart upload rejected before full materialization/
      before any provider call.
- [x] F. Declared PNG with actual JPEG bytes rejected before provider
      call.
- [x] G. Vision provider reports ETH on a BTC request -> authoritative
      BTC snapshot stays BTC; reconciliation reports `SYMBOL_MISMATCH`.
- [x] H. `current_price=1` (and other spoofed authoritative-looking
      params/body fields) never changes anything authoritative.
- [x] I. `GEMINI_API_KEY` absent -> app still starts and deterministic
      `GET /analysis` still works (verified directly).
- [x] J. Provider `aclose()` raising does not replace a valid response.
- [x] K. No live provider is reachable from any test in this suite.

## Tests
- [x] `tests/api/test_explanations.py` — 14 tests.
- [x] `tests/api/test_chart_review.py` — 15 tests.
- [x] `tests/api/test_chart_upload.py` — 23 tests.
- [x] `tests/api/test_ai_boundaries.py` — 6 tests.
- [x] `tests/api/` total: 106 tests (49 pre-existing A3B1/A3B2 + 57 new),
      fully green.
- [x] `tests/test_historical_guard_scope.py` — 10 tests, fully green.
- [x] `./.venv/bin/ruff check .` clean.
- [x] Full local suite green (see `docs/DECISIONS.md` D92 for the exact
      count).

## Documentation
- [x] `docs/A3B3_AI_HTTP_ORCHESTRATION.md` created.
- [x] `CURRENT_PHASE.md`, `README.md`, `docs/A3_DECISION_SUPPORT_API.md`,
      `docs/ROADMAP.md`, `docs/DECISIONS.md` (new decision entry D92),
      `docs/TESTING_STRATEGY.md` updated to mark A3B3 = `REVIEW_PENDING`.
- [x] `prompts/OPTION_A_A3B3_AI_HTTP_ORCHESTRATION_PROMPT.md` saved.
- [x] Research status unchanged: R2C = `LOCKED / DO NOT RUN`; Phase 12B =
      `LOCKED / DO NOT RUN`; 2025 MODEL PERFORMANCE = `UNCONSUMED`; 2026
      EXTERNAL HOLDOUT = `UNTOUCHED`.

## Git
- [x] One implementation/hardening commit directly on top of
      `ba8188d6afb7796f6469d80c1f24d4f4d3bbcaf5`
      (`9cc903b9b1553e8f1d4ec64b463da97fb98baf48`, D92).
- [x] Acceptance closeout: docs/status-only commit directly on top of
      `9cc903b9b1553e8f1d4ec64b463da97fb98baf48` (D93) — no executable
      production, test, or research code changed.
- [x] Pushed to `origin/main`, no amend, no force push.
- [x] CI verified — see `docs/DECISIONS.md` D92/D93 for the run
      URLs/results.
- [x] `A3B3` marked `DONE / ACCEPTED` (D93). A3B and A3 are both `DONE /
      ACCEPTED`; A4 is `UNLOCKED / NEXT`.

## External-review acceptance (D93)
- [x] Reviewed SHA: `9cc903b9b1553e8f1d4ec64b463da97fb98baf48`.
- [x] CI: [35500974821](https://github.com/Viqahh/VSignal/actions/runs/35500974821)
      — `engine`/`web` both `success`; 1864 passed, 0 failed, 33
      warnings.
- [x] Result: **accepted**. No executable hardening was required.
- [x] No additional live provider smoke was necessary because A1B, A2B,
      and A3B2 concrete providers had already been separately accepted
      on controlled real-provider evidence; A3B3 validates HTTP
      orchestration fully offline. No live Gemini/Binance evidence is
      invented or implied for A3B3 itself.
- [x] Every item in this checklist holds as of the accepted state,
      including the pre-commit self-review section above.
- [x] This acceptance closeout itself is docs/status only — no
      executable production, test, or research code was changed to
      reach it, verified via empty `git diff` against
      `9cc903b9b1553e8f1d4ec64b463da97fb98baf48` on every executable/
      test/research path.
- [x] Documentation reconciliation performed in this closeout:
      `docs/PRODUCT_ARCHITECTURE.md` (stale "no public endpoint"/
      "not yet implemented"/optional-`style` claims corrected) and
      `docs/AI_EXPLANATION_CONTRACT.md` (stale A1A `REVIEW_PENDING`/
      "no concrete provider"/A2-proposal-only/no-public-endpoint header
      corrected) — the five frozen grounding principles were preserved
      verbatim; only stale implementation-status/public-surface
      language was corrected.
- [x] A3B3 is A3B's final slice; A3A was already accepted (D85);
      therefore A3B and A3 as a whole are now `DONE / ACCEPTED`. **A4 —
      Full Product Frontend is `UNLOCKED / NEXT`** — not started in this
      closeout.
- [x] This acceptance does **not** prove frontend UX, auth/session,
      tenant isolation, saved history/journal, scanner/watchlist,
      public deployment, HTTPS, rate limiting, abuse controls, Gemini
      production SLO, caching, circuit breaker, or load/concurrency
      readiness — those remain A4-A7 responsibilities.
- [x] D92 historical implementation evidence was not rewritten by this
      closeout — only forward-looking status pointers and the
      documentation-reconciliation edits were added.
