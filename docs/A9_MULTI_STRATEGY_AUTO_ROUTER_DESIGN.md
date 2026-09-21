# A9 — Multi-Strategy Engine + Deterministic Auto Router — Technical Design (A9A)

Status: **REVIEW_PENDING (A9A, D117).** This is a documentation/architecture
freeze only — zero executable/test/migration/research change. It defines
*how* A9 will be implemented without mutating accepted A8 v2 behavior,
without reopening A0–A8, and without expanding A9A into A9B/A9C
implementation.

Starting reviewed HEAD: `da784cd70e7bececb22c956a4d95a7c4bf9840e0` (A8
DONE / ACCEPTED, A9 UNLOCKED / NEXT — D116).

See `docs/A7_SUPERVISOR_ACCURACY_EXPANSION_SPEC.md` and
`docs/A8_EXPANDED_TIMEFRAME_TRADING_STYLE_DESIGN.md` for the accepted
product contracts this design implements against, and `docs/DECISIONS.md`
D106–D116.

============================================================

## 1. Purpose and scope

A9A freezes the technical design needed to implement A9 — "Multi-Strategy
Engine + Deterministic Auto Router" — safely. It exists to prevent A9 from:

- mutating accepted A8 v2 behavior (`GET /api/v2/analysis/{symbol}`,
  `features-v0.2`, `trend-baseline-v0.2`, `risk-v0.2`,
  `decision-support-analysis-v0.2` all remain byte-for-byte frozen for
  existing callers);
- reopening A0–A8 (all remain `DONE / ACCEPTED` exactly as accepted);
- merging the `StrategyFamily`/`TradingStyle`/`Timeframe` dimensions or
  introducing a compatibility matrix between them;
- silently converting `AUTO` provenance into an executed strategy
  identity;
- consuming protected research (`R2C`, `Phase 12B`, 2025 model
  performance, the 2026 external holdout);
- mixing A9A design with A9B/A9C implementation, or A9B with A9C.

A9A does not implement A9. A9 is not `DONE` until both A9B and A9C
(defined in §17 below) are separately implemented, externally reviewed,
and accepted.

## 2. Accepted baseline this design builds on (never reinterpreted)

A0–A8 are `DONE / ACCEPTED`. A8 froze the v2 product contract
(`docs/A8_EXPANDED_TIMEFRAME_TRADING_STYLE_DESIGN.md`,
`docs/A8C_TRADING_STYLE_RISK_ANALYSIS_V2.md`):

- `Timeframe`: `M1` / `M5` / `M15` / `M30` / `H1` / `H4` / `D1`.
- `TradingStyle`: `SCALPING` / `DAY_TRADE` / `SWING` / `POSITION`,
  independent from `Timeframe`, all 28 combinations valid, no
  compatibility matrix.
- `features-v0.2`, `trend-baseline-v0.2`, `risk-v0.2`,
  `decision-support-analysis-v0.2` — all frozen, reproducible contracts.
- `GET /api/v2/analysis/{symbol}` — the accepted v2 HTTP boundary,
  reusing `app.reference_quotes.ReferenceQuoteService`/
  `BinanceReferenceQuoteProvider` as the sole authoritative reference-
  entry source.

A9 does **not** own: historical win-rate evaluation (A10);
`backtest-v0.2`; forward signal lifecycle/outcomes (A11); persistence
(A11); Performance analytics/UI (A12); frontend strategy selector;
Scanner v2; background scheduler; notification delivery; auth;
caching/rate limiting; provider SLA/failover; Gemini strategy selection;
ML inference; R2B model deployment. All of those remain A10+ or outside
the accepted product plan.

## 3. Core architectural rule: A8 v2 is now frozen

A8 is `DONE / ACCEPTED`. A9 does not design around mutating the semantic
contract of `GET /api/v2/analysis/{symbol}`, or changing the accepted
meanings of `features-v0.2`, `trend-baseline-v0.2`, `risk-v0.2`,
`decision-support-analysis-v0.2`. The accepted A8 implementation must
remain reproducible.

**Architecture decision:** A9's implementation lives in a new,
separately-versioned product-track sibling package:

```
services/engine/app/multi_strategy/
```

This mirrors the precedent A8's own design already established for
`app/trading_modes/` beside the frozen legacy paths, and A3B's precedent
for `app/explanations/`. `app/multi_strategy/` is new, additive, and
outside `app/trading_modes/`'s own frozen v2 contract.

Future A9 modules may **reuse by import** accepted A8 primitives where
their semantics remain exactly correct — e.g. `TradingStyle`,
`validate_timeframe_v2`, `validate_trading_style`
(`app.trading_modes.domain`), `calculate_features_v2`
(`app.trading_modes.features`), `evaluate_signal_v2`
(`app.trading_modes.signal`), the accepted immutable `RISK_V0_1`/style-
horizon policy shapes, `ReferenceQuoteService`/
`BinanceReferenceQuoteProvider` (`app.reference_quotes`). A9 must not
copy or rewrite stable feature acquisition unnecessarily, and must not
mutate any accepted A8 module.

## 4. Strategy family domain

Frozen exactly:

```
StrategyFamily:
    AUTO
    TREND_FOLLOWING
    MEAN_REVERSION
    BREAKOUT
    NEWS
    SYSTEMATIC_QUANT
```

`TradingStyle` (`SCALPING`/`DAY_TRADE`/`SWING`/`POSITION`) and primary
`Timeframe` (`M1`/`M5`/`M15`/`M30`/`H1`/`H4`/`D1`) remain separate
dimensions, exactly as accepted by A8 — never merged with
`StrategyFamily`. Every `StrategyFamily` is valid with every accepted
Style × Timeframe configuration. No StrategyFamily/Style/Timeframe
compatibility matrix exists.

## 5. Requested vs. selected strategy

A9 freezes two distinct identities to remove ambiguity around `AUTO`:

```
requested_strategy_family
selected_strategy_family
```

- **Manual request:** `requested_strategy_family == selected_strategy_family`
  (e.g. requested `BREAKOUT` → selected `BREAKOUT`).
- **`AUTO` request:** `requested_strategy_family = AUTO`,
  `selected_strategy_family` = one concrete family chosen by the router.
- `selected_strategy_family` **must never equal `AUTO`**. The selected
  concrete family is the strategy identity later consumed by A10/A11/A12
  performance attribution. `AUTO` itself is routing provenance, not the
  executed strategy family.

## 6. Version identities

Frozen future A9 version identities:

```
TREND_FOLLOWING_VERSION       = "trend-following-v0.1"
MEAN_REVERSION_VERSION        = "mean-reversion-v0.1"
BREAKOUT_VERSION              = "breakout-v0.1"
NEWS_VERSION                  = "news-event-response-v0.1"
SYSTEMATIC_QUANT_VERSION      = "systematic-quant-rules-v0.1"
AUTO_ROUTER_VERSION           = "auto-router-v0.1"

RISK_VERSION_V3                = "risk-v0.3"
ANALYSIS_VERSION_V3            = "decision-support-analysis-v0.3"
```

`feature_version` remains `"features-v0.2"` — A9 reuses `features-v0.2`
unmodified; there is no `features-v0.3`. None of these identities are an
ML model version, a probability model, a calibrated confidence, or a
profitability model.

## 7. Common strategy decision model

Frozen future `StrategyDecision` (conceptual — the exact
implementation-time class name/module may vary within A9B):

```
StrategyDecision:
    # identity
    strategy_family: StrategyFamily
    strategy_version: str
    feature_version: str
    symbol: str
    timeframe: str
    analysis_open_time: datetime

    # decision
    direction: Direction
    strategy_score: int | None
    max_abs_strategy_score: int
    signal_strength: int | None
    confidence: None

    # audit
    contributions: tuple[...]
    quality_reasons: tuple[str, ...]
```

Rules: `confidence` remains `None`. `signal_strength` is never a
probability. Each strategy family may use its own score scale
(`max_abs_strategy_score` varies by family — see §8–§11). AUTO routing
must never compare raw scores between strategies — different families'
score scales are not comparable. AUTO routing uses explicit deterministic
regime rules (§16), never "whichever strategy has the numerically largest
score."

## 8. TREND_FOLLOWING v0.1

`TREND_FOLLOWING v0.1` is the family-form compatibility wrapper around
the accepted `trend-baseline-v0.2`. It does not redesign or retune its
scoring. The future A9B implementation must call/reuse the accepted
`evaluate_signal_v2()` behavior (`app.trading_modes.signal`) and map its
result into the A9 `StrategyDecision` contract — mechanically preserving
`direction`, technical score semantics, `signal_strength`,
`contributions`, and `quality_reasons` for identical input. This provides
a clean `StrategyFamily` identity without rewriting A8's accepted
evaluator.

## 9. MEAN_REVERSION v0.1 policy

Frozen deterministic product-policy baseline:

**Regime gate:** `adx14 < 20`.

**Directional contributions:**

```
bb_position20 <= 0.10  -> BB_LOW_EXTREME     = +2
bb_position20 >= 0.90  -> BB_HIGH_EXTREME    = -2
rsi14 <= 35             -> RSI_OVERSOLD       = +2
rsi14 >= 65             -> RSI_OVERBOUGHT     = -2
close_vs_ema20 < 0      -> PRICE_BELOW_EMA20  = +1
close_vs_ema20 > 0      -> PRICE_ABOVE_EMA20  = -1
```

Maximum absolute score: `5`. `BUY` when `score >= +4`; `SELL` when
`score <= -4`; otherwise `NO_TRADE`. If `adx14 >= 20`: `NO_TRADE` with a
stable reason indicating trend strength is too high for the mean-
reversion baseline (e.g. `TREND_TOO_STRONG_FOR_MEAN_REVERSION`). These
thresholds are initial deterministic VSignal product policy, **not**
claims of optimality — A10 will measure them honestly later.

## 10. BREAKOUT v0.1 policy

Frozen deterministic baseline:

**Primary directional event:** `breakout_high20` → `+3`;
`breakdown_low20` → `-3`. If both are true simultaneously: invalid
strategy input / invariant failure (mirrors A8's `trend-baseline-v0.2`
`breakout_high20 and breakdown_low20` guard).

**Confirmation in the breakout direction:**

```
volume_zscore20 >= 1.0        -> +1
adx14 >= 20                    -> +1
bull breakout, plus_di14 > minus_di14  -> +1
bear breakdown, minus_di14 > plus_di14 -> -1
```

Maximum absolute score: `6`. `BUY` when `score >= +4`; `SELL` when
`score <= -4`; otherwise `NO_TRADE`. Without a primary breakout/breakdown
event: `NO_TRADE`. No future-candle confirmation.

## 11. SYSTEMATIC_QUANT v0.1 policy

`SYSTEMATIC_QUANT` is explicitly deterministic/rules-based. It is **not**
R2B, XGBoost production inference, an ML signal, a calibrated
probability, or validated quant alpha.

Frozen six equal-weight directional factors:

```
return_3 > 0                 -> +1   return_3 < 0                 -> -1
return_12 > 0                -> +1   return_12 < 0                -> -1
return_24h_equivalent > 0    -> +1   return_24h_equivalent < 0    -> -1
close_vs_ema50 > 0            -> +1   close_vs_ema50 < 0            -> -1
plus_di14 > minus_di14        -> +1   minus_di14 > plus_di14        -> -1
bb_position20 > 0.5           -> +1   bb_position20 < 0.5           -> -1
```

Ties contribute zero. Maximum absolute score: `6`. `BUY` when
`score >= +4`; `SELL` when `score <= -4`; otherwise `NO_TRADE`. This is a
transparent multi-factor rule set only — no model, no training, no
inference.

## 12. NEWS v0.1 — provider boundary

A7 requires authoritative structured news/event data for `NEWS`. The
initial concrete provider candidate is frozen as **Alpha Vantage
`NEWS_SENTIMENT`** — its documentation establishes cryptocurrency
coverage, crypto ticker filtering (e.g. `CRYPTO:BTC`), `time_from`/
`time_to` filtering, latest/relevance sorting, and API-key
authentication. A9 must not assume an unlimited free quota — the
standard free service is currently documented as limited to 25 API
requests/day, so provider unavailability/rate-limit must be a normal,
explicit product state.

Gemini/any LLM must **not** be used to invent events, decide whether an
event exists, invent timestamps, invent source/relevance, or determine
authoritative event facts. `NEWS v0.1` deliberately does **not** use
provider sentiment as its direction authority: the provider supplies
authoritative event existence/time/source/relevance; market reaction from
VSignal's own trusted features supplies direction (§15).

## 13. NEWS symbol mapping

Frozen initial product mapping (server-owned; the browser/client never
sends an Alpha Vantage ticker):

```
BTCUSDT -> CRYPTO:BTC
ETHUSDT -> CRYPTO:ETH
BNBUSDT -> CRYPTO:BNB
SOLUSDT -> CRYPTO:SOL
```

## 14. NEWS event model

Frozen normalized internal event concept, at minimum:

```
event_id
symbol
provider
source
title
url
published_at
fetched_at
```

`event_id` must be deterministic from stable provider-owned article
identity fields. A9 does not persist events, does not add a DB
migration, does not copy/store full article bodies, and performs no LLM
summarization.

## 15. NEWS freshness + direction policy

Frozen:

```
NEWS_LOOKBACK_SECONDS = 21600   # 6 hours
```

A news item is eligible only when `reference_time - 6h <= published_at
<= reference_time`. No future-dated article may become authoritative.

- **Successful provider response but no fresh relevant item:** `NEWS` is
  `AVAILABLE` but returns `NO_TRADE` with `NO_FRESH_RELEVANT_NEWS`.
- **Provider/key/rate-limit/transport/parser unavailability:** `NEWS`
  strategy evaluation is explicitly `UNAVAILABLE`. Provider
  unavailability must never be silently converted into `NO_TRADE`.

Directional NEWS setup requires **both**:

```
volume_zscore20 >= 1.0
AND
abs(return_1) >= 0.5 * atr14_pct
```

If confirmed: `return_1 > 0` → `BUY`; `return_1 < 0` → `SELL`. Otherwise:
`NO_TRADE` with `NEWS_WITHOUT_MARKET_REACTION_CONFIRMATION`. Provider
sentiment is not used to decide `BUY`/`SELL` in v0.1.

## 16. AUTO router v0.1

`AUTO` is deterministic and server-owned. No LLM/Gemini. No performance/
win-rate lookup. No A10/A11 data.

Frozen deterministic priority:

1. **NEWS** — only if fresh authoritative news exists AND the NEWS
   market-reaction rule (§15) is directionally confirmed.
2. **BREAKOUT** — if `breakout_high20` or `breakdown_low20` is true AND
   `volume_zscore20 >= 1.0`.
3. **TREND_FOLLOWING** — if `adx14 >= 20` AND a full EMA stack exists
   (`ema20 > ema50 > ema100` OR `ema20 < ema50 < ema100`).
4. **MEAN_REVERSION** — if `adx14 < 20` AND (`bb_position20 <= 0.10 and
   rsi14 <= 35`) OR (`bb_position20 >= 0.90 and rsi14 >= 65`).
5. **SYSTEMATIC_QUANT** — deterministic fallback.

`AUTO` does not compare strategy scores and does not claim to choose
"the most profitable strategy." It routes by frozen observable regime
rules only. If NEWS data is unavailable, the router skips NEWS
eligibility and continues the technical routing chain — that
degradation is recorded in routing audit metadata (§20).

## 17. NEWS call discipline

Manual requests for `TREND_FOLLOWING`/`MEAN_REVERSION`/`BREAKOUT`/
`SYSTEMATIC_QUANT` must cause **zero** news-provider calls. A manual
`NEWS` request requires the news provider. `AUTO` may consult the news
provider to determine NEWS eligibility; if the news provider is
unavailable/rate-limited/misconfigured, `AUTO` continues deterministically
through the technical families — `AUTO` itself remains available.

## 18. risk-v0.3

A8's `risk-v0.2` is accepted and strategy-version-specific; it is not
mutated. A9 therefore needs a separately-versioned `risk-v0.3`, preserving
exactly the accepted risk geometry: `0.25 ATR` structure buffer, `1.25
ATR` minimum stop, `3.0 ATR` maximum stop, `TP1=2R`/`TP2=3R`/`TP3=4R` —
reusing the immutable accepted `RiskConfig`/`RISK_V0_1` and the accepted
immutable A8 style-horizon mapping (`app.trading_modes.risk`'s
`STYLE_HORIZON_SECONDS`) without retuning.

`RiskDecisionV3` must additionally preserve the concrete
`strategy_family`/`strategy_version` used to generate the directional
decision (beyond the fields `RiskDecisionV2` already carries —
`trading_style`, `holding_horizon_seconds`, `expires_at`, etc.).
`TradingStyle` remains explicit and independent from `Timeframe`. A future
`TREND_FOLLOWING` parity test against A8 `risk-v0.2` for equivalent
inputs is required, mirroring A8C's own v0.1 parity gate.

## 19. analysis-v0.3

`GET /api/v2/analysis/{symbol}` is not mutated. Frozen future new
endpoint:

```
GET /api/v3/analysis/{symbol}
```

Required query inputs: `timeframe`, `trading_style`, `strategy_family`.
No client-authored feature values, signal scores, news ticker, news
event, entry, stop, TP, strategy version, risk version, or router
decision is ever accepted from the request and trusted as fact.

Frozen provenance:

```
contract_version = "decision-support-analysis-v0.3"
feature_version  = "features-v0.2"
risk_version     = "risk-v0.3"
strategy_version = <the selected concrete strategy evaluator version>
```

For `AUTO` requests, additionally return `router_version =
"auto-router-v0.1"`. For a manual strategy request, `router_version =
None`.

## 20. analysis-v0.3 product identity

Frozen top-level authoritative identity:

```
trading_style
requested_strategy_family
selected_strategy_family
```

`selected_strategy_family` is always a concrete family, never `AUTO`,
when an evaluation is available.

A new top-level surface, `strategy_analysis`, is introduced rather than
falsely calling every family's result `technical_analysis` (that name
stays scoped to the accepted v1/v2 trend-following-only surfaces). It
carries: availability/status; direction; strategy score/scale when
applicable; `signal_strength`; contributions; quality reasons; routing
metadata when `AUTO` was requested; and normalized news evidence metadata
when `NEWS` participated (either as the manual request or via `AUTO`
eligibility). `market_overview` continues to use the accepted A8
`features-v0.2` seven-timeframe market acquisition unchanged.

## 21. NEWS / strategy unavailability

Frozen separate concepts: `NO_TRADE` `!=` `STRATEGY_UNAVAILABLE`. A valid
NEWS evaluation with no qualifying setup may be `NO_TRADE`. A missing/
unusable required authoritative news provider means NEWS is
`UNAVAILABLE`.

For a manual NEWS request that is unavailable: deterministic market
overview still succeeds; `strategy_analysis` explicitly says unavailable;
no strategy decision is fabricated; no risk decision is fabricated.

For `AUTO`: NEWS unavailable does not make `AUTO` unavailable — the
router records the news degradation and selects from the remaining
technical families (§16, §17).

## 22. Reference quote

A9 continues to reuse the accepted `app.reference_quotes.ReferenceQuoteService`/
`BinanceReferenceQuoteProvider` — no new entry-price provider, no
candle-close fallback, no AI-derived entry. Risk is evaluated only after
an available concrete strategy decision exists. `ReferenceQuote` absence
degrades only the risk scenario, exactly as already established by A8.

## 23. A9 configuration boundary

The accepted legacy `services/engine/app/config.py` is not modified for
Alpha Vantage configuration. The future A9 implementation owns
package-local settings under `app/multi_strategy/` for server-only
values such as `ALPHA_VANTAGE_API_KEY`/`ALPHA_VANTAGE_BASE_URL`. Default
base URL: `https://www.alphavantage.co/query`. The API key is optional
at process startup — a missing key means NEWS unavailable, not engine
startup failure. Tests must never depend on a real key.

## 24. Future package

Frozen the new package: `services/engine/app/multi_strategy/`, kept
reasonably flat. Proposed logical ownership:

```
domain.py
models.py
strategies.py
router.py
```

A9C may add: `news.py`, `news_provider.py`, `settings.py`, `risk.py`,
`analysis.py`. Exact filenames may be adjusted during implementation
review if a smaller layout is clearer, but ownership boundaries must not
change. The package must be registered using the repository's existing
explicit setuptools package configuration
(`services/engine/pyproject.toml`'s `[tool.setuptools] packages` list) —
mirroring A8B's own `app.trading_modes` registration.

## 25. A9 implementation slices

Frozen into two bounded implementation slices. A9 is not `DONE` until
both are separately implemented, externally reviewed, and accepted.

### A9B — Multi-Strategy Core + AUTO Router

Owns:

- `app/multi_strategy` package foundation;
- `StrategyFamily`;
- `StrategyDecision` model;
- `TREND_FOLLOWING` wrapper/parity;
- `MEAN_REVERSION`;
- `BREAKOUT`;
- `SYSTEMATIC_QUANT`;
- deterministic `AUTO` router;
- optional synthetic News routing context interface (for testing router
  behavior under a NEWS-unavailable/NEWS-eligible condition without a
  concrete provider);
- package registration;
- deterministic offline tests.

Does **not** own: concrete Alpha Vantage traffic; the `analysis-v0.3`
HTTP route; `risk-v0.3`; a live provider smoke; frontend.

### A9C — NEWS + Risk/Analysis v3 Integration

Owns:

- the normalized news event model;
- the Alpha Vantage `NEWS_SENTIMENT` adapter;
- package-local news settings;
- the `NEWS` strategy;
- `AUTO` integration with real provider context;
- `risk-v0.3`;
- `decision-support-analysis-v0.3`;
- `GET /api/v3/analysis/{symbol}`;
- server-side provider composition;
- a v2 regression proof;
- a controlled real-provider smoke before final NEWS acceptance.

Does **not** own: A10 historical evaluation; A11 forward
lifecycle/persistence; A12 Performance analytics/UI; frontend strategy
selector.

## 26. Live provider acceptance

- **A9A** (this design): Alpha Vantage calls = 0.
- **A9B**: Alpha Vantage calls = 0.
- **A9C implementation tests**: Alpha Vantage calls = 0.
- **Before final A9C acceptance**: require ONE controlled live Alpha
  Vantage `NEWS_SENTIMENT` smoke using the real concrete provider and a
  server-owned API key. The smoke is integration evidence only — it must
  not be interpreted as strategy performance evidence, profitability
  evidence, or provider SLA evidence. If no usable API key exists, the
  smoke must not be faked and concrete-provider acceptance must not be
  claimed.

## 27. Explicit non-scope

A9 does **not** own: historical win-rate evaluation; A10 `backtest-v0.2`;
forward signal lifecycle/outcomes; A11 persistence; Performance
analytics/UI; frontend strategy selector; Scanner v2; background
scheduler; notification delivery; auth; caching/rate limiting; provider
SLA/failover; Gemini strategy selection; ML inference; R2B model
deployment. These remain A10–A14 or outside the accepted product plan.

## 28. Protected research

Preserved exactly, unchanged by this design:

```
R2C = LOCKED / DO NOT RUN
Phase 12B = LOCKED / DO NOT RUN
2025 MODEL PERFORMANCE = UNCONSUMED
2026 EXTERNAL HOLDOUT = UNTOUCHED
```

`SYSTEMATIC_QUANT` must not import `services/engine/research/` or any
frozen model artifact. No strategy may claim evidence from R2B. A9A read
no protected research result.

## 29. Status after this design freeze

```
A0-A8: DONE / ACCEPTED
A9:    ACTIVE
A9A:   REVIEW_PENDING
A9B:   LOCKED pending A9A acceptance
A9C:   LOCKED pending A9B acceptance
A10-A14: LOCKED / FUTURE
```

A9 and A9A are not marked accepted by this document. Acceptance requires
a separate external-review closeout, exactly as A8A's D109→D110→D111
pattern.
