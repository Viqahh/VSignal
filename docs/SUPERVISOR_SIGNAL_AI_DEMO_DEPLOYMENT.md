# Supervisor Signal AI Demo — Deployment (D128)

**Status: implementation complete; deployment BLOCKED pending operator
Vercel authentication.** No Vercel project has been created, no
environment variable has been set in Vercel, and no production URL
exists yet. Every URL-shaped field below is deliberately a placeholder
and must be filled in only from a real, verified deployment.

`D128_DEPLOYMENT_STATUS = BLOCKED_PENDING_OPERATOR_VERCEL_AUTH`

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

**Neither project has been created yet** — see §9.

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

No `vercel.json` has been added. If a function-duration override proves
necessary at first deploy, add one that is deployment-only — it must not
alter runtime business logic. The exact schema should be validated
against the installed CLI at that time rather than guessed here.

## 5. Environment variables — NAMES ONLY

No secret value appears in this document, in any tracked file, in
`vercel.json`, or in any command line.

### `vsignal-engine` (server-side only)

| Variable | Required for the demo | Notes |
| --- | --- | --- |
| `ALPHA_VANTAGE_API_KEY` | yes (for `NEWS`/`AUTO`) | Server-side only. Must be entered by the operator directly in the Vercel project's environment settings. Never printed, echoed, committed, written into docs, put in a command-line argument, exposed to the web project, or prefixed `NEXT_PUBLIC_`. If it is absent, the engine degrades gracefully: `NEWS`/`AUTO` report `NEWS_PROVIDER_NOT_CONFIGURED` rather than failing with an HTTP error. |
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

## 6. Production verification — TO BE PERFORMED

None of the following has been run. Each must be executed against a real
deployment and its real result recorded here.

| Check | Expected | Actual |
| --- | --- | --- |
| `GET <ENGINE_URL>/health` | `200`, `{"status":"ok","service":"vsignal-engine"}` | *(not performed)* |
| `GET <ENGINE_URL>/api/v3/analysis/BTCUSDT?timeframe=H1&trading_style=DAY_TRADE&strategy_family=TREND_FOLLOWING` | `200`, a valid `decision-support-analysis-v0.3` body | *(not performed)* |
| `GET <WEB_URL>/signal-ai` | `200`, public page | *(not performed)* |
| `/signal-ai` exercised with `BTCUSDT` / `H1` / `DAY_TRADE` / `TREND_FOLLOWING` through the BFF | successful v3 analysis | *(not performed)* |
| unauthenticated public access to `<WEB_URL>/signal-ai` | reachable without a Vercel login | *(not performed)* |

**The deployment smoke is `TREND_FOLLOWING` only.** `NEWS` and `AUTO`
must not be used for the automated production smoke: they would trigger
a live Alpha Vantage request, and D125 already established the accepted
Alpha Vantage integration on exactly one controlled request. The
`TREND_FOLLOWING` smoke may call Binance public market-data and
reference-quote services; it must not call Alpha Vantage.

**Alpha Vantage calls performed by D128's automated smoke: 0.**

If Vercel Authentication / Deployment Protection blocks public access,
do not disable team-wide security blindly — configure project-level
public production access for `vsignal-web`, or use the supported Vercel
share mechanism, and record in this document whether the resulting URL
is permanent or temporary.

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

## 9. Current blocker

The Vercel CLI is **not installed** on the machine running this task:

```
vercel --version   -> command not found
vercel whoami      -> command not found
```

Authenticating the CLI requires an interactive browser login, which
cannot be performed from this non-interactive session. Per §10/§20 of
the D128 prompt, deployment therefore **stopped before any deploy
attempt**. No project was created, no environment variable was set, no
URL was invented.

### Operator steps to unblock

1. Install the CLI: `npm i -g vercel` (or use `npx vercel`).
2. Authenticate interactively: `vercel login`.
3. Verify identity and team access: `vercel whoami`, then confirm access
   to the `viqahhs-projects` team.
4. Resume D128 deployment from the committed implementation SHA —
   engine first (`services/engine`), then web (`apps/web`) — entering
   `ALPHA_VANTAGE_API_KEY` directly in the Vercel dashboard rather than
   on any command line.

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
