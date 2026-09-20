# VSignal Product Architecture (Track A0)

**Status: A0 — DONE / ACCEPTED.** Architecture decisions and API/contract
proposals; the proposed `GET /api/v1/analysis/{symbol}`,
`POST /api/v1/explanations/{symbol}`, and
`POST /api/v1/chart-review/{symbol}` endpoints in §7 below are now all
implemented and accepted (A3B1 D88, A3B2 D91, A3B3 D93) — see
`docs/A3_DECISION_SUPPORT_API.md`/`docs/A3B3_AI_HTTP_ORCHESTRATION.md`
for their accepted contracts; this document's own architecture
decisions/principles remain the governing source, updated inline only
where implementation status changed. See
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
| Auditability | Every product analysis record (A5 History/Journal, `DONE / ACCEPTED`) preserves the full set of versions and sources used to produce it, and is never retroactively rewritten when a version changes — new version, new record, exactly as `signals`/`signal_events` already behave. |
| No predictive-confidence claim | `signal_strength` is never relabeled "confidence"; AI is never allowed to state a probability of profit; see `docs/PRODUCT_DECISION_SUPPORT_SPEC.md` §1, §3.B/C. |
| Graceful AI fallback | A provider outage, timeout, schema-validation failure, or grounding failure degrades the AI Explanation/Chart Review section to a clear unavailable state; it never blocks, delays, or corrupts the deterministic sections of the response. See `docs/AI_EXPLANATION_CONTRACT.md` §Fallback and status enum. |
| History/version preservation | Same principle as Auditability: history is additive-only, matching the existing `signal_events` append-only design (DB-trigger-enforced in Phase 6). |
| Authoritative-input trust boundary | The explanation layer never trusts client-supplied authoritative facts, even when their JSON shape matches a server response. See §3 below. |
| Explicit, non-substituted risk-scenario entry | A system Risk Scenario is produced only from an authoritative fresh reference quote explicitly passed as `entry_price` to `risk-v0.1` — never a silent substitution of candle close, next-bar open, an AI-derived price, or an arbitrary client price. See §4 below. |

## 2. Existing-engine reuse inventory

| Existing component | Status | Reuse in product? | Product role | Modification allowed? |
|---|---|---|---|---|
| Phase 2 — `market_data/` (Binance Spot candles) | Production, frozen | Yes, directly | Module 1 (Market Overview) data source | No — reused as-is |
| Phase 3 — `features/` (`features-v0.1`, `FeatureRow`) | Production, frozen | Yes, directly | Module 1 (Market Overview) indicator values | No — reused as-is |
| Phase 4 — `signals/` (`trend-baseline-v0.1`) | Production, frozen; externally reviewed as `NOT_SUPPORTED` in `baseline-eval-v0.2` | Yes, as transparent deterministic display only | Module 2 (Technical Analysis) — `direction`/`technical_score`/`signal_strength`/`contributions`/`quality_reasons` rendered as "Technical Bias," never as a validated call | No — reused as-is; never presented as a trading recommendation |
| Phase 5 — `risk/` (`risk-v0.1`) | Production, frozen | Yes, as system risk scenario only | Module 3 (Risk Planner) — entry/stop/TP1-3/risk-distance rendered as "system scenario" | No — reused as-is |
| Phase 6 — `persistence/` (signals/signal_events/generation_runs schema) | Production, frozen | Concepts/infrastructure reused (SQLAlchemy Core, `get_engine()`, append-only-trigger philosophy); tables not reused | A5 History/Journal (D99 implementation, D100/D101 hardening, `DONE / ACCEPTED` D102): a new sibling package `app/history/` with its own `history_entries`/`history_note_revisions` tables (migration `0003_a5_history_journal`) — the frozen `signals` shape cannot represent NO_TRADE, risk-unavailable snapshots, AI Explanation, AI Chart Review, or an owner key | Existing tables: no, untouched. A5 added exactly two new, additive tables under a new migration — see `docs/A5_HISTORY_JOURNAL.md`. |
| Phase 7 — `backtest/` (`backtest-v0.1`) | Research/evaluation, frozen | No — research/audit only | Not a runtime dependency for product UI | No |
| Phase 8/R1 — baseline evaluation & diagnosis | Accepted research evidence | No — evidence only | Internal/admin research-status reference only (§13 of the product spec) | No |
| Phase 11/12/R2 research code (`research/ml_dataset`, `research/ml_model`, `research/ml_economic_target`, `research/r2_dataset`, `research/r2_model`) | Accepted research evidence, all negative/inconclusive dispositions | No — evidence only, never imported by product runtime | None in the product | No — see §8 of the product spec (mandatory product/research runtime separation) |

## 3. Authoritative-input trust boundary (hardened)

**Frozen invariant: the explanation layer never trusts client-supplied
authoritative facts — even when their JSON shape matches a server
response.**

A0's original API boundary proposal allowed `POST /api/v1/explanations` to
receive either an `analysis_id` **or** a client-resubmitted copy of the
structured facts from `GET /api/v1/analysis/{symbol}`, and called that
resubmitted copy "authoritative." That is unsafe: a normal HTTP client can
edit any numeric field before resubmitting it, and nothing in that shape
distinguishes an honest echo from a tampered one. A client-supplied copy of
price, indicator values, technical score, signal strength, entry, stop,
targets, timestamps, provider metadata, or version metadata must never
become authoritative merely because its JSON shape matches the server
response.

**Correction:** an A1/A3 implementation may use exactly one of these
patterns, and no other:

```text
A. server-owned AnalysisContext passed internally
B. analysis_id resolved to a server-owned immutable snapshot
C. cryptographically/server-verifiably signed analysis snapshot
D. server recomputation from authoritative symbol/timeframe inputs
```

This distinguishes two separate layers, both now implemented and
accepted (A3B3, D93) — see §7 below for their full contracts:

**A1's internal domain layer** (`services/engine/app/explanations/`)
uses pattern A internally and always will, regardless of what public
HTTP surface calls it:

```text
ExplanationService consumes an internal server-built AnalysisContext.
```

A1 itself does not accept, parse, or trust client-authored
`AnalysisContext` JSON — there is no client-facing request DTO for it
anywhere in the `app/explanations/` package.

**A3B3's public HTTP orchestration layer**
(`services/engine/app/api/explanations.py`) exposes
`POST /api/v1/explanations/{symbol}?timeframe=...` publicly, using
pattern **D** — server recomputation from the client's authoritative
`symbol`/`timeframe` selection. There is no immutable, persisted
`analysis_id` yet (pattern B remains a possible future **A5**
evolution — e.g. a History/Journal record — not the current
implementation), so the route independently recomputes the
deterministic A3A `AnalysisBuildResult` on every request and builds A1's
`AnalysisContext` from that exact result via
`AnalysisBuildResult.build_analysis_context()`. The public route never
accepts, and never trusts, a client-resubmitted analysis snapshot as
authoritative — regardless of whether the client's JSON shape matches
an earlier `GET /api/v1/analysis/{symbol}` response, that resubmitted
copy remains ordinary user input, never a source of truth.

User-entered numbers (e.g. from Module 3's user-defined risk scenario,
`POST /api/v1/risk-plans`) may still exist as user inputs, but must be
explicitly classified as `USER_DEFINED_SCENARIO`, never
`AUTHORITATIVE_MARKET_DATA` — the two are never merged into one trust level.

## 4. System risk-scenario entry source (hardened)

`services/engine/app/risk/` (`risk-v0.1`) requires an explicit
`entry_price` argument (`evaluate_risk(signal, features, analysis_candle,
entry_price)`); `docs/RISK_SPEC.md` states this is supplied explicitly by
the caller — Phase 7 backtesting supplies the historical next executable
price, and live orchestration (A3B2, `DONE / ACCEPTED`, D91) now supplies
a fresh Binance Spot last-trade provider quote.
A0's original `GET /api/v1/analysis/{symbol}` proposal listed only
`symbol`/`timeframe`/`style` as input while also claiming it always returns
a system Risk Scenario — with no frozen source for `entry_price`, this
would have forced an undocumented, silent substitution (candle close,
next-bar open, an AI-extracted price, or an arbitrary client price), none
of which `risk-v0.1` is designed to receive as a stand-in for a real
reference quote.

**Correction — frozen product-level rule:**

```text
Technical Analysis can be produced from the latest closed candle without a
risk scenario.

A system Risk Scenario is produced only when an authoritative fresh
reference quote is available and is explicitly passed as entry_price to
risk-v0.1.

The response records:
- analysis_price       (the analysis candle's own close — never the entry)
- reference_entry      (the entry_price actually passed to risk-v0.1)
- entry_source         (where reference_entry came from)
- entry_as_of          (the reference quote's own timestamp)
- market_data/provider metadata

If no suitable authoritative reference quote is available:
risk_scenario.status = UNAVAILABLE_NO_REFERENCE_ENTRY
and Market Overview + Technical Analysis still render normally.
```

This is a product-level contract, not a `risk-v0.1` change — `risk-v0.1`
itself is not modified; it continues to require an explicit `entry_price`
exactly as today. No execution-deviation cutoff is invented here. The
concrete mechanism for sourcing a fresh authoritative reference quote (a
live provider quote, a defined staleness bound, etc.) was not frozen in
A0 and has since been implemented and accepted as **A3B2** — Binance
Spot's public last-trade endpoint, a frozen 30-second max-age/5-second
future-skew freshness contract — see `docs/A3B2_REFERENCE_QUOTE.md` and
§7 below for `GET /api/v1/analysis/{symbol}`'s accepted contract.

## 5. Product-state and research-state separation

Restated as an architecture-level invariant (product spec §8): product
runtime code (anything that serves an end-user HTTP request) must never
`import` from `services/engine/research/*`. The only path from research
evidence to a user-visible surface is a human writing documentation — never
a live code import. This is consistent with the existing repository: no
`app/` module has ever imported from `research/`.

## 6. LLM/vision provider abstraction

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

## 7. API boundary (A0 proposal; implemented and accepted as of A3B, D93)

At A0 authoring time, the only implemented HTTP surface was
`GET /api/v1/market-data/{symbol}/candles` (`services/engine/app/api/
market_data.py`); A0 proposed the decision-support endpoint shapes
below as **future** work. As of A3B's full acceptance (A3B1 D88, A3B2
D91, A3B3 D93), all three are now implemented exactly as this section
originally proposed, with the corrections noted inline below. The
original master spec additionally described `POST /api/v1/
signals/generate`, `GET /api/v1/signals/{id}`, `GET /api/v1/signals`,
and (deferred) `POST /api/v1/chart-analysis`/`GET /api/v1/daily-signals`
— none of those remain proposed or implemented; they were superseded by
the Option-A decision-support pivot (`docs/RESEARCH_DECISION_CHECKPOINT.md`).

### `GET /api/v1/analysis/{symbol}` (A3B1/A3B2, `DONE / ACCEPTED`)

**Implemented and accepted.** A3A's
`services/engine/app/analysis/build_analysis_snapshot()` produces
exactly the `DecisionSupportAnalysis` shape described below
(`market_overview` + `technical_analysis` + an optional/statused
`risk_scenario` + explicit `versions`); A3B1 (D88) exposes it as this
HTTP route, and A3B2 (D91) gives it a real, server-owned
`ReferenceQuote`. Remains completely AI-free — A3B3's explanation/
chart-review routes never modify it. See `docs/A3_DECISION_SUPPORT_API.md`
for the full contract; this section's proposal is confirmed accurate as
of implementation, not superseded by it.

Composes Market Overview + Technical Analysis for one symbol/timeframe.
System Risk Scenario is **optional and statused** (hardened per §4) — it is
never guaranteed just because the endpoint was called.

- **Authoritative inputs:** `symbol`, `timeframe`. **Implementation
  correction (A3B1, D86):** the accepted HTTP endpoint deliberately has
  no separate `style` parameter — the accepted engines' own
  timeframe -> style mapping remains authoritative, so `style` was never
  added as a client-supplied input.
- **Authoritative outputs:** latest closed candle, `FeatureRow` fields,
  `SignalDecision` fields (`direction`, `technical_score`, `signal_strength`,
  `contributions`, `quality_reasons`) — all taken verbatim from the frozen
  engines, no AI involved, always present.
- **Risk scenario (optional/statused):** when an authoritative fresh
  reference quote is available, `RiskDecision` fields (`reference_entry`,
  `stop`, TP1-3, risk distance, horizon) plus `analysis_price`,
  `entry_source`, `entry_as_of`; when no such quote is available,
  `risk_scenario.status = UNAVAILABLE_NO_REFERENCE_ENTRY` and Market
  Overview + Technical Analysis fields above are still returned normally
  (§4).
- **Derived outputs:** none beyond what `features`/`signals`/`risk` already
  compute.
- **AI-generated outputs:** none — this endpoint never calls an
  `ExplanationProvider`/`ChartVisionProvider`.
- **Version metadata:** `feature_version`, `strategy_version`,
  `risk_version` (already-existing constants, reused verbatim).
- **Provider metadata:** `market_data` provider/source (Binance Spot); when
  present, the risk scenario's own `entry_source`/`entry_as_of`.
- **Timestamp semantics:** `analysis_open_time` (closed-candle open time),
  `market_data_as_of` (freshness), both causal — never a future timestamp;
  a present risk scenario's `entry_as_of` is reported separately and is
  never conflated with `analysis_open_time`.
- **Error/fallback behavior:** standard HTTP error on invalid
  symbol/timeframe or provider outage; this endpoint has no AI dependency,
  so it has no AI fallback path; a missing reference entry degrades only
  the risk-scenario portion of the response (§4), never the whole request.

### `POST /api/v1/explanations/{symbol}` (A3B3, `DONE / ACCEPTED`)

**Implemented and accepted (A3B3, D93).** Superseding the original "no
public endpoint" proposal below: A1's `ExplanationService` is now
publicly orchestrated at `POST /api/v1/explanations/{symbol}
?timeframe=...`
(`services/engine/app/api/explanations.py`/`ai_service.py`). The
client supplies only `symbol`/`timeframe` — there is no authoritative
request body, and the client never supplies `AnalysisContext` JSON.
Per §3's own principle (a client-resubmitted copy of analysis facts
must never become authoritative), and because no immutable persisted
`analysis_id` exists yet, the endpoint uses the architecture-approved
**server-recomputation path**: `symbol`/`timeframe` -> the reused
`AnalysisHttpService` independently re-resolves authoritative candles
and a fresh `ReferenceQuote` -> the exact resulting
`AnalysisBuildResult` -> A1's own `build_analysis_context()` -> only
then, if that succeeded, `ExplanationService`. The response always
includes the exact `DecisionSupportAnalysis` the explanation was
grounded against — since a later `GET /api/v1/analysis/{symbol}` call
may legitimately observe a different fresh quote, the explanation
response's own included analysis is the authoritative pair for that
explanation; it is never documented or treated as guaranteed to
reproduce an earlier client-side `GET` response.

- **Authoritative inputs:** `symbol`, `timeframe` only. The
  server-owned `AnalysisContext` is built internally from the same
  authoritative sources as `GET /api/v1/analysis/{symbol}`.
- **Authoritative outputs:** the deterministic `DecisionSupportAnalysis`
  the explanation was grounded against, returned alongside the
  explanation.
- **AI-generated outputs:** a `PublicExplanationResult` object — an
  explicit allowlist over A1's internal `ExplanationResult` that never
  exposes `failure_detail` (see `docs/AI_EXPLANATION_CONTRACT.md`).
- **Version metadata:** carried in the result's `provenance`
  (`prompt_version`/`schema_version`/etc.), reused from A1, never
  duplicated.
- **Error/fallback behavior:** the accepted A1 status enum
  (`AVAILABLE`/`UNAVAILABLE`/`TIMEOUT`/`INVALID_RESPONSE`/
  `GROUNDING_FAILURE`/`PROVIDER_ERROR`), plus A3B3's own
  `CONTEXT_UNAVAILABLE` reason for A3A's
  `EXPLANATION_CONTEXT_UNREPRESENTABLE_RISK_STATE` guard. Every one of
  these is an HTTP `200` with the deterministic analysis fully present
  whenever deterministic analysis itself succeeded — never an
  endpoint-fatal error. See `docs/A3B3_AI_HTTP_ORCHESTRATION.md` for
  the full contract.

### `POST /api/v1/chart-review/{symbol}` (A3B3, `DONE / ACCEPTED`)

**Implemented and accepted (A3B3, D93).** Superseding the "not yet
implemented" proposal below. Uploads a raw chart image (no
`multipart/form-data`, no filename — the client's `Content-Type`
header declares `image/png`/`image/jpeg`/`image/webp`) for AI Chart
Review, using the domain/reconciliation logic already executable as of
A2A; see [`docs/A2_CHART_REVIEW.md`](A2_CHART_REVIEW.md) for the frozen
version constants, the exact reconciliation precedence order, and the
frozen `STALE_AFTER_BARS`/`CURRENT_PRICE_CONFLICT_ATR_MULTIPLIER`
numeric rules.

- **Authoritative inputs:** `symbol`/`timeframe` (validated before any
  image byte is read), the bounded-streamed raw image bytes, and the
  declared media type. The image is validated (size, MIME/byte-signature
  consistency, then the accepted A2 `build_chart_image_payload()`)
  before any market-data or AI-provider work.
- **Authoritative outputs:** the `authoritative_market_snapshot`,
  loaded independently of the image via the reused `AnalysisHttpService`
  (constructed with `quote_service=None` — Chart Review never requests
  a `ReferenceQuote`, per `docs/PRODUCT_DECISION_SUPPORT_SPEC.md` §7)
  and A2's own `build_chart_review_context()`.
- **Derived outputs:** reconciliation classification (`MATCH`/
  `SYMBOL_MISMATCH`/`TIMEFRAME_MISMATCH`/`STALE_CHART`/`UNREADABLE_CHART`/
  `MISSING_CONTEXT`/`DATA_CONFLICT`) — the accepted A2A set, unchanged.
- **AI-generated outputs:** extracted chart reading (visible symbol,
  timeframe, price levels, trend structure, support/resistance candidates,
  visible indicators, annotations) inside `ai_chart_reading`, each carrying
  `source = IMAGE_EXTRACTION` / `authoritative = false` (per
  `docs/AI_EXPLANATION_CONTRACT.md` §4 numeric semantics) — always in a
  separate object from, and never overwriting, the authoritative market
  data; any material conflict is surfaced as `DATA_CONFLICT`, never
  silently resolved in the image's favor.
- **Error/fallback behavior:** `AVAILABLE`/`UNAVAILABLE`/`TIMEOUT`/
  `INVALID_RESPONSE`/`PROVIDER_ERROR` (the accepted A2 set — no
  `GROUNDING_FAILURE`, which is an A1-only status) are all HTTP `200`
  with `authoritative_market_snapshot` present whenever the
  authoritative market analysis itself succeeded. See
  `docs/A3B3_AI_HTTP_ORCHESTRATION.md` for the full contract, including
  the raw-image bounded-streaming/MIME/signature hardening.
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

- **Inputs (classified `USER_DEFINED_SCENARIO`, never
  `AUTHORITATIVE_MARKET_DATA` — §3):** user-entered entry/stop/account-size/
  risk-%/optional-target.
- **Derived outputs:** risk amount, risk distance, R multiple,
  position-sizing inputs, risk-reward — computed deterministically from the
  user's own inputs, not from `risk-v0.1`'s system scenario, and never
  labeled or merged as authoritative market/technical/risk data.
- **AI outputs:** none.
- **Version metadata:** a versioned calculation contract (not decided in
  A0).
- **Error/fallback behavior:** input validation errors only (e.g.
  stop == entry); no AI/provider dependency.

### `GET /api/v1/history`

Lists saved analyses (A5 proposal at A0 time, not implemented in A0).
**A5 is now implemented and `DONE / ACCEPTED` (D99 implementation,
D100/D101 hardening, accepted D102)** — see
`docs/A5_HISTORY_JOURNAL.md` for the accepted design actually shipped
(engine-signed capture tokens rather than a persisted `analysis_id`,
anonymous browser-scoped `owner_key` isolation, keyset rather than
offset pagination); this section's original sketch is left below as the
A0-era proposal, not rewritten.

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

### `GET /api/v1/scanner` (A6, implementation complete, `REVIEW_PENDING`, D103)

A deterministic, on-demand market-condition scanner — see
`docs/A6_DAILY_SCANNER.md` for the full design. Reuses the accepted
`AnalysisHttpService` (A3B1/A3B2/A3B3's own collaborator) once per
canonical symbol; introduces no new candle/feature/indicator
computation.

- **Authoritative inputs:** `timeframe` only (`M15`/`H1`/`H4`) — no
  client-supplied symbol/universe list.
- **Authoritative outputs:** each item's market snapshot facts
  (`market_data_as_of`/`market_data_provider`/latest closed candle) and
  Technical Analysis facts (`technical_bias`/`technical_score`/
  `signal_strength`/`rsi14`/`adx14`/`breakout_high20`/
  `breakdown_low20`), all read from the already-produced
  `DecisionSupportAnalysis` — never recomputed independently of A3A.
- **Derived outputs:** `matched_conditions`/`qualifies`, computed purely
  from the four frozen v0.1 conditions in `docs/A6_DAILY_SCANNER.md` —
  no new score, weight, or ranking.
- **AI-generated outputs:** none — A6 makes zero Gemini/AI provider
  calls.
- **Version metadata:** `scanner_version`/`contract_version =
  "daily-scanner-v0.1"`, plus each item's own `feature_version`/
  `strategy_version` (unchanged from A3A).
- **Error/fallback behavior:** a single market's acquisition failure
  degrades only that item to `status = UNAVAILABLE` with a fixed
  sanitized `unavailable_reason` — the whole scan still returns `200`
  even if all four markets are unavailable, never a fabricated value.

This endpoint deliberately has no `reference_entry`/stop/target/risk
field — A6 never resolves a `ReferenceQuote` (`quote_service=None` on
every internal `AnalysisHttpService` construction, proven by a
structural test) and answers market-condition questions only, not
trade-plan questions.

## 8. UX information hierarchy (target, not implemented)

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
