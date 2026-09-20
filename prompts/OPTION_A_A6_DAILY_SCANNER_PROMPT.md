Use Ponytail FULL.

Repository:
Viqahh/VSignal

Starting externally accepted HEAD:
1d1070b785497506847c6d4a7e098261dfe02bb5

Implement and internally harden:

A6 — Daily Market Scanner / Watchlist

This is ONE complete implementation + self-hardening task.

The design below is intentionally explicit so A6 does not overlap A3,
A4, A5, or A7.

Before committing:

1. inspect the accepted A3 Analysis contracts actually reused;
2. inspect A4 frontend/BFF patterns;
3. inspect A5 boundaries and DO NOT extend them;
4. implement the complete A6 v0.1 scope below;
5. perform an adversarial review for trust, partial failure, race safety,
network fanout, UI language, and scope overlap;
6. fix findings in this SAME task;
7. run the full engine/web validation matrix;
8. push one implementation commit;
9. leave A6 REVIEW_PENDING for external review.

Do NOT mark A6 accepted.

============================================================
0. CURRENT ACCEPTED STATE
============================================================

Starting HEAD:

    1d1070b785497506847c6d4a7e098261dfe02bb5

A0 = DONE / ACCEPTED
A1 = DONE / ACCEPTED
A2 = DONE / ACCEPTED
A3 = DONE / ACCEPTED
A4 = DONE / ACCEPTED
A5 = DONE / ACCEPTED

A6 = UNLOCKED / NEXT

A7 = LOCKED / FUTURE

Research remains unchanged:

R2C = LOCKED / DO NOT RUN
Phase 12B = LOCKED / DO NOT RUN
2025 MODEL PERFORMANCE = UNCONSUMED
2026 EXTERNAL HOLDOUT = UNTOUCHED

After implementation:

    A6 = REVIEW_PENDING

Do NOT start A7.

============================================================
1. A6 PRODUCT PURPOSE
============================================================

A6 implements:

    Daily Market Scanner / Watchlist

It is a:

    deterministic market-condition scanner

It is NOT:

- a validated signal feed;
- a predictive model;
- a profitability ranking;
- a recommendation engine;
- an AI scanner;
- an execution/trading system.

Canonical product meaning:

    scan the fixed VSignal crypto universe
    for transparent deterministic conditions
    already supported by accepted market/features/signals logic.

The scanner helps the user answer:

    "What is happening across the supported markets right now?"

It does NOT answer:

    "Which trade will be profitable?"

============================================================
2. MANDATORY NON-OVERLAP MATRIX
============================================================

A6 owns ONLY:

- deterministic scanner domain;
- scanner HTTP endpoint;
- same-origin scanner BFF;
- `/scanner` frontend;
- scanner UI filtering/display;
- activating Scanner navigation.

A3 continues to own:

- authoritative market acquisition;
- features;
- Technical Bias;
- Signal Strength;
- Risk Scenario;
- individual Analysis.

A4 continues to own:

- Analysis page;
- Chart Review page;
- existing frontend/BFF foundation.

A5 continues to own:

- saved History;
- historical artifact capture;
- journal;
- anonymous History session;
- PostgreSQL History persistence.

A7 continues to own:

- real authentication/accounts;
- tenant identity;
- production scheduling infrastructure;
- cron/workers;
- scanner background jobs;
- push notifications;
- publication jobs;
- operational dedup;
- rate limiting;
- production caching;
- production SLOs;
- provider failover;
- monitoring;
- production deployment;
- HTTPS/load/concurrency hardening.

DO NOT blur these boundaries.

============================================================
3. IMPORTANT A6 RESCOPE — NO BACKGROUND SCHEDULER
============================================================

Historical Phase 14 described a scheduled candle-close scanner.

A6 v0.1 deliberately implements the PRODUCT scanner capability:

    on-demand deterministic scan

NOT production scheduling infrastructure.

Why:

A background scheduler/cron/worker introduces:

- deployment topology;
- lifecycle ownership;
- retries;
- distributed dedup;
- monitoring;
- rate limiting;
- publication;
- operational persistence.

Those belong to A7 production-hardening/runtime work.

Therefore A6 must NOT add:

- cron;
- APScheduler;
- Celery;
- Redis;
- Kafka;
- background daemon;
- Next.js cron endpoint;
- Vercel cron config;
- GitHub Actions scanner schedule;
- server startup scheduler;
- scanner publication DB table.

A6 must be designed so A7 can later call the same scanner service from a
scheduler without rewriting scanner logic.

============================================================
4. NO PERSONALIZED WATCHLIST YET
============================================================

"Watchlist" in A6 means:

    the fixed supported VSignal market universe

It does NOT mean:

    user-editable saved watchlist.

Do NOT add:

- Add to Watchlist;
- Remove from Watchlist;
- favorite/star persistence;
- watchlist database;
- watchlist localStorage;
- custom symbol list;
- per-user watchlist.

Real personalized watchlists would require identity/persistence semantics
that are intentionally outside A6.

============================================================
5. FIXED MARKET UNIVERSE
============================================================

A6 scans EXACTLY:

    BTCUSDT
    ETHUSDT
    BNBUSDT
    SOLUSDT

Use one explicit canonical A6 tuple/order:

    BTCUSDT
    ETHUSDT
    BNBUSDT
    SOLUSDT

Do NOT depend on frozenset iteration order.

Validate that every member is supported by:

    app.market_data.symbols

Do NOT accept arbitrary client symbols.

Do NOT accept:

    symbols=...
    markets=...
    universe=...

from the public scanner endpoint.

============================================================
6. TIMEFRAME CONTRACT
============================================================

Public scanner input:

    timeframe

Allowed:

    M15
    H1
    H4

Default frontend selection:

    H1 — Day Trade

Engine endpoint still requires an explicit valid timeframe.

Only ONE timeframe is scanned per request.

Do NOT scan:

    4 symbols × 3 timeframes = 12 analyses

in A6 v0.1.

This keeps:

- network fanout bounded;
- latency understandable;
- UI readable;
- provider pressure controlled.

User may manually switch timeframe and rescan.

============================================================
7. PUBLIC ENGINE ENDPOINT
============================================================

Implement:

    GET /api/v1/scanner?timeframe=H1

Public client controls only:

    timeframe

There is no request body.

There is no user-supplied symbol list.

Invalid timeframe:

    reject BEFORE any provider/network call.

Use the accepted canonical timeframe validator.

============================================================
8. NO AI IN A6
============================================================

Scanner must make ZERO calls to:

- Gemini;
- ExplanationService;
- ChartReviewService;
- chart vision;
- LLM provider factory.

Do NOT create:

    AI Scanner
    AI Ranking
    AI Opportunity Score
    AI Confidence

A6 is deterministic.

============================================================
9. NO RISK / REFERENCE QUOTE IN SCANNER
============================================================

A6 scanner items do NOT need:

- ReferenceQuote;
- reference_entry;
- stop;
- TP1;
- TP2;
- TP3;
- risk distance;
- risk scenario.

The scanner answers:

    market-condition / technical-context questions

not:

    trade-plan questions.

When reusing AnalysisHttpService for scanner acquisition:

    quote_service = None

must be explicit.

Prove scanner performs:

    ZERO Binance last-trade ReferenceQuote calls.

This both preserves scope and prevents unnecessary network fanout.

============================================================
10. REUSE ACCEPTED A3 ANALYSIS
============================================================

Do NOT reimplement:

- candle fetching;
- closed-candle logic;
- EMA;
- RSI;
- ATR;
- ADX;
- Bollinger;
- structure;
- Technical Bias;
- Technical Score;
- Signal Strength.

A6 must reuse:

    AnalysisHttpService

and therefore the accepted chain:

    MarketDataService
        ->
    build_analysis_snapshot()
        ->
    accepted A3 analysis

A6 scanner logic consumes the resulting trusted:

    DecisionSupportAnalysis

and derives scanner presentation facts from it.

============================================================
11. SCANNER DOMAIN PACKAGE
============================================================

Create a new sibling package:

    services/engine/app/scanner/

Suggested:

    __init__.py
    models.py
    engine.py
    errors.py

Keep scanner-condition evaluation pure and deterministic.

Do NOT put scanner domain logic in:

    app/api/scanner.py

Do NOT modify accepted:

    app/analysis/
    app/features/
    app/signals/
    app/risk/
    app/market_data/
    app/reference_quotes/
    app/explanations/
    app/chart_review/
    app/history/
    app/persistence/

============================================================
12. SCANNER VERSION
============================================================

Freeze:

    SCANNER_VERSION = "daily-scanner-v0.1"

Public result must carry the scanner version.

This version describes:

- scanner condition mapping;
- fixed market universe;
- response contract.

It is NOT:
- strategy version;
- predictive-model version;
- probability model.

============================================================
13. A6 CONDITION SET — FREEZE IT
============================================================

A6 v0.1 must NOT invent a new technical-analysis strategy.

Matched conditions are derived ONLY from facts already emitted by accepted
A3 analysis.

Freeze these four scanner conditions:

    TECHNICAL_BIAS_BUY
    TECHNICAL_BIAS_SELL
    BREAKOUT_HIGH20
    BREAKDOWN_LOW20

Rules:

TECHNICAL_BIAS_BUY:
    analysis.technical_analysis.technical_bias == BUY

TECHNICAL_BIAS_SELL:
    analysis.technical_analysis.technical_bias == SELL

BREAKOUT_HIGH20:
    analysis.market_overview.features.breakout_high20 is True

BREAKDOWN_LOW20:
    analysis.market_overview.features.breakdown_low20 is True

Do not create another score.

Do not weight these conditions.

Do not rank them.

============================================================
14. EXPLICITLY DEFER OTHER POTENTIAL CONDITIONS
============================================================

The product specification mentions potential future scanner concepts such
as:

- high-ADX market;
- volatility changes;
- Technical Bias changes;
- watchlist events.

DO NOT implement those heuristically in A6 v0.1.

Reason:

they require new threshold/change-window contracts that do not yet exist.

Specifically DO NOT invent:

    ADX >= 20
    ADX >= 25
    ATR% > X
    volatility percentile
    previous-bias transition rules

merely because they are common trading conventions.

A6 may DISPLAY:

    ADX14
    RSI14

as context.

But they are NOT scanner-match conditions in v0.1.

Future scanner versions may add new conditions through an explicit reviewed
contract.

============================================================
15. QUALIFICATION SEMANTICS
============================================================

For each AVAILABLE market item:

    qualifies = matched_conditions is non-empty

This is purely:

    "at least one A6 transparent condition matched"

It does NOT mean:

- good trade;
- profitable opportunity;
- high confidence;
- recommendation.

An item with:

    Technical Bias = NO_TRADE

may still qualify if:

    BREAKOUT_HIGH20
or:
    BREAKDOWN_LOW20

is true.

Do not infer a trade direction from breakout alone.

============================================================
16. RETURN ALL FOUR MARKETS
============================================================

Do NOT return only qualifying markets.

Return an item for ALL FOUR canonical symbols.

Why:

- user can see what was actually scanned;
- NO_TRADE is not silently hidden;
- unavailable data is visible;
- scanner does not cherry-pick directional outcomes.

UI may visually distinguish:

    Memenuhi kondisi
    Tidak ada kondisi scanner v0.1
    Data tidak tersedia

but every market remains represented.

============================================================
17. SCANNER ITEM CONTRACT
============================================================

Create strict Pydantic models.

Suggested:

ScannerItemStatus:

    AVAILABLE
    UNAVAILABLE

ScannerCondition:

    TECHNICAL_BIAS_BUY
    TECHNICAL_BIAS_SELL
    BREAKOUT_HIGH20
    BREAKDOWN_LOW20

ScannerItem:

    symbol
    timeframe
    status

    market_data_as_of | null
    market_data_provider | null

    latest_closed_candle_open_time | null
    latest_closed_candle_close_time | null
    latest_closed_candle_close | null

    technical_bias | null
    technical_score | null
    signal_strength | null

    rsi14 | null
    adx14 | null
    breakout_high20 | null
    breakdown_low20 | null

    quality_notes

    matched_conditions
    qualifies

    feature_version | null
    strategy_version | null

    unavailable_reason | null

Do NOT expose:

- confidence;
- probability;
- reference_entry;
- stop;
- targets;
- AI output.

Decimal price remains:

    string

through the public JSON contract.

============================================================
18. SCANNER RESPONSE CONTRACT
============================================================

Suggested:

DailyScannerResult:

    contract_version = "daily-scanner-v0.1"
    scanner_version = "daily-scanner-v0.1"

    timeframe

    scan_reference_time

    universe

    total_markets
    available_markets
    unavailable_markets
    qualifying_markets

    items

Invariants:

    total_markets == 4

    available_markets + unavailable_markets == 4

    qualifying_markets ==
        count(item.status == AVAILABLE and item.qualifies)

    item order ==
        BTCUSDT
        ETHUSDT
        BNBUSDT
        SOLUSDT

============================================================
19. ONE SCAN REFERENCE TIME
============================================================

Every symbol in one scanner response must be evaluated against ONE:

    scan_reference_time

Call the injected server clock ONCE per scan.

Do NOT independently call wall-clock time for each symbol.

Construct/reuse AnalysisHttpService with a fixed clock returning the same
scan reference time.

This prevents:

    BTC evaluated at T1
    ETH at T2
    BNB at T3
    SOL at T4

from being presented as one supposedly coherent scanner snapshot.

============================================================
20. NETWORK EXECUTION MODEL
============================================================

A6 scans only four symbols.

Use a simple, bounded implementation.

Preferred:

    sequential market analysis
    inside one worker thread

Do NOT introduce:

- async fanout;
- Promise.all-style uncontrolled network burst;
- ThreadPoolExecutor per symbol;
- custom concurrency pool;
- new provider client per symbol.

Rationale:

four sequential candle calls are sufficient for v0.1 and minimize provider
pressure/complexity.

A7 can measure and optimize production latency later if needed.

============================================================
21. FASTAPI EVENT-LOOP SAFETY
============================================================

Market-data acquisition is synchronous.

Scanner route must be:

    async def

but the whole synchronous scan operation must execute through:

    starlette.concurrency.run_in_threadpool

Do NOT perform four synchronous Binance acquisitions directly on the event
loop.

Add a structural/concurrency test similar in spirit to the accepted A5
D101 event-loop protection.

============================================================
22. PARTIAL FAILURE — NON-NEGOTIABLE
============================================================

One market failure must NOT destroy the entire scan.

Example:

    BTC AVAILABLE
    ETH AVAILABLE
    BNB provider failure
    SOL AVAILABLE

Expected:

    HTTP 200
    BNB status = UNAVAILABLE
    other three remain visible

Use fixed allowlisted unavailable reasons.

Suggested:

    MARKET_DATA_UNAVAILABLE
    INSUFFICIENT_HISTORY
    INVALID_MARKET_DATA
    SCANNER_ITEM_ERROR

Do NOT expose:

- raw exception;
- Binance body;
- URL;
- stack trace.

Do not use:

    str(unexpected_exception)

as public scanner reason text.

============================================================
23. FULL FAILURE
============================================================

If all four symbols fail during a valid scan request:

still return:

    HTTP 200
    available_markets = 0
    unavailable_markets = 4

with every item:

    status = UNAVAILABLE

This is a valid scanner result describing current data unavailability.

Do not fabricate market values.

Only failures that prevent constructing/executing the scanner service itself
may return a safe endpoint-level 5xx.

============================================================
24. NO SCANNER PERSISTENCE
============================================================

A6 must NOT create:

- scanner table;
- scan_runs table;
- watchlist table;
- scanner Alembic migration;
- scanner event persistence;
- scanner history artifact.

No PostgreSQL dependency.

No DATABASE_URL dependency.

Scanner must work even if the A5 History database is unavailable.

============================================================
25. DO NOT MODIFY A5 HISTORY
============================================================

Do NOT add:

    SCANNER

to A5:

    HistoryArtifactType

Do NOT modify:

    history_entries
    history_note_revisions
    0003_a5_history_journal.py
    capture token format
    History signing
    History session cookie

A5 is accepted and closed.

If a future requirement wants scanner snapshot persistence, that is a
separate reviewed contract.

============================================================
26. NO SCANNER SAVE BUTTON
============================================================

The `/scanner` UI does NOT offer:

    Simpan ke Riwayat

for scanner results.

Reason:

A5 currently accepts only exact:

    ANALYSIS
    EXPLANATION
    CHART_REVIEW

artifacts.

Do not quietly extend that accepted contract in A6.

============================================================
27. NO AUTOMATIC ANALYSIS DRILL-DOWN RECOMPUTATION
============================================================

Do not hide a per-card automatic call to:

    /analysis

after the scanner returns.

The scanner response already contains its accepted scanner summary.

Do not trigger four additional Analysis requests from the browser.

No N+1 browser network pattern.

============================================================
28. ENGINE API DEPENDENCIES
============================================================

Reuse the existing market-data service dependency.

Create scanner-specific orchestration under something like:

    app/api/scanner_service.py
    app/api/scanner.py

Do NOT edit:

    app/api/market_data.py

Do NOT call the public Analysis HTTP endpoint from inside FastAPI.

Reuse:

    AnalysisHttpService

as Python service composition.

============================================================
29. PACKAGE INSTALLABILITY
============================================================

`pyproject.toml` uses an explicit package list.

Add only:

    app.scanner

Do not use A6 to perform an unrelated package-list cleanup.

Do not change unrelated packages merely because older product packages may
have historical packaging quirks.

============================================================
30. NO NEW MIGRATION / GUARD REFINEMENT
============================================================

A6 requires NO database migration.

Therefore:

do NOT modify the six historical research guard definitions.

do NOT modify historical baseline SHAs.

do NOT modify:

    alembic/
    app/persistence/

Run the existing historical-guard tests unchanged.

A6's new sibling:

    app/scanner/

must coexist without weakening frozen historical protection.

============================================================
31. SAME-ORIGIN NEXT BFF
============================================================

Create:

    GET /api/scanner?timeframe=H1

Browser:

    /scanner
        ->
    same-origin Next BFF
        ->
    FastAPI /api/v1/scanner

Browser must never receive/use:

    VSIGNAL_ENGINE_BASE_URL

Do not call FastAPI directly from client code.

============================================================
32. BFF VALIDATION
============================================================

The scanner BFF forwards ONLY:

    timeframe

Validate against:

    M15
    H1
    H4

Ignore/reject arbitrary spoof parameters such as:

    symbols
    confidence
    min_score
    min_adx
    prediction
    strategy
    sort
    provider
    current_price

Prefer explicit validation rather than generic query forwarding.

============================================================
33. BFF CACHE POLICY
============================================================

Scanner is current market data.

Use:

    cache: "no-store"

Upstream.

Return:

    Cache-Control: no-store

to browser.

Do not introduce scanner caching in A6.

A7 can define production cache/freshness policy after measurement.

============================================================
34. BFF TRANSPORT DEADLINE
============================================================

Reuse accepted D97:

    callEngine()

Do NOT create another fetch helper.

Add:

    SCANNER_BFF_TIMEOUT_MS = 60_000

Reason:

the scanner performs four sequential authoritative market acquisitions.

This is:

    frontend transport safety ceiling

NOT:

- SLO;
- latency guarantee;
- provider retry policy.

It must cover:

    fetch + full response-body consumption

using the already accepted D97 lifecycle.

============================================================
35. RUNTIME RESPONSE VALIDATION
============================================================

Add strict Zod scanner contracts.

Do NOT rely on TypeScript interfaces alone.

Schema must validate:

- exact version;
- supported timeframe;
- exact item status;
- scanner condition enum;
- supported symbols;
- Decimal price as string;
- counts;
- timestamps;
- unavailable nullable fields.

Use:

    .strict()

where consistent with A4/A5 network contracts.

============================================================
36. FRONTEND ROUTE
============================================================

Create:

    /scanner

Page title:

    Daily Market Scanner

Supporting Bahasa Indonesia copy may use:

    Scanner Pasar Harian

But keep the product term:

    Daily Market Scanner / Watchlist

visible somewhere for consistency.

============================================================
37. SCANNER NAVIGATION
============================================================

Current navigation has:

    Scanner — Segera hadir

Activate it.

Final nav:

    Analisis
    Review Chart
    Riwayat
    Scanner

Desktop and mobile.

Do NOT add another nav page.

Do NOT restructure the entire AppShell.

============================================================
38. SCANNER PAGE CONTROL
============================================================

Controls:

Timeframe:

    M15 — Scalping
    H1 — Day Trade
    H4 — Swing

Primary action:

    Jalankan Scanner

Loading:

    Memindai pasar...

Default:

    H1

IMPORTANT:

No scan on initial page mount.

The user explicitly presses:

    Jalankan Scanner

No automatic polling.

No automatic refresh timer.

============================================================
39. WHY NO AUTO POLLING
============================================================

A6 does not own:

- refresh policy;
- background scheduling;
- rate limiting;
- production provider quota.

Therefore no:

    setInterval
    polling loop
    auto-refresh every minute

in A6.

Manual refresh only.

============================================================
40. SCANNER DISCLOSURE — MANDATORY
============================================================

Render this existing required disclosure on the scanner result view:

    Daftar ini menampilkan kondisi pasar yang memenuhi kriteria teknikal
    tertentu, bukan sinyal yang tervalidasi atau rekomendasi keuntungan.

It must be visible.

Not tooltip-only.

Not first-use modal-only.

============================================================
41. RESULT SUMMARY
============================================================

Show:

    Dipindai
    Data tersedia
    Memenuhi kondisi
    Data tidak tersedia

Example:

    4 pasar dipindai
    3 tersedia
    2 memenuhi kondisi
    1 tidak tersedia

Never show:

    win rate
    confidence
    success probability
    best trade

============================================================
42. MARKET CARD
============================================================

Every canonical market gets one card.

Show, when AVAILABLE:

    symbol
    timeframe
    Harga Penutupan Terakhir
    market_data_as_of
    Technical Bias
    Technical Score
    Signal Strength
    RSI14
    ADX14
    breakout/breakdown state
    matched conditions
    Quality Notes

Do NOT show:

    Confidence
    AI score
    Entry
    SL
    TP
    Risk Scenario

A6 deliberately does not acquire a ReferenceQuote.

============================================================
43. MATCHED-CONDITION COPY
============================================================

Centralize scanner-condition user copy.

Suggested:

TECHNICAL_BIAS_BUY:
    Technical Bias: BUY

TECHNICAL_BIAS_SELL:
    Technical Bias: SELL

BREAKOUT_HIGH20:
    Breakout struktur 20-bar terdeteksi

BREAKDOWN_LOW20:
    Breakdown struktur 20-bar terdeteksi

Do not say:

    Strong Buy
    Best Opportunity
    High Confidence
    Profitable Signal

============================================================
44. NO CONDITION STATE
============================================================

An AVAILABLE market with:

    matched_conditions = []

must still render.

Safe copy:

    Tidak ada kondisi scanner v0.1 yang terdeteksi pada snapshot ini.

Do NOT call this:

    bad market
    low probability
    avoid trade

============================================================
45. UNAVAILABLE ITEM STATE
============================================================

When one item is UNAVAILABLE:

render that card in place.

Example:

    Data pasar belum tersedia untuk snapshot scanner ini.

Do not remove the symbol from the list.

Do not display stale values from a previous scan.

Do not retry automatically.

============================================================
46. CANONICAL ORDER — NO RANKING
============================================================

Render in canonical order:

    BTCUSDT
    ETHUSDT
    BNBUSDT
    SOLUSDT

Do NOT sort by:

- Signal Strength;
- Technical Score;
- BUY first;
- number of matched conditions.

Why:

such sorting can visually imply a recommendation/ranking.

Client-side visual filters may hide items temporarily, but canonical
response/order remains unchanged.

============================================================
47. OPTIONAL CLIENT-SIDE FILTERS
============================================================

If useful, allow purely client-side display filters:

    Semua
    Memenuhi kondisi
    BUY
    SELL
    NO_TRADE
    Tidak tersedia

These must NOT trigger another backend scan.

Changing the TIMEFRAME does invalidate the result and requires a new manual
scan.

Do NOT persist scanner filters.

============================================================
48. SCANNER REQUEST RACE SAFETY
============================================================

Mandatory.

Scenario:

1. user scans H1;
2. before response arrives, switches to H4;
3. runs H4 scan;
4. old H1 response arrives later.

Old H1 result must NEVER overwrite H4.

Use:

    AbortController
    +
    monotonic request ID

consistent with A4.

Changing timeframe:

- abort/discard old request;
- clear incompatible result;
- no stale cards remain.

AbortError is not shown as a product error.

============================================================
49. MANUAL REFRESH
============================================================

After a successful result:

button may become:

    Pindai Ulang

A rescan:

- replaces the entire old scanner snapshot only after the new request
  succeeds, or uses a clearly-defined loading behavior;
- never merges old and new market items;
- has one response/reference timestamp.

No partial merge between two scan generations.

============================================================
50. SERVER RESULT CONSISTENCY
============================================================

One scanner response is one coherent snapshot generation.

Never combine:

    BTC from scan A
    ETH from scan B

into one response.

All summary counts must derive from the same result instance.

============================================================
51. ERROR UX
============================================================

Endpoint-level/BFF failure:

    Scanner sedang tidak tersedia. Coba lagi.

Invalid timeframe:

    Timeframe tidak didukung.

Partial item failure:

handled INSIDE the scanner result cards,
not as page-wide failure.

No raw backend exception.

Manual:

    Coba Lagi

No auto retry.

============================================================
52. ACCESSIBILITY
============================================================

Preserve A4/A5 baseline:

- one h1;
- labeled timeframe control;
- 44px control targets;
- keyboard-accessible button;
- visible focus;
- aria-busy while scan is running;
- aria-live for result/error status;
- color not sole Technical Bias carrier;
- condition tags have readable text;
- unavailable cards are understandable without color;
- reduced motion respected.

============================================================
53. RESPONSIVE
============================================================

Audit:

    320
    375
    768
    1024
    1440

Mobile:

- single-column cards;
- no horizontal overflow;
- controls usable by thumb;
- long condition/Quality Note text wraps.

Desktop:

- responsive grid is allowed;
- preserve canonical reading order.

============================================================
54. NO HISTORY COUPLING
============================================================

Opening `/scanner` must make ZERO requests to:

    /api/history

unless some unrelated AppShell behavior already legitimately does so
(which it should not).

Scanner must not require:

    vsignal_history_session

Scanner works in a fresh browser with no A5 cookie.

============================================================
55. NO DATABASE COUPLING
============================================================

Engine scanner tests must prove:

with:

    DATABASE_URL absent

scanner behavior is unaffected.

No import from:

    app.history.repository
    app.persistence repository/service

in scanner domain/API service.

============================================================
56. NO AI COUPLING
============================================================

Tests must prove scanner endpoint never constructs:

    GeminiExplanationProvider
    GeminiChartVisionProvider

and browser `/scanner` does not call:

    /api/explanations
    /api/chart-review

============================================================
57. NO REFERENCE QUOTE COUPLING
============================================================

Tests must prove:

    ReferenceQuoteService.fetch_reference_quote

is never called by scanner.

Public scanner item contains no:

    reference_entry

or risk fields.

============================================================
58. DOMAIN UNIT TESTS
============================================================

Add focused `tests/scanner/`.

At minimum prove:

- BUY -> TECHNICAL_BIAS_BUY;
- SELL -> TECHNICAL_BIAS_SELL;
- NO_TRADE adds no direction condition;
- breakout true -> BREAKOUT_HIGH20;
- breakdown true -> BREAKDOWN_LOW20;
- multiple conditions preserved in deterministic order;
- no condition -> qualifies false;
- any condition -> qualifies true;
- RSI/ADX do NOT create conditions;
- Signal Strength does NOT create conditions;
- no confidence/probability field exists;
- public Decimal close stays string-serialized through API model;
- scanner version exact.

============================================================
59. SCANNER SERVICE TESTS
============================================================

Offline.

Prove:

- exactly four symbols scanned;
- canonical order exact;
- one requested timeframe used for all four;
- server clock called once;
- all child analyses use same scan_reference_time;
- quote service absent;
- one market failure does not destroy others;
- all-four failure still returns valid result;
- safe unavailable reason mapping;
- unexpected exception is sanitized;
- summary counts correct;
- no DB dependency;
- no AI dependency.

============================================================
60. HTTP API TESTS
============================================================

Create offline scanner API tests.

Prove:

- valid H1 request -> HTTP 200;
- valid M15/H4;
- invalid timeframe rejected before network;
- only timeframe is client input;
- no symbols-list parameter controls universe;
- exact response_model contract;
- item order stable;
- partial unavailable -> still 200;
- all unavailable -> still 200;
- no raw exception leak;
- `run_in_threadpool` boundary used;
- slow/blocking scanner operation does not block an unrelated FastAPI
  request/event loop.

No live Binance.

============================================================
61. A3 REGRESSION
============================================================

A6 must not modify A3 Analysis behavior.

Existing:

    GET /api/v1/analysis/{symbol}

body/status contract unchanged.

Scanner does NOT add capture headers or History behavior to A3.

Do not change accepted A3 tests except where adding scanner-specific
non-regression assertions is necessary.

============================================================
62. FRONTEND BFF TESTS
============================================================

Offline mocked engine fetch.

Prove:

- only timeframe forwarded;
- valid M15/H1/H4;
- unsupported timeframe rejected before upstream;
- spoof params not forwarded;
- cache no-store;
- Cache-Control no-store;
- response Zod validation;
- malformed upstream success -> sanitized 502;
- malformed error -> sanitized upstream error;
- network failure safe;
- engine URL never leaks;
- SCANNER_BFF_TIMEOUT_MS used;
- D97 full body-consumption deadline remains intact.

============================================================
63. FRONTEND WORKFLOW TESTS
============================================================

Vitest.

Prove:

- no scan on initial mount;
- manual button triggers exactly one scanner request;
- loading state;
- success;
- summary counts;
- all four cards render;
- canonical order;
- BUY/SELL/NO_TRADE text semantics;
- conditions render;
- no-condition state;
- partial unavailable state;
- page-level error;
- manual retry;
- timeframe change clears old result;
- stale request cannot overwrite newer request;
- no auto polling;
- disclosure always visible with results;
- no Confidence / Win Probability / Profitable Signal copy.

============================================================
64. COPY REGRESSION
============================================================

Add scanner-specific copy regression.

Forbidden affirmative scanner UI labels:

    Signal Harian
    Signal Feed
    Profitable Signal
    High Confidence
    Confidence
    Win Probability
    Probability of Profit
    Best Trade
    Guaranteed

Negative disclosure usage such as:

    "bukan sinyal yang tervalidasi"

is explicitly allowed.

Do not implement a naive literal word ban that rejects the required
disclosure.

============================================================
65. PLAYWRIGHT E2E
============================================================

All network mocked.

No live FastAPI/Binance/Gemini.

Add:

Scenario 1 — basic scanner:
- navigate /scanner;
- assert zero scanner request before click;
- H1 selected;
- click Jalankan Scanner;
- four canonical markets render;
- disclosure visible.

Scenario 2 — conditions:
- BTC BUY + breakout;
- ETH SELL;
- BNB NO_TRADE no condition;
- SOL breakout with NO_TRADE;
- correct condition tags and semantics visible;
- no recommendation copy.

Scenario 3 — partial unavailable:
- one scanner item unavailable;
- other markets still render;
- no page-wide failure.

Scenario 4 — race:
- delayed H1;
- H4 request completes first;
- H1 cannot replace H4 result.

Scenario 5 — mobile:
- 320/375;
- Scanner nav accessible;
- no horizontal overflow;
- cards readable.

Scenario 6 — network-boundary:
on /scanner fail test if browser calls:

    /api/analysis/**
    /api/explanations/**
    /api/chart-review/**
    /api/history/**

Only:

    /api/scanner

is allowed for scanner data.

============================================================
66. PLAYWRIGHT ISOLATION
============================================================

Preserve:

    reuseExistingServer: false

Do not change the accepted D96/D97 test isolation.

Keep VSignal identity assertion.

Do not use Claude Browser-pane preview as acceptance evidence.

============================================================
67. APP SHELL
============================================================

Change only what is required to activate Scanner.

Before:

    Scanner — Segera hadir

After:

    Scanner

linked to:

    /scanner

Do not redesign the rest of AppShell.

============================================================
68. CSS / DESIGN
============================================================

Reuse A4 design tokens/components.

Do not add:

- Tailwind;
- UI framework;
- chart library;
- animation package.

Scanner should visually belong to the existing VSignal frontend.

No neon/AI visual redesign.

============================================================
69. PERFORMANCE / NETWORK BUDGET
============================================================

One scanner request performs at most:

    4 market-data analysis acquisitions

for:

    4 symbols × 1 timeframe.

Expected scanner ReferenceQuote calls:

    0

Expected Gemini calls:

    0

Expected History DB calls:

    0

Expected browser analysis-detail calls:

    0

Add structural tests where useful.

============================================================
70. NO LIVE PROVIDER SMOKE
============================================================

A6 does not require additional live Binance evidence.

Do NOT make a live Binance request during A6 implementation/testing.

A3 already established the concrete provider boundary.

Do NOT make Gemini requests.

Every A6 test must stay offline.

============================================================
71. HISTORICAL RESEARCH BOUNDARY
============================================================

Do NOT use:

- R2B model output;
- model directional margin;
- probability;
- calibration;
- research ADX bins;
- backtest results

as scanner conditions.

Especially:

do NOT reuse ADX thresholds from research diagnostics just because they
already exist somewhere in `research/`.

A6 conditions come only from the frozen accepted production Analysis facts
defined in this prompt.

No research code import into `app/scanner`.

============================================================
72. FROZEN PRODUCTION SCOPE
============================================================

Zero intentional changes under:

    services/engine/app/analysis/
    services/engine/app/features/
    services/engine/app/signals/
    services/engine/app/risk/
    services/engine/app/market_data/
    services/engine/app/reference_quotes/
    services/engine/app/explanations/
    services/engine/app/chart_review/
    services/engine/app/history/
    services/engine/app/persistence/

Zero changes under:

    services/engine/alembic/
    services/engine/research/

Expected engine executable additions/changes:

    services/engine/app/scanner/
    services/engine/app/api/scanner.py
    services/engine/app/api/scanner_service.py
    services/engine/app/main.py
    services/engine/pyproject.toml

plus scanner tests.

============================================================
73. HISTORICAL GUARDS
============================================================

Do NOT refine historical guard scope for A6 unless the current accepted
guards unexpectedly block ONLY the legitimate new scanner sibling/API files.

First prove whether any guard change is actually required.

Expected:

    no guard change required.

Run:

    tests/test_historical_guard_scope.py

unchanged.

If a guard unexpectedly fails, STOP and report the exact conflict rather
than broadly loosening frozen paths.

============================================================
74. FRONTEND EXPECTED SCOPE
============================================================

Expected:

    apps/web/app/scanner/page.tsx
    apps/web/app/api/scanner/route.ts
    apps/web/components/scanner/*
    apps/web/lib/contracts/scanner.ts
    apps/web/lib/api/client.ts
    apps/web/lib/server/engineFetch.ts
    apps/web/components/app-shell/AppShell.tsx
    scanner tests
    CSS only where required

Do not rewrite unrelated Analysis/History/Chart pages.

============================================================
75. DOCUMENTATION
============================================================

Create:

    docs/A6_DAILY_SCANNER.md

Create:

    reviews/OPTION_A_A6_REVIEW_CHECKLIST.md

Save this exact implementation prompt as:

    prompts/OPTION_A_A6_DAILY_SCANNER_PROMPT.md

Update:

    CURRENT_PHASE.md
    README.md
    docs/ROADMAP.md
    docs/DECISIONS.md
    docs/PRODUCT_DECISION_SUPPORT_SPEC.md
    docs/PRODUCT_UX_CONTENT_GUIDE.md
    docs/PRODUCT_ARCHITECTURE.md
    docs/TESTING_STRATEGY.md

Only update historical PRD wording if necessary to clearly distinguish:

    historical Phase14 scheduler concept
    versus
    A6 v0.1 on-demand scanner.

Do not rewrite unrelated accepted history.

============================================================
76. DECISION
============================================================

Add:

    D103 — A6 Daily Market Scanner / Watchlist implementation

D103 must record:

- on-demand scanner design;
- explicit no-scheduler boundary;
- fixed four-symbol universe;
- one timeframe per scan;
- exact v0.1 condition enum;
- no new ADX/volatility thresholds;
- no risk/ReferenceQuote use;
- no AI;
- no DB;
- no A5 artifact/schema modification;
- all four markets returned;
- partial failure model;
- single scan reference time;
- sequential bounded acquisition;
- event-loop offload;
- same-origin BFF;
- manual scanner UI;
- no auto polling;
- safety disclosure;
- offline test evidence;
- no live Binance/Gemini;
- A6 = REVIEW_PENDING.

Do NOT mark A6 accepted.

============================================================
77. A6 NON-CLAIMS
============================================================

A6 implementation does NOT prove:

- profitable signals;
- scanner predictive edge;
- probability/confidence;
- real-time streaming;
- automatic candle-close scheduling;
- push notifications;
- personalized watchlists;
- cross-device preferences;
- scanner persistence;
- production provider quotas;
- production latency SLO;
- production scheduler reliability.

Document this explicitly.

============================================================
78. LOCAL ENGINE VALIDATION
============================================================

From:

    services/engine

Run:

    ./.venv/bin/ruff check .
    ./.venv/bin/pytest -q tests/scanner
    ./.venv/bin/pytest -q tests/api
    ./.venv/bin/pytest -q tests/test_historical_guard_scope.py
    ./.venv/bin/pytest -q

Use the repository's equivalent venv command only if the exact local venv
path genuinely differs.

No live provider request.

============================================================
79. LOCAL WEB VALIDATION
============================================================

From:

    apps/web

Run:

    pnpm lint
    pnpm typecheck
    pnpm test:run
    pnpm build
    pnpm test:e2e

All scanner E2E network must be mocked.

============================================================
80. SELF-REVIEW BEFORE COMMIT
============================================================

Mechanically prove:

A. scanner accepts only timeframe;

B. scanner always uses exactly four canonical symbols;

C. one scan uses one fixed scan_reference_time;

D. scanner never uses ReferenceQuote;

E. scanner never calls Gemini;

F. scanner never reads/writes History DB;

G. scanner never changes A5 artifact types/schema;

H. no new Alembic migration exists;

I. no arbitrary ADX/volatility threshold was invented;

J. scanner conditions are exactly the four frozen v0.1 conditions;

K. one failed market does not destroy other markets;

L. all-four unavailable remains a valid safe scanner response;

M. synchronous market-data work is off the async event loop;

N. browser makes no scan before explicit click;

O. browser scanner flow uses only /api/scanner;

P. stale H1 response cannot replace H4;

Q. no scanner auto polling exists;

R. no scanner ranking by Signal Strength/Technical Score exists;

S. required disclosure is visible;

T. no fake "Signal Feed"/"High Confidence"/profit claim exists;

U. historical guards remain green without loosening;

V. accepted A3/A4/A5 executable contracts remain unchanged.

Fix any failure in THIS SAME task before commit.

============================================================
81. GIT
============================================================

Prefer ONE implementation + self-hardening commit directly on:

    1d1070b785497506847c6d4a7e098261dfe02bb5

Preferred message:

    feat: add deterministic daily market scanner

Push:

    origin/main

Do not create a chain of avoidable fix commits.

============================================================
82. FULL CI
============================================================

Wait for normal GitHub Actions.

Required:

    engine = success
    web = success

No acceptance if CI is red.

============================================================
83. FINAL REPORT
============================================================

Return:

# VSignal A6 Daily Market Scanner / Watchlist Report

Status:
PASS / FAIL

Git:
- exact SHA
- parent SHA
- commit message
- changed files
- push result
- working tree

Scope:
- exact A6-owned files
- proof A3 domain unchanged
- proof A5 unchanged
- proof no migration
- proof research unchanged
- proof A7 not started

Scanner domain:
- scanner version
- fixed universe
- timeframe contract
- exact condition enum
- qualification semantics
- canonical order
- no ranking
- no new ADX/volatility threshold

Scanner orchestration:
- one scan reference time
- AnalysisHttpService reuse
- quote_service=None
- sequential acquisition
- event-loop offload
- partial failure behavior
- all-unavailable behavior

HTTP:
- endpoint
- input trust boundary
- response model
- safe error model
- no provider diagnostic leak

BFF:
- same-origin route
- timeframe validation
- no-store
- Zod
- 60s D97 lifecycle timeout
- spoof-query behavior
- sanitized upstream failures

Frontend:
- /scanner
- Scanner nav activation
- no initial request
- manual scan
- summary
- all four cards
- condition copy
- unavailable state
- disclosure
- race protection
- responsive/accessibility

Network:
- max market acquisitions per scan
- ReferenceQuote calls = 0
- Gemini calls = 0
- History DB calls = 0
- no live Binance test
- no live Gemini test

Tests:
- scanner domain test count
- scanner API/service count
- historical guard count
- total engine pytest
- web Vitest
- Playwright
- lint
- typecheck
- build

CI:
- exact run ID
- exact head SHA
- engine result
- web result

Phase:

A0 = DONE / ACCEPTED
A1 = DONE / ACCEPTED
A2 = DONE / ACCEPTED
A3 = DONE / ACCEPTED
A4 = DONE / ACCEPTED
A5 = DONE / ACCEPTED
A6 = REVIEW_PENDING
A7 = LOCKED / FUTURE

Research status unchanged.

End exactly:

A6 implementation and pre-review hardening are complete and ready for
external review. The scanner reuses accepted deterministic Analysis facts,
scans only the fixed four-market universe at one user-selected timeframe,
adds no predictive/ranking semantics, performs no AI/ReferenceQuote/History
work, and deliberately leaves scheduling, personalized watchlists, and
production operations to A7; A6 remains REVIEW_PENDING.
