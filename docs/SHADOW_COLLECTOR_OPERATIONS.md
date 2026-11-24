# Shadow collector — operations

Installed by the owner 24 Nov 2026, 19:49 WIB. Job `com.vsignal.shadow-collector`, release
`9867841d3d7d-20261124T124750` (merged SHA `9867841d3d7d3a6700435397cf9f38422c7666a3`).

| Verified 24 Nov | Evidence |
|---|---|
| Registered | loaded in launchd; installed plist identical to the prepared one; 0600 |
| Schedule | 00:30, 06:30, 12:30, 18:30 local, plus login; wake catch-up is launchd's calendar behavior |
| Executed by launchd | 19:49:27 (load) and 19:54:27 (manual trigger after the 5-minute throttle), exit 0 |
| History access from launchd | read Monex-Demo `XAUUSD.m`, newest bar 23 Nov 21:59 UTC, 14.8 market hours behind (limit 36) |
| Status | `NOT_OPEN`, no attention needed, both ledgers empty |
| Overlap | a second pass while locked reports `ALREADY_RUNNING` and changes nothing |
| Recovery (installed code, scratch ledger, control only, counts only) | rerun adds 0; truncation gives `REVISED`; restoring the backup gives `OK` with identical bytes |
| Sandbox (installed profile) | network, process launch, VSignal config, isolated terminal and outside writes denied. Names in the default terminal's `MQL5/Files` can be listed; contents cannot be read |

Not yet observed: a calendar-triggered run (first 25 Nov 00:30), wake or login after a real sleep or
restart, and a real forward append.

## Timeline
- Window opens 25 Nov 00:00 UTC (07:00 WIB). Runs at 00:30 and 06:30 WIB still say `NOT_OPEN`.
- Bars wait 24 h, so the earliest first record is the 26 Nov 12:30 WIB run, if the terminal has written
  25 Nov by then. An `OK` with nothing appended before that is normal.

## Daily use
Status: `python3.13 launcher/macos/shadow_collector.py status`. Report (from `services/engine`):
`python -m research.shadow.run --report` (observations only; the verdict comes once, by the frozen rule).

| Path | Content |
|---|---|
| `~/VSignal-data/shadow/status.json` | last state, data age, ledger heads, resources |
| `~/VSignal-data/shadow/*.ndjson`, `*.verdict.json` | ledgers, sealed verdicts |
| `~/VSignal-data/shadow/backups/<UTC>/` | verified copies (last 30 changes); none until the first record |
| `~/VSignal-data/shadow/collector.log` | one line per pass |
| `~/Library/Application Support/VSignal/backup-pre-9867841-*`, `backup-pre-f8a75d0-*` | runtime state backups |

## Recovery
| State | Do |
|---|---|
| `STALE_DATA`, `SOURCE_MISSING` | open the **default** MetaTrader 5, connected to Monex-Demo. It writes a finished day at sync or exit; if it stays stale while connected, reconnect it. Nothing else |
| `SOURCE_UNSTABLE` | nothing; the next run retries |
| `DATA_GAP_HOLD` | keep the terminal connected; resolves when filled, or after 7 days |
| `SOURCE_MISMATCH` | check which account and symbol the terminal holds; do not edit files |
| `REVISED` | stop; copy `~/VSignal-data/shadow` elsewhere; compare with the newest backup; restore only a lost or cut file; if bars changed, the owner decides |
| `ERROR` | read `detail`; a digest error means code differs from the frozen definition |

Remove: `shadow_collector.py uninstall` (ledgers stay). Backups are on the same disk: copy the folder to
another disk from time to time. Never edit a ledger, candidate file or status.
