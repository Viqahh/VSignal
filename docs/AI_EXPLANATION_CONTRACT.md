# VSignal AI Explanation & Chart Review Contract (Track A0)

**Status: A0 — DONE / ACCEPTED.** This document remains the frozen A1/A2
contract proposal — every grounding/trust principle below is still
governing and unweakened. Both halves are now fully implemented and
accepted: **A1 — Structured AI Explanation is `DONE / ACCEPTED`**
(**A1A** — the provider-neutral core,
`services/engine/app/explanations/`, `DONE / ACCEPTED`, see
[`docs/A1_STRUCTURED_AI_EXPLANATION.md`](A1_STRUCTURED_AI_EXPLANATION.md);
**A1B** — the concrete Google Gemini `ExplanationProvider` adapter,
`services/engine/app/explanations/gemini*.py`, `DONE / ACCEPTED`, see
[`docs/A1B_GEMINI_PROVIDER.md`](A1B_GEMINI_PROVIDER.md), accepted on
real-provider integration/graceful-failure evidence per D75). **A2 —
Chart Review is `DONE / ACCEPTED`** (**A2A** — the provider-neutral
core + deterministic reconciliation,
`services/engine/app/chart_review/`, `DONE / ACCEPTED`, see
[`docs/A2_CHART_REVIEW.md`](A2_CHART_REVIEW.md); **A2B** — the concrete
Gemini multimodal `ChartVisionProvider` adapter, `DONE / ACCEPTED`, see
[`docs/A2B_GEMINI_VISION_PROVIDER.md`](A2B_GEMINI_VISION_PROVIDER.md),
accepted on real-image Gemini Vision evidence per D82). Both are now
also **publicly orchestrated (A3B3, `DONE / ACCEPTED`, D93)** at
`POST /api/v1/explanations/{symbol}` and
`POST /api/v1/chart-review/{symbol}` — see
[`docs/A3B3_AI_HTTP_ORCHESTRATION.md`](A3B3_AI_HTTP_ORCHESTRATION.md).
None of this implementation history weakens any principle recorded
below; A1A/A1B/A2A/A2B/A3B3 each hardened their own layer strictly
within these frozen rules (exact UTC enforcement, risk-alignment
validation, fact-reference/numeric grounding, sanitized provider-error
containment, and — new in A3B3 — a public-only allowlisted response
model with no `failure_detail` field). See each package's own
`docs/DECISIONS.md` entries (D69–D75, D77–D82, D89–D93) for the full
hardening history.

---

## 1. Grounding principles (frozen, non-negotiable)

```text
LLM is never the source of authoritative numeric market values.
LLM may not change entry/stop/target/indicator numbers.
LLM may not manufacture missing data.
LLM must distinguish observed fact from interpretation.
LLM failure must not break core deterministic analysis.
```

Any future `ExplanationProvider`/`ChartVisionProvider` implementation is
required to enforce these five principles mechanically (schema validation +
numeric-immutability checks), not merely by prompt instruction.

**Numeric grounding is not one rule — it is split by layer, because A1 and
A2 have structurally different sources of truth.** A1 Explanation never
receives numbers from anywhere but the server; A2 Chart Review's entire
purpose is to extract numbers from an image the server did not produce. See
§2 (A1 source of input) and §6 (the split grounding rule) for the precise,
non-conflicting statement of each layer's rule.

## 2. AI Explanation — server-owned `AnalysisContext`, required sections

**A1 Explanation consumes an internal, server-built `AnalysisContext` —
never a client-resubmitted copy of analysis facts.** Per
`docs/PRODUCT_ARCHITECTURE.md` §3 (Authoritative-input trust boundary), the
explanation layer never trusts client-supplied authoritative facts, even
when their JSON shape matches a server response. `ExplanationService`
receives its structured input as an internally-constructed `AnalysisContext`
object — built by the server from the same authoritative sources as
`GET /api/v1/analysis/{symbol}` — not as a public request body a client can
edit. **A3B3 (D93)** now exposes `POST /api/v1/explanations/{symbol}`
publicly, but the client still supplies only `symbol`/`timeframe`; the
server always recomputes/builds `AnalysisContext` itself, exactly as
described here — a client can never submit `AnalysisContext` JSON and
have it trusted (see `docs/PRODUCT_ARCHITECTURE.md` §7 and
`docs/A3B3_AI_HTTP_ORCHESTRATION.md`).

An AI Explanation response is structured prose organized into exactly these
sections — no additional free-form sections, and no numeric prediction
probability in any of them:

```text
Market Context
Why the Technical Bias Exists
Supporting Evidence
Contradicting Evidence
Risk / Invalidation
What Would Change the Interpretation
Data Timestamp / Provider
```

- **Market Context** — plain-language summary of the current market state
  (trend, volatility, recent price action) drawn only from supplied
  `FeatureRow`/candle facts.
- **Why the Technical Bias Exists** — explains the deterministic
  `signals/` rule contributions that produced the current `direction`
  (BUY/SELL/NO_TRADE), in plain language, without adding new indicators or
  rules not present in `contributions`.
- **Supporting Evidence** — cites specific supplied facts consistent with
  the Technical Bias.
- **Contradicting Evidence** — cites specific supplied facts that argue
  against the Technical Bias or urge caution (e.g. RSI extreme, low ADX).
  This section is mandatory even when no strong contradiction exists — in
  that case it states there is no significant contradicting evidence found
  in the supplied facts, never omitted.
- **Risk / Invalidation** — restates the system risk scenario's
  stop/invalidation condition in plain language; never invents a different
  number than the one supplied.
- **What Would Change the Interpretation** — describes, qualitatively, what
  future market behavior would change the Technical Bias (e.g. "a close
  back below EMA50 would weaken the bullish case") — never a probability
  estimate of that happening.
- **Data Timestamp / Provider** — restates the supplied `analysis_open_time`,
  `market_data_as_of`, and provider/source — verbatim, never recomputed.

## 3. Structured contract (illustrative — not frozen field names)

The following is illustrative only; a future A1 implementation must inspect
the actual domain models (`FeatureRow`, `SignalDecision`, `RiskDecision`)
before freezing exact field names and types. The whole object below is the
server-built `AnalysisContext` (§2) — it is never accepted as a
client-supplied request body; `ExplanationService` receives it internally.

```json
{
  "analysis_id": "...",
  "market_snapshot": {
    "authoritative": true,
    "symbol": "...",
    "timeframe": "...",
    "analysis_open_time": "...",
    "market_data_as_of": "...",
    "provider": "BINANCE"
  },
  "technical_analysis": {
    "engine": "trend-baseline-v0.1",
    "feature_version": "features-v0.1",
    "technical_bias": "BUY",
    "technical_score": 5,
    "signal_strength": 62,
    "confidence": null,
    "contributions": [],
    "quality_reasons": []
  },
  "risk_scenario": {
    "engine": "risk-v0.1",
    "status": "AVAILABLE",
    "analysis_price": "...",
    "reference_entry": "...",
    "entry_source": "...",
    "entry_as_of": "...",
    "stop": "...",
    "targets": []
  },
  "ai_explanation": {
    "provider": "...",
    "model": "...",
    "prompt_version": "...",
    "response_schema_version": "...",
    "status": "AVAILABLE",
    "market_context": "...",
    "why_technical_bias_exists": "...",
    "supporting_evidence": [],
    "contradicting_evidence": [],
    "risk_invalidation": "...",
    "what_would_change_interpretation": "...",
    "data_timestamp_provider": "...",
    "limitations": [],
    "latency_ms": null,
    "token_usage": null
  }
}
```

Invariant: `ai_explanation` never duplicates a numeric field from
`market_snapshot`/`technical_analysis`/`risk_scenario` as its own
independent value — if it references a number, it is quoting the supplied
fact, not recomputing or restating a different value.

`confidence` stays `null` throughout — exactly as in the existing
`SignalDecision` domain model — until a future, separately reviewed,
accepted predictive-probability protocol exists (see product spec §11,
Phase 13).

## 4. Chart Review contract

```json
{
  "chart_review_id": "...",
  "authoritative_market_snapshot": {
    "symbol": "...",
    "timeframe": "...",
    "market_data_as_of": "..."
  },
  "ai_chart_reading": {
    "provider": "...",
    "model": "...",
    "prompt_version": "...",
    "response_schema_version": "...",
    "status": "AVAILABLE",
    "source": "IMAGE_EXTRACTION",
    "authoritative": false,
    "visible_symbol": "...",
    "visible_timeframe": "...",
    "visible_price_levels": [],
    "trend_structure": "...",
    "support_resistance_candidates": [],
    "visible_indicators": [],
    "annotations": []
  },
  "reconciliation": {
    "classification": "MATCH",
    "details": "..."
  }
}
```

`reconciliation.classification` is always one of the seven values defined
in `docs/PRODUCT_DECISION_SUPPORT_SPEC.md` §7
(`MATCH`/`SYMBOL_MISMATCH`/`TIMEFRAME_MISMATCH`/`STALE_CHART`/
`UNREADABLE_CHART`/`MISSING_CONTEXT`/`DATA_CONFLICT`). `ai_chart_reading` is
always a separate object from `authoritative_market_snapshot` — the chart
reading never overwrites or is merged into the authoritative snapshot.

Every numeric value inside `ai_chart_reading` (e.g. entries in
`visible_price_levels`) carries `source = IMAGE_EXTRACTION` and
`authoritative = false` at the object level — it is a labeled image-derived
observation, never a backend market fact, and it is reconciled against
`authoritative_market_snapshot` (§6) before any user-facing use. If a
number cannot be reconciled, it remains inside `ai_chart_reading`, still
labeled non-authoritative, and is never promoted into
`authoritative_market_snapshot` or presented as a backend fact.

## 5. Status enum (both AI Explanation and Chart Review)

```text
AVAILABLE          — a valid, schema-conformant response was produced
UNAVAILABLE        — provider not configured / feature disabled
TIMEOUT            — provider did not respond within the bounded timeout
INVALID_RESPONSE   — provider responded but failed schema validation
GROUNDING_FAILURE  — response referenced a fact/number not present in the supplied structured input
PROVIDER_ERROR     — provider returned an explicit error (auth, quota, 5xx, etc.)
```

Any status other than `AVAILABLE` renders as a clear "AI Explanation
unavailable" / "Chart Review unavailable" state in the product, with a
short user-safe reason where appropriate (e.g. "AI is temporarily
unavailable — analysis below is unaffected"). It never blocks or degrades
the deterministic sections of the response (product spec §5,
`docs/PRODUCT_ARCHITECTURE.md` §1 "Graceful AI fallback").

## 6. Numeric grounding rules, split by layer (design requirement for A1/A2)

**A1 Explanation and A2 Chart Review have different, non-conflicting
numeric-grounding rules — they are not one shared rule applied to two
layers.** A1's entire structured input is server-owned (§2), so any number
it mentions must already exist there. A2's entire purpose is to read
numbers out of an image the server did not produce, so those numbers cannot
be pre-supplied — instead they are contained, labeled, and reconciled.

### A1 Explanation — strict grounding

```text
AI Explanation may mention only numeric values already present in the
server-built AnalysisContext.

An unknown/mutated number => GROUNDING_FAILURE.
```

A future implementation must enforce, not merely document, that:

1. Every number the A1 response mentions must be traceable to a number
   present in the `AnalysisContext` sent to the provider (a "grounding
   check").
2. Any AI-emitted number that does not match a supplied fact within a
   defined tolerance is treated as a `GROUNDING_FAILURE`, not silently
   accepted.
3. Schema validation rejects any A1 response that attempts to add fields
   outside the frozen `ai_explanation` shape (no provider-specific fields
   leak into the persisted/returned contract).

### A2 Chart Review — contained, labeled, reconciled numbers

```text
AI-extracted numeric observations from the uploaded image are allowed only
inside ai_chart_reading, carrying source = IMAGE_EXTRACTION and
authoritative = false.

They must never overwrite authoritative market values.

Before user-facing use, extracted numbers must be reconciled against
authoritative backend data where comparable; any material conflict
surfaces as DATA_CONFLICT.

If a number cannot be reconciled, it remains a labeled image-derived
observation and must not be presented as a backend market fact.
```

A2A (`docs/A2_CHART_REVIEW.md`) is this implementation, and enforces, not
merely documents, that:

1. Every numeric field inside `ai_chart_reading` carries `source`/
   `authoritative` (or an equivalent object-level marker) — there is no
   "bare" numeric field that could be mistaken for an authoritative one.
   Enforced by `ImageObservation[T]`'s fixed `Literal` fields, which
   pydantic rejects any attempt to set `authoritative=True` on.
2. Schema validation rejects any A2 response that attempts to add fields
   outside the frozen `ai_chart_reading` shape, or that attempts to write
   directly into `authoritative_market_snapshot`. Enforced by
   `ChartReading`'s `extra=forbid` schema; `AuthoritativeMarketSnapshot` is
   built only from trusted context and has no provider-writable path.
3. The reconciliation step (`docs/PRODUCT_DECISION_SUPPORT_SPEC.md` §7) is
   the only path by which an extracted number's *relationship* to
   authoritative data is expressed (`MATCH`/`DATA_CONFLICT`/etc.) — the
   extracted number itself is never rewritten to equal the authoritative
   value. Enforced by `reconcile()`, which only ever reads a `ChartReading`
   and never mutates it (frozen models).

### Both layers

Future implementation must include tests for numeric mutation/
hallucination in A1 and for authoritative-value overwrite in A2 — these are
design requirements recorded now, not implemented in A0. Do not weaken A1's
strict rule to accommodate A2's — they remain two distinct rules for two
distinct layers.

## 7. Reliability requirements (design requirements for A1/A2)

```text
strict structured output
schema validation
timeout
bounded retries
fallback without AI prose
prompt/version logging
numeric-immutability checks
forbidden unsupported claims
```

"Forbidden unsupported claims" includes, at minimum, every phrase listed in
`docs/PRODUCT_DECISION_SUPPORT_SPEC.md` §1 (guaranteed BUY/SELL, validated
profit probability, validated confidence score, AI knows future price,
proven trading edge, personalized investment advice) and any research
metric listed in §13 (R2B hit rates, Wilson bounds) — schema/prompt design
in A1/A2 must make these structurally difficult for the model to emit, and
grounding checks must reject them if emitted anyway.

## 8. Provider abstraction

```text
ExplanationProvider
ChartVisionProvider
```

No provider (Gemini, OpenAI, or otherwise) is implemented or called in A0.
Implementation candidates sit behind these two interfaces at A1/A2 time; no
vendor-specific type or semantic may appear in the contract above.
