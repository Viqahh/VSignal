# A3A Decision-Support Analysis Orchestration Core (`decision-support-analysis-v0.1`)

**Status: A3 — ACTIVE. A3A — REVIEW_PENDING (this document). A3B —
LOCKED / NEXT.** A3A builds the trusted server-side analysis object a
future A3B will expose through HTTP. No public FastAPI endpoint exists
yet; `app/main.py` is unchanged.

```text
A0  = DONE / ACCEPTED
A1  = DONE / ACCEPTED   (A1A + A1B)
A2  = DONE / ACCEPTED   (A2A + A2B)
A3  = ACTIVE
A3A = REVIEW_PENDING    (this document)
A3B = LOCKED / NEXT
A4+ = LOCKED / FUTURE
```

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
it does not forward a `RiskDecision` A1's own builder would reject.
`build_chart_review_context()` defaults its `recent_candles` window to the
same trusted candles `build_analysis_snapshot()` was given, but accepts an
explicit override. No image ever enters A3A.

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
```

No HTTP status is assigned inside `app.analysis` — that mapping is A3B's
responsibility, once a public boundary exists to map these codes onto.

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

`services/engine/tests/analysis/` — 45 tests, fully offline, exercising
the **real** `calculate_features`/`evaluate_signal`/`evaluate_risk`
engines end-to-end over synthetic candle sequences (never a hand-built
`FeatureRow`/`SignalDecision` fixture), mirroring the "prove real
composition" discipline `tests/features/`/`tests/risk/` already use.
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

## Scope discipline

No public FastAPI route; `app/main.py` unchanged; no frontend; no auth; no
persistence migration or history; no live Binance/Gemini request; no
change to any accepted A1/A2 implementation file or to
`app/market_data/`, `app/features/`, `app/signals/`, `app/risk/`,
`app/persistence/`, `app/backtest/`, `services/engine/research/`,
`app/api/`, `app/main.py`, `app/config.py`, or `apps/web/`. A3A is **not**
marked accepted by this document — see
`reviews/OPTION_A_A3A_REVIEW_CHECKLIST.md`.
