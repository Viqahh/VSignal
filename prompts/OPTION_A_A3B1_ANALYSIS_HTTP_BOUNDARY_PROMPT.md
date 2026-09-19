Use Ponytail FULL.

Repository:
Viqahh/VSignal

Starting reviewed HEAD:
d8bb5a1f1ce2110d327e62d232bebc396fceb809

Implement:

A3B1 — Deterministic Decision-Support Analysis HTTP Boundary

A0  = DONE / ACCEPTED
A1  = DONE / ACCEPTED
A2  = DONE / ACCEPTED
A3A = DONE / ACCEPTED

A3B is now ACTIVE.

For implementation discipline, split A3B into:

A3B1 — deterministic analysis HTTP boundary
A3B2 — concrete authoritative ReferenceQuote integration
A3B3 — AI Explanation + Chart Review HTTP orchestration

This task is A3B1 ONLY.

After implementation:

A3  = ACTIVE
A3A = DONE / ACCEPTED
A3B = ACTIVE
A3B1 = REVIEW_PENDING
A3B2 = LOCKED / NEXT
A3B3 = LOCKED / FUTURE

A4–A7 remain LOCKED / FUTURE.

============================================================
1. PURPOSE
============================================================

Expose the accepted A3A DecisionSupportAnalysis through a thin FastAPI
boundary.

Implement:

    GET /api/v1/analysis/{symbol}?timeframe=H1

The endpoint must:

1. accept only public selection parameters;
2. fetch authoritative closed Binance candles server-side;
3. call the accepted A3A build_analysis_snapshot();
4. return the deterministic DecisionSupportAnalysis;
5. never trust client-authored market/feature/signal/risk facts.

A3B1 does NOT call Gemini.

A3B1 does NOT implement chart upload.

A3B1 does NOT yet implement the concrete live ReferenceQuote source.

Therefore A3B1 deliberately calls A3A with:

    reference_quote=None

and the returned product risk status is:

    UNAVAILABLE_NO_REFERENCE_ENTRY

This is valid under the accepted A3A/A0 contract.

Do NOT fabricate an entry from candle.close.

============================================================
2. EXISTING REPOSITORY FACTS
============================================================

Current public HTTP surface:

    GET /api/v1/market-data/{symbol}/candles

implemented in:

    services/engine/app/api/market_data.py

Current FastAPI application:

    services/engine/app/main.py

currently includes only market_data_router.

Existing authoritative candle implementation:

    app.market_data.binance.BinanceSpotProvider
    app.market_data.service.MarketDataService

Reuse those.

Do NOT duplicate Binance kline parsing/validation.

Accepted A3A entry point:

    app.analysis.build_analysis_snapshot

Do NOT reimplement features/signals/risk in the API layer.

============================================================
3. ENDPOINT
============================================================

Implement:

    GET /api/v1/analysis/{symbol}

Required query parameter:

    timeframe

Example:

    GET /api/v1/analysis/BTCUSDT?timeframe=H1

Canonical supported symbols/timeframes remain whatever
app.market_data.symbols currently defines.

Do not create a separate style parameter in A3B1.

The existing timeframe -> style semantics inside the accepted engines remain
authoritative.

Do not accept:

- candles
- current price
- indicators
- technical score
- signal strength
- Technical Bias
- risk entry
- stop
- targets
- provider
- timestamps
- feature/strategy/risk versions

from the HTTP client.

============================================================
4. SERVER-OWNED MARKET DATA ACQUISITION
============================================================

The HTTP request supplies only:

    symbol
    timeframe

The server must determine:

    reference_time = current UTC server time

and fetch enough recent Binance Spot candles for A3A's latest FeatureRow to
be ready.

Use the existing:

    MarketDataService
    BinanceSpotProvider

Do not directly call Binance from the route function.

Freeze a small operational A3B1 history constant, for example:

    ANALYSIS_HISTORY_BARS = 140

This is intentionally above the accepted features-v0.1 EMA100-bound warm-up
requirement.

Calculate the requested time window using the canonical timeframe duration
from app.market_data.symbols.TIMEFRAME_SECONDS.

Do not duplicate timeframe-second literals.

Use enough lookback that filtering an in-progress candle does not reduce the
history below feature readiness.

The final list passed to A3A must contain closed candles only.

MarketDataService remains responsible for:
- normalization;
- canonical symbol/timeframe handling;
- parsing;
- gap validation;
- closed-candle filtering.

A3B1 must NOT create or modify Candle objects itself.

============================================================
5. CLOCK / TESTABILITY
============================================================

Do not bury datetime.now() throughout the route.

Use one injectable server-clock boundary so offline tests can supply a fixed
UTC reference time.

Production default:

    datetime.now(tz=UTC)

Tests:
    deterministic fixed UTC datetime

The same reference_time should control:

- requested market-data range;
- MarketDataService reference_time;
- closed-candle filtering semantics.

No wall-clock sleeps.

============================================================
6. SERVICE / BOUNDARY STRUCTURE
============================================================

Keep the route thin.

Recommended structure:

services/engine/app/api/analysis.py
services/engine/app/api/analysis_service.py

or an equivalently clear split.

Example responsibility:

AnalysisHttpService
    -> fetch server-owned candles
    -> build_analysis_snapshot(candles, reference_quote=None)
    -> return DecisionSupportAnalysis

FastAPI route
    -> parse public symbol/timeframe
    -> call AnalysisHttpService
    -> map stable errors
    -> serialize response

Do NOT put feature/signal/risk calculations in app/api/.

============================================================
7. RESPONSE
============================================================

Return the accepted A3A:

    DecisionSupportAnalysis

Prefer using the actual model as the FastAPI response_model rather than
constructing a lookalike response dictionary.

The JSON must retain:

    contract_version

    market_overview
        symbol
        timeframe
        latest_closed_candle
        features
        market_data_as_of
        market_data_provider

    technical_analysis
        technical_bias
        technical_score
        signal_strength
        contributions
        quality_notes

    risk_scenario
        status
        analysis_price
        reference_entry
        entry_source
        entry_as_of
        decision

    versions

Do not rename signal_strength to:

    confidence
    probability
    win_rate
    win_probability

The API must not add any predictive-confidence field.

============================================================
8. RISK BEHAVIOR IN A3B1
============================================================

A3B1 has no authoritative live ReferenceQuote implementation yet.

Therefore every successful A3B1 analysis request must call:

    build_analysis_snapshot(candles, reference_quote=None)

Expected risk scenario:

    status = UNAVAILABLE_NO_REFERENCE_ENTRY
    analysis_price = latest closed candle.close
    reference_entry = null
    entry_source = null
    entry_as_of = null
    decision = null

This is intentional.

Do NOT:

- use candle.close as reference_entry;
- use current incomplete candle;
- use next candle;
- call an AI provider for price;
- accept user current price;
- invent a Binance quote adapter in this task.

A3B2 will implement the concrete authoritative ReferenceQuote source after a
separate review.

============================================================
9. ERROR CONTRACT
============================================================

Public errors must use the existing stable shape:

    {
      "detail": {
        "code": "...",
        "message": "..."
      }
    }

Never return:

- stack trace;
- repr(exception);
- raw Binance body;
- raw httpx error;
- secret/env value;
- internal filesystem path.

Reuse MarketDataError's existing sanitized semantics where appropriate.

Define an explicit mapping for A3A AnalysisError.

Recommended semantics:

EMPTY_MARKET_DATA
    -> HTTP 503

INSUFFICIENT_FEATURE_HISTORY
    -> HTTP 503

INVALID_MARKET_DATA
    -> HTTP 502

MISALIGNED_ANALYSIS_INPUT
    -> HTTP 500

INVALID_REFERENCE_QUOTE
    -> should not normally be reachable in A3B1;
       map safely if encountered, do not expose internals.

EXPLANATION_CONTEXT_UNREPRESENTABLE_RISK_STATE
    -> not reachable because A3B1 does not call build_analysis_context();
       do not invoke the A1 layer in this task.

Do not expose arbitrary str(exception) for an unexpected exception.

Expected domain errors may use their sanitized stable messages.

============================================================
10. PROVIDER FAILURE
============================================================

If Binance candle acquisition fails:

    deterministic analysis cannot be produced

so return the appropriate sanitized MarketDataError-derived HTTP failure.

Do NOT return a fabricated stale/synthetic analysis.

Do NOT call Gemini as fallback.

Do NOT fetch from a second exchange.

============================================================
11. RESOURCE LIFECYCLE
============================================================

Follow the current market-data dependency pattern.

BinanceSpotProvider/httpx client must be closed after the request when the
request dependency owns it.

Tests must prove resource cleanup where practical.

Do not create a leaked new httpx Client per internal function layer.

============================================================
12. MAIN APPLICATION
============================================================

Update:

    services/engine/app/main.py

to include the new analysis router.

The existing:

    /health
    /api/v1/market-data/...

must continue to work unchanged.

You may update the FastAPI app version from the stale Phase-2 value if the
repository convention supports it.

Do not add CORS/security/deployment configuration yet unless required for
the endpoint to function locally.

Those belong to later slices/A7.

============================================================
13. NO AI IN A3B1
============================================================

A3B1 must have no runtime call to:

    ExplanationService
    GeminiExplanationProvider
    ChartReviewService
    GeminiChartVisionProvider

No GEMINI_API_KEY required.

No chart image accepted.

No AI status in this endpoint beyond what already exists inside the
deterministic A3A model (which should be none).

============================================================
14. NO PERSISTENCE / AUTH YET
============================================================

Do not:

- write analysis history;
- create DB migrations;
- create users;
- create sessions;
- implement JWT;
- create API keys;
- add tenant IDs.

A5/A7 own the final multi-user/history/security work.

A3B1 is the deterministic public HTTP contract only.

============================================================
15. REQUIRED OFFLINE TESTS
============================================================

Create focused A3B1 tests.

At minimum prove:

Route contract:
- GET /api/v1/analysis/BTCUSDT?timeframe=H1 returns 200 with a valid
  DecisionSupportAnalysis shape;
- supported symbol/timeframe combinations pass;
- invalid symbol returns sanitized stable error;
- invalid timeframe returns sanitized stable error;
- no body/client analysis payload is required or trusted.

Server-owned acquisition:
- route/service calls MarketDataService, not feature engine directly from
  request data;
- fixed injected UTC clock determines acquisition range;
- enough history is requested;
- only returned closed candles reach A3A;
- symbol/timeframe used by A3A originate from server-owned candles.

Composition:
- build_analysis_snapshot is actually used;
- technical_bias equals accepted signal output;
- versions preserved;
- latest candle used;
- signal_strength field is present only under signal_strength, never a
  confidence/probability alias.

Risk:
- reference_quote=None is passed;
- response status = UNAVAILABLE_NO_REFERENCE_ENTRY;
- reference_entry is null;
- candle.close is not substituted as entry.

Error mapping:
- MarketDataUnavailable sanitized;
- ProviderRateLimited sanitized;
- EMPTY_MARKET_DATA -> intended HTTP status;
- INVALID_MARKET_DATA -> intended HTTP status;
- INSUFFICIENT_FEATURE_HISTORY -> intended HTTP status;
- unexpected internal exception returns a generic 500 message without
  leaking repr/stack details.

Regression:
- existing market-data route still works;
- /health still works.

Boundaries:
- no Gemini provider called;
- no research import;
- no persistence write;
- no database required;
- no auth required;
- no live Binance request in tests.

============================================================
16. DO NOT MODIFY ACCEPTED DOMAIN ENGINES
============================================================

Do NOT change executable code under:

services/engine/app/analysis/
services/engine/app/features/
services/engine/app/signals/
services/engine/app/risk/
services/engine/app/explanations/
services/engine/app/chart_review/
services/engine/app/persistence/
services/engine/app/backtest/
services/engine/research/

Do NOT modify apps/web/.

Expected executable changes should be limited primarily to:

services/engine/app/api/
services/engine/app/main.py

plus tests/docs.

If you believe an accepted domain package must change, STOP and report
before editing it.

============================================================
17. DOCS
============================================================

Create:

reviews/OPTION_A_A3B1_REVIEW_CHECKLIST.md

Save this prompt:

prompts/OPTION_A_A3B1_ANALYSIS_HTTP_BOUNDARY_PROMPT.md

Update as needed:

CURRENT_PHASE.md
docs/A3_DECISION_SUPPORT_API.md
docs/ROADMAP.md
docs/DECISIONS.md
docs/TESTING_STRATEGY.md
README.md

Add the next sequential decision for the A3B1 implementation.

Status after implementation:

A3  = ACTIVE
A3A = DONE / ACCEPTED
A3B = ACTIVE
A3B1 = REVIEW_PENDING
A3B2 = LOCKED / NEXT
A3B3 = LOCKED / FUTURE

Do NOT mark A3B1 accepted.

============================================================
18. VALIDATION
============================================================

Run:

cd services/engine
./.venv/bin/ruff check .
./.venv/bin/pytest -q tests/api
./.venv/bin/pytest -q

If existing API tests live elsewhere, include the new A3B1 tests in the
appropriate focused command and report the exact command/count.

No live Binance request.
No live Gemini request.

Push and verify normal CI.

============================================================
19. GIT
============================================================

One implementation commit directly on top of:

d8bb5a1f1ce2110d327e62d232bebc396fceb809

Preferred commit:

feat: add decision support analysis endpoint

============================================================
20. FINAL REPORT
============================================================

Return:

# VSignal A3B1 Deterministic Analysis HTTP Boundary Report

Status: PASS / FAIL

Git:
- exact SHA
- commit message
- changed files
- push status
- working tree

Endpoint:
- exact path/method
- request parameters
- response model
- app/main.py registration

Authoritative data:
- proof MarketDataService/BinanceSpotProvider reused
- history window constant
- injected UTC clock behavior
- proof only closed server-owned candles reach A3A

A3A reuse:
- proof build_analysis_snapshot reused
- proof accepted A3A package unchanged
- proof no client-authored authoritative data accepted

Risk:
- proof reference_quote=None
- proof UNAVAILABLE_NO_REFERENCE_ENTRY
- proof candle.close never becomes reference_entry

Errors:
- exact HTTP mapping
- sanitized response proof

Tests:
- focused API count
- full local count
- ruff result
- exact CI run
- actual CI pytest count

Scope:
- accepted A3A/A1/A2/feature/signal/risk engines unchanged
- frontend/DB/auth/research unchanged
- no live Binance/Gemini request

Phase:
A3 = ACTIVE
A3A = DONE / ACCEPTED
A3B = ACTIVE
A3B1 = REVIEW_PENDING
A3B2 = LOCKED / NEXT
A3B3 = LOCKED / FUTURE

End exactly:

`A3B1 implementation is ready for external review. The deterministic analysis HTTP boundary is implemented without a live ReferenceQuote, AI call, persistence write, auth layer, or client-trusted authoritative input; A3B1 remains REVIEW_PENDING.`
