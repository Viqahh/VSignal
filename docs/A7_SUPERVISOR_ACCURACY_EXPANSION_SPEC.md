# A7 — Product Contract Rebaseline: Accuracy, Trading Modes & Evidence Semantics

Status: **DONE / ACCEPTED (D108).** Implemented/specified (D106),
externally reviewed and hardened (D107), then **accepted** on that
combined evidence (D108) — no remaining P0/P1/P2 contract blocker was
found. See `docs/DECISIONS.md` D106/D107/D108 and
`reviews/OPTION_A_A7_REBASELINE_REVIEW_CHECKLIST.md`. D107 hardened
this contract after external review: performance population/coverage
(§6.9), forward-observation dedup/idempotency (§6.7), the
`FORWARD_OBSERVED` "signal outcome, not executed trading, performance"
clarification (§6.6), and the A8 naming correction
("Expanded-Timeframe," not "Multi-Timeframe" — §7). Accepting A7
unlocks **A8 — Expanded-Timeframe + Trading-Style Engine v2**, now
`UNLOCKED / NEXT` (not yet implemented).

This document is a **product contract specification**, not an
implementation. It defines the future v0.2 semantics that A8–A14 will
implement, so that ambiguity is removed before any executable work
begins. A7 itself changes **zero** executable code, tests, migrations,
or research artifacts.

## 6.1 Product purpose

A new supervisor requirement asks VSignal to answer two genuinely
separate questions:

1. **What signal / trade setup is VSignal producing right now?**
   (the existing deterministic Analysis/Scanner surface, extended to
   more timeframes/styles/strategies in later phases).
2. **How have comparable VSignal signals actually performed?**
   (a new, evidence-based performance surface).

The second question must be answered with **evidence**, not inference.
VSignal is not described as a validated autonomous predictor, and this
specification introduces no profitability claim. A historical or
forward win rate is a *measurement of what already happened*, never a
guarantee or prediction of what will happen next.

## 6.2 Three independent dimensions

Three product dimensions must be kept explicitly separate — they are
**not synonyms** and must never be modeled as one enum:

| Dimension | Examples |
|---|---|
| **A. Trading Style** | `SCALPING`, `DAY_TRADE`, `SWING`, `POSITION` |
| **B. Timeframe** | `M1`, `M5`, `M15`, `M30`, `H1`, `H4`, `D1` |
| **C. Strategy Family** | `TREND_FOLLOWING`, `MEAN_REVERSION`, `BREAKOUT`, `NEWS`, `SYSTEMATIC_QUANT`, `AUTO` |

Valid concepts combine one value from each dimension, e.g.
`DAY_TRADE` + `M15` + `BREAKOUT`, or `SWING` + `H4` + `TREND_FOLLOWING`.
`SCALPING` and `BREAKOUT` must never appear as sibling values of one
enum — one is a trading style, the other a strategy family.

## 6.3 Future canonical timeframe universe (v0.2)

The future VSignal timeframe universe:

```
M1
M5
M15
M30
H1
H4
D1
```

Provider mapping (Binance Spot Kline intervals, already known to be
supported for all seven):

| Canonical | Binance interval |
|---|---|
| `M1` | `1m` |
| `M5` | `5m` |
| `M15` | `15m` |
| `M30` | `30m` |
| `H1` | `1h` |
| `H4` | `4h` |
| `D1` | `1d` |

This is a **future v0.2 contract**. The accepted v0.1 runtime
(`services/engine/app/market_data/symbols.py`'s
`TIMEFRAME_TO_BINANCE`/`TIMEFRAME_SECONDS`) continues to support only
`M15`/`H1`/`H4` and is **not modified by A7** — A8 is the phase that
implements this wider universe.

## 6.4 TradingStyle v0.2 — fully independent from Timeframe

Future canonical `TradingStyle` values:

```
SCALPING
DAY_TRADE
SWING
POSITION
```

**Authoritative contract: Trading Style and Timeframe are fully
independent product dimensions.** There is **no compatibility matrix**.
Every one of the 4 × 7 = 28 `(TradingStyle, Timeframe)` combinations is
a valid VSignal product input, including combinations that would be
unconventional under textbook trading-education definitions:

```
SCALPING + M1   = valid
SCALPING + H1   = valid
SCALPING + D1   = valid
DAY_TRADE + D1  = valid
SWING + M5      = valid
POSITION + M1   = valid
POSITION + D1   = valid
```

None of these combinations is rejected, silently normalized, or
mechanically corrected. VSignal does not claim that every combination
is a universally standard industry definition of that trading style —
it deliberately allows every combination so that a user's actual
choice, and its later measured historical/forward performance, can be
observed and reported (A10/A11/A12) rather than presumed.

The accepted v0.1 invariant — `Timeframe` mechanically determines
`TradingStyle` (`M15`→`SCALPING`, `H1`→`DAY_TRADE`, `H4`→`SWING`,
implemented in `apps/web/lib/product/constants.ts`'s
`TIMEFRAME_STYLE_LABEL`) — is **removed** in this future v0.2 contract.
`TradingStyle` and `Timeframe` become two separate, independently
user-selected, and separately preserved authoritative fields. This is a
specification for **A8** to implement; the v0.1 runtime itself is
unchanged by A7.

**Deliberately not yet frozen by A7:** exact holding-horizon/expiry
numbers per style, and automatic multi-timeframe aggregation/context/
consensus logic (e.g. whether a `DAY_TRADE` analysis should also
examine a higher timeframe for context). A7 only establishes that every
style can be analyzed at every supported primary timeframe; horizon
semantics are separately versioned in A8, and any future multi-
timeframe context/consensus behavior will be separately designed
**before** A8 implementation, specifically so that performance
attribution (which timeframe's data actually produced a given outcome)
stays unambiguous.

## 6.5 StrategyFamily v0.2

Future canonical `StrategyFamily` values:

```
AUTO
TREND_FOLLOWING
MEAN_REVERSION
BREAKOUT
NEWS
SYSTEMATIC_QUANT
```

Required semantic boundaries:

- **`TREND_FOLLOWING`** — a technical strategy family for following an
  already-established trend.
- **`MEAN_REVERSION`** — a technical strategy family for reversion/
  counter-trend conditions.
- **`BREAKOUT`** — a technical strategy family for a confirmed support/
  resistance/range escape.
- **`NEWS`** — an event-aware strategy family. A future implementation
  **must** rely on an authoritative structured event/news provider.
  Gemini/any LLM must never invent the existence, timestamp, importance,
  asset impact, or content of a market event and present it as
  authoritative. If required authoritative news/event data are
  unavailable, `NEWS` must **degrade explicitly** (a stated
  unavailability, never a silent LLM guess dressed up as fact).
- **`SYSTEMATIC_QUANT`** — its initial v0.2 meaning is
  **deterministic/rules-based systematic analysis**. It must not be
  described as a validated ML trading model, AI-predicted
  profitability, or a validated quantitative edge — the existing R2
  research (R2A/R2B, `NOT_SUPPORTED_FOR_ECONOMIC_RESEARCH`) does not
  support such a claim, and R2C/Phase 12B remain locked (§6.13).
- **`AUTO`** — a future deterministic strategy-family router. `AUTO`
  selects among eligible, already-implemented strategy families using
  server-owned deterministic state/rules. An LLM may later *explain*
  the selected strategy in prose, but an LLM must never be the
  authoritative selector.

The actual formulas/rules for these strategy families are **not**
defined in A7 — that is A9's scope.

## 6.6 Historical vs. forward evidence

Two non-interchangeable evidence classes:

- **`HISTORICAL_SIMULATED`** — signals/setups evaluated using past
  market data under a versioned historical evaluation protocol.
- **`FORWARD_OBSERVED`** — an immutable signal was generated first, and
  subsequent real market data was later observed to determine its
  outcome.

These **must not** be silently pooled into one global "win rate." The
future UI must label them separately, and historical results must never
be presented as if they were actual forward-observed signal
performance. This is an **evidence-integrity requirement** — not a
jurisdiction-specific legal-compliance claim.

**`FORWARD_OBSERVED` is signal outcome performance, not executed
trading performance (D107).** `FORWARD_OBSERVED` means only: a VSignal
signal was immutably generated first, and later authoritative market
data was observed to determine that signal's TP/SL/expiry outcome. By
itself it does **not** prove that an order was actually placed, that
the user entered the trade, that the quoted/reference entry was
actually filled, that executable spread/slippage matched any
assumption, that liquidity was available, whether a partial fill
occurred, that fees/funding/execution costs matched any modeled value,
or that any account realized the shown result. Accordingly,
`FORWARD_OBSERVED` results must always be labeled **"forward-observed
signal outcome performance"** (or an equivalent phrase making the same
distinction) — never **"actual trading performance,"** **"real account
performance,"** **"realized user P&L,"** or an equivalent claim, unless
a future, separately-reviewed execution/account integration actually
supplies that evidence. Neither `HISTORICAL_SIMULATED` nor
`FORWARD_OBSERVED`, alone or together, is a profitability guarantee.
This is an evidence-integrity clarification, not a jurisdiction-specific
legal-compliance claim.

## 6.7 Forward signal identity (semantic only)

A future (A11) generated signal requires an **immutable, server-owned
snapshot identity**. At minimum, the conceptual snapshot must preserve:

```
signal_id
symbol
timeframe
trading_style
strategy_family
direction
analysis/reference timestamp
entry/reference-entry data (when applicable)
stop loss (when applicable)
TP1
TP2
TP3
expires_at / horizon identity (when applicable)
strategy version
feature version
risk version
outcome-policy version
```

A7 defines only this **semantic** requirement — no database schema, no
column types, and no migration are designed here. That belongs to A11.

### Forward observation deduplication / idempotency principle (D107)

The immutable snapshot identity above is **not sufficient by itself**
to keep aggregate statistics trustworthy. A7 additionally freezes a
measurement-integrity requirement: a retry, duplicate request, UI
re-render, repeated delivery, or repeated capture of the *same*
authoritative generated-signal observation must **not** silently create
additional independent performance observations — otherwise repeated
`Jalankan Analisis`/similar user actions on the same underlying signal
could inflate sample size and skew the win/loss statistics without any
new market decision actually having occurred. A7 freezes only the
semantic requirement:

- forward performance observations require a stable deduplication/
  idempotency identity;
- duplicate delivery/capture must not inflate aggregate statistics;
- distinct, legitimately-generated signals must remain distinguishable
  from one another.

**A7 does not design database columns or the exact dedup key.** The
exact signal identity/idempotency/persistence mechanism is **A11's**
scope.

## 6.8 Outcome semantics

A multi-target signal must never be reduced to one vague WIN/LOSS field.
Future measurement supports `TP1`/`TP2`/`TP3` **separately** — e.g. TP1
may be reached, then price reverses and hits SL before TP2/TP3:

```
TP1 = TP_HIT
TP2 = SL_HIT
TP3 = SL_HIT
```

For `FORWARD_OBSERVED` measurement, the conceptual target states are:

```
OPEN
TP_HIT
SL_HIT
EXPIRED
AMBIGUOUS
INSUFFICIENT_DATA
```

If available data proves that both TP and SL occurred within one
evaluated interval but does not prove their *ordering*, the future
evaluator must **not** invent which came first. It should seek
sufficiently granular authoritative market data where possible; if
ordering still cannot be established, `AMBIGUOUS` is a valid and
expected forward-observation outcome — not a defect to be hidden.

This does **not** rewrite the accepted `backtest-v0.1`
`LOWER_TIMEFRAME_THEN_SL_FIRST` ambiguity policy
(`services/engine/app/backtest/config.py`). Historical v0.1 remains
frozen exactly as accepted. A10 will define a **separately-versioned**
historical v0.2 ambiguity policy if one is needed.

## 6.9 Metric semantics

"Accuracy" alone is too ambiguous to be a metric name. The future
product freezes these explicit metric names:

**Primary supervisor metric — `TP-vs-SL Win Rate`:**

```
tp_hits / (tp_hits + sl_hits)
```

Only resolved TP-vs-SL outcomes belong in that denominator. `OPEN`,
`EXPIRED`, `AMBIGUOUS`, and `INSUFFICIENT_DATA` are excluded from this
denominator and reported separately.

**Also defined:**

```
Resolution Rate  = (tp_hits + sl_hits) / (tp_hits + sl_hits + expired + ambiguous)
Expired Rate     = expired / (tp_hits + sl_hits + expired + ambiguous)
Ambiguous Rate   = ambiguous / (tp_hits + sl_hits + expired + ambiguous)
Forward Open Count       = count of currently unresolved forward-observed target outcomes
Insufficient Data Count  = count of target outcomes that cannot be evaluated due to
                           missing/incomplete required market evidence
```

If a denominator is zero, the future product must display/return
**unavailable/null** — never divide by zero, and never manufacture a
`0%` result.

**This does not reinterpret the existing `backtest-v0.1.win_rate`**
field (`services/engine/app/backtest/models.py`); that field's meaning
is untouched. The new product metric uses an explicit new name
(`TP-vs-SL Win Rate`) so the two are never confused.

### Performance population and coverage (D107)

`TP-vs-SL Win Rate` alone does not say how *selective* the system was —
a high win rate over a tiny, cherry-picked population is misleading.
A7 hardens the contract with an explicit population/coverage
requirement:

- **`TP-vs-SL` metrics apply only to actionable directional signals**
  that have every authoritative field required by the applicable
  versioned outcome protocol. A signal missing a required field is not
  outcome-eligible and must not enter the `TP-vs-SL` denominator.
- **`NO_TRADE` is neither a WIN nor a LOSS.** It must never enter a
  `TP-vs-SL` denominator, in either evidence class.
- **`UNAVAILABLE`/incomplete/non-outcome-eligible analyses must never
  be silently converted into a win or a loss.** An analysis the system
  could not evaluate is reported as such, never coerced into a
  resolved outcome.

To prevent a high win rate from hiding extremely low signal coverage,
the future product freezes (at minimum) these population concepts,
which A12 must expose alongside every `TP-vs-SL Win Rate`:

```
Analysis / Decision Opportunity Count
Actionable Signal Count
NO_TRADE Count
Unavailable / Unevaluable Count
Signal Coverage
```

`Signal Coverage` is the proportion of decision opportunities that
actually produced an actionable, outcome-eligible signal — it is
reported *alongside*, never merged into, `TP-vs-SL Win Rate`.

`HISTORICAL_SIMULATED` and `FORWARD_OBSERVED` are not forced onto one
universal denominator: their opportunity populations may genuinely
differ (e.g. a historical evaluation sweeping a fixed candle set vs. a
forward stream of user-triggered analyses), and **A10**/**A11** each
define their own evidence-class-specific exact population protocol. A7
only freezes the requirement that **A12** must expose enough of the
counts above, per evidence class, that a `TP-vs-SL Win Rate` can never
be read without also seeing how selective the system was to produce
that sample. This does not alter `backtest-v0.1`.

## 6.10 Mandatory sample size

Every displayed rate must include, or be directly paired with, its
sample size. Example:

```
TP-vs-SL Win Rate: 64.8%
Resolved sample: n=216
```

A percentage must never be shown with no sample-size context.

## 6.11 Required future breakdown dimensions

A12 must eventually support performance breakdown by:

- evidence class (`HISTORICAL_SIMULATED` / `FORWARD_OBSERVED`);
- symbol;
- timeframe;
- trading style;
- strategy family;
- BUY / SELL;
- TP1 / TP2 / TP3;
- date/time window.

The product must support filters for these dimensions. **A7 does not
implement any query or UI for this** — that is A12's scope.

## 6.12 Confidence terminology

The following must never be conflated:

- Signal Strength (the existing deterministic rule-based score);
- model confidence/probability;
- historical (`HISTORICAL_SIMULATED`) win rate;
- forward-observed (`FORWARD_OBSERVED`) win rate.

Historical performance is **not** the probability that the current
signal will win. VSignal must never turn a historical 64% win rate into
"64% confidence this trade will win."

## 6.13 Research isolation

Preserved exactly, unchanged by D106/A7:

```
R2C = LOCKED / DO NOT RUN
Phase 12B = LOCKED / DO NOT RUN
2025 MODEL PERFORMANCE = UNCONSUMED
2026 EXTERNAL HOLDOUT = UNTOUCHED
```

A10's future historical product-evaluation dataset/protocol will be
**separately specified in A10** and must not silently consume these
protected research boundaries. If development-period historical data
are reused later, results must be labeled descriptive/simulated and
must never be misrepresented as an independent validation. No research
result is read, consumed, or changed by D106/A7.

## 6.14 Versioning rule

Accepted v0.1 runtime behavior remains reproducible. Future
implementation must **version** incompatible contracts rather than
silently mutate historical meaning. In particular:

- do not mutate `risk-v0.1` semantics in place;
- do not mutate `backtest-v0.1` semantics in place;
- do not reinterpret accepted A6 results;
- do not rewrite A0–A6 acceptance history.

The exact future runtime version identifiers (e.g. a `risk-v0.2`,
`backtest-v0.2`, or a `trading-mode-v0.2` contract version) may be
finalized in their own implementation phases. A7 only freezes the
requirement that incompatible semantics are separately versioned.

## 6.15 Future UX contract (planning only)

Future Analyze input structure:

```
Symbol
Trading Style
Timeframe
Strategy
```

`Trading Style` and `Timeframe` are independently selected (§6.4) — no
timeframe option is disabled or hidden based on the selected style.
`Strategy` is independent from both. `AUTO` is available only once the
deterministic router (A9) exists.

Future result presentation may include:

```
Direction
Selected Strategy
Trading Style
Timeframe
Entry / reference entry
Stop Loss
TP1
TP2
TP3
Signal Strength
```

"Historical Performance" must appear as a **separately labeled**
evidence section, never merged into the deterministic result fields
above.

Future navigation may include: `Analyze`, `Scanner`, `History`,
`Performance`. **None of this is implemented in A7** — planning/
specification only.

## 6.16 Future Performance page contract (planning only)

A12 should eventually provide:

- Overall Performance
- Performance by Timeframe
- Performance by Trading Style
- Performance by Strategy
- Performance by Symbol
- Performance by Side
- Performance by TP level
- Historical vs. Forward evidence toggle/filter
- Recent Signal Outcomes

All percentages require a sample size (§6.10). Historical/simulated and
forward-observed data must remain visibly distinguishable. **A7 does
not design the final visual styling.**

## 6.17 A5 History non-overlap

A5 History / Journal remains accepted and semantically separate.
`HistoryArtifactType` is **not** redefined in A7. Future Signal Outcome
persistence is **not** assumed to belong inside A5's history tables —
future signal measurement is a separate domain responsibility. Exact
persistence design belongs to A11.

## 6.18 A6 Scanner non-overlap

A6 remains `DONE / ACCEPTED` exactly as D105 accepted it. A7 does not
reopen A6, and does not modify the current A6 scanner. A future
A8/A9-compatible scanner expansion may be specified separately, only
after the new underlying timeframe/trading-style/strategy contracts
exist. **A7 does not pretend A6 already supports `M1`/`M5`/`M30`/`D1`,
independent trading styles, or multiple strategy families** — the
accepted A6 scanner remains exactly `M15`/`H1`/`H4` with its own frozen
v0.1 condition set.

## 6.19 Production-hardening scope preservation

The old planned "A7 — Production Hardening" scope is **not deleted**.
It is moved intact to **A13**. At minimum A13 retains:

- real authentication/session identity;
- tenant/owner isolation;
- personalized watchlists;
- scheduled/background scanning;
- notification delivery;
- scanner operational persistence;
- outcome-evaluator production scheduling;
- caching;
- production rate limiting;
- provider availability and latency SLOs;
- metrics/monitoring/observability;
- circuit-breaker evaluation;
- provider/model fallback evaluation;
- stable Gemini fallback-candidate evaluation where applicable;
- Binance/Gemini/provider quota management;
- concurrency testing;
- load/capacity testing;
- scheduler reliability;
- deployment/HTTPS/runtime hardening;
- production failure recovery.

None of this is implemented in A7.

## 6.20 Explicit non-goals

A7 does **not** implement: new timeframes; new strategies; trading-style
runtime parameters; `risk-v0.2`; `backtest-v0.2`; market-data changes; a
News provider; a strategy router; database tables; migrations; forward
tracking; an outcome evaluator; a scheduler; the Performance page; UI
changes; auth; production hardening; notifications; an ML model;
predictive-probability calibration; or any profitability claim.

## 7. Phase boundaries (non-overlapping)

### A8 — Expanded-Timeframe + Trading-Style Engine v2

**Naming note (D107):** "Expanded-Timeframe" — not "Multi-Timeframe" —
is the deliberate name. A8 expands VSignal's canonical *selectable
primary* timeframe universe and makes `TradingStyle` independent of it;
it does **not** mean one signal automatically combines/aggregates
multiple timeframes into a single consensus. True automatic multi-
timeframe context/aggregation/consensus is explicitly **not** frozen by
A7 and, if ever built, must be separately designed and reviewed before
any implementation — see §6.4's closing paragraph.

**Owns:**
- full `M1`/`M5`/`M15`/`M30`/`H1`/`H4`/`D1` canonical runtime support;
- `TradingStyle` as an independent, first-class validated input/domain
  value;
- support for **every** style with **every** timeframe (no
  compatibility matrix, no rejection, no normalization);
- removal of the v0.1 invariant where timeframe uniquely determines
  style;
- separately-versioned holding-horizon/expiry semantics;
- required versioned risk adaptation;
- preservation of the selected style + selected timeframe as separate
  authoritative fields in analysis identity;
- dependent market-data/timeframe plumbing.

**Does not own:**
- strategy-family implementations;
- `AUTO` routing;
- performance analytics;
- forward outcome tracking;
- production hardening.

### A9 — Multi-Strategy Engine + Deterministic Auto Router

**Owns:** Trend Following; Mean Reversion; Breakout; the News strategy
integration contract/runtime; Systematic Quant's rules-based mode;
deterministic `AUTO` routing; strategy-specific tests/versioning.

**Does not own:** the backtest performance dashboard; forward outcome
tracking; a production scheduler; the final UI analytics.

### A10 — Historical Signal Evaluation v2

**Owns:** a separately-versioned historical evaluation protocol;
historical/simulated TP/SL outcomes; historical performance metrics;
historical breakdown data; explicit historical evidence labeling;
protected-research-boundary discipline; the `HISTORICAL_SIMULATED`
population/opportunity-count protocol (§6.9's "Performance population
and coverage" — Decision Opportunity/Actionable Signal/`NO_TRADE`/
Unavailable counts for the historical evidence class).

**Does not own:** forward-observed signal tracking; the final
user-facing Performance UI; a production scheduler.

### A11 — Forward Signal Lifecycle & Outcome Tracking

**Owns:** immutable generated-signal identity; the forward state
lifecycle; `TP1`/`TP2`/`TP3` outcome evaluation;
`OPEN`/`TP_HIT`/`SL_HIT`/`EXPIRED`/`AMBIGUOUS`/`INSUFFICIENT_DATA`
semantics; a versioned outcome policy; persistence semantics required
for observed outcomes; the exact forward-observation deduplication/
idempotency mechanism (§6.7's dedup/idempotency principle); the
`FORWARD_OBSERVED` population/opportunity-count protocol (§6.9).

**Does not own:** the final aggregate analytics UI; the full
production-hardening infrastructure.

### A12 — Performance Analytics + Product UI

**Owns:** the analytics API/aggregation; `TP-vs-SL Win Rate`; the
required breakdowns; mandatory sample sizes; historical-vs-forward
separation; Analyze-page selection enhancements; the Performance page;
recent-outcome presentation; exposing the population/coverage counts
(§6.9) — Analysis/Decision Opportunity Count, Actionable Signal Count,
`NO_TRADE` Count, Unavailable/Unevaluable Count, and Signal Coverage —
alongside every `TP-vs-SL Win Rate` so it is never read without
knowing how selective the system was; presenting `FORWARD_OBSERVED`
results labeled as forward-observed **signal outcome** performance,
never as executed/realized trading performance (§6.6).

**Does not own:** auth/runtime hardening; production scheduler
resilience; provider SLOs/circuit breakers.

### A13 — Production Hardening & Operational Runtime

**Owns:** the complete old-A7 production-hardening scope (§6.19), plus
production operation of the new scanner/outcome capabilities introduced
by A8–A12.

### A14 — Supervisor UAT / Final Product Acceptance

**Owns:** end-to-end supervisor acceptance; regression verification;
evidence that the requested supervisor functionality is covered;
release-readiness decision. A14 must not become another
feature-development bucket.
