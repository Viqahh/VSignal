# A3B3 — AI Explanation + Chart Review HTTP Orchestration

Status: **implementation complete, REVIEW_PENDING** (not yet accepted).
See `docs/DECISIONS.md` D92 and
`reviews/OPTION_A_A3B3_REVIEW_CHECKLIST.md`.

## Purpose

A3B1/A3B2 exposed the deterministic `DecisionSupportAnalysis` (with a
real, server-owned `ReferenceQuote` when available) at
`GET /api/v1/analysis/{symbol}?timeframe=...`. A3B3 exposes the
already-accepted A1 Structured AI Explanation and A2 Chart Review
services as two new public FastAPI routes, while preserving the
product's central invariant:

> deterministic server-owned analysis is authoritative; AI is additive
> and non-authoritative; AI failure never destroys valid deterministic
> analysis.

## Endpoints

- `POST /api/v1/explanations/{symbol}?timeframe=H1` — no authoritative
  request body; the client selects only `symbol`/`timeframe`.
- `POST /api/v1/chart-review/{symbol}?timeframe=H1` — the request body
  is the raw chart-image bytes; the client's `Content-Type` header
  declares the format (`image/png`/`image/jpeg`/`image/webp`). No
  `multipart/form-data`, no filename, no new dependency.

Neither endpoint adds a request DTO that accepts current price, quote
metadata, `FeatureRow`, indicator values, technical score, signal
strength, Technical Bias, `RiskDecision`, entry/stop/targets, or
feature/strategy/risk version — none of those can be authored by a
client and trusted, regardless of what a spoofed query parameter or JSON
body claims.

## Server recomputation semantics

There is no immutable persisted `analysis_id` yet (A5 may add one).
A3B3 v0.1 therefore recomputes deterministically, server-side, on every
request:

```text
symbol/timeframe -> AnalysisHttpService.build_analysis()
                 -> AnalysisBuildResult
                 -> build_analysis_context() / build_chart_review_context()
                 -> AI provider (if any)
```

The Explanation response always includes the exact
`DecisionSupportAnalysis` the explanation was actually grounded against
— `GET /analysis` at one instant and `POST /explanations` moments later
may legitimately observe a slightly different authoritative
`ReferenceQuote`; the frontend must treat the explanation endpoint's own
included analysis as the authoritative pair for that explanation, never
assume it describes an earlier client-side `GET` result.

## Reused, never reimplemented

- `app.api.analysis_service.AnalysisHttpService` (A3B1/A3B2) — the sole
  entry point into server-owned candle/quote acquisition and A3A
  composition.
- `app.analysis.AnalysisBuildResult.build_analysis_context()` /
  `.build_chart_review_context()` — A1's/A2's own canonical context
  builders, called on the *exact* result `AnalysisHttpService` produced.
- `app.explanations.ExplanationService` +
  `app.explanations.gemini.build_gemini_provider`.
- `app.chart_review.ChartReviewService` +
  `app.chart_review.gemini.build_gemini_chart_vision_provider` +
  `app.chart_review.build_chart_image_payload`.
- `app.market_data.symbols.validate_symbol`/`validate_timeframe`,
  `app.chart_review.image.MAX_CHART_IMAGE_BYTES`/
  `ALLOWED_CHART_IMAGE_MIME_TYPES`.

No feature/signal/risk logic, no Gemini prompt/model/timeout tuning, and
no A2 reconciliation rule is reimplemented under `app/api/`.

## New package layout

```text
services/engine/app/api/
    ai_models.py     # PublicExplanationResult, ExplanationReasonCode,
                      # ExplanationHttpResponse, the explicit
                      # internal -> public allowlist mapper
    ai_dependencies.py  # provider *factory* dependencies only
    ai_service.py       # ExplanationHttpService, ChartReviewHttpService
    chart_upload.py      # bounded streaming + MIME + signature validation
    errors.py             # shared deterministic-analysis -> HTTPException
    explanations.py       # FastAPI route
    chart_review.py       # FastAPI route
```

`app/api/__init__.py` and `app/api/market_data.py` (the refined
historical-guard legacy surface) are untouched, per D87.

## Public Explanation model — no `failure_detail`

`PublicExplanationResult` is a deliberately narrow model with **no**
`failure_detail` field at all — not merely omitted at construction, the
field does not exist on the class. It is built field-by-field from an
explicit allowlist (`map_internal_explanation_allowlist()`), never via
`internal_result.model_dump(exclude={"failure_detail"})` or any other
denylist projection — so a future new internal A1 diagnostic field can
never silently become public merely by being added to
`ExplanationResult`.

Reason codes (`ExplanationReasonCode`): `PROVIDER_UNAVAILABLE`,
`CONTEXT_UNAVAILABLE`, `TIMEOUT`, `INVALID_RESPONSE`,
`GROUNDING_FAILURE`, `PROVIDER_ERROR`. `CONTEXT_UNAVAILABLE` has no A1
equivalent — it is A3B3's own code for the one case where A3A's
`build_analysis_context()` itself refuses to build a context (the
`ExplanationContextUnrepresentableRiskStateError` compatibility guard);
`ExplanationService.explain()` is never even called in that branch, and
no provider is ever constructed.

Mechanical invariants: `AVAILABLE` requires `sections`/`provenance` and
forbids `reason_code`; every other status requires `reason_code` and
forbids `sections`/`provider`/`model`.

## Chart Review response — `ChartReviewResult` reused directly

The accepted A2 `ChartReviewResult` is used as the FastAPI
`response_model` directly (no A3B3-specific wrapper needed):
`authoritative_market_snapshot`/`ai_chart_reading` remain structurally
separate, raw image bytes are never present anywhere in it, and
`failure_detail` is already mechanically restricted to a fixed
`Literal` set by the accepted A2A model — never `str(exc)`.

## Provider construction is deferred and defensive

Both `get_explanation_provider_factory()`/
`get_chart_vision_provider_factory()` FastAPI dependencies return the
accepted concrete builder *function itself*
(`build_gemini_provider`/`build_gemini_chart_vision_provider`) —
resolving the dependency never constructs a client and never makes a
network request. The factory is only ever invoked, by
`ExplanationHttpService`/`ChartReviewHttpService`, *after*:

1. deterministic analysis has already succeeded
   (`AnalysisHttpService.build_analysis()`, offloaded to Starlette's
   worker thread pool via `run_in_threadpool` so the synchronous
   `httpx`-based Binance acquisition never blocks the event loop), and
2. the corresponding A1/A2 context has already been built successfully.

An invalid symbol, an invalid timeframe, a market-data failure, or A3A's
own explanation-context compatibility guard therefore all cause **zero**
Gemini provider constructions and zero Gemini API requests.

If the factory itself raises an ordinary `Exception` (configuration,
SDK-client construction, a future SDK regression), it is treated exactly
like "provider unavailable" — `ExplanationService(None)` /
`ChartReviewService(None)` — never failing the request.
`BaseException` is never caught.

## Resource lifecycle

For an actually-constructed provider, exactly one is created per
request; it is closed (`await provider.aclose()`) in a `finally` block
for every outcome — success, every AI failure status, and an unexpected
service error. A cleanup exception from `aclose()` itself is swallowed
rather than replacing an already-valid response.

## Graceful degradation (explanation)

Every A1 outcome that is not itself a deterministic-analysis failure —
`UNAVAILABLE`/`TIMEOUT`/`INVALID_RESPONSE`/`GROUNDING_FAILURE`/
`PROVIDER_ERROR`, and A3A's `CONTEXT_UNAVAILABLE` — returns HTTP `200`
with the deterministic `DecisionSupportAnalysis` fully present. Only
deterministic market/analysis acquisition failures use A3B1's existing
sanitized `MarketDataError`/`AnalysisError` HTTP mapping (reused via
`app/api/errors.py`, a small independent copy of A3B1's own mapping —
not an import of its private dict, so A3B1/A3B2 need not export a new
name).

## Graceful degradation (chart review)

`AVAILABLE`/`UNAVAILABLE`/`TIMEOUT`/`INVALID_RESPONSE`/`PROVIDER_ERROR`
are all HTTP `200` with `authoritative_market_snapshot` always present.
`GROUNDING_FAILURE` does not exist in A2's `ChartReviewStatus` and is
never added here. Reconciliation classification
(`MATCH`/`SYMBOL_MISMATCH`/`TIMEFRAME_MISMATCH`/`STALE_CHART`/
`UNREADABLE_CHART`/`MISSING_CONTEXT`/`DATA_CONFLICT`) is the accepted,
unmodified A2A set — never renamed, merged, or extended.

## Chart Review never requests a `ReferenceQuote`

`get_chart_review_analysis_service()` always constructs
`AnalysisHttpService(market_data_service, quote_service=None, clock=clock)`
— `get_quote_service` is not part of this route's dependency graph at
all, mechanically guaranteeing zero Binance last-trade provider calls
for a chart review (Chart Review needs authoritative candles, not a
risk-entry quote).

## Raw chart-image upload contract

The request body is raw bytes (no `multipart/form-data`) so the client
`Content-Type` alone declares the format — the browser/frontend POSTs
the selected `File`/`Blob` directly. Manually documented in OpenAPI via
`openapi_extra` (binary body, `image/png`/`image/jpeg`/`image/webp`)
since `Request.stream()` bypasses FastAPI's automatic body-schema
generation.

Validation order, cheapest/safest first, all before any market-data or
AI-provider work:

1. canonical `symbol`/`timeframe` (`app.market_data.symbols`) — before
   any image byte is even read;
2. declared `Content-Type` normalized (strip `; charset=...`
   parameters, ASCII-case-fold) against the frozen allowlist — `415` if
   missing/unsupported;
3. bounded streaming (`app/api/chart_upload.py`): the body is read via
   `Request.stream()`, aborting as soon as more than
   `MAX_CHART_IMAGE_BYTES` has been received — an oversized body is
   never fully materialized. A present `Content-Length` header is an
   additional, defense-in-depth early check (invalid/negative -> `400`,
   `> max` -> `413` before any body iteration, `0` -> `422`); the
   streaming byte counter remains authoritative regardless of whether
   `Content-Length` is absent, understates the real size, or lies;
4. declared-MIME/byte-signature consistency (`image/png`'s 8-byte magic,
   `image/jpeg`'s 3-byte magic, `image/webp`'s `RIFF`/`WEBP` markers) —
   `422 INVALID_IMAGE_CONTENT` on mismatch. Not full image decoding — no
   Pillow/image-decoding dependency added;
5. the accepted A2 `build_chart_image_payload()` validator — defense in
   depth (size/MIME/digest), never bypassed.

Raw image bytes never appear in a response, error, log-friendly DTO,
exception repr, provider metadata, `DecisionSupportAnalysis`, or
`ChartReviewResult`/provenance — the only safe image identity is the
existing SHA-256 `content_digest`. Raw bytes live only long enough to
build `ChartImagePayload` and make the single chart-provider invocation;
no persistence in A3B3.

## Public semantics

- AI Explanation explains the server's deterministic result; it cannot
  modify it; it is not a prediction or a confidence/probability; its
  failure leaves the deterministic analysis fully usable.
- Chart Review's screenshot extraction is `IMAGE_EXTRACTION`,
  `authoritative=False`; the backend market snapshot remains
  authoritative; reconciliation surfaces conflicts rather than silently
  preferring the image.
- Never "AI confidence"/"win probability"/"guaranteed signal"/
  "predicted price"/"AI-verified price" anywhere in this slice.

## Test network safety

Every `TestClient` test overrides `get_explanation_provider_factory`/
`get_chart_vision_provider_factory` (in addition to the existing A3B1/
A3B2 market-data/quote-service overrides) — a dedicated structural test
(`test_ai_boundaries.py`) proves both are present in
`app.dependency_overrides` for every request the focused suite makes,
and that `GET /api/v1/analysis/{symbol}` never even resolves them
(proven by wiring exploding fakes and confirming `GET /analysis` still
succeeds). No `GEMINI_API_KEY`/live Binance/live Gemini request anywhere
in the automated suite. A1B/A2B's concrete Gemini providers and A3B2's
Binance provider are already separately live-validated and accepted —
A3B3 tests HTTP orchestration only, never re-validating provider
availability.

## Scope discipline

No modification to `app/analysis/`, `app/explanations/`,
`app/chart_review/`, `app/reference_quotes/`, `app/market_data/`
(including `app/api/market_data.py`), `app/features/`, `app/signals/`,
`app/risk/`, `app/persistence/`, `app/backtest/`,
`services/engine/research/`, or `apps/web/` — verified via empty
`git diff` against the starting HEAD. No frontend, auth, history
persistence, DB migration, rate limiting, CORS, or public analysis ID.
No `python-multipart`/image-decoding dependency added; no
`pyproject.toml` change. No live Binance/Gemini request anywhere in this
task. A3B3 is **REVIEW_PENDING** — not marked accepted by this task.
