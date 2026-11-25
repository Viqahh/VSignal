# P1 Smart Alerts — checkpoint and controlled MT5 Mobile UAT

State: `OFFLINE_READY`; installed as `3cd11e6` on 25 Nov 2026 (backup `backup-pre-3cd11e6-*`, signed-in page verified). **One handset test `LIVE_VERIFIED`** on 25 Nov 2026 (`CONTINUOUS_OPERATION_P4.md`).
`MOBILE_SEND_AUTHORIZED` (engine), `HOST_MOBILE_SEND_AUTHORIZED` (host) are False; the EA notification code is compiled
out and `EnableMobileSend` is false. Screenshots: `docs/evidence/smart-alerts/` (synthetic account, invented ID).

## Implemented versus missing (before this work) and what was done
| Area | Before | Now |
|---|---|---|
| Outbox, event key, opt-in, record-only channel, salted ID | present | reused |
| Broker fills confirmed after the first pass | reported `REJECTED`, then never | from the ledger; unknown after 2 min is `EXECUTION_UNCERTAIN` |
| Close by time limit or by hand | reported as a stop | `POSITION_CLOSED_OTHER` |
| Daily loss | any negative day was a "limit" alert | only when the limit is reached; profit target too |
| Repeat of a recorded candle | false "degraded" alert | nothing |
| Attempt without an intent id | one alert ever per outcome | one per candle |
| Kill switch | only during a pass that could execute, daily | each engagement, whoever made it |
| Monitoring started, recovered, missed candle, stale data, native session over, host silent now | missing | added |
| Signal over, optional daily NO_TRADE summary (off, in-app only) | missing | added |
| Max positions, daily entries, TP cooldown | partial | added |
| Evidence class on each alert and message | missing | simulated / planned / attempted / broker-confirmed |
| Timeframe choice, read/unread, filters | missing | added |
| Process stopped mid-record | stayed pending | finished on the next pass |
| Retention | never called | 30 days, each pass |
| Handset queue | no expiry, lease, retry, cooldown or binding | all added; see below |
| One mobile fault stopped the host's order reconciliation pass | yes | isolated |

Existing opt-ins are kept; a kind split out of an older one follows the saved choice until changed.

## Where things are
`app/platform/alerts.py` (kinds, outbox, handset queue, readiness), `app/platform/alert_events.py` (what is recorded and
from what), `api/platform.py` (`/alerts/*`, `/agent/mobile/*`), `mt5/demo_terminal.py` (`_mobile*`),
`mt5/VSigDemoBridge.mq5` (`ProcessMobile`), `apps/web/app/account/workspace/Alerts.tsx`.

## Delivery rules
- `HELD` → `DISPATCHED` (committed before hand-over, one in flight) → `TERMINAL_ACCEPTED_UNVERIFIED`, `FAILED_NO_RETRY`
  or, after 5 min without an answer, `UNKNOWN_NO_RETRY`. A late answer may settle an unknown outcome, never repeat it.
- Retry only for 4517 (settings) and 4518 (too frequent), which prove nothing was sent: 3 attempts, growing wait, only
  while current. 4515 is ambiguous and is never repeated.
- Expiry: a signal lasts while its candle is the current completed one, everything else 30 min from the event.
  Enforced in engine, host file and EA. Rows from before this change have no expiry and never leave.
- 10 messages an hour, 20 for critical; 6 hand-overs a minute; EA at least 7 s between calls; 15 min cooldown for
  repeating conditions. Official limit: 255 characters, 2 calls/s, 10 calls/min, may be disabled when exceeded;
  `true` means sent from the terminal ([SendNotification](https://www.mql5.com/en/docs/network/sendnotification),
  [error codes](https://www.mql5.com/en/docs/constants/errorswarnings/errorcodes), read 25 Nov 2026). Message cap: 160.
- Only the paired, reporting host of the same account receives. Until the owner confirms a test on the handset, only a
  test may leave.
- Every pairing is a new random generation. Queued rows, hand-overs, local files, EA claims, receipts and the owner's
  confirmation carry it; an earlier generation can never lease, be offered, or prove the present one. Re-pairing the same
  ID is a new generation. Pairings saved before this change have none and must be made again.
- Authorization, host, generation, category and timeframe are read in the transaction that leases. Turning a choice off
  withdraws held messages at once; turning it on again revives none.
- Host: `status` and `validate` lease nothing; `lease` is asked only when no local message exists. Each message is validated
  right before the terminal can see it and on every pass after. A host that finds it refused before that reports 90002
  (certainly not sent). After that point **it cannot be recalled**: the file is removed, the outcome stays unknown
  until a receipt settles it, and the page says so. The EA may still read a file for up to one 15 s host pass.
- A receipt the account cannot own, or of an older format, is kept as `.refused` evidence and blocks nothing.
- No notification code path reaches an order path (tested). Failure reasons carry type names, never messages or IDs.

## Known limits
- The installed runtime is broker-first, so `SIGNAL_ELIGIBLE` (`VERIFIED` only) does not fire there. Broker observations
  raise the separate opt-in `BROKER_SIGNAL_OBSERVED`, monitoring only: `BROKER_SIGNAL_ALERT_CONTRACT_PROPOSAL.md` (accepted).
- Events are recorded when the host or the owner's page asks. With both silent (cutoff stopped the agent, page closed)
  an event is recorded at the next request, and its handset message has usually expired. Background watching is P4.
- A missed-candle gap may include market closure: no session calendar exists. Position limits count VSignal's own ledger.
- A session end cannot be told from expiry after its grant is removed; the alert says so.
- The EA compiles (below) but the send-enabled build has never been built or run. Alert bodies stay English.
- `VSigGoldNotificationSender.mq5` is the older one-shot sender. It is not used by this path and is unchanged.

## Verification (25 Nov 2026)
- Engine and host: 1190 passed, 5 failed (`tests/platform`, `tests/local_gold`, `tests/mt5`). The same 5 fail on the
  untouched base `f12d520` (1173 passed): the three older engine tests and two run-order mt5 tests of row 15.
- Web: typecheck, lint (one existing warning), 866 unit tests, webpack production build, 12 browser journeys against a
  real engine on a throwaway synthetic deployment, axe on the tab, overflow on it at 375/768/1440 px.
- Review corrections: both defects reproduced on `8ab6f85` first (an old pairing's receipt made the new one READY; an
  opted-out message was leased). After: 209 targeted engine/host tests pass, 1 known
  baseline failure (`test_broker_history_multiwindow…`); 61 targeted web tests, 3 browser journeys. Full suites not repeated.
- Send gates were opened only inside tests, against stand-ins. No terminal, runtime, collector, policy or research file
  was touched.
- Contract enabled: 258 targeted engine/host tests, 61 web tests.
- Native integration: 210 targeted engine/host/launcher tests, 42 web tests; flag inspection checked against four real releases.
- EA, 25 Nov 2026: copied MetaEditor, throwaway Wine prefix, network and home writes denied. Committed source, no send macro:
  0 errors, 0 warnings (`.mq5` sha256 `2af4030e…`, `.ex5` `bd97037c…`). The notification block is excluded from that build, so it was
  also compiled from a scratch copy with `SendNotification` replaced by a stub returning false: 0 errors, 0 warnings. Order
  macro undefined in both. Not installed; both terminal processes kept their process ids.

## Native one-message authorization (default OFF)
`launcher/macos/VSignal.app/Contents/Resources/mobile_uat.py` (menu: Authorize one mobile test, Enter MetaQuotes ID, Revoke
mobile test) and `app/platform/mobile_grant.py`.
- Written only by the owner at this Mac, 0600, engine and host copies that must agree. At most 30 minutes, at most two hours
  ahead, one message, bound to user, host, account binding and review id; a review id is spent for good. No route writes it.
- A launchd cutoff is confirmed before any copy exists and removes them at the deadline or on any safety failure.
- Engine and host each refuse beside any order constant, approval, session, released kill switch or enabled mode, and
  without a current read-only session for the same account and host. Each keeps its own durable one-message claim; only a
  certainly-unsent answer (4517/4518) may retry that same message.
- It narrows the static flags and turns none on. They stay False in the default build. `send_gates.py` reads every flag from
  its canonical source and refuses on a missing, repeated, computed, rebound or differing value (the launcher earlier looked
  for the engine's mobile flag in the wrong file). A mobile-capable build starts only with both mobile flags, no order
  gate and a scheduled or current authorization.
- The MetaQuotes ID goes from a hidden dialog through a pipe, is checked against the page's pairing, sits in a 0600 file until
  the host deletes it on reading (45 s at most), and lives in the host's memory for the window. No argument, environment
  variable, log or lasting file. Revoking also ends the pairing. Stop VSignal revokes an open window.

## Controlled MT5 Mobile UAT (needs the owner present)
Authorization wording: "I authorize one MT5 Mobile test notification on Monex-Demo `****258`, isolated terminal, from [start]
to [end, at most 30 min] WIB, review id [id], including the temporary mobile-only build and its rollback. No order
sending is authorized."

1. Claude: backup; record flags, kill, mode, grants, orders, terminal process ids. Prepare the UAT commit: the default build
   with exactly two lines changed (`MOBILE_SEND_AUTHORIZED`, `HOST_MOBILE_SEND_AUTHORIZED`), never pushed; and an `.ex5` with only
   `VSIGNAL_DEMO_MOBILE_SEND` (order macro undefined), both hashed.
2. Owner, VSignal.app: **Authorize one mobile test**, review id, start time about 15 minutes ahead.
3. Claude: install the UAT build with `refresh_runtime.py` (refused without step 2), verify flags and state.
4. Owner, isolated terminal only: Options → Notifications, exactly one MetaQuotes ID, push enabled; replace the bridge EA on
   its own XAUUSD.m chart with the UAT `.ex5`, `ReadOnlyOnly=true`, `EnableMobileSend=true`, same other inputs.
5. Owner, VSignal.app: **Start read-only monitoring session**.
6. Owner, Peringatan Pintar: all kinds off; enter the ID, **Siapkan ID**. When the window opens, VSignal.app: **Enter MetaQuotes ID**.
7. Owner: **Kirim pesan uji** once. Expected: `VSignal · MOBILE TEST · TEST · Notification test · dd/mm hh:mm WIB`.
8. Claude: record the terminal's answer. Accepted by the terminal is not receipt.
9. Owner: only if visible on the phone, **Pesan uji tampil di ponsel saya**, inside the window.
10. Owner, VSignal.app: **Revoke mobile test**, **End monitoring session now**; restore the previous EA in the terminal.
11. Claude: install the default build again, archive claim and receipt files, verify flags False, kill ON, DISABLED, no grants,
    no orders, databases and policy unchanged; final report.

Stop at once on a second message, an unexpected kind, the wrong phone, or any order or position change. Step 10 alone stops
everything; the cutoff does the same without anyone.

## Owner actions left
1. Review and merge the PR. 2. Opt in to the broker observation alert if wanted (contract approved 25 Nov 2026; off by default).
3. Authorize a runtime refresh. 4. Authorize the UAT above. 5. Provide the P2 requirements.

## Integration with parallel research (PR 100)
Trial merge with `16960e9` conflicts only in `CURRENT_PHASE.md` and `ADAPTIVE_MVP_CHECKPOINT.md` (both add entries).
Whichever merges second must keep **both** sides: PR 100's data-integrity disclosures, research roadmap and row edits in full,
plus row 18, the P1-P6 table and the Markets4you / USD 1,000 Demo requirement from here. No code conflicts.

## Product Development roadmap
See `ADAPTIVE_MVP_CHECKPOINT.md`.
