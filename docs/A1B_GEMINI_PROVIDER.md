# A1B Gemini Provider Adapter (`gemini-interactions-v0.1`)

**Status: A1B — DONE / ACCEPTED (D75).** A1B implements the first concrete
`ExplanationProvider` behind A1A's accepted, unchanged provider-neutral core
(`context.py`/`facts.py`/`models.py`/`grounding.py`/`claims.py`/
`service.py`/`provider.py`). No public HTTP endpoint exists yet. Externally
accepted on real-provider evidence — see "Acceptance basis (D75)" below and
`docs/DECISIONS.md` D75.

```text
A0  = DONE / ACCEPTED
A1  = DONE / ACCEPTED   (A1A + A1B both accepted)
A1A = DONE / ACCEPTED
A1B = DONE / ACCEPTED   (this document; D75)
A2  = UNLOCKED / NEXT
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
GEMINI_SDK_RETRY_ATTEMPTS = 0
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

**Numeric rendering rules (added after an A1B live-smoke diagnostic).** A
live smoke run failed with `GROUNDING_FAILURE` / "unsupported numeric
claim". Diagnosis found the cause was Gemini's own prose, not a defect in
`grounding.py`/`facts.py`: `validate_numeric_grounding()` checks a
percent-suffixed number only against a fact explicitly carrying
`unit="percent"`, and the fact catalog built by `build_fact_catalog()`
**intentionally carries zero `unit="percent"` facts** — this is the
accepted A1A contract, proven by the existing regression test
`test_unsupported_percent_conversion_rejected` (`5 -> "5%"` must be
rejected even when the bare digits match a plain fact). Gemini had
rendered a supplied plain/fractional value as a percentage (or otherwise
rescaled/converted it) in prose, which A1A's grounding correctly rejects.
**The fix is on the provider side, not the grounding side**: the fact
catalog is not modified (no fact gains `unit="percent"`, no derived
percent fact is added for `return_*`/`rsi14`/`bb_position20`/
`signal_strength`), and `grounding.py`'s check is unchanged. Instead,
`GEMINI_SYSTEM_INSTRUCTION` now explicitly instructs the model: every
prose number must already exist, unchanged, in `fact_catalog`; never
rescale/round/convert/normalize/change-unit a supplied number; never
convert a fraction/ratio into a percentage; never append `%` unless the
cited fact itself has `unit="percent"` (none currently do, so no
percent-suffixed claim should ever be produced); keep digit-bearing
identifiers (`EMA20`/`RSI14`/`M15`/`H1`/`H4`) as identifiers, never
rewritten as period-length prose (`"20-period"`, `"14-period"`,
`"15-minute"`, `"1-hour"`, `"4-hour"`); `signal_strength` is a
deterministic score, not a confidence/probability/percentage; when a
natural explanation would require transforming a number, omit the
transformed number and describe the point qualitatively via its
`fact_id` instead. This is prompt-side hardening only — `ExplanationService`
still enforces the same mechanical grounding on every response regardless
of what the instruction says, so a non-compliant response still correctly
fails as `GROUNDING_FAILURE`.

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
`_gaos/google_genai.py`) retries additional times on `408`/`409`/`429`/
`5XX` with exponential backoff — which would silently multiply A1A's own
`MAX_ATTEMPTS=2` retry loop. Disabling this is **not** as simple as passing
`HttpRetryOptions(attempts=0)` (or `1`) at `genai.Client()` construction:
`google-genai==2.23.0` has a verified SDK-internal defect where
`_api_client.py`'s `retry_args()` helper (built for the legacy tenacity-
based `Models`/`Files` retry path, but called unconditionally during
`BaseApiClient.__init__`) mutates the *shared* `HttpRetryOptions` object in
place, coercing `attempts=0` → `attempts=1` — and `attempts=1` itself
resolves to `RetryConfig.max_retries=1` (one retry), not zero, for the
Interactions bridge specifically. This was confirmed empirically with
`httpx.MockTransport`: a naive `attempts=0`/`attempts=1` construction made
2 actual HTTP attempts on a 429 response, not 1.

Because `client.aio.interactions` is a *lazy* property — only built (via
`_translate_retry_config()`) on first access — the adapter corrects the
value a second time, immediately after `Client.__init__`'s one-time
coercion has already run and before `.interactions` is ever accessed:

```python
client = genai.Client(
    api_key=...,
    http_options=types.HttpOptions(
        retry_options=types.HttpRetryOptions(attempts=GEMINI_SDK_RETRY_ATTEMPTS)  # 0
    ),
)
# Work around the SDK's own attempts=0->1 coercion (see gemini_config.py).
client._api_client._http_options.retry_options.attempts = GEMINI_SDK_RETRY_ATTEMPTS
```

Verified directly against the pinned SDK, not just fakes:
`test_configured_provider_disables_sdk_retries` inspects the constructed
client's resolved `http_options.retry_options.attempts == 0`;
`test_configured_provider_resolves_zero_max_retries_for_interactions` and
`test_real_sdk_interactions_resolved_max_retries_is_zero` inspect the
Interactions bridge's own `sdk_configuration.retry_config.max_retries == 0`
(the field that actually governs SDK retry behavior); and
`test_real_sdk_makes_exactly_one_http_attempt_on_retryable_failure`/
`test_real_sdk_makes_exactly_one_http_attempt_on_transport_failure` drive a
real `genai.Client` against an `httpx.MockTransport` and count actual HTTP
attempts. `test_adapter_does_not_independently_retry` proves the adapter
itself calls `interactions.create()` exactly once per `generate()` call
regardless of the failure. A1A's `MAX_ATTEMPTS`/`TIMEOUT_SECONDS` retry
*ownership* was unchanged by this SDK-retry hardening pass. A later
timeout-*value* adjustment (`TIMEOUT_SECONDS: 10.0 -> 15.0`, `MAX_ATTEMPTS`
still `2`) was made separately, after a controlled A1B live-latency
diagnostic observed a valid `AVAILABLE` Gemini response at `10.947s`
elapsed — see `docs/A1_STRUCTURED_AI_EXPLANATION.md`'s "Retry and timeout
policy" section and `docs/DECISIONS.md` D74. That change is a timeout-
value adjustment only; A1A remains the sole retry owner and this adapter's
own zero-SDK-retry behavior is untouched by it.

## Error mapping

`client.aio.interactions.create(...)` never lets a raw `GenAiError` or raw
`httpx` exception reach the adapter — the SDK's own `async_wrap_sdk_call`
(in `_gaos/google_genai.py`) translates every failure first, via
`google.genai._gaos.lib.compat_errors`. Confirmed by reading that module in
full and by empirical `httpx.MockTransport` testing. The adapter catches
the REAL translated exception surface:

```text
google.genai._gaos.lib.compat_errors:
  APITimeoutError(APIConnectionError)  — client-side timeout, no status_code
  APIConnectionError(APIError)          — transport failure, no status_code
  APIError / APIStatusError subclasses  — carries .status_code
    (BadRequestError=400, AuthenticationError=401, PermissionDeniedError=403,
     NotFoundError=404, ConflictError=409, UnprocessableEntityError=422,
     RateLimitError=429, InternalServerError=5xx)
```

These are translated into A1A's existing `ProviderError(message,
retryable=...)`, classified by `.status_code` — never fragile message
substring matching, and never the exception's own `str()`/`repr()` (which
the real SDK embeds the raw response body in):

```text
retryable:
  408, 429, 5xx (500-599), APITimeoutError, APIConnectionError
non-retryable:
  400, 401, 403, 404, 409, 422, other 4xx
```

`APITimeoutError` is caught before the broader `APIConnectionError` (it is
a subclass); `APIConnectionError`/`APIError` are caught before the more
general status-mapping branch. An unexpected ordinary exception not covered
above is already caught by A1A's D70 safety boundary
(`_generate_with_retry()`'s last-resort `except Exception`) and becomes a
safe `PROVIDER_ERROR` — the adapter does not need, and does not add, its
own catch-all. `BaseException` is never caught.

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

`services/engine/tests/explanations/` — 69 A1B tests (165 total in the
package, up from 96 pre-A1B), all fully offline, in two layers:

1. **Fake-client tests** (`test_gemini_provider.py`, `test_gemini_config.py`)
   — dependency-injected `gemini_fakes.py` doubles
   (`FakeGeminiClient`/`FakeInteractionsResource`/`FakeInteraction`/
   `FakeUsage`) plus `make_status_error(status_code)`/`make_timeout_error()`/
   `make_connection_error()` helpers that construct the REAL translated
   `google.genai._gaos.lib.compat_errors` exception types (via
   `APIError.generate(...)`, the same call the SDK's own `wrap_sdk_error()`
   makes) — never a raw, untranslated `GenAiError`, which the real adapter
   path can never actually receive. No network call, since these are pure
   offline object constructions.
2. **Real-SDK compatibility tests** (`test_gemini_sdk_compat.py`) — a real
   `google.genai.Client`/`AsyncClient` wired to an `httpx.MockTransport`, so
   HTTP responses/failures pass through the actual pinned SDK's
   `async_wrap_sdk_call`/`compat_errors` translation and retry-config
   resolution before reaching the adapter. Covers: every retryable/non-
   retryable status code translated through the real compat layer
   (400/401/403/404/409/422 vs. 408/429/500/502/503/504); real transport
   timeout/connection-error translation; the Interactions bridge's resolved
   `sdk_configuration.retry_config.max_retries == 0`; and exactly one actual
   HTTP attempt per `generate()` call under both a retryable status failure
   and a transport failure. Fully offline — the mock transport never makes a
   real network call.

No `GEMINI_API_KEY` and no real network call anywhere in CI. Also covers:
configuration with/without a key; secret never exposed by repr; exact
model/`store`/`thinking_level`/`max_output_tokens`; absence of
`tools`/`background`/`previous_interaction_id`; the exact structured-output
schema sent; deterministic serialized input; valid-JSON → `ProviderResponse`
with exact provider/model/token-usage mapping; sanitized error messages
(including that a fake secret embedded in a raw response body never
survives translation into `ProviderError.message`); the adapter never
retrying independently; missing output/malformed JSON/incomplete-or-failed
interaction handling; client reuse; `aclose()`; and concurrent-call
isolation. `test_gemini_prompt.py` additionally proves (statically, no
Gemini call): the system instruction contains every numeric-rendering
constraint above verbatim; `EMA20`/`RSI14`/`M15`/`H1`/`H4` are named as
identifiers to keep, and their period-length prose rewrites are named as
explicitly forbidden; `signal_strength` is declared non-percent; and — as
a standing guard on the premise this hardening depends on — the existing
synthetic fact catalog carries zero `unit="percent"` facts and
`technical.signal_strength` itself carries no unit, so this remains
intentional A1A contract state, not something a future change should
silently "fix" by adding percent facts.

## Live smoke procedure (manual, gated only)

`scripts/smoke_gemini_explanation.py` — never collected by pytest (outside
`testpaths=["tests"]`) and never run in normal CI. Requires a real
`GEMINI_API_KEY` in the environment; builds a synthetic, trusted
`AnalysisContext` (no live Binance call); invokes `ExplanationService`
through `GeminiExplanationProvider`; confirms `ExplanationStatus.AVAILABLE`,
`provider == "GEMINI"`, `model == "gemini-3.8-flash"`; prints no secret and
no full request payload — only `model`/`status`/`latency_ms`/`token_usage`
and a short, safe explanation preview. On a non-`AVAILABLE` result, it never
prints `failure_detail` raw (that field can embed provider-generated text,
e.g. an unsupported claim's own sentence verbatim from Gemini's output) —
only the status category and the detail's presence/length. If no key is
available, it reports `LIVE_SMOKE = NOT_RUN_NO_KEY` and exits `0` — never
fabricates a key, never fails CI. Run once, after all offline tests pass,
only when a key is available.

## Acceptance basis (D75)

A1B was externally accepted on the following real-provider evidence (full
detail in `docs/DECISIONS.md` D75):

**Success evidence.** A controlled real Gemini request — the real
`GeminiExplanationProvider`, the existing synthetic smoke
`AnalysisContext`, no live Binance — reached `provider == "GEMINI"`,
`model == "gemini-3.8-flash"`, `FINAL_STATUS == AVAILABLE`, `10947.2ms`
elapsed, `token_usage == 2434`, completing A1A's full schema/grounding/
claims validation path end-to-end with no bypass.

**Failure/resilience evidence.** Separately observed: the default
production smoke (`TIMEOUT_SECONDS=15.0` after D74) has also produced
`TIMEOUT`; a Gemini high-demand HTTP `500` ("gemini-3.8-flash is currently
experiencing high demand") was observed; a controlled single-request
diagnostic observed `FINAL_STATUS == PROVIDER_ERROR` /
`SANITIZED_PROVIDER_ERROR == "gemini transient server error (500)"`. In
every case the failure was surfaced through the normal, sanitized
`ExplanationResult`/`ProviderError` path — never an escaped exception,
never raw Gemini payload/headers/API key exposed — and never broke
deterministic (non-AI) analysis.

**Interpretation.** This acceptance establishes A1B's **integration
correctness and graceful-failure behavior**: the adapter correctly reaches
Gemini, correctly completes A1A's validation when Gemini succeeds, and
correctly/safely degrades when Gemini is unavailable or overloaded. **It
is explicitly not a claim that Gemini is 100%-available, and no Gemini
availability SLA is established or required by this acceptance.** Provider
reliability — availability/latency SLOs, monitoring, circuit breaking,
fallback, and load/quota behavior — remains a mandatory, separate A7
requirement before public launch (see "A1B limitations" below).

## A1B limitations (deferred to A3/A7)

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
5. A3 must expose deterministic (non-AI) analysis independently of AI
   provider availability, and gracefully represent AI explanation as
   temporarily unavailable rather than blocking the rest of the response on
   it.
6. A7 must, before public launch: define provider availability/latency
   SLOs; add monitoring/metrics for provider failures and latency;
   evaluate circuit-breaker behavior; evaluate provider/model fallback,
   including stable Gemini fallback model candidates evaluated separately;
   and perform concurrency/load/quota testing. None of this is implemented
   by A1B's acceptance (D75) — A1B's real-provider evidence demonstrates
   correctness and safe degradation on the request volume exercised during
   diagnosis, not production-scale reliability.

`risk-v0.1` is not modified by A1B.

## Scope discipline (unchanged from A1A)

No public FastAPI route (`POST /api/v1/explanations` or otherwise); no
frontend; no DB migration; no user auth (users/sessions/JWT/OAuth/login
pages/tenant tables); no A2; no change to `services/engine/app/market_data|
features|signals|risk|persistence|backtest|api/`, `app/main.py`,
`app/config.py`, `services/engine/alembic/`, or `apps/web/`; no accepted
research evidence modified; no historical guard baseline SHA moved; no 2025
model-performance access; no 2026 access.
