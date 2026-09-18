# A1 Structured AI Explanation — A1A Core (`ai-explanation-v0.1`)

**Status: A1A — DONE / ACCEPTED.** A1A implements the provider-neutral
explanation domain/service that makes the accepted A0 guarantees executable,
including the D70 external-review hardening pass and the D74 timeout-policy
hardening. A concrete Gemini provider now integrates behind this unchanged
core as **A1B**, itself accepted (D75) — see
[`docs/A1B_GEMINI_PROVIDER.md`](A1B_GEMINI_PROVIDER.md). No public HTTP
endpoint exists yet; both A1A and A1B remain internal service packages.

```text
A0  = DONE / ACCEPTED   (decision-support-v0.1)
A1  = DONE / ACCEPTED   (A1A + A1B both accepted)
A1A = DONE / ACCEPTED   (this document)
A1B = DONE / ACCEPTED   (docs/A1B_GEMINI_PROVIDER.md; D75)
A2  = UNLOCKED / NEXT
```

## Frozen versions

```text
ANALYSIS_CONTEXT_VERSION     = "analysis-context-v0.1"
EXPLANATION_CONTRACT_VERSION = "ai-explanation-v0.1"
EXPLANATION_SCHEMA_VERSION   = "ai-explanation-schema-v0.1"
EXPLANATION_PROMPT_VERSION   = "decision-support-explanation-v0.1"
```

These are distinct from every predictive-model version name
(`features-v0.1`, `trend-baseline-v0.1`, `risk-v0.1`,
`r2-multiclass-model-v0.1`, etc.) — A1A is a decision-support explanation
layer, not a predictive contract.

## Package layout

```text
services/engine/app/explanations/
  __init__.py    # public exports
  models.py      # versions, status enums, Fact, provider I/O schemas, result
  context.py     # AnalysisContext, RiskContext, build_analysis_context()
  facts.py       # build_fact_catalog() — explicit, deterministic allowlist
  provider.py    # ExplanationProvider Protocol, ProviderError
  prompt.py      # ExplanationProviderRequest, build_provider_request()
  grounding.py   # fact-reference and numeric grounding checks
  claims.py      # deterministic unsupported-claim policy
  service.py     # ExplanationService — orchestration, retry/timeout
```

Tests: `services/engine/tests/explanations/` (96 A1A-core tests, fully
offline — every provider is a deterministic fake; no network call
anywhere; 64 further A1B Gemini-adapter tests are documented in
`docs/A1B_GEMINI_PROVIDER.md`).

**Hardened after external review** (UTC correctness, risk alignment,
evidence grounding, deterministic provenance, provider-failure safety —
see the sections below for each).

## `AnalysisContext` — server-owned, never client-authored

`build_analysis_context(...)` takes already-trusted domain objects — a
closed `Candle`, its aligned `FeatureRow`/`SignalDecision`, and an optional
`RiskDecision` — and validates their alignment before wrapping them. There
is no JSON/request parser in A1A that turns arbitrary client-supplied data
into this object: per `docs/PRODUCT_ARCHITECTURE.md` §3, a client-supplied
copy of these fields must never become authoritative merely because its
shape matches.

Construction rejects:

- a non-closed candle;
- symbol/timeframe/analysis-open-time mismatch across candle/features/signal
  (and risk, when present);
- `feature_version`/`strategy_version` mismatch between features/signal/risk;
- any timestamp that is not exactly UTC (see below — naive **and**
  non-UTC-offset timestamps are both rejected);
- a risk scenario supplied for a `NO_TRADE` Technical Bias (not applicable);
- a supplied `RiskDecision` whose `candidate_direction` does not match the
  Technical Bias, or whose `risk_version` does not match the frozen
  `risk-v0.1` production constant — checked for **every** supplied risk
  object, including one whose `entry` is `None` (a legitimate risk-filter
  rejection down to `NO_TRADE`), never skipped merely because there is no
  reference entry to promote to `AVAILABLE`;
- an `AVAILABLE` risk scenario without explicit `entry_source`/`entry_as_of`
  provenance.

### UTC enforcement is exact, not merely timezone-aware

`_require_utc()` rejects anything whose `utcoffset()` is not exactly
`timedelta(0)` — a naive datetime (`utcoffset() is None`) and a
timezone-aware datetime at a non-zero offset (e.g. `+07:00`) are both
rejected; only a genuine UTC (`+00:00`) timestamp passes. Checked:
`candle.open_time`, `candle.close_time`, `candle.fetched_at`,
`features.open_time`, `signal.analysis_open_time`, `market_data_as_of`,
`entry_as_of` (when a risk scenario is present), `risk.analysis_open_time`
(when a risk object is supplied), and `risk.expires_at` (when an
`AVAILABLE` risk scenario's `RiskDecision` carries one).

### Risk alignment covers identity, versions, and direction

`_validate_risk_alignment()` validates, for **any** supplied `RiskDecision`
— before deriving whether the scenario is `AVAILABLE` or
`UNAVAILABLE_NO_REFERENCE_ENTRY` — that: `symbol`/`timeframe` match the
candle; `analysis_open_time` matches the candle's (and is itself exactly
UTC); `strategy_version` matches the signal's; `feature_version` matches
the features'; `candidate_direction` (the frozen Phase 4 direction copied
verbatim into `risk-v0.1`) matches the signal's `direction`; and
`risk_version` matches `app.risk.config.RISK_VERSION`, the production
constant, never a duplicated magic string. `risk.direction` (the *final*
direction after risk filters, which may legitimately be `NO_TRADE` for a
directional candidate risk-v0.1 rejected on its own stop-too-wide/
ATR-too-small rules) is deliberately **not** checked against the Technical
Bias — only `candidate_direction` is.

### Risk-scenario status (hardened A0 semantics)

```text
AVAILABLE                      — an authoritative fresh reference quote was
                                  explicitly passed as risk-v0.1's entry_price,
                                  with entry_source/entry_as_of provenance
UNAVAILABLE_NO_REFERENCE_ENTRY — a directional Technical Bias exists, but no
                                  such quote was available
NOT_APPLICABLE                 — Technical Bias is NO_TRADE; no risk scenario
                                  is ever attempted
```

A directional Technical Bias does not imply a risk scenario must be
available — Market Overview and Technical Analysis (and, in turn, AI
Explanation) work from market facts alone when risk is unavailable, and
never invent a stop/entry/target number in that case. A1A does not obtain a
live quote itself; tests construct a trusted `RiskDecision` +
`entry_source`/`entry_as_of` synthetically.

## Explicit fact catalog

`build_fact_catalog(context)` builds a deterministically-ordered
`tuple[Fact, ...]` from four categories only — `market.*` (symbol,
timeframe, close/high/low/volume), `feature.*` (the warm-up-able numeric
`FeatureRow` fields actually populated, plus the two breakout booleans),
`technical.*` (bias, score, signal strength, one fact per fired rule
contribution, one per quality note), and `risk.*` (status, and — only when
`AVAILABLE` — reference entry, stop, and each target). Nothing beyond this
explicit allowlist ever reaches a provider: no research metric, no R2B hit
rate or Wilson bound, no future candle, no backtest outcome. Arbitrary
Pydantic objects are never dumped into the prompt.

## `ExplanationProviderRequest` — deterministic, provider-neutral

`build_provider_request(fact_catalog)` produces an immutable request
containing only: the four frozen versions, Technical Bias terminology, the
fact catalog, the allowed fact-id allowlist, the required output-section
names, and a fixed set of prompt constraints (explain supplied facts only;
do not predict future price; do not claim profitability; do not produce a
confidence/win probability; do not manufacture missing facts; use fact
references; contradicting evidence is mandatory; do not invent risk levels
when `risk.status != AVAILABLE`). Serialization is deterministic — the same
fact catalog always produces an equal request. No internal Python object
repr, secret, or research code/result is ever included.

## `ExplanationProvider` protocol

```python
class ExplanationProvider(Protocol):
    async def generate(self, request: ExplanationProviderRequest) -> ProviderResponse: ...
```

The provider receives no database access, no research objects, and no HTTP
request object — only the request above. No concrete implementation exists
in A1A; tests use fake providers only. A1B will choose and separately review
a concrete adapter (Gemini/OpenAI/other) behind this interface.

## Strict raw output schema

`ProviderExplanationOutput` (`extra = "forbid"`) requires exactly:
`market_context`, `why_technical_bias_exists`, `supporting_evidence`,
`contradicting_evidence`, `risk_invalidation`,
`what_would_change_interpretation`, `limitations`. `supporting_evidence`/
`contradicting_evidence` are lists of `{statement, fact_refs[]}` where
**every `EvidenceItem.fact_refs` must contain at least one entry**
(`Field(min_length=1)`) — an evidence statement with zero fact references is
a schema-validation failure (`INVALID_RESPONSE`), not a grounding failure,
so an ungrounded evidence item can never even reach the grounding checker.
`contradicting_evidence` itself must contain **at least one item**
(`Field(min_length=1)`, not merely be present-but-possibly-empty) — a
provider must explicitly state there is no material contradiction, itself
grounded in a real fact reference, rather than submit an empty list that
satisfies field presence while asserting nothing; no synthetic contradiction
fact is invented on the provider's behalf. A provider can never smuggle in
`confidence`, `probability`, `win_rate`, `expected_profit`,
`predicted_price`, or new entry/stop/target values as extra fields — schema
validation rejects any field beyond this frozen shape.

## Grounding — two independent, mandatory checks

1. **Fact-reference grounding** (`validate_fact_references`) — every
   `fact_refs` entry on a structured evidence item must exist in the
   supplied fact catalog. An unknown/malformed reference is never silently
   dropped or auto-corrected — it fails the whole result.
2. **Numeric grounding** (`validate_numeric_grounding`) — every standalone
   number in the provider's free-text prose must equal a numeric value
   already present in the fact catalog. A dedicated regex
   (`(?<![\w.])([+-]?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?)(%)?(?![\w])`) matches a
   plain signed integer/decimal, **including scientific notation** (`1e-5`,
   `9E9` — `FeatureRow` floats may naturally serialize this way, so a blind
   spot here would let an invented scientific-notation number bypass
   grounding entirely), only when it is not immediately adjacent to a word
   character or leading period — so digits embedded in identifiers such as
   `EMA20`, `RSI14`, `M15`, `H1`, `H4`, or `risk-v0.1` are never treated as
   standalone numeric claims. Numerically equivalent forms (`70` vs `70.0`,
   or `9000000000` vs `9E9`) are matched via `Decimal` equality, not string
   comparison. A number followed immediately by `%` is checked only against
   facts explicitly carrying `unit="percent"` — since no such fact currently
   exists in the catalog, any percent-suffixed claim is rejected outright
   rather than "magically" converted against a same-digit non-percent fact.

Either failure produces `GROUNDING_FAILURE`, never a partial or
auto-corrected result.

## Unsupported-claim policy

A deliberately narrow, deterministic set of literal phrase patterns
(case-insensitive) rejects clearly prohibited affirmative claims:
`guaranteed profit`, `guaranteed buy/sell`, `certain profit`, `pasti
profit/naik/turun`, `probability of profit`, `win probability`, `validated
confidence`, `proven trading edge`, `knows (the) future price`. This is not
a general financial-advice classifier — it is intentionally narrow. Most
negative safety language that *denies* a guarantee (e.g. "bukan jaminan
hasil") is never rejected merely for containing a word like "guarantee"/
"jaminan"/"pasti", because each pattern requires the specific affirmative
phrase, not the bare word. The remaining case — a denial whose wording
happens to contain the affirmative phrase as a literal substring (e.g.
"this is not guaranteed profit" contains "guaranteed profit") — is handled
by a small, local **negation lookback**: a match immediately preceded (within
24 characters) by a negation word ("not"/"never"/"no"/"bukan"/"tidak") is
treated as a denial, not an affirmative claim, and is not rejected. This is a
narrow, per-match, local check — not general negation/NLP handling — so a
genuinely separate affirmative claim elsewhere in the same text is still
caught. A hit produces `INVALID_RESPONSE`, not `AVAILABLE`.

## Result statuses and fallback

```text
AVAILABLE           — validated sections + provider/model/latency_ms/token_usage
UNAVAILABLE         — no provider configured/passed; no network call attempted
TIMEOUT             — bounded timeout exhausted across all attempts
INVALID_RESPONSE    — schema validation failed, or an unsupported claim was found
GROUNDING_FAILURE   — an unknown fact reference or ungrounded number was found
PROVIDER_ERROR      — a non-retryable provider error, or a retryable one exhausted
```

Every result — success or failure — carries a deterministic
`ExplanationProvenance` (context/contract/prompt/schema versions, symbol,
timeframe, analysis timestamps, Technical Bias, strategy/feature/risk
versions, risk status, and **`market_data_provider`** — the authoritative
market-data source, e.g. `"BINANCE"`, taken verbatim from the trusted
`Candle.provider` and never restated or invented by the LLM), never mutated
and never partial. `market_data_provider` is distinct from the `provider`/
`model` fields on `ExplanationResult`, which identify the *explanation*
provider (e.g. a future Gemini/OpenAI adapter), not the market-data source.
A non-`AVAILABLE` result never carries `sections` — there is no partial,
unvalidated AI prose on any failure path.

## Retry and timeout policy (frozen for A1A)

```text
MAX_ATTEMPTS    = 2
TIMEOUT_SECONDS = 15.0
```

`TIMEOUT_SECONDS` was raised from `10.0` to `15.0` after a controlled A1B
live-latency diagnostic (real `GeminiExplanationProvider`, one real Gemini
request, the existing synthetic smoke `AnalysisContext`, no live Binance)
observed a valid `AVAILABLE` response at `10.947s` elapsed — demonstrating
the old `10.0s` per-attempt budget was below real Gemini response latency.
`15.0` gives that observed latency bounded headroom while keeping the
two-attempt worst-case service budget near `30s`, rather than raising the
per-attempt budget further. `MAX_ATTEMPTS` is unchanged; this is a timeout-
policy adjustment only — no change to retry ownership, grounding, schema,
claims, or provider error mapping. See `docs/DECISIONS.md` D74.

`ExplanationService.__init__` validates its configuration fail-fast:
`timeout_seconds` must be `> 0` and `max_attempts` must be `>= 1`, or
construction raises `ValueError` immediately — invalid values are never
silently accepted. Each attempt is wrapped in a bounded `asyncio.wait_for`.
A timeout is retried up to `MAX_ATTEMPTS`, then becomes `TIMEOUT`. A
`ProviderError` with `retryable=True` is retried up to `MAX_ATTEMPTS`, then
becomes `PROVIDER_ERROR`. A `ProviderError` with `retryable=False` fails
immediately on the first attempt — never retried. **An unexpected ordinary
`Exception` raised by a provider adapter** (anything other than
`TimeoutError`/`ProviderError` — e.g. a future A1B adapter's untranslated
SDK error) **is caught and converted to a non-retryable `PROVIDER_ERROR`**,
never allowed to escape `explain()` as an application exception and never
returned as partial AI prose; `BaseException` (task cancellation,
`KeyboardInterrupt`, `SystemExit`) is deliberately not caught. A
well-behaved A1B adapter should still translate its own expected SDK/
network errors into `ProviderError`; this is the last-resort safety net for
the unexpected case. Schema `INVALID_RESPONSE`, `GROUNDING_FAILURE`, and an
unsupported-claim hit are never retried (they happen after a successful
`generate()` call, outside the retry loop). There is no infinite retry and
no background retry task.

## No public endpoint, no provider SDK, no research import

A1A adds no FastAPI route — `POST /api/v1/explanations` and any other
explanation route remain unimplemented; `app/main.py`'s router registration
is untouched. A1A adds no LLM/vision SDK dependency
(`google-generativeai`/`google-genai`/`openai`/`anthropic` or otherwise) and
makes no external network call — every test uses a deterministic fake
provider. No module under `app/explanations/` imports from
`services/engine/research/` (`ml_model`/`ml_economic_target`/`r2_dataset`/
`r2_model`), enforced by a structural test
(`tests/explanations/test_boundaries.py`).

## A1B — concrete Gemini provider (`DONE / ACCEPTED`, D75)

A1B implements the first concrete `ExplanationProvider` — Google Gemini via
`google-genai`'s Interactions API — behind this unchanged A1A core. See
[`docs/A1B_GEMINI_PROVIDER.md`](A1B_GEMINI_PROVIDER.md) for the full detail
(provider/model, stateless `store=false` contract, structured output, retry
ownership, error mapping, secret handling, client lifecycle, offline test
strategy, and the gated live-smoke procedure). A1B was externally accepted
(D75) on real-provider evidence — a controlled real Gemini request reached
`AVAILABLE` end-to-end through this document's own validation path, and
observed provider failures were surfaced safely without breaking
deterministic analysis. **This acceptance is of integration correctness and
graceful-failure behavior, not a Gemini availability SLA** — provider
reliability (SLOs, monitoring, circuit breaking, fallback, load/quota
testing) remains a mandatory A7 requirement before public launch, and A3
must still expose deterministic analysis independently of AI availability
and never surface raw internal failure detail to public clients. See
`docs/DECISIONS.md` D75. The public HTTP endpoint remains deferred to A3.

## Research boundaries (unchanged)

```text
R2C = LOCKED / DO NOT RUN
Phase 12B = LOCKED / DO NOT RUN
2025 MODEL PERFORMANCE = UNCONSUMED
2026 EXTERNAL HOLDOUT = UNTOUCHED
```

A1A does not train, retune, or reference any predictive model; it consumes
only the frozen, already-accepted `features-v0.1`/`trend-baseline-v0.1`/
`risk-v0.1` production outputs.
