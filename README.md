# VSignal

VSignal is a research-first trading-signal platform.

The project is intentionally built in phases. The first objective is not to produce a flashy AI trading UI; it is to create a reproducible market-data, signal, risk, outcome-tracking, and backtesting foundation before predictive ML or LLM features are introduced.

## Source of truth

Read first:

- `docs/RESEARCH_AND_SYSTEM_SPEC.md`

The current implementation task is:

- `prompts/PHASE_1_CLAUDE_PROMPT.md`

## Current phase

**A2B — Gemini Chart Vision Provider Adapter: REVIEW_PENDING** (concrete `ChartVisionProvider` for Google Gemini under `services/engine/app/chart_review/gemini*.py`, behind the accepted, unchanged A2A core; no live Gemini call made yet, no public upload endpoint; see [`CURRENT_PHASE.md`](CURRENT_PHASE.md), [`docs/RESEARCH_DECISION_CHECKPOINT.md`](docs/RESEARCH_DECISION_CHECKPOINT.md), and [`docs/A2B_GEMINI_VISION_PROVIDER.md`](docs/A2B_GEMINI_VISION_PROVIDER.md)). Following the externally accepted Research Decision Checkpoint, VSignal's product direction pivots to **Option A — AI-assisted decision support** (Secondary: Option C — pause predictive research), repositioning VSignal as a transparent decision-support tool rather than a validated autonomous predictor. **A0 (`decision-support-v0.1`) is DONE / ACCEPTED**, including a contract-hardening pass (client-input trust boundary, explicit risk-entry sourcing, split numeric grounding, UX copy consistency). **A1 (Structured AI Explanation — A1A + A1B) is DONE / ACCEPTED** — A1A's internal, server-owned explanation core (D70 external-review hardening, D74 timeout-policy hardening) and A1B's concrete Gemini provider adapter (D72 SDK-retry/error-surface hardening, D73 numeric-rendering prompt hardening), accepted on real-provider integration/graceful-failure evidence, **not** a Gemini availability SLA (D75). **A2A — Provider-Neutral Chart Review Core is DONE / ACCEPTED** (D79) after two external-review hardening rounds (D77, D78), on provider-neutral domain/privacy-boundary/reconciliation evidence — explicitly **not** Gemini Vision correctness or real-provider evidence, which is exactly what **A2B** now implements: a concrete Gemini multimodal adapter, offline-implemented and offline-tested only, no live call made — still no public endpoint. All prior research remains accepted and unchanged: Phases 1–8, Research Interlude R1, Phase 11, Phase 12A, Phase 12R, R2A, and R2B accepted. **Phase 12B is locked / do not run. R2C is locked / do not run — the preregistered R2B gate failed, so R2C is not next. 2025 predictive-model performance is unconsumed; the 2026 external holdout remains untouched.**

**Phase 8 — Baseline Evaluation** (see [`docs/BASELINE_EVALUATION.md`](docs/BASELINE_EVALUATION.md)) measured the frozen deterministic baseline (`trend-baseline-v0.1` under `backtest-v0.1`) honestly over the real Binance history. The externally-approved, segmented **`baseline-eval-v0.2`** protocol **completed**: `186158` accepted signals; BASE-cost net expectancy ≈ **−0.27 R** for every TP policy. **Research disposition: `NOT_SUPPORTED`** — a valid negative outcome, externally reviewed and accepted. The deterministic baseline is **not deleted**; it remains the frozen benchmark predictive ML must beat. Evidence: `services/engine/research/phase8/results/baseline-eval-v0.2/`.

**Research Interlude R1 — Baseline Diagnosis** (`baseline-diagnosis-v0.1`, accepted) asked why the baseline's small pre-cost edge disappears after modeled costs. Cost drag is large relative to R and concentrated in the smallest risk-distance bins; M15 contributes ≈76% of signals at the smallest median R; score monotonicity is **MIXED**. Three rule-redesign candidates each improved discovery net expectancy but stayed negative, improving 0/4 calendar years — all **SECONDARY**. External review decision: **`ABANDON_RULE_BASELINE_REDESIGN_AND_PROCEED_TO_ML_RESEARCH`**. Evidence: `services/engine/research/baseline_diagnosis/results/`.

**Phase 11 — ML Dataset Pipeline** (`ml-dataset-v0.1`, accepted) builds a leakage-resistant meta-labeling dataset: given an accepted `trend-baseline-v0.1` candidate + `risk-v0.1` plan at closed candle `t`, predict whether TP1 is reached before SL within the frozen horizon. It reuses the accepted Phase 3→4→5→7 pipeline and Phase 8's segmented snapshots (every TP1/TP2/TP3 outcome taken verbatim from the accepted `BacktestTrade` — no second barrier resolver); 26 frozen causal feature columns + 3 categorical context fields; `identity`/`features`/`label`/`audit` kept explicitly separate; chronological, purged walk-forward splits; no preprocessing. A frozen 2026-01-01..2026-09-01 holdout is reserved and never accessed. Evidence: `services/engine/research/ml_dataset/results/`.

**Phase 12A — Predictive Model Development** (`ml-model-development-v0.1`, accepted) trains/selects a Logistic Regression and an XGBoost filter on the WF1/WF2 development folds only — frozen hyperparameter grids, frozen threshold grid (`>=0.10..0.30`), fresh per-fold preprocessing (TRAIN-only fit), and economics reusing the accepted Phase 7 `execute()` directly. Preferred: **`LOGISTIC_REGRESSION` / `LR_C_10` / threshold `0.20`** — it improves net expectancy over the unfiltered baseline in both folds but stays net-negative. Development gate: **`NOT_SUPPORTED_FOR_INTERNAL_TEST`** — a valid negative result, externally reviewed and accepted. Leakage audit 23/23 PASS; reproducible on a real second run. 2025 model performance is **unconsumed** (the frozen dataset file may be parsed only for integrity/fold filtering) and the 2026 external holdout remains **untouched**. No production inference code. See `docs/ML_MODEL_DEVELOPMENT_PROTOCOL.md` / `docs/ML_MODEL_DEVELOPMENT_RESULTS.md`. Evidence: `services/engine/research/ml_model/results/`.

**Phase 12R — Cost-Aware Economic Target** (`ml-economic-target-v0.1`, accepted) is a separately-versioned target redesign reusing the same WF1/WF2 development data and 26+3 model input as Phase 12A: instead of a binary TP1-success label, it trains a Ridge Regression and an XGBoost Regression directly on realized TP1 BASE net R (verbatim from `row.audit["tp1_net_r_base"]`), with frozen `TOP_05`/`TOP_10`/`TOP_20`/`TOP_30` retention policies whose cutoffs are fit from TRAIN predictions only. Preferred: **`RIDGE_REGRESSION` / `RIDGE_A_0_1` / `TOP_20`** — both winners show real positive Spearman rank correlation with realized net R in both folds, and the retained subset beats the unfiltered baseline, but BASE net expectancy and profit factor stay negative/below 1 in both folds. XGBoost Regression beats the naive mean comparator's MAE in both folds; Ridge beats it in WF1 but is slightly worse than naive in WF2. Development gate: **`NOT_SUPPORTED_FOR_INTERNAL_TEST`** — a second, consistent valid negative result, externally reviewed and accepted. Leakage audit: 28 PASS, 1 `NOT_APPLICABLE` (no-calibration), 0 FAIL, 0 critical FAIL; reproducible on a real second run. 2025 model performance is **unconsumed** (the frozen dataset file may be parsed only for integrity/fold filtering) and the 2026 external holdout remains **untouched**; per the Phase 12R stop rule this phase halted here rather than reading 2025 after a negative gate. No production inference code. See `docs/ML_ECONOMIC_TARGET_RESEARCH.md`. Evidence: `services/engine/research/ml_economic_target/results/`.

**R2A — Independent Full-Market Direction Dataset** (`r2-full-market-dataset-v0.1`, accepted) builds and freezes a new candidate universe testing whether the ML studies were constrained by `trend-baseline-v0.1`'s own (economically unsupported) candidate selection: every closed, feature-ready candle in the approved 2022–2024 window is a prediction opportunity — `research/r2_dataset/collector.py` never imports or calls `evaluate_signal()`/`evaluate_risk()`. New independent model input (23 causal market-state features + symbol/timeframe, excluding `side`/`raw_score`/`technical_score`/`signal_strength`) and a new first-touch direction label (next-bar-open reference, symmetric ±1.0 `ATR14(t)` barriers, `BUY`/`SELL`/`NO_TRADE`, unresolved same-bar ambiguity → `UNAVAILABLE` — never a guessed direction, diverging deliberately from Phase 7's SL-first fallback). Accepted real build: `549840` candidate opportunities, `545937` label-available (BUY `259532` / SELL `267327` / NO_TRADE `19078`), `3903` unavailable (`216` boundary-unavailable). Leakage audit 30/30 PASS; reproducible on a real second build with source-symbol order reversed. 2025/2026 untouched. **Hardened and accepted:** an earlier build (`vsignal-r2-dataset-v1:38cd94a2...`) read the next-bar entry candle before the 2025 boundary check, so a boundary-unavailable row's audit could contain a value derived from a 2025 candle — that hash was **never accepted**; fixed, and the accepted, frozen dataset is `vsignal-r2-dataset-v1:4916fa68a3d1249b29ab9f5838c83b8e4969837950a6503c618b4d74f8d75c3c` (see `docs/DECISIONS.md` D62). **R2A trains no model.** See `docs/R2_CANDIDATE_UNIVERSE_SPEC.md`. Evidence: `services/engine/research/r2_dataset/results/`.

**R2B — Full-Market Predictive Model Development** (`r2-multiclass-model-v0.1`) trains a multinomial Logistic Regression and an XGBoost multiclass model over the accepted, frozen R2A dataset's WF1/WF2 development folds only — the identical 23 causal features + symbol/timeframe input, `class_weight=None`, no resampling, TRAIN-only preprocessing. Preferred: **`XGBOOST_MULTICLASS` / `R2_XGB_D3_LR005` / `TOP_10`** (a frozen, abstaining directional-margin retention policy — never trading P&L) — directional hit rate `50.51%` (WF1) / `51.38%` (WF2), but WF1's Wilson 95% lower bound (`49.78%`) does not clear 50%. Development gate: A✓ B✓ **C✗** D✓ E✓ F✓ → **`NOT_SUPPORTED_FOR_ECONOMIC_RESEARCH`** — the apparent edge is not statistically distinguishable from chance at the frozen confidence level. `NO_TRADE` recall is 0 in every configuration, reported honestly. Predicted-side concentration diagnostic (`by_predicted_side`, `>70%` warning threshold): WF1 BUY≈37.73%/SELL≈62.27%, WF2 BUY≈37.26%/SELL≈62.74% — no warning in either fold. No profitability claim, no economic strategy optimized, no probability calibration. Leakage audit 35/35 PASS; reproducible on a real second run. 2025/2026 untouched. Per the stop rule, R2B halts here, its `NOT_SUPPORTED_FOR_ECONOMIC_RESEARCH` result is accepted, and **R2C is locked / do not run**. See `docs/R2_PREDICTIVE_MODEL_DEVELOPMENT.md`. Evidence: `services/engine/research/r2_model/results/`.

**Research Decision Checkpoint** (`docs/RESEARCH_DECISION_CHECKPOINT.md`, externally accepted) synthesizes Phase 8/R1/12A/12R/R2A/R2B into a decision matrix: **Primary — Option A**, pivot toward AI-assisted decision support; **Secondary — Option C**, pause predictive research; **Option B** (a genuinely new, preregistered predictive hypothesis) remains available only under separate external review.

**A0 — Decision-Support Product Specification** (`decision-support-v0.1`, documentation only, **DONE / ACCEPTED**) repositions VSignal as an **AI-assisted trading decision-support system** rather than a validated autonomous predictor. Freezes product positioning and terminology (`Technical Bias` instead of "signal"/"prediction"; `Signal Strength` never relabeled "confidence"), a five-layer information model (observed data / deterministic technical analysis / user-defined scenario / LLM explanation / unvalidated directional research — the last never exposed as a product feature), module specs for Market Overview, Technical Analysis, Risk Planner, AI Explanation, Chart Review, Scanner, and History/Journal, a structured AI Explanation contract with strict numeric immutability and graceful fallback, a Chart Review reconciliation contract, provider abstraction (`ExplanationProvider`/`ChartVisionProvider`, no vendor integrated), an API boundary proposal, Indonesian disclosure copy, allowed product KPIs (no profitability/win-rate/prediction-accuracy), and the **A0–A7** roadmap (old Phase 9 → A1, Phase 10 → A2, Phase 15 → A4, Phase 14 → A6, Phase 17 → A7). Hardened after external review: client-supplied JSON can never become authoritative, the system Risk Scenario requires an explicit authoritative reference entry (never a silent substitution), A1's numeric grounding is kept strict and distinct from A2's labeled non-authoritative image numbers, and the UX "jaminan/pasti" rule bars only affirmative/promotional use. See `docs/PRODUCT_DECISION_SUPPORT_SPEC.md`, `docs/PRODUCT_ARCHITECTURE.md`, `docs/AI_EXPLANATION_CONTRACT.md`, `docs/PRODUCT_UX_CONTENT_GUIDE.md`.

**A1A — Structured AI Explanation Core** (`services/engine/app/explanations/`, **DONE / ACCEPTED**) implements the provider-neutral explanation domain/service that makes A0's guarantees executable: a server-owned `AnalysisContext` (never client-authored) built from the frozen `features-v0.1`/`trend-baseline-v0.1`/`risk-v0.1` outputs, with exact-UTC timestamp enforcement and full risk-identity/candidate-direction/version alignment; an explicit, deterministically-ordered fact catalog (no research metrics, no future/backtest data); a deterministic `ExplanationProviderRequest`; a strict `extra=forbid` raw output schema requiring at least one fact reference per evidence item and a non-empty `contradicting_evidence`; fact-reference and numeric grounding checks (identifiers like `EMA20`/`M15`/`risk-v0.1` never treated as numeric claims, scientific notation like `1e-5` grounded not ignored, unsupported percent conversion rejected); a deterministic, negation-aware unsupported-claim policy; deterministic provenance (incl. `market_data_provider`) preserved on every outcome; and a bounded, fail-fast-validated timeout/retry service (`MAX_ATTEMPTS=2`, `TIMEOUT_SECONDS=15.0`, raised from `10.0` after a controlled A1B live-latency diagnostic, D74) producing `AVAILABLE`/`UNAVAILABLE`/`TIMEOUT`/`INVALID_RESPONSE`/`GROUNDING_FAILURE`/`PROVIDER_ERROR` — an unexpected ordinary provider exception safely becomes `PROVIDER_ERROR`, never an escaped exception. 96 tests, fully offline. See `docs/A1_STRUCTURED_AI_EXPLANATION.md`.

**A1B — Gemini Explanation Provider Adapter** (`services/engine/app/explanations/gemini*.py`, **DONE / ACCEPTED**, D75) integrates the first concrete `ExplanationProvider` — Google Gemini `gemini-3.8-flash` via `google-genai==2.23.0`'s Interactions API (`client.aio.interactions.create`) — behind the unchanged A1A core. Every call is stateless (`store=false`, no `previous_interaction_id`, no `background`); no external tools/grounding (no Search/URL Context/Code Execution/function calling) — VSignal's own backend market data remains the sole authoritative source; native structured JSON output via `ProviderExplanationOutput.model_json_schema()`, still fully validated by A1A afterward; SDK-level retries disabled and verified `max_retries==0` against the real pinned SDK (A1A remains the single retry owner, D72); sanitized error handling against the real translated `compat_errors` exception surface (408/429/5xx retryable, 400/401/403/404/409/422 non-retryable, no raw body/secret ever in a failure message); a numeric-rendering prompt hardening pass (D73) so Gemini's prose complies with A1A's strict numeric-grounding contract; `GEMINI_API_KEY` resolved via `pydantic.SecretStr`, never logged or exposed. 69 new tests (165 total in `tests/explanations/`), fully offline via both fake-client doubles and a real SDK client against a mock transport — no key, no network call in CI; a gated, opt-in live-smoke script reports `LIVE_SMOKE = NOT_RUN_NO_KEY` when no key is configured, never fabricating one. **Accepted (D75)** on real-provider evidence — a controlled real Gemini request reached `AVAILABLE` end-to-end (`10947.2ms`, `token_usage=2434`), and observed failures (`TIMEOUT`, a Gemini `500` high-demand error) were surfaced safely; this acceptance covers integration correctness and graceful-failure behavior, explicitly **not** a Gemini availability SLA. No public endpoint, no frontend, no DB migration, no auth. See `docs/A1B_GEMINI_PROVIDER.md`.

**A2A — Provider-Neutral Chart Review Core** (`services/engine/app/chart_review/`, **DONE / ACCEPTED**, D79) implements the first slice of A2 — AI Chart Review — behind the accepted A0/A1 core, reopening the old deferred Chart Vision phase under the "AI Chart Review" positioning (never "AI Prediction"/"AI Confidence"/"Guaranteed Signal"). A server-owned `ChartReviewContext` is built only from trusted `app.market_data`/`app.features`/`app.signals` objects, enforcing the canonical product symbol/timeframe universe and frozen `FEATURE_VERSION`/`STRATEGY_VERSION`, with the same alignment/UTC discipline as A1A's `AnalysisContext`. Every image-derived value is wrapped in a generic `ImageObservation[T]` whose `source="IMAGE_EXTRACTION"`/`authoritative=False` are fixed `Literal`s (`extra=forbid`) — pydantic mechanically rejects any attempt to set `authoritative=True`, so a chart screenshot can never overwrite authoritative backend market data. The strict `extra=forbid` `ChartReading` provider-output schema never decides final reconciliation status. Deterministic, precedence-ordered reconciliation (`UNREADABLE_CHART` > `MISSING_CONTEXT` > `SYMBOL_MISMATCH` > `TIMEFRAME_MISMATCH` > `STALE_CHART` > `DATA_CONFLICT` > `MATCH`) freezes previously-undetermined numeric thresholds as explicit v0.1 rules (`STALE_AFTER_BARS=2`, `CURRENT_PRICE_CONFLICT_ATR_MULTIPLIER=1.0`, both strict) with an explicit `NOT_APPLICABLE`/`NO_CONFLICT`/`CONFLICT`/`UNAVAILABLE` current-price outcome, surfacing `CHART_PRICE_COMPARISON_UNAVAILABLE` rather than a silent unverified `MATCH`. The ephemeral `ChartImagePayload` carries raw bytes to a provider without those bytes ever entering result/provenance — its `envelope` is always self-derived from its own actual bytes and cannot accept a caller-supplied mismatch. Frozen image validation (`image/png`/`image/jpeg`/`image/webp`, `MAX_CHART_IMAGE_BYTES=8 MiB`, SHA-256 digest) and a narrow, self-contained prohibited-claims check (screenshot annotations/indicator labels remain non-authoritative, never scanned). Frozen offline-core policy `MAX_ATTEMPTS=1`/`TIMEOUT_SECONDS=20.0`, revised only on real vision-latency evidence from A2B. No Gemini SDK, no live vision call, no public upload endpoint, no research import. 149 tests, fully offline. **Accepted (D79)** after two external-review hardening rounds — proves the provider-neutral domain, privacy boundary, non-authoritative image semantics, deterministic reconciliation, and safe failure behavior; explicitly **not** Gemini Vision correctness, real extraction accuracy, real-provider reliability, upload security, or multi-user isolation (A2B/A3/A7). See `docs/A2_CHART_REVIEW.md`.

**A2B — Gemini Chart Vision Provider Adapter** (`services/engine/app/chart_review/gemini*.py`, **REVIEW_PENDING**) integrates the first concrete `ChartVisionProvider` — Google Gemini `gemini-3.8-flash` via `google-genai==2.23.0`'s Interactions API (`client.aio.interactions.create`) — behind the unchanged A2A core; no accepted A2A file was modified. Every call is stateless (`store=false`, no `previous_interaction_id`, no background mode, no tools/grounding); the image travels **inline as base64** (no Files API, no GCS, no URL) in a frozen text-then-image content list with `resolution="high"`; native structured JSON output via `ChartReading.model_json_schema()` directly (no translation layer needed), still fully validated/reconciled by `ChartReviewService` afterward — the adapter never reconciles, never sets `authoritative=true`; SDK-level retries independently disabled and verified `max_retries==0` against the real pinned SDK (the same verified `google-genai==2.23.0` `attempts=0->1` coercion defect A1B's D72 found, re-applied independently — no shared code with A1B) so `ChartReviewService` remains the sole retry owner; sanitized status-mapped error handling against the real translated `compat_errors` exception surface (408/429/5xx/`APITimeoutError`/`APIConnectionError` retryable; 400/401/403/404/409/422 non-retryable); `GEMINI_API_KEY` (same env-var name as A1B, independent settings class) resolved via `pydantic.SecretStr`, never logged or exposed. A2A's frozen `MAX_ATTEMPTS=1`/`TIMEOUT_SECONDS=20.0` deliberately not revised — real vision-latency evidence must come first. 90 new tests (239 total in `tests/chart_review/`), fully offline via both fake-client doubles and a real SDK client against a mock transport — no key, no network call in CI. A gated, prepared-only live-smoke script (`scripts/smoke_gemini_chart_review.py`) was **not executed** in this task — the first real invocation is a separately authorized step after external code review. No public endpoint, no frontend, no DB migration, no auth. See `docs/A2B_GEMINI_VISION_PROVIDER.md`.

## Repository layout

```text
apps/web/                       Next.js + TypeScript app (App Router) — placeholder page
services/engine/                FastAPI service
  app/main.py                   app + GET /health
  app/api/market_data.py        GET /api/v1/market-data/{symbol}/candles
  app/market_data/              Binance Spot provider, Candle model, parsing, validation, service
  app/features/                 pure feature engine: calculate_features() -> list[FeatureRow]
  app/signals/                  pure signal engine: evaluate_signal(row) -> SignalDecision
  app/risk/                     pure risk engine: evaluate_risk(...) -> RiskDecision
  app/persistence/              PostgreSQL: db, schema, repository, lifecycle, service
  app/backtest/                 pure backtest engine: dataset, execution, barriers, metrics, engine (backtest-v0.1)
  alembic/                      migrations (0001_phase6_initial [frozen], 0002_phase7_backtest_runs)
  tests/{market_data,features,signals,risk,persistence,backtest}/   unit + reference + PG integration
docs/                           specification + project documentation
prompts/                        per-phase implementation prompts
reviews/                        per-phase review checklists
.github/workflows/              CI (web lint/typecheck/build; engine ruff + pytest w/ postgres:16)
```

## Getting started

See [`docs/DEVELOPMENT.md`](docs/DEVELOPMENT.md) for full setup. In short:

```bash
# web
cd apps/web && pnpm install && pnpm dev

# engine
cd services/engine && python3.12 -m venv .venv && ./.venv/bin/pip install -e ".[dev]"
./.venv/bin/uvicorn app.main:app --reload
# GET /health -> {"status":"ok","service":"vsignal-engine"}
# GET "/api/v1/market-data/BTCUSDT/candles?timeframe=H1&start=2024-01-01T00:00:00Z&end=2024-01-01T06:00:00Z"
```

Requires Node 22 + pnpm 11 and Python 3.12. The market-data endpoint uses Binance public data (no API key). The persistence layer (Phase 6) needs PostgreSQL 16+ — see [`docs/DEVELOPMENT.md`](docs/DEVELOPMENT.md).

## Documentation

- [`docs/RESEARCH_AND_SYSTEM_SPEC.md`](docs/RESEARCH_AND_SYSTEM_SPEC.md) — source of truth
- [`docs/PRD.md`](docs/PRD.md) — product requirements
- [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) — current vs planned architecture
- [`docs/ROADMAP.md`](docs/ROADMAP.md) — phase status
- [`docs/DECISIONS.md`](docs/DECISIONS.md) — decision log
- [`docs/DEVELOPMENT.md`](docs/DEVELOPMENT.md) — setup and commands
- [`docs/TESTING_STRATEGY.md`](docs/TESTING_STRATEGY.md) — what is tested
- [`docs/SECURITY.md`](docs/SECURITY.md) — security rules
- [`docs/DATA_SOURCES.md`](docs/DATA_SOURCES.md) — market-data provider strategy
- [`docs/FEATURE_SPEC.md`](docs/FEATURE_SPEC.md) — feature-engine formula contract (`features-v0.1`)
- [`docs/SIGNAL_SPEC.md`](docs/SIGNAL_SPEC.md) — signal-engine contract (`trend-baseline-v0.1`)
- [`docs/RISK_SPEC.md`](docs/RISK_SPEC.md) — risk-engine formula contract (`risk-v0.1`)
- [`docs/PERSISTENCE_SPEC.md`](docs/PERSISTENCE_SPEC.md) — PostgreSQL schema, lifecycle, duplicate/concurrency semantics, and `backtest_runs`
- [`docs/BACKTEST_METHOD.md`](docs/BACKTEST_METHOD.md) — backtest methodology contract (`backtest-v0.1`, Phase 7)
- [`docs/BASELINE_EVALUATION.md`](docs/BASELINE_EVALUATION.md) — Phase 8 baseline-evaluation protocol (`baseline-eval-v0.1`) and status pointer
- [`docs/BASELINE_DIAGNOSIS.md`](docs/BASELINE_DIAGNOSIS.md) — Research Interlude R1 baseline-diagnosis protocol (`baseline-diagnosis-v0.1`) and status pointer
- [`docs/ML_DATASET_SPEC.md`](docs/ML_DATASET_SPEC.md) — Phase 11 ML dataset pipeline spec (`ml-dataset-v0.1`) and status pointer
- [`docs/ML_MODEL_DEVELOPMENT_PROTOCOL.md`](docs/ML_MODEL_DEVELOPMENT_PROTOCOL.md) — Phase 12 model-development pre-registration
- [`docs/ML_MODEL_DEVELOPMENT_RESULTS.md`](docs/ML_MODEL_DEVELOPMENT_RESULTS.md) — Phase 12A real walk-forward development results (`ml-model-development-v0.1`, accepted)
- [`docs/ML_ECONOMIC_TARGET_RESEARCH.md`](docs/ML_ECONOMIC_TARGET_RESEARCH.md) — Phase 12R cost-aware economic-target research results (`ml-economic-target-v0.1`)
- [`docs/R2_CANDIDATE_UNIVERSE_SPEC.md`](docs/R2_CANDIDATE_UNIVERSE_SPEC.md) — R2A independent full-market direction dataset spec + results (`r2-full-market-dataset-v0.1`)
- [`docs/R2_PREDICTIVE_MODEL_DEVELOPMENT.md`](docs/R2_PREDICTIVE_MODEL_DEVELOPMENT.md) — R2B full-market predictive model development results (`r2-multiclass-model-v0.1`)
- [`docs/RESEARCH_DECISION_CHECKPOINT.md`](docs/RESEARCH_DECISION_CHECKPOINT.md) — externally accepted decision matrix (Option A/B/C) after R2B
- [`docs/PRODUCT_DECISION_SUPPORT_SPEC.md`](docs/PRODUCT_DECISION_SUPPORT_SPEC.md) — A0 product positioning, terminology, modules, workflow, roadmap (`decision-support-v0.1`)
- [`docs/PRODUCT_ARCHITECTURE.md`](docs/PRODUCT_ARCHITECTURE.md) — A0 architecture decisions, engine-reuse inventory, API boundary proposal
- [`docs/AI_EXPLANATION_CONTRACT.md`](docs/AI_EXPLANATION_CONTRACT.md) — A0 structured AI Explanation / Chart Review contract, grounding and fallback rules
- [`docs/PRODUCT_UX_CONTENT_GUIDE.md`](docs/PRODUCT_UX_CONTENT_GUIDE.md) — A0 terminology and Indonesian disclosure copy
- [`docs/A1_STRUCTURED_AI_EXPLANATION.md`](docs/A1_STRUCTURED_AI_EXPLANATION.md) — A1A provider-neutral structured explanation core
- [`docs/A1B_GEMINI_PROVIDER.md`](docs/A1B_GEMINI_PROVIDER.md) — A1B Gemini provider adapter (stateless, structured output, retry ownership, error mapping)
- [`docs/A2_CHART_REVIEW.md`](docs/A2_CHART_REVIEW.md) — A2A provider-neutral Chart Review core (domain boundary, image validation, deterministic reconciliation)
- [`docs/A2B_GEMINI_VISION_PROVIDER.md`](docs/A2B_GEMINI_VISION_PROVIDER.md) — A2B Gemini chart vision provider adapter (inline base64 transport, structured output, retry ownership, error mapping)

## Intended implementation workflow

1. ChatGPT maintains architecture/specification.
2. Claude Code is the primary implementation agent.
3. Ponytail FULL is used to keep implementation lean and avoid speculative architecture.
4. Codex may be used as an independent reviewer for high-risk phases.
5. Each phase must pass its acceptance criteria before the next phase starts.

## Frozen MVP direction

- Project: VSignal
- Market: Crypto only
- Symbols: BTCUSDT, ETHUSDT, BNBUSDT, SOLUSDT
- Timeframes: M15, H1, H4
- Initial provider: Binance
- Signal types: BUY / SELL / NO_TRADE
- Baseline first: deterministic quantitative engine
- Risk: structure + ATR
- Targets: 2R / 3R / 4R
- Backtest before ML
- Initial ML later: Logistic Regression + XGBoost (deterministic baseline → backtest → ML → calibration)
- Initial LLM / vision provider later: Gemini API (`gemini-3.7-flash` where available/appropriate) — technical explanation, chart-image interpretation later, optional research-only prediction benchmark; not the predictive model, not a confidence source
- OpenAI: possible future benchmark / alternative provider only
- Chart vision later

See the master specification for details.
