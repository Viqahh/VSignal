# Cross-Asset Supervisor MVP — Market Universe Foundation (D156)

**Status: `ACTIVE / IMPLEMENTATION`.** D156 is the foundation slice only:
canonical identity, a provider-neutral data boundary, the catalog API and
the supervisor-visible UI. It is **not** accepted, and it deliberately
ships **no cross-asset signal**.

**Historical replay: `PAUSED / STILL UNLOCKED`.** The next A10B slice was
unlocked by D155 and has not started. This supervisor MVP is a controlled
priority insertion *before* it, not a cancellation of it.

**A10 remains `ACTIVE / NOT COMPLETE`.** Nothing here invalidates the
accepted crypto work: the accepted production dataset
`historical-dataset-v0.1` — 28/28 canonical series, 8,342,336 candles,
hash `ff6c2b59af56f795953eeaf245a0f93dcdf8a6734e8fc9354163a2cb11706df7` —
is untouched by D156, and A10B2 stays `DONE / ACCEPTED` (D155). No
accepted A0-A9 behaviour changed.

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
| `NO_EXCHANGE_VOLUME` | spot FX, spot metals | No central exchange exists, so no consolidated traded volume exists. `volume` is `None`. |
| `UNKNOWN` | energy, indices | No vendor is frozen, so the semantics are not yet known. |
| `EXCHANGE_VOLUME` | (none yet) | Consolidated exchange volume is meaningful and may be populated. |

`volume=None` is a first-class, honest value. It is **never** coerced to
`0`, and the Twelve Data adapter explicitly discards whatever the vendor
puts in that field for spot FX and metals rather than relabelling a tick
count as exchange volume.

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

## 6. No crypto-threshold reuse

The accepted A9 strategy families, thresholds, risk levels, TP/SL
geometry and `AUTO` routing were calibrated and validated on **crypto**
data only. None of it is applied to a cross-asset instrument, in any
form, anywhere in D156. There is no cross-asset signal endpoint, no
direction, no strength, no entry, no stop loss, no take profit and no
risk level.

Two mechanical guards enforce this:

- **Engine** — cross-asset instruments are not in `SUPPORTED_SYMBOLS`, so
  `/api/v1|v2|v3/analysis/{symbol}` rejects them with
  `UNSUPPORTED_SYMBOL`; the cross-asset prefix exposes only the catalog
  and a candles route.
- **Web** — the market selection is a tagged union, and the Analyze
  action returns early unless the selection is `CRYPTO`.

## 7. Supervisor-visible surfaces

`GET /api/v1/cross-assets` returns server-owned canonical metadata per
instrument: instrument, display name, asset class, quote currency,
denomination, the seven supported timeframes, volume semantics, data
status, vendor name where resolved, and the reason where it is not. No
API key, no vendor base URL and no vendor ticker is ever serialized.

`GET /api/v1/cross-assets/{instrument}/candles` is the provider-neutral
candle boundary. Without a frozen ticker or a credential it returns
`CROSS_ASSET_PROVIDER_NOT_AVAILABLE` (503) rather than anything
resembling data.

The UI shows five groups — Crypto, Forex, Logam, Energi, Indeks Saham —
in one native grouped `<select>`, identical on mobile and desktop. The
server catalog is the source of truth; the browser hardcodes no
instrument list and no vendor semantics. For a cross-asset instrument it
distinguishes **"Data pasar terhubung"** from **"Penyedia data belum
tersedia"**, shows no price, and on Analyze shows only:

> Analisis sinyal lintas aset sedang dikalibrasi.
> Data pasar tersedia terpisah dari validasi performa.

These markets are **not** labelled "coming soon" — they are part of the
official VSignal market universe today. Only the signal calibration and,
for some instruments, the data integration are pending.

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
