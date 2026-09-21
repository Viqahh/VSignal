# Option A / A8A Review Checklist — Expanded-Timeframe + Trading-Style Technical Design Freeze

Starting reviewed HEAD: `f4a09d9290e2ac0f1025ba35cc39310142bc3965` (A7
externally accepted, D108). **Status: DONE / ACCEPTED (D111).** Final
external review result: PASS, no remaining P0/P1/P2 A8A design blocker.
Accepted head: `e61aa38bbcab23bcf8eaf3727ed16a80789b6001` (D110
hardening head). CI run `35562890238` completed with both `engine` and
`web` jobs green for that exact head. Acceptance basis: D109 design
freeze (`d0d9956148a9e2357184df084d2edd8a0038a4dc`) + D110
external-review hardening (`e61aa38bbcab23bcf8eaf3727ed16a80789b6001`)
+ D111 final acceptance (docs-only closeout, this checklist update).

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
      `apps/web/`, and `.github/` (verified via `git diff --stat` against
      the starting HEAD).
- [x] No live Binance request. No live Gemini request. No research file
      read or touched; no previously-protected research result consumed.
- [x] No A8B/A8C runtime implementation started (no `app/trading_modes/`
      package created).

## Starting state
- [x] `git status --short` was clean and `git rev-parse HEAD` exactly
      equaled `f4a09d9290e2ac0f1025ba35cc39310142bc3965` before any edit.

## A0–A7 preserved
- [x] A0–A7 status/acceptance text in `CURRENT_PHASE.md`/`docs/ROADMAP.md`
      unchanged in substance (all remain `DONE / ACCEPTED`).
- [x] No accepted A0–A7 decision entry in `docs/DECISIONS.md` was
      rewritten; only a new D109 entry was appended.
- [x] `docs/A7_SUPERVISOR_ACCURACY_EXPANSION_SPEC.md` was read but not
      modified.

## Frozen legacy engine paths (research guard)
- [x] The design freezes A8's implementation into a new sibling package,
      `services/engine/app/trading_modes/`, outside every path listed in
      `research/r2_model/verify.py`'s `_FROZEN_LEGACY_PRODUCTION_PATHS`
      (`app/market_data`, `app/features`, `app/signals`, `app/risk`,
      `app/backtest`, `app/config.py`, `app/persistence`, the two frozen
      `app/api/` files, and the frozen alembic files).
- [x] The design explicitly forbids solving A8 requirements by editing
      those frozen v0.1 modules.
- [x] The design explicitly forbids moving/weakening the research guard's
      historical baseline SHA or frozen-path list.
- [x] The design lists specific stable legacy primitives (`Candle`,
      `BinanceSpotProvider`, parsing/validation helpers, indicator
      primitives, error primitives) that may be reused by import without
      mutation.
- [x] *(external review, D111)* Confirmed `app/trading_modes/` as a new
      sibling package is consistent with the precedent the research
      guard's own A3B refinement note already established for
      `app/explanations/` — final review PASS.
- [x] (D110, Finding 1) The design explicitly freezes A8B's ownership of
      registering `app.trading_modes` (and any nested subpackage) in
      `services/engine/pyproject.toml`'s existing
      `[tool.setuptools] packages` list — since `pyproject.toml` is not
      part of `_FROZEN_LEGACY_PRODUCTION_PATHS`, this is in scope for
      A8B, not a research-guard violation. A8A itself does not edit
      `pyproject.toml` (verified: zero diff to that file in this task —
      see Mechanical validation below). The design explicitly bars A8B
      from broadening this into a repository-wide packaging cleanup or
      reorganizing another accepted package's configuration, and
      requires an offline packaging/import regression test.

## Future v2 canonical domain
- [x] `TradingStyle` unchanged from A7: `SCALPING`/`DAY_TRADE`/`SWING`/
      `POSITION`.
- [x] Expanded primary Timeframe frozen: `M1`(1m/60s), `M5`(5m/300s),
      `M15`(15m/900s), `M30`(30m/1800s), `H1`(1h/3600s), `H4`(4h/14400s),
      `D1`(1d/86400s) — verified against the accepted v0.1
      `TIMEFRAME_TO_BINANCE`/`TIMEFRAME_SECONDS` for the overlapping
      `M15`/`H1`/`H4` entries (values match exactly).
- [x] Symbols remain exactly `BTCUSDT`/`ETHUSDT`/`BNBUSDT`/`SOLUSDT` — no
      symbol-universe expansion in A8.
- [x] All 28 Style/Timeframe combinations remain valid; no combination
      may be rejected/normalized solely for being unconventional; the
      design gives explicit examples (`SCALPING`+`D1`, `POSITION`+`M1`).

## Binance acquisition facts
- [x] `GET /api/v3/klines` interval support and the 1000-row page cap are
      recorded as implementation constraints, verified against the
      accepted `BinanceSpotProvider.MAX_PAGE_SIZE` and its existing
      chronological pagination behavior.
- [x] No configurable candle timezone introduced; UTC candles only.
- [x] No second exchange/provider introduced.

## Feature history / warm-up fix
- [x] The design derives the 24h-return warm-up requirement directly from
      the accepted `features-v0.1` contract (`return_24h_equivalent` in
      `READINESS_FIELDS`, `_bars_per_24h()` in `app/features/engine.py`)
      rather than inventing a new readiness rule.
- [x] `required_closed_history_bars(timeframe) = max(140,
      bars_per_24h(timeframe) + 1)` is frozen, with the same v0.1 margin
      concept (+5 requested bars).
- [x] Expected request-window targets frozen for all seven timeframes:
      M1=1441, M5=289, M15=140, M30=140, H1=140, H4=140, D1=140 —
      verified arithmetically (`86400/60=1440` steps → 1441 candles;
      `86400/300=288` steps → 289 candles; the remaining five timeframes'
      24h-step count is below the 140-bar v0.1 floor, so the floor
      dominates).
- [x] The design explicitly forbids dropping `return_24h_equivalent`,
      manufacturing missing history, or silently marking a non-ready row
      ready.

## Versioning design
- [x] `FEATURE_VERSION_V2 = "features-v0.2"`,
      `BASELINE_STRATEGY_VERSION_V2 = "trend-baseline-v0.2"`,
      `RISK_VERSION_V2 = "risk-v0.2"`,
      `DECISION_SUPPORT_ANALYSIS_VERSION_V2 =
      "decision-support-analysis-v0.2"` are all frozen and explicitly
      distinct from the accepted v0.1 constants (never overwriting them).
- [x] `trend-baseline-v0.2` is explicitly stated as not an A9
      `StrategyFamily` implementation — only a v0.1 compatibility port.
- [x] A8 explicitly must not add `TREND_FOLLOWING`/`MEAN_REVERSION`/
      `BREAKOUT`/`NEWS`/`SYSTEMATIC_QUANT`/`AUTO` as selectable
      strategies.
- [x] *(external review, D111)* Confirmed no strategy formula/threshold
      was accidentally specified in A8A (that belongs to A9) — final
      review PASS.

## Feature v2 semantics
- [x] `features-v0.2` is required to preserve the same formulas/field
      meanings as `features-v0.1`; its only reasons to exist are the
      expanded timeframe domain, independent versioning, and zero
      mutation of `features-v0.1`.
- [x] Reuse of accepted indicator primitives without changing their
      formulas is explicit.
- [x] Required future parity tests are frozen: for equivalent M15/H1/H4
      candle sequences, every `FeatureRow` field must equal v0.1's output
      except the version identity. No retuning/new/deleted indicator/ML.

## Baseline signal v2 semantics
- [x] `trend-baseline-v0.2` is required to preserve the exact existing
      deterministic scoring logic; explicit prohibition on tuning
      thresholds, adding/removing rules, claiming increased accuracy,
      calling Gemini, or introducing `StrategyFamily` selection.
- [x] Required future parity tests frozen: direction, raw_score,
      technical_score, signal_strength, contributions, quality_reasons
      must match v0.1 on M15/H1/H4 equivalent inputs.

## Risk v0.2 — style-independent from timeframe
- [x] `risk-v0.1` remains frozen; `risk-v0.2` keeps the accepted risk
      geometry (0.25/1.25/3.0 ATR, TP1/TP2/TP3 = 2R/3R/4R) unless
      explicitly changed here — no retuning occurs.
- [x] `TradingStyle` is frozen as an explicit authoritative v0.2 input,
      never derived from `Timeframe`.
- [x] VSignal v0.2 operational holding horizons frozen: SCALPING=3h,
      DAY_TRADE=12h, SWING=5d, POSITION=30d — explicitly labeled
      VSignal product policy, not a universal industry definition.
- [x] Rationale verified against the accepted `risk-v0.1`
      `TIMEFRAME_HORIZON_BARS`: M15+SCALPING = 12×15m = 3h; H1+DAY_TRADE
      = 12×1h = 12h; H4+SWING = 30×4h = 5d — all three match exactly.
      POSITION has no v0.1 predecessor; 30d is a new v0.2 policy value,
      correctly labeled as such.
- [x] v0.2 expiry is explicitly based on TradingStyle absolute duration,
      not a style/timeframe compatibility matrix; examples given
      (SCALPING+D1, POSITION+M1) both remain valid with their style's
      horizon.
- [x] `expires_at = analysis_candle.close_time +
      trading_style_horizon_duration` frozen as the v0.2 formula,
      distinct from v0.1's `horizon_bars * timeframe_duration`.
- [x] `horizon_bars` explicitly not reused as the v0.2 authoritative
      identity; `holding_horizon_seconds` plus `expires_at` are frozen as
      the v0.2 public fields **now**, not deferred as a working name to
      A8C (D110, Finding 5) — frozen duration values in seconds:
      SCALPING=10800, DAY_TRADE=43200, SWING=432000, POSITION=2592000.
- [x] (D110, Finding 4) Mechanical `risk-v0.2` parity against `risk-v0.1`
      is frozen for M15+SCALPING/H1+DAY_TRADE/H4+SWING across candidate
      direction, final direction, entry, ATR, structure reference/stop,
      minimum stop, risk distance, max allowed risk distance, stop,
      TP1/TP2/TP3 price+R, rejection/no-trade reason semantics, and
      `expires_at` — with only version/style-input/horizon-field-shape
      differences allowed; explicitly does not extend to unconventional
      combinations with no v0.1 equivalent (e.g. SCALPING+D1).
- [x] (D110, Finding 2) Authoritative reference entry for risk-v0.2 is
      frozen as a reuse of the accepted
      `app.reference_quotes.ReferenceQuoteService`/Binance Spot
      reference-quote provider — no new provider, no provider redesign;
      client/candle.close/AI extraction are all explicitly barred from
      ever supplying the authoritative entry; unavailable/stale/invalid/
      rate-limited quote degrades only the risk scenario to the v2
      equivalent of `UNAVAILABLE_NO_REFERENCE_ENTRY`, never the
      deterministic technical analysis.

## Analysis v2 HTTP boundary
- [x] `GET /api/v1/analysis/{symbol}` is explicitly not mutated and
      remains v0.1.
- [x] `GET /api/v2/analysis/{symbol}` frozen as the new boundary with
      required client inputs `symbol`/`timeframe`/`trading_style`.
- [x] No `strategy` client parameter in A8 (deferred to A9).
- [x] The v2 response's required authoritative fields are listed and the
      same client-trust-boundary discipline as the accepted v1 route is
      required (no user-authored candle/indicator/entry/stop/target/
      version field accepted as fact).
- [x] (D110, Finding 3) The v2 provenance field is frozen as
      `strategy_version` (populated with `"trend-baseline-v0.2"`), never
      a new `baseline_strategy_version` field — preserving the exact
      `contract_version`/`feature_version`/`strategy_version`/
      `risk_version` vocabulary the accepted v1 `AnalysisVersions` model
      already uses, so A9 can extend the strategy-family dimension later
      without forcing an A8 field rename.
- [x] (D110, Finding 6) API integration is frozen to a **new sibling**
      v2 route/service module registered via `app/main.py`, without
      editing `app/api/analysis.py`/`app/api/analysis_service.py` or the
      historical-guard-frozen `app/api/__init__.py`/
      `app/api/market_data.py`; no exact filename is mandated. A8C must
      include a regression test proving the existing v1 route's accepted
      M15/H1/H4 behavior is unchanged.

## v1 coexistence / non-overlap
- [x] A1 Explanation v0.1, A2 Chart Review v0.1, A3
      `/api/v1/analysis`, A5 History, A6 Scanner, and `backtest-v0.1` are
      all explicitly required to remain exactly as accepted.
- [x] A6 Scanner explicitly frozen at M15/H1/H4, no TradingStyle, no
      routing through analysis-v0.2 — verified against the accepted
      `app/api/scanner_service.py`, which calls the v1
      `AnalysisHttpService` directly.
- [x] A1/A2 Gemini functionality explicitly frozen on the accepted v0.1
      context; no v2-analysis explain/review in A8.
- [x] A5 History explicitly does not gain a new v2 artifact type in A8.
- [x] `backtest-v0.1` explicitly untouched.

## Frontend boundary
- [x] No user-facing frontend selection change in A8; A12 owns Analyze-
      page selection enhancements and Performance UI.
- [x] Explicit list of frontend surfaces A8 must not touch: current
      Analyze controls, `apps/web/lib/product/constants.ts` timeframe
      constants, a Style selector, History filters, Chart Review
      controls, Scanner controls — verified against the current accepted
      `constants.ts` (`SUPPORTED_TIMEFRAMES = ["M15","H1","H4"]`).

## Implementation slices
- [x] A8B (Expanded-Timeframe Foundation) and A8C (Trading-Style Risk +
      Analysis v2) are frozen as two non-overlapping slices with explicit
      "owns" / "does not own" lists.
- [x] A8 is explicitly stated as not `DONE` until both A8B and A8C are
      externally accepted.
- [x] *(external review, D111)* Confirmed the A8B/A8C ownership split is
      fully non-overlapping and jointly covers everything §4–§13 of the
      design requires — final review PASS.

## Research isolation
- [x] `R2C = LOCKED / DO NOT RUN`, `Phase 12B = LOCKED / DO NOT RUN`,
      `2025 MODEL PERFORMANCE = UNCONSUMED`, `2026 EXTERNAL HOLDOUT =
      UNTOUCHED` all restated unchanged in the design doc,
      `docs/DECISIONS.md`, and `CURRENT_PHASE.md`.
- [x] No protected research result was read in A8A.
- [x] No historical guard baseline SHA moved.

## Final state
- [x] `docs/DECISIONS.md`, `docs/ROADMAP.md`, and `CURRENT_PHASE.md`
      stated **A8 = ACTIVE**, **A8A = REVIEW_PENDING**, **A8B/A8C =
      LOCKED**, and **A9–A14 = LOCKED / FUTURE** through D110. As of
      D111, all three now state **A8A = DONE / ACCEPTED** and **A8B =
      UNLOCKED / NEXT** (A8C remains `LOCKED` pending A8B's own
      acceptance; A9–A14 remain `LOCKED / FUTURE`).
- [x] No document in the D109/D110 tasks claimed A8 or A8A was accepted,
      or that any A8B/A8C runtime feature existed yet; no A8B/A8C
      runtime implementation was started during the D111 acceptance
      closeout either.
- [x] *(external review, D111)* Confirmed the design doc is sufficiently
      complete for A8B implementation to begin safely now that A8A is
      accepted — completed in this closeout.

## D110 external-review hardening (findings 1–6)

A first external review of the D109 A8A design found six contract gaps,
all closed in one consolidated docs/design-only hardening pass. See
`docs/DECISIONS.md` D110 and the design doc's own D110 annotations for
full detail.

- [x] **Finding 1** — A8B's ownership of `app.trading_modes` packaging/
      distribution registration in `services/engine/pyproject.toml`'s
      existing `packages` list is frozen, with an offline packaging/
      import regression required and no repository-wide packaging
      cleanup permitted; A8A itself makes zero `pyproject.toml` edit.
- [x] **Finding 2** — the authoritative reference entry for `risk-v0.2`
      is frozen as a reuse of the accepted
      `app.reference_quotes.ReferenceQuoteService`/Binance Spot
      reference-quote provider, with the same client/candle.close/AI-
      never-authoritative trust principle as v1, and the same
      degrade-only-the-risk-scenario behavior on an unusable quote.
- [x] **Finding 3** — the v2 provenance field is frozen as
      `strategy_version` (not a new `baseline_strategy_version` field),
      preserving the accepted `contract_version`/`feature_version`/
      `strategy_version`/`risk_version` vocabulary for future A9
      extension without a field rename.
- [x] **Finding 4** — mechanical `risk-v0.2` parity against `risk-v0.1`
      is frozen for the three original canonical pairs across every
      shared behavioral field, with only version/style-input/horizon-
      field-shape differences allowed, explicitly scoped away from
      unconventional combinations with no v0.1 equivalent.
- [x] **Finding 5** — the v2 horizon field names (`trading_style`,
      `holding_horizon_seconds`, `expires_at`) and their exact second
      values (10800/43200/432000/2592000) are frozen now, not deferred
      to A8C as a working name.
- [x] **Finding 6** — the v2 API integration boundary is frozen to a new
      sibling route/service module registered via `app/main.py`, with
      the two historical-guard-frozen `app/api/` files and the v1 route
      itself untouched, and an explicit A8C requirement to prove v1
      regression-free.
- [x] Zero diff against the D109 head for
      `services/engine/app/`, `services/engine/tests/`,
      `services/engine/research/`, `services/engine/alembic/`,
      `apps/web/`, and `.github/` — including
      `services/engine/pyproject.toml` specifically (verified unchanged
      in D110; A8B, not A8A, will own the eventual packaging edit).
- [x] One consolidated hardening commit directly on
      `d0d9956148a9e2357184df084d2edd8a0038a4dc`
      (`docs: harden A8 technical design`), pushed to `origin/main`.
- [x] `A8A` remained `REVIEW_PENDING` — **no acceptance decision was made
      in this hardening task.** `A8B`/`A8C` remained `LOCKED`.

## D111 final acceptance closeout

- [x] D109 design evidence: `docs/DECISIONS.md` D109,
      `d0d9956148a9e2357184df084d2edd8a0038a4dc`.
- [x] D110 hardening evidence: `docs/DECISIONS.md` D110,
      `e61aa38bbcab23bcf8eaf3727ed16a80789b6001`, Findings 1–6 all closed
      (see above).
- [x] Final external review result: **PASS** — no remaining P0/P1/P2 A8A
      design blocker.
- [x] Exact accepted A8A head: `e61aa38bbcab23bcf8eaf3727ed16a80789b6001`.
- [x] CI run `35562890238` for that exact head: `engine` = completed /
      success; `web` = completed / success; overall conclusion =
      success.
- [x] Docs-only closeout commit made directly on the D110 head; no
      executable/test/migration/CI/config/research/pyproject file
      changed; zero diff under `services/engine/app/`,
      `services/engine/tests/`, `services/engine/research/`,
      `services/engine/alembic/`, `services/engine/pyproject.toml`,
      `apps/web/`, `.github/`.
- [x] D109 and D110 commits/history not amended or rewritten.
- [x] **A8A = DONE / ACCEPTED.** A8B Expanded-Timeframe Foundation =
      **UNLOCKED / NEXT** (not yet implemented). A8C remains `LOCKED`
      pending A8B's own acceptance. A9–A14 remain `LOCKED / FUTURE`.
      Research isolation (R2C, Phase 12B, 2025 model performance, 2026
      external holdout) unchanged. Binance requests = 0. Gemini
      requests = 0.
