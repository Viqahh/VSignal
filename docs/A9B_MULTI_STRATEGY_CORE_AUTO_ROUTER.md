# A9B — Multi-Strategy Core + Deterministic AUTO Router — Implementation

Status: **DONE / ACCEPTED (A9B, D122).** Implemented (D120), documentation
hardened (D121), then **accepted** on that combined evidence (D122) —
final external review PASS, P0=0/P1=0/P2=0, no remaining A9B
implementation/documentation blocker. Implements exactly A9B of the
accepted A9A technical design
(`docs/A9_MULTI_STRATEGY_AUTO_ROUTER_DESIGN.md`), on top of the accepted
A8 foundation (`docs/A8_EXPANDED_TIMEFRAME_TRADING_STYLE_DESIGN.md`,
`docs/A8B_EXPANDED_TIMEFRAME_FOUNDATION.md`,
`docs/A8C_TRADING_STYLE_RISK_ANALYSIS_V2.md`). Does not implement A9C
(Alpha Vantage `NEWS_SENTIMENT` integration, the `NEWS` strategy,
`risk-v0.3`, `decision-support-analysis-v0.3`, or
`GET /api/v3/analysis/{symbol}`). **Accepting A9B unlocks A9C —
NEWS + Risk/Analysis v3 Integration — as `UNLOCKED / NEXT`** (not yet
implemented); A9 remains `ACTIVE` and is not `DONE` until A9C is
separately implemented, externally reviewed, and accepted.

Starting reviewed HEAD: `242199dea9b7a97088cb1cabc6a7f9741ee66f61` (A9A
`DONE / ACCEPTED`, A9B `UNLOCKED / NEXT` — D119). D120 implemented this
package at head `c8407a83e7c42897096248ee61ca0c2b79369b8d` (CI run
`35585064533` green on both `engine` and `web`). D121 hardened one
external-review finding (P2: `README.md` current-state drift, no
runtime/test change) at head
`c84620a95ac63f90bf19fb2e9953c7371efc701c` (CI run `35586234913` green
on both `engine` and `web`). D122 accepted the implementation on the
D120+D121 evidence at that same head — final external review PASS,
P0=0/P1=0/P2=0.

Starting HEAD: `242199dea9b7a97088cb1cabc6a7f9741ee66f61` (A9A `DONE /
ACCEPTED`, A9B `UNLOCKED / NEXT` — D119), CI run `35581326381` green on
both `engine` and `web`.

## 1. Package architecture

A new, additive, flat sibling package
`services/engine/app/multi_strategy/` (`__init__.py`, `domain.py`,
`models.py`, `errors.py`, `strategies.py`, `router.py`) lives entirely
outside every frozen legacy path (`app.market_data`/`app.features`/
`app.signals`/`app.risk`/`app.backtest`) and outside A8's own
`app.trading_modes` package. It reuses accepted primitives by import
(`app.features.models.FeatureRow`, `app.signals.models.Direction`/
`Contribution`/quality-reason constants, `app.market_data.symbols.
validate_symbol`, `app.trading_modes.domain.validate_timeframe_v2`,
`app.trading_modes.features.FEATURE_VERSION_V2`,
`app.trading_modes.signal.evaluate_signal_v2`) without mutating any of
them. No plugin architecture, strategy-factory pattern, dependency-
injection framework, or abstract base-class hierarchy was introduced —
dispatch is a plain `if`/`elif` chain (`strategies.
evaluate_technical_strategy`), and the only registry is the small
immutable `StrategyFamily -> strategy_version` mapping required by the
accepted design.

## 2. `StrategyFamily` domain

`app/multi_strategy/domain.py` defines `StrategyFamily(StrEnum)` with
exactly `AUTO`/`TREND_FOLLOWING`/`MEAN_REVERSION`/`BREAKOUT`/`NEWS`/
`SYSTEMATIC_QUANT`, kept strictly independent from A8's
`TradingStyle`/`Timeframe` — no compatibility matrix exists.
`validate_strategy_family()` accepts a `StrategyFamily` directly, or a
string normalized by `strip().upper()`, raising
`UnsupportedStrategyFamilyError` for anything else — mirroring A8's
`validate_trading_style()` discipline.

## 3. Immutable strategy versions

Frozen exactly: `TREND_FOLLOWING_VERSION = "trend-following-v0.1"`,
`MEAN_REVERSION_VERSION = "mean-reversion-v0.1"`,
`BREAKOUT_VERSION = "breakout-v0.1"`,
`NEWS_VERSION = "news-event-response-v0.1"`,
`SYSTEMATIC_QUANT_VERSION = "systematic-quant-rules-v0.1"`,
`AUTO_ROUTER_VERSION = "auto-router-v0.1"`. `STRATEGY_VERSIONS` is a
read-only `StrategyFamily -> str` registry exposed as a
`types.MappingProxyType` over a private backing `dict` — `AUTO` is
deliberately excluded (it is routing provenance, never a concrete
evaluator identity). No mutable backing mapping is publicly reachable;
`STRATEGY_VERSIONS[k] = v` raises `TypeError`.

## 4. `StrategyDecision` contract

`app/multi_strategy/models.py` defines the immutable (`frozen=True`)
`StrategyDecision`, reusing `app.signals.models.Direction`/
`Contribution` unmodified (no duplicate enum/model). A
`model_validator(mode="after")` mechanically enforces every accepted
invariant in one pass: `strategy_family` can never be `AUTO`;
`strategy_version` must equal `STRATEGY_VERSIONS[strategy_family]`;
`feature_version` must equal `features-v0.2`; `confidence` is always
`None` (a plain `None`-typed field); `signal_strength` is `None` or in
`0..100`; `NEWS` decisions are fully scoreless (`strategy_score` /
`max_abs_strategy_score` / `signal_strength` all `None`); for scored
technical families `max_abs_strategy_score` must equal the frozen
per-family maximum (`TREND_FOLLOWING=8`/`MEAN_REVERSION=5`/
`BREAKOUT=6`/`SYSTEMATIC_QUANT=6`, itself a `MappingProxyType`-backed
`MAX_ABS_STRATEGY_SCORE`); when `strategy_score` is present,
`abs(strategy_score) <= max_abs_strategy_score` and
`signal_strength == abs(strategy_score) * 100 // max_abs_strategy_score`
exactly; when `strategy_score` is `None` (non-ready), `signal_strength`
must also be `None` while `max_abs_strategy_score` still carries the
family's known maximum.

## 5. Common feature-input discipline

Every technical evaluator in `strategies.py` shares
`_validate_common_contract()` (feature_version == `features-v0.2`,
`validate_symbol`/`validate_timeframe_v2` round-trip exactly — a
resolvable-but-non-canonical value, e.g. lowercase `"btcusdt"`, is
rejected, not silently normalized) and `_require_finite()` (every
numeric field the evaluator actually reads must be non-`None` and
`math.isfinite`; `NaN`/`Infinity` raise `MultiStrategyInputError`, never
silently coerced). A non-ready `FeatureRow` (`is_ready=False`) short-
circuits to a common non-ready `StrategyDecision`
(`direction=NO_TRADE`, `strategy_score=None`, `signal_strength=None`,
`quality_reasons=("FEATURES_NOT_READY",)`, `max_abs_strategy_score`
still the family's frozen maximum) without requiring any warm-up
numeric field to be present.

## 6. `TREND_FOLLOWING` wrapper and parity

`evaluate_trend_following(row)` calls the accepted, unmodified
`app.trading_modes.signal.evaluate_signal_v2(row)` and remaps its
`SignalDecision` into a `StrategyDecision` — `strategy_score =
technical_score`, `max_abs_strategy_score = 8`, `contributions` and
`quality_reasons` carried through unchanged. No scoring logic is
duplicated or ported a second time. `tests/multi_strategy/
test_trend_parity.py` proves exact `model_dump()`-equivalent parity
(direction, score, strength, contributions, quality reasons,
symbol/timeframe/open-time) between the wrapper and
`evaluate_signal_v2()` for ready BUY/SELL/NO_TRADE rows, a non-ready
row, and across all seven v2 timeframes — only
`strategy_version`/`strategy_family`/score-field naming differs.
`trend-following-v0.1` is deliberately a distinct version string from
`trend-baseline-v0.2` even though the underlying evaluation is
identical.

## 7. `MEAN_REVERSION` v0.1

`evaluate_mean_reversion(row)`: regime gate `adx14 >= 20` short-circuits
to a zero-score `NO_TRADE` (`quality_reasons=
("TREND_TOO_STRONG_FOR_MEAN_REVERSION",)`) without computing any
directional contribution. Otherwise, in exact order: (1) `BB_LOW_EXTREME
+2` / `BB_HIGH_EXTREME -2` on `bb_position20` vs. `0.10`/`0.90`; (2)
`RSI_OVERSOLD +2` / `RSI_OVERBOUGHT -2` on `rsi14` vs. `35`/`65`; (3)
`PRICE_BELOW_EMA20 +1` / `PRICE_ABOVE_EMA20 -1` on `close_vs_ema20`.
`strategy_score = sum(contributions)`, `signal_strength = abs(score) *
100 // 5`, `BUY` at `>= +4`, `SELL` at `<= -4`, otherwise `NO_TRADE`
(`SCORE_BELOW_BUY_SELL_THRESHOLD`, reused from `app.signals.models`).
Proven: fully-confirmed bull `= +5` / `BUY` / strength `100`;
fully-confirmed bear `= -5` / `SELL` / strength `100`; regime-gate
zero-score `NO_TRADE`; a partial (+2) score below threshold produces a
deterministic-strength `NO_TRADE`; contribution order is stable.

## 8. `BREAKOUT` v0.1 — symmetric confirmation

`evaluate_breakout(row)`: both `breakout_high20` and `breakdown_low20`
true raises `MultiStrategyInputError`; neither true returns a
zero-score `NO_TRADE` (`NO_BREAKOUT_EVENT`). For a bull breakout, exact
order: `BREAKOUT_HIGH20 +3`, `VOLUME_BREAKOUT_CONFIRM +1` (when
`volume_zscore20 >= 1.0`), `ADX_BREAKOUT_CONFIRM +1` (when `adx14 >=
20`), `DI_BREAKOUT_CONFIRM +1` (when `plus_di14 > minus_di14`) — the
bear breakdown mirrors every sign exactly
(`BREAKDOWN_LOW20 -3`/`VOLUME_BREAKDOWN_CONFIRM -1`/
`ADX_BREAKDOWN_CONFIRM -1`/`DI_BREAKDOWN_CONFIRM -1`), correcting the
asymmetric-scoring risk flagged during A9A design review (D118).
`signal_strength = abs(score) * 100 // 6`, `BUY`/`SELL` at `+4`/`-4`.
Proven: fully-confirmed bull `= +6`, fully-confirmed bear `= -6`;
primary-only `+3`/`-3` is `NO_TRADE`; a threshold-edge `+4` is `BUY`.

## 9. `SYSTEMATIC_QUANT` v0.1

`evaluate_systematic_quant(row)`: six independent factors evaluated in
exact order — `return_3`, `return_12`, `return_24h_equivalent`,
`close_vs_ema50` (each `>0` → `+1` / `<0` → `-1`), `plus_di14` vs.
`minus_di14` (`DI_BULLISH +1` / `DI_BEARISH -1`), `bb_position20` vs.
`0.5` (`BB_ABOVE_MIDLINE +1` / `BB_BELOW_MIDLINE -1`). A tied/zero
factor contributes no `Contribution` row at all (not a zero-score row).
`signal_strength = abs(score) * 100 // 6`, `BUY`/`SELL` at `+4`/`-4`.
Proven: full bull `= +6`, full bear `= -6`, mixed factors produce
`NO_TRADE`, tied factors are provably absent from `contributions`,
threshold behavior and the strength formula hold. Contains no ML, no
model loading, no scikit-learn/XGBoost inference, and no
`services/engine/research/` import — verified both by test assertions
and by a source-text scan in
`tests/multi_strategy/test_strategies.py`.

## 10. `NewsRoutingContext` — provider-neutral boundary

A9B carries no Alpha Vantage knowledge whatsoever. `NewsRoutingStatus`
(`AVAILABLE`/`UNAVAILABLE`) and the frozen `NewsRoutingContext`
(`status`, `eligible_for_auto: bool`, `degradation_reason: str | None`)
are the only NEWS-adjacent artifacts, together with
`StrategyFamily.NEWS`/`NEWS_VERSION`. Invariants: `UNAVAILABLE` requires
`eligible_for_auto=False` and a non-empty `degradation_reason`;
`AVAILABLE` requires `degradation_reason=None` regardless of
`eligible_for_auto` (an available-but-ineligible source is explicitly
valid — it means a news source was available but `NEWS` is not
eligible for `AUTO`, not a provider failure). The future A9C layer
computes this context from real provider data; A9B never sees an Alpha
Vantage payload, article body, `published_at`, `event_id`, or
`news_reaction_return`.

## 11. Deterministic `AUTO` priority

`router.AUTO_PRIORITY` is the immutable tuple `(NEWS, BREAKOUT,
TREND_FOLLOWING, MEAN_REVERSION, SYSTEMATIC_QUANT)` — item assignment
and `.append()` both fail. `route_auto(row, news_context)` is pure and
performs family selection only (never evaluates `NEWS`, never returns a
`StrategyDecision`, never calls a provider): it requires
`features-v0.2`, canonical symbol/timeframe, `row.is_ready == True`
(raising `MultiStrategyInputError` otherwise — insufficient feature
history must be resolved before routing), and finite `volume_zscore20`/
`adx14`/`ema20`/`ema50`/`ema100`/`bb_position20`/`rsi14` plus boolean
breakout flags. Selection, in exact order: (1) `NEWS` if `status ==
AVAILABLE and eligible_for_auto`; (2) `BREAKOUT` if `(breakout_high20
or breakdown_low20) and volume_zscore20 >= 1.0`; (3) `TREND_FOLLOWING`
if `adx14 >= 20` and the EMA stack is strictly ordered either way; (4)
`MEAN_REVERSION` if `adx14 < 20` and a Bollinger+RSI extreme aligns; (5)
`SYSTEMATIC_QUANT` otherwise. No score comparison, no historical
win-rate, no profitability input, no Gemini/ML/A10-A11 data enters
selection.

## 12. Select-once / no post-selection fallback

`tests/multi_strategy/test_router.py::
test_select_once_no_fallback_after_selected_strategy_returns_no_trade`
proves the D118-hardened guarantee mechanically: a row is constructed
where `adx14=20`/a full bullish EMA stack satisfies the
`TREND_FOLLOWING` routing rule, while `evaluate_trend_following()`
evaluated on that same row independently returns `NO_TRADE` (a
threshold-edge `raw_score=+4` reduced to `technical_score=+3` by the
accepted `RSI_LONG_EXTREME_PENALTY` at `rsi14=80`). `route_auto()`
still selects `TREND_FOLLOWING` — nothing in the A9B API surface
re-derives or falls through to `SYSTEMATIC_QUANT` after observing a
concrete evaluator's `NO_TRADE`. `test_router_never_compares_strategy_
scores` further scans `route_auto`'s own source for absence of any
`strategy_score`/`signal_strength`/`evaluate_technical_strategy`
reference.

## 13. Routing audit

`AutoSelectionReason` (`NEWS_ELIGIBLE`/`BREAKOUT_REGIME`/
`TREND_FOLLOWING_REGIME`/`MEAN_REVERSION_REGIME`/
`SYSTEMATIC_QUANT_FALLBACK`), the frozen `RoutingAudit`
(`router_version` fixed to `auto-router-v0.1`, `selection_reason`,
`news_status`, `news_degradation_reason` — `news_degradation_reason`
must be `None` when `news_status == AVAILABLE`), and the frozen
`AutoRoutingDecision` (`requested_strategy_family` must be `AUTO`,
`selected_strategy_family` can never be `AUTO`) carry no performance or
win-rate metric. Manual (non-`AUTO`) evaluator calls never construct an
`AutoRoutingDecision`.

## 14. Manual request call discipline

`evaluate_trend_following`/`evaluate_mean_reversion`/
`evaluate_breakout`/`evaluate_systematic_quant` each take only a
`FeatureRow` — none accepts or requires a `NewsRoutingContext`, since
manual technical evaluation has zero news/provider side effects by
construction. Manual `NEWS` evaluation is not implemented in A9B;
`evaluate_technical_strategy(row, AUTO)` and
`evaluate_technical_strategy(row, NEWS)` both raise
`MultiStrategyInputError` with a message naming the reason (`AUTO` is a
router request; `NEWS` is A9C scope).

## 15. Mechanical policy immutability

`tests/multi_strategy/test_policy_immutability.py` proves: the frozen
Pydantic strategy-config models (`MeanReversionConfig`/
`BreakoutConfig`/`SystematicQuantConfig`, each `model_config =
{"frozen": True}`) reject attribute mutation; `STRATEGY_VERSIONS` and
`MAX_ABS_STRATEGY_SCORE` (both `MappingProxyType`) reject item
assignment; `AUTO_PRIORITY` is a `tuple` and rejects both item
assignment and `.append()`; `NewsRoutingContext`, `StrategyDecision`,
`RoutingAudit`, and `AutoRoutingDecision` are all frozen. No policy
mapping exposes a reachable mutable backing `dict` —
`type(STRATEGY_VERSIONS).__name__ == "mappingproxy"` and neither
mapping has a `__setitem__`.

## 16. Package registration

`services/engine/pyproject.toml`'s `[tool.setuptools] packages` list
gained exactly one entry, `"app.multi_strategy"`, inserted
alphabetically between `"app.market_data"` and `"app.persistence"` — no
other packaging, dependency, or project-version change.
`tests/multi_strategy/test_packaging.py` mirrors the accepted A8B proof
exactly: (1) `pyproject.toml` explicitly lists `app.multi_strategy`;
(2) the installed engine imports `app.multi_strategy` from a subprocess
run with `cwd` outside the repository and `PYTHONPATH` stripped from
the environment — proving the import resolves through the real
installed distribution, not source-tree proximity.

## 17. Test evidence

`tests/multi_strategy/` (`conftest.py`, `test_domain.py`,
`test_models.py`, `test_strategies.py`, `test_trend_parity.py`,
`test_router.py`, `test_policy_immutability.py`,
`test_packaging.py`) — 154 tests, all passing, fully offline and
deterministic. The accepted A8/strategy regression
(`tests/signals`, `tests/trading_modes`,
`tests/api/test_analysis_v2.py` — 355 tests) remains green and
unmodified. The full engine `pytest -q` suite was run once after the
focused suites passed. `ruff check app/multi_strategy
tests/multi_strategy` passes with zero findings.

## 18. Explicit A9C non-scope

A9B does not implement: Alpha Vantage `NEWS_SENTIMENT` HTTP calls, any
`ALPHA_VANTAGE_API_KEY`/base-URL/settings module, article parsing,
`published_at` parsing, deterministic SHA-256 `event_id` generation,
post-publication `news_reaction_return` calculation, the `NEWS`
strategy evaluator, `risk-v0.3`/`RiskDecisionV3`,
`decision-support-analysis-v0.3`, `GET /api/v3/analysis/{symbol}`, any
`app/main.py` change, `ReferenceQuote` wiring for v3, or Gemini/
History/Scanner/backtest/database/frontend changes. `A9C` remains
`LOCKED` after this implementation; `A9` is not `DONE` until A9C is
separately implemented, externally reviewed, and accepted.

## 19. Zero protected-research impact

`R2C = LOCKED / DO NOT RUN`, `Phase 12B = LOCKED / DO NOT RUN`, `2025
MODEL PERFORMANCE = UNCONSUMED`, `2026 EXTERNAL HOLDOUT = UNTOUCHED` —
all preserved exactly. No file under `services/engine/research/` was
read, imported, or modified. Binance live calls = 0, Alpha Vantage
calls = 0, Gemini calls = 0 — every A9B test is offline/deterministic.

## 20. Frozen-path proof

Zero diff against the starting SHA under every frozen legacy path
(`app/trading_modes/`, `app/market_data/`, `app/features/`,
`app/signals/`, `app/risk/`, `app/backtest/`, `app/persistence/`,
`app/reference_quotes/`, `app/api/`, `app/main.py`, `app/config.py`,
`app/__init__.py`, `alembic/`, `research/`, `apps/web/`, `.github/`).
The only accepted existing-file change is the one
`services/engine/pyproject.toml` package-list line. New scope is
confined to `services/engine/app/multi_strategy/` and
`services/engine/tests/multi_strategy/` plus this documentation set.

## 21. D121 external-review hardening (documentation consistency only)

External review of this D120 implementation returned `P0=0`/`P1=0`/
`P2=1`. The executable implementation itself required **no change** —
every package file, test, and the frozen-path diff proof stood as
described in §1–20 above. The sole finding was that `README.md`'s
"Source of truth" block and its "Current phase" A9 sentence still
described the pre-D120 state (pointing at the A9A design-freeze prompt,
calling A9B `UNLOCKED / NEXT` and not yet implemented), while
`CURRENT_PHASE.md`/`docs/ROADMAP.md` already correctly stated A9B
`REVIEW_PENDING`. D121 aligned `README.md` to that canonical state —
pointing at this document, the review checklist, and the implementation
prompt, and stating A9B was implemented in D120 and is
`REVIEW_PENDING` — with zero runtime, test, packaging, or research
change. A9B remains `REVIEW_PENDING`, not accepted; A9C remains
`LOCKED`.

## 22. D122 final acceptance / A9C unlocked

Final external review on the combined D120+D121 evidence returned
**PASS, P0=0/P1=0/P2=0** — no remaining A9B implementation or
documentation blocker. **A9B — Multi-Strategy Core + Deterministic
AUTO Router is accepted as `DONE / ACCEPTED`** on that evidence, at the
accepted head `c84620a95ac63f90bf19fb2e9953c7371efc701c` (D121, CI run
`35586234913` green on both `engine` and `web`; D120 implementation
head `c8407a83e7c42897096248ee61ca0c2b79369b8d`, CI run `35585064533`
green on both `engine` and `web`). D122 is a docs/status-only
acceptance closeout — zero executable/test/pyproject/research/frontend/
CI change; runtime semantics remain exactly those delivered in D120,
unmodified by D121's documentation-only fix. **Accepting A9B unlocks
A9C — NEWS + Risk/Analysis v3 Integration — as `UNLOCKED / NEXT`** (not
yet implemented); A9 remains `ACTIVE` and is not `DONE` until A9C is
separately implemented, externally reviewed, and accepted.
