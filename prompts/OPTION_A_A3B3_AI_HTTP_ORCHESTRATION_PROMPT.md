# A3B3 — AI Explanation + Chart Review HTTP Orchestration (task prompt)

Use Ponytail FULL.

Repository:
Viqahh/VSignal

Starting reviewed HEAD:
ba8188d6afb7796f6469d80c1f24d4f4d3bbcaf5

Implement and internally harden:

A3B3 — AI Explanation + Chart Review HTTP Orchestration

This is intended to be the COMPLETE A3B3 implementation slice, including
the defensive hardening that would normally be found during external
review.

Do not intentionally leave obvious boundary/security/integration gaps for
a later fix-up task.

Before committing:
- inspect every accepted A1/A2/A3A/A3B1/A3B2 signature you consume;
- run an adversarial self-review against this entire prompt;
- fix any issue you find in the SAME task;
- only then commit/push.

## 0. Current accepted state

A0=DONE/ACCEPTED, A1=DONE/ACCEPTED (A1A+A1B), A2=DONE/ACCEPTED (A2A+A2B),
A3=ACTIVE, A3A=DONE/ACCEPTED, A3B=ACTIVE, A3B1=DONE/ACCEPTED,
A3B2=DONE/ACCEPTED, A3B3=UNLOCKED/NEXT.

After this implementation: A3=ACTIVE, A3A=DONE/ACCEPTED, A3B=ACTIVE,
A3B1=DONE/ACCEPTED, A3B2=DONE/ACCEPTED, A3B3=REVIEW_PENDING. A4-A7 remain
LOCKED/FUTURE. Research remains unchanged: R2C=LOCKED/DO NOT RUN,
Phase 12B=LOCKED/DO NOT RUN, 2025 MODEL PERFORMANCE=UNCONSUMED, 2026
EXTERNAL HOLDOUT=UNTOUCHED.

## 1. Purpose

A3B3 exposes the already-accepted A1 AI Explanation and A2 Chart Review
through public FastAPI orchestration. It must preserve the product's
central invariant: deterministic server-owned analysis is authoritative;
AI is additive and non-authoritative; AI failure never destroys valid
deterministic analysis.

Implement BOTH capabilities in this one task:

A. `POST /api/v1/explanations/{symbol}?timeframe=H1`
B. `POST /api/v1/chart-review/{symbol}?timeframe=H1`

Do NOT add frontend, auth, history persistence, scanner, DB migrations,
rate limiting, production deployment, CORS, or public analysis IDs.

## 2. Do not change accepted domain contracts

Do NOT modify executable code under `app/analysis/`, `app/explanations/`,
`app/chart_review/`, `app/reference_quotes/`, `app/market_data/`,
`app/features/`, `app/signals/`, `app/risk/`, `app/persistence/`,
`app/backtest/`, `services/engine/research/`, or `apps/web/`. Do NOT tune
Gemini prompts/model/thinking level, A1 numeric grounding/retries/
timeouts, A2 reconciliation/retries/timeouts/image-size contract, A3A
risk semantics, or A3B2 quote freshness. Consume those accepted
contracts exactly. Expected executable work should be limited primarily
to `app/api/` plus `app/main.py`, plus tests/docs. Do NOT modify
`app/api/__init__.py` (refined historical research guards protect the
legacy API surface).

## 3. Existing accepted building blocks

Reuse, never reimplement: `app.api.analysis_service.AnalysisHttpService`,
`app.analysis.AnalysisBuildResult` (`build_analysis_context()`/
`build_chart_review_context()`), `app.explanations.ExplanationService` +
`app.explanations.gemini.build_gemini_provider`,
`app.chart_review.ChartReviewService` +
`app.chart_review.gemini.build_gemini_chart_vision_provider` +
`app.chart_review.build_chart_image_payload`, existing
`MarketDataService`/`BinanceSpotProvider`, existing
`ReferenceQuoteService`/`BinanceReferenceQuoteProvider`. Do NOT create
alternate feature/signal/risk logic under `app/api/`.

## 4. Trust boundary — non-negotiable

The client may select only `symbol`/`timeframe`, plus (for Chart Review)
raw chart-image bytes and the `Content-Type` describing the upload
format. The client must never be allowed to author authoritative
candles, current/quote price, quote timestamp/source, `FeatureRow`,
indicator values, technical score, signal strength, Technical Bias,
`RiskDecision`, entry/stop/targets, feature/strategy/risk version,
`AnalysisContext`/`ChartReviewContext`, or the authoritative market
snapshot. Do NOT define a request DTO that accepts those fields. Do NOT
accept an `AnalysisContext`/`DecisionSupportAnalysis` JSON body and then
"validate" it into authority — a user-supplied copy of a server response
remains user input.

## 5. Explanation endpoint contract

`POST /api/v1/explanations/{symbol}?timeframe=H1`. No authoritative
request body. Server flow: receive only symbol/timeframe -> use
`AnalysisHttpService` -> it independently resolves authoritative closed
candles + a fresh `ReferenceQuote` when available -> deterministic A3A
`AnalysisBuildResult` -> use that exact result -> call
`result.build_analysis_context()` -> only after the context is valid,
construct/use the AI provider -> call `ExplanationService.explain(context)`
-> return the deterministic `DecisionSupportAnalysis` plus a separate
safe AI Explanation object. Do not reconstruct `AnalysisContext` fields
manually. Do not send the client's earlier `GET /analysis` response back
into A1.

## 6. Explanation recomputation semantics

No immutable persisted `analysis_id` yet. A3B3 v0.1 must use the
architecture-approved server-recomputation path: symbol/timeframe ->
server-owned recomputation -> `AnalysisBuildResult` -> `AnalysisContext`
-> AI Explanation. The explanation response must include the
deterministic `DecisionSupportAnalysis` the explanation was actually
grounded against — `GET /analysis` and a later `POST /explanations` may
legitimately observe a slightly different authoritative quote; the
frontend must treat the explanation endpoint's included analysis as the
authoritative pair for that explanation, not assume it describes an
earlier client-side GET result. A5 may later replace recomputation with
a server-resolved immutable analysis/history record.

## 7. Public explanation response — do not expose A1 `failure_detail`

CRITICAL. Do NOT return the internal `ExplanationResult` directly as the
public FastAPI response model — it may carry `failure_detail`. Even
though accepted concrete Gemini errors are sanitized, the public HTTP
boundary must not rely on every future/internal failure detail remaining
safe. Create an API-only allowlisted model, preferably under
`app/api/ai_models.py`: `ExplanationHttpResponse{analysis,
ai_explanation}`, `PublicExplanationResult{status, reason_code,
provenance, sections, provider, model, latency_ms, token_usage}`. There
must be NO `failure_detail` field in the public model. Do NOT implement
this via `result.model_dump(exclude={"failure_detail"})` or another
denylist approach — construct the public response field-by-field using
an explicit allowlist.

## 8. Public explanation status / reason contract

Reuse the accepted `ExplanationStatus` values (`AVAILABLE`/
`UNAVAILABLE`/`TIMEOUT`/`INVALID_RESPONSE`/`GROUNDING_FAILURE`/
`PROVIDER_ERROR`). Add only an API-layer stable reason enum/code:
`PROVIDER_UNAVAILABLE`, `CONTEXT_UNAVAILABLE`, `TIMEOUT`,
`INVALID_RESPONSE`, `GROUNDING_FAILURE`, `PROVIDER_ERROR`. Rules:
`AVAILABLE` -> `reason_code=null`, sections present, provenance
returned. `UNAVAILABLE` because Gemini not configured/provider
initialization fails -> `PROVIDER_UNAVAILABLE`. `UNAVAILABLE` because
A3A refuses to construct a misleading A1 context ->
`CONTEXT_UNAVAILABLE`. Others map 1:1 by name. No internal provider
message, stack trace, `repr(exception)`, raw Gemini response, pydantic
validation text, or secret/env value is ever exposed.

## 9. A3A explanation compatibility guard

A3A already has `EXPLANATION_CONTEXT_UNREPRESENTABLE_RISK_STATE` via
`AnalysisBuildResult.build_analysis_context()`. If it occurs: do NOT
return HTTP 500, rewrite A1, lie by dropping the known reference quote,
or synthesize risk=None falsely reporting no reference entry. Instead:
HTTP 200, `analysis` = original valid `DecisionSupportAnalysis`,
`ai_explanation.status=UNAVAILABLE`, `reason_code=CONTEXT_UNAVAILABLE`,
`sections=null`. Provider construction/call must not happen in this
branch. The deterministic analysis remains authoritative and unchanged.

## 10. AI failure must not fail the explanation HTTP response

If deterministic analysis succeeds, `UNAVAILABLE`/`TIMEOUT`/
`INVALID_RESPONSE`/`GROUNDING_FAILURE`/`PROVIDER_ERROR` are feature
statuses, not HTTP endpoint failures — return HTTP 200 with deterministic
`analysis` still fully present. Only deterministic market/analysis
acquisition errors use A3B1's existing 4xx/5xx HTTP error semantics.

## 11. Explanation public-sanitization tests

Adversarial tests proving: an unexpected fake provider exception
containing `sk-public-secret-marker-001` may become an internal A1
`failure_detail` but the public JSON response does not contain the
marker; a malformed fake provider output containing
`sk-malicious-provider-output-002` causing pydantic validation failure
does not expose that marker; the public OpenAPI/response schema does not
contain `failure_detail`; no `str(exc)`/`repr(exc)` reaches the public
response; valid `AVAILABLE` sections remain fully present and unchanged.

## 12. Provider initialization must also degrade

The concrete builder (`build_gemini_provider()`) could theoretically fail
during configuration/SDK construction/a future SDK regression. If it
raises an ordinary `Exception`: do NOT fail deterministic analysis. Treat
the provider as unavailable (`ExplanationService(None)`) and return HTTP
200, `ai_explanation.status=UNAVAILABLE`, `reason_code=
PROVIDER_UNAVAILABLE`. Do not expose the builder exception. Do not catch
`BaseException`.

## 13. Provider created only after authoritative analysis/context

Prefer injecting a provider FACTORY, not an already-created Gemini
provider. Recommended: `get_explanation_provider_factory() -> callable
returning provider|None`. The factory should NOT create a client when
the dependency itself is resolved. Actual construction happens only
after deterministic analysis succeeds AND `AnalysisContext` builds
successfully. Therefore: invalid symbol, invalid timeframe, market-data
failure, A3A context compatibility failure must cause zero Gemini
provider constructions and zero Gemini API requests. This is deliberate.

## 14. Provider resource lifecycle

Exactly one provider object per explanation request is acceptable in
A3B3; call `ExplanationService`; in `finally`: `await provider.aclose()`.
Cleanup must occur for `AVAILABLE`/`TIMEOUT`/`INVALID_RESPONSE`/
`GROUNDING_FAILURE`/`PROVIDER_ERROR`/unexpected service error. If
`aclose()` itself raises an ordinary `Exception`: do not replace an
already-valid deterministic response with HTTP 500; swallow the cleanup
failure; do not expose its details. Do not catch `BaseException`.

## 15. Async / blocking boundary

A3B1/A3B2 market-data acquisition uses synchronous httpx/
`MarketDataService`. A3B3 routes must be async because A1/A2 services
are async. Do NOT call synchronous `AnalysisHttpService.build_analysis()`
directly on the event loop — use an appropriate worker-thread boundary
(e.g. `starlette.concurrency.run_in_threadpool`). Then run Gemini async
work on the event loop normally. Mandatory to avoid blocking the event
loop during Binance REST acquisition.

## 16. Chart Review endpoint contract

`POST /api/v1/chart-review/{symbol}?timeframe=H1`. Request body: RAW
IMAGE BYTES. Accepted media types: `image/png`, `image/jpeg`,
`image/webp`. Do NOT use `multipart/form-data` in A3B3 (no filename
needed/trusted; avoids a new multipart parser dependency; simpler
bounded-memory contract; the frontend can POST the selected
`File`/`Blob` directly with its own `Content-Type`). Document this
clearly for A4.

## 17. Chart Review server flow

1. validate/canonicalize symbol/timeframe using the existing market-data
   validators BEFORE expensive work; 2. validate HTTP upload metadata;
3. bounded-stream raw image bytes; 4. validate image format/MIME
   integrity; 5. construct the accepted A2 `ChartImagePayload` via
   `build_chart_image_payload()`; 6. acquire authoritative candle
   analysis server-side; 7. build `result.build_chart_review_context()`;
8. only then construct the `ChartVisionProvider`; 9. call
   `ChartReviewService.review(context, payload,
   user_selected_symbol=<canonical server selection>,
   user_selected_timeframe=<canonical server selection>)`; 10. return
   the accepted `ChartReviewResult`. Do NOT hand-build
   `ChartReviewContext`. Do NOT use an image-derived value as backend
   authority.

## 18. Chart Review does not need ReferenceQuote

A2 `ChartReviewContext` uses candle/features/signal/recent-candle
window/`market_data_as_of` — it does NOT use `RiskDecision` or
`ReferenceQuote`. Construct
`AnalysisHttpService(market_data_service, quote_service=None,
clock=clock)` for this route. Do NOT perform an unnecessary
`/api/v3/trades` request merely to review an image. Add a test proving
Chart Review performs zero reference-quote provider calls.

## 19. Raw image must be bounded before full materialization

CRITICAL HTTP memory boundary. Do NOT `data = await request.body()` and
only afterwards check 8 MiB — that allows an arbitrarily large request to
be fully materialized before A2's `MAX_CHART_IMAGE_BYTES` validation
executes. Implement a bounded streaming helper under `app/api/` (e.g.
`chart_upload.py`) using `request.stream()`, accumulating at most
`MAX_CHART_IMAGE_BYTES` plus only what is needed to detect overflow. As
soon as total bytes exceed `MAX_CHART_IMAGE_BYTES`, abort with HTTP 413
(`code=IMAGE_TOO_LARGE`). Must work even when `Content-Length` is
absent, lies, or claims a smaller body.

## 20. Content-Length defense in depth

If present: parse safely; negative/invalid -> HTTP 400 with a stable
code; `> MAX_CHART_IMAGE_BYTES` -> HTTP 413 before body iteration; zero
-> empty-image error. Do NOT rely on `Content-Length` as the only
enforcement — the streaming byte counter remains authoritative. Do not
echo the raw `Content-Length` header in errors.

## 21. MIME validation

Parse the HTTP `Content-Type` media token safely (e.g.
`image/png; charset=binary` -> `image/png`): normalize surrounding
whitespace, ASCII case, strip parameters after `;`. Require the
canonical MIME to be one of `ALLOWED_CHART_IMAGE_MIME_TYPES`.
Unsupported/missing -> HTTP 415, `code=UNSUPPORTED_IMAGE_MEDIA_TYPE`. Do
not echo arbitrary raw header contents in the error. Do NOT infer trust
from a filename — there is none in this raw-body contract.

## 22. MIME / byte signature consistency

A client-controlled `Content-Type` alone is not enough. Before Gemini
invocation, require a minimal format signature matching the declared
MIME: PNG starts with `89 50 4E 47 0D 0A 1A 0A`; JPEG starts with
`FF D8 FF`; WEBP has `bytes[0:4]=="RIFF"` and `bytes[8:12]=="WEBP"`. If
MIME and bytes disagree: HTTP 422, `code=INVALID_IMAGE_CONTENT`. Fixed
sanitized messages only; never raw bytes in any error. Do NOT add
Pillow/image-decoding dependencies in this slice — format-consistency
validation, not full image decoding.

## 23. Empty image

Zero-byte upload: HTTP 422, `code=EMPTY_IMAGE`. No Gemini. No
market-data network call. No quote call.

## 24. A2 validator remains final image-payload contract

After HTTP-layer checks, still call `build_chart_image_payload(data,
mime_type=canonical_mime)`. Do NOT bypass the accepted A2 builder — its
`<= 8 MiB` check/MIME allowlist/SHA256 digest/ephemeral raw-byte carrier
remain defense in depth. Map any unexpected `ChartImageValidationError`
to a sanitized 4xx response. Do not expose `str(exc)` if it contains
client-controlled MIME text.

## 25. Raw image privacy / ephemerality

Raw chart bytes must never appear in response JSON, HTTP error JSON,
log-friendly request DTO, exception repr, provider metadata,
`DecisionSupportAnalysis`, `ChartReviewResult` provenance, DB,
filesystem, or a temporary repo file. The only allowed safe image
identity is the existing SHA256 `content_digest`. Raw bytes live only
long enough to create `ChartImagePayload` and make the single
chart-provider invocation. No persistence in A3B3.

## 26. Chart Review provider initialization / cleanup

Same factory pattern as Explanation. Recommended
`get_chart_vision_provider_factory() -> callable returning
provider|None`. Construct provider only AFTER symbol/timeframe
validation, image validation, deterministic authoritative market
analysis, `ChartReviewContext` construction. If the builder raises an
ordinary `Exception`: use `ChartReviewService(None)` and return HTTP
200, `status=UNAVAILABLE`, with `authoritative_market_snapshot` still
present. Close the actual provider in `finally` via `await
provider.aclose()`. Cleanup exception must not destroy the response. No
`BaseException` swallowing.

## 27. Chart Review AI failure HTTP semantics

If authoritative market analysis succeeds, `AVAILABLE`/`UNAVAILABLE`/
`TIMEOUT`/`INVALID_RESPONSE`/`PROVIDER_ERROR` are all HTTP 200 — never
5xx. When `AVAILABLE`, reconciliation classification remains one of the
accepted `MATCH`/`SYMBOL_MISMATCH`/`TIMEFRAME_MISMATCH`/`STALE_CHART`/
`UNREADABLE_CHART`/`MISSING_CONTEXT`/`DATA_CONFLICT`. Do NOT add a new
classification or rename existing values. `GROUNDING_FAILURE` is an A1
status; A2's accepted `ChartReviewStatus` does not contain it — do NOT
add it to A2 in this task.

## 28. Chart Review response model

The accepted `ChartReviewResult` may be used directly as the FastAPI
`response_model` — `authoritative_market_snapshot`/`ai_chart_reading`
are structurally separate, raw image bytes are absent, `failure_detail`
is mechanically restricted to accepted safe literals. Do NOT flatten
`ai_chart_reading` into `authoritative_market_snapshot` or create merged
"best guess" price/symbol/timeframe fields.

## 29. User-selected chart hints

Pass `user_selected_symbol`/`user_selected_timeframe` to
`ChartReviewService` using the canonical server selection from the
authoritative analysis result/context — not a separate client body
field. These remain non-binding hints; do not modify the accepted A2
Gemini prompt.

## 30. Image validation must precede provider / market work

For invalid uploads (unsupported MIME, empty body, oversized body,
MIME/signature mismatch), prove zero Gemini provider constructions, zero
Gemini generate calls, zero Binance candle requests. Symbol/timeframe
validation should likewise occur before image processing and before any
network request.

## 31. Public HTTP error shape

Continue using `{"detail": {"code": ..., "message": ...}}`. Never expose
traceback, `repr(exception)`, raw SDK error, Gemini raw response,
Binance raw body, image bytes, client MIME header, secret/env value, or
filesystem path. Fixed safe messages for upload errors.

## 32. Deterministic analysis error semantics

Preserve A3B1 semantics: `EMPTY_MARKET_DATA`/
`INSUFFICIENT_FEATURE_HISTORY` -> 503, `INVALID_MARKET_DATA` -> 502,
`MISALIGNED_ANALYSIS_INPUT` -> 500, `INVALID_REFERENCE_QUOTE` mapped
safely, unexpected -> 500 `INTERNAL_ERROR` fixed generic message. Do not
expose `str(unexpected_exception)`. `MarketDataError` continues using
its sanitized existing code/status.

## 33. Existing GET /analysis must remain AI-free

`GET /api/v1/analysis/{symbol}?timeframe=...` must remain exactly the
deterministic A3B1/A3B2 endpoint — must NOT instantiate Gemini, require
`GEMINI_API_KEY`, call `ExplanationService`/`ChartReviewService`, or
change its response shape. Add a test where the AI provider factories
deliberately explode if called, then prove `GET /analysis` still
succeeds without touching them.

## 34. Recommended API file structure

```text
services/engine/app/api/
    ai_models.py
    ai_dependencies.py
    ai_service.py
    explanations.py
    chart_review.py
    chart_upload.py
```

Exact split may differ if equally clear. Do NOT modify
`app/api/__init__.py`.

## 35. Explanation service design

Recommended orchestration (inspect actual signatures/types first, do not
literally copy without checking): build via
`run_in_threadpool(AnalysisHttpService.build_analysis(...))`; try
`build.build_analysis_context()`, catching
`ExplanationContextUnrepresentableRiskStateError` for the
`CONTEXT_UNAVAILABLE` branch; else safely build the provider factory,
call `ExplanationService(provider).explain(context)`, map to the public
allowlist, close the provider in `finally`.

## 36. Chart Review service design

Recommended orchestration (inspect actual signatures first): build via
`run_in_threadpool` against an `AnalysisHttpService(..., quote_service=
None, ...)`; `build.build_chart_review_context()`; safely build the
chart provider factory; call `ChartReviewService(provider).review(
context, payload, user_selected_symbol=build.candle.symbol,
user_selected_timeframe=build.candle.timeframe)`; close the provider in
`finally`.

## 37. Public explanation model invariants

Mechanically validate `PublicExplanationResult`: `AVAILABLE` requires
`sections`, forbids `reason_code`; non-`AVAILABLE` requires
`reason_code`, forbids `sections`. `CONTEXT_UNAVAILABLE` requires
`status=UNAVAILABLE`; `provenance` may be null only there. Provider
`UNAVAILABLE` with a valid context retains `provenance`. No confidence/
probability fields. No `failure_detail` field. Use `extra="forbid"`
where appropriate.

## 38. Client spoofing tests — explanation

Send extra query params (`current_price=1`, `reference_entry=1`,
`technical_bias=BUY`, `signal_strength=100`, `confidence=99`,
`provider=fake`, `model=fake`, `risk_version=fake`) and/or a JSON body
containing fake authoritative fields. Prove none enter
`AnalysisHttpService` authoritative data, `AnalysisContext`, provider
request facts, or the returned deterministic analysis.

## 39. Client spoofing tests — chart review

Send extra query params (`current_price=1`, `authoritative_price=1`,
`visible_symbol=ETHUSDT`, `provider=fake`, `technical_bias=SELL`). Prove
they cannot mutate `authoritative_market_snapshot`, `ChartReviewContext`,
Technical Bias, or the reconciliation source of truth. Only the actual
image bytes may produce `IMAGE_EXTRACTION` observations.

## 40. Required explanation HTTP test matrix

Fully offline: SUCCESS (200, deterministic analysis included, AVAILABLE,
sections, exact provenance alignment, no `failure_detail` field); NO
GEMINI CONFIG (factory None -> UNAVAILABLE/PROVIDER_UNAVAILABLE);
PROVIDER FACTORY THROWS (secret marker not leaked); TIMEOUT; PROVIDER
ERROR; INVALID RESPONSE (marker not leaked); GROUNDING FAILURE; CONTEXT
UNREPRESENTABLE (provider factory call count == 0); QUOTE UNAVAILABLE
(explanation still attempted over `UNAVAILABLE_NO_REFERENCE_ENTRY`); NO
CLIENT AUTHORITY; ALIGNMENT; RESOURCE CLEANUP (aclose called exactly
once after normal completion / AI failure / timeout; cleanup exception
does not replace the response).

## 41. Required chart-upload test matrix

Fully offline: MIME (valid PNG/JPEG/WEBP accepted, parameters/uppercase
normalize, missing/`application/pdf` -> 415, malicious marker not
echoed); EMPTY (zero bytes -> 422, zero market/Gemini calls); SIZE
(exactly `MAX_CHART_IMAGE_BYTES` accepted, `MAX+1` rejected 413, lying
smaller `Content-Length` still rejected by stream counter, `Content-
Length > MAX` rejected before body processing, malformed/negative ->
400, no raw size/header text echoed); SIGNATURE (PNG MIME + JPEG bytes
rejected, JPEG MIME + PNG bytes rejected, WEBP MIME + random bytes
rejected, correct signatures accepted, no raw bytes in error); PRIVACY
(embedded marker absent from response/error, only digest identifies
image); A2 BUILDER (actually invoked; envelope digest/byte_length
correspond to exact uploaded bytes).

## 42. Required chart review HTTP test matrix

Fully offline: AVAILABLE (200, accepted `ChartReviewResult`,
authoritative snapshot from server market data, `ai_chart_reading`
separate, `IMAGE_EXTRACTION` fields `authoritative=False`, canonical
hints passed); NO PROVIDER; PROVIDER FACTORY THROWS; TIMEOUT;
PROVIDER_ERROR; INVALID_RESPONSE (only fixed accepted `failure_detail`);
UNREADABLE; SYMBOL_MISMATCH (authoritative snapshot stays backend
symbol); DATA_CONFLICT or another non-MATCH preserved, not
flattened/overridden; NO REFERENCE QUOTE (chart route performs no
`ReferenceQuote` request at all); NO CLIENT AUTHORITY; RESOURCE CLEANUP.

## 43. Provider factory / network test safety

VERY IMPORTANT. No A3B3 automated test may use a real `GEMINI_API_KEY`,
real Binance, or real Gemini — even if the developer machine has
`services/engine/.env` with a valid `GEMINI_API_KEY`. All endpoint tests
must override market-data service, quote service (when Explanation
requires it), explanation provider factory, chart provider factory, and
clock. Add a structural/runtime guard proving the focused API test suite
never invokes `build_gemini_provider`'s/`build_gemini_chart_vision_
provider`'s real network path or `settings.binance_base_url` over real
transport. Concrete A1B/A2B providers have already been separately live
validated and accepted; A3B3 tests HTTP orchestration, not Gemini
availability.

## 44. Zero live requests in this task

Do NOT perform a Gemini smoke, Binance quote smoke, Binance kline smoke,
or curl against live services. No live provider request is needed for
A3B3 implementation — A1B/A2B/A3B2's concrete providers are already
separately accepted on real-provider evidence. This task validates
orchestration fully offline.

## 45. Regression tests

Prove unchanged: `GET /health`, `GET /api/v1/market-data/{symbol}/
candles`, `GET /api/v1/analysis/{symbol}?timeframe=...` (exact response
model still `DecisionSupportAnalysis`, no AI fields added, does not
require `GEMINI_API_KEY`, no Gemini builder/provider invoked). Historical
research guards still green, no frozen legacy path expansion/rewrite
required.

## 46. Import / boundary tests

New A3B3 API files must not import from `services/engine/research/`,
`app.persistence`, `sqlalchemy`, `alembic`, `psycopg`/`psycopg2`,
`asyncpg`. No history write. No DB write. No user/account/auth
dependency. Gemini-specific imports stay isolated to the already-accepted
concrete provider modules and the API composition/dependency wiring that
calls their builders. Do not import Gemini SDK types into public
response models.

## 47. OpenAPI / route documentation

Explanation route: no authoritative JSON body schema; symbol path;
timeframe query; documented safe response model. Chart route: because
`Request.stream()` is used rather than FastAPI `Body`/`UploadFile`,
manually document request-body content types in OpenAPI if necessary
(`image/png`/`image/jpeg`/`image/webp` as binary body formats). Do not
weaken bounded streaming just to get automatic OpenAPI docs. Test that
OpenAPI exposes the routes and intended response models/body media
types.

## 48. Main application

Update `services/engine/app/main.py`: register explanation router;
register chart-review router; keep market-data router, analysis router,
`/health`. Update stale module documentation/version if appropriate. Do
NOT add CORS, auth, rate limiting, or deployment config.

## 49. No new dependency required

Because Chart Review uses raw request bytes, do NOT add
`python-multipart`. No new image library required. Prefer no
`pyproject.toml` change. Do not solve unrelated packaging/deployment
issues in A3B3 — A7 owns that if needed.

## 50. User-facing semantics

Document: AI Explanation explains the server's deterministic result,
cannot modify it, is not a prediction/confidence probability, failure
leaves deterministic analysis usable. Chart Review: screenshot
extraction is `IMAGE_EXTRACTION`, `authoritative=False`, backend market
snapshot remains authoritative, reconciliation surfaces conflicts rather
than silently choosing the image. Do not use "AI confidence"/"win
probability"/"guaranteed signal"/"predicted price"/"AI-verified price".

## 51. Performance / request multiplication

Explanation request external calls in production may include
ReferenceQuote, candles, Gemini explanation. Chart Review external calls:
candles, Gemini vision. Chart Review must NOT additionally fetch
ReferenceQuote. Do not add hidden retries beyond accepted A1/A2 retry
owners. Do not add provider SDK retries. A7 later owns
quotas/coalescing/caching/circuit-breakers/rate-limiting/concurrency
tuning.

## 52. Failure-isolation self-review before commit

Before committing, manually inspect implementation and prove: (A) Gemini
builder throws -> deterministic response survives; (B) Gemini generate
throws -> deterministic response survives; (C) A1 validation/grounding
fails -> deterministic response survives; (D) A3A explanation context
compatibility guard fires -> deterministic response survives; (E) chart
upload is 20 MiB -> rejected before full materialization/before provider
call; (F) chart says PNG but bytes are JPEG -> rejected before provider
call; (G) vision provider reports ETH on BTC request -> authoritative
BTC snapshot remains BTC, reconciliation says mismatch; (H) user sends
`current_price=1` -> nothing authoritative changes; (I)
`GEMINI_API_KEY` absent -> app still starts and deterministic GET still
works; (J) provider close raises -> response still survives; (K) no live
provider is reachable from tests. If any item fails, fix it before
commit in this SAME task.

## 53. Documentation

Create `docs/A3B3_AI_HTTP_ORCHESTRATION.md`,
`reviews/OPTION_A_A3B3_REVIEW_CHECKLIST.md`. Save this exact
implementation prompt as
`prompts/OPTION_A_A3B3_AI_HTTP_ORCHESTRATION_PROMPT.md`. Update as
needed: `CURRENT_PHASE.md`, `README.md`,
`docs/A3_DECISION_SUPPORT_API.md`, `docs/PRODUCT_ARCHITECTURE.md`,
`docs/AI_EXPLANATION_CONTRACT.md`, `docs/ROADMAP.md`,
`docs/DECISIONS.md`, `docs/TESTING_STRATEGY.md`. Do not rewrite
historical decisions. Add next sequential decision: D92 — A3B3 AI
Explanation + Chart Review HTTP orchestration implementation. Status in
D92: A3B3=REVIEW_PENDING. Do NOT mark A3B3 accepted.

## 54. Test layout

Recommended new tests: `services/engine/tests/api/test_explanations.py`,
`test_chart_review.py`, `test_chart_upload.py`, `test_ai_boundaries.py`.
May organize differently if equally clear. Keep current `tests/api`
tests green.

## 55. Validation

Fully offline. From `services/engine`: `./.venv/bin/ruff check .`,
`./.venv/bin/pytest -q tests/api`, `./.venv/bin/pytest -q
tests/test_historical_guard_scope.py`, `./.venv/bin/pytest -q`. No live
Gemini. No live Binance. Push and verify normal GitHub CI. Required:
`engine=success`, `web=success`. Do not call a partial/focused green
suite "PASS" if full CI is red.

## 56. Scope verification

Before commit, run `git diff` checks proving zero executable diff under
`app/analysis/`, `app/explanations/`, `app/chart_review/`,
`app/reference_quotes/`, `app/market_data/`, `app/features/`,
`app/signals/`, `app/risk/`, `app/persistence/`, `app/backtest/`,
`services/engine/research/`, `apps/web/`. Expected executable diff:
`app/api/*`, `app/main.py`, plus tests/docs. If accepted domain code
appears in the diff unexpectedly, STOP and inspect why before
committing.

## 57. Git

Prefer ONE implementation/hardening commit directly on top of
`ba8188d6afb7796f6469d80c1f24d4f4d3bbcaf5`. Preferred message: `feat:
add AI explanation and chart review HTTP orchestration`. Do not
intentionally split small "fix" commits that could have been caught by
the required pre-commit self-review. Push origin/main.

## 58. Final report

Return the exact `# VSignal A3B3 AI HTTP Orchestration Report` format
specified in the task, ending exactly: "A3B3 implementation and
pre-review hardening are complete and ready for external review. AI
Explanation and Chart Review are publicly orchestrated without allowing
AI/provider/upload failures to replace or mutate authoritative
deterministic analysis; A3B3 remains REVIEW_PENDING."
