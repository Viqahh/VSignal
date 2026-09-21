# Option A / A9B Review Checklist — Multi-Strategy Core + AUTO Router Implementation

Starting reviewed HEAD: `242199dea9b7a97088cb1cabc6a7f9741ee66f61` (A9A
externally accepted, D119). **Status: DONE / ACCEPTED (A9B, D122).**
Final external review result: PASS, P0=0/P1=0/P2=0, no remaining A9B
implementation/documentation blocker. Accepted head:
`c84620a95ac63f90bf19fb2e9953c7371efc701c` (D121 hardening head; D120
implementation head `c8407a83e7c42897096248ee61ca0c2b79369b8d`). CI run
`35585064533` (D120) and CI run `35586234913` (D121) both completed
with `engine`/`web` green for their respective heads. Acceptance basis:
D120 implementation (`c8407a83e7c42897096248ee61ca0c2b79369b8d`) + D121
documentation-consistency hardening
(`c84620a95ac63f90bf19fb2e9953c7371efc701c`, one P2 finding closed —
stale `README.md` current-state text, zero runtime/test change) + D122
final acceptance (docs-only closeout, this checklist update).
**Accepting A9B unlocks A9C.**

## Scope discipline
- [x] Only `services/engine/app/multi_strategy/`,
      `services/engine/tests/multi_strategy/`, and one narrow
      `services/engine/pyproject.toml` package-list addition were changed
      in executable/config scope.
- [x] No test file under `tests/signals/`, `tests/trading_modes/`, or
      `tests/api/test_analysis_v2.py` was modified.
- [x] No CI/workflow file changed.
- [x] No migration added or modified.
- [x] No other environment/config file changed; no dependency added or
      removed; no project version bump.
- [x] Zero diff under `services/engine/app/trading_modes/`,
      `services/engine/app/market_data/`, `services/engine/app/features/`,
      `services/engine/app/signals/`, `services/engine/app/risk/`,
      `services/engine/app/backtest/`, `services/engine/app/persistence/`,
      `services/engine/app/reference_quotes/`, `services/engine/app/api/`,
      `services/engine/app/main.py`, `services/engine/app/config.py`,
      `services/engine/app/__init__.py`, `services/engine/alembic/`,
      `services/engine/research/`, `apps/web/`, and `.github/` (verified
      via `git diff --stat` against the starting HEAD).
- [x] No live Binance request. No live Alpha Vantage request. No live
      Gemini request. No research file read or touched; no previously-
      protected research result consumed.
- [x] No A9C scope implemented (no Alpha Vantage adapter, no
      `NEWS_SENTIMENT` HTTP call, no `event_id` generation, no
      `news_reaction_return`, no `NEWS` strategy evaluator, no
      `risk-v0.3`, no `decision-support-analysis-v0.3`, no
      `GET /api/v3/analysis/{symbol}`, no `app/main.py` change).

## Starting state
- [x] `git status --short` was clean and `git rev-parse HEAD` exactly
      equaled `242199dea9b7a97088cb1cabc6a7f9741ee66f61` before any edit.
- [x] CI run `35581326381` confirmed green (`engine`/`web` both
      `completed`/`success`) for that exact head before editing.

## A0–A9A preserved
- [x] A0–A8 and A9A status/acceptance text is unchanged in substance
      (all remain `DONE / ACCEPTED`).
- [x] `docs/A9_MULTI_STRATEGY_AUTO_ROUTER_DESIGN.md` (the accepted A9A
      design) is not modified by this implementation slice.
- [x] No accepted decision entry in `docs/DECISIONS.md` was rewritten;
      only a new D120 entry was appended.

## Package architecture
- [x] `services/engine/app/multi_strategy/` is a new, flat, additive
      sibling package (`__init__.py`/`domain.py`/`models.py`/
      `errors.py`/`strategies.py`/`router.py`) with no nested
      subpackages.
- [x] It lives entirely outside every frozen legacy production path and
      outside A8's own `app/trading_modes/` package.
- [x] No plugin architecture, strategy-factory pattern, dependency-
      injection framework, or abstract base-class hierarchy was
      introduced; dispatch is a plain `if`/`elif` chain.
- [x] *(external review, D122)* Confirmed the flat six-file layout is
      appropriately minimal for A9B's scope (no premature abstraction) —
      final review PASS.

## `StrategyFamily` domain
- [x] `StrategyFamily` frozen exactly: `AUTO`/`TREND_FOLLOWING`/
      `MEAN_REVERSION`/`BREAKOUT`/`NEWS`/`SYSTEMATIC_QUANT` — mechanically
      tested.
- [x] `validate_strategy_family()` accepts a `StrategyFamily` directly,
      normalizes string input by strip+case, and rejects unsupported
      values via `UnsupportedStrategyFamilyError` — mechanically tested.
- [x] No compatibility matrix with `TradingStyle`/`Timeframe` exists.

## Immutable strategy versions
- [x] `TREND_FOLLOWING_VERSION`/`MEAN_REVERSION_VERSION`/
      `BREAKOUT_VERSION`/`NEWS_VERSION`/`SYSTEMATIC_QUANT_VERSION`/
      `AUTO_ROUTER_VERSION` frozen to the exact accepted strings —
      mechanically tested.
- [x] `STRATEGY_VERSIONS` is a `MappingProxyType`-backed registry
      excluding `AUTO`; item assignment raises `TypeError` — mechanically
      tested.

## `StrategyDecision` contract
- [x] `StrategyDecision` is frozen (`model_config = {"frozen": True}`)
      and reuses `app.signals.models.Direction`/`Contribution` without
      duplication — mechanically tested.
- [x] `strategy_family == AUTO` is mechanically rejected.
- [x] `strategy_version` must equal the frozen version for the concrete
      family; wrong version rejected — mechanically tested.
- [x] `feature_version` must equal `features-v0.2`; wrong version
      rejected — mechanically tested.
- [x] `signal_strength` constrained to `None` or `0..100` — mechanically
      tested.
- [x] `NEWS` decisions are fully scoreless (`strategy_score`/
      `max_abs_strategy_score`/`signal_strength` all `None`) —
      mechanically tested, including rejection of a non-null score.
- [x] Technical families require the exact frozen
      `max_abs_strategy_score` (`TREND_FOLLOWING=8`/`MEAN_REVERSION=5`/
      `BREAKOUT=6`/`SYSTEMATIC_QUANT=6`) — mechanically tested.
- [x] When `strategy_score` is present: `abs(score) <=
      max_abs_strategy_score` and `signal_strength ==
      abs(score)*100//max_abs_strategy_score` exactly — mechanically
      tested, including a strength-formula-mismatch rejection.
- [x] Non-ready decisions keep the family's known
      `max_abs_strategy_score` while `strategy_score`/`signal_strength`
      are both `None` — mechanically tested.

## Common feature-input discipline
- [x] Wrong `feature_version`, non-canonical symbol, non-canonical
      timeframe are all rejected by every technical evaluator —
      mechanically tested (parametrized across all four evaluators).
- [x] Non-ready `FeatureRow` semantics (no warm-up field required,
      `FEATURES_NOT_READY` reason) are correct and identical across
      evaluators — mechanically tested.
- [x] `NaN`/`Infinity` are rejected (never silently coerced) for every
      required finite field — mechanically tested.

## `TREND_FOLLOWING` wrapper and parity
- [x] `evaluate_trend_following()` calls the accepted, unmodified
      `evaluate_signal_v2()` and does not re-port or retune its scoring.
- [x] Exact parity proven (ready BUY/SELL/NO_TRADE, non-ready, and all
      seven v2 timeframes) — only `strategy_version`/`strategy_family`/
      score-field naming differs.
- [x] *(external review, D122)* Confirmed `trend-following-v0.1` is
      appropriately distinct from `trend-baseline-v0.2` despite
      identical underlying scoring (deliberate A9A design choice, not an
      oversight) — final review PASS.

## `MEAN_REVERSION` v0.1
- [x] `adx14 >= 20` regime gate returns a zero-score `NO_TRADE`
      (`TREND_TOO_STRONG_FOR_MEAN_REVERSION`) without computing
      directional contributions — mechanically tested.
- [x] Contribution order (Bollinger → RSI → EMA20) and exact
      rule_id/score values match the accepted design — mechanically
      tested.
- [x] Fully-confirmed bull `= +5` / `BUY` / strength `100`;
      fully-confirmed bear `= -5` / `SELL` / strength `100` —
      mechanically tested.
- [x] Partial score below threshold produces deterministic-strength
      `NO_TRADE` — mechanically tested.

## `BREAKOUT` v0.1 — symmetric confirmation
- [x] Both flags true raises `MultiStrategyInputError`; neither true
      returns zero-score `NO_TRADE` (`NO_BREAKOUT_EVENT`) — mechanically
      tested.
- [x] Bull/bear contribution signs are exactly symmetric (the D118
      hardening finding) — mechanically tested.
- [x] Fully-confirmed bull `= +6`, fully-confirmed bear `= -6`;
      primary-only `+3`/`-3` is `NO_TRADE`; threshold-edge `+4` is `BUY`
      — mechanically tested.

## `SYSTEMATIC_QUANT` v0.1
- [x] Six factors evaluated in exact order with stable rule IDs; a
      tied/zero factor contributes no `Contribution` row — mechanically
      tested.
- [x] Full bull `= +6`, full bear `= -6`, mixed factors produce
      `NO_TRADE`, threshold/strength formula verified — mechanically
      tested.
- [x] No ML, no model loading, no scikit-learn/XGBoost inference, no
      `services/engine/research/` import — verified by source-text scan
      in addition to behavioral tests.

## `NewsRoutingContext` — provider-neutral boundary
- [x] A9B contains no Alpha Vantage reference anywhere (verified by
      package scan).
- [x] `UNAVAILABLE` requires `eligible_for_auto=False` and a non-empty
      `degradation_reason`; `AVAILABLE` requires `degradation_reason=
      None` regardless of `eligible_for_auto` — mechanically tested,
      including the `AVAILABLE + eligible_for_auto=False` valid case.
- [x] *(external review, D122)* Confirmed no A9C-owned field (article
      body, `published_at`, `event_id`, `news_reaction_return`) leaked
      into A9B's `NewsRoutingContext` — final review PASS.

## Deterministic `AUTO` priority
- [x] `AUTO_PRIORITY` is an immutable tuple in the exact accepted order
      (`NEWS`→`BREAKOUT`→`TREND_FOLLOWING`→`MEAN_REVERSION`→
      `SYSTEMATIC_QUANT`); item assignment and `.append()` both fail —
      mechanically tested.
- [x] `route_auto()` requires `features-v0.2`, canonical symbol/
      timeframe, `is_ready == True`, and finite router fields — rejects
      otherwise — mechanically tested.
- [x] Each priority step's exact regime rule (breakout/trend/mean-
      reversion/fallback) matches the accepted design — mechanically
      tested with dedicated priority-ordering tests.
- [x] No score comparison, no win-rate, no profitability, no Gemini/ML/
      A10-A11 input enters routing — verified by source-text scan of
      `route_auto`.

## Select-once / no post-selection fallback
- [x] A dedicated test constructs a row where the router selects
      `TREND_FOLLOWING` via the regime rule while the accepted evaluator
      independently returns `NO_TRADE` on the same row, and proves the
      selection remains `TREND_FOLLOWING` — no fallback to
      `SYSTEMATIC_QUANT`.
- [x] *(external review, D122)* Confirmed this test genuinely exercises
      the select-once guarantee — the router's regime rule and the
      accepted evaluator's own scoring independently disagree on the
      same row (routing selects `TREND_FOLLOWING` on ADX/EMA-stack
      alone; the evaluator separately returns `NO_TRADE` via the
      RSI-extreme penalty), not a case where both paths happen to
      agree — final review PASS.

## Routing audit
- [x] `RoutingAudit`/`AutoRoutingDecision` frozen; `router_version` fixed
      to `auto-router-v0.1`; `requested_strategy_family` must be `AUTO`;
      `selected_strategy_family` can never be `AUTO` — mechanically
      tested.
- [x] `news_degradation_reason` is `None` exactly when `news_status ==
      AVAILABLE` — mechanically tested both directions.
- [x] No performance/win-rate metric appears in the audit model.

## Manual request call discipline
- [x] All four technical evaluators take only a `FeatureRow`; none
      accepts or requires `NewsRoutingContext` — verified by signature
      inspection test.
- [x] `evaluate_technical_strategy(row, AUTO)` and `(row, NEWS)` both
      raise `MultiStrategyInputError` — mechanically tested.

## Mechanical policy immutability
- [x] Frozen strategy-config models reject attribute mutation —
      mechanically tested.
- [x] `STRATEGY_VERSIONS`/`MAX_ABS_STRATEGY_SCORE` reject item
      assignment; no reachable mutable backing `dict` — mechanically
      tested.
- [x] `AUTO_PRIORITY` rejects mutation; `NewsRoutingContext`/
      `StrategyDecision`/`RoutingAudit`/`AutoRoutingDecision` are all
      frozen — mechanically tested.

## Package registration and regression
- [x] `pyproject.toml` gained exactly one package-list entry,
      `"app.multi_strategy"`; no other packaging/dependency/version
      change.
- [x] `app.multi_strategy` imports from a subprocess with `cwd` outside
      the repository and `PYTHONPATH` stripped — mechanically tested,
      mirroring the accepted A8B proof.
- [x] Editable install refreshed
      (`python -m pip install -e . --no-deps --no-build-isolation`)
      before running the new tests.

## Test evidence
- [x] Focused A9B suite: `pytest -q tests/multi_strategy` — 154 passed.
- [x] Accepted A8/strategy regression: `pytest -q tests/signals
      tests/trading_modes tests/api/test_analysis_v2.py` — 355 passed,
      unmodified.
- [x] Full engine `pytest -q` run once after the focused suites passed.
- [x] `ruff check app/multi_strategy tests/multi_strategy` — zero
      findings.

## Documentation
- [x] `docs/A9B_MULTI_STRATEGY_CORE_AUTO_ROUTER.md` created, covering
      architecture, domain, contracts, every evaluator, the router, and
      explicit A9C non-scope.
- [x] `prompts/OPTION_A_A9B_IMPLEMENTATION_PROMPT.md` saved verbatim.
- [x] `docs/DECISIONS.md` D120 entry appended (not rewriting any prior
      entry).
- [x] `CURRENT_PHASE.md`/`docs/ROADMAP.md` updated to: A9B =
      `REVIEW_PENDING`; A9C remains `LOCKED`; A9 remains `ACTIVE`, not
      `DONE`.
- [x] A9B is **not** marked accepted anywhere. A9C is **not** unlocked
      anywhere.

## Final acceptance gate (D122)
- [x] *(external review, D122)* Independent read of every new file in
      `app/multi_strategy/` for correctness against the accepted A9A
      design — no defect found.
- [x] *(external review, D122)* Independent verification that the
      frozen-path diff proof is accurate (not merely author-asserted).
- [x] *(external review, D122)* Final PASS/FAIL determination recorded:
      **PASS, P0=0/P1=0/P2=0** — recorded in the D122 `docs/DECISIONS.md`
      entry. A9B is accepted as `DONE / ACCEPTED` at head
      `c84620a95ac63f90bf19fb2e9953c7371efc701c` (D121, CI run
      `35586234913` green on both `engine` and `web`; D120
      implementation head `c8407a83e7c42897096248ee61ca0c2b79369b8d`,
      CI run `35585064533` green on both `engine` and `web`).

## D121 external-review hardening (README/current-state consistency)

External review of the D120 implementation returned **P0=0/P1=0/P2=1**.
The executable A9B implementation itself (package code, tests, router,
models) required **no change** on this review pass.

- [x] The sole finding was documentation drift: `README.md`'s "Source
      of truth" block still pointed at the A9A technical-design prompt
      and stated A9B was `UNLOCKED / NEXT`/not yet implemented — both
      false after D120. `CURRENT_PHASE.md`/`docs/ROADMAP.md` already
      correctly stated A9B `REVIEW_PENDING` and were not the source of
      the drift.
- [x] `README.md`'s "Source of truth" block now points at
      `docs/A9B_MULTI_STRATEGY_CORE_AUTO_ROUTER.md`,
      `reviews/OPTION_A_A9B_REVIEW_CHECKLIST.md`, and
      `prompts/OPTION_A_A9B_IMPLEMENTATION_PROMPT.md`, and states A9B
      was implemented in D120 and is currently `REVIEW_PENDING` — not
      accepted, and A9C is not called next.
- [x] `README.md`'s "Current phase" A9 sentence updated to say A9B is
      "implemented (D120) and `REVIEW_PENDING`" instead of "now
      `UNLOCKED / NEXT`, not yet implemented"; no other historical
      phase material in that paragraph was rewritten.
- [x] Zero diff under `services/engine/app/`, `services/engine/tests/`,
      `services/engine/pyproject.toml`, `services/engine/research/`,
      `services/engine/alembic/`, `apps/web/`, and `.github/` — this was
      a documentation/status-only pass with no runtime or test
      semantic change.
- [x] `CURRENT_PHASE.md` and `docs/ROADMAP.md` were confirmed already
      canonical/accurate and were not rewritten.
- [x] A9B remains `REVIEW_PENDING` after D121 — **not** marked
      accepted. A9C remains `LOCKED` — **not** unlocked.

Accepted head at D121 time (before this hardening commit):
`c8407a83e7c42897096248ee61ca0c2b79369b8d` (D120 implementation, CI run
`35585064533` green on both `engine` and `web`).

## D122 final acceptance / A9C unlocked

- [x] D120 runtime implementation evidence recorded: focused A9B suite
      154 passed; accepted A8/strategy regression 355 passed; full
      engine suite 2249 passed, 151 skipped, 0 failed; `ruff check
      app/multi_strategy tests/multi_strategy` PASS; CI run
      `35585064533` — `engine`/`web` both `completed`/`success` for
      head `c8407a83e7c42897096248ee61ca0c2b79369b8d`.
- [x] D121 documentation-consistency hardening evidence recorded: one
      P2 finding (stale `README.md` current-state text) closed with
      zero runtime/test/pyproject/research change; CI run `35586234913`
      — `engine`/`web` both `completed`/`success` for head
      `c84620a95ac63f90bf19fb2e9953c7371efc701c`.
- [x] Final external review result: **PASS, P0=0/P1=0/P2=0** — no
      remaining A9B implementation or documentation blocker.
- [x] **A9B — Multi-Strategy Core + Deterministic AUTO Router is
      accepted as `DONE / ACCEPTED`** on the D120+D121 evidence, at
      accepted head `c84620a95ac63f90bf19fb2e9953c7371efc701c`. Runtime
      semantics remain exactly those delivered in D120.
- [x] **A9C — NEWS + Risk/Analysis v3 Integration is now `UNLOCKED /
      NEXT`** — not yet implemented. A9 remains `ACTIVE`, not `DONE`,
      until A9C is separately implemented, externally reviewed, and
      accepted.
- [x] D122 itself is a docs/status-only acceptance closeout: zero diff
      under `services/engine/app/`, `services/engine/tests/`,
      `services/engine/pyproject.toml`, `services/engine/research/`,
      `services/engine/alembic/`, `apps/web/`, and `.github/`. No
      pytest/ruff rerun — the green D120/D121 CI runs are the
      executable regression evidence.
- [x] D117–D121 history is not rewritten; only this checklist, the
      A9B design doc, `docs/DECISIONS.md`, `docs/ROADMAP.md`,
      `CURRENT_PHASE.md`, and `README.md` gained new acceptance-closeout
      content.
