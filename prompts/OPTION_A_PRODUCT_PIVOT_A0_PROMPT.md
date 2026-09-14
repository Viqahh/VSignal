# VSignal — Option A Product Pivot Kickoff Prompt
## Product Track A0 — AI-Assisted Decision-Support Specification

Use **Ponytail FULL**.

Repository:
`Viqahh/VSignal`

Expected starting HEAD:
`8f51add0668ca95de9574359a49c295e10dda4a4`

External review has accepted the Research Decision Checkpoint.

Current accepted research state:

```text
Phase 8  = DONE / ACCEPTED
           NOT_SUPPORTED

R1       = DONE / ACCEPTED

Phase 12A = DONE / ACCEPTED
            NOT_SUPPORTED_FOR_INTERNAL_TEST

Phase 12R = DONE / ACCEPTED
            NOT_SUPPORTED_FOR_INTERNAL_TEST

R2A = DONE / ACCEPTED

R2B = DONE / ACCEPTED
      NOT_SUPPORTED_FOR_ECONOMIC_RESEARCH

Phase 12B = LOCKED / DO NOT RUN
R2C       = LOCKED / DO NOT RUN

2025 MODEL PERFORMANCE = UNCONSUMED
2026 EXTERNAL HOLDOUT  = UNTOUCHED
```

Accepted strategic decision:

```text
Primary:
Option A — pivot VSignal toward AI-assisted decision support

Secondary:
Option C — pause predictive research

Option B:
only under a genuinely new, preregistered, externally reviewed hypothesis
```

This task begins the **product track only**.

Do not start a new predictive experiment.
Do not train a model.
Do not open 2025 predictive-model performance.
Do not access 2026.
Do not begin R2C.
Do not claim profitability or validated predictive edge.

---

# 1. Objective

Create the product/technical specification for VSignal as an:

```text
AI-assisted trading decision-support system
```

not as:

```text
a statistically validated autonomous predictor
a guaranteed signal service
a profitable trading strategy
```

The product may still use deterministic technical analysis, market data,
risk calculations, historical context, and LLM explanation, but every layer
must preserve the distinction between:

```text
OBSERVED DATA
DETERMINISTIC TECHNICAL ANALYSIS
USER-DEFINED SCENARIO / RISK PLAN
LLM EXPLANATION
UNVALIDATED DIRECTIONAL RESEARCH
```

The output of this phase is documentation/specification only.

Do not implement the product yet.

---

# 2. Mandatory reading

Before drafting, read completely:

```text
CLAUDE.md
AGENTS.md
CURRENT_PHASE.md
README.md

docs/RESEARCH_AND_SYSTEM_SPEC.md
docs/RESEARCH_DECISION_CHECKPOINT.md
docs/FEATURE_SPEC.md
docs/SIGNAL_SPEC.md
docs/RISK_SPEC.md
docs/BACKTEST_METHOD.md
docs/PERSISTENCE_SPEC.md
docs/ROADMAP.md
docs/DECISIONS.md
docs/TESTING_STRATEGY.md
```

Review production modules:

```text
services/engine/app/market_data/
services/engine/app/features/
services/engine/app/signals/
services/engine/app/risk/
services/engine/app/persistence/
services/engine/app/backtest/
```

Review current web app structure:

```text
apps/web/
```

Do not change implementation in this phase.

---

# 3. Product positioning contract

Freeze the product positioning:

```text
PRODUCT_POSITIONING_VERSION = "decision-support-v0.1"
```

Canonical product statement:

```text
VSignal helps users inspect market conditions, understand deterministic
technical signals, plan risk, review charts, and keep an auditable analysis
history. AI explains available evidence; it does not independently invent or
guarantee a profitable trading prediction.
```

The product must never imply:

```text
guaranteed BUY/SELL
validated profit probability
validated confidence score
AI knows future price
proven trading edge
investment advice personalized to the user
```

---

# 4. Terminology redesign

Audit the existing product/research terminology and define UI-safe wording.

At minimum distinguish:

## A. Market data

Examples:

```text
Current Price
Candle Time
Timeframe
Volume
Market Data Timestamp
```

## B. Deterministic analysis

Prefer:

```text
Technical Bias
Technical Score
Signal Strength
Trend Structure
Indicator Context
Rule Contributions
Invalidation Conditions
```

Do not call `signal_strength`:

```text
confidence
probability of profit
win probability
```

If the existing deterministic engine returns BUY/SELL/NO_TRADE, UI may display:

```text
Technical Bias: BUY
Technical Bias: SELL
Technical Bias: NO_TRADE
```

and must label it as deterministic technical analysis, not validated prediction.

## C. AI layer

Prefer:

```text
AI Explanation
AI Chart Review
AI Summary
```

Never:

```text
AI Prediction
AI Confidence
AI Guaranteed Signal
```

unless a future accepted predictive protocol explicitly supports such wording.

## D. Risk layer

Prefer:

```text
Scenario Entry
Invalidation / Stop Scenario
Risk Distance
Target Scenarios
Risk-Reward
Position Risk
```

When values originate from the frozen `risk-v0.1` engine, disclose that they
are deterministic scenario outputs, not validated profit targets.

---

# 5. Product capability map

Design the decision-support MVP around the following capability groups.

## Module 1 — Market Overview

Purpose:

```text
show authoritative market state before any interpretation
```

Must include conceptually:

```text
symbol
timeframe
latest closed candle
price context
EMA trend state
RSI
ATR
ADX / DI
Bollinger position/width
volume context
recent returns/volatility
data freshness
provider/source
```

The module must work without LLM availability.

---

## Module 2 — Technical Analysis

Purpose:

```text
expose the existing deterministic Phase 3/4 engine honestly
```

May include:

```text
Technical Bias = BUY / SELL / NO_TRADE
Technical Score
Signal Strength
rule contributions
quality reasons
trend structure
breakout/breakdown state
```

Must include a disclosure equivalent to:

```text
This is deterministic technical analysis from the frozen rule engine.
It is not a validated probability of future profit.
```

Do not modify `trend-baseline-v0.1` in this track.

It remains a historical, transparent analysis engine and benchmark.

---

## Module 3 — Risk Planner

Purpose:

```text
help the user understand trade geometry and scenario risk
```

Separate two concepts:

### System-generated scenario

The existing `risk-v0.1` can provide:

```text
reference entry
structure/ATR stop scenario
2R / 3R / 4R target scenarios
expiry/horizon
risk distance
```

Label these as:

```text
system scenario
```

not predictions.

### User-defined scenario

Future UI should also allow user-entered:

```text
entry
stop
account size
risk %
optional target
```

and calculate:

```text
risk amount
risk distance
R multiple
position-sizing inputs
risk-reward
```

This phase specifies the contract only; do not implement calculator changes.

---

## Module 4 — AI Explanation

This re-opens the previously deferred Phase 9 only as a **decision-support
explanation layer**.

AI receives structured backend facts and explains them.

Freeze these principles:

```text
LLM is never the source of authoritative numeric market values.
LLM may not change entry/stop/target/indicator numbers.
LLM may not manufacture missing data.
LLM must distinguish observed fact from interpretation.
LLM failure must not break core deterministic analysis.
```

Expected explanation sections:

```text
Market Context
Why the Technical Bias Exists
Supporting Evidence
Contradicting Evidence
Risk / Invalidation
What Would Change the Interpretation
Data Timestamp / Provider
```

No free-form prediction probability.

---

## Module 5 — Chart Review

This re-opens previously deferred Phase 10 only as **chart interpretation**.

User may upload a chart screenshot.

AI may extract:

```text
visible symbol
visible timeframe
visible price levels
trend structure
support/resistance candidates
visible indicators
chart annotations
```

Then reconcile, where possible, with authoritative backend market data.

Must detect/report:

```text
symbol mismatch
timeframe mismatch
stale chart
unreadable chart
missing context
conflict with authoritative market data
```

Chart vision must not silently override market data.

No model-derived profitability claim.

---

## Module 6 — Scanner

Future decision-support scanner, not a validated signal feed.

Potential output:

```text
markets matching deterministic conditions
technical-bias changes
breakout candidates
high-ADX markets
volatility changes
watchlist events
```

Do not call it:

```text
profitable signals
high-confidence predictions
```

No scheduled implementation in A0.

---

## Module 7 — Analysis History / Journal

Reuse the auditability philosophy of Phase 6.

Future product history should distinguish:

```text
market snapshot
technical analysis result
risk scenario
AI explanation
chart review
user notes
timestamp/provider/version
```

Never rewrite historical results silently when strategy/model versions change.

---

# 6. User-facing workflow

Define the target MVP workflow.

Recommended:

```text
1. User selects symbol.
2. User selects timeframe / trading style.
3. Backend loads latest CLOSED authoritative candles.
4. Feature engine computes current market state.
5. Deterministic rule engine computes Technical Bias.
6. Risk engine optionally creates a system risk scenario.
7. UI renders authoritative data + deterministic analysis first.
8. User may request AI Explanation.
9. User may upload a chart for AI Chart Review.
10. User may save the analysis to History / Journal.
```

AI must not block steps 1–7.

---

# 7. Map existing reference-product workflows

The original product concept includes:

```text
Analisa Sendiri
Analisa Chart
Signal Harian
Riwayat
```

Create a migration table from old concept to decision-support concept.

Recommended semantic mapping:

```text
Analisa Sendiri
-> Technical Analysis / Market Analysis

Analisa Chart
-> AI Chart Review

Signal Harian
-> Daily Market Scanner / Watchlist
   (not validated signal feed)

Riwayat
-> Analysis History / Journal
```

If Indonesian copy is used, propose clear production labels.

Do not implement UI yet.

---

# 8. API boundary proposal

Design a future API contract, but do not implement it.

Prefer composable endpoints such as:

```text
GET /api/v1/analysis/{symbol}
POST /api/v1/explanations
POST /api/v1/chart-review
POST /api/v1/risk-plans
GET /api/v1/history
```

The exact paths may differ after repository inspection.

For each proposed endpoint specify:

```text
authoritative inputs
authoritative outputs
derived outputs
AI-generated outputs
version metadata
provider metadata
timestamp semantics
error/fallback behavior
```

Important:

AI-generated prose must live in a clearly separate response object from
authoritative numeric values.

---

# 9. Structured explanation contract proposal

Design, but do not implement, a JSON contract equivalent to:

```json
{
  "analysis_id": "...",
  "market_snapshot": {
    "authoritative": true
  },
  "technical_analysis": {
    "engine": "trend-baseline-v0.1",
    "technical_bias": "BUY",
    "signal_strength": 50,
    "confidence": null
  },
  "risk_scenario": {
    "engine": "risk-v0.1"
  },
  "ai_explanation": {
    "provider": "...",
    "model": "...",
    "status": "AVAILABLE",
    "summary": "...",
    "supporting_evidence": [],
    "contradicting_evidence": [],
    "invalidation": "...",
    "limitations": []
  }
}
```

This is illustrative.

Inspect actual domain models before freezing the final proposed contract.

AI must not duplicate authoritative numeric fields as its own source of truth.

---

# 10. LLM provider position

The historical product plan preferred Gemini.

A0 must specify the integration as provider-adapter based.

Recommended product contract:

```text
ExplanationProvider
ChartVisionProvider
```

with implementation candidates such as Gemini/OpenAI behind the interface.

Do not integrate a provider in A0.

Do not put vendor-specific semantics into the domain layer.

Record:

```text
provider
model identifier
prompt version
response schema version
latency
token usage where available
fallback/error status
```

Do not call external AI APIs in this phase.

---

# 11. AI safety / grounding contract

The future explanation layer must be grounded in supplied structured data.

Require:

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

Define at least these statuses:

```text
AVAILABLE
UNAVAILABLE
TIMEOUT
INVALID_RESPONSE
GROUNDING_FAILURE
PROVIDER_ERROR
```

A provider outage must not prevent deterministic analysis from being shown.

---

# 12. Numeric immutability

Define a hard invariant:

```text
Any market price, indicator value, score, risk level, timestamp, provider,
strategy version, or historical statistic displayed as authoritative must
come from backend deterministic data, not from an LLM response.
```

If AI prose refers to a number, it should reference a supplied structured
fact.

Future implementation must test for numeric mutation/hallucination.

---

# 13. Research evidence boundary

The product may show research-status disclosures internally/admin-side, but
must not use failed research evidence as a marketing claim.

Freeze:

```text
R2B NOT_SUPPORTED_FOR_ECONOMIC_RESEARCH
```

Therefore do not expose:

```text
51.38% predictive accuracy
50.51% hit rate
Wilson lower bound
```

as a user-facing selling point.

Those numbers belong to research/audit documentation.

---

# 14. What happens to Phase 9 and Phase 10

A0 should recommend a renamed product-track sequence rather than pretending
the original roadmap remains unchanged.

Proposed product sequence:

```text
A0 — Decision-Support Product Specification
A1 — Structured AI Explanation
A2 — Chart Review / Vision
A3 — Decision-Support API Orchestration
A4 — Product Frontend
A5 — History / Journal
A6 — Daily Scanner
A7 — Production Hardening
```

Map:

```text
old Phase 9  -> A1
old Phase 10 -> A2
old Phase 15 -> A4
old Phase 14 -> A6
old Phase 17 -> A7
```

Phase 13 probability calibration should remain locked/future because there is
no accepted predictive probability model to calibrate.

Do not implement any A1+ phase in this task.

---

# 15. Required architecture decisions

Create explicit decisions for:

```text
authoritative-data-first rendering
closed-candle-only analysis
AI as optional explanation layer
numeric immutability
provider abstraction
versioned prompt/schema
auditability
no predictive-confidence claim
graceful AI fallback
history/version preservation
```

Also state which existing modules are reused unchanged.

---

# 16. Existing-engine reuse inventory

Create a table:

```text
Existing component
Status
Reuse in product?
Product role
Modification allowed?
```

At minimum cover:

```text
Phase 2 market data
Phase 3 features
Phase 4 rule signal
Phase 5 risk
Phase 6 persistence
Phase 7 backtesting
Phase 8/R1 research
Phase 11/12/R2 research code
```

Recommended:

```text
Phase 2/3: reuse directly
Phase 4: reuse as transparent deterministic Technical Bias only
Phase 5: reuse as system risk scenario only
Phase 6: reuse concepts/schema cautiously; product history may require a new
         additive contract rather than forcing AI analysis into signal tables
Phase 7+: research/audit only, not runtime dependency for product UI
```

Do not modify anything yet.

---

# 17. Product-state and research-state separation

Specify that product runtime must not import research experiment packages such
as:

```text
research/ml_model
research/ml_economic_target
research/r2_dataset
research/r2_model
```

The accepted research artifacts remain evidence only.

Product runtime may use frozen production modules under:

```text
services/engine/app/
```

This separation is mandatory.

---

# 18. UX information hierarchy

Define the target order on an analysis page:

```text
A. Market facts
B. Technical Bias
C. Why / contributing indicators
D. Risk scenario
E. Contradictions / limitations
F. AI explanation
G. Chart review, if provided
H. Save to history
```

AI prose should not visually dominate authoritative data.

Do not create frontend components in A0.

---

# 19. Disclosure copy

Propose concise Indonesian UI copy for:

## Technical-analysis disclosure

Example intent:

```text
Analisis teknikal ini dihitung secara deterministik dari data pasar dan
indikator. Ini bukan jaminan hasil atau probabilitas keuntungan.
```

## AI disclosure

Example intent:

```text
Penjelasan AI merangkum data dan hasil analisis yang tersedia. AI tidak
mengubah nilai pasar, level risiko, atau menghasilkan jaminan prediksi.
```

## Chart-review disclosure

Example intent:

```text
Pembacaan chart dari gambar dapat memiliki keterbatasan. Data pasar backend
tetap menjadi sumber angka utama.
```

Refine wording as needed.

---

# 20. Product metrics

A0 should define non-trading product metrics.

Allowed examples:

```text
analysis completion rate
AI explanation availability
AI latency
schema-validation failure rate
chart mismatch rate
save-to-history rate
scanner usage
provider error rate
data freshness failures
```

Do not use:

```text
profitability
win rate
prediction accuracy
```

as primary product KPIs for Option A.

Research metrics remain in research evidence.

---

# 21. Out of scope

A0 must explicitly exclude:

```text
new predictive ML
2025 internal test
2026 holdout
economic strategy research
probability calibration
automated order execution
broker connectivity
portfolio auto-trading
copy trading
financial-advice personalization
provider implementation
frontend implementation
database migration
```

---

# 22. Required documentation

Create:

```text
docs/PRODUCT_DECISION_SUPPORT_SPEC.md
docs/PRODUCT_ARCHITECTURE.md
docs/AI_EXPLANATION_CONTRACT.md
docs/PRODUCT_UX_CONTENT_GUIDE.md
```

Update:

```text
CURRENT_PHASE.md
README.md
docs/ROADMAP.md
docs/DECISIONS.md
```

Save this prompt as:

```text
prompts/OPTION_A_PRODUCT_PIVOT_A0_PROMPT.md
```

Create:

```text
reviews/OPTION_A_A0_REVIEW_CHECKLIST.md
```

---

# 23. Required roadmap state after A0

During work:

```text
A0 = ACTIVE
A1+ = LOCKED
```

After docs are complete:

```text
A0 = REVIEW_PENDING
A1 = LOCKED pending external review
A2+ = LOCKED / FUTURE
```

Research status must remain unchanged:

```text
R2B = DONE / ACCEPTED
      NOT_SUPPORTED_FOR_ECONOMIC_RESEARCH

R2C = LOCKED / DO NOT RUN
Phase 12B = LOCKED / DO NOT RUN

2025 MODEL PERFORMANCE = UNCONSUMED
2026 EXTERNAL HOLDOUT = UNTOUCHED
```

Do not mark A0 DONE before external review.

---

# 24. Acceptance checklist

A0 is ready for review only if documentation clearly answers:

```text
What is VSignal now?
What is it explicitly not?
Which existing engines are runtime dependencies?
Which research artifacts are evidence-only?
What can AI say?
What may AI never change?
How does chart vision reconcile with authoritative data?
How is Technical Bias labeled?
How are risk levels framed?
What is the user workflow?
What API boundaries are proposed?
What happens if AI is unavailable?
What data/version metadata is stored?
What is the product roadmap after the pivot?
What user-facing disclosures are required?
What product KPIs are allowed?
```

---

# 25. Validation

This is docs-only.

Before commit verify:

```bash
git diff -- services/engine/app
git diff -- services/engine/alembic
git diff -- services/engine/research
git diff -- apps/web
```

Expected:

```text
no implementation changes
```

If project policy requires normal validation, run:

```bash
./.venv/bin/ruff check .
./.venv/bin/pytest -q
```

Do not run live Binance or any LLM API.

---

# 26. Git

If scope is clean, create:

```text
docs: specify VSignal decision-support product pivot
```

Push to:

```text
origin/main
```

No amend.
No force push.

Verify CI.

---

# 27. Required final report

Return:

# VSignal Option A Product Pivot A0 Report

## Status
PASS / FAIL

## Product identity
State the accepted proposed product positioning.

## What changed
Explain the shift from prediction-first to decision-support-first.

## Existing engine reuse
Summarize Phase 2–7 reuse and research-only boundaries.

## Product modules
Summarize:
- Market Overview
- Technical Analysis
- Risk Planner
- AI Explanation
- Chart Review
- Scanner
- History / Journal

## Terminology
List user-facing renamed concepts, especially:
- Technical Bias
- Signal Strength vs confidence
- Daily Scanner vs signal feed

## AI contract
Confirm:
- optional layer
- strict structured grounding
- numeric immutability
- provider abstraction
- graceful fallback

## Chart-review contract
Confirm reconciliation and mismatch handling.

## Product roadmap
Show A0–A7 and old-phase mapping.

## Research boundaries
Confirm:
- no new model
- no R2C
- no Phase 12B
- 2025 model performance unconsumed
- 2026 untouched
- no failed research metric used as marketing claim

## Files
List created/updated docs.

## Implementation audit
Confirm no `app/`, `alembic/`, `research/`, or `apps/web/` implementation
changes.

## Git
- full SHA
- message
- push
- working tree

## CI
Exact result.

## Scope
Confirm:
- no model trained
- no LLM API called
- no frontend implemented
- no DB migration
- no 2025 model-performance access
- no 2026 access

End exactly:

`Option A Product Track A0 is ready for external review. VSignal is specified as an AI-assisted decision-support product, no new predictive experiment has been activated, and A1 remains locked pending external approval.`
