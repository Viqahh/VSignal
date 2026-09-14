# A1 Structured AI Explanation — A1A Core (`ai-explanation-v0.1`)

**Status: A1A — REVIEW_PENDING.** A1A implements the provider-neutral
explanation domain/service that makes the accepted A0 guarantees executable.
No external LLM/vision provider is integrated or called — a concrete adapter
is a separately reviewed **A1B** slice. No public HTTP endpoint exists yet;
A1A is an internal service package.

```text
A0  = DONE / ACCEPTED   (decision-support-v0.1)
A1  = ACTIVE
A1A = REVIEW_PENDING    (this document)
A1B = LOCKED pending external review of A1A
A2+ = LOCKED / FUTURE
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

Tests: `services/engine/tests/explanations/` (65 tests, fully offline —
every provider is a deterministic fake; no network call anywhere).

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
- a naive (non-UTC-aware) timestamp anywhere;
- a risk scenario supplied for a `NO_TRADE` Technical Bias (not applicable);
- an `AVAILABLE` risk scenario without explicit `entry_source`/`entry_as_of`
  provenance.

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
`contradicting_evidence` are lists of `{statement, fact_refs[]}`.
`contradicting_evidence` is a required field — a provider must say there is
no material contradiction rather than omit the section. A provider can never
smuggle in `confidence`, `probability`, `win_rate`, `expected_profit`,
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
   (`(?<![\w.])([+-]?\d+(?:\.\d+)?)(%)?(?![\w])`) matches a plain signed
   integer/decimal only when it is not immediately adjacent to a word
   character or leading period — so digits embedded in identifiers such as
   `EMA20`, `RSI14`, `M15`, `H1`, `H4`, or `risk-v0.1` are never treated as
   standalone numeric claims. Numerically equivalent forms (`70` vs `70.0`)
   are matched via `Decimal` equality, not string comparison. A number
   followed immediately by `%` is checked only against facts explicitly
   carrying `unit="percent"` — since no such fact currently exists in the
   catalog, any percent-suffixed claim is rejected outright rather than
   "magically" converted against a same-digit non-percent fact.

Either failure produces `GROUNDING_FAILURE`, never a partial or
auto-corrected result.

## Unsupported-claim policy

A deliberately narrow, deterministic set of literal phrase patterns
(case-insensitive) rejects clearly prohibited affirmative claims:
`guaranteed profit`, `guaranteed buy/sell`, `certain profit`, `pasti
profit/naik/turun`, `probability of profit`, `win probability`, `validated
confidence`, `proven trading edge`, `knows (the) future price`. This is not
a general financial-advice classifier — it is intentionally narrow. Negative
safety language that *denies* a guarantee (e.g. "this is not a guarantee of
profit", "bukan jaminan hasil") is never rejected merely for containing a
word like "guarantee"/"jaminan"/"pasti", because each pattern requires the
specific affirmative phrase, not the bare word. A hit produces
`INVALID_RESPONSE`, not `AVAILABLE`.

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
versions, risk status), never mutated and never partial. A non-`AVAILABLE`
result never carries `sections` — there is no partial, unvalidated AI prose
on any failure path.

## Retry and timeout policy (frozen for A1A)

```text
MAX_ATTEMPTS    = 2
TIMEOUT_SECONDS = 10.0
```

Each attempt is wrapped in a bounded `asyncio.wait_for`. A timeout is
retried up to `MAX_ATTEMPTS`, then becomes `TIMEOUT`. A `ProviderError` with
`retryable=True` is retried up to `MAX_ATTEMPTS`, then becomes
`PROVIDER_ERROR`. A `ProviderError` with `retryable=False` fails immediately
on the first attempt — never retried. Schema `INVALID_RESPONSE`,
`GROUNDING_FAILURE`, and an unsupported-claim hit are never retried (they
happen after a successful `generate()` call, outside the retry loop). There
is no infinite retry and no background retry task.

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

## Deferred to A1B

- Selecting and implementing a concrete `ExplanationProvider` (Gemini,
  OpenAI, or another candidate).
- Provider credentials/configuration.
- The external HTTP/SDK adapter itself.
- A real provider smoke test (network-dependent, out of scope for A1A's
  fully-offline test suite).

A1B requires its own separate external review before any of the above is
implemented — A1A does not pre-select a provider.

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
