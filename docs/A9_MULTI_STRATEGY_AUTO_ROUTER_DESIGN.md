# A9 — Multi-Strategy Engine + Deterministic Auto Router — Technical Design (A9A)

Status: **DONE / ACCEPTED (A9A, D119).** Designed (D117), externally
reviewed and hardened (D118), then **accepted** on that combined evidence
(D119) — no remaining P0/P1/P2 A9A design blocker was found. This is a
documentation/architecture freeze only — zero executable/test/migration/
research change. It defines *how* A9 will be implemented without mutating
accepted A8 v2 behavior, without reopening A0–A8, and without expanding
A9A into A9B/A9C implementation. D118 closed six external-review findings
(four P1, two P2 — see the annotations throughout this document) with no
change to the overall shape of the design, only precision/correctness
fixes. **Accepting A9A unlocks A9B — Multi-Strategy Core + AUTO Router**,
now `UNLOCKED / NEXT` (not yet implemented); A9C remains `LOCKED` pending
A9B's own acceptance.

Starting reviewed HEAD: `da784cd70e7bececb22c956a4d95a7c4bf9840e0` (A8
DONE / ACCEPTED, A9 UNLOCKED / NEXT — D116). D118 hardened this design on
top of D117's `f902456a60848ec97d9d60b3a2f6e5075dcc6fc5`. D119 accepted
the design on the D117+D118 evidence at head
`1209040138471a167827059402bf871a7ef98628`, CI run `35579943712` green on
both `engine` and `web`.

See `docs/A7_SUPERVISOR_ACCURACY_EXPANSION_SPEC.md` and
`docs/A8_EXPANDED_TIMEFRAME_TRADING_STYLE_DESIGN.md` for the accepted
product contracts this design implements against, and `docs/DECISIONS.md`
D106–D118.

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
(defined in §26 below) are separately implemented, externally reviewed,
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

**Hardened (D118, §11 unavailable semantics)** — see §23 for the
frozen behavior when the manually-requested family's evaluation is
itself unavailable (NEWS only): the requested/selected identity does not
change merely because evaluation was unavailable.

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
    max_abs_strategy_score: int | None
    signal_strength: int | None
    confidence: None

    # audit
    contributions: tuple[...]
    quality_reasons: tuple[str, ...]
```

**Hardened (D118, Finding P1 — score/strength semantics).**
`max_abs_strategy_score` is `int | None` (not always `int`) because
`NEWS` is intentionally scoreless (see below). Each strategy family may
use its own score scale — different families' score scales are not
comparable, and `AUTO` routing must never compare raw scores between
strategies (it uses explicit deterministic regime rules instead — §17).

**For every scored, feature-ready strategy** (`TREND_FOLLOWING`,
`MEAN_REVERSION`, `BREAKOUT`, `SYSTEMATIC_QUANT`):

```
signal_strength = abs(strategy_score) * 100 // max_abs_strategy_score
```

This is deterministic score normalization only — it is **not**
probability or historical confidence. A fully-evaluated `NO_TRADE` may
still carry its computed `strategy_score` and `signal_strength`,
consistent with accepted A8 behavior (`trend-baseline-v0.2` itself
computes `signal_strength` even for a `NO_TRADE` row whose score simply
fell short of the BUY/SELL threshold).

Frozen `max_abs_strategy_score` per family:

```
TREND_FOLLOWING:   8   (inherited from trend-baseline-v0.2's
                        max_abs_directional_score; strategy_score =
                        the accepted trend-baseline-v0.2 technical_score)
MEAN_REVERSION:    5
BREAKOUT:          6
SYSTEMATIC_QUANT:  6
```

**For a non-ready `FeatureRow`:**

```
direction = NO_TRADE
strategy_score = None
signal_strength = None
quality_reasons includes FEATURES_NOT_READY
```

**`NEWS v0.1` is intentionally scoreless:**

```
strategy_score = None
max_abs_strategy_score = None
signal_strength = None
confidence = None
```

A directional NEWS setup must **not** be assigned an invented 100%
(or any) strength value — NEWS confirmation is a binary
gate (§20), not a magnitude.

`confidence` remains `None` for every family, always.

## 8. Common input discipline

**Hardened (D118, Finding — common input discipline, explicit).** Every
A9 strategy evaluator freezes the same input contract:

- `feature_version` must equal `"features-v0.2"`;
- symbol must be the canonical accepted symbol (reused
  `app.market_data.symbols.validate_symbol`);
- timeframe must be the canonical A8 v2 timeframe (reused
  `app.trading_modes.domain.validate_timeframe_v2`);
- the `FeatureRow` identity remains server-owned — no client-authored
  feature values are ever accepted as fact;
- required numeric inputs must be finite (mirroring `trend-baseline-v0.2`'s
  own finite-field discipline);
- a non-ready `FeatureRow` follows the §7 non-ready semantics exactly
  (`NO_TRADE`, `strategy_score = None`, `signal_strength = None`,
  `FEATURES_NOT_READY` in `quality_reasons`).

`TREND_FOLLOWING` continues to inherit the accepted `evaluate_signal_v2()`
evaluator's exact behavior unmodified (§9).

## 9. TREND_FOLLOWING v0.1

`TREND_FOLLOWING v0.1` is the family-form compatibility wrapper around
the accepted `trend-baseline-v0.2`. It does not redesign or retune its
scoring. The future A9B implementation must call/reuse the accepted
`evaluate_signal_v2()` behavior (`app.trading_modes.signal`) and map its
result into the A9 `StrategyDecision` contract — mechanically preserving
`direction`, `strategy_score` (= the accepted `technical_score`),
`max_abs_strategy_score = 8`, `signal_strength`, `contributions`, and
`quality_reasons` for identical input. This provides a clean
`StrategyFamily` identity without rewriting A8's accepted evaluator.

## 10. MEAN_REVERSION v0.1 policy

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

## 11. BREAKOUT v0.1 policy

**Hardened (D118, Finding P1 — score symmetry).** The original D117
confirmation scoring gave positive volume/ADX confirmation regardless of
breakout direction, which pulled a strongly-confirmed bearish breakdown
toward zero instead of toward `-6`. Corrected and frozen:

**Primary directional event:** `breakout_high20` → `+3`;
`breakdown_low20` → `-3`. If both are true simultaneously: invalid
strategy input / invariant failure (mirrors A8's `trend-baseline-v0.2`
`breakout_high20 and breakdown_low20` guard).

**Directional confirmation (bull breakout):**

```
breakout_high20                        = +3
volume_zscore20 >= 1.0                 = +1
adx14 >= 20                            = +1
plus_di14 > minus_di14                 = +1
```

**Directional confirmation (bear breakdown):**

```
breakdown_low20                        = -3
volume_zscore20 >= 1.0                 = -1
adx14 >= 20                            = -1
minus_di14 > plus_di14                 = -1
```

Maximum absolute score: `6` (unchanged). `BUY` when `score >= +4`;
`SELL` when `score <= -4`; otherwise `NO_TRADE`. Without a primary
breakout/breakdown event: `NO_TRADE`. No future-candle confirmation.

A future A9B test must prove a fully-confirmed bull breakout scores
exactly `+6` and a fully-confirmed bear breakdown scores exactly `-6`
(volume + ADX + DI all confirming in the same direction as the primary
event).

## 12. SYSTEMATIC_QUANT v0.1 policy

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
inference. Must not import `services/engine/research/` or any frozen
model artifact (§27).

## 13. NEWS v0.1 — provider boundary

A7 requires authoritative structured news/event data for `NEWS`. The
initial concrete provider candidate is frozen as **Alpha Vantage
`NEWS_SENTIMENT`** — its documentation establishes cryptocurrency
coverage, crypto ticker filtering (e.g. `CRYPTO:BTC`), `time_from`/
`time_to` filtering, `LATEST`/`EARLIEST`/`RELEVANCE` sorting, and API-key
authentication. A9 must not assume an unlimited free quota — the
standard usage limit is currently documented as 25 API requests/day.
Treat that limit as an operational constraint, not a permanent product
guarantee — do not claim unlimited/free production capacity. Provider
unavailability/rate-limit must be a normal, explicit product state.

Gemini/any LLM must **not** be used to invent events, decide whether an
event exists, invent timestamps, invent source/relevance, or determine
authoritative event facts. `NEWS v0.1` deliberately does **not** use
provider sentiment as its direction authority: the provider supplies
authoritative event existence/time/source/relevance; a server-owned
post-publication market-reaction calculation from VSignal's own trusted
candles supplies direction (§16).

## 14. NEWS symbol mapping

Frozen initial product mapping (server-owned; the browser/client never
sends an Alpha Vantage ticker):

```
BTCUSDT -> CRYPTO:BTC
ETHUSDT -> CRYPTO:ETH
BNBUSDT -> CRYPTO:BNB
SOLUSDT -> CRYPTO:SOL
```

## 15. NEWS event model, identity, and candidate selection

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

`published_at` means the provider-reported **article publication time**
only — it is **not** interpreted as the timestamp the underlying
economic event actually occurred (§16 makes this distinction load-
bearing). A9 does not persist events, does not add a DB migration, does
not copy/store full article bodies, and performs no LLM summarization.

**Hardened (D118, Finding P2 — item identity/selection).** An
authoritative normalized item requires valid, non-empty `source`,
`title`, `url`, and `published_at`. Frozen deterministic event/article
identity:

```
event_id = SHA-256 over the exact canonical UTF-8 material:

"alpha-vantage-news-v0.1\n"
+ symbol + "\n"
+ trimmed provider URL + "\n"
+ published_at normalized to UTC ISO-8601
```

No `hash()`, no random UUID — `event_id` must be reproducible from the
same provider article across separate fetches.

**Candidate selection** when multiple eligible fresh items exist for one
evaluation: select the item with the greatest `published_at`. If
`published_at` ties, select the lexicographically smallest `event_id`.
Provider response array order must never become authoritative. The
underlying event's real-world occurrence timestamp is never inferred —
only the provider's own `published_at` is used.

## 16. NEWS freshness + post-publication reaction policy

Frozen:

```
NEWS_LOOKBACK_SECONDS = 21600   # 6 hours
```

A news item is eligible for consideration only when `reference_time - 6h
<= published_at <= reference_time`. No future-dated article may become
authoritative. This 6-hour window is **discovery/freshness only** — it
governs which articles are even considered, not how direction is
determined.

- **Successful provider response but no fresh relevant item:** `NEWS` is
  `AVAILABLE` but returns `NO_TRADE` with `NO_FRESH_RELEVANT_NEWS`.
- **Provider/key/rate-limit/transport/parser unavailability:** `NEWS`
  strategy evaluation is explicitly `UNAVAILABLE`. Provider
  unavailability must never be silently converted into `NO_TRADE`.

**Hardened (D118, Finding P1 — temporal/causal alignment).** The
original D117 policy used the latest `FeatureRow`'s `return_1` directly
as "reaction to news," which can attribute a price move that occurred
*before* article publication to that article — especially on `H4`/`D1`
where one candle spans hours. Corrected and frozen: a NEWS directional
evaluation computes a separate, server-owned, post-publication market-
reaction return from trusted A8 candles, never from `return_1` directly.

1. Let `analysis_candle` be the latest authoritative closed primary-TF
   candle used by the analysis.
2. If `published_at >= analysis_candle.close_time`: there is not yet
   closed post-publication evidence. NEWS remains `AVAILABLE` but
   returns `NO_TRADE` with `NEWS_AWAITING_POST_PUBLICATION_CANDLE`.
3. Otherwise, find the latest authoritative closed candle in the trusted
   acquired history whose `close_time <= published_at`. Call its close
   `reaction_anchor_close`.
4. If no such anchor candle exists in the trusted acquired history:
   NEWS remains `AVAILABLE` but returns `NO_TRADE` with
   `INSUFFICIENT_NEWS_REACTION_HISTORY`.
5. Compute:

```
news_reaction_return = analysis_candle.close / reaction_anchor_close - 1
```

No future candle may ever be read to compute this value.

Directional NEWS confirmation requires **both**:

```
volume_zscore20 >= 1.0
AND
abs(news_reaction_return) >= 0.5 * atr14_pct
```

If confirmed: `news_reaction_return > 0` → `BUY`; `news_reaction_return <
0` → `SELL`. Otherwise: `NO_TRADE` with
`NEWS_WITHOUT_MARKET_REACTION_CONFIRMATION`. Provider sentiment is not
used to decide `BUY`/`SELL` in v0.1.

This is a deterministic **post-publication market-move** rule — it is
explicitly documented as *not* proof that the article caused the move,
only that a qualifying market move occurred after the article's reported
publication time.

## 17. AUTO router v0.1

`AUTO` is deterministic and server-owned. No LLM/Gemini. No performance/
win-rate lookup. No A10/A11 data.

Frozen deterministic priority:

1. **NEWS** — only if fresh authoritative news exists AND the NEWS
   post-publication market-reaction rule (§16) is directionally
   confirmed.
2. **BREAKOUT** — if `breakout_high20` or `breakdown_low20` is true AND
   `volume_zscore20 >= 1.0`.
3. **TREND_FOLLOWING** — if `adx14 >= 20` AND a full EMA stack exists
   (`ema20 > ema50 > ema100` OR `ema20 < ema50 < ema100`).
4. **MEAN_REVERSION** — if `adx14 < 20` AND (`bb_position20 <= 0.10 and
   rsi14 <= 35`) OR (`bb_position20 >= 0.90 and rsi14 >= 65`).
5. **SYSTEMATIC_QUANT** — deterministic fallback.

`AUTO` does not compare strategy scores and does not claim to choose
"the most profitable strategy." It routes by frozen observable regime
rules only.

**Hardened (D118, Finding P1 — post-selection semantics).** `AUTO`
routing is a **family selection** step, not a search for an actionable
result. Frozen exact behavior:

- apply the router priority list above once;
- choose exactly one concrete strategy family;
- evaluate that selected family once;
- return that family's result — **even if it is `NO_TRADE`**.

If the selected evaluator returns `NO_TRADE`, `AUTO` also returns
`NO_TRADE` under that selected concrete family. `AUTO` must **not** fall
through to the next lower-priority family merely because the selected
evaluator returned `NO_TRADE`. This prevents `AUTO` from silently
cherry-picking an actionable result across families and keeps future
A10/A11 attribution deterministic.

The **one** pre-selection exception remains: if the NEWS provider is
unavailable, NEWS is simply not eligible for the priority check (step 1
above is skipped entirely, not "selected then found NO_TRADE") — the
router records that degradation (§18) and proceeds to evaluate priority
step 2 onward normally. `SYSTEMATIC_QUANT` remains the deterministic
final selected fallback and may itself return `NO_TRADE` — that is a
completed selection, not a further fallback.

If NEWS data is unavailable, the router skips NEWS eligibility and
continues the technical routing chain — that degradation is recorded in
routing audit metadata (§18).

## 18. Routing audit contract

**Hardened (D118, Finding — explicit routing audit contract).** Frozen
minimum routing audit metadata for an `AUTO` request:

```
router_version
selection_reason
news_status
news_degradation_reason
```

`news_degradation_reason` is `None` when there was no NEWS degradation
(i.e. the provider was consulted successfully, or NEWS was never
reached because a higher-priority technical family was never applicable
— `news_status` still records whether NEWS itself was checked).
`selection_reason` names which of the five priority rules (§17) matched.

For a **manual** strategy request: `router_version = None` and the
routing audit is `None` — there is no router selection to audit. Routing
audit metadata must never carry performance/win-rate information (that
remains A10/A11/A12 scope, explicitly outside A9).

## 19. NEWS call discipline

Manual requests for `TREND_FOLLOWING`/`MEAN_REVERSION`/`BREAKOUT`/
`SYSTEMATIC_QUANT` must cause **zero** news-provider calls. A manual
`NEWS` request requires the news provider. `AUTO` may consult the news
provider to determine NEWS eligibility; if the news provider is
unavailable/rate-limited/misconfigured, `AUTO` continues deterministically
through the technical families — `AUTO` itself remains available.

## 20. risk-v0.3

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

## 21. analysis-v0.3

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
"auto-router-v0.1"` plus the routing audit metadata (§18). For a manual
strategy request, `router_version = None` and no routing audit.

## 22. analysis-v0.3 product identity

Frozen top-level authoritative identity:

```
trading_style
requested_strategy_family
selected_strategy_family
```

`selected_strategy_family` is always a concrete family, never `AUTO`,
when an evaluation is available (see §23 for the unavailable case).

A new top-level surface, `strategy_analysis`, is introduced rather than
falsely calling every family's result `technical_analysis` (that name
stays scoped to the accepted v1/v2 trend-following-only surfaces). It
carries: availability/status; direction; strategy score/scale when
applicable (`None` for NEWS, §7); `signal_strength`; contributions;
quality reasons; routing metadata when `AUTO` was requested (§18); and
normalized news evidence metadata when `NEWS` participated (either as
the manual request or via `AUTO` eligibility). `market_overview`
continues to use the accepted A8 `features-v0.2` seven-timeframe market
acquisition unchanged.

## 23. NEWS / strategy unavailability

Frozen separate concepts: `NO_TRADE` `!=` `STRATEGY_UNAVAILABLE`. A valid
NEWS evaluation with no qualifying setup may be `NO_TRADE`
(`NO_FRESH_RELEVANT_NEWS`, `NEWS_AWAITING_POST_PUBLICATION_CANDLE`,
`INSUFFICIENT_NEWS_REACTION_HISTORY`, or
`NEWS_WITHOUT_MARKET_REACTION_CONFIRMATION` — §16). A missing/unusable
required authoritative news provider means NEWS is `UNAVAILABLE`.

**Hardened (D118, Finding — requested/selected unavailable semantics).**
Frozen exact identity behavior:

**Manual NEWS request with provider unavailable:**

```
requested_strategy_family = NEWS
selected_strategy_family  = NEWS
strategy_analysis.status  = UNAVAILABLE
decision                  = None
risk decision              = None
```

The explicit manual request remains its selected concrete family even
though evaluation was unavailable — deterministic market overview still
succeeds; `strategy_analysis` explicitly says unavailable; no strategy
decision or risk decision is ever fabricated to fill the gap.

**`AUTO` with NEWS unavailable:**

```
requested_strategy_family = AUTO
selected_strategy_family  = <selected technical family>
```

NEWS unavailability is recorded in the routing audit's
`news_degradation_reason` (§18); it never makes `AUTO` itself
unavailable, and `selected_strategy_family` never equals `AUTO`.

## 24. Reference quote

A9 continues to reuse the accepted `app.reference_quotes.ReferenceQuoteService`/
`BinanceReferenceQuoteProvider` — no new entry-price provider, no
candle-close fallback, no AI-derived entry. Risk is evaluated only after
an available concrete strategy decision exists. `ReferenceQuote` absence
degrades only the risk scenario, exactly as already established by A8.

## 25. A9 configuration boundary

The accepted legacy `services/engine/app/config.py` is not modified for
Alpha Vantage configuration. The future A9 implementation owns
package-local settings under `app/multi_strategy/` for server-only
values such as `ALPHA_VANTAGE_API_KEY`/`ALPHA_VANTAGE_BASE_URL`. Default
base URL: `https://www.alphavantage.co/query`. The API key is optional
at process startup — a missing key means NEWS unavailable, not engine
startup failure. Tests must never depend on a real key.

## 26. Mechanical policy immutability

**Hardened (D118, Finding P2 — policy immutability).** A9 strategy/
router policy is versioned product behavior; the future implementation
must keep policy configuration mechanically immutable, mirroring A8's
own `RISK_V0_1`/`STYLE_HORIZON_SECONDS` precedent (frozen Pydantic
models / `MappingProxyType`). Frozen requirements:

- strategy threshold/config objects (MEAN_REVERSION/BREAKOUT/
  SYSTEMATIC_QUANT thresholds) must be immutable (frozen Pydantic
  models or equivalent), not a mutable dict/list a caller could alter
  at runtime without a version change;
- the NEWS symbol mapping (§14) must be read-only
  (`MappingProxyType` or equivalent);
- the concrete `StrategyFamily -> strategy_version` registry must be
  read-only;
- the `AUTO` priority order (§17) must be an immutable sequence (a
  `tuple`, not a `list`);
- `NEWS_LOOKBACK_SECONDS` must not be environment-configurable;
- scoring thresholds (BUY/SELL cutoffs, regime gates) must not be
  environment-configurable.

No mutable dict/list policy object may be exposed that could alter
behavior without changing a version identity.

## 27. Future package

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

## 28. A9 implementation slices

Frozen into two bounded implementation slices. A9 is not `DONE` until
both are separately implemented, externally reviewed, and accepted.

### A9B — Multi-Strategy Core + AUTO Router

Owns:

- `app/multi_strategy` package foundation;
- `StrategyFamily`;
- `StrategyDecision` model (§7);
- `TREND_FOLLOWING` wrapper/parity (§9);
- `MEAN_REVERSION` (§10);
- `BREAKOUT` (§11, hardened symmetric scoring);
- `SYSTEMATIC_QUANT` (§12);
- the deterministic `AUTO` router, including the post-selection
  semantics (§17) and the routing audit contract (§18);
- package registration;
- deterministic offline tests, including the required BREAKOUT
  fully-confirmed +6/-6 parity tests (§11).

**Hardened (D118, Finding — A9B/A9C ownership).** A9B owns the
deterministic routing contract above but uses only a **synthetic/
provider-neutral `NewsRoutingContext`** interface to exercise router
behavior under a NEWS-eligible or NEWS-unavailable condition — A9B must
**not** implement any Alpha Vantage parsing or network traffic itself.

Does **not** own: concrete Alpha Vantage traffic; the `analysis-v0.3`
HTTP route; `risk-v0.3`; a live provider smoke; frontend.

### A9C — NEWS + Risk/Analysis v3 Integration

Owns:

- authoritative normalized news items (§15);
- exact `event_id` generation and deterministic candidate selection
  (§15);
- the post-publication reaction calculation from trusted candle history
  (§16);
- the Alpha Vantage `NEWS_SENTIMENT` adapter and package-local news
  settings (§25);
- the `NEWS` strategy (§13–§16);
- adaptation into A9B's `NewsRoutingContext` interface for `AUTO`
  integration with real provider context;
- `risk-v0.3` (§20);
- `decision-support-analysis-v0.3` (§21, §22);
- `GET /api/v3/analysis/{symbol}` (§21);
- server-side provider composition;
- a v2 regression proof;
- a controlled real-provider smoke before final NEWS acceptance (§29).

This keeps A9B and A9C non-overlapping: A9B never touches the concrete
provider, and A9C never redesigns the router's deterministic priority
logic — it only supplies real news-eligibility facts through the
interface A9B already defined.

Does **not** own: A10 historical evaluation; A11 forward
lifecycle/persistence; A12 Performance analytics/UI; frontend strategy
selector.

## 29. Live provider acceptance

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

## 30. Explicit non-scope

A9 does **not** own: historical win-rate evaluation; A10 `backtest-v0.2`;
forward signal lifecycle/outcomes; A11 persistence; Performance
analytics/UI; frontend strategy selector; Scanner v2; background
scheduler; notification delivery; auth; caching/rate limiting; provider
SLA/failover; Gemini strategy selection; ML inference; R2B model
deployment. These remain A10–A14 or outside the accepted product plan.

## 31. Protected research

Preserved exactly, unchanged by this design:

```
R2C = LOCKED / DO NOT RUN
Phase 12B = LOCKED / DO NOT RUN
2025 MODEL PERFORMANCE = UNCONSUMED
2026 EXTERNAL HOLDOUT = UNTOUCHED
```

`SYSTEMATIC_QUANT` must not import `services/engine/research/` or any
frozen model artifact. No strategy may claim evidence from R2B. Neither
A9A nor D118 read any protected research result.

## 32. Status after acceptance (D119)

```
A0-A8: DONE / ACCEPTED
A9:    ACTIVE
A9A:   DONE / ACCEPTED (D119)
A9B:   UNLOCKED / NEXT
A9C:   LOCKED pending A9B acceptance
A10-A14: LOCKED / FUTURE
```

D117 designed this document; D118 hardened it after external review
(four P1 findings, two P2 findings, all closed); D119 **accepted** it on
that combined evidence — external review PASS, P0=0/P1=0/P2=0, no
remaining A9A design blocker, CI run `35579943712` green on both
`engine` and `web` for the accepted head
`1209040138471a167827059402bf871a7ef98628`. This mirrors A8A's
D109→D110→D111 acceptance pattern. Accepting A9A does **not** implement
A9B or A9C — no runtime code exists yet. A9B is now `UNLOCKED / NEXT`;
A9C remains `LOCKED` until A9B is itself implemented, reviewed, and
accepted.
