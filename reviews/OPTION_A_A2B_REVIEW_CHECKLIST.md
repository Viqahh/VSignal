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
- [ ] `response_format = {"type": "text", "mime_type": "application/json",
      "schema": ChartReading.model_json_schema()}` sent exactly — A2A's
      own accepted schema, unmodified, no Gemini-specific translation
      layer needed.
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
- [ ] Raw image bytes never appear in request repr/str — verified with an
      embedded marker-byte test.
- [ ] The base64-encoded image string never appears in an
      exception/result repr — verified directly.
- [ ] API key never appears in any repr (settings, provider, or
      constructed SDK client).
- [ ] A fake secret embedded in a translated SDK exception's raw body
      never leaks through the sanitized adapter exception — verified
      directly in a test.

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
- [ ] `tests/chart_review/test_gemini_config.py`/`test_gemini_prompt.py`/
      `test_gemini.py`/`gemini_fakes.py` cover every item in this
      checklist.
- [ ] No `GEMINI_API_KEY` and no real network call anywhere in the
      offline suite (the `httpx.MockTransport`-based real-SDK tests
      included).
- [ ] All prior A2A tests (149) retained and passing unchanged; suite
      grew to 239 tests (+90 for A2B).
- [ ] Full engine suite passes: 1509 passed, 89 skipped (was 1419 before
      this task).
- [ ] `./.venv/bin/ruff check .` clean.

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

## Deferred live gate
- [ ] After external code review passes, run exactly one authorized real
      image smoke:
      ```
      cd services/engine
      GEMINI_API_KEY=... ./.venv/bin/python scripts/smoke_gemini_chart_review.py \
          --image /path/to/chart.png --symbol BTCUSDT --timeframe H1
      ```
      using the existing default `TIMEOUT_SECONDS=20.0`/`MAX_ATTEMPTS=1`
      (not preemptively raised). A2B acceptance requires evidence that: a
      real image reaches Gemini; a structured chart reading returns;
      `ChartReviewService` accepts it safely; real latency is measured;
      extracted fields remain `IMAGE_EXTRACTION`/`authoritative=false` on
      a real response; no secret/image data leaked; a Gemini failure, if
      encountered, is gracefully contained.

## Git
- [ ] One separate commit on top of
      `350c65d65de537b14272049dd5695b2fa5a0d715`, preferred message `feat:
      add Gemini chart vision provider`.
- [ ] Pushed to `origin/main`, no amend, no force push.
- [ ] CI verified green.
- [ ] `A2B` marked `REVIEW_PENDING` (not `DONE`/`ACCEPTED`) — this task
      does not itself constitute external acceptance, and does not
      itself constitute the required real-image smoke evidence.
