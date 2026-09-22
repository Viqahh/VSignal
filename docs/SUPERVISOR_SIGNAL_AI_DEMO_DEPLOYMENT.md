# Supervisor Signal AI Demo — Deployment (D128)

**Status: DEPLOYED and verified.** Both projects are live on Vercel and
publicly reachable without a Vercel login.

`D128_DEPLOYMENT_STATUS = DEPLOYED`

| | |
| --- | --- |
| Deployed SHA | `9e6b85987b4ef94420c8ebad9cbfb681a489ce3d` (+ the deployment-only region fix that follows it) |
| Vercel account / team | `viqahh` / `viqahhs-projects` (Hobby) |
| Engine production URL | <https://vsignal-engine.vercel.app> |
| Web production URL | <https://vsignal-web.vercel.app> |
| **Supervisor demo URL** | **<https://vsignal-web.vercel.app/signal-ai>** |

Both are **permanent** production aliases, not temporary preview links.

## 1. Purpose

Make the accepted A9 multi-strategy Signal AI genuinely testable by the
supervisor through a public web URL, by adding a new sibling
supervisor-demo surface (`/signal-ai`) over the accepted v3 analysis
boundary, and by deploying the FastAPI engine and the Next.js frontend
to Vercel.

This is **not** A10. No Historical Signal Evaluation v2 runtime was
started, designed, or deployed. **A10 remains `UNLOCKED / NEXT` and not
started.**

## 2. Accepted basis

This demo exposes the already-accepted A9 product contract; it changes
none of it.

- **A9 — Multi-Strategy Engine + Deterministic AUTO Router = `DONE /
  ACCEPTED`** (A9A D119, A9B D122, A9C D127).
- Accepted engine boundary: `GET /api/v3/analysis/{symbol}` with the
  required query inputs `timeframe`, `trading_style`,
  `strategy_family`.
- Accepted selection universe: four symbols (`BTCUSDT`/`ETHUSDT`/
  `BNBUSDT`/`SOLUSDT`), seven timeframes (`M1`/`M5`/`M15`/`M30`/`H1`/
  `H4`/`D1`), four trading styles (`SCALPING`/`DAY_TRADE`/`SWING`/
  `POSITION`), six strategy families (`AUTO`/`TREND_FOLLOWING`/
  `MEAN_REVERSION`/`BREAKOUT`/`NEWS`/`SYSTEMATIC_QUANT`). `TradingStyle`
  is independent of timeframe and there is no compatibility matrix.
- Accepted version identities, unchanged: `features-v0.2`,
  `trend-following-v0.1`, `mean-reversion-v0.1`, `breakout-v0.1`,
  `news-event-response-v0.1`, `systematic-quant-rules-v0.1`,
  `auto-router-v0.1`, `risk-v0.3`, `decision-support-analysis-v0.3`.

D128 introduced **no** new version identity and changed **no** engine
strategy/risk/NEWS/router/analysis semantics.

## 3. Architecture

```
browser
  -> Vercel Next.js app  (project: vsignal-web,    root: apps/web)
       same-origin BFF:  GET /api/v3/analysis/[symbol]
  -> Vercel FastAPI app  (project: vsignal-engine, root: services/engine)
       accepted boundary: GET /api/v3/analysis/{symbol}
  -> Binance public market data + reference quote
  -> Alpha Vantage NEWS_SENTIMENT (only for NEWS/AUTO requests)
```

The browser never calls the FastAPI engine directly and never learns the
engine origin. The BFF is the single validation/sanitization boundary:
it validates `symbol`/`timeframe`/`trading_style`/`strategy_family`
against the accepted domain **before** any upstream fetch, forwards
exactly those four canonical values and nothing else, validates the
upstream response against a strict v3 schema, and sanitizes upstream
errors.

The v3 artifact is deliberately **not** wired to the accepted v1
Explanation / History / Chart Review surfaces — their contracts are v1
artifacts and compatibility with the v3 artifact has not been proven. A
v3 artifact is never forced through a v1 schema, and no History capture
token is forwarded on the v3 route.

## 4. Vercel projects

| Project | Root directory | Contains |
| --- | --- | --- |
| `vsignal-engine` | `services/engine` | the accepted FastAPI app |
| `vsignal-web` | `apps/web` | the Next.js app + same-origin BFF |

Target Vercel team: `viqahhs-projects`.

Both projects exist and are deployed. Engine framework preset: `FastAPI`
(auto-detected); project root `.` relative to each linked directory.

### Engine deployment configuration

`services/engine/pyproject.toml` declares the native Vercel Python
entrypoint:

```toml
[tool.vercel]
entrypoint = "app.main:app"
```

This points Vercel's FastAPI runtime at the **one** canonical, already
accepted application object. There is deliberately **no** second FastAPI
application, **no** duplicated router registration, and **no**
deployment-specific wrapper module. The key is inert outside a Vercel
build, and `app/main.py` runtime behaviour is unchanged.

`requires-python = ">=3.12"` is already declared. If the Vercel build
requires an explicit runtime pin, set the project's Python version to
3.12 in the Vercel project settings — do **not** lower
`requires-python`.

`services/engine/.vercelignore` keeps non-runtime material out of the
production bundle: `research/`, `tests/`, `scripts/`, `alembic/`,
`.venv/`, `.env*`, and build caches. **Protected research is never
deployed as application runtime data** (see §8).

`services/engine/vercel.json` pins the function region:

```json
{ "regions": ["sin1"] }
```

**Why.** The first production deploy landed in Vercel's default `iad1`
(US East) region, and Binance geo-blocks US egress: the engine's own
sanitized error surfaced as
`{"detail":{"code":"MARKET_DATA_UNAVAILABLE","message":"unexpected Binance status (HTTP 451)"}}`.
Redeploying pinned to `sin1` (Singapore) resolved it. This is
deployment-only configuration — it alters no runtime business logic and
no accepted engine semantics. Any future region change must stay outside
Binance-blocked jurisdictions.

No function-duration override proved necessary; the production smoke
completes in ~1.4 s end to end.

Vercel also generated `services/engine/.gitignore` (`.vercel`, `.env*`)
when the project was linked, and a local `.env.local` holding a
short-lived `VERCEL_OIDC_TOKEN`. Both the token file and `.vercel/` are
git-ignored and are never committed.

## 5. Environment variables — NAMES ONLY

No secret value appears in this document, in any tracked file, in
`vercel.json`, or in any command line.

### `vsignal-engine` (server-side only)

| Variable | Required for the demo | Notes |
| --- | --- | --- |
| `ALPHA_VANTAGE_API_KEY` | yes (for `NEWS`/`AUTO`) | **Configured** (Production, `Secret`, value Hidden). Entered by the operator directly in the Vercel dashboard. Never printed, echoed, committed, written into docs, put in a command-line argument, exposed to the web project, or prefixed `NEXT_PUBLIC_`. If it is absent, the engine degrades gracefully: `NEWS`/`AUTO` report `NEWS_PROVIDER_NOT_CONFIGURED` rather than failing with an HTTP error. |
| `GEMINI_API_KEY` | no | Only needed if the legacy Explanation / Chart Review pages must stay functional. **Not** required by `/signal-ai`. |

`DATABASE_URL` and `VSIGNAL_HISTORY_SIGNING_KEY` were deliberately
**not** invented or created for D128 — History is not part of the
supervisor Signal AI demo surface.

### `vsignal-web` (server-side only)

| Variable | Value | Notes |
| --- | --- | --- |
| `VSIGNAL_ENGINE_BASE_URL` | the production `vsignal-engine` HTTPS origin | Server-only. Never exposed through any `NEXT_PUBLIC_*` form. Read at request time inside `lib/server/engineFetch.ts`, never at build time, so `next build` never requires a live engine and no URL is ever baked into a client bundle. In `NODE_ENV=production` a missing value fails closed with a sanitized 503 **before** any fetch — it never silently falls back to `localhost`. |

A mechanical regression (`tests/unit/boundaries.test.ts`) enforces that
`VSIGNAL_ENGINE_BASE_URL` is referenced only from `lib/server/`, that no
`NEXT_PUBLIC_` form of it exists anywhere, and that `GEMINI_API_KEY` is
never referenced in the frontend at all.

## 6. Production verification — PERFORMED

All checks below were executed against the real production deployment.

| Check | Expected | Actual |
| --- | --- | --- |
| `GET https://vsignal-engine.vercel.app/health` | `200`, `{"status":"ok","service":"vsignal-engine"}` | **PASS** — exact payload returned |
| `GET https://vsignal-engine.vercel.app/api/v3/analysis/BTCUSDT?timeframe=H1&trading_style=DAY_TRADE&strategy_family=TREND_FOLLOWING` | `200`, valid `decision-support-analysis-v0.3` | **PASS** — `strategy_analysis.status = AVAILABLE`, `direction = BUY`, score `6`/`8` -> strength `75`, `risk_scenario.status = AVAILABLE`, `routing_audit = null`, `news_evidence = null` |
| `GET https://vsignal-web.vercel.app/signal-ai` | `200`, public page | **PASS** |
| `/signal-ai` exercised with `BTCUSDT` / `H1` / `DAY_TRADE` / `TREND_FOLLOWING` through the BFF | successful v3 analysis | **PASS** — `200` in ~1.4 s; browser run from a clean context rendered `BUY`, requested = selected = `Trend Following`, strength `75 / 100`, disclosure visible |
| unauthenticated public access | reachable without a Vercel login | **PASS** — both production aliases return `200` with no redirect to `vercel.com/sso-api` |

**The deployment smoke is `TREND_FOLLOWING` only.** `NEWS` and `AUTO`
must not be used for the automated production smoke: they would trigger
a live Alpha Vantage request, and D125 already established the accepted
Alpha Vantage integration on exactly one controlled request. The
`TREND_FOLLOWING` smoke may call Binance public market-data and
reference-quote services; it must not call Alpha Vantage.

**Alpha Vantage calls performed by D128's automated smoke: 0.** This is
mechanically evidenced by the smoke response itself: `news_evidence` is
`null` and `routing_audit` is `null`, so neither the NEWS provider nor
the `AUTO` router participated.

**Deployment Protection.** Vercel's SSO protection applies to the
immutable per-deployment URLs (e.g.
`vsignal-engine-3gl7zb14q-viqahhs-projects.vercel.app`), which redirect
to `vercel.com/sso-api`. The **production aliases are public by
default**, so no protection setting had to be weakened — team-wide
security was not touched, and nothing was disabled.

Both supervisor-facing URLs are permanent production aliases.

## 7. What `/signal-ai` shows, and its limitations

Sections rendered: **Market** (symbol, timeframe, trading style, candle
identity/open time, market-data timestamp and provider); **Strategy**
(requested vs selected family, strategy/contract/risk versions, and for
`AUTO` an explicit `Auto selected: <family>` line plus the selection
reason, router version, and NEWS routing status/degradation);
**Signal** (`BUY`/`SELL`/`NO_TRADE` shown prominently, Signal Strength
only when non-null, strategy score with its scale, quality reasons);
**Skenario Risiko** (entry, entry source/time, stop loss, TP1/TP2/TP3
with R multiples, expiry, plan direction — or the real stable
unavailable status); **Berita (NEWS)** (provider status, degradation
state, and event evidence when present).

Deliberate invariants:

- `NO_TRADE` is shown as `NO_TRADE` and is **never** relabeled "HOLD".
- `NEWS` is scoreless by accepted contract. A null
  `strategy_score`/`max_abs_strategy_score`/`signal_strength` is shown
  as an explicit "tidak berlaku" state and is **never** rendered or
  defaulted to `0`.
- Provider news sentiment is never displayed and is never presented as
  the trade direction; the page states that direction comes from the
  post-publication market reaction.
- An unavailable risk scenario shows its actual stable status
  (`UNAVAILABLE_NO_REFERENCE_ENTRY` / `UNAVAILABLE_STRATEGY`); the
  candle close is never substituted as a fabricated reference entry.

Mandatory, non-dismissible disclosure, always visible on the page:

> VSignal adalah decision-support system. Signal dan Signal Strength
> bukan jaminan profit atau probabilitas kemenangan. Evaluasi historis
> akurasi/win rate dipisahkan dari analisis live.

**This demo implies no validated profitability, no guaranteed accuracy,
no autonomous trading, and no global win rate.** Historical
accuracy/win-rate evaluation is A10+ scope and does not exist yet. A
provider or market-data degradation is surfaced honestly as an
unavailable state, never as a silent fallback presented as a result.

## 8. Protected research

Unchanged and untouched by D128:

- `R2C = LOCKED / DO NOT RUN`
- `Phase 12B = LOCKED / DO NOT RUN`
- `2025 MODEL PERFORMANCE = UNCONSUMED`
- `2026 EXTERNAL HOLDOUT = UNTOUCHED`

No protected research artifact was read, modified, or deployed.
`services/engine/research/` is excluded from the engine deployment
bundle by `.vercelignore`, and no production code path under `app/`
imports it.

## 9. NEWS provider production verification — PERFORMED

`ALPHA_VANTAGE_API_KEY` is **configured** on the `vsignal-engine`
Vercel project (Production, type `Secret`, value Hidden — never read,
printed, or passed on a command line), and the engine was redeployed.

### Controlled manual NEWS verification

One NEWS request was issued against the deployed engine
(`BTCUSDT` / `H1` / `DAY_TRADE` / `strategy_family=NEWS`), and one
through the public page. `AUTO` was not run, and the historical D125
smoke was not repeated.

| Check | Result |
| --- | --- |
| `strategy_analysis.status` | `AVAILABLE` (`unavailable_reason = null`) |
| Provider configured? | **Yes** — the state is `NO_FRESH_RELEVANT_NEWS`, a legitimate accepted NEWS reason code, **not** `NEWS_PROVIDER_NOT_CONFIGURED`. The engine cannot report an `AVAILABLE` NEWS analysis without a successful provider fetch, so this proves the key is live and the provider answered. |
| NEWS scoreless | `strategy_score = null`, `max_abs_strategy_score = null`, `signal_strength = null`, `confidence = null` |
| Decision | `strategy_family = NEWS`, `direction = NO_TRADE`, `quality_reasons = ["NO_FRESH_RELEVANT_NEWS"]` |
| Evidence fields | `news_evidence = null` — correct: no fresh relevant event was selected, so no event/evidence is asserted |
| AUTO not used | `routing_audit = null` and `versions.router_version = null` |
| Risk scenario | `AVAILABLE` with a real `BINANCE_SPOT_LAST_TRADE` reference entry; `risk.decision.direction = NO_TRADE`, `risk_reasons = ["SIGNAL_NOT_DIRECTIONAL"]` |
| Provider sentiment used as direction? | **No** — the response contains no sentiment field at all, and the page states direction comes from the post-publication market reaction |
| Versions | `news-event-response-v0.1` / `decision-support-analysis-v0.3` / `risk-v0.3`, unchanged |

The raw provider payload was never exposed (the v3 artifact is the
engine's own sanitized product surface) and the response body was
discarded after the sanitized fields above were extracted.

### Defect found and fixed during this verification

The verification surfaced a **presentation** defect in the demo page
(not in the engine): the NEWS panel reported
`Status penyedia berita: UNAVAILABLE` while the provider was in fact
configured and healthy.

Cause: the v3 artifact carries an explicit `news_status` only inside
`routing_audit`, which exists for `AUTO` requests alone. For a manual
`NEWS` request the page inferred provider availability from the presence
of `news_evidence` — but a healthy provider legitimately returns no
evidence (`NO_FRESH_RELEVANT_NEWS`). Provider status is now derived from
`strategy_analysis.status`, which by the accepted A9C contract cannot be
`AVAILABLE` without a successful provider fetch; `AUTO` still uses the
authoritative `routing_audit.news_status`. A second, minor issue was
fixed alongside it: NEWS reason codes arrive in `quality_reasons` and
rendered verbatim as `No Fresh Relevant News`, so they now fall back to
the NEWS copy map and display safe Indonesian copy.

Presentation only — no engine call, contract, schema, BFF, validation,
routing, or version change, and no accepted A9 semantics touched. Two
regressions were added (a configured provider with no fresh event must
render `AVAILABLE`; a genuinely unconfigured provider must still render
`UNAVAILABLE`). Re-verified in production after redeploy: provider
status renders `AVAILABLE`, direction `NO_TRADE`, Signal Strength shown
as *"Tidak berlaku — strategi NEWS tidak memakai skor."*, no `AUTO`
line, and no raw machine code on the page.

### Root deployment packaging note

`vsignal-web`'s Vercel Root Directory is `apps/web`, so a deploy
initiated from the monorepo root uploads the repository and builds
`apps/web` from it. A root `.vercelignore` therefore excludes
`/services`, `/docs`, `/prompts`, `/reviews`, and `/.github`. Besides
keeping the bundle under Vercel's 100 MB limit, this guarantees the
~717 MB `services/engine/research/` tree — protected R2C / Phase 12B /
2025 / 2026 material — is never uploaded to any deployment.

## 10. Rollback

- **Frontend.** `/signal-ai` is a new sibling surface. Removing it
  removes the demo and leaves the accepted `/`, `/scanner`, `/history`,
  and `/chart-review` pages untouched — D128 changed none of their
  semantics or contracts. In Vercel, roll back by promoting the previous
  `vsignal-web` production deployment.
- **Engine.** D128 changed no engine runtime code. The only engine-side
  changes are deployment configuration (`[tool.vercel] entrypoint` and
  `.vercelignore`), both inert outside a Vercel build. Roll back by
  promoting the previous `vsignal-engine` production deployment; the
  accepted A9 engine behaviour is identical either way.
- **Repository.** Reverting the D128 commit restores the exact accepted
  D127 head, `2141f07cac5d2916b0dd82702b44342c1c7a7c4b`.
- **Secrets.** If a key must be rotated, rotate it at the provider and
  update it in the Vercel project environment. It exists in no tracked
  file, so no repository change is involved.
