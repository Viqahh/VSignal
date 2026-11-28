# P5 implementation status — 28 Nov 2026

This is a development handover, **not** a deployment or acceptance report. P5 remains one integrated phase and one planned PR. Released `main` was verified at `81df10c` before the branch was created. Unrelated uncommitted work in the original checkout was preserved in an isolated worktree.

## Implemented in the branch

- An opt-in `MT5_REFERENCE` candle adapter uses the existing cross-asset provider, capability, analysis, scanner, catalog and website paths. The Windows-only MetaTrader5 Python dependency has been removed. A new read-only MQL5 EA exports bounded closed-bar pages for multiple symbols and timeframes from one chart into its dedicated terminal-local `MQL5/Files` directory. The same file transport works with macOS/Wine and native Windows. The default `VENDOR` cross-asset source and Binance Crypto paths are unchanged.
- The adapter names a dedicated portable terminal and its exact `MQL5/Files` directory, requires a reference-only marker, checks account login, server, symbol and timeframe on every page, checks broker base/profit currencies for FX and metals, normalizes broker timestamps using the page's measured UTC offset, and records broker symbol and Bid/Last chart basis. It rejects malformed, duplicate, stale or unverified-gapped pages. An SQLite cache keeps bounded history and rejects a changed overlapping bar. It makes no order call. Non-exact index aliases are blocked; even an exact-name index still needs product-identity confirmation. D1 is unavailable until the broker session-date rule is verified.
- The selected source is explicit and rejects unknown values. The catalog says only that a source is configured; analysis checks it on each request. Unmapped scanner markets remain visible as `UNAVAILABLE`. The web displays the broker symbol and quote basis when a reference analysis succeeds. A reference-health route reports each mapped timeframe from validated file reads, distinguishing missing exports and stale or closed bars.
- `VSIGNAL_SERVICE_API_TOKEN` protects v1/v2/v3 engine routes and is required when the reference source is selected. The server-to-server token is sent only by the web BFF and only over HTTPS or loopback; platform and Gold Monitor keep their separate account-bound authentication. Reference and scanner requests have a process-local bound of 240 per minute.
- Source UI copy in Gold Monitor, Account, restricted Signal Performance and the Swift desktop panel has been corrected to English, including dialog labels, menu items and accessibility names. The old panel process remains open after the runtime refresh and must be restarted to display the rebuilt panel. The existing chart-mark EA binary still contains Indonesian text; its source cannot be changed without rebuilding the EA and manifest.

## Verification actually performed

- Python focused tests: 436 passed across new MT5 reference/auth checks and existing cross-asset/scanner regressions. The read-only EA source guard passed.
- Ruff on the changed Python files: passed.
- Web TypeScript typecheck and a clean production build with Next's webpack option: passed using an existing local dependency installation. The default Turbopack build refused the external `node_modules` symlink used in this worktree, so its result is not a product-code failure or a default-build pass.
- Web unit runner was attempted with threads, forks, Node environment and an unsandboxed bounded run. It hung before executing tests in both this and the dependency source checkout. No web unit pass is claimed.
- No real MT5 reference request was performed. A dedicated reference terminal was not authorized or configured. A sandboxed scratch Wine MetaEditor compile attempt produced no output and timed out, so EA compilation is **not verified**. Actual symbol/timeframe coverage is therefore **unverified**, not inferred from configuration.

## Required before P5 can be called deployment-ready

1. Broker session schedules and broker UTC/DST evidence must be exported from the actual terminal and used to distinguish a legitimate market closure from a history gap. Until then any gap fails closed, and D1 is unavailable.
2. Finish session-aware incremental history and cache recovery. The current EA exports at most 121 closed bars per pair; the SQLite cache retains a bounded range and detects overlap conflicts, but each EA refresh still requests a full page, and a broker session gap remains unavailable. The health route and process-local rate limit are implemented but not Windows-verified.
3. Verify each approved broker symbol's product identity, price basis, specifications, supported timeframes and source/redistribution rights with company data. The current catalog reports configuration, not live coverage. Dupoin H1 remains UNAVAILABLE until authoritative same-broker history meets the existing 60-bar rule.
4. Port the P4X host/runtime to Windows without weakening file ownership, no-follow reads, single-instance locks, independent cutoff, broker isolation, account bindings, kill switches, or default-off send gates. Current POSIX dependencies include `fcntl`, `os.getuid`, `os.O_NOFOLLOW`, `os.pread` and `os.pwrite` across the host and platform workspace. A Windows installation/startup/recovery/backup/rollback package has not yet been built or statically validated.
5. Compile the new EA and all changed EA sources, translate its chart-mark binary, run real permitted macOS/Wine end-to-end observation, resolve the web unit runner, render-check public and private pages after a gated local runtime refresh, complete Windows static checks and company VPS runtime acceptance. The P4 24-hour soak starts only after VPS deployment, as already gated.

The concrete IT prerequisites and verification handoff are in `docs/P5_WINDOWS_HANDOVER.md`. It is a preparation checklist, not an installation runbook: the Windows runtime and deployment scripts above are still missing.

## Configuration names introduced

`VSIGNAL_CROSS_ASSET_SOURCE` defaults to `VENDOR`; `MT5_REFERENCE` is explicit. The reference path uses `VSIGNAL_MT5_REFERENCE_TERMINAL`, `VSIGNAL_MT5_REFERENCE_FILES`, `VSIGNAL_MT5_REFERENCE_SERVER`, `VSIGNAL_MT5_REFERENCE_LOGIN`, and `VSIGNAL_MT5_REFERENCE_SYMBOLS` (JSON mapping of canonical IDs to exact broker symbol names). `MQL5/Files` must contain `VSignalReferenceOnly.marker` and the EA's account-bound `VSignalReference.txt`. The shared `VSIGNAL_SERVICE_API_TOKEN` must be at least 32 UTF-8 bytes and must remain server-side. These are placeholders in the two `.env.example` files; neither example is automatically loaded by the runtime.

No credentials, account data, Wine prefix, or research dataset is included. No order or notification sending was enabled. Do not merge or deploy this branch as P5 yet.
