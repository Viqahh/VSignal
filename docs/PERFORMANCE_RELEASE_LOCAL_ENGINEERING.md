# Historical release: local engineering inventory

## Restricted local Signal Performance

The supported launcher now passes four owner-only `config.env` settings to the
appropriate loopback child: `VSIGNAL_FORWARD_ANALYTICS_EXPOSED=true` and
`VSIGNAL_A10B5_REPORT_PATH=<sealed report in ~/VSignal-data>` to the engine,
`VSIGNAL_PERFORMANCE_UI_ENABLED=true` to the web app, and
`VSIGNAL_SHADOW_ACCOUNT_ID=<original research account ID>` to the engine.
Do not export the private path or account binding to the web process. The
performance page only reads verified A12 summaries; the Gold Monitor shadow
endpoint remains session-bound to that one account. Viewing either page never
switches broker accounts. The active broker account may differ, in which case
shadow is correctly unavailable until the owner explicitly selects the bound
account through the existing account controls.

These settings do not authorize publication. The currently deployed public
version still has Showcase enabled. On the next separately approved production
release, Vercel serves no Signal Performance page or sidebar entry even if the
old Showcase variable remains; remove `VSIGNAL_PERFORMANCE_SHOWCASE` from the
Vercel production environment as release configuration cleanup. The local A12
reader remains restricted to the owner Mac. Gold Monitor's trading-performance
API is separate and remains available to its existing authorized users.

**Status: owner-authorized local engineering preview only; PUBLICATION BLOCKED.** The 2026-11-11 owner decision accepts the narrow A13B local exception. This branch does not record rights, product/security approval, a final publication manifest or an approved artifact pin. The next production release disables the whole public Signal Performance surface.

## Local preview workflow

1. In a private directory outside this repository, run `services/engine/scripts/export_historical_release.py --report <mounted sealed A10B5 report> --output-dir <empty private directory>` with the engine environment and `PYTHONPATH=services/engine`. It uses the existing size, dual-SHA and contract verification, then calls the accepted A12 historical slice for exactly `risk-v0.3/TP1` / `asset_class` / `CRYPTO`. It writes new, read-only artifact and `ENGINEERING_PREVIEW` manifest files, never overwrites them, and prints no evidence values.
2. Build the web app locally on macOS. With process-exported absolute `VSIGNAL_HISTORICAL_RELEASE_ARTIFACT_PATH` / `VSIGNAL_HISTORICAL_RELEASE_MANIFEST_PATH` pointing to those private files, run `node scripts/start-historical-preview.mjs 3168` from `apps/web`. Leave the authorized, Showcase and public flags unset. The launcher passes `-H 127.0.0.1` to Next and verifies the child process's actual listening socket with macOS `lsof`. The production-mode request gate independently checks that its own process owns only IPv4 loopback TCP listeners; missing socket evidence, a wildcard/IPv6 listener, or a detected deployment environment returns 404 before evidence is read. A direct misconfigured `next start` cannot activate preview by setting an environment string.
3. Visit the local `/performance` URL. The page reads only the two private aggregate files, validates exact hashes and schema, and renders the one fixed historical cell. It does not call the engine or expose a JSON route. Query parameters do not select cells or modes. Missing, changed or revoked files fall back to zero-fetch Showcase.

The output directory, sealed source, preview manifest and real-data screenshots must remain outside Git, public assets, logs and review bundles. Re-running the exporter requires a new empty private directory.

The launcher and gate fail closed on platforms without the required socket inspection tool. Loopback binding does not establish the absence of an external reverse proxy; the operator must keep this preview on an isolated developer machine.

## Metric availability

| Metric or view | Restricted A12 dashboard | Fixed local release preview | Public state now |
| --- | --- | --- | --- |
| Historical TP Hit Rate (TP-vs-SL), Resolution Rate, sample/denominator, window, policy provenance | Available from accepted sealed A12 rows when report is mounted; suppression preserved | Exact Crypto TP1 aggregate only | Unavailable: no rights/approval/pinned publication manifest |
| Historical Signal Coverage, expired/ambiguous rates, outcome counts, instrument/timeframe/year and other single-dimension breakdowns | Available where A12 publishes them; selected rows and warnings remain intact | Excluded from first release allowlist | Unavailable |
| Forward outcomes, coverage and rates | Conditional on eligible observed A11/A12 evidence, restricted by A13 and suppression floors | Excluded | Unavailable; no qualifying real forward evidence verified here |
| Simulated Trade Win Rate | N/A without independently validated execution and cost evidence | N/A | N/A |

The fixed aggregate is candidate-weighted and dominated by M1. It is not an instrument or timeframe comparison, a trading Win Rate, profitability, forward result or forecast. No public analytics endpoint, dynamic filter or publication cadence is created.

## Remaining approval gates

The owner-authorized A13B exception permits only isolated local engineering. Publication-bound A13C work still needs verified Binance derived-aggregate display rights and recorded product/security Approval to Implement. Approval to Publish additionally requires an independently controlled private manifest, exact final artifact SHA-256 pin, reconciliation, reachability review and release authorization. None is present in this branch. Public mode intentionally cannot render the local preview.
