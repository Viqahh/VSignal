# A3A Decision-Support Analysis Orchestration Core (`decision-support-analysis-v0.1`)

**Status: A3 — DONE / ACCEPTED (D93). A3A — DONE / ACCEPTED (D85, this
document). A3B — DONE / ACCEPTED (D93). A3B1 — DONE / ACCEPTED (D88, see
"A3B1 — Deterministic Analysis HTTP Boundary" below). A3B2 — DONE /
ACCEPTED (D91, see `docs/A3B2_REFERENCE_QUOTE.md`). A3B3 — DONE /
ACCEPTED (D93, see `docs/A3B3_AI_HTTP_ORCHESTRATION.md`). A4 — Full
Product Frontend — UNLOCKED / NEXT.**
A3A builds the trusted server-side analysis object; A3B1 exposes it
through `GET /api/v1/analysis/{symbol}?timeframe=...` — the first public
FastAPI endpoint in this slice; A3B2 gives that same endpoint a real,
server-owned, authoritative `ReferenceQuote` (a fresh Binance Spot
last-trade observation) when one is available, degrading Risk Scenario
safely to A3B1's original `UNAVAILABLE_NO_REFERENCE_ENTRY` behavior when
it is not; A3B3 adds two further public routes,
`POST /api/v1/explanations/{symbol}` and
`POST /api/v1/chart-review/{symbol}`, orchestrating the already-accepted
A1 Structured AI Explanation and A2 Chart Review over that same
server-owned deterministic analysis — no AI/provider/upload failure can
ever replace or mutate the authoritative deterministic result, and
`GET /api/v1/analysis/{symbol}` itself remains completely AI-free.
External review accepted A3A after the D83 implementation and the D84
external-review hardening pass (D85), accepted A3B1 after the D86
implementation and the D87 historical-guard compatibility fix (D88),
accepted A3B2 after the D89 implementation, D90 external-review
hardening (symbol-integrity boundary, sanitized provider errors), and
one controlled live-provider smoke (D91), and accepted A3B3 (D93) after
the D92 implementation — no additional live provider smoke was
necessary, since A1B/A2B/A3B2's concrete providers were already
separately accepted on controlled real-provider evidence and A3B3
validates HTTP orchestration fully offline. Accepting A3B3 completes
A3B (all three slices accepted) and, with A3A already accepted,
completes A3 as a whole — see "External-review hardening (D84)" and
"A3B1 — Deterministic Analysis HTTP Boundary (D86)" below, and
`docs/DECISIONS.md` D85/D88/D89/D90/D91/D92/D93 for what each does and
does not prove.

```text
A0   = DONE / ACCEPTED
A1   = DONE / ACCEPTED   (A1A + A1B)
A2   = DONE / ACCEPTED   (A2A + A2B)
A3   = DONE / ACCEPTED   (D93)
A3A  = DONE / ACCEPTED   (D85, this document)
A3B  = DONE / ACCEPTED   (D93)
A3B1 = DONE / ACCEPTED   (D88, this document)
A3B2 = DONE / ACCEPTED   (D91, docs/A3B2_REFERENCE_QUOTE.md)
A3B3 = DONE / ACCEPTED   (D93, docs/A3B3_AI_HTTP_ORCHESTRATION.md)
A4   = UNLOCKED / NEXT
A5+  = LOCKED / FUTURE
```

See `docs/A3B2_REFERENCE_QUOTE.md`/`docs/A3B3_AI_HTTP_ORCHESTRATION.md`
for the full A3B2/A3B3 design and test coverage; this document's own
A3A/A3B1 content below is otherwise unchanged by either.

## Purpose

A3A composes the already-accepted, unmodified production engines:

```text
market_data Candle
    -> app.features.calculate_features()
    -> app.signals.evaluate_signal()
    -> optional app.risk.evaluate_risk()
    -> server-owned A1 AnalysisContext
    -> server-owned A2 ChartReviewContext
```

into one deterministic `DecisionSupportAnalysis` — the **Decision-Support
Analysis Snapshot**. This snapshot is **not** a predictive model, a
confidence/probability result, personalized investment advice, or a
client-authored authoritative payload. It matches the endpoint shape
`docs/PRODUCT_ARCHITECTURE.md` §7 already proposed for `GET
/api/v1/analysis/{symbol}` (Market Overview + Technical Analysis + an
optional/statused Risk Scenario) — A3A is the internal object that
endpoint will serve, once A3B implements it.

## Package layout

```text
services/engine/app/analysis/
  __init__.py   # public re-exports
  errors.py     # stable AnalysisError subclasses
  models.py     # ReferenceQuote, DecisionSupportAnalysis and its parts
  service.py    # build_analysis_snapshot(), AnalysisBuildResult
```

Tests: `services/engine/tests/analysis/`. No A3A orchestration logic lives
in `app/api/`, `app/features/`, `app/signals/`, `app/risk/`,
`app/explanations/`, or `app/chart_review/` — those packages are all
byte-for-byte unchanged by this task.

## Trust boundary

A3A consumes **trusted internal domain objects only**. There is no
Pydantic HTTP/request DTO anywhere in this package that lets a client
submit price, candles, features, indicator values, technical score,
signal strength, risk levels, market-data timestamps, provider metadata,
or feature/strategy/risk versions and have those become authoritative —
A3A has no HTTP parser at all.

The frozen future pattern A3B must follow:

```text
public symbol/timeframe
    -> server loads authoritative candles (a future A3B data-source adapter)
    -> A3A builds analysis (this package)
```

Never:

```text
client submits previously-returned analysis JSON
    -> server trusts it
```

## Trusted analysis input

`build_analysis_snapshot()` receives:

- a non-empty ordered sequence of trusted, normalized, **closed** `Candle`
  objects (one canonical symbol/timeframe, satisfying the existing
  `app.features`/`app.market_data` contracts — never silently normalized);
- an optional trusted `ReferenceQuote`.

No network access occurs in A3A. It does not accept raw Binance arrays and
does not accept a current price from a user — a future A3B data-source
adapter is responsible for fetching candles/reference quotes from an
authoritative feed. `symbol`, `timeframe`, the latest closed candle, and
`market_data_as_of` are all **derived from the trusted candles themselves**
(the final/latest candle in the sequence is the analysis candle;
`market_data_as_of = latest_candle.fetched_at`) — never supplied as
separate, independently-trusted parameters that could disagree with the
candles.

## `ReferenceQuote`

A small, frozen, provider-neutral model (`app/analysis/models.py`) for a
trusted server-side quote:

```python
@dataclass(frozen=True)
class ReferenceQuote:
    symbol: str
    price: Decimal
    source: str
    as_of: datetime
```

Validated at construction (`InvalidReferenceQuoteError` on failure): price
must be a finite `Decimal` strictly `> 0`; `symbol` must be exactly one of
the canonical `SUPPORTED_SYMBOLS` (never case-normalized); `as_of` must be
a timezone-aware, exact UTC (`+00:00`) datetime. There is no
"authoritative" flag a caller can set — trustworthiness comes entirely
from who is permitted to construct the object, since there is no HTTP
parser here and nothing in `app.chart_review`/`app.explanations` is ever
consulted to build one. No Binance live-quote adapter, and no
freshness/staleness threshold, is implemented here — both are deferred to
A3B / a concrete quote-source review.

## Analysis pipeline

`build_analysis_snapshot(candles, reference_quote=None) ->
AnalysisBuildResult`:

1. Reject an empty candle sequence (`EmptyMarketDataError`).
2. Run `calculate_features(candles)` — `FeatureInputError`/
   `FeatureCalculationError` from the existing engine contract are wrapped
   as `InvalidMarketDataError` (mixed symbol/timeframe, a non-closed
   candle, a non-canonical symbol/timeframe, a chronological gap/
   duplicate, or a non-finite computed feature).
3. Select the latest `FeatureRow`, aligned by `open_time` to the latest
   closed candle (a defensive `MisalignedAnalysisInputError` guards the
   alignment invariant `calculate_features()` is expected to hold).
4. Require that latest `FeatureRow.is_ready` — otherwise
   `InsufficientFeatureHistoryError`. This is a harder requirement than
   `evaluate_signal()`'s own graceful `FEATURES_NOT_READY` handling: A3A
   will not build a product-level analysis on an under-warmed row at all.
5. Run `evaluate_signal(latest_feature)`.
6. If a `ReferenceQuote` is present: verify `quote.symbol == candle.symbol`
   (`MisalignedAnalysisInputError` otherwise), then call
   `evaluate_risk(signal, latest_feature, latest_candle, quote.price)` —
   regardless of whether `signal.direction` is already `NO_TRADE`.
7. If no reference quote: **never** substitute `candle.close`, a next-bar
   open, an image-extracted current price, or a user-entered price as the
   reference entry — the risk scenario becomes
   `UNAVAILABLE_NO_REFERENCE_ENTRY`.
8. Build the server-owned A1 `AnalysisContext` from these same
   authoritative objects (via `AnalysisBuildResult.build_analysis_context()`).
9. Build the server-owned A2 `ChartReviewContext` from the same
   authoritative objects and a recent-candle window derived from the same
   trusted input candles (via
   `AnalysisBuildResult.build_chart_review_context()`).

No AI provider call occurs anywhere in this pipeline.

## Product analysis models

```text
DecisionSupportAnalysis
    contract_version
    market_overview:      MarketOverview
    technical_analysis:   TechnicalAnalysis
    risk_scenario:        RiskScenario
    versions:             AnalysisVersions

MarketOverview
    symbol, timeframe, latest_closed_candle, features,
    market_data_as_of, market_data_provider

TechnicalAnalysis
    technical_bias        (<- SignalDecision.direction)
    technical_score
    signal_strength
    contributions
    quality_notes          (<- SignalDecision.quality_reasons)
```

`SignalDecision.direction` is renamed `technical_bias` and
`SignalDecision.quality_reasons` is renamed `quality_notes` at this
product layer — but the values are copied verbatim, never recomputed.
`signal_strength` (the frozen Phase 4 `trend-baseline-v0.1` scoring
magnitude, 0-100) is never labeled `confidence`, `win_probability`, or
`profit_probability` anywhere in this model, and `SignalDecision.
confidence` (always `None`) is never exposed as a user-facing confidence
score — `TechnicalAnalysis` has no `confidence`-shaped field at all. The
mandatory semantic disclosure — Technical Bias is deterministic technical
analysis, not a validated future-profit probability — is preserved
structurally (no probability-shaped field exists to violate it) and must
be preserved again in whatever UX copy A4 eventually renders this through,
exactly as `docs/PRODUCT_UX_CONTENT_GUIDE.md` already requires for A1/A2.

## Risk scenario model

Frozen public/product-level status:

```text
AVAILABLE
UNAVAILABLE_NO_REFERENCE_ENTRY
```

| | No `ReferenceQuote` | Valid `ReferenceQuote` |
|---|---|---|
| `status` | `UNAVAILABLE_NO_REFERENCE_ENTRY` | `AVAILABLE` |
| `analysis_price` | latest closed candle `.close` | latest closed candle `.close` |
| `reference_entry` | `None` | `quote.price` |
| `entry_source` | `None` | `quote.source` |
| `entry_as_of` | `None` | `quote.as_of` |
| `decision` | `None` | the `RiskDecision` `evaluate_risk()` returned |

Even when risk-v0.1's own filters (ATR too small, stop too wide) or a
`NO_TRADE` Technical Bias reduce `decision.direction` to `NO_TRADE`, the
risk evaluation itself was still performed whenever a valid quote existed
— `status` stays `AVAILABLE`, and `decision.risk_reasons` carries why. No
second risk calculation is ever invented; `evaluate_risk()` is the only
source of `decision`. Note `reference_entry` (what was actually quoted and
passed to `evaluate_risk`) is deliberately distinct from `decision.entry`
(the *accepted* plan's entry, `None` on any `NO_TRADE`) — the scenario
records what was considered, not only what was accepted.

## A1 / A2 server-owned context

`AnalysisBuildResult` (returned by `build_analysis_snapshot()`) retains the
exact candle/features/signal/risk-decision A3A itself used, plus two
internal helper methods that invoke the accepted canonical builders —
never a hand-constructed lookalike dictionary:

```python
result = build_analysis_snapshot(candles, reference_quote)
analysis_context = result.build_analysis_context()         # A1
chart_review_context = result.build_chart_review_context()  # A2
```

`build_analysis_context()` mirrors A1's own invariant that `risk=None`
whenever `signal.direction is Direction.NO_TRADE` (risk-v0.1's fast path
carries no meaningful trade-level data for a non-directional signal) —
it does not forward a `RiskDecision` A1's own builder would reject. It
also refuses (via `ExplanationContextUnrepresentableRiskStateError`, D84)
to build a misleading A1 context for the unrepresentable case described
below. `build_chart_review_context()` uses only this result's own trusted
`recent_candles` window — it has **no parameter that accepts a
caller-supplied `Candle` tuple** (D84); an optional `max_recent_bars: int
| None` may only *shrink* that trusted window (`self.recent_candles[
-max_recent_bars:]`), never substitute a different one. No image ever
enters A3A.

## External-review hardening (D84)

Four findings from external review were addressed without starting A3B,
adding any HTTP route, or making any live provider call:

1. **Mechanical UTC enforcement (P1).** `build_analysis_snapshot()` now
   requires exact, timezone-aware UTC (`utcoffset() == timedelta(0)`) —
   the same rule A1's/A2's own accepted context builders already enforce
   — for every trusted candle's `open_time`/`close_time`/`fetched_at`,
   *before* composing a snapshot. A naive timestamp or a non-zero offset
   (e.g. `+07:00`) now fails immediately with `InvalidMarketDataError`
   (`INVALID_MARKET_DATA`), never mutated/normalized. Previously, a
   snapshot could build successfully from non-UTC candles and only later
   fail when `build_analysis_context()`/`build_chart_review_context()`
   was called — violating A3A's purpose as the trusted orchestration
   boundary. A successful `build_analysis_snapshot()` now mechanically
   guarantees both context builders cannot fail merely because of
   timestamp timezone validity. `app.market_data.models.Candle` itself is
   unchanged — the check lives entirely at the A3A boundary.
2. **Trusted recent-candle window is no longer caller-overridable.**
   `build_chart_review_context()` previously accepted an arbitrary
   `recent_candles: tuple[Candle, ...] | None` override — any caller
   could substitute an arbitrary `Candle` tuple for A2's reconciliation
   window, which the A3A contract never intended. That parameter is
   removed entirely; the method now always derives its window from
   `self.recent_candles` (the exact candles `build_analysis_snapshot()`
   was given), optionally narrowed by a harmless `max_recent_bars: int |
   None` sizing option that can only take a suffix of that same trusted
   window.
3. **A1-integration compatibility guard (P1) — no A1 change.** A1's
   `build_analysis_context()` (v0.1) treats a supplied `RiskDecision`
   whose `entry is None` as "no reference entry was ever supplied"
   (`RiskContextStatus.UNAVAILABLE_NO_REFERENCE_ENTRY`) — which would be
   semantically false in the specific case where the Technical Bias is
   directional, A3A's own `risk_scenario.status` is `AVAILABLE` (a
   trusted quote existed and `evaluate_risk()` actually ran), yet the
   resulting `RiskDecision.entry` is `None`. `build_analysis_context()`
   now detects exactly that combination and raises the new stable
   `ExplanationContextUnrepresentableRiskStateError`
   (`EXPLANATION_CONTEXT_UNREPRESENTABLE_RISK_STATE`) instead of silently
   building a misleading A1 context — **the deterministic snapshot itself
   (`market_overview`/`technical_analysis`/`risk_scenario`) is never
   affected; only building A1's own context for a subsequent AI
   Explanation call is refused.** A future A3B must catch this and
   degrade *only* AI Explanation to unavailable for that analysis, never
   the deterministic snapshot already produced. **`app.explanations` was
   not modified** — under the current, accepted `risk-v0.1`
   implementation this exact combination is not actually reachable
   through the normal pipeline (`evaluate_risk()` always sets
   `entry=entry_price` for any originally-directional candidate, whether
   accepted, `ATR_TOO_SMALL`, or `STOP_TOO_WIDE`; `entry` is `None` only
   when the signal was already `NO_TRADE`, which is already routed to
   A1's own `NOT_APPLICABLE` path) — the guard is defense-in-depth for
   the integration boundary against any future `risk-v0.1` revision, and
   is tested directly against a synthetically modified
   `AnalysisBuildResult`.
4. **Structural persistence guard fixed.** The original boundary test
   reduced every import to its first dotted component ("root"), so `from
   app.persistence import X` reduced to `"app"` — checking `"persistence"
   not in roots` could never fail regardless of what `app/analysis/`
   actually imported. The guard now inspects full dotted module paths for
   `app.persistence`/`app.persistence.*` specifically, with a dedicated
   test of the inspection helper itself so this cannot silently regress
   again. The unrelated bare-root checks (`sqlalchemy`/`alembic`/
   `asyncpg`/`psycopg`/`psycopg2`/`research`/etc.) were already correct
   and are unchanged.

A3A remained `REVIEW_PENDING` immediately after this hardening pass (D84)
— see `docs/DECISIONS.md` D84 and
`reviews/OPTION_A_A3A_REVIEW_CHECKLIST.md`. **A3A has since been accepted
(D85, 2026-09-19)**; see `docs/DECISIONS.md` D85 for what that acceptance
does and does not prove.

## Versioning

```text
DECISION_SUPPORT_ANALYSIS_VERSION = "decision-support-analysis-v0.1"
```

`FEATURE_VERSION`/`STRATEGY_VERSION`/`RISK_VERSION` and every A1/A2
contract version are imported, never duplicated or changed.
`DecisionSupportAnalysis.versions` makes every version explicit
(`AnalysisVersions.contract_version`/`feature_version`/`strategy_version`/
`risk_version`).

## Error contract

`app/analysis/errors.py` defines stable, sanitized codes — never a stack
trace, a bare `repr()`, a raw third-party error body, or a secret:

```text
EMPTY_MARKET_DATA
INVALID_MARKET_DATA
INSUFFICIENT_FEATURE_HISTORY
MISALIGNED_ANALYSIS_INPUT
INVALID_REFERENCE_QUOTE
EXPLANATION_CONTEXT_UNREPRESENTABLE_RISK_STATE
```

`EXPLANATION_CONTEXT_UNREPRESENTABLE_RISK_STATE` (D84) is raised only by
`AnalysisBuildResult.build_analysis_context()`, never by
`build_analysis_snapshot()` itself — it never invalidates the
deterministic snapshot, only the ability to build A1's own context for a
subsequent AI Explanation call. No HTTP status is assigned inside
`app.analysis` — that mapping is A3B's responsibility, once a public
boundary exists to map these codes onto.

## No AI failure coupling

A3A never calls Gemini. Deterministic analysis therefore has zero runtime
dependency on `GEMINI_API_KEY`, `ExplanationProvider`, or
`GeminiChartVisionProvider` availability — a structural guard
(`tests/analysis/test_boundaries.py`) proves no `google`/`fastapi`/
`httpx`/`requests`/persistence import exists anywhere in this package. A
future A3B request that invokes A1/A2 using A3A's server-built contexts,
and that later AI call failing, must never mutate or remove
`market_overview`/`technical_analysis`/`risk_scenario` — A3A's structural
separation (the deterministic snapshot is fully built and returned before
any A1/A2 provider is ever invoked) makes that coupling impossible by
construction, not merely by convention.

## Offline test strategy

`services/engine/tests/analysis/` — 65 tests (45 pre-hardening, +20 for
the D84 external-review hardening pass), fully offline, exercising the
**real** `calculate_features`/`evaluate_signal`/`evaluate_risk` engines
end-to-end over synthetic candle sequences (never a hand-built
`FeatureRow`/`SignalDecision` fixture), mirroring the "prove real
composition" discipline `tests/features/`/`tests/risk/` already use.
Additionally covers: every naive/non-zero-offset (`+07:00`/`+08:00`)
`open_time`/`close_time`/`fetched_at` rejected with `INVALID_MARKET_DATA`,
exact `+00:00` accepted, and a successful snapshot proven to mechanically
guarantee both context builders will not later fail on timezone validity;
`build_chart_review_context()`'s signature proven to have no
`recent_candles` parameter, its window proven always a suffix of the
snapshot's own trusted input, and a negative `max_recent_bars` rejected;
all four Finding-3 integration cases (an accepted directional plan, a
`STOP_TOO_WIDE` rejection — both leave `entry` set, so neither triggers
the guard — a synthetically-constructed unrepresentable state proven to
raise `ExplanationContextUnrepresentableRiskStateError` without altering
the deterministic snapshot, and both the no-quote and `NO_TRADE`
A1-behavior-preserved cases); the persistence-import guard's own
full-module-path inspection helper tested directly (`import
app.persistence`/`from app.persistence import X`/`from
app.persistence.foo import Y`/`import app.persistence as db` all
detected; unrelated imports and a bare `persistence` identifier are not).
Covers: empty/mixed-symbol/mixed-timeframe/non-closed/non-canonical/gapped
candle sequences all rejected through the existing engine contracts;
deterministic latest-candle selection; `calculate_features`/
`evaluate_signal` proven actually reused (byte-for-byte equal to a direct
call); an unready latest `FeatureRow` producing `InsufficientFeatureHistoryError`;
`technical_bias`/`technical_score`/`signal_strength`/`quality_notes` proven
to mirror `SignalDecision` exactly, with no `confidence`/`probability`-named
field anywhere on `TechnicalAnalysis`; no-quote ->
`UNAVAILABLE_NO_REFERENCE_ENTRY` with `candle.close` never silently
promoted to `reference_entry`; a valid quote driving `evaluate_risk` with
exactly `quote.price` (verified byte-for-byte against a direct
`evaluate_risk()` call); `analysis_price` and `reference_entry` proven
independent; `entry_source`/`entry_as_of` preserved; a mismatched quote
symbol and a non-positive/non-finite/non-canonical-symbol/non-UTC quote
each rejected with the correct stable error code; both a signal-level
`NO_TRADE` and a risk-v0.1 `STOP_TOO_WIDE` filter proven to still yield
`RiskScenarioStatus.AVAILABLE` when a quote existed; A1's
`AnalysisContext` and A2's `ChartReviewContext` both proven accepted by
their canonical builders and built from the exact same candle/features/
signal object identity; a structural guard against any client-shaped
request-DTO-looking class; canonical version-constant equality; and the
full boundary guard above. No live Binance/Gemini request anywhere.

## A3B1 — Deterministic Analysis HTTP Boundary (D86)

A3B split into three slices for implementation discipline: **A3B1**
(this section — the deterministic analysis HTTP boundary), **A3B2**
(concrete authoritative `ReferenceQuote` integration, `LOCKED / NEXT`),
and **A3B3** (AI Explanation + Chart Review HTTP orchestration,
`LOCKED / FUTURE`).

### Endpoint

```text
GET /api/v1/analysis/{symbol}?timeframe=H1
```

Implemented in `services/engine/app/api/analysis.py` (route) and
`services/engine/app/api/analysis_service.py` (`AnalysisHttpService`),
registered in `app/main.py` alongside the existing market-data router.
Only `symbol` (path) and `timeframe` (query) are accepted — no
`candles`/current price/indicator/technical score/signal strength/
Technical Bias/risk entry/stop/targets/provider/timestamp/version can be
submitted by a client and trusted; there is no separate `style`
parameter (the accepted engines' own timeframe -> style mapping remains
authoritative). The response model is the actual accepted A3A
`DecisionSupportAnalysis` (via FastAPI's `response_model=`), never a
hand-constructed lookalike dictionary — every field from
`docs/PRODUCT_ARCHITECTURE.md` §7's proposed shape is retained
(`contract_version`, `market_overview`, `technical_analysis`,
`risk_scenario`, `versions`), and `signal_strength` is never renamed to
`confidence`/`probability`/`win_rate`/`win_probability`.

### Server-owned market-data acquisition

The route never touches `app.features`/`app.signals`/`app.risk` or
Binance directly. `AnalysisHttpService`:

1. validates `timeframe` (`app.market_data.symbols.validate_timeframe`,
   reused, not duplicated) to resolve the canonical interval duration
   from `TIMEFRAME_SECONDS`;
2. computes `reference_time` from one injectable clock dependency
   (`get_clock`, production default `datetime.now(tz=UTC)` via
   `default_clock()`; tests inject a fixed UTC datetime);
3. requests a `[reference_time - (ANALYSIS_HISTORY_BARS +
   margin)*interval, reference_time)` window from the existing
   `app.market_data.service.MarketDataService` (reused via the existing
   `app.api.market_data.get_service` dependency — no second
   `BinanceSpotProvider`/`httpx.Client` per layer);
4. passes whatever closed candles `MarketDataService` returns straight to
   `app.analysis.build_analysis_snapshot(candles, reference_quote=None)`.

`ANALYSIS_HISTORY_BARS = 140` is a frozen A3B1 *operational* constant —
intentionally above `features-v0.1`'s EMA100-bound warm-up requirement,
never a feature-engine contract value. `MarketDataService` remains solely
responsible for normalization, canonical symbol/timeframe handling,
parsing, gap validation, and closed-candle filtering — A3B1 never
constructs or mutates a `Candle`. The same `reference_time` value drives
the requested range, `MarketDataService`'s own `reference_time` parameter,
and its closed-candle filtering — never three independently-drifting wall
clocks.

### Risk behavior (A3B2 not yet implemented)

A3B1 has no concrete, authoritative live quote source, so every request
calls `build_analysis_snapshot(candles, reference_quote=None)` — per the
accepted A3A contract, this always yields:

```text
risk_scenario.status = UNAVAILABLE_NO_REFERENCE_ENTRY
analysis_price        = latest closed candle.close
reference_entry        = null
entry_source           = null
entry_as_of            = null
decision               = null
```

`candle.close` is never promoted into `reference_entry`; no
in-progress/next candle, AI provider, or user-submitted price is ever
used as a substitute reference entry. A3B2 will implement the concrete
`ReferenceQuote` source after a separate review.

### Error contract

Public errors keep the existing stable shape,
`{"detail": {"code": ..., "message": ...}}` — never a stack trace,
`repr(exception)`, raw Binance body, raw `httpx` error, secret/env value,
or filesystem path. `app.market_data.errors.MarketDataError` subclasses
map via their own existing `exc.http_status`/`exc.code` (reused
verbatim). A3A's `AnalysisError` codes are mapped explicitly:

```text
EMPTY_MARKET_DATA                              -> 503
INSUFFICIENT_FEATURE_HISTORY                   -> 503
INVALID_MARKET_DATA                            -> 502
MISALIGNED_ANALYSIS_INPUT                      -> 500
INVALID_REFERENCE_QUOTE                        -> 500 (not reachable — A3B1
                                                   never builds a ReferenceQuote)
EXPLANATION_CONTEXT_UNREPRESENTABLE_RISK_STATE -> 500 (not reachable — A3B1
                                                   never calls
                                                   build_analysis_context())
```

Any other unexpected exception returns a generic sanitized `500`
(`{"code": "INTERNAL_ERROR", "message": "an unexpected internal error
occurred"}`) — never the exception's own message, type name, or a
traceback. A Binance acquisition failure returns the sanitized
`MarketDataError`-derived HTTP failure — never a fabricated
stale/synthetic analysis, a Gemini fallback, or a second-exchange
fallback.

### No AI, no persistence, no auth

A3B1 makes no runtime reference to `ExplanationService`,
`GeminiExplanationProvider`, `ChartReviewService`, or
`GeminiChartVisionProvider` — no `GEMINI_API_KEY` dependency, no chart
image accepted, no AI status field anywhere in the response. No
analysis-history write, DB migration, user/session/JWT/API-key/tenant-ID
concept — those remain A3B3/A5/A7 responsibilities.

### Offline test strategy

`services/engine/tests/api/` — 36 tests, fully offline. Every test
overrides the `MarketDataService` dependency (a `StubMarketDataService`
recording exact `get_candles()` kwargs, or a real `MarketDataService`
wired to a fake `WavyKlineProvider` returning real-shaped kline rows) and
the injectable clock dependency — none makes a real network call. Covers:
the full response shape across supported symbol/timeframe combinations;
an unsupported symbol/timeframe each rejected with the correct sanitized
code; extra client-supplied query params proven ignored, never
influencing the response; `MarketDataService` (never the feature engine)
proven to be the only thing called from request data; the fixed injected
clock proven to determine the exact acquisition window
(`reference_time`/`start`/`end`, matching `ANALYSIS_HISTORY_BARS` plus
margin exactly); a currently-forming extra candle proven filtered out
before reaching A3A; response `symbol`/`timeframe` proven to originate
from the server-owned candles' own canonical fields, not a raw path-param
echo; `build_analysis_snapshot()` proven actually used (byte-for-byte
equal to a direct call on the same candles); `technical_bias`/versions/
latest-candle-used all proven; `signal_strength` proven present under
its own name only, no `confidence`/`probability`/`win_rate`/
`win_probability` field anywhere; `reference_quote=None` behavior proven
(`UNAVAILABLE_NO_REFERENCE_ENTRY`, `reference_entry is None` while
`analysis_price` holds `candle.close`); every error-mapping case above
exercised, including a secret-bearing unexpected exception proven never
to leak into the generic 500; the existing market-data route and
`/health` proven unaffected by the new router; structural guards proving
no `google`/`research`/`app.persistence`/`app.explanations`/
`app.chart_review` import and no `ExplanationService`/
`GeminiExplanationProvider`/`ChartReviewService`/
`GeminiChartVisionProvider` reference anywhere in the two new modules;
and a structural proof that the market-data dependency is reused
(`app.api.analysis.get_market_data_service is app.api.market_data.
get_service`), never duplicated. No live Binance/Gemini request anywhere
in the suite.

A3B1 was `REVIEW_PENDING` immediately after this implementation (D86) —
see `docs/DECISIONS.md` D86 and
`reviews/OPTION_A_A3B1_REVIEW_CHECKLIST.md`. **A3B1 has since been
accepted (D88, 2026-09-19)**, after the D87 historical-guard
compatibility fix below; see `docs/DECISIONS.md` D88 for what that
acceptance does and does not prove.

### Historical research-guard compatibility fix (D87)

A3B1's required `app/main.py` router registration and new
`app/api/analysis.py`/`analysis_service.py` files initially tripped six
pre-existing historical "production code unchanged since my baseline"
guards (`tests/baseline_diagnosis/`, `tests/ml_dataset/`,
`research/ml_model/verify.py`, `research/ml_economic_target/verify.py`,
`research/r2_dataset/leakage.py`, `research/r2_model/verify.py`), because
those guards' own `_FROZEN_LEGACY_PRODUCTION_PATHS` allowlist (from D69's
original scope adaptation) named the *whole* `services/engine/app/api`
directory and `services/engine/app/main.py` wholesale — too broad once
the product track intentionally began adding new HTTP routes there. D87
mechanically verified, across all six historical baseline SHAs, that only
`app/api/__init__.py`/`app/api/market_data.py` ever existed under that
directory and were byte-for-byte unchanged since, narrowed the frozen
allowlist to exactly those two files, and removed `app/main.py` entirely
(router composition is not a research-relevant engine). No baseline SHA
moved, no accepted research evidence changed, no leakage-gate logic/item/
criticality changed, and A3B1's own executable code was not touched by
D87. See `docs/DECISIONS.md` D87 for the full mechanical verification and
rationale.

**A3B1 accepted (D88).** External review accepted A3B1 after this D87
compatibility fix — see `docs/DECISIONS.md` D88 for the full acceptance
record and `reviews/OPTION_A_A3B1_REVIEW_CHECKLIST.md` for the accepted
checklist.

## Scope discipline

Public FastAPI routes limited to `GET /api/v1/analysis/{symbol}` (A3B1,
enriched by A3B2's `ReferenceQuote` integration),
`POST /api/v1/explanations/{symbol}`, and
`POST /api/v1/chart-review/{symbol}` (both A3B3); no frontend; no auth;
no persistence migration or history; no automated/test-suite live
Binance or Gemini request — the sole exception is the one, explicitly
controlled, external-review-authorized live Binance Spot last-trade
smoke recorded as D91 acceptance evidence, never repeated and never
part of the committed test suite; no change to any accepted A1/A2/A3A
implementation file or to `app/market_data/` (including
`app/api/market_data.py`), `app/features/`, `app/signals/`, `app/risk/`,
`app/persistence/`, `app/backtest/`, `services/engine/research/`,
`app/config.py`, or `apps/web/`. A3A is `DONE / ACCEPTED` (D85); A3B1 is
`DONE / ACCEPTED` (D88); A3B2 is `DONE / ACCEPTED` (D91); A3B3 is `DONE /
ACCEPTED` (D93) — see `reviews/OPTION_A_A3A_REVIEW_CHECKLIST.md`,
`reviews/OPTION_A_A3B1_REVIEW_CHECKLIST.md`,
`reviews/OPTION_A_A3B2_REVIEW_CHECKLIST.md`, and
`reviews/OPTION_A_A3B3_REVIEW_CHECKLIST.md`. **A3 (A3A + A3B, all
slices) is DONE / ACCEPTED as of D93; A4 — Full Product Frontend — is
UNLOCKED / NEXT.**
