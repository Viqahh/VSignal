# VSignal Roadmap

Phases are defined in [`RESEARCH_AND_SYSTEM_SPEC.md`](RESEARCH_AND_SYSTEM_SPEC.md)
§32. This file tracks status only.

Current product-release sequence (28 Nov 2026): P4X feature scope is frozen and P4X was conditionally accepted by the owner, with Dupoin H1 temporarily UNAVAILABLE due to native MT5 history. The P4 24-hour soak is **DEFERRED until Windows VPS deployment**, not passed. P5 is authorized as one integrated MVP covering MT5 multi-asset market data, Binance integration, a centralized API, and Windows deployment readiness. P5 implementation is feature-frozen pending external broker, native Windows and VPS acceptance (30 Nov 2026). P6 (production readiness and IT handover, `docs/IT_HANDOVER.md`) is authorized as parallel non-release hardening on the same draft PR #116; neither is merged or deployed. P6 does not include public historical dashboard development. These product-release gates do not change the research phases.

Status legend:

- **DONE** — completed and accepted.
- **ACTIVE** — currently being implemented.
- **REVIEW_PENDING** — implementation complete, awaiting external review.
- **LOCKED** — next in line, must not start until the active phase is accepted.
- **DEFERRED** — intentionally postponed in favor of a re-ordered priority; not
  implemented, not abandoned.
- **FUTURE** — planned, not scheduled.

| Phase | Objective | Major deliverables | Status |
|---|---|---|---|
| 0 — Research & Specification | Freeze scope, architecture, provider, baseline, backtest method | Master spec, frozen MVP scope, provider decision | DONE |
| 1 — Project Foundation | Minimal reliable project skeleton, infra only | `apps/web` (Next.js/TS), `services/engine` (FastAPI, `/health`), Postgres config, `.env.example`, pytest, web lint/typecheck/build, CI, docs | DONE |
| 2 — Binance Market Data | Authoritative candle ingestion | Binance Spot provider, normalized `Candle` model, symbol/timeframe whitelist, kline pagination, closed-candle filter, OHLC + sequence validation, `GET /api/v1/market-data/{symbol}/candles`, recorded fixtures + mock-transport tests | DONE |
| 3 — Feature Engine | Deterministic causal features | `app/features/`: EMA20/50/100 (+slopes, distances), Wilder RSI14, TR/ATR14, Wilder ADX14/+DI/-DI, Bollinger 20/2 (pop std), rolling return volatility, causal structure20, volume change / z-score, returns 1/3/12/24h-equivalent; `FeatureRow` (`features-v0.1`), Decimal→float boundary, `None` warm-up, finite guard, prefix-invariance tests; formulas in `docs/FEATURE_SPEC.md` | DONE |
| 4 — Rule-Based Signal Engine | BUY / SELL / NO_TRADE | `app/signals/`: `evaluate_signal(row) -> SignalDecision` under frozen `trend-baseline-v0.1`; directional score (`-8..+8`), RSI-extreme quality penalty, threshold decision after penalty, deterministic `signal_strength`, `confidence = None`, stable contribution audit trail + machine-readable quality reasons; combined Phase 3+4 prefix invariance; contract in `docs/SIGNAL_SPEC.md` | DONE |
| 5 — Risk Engine | Deterministic trade levels | `app/risk/`: `evaluate_risk(signal, features, analysis_candle, entry_price) -> RiskDecision` under frozen `risk-v0.1`; explicit analysis-price vs entry; structure+ATR stop (0.25 ATR buffer, 1.25 ATR minimum), max-stop filter (>3 ATR → `STOP_TOO_WIDE`), `ATR_TOO_SMALL`, exact `R` and 2R/3R/4R targets, BUY/SELL symmetry, all-`Decimal` arithmetic, trade-level invariants, expiry horizon (`style` + `horizon_bars` + `expires_at`: M15/H1/H4 → 12/12/30 bars → +3h/+12h/+5d from `close_time`), combined Phase 3+4+5 prefix invariance; formulas in `docs/RISK_SPEC.md` | DONE |
| 6 — Persistence & Signal Lifecycle | Durable, auditable signal history | `app/persistence/` + Alembic: PostgreSQL `signals` / `signal_events` / `generation_runs` (SQLAlchemy Core + psycopg 3), exact `NUMERIC` Decimal + `timestamptz` UTC, atomic accepted-signal + `SIGNAL_CREATED`, deterministic duplicate-signal identity (idempotent reuse / `PersistenceConflict`), frozen lifecycle transition graph, DB-level append-only events, idempotent + concurrency-safe (`FOR UPDATE`) duplicate-event handling, honest filtered retrieval; `NO_TRADE` audited via `generation_runs` only. No future-candle evaluation. Schema in `docs/PERSISTENCE_SPEC.md` | DONE |
| 7 — Backtesting Engine | Reproducible historical replay | `app/backtest/`: pure `run_backtest(datasets, config) -> BacktestReport` under frozen `backtest-v0.1`; Phase 2 dataset validation + `vsignal-dataset-v1` SHA-256 hash (excludes `fetched_at`); Phase 3→4→5 reused verbatim, features once per series; `NEXT_BAR_OPEN` reference entry; Decimal fee/slippage/spread with gross **and** net R; TP1/TP2/TP3 triple barrier, open-first, target-gap capped / stop-gap at open; `LOWER_TIMEFRAME_THEN_SL_FIRST` ambiguity (complete lower series only); exact expiry, truncated→`INSUFFICIENT_DATA`≠`EXPIRED`; per-policy metrics (expectancy, profit factor, signal-level max drawdown in R, losing streak) + symbol/timeframe/side breakdowns; deterministic ordering; no-lookahead audit; `backtest_runs` summary (Alembic `0002`, `0001` frozen); simulated trades never touch Phase 6 tables. Contract in `docs/BACKTEST_METHOD.md` | DONE |
| 8 — Baseline Evaluation | Honest baseline assessment (no feature work) | `research/phase8/`: `baseline-eval-v0.1` **BLOCKED** by a real 5-candle Binance Spot M15 discontinuity (2023-03-24, all 4 symbols; no fill/interpolation/substitution) — blocked evidence preserved. Externally-approved **`baseline-eval-v0.2`**: fixed H4-aligned protocol exclusion `[2023-03-24T08:00Z, 16:00Z)`, two clean contiguous segments (`SEGMENT_A`/`SEGMENT_B`, never concatenated), same outer 2022–2025 window + Binance provider + frozen `trend-baseline-v0.1`/`risk-v0.1`/`backtest-v0.1`/`mirror-direction-v0.1`; `736176` included candles; segmented per-symbol `run_backtest` (8 Phase 7 dataset versions), cost re-pricing, calendar-year stability, concentration, corrected outliers, segment-boundary effects surfaced, one real leakage-evidence object wired into the gate; 69 deterministic tests; frozen-code audit clean. Externally reviewed and accepted as a valid `NOT_SUPPORTED` result. Pointer: `docs/BASELINE_EVALUATION.md` | DONE |
| R1 — Baseline Diagnosis | Why the pre-cost edge disappears; ≤3 candidate hypotheses | `research/baseline_diagnosis/` (`baseline-diagnosis-v0.1`): reuses the accepted Phase 3→4→5→7 pipeline and the Phase 8 v0.2 segmented dataset; enriches every accepted trade with score/feature/risk-geometry/outcome diagnostics `BacktestTrade` does not persist; predeclared dimensions (timeframe, symbol, side, score, strength, trend-stack, breakout, ADX, risk-distance bps, ATR bps, R/ATR, resolution) + 5 allowed interactions; cost-drag, score-monotonicity, cost-to-risk, frequency, rule-contribution, expiry, and gap/ambiguity diagnoses; ≤3 candidate hypotheses (never implemented); frozen 2026-01-01..2026-09-01 holdout reserved and never accessed; changes no production contract; 86/86 reconciliation checks OK; recommended next action `MORE_DIAGNOSIS_REQUIRED` (3 candidates, all SECONDARY, none PRIMARY). Pointer: `docs/BASELINE_DIAGNOSIS.md` | DONE |
| 9 — LLM Explanation | Optional structured explanation (Gemini API) | Gemini `gemini-3.7-flash` where available/appropriate; strict JSON output, numeric fields immutable, timeout/fallback, usage + version logging. Not the predictive model; not a confidence source. **Renamed/re-scoped as product track A1 — Structured AI Explanation** (see below); this row is historical. | DEFERRED |
| 10 — Chart Vision | Screenshot interpretation (Gemini API) | Image validation, structural extraction, symbol/timeframe mismatch detection, market-data reconciliation. **Renamed/re-scoped as product track A2 — Chart Review / Vision** (see below); this row is historical. | DEFERRED |
| 11 — ML Dataset Pipeline | Training-ready data | `research/ml_dataset/` (`ml-dataset-v0.1`): leakage-resistant meta-labeling dataset (TP1 barrier-success) over the accepted `trend-baseline-v0.1`/`risk-v0.1` candidate universe; reuses Phase 3→4→5→7 verbatim (every outcome taken from the accepted `BacktestTrade`, no second barrier resolver); 26 frozen causal feature columns (no absolute price level) + 3 categorical context fields (symbol/timeframe/side, known at decision time, encoded only in Phase 12 on TRAIN data); `identity`/`features`/`label`/`audit` kept explicitly separate; chronological purged walk-forward splits (`ml-chronological-split-v0.1`); no preprocessing; frozen 2026-01-01..2026-09-01 holdout reserved, never accessed; 17-item leakage audit; externally reviewed and accepted; Phase 12 model-development protocol pre-registered (not executed). Pointer: `docs/ML_DATASET_SPEC.md` | DONE |
| 12A — Predictive Model Development | Walk-forward model selection/freeze | `research/ml_model/` (`ml-model-development-v0.1`): frozen LR (3 configs) / XGBoost (4 configs) grids trained/selected on WF1+WF2 only; fresh per-fold preprocessing (one-hot frozen categories, TRAIN-only `StandardScaler` for LR, raw for XGBoost); frozen 8-value threshold grid, `MIN_SELECTED_PER_VALIDATION_FOLD=1000`; economics reuse the accepted Phase 7 `execute()` / Phase 8 cost scenarios directly; explicit 2025-boundary guard alongside Phase 11's 2026 guard; 23-item leakage audit; reproducible. Preferred `LOGISTIC_REGRESSION`/`LR_C_10`/threshold `0.20`; development gate **`NOT_SUPPORTED_FOR_INTERNAL_TEST`** (valid negative result) — 2025 model performance UNCONSUMED, 2026 external holdout UNTOUCHED; externally reviewed and accepted. Pointer: `docs/ML_MODEL_DEVELOPMENT_RESULTS.md` | DONE |
| 12R — Cost-Aware Economic Target | New target/objective redesign, same WF1/WF2 development data | `research/ml_economic_target/` (`ml-economic-target-v0.1`): frozen Ridge (3 configs) / XGBoost Regression (4 configs) grids trained/selected on WF1+WF2 only against realized TP1 BASE net R (verbatim from `row.audit["tp1_net_r_base"]`), not a binary label; same frozen 26+3 model input; frozen `TOP_05`/`TOP_10`/`TOP_20`/`TOP_30` retention grid, TRAIN-only quantile cutoffs, `MIN_SELECTED_PER_VALIDATION_FOLD=1000`; economics reuse Phase 12A's economics module directly; pinned exact dependency versions; leakage audit 28 PASS / 1 `NOT_APPLICABLE` / 0 FAIL / 0 critical FAIL; reproducible. Preferred `RIDGE_REGRESSION`/`RIDGE_A_0_1`/`TOP_20` (XGBoost Regression beats the naive MAE comparator in both folds; Ridge beats it in WF1 only); development gate **`NOT_SUPPORTED_FOR_INTERNAL_TEST`** (real positive Spearman rank correlation but net-negative economics in both folds) — 2025 model performance UNCONSUMED, 2026 external holdout UNTOUCHED; externally reviewed and accepted. Pointer: `docs/ML_ECONOMIC_TARGET_RESEARCH.md` | DONE |
| 12B — One-Shot Internal Test | Single 2025 `INTERNAL_TEST` read | Refit the frozen preferred model on 2022–2024; evaluate once on 2025 | LOCKED / DO NOT RUN |
| R2A — Independent Full-Market Direction Dataset | Independent full-market candidate universe, no model | `research/r2_dataset/` (`r2-full-market-dataset-v0.1`): every closed, feature-ready candle in 2022–2024 is a candidate opportunity, `trend-baseline-v0.1`/`risk-v0.1` never gate inclusion; new 23-feature + symbol/timeframe model input (`side`/`raw_score`/`technical_score`/`signal_strength` excluded); new next-bar-open, symmetric ±1.0 `ATR14(t)` first-touch direction label (`BUY`/`SELL`/`NO_TRADE`/`UNAVAILABLE`), unresolved ambiguity → `UNAVAILABLE_AMBIGUOUS` via the accepted lower-timeframe hierarchy, never a guessed direction; 2023 incident segmentation preserved; 2022–2024 only, 2025-boundary guard runs before any next-bar read (hardened, D62); 30-item leakage audit; reproducible (incl. reversed source-symbol order). Accepted real build: `549840` candidate opportunities, `545937` label-available (BUY `259532`/SELL `267327`/NO_TRADE `19078`), `3903` unavailable (`216` boundary). Accepted, frozen dataset: `vsignal-r2-dataset-v1:4916fa68a3d1249b29ab9f5838c83b8e4969837950a6503c618b4d74f8d75c3c` (the earlier `38cd94a2...` hash is superseded, not accepted). **No model trained.** Pointer: `docs/R2_CANDIDATE_UNIVERSE_SPEC.md` | DONE |
| R2B — Full-Market Predictive Model Development | Predictive-model development over the accepted R2A dataset | `research/r2_model/` (`r2-multiclass-model-v0.1`): multinomial Logistic Regression (3 configs) / XGBoost multiclass (4 configs) trained on the accepted WF1/WF2 folds only, over the identical 23+2 model input, `class_weight=None`, no resampling, TRAIN-only preprocessing; frozen `TOP_05`/`TOP_10`/`TOP_20`/`TOP_30` directional-margin abstention policies, TRAIN-only quantile cutoffs; predicted-side concentration diagnostic (`by_predicted_side`, `>70%` warning threshold) confirms WF1 BUY≈37.73%/SELL≈62.27%, WF2 BUY≈37.26%/SELL≈62.74%, no warning; 35-item leakage audit; reproducible. Preferred `XGBOOST_MULTICLASS`/`R2_XGB_D3_LR005`/`TOP_10`: directional hit rate `50.51%`/`51.38%` (WF1/WF2), but WF1's Wilson 95% lower bound (`49.78%`) does not clear 50%; `NO_TRADE` recall 0 in every config (reported honestly). Development gate A✓ B✓ **C✗** D✓ E✓ F✓ → **`NOT_SUPPORTED_FOR_ECONOMIC_RESEARCH`**. No profitability claim; no economic optimization; no calibration. Pointer: `docs/R2_PREDICTIVE_MODEL_DEVELOPMENT.md` | DONE / ACCEPTED |
| R2C — Economic Research on R2B | Economic trade/execution mapping, only if R2B is supported and accepted | Not applicable — R2B disposition is `NOT_SUPPORTED_FOR_ECONOMIC_RESEARCH`; R2C is not opened | LOCKED / DO NOT RUN |
| 13 — Probability Calibration | Trustworthy confidence | Calibrated probability, reliability curve, Brier score. **Remains LOCKED / FUTURE under the product track** — no accepted predictive probability model exists to calibrate (R2B = `NOT_SUPPORTED_FOR_ECONOMIC_RESEARCH`). | LOCKED / FUTURE |
| 14 — Daily Scanner | Scheduled watchlist scan | Candle-close scheduler, dedup, publication. **Renamed/re-scoped as product track A6 — Daily Market Scanner / Watchlist** (see below) — A6 v0.1 deliberately implements only an on-demand scan, not this row's scheduler/dedup/publication concept, which remains A13 scope (resequenced from the original A7 by D106 — see below); this row is historical. | DEFERRED |
| 15 — Product Frontend | Full VSignal workflows | Analisa Sendiri / Chart / Signal Harian / Riwayat, every number from the backend contract. **Renamed/re-scoped as product track A4 — Product Frontend** (see below); this row is historical. | DEFERRED |
| 16 — Forex & Precious Metals | Second market | Licensed provider, strategy re-evaluation (no threshold reuse) | FUTURE |
| 17 — Production Hardening | Operational readiness | Auth, rate limits, provider failover, monitoring, deployment, retention, legal review. **Originally renamed/re-scoped as product track A7 — Production Hardening; resequenced intact to A13 by D106** (see below, and `docs/DECISIONS.md` D106) — the scope itself is unchanged, only the number; this row is historical. | DEFERRED |

### Research Decision Checkpoint and Option A Product Track (post-R2B)

| Track | Objective | Major deliverables | Status |
|---|---|---|---|
| Research Decision Checkpoint | Decide the next direction after R2B's negative result | `docs/RESEARCH_DECISION_CHECKPOINT.md`: synthesizes Phase 8/R1/12A/12R/R2A/R2B into a decision matrix. **Primary: Option A** — pivot toward AI-assisted decision support. **Secondary: Option C** — pause predictive research. **Option B** — a genuinely new, preregistered, externally reviewed predictive hypothesis only. No model trained; no evidence/production code modified. | DONE / ACCEPTED (externally accepted) |
| A0 — Decision-Support Product Specification | Reposition VSignal as an AI-assisted decision-support product | `docs/PRODUCT_DECISION_SUPPORT_SPEC.md`, `docs/PRODUCT_ARCHITECTURE.md`, `docs/AI_EXPLANATION_CONTRACT.md`, `docs/PRODUCT_UX_CONTENT_GUIDE.md` (`decision-support-v0.1`): product positioning, five-layer information model, terminology (`Technical Bias` not "signal"/"prediction"; `Signal Strength` never "confidence"), 7 product modules, user workflow, old-concept migration table (Analisa Sendiri/Chart/Signal Harian/Riwayat), Chart Review reconciliation contract, structured AI Explanation contract with numeric immutability + graceful fallback, provider abstraction (no provider implemented), API boundary proposal (no endpoint implemented), Indonesian disclosure copy, allowed product KPIs, and the A0–A7 roadmap with old-phase mapping. Hardened after external review (client-input trust boundary, explicit risk-entry sourcing, split A1/A2 numeric grounding, UX copy consistency). Documentation only — no frontend, LLM integration, or DB migration. | DONE / ACCEPTED |
| A1 — Structured AI Explanation | Optional AI explanation layer over structured backend facts (was Phase 9) | See A1A/A1B decomposition below | DONE / ACCEPTED |
| A1A — Structured AI Explanation Core | Provider-neutral explanation domain/service | `services/engine/app/explanations/`: server-owned `AnalysisContext` (never client-authored) with exact-UTC enforcement and full risk-identity/candidate-direction/version alignment, explicit deterministic fact catalog, deterministic `ExplanationProviderRequest`, strict `extra=forbid` output schema (>=1 fact_ref per evidence item, non-empty `contradicting_evidence`), fact-reference + numeric grounding (identifier false-positives excluded, scientific notation grounded, unsupported percent conversion rejected), deterministic negation-aware unsupported-claim policy, deterministic provenance (incl. `market_data_provider`), bounded fail-fast-validated timeout/retry (`MAX_ATTEMPTS=2`, `TIMEOUT_SECONDS=15.0`, raised from `10.0` per D74 real-latency evidence) producing `AVAILABLE`/`UNAVAILABLE`/`TIMEOUT`/`INVALID_RESPONSE`/`GROUNDING_FAILURE`/`PROVIDER_ERROR`, with an unexpected provider exception safely mapped to `PROVIDER_ERROR`. No public endpoint, no research import, no DB migration. 96 offline tests. Pointer: `docs/A1_STRUCTURED_AI_EXPLANATION.md` | DONE / ACCEPTED |
| A1B — Concrete Provider Adapter | A real `ExplanationProvider` implementation | `services/engine/app/explanations/gemini*.py`: Google Gemini `gemini-3.8-flash` via `google-genai==2.23.0`'s Interactions API; stateless (`store=false`, no tools/grounding); native structured JSON output (`ProviderExplanationOutput.model_json_schema()`), still validated by A1A afterward; SDK retries disabled and verified `max_retries==0` (A1A remains sole retry owner, D72); sanitized status-mapped error handling against the real translated `compat_errors` exception surface (408/429/5xx retryable, 400/401/403/404/409/422 non-retryable); numeric-rendering prompt hardening (D73); `GEMINI_API_KEY` via `SecretStr`, never exposed. 69 offline tests (165 total in `tests/explanations/`); gated live-smoke script reports `NOT_RUN_NO_KEY` when unconfigured. No public endpoint. **Accepted (D75)** on real-provider evidence: a controlled real Gemini request reached `AVAILABLE` end-to-end (`10947.2ms`, `token_usage=2434`); observed failures (`TIMEOUT`, Gemini `500` high-demand) were surfaced safely, no raw payload/key exposed. Acceptance covers integration correctness and graceful-failure behavior, not a Gemini availability SLA. Pointer: `docs/A1B_GEMINI_PROVIDER.md` | DONE / ACCEPTED |
| A2 — AI Chart Review / Vision | Chart screenshot interpretation + reconciliation (was Phase 10) | See A2A/A2B decomposition below | DONE / ACCEPTED |
| A2A — Provider-Neutral Chart Review Core | Chart Review domain/reconciliation service | `services/engine/app/chart_review/`: server-owned `ChartReviewContext` (never client-authored, built only from trusted `app.market_data`/`app.features`/`app.signals`, enforcing the canonical `SUPPORTED_SYMBOLS`/`TIMEFRAME_SECONDS` product universe and frozen `FEATURE_VERSION`/`STRATEGY_VERSION`) with exact symbol/timeframe/analysis-open-time/feature-version alignment and UTC-only timestamps (incl. `visible_timestamp`); every image-derived value wrapped in `ImageObservation[T]` (`source="IMAGE_EXTRACTION"`/`authoritative=False` fixed `Literal`s, `extra=forbid`, pydantic rejects `authoritative=True`); strict `extra=forbid` `ChartReading` provider-output schema (never decides reconciliation, no confidence/probability/win-rate/predicted-price field); deterministic precedence-ordered reconciliation (`UNREADABLE_CHART` > `MISSING_CONTEXT` > `SYMBOL_MISMATCH` > `TIMEFRAME_MISMATCH` > `STALE_CHART` > `DATA_CONFLICT` > `MATCH`) with frozen v0.1 rules (`STALE_AFTER_BARS=2`, `CURRENT_PRICE_CONFLICT_ATR_MULTIPLIER=1.0`, both strict) and an explicit `NOT_APPLICABLE`/`NO_CONFLICT`/`CONFLICT`/`UNAVAILABLE` current-price outcome (surfacing `CHART_PRICE_COMPARISON_UNAVAILABLE` rather than a silent unverified `MATCH`); `ChartReviewResult` keeps `authoritative_market_snapshot` (every result, incl. failures) and `ai_chart_reading` (AVAILABLE only) structurally separate, with mechanically enforced status invariants; the ephemeral `ChartImagePayload` (bytes hidden from repr/serialization, envelope always self-derived from its own actual bytes, cannot accept a caller-supplied envelope) carries raw bytes to the provider without ever entering result/provenance; sanitized fixed `failure_detail`; self-contained narrow claims check (screenshot annotations/indicator labels remain non-authoritative observations, never scanned as claims). No Gemini SDK, no live vision call, no public endpoint, no research import. 149 offline tests. **Accepted (D79)** after two external-review hardening rounds — proves the provider-neutral domain, privacy boundary, non-authoritative image semantics, deterministic reconciliation, and safe failure behavior; does NOT prove Gemini Vision correctness, real extraction accuracy, real-provider latency/reliability, public upload security, or multi-user isolation (A2B/A3/A7). Pointer: `docs/A2_CHART_REVIEW.md` | DONE / ACCEPTED |
| A2B — Concrete Vision Provider Adapter | A real `ChartVisionProvider` implementation | `services/engine/app/chart_review/gemini*.py`: Google Gemini `gemini-3.8-flash` via `google-genai==2.23.0`'s Interactions API behind the unchanged A2A core (no accepted A2A file modified); stateless (`store=false`, no tools/grounding); inline base64 image transport only (no Files API/GCS/URL), frozen text-then-image content order, `resolution="high"`; sanitized structured-output schema (`build_gemini_chart_response_schema()`, stripping provider-unsupported `const`/`default`/`pattern` from `ChartReading.model_json_schema()` without modifying `ChartReading`), still fully validated/reconciled by `ChartReviewService` afterward; base64 image redacted from `repr()` via `_SensitiveBase64` while the transmitted bytes are unchanged; SDK retries independently disabled and verified `max_retries==0` (same verified `google-genai` coercion defect as A1B's D72, re-applied independently); sanitized status-mapped error handling against the real translated `compat_errors` exception surface; `GEMINI_API_KEY` (same env-var name as A1B, independent settings, no shared code) via `SecretStr`, never exposed. A2A's frozen `MAX_ATTEMPTS=1`/`TIMEOUT_SECONDS=20.0` not revised even after real-image evidence. 113 offline tests (262 total in `tests/chart_review/`). **Accepted (D82)** after one successful real-image run through the actual Interactions API (`STATUS: AVAILABLE`/`LIVE_SMOKE = PASS`, `TOKEN_USAGE: 1774`, `15513.2ms`, below the frozen 20s timeout) via the gated `scripts/smoke_gemini_chart_review.py` — two earlier quota-blocked probes are recorded as Free Tier `RPM`/`RPD` exhaustion, not adapter defects. No public endpoint. Pointer: `docs/A2B_GEMINI_VISION_PROVIDER.md` | DONE / ACCEPTED |
| A3 — Decision-Support API Orchestration | Compose Market Overview + Technical Analysis + Risk Scenario + AI layers into product endpoints | Split into A3A (internal orchestration core, see below, `DONE / ACCEPTED`) and A3B (public HTTP boundary, `DONE / ACCEPTED`). Per D75: exposes deterministic analysis independently of AI availability, gracefully represents AI explanation as temporarily unavailable, and never exposes raw internal `failure_detail`/`ProviderError` to public clients — all confirmed by A3B3's acceptance (D93). | DONE / ACCEPTED |
| A3A — Decision-Support Analysis Orchestration Core | Provider-neutral/internal composition of the accepted `features`/`signals`/`risk` engines into one deterministic analysis snapshot | `services/engine/app/analysis/`: `build_analysis_snapshot()` composes unmodified `calculate_features()` -> `evaluate_signal()` -> optional `evaluate_risk()` into `DecisionSupportAnalysis` (`decision-support-analysis-v0.1`) — `market_overview`/`technical_analysis`/an optional-statused `risk_scenario`/explicit `versions`; matches the `GET /api/v1/analysis/{symbol}` shape `docs/PRODUCT_ARCHITECTURE.md` §7 proposed. No HTTP parser, no client-trusted request DTO, no network access, no AI provider call — `symbol`/`timeframe`/latest closed candle/`market_data_as_of` all derived from the trusted candle sequence itself. A frozen `ReferenceQuote` (validated finite/positive price, canonical symbol, exact UTC timestamp) is the only optional trusted input beyond the candles; absent it, `risk_scenario.status = UNAVAILABLE_NO_REFERENCE_ENTRY` with no silent substitution of `candle.close`/a next-bar open/an AI-extracted or user-entered price. `AnalysisBuildResult` exposes `build_analysis_context()`/`build_chart_review_context()` calling A1's/A2's own canonical builders on the same candle/features/signal identity — never a hand-shaped lookalike. Six stable sanitized error codes (incl. the D84 `EXPLANATION_CONTEXT_UNREPRESENTABLE_RISK_STATE` compatibility guard), no HTTP status assigned (deferred to A3B). Hardened after external review (D84): every candle's `open_time`/`close_time`/`fetched_at` mechanically required to be exact UTC before a snapshot builds; `build_chart_review_context()`'s `recent_candles` override removed in favor of a size-only `max_recent_bars`; structural `app.persistence` guard fixed to check full module paths. 65 offline tests (45 pre-hardening, +20) exercising the real engines end-to-end; no live Binance/Gemini request, no `GEMINI_API_KEY`/FastAPI/`google-genai`/`app.persistence` import anywhere in the package (structurally guarded). No public endpoint; `app/main.py` unchanged. **Accepted (D85)** after the D83 implementation and D84 hardening — proves the trust boundary, the A1/A2 context integration, and deterministic composition; does not prove public HTTP security, auth, rate limiting, or load readiness (A3B/A4-A7). Pointer: `docs/A3_DECISION_SUPPORT_API.md` | DONE / ACCEPTED |
| A3B — Public FastAPI Boundary + AI/Chart-Review HTTP Orchestration | Expose A3A's analysis snapshot, and A1/A2's AI layers, through a public HTTP endpoint | Unlocked by A3A's full acceptance (D85). Split into A3B1 (deterministic analysis endpoint, `DONE / ACCEPTED`), A3B2 (concrete `ReferenceQuote` integration, `DONE / ACCEPTED`), and A3B3 (AI/chart-review HTTP orchestration, `DONE / ACCEPTED`) — all three now accepted, completing A3B. | DONE / ACCEPTED |
| A3B1 — Deterministic Analysis HTTP Boundary | `GET /api/v1/analysis/{symbol}?timeframe=...` over server-owned candles, no live quote/AI/persistence | `services/engine/app/api/analysis.py`/`analysis_service.py`: only `symbol`/`timeframe` accepted from the client; `AnalysisHttpService` reuses the existing `MarketDataService`/`get_service` dependency (no second Binance provider) with one injectable clock to fetch a `[reference_time - (ANALYSIS_HISTORY_BARS=140 + margin)*interval, reference_time)` window of closed candles, then calls the unmodified `build_analysis_snapshot(candles, reference_quote=None)`. `response_model=DecisionSupportAnalysis` (the real accepted model, never a lookalike dict); `risk_scenario.status` is always `UNAVAILABLE_NO_REFERENCE_ENTRY` with `candle.close` never promoted into `reference_entry`. A3A's stable error codes map to sanitized HTTP statuses (`EMPTY_MARKET_DATA`/`INSUFFICIENT_FEATURE_HISTORY` -> 503, `INVALID_MARKET_DATA` -> 502, `MISALIGNED_ANALYSIS_INPUT` -> 500), any unexpected exception -> a generic sanitized 500. 36 offline tests, every one overriding the market-data/clock dependencies; no live Binance/Gemini request, no AI provider referenced, no persistence, no auth. No accepted A1/A2/A3A/frozen-engine file modified. Required a D87 compatibility fix narrowing six historical research guards' frozen legacy paths (see A3A row) so the new endpoint could coexist with them. **Accepted (D88)** after the D86 implementation and D87 fix — proves a working, trust-boundary-correct, deterministic public HTTP endpoint; does not prove live quote freshness, AI orchestration, auth, or production readiness (A3B2/A3B3/A4-A7). Pointer: `docs/A3_DECISION_SUPPORT_API.md` | DONE / ACCEPTED |
| A3B2 — Concrete Authoritative `ReferenceQuote` Integration | A live quote source for the risk scenario | New sibling package `services/engine/app/reference_quotes/` (`app/market_data/` untouched): `BinanceReferenceQuoteProvider.fetch_latest()` calls `GET /api/v3/trades?symbol=<canonical>&limit=1` (no API key) and strictly parses the latest trade into a `QuoteObservation`; `ReferenceQuoteService.fetch_reference_quote()` never raises — it validates freshness (`REFERENCE_QUOTE_MAX_AGE_SECONDS=30`/`REFERENCE_QUOTE_MAX_FUTURE_SKEW_SECONDS=5`, same injectable clock as A3B1) and builds the accepted A3A `ReferenceQuote` via `build_reference_quote()`, or degrades to `None` on any provider/freshness failure — matching A3B1's existing `UNAVAILABLE_NO_REFERENCE_ENTRY` behavior exactly, never substituting `candle.close`. A valid quote yields `risk_scenario.status=AVAILABLE` with `reference_entry` the real last-trade price, kept separate from `analysis_price`. `AnalysisHttpService` validates the canonical symbol before any quote network call. New `get_quote_service` FastAPI dependency mirrors the existing market-data dependency's lifecycle; `app/api/market_data.py` unchanged. 59 new offline `tests/reference_quotes/` tests + 12 new `tests/api/` tests (48 total); every `TestClient` test overrides `get_quote_service` by default, with a structural no-live-Binance guard. **External-review hardening (D90):** `ReferenceQuoteService` now canonicalizes the requested symbol before calling the provider and requires the returned observation's symbol to exactly match, degrading a mismatch to `None` (never letting a wrong-symbol quote reach A3A's `MISALIGNED_ANALYSIS_INPUT` guard as a full HTTP 500); two provider-error messages no longer echo raw malformed field values. 68 `tests/reference_quotes/` (was 59) + 49 `tests/api/` tests (was 48). **Accepted (D91)** after the D89 implementation and D90 hardening, plus one controlled live-provider smoke against the real Binance Spot last-trade endpoint (`LIVE_QUOTE_SMOKE = PASS`, a real observation built into a valid `ReferenceQuote`, no retry, never repeated). Pointer: `docs/A3B2_REFERENCE_QUOTE.md` | DONE / ACCEPTED |
| A3B3 — AI Explanation + Chart Review HTTP Orchestration | Public HTTP surface for A1/A2's AI layers | `POST /api/v1/explanations/{symbol}` + `POST /api/v1/chart-review/{symbol}` (`services/engine/app/api/ai_models.py`/`ai_dependencies.py`/`ai_service.py`/`chart_upload.py`/`errors.py`/`explanations.py`/`chart_review.py`). Both recompute the deterministic A3A analysis server-side via the reused `AnalysisHttpService`, call A1's/A2's own accepted context builders on that exact result, and construct a Gemini provider — via a deferred factory, never a pre-built one — only after that context succeeded; an invalid symbol/timeframe, a market-data failure, or A3A's `EXPLANATION_CONTEXT_UNREPRESENTABLE_RISK_STATE` guard all cause zero provider constructions. Every A1/A2 AI outcome is a feature status, never an HTTP failure, when deterministic analysis itself succeeded; the new `PublicExplanationResult` has no `failure_detail` field (explicit allowlist mapper, never a denylist projection); `ChartReviewResult` is reused directly as the chart-review response. Chart Review's `AnalysisHttpService` is always constructed with `quote_service=None` — zero reference-quote provider calls, proven directly. The raw chart-image body is bounded-streamed to `MAX_CHART_IMAGE_BYTES` before full materialization, MIME/byte-signature checked, then still passed through the accepted `build_chart_image_payload()` validator. Every constructed provider is closed in a `finally` block for every outcome; a provider-factory exception degrades to "unavailable" rather than failing the request; the synchronous `AnalysisHttpService.build_analysis()` is offloaded via `run_in_threadpool`. 106 offline `tests/api/` tests (was 49, +57); every test overrides both new AI provider-factory dependencies; `GET /api/v1/analysis/{symbol}` proven unaffected even when both are wired to explode. No live Binance/Gemini request. **Accepted (D93)** — no additional live provider smoke was necessary, since A1B/A2B/A3B2's concrete providers were already separately accepted on controlled real-provider evidence; A3B3 validates HTTP orchestration fully offline. Accepting A3B3 completes A3B and, with A3A already accepted, completes A3 as a whole. Pointer: `docs/A3B3_AI_HTTP_ORCHESTRATION.md` | DONE / ACCEPTED |
| A4 — Product Frontend | Full decision-support workflow UI (was Phase 15) | Unlocked by A3's full acceptance (D93). Real decision-support frontend over `apps/web/` (Next.js 16/React 19/App Router, replacing the Phase-1 placeholder): a same-origin BFF (`app/api/analysis/[symbol]`/`explanations/[symbol]`/`chart-review/[symbol]`) is the only network path from the browser — `VSIGNAL_ENGINE_BASE_URL` is server-only, resolved at request time, never in the client bundle; every upstream response is Zod-validated against schemas mirroring the accepted backend models field-for-field, with every Decimal field kept as a string. `/` is the Analysis workbench (Market Overview -> Technical Analysis -> System Risk Scenario -> manually-triggered AI Explanation); `/chart-review` is a dedicated bounded raw-image-upload flow with authoritative-snapshot-first rendering. The Explanation endpoint's own returned analysis always replaces the prior snapshot (visible note on change); every async workflow uses monotonic request IDs + `AbortController` so a stale response can never overwrite a newer selection. Mandatory Indonesian safety disclosures render unconditionally; `signal_strength` is never relabeled Confidence, enforced by a copy-regression test. No auth/History/Scanner/risk-calculator functionality — shown only as disabled future nav items. No Tailwind or new state/chart/UI library. D96 hardening replaced the shared 20s BFF timeout with three frozen route-specific ceilings (30s/60s/45s) so the BFF can never preempt accepted backend AI degradation, and completed Chart Review's extraction rendering, production fail-closed engine config, and Playwright server isolation. D97 hardening closed a remaining gap where the safety-ceiling timer was cleared before response-body consumption completed, so each ceiling now covers the full fetch+body lifecycle. 105 Vitest tests + 10 Playwright E2E scenarios, all offline/mocked — no live Binance/Gemini request; builds/starts with no `GEMINI_API_KEY`. **Accepted (D98)** on the D95 implementation plus D96/D97 external-review hardening evidence. Pointer: `docs/A4_PRODUCT_FRONTEND.md` | DONE / ACCEPTED |
| A5 — History / Journal | Auditable analysis history (a new sibling engine package, NOT a reuse of the frozen Phase 6 `signals` schema) | Unlocked by A4's full acceptance (D98). New `services/engine/app/history/` package + migration `0003_a5_history_journal` (`app/persistence/` untouched). Saves the exact accepted `DecisionSupportAnalysis`/`ExplanationHttpResponse`/`ChartReviewResult` via an engine-signed HMAC-SHA256 History Capture Token (stdlib crypto only) emitted as an optional response header on the existing A3 routes with no body/status change — never a save-time recomputation. Anonymous browser-scoped isolation via an HttpOnly `vsignal_history_session` cookie the BFF owns end to end; the engine stores only a one-way `owner_key`, never the raw session — explicitly not real account authentication (A7 scope). `history_entries`/`history_note_revisions` are database-level append-only (triggers reject `UPDATE`/`DELETE`), with idempotent save and optimistic-concurrency journal notes. The six historical research guards were refined identically (frozen `alembic` path narrowed from the whole directory to its four legacy files); all six baseline SHAs unchanged. `/history` and `/history/[id]` render only the persisted artifact, proven to make zero live Analysis/Explanation/Chart Review calls. D100 hardening: signing-unavailable/capture-error status split, idempotency-key retry fix, filter-state reset, strict base64url decoders, BFF Idempotency-Key/cookie validation. D101 hardening: History save/note DB work offloaded via `run_in_threadpool` so it never blocks the FastAPI event loop; BFF validates the History path id as a canonical UUID before any upstream fetch. 1983 engine pytest (was 1864 pre-A5), 184 web Vitest tests (was 105 pre-A5), 15 Playwright scenarios (was 10 pre-A5), all offline. Pointer: `docs/A5_HISTORY_JOURNAL.md` | DONE / ACCEPTED (D102) |
| A6 — Daily Market Scanner / Watchlist | Deterministic, on-demand condition scanner over the fixed four-symbol universe, not a validated signal feed/predictive model/recommendation engine (was Phase 14 — deliberately rescoped away from that phase's *scheduled* candle-close concept; A6 v0.1 has no cron/background scheduler, no personalized watchlist, no AI, no `ReferenceQuote`, no persistence) | Unlocked by A5's full acceptance (D102). New `services/engine/app/scanner/` package (no migration) reuses the accepted `AnalysisHttpService` per symbol with `quote_service=None` and one shared `scan_reference_time`; exactly four frozen v0.1 conditions (`TECHNICAL_BIAS_BUY`/`TECHNICAL_BIAS_SELL`/`BREAKOUT_HIGH20`/`BREAKDOWN_LOW20`) derived only from already-emitted A3A facts. One timeframe per request; all four canonical markets always returned; one market's failure degrades only that item, never the whole scan. `GET /api/v1/scanner` offloads the whole scan via `run_in_threadpool`. Same-origin BFF (`SCANNER_BFF_TIMEOUT_MS=60_000` on the D97 lifecycle); `/scanner` activates the Scanner nav item, manual-scan-only (no auto-poll), race-safe rescan, canonical (never ranked) order, mandatory disclosure. D104 hardening: engine Pydantic + frontend Zod both mechanically enforce the full response-contract semantic invariants (exact universe/order, AVAILABLE/UNAVAILABLE field consistency, condition/qualification agreement, exact counts); explicit "Breakout 20-bar"/"Breakdown 20-bar" state now visible for both true and false. 2059 engine pytest (was 1983), 264 web Vitest tests (was 184), 21 Playwright scenarios (was 15), all offline. Pointer: `docs/A6_DAILY_SCANNER.md` | DONE / ACCEPTED (D105) |
| A7 — Product Contract Rebaseline: Accuracy, Trading Modes & Evidence Semantics | Documentation/specification only — resequences the roadmap after a new supervisor requirement (signal accuracy/win-rate statistics, TP/SL outcome statistics, a wider timeframe/trading-style/strategy universe, an in-app Performance surface) arrived after A6 was already accepted (D106) | Unlocked by A6's full acceptance (D105). Defines the future `M1`/`M5`/`M15`/`M30`/`H1`/`H4`/`D1` timeframe universe; `TradingStyle` (`SCALPING`/`DAY_TRADE`/`SWING`/`POSITION`) as fully independent from timeframe (no compatibility matrix — all 4×7=28 combinations valid); `StrategyFamily` (`AUTO`/`TREND_FOLLOWING`/`MEAN_REVERSION`/`BREAKOUT`/`NEWS`/`SYSTEMATIC_QUANT`) with explicit semantic boundaries; the non-interchangeable `HISTORICAL_SIMULATED`/`FORWARD_OBSERVED` evidence classes; future immutable forward-signal identity (semantic only); target-level (TP1/TP2/TP3) outcome states; the explicitly-named `TP-vs-SL` metric family with mandatory sample sizes and population/coverage context; the forward-observation dedup/idempotency principle; the confidence-terminology boundary; research-isolation and versioning rules; and complete non-overlap with A5/A6. D107 hardening (population/coverage, dedup/idempotency, `FORWARD_OBSERVED`-is-signal-outcome clarification, A8 "Expanded-Timeframe" naming). Zero executable/test/migration/research change. **Accepted (D108)** on the D106+D107 evidence, CI run `35560096380` green on both jobs. Pointer: `docs/A7_SUPERVISOR_ACCURACY_EXPANSION_SPEC.md` | DONE / ACCEPTED (D108) |
| A8 — Expanded-Timeframe + Trading-Style Engine v2 | Full timeframe universe + independent trading-style runtime support | Unlocked by A7's full acceptance (D108). Owns: `M1`/`M5`/`M15`/`M30`/`H1`/`H4`/`D1` canonical runtime support; `TradingStyle` as an independent first-class validated input (every style × every timeframe, no compatibility matrix); removal of the v0.1 timeframe→style derivation; separately-versioned holding-horizon/expiry semantics; versioned risk adaptation; preserved style+timeframe identity. Does not own strategy-family implementations, `AUTO` routing, analytics, forward tracking, or production hardening. **A8A (D109) freezes the technical design**: a new sibling package `services/engine/app/trading_modes/` (outside every frozen legacy path), the v2 Binance interval/second mapping for all seven timeframes, the dynamic `required_closed_history_bars` warm-up rule (`max(140, bars_per_24h+1)`), the `features-v0.2`/`trend-baseline-v0.2`/`risk-v0.2`/`decision-support-analysis-v0.2` version identities with required v0.1 parity tests, the style-independent-from-timeframe `risk-v0.2` holding-horizon policy (SCALPING=3h/DAY_TRADE=12h/SWING=5d/POSITION=30d), and the new `GET /api/v2/analysis/{symbol}` boundary alongside the untouched v1 route — split into non-overlapping **A8B (Expanded-Timeframe Foundation)** and **A8C (Trading-Style Risk + Analysis v2)** slices, both required for A8 to be `DONE`. **D110 hardened this design** on six external-review findings (A8B packaging/distribution ownership of `app.trading_modes`; A8C's reuse of the accepted `ReferenceQuoteService` as the sole authoritative reference entry; the `strategy_version` provenance field name, never `baseline_strategy_version`; mechanical `risk-v0.2` parity tests for the three canonical pairs; the `trading_style`/`holding_horizon_seconds`/`expires_at` fields frozen now rather than deferred; and the v2 route as a new sibling module registered via `app/main.py`, never touching the frozen `app/api/` files) — still docs/design only. **Accepted (D111)** on the D109+D110 evidence — external review PASS, no remaining P0/P1/P2 blocker, CI run `35562890238` green on both `engine` and `web`. **A8B (Expanded-Timeframe Foundation) is now UNLOCKED / NEXT**; A8C remains LOCKED pending A8B's own acceptance. **A8B implemented (D112)**: the `app/trading_modes/` package (`domain.py`/`acquisition.py`/`features.py`), the v2 seven-timeframe/`TradingStyle` domain, `TradingModeMarketDataService` reusing the accepted `BinanceSpotProvider`/parsing/validation unmodified, and `features-v0.2` with exact v0.1 parity proven on `M15`/`H1`/`H4`; `pyproject.toml` gained one package-list entry (`app.trading_modes`) with an offline import regression. Zero diff under every frozen legacy production path. **Accepted (D113)** on the D112 evidence — external review PASS, no remaining P0/P1/P2 blocker, CI run `35566777206` green on both `engine` and `web`. **A8C (Trading-Style Risk + Analysis v2) implemented (D114)**: `trend-baseline-v0.2`/`risk-v0.2`/`decision-support-analysis-v0.2` (`app/trading_modes/signal.py`/`risk.py`/`analysis.py`), `RiskDecisionV2` (`trading_style`/`holding_horizon_seconds`/`expires_at`, frozen horizons SCALPING=10800s/DAY_TRADE=43200s/SWING=432000s/POSITION=2592000s), the accepted `ReferenceQuoteService` reused unmodified, and the new `GET /api/v2/analysis/{symbol}` route (`app/api/analysis_v2.py`/`analysis_v2_service.py`, registered only via `app/main.py`) — with exact v0.1 signal/risk parity proven on M15/H1/H4 (and the three canonical style pairs), all 28 Style×Timeframe combinations proven valid, no History/AI integration, and the accepted v1 regression set green unmodified. **D115 hardened** one external-review finding (P1): `STYLE_HORIZON_SECONDS` was a mutable `dict`, now a read-only `MappingProxyType`-backed `Mapping` (mirroring the accepted `risk-v0.1` precedent), with a mutation-proof regression proving item assignment raises `TypeError` and the four values (unchanged) still evaluate correctly. No semantic change beyond enforcing the already-accepted frozen contract. **Accepted (D116)** on the D114+D115 evidence — final external review PASS, P0=0/P1=0/P2=0, CI run `35572221413` green on both `engine` and `web`. **Accepting A8C completes A8 as a whole — DONE / ACCEPTED.** **A9 (Multi-Strategy Engine + Deterministic Auto Router) is now UNLOCKED / NEXT** — not yet implemented. Pointer: `docs/A8_EXPANDED_TIMEFRAME_TRADING_STYLE_DESIGN.md`, `docs/A8B_EXPANDED_TIMEFRAME_FOUNDATION.md`, `docs/A8C_TRADING_STYLE_RISK_ANALYSIS_V2.md`. | DONE / ACCEPTED (A8A/A8B/A8C: D111/D113/D116) |
| A9 — Multi-Strategy Engine + Deterministic Auto Router | Trend Following / Mean Reversion / Breakout / News / Systematic Quant + deterministic AUTO routing | Unlocked by A8's full acceptance (D116). Owns strategy-family implementations, the News integration contract/runtime, Systematic Quant's rules-based mode, and deterministic `AUTO` routing. Does not own the performance dashboard, forward outcome tracking, a production scheduler, or final UI analytics. **A9A (D117) freezes the technical design**: a new sibling package `services/engine/app/multi_strategy/` (outside the frozen A8 `app/trading_modes/` v2 contract), the `StrategyFamily` enum (`AUTO`/`TREND_FOLLOWING`/`MEAN_REVERSION`/`BREAKOUT`/`NEWS`/`SYSTEMATIC_QUANT`, never merged with `TradingStyle`/`Timeframe`), requested-vs-selected strategy identity (selected never `AUTO`), the `trend-following-v0.1`/`mean-reversion-v0.1`/`breakout-v0.1`/`news-event-response-v0.1`/`systematic-quant-rules-v0.1`/`auto-router-v0.1`/`risk-v0.3`/`decision-support-analysis-v0.3` version identities, the deterministic MEAN_REVERSION/BREAKOUT/SYSTEMATIC_QUANT scoring policies, the Alpha Vantage NEWS_SENTIMENT provider boundary and freshness/direction policy, the deterministic AUTO router priority, and the new `GET /api/v3/analysis/{symbol}` boundary alongside the untouched v2 route — split into non-overlapping **A9B (Multi-Strategy Core + AUTO Router)** and **A9C (NEWS + Risk/Analysis v3 Integration)** slices, both required for A9 to be `DONE`. Zero executable/test/migration/research change. **D118 hardened** six external-review findings (P1×4/P2×2): symmetric BREAKOUT confirmation scoring (bull all-positive, bear all-negative); exact `strategy_score`/`max_abs_strategy_score`/`signal_strength` semantics per family (NEWS intentionally scoreless); NEWS direction now computed from a server-owned post-publication `news_reaction_return` anchored to a closed candle at/before `published_at` (never raw `return_1`); AUTO frozen to select-once/evaluate-once with no fallback on a selected `NO_TRADE`; deterministic SHA-256 `event_id`/candidate-selection rules; and mechanical policy immutability (frozen configs, `MappingProxyType`, immutable tuples, no environment-configurable thresholds) — still docs/design only. **Accepted (D119)** on the D117+D118 evidence — final external review PASS, P0=0/P1=0/P2=0, CI run `35579943712` green on both `engine` and `web`. **A9B (Multi-Strategy Core + AUTO Router) implemented (D120)**: the new sibling package `app/multi_strategy/`, `StrategyFamily`, the immutable version/max-score registries, `StrategyDecision`, the `TREND_FOLLOWING` wrapper (exact parity with the accepted `evaluate_signal_v2` proven), `MEAN_REVERSION`/`BREAKOUT`(symmetric)/`SYSTEMATIC_QUANT` v0.1 (bull/bear `+5`/`-5`, `+6`/`-6`, `+6`/`-6`), the provider-neutral `NewsRoutingContext`, the deterministic `AUTO` router with select-once/no-fallback mechanically proven, and mechanical policy immutability — 154 new tests passing, the accepted A8/strategy regression (355 tests) unaffected, zero diff under every frozen legacy path. **D121 hardened** one external-review finding (P2: stale `README.md` current-state text, zero runtime/test change). **Accepted (D122)** on the D120+D121 evidence — final external review PASS, P0=0/P1=0/P2=0, CI runs `35585064533` (D120) and `35586234913` (D121) both green on `engine`/`web`. **A9C (NEWS + Risk/Analysis v3 Integration) implemented (D123)**: the provider-neutral NEWS domain (`app/multi_strategy/news.py`/`news_provider.py`/`settings.py`), the deterministic Alpha Vantage `NEWS_SENTIMENT` adapter (exact request contract, stable degradation codes, deterministic event identity/selection), the post-publication `news_reaction_return` NEWS evaluator (`NEWS` always scoreless), `AUTO` reuse with select-once/no-double-fetch, `risk-v0.3` (`app/multi_strategy/risk.py`, TREND_FOLLOWING parity against `risk-v0.2` mechanically proven), `decision-support-analysis-v0.3` (`app/multi_strategy/analysis.py`, no `technical_analysis` field, `strategy_analysis` is the v3 surface), and the new `GET /api/v3/analysis/{symbol}` boundary alongside the untouched v2 route — 157 new tests passing (124 package + 33 API), the accepted A9B (154 tests) and A8/v2 (187 tests) regressions unaffected, full engine suite 2406 passed/151 skipped, zero diff under every frozen legacy path and the accepted A9B core. **D124 hardened** one external-review finding (P1: the Alpha Vantage provider constructed `NewsEvent.fetched_at` via an independent wall-clock call instead of the injected `reference_time` — fixed so the provider now propagates `reference_time` into `fetched_at`, with no other A9C semantic change). **D125 performed the required controlled live Alpha Vantage `NEWS_SENTIMENT` smoke — exactly one real request, `AVAILABLE`, 12 events, every event's `fetched_at` equal to the single injected `reference_time` — and it PASSED** (`LIVE_ALPHA_VANTAGE_SMOKE = PASSED`; evidence/docs only, zero executable diff). **D126 closed the post-smoke documentation-consistency findings (P0=0/P1=0/P2=2).** **Accepted (D127)** on the D123+D124+D125+D126 lineage — final external review PASS, P0=0/P1=0/P2=0, accepted A9C head `e3ad6016722160c0fd526086b83739fb8bf387d7`, CI run `35624057945` green on both `engine` and `web` for that exact SHA. **Accepting A9C completes A9 as a whole — DONE / ACCEPTED**; the acceptance covers integration, determinism, and contract correctness only — not autonomous-trading validation, not profitability, and not a global "VSignal accuracy" claim. **A10 (Historical Signal Evaluation v2) is now UNLOCKED / NEXT** — not implemented by the closeout. Pointer: `docs/A9_MULTI_STRATEGY_AUTO_ROUTER_DESIGN.md`, `docs/A9B_MULTI_STRATEGY_CORE_AUTO_ROUTER.md`, `docs/A9C_NEWS_RISK_ANALYSIS_V3.md`. | DONE / ACCEPTED (A9A/A9B/A9C: D119/D122/D127) |
| Product UI Refinement (D141 + D142 + D143) | Full-product UI clarity, consistency, responsive behaviour and accessibility across every current user-facing surface | **D141** established the shared page language (spacing/type tokens, `PageHeader`, `StateCard`, `Stat`/`DefinitionRow`, tabular numerals) and the restrained decision-support hierarchy across `/`, `/signal-ai`, `/scanner`, `/history`, `/history/[id]`, `/chart-review` and the shared shell; external source review returned P0=0/P1=0/P2=1. **D142** closed that P2 with a segment-safe active-route rule shared by both navs, so `/history/[id]` stays under Riwayat. A production visual review then raised one P1 on the legacy `/` Analisis result, which **D143** closed by bringing Market Overview, Technical Analysis and Risk Scenario to the same hierarchy — authoritative Entry (`reference_entry`), Stop Loss (`decision.stop`) and exactly one Take Profit (the `level === 1` target), with TP2/TP3 retained in the accepted contract and history artifacts but not displayed, `NO_TRADE` explicitly non-actionable, and diagnostics demoted. **Accepted (D144)** — final review PASS, **P0=0/P1=0/P2=0**, on D143 CI `35727342430` green for the exact accepted SHA `dbc7aef9e8443fbec66108222a468e306d63faf6`. Presentation only: zero engine, strategy, AUTO, risk, NEWS, scanner, history-persistence, chart-review, API, BFF, historical-evaluation or research semantic change, and no claim of guaranteed return, validated probability, autonomous execution or global accuracy. The UI-refinement lineage is CLOSED; no further UI phase unless a concrete defect is reported. Pointer: `docs/D141_PRODUCT_UI_REFINEMENT.md`, `reviews/D141_PRODUCT_UI_REVIEW_CHECKLIST.md`. | DONE / ACCEPTED (D144) |
| A10 — Historical Signal Evaluation v2 | Separately-versioned historical TP/SL evaluation protocol | Unlocked by A9's full acceptance (D127). Owns historical/simulated outcome evaluation (`HISTORICAL_SIMULATED` only), performance metrics, breakdown data, and protected-research-boundary discipline (R2C/Phase 12B/2025/2026 remain untouched — unlocking A10 does **not** authorize opening any of those protected artifacts). Does not own forward-observed tracking (A11) or the final Performance UI (A12). **A10A (D129) froze the design/protocol**: the `historical-evaluation-v0.2`/`historical-dataset-v0.1`/`historical-outcome-policy-v0.2` identities, the causal no-lookahead replay timeline, the opportunity population and deterministic opportunity identity, the uniform `2022-01-01Z..2025-01-01Z` dataset window across all seven timeframes (clear of protected 2025/2026 material), the exact `TP-vs-SL` denominator / zero-denominator / sample-size semantics, the required breakdowns, AUTO select-once replay semantics, and a **NEWS `UNSUPPORTED`** historical disposition. **D130** closed the first external-review round (P0=0/P1=4/P2=3): a two-stage causal model separating the `HistoricalDecisionSnapshot` from `NEXT_BAR_OPEN`/`risk-v0.3`, corrected reconciliation, a date/time-window breakdown over a retained observation stream, a lower-timeframe partial-horizon rule, a finest-first lower-timeframe map, frozen manual-NEWS semantics, and a deterministic `ReportCore` — surfacing integration finding F-1. **D131** closed the final round (P0=0/P1=4/P2=1): F-1 resolved **without touching Phase 7** (`app/backtest` is a guard-frozen legacy path), so A10 owns its own seven-timeframe resolver under a mandatory parity contract with exactly three divergence classes; partial-horizon evidence validation split from full-base-candle escalation; population denominators split into a pre-opportunity tier and a decision-opportunity tier; and `RISK_REJECTED` separated from risk-unavailable. **Accepted (D132)** — final design review PASS, **P0=0/P1=0/P2=0** (the one P2 was review-checklist documentation consistency, reconciled in D132), with no runtime design change. **A10A = `DONE / ACCEPTED` — a DESIGN acceptance only.** **A10B1 (D133)** then implemented the first runtime slice: the `app/historical_evaluation/` package with the frozen identities and the seven-timeframe `historical-outcome-policy-v0.2` resolver, including first-class `AMBIGUOUS`, the finest-first lower-timeframe policy, Mode A full-base-candle reconstruction and Mode B partial-horizon observation, under a mechanical nine-case Phase 7 parity contract — 62 focused tests, full engine suite 2471 passed/151 skipped, Phase 7 and research byte-identical, zero provider calls. **D134** then closed the external-review findings (P0=0/P1=2/P2=2): `AMBIGUOUS` no longer asserts a stop exit, UTC is enforced at the pure input boundary and in the domain model, the Mode B close-time clarification was accepted and documented without a version bump, and parity was broadened with an `M15`/`H1`/`H4` matrix — 97 focused tests, full engine suite 2506 passed/151 skipped. **Accepted (D135)** — final external review PASS, P0=0/P1=0/P2=0, with D134 CI `35704197020` green on `engine`/`web` for the exact accepted SHA as the acceptance gate. **A10B1 = `DONE / ACCEPTED`** (outcome-core runtime semantics only) and **A10B2 = `UNLOCKED / NEXT`**, not started. **No dataset was downloaded, no historical performance result was generated, `HISTORICAL_SIMULATED` remains distinct from `FORWARD_OBSERVED`, no global "VSignal accuracy" number exists, and A10 overall is not complete.** Pointer: `docs/A10_HISTORICAL_SIGNAL_EVALUATION_V2_DESIGN.md`, `reviews/OPTION_A_A10A_DESIGN_REVIEW_CHECKLIST.md`. | COMPLETE / ACCEPTED (D167). A10A = DONE / ACCEPTED, D132; A10B1 = DONE / ACCEPTED, D135; A10B2 = DONE / ACCEPTED, D155 (A10B2A D140, A10B2B1 D147, A10B2B2A D150, A10B2B2B D155); A10B3/A10B4/A10B5 = DONE / ACCEPTED — the production replay completed 2,886 / 2,886 execution units and sealed a COMPLETE report, verified by verify_full_replay_report (D166); A10B6 = COMPLETE / ACCEPTED (D167) on a read-only external review, verdict PASS WITH DOCUMENTATION FIX, fixes applied. Accepts historical-simulated evidence quality and claim discipline only — not profitability, not forward-observed performance, and no global "VSignal accuracy" number, none of which exists or is derivable. Forward-observed tracking (A11) and the Performance UI (A12) remain out of scope. |
| Cross-Asset Supervisor MVP (D156 + D157, accepted D158) | FOREX + Gold/Silver + Oil + Stock Indices as a canonical VSignal market universe | Controlled priority insertion requested by the supervisor, taken **before** historical replay continues. Owns twelve canonical cross-asset instruments across `FOREX`/`METAL`/`ENERGY`/`INDEX`, their immutable registry and validation, a provider-neutral market-data protocol (`Decimal` prices, aware-UTC timestamps, optional never-fabricated volume), the frozen instrument-to-vendor mapping with **energy and index mappings deliberately unresolved rather than guessed** and **no ETF substituted for an index**, package-local provider credentials, the server-owned catalog `GET /api/v1/cross-assets`, a fail-closed candle boundary, and the grouped supervisor market selector on `/signal-ai`. Does **not** own any cross-asset signal, direction, entry, stop loss, take profit, risk level, threshold or historical evaluation — cross-asset strategy/risk calibration is unvalidated and **no accepted crypto threshold is reused**. Does not modify `app/market_data/`, the accepted v1/v2/v3 analysis semantics, the accepted crypto universe or the accepted A10 production dataset. Historical evaluation for cross-assets would be separate future evidence with its own dataset, provider verification, session/calendar model and acceptance. Pointer: `docs/CROSS_ASSET_SUPERVISOR_MVP.md`. | DONE / ACCEPTED (D158) — foundation only: canonical universe + provider-neutral boundary. No cross-asset BUY/SELL signal and no cross-asset historical performance exist. Twelve Data live connectivity NOT tested or accepted. Forex/Gold/Silver provider setup + connectivity = UNLOCKED / NEXT, not started; energy/index provider mappings unresolved by design. Historical replay was PAUSED / STILL UNLOCKED at D158; it has since completed and A10 = COMPLETE / ACCEPTED (D167) |
| A11 — Forward Signal Lifecycle & Outcome Tracking | Immutable forward-signal identity + target-level outcome tracking (per-family levels, never assumed uniform) | Owns immutable generated-signal identity, the forward state lifecycle, target-level outcome evaluation, and the versioned outcome policy. Does not own the final analytics UI or full production hardening. Partially implemented and partially accepted: the A11B identity and persistence core and the A11C pure resolver, lifecycle and forward session policy all exist and are externally accepted. Implemented in A11D and awaiting external review: automatic opportunity/signal capture at the accepted runtime analysis boundaries, provider-backed callable acquisition, forward evidence ingestion, the runtime route integration side effects, and atomic resolver/event persistence. Still absent entirely: any autonomous scheduler, worker or polling loop, the controlled A11E live smoke, provider SLO and operational hardening, analytics, metrics, UI, the public performance API and all A12/A13 functionality. A11 overall is not complete. | COMPLETE / ACCEPTED (D197). A11A = COMPLETE / ACCEPTED (D168) — a design and contract acceptance only, not authorization to implement; external review returned CORE CONTRACT = PASS across twelve findings. A11B = COMPLETE / ACCEPTED (D169 implementation, D170 hardening P1-13..P1-19, D171 final hardening P1-20..P1-24, D172 external acceptance): the sibling package `app/forward_tracking/`, migration `0006_a11b_forward_tracking`, the three source-of-truth stores, 242 focused forward_tracking tests, full engine suite 4,154 passed / 0 skipped. A11C = COMPLETE / ACCEPTED (D179 external acceptance; D173 implementation, hardened in D174 P1-25..P1-30, D175 P1-31..P1-35, D176 P1-36..P1-38, D177 P1-39..P1-40 and D178 P1-41): `resolver.py`, `lifecycle.py`, `policy.py` and the provider-neutral `app/market_sessions.py`, 475 focused forward_tracking tests, full engine suite 4,387 passed / 0 skipped, no migration or schema change required. The acceptance covers pure/offline resolution semantics only, and at D179 no acquisition, provider execution or runtime ingestion existed; those arrived with A11D below and are review-pending, not accepted. A11D = COMPLETE / ACCEPTED (D187 final external acceptance; D181 implementation): `app/forward_tracking/runtime/` capture, acquisition and ingestion wired to the accepted v3 and cross-asset analysis boundaries, no new provider, no migration, 647 focused forward_tracking tests, full engine suite 4,565 passed / 0 skipped, hardened in D182 (P1-2..P1-4: lock-before-reload, one coverage row per acquisition, process-env-only write enable) and D183 (P1-1: the frozen `requested_window_*` meaning restored after D182 redefined it as the returned span — crypto persists its genuinely bounded request, count-only cross-asset adapters emit no ACQUISITION_COVERAGE at all; plus the `[start_ms, end_ms)` end-exclusive translation bug in the additive bounded Binance method) and D184 (a `WAITING / NOT_DUE` key now makes zero provider calls instead of requesting a still-forming bar). D185 recorded an external acceptance (PASS, P0=0 / P1=0 / P2=0 against f4c375759fee47862a092c2ff4aea1fd49ceada7 on CI run 40351708180), but an independent source re-review then found three unresolved issues — a terminal signal re-polled at its resolving instant raised instead of no-opping, a cross-asset capability rejection reported a provider call that never happened, and the design-document A11D gate still demanded degrade-open sealing — so that PASS was not technically valid as it stood. All three were closed in D186, and external re-review then returned PASS with P0=0 / P1=0 / P2=0 against aff1bd175d20d2ffcf67027a8178c52447f926f4 on CI run 40361926603 (engine 4,565 passed / 0 skipped; web 463 unit + 55 Playwright; Vercel engine and web success), recorded as the authoritative acceptance in D187. A11D = COMPLETE / ACCEPTED (D187). The acceptance covers the runtime machinery only — not a controlled live provider smoke, production provider reliability or availability, quotas, latency or SLOs, production entitlement behaviour, autonomous polling, any scheduler or worker, automatic lifecycle advancement, operational monitoring, circuit breakers, production caching, notification delivery, controlled forward-observation evidence, A11E, metrics, analytics, Signal Coverage, TP-vs-SL, Resolution Rate, PnL, expectancy, Sharpe, profitability, any global VSignal accuracy number, live predictive accuracy, forward performance of any kind, UI, a public performance API, or A12/A13 — and asserts nothing about whether production forward tracking is enabled. The acceptance covers the runtime capture/acquisition/ingestion machinery only — not a live provider smoke, real provider availability, latency, SLOs, quota or entitlement behaviour in any deployment, any scheduler, worker or autonomous polling, automatic lifecycle advancement, operational monitoring, circuit breakers, production caching, notification delivery, controlled forward-observation evidence, A11E, analytics, Signal Coverage, TP-vs-SL, Resolution Rate, PnL, expectancy, Sharpe, profitability, any global VSignal accuracy number, live predictive accuracy, UI, a public performance API, or A12/A13. A11E = COMPLETE / ACCEPTED (D197; D188, hardened in D189-D193 — durable cross-process budget reservation, a second gate verifying the database instance rather than only its hostname, a digest binding every persisted event fact, a corrected ambient-configuration claim, and a disposable-instance identity: D190 bound it to a custom PostgreSQL parameter, which external review refuted because such parameters are client-settable via PGOPTIONS, so D191 replaced it with out-of-band Docker Engine container provenance verified before the first database connection, and D192 pinned the whole endpoint — a literal 127.0.0.1 URL matched against Docker's published HostIp:HostPort from a local unix-socket daemon, since a matching port alone let an aliased hostname authorize a connection that never reached the container, and D193 made the effective Docker endpoint Docker's own answer rather than an early-returned DOCKER_HOST that DOCKER_CONTEXT can override): the bounded controlled-forward-smoke operator and two authorized live runs. Run #1 (D188) sealed a signal and confirmed WAITING / NOT_DUE live but ingested nothing. Run #2 (D194) ingested 11 genuine Twelve Data EURUSD M5 closed bars within 6 of 12 metered requests, evaluated them in market-time order and reached RESOLVED / PRIMARY: SL_HIT, verified against the real bar and replayed reproducibly (digest 59b310a1…, gapless 1..27) and, after D195, independently verifiable from a committed deterministic event-stream export that recomputes that digest offline with no database or provider; D196 then made the destructive pytest fixture fail closed, so an uninspectable database can no longer authorize migration or TRUNCATE. No performance figure is published. Still untested: crypto v3 (api.binance.com unreachable, no endpoint substituted) and live ACQUISITION_COVERAGE, GAP_RECORDED, EVIDENCE_CONFLICT and mixed provenance. Externally accepted and merged at D197 (PR #23, merge commit 8603b8b0488578a25cfd0ee92b60f3f05fad6f04, post-merge CI 40534850136 success) for forward-observation machinery only, with Run #2 Attempt 1's destroyed event store as a documented historical exception and crypto v3 plus live ACQUISITION_COVERAGE, GAP_RECORDED, EVIDENCE_CONFLICT and mixed provenance retained as untested. No predictive accuracy, win rate, profitability or production-readiness claim. A11 overall = COMPLETE / ACCEPTED. Still absent: analytics, metrics, UI, public performance API, scheduler/worker, provider SLOs and the controlled live smoke. |
| A12 — Performance Analytics + Product UI | In-app Performance page + Analyze-page enhancements | Owns the analytics API/aggregation, `TP-vs-SL` and required breakdowns/sample sizes, historical-vs-forward separation, and the Performance page. Does not own auth/runtime hardening or provider SLOs. Does not own public publication of any metric: A12 was unlocked for design by D197 and D199 fixed the exposure boundary — implementation is authorized, public exposure is not, and A13 owns the access and publication decision. The Analyze-page forward-status strip is deferred (D198 P1-5): the accepted A11D contract keeps the analysis response byte-identical with tracking on and off, so no safe way to identify a page's signal exists inside A12. | IMPLEMENTATION / IN PROGRESS. A12A = DESIGN / FINAL REVIEW PENDING (D199, PR #24). A12B = gated analytics backend merged (PR #25, merge commit 76bb5ecabea51571cef20718ccba6b77957ca887, post-merge CI success) — two read-only endpoints mounted only behind the default-off `VSIGNAL_FORWARD_ANALYTICS_EXPOSED` process gate, dual-hash sealed-report verification, replay-based forward target states, and a disclosure floor refusing counts below the minimum population. A12C = MERGED (PR #26, merge commit 3071504e83d42632fff707071cba8a63c53e317e, post-merge Vercel web and engine success; D200, remediated in D201 after an independent review returned CHANGES REQUIRED — a double-counted pending figure, a false `.env`-isolation claim now replaced by a verified dotenv-provenance check with reachability recorded as the open limitation, warnings that borrowed attribution across breakdown rows, and a real axe-core accessibility pass returning zero WCAG 2.1 A/AA violations) — one `/performance` page and one nav entry, server-rendered with no public analytics proxy route, behind a second default-off web gate whose off state is a framework 404; evidence classes and target populations kept structurally separate, suppressed rates rendered as words and counts rather than `0%`, forward narrowing filters absent rather than broken. No public exposure is authorized or enabled, no engine/schema/provider/deployment change was made, and no win rate, accuracy, profitability or predictive claim is published anywhere. A12D = IMPLEMENTED / INDEPENDENT ACCEPTANCE PENDING (D205, corrected at D206) — integration, hardening and closeout with no new feature: the authentic sealed A10B5 report verified through the mounted router (both digests recomputed from its bytes; a same-length tampered byte takes the surface down), real persisted A11 facts driven through the whole forward path on a disposable PostgreSQL including three disclosure proofs, backend-to-frontend contract parity over 26 real published rows, and the publication boundary checked from the browser (12 guessed paths 404 with the surface enabled, zero requests to the engine origin). Found and fixed one §13.1 gap — a pooled slice must not be read as representative of each timeframe — and recorded one deliberate §C.4 deviation. Engine 4,712 passed / 0 skipped; web 559 unit and 89 Playwright; axe zero WCAG 2.1 A/AA violations. Both gates remain default-off, no provider request was made, and A12 is not marked accepted by its author. Outstanding for A13: authentication and authorization, the access-and-publication decision, and the reachability of an enabled deployment. |
| A13 — Production Hardening & Operational Runtime | Operational readiness for the product (was the original, pre-D106 "A7 — Production Hardening", was Phase 17) | Carries the complete, intact old-A7 production-hardening scope: per D75, provider availability/latency SLOs, monitoring/metrics, circuit-breaker evaluation, provider/model fallback and stable Gemini fallback candidates, concurrency/load/quota tests; per A6/D106, also real authentication/session identity, tenant isolation, personalized watchlists, background scheduled scanning, notification delivery, scanner/outcome operational persistence, and production caching/rate limiting. A13A is a design/source-audit proposal only (`docs/A13A_PRODUCTION_HARDENING_DESIGN.md`); no A13 runtime implementation or public metric publication. | A13A DESIGN / INDEPENDENT REVIEW PENDING; A13B+ NOT STARTED |
| A14 — Supervisor UAT / Final Product Acceptance | End-to-end supervisor acceptance and release-readiness decision | Owns regression verification and evidence that the requested supervisor functionality is covered. Must not become another feature-development bucket. Not yet implemented. | LOCKED / FUTURE |

## Current status

- Phase 0 — **DONE**
- Phase 1 — **DONE** (accepted; commit `61d6ac0`)
- Phase 2 — **DONE** (accepted, incl. hardening commit `2ff60e6`)
- Phase 3 — **DONE** (accepted, incl. numerical hardening `3c96179`)
- Phase 4 — **DONE** (accepted, incl. strategy-version lock `41817f3`)
- Phase 5 — **DONE** (accepted, incl. expiry patch `4842487` + repro hardening `813165b`)
- Phase 6 — **DONE** (accepted, incl. persistence-contract hardening `6b8254b`)
- Phase 7 — **DONE** (accepted, incl. hardening `0c420de` + methodology
  integrity `faf2569`)
- Phase 8 — **DONE** — `baseline-eval-v0.1` BLOCKED (evidence preserved); the
  externally-approved segmented `baseline-eval-v0.2` experiment **completed**
  (`736176` included candles, reconciliation all-ok, leakage all-PASS) with a
  valid **NOT_SUPPORTED** disposition, externally reviewed and accepted;
  research code + 69 tests; official empirical experiment blocked by a real
  Binance Spot M15 gap (2023-03-24 halt); no fabricated results. See
  [`CURRENT_PHASE.md`](../CURRENT_PHASE.md) and
  `services/engine/research/phase8/results/DATASET_ACQUISITION_BLOCKED.md`.
- Research Interlude R1 — **DONE** (accepted) — baseline diagnosis completed
  on the same discovery dataset; 86/86 reconciliation checks OK; 3 candidate
  hypotheses, all SECONDARY, none PRIMARY. External review decision:
  `ABANDON_RULE_BASELINE_REDESIGN_AND_PROCEED_TO_ML_RESEARCH`. See
  [`docs/BASELINE_DIAGNOSIS.md`](BASELINE_DIAGNOSIS.md).
- Phase 9 (LLM Explanation) — **DEFERRED**, not implemented.
- Phase 10 (Chart Vision) — **DEFERRED**, not implemented.
- Phase 11 — **DONE** (accepted) — leakage-resistant ML dataset pipeline
  (`ml-dataset-v0.1`); externally reviewed and accepted, incl. the
  acceptance-cleanup pass clarifying the Phase 12 model-input contract (26
  numeric/boolean features + 3 categorical context fields); see
  [`CURRENT_PHASE.md`](../CURRENT_PHASE.md) and
  [`docs/ML_DATASET_SPEC.md`](ML_DATASET_SPEC.md).
- Phase 12A — **DONE** (accepted) — walk-forward (WF1/WF2) development
  (`ml-model-development-v0.1`) completed; preferred
  `LOGISTIC_REGRESSION`/`LR_C_10`/threshold `0.20` frozen; development gate
  **`NOT_SUPPORTED_FOR_INTERNAL_TEST`** (a valid negative result — the filter
  improves net expectancy over the unfiltered baseline in both folds but
  stays net-negative); leakage audit 23/23 PASS, reproducible; 2025
  `INTERNAL_TEST` and 2026 holdout not accessed; externally reviewed and
  accepted. See
  [`docs/ML_MODEL_DEVELOPMENT_RESULTS.md`](ML_MODEL_DEVELOPMENT_RESULTS.md).
- Phase 12R — **DONE** (accepted) — a separately-versioned target redesign
  (`ml-economic-target-v0.1`) reusing Phase 12A's WF1/WF2 development data
  and 26+3 model input: trains Ridge Regression / XGBoost Regression
  directly on realized TP1 BASE net R instead of a binary label, with
  frozen `TOP_05`/`TOP_10`/`TOP_20`/`TOP_30` retention policies (TRAIN-only
  cutoffs). Preferred `RIDGE_REGRESSION`/`RIDGE_A_0_1`/`TOP_20`; development
  gate **`NOT_SUPPORTED_FOR_INTERNAL_TEST`** (real positive Spearman rank
  correlation in both folds, but BASE net expectancy/PF stay
  negative/below 1 in both folds — a second, consistent negative result);
  leakage audit: 28 PASS / 1 `NOT_APPLICABLE` / 0 FAIL / 0 critical FAIL,
  reproducible; 2025 model performance UNCONSUMED, 2026 external holdout
  UNTOUCHED; externally reviewed and accepted. See
  [`docs/ML_ECONOMIC_TARGET_RESEARCH.md`](ML_ECONOMIC_TARGET_RESEARCH.md).
- Phase 12B — **LOCKED / DO NOT RUN**.
- R2A — **DONE** (accepted) — an independent full-market candidate universe
  (`r2-full-market-dataset-v0.1`): every closed, feature-ready candle in
  2022–2024 is a prediction opportunity, `trend-baseline-v0.1`/`risk-v0.1`
  never gate row inclusion; new independent model input (23 causal
  market-state features + symbol/timeframe) and a new first-touch ±1.0 ATR
  direction label (`BUY`/`SELL`/`NO_TRADE`/`UNAVAILABLE`, never a guessed
  direction on unresolved ambiguity). Accepted real build: `549840`
  candidate opportunities, `545937` label-available, leakage audit 30/30
  PASS, reproducible (incl. reversed source-symbol order); 2025/2026
  untouched. **No model trained.** Accepted, frozen dataset:
  `vsignal-r2-dataset-v1:4916fa68a3d1249b29ab9f5838c83b8e4969837950a6503c618b4d74f8d75c3c`
  (an earlier `38cd94a2...` hash is superseded / not accepted — see D62).
  Externally reviewed and accepted. See
  [`docs/R2_CANDIDATE_UNIVERSE_SPEC.md`](R2_CANDIDATE_UNIVERSE_SPEC.md).
- R2B — **DONE / ACCEPTED** — predictive-model development
  (`r2-multiclass-model-v0.1`) over the accepted, frozen R2A dataset's
  WF1/WF2 folds only: multinomial Logistic Regression + XGBoost multiclass,
  identical 23+2 model input, `class_weight=None`, no resampling, TRAIN-only
  preprocessing, frozen `TOP_05`/`TOP_10`/`TOP_20`/`TOP_30`
  directional-margin abstention policies. Preferred
  `XGBOOST_MULTICLASS`/`R2_XGB_D3_LR005`/`TOP_10`: directional hit rate
  `50.51%`/`51.38%` (WF1/WF2), but WF1's Wilson 95% lower bound (`49.78%`)
  does not clear 50%. Predicted-side concentration diagnostic
  (`by_predicted_side`, `>70%` warning threshold): WF1 BUY≈37.73%/
  SELL≈62.27%, WF2 BUY≈37.26%/SELL≈62.74% — no warning in either fold.
  Development gate A✓ B✓ **C✗** D✓ E✓ F✓ →
  **`NOT_SUPPORTED_FOR_ECONOMIC_RESEARCH`**; leakage audit 35/35 PASS,
  reproducible; 2025/2026 untouched; no profitability claim, no economic
  optimization, no calibration. Externally reviewed and accepted. See
  [`docs/R2_PREDICTIVE_MODEL_DEVELOPMENT.md`](R2_PREDICTIVE_MODEL_DEVELOPMENT.md).
- R2C — **LOCKED / DO NOT RUN** — not opened, since R2B's disposition is
  `NOT_SUPPORTED_FOR_ECONOMIC_RESEARCH` and the preregistered gate failed;
  R2C is not next.
- Research Decision Checkpoint — **DONE / ACCEPTED** (externally accepted) —
  synthesized Phase 8/R1/12A/12R/R2A/R2B into a decision matrix. Primary:
  Option A (product pivot toward AI-assisted decision support); Secondary:
  Option C (pause predictive research); Option B only under a genuinely
  new, preregistered, externally reviewed hypothesis. See
  [`docs/RESEARCH_DECISION_CHECKPOINT.md`](RESEARCH_DECISION_CHECKPOINT.md).
- A0 — **DONE / ACCEPTED** — decision-support product specification
  (`decision-support-v0.1`): product positioning, terminology, module
  specs, workflow, AI Explanation/Chart Review contracts, provider
  abstraction, API boundary proposal, disclosure copy, allowed KPIs, and
  the A0–A7 roadmap. Hardened and accepted after external review
  (client-input trust boundary, explicit risk-entry sourcing, split
  numeric grounding, UX copy consistency). Documentation only — no
  frontend, no LLM provider integration, no DB migration. See
  [`docs/PRODUCT_DECISION_SUPPORT_SPEC.md`](PRODUCT_DECISION_SUPPORT_SPEC.md).
- A1 (Structured AI Explanation, was Phase 9) — **DONE / ACCEPTED.**
  - A1A (Structured AI Explanation Core) — **DONE / ACCEPTED** —
    provider-neutral explanation domain/service
    (`services/engine/app/explanations/`), incl. the D69 historical-guard
    compatibility fix, D70 external-review hardening pass, and D74
    timeout-policy hardening (`TIMEOUT_SECONDS: 10.0 -> 15.0`,
    `MAX_ATTEMPTS` unchanged at `2`); no public endpoint. See
    [`docs/A1_STRUCTURED_AI_EXPLANATION.md`](A1_STRUCTURED_AI_EXPLANATION.md).
  - A1B (Gemini provider adapter) — **DONE / ACCEPTED (D75)** — Google
    Gemini `gemini-3.8-flash` via `google-genai==2.23.0`'s Interactions
    API behind the unchanged A1A core, incl. the D72 SDK-retry/error-
    surface hardening and D73 numeric-rendering prompt hardening; still no
    public endpoint. Accepted on real-provider evidence: a controlled real
    Gemini request reached `AVAILABLE` end-to-end through A1A's full
    validation path (`10947.2ms`, `token_usage=2434`), and observed
    failures (`TIMEOUT`, a Gemini high-demand HTTP `500`) were surfaced
    safely without breaking deterministic analysis or exposing raw
    payloads. **This acceptance covers integration correctness and
    graceful-failure behavior, not a Gemini availability SLA** — see
    `docs/DECISIONS.md` D75. See
    [`docs/A1B_GEMINI_PROVIDER.md`](A1B_GEMINI_PROVIDER.md).
- A2 (AI Chart Review / Vision, was Phase 10) — **DONE / ACCEPTED (D82).**
  Split into two reviewed slices, both now accepted:
  - A2A (provider-neutral Chart Review domain + deterministic
    reconciliation core) — **DONE / ACCEPTED (D79).**
    `services/engine/app/chart_review/`: server-owned `ChartReviewContext`
    built only from trusted `app.market_data`/`app.features`/`app.signals`
    objects, enforcing the canonical product symbol/timeframe universe and
    frozen production feature/strategy versions; every image-derived value
    wrapped in `ImageObservation[T]` (`source="IMAGE_EXTRACTION"`/
    `authoritative=False` fixed `Literal`s, `extra=forbid` — pydantic
    rejects `authoritative=True`); strict `extra=forbid` `ChartReading`
    provider-output schema; deterministic, documented precedence-ordered
    reconciliation (`UNREADABLE_CHART` > `MISSING_CONTEXT` >
    `SYMBOL_MISMATCH` > `TIMEFRAME_MISMATCH` > `STALE_CHART` >
    `DATA_CONFLICT` > `MATCH`) with frozen v0.1 rules
    (`STALE_AFTER_BARS=2`, `CURRENT_PRICE_CONFLICT_ATR_MULTIPLIER=1.0`,
    both strict comparisons) and an explicit price-comparison outcome
    (`NOT_APPLICABLE`/`NO_CONFLICT`/`CONFLICT`/`UNAVAILABLE`, surfacing
    `CHART_PRICE_COMPARISON_UNAVAILABLE` rather than a silent unverified
    `MATCH`); the ephemeral `ChartImagePayload` carries raw bytes to the
    provider (envelope always self-derived from its own actual bytes,
    never a caller-supplied mismatch) without those bytes ever entering
    result/provenance/serialization/errors; frozen image validation
    (png/jpeg/webp, 8 MiB limit, SHA-256 digest); narrow self-contained
    claims check (screenshot annotations/indicator labels remain
    non-authoritative, never scanned); sanitized fixed `failure_detail`;
    frozen offline-core policy `MAX_ATTEMPTS=1`/`TIMEOUT_SECONDS=20.0`. No
    Gemini SDK, no live vision call, no public endpoint, no research
    import. 149 offline tests (1419 total in the engine suite). Accepted
    after two external-review hardening rounds — proves the
    provider-neutral domain, privacy boundary, non-authoritative image
    semantics, deterministic reconciliation, and safe failure behavior;
    does **not** prove Gemini Vision correctness, real screenshot
    extraction accuracy, real-provider latency/reliability, public upload
    security, or multi-user isolation — those remain A2B/A3/A7
    responsibilities. See [`docs/A2_CHART_REVIEW.md`](A2_CHART_REVIEW.md).
  - A2B (concrete Gemini multimodal adapter + real vision smoke) —
    **DONE / ACCEPTED (D82).** `services/engine/app/chart_review/gemini*.py`:
    Google Gemini `gemini-3.8-flash` via `google-genai==2.23.0`'s
    Interactions API behind the unchanged A2A core; inline base64 image
    transport only, frozen text-then-image content order,
    `resolution="high"`; sanitized structured-output schema
    (`build_gemini_chart_response_schema()`, D81, stripping
    provider-unsupported `const`/`default`/`pattern` without modifying
    `ChartReading`); base64 image redacted from `repr()` (`_SensitiveBase64`,
    D81) while the transmitted bytes are unchanged; SDK retries
    independently disabled and verified zero; sanitized error mapping;
    same `GEMINI_API_KEY` env-var name as A1B, independent settings/no
    shared code. A2A's frozen `MAX_ATTEMPTS=1`/`TIMEOUT_SECONDS=20.0` not
    revised, even after real-image evidence. 113 offline tests (262
    total). **Accepted (D82)** on one successful real-image run through
    the gated `scripts/smoke_gemini_chart_review.py` against the actual
    Interactions API: `STATUS: AVAILABLE`/`LIVE_SMOKE = PASS`/`PROVIDER:
    GEMINI`/`MODEL: gemini-3.8-flash`/`TOKEN_USAGE: 1774` at `15513.2ms`
    (below the frozen 20s timeout, which was not changed on the strength
    of one sample); `CLASSIFICATION: MISSING_CONTEXT` was expected, not a
    failure, given the smoke's synthetic authoritative context. Two
    earlier real-image probes returned `STATUS: TIMEOUT`, later
    attributed to Google AI Studio Free Tier `RPM`/`RPD` exhaustion (not
    an adapter defect) once a text-only control returned a
    `RateLimitError` and the quota dashboard confirmed the limit —
    production launch must not rely on this Free Tier quota. One
    extraction-quality gap (a visible current-price marker not extracted)
    is recorded as an A2B backlog item for later multi-screenshot UAT, not
    tuned from this single sample. See
    [`docs/A2B_GEMINI_VISION_PROVIDER.md`](A2B_GEMINI_VISION_PROVIDER.md)
    and `docs/DECISIONS.md` D82.
- A3 (Decision-Support API Orchestration) — **ACTIVE.** Must (per D75):
  expose deterministic analysis independently of AI availability;
  gracefully represent AI explanation as temporarily unavailable; never
  expose raw internal `failure_detail`/`ProviderError` to public clients.
  Unlocked by A2's full acceptance (D82). Split into two reviewed slices:
  - A3A (Decision-Support Analysis Orchestration Core) —
    **DONE / ACCEPTED (D85).** `services/engine/app/analysis/`:
    `build_analysis_snapshot()` composes the unmodified
    `calculate_features()` -> `evaluate_signal()` -> optional
    `evaluate_risk()` pipeline into one deterministic
    `DecisionSupportAnalysis` (`decision-support-analysis-v0.1`). No HTTP
    parser, no client-trusted request DTO, no network access, no AI
    provider call anywhere in the package. A frozen `ReferenceQuote`
    (finite/positive price, canonical symbol, exact UTC timestamp) is the
    only optional trusted input beyond the candles; absent it,
    `risk_scenario.status = UNAVAILABLE_NO_REFERENCE_ENTRY` with no
    silent substitution of `candle.close`/a next-bar open/an
    AI-extracted or user-entered price — even a risk-v0.1 filter or a
    signal-level `NO_TRADE` still yields `AVAILABLE` when a quote
    existed, since the risk evaluation itself ran. `AnalysisBuildResult`
    exposes `build_analysis_context()`/`build_chart_review_context()`
    calling A1's/A2's own canonical builders on the same
    candle/features/signal identity. `TechnicalAnalysis.technical_bias`/
    `quality_notes` rename (never recompute)
    `SignalDecision.direction`/`quality_reasons`; no
    confidence/probability-named field anywhere. **Hardened after
    external review (D84):** exact-UTC enforcement on every candle
    timestamp before a snapshot builds; `build_chart_review_context()`'s
    `recent_candles` override removed (only a size-only
    `max_recent_bars` remains); a new
    `EXPLANATION_CONTEXT_UNREPRESENTABLE_RISK_STATE` compatibility guard
    (defense-in-depth, not reachable under current `risk-v0.1`, no
    `app/explanations/` change) refuses to build a misleading A1 context;
    the structural `app.persistence` guard fixed to check full module
    paths. Six stable sanitized error codes, no HTTP status assigned
    (deferred to A3B). 65 offline tests (45 pre-hardening, +20)
    exercising the real engines end-to-end; no live Binance/Gemini
    request, no `GEMINI_API_KEY`/FastAPI/`google-genai`/`app.persistence`
    import anywhere in the package (structurally guarded). No public
    endpoint; `app/main.py` unchanged; no accepted A1/A2 file modified.
    **Accepted (D85)** after the D83 implementation and D84 hardening —
    proves one deterministic decision-support composition, the trust
    boundary, and correct A1/A2 context integration; does **not** prove
    public HTTP security, auth/session behavior, rate limiting, live
    quote freshness policy, or concurrency/load readiness (A3B/A4-A7).
    See [`docs/A3_DECISION_SUPPORT_API.md`](A3_DECISION_SUPPORT_API.md)
    and `docs/DECISIONS.md` D83/D84/D85.
  - A3B (Public FastAPI Boundary + AI/Chart-Review HTTP Orchestration) —
    **ACTIVE.** Unlocked by A3A's full acceptance (D85). Split into
    three slices:
    - A3B1 (Deterministic Analysis HTTP Boundary) —
      **DONE / ACCEPTED (D88).**
      `GET /api/v1/analysis/{symbol}?timeframe=...`
      (`services/engine/app/api/analysis.py`/`analysis_service.py`,
      registered in `app/main.py`; version `0.2.0` -> `0.3.0`). Only
      `symbol`/`timeframe` accepted from the client — no candle/price/
      indicator/technical-score/signal-strength/Technical-Bias/
      risk-entry/version can be submitted and trusted; no separate
      `style` parameter. `AnalysisHttpService` reuses the existing
      `MarketDataService`/`app.api.market_data.get_service` dependency
      (no second Binance provider per layer) with one injectable clock
      dependency (production default `datetime.now(tz=UTC)`) to compute
      a `[reference_time - (ANALYSIS_HISTORY_BARS=140 + margin)*interval,
      reference_time)` window from the reused
      `app.market_data.symbols.TIMEFRAME_SECONDS`, then passes whatever
      closed candles come back straight into the unmodified
      `build_analysis_snapshot(candles, reference_quote=None)`. No live
      quote source exists yet, so `risk_scenario.status` is always
      `UNAVAILABLE_NO_REFERENCE_ENTRY`, with `candle.close` never
      promoted into `reference_entry`. `response_model=
      DecisionSupportAnalysis` (the real accepted model, never a
      lookalike dict); `signal_strength` is never renamed to
      confidence/probability/win_rate. A3A's stable error codes map to
      sanitized HTTP statuses
      (`EMPTY_MARKET_DATA`/`INSUFFICIENT_FEATURE_HISTORY` -> 503,
      `INVALID_MARKET_DATA` -> 502, `MISALIGNED_ANALYSIS_INPUT` -> 500;
      `INVALID_REFERENCE_QUOTE`/
      `EXPLANATION_CONTEXT_UNREPRESENTABLE_RISK_STATE` mapped safely
      though unreachable here), any unexpected exception -> a generic
      sanitized `500` (never `repr()`/traceback/secret). 36 offline
      tests, every one overriding the market-data/clock dependencies —
      no live Binance/Gemini request, no AI provider referenced, no
      persistence, no auth. No accepted A1/A2/A3A/frozen-engine file
      modified. Required a D87 compatibility fix narrowing six historical
      research guards' frozen legacy paths (`app/api` narrowed to exactly
      `__init__.py`/`market_data.py`; `app/main.py` removed entirely) so
      this endpoint could coexist with them, without moving any baseline
      SHA or touching accepted research evidence. **Accepted (D88)**
      after the D86 implementation and D87 fix — proves a working,
      trust-boundary-correct, deterministic public HTTP endpoint with
      zero AI/persistence/auth dependency; does **not** prove live quote
      freshness, AI orchestration, auth, or production readiness
      (A3B2/A3B3/A4-A7). See
      [`docs/A3_DECISION_SUPPORT_API.md`](A3_DECISION_SUPPORT_API.md)
      and `docs/DECISIONS.md` D86/D87/D88.
    - A3B2 (Concrete Authoritative `ReferenceQuote` Integration) —
      **DONE / ACCEPTED (D91).** Implemented on top of the accepted
      A3B1 (D88): new sibling package
      `services/engine/app/reference_quotes/` (never added to the
      frozen legacy `app/market_data/`) fetches Binance Spot
      `GET /api/v3/trades?symbol=<canonical>&limit=1` (no API key,
      reusing `settings.binance_base_url`), strictly parses the latest
      trade price/timestamp into a `QuoteObservation`, and
      `ReferenceQuoteService.fetch_reference_quote()` — which never
      raises — validates freshness (`REFERENCE_QUOTE_MAX_AGE_SECONDS =
      30`, `REFERENCE_QUOTE_MAX_FUTURE_SKEW_SECONDS = 5`, using the
      same injectable clock as A3B1) before building the accepted A3A
      `ReferenceQuote` via `build_reference_quote()`. Any provider/
      freshness failure degrades to `reference_quote=None`, matching
      A3B1's existing `UNAVAILABLE_NO_REFERENCE_ENTRY` behavior exactly
      — Technical Analysis is never affected, and `candle.close` is
      never substituted as `reference_entry`. A valid quote yields
      `risk_scenario.status = AVAILABLE` with `reference_entry` the
      real last-trade price, kept structurally separate from
      `analysis_price` (the closed-candle close). `AnalysisHttpService`
      validates the canonical symbol before any quote network call, so
      an invalid symbol never causes Binance quote traffic. A new
      `get_quote_service` FastAPI dependency (`app/api/analysis.py`)
      mirrors the existing market-data dependency's resource-lifecycle
      pattern; `app/api/market_data.py` is not modified. 59 new offline
      `tests/reference_quotes/` tests plus 12 new `tests/api/` tests (48
      total, 36 pre-existing A3B1 tests unchanged) — every `TestClient`
      test overrides `get_quote_service` by default
      (`StubQuoteService(result=None)`), with a dedicated structural
      test proving the focused suite cannot reach the real Binance base
      URL; concrete provider tests use `httpx.MockTransport` only. No
      live Binance/Gemini request during implementation or testing. See
      [`docs/A3B2_REFERENCE_QUOTE.md`](A3B2_REFERENCE_QUOTE.md) and
      `docs/DECISIONS.md` D89. **External-review hardening (D90):**
      `ReferenceQuoteService.fetch_reference_quote()` now canonicalizes
      the requested symbol via the reused `validate_symbol()` *before*
      calling the provider (an unsupported symbol invokes the provider
      zero times) and requires the returned observation's symbol to
      exactly match, degrading a mismatch to `None` — a wrong-symbol
      provider result can no longer reach A3A and become
      `MISALIGNED_ANALYSIS_INPUT` at the HTTP boundary, proven end-to-end
      with a real `MarketDataService` + real `ReferenceQuoteService`.
      Two provider-layer error messages (invalid price, invalid/
      out-of-range time) no longer interpolate the raw malformed field
      value. 68 `tests/reference_quotes/` tests (was 59, +9) and 49
      `tests/api/` tests (was 48, +1). **Accepted (D91)** after the D89
      implementation and D90 hardening, plus one controlled
      live-provider smoke run at the unchanged final HEAD
      (`252b80779f0fc6ba1fcd7f1be45cd7a45e829e41`): a single real
      `GET /api/v3/trades?symbol=BTCUSDT&limit=1` request returned
      `LIVE_QUOTE_SMOKE = PASS`, and the unmodified `ReferenceQuoteService`
      built the real observation into a valid `ReferenceQuote` — no
      retry, no repository modification, never repeated for this
      closeout. See `docs/DECISIONS.md` D90/D91.
    - A3B3 (AI Explanation + Chart Review HTTP Orchestration) —
      **DONE / ACCEPTED (D93).** Unlocked by
      A3B2's full acceptance (D91). Two new public routes exposing the
      already-accepted A1/A2 services over the same server-owned
      deterministic analysis, with AI/provider/upload failure never
      replacing or mutating the authoritative result; **accepted (D93)**
      after the D92 implementation — no additional live provider smoke
      was necessary, since A1B/A2B/A3B2's concrete providers were
      already separately accepted on controlled real-provider evidence.
      **Accepting A3B3 completes A3B (all three slices accepted) and,
      with A3A already accepted, completes A3 as a whole.** See
      `docs/A3B3_AI_HTTP_ORCHESTRATION.md` and `docs/DECISIONS.md`
      D92/D93.
- **A4 — Full Product Frontend (was Phase 15) — DONE / ACCEPTED**
  (D95 implementation, D96 and D97 external-review hardening,
  **accepted (D98)** on that evidence). Unlocked by A3's full
  acceptance (D93). See `docs/A4_PRODUCT_FRONTEND.md` and
  `docs/DECISIONS.md` D95/D96/D97/D98.
- **A5 — Analysis History / Journal (was Module 7) — DONE / ACCEPTED
  (D102).** Unlocked by A4's full acceptance (D98). A new sibling
  engine package (`services/engine/app/history/`) and migration
  (`0003_a5_history_journal`) — never the frozen Phase 6 `signals`
  schema. D99 implementation, D100/D101 external-review hardening,
  **accepted (D102)** on that evidence. See `docs/A5_HISTORY_JOURNAL.md`
  and `docs/DECISIONS.md` D99/D100/D101/D102.
- **A6 (Daily Market Scanner / Watchlist, was Phase 14) — DONE /
  ACCEPTED (D105).** Unlocked by A5's full acceptance (D102). A
  deterministic, on-demand condition scanner over the fixed four-symbol
  canonical universe at one selected timeframe — deliberately not
  Phase 14's scheduled candle-close concept (no cron/background
  scheduler in v0.1). New sibling engine package
  `services/engine/app/scanner/` (no migration) reuses the accepted
  `AnalysisHttpService`; four frozen v0.1 conditions derived only from
  already-emitted A3A facts; no AI, no `ReferenceQuote`, no
  persistence. D103 implementation, D104 external-review hardening
  (response-contract semantic invariants at both engine and BFF
  boundaries, visible breakout/breakdown state), **accepted (D105)** on
  that evidence. See `docs/A6_DAILY_SCANNER.md` and
  `docs/DECISIONS.md` D103/D104/D105.
- **D106 rebaseline (2026-09-21):** a new supervisor requirement
  (signal accuracy/win-rate statistics, TP/SL outcome statistics, a
  wider timeframe/trading-style/strategy universe, an in-app
  Performance surface) arrived only *after* A6 was accepted (D105).
  **A0–A6 remain untouched and accepted.** The previously planned,
  never-implemented "A7 — Production Hardening" is resequenced intact
  to **A13** — its scope is not deleted, only renumbered. See
  `docs/DECISIONS.md` D106 for the full rebaseline record; historical
  entries above and elsewhere that accurately said "A7 — Production
  Hardening" *before* D106 remain as historical evidence and are not
  rewritten.
- **A7 (Product Contract Rebaseline: Accuracy, Trading Modes & Evidence
  Semantics, was the pre-D106 living-roadmap slot) — DONE / ACCEPTED
  (D108).** Documentation/specification only — see
  `docs/A7_SUPERVISOR_ACCURACY_EXPANSION_SPEC.md` for the full contract,
  `docs/DECISIONS.md` D106 (rebaseline) and D107 (external-review
  hardening: population/coverage, forward-observation dedup/
  idempotency, the `FORWARD_OBSERVED`-is-signal-outcome clarification,
  and the A8 "Expanded-Timeframe" naming correction). Zero executable/
  test/migration/research change throughout. **Accepted (D108)** on the
  D106+D107 evidence — external review PASS, no remaining P0/P1/P2
  blocker, CI run `35560096380` green on both `engine` and `web` for
  the accepted head `6a5fc03a5fd2639a706119b33c5fd94ddee89387`.
- **A8 (Expanded-Timeframe + Trading-Style Engine v2) — DONE / ACCEPTED
  (A8A/A8B/A8C: D111/D113/D116).** Unlocked by A7's full acceptance
  (D108).
  Owns the full `M1`/`M5`/`M15`/`M30`/`H1`/`H4`/`D1` runtime,
  `TradingStyle` as an independent first-class input (every style ×
  every timeframe, no compatibility matrix), removal of the v0.1
  timeframe→style derivation, and versioned horizon/risk adaptation.
  **A8A (D109)** froze the technical design, documentation/architecture
  only — zero executable/test/migration/research change: a new sibling
  package `services/engine/app/trading_modes/`, kept entirely outside
  the historical research guard's frozen legacy production paths (no
  mutation of `app/market_data`/`app/features`/`app/signals`/`app/risk`/
  `app/backtest`); the v2 timeframe→Binance-interval→seconds mapping for
  all seven timeframes; the dynamic
  `required_closed_history_bars(timeframe) = max(140,
  bars_per_24h(timeframe) + 1)` warm-up rule fixing the
  `return_24h_equivalent` readiness gap on shorter timeframes; the
  `features-v0.2`/`trend-baseline-v0.2`/`risk-v0.2`/
  `decision-support-analysis-v0.2` version identities, each required to
  prove field-for-field parity with its v0.1 counterpart on `M15`/`H1`/
  `H4`; the style-independent-from-timeframe `risk-v0.2` holding-horizon
  policy (`SCALPING=3h`/`DAY_TRADE=12h`/`SWING=5d`/`POSITION=30d`,
  `expires_at = analysis_candle.close_time +
  trading_style_horizon_duration`); and the new `GET
  /api/v2/analysis/{symbol}` boundary alongside the untouched v1 route.
  Split into non-overlapping **A8B (Expanded-Timeframe Foundation)** and
  **A8C (Trading-Style Risk + Analysis v2)** implementation slices — A8
  is not `DONE` until both are externally accepted. **D110** hardened
  this design on six external-review findings: A8B's ownership of
  registering `app.trading_modes` in the existing setuptools `packages`
  list (`pyproject.toml` itself unchanged in D110); A8C's reuse of the
  accepted `app.reference_quotes.ReferenceQuoteService` as the sole
  authoritative `risk-v0.2` reference-entry source; the `strategy_version`
  provenance field name frozen (never a new `baseline_strategy_version`);
  mechanical `risk-v0.2` parity tests required for the three original
  canonical pairs; the `trading_style`/`holding_horizon_seconds`/
  `expires_at` v2 fields and their exact second values frozen now rather
  than deferred; and the v2 route frozen as a new sibling module
  registered via `app/main.py`, never touching `app/api/analysis.py` or
  the two historical-guard-frozen `app/api/` files. **Accepted (D111)**
  on the D109+D110 evidence — external review PASS, no remaining
  P0/P1/P2 blocker, CI run `35562890238` green on both `engine` and
  `web` for the accepted head `e61aa38bbcab23bcf8eaf3727ed16a80789b6001`.
  **A8B (Expanded-Timeframe Foundation) was then implemented (D112)**:
  the new `app/trading_modes/` package (`domain.py`/`acquisition.py`/
  `features.py`) — the v2 seven-timeframe/`TradingStyle` domain;
  `TradingModeMarketDataService` reusing `BinanceSpotProvider`/parsing/
  validation unmodified (never using or mutating the frozen
  `MarketDataService`); `features-v0.2` as the single calculation path
  for all seven v2 timeframes, reusing `FeatureRow`/`READINESS_FIELDS`/
  every indicator primitive unmodified, with exact v0.1 parity proven on
  `M15`/`H1`/`H4` (`model_dump()` equality except `feature_version`);
  and one narrow `pyproject.toml` package-list addition
  (`app.trading_modes`) with an offline import regression. Zero diff
  under every frozen legacy production path. **Accepted (D113)** on the
  D112 evidence — external review PASS, no remaining P0/P1/P2 blocker,
  CI run `35566777206` green on both `engine` and `web` for the
  accepted head `f991fdf4a28ef7109f326063e35f35f4dfd515fa`. The
  multi-page review note: A8B's M1 acquisition test proves only that the
  requested window exceeds `BinanceSpotProvider.MAX_PAGE_SIZE` and
  delegates pagination to the accepted provider, sufficient because the
  provider's own regression suite already proves multi-page pagination/
  ordering/dedup/cursor progress/range completion/page limits — no
  additional A8B pagination work was required. **A8C (Trading-Style
  Risk + Analysis v2) was then implemented (D114)**: the
  `trend-baseline-v0.2` compatibility evaluator (`app/trading_modes/signal.py`,
  exact parity with v0.1 on M15/H1/H4, no `TradingStyle` input in scoring);
  `risk-v0.2` (`app/trading_modes/risk.py`), reusing the accepted
  `RISK_V0_1` geometry unretuned, with a new immutable `RiskDecisionV2`
  model (`trading_style`/`holding_horizon_seconds`/`expires_at` replacing
  legacy `style`/`horizon_bars`) and frozen style horizons
  (`SCALPING=10800s`/`DAY_TRADE=43200s`/`SWING=432000s`/
  `POSITION=2592000s`), with mechanical parity against `risk-v0.1` proven
  exactly for the three canonical pairs (BUY/SELL, exact `expires_at`)
  plus all 28 Style×Timeframe combinations proven valid;
  `decision-support-analysis-v0.2` (`app/trading_modes/analysis.py`),
  reusing the accepted `ReferenceQuote`/`RiskScenarioStatus`/
  `MarketOverview`/`TechnicalAnalysis`/`AnalysisVersions` unmodified, with
  top-level `trading_style` always present; the accepted
  `ReferenceQuoteService`/`BinanceReferenceQuoteProvider` reused
  unmodified as the sole authoritative reference-entry source; and the
  new `GET /api/v2/analysis/{symbol}` route
  (`app/api/analysis_v2.py`/`analysis_v2_service.py`, registered only via
  `app/main.py`, never touching the accepted v1 files or the
  historical-guard-frozen `app/api/` files) with no History capture and
  no AI/Gemini integration. The accepted v1 regression set (signals,
  risk, analysis, `/api/v1/analysis`, Scanner, History capture) ran
  unmodified and green. **D115** hardened one external-review finding
  (P1): `STYLE_HORIZON_SECONDS` was a plain mutable `dict`, now a
  read-only `MappingProxyType`-backed `Mapping` with no reachable
  mutable backing dictionary — mirroring the accepted `risk-v0.1`
  `TIMEFRAME_STYLE`/`TIMEFRAME_HORIZON_BARS` precedent — with a
  mutation-proof regression proving item assignment raises `TypeError`
  and the four unchanged values (`SCALPING=10800`/`DAY_TRADE=43200`/
  `SWING=432000`/`POSITION=2592000`) still evaluate correctly; no
  semantic change beyond enforcing the already-accepted frozen contract.
  **Accepted (D116)** on the D114+D115 evidence — final external review
  PASS, P0=0/P1=0/P2=0, no remaining A8C implementation blocker, CI run
  `35572221413` green on both `engine` and `web` for the accepted head
  `93eee7f1f3c8baad3d7f5e1c8b0b33e8d7478022`. **Because A8A/A8B/A8C are
  all `DONE / ACCEPTED`, A8 — Expanded-Timeframe + Trading-Style Engine
  v2 — is complete as a whole and `DONE / ACCEPTED`.** A8 delivered
  seven canonical primary timeframes, independent `TradingStyle`, all 28
  Style×Timeframe configurations, v2 history acquisition,
  `features-v0.2`, the `trend-baseline-v0.2` compatibility evaluator,
  `risk-v0.2`, style-driven absolute holding horizons,
  `decision-support-analysis-v0.2`, `GET /api/v2/analysis/{symbol}`,
  v0.1 compatibility/parity evidence, and preserved legacy/research
  boundaries — it did **not** deliver multiple `StrategyFamily`
  implementations, `AUTO`, historical accuracy/win-rate evaluation v2,
  forward outcome tracking, Performance UI, or production hardening
  (future phases). **A9 (Multi-Strategy Engine + Deterministic Auto
  Router) is now `UNLOCKED / NEXT`** — not yet implemented. See
  `docs/DECISIONS.md` D109/D110/D111/D112/D113/D114/D115/D116,
  `docs/A8_EXPANDED_TIMEFRAME_TRADING_STYLE_DESIGN.md`,
  `docs/A8B_EXPANDED_TIMEFRAME_FOUNDATION.md`,
  `docs/A8C_TRADING_STYLE_RISK_ANALYSIS_V2.md`, and
  `reviews/OPTION_A_A8A_DESIGN_REVIEW_CHECKLIST.md` /
  `reviews/OPTION_A_A8B_REVIEW_CHECKLIST.md` /
  `reviews/OPTION_A_A8C_REVIEW_CHECKLIST.md`.
- **A9 (Multi-Strategy Engine + Deterministic Auto Router) — DONE /
  ACCEPTED (A9A = DONE / ACCEPTED, D119; A9B = DONE / ACCEPTED, D122;
  A9C = DONE / ACCEPTED, D127).** Unlocked by A8's
  full acceptance (D116).
  Owns Trend Following/Mean Reversion/Breakout/News/Systematic Quant and
  deterministic `AUTO` routing. **A9A (D117)** froze the technical
  design, documentation/architecture only — zero executable/test/
  migration/research change: a new sibling package
  `services/engine/app/multi_strategy/`, kept entirely outside A8's own
  frozen v2 contract (no mutation of `GET /api/v2/analysis/{symbol}`,
  `features-v0.2`, `trend-baseline-v0.2`, `risk-v0.2`,
  `decision-support-analysis-v0.2`); the `StrategyFamily` enum
  (`AUTO`/`TREND_FOLLOWING`/`MEAN_REVERSION`/`BREAKOUT`/`NEWS`/
  `SYSTEMATIC_QUANT`), kept strictly separate from `TradingStyle`/
  `Timeframe` (no compatibility matrix, every family valid with every
  Style×Timeframe configuration); `requested_strategy_family`/
  `selected_strategy_family` identity (`selected` never `AUTO`); the
  `trend-following-v0.1`/`mean-reversion-v0.1`/`breakout-v0.1`/
  `news-event-response-v0.1`/`systematic-quant-rules-v0.1`/
  `auto-router-v0.1`/`risk-v0.3`/`decision-support-analysis-v0.3`
  version identities (`feature_version` stays `features-v0.2`); the
  frozen deterministic `MEAN_REVERSION`/`BREAKOUT`/`SYSTEMATIC_QUANT`
  scoring policies and the `TREND_FOLLOWING` compatibility wrapper
  around the accepted `trend-baseline-v0.2`; the Alpha Vantage
  `NEWS_SENTIMENT` provider boundary (25 req/day free-tier quota not
  assumed unlimited, no LLM event invention, provider sentiment never
  the direction authority) with its 6-hour freshness window and
  market-reaction direction policy; the deterministic `AUTO` router
  priority (NEWS → BREAKOUT → TREND_FOLLOWING → MEAN_REVERSION →
  SYSTEMATIC_QUANT); `risk-v0.3` reusing the accepted risk geometry and
  style-horizon mapping unretuned; and the new `GET
  /api/v3/analysis/{symbol}` boundary alongside the untouched v2 route
  — split into non-overlapping **A9B (Multi-Strategy Core + AUTO
  Router)** and **A9C (NEWS + Risk/Analysis v3 Integration)**
  implementation slices, both required for A9 to be `DONE`. **D118**
  hardened six external-review findings on that design (P1×4/P2×2):
  symmetric BREAKOUT confirmation scoring; exact `strategy_score`/
  `max_abs_strategy_score`/`signal_strength` semantics per family
  (NEWS scoreless); NEWS direction now computed from a server-owned
  post-publication `news_reaction_return` anchored to a closed candle
  at/before `published_at`, never raw `return_1`; AUTO frozen to
  select-once/evaluate-once with no fallback on a selected `NO_TRADE`;
  deterministic SHA-256 `event_id`/candidate-selection rules; and
  mechanical policy immutability — still docs/design only. **Accepted
  (D119)** on the D117+D118 evidence — final external review PASS,
  P0=0/P1=0/P2=0, no remaining A9A design blocker, CI run
  `35579943712` green on both `engine` and `web` for the accepted head
  `1209040138471a167827059402bf871a7ef98628`. **A9B (Multi-Strategy
  Core + AUTO Router) implemented (D120)**: the new sibling package
  `app/multi_strategy/`, `StrategyFamily`, the immutable
  `STRATEGY_VERSIONS`/`MAX_ABS_STRATEGY_SCORE` registries,
  `StrategyDecision`, common feature-input discipline, the
  `TREND_FOLLOWING` wrapper (exact parity with the accepted
  `evaluate_signal_v2` proven across ready BUY/SELL/NO_TRADE, non-ready,
  and all seven v2 timeframes), `MEAN_REVERSION` (bull `+5`/bear `-5`),
  the corrected symmetric `BREAKOUT` (bull `+6`/bear `-6`),
  `SYSTEMATIC_QUANT` (bull `+6`/bear `-6`), the provider-neutral
  `NewsRoutingContext`, the deterministic `AUTO` router with
  select-once/no-fallback mechanically proven (a `TREND_FOLLOWING`-
  regime row whose evaluator independently returns `NO_TRADE` still
  routes to `TREND_FOLLOWING`), and mechanical policy immutability
  (frozen configs, both `MappingProxyType` registries, the immutable
  `AUTO_PRIORITY` tuple, every A9B result model) — 154 new offline
  tests passing, the accepted A8/strategy regression (355 tests)
  unaffected, zero diff under every frozen legacy path. **D121 hardened**
  one external-review finding (P2: `README.md` current-state drift —
  still naming the A9A design-freeze prompt as the current task and
  calling A9B `UNLOCKED / NEXT`/not implemented — with zero runtime/
  test/pyproject/research change). **Accepted (D122)** on the
  D120+D121 evidence — final external review PASS, P0=0/P1=0/P2=0, CI
  run `35585064533` (D120) and CI run `35586234913` (D121) both green
  on `engine`/`web` for their respective heads. **A9C (NEWS +
  Risk/Analysis v3 Integration) implemented (D123)**: the provider-
  neutral NEWS domain and deterministic Alpha Vantage `NEWS_SENTIMENT`
  adapter (`app/multi_strategy/news.py`/`news_provider.py`/
  `settings.py` — exact request contract, stable degradation codes,
  deterministic SHA-256 event identity/selection independent of provider
  array order), the pure post-publication `news_reaction_return`
  evaluator (`NEWS` always scoreless, `AUTO` reuse with select-once/
  no-double-fetch), `risk-v0.3` (`app/multi_strategy/risk.py`,
  TREND_FOLLOWING parity against `risk-v0.2` mechanically proven for
  BUY/SELL and all three rejection reasons), and `decision-support-
  analysis-v0.3` (`app/multi_strategy/analysis.py`, no
  `technical_analysis` field, `strategy_analysis` is the v3 surface,
  every top-level identity invariant mechanically enforced) with the
  new `GET /api/v3/analysis/{symbol}` boundary alongside the untouched
  v2 route — 157 new tests passing, the accepted A9B (154 tests) and
  A8/v2 (187 tests) regressions unaffected, full engine suite 2406
  passed/151 skipped, zero diff under every frozen legacy path and the
  accepted A9B core (`__init__.py`/`domain.py`/`models.py`/`errors.py`/
  `strategies.py`/`router.py` all untouched). **D125 performed the
  required controlled live Alpha Vantage `NEWS_SENTIMENT` smoke —
  exactly one real request for `BTCUSDT` against the official endpoint,
  `status = AVAILABLE`, 12 normalized events, every event's
  `fetched_at` equal to the single injected `reference_time` (a live
  validation of the D124 fix) — and it PASSED**
  (`LIVE_ALPHA_VANTAGE_SMOKE = PASSED`; evidence/docs only, zero
  executable/test/config diff). **D126** closed the post-smoke
  documentation-consistency findings (P0=0/P1=0/P2=2) — docs/docstring
  only. **Accepted (D127)** on the D123 → D124 → D125 → D126 lineage:
  final external review **PASS**, **P0=0/P1=0/P2=0**, accepted A9C head
  `e3ad6016722160c0fd526086b83739fb8bf387d7`, with CI run
  `35624057945` green on both `engine` and `web` for that exact SHA as
  the final regression gate. **Accepting A9C completes A9 as a whole —
  `DONE / ACCEPTED`.** That acceptance covers integration,
  determinism, and contract correctness only: it is **not** autonomous-
  trading validation, **not** a profitability claim, and **not** a
  global "VSignal accuracy" claim. See
  `docs/DECISIONS.md` D117/D118/D119/D120/D121/D122/D123/D124/D125/D126/D127,
  `docs/A9_MULTI_STRATEGY_AUTO_ROUTER_DESIGN.md`,
  `docs/A9B_MULTI_STRATEGY_CORE_AUTO_ROUTER.md`,
  `docs/A9C_NEWS_RISK_ANALYSIS_V3.md`, and
  `reviews/OPTION_A_A9C_REVIEW_CHECKLIST.md`. A10 runtime code does not
  exist yet.
- **A10 (Historical Signal Evaluation v2) — `COMPLETE / ACCEPTED` (D167)**
  (unlocked by A9's full acceptance, D127; the production replay closed in
  D166 and the external A10B6 review accepted it in D167 — historical
  simulated evidence quality and claim discipline only, never
  profitability or forward-observed performance). **A10A = `DONE / ACCEPTED`** (design
  D129, external-review hardened D130 and D131, accepted D132 — a
  **design** acceptance only). **A10B = `ACTIVE / IMPLEMENTATION`**:
  **A10B1 = `DONE / ACCEPTED`** (D133 implementation, D134
  external-review hardening, accepted D135). **A10B2 = `ACTIVE /
  IMPLEMENTATION`**: **A10B2A (D137)** implemented the pure, offline
  dataset core for `historical-dataset-v0.1` — the frozen universe, the
  bounded-memory streaming scanner, gap/segment detection, the manifest
  and the deterministic canonical hash — and **D138** external-review hardening then closed both P1 findings (P0=0/P1=2/P2=0) — a required `dataset_hash`, an unparameterized frozen production finalizer, full relational scan/manifest reconciliation, and a pass 2 that re-validates every candle and matches the pass-1 segment/gap topology, via a single shared topology tracker and without buffering (272 focused tests, full engine 2681 passed/151 skipped); **D139** then closed the remaining manifest trust-boundary findings (P0=0/P1=2/P2=0): `HistoricalDatasetManifest` is now itself the production boundary (frozen window/provider/28 canonical series, all non-empty, metadata re-validated) and is bound to a seal minted only by a successful pass-2 hasher run, synthetic artifacts moved to a distinct `SyntheticDatasetManifest`, and segment spans and gap positions/counts are now exact rather than merely reconciling (320 focused tests, full engine 2729 passed/151 skipped)**. **Accepted (D140)** — final external review PASS, **P0=0/P1=0/P2=0**, with D139 CI `35715529229` green on `engine`/`web` for the exact accepted SHA `8d3eaf940818e9a0c4eaa25b9a253b8c837a1b50` as the acceptance gate. **A10B2A = `DONE / ACCEPTED`** — an acceptance of the pure dataset protocol and core only.
  **A10B2B = `DONE / ACCEPTED`** — A10B2B1 accepted D147, A10B2B2A
  accepted D150, and **A10B2B2B (D151) materialized the real dataset**,
  **accepted D155** on a final external review PASS (P0=0/P1=0/P2=0),
  which completes **A10B2 = `DONE / ACCEPTED`**. The production dataset
  `historical-dataset-v0.1` exists — 28/28 canonical series, **8,342,336
  candles**, hash
  `ff6c2b59af56f795953eeaf245a0f93dcdf8a6734e8fc9354163a2cb11706df7` —
  accepted as **dataset identity only, never performance**. **The next
  A10B implementation slice — historical replay over the accepted dataset,
  including the replay timeline and the opportunity population/identity —
  is `UNLOCKED / NEXT` and has not started. A10 overall is not complete,
  no replay has run, and no historical performance result has been
  generated.** Owns a separately-versioned
  historical TP/SL evaluation protocol for `HISTORICAL_SIMULATED` only,
  without touching the protected R2C/Phase 12B/2025/2026 research
  boundaries — unlocking A10 does **not** authorize opening any protected
  research artifact, and no file under `services/engine/research/` was
  read to produce the design. **A10A (D129)** freezes the
  `historical-evaluation-v0.2` / `historical-dataset-v0.1` /
  `historical-outcome-policy-v0.2` identities, the causal no-lookahead
  replay timeline, the opportunity population and deterministic
  opportunity identity, the frozen `2022-01-01Z..2025-01-01Z` Binance
  dataset window (ending strictly before the protected 2025 material and
  clear of the 2026 holdout), reuse of the accepted Phase 7
  `NEXT_BAR_OPEN` entry policy and `resolve_target()` barrier machinery
  with two explicitly documented divergences (a first-class `AMBIGUOUS`
  state instead of Phase 7's SL-first collapse, and a seven-timeframe
  lower-timeframe preference map), the exact `TP-vs-SL` denominator,
  zero-denominator `null` rule and mandatory sample-size pairing, the
  required breakdowns preserving both requested and selected `AUTO`
  identity, AUTO select-once/no-fallback replay semantics, and an honest
  **NEWS `UNSUPPORTED`** historical disposition with an explicitly
  labeled `AUTO_NEWS_UNAVAILABLE` population. **D130** then closed the external-review findings
  (P0=0/P1=4/P2=3): it split the causal model into a
  `HistoricalDecisionSnapshot` (Stage A) and a `HistoricalOutcomeSetup`
  (Stage B, where `NEXT_BAR_OPEN` and `risk-v0.3` live), fixed the
  outcome-eligibility/reconciliation contradiction, added the
  date/time-window breakdown plus a retained `HistoricalObservation`
  stream, **replaced the incorrect "structurally unresolvable"
  classification of `SCALPING` on `H4`/`D1` with a lower-timeframe
  partial-horizon rule**, reordered the lower-timeframe map finest-first,
  froze manual-NEWS population semantics, split a deterministic
  `ReportCore` from a non-authoritative envelope, and froze D129's open
  questions as decisions (uniform window kept, `AMBIGUOUS` accepted,
  signal-strength bins out of scope). **D131** then closed the final findings: F-1 is resolved by
  A10 owning its own seven-timeframe resolver (Phase 7 stays
  byte-identical because `app/backtest` is a guard-frozen legacy path),
  partial-horizon evidence validation is separated from full-base-candle
  escalation, the population denominators are split into a
  pre-opportunity tier and a decision-opportunity tier, and an evaluated
  `RISK_REJECTED` is distinguished from risk-unavailable. No open design
  items remain. **D132 accepted A10A** after reconciling six stale
  D129-era statements in the review checklist — final review PASS,
  P0=0/P1=0/P2=0, with no runtime design change.
  Documentation/design only:
  zero runtime, test, dataset, provider, or deployment change. See
  `docs/DECISIONS.md` D129/D130/D131/D132,
  `docs/A10_HISTORICAL_SIGNAL_EVALUATION_V2_DESIGN.md`, and
  `reviews/OPTION_A_A10A_DESIGN_REVIEW_CHECKLIST.md`.
- **A11 (Forward Signal Lifecycle & Outcome Tracking) — ACTIVE / NOT
  COMPLETE.** Owns immutable forward-signal identity and target-level
  (`TP1`/`TP2`/`TP3`) outcome tracking. **A11A = `COMPLETE / ACCEPTED`**
  (D168, design and contract only); **A11B = `COMPLETE / ACCEPTED`** (D169
  implementation, D170 and D171 hardening, D172 external acceptance) — the
  identity and persistence core, `app/forward_tracking/` plus migration
  `0006_a11b_forward_tracking` and three source-of-truth stores. **A11C =
  `COMPLETE / ACCEPTED`** (D179; D173 implementation, hardened through
  D174/D175/D176/D177/D178) — the pure resolver, the frozen lifecycle graph and
  `forward-session-policy-v0.1`, requiring no migration. **A11D =
  `COMPLETE / ACCEPTED`** (D187 final external acceptance; D181
  implementation, hardened in D182/D183/D184, corrected in D186) —
  runtime capture, provider-backed acquisition and callable ingestion, no
  new provider and no migration.
  **A11E = `COMPLETE / ACCEPTED`** (D197 owner acceptance; D188, hardened in D189-D193; Run #2 in D194) — the bounded
  controlled-forward-smoke operator, with a real resolved forward outcome
  obtained in Run #2 and crypto v3 still unobserved; no analytics, metric, UI, public API,
  scheduler or worker exists for A11.
- **A12 (Performance Analytics + Product UI) — DESIGN / UNLOCKED.** Unlocked
  for **design only** by D197; `docs/A12_PERFORMANCE_ANALYTICS_DESIGN.md` is
  the A12A deliverable; its first draft (D197) returned CHANGES REQUIRED and
  **D198 applied all five P1 findings, the P2 and the eight decided
  questions**, so it is now `DESIGN / FINAL REVIEW PENDING` after **D199** added the
  exposure boundary: the aggregate API may be **implemented** in A12B but
  **public exposure is not authorized** — forward and historical analytics
  stay default-off and fail closed in any publicly reachable deployment,
  enforced by route mounting rather than UI hiding, with a disclosure floor
  so small slices cannot become a per-signal channel. A13 owns the
  authentication and publication policy. Owns the `TP-vs-SL` analytics
  API and the in-app Performance page.
  **A12F — the interactive showcase — is `IMPLEMENTED / INDEPENDENT
  REVIEW PENDING` (D209)**: A12E's inert controls now work and change
  the interface only. The page already read its selections from the
  query string, so removing `disabled` makes the existing `GET` form
  carry them -- selections are shareable and survive a refresh, forward
  drops the breakdown control it has no disclosable dimension for, no
  row or figure is invented, and the showcase branch still returns
  before either evidence loader is reached. The same spy that proved
  zero server-side calls reads zero after every interaction.
  **A12E — the public UI showcase — is `IMPLEMENTED / INDEPENDENT
  REVIEW PENDING` (D207, corrected at D208)**: a presentation slice giving `/performance` a
  third, environment-decided state in which it renders the accepted
  layout with **every value absent and nothing fetched**, so the
  finished interface can be shown publicly without exposing analytics.
  Both flags set is refused rather than resolved — from the raw values,
  so a tripped dotenv guard cannot resolve the ambiguity into serving
  the preview (D208) — both analytics gates stay default-off, and the
  public site shows nothing until an operator sets
  `VSIGNAL_PERFORMANCE_SHOWCASE=true`. D208 also replaced two
  assertions that proved nothing: a request-counting spy with a
  positive control now establishes the zero server-side calls, and a
  separate build with showcase on and authorized off establishes the
  sidebar entry on the deployment's own terms.
  **A12D — integration, hardening and closeout — is `IMPLEMENTED /
  INDEPENDENT ACCEPTANCE PENDING` (D205)**: no feature, but proof
  against real artifacts rather than fixtures — the authentic sealed
  A10B5 report through the mounted router with both digests recomputed
  from its bytes and a same-length tampered byte taking the surface
  down, real persisted A11 facts through the whole forward path in a
  disposable PostgreSQL, backend↔frontend contract parity over 26 real
  published rows, and the publication boundary checked from the
  browser's side. It found and fixed one §13.1 gap (a breakdown row may combine
  timeframes and must not be read as representative of each one;
  **corrected at D206** after independent review found the first wording
  over-generalised — it claimed every such slice pools all seven and is
  dominated by the finest, which is false for the instruments whose
  accepted cells are a single timeframe, and implied the timeframe
  breakdown filters the selected row, which it never does)
  and recorded one deliberate deviation (*empty* and *insufficient*
  share a presentation, because the backend refuses both identically and
  must). Deliverables: `docs/A12D_EVIDENCE_REPORT.md` and
  `reviews/OPTION_A_A12_FINAL_REVIEW_CHECKLIST.md`. **A12 is not marked
  accepted by its author**, and both gates remain default-off.
  **A12B — the gated analytics backend — is merged** (PR #25, merge
  commit `76bb5ecabea51571cef20718ccba6b77957ca887`, post-merge CI
  success): two read-only endpoints registered only when
  `VSIGNAL_FORWARD_ANALYTICS_EXPOSED` is set at process start, the
  sealed-report dual-hash verification, replay-based forward target
  states and the disclosure floor.
  **A12C — the Performance page — is merged** (PR #26, merge commit
  `3071504e83d42632fff707071cba8a63c53e317e`, post-merge Vercel web and
  engine success; D200, remediated in D201): one `/performance` page and one navigation entry on
  the existing shell and primitives, rendered **server-side with no
  public analytics proxy route**, behind a second default-off web gate
  (`VSIGNAL_PERFORMANCE_UI_ENABLED`) whose off
  state is a framework 404. **Remediated at D201, D202, D203 and D204** after independent
  review returned CHANGES REQUIRED: a double-counted forward pending
  figure, a false claim that reading `process.env` kept a `.env` file
  from enabling the surface (Next loads `.env*` into `process.env`,
  proved against its own loader — activation now also requires that no
  `.env*` file declares the variable, and any failure to establish that
  refuses), historical warnings that borrowed attribution from other
  breakdown rows, and a missing accessibility pass (axe-core over six
  states, zero WCAG 2.1 A/AA violations, no rule disabled; it surfaced a
  pre-existing app-shell contrast defect, fixed). **D202** then closed a
  CI-only layout defect the local run had missed: at 1024px the
  breakdown table's layout overflow escaped its own scroll container and
  widened the document by 155px on Linux Chromium; `contain: paint` on
  the two A12C table wrappers contains it with no assertion weakened, no
  column removed and no content clipped, and the same latent condition
  in the accepted Scanner and History tables is recorded as a finding.
  **The open limitation
  is reachability, not provenance:** an operator exporting the variable
  in a publicly reachable deployment still enables the surface, which no
  in-application check can prevent — it stays an operator and A13
  responsibility. **D203** rebuilt the presentation to the owner's
  approved layout reference (segmented evidence switch, compact filter
  bar, four headline cards, responsive Breakdown / Outcome Distribution
  columns) while declining the parts of it the backend cannot support —
  no narrowing filter bar, no TP-vs-SL multiple and no share chart,
  because a share is a rate the engine never published. **D204** fixed
  the segmented switch's intrinsic width floor, which overflowed the
  document at 390px on CI's Linux metrics, and renamed the selectors
  while keeping the exact published key as the submitted value. Historical and forward evidence stay
  structurally separate, suppressed rates render as words and counts
  rather than `0%`, forward narrowing filters are absent rather than
  broken, and no win rate, accuracy, profitability or predictive claim
  appears. **Public exposure remains unauthorized and no deployment is
  enabled by it**; metric publication still awaits A13's access and
  publication decision.
- **A13 (Production Hardening & Operational Runtime, carries the
  complete original pre-D106 "A7 — Production Hardening" scope, was
  Phase 17) — LOCKED / FUTURE**, pending A7–A12. Must (per D75): define
  provider availability/latency SLOs; add monitoring/metrics; evaluate
  circuit-breaker behavior; evaluate provider/model fallback and stable
  Gemini fallback candidates; perform concurrency/load/quota tests
  before public launch; and (per A6/D106) design real authentication/
  session identity, tenant isolation, personalized watchlists,
  background scheduled scanning, notification delivery, scanner/outcome
  operational persistence, and production caching/rate limiting. Not
  yet implemented.
- **A14 (Supervisor UAT / Final Product Acceptance) — LOCKED /
  FUTURE.** End-to-end supervisor acceptance and release-readiness
  decision only — not another feature-development bucket.
- Phase 13 (Probability Calibration) — **LOCKED / FUTURE** — no accepted
  predictive probability model exists to calibrate.
