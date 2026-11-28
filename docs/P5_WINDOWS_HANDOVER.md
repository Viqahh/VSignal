# P5 Windows VPS handover — preparation only

P5 cannot yet be installed as a complete Windows release. This page names the
inputs and acceptance evidence needed for the single P5 PR. Do not deploy this
branch or turn on order or notification sending.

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

1. Port the existing host, launcher, platform workspace and file protections
   to Windows. Preserve single-instance ownership, account isolation, the
   independent cutoff, kill switches and the default-off send gates. Install
   the signed EA binaries in an isolated terminal only through the existing
   idle/flat upgrade gate. The present macOS launcher and POSIX-only file APIs
   are not a Windows service.
2. Add pinned Windows dependency installation, configuration validation,
   startup/shutdown and recovery scripts, log rotation, health checks, backups
   and rollback. Prove a restored backup and safe stopped state before rollout.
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
macOS/Wine Demo terminal exported raw XAUUSD and EURUSD intraday history, but broker
UTC/DST and exceptional-session proof has not yet validated it through the
adapter. The gold product also fails canonical currency identity. No Windows
host acceptance has been performed.
