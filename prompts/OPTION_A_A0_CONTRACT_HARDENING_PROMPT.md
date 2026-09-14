# VSignal — Option A A0 Contract Hardening Prompt
## Authoritative Input Trust, Risk Entry Source, Chart Numeric Semantics, UX Copy Consistency

Use **Ponytail FULL**.

Repository:
`Viqahh/VSignal`

Starting HEAD:
`31b0273a8dff064a04f42ba40a9e77233045d3ce`

External review found four specification inconsistencies in A0.

The overall Option A product pivot is accepted in principle, but A0 must be
hardened before it is marked DONE / ACCEPTED and before A1 implementation
starts.

This is **documentation/specification hardening only**.

Do NOT:
- implement A1;
- integrate Gemini/OpenAI/any LLM;
- modify `services/engine/app/`;
- modify `apps/web/`;
- add a DB migration;
- train or retune a model;
- run Phase 12B;
- begin R2C;
- access 2025 predictive-model performance;
- access 2026;
- modify accepted research evidence.

---

# 1. Finding A — `/explanations` trust boundary is ambiguous

Current A0 architecture says `POST /api/v1/explanations` may receive:

```text
an analysis_id
OR
the same structured facts returned by GET /api/v1/analysis/{symbol}
```

while also calling those facts "authoritative."

That is unsafe/ambiguous because a normal client can modify re-submitted
numeric fields before sending them back.

A client-supplied copy of:

```text
price
indicator values
technical score
signal strength
entry
stop
targets
timestamps
provider metadata
version metadata
```

must never become authoritative merely because its JSON shape matches the
server response.

## Required correction

Freeze this invariant:

```text
The explanation layer never trusts client-supplied authoritative facts.
```

A future A1/A3 implementation may use exactly one of these patterns:

```text
A. server-owned AnalysisContext passed internally;
B. analysis_id resolved to a server-owned immutable snapshot;
C. cryptographically/server-verifiably signed analysis snapshot;
D. server recomputation from authoritative symbol/timeframe inputs.
```

For A1, prefer the simplest implementation boundary:

```text
ExplanationService consumes an internal server-built AnalysisContext.
```

Do not require a public `/api/v1/explanations` endpoint in A1.

If/when A3 exposes a public endpoint, it must not accept arbitrary
client-authored market/technical/risk numbers as the source of truth.

User inputs may remain user inputs, but they must be clearly classified as
`USER_DEFINED_SCENARIO`, never `AUTHORITATIVE_MARKET_DATA`.

Update `PRODUCT_ARCHITECTURE.md` and related A0 docs accordingly.

---

# 2. Finding B — system risk-scenario entry source is undefined

`risk-v0.1` requires:

```text
evaluate_risk(..., entry_price)
```

and `docs/RISK_SPEC.md` explicitly states:

```text
entry_price is supplied explicitly by the caller

Phase 7:
historical next executable price

future live orchestration:
fresh provider quote
```

The A0 proposed `GET /api/v1/analysis/{symbol}` currently lists:

```text
symbol
timeframe
optional style
```

but also claims it can return a system Risk Scenario.

There is no frozen source for `entry_price` in that endpoint.

Do NOT silently substitute:

```text
analysis candle close
next-bar open
AI-extracted price
client arbitrary price
```

for the live system-scenario entry.

## Required correction

Freeze a product-level entry-source rule.

Preferred A0 contract:

```text
Technical Analysis can be produced from the latest closed candle without a
risk scenario.

A system Risk Scenario is produced only when an authoritative fresh reference
quote is available and explicitly passed as `entry_price` to risk-v0.1.

The response records:
- analysis_price
- reference_entry
- entry_source
- entry_as_of
- market_data/provider metadata

If no suitable authoritative reference quote is available:
risk_scenario.status = UNAVAILABLE_NO_REFERENCE_ENTRY
and Market Overview + Technical Analysis still render normally.
```

Do not invent an execution-deviation cutoff.

Do not modify `risk-v0.1`.

A future quote/orchestration implementation belongs to A3 or another explicitly
approved product component.

Update the proposed analysis API so its risk scenario is optional/statused,
not guaranteed.

---

# 3. Finding C — Chart Review conflicts with global numeric-immutability wording

The A0 Chart Review contract intentionally allows AI vision to extract:

```text
visible price levels
timestamps
indicator values/labels visible in the screenshot
```

These are image-derived observations and are not authoritative.

But `AI_EXPLANATION_CONTRACT.md` currently states globally:

```text
Every number the AI response mentions must be traceable to a number present in
the structured input sent to the provider.
```

That rule works for **A1 text explanation**, but conflicts with **A2 chart
vision**, where the image itself is the source of extracted visible numbers.

## Required correction

Split numeric rules by layer.

### A1 Explanation

Keep strict rule:

```text
AI Explanation may mention only numeric values already supplied in the
server-built AnalysisContext.

An unknown/mutated number => GROUNDING_FAILURE.
```

### A2 Chart Review

Allow:

```text
AI-extracted numeric observations from the uploaded image
```

only inside a clearly non-authoritative object such as:

```text
ai_chart_reading
```

These must carry semantics equivalent to:

```text
source = IMAGE_EXTRACTION
authoritative = false
```

They must never overwrite authoritative market values.

Before user-facing use, extracted numbers must be:

```text
reconciled against authoritative backend data where comparable
```

and any material conflict must surface as:

```text
DATA_CONFLICT
```

If a number cannot be reconciled, it remains a labeled image-derived
observation and must not be presented as a backend market fact.

Do not weaken A1 numeric grounding.

---

# 4. Finding D — UX style rule contradicts mandatory disclosure copy

`PRODUCT_UX_CONTENT_GUIDE.md` currently contains mandatory safety disclosures
using wording such as:

```text
Ini bukan jaminan hasil...
...tidak ... menghasilkan jaminan prediksi.
```

but later says:

```text
Never use the words "jaminan", "pasti", or "profit tervalidasi" anywhere in
product copy.
```

Those two rules contradict each other.

## Required correction

Make the style rule semantic rather than literal.

For example:

```text
Do not use "jaminan", "pasti", "profit tervalidasi", or equivalent language
as an affirmative/promotional claim.

Negative safety/disclosure wording may use those terms when explicitly
denying certainty or guarantees.
```

Keep the disclosures or refine them, but the rules must no longer contradict.

---

# 5. Optional terminology cleanup

Review whether:

```text
quality_reasons
```

should be labeled:

```text
Quality Notes
```

rather than automatically:

```text
Invalidation Conditions
```

because a Phase 4 quality reason is not necessarily a price/action
invalidation condition.

Keep `Risk / Invalidation` for actual risk-scenario invalidation logic.

Do not change backend fields.

---

# 6. Required docs to update

At minimum review/update:

```text
docs/PRODUCT_ARCHITECTURE.md
docs/AI_EXPLANATION_CONTRACT.md
docs/PRODUCT_DECISION_SUPPORT_SPEC.md
docs/PRODUCT_UX_CONTENT_GUIDE.md
reviews/OPTION_A_A0_REVIEW_CHECKLIST.md
```

Update:

```text
CURRENT_PHASE.md
docs/DECISIONS.md
```

only as needed to record the hardening while keeping:

```text
A0 = REVIEW_PENDING
A1 = LOCKED pending external review
```

Do not mark A0 DONE / ACCEPTED yet.

Save this prompt as:

```text
prompts/OPTION_A_A0_CONTRACT_HARDENING_PROMPT.md
```

---

# 7. Required acceptance invariants after hardening

The A0 docs must clearly guarantee:

```text
1. Client JSON cannot become authoritative market/technical/risk data.

2. AI Explanation consumes server-owned/reverified AnalysisContext.

3. risk-v0.1 receives an explicit authoritative reference entry.
   No hidden use of candle close or AI price.

4. Risk Scenario can be unavailable without breaking Technical Analysis.

5. A1 Explanation numeric grounding is strict.

6. A2 Chart Review may extract image numbers only as non-authoritative
   observations that are reconciled before use.

7. AI-extracted chart numbers never overwrite backend values.

8. UX safety language has no self-contradictory literal-word rule.

9. Research packages remain evidence-only.

10. No predictive-confidence/profitability claim is reintroduced.
```

---

# 8. Scope / implementation audit

Expected implementation diffs:

```text
NONE
```

Verify:

```bash
git diff -- services/engine/app
git diff -- services/engine/alembic
git diff -- services/engine/research
git diff -- apps/web
```

Expected empty.

No LLM API call.
No live Binance call required.

Run normal docs/repository CI validation if project policy requires it.

---

# 9. Git

Preferred commit:

```text
docs: harden VSignal A0 product contracts
```

Push to:

```text
origin/main
```

No amend.
No force push.

Verify CI.

---

# 10. Required final report

Return:

# VSignal Option A A0 Contract Hardening Report

## Status
PASS / FAIL

## Authoritative-input trust boundary
Confirm public/client-supplied copies of analysis numbers are never treated as
authoritative.

Describe the server-owned `AnalysisContext` rule.

## Risk-scenario entry source
Confirm:
- risk-v0.1 entry is explicit;
- authoritative fresh reference quote required for system scenario;
- no candle-close substitution;
- no AI-derived entry;
- risk scenario can be unavailable without blocking Technical Analysis;
- entry source/timestamp/provider are recorded.

## A1 numeric grounding
Confirm every AI Explanation number must exist in server-owned structured
input.

## A2 chart numeric semantics
Confirm image-extracted numbers are:
- allowed only as non-authoritative image observations;
- separated from authoritative values;
- reconciled;
- never allowed to overwrite backend data.

## UX copy consistency
Confirm the "jaminan/pasti" rule now prohibits affirmative/promotional claims
rather than contradicting negative safety disclosures.

## Terminology
Confirm quality notes vs actual invalidation conditions are not conflated.

## Product state
Confirm:
```text
A0 = REVIEW_PENDING
A1 = LOCKED pending external review
```

## Research boundaries
Confirm unchanged:
```text
R2B = DONE / ACCEPTED
NOT_SUPPORTED_FOR_ECONOMIC_RESEARCH
R2C = LOCKED / DO NOT RUN
Phase 12B = LOCKED / DO NOT RUN
2025 MODEL PERFORMANCE = UNCONSUMED
2026 EXTERNAL HOLDOUT = UNTOUCHED
```

## Implementation audit
Confirm no implementation changes.

## Git
- full SHA
- message
- push
- working tree

## CI
Exact result.

## Scope
Confirm:
- no model trained;
- no LLM/vision provider integrated;
- no frontend code;
- no DB migration;
- no 2025 model-performance access;
- no 2026 access.

End exactly:

`A0 contract hardening is ready for external review. Authoritative input trust, risk-entry sourcing, AI numeric grounding, chart-number semantics, and UX safety copy are now internally consistent; A1 remains locked pending external approval.`
