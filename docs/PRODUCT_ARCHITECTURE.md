# VSignal Product Architecture (Track A0)

**Status: A0 — REVIEW_PENDING.** Architecture decisions and API/contract
proposals only. No code in `services/engine/app/`, `services/engine/
alembic/`, `services/engine/research/`, or `apps/web/` was modified to
produce this document. See
[`docs/PRODUCT_DECISION_SUPPORT_SPEC.md`](PRODUCT_DECISION_SUPPORT_SPEC.md)
for product positioning and terminology.

---

## 1. Required architecture decisions

| Decision | Statement |
|---|---|
| Authoritative-data-first rendering | Every analysis page/response renders Market Overview + Technical Analysis + system Risk Scenario from backend deterministic data before any AI content is requested or shown. AI is additive, never load-bearing for the page to be useful. |
| Closed-candle-only analysis | All analysis, exactly as today's `market_data`/`features` engines already enforce, operates only on closed candles. The product never analyzes an in-progress candle as if it were final. |
| AI as optional explanation layer | AI Explanation and AI Chart Review are opt-in, on-demand requests the user triggers after core data is already visible (§5 of the product spec, steps 8–9). Neither module is ever a precondition for steps 1–7. |
| Numeric immutability | Any market price, indicator value, score, risk level, timestamp, provider, strategy version, or historical statistic displayed as authoritative comes only from backend deterministic data, never from an LLM response. See [`docs/AI_EXPLANATION_CONTRACT.md`](AI_EXPLANATION_CONTRACT.md) §Numeric immutability. |
| Provider abstraction | LLM/vision providers sit behind `ExplanationProvider`/`ChartVisionProvider` interfaces (§4 below); no vendor-specific type, prompt, or response shape leaks into domain models or persistence schema. |
| Versioned prompt/schema | Every AI response is stamped with `provider`, `model`, `prompt_version`, `response_schema_version` — mirroring the existing `strategy_version`/`feature_version`/`risk_version` stamping already used by Phase 6 persistence. |
| Auditability | Every product analysis record (once A5 History/Journal exists) preserves the full set of versions and sources used to produce it, and is never retroactively rewritten when a version changes — new version, new record, exactly as `signals`/`signal_events` already behave. |
| No predictive-confidence claim | `signal_strength` is never relabeled "confidence"; AI is never allowed to state a probability of profit; see `docs/PRODUCT_DECISION_SUPPORT_SPEC.md` §1, §3.B/C. |
| Graceful AI fallback | A provider outage, timeout, schema-validation failure, or grounding failure degrades the AI Explanation/Chart Review section to a clear unavailable state; it never blocks, delays, or corrupts the deterministic sections of the response. See `docs/AI_EXPLANATION_CONTRACT.md` §Fallback and status enum. |
| History/version preservation | Same principle as Auditability: history is additive-only, matching the existing `signal_events` append-only design (DB-trigger-enforced in Phase 6). |

## 2. Existing-engine reuse inventory

| Existing component | Status | Reuse in product? | Product role | Modification allowed? |
|---|---|---|---|---|
| Phase 2 — `market_data/` (Binance Spot candles) | Production, frozen | Yes, directly | Module 1 (Market Overview) data source | No — reused as-is |
| Phase 3 — `features/` (`features-v0.1`, `FeatureRow`) | Production, frozen | Yes, directly | Module 1 (Market Overview) indicator values | No — reused as-is |
| Phase 4 — `signals/` (`trend-baseline-v0.1`) | Production, frozen; externally reviewed as `NOT_SUPPORTED` in `baseline-eval-v0.2` | Yes, as transparent deterministic display only | Module 2 (Technical Analysis) — `direction`/`technical_score`/`signal_strength`/`contributions`/`quality_reasons` rendered as "Technical Bias," never as a validated call | No — reused as-is; never presented as a trading recommendation |
| Phase 5 — `risk/` (`risk-v0.1`) | Production, frozen | Yes, as system risk scenario only | Module 3 (Risk Planner) — entry/stop/TP1-3/risk-distance rendered as "system scenario" | No — reused as-is |
| Phase 6 — `persistence/` (signals/signal_events/generation_runs schema) | Production, frozen | Concepts/schema reused cautiously | Future A5 History/Journal — product analysis history likely needs a new, additive contract rather than forcing AI Explanation/Chart Review rows into the existing `signals` table shape | Existing tables: no. A5 may add new, additive tables under a new migration — not decided or implemented in A0. |
| Phase 7 — `backtest/` (`backtest-v0.1`) | Research/evaluation, frozen | No — research/audit only | Not a runtime dependency for product UI | No |
| Phase 8/R1 — baseline evaluation & diagnosis | Accepted research evidence | No — evidence only | Internal/admin research-status reference only (§13 of the product spec) | No |
| Phase 11/12/R2 research code (`research/ml_dataset`, `research/ml_model`, `research/ml_economic_target`, `research/r2_dataset`, `research/r2_model`) | Accepted research evidence, all negative/inconclusive dispositions | No — evidence only, never imported by product runtime | None in the product | No — see §8 of the product spec (mandatory product/research runtime separation) |

## 3. Product-state and research-state separation

Restated as an architecture-level invariant (product spec §8): product
runtime code (anything that serves an end-user HTTP request) must never
`import` from `services/engine/research/*`. The only path from research
evidence to a user-visible surface is a human writing documentation — never
a live code import. This is consistent with the existing repository: no
`app/` module has ever imported from `research/`.

## 4. LLM/vision provider abstraction

```text
ExplanationProvider   — text explanation over structured facts
ChartVisionProvider   — structured extraction from an uploaded chart image
```

Both are product-domain interfaces; concrete implementations (Gemini,
OpenAI, or others) live behind them and are **not implemented in A0**. No
vendor-specific request/response shape, SDK type, or vendor terminology may
appear in domain models, persistence schema, or the structured contract in
`docs/AI_EXPLANATION_CONTRACT.md`. Each provider call records:

```text
provider
model identifier
prompt version
response schema version
latency
token usage where available
fallback/error status
```

No external AI API is called in A0 — this is a contract/interface proposal
only.

## 5. API boundary proposal (not implemented)

Today's only implemented HTTP surface is
`GET /api/v1/market-data/{symbol}/candles` (`services/engine/app/api/
market_data.py`). The original master spec additionally described
`POST /api/v1/signals/generate`, `GET /api/v1/signals/{id}`, `GET /api/v1/
signals`, and (deferred) `POST /api/v1/chart-analysis` / `GET /api/v1/
daily-signals` — none beyond market-data are implemented yet. A0 proposes
the following **future** decision-support endpoint shapes; exact paths may
change after implementation-time repository inspection, and none of these
are implemented in A0:

### `GET /api/v1/analysis/{symbol}`

Composes Market Overview + Technical Analysis + system Risk Scenario for one
symbol/timeframe.

- **Authoritative inputs:** `symbol`, `timeframe`, optional `style`.
- **Authoritative outputs:** latest closed candle, `FeatureRow` fields,
  `SignalDecision` fields (`direction`, `technical_score`, `signal_strength`,
  `contributions`, `quality_reasons`), `RiskDecision` fields (entry, stop,
  TP1-3, risk distance, horizon) — all taken verbatim from the frozen
  engines, no AI involved.
- **Derived outputs:** none beyond what `features`/`signals`/`risk` already
  compute.
- **AI-generated outputs:** none — this endpoint never calls an
  `ExplanationProvider`/`ChartVisionProvider`.
- **Version metadata:** `feature_version`, `strategy_version`,
  `risk_version` (already-existing constants, reused verbatim).
- **Provider metadata:** `market_data` provider/source (Binance Spot).
- **Timestamp semantics:** `analysis_open_time` (closed-candle open time),
  `market_data_as_of` (freshness), both causal — never a future timestamp.
- **Error/fallback behavior:** standard HTTP error on invalid
  symbol/timeframe or provider outage; this endpoint has no AI dependency,
  so it has no AI fallback path.

### `POST /api/v1/explanations`

Requests an AI Explanation over an already-computed analysis (identified by
`analysis_id` or by re-supplying the same structured facts returned by
`GET /api/v1/analysis/{symbol}`).

- **Authoritative inputs:** the structured facts produced by
  `GET /api/v1/analysis/{symbol}` (never re-derived from user-supplied
  numbers).
- **Authoritative outputs:** echoes back the same structured facts unchanged
  (for client-side reconciliation/display), see
  `docs/AI_EXPLANATION_CONTRACT.md`.
- **Derived outputs:** none.
- **AI-generated outputs:** `ai_explanation` object — see
  `docs/AI_EXPLANATION_CONTRACT.md` for the full schema.
- **Version metadata:** `prompt_version`, `response_schema_version`.
- **Provider metadata:** `provider`, `model`.
- **Timestamp semantics:** `generated_at` (AI response time) is always
  distinct from and clearly later than `analysis_open_time`/
  `market_data_as_of`.
- **Error/fallback behavior:** see `docs/AI_EXPLANATION_CONTRACT.md` status
  enum (`AVAILABLE`/`UNAVAILABLE`/`TIMEOUT`/`INVALID_RESPONSE`/
  `GROUNDING_FAILURE`/`PROVIDER_ERROR`); a non-`AVAILABLE` status is returned
  with the same HTTP success envelope as `AVAILABLE` when the deterministic
  analysis was already served — the endpoint never fails the whole request
  just because AI failed, if the caller already has the deterministic
  analysis in hand. When this endpoint is called standalone (no prior
  analysis), a provider outage returns a clear `ai_explanation.status`
  failure rather than an HTTP 5xx, so the client can still render "AI
  Explanation unavailable" without treating the whole request as failed.

### `POST /api/v1/chart-review`

Uploads a chart image for AI Chart Review.

- **Authoritative inputs:** the uploaded image, plus the user's selected
  symbol/timeframe if provided.
- **Authoritative outputs:** authoritative market data for the
  reconciliation symbol/timeframe (loaded independently of the image, per
  `docs/PRODUCT_DECISION_SUPPORT_SPEC.md` §7).
- **Derived outputs:** reconciliation classification (`MATCH`/
  `SYMBOL_MISMATCH`/`TIMEFRAME_MISMATCH`/`STALE_CHART`/`UNREADABLE_CHART`/
  `MISSING_CONTEXT`/`DATA_CONFLICT`).
- **AI-generated outputs:** extracted chart reading (visible symbol,
  timeframe, price levels, trend structure, support/resistance candidates,
  visible indicators, annotations) — always in a separate object from the
  authoritative market data.
- **Version metadata:** `prompt_version`, `response_schema_version`.
- **Provider metadata:** `provider`, `model` (vision-capable).
- **Timestamp semantics:** the chart's own visible/implied timestamp (if
  extractable) is reported separately from `market_data_as_of`, and a large
  gap between them is exactly what triggers `STALE_CHART`.
- **Error/fallback behavior:** `UNREADABLE_CHART`/`PROVIDER_ERROR` return a
  clear failure classification, never a fabricated reading.

### `POST /api/v1/risk-plans`

Computes a **user-defined** risk scenario (Module 3, second half) from
user-supplied entry/stop/account-size/risk-%/optional-target. Pure
deterministic computation, no AI, no persistence required to use it.

- **Authoritative inputs:** user-entered numeric fields.
- **Authoritative outputs:** risk amount, risk distance, R multiple,
  position-sizing inputs, risk-reward — computed deterministically from the
  user's own inputs, not from `risk-v0.1`'s system scenario.
- **Derived/AI outputs:** none.
- **Version metadata:** a versioned calculation contract (not decided in
  A0).
- **Error/fallback behavior:** input validation errors only (e.g.
  stop == entry); no AI/provider dependency.

### `GET /api/v1/history`

Lists saved analyses (A5, not implemented in A0).

- **Authoritative inputs:** query filters (symbol, date range, saved-only).
- **Authoritative outputs:** each history record's market snapshot,
  technical analysis result, and risk scenario, with their original
  versions preserved (never re-computed under current versions).
- **Derived outputs:** none beyond stored data.
- **AI-generated outputs:** each record's originally-generated AI
  Explanation/Chart Review, if any, stored alongside — never regenerated
  silently on read.
- **Version metadata:** every version field stored at save time.
- **Error/fallback behavior:** standard pagination/not-found handling.

**Cross-cutting rule:** AI-generated prose lives in a clearly separate
response object (`ai_explanation`, `ai_chart_reading`) from authoritative
numeric values in every endpoint above — never interleaved into the same
object as market/technical/risk fields.

## 6. UX information hierarchy (target, not implemented)

On an analysis page/response, information is ordered:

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

AI prose must not visually dominate authoritative data — sections A–D render
first and remain visible regardless of AI availability; F/G are
additive/collapsible sections appended after the deterministic content. No
frontend components are created in A0.
