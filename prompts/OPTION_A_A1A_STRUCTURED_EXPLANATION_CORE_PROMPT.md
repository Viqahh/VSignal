# VSignal — Option A Product Track A1A Prompt
## Structured AI Explanation Core — Provider-Neutral, Server-Owned, Grounded

Use **Ponytail FULL**.

Repository:
`Viqahh/VSignal`

Expected starting HEAD:
`963bd34e28f1f78a6c28704c618188045980216a`

External review now accepts A0 after contract hardening.

Accepted product state before this task:

```text
A0 = DONE / ACCEPTED
     decision-support-v0.1

A1 = NEXT
A2+ = LOCKED / FUTURE
```

Accepted research state remains:

```text
R2B = DONE / ACCEPTED
      NOT_SUPPORTED_FOR_ECONOMIC_RESEARCH

R2C = LOCKED / DO NOT RUN
Phase 12B = LOCKED / DO NOT RUN

2025 MODEL PERFORMANCE = UNCONSUMED
2026 EXTERNAL HOLDOUT = UNTOUCHED
```

This task begins **A1A — Structured AI Explanation Core**.

A1A implements the provider-neutral explanation domain/service and its
mechanical grounding/fallback rules.

A1A does **not** connect to Gemini, OpenAI, or any external LLM.

A concrete provider adapter is a later separately reviewed A1B slice.

---

# 1. Goal

Implement the internal explanation core defined by the accepted A0 docs:

```text
docs/PRODUCT_DECISION_SUPPORT_SPEC.md
docs/PRODUCT_ARCHITECTURE.md
docs/AI_EXPLANATION_CONTRACT.md
docs/PRODUCT_UX_CONTENT_GUIDE.md
```

The core must make these A0 guarantees executable:

```text
server-owned AnalysisContext
provider abstraction
strict structured output
numeric grounding
fact-reference grounding
forbidden unsupported-claim checks
bounded timeout
bounded retry
graceful fallback
version metadata
no public explanation endpoint
no research-runtime imports
```

The result must be useful and testable without any network/API key.

---

# 2. Phase state

At start:

```text
A0 = DONE / ACCEPTED

A1 = ACTIVE
A1A = ACTIVE
A1B = LOCKED

A2+ = LOCKED / FUTURE
```

After implementation/tests/CI:

```text
A1 = ACTIVE
A1A = REVIEW_PENDING
A1B = LOCKED pending external review of A1A
```

Do not mark all of A1 DONE.

---

# 3. Mandatory reading

Before coding, read:

```text
CLAUDE.md
AGENTS.md
CURRENT_PHASE.md
README.md

docs/PRODUCT_DECISION_SUPPORT_SPEC.md
docs/PRODUCT_ARCHITECTURE.md
docs/AI_EXPLANATION_CONTRACT.md
docs/PRODUCT_UX_CONTENT_GUIDE.md

docs/FEATURE_SPEC.md
docs/SIGNAL_SPEC.md
docs/RISK_SPEC.md
docs/PERSISTENCE_SPEC.md

services/engine/app/config.py
services/engine/app/market_data/
services/engine/app/features/
services/engine/app/signals/
services/engine/app/risk/
services/engine/app/api/
services/engine/app/main.py

services/engine/pyproject.toml
services/engine/tests/
```

Save this prompt as:

```text
prompts/OPTION_A_A1A_STRUCTURED_EXPLANATION_CORE_PROMPT.md
```

Create:

```text
reviews/OPTION_A_A1A_REVIEW_CHECKLIST.md
```

---

# 4. Scope

Create a new production package:

```text
services/engine/app/explanations/
```

Recommended modules:

```text
__init__.py
models.py
context.py
facts.py
provider.py
prompt.py
grounding.py
claims.py
service.py
```

Exact file split may change if a cleaner design emerges, but keep concerns
separated.

Add the package to setuptools packaging.

Do **not** add a new third-party dependency in A1A.

Existing Python stdlib + Pydantic are sufficient.

---

# 5. Frozen A1A versions

Freeze:

```text
ANALYSIS_CONTEXT_VERSION     = "analysis-context-v0.1"
EXPLANATION_CONTRACT_VERSION = "ai-explanation-v0.1"
EXPLANATION_SCHEMA_VERSION   = "ai-explanation-schema-v0.1"
EXPLANATION_PROMPT_VERSION   = "decision-support-explanation-v0.1"
```

Any future incompatible contract/prompt change requires a new version.

Do not reuse predictive-model version names.

---

# 6. Server-owned `AnalysisContext`

Implement a frozen/immutable Pydantic model representing the trusted context
an explanation may use.

Important:

```text
AnalysisContext is an internal server-owned object.
```

A1A exposes no JSON/request parser that turns arbitrary client JSON directly
into authoritative context.

Prefer a construction function/service such as:

```python
build_analysis_context(...)
```

that receives already-created trusted domain objects and validates their
alignment.

The context may contain/wrap, as appropriate:

```text
latest closed Candle / market snapshot
FeatureRow
SignalDecision
optional system Risk Scenario
market-data provider/source
market_data_as_of
analysis metadata
```

Do not copy research-model output into AnalysisContext.

Do not import any package under:

```text
services/engine/research/
```

---

# 7. Context alignment invariants

Construction must reject inconsistent input.

At minimum verify:

```text
symbol aligned across candle/features/signal/risk when present
timeframe aligned
analysis/open time aligned
candle is closed
feature version aligned
strategy version aligned
risk version aligned when risk is present
timezone-aware UTC timestamps
```

A directional Technical Bias does not imply risk must be available.

Risk scenario is optional.

---

# 8. Risk-scenario context

Implement the hardened A0 semantics.

Recommended product-level status:

```text
AVAILABLE
UNAVAILABLE_NO_REFERENCE_ENTRY
NOT_APPLICABLE
```

When AVAILABLE, explanation context must include provenance equivalent to:

```text
analysis_price
reference_entry
entry_source
entry_as_of
risk_version
stop
targets
risk distance / horizon as available from RiskDecision
```

An AVAILABLE risk scenario must not exist without:

```text
explicit reference_entry provenance
entry_source
entry_as_of
```

A1A does not obtain a live quote.

Tests construct trusted risk context synthetically.

If the risk scenario is unavailable, AI Explanation still works from market
facts + Technical Analysis and must not invent stop/target numbers.

---

# 9. Explicit authoritative fact catalog

Do not dump arbitrary Pydantic objects into the provider prompt.

Build an explicit, versioned fact catalog from AnalysisContext.

Example stable IDs:

```text
market.symbol
market.timeframe
market.close
market.high
market.low
market.volume

feature.ema20
feature.ema50
feature.ema100
feature.rsi14
feature.atr14
feature.adx14
feature.plus_di14
feature.minus_di14
feature.bb_position20
feature.bb_width20
feature.volume_zscore20
feature.return_1
feature.return_3
feature.return_12
feature.return_24h_equivalent
feature.breakout_high20
feature.breakdown_low20

technical.bias
technical.score
technical.signal_strength
technical.contribution.<rule_id>
technical.quality_note.<index>

risk.status
risk.reference_entry
risk.stop
risk.target.1
risk.target.2
risk.target.3
```

This list is illustrative.

Inspect actual domain models and freeze a clear explicit allowlist.

Do not expose:

```text
research metrics
R2B hit rates
Wilson bounds
failed-model probabilities
future candles
backtest outcomes
```

Each fact should carry enough metadata to distinguish:

```text
fact_id
category
value
unit/type where useful
authoritative/source semantics
```

Fact catalog ordering must be deterministic.

---

# 10. Provider-facing request

Define an immutable provider-neutral request object.

It should contain only:

```text
contract/prompt/schema versions
product positioning constraints
Technical Bias terminology
structured fact catalog
required output-section schema
allowed fact IDs
```

Do not expose internal Python object reprs.

Do not expose secrets.

Do not expose research code/results.

The provider request must explicitly state:

```text
- explain supplied facts only;
- do not predict future price;
- do not claim profitability;
- do not produce a confidence/win probability;
- do not manufacture missing facts;
- use fact references;
- contradictions are mandatory;
- if risk.status != AVAILABLE, do not invent risk levels.
```

Prompt serialization must be deterministic.

---

# 11. `ExplanationProvider` protocol

Define a provider-neutral async Protocol/interface.

Conceptually:

```python
class ExplanationProvider(Protocol):
    async def generate(
        self,
        request: ExplanationProviderRequest,
    ) -> object:
        ...
```

The provider layer must not receive database access, research objects, or HTTP
request objects.

Provider metadata returned/recorded by the service must support:

```text
provider
model
latency_ms
token_usage if available
```

No concrete external provider implementation in A1A.

Tests use fake providers only.

---

# 12. Provider raw output schema

Freeze a strict Pydantic provider-output schema.

Use:

```text
extra = forbid
```

Provider-generated content should cover:

```text
market_context
why_technical_bias_exists
supporting_evidence
contradicting_evidence
risk_invalidation
what_would_change_interpretation
limitations
```

Prefer evidence items like:

```text
statement
fact_refs[]
```

Every referenced fact ID must exist in the catalog.

`contradicting_evidence` must always be present, even if it says no material
contradiction is present in the supplied facts.

Do not let the provider return:

```text
confidence
probability
win_rate
expected_profit
predicted_price
new entry/stop/target values
```

Data timestamp/provider provenance should preferably be attached
deterministically by the service from AnalysisContext, rather than regenerated
by AI prose.

---

# 13. Final explanation result

Define immutable result models with the A0 status enum:

```text
AVAILABLE
UNAVAILABLE
TIMEOUT
INVALID_RESPONSE
GROUNDING_FAILURE
PROVIDER_ERROR
```

For every status, preserve:

```text
analysis/context identity
contract version
prompt version
schema version
Technical Bias
deterministic provenance
```

For AVAILABLE include:

```text
validated explanation sections
provider
model
latency_ms
token usage when provided
```

For a failure status:

```text
do not return partial unvalidated AI prose
do not mutate deterministic facts
```

Fallback must be explicit and safe.

---

# 14. Fact-reference grounding

Every `fact_ref` emitted by the provider must exist in the supplied fact
catalog.

Unknown/malformed references:

```text
GROUNDING_FAILURE
```

Do not silently drop unknown references.

Do not auto-correct them by fuzzy matching.

---

# 15. Numeric grounding

Mechanically enforce the accepted A0 A1 rule:

```text
AI Explanation may mention only numeric values already present in the
server-owned AnalysisContext/fact catalog.

Unknown or mutated numeric claim => GROUNDING_FAILURE.
```

Implement a deterministic checker over all provider-generated prose.

Important parser behavior:

- standalone signed integers/decimals count as numeric claims;
- equivalent numeric forms such as `70` and `70.0` may normalize to the same
  Decimal value;
- do not accidentally parse digits embedded in identifiers such as:

```text
EMA20
RSI14
M15
H1
H4
risk-v0.1
```

as standalone numeric claims;
- percentages must not receive a magical conversion. If percent semantics are
  not explicitly represented in the fact catalog, reject them rather than
  guessing;
- timestamps/provider/version strings should be supplied by deterministic
  provenance fields, not free-form AI prose.

Add focused tests.

---

# 16. Unsupported-claim policy

Implement a conservative deterministic checker for clearly prohibited
affirmative claims.

Reject at least obvious phrases/structures equivalent to:

```text
guaranteed profit
guaranteed BUY / SELL
certain profit
pasti profit
pasti naik
pasti turun
probability of profit
win probability
validated confidence
proven trading edge
AI knows future price
```

Do not implement a naive ban on words such as:

```text
jaminan
pasti
guarantee
```

in isolation, because negative safety language may legitimately deny those
claims.

If clearly unsupported affirmative language is emitted:

```text
INVALID_RESPONSE
```

not AVAILABLE.

Keep the checker deliberately narrow/deterministic; do not pretend regex is a
complete financial-advice classifier.

---

# 17. Timeout and retry

The service must enforce a bounded timeout around provider generation.

Freeze a small A1A retry policy, e.g.:

```text
max_attempts = 2
```

Retry only explicitly retryable provider failures.

Do not retry:

```text
schema INVALID_RESPONSE
GROUNDING_FAILURE
unsupported-claim failure
```

Timeout becomes:

```text
TIMEOUT
```

when exhausted.

Explicit provider exception becomes:

```text
PROVIDER_ERROR
```

when exhausted.

No infinite retries.

No background retry task.

---

# 18. Provider unavailable behavior

A1A must support an unconfigured/disabled provider state without throwing an
application-wide failure.

If no provider is configured/passed:

```text
status = UNAVAILABLE
```

Core deterministic context remains intact.

No network call.

---

# 19. No public endpoint in A1A

Do not add:

```text
POST /api/v1/explanations
```

or any other explanation route.

Do not modify FastAPI routing to expose the service publicly.

A1A is an internal service/core package.

A future A3 may expose orchestration after separately reviewing the trust
boundary.

---

# 20. No provider SDK / no live network

A1A must not add:

```text
google-generativeai
google-genai
openai
anthropic
```

or any other LLM SDK.

Do not call any external LLM endpoint.

Do not require an API key.

Tests must be fully offline.

A1B will choose and review a concrete provider adapter separately.

---

# 21. Mechanical immutability checks

Test that provider/service processing cannot mutate:

```text
Candle
FeatureRow
SignalDecision
RiskDecision
AnalysisContext
fact catalog
```

All core A1A models should be immutable/frozen where appropriate.

---

# 22. Research/runtime separation

Add a focused guard/test ensuring production explanation code does not import
from:

```text
research
ml_model
ml_economic_target
r2_dataset
r2_model
```

Do not use R2B metrics anywhere in provider requests.

---

# 23. Tests

Create:

```text
services/engine/tests/explanations/
```

Cover at minimum:

```text
AnalysisContext happy path
closed-candle requirement
symbol mismatch rejection
timeframe mismatch rejection
analysis-time mismatch rejection
feature/strategy/risk version mismatch rejection
UTC enforcement

risk AVAILABLE requires reference-entry provenance
risk unavailable permits explanation
risk unavailable excludes stop/target facts

fact catalog exact deterministic ordering
explicit fact allowlist
no research facts
no future/backtest outcomes

provider request deterministic serialization
required prompt constraints present

strict provider schema
extra field rejected
required contradiction section

known fact_ref accepted
unknown fact_ref -> GROUNDING_FAILURE

grounded number accepted
numeric-equivalent representation accepted
mutated/unknown number -> GROUNDING_FAILURE
EMA20/M15/version identifiers not false-positive numeric claims
unsupported percent conversion rejected

affirmative guaranteed-profit claim -> INVALID_RESPONSE
negative safety wording not rejected merely due to word "guarantee"/"jaminan"

provider None -> UNAVAILABLE
timeout -> TIMEOUT
retryable failure retries only to frozen max
non-retryable provider error -> PROVIDER_ERROR
invalid schema not retried
grounding failure not retried

no partial AI prose on failure
deterministic provenance preserved on failure
domain objects remain immutable

no public FastAPI explanation route
no research import
no external network in tests
```

Use deterministic fake providers.

---

# 24. Documentation

Create:

```text
docs/A1_STRUCTURED_AI_EXPLANATION.md
```

Document:

```text
A1A provider-neutral core architecture
AnalysisContext trust boundary
fact catalog
provider protocol
output schema
grounding
claim checks
fallback statuses
retry/timeout
what is deferred to A1B
```

Update:

```text
CURRENT_PHASE.md
README.md
docs/ROADMAP.md
docs/DECISIONS.md
docs/TESTING_STRATEGY.md
docs/AI_EXPLANATION_CONTRACT.md
```

Mark A0 externally accepted.

Record A1A/A1B decomposition.

Do not weaken any accepted A0 invariant.

---

# 25. Packaging

Update `services/engine/pyproject.toml` so the new production package is
included.

Do not change the ML optional dependencies.

No new dependency is expected.

---

# 26. Scope audit

Expected implementation changes are limited to:

```text
services/engine/app/explanations/
services/engine/tests/explanations/
services/engine/pyproject.toml
docs / prompts / reviews
```

Expected **no changes** under:

```text
services/engine/research/
services/engine/alembic/
apps/web/
```

Existing frozen production engines should not require logic changes:

```text
market_data/
features/
signals/
risk/
persistence/
backtest/
```

If a change to a frozen existing engine appears necessary, STOP and report it
instead of silently modifying it.

---

# 27. Validation

Run:

```bash
cd services/engine
./.venv/bin/ruff check .
./.venv/bin/pytest -q
```

CI must remain green.

No live Binance.
No LLM API.
No provider credential.

---

# 28. Git

Only after tests and scope audit pass:

Preferred commit:

```text
feat: add VSignal structured explanation core
```

Push:

```text
origin/main
```

No amend.
No force push.

Verify CI.

---

# 29. Required final report

Return:

# VSignal A1A Structured AI Explanation Core Report

## Status
PASS / FAIL / BLOCKED

## Phase state
Confirm:

```text
A0 = DONE / ACCEPTED
A1 = ACTIVE
A1A = REVIEW_PENDING
A1B = LOCKED
```

## Versions
List the four A1A version constants.

## AnalysisContext
Explain:
- server ownership
- alignment validation
- risk optionality/provenance

## Fact catalog
Show exact categories/counts and confirm deterministic allowlisting.

## Provider protocol
Explain interface and confirm no concrete external provider exists yet.

## Structured output
Show section/schema design.

## Grounding
Report:
- fact-reference validation
- numeric grounding behavior
- identifier false-positive handling
- failure status

## Unsupported claims
Show deterministic prohibited-claim policy and status.

## Fallback
Show:
- UNAVAILABLE
- TIMEOUT
- INVALID_RESPONSE
- GROUNDING_FAILURE
- PROVIDER_ERROR

## Retry/timeout
Exact frozen values and behavior.

## Security/trust
Confirm:
- no client-authored authoritative context
- no public explanation endpoint
- no research imports
- no secrets
- no network calls in tests

## Research boundaries
Confirm unchanged:

```text
R2C = LOCKED / DO NOT RUN
Phase 12B = LOCKED / DO NOT RUN
2025 MODEL PERFORMANCE = UNCONSUMED
2026 EXTERNAL HOLDOUT = UNTOUCHED
```

## Files
List code/tests/docs.

## Tests
- A1A focused tests
- full engine pytest
- ruff
- CI

## Dependencies
Confirm no LLM SDK/new dependency.

## Scope audit
Confirm no research/alembic/web/frozen-engine logic changes.

## Git
- full SHA
- message
- push
- working tree

## CI
Exact result.

## Deferred to A1B
Explicitly list:
- concrete provider selection
- provider credentials/config
- external HTTP/SDK adapter
- real provider smoke test

End exactly:

`A1A is ready for external review. The structured explanation core is provider-neutral, server-owned, mechanically grounded, and offline-testable; no external LLM provider is integrated, and A1B remains locked pending external approval.`
