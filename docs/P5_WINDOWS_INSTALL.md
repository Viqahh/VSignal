# Victory AI P5: Windows installation and recovery

This runbook executes the package in `launcher/windows/vsignal.ps1`. It is for a
dedicated Windows x64 host and an interactive Windows account reserved for
Victory AI. The script has not yet run on the company host. Keep this PR draft;
do not deploy it before owner approval and native Windows validation.

## Host preparation

IT supplies Python 3.12 x64 (`py -3.12`), Git, PowerShell 5.1 or later, an NTFS
volume, a managed HTTPS reverse proxy, firewall rules and backup storage. Run
all commands below as the **same dedicated Windows account** that will own the
Scheduled Tasks and the two portable MT5 terminals. Do not run them in an
existing trading account or terminal. The account must remain logged in for
MT5; the tasks use an interactive logon token. Only the managed proxy may reach
the engine's loopback port 8018. Keep MT5, state files and credentials private.

In an elevated PowerShell window for that account:

```powershell
git clone https://github.com/Viqahh/VSignal.git C:\VictoryAI-Source
cd C:\VictoryAI-Source
git switch main
git pull --ff-only
& .\launcher\windows\vsignal.ps1 -Action Install -Root C:\VictoryAI -Repo C:\VictoryAI-Source
Copy-Item .\launcher\windows\settings.example.json C:\VictoryAI\settings.review.json
notepad C:\VictoryAI\settings.review.json
& .\launcher\windows\vsignal.ps1 -Action Configure -Root C:\VictoryAI -Settings C:\VictoryAI\settings.review.json
& .\launcher\windows\vsignal.ps1 -Action Start -Root C:\VictoryAI
& .\launcher\windows\vsignal.ps1 -Action Status -Root C:\VictoryAI
```

`Configure` validates the JSON and prompts for a random service API token of at
least 32 characters. It stores the token with Windows DPAPI for this account;
the token must also be installed in the server-side web BFF secret manager as
`VSIGNAL_SERVICE_API_TOKEN`. Never place it in JSON, a browser variable, Git or
a command line. A separately enrolled account-bound agent token is prompted
for only if `agent.enabled` is explicitly `true`. The example keeps the agent
off and the cross-asset source on `VENDOR`.

The installer archives the clean Git commit to a versioned release, creates a
private state tree with an explicit owner/SYSTEM/Administrators NTFS ACL,
installs exact Python pins, runs `pip check`, verifies all static send gates,
then switches `current.txt`. It never copies an MT5 account, starts a terminal,
enables a send gate or changes a source selection. Startup registers separate
interactive Scheduled Tasks for the engine and, if approved and configured,
the read-only agent. `/health` on loopback must answer before the agent starts.

## Read-only terminal and source configuration

Prepare a **new portable** MT5 reference terminal with its own directory,
Windows user profile and broker login. The owner or IT enters credentials in
MT5, not a script. Keep Algo Trading off. Copy the manifest-verified
`mt5/VSignalReference.ex5` to that terminal's `MQL5/Experts`, and create its
`MQL5/Files/VSignalReference.txt` with `schema=1`, exact `login`, exact `server`
and approved `market=CANONICAL|BROKER_SYMBOL` lines. Add
`VSignalReferenceOnly.marker` only after confirming this terminal is separate
and contains no trading EA or existing worker. Attach the read-only EA to one
chart. The exporter cannot place orders or send notifications.

Edit `C:\VictoryAI\settings.review.json` with exact reference terminal and
`MQL5/Files` paths, a cache path
`C:\VictoryAI\state\reference-cache.sqlite3`, account/server and canonical
symbol map. Add reviewed `VSIGNAL_MT5_REFERENCE_PRODUCT_PROOF`,
`VSIGNAL_MT5_REFERENCE_CLOCK_PROOF` and
`VSIGNAL_MT5_REFERENCE_SESSION_PROOF` JSON objects matching the adapter's
contract in `.env.example`. Each proof needs an evidence ID and reviewed
validity/transition bounds. Do not copy another broker's proof. Gold or index
CFDs require their true product identity; a broker's symbol spelling alone
does not establish canonical equivalence. The broker lists XAUUSD as a
commodity, and the Demo terminal reports leveraged CFD calculation mode 4
with USD/USD currency metadata. A reviewed `GOLD_CFD` proof can now match those
exact exported fields. Historical UTC/DST and session evidence still has to
pass before a source switch. D1 remains unavailable pending the broker daily
calendar.

Before switching from `VENDOR`, stop the workers and validate each intended
market/timeframe with actual fresh exports. Keep the existing service token;
`Configure` retains it unless `-RotateSecrets` is explicitly supplied:

```powershell
$commit = (Get-Content C:\VictoryAI\current.txt -Raw).Trim()
$release = Join-Path C:\VictoryAI\releases $commit
$env:PYTHONPATH = "$release\services\engine;$release"
& "$release\.venv\Scripts\python.exe" "$release\launcher\windows\validate_config.py" C:\VictoryAI\settings.review.json --live-reference --market EURUSD --timeframe M15
& C:\VictoryAI-Source\launcher\windows\vsignal.ps1 -Action Stop -Root C:\VictoryAI
& C:\VictoryAI-Source\launcher\windows\vsignal.ps1 -Action Configure -Root C:\VictoryAI -Settings C:\VictoryAI\settings.review.json
& C:\VictoryAI-Source\launcher\windows\vsignal.ps1 -Action Start -Root C:\VictoryAI
```

The validator prints `PASS` with bar count or `UNAVAILABLE` with the refusal;
it exits 3 if a requested market/timeframe fails. It cannot authorize a source
switch by itself. `Configure` probes actual M15 history for every mapped market
before accepting `MT5_REFERENCE`; a failed map keeps the installed settings.
Other timeframes remain request-time gated. Review
broker data rights and the managed website display rights before use. On a
weekend or exceptional early close, wait for broker evidence or market reopen;
do not invent a live candle or mark an unexplained gap scheduled.

For a separate P4X observation host, use a separate portable terminal and
`VSignalHostOnly.marker`. Set `agent.enabled=true` only with the exact account
binding, server, symbol, state path, terminal files path, bounds and backend in
the JSON, then configure the account-bound agent token. The script does not
pass `--demo-bridge`; all order and mobile send constants remain off. No active
trading terminal may be reused.

## Shutdown, backup, recovery and rollback

```powershell
& C:\VictoryAI-Source\launcher\windows\vsignal.ps1 -Action Stop -Root C:\VictoryAI
& C:\VictoryAI-Source\launcher\windows\vsignal.ps1 -Action Backup -Root C:\VictoryAI
& C:\VictoryAI-Source\launcher\windows\vsignal.ps1 -Action Recover -Root C:\VictoryAI
& C:\VictoryAI-Source\launcher\windows\vsignal.ps1 -Action Start -Root C:\VictoryAI
```

`Stop` first verifies the agent's lock PID against its durable state and asks it
to stop between ticks; an ambiguous holder or a stop that does not complete in
90 seconds is refused for manual inspection. It then requests a PID-bound
graceful engine shutdown and waits up to 90 seconds.
`Backup` requires stopped tasks, includes state, approvals, database, reference
cache and DPAPI-wrapped secrets, and writes a SHA-256 sidecar under the private
backup tree. `Recover` requires stopped tasks, clears a scheduler crash-loop
halt only with the existing explicit `--confirm` gate, and checks the platform
SQLite database in read-only mode; a missing database is refused instead of
created. It does not start workers.

Before an upgrade, stop and back up the current release, then pull `main` and
run `Install` again. If the new release fails, use the backup path printed by
`Backup`:

```powershell
& C:\VictoryAI-Source\launcher\windows\vsignal.ps1 -Action Stop -Root C:\VictoryAI
& C:\VictoryAI-Source\launcher\windows\vsignal.ps1 -Action Rollback -Root C:\VictoryAI -Backup C:\VictoryAI\backups\state-YYYYMMDD-HHMMSS.zip
& C:\VictoryAI-Source\launcher\windows\vsignal.ps1 -Action Status -Root C:\VictoryAI
& C:\VictoryAI-Source\launcher\windows\vsignal.ps1 -Action Start -Root C:\VictoryAI
```

Rollback verifies the backup hash and prior release ID, validates restored
settings and send gates, moves the failed state aside, restores the prior state
with a private ACL, switches the release pointer and leaves workers stopped.
Verify the restored account binding, source, `/health`, reference-health,
Analysis, Signal AI and Scanner before accepting the rollback. Keep the failed
state for investigation; do not merge broker account directories.

## Acceptance record

Record the installed commit, Windows version, Python version, MT5 build,
terminal/account/server identities (mask the login), product and UTC/DST/session
evidence IDs, successful start/stop/recovery/backup/rollback output, the
backup hash, HTTPS probe, and each supported market/timeframe's result. Run the
manual `P5 Windows runtime checks` GitHub workflow **only after** GitHub
Actions billing is restored. The local macOS tests and a PowerShell parser job
do not substitute for native Windows execution on the company host. Public
Signal Performance stays disabled, Dupoin H1 stays UNAVAILABLE, and the P4
24-hour soak starts only after Windows acceptance.
