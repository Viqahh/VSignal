# Option A / A2B Review Checklist — Gemini Chart Vision Provider Adapter (`gemini-chart-interactions-v0.1`)

Starting reviewed HEAD: `350c65d65de537b14272049dd5695b2fa5a0d715` (A2A
externally accepted, D79).

## Scope discipline
- [ ] No public chart-review upload API route added; `app/main.py` router
      registration untouched.
- [ ] No A3 (public orchestration) started.
- [ ] No frontend implementation.
- [ ] No authentication (users/sessions/JWT/OAuth/login pages/tenant
      tables).
- [ ] No DB migration/persistence.
- [ ] No change to any accepted A2A implementation file —
      `app/chart_review/context.py`/`image.py`/`models.py`/`provider.py`/
      `prompt.py`/`reconciliation.py`/`service.py`/`claims.py`/
      `__init__.py` all byte-for-byte unchanged (verified via `git diff`).
- [ ] No change to `app/explanations/` (A1/A1B), `app/market_data/`,
      `app/features/`, `app/signals/`, `app/risk/`, `app/api/`,
      `app/main.py`, `app/config.py`.
- [ ] No accepted research evidence modified; no historical guard baseline
      SHA moved.
- [ ] No 2025 predictive-model performance accessed; no 2026 access.

## Provider choice
- [ ] Provider frozen as Google Gemini API; SDK `google-genai==2.23.0`;
      Interactions API (`client.aio.interactions.create`, not legacy
      `generateContent`); model `gemini-3.8-flash`.
- [ ] `GEMINI_CHART_PROVIDER_VERSION`/`GEMINI_CHART_MODEL`/
      `GEMINI_CHART_THINKING_LEVEL`/`GEMINI_CHART_MEDIA_RESOLUTION`/
      `GEMINI_CHART_STORE_INTERACTION`/`GEMINI_CHART_MAX_OUTPUT_TOKENS`/
      `GEMINI_CHART_SDK_RETRY_ATTEMPTS` frozen constants present and
      correct.

## Dependency
- [ ] No new dependency added — reuses the already-installed
      `google-genai==2.23.0` (A1B's pin).
- [ ] No second Gemini/vision SDK added.

## Package layout
- [ ] Gemini-specific code confined to `gemini.py`/`gemini_config.py`/
      `gemini_prompt.py` under `services/engine/app/chart_review/`.
- [ ] No Gemini SDK type appears in any accepted A2A module (`context.py`/
      `image.py`/`models.py`/`provider.py`/`prompt.py`/
      `reconciliation.py`/`claims.py`/`service.py`) — those files are
      unmodified by this task.
- [ ] `gemini_config.py` does not import from `app.explanations` — an
      independent settings class, not shared code with A1B.

## Configuration and secrets
- [ ] `GEMINI_API_KEY` resolved via `pydantic.SecretStr`
      (`GeminiChartSettings`), never hardcoded, never committed.
- [ ] Same environment variable name as A1B (`GEMINI_API_KEY`) — no
      second API key introduced.
- [ ] Secret never exposed by `repr()`/`str()` of the settings object, the
      `SecretStr` itself, or the constructed provider/client.
- [ ] Secret never appears in `ChartVisionProviderError`/
      `ChartReviewResult`/logs/exception messages.
- [ ] No API key appears in any test — offline tests use explicit
      placeholder strings with `_env_file=None`, never a real credential.
- [ ] `build_gemini_chart_vision_provider()` returns `None` (not a crash)
      when no key is configured — compatible with
      `ChartReviewService(None) -> UNAVAILABLE`.
- [ ] Application startup does not crash merely because Gemini is
      unavailable.

## Accepted A2A contract — unchanged
- [ ] `ChartVisionProvider.generate(request, payload) ->
      ChartVisionProviderResponse` signature matched exactly, unmodified.
- [ ] `source=IMAGE_EXTRACTION`/`authoritative=false` remains mechanically
      enforced on every observation (unchanged `ImageObservation`).
- [ ] Reconciliation classification set unchanged:
      `MATCH`/`SYMBOL_MISMATCH`/`TIMEFRAME_MISMATCH`/`STALE_CHART`/
      `UNREADABLE_CHART`/`MISSING_CONTEXT`/`DATA_CONFLICT`.
- [ ] Precedence unchanged: `UNREADABLE_CHART` > `MISSING_CONTEXT` >
      `SYMBOL_MISMATCH` > `TIMEFRAME_MISMATCH` > `STALE_CHART` >
      `DATA_CONFLICT` > `MATCH`.
- [ ] `STALE_AFTER_BARS=2` (strict `<`) and
      `CURRENT_PRICE_CONFLICT_ATR_MULTIPLIER=1.0` (strict `>`) unchanged.
- [ ] `ChartReviewService`'s `MAX_ATTEMPTS=1`/`TIMEOUT_SECONDS=20.0`
      **not** revised in this task — deferred to real A2B latency
      evidence.
- [ ] If any concrete SDK constraint had made the accepted contract
      genuinely impossible to satisfy, that incompatibility was reported
      explicitly rather than silently redesigning A2A. (No such
      incompatibility was found — the contract was implementable as-is.)

## Image transport
- [ ] Inline base64 only — no Gemini Files API, no GCS, no external URL.
- [ ] `base64.b64encode(payload.data)` performed only inside the adapter
      package (`gemini_prompt.py`), immediately before use.
- [ ] Decoding the base64 string sent in the request reproduces
      `payload.data` exactly — verified directly in a test.
- [ ] Exact MIME type (`payload.envelope.mime_type`) preserved on the
      image content item.
- [ ] `resolution="high"` present on the image content item.
- [ ] Exactly one image content item per request — verified directly.
- [ ] No `file_id`/`uri`/`url` key on the image content item.
- [ ] Frozen content order (text, then image) documented and tested.

## Prompt contract
- [ ] System instruction establishes the model as an extractor/reviewer,
      never a predictor: no external market knowledge, no remembered
      prices, no future-price prediction, no confidence/probability/
      win-rate, no guaranteed BUY/SELL/profit claim, no manufactured
      missing fields.
- [ ] User-selected symbol/timeframe are explicitly instructed as
      non-binding intent hints — never copied into
      `visible_symbol`/`visible_timeframe` unless actually visible.
- [ ] `visible_current_price` is defined strictly (a clearly visible
      current/last-price marker, never an arbitrary OHLC value or
      indicator).
- [ ] `visible_timestamp` instruction requires both a visible timestamp
      AND a safe UTC interpretation, else `null` — never guessed.
- [ ] `visible_price_levels`/`support_candidates`/`resistance_candidates`
      instructed as image observations only, never authoritative levels.
- [ ] `trend_structure` instructed as qualitative/visual only, never a
      forecast.
- [ ] `visible_indicators`/`annotations` instructed as literal visible
      labels/annotations.
- [ ] `limitations` instructed as qualitative, never a numeric score.
- [ ] No authoritative backend market price, A1 fact catalog, or research
      metric is ever included in the prompt.

## Structured output
- [x] `response_format = {"type": "text", "mime_type": "application/json",
      "schema": build_gemini_chart_response_schema()}` sent exactly —
      **revised by the D81 hardening pass**: no longer the raw
      `ChartReading.model_json_schema()` directly; now a sanitized
      derivative with `const`/`default`/`pattern` recursively stripped
      (Gemini's documented Interactions structured-output subset).
      `ChartReading` itself remains unmodified.
- [ ] Adapter extracts `interaction.output_text` and JSON-decodes it into
      the raw dict handed to `ChartVisionProviderResponse.output`.
- [ ] A2A's full `ChartReading` validation, claims validation, and
      reconciliation still run afterward in `ChartReviewService` — the
      adapter never bypasses them.
- [ ] The adapter never reconciles, never decides a classification, and
      never sets `authoritative=true` on anything in its output.

## Generation configuration
- [ ] `model="gemini-3.8-flash"`, `generation_config.thinking_level="low"`,
      `generation_config.max_output_tokens=4096`, `store=False`,
      `stream=False` sent exactly.
- [ ] No tools (no Search/URL Context/Code Execution/File Search/Computer
      Use/function calling/grounding).
- [ ] No `previous_interaction_id`, no background mode, no conversation
      state — one chart review is one stateless interaction.

## SDK retries disabled — `ChartReviewService` remains the sole retry owner
- [ ] Client constructed with `HttpRetryOptions(attempts=
      GEMINI_CHART_SDK_RETRY_ATTEMPTS)` (0); post-construction correction
      applied (`client._api_client._http_options.retry_options.attempts =
      GEMINI_CHART_SDK_RETRY_ATTEMPTS`) after `Client()` construction and
      before `.interactions` is first accessed, with the verified SDK
      defect documented in-code.
- [ ] Constructed client's resolved `http_options.retry_options.attempts
      == 0` verified directly in a test.
- [ ] The Interactions bridge's own resolved `sdk_configuration.
      retry_config.max_retries == 0` verified directly in a test (both via
      direct inspection and via a real `genai.Client` +
      `httpx.MockTransport`).
- [ ] A real `genai.Client`/`httpx.MockTransport` test proves exactly one
      actual HTTP attempt occurs per `generate()` call under a retryable
      status failure AND under a transport failure — not relying only on
      a fake interactions object for this guarantee.
- [ ] The adapter calls `interactions.create()` exactly once per
      `generate()` call regardless of failure.
- [ ] `ChartReviewService`'s frozen `MAX_ATTEMPTS=1` unchanged by this
      task.
- [ ] A1B is not imported from or modified — the retry-disable mechanism
      is independently re-implemented, not shared code.

## Error mapping
- [ ] The adapter catches the REAL translated exception surface
      (`google.genai._gaos.lib.compat_errors.APITimeoutError`/
      `APIConnectionError`/`APIError`), never a raw, untranslated
      `GenAiError` or raw `httpx` exception.
- [ ] Mapping is by `.status_code`, never message substring matching,
      never the exception's own `str()`/`repr()`.
- [ ] 400/401/403/404/409/422 -> non-retryable `ChartVisionProviderError`.
- [ ] 408/429/5xx -> retryable `ChartVisionProviderError`.
- [ ] `APITimeoutError`/`APIConnectionError` -> retryable (timeout caught
      before the broader connection-error branch, since it is a
      subclass).
- [ ] An unknown deterministic 4xx (e.g. 451) -> non-retryable.
- [ ] `interaction.status != "completed"`, missing/empty `output_text`,
      and malformed JSON each map to a sanitized non-retryable error.
- [ ] No raw Gemini response text, request body, or headers ever appear
      in an exception message.
- [ ] `ChartReviewService`'s own fixed `failure_detail` mapping
      (`"chart vision provider error"`, etc.) is confirmed unchanged —
      this task does not alter that A2A behavior.

## Response
- [ ] `ChartVisionProviderResponse(provider="GEMINI", model=
      interaction.model or GEMINI_CHART_MODEL, output=<parsed dict>,
      token_usage=<...>)` on success.
- [ ] `token_usage` mapped from `interaction.usage.total_tokens` when
      present, else `None` — never invented. (Noted: A2A's
      `ChartReviewResult`/`AiChartReading` does not currently surface
      `token_usage` downstream — an accepted A2A model-shape gap, not
      changed by this task.)

## Privacy
- [x] Raw image bytes never appear in request repr/str — verified with an
      embedded marker-byte test.
- [x] The base64-encoded image string never appears in request/kwargs/
      exception/result repr — **revised by the D81 hardening pass**: the
      prior version only checked raw bytes, not the encoded form; the
      image content dict's `"data"` value is now a `_SensitiveBase64(str)`
      whose `__repr__()` is redacted, verified directly against both the
      fake-resource kwargs and the raw content list.
- [x] API key never appears in any repr (settings, provider, or
      constructed SDK client).
- [x] A fake secret embedded in a translated SDK exception's raw body
      never leaks through the sanitized adapter exception — verified
      directly in a test.
- [x] The `_SensitiveBase64` redaction is proven transparent to real
      transport: a real `genai.Client` + `httpx.MockTransport` test
      decodes the actual outbound HTTP body's base64 image data and
      proves it matches the exact original bytes — redaction affects only
      `repr()`, never the JSON/HTTP-serialized value.

## Provider builder
- [ ] `build_gemini_chart_vision_provider()` implemented; returns `None`
      when `GEMINI_API_KEY` is absent.
- [ ] One shared `AsyncClient` reference reused across all `generate()`
      calls — no new HTTP client constructed per call.
- [ ] `async aclose()` closes the underlying client explicitly.
- [ ] No mutable per-request shared state on `GeminiChartVisionProvider`.
- [ ] A concurrency test proves concurrent `generate()` calls do not mix
      image bytes or request metadata across calls.

## Offline tests
- [x] `tests/chart_review/test_gemini_config.py`/`test_gemini_prompt.py`/
      `test_gemini.py`/`test_smoke_gemini_chart_review.py`/
      `gemini_fakes.py` cover every item in this checklist.
- [x] No `GEMINI_API_KEY` and no real network call anywhere in the
      offline suite (the `httpx.MockTransport`-based real-SDK tests
      included).
- [x] All prior A2A tests (149) retained and passing unchanged; suite
      grew to 262 tests (239 pre-hardening, +23 for the D81 hardening
      pass).
- [x] Full engine suite passes (see final report for exact counts; was
      1509 passed / 89 skipped pre-hardening).
- [x] `./.venv/bin/ruff check .` clean.

## External-review hardening round 1 (D81)
- [x] Finding 1 (sanitized schema): `_UNSUPPORTED_GEMINI_SCHEMA_KEYWORDS =
      {"const", "default", "pattern"}`, stripped recursively everywhere,
      never any other keyword, never by property name.
- [x] A recursive schema-key walk over the actual schema built for Gemini
      proves no unsupported keyword remains anywhere in the tree.
- [x] The raw `ChartReading.model_json_schema()` is proven to still
      contain `const`/`default`/`pattern` — proving `ChartReading` is
      unmodified and the sanitizer performs real, necessary work.
- [x] `ChartReviewService`'s `ChartReading.model_validate()` remains the
      final authoritative validator of whatever Gemini actually returns —
      confirmed unchanged.
- [x] The system instruction was adjusted to tell the model to supply only
      `"value"` for image-observation fields, never inventing/promoting
      `"source"`/`"authoritative"` — without modifying any accepted A2A
      model.
- [x] A real `genai.Client` + `httpx.MockTransport` test inspects the
      actual serialized outbound HTTP request body (not the fake
      resource) and proves the sanitized schema is what google-genai
      actually transmits.
- [x] Finding 2 (base64 repr redaction): `_SensitiveBase64(str)` overrides
      only `__repr__()`; equality/hashing/`str()`/`isinstance()`/
      `json.dumps()` all unaffected — proven directly.
- [x] Finding 3 (smoke token usage): `_TokenUsageCapturingProvider` added
      to the smoke script only, retaining only
      `last_provider`/`last_model`/`last_token_usage`; wired into
      `ChartReviewService` in place of the real provider for that one
      smoke invocation; `TOKEN_USAGE: <int or None>` now printed for real.
      No accepted A2A model changed.
- [x] Smoke script synthetic candle duration now follows the selected
      `--timeframe` (M15/H1/H4) via `app.market_data.symbols.
      TIMEFRAME_SECONDS`, guarded by a new `_validate_timeframe()`.
- [x] No live Gemini request made during this hardening pass.
- [x] A2B remains `REVIEW_PENDING` after this pass — not marked accepted.

## Smoke script (prepared, not executed)
- [ ] `scripts/smoke_gemini_chart_review.py` lives outside `testpaths`,
      not collected by pytest, never run in normal CI.
- [ ] Accepts `--image`/`--symbol`/`--timeframe`; restricted to A2A's MIME
      allowlist.
- [ ] Requires a real `GEMINI_API_KEY`; uses one synthetic, deterministic,
      trusted `ChartReviewContext` for reconciliation plumbing only — never
      described as live market data; no live Binance call.
- [ ] Prints no API key, no raw image, no base64, no raw SDK exception, no
      full raw provider response; on failure prints only the safe status
      and fixed sanitized `failure_detail`; never prints free-form
      `annotations`/`limitations` in the default output.
- [ ] `PASS` means `status == AVAILABLE`; `classification` need not be
      `MATCH`.
- [ ] **Confirmed NOT executed against the real API during this
      implementation task.**

## Documentation
- [ ] `docs/A2B_GEMINI_VISION_PROVIDER.md` created, documenting provider/
      version/model, image transport, prompt contract, structured output,
      retry ownership, error mapping, secret handling, client lifecycle,
      offline test strategy, live smoke procedure, and A2B limitations.
- [ ] `CURRENT_PHASE.md`, `docs/ROADMAP.md`, `docs/A2_CHART_REVIEW.md`,
      `docs/DECISIONS.md` (new decision entry), `docs/TESTING_STRATEGY.md`,
      `README.md` updated to mark A2 = `ACTIVE`, A2A = `DONE / ACCEPTED`,
      A2B = `REVIEW_PENDING`.
- [ ] `prompts/OPTION_A_A2B_GEMINI_VISION_PROVIDER_PROMPT.md` saved.
- [ ] Research status unchanged: R2C = `LOCKED / DO NOT RUN`; Phase 12B =
      `LOCKED / DO NOT RUN`; 2025 MODEL PERFORMANCE = `UNCONSUMED`; 2026
      EXTERNAL HOLDOUT = `UNTOUCHED`.

## Deferred live gate — satisfied (D82)
- [x] After external code review passed (and the D81 hardening pass
      landed), exactly one authorized real image smoke ran successfully,
      using the existing default `TIMEOUT_SECONDS=20.0`/`MAX_ATTEMPTS=1`
      policy first (two runs blocked by Free Tier quota exhaustion, not a
      code defect — see below), then a runtime-only
      `timeout_seconds=60.0` diagnostic after the daily quota reset:
      ```
      STATUS: AVAILABLE
      LIVE_SMOKE = PASS
      PROVIDER: GEMINI
      MODEL: gemini-3.8-flash
      TOKEN_USAGE: 1774
      ELAPSED_MS: 15513.2
      ```
- [x] A real image reached Gemini and a structured chart reading returned.
- [x] `ChartReviewService` accepted the real response safely
      (`AVAILABLE`, `CLASSIFICATION: MISSING_CONTEXT` — expected, not a
      failure, given the smoke's synthetic authoritative context).
- [x] Real latency was measured: `15513.2ms`, below the frozen 20s
      production timeout (not changed on the strength of one sample).
- [x] Extracted fields remain `IMAGE_EXTRACTION`/`authoritative=false` on
      the real response (mechanically enforced by unchanged A2A code, not
      re-verified per-field in this closeout since the enforcement is
      structural, not response-dependent).
- [x] No secret/image data leaked during the real run (the smoke script's
      sanitized printing was itself verified offline in D80/D81; this
      report reproduces only the sanitized fields the script itself
      prints).
- [x] No Gemini failure was encountered in the successful run; the two
      earlier `TIMEOUT` results were investigated and attributed to Free
      Tier `RPM`/`RPD` quota exhaustion (confirmed via a `RateLimitError`
      on a text-only control call and the Google AI Studio quota
      dashboard), not to ungraceful failure handling — `ChartReviewService`
      correctly surfaced `TIMEOUT` status in both cases rather than
      crashing or hanging past the configured timeout.
- [x] One extraction-quality gap (visible current-price marker not
      extracted) recorded as an A2B backlog observation, not an acceptance
      blocker, not tuned from this single sample.

## Git
- [x] One separate commit on top of
      `350c65d65de537b14272049dd5695b2fa5a0d715`, message `feat: add
      Gemini chart vision provider` (D80), followed by `fix: harden
      Gemini chart vision transport` (D81) at
      `3a9d38ee314748af5bc5d873934e5809b037654d`, followed by this
      docs-only acceptance closeout (D82).
- [x] Pushed to `origin/main`, no amend, no force push.
- [x] CI verified green.
- [x] `A2B` marked `DONE / ACCEPTED` (D82) — real-image Gemini Vision
      evidence now exists and has been reviewed; A2 as a whole is `DONE /
      ACCEPTED`; A3 is `UNLOCKED / NEXT`.
