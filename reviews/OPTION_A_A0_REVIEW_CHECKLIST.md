# Option A / A0 Review Checklist — Decision-Support Product Specification (`decision-support-v0.1`)

Starting reviewed HEAD: `8f51add0668ca95de9574359a49c295e10dda4a4` (Research
Decision Checkpoint accepted).

## Scope discipline
- [ ] Documentation/specification only — no frontend implementation.
- [ ] No LLM/vision provider (Gemini/OpenAI or otherwise) integrated or called.
- [ ] No database migration added.
- [ ] No model trained or retuned; no feature/label/threshold/ATR/horizon/policy change.
- [ ] No R2C started.
- [ ] No Phase 12B run.
- [ ] No 2025 predictive-model performance accessed.
- [ ] No 2026 external holdout accessed.
- [ ] No accepted research evidence modified (`services/engine/research/*/results/`
      byte-identical before/after).
- [ ] No `services/engine/app/`, `services/engine/alembic/` change.
- [ ] No `apps/web/` implementation change.

## Product positioning
- [ ] `PRODUCT_POSITIONING_VERSION = "decision-support-v0.1"` frozen.
- [ ] Canonical product statement present and matches the accepted Research Decision
      Checkpoint's Option A framing (decision support, not validated prediction).
- [ ] Forbidden claims list present (guaranteed BUY/SELL, validated profit probability,
      validated confidence score, AI knows future price, proven trading edge, personalized
      investment advice).
- [ ] Five-layer information model defined (observed data / deterministic technical analysis /
      user-defined scenario / LLM explanation / unvalidated directional research), with the
      fifth layer explicitly excluded from the user-facing product surface.

## Terminology
- [ ] `Technical Bias` used in place of "signal"/"prediction" for `signals/` `direction`.
- [ ] `Signal Strength` never relabeled "confidence," "win probability," or "probability of
      profit."
- [ ] `signals/` `confidence` (always `null`) never surfaced as a populated value.
- [ ] AI outputs labeled `AI Explanation`/`AI Chart Review`/`AI Summary`, never `AI Prediction`/
      `AI Confidence`/`AI Guaranteed Signal`.
- [ ] Risk layer labeled `System Scenario`/`Risk Distance`/`Target Scenarios`, never a profit
      guarantee.
- [ ] Old concept migration table present: Analisa Sendiri -> Technical Analysis / Market
      Analysis; Analisa Chart -> AI Chart Review; Signal Harian -> Daily Market Scanner /
      Watchlist; Riwayat -> Analysis History / Journal.

## Product modules
- [ ] Module 1 Market Overview specified; works without LLM availability.
- [ ] Module 2 Technical Analysis specified; mandatory disclosure text present; `trend-
      baseline-v0.1` not modified.
- [ ] Module 3 Risk Planner specified; system-generated vs. user-defined scenario kept
      distinct; no calculator implementation.
- [ ] Module 4 AI Explanation specified; five frozen grounding principles present; required
      explanation sections listed; no free-form prediction probability.
- [ ] Module 5 Chart Review specified; reconciliation classifications defined; chart vision
      never silently overrides market data.
- [ ] Module 6 Scanner specified as watchlist/condition scanner, not a validated signal feed;
      no implementation scheduled in A0.
- [ ] Module 7 History/Journal specified; reuses Phase 6 auditability philosophy; no silent
      rewrite of historical results.

## AI contract
- [ ] AI is an optional layer; steps 1-7 of the user workflow render with zero AI availability.
- [ ] Strict structured output / schema validation / bounded timeout / bounded retries /
      fallback-without-AI-prose / prompt-version logging / numeric-immutability checks /
      forbidden-unsupported-claims all specified as requirements for a future implementation.
- [ ] Status enum defined: `AVAILABLE`/`UNAVAILABLE`/`TIMEOUT`/`INVALID_RESPONSE`/
      `GROUNDING_FAILURE`/`PROVIDER_ERROR`.
- [ ] Numeric immutability invariant stated: authoritative numbers never originate from an LLM
      response; AI never duplicates a number as its own independent value.
- [ ] Provider abstraction (`ExplanationProvider`/`ChartVisionProvider`) specified; no
      vendor-specific type/semantic in the domain contract; no provider implemented or called.

## Chart Review contract
- [ ] Reconciliation classifications defined: `MATCH`/`SYMBOL_MISMATCH`/`TIMEFRAME_MISMATCH`/
      `STALE_CHART`/`UNREADABLE_CHART`/`MISSING_CONTEXT`/`DATA_CONFLICT`.
- [ ] Any non-`MATCH` classification is always surfaced to the user, never silently dropped or
      corrected.
- [ ] `ai_chart_reading` always a separate object from `authoritative_market_snapshot`.

## Provider / research boundary
- [ ] Product runtime prohibited from importing `research/ml_model`, `research/
      ml_economic_target`, `research/r2_dataset`, `research/r2_model`.
- [ ] R2B's `NOT_SUPPORTED_FOR_ECONOMIC_RESEARCH` disposition, hit rates, and Wilson bounds
      excluded from user-facing/marketing surfaces; confined to research/audit documentation.
- [ ] Allowed KPI list present (analysis completion rate, AI explanation availability, AI
      latency, schema-validation failure rate, chart mismatch rate, save-to-history rate,
      scanner usage, provider error rate, data freshness failures); profitability/win-rate/
      prediction-accuracy explicitly excluded as primary product KPIs.

## API boundary proposal
- [ ] `GET /api/v1/analysis/{symbol}`, `POST /api/v1/explanations`, `POST /api/v1/chart-review`,
      `POST /api/v1/risk-plans`, `GET /api/v1/history` each specify authoritative inputs/
      outputs, derived outputs, AI-generated outputs, version metadata, provider metadata,
      timestamp semantics, error/fallback behavior.
- [ ] AI-generated prose always in a separate response object from authoritative numeric
      values, in every proposed endpoint.
- [ ] No endpoint implemented in A0.

## Roadmap and phase state
- [ ] A0-A7 roadmap defined; old-phase mapping present (Phase 9 -> A1, Phase 10 -> A2,
      Phase 15 -> A4, Phase 14 -> A6, Phase 17 -> A7).
- [ ] Phase 13 (Probability Calibration) remains LOCKED / FUTURE with stated rationale (no
      accepted predictive probability model to calibrate).
- [ ] `CURRENT_PHASE.md`/`README.md`/`docs/ROADMAP.md`/`docs/DECISIONS.md` updated to reflect
      A0 = REVIEW_PENDING, A1 = LOCKED pending external review, A2+ = LOCKED / FUTURE.
- [ ] Research phase state unchanged: R2A = DONE / ACCEPTED; R2B = DONE / ACCEPTED,
      NOT_SUPPORTED_FOR_ECONOMIC_RESEARCH; R2C = LOCKED / DO NOT RUN; Phase 12B = LOCKED / DO
      NOT RUN; 2025 MODEL PERFORMANCE = UNCONSUMED; 2026 EXTERNAL HOLDOUT = UNTOUCHED.

## Disclosure copy
- [ ] Indonesian disclosure copy present for: technical-analysis, AI explanation,
      chart-review, system risk scenario, daily scanner.
- [ ] Style rules stated (no "jaminan"/"pasti"/"profit tervalidasi"; disclosure shown on every
      relevant view, not just onboarding; AI text never visually dominates deterministic
      sections).

## Validation
- [ ] `git diff -- services/engine/app` empty.
- [ ] `git diff -- services/engine/alembic` empty.
- [ ] `git diff -- services/engine/research` empty.
- [ ] `git diff -- apps/web` empty.
- [ ] Ruff/pytest run if repository policy requires normal validation for a docs-only change.

## Git
- [ ] Separate commit, preferred message `docs: specify VSignal decision-support product
      pivot`.
- [ ] Pushed to `origin/main`, no amend, no force push.
- [ ] CI verified green.
