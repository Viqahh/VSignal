# P5 acceptance matrix — 30 Nov 2026 final acceptance run (feature frozen)

> **Status (1 Dec 2026):** released — PR #116 merged to `main` as `7c803f3` and deployed
> 30 Nov 2026. References below to a draft PR or an unmerged candidate are the
> pre-merge record. Native Windows acceptance, broker certification, live UAT and the
> 24 h soak remain pending (P7).

P5 is frozen again after the exceptional-closure contract fix below. Only
owner-supplied evidence, native Windows and company VPS acceptance remain.

This is a draft PR review record. `PASS` means implementation and the named
local check passed; it does not mean company deployment acceptance.

| Original P5 requirement | Status | Evidence and limit |
|---|---|---|
| Preserve Binance Crypto and vendor defaults | PASS | Source defaults to `VENDOR`; existing Binance path was not changed. Previous cross-asset regression and web build evidence is in `P5_IMPLEMENTATION_STATUS.md`. |
| Cross-platform read-only multi-asset MT5 feed | PASS | Manifest-verified MQL5 EA and shared file adapter; approved isolated Wine terminal exported 12 actual XAUUSD/EURUSD timeframe pages. Windows terminal still untested. |
| Exact product, symbol, account and quote identity | PASS | Adapter compares exact exported fields with reviewed proof. Explicit `GOLD_CFD` path requires USD/USD, calculation mode 4 and Gold description; focused identity tests pass. This broker's proof has not been approved. |
| UTC/DST, sessions, gaps, incremental history, cache and freshness | PASS | Focused reference tests cover ambiguity, closure, overlap and stale data. The approved terminal's historical transition and exceptional-session evidence remains incomplete. |
| Analysis, Signal AI, Scanner and truthful unavailable states | BLOCKED | Wiring PASS in an isolated in-process diagnostic on genuine 30 Nov exports (see "30 Nov genuine-history run"): EURUSD M1/M15/H1/H4 and XAUUSD M1/H4 Analysis and Signal AI returned HTTP 200 from `MT5_REFERENCE`, symbol `EURUSD`, basis `BID`; Scanner listed EURUSD `AVAILABLE`, XAUUSD `UNAVAILABLE`; XAUUSD gaps and D1 refused with exact reasons. This used placeholder evidence IDs and an assumed offset, so it is not validated coverage. Genuine acceptance is blocked on broker evidence. |
| API authentication, scoped credentials, rate bounds and health | PASS | Server-only API token, reference health and process-local rate bound implemented; focused tests passed in prior checkpoint. Company HTTPS and secret manager are pending. |
| P4X Windows owner-session implementation | PASS | Authenticated Account panel and API bind owner password, selected account, one live local agent, exact broker book and reviewed policy. Start/pause/resume/end/revoke/emergency stop, host worker selection and separate cutoff lease are implemented. Demo starts paused. A private derived Demo-only build can be prepared after owner approval; it was not activated. 14 focused Python/static tests and web typecheck pass locally. |
| Windows Smart Alerts owner and notification lifecycle implementation | PASS | Authenticated Smart Alerts owner policy and bounded test/alert grants use the existing outbox, pairing and notifier EA. A separately reviewed private build can flip only the mobile gates after owner approval; default gates remain false. The account-bound host receives the ID through private stdin and a one-use file. Quota, deduplication and test-first delivery remain in the shared outbox. Engine and host require the independent cutoff; the EA command expires no later than its five-second lease. Cutoff restart/expiry and Stop/Configure/Recover/Backup/Rollback revoke grants. Fifteen focused Windows notification/session tests and web typecheck pass locally. No capability was prepared or message sent. |
| Windows Smart Alerts native operation and handset delivery | UNVERIFIED | Native Windows ACL, scheduled-task cutoff, terminal notifier, phone pairing, quota and revocation need a Windows runner and separate owner-controlled notification UAT. No live send was attempted. |
| P4X Windows native behavior | UNVERIFIED | Native Windows account isolation, worker and EA response, cutoff expiry, manual stop and restart have not run. No Demo resume or order was attempted. |
| Windows installation and lifecycle implementation | PASS | Installer, private ACL/DPAPI configuration, dedicated MT5 setup, manifest verification, default-off and reviewed-build selection, scheduled tasks, startup ordering, revocation-first stop, recovery, backup and rollback have executable scripts and commands in `P5_WINDOWS_INSTALL.md`. Targeted local checks pass. |
| Windows installation and lifecycle native execution | UNVERIFIED | PowerShell parsing and lifecycle job await a Windows runner; company VPS installation also awaits IT. |
| English website, desktop and EA copy | PASS | Owner accepted current website copy; prior Safari and desktop/EA compilation checks are recorded in `P5_IMPLEMENTATION_STATUS.md`. New Windows controls are English and typechecked; they have not rendered on native Windows. |
| Dupoin H1, public performance, P4 soak and no sends | PASS | H1 remains `UNAVAILABLE`; public Signal Performance remains disabled; soak remains `DEFERRED`; static send gate check prints all capabilities false and review IDs empty. |
| Broker evidence, genuine source switch and local end-to-end | BLOCKED | Market verified open 30 Nov 02:47 UTC; all 12 pages fresh (read age < 60 s). `validate_config.py --live-reference` on the genuine exports refuses every pair with `broker product identity is unverified` (exit 2) because no reviewed evidence ID exists. No public authoritative EGlobalTrade clock, DST or holiday document was found. Validated MT5 coverage: **none**. Source stays `VENDOR`. |
| Exceptional closures and early closes | PASS (implementation) | Session proof now takes an optional, additive per-symbol `closures` list of exact UTC intervals, each with its own evidence ID, ordered, non-overlapping, at most seven days and inside the proof validity. A missing bar is accepted only when one closure covers its whole interval; partial cover, malformed, out-of-window or expired evidence is refused. A calendar-only evidence update keeps the cache and re-checks all retained bars; a clock or product change still requires cache recovery. Existing proofs without `closures` are unchanged (same cache digest after migration). No Thanksgiving notice was available, so live XAUUSD M5–H1 remain refused. |
| Independent macOS and Windows operation (handover criteria) | PASS (macOS, static and targeted) / UNVERIFIED (live) | Mandatory criteria in `P5_WINDOWS_HANDOVER.md`. Confirmed regression fixed: P5 made the stdlib-only macOS scheduler, bridge, agent and account export require the engine package, breaking the documented `PYTHONPATH=.` run and the `scheduler launchd` plist (4 plist tests failed vs main). A Windows-only defect was also fixed: the scheduler opened its state directory as a file, which Windows refuses after every state write. Windows routes, cutoff lease and stop-file stay inert on macOS; the macOS install is loopback-only with its own state, credentials and grants. VPS-offline operation and native Windows separation remain to be observed live. |
| Validator minimum history | PASS | `validate_config.py` reports `PASS` only with at least `--min-bars` bars (default 120); fewer is `UNAVAILABLE: insufficient history`. Regression tests cover 45 and 120 bars. |
| Operator validation tooling on genuine history | PASS (after fix) | Two confirmed defects fixed in this run: `validate_config.py` crashed with a traceback on any adapter refusal instead of reporting `REFUSED`/per-pair `UNAVAILABLE`; the reference cache pruned by time (`latest − 500 × interval`), so every weekend erased pre-weekend M5 history (EURUSD M5 returned 45 of 120 bars). Both have regression tests; 388 cross-asset and 23 launcher tests pass; Ruff passes. |
| Company Windows VPS acceptance and data rights | BLOCKED | IT needs the VPS, dedicated Windows account/terminals, credentials, HTTPS/firewall/secret manager and broker display/redistribution approval. No company deployment performed. |

## Acceptance layers — 30 Nov 2026

| Layer | Status | Basis |
|---|---|---|
| Implementation completeness | PASS | All P5 components implemented; two tooling defects found on genuine history were fixed in this run. |
| Local functional acceptance (macOS) | PASS | Focused suites pass; send gates verified false; Analysis/Signal AI/Scanner wiring exercised on genuine bars in isolation; shared engine/host changes are backward compatible with the macOS installation (same failure set as released main). |
| Genuine validated MT5 coverage | BLOCKED | Zero pairs validated: no broker-reviewed product, clock/DST, session or exceptional-closure evidence. |
| Native Windows acceptance | UNVERIFIED | No Windows runner; GitHub Actions still blocked by billing and was not rerun. |
| Company deployment readiness | BLOCKED | VPS, accounts, HTTPS/secrets and data-display rights outstanding. P4 24 h soak DEFERRED. |

## 30 Nov genuine-history run (read only)

Terminal: isolated `VSignal-Reference-MT5` Wine portable terminal (separate
process from the Dupoin, Markets4you and Demo-Offline operational terminals),
`VSignalReferenceOnly.marker` present, account-bound config login `****707`,
server `EGlobalTrade-Demo`, markets `XAUUSD|XAUUSD`, `EURUSD|EURUSD`. Every
page reported the same login/server and observed offset +3600 s. Monday market
open was observed from the data: newest M1 bar 03:46 server time with a read at
02:47 UTC. No account switch, chart change, Algo Trading change or order.

Broker-served symbol specifications (from the EA export, i.e. the terminal's
Specification data; **not** owner-approved and no data-use rights reviewed):

- EURUSD: `Euro vs US Dollar`, EUR/USD, contract 100000, tick 0.00001, 5 digits,
  calc mode 0 (Forex), BID. Sessions Mon–Thu 00:00–22:59 and 23:10–24:00,
  Fri 00:00–22:57 server time, quotes identical.
- XAUUSD: `Gold vs US Dollar`, **USD/USD**, contract 100, tick 0.001, 3 digits,
  calc mode 4 (MT5 `SYMBOL_CALC_MODE_CFDINDEX`), BID. Sessions Mon 00:01–22:59,
  Tue–Thu 00:00–22:59, Fri 00:00–22:57; quotes Mon from 00:00. The USD/USD and
  mode-4 metadata are a CFD contract, not spot FX, and match the existing reviewed
  `GOLD_CFD` path only once the broker's contract document confirms them.

Raw closed-bar windows (server time, 121 bars each, 2026):

| Pair | M1 | M5 | M15 | M30 | H1 | H4 |
|---|---|---|---|---|---|---|
| EURUSD | 30 Nov 01:46–03:46 | 27 Nov 16:40–30 Nov 03:40 | 26 Nov 20:30–30 Nov 03:30 | 25 Nov 14:00–30 Nov 03:00 | 23 Nov 01:00–30 Nov 02:00 | 30 Oct 20:00–27 Nov 20:00 |
| XAUUSD | 30 Nov 01:46–03:46 | 27 Nov 14:30–30 Nov 03:40 | 26 Nov 15:15–30 Nov 03:30 | 25 Nov 08:00–30 Nov 03:00 | 20 Nov 16:00–30 Nov 02:00 | 30 Oct 20:00–27 Nov 20:00 |

Genuine validation (`validate_config.py --live-reference`, real evidence
template with empty evidence IDs): `REFUSED — broker product identity is
unverified` for all 14 requested pairs including D1. This is the correct result.

Diagnostic only (placeholder IDs `DIAG-*`, **assumed** constant UTC+1 over 60
days, exported sessions copied as if reviewed; never committed, never used to
switch a source): EURUSD M1–H4 120 bars each; XAUUSD M1 and H4 120 bars;
XAUUSD M5/M15/M30/H1 `MT5 history has an unexpected trading-session gap`; D1
`MT5 daily session dates require broker calendar verification` for both. The
XAUUSD gaps are early closes on Thu 26 Nov (from 20:45 server) and Fri 27 Nov
(from 20:50–21:00 server), i.e. US Thanksgiving holiday trading. The weekly
session string cannot prove them. The session proof now accepts reviewed
exceptional closures, but no broker notice was available, so these pairs stay
UNAVAILABLE until the broker's early-close notice is reviewed and entered as
`closures`, or until the gaps leave the validated window and the 500-bar cache
(roughly two trading days for M5, two weeks for M30 and four weeks for H1).
A rerun at 03:05 UTC after the closure fix gave the same results. The EURUSD and
XAUUSD H4 windows also cross the 1 Nov US DST change, where the assumed constant
offset is unproven. In-process Analysis (`/deterministic`) and Signal AI
(explanation endpoint, no LLM key so `DETERMINISTIC_FALLBACK`) returned HTTP
200 for EURUSD M15 (BUY) and H1 (SELL) with provider `MT5_REFERENCE`, source
symbol `EURUSD`, basis `BID`; the cross-asset analysis contract emits no
response ID field. At 02:52 UTC H4 was correctly refused as `CROSS_ASSET_STALE_DATA` (Monday's first H4 bar was still open); after it closed at 03:00 UTC, EURUSD H4 and XAUUSD H4 (SWING) and EURUSD/XAUUSD M1 (SCALPING) also returned HTTP 200 with the same provenance. Scanner H1 listed EURUSD
`AVAILABLE` and XAUUSD `UNAVAILABLE`. Forward tracking was stubbed so no
shadow or research row was written; no running engine or source selection was
changed.

Preserved: default source `VENDOR` (XAUUSD catalog provider `TWELVE_DATA`),
Binance market-data code unchanged since `81df10c`; static send-gate guard
prints every Demo, mobile, host, real-capture and export flag `False` with
empty review IDs; reference and operational terminals separate; Dupoin H1
UNAVAILABLE; public Signal Performance disabled; P4 soak DEFERRED.

## Exact remaining actions

1. Owner or broker supplies, for `EGlobalTrade-Demo`: (a) the XAUUSD and
   EURUSD contract specification documents confirming the fields above,
   including that XAUUSD is a gold CFD with USD/USD and calc mode 4; (b) the
   server-clock UTC offset history with the UTC instant of every DST change
   since at least 30 Oct 2026 (the 1 Nov US change in particular); (c) the
   effective trading/quote schedule and the 26–27 Nov holiday early-close
   notice, entered as UTC `closures` converted with the reviewed clock proof;
   (d) written data-use and website display rights. The owner then
   assigns evidence IDs and reruns `validate_config.py --live-reference` for
   M1–H4. Expect EURUSD M1–H4 and XAUUSD M1/H4 to be the first candidates;
   XAUUSD M5–H1 pass only with a reviewed early-close notice or once the gap
   ages out.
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
