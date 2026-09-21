VSignal — D118 / A9A EXTERNAL-REVIEW HARDENING

This is a SMALL DOCS/DESIGN-ONLY hardening pass.

DO NOT implement A9B.
DO NOT implement A9C.
DO NOT rewrite D117.

============================================================
1. HARD START GATE
============================================================

Expected HEAD exactly:

f902456a60848ec97d9d60b3a2f6e5075dcc6fc5

Expected CI run:

35578259630

Before editing:

git status --short
git rev-parse HEAD

Require:

- clean tree;
- exact HEAD above;
- CI run belongs to that exact SHA;
- engine = completed / success;
- web = completed / success;
- overall conclusion = success.

Otherwise STOP with no edits.

============================================================
2. EXTERNAL REVIEW RESULT
============================================================

A9A external review:

P0 = 0
P1 = 4
P2 = 2

D117 otherwise remains authoritative.

============================================================
3. P1 — FIX BREAKOUT SCORE SYMMETRY
============================================================

The D117 BREAKOUT policy incorrectly gives positive volume/ADX
confirmation scores regardless of breakout direction.

That makes a strongly-confirmed bearish breakdown move toward zero.

Correct and freeze directional confirmation:

Bull breakout:

breakout_high20                 = +3
volume_zscore20 >= 1.0          = +1
adx14 >= 20                     = +1
plus_di14 > minus_di14          = +1

Bear breakdown:

breakdown_low20                 = -3
volume_zscore20 >= 1.0          = -1
adx14 >= 20                     = -1
minus_di14 > plus_di14          = -1

Maximum absolute score remains 6.

BUY:
score >= +4

SELL:
score <= -4

Otherwise:
NO_TRADE

Require future A9B tests proving fully-confirmed bull = +6 and
fully-confirmed bear = -6.

============================================================
4. P1 — FREEZE STRATEGY SCORE / STRENGTH SEMANTICS
============================================================

Update the common StrategyDecision contract:

strategy_score: int | None
max_abs_strategy_score: int | None
signal_strength: int | None
confidence: None

For scored technical strategies:

TREND_FOLLOWING:
strategy_score = accepted trend-baseline-v0.2 technical_score
max_abs_strategy_score = 8

MEAN_REVERSION:
max_abs_strategy_score = 5

BREAKOUT:
max_abs_strategy_score = 6

SYSTEMATIC_QUANT:
max_abs_strategy_score = 6

For every scored, feature-ready strategy:

signal_strength =
abs(strategy_score) * 100 // max_abs_strategy_score

This is deterministic score normalization only.
It is NOT probability or historical confidence.

A fully-evaluated NO_TRADE may still carry its computed strategy_score
and signal_strength, consistent with accepted A8 behavior.

For a non-ready FeatureRow:

direction = NO_TRADE
strategy_score = None
signal_strength = None
quality_reasons includes FEATURES_NOT_READY

NEWS v0.1 is intentionally scoreless:

strategy_score = None
max_abs_strategy_score = None
signal_strength = None
confidence = None

Do NOT invent a 100% strength for a directional NEWS setup.

============================================================
5. COMMON INPUT DISCIPLINE
============================================================

Freeze for every A9 strategy evaluator:

- feature_version must equal features-v0.2;
- canonical accepted symbol;
- canonical A8 v2 timeframe;
- FeatureRow identity remains server-owned;
- required numeric inputs must be finite;
- no client-authored feature values;
- non-ready FeatureRow follows the semantics above.

TREND_FOLLOWING continues to inherit the accepted evaluator's exact
behavior.

============================================================
6. P1 — FIX NEWS TEMPORAL / CAUSAL ALIGNMENT
============================================================

Do NOT use the latest FeatureRow `return_1` directly as authoritative
"reaction to news".

That can attribute a price move that occurred before article
publication to the article, especially on H4/D1.

Keep:

NEWS_LOOKBACK_SECONDS = 21600

The 6-hour window is discovery/freshness only:

reference_time - 6h <= published_at <= reference_time

`published_at` means the provider-reported ARTICLE PUBLICATION TIME.

It is NOT interpreted as the timestamp when the underlying economic
event actually occurred.

For a NEWS directional evaluation, calculate a separate
server-owned post-publication market-reaction return from trusted A8
candles:

1. Let `analysis_candle` be the latest authoritative closed primary-TF
   candle used by the analysis.

2. If:
   published_at >= analysis_candle.close_time

   there is not yet closed post-publication evidence.

   NEWS remains AVAILABLE but returns NO_TRADE with:

   NEWS_AWAITING_POST_PUBLICATION_CANDLE

3. Find the latest authoritative closed candle whose:

   close_time <= published_at

   Call its close `reaction_anchor_close`.

4. If no such anchor exists in the trusted acquired history:

   NEWS remains AVAILABLE but returns NO_TRADE with:

   INSUFFICIENT_NEWS_REACTION_HISTORY

5. Compute:

   news_reaction_return =
       analysis_candle.close / reaction_anchor_close - 1

No future candle may be read.

Directional NEWS confirmation requires:

volume_zscore20 >= 1.0

AND

abs(news_reaction_return) >= 0.5 * atr14_pct

Then:

news_reaction_return > 0 -> BUY
news_reaction_return < 0 -> SELL

Otherwise:

NEWS_WITHOUT_MARKET_REACTION_CONFIRMATION

The provider sentiment field remains non-authoritative for direction.

Document clearly that this is a deterministic
POST-PUBLICATION MARKET-MOVE rule, not proof that the article caused the
move.

============================================================
7. P1 — FREEZE AUTO POST-SELECTION SEMANTICS
============================================================

AUTO routing is a FAMILY SELECTION step.

Freeze this exact behavior:

- apply router priority once;
- choose exactly one concrete strategy family;
- evaluate that selected family once;
- return that family's result.

If the selected evaluator returns NO_TRADE:

AUTO also returns NO_TRADE under that selected concrete family.

DO NOT fall through to the next lower-priority family merely because the
selected evaluator returned NO_TRADE.

This prevents AUTO from silently cherry-picking an actionable result and
keeps future A10/A11 attribution deterministic.

The one pre-selection exception remains:

NEWS provider unavailable
-> NEWS is not eligible
-> record degradation
-> continue technical routing.

SYSTEMATIC_QUANT remains the deterministic final selected fallback and
may itself return NO_TRADE.

============================================================
8. ROUTING AUDIT CONTRACT
============================================================

Freeze minimum routing audit for AUTO:

router_version
selection_reason
news_status
news_degradation_reason

`news_degradation_reason` is None when there was no degradation.

Manual strategy requests:

router_version = None
routing audit = None

Do not add performance/win-rate information to routing.

============================================================
9. P2 — FREEZE NEWS ITEM IDENTITY / SELECTION
============================================================

Normalized Alpha Vantage news item must treat:

published_at

as article publication time only.

Require valid non-empty:

source
title
url
published_at

for an authoritative normalized item.

Freeze deterministic event/article identity:

event_id =
SHA-256 over the exact canonical UTF-8 material:

"alpha-vantage-news-v0.1\n"
+ symbol + "\n"
+ trimmed provider URL + "\n"
+ published_at normalized to UTC ISO-8601

No Python hash().
No random UUID.

When multiple eligible fresh items exist:

select the item with the greatest published_at.

If published_at ties:

select lexicographically smallest event_id.

Provider response array order must not become authoritative.

Do not infer the underlying event's occurrence timestamp.

============================================================
10. P2 — MECHANICAL POLICY IMMUTABILITY
============================================================

A9 strategy/router policy is versioned product behavior.

Future implementation must keep policy configuration mechanically
immutable.

Freeze requirements:

- strategy threshold/config objects immutable;
- NEWS symbol mapping read-only;
- concrete StrategyFamily -> strategy_version registry read-only;
- AUTO priority tuple immutable;
- NEWS lookback constant not environment-configurable;
- scoring thresholds not environment-configurable.

Use frozen Pydantic models, tuples, MappingProxyType, or equivalent
simple code-level immutable structures.

Do not expose mutable dict/list policy objects that can alter behavior
without changing version identity.

============================================================
11. REQUESTED / SELECTED UNAVAILABLE SEMANTICS
============================================================

Freeze:

Manual NEWS request with provider unavailable:

requested_strategy_family = NEWS
selected_strategy_family = NEWS
strategy_analysis.status = UNAVAILABLE
decision = None
risk decision = None

The explicit manual request remains its selected concrete family even
though evaluation was unavailable.

AUTO with NEWS unavailable:

requested_strategy_family = AUTO
selected_strategy_family = selected technical family
news degradation is recorded in routing audit.

selected_strategy_family never equals AUTO.

============================================================
12. A9B / A9C OWNERSHIP HARDENING
============================================================

A9B owns the deterministic routing contract above but uses only a
synthetic/provider-neutral NewsRoutingContext.

A9B must not implement Alpha Vantage parsing/network traffic.

A9C owns:

- authoritative normalized news items;
- exact event_id generation;
- deterministic candidate selection;
- post-publication reaction calculation from trusted candle history;
- Alpha Vantage provider;
- adaptation into A9B's NewsRoutingContext;
- risk-v0.3;
- analysis/API v3.

This keeps A9B/A9C non-overlapping.

============================================================
13. ALPHA VANTAGE FACTS
============================================================

Retain D117's provider facts.

Official Alpha Vantage documentation confirms NEWS_SENTIMENT supports:

- cryptocurrency news;
- `CRYPTO:BTC`-style ticker filters;
- `time_from` / `time_to`;
- `LATEST` / `EARLIEST` / `RELEVANCE` sort;
- API-key authentication.

The standard usage limit is currently documented as 25 requests/day.

Treat that limit as an operational constraint, not a permanent product
guarantee.

Do not claim unlimited/free production capacity.

============================================================
14. DOCUMENTS
============================================================

Update:

docs/A9_MULTI_STRATEGY_AUTO_ROUTER_DESIGN.md
reviews/OPTION_A_A9A_DESIGN_REVIEW_CHECKLIST.md

Append:

D118 — A9A external-review hardening

to:

docs/DECISIONS.md

Create:

prompts/OPTION_A_A9A_EXTERNAL_REVIEW_HARDENING_PROMPT.md

Update CURRENT_PHASE.md / docs/ROADMAP.md only as needed to record D118
while keeping phase state unchanged.

README.md only if a direct contradiction would otherwise remain.

Do NOT modify the original D117 prompt.

============================================================
15. STATUS AFTER D118
============================================================

A0-A8 = DONE / ACCEPTED

A9 = ACTIVE
A9A = REVIEW_PENDING
A9B = LOCKED
A9C = LOCKED

A10-A14 = LOCKED / FUTURE

Do NOT accept A9A.
Do NOT implement A9B/A9C.

============================================================
16. FORBIDDEN
============================================================

No executable code.
No tests.
No pyproject change.
No migration.
No frontend.
No CI/workflow.
No research file.
No Binance call.
No Alpha Vantage call.
No Gemini call.

============================================================
17. MECHANICAL VALIDATION
============================================================

Run only:

git diff --check
git diff --name-only
git status --short

Prove zero diff under:

services/engine/app/
services/engine/tests/
services/engine/research/
services/engine/alembic/
services/engine/pyproject.toml
apps/web/
.github/

============================================================
18. COMMIT / PUSH
============================================================

Suggested commit:

docs: harden A9 multi-strategy design

Push to origin/main.

Do not amend D117.
Do not repeatedly poll CI.

============================================================
19. FINAL REPORT
============================================================

Return:

- exact starting SHA;
- exact new SHA;
- changed files;
- closure of all 4 P1 and 2 P2 findings;
- corrected symmetric BREAKOUT formula;
- exact score/signal-strength semantics;
- NEWS post-publication reaction contract;
- AUTO no-post-selection-fallback rule;
- routing audit contract;
- deterministic news identity/selection;
- policy immutability contract;
- A9B/A9C ownership confirmation;
- zero runtime/test/research/frontend diff;
- protected research unchanged;
- Binance = 0;
- Alpha Vantage = 0;
- Gemini = 0;
- A9A = REVIEW_PENDING;
- A9B/A9C = LOCKED.

End exactly:

"A9A external-review hardening is ready for final acceptance review.
No A9B/A9C runtime implementation has started."
