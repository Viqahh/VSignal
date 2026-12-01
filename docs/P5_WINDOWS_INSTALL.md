# Victory AI P5: Windows installation and recovery

> **Status (1 Dec 2026):** released — PR #116 merged to `main` as `7c803f3` and deployed
> 30 Nov 2026. References below to a draft PR or an unmerged candidate are the
> pre-merge record. Native Windows acceptance, broker certification, live UAT and the
> 24 h soak remain pending (P7).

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
interactive Scheduled Tasks for the engine, and when configured, the account
host and independent cutoff. `/health` and the cutoff lease must answer before
the agent starts. `Stop` revokes session grants and disables logon tasks; another
`Start` is explicit. A cutoff task restart revokes the old session before it
renews the lease.

### Provider secrets and the History database

The VPS engine serves Analysis, Signal AI, Scanner, AI Explanation, Chart Review
and History only with its own provider credentials, signing key and PostgreSQL
database. These are company credentials: never copy the owner's Mac values, the
production Neon URL or any Vercel secret.

```powershell
& .\launcher\windows\vsignal.ps1 -Action Stop -Root C:\VictoryAI
& .\launcher\windows\vsignal.ps1 -Action Configure -Root C:\VictoryAI -Settings C:\VictoryAI\settings.review.json -ProviderSecrets
& .\launcher\windows\vsignal.ps1 -Action MigrateHistory -Root C:\VictoryAI -Database db.company.example:5432/victory_history
& .\launcher\windows\vsignal.ps1 -Action Start -Root C:\VictoryAI
& .\launcher\windows\vsignal.ps1 -Action Status -Root C:\VictoryAI
```

- **Secrets.** `-ProviderSecrets` prompts with hidden input for each secret, in order:
  `TWELVE_DATA_API_KEY`, `FMP_API_KEY`, `ALPHA_VANTAGE_API_KEY`, `MASSIVE_API_KEY`,
  the four `CTRADER_*` values, `GEMINI_API_KEY`, `OPENAI_API_KEY`,
  `VSIGNAL_HISTORY_SIGNING_KEY` and `DATABASE_URL`.
  - **Enter** keeps the current value; a single **`-`** removes it.
  - Each value is checked on stdin and stored as `state\provider-<NAME>.dpapi`
    (owner ACL; DPAPI for this Windows account). `-RotateSecrets` prompts again.
  - A secret in `settings.json` is refused.
  - Loading fails closed: every managed name is first cleared from the process
    environment, so a machine or user variable never stands in for a missing or
    removed DPAPI secret. `RunEngine` then loads the DPAPI values for the engine
    process only; the agent and cutoff tasks start with all of them cleared.
  - The engine and `MigrateHistory` also remove every inherited `PG*` variable
    (`PGHOSTADDR`, `PGSERVICE`, `PGSSLMODE`, `PGPASSFILE`, …), so only the
    validated URL decides the destination and TLS. Both refuse to start if a
    `.env` file sits in the release folder. Delete any such file; secrets come
    from DPAPI only.
  - `Status` and `Configure` list the secret **names** present, never values.
- **Signing key.** At least 32 bytes, generated on the VPS (`openssl rand -hex 32`
  or 32 random bytes as hex). Unique to this deployment.
- **History database.** A company PostgreSQL database, role and password
  dedicated to Victory AI. Use `postgresql://user:password@host:5432/db?sslmode=require`
  (or `verify-full`).
  - The URL is parsed strictly. The only parameters allowed are `sslmode`,
    `channel_binding`, `connect_timeout` and `application_name`, each at most once.
  - Anything that could redirect the connection or weaken TLS is refused: `host`,
    `hostaddr`, `port`, `dbname`, `user`, `options`, `service`, `sslrootcert`,
    several hosts, or a socket path.
  - A remote host needs `sslmode=require` or `verify-full`. Only loopback may omit
    it or use `disable`/`prefer`.
  - Errors never include the URL or its credentials.
  - `MigrateHistory` needs the tasks stopped and
    `-Database host:port/database`. It refuses unless the stored URL points
    exactly there.
  - It applies **this release's** migration chain with `lock_timeout=5s` and
    `statement_timeout=60s`, then checks that the final revision equals the
    release head (`0007_history_analysis_v3_type`).
  - It prints one JSON line: `MIGRATED` with before/after/head, `REFUSED`, or
    `FAILED` with a redacted reason; it exits non-zero unless migrated.
  - Back up the database first, and re-run `MigrateHistory` after every `Install`
    that adds a migration.
  - Rollback limits are in [IT_HANDOVER §12b](IT_HANDOVER.md#12b-history-database-migrations--production-run-owner-approval-required).
- **Non-secret choices** belong in `settings.json` and are allow-listed:
  - `AI_PROVIDER`: `GEMINI` (default) or `OPENAI`.
  - `BINANCE_BASE_URL`: `https://api.binance.com` (default) or
    `https://data-api.binance.vision`.
- **Defaults are unchanged:** `VSIGNAL_CROSS_ASSET_SOURCE` stays `VENDOR`, and
  `MT5_REFERENCE` keeps its certification gates. No secret enables an execution
  or notification gate.

## Dedicated MT5 installation and owner sessions

Use the broker's interactive installer to install MT5 twice into new writable
directories outside `Program Files`, for example
`C:\VictoryAI\terminals\Reference` and `C:\VictoryAI\terminals\P4XHost`.
Never copy a signed-in terminal or reuse an active trading profile. Launch
each `terminal64.exe /portable` once, close it, and confirm its own
`MQL5\Files` and `MQL5\Experts` exist. [MetaTrader's portable-mode
instructions](https://www.metatrader5.com/en/terminal/help/start_advanced/start)
describe this data layout and the `/portable` switch.

After `Install`, prepare both stopped terminals with the manifest-verifying
script. Substitute the broker's exact login, server, symbol, observed UTC
offset and reviewed commission. Keep the generated account binding private.

```powershell
$commit = (Get-Content C:\VictoryAI\current.txt -Raw).Trim()
$release = Join-Path C:\VictoryAI\releases $commit
$binding = [guid]::NewGuid().ToString('N')
& "$release\launcher\windows\terminal_setup.ps1" -Role Reference -Release $release -Terminal C:\VictoryAI\terminals\Reference -Login 123456 -Server Broker-Demo -Market 'EURUSD|EURUSD.a','XAUUSD|XAUUSD.a'
& "$release\launcher\windows\terminal_setup.ps1" -Role Host -Release $release -Terminal C:\VictoryAI\terminals\P4XHost -Login 123456 -Server Broker-Demo -Binding $binding -Symbol XAUUSD.a -UtcOffsetSeconds 3600 -CommissionPerLot '0.00'
```

Open each terminal with `Start-Process -FilePath
C:\VictoryAI\terminals\Reference\terminal64.exe -ArgumentList '/portable'`
(use the P4XHost path for the second). The owner or IT signs into the exact
approved Demo accounts in MT5; no password enters a script. Attach
`VSignalReference` to one reference chart and `VSignal` to one P4XHost chart.
Keep Algo Trading off during installation. Confirm fresh reference pages and
`VSignalDemoState.json` appear in the respective Files folders. The setup
script refuses existing Victory AI state, verifies release binaries and
protects terminal ACLs. Broker credentials and sessions remain separate.

In `settings.review.json`, set `agent.enabled=true`,
`VSIGNAL_WINDOWS_SESSIONS=true`, and `agent.mt5_files` to the host Files folder.
Set `VSIGNAL_MT5_DEMO_BINDING` to `$binding` plus the exact
`VSIGNAL_MT5_DEMO_LOGIN`, `VSIGNAL_MT5_DEMO_SERVER` and
`VSIGNAL_MT5_DEMO_SYMBOL`. Copy
`launcher/windows/broker-policy.example.json` into
`C:\VictoryAI\state\broker-policy.json`; fill the reviewed broker facts,
rights, quote and UTC/DST evidence IDs, spread bound and a future UTC
`template_valid_until_utc`. Set `VSIGNAL_WINDOWS_POLICY_TEMPLATE` to this
absolute path and `VSIGNAL_WINDOWS_NTP_SERVER` to the approved NTP host.
`Configure` rejects an invalid template. In the authenticated Account page,
add or select the corresponding broker account, enroll exactly one host agent,
and supply its account-bound token at `Configure`. The Windows owner session
panel requires the owner's password for Demo limits, session start and resume.
Demo starts paused with emergency stop engaged. The default release keeps all
send capabilities off, so Demo resume refuses. Pause, End, Emergency Stop and
independent expiry revoke grants without closing broker positions.

Only after separate owner approval for actual Demo sending **and native cutoff
acceptance**, use the owner policy's exact `review_id` from the Account page to
derive a private Demo-only runtime. This is an operational step, not a code
edit; do not run it for P5 development or read-only acceptance:

```powershell
& C:\VictoryAI-Source\launcher\windows\vsignal.ps1 -Action Stop -Root C:\VictoryAI
& C:\VictoryAI-Source\launcher\windows\vsignal.ps1 -Action PrepareAuthorizedDemo -Root C:\VictoryAI -ReviewId OWNER-YYYYMMDDTHHMMSSZ-REVIEWHEX
& C:\VictoryAI-Source\launcher\windows\vsignal.ps1 -Action Start -Root C:\VictoryAI
```

`PrepareAuthorizedDemo` requires a current owner policy for this exact host,
account binding, login, server and symbol, plus stopped tasks and no session.
It copies only the app and MT5 modules into private state, flips the two Demo
gates there, and verifies every file against the default release. Mobile gates
stay off unless the separate notification review below is also prepared; UAT
send gates stay off. Startup rechecks both policies and the build digest; it
does not arm execution. The owner then uses the website to start a short Demo
session paused and explicitly resume after the broker book reconciles. `Stop`
revokes grants and deletes the derived build. A missing policy, expired grant,
lost cutoff lease or missing EA session still refuses a send independently.

## Separately reviewed Smart Alerts on Windows

The installed default release keeps `MOBILE_SEND_AUTHORIZED` and
`HOST_MOBILE_SEND_AUTHORIZED` false and `notifier=0`. Website alert recording
and MetaQuotes ID pairing remain available without sending. Notification
capability requires its **own** owner password, review ID and derived build;
Demo authorization is neither required nor implied. The host may serve a
read-only monitoring session with bounded alerts while execution remains off.

After the account-bound host and terminal book are reporting, the owner selects
the correct account on the authenticated website, saves its MetaQuotes ID in
Smart Alerts, and selects **Authorize capability review**. The page shows the
one-day `MOBILE-...` review ID. IT records the owner decision and verifies the
account, host binding and terminal identity. Only after separate owner approval
and native Windows cutoff acceptance, prepare the notification-capable build:

```powershell
& C:\VictoryAI-Source\launcher\windows\vsignal.ps1 -Action Stop -Root C:\VictoryAI
& C:\VictoryAI-Source\launcher\windows\vsignal.ps1 -Action PrepareAuthorizedMobile -Root C:\VictoryAI -ReviewId MOBILE-YYYYMMDDTHHMMSSZ-REVIEWHEX
& C:\VictoryAI-Source\launcher\windows\vsignal.ps1 -Action Start -Root C:\VictoryAI
```

This step prepares two reviewed static notification gates in a private
manifest-checked copy. It creates **no** notification grant, queues no message
and starts no worker. A Demo-capable build, if separately reviewed for the same
account, may be combined; neither review substitutes for the other. For P5
development and read-only broker-data UAT, **do not run this procedure**.

For a later authorized notification UAT, the owner starts a Windows **read-only
monitoring** session on the Account page, then uses Smart Alerts to choose one
test grant (at most 30 minutes and one message) or named alert kinds, a quota
of 1–50 and a window of at most 24 hours within the monitoring session. Each
grant needs the owner password and an unused matching review. Demo coexistence
requires its own explicit bounded-alert choice. On the dedicated Windows host,
the owner enters the *same* MetaQuotes ID privately, without placing it in a
command, JSON file, log or shell history:

```powershell
& C:\VictoryAI-Source\launcher\windows\vsignal.ps1 -Action PairMobile -Root C:\VictoryAI
```

The script compares the ID with the selected account's salted website
fingerprint and gives the host a one-use private file. The ID is not retained
in Windows configuration. The existing notifier EA must report ready with
terminal push enabled. The website's **Send test message** action is a separate
owner action; it is not part of installation. Bounded ongoing delivery first
needs a test accepted by the terminal and confirmed on the owner's handset.
No order or account detail is included in the test message.

The Smart Alerts **Revoke notifications** control removes the account's grant,
ID handoff and capability policy and withdraws queued delivery. An in-flight
terminal message cannot be recalled. The independent cutoff checks the grant
and monitoring session each second and revokes on expiry, mismatch or restart.
`Stop`, `Recover`, `Backup`, `Rollback`, `Configure` and the next `Start` revoke
notification grants before touching workers or release pointers. `Stop` also
deletes the derived build. A subsequent notification authorization needs a new
owner review and a newly prepared build. Native Windows proof of these actions
is still required before any send-capable preparation is accepted.

## Read-only terminal and source configuration

The preparation script above installs the manifest-verified reference EA and
writes `VSignalReference.txt` with exact login, server and canonical-to-broker
symbol mapping. The marker is specific to that isolated terminal. The exporter
cannot place orders or send notifications.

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

For each mapped reference market, print raw **unapproved** exporter facts:

```powershell
& "$release\.venv\Scripts\python.exe" "$release\launcher\windows\review_broker.py" C:\VictoryAI\terminals\Reference\MQL5\Files EURUSD M15
& "$release\.venv\Scripts\python.exe" "$release\launcher\windows\review_broker.py" C:\VictoryAI\terminals\Reference\MQL5\Files XAUUSD M15
```

Compare exact product fields, observed offset, trade and quote sessions, and
bar range to the broker's contract specifications, market-hours calendar,
historical DST notices and exceptional closure notices. Record source URLs or
documents, reviewer and dates. Fill
`launcher/windows/broker-evidence.example.json` with the exact exported
product fields, independently verified historical UTC transition start epochs,
exact session strings, narrow validity windows and evidence IDs. Copy its
values into `settings.review.json`; blank example IDs intentionally fail.

Exceptional closures and early closes go in that symbol's optional
`closures` list: one entry per broker notice, `{"utc_start", "utc_end",
"evidence_id"}` in exact UTC epochs (convert the notice's server time with the
reviewed clock proof, never an assumed offset), ordered, non-overlapping, at
most seven days each and inside the proof's `valid_from`/`valid_until`. A
missing bar is accepted only when its whole interval lies inside one entry;
partial cover, an expired proof or a malformed entry stays unavailable. Remove
the placeholder entry when there is no notice. Updating only the session
evidence keeps the reference cache and re-checks all retained bars (up to 500
per pair) under the new calendar, so the new validity window must cover them;
if it does not, the pair stays unavailable until those bars age out. Changing
the clock or product proof still requires `Recover` of the cache.

The validator reports `PASS` only with at least `--min-bars` bars (default
120, the analysis request size); fewer returns `UNAVAILABLE` with
`insufficient history`.
Validate **each** intended market and timeframe while fresh exports exist.
Only then select `MT5_REFERENCE`. Ambiguous DST hours, unexplained gaps,
unsupported instruments and unverified timeframes stay unavailable.

## Shutdown, backup, recovery and rollback

```powershell
& C:\VictoryAI-Source\launcher\windows\vsignal.ps1 -Action Stop -Root C:\VictoryAI
& C:\VictoryAI-Source\launcher\windows\vsignal.ps1 -Action Backup -Root C:\VictoryAI
& C:\VictoryAI-Source\launcher\windows\vsignal.ps1 -Action Recover -Root C:\VictoryAI
& C:\VictoryAI-Source\launcher\windows\vsignal.ps1 -Action Start -Root C:\VictoryAI
```

`Stop` first revokes Windows owner grants and the EA session, then verifies the
agent's lock PID against its durable state and asks it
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
