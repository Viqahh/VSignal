# VSignal — Option A Product Track A2A Prompt
## Provider-Neutral AI Chart Review Core + Deterministic Reconciliation

Use **Ponytail FULL**.

Repository:
`Viqahh/VSignal`

Starting reviewed HEAD:
`3e1f684667997e5161d64809550914072c905598`

Accepted project state:

```text
A0  = DONE / ACCEPTED
A1  = DONE / ACCEPTED
A1A = DONE / ACCEPTED
A1B = DONE / ACCEPTED
A2  = UNLOCKED / NEXT
A3–A7 = LOCKED / FUTURE
```

Research state remains unchanged:

```text
R2C = LOCKED / DO NOT RUN
Phase 12B = LOCKED / DO NOT RUN
2025 MODEL PERFORMANCE = UNCONSUMED
2026 EXTERNAL HOLDOUT = UNTOUCHED
```

This task begins **A2 — AI Chart Review / Vision**.

Split A2 into two reviewed slices:

```text
A2A = provider-neutral Chart Review domain + reconciliation core (THIS TASK)
A2B = concrete Gemini multimodal/image adapter + real vision smoke (LOCKED)
```

Do NOT start A2B in this task.

The final product target remains a public multi-user application, but A2A is
an internal domain/core slice only. Public upload/API/auth wiring belongs to
A3/A4 and is not implemented here.

---

# 1. Product contract

A2 reopens the old deferred Chart Vision phase under the accepted product
positioning:

```text
AI Chart Review
```

Never:

```text
AI Prediction
AI Confidence
Guaranteed Signal
```

A chart screenshot is **user-provided, non-authoritative input**.

The AI may extract visible chart information, but it can NEVER overwrite
VSignal's authoritative backend market data.

Every image-derived observation must be explicitly labeled:

```text
source = IMAGE_EXTRACTION
authoritative = false
```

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

Do not rename, merge, or add user-facing classification values in A2A.

---

# 2. A2A scope

Implement a provider-neutral package under:

```text
services/engine/app/chart_review/
```

Recommended modules:

```text
__init__.py
models.py
context.py
provider.py
reconciliation.py
service.py
prompt.py
```

Exact file boundaries may differ if cleaner.

A2A must contain:
- immutable domain models;
- a server-owned reconciliation context;
- structured provider request/response contract;
- deterministic reconciliation logic;
- service orchestration;
- offline tests;
- no Gemini SDK;
- no network;
- no public route;
- no DB migration.

Do not reuse A1's strict "all numbers must already exist in backend facts"
numeric rule for image extraction. A2 intentionally has a distinct contract.

---

# 3. Frozen A2A identities

Freeze explicit version constants:

```text
CHART_REVIEW_CONTEXT_VERSION = "chart-review-context-v0.1"
CHART_READING_SCHEMA_VERSION = "chart-reading-schema-v0.1"
CHART_REVIEW_CONTRACT_VERSION = "chart-review-v0.1"
CHART_RECONCILIATION_VERSION = "chart-reconciliation-v0.1"
CHART_REVIEW_PROMPT_VERSION = "chart-review-prompt-v0.1"
```

If naming differs, document the exact equivalents and keep them stable.

All final results must carry version provenance.

---

# 4. Server-owned authoritative context

Create an immutable internal context built from trusted production-domain
objects only.

The authoritative side must be constructed from existing runtime objects under:

```text
app.market_data
app.features
app.signals
```

Do not import research packages.

The context should contain at minimum:

```text
selected_symbol
selected_timeframe

latest closed authoritative candle
market_data_provider
market_data_as_of

FeatureRow for the same symbol/timeframe/open_time
Technical Signal / Technical Bias for the same analysis row

optional recent authoritative candle window sufficient for reconciliation
```

Validate mechanically:
- exact symbol alignment;
- exact timeframe alignment;
- exact analysis open-time alignment;
- feature version alignment;
- strategy version alignment;
- timestamps timezone-aware UTC;
- latest candle is closed according to the existing production contract.

Do not let provider/image-extracted values construct or mutate this
authoritative context.

No client JSON deserializer for authoritative market facts.

---

# 5. Image-derived observation model

Define strict immutable models for chart observations.

Every image-derived numeric/text observation must preserve explicit provenance.

Recommended generic model shape:

```text
ImageObservation[T]:
    value: T
    source: Literal["IMAGE_EXTRACTION"] = "IMAGE_EXTRACTION"
    authoritative: Literal[False] = False
```

Do not allow callers/providers to set:

```text
authoritative = true
```

Suggested structured ChartReading fields:

```text
readable
visible_symbol
visible_timeframe
visible_timestamp

visible_current_price
visible_price_levels

trend_structure
support_candidates
resistance_candidates
visible_indicators
annotations

limitations
```

Use nullable/empty fields rather than inventing information.

Do not require the provider to extract every field.

`visible_price_levels`, support, resistance, indicator values, and timestamps
are observations from the image only.

They must NEVER be copied into authoritative market-data objects.

---

# 6. Structured provider abstraction

Create a provider-neutral async Protocol, analogous in spirit to A1A but
separate from the A1 ExplanationProvider.

Example:

```text
ChartVisionProvider.generate(request) -> ChartVisionProviderResponse
```

The request contains:
- frozen contract/prompt/schema versions;
- an image payload/reference abstraction suitable for A2B;
- optional user-selected symbol/timeframe labels;
- exact required structured-output schema;
- no authoritative research metrics.

A2A must not import:
- google.genai
- OpenAI
- Anthropic
- image-generation SDKs
- external OCR libraries

No live provider in A2A.

---

# 7. Image input envelope

Create a provider-neutral image envelope, for example:

```text
ChartImageInput
```

At minimum:

```text
mime_type
byte_length
content_digest
```

Do NOT persist raw image bytes in A2A domain results.

A2A may accept bytes into the internal service/provider request boundary, but:
- raw bytes must not appear in repr;
- raw bytes must not appear in error text;
- raw bytes must not appear in result provenance;
- use SHA-256 or equivalent deterministic digest for identity/audit.

Freeze allowed MIME types for chart screenshots:

```text
image/png
image/jpeg
image/webp
```

Reject unsupported MIME types before provider invocation.

Freeze a conservative internal A2 screenshot limit:

```text
MAX_CHART_IMAGE_BYTES = 8 * 1024 * 1024
```

This is deliberately below Gemini's current inline multimodal request ceiling
and gives future A3 upload handling bounded memory behavior.

Reject:
- zero-byte input;
- over-limit input;
- unsupported MIME.

Do not inspect EXIF or trust image filename metadata.

---

# 8. Provider output schema

Provider output must be strict Pydantic with:

```text
extra = forbid
```

It must return only the structured chart reading, not a reconciled authoritative
answer.

The provider must NOT decide final reconciliation status.

The provider must NOT emit:
- confidence probability;
- win rate;
- expected profit;
- predicted future price;
- guaranteed BUY/SELL;
- backend-authoritative fields.

The provider may report extraction uncertainty/limitations qualitatively, but
do not create numeric "AI confidence."

---

# 9. Reconciliation result model

The final A2A service result must keep the two information sources structurally
separate:

```text
authoritative_market_snapshot
ai_chart_reading
reconciliation
```

Never flatten them into one merged price/symbol/timeframe object.

The result should include at minimum:

```text
status
classification
warnings
authoritative_market_snapshot
ai_chart_reading
provenance
```

Recommended service statuses:

```text
AVAILABLE
UNAVAILABLE
TIMEOUT
INVALID_RESPONSE
PROVIDER_ERROR
```

Do not reuse `GROUNDING_FAILURE` for valid image-derived numbers merely because
they differ from backend numbers; disagreement belongs to reconciliation
classification such as `DATA_CONFLICT`.

Provider failure must not damage or mutate authoritative context.

---

# 10. Deterministic reconciliation — classification precedence

Implement one deterministic, documented precedence order so the same inputs
always produce the same classification.

Recommended precedence:

```text
1. UNREADABLE_CHART
2. MISSING_CONTEXT
3. SYMBOL_MISMATCH
4. TIMEFRAME_MISMATCH
5. STALE_CHART
6. DATA_CONFLICT
7. MATCH
```

Rationale:
- unreadable/missing-context means later comparisons are not trustworthy;
- identity mismatches precede freshness/content comparisons;
- freshness precedes semantic price/trend consistency;
- MATCH only after every applicable check passes.

If multiple problems exist, preserve all detected warnings/reasons, while the
top-level classification uses the precedence above.

Do not silently correct the image reading.

---

# 11. UNREADABLE_CHART

Classify `UNREADABLE_CHART` when the provider explicitly reports that it could
not obtain a usable chart reading.

Examples:
- screenshot is not a chart;
- image is too blurred/cropped for any meaningful extraction;
- provider returns `readable = false`.

Do not invent missing context to avoid this classification.

---

# 12. MISSING_CONTEXT

Classify `MISSING_CONTEXT` when the image is readable but lacks enough visible
chart context for meaningful reconciliation.

At minimum, the chart reading must provide enough image-visible context to
identify:
- symbol;
- timeframe;
- a price axis/current-price or usable visible price information.

The user-selected symbol/timeframe may help the product know what the user
intended, but must NOT be silently treated as if the AI actually saw those
labels in the image.

If the image itself lacks them, surface the missing-context warning.

---

# 13. SYMBOL_MISMATCH

Normalize only safe display aliases/case/formatting required by the existing
product symbol universe.

Current supported authoritative symbols remain:

```text
BTCUSDT
ETHUSDT
BNBUSDT
SOLUSDT
```

Examples that may normalize:

```text
btc/usdt -> BTCUSDT
BTC-USDT -> BTCUSDT
```

Do not fuzzy-map unrelated symbols.

If the image-visible symbol differs from the server-selected authoritative
symbol after safe normalization:

```text
SYMBOL_MISMATCH
```

Never switch authoritative market data to the AI-read symbol silently.

---

# 14. TIMEFRAME_MISMATCH

Normalize only explicit timeframe aliases:

```text
15m -> M15
1h  -> H1
4h  -> H4
```

Current supported timeframes remain:

```text
M15
H1
H4
```

If image-visible timeframe differs from server-selected authoritative
timeframe after safe normalization:

```text
TIMEFRAME_MISMATCH
```

Never silently switch the authoritative analysis timeframe.

---

# 15. STALE_CHART policy

The A0 contract says a chart materially older than authoritative market data
must be classified `STALE_CHART`, but does not freeze a numeric tolerance.

A2A must therefore freeze and document an explicit v0.1 rule rather than leave
"materially older" subjective.

Use:

```text
STALE_AFTER_BARS = 2
```

Interpretation:

```text
chart visible timestamp < latest authoritative closed-candle open_time
                          - 2 * selected timeframe duration
```

=> `STALE_CHART`.

Rules:
- timestamp comparison is UTC only;
- do not infer a timestamp if the provider did not read one;
- absent visible timestamp should contribute to `MISSING_CONTEXT`, not be
  guessed;
- equality at the exact boundary must be covered by tests and documented.

If existing accepted docs already define a different deterministic threshold,
follow the accepted docs instead and report the conflict before implementing.

---

# 16. DATA_CONFLICT policy

Do NOT compare every support/resistance level to the latest candle close:
support/resistance may legitimately be far from the current price.

A2A `DATA_CONFLICT` v0.1 should be limited to evidence that can be compared
meaningfully and deterministically.

At minimum compare:

### A. Visible current/last price

If the AI extracted a chart "current price" / last-price marker, compare it to
the authoritative close corresponding to the chart-visible timestamp when
that timestamp resolves to an available authoritative candle.

If no exact chart-time candle is available inside the supplied authoritative
window, do not invent one; preserve a warning and classify according to the
other checks.

Freeze a tolerance expressed in ATR, not an arbitrary profit threshold:

```text
CURRENT_PRICE_CONFLICT_ATR_MULTIPLIER = 1.0
```

A material conflict exists when:

```text
abs(image_visible_current_price - authoritative_reference_close)
    > authoritative_atr14_at_reference_time * 1.0
```

If ATR is unavailable/not finite/not positive, do not perform this conflict
check; record that the comparison was unavailable.

### B. Trend structure

Only compare a provider-enumerated broad trend descriptor against an
authoritative deterministic trend descriptor if the authoritative production
engine exposes a directly comparable concept.

Do NOT equate "Technical Bias BUY/SELL/NO_TRADE" automatically with visual
trend unless the existing deterministic engine has a clearly equivalent
trend field.

If there is no semantically exact comparison available, leave visual trend as
a non-authoritative observation and do not manufacture `DATA_CONFLICT`.

### C. Support/resistance

Do not mark `DATA_CONFLICT` simply because image-extracted support/resistance
differs from backend close/EMA.

Those levels remain descriptive image observations in A2A v0.1.

Document this conservative boundary.

---

# 17. Authoritative market snapshot

Create a result snapshot built only from trusted backend context.

At minimum include:

```text
symbol
timeframe
latest_closed_candle_open_time
latest_close
market_data_provider
market_data_as_of
feature_version
strategy_version
Technical Bias
```

Only include additional authoritative numeric fields actually present in the
trusted context.

Do not include A2 image-derived values in this object.

---

# 18. AI chart reading

The `ai_chart_reading` result object must preserve:
- extracted observations;
- `source = IMAGE_EXTRACTION`;
- `authoritative = false`;
- provider/model metadata;
- image digest;
- chart-reading schema/prompt version;
- provider limitations.

Do not call these values:
- verified price;
- current market price;
- authoritative support;
- confirmed signal.

---

# 19. Warnings

Every non-MATCH classification must produce at least one user-surfaceable
warning code/message.

Warnings should be deterministic and safe.

Examples in internal English contract form:

```text
CHART_SYMBOL_DIFFERS_FROM_SELECTED_MARKET
CHART_TIMEFRAME_DIFFERS_FROM_SELECTED_TIMEFRAME
CHART_APPEARS_STALE
CHART_READING_UNAVAILABLE
CHART_CONTEXT_INCOMPLETE
CHART_PRICE_CONFLICTS_WITH_AUTHORITATIVE_DATA
```

Do not leak raw provider errors.

A3/A4 will own final Indonesian public copy.

---

# 20. No AI profitability claims

Add a narrow chart-review claims validator or structural schema restrictions
that reject provider prose/annotations containing clear prohibited product
claims such as:

```text
guaranteed profit
guaranteed buy
guaranteed sell
win probability
probability of profit
validated confidence
certain to rise/fall
pasti profit
pasti naik
pasti turun
```

Do not attempt general NLP classification.

Negative safety wording remains allowed.

Image annotations visible in the screenshot are observations, not VSignal's own
claim. Preserve them as labeled extracted annotations if needed, but do not
promote them into VSignal interpretation.

---

# 21. Service behavior

Recommended internal flow:

```text
trusted ChartReviewContext
+ validated ChartImageInput
        ↓
build provider request
        ↓
provider.generate()
        ↓
strict provider schema validation
        ↓
claim/content safety checks
        ↓
deterministic reconciliation
        ↓
ChartReviewResult
```

Provider unavailable/failure:

```text
authoritative context remains intact
chart review result safely reports non-available AI layer
no escaped ordinary provider exception
```

Use a bounded timeout/retry abstraction, but do NOT copy A1's values blindly
without review.

For A2A offline core, freeze:

```text
MAX_ATTEMPTS = 1
TIMEOUT_SECONDS = 20.0
```

Rationale:
- chart vision requests are heavier than text explanation;
- A1 live evidence already showed Gemini text latency can exceed 10s;
- A2B will collect real vision latency evidence before acceptance;
- no second A2A application-level retry yet, avoiding duplicate image-model
  cost during initial vision integration.

A2B may revise this only on real-provider evidence and external review.

---

# 22. Privacy boundary

A2A results/provenance must not contain raw image bytes.

The image digest may be retained.

No Gemini interaction/file IDs exist in A2A.

A2B must later remain stateless where possible and use `store=false`.

A3/A5 will define whether user-uploaded chart images themselves are retained.
Do not decide/persist that in A2A.

---

# 23. No public endpoint yet

Do NOT add:

```text
POST /api/.../chart-review
multipart upload routes
```

in A2A.

A3 must design:
- authentication;
- authorization;
- per-user isolation;
- upload limits;
- public error redaction;
- rate limiting.

A2A is internal service/domain only.

---

# 24. Research boundary

A2A runtime MUST NOT import:

```text
services/engine/research/
```

Do not expose:
- R2B hit rates;
- Wilson bounds;
- model predictions;
- Phase 12 research outputs;
- backtest profitability.

Retain:

```text
R2C = LOCKED / DO NOT RUN
Phase 12B = LOCKED / DO NOT RUN
2025 MODEL PERFORMANCE = UNCONSUMED
2026 EXTERNAL HOLDOUT = UNTOUCHED
```

---

# 25. Offline tests

Create focused tests under:

```text
services/engine/tests/chart_review/
```

Cover at minimum:

## Domain / provenance
- all image-derived observations are `source=IMAGE_EXTRACTION`;
- `authoritative` cannot become true;
- immutable models;
- extra fields forbidden;
- raw bytes absent from repr/results/provenance;
- image SHA-256 deterministic.

## Image validation
- PNG accepted;
- JPEG accepted;
- WEBP accepted;
- unsupported MIME rejected;
- empty input rejected;
- exactly 8 MiB boundary accepted;
- >8 MiB rejected.

## Context
- symbol mismatch rejected at context construction;
- timeframe mismatch rejected;
- open-time mismatch rejected;
- naive/non-UTC timestamps rejected;
- research imports structurally absent.

## Reconciliation
- exact MATCH;
- unreadable precedence;
- missing-context precedence;
- symbol mismatch;
- timeframe mismatch;
- stale chart;
- stale exact-boundary behavior;
- current-price conflict >1 ATR;
- exactly 1 ATR is not conflict if the rule is strict `>`;
- support/resistance alone never causes conflict;
- no ATR => price conflict comparison unavailable, not guessed;
- multiple issues preserve all warnings while top-level classification obeys
  precedence.

## Provider/service
- no provider => UNAVAILABLE;
- strict provider schema validation;
- malformed response => INVALID_RESPONSE;
- provider timeout => TIMEOUT;
- provider error => PROVIDER_ERROR;
- unexpected ordinary exception safely contained;
- no partial provider prose on failure;
- provider is invoked only after image validation succeeds;
- one attempt only under frozen A2A policy.

## Claims
- affirmative guaranteed-profit/prediction claims rejected;
- obvious negative safety wording allowed;
- screenshot annotation is preserved as image-derived observation but not
  promoted into authoritative interpretation.

No network.
No Gemini key.
No live Binance.

---

# 26. A2A documentation

Create:

```text
docs/A2_CHART_REVIEW.md
reviews/OPTION_A_A2A_REVIEW_CHECKLIST.md
```

Update:

```text
CURRENT_PHASE.md
docs/ROADMAP.md
docs/PRODUCT_DECISION_SUPPORT_SPEC.md
docs/PRODUCT_ARCHITECTURE.md
docs/AI_EXPLANATION_CONTRACT.md
docs/DECISIONS.md
docs/TESTING_STRATEGY.md
README.md
```

only as needed to make the executable A2A contract explicit.

Save this prompt as:

```text
prompts/OPTION_A_A2A_CHART_REVIEW_CORE_PROMPT.md
```

Before external review, state:

```text
A2  = ACTIVE
A2A = REVIEW_PENDING
A2B = LOCKED
A3+ = LOCKED / FUTURE
```

Do not mark A2 accepted yet.

---

# 27. Scope audit

Expected executable changes:

```text
services/engine/app/chart_review/
services/engine/tests/chart_review/
```

Expected docs/prompt/review changes as listed above.

Expected unchanged:

```text
services/engine/app/explanations/
services/engine/app/market_data/
services/engine/app/features/
services/engine/app/signals/
services/engine/app/risk/
services/engine/app/persistence/
services/engine/app/backtest/
services/engine/app/api/
services/engine/app/main.py
services/engine/app/config.py

services/engine/alembic/
services/engine/research/*/results/
apps/web/
```

If A2A needs to import existing production domain models, import them without
modifying their implementations.

Historical research guard baseline SHAs remain unchanged.

---

# 28. Validation

Run:

```bash
cd services/engine
./.venv/bin/ruff check .
./.venv/bin/pytest -q tests/chart_review
./.venv/bin/pytest -q
```

Normal CI:
- no Gemini key;
- no network;
- no live Binance.

---

# 29. Git

Create one separate A2A commit on top of:

```text
3e1f684667997e5161d64809550914072c905598
```

Preferred message:

```text
feat: add VSignal chart review core
```

No amend.
No force push.

Push to:

```text
origin/main
```

Verify CI.

---

# 30. Required final report

Return:

# VSignal A2A Chart Review Core Report

## Status
PASS / FAIL

## Phase state
Confirm:

```text
A0  = DONE / ACCEPTED
A1  = DONE / ACCEPTED
A2  = ACTIVE
A2A = REVIEW_PENDING
A2B = LOCKED
```

## Versions
List all frozen A2A version constants.

## Domain boundary
Explain authoritative backend context vs image-derived observations.

## Image validation
Report MIME allowlist, size limit, digest behavior, and raw-byte handling.

## Provider abstraction
Confirm provider-neutral only; no Gemini SDK/network.

## Reconciliation
Report exact classification values, precedence, stale rule, and price-conflict
rule.

## Safety
Confirm no profitability/confidence/prediction claims are promoted.

## Failure behavior
Confirm provider failure cannot corrupt/break deterministic authoritative data.

## Tests
Report focused chart-review tests, full local engine suite, ruff, and exact CI.

## Scope
Confirm no changes to A1, frozen Phase 2–7 engines, API/main/config, DB/Alembic,
web, accepted research results, 2025 predictive performance, or 2026 holdout.

## Git
- full SHA
- commit message
- push
- clean working tree

## Deferred
Confirm:
- A2B is locked;
- no public upload endpoint;
- no auth/frontend/DB;
- A3 will own trusted public orchestration/upload/auth boundary;
- A7 retains provider reliability/SLO/fallback/load requirements.

End exactly:

`A2A is ready for external review. Image-derived chart observations are mechanically non-authoritative, reconciliation against trusted backend data is deterministic and explicit, no public upload surface exists yet, and A2B remains locked pending external approval.`
