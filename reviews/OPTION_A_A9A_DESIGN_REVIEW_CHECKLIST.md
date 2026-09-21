# Option A / A9A Review Checklist — Multi-Strategy + AUTO Router Technical Design Freeze

Starting reviewed HEAD: `da784cd70e7bececb22c956a4d95a7c4bf9840e0` (A8
externally accepted, D116). **Status: REVIEW_PENDING — not yet accepted.**

This is a documentation/architecture-only task. External review boxes
below are left unchecked where they require a reviewer, not the author,
to confirm.

## Scope discipline
- [x] Docs/design only — no executable code changed.
- [x] No test file changed.
- [x] No CI/workflow file changed.
- [x] No migration added or modified.
- [x] No environment/config file changed.
- [x] Zero diff under `services/engine/app/`, `services/engine/tests/`,
      `services/engine/research/`, `services/engine/alembic/`,
      `services/engine/pyproject.toml`, `apps/web/`, and `.github/`
      (verified via `git diff --stat` against the starting HEAD).
- [x] No live Binance request. No live Alpha Vantage request. No live
      Gemini request. No research file read or touched; no previously-
      protected research result consumed.
- [x] No A9B/A9C runtime implementation started (no
      `app/multi_strategy/` package created).

## Starting state
- [x] `git status --short` was clean and `git rev-parse HEAD` exactly
      equaled `da784cd70e7bececb22c956a4d95a7c4bf9840e0` before any edit.

## A0–A8 preserved
- [x] A0–A8 status/acceptance text in `CURRENT_PHASE.md`/`docs/ROADMAP.md`
      unchanged in substance (all remain `DONE / ACCEPTED`).
- [x] `docs/A7_SUPERVISOR_ACCURACY_EXPANSION_SPEC.md`,
      `docs/A8_EXPANDED_TIMEFRAME_TRADING_STYLE_DESIGN.md`,
      `docs/A8B_EXPANDED_TIMEFRAME_FOUNDATION.md`, and
      `docs/A8C_TRADING_STYLE_RISK_ANALYSIS_V2.md` were read but not
      modified.

## Core architectural rule (A8 v2 frozen)
- [x] The design explicitly forbids mutating the semantic contract of
      `GET /api/v2/analysis/{symbol}` or changing the accepted meanings
      of `features-v0.2`/`trend-baseline-v0.2`/`risk-v0.2`/
      `decision-support-analysis-v0.2`.
- [x] A9's implementation is frozen into a new sibling package,
      `services/engine/app/multi_strategy/`, outside `app/trading_modes/`'s
      own frozen v2 contract.
- [x] The design lists specific accepted A8 primitives that may be
      reused by import (`TradingStyle`, `validate_timeframe_v2`,
      `validate_trading_style`, `calculate_features_v2`,
      `evaluate_signal_v2`, the immutable risk/style-horizon config
      shapes, `ReferenceQuoteService`/`BinanceReferenceQuoteProvider`)
      without mutation.
- [ ] *(external review)* Confirm `app/multi_strategy/` as a new sibling
      package is consistent with the precedent A8's own design already
      established for `app/trading_modes/`.

## Strategy family domain
- [x] `StrategyFamily` frozen exactly: `AUTO`/`TREND_FOLLOWING`/
      `MEAN_REVERSION`/`BREAKOUT`/`NEWS`/`SYSTEMATIC_QUANT`.
- [x] `TradingStyle` and primary `Timeframe` explicitly remain separate
      dimensions, never merged with `StrategyFamily`.
- [x] Every `StrategyFamily` is valid with every accepted Style ×
      Timeframe configuration; no compatibility matrix exists.

## Requested vs. selected strategy
- [x] `requested_strategy_family`/`selected_strategy_family` frozen as
      distinct identities.
- [x] Manual request: requested == selected. `AUTO` request: selected is
      always a concrete family, never `AUTO`.
- [x] `AUTO` is explicitly frozen as routing provenance, not the
      executed strategy family — the selected concrete family is what
      A10/A11/A12 performance attribution will consume.

## Version identities
- [x] `TREND_FOLLOWING_VERSION`/`MEAN_REVERSION_VERSION`/
      `BREAKOUT_VERSION`/`NEWS_VERSION`/`SYSTEMATIC_QUANT_VERSION`/
      `AUTO_ROUTER_VERSION`/`RISK_VERSION_V3`/`ANALYSIS_VERSION_V3` all
      frozen with exact string values.
- [x] `feature_version` remains `"features-v0.2"` unchanged — no
      `features-v0.3` introduced.
- [x] No ML model version, probability model, calibrated confidence, or
      profitability model introduced.

## Common strategy decision model
- [x] `StrategyDecision` frozen with identity/decision/audit fields;
      `confidence` remains `None`; `signal_strength` is never a
      probability.
- [x] Each strategy family may use its own score scale; AUTO routing is
      explicitly forbidden from comparing raw scores across families.
- [ ] *(external review)* Confirm the `StrategyDecision` shape is
      sufficient for A9B to implement without further design questions.

## MEAN_REVERSION / BREAKOUT / SYSTEMATIC_QUANT policies
- [x] MEAN_REVERSION v0.1: regime gate `adx14 < 20`; exact directional
      contributions/scores frozen; max abs score 5; BUY>=+4/SELL<=-4;
      explicit `adx14 >= 20` NO_TRADE reason.
- [x] BREAKOUT v0.1: primary event scores frozen; both-true guarded as
      invariant failure; confirmation contributions frozen; max abs
      score 6; BUY>=+4/SELL<=-4; no primary event -> NO_TRADE; no
      future-candle confirmation.
- [x] SYSTEMATIC_QUANT v0.1: six equal-weight factors frozen exactly;
      ties contribute zero; max abs score 6; BUY>=+4/SELL<=-4; explicitly
      not R2B/ML/calibrated probability/validated alpha.
- [x] All three explicitly labeled initial deterministic product policy,
      not claims of optimality — A10 will measure them honestly.
- [ ] *(external review)* Confirm no strategy threshold/formula was
      accidentally miscopied from the source prompt.

## NEWS provider boundary
- [x] Alpha Vantage `NEWS_SENTIMENT` frozen as the initial concrete
      provider candidate, with documented crypto coverage/ticker
      filtering/time filtering/sorting/API-key auth referenced.
- [x] Free-tier quota (25 requests/day) explicitly not assumed
      unlimited; provider unavailability/rate-limit frozen as a normal,
      explicit product state.
- [x] Gemini/LLM explicitly barred from inventing events/timestamps/
      source/relevance or deciding authoritative event facts.
- [x] Provider sentiment explicitly not used as direction authority;
      market reaction from trusted features supplies direction instead.

## NEWS symbol mapping / event model
- [x] Server-owned symbol->ticker mapping frozen for all four canonical
      symbols; client never sends an Alpha Vantage ticker.
- [x] Normalized event model frozen with the required minimum fields;
      `event_id` required to be deterministic from stable provider
      identity fields.
- [x] No persistence, no DB migration, no article-body copying, no LLM
      summarization in A9.

## NEWS freshness + direction policy
- [x] `NEWS_LOOKBACK_SECONDS = 21600` (6h) frozen; no future-dated
      article eligible.
- [x] Successful-but-no-fresh-item explicitly distinguished from
      provider-unavailable: the former is `AVAILABLE`/`NO_TRADE` with
      `NO_FRESH_RELEVANT_NEWS`, the latter is explicitly `UNAVAILABLE`
      — never silently converted to `NO_TRADE`.
- [x] Directional confirmation requires both `volume_zscore20 >= 1.0`
      AND `abs(return_1) >= 0.5 * atr14_pct`; otherwise `NO_TRADE` with
      `NEWS_WITHOUT_MARKET_REACTION_CONFIRMATION`.
- [x] Provider sentiment explicitly not used to decide BUY/SELL in v0.1.

## AUTO router v0.1
- [x] Deterministic, server-owned; no LLM/Gemini; no performance/win-
      rate lookup; no A10/A11 data.
- [x] Frozen priority order NEWS -> BREAKOUT -> TREND_FOLLOWING ->
      MEAN_REVERSION -> SYSTEMATIC_QUANT, each with exact regime
      conditions.
- [x] Explicitly does not compare strategy scores and does not claim to
      select "the most profitable strategy."
- [x] NEWS-unavailable explicitly does not block AUTO — router
      continues through technical families and records the degradation
      in routing audit metadata.

## NEWS call discipline
- [x] Manual TREND_FOLLOWING/MEAN_REVERSION/BREAKOUT/SYSTEMATIC_QUANT
      requests frozen as causing zero news-provider calls.
- [x] Manual NEWS requires the news provider; AUTO may consult it for
      eligibility only, continuing deterministically if unavailable.

## risk-v0.3
- [x] `risk-v0.2` explicitly not mutated; `risk-v0.3` frozen as a
      separately-versioned reuse of the exact accepted risk geometry
      (0.25/1.25/3.0 ATR, TP1/TP2/TP3 = 2R/3R/4R) and the immutable A8
      style-horizon mapping, with no retuning.
- [x] `RiskDecisionV3` frozen to additionally preserve
      `strategy_family`/`strategy_version`; `TradingStyle` remains
      explicit and independent from `Timeframe`.
- [x] A future TREND_FOLLOWING parity test against A8 `risk-v0.2` is
      explicitly required.

## analysis-v0.3
- [x] `GET /api/v2/analysis/{symbol}` explicitly not mutated and remains
      v0.2.
- [x] `GET /api/v3/analysis/{symbol}` frozen as the new boundary with
      required inputs `timeframe`/`trading_style`/`strategy_family`.
- [x] No client-authored feature/score/entry/stop/TP/version/router
      value is ever accepted as fact.
- [x] Provenance frozen exactly: `contract_version =
      "decision-support-analysis-v0.3"`, `feature_version =
      "features-v0.2"`, `risk_version = "risk-v0.3"`, `strategy_version`
      = selected evaluator's version; `router_version =
      "auto-router-v0.1"` for AUTO, `None` for manual.

## analysis-v0.3 product identity
- [x] Top-level `trading_style`/`requested_strategy_family`/
      `selected_strategy_family` frozen; selected is always concrete,
      never AUTO, when available.
- [x] A new `strategy_analysis` surface frozen (not reusing
      `technical_analysis`'s name for every family), carrying
      availability/direction/score/signal_strength/contributions/
      quality_reasons/routing metadata/news evidence metadata as
      applicable.
- [x] `market_overview` continues to use the accepted A8 `features-v0.2`
      seven-timeframe acquisition unchanged.

## NEWS / strategy unavailability
- [x] `NO_TRADE` explicitly distinguished from `STRATEGY_UNAVAILABLE`.
- [x] Manual NEWS unavailable: market overview still succeeds, strategy
      analysis explicitly unavailable, no fabricated strategy/risk
      decision.
- [x] AUTO: NEWS unavailable does not make AUTO unavailable; degradation
      recorded, router continues.

## Reference quote
- [x] Continues reusing `ReferenceQuoteService`/
      `BinanceReferenceQuoteProvider` unmodified — no new entry-price
      provider, no candle-close fallback, no AI-derived entry.
- [x] Risk evaluated only after an available concrete strategy decision
      exists; quote absence degrades only the risk scenario as already
      established by A8.

## A9 configuration boundary
- [x] `services/engine/app/config.py` explicitly not modified for Alpha
      Vantage configuration.
- [x] Package-local settings (`ALPHA_VANTAGE_API_KEY`/
      `ALPHA_VANTAGE_BASE_URL`) frozen to live under
      `app/multi_strategy/`; default base URL frozen; API key optional
      at startup; missing key means NEWS unavailable, not startup
      failure; tests must never depend on a real key.

## Future package / implementation slices
- [x] `services/engine/app/multi_strategy/` frozen as a reasonably flat
      package with proposed `domain.py`/`models.py`/`strategies.py`/
      `router.py` (A9B) and `news.py`/`news_provider.py`/`settings.py`/
      `risk.py`/`analysis.py` (A9C) ownership.
- [x] A9B (Multi-Strategy Core + AUTO Router) and A9C (NEWS + Risk/
      Analysis v3 Integration) frozen as two non-overlapping slices with
      explicit "owns"/"does not own" lists.
- [x] A9 explicitly not `DONE` until both A9B and A9C are separately
      implemented, externally reviewed, and accepted.
- [ ] *(external review)* Confirm the A9B/A9C ownership split is fully
      non-overlapping and jointly covers everything §4–§23 of the design
      requires.

## Live provider acceptance
- [x] A9A/A9B/A9C-implementation-tests all frozen at Alpha Vantage
      calls = 0.
- [x] Exactly one controlled live Alpha Vantage smoke required before
      final A9C acceptance, explicitly scoped as integration evidence
      only (not performance/profitability/SLA evidence), with an
      explicit no-fake-smoke-without-a-key rule.

## Explicit non-scope
- [x] A9 explicitly does not own historical win-rate evaluation,
      `backtest-v0.2`, forward lifecycle/outcomes, A11 persistence,
      Performance analytics/UI, frontend strategy selector, Scanner v2,
      background scheduler, notification delivery, auth, caching/rate
      limiting, provider SLA/failover, Gemini strategy selection, ML
      inference, or R2B model deployment.

## Research isolation
- [x] `R2C = LOCKED / DO NOT RUN`, `Phase 12B = LOCKED / DO NOT RUN`,
      `2025 MODEL PERFORMANCE = UNCONSUMED`, `2026 EXTERNAL HOLDOUT =
      UNTOUCHED` all restated unchanged in the design doc,
      `docs/DECISIONS.md`, and `CURRENT_PHASE.md`.
- [x] `SYSTEMATIC_QUANT` explicitly barred from importing
      `services/engine/research/` or any frozen model artifact; no
      strategy may claim evidence from R2B.
- [x] No protected research result was read in A9A.
- [x] No historical guard baseline SHA moved.

## Final state
- [x] `docs/DECISIONS.md`, `docs/ROADMAP.md`, and `CURRENT_PHASE.md` all
      state **A9 = ACTIVE**, **A9A = REVIEW_PENDING**, **A9B/A9C =
      LOCKED**, and **A10–A14 = LOCKED / FUTURE**.
- [x] No document in this task claims A9 or A9A is accepted, or that any
      A9B/A9C runtime feature exists yet.
- [ ] *(external review)* Confirm the design doc is sufficiently complete
      for A9B implementation to begin safely once A9A is accepted
      (external review, a separate future closeout task, not part of
      this checklist).
