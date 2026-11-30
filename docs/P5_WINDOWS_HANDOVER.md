# P5 Windows VPS handover — company inputs

The executable installation, configuration, startup, shutdown, recovery,
backup and rollback commands are in [the Windows runbook](P5_WINDOWS_INSTALL.md).
This page records the company inputs and acceptance evidence. Native Windows
execution is still pending; do not deploy this branch or turn on order or
notification sending.

## Company inputs

- A dedicated Windows x64 VPS with Python 3.12, Git, a managed HTTPS endpoint,
  firewall policy, backups and an interactive Windows account for MT5. IT owns
  the host, certificates, credential vault, account ACLs and recovery policy.
- A separate portable MT5 terminal for reference data, with its own directory
  and broker login. It must not reuse or alter an existing EA or trading
  terminal. Confirm the broker permits the intended internal use and website
  display of its market data.
- The exact broker server and account login, a list of approved symbol names,
  instrument descriptions, base/profit currencies, contract types, chart price
  basis, supported timeframes, history depth, UTC offset and DST changes. Cash
  indices, CFDs, futures and continuation contracts require separate identities.
- The intended web deployment's server-side engine URL and a shared random
  service token of at least 32 UTF-8 bytes. Keep both endpoints behind HTTPS;
  do not expose MT5, its data files, the engine database or credentials to the
  public internet. The token belongs in a secret manager, never a browser
  variable, `.env.example`, Git or a build log.

## Current read-only configuration contract

`VSIGNAL_CROSS_ASSET_SOURCE=MT5_REFERENCE` selects the new adapter. It requires
`VSIGNAL_MT5_REFERENCE_TERMINAL` (absolute `terminal64.exe` path),
`VSIGNAL_MT5_REFERENCE_FILES` (that terminal's `MQL5/Files` path),
`VSIGNAL_MT5_REFERENCE_SERVER`, `VSIGNAL_MT5_REFERENCE_LOGIN`, and
`VSIGNAL_MT5_REFERENCE_SYMBOLS` (JSON canonical ID to exact broker name).
`VSIGNAL_MT5_REFERENCE_PRODUCT_PROOF` must include a reviewed exact product
specification for every mapped instrument. The engine compares each export's
description, currencies, contract size, tick size, digits, calculation mode and
Bid/Last basis with that proof. Product kind must match the canonical market,
so a cash-index CFD cannot silently stand in for a cash index.
`VSIGNAL_MT5_REFERENCE_CLOCK_PROOF` records reviewed UTC transition instants,
offsets and evidence IDs back through the earliest requested bar. The current
terminal clock must agree with it, and a broker-local time with two possible
UTC meanings is refused. `VSIGNAL_MT5_REFERENCE_SESSION_PROOF` records each
symbol's reviewed weekly trading and quote session strings, validity window
and evidence ID. Both must match the EA's export; only missing bars wholly
outside both sessions and inside the evidence window can be accepted. Holiday gaps and changed schedules
remain unavailable until independently evidenced.
Place `VSignalReferenceOnly.marker` in that terminal's `MQL5/Files` directory only after IT has
verified it is dedicated to reference data. The engine and web BFF use the same
`VSIGNAL_SERVICE_API_TOKEN`; the web BFF uses `VSIGNAL_ENGINE_BASE_URL`.
In the same `MQL5/Files` directory, the read-only EA reads an operator-owned
`VSignalReference.txt` with `schema=1`, `login=<expected account>`,
`server=<exact broker server>`, and one `market=<canonical ID>|<exact broker
symbol>` line per approved market. The `VSignalReferenceOnly.marker` file is
required by both the EA and engine. Attach the compiled `VSigReference.mq5`
only to one chart in that dedicated terminal. It selects symbols and reads
closed bars through MT5 APIs without opening additional charts or invoking a
send API. Do not install it in a trading terminal or use a broker account for
local UAT without the owner's specific approval.
Example placeholders are in [the engine environment template](../.env.example)
and [the web environment template](../apps/web/.env.example). These files are
documentation; neither loads itself into a process. The source defaults to
`VENDOR` and must be changed deliberately. All send flags remain off.

## Release gates for the same PR

1. Verify the Windows host/workspace file port and all default-off send gates
   on a native Windows runner and the company host. The package does not
   authorize execution or replace the native Demo-session cutoff workflow.
   Install EA binaries in isolated terminals only through the existing
   idle/flat upgrade gate.
2. Execute the pinned Windows dependency installation, configuration
   validation, startup/shutdown, recovery, log rotation, health, backup and
   rollback script in the runbook. Prove a restored backup and safe stopped
   state before rollout.
   Document whether the chosen MT5 build requires an interactive user session;
   an unattended service must not assume a GUI terminal is available.
3. Export broker trading sessions and UTC/DST evidence, then verify closure
   versus history gaps, D1 session dates and every approved symbol/timeframe.
   Add bounded incremental synchronization and overlap checks. Any unknown gap,
   stale series or failed provider request must remain unavailable.
4. Run local permitted broker-data checks, targeted regressions, web typecheck
   and build, then Windows static checks. On the company VPS, verify start,
   account and terminal identity, catalog coverage, Analysis, Signal AI,
   Scanner, outage behavior, restart and rollback. Record actual outcomes and
   timestamps without committing private broker data.
5. After owner approval for deployment, IT can connect the managed HTTPS engine
   endpoint to Vercel using the server-only URL and token. Production domain,
   firewall and Vercel changes are separate owner-authorized actions. The P4
   24-hour soak starts only after the Windows deployment is accepted.

No market/timeframe is claimed live by this document. A dedicated local
macOS/Wine Demo terminal exported raw XAUUSD and EURUSD intraday history, but
broker UTC/DST and exceptional-session proof has not yet validated it through
the adapter. The reviewed gold CFD identity path resolves the overly strict
currency rule without approving this account's product proof. No Windows host
acceptance has been performed.

## Mandatory handover acceptance: independent macOS and Windows operation

The owner's personal macOS installation and the company Windows VPS are two
separate deployments of the same source. Handover is accepted only when every
criterion below holds; IT and the owner each sign off on their own side.

| # | Criterion | How it is guaranteed and checked |
|---|---|---|
| 1 | macOS runs with the VPS offline, restarted, upgraded or transferred | The macOS launcher binds engine and web to `127.0.0.1`, has no company URL, token or VPS dependency; IT verifies by stopping the VPS while the owner's Gold Monitor keeps observing. |
| 2 | Windows logic is inert on macOS | Windows owner-session and Smart Alerts routes return 404 unless `os.name == "nt"` **and** `VSIGNAL_WINDOWS_SESSIONS=true`; the cutoff lease is consulted only when `VSIGNAL_WINDOWS_CUTOFF_HEARTBEAT` is set, which the macOS launcher never sets; the scheduler's Windows stop-file and `msvcrt` locks run only on Windows. |
| 3 | Shared file access and host startup are unchanged on macOS | `host_fs` POSIX branches equal the accepted calls (`O_NOFOLLOW`, owner uid, mode `0600`, `fchmod`, `flock`). The scheduler, bridge, agent and account export again import with the repository root alone, as the Gold Monitor docs and the `scheduler launchd` plist run them; only Windows loads the engine's `host_fs` through `mt5/host_files.py`. The scheduler's directory fsync uses the accepted POSIX call and is skipped on Windows. |
| 4 | Separate databases and runtime storage | macOS: `~/Library/Application Support/VSignal/state` (`platform.db`, `workspaces`, agent and cache state). Windows: `C:\VictoryAI\state` from its own `settings.json` under a private ACL. Never copy, sync, share or restore one side's state, cache or backup into the other. |
| 5 | Separate credentials, account bindings and tokens | Each side has its own platform users and passwords, own MT5 terminals and logins, own account binding, agent credential and (Windows only) `VSIGNAL_SERVICE_API_TOKEN`. The macOS config sets no service token, Windows variable or MT5 reference variable. A token, binding or password is never reused across sides. |
| 6 | Separate execution and notification grants | Demo session grants, Smart Alerts grants, pairing, quotas and cutoff leases are written per workspace on each host and bound to that host's account; revoking or expiring one side never touches the other. Both default builds keep every send gate `False`. |
| 7 | Separate configuration and release lineage | macOS refreshes through its own idle/flat-gated runtime release; Windows installs, upgrades and rolls back through `vsignal.ps1` releases. Upgrading, restarting or rolling back one side requires no action on the other. |
| 8 | Ownership boundary | The owner alone operates the macOS installation, its terminals and accounts. IT operates the company VPS, its Windows account, terminals, HTTPS, firewall and secrets. Neither side changes the other's runtime, terminals, accounts or settings without that owner's explicit approval. Transferring the VPS transfers only Windows-side credentials and state. |

Verification on 30 Nov 2026 (macOS source inspection and targeted tests, no
installed runtime, terminal or account touched): criteria 2–5 PASS. Host
suites 469 passed (scheduler, bridge, agent, multi-broker, macOS launcher,
Windows launcher). Engine platform and Gold Monitor suites: 1002 passed; the
11 failures are identical, test for test, on released `main` `81df10c` (stale
Indonesian-copy assertions after the accepted English standardization), so
they are not P5 regressions. Criteria 1, 6 and 7 need the live VPS-offline
check and native Windows execution and are not claimed as passed.
