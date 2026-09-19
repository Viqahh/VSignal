Use Ponytail FULL.

Repository:
Viqahh/VSignal

Starting reviewed HEAD:
ee45d1ab0692c2fa3671480b3095f24eb921e885

Implement:

A3A — Decision-Support Analysis Orchestration Core

A0 = DONE / ACCEPTED
A1 = DONE / ACCEPTED
A2 = DONE / ACCEPTED

A3 is now ACTIVE.

Split A3 into:

A3A — provider-neutral/internal decision-support analysis orchestration core
A3B — public FastAPI boundary + AI/chart-review HTTP orchestration

This task is A3A ONLY.

Do NOT create new public FastAPI endpoints yet.
Do NOT modify app/main.py.
Do NOT make live Binance/Gemini requests.
Do NOT add auth, frontend, persistence migrations, or history.
Do NOT alter accepted A1/A2 implementations.
Do NOT touch research.

After implementation:

A3 = ACTIVE
A3A = REVIEW_PENDING
A3B = LOCKED / NEXT

============================================================
1. PURPOSE
============================================================

Build the trusted server-side analysis object that A3B can later expose
through HTTP.

A3A must compose the already accepted/frozen production engines:

market_data Candle
    ->
features.calculate_features()
    ->
signals.evaluate_signal()
    ->
optional risk.evaluate_risk()
    ->
server-owned A1 AnalysisContext
    ->
server-owned A2 ChartReviewContext

without changing any of those engines.

The result is a deterministic Decision-Support Analysis Snapshot.

This snapshot is NOT:
- a predictive model;
- a confidence/probability result;
- personalized investment advice;
- a client-authored authoritative payload.

============================================================
2. TRUST BOUNDARY
============================================================

A3A consumes trusted internal domain objects only.

Do NOT create a Pydantic HTTP/request DTO that lets a client submit:

price
candles
features
indicator values
technical score
signal strength
risk levels
market-data timestamps
provider metadata
feature/strategy/risk versions

and have those become authoritative.

The future A3B endpoint will recompute from server-owned symbol/timeframe
inputs.

Freeze the future pattern as:

    public symbol/timeframe
        ->
    server loads authoritative candles
        ->
    A3A builds analysis

Never:

    client submits previously-returned analysis JSON
        ->
    server trusts it

A3A itself has no HTTP parser.

============================================================
3. PACKAGE
============================================================

Create a new package, preferably:

services/engine/app/analysis/

Recommended files:

__init__.py
errors.py
models.py
service.py

Exact split may differ if justified.

Tests:

services/engine/tests/analysis/

Do not put A3A orchestration inside:
app/api/
app/features/
app/signals/
app/risk/
app/explanations/
app/chart_review/

============================================================
4. FROZEN EXISTING ENGINES
============================================================

Reuse as-is:

app.features.calculate_features
app.signals.evaluate_signal
app.risk.evaluate_risk

A1:
app.explanations.context.build_analysis_context

A2:
app.chart_review.context.build_chart_review_context

Do NOT reimplement their logic.

Do NOT duplicate:
FEATURE_VERSION
STRATEGY_VERSION
RISK_VERSION
A1/A2 version constants.

Import canonical constants.

============================================================
5. TRUSTED ANALYSIS INPUT
============================================================

A3A should receive:

- a non-empty ordered sequence of trusted, normalized, CLOSED Candle objects;
- optional trusted ReferenceQuote.

Do NOT perform network access in A3A.

Do NOT accept raw Binance arrays.

Do NOT accept current price from a user.

A future A3B data-source adapter will fetch candles/reference quotes.

A3A should derive:

    symbol
    timeframe
    latest closed candle
    market_data_as_of

from the trusted candles themselves.

Use the final/latest candle as the analysis candle.

Require all candles to describe one canonical symbol/timeframe and satisfy
the existing feature-engine contract.

Do not silently normalize internally inconsistent domain objects.

============================================================
6. REFERENCE QUOTE CONTRACT
============================================================

Create a small frozen provider-neutral ReferenceQuote model for trusted
server-side quote data.

At minimum:

    symbol
    price: Decimal
    source
    as_of: UTC datetime

Requirements:

- price finite and > 0;
- exact canonical symbol;
- timezone-aware exact UTC timestamp;
- no authoritative flag supplied by an HTTP client;
- no AI-derived price can construct this object through the public layer.

Do NOT implement a Binance live quote adapter in A3A.

Do NOT invent a freshness/staleness threshold yet.

That belongs to A3B/concrete quote-source review.

============================================================
7. ANALYSIS PIPELINE
============================================================

Implement one clear entry point, for example:

    build_analysis_snapshot(
        candles,
        reference_quote=None,
    )

or an equivalent service abstraction.

Pipeline:

1. Validate trusted candle sequence through existing engine contracts.
2. Run:
       calculate_features(candles)
3. Select the latest FeatureRow aligned to the latest closed candle.
4. Require that latest FeatureRow is usable for deterministic analysis.
5. Run:
       evaluate_signal(latest_feature)
6. If reference_quote is present:
       validate symbol alignment
       call:
           evaluate_risk(
               signal,
               latest_feature,
               latest_candle,
               reference_quote.price,
           )
7. If no reference quote:
       DO NOT substitute:
           candle.close
           next-bar open
           image-extracted current price
           user-entered price
       risk scenario must become:
           UNAVAILABLE_NO_REFERENCE_ENTRY
8. Build server-owned A1 AnalysisContext from these same authoritative
   objects.
9. Build server-owned A2 ChartReviewContext from the same authoritative
   objects and recent candle window.

No AI provider call occurs in A3A.

============================================================
8. PRODUCT ANALYSIS MODELS
============================================================

Create frozen A3A product-domain models.

Recommended high-level shape:

DecisionSupportAnalysis
    contract_version
    market_overview
    technical_analysis
    risk_scenario
    versions

MarketOverview:
    symbol
    timeframe
    latest_closed_candle
    features / indicator context
    market_data_as_of
    market_data_provider

TechnicalAnalysis:
    technical_bias
    technical_score
    signal_strength
    contributions
    quality_notes

Important naming:

SignalDecision.direction
    ->
technical_bias

SignalDecision.quality_reasons
    ->
quality_notes

Never label signal_strength as:

confidence
win_probability
profit_probability

Do not expose SignalDecision.confidence as a user-facing confidence score.

Preserve the mandatory semantic disclosure that Technical Bias is
deterministic technical analysis and not a validated future-profit
probability.

============================================================
9. RISK SCENARIO MODEL
============================================================

Freeze public/product-level risk status:

    AVAILABLE
    UNAVAILABLE_NO_REFERENCE_ENTRY

If no ReferenceQuote:

    status = UNAVAILABLE_NO_REFERENCE_ENTRY
    analysis_price = latest closed candle.close
    reference_entry = None
    entry_source = None
    entry_as_of = None
    decision = None

If a valid ReferenceQuote exists:

    status = AVAILABLE
    analysis_price = latest closed candle.close
    reference_entry = quote.price
    entry_source = quote.source
    entry_as_of = quote.as_of
    decision = existing RiskDecision

Even if risk-v0.1 returns final direction NO_TRADE due its own filters, the
risk evaluation itself was still performed, so the product-level status
remains AVAILABLE and the RiskDecision carries the reasons.

Do not invent another risk calculation.

============================================================
10. A1 / A2 SERVER-OWNED CONTEXT
============================================================

A3A must make it mechanically easy for A3B to invoke A1/A2 without a client
resubmitting authoritative numbers.

The analysis build result/service should retain or expose safe INTERNAL
methods/objects for:

    AnalysisContext
    ChartReviewContext

These contexts must be built using the accepted canonical builders:

    build_analysis_context(...)
    build_chart_review_context(...)

Do not hand-construct lookalike dictionaries.

The same:

candle
features
signal
risk

must be used consistently.

For ChartReviewContext, supply a useful recent-candle window derived from
the same trusted input candles.

No image enters A3A.

============================================================
11. VERSIONING
============================================================

Add an A3A analysis contract version, for example:

    DECISION_SUPPORT_ANALYSIS_VERSION =
        "decision-support-analysis-v0.1"

Do not change:

PRODUCT_POSITIONING_VERSION
FEATURE_VERSION
STRATEGY_VERSION
RISK_VERSION
A1 versions
A2 versions

Analysis output must make version provenance explicit.

============================================================
12. ERROR CONTRACT
============================================================

Create stable A3A errors/codes.

At minimum distinguish:

- EMPTY_MARKET_DATA
- INVALID_MARKET_DATA
- INSUFFICIENT_FEATURE_HISTORY
- MISALIGNED_ANALYSIS_INPUT
- INVALID_REFERENCE_QUOTE

Do not expose:
- stack traces;
- arbitrary repr();
- raw third-party error bodies;
- secrets.

A3B will later map these stable errors to HTTP responses.

Do not assign HTTP status codes inside the analysis domain unless there is
a compelling existing repository convention.

============================================================
13. NO AI FAILURE COUPLING YET
============================================================

A3A does NOT call Gemini.

Therefore deterministic analysis must have zero runtime dependency on:

GEMINI_API_KEY
ExplanationProvider
GeminiChartVisionProvider availability

A future A3B request may invoke A1/A2 using A3A's server-built contexts.

That later AI failure must never mutate or remove:

market_overview
technical_analysis
risk_scenario

A3A should make this separation structural.

============================================================
14. REQUIRED TESTS
============================================================

Fully offline.

Test at minimum:

Trusted candle input:
- empty sequence rejected;
- mixed symbols rejected;
- mixed timeframes rejected;
- non-closed candle rejected;
- noncanonical values rejected through existing engine contracts;
- latest candle is chosen deterministically.

Features:
- calculate_features is actually used;
- latest aligned FeatureRow selected;
- unusable/not-ready latest feature produces stable A3A error.

Technical analysis:
- evaluate_signal actually used;
- technical_bias exactly mirrors SignalDecision.direction;
- technical_score exact;
- signal_strength exact;
- quality_reasons map only to quality_notes;
- signal_strength never appears under a confidence/probability field.

Risk:
- no quote -> UNAVAILABLE_NO_REFERENCE_ENTRY;
- candle.close is NOT silently substituted as entry;
- valid quote -> evaluate_risk called with quote.price;
- response records analysis_price separately from reference_entry;
- entry_source and entry_as_of preserved;
- mismatched quote symbol rejected;
- non-positive/non-finite quote rejected;
- risk NO_TRADE still yields product risk status AVAILABLE when quote existed.

Context integrity:
- A1 AnalysisContext is accepted by A1 builder;
- A2 ChartReviewContext is accepted by A2 builder;
- both use the exact same latest candle/features/signal;
- no client-shaped authoritative dictionary exists in A3A.

Versioning:
- canonical FEATURE_VERSION;
- canonical STRATEGY_VERSION;
- canonical RISK_VERSION;
- A3A contract version exact.

Boundaries:
- no import from research;
- no DB dependency;
- no FastAPI dependency in app/analysis;
- no google-genai import in app/analysis;
- no network access.

Regression:
- all existing A0/A1/A2/research tests remain green.

============================================================
15. DO NOT MODIFY ACCEPTED PACKAGES
============================================================

No executable changes inside:

services/engine/app/market_data/
services/engine/app/features/
services/engine/app/signals/
services/engine/app/risk/
services/engine/app/explanations/
services/engine/app/chart_review/
services/engine/app/persistence/
services/engine/app/backtest/
services/engine/research/

Do not modify:

services/engine/app/api/
services/engine/app/main.py
services/engine/app/config.py
apps/web/

unless an import/export-only change becomes strictly necessary.
If so, STOP and explain before changing it.

============================================================
16. DOCS
============================================================

Create:

docs/A3_DECISION_SUPPORT_API.md
reviews/OPTION_A_A3A_REVIEW_CHECKLIST.md

Save this prompt:

prompts/OPTION_A_A3A_DECISION_SUPPORT_ORCHESTRATION_PROMPT.md

Update as necessary:

CURRENT_PHASE.md
docs/ROADMAP.md
docs/PRODUCT_ARCHITECTURE.md
docs/DECISIONS.md
docs/TESTING_STRATEGY.md
README.md

Status after implementation:

A0  = DONE / ACCEPTED
A1  = DONE / ACCEPTED
A2  = DONE / ACCEPTED

A3  = ACTIVE
A3A = REVIEW_PENDING
A3B = LOCKED / NEXT

A4–A7 = LOCKED / FUTURE

Do NOT mark A3A accepted.

============================================================
17. VALIDATION
============================================================

Run:

cd services/engine
./.venv/bin/ruff check .
./.venv/bin/pytest -q tests/analysis
./.venv/bin/pytest -q

No live Binance request.
No live Gemini request.

Push and verify normal CI.

============================================================
18. GIT
============================================================

One separate commit on top of:

ee45d1ab0692c2fa3671480b3095f24eb921e885

Preferred commit:

feat: add decision support analysis core

============================================================
19. FINAL REPORT
============================================================

Return:

# VSignal A3A Decision-Support Analysis Core Report

Status: PASS / FAIL

Git:
- exact SHA
- commit message
- changed files
- push status
- working tree

Contract:
- A3A contract version
- analysis model shape
- error codes

Pipeline:
- proof calculate_features reused
- proof evaluate_signal reused
- proof evaluate_risk reused only with ReferenceQuote
- proof candle.close is never substituted for reference entry

Trust boundary:
- proof no client-authored authoritative facts
- proof A1 AnalysisContext server-built
- proof A2 ChartReviewContext server-built

Risk:
- proof unavailable-without-reference-entry behavior
- proof quote provenance preserved

Tests:
- focused A3A count
- full local count
- ruff
- exact CI run
- actual CI pytest count

Scope:
- confirmation A1/A2/frozen engines unchanged
- confirmation API/main/frontend/DB/research unchanged
- confirmation no live network request

Phase:
A3 = ACTIVE
A3A = REVIEW_PENDING
A3B = LOCKED / NEXT

End exactly:

`A3A implementation is ready for external review. No public HTTP route, live provider call, persistence change, or client-trusted authoritative input was introduced; A3A remains REVIEW_PENDING.`
