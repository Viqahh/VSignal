# P3 Self-service operation — checkpoint

## What the owner does now
| Routine | Where |
|---|---|
| Select the broker | Gold page, Akun broker. The launcher follows it; a terminal already enrolled for that account is used without asking |
| First session on an account | VSignal: Mulai pemantauan baca saja. "Hubungkan Mac ini?" replaces code copying |
| Start, stop | VSignal: Mulai / Akhiri pemantauan. Page: Mulai pemantauan otomatis, Hentikan, Periksa sekarang |
| Something is wrong | VSignal shows the findings and preselects the next action; the page shows "Langkah berikutnya" |
| Handset test | VSignal: Uji notifikasi ponsel (terpandu). One flow, reopen to continue, Cabut uji notifikasi to end |
| Auto Trading settings | Unchanged; saved per account. Accounts without an owner policy say they are observation only |

## What each finding rests on
Launcher `guide.py`: app differs from its runtime, page account against terminal, wrong terminal, missing or old EA, order code in the EA,
stale book, still prices, positions, expired policy template. Page `journey`: host, session approval (with expiry), host report,
terminal book (with the host's own fault), EA build, connection, monitoring. Nothing is inferred; unreported is "Belum diketahui".

## P1 notification defects closed
- The test button needs, besides every earlier gate, the host's report that it holds the ID **for this pairing** and a fresh terminal
  book whose EA is notification-only, enabled, push-ready, read-only and without order code. A press before that is refused and
  spends nothing; a request withdrawn before hand-over spends nothing. The one-message claim at hand-over is unchanged.
- The end is the owner's clock time; a late start never extends it.
- The temporary build is derived by the launcher from the installed release: a copy with exactly the two mobile lines changed, its digest in
  the authorization, checked at start. No release or commit is prepared by hand. Switching happens inside the authorized flow;
  Stop VSignal still revokes. Revoking, expiry and the next launch put the default release back.
- The notification-only EA is copied into the terminal with the authorization and removed with it.
- Every step and choice is logged; the guide stops after a bounded number of tries.

## Launcher identity
Refresh installs the app that belongs to the runtime and keeps the old one under a name macOS does not open as an application. A copy outside
`~/Applications` refuses to act (P2). The guide reports an app that differs from its runtime.

## Verification
- Engine, host, launcher: 714 passed in the impacted run; 5 failed, 4 known baseline and 1 source-order check corrected and passing.
- Web 866 unit, 13 browser journeys against a real engine, typecheck. EA: both builds 0 errors, 0 warnings
  (`VSigDemoBridge.ex5` `0f3ebc76…` no send code; `VSigDemoBridgeMobile.ex5` `6c9c3adb…` notification only, order macro undefined).

## Live evidence on the installed runtime (25 Nov 2026)
- Owner journey from VSignal.app: finding shown, "Mulai pemantauan baca saja" chosen, Markets4you terminal picked from the page, session 14:27.
- Both running EAs replaced by the owner with the no-send build and report it themselves: no order code, no notification code, read only,
  push off. Previous binaries in `backup-pre-P3-20261125T142226/experts` (owner-local).
- Signed-in page: every step met on Markets4you and on Monex; after a session ends it names the session as the next step; lot saved 0.02 on
  Markets4you while Monex kept 0.01; MT5_DEMO mode and Start refused 403; the test request refused 409 with nothing queued.
- Back on Monex the launcher picked its terminal by itself; the new EA reports the full specification.
- The refresh installed the app; the shadow collector's scheduled pass and its job are unaffected.

## Limits
- A window is opened by the owner at this Mac; the page cannot start or extend one. The terminals' logins, charts and push settings are physical.
- A terminal fault is the host's own wording; an unknown one shows the generic instruction.
- One handset test is verified (`CONTINUOUS_OPERATION_P4.md`); ongoing delivery needs its own authorization. Background watching, VPS: later phases.
