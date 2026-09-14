# Option A / A1A Review Checklist — Structured AI Explanation Core (`ai-explanation-v0.1`)

**Status: A1A = DONE / ACCEPTED** (externally accepted, including the D70
hardening pass in this checklist's last section). A1B (Gemini provider
adapter) is now implemented behind this unchanged core — see
`reviews/OPTION_A_A1B_REVIEW_CHECKLIST.md`.

Starting reviewed HEAD: `963bd34e28f1f78a6c28704c618188045980216a` (A0
externally accepted after contract hardening).

## Scope discipline
- [ ] No connection to Gemini, OpenAI, Anthropic, or any external LLM/vision provider.
- [ ] No new third-party dependency added (`services/engine/pyproject.toml`
      dependencies list unchanged; only the packages list gained
      `"app.explanations"`).
- [ ] No public FastAPI route/router added (`app/main.py` unchanged; no
      `POST /api/v1/explanations` or similar).
- [ ] No database migration added.
- [ ] No frontend change (`apps/web/` untouched).
- [ ] No research import anywhere under `app/explanations/` — no
      `research`/`ml_model`/`ml_economic_target`/`r2_dataset`/`r2_model`
      (structurally guarded by a test).
- [ ] No model trained or retuned; no feature/label/threshold/ATR/horizon/
      policy change.
- [ ] No R2C started; no Phase 12B run.
- [ ] No 2025 predictive-model performance accessed; no 2026 access.
- [ ] No change to `services/engine/app/market_data|features|signals|risk|
      persistence|backtest/` (frozen engines reused, not modified).
- [ ] No change to `services/engine/alembic/`, `services/engine/research/`,
      `apps/web/` (verified via empty `git diff`).

## Versions
- [ ] `ANALYSIS_CONTEXT_VERSION = "analysis-context-v0.1"` frozen.
- [ ] `EXPLANATION_CONTRACT_VERSION = "ai-explanation-v0.1"` frozen.
- [ ] `EXPLANATION_SCHEMA_VERSION = "ai-explanation-schema-v0.1"` frozen.
- [ ] `EXPLANATION_PROMPT_VERSION = "decision-support-explanation-v0.1"` frozen.
- [ ] None of these reuse a predictive-model version name.

## Server-owned AnalysisContext
- [ ] `build_analysis_context` accepts only already-trusted domain objects
      (`Candle`/`FeatureRow`/`SignalDecision`/optional `RiskDecision`) —
      no JSON/request parser turns client-supplied data into this object.
- [ ] Construction rejects: non-closed candle; symbol/timeframe/analysis-
      open-time mismatch across candle/features/signal(/risk); feature_version/
      strategy_version mismatch; a naive (non-UTC) timestamp anywhere.
- [ ] A directional Technical Bias does not force a risk scenario to exist.
- [ ] Risk status covers `AVAILABLE`/`UNAVAILABLE_NO_REFERENCE_ENTRY`/
      `NOT_APPLICABLE`; `AVAILABLE` requires explicit `entry_source`/
      `entry_as_of` provenance; a `NO_TRADE` bias with a supplied risk
      decision is rejected as inconsistent.
- [ ] `AnalysisContext`/`RiskContext` and all wrapped domain objects are frozen.

## Fact catalog
- [ ] `build_fact_catalog` draws only from an explicit
      `market.*`/`feature.*`/`technical.*`/`risk.*` allowlist.
- [ ] Ordering is deterministic (same context -> identical catalog).
- [ ] No research metric, R2B hit rate/Wilson bound, future candle, or
      backtest outcome ever reachable.
- [ ] Risk facts beyond `risk.status` appear only when risk status is
      `AVAILABLE` (stop/target facts excluded otherwise).

## Provider protocol
- [ ] `ExplanationProvider` is a `Protocol`; no concrete implementation
      exists in A1A.
- [ ] The provider receives no database access, no research objects, no
      HTTP request object — only `ExplanationProviderRequest`.
- [ ] Tests use fake providers only; no network call anywhere in the suite.

## Provider-facing request
- [ ] Deterministic serialization (same fact catalog -> equal request).
- [ ] Carries versions, Technical Bias terminology, fact catalog, allowed
      fact-id allowlist, required output sections, and the fixed prompt
      constraints (explain supplied facts only; no future-price prediction;
      no profitability claim; no confidence/win-probability; no manufactured
      facts; fact references required; contradicting evidence mandatory; no
      invented risk levels when risk is not `AVAILABLE`).
- [ ] No internal Python object repr, secret, or research code/result exposed.

## Structured output schema
- [ ] `ProviderExplanationOutput` uses `extra = "forbid"`.
- [ ] Required sections: `market_context`, `why_technical_bias_exists`,
      `supporting_evidence`, `contradicting_evidence`,
      `risk_invalidation`, `what_would_change_interpretation`, `limitations`.
- [ ] `contradicting_evidence` is a required field (mandatory even if empty/none-found).
- [ ] `confidence`/`probability`/`win_rate`/`expected_profit`/
      `predicted_price`/new entry-stop-target values are structurally
      impossible (extra fields rejected).

## Grounding
- [ ] Fact-reference grounding: every `fact_refs` entry must exist in the
      catalog; unknown reference -> `GROUNDING_FAILURE`, never silently
      dropped or auto-corrected.
- [ ] Numeric grounding: standalone numbers in prose must match a catalog
      value (via `Decimal` equality, so `70`/`70.0` are equivalent).
- [ ] `EMA20`/`RSI14`/`M15`/`H1`/`H4`/`risk-v0.1`-style identifiers are never
      treated as standalone numeric claims.
- [ ] A percent-suffixed number is checked only against `unit="percent"`
      facts — no percent is available in the current catalog, so any
      percent claim is rejected rather than "magically" converted.

## Unsupported-claim policy
- [ ] Deterministic, narrow phrase list rejects clear affirmative claims
      (guaranteed profit/buy/sell, certain profit, pasti profit/naik/turun,
      probability of profit, win probability, validated confidence, proven
      trading edge, knows the future price).
- [ ] Negative safety wording that denies a guarantee (containing
      "guarantee"/"jaminan"/"pasti" without the prohibited affirmative
      phrase) is never rejected.
- [ ] A hit yields `INVALID_RESPONSE`, not `AVAILABLE`.

## Fallback statuses
- [ ] `UNAVAILABLE` when no provider is configured/passed — no network call attempted.
- [ ] `TIMEOUT` when the bounded timeout is exhausted across all attempts.
- [ ] `INVALID_RESPONSE` on schema-validation failure or an unsupported claim.
- [ ] `GROUNDING_FAILURE` on an unknown fact reference or ungrounded number.
- [ ] `PROVIDER_ERROR` on a non-retryable provider error, or a retryable one
      exhausted after the frozen max attempts.
- [ ] No non-`AVAILABLE` result ever carries `sections` (no partial AI prose).
- [ ] `ExplanationProvenance` is present, deterministic, and unmutated on
      every status, success or failure.

## Retry and timeout
- [ ] `MAX_ATTEMPTS = 2`, `TIMEOUT_SECONDS = 10.0` frozen for A1A.
- [ ] A non-retryable `ProviderError` fails immediately (no retry).
- [ ] A retryable `ProviderError` or a timeout retries up to `MAX_ATTEMPTS`,
      then resolves to `PROVIDER_ERROR`/`TIMEOUT` respectively.
- [ ] Schema `INVALID_RESPONSE`, `GROUNDING_FAILURE`, and an unsupported-claim
      hit are never retried (they occur after a successful `generate()` call).
- [ ] No infinite retry loop; no background retry task.

## Tests
- [ ] `services/engine/tests/explanations/` covers every behavior listed in
      the A1A prompt §23 (context alignment, risk optionality/provenance,
      fact catalog, prompt request, schema, grounding, claims, fallback/
      retry/timeout, immutability, boundaries) — 65 tests, all offline.
- [ ] Full engine suite passes: 1164 passed, 89 skipped (was 1099 passed
      before this task).
- [ ] `./.venv/bin/ruff check .` clean.

## Documentation
- [ ] `docs/A1_STRUCTURED_AI_EXPLANATION.md` created, documenting the A1A
      architecture, trust boundary, fact catalog, provider protocol, output
      schema, grounding, claim checks, fallback statuses, retry/timeout, and
      what is deferred to A1B.
- [ ] `CURRENT_PHASE.md`, `README.md`, `docs/ROADMAP.md`, `docs/DECISIONS.md`
      (new D68), `docs/TESTING_STRATEGY.md`, `docs/AI_EXPLANATION_CONTRACT.md`
      updated to mark A0 = `DONE / ACCEPTED`, A1 = `ACTIVE`,
      A1A = `REVIEW_PENDING`, A1B = `LOCKED pending external review of A1A`.
- [ ] Research status unchanged: R2A = `DONE / ACCEPTED`; R2B = `DONE /
      ACCEPTED, NOT_SUPPORTED_FOR_ECONOMIC_RESEARCH`; R2C = `LOCKED / DO NOT
      RUN`; Phase 12B = `LOCKED / DO NOT RUN`; 2025 MODEL PERFORMANCE =
      `UNCONSUMED`; 2026 EXTERNAL HOLDOUT = `UNTOUCHED`.

## Git
- [ ] Separate commit, preferred message `feat: add VSignal structured
      explanation core`.
- [ ] Pushed to `origin/main`, no amend, no force push.
- [ ] CI verified green.

## External-review hardening (D70)
- [ ] `_require_utc()` enforces `utcoffset() == timedelta(0)` exactly — a
      `+07:00`/`+08:00` timestamp is rejected, not just a naive one.
- [ ] UTC checked on: candle open/close/fetched_at, features open_time,
      signal analysis_open_time, market_data_as_of, entry_as_of, risk
      analysis_open_time (when risk supplied), risk expires_at (when
      AVAILABLE).
- [ ] Risk alignment validates `candidate_direction == signal.direction`
      and `risk_version == app.risk.config.RISK_VERSION` for every supplied
      risk object, including one whose `entry is None` — never skipped.
- [ ] `risk.direction` (post-filter) is NOT required to equal the Technical
      Bias — only `candidate_direction` is checked.
- [ ] A legitimate candidate-BUY-reduced-to-NO_TRADE risk object is a valid
      `UNAVAILABLE_NO_REFERENCE_ENTRY`, not an alignment error.
- [ ] `EvidenceItem.fact_refs` requires >=1 entry (`Field(min_length=1)`) —
      an empty list is a schema failure, never reaches grounding.
- [ ] `contradicting_evidence` requires >=1 item (`Field(min_length=1)`) —
      an empty list is rejected, not merely "present."
- [ ] `ExplanationProvenance.market_data_provider` is populated from the
      trusted `Candle.provider` and present on every result status
      (AVAILABLE/UNAVAILABLE/TIMEOUT/GROUNDING_FAILURE/INVALID_RESPONSE/
      PROVIDER_ERROR).
- [ ] An unexpected ordinary `Exception` from a provider is caught and
      becomes a safe, non-retried `PROVIDER_ERROR` — `explain()` never
      raises; `BaseException` is not caught.
- [ ] `ExplanationService.__init__` raises `ValueError` for
      `timeout_seconds <= 0` or `max_attempts < 1`; frozen defaults
      (`TIMEOUT_SECONDS=10.0`, `MAX_ATTEMPTS=2`) unchanged.
- [ ] Numeric grounding matches scientific notation (`1e-5`, `9E9`) via
      `Decimal` equality; identifier exclusions (`EMA20`/`RSI14`/`M15`/
      `H1`/`H4`/`risk-v0.1`) still hold; an invented scientific-notation
      number is still rejected.
- [ ] Unsupported-claim checker is negation-aware: "this is not guaranteed
      profit" / "this is not a guarantee of profit" / Indonesian negative
      denials are not rejected; bare affirmative claims remain rejected; a
      genuinely separate affirmative claim elsewhere in the same text is
      still caught.
- [ ] All prior 65 A1A tests retained and passing; suite grew to 96 tests.
- [ ] No new provider integrated; no public endpoint added; no A1B begun;
      no scope broadened beyond the nine findings.
- [ ] A1A remains `REVIEW_PENDING`; A1B remains `LOCKED pending external
      review of A1A`.
- [ ] Separate commit, preferred message `fix: harden VSignal A1A
      explanation contracts`, pushed to `origin/main`, no amend, no force
      push, CI verified green.
