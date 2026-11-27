# P5 implementation status — 28 Nov 2026

This is a development handover, **not** a deployment or acceptance report. P5 remains one integrated phase and one planned PR. Released `main` was verified at `81df10c` before the branch was created. Unrelated uncommitted work in the original checkout was preserved in an isolated worktree.

## Implemented in the branch

- An opt-in `MT5_REFERENCE` candle adapter uses the existing cross-asset provider, capability, analysis, scanner, catalog and website paths. It imports the Windows-only MetaTrader5 package only when selected. The default `VENDOR` cross-asset source and Binance Crypto paths are unchanged.
- The adapter names a dedicated portable terminal by absolute path, requires a reference-only marker, verifies the connected terminal path, account login and server, discovers the configured exact broker symbol in the terminal, checks the broker's base/profit currencies for FX and metals, reads only completed bars (`start_pos=1`), records broker symbol and Bid/Last chart basis, and rejects malformed, duplicate, or unverified-gapped history. It makes no order call. Non-exact index aliases are blocked; even an exact-name index still needs product-identity confirmation. D1 is unavailable until the broker session-date rule is verified.
- The selected source is explicit and rejects unknown values. The catalog says only that a source is configured; analysis checks it on each request. Unmapped scanner markets remain visible as `UNAVAILABLE`. The web displays the broker symbol and quote basis when a reference analysis succeeds.
- Optional `VSIGNAL_SERVICE_API_TOKEN` protects v1/v2/v3 engine routes. The server-to-server token is sent only by the web BFF and only over HTTPS or loopback; platform and Gold Monitor keep their separate account-bound authentication.

## Verification actually performed

- Python focused tests: 429 passed across new MT5 reference/auth checks and existing cross-asset/scanner regressions.
- Ruff on the changed Python files: passed.
- Web TypeScript typecheck and a production build with Next's webpack option: passed using an existing local dependency installation. The default Turbopack build refused the external `node_modules` symlink used in this worktree, so its result is not a product-code failure or a default-build pass.
- Web unit runner was attempted but hung in the isolated worktree and was stopped. No web unit pass is claimed.
- No real MT5 reference request was performed. The Windows-only Python MT5 package and a dedicated reference terminal were not available in this worktree. Actual symbol/timeframe coverage is therefore **unverified**, not inferred from configuration.

## Required before P5 can be called deployment-ready

1. Broker session schedules and broker UTC/DST evidence must be exported from the actual terminal and used to distinguish a legitimate market closure from a history gap. Until then any gap fails closed, and D1 is unavailable.
2. Add bounded incremental history synchronization and cache/persistence with overlap conflict detection, health diagnostics, and rate limits. The current adapter fetches at most 500 bars per request and has no cache or durable history.
3. Verify each approved broker symbol's product identity, price basis, specifications, supported timeframes and source/redistribution rights with company data. The current catalog reports configuration, not live coverage. Dupoin H1 remains UNAVAILABLE until authoritative same-broker history meets the existing 60-bar rule.
4. Port the P4X host/runtime to Windows without weakening file ownership, no-follow reads, single-instance locks, independent cutoff, broker isolation, account bindings, kill switches, or default-off send gates. Current POSIX dependencies include `fcntl`, `os.getuid`, `os.O_NOFOLLOW`, `os.pread` and `os.pwrite` across the host and platform workspace. A Windows installation/startup/recovery/backup/rollback package has not yet been built or statically validated.
5. Run real permitted macOS/Wine end-to-end observation, targeted web tests/build, Windows static checks and company VPS runtime acceptance. The P4 24-hour soak starts only after VPS deployment, as already gated.

The concrete IT prerequisites and verification handoff are in `docs/P5_WINDOWS_HANDOVER.md`. It is a preparation checklist, not an installation runbook: the Windows runtime and deployment scripts above are still missing.

## Configuration names introduced

`VSIGNAL_CROSS_ASSET_SOURCE` defaults to `VENDOR`; `MT5_REFERENCE` is explicit. The reference path uses `VSIGNAL_MT5_REFERENCE_TERMINAL`, `VSIGNAL_MT5_REFERENCE_SERVER`, `VSIGNAL_MT5_REFERENCE_LOGIN`, and `VSIGNAL_MT5_REFERENCE_SYMBOLS` (JSON mapping of canonical IDs to exact broker symbol names). The terminal directory must contain `vsignal-reference-only.marker`. The shared `VSIGNAL_SERVICE_API_TOKEN` must be at least 32 UTF-8 bytes and must remain server-side. These are placeholders in the two `.env.example` files; neither example is automatically loaded by the runtime.

No credentials, account data, Wine prefix, or research dataset is included. No order or notification sending was enabled. Do not merge or deploy this branch as P5 yet.
