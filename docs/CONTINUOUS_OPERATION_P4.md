# P4 Continuous operation and desktop control panel — checkpoint

## Control panel
`launcher/macos/panel/VSignalPanel.swift`, compiled at refresh into `VSignal.app`. One window: Broker & Akun, Auto Monitoring, Auto Trading
Demo, Smart Alerts, Sistem, Emergency Stop always visible. It holds no state: `panel.py status` is the page's own dashboard for the page's
account plus what only this Mac knows; every action is a launcher command. Closing it ends nothing; reads pause while it is not visible.
Without the compiled panel the app falls back to the previous menu.

## Continuous read-only session (`continuous.py`)
| Rule | How |
|---|---|
| Window and maximum | owner confirms both natively: window 1–24 h, maximum up to 168 h from the start. Owner policy expiry narrows both |
| Renewal | only the owner's Perpanjang; never past the maximum; supervision never moves a deadline |
| Contracts | 90-minute sessions and `ReadOnlyFullBookApproval` (8 h) are unchanged. The launchd job re-issues the 8 h approval inside the owner's deadline after policy and clock are checked again; offline, it is not re-issued and runs out |
| Authority | read only. Any execution grant, released kill switch, missing grant, clock drift or ended policy ends it |
| Recovery | engine, website, host gone or not ticking: `vsignal-launcher recover`, at most 12 in 24 h, 1–15 min apart, then it ends. Never beside the owner's own launcher action; never for an ended or expired session |
| Spent candle bounds | new approvals (own bounds, same deadline) only from a fresh, flat, identically bound book and a checked clock; counted in the same budget. Missed candles stay missed |
| Sleep | the Mac is kept from idle sleep while the host runs; after a forced sleep missed candles are counted, not replayed |
| Stop | Akhiri pemantauan, Hentikan VSignal, deadline: grants removed, monitoring off, host stopped, job removed |

## States (`operation.py`, page and panel read the same view)
Mengamati, pasar tutup, data tidak segar, terminal terputus, host tidak tersedia, dijeda, izin berakhir, belum diizinkan, candle terlewat.
Market hours are the broker's own published weekly sessions and offset. Holidays and early closes are not in them: an unknown gap is
treated as open, so it shows as stale or missed, never as closed. A changed broker offset (DST) ends observation until the owner re-authorizes.
A candle is due only if the market is open when it would be read, so the last candle before a break is not due.

## Notifications
Ongoing delivery is its own scope `MOBILE_ALERTS_BOUNDED`: at most 24 h, at most 50 hand-overs, named kinds, its own pairing, begins with one
confirmed test, refused beside any order capability. The one-message scope is unchanged. The host forgets the ID on restart, so recovery
never resumes delivery. The default build sends nothing. Alerts are recorded by the session's job without browser or host.

## Evidence and soak
`~/Library/Application Support/VSignal/readonly-evidence/<session>.jsonl` (events, a 5-minute sample) with the journals and the session
ledger. `vsignal-launcher evidence [session]` or the panel: expected and completed candles, missed with reasons, duplicates, recoveries,
memory, end. States: SOAK_RUNNING, SOAK_COMPLETED, ENDED_EARLY. Start: panel, "Catat sebagai uji ketahanan 24 jam".

## P1 and P3 closed
Handset evidence of review `UAT-20261125-1435`: one MOBILE_TEST, terminal accepted (attempt 1, code 0), owner confirmed, one grant use,
owner revoked 07:41:42Z, pairing ended, nothing in flight, grants and notification EA file removed, default build restored. One test message;
it proves no ongoing delivery.

## Defect found in preflight
The installed launcher ran its shell under Rosetta and hung after the 14:41 revocation with the launcher lock held (a child's exit was never
delivered). The app now runs native arm64; the panel is arm64 and starts every command natively.

## Governance notes
- Phase 4B-1C enforced 90 minutes "until 24 h is approved" and refused more than 8 h "until the rolling full-book design is approved". The P4
  prompt approves 24-hour sessions; both earlier limits still hold for the ordinary session.
- No EA source, strategy, threshold, research or owner policy changed.

## Live evidence, 25 Nov 2026 (PR 109, `7ae267e` installed)
- Backup `backup-pre-P4-20261125T152004`; migration rehearsed on a copy (0 problems, previous build reads it); live comparison 0 problems.
- Real app: one window and one process on a second open; close and reopen keep the process; quitting the panel leaves the session running;
  a session started in the panel shows the same state, deadline and next observation on the signed-in page.
- Monex session `20261125T082244Z`: M15 closes 15:30, 15:45, 16:00 and H1 close 16:00 WIB all BROKER_VERIFIED once, the last ones with the built-in
  browser closed and the panel quit. Killed host and engine: recovered in 8 s at the next pass (about one minute). Terminal process
  suspended 110 s: "Terminal terputus", stale books refused, then observing again. Rehearsal session `20261125T080753Z` recovered host and
  engine separately. Second start, over-long renewal and account switch refused; Demo start cancelled. Owner-requested end 16:01:04 WIB: grants
  removed, monitoring off, host stopped, kill ON, mode DISABLED, job gone, nothing resumed 75 s later.
- Deadline expiry was later live-verified in the P4X 26 Nov one-hour M15/H1 session (see `SELF_SERVICE_TRADING_P4X.md`). Not shown live:
  approval roll after 7 h, market closure and sleep. Extended reliability validation belongs to the scheduled 24-hour soak.
- Shadow collector: the older test `test_uninstall_keeps_the_ledgers` ran the real `launchctl bootout`; a test run at 15:01 unloaded the job.
  Reloaded 15:20 from the unchanged plist (one ordinary OK pass, no scheduled pass missed); ledgers empty before and after. The test no longer reaches launchd.
- 24-hour soak: prepared, **not started**. Owner: VSignal, M15 + H1, 24 jam, "Catat sebagai uji ketahanan 24 jam", Mulai pemantauan.
