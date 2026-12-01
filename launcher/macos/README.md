# Victory AI owner-local macOS launcher — Phase 4A

The app appears as **Victory AI** in Finder, the Dock, dialogs, and its window. It remains installed at `~/Applications/VSignal.app` with the existing bundle ID and `vsignal://` URL scheme, so upgrading does not create a second app or move accounts, broker profiles, Keychain data, or history.

## Phase 4A PASS (20 November 2026)

The existing `VSignal.app` passed actual Finder double-click testing on ports 3017 and 8018. The local web and engine became healthy; a disposable account registered, logged in, reached the dashboard, logged out, and logged in again. Account data survived an app restart. A second launch reused the healthy launcher-owned processes. Shutdown freed both ports without affecting unrelated processes. M15 and H1 controls were present. The test produced no new broker intent, command, order, or deal. Monitoring remained OFF, the kill switch ON, execution DISABLED, the agent off, and MT5 was not launched.

The source bundle here is the portable copy of that launcher. It has no web, engine, or credentials inside it. It reads the owner-only `~/Library/Application Support/VSignal/config.env`, runs code from `~/Library/Application Support/VSignal/runtime`, and stores accounts in `~/Library/Application Support/VSignal/state`. Finder does not need access to a checkout in Documents. Launching the app never updates its runtime.

## Install and use

1. Copy `launcher/macos/VSignal.app` from an approved checkout to a stable location such as `/Applications` or your Applications folder. Keep the existing owner-local runtime and state. If this is a new Mac with no runtime, this app cannot start until an owner-local runtime is installed.
2. Keep `config.env` and `state/` in `~/Library/Application Support/VSignal/`, owner only (config mode 0600, directories 0700). On first launch the app creates a safe default config; review it before use. `VSIGNAL_RUNTIME_DIR` and `VSIGNAL_STATE_DIR` must point to those absolute owner-local paths. Keep `VSIGNAL_MT5_MODE=off`, `VSIGNAL_AGENT_ENABLED=false`, `VSIGNAL_MT5_DEMO_BRIDGE=off`, `VSIGNAL_EXECUTION_AUTHORIZATION=""`, and ports 3017/8018.
3. Double-click `VSignal.app`. It opens `http://127.0.0.1:3017/gold`. Select **Buat akun baru**, enter an email and a password of at least 12 characters, then log in. **Keluar** logs out. Registration is open only on the loopback owner-local backend. After the first account is created, the owner may set `VSIGNAL_REGISTRATION=closed` in the local config.
4. Double-click again to reopen the page or choose **Stop Victory AI**. The app reports missing services and unavailable broker state without starting MT5.

The `vsignal-launcher` script inside the bundle also accepts `check`, `start`, `status`, and `stop`. It refuses occupied ports it does not own and stops only its recorded processes after checking their identity. `config.env`, SQLite databases, virtual environments, `node_modules`, runtime releases, and logs are never stored in Git.

## Explicit runtime refresh

Run only after the owner has approved a **full 40-character VSignal commit SHA**. The command is manual; double-click never refreshes. The refresh script uses the selected commit's web, engine, agent, and pinned dependency set. It builds a new release under `~/Library/Application Support/VSignal/runtime-releases/`, checks Python and web dependencies, checks the offline safety state, verifies process ownership, stops launcher-owned services, switches the runtime pointer, starts a health check, and rolls back to the previous runtime if activation fails. Account data remains in `state/` throughout. The previous runtime is retained for manual recovery.

```bash
cd /path/to/approved/VSignal-checkout
python3.13 launcher/macos/refresh_runtime.py FULL_40_CHARACTER_APPROVED_COMMIT_SHA
```

Prerequisites: macOS, Python 3.13, Node.js, pnpm matching `apps/web/package.json`, Git, the existing owner-local runtime, and ports 3017/8018 available or occupied only by this launcher's healthy owned processes. Run from an approved checkout containing the launcher source and selected commit. The refresh refuses an active agent, monitoring ON, a released kill switch, enabled execution, an execution gate, an active unreceipted broker command, or an unknown port owner. A failed dependency build leaves the current runtime running. A failed activation restores the previous runtime and restarts previously running owned services. A failed build may leave a candidate directory in `runtime-releases/`; remove it manually only after inspecting it.

To update the **app bundle source** after this PR is approved, stop Victory AI, copy the approved `VSignal.app` bundle into the same install location, and launch it again. Do not copy `config.env`, `state/`, or a built runtime from the checkout. The runtime refresh is a separate explicit step using an approved SHA.

## Local providers and History storage

The launcher passes its environment to the engine (only send gates are removed), so
provider settings live as `export` lines in the owner-only `config.env` (chmod 600).
Never copy production secrets or the production database URL into it.

- **Market data / AI:** `TWELVE_DATA_API_KEY`, `FMP_API_KEY`, `ALPHA_VANTAGE_API_KEY`,
  `MASSIVE_API_KEY`, `GEMINI_API_KEY`, `OPENAI_API_KEY`. `AI_PROVIDER` unset means Gemini.
- **Crypto:** where the network blocks `api.binance.com`, set
  `BINANCE_BASE_URL=https://data-api.binance.vision` (Binance's public market-data host).
- **Signing:** `VSIGNAL_HISTORY_SIGNING_KEY` (64 hex chars, generated locally with
  `openssl rand -hex 32`). Without it no snapshot or capture token is issued, so AI
  Explanation and Save to History are unavailable.
- **History database:** Postgres.app (PostgreSQL 18, `127.0.0.1:5432`) with its server set
  to *start on login*. Database `victory_ai_history`, owned by its own login role
  `victory_history`. `pg_hba.conf` checks that role's password (`scram-sha-256`) on
  loopback only; `CONNECT` is revoked from `PUBLIC`. Configure
  `export DATABASE_URL=postgresql://victory_history:<password>@127.0.0.1:5432/victory_ai_history`.
- **Schema:** apply the migrations of the installed release from an approved checkout,
  with the runtime's interpreter:

  ```bash
  git archive <installed-sha> services/engine/alembic services/engine/alembic.ini | tar -x -C /tmp/vsignal-mig
  cd /tmp/vsignal-mig/services/engine
  DATABASE_URL=... PYTHONPATH="$HOME/Library/Application Support/VSignal/runtime/services/engine" \
    "$HOME/Library/Application Support/VSignal/runtime/services/engine/.venv/bin/python" -m alembic upgrade head
  ```

  Re-run it after every runtime refresh that adds a migration. History is unavailable
  (HTTP 503 `HISTORY_UNAVAILABLE`) while PostgreSQL is stopped or the schema is behind.
- Apply changes with Stop, then Start, only when no session is active and the broker
  books show no position or pending order.

## Phase 4B prerequisites

For a separately approved read-only Demo session, the operator may place
`read-only-full-book-approval.json` (0600, owner-owned) in the personal account's
workspace. It requires `scope=READ_ONLY_FULL_BOOK`, the exact user ID, enrolled
device ID, 32-hex Demo account binding, masked login, `Monex-Demo`, `XAUUSD.m`,
broker UTC offset, review ID, and UTC `valid_from_utc` / `valid_until_utc`
(at most eight hours apart). The backend accepts full balance, equity,
positions and closed-deal history only while that grant is current, the agent
is bound, kill is ON and execution mode is DISABLED. It does not authorize
`demo-execution-approval.json`, order commands or any send gate. The grant is
removed at teardown. M15 and H1 need their own fresh monitoring approvals.

Online registration needs a separate design and owner approval for public identity, deployment, rate limits, and production data handling. Phase 4A does not change Vercel authentication or deploy anything. Demo Auto Trading needs separate authorization, approved broker and MT5 readiness checks, and a new UAT runbook. This launcher leaves execution disabled and does not launch MT5.

## Phase 4B-1C — owner read-only monitoring sessions (launcher-native)

Double-click VSignal.app while it runs and choose **Start read-only monitoring
session** or **End monitoring session now**. From a shell:
`vsignal-launcher session-start [minutes] | session-end | session-status`.

- **Trust boundary unchanged.** Approvals are still placed by the operator: the
  owner at this Mac, through the native app. No website route writes an
  approval or runs a command; the website only switches M15/H1 monitoring on
  and off inside a session and shows its status, expiry and reason.
- **Owner-placed template.** `readonly-policy-template.json` in the support
  folder carries the approved proofs and bounds (`ApprovedPolicy` fields
  without `approval_id`, `timeframe`, window or `host_clock_proof_id`). It is
  owner-local and never in Git. A session only opens a time window over it.
- **Order.** Preflight (enrolled device bound to one account, kill ON, mode
  DISABLED, no execution approval or authorization, monitoring OFF, fresh flat
  bound Monex-Demo XAUUSD.m book, NTP drift within the template bound) ->
  session record -> launchd cutoff `com.vsignal.readonly-session` verified ->
  M15/H1 + READ_ONLY_FULL_BOOK grants. An unverified cutoff grants nothing.
- **Cutoff.** The job runs every 60 s without the app, Claude or Codex and ends
  the session at its deadline or on kill/mode change, an execution approval or
  authorization, or an unverifiable check: grants removed, monitoring OFF, kill
  re-asserted, agent stopped, job unloaded, `readonly-sessions.jsonl` updated.
  Session identifiers are never reused.
- **Agent.** While a session is active the launcher runs the device-bound agent
  with the read-only Demo bridge even if `VSIGNAL_AGENT_ENABLED=false`.
- **Duration.** 90 minutes is enforced for initial UAT. 24 h is the product
  target; it is not enabled. READ_ONLY_FULL_BOOK grants are capped at 8 h by
  their accepted contract, so sessions over 8 h need an approved rolling
  full-book design first.
- **Missed bars.** Candles that close while monitoring is off, unapproved or
  expired are not counted against `max_missed_bars`; a new approval starts its
  bounds from zero (history kept); a gap inside an active session still counts.
- **Restart race fixed.** A shell or editor that mentions `mt5.vsignal_agent`
  is no longer mistaken for a running agent; an agent that is shutting down
  gets 15 s; only one launcher may start, stop or change a session at a time.
- **Install location.** Install VSignal.app in `~/Applications`, not in an
  iCloud-synced folder such as `~/Documents`: with "Optimize Mac Storage" the
  bundle's files can be evicted, and a double-click then has nothing to run.
  Every double-click is logged (`app opened`) before config and lock checks,
  so a refused launch is never silent. Background services no longer inherit
  the app's `__CFBundleIdentifier`.
- **EA challenge timing (4B-1C fix).** `VSigGoldAutoSnapshot` arms a capture
  challenge on a 500 ms timer (was 5 s), so the post-nonce tick lands well
  inside the approved 5 s quote-age bound; idle refusals print once per candle.

## Phase 4B-2 — native Demo execution sessions

Menu: **Start Demo execution session**, **Pause Demo entries**, **Resume Demo entries**,
**End Demo execution session**, **Show execution session status** (shell:
`vsignal-launcher demo-start | demo-pause | demo-resume | demo-end | demo-status`).
Separate from read-only monitoring; the two never run together. Start needs an
owner-provisioned `demo-execution-policy.json`, confirms the bounds with the owner,
registers and confirms the launchd cutoff `com.vsignal.demo-session`, and only then
writes the session grants (≤ 90 min, never wider than the policy). End and the cutoff
remove every grant and the EA's session file, engage the kill switch and disarm entries;
open positions and uncertain intents stay tracked. Sending still needs a separately
reviewed Demo-capable build; the default build sends nothing. See
`docs/PHASE_4B2_NATIVE_DEMO_SESSION.md`.
