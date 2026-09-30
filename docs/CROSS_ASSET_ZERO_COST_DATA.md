# Cross-Asset Zero-Cost Data Capability (D159-D162)

**Status: `ZERO-COST DATA CAPABILITY = DONE / ACCEPTED` (D162).**

**D159 external review: P0 = 0 · P1 = 4 · P2 = 1** — closed by D160, §8.
**D160 external review: P0 = 0 · P1 = 2 · P2 = 1** — closed by D161, §9.
**D159-D161 are accepted through the D162 closure.** Neither D160 nor D161
made any live provider request.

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
| `CrossAssetCandle` (accepted, frozen) | real OHLC at a real instant | — |
| `ProviderQuote` | one current/reference price | not a candle, not history |
| `ReferenceSeriesPoint` | a **date** + one value | not OHLC, no intraday instant |
| `DailyOhlcBar` (D160) | real OHLC keyed by a **session date** | not a `CrossAssetCandle`: no invented `open_time` |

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
| Alpha Vantage | XAUUSD, XAGUSD (dedicated commodity APIs), WTIUSD, BRENTUSD | `XAU`, `XAG`, `WTI`, `BRENT` |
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

**Alpha Vantage** — a minimal read-only adapter for metals spot, metals
daily and the WTI/Brent benchmarks, using the **dedicated commodity
functions** `GOLD_SILVER_SPOT` and `GOLD_SILVER_HISTORY` (D160). It reads
`ALPHA_VANTAGE_API_KEY` through this package's **own** settings and does
not touch, import or change the accepted A9 NEWS provider or its
semantics. `GOLD_SILVER_HISTORY` is a daily close/reference series, **not a verified
OHLC feed**, so it yields `ReferenceSeriesPoint` values only and no
candle is ever constructed from it. A `"."` non-publication marker is
skipped, never carried forward. Alpha
Vantage refuses in-band under HTTP 200, so every body is classified
before parsing.

**FMP** — a minimal cash-index EOD adapter on the current stable
endpoint `/stable/historical-price-eod/full?symbol=<candidate>` (D160).
Requires all four OHLC fields; a close-only row is rejected rather than
widened. Output is `DailyOhlcBar` — real OHLC, session date, no invented
instant. Any `volume` the vendor sends is **discarded** —
`SPX`/`NDX`/`DJI`/`DAX40` are `NO_EXCHANGE_VOLUME`.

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

## 8. D160 external-review hardening

D159 external review returned **P0 = 0 · P1 = 4 · P2 = 1**; all five are
closed below. **D160 made no live provider request of any kind**, added
no paid plan, and changed no accepted D158 semantic.

### 8.1 Alpha Vantage metals used the wrong APIs (P1)

D159 routed gold and silver through `CURRENCY_EXCHANGE_RATE` and
`FX_DAILY` — the **FX** surface. A metal is a commodity, not a currency
pair, and reading it through the FX contract reads a different product's
shape.

Both now use the dedicated commodity functions: `GOLD_SILVER_SPOT`
(`symbol=XAU|XAG`) and `GOLD_SILVER_HISTORY`
(`symbol=XAU|XAG`, `interval=daily`). Tests assert the exact path and
query of each, and assert `CURRENCY_EXCHANGE_RATE` and `FX_DAILY` are
**never requested for a metal**.

`GOLD_SILVER_HISTORY` is a daily close/reference series, so it produces
`ReferenceSeriesPoint` only. **No `CrossAssetCandle` is built from it** —
not even when a row happens to carry OHLC-looking fields, which a test
proves directly. Spot output stays `ProviderQuote`.

### 8.2 Date-only data must stay date-only (P1)

`DailyOhlcBar` is new: `provider`, `instrument`, `session_date`, real
OHLC, optional volume, with canonical-instrument validation, finite
decimals, `low <= open/close <= high` and `volume is None` for every
`NO_EXCHANGE_VOLUME` instrument.

It exists because FMP's cash-index EOD supplies **genuine OHLC but only a
session date**. A session's open and close instants depend on the
exchange calendar, holidays and half-days, none of which VSignal has
frozen — so forcing that date into `CrossAssetCandle.open_time` would
invent an instant, exactly the mistake D157 closed for Twelve Data's D1.
`D1_CANDLES` is a real capability; it does not require an intraday
instant to be one. **`CrossAssetCandle` was not weakened** — its naive
and non-UTC rejections and its volume rules are unchanged and retested.

### 8.3 FMP legacy v3 path (P1)

Replaced with the current dedicated stable endpoint
`/stable/historical-price-eod/full?symbol=<candidate>`. The legacy
`/api/v3/historical-price-full` path and its `serietype` parameter are
gone, asserted by a test on the exact path and query. The closed
candidate registry is unchanged (`^GSPC`, `^NDX`, `^DJI`, `^GDAXI`) and
those stay **candidates until live-verified**. Full OHLC is required, a
symbol mismatch is rejected in **both** the envelope and each row, and
volume is discarded. **No ETF or future substitution** — still asserted
against `SPY`/`QQQ`/`DIA`/`IVV`/`VOO`/`ES`/`NQ`/`YM`/`FDAX`.

### 8.4 Capability evidence was lossy (P1)

`instrument -> tuple[DataKind]` dropped two facts that matter: **which
provider** served the data, and **which timeframe** was probed — the
second invites reading one `M15` response as "intraday works".

Replaced with immutable `CapabilityEvidence` records carrying `provider`,
`instrument`, `data_kind`, `timeframe | None`, `scope`
(`CONTROLLED_PREFLIGHT`) and `verified_in`. `timeframe` is `None` only
where the data kind genuinely has none. The catalog and API serialize
these truthfully, for example:

```json
{"provider": "ALPHA_VANTAGE", "instrument": "WTIUSD",
 "data_kind": "DAILY_REFERENCE", "timeframe": null,
 "scope": "CONTROLLED_PREFLIGHT", "verified_in": "D159"}
```

The D159 WTI/Brent observation is **preserved as historical preflight
evidence** and re-recorded in the new shape; **no new request was made**.

### 8.5 UI wording contradicted the evidence (P2)

Production provider mapping and verified capability are different facts
that can legitimately disagree — WTI has no frozen production provider
*and* a verified daily reference series. Saying only "Provider belum
tersedia" contradicted the evidence.

They are now worded apart: the mapping line reads **"Provider produksi
belum ditetapkan"**, while capability reads **"Harga referensi harian
terverifikasi"**. Capability labels keep timeframe specificity — an M15
verification renders **"Data M15 terverifikasi"**, never a blanket "Data
intraday tersedia" — and with nothing verified the line reads "Belum ada
kapabilitas terverifikasi", which is about evidence, not the mapping.

No price, no BUY/SELL, no performance figure, and catalog rendering still
makes no provider HTTP call.

## 9. D161 capability-contract sealing

D160 external review returned **P0 = 0 · P1 = 2 · P2 = 1**; all three are
closed below. **D161 made no live provider request**, added no paid plan,
promoted no candidate, and changed no accepted D158 semantic.

### 9.1 Gold/Silver spot response contract (P1)

The endpoint and parameters were right, but the parser assumed a nested
`data` envelope and a parseable UTC timestamp. The vendor documents the
endpoint and its parameters; it does **not** freeze a response envelope or
a timezone for this field.

`fetch_metal_spot` now routes the **flat top-level record, the nested
`data` object and a single-element `data` list through one strict
parser**, so no envelope can relax another's rules, and an unrecognized
body is a typed error rather than a guess. Price must be a finite
**positive** Decimal. Symbol identity is checked on the envelope **and**
the record, wherever the vendor echoes it.

`ProviderQuote.as_of` is now `datetime | None`, with three explicit rules:

| Provider timestamp | Stored |
|---|---|
| aware, explicit offset | normalized to UTC |
| naive (no established timezone) | **`None`** |
| absent or unparsable | **`None`** |

The local wall clock is **never** substituted -- a guessed observation
time silently mislabels the price. Preflight therefore accepts
`latest_observation = None` for a spot quote.

### 9.2 Result and evidence invariants (P1)

`CapabilityResult` now carries `timeframe: str | None` as **structured
data**. A timeframe living only in `note` cannot be validated, and cannot
be copied into evidence without someone re-typing it.

`CapabilityEvidence` validates relationally, so a malformed record cannot
exist: canonical instrument; provider in `KNOWN_PROVIDER_IDS`; non-blank
`verified_in`; `scope` an `EvidenceScope`; and the timeframe pairing --
`INTRADAY_CANDLES` requires one of `M1/M5/M15/M30/H1/H4` (never `None`,
never `D1`), `D1_CANDLES` requires exactly `D1`, and `SPOT_QUOTE` /
`DAILY_REFERENCE` require `None`. **`UNAVAILABLE` can never be stored as
verified evidence.**

`evidence_from_result(result, verified_in=...)` is the one supported
conversion: pure, field-by-field, and **refused for any status other than
`PASS`** -- a blocked, rate-limited, unentitled or unconfigured probe
observed nothing. The relational rules still apply afterwards, so a
malformed `PASS` cannot smuggle bad evidence through.

The catalog asserts every record's `instrument` equals the entry it is
served under, so a mis-keyed record cannot attribute one market's
capability to another.

The web Zod contract **mirrors** all of it -- provider enum rather than a
free string, exact `CONTROLLED_PREFLIGHT` scope, non-empty `verified_in`,
and the same timeframe/data-kind relationship -- so a malformed record
cannot reach the UI even if one somehow left the engine. A catalog
carrying one is rejected whole.

### 9.3 Stale doc comment (P2)

The `capability.py` note claiming metals go through the FX surface is
gone. They use the dedicated `GOLD_SILVER_SPOT`/`GOLD_SILVER_HISTORY`
commodity endpoints, as §8.1 records.

## 10. D162 acceptance

D162 closed the remaining web/BFF P2 by rejecting a catalog entry whenever
any evidence record's `instrument` differs from its parent entry. The browser
does not duplicate the server's 12-instrument registry; the server remains the
canonical universe authority, while the BFF enforces the parent/child
relationship before any payload reaches the UI.

One controlled free-tier preflight ran sequentially with no retries. It spent
**6 requests: Alpha Vantage 6, Twelve Data 0, FMP 0**. The latter two had no
configured free credential and therefore made zero calls.

| Instrument | Provider | Data kind | Timeframe | Result |
|---|---|---|---|---|
| EURUSD | Twelve Data | `INTRADAY_CANDLES` | M15 | `CREDENTIAL_MISSING` |
| GBPUSD | Twelve Data | `INTRADAY_CANDLES` | M15 | `CREDENTIAL_MISSING` |
| USDJPY | Twelve Data | `INTRADAY_CANDLES` | M15 | `CREDENTIAL_MISSING` |
| AUDUSD | Twelve Data | `INTRADAY_CANDLES` | M15 | `CREDENTIAL_MISSING` |
| XAUUSD | Twelve Data | `INTRADAY_CANDLES` | M15 | `CREDENTIAL_MISSING` |
| XAGUSD | Twelve Data | `INTRADAY_CANDLES` | M15 | `CREDENTIAL_MISSING` |
| WTIUSD | Twelve Data | `INTRADAY_CANDLES` | M15 | `CREDENTIAL_MISSING` |
| BRENTUSD | Twelve Data | `INTRADAY_CANDLES` | M15 | `CREDENTIAL_MISSING` |
| **XAUUSD** | **Alpha Vantage** | **`SPOT_QUOTE`** | — | **`PASS` — 1 quote; provider timestamp unavailable** |
| XAGUSD | Alpha Vantage | `SPOT_QUOTE` | — | `BLOCKED` — free request limit |
| XAUUSD | Alpha Vantage | `DAILY_REFERENCE` | — | `BLOCKED` — free request limit |
| XAGUSD | Alpha Vantage | `DAILY_REFERENCE` | — | `BLOCKED` — free request limit |
| **WTIUSD** | **Alpha Vantage** | **`DAILY_REFERENCE`** | — | **`PASS` — 5 points; latest 2026-09-09** |
| **BRENTUSD** | **Alpha Vantage** | **`DAILY_REFERENCE`** | — | **`PASS` — 5 points; latest 2026-09-09** |
| SPX | FMP | `D1_CANDLES` | D1 | `CREDENTIAL_MISSING` |
| NDX | FMP | `D1_CANDLES` | D1 | `CREDENTIAL_MISSING` |
| DJI | FMP | `D1_CANDLES` | D1 | `CREDENTIAL_MISSING` |
| DAX40 | FMP | `D1_CANDLES` | D1 | `CREDENTIAL_MISSING` |

The three PASS results were converted through `evidence_from_result` with
`verified_in="D162"`; the older D159 WTI/BRENT records remain intact. No
blocked or missing-credential result became evidence. No candidate mapping
was promoted: the XAU result is a quote-only Alpha Vantage capability, oil is
still reference-only rather than OHLC, and the index candidates were not
contacted. Energy and index production mappings therefore remain unresolved.

This acceptance covers provider/data capability and mapping evidence only.
It does **not** accept cross-asset BUY/SELL analysis, strategy calibration,
historical performance, all seven timeframes, or OHLC for all 12 instruments.
Provider spend stayed **$0/month**; no plan or trial was activated, no ETF or
future was substituted, and no credential, request URL, header, raw refusal
body or price was recorded. **A10 remains `ACTIVE / NOT COMPLETE`; historical
replay remains `PAUSED / STILL UNLOCKED`.**

## 11. D163A zero-cost OHLC unlock

All three free credential variables were present through
`CrossAssetSettings`. One fixed sequential preflight spent **18 requests**:
Twelve Data 8, Alpha Vantage 6 and FMP 4, with no retries and no paid plan.

Twelve Data returned `BLOCKED` at the free request limit for all eight M15
candidates, so it produced no new candle evidence. Alpha Vantage repeated the
already accepted XAU spot and WTI/BRENT daily-reference PASS results; those
remain reference data, never OHLC. FMP returned genuine date-keyed D1 OHLC for
**SPX (`^GSPC`)** and **DJI (`^DJI`)**, five bars each through the controlled
probe, with volume discarded. Those two results were converted through
`evidence_from_result(..., verified_in="D163A")`, and their exact FMP mappings
were promoted. **NDX (`^NDX`)** and **DAX40 (`^GDAXI`)** returned HTTP 402 and
are recorded as `ENTITLEMENT_UNAVAILABLE`; their mappings remain unresolved.
The FMP adapter now classifies HTTP 402 as an entitlement refusal rather than a
generic block.

Therefore the exact OHLC-ready cross-assets are **SPX / FMP / D1_CANDLES / D1**
and **DJI / FMP / D1_CANDLES / D1**. This is data readiness only, not signal
readiness: D163B has not started, no cross-asset strategy/risk calibration or
BUY/SELL output exists, and the other ten instruments still have no verified
OHLC capability. Spend remained **$0/month**, with no ETF/futures substitution
and no secret or price recorded.

## 12. D163A.1 Twelve Data free-window confirmation

After a fresh minute boundary plus safety margin, one narrow sequential run
made exactly **6 Twelve Data requests** and zero Alpha Vantage/FMP requests.
`EURUSD`, `GBPUSD`, `USDJPY`, `AUDUSD` and `XAUUSD` each PASSed with four real,
closed M15 OHLC candles. Each PASS was converted through
`evidence_from_result(..., verified_in="D163A1")`; M15 is the only timeframe
proved. `XAGUSD` was `BLOCKED` on its sole request and was not retried or stored
as evidence. WTI/BRENT were deliberately not probed.

The four Forex mappings and the XAUUSD Twelve Data mapping are now
live-verified at M15. XAGUSD retains its existing mapping but has no verified
OHLC capability. Together with D163A, the exact OHLC-ready set is now
**EURUSD, GBPUSD, USDJPY, AUDUSD and XAUUSD at M15**, plus **SPX and DJI at
D1**. No signal, strategy/risk calibration or D163B work was started.

## 13. D163D Silver daily-reference confirmation

After offline validation and credential-presence checking through
`CrossAssetSettings`, exactly **one** Alpha Vantage request was made for
`GOLD_SILVER_HISTORY`, provider symbol `XAG`, interval `daily`. It PASSed with
**120** valid finite positive dated points, latest **2026-09-23**, and was
converted through `evidence_from_result(..., verified_in="D163D")` as
`XAGUSD / ALPHA_VANTAGE / DAILY_REFERENCE / timeframe=None`.

This is a real daily reference series only. It creates no OHLC, timestamp,
volume, M15, ATR, wick, candlestick or breakout claim, and it does not replace
the separate Twelve Data production mapping. No other provider was contacted,
no retry occurred, no price or secret was recorded, and spend remained **$0**.

## 14. D163F multi-timeframe verification

One controlled Twelve Data run made exactly **30 requests**, sequentially in
fresh free-credit windows, with **zero retries**. Alpha Vantage and FMP each
received **zero** requests. The 29 PASS results were converted through
`evidence_from_result(..., verified_in="D163F")`; the single blocked result was
not promoted. No credential, URL, header, response body or price was recorded.

New sanitized observations (each cell is sample count / latest safe UTC
observation) were:

| Instrument | M1 | M5 | M30 | H1 | H4 | D1 |
|---|---|---|---|---|---|---|
| EURUSD | 5 / `2026-09-24T08:20:00Z` | 4 / `2026-09-24T08:15:00Z` | 4 / `2026-09-24T07:30:00Z` | 4 / `2026-09-24T07:00:00Z` | 4 / `2026-09-24T01:00:00Z` | 4 / `2026-09-23` |
| GBPUSD | 5 / `2026-09-24T08:21:00Z` | 4 / `2026-09-24T08:15:00Z` | 4 / `2026-09-24T07:30:00Z` | 4 / `2026-09-24T07:00:00Z` | 4 / `2026-09-24T01:00:00Z` | 4 / `2026-09-23` |
| USDJPY | 5 / `2026-09-24T08:22:00Z` | 4 / `2026-09-24T08:15:00Z` | 4 / `2026-09-24T07:30:00Z` | 4 / `2026-09-24T07:00:00Z` | 4 / `2026-09-24T01:00:00Z` | 4 / `2026-09-23` |
| AUDUSD | 5 / `2026-09-24T08:23:00Z` | 5 / `2026-09-24T08:20:00Z` | 4 / `2026-09-24T07:30:00Z` | 4 / `2026-09-24T07:00:00Z` | 4 / `2026-09-24T01:00:00Z` | 4 / `2026-09-23` |
| XAUUSD | 5 / `2026-09-24T08:24:00Z` | 5 / `2026-09-24T08:20:00Z` | 4 / `2026-09-24T07:30:00Z` | 4 / `2026-09-24T07:00:00Z` | 4 / `2026-09-24T01:00:00Z` | `BLOCKED` / timeout |

Together with prior accepted evidence, the final matrix is:

| Instrument | M1 | M5 | M15 | M30 | H1 | H4 | D1 | Other verified data |
|---|---|---|---|---|---|---|---|---|
| EURUSD | TD PASS | TD PASS | TD PASS | TD PASS | TD PASS | TD PASS | TD PASS | — |
| GBPUSD | TD PASS | TD PASS | TD PASS | TD PASS | TD PASS | TD PASS | TD PASS | — |
| USDJPY | TD PASS | TD PASS | TD PASS | TD PASS | TD PASS | TD PASS | TD PASS | — |
| AUDUSD | TD PASS | TD PASS | TD PASS | TD PASS | TD PASS | TD PASS | TD PASS | — |
| XAUUSD | TD PASS | TD PASS | TD PASS | TD PASS | TD PASS | TD PASS | `BLOCKED` | Alpha spot quote |
| XAGUSD | — | — | — | — | — | — | — | Alpha `DAILY_REFERENCE` |
| WTIUSD | — | — | — | — | — | — | — | Alpha `DAILY_REFERENCE` |
| BRENTUSD | — | — | — | — | — | — | — | Alpha `DAILY_REFERENCE` |
| SPX | — | — | — | — | — | — | FMP PASS | — |
| DJI | — | — | — | — | — | — | FMP PASS | — |
| NDX | — | — | — | — | — | — | `ENTITLEMENT_UNAVAILABLE` | — |
| DAX40 | — | — | — | — | — | — | `ENTITLEMENT_UNAVAILABLE` | — |

`TD` means Twelve Data genuine OHLC. D1 PASS rows are genuine OHLC keyed by
provider session date; no UTC instant was invented. Dashes are unsupported
OHLC cells, not synthesized data. Silver's Twelve Data path remains retired;
the prior FMP NDX/DAX40 denials were not re-probed. XAGUSD/WTIUSD/BRENTUSD
remain reference-only, SPX/DJI remain D1-only, and NDX/DAX40 remain
unavailable. D163F is **not completion of the overall multi-timeframe coverage
target**; the remaining cells are deferred to D163F.1. Spend remained **$0**,
with no proxy instrument or fabricated candle.

## 15. D163F.1 provider-gap expansion

Official documentation and free-tier entitlement were audited for Twelve Data,
Alpha Vantage, FMP, Tiingo and Massive before implementation. Twelve Data's
accepted D163F cells were not re-probed; its blocked XAUUSD D1 request was not
retried. Alpha Vantage intraday FX/index endpoints and FMP intraday charts are
paid capabilities, while Alpha's accepted metals/oil series remain reference
values rather than OHLC. Tiingo documents a free FX feed but did not establish
the exact remaining metal/oil/index identities. Massive documents free minute
aggregates for currencies and selected indices, the exact spot-metal identities
`C:XAUUSD`/`C:XAGUSD`, and free NDX; its SPX/DJI access is paid, its oil data is
futures-only, and no exact free DAX40 identity was established. Official sources
reviewed: [Twelve Data pricing](https://twelvedata.com/pricing), [Alpha Vantage
documentation](https://www.alphavantage.co/documentation/), [FMP
pricing](https://site.financialmodelingprep.com/developer/docs/pricing),
[Tiingo Forex documentation](https://www.tiingo.com/documentation/forex), and
[Massive pricing](https://massive.com/pricing).

`MASSIVE_API_KEY` was present through `CrossAssetSettings`. The single
controlled live run made exactly **15 Massive requests**, sequentially with
**zero retries**. Twelve Data, Alpha Vantage, FMP and Tiingo each received
**zero requests**. Every requested cell PASSed with 120 genuine provider OHLC
observations and was converted through
`evidence_from_result(..., verified_in="D163F.1")`:

| Instrument | Timeframe | Provider ticker | Samples | Latest safe observation | Result |
|---|---|---|---:|---|---|
| XAUUSD | D1 | `C:XAUUSD` | 120 | `2026-09-23` | PASS |
| XAGUSD | M1 | `C:XAGUSD` | 120 | `2026-09-23T23:59:00Z` | PASS |
| XAGUSD | M5 | `C:XAGUSD` | 120 | `2026-09-23T23:55:00Z` | PASS |
| XAGUSD | M15 | `C:XAGUSD` | 120 | `2026-09-23T23:45:00Z` | PASS |
| XAGUSD | M30 | `C:XAGUSD` | 120 | `2026-09-23T23:30:00Z` | PASS |
| XAGUSD | H1 | `C:XAGUSD` | 120 | `2026-09-23T23:00:00Z` | PASS |
| XAGUSD | H4 | `C:XAGUSD` | 120 | `2026-09-23T20:00:00Z` | PASS |
| XAGUSD | D1 | `C:XAGUSD` | 120 | `2026-09-23` | PASS |
| NDX | M1 | `I:NDX` | 120 | `2026-09-23T21:15:00Z` | PASS |
| NDX | M5 | `I:NDX` | 120 | `2026-09-23T21:15:00Z` | PASS |
| NDX | M15 | `I:NDX` | 120 | `2026-09-23T21:15:00Z` | PASS |
| NDX | M30 | `I:NDX` | 120 | `2026-09-23T21:00:00Z` | PASS |
| NDX | H1 | `I:NDX` | 120 | `2026-09-23T21:00:00Z` | PASS |
| NDX | H4 | `I:NDX` | 120 | `2026-09-23T21:00:00Z` | PASS |
| NDX | D1 | `I:NDX` | 120 | `2026-09-23` | PASS |

The final truthful matrix is:

| Instrument | M1 | M5 | M15 | M30 | H1 | H4 | D1 | Other verified data |
|---|---|---|---|---|---|---|---|---|
| EURUSD | TD PASS | TD PASS | TD PASS | TD PASS | TD PASS | TD PASS | TD PASS | — |
| GBPUSD | TD PASS | TD PASS | TD PASS | TD PASS | TD PASS | TD PASS | TD PASS | — |
| USDJPY | TD PASS | TD PASS | TD PASS | TD PASS | TD PASS | TD PASS | TD PASS | — |
| AUDUSD | TD PASS | TD PASS | TD PASS | TD PASS | TD PASS | TD PASS | TD PASS | — |
| XAUUSD | TD PASS | TD PASS | TD PASS | TD PASS | TD PASS | TD PASS | Massive PASS | Alpha spot quote |
| XAGUSD | Massive PASS | Massive PASS | Massive PASS | Massive PASS | Massive PASS | Massive PASS | Massive PASS | Alpha `DAILY_REFERENCE` preserved |
| WTIUSD | `NO_ZERO_COST_CANDIDATE` | `NO_ZERO_COST_CANDIDATE` | `NO_ZERO_COST_CANDIDATE` | `NO_ZERO_COST_CANDIDATE` | `NO_ZERO_COST_CANDIDATE` | `NO_ZERO_COST_CANDIDATE` | `NO_ZERO_COST_CANDIDATE` | Alpha `DAILY_REFERENCE` |
| BRENTUSD | `NO_ZERO_COST_CANDIDATE` | `NO_ZERO_COST_CANDIDATE` | `NO_ZERO_COST_CANDIDATE` | `NO_ZERO_COST_CANDIDATE` | `NO_ZERO_COST_CANDIDATE` | `NO_ZERO_COST_CANDIDATE` | `NO_ZERO_COST_CANDIDATE` | Alpha `DAILY_REFERENCE` |
| SPX | `NO_ZERO_COST_CANDIDATE` | `NO_ZERO_COST_CANDIDATE` | `NO_ZERO_COST_CANDIDATE` | `NO_ZERO_COST_CANDIDATE` | `NO_ZERO_COST_CANDIDATE` | `NO_ZERO_COST_CANDIDATE` | FMP PASS | — |
| DJI | `NO_ZERO_COST_CANDIDATE` | `NO_ZERO_COST_CANDIDATE` | `NO_ZERO_COST_CANDIDATE` | `NO_ZERO_COST_CANDIDATE` | `NO_ZERO_COST_CANDIDATE` | `NO_ZERO_COST_CANDIDATE` | FMP PASS | — |
| NDX | Massive PASS | Massive PASS | Massive PASS | Massive PASS | Massive PASS | Massive PASS | Massive PASS | — |
| DAX40 | `NO_ZERO_COST_CANDIDATE` | `NO_ZERO_COST_CANDIDATE` | `NO_ZERO_COST_CANDIDATE` | `NO_ZERO_COST_CANDIDATE` | `NO_ZERO_COST_CANDIDATE` | `NO_ZERO_COST_CANDIDATE` | `ENTITLEMENT_UNAVAILABLE` | prior FMP D1 denial preserved |

`TD` means Twelve Data genuine OHLC. Massive D1 rows remain genuine date-keyed
OHLC; no datetime was invented. The runtime chooses one deterministic provider
per evidence-backed cell and never merges feeds. Spend remained **$0**. No ETF,
future, CFD, proxy, lower-timeframe aggregation or fabricated candle was used.
D163F.1 and D163E remain `IMPLEMENTED / REVIEW_PENDING` pending external review
and the separate final Figma integration/UAT.

> **Superseded for XAGUSD and NDX.** The matrix above records what D163F.1
> observed, which was provider capability. Section 16 records the live
> freshness audit that followed, which removed the twelve Massive intraday
> cells for those two instruments. Read §16 for the current runtime mapping.

## 16. Live market-data recovery — XAGUSD + NDX

Production Analysis on Silver and Nasdaq 100 failed closed with
`CROSS_ASSET_STALE_DATA` ("The latest market data is too old for analysis") at
M1/M5/M15/M30. That fail-closed behaviour was correct. The defect was upstream
of it: **D163F.1 recorded provider capability as if it were live capability.**
Its 15 PASS rows meant "Massive returned 120 genuine OHLC bars", which it did.
They did not mean "Massive returned bars from the current session", which it
does not.

### 16.1 Controlled live freshness audit

One read-only pass, one request per cell, no retry loops. Every cell was
evaluated against the **unchanged** `runtime._validate_freshness`, at
`2026-09-30T06:23Z–06:26Z`:

| Instrument | Timeframe | Latest closed observation | Age | Existing freshness rule |
|---|---|---|---:|---|
| XAGUSD | M1 | `2026-09-29T23:59:00Z` | 6h23m | **STALE** |
| XAGUSD | M5 | `2026-09-29T23:55:00Z` | 6h23m | **STALE** |
| XAGUSD | M15 | `2026-09-29T23:45:00Z` | 6h23m | **STALE** |
| XAGUSD | M30 | `2026-09-29T23:30:00Z` | 6h23m | **STALE** |
| XAGUSD | H1 | `2026-09-29T23:00:00Z` | 6h23m | PASS (clock-dependent) |
| XAGUSD | H4 | `2026-09-29T20:00:00Z` | 6h24m | PASS (clock-dependent) |
| XAGUSD | D1 | `2026-09-29` | 1 day | **PASS** |
| NDX | M1 | `2026-09-29T20:00:00Z` | 10h23m | **STALE** |
| NDX | M5 | `2026-09-29T20:00:00Z` | 10h19m | **STALE** |
| NDX | M15 | `2026-09-29T20:00:00Z` | 10h10m | **STALE** |
| NDX | M30 | `2026-09-29T20:00:00Z` | 9h55m | **STALE** |
| NDX | H1 | `2026-09-29T20:00:00Z` | 9h25m | PASS (clock-dependent) |
| NDX | H4 | `2026-09-29T17:00:00Z` | 9h25m | PASS (clock-dependent) |
| NDX | D1 | `2026-09-29` | 1 day | **PASS** |

Every cell returned 120 valid bars. **None returned a bar from the current UTC
day.** The same pattern appears in the D163F.1 run itself: probed on
2026-09-24, its newest XAGUSD M1 bar was `2026-09-23T23:59:00Z`. Two
independent days, same rule — Massive publishes a UTC day only once that day is
complete.

The H1/H4 passes are therefore **not** evidence of live capability. On this
feed the age of the newest bar equals hours-elapsed-since-00:00 UTC, so an
intraday cell passes or fails purely according to the hour a request arrives:
H1 (12h budget) passes only before 12:00 UTC, and no intraday cell is ever
looking at the current session. The audit happened to run at 06:2x UTC.

`D1` is different and is kept: a completed previous-session daily bar is what a
daily bar *is*, it audited at one day old against the unchanged five-session
budget, and it is the same Massive daily route `XAUUSD` already runs on.

### 16.2 Candidate recovery routes

| Instrument | Candidate | Requests | Outcome |
|---|---|---:|---|
| XAGUSD | Twelve Data `XAG/USD` M15 | 1 | HTTP 404 — not served. Not retried. |
| XAGUSD | Twelve Data `XAU/USD` M15 (control) | 1 | PASS, latest `2026-09-30T06:00:00Z`, age 11m |
| NDX | FMP `^NDX` D1 | 1 | `ENTITLEMENT_UNAVAILABLE` (HTTP 402) |

The Gold control probe matters: it proves the Twelve Data credential, transport
and parser were all healthy at that moment and that the feed is genuinely
real-time. The Silver 404 is therefore a provider-side refusal of `XAG/USD`,
not a VSignal fault — and not a rate limit to wait out.

FMP still refuses `^NDX` outright, and FMP intraday charts are a paid
capability (§15). No FMP intraday adapter was written to re-confirm a denial
already established at the cheaper D1 endpoint. **No substitute was considered
at any point: `QQQ` is not `NDX`, an NQ future is not `NDX`, and a silver
future or ETF is not spot `XAGUSD`.**

### 16.3 Resulting runtime mapping

| Instrument | M1 | M5 | M15 | M30 | H1 | H4 | D1 | Other |
|---|---|---|---|---|---|---|---|---|
| XAGUSD | — | — | — | — | — | — | Massive `C:XAGUSD` | Alpha `DAILY_REFERENCE` preserved |
| NDX | — | — | — | — | — | — | Massive `I:NDX` | — |

Dashes are honestly unavailable cells that fail closed, not synthesized data.
No H1→H4 or M1→M15 aggregation was introduced. EURUSD/GBPUSD/USDJPY/AUDUSD and
XAUUSD intraday (Twelve Data), XAUUSD D1 (Massive), and SPX/DJI D1 (FMP) are
untouched.

**This is partial recovery, not full recovery.** Silver and Nasdaq 100 intraday
Analysis has no genuinely fresh zero-cost provider under the current
entitlements. Saying so is preferable to advertising a feed that is a day
behind as live.

### 16.4 Where the fix landed

Only `capability.VERIFIED_CAPABILITIES` changed. Every consumer already derives
from it, so all four surfaces narrowed together with no per-surface edit:

* **Analysis / Signal AI** — `resolve_runtime_capability` no longer resolves
  those cells, so the request is refused during resolution and **spends no
  provider call at all**. Previously it resolved, spent a request, and then
  failed at freshness.
* **Scanner** — `eligible_scanner_universe` is evidence-derived, so XAGUSD and
  NDX leave the intraday scans and stay in the D1 scan.
* **Chart Review** — `chart_review_service` filters on the same OHLC evidence.
* **Web** — `compatibleTimeframes` / `capabilityLabel` read the catalog, so the
  selectors offer D1 only and the label reads "Verified daily OHLC".

`massive.MassiveCrossAssetProvider._require_evidence` already gated fetches on
evidence, so the intraday fetch path closed itself.

### 16.5 Freshness thresholds and provider load

No threshold moved. `INTRADAY_ACTIVE_MAX_AGE`, `INTRADAY_CLOSED_SESSION_MAX_AGE`,
`D1_MAX_SESSION_AGE_DAYS`, `DAILY_REFERENCE_MAX_AGE_DAYS` and
`MINIMUM_OBSERVATIONS` are unchanged and are now pinned literally by
`test_freshness_budgets_are_frozen`, so relaxing one is an explicit reviewable
edit rather than a quiet accommodation.

Twelve Data load is unchanged: Silver was **not** adopted onto it, so live
Twelve Data runtime capacity is still shared by EURUSD, GBPUSD, USDJPY, AUDUSD
and XAUUSD only, one request per analysis per timeframe. Had Silver been
adopted it would have become a sixth consumer of the same free-tier
minute/daily budget. A10B3C historical acquisition is finished and no longer
consumes quota. The free tiers remain an operational limit and are **not**
claimed to be production-scale capacity.

Total live requests in this task: **Massive 16, Twelve Data 2, FMP 1, Alpha
Vantage 0, Tiingo 0.** One Massive rate limit was hit (free tier ~5 requests
per window); the remaining cells were paced across windows rather than
retry-looped, and no 429 was retried in place. Spend remained **$0**.

## 17. cTrader live recovery — XAGUSD + US100

Section 16 ended with Silver and Nasdaq 100 narrowed to D1 and no fresh
intraday route under the zero-cost providers. FP Markets' cTrader demo
account supplies one.

This section is **not** zero-cost in the same sense as §§1–16: it uses a
broker demo account the operator holds, not a free public API tier. Spend
is still `$0`, but the dependency is a brokerage relationship rather than
a free plan, which is a different kind of operational risk and is recorded
as such.

### 17.1 Authentication and demo safety

The Open API refuses every message until the *application* authenticates,
so an access token alone reaches nothing. The order is fixed:
`ProtoOAApplicationAuthReq` (client id + secret) →
`ProtoOAGetAccountListByAccessTokenReq` → `ProtoOAAccountAuthReq`. Only
then can a trendbar be requested.

Account discovery returned **1 account: 1 demo, 0 live**, broker
`fpmarketsstl`, `isLive=false`. Selection rules, all enforced in code:

* an account is eligible only when `isLive` is explicitly `false` -- a
  missing field is treated as live, because an unknown environment must
  never be assumed to be the safe one;
* more than one authorized demo account raises rather than picking one;
* the host can only be the demo proxy, because `ctrader_environment` is a
  one-value `Literal` and `ctrader_host` asserts on it.

The JSON protocol (`wss://demo.ctraderapi.com:5036`) was chosen over the
protobuf protocol (5035) deliberately: it needs no generated stubs and no
protobuf runtime, so the transport is a dict and `json.dumps`.

The adapter's entire vocabulary is five read-only payload types --
`2100`, `2102`, `2114`, `2137`, `2149`. No order, position or amend
payload type appears anywhere in the module, which
`test_no_trading_payload_type_exists_in_the_adapter` asserts against the
source rather than against one code path.

### 17.2 Symbol resolution

Resolved from the authorized account's own catalogue (1002 symbols, not
dumped), requiring the exact broker spelling:

| VSignal identity | Broker symbol | Symbol ID | Description | Enabled |
|---|---|---:|---|---|
| XAGUSD | `XAGUSD` | 42 | Silver vs US Dollar | yes |
| US100 | `US100` | 213 | US Tech 100 Index Cash | yes |

Near-miss spellings in the same catalogue (`NAS100`, `EURUSD`) are
ignored: the candidate registry is closed, and a symbol resolving to more
than one catalogue entry fails closed.

### 17.3 Controlled freshness probe

All 14 cells, one request each, no retry loops, evaluated against the
**unchanged** `runtime._validate_freshness` at `2026-09-30T18:02Z–18:06Z`:

| Instrument | Timeframe | Samples | Latest closed | Age | Verdict |
|---|---|---:|---|---:|---|
| XAGUSD | M1 | 299 | `2026-09-30T18:02:00Z` | 22s | **PASS** |
| XAGUSD | M5 | 299 | `2026-09-30T17:55:00Z` | 3m | **PASS** |
| XAGUSD | M15 | 299 | `2026-09-30T17:45:00Z` | 3m | **PASS** |
| XAGUSD | M30 | 299 | `2026-09-30T17:30:00Z` | 3m | **PASS** |
| XAGUSD | H1 | 299 | `2026-09-30T17:00:00Z` | 3m | **PASS** |
| XAGUSD | H4 | 299 | `2026-09-30T13:00:00Z` | 1h 3m | **PASS** |
| XAGUSD | D1 | 299 | `2026-09-29` session | 1 day | **PASS** |
| US100 | M1 | 299 | `2026-09-30T18:02:00Z` | 22s | **PASS** |
| US100 | M5 | 299 | `2026-09-30T17:55:00Z` | 3m | **PASS** |
| US100 | M15 | 299 | `2026-09-30T17:45:00Z` | 3m | **PASS** |
| US100 | M30 | 299 | `2026-09-30T17:30:00Z` | 3m | **PASS** |
| US100 | H1 | 299 | `2026-09-30T17:00:00Z` | 3m | **PASS** |
| US100 | H4 | 299 | `2026-09-30T13:00:00Z` | 1h 3m | **PASS** |
| US100 | D1 | 299 | `2026-09-29` session | 1 day | **PASS** |

Each cell was validated for resolved-symbol identity, returned period,
genuine reconstructed OHLC, finite positive prices, `high >= low`,
open/close inside range, ascending unique timestamps, closed bars only,
and at least the 60-observation minimum. **No cell was inferred from
another** -- 14 probes for 14 cells. This is the distinction §16 turned
on: unlike the Massive feed, every response here carries the current
session.

### 17.4 Two things the vendor format gets wrong if taken literally

**Prices are not fields.** A trendbar carries `low` plus three unsigned
deltas in 1/100000 units, so `open = (low + deltaOpen) / 100000`. A bar
is reconstructed, and a negative delta fails closed because it would put
open or close outside `[low, high]`.

**The daily bar is not named by its open date.** FP Markets opens its
daily bar at 21:00 UTC, so the bar opening 28 Sep 21:00 UTC runs to
29 Sep 21:00 UTC and *is* the **29 September** session. Keying it by its
open date would label every daily bar a day early. `session_date` is
therefore derived from the close instant, which also stays correct across
the European DST shift to a 22:00 open without a hardcoded offset.

**Volume is a tick count.** cTrader reports ticks, not consolidated
exchange volume. Both instruments are `NO_EXCHANGE_VOLUME`, so `volume`
is dropped rather than relabelled, and `CrossAssetCandle` would reject a
populated volume for them anyway.

### 17.5 NDX → US100 product identity migration

**US100 is not NDX and is not an alias for it.** They track the same
basket, but FP Markets' CFD has its own price, spread and session
calendar. Presenting one as the other is the substitution this package
exists to refuse -- the same rule that forbids `QQQ`, `NQ` and any ETF
proxy.

The migration is therefore an identity change, not a ticker swap:

* `US100` is a new canonical instrument, `INDEX`, displayed as
  "Nasdaq 100 (US100)", mapped to cTrader with all seven cells verified;
* `NDX` keeps its canonical identity, is displayed as
  "Nasdaq 100 (NDX cash index)", and has **no live evidence and no
  provider mapping**. Its `PROVIDER_MAPPINGS` note states explicitly that
  US100 is a different instrument and is not offered in its place;
* nothing resolves `NDX` to US100's feed. `CTRADER_CANDIDATES` contains no
  `NDX` key, and `resolve_runtime_capability` raises for every NDX cell.

NDX's retired Massive D1 evidence was **genuine** -- the official index,
one day old, inside the unchanged budget. It was retired because a
D1-only official index sitting beside a fully fresh broker product is a
confusing half-capability, not because it was false. Reinstating it means
re-recording that evidence explicitly, and both products would then be
listed side by side.

`NDX` stays in the History symbol CHECK constraint. History is
append-only, and rows saved while NDX had verified capability are real
history; narrowing the constraint under them would fail the migration and
falsify the past if it succeeded. Migration `0005_us100_history_symbol`
therefore only *adds* `US100`.

### 17.6 Resulting routing

| Instrument | M1 | M5 | M15 | M30 | H1 | H4 | D1 | Other |
|---|---|---|---|---|---|---|---|---|
| XAGUSD | cTrader | cTrader | cTrader | cTrader | cTrader | cTrader | cTrader | Alpha `DAILY_REFERENCE` preserved |
| US100 | cTrader | cTrader | cTrader | cTrader | cTrader | cTrader | cTrader | — |
| NDX | — | — | — | — | — | — | — | no live provider |

Unchanged: EURUSD/GBPUSD/USDJPY/AUDUSD and XAUUSD intraday (Twelve Data),
XAUUSD D1 (Massive -- now Massive's only remaining cell), SPX/DJI D1
(FMP), WTIUSD/BRENTUSD daily reference (Alpha Vantage), DAX40
unavailable.

Only `VERIFIED_CAPABILITIES` and the provider mapping changed, so
Analysis, Signal AI, Scanner, Chart Review and the web selectors all
followed from the one boundary. Silver is back in every Scanner timeframe
and Chart Review interval; US100 joins them; NDX is in none.

### 17.7 Provider load and the remaining operational limit

Twelve Data load is **unchanged** -- Silver moved to cTrader, not to
Twelve Data, so its free-tier capacity is still shared by the four FX
pairs and XAUUSD only. Massive is now used for exactly one cell
(XAUUSD D1). One analysis spends one cTrader trendbar request; the
session (four setup messages) is established per adapter instance and
reused across fetches on it.

**The open operational limit is token lifetime.** cTrader access tokens
expire. `CTRADER_REFRESH_TOKEN` is read from configuration but **no
refresh exchange is implemented**: when the token expires, application
auth still succeeds and account discovery fails, which surfaces as
`CrossAssetEntitlementUnavailable` and fails closed. That is honest
behaviour, not a working integration -- Silver and US100 go unavailable
until the token is replaced. Implementing the refresh exchange is the
exact remaining requirement for unattended production operation.

Live requests in this task: **cTrader 18 + 14 through the committed
adapter, all other providers 0.** No credential, token, account
identifier, raw payload, URL or price was recorded. Spend `$0`; no live
trading account was used or authorized, and no order, position or trading
endpoint was called.
