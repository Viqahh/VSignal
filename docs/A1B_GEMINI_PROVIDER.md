# A1B Gemini Provider Adapter (`gemini-interactions-v0.1`)

**Status: A1B — REVIEW_PENDING.** A1B implements the first concrete
`ExplanationProvider` behind A1A's accepted, unchanged provider-neutral core
(`context.py`/`facts.py`/`models.py`/`grounding.py`/`claims.py`/
`service.py`/`provider.py`). No public HTTP endpoint exists yet.

```text
A0  = DONE / ACCEPTED
A1  = ACTIVE
A1A = DONE / ACCEPTED
A1B = REVIEW_PENDING    (this document)
A2  = LOCKED pending A1 completion/review
```

## Provider / SDK / API / model

```text
Provider: Google Gemini API
SDK:      google-genai==2.23.0
API:      Interactions API (client.aio.interactions.create)
Model:    gemini-3.8-flash

GEMINI_PROVIDER_VERSION = "gemini-interactions-v0.1"
GEMINI_MODEL            = "gemini-3.8-flash"
GEMINI_THINKING_LEVEL   = "low"
GEMINI_STORE_INTERACTION = false
GEMINI_SDK_RETRY_ATTEMPTS = 1
GEMINI_MAX_OUTPUT_TOKENS  = 4096
```

`google-genai==2.23.0` genuinely exposes an Interactions API
(`google.genai._gaos.interactions`/`google.genai.client.AsyncClient.
interactions`), and `"gemini-3.8-flash"` is a real literal in that
version's `Model` type — verified by downloading and inspecting the actual
pinned wheel, not assumed. `client.aio.interactions.create(...)` is used,
not the legacy `generateContent` path.

## Package layout

```text
services/engine/app/explanations/
  gemini_config.py   # frozen constants, GeminiSettings (GEMINI_API_KEY, SecretStr)
  gemini_prompt.py    # GEMINI_SYSTEM_INSTRUCTION, build_gemini_input()
  gemini.py            # GeminiExplanationProvider, build_gemini_provider()
```

No Gemini SDK type crosses into the provider-neutral domain models —
`gemini.py` is the only module that imports `google.genai`.

## Stateless privacy contract

Every production call sets `store=False` explicitly (the Interactions API
stores by default). `previous_interaction_id` and `background` are never
sent. No Gemini interaction state is persisted by A1B. This is enforced by
`GeminiExplanationProvider.generate()` unconditionally passing
`store=GEMINI_STORE_INTERACTION` (`False`), and tested directly
(`test_store_is_always_false`).

## No external grounding/tools

The adapter never sets `tools`, never enables Google Search / URL Context /
Code Execution / File Search / Maps / function calling / Computer Use. The
only information Gemini receives is the already-approved
`ExplanationProviderRequest` fields (contract/prompt/schema versions,
Technical Bias terminology, positioning constraints, fact catalog, allowed
fact-id allowlist, required output sections) — VSignal's backend market
data remains the sole authoritative source. Verified by
`test_no_tools_no_background_no_previous_interaction_id`.

## Deterministic provider input

`build_gemini_input(request)` serializes `ExplanationProviderRequest` (via
`model_dump(mode="json")`) to canonical JSON — sorted keys, compact stable
separators (`","`, `":"`), UTF-8 — and sends it as the interaction's plain
`str` `input`. No internal Python object repr; no field beyond the request
model's own eight approved fields.

## System instruction

A static, versioned system instruction (`GEMINI_SYSTEM_INSTRUCTION`)
reinforces — never replaces — A1A's mechanical validation: explain only
supplied facts; no future-price prediction; no profitability claim; no
confidence/win-probability output; no invented/modified market/risk
numbers; no outside knowledge; every evidence item must cite `fact_refs`;
contradicting evidence always addressed; no invented risk levels when
`risk.status != AVAILABLE`; return only the requested JSON. No secret or
user identifier appears in it.

## Structured output

`response_format = {"type": "text", "mime_type": "application/json",
"schema": ProviderExplanationOutput.model_json_schema()}` — Gemini's native
structured-output support, not free-form Markdown/code-fence parsing. The
adapter extracts `interaction.output_text` and `json.loads()`s it into the
raw dict handed to `ProviderResponse.output`. **A1A's full schema/
grounding/claims validation still runs afterward** — the adapter never
bypasses it merely because Gemini claims schema compliance.

## Generation configuration

```text
model             = "gemini-3.8-flash"
generation_config.thinking_level     = "low"
generation_config.max_output_tokens  = 4096
store             = false
stream            = false
```

No thought summaries requested; no thought content exposed; no background
generation.

## Retry ownership — A1A remains the sole owner

`google-genai`'s default retry behavior (confirmed by inspecting
`_gaos/google_genai.py`) retries up to 4 additional times (5 total
attempts) on `408`/`409`/`429`/`5XX` with exponential backoff — which would
silently multiply A1A's own `MAX_ATTEMPTS=2` retry loop. The adapter
disables this at client construction:

```python
genai.Client(
    api_key=...,
    http_options=types.HttpOptions(
        retry_options=types.HttpRetryOptions(attempts=1)  # 1 = no retries
    ),
)
```

Verified directly: `test_configured_provider_disables_sdk_retries` inspects
the constructed client's resolved `http_options.retry_options.attempts ==
1`, and `test_adapter_does_not_independently_retry` proves the adapter
itself calls `interactions.create()` exactly once per `generate()` call
regardless of the failure. A1A's frozen `MAX_ATTEMPTS`/`TIMEOUT_SECONDS`
are unchanged.

## Error mapping

Gemini transport/API failures are translated into A1A's existing
`ProviderError(message, retryable=...)`, classified by HTTP status
(`google.genai._gaos.errors.GenAiError.status_code`) — never fragile
message substring matching:

```text
retryable:
  408, 429, 5xx (500-599), httpx.TimeoutException, httpx.TransportError
non-retryable:
  400, 401, 403, 404, other 4xx
```

An unexpected ordinary exception not covered above is already caught by
A1A's D70 safety boundary (`_generate_with_retry()`'s last-resort
`except Exception`) and becomes a safe `PROVIDER_ERROR` — the adapter does
not need, and does not add, its own catch-all. `BaseException` is never
caught.

## Error-message sanitization

`ProviderError.message` never contains the raw Gemini response body,
headers, request payload, API key, full exception repr, or provider-
returned content — only stable, sanitized strings such as `"gemini rate
limited (429)"`, `"gemini authentication failed (401)"`, `"gemini
transient server error (503)"`, `"gemini connection error"`, `"gemini
malformed structured response"`. Verified directly:
`test_sanitized_error_contains_no_secret_or_raw_body` constructs an error
whose raw body contains a fake secret and confirms it never appears in the
resulting `ProviderError` message.

## Provider metadata

On success, `ProviderResponse.provider = "GEMINI"` (never Gemini-generated),
`model = interaction.model or GEMINI_MODEL` (the actual model identifier
the SDK response reports, falling back to the configured constant), and
`token_usage = interaction.usage.total_tokens` when `usage` is present, else
`None` — never invented.

## Interaction completion checks

A successful result requires `interaction.status == "completed"` and
non-empty `interaction.output_text`, which then `json.loads()`s
successfully. Any other status (`"incomplete"`/`"failed"`/`"cancelled"`/
`"budget_exceeded"`/etc.), missing output, or malformed JSON maps to a
sanitized, non-retryable `ProviderError` — never returned as a partial or
truncated `AVAILABLE` result.

## Secret handling

`GeminiSettings` (`pydantic_settings.BaseSettings`) resolves `GEMINI_API_KEY`
as a `pydantic.SecretStr` — masked by construction in `repr()`/`str()`.
`build_gemini_provider()` reads it via `get_secret_value()` only at client
construction, explicitly, rather than relying on the SDK's own ambiguous
environment-variable auto-detection. The key is never logged, never placed
in `ProviderError.message`/`failure_detail`, never included in the request
payload sent to Gemini (it is transport-layer auth only), and never
hardcoded or committed. No API key appears in any test — the offline suite
uses `GeminiSettings(gemini_api_key=None, _env_file=None)` /
`GeminiSettings(gemini_api_key="not-a-real-key-000", _env_file=None)`
(a placeholder string, not a real credential) with file-based env loading
explicitly disabled for test determinism.

When no key is configured, `build_gemini_provider()` returns `None` —
compatible with A1A's existing `ExplanationService(None)` →
`ExplanationStatus.UNAVAILABLE` path. Application startup never crashes
merely because Gemini is unavailable.

## Client lifecycle

`GeminiExplanationProvider` owns one `google.genai.client.AsyncClient`
reference (`client.aio`) for its lifetime — a new HTTP client is never
constructed per `generate()` call. `await provider.aclose()` closes it
explicitly. A3 will wire this into FastAPI application startup/shutdown; no
public API wiring happens in A1B.

## Concurrency

`GeminiExplanationProvider` holds no mutable per-request state — every
`generate()` call builds its own local request payload and reads only the
shared, read-only `self._client` reference. `test_concurrent_generate_
calls_do_not_cross_contaminate` runs five concurrent `generate()` calls
against a fake client whose result depends on that call's own input, and
confirms no cross-talk. No additional application-wide lock was needed or
added.

## Offline test strategy

`services/engine/tests/explanations/` — 43 new tests (139 total, up from
96), all fully offline via dependency injection: `gemini_fakes.py` provides
a `FakeGeminiClient`/`FakeInteractionsResource`/`FakeInteraction`/
`FakeUsage` and a `make_genai_error(status_code)` helper (constructs a real
`google.genai._gaos.errors.GenAiError` from a locally-built `httpx.Response`
— no network call, since `httpx.Response` construction is pure object
creation). No `GEMINI_API_KEY` and no real SDK network call anywhere in CI.
Covers: configuration with/without a key; secret never exposed by repr;
exact model/`store`/`thinking_level`/`max_output_tokens`; absence of
`tools`/`background`/`previous_interaction_id`; the exact structured-output
schema sent; deterministic serialized input; valid-JSON → `ProviderResponse`
with exact provider/model/token-usage mapping; every retryable/non-
retryable status code (400/401/403/404 vs. 408/429/500/502/503/504);
transport timeout/connection errors; sanitized error messages; the adapter
never retrying independently; missing output/malformed JSON/incomplete-or-
failed interaction handling; client reuse; `aclose()`; and concurrent-call
isolation.

## Live smoke procedure (manual, gated only)

`scripts/smoke_gemini_explanation.py` — never collected by pytest (outside
`testpaths=["tests"]`) and never run in normal CI. Requires a real
`GEMINI_API_KEY` in the environment; builds a synthetic, trusted
`AnalysisContext` (no live Binance call); invokes `ExplanationService`
through `GeminiExplanationProvider`; confirms `ExplanationStatus.AVAILABLE`,
`provider == "GEMINI"`, `model == "gemini-3.8-flash"`; prints no secret and
no full request payload — only `model`/`status`/`latency_ms`/`token_usage`
and a short, safe explanation preview. If no key is available, it reports
`LIVE_SMOKE = NOT_RUN_NO_KEY` and exits `0` — never fabricates a key, never
fails CI. Run once, after all offline tests pass, only when a key is
available.

## A1B limitations (deferred to A3)

1. A system risk scenario must only be constructed after the server obtains
   an authoritative reference entry — unchanged from A1A/A0.
2. If `risk-v0.1` rejects a directional candidate, A3 must expose the final
   risk outcome/reasons honestly and must not present a rejected stop
   geometry as an accepted trade plan.
3. `ProviderError`/`failure_detail` is internal diagnostic information; A3's
   public API must not blindly expose raw internal failure details to
   clients.
4. Public/multi-user authentication and authorization are mandatory before
   product launch, but are explicitly not part of A1B.

`risk-v0.1` is not modified by A1B.

## Scope discipline (unchanged from A1A)

No public FastAPI route (`POST /api/v1/explanations` or otherwise); no
frontend; no DB migration; no user auth (users/sessions/JWT/OAuth/login
pages/tenant tables); no A2; no change to `services/engine/app/market_data|
features|signals|risk|persistence|backtest|api/`, `app/main.py`,
`app/config.py`, `services/engine/alembic/`, or `apps/web/`; no accepted
research evidence modified; no historical guard baseline SHA moved; no 2025
model-performance access; no 2026 access.
