# Option A / A3B2 Review Checklist — Concrete Authoritative ReferenceQuote Integration

Starting reviewed HEAD: `bbd89aeefde615b1d329fcaf6b2163cf44a5ee9e` (A3B1
externally accepted, D88). **Status: REVIEW_PENDING — not yet accepted.**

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
- [x] `tests/reference_quotes/` — 59 tests, fully offline, covering every
      item in §13/§14 of the implementation prompt.
- [x] `tests/api/` — 48 tests total (36 pre-existing A3B1 + 12 new A3B2),
      fully green, fully offline.
- [x] `./.venv/bin/ruff check .` clean.
- [x] Full local suite green (see `docs/DECISIONS.md` D89 for the exact
      count).
- [x] No `GEMINI_API_KEY` dependency anywhere in this task's tests.

## Documentation
- [x] `docs/A3B2_REFERENCE_QUOTE.md` created.
- [x] `CURRENT_PHASE.md`, `docs/A3_DECISION_SUPPORT_API.md`,
      `docs/ROADMAP.md`, `docs/DECISIONS.md` (new decision entry D89),
      `docs/TESTING_STRATEGY.md`, `README.md` updated to mark A3 =
      `ACTIVE`, A3B = `ACTIVE`, A3B1 = `DONE / ACCEPTED`, A3B2 =
      `REVIEW_PENDING`, A3B3 = `LOCKED / NEXT`.
- [x] `prompts/OPTION_A_A3B2_REFERENCE_QUOTE_PROMPT.md` saved.
- [x] Research status unchanged: R2C = `LOCKED / DO NOT RUN`; Phase 12B =
      `LOCKED / DO NOT RUN`; 2025 MODEL PERFORMANCE = `UNCONSUMED`; 2026
      EXTERNAL HOLDOUT = `UNTOUCHED`.

## Git
- [x] One implementation commit directly on top of
      `bbd89aeefde615b1d329fcaf6b2163cf44a5ee9e`.
- [x] Pushed to `origin/main`, no amend, no force push.
- [x] CI verified — see `docs/DECISIONS.md` D89 for the run URL and
      result.
- [x] `A3B2` marked `REVIEW_PENDING` — **not** accepted by this task.
      A3B3 has not started.
