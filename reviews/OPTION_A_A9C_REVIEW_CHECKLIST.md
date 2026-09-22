# Option A / A9C Review Checklist — NEWS + Risk/Analysis v3 Integration Implementation

Starting reviewed HEAD: `d44c8e9a4af07bf5f1954b4a79b9748d60313126` (A9B
externally accepted, D122). **Status: REVIEW_PENDING (D123
implementation, D124 hardening, D125 live provider smoke PASSED).**
Final implementation review result: **PASS, P0=0/P1=0/P2=0**. The
required controlled live Alpha Vantage smoke was performed in D125 and
**passed** (`LIVE_ALPHA_VANTAGE_SMOKE = PASSED`). A9C is still **not yet
accepted** — the final acceptance closeout is a separate future
decision. External review boxes below are left unchecked where they
require a reviewer, not the author, to confirm.

## Scope discipline
- [x] Only `services/engine/app/multi_strategy/news.py`,
      `news_provider.py`, `settings.py`, `risk.py`, `analysis.py`
      (all new), `services/engine/app/api/analysis_v3.py`/
      `analysis_v3_service.py` (new), `services/engine/app/main.py`
      (v3 router registration + narrow docstring update), and new A9C
      test files were changed in executable/config scope.
- [x] No accepted A9B file (`__init__.py`/`domain.py`/`models.py`/
      `errors.py`/`strategies.py`/`router.py`) was modified.
- [x] No accepted A9B test was modified.
- [x] No CI/workflow file changed.
- [x] No migration added or modified.
- [x] `services/engine/pyproject.toml` was not touched —
      `app.multi_strategy` was already registered by A9B; no dependency
      added (Alpha Vantage HTTP uses the already-installed `httpx`).
- [x] Zero diff under `services/engine/app/trading_modes/`,
      `services/engine/app/market_data/`, `services/engine/app/features/`,
      `services/engine/app/signals/`, `services/engine/app/risk/`,
      `services/engine/app/reference_quotes/`,
      `services/engine/app/analysis/`, `services/engine/app/backtest/`,
      `services/engine/app/persistence/`, `services/engine/app/config.py`,
      `services/engine/app/__init__.py`, `services/engine/app/api/analysis.py`,
      `services/engine/app/api/analysis_service.py`,
      `services/engine/app/api/analysis_v2.py`,
      `services/engine/app/api/analysis_v2_service.py`,
      `services/engine/app/api/__init__.py`,
      `services/engine/app/api/market_data.py`, `services/engine/alembic/`,
      `services/engine/research/`, `apps/web/`, and `.github/` (verified
      via `git diff --stat` against the starting HEAD).
- [x] No live Binance request. No live Alpha Vantage request. No live
      Gemini request. No research file read or touched.
- [x] No History v3, no `sign_artifact()` call, no
      `X-VSignal-History-Capture` header, no Gemini/explanation-v3/
      chart-review-v3.
- [x] No A10 scope implemented.

## Starting state
- [x] `git status --short` was clean and `git rev-parse HEAD` exactly
      equaled `d44c8e9a4af07bf5f1954b4a79b9748d60313126` before any edit.
      CI run `35589885939` confirmed green on both `engine`/`web` for
      that exact head before editing.

## A0–A9B preserved
- [x] A0–A8, A9A, and A9B status/acceptance text is unchanged in
      substance (all remain `DONE / ACCEPTED`).
- [x] `docs/A9_MULTI_STRATEGY_AUTO_ROUTER_DESIGN.md` and
      `docs/A9B_MULTI_STRATEGY_CORE_AUTO_ROUTER.md` were read but not
      modified.
- [x] No accepted decision entry in `docs/DECISIONS.md` was rewritten;
      only a new D123 entry was appended.

## A9B consumption discipline
- [x] A9C consumes A9B exclusively through its accepted public module
      contracts: `StrategyFamily`, `STRATEGY_VERSIONS`,
      `StrategyDecision`, `NewsRoutingStatus`, `NewsRoutingContext`,
      `RoutingAudit`, `route_auto()`, `evaluate_technical_strategy()`.
- [x] `route_auto()` itself was never modified — the NEWS→AUTO
      adaptation lives entirely in A9C's own `evaluate_news()` producing
      an already-accepted `NewsRoutingContext` shape.
- [ ] *(external review)* Confirm no A9B redesign or undocumented
      behavior change was introduced to make A9C's integration easier.

## Version identities
- [x] `RISK_VERSION_V3 = "risk-v0.3"` and
      `DECISION_SUPPORT_ANALYSIS_VERSION_V3 =
      "decision-support-analysis-v0.3"` frozen exactly.
- [x] `features-v0.2` and `auto-router-v0.1` reused unchanged; no
      `features-v0.3`/ML/confidence/probability version exists anywhere
      in A9C.

## Package-local NEWS settings
- [x] `NewsSettings` owns only `alpha_vantage_api_key`/
      `alpha_vantage_base_url`; missing key is valid at startup; blank/
      whitespace-only key normalizes to `None` — mechanically tested.
- [x] Settings object is frozen — mechanically tested.
- [x] No NEWS threshold/lookback/ticker mapping/strategy/risk/AUTO
      policy is environment-configurable.
- [x] `app/config.py` was not modified.

## NEWS frozen policy
- [x] `NEWS_LOOKBACK_SECONDS == 21_600`, not environment-configurable —
      mechanically tested.
- [x] `NEWS_SYMBOL_MAP` exact values, `MappingProxyType`-backed, rejects
      item assignment — mechanically tested.
- [x] `ALPHA_VANTAGE_NEWS_SENTIMENT` frozen provider identity; the
      client never supplies the ticker.

## Stable NEWS result / reason codes
- [x] `NO_FRESH_RELEVANT_NEWS`/`NEWS_AWAITING_POST_PUBLICATION_CANDLE`/
      `INSUFFICIENT_NEWS_REACTION_HISTORY`/
      `NEWS_WITHOUT_MARKET_REACTION_CONFIRMATION` all defined and
      reached by dedicated tests.
- [x] `NEWS_PROVIDER_NOT_CONFIGURED`/`NEWS_PROVIDER_RATE_LIMITED`/
      `NEWS_PROVIDER_UNAVAILABLE`/`NEWS_PROVIDER_INVALID_RESPONSE` all
      defined and reached by dedicated provider tests.
- [x] No API key, raw response body, traceback, provider exception
      repr, or arbitrary Alpha Vantage error text is ever surfaced as a
      public reason string — mechanically tested
      (`test_no_raw_provider_message_or_api_key_leaked`).

## Normalized `NewsEvent` / event identity
- [x] `NewsEvent` mechanically enforces canonical symbol, provider
      identity, non-empty source/title after trim, an `http(s)` URL
      with a host, exact UTC `published_at`/`fetched_at`, and that
      `event_id` matches the recomputed canonical hash.
- [x] `compute_event_id()` matches the exact accepted material
      (`"alpha-vantage-news-v0.1\n" + symbol + "\n" + url + "\n" +
      published_at`); deterministic across separate fetches; unaffected
      by `fetched_at` — mechanically tested.
- [x] No `hash()`, no UUID, no `fetched_at`/sentiment/response-index in
      the identity material.

## Deterministic selection
- [x] Fresh-window lower/upper bounds exact (`reference_time - 6h`
      through `reference_time`, inclusive); future events excluded —
      mechanically tested.
- [x] Greatest `published_at` wins; ties broken by smallest `event_id`;
      provider array order never changes the result — mechanically
      tested both directions.
- [x] Duplicate provider items resolve deterministically via
      `(source, title, url)`, never "first response item wins" —
      mechanically tested.

## Alpha Vantage provider
- [x] Exact request contract proven: `function=NEWS_SENTIMENT`, mapped
      `tickers`, `time_from`/`time_to` (UTC `YYYYMMDDTHHMM`),
      `sort=LATEST`, `limit=50`, `apikey`.
- [x] `httpx.MockTransport` used throughout; no live Alpha Vantage call.
- [x] 200/empty-feed, 429, 5xx, bad JSON, `Note`/`Information`/
      `Error Message`, missing/non-list `feed`, all-malformed non-empty
      `feed`, one-malformed-one-valid, and exact UTC `time_published`
      parsing are all covered.

## Pure NEWS evaluator
- [x] `evaluate_news()` takes no network/settings/Gemini dependency;
      validates `features-v0.2`, canonical symbol/timeframe, readiness,
      alignment, exact UTC timestamps, a closed analysis candle, and
      finite/non-negative required fields.
- [x] Provider `UNAVAILABLE` never fabricates a `NO_TRADE` — mechanically
      tested.
- [x] `NEWS_AWAITING_POST_PUBLICATION_CANDLE` triggers at `published_at
      >= analysis_candle.close_time` (both equal and after) —
      mechanically tested.
- [x] Reaction-anchor selection is the latest trusted closed candle with
      `close_time <= published_at`; no anchor → `INSUFFICIENT_NEWS_
      REACTION_HISTORY` — mechanically tested.
- [x] `news_reaction_return = analysis_candle.close / anchor.close - 1`
      (`Decimal`), never `FeatureRow.return_1` — mechanically tested.
- [x] Directional confirmation requires `volume_zscore20 >= 1.0` AND
      `abs(news_reaction_return) >= 0.5 * atr14_pct` AND a non-zero
      reaction; insufficient volume, below-threshold reaction, and zero
      reaction each independently produce `NO_TRADE` — mechanically
      tested.
- [x] NEWS `StrategyDecision` is scoreless in every branch (enforced
      mechanically by A9B's own `StrategyDecision` invariant, reused
      unmodified).
- [x] Provider sentiment fields never exist on `NewsEvent` — structurally
      impossible for them to influence direction.

## NEWS → `AUTO` adaptation
- [x] `eligible_for_auto` is `True` only for a directional (`BUY`/
      `SELL`) NEWS decision; every `NO_TRADE`/`UNAVAILABLE` branch is
      `False` — mechanically tested.
- [x] `route_auto()` itself is unmodified; A9C only ever constructs the
      `NewsRoutingContext` input it already accepts.

## `AUTO` select-once / no double fetch
- [x] `evaluate_news()` called at most once, `route_auto()` called
      exactly once per `AUTO` analysis — mechanically tested via call
      counting at the HTTP layer (`test_auto_calls_news_service_once`).
- [x] Selected `NEWS` reuses the precomputed decision — no second fetch,
      no second evaluation, no `evaluate_technical_strategy(NEWS)` call.
- [x] Selected technical family calls `evaluate_technical_strategy()`
      exactly once for that family.
- [ ] *(external review)* Confirm the crafted
      `test_auto_news_directional_selects_news` scenario is a genuine,
      non-cherry-picked exercise of real computed features (not a
      hand-substituted `StrategyDecision`).

## `risk-v0.3`
- [x] `RiskDecisionV3` frozen; preserves the full `RiskDecisionV2`
      contract plus concrete `strategy_family`/`strategy_version`; no
      legacy `style`/`horizon_bars` field — mechanically tested.
- [x] Reuses `RISK_V0_1`/`STYLE_HORIZON_SECONDS` unmodified; no
      geometry multiplier or R-multiple literal duplicated in
      `risk.py` — mechanically tested via source-text scan.
- [x] All four `TradingStyle` horizons exact across all seven v2
      timeframes — mechanically tested.
- [x] BUY/SELL geometry, `SIGNAL_NOT_DIRECTIONAL`/`ATR_TOO_SMALL`/
      `STOP_TOO_WIDE` rejections all proven.
- [x] A directional NEWS decision with `signal_strength=None` still
      receives a valid, complete risk plan — mechanically tested.
- [x] Does not call `evaluate_risk_v2()`; does not import an A8 private
      `_...` helper.

## Risk parity
- [x] `test_risk_v3_parity.py` proves exact field-for-field parity
      between `evaluate_signal_v2`+`evaluate_risk_v2` and
      `evaluate_trend_following`+`evaluate_risk_v3` for BUY, SELL, and
      all three rejection reasons, using the real evaluators (not
      hand-built decisions) on both sides.
- [x] Only `risk_version`/strategy-identity differ, as expected.

## `decision-support-analysis-v0.3`
- [x] `build_analysis_snapshot_v3()` is pure/provider-neutral; reuses
      `MarketOverview`/`ReferenceQuote`/`calculate_features_v2`/the
      accepted analysis error semantics unmodified.
- [x] `DecisionSupportAnalysisV3` has no `technical_analysis` field;
      `strategy_analysis` is the v3 product surface — mechanically
      tested.
- [x] Top-level identity invariants (selected never `AUTO`; manual
      requested==selected/no audit/router_version None; `AUTO`
      audit+router_version present; `AVAILABLE` strategy_analysis
      decision identity matches selected/versions; `UNAVAILABLE`
      strategy_analysis implies selected==NEWS and risk
      UNAVAILABLE_STRATEGY) are all mechanically enforced and tested.

## Manual / `AUTO` flows
- [x] Manual technical: NEWS provider never participates (a supplied
      `NewsFetchResult` is ignored) — mechanically tested.
- [x] Manual `NEWS` requires a `NewsFetchResult`; `UNAVAILABLE` never
      fabricates `NO_TRADE`; a valid `NO_TRADE` is still `AVAILABLE` —
      mechanically tested.
- [x] `AUTO` requires a `NewsFetchResult`; remains `AVAILABLE` even when
      NEWS is unavailable, with degradation recorded in the routing
      audit — mechanically tested.

## Risk composition
- [x] Strategy `UNAVAILABLE` → `UNAVAILABLE_STRATEGY`, ignoring any
      reference quote.
- [x] Strategy `AVAILABLE` + no quote → `UNAVAILABLE_NO_REFERENCE_ENTRY`;
      `candle.close` never substituted.
- [x] Strategy `AVAILABLE` + quote → `AVAILABLE`, including for a
      `NO_TRADE` decision.
- [x] Reference-quote symbol mismatch raises
      `MisalignedAnalysisInputError` — mechanically tested.

## HTTP boundary
- [x] Exact route `GET /api/v3/analysis/{symbol}` with required
      `timeframe`/`trading_style`/`strategy_family`; missing parameter
      is `422`.
- [x] Every input canonicalized before any provider call; invalid
      symbol/timeframe/style/strategy_family each cause zero market-
      data/NEWS/quote calls — mechanically tested.
- [x] One `reference_time` from the injected clock used for market
      acquisition, NEWS, quote freshness, and composition.
- [x] Manual technical → zero NEWS calls; manual `NEWS`/`AUTO` → exactly
      one NEWS call each; reference-quote call skipped when manual NEWS
      is already `UNAVAILABLE` — mechanically tested.
- [x] `UnsupportedStrategyFamilyError` → `400`/
      `UNSUPPORTED_STRATEGY_FAMILY`; `UnsupportedTradingStyle`/
      `MarketDataError` map to their own accepted status/code; the
      accepted `AnalysisError` codes reused unmodified; NEWS provider
      failure is never an HTTP error; unexpected exception → sanitized
      `500`/`INTERNAL_ERROR`.
- [x] No trace/API key/provider body ever leaked in an error response —
      mechanically tested.

## Trust boundary
- [x] Only `symbol`/`timeframe`/`trading_style`/`strategy_family` are
      client-supplied; every other fake authoritative query value
      (`selected_strategy_family`/`router_version`/`strategy_version`/
      `risk_version`/`feature_version`/`current_price`/
      `reference_entry`/`entry`/`stop`/`tp1`/`news_ticker`/`news_url`/
      `event_id`/`published_at`/`news_reaction_return`/
      `news_sentiment`/`signal_strength`/`strategy_score`) is ignored —
      mechanically tested.

## `ReferenceQuote` boundary
- [x] Reuses the accepted `ReferenceQuoteService`/
      `BinanceReferenceQuoteProvider` completely unmodified.

## No History / AI
- [x] No `sign_artifact()` call; no `X-VSignal-History-Capture` header;
      no Gemini import; no explanation-v3/chart-review-v3 — mechanically
      tested.

## Package registration
- [x] `services/engine/pyproject.toml` untouched — `app.multi_strategy`
      was already registered by A9B; no new dependency.

## Test evidence
- [x] Focused A9B+A9C package suite: `pytest -q tests/multi_strategy` —
      278 passed (154 accepted A9B unchanged + 124 new A9C).
- [x] API v3 suite: `pytest -q tests/api/test_analysis_v3.py` — 33
      passed.
- [x] Accepted A8/v2 regression: `pytest -q tests/trading_modes
      tests/api/test_analysis_v2.py` — 187 passed, unmodified.
- [x] Full engine `pytest -q` run once after the focused suites passed.
- [x] `ruff check` on every new file — zero findings.

## Documentation
- [x] `docs/A9C_NEWS_RISK_ANALYSIS_V3.md` created, covering architecture,
      the Alpha Vantage trust boundary, event normalization/identity,
      deterministic selection, provider degradation, post-publication
      reaction, the NEWS `StrategyDecision`, `AUTO` reuse, `risk-v0.3`,
      risk parity, `analysis-v0.3`, the API v3 boundary, the
      `ReferenceQuote` boundary, settings, call discipline, the no-
      History/AI boundary, test evidence, the pending live smoke, A10
      non-scope, and protected-research isolation.
- [x] `prompts/OPTION_A_A9C_IMPLEMENTATION_PROMPT.md` saved verbatim.
- [x] `docs/DECISIONS.md` D123 entry appended (not rewriting any prior
      entry).
- [x] `CURRENT_PHASE.md`/`docs/ROADMAP.md` updated to: A9C =
      `REVIEW_PENDING`; A9 remains `ACTIVE`, not `DONE`; A10 remains
      `LOCKED`.
- [x] A9C is **not** marked accepted anywhere. A9 is **not** marked
      `DONE` anywhere. A10 is **not** unlocked anywhere.

## Live Alpha Vantage smoke
- [x] *(acceptance gate — performed in D125, **PASSED**)* One controlled
      real Alpha Vantage `NEWS_SENTIMENT` request against a live API key
      was executed exactly once on `2026-09-21T15:57:19.969686+00:00`
      for `BTCUSDT` against the official
      `https://www.alphavantage.co/query` endpoint:
      `result.status == AVAILABLE`, `event_count = 12`, selected fresh
      event `066d9890a4dd664d0344d3dd098246e86427dabefa9695173fcece9645739df2`
      (`published_at 2026-09-21T15:08:17+00:00`, source `Cointelegraph`).
      Every normalized event satisfied `symbol == BTCUSDT`, `provider ==
      ALPHA_VANTAGE_NEWS_SENTIMENT`, a valid deterministic `event_id`,
      non-empty `source`/`title`, and `fetched_at` exactly equal to the
      single smoke `reference_time` — a live validation of the D124
      single-clock fix. No retry. The API key was configured locally
      through the accepted secret-configuration boundary
      (`NewsSettings`); its **value** was never printed, never written
      into any log or evidence artifact, never committed to this
      repository, and never written into tracked documentation. Raw
      provider payload, `apikey`-bearing request URL, and environment
      dump all not retained. Binance live = 0; Gemini = 0; Alpha Vantage
      live = 1. `LIVE_ALPHA_VANTAGE_SMOKE = PASSED`. See
      `docs/A9C_NEWS_RISK_ANALYSIS_V3.md` §29 for the full sanitized
      evidence record.

## Acceptance-gate status summary (as of D125)
- [x] D123 implementation complete.
- [x] D124 hardening complete (sole P1 finding closed).
- [x] Final implementation review result recorded: **PASS**,
      **P0=0 / P1=0 / P2=0**.
- [x] D125 controlled live provider smoke: **PASS**.
- [x] *(closeout, D127)* A9C final acceptance — performed; A9C is
      `DONE / ACCEPTED` and A9 is complete. See the final acceptance
      gate section at the end of this checklist.

## D124 external-review hardening (single-clock determinism)

D123 external review result: **P0=0/P1=1/P2=0**.

- [x] Finding recorded: `AlphaVantageNewsProvider._normalize_item()`
      constructed `NewsEvent.fetched_at` via an independent wall-clock
      call (`datetime.now(tz=UTC)`) instead of the caller's own injected
      `reference_time` — a single-request-clock discipline violation,
      since `fetched_at` is authoritative metadata reachable through
      `NewsEvaluation`→`NewsEvidence`→`StrategyAnalysisV3`→
      `DecisionSupportAnalysisV3`.
- [x] Closure: `fetch_news()` now passes its own `reference_time`
      through to `_normalize_item()`, which uses it directly as
      `fetched_at` for every normalized event — no independent clock
      call remains anywhere in `news_provider.py`.
- [x] `test_fetched_at_equals_injected_reference_time` proves
      `fetched_at == reference_time` exactly.
- [x] `test_repeated_fetch_with_same_response_is_fully_deterministic`
      proves two independent fetches of the same response with the same
      `reference_time` produce byte-identical `NewsEvent.model_dump()`
      payloads.
- [x] `test_duplicate_event_ids_resolve_deterministically` hardened to
      compare the full `model_dump()` of the selected event (not merely
      its `source`) between forward- and reverse-order duplicate
      provider input.
- [x] `test_news_provider_module_has_no_wall_clock_call` is a narrow
      source-level guard against regression, backed by the behavioral
      proofs above.
- [x] `event_id` contract, URL/`published_at` canonicalization, and
      duplicate-identity semantics unchanged — `fetched_at` was already,
      and remains, excluded from event identity.
- [x] No other A9C file modified: `news.py`/`settings.py`/`risk.py`/
      `analysis.py` and the accepted A9B core untouched; no
      `app/api/`/`app/main.py` change was needed.
- [x] Zero diff under every frozen legacy path, the accepted A9B core,
      `pyproject.toml`, `research/`, `alembic/`, `apps/web/`, and
      `.github/` — verified via `git diff --stat` against the D123
      head.
- [x] Focused tests: `pytest -q tests/multi_strategy/test_news_provider.py
      tests/multi_strategy/test_news.py tests/multi_strategy/
      test_analysis_v3.py tests/api/test_analysis_v3.py` — 105 passed.
      Full engine `pytest -q` run once.
- [x] A9C remains `REVIEW_PENDING` — **not** marked accepted. A9 remains
      `ACTIVE`/NOT COMPLETE. A10 remains `LOCKED`.
      `LIVE_ALPHA_VANTAGE_SMOKE = PENDING_ACCEPTANCE_GATE` unchanged —
      not performed in D124.

## D126 post-smoke documentation consistency hardening

Post-D125 documentation review result: **P0=0 / P1=0 / P2=2**. The D125
provider smoke itself **passed** and is not re-litigated here; both
findings were documentation/current-state consistency only.

- [x] **P2-1 closed** — `services/engine/app/main.py`'s opening module
      docstring still said "The required controlled live Alpha Vantage
      smoke remains pending the A9C acceptance gate", which became false
      after D125. The docstring now records: D123 implemented A9C, D124
      closed the single-clock finding, D125's controlled live Alpha
      Vantage `NEWS_SENTIMENT` smoke PASSED using exactly one real
      provider request, A9C remains `REVIEW_PENDING` pending final
      acceptance, A9 is still `ACTIVE`/not complete, and A10 remains
      locked. The entire `main.py` diff sits above
      `from __future__ import annotations` — mechanically verified as
      zero diff from that line onward; no import, router registration,
      version, or other runtime statement changed.
- [x] **P2-2 closed** — the D125 API-key wording ("never stored" / "not
      retained anywhere") was too absolute. All three current-evidence
      locations (`docs/A9C_NEWS_RISK_ANALYSIS_V3.md` §29,
      this checklist's live-smoke box, and the D125
      `docs/DECISIONS.md` entry) now state the precise, defensible
      claim: the key **was** configured locally through the accepted
      secret-configuration boundary (`NewsSettings`), and its **value**
      was never printed to output, never written into any log or
      evidence artifact, never committed to this repository, and never
      written into tracked documentation; no environment dump, no
      `apikey`-bearing request URL, and no raw provider payload was
      retained. The wording no longer claims the key literally existed
      nowhere or was never stored locally.
- [x] Runtime-sanitization statements elsewhere (the provider never
      leaks the key into an error message or HTTP response — D123 scope)
      were reviewed and left unchanged; they are accurate and are not
      D125 retention claims.
- [x] No runtime semantics changed. No test, dependency, migration,
      provider implementation, strategy/risk/analysis, or packaging
      change. Zero diff under `services/engine/app/multi_strategy/`,
      `services/engine/app/api/`, `services/engine/tests/`,
      `services/engine/pyproject.toml`, `services/engine/research/`,
      `services/engine/alembic/`, `apps/web/`, and `.github/`.
- [x] No additional provider call occurred: Alpha Vantage live calls in
      D126 = 0; the D125 smoke was not rerun; the API key was not read,
      printed, or touched; `.env` was not modified. Binance live = 0;
      Gemini = 0.
- [x] D125's accepted evidence facts (reference_time, symbol, endpoint,
      function, request count 1, `AVAILABLE`, `event_count = 12`,
      selected event identity, `fetched_at` equality, no retry) are
      preserved verbatim.
- [x] A9C remains `REVIEW_PENDING` — **not** marked accepted. A9 remains
      `ACTIVE`/NOT COMPLETE. A10 remains `LOCKED`.
      `LIVE_ALPHA_VANTAGE_SMOKE = PASSED` unchanged.

## Final acceptance gate — CLOSED (D127)

The genuine external review and the controlled live provider smoke have
both been performed, so these boxes are now closed on that evidence.

- [x] *(external review)* Independent read of the A9C implementation —
      every new file reviewed for correctness against the accepted A9A
      design.
- [x] *(external review)* Independent verification that the frozen-path
      diff proof is accurate (not merely author-asserted).
- [x] *(external review)* D123 initial implementation review performed
      (result: P0=0/P1=1/P2=0 — the single-clock finding).
- [x] *(external review)* D124 single-clock finding closed and verified.
- [x] *(external review)* Final implementation review determination:
      **PASS** — **P0 = 0 / P1 = 0 / P2 = 0**, no remaining A9C
      acceptance blocker.
- [x] D125 controlled live Alpha Vantage `NEWS_SENTIMENT` provider smoke:
      **PASS** — exactly one real request, `AVAILABLE`, 12 events, every
      `fetched_at` equal to the single injected `reference_time`, no
      retry. `LIVE_ALPHA_VANTAGE_SMOKE = PASSED`.
- [x] D126 post-smoke documentation-consistency findings (P0=0/P1=0/P2=2)
      closed.
- [x] D126 CI run `35624057945` green on both `engine` and `web` for the
      accepted head — the final regression gate.
- [x] Accepted A9C head recorded:
      `e3ad6016722160c0fd526086b83739fb8bf387d7`.
- [x] **A9C — NEWS + Risk/Analysis v3 Integration = `DONE / ACCEPTED`**
      (D127), on the D123 → D124 → D125 → D126 lineage.
- [x] **A9 — Multi-Strategy Engine + Deterministic AUTO Router =
      `DONE / ACCEPTED`** as a whole (A9A D119 + A9B D122 + A9C D127).
      Integration/determinism/contract correctness only — not autonomous
      trading validation, not a profitability claim, not a global
      "VSignal accuracy" claim.
- [x] **A10 — Historical Signal Evaluation v2 = `UNLOCKED / NEXT`**, not
      implemented by this closeout. A11–A14 remain `LOCKED / FUTURE`.
      Protected research unchanged: R2C = `LOCKED / DO NOT RUN`; Phase
      12B = `LOCKED / DO NOT RUN`; 2025 MODEL PERFORMANCE =
      `UNCONSUMED`; 2026 EXTERNAL HOLDOUT = `UNTOUCHED`.
- [x] D127 is docs/status only: zero diff under
      `services/engine/app/multi_strategy/`, `services/engine/app/api/`,
      `services/engine/tests/`, `services/engine/pyproject.toml`,
      `services/engine/research/`, `services/engine/alembic/`,
      `apps/web/`, and `.github/`; the only executable-path file touched
      is `services/engine/app/main.py`, docstring only, with zero diff
      from `from __future__ import annotations` onward. Alpha Vantage
      live = 0, Binance live = 0, Gemini = 0; the D125 smoke was not
      rerun and the API key was not read, printed, or modified.
