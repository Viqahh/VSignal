# P5 acceptance matrix — 29 Nov 2026

This is a draft PR review record. `PASS` means implementation and the named
local check passed; it does not mean company deployment acceptance.

| Original P5 requirement | Status | Evidence and limit |
|---|---|---|
| Preserve Binance Crypto and vendor defaults | PASS | Source defaults to `VENDOR`; existing Binance path was not changed. Previous cross-asset regression and web build evidence is in `P5_IMPLEMENTATION_STATUS.md`. |
| Cross-platform read-only multi-asset MT5 feed | PASS | Manifest-verified MQL5 EA and shared file adapter; approved isolated Wine terminal exported 12 actual XAUUSD/EURUSD timeframe pages. Windows terminal still untested. |
| Exact product, symbol, account and quote identity | PASS | Adapter compares exact exported fields with reviewed proof. Explicit `GOLD_CFD` path requires USD/USD, calculation mode 4 and Gold description; focused identity tests pass. This broker's proof has not been approved. |
| UTC/DST, sessions, gaps, incremental history, cache and freshness | PASS | Focused reference tests cover ambiguity, closure, overlap and stale data. The approved terminal's historical transition and exceptional-session evidence remains incomplete. |
| Analysis, Signal AI, Scanner and truthful unavailable states | UNVERIFIED | Existing provider integration and API tests pass with fixtures. Genuine local broker history cannot pass all clock/session proofs yet, so no real end-to-end result is claimed. D1 and unsupported maps remain unavailable. |
| API authentication, scoped credentials, rate bounds and health | PASS | Server-only API token, reference health and process-local rate bound implemented; focused tests passed in prior checkpoint. Company HTTPS and secret manager are pending. |
| P4X Windows host/workspace and default-off safety | UNVERIFIED | Secure file owner/ACL, reparse, lock and read/write port plus scheduler stop request pass macOS targeted tests. Native Windows runtime and owner-session cutoff flow have not run; default send gates are all false. |
| Windows installation and lifecycle package | UNVERIFIED | `launcher/windows/vsignal.ps1`, pinned requirements, config validator and `P5_WINDOWS_INSTALL.md` provide executable install/configure/start/stop/recover/backup/rollback. Local Python tests and YAML parse pass. PowerShell parse and lifecycle job await a Windows runner. |
| English website, desktop and EA copy | PASS | Owner accepted current website copy; prior Safari and desktop/EA compilation checks are recorded in `P5_IMPLEMENTATION_STATUS.md`. No new UI copy changed this turn. Conditional browser states were not exhaustively rendered. |
| Dupoin H1, public performance, P4 soak and no sends | PASS | H1 remains `UNAVAILABLE`; public Signal Performance remains disabled; soak remains `DEFERRED`; static send gate check prints all capabilities false and review IDs empty. |
| Company Windows VPS acceptance and data rights | BLOCKED | IT needs the VPS, dedicated Windows account/terminals, credentials, HTTPS/firewall/secret manager and broker redistribution approval. No company deployment performed. |

## Exact remaining actions

1. Broker owner or IT reviews the actual account's XAUUSD/EURUSD product
   specifications, historical UTC/DST transitions, trading and quote sessions,
   exceptional closures, evidence IDs and market-data display rights. Enter
   those proofs in configuration; validate every intended market/timeframe.
2. Restore GitHub Actions billing or provide a Windows runner. Run the manual
   P5 Windows workflow, fix any native failure, then execute the runbook's
   install/start/stop/recover/backup/rollback cycle on the dedicated VPS.
3. IT enters company credentials into isolated reference and optional P4X
   terminals, configures the managed HTTPS route and server-only API token,
   then checks Analysis, Signal AI, Scanner and reference health on genuine
   validated broker history. Keep execution and notifications off.
4. A send-capable Windows native owner session requires an independently
   verified cutoff workflow before authorization. This draft package does not
   enable one.
