# Option A / A9A Review Checklist — Multi-Strategy + AUTO Router Technical Design Freeze

Starting reviewed HEAD: `da784cd70e7bececb22c956a4d95a7c4bf9840e0` (A8
externally accepted, D116). **Status: DONE / ACCEPTED (D119).** Final
external review result: PASS, P0=0/P1=0/P2=0, no remaining A9A design
blocker. Accepted head: `1209040138471a167827059402bf871a7ef98628` (D118
hardening head). CI run `35579943712` completed with both `engine` and
`web` jobs green for that exact head. Acceptance basis: D117 design
freeze (`f902456a60848ec97d9d60b3a2f6e5075dcc6fc5`) + D118 external-
review hardening (`1209040138471a167827059402bf871a7ef98628`, four P1
and two P2 findings closed — see the "D118 external-review hardening"
section near the end of this checklist) + D119 final acceptance
(docs-only closeout, this checklist update). **Accepting A9A unlocks
A9B.**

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
- [x] *(external review, D119)* Confirmed `app/multi_strategy/` as a new
      sibling package is consistent with the precedent A8's own design
      already established for `app/trading_modes/` — final review PASS.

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
- [x] (D118) `max_abs_strategy_score` frozen as `int | None`;
      `signal_strength = abs(strategy_score) * 100 //
      max_abs_strategy_score` frozen for every scored, feature-ready
      strategy; a fully-evaluated NO_TRADE may still carry a computed
      score/strength, consistent with accepted A8 behavior; a non-ready
      FeatureRow yields `strategy_score = None`/`signal_strength = None`
      with `FEATURES_NOT_READY`; NEWS is frozen intentionally scoreless
      (`strategy_score`/`max_abs_strategy_score`/`signal_strength`/
      `confidence` all `None` — no invented 100% strength for a
      directional NEWS setup).
- [x] (D118) Common input discipline frozen explicitly for every A9
      strategy evaluator: `feature_version == "features-v0.2"`,
      canonical symbol/timeframe, server-owned FeatureRow identity,
      finite required numeric inputs, no client-authored feature values.
- [x] *(external review, D119)* Confirmed the `StrategyDecision` shape
      is sufficient for A9B to implement without further design
      questions — final review PASS.

## MEAN_REVERSION / BREAKOUT / SYSTEMATIC_QUANT policies
- [x] MEAN_REVERSION v0.1: regime gate `adx14 < 20`; exact directional
      contributions/scores frozen; max abs score 5; BUY>=+4/SELL<=-4;
      explicit `adx14 >= 20` NO_TRADE reason.
- [x] (D118) BREAKOUT v0.1 corrected for score symmetry: bull breakout
      confirmation (volume/ADX/+DI) all frozen positive, bear breakdown
      confirmation (volume/ADX/-DI) all frozen negative — a strongly-
      confirmed bearish breakdown no longer pulls toward zero. Primary
      event scores unchanged (±3); both-true guarded as invariant
      failure; max abs score unchanged (6); BUY>=+4/SELL<=-4; no primary
      event -> NO_TRADE; no future-candle confirmation. A future A9B
      test is required proving fully-confirmed bull = +6 and
      fully-confirmed bear = -6 exactly.
- [x] SYSTEMATIC_QUANT v0.1: six equal-weight factors frozen exactly;
      ties contribute zero; max abs score 6; BUY>=+4/SELL<=-4; explicitly
      not R2B/ML/calibrated probability/validated alpha.
- [x] All three explicitly labeled initial deterministic product policy,
      not claims of optimality — A10 will measure them honestly.
- [x] (D118) Confirmed no other strategy threshold/formula was
      miscopied from the source prompt during hardening review.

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
      `published_at` explicitly documented as article publication time
      only, never the underlying event's real-world occurrence time.
- [x] (D118) Exact deterministic `event_id` formula frozen: SHA-256 over
      `"alpha-vantage-news-v0.1\n" + symbol + "\n" + trimmed URL + "\n" +
      published_at (UTC ISO-8601)` — no `hash()`, no random UUID.
- [x] (D118) Deterministic candidate selection frozen when multiple
      eligible items exist: greatest `published_at`, ties broken by
      lexicographically smallest `event_id`; provider array order never
      authoritative.
- [x] No persistence, no DB migration, no article-body copying, no LLM
      summarization in A9.

## NEWS freshness + post-publication reaction policy
- [x] `NEWS_LOOKBACK_SECONDS = 21600` (6h) frozen; no future-dated
      article eligible; explicitly documented as discovery/freshness
      only, not the direction-determination window.
- [x] Successful-but-no-fresh-item explicitly distinguished from
      provider-unavailable: the former is `AVAILABLE`/`NO_TRADE` with
      `NO_FRESH_RELEVANT_NEWS`, the latter is explicitly `UNAVAILABLE`
      — never silently converted to `NO_TRADE`.
- [x] (D118) Temporal/causal alignment fixed: direction is no longer
      computed from the latest FeatureRow's raw `return_1` (which could
      attribute a pre-publication move to the article, especially on
      H4/D1). A server-owned `news_reaction_return` is now computed from
      the closed candle anchored at/before `published_at`
      (`reaction_anchor_close`) against the latest closed
      `analysis_candle`, with explicit `NEWS_AWAITING_POST_PUBLICATION_CANDLE`
      and `INSUFFICIENT_NEWS_REACTION_HISTORY` NO_TRADE reasons for the
      two edge cases; no future candle is ever read.
- [x] Directional confirmation requires both `volume_zscore20 >= 1.0`
      AND `abs(news_reaction_return) >= 0.5 * atr14_pct`; otherwise
      `NO_TRADE` with `NEWS_WITHOUT_MARKET_REACTION_CONFIRMATION`.
- [x] Provider sentiment explicitly not used to decide BUY/SELL in v0.1.
- [x] (D118) Explicitly documented as a deterministic post-publication
      market-move rule, not proof the article caused the move.

## AUTO router v0.1
- [x] Deterministic, server-owned; no LLM/Gemini; no performance/win-
      rate lookup; no A10/A11 data.
- [x] Frozen priority order NEWS -> BREAKOUT -> TREND_FOLLOWING ->
      MEAN_REVERSION -> SYSTEMATIC_QUANT, each with exact regime
      conditions.
- [x] Explicitly does not compare strategy scores and does not claim to
      select "the most profitable strategy."
- [x] (D118) Post-selection semantics frozen: AUTO applies the priority
      list once, selects exactly one concrete family, evaluates it once,
      and returns that result even if NO_TRADE — it must not fall
      through to a lower-priority family merely because the selected
      evaluator returned NO_TRADE. The one pre-selection exception
      remains NEWS-provider-unavailable (NEWS is simply not eligible for
      the check, not "selected then found NO_TRADE"). SYSTEMATIC_QUANT
      as final fallback may itself return NO_TRADE as a completed
      selection.
- [x] (D118) Explicit routing audit contract frozen for AUTO:
      `router_version`/`selection_reason`/`news_status`/
      `news_degradation_reason` (the last `None` when no degradation
      occurred); manual requests carry `router_version = None` and no
      routing audit; no performance/win-rate data in routing audit.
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
- [x] (D118) Exact requested/selected identity frozen for the manual-
      NEWS-unavailable case: `requested_strategy_family = NEWS`,
      `selected_strategy_family = NEWS` (unchanged despite
      unavailability), `strategy_analysis.status = UNAVAILABLE`,
      `decision = None`, risk decision `= None`. For AUTO with NEWS
      unavailable: `selected_strategy_family` is the selected technical
      family, never `AUTO`, with degradation recorded in the routing
      audit.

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

## Mechanical policy immutability
- [x] (D118, Finding P2) Frozen requirement that all A9 policy
      configuration be mechanically immutable, mirroring A8's
      `RISK_V0_1`/`STYLE_HORIZON_SECONDS` precedent: strategy threshold/
      config objects immutable; NEWS symbol mapping read-only;
      `StrategyFamily -> strategy_version` registry read-only; AUTO
      priority order an immutable tuple; `NEWS_LOOKBACK_SECONDS` and
      scoring thresholds not environment-configurable; no mutable
      dict/list policy object that could alter behavior without a
      version change.

## Future package / implementation slices
- [x] `services/engine/app/multi_strategy/` frozen as a reasonably flat
      package with proposed `domain.py`/`models.py`/`strategies.py`/
      `router.py` (A9B) and `news.py`/`news_provider.py`/`settings.py`/
      `risk.py`/`analysis.py` (A9C) ownership.
- [x] A9B (Multi-Strategy Core + AUTO Router) and A9C (NEWS + Risk/
      Analysis v3 Integration) frozen as two non-overlapping slices with
      explicit "owns"/"does not own" lists.
- [x] (D118, ownership hardening) A9B explicitly frozen to use only a
      synthetic/provider-neutral `NewsRoutingContext` interface to
      exercise router behavior under NEWS-eligible/NEWS-unavailable
      conditions — A9B must not implement any Alpha Vantage
      parsing/network traffic. A9C explicitly owns adapting the real
      provider into that same interface, never redesigning the router's
      deterministic priority logic.
- [x] A9 explicitly not `DONE` until both A9B and A9C are separately
      implemented, externally reviewed, and accepted.
- [x] *(external review, D119)* Confirmed the A9B/A9C ownership split is
      fully non-overlapping and jointly covers everything §4–§26 of the
      design requires (renumbered by D118; A9B's synthetic
      `NewsRoutingContext` boundary explicit) — final review PASS.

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
- [x] `docs/DECISIONS.md`, `docs/ROADMAP.md`, and `CURRENT_PHASE.md`
      stated **A9 = ACTIVE**, **A9A = REVIEW_PENDING**, **A9B/A9C =
      LOCKED**, and **A10–A14 = LOCKED / FUTURE** through D118. As of
      D119, all three now state **A9A = DONE / ACCEPTED** and **A9B =
      UNLOCKED / NEXT** (A9C remains `LOCKED` pending A9B's own
      acceptance; A10–A14 remain `LOCKED / FUTURE`).
- [x] No document in the D117/D118 tasks claimed A9 or A9A was accepted,
      or that any A9B/A9C runtime feature existed yet; no A9B/A9C
      runtime implementation was started during the D119 acceptance
      closeout either.
- [x] *(external review, D119)* Confirmed the design doc is sufficiently
      complete for A9B implementation to begin safely now that A9A is
      accepted — completed in this closeout.

## D119 final acceptance closeout

- [x] D117 design evidence: `docs/DECISIONS.md` D117,
      `f902456a60848ec97d9d60b3a2f6e5075dcc6fc5`.
- [x] D118 hardening evidence: `docs/DECISIONS.md` D118,
      `1209040138471a167827059402bf871a7ef98628`, four P1 and two P2
      findings all closed (see the "D118 external-review hardening"
      section above).
- [x] Final external review result: **PASS** — P0=0, P1=0, P2=0, no
      remaining A9A design blocker.
- [x] Exact accepted A9A head: `1209040138471a167827059402bf871a7ef98628`.
- [x] CI run `35579943712` for that exact head: `engine` = completed /
      success; `web` = completed / success; overall conclusion =
      success.
- [x] Docs-only closeout commit made directly on the D118 head; no
      executable/test/pyproject/API/CI/config/research file changed;
      zero diff under `services/engine/app/`, `services/engine/tests/`,
      `services/engine/research/`, `services/engine/alembic/`,
      `services/engine/pyproject.toml`, `apps/web/`, `.github/`.
- [x] D109–D118 commits/history not amended or rewritten.
- [x] **A9A = DONE / ACCEPTED.** A9B — Multi-Strategy Core + AUTO
      Router — **UNLOCKED / NEXT** (not yet implemented). A9C remains
      `LOCKED` pending A9B's own acceptance. A10–A14 remain `LOCKED /
      FUTURE`. Research isolation (R2C, Phase 12B, 2025 model
      performance, 2026 external holdout) unchanged. Binance
      requests = 0. Alpha Vantage requests = 0. Gemini requests = 0.

## D118 external-review hardening (findings P1×4, P2×2)

A first external review of the D117 A9A design found six contract gaps
(P0=0, P1=4, P2=2), all closed in one consolidated docs/design-only
hardening pass. See `docs/DECISIONS.md` D118 and the design doc's own
D118 annotations for full detail.

- [x] **Finding P1 (BREAKOUT score symmetry)** — bull breakout
      confirmation (volume/ADX/+DI) now frozen all positive, bear
      breakdown confirmation (volume/ADX/-DI) now frozen all negative;
      max abs score unchanged at 6; a fully-confirmed bull now scores
      exactly +6 and a fully-confirmed bear exactly -6, required as a
      future A9B test.
- [x] **Finding P1 (score/strength semantics)** — `max_abs_strategy_score`
      frozen as `int | None`; `signal_strength =
      abs(strategy_score) * 100 // max_abs_strategy_score` frozen for
      every scored, feature-ready strategy with exact per-family maxima
      (TREND_FOLLOWING=8, MEAN_REVERSION=5, BREAKOUT=6,
      SYSTEMATIC_QUANT=6); non-ready and NEWS-scoreless semantics frozen
      explicitly.
- [x] **Finding P1 (NEWS temporal/causal alignment)** — direction no
      longer derived from raw `return_1`; a server-owned
      `news_reaction_return` is now computed from the closed candle
      anchored at/before `published_at` against the latest closed
      analysis candle, with explicit NO_TRADE reasons for the
      not-yet-closed and no-anchor-found edge cases; no future candle
      ever read.
- [x] **Finding P1 (AUTO post-selection semantics)** — AUTO now frozen
      to apply its priority list exactly once, select exactly one
      family, evaluate it once, and return that result even if
      NO_TRADE, with no fallback to a lower-priority family; the one
      pre-selection exception (NEWS provider unavailable) is unchanged.
- [x] **Finding P2 (NEWS item identity/selection)** — exact SHA-256
      `event_id` formula frozen (no `hash()`/UUID); deterministic
      candidate selection (greatest `published_at`, tie-broken by
      smallest `event_id`) frozen; provider array order never
      authoritative.
- [x] **Finding P2 (mechanical policy immutability)** — all A9 policy
      configuration (strategy thresholds, NEWS symbol mapping, the
      family→version registry, the AUTO priority order,
      `NEWS_LOOKBACK_SECONDS`, scoring thresholds) frozen to be
      mechanically immutable and not environment-configurable,
      mirroring A8's accepted `RISK_V0_1`/`STYLE_HORIZON_SECONDS`
      precedent.
- [x] Additional hardening beyond the six findings: an explicit routing
      audit contract (`router_version`/`selection_reason`/`news_status`/
      `news_degradation_reason`) frozen for AUTO; exact
      requested/selected identity frozen for the manual-NEWS-unavailable
      case; A9B/A9C ownership hardened around a synthetic
      `NewsRoutingContext` interface boundary; common input discipline
      frozen explicitly for every A9 strategy evaluator.
- [x] Zero diff against the D117 head for
      `services/engine/app/`, `services/engine/tests/`,
      `services/engine/research/`, `services/engine/alembic/`,
      `services/engine/pyproject.toml`, `apps/web/`, and `.github/`.
- [x] One consolidated hardening commit directly on
      `f902456a60848ec97d9d60b3a2f6e5075dcc6fc5`
      (`docs: harden A9 multi-strategy design`), pushed to `origin/main`.
- [x] `A9A` remains `REVIEW_PENDING` — **no acceptance decision was made
      in this hardening task.** `A9B`/`A9C` remain `LOCKED`.
