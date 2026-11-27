# P4 extension — self-service Demo trading, brokers and alerts (feature freeze)

Prompt: `prompts/SELF_SERVICE_TRADING_P4X_PROMPT.md`. Orders: the two owner-approved Demo entries of 25 Nov 23:00 WIB below; no real-money order.

## What the owner does, where
| Task | VSignal.app |
|---|---|
| Add a broker | Broker & Akun, Tambah akun broker. Prepares an isolated terminal; the owner logs in there; the one `VSignal` EA, started with the terminal, reports the account; choose the gold symbol; approve monitoring for 7 days |
| Rename, disconnect, remove, reopen a terminal, renew monitoring approval | Broker & Akun |
| Authorize Demo execution for one account | Auto Trading Demo, Beri izin Demo. Limits, commission, validity (at most 31 days), optional no-SL/TP |
| Trade | Mulai sesi Demo (30 min to 24 h), Jeda, Lanjutkan, Akhiri. Every missing condition is listed with its reason |
| Lot, capital, SL/TP, hours, re-entry, cooldown, daily limits, 24 h close, side, M15/H1 | Atur di Website |
| Alerts | Smart Alerts: kinds and MetaQuotes ID, one-message test, ongoing delivery with duration, cap, and "juga saat Auto Trading Demo" |
| Unknown order outcome | Auto Trading Demo, Selesaikan, after checking MetaTrader |

## Execution path (reused, completed)
Engine decision, gates and reservation (unchanged authority) -> `demo_commands` -> host file -> EA claim -> `OrderSend` -> receipt and book -> reconciliation.
Four independent layers still each refuse alone: engine policy, grant and approval; host grant copy; EA session file, identity
(`ACCOUNT_TRADE_MODE_DEMO`, login, server, symbol) and broker checks; kill switch.

| Change | Rule |
|---|---|
| Any capable Demo broker | Capabilities the terminal reports: Demo, USD with matching tick value, IOC or FOK, supported execution mode, margin and sessions published, clock proven by a moving quote. Netting: one position. Else refused by name |
| Policy | `demo_session.py authorize`, native confirmation only, one per account, at most 31 days, replaced or revoked ones stay whole in `demo-policies.jsonl`. Never revoked while a position or outcome is open |
| Session | At most 24 h (was 90 min); nothing renews it. Timeframes are the saved ones inside the policy. May begin beside its own reconciled positions, never a foreign or unknown one |
| Arming | Last step of the same confirmation: book and ledger must match exactly, then this account's kill switch is released and entries armed through the page's own rule (`apply_exec_settings`). Any failure takes everything back |
| Restart, lost engine, host or terminal | A start engages the kill switch; the cutoff job pauses after 3 min. Only the owner's Lanjutkan re-arms, after reconciliation |
| Outcome that can be proven | Expired and never handed over, or expired in the terminal folder with no claim: `NOT_SENT`, slot freed, bar never attempted again. Anything else stays `UNCERTAIN` |
| Close attempts | A further one only after a definite refusal or non-delivery |
| No SL/TP | Owner setting, policy and session must all allow it; the EA checks the session too. Each slot is charged daily loss limit / max positions; the engine closes at that loss **while Mac, host, terminal and session run**. Not a broker limit |
| Starting capital | min(balance, capital + realized since it was set) / 100000, rounded down. Empty: balance, as before |

## Capability build (`capability.py`)
The release keeps every send constant False. A standing authorization derives a copy with exactly its own lines changed (Demo: 2, mobile: 2,
both: 4); its digest is recorded; only that build starts and only while it stands. Ending it restores the release.

## One EA (reviewed replacement for four hand-attached ones)
The owner sees one EA per terminal, `VSignal.ex5`: the book, discovery and worker hub, with no order or notify code. It opens internal
worker charts from templates: `VSignalCandles` (M15, H1) always, `VSignalTrader` only during a Demo session, `VSignalNotifier` only during a
sending grant. They stay separate programs, so the order/notification exclusion holds: order + notify, hub + order and hub + notify do not
compile. All are hashed in `mt5/ea-manifest.sha256`. Worker files are placed before the terminal starts and stay there; what may run is
decided by `VSignalWorkers.txt`, the session files and the engine, host and kill-switch layers above.
Terminals start from `/config:C:\vsignal-start.ini` with `AllowLiveTrading=1` (Algo Trading on, so it is no longer clicked by hand); that setting
alone authorizes no order. The hub closes the legacy VSignal EAs' charts. Migration requires a flat terminal and no session, and keeps a
backup and rollback.

## Owner approval
Demo policy, Demo start, ongoing delivery and the test message are asked by the launcher itself in a native window (`owner_ok`), whoever called
it: Batal is the default, two minutes without an answer refuses, only the exact button is a yes, and a plan changed meanwhile is refused.
Asked, pressed and not-given are written to `launcher.log` with their time. This replaced a panel question whose answer was a hash any local
process could compute. Limit: a program running as the owner can still press a window or call the Python modules; macOS does not separate them.

## Settings, transitions and pairing (owner UAT fixes)
- Settings save with the kill switch ON. Releasing Emergency Stop on the website is refused while a read-only session or phone grant runs.
- Monitoring to Demo and back is one owner action: the running session ends, the kill switch is set ON and the mode OFF by the start itself.
- Pairing, handset evidence and the host-held ID outlive a sending grant; the same ID entered again changes nothing. The full ID is only in
  the macOS Keychain. Sending still needs its own grant.
- The ID is kept once it matches, before the host takes it; spaces and case do not matter for the 8-digit form. For a confirmed handset with
  nothing kept, it is read from that account's own terminal log and used only if it matches the fingerprint. A host problem is said as one.
  A delivery grant beside Demo works without any session: the engine's 403 for the book no longer stops the host's notification pass.
- Refusals and session endings are shown in Indonesian; codes stay in logs.

## Notifications beside orders
`MobileAlertsGrant.beside_demo` (default false, chosen by the owner) is the only exception to "never beside order capability"; the test
message keeps the full exclusion, and smoke, UAT or live capability still excludes both. Separate grant, limits, cutoff, EA, file and
receipts. A notification failure cannot reach the order path. Revoking either leaves the other. Messages name server, masked login and symbol.
New kinds: Auto Trading started and stopped, terminal disconnected and recovered.

## Emergency stop
Kill switch in every account, Demo session ended (grants and EA session file removed), notifications revoked, remaining positions stated. It
closes nothing. Open positions keep their broker SL/TP and stay reconciled; a position without SL/TP is named as unguarded.

## Evidence (offline and rehearsal; not live)
- Rehearsal with the real launcher, engine, website, host and cutoff in an isolated home, own ports, stubbed launchd, fake terminal: authorize,
  start to armed in 18 s, a synthetic entry filled to OPEN with its ticket, never-delivered entry settled, pause, resume beside its own
  position, killed host paused by the cutoff and resumed, emergency stop, restart with kill ON and the release restored, reconciliation alive.
  It found two defects now fixed: a zsh subshell that started services never returned, and over-limit settings were refused only after a restart.
- EA: four builds, 0 errors, 0 warnings; the forbidden combination fails to compile.

## Limits
One account operates at a time. Only isolated terminals VSignal prepared or knows. A Demo session
observes instead of, not beside, a read-only session. A live login's discovery needs a moving gold quote. The 24 h close and the loss guard run
only inside a session. If the engine's answer to the host is lost in transit, the outcome stays unknown until the owner settles it.

## Interactive UI evidence, 25 Nov 2026 (developer, installed 02e8586 and its predecessors)
PASS on Markets4you: launch; close and reopen; one-EA update from the panel (restart, automatic re-login, one EA, two workers); Auto
Monitoring start; website save with kill ON during monitoring (then reverted); Emergency Stop during a Demo start (rolled back, release
restored); settings persistence. Workers opened and closed without a session: trader 4 s, notifier 2 s.
Not a pass: one Demo start was approved at the Mac at 13:17Z; the owner thinks they pressed it but is not certain (PROBABLE, UNCONFIRMED); it was ended by Emergency Stop
before arming (0 commands, 0 orders). Several non-sending start confirmations were pressed by script during this testing; that stopped when
the tool permission refused it. Not exercised in the UI: Monitoring stop, Monex selection and migration, broker onboarding, rename, Smart
Alerts grant, armed Demo start/pause/resume/stop, terminal and host recovery during a session, a candle close through `VSignalCandles`.
No broker order and no new handset message.

## Owner UAT, 25 Nov 2026, installed 68b707b (owner pressed; results checked in logs, stored state and terminals)
PASS, Markets4you live Demo: Demo start cancelled (nothing granted); Auto Monitoring start and stop; M15 and H1 captures by
`VSignalCandles`, BROKER_VERIFIED; delivery cancelled; Demo start, arm, pause, resume, end (no order, release restored, kill ON); closed
terminal reopened (automatic login, next candle verified, the closed one MISSED); panel Emergency Stop with monitoring on (monitoring
stays, by design). Host SIGKILLed by the developer on the owner's yes: restarted in 50 s, next candle verified.
PASS, Monex: switch there and back, one-EA migration with backup. Algo Trading and push are off in that terminal after its restart.
Not verified: a Monex candle through the new EA, complete onboarding, rename, website links, Emergency while armed in the UI,
terminal-disconnected alert (not opted in), an ongoing (non-test) alert on the handset.

Installed a26c117, Markets4you: delivery approved without any session, no ID asked, host held the ID, one test message sent by MT5 22:23:53
WIB and confirmed on the handset by the owner (OWNER_CONFIRMED, 22:25:07). This replaces the evidence the developer had relinked.

The owner confirmed that the four automatic alerts of the 22:27 WIB Demo session (Auto Trading started, M15 and H1 monitoring started,
broker data stale) arrived on the handset: live delivery beside Auto Trading.

## Armed session 22:27 WIB: the single-EA execution defect (fixed)
The 22:30 M15 candle was captured and refused EVIDENCE_NOT_FRESH; no decision, no intent, no order. Causes and fixes:
1. The host waited 7 s for a book with `order_code`, which the hub can never write. Removed. The trader worker's own report (15 s, same
   account, same terminal folder) travels with the book; without it the engine makes no intent (`TRADER_NOT_READY`) and the host hands over nothing.
2. A pass that ended within the 3 s grace after a boundary slept 10 s past the due candle. The scheduler now counts the just-closed candle.
3. `POLICY_ABSENT` from the first pass after a start stayed as a block after the approval arrived. It clears with the approval.
The 5 s freshness limit, strategy and risk rules are unchanged. Chart marks (`VSignalMarks.mqh`): green/red arrows with M15/H1 are recorded
BROKER_VERIFIED signals; gold marks and entry/TP/SL lines are the broker's own deals and positions. Drawn last by the hub, on change only.

## Live execution, 25 Nov 2026 23:00 WIB, installed 82a3e90, session 22:48-23:18 (owner approved)
M15 22:45 and H1 22:00 candles captured 23:00:03.5/03.9, BROKER_VERIFIED at 03.76/04.11, both canonical SELL. Trader report ready. Two intents,
two commands, two broker fills on EGlobalTrade-Demo: 0.01 SELL 3445.76 (M15, 23:00:22) and 3445.67 (H1, 23:00:26), SL 3453.53, TP 3433.53,
retcode 10009, both reconciled OPEN. The M15 command was first refused by the EA (CASH_RISK_LIMIT, 23:00:06) and executed 16 s later inside its
45 s life when its checks passed. VSignal's fill alerts were not deliverable (no grant).
Findings subsequently corrected: the page hid an EA refusal once its matching order was broker-confirmed OPEN or CLOSED; a confirmed OPEN
clears the earlier uncertainty text; held alerts without a terminal hand-off no longer spend the hourly budget. The refusal retry stays
bounded by the command expiry. Chart marks have not been inspected on screen.

## Corrective pass after the 26 Nov session (exit reasons, risk check, journal, privacy)
- Exit reasons: the EA exported only its own SL/TP/OTHER mapping of DEAL_REASON; every Markets4you close read OTHER and OTHER counted as
  neither a stop nor a target, so the re-entry limit after SL and the 60 min pause after TP never applied. The hub now exports the
  broker's DEAL_REASON, the closing order's ORDER_REASON and the deal comment; the engine names SL, TP, STOP_OUT, MANUAL, TIME_LIMIT or
  UNKNOWN from those alone (never from price). UNKNOWN and an older book's OTHER count as a stop and start the pause. A recorded OTHER is
  corrected only when the broker's deal names it, with the earlier word kept in the row.
- Readiness names a timeframe whose every entry the per-order cash limit refuses, with the same sum the entry meets:
  (SL + 2 x approved slippage) x lot x contract + commission. Nothing is changed for the owner.
- NOT_SENT says the EA did not send it, with the EA's own reason (e.g. QUOTE_MOVED), and that the broker received nothing; a real
  broker refusal says so. An order that never filled shows no fill price. Policy refusals are in Indonesian.
- No MISSED rows for candles that closed outside the observation session.
- `logview.py` shows a terminal log with logins, MetaQuotes IDs and secrets removed; developer diagnostics use it.

## Final P4X acceptance checkpoint, 26 Nov 2026 — feature scope frozen at `90d2b36`
- Markets4you / EGlobalTrade-Demo live evidence: the 25 Nov owner-approved session produced two broker fills with canonical M15/H1 SELL
  decisions, and the owner confirmed one handset test and four ongoing alerts. Five later broker closes were matched to authoritative deal
  evidence: four SL and one TP. The corrected ledger retained all amounts (-8.27, -8.36, +12.13, -7.62, -8.02 USD) and its earlier labels
  in audit notes. Two SL on 26 Nov exhaust the configured one-re-entry allowance; the TP at 25 Nov 23:37:25 WIB starts a 60-minute pause
  through 26 Nov 00:37:25 WIB. The pause now crosses the Jakarta day boundary. No natural entry occurred inside that interval, so live
  enforcement of that edge was not observed. The installed panel shows H1 planned loss 11 USD above the unchanged 10 USD order limit.
- The last unfilled command has broker evidence `ABSENT` and is labeled `NOT_PLACED` / "tidak terkirim", not broker rejected. Its earlier
  wording remains in the audit note. A linked automatic attempt reflects the resolved order status. Matching old EA refusals disappear
  from the page after broker-confirmed fills; a confirmed OPEN clears uncertainty wording. These display corrections and the hourly
  notification budget correction passed focused tests; no new order or handset message was sent to exercise them live.
- The owner started a normal read-only M15/H1 session at 13:03:24 WIB. Four M15 bars (13:00, 13:15, 13:30, 13:45 opens) and one H1 bar
  (13:00 open) were `BROKER_VERIFIED` about 3–4 seconds after their closes. The installed panel showed M15 4/4, H1 1/1, zero duplicates.
  No MISSED row was recorded during the session or for the candles closing just outside it. The session expired at 14:03:44 WIB with zero
  recoveries; its approvals, host and monitoring ended. This was a one-hour acceptance session, not the 24-hour soak.
- At 10:20:54 WIB an earlier terminal book stopped updating although the terminal process stayed open. Redacted worker logs continued;
  the precise hub stall cause was not established. Safe idle terminal recovery restored fresh reports with zero positions/orders. The
  supervisor now recognizes a stale EA hub report even with a live process and shows `HUB_REPORT_STALE` / waiting. It does not restart
  the terminal without fresh flat broker evidence. That detection passed a focused test; a live forced stall was not performed.
- Guarded upgrade installed the one-EA release and all four installed EA binaries matched it. The session blocked a concurrent runtime
  refresh as designed. After expiry, a guarded refresh installed `90d2b361a46ec87fbc1f34d6bf49010e0601977f`; the app showed the
  same runtime, engine/website/terminal active, a fresh flat book, no active session or sending grant, kill switch ON, mode DISABLED and
  execution OFF. PR #111 contains merged production catalog recovery PR #112; focused combined catalog checks passed (39 tests).

## Verification baseline and remaining limits
- Earlier broad engine/host runs had five known failures on untouched baselines: three older engine expectations
  (`test_agent_due_one_second_after_boundary_survives_restart`, `test_broker_history_multiwindow_account_journey_over_http`,
  `test_readonly_capture_is_unverified_and_private`) and two run-order MT5 tests recorded in `docs/SMART_ALERTS_P1.md`. They were not
  re-run for this documentation checkpoint. Focused changed-code checks passed; the existing broad-suite result is not recast as green.
- New-broker onboarding remains for the owner to complete before merge approval. Chart marks on screen, a live after-fill status check,
  a live notification budget case and a deliberately stalled hub remain unobserved. Extended recovery, approval rolling, sleep and
  market-closure validation belongs to the P4 24-hour soak, DEFERRED until Windows VPS deployment. PR #111 stays open; that soak has not started.

## Release-readiness continuation, 27 Nov 2026
- The owner independently onboarded Dupoin; its terminal reports native `ACCOUNT_TRADE_MODE=DEMO` on `DupoinFuturesID-Real`, with supported `XAUUSDu`. The owner separately confirmed zero positions and pending orders in MetaTrader's Trade tab. The app remained kill switch ON, execution DISABLED, with no active session. No owner approval was clicked by the assistant.
- Monex and Markets4you passed the guarded upgrade's fresh, bound, flat broker-book check. Dupoin's EA report had stalled after MT5 logged a symbol synchronization timeout and removed the hub and candle experts. MT5 later synchronized the account with zero positions/orders, but the saved chart no longer held the hub. Recreating the existing startup entry and restarting only the isolated Dupoin terminal restored a fresh EA report, enabling the same guarded upgrade. The launcher now recreates that entry on a normal bound-broker open when MT5 has removed the chart expert; it does not attach a worker manually or change execution authority.
- The guarded upgrade copied the release binaries for all three brokers. SHA-256 comparison of `VSignal.ex5`, `VSignalCandles.ex5`, `VSignalTrader.ex5`, and `VSignalNotifier.ex5` against the installed release passed for each broker (12/12). Dupoin's upgraded terminal republished hub workers `m15` and `h1`; Demo readiness reported `TERMINAL_FRESH`, `CAPABLE`, `POLICY`, `SETTINGS`, `MONITORING_APPROVAL`, and `RECONCILED` true. `EA` remained blocked by MT5 `ALGO_TRADING_OFF` after its account change, awaiting the owner's terminal action. No monitoring or Demo session was armed by the assistant.
- The owner then enabled Algo Trading and started normal read-only Dupoin M15/H1 monitoring. The installed panel changed to `OBSERVING`, with a fresh hub. Natural M15 closes at 22:30:03, 22:45:03 and 23:00:03 WIB were `BROKER_VERIFIED`, each about three seconds after its boundary, with no MISSED marker. H1 captured its broker candle at 23:00:03 WIB but correctly refused a decision: the installed broker-history gateway found only 17 consecutive H1 bars of the required 60 after an unscheduled four-hour chart-history gap. The broker's reported trading schedule does not cover the missing bars. H1 is `UNAVAILABLE`, not accepted; its cycle was not falsely labeled MISSED. No minimum or policy was loosened.
- The owner completed the native M15 Demo arm and end flow after this monitoring evidence. The installed panel showed `RUNNING / armed` with the kill switch OFF only during the owner-authorized Demo session, zero open positions, and no forced order. After the owner ended it, the panel returned to execution OFF, kill switch ON, zero open positions, and `NOT_AUTHORIZED`; the guarded runtime `safe_state()` check passed. H1 monitoring remains an explicit broker-history blocker and is not counted as passed.
- All three account workspaces retained `rr_ratio=null` and their saved legacy risk settings; each retained kill switch ON and zero app-reported open positions. The independent 1:1/1:2 RR selector and Victory AI branding were installed and previously passed focused UI, persistence, engine, and EA compilation checks. No RR preset was selected on the owner's behalf.
- PR #111 was reconciled with main through PRs #114 and #115. The only textual merge conflict was the Signal Performance page title, resolved to Victory AI. The main-branch research and shadow-reader changes were retained. The release gate now makes `/performance` and its sidebar entry unavailable on Vercel, while the owner-local A12 reader and Gold Monitor's separate trading performance remain supported. Production currently runs the prior deployment; no production deploy or environment mutation occurred.
- P4X feature scope is frozen. The P4 24-hour soak is **DEFERRED** until Windows VPS deployment, not passed. The owner accepted P4X conditionally on 27 Nov 2026 and authorized PR #111 merge and production deployment after final English-language standardization. P5 remains separately gated. Public historical dashboard development is excluded from P6.

## P4X release handover (conditional owner acceptance granted)
1. The owner explicitly accepted Dupoin H1 as temporarily UNAVAILABLE and authorized merge and production deployment. M15 monitoring and owner-native Demo arm/end passed; H1 did not. Recovery still requires 60 consecutive broker H1 bars or a broker-confirmed session correction supported by authoritative evidence. No forced order is needed. Preserve owner-local state and sealed evidence.
2. After approval, IT pulls the resulting `main`, installs the pinned runtime and EA release through the guarded idle/flat lifecycle, and supplies company credentials through the documented private environment configuration. Keep account bindings, local Keychain data, Wine prefixes and historical ledgers outside Git; do not re-enroll or duplicate terminal instances.
3. For the owner-approved production deploy, remove `VSIGNAL_PERFORMANCE_SHOWCASE` from the Vercel production environment, keep forward analytics and historical publication gates off, and confirm public `/performance` returns 404 with no sidebar item. Gold Monitor's account-bound trading performance remains available. The current production URL must continue to work.
4. The Vercel availability check reported `victory-ai.vercel.app` unavailable. Do not change domains until the owner selects and approves an available name. No P5 infrastructure or 24-hour soak is implied by this P4X handover.

## Dupoin H1 native-history diagnosis, 27 Nov 2026
- The Dupoin terminal's native `XAUUSDu` H1 cache (`H1.hc` and the 2026 `.hcc` history) contains the 26 Nov 21:00 server-time bar and the 27 Nov 01:00 bar, but no 26 Nov 22:00 or 23:00 bars. Its 23:00 WIB read-only EA export calls MT5 `CopyRates` for the latest 200 completed H1 bars. All 200 server timestamps **and OHLC values** matched the engine's accepted journal rows exactly. The challenged capture's 17:00 server-time completed bar becomes 15:00 UTC under Dupoin's approved +7200-second offset, exactly the H1 candle the scheduler evaluated. The EA extraction, relay, engine import and timezone normalization did not create the gap.
- The broker-exported weekly sessions show Thursday's 22:00 and 23:00 server-time hours as open. The installed session validator correctly rejects the four-hour 21:00-to-01:00 gap as an unscheduled closure. The broker-first gateway consequently has 17 consecutive H1 bars, below the unchanged 60-bar minimum; the live H1 cycle remains `UNAVAILABLE`, not `BROKER_VERIFIED` or `MISSED`.
- With no session, a fresh flat broker book and kill switch ON, the isolated Dupoin terminal was restarted through its normal read-only launcher to request same-broker history synchronization. Both native history files grew and received a new modification time, but the two absent timestamps remained absent. This confirms a gap in MT5's broker-sourced native history after resynchronization. Local evidence cannot distinguish a broker-server omission from an MT5 cache that the server has not repaired; no application defect or alternative candle source is established.
- **Temporary status: Dupoin H1 unavailable.** Recovery requires the same Dupoin account and `XAUUSDu` history to supply the missing scheduled H1 bars, or a broker-confirmed session exception supported by authoritative evidence. Then perform a new read-only CopyRates capture and verify 60 valid consecutive bars through the existing gateway. Do not synthesize bars, waive the 60-bar minimum, substitute another broker, or reinterpret an unscheduled gap as closed. The safe restart left the terminal fresh and flat with no session; MT5 reset Algo Trading to OFF after the account change. Only the owner should re-enable it before a future authorized session.
- **Conditional P4X acceptance is technically eligible** if the owner explicitly accepts Dupoin H1 as unavailable for now: prior Markets4you M15/H1 live evidence and Dupoin's M15 monitoring plus owner-native Demo arm/end remain valid. This is not a Dupoin H1 pass or authority to merge, deploy, start P5 or run the soak.

## Final English standardization, 27 Nov 2026
- User-facing website, desktop, onboarding, approval, Gold Monitor, Smart Alerts and MT5 chart copy was standardized to English. Internal identifiers, API contracts, order behavior and historical evidence were retained. Focused UI checks passed 48/48 (Account Console and Performance Showcase); TypeScript no-emit, Python compilation, shell syntax, Swift parsing and focused guide tests passed. The four MT5 variants compiled offline with zero errors and zero warnings; the source/binary manifest verifies 8/8. Broker UAT was not repeated for copy changes. An unrelated launcher process-detection test remains environment-sensitive and was not used as a release gate.
- The P4 24-hour soak remains **DEFERRED until Windows VPS deployment**, not passed. P5 remains a separate owner-authorized integrated MVP.
