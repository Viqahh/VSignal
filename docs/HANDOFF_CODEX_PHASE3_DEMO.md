# Phase 3 Full Auto Trading Demo — acceptance and engineering handoff

## Accepted live closeout — 20 Nov 2026

Phase 2 LIVE PASS and Phase 3 Gate 4C LIVE PASS are accepted. The 19 Nov
autonomous Monex-Demo session filled two natural AUTO M15 SELLs, tickets
111092384 and 111097691; both closed at broker TP. Immutable receipts show
`FILLED / DONE 10009`, and reconciled net P/L is USD +12.08. The max-two
position cap, TP cooldown and independent 21:55 WIB safe pause worked.
The 20 Nov owner-authorized **read-only** recovery session used the isolated
terminal's existing read-only launcher (`AllowLiveTrading=0`) and its own Wine
prefix. A terminal-only restart restored fresh EA book export and engine
relay. The next M15 and H1 completed candles each recorded exactly one
`BROKER_VERIFIED` cycle (10:15 and 11:00 WIB), with no new intent, command,
order or deal. Host-clock drift was 0.128 s. The 11:03:30 WIB teardown left
monitoring OFF, kill ON, execution DISABLED, approvals revoked, agent stopped
and the Demo account flat. These acceptances do not authorize future trading,
merge or deployment. Raw evidence is outside Git in
`../Phase3-Demo-UAT-Evidence-20261118/`: see
`gate4c-readonly-h1-final-20261120.private.json`,
`gate4c-readonly-recovery-20261120.private.jsonl`,
`gate4c-evening-pause-1103.private.json`, and
`gate4c-retcode-repair.private.json`.

## Claude handoff: standalone macOS launcher after PR review

Use this branch's existing Next.js web app (`:3017`), FastAPI engine (`:8018`)
and single device-bound MT5 agent; the launcher is a local process manager,
not another product runtime. Read `AGENTS.md`, `CURRENT_PHASE.md`, this handoff
and `docs/HANDOFF_CODEX_PHASE2.md` from the reviewed PR first. Start in the
safe state: kill ON, execution DISABLED, monitoring OFF, no Demo approval or
command. Keep account credentials, device token, owner-local workspace and raw
evidence outside Git; configure portable paths and inspect existing process
leases before starting anything. The isolated Demo terminal uses its existing
Wine prefix and read-only profile; StarEA and other terminals stay separate.
Login and monitoring may start only under fresh owner bounds. Demo send EA
installation, order sending and autonomous execution require their own new
authorization. Preserve browser login feedback, account isolation, broker
freshness, 120 s observation, D5 3/2/1, receipt reconciliation and safe
teardown. No launcher deployment is included in this PR.

## 20 Nov Gate 4C disconnect and ledger repair — offline only

The 19 Nov evening Gate 4C run remains PARTIAL. Two natural AUTO M15 SELLs
(tickets 111092384 and 111097691) reached TP; complete broker deals, immutable
`FILLED / DONE 10009` receipts, and the ledger agree on net USD +12.08. The
independent 21:55 WIB pause left kill ON, execution DISABLED and the account
flat. An offline, receipt- and broker-book-validated correction changed only
the two ledger `retcode` fields to `DONE 10009`; gross, fees and net did not
change. Private repair proof and original evidence remain outside Git.

The EA stopped publishing current books during the 21:21–21:29 disconnect.
Backend relay 422s match its 30-second export/tick age rejection; the original
HTTP response did not identify which timestamp failed. The host now validates
both timestamps and binding before relay, on every read, and accepts only a
newer book after reconnection. Captures at 21:30 and 21:45 were stale because
the challenge began at boundary +1 s and the EA completed publication at
about +5–6 s. MT5 capture now defaults to +3 s grace, keeping the five-second
quote limit, 120-second observation limit, D5 bounds, and one-cycle-per-bar
claims intact. The local evidence collector now treats web-token 401 as a
fail-closed safe pause, without refreshing execution authorization. Targeted
offline tests passed. The next owner-approved live session must confirm a
fresh broker book and a BROKER_VERIFIED M15/H1 cycle after a real reconnect;
no automatic order or live restart was attempted during this repair.

## Quote freshness diagnosis and bounded startup wait — 19 Nov 2026

After the evening Gate 4C start refused a >5 s broker tick before kill
release, a five-minute read-only probe used the existing bound MT5 bridge
with command publication disabled. It sampled 299 EA books and relayed 15
through the canonical engine endpoint, with no errors or orders. Tick age
was 0.91–5.883 s (median 3.459 s, 53/299 over five seconds). The EA exported
a current-second broker tick throughout, ruling out market inactivity in
this period. File publication lag after its whole-second export timestamp
was ~0.904 s. Agent pickup lag from the latest EA file to relay start was
0.806 s median / 4.91 s max. Engine persistence took 5.71 ms median /
14.62 ms max; HTTP roundtrip took 7.83 ms median / 15.9 ms max. Background
relay intervals were ~20.1 s because a 15 s throttle met a 10 s host loop.
The execution-cycle path already refreshes state independently of that
background throttle. The evening start's instantaneous five-second check
had an approximately one-in-six chance of landing between EA publications.

`TerminalBridge.wait_for_fresh_quote` now waits at most 120 s for a fresh,
account-bound EA tick and export, then relays the exact accepted book through
the existing agent endpoint before the start script can release kill.
Missing or stale data times out; malformed, future or mismatched evidence
fails closed. Targeted tests cover delayed freshness, timeout, bound rejection,
state relay and stale order refusal. The five-second execution guard and
120 s observation bound were not changed. The prior evening start script
was preserved as `gate4c_evening_start.attempt1.private.py`; its next-session
copy uses the bounded wait. Probe cleanup removed its temporary read-only
relay approval, leaving kill ON, execution DISABLED, no command, and no
broker-first approval. Gate 4C still needs a new live authorization.

## Latest Gate 4C session and offline repair — 19 Nov 2026

Gate 4B remains LIVE PASS. Gate 4C was separately authorized and ran from
13:36 WIB until the independent safety pause at 15:44:45 WIB. The pause
engaged kill, disabled execution and monitoring, revoked Demo approvals and
found Monex-Demo `****258` flat, with no pending order or VSignal command.
The agent was stopped afterward. The owner has not authorized a post-pause
restart. No live execution may resume on this checkpoint.

Active-window evidence: M15 completed eight `BROKER_VERIFIED NO_TRADE`
cycles (06:30–08:15 UTC bar opens); H1 completed two `BROKER_VERIFIED SELL`
cycles (06:00 and 07:00 UTC bar opens). The two H1 AUTO intents were
`REFUSED_BY_ADAPTER/NOT_AUTHORIZED` because the Demo quote was older than five
seconds. Neither generated a terminal command, broker receipt, fill, closure
or P/L. Balance stayed USD 9934.60; max open Gate 4C positions was zero.
At pause, the 08:30 UTC M15 bar was rejected as `MONITORING_OFF`; it was not
recorded as a verified cycle. In-window D5 counters had zero missed bars and
zero consecutive unhealthy cycles. Dashboard MISSED entries were pre-session
history (M15 through 06:00 UTC, H1 through 05:00 UTC).

The broker book had been relayed on the 15-second host poll, which could leave
the engine with a stale quote when a fresh decision arrived. The real capture
path now relays the latest EA state immediately before observation and
execution. The five-second quote guard, account binding, fill mode, price
bounds, stop and risk checks remain unchanged. The H1 ledger's `entry` values
(3731.13 and 3734.80) were conservative risk anchors, not planned quote or
fill prices. The planned quotes were 3733.13 and 3736.80; those yield the
approved SELL stops +4.00 and targets −6.00. New rows store `planned_entry`
separately and the UI labels unfilled risk anchors. BUY and SELL formulas are
covered by targeted offline tests.

The shared agent log includes prior-session entries before its first STOPPED
marker and current-session entries after it. It has no timestamps or refusal
details, so the remaining `CycleUnavailable` lines cannot be reliably split
between active and post-pause periods. The post-pause approval revocation
would refuse bridge calls. Future bridge errors now include UTC time, reason
and detail, preserving fail-closed behavior. The private collector saw three
brief account-unavailable errors around broker connection losses; no active
monitoring bar was missed. The local Next server had blocked `127.0.0.1`
development resources, leaving the login form unhydrated. The allowed local
origin and Indonesian 401 feedback are fixed; browser tests confirmed visible
wrong-password feedback and a successful authenticated dashboard.

Evidence: private `gate4c-live-dashboard.private.jsonl`, agent/collector/
pause/engine logs, pause JSON, and browser screenshots in
`../Phase3-Demo-UAT-Evidence-20261118/`. Raw evidence and credentials stay
outside Git. Targeted tests cover quote relay/stale rejection, protective
distances and risk anchors, browser proxy and history rendering. Gate 4C is
PARTIAL and requires owner confirmation at home plus a new bounded live
authorization before further acceptance.

**State:** Gate 4A and 4B LIVE PASS; Gate 4C PARTIAL on
`codex/phase2-unified` (2026-11-19). The latest checkpoint above controls
the next live authorization boundary.
Phase 2 live monitoring PASS and its recovered one-bar M15 miss remain accepted.

## Earlier live Demo evidence and blockers (2026-11-19)

- Gate 4A used authenticated web `:3017`, engine `:8018`, the bound isolated
  Monex-Demo account `****258`, automatic history and broker-only M15/H1
  monitoring. Four M15 and one H1 live cycles were `BROKER_VERIFIED`; clock
  offsets stayed below 2 s and observations below 120 s. External provider
  calls, notifications and orders were zero.
- Gate 4B used owner-approved bounded manual transport previews, separate
  from AI signals. Five one-use intents were queued. The first three never
  produced a terminal command; the final two produced one command each, but
  neither obtained the EA's durable pre-send claim. No broker receipt, order,
  position or deal appeared. Each intent was marked `NOT_PLACED` only after
  expiry, absent claim and complete flat broker history through expiry, with
  database backups and local forensic records.
- A focused bridge pickup fix and a quote-deviation check remain committed.
  A send-enabled isolated EA compiled with zero errors and warnings. A
  no-send diagnostic build showed the command file visible and its identity,
  account, side and comment fields parsing correctly; the sample expiry was
  intentionally false. The next-tick EA experiment did not produce a claim
  and was not committed.
- All five intent payloads requested `ORDER_FILLING_IOC`. A no-send MQL
  broker-spec probe reported `SYMBOL_FILLING_MODE=1` (FOK only) and a 1-point
  stop level. The EA's `FILL_UNSUPPORTED` pre-claim condition explains the two
  commands that reached it; the first three stopped upstream. The fixed state
  export carries filling flags and
  stop level; the platform selects FOK, checks the same rule at preview and
  pickup, and fails closed if the rule is absent. The EA records a reason code
  for every pre-claim refusal. Both edited EA paths compiled offline with zero
  errors or warnings; binaries, logs and sources are retained outside Git as
  `offline-rootfix-*`. A targeted no-send command-contract check produced a
  FOK command, accepted a 2 s tick and rejected a 7 s tick. No order was sent.
- On 19 November, the corrected send EA was installed on only the isolated
  Demo terminal after a fresh clock offset of 0.023 s. MT5 disabled Algo
  Trading on account connection; the owner enabled it before the final order
  approval while platform kill remained ON and execution mode DISABLED. An
  hourly agent request budget exhausted during preparation, so the agent
  waited for the normal reset and resumed at a slower cadence; the budget was
  neither reset nor raised. The final approved SELL reference was 3713.27,
  with a USD 10 price band, 0.01 lot, broker SL 4.00 and TP 6.00 away, and
  USD 4.22 planned loss. One exact preview at 3716.57 passed every risk gate
  after brief kill release and produced one FOK command. At 10:55:09 WIB the
  EA recorded `QUOTE_MOVED` before claim. There was no receipt, order, deal or
  position. Kill was restored; complete flat broker history through expiry,
  absent claim and stopped terminal supported `NOT_PLACED` reconciliation.
  No retry occurred. The private one-shot helper now requires a broker-confirmed
  `OPEN` or `CLOSED` dashboard state before reporting success. Private
  `gate4b-F-*` files retain the exact evidence.
- All order approvals have expired. Kill is ON and ordinary execution is
  DISABLED. The isolated terminal, agent and engine are stopped; the
  read-only EA, startup preset and `AllowLiveTrading=0` configuration are
  restored. StarEA was untouched. Raw evidence and secrets are restricted to
  `../Phase3-Demo-UAT-Evidence-20261118`, outside Git.

Gate 4B still requires one fresh owner-approved Demo
order, actual broker receipt and ledger/position reconciliation. Gate 4C
requires its separate consolidated authorization after Gate 4B passes.

## Integrated result

- The authenticated platform keeps the existing FastAPI engine, Next.js UI,
  device-bound agent, MT5 history/capture path, scheduler, ledger and risk
  guards. `CrossAssetAnalysisService` remains the BUY/SELL/NO_TRADE authority.
- A separately installed `broker-first-execution-approval.json` binds user,
  device, masked account, server, symbol, M15/H1, target mode, time window,
  maximum lot and at most two positions. It is checked against a fresh Demo
  terminal book or read-only account export before Start and each entry.
  `BROKER_VERIFIED` stays labelled as such. Missing, stale, revoked or wrong
  account evidence blocks entries.
- Settings support independent M15/H1, Buy/Sell/Both, manual lot or balance
  divided by 100000 rounded down to the broker step, manual SL/TP or ATR14
  exits from 15 consecutive closed candles, daily profit/loss and entry
  limits, trading hours, bounded SL re-entry, 60-minute TP cooldown, maximum
  two managed positions, optional owned-only close after 24 hours, and
  Start/Pause/Stop plus the emergency kill switch. Every entry requires a
  broker-side protective stop.
- The existing account-wide intent ledger claims each bar/nonce, reconciles
  receipts and the terminal book, retains uncertain outcomes as occupied
  risk, handles partial fills, and resumes safely after restart. Timed close
  commands target only the matching VSignal position ticket, magic and
  comment; unrelated positions, including StarEA, are untouched.
- The Indonesian dark-theme account page shows connected balance, equity,
  broker positions, running and realized P/L, execution history, and
  per-timeframe forward performance. Paper and Demo outcomes stay labelled
  separately. Paths and state are environment-configured for a future Windows
  VPS move; the host agent already uses a single-instance lock and device
  lease. No VPS was deployed.

## Offline evidence (2026-11-18)

- **216 targeted engine tests passed** across execution, broker-only checks,
  Demo bridge, risk/restart, automatic pipeline and agent HTTP integration.
  The extended real HTTP agent journey uses actual 900s/3600s M15/H1 candle
  boundaries, automatic history publication, `BROKER_VERIFIED` cycles, a
  separate bound approval, two paper entries (one per timeframe), protective
  exits, account isolation, Pause and Stop. The broker-first focused journey
  checks ATR exits, one-entry deduplication and an owned 24-hour close with an
  accelerated clock.
- **1 Chromium end-to-end browser journey passed** against local FastAPI and
  Next.js servers with real session cookies and agent CLI: login, M15/H1
  approvals and monitoring, automatic verified cycles, two paper positions
  with SL/TP, dashboard history, Pause and Stop. **14 account UI tests passed**
  and TypeScript typecheck passed.
- All tests used synthetic or file-backed broker evidence. External provider
  calls, notifications and actual Demo orders: **zero**. Engine and host Demo
  send constants remain false; EA order-send macro remains undefined. No EA
  compilation or installation occurred. StarEA was untouched.

## Gate 4A–4C live Demo UAT requirements

Each gate needs a separate owner authorization and a time-bounded review ID.
Do not infer a later gate from an earlier one.
Use the existing local web `:3017` and engine `:8018`, with a new approved
UAT window. Revalidate the Phase 2 broker/session/M15/H1/D5 bounds for
execution; attest host-clock drift at no more than 2 seconds and each host
observation at no more than 120 seconds. Execution stays off and the kill
switch on until the applicable gate is explicitly authorized.

1. **Gate 4A — transport and account proof:** approve the isolated Demo
   terminal, account binding, server/symbol, broker volume/stop/fill rules,
   commission and session calendar, host clock drift and fresh full terminal
   book. Review the send-enabled host and EA source, compile and install only
   in that isolated terminal after explicit approval. Keep live-money accounts
   excluded, StarEA separate, and the kill switch engaged until the test.
2. **Gate 4B — one controlled Demo order:** approve one exact canonical
   BUY/SELL decision, timeframe, bar, nonce, price, lot, SL/TP, cash loss,
   spread, account and short expiry. Observe one broker receipt and complete
   order/deal/position reconciliation, including rejection or unknown outcome
   handling. Authorize the send separately from the 4A installation.
3. **Gate 4C — autonomous Demo run:** approve a bounded M15/H1 window,
   maximum two managed positions, daily limits, SL re-entry and TP cooldown,
   24-hour close behavior, Stop, expiry and device revocation. Attest the host
   clock, observation bound and broker session policy before Start. Verify
   multiple real candle cycles, no duplicate orders across timeframes/restart,
   balance/equity/positions/P&L/dashboard updates, and safe teardown. Zero
   paid data calls and notifications unless separately authorized.

**Historical pre-acceptance note:** Gate 4B passed on 19 Nov 2026. Gate 4C
subsequently passed on the combined 19–20 Nov evidence summarized above.

**19 Nov 2026 price-contract repair:** Owner-local `DemoApproval` now requires
`max_deviation_points` and `max_spread`; the one-order smoke approval repeats the
point cap. Preview-to-command and command-to-EA movement each have that bound,
with two-hop worst-case stop risk reserved before sending. Broker point, tick
size and execution mode are exported and checked across engine, agent and EA.
The EA refuses out-of-range quotes, excessive spread, off-grid prices, changed
mode and cash risk before its one-use claim. The existing Gate 4B refusal path
took 3.279 s from engine queue to EA; no new cap was inferred from that sample.
Offline moving-quote and HTTP checks passed; MetaEditor compilation of this
revision was still required at that checkpoint. The local Wine
compiler launch was denied by the host (`wineserver: Can't check in
server_mach_port`); no EA was installed or run and no order was sent.

**Later 19 Nov Gate 4B setup:** The owner compiled the exact 5725e66 no-send
and send-gated EA with zero errors/warnings. The send build was attached on
the isolated Monex-Demo chart; terminal Algo Trading was enabled only while
platform kill and account policy were closed. The first new approval reached
only the adapter (`REFUSED_BY_ADAPTER`, stale published quote). The second
reached intent reservation but no command: the legacy per-user UAT claim
blocked queue insertion. Both attempts have no terminal command/claim/receipt,
complete flat broker history and consumed approval records in private local
evidence. The H intent was recovered `NOT_PLACED`. The private one-shot runner
now republishes a fresh terminal state before submission. `DemoCommands`
preserves legacy claim rows and uses one immutable claim per review ID while
blocking any prior in-flight command. The exact code revision must be loaded
on engine/agent before a new one-order approval; no order or Gate 4C authority
has been obtained.

**19 Nov Gate 4B LIVE PASS:** With a fresh review ID and one approved command,
the isolated Monex-Demo account filled a FOK 0.01-lot XAUUSD.m SELL at 3728.80.
Broker receipt `DONE` 10009 named order/position 110963412 and entry deal
109422442. The position had broker-side SL 3733.06 and TP 3723.06. The owner
manually closed that exact position at 3729.05, broker deal 109422802. The
bridge initially omitted this close because the manual exit deal had no
VSignal magic; the corrected 342e58c read-only EA verifies ownership from
the original entry and allocates entry fees across exit volume. It compiled
with zero errors/warnings and exported the close. The durable ledger and
authenticated dashboard show `CLOSED`, exit `OTHER`, gross −USD 0.25, actual
entry+exit fees USD 0.10, net −USD 0.35; broker balance changed by −USD 0.35.
The account is flat, kill ON, execution DISABLED, approvals revoked, agent and
engine stopped, no-send EA attached and terminal Algo Trading OFF. Raw logs,
command, receipt, state, owner approvals and dashboard are private outside Git.

**Gate 4C prerequisite:** Actual commission was USD 0.05 per side at 0.01 lot,
equivalent to USD 5.00 per lot per side, versus the Gate 4B EA input of USD
1.00. Recalibrate the broker commission input and risk preview before any
autonomous entry. Compile/install the 342e58c send build only with the
separate Gate 4C authorization; do not reuse the 5725e66 send build. Renew
M15/H1 monitoring policy, source rights, clock proof, session bounds and the
broker-first execution approval. No Gate 4C signal or order was forced.
