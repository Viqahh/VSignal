# Victory AI MT5 integration

The installed EA files retain their `VSignal*.ex5` names so existing broker charts and templates keep loading. Their visible descriptions, chart comments, and new notification text use **Victory AI**. No broker re-enrollment or manual EA reattachment is required for the branding upgrade.

## MT5-2A: local Monex demo snapshot

## MT5-2C1 synthetic offline simulator

`offline_monitor.py` has no MT5 or provider adapter. Drive `Monitor` with an
injected monotonic clock, synthetic `Snapshot` values, a fake sink, and a
caller-owned journal shared across simulated restarts. `interrupt("SLEEP_WAKE")`
models sleep/wake; other failures arise from `poll`. `UNAVAILABLE` requires
manual `stop()` and `start()` before another poll. `last_good` is historical
only. Each accepted poll sends an `Observation` with fresh Bid/Ask; its
`new_bars` contains only newly completed timeframes and may be empty. The raw
integer bar/tick times have no verified UTC/DST meaning.

The journal is an in-memory test stand-in, not durable storage. The sink is an
injected test callback, not a file writer. No live monitoring, alerts, or
broker-time validation is provided. Run the focused offline check with
`python3 -m unittest discover -s tests/mt5 -p 'test_*.py'`.

`VSigMonexSnapshot.mq5` is a one-shot **Script** for manual observation only. It reads the exact `Monex-Demo` demo account's `XAUUSD.m` symbol, one current Bid/Ask tick, symbol specifications, trading sessions, and the latest completed M15 and H1 bars. The output retains broker timestamps. UTC alignment, DST, quote freshness, and feed equivalence remain unverified. Nothing is sent to VSignal or Twelve Data.

## Install and run on macOS/Wine

1. In the already-running MT5 terminal, confirm the server is exactly `Monex-Demo`, the account is **Demo**, and `XAUUSD.m` is available. Keep SAS StarEA and its chart untouched.
2. Use **File → Open Data Folder** in that terminal. Open `MQL5/Scripts` and copy `VSigMonexSnapshot.mq5` there. This terminal command is safer than assuming a Wine prefix path, which can differ between installations.
3. Open that file in MetaEditor and compile it. Resolve any compile error before running. In MT5 Navigator, refresh **Scripts**.
4. Open a **separate** `XAUUSD.m` chart with no EA attached. Drag the script from Navigator onto that chart once. Do not enable trading, DLL imports, or WebRequest for it. A Script runs once and exits.
5. Use **File → Open Data Folder** again and open `MQL5/Files`. Look for `VSignal_MT5_2A_XAUUSD_m_<tick_time_msc>.txt`. This is the terminal-local folder, not `Terminal/Common/Files`. A repeated run with the same tick timestamp refuses to overwrite the first file.
6. If the Experts/Journal tab reports a refusal, no valid snapshot was produced. Do not treat a prior file as current. Share only the snapshot and redacted terminal evidence; check the file before sharing. Never share account numbers, credentials, orders, positions, balances, or personal identifiers.

`local_gold_bridge.py` relays a capture whose completed and running M15 candles
are not adjacent, carrying the snapshot's raw session schedule so the backend can
test whether the broker's own schedule shuts every missing candle. A gap is
explicit evidence that never verifies and never alerts; an unscheduled missing
candle is still refused. This tests raw broker times against raw broker session
seconds and establishes no UTC offset or DST rule.

The script cannot establish the quote's age against trusted UTC time or the broker's timezone/DST rule. Those require separate evidence before any same-bar comparison. Its `session.*` values are raw broker session seconds, and `M15/H1.running_open_server` is recorded solely to show which bar was excluded.

## MVP2-B2 W1/W2: the offline runner (`local_gold_runner.py`)

`monitor()` always issued one challenge per M15 window and bound one capture
to it; nothing passed it an issuer, a submitter or a cycle trigger, so no
configuration could accept a capture. `local_gold_runner.py` is that caller
and adds no rule of its own: it uses `/challenge`, `/evidence`, `/failure` and
`/cycle` exactly as the engine defines them, with the bridge token for the
first three and the owner token for the cycle.

**W1 is an offline integration scaffold, not an operational end-to-end run.**
It proves the wiring against fixtures; it has never spoken to the owner's
backend, a terminal or a broker. The `Backend` transport is disabled outright:
every call refuses before a request exists, whatever opener it was handed, and
`run` refuses a `Backend` by type — a subclass included — before the first
challenge. An injected opener is a transport, not a permission, so nothing a
caller passes re-enables it. The accepting orchestration is driven by
in-process fakes that answer the four calls and touch no socket. Approval
identifiers in a file, synthetic or otherwise, change none of this — the
authorization they would need is G6, which is NOT GRANTED, and sending is
exactly what G6 authorizes.

Without an approvals file it only observes: nothing is issued, so nothing can
be bound and nothing is sent. An accepting run needs every approval named
explicitly — approved bounds (D5), the approved session calendar (D4), the
approved broker UTC offset (G3) and the authorized window (G6) — and all of
them are **unapproved today**, so no accepting run is authorized. It is not a
scheduler: one run watches the bounded number of windows it was given and
exits. A crashed run leaves its challenge behind; the next run refuses to
overwrite a challenge it did not write, and the owner clears it first.

W2 closed the two contracts W1 reported, and neither closure enables
anything:

1. **Host-observed evidence.** Given a host clock, the monitor loop now
   witnesses the arrival of the capture it accepts, as MVP 1's `observe` does
   for a manual one. The lower bound is read before this window's nonce
   exists, so a file echoing that nonce cannot predate it; the upper bound is
   read after the file is parsed; the elapsed time comes from a monotonic
   source, which is what lets the backend bound host clock drift. Nothing is
   invented: with no host clock nothing is witnessed, and a clock that did not
   move forward yields `HOST_CLOCK_UNUSABLE` rather than a claim it cannot
   support. Verification still needs the owner's **separately approved host
   clock policy** (`host_clock_proof_id` with its interval and drift bounds),
   which does not exist today, and still needs the challenge this backend
   issued: a witnessed file with no challenge binding stays `UNAVAILABLE`.
2. **Bar-scoped `/cycle`.** The endpoint now accepts the candle the caller
   means. The bar processed is still the engine's own, derived from the
   engine's clock; a request naming any other candle is refused with 409
   **before the claim**, so no row, no watermark move and no evaluation
   happens for either candle. The body stays optional, so the existing
   unnamed call is unchanged — it is weaker only in what the caller can
   prove, never in what the engine will verify, because the evidence candle,
   the engine candle and the deduplication watermark all still have to agree.

The runner therefore names the candle its accepted evidence was about, under
the approved offset, and `allow_unbound_cycle` is gone with the gap it
guarded. None of this makes W1's disabled transport operational: accepting
mode is still a library path driven by in-process fakes, and G6 is still NOT
GRANTED.

## G3/G4: M15 and H1 as two independent monitors (offline, PM review pending)

Each timeframe is monitored on its own, with no state shared between them.
`VSigGoldAutoSnapshot.mq5` refuses any period except M15 or H1, and its
`SNAPSHOT_PERIOD` input must match the chart. An H1 instance would run on an
H1 chart of its own. It is still reviewed source only, never compiled or
attached (G1, G2).

| | M15 (unchanged) | H1 |
|---|---|---|
| Challenge file | `VSignal_MT5_2A_challenge.txt` | `VSignal_MT5_2A_H1_challenge.txt` |
| Bar claim | `VSignal_MT5_2A_bar.claim` | `VSignal_MT5_2A_H1_bar.claim` |
| Snapshots | `VSignal_MT5_2A_XAUUSD_m_<tick>.txt` | `VSignal_MT5_2A_H1_XAUUSD_m_<tick>.txt` |
| Journal | `VSIGNAL_LOCAL_GOLD_DB` | `VSIGNAL_LOCAL_GOLD_H1_DB` (a different file) |
| Approval | `VSIGNAL_LOCAL_GOLD_APPROVED_POLICY` | `VSIGNAL_LOCAL_GOLD_H1_APPROVED_POLICY` (`"timeframe": "H1"`) |
| Routes | `/api/local/gold/*` | `/api/local/gold/*?timeframe=H1` |

Snapshots now carry `observed_timeframe=`. A file without that field is a
legacy M15 capture and is never read as H1. A journal records its timeframe
on first open and refuses to open as the other one. An M15 approval never
authorizes H1. With no H1 journal configured, H1 routes return 503, and with
no H1 approval, every H1 cycle is `UNAVAILABLE`. Missed candles are recorded
as `MISSED` audit rows and are never caught up. The H1-filter-for-M15 rule
exists only as an unwired veto contract (`app/local_gold_veto.py`, `ENABLED =
False`). Mobile delivery stays `DISABLED`.

### G3–G5: runner, Gold Monitor UI and Smart Alerts per timeframe (offline)

- **Runner.** `local_gold_runner.run(..., timeframe="H1")` (CLI: `--timeframe
  H1`) watches H1 windows with the H1 challenge, snapshots and expected
  candle. Run M15 and H1 as separate processes. `Operational` approvals name
  one `timeframe` (default `M15`); approvals or a backend for another
  timeframe are refused before any challenge is issued. `Backend(...,
  timeframe="H1")` targets `?timeframe=H1` but still sends nothing (G6).
- **UI.** `/api/local-gold/<action>?timeframe=H1` forwards only `M15`/`H1`
  (execution stays M15-only) and refuses a view naming another timeframe. The
  Monitoring tab summarizes both timeframes side by side — session, last
  completed candle, missed candles, verification, latest cycle alert or the
  reason a timeframe is unavailable — and Check Now / Start / Stop / consent
  act on the selected timeframe only.
- **Alerts.** Both timeframes use the same `reserve_alert` gates (consent,
  device binding, quote policy, expiry, cooldown, deduplication) on their own
  ledger. `services/engine/tests/local_gold/test_offline_end_to_end.py` drives
  synthetic file → runner → real handlers → status view → eligible or
  suppressed alert for each timeframe, plus the fail-closed cases.
- **Demo.** `demo_server` now configures an H1 journal and a synthetic H1
  approval file beside the M15 one.

## Monex-Demo read-only account export (PM review pending)

`VSigMonexAccount.mq5` is a separate one-shot **Script** that reads the
account's own state — balance, equity, free margin, used margin, margin level,
floating profit, leverage, account currency, a **masked** login keeping only the
last three digits, the `XAUUSD.m` specification, one Bid/Ask tick, and open
positions as **aggregates only** (counts and summed long/short volume, never a
ticket, magic number, entry price, stop, target or per-order profit). It refuses
anything but a connected `Monex-Demo` demo account on an `XAUUSD.m` chart, and
it neither trades nor networks: no `OrderSend`, no trade class, no HTTP request,
no DLL import, no timer, enforced by the third section of
`tests/mt5/test_snapshot_source.sh`.

`account_export.py` validates one such file offline: closed-allowlist parsing,
demo-only identity, masked-login shape, account arithmetic reconciliation, and a
host-observed freshness bound against the host's UTC clock. Broker timestamps
stay raw — the broker UTC offset and DST rule remain `UNVERIFIED` — and the
report always states `trade_readiness: NOT_ASSESSED` and
`execution_authorization: NONE`. It opens no socket.

`broker_snapshot()` converts a validated observation into the JSON snapshot
`app.local_gold_broker.Mt5LocalReadOnlyBroker` reads, and `--broker-json PATH`
writes it owner-only (mode 0600, set in the create call) with an exclusive
create, refusing a relative path, a missing or symlinked parent and a symlink
at the target. The bridge invents nothing: candles,
commission per lot, order history and per-position detail are not exported, and
`trade_allowed` is false, so the engine's "Symbol tradable" gate blocks. An
export reporting any open position emits `positions_unavailable` instead of an
empty book, and the adapter then refuses — exposure is unknown, never assumed
zero.

The export is terminal-local and host-local. It is never transmitted, never
attached to W2 evidence and never published, and it does not change the MT5-2A
snapshot, bridge, runner or evidence contracts. Real-terminal UAT is **on
hold**: reading account financials and position counts extends the read surface
authorized by `docs/MT5_MONEX_DEMO_READINESS.md`, and PM review of PR #72 holds
both off a terminal until that scope is formally resolved.
`docs/MT5_MONEX_DEMO_ACCOUNT_READONLY.md` has the approvals required, the
integration contract, the exact macOS commands and the held UAT steps.

Run the focused offline check with
`python3 -B -m unittest discover -s tests/mt5 -p 'test_offline_*.py'`.

## VSignal-owned Demo terminal bridge (local source, disabled)

`VSigDemoBridge.mq5` is a separate EA for its own `XAUUSD.m` chart. It does not read or change StarEA. Copy it to the owner's terminal **MQL5/Experts** folder through MetaTrader's **File → Open Data Folder**, open it in MetaEditor and compile there. Attach only to a separately approved `Monex-Demo` chart. Its default inputs are `ReadOnlyOnly=true`, `EnableMobileSend=false`, `ApprovedCommissionPerLot=-1`; the order and notification calls are also excluded by undefined compile macros `VSIGNAL_DEMO_ORDER_SEND` and `VSIGNAL_DEMO_MOBILE_SEND`. No send-enabled build is authorized by this repository.

The EA reads `VSignalDemoCommand.txt` in terminal-local `MQL5/Files`, claims its 64-hex command ID before `OrderSend`, writes `VSignalDemoReceipt_<id>.txt` with retcode and broker order/deal/position IDs, and publishes `VSignalDemoState.json` atomically with full account positions and a bounded seven-day deal-history window. A terminal restart never retries a claimed command. A missing receipt remains uncertain; a later broker position or deal can confirm it. The host's `mt5.demo_terminal.TerminalBridge` publishes commands atomically and relays receipts and state through the already device-bound outbound agent token. It never calls a broker API itself.

Installing and attaching `VSigGoldAutoSnapshot.mq5` is **gate G2, and G2 is NOT GRANTED** (`docs/LOCAL_GOLD_MVP2_DESIGN.md` §11.3, which is authoritative); compiling it is G1 and is NOT GRANTED either. Nothing in this file is that approval, and the "G2 snapshot" named elsewhere is the redacted 2026-10-29 regression **fixture**, not an authorization and not proof of broker time. Observing the EA already attached in a terminal is an operational fact, not a granted gate. Once G1 and G2 are granted and recorded, it is installed independently on M15 and H1, each on its own chart and never on the StarEA chart, to produce challenge-bound completed candles. Use the approved broker server-minus-UTC offset in both the EA input and the operator's Demo approval; expire the approval before a DST change. The full [read-only connection UAT](../docs/MT5_DEMO_READONLY_UAT.md) and separately gated [automatic-order UAT](../docs/MT5_DEMO_ORDER_UAT.md) give exact checks and stop conditions. The old one-shot account-export paragraph above records its original scope; the new agent relay is a separate, disabled-by-default platform path.
