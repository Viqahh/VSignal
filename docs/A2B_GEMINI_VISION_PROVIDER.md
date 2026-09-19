# A2B Gemini Chart Vision Provider Adapter (`gemini-chart-interactions-v0.1`)

**Status: A2B — DONE / ACCEPTED (D82).** A2B implements the first concrete
`ChartVisionProvider` behind A2A's accepted, unchanged provider-neutral
core (`context.py`/`image.py`/`models.py`/`provider.py`/`prompt.py`/
`reconciliation.py`/`claims.py`/`service.py`). No public HTTP endpoint
exists yet — that remains A3. External review accepted A2B (and therefore
A2 as a whole) after (1) code review passed and the D81 hardening pass
landed, and (2) a separately authorized real-image Gemini smoke succeeded
end-to-end (`STATUS: AVAILABLE`/`LIVE_SMOKE = PASS`). See "Live-provider
acceptance evidence (D82)" below and `docs/DECISIONS.md` D82.

```text
A0  = DONE / ACCEPTED
A1  = DONE / ACCEPTED   (A1A + A1B)
A2  = DONE / ACCEPTED   (A2A + A2B; D82)
A2A = DONE / ACCEPTED   (D79)
A2B = DONE / ACCEPTED   (this document; D82)
A3  = UNLOCKED / NEXT
A4+ = LOCKED / FUTURE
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
"schema": build_gemini_chart_response_schema()}` — **not** the raw
`ChartReading.model_json_schema()` (see "External-review hardening" below
for why). `build_gemini_chart_response_schema()` derives the sent schema
deterministically from `ChartReading.model_json_schema()` by recursively
stripping keywords outside Gemini's documented Interactions
structured-output subset — `ChartReading` itself is never modified. The
adapter extracts `interaction.output_text` and `json.loads()`s it into the
raw dict handed to `ChartVisionProviderResponse.output` — **A2A's full
`ChartReading` validation, claims validation, and reconciliation still run
afterward in `ChartReviewService`**, against the accepted, unmodified
model, regardless of the sanitized request schema — the adapter never
bypasses them, never reconciles, never decides a classification, and never
sets `authoritative=true` anywhere.

## External-review hardening (post-D80)

A narrow hardening pass addressed three external-review findings without
reopening A2A or A2B's accepted design:

1. **Sanitized structured-output schema** (`gemini_prompt.py`,
   `build_gemini_chart_response_schema()`). The raw
   `ChartReading.model_json_schema()` carries JSON-Schema keywords outside
   Gemini's documented Interactions structured-output subset —
   `const`/`default` (from `ImageObservation.source`/`.authoritative`
   `Literal` fields with defaults) and `pattern` (from the Decimal
   string-validation branch). `_strip_unsupported_schema_keywords()`
   recursively removes exactly `{"const", "default", "pattern"}` —
   everywhere they occur, and no other keyword — leaving all structural
   keywords (`$defs`/`$ref`/`type`/`format`/`title`/`description`/`enum`/
   `items`/`prefixItems`/`minItems`/`maxItems`/`minimum`/`maximum`/
   `anyOf`/`oneOf`/`properties`/`additionalProperties`/`required`) intact.
   `ChartReading` itself is never edited; `ChartReviewService`'s
   `ChartReading.model_validate()` remains the sole authoritative
   validator of whatever Gemini actually returns — the sanitized schema
   only shapes the outbound request. Proven two ways:
   `test_gemini_prompt.py`'s `test_sanitized_schema_contains_no_
   unsupported_gemini_keywords` recursively walks the built schema, and
   `test_raw_chart_reading_schema_still_contains_unsupported_keywords`
   proves the raw schema still carries `const`/`default`/`pattern` (so the
   sanitizer does real, necessary work). `test_gemini.py`'s
   `test_real_sdk_transmits_sanitized_schema_and_exact_image_bytes` wires a
   real `genai.Client` to `httpx.MockTransport`, captures the actual
   serialized HTTP request body, and asserts the sanitized schema — not
   the raw one — is what google-genai actually transmits. The system
   instruction was also adjusted to tell the model to supply only the
   extracted `"value"` for image-observation fields, never inventing or
   promoting its own `"source"`/`"authoritative"` — those remain assigned
   mechanically by A2A after parsing, as before.

2. **Base64 image redacted from `repr()`** (`gemini_prompt.py`,
   `_SensitiveBase64`). `build_gemini_chart_content()` previously placed a
   plain `str` containing the full base64 screenshot into the image
   content dict, so `repr(content)`/`repr(kwargs)` exposed it (the
   existing tests checked only raw bytes, never the encoded form).
   `_SensitiveBase64(str)` overrides only `__repr__()` to return
   `"<redacted-inline-image>"` — equality, hashing, `str()`,
   `isinstance(x, str)`, and `json.dumps()` all still see the identical
   underlying character data, so the real HTTP body is byte-for-byte
   unchanged. Never converted back to a plain `str` before reaching the
   SDK. Proven via fake-resource repr checks
   (`test_base64_encoded_image_never_in_request_or_kwargs_repr`,
   `test_base64_encoded_image_never_appears_literally_in_content_repr`), a
   JSON round-trip check
   (`test_sensitive_base64_serializes_identically_to_plain_str_in_json`),
   and the same real `genai.Client` + `httpx.MockTransport` body-inspection
   test above, which decodes the transmitted base64 back to the exact
   original screenshot bytes.

3. **Live smoke reports actual `TOKEN_USAGE`**
   (`scripts/smoke_gemini_chart_review.py`,
   `_TokenUsageCapturingProvider`). The smoke previously printed
   `"TOKEN_USAGE: not exposed by ChartReviewResult"` even though the A2B
   provider already receives `token_usage` on
   `ChartVisionProviderResponse` — A2A's `ChartReviewResult`/
   `AiChartReading` just doesn't surface it. Rather than modifying any
   accepted A2A model, the smoke script (only) now wraps the real
   `GeminiChartVisionProvider` in a narrow diagnostic decorator that
   delegates `generate()` unchanged and retains only
   `last_provider`/`last_model`/`last_token_usage` — never the output
   dict, image bytes, base64, request, or raw SDK interaction. The wrapper
   is passed into `ChartReviewService` in place of the real provider; the
   smoke now prints the real `TOKEN_USAGE: <int or None>` after the
   service call completes. Production/provider concurrency semantics are
   unchanged — this wrapper exists only in the opt-in smoke script.
   Also fixed in the same script: the synthetic candle's `close_time` was
   always `open_time + 1 hour` regardless of the selected `--timeframe`;
   `_synthetic_context()` now derives the duration from
   `app.market_data.symbols.TIMEFRAME_SECONDS` (M15/H1/H4), and
   `_validate_timeframe()` rejects an unsupported `--timeframe` before the
   run starts. This remains synthetic reconciliation-plumbing data only —
   never live market data.

None of these three changes touch `ChartReading`, any other accepted A2A
model, or any accepted A2A implementation file; A2B's frozen constants
(model/thinking-level/media-resolution/store/max-output-tokens/SDK-retry-
attempts) and A2A's `MAX_ATTEMPTS=1`/`TIMEOUT_SECONDS=20.0` are all
unchanged. A2B remains `REVIEW_PENDING`.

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
change without altering accepted A2A models. The opt-in smoke script now
works around this without touching A2A: it wraps the real provider in a
diagnostic `_TokenUsageCapturingProvider` (see "External-review hardening"
above) that observes `ChartVisionProviderResponse.token_usage` directly,
at the adapter boundary, and prints it — `ChartReviewResult` itself still
carries no `token_usage` field.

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

`services/engine/tests/chart_review/` — 113 A2B tests (262 total in the
package, up from 239 pre-hardening), all fully offline, in the same
two-layer pattern A1B established, now joined by a third file,
`test_smoke_gemini_chart_review.py`, covering the smoke script's
diagnostic-only helpers (loaded by file path via `importlib`, since the
script lives outside `testpaths`):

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
repr (including the encoded form, not just raw bytes); a fake secret
embedded in a translated SDK exception's body proven never to leak
through the sanitized adapter exception; structured schema equals
`build_gemini_chart_response_schema()` — the sanitized derivative, never
the raw `ChartReading.model_json_schema()` — with a recursive walk proving
no unsupported keyword remains and the raw schema still carries
`const`/`default`/`pattern`; valid JSON ->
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

## Live smoke procedure

`scripts/smoke_gemini_chart_review.py` — never collected by pytest
(outside `testpaths=["tests"]`) and never run in normal CI. Accepts a
local image path (`--image`, `--symbol`, `--timeframe`), restricted to
A2A's MIME allowlist. Requires a real `GEMINI_API_KEY` in
`services/engine/.env`/the environment; runs the real image through the
real `ChartReviewService` (wrapped in the diagnostic-only
`_TokenUsageCapturingProvider`, D81), against one synthetic, deterministic,
trusted `ChartReviewContext` used only for reconciliation plumbing — never
described as live market data, and no live Binance call is made. Prints
no API key, no raw image bytes, no base64, no raw SDK exception, and no
full raw provider response; on a non-`AVAILABLE` result it prints only the
safe status and the fixed sanitized `failure_detail`; free-form prose
(`annotations`/`limitations`) is never printed in the default output. A
`PASS` means `status == AVAILABLE`; the reconciliation `classification`
does **not** need to be `MATCH`, since the smoke context is synthetic and
the screenshot is a real, arbitrary image.

## Live-provider acceptance evidence (D82)

After the D80 implementation and D81 hardening pass, this script was run
against the real Gemini Interactions API, using the existing default
`TIMEOUT_SECONDS=20.0`/`MAX_ATTEMPTS=1` policy first, then a runtime-only
larger timeout for a later diagnostic (not preemptively raised in
production, exactly as done for A1B in D74).

**Two quota-blocked probes (recorded as quota exhaustion, not code
defects):** a diagnostic at the production-default
`timeout_seconds=20.0`/`max_attempts=1` returned `STATUS: TIMEOUT` at
`20015.3ms`; a runtime-only `timeout_seconds=30.0` diagnostic also
returned `STATUS: TIMEOUT`, at `30005.6ms`. A subsequent text-only control
call returned a `RateLimitError` at `1389.1ms`, and Google AI Studio
independently confirmed the project's Free Tier quota was exceeded
(`RPM 9/5`, `RPD 21/20`; TPM within limit). **These two timeouts are
recorded as Free Tier request/rate-quota exhaustion during repeated
development probing — not as evidence that the A2B vision adapter is
defective, and not as justification to raise the frozen 20-second
production timeout.** Production launch must not rely on this Free Tier
quota.

**The successful real-image run (the acceptance evidence):** after the
daily quota reset, exactly one new real-image diagnostic ran, with a
runtime-only `timeout_seconds=60.0`/`max_attempts=1`/SDK retries=0 (no
production constant changed), a real BTC chart screenshot,
`user_selected_symbol_hint=BTCUSDT`, `user_selected_timeframe_hint=H1`:

```text
STATUS: AVAILABLE
ELAPSED_MS: 15513.2
LIVE_SMOKE = PASS
PROVIDER: GEMINI
MODEL: gemini-3.8-flash
TOKEN_USAGE: 1774
CLASSIFICATION: MISSING_CONTEXT
WARNINGS: ['CHART_CONTEXT_INCOMPLETE']
READABLE: True
SYMBOL_PRESENT: False
TIMEFRAME_PRESENT: True
TIMESTAMP_PRESENT: False
CURRENT_PRICE_PRESENT: False
IMAGE_DIGEST_PREFIX: 1d1b1825b18e
```

`AVAILABLE` + `LIVE_SMOKE = PASS` proves the real multimodal provider path
completed end-to-end through the actual Interactions API, with
`ChartReviewService` accepting the response safely and capturing real
`provider`/`model`/`token_usage` metadata via the D81 diagnostic wrapper.
Observed latency (15.5132s) is below the frozen 20-second production
`TIMEOUT_SECONDS` — this single successful sample is **not** treated as
grounds to change `TIMEOUT_SECONDS`; provider latency/SLO characterization
remains an A7 responsibility. `CLASSIFICATION=MISSING_CONTEXT` (not
`MATCH`) is expected and is **not** an acceptance failure — the smoke uses
a synthetic authoritative backend context against a real, arbitrary
screenshot.

**Extraction-quality observation (backlog, not a defect):**
`readable=true` and a correctly extracted `visible_timeframe` prove Gemini
could inspect the image; `visible_symbol`/`visible_timestamp` absent are
both consistent with the frozen non-guessing contract (the screenshot
lacked a clear authoritative BTCUSDT label, so the model correctly
declined to copy the non-binding hint; no safely-UTC-interpretable
timestamp was visible, so `visible_timestamp` correctly stayed `null`
rather than being guessed). The screenshot visually contained a
current-price marker that Gemini did not extract as
`visible_current_price` — **recorded as an A2B live extraction-quality
observation for the backlog, not as an adapter failure, not as a
reconciliation bug, not as justification to weaken any A2A validation, and
not as justification to tune the Gemini prompt from a single sample.**
Extraction-quality evaluation across multiple representative screenshots
is deferred to later UAT / production-quality validation.

## A2B acceptance (D82) — what it proves and does not prove

A2B acceptance proves: a real screenshot reaches Gemini; Gemini returns
structured chart-reading output; the concrete adapter works with the real
Interactions API; `ChartReviewService` accepts the response safely; actual
provider/model/token metadata is captured; accepted A2A validation and
deterministic reconciliation execute against a real response;
image-derived observations remain non-authoritative
(`source=IMAGE_EXTRACTION`/`authoritative=false`) on a real response, not
just in offline fakes; no live-provider integration blocker remains for
continuing product work.

A2B acceptance does **not** prove: perfect OCR/extraction accuracy for
every screenshot; that every screenshot will expose
symbol/timeframe/timestamp/current price; that Gemini latency is always
`<=20` seconds; provider uptime/SLO; quota sufficiency for production
traffic; public upload security; multi-user isolation; production
concurrency capacity. Those remain A3/A7/UAT responsibilities. See
`docs/DECISIONS.md` D82 and `reviews/OPTION_A_A2B_REVIEW_CHECKLIST.md`.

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
