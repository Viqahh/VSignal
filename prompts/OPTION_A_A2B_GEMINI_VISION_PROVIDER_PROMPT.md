Use Ponytail FULL.

Repository:
Viqahh/VSignal

Starting reviewed HEAD:
350c65d65de537b14272049dd5695b2fa5a0d715

Implement:

A2B — Concrete Gemini Multimodal Chart Vision Adapter

A2A is DONE / ACCEPTED.
A2B is now UNLOCKED.

This task implements the concrete Gemini adapter and offline test harness only.

DO NOT make a live Gemini API request in this implementation task.
DO NOT start A3.
DO NOT add a public upload endpoint.
DO NOT add frontend/auth/DB persistence.
DO NOT alter accepted A2A semantics.
DO NOT alter A1/A1B.
DO NOT alter research.

After this implementation:

A2  = ACTIVE
A2A = DONE / ACCEPTED
A2B = REVIEW_PENDING

A2B remains REVIEW_PENDING until:
1. external code review passes; AND
2. a separately authorized real-image Gemini smoke succeeds or yields
   reviewed real-provider evidence.

============================================================
1. ACCEPTED A2A CONTRACT — DO NOT CHANGE
============================================================

The adapter plugs into the accepted:

    ChartVisionProvider.generate(
        request: ChartVisionProviderRequest,
        payload: ChartImagePayload,
    ) -> ChartVisionProviderResponse

Do not modify the provider-neutral contract unless a concrete SDK constraint
makes it impossible. If that occurs, STOP and report the incompatibility
instead of silently redesigning A2A.

Retain mechanically:

image observations:
    source = IMAGE_EXTRACTION
    authoritative = false

classification set:
    MATCH
    SYMBOL_MISMATCH
    TIMEFRAME_MISMATCH
    STALE_CHART
    UNREADABLE_CHART
    MISSING_CONTEXT
    DATA_CONFLICT

precedence:
    UNREADABLE_CHART
    > MISSING_CONTEXT
    > SYMBOL_MISMATCH
    > TIMEFRAME_MISMATCH
    > STALE_CHART
    > DATA_CONFLICT
    > MATCH

STALE_AFTER_BARS = 2
strict <

CURRENT_PRICE_CONFLICT_ATR_MULTIPLIER = 1.0
strict >

ChartReviewService:
    MAX_ATTEMPTS = 1
    TIMEOUT_SECONDS = 20.0

Do NOT revise those timeout/retry values yet.
Real A2B vision latency must be measured first.

============================================================
2. GEMINI PROVIDER FREEZE
============================================================

Use the already-installed:

    google-genai==2.23.0

Use:

    Gemini Interactions API

Specifically:

    client.aio.interactions.create(...)

Freeze:

    GEMINI_CHART_PROVIDER_VERSION = "gemini-chart-interactions-v0.1"
    GEMINI_CHART_MODEL = "gemini-3.8-flash"
    GEMINI_CHART_THINKING_LEVEL = "low"
    GEMINI_CHART_MEDIA_RESOLUTION = "high"
    GEMINI_CHART_STORE_INTERACTION = False
    GEMINI_CHART_MAX_OUTPUT_TOKENS = 4096
    GEMINI_CHART_SDK_RETRY_ATTEMPTS = 0

Use the same environment secret name:

    GEMINI_API_KEY

Do NOT add a second API key.

Do not expose it to:
    frontend
    NEXT_PUBLIC_*
    result/provenance
    logs
    repr
    exception messages

Use SecretStr.

============================================================
3. FILES
============================================================

Recommended implementation:

services/engine/app/chart_review/gemini_config.py
services/engine/app/chart_review/gemini_prompt.py
services/engine/app/chart_review/gemini.py

Tests:

services/engine/tests/chart_review/test_gemini_config.py
services/engine/tests/chart_review/test_gemini_prompt.py
services/engine/tests/chart_review/test_gemini.py

Also add:

services/engine/scripts/smoke_gemini_chart_review.py

The smoke script is prepared in this task but MUST NOT be executed against
the real API during implementation.

Exact file boundaries may differ if a cleaner design is justified.

============================================================
4. IMAGE TRANSPORT
============================================================

Use INLINE image data.

Do NOT use:
    Gemini Files API
    GCS
    external URLs

Reason:

A2A already limits screenshots to <= 8 MiB and the image is transient,
one-request user input.

Inside the Gemini adapter only:

    base64.b64encode(payload.data).decode("utf-8")

Build Interactions input equivalent to:

    [
        {
            "type": "text",
            "text": <chart extraction prompt>,
        },
        {
            "type": "image",
            "data": <base64 image>,
            "mime_type": payload.envelope.mime_type,
            "resolution": "high",
        },
    ]

The exact order may be text->image or image->text if SDK behavior proves one
necessary, but freeze one order and test it.

The base64 image string is secret-like transient request content.

It MUST NOT appear in:
    logs
    repr
    exceptions returned by adapter
    ChartReviewResult
    provenance
    test failure messages where avoidable

Never return the base64 value from helper functions intended for logging.

============================================================
5. PROMPT CONTRACT
============================================================

Create a Gemini-specific system instruction.

The model is a chart-reading extractor/reviewer, NOT a predictor.

Require:

- inspect only the supplied screenshot;
- extract only information visible or visually inferable from that image;
- do not use external market knowledge;
- do not use current market prices from memory;
- do not predict future price;
- do not produce trading confidence/probability/win-rate;
- do not claim guaranteed BUY/SELL/profit;
- do not manufacture missing fields;
- use null/empty fields when unreadable or absent;
- user-selected symbol/timeframe are NON-BINDING INTENT HINTS only;
- never copy user-selected symbol/timeframe into visible_symbol /
  visible_timeframe unless actually visible in the screenshot;
- `visible_current_price` means a clearly visible current/last-price marker,
  not an arbitrary OHLC value or indicator;
- visible timestamp must be returned only when a timestamp AND its UTC
  interpretation are actually supportable from the screenshot;
- if timezone cannot safely be interpreted as UTC, visible_timestamp = null;
- visible price levels are image-derived observations only;
- support/resistance candidates are visual screenshot observations only,
  never authoritative market levels;
- trend_structure is a qualitative visual description only, not a forecast;
- visible_indicators are literal visible indicator names/labels/values
  observed on screen;
- annotations are literal chart/user annotations;
- limitations explain extraction uncertainty qualitatively without numeric
  confidence.

Do not include authoritative backend market prices in the Gemini prompt.

Do not include A1 fact catalogs.

Do not include research metrics.

============================================================
6. STRUCTURED JSON OUTPUT
============================================================

Use Gemini native structured JSON output:

    response_format = {
        "type": "text",
        "mime_type": "application/json",
        "schema": ...
    }

The schema must correspond exactly to the accepted ChartReading-compatible
payload.

Preferred approach:

    ChartReading.model_json_schema()

provided the google-genai Interactions API accepts it unchanged.

Do not weaken ChartReading merely to satisfy Gemini.

If the real SDK rejects an aspect of the generated JSON schema during
OFFLINE request construction or MockTransport tests, use a narrowly defined
Gemini-specific raw schema that can be deterministically transformed into
the existing ChartReading input shape WITHOUT changing A2A.

If such a provider-specific schema is introduced:
- it must be strict;
- it must not contain confidence/probability/prediction fields;
- it must never contain authoritative=true;
- its deterministic translation must add no new information;
- ChartReviewService remains the final validator of ChartReading.

Do not silently redesign A2A.

============================================================
7. INTERACTIONS CALL
============================================================

Call equivalent to:

    await client.interactions.create(
        model=GEMINI_CHART_MODEL,
        input=<text + inline image>,
        system_instruction=...,
        generation_config={
            "thinking_level": GEMINI_CHART_THINKING_LEVEL,
            "max_output_tokens": GEMINI_CHART_MAX_OUTPUT_TOKENS,
        },
        response_format={
            "type": "text",
            "mime_type": "application/json",
            "schema": ...,
        },
        store=False,
        stream=False,
    )

No tools.

Do NOT enable:
    Google Search
    URL Context
    code execution
    function calling
    file search
    computer use
    grounding tools

No:
    previous_interaction_id
    background mode
    conversation state

One chart review = one stateless model interaction.

============================================================
8. SDK RETRY OWNERSHIP
============================================================

A2A ChartReviewService owns the application timeout/attempt budget.

Gemini SDK must NOT silently multiply attempts.

Reuse the VERIFIED A1B behavior conceptually:

    GEMINI_CHART_SDK_RETRY_ATTEMPTS = 0

google-genai==2.23.0 has the already-verified mutation issue where
HttpRetryOptions(attempts=0) is coerced during client construction before
the lazy Interactions resource reads it.

Do not modify A1B.

In the A2B builder, independently apply the already-reviewed correction:

after genai.Client(...) construction,
before client.aio.interactions is first accessed:

    client._api_client._http_options.retry_options.attempts = 0

Document why.

Add a REAL genai.Client + httpx.MockTransport test proving:

one ChartVisionProvider.generate()
=
exactly one outbound HTTP attempt

under a retryable upstream response.

Do not rely only on a fake interactions object for this guarantee.

============================================================
9. ERROR MAPPING
============================================================

Mirror the accepted A1B translated Interactions exception surface:

from:

    google.genai._gaos.lib.compat_errors

Handle:

    APITimeoutError
    APIConnectionError
    APIError

Map statuses safely.

Retryable:

    408
    429
    5xx
    timeout
    connection

Non-retryable:

    400
    401
    403
    404
    409
    422
    deterministic other 4xx

Translate to ChartVisionProviderError.

Never use raw:

    str(exc)
    repr(exc)
    response body
    request body
    headers

in the public/internal result.

Provider-specific sanitized messages are allowed inside the adapter, but
ChartReviewService already maps provider errors to the accepted fixed:

    "chart vision provider error"

Do not change that A2A behavior.

Also safely handle:

- interaction status != completed;
- missing output_text;
- malformed JSON.

No raw Gemini response text in an exception.

============================================================
10. RESPONSE
============================================================

On a completed valid JSON response return:

    ChartVisionProviderResponse(
        provider="GEMINI",
        model=interaction.model or GEMINI_CHART_MODEL,
        output=<parsed dict>,
        token_usage=<interaction usage total tokens if available>,
    )

Do not reconcile inside the adapter.

Do not decide MATCH/MISMATCH inside Gemini provider.

Do not add `authoritative=true`.

ChartReviewService remains responsible for:
    ChartReading validation
    claim validation
    deterministic reconciliation
    authoritative snapshot separation

============================================================
11. PROVIDER BUILDER
============================================================

Implement:

    build_gemini_chart_vision_provider(...)

or equivalently clear name.

If GEMINI_API_KEY is absent:

    return None

Do not crash engine startup.

Reuse a shared async client per provider instance.

Implement:

    async aclose()

Do not create a new client per image review.

Do not share mutable per-request payload state.

Concurrent generate() calls must be isolated.

============================================================
12. OFFLINE TESTS
============================================================

All normal tests must remain offline.

Test at minimum:

Provider config:
- model exact;
- thinking low;
- resolution high;
- store false;
- output token limit exact;
- SDK retry attempts zero;
- API key SecretStr;
- missing key => builder returns None.

Input:
- actual payload bytes are base64 encoded;
- decoding sent base64 produces exactly payload.data;
- exact MIME type preserved;
- `resolution="high"` present on the image content item;
- one and only one image supplied;
- no File API;
- no URL/URI used;
- user symbol/timeframe hints are text hints only;
- prompt explicitly forbids copying hints unless visible.

Privacy:
- raw image bytes not in request repr;
- base64 image not in exception/result repr;
- key not in repr;
- SDK exception body secret sentinel never leaks through sanitized adapter
  exception/result.

Structured response:
- exact response_format mime type is application/json;
- structured schema present;
- completed valid JSON -> ChartVisionProviderResponse;
- token usage propagated;
- model metadata propagated;
- malformed JSON -> sanitized non-retryable ChartVisionProviderError;
- missing output -> sanitized provider error;
- non-completed interaction -> sanitized provider error;
- no provider output is reconciled in adapter.

Errors:
- 400 non-retryable;
- 401 non-retryable;
- 403 non-retryable;
- 404 non-retryable;
- 408 retryable;
- 409 non-retryable;
- 422 non-retryable;
- 429 retryable;
- representative 500/503 retryable;
- timeout retryable;
- connection error retryable;
- unknown deterministic 4xx non-retryable.

Retry:
- actual google-genai Client + MockTransport proves SDK max retries resolve to 0;
- one provider.generate() causes one HTTP request;
- A2A default MAX_ATTEMPTS remains exactly 1.

Lifecycle/concurrency:
- aclose closes client;
- concurrent generate calls do not mix image bytes/request metadata.

Boundary:
- no app.explanations import required by chart_review Gemini adapter;
- no research import;
- no public API route;
- no DB;
- no frontend.

============================================================
13. SMOKE SCRIPT — PREPARE ONLY, DO NOT RUN LIVE
============================================================

Add:

    services/engine/scripts/smoke_gemini_chart_review.py

It must accept a local image path, for example:

    ./\.venv/bin/python scripts/smoke_gemini_chart_review.py \
        --image /path/to/chart.png \
        --symbol BTCUSDT \
        --timeframe H1

Support only A2A MIME allowlist.

Use:
    services/engine/.env
    GEMINI_API_KEY

Do not print API key.

Do not print:
    raw image
    base64
    raw SDK exception
    full raw provider response

The script should run through the real ChartReviewService with one
synthetic, deterministic trusted ChartReviewContext.

The synthetic context is for plumbing/reconciliation smoke only.
Never describe it as live market data.

Safe smoke output should contain only:

    LIVE_SMOKE = PASS/FAIL
    STATUS:
    ELAPSED_MS:
    PROVIDER:
    MODEL:
    TOKEN_USAGE:
    CLASSIFICATION:
    WARNINGS:
    READABLE:
    SYMBOL_PRESENT:
    TIMEFRAME_PRESENT:
    TIMESTAMP_PRESENT:
    CURRENT_PRICE_PRESENT:
    IMAGE_DIGEST_PREFIX:

If status != AVAILABLE:
print only the safe service status/fixed failure category.

Do not print extracted free-form annotations/limitations in the default
smoke output.

A PASS means:

    status == AVAILABLE

The reconciliation classification does NOT need to be MATCH because the
smoke uses a synthetic backend context and a real arbitrary screenshot.

Do NOT execute this live script in this implementation task.

============================================================
14. REAL-LIVE GATE — DEFERRED
============================================================

After external code review, we will separately run ONE real chart screenshot.

Initial live test will use the existing default:

    TIMEOUT_SECONDS = 20.0
    MAX_ATTEMPTS = 1

Do NOT preemptively raise timeout.

If default live smoke TIMEOUTs, the later diagnostic may use a runtime-only
larger timeout without changing production constants, exactly as done for
A1B.

Acceptance of A2B will require evidence for:
- real image reaches Gemini;
- structured chart reading returns;
- ChartReviewService accepts it safely;
- real latency is measured;
- extracted fields remain IMAGE_EXTRACTION / authoritative=false;
- no secret/image data leak;
- Gemini failure is gracefully contained if encountered.

============================================================
15. DOCS / STATUS
============================================================

Create:

    docs/A2B_GEMINI_VISION_PROVIDER.md
    reviews/OPTION_A_A2B_REVIEW_CHECKLIST.md

Update as needed:

    CURRENT_PHASE.md
    docs/ROADMAP.md
    docs/A2_CHART_REVIEW.md
    docs/DECISIONS.md
    docs/TESTING_STRATEGY.md
    README.md

Save this implementation prompt as:

    prompts/OPTION_A_A2B_GEMINI_VISION_PROVIDER_PROMPT.md

Status after code implementation:

    A0  = DONE / ACCEPTED
    A1  = DONE / ACCEPTED
    A2  = ACTIVE
    A2A = DONE / ACCEPTED
    A2B = REVIEW_PENDING
    A3+ = LOCKED / FUTURE

Do NOT mark A2B accepted.

============================================================
16. SCOPE
============================================================

Expected executable changes only within:

    services/engine/app/chart_review/gemini*.py
    services/engine/tests/chart_review/test_gemini*.py
    services/engine/scripts/smoke_gemini_chart_review.py

Small provider-neutral __init__.py exports are acceptable if necessary.

Do NOT modify accepted implementations in:

    app/chart_review/context.py
    app/chart_review/image.py
    app/chart_review/models.py
    app/chart_review/provider.py
    app/chart_review/reconciliation.py
    app/chart_review/service.py

If the concrete adapter genuinely requires an A2A change, STOP and report
why before modifying it.

Also unchanged:

    app/explanations/
    app/market_data/
    app/features/
    app/signals/
    app/risk/
    app/api/
    app/main.py
    app/config.py
    alembic/
    research/
    apps/web/

============================================================
17. VALIDATION
============================================================

Run:

    cd services/engine
    ./.venv/bin/ruff check .
    ./.venv/bin/pytest -q tests/chart_review
    ./.venv/bin/pytest -q

No live Gemini calls.

Normal CI:
- no GEMINI_API_KEY
- no network
- no live Binance

============================================================
18. GIT
============================================================

One separate A2B implementation commit on top of:

    350c65d65de537b14272049dd5695b2fa5a0d715

Preferred commit:

    feat: add Gemini chart vision provider

Push origin/main.
Verify CI.

============================================================
19. FINAL REPORT
============================================================

Return:

# VSignal A2B Gemini Vision Provider Report

## Status
PASS / FAIL

## Git
exact SHA
commit message
push status
working tree

## Phase
A2A = DONE / ACCEPTED
A2B = REVIEW_PENDING

## Gemini configuration
model
provider version
thinking level
media resolution
store setting
SDK retry setting
max output tokens

## Image transport
confirm inline base64 only
confirm exact bytes/MIME
confirm no File API/URL

## Structured output
schema source
JSON response format
translation behavior if any

## Error policy
exact retryable/non-retryable mapping
secret/raw-response redaction

## Retry ownership
proof SDK retries resolve to zero
proof one generate = one HTTP attempt
A2A remains max_attempts=1

## Privacy
proof key/raw image/base64 do not leak

## Lifecycle
client reuse
aclose
concurrency isolation

## Smoke script
confirm created
confirm NOT executed live

## Tests
focused chart-review count
full local count
ruff
exact CI run
actual CI pytest count

## Scope
confirm accepted A2A implementation unchanged
confirm A1/research/API/DB/web unchanged

## Deferred live gate
state exact command to run AFTER external review.

End exactly:

`A2B implementation is ready for external review. No live Gemini Vision request was made in this task; A2B remains REVIEW_PENDING until the concrete adapter passes external review and a separately authorized real-image smoke.`
