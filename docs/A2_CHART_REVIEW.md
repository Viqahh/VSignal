# A2A Chart Review Core (`chart-review-v0.1`)

**Status: A2A — DONE / ACCEPTED (D79). A2 (A2A + A2B) — DONE / ACCEPTED
(D82).** A2A implements the provider-neutral Chart Review domain/
reconciliation core. A concrete vision provider exists behind this
unchanged core as **A2B** (`DONE / ACCEPTED`, D82 — accepted on real-image
Gemini Vision evidence) — see `docs/A2B_GEMINI_VISION_PROVIDER.md`. No
public HTTP endpoint, no frontend, no auth — those belong to A3/A4.
**Two external-review hardening passes applied** — round 1 (image-byte
provider boundary, timestamp validation, sanitized failure details, frozen
version enforcement, screenshot-annotation claims scope) and round 2
(direct `ChartImagePayload` construction can no longer bypass validation,
the authoritative selection must be the exact canonical product universe,
and an unreconcilable current price now surfaces a dedicated
`CHART_PRICE_COMPARISON_UNAVAILABLE` warning instead of a silent
`MATCH`) — accepted after both rounds; see "Acceptance basis (D79)" below
and `docs/DECISIONS.md` for all three decision entries.

```text
A0  = DONE / ACCEPTED
A1  = DONE / ACCEPTED   (A1A + A1B)
A2  = DONE / ACCEPTED   (A2A + A2B; D82)
A2A = DONE / ACCEPTED   (this document; D79)
A2B = DONE / ACCEPTED   (docs/A2B_GEMINI_VISION_PROVIDER.md; D82)
A3  = UNLOCKED / NEXT
A4+ = LOCKED / FUTURE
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
CHART_RECONCILIATION_VERSION  = "chart-reconciliation-v0.2"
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

**Hardened after external review (Finding 4)**: agreement between
`features.feature_version`/`signal.feature_version` was previously
sufficient — both could agree on an unsupported/stale version string and
still pass. Now also enforced: `features.feature_version ==
app.features.models.FEATURE_VERSION`, `signal.feature_version ==
FEATURE_VERSION`, and `signal.strategy_version ==
app.signals.STRATEGY_VERSION`, reusing the canonical production constants
rather than duplicating literal version strings. `app.features.models`/
`app.signals` are not modified by this fix.

**Hardened again after a second external-review pass (Finding 2)**: the
selected `symbol`/`timeframe` themselves were validated only for
cross-object agreement (candle/features/signal all matching each other),
never against the actual supported product universe — a manually
constructed but internally self-consistent trusted-domain object set
(e.g. `symbol="DOGEUSDT"`, `timeframe="D1"`) could pass every prior check.
Worse, `reconciliation._is_stale()` performs a bare
`TIMEFRAME_SECONDS[context.selected_timeframe]` lookup, so an unsupported
timeframe could have escaped as an unhandled `KeyError` at reconciliation
time rather than a clean, early `ChartReviewContextError`. Fixed:
`build_chart_review_context()` now requires `symbol in
app.market_data.symbols.SUPPORTED_SYMBOLS` and `timeframe in
app.market_data.symbols.TIMEFRAME_SECONDS` — the exact canonical product
universe (`BTCUSDT`/`ETHUSDT`/`BNBUSDT`/`SOLUSDT`; `M15`/`H1`/`H4`),
reusing those canonical constants rather than duplicating the literal
sets. This deliberately does **not** call `app.market_data.symbols`'
`validate_symbol()`/`validate_timeframe()` helpers, since those normalize
case/whitespace before checking membership — a lowercase or otherwise
non-canonical authoritative selection must be rejected outright, never
silently normalized after the fact. Because every `ChartReviewContext` a
correctly-written caller ever passes to `reconcile()` was built through
this function, `selected_timeframe` is guaranteed to be a
`TIMEFRAME_SECONDS` key before reconciliation ever runs — the `KeyError`
class of bug is closed structurally, not just tested against.
`app.market_data`/its other modules are not modified by this fix.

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
setting a field. `ImageObservation` also carries `extra="forbid"`
(added after external review, Additional Hardening) — a provider cannot
smuggle in an extra field like `confidence`/`verified` alongside a
legitimate observation; it is rejected as a schema-validation failure
(`INVALID_RESPONSE`), not silently ignored. The raw provider output
schema, `ChartReading` (`extra=forbid`), wraps every extracted
numeric/text field this way:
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

## Image validation and the ephemeral payload (`image.py`)

```text
ALLOWED_CHART_IMAGE_MIME_TYPES = {"image/png", "image/jpeg", "image/webp"}
MAX_CHART_IMAGE_BYTES          = 8 * 1024 * 1024  # 8 MiB
```

**Hardened after external review (Finding 1: the original design discarded
the raw bytes after validation, leaving a future A2B adapter with no image
to actually send).** Two distinct objects now exist deliberately:

- **`ChartImageInput`** — the SAFE metadata envelope
  (`mime_type`/`byte_length`/`content_digest`, SHA-256 hex, deterministic).
  Never holds raw bytes. The only image-derived object that ever crosses
  into `ChartReviewResult`/`ChartReviewProvenance`; always safe to log,
  repr, or serialize.
- **`ChartImagePayload`** — an ephemeral, provider-bound `@dataclass`
  carrying `mime_type: str`, `data: bytes`, and a **derived**
  `envelope: ChartImageInput`. It exists only for the duration of one
  `ChartReviewService.review()` call and is passed to
  `ChartVisionProvider.generate()` as a **second, separate argument** —
  deliberately never merged into the pydantic `ChartVisionProviderRequest`,
  so that request stays safe to serialize while a concrete A2B adapter
  still receives the real bytes it needs to send to a vision API. `data`
  is excluded from the dataclass-generated `__repr__` (and therefore from
  the default `str()`, which falls back to `__repr__`) via
  `field(repr=False)` — a mechanical guarantee, not a comment. No
  base64/other obfuscation is used to "hide" the bytes; they are simply
  never placed on any object that gets printed, logged, or serialized.

`build_chart_image_input(data, *, mime_type)` rejects, in order: a
zero-byte input, an over-limit input, and an unsupported MIME type —
before any provider invocation, and computes `ChartImageInput`'s digest
from the exact bytes passed to it. EXIF and filename metadata are never
inspected or trusted.

**Hardened again after a second external-review pass (Finding 1,
round 2): direct `ChartImagePayload` construction could bypass
validation.** `ChartImagePayload.envelope` was previously a plain
constructor field, so `ChartImagePayload(envelope=..., data=...)` let a
caller supply an envelope describing bytes other than `data` — the
statement "provider invocation structurally happens only after
validation" was not mechanically true. Fixed: `envelope` is now
`field(init=False)` — **not a constructor parameter at all** — and is
always derived inside `__post_init__`, which calls
`build_chart_image_input(self.data, mime_type=self.mime_type)` and
assigns the result via `object.__setattr__` (required since the dataclass
is frozen). `__post_init__` runs unconditionally on every construction
path — direct (`ChartImagePayload(mime_type=..., data=...)`) and via the
builder (`build_chart_image_payload(data, *, mime_type)`, now a thin
one-line wrapper) alike — so validation and digest/length derivation
cannot be skipped or forged by either path. `ChartImageInput` also gained
`extra="forbid"`.

`ChartReviewService.review()` only ever accepts a `ChartImagePayload` —
since every construction path validates and self-derives its envelope
from its own bytes, the provider is structurally invoked only after
validation succeeds, and `request.image`'s digest/length are guaranteed
to describe the exact bytes the provider receives via `payload.data` —
never a caller-chosen value for different bytes. `payload` (and its
bytes) is discarded at the end of the call — never stored, returned, or
persisted; only `payload.envelope` reaches provenance/results.

## Provider abstraction (`provider.py`, `prompt.py`)

```python
class ChartVisionProvider(Protocol):
    async def generate(
        self, request: ChartVisionProviderRequest, payload: ChartImagePayload
    ) -> ChartVisionProviderResponse: ...
```

Provider-neutral, `async`, separate from A1's `ExplanationProvider` by
design — A2 has a distinct contract, not A1's "every number must already
exist in backend facts" numeric-grounding rule (image extraction is
inherently new, non-authoritative information). `ChartVisionProviderRequest`
carries only: frozen contract/prompt/schema versions, positioning
constraints, the `ChartImageInput` envelope (metadata only, no bytes),
optional non-binding `user_selected_symbol`/`user_selected_timeframe`
hints, and the required output-section list — it is deliberately **not**
where the raw image lives (see above); `generate()`'s separate `payload`
argument carries the actual bytes a concrete A2B adapter needs. No Gemini
SDK, no OpenAI, no Anthropic, no image-generation SDK, no OCR library is
imported by this package — no live provider exists in A2A.
`ChartVisionProviderError` (`message`, `retryable`) is the adapter-facing
exception, analogous to A1A's `ProviderError`.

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
guessed). `normalize_visible_timeframe()` accepts only the explicit aliases for the
expanded v2 domain (`1m`/`5m`/`15m`/`30m`/`1h`/`4h`/`1D`) plus the
canonical forms themselves. Audited against every supported timeframe:
`"D"`, `"W"` and TradingView's minute-count forms such as `"60"` are
**not** accepted and are a documented coverage gap, not a defect -- no
reading has been observed returning them, and mapping them without
evidence is the guessing this contract forbids.

### Chart display aliases — contract extension, `chart-reconciliation-v0.2`

> **Requires PM approval.** This is the one accepted-invariant change in
> this revision. It is isolated in a single commit and bumps
> `CHART_RECONCILIATION_VERSION` from `v0.1` to `v0.2`. Nothing else in
> the A2A contract moves.

**Why.** Formatting normalization alone can never equate a vendor's
*instrument description* with a canonical ticker. A production XAUUSD/H1
review returned `visible_symbol = "Gold Spot / U.S. Dollar"`, which
normalizes to `"GOLDSPOTU.S.DOLLAR"`; that lost to `SYMBOL_MISMATCH` in
the precedence order and so **hid a genuine `STALE_CHART` finding** on a
chart that was, in fact, the selected instrument.

**What.** `resolve_visible_symbol()` wraps — and does not alter —
`normalize_visible_symbol()`:

1. normalize formatting (the accepted v0.1 behaviour, unchanged);
2. if the result is already a canonical market, return it;
3. otherwise look it up by **exact key** in the closed
   `CHART_DISPLAY_ALIASES` registry;
4. otherwise return the normalized string unmapped, so a genuinely
   different instrument stays a genuine `SYMBOL_MISMATCH`.

`CHART_DISPLAY_ALIASES` is built at import from exactly two closed,
evidence-backed sources, and from nothing else:

- `_OBSERVED_CHART_DISPLAY_NAMES`, display strings actually observed
  identifying a canonical market on a real chart, each carrying the
  observation that justifies it;
- the engine's own declared `InstrumentSpec.display_name`, **only where
  that label explicitly carries the instrument's ticker**
  (`_carries_its_ticker()`).

That second gate matters. A generic internal display name is a UI
description, not chart identity evidence: `"S&P 500"`, `"Dow Jones
Industrial Average"`, `"WTI Crude Oil"` and `"Brent Crude Oil"` could
each equally denote a different venue or product variant -- a future, a
CFD, a different index calculation -- so none of them is admitted and
all four stay unmapped. `"Gold (XAU/USD)"`, `"Silver (XAG/USD)"` and
`"Nasdaq 100 (US100)"` spell out their instrument and are admitted. The
gate is a provenance check on our own labels before they enter the
registry, never a way of matching a chart string: lookups remain
exact-key only.

**An alias asserts instrument identity only.** It says nothing about the
source feed, the venue, or price equivalence. The authoritative snapshot
keeps its own provider and prices, which reconciliation never rewrites.

Fail-closed import checks, raising `ChartAliasRegistryError` (a
`RuntimeError`, deliberately **not** an `assert`, which `python -O`
would strip in exactly the deployment where the guard matters): every
alias resolves to a canonical market; no alias collides with a canonical
market id; no key maps to two different instruments; a declared display
name that normalizes onto a *different* market is a hard error rather
than a silent equivalence. A registry that cannot be built safely fails
service startup.

**What this deliberately does not do.** No substring test, no similarity
score, no pattern parsing, and no broad family alias. `"Gold Spot /
U.S. Dollar"` resolves because that exact string was observed;
`"Gold"`, `"Gold Futures"`, `"GOLD/USD"`, `"XAU"` and `"GLD"` resolve to
nothing at all. `EXCHANGE:TICKER` forms such as `"OANDA:XAUUSD"` are
**not** parsed — no such form has been observed, and prefix-stripping
would be exactly the guessing this registry exists to avoid. Both are
pinned by tests.

**MISSING_CONTEXT minimum bar (corrected after external review, Finding
2)**: the reading must supply a visible symbol, a visible timeframe, a
**visible timestamp**, and either a visible current price or at least one
visible price level. An absent visible timestamp is itself part of this
minimum bar — the A2A spec explicitly freezes this: "an absent visible
timestamp contributes to `MISSING_CONTEXT` and is never guessed." Without
a timestamp, staleness/current-price reconciliation cannot be performed at
all, so the reading is `MISSING_CONTEXT` rather than silently `MATCH`
(the original v0.1 implementation incorrectly excluded the timestamp from
this minimum bar and returned `MATCH`; fixed).

**`ChartReading.visible_timestamp` must be exactly UTC (Finding 2)**: a
naive datetime or one at a non-zero UTC offset is rejected at
schema-validation time (a pydantic `field_validator` on `ChartReading`,
`utcoffset() != timedelta(0)`) — before it can ever reach `reconcile()`
and risk an unsafe naive-vs-aware datetime comparison. This surfaces as a
normal `INVALID_RESPONSE` (sanitized, see Error/failure handling below),
never a crash, never an escaped exception.

**`STALE_CHART` rule (v0.1 freeze)**:

```text
STALE_AFTER_BARS = 2

chart visible timestamp < latest authoritative closed-candle open_time
                          - 2 * selected timeframe duration
=> STALE_CHART
```

Strict `<` — exact-boundary equality is **not** stale (covered directly by
`test_exact_boundary_is_not_stale`). Comparison is UTC-only; a timestamp is
never inferred/guessed when absent (and, per the corrected minimum bar
above, an absent timestamp is `MISSING_CONTEXT` before this rule is ever
reached in `reconcile()`'s own flow — the helper still guards against
`None` independently for safe, direct unit testing).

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
the comparison is **not performed**. **v0.1 deliberately does not**
compare support/resistance levels or trend structure to backend data:
those remain descriptive, non-authoritative image observations —
support/resistance may legitimately sit far from the current price, and
there is no directly comparable "visual trend" field on the deterministic
Technical Bias engine to equate against.

**Hardened after external review (Finding 3)**: when the comparison could
not be performed, the original implementation silently returned "no
conflict" — a `MATCH` with no warning at all, indistinguishable from a
genuinely verified match. This overloaded a single `False`/absent-warning
signal to mean both "compared and consistent" and "could not compare",
violating the A2A spec's own explicit rule ("do not invent one; preserve
a warning" / "do not perform this conflict check; record that the
comparison was unavailable"). Fixed: the internal comparison now resolves
one of four explicit outcomes (`reconciliation._PriceComparison`:
`NOT_APPLICABLE` — no `visible_current_price` supplied, so no warning is
manufactured merely because the comparison is inapplicable; `NO_CONFLICT`
— compared, within tolerance; `CONFLICT` — compared, exceeds tolerance;
`UNAVAILABLE` — could not be safely executed at all). `UNAVAILABLE`
surfaces a new warning, `CHART_PRICE_COMPARISON_UNAVAILABLE`, alongside
whatever `classification` the existing frozen precedence produces (no new
classification value was added). **A result of `classification=MATCH`,
`warnings=("CHART_PRICE_COMPARISON_UNAVAILABLE",)` means: no mismatch or
conflict was detected by the checks that *could* run, but current-price
consistency was specifically NOT verified — future A4 UI work must not
render this as a fully verified match**, e.g. it should surface the
warning rather than a bare "matched" indicator.

Warning codes (`19`, +1 in this hardening pass):

```text
CHART_SYMBOL_DIFFERS_FROM_SELECTED_MARKET
CHART_TIMEFRAME_DIFFERS_FROM_SELECTED_TIMEFRAME
CHART_APPEARS_STALE
CHART_READING_UNAVAILABLE
CHART_CONTEXT_INCOMPLETE
CHART_PRICE_CONFLICTS_WITH_AUTHORITATIVE_DATA
CHART_PRICE_COMPARISON_UNAVAILABLE
```

Every non-`MATCH` classification carries at least one of these; `MATCH`
may also legitimately carry `CHART_PRICE_COMPARISON_UNAVAILABLE`. No raw
provider error ever leaks into a warning. A3/A4 own final Indonesian
public copy.

## Claims policy (`claims.py`)

A narrow, deterministic phrase check — not general NLP — for a fixed
prohibited-phrase list (`guaranteed profit`/`guaranteed buy`/`guaranteed
sell`/`win probability`/`probability of profit`/`validated confidence`/
`certain to rise`/`certain to fall`/`pasti profit`/`pasti naik`/`pasti
turun`), each case-insensitive. A short local negation lookback (24 chars,
`not`/`never`/`no`/`bukan`/`tidak`) prevents a denial (e.g. "this is not
guaranteed profit") from being misclassified as an affirmative claim. This
module is self-contained — it does not import `app.explanations` — A2 has
its own distinct prohibited-phrase list.

**Scope corrected after external review (Finding 5)**: only `trend_structure`
and `limitations` — the provider's own interpretive judgment — are
scanned. `visible_indicators` and `annotations` are **never** scanned:
they are literal chart-visible content (labels/text/annotations the
provider claims to have read directly off the screenshot), not the
provider's own recommendation or claim. Rejecting the whole response for a
literal, user-drawn "win probability 95%" annotation would both
misattribute the claim to VSignal and destroy a legitimate, correctly
non-authoritative observation. Such content is preserved verbatim, stays
`source=IMAGE_EXTRACTION`/`authoritative=False`, and — independently of
this module — is never read by `reconcile()` at all and can never be
promoted into `trend_structure`, the authoritative snapshot, Technical
Bias, or reconciliation interpretation (`authoritative=True` remains
mechanically impossible on any `ImageObservation`, enforced by pydantic).
A hit on `trend_structure`/`limitations` still maps to `INVALID_RESPONSE`,
with a fixed sanitized `failure_detail` — never the matched phrase or any
provider prose (see Error/failure handling below).

## Service behavior (`service.py`)

```text
trusted ChartReviewContext + validated ChartImagePayload
        -> build_chart_vision_request()          (byte-free request)
        -> provider.generate(request, payload)   (payload carries the real bytes)
        -> ChartReading.model_validate() (strict schema)
        -> validate_chart_reading_claims()
        -> reconcile()
        -> ChartReviewResult
```

D164 production reliability policy:

```text
MAX_ATTEMPTS    = 1
TIMEOUT_SECONDS = 42.0
```

The Gemini adapter owns one primary/fallback sequence (20s + 1s + 20s),
while ChartReviewService retains one outer attempt. The same validated image
and authoritative context are reused, and schema/claim/reconciliation
failures never trigger fallback. See `docs/D164_GEMINI_RELIABILITY.md`.

On provider failure (`None`, `UNAVAILABLE`; timeout, `TIMEOUT`;
`ChartVisionProviderError`, `PROVIDER_ERROR`; schema violation,
`INVALID_RESPONSE`; claims hit, `INVALID_RESPONSE`), the authoritative
context is never touched and `ai_chart_reading`/`classification` remain
unset — no partial AI prose ever reaches a result (mechanically enforced —
see "Result status invariants" below). An unexpected ordinary exception
from a provider adapter is caught (never `BaseException`) and safely
converted to a non-retryable `PROVIDER_ERROR`, exactly like A1A's D70
safety boundary.

### Error/failure-detail handling (hardened after external review, Finding 3)

The original implementation stored `str(exc)`/`f"...{exc!r}"`/raw
`pydantic.ValidationError` text directly in `failure_detail` — a concrete
SDK exception can embed request/response bodies or internal IDs, and
`ValidationError` echoes back the raw (possibly provider-supplied) input
value it rejected. Both are unacceptable: A2A must never trust or relay
arbitrary provider/exception/validation content. `failure_detail` is now
always one of a small, fixed set of sanitized strings — mechanically
enforced by `models.FailureDetail`, a pydantic `Literal` type, so
`ChartReviewResult` construction itself fails if any future code path ever
tries to store a different string:

```text
UNAVAILABLE      -> failure_detail = None
TIMEOUT          -> failure_detail = None
PROVIDER_ERROR   -> "provider produced no response"  (no provider_error at all)
                     "chart vision provider error"    (any ChartVisionProviderError
                                                        or unexpected ordinary exception)
INVALID_RESPONSE -> "invalid chart vision response"              (schema validation failure)
                     "chart vision response violates content policy"  (claims hit)
```

The unexpected-exception branch in `_generate_with_retry()` no longer
embeds `repr(exc)` into the `ChartVisionProviderError` it raises — the
message is a fixed, generic string, since `review()` maps every
`PROVIDER_ERROR` cause to the same fixed detail regardless of content.
A future A2B may add its own provider-specific sanitized error
classification, analogous to A1B's status-code mapping — but A2A itself
must never trust arbitrary provider exception messages.

### Result status invariants (mechanical model validation)

`ChartReviewResult` carries a `model_validator(mode="after")`: an
`AVAILABLE` result must have both `ai_chart_reading` and `classification`
set; every other status must have both unset. This is enforced at
construction time by pydantic, not merely by service-code convention —
`ChartReviewService` itself would fail loudly (a `ValidationError`, caught
nowhere, since this is an internal invariant bug class) if it ever tried
to construct an invalid combination.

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

`services/engine/tests/chart_review/` — 149 tests, fully offline (no
network, no Gemini key, no live Binance). In addition to the coverage
below, the second external-review hardening pass added: direct
`ChartImagePayload(mime_type=..., data=...)` construction proven to still
reject empty/over-limit/unsupported-MIME bytes, `envelope` proven to be
rejected as a constructor keyword argument at all (`TypeError`, not a
validation error), and its digest/length proven always derived from the
payload's own actual bytes; an unsupported selected symbol/timeframe (even
when internally self-consistent across candle/features/signal) and a
lowercase/non-canonical selection both proven rejected at context-build
time, the four canonical symbols and three canonical timeframes proven
accepted, and an unsupported timeframe proven never able to reach
`reconcile()`'s `TIMEFRAME_SECONDS` lookup; every `CHART_PRICE_
COMPARISON_UNAVAILABLE` trigger (no exact reference candle, a recent-
candle match with no ATR at that time, `atr14=None`/non-finite/`<= 0`)
proven to surface the warning rather than silently return `MATCH` with no
warning, the exact-boundary/no-conflict/support-resistance-alone cases
proven to carry no such warning, and an end-to-end test proving the bytes
a fake provider actually receives hash/length exactly to `request.image`:

- **Domain/provenance** (`test_models.py`): every `ImageObservation` is
  `source=IMAGE_EXTRACTION`; `authoritative` cannot be constructed `True`
  (mechanically impossible); `ImageObservation`/`ChartReading` reject extra
  fields (`confidence`/`verified` smuggling, incl. nested inside
  `ChartReading`); models are frozen; frozen version constants exact;
  `visible_timestamp` rejects a naive or non-zero-UTC-offset datetime at
  schema-validation time (never reaches `reconcile()`); `ChartReviewResult`
  status invariants (`AVAILABLE` requires `ai_chart_reading`+
  `classification`, every other status forbids both) and the
  `FailureDetail` fixed-`Literal` type are proven to reject an invalid
  construction.
- **Image validation** (`test_image.py`): PNG/JPEG/WEBP accepted,
  unsupported MIME/empty/over-limit rejected, the exact 8 MiB boundary
  accepted, digest deterministic and content-sensitive, raw bytes absent
  from `ChartImageInput` repr/error text; `ChartImagePayload`'s bytes are
  accessible via `.data` but absent from its `repr()`/`str()`, and its
  `envelope` matches `build_chart_image_input()`'s own output byte-for-byte.
- **Context** (`test_context.py`): symbol/timeframe/open-time/
  feature-version mismatch rejected at construction, naive/non-UTC
  timestamps rejected (including inside `recent_candles`), non-closed
  candle rejected, the research-import structural guard, an unsupported
  `feature_version`/`strategy_version` rejected even when internally
  self-consistent, and the accepted frozen production versions pass.
- **Reconciliation** (`test_reconciliation.py`): exact `MATCH`; every
  precedence level individually and in combination; an absent visible
  timestamp is `MISSING_CONTEXT` (not a guessed stale/silent match); the
  stale rule's exact boundary (not stale); the price-conflict rule's exact
  boundary (not a conflict at exactly 1.0 ATR); support/resistance alone
  never causes `DATA_CONFLICT`; a missing/non-finite ATR leaves the
  comparison unavailable rather than guessed; multiple simultaneous issues
  preserve every warning while `classification` still obeys precedence.
- **Service** (`test_service.py`): no provider -> `UNAVAILABLE`; valid
  response -> `AVAILABLE`/`MATCH`; malformed/extra-field response ->
  `INVALID_RESPONSE`; timeout -> `TIMEOUT`; provider error ->
  `PROVIDER_ERROR`; an unexpected ordinary exception safely contained; no
  partial AI reading on any failure path; exactly one attempt under the
  frozen policy; the authoritative snapshot never reflects an
  image-derived value; provider invocation is structurally gated behind
  successful image validation; **actual image bytes reach the fake
  provider** (`resource.received_bytes`); a sentinel byte marker is proven
  absent from request/payload repr, request JSON serialization, and result
  repr/JSON/provenance; sentinel-secret tests prove a `ChartVisionProviderError`
  message, an unexpected exception's text, and a `ValidationError`'s
  rejected input value can none of them appear anywhere in `failure_detail`
  or `repr(result)` — every failure path yields only the fixed sanitized
  string.
- **Claims** (`test_claims.py`): every prohibited phrase rejected in
  `trend_structure`/`limitations`, every negative-safety-wording example
  allowed; a literal screenshot `annotations`/`visible_indicators`
  observation containing a prohibited phrase (e.g. `"win probability
  95%"`) is proven preserved verbatim, non-authoritative, and does **not**
  cause `INVALID_RESPONSE`, while the same phrase in `trend_structure`
  (the provider's own interpretation) is still rejected.

## Acceptance basis (D79)

A2A was externally accepted after two hardening rounds (D77, D78) on the
strength of the accepted guarantees this document describes:

- every image-derived observation remains mechanically
  `source=IMAGE_EXTRACTION`/`authoritative=False`;
- authoritative backend data (`AuthoritativeMarketSnapshot`) and AI image
  observations (`ai_chart_reading`) remain structurally separate, never
  flattened;
- raw chart bytes reach the provider only through the ephemeral
  `ChartImagePayload`, whose metadata is derived from its own actual
  bytes on every normal construction path and cannot accept a
  caller-supplied envelope;
- raw image bytes never enter `ChartReviewResult`/provenance/request
  serialization/error surfaces;
- the canonical production symbol/timeframe universe is enforced at
  `build_chart_review_context()`, never silently normalized;
- frozen `FEATURE_VERSION`/`STRATEGY_VERSION` remain enforced;
- image-visible timestamps require exact UTC;
- the seven reconciliation classifications and their precedence order are
  exact and unchanged;
- `STALE_AFTER_BARS=2` (strict `<`) and
  `CURRENT_PRICE_CONFLICT_ATR_MULTIPLIER=1.0` (strict `>`) are frozen;
- current-price reconciliation distinguishes `NOT_APPLICABLE`/
  `NO_CONFLICT`/`CONFLICT`/`UNAVAILABLE`, surfacing
  `CHART_PRICE_COMPARISON_UNAVAILABLE` rather than a silent unverified
  `MATCH`;
- screenshot annotations/visible-indicator labels remain literal,
  non-authoritative image observations, never scanned as claims;
- `failure_detail` is always one of a small fixed, sanitized set;
- a provider failure can never mutate or replace authoritative market
  data;
- A2A contains no concrete Gemini provider, public upload endpoint, auth,
  frontend, DB migration, or research integration.

**This acceptance proves the provider-neutral domain, the privacy
boundary, non-authoritative image semantics, deterministic
reconciliation, and safe failure behavior. It does NOT prove:**

- **Gemini Vision correctness** — no concrete vision model has been
  exercised;
- **real screenshot extraction accuracy** — every test uses a
  deterministic fake `ChartVisionProvider`;
- **real-provider latency/reliability** — `MAX_ATTEMPTS=1`/
  `TIMEOUT_SECONDS=20.0` are a frozen placeholder policy, not evidence;
- **public upload security** — no upload endpoint exists yet;
- **multi-user isolation** — no auth/per-user boundary exists yet.

These remained A2B (concrete provider + real vision-latency evidence) and
A3/A7 (public orchestration, upload security, auth, SLOs, monitoring,
fallback, load testing) responsibilities as of A2A's own acceptance
(D79) — see "A2A limitations" below. **A2B has since been accepted (D82,
2026-09-19)** on real-image Gemini Vision evidence; see
`docs/A2B_GEMINI_VISION_PROVIDER.md` and `docs/DECISIONS.md` D82 for what
that acceptance does and does not prove. Public upload security,
authentication, per-user isolation, provider SLOs, and load/quota testing
remain A3/A7.

## A2A limitations (deferred to A2B/A3/A7)

*(as of A2A's own acceptance, D79 — see the note above for A2B's
subsequent D82 acceptance)*

1. **A2B now exists** (`REVIEW_PENDING` at the time of A2A's acceptance,
   later `DONE / ACCEPTED` per D82; see
   `docs/A2B_GEMINI_VISION_PROVIDER.md`) as a real Gemini multimodal
   adapter, offline-implemented and offline-tested only — no live Gemini
   request had been made yet, and real vision-latency evidence needed to
   be collected (via a separately authorized live smoke) before any
   revision to `MAX_ATTEMPTS`/`TIMEOUT_SECONDS`. **A2A's own acceptance
   (D79) does not evaluate Gemini Vision output quality in any way** — that
   evidence was later collected and evaluated separately under A2B's own
   acceptance (D82), which did not require or trigger any revision to
   `MAX_ATTEMPTS`/`TIMEOUT_SECONDS`.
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

*(as of A2A's own acceptance, D79 — A2B, including its concrete provider,
has since been implemented and accepted per D82)*

No public FastAPI route; no frontend;
no DB migration; no user auth; no change to
`services/engine/app/explanations|market_data|features|signals|risk|
persistence|backtest|api/`, `app/main.py`, `app/config.py`,
`services/engine/alembic/`, or `apps/web/`; no accepted research evidence
modified; no historical guard baseline SHA moved; no 2025 model-performance
access; no 2026 access.

## D163G.3 capability-aware market parity

Chart Review now acquires its server-owned context through the accepted
seven-timeframe crypto analysis path or the evidence-driven cross-asset OHLC
path. Its selectable universe is derived from genuine verified OHLC evidence:
Crypto, the four Forex majors, XAUUSD, XAGUSD and NDX expose M1 through D1;
SPX and DJI expose D1 only. WTIUSD/BRENTUSD remain excluded because their
accepted data is reference-only, and DAX40 remains unavailable.

The normalized context preserves authoritative symbol, timeframe, latest
close, provider, technical facts and observation identity. Date-keyed
cross-asset D1 bars stay dates; no UTC instant is invented. Image extraction
remains non-authoritative, freshness and mismatch reconciliation remain
fail-closed, and successful results retain the existing signed History
capture lifecycle. D163G.3 made no provider probe, evidence, Gemini retry,
Scanner, risk, or A10 change and remains `IMPLEMENTED / REVIEW_PENDING`.
