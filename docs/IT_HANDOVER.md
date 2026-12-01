# Victory AI — IT handover (start here)

Victory AI is the product name; the repository, packages, EA files and API
contracts keep their `VSignal` identifiers for compatibility.

This page is the single entrypoint for IT. It tells you what to install, in
which order, and which document holds each **executable** step. Sections
marked *Reference* explain; sections marked *Run* are commands. Nothing here
requires the owner's MacBook.

## 1. Release

| Item | Value |
|---|---|
| Repository | `https://github.com/Viqahh/VSignal` (private) |
| Release | PR #116 (P5 + P6), merged to `main` 30 Nov 2026 07:24 UTC as `7c803f339fbf78a3a096b24836cfd6effe716897` |
| Production today | `main` at `773a8f9` (PR #118, History migration `0007`), deployed to Vercel 1 Dec 2026 07:06 UTC; production database migrated to `0007` the same day (section 12b) |
| Status | Released and deployed. Still pending (P7): native Windows VPS acceptance, broker certification, owner live UAT and the 24 h soak. |

*Run* — retrieve the exact release (always install by exact SHA):

```bash
git clone https://github.com/Viqahh/VSignal.git VictoryAI-Source
cd VictoryAI-Source
git checkout --detach <SHA>   # the main commit IT was told to install
git rev-parse HEAD        # must print <SHA>
git status --porcelain    # must print nothing (the Windows installer refuses a dirty checkout)
```

## 2. Architecture and repository (*Reference*)

| Component | Path | Role | Runs on |
|---|---|---|---|
| Website + BFF | `apps/web` (Next.js 16, React 19) | UI and server-side proxy; holds the server-only engine URL and service token | Vercel (`vsignal-web`) |
| Engine | `services/engine` (FastAPI, Python 3.12) | Market data, analysis, scanner, history, platform accounts, monitoring, risk, Demo session logic | Vercel (`vsignal-engine`) today; company Windows VPS for MT5-backed data |
| Host agent / scheduler | `mt5/*.py` | Account-bound read-only observation, scheduler, Demo/notification bridge (send gates off) | macOS owner install, or the Windows VPS |
| MQL5 EAs | `mt5/*.mq5`, `*.ex5`, `ea-manifest.sha256` | Read-only reference export, candles, marks, notifier, trader (manifest-verified) | Dedicated MT5 terminals |
| Windows package | `launcher/windows` | Install, configure, start/stop, backup, recover, rollback, validators | Company VPS |
| macOS package | `launcher/macos` | Owner's personal app, panel and launcher | Owner's Mac only |
| Docs / phase records | `docs`, `prompts`, `CURRENT_PHASE.md` | Specifications, runbooks, acceptance evidence | — |

Data flow: browser → web BFF (server-side) → engine over HTTPS with
`Authorization: Bearer <service token>` → providers (Binance/vendor by
default; MT5 reference only after broker certification) and the account host.

## 3. Requirements (*Reference*)

- Windows VPS: Windows x64, Python 3.12 x64 (`py -3.12`), Git, PowerShell 5.1+,
  NTFS, one dedicated interactive Windows account that stays logged in for MT5,
  managed HTTPS reverse proxy, firewall, backup storage, credential vault.
- Build/test workstation (any OS): Node 22, pnpm 11.11, Python 3.12.
- External accounts: GitHub access, Vercel project access (owner), broker
  Demo logins entered interactively by IT, optional vendor/LLM API keys.

## 4. Install and operate the Windows VPS (*Run*)

The executable runbook is [`P5_WINDOWS_INSTALL.md`](P5_WINDOWS_INSTALL.md).
Follow it in this order, using the release checkout from section 1 as
`C:\VictoryAI-Source`:

1. [Host preparation](P5_WINDOWS_INSTALL.md#host-preparation) — `Install`,
   `Configure` (prompts for the service token; DPAPI-stored), `Start`, `Status`.
2. [Dedicated MT5 installation](P5_WINDOWS_INSTALL.md#dedicated-mt5-installation-and-owner-sessions)
   — two separate portable terminals: `Reference` (data only) and `P4XHost`
   (account host). Never reuse a trading terminal or copy a signed-in profile.
3. [Read-only terminal and source configuration](P5_WINDOWS_INSTALL.md#read-only-terminal-and-source-configuration)
   — keep `VSIGNAL_CROSS_ASSET_SOURCE=VENDOR` until broker evidence passes.
4. [Shutdown, backup, recovery and rollback](P5_WINDOWS_INSTALL.md#shutdown-backup-recovery-and-rollback).

Lifecycle commands (all `-Root C:\VictoryAI`): `Install`, `Configure`,
`Start`, `Stop` (revokes grants first), `Status`, `Backup` (stopped only,
SHA-256 sidecar), `Recover`, `Rollback -Backup <zip>`. `PrepareAuthorizedDemo`,
`PrepareAuthorizedMobile` and `PairMobile` are owner-approval actions — IT must
not run them on its own initiative.

Validate configuration before every `Configure`:

```powershell
$env:PYTHONPATH = "$release\services\engine;$release"
& "$release\.venv\Scripts\python.exe" "$release\launcher\windows\validate_config.py" C:\VictoryAI\settings.review.json
```

Database: the platform SQLite database and workspaces are created under
`C:\VictoryAI\state` on first start; `Recover` refuses to create a missing
database. The optional research PostgreSQL (`DATABASE_URL`) is not needed for
the VPS runtime. Backups contain state, approvals, database, reference cache and
DPAPI-wrapped secrets; store them in IT's private backup storage only.

## 5. Environment and secrets (*Reference*)

Windows settings live in `C:\VictoryAI\settings.json` (template
`launcher/windows/settings.example.json`, validated by `validate_config.py`,
unknown keys refused). Engine/web examples: `.env.example`,
`apps/web/.env.example` (never loaded automatically).

| Setting | Where | Required | Default / rule |
|---|---|---|---|
| `VSIGNAL_ENGINE_BASE_URL` | Vercel web (server-only) | Yes | HTTPS engine URL, or loopback in development |
| `VSIGNAL_SERVICE_API_TOKEN` | Vercel web secret **and** VPS (`Configure`, DPAPI) | Yes once the engine is remote | ≥ 32 random bytes; never `NEXT_PUBLIC_`, JSON, Git, logs or command lines |
| `VSIGNAL_CROSS_ASSET_SOURCE` | VPS settings | No | `VENDOR`; `MT5_REFERENCE` only after certification |
| `VSIGNAL_PLATFORM_ENABLED` / `_SYNTHETIC` | VPS settings | Yes | explicit `true`/`false`; company runtime must be `SYNTHETIC=false` |
| `VSIGNAL_PLATFORM_DB` / `_WORKSPACES` | VPS settings | Yes | absolute paths under `C:\VictoryAI\state` |
| `VSIGNAL_MT5_REFERENCE_*` | VPS settings | Only for MT5 data | terminal, files, cache, login, server, symbols and the three reviewed proofs |
| `VSIGNAL_MT5_DEMO_*`, `VSIGNAL_WINDOWS_SESSIONS`, `VSIGNAL_WINDOWS_POLICY_TEMPLATE`, `VSIGNAL_WINDOWS_NTP_SERVER` | VPS settings | Only with an enabled agent | account binding must be complete; sessions `false` by default |
| Vendor/LLM keys (`TWELVE_DATA_API_KEY`, `FMP_API_KEY`, `ALPHA_VANTAGE_API_KEY`, `MASSIVE_API_KEY`, `GEMINI_API_KEY`, `OPENAI_API_KEY`, `CTRADER_*`) | Vercel engine secrets; VPS: DPAPI via `Configure -ProviderSecrets` | Optional | absent ⇒ that provider reports unavailable; Alpha Vantage news needs a premium plan |
| `AI_PROVIDER` | engine; VPS `settings.json` (allow-listed) | No | unset ⇒ `GEMINI` (`gemini-3.5-flash-lite`, fallback `gemini-3.8-flash`); `OPENAI` selects OpenAI |
| `BINANCE_BASE_URL` | engine; VPS `settings.json` (two official hosts only) | No | `https://api.binance.com`; use `https://data-api.binance.vision` where the network blocks the former |
| `VSIGNAL_HISTORY_SIGNING_KEY` | engine secret; VPS: DPAPI | Yes for AI Explanation, Chart Review capture and History | ≥ 32 bytes (`openssl rand -hex 32`), unique per deployment; absent ⇒ no snapshot/capture tokens, so AI Explanation and Save to History are unavailable |
| `DATABASE_URL` | engine secret; VPS: DPAPI, company PostgreSQL | Yes for History | PostgreSQL URL, strictly parsed (`sslmode=require`/`verify-full` unless loopback; no host/port/dbname/options overrides); schema at `alembic` head (section 12b); absent or behind ⇒ History answers 503 `HISTORY_UNAVAILABLE` |
| `VSIGNAL_FORWARD_ANALYTICS_EXPOSED`, `VSIGNAL_PERFORMANCE_UI_ENABLED` | engine / web | No | `false`; public Signal Performance stays disabled |

Secret ownership: IT owns the VPS account, DPAPI secrets, certificates, vault,
broker Demo credentials it enters interactively, and the agent credential.
The owner owns Vercel, GitHub, the personal Mac and every authorization
password. A secret is never shared between the Mac and the VPS — this includes the
signing key and the History database. The Mac's own provider, signing-key and
Postgres.app History setup is in
[`launcher/macos/README.md`](../launcher/macos/README.md#local-providers-and-history-storage).

## 6. HTTPS, firewall and Vercel (*Run, owner + IT*)

1. Engine listens on loopback `127.0.0.1:8018`; only the managed HTTPS proxy
   may reach it. MT5 terminals, data files, the database and backups are never
   exposed.
2. IT gives the owner the HTTPS engine URL; the owner sets it and the same
   service token as server-only Vercel environment variables of `vsignal-web`.
3. Probe: `GET https://<engine>/health` → `{"status":"ok"}`; an `/api/v1/...`
   request without the bearer token must return `401 SERVICE_UNAUTHORIZED`.

## 7. Release controls — merge equals deployment (*Reference, mandatory*)

**Update 1 Dec 2026:** PR #116 was merged as `7c803f3` and deployed
(30 Nov 07:25 UTC); PR #117 followed as `5b3e1e8` (30 Nov 07:40 UTC, current
production until 1 Dec); PR #118 followed as `773a8f9` (1 Dec 07:06 UTC, current
production). The `81df10c` tables and the pre-merge checklist below are the
record of that release; the rule itself still holds for every later PR —
**any merge to `main` is a production deployment**. Instant-rollback target for
the next release: the `773a8f9` deployments
(`vsignal-2rmu9wgxt-viqahhs-projects.vercel.app`,
`vsignal-engine-fwmjy4ml0-viqahhs-projects.vercel.app`). A database migration
is **not** applied by a deployment and is not undone by a rollback (section 12b).

Verified 30 Nov 2026: the Vercel GitHub integration builds a **Preview** for
every pushed commit (both projects) and a **Production** deployment for every
commit on `main` (`81df10c` reached Production for `vsignal-web` and
`vsignal-engine` on 27 Nov). `main` has no branch protection. GitHub Actions
CI is manual-only (`workflow_dispatch`) while billing is blocked, so nothing
checks a merge automatically.

Production state verified 30 Nov 2026 (read-only requests to the public
domains and GitHub deployment records; Vercel environment variables could not
be read because no Vercel session or CLI was available — the owner must
confirm them in the dashboard):

| Item | `vsignal-web` | `vsignal-engine` |
|---|---|---|
| Current production (commit `81df10c`, 27 Nov 17:05 UTC) | `vsignal-npsay340i-viqahhs-projects.vercel.app` | `vsignal-engine-mj49ehhav-viqahhs-projects.vercel.app` |
| Previous production (`f7b7173`) | `vsignal-nnfmp1mhi-viqahhs-projects.vercel.app` | `vsignal-engine-p9r3fsq9l-viqahhs-projects.vercel.app` |
| Public domain | `vsignal-web.vercel.app` | `vsignal-engine.vercel.app` |
| Observed | `/` 200; `/account`, `/gold`, `/performance` 404 (platform and public performance off) | `/health` 200; `/api/platform/*` 404 (platform off); performance API 404 (not exposed); catalog providers only Twelve Data, FMP, cTrader (no `MT5_REFERENCE`); Windows routes 404 |

Rollback target after the merge deploys: promote the `81df10c` deployments
above (Vercel → Deployments → Instant Rollback).

Therefore **merging PR #116 deploys it to production**. That is acceptable
only because every capability added since `81df10c` is off by default:
source `VENDOR`, Windows routes 404 unless `os.name == "nt"` and enabled,
service token optional, platform inert unless enabled, all send gates
`False`, public performance disabled. Before merging, the owner must:

1. confirm in Vercel that neither project sets `VSIGNAL_CROSS_ASSET_SOURCE`,
   `VSIGNAL_WINDOWS_*`, `VSIGNAL_PLATFORM_SYNTHETIC=true` or public
   performance flags, and record the current production deployment for
   instant rollback;
2. either accept the automatic production deployment of the merge commit, or
   temporarily disable production auto-deploy (Vercel → Project → Git) and
   promote manually after a Preview check;
3. after deployment, verify `/health`, Analysis, Signal AI, Scanner, History,
   Chart Review and the Account sign-in on production; roll back in Vercel if
   any regresses.

## 8. Owner-only controls (*Reference*)

- **Demo Trading**: requires the owner's password, a current reviewed broker
  policy, one live bound host, the independent cutoff lease and a separately
  derived Demo-only build. Starts paused; Stop/expiry/cutoff loss revoke.
  No real-money trading exists. IT never prepares or resumes it.
- **Smart Alerts**: pairing and alert recording work without sending. Sending
  needs its own owner approval, review ID and derived build; quota, expiry and
  revocation are enforced by engine, host and EA. See
  [Smart Alerts on Windows](P5_WINDOWS_INSTALL.md#separately-reviewed-smart-alerts-on-windows).
- **Broker evidence**: product, clock/DST, session and exceptional-closure
  proofs plus data rights are supplied by the broker/owner and validated with
  `review_broker.py` and `validate_config.py --live-reference`
  ([runbook](P5_WINDOWS_INSTALL.md#read-only-terminal-and-source-configuration),
  [current status](P5_ACCEPTANCE_MATRIX.md)). Unsupported markets, MT5 D1 and
  Dupoin H1 stay `UNAVAILABLE`.

## 9. macOS independence (*Reference, mandatory*)

The owner's Mac install is a separate deployment with its own state,
credentials, grants and release history; it binds to `127.0.0.1` only and
keeps running when the VPS is offline, restarted, upgraded or transferred.
IT never touches it. Criteria and evidence:
[independent operation](P5_WINDOWS_HANDOVER.md#mandatory-handover-acceptance-independent-macos-and-windows-operation).

## 10. Health and troubleshooting (*Run*)

| Symptom | Check |
|---|---|
| Service down | `vsignal.ps1 -Action Status`; `GET /health`; Scheduled Task history |
| `401/503 SERVICE_*` | token missing, < 32 bytes or different between Vercel and VPS |
| Market `UNAVAILABLE` | expected without certified evidence; `GET /api/v1/cross-assets/reference-health` names the reason |
| `STALE` data | provider outage or closed session; never forced; recovers on the next fresh bar |
| Scheduler halted | crash-loop halt; inspect logs, then `Recover` (explicit `--confirm` gate) |
| Upgrade failed | `Stop`, `Rollback -Backup <zip>`, verify, `Start` |

## 11. IT acceptance checklist

- [ ] Exact release SHA checked out, clean; `Install` completed; send gates printed `False`.
- [ ] `validate_config.py` VALID for the company settings; source `VENDOR`.
- [ ] `Configure -ProviderSecrets` stored the company secrets; `Status` lists their names only; no secret in `settings.json`, logs or history.
- [ ] `MigrateHistory -Database <host:port/db>` printed `MIGRATED` with `after` = `head` = `0007_history_analysis_v3_type` on the company PostgreSQL (backup taken first).
- [ ] With a provider secret removed (`-`) and the same name set as a machine variable, the engine reports that provider unavailable (fail-closed).
- [ ] Through the VPS engine: Analysis, Signal AI (incl. AI Explanation), Scanner, Chart Review, History save/list/retrieve and Gold Monitor work.
- [ ] Two dedicated portable terminals; Algo Trading off on the reference terminal.
- [ ] HTTPS `/health` OK; unauthenticated `/api/v1` returns 401.
- [ ] `Start` → `Stop` → `Backup` (hash recorded) → `Recover` → `Rollback` → `Start` observed.
- [ ] Reboot: tasks start in order; cutoff lease before agent; no grant survives.
- [ ] VPS stopped while the owner confirms the Mac keeps monitoring.
- [ ] Vercel production env reviewed (section 7) before any merge.
- [ ] Results recorded in [the acceptance record](P5_WINDOWS_INSTALL.md#acceptance-record) with masked logins.

## 11a. Brand assets (*Reference*)

Extracted from the owner's original logo (background, waves and glow
removed): `apps/web/public/brand/victory-ai-logo.png` (sidebar and sign-in
lockup), `apps/web/public/brand/victory-ai-emblem.png` (mobile header),
`apps/web/app/icon.png` and `apple-icon.png` (browser), the macOS app icon
`launcher/macos/VSignal.app/Contents/Resources/VictoryAI.icns`, and
`launcher/windows/VictoryAI.ico`. The Windows package registers Scheduled
Tasks and creates no shortcut, so the `.ico` is supplied for any shortcut IT
creates. The owner's installed Mac app keeps its current icon until an
owner-approved runtime refresh.

## 12. Known limitations and external dependencies

- Native Windows execution has never run (no Windows runner; Actions billing
  blocked): every Windows behaviour is **UNVERIFIED**.
- No MT5 instrument/timeframe is certified; broker evidence is outstanding.
- Company VPS, HTTPS, firewall, secrets and data rights are outstanding.
- Demo execution and handset notification delivery on Windows need owner UAT.
- P4 24-hour soak is DEFERRED until the VPS is accepted.
- The VPS engine's provider secrets, signing key and company History database
  (`Configure -ProviderSecrets`, `MigrateHistory`; see
  [the runbook](P5_WINDOWS_INSTALL.md#provider-secrets-and-the-history-database))
  are verified only off Windows: the validator, an engine-configuration probe
  and the macOS/Linux test suite. The PowerShell steps have never run on
  Windows. Keep the web app's `VSIGNAL_ENGINE_BASE_URL` on the Vercel engine
  until the checklist items in section 11 pass on the VPS.
- Residual advisory: `zod` 3.x memory-exhaustion advisory (fix only in 4.x).
  Mitigated server-side: every BFF route that validates an untrusted request
  body with zod now reads it through the bounded streaming reader first
  (16 KB for cross-asset analysis requests, 1 MB for snapshot artifacts and
  History's existing bounds) and answers 413 before zod runs; the platform and
  local Gold proxies do not use zod and already refuse bodies over 8 KB / 4 KB. Track a
  zod 4 migration separately.

## 12b. History database migrations — production (*Run, owner approval required*)

Vercel deployments never run migrations; `alembic` is applied by hand, and only
with the owner's explicit approval. Background: the application saves
Signal AI crypto analyses as `ANALYSIS_V3`, but up to `0006` the
`ck_history_entries_artifact_type` CHECK did not admit it, so those saves failed
with 503 `HISTORY_UNAVAILABLE`. Migration `0007_history_analysis_v3_type` widens
the CHECK; it changes nothing else.

**Applied to production, 1 Dec 2026 (owner-approved).**
- **Identity:** Vercel `vsignal-engine` (Production and Preview) uses Neon store
  `neon-coral-candle` = project `small-block-31186022`, Singapore, Free plan.
  Its only production branch is `main` (`br-curly-pine-b321sgtq`), default,
  endpoint `ep-billowing-sun-b3i54i2v`, database `neondb`.
- **Starting state:** revision `0004_d163b_cross_asset_history` — `0005` and
  `0006` had never been applied, so US100 History saves were also failing. 7 History
  rows, no notes, no forward tables.
- **Backup:** branch `backup-pre-0005-0007-20261201` (`br-long-recipe-b3e9jnjn`,
  endpoint `ep-little-tooth-b3xjgf1r`, never expires), created 1 Dec 07:04 UTC.
  Verified identical to production: same revision, same 7 rows, same content
  fingerprint `afc7a1430c16be646c53dc7f5f6376b9`.
- **Rehearsal:** on `test-migration-0007-20261201` (`br-restless-scene-b3kex1ux`,
  child of the backup, auto-deletes after 1 day), the full `0004`→`0007` chain
  passed with every check below.
- **Release:** PR #118 merged at head `2d8ec65` as `773a8f9` (07:05:45 UTC);
  both Vercel production deployments succeeded.
- **Migration:** run 07:09:05–07:09:09 UTC on the direct endpoint, with
  `lock_timeout=5s` and `statement_timeout=60s`. A guard refused to start unless
  the branch was `br-curly-pine-b321sgtq` at `0004`.
- **Result:**
  - revision `0007_history_analysis_v3_type`;
  - `ANALYSIS_V3` and `US100` admitted;
  - the 3 forward tables created, empty, with 3 append-only triggers;
  - 0 unvalidated constraints;
  - the original 7 rows unchanged (same fingerprint).
- **Smoke test (owner-approved):** one BNBUSDT M30 Signal AI analysis was saved
  as `ANALYSIS_V3` (`edb37a51-793d-4a96-bb79-01add58f57a6`, 200), then listed
  and retrieved; the retrieved artifact is identical to the generated one. Production
  now holds 8 History rows.
- **Unchanged:** forward tracking, public performance, MT5 reference data,
  platform and execution gates stay disabled; no engine variable sets them.

The procedure below is the one that was used; keep it for future migrations.

**1. Read-only verification (safe to run any time).** Use a read-only role, or
the owner's connection, with the session forced read-only. It writes nothing:

```bash
psql "$NEON_DATABASE_URL" -v ON_ERROR_STOP=1 <<'SQL'
SET default_transaction_read_only = on;
SELECT version_num FROM alembic_version;
SELECT pg_get_constraintdef(oid) FROM pg_constraint
 WHERE conname = 'ck_history_entries_artifact_type';
SELECT artifact_type, count(*) FROM history_entries GROUP BY 1 ORDER BY 1;
SQL
```

The defect is present when `version_num` is `0006_a11b_forward_tracking` (or
older) and the constraint text lacks `'ANALYSIS_V3'`. After `0007` the version
is `0007_history_analysis_v3_type` and the text lists `'ANALYSIS_V3'`. Do not
confirm it by saving a History entry in production.

**2. Backup (mandatory).** Immediately before migrating, create a Neon branch
of the production branch (Neon console → Branches → *Create branch*, from
*now*) and record its name and timestamp; keep it until the release is
accepted. A `pg_dump --format=custom` of the database is an acceptable
alternative.

**3. Compatibility checks.**
- Run the read-only check above. It must show exactly `0006` (or `0007`
  already applied ⇒ stop, nothing to do).
- Migrate from the approved `main` commit that contains `0007`, using the
  **direct (non-`-pooler`) Neon host**, so the DDL does not pass through PgBouncer.
- `0007` is additive. Older and newer application code both work with the
  wider constraint, so code and migration can be released in either order, and
  every existing row stays valid.
- Cost: PostgreSQL takes an `ACCESS EXCLUSIVE` lock on `history_entries` while it
  re-validates existing rows. On a small table this is sub-second. History reads
  and writes wait for that moment; nothing else is affected.

**4. Apply** (one transaction; a failure leaves the database unchanged):

```bash
cd services/engine
DATABASE_URL="$NEON_DIRECT_URL" ./.venv/bin/python -m alembic upgrade 0007_history_analysis_v3_type
DATABASE_URL="$NEON_DIRECT_URL" ./.venv/bin/python -m alembic current   # 0007_history_analysis_v3_type (head)
```

Re-run step 1, then save one crypto Signal AI analysis to History in
production only with the owner's approval.

**5. Rollback limitations.**
- A Vercel rollback does **not** undo the migration. The wider constraint is
  harmless to older code, so leaving it in place is the normal rollback.
- `alembic downgrade 0006_a11b_forward_tracking` succeeds only while no
  `ANALYSIS_V3` row exists. After the first save it fails by design: History is
  append-only, and rows are never deleted to make a downgrade pass.
- Restoring the Neon backup branch also discards every History entry saved
  after the backup. Use it only for a failed migration, never for a code rollback.

## 13. Maintenance and ownership transfer

- Upgrades: `Stop` → `Backup` → checkout new exact SHA → `Install` → verify →
  `Start`; keep the previous backup for `Rollback`.
- Logs, caches and the reference cache are bounded by the runtime (log trim,
  500 bars per pair); backups are not pruned automatically — IT sets retention.
- Transferring the VPS transfers only Windows-side credentials, state and
  backups; rotate the service token (`Configure -RotateSecrets`) and update
  Vercel. The owner's Mac and its accounts are never part of a transfer.
- Reproduce the release checks from a clean checkout (results in section 14):

```bash
cd services/engine && python3.12 -m venv .venv && ./.venv/bin/pip install -e ".[dev,ml]"
PYTHONPATH="$PWD:$PWD/../.." ./.venv/bin/python -m pytest -q              # engine suite
cd ../.. && PYTHONPATH="$PWD/services/engine:$PWD" services/engine/.venv/bin/python -m pytest -q tests/mt5 launcher/macos/tests launcher/windows
cd apps/web && pnpm install --frozen-lockfile && pnpm lint && pnpm typecheck && pnpm test:run && pnpm build
pnpm exec playwright test                                   # fixture journeys
VSIGNAL_PYTHON="$PWD/../../services/engine/.venv/bin/python" pnpm exec playwright test -c playwright.platform.config.ts
```

  The engine tests need the repository root on `PYTHONPATH` (they import
  `mt5`). Frozen research suites additionally require their exact pinned ML
  versions and a real Git checkout; they are research evidence, not runtime.

## 14. P6 acceptance matrix — 30 Nov 2026

Statuses: PASS, FAIL, BLOCKED, UNVERIFIED, DEFERRED. Every result below
was measured on 30 Nov 2026 in a clean `git archive` copy of the candidate
with dependencies installed from the manifests (`pnpm install
--frozen-lockfile`, `pip install -e ".[dev,ml]"`), not in a developer
checkout. Fixture and synthetic results are labelled as such.

| Area | Status | Evidence and limit |
|---|---|---|
| Security: production web dependencies | PASS (after fix) | `next` 16.3.4 had 3 critical unauthenticated RCE, SSRF, Server Actions DoS and cache-disclosure advisories; upgraded to patch release `next`/`eslint-config-next` 16.4.6 and pinned `source-map-js` 1.2.2. `pnpm audit --prod` now reports only zod (see limitations). |
| Security: secrets and exposure | PASS | No credentials, keys, databases, broker state or private evidence tracked; client bundle contains no server-only variable, token or engine URL; no `NEXT_PUBLIC_` use; no CORS (server-to-server only); Demo login masked in docs. Python runtime pins: no advisories except `pytest` (dev/test only) and the venv's own `pip`. |
| Security: auth, sessions, isolation, Windows routes | PASS (local) | Hashed 12 h revocable sessions; platform inert unless enabled, loopback-guarded, principal-authenticated; Windows routes 404 unless Windows and enabled; cross-account isolation journeys pass (below). |
| Engine regression (clean env) | PASS | 7,204 passed, 318 skipped. The 13 failures are all in research reproducibility suites and fail identically on released `main` (which fails 24): frozen ML pins require numpy 2.5.3 (resolved 2.5.5), one audit requires a real `.git`. None is product runtime. |
| Stale tests (11 engine + 9 web) | PASS (after fix) | Each checked against released `main` and the accepted English/behaviour commits (`1ba3bf8`, `17b4b24`, `3beddcf`, `3522bcb`, `8acf51d`, `182f6fd`); only expectations changed, no safety assertion weakened. One real copy defect fixed: the planned-loss refusal still said `selip`/`komisi`. |
| Host, scheduler and launchers | PASS | 469 passed (scheduler, bridge, agent, multi-broker, macOS launcher, Windows launcher); MT5 static source checks pass; Python compiles. |
| Web lint, typecheck, unit, production build | PASS | ESLint 0 errors (2 errors fixed, 1 pre-existing warning); `tsc` clean; 862/862 unit tests; default `next build` succeeds from the clean copy. |
| Browser journeys — fixture suite | PASS (fixtures) | 97/97: Analysis, Signal AI, Scanner, History, Chart Review, Performance boundary/accessibility/showcase, keyboard and responsive widths, against a stub engine. |
| Browser journeys — real engine, synthetic deployment | PASS (synthetic) | 13/13 after repairing selectors left in Indonesian: registration/sign-in/out, wrong password, two-tenant isolation, invalid/no session, host enrollment and observation, simulated entry with SL/TP, kill switch and host revocation, risk/profile/limits, settings persistence, Smart Alerts recording/read state with send refused, MT5 Mobile prepare without sending, multi-broker separation, reconciled Demo ticket, all widths and keyboard. Synthetic market data; no broker. |
| macOS desktop integration | PASS (static) | Panel compiles with the project's `swiftc` command; launcher tests pass; installed app and runtime untouched. |
| EA manifest and send gates | PASS | 10/10 manifest entries verify; every Demo, mobile, host, capture and export gate `False`, review IDs empty. |
| Reliability (restart, expiry, revocation, recovery, bounded growth) | PASS (local tests) | Covered by the engine and host suites above (scheduler crash-loop halt, restart revocation, cutoff lease, cache/log bounds, backup/rollback validators); not observed on Windows. |
| Market-data integrity | PASS | Defaults `VENDOR`/Binance unchanged; MT5 reference rules, closures, minimum history and cache tests pass; no source switched; Dupoin H1 and MT5 D1 `UNAVAILABLE`. |
| Ruff (engine) | PASS (no new debt) | 98 findings with Ruff 0.17.6 vs 94 on `main`; the 4 extra are import-order differences from the newer Ruff a clean install resolves (Ruff 0.16.6 used by the project reports none). Remaining findings are pre-existing line-length debt. |
| macOS/Windows independence | PASS (macOS) / UNVERIFIED (live) | P5 mandatory criteria preserved; VPS-offline check needs the live VPS. |
| Native Windows (PowerShell, tasks, ACL, DPAPI, lifecycle) | UNVERIFIED | No Windows runner; PowerShell not available here; Actions billing blocked and not rerun. |
| MT5 broker certification | BLOCKED | No broker-reviewed evidence; see `P5_ACCEPTANCE_MATRIX.md`. |
| Company VPS deployment | BLOCKED | Infrastructure not provided. |
| Demo execution and handset notifications on Windows | UNVERIFIED | Need owner-approved native UAT. |
| P4 24-hour soak | DEFERRED | Starts after VPS acceptance. |
| Final closeout: Gold Monitor polish | PASS | "Manual settings" label; "Effective trading values" shows M15 SL/TP and lot size left, H1 right, gold vertical divider (stacked with a separator on phones); Risk : Reward removed from that summary only; RR buttons still recalculate TP. Unit tests and an isolated synthetic browser check. |
| Final closeout: branding | PASS | Transparent emblem and lockup assets; sidebar lockup, emblem-only mobile header, sign-in/registration lockup, favicon, Apple icon, macOS `.icns`, Windows `.ico`. Sharp at 1x/2x; images carry accessible names. The app has no collapsed sidebar mode. |
| Final closeout: zod mitigation | PASS | Bounded body reads before zod on the three remaining routes; regression test (413, no upstream call). |
| Final closeout: production controls | PASS (black-box) / owner check required | Deployment IDs and rollback targets recorded (section 7); production behaviour confirms every unverified capability is off. Vercel environment values not read (no session). |
| Final closeout checks | PASS | Web unit 863/863, typecheck, ESLint 0 errors, production build, `next` 16.4.6 in lockfile, audit only zod. Full P6 suites not repeated (unchanged code). |

Verdicts: **IT review — READY.** **Staging (company VPS) — READY TO
ATTEMPT**, blocked only on IT infrastructure; acceptance requires the
checklist above. **Merge — CONDITIONALLY READY**, after the owner's explicit
approval and the Vercel controls in section 7. **Production deployment of
MT5/Windows capabilities — NOT READY** until native Windows acceptance and
broker certification pass.
