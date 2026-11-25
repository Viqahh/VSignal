# GOLD is broker-first, and VSignal is MT5-first

Baseline `integration/am1c-auto-monitoring` @ 2036b6b. Offline only: no live
capture, no provider call, no order, no push, merge or deploy.

Owner decision recorded: **the monitored MT5 terminal is the primary and
sufficient market-data source for Gold monitoring.** Twelve Data comparison is
corroboration the owner may switch on, not something monitoring needs in order
to run.

## 1. What was actually in the way

`check()` used the provider for **two different things**, and only one of them
was corroboration:

| Use | What it produced |
|---|---|
| The **decision** | `CrossAssetAnalysisService` built direction, entry and geometry from provider candles. |
| The **reference** | One closed provider candle, for `compare()`. |

Dropping the provider therefore meant finding another source for the
*decision*, not just skipping the comparison.

The broker already supplies one, but only one bar at a time: the EA runs
`CopyRates(SYMBOL, period, 0, 2, …)` — the running bar and the completed one —
and the analysis needs **60 closed observations**. The journal kept only the
last 100 *captures*, which at a 5-second cadence is about eight minutes, so
one M15 bar.

## 2. The smallest safe path

Nothing new was scheduled, captured, relayed or displayed. Four small pieces,
each hooked into a seam that already existed:

| Piece | Where |
|---|---|
| The journal remembers each completed bar it has seen (`candles`, one row per bar, idempotent, bounded at 200) | `Journal.ingest` / `Journal.closed_candles` |
| A gateway serving those bars in the canonical `fetch(capability, instrument=, limit=, reference_time=)` shape | `app/local_gold_broker_data.py` |
| `MT5_BROKER` as a known provider and a verified XAUUSD M15/H1 capability | `app/cross_asset/capability.py` |
| A broker-only verdict beside `compare`, not inside it | `local_gold.verify_broker_only` |

The scheduler, EA, capture path, bridge, journal, engine routes and `/gold`
dashboard are all the existing ones.

### Turning it on

```
VSIGNAL_LOCAL_GOLD_MARKET_DATA=BROKER
```

Unset, or any other value, is the existing provider-comparison contract,
unchanged. The switch is read once, in `check()`.

### The warm-up is real, and it is reported

A broker-first deployment decides nothing until it has watched **60
consecutive completed bars** — 15 hours for M15, 60 hours for H1, from the
first capture. Until then `check()` returns `UNAVAILABLE` with a reason that
counts what it has (`"… 23 of 60 M15 bars observed"`). A gap — a weekend, a
session break, a monitoring outage — resets the count to the newest unbroken
run, because indicators read bars as consecutive periods and a series with a
hole in it describes something the market never did.

This is a refusal to decide, not a degraded decision.

## 3. `BROKER_VERIFIED` is not `VERIFIED`

`VERIFIED` means a second, independent source corroborated the broker. A
broker-only pass corroborates nothing, so it may not claim that word. Its
verdict is **`BROKER_VERIFIED`**, and `verify_broker_only` applies every
broker-side gate `compare` applies, in the same order, from the same helpers:

approved scope · BID basis · host clock or terminal capture · approval window ·
decision-source identity · candle identity · capture freshness · candle
interval · **and the decision candle's OHLC equalling the capture's exactly**,
since both come from the same terminal.

What is dropped is only the reference half. `details["reference_status"]` says
`NOT_COMPARED` — not `UNVERIFIED`, which would read as a failed comparison
rather than one that was never attempted.

### It can never become an order

Three independent reasons, each already in place:

1. `candidate()` admits only `verification == "VERIFIED"`, so every
   broker-only cycle is `NOT_VERIFIED` and reaches no order
   (`test_a_broker_only_decision_is_never_executable`).
2. The alert path in `check()` still requires strictly `VERIFIED`, so a
   broker-only pass monitors and reports but reserves no alert and sends
   nothing.
3. `auto_tick` is gated on execution settings — `auto_execute`, `mode`, the
   kill switch, a connected broker, `auto_timeframes` — in which no approval
   and no monitoring switch appears at all.

Monitoring authorization and trading authorization stay separate, and nothing
here moves the boundary.

### And broker candles cannot sneak through the provider path

`compare()` still demands a `TWELVE_DATA` analysis and reference, so a
broker-built decision fed to it returns `MISMATCH`, never `VERIFIED`
(`test_broker_candles_can_never_satisfy_the_provider_comparison`).

## 4. MT5-first, not Monex-specific

Monex-Demo / XAUUSD.m is the initial test fixture. It was also, until now, a
constant compiled into monitoring: `BrokerEvidence` and `ApprovedPolicy` each
refused anything that was not literally `("Monex-Demo", "XAUUSD.m")`.

| Before | Now |
|---|---|
| `BrokerEvidence` refused a non-Monex source identity | Checks that a capture names *a* terminal, server and symbol. `DEMO` stays pinned — that is a safety restriction on the account, not broker identity. |
| `ApprovedPolicy.fixed_scope` refused a non-Monex scope | The policy *declares* the scope it covers (`server`, `symbol`, and the canonical `instrument` the symbol maps to). |
| `compare()` never checked the capture against the approval at all | `compare` and `verify_broker_only` both refuse a capture outside the approved scope, with `SCOPE_MISMATCH`. |
| `"XAUUSD"` written into `compare`, `_reservable` and `check` | `policy.instrument`. |
| `broker=Monex-Demo/XAUUSD.m` in the export line | `policy.server` / `policy.symbol`. |

**This is a net tightening, not a loosening.** The literal was never a binding:
a capture from another terminal, with Monex's defaults left in place, passed
the model and was never compared with the approval. Now the approval decides,
and the capture has to match it.

Where no approval exists — a capture-only run deliberately has none — the
**journal** adopts the `(server, symbol)` of its first capture and refuses
every other one afterwards, exactly as it already adopts its timeframe. So:

| Situation | What decides |
|---|---|
| An approval is configured | The approval's scope, at ingest, before the journal has one |
| No approval | The journal's own first capture |

The only behaviour genuinely given up is that the *very first* capture into an
empty journal with no approval configured can now name any MT5 server. There
is nothing to judge it against at that moment, and it verifies nothing,
reserves nothing and executes nothing.

Out of scope and untouched, as instructed: multi-broker onboarding and any
additional live broker. That is Phase 7.

## 5. Tests

| Suite | Result |
|---|---|
| `tests/local_gold` + `tests/platform` + `tests/cross_asset` + `tests/api` | **1202 passed** |
| `tests/mt5` | **356 passed** |
| `apps/web` unit, and `tsc --noEmit` | **53 passed**, clean |

New, focused:

- `tests/local_gold/test_broker_only.py` (11) — the broker as its own market
  data; the warm-up refusal; the gap refusal; the scope binding; the decision
  candle having to be the captured candle; staleness; the execution gate; that
  broker candles cannot satisfy `compare`; one end-to-end `check()` with a
  provider double that raises if constructed; and the env switch.
- `tests/local_gold/test_broker_scope.py` (7) — another MT5 server being
  approvable and verifying; captures outside the approved scope; the canonical
  instrument coming from the approval; journal scope adoption; the approved
  scope refusing a foreign capture at ingest; and live accounts staying
  refused.

Ruff: **29 errors, all pre-existing** (identical on a clean export of the
baseline), none in the lines changed here.

## 6. Gates affected by broker-first

Only these change. G1, G2, device binding and the AM1E capture are untouched.

| Gate | Before | Now |
|---|---|---|
| **G3** — approved comparison policy | Blocked Gold monitoring entirely, because comparison was the only path to a decision | **No longer blocks broker-only Gold monitoring.** It still gates every `VERIFIED` verdict, the alert path, and anything downstream of them. The reference-basis requirement from `docs/G3_REFERENCE_PRICE_BASIS.md` is unchanged and still unmet. |
| **G4** — quote/spread policy | Required for an alert | Unchanged, and still required. A broker-only pass reports `quote_eligibility` but reserves no alert regardless. |
| **New: an approved broker-only monitoring policy** | — | A policy naming the scope, offset, basis and freshness bounds is still required for a broker-only pass; what is *not* required is `reference_price_basis`, since nothing is compared. |

G5 (device binding), G6 (one authorized monitoring window), G7 (handset send),
D4/D4a and D5 are unchanged and all still NOT GRANTED.

## 7. What a live broker-only run still needs

1. **G6** — one authorized real-broker monitoring window. This is the only
   gate between here and a live broker-only run.
2. **An approved M15 (and/or H1) policy** for the window, with
   `VSIGNAL_LOCAL_GOLD_MARKET_DATA=BROKER` set.
3. **60 consecutive completed bars** of capture before the first decision:
   ~15 h for M15, ~60 h for H1. A window shorter than that produces captures
   and a counted refusal, which is a valid result.

Nothing above needs G3, G4, G5 or G7, because a broker-only pass compares
nothing, reserves no alert and executes nothing.

## 7. A broker-only verdict runs a monitoring session (post-G6 integration)

The live G6 UAT showed `check()` and the dashboard understood `BROKER_VERIFIED`
while two surfaces still did not, so broker-only monitoring could decide but
could not be *run*:

| Surface | Was | Now |
|---|---|---|
| `POST /start` | `verification != "VERIFIED"` -> 409 always | accepts `MONITORING_VERIFIED` |
| monitor `gaps` | counted a broker-only cycle as a gap | counts it as an observation |
| web BFF allow-list | `BROKER_VERIFIED` -> 502 "invalid local engine response" | forwarded |
| `/gold` page | refreshed only when automatic *execution* was on | re-reads status every 30 s while open |

`MONITORING_VERIFIED = ("VERIFIED", "BROKER_VERIFIED")` lives in
`app/local_gold.py` and is used at monitoring gates only. Every alert, quote,
reservation and order gate still compares against the literal `"VERIFIED"`:
`_cycle_alert`, `reserve_alert`, `local_gold_auto.candidate`, the execution
gate in `local_gold_exec` and the alert branch of `api/local_gold.check` are
unchanged. A broker-only verdict therefore monitors and can never reserve an
alert, trade or become `trade_eligible`.

**Additive amendment, owner-approved 25 Nov 2026**
(`BROKER_SIGNAL_ALERT_CONTRACT_PROPOSAL.md`): the multi-user platform may record a
separate monitoring-only `BROKER_SIGNAL_OBSERVED` for a BUY/SELL observation, off
until the user opts in. It is not `SIGNAL_ELIGIBLE`, reserves nothing, passes and
opens none of the gates above, and authorizes no execution and no external sending.

The page's new timer is a reader, not a second monitor: it issues no challenge,
forces no comparison, records no cycle and reserves nothing, and it is
independent of automatic execution, which stays off. A 401 on a refresh closes
the monitor, so a revoked key leaves nothing on screen.

Still outside this pass: the multi-user platform surface
(`api/platform.py`) labels a broker-only cycle `DEGRADED` and does not count
it as verified. That surface is not on the owner-local `/gold` path and was
left alone deliberately.
