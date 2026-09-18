# A2A Chart Review Core (`chart-review-v0.1`)

**Status: A2A — REVIEW_PENDING.** A2A implements the provider-neutral
Chart Review domain/reconciliation core. No concrete vision provider, no
public HTTP endpoint, no frontend, no auth — those belong to A2B/A3/A4.

```text
A0  = DONE / ACCEPTED
A1  = DONE / ACCEPTED   (A1A + A1B)
A2  = ACTIVE
A2A = REVIEW_PENDING    (this document)
A2B = LOCKED
A3+ = LOCKED / FUTURE
```

## Product contract

A2 reopens the old deferred Chart Vision phase under the accepted
positioning: **AI Chart Review** — never "AI Prediction," "AI Confidence,"
or "Guaranteed Signal." A chart screenshot is **user-provided,
non-authoritative input**. The AI may extract visible chart information,
but it can never overwrite VSignal's authoritative backend market data.
Every image-derived observation is mechanically labeled
`source=IMAGE_EXTRACTION`/`authoritative=False`.

The accepted A0 reconciliation classifications are exactly:

```text
MATCH
SYMBOL_MISMATCH
TIMEFRAME_MISMATCH
STALE_CHART
UNREADABLE_CHART
MISSING_CONTEXT
DATA_CONFLICT
```

Never renamed, merged, or extended in A2A.

## Frozen versions

```text
CHART_REVIEW_CONTEXT_VERSION  = "chart-review-context-v0.1"
CHART_READING_SCHEMA_VERSION  = "chart-reading-schema-v0.1"
CHART_REVIEW_CONTRACT_VERSION = "chart-review-v0.1"
CHART_RECONCILIATION_VERSION  = "chart-reconciliation-v0.1"
CHART_REVIEW_PROMPT_VERSION   = "chart-review-prompt-v0.1"
```

Every `ChartReviewResult` carries a `ChartReviewProvenance` with all five.

## Package layout

```text
services/engine/app/chart_review/
  models.py          # frozen versions, enums, ImageObservation[T], ChartReading,
                      # AiChartReading, AuthoritativeMarketSnapshot,
                      # ReconciliationOutcome, ChartReviewProvenance, ChartReviewResult
  image.py            # ChartImageInput, MIME/size validation, SHA-256 digest
  context.py           # ChartReviewContext, build_chart_review_context()
  provider.py           # ChartVisionProvider Protocol, ChartVisionProviderError
  prompt.py              # ChartVisionProviderRequest, build_chart_vision_request()
  reconciliation.py       # deterministic precedence-ordered classification
  claims.py                 # narrow prohibited-claims check (A2-specific list)
  service.py                 # ChartReviewService orchestration
```

`image.py` and `claims.py` are additions beyond the prompt's recommended
7-module list, kept as separate modules because image-byte validation and
claims scanning are each a distinct, independently testable concern; no
recommended module was dropped.

No Gemini SDK type crosses into this package — `app/chart_review/` never
imports `google.genai`/OpenAI/Anthropic/image-generation SDKs/external OCR
libraries. No live provider exists in A2A.

## Domain boundary: authoritative context vs. image-derived observations

`ChartReviewContext` (`context.py`) is the only trusted input the core ever
consumes — built exclusively from already-produced, already-trusted
`app.market_data`/`app.features`/`app.signals` objects (`Candle`,
`FeatureRow`, `SignalDecision`); no research package is ever imported. It
carries:

```text
selected_symbol / selected_timeframe
candle            (latest closed authoritative candle)
features          (aligned FeatureRow)
signal            (aligned SignalDecision — Technical Bias)
market_data_as_of
recent_candles    (optional window; same symbol/timeframe as candle)
```

`build_chart_review_context()` validates mechanically: exact symbol
alignment, exact timeframe alignment, exact analysis open-time alignment,
feature-version alignment, every timestamp (including each `recent_candles`
entry) is timezone-aware UTC (`utcoffset() == timedelta(0)`), and the
candle is closed. There is no client JSON deserializer for authoritative
market facts — a provider/image-extracted value can never construct or
mutate this context.

Every value the AI reads from the screenshot is instead wrapped in
`ImageObservation[T]` (`models.py`):

```python
class ImageObservation[T](BaseModel):
    value: T
    source: Literal["IMAGE_EXTRACTION"] = "IMAGE_EXTRACTION"
    authoritative: Literal[False] = False
```

`source`/`authoritative` are fixed `Literal`s — pydantic rejects any
attempt to construct one with `authoritative=True`, so no caller or
provider can ever promote an observation into authoritative data merely by
setting a field. The raw provider output schema, `ChartReading`
(`extra=forbid`), wraps every extracted numeric/text field this way:
`visible_symbol`/`visible_timeframe`/`visible_timestamp`/
`visible_current_price`/`visible_price_levels`/`trend_structure`/
`support_candidates`/`resistance_candidates`/`visible_indicators`/
`annotations` are each `ImageObservation[...]` (or a tuple of them); only
`readable: bool` and `limitations: tuple[str, ...]` are plain. Every field
besides `readable` is nullable/empty — a provider is never forced to
invent information it did not see.

The final result keeps the two sources structurally separate — never
flattened into one merged object:

```text
ChartReviewResult
  status                        # AVAILABLE / UNAVAILABLE / TIMEOUT / INVALID_RESPONSE / PROVIDER_ERROR
  provenance                    # ChartReviewProvenance
  authoritative_market_snapshot # AuthoritativeMarketSnapshot — trusted context only
  classification                # ReconciliationClassification | None (AVAILABLE only)
  warnings                      # tuple[str, ...]
  ai_chart_reading               # AiChartReading | None (AVAILABLE only)
  failure_detail                  # str | None (non-AVAILABLE only)
```

`authoritative_market_snapshot` is built and populated on **every** result
— including every failure — directly from the trusted context, before the
provider is ever invoked. A provider failure never damages or mutates it.
`ai_chart_reading` is populated only on `AVAILABLE`, and every value inside
it remains an `ImageObservation` — never copied into
`AuthoritativeMarketSnapshot`.

`status` (service-level: did the AI layer mechanically succeed) is
deliberately distinct from `classification` (reconciliation-level: how the
successfully-obtained reading compares to authoritative data). A provider
reporting `readable=false` is still a valid, schema-conformant response —
`status=AVAILABLE`, `classification=UNREADABLE_CHART`. A1A's
`GROUNDING_FAILURE` status is intentionally never reused here: valid
image-derived numbers that merely differ from backend numbers are a
reconciliation classification (`DATA_CONFLICT`), not a grounding failure.

## Image validation (`image.py`)

```text
ALLOWED_CHART_IMAGE_MIME_TYPES = {"image/png", "image/jpeg", "image/webp"}
MAX_CHART_IMAGE_BYTES          = 8 * 1024 * 1024  # 8 MiB
```

`build_chart_image_input(data: bytes, *, mime_type: str) -> ChartImageInput`
rejects, in order: a zero-byte input, an over-limit input, and an
unsupported MIME type — before any provider invocation. EXIF and filename
metadata are never inspected or trusted. `ChartImageInput` itself never
holds raw bytes — only `mime_type`/`byte_length`/`content_digest`
(SHA-256 hex over the raw bytes, deterministic — same bytes always produce
the same digest). Raw bytes exist only as a transient local function
argument; they never appear in a model's `repr()`, an error message, or
result provenance. `ChartReviewService.review()` only ever accepts an
already-validated `ChartImageInput` — since the only way to construct one
is via `build_chart_image_input()` (or by already holding one), the
provider is structurally invoked only after validation succeeds.

## Provider abstraction (`provider.py`, `prompt.py`)

```python
class ChartVisionProvider(Protocol):
    async def generate(self, request: ChartVisionProviderRequest) -> ChartVisionProviderResponse: ...
```

Provider-neutral, `async`, separate from A1's `ExplanationProvider` by
design — A2 has a distinct contract, not A1's "every number must already
exist in backend facts" numeric-grounding rule (image extraction is
inherently new, non-authoritative information). `ChartVisionProviderRequest`
carries only: frozen contract/prompt/schema versions, positioning
constraints, the `ChartImageInput` envelope (metadata only, no bytes),
optional non-binding `user_selected_symbol`/`user_selected_timeframe`
hints, and the required output-section list. No Gemini SDK, no OpenAI, no
Anthropic, no image-generation SDK, no OCR library is imported by this
package — no live provider exists in A2A. `ChartVisionProviderError`
(`message`, `retryable`) is the adapter-facing exception, analogous to
A1A's `ProviderError`.

The provider's raw output must never decide final reconciliation status,
and must never emit confidence/probability/win-rate/expected-profit/
predicted-price/guaranteed-BUY-SELL/backend-authoritative fields —
enforced structurally by `ChartReading`'s `extra=forbid` schema, which has
no such field to populate.

## Reconciliation (`reconciliation.py`)

One deterministic, documented precedence order — the same inputs always
produce the same classification:

```text
1. UNREADABLE_CHART   — reading.readable is False
2. MISSING_CONTEXT    — readable, but lacks symbol/timeframe/price context
3. SYMBOL_MISMATCH     — image-visible symbol != selected symbol (after safe normalization)
4. TIMEFRAME_MISMATCH  — image-visible timeframe != selected timeframe (after safe normalization)
5. STALE_CHART         — image-visible timestamp materially older than the latest candle
6. DATA_CONFLICT       — image-visible current price materially disagrees with the authoritative close
7. MATCH               — only after every applicable check passes
```

If multiple problems exist, every detected warning is preserved in
`warnings`, while the top-level `classification` always follows this
precedence. The image reading is never silently corrected.

**Symbol/timeframe normalization** — explicit aliases only, never a fuzzy
mapper: `normalize_visible_symbol()` strips `/`/`-`/whitespace and
uppercases (`"btc/usdt"`/`"BTC-USDT"` -> `"BTCUSDT"`); an unrecognized
timeframe alias normalizes to `None` (treated as a mismatch, never
guessed). `normalize_visible_timeframe()` accepts only
`{"15M":"M15","1H":"H1","4H":"H4"}` plus the canonical forms themselves.

**MISSING_CONTEXT minimum bar**: the reading must supply a visible symbol,
a visible timeframe, and either a visible current price or at least one
visible price level. An absent visible timestamp does **not** by itself
trigger `MISSING_CONTEXT` (the accepted minimum bar has no timestamp
requirement) — its absence instead means the staleness/price-conflict
checks below are simply skipped, never guessed.

**`STALE_CHART` rule (v0.1 freeze)**:

```text
STALE_AFTER_BARS = 2

chart visible timestamp < latest authoritative closed-candle open_time
                          - 2 * selected timeframe duration
=> STALE_CHART
```

Strict `<` — exact-boundary equality is **not** stale (covered directly by
`test_exact_boundary_is_not_stale`). Comparison is UTC-only; a timestamp is
never inferred/guessed when absent.

**`DATA_CONFLICT` rule (v0.1 freeze, current price only)**:

```text
CURRENT_PRICE_CONFLICT_ATR_MULTIPLIER = 1.0

abs(image_visible_current_price - authoritative_reference_close)
    > authoritative_atr14_at_reference_time * 1.0
=> conflict (strict `>` — exactly 1.0 ATR is not a conflict)
```

The "authoritative reference close" is resolved only by an **exact**
match between the chart-visible timestamp and either `context.candle`'s
own `open_time`, or (for close-only comparison eligibility) an entry in
`context.recent_candles`. ATR14 is only known for `context.candle` (the
sole supplied `FeatureRow`) — if the resolved reference candle is not
`context.candle` itself, or if `atr14` is `None`/non-finite/non-positive,
the comparison is **not performed** and is recorded as unavailable (no
`DATA_CONFLICT`, no warning) rather than guessed. **v0.1 deliberately does
not** compare support/resistance levels or trend structure to backend
data: those remain descriptive, non-authoritative image observations —
support/resistance may legitimately sit far from the current price, and
there is no directly comparable "visual trend" field on the deterministic
Technical Bias engine to equate against.

Warning codes (`19`):

```text
CHART_SYMBOL_DIFFERS_FROM_SELECTED_MARKET
CHART_TIMEFRAME_DIFFERS_FROM_SELECTED_TIMEFRAME
CHART_APPEARS_STALE
CHART_READING_UNAVAILABLE
CHART_CONTEXT_INCOMPLETE
CHART_PRICE_CONFLICTS_WITH_AUTHORITATIVE_DATA
```

Every non-`MATCH` classification carries at least one of these. No raw
provider error ever leaks into a warning. A3/A4 own final Indonesian
public copy.

## Claims policy (`claims.py`)

A narrow, deterministic phrase check — not general NLP — scans
`trend_structure`, every `visible_indicators`/`annotations` observation,
and `limitations` for a fixed prohibited-phrase list (`guaranteed profit`/
`guaranteed buy`/`guaranteed sell`/`win probability`/`probability of
profit`/`validated confidence`/`certain to rise`/`certain to fall`/`pasti
profit`/`pasti naik`/`pasti turun`), each case-insensitive. A short local
negation lookback (24 chars, `not`/`never`/`no`/`bukan`/`tidak`) prevents a
denial (e.g. "this is not guaranteed profit") from being misclassified as
an affirmative claim. A hit maps to `INVALID_RESPONSE`, never silently
dropped. This module is self-contained — it does not import
`app.explanations` — A2 has its own distinct prohibited-phrase list.
Screenshot annotations that pass this check remain labeled
`IMAGE_EXTRACTION` observations; they are never promoted into VSignal's
own interpretation.

## Service behavior (`service.py`)

```text
trusted ChartReviewContext + validated ChartImageInput
        -> build_chart_vision_request()
        -> provider.generate()
        -> ChartReading.model_validate() (strict schema)
        -> validate_chart_reading_claims()
        -> reconcile()
        -> ChartReviewResult
```

Frozen A2A offline-core policy:

```text
MAX_ATTEMPTS    = 1
TIMEOUT_SECONDS = 20.0
```

Deliberately not copied from A1's values: chart vision requests are
heavier than text explanation, A1's own live evidence already showed
Gemini text latency can exceed 10s, and A2B will collect real
vision-latency evidence before this is revised. No second A2A
application-level retry — avoids duplicate image-model cost during initial
vision integration. `ChartReviewService.__init__` fail-fast validates
`timeout_seconds > 0`/`max_attempts >= 1`, mirroring A1A.

On provider failure (`None`, `UNAVAILABLE`; timeout, `TIMEOUT`;
`ChartVisionProviderError`, `PROVIDER_ERROR`; schema violation,
`INVALID_RESPONSE`; claims hit, `INVALID_RESPONSE`), the authoritative
context is never touched and `ai_chart_reading`/`classification` remain
unset — no partial AI prose ever reaches a result. An unexpected ordinary
exception from a provider adapter is caught (never `BaseException`) and
safely converted to a non-retryable `PROVIDER_ERROR`, exactly like A1A's
D70 safety boundary.

## Privacy boundary

No raw image bytes anywhere in `ChartReviewResult`/provenance — only the
SHA-256 `content_digest`. No Gemini interaction/file IDs exist in A2A (A2B
must remain stateless where possible and use `store=false`, mirroring
A1B). Whether user-uploaded chart images themselves are retained is an
A3/A5 decision, not made here.

## No public endpoint yet

A2A adds no `POST /.../chart-review` route and no multipart upload
handler. A3 must design authentication, authorization, per-user isolation,
upload limits, public error redaction, and rate limiting before any upload
surface exists. `test_no_research_package_imported_by_chart_review` and a
scope-audit `git diff` both confirm no route was added.

## Research boundary (unchanged)

```text
R2C = LOCKED / DO NOT RUN
Phase 12B = LOCKED / DO NOT RUN
2025 MODEL PERFORMANCE = UNCONSUMED
2026 EXTERNAL HOLDOUT = UNTOUCHED
```

No module under `app/chart_review/` imports `research`/`ml_model`/
`ml_economic_target`/`r2_dataset`/`r2_model` — enforced by
`test_no_research_package_imported_by_chart_review`
(`tests/chart_review/test_context.py`).

## Offline test strategy

`services/engine/tests/chart_review/` — 96 tests, fully offline (no
network, no Gemini key, no live Binance):

- **Domain/provenance** (`test_models.py`): every `ImageObservation` is
  `source=IMAGE_EXTRACTION`; `authoritative` cannot be constructed `True`;
  models are frozen; `ChartReading` rejects extra fields; frozen version
  constants exact.
- **Image validation** (`test_image.py`): PNG/JPEG/WEBP accepted,
  unsupported MIME/empty/over-limit rejected, the exact 8 MiB boundary
  accepted, digest deterministic and content-sensitive, raw bytes absent
  from repr/error text.
- **Context** (`test_context.py`): symbol/timeframe/open-time/
  feature-version mismatch rejected at construction, naive/non-UTC
  timestamps rejected (including inside `recent_candles`), non-closed
  candle rejected, the research-import structural guard.
- **Reconciliation** (`test_reconciliation.py`): exact `MATCH`; every
  precedence level individually and in combination; the stale rule's exact
  boundary (not stale); the price-conflict rule's exact boundary (not a
  conflict at exactly 1.0 ATR); support/resistance alone never causes
  `DATA_CONFLICT`; a missing/non-finite ATR leaves the comparison
  unavailable rather than guessed; multiple simultaneous issues preserve
  every warning while `classification` still obeys precedence.
- **Service** (`test_service.py`): no provider -> `UNAVAILABLE`; valid
  response -> `AVAILABLE`/`MATCH`; malformed/extra-field response ->
  `INVALID_RESPONSE`; timeout -> `TIMEOUT`; provider error ->
  `PROVIDER_ERROR`; an unexpected ordinary exception safely contained; no
  partial AI reading on any failure path; exactly one attempt under the
  frozen policy; the authoritative snapshot never reflects an
  image-derived value even when the provider reports a wildly different
  price; provider invocation is structurally gated behind successful image
  validation.
- **Claims** (`test_claims.py`): every prohibited phrase rejected, every
  negative-safety-wording example allowed, a safe annotation preserved as
  a labeled `IMAGE_EXTRACTION` observation rather than rejected or
  promoted.

## A2A limitations (deferred to A2B/A3/A7)

1. No concrete vision provider exists yet — A2B implements a real Gemini
   multimodal adapter and collects real vision-latency evidence before any
   revision to `MAX_ATTEMPTS`/`TIMEOUT_SECONDS`.
2. No public upload endpoint, authentication, authorization, per-user
   isolation, upload rate limiting, or public error redaction — all A3.
3. `ChartReviewResult`/`failure_detail` is internal diagnostic
   information; A3's public API must not blindly expose raw internal
   failure details to clients (mirrors A1B's D75 A3 requirement).
4. Provider availability/latency SLOs, monitoring, circuit-breaker
   behavior, provider/model fallback, and load/quota testing remain A7
   requirements before public launch (mirrors A1B's D75 A7 requirement).
5. Whether uploaded chart images are retained, and for how long, is an
   A3/A5 decision not made in A2A.

## Scope discipline

No public FastAPI route; no A2B (concrete provider) started; no frontend;
no DB migration; no user auth; no change to
`services/engine/app/explanations|market_data|features|signals|risk|
persistence|backtest|api/`, `app/main.py`, `app/config.py`,
`services/engine/alembic/`, or `apps/web/`; no accepted research evidence
modified; no historical guard baseline SHA moved; no 2025 model-performance
access; no 2026 access.
