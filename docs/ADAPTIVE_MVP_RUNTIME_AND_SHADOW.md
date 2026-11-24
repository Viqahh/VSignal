# Adaptive MVP — runtime integration and shadow collector

## Runtime (24 Nov 2026)
- Phase 4B-2 UAT closed before the switch: session ended by deadline 09:15:50 UTC, `in_flight_or_open` empty,
  two intents CLOSED with receipts, no grant or EA session file, book flat, monitoring OFF. All 30 evidence
  hashes verified. A leftover read-only reporting agent (refused by the backend with 403) was stopped.
- Runtime `f8a75d05d30db9dc773597c1a8d1f84f421869aa` through `refresh_runtime.py`; previous Demo-capable
  release `f9812b4d…` kept for rollback. `VSignal.app` unchanged (identical to source).
- The new runtime is the **default build**: engine and host send constants are False. The earlier one was
  Demo-capable; rolling back would bring those constants back, so roll back only with owner approval.
- Private verified backup `backup-pre-f8a75d0-*` (78 files, SHA256SUMS): state, config, policy, app, evidence.
- Migration rehearsed on copies, then checked live against the backup: every table row identical, one added
  column (`exec_orders.profile`), integrity ok; config, owner policy, templates, session logs, agent token
  identical. The previous build reads a migrated ledger.
- After start: kill ON, mode DISABLED, auto entry off, no session, agent off, `/gold` 200, health ok.

## Functional acceptance
| Where | Result |
|---|---|
| Installed release against a copy of the owner's state (port 8098, deleted after) | legacy row intact; arming Demo 403; enabling with kill ON 409; 54 profile x lot x unit x re-entry combinations with every legacy and M15/H1 value saved, read back and kept over an engine restart; limits, lots, refusal reasons and kill switch as expected; owner's row restored |
| Real browser, real engine, isolated synthetic deployment | 10/10 journeys, including every control surviving a refresh |
| Defect found and fixed here | per-timeframe performance added SIMULATED and MT5_DEMO together; now per class, with no combined net or win rate. **Not in the installed runtime until this PR is merged and refreshed** |

The signed-in page on port 3017 was not exercised: that needs the owner's password.

## Shadow collector — prepared in source, NOT installed
`research/shadow/collect.py` is one idempotent pass; `launcher/macos/shadow_collector.py` builds an isolated
release and writes a launchd job. Frozen candidates, rules and code digests are unchanged and checked on
every pass.

**Proposed schedule:** 00:30, 06:30, 12:30, 18:30 local, plus login; a run missed in sleep fires on wake.
Low CPU/IO priority, no restart loop.
**Measured (sandboxed rehearsal on real bars):** under 0.2 s CPU, about 140 MB peak for a pass, 47 MB on disk
for the release, about 52 KB of ledger per candidate per four trading days (roughly 3 MB a month each before
backups; 30 backups kept, only when something changed).

| Property | How |
|---|---|
| Cannot trade | imports only numpy and the research code (tested); macOS sandbox denies network, process launch, reads of VSignal state, Keychains and EA files, and all writes outside `~/VSignal-data/shadow` (tested) |
| No fabrication | bars younger than 24 h are not judged; stale (>36 market hours), missing or changing sources append nothing new; an unexplained hole holds 7 days, then counts as missing |
| Integrity | hash chain, row pins between passes, sealed verdicts, torn-line removal; revised bars stop the collector |
| Recovery | any number of missed passes gives the same records; lock prevents overlap |
| Privacy | 0700/0600, read-only verified backups |
| Status | `~/VSignal-data/shadow/status.json`; `needs_attention` is true for stale, missing, gap, revised or error |

Limits: the terminal writes history per completed server day and only while it runs and is connected; if it
stays off, status turns `STALE_DATA`. Backups are on the same disk. Launchd access to the terminal's folder
is unverified until installation.

## Owner steps
1. Review and merge this PR.
2. `python3.13 launcher/macos/refresh_runtime.py <merged SHA>` (performance fix).
3. `python3.13 launcher/macos/shadow_collector.py prepare <merged SHA>` then `run-once`, then `status`.
4. Approve the schedule, then `python3.13 launcher/macos/shadow_collector.py install` in Terminal.
   Missing the first days loses nothing while the terminal keeps its history.
5. Keep MetaTrader (default terminal, XAUUSD.m) running. Weekly: `status`.
6. Separate: detach the send-capable EA from the isolated terminal and decide on the owner policy
   (valid to 1 Dec 2026). Neither was touched; without a session grant nothing is sent.

Remove: `shadow_collector.py uninstall` (ledgers stay).
