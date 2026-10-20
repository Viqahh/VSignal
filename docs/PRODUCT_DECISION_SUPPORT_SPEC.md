# VSignal Product Decision-Support Specification (`decision-support-v0.1`)

**Status: A0 — REVIEW_PENDING.** Documentation/specification only. No frontend,
no LLM provider integration, no database migration, and no model
training/retuning happened while producing this document. This spec follows
the accepted [Research Decision Checkpoint](RESEARCH_DECISION_CHECKPOINT.md)
recommendation: **Primary — Option A** (pivot to AI-assisted decision
support), **Secondary — Option C** (pause predictive research). Option B
(a genuinely new predictive hypothesis) remains available only under a
separate, preregistered, externally reviewed protocol.

```text
PRODUCT_POSITIONING_VERSION = "decision-support-v0.1"
```

---

## 1. Canonical product statement

> VSignal helps users inspect market conditions, understand deterministic
> technical signals, plan risk, review charts, and keep an auditable
> analysis history. AI explains available evidence; it does not
> independently invent or guarantee a profitable trading prediction.

VSignal is an **AI-assisted trading decision-support system**.

VSignal is **not**:

- a statistically validated autonomous predictor;
- a guaranteed signal service;
- a profitable trading strategy;
- investment advice personalized to the user.

The product must never imply, in any surface (UI copy, marketing, API
response, AI prose):

```text
guaranteed BUY/SELL
validated profit probability
validated confidence score
AI knows future price
proven trading edge
investment advice personalized to the user
```

This constraint exists because every accepted VSignal predictive research
result to date is negative or statistically inconclusive: `baseline-eval-v0.2`
= `NOT_SUPPORTED`; Phase 12A/12R = `NOT_SUPPORTED_FOR_INTERNAL_TEST`; R2B =
`NOT_SUPPORTED_FOR_ECONOMIC_RESEARCH` (gate criterion C failed). See
[§13](#13-research-evidence-boundary).

## 2. The five information layers

Every product surface must preserve the distinction between five kinds of
information, and never blend them into one undifferentiated "the app says":

```text
OBSERVED DATA                — market_data/ candles, timestamps, provider
DETERMINISTIC TECHNICAL ANALYSIS — features/ + signals/ + risk/ outputs
USER-DEFINED SCENARIO / RISK PLAN — user-entered entry/stop/size/target
LLM EXPLANATION               — AI prose summarizing the above
UNVALIDATED DIRECTIONAL RESEARCH — R2B and any future predictive-model output
```

The fifth layer (unvalidated directional research) is **not** part of this
product's user-facing surface at all in A0–A7. It exists only as internal
research/audit documentation (`docs/R2_PREDICTIVE_MODEL_DEVELOPMENT.md`,
`services/engine/research/`) and must never be exposed as a feature, score,
or claim in the product UI or API unless a future, separately reviewed
predictive protocol is accepted for that purpose.

## 3. Terminology redesign

### A. Market data (observed fact — never interpreted)

```text
Current Price
Candle Time
Timeframe
Volume
Market Data Timestamp
```

### B. Deterministic analysis (rule engine output — not validated prediction)

Prefer:

```text
Technical Bias        (was: "signal" / "prediction")
Technical Score        (was: raw_score / technical_score, shown as-is)
Signal Strength        (0-100 deterministic rule-quality score)
Trend Structure
Indicator Context
Rule Contributions
Quality Notes          (was: quality_reasons — see note below)
```

**`quality_reasons` is labeled "Quality Notes," never "Invalidation
Conditions."** `services/engine/app/signals/` `quality_reasons`
(`FEATURES_NOT_READY`/`SCORE_BELOW_BUY_SELL_THRESHOLD`/
`RSI_EXTREME_REDUCED_CANDIDATE`) explains why Phase 4's rule engine reduced
or withheld a directional call at generation time — it is a statement about
the *deterministic scoring process itself*, not a price/action condition
that would invalidate an already-open scenario. "Invalidation Conditions"
is reserved exclusively for the system Risk Scenario's actual stop/
invalidation logic (Module 3, `risk-v0.1`'s stop price and the AI
Explanation's "Risk / Invalidation" section, `docs/AI_EXPLANATION_CONTRACT.md`
§2) — conflating the two would misrepresent a scoring caveat as a tradeable
invalidation trigger.

`services/engine/app/signals/` (`trend-baseline-v0.1`) already emits
`direction` (BUY/SELL/NO_TRADE), `technical_score`, `signal_strength`
(0-100), and `confidence` (always `None` in Phase 4 — the field exists in
the domain model but is never populated). The product must:

- display `direction` as **"Technical Bias: BUY / SELL / NO_TRADE"**, never
  as "Signal: BUY" or "Prediction: BUY";
- display `signal_strength` as **"Signal Strength"**, never as
  "Confidence," "Win Probability," or "Probability of Profit";
- always render the disclosure in [§6.2](#module-2--technical-analysis)
  alongside any Technical Bias value.

Forbidden relabeling of `signal_strength`:

```text
confidence
probability of profit
win probability
```

### C. AI layer (explanation of evidence — never a source of numbers)

Prefer:

```text
AI Explanation
AI Chart Review
AI Summary
```

Never (unless a future, separately accepted predictive protocol explicitly
supports it):

```text
AI Prediction
AI Confidence
AI Guaranteed Signal
```

### D. Risk layer (scenario geometry — never a profit guarantee)

Prefer:

```text
Scenario Entry
Invalidation / Stop Scenario
Risk Distance
Target Scenarios
Risk-Reward
Position Risk
```

`services/engine/app/risk/` (`risk-v0.1`) outputs a deterministic **system
scenario** (entry, structure/ATR-based stop, TP1/TP2/TP3 at 2R/3R/4R, risk
distance, expiry/horizon) — the product must disclose these are deterministic
scenario outputs computed from the frozen `risk-v0.1` engine, never validated
profit targets.

## 4. Product capability modules

### Module 1 — Market Overview

**Purpose:** show authoritative market state before any interpretation.
Must work without LLM availability (no AI dependency).

Conceptual content: symbol, timeframe, latest closed candle, price context,
EMA trend state, RSI, ATR, ADX/DI, Bollinger position/width, volume context,
recent returns/volatility, data freshness, provider/source.

Backing engine: `services/engine/app/market_data/` (candles, provider =
Binance Spot) + `services/engine/app/features/` (`features-v0.1`,
`FeatureRow` — see [`docs/PRODUCT_ARCHITECTURE.md`](PRODUCT_ARCHITECTURE.md)
for the full reuse table).

### Module 2 — Technical Analysis

**Purpose:** expose the existing deterministic Phase 3/4 engine honestly.

May include: `Technical Bias = BUY / SELL / NO_TRADE`, Technical Score,
Signal Strength, rule contributions, quality reasons, trend structure,
breakout/breakdown state — all taken verbatim from
`services/engine/app/signals/` (`trend-baseline-v0.1`).

**Mandatory disclosure** (see
[`docs/PRODUCT_UX_CONTENT_GUIDE.md`](PRODUCT_UX_CONTENT_GUIDE.md) for the
Indonesian copy):

> This is deterministic technical analysis from the frozen rule engine. It
> is not a validated probability of future profit.

`trend-baseline-v0.1` is not modified in Track A. It remains a historical,
transparent, externally-reviewed-as-`NOT_SUPPORTED` analysis engine and
benchmark — the product uses it as a transparent rule display, not as a
claim of edge.

### Module 3 — Risk Planner

**Purpose:** help the user understand trade geometry and scenario risk.
Two distinct concepts, never merged:

**System-generated scenario** — from `risk-v0.1`: reference entry,
structure/ATR stop scenario, 2R/3R/4R target scenarios, expiry/horizon, risk
distance. Labeled **"system scenario,"** never "prediction." **Produced
only from an authoritative fresh reference quote, never a silent
substitution** (`risk-v0.1` requires an explicit `entry_price`;
`docs/RISK_SPEC.md` — the caller supplies it, `risk-v0.1` never invents
one). Technical Analysis renders fully from the latest closed candle with
or without a system scenario; when no authoritative reference quote is
available, the scenario is marked
`risk_scenario.status = UNAVAILABLE_NO_REFERENCE_ENTRY` rather than
silently substituting the analysis candle's close, the next-bar open, an
AI-extracted price, or an arbitrary client-supplied price. Full contract:
[`docs/PRODUCT_ARCHITECTURE.md`](PRODUCT_ARCHITECTURE.md) §4.

**User-defined scenario** (future UI, contract only in A0) — user-entered
entry, stop, account size, risk %, optional target, explicitly classified
`USER_DEFINED_SCENARIO` and never merged with `AUTHORITATIVE_MARKET_DATA`
([`docs/PRODUCT_ARCHITECTURE.md`](PRODUCT_ARCHITECTURE.md) §3); the product
computes risk amount, risk distance, R multiple, position-sizing inputs,
and risk-reward from these user inputs. No calculator implementation
happens in A0.

### Module 4 — AI Explanation (reopens deferred Phase 9, renamed A1)

AI receives **structured backend facts** and explains them — it is never the
source of authoritative numeric values. **Those facts are a server-owned
`AnalysisContext`, never a client-resubmitted copy** — the explanation
layer never trusts client-supplied authoritative facts merely because their
JSON shape matches a server response
([`docs/PRODUCT_ARCHITECTURE.md`](PRODUCT_ARCHITECTURE.md) §3). A1 requires
no public explanation-triggering endpoint for this reason. Full contract:
[`docs/AI_EXPLANATION_CONTRACT.md`](AI_EXPLANATION_CONTRACT.md).

Frozen principles:

```text
LLM is never the source of authoritative numeric market values.
LLM may not change entry/stop/target/indicator numbers.
LLM may not manufacture missing data.
LLM must distinguish observed fact from interpretation.
LLM failure must not break core deterministic analysis.
```

Expected explanation sections: Market Context; Why the Technical Bias
Exists; Supporting Evidence; Contradicting Evidence; Risk / Invalidation;
What Would Change the Interpretation; Data Timestamp / Provider. No
free-form prediction probability.

### Module 5 — Chart Review (reopens deferred Phase 10, renamed A2)

User uploads a chart screenshot. AI may extract: visible symbol, visible
timeframe, visible price levels, trend structure, support/resistance
candidates, visible indicators, chart annotations. **Every extracted number
exists only as a labeled, non-authoritative image observation
(`source = IMAGE_EXTRACTION`, `authoritative = false`) — this is a
different, and deliberately looser, numeric rule than Module 4's strict A1
grounding rule** (`docs/AI_EXPLANATION_CONTRACT.md` §6): A2 numbers come
from the image itself, not from server-supplied facts, so they cannot be
pre-validated against a structured input the way A1's can. They are then
**reconciled** against authoritative backend market data and never allowed
to overwrite it. Full reconciliation contract:
[§7](#7-chart-review-reconciliation-contract) below and
[`docs/AI_EXPLANATION_CONTRACT.md`](AI_EXPLANATION_CONTRACT.md) §4/§6.

Must detect/report: symbol mismatch, timeframe mismatch, stale chart,
unreadable chart, missing context, conflict with authoritative market data.
Chart vision must never silently override market data. No model-derived
profitability claim.

### Module 6 — Scanner (renamed A6 "Daily Market Scanner / Watchlist" —
implementation complete, REVIEW_PENDING, D103)

A decision-support **watchlist / condition scanner**, not a validated
signal feed. This module was originally scoped at A0 time as a *future*
concept listing several potential output ideas (breakout candidates,
high-ADX markets, volatility changes, watchlist events, Technical Bias
changes). **A6 v0.1 (D103) is now implemented, and deliberately freezes
only four of those conditions** — `TECHNICAL_BIAS_BUY`/
`TECHNICAL_BIAS_SELL`/`BREAKOUT_HIGH20`/`BREAKDOWN_LOW20` — derived only
from facts the accepted A3A `DecisionSupportAnalysis` already emits. A
high-ADX condition, a volatility-change condition, and a Technical-Bias-
transition condition remain explicitly **deferred**, not implemented:
they would require a new threshold/change-window contract that does not
yet exist, and must not be heuristically approximated (e.g. no invented
`ADX >= 20` cutoff) merely because ADX/RSI are already displayed as
context. A6 v0.1 is also an **on-demand** scan the user explicitly
triggers — not the scheduled candle-close/publication concept this
module originally implied; background scheduling remains A7 scope. See
`docs/A6_DAILY_SCANNER.md`.

Forbidden labels: `profitable signals`, `high-confidence predictions`.

### Module 7 — Analysis History / Journal (renamed A5 — DONE / ACCEPTED, D99/D100/D101/D102)

Reuses the auditability *philosophy* of Phase 6 persistence
(`strategy_version`/`feature_version`/`risk_version` stamping, append-only
`signal_events`-style lifecycle) but not its schema — see
`docs/A5_HISTORY_JOURNAL.md` for why the frozen `signals` table cannot
represent NO_TRADE, risk-unavailable snapshots, AI Explanation, AI Chart
Review, or an owner key. A5 (D99) implements this as a new sibling
engine package (`app/history/`) distinguishing exactly the fields
sketched here: market snapshot, technical analysis result, risk
scenario, AI explanation, chart review, user notes,
timestamp/provider/version — via an engine-signed capture token proving
the persisted artifact was actually produced by the engine (never a
client-authored payload, never a save-time recomputation). Historical
results are never silently rewritten when strategy/model versions
change — a new version produces a new record, never a retroactive edit,
enforced at the database level by append-only triggers.

## 5. User-facing workflow (target MVP)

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

AI must not block steps 1–7 — Market Overview, Technical Analysis, and the
system Risk Scenario must render fully and correctly with zero AI
availability.

## 6. Migration from the original product concept

The original (pre-pivot) product concept described four Indonesian-named
user flows in `docs/RESEARCH_AND_SYSTEM_SPEC.md` §1.2/§29. None of these
names survive unchanged — each is reframed to remove any prediction/
guarantee framing while preserving the underlying user intent:

| Old concept | New decision-support concept | Why renamed |
|---|---|---|
| Analisa Sendiri | Technical Analysis / Market Analysis | Old flow surfaced "signal strength / calibrated confidence" and Entry/SL/TP as a package implying a call to action; new flow separates Market Overview, Technical Bias, and system Risk Scenario as three explicitly-labeled deterministic components. |
| Analisa Chart | AI Chart Review | "Analisa" alone implied an authoritative analysis; the new name plus mandatory reconciliation makes clear the chart reading is AI-assisted and secondary to backend market data. |
| Signal Harian | Daily Market Scanner / Watchlist | "Signal" implied a validated, actionable call; the new name frames it explicitly as a condition scanner, never a "signal feed." |
| Riwayat | Analysis History / Journal | Same underlying persistence/audit concept (Phase 6 lineage); renamed for consistency with the new terminology, not because the old name was misleading. |

Indonesian production copy proposals for each renamed concept are in
[`docs/PRODUCT_UX_CONTENT_GUIDE.md`](PRODUCT_UX_CONTENT_GUIDE.md). No UI is
implemented in A0.

## 7. Chart Review reconciliation contract

Chart Review output is always reconciled against authoritative backend data
before being shown to the user:

1. AI extracts a structured, best-effort reading of the uploaded image
   (symbol, timeframe, visible price levels, trend structure, support/
   resistance candidates, visible indicators, annotations). This reading is
   never authoritative.
2. The backend independently loads authoritative market data for the
   symbol/timeframe the user selected (or the AI-extracted symbol/timeframe,
   if the user did not specify one — see mismatch handling below).
3. Reconciliation compares the AI's extracted reading against the
   authoritative data and classifies the result:

```text
MATCH                    — AI reading is consistent with authoritative data
SYMBOL_MISMATCH          — AI-read symbol differs from the authoritative/selected symbol
TIMEFRAME_MISMATCH       — AI-read timeframe differs from the authoritative/selected timeframe
STALE_CHART              — chart's visible timestamp is materially older than the latest authoritative candle
UNREADABLE_CHART         — AI could not extract a usable structured reading
MISSING_CONTEXT          — chart lacks enough visible information to reconcile (no visible symbol/timeframe/price axis)
DATA_CONFLICT            — AI-read price levels or trend structure materially disagree with authoritative candles
```

4. Any non-`MATCH` classification is surfaced to the user as a visible
   warning alongside the AI Chart Review output — it is never silently
   dropped or silently corrected.
5. Authoritative backend market data is always the numeric source of truth
   in the reconciled response; the AI's chart reading is descriptive
   context only, never a replacement value.

A2A (`docs/A2_CHART_REVIEW.md`) freezes this contract's previously
undetermined numeric thresholds as an explicit v0.1 rule, with a
documented deterministic precedence order across the seven
classifications above: `STALE_AFTER_BARS = 2` bars for "materially older"
and `CURRENT_PRICE_CONFLICT_ATR_MULTIPLIER = 1.0` ATR for "materially
disagree" on current price (support/resistance/trend-structure comparison
is deliberately out of scope for v0.1 `DATA_CONFLICT`).

## 8. Product-state and research-state separation (mandatory)

Product runtime **must not import** research experiment packages:

```text
research/ml_model
research/ml_economic_target
research/r2_dataset
research/r2_model
```

Accepted research artifacts under `services/engine/research/*/results/`
remain evidence-only — read by documentation and, if needed, by an internal/
admin research-status view, never by product runtime code paths that serve
end-user requests. Product runtime may use frozen production modules under
`services/engine/app/` only. This separation is mandatory and is reused,
unchanged, from the existing repository discipline (research code has never
been imported by `app/`).

## 9. Allowed product KPIs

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

Forbidden as primary product KPIs for Option A:

```text
profitability
win rate
prediction accuracy
```

Research metrics (R2B's hit rates, Wilson bounds, gate results) remain in
research/audit documentation only — see [§13](#13-research-evidence-boundary).

## 10. Out of scope for A0

```text
new predictive ML
2025 predictive-model internal test
2026 external holdout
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

## 11. Product roadmap (A0–A7)

See [`docs/ROADMAP.md`](ROADMAP.md) for the canonical roadmap entry and
old-phase mapping. Summary:

```text
A0 — Decision-Support Product Specification   (this document; DONE / ACCEPTED)
A1 — Structured AI Explanation                 (was: Phase 9 — DONE / ACCEPTED; A1A+A1B)
A2 — AI Chart Review / Vision                   (was: Phase 10 — ACTIVE; A2A REVIEW_PENDING, A2B LOCKED)
A3 — Decision-Support API Orchestration        (new — LOCKED / FUTURE)
A4 — Product Frontend                          (was: Phase 15 — LOCKED / FUTURE)
A5 — History / Journal                         (new, reuses Phase 6 philosophy — LOCKED / FUTURE)
A6 — Daily Scanner                             (was: Phase 14 — LOCKED / FUTURE)
A7 — Production Hardening                      (was: Phase 17 — LOCKED / FUTURE)
```

See [`docs/A2_CHART_REVIEW.md`](A2_CHART_REVIEW.md) for A2A's now-executable
Chart Review domain/reconciliation contract.

Phase 13 (Probability Calibration) remains **LOCKED / FUTURE** indefinitely
under the product track — there is no accepted predictive probability model
to calibrate, and calibrating R2B's `NOT_SUPPORTED_FOR_ECONOMIC_RESEARCH`
output would misrepresent a rejected research result as a product feature.

## 12. Acceptance checklist

This specification, together with
[`docs/PRODUCT_ARCHITECTURE.md`](PRODUCT_ARCHITECTURE.md),
[`docs/AI_EXPLANATION_CONTRACT.md`](AI_EXPLANATION_CONTRACT.md), and
[`docs/PRODUCT_UX_CONTENT_GUIDE.md`](PRODUCT_UX_CONTENT_GUIDE.md), answers:

- What is VSignal now? §1.
- What is it explicitly not? §1.
- Which existing engines are runtime dependencies? `PRODUCT_ARCHITECTURE.md` §Reuse inventory.
- Which research artifacts are evidence-only? §8, §13.
- What can AI say? `AI_EXPLANATION_CONTRACT.md`.
- What may AI never change? §4 Module 4, `AI_EXPLANATION_CONTRACT.md`.
- How does chart vision reconcile with authoritative data? §7.
- How is Technical Bias labeled? §3.B.
- How are risk levels framed? §3.D, §4 Module 3.
- What is the user workflow? §5.
- What API boundaries are proposed? `PRODUCT_ARCHITECTURE.md` §API boundary proposal.
- What happens if AI is unavailable? §5, `AI_EXPLANATION_CONTRACT.md` §Fallback.
- What data/version metadata is stored? `PRODUCT_ARCHITECTURE.md`, `AI_EXPLANATION_CONTRACT.md`.
- What is the product roadmap after the pivot? §11.
- What user-facing disclosures are required? `PRODUCT_UX_CONTENT_GUIDE.md`.
- What product KPIs are allowed? §9.

## 13. Research evidence boundary

R2B's disposition is frozen: `NOT_SUPPORTED_FOR_ECONOMIC_RESEARCH`. The
product must **not** expose, as a user-facing selling point:

```text
51.38% predictive accuracy
50.51% hit rate
Wilson lower bound
```

or any other research metric from Phase 8, R1, Phase 12A, Phase 12R, R2A, or
R2B. These numbers belong exclusively to research/audit documentation
(`docs/R2_PREDICTIVE_MODEL_DEVELOPMENT.md`,
`docs/RESEARCH_DECISION_CHECKPOINT.md`, and the evidence directories under
`services/engine/research/*/results/`). An internal/admin research-status
view may reference them for transparency to the team, but no marketing copy,
onboarding text, or end-user-facing product surface may cite a failed or
inconclusive research result as evidence of product quality.

### 13.1 A10B5 historical-simulated evidence boundary

A10B5 produced the first real historical evaluation of the frozen
feature/strategy/risk policy over `[2022-01-01Z, 2025-01-01Z)`. Its
`evidence_class` is `HISTORICAL_SIMULATED`. These figures are a **new
category** that the prohibition above does not cover, so their boundary is
frozen here. Nothing in this section authorizes any UI or API work; it
constrains what may ever be surfaced.

**Allowed** — and only these:

- **Signal Coverage** — `outcome_eligible / total_candidate_opportunities`
- **TP-vs-SL** — `tp_hit / (tp_hit + sl_hit)`
- **Resolution Rate** — `(tp_hit + sl_hit) / settled`
- **sample size** — the resolved denominator, shown as a number
- supporting **expiry**, **ambiguity** and **insufficient-data** context

**Required whenever any of the above is shown:**

- the **`HISTORICAL_SIMULATED` label**, on every surface without exception;
- the **2022-2024 window**, stated explicitly;
- the **target population named explicitly** — never a default aggregate;
- **crypto `risk-v0.3` TP1 / TP2 / TP3 kept separate** from each other;
- **cross-asset `CROSS_ASSET_PRIMARY_TARGET` PRIMARY kept separate** from
  the crypto levels;
- **TP-vs-SL always accompanied by its Resolution Rate and sample size** —
  TP-vs-SL alone is never a permitted display.

**Forbidden:**

- a global **"VSignal Accuracy"** number, or any cross-population average;
- **win rate** — TP-vs-SL is denominated on *resolved* outcomes and is not
  a win rate;
- any **profitability** claim;
- **predictive accuracy** or any **future-performance** claim;
- **PnL, Sharpe, expectancy or profit factor** derived from A10B5 evidence;
- presenting **candidate-weighted global figures as representative of each
  timeframe** — the global population is ~76% M1, and M1 also has the
  highest resolution rate, so a global rate is substantially an M1 rate.

Display warnings are required where the evidence is thin or weakly
resolved: a **low-sample warning** below 10,000 resolved outcomes (a
conservative display threshold, **not** a claim of statistical
significance), an **insufficient-resolution warning** below a 90%
Resolution Rate, a **by-design note** on any NEWS slice (0 eligible by
contract, not a failure), and a **funnel note** wherever crypto Signal
Coverage appears, since coverage measures how many candidates reached an
evaluable outcome and says nothing about whether those outcomes were good.

The `direction` dimension must **not** display Signal Coverage: it is
populated over directional decisions, so it has no candidate denominator.

Full evidence and the per-subgroup caveats: `docs/A10B5_PRODUCTION_RESULTS.md`
and `docs/A10B6_EXTERNAL_REVIEW_PACKET.md`.
