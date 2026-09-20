# Option A / A3B2 Review Checklist — Concrete Authoritative ReferenceQuote Integration

Starting reviewed HEAD: `bbd89aeefde615b1d329fcaf6b2163cf44a5ee9e` (A3B1
externally accepted, D88). Implementation: D89
(`0a3aedeeab51d5e913a12b40f7e35a5ae8885db8`). External-review hardening:
D90, see "External-review hardening (D90)" below
(`6076a06aabab7563d21ffebdb0183bc0216a323f`, docs-placeholder cleanup
`252b80779f0fc6ba1fcd7f1be45cd7a45e829e41`). Acceptance closeout: D91,
see "Acceptance closeout (D91)" below. **Status: DONE / ACCEPTED
(D91).**

## Scope discipline
- [x] Executable changes limited to a new `services/engine/app/
      reference_quotes/` package plus `services/engine/app/api/analysis.py`/
      `analysis_service.py`, plus tests/docs.
- [x] `services/engine/app/market_data/` (the whole package, including
      `app/api/market_data.py`) is byte-for-byte unchanged — verified via
      `git diff` against the starting HEAD.
- [x] No change to any accepted A3A/A1/A2/frozen engine file —
      `app/analysis/`, `app/features/`, `app/signals/`, `app/risk/`,
      `app/explanations/`, `app/chart_review/`, `app/persistence/`,
      `app/backtest/`, `services/engine/research/`, `apps/web/` all
      byte-for-byte unchanged.
- [x] No live Binance request at any point during implementation or
      testing (D86's incident is not repeated). No live Gemini request.
- [x] No auth, persistence, history, frontend, or deployment change.
- [x] A3B3 not started.

## New package: `app/reference_quotes/`
- [x] Sibling package, not added to `app/market_data/binance.py` or any
      other frozen legacy module.
- [x] `errors.py` — `ReferenceQuoteUnavailable`/`RateLimited`/`Invalid`/
      `Stale`, each with a distinct stable `.code`.
- [x] `models.py` — `QuoteObservation` frozen dataclass;
      `BINANCE_SPOT_LAST_TRADE` source constant;
      `REFERENCE_QUOTE_MAX_AGE_SECONDS = 30`;
      `REFERENCE_QUOTE_MAX_FUTURE_SKEW_SECONDS = 5`.
- [x] `provider.py` — `ReferenceQuoteProvider` protocol,
      `fetch_latest(symbol) -> QuoteObservation`.
- [x] `binance.py` — concrete adapter; owns the HTTP GET, status/error
      mapping, and strict payload parsing only.
- [x] `service.py` — `check_freshness()` + `ReferenceQuoteService`; owns
      canonical symbol trust boundary, freshness, and construction of the
      accepted A3A `ReferenceQuote` via `build_reference_quote()`.
- [x] No `ReferenceQuote` is ever deserialized from user input.

## Provider request/response contract
- [x] `GET /api/v3/trades` — exact path.
- [x] Query params exactly `symbol=<canonical symbol>&limit=1`.
- [x] No API key / `X-MBX-APIKEY` header sent.
- [x] Uses `settings.binance_base_url` — no second hardcoded base URL.
- [x] `price` parsed as `Decimal`, rejecting non-string, non-decimal,
      non-finite, and non-positive values (`"0"`, `"-1"`, `"NaN"`,
      `"Infinity"`, a raw float, `None`).
- [x] `time` parsed as an integer millisecond epoch, converted to exact
      timezone-aware UTC; a `bool` value is explicitly rejected (checked
      before the `int` check, since `bool` subclasses `int`); an
      out-of-range/negative value is rejected.
- [x] Multiple returned items: only the first is used.
- [x] `qty`/`quoteQty`/`isBuyerMaker`/`isBestMatch` never influence
      semantics.
- [x] Raw response body/`repr(exception)`/filesystem path/env value never
      appears in a raised error's message (proven with secret-marker
      tests).

## Error mapping
- [x] Timeout / connection failure -> `ReferenceQuoteUnavailable`.
- [x] HTTP `429` or `418` -> `ReferenceQuoteRateLimited`.
- [x] HTTP `5xx` -> `ReferenceQuoteUnavailable`.
- [x] Any other non-`200` -> `ReferenceQuoteUnavailable`.
- [x] Malformed JSON, non-array top level, empty array, non-object item,
      missing/invalid `price`, missing/invalid `time` -> `ReferenceQuoteInvalid`.
- [x] No retry logic anywhere in A3B2.

## Freshness contract
- [x] Frozen constants exact: max age 30s, max future skew 5s.
- [x] Uses the same injectable server clock already present in the A3B1
      analysis HTTP flow — no second clock source.
- [x] Age exactly 30s accepted; 30s + 1μs rejected as stale.
- [x] 5s in the future accepted; 5s + 1μs rejected as stale/future-invalid.
- [x] `quote.as_of` is never rewritten to server receipt time — proven by
      a dedicated test asserting the observation's timestamp is unchanged
      after `check_freshness()` runs.
- [x] A naive or non-UTC-offset observation/reference timestamp is
      rejected as invalid, never silently accepted.

## Graceful risk degradation
- [x] `ReferenceQuoteService.fetch_reference_quote()` never raises to its
      caller — every failure mode (`ReferenceQuoteError` subclass,
      `InvalidReferenceQuoteError`, or an unexpected raw exception)
      resolves to `None`.
- [x] `AnalysisHttpService` calls
      `build_analysis_snapshot(candles, reference_quote=None)` on quote
      failure — the endpoint stays HTTP 200 if candle analysis succeeded.
- [x] `risk_scenario.status == "UNAVAILABLE_NO_REFERENCE_ENTRY"`,
      `reference_entry is None`, `entry_source is None`,
      `entry_as_of is None`, `decision is None` on quote failure.
- [x] Technical Analysis is unaffected by quote failure.
- [x] No fallback to `candle.close`, a next/in-progress candle, an
      average price, an AI price, or a client-submitted price — ever.
- [x] A market-data/candle failure still follows A3B1's existing HTTP
      error behavior unchanged (quote failure never masks or overrides a
      candle failure).

## Available risk path
- [x] A fresh, valid observation is built into the accepted A3A
      `ReferenceQuote` via `build_reference_quote(symbol, price,
      source=BINANCE_SPOT_LAST_TRADE, as_of=...)` — never a
      hand-constructed lookalike.
- [x] `risk_scenario.status == "AVAILABLE"`, `reference_entry` exactly
      equal to the trade price, `entry_source ==
      "BINANCE_SPOT_LAST_TRADE"`, `entry_as_of` exactly the trade
      timestamp.
- [x] `analysis_price` remains the latest closed candle's close and is
      proven to differ from `reference_entry` in the same response.
- [x] `evaluate_risk()` actually runs and its (possibly `NO_TRADE`)
      decision is surfaced — a `NO_TRADE` risk decision does not change
      the product-level `AVAILABLE` status.
- [x] `risk-v0.1` itself is not modified.

## Analysis service integration
- [x] `AnalysisHttpService.build_analysis()` validates the canonical
      symbol via `validate_symbol()` before any quote network request —
      an invalid symbol never causes Binance quote traffic.
- [x] Timeframe is also validated before any network call.
- [x] One `reference_time = clock()` captured per request, reused for
      both the quote freshness check and the candle acquisition window.
- [x] Quote-provider failure never bypasses candle validation.

## FastAPI dependency
- [x] `app/api/analysis.py` adds `get_quote_service()` using
      `settings.binance_base_url`, constructing the concrete Binance
      provider, yielding `ReferenceQuoteService`, closing its owned HTTP
      client in a `finally` block.
- [x] No API key required.
- [x] No new public endpoint — enriches the existing
      `GET /api/v1/analysis/{symbol}?timeframe=...` route only.
- [x] The frozen legacy `app/api/market_data.py` is not modified.

## Trust boundary
- [x] Client-submitted `?current_price=`, `?reference_entry=`,
      `?quote_price=`, `?entry_source=` never reach or affect the trusted
      `ReferenceQuoteService` call or the response.
- [x] No client quote metadata (price/timestamp/source) is ever trusted.

## Test network safety
- [x] Every `TestClient`-based test in `tests/api/test_analysis.py`
      overrides `get_quote_service` by default (`StubQuoteService(result=
      None)`), preventing any accidental construction of the real
      `BinanceReferenceQuoteProvider`.
- [x] `test_no_test_can_reach_the_real_binance_base_url` structurally
      proves both `get_quote_service` and `get_service` are overridden
      for every request the focused suite makes.
- [x] Concrete provider tests use `httpx.MockTransport` exclusively.
- [x] No ad-hoc curl, no manual live sanity request, no live Binance
      request anywhere in this task (offline REPL scripts used for
      empirical verification during development used `httpx.MockTransport`
      only, never a real base URL).

## Boundary tests (`app/reference_quotes/`)
- [x] No FastAPI/Starlette import.
- [x] No persistence import (`app.persistence`) by full module path.
- [x] No research/`ml_model`/`ml_economic_target`/`r2_dataset`/`r2_model`
      import.
- [x] No Gemini/`google-genai` import.
- [x] No chart-review/explanation dependency.
- [x] No DB (`sqlalchemy`/`alembic`/`asyncpg`/`psycopg`) dependency.
- [x] No client-facing request-DTO-looking class defined.
- [x] Does not modify the accepted `app.analysis` package.
- [x] Does not import the frozen legacy `app.market_data.binance` module.

## Offline tests
- [x] `tests/reference_quotes/` — 68 tests, fully offline (59 D89 +
      9 D90), covering every item in §13/§14 of the implementation
      prompt plus the D90 symbol-integrity and sanitization hardening.
- [x] `tests/api/` — 49 tests total (48 pre-existing + 1 new D90
      invariant test), fully green, fully offline.
- [x] `./.venv/bin/ruff check .` clean.
- [x] Full local suite green (see `docs/DECISIONS.md` D90 for the exact
      count).
- [x] No `GEMINI_API_KEY` dependency anywhere in this task's tests.

## Documentation
- [x] `docs/A3B2_REFERENCE_QUOTE.md` created (D89), updated (D90) with
      the symbol-integrity boundary and sanitized-error sections.
- [x] `CURRENT_PHASE.md`, `docs/A3_DECISION_SUPPORT_API.md`,
      `docs/ROADMAP.md`, `docs/DECISIONS.md` (new decision entries D89,
      D90), `docs/TESTING_STRATEGY.md`, `README.md` updated to mark A3 =
      `ACTIVE`, A3B = `ACTIVE`, A3B1 = `DONE / ACCEPTED`, A3B2 =
      `REVIEW_PENDING`, A3B3 = `LOCKED / NEXT`.
- [x] `prompts/OPTION_A_A3B2_REFERENCE_QUOTE_PROMPT.md` saved (D89; not
      re-saved for D90's own external-review-hardening prompt).
- [x] Research status unchanged: R2C = `LOCKED / DO NOT RUN`; Phase 12B =
      `LOCKED / DO NOT RUN`; 2025 MODEL PERFORMANCE = `UNCONSUMED`; 2026
      EXTERNAL HOLDOUT = `UNTOUCHED`.

## External-review hardening (D90)
- [x] **Finding 1 (P1 — provider observation symbol not aligned with
      requested canonical symbol):** `ReferenceQuoteService.
      fetch_reference_quote()` now canonicalizes the requested symbol
      via `app.market_data.symbols.validate_symbol()` *before* calling
      the provider — an unsupported symbol causes zero provider calls.
      The provider is called with the canonical symbol. The returned
      `observation.symbol` must exactly equal the canonical requested
      symbol; a mismatch raises the internal `ReferenceQuoteInvalid`,
      caught by the service's existing never-raises contract and
      degraded to `None` — never silently normalized, never passed to
      `build_reference_quote()`/A3A with a foreign symbol.
      `AnalysisHttpService`'s own pre-network `validate_symbol()` call
      is retained unchanged (defense in depth), and A3A's own
      symbol-alignment check (`MISALIGNED_ANALYSIS_INPUT`) is untouched.
- [x] Test: lower-case/whitespace symbol canonicalized before the
      provider is called
      (`test_lowercase_whitespace_symbol_is_canonicalized_before_provider_call`).
- [x] Test: unsupported symbol invokes the provider zero times
      (`test_unsupported_symbol_never_invokes_provider`).
- [x] Test: an observation matching the canonical requested symbol is
      accepted (`test_observation_matching_requested_canonical_symbol_is_accepted`).
- [x] Test: an observation reporting a different, individually
      supported symbol degrades to `None`
      (`test_observation_with_another_supported_symbol_degrades_to_none`).
- [x] Test: the provider receives the canonical symbol exactly
      (`test_provider_receives_canonical_symbol_exactly`).
- [x] HTTP-level invariant test: valid BTC candles + a quote provider
      that wrongly reports an `ETHUSDT` observation still returns HTTP
      `200` with unchanged `technical_analysis` and `risk_scenario.status
      = UNAVAILABLE_NO_REFERENCE_ENTRY`, `reference_entry = null` — never
      `MISALIGNED_ANALYSIS_INPUT` or a generic `500`
      (`test_wrong_symbol_quote_observation_never_reaches_a3a_misalignment`
      in `tests/api/test_analysis.py`).
- [x] **Finding 2 (P2 — sanitized provider errors echo raw field
      values):** `app/reference_quotes/binance.py`'s invalid-price and
      invalid/out-of-range-time error messages no longer interpolate the
      raw malformed field value (`f"...got {raw!r}"` removed); both are
      now fixed diagnostic strings (`"Binance trade price must be
      finite and > 0"`, `"Binance trade time is out of supported
      range"`). No raw field string, raw response body, `repr(raw)`, or
      arbitrary provider exception message appears in any
      `ReferenceQuoteError` message. HTTP status code, the stable error
      code, and the provider name remain available where already
      present.
- [x] Test: invalid-price secret marker never leaked
      (`test_invalid_price_secret_marker_never_leaked`).
- [x] Test: invalid/malformed time secret marker never leaked
      (`test_invalid_time_secret_marker_never_leaked`).
- [x] Test: a very large malformed time value never leaked
      (`test_very_large_malformed_time_value_never_leaked`).
- [x] Test: an out-of-range time value never leaked
      (`test_out_of_range_time_error_never_leaks_raw_value`).
- [x] Existing raw-body/raw-malformed-JSON sanitization tests
      (`test_raw_provider_body_never_leaked_in_exception_message`,
      `test_raw_malformed_body_never_leaked_on_invalid_json`) preserved
      unchanged.
- [x] Executable changes limited to `services/engine/app/
      reference_quotes/binance.py`/`service.py` plus tests — no change to
      `app/api/analysis.py`/`analysis_service.py` was needed.
- [x] No modification to `app/analysis/`, `app/market_data/` (only its
      existing `symbols.py`/`errors.py` pure-validation/error-type
      exports are imported, never modified), `app/features/`,
      `app/signals/`, `app/risk/`, `app/explanations/`,
      `app/chart_review/`, `app/persistence/`, `app/backtest/`,
      `services/engine/research/`, `apps/web/`.
- [x] No live Binance/Gemini request. No A3B3 work started.

## Git
- [x] Initial implementation: one commit directly on top of
      `bbd89aeefde615b1d329fcaf6b2163cf44a5ee9e`
      (`0a3aedeeab51d5e913a12b40f7e35a5ae8885db8`, D89).
- [x] External-review hardening: one further commit directly on top of
      `0a3aedeeab51d5e913a12b40f7e35a5ae8885db8`
      (`6076a06aabab7563d21ffebdb0183bc0216a323f`, D90), followed by one
      docs-only placeholder-cleanup commit
      (`252b80779f0fc6ba1fcd7f1be45cd7a45e829e41`).
- [x] Acceptance closeout (D91): docs/status-only commit directly on top
      of `252b80779f0fc6ba1fcd7f1be45cd7a45e829e41` — no executable
      production, test, or research code changed.
- [x] Pushed to `origin/main`, no amend, no force push.
- [x] CI verified — see `docs/DECISIONS.md` D89/D90/D91 for the run
      URLs/results.
- [x] `A3B2` marked `DONE / ACCEPTED` (D91). A3B3 is `UNLOCKED / NEXT`.

## Acceptance closeout (D91)
- [x] External review accepted A3B2 after the D89 implementation, the
      D90 hardening (symbol-integrity boundary, sanitized provider
      errors), and one controlled live-provider smoke run at the
      unchanged final HEAD `252b80779f0fc6ba1fcd7f1be45cd7a45e829e41`.
- [x] Live smoke: exactly one real `GET /api/v3/trades?symbol=BTCUSDT
      &limit=1` request through the actual `BinanceReferenceQuoteProvider`/
      `settings.binance_base_url`, run from a diagnostic script outside
      the repository (never committed). Result: `LIVE_QUOTE_SMOKE =
      PASS`, `REQUEST_COUNT = 1`, `OBSERVATION_SYMBOL = BTCUSDT`,
      `SOURCE = BINANCE_SPOT_LAST_TRADE`, a finite positive `PRICE`, an
      exact-UTC `AS_OF`, `AGE_SECONDS ≈ 0.86`, `REFERENCE_QUOTE_BUILT =
      True`.
- [x] The already-fetched observation was validated by wrapping it in a
      local in-memory stub provider and calling the unmodified
      `ReferenceQuoteService.fetch_reference_quote()` against it —
      proven to cause no second network request.
- [x] No retry, no Binance klines request, no Gemini request, no API
      key, and no repository modification occurred during the smoke.
- [x] `git status --short` empty and `git rev-parse HEAD` unchanged
      (`252b80779f0fc6ba1fcd7f1be45cd7a45e829e41`) immediately after the
      smoke.
- [x] This closeout itself is docs/status only — no executable
      production, test, or research code was changed to reach it,
      verified via empty `git diff` against
      `252b80779f0fc6ba1fcd7f1be45cd7a45e829e41` on every executable/
      test/research path.
- [x] Every item in this checklist holds as of the accepted state,
      including the D90 external-review hardening section above.
- [x] `A3B2` is now marked `DONE / ACCEPTED` (D91); `A3B3` is
      `UNLOCKED / NEXT`.
- [x] This acceptance does **not** prove AI Explanation HTTP
      orchestration, chart-upload HTTP security, Gemini production
      availability, auth/session, multi-user isolation, persistence/
      history, rate limiting, production HTTPS/deployment, or load/
      concurrency readiness — those remain A3B3/A4-A7 responsibilities.
- [x] D89/D90 historical evidence was not rewritten by this closeout —
      only forward-looking status pointers and the live-smoke acceptance
      evidence were added.
