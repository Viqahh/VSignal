# Cross-Asset Zero-Cost Data Capability (D159)

**Status: `ZERO-COST DATA CAPABILITY = IMPLEMENTED / REVIEW_PENDING`.**
Not accepted; external review required.

**Cross-Asset Foundation remains `DONE / ACCEPTED` (D158)** — its
canonical 12-instrument universe and every accepted semantic is
unchanged. **Historical replay remains `PAUSED / STILL UNLOCKED`** and
**A10 remains `ACTIVE / NOT COMPLETE`**; the accepted crypto dataset and
its hash were not touched.

**$0/month, mechanically.** Every probe targets a provider free tier. No
paid plan was added, activated, recommended or required, and a provider
refusal is **recorded as a limitation, never worked around or upgraded**.

**No signal work.** D159 adds no BUY/SELL, direction, entry, stop loss,
take profit or risk level, and produces no performance, win rate, Signal
Coverage or accuracy figure.

## 1. Honest data types

A provider's output is not automatically a candle. Three concepts stay
distinct so a single value can never become a bar:

| Type | What it is | What it is not |
|---|---|---|
| `CrossAssetCandle` (accepted, frozen) | real OHLC, analysable | — |
| `ProviderQuote` | one current/reference price | not a candle, not history |
| `ReferenceSeriesPoint` | a **date** + one value | not OHLC, no intraday instant |

`ProviderQuote` and `ReferenceSeriesPoint` have **no OHLC fields at all**,
so nothing can be silently widened into a bar. `open = high = low = close
= value` is never constructed, and volume is never fabricated. A daily
benchmark carries a `date`, not a datetime — inventing a UTC instant for
it would repeat the D1 mistake D157 closed.

## 2. Capability model

Product support and provider capability are separate questions.

`DataKind`: `INTRADAY_CANDLES`, `D1_CANDLES`, `SPOT_QUOTE`,
`DAILY_REFERENCE`, `UNAVAILABLE`.
`CapabilityStatus`: `PASS`, `ENTITLEMENT_UNAVAILABLE`, `BLOCKED`,
`CREDENTIAL_MISSING`, `NOT_PROBED`.

Capability is recorded **per provider × instrument × data kind**, and for
candles per timeframe. The seven canonical VSignal timeframes remain the
product universe; actual data capability is a subset and is **never**
inferred from an instrument merely existing. A `PASS` at `M15` records
`M15 only` and explicitly does not imply the other six.

`VERIFIED_CAPABILITIES` is the one place a capability becomes a claim,
and only a real request that returned real data may populate it. The
catalog reads it; **the catalog performs no provider request**.

## 3. Candidate registries — candidates, not accepted mappings

| Provider | Instruments | Candidate spelling |
|---|---|---|
| Twelve Data | EURUSD, GBPUSD, USDJPY, AUDUSD | `EUR/USD`, `GBP/USD`, `USD/JPY`, `AUD/USD` |
| Twelve Data | XAUUSD, XAGUSD, WTIUSD, BRENTUSD | `XAU/USD`, `XAG/USD`, `WTI/USD`, `XBR/USD` |
| Alpha Vantage | XAUUSD, XAGUSD, WTIUSD, BRENTUSD | `XAU`, `XAG`, `WTI`, `BRENT` |
| FMP | SPX, NDX, DJI, DAX40 | `^GSPC`, `^NDX`, `^DJI`, `^GDAXI` |

These are **probe candidates**. Nothing promotes them into the accepted
`PROVIDER_MAPPINGS` automatically — energy and index mappings there
remain `provider=None` after D159. The registries are closed: **no
arbitrary provider ticker can be supplied**, by a caller or on the
command line.

**No ETF or future is ever substituted.** `SPY`/`QQQ`/`DIA`/`IVV`/`VOO`/
`ES`/`NQ`/`YM`/`FDAX` are asserted absent from every candidate registry,
and the FMP adapter rejects a response whose returned symbol differs from
the one requested — a vendor-side redirect to a tracking ETF cannot pass
as the cash index.

## 4. Adapters

**Twelve Data** — the accepted adapter, extended with `probe_candidate()`
that reuses the **same transport and the same parser** as the production
fetch. There is no duplicate parser, so a probe cannot accept data the
production path would reject. In-band `status: error` bodies are now
classified: `401/403` → `ENTITLEMENT_UNAVAILABLE`, `429` → rate limited.

**Alpha Vantage** — a new minimal read-only adapter for metals spot,
metals daily and the WTI/Brent benchmarks. It reads
`ALPHA_VANTAGE_API_KEY` through this package's **own** settings and does
not touch, import or change the accepted A9 NEWS provider or its
semantics. Metals daily yields a candle **only when all four OHLC fields
are genuinely supplied**, and degrades to reference points otherwise. A
`"."` non-publication marker is skipped, never carried forward. Alpha
Vantage refuses in-band under HTTP 200, so every body is classified
before parsing.

**FMP** — a new minimal cash-index EOD adapter. Requires all four OHLC
fields; a close-only row is rejected rather than widened. Any `volume`
the vendor sends is **discarded** — `SPX`/`NDX`/`DJI`/`DAX40` are
`NO_EXCHANGE_VOLUME`.

All three: typed errors, bounded timeouts, sanitized messages, no key or
raw body in any error, and no fallback that changes instrument identity.

## 5. Operator preflight

    python scripts/preflight_free_cross_asset_data.py plan            # offline
    python scripts/preflight_free_cross_asset_data.py preflight-free  # one pass

Sequential, **one request per probe, no retries**, no polling, no loops,
no bulk download. No provider ticker can be passed in. Credentials are
read only through package settings — the script never opens, reads or
prints `.env`, and never dumps the environment. Output carries
instrument, provider, data kind, status, a count and a date only: no
price, no payload, no URL, no header, no key. A missing credential means
**zero requests for that provider** and never blocks the others.

## 6. D159 controlled live result — one pass

**Requests spent: Alpha Vantage 6, Twelve Data 0, FMP 0. Total 6.**

| Instrument | Provider | Capability probed | Result |
|---|---|---|---|
| EURUSD, GBPUSD, USDJPY, AUDUSD | Twelve Data | `INTRADAY_CANDLES` | `CREDENTIAL_MISSING` — no request made |
| XAUUSD, XAGUSD, WTIUSD, BRENTUSD | Twelve Data | `INTRADAY_CANDLES` | `CREDENTIAL_MISSING` — no request made |
| XAUUSD | Alpha Vantage | `SPOT_QUOTE` | `BLOCKED` |
| XAGUSD | Alpha Vantage | `SPOT_QUOTE` | `BLOCKED` — free daily budget exhausted |
| XAUUSD, XAGUSD | Alpha Vantage | `D1_CANDLES` | `BLOCKED` — free daily budget exhausted |
| **WTIUSD** | **Alpha Vantage** | **`DAILY_REFERENCE`** | **PASS — 5 points, latest 2026-09-09** |
| **BRENTUSD** | **Alpha Vantage** | **`DAILY_REFERENCE`** | **PASS — 5 points, latest 2026-09-09** |
| SPX, NDX, DJI, DAX40 | FMP | `D1_CANDLES` | `CREDENTIAL_MISSING` — no request made |

**Two capabilities verified**, both recorded in `VERIFIED_CAPABILITIES`:
`WTIUSD` and `BRENTUSD` → `DAILY_REFERENCE`. That is a published daily
benchmark — one value per date. **It is not OHLC, not intraday, and not
historical evidence**, and it is not recorded as any kind of candle.

**The metals results are inconclusive, not a denial.** The Alpha Vantage
free daily request budget was exhausted part-way through the run — that
key is shared with the accepted A9 NEWS provider — so `XAUUSD` and
`XAGUSD` were blocked *before* any entitlement verdict. Nothing is
recorded for them, and re-probing needs a fresh daily budget, not a paid
plan.

**Twelve Data and FMP were never contacted**: no credential is
configured, so zero requests were made and nothing is claimed.

### Free credentials still needed (no paid plan)

* **`TWELVE_DATA_API_KEY`** — Twelve Data Basic **free**. Unblocks the
  four FX majors and the XAU/XAG/WTI/XBR capability probes.
* **`FMP_API_KEY`** — Financial Modeling Prep Basic **free**. Unblocks the
  cash-index EOD probe.

Until they exist, those instruments stay `PROVIDER_NOT_AVAILABLE` with no
verified capability — which is what the catalog and the UI say.

## 7. UI

The supervisor surface gains **one capability sentence** per cross-asset
instrument, from the server catalog's verified capabilities: *"Data
intraday tersedia"*, *"Data harian tersedia"*, *"Harga referensi
tersedia"* or *"Provider belum tersedia"*. A daily benchmark reads as
*reference price*, never as daily candle data.

No raw provider price is displayed. No BUY/SELL, entry, stop loss, take
profit, win rate, accuracy or Signal Coverage appears for any
cross-asset instrument, and **catalog rendering makes no provider HTTP
call** — asserted by a test over every `fetch` the page issues.
