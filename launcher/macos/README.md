# VSignal owner-local macOS launcher — Phase 4A

## Phase 4A PASS (20 November 2026)

The existing `VSignal.app` passed actual Finder double-click testing on ports 3017 and 8018. The local web and engine became healthy; a disposable account registered, logged in, reached the dashboard, logged out, and logged in again. Account data survived an app restart. A second launch reused the healthy launcher-owned processes. Shutdown freed both ports without affecting unrelated processes. M15 and H1 controls were present. The test produced no new broker intent, command, order, or deal. Monitoring remained OFF, the kill switch ON, execution DISABLED, the agent off, and MT5 was not launched.

The source bundle here is the portable copy of that launcher. It has no web, engine, or credentials inside it. It reads the owner-only `~/Library/Application Support/VSignal/config.env`, runs code from `~/Library/Application Support/VSignal/runtime`, and stores accounts in `~/Library/Application Support/VSignal/state`. Finder does not need access to a checkout in Documents. Launching the app never updates its runtime.

## Install and use

1. Copy `launcher/macos/VSignal.app` from an approved checkout to a stable location such as `/Applications` or your Applications folder. Keep the existing owner-local runtime and state. If this is a new Mac with no runtime, this app cannot start until an owner-local runtime is installed.
2. Keep `config.env` and `state/` in `~/Library/Application Support/VSignal/`, owner only (config mode 0600, directories 0700). On first launch the app creates a safe default config; review it before use. `VSIGNAL_RUNTIME_DIR` and `VSIGNAL_STATE_DIR` must point to those absolute owner-local paths. Keep `VSIGNAL_MT5_MODE=off`, `VSIGNAL_AGENT_ENABLED=false`, `VSIGNAL_MT5_DEMO_BRIDGE=off`, `VSIGNAL_EXECUTION_AUTHORIZATION=""`, and ports 3017/8018.
3. Double-click `VSignal.app`. It opens `http://127.0.0.1:3017/gold`. Select **Buat akun baru**, enter an email and a password of at least 12 characters, then log in. **Keluar** logs out. Registration is open only on the loopback owner-local backend. After the first account is created, the owner may set `VSIGNAL_REGISTRATION=closed` in the local config.
4. Double-click again to reopen the page or choose **Stop VSignal**. The app reports missing services and unavailable broker state without starting MT5.

The `vsignal-launcher` script inside the bundle also accepts `check`, `start`, `status`, and `stop`. It refuses occupied ports it does not own and stops only its recorded processes after checking their identity. `config.env`, SQLite databases, virtual environments, `node_modules`, runtime releases, and logs are never stored in Git.

## Explicit runtime refresh

Run only after the owner has approved a **full 40-character VSignal commit SHA**. The command is manual; double-click never refreshes. The refresh script uses the selected commit's web, engine, agent, and pinned dependency set. It builds a new release under `~/Library/Application Support/VSignal/runtime-releases/`, checks Python and web dependencies, checks the offline safety state, verifies process ownership, stops launcher-owned services, switches the runtime pointer, starts a health check, and rolls back to the previous runtime if activation fails. Account data remains in `state/` throughout. The previous runtime is retained for manual recovery.

```bash
cd /path/to/approved/VSignal-checkout
python3.13 launcher/macos/refresh_runtime.py FULL_40_CHARACTER_APPROVED_COMMIT_SHA
```

Prerequisites: macOS, Python 3.13, Node.js, pnpm matching `apps/web/package.json`, Git, the existing owner-local runtime, and ports 3017/8018 available or occupied only by this launcher's healthy owned processes. Run from an approved checkout containing the launcher source and selected commit. The refresh refuses an active agent, monitoring ON, a released kill switch, enabled execution, an execution gate, an active unreceipted broker command, or an unknown port owner. A failed dependency build leaves the current runtime running. A failed activation restores the previous runtime and restarts previously running owned services. A failed build may leave a candidate directory in `runtime-releases/`; remove it manually only after inspecting it.

To update the **app bundle source** after this PR is approved, stop VSignal, copy the approved `VSignal.app` bundle into the same install location, and launch it again. Do not copy `config.env`, `state/`, or a built runtime from the checkout. The runtime refresh is a separate explicit step using an approved SHA.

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
