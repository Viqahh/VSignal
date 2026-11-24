# Phase 4B-2 — Native Demo Execution & Session-Bound Authorization

Owner authorization: **complete offline integration, one PR.** No live Demo order,
send-enabled EA, live monitoring, runtime deployment or merge. Baseline `main`
`34ed4e1b` (PR #91 merged). Phase 3 Gate 4C, Phase 4B-1C and PR #91 behavior preserved.

## Authorization model

| Layer | What it is | Who writes it | Default |
|---|---|---|---|
| Static capability | engine `DEMO_SEND_AUTHORIZED`, host `HOST_DEMO_COMMAND_AUTHORIZED`, EA macro `VSIGNAL_DEMO_ORDER_SEND` + `ReadOnlyOnly=false` | a separately reviewed Demo-capable build, provisioned only with explicit owner approval | **off** in source and in every installed build |
| Owner policy | `DemoExecutionPolicy` → workspace `demo-execution-policy.json` (0600): user, device, account binding, masked login, Monex-Demo, XAUUSD.m, broker offset, review id, validity (≤ 31 days), timeframes, max lot, max positions (≤ 2), deviation, spread, max session minutes (≤ 90) | the owner, once, outside VSignal | absent → nothing can start |
| Session grant | `DemoSessionGrant` → workspace `demo-execution-session.json` (engine copy) and `state/demo-execution-session.json` (host copy), 0600; plus the derived, session-narrowed `demo-execution-approval.json` and `broker-first-execution-approval.json` | `demo_session.py start`, only after the launchd cutoff reported OK | none |
| Terminal copy | `MQL5/Files/VSignalDemoSession.txt` (session id, binding, expiry, entries 0/1) | the host from its own grant copy; End and the cutoff delete it | none |
| Website | arms automatic entries (`auto_execute`) inside a current session, within its timeframes, lot and position caps | the owner in the Gold Monitor | cannot mint, extend or widen a grant; no route writes one |

`VSIGNAL_EXECUTION_AUTHORIZATION` is unchanged and is never a send permission by itself.

## Three independent checks (same rule, separate copies)

1. **Engine** (`GET /agent/demo/commands`): ordinary commands need the static capability,
   `MT5_DEMO`, the derived approvals, **and** `session_grant_state(...)` = `ACTIVE`
   (`PAUSED` publishes protective closes only). The grant must lie within the policy and
   match user, host and account; lots above the grant and timeframes outside it are refused.
   Each published command carries `session_id`. Arming (`POST /exec/settings`) needs the
   same session.
2. **Host** (`mt5/demo_terminal.py`): `write_command` needs `HOST_DEMO_COMMAND_AUTHORIZED`
   **and** its own grant copy with the same session id, binding, window, pause state, symbol
   and lot cap. Without a grant it delivers nothing and withdraws an unclaimed command;
   a claimed one stays tracked.
3. **EA** (`mt5/VSigDemoBridge.mq5`, send build only): immediately before the durable claim
   and `OrderSend`, `SessionAllows()` requires the terminal copy's session id, binding,
   unexpired window and `entries=1` (protective closes excepted). The one-order UAT and
   transport smoke keep their own approvals.

## Lifecycle

- **Start** (VSignal.app → *Start Demo execution session*): policy current, same host and
  account; no read-only or other Demo session, no stale grant, no UAT/smoke approval;
  fresh flat bound book; owner confirms account, timeframes, max lot, positions, spread,
  minutes and order capability → session record → launchd `com.vsignal.demo-session`
  confirmed `OK` → grants written. A cutoff that cannot be confirmed grants nothing.
- **Pause / Resume**: rewrites both grant copies; Pause also sets `entries=0` in the EA copy
  at once. New entries stop; positions, broker SL/TP and protective closes are untouched.
- **End** (app menu) and **cutoff** (deadline, grant missing/altered/outside policy, policy
  expired, foreign UAT/smoke approval, unverifiable state): every grant copy and the EA copy
  removed, kill switch on, mode `DISABLED`, auto entries off. Open positions, claims and
  `RESERVED`/`UNCERTAIN` intents are never closed or cleared; they are listed in the ledger
  record and reconciliation continues. Works without browser, engine HTTP or app UI.
- **Restart / sleep / crash**: grants are files with absolute UTC windows; an expired or
  missing grant fails closed at all three layers; the launchd job runs at load and every 60 s.

Audit: `demo-sessions.jsonl` (STARTED, PAUSED, RESUMED, ENDED with reason and in-flight
intents), `state/logs/demo-session.log`.

## One-time provisioning (future, owner-approved, not done here)

1. Owner writes `demo-execution-policy.json` (0600) in the account workspace with the
   approved bounds; validate with `DemoExecutionPolicy.model_validate_json`.
2. Separately reviewed Demo-capable build: engine + host capability constants and the EA
   compiled with `VSIGNAL_DEMO_ORDER_SEND`, hashes recorded, installed only into the
   isolated Monex-Demo terminal.

**Rollback:** End the session (or delete the grant files); remove the policy file; reinstall
the default build (capabilities off, no-send EA `a8d1633e…`). The read-only EA, runtime
`80a3bc84` and launcher remain usable for monitoring.

## Gold Monitor settings — end-to-end evidence

| Setting | Persisted → engine → Demo adapter evidence |
|---|---|
| Lot mode MANUAL / AUTO_COMPOUND | `test_saved_settings_reach_the_demo_command` (0.03 manual; 10000/100000 = 0.10 auto); `auto_lot` tests in `tests/local_gold/test_exec_engine.py` |
| Direction BOTH / BUY_ONLY / SELL_ONLY | same test: opposite side blocked, no command; `test_exec_api.py`, `test_risk_and_restart.py` |
| SL / TP distances (MANUAL exit) | same test: BUY sl 2697.20 / tp 2706.20, SELL sl 2703.00 / tp 2694.00; DYNAMIC (ATR) in `test_exec_engine.py`; UI disables distances under DYNAMIC |
| Session hours | `test_exec_engine.py`, `test_auto_exec.py` (CUSTOM window); UI disables window under BROKER_HOURS |
| Daily profit / loss caps, trades per day | `test_exec_engine.py`, `test_auto_exec.py`, `test_risk_and_restart.py` |
| Max concurrent (≤ 2) | `test_concurrency_and_timeframe_limits_hold_inside_the_session`; 3 refused (422) |
| SL re-entry (bounded ≤ 10) | `test_exec_engine.py` |
| Max spread | `test_saved_settings_reach_the_demo_command` (0.15 < quote 0.20 → blocked); EA re-checks the approval cap |
| Exposure | `test_auto_exec.py`, `test_demo_bridge.py` |
| 24 h close | `test_timed_close_command_targets_only_its_owned_demo_ticket` (passes while paused) |
| M15 / H1 | session grant timeframes enforced at arming and publication |
| TP cooldown 60 min | `test_exec_engine.py`, `test_auto_exec.py`, `test_exec_api.py` |

UI: manual lot disabled under AUTO_COMPOUND, SL/TP distances under DYNAMIC, session window
under BROKER_HOURS (`accountConsole.test.tsx`).

## PR #92 review fixes

- **STARTING phase.** Start writes a `STARTING` record (no grant, zero send authority),
  releases the session lock, registers the cutoff and waits for the **real watcher's**
  first `OK` (the watcher reports OK in `STARTING`; a start not finished within 120 s is
  ended as `STARTUP_TIMEOUT`). It then re-takes the lock, confirms the record is still
  this `STARTING` session (a cutoff or End in between wins), writes every grant (session
  grant last) and switches to `ACTIVE`. Any failure rolls everything back
  (`STARTUP_FAILED`). Tests run the copied watcher as its own process, as launchd does.
- **Monitoring approvals.** Start installs the separately authorized M15/H1
  `ApprovedPolicy` approvals for the session window from the owner's existing monitoring
  template (the same helper the 4B-1C read-only session uses); End/cutoff remove them and
  switch monitoring off. Test: a decided completed candle (as a scheduler cycle stores it)
  → platform `pipeline._execute` → `auto_tick` → Demo adapter → published command with the
  session id; NO_TRADE adds nothing.
- **Revocation.** The host re-reads its grant after writing the EA's session file and
  withdraws it if Pause/End/cutoff changed the grant meanwhile. Start, Pause, End and the
  cutoff share an exclusive lock; End is idempotent. **Stop VSignal** ends an active Demo
  session first. Claimed commands, `UNCERTAIN` intents and open positions are kept.
- **Owner cash envelope.** `DemoExecutionPolicy` now requires `max_cash_loss_per_order`,
  `max_daily_loss` (USD), `max_trades_per_day` and `max_exposure_lots`. The engine re-checks
  them at command publication (per-order cash loss; today's realized loss plus the planned
  entry-to-stop risk of every reserved/uncertain/open intent; trades; exposure;
  concurrency), whatever the website settings say; arming beyond trades or exposure is
  refused with the field named.

## PR #92 final lifecycle corrections

- **Cold start.** A reviewed Demo-capable build (only `DEMO_SEND_AUTHORIZED` and
  `HOST_DEMO_COMMAND_AUTHORIZED` on) may start with no `VSIGNAL_EXECUTION_AUTHORIZATION`
  when the Demo bridge is readonly with binding and login and
  `verify_demo_authorization.py --policy` confirms the owner's current, owner-only
  `demo-execution-policy.json` for this account. It claims no authorization: the kill
  switch is engaged and no grant is written. Smoke ids, mobile and live gates still refuse.
- **Immutable session binding.** `demo_commands.session_id` is set once when an ordinary
  command is created (`broker_for` stamps the current grant). Publication requires it to
  equal the current grant; it is never relabelled. A command created under another or no
  session is never delivered; the host and EA check the same id.
- **Post-End reconciliation.** With no grant and execution `DISABLED`, the enrolled host of
  the owner's policy may still post receipts for commands a session created, and the book
  for read-only `reconcile`/`settle_closures` (`RECONCILED_AFTER_REVOCATION`), while any such
  command lacks a receipt or its intent is `RESERVED`/`UNCERTAIN`/`OPEN`. The approval is
  rebuilt in memory, already expired, never written; commands stay refused; nothing is
  queued or closed; uncertain outcomes are kept until broker evidence settles them.
- **Revocation race.** The host writes the EA's session file only while holding the
  launcher's session lock (`state/demo-execution-session.lock`, non-blocking: during
  Start/Pause/End/cutoff it writes and delivers nothing). Pause rewrites the EA file
  atomically. Tested with real threads: a Pause or End that starts mid-pass waits for the
  host, then wins. **In-flight broker calls:** once the EA has passed `SessionAllows` and
  claimed a command, its `OrderSend` cannot be recalled by End; the claim is kept and its
  receipt is reconciled as above. Unclaimed commands are withdrawn and never sent.
- **Cash envelope.** Planned loss per item = (stop distance + 2 × approved deviation) ×
  lot × contract size + round-trip commission, over the broker's actual book (every
  position on the account, VSignal's or not) plus ledger intents the book does not show yet.
  A position without a stop fails closed. This is a planning bound, **not a guaranteed loss
  ceiling**: stops can fill beyond any slippage allowance, and swaps are excluded.

## Owner-approved values still missing

The four envelope values above have **no defaults** and must be approved by the owner in
`demo-execution-policy.json`; nothing in VSignal invents them. The policy's other values
(max lot, positions, deviation, spread, timeframes, session minutes, validity) likewise.

## Outstanding before any live Demo UAT

- Owner approval and provisioning of the policy and of an independently reviewed
  Demo-capable build (compile, hash, install into the isolated terminal only).
- Live verification of host and EA readiness (shown `UNKNOWN` until then), a bounded
  targeted UAT window, and broker-evidence reconciliation of any fill.
