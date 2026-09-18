# A2B Gemini Chart Vision Provider Adapter (`gemini-chart-interactions-v0.1`)

**Status: A2B — REVIEW_PENDING.** A2B implements the first concrete
`ChartVisionProvider` behind A2A's accepted, unchanged provider-neutral
core (`context.py`/`image.py`/`models.py`/`provider.py`/`prompt.py`/
`reconciliation.py`/`claims.py`/`service.py`). No public HTTP endpoint
exists yet. A2B remains `REVIEW_PENDING` until (1) external code review
passes, and (2) a separately authorized real-image Gemini smoke succeeds
or yields reviewed real-provider evidence.

```text
A0  = DONE / ACCEPTED
A1  = DONE / ACCEPTED   (A1A + A1B)
A2  = ACTIVE
A2A = DONE / ACCEPTED   (D79)
A2B = REVIEW_PENDING    (this document)
A3+ = LOCKED / FUTURE
```

## Provider / SDK / API / model

```text
Provider: Google Gemini API
SDK:      google-genai==2.23.0
API:      Interactions API (client.aio.interactions.create)
Model:    gemini-3.8-flash

GEMINI_CHART_PROVIDER_VERSION  = "gemini-chart-interactions-v0.1"
GEMINI_CHART_MODEL             = "gemini-3.8-flash"
GEMINI_CHART_THINKING_LEVEL    = "low"
GEMINI_CHART_MEDIA_RESOLUTION  = "high"
GEMINI_CHART_STORE_INTERACTION = false
GEMINI_CHART_MAX_OUTPUT_TOKENS = 4096
GEMINI_CHART_SDK_RETRY_ATTEMPTS = 0
```

Same pinned SDK, Interactions API, and model as A1B — already verified by
directly inspecting the pinned wheel during A1B's implementation (see
`docs/A1B_GEMINI_PROVIDER.md`); not re-verified here since it is the same
package version. `client.aio.interactions.create(...)` is used, not the
legacy `generateContent` path.

## Package layout

```text
services/engine/app/chart_review/
  gemini_config.py   # frozen constants, GeminiChartSettings (GEMINI_API_KEY, SecretStr)
  gemini_prompt.py    # GEMINI_CHART_SYSTEM_INSTRUCTION, text-prompt + multimodal content builders
  gemini.py            # GeminiChartVisionProvider, build_gemini_chart_vision_provider()
```

No Gemini SDK type crosses into A2A's provider-neutral domain models —
these three modules are the only place in `app.chart_review` that imports
`google.genai`. `gemini_config.py` is deliberately independent of A1B's
`app.explanations.gemini_config` — no cross-import between A1 and A2,
matching A2A's own self-contained pattern (e.g. `claims.py` not importing
`app.explanations`). It resolves the **same** `GEMINI_API_KEY` environment
variable name as A1B (reuse of the secret name, never a second key) via
its own independent `pydantic_settings.BaseSettings` subclass,
`GeminiChartSettings`.

## Accepted A2A contract — unchanged

The adapter plugs into A2A's existing, unmodified provider-neutral
contract:

```python
class ChartVisionProvider(Protocol):
    async def generate(
        self, request: ChartVisionProviderRequest, payload: ChartImagePayload
    ) -> ChartVisionProviderResponse: ...
```

No A2A file was modified to implement A2B — `context.py`/`image.py`/
`models.py`/`provider.py`/`prompt.py`/`reconciliation.py`/`service.py` are
all byte-for-byte unchanged (verified by `git diff`). Every A2A guarantee
this adapter plugs into remains exactly as accepted (D79):
`source=IMAGE_EXTRACTION`/`authoritative=false` on every observation; the
seven-value reconciliation classification set and its precedence order;
`STALE_AFTER_BARS=2` (strict `<`); `CURRENT_PRICE_CONFLICT_ATR_
MULTIPLIER=1.0` (strict `>`); `ChartReviewService`'s `MAX_ATTEMPTS=1`/
`TIMEOUT_SECONDS=20.0` (deliberately **not** revised in this task — real
A2B vision latency must be measured first, exactly as A1B's own
`TIMEOUT_SECONDS` was only revised after real-latency evidence, D74).

## Image transport — inline base64 only

A2A already limits screenshots to `<= MAX_CHART_IMAGE_BYTES` (8 MiB) and
the image is transient, one-request user input — no Gemini Files API, no
GCS, no external URL is used. Inside `gemini_prompt.py`'s
`build_gemini_chart_content()`:

```python
base64.b64encode(payload.data).decode("utf-8")
```

The frozen Interactions `input` content order is **text, then exactly one
image**:

```python
[
    {"type": "text", "text": <deterministic JSON text prompt>},
    {
        "type": "image",
        "data": <base64 image>,
        "mime_type": payload.envelope.mime_type,
        "resolution": "high",
    },
]
```

No `file_id`/`uri`/`url` key ever appears on the image content item —
verified directly in tests. The base64 string is built and used only
inside this one content list, for the duration of one `generate()` call;
it is never returned from a helper intended for logging, never placed in
an exception message, and never appears in `ChartReviewResult`/provenance
(A2A's own `ChartImagePayload` already guarantees `payload.data` itself
never appears in `repr()`/`str()` — see `docs/A2_CHART_REVIEW.md`).

## System instruction

A static, versioned system instruction
(`gemini_prompt.GEMINI_CHART_SYSTEM_INSTRUCTION`) establishes the model as
a chart-reading extractor/reviewer, never a predictor — reinforces, but
never replaces, A2A's mechanical validation (`ChartReading`'s strict
schema, `validate_chart_reading_claims()`, and `reconcile()` all still run
on every response regardless of what this instruction says). Requires:
inspect only the supplied screenshot; extract only what is visible or
visually inferable; no external market knowledge; no remembered market
prices; no future-price prediction; no confidence/probability/win-rate;
no guaranteed BUY/SELL/profit claim; never manufacture a missing field
(null/empty instead); user-selected symbol/timeframe hints are
**non-binding intent hints only** — never copied into
`visible_symbol`/`visible_timeframe` unless actually visible in the
screenshot; `visible_current_price` means a clearly visible current/
last-price marker, never an arbitrary OHLC value or indicator reading;
`visible_timestamp` is returned only when a timestamp **and** a safe UTC
interpretation of it are both actually supportable from the screenshot
(otherwise left `null` — A2A's own `ChartReading` schema validator
independently rejects a naive/non-UTC timestamp regardless, so this is
belt-and-suspenders, not the only defense); `visible_price_levels`/
`support_candidates`/`resistance_candidates` are image observations only,
never authoritative market levels; `trend_structure` is a qualitative
visual description only, never a forecast; `visible_indicators`/
`annotations` are literal visible labels/annotations; `limitations`
explains extraction uncertainty qualitatively, never as a numeric score.
No authoritative backend market price, no A1 fact catalog, and no research
metric is ever included in the prompt — none of those are fields on
`ChartVisionProviderRequest` to begin with.

## Structured output

`response_format = {"type": "text", "mime_type": "application/json",
"schema": ChartReading.model_json_schema()}` — the schema is taken
**directly** from A2A's own accepted `ChartReading` model, unmodified; no
Gemini-specific translation layer was needed (the real SDK's request
construction does not locally validate schema shape against the model it
targets — it only serializes and sends the schema as request-body JSON,
so this was verified safe by direct inspection of the schema output and
by the offline `httpx.MockTransport` tests exercising real request
construction, without requiring a live call). `ChartReading` was never
weakened to satisfy Gemini. The adapter extracts `interaction.output_text`
and `json.loads()`s it into the raw dict handed to
`ChartVisionProviderResponse.output` — **A2A's full `ChartReading`
validation, claims validation, and reconciliation still run afterward in
`ChartReviewService`** — the adapter never bypasses them, never
reconciles, never decides a classification, and never sets
`authoritative=true` anywhere.

## Generation configuration

```text
model             = "gemini-3.8-flash"
generation_config.thinking_level     = "low"
generation_config.max_output_tokens  = 4096
store             = false
stream            = false
```

No thought summaries requested; no thought content exposed; no background
generation; no `previous_interaction_id`; no tools (no Google Search, URL
Context, Code Execution, File Search, Computer Use, function calling, or
any other grounding tool). One chart review is one stateless model
interaction.

## Retry ownership — `ChartReviewService` remains the sole owner

Same verified `google-genai==2.23.0` defect as A1B (`docs/DECISIONS.md`
D72): `_api_client.py`'s `retry_args()` helper (built for the legacy
tenacity-based `Models`/`Files` retry path, but called unconditionally
during `BaseApiClient.__init__`) mutates the *shared* `HttpRetryOptions`
object in place, coercing `attempts=0` -> `attempts=1` before the
lazily-constructed Interactions bridge ever reads it. Independently
re-applied (not imported from A1B — A1B is unmodified) in
`build_gemini_chart_vision_provider()`:

```python
client = genai.Client(
    api_key=...,
    http_options=types.HttpOptions(
        retry_options=types.HttpRetryOptions(attempts=GEMINI_CHART_SDK_RETRY_ATTEMPTS)  # 0
    ),
)
# Work around the SDK's own attempts=0->1 coercion (see gemini_config.py).
client._api_client._http_options.retry_options.attempts = GEMINI_CHART_SDK_RETRY_ATTEMPTS
```

Verified directly against the pinned SDK, not just fakes:
`test_configured_provider_disables_sdk_retries` inspects the constructed
client's resolved `http_options.retry_options.attempts == 0`;
`test_configured_provider_resolves_zero_max_retries_for_interactions` and
`test_real_sdk_interactions_resolved_max_retries_is_zero` inspect the
Interactions bridge's own `sdk_configuration.retry_config.max_retries ==
0`; `test_real_sdk_makes_exactly_one_http_attempt_on_retryable_failure`/
`test_real_sdk_makes_exactly_one_http_attempt_on_transport_failure` drive
a real `genai.Client` against an `httpx.MockTransport` and count actual
HTTP attempts. `test_adapter_does_not_independently_retry` proves the
adapter itself calls `interactions.create()` exactly once per
`generate()` call regardless of failure. `ChartReviewService`'s frozen
`MAX_ATTEMPTS=1`/`TIMEOUT_SECONDS=20.0` are unchanged.

## Error mapping

`client.aio.interactions.create(...)` never lets a raw `GenAiError` or raw
`httpx` exception reach the adapter — the SDK's own `async_wrap_sdk_call`
translates every failure first, via
`google.genai._gaos.lib.compat_errors`, exactly as verified for A1B
(`docs/DECISIONS.md` D72). The adapter catches the real translated
exception surface (`APITimeoutError`/`APIConnectionError`/`APIError`) and
maps it to a sanitized, policy-classified `ChartVisionProviderError`:

```text
retryable:
  408, 429, 5xx (500-599), APITimeoutError, APIConnectionError
non-retryable:
  400, 401, 403, 404, 409, 422, other 4xx
```

`APITimeoutError` is caught before the broader `APIConnectionError` (it is
a subclass); the mapping reads `.status_code`, never message substring
matching, never the exception's own `str()`/`repr()` (which the real SDK
embeds the raw response body in). Also handled: `interaction.status !=
"completed"`, a missing/empty `output_text`, and malformed JSON — each a
sanitized, non-retryable `ChartVisionProviderError`. No raw Gemini
response text ever appears in an exception message.

**`ChartReviewService`'s own error-sanitization behavior is unchanged**:
every `ChartVisionProviderError` — regardless of the adapter's own
internal sanitized message — is mapped by `ChartReviewService` to the
single fixed `failure_detail`, `"chart vision provider error"` (or
`"provider produced no response"`/`"invalid chart vision response"`/
`"chart vision response violates content policy"` for the other failure
paths). The adapter's own sanitized message matters for the `retryable`
flag and for adapter-level debugging, not for what ultimately reaches
`ChartReviewResult`.

## Provider metadata

On success, `ChartVisionProviderResponse.provider = "GEMINI"` (never
Gemini-generated), `model = interaction.model or GEMINI_CHART_MODEL`, and
`token_usage = interaction.usage.total_tokens` when `usage` is present,
else `None` — never invented. **Note**: A2A's own `ChartReviewResult`/
`AiChartReading` contract does not currently surface `token_usage` in the
final result (unlike A1A's `ExplanationResult`) — this is an accepted A2A
model shape, not an A2B omission, and is not something this task may
change without altering accepted A2A models.

## Secret handling

`GeminiChartSettings` (`pydantic_settings.BaseSettings`) resolves
`GEMINI_API_KEY` as a `pydantic.SecretStr` — masked by construction in
`repr()`/`str()`. `build_gemini_chart_vision_provider()` reads it via
`get_secret_value()` only at client construction. The key is never logged,
never placed in `ChartVisionProviderError`/`ChartReviewResult`, never
included in the request payload sent to Gemini beyond transport-layer
auth, and never hardcoded or committed. No API key appears in any test —
the offline suite uses `GeminiChartSettings(gemini_api_key=None,
_env_file=None)`/`GeminiChartSettings(gemini_api_key="not-a-real-key-000",
_env_file=None)` (a placeholder string) with file-based env loading
explicitly disabled for test determinism. When no key is configured,
`build_gemini_chart_vision_provider()` returns `None` — compatible with
`ChartReviewService(None)` -> `ChartReviewStatus.UNAVAILABLE`. Application
startup never crashes merely because Gemini is unavailable.

## Client lifecycle

`GeminiChartVisionProvider` owns one `google.genai.client.AsyncClient`
reference (`client.aio`) for its lifetime — a new HTTP client is never
constructed per `generate()` call. `await provider.aclose()` closes it
explicitly. `GeminiChartVisionProvider` holds no mutable per-request
state — every `generate()` call builds its own local content list and
reads only the shared, read-only `self._client` reference.
`test_concurrent_generate_calls_do_not_mix_image_bytes_or_metadata` runs
five concurrent `generate()` calls, each with distinct image bytes, and
confirms no cross-contamination.

## Offline test strategy

`services/engine/tests/chart_review/` — 90 A2B tests (239 total in the
package, up from 149 pre-A2B), all fully offline, in the same two-layer
pattern A1B established:

1. **Fake-client tests** (`test_gemini_config.py`, `test_gemini_prompt.py`,
   `test_gemini.py`) — `gemini_fakes.py` doubles
   (`FakeGeminiClient`/`FakeInteractionsResource`/`FakeInteraction`/
   `FakeUsage`) plus `make_status_error(status_code)`/`make_timeout_error()`/
   `make_connection_error()` helpers building the REAL translated
   `compat_errors` exception types.
2. **Real-SDK compatibility tests** (`test_gemini.py`) — a real
   `google.genai.Client`/`AsyncClient` wired to an `httpx.MockTransport`,
   exercising the actual pinned SDK's own translation/retry-resolution
   layer, mirroring A1B's `test_gemini_sdk_compat.py`.

Covers: exact model/`store`/`thinking_level`/`max_output_tokens`/SDK
retry-attempts configuration; missing-key returns `None`; actual payload
bytes proven base64-encoded and decodable back to the exact original
bytes; exact MIME type preserved; `resolution="high"` present; exactly one
image content item; no File API/URI reference; user hints proven
text-only and never promoted into `visible_symbol`/`visible_timeframe`;
raw image bytes and base64 proven absent from request/exception/result
repr; a fake secret embedded in a translated SDK exception's body proven
never to leak through the sanitized adapter exception; structured schema
equals `ChartReading.model_json_schema()` exactly; valid JSON ->
`ChartVisionProviderResponse` with provider/model/token-usage mapped;
malformed JSON/missing output/non-`"completed"` status each map to a
sanitized non-retryable error; every retryable/non-retryable status code
(400/401/403/404/409/422 vs. 408/429/500/502/503/504), transport
timeout/connection error, and an unknown deterministic 4xx (451), each
exercised through both the fake-client and real-SDK layers; the adapter
never independently retries; client reuse across repeated calls and
`aclose()` delegation; five concurrent `generate()` calls proven not to
cross-contaminate image bytes or request metadata; a structural guard
proving none of `gemini.py`/`gemini_config.py`/`gemini_prompt.py` imports
`research`/`ml_model`/`ml_economic_target`/`r2_dataset`/`r2_model` or
`app.explanations`. No `GEMINI_API_KEY` and no real network call anywhere
in the offline suite.

## Live smoke procedure (prepared only — NOT run in this task)

`scripts/smoke_gemini_chart_review.py` — never collected by pytest
(outside `testpaths=["tests"]`) and never run in normal CI. Accepts a
local image path (`--image`, `--symbol`, `--timeframe`), restricted to
A2A's MIME allowlist. Requires a real `GEMINI_API_KEY` in
`services/engine/.env`/the environment; runs the real image through the
real `ChartReviewService`, against one synthetic, deterministic, trusted
`ChartReviewContext` used only for reconciliation plumbing — never
described as live market data, and no live Binance call is made. Prints
no API key, no raw image bytes, no base64, no raw SDK exception, and no
full raw provider response; on a non-`AVAILABLE` result it prints only the
safe status and the fixed sanitized `failure_detail`; free-form prose
(`annotations`/`limitations`) is never printed in the default output. A
`PASS` means `status == AVAILABLE`; the reconciliation `classification`
does **not** need to be `MATCH`, since the smoke context is synthetic and
the screenshot is a real, arbitrary image.

**This script was not executed in this implementation task.** The first
real invocation is a separately authorized step, after external code
review, using the existing default `TIMEOUT_SECONDS=20.0`/`MAX_ATTEMPTS=1`
(not preemptively raised — if the default live smoke times out, a later
diagnostic may use a runtime-only larger timeout without changing the
production constants, exactly as done for A1B in D74).

## A2B acceptance will require (deferred)

1. Real evidence that an actual image reaches Gemini and a structured
   chart reading returns.
2. `ChartReviewService` accepting that real response safely.
3. Measured real latency.
4. Confirmation that extracted fields remain
   `IMAGE_EXTRACTION`/`authoritative=false` on a real response, not just
   in offline fakes.
5. Confirmation no secret/image data leaked during the real run.
6. Confirmation a Gemini failure, if encountered, is gracefully contained.

None of this evidence exists yet — A2B is implementation-complete and
offline-tested only. See `reviews/OPTION_A_A2B_REVIEW_CHECKLIST.md`.

## Scope discipline

No public FastAPI route; A3 not started; no frontend; no DB migration; no
user auth; no change to any accepted A2A implementation file
(`context.py`/`image.py`/`models.py`/`provider.py`/`prompt.py`/
`reconciliation.py`/`service.py`, all byte-for-byte unchanged); no change
to `app.explanations/`, `app.market_data/`, `app.features/`,
`app.signals/`, `app.risk/`, `app.api/`, `app.main.py`, `app.config.py`,
`services/engine/alembic/`, `services/engine/research/`, or `apps/web/`;
no accepted research evidence modified; no historical guard baseline SHA
moved.
