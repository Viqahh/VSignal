# P5 implementation status — 29 Nov 2026

> **Status (1 Dec 2026):** released — PR #116 merged to `main` as `7c803f3` and deployed
> 30 Nov 2026. References below to a draft PR or an unmerged candidate are the
> pre-merge record. Native Windows acceptance, broker certification, live UAT and the
> 24 h soak remain pending (P7).

## 29 Nov Windows owner-session continuation

The existing draft PR now includes an authenticated Windows owner flow in the
Account page and platform API, reusing the P4X policy, grant, broker and risk
models. A password recheck binds authorization/start/resume to the selected
account and one live local host. A separate scheduled cutoff owns a five-second
lease consumed by the engine, host and EA mirror. Stop and task restart revoke
grants first; manual Stop disables logon tasks. Monitoring, paused Demo,
pause/resume/end, emergency stop and policy revocation are implemented. The
existing Smart Alerts path and notifier worker state are preserved. The default
release's static send capabilities remain false; Demo resume is refused there.
The `PrepareAuthorizedDemo` action can derive a private, exact Demo-only build
after a current owner policy and separate operational approval, without coding;
it was not run or activated. `terminal_setup.ps1` prepares dedicated manifest-verified portable
terminals, while `review_broker.py` and JSON templates support broker evidence
review without source edits. The executable commands are in
`P5_WINDOWS_INSTALL.md` and status is in `P5_ACCEPTANCE_MATRIX.md`.

Local focused Python/static tests: 14 passed; new Python files passed Ruff;
web TypeScript and targeted ESLint passed. No GitHub Actions rerun occurred
while billing is blocked. Native PowerShell parsing, installation and runtime
behavior remain unverified. Broker historical UTC/DST and session evidence is
still needed before a genuine MT5 source switch or end-to-end claim.

This is a development handover, **not** a deployment or acceptance report. P5 remains one integrated phase and one planned PR. Released `main` was verified at `81df10c` before the branch was created. Unrelated uncommitted work in the original checkout was preserved in an isolated worktree.

## Implemented in the branch

- An opt-in `MT5_REFERENCE` candle adapter uses the existing cross-asset provider, capability, analysis, scanner, catalog and website paths. The Windows-only MetaTrader5 Python dependency has been removed. A new read-only MQL5 EA exports bounded closed-bar pages for multiple symbols and timeframes from one chart into its dedicated terminal-local `MQL5/Files` directory. The same file transport works with macOS/Wine and native Windows. The default `VENDOR` cross-asset source and Binance Crypto paths are unchanged.
- The adapter names a dedicated portable terminal and its exact `MQL5/Files` directory, requires a reference-only marker, checks account login, server, symbol and timeframe on every page, and compares exact broker product specifications with reviewed product proof. Reviewed UTC transition history maps each broker bar to exactly one UTC instant; ambiguous DST hours are refused. Current clock and broker trading and quote sessions must match reviewed evidence. Only missing bars wholly within a proven scheduled closure are accepted; an unexpected gap or missing latest open-session bar is unavailable. D1 is unavailable until the broker session-date rule is verified. The EA performs a bounded initial 121-bar backfill, then 3-bar overlapping reads only after a new closed bar, with a full refresh every 30 seconds to satisfy the adapter's 60-second file freshness gate even during closures. The SQLite cache validates overlap and proof identity, rolls back rejected gaps, and keeps at most 500 recent bars per pair. It makes no order call.
- The selected source is explicit and rejects unknown values. The catalog says only that a source is configured; analysis checks it on each request. Unmapped scanner markets remain visible as `UNAVAILABLE`. The web displays the broker symbol and quote basis when a reference analysis succeeds. A reference-health route reports each mapped timeframe from validated file reads, distinguishing missing exports and stale or closed bars.
- `VSIGNAL_SERVICE_API_TOKEN` protects v1/v2/v3 engine routes and is required when the reference source is selected. The server-to-server token is sent only by the web BFF and only over HTTPS or loopback; platform and Gold Monitor keep their separate account-bound authentication. Reference and scanner requests have a process-local bound of 240 per minute.
- The chart-mark EA, native launcher dialogs and mobile status message have now been translated to English. All five EA variants, including the new reference EA, compiled with 0 errors and 0 warnings in an account-free scratch MetaEditor prefix. Their source/binary manifest verifies. The local release was refreshed through the idle/flat gate to `a98df59`; execution was OFF and kill switches ON. A separate Wine reference terminal was prepared with its own support, temporary and Wine directories. The owner signed it into the specifically approved Demo account. Its launcher reads the exact chart symbol from its account-bound reference configuration and keeps live trading and DLL imports off. The installed reference binary matches the manifest.

## Verification actually performed

- Python focused tests: 436 passed across new MT5 reference/auth checks and existing cross-asset/scanner regressions. The read-only EA source guard passed.
- Ruff on the changed Python files: passed.
- Web TypeScript typecheck and a clean production build with Next's webpack option: passed using an existing local dependency installation. The default Turbopack build refused the external `node_modules` symlink used in this worktree, so its result is not a product-code failure or a default-build pass.
- Safari rendered the local Analysis, Signal AI, Scanner, History, Chart Review, Gold Monitor, restricted Signal Performance and Account pages. The observed Gold Monitor and Signal Performance labels were corrected in source, the runtime was refreshed again, and Safari showed `Execution`, `Candidate opportunities`, `TP hits` and `SL hits`. The Monitoring and Trading Performance tabs and the restarted Swift panel were also inspected. This does not prove every conditional dialog or dynamic state has rendered.
- The focused cache test confirms that a rejected gap rolls back newly inserted SQLite bars (16 MT5 reference tests passed after the fix).
- The web unit runner problem was traced to the worktree's external dependency symlink. A private copied dependency tree resolved it; 57 focused Signal Performance tests, 44 Account tests, 32 Gold Monitor tab tests and 4 Performance Showcase tests passed. The temporary runner configuration edit was reverted.
- The approved isolated Demo terminal connected to `EGlobalTrade-Demo`, with 0 positions and 0 orders reported at login. The compiled reference EA exported actual closed XAUUSD and EURUSD bars for M1, M5, M15, M30, H1 and H4. The first export exposed a 121-to-3-bar overwrite bug; after a source fix, recompilation and reinstall, each page retained 121 bars across timer cycles. A second bounded observation more than 60 seconds after restart found all 12 pages still at 121 bars and aged 7–9 seconds. The terminal reported UTC+1 on 28 Nov and weekly trade and quote sessions. XAUUSD reports USD/USD currency metadata and calculation mode 4. The adapter now permits a separately reviewed `GOLD_CFD` proof for that exact metadata; this does not constitute proof that the local account's contract, clock and sessions are all verified. EURUSD reports matching `EUR`/`USD` identity and 121 bars per timeframe, but M1 has three one-minute gaps and weekend freshness cannot be certified from an unreviewed session calendar. No source switch or Analysis, Signal AI or Scanner success is claimed from these raw exports. D1 remains unavailable.
- The Windows GitHub Actions job failed before any runner was assigned or step ran. Its check-run annotation says recent account payments failed or the spending limit needs to be increased. No Windows test pass is claimed; rerunning without a billing change cannot establish one.

## Required before P5 can be called deployment-ready

1. Obtain actual broker product, clock-transition, trading and quote-session evidence and review its validity windows. Until then the selected reference feed fails closed; D1 remains unavailable. The health route and process-local rate limit are implemented but not Windows-verified.
2. Verify each approved broker symbol's product identity, price basis, specifications, supported timeframes and source/redistribution rights with company data. The current catalog reports configuration, not live coverage. Dupoin H1 remains UNAVAILABLE until authoritative same-broker history meets the existing 60-bar rule.
3. The Windows implementation and owner-session path described above require native PowerShell and runtime acceptance once a Windows runner or VPS is available. Every send gate remains off. A future send-capable build requires separate owner approval and observed cutoff/EA acceptance.
4. Complete local Analysis, Signal AI and Scanner checks only after broker UTC/DST and exceptional-session evidence validates the exported history. Render-check the final release, complete Windows static checks and company VPS runtime acceptance. The P4 24-hour soak starts only after VPS deployment, as already gated.

The executable IT procedure is in `docs/P5_WINDOWS_INSTALL.md`; `docs/P5_WINDOWS_HANDOVER.md` records broker and company inputs.

## Configuration names introduced

`VSIGNAL_CROSS_ASSET_SOURCE` defaults to `VENDOR`; `MT5_REFERENCE` is explicit. The reference path uses `VSIGNAL_MT5_REFERENCE_TERMINAL`, `VSIGNAL_MT5_REFERENCE_FILES`, `VSIGNAL_MT5_REFERENCE_SERVER`, `VSIGNAL_MT5_REFERENCE_LOGIN`, and `VSIGNAL_MT5_REFERENCE_SYMBOLS` (JSON mapping of canonical IDs to exact broker symbol names), plus reviewed `VSIGNAL_MT5_REFERENCE_PRODUCT_PROOF`, `VSIGNAL_MT5_REFERENCE_CLOCK_PROOF` and `VSIGNAL_MT5_REFERENCE_SESSION_PROOF`. `MQL5/Files` must contain `VSignalReferenceOnly.marker` and the EA's account-bound `VSignalReference.txt`. The shared `VSIGNAL_SERVICE_API_TOKEN` must be at least 32 UTF-8 bytes and must remain server-side. These are placeholders in the two `.env.example` files; neither example is automatically loaded by the runtime.

No credentials, account data, Wine prefix, or research dataset is included. No order or notification sending was enabled. Do not merge or deploy this branch as P5 yet.
