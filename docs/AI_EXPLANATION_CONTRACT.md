# VSignal AI Explanation & Chart Review Contract (Track A0)

**Status: A0 — REVIEW_PENDING.** This is a structured-contract proposal
only. No LLM/vision provider is called, integrated, or configured to
produce this document; no `ExplanationProvider`/`ChartVisionProvider`
implementation exists yet. This contract governs the future A1 (Structured
AI Explanation) and A2 (Chart Review / Vision) product tracks.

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

## 2. AI Explanation — required sections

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
before freezing exact field names and types.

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
    "entry": "...",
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

## 6. Numeric immutability enforcement (design requirement for A1/A2)

A future implementation must enforce, not merely document, that:

1. Every number the AI response mentions must be traceable to a number
   present in the structured input sent to the provider (a "grounding
   check").
2. Any AI-emitted number that does not match a supplied fact within a
   defined tolerance is treated as a `GROUNDING_FAILURE`, not silently
   accepted.
3. Schema validation rejects any AI response that attempts to add fields
   outside the frozen `ai_explanation`/`ai_chart_reading` shape (no
   provider-specific fields leak into the persisted/returned contract).
4. Future implementation must include tests for numeric mutation/
   hallucination — this is a design requirement recorded now, not
   implemented in A0.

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
