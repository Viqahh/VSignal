# Option A / A8B Review Checklist — Expanded-Timeframe Foundation Implementation

Starting reviewed HEAD: `5ce35bdba14c9de3a478e345520590e91c39c6af` (A8A
externally accepted, D111). **Status: DONE / ACCEPTED (D113).** Final
external review result: PASS, no remaining P0/P1/P2 A8B implementation
blocker. Accepted head: `f991fdf4a28ef7109f326063e35f35f4dfd515fa` (D112
implementation head). CI run `35566777206` completed with both `engine`
and `web` jobs green for that exact head. Acceptance basis: D112
implementation (`f991fdf4a28ef7109f326063e35f35f4dfd515fa`) + D113 final
acceptance (docs-only closeout, this checklist update).

This is an implementation task. External review boxes below are left
unchecked where they require a reviewer, not the author, to confirm.

## Scope discipline
- [x] Only `services/engine/app/trading_modes/`,
      `services/engine/tests/trading_modes/`, and one narrow
      `services/engine/pyproject.toml` package-list addition were changed
      in executable/config scope.
- [x] No test file under `tests/features/` or `tests/market_data/` was
      modified.
- [x] No CI/workflow file changed.
- [x] No migration added or modified.
- [x] No other environment/config file changed; no dependency added or
      removed.
- [x] Zero diff under `services/engine/app/market_data/`,
      `services/engine/app/features/`, `services/engine/app/signals/`,
      `services/engine/app/risk/`, `services/engine/app/backtest/`,
      `services/engine/app/persistence/`, `services/engine/app/config.py`,
      `services/engine/app/__init__.py`,
      `services/engine/app/api/__init__.py`,
      `services/engine/app/api/market_data.py`,
      `services/engine/alembic/`, `services/engine/research/`,
      `apps/web/`, and `.github/` (verified via `git diff --stat` against
      the starting HEAD).
- [x] No live Binance request. No live Gemini request. No research file
      read or touched; no previously-protected research result consumed.
- [x] No A8C scope implemented (no `trend-baseline-v0.2`, `risk-v0.2`,
      `ReferenceQuoteService` wiring, `decision-support-analysis-v0.2`,
      `/api/v2/analysis`, FastAPI route, or `app/main.py` change).

## Starting state
- [x] `git status --short` was clean and `git rev-parse HEAD` exactly
      equaled `5ce35bdba14c9de3a478e345520590e91c39c6af` before any edit.

## A0–A8A preserved
- [x] A0–A7 and A8A status/acceptance text is unchanged in substance
      (all remain `DONE / ACCEPTED`).
- [x] `docs/A8_EXPANDED_TIMEFRAME_TRADING_STYLE_DESIGN.md` (the accepted
      A8A design) is not modified by this implementation slice.
- [x] No accepted decision entry in `docs/DECISIONS.md` was rewritten;
      only a new D112 entry was appended.

## Package architecture
- [x] `services/engine/app/trading_modes/` is a new, flat, additive
      sibling package (`__init__.py`/`domain.py`/`acquisition.py`/
      `features.py`) with no nested subpackages.
- [x] It lives entirely outside every path in the historical research
      guard's `_FROZEN_LEGACY_PRODUCTION_PATHS`.
- [x] No accepted v0.1 module was mutated to add v2 behavior.
- [x] *(external review, D113)* Confirmed the flat four-file layout is
      appropriately minimal for A8B's scope (no premature abstraction) —
      final review PASS.

## Timeframe / TradingStyle domain
- [x] `TIMEFRAME_TO_BINANCE_V2`/`TIMEFRAME_SECONDS_V2` exactly match the
      accepted A8A mapping for all seven timeframes (`M1`=60s/`1m`,
      `M5`=300s/`5m`, `M15`=900s/`15m`, `M30`=1800s/`30m`, `H1`=3600s/`1h`,
      `H4`=14400s/`4h`, `D1`=86400s/`1d`) — mechanically tested.
- [x] `validate_timeframe_v2()` normalizes whitespace/case like the
      accepted v1 validator and rejects arbitrary/non-canonical strings
      (no interval pass-through) — mechanically tested.
- [x] Symbols are reused unchanged from `app.market_data.symbols`
      (`SUPPORTED_SYMBOLS`/`validate_symbol`), not redefined or expanded.
- [x] `TradingStyle` is a `StrEnum` with exactly `SCALPING`/`DAY_TRADE`/
      `SWING`/`POSITION`; no compatibility matrix, no timeframe-derived
      style, no auto-normalization; all 28 combinations independently
      valid — mechanically tested.
- [x] A8B does not implement the style holding-horizon contract
      (`holding_horizon_seconds`/`expires_at`) — that remains A8C.

## Dynamic history contract
- [x] `required_closed_history_bars(timeframe) = max(140,
      bars_per_24h_v2(timeframe) + 1)` implemented exactly as frozen by
      A8A, with `ANALYSIS_HISTORY_FLOOR_BARS_V2 = 140` and
      `HISTORY_MARGIN_BARS_V2 = 5`.
- [x] Exact targets mechanically tested: M1=1441, M5=289, M15=140,
      M30=140, H1=140, H4=140, D1=140.
- [x] The +5 margin is applied on top of the target as the acquisition
      request window, not folded into feature readiness itself.

## V2 market-data acquisition
- [x] `TradingModeMarketDataService.get_analysis_history()` validates
      symbol and v2 timeframe before any provider call — mechanically
      tested (zero provider calls on either invalid input).
- [x] `reference_time` must be timezone-aware and is normalized to UTC,
      matching accepted market-data semantics.
- [x] Reuses unmodified: `BinanceSpotProvider`, `parse_kline_row`,
      `validate_candle`, `validate_sequence`, `filter_closed`, `Candle`.
- [x] Does not use `app.market_data.service.MarketDataService` (frozen to
      M15/H1/H4) and does not mutate it.
- [x] No second provider, no retries, no caching, no concurrency added.
- [x] M1's ~1446-bar window is proven to span more than one 1000-row
      provider page without any new pagination logic (reuses
      `BinanceSpotProvider`'s existing pagination).
- [x] *(external review, D113)* **Multi-page review note:** the A8B M1
      acquisition test establishes only that the requested M1 window
      exceeds `BinanceSpotProvider.MAX_PAGE_SIZE` and delegates
      pagination to the accepted provider — sufficient because the
      existing accepted provider regression suite separately proves
      `BinanceSpotProvider` multi-page pagination, ordering,
      deduplication, cursor progress, range completion, and page limits.
      No additional A8B pagination implementation or hardening is
      required.
- [x] Forming candles are filtered via the accepted `filter_closed` rule
      — mechanically tested.
- [x] A provider-data gap remains a `MarketDataInvalid` error — never
      repaired, padded, or fabricated — mechanically tested.
- [x] *(external review, D113)* Confirmed the acquisition window formula
      (target + margin, computed via timezone-aware `timedelta`
      subtraction from `reference_time`) is equivalent in spirit to the
      accepted v1 `AnalysisHttpService` window construction — final
      review PASS.

## `features-v0.2`
- [x] `calculate_features_v2()` is the single features-v0.2 calculation
      path for all seven v2 timeframes — it does not delegate to
      `app.features.calculate_features()` for any timeframe, including
      M15/H1/H4, so the parity test is meaningful.
- [x] `app.features.calculate_features()` itself is not modified.
- [x] Reuses by import, unmodified: `FeatureRow`/`READINESS_FIELDS` (no
      duplicated schema) and every pure indicator primitive in
      `app.features.indicators` (no formula changes).
- [x] `FEATURE_VERSION_V2 = "features-v0.2"` is the only version-identity
      difference from v0.1; no feature added/removed/retuned; no ML/AI;
      no future-candle lookahead (verified directly by a
      prefix-causality-invariance test on M30).
- [x] The accepted feature-input discipline (empty input, one row per
      candle, no mutation, canonical symbol/timeframe, closed candles,
      finite Decimal, float-overflow rejection, candle/sequence
      validation reuse, `READINESS_FIELDS`-derived `is_ready`) is
      preserved exactly — mechanically tested.
- [x] Reuses the accepted `FeatureInputError`/`FeatureCalculationError`
      exceptions rather than a parallel error hierarchy.

## Readiness expectations
- [x] First-ready index mechanically tested and matches the accepted
      A8A design's stated values for all seven timeframes: M1=1440,
      M5=288, M15=99, M30=99, H1=99, H4=99, D1=99.
- [x] At exactly `required_closed_history_bars(timeframe)` candles, the
      last `FeatureRow` is ready for every timeframe, with
      `return_24h_equivalent` explicitly asserted non-`None` on that row
      — mechanically tested.

## V0.1 feature parity (mandatory acceptance gate)
- [x] For equivalent synthetic candle sequences on M15/H1/H4,
      `app.features.calculate_features()` and
      `app.trading_modes.calculate_features_v2()` are compared row by
      row via `model_dump()` equality (exact, not approximate) after
      removing only `feature_version` — all three timeframes pass
      exactly.
- [x] The parity test does not call v1 from inside v2, and does not use
      approximate equality.
- [x] At least one ready row is confirmed present so the comparison is
      meaningful, not just warm-up `None`s.

## Packaging
- [x] `services/engine/pyproject.toml`'s existing
      `[tool.setuptools] packages` list gained exactly one new entry,
      `"app.trading_modes"` — no reorganization, no dependency change, no
      unrelated accepted package "fixed."
- [x] No nested `trading_modes` subpackage entries were needed (the
      package is flat).
- [x] An offline regression proves both (a) the pyproject registration
      and (b) that `import app.trading_modes` succeeds in a subprocess
      run outside the repository with `PYTHONPATH` stripped — proving the
      import is not merely succeeding by accident of the test working
      directory.

## Test evidence
- [x] New tests live only under `services/engine/tests/trading_modes/`;
      no accepted test file was modified.
- [x] Coverage includes every item listed in the A8B implementation
      prompt's §14 checklist (domain mapping, TradingStyle, 28
      combinations, history targets, provider arguments per timeframe,
      M1/M5/M30/D1 mapping specifics, invalid-timeframe/unsupported-
      symbol zero-call proofs, forming-candle filtering, provider-gap
      rejection, v2 feature empty input, output alignment, version
      identity, canonical timeframe enforcement, mixed-timeframe
      rejection, unclosed-candle rejection, gap/duplicate rejection, a
      non-finite/float-overflow regression, first-ready index for all
      seven timeframes, latest-row-ready-at-required-length, finite
      numeric values on ready rows, prefix/causality invariance, and
      exact M15/H1/H4 v0.1 parity).
- [x] No network is used anywhere in the new test package (fake/recording
      provider only).

## Mechanical validation
- [x] `python -m pip install -e . --no-deps --no-build-isolation` run
      from `services/engine` before testing (setuptools/wheel, already
      declared in `[build-system] requires`, were installed into the
      local venv since they were missing — no project dependency was
      added).
- [x] `ruff check app/trading_modes tests/trading_modes` — all checks
      passed.
- [x] `pytest -q tests/trading_modes` — 78 passed.
- [x] `pytest -q tests/features tests/market_data` — 205 passed, no
      accepted test modified.
- [x] `pytest -q` (full engine suite, run once) — see
      `docs/DECISIONS.md` D112 for the exact result.
- [x] `git diff --check` / `git diff --name-only` / `git status --short`
      run from the repo root.
- [x] Zero diff proven under every frozen legacy production path, plus
      `services/engine/research/`, `apps/web/`, and `.github/`.

## Research isolation
- [x] `R2C = LOCKED / DO NOT RUN`, `Phase 12B = LOCKED / DO NOT RUN`,
      `2025 MODEL PERFORMANCE = UNCONSUMED`, `2026 EXTERNAL HOLDOUT =
      UNTOUCHED` all restated unchanged.
- [x] No protected research result was read in A8B.
- [x] No historical guard baseline SHA moved.

## Final state
- [x] `docs/DECISIONS.md`, `docs/ROADMAP.md`, and `CURRENT_PHASE.md`
      stated **A8B = REVIEW_PENDING** (not accepted) and **A8C = LOCKED**
      through D112. As of D113, all three now state **A8B = DONE /
      ACCEPTED** and **A8C = UNLOCKED / NEXT**.
- [x] No document in the D112 task claimed A8B was accepted or that any
      A8C runtime feature existed yet; no A8C runtime implementation was
      started during the D113 acceptance closeout either.
- [x] *(external review, D113)* Confirmed the implementation and
      evidence above are sufficient for A8B acceptance — completed in
      this closeout.

## D113 final acceptance closeout

- [x] D112 implementation evidence: `docs/DECISIONS.md` D112,
      `f991fdf4a28ef7109f326063e35f35f4dfd515fa`.
- [x] Final external review result: **PASS** — no remaining P0/P1/P2 A8B
      implementation blocker.
- [x] Exact accepted A8B head: `f991fdf4a28ef7109f326063e35f35f4dfd515fa`.
- [x] CI run `35566777206` for that exact head: `engine` = completed /
      success; `web` = completed / success; overall conclusion =
      success.
- [x] Docs-only closeout commit made directly on the D112 head; no
      executable/test/pyproject/CI/config/research file changed; zero
      diff under `services/engine/app/`, `services/engine/tests/`,
      `services/engine/pyproject.toml`, `services/engine/research/`,
      `services/engine/alembic/`, `apps/web/`, `.github/`.
- [x] D109–D112 commits/history not amended or rewritten.
- [x] **A8B = DONE / ACCEPTED.** A8C Trading-Style Risk + Analysis v2 =
      **UNLOCKED / NEXT** (not yet implemented). A9–A14 remain `LOCKED /
      FUTURE`. Research isolation (R2C, Phase 12B, 2025 model
      performance, 2026 external holdout) unchanged. Binance
      requests = 0. Gemini requests = 0.
