# Option A / A1B Review Checklist — Gemini Explanation Provider Adapter (`gemini-interactions-v0.1`)

Starting reviewed HEAD: `6bb17ca6b6ef9abbbee3c1e13f5c04f82595492d` (A1A
externally accepted after the D70 hardening pass).

**A1B ACCEPTED (D75), 2026-09-18.** See "Acceptance evidence (D75)" near
the end of this checklist for the real-provider evidence basis. This
acceptance covers integration correctness and graceful-failure behavior —
explicitly **not** a Gemini provider-availability SLA; provider
reliability (SLOs, monitoring, circuit breaking, fallback, load/quota
testing) is a mandatory, separate A7 requirement before public launch.

## Scope discipline
- [ ] No public explanation API route added (`POST /api/v1/explanations` or
      otherwise); `app/main.py` router registration untouched.
- [ ] No A2 (Chart Review / Vision) started.
- [ ] No frontend implementation.
- [ ] No authentication (users/sessions/JWT/OAuth/login pages/tenant
      tables).
- [ ] No DB migration.
- [ ] No change to Phase 2–7 frozen engine logic
      (`market_data`/`features`/`signals`/`risk`/`persistence`/`backtest`/
      `api`), `app/main.py`, or `app/config.py`.
- [ ] No accepted research evidence modified; no historical guard baseline
      SHA moved.
- [ ] No 2025 predictive-model performance accessed; no 2026 access.

## Provider choice
- [ ] Provider frozen as Google Gemini API; SDK `google-genai==2.23.0`;
      Interactions API (`client.aio.interactions.create`, not legacy
      `generateContent`); model `gemini-3.8-flash`.
- [ ] `GEMINI_PROVIDER_VERSION`/`GEMINI_MODEL`/`GEMINI_THINKING_LEVEL`/
      `GEMINI_STORE_INTERACTION`/`GEMINI_SDK_RETRY_ATTEMPTS`/
      `GEMINI_MAX_OUTPUT_TOKENS` frozen constants present and correct.
- [ ] Pinned SDK version's actual wheel was inspected directly (not
      assumed) to ground the adapter design in the real API surface.

## Dependency
- [ ] `google-genai==2.23.0` added to `pyproject.toml` dependencies (not
      optional-dependencies).
- [ ] No `google-generativeai`/`openai`/`anthropic` added; no agent
      framework (LangChain/LlamaIndex) added.

## Package layout
- [ ] Gemini-specific code confined to `gemini.py`/`gemini_config.py`/
      `gemini_prompt.py` under `services/engine/app/explanations/`.
- [ ] No Gemini SDK type appears in `context.py`/`facts.py`/`models.py`/
      `grounding.py`/`claims.py`/`service.py`/`provider.py` — those files
      are unmodified by this task.

## Configuration and secrets
- [ ] `GEMINI_API_KEY` resolved via `pydantic.SecretStr`
      (`GeminiSettings`), never hardcoded, never committed.
- [ ] Secret never exposed by `repr()`/`str()` of the settings object or the
      `SecretStr` itself.
- [ ] Secret never appears in `ProviderError.message`/`failure_detail`, in
      logs, or in the request payload sent to Gemini.
- [ ] No API key appears in any test — offline tests use explicit
      placeholder strings with `_env_file=None`, never a real credential.
- [ ] `build_gemini_provider()` returns `None` (not a crash) when no key is
      configured — compatible with `ExplanationService(None) ->
      UNAVAILABLE`.
- [ ] Application startup does not crash merely because Gemini is
      unavailable.

## Privacy — stateless contract
- [ ] Every production call sets `store=False`.
- [ ] `previous_interaction_id` is never sent.
- [ ] `background=True` is never sent.
- [ ] No Gemini interaction state is persisted by A1B.

## No external grounding/tools
- [ ] No `tools` parameter is ever set (no Google Search, URL Context, Code
      Execution, File Search, Maps, function calling, Computer Use).
- [ ] The only information sent to Gemini is the eight already-approved
      `ExplanationProviderRequest` fields — no research metric, no
      product/user data outside that request.

## Deterministic provider input
- [ ] `build_gemini_input()` serializes only the approved request fields,
      with sorted keys and stable compact separators (UTF-8), deterministic
      across repeated calls for the same request.
- [ ] No internal Python object repr sent.

## System instruction
- [ ] Static, versioned, contains no secret or user identifier.
- [ ] Reinforces (does not replace) A1A's mechanical validation — explicit
      no-prediction/no-profitability/no-confidence/no-invented-numbers/
      no-outside-knowledge/fact-ref-required/contradiction-required/
      no-invented-risk-levels constraints present.

## Numeric-rendering hardening (post-live-smoke)
- [ ] A live-smoke `GROUNDING_FAILURE` / "unsupported numeric claim" was
      diagnosed to a provider-side cause (Gemini rescaling/converting a
      supplied number in prose, e.g. into a percentage), not a
      `grounding.py`/`facts.py` defect.
- [ ] Confirmed and preserved: the fact catalog intentionally carries zero
      `unit="percent"` facts, and a percent-suffixed prose number is
      correctly rejected even when the bare digits match a plain fact —
      per the accepted A1A contract and its regression test
      `test_unsupported_percent_conversion_rejected`. No percent unit was
      added to any fact; no derived percent fact was added for
      `return_*`/`rsi14`/`bb_position20`/`signal_strength`;
      `signal_strength` carries no unit (not percent, not probability).
      `grounding.py`/`facts.py` are byte-for-byte unchanged by this fix.
- [ ] `GEMINI_SYSTEM_INSTRUCTION` explicitly instructs: every prose number
      must already exist unchanged in `fact_catalog`; never rescale/round/
      convert/normalize/change-unit a supplied number; never convert a
      fraction/ratio to a percentage; never append `%` unless the cited
      fact itself has `unit="percent"`; keep `EMA20`/`RSI14`/`M15`/`H1`/
      `H4` as identifiers, never rewritten as period-length prose;
      `signal_strength` described only as a deterministic score; when a
      natural explanation would require transforming a number, omit the
      transformed number and describe the point qualitatively via its
      `fact_id` instead.
- [ ] Deterministic offline tests prove every constraint above is present
      in the instruction text, that `EMA20`/`RSI14`/`M15`/`H1`/`H4` and
      their forbidden period-length rewrites are both named, that
      `signal_strength` is declared non-percent, and that the synthetic
      fact catalog still carries zero percent facts (guarding the premise
      this hardening depends on).
- [ ] No live Gemini request was made during this hardening task; normal
      CI stayed fully offline.

## Timeout-policy hardening (D74, post-live-diagnostic)
- [ ] A controlled A1B live-latency diagnostic (real
      `GeminiExplanationProvider`, one real Gemini request, the existing
      synthetic smoke `AnalysisContext`, `timeout_seconds=30.0`/
      `max_attempts=1` diagnostic-only `ExplanationService`, no live
      Binance) observed `FINAL_STATUS: AVAILABLE` at `ELAPSED_MS: 10947.2`
      — above the old `TIMEOUT_SECONDS=10.0` per-attempt budget.
- [ ] `services/engine/app/explanations/service.py`'s `TIMEOUT_SECONDS` is
      exactly `15.0` (raised from `10.0`); `MAX_ATTEMPTS` is unchanged at
      `2`.
- [ ] `grounding.py`, `facts.py`, `gemini.py`, `gemini_config.py`,
      `gemini_prompt.py`, and provider error mapping are byte-for-byte
      unchanged by this fix — this is a timeout-*value* adjustment only,
      not a retry-ownership, SDK-retry, grounding, schema, claims, or
      prompt change.
- [ ] `test_frozen_defaults_unchanged` (and any other test asserting the
      constant) is updated to `TIMEOUT_SECONDS == 15.0`/`MAX_ATTEMPTS == 2`;
      `test_timeout_exhausted_yields_timeout` (and every other timeout/
      retry-bound test) still passes, unaffected since it overrides
      `timeout_seconds` explicitly rather than relying on the default.
- [ ] SDK-retry-zero tests (`test_configured_provider_resolves_zero_max_
      retries_for_interactions`, `test_real_sdk_interactions_resolved_max_
      retries_is_zero`) and the adapter's own single-call-per-`generate()`
      test (`test_adapter_does_not_independently_retry`) still pass
      unchanged — A1A remains the sole retry owner.
- [ ] No live Gemini request was made during this implementation task
      (the diagnostic itself was a separate, prior, user-run step); normal
      CI stayed fully offline.

## Structured output
- [ ] `response_format = {"type": "text", "mime_type": "application/json",
      "schema": ProviderExplanationOutput.model_json_schema()}` sent
      exactly.
- [ ] Adapter extracts `interaction.output_text` and JSON-decodes it into
      the raw dict handed to `ProviderResponse.output`.
- [ ] A1A's full schema/grounding/claims validation still runs afterward —
      the adapter never bypasses it.

## Generation configuration
- [ ] `model="gemini-3.8-flash"`, `generation_config.thinking_level="low"`,
      `generation_config.max_output_tokens=4096`, `store=False`,
      `stream=False` sent exactly.
- [ ] No thought summaries requested; no thought content exposed; no
      background generation.

## SDK retries disabled — A1A remains sole retry owner (D72 hardening)
- [ ] `GEMINI_SDK_RETRY_ATTEMPTS == 0`; `build_gemini_provider()` applies a
      post-construction correction
      (`client._api_client._http_options.retry_options.attempts = 0`)
      AFTER `genai.Client()` construction and BEFORE `.interactions` is
      ever accessed — a naive `attempts=0`/`attempts=1` passed only to
      `HttpRetryOptions` at construction is verified NOT sufficient (the
      SDK's own `retry_args()` helper coerces `attempts=0` -> `1` at
      `Client.__init__`).
- [ ] Constructed client's resolved `http_options.retry_options.attempts ==
      0` verified directly in a test.
- [ ] The Interactions bridge's OWN resolved
      `client.aio.interactions.sdk_configuration.retry_config.max_retries
      == 0` verified directly in a test (not just the `HttpRetryOptions`
      field) — both via a fake-client-adjacent direct inspection and via a
      real `genai.Client` against an `httpx.MockTransport`.
- [ ] A real `genai.Client`/`httpx.MockTransport` test proves exactly one
      actual HTTP attempt occurs per `generate()` call under a retryable
      status failure AND under a transport failure.
- [ ] The adapter calls `interactions.create()` exactly once per
      `generate()` call regardless of failure — verified directly in a
      test.
- [ ] A1A's `MAX_ATTEMPTS=2` retry ownership unchanged by this task (D72
      SDK-retry hardening). `TIMEOUT_SECONDS` was separately raised from
      `10.0` to `15.0` after a controlled A1B live-latency diagnostic
      observed a valid `AVAILABLE` response at `10.947s` elapsed — see the
      "Timeout-policy hardening (D74)" section below; `MAX_ATTEMPTS`
      remains `2` for that change too.

## Error mapping (D72 hardening)
- [ ] The adapter catches the REAL translated exception surface
      (`google.genai._gaos.lib.compat_errors.APITimeoutError`/
      `APIConnectionError`/`APIError`), never a raw, untranslated
      `GenAiError` or raw `httpx.TimeoutException`/`httpx.TransportError`
      (confirmed the real SDK's `async_wrap_sdk_call` never lets those
      reach the adapter).
- [ ] Mapping is by `.status_code` on the translated `APIError`/
      `APIStatusError`, not message substring matching, and never reads
      the exception's own `str()`/`repr()` (which embeds the raw response
      body).
- [ ] 400/401/403/404/409/422 -> non-retryable `ProviderError`.
- [ ] 408/429/5xx -> retryable `ProviderError`.
- [ ] `APITimeoutError`/`APIConnectionError` -> retryable `ProviderError`
      (`APITimeoutError` caught before the broader `APIConnectionError`,
      since it is a subclass).
- [ ] At least one real-SDK-offline test (via `httpx.MockTransport` against
      a real `genai.Client`, not only hand-built fakes) independently
      confirms this translation and classification for every status code
      in the policy.
- [ ] An unexpected ordinary exception beyond this mapping relies on A1A's
      existing D70 safety boundary (no adapter-level catch-all needed or
      added); `BaseException` never caught.

## Error-message sanitization
- [ ] `ProviderError.message` is a stable, sanitized string in every
      status-mapped case.
- [ ] A response body containing a fake secret/marker text is proven, in a
      test, to never appear in the resulting error message.

## Provider metadata
- [ ] `ProviderResponse.provider == "GEMINI"` always (never Gemini-
      generated).
- [ ] `ProviderResponse.model` is the actual SDK-reported model identifier,
      falling back to the configured constant.
- [ ] `token_usage` mapped from `interaction.usage.total_tokens` when
      present, else `None` — never invented.

## Interaction completion checks
- [ ] Success requires `interaction.status == "completed"` and non-empty
      `output_text`.
- [ ] Any other status, missing output, or malformed JSON maps to a
      sanitized non-retryable `ProviderError` — never returned as a
      partial/truncated `AVAILABLE` result.

## Client lifecycle
- [ ] One `AsyncClient` reference reused across all `generate()` calls — no
      new HTTP client constructed per call.
- [ ] `provider.aclose()` closes the underlying client explicitly.

## Concurrency
- [ ] No mutable per-request shared state on `GeminiExplanationProvider`.
- [ ] A concurrency test proves concurrent `generate()` calls do not
      overwrite each other's request payload, model metadata, token
      accounting, or output.

## Offline tests
- [ ] `tests/explanations/test_gemini_config.py`,
      `test_gemini_prompt.py`, `test_gemini_provider.py`,
      `test_gemini_sdk_compat.py`, `gemini_fakes.py` cover every item in
      the A1B prompt §18 checklist plus the D72 hardening §3 A/B/C/D
      real-SDK-offline requirements.
- [ ] No `GEMINI_API_KEY` and no real network call anywhere in the offline
      suite (the `httpx.MockTransport`-based real-SDK tests included).
- [ ] All prior A1A tests (96) retained and passing unchanged; suite grew
      to 165 tests (+69 total A1B, +21 from the D72 hardening pass, +5
      from the numeric-rendering prompt hardening).
- [ ] Full engine suite passes: 1270 passed, 89 skipped (was 1265 before
      this hardening task).
- [ ] `./.venv/bin/ruff check .` clean.

## Live smoke (manual, gated only)
- [ ] `scripts/smoke_gemini_explanation.py` lives outside `testpaths`, not
      collected by pytest, never run in normal CI.
- [ ] Requires a real `GEMINI_API_KEY`; uses a synthetic/trusted
      `AnalysisContext` only; no live Binance call.
- [ ] If no key is available: does not fabricate one, does not fail normal
      CI, reports `LIVE_SMOKE = NOT_RUN_NO_KEY`.
- [ ] If a key is available: confirms `AVAILABLE`/`GEMINI`/
      `gemini-3.8-flash`, prints no secret/full payload, reports only
      operational metadata (model/status/latency/token usage) plus a short
      safe preview.
- [ ] On a non-`AVAILABLE` result, raw `result.failure_detail` is never
      printed (it can embed provider-generated text) — only the status
      category and the detail's presence/length (D72 hardening).

## Documentation
- [ ] `docs/A1B_GEMINI_PROVIDER.md` created, documenting provider/version/
      model, SDK/API, stateless contract, structured output, thinking
      level, retry ownership, error mapping, secret handling, client
      lifecycle, offline test strategy, live smoke procedure, and A1B
      limitations.
- [ ] `CURRENT_PHASE.md`, `README.md`, `docs/ROADMAP.md`,
      `docs/DECISIONS.md` (new D71), `docs/TESTING_STRATEGY.md`,
      `docs/A1_STRUCTURED_AI_EXPLANATION.md`,
      `reviews/OPTION_A_A1A_REVIEW_CHECKLIST.md` updated to mark A1A =
      `DONE / ACCEPTED`, A1B = `REVIEW_PENDING`, A2 = `LOCKED pending A1
      completion/review`.
- [ ] Research status unchanged: R2A = `DONE / ACCEPTED`; R2B = `DONE /
      ACCEPTED, NOT_SUPPORTED_FOR_ECONOMIC_RESEARCH`; R2C = `LOCKED / DO NOT
      RUN`; Phase 12B = `LOCKED / DO NOT RUN`; 2025 MODEL PERFORMANCE =
      `UNCONSUMED`; 2026 EXTERNAL HOLDOUT = `UNTOUCHED`.

## Git
- [ ] Separate commit, preferred message `feat: integrate Gemini
      explanation provider`.
- [ ] Pushed to `origin/main`, no amend, no force push.
- [ ] CI verified green.

## Git — D72 external review hardening (separate commit)
- [ ] Separate commit on top of the A1B implementation commit, preferred
      message `fix: harden Gemini Interactions error and retry handling`.
- [ ] Pushed to `origin/main`, no amend, no force push.
- [ ] CI verified green.
- [x] `A1B` marked `REVIEW_PENDING` at the time of this hardening pass (not
      yet `DONE`/`ACCEPTED`) — that hardening pass did not itself
      constitute external acceptance. (Superseded: A1B is now `DONE /
      ACCEPTED` per D75, on the evidence below.)

## Acceptance evidence (D75)
- [x] **Success evidence:** a controlled real Gemini request — the real
      `GeminiExplanationProvider`, the existing synthetic smoke
      `AnalysisContext`, no live Binance — reached `provider == "GEMINI"`,
      `model == "gemini-3.8-flash"`, `FINAL_STATUS == AVAILABLE`,
      `10947.2ms` elapsed, `token_usage == 2434`, completing A1A's full
      schema/grounding/claims validation path end-to-end with no bypass.
- [x] **Failure/resilience evidence:** production/default smoke has also
      observed `TIMEOUT` (the D74 timeout-policy hardening trigger); a
      Gemini high-demand HTTP `500` was observed directly; a controlled
      single-request diagnostic observed `FINAL_STATUS == PROVIDER_ERROR`
      / `SANITIZED_PROVIDER_ERROR == "gemini transient server error
      (500)"`. Every failure surfaced through the normal sanitized
      `ProviderError`/`ExplanationResult` path — no escaped exception, no
      raw Gemini payload/headers/API key exposed, no break in
      deterministic (non-AI) analysis.
- [x] **Acceptance interpretation recorded explicitly:** this acceptance
      is of A1B's integration correctness and graceful-failure behavior.
      **It is not, and does not establish, a Gemini provider-availability
      SLA**; 100% external provider availability was not, and is not,
      required for this acceptance.
- [x] **A3/A7 forward requirements recorded, not implemented here:** A3
      must expose deterministic analysis independently of AI availability,
      gracefully represent AI explanation as temporarily unavailable, and
      never expose raw `failure_detail`/`ProviderError` to public clients.
      A7 must define provider availability/latency SLOs, add monitoring/
      metrics, evaluate circuit-breaker behavior, evaluate provider/model
      fallback and stable Gemini fallback candidates separately, and
      perform concurrency/load/quota testing before public launch.
- [x] No executable production code changed by this closeout
      (`service.py`/`gemini.py`/`gemini_config.py`/`gemini_prompt.py`/
      `grounding.py`/`facts.py`/`claims.py` all byte-for-byte unchanged);
      no new live Gemini request was made — the evidence above was
      gathered across the prior D72/D73/D74 diagnostics and is only
      formally recorded as the acceptance basis here. See `docs/
      DECISIONS.md` D75 for full detail.

## Git — D75 acceptance closeout (separate commit)
- [ ] Separate commit, preferred message `docs: accept VSignal A1 Gemini
      integration`, documentation/status only.
- [ ] Pushed to `origin/main`, no amend, no force push.
- [ ] CI verified green.
- [ ] `A0`/`A1`/`A1A`/`A1B` = `DONE / ACCEPTED`; `A2` = `UNLOCKED / NEXT`;
      `A3`–`A7` remain `LOCKED / FUTURE`.
