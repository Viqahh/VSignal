# P5 acceptance matrix — 29 Nov 2026

This is a draft PR review record. `PASS` means implementation and the named
local check passed; it does not mean company deployment acceptance.

| Original P5 requirement | Status | Evidence and limit |
|---|---|---|
| Preserve Binance Crypto and vendor defaults | PASS | Source defaults to `VENDOR`; existing Binance path was not changed. Previous cross-asset regression and web build evidence is in `P5_IMPLEMENTATION_STATUS.md`. |
| Cross-platform read-only multi-asset MT5 feed | PASS | Manifest-verified MQL5 EA and shared file adapter; approved isolated Wine terminal exported 12 actual XAUUSD/EURUSD timeframe pages. Windows terminal still untested. |
| Exact product, symbol, account and quote identity | PASS | Adapter compares exact exported fields with reviewed proof. Explicit `GOLD_CFD` path requires USD/USD, calculation mode 4 and Gold description; focused identity tests pass. This broker's proof has not been approved. |
| UTC/DST, sessions, gaps, incremental history, cache and freshness | PASS | Focused reference tests cover ambiguity, closure, overlap and stale data. The approved terminal's historical transition and exceptional-session evidence remains incomplete. |
| Analysis, Signal AI, Scanner and truthful unavailable states | UNVERIFIED | Existing provider integration and API tests pass with fixtures. Genuine local broker history cannot pass all clock/session proofs yet, so no real end-to-end result is claimed. D1 and unsupported maps remain unavailable. |
| API authentication, scoped credentials, rate bounds and health | PASS | Server-only API token, reference health and process-local rate bound implemented; focused tests passed in prior checkpoint. Company HTTPS and secret manager are pending. |
| P4X Windows owner-session implementation | PASS | Authenticated Account panel and API bind owner password, selected account, one live local agent, exact broker book and reviewed policy. Start/pause/resume/end/revoke/emergency stop, host worker selection and separate cutoff lease are implemented. Demo starts paused. A private derived Demo-only build can be prepared after owner approval; it was not activated. 14 focused Python/static tests and web typecheck pass locally. |
| Windows Smart Alerts owner and notification lifecycle implementation | PASS | Authenticated Smart Alerts owner policy and bounded test/alert grants use the existing outbox, pairing and notifier EA. A separately reviewed private build can flip only the mobile gates after owner approval; default gates remain false. The account-bound host receives the ID through private stdin and a one-use file. Quota, deduplication and test-first delivery remain in the shared outbox. Engine and host require the independent cutoff; the EA command expires no later than its five-second lease. Cutoff restart/expiry and Stop/Configure/Recover/Backup/Rollback revoke grants. Fifteen focused Windows notification/session tests and web typecheck pass locally. No capability was prepared or message sent. |
| Windows Smart Alerts native operation and handset delivery | UNVERIFIED | Native Windows ACL, scheduled-task cutoff, terminal notifier, phone pairing, quota and revocation need a Windows runner and separate owner-controlled notification UAT. No live send was attempted. |
| P4X Windows native behavior | UNVERIFIED | Native Windows account isolation, worker and EA response, cutoff expiry, manual stop and restart have not run. No Demo resume or order was attempted. |
| Windows installation and lifecycle implementation | PASS | Installer, private ACL/DPAPI configuration, dedicated MT5 setup, manifest verification, default-off and reviewed-build selection, scheduled tasks, startup ordering, revocation-first stop, recovery, backup and rollback have executable scripts and commands in `P5_WINDOWS_INSTALL.md`. Targeted local checks pass. |
| Windows installation and lifecycle native execution | UNVERIFIED | PowerShell parsing and lifecycle job await a Windows runner; company VPS installation also awaits IT. |
| English website, desktop and EA copy | PASS | Owner accepted current website copy; prior Safari and desktop/EA compilation checks are recorded in `P5_IMPLEMENTATION_STATUS.md`. New Windows controls are English and typechecked; they have not rendered on native Windows. |
| Dupoin H1, public performance, P4 soak and no sends | PASS | H1 remains `UNAVAILABLE`; public Signal Performance remains disabled; soak remains `DEFERRED`; static send gate check prints all capabilities false and review IDs empty. |
| Broker evidence, genuine source switch and local end-to-end | BLOCKED | `review_broker.py` and proof/policy templates are ready; `P5_MONDAY_BROKER_UAT.md` records the separate read-only acceptance sequence. Product rights, historical UTC/DST transitions and exceptional sessions still need authoritative broker review after market reopen. Analysis, Signal AI and Scanner cannot be claimed on genuinely validated MT5 history yet. |
| Company Windows VPS acceptance and data rights | BLOCKED | IT needs the VPS, dedicated Windows account/terminals, credentials, HTTPS/firewall/secret manager and broker display/redistribution approval. No company deployment performed. |

## Exact remaining actions

1. Broker owner or IT supplies the actual account's XAUUSD/EURUSD contract
   specifications, product and display rights, historical UTC/DST transitions,
   trade/quote sessions and exceptional closure notices. Review the exporter
   facts with `review_broker.py`, fill the templates, and validate every intended
   market/timeframe on fresh broker history after reopen.
2. Restore GitHub Actions billing or provide a Windows runner. Parse both
   PowerShell scripts, run the manual P5 workflow and exercise native
   install/start/restart/manual-stop/recover/backup/rollback, including cutoff
   expiry and account isolation. No CI rerun was made while billing is blocked.
3. IT supplies the dedicated VPS and Windows account, broker Demo credentials
   entered interactively into two isolated MT5 terminals, one bound agent
   credential, managed HTTPS/firewall and the server-only API token. Follow
   `P5_WINDOWS_INSTALL.md`, then verify reference health and genuine Analysis,
   Signal AI and Scanner responses. Keep order and notification sends off.
4. Any future use of a private Demo or notification-capable build needs its
   own owner approval and native cutoff/EA evidence. Both capabilities stay off
   in this development run; no order or notification was sent.
