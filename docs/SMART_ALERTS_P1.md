# P1 Smart Alerts — checkpoint and controlled MT5 Mobile UAT

State: `OFFLINE_READY / PR REVIEW`. **Not `LIVE_VERIFIED`:** no message has been sent and no handset has received one.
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
- EA, 25 Nov 2026: copied MetaEditor, throwaway Wine prefix, network and home writes denied. Committed source, no send macro:
  0 errors, 0 warnings (`.mq5` sha256 `2af4030e…`, `.ex5` `bd97037c…`). The notification block is excluded from that build, so it was
  also compiled from a scratch copy with `SendNotification` replaced by a stub returning false: 0 errors, 0 warnings. Order
  macro undefined in both. Not installed; both terminal processes kept their process ids.

## Controlled MT5 Mobile UAT (not authorized; every step needs the owner present)
**Authorization, recorded verbatim by the owner first:** "I authorize one MT5 Mobile test notification on Monex-Demo
`****258`, isolated terminal, from [start] to [end, at most 30 min] WIB, review id [id]. No order sending is authorized."

Prerequisites
1. P1 merged and the runtime refreshed by its own authorization (backup first; new columns are additive).
2. Kill switch ON, execution DISABLED, auto entry off, no Demo session grant, `HOST_DEMO_COMMAND_AUTHORIZED` and
   `DEMO_SEND_AUTHORIZED` False. Record all of them before and after.
3. A reviewed UAT-only build: `MOBILE_SEND_AUTHORIZED=True`, `HOST_MOBILE_SEND_AUTHORIZED=True`, and the EA compiled with
   `VSIGNAL_DEMO_MOBILE_SEND` only. `VSIGNAL_DEMO_ORDER_SEND` undefined, `ReadOnlyOnly=true`. Record source and `.ex5`
   hashes. Never commit the flags.
4. Isolated terminal, own `XAUUSD.m` chart, `EnableMobileSend=true`. StarEA and the other terminal untouched.
5. Owner puts the MetaQuotes ID into that terminal (Options → Notifications), enables push, keeps exactly one ID, and
   sets `VSIGNAL_MT5_MOBILE_ID` in the host environment. Owner types it in Peringatan Pintar. Never in chat, Git or logs.
6. All alert kinds opted out before pairing: once a test is confirmed, held messages may leave. Pairing withdraws older ones.
7. Native read-only session running so the host reports.

Steps
1. Kesiapan pengiriman: all engine conditions pass; "Penerimaan di ponsel" does not; host and EA stay unknown.
2. Owner presses **Kirim pesan uji** once. Expected text: `VSignal · MOBILE TEST · TEST · Notification test · dd/mm hh:mm WIB`.
3. Evidence of the provider's answer: receipt file relayed, state `TERMINAL_ACCEPTED_UNVERIFIED`, terminal Journal line.
   4517/4518 retries at most twice; any other answer ends the test.
4. Before confirming, check the page shows this test without "(perangkat sebelumnya)". Owner checks the handset. Only if the message is visible: press **Pesan uji tampil di ponsel saya**. Record
   `OWNER_CONFIRMED`, time, masked suffix and a redacted photo. This is the only step that proves receipt.
5. Nothing further is sent: confirm only one row left the queue, then revoke at once.

Stop at once on a second message, an unexpected kind, an order or position change, or a wrong handset.

Revocation and rollback: **Hapus ID**; remove `VSIGNAL_MT5_MOBILE_ID`; detach the EA and restore the previous `.ex5`; end the
session; restore the previous release; confirm the `VSignalDemoMobile*` files (including `.refused`) are gone or archived, both flags are False,
kill ON, execution DISABLED, no grants, zero orders and intents. Claim and receipt files are evidence: archive, then delete.

Pass: one accepted answer, one owner-confirmed message, trading state identical before and after, revocation verified.

## Owner actions left
1. Review and merge the PR. 2. Opt in to the broker observation alert if wanted (contract approved 25 Nov 2026; off by default).
3. Authorize a runtime refresh. 4. Authorize the UAT above. 5. Provide the P2 requirements.

## Integration with parallel research (PR 100)
Trial merge with `16960e9` conflicts only in `CURRENT_PHASE.md` and `ADAPTIVE_MVP_CHECKPOINT.md` (both add entries).
Whichever merges second must keep **both** sides: PR 100's data-integrity disclosures, research roadmap and row edits in full,
plus row 18, the P1-P6 table and the Markets4you / USD 1,000 Demo requirement from here. No code conflicts.

## Product Development roadmap
See `ADAPTIVE_MVP_CHECKPOINT.md`.
