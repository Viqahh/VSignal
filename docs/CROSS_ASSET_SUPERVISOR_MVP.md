# Cross-Asset Supervisor MVP — Market Universe Foundation (D156 → D157 → D158)

**Status: `DONE / ACCEPTED` (D158).** Final external review of the
D156 + D157 lineage: **PASS — P0 = 0 · P1 = 0 · P2 = 0.** Accepted head
`be6b746829f1960a96df8e9b9bf5d15a248be874` (D157) with CI run
`35819269901` `completed`/`success` on both `engine` and `web` for exactly
that SHA as the acceptance gate.

**Accepted lineage:** **D156** implemented the foundation — canonical
identity, the provider-neutral data boundary, the catalog API and the
supervisor-visible UI. **D157** closed the D156 external review
(P0 = 0 · P1 = 7 · P2 = 2, all nine; see §9). **D158** is the acceptance.

The statements in §§1-9 record that accepted foundation checkpoint. The
current D163B runtime status is additive and recorded in §10.

**What acceptance covers: the market-universe foundation only.**

- The **canonical 12-instrument universe is accepted unchanged** — four
  FX majors, gold and silver, WTI and Brent, and four cash indices.
- The **provider-neutral boundary is accepted**: canonical identity
  independent of vendor spelling, the `CrossAssetProvider` protocol, the
  `CrossAssetCandle` invariants, and fail-closed behaviour throughout.

**What acceptance does NOT cover, stated explicitly:**

- **At the D158 checkpoint, no cross-asset BUY/SELL signal existed.** No direction, strength,
  entry, stop loss, take profit or risk level, for any cross-asset
  instrument. Cross-asset strategy and risk calibration remains
  unvalidated, and no accepted crypto threshold is reused.
- **No cross-asset historical performance exists** — no replay, win rate,
  Signal Coverage, profitability or accuracy figure.
- **Twelve Data live connectivity has NOT been tested or accepted.**
  Every test in this lineage ran against a mocked transport; zero provider
  requests were made. `PROVIDER_CONFIGURED` is a configuration statement,
  never a connectivity claim (§9.5).

**Next: Forex / Gold / Silver provider setup and connectivity =
`UNLOCKED / NEXT`** — not started. That slice owns the Twelve Data
credential setup and the first controlled live request; it is the only
thing that may ever introduce a live data status.

**Energy and index provider mappings remain unresolved by design** and are
*not* a defect closed by this acceptance. `WTIUSD`, `BRENTUSD`, `SPX`,
`NDX`, `DJI` and `DAX40` stay `provider=None` until a benchmark/vendor
contract is verified, and **no ETF may ever substitute for an index**.

**Historical replay: `PAUSED / STILL UNLOCKED`.** The next A10B slice was
unlocked by D155 and has not started. This supervisor MVP is a controlled
priority insertion *before* it, not a cancellation of it.

**A10 remains `ACTIVE / NOT COMPLETE`.** Nothing here invalidates the
accepted crypto work: the accepted production dataset
`historical-dataset-v0.1` — 28/28 canonical series, 8,342,336 candles,
hash `ff6c2b59af56f795953eeaf245a0f93dcdf8a6734e8fc9354163a2cb11706df7` —
is untouched by D156, D157 and D158, and A10B2 stays `DONE / ACCEPTED`
(D155). No accepted A0-A9 behaviour changed.

## 1. Canonical cross-asset universe

Twelve instruments across four asset classes. VSignal owns the identity;
a vendor owns only a spelling.

| Asset class | Instruments |
|---|---|
| `FOREX` | `EURUSD`, `GBPUSD`, `USDJPY`, `AUDUSD` |
| `METAL` | `XAUUSD` (Gold), `XAGUSD` (Silver) |
| `ENERGY` | `WTIUSD` (WTI Crude), `BRENTUSD` (Brent Crude) |
| `INDEX` | `SPX` (S&P 500), `NDX` (Nasdaq 100), `DJI` (Dow Jones), `DAX40` (DAX 40) |

The accepted crypto universe — `BTCUSDT`, `ETHUSDT`, `BNBUSDT`,
`SOLUSDT` — is **unchanged and separate**. It is not absorbed into this
registry, `app/market_data/` is untouched, and there is no `CRYPTO`
member of `AssetClass`.

The seven canonical timeframes `M1 M5 M15 M30 H1 H4 D1` are **reused**
from the accepted v2/v3 contract (`app.trading_modes.domain`), not
redefined. `CROSS_ASSET_TIMEFRAMES` is derived from that contract, so the
two cannot drift.

## 2. Provider-neutral architecture

`services/engine/app/cross_asset/` is a sibling package:

| Module | Owns |
|---|---|
| `domain.py` | `AssetClass`, `VolumeSemantics`, the immutable `InstrumentSpec` registry, instrument/timeframe validation |
| `providers.py` | `CrossAssetCandle` DTO, the `CrossAssetProvider` protocol, the frozen instrument→vendor mapping |
| `twelve_data.py` | the one concrete adapter (spot FX + spot metals) |
| `settings.py` | package-local credentials |
| `catalog.py` | the server-owned catalog the UI reads |
| `errors.py` | the typed fail-closed vocabulary |

Identity never depends on a vendor: `PROVIDER_MAPPINGS` is the only place
a vendor ticker exists, and a vendor spelling is never accepted as an
input identity (`validate_instrument("EUR/USD")` raises).

Credentials live in a package-local `CrossAssetSettings`, **not** in the
accepted `app/config.py` — adding a sibling boundary's secrets to an
accepted application config would broaden that surface for no reason.
Only credential *presence* is ever exposed; the value never leaves the
adapter, never appears in an error message and never reaches the browser.

## 3. Provider capability differences, stated honestly

**Twelve Data** is the intended primary candidate for FX and metals, and
six vendor tickers are frozen: `EUR/USD`, `GBP/USD`, `USD/JPY`,
`AUD/USD`, `XAU/USD`, `XAG/USD`.

**Energy and indices are deliberately unresolved.** A mapping with no
verified ticker is represented explicitly as
`ProviderMapping(provider=None, provider_ticker=None)` with a recorded
reason — never guessed:

- **Crude oil** — a guessed commodity ticker can silently resolve to a
  different contract, benchmark or continuation series. Wrong data that
  looks right is worse than no data.
- **Indices** — no vendor has been selected and no entitlement verified.
  Alpha Vantage `INDEX_DATA` is an allowed future candidate. **A tracking
  ETF is not an acceptable substitute**: an SPY share price is a
  different instrument from the S&P 500 level, and presenting one as the
  other would be fabricated data. No `SPY`-for-`SPX`, no `QQQ`-for-`NDX`.

Membership in `CrossAssetProviderId` is *not* an entitlement claim; it
only says an adapter exists.

**Fail closed, always.** An unresolved mapping, an absent credential, a
transport fault, a non-200 status, the vendor's in-band `status: error`
(returned with HTTP 200), a malformed body or a non-ascending page each
raise a typed error. No synthesized bar, no padded gap, no proxy
instrument, no substituted ticker.

## 4. Volume semantics

Volume is **not** comparable across asset classes, so each instrument
declares what its volume means:

| Semantics | Applies to | Meaning |
|---|---|---|
| `NO_EXCHANGE_VOLUME` | spot FX, spot metals, **cash indices** | No consolidated traded volume exists for the instrument itself. `volume` is `None`, and the DTO **rejects** any non-`None` value. |
| `UNKNOWN` | energy | No vendor or benchmark contract is frozen, so the semantics are not yet known. |
| `EXCHANGE_VOLUME` | (none yet) | Consolidated exchange volume is meaningful and may be populated. |

`volume=None` is a first-class, honest value. It is **never** coerced to
`0`, and the Twelve Data adapter explicitly discards whatever the vendor
puts in that field for spot FX and metals rather than relabelling a tick
count as exchange volume.

**Cash indices (D157).** `SPX`, `NDX`, `DJI` and `DAX40` are computed
levels, not traded instruments, so they have no volume of their own.
Constituent share volume belongs to the constituents, and index-future or
ETF volume belongs to a different instrument — attaching either to the
index level would be exactly the substitution this package refuses to
make. They are therefore `NO_EXCHANGE_VOLUME`, and a non-`None` volume on
one of them is a validation error.

## 5. Session and calendar differences

Crypto trades continuously; the cross-asset universe does not.

- **FX and spot metals** run roughly Sunday 22:00 UTC to Friday 22:00 UTC
  with a daily rollover break, and they close at weekends.
- **Energy** follows its exchange's contract calendar, including contract
  roll.
- **Cash indices** trade only during their own regional exchange session
  and observe that market's holiday calendar; `DAX40` is a different
  session and a different currency of denomination (`EUR`) from the three
  US indices.

Consequences recorded now, before any evaluation work: a "missing" bar
outside a session is **not** a gap, bar counts per calendar period are
**not** comparable across asset classes, and any future cross-asset
historical evaluation needs its own session/calendar model. D156 neither
implements nor assumes one.

## 6. D156 guard: no crypto-threshold reuse

The accepted A9 strategy families, thresholds, risk levels, TP/SL
geometry and `AUTO` routing were calibrated and validated on **crypto**
data only. None of it is applied to a cross-asset instrument, in any
form, anywhere in D156. There is no cross-asset signal endpoint, no
direction, no strength, no entry, no stop loss, no take profit and no
risk level.

Two mechanical guards enforced the D156 boundary:

- **Engine** — cross-asset instruments are not in `SUPPORTED_SYMBOLS`, so
  `/api/v1|v2|v3/analysis/{symbol}` rejects them with
  `UNSUPPORTED_SYMBOL`; the cross-asset prefix exposes only the catalog
  and a candles route.
- **Web** — the market selection is a tagged union, and the Analyze
  action returns early unless the selection is `CRYPTO`.

## 7. D156 supervisor-visible surfaces

`GET /api/v1/cross-assets` returns server-owned canonical metadata per
instrument: instrument, display name, asset class, quote currency,
denomination, the seven supported timeframes, volume semantics, data
status, vendor name where resolved, and the reason where it is not. No
API key, no vendor base URL and no vendor ticker is ever serialized.

`GET /api/v1/cross-assets/{instrument}/candles` is the provider-neutral
candle boundary. Without a frozen ticker or a credential it returns
`CROSS_ASSET_PROVIDER_NOT_AVAILABLE` (503) rather than anything
resembling data; for `D1` it returns
`CROSS_ASSET_PROVIDER_TIMEFRAME_UNSUPPORTED` (503) — see §9.3.

**`data_status` is a configuration statement, not a connectivity claim
(D157).** `PROVIDER_CONFIGURED` means a vendor ticker is frozen and a
non-blank credential is present, so a fetch *may be attempted*. It does
**not** mean the key is valid, the plan is entitled to the instrument, or
the vendor is reachable — the catalog performs no provider request, so it
cannot know any of that. There is deliberately no "connected" status; one
can only be introduced by a later controlled slice that performs a real,
successful request.

At D156 the UI showed five groups — Crypto, Forex, Logam, Energi, Indeks Saham —
in one native grouped `<select>`, identical on mobile and desktop. The
server catalog is the source of truth; the browser hardcodes no
instrument list and no vendor semantics. For a cross-asset instrument it
distinguishes **"Penyedia data sudah dikonfigurasi"** from **"Penyedia
data belum tersedia"**, shows no price, and on Analyze shows only:

> Analisis sinyal lintas aset sedang dikalibrasi.
> Data pasar tersedia terpisah dari validasi performa.

These markets are **not** labelled "coming soon" — they are part of the
official VSignal market universe. D163B supersedes the Analyze behavior for
the exact verified runtime-ready capabilities listed in §10.

## 8. Historical evaluation for cross-assets is separate future evidence

The accepted A10 dataset, its hash and its verification protocol are
**crypto-only**. Nothing in D156 extends them, and the accepted
`historical-dataset-v0.1` contract — frozen universe, frozen window,
`BINANCE_SPOT_PUBLIC_KLINES`, `BINANCE`/`CRYPTO` identity — is unchanged.

Any future cross-asset historical evidence would need its own dataset,
its own provider verification, its own session/calendar model and its own
acceptance. It may **never** borrow the crypto dataset's hash, coverage
or acceptance as evidence for a cross-asset instrument. **No cross-asset
win rate, Signal Coverage, profitability, accuracy or historical
performance number exists**, and D156 produced none.

## 9. D157 external-review hardening

D156 external review returned **P0 = 0 · P1 = 7 · P2 = 2**. All nine are
closed below. Independent review of the D156 + D157 lineage then returned
**PASS — P0 = 0 · P1 = 0 · P2 = 0**, and **D158 accepted it**.

### 9.1 Web E2E contract (P1)

D156 deliberately replaced the crypto-only "Simbol" dropdown with the
grouped "Pasar" selector, but the accepted A9 E2E still queried
`getByLabel("Simbol")`, so CI failed. The **E2E contract was updated, not
the UI reverted**: Scenario 1 now asserts the Crypto group still holds
exactly BTC/ETH/BNB/SOL in order, plus each cross-asset group's exact
membership, with the accepted timeframe/style/strategy universes
unchanged. Three scenarios were added — crypto still reaches the accepted
v3 flow after visiting a cross-asset, a cross-asset **never** calls
`/api/v3/analysis`, and the calibration/status copy renders with no
"coming soon", no connectivity claim and no quoted level — and Scenario 8
now checks the grouped selector on a phone viewport.

Fixed along the way: the notice section's `aria-label="Status data
pasar"` collided with the "Pasar" selector for accessible-name lookups,
so two regions announced the same name. It is now **"Status penyedia
data"** — more accurate after §9.5 as well.

### 9.2 Canonical candle invariants (P1)

`CrossAssetCandle` now validates at **model level**. D156 checked
`high >= low` in a field validator, which sees only fields declared
before it — a rule that silently does nothing if field order changes.
The model validator has the whole object, so it guarantees: the
instrument is canonical; `asset_class` matches that instrument's
canonical class; the timeframe is one of the accepted seven; `open_time`
is aware **and** normalized to UTC; every OHLC value is finite (`NaN`
survives `Decimal(str)` and then fails every ordering comparison
silently); `low <= open <= high`, `low <= close <= high`, `high >= low`;
volume is finite and non-negative when present; and volume is `None` for
every `NO_EXCHANGE_VOLUME` instrument.

### 9.3 Twelve Data D1 time semantics (P1)

D156 assumed `timezone=UTC` made `1day` timestamps UTC. The vendor
documents that parameter as **intraday-only**, so a daily row's
`datetime` is a session date with no verified exchange, session-close
convention or effective instant for spot FX and metals — attaching UTC
midnight would have invented a timestamp.

**A product timeframe and a provider fetch capability are now distinct.**
`D1` remains part of VSignal's canonical timeframe universe and is still
advertised in `supported_timeframes`; the Twelve Data adapter fails
closed on it with the typed `ProviderTimeframeUnsupported`
(`CROSS_ASSET_PROVIDER_TIMEFRAME_UNSUPPORTED`, 503) before any request.
`M1`/`M5`/`M15`/`M30`/`H1`/`H4` remain provider-capable. A verified D1
session-date policy is future work.

### 9.4 Closed-bar truth (P1)

D156 set `is_closed=True` unconditionally, which would have labelled the
vendor's running bar complete. Closedness is now **derived**:
`open_time + canonical interval <= reference_time`, against a clock
**injected into the adapter**, and any bar that is not yet closed is
**dropped**. Nothing partial is ever returned, the exact boundary counts
as closed, and no test depends on a wall clock.

### 9.5 Catalog status truthfulness (P1)

Credential presence is not connectivity. `DATA_CONNECTED` is **gone**,
replaced by `PROVIDER_CONFIGURED`, and the UI copy changed from "Data
pasar terhubung" to "Penyedia data sudah dikonfigurasi". Engine enum, web
zod schema, UI copy and tests moved together; a test asserts no status
value contains "CONNECT" and the rendered page never says "terhubung".

### 9.6 Cash index volume (P1)

`SPX`/`NDX`/`DJI`/`DAX40` moved from `UNKNOWN` to `NO_EXCHANGE_VOLUME`
and now reject a non-`None` volume — see §4. Energy stays `UNKNOWN`.

### 9.7 Settings and error narrowing (P1 + P2)

A whitespace-only `TWELVE_DATA_API_KEY` now counts as **missing**: it is
a mis-set variable, not a credential, and treating it as present would
report a provider as configured and then fail at the vendor with an
opaque auth error. `validate_cross_asset_timeframe` catches only the
accepted `UnsupportedTimeframe` instead of bare `Exception`, so a genuine
`AttributeError` or `TypeError` inside the accepted validator can no
longer be disguised as "unsupported timeframe".

### 9.8 What D157 did not change

The canonical 12-instrument universe, the frozen vendor mappings (still
six, with energy and indices unresolved), the no-ETF-as-index rule, the
absence of any cross-asset signal, the accepted crypto `market_data` and
v1/v2/v3 analysis semantics, the A10 dataset and its hash, and the A10
replay state are all untouched. No provider call, no API-key setup, no
dataset access, no replay or performance work, no research change.

## 10. D163B functional runtime

**Status: `IMPLEMENTED / EXTERNAL_REVIEW_PENDING`.** D163B adds a dedicated
`POST /api/v1/cross-assets/analysis` boundary; it does not route any
cross-asset instrument through crypto v1/v2/v3 or reuse crypto-calibrated
thresholds. Runtime capability is derived from `VERIFIED_CAPABILITIES`:

| Data shape | Exact runtime-ready instruments | Runtime mode |
|---|---|---|
| M15 OHLC | `EURUSD`, `GBPUSD`, `USDJPY`, `AUDUSD`, `XAUUSD` | Closed-candle technical analysis |
| D1 OHLC | `SPX`, `DJI` | Closed daily-candle technical analysis |
| Daily reference | `XAGUSD`, `WTIUSD`, `BRENTUSD` | Value/return-series analysis; never synthesized OHLC |

OHLC supports `AUTO`, `TREND_FOLLOWING`, `MEAN_REVERSION`, `BREAKOUT`
and `SYSTEMATIC_QUANT`; reference series excludes `BREAKOUT`, and all
cross-asset modes exclude `NEWS`. The engine returns deterministic
`BUY`/`SELL`/`NO_TRADE`; Signal Strength is a 0-100 rule-confluence score,
not probability, accuracy or win rate. Actionable OHLC levels use explicit
Forex/Metal/Index policies; oil levels use observed reference-series return
volatility and never ATR or invented highs/lows.

`NDX` and `DAX40` remain canonical and visible but have no verified runtime
capability, so analysis fails closed without a signal or synthetic price.
`XAGUSD` is runtime-ready only as an Alpha Vantage daily reference series; it
does not have Silver OHLC or M15 semantics. The UI enforces the compatibility matrix, validates the BFF contract,
shows data recency/semantics, and stores the exact signed runtime artifact in
Signal History. This is current signal history, not historical evaluation.
No provider acceptance probe, backtest, replay, accuracy result, ETF/future
proxy, paid dependency, or A10 change is part of D163B. A10 remains `ACTIVE /
NOT COMPLETE`; historical replay remains `PAUSED / STILL UNLOCKED`.

### D163C runtime hardening and page roles

D163C rejects clearly stale inputs before feature, decision, risk, signing, or
AI work. M15 permits a conservative weekend/session-close window; D1 OHLC and
daily reference series permit bounded session/publication lag. Validated Gemini
output may explain the immutable deterministic artifact, but cannot change its
direction, strength, indicators, or risk levels; every AI failure returns the
complete deterministic fallback.

The product pages remain separate: **Analisis** is quick automatic analysis
(market and timeframe only, with `AUTO` plus the compatible default style),
while **Signal AI** is advanced configurable decision support. Both read the
same server-owned market catalog, route cross-assets only through the dedicated
boundary, and save the same signed cross-asset history artifact. Runtime-ready
markets remain EURUSD/GBPUSD/USDJPY/AUDUSD/XAUUSD at M15, SPX/DJI at D1, and
XAGUSD/WTIUSD/BRENTUSD as daily reference series; NDX/DAX40 remain unavailable.

### D163D Silver runtime unlock

One zero-cost Alpha Vantage `GOLD_SILVER_HISTORY` daily request for `XAG`
PASSed and produced 120 valid dated reference points through 2026-09-23. Exact
`D163D` evidence unlocks `XAGUSD` through the existing reference-series path on
both product pages and the existing signed history artifact. Reference-safe
controls continue to exclude BREAKOUT and NEWS and allow only SWING/POSITION.
No Silver OHLC, ATR, candle/wick or intraday claim is introduced; no A10,
replay, provider mapping, paid-plan, or performance semantics changed.

### D163C.1 History save lifecycle hardening

Quick Analisis and Signal AI bind one idempotency key to each exact signed
cross-asset artifact/token, reuse it for retry, and replace it with a new
artifact. Selection or analysis replacement invalidates the savable state and
save generation, so an older async completion cannot mark newer state as
success or error. The manual save UX, history contract, crypto path and D163D
Silver reference-only semantics are unchanged.

### D163E product UX parity

Quick Analisis and Signal AI now present Crypto and cross-asset artifacts with
the same decision hierarchy and user-facing section language. Technical signal
is visibly separate from the final risk-qualified decision, numeric evidence is
formatted for display, fixed cross-asset intervals identify the verified data
constraint, and deterministic explanation fallback is described without raw
status codes. Daily-reference output remains reference-only; no OHLC, intraday,
news, provider, A10, replay, or unavailable-market capability was added.

### D163F evidence-backed timeframe expansion

The four Forex majors now run on genuine Twelve Data OHLC at all seven
canonical timeframes. XAUUSD runs at M1/M5/M15/M30/H1/H4; its sole D1 request
timed out and was not retried or promoted. Runtime resolution, provider
dispatch, freshness checks and both product selectors now follow the exact
verified evidence rows. Twelve Data D1 stays a genuine date-keyed
`DailyOhlcBar`, never a fabricated UTC candle.

Silver and Oil remain Alpha Vantage `DAILY_REFERENCE` only, SPX/DJI remain FMP
D1 only, and NDX/DAX40 remain unavailable. These gaps are explicit and make
D163F `IMPLEMENTED / REVIEW_PENDING`, not completion of the overall
multi-timeframe product target. D163E also remains review-pending. No crypto,
NEWS, risk, History, A10/replay or provider-secret contract changed.

### D163F.1 provider-gap expansion

Official free-tier discovery identified Massive as the only credible provider
for remaining canonical OHLC cells: XAUUSD D1, all seven XAGUSD intervals and
all seven NDX intervals. Exactly 15 sequential requests, with zero retries,
returned 120 genuine OHLC observations per cell and became exact `D163F.1`
evidence. Runtime selection remains evidence-driven: XAUUSD uses Twelve Data
for M1 through H4 and Massive for D1; XAGUSD and NDX use Massive for all seven
timeframes. No feeds are merged. D1 remains a date-keyed `DailyOhlcBar`.

WTIUSD/BRENTUSD remain Alpha Vantage daily-reference only; SPX/DJI remain FMP
D1 only; DAX40 remains unavailable. Those missing OHLC cells have no truthful
zero-cost candidate under the audited provider entitlements. D163F.1 and D163E
remain `IMPLEMENTED / REVIEW_PENDING`; final product parity still awaits
external review plus the separate Figma integration/UAT. No proxy, future,
CFD, aggregation, synthetic candle or paid plan was used.
