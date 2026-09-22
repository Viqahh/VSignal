VSignal — D128 / SUPERVISOR SIGNAL-AI DEMO + VERCEL DEPLOYMENT

Goal:

Make the accepted A9 multi-strategy Signal AI genuinely testable by the
supervisor through a public web URL, then deploy both the FastAPI engine
and Next.js frontend to Vercel.

This is NOT A10.

Do NOT start Historical Signal Evaluation v2.

============================================================
1. HARD START GATE
============================================================

Expected HEAD exactly:

2141f07cac5d2916b0dd82702b44342c1c7a7c4b

Expected D127 CI run:

35685112543

Before editing:

git status --short
git rev-parse HEAD

Verify CI run 35685112543 belongs to that exact SHA.

Require:

- clean working tree;
- exact HEAD;
- engine = completed / success;
- web = completed / success;
- overall CI = success.

If any condition fails:

STOP.

Do not edit.
Do not deploy.
Do not call external providers.
Report status only.

============================================================
2. CURRENT ACCEPTED STATE
============================================================

A0-A9 = DONE / ACCEPTED.

A9 includes:

AUTO
TREND_FOLLOWING
MEAN_REVERSION
BREAKOUT
NEWS
SYSTEMATIC_QUANT

Accepted v3 engine boundary:

GET /api/v3/analysis/{symbol}

Required query inputs:

timeframe
trading_style
strategy_family

Supported symbols:

BTCUSDT
ETHUSDT
BNBUSDT
SOLUSDT

Supported timeframes:

M1
M5
M15
M30
H1
H4
D1

TradingStyle:

SCALPING
DAY_TRADE
SWING
POSITION

StrategyFamily:

AUTO
TREND_FOLLOWING
MEAN_REVERSION
BREAKOUT
NEWS
SYSTEMATIC_QUANT

A10 = UNLOCKED / NEXT

BUT:

A10 MUST NOT START IN D128.

============================================================
3. IMPORTANT FRONTEND GAP
============================================================

The current frontend is still the accepted older Analysis UI.

It currently:

- selects symbol + old timeframe only;
- uses the old DecisionSupportAnalysis contract;
- calls /api/analysis/{symbol};
- does not expose trading_style;
- does not expose strategy_family;
- does not display requested_strategy_family /
  selected_strategy_family;
- does not expose the full accepted 7-timeframe universe.

Do NOT pretend the existing page already tests A9.

D128 must add a NEW sibling supervisor-demo surface instead of
silently changing the semantics of the accepted legacy page.

============================================================
4. NEW SUPERVISOR DEMO PAGE
============================================================

Create:

/signal-ai

This page is specifically for testing the accepted A9 v3 analysis.

Do not remove or break:

/
 /scanner
 /history
 /chart-review

The new page must be usable on desktop and mobile.

Controls:

Symbol:
- BTC/USDT
- ETH/USDT
- BNB/USDT
- SOL/USDT

Timeframe:
- M1
- M5
- M15
- M30
- H1
- H4
- D1

Trading Style:
- Scalping
- Day Trade
- Swing
- Position

Strategy:
- Auto
- Trend Following
- Mean Reversion
- Breakout
- News
- Systematic Quant

Primary CTA:

"Analisis Signal"

Disable while request is running.

Selection changes must invalidate stale output.

Preserve race-safe AbortController/request-id behavior.

============================================================
5. V3 WEB CONTRACT
============================================================

Add a new frontend v3 contract.

Do NOT weaken validation by casting unknown JSON.

Mirror the accepted engine DecisionSupportAnalysisV3 response.

At minimum validate and render:

symbol
timeframe
trading_style

requested_strategy_family
selected_strategy_family

strategy_analysis.status
strategy_analysis.decision

direction

score
max_abs_score
signal_strength

reason / reason codes where present

AUTO routing audit where present:
- router_version
- selection_reason
- news_status
- news_degradation_reason

market_overview

market_data_as_of

analysis_candle identity/timestamp

risk_scenario.status

risk scenario when available:
- reference entry
- stop loss
- TP1
- TP2
- TP3
- expiry
- strategy identity/version

NEWS evidence/status where present.

Remember:

NEWS is scoreless.

score/max_abs_score/signal_strength may legitimately be null.

Do NOT invent zero values for NEWS.

============================================================
6. SAME-ORIGIN V3 BFF
============================================================

Add a server-side Next.js BFF route for the v3 boundary.

Preferred public browser surface:

GET /api/v3/analysis/[symbol]

The browser must NOT call the FastAPI engine directly.

The BFF reads only:

process.env.VSIGNAL_ENGINE_BASE_URL

server-side.

Never use:

NEXT_PUBLIC_VSIGNAL_ENGINE_BASE_URL

Forward only canonical:

symbol
timeframe
trading_style
strategy_family

to:

{VSIGNAL_ENGINE_BASE_URL}/api/v3/analysis/{symbol}

Preserve sanitized upstream errors.

Do not expose engine secrets.

============================================================
7. DEMO RESULT UX
============================================================

The supervisor should be able to understand the output without reading
raw JSON.

Render clear sections:

A. Market
- symbol
- timeframe
- trading style
- market data timestamp

B. Strategy
- requested strategy
- selected strategy
- strategy version

For AUTO:

explicitly show:

"Auto selected: <selected strategy>"

and the selection reason.

C. Signal

Show prominently:

BUY
SELL
NO_TRADE

Do not relabel NO_TRADE as HOLD.

Show signal strength only when non-null.

Include copy:

"Signal Strength bukan probabilitas kemenangan."

D. Risk Scenario

If AVAILABLE:

Entry
Stop Loss
TP1
TP2
TP3
Expiry

If unavailable:

show the actual stable unavailable state/reason.

E. NEWS

For NEWS/AUTO where applicable:

provider status
event/evidence state
degradation state

Do NOT display provider sentiment as the trade direction.

F. Mandatory disclosure

Visible on the page:

"VSignal adalah decision-support system. Signal dan Signal Strength
bukan jaminan profit atau probabilitas kemenangan. Evaluasi historis
akurasi/win rate dipisahkan dari analisis live."

Do not claim:

- validated profitability;
- guaranteed accuracy;
- autonomous trading;
- global win rate.

============================================================
8. KEEP LEGACY FEATURES SEPARATE
============================================================

Do NOT connect the new v3 artifact to old:

Explanation
History
Chart Review

unless their contracts are explicitly proven compatible.

For D128 supervisor demo, it is acceptable for /signal-ai to contain
only v3 deterministic/multi-strategy analysis.

Do not force a v3 artifact through a v1 schema.

============================================================
9. TESTS
============================================================

Add focused frontend tests proving:

- all 4 symbols available;
- all 7 timeframes available;
- all 4 trading styles available;
- all 6 strategy families available;
- NEWS nullable score semantics accepted;
- AUTO requested != selected is accepted;
- selected strategy is never AUTO;
- BFF query forwarding is exact;
- invalid query rejected before engine fetch;
- malformed engine response rejected;
- loading state;
- stale response cannot overwrite newer selection;
- BUY/SELL/NO_TRADE rendering;
- risk unavailable rendering;
- disclosure present.

Run:

pnpm lint
pnpm typecheck
pnpm test:run
pnpm build

Run the relevant Playwright suite.

Do not touch engine strategy/risk/news semantics.

============================================================
10. VERCEL DEPLOYMENT ARCHITECTURE
============================================================

Use TWO Vercel projects from this monorepo:

1. vsignal-engine
   root:
   services/engine

2. vsignal-web
   root:
   apps/web

Target Vercel team:

viqahhs-projects

Before deployment check:

vercel --version
vercel whoami

If CLI is not authenticated:

STOP before deployment.

Do not fake a deployment.

Report the exact operator action needed.

============================================================
11. VERCEL FASTAPI ENGINE
============================================================

Prepare services/engine for Vercel's supported FastAPI Python runtime.

Prefer the native Vercel custom Python entrypoint configuration rather
than duplicating the FastAPI application.

The canonical app remains:

app.main:app

Use Vercel-supported configuration such as:

[tool.vercel]
entrypoint = "app.main:app"

if that is accepted by the installed/current Vercel CLI.

Do NOT create a second FastAPI application.

Do NOT duplicate router registrations.

Pin/declare a Vercel-supported Python version compatible with:

requires-python >=3.12

if required by deployment.

If using vercel.json for function duration, keep it deployment-only.

Do not alter runtime business logic.

Do not package:

research results
tests
local .env
.git
.venv

into production unnecessarily.

Protected research must never be deployed as application runtime data.

============================================================
12. ENGINE ENVIRONMENT
============================================================

Required for the supervisor Signal AI deployment:

ALPHA_VANTAGE_API_KEY

It is server-side only.

The existing local secret may be used solely to configure the Vercel
project securely.

NEVER:

- print it;
- echo its value;
- place it in a command-line argument visible in history;
- commit it;
- write it into docs;
- write it into vercel.json;
- expose it to the web project;
- prefix it NEXT_PUBLIC_.

If Vercel CLI cannot configure it safely through stdin/environment
without displaying the value:

STOP and ask the operator to enter the secret manually in Vercel.

GEMINI_API_KEY:

may also be configured server-side if the legacy Explanation /
Chart Review pages are intended to remain functional.

It is NOT required by the new /signal-ai v3 page itself.

DATABASE_URL and VSIGNAL_HISTORY_SIGNING_KEY:

do NOT invent or create them merely for D128.

History is not required for the supervisor Signal AI demo.

============================================================
13. DEPLOY ENGINE FIRST
============================================================

Link/create the engine project safely.

Deploy the exact committed code.

Production project:

vsignal-engine

Root:

services/engine

After deployment, capture the production HTTPS origin.

Then verify:

GET <ENGINE_URL>/health

must return 200 and the expected VSignal health payload.

Also perform ONE non-NEWS deployment smoke:

GET /api/v3/analysis/BTCUSDT
  ?timeframe=H1
  &trading_style=DAY_TRADE
  &strategy_family=TREND_FOLLOWING

This smoke may call Binance public market-data/reference-quote services.

It must NOT call Alpha Vantage.

Do NOT run NEWS or AUTO as the deployment smoke.

D125 already established the accepted Alpha Vantage integration.

============================================================
14. WEB VERCEL ENVIRONMENT
============================================================

Production web project:

vsignal-web

Root:

apps/web

Set server-only:

VSIGNAL_ENGINE_BASE_URL=<the production vsignal-engine HTTPS origin>

Never expose it through NEXT_PUBLIC_*.

The existing apps/web/.env.example contract remains server-only.

============================================================
15. DEPLOY WEB
============================================================

Deploy the exact committed web tree to production.

After deployment verify:

GET <WEB_URL>/signal-ai

returns a successful public page.

Then exercise the page/BFF using:

BTCUSDT
H1
DAY_TRADE
TREND_FOLLOWING

Require a successful v3 analysis response.

Do not use NEWS/AUTO for automated production smoke.

============================================================
16. SUPERVISOR ACCESSIBILITY
============================================================

The final URL shared with the supervisor should be:

<WEB_PRODUCTION_URL>/signal-ai

Verify from a plain unauthenticated request that the page is accessible.

If Vercel Authentication / Deployment Protection blocks public access:

do NOT disable team-wide security blindly.

Either:

- configure appropriate project-level public production access; or
- provide the supported Vercel supervisor share mechanism.

Report clearly if the URL is temporary versus permanent.

============================================================
17. DEPLOYMENT DOCUMENTATION
============================================================

Create:

docs/SUPERVISOR_SIGNAL_AI_DEMO_DEPLOYMENT.md

Record:

- purpose;
- accepted A9 basis;
- architecture:
  browser -> Vercel Next.js BFF -> Vercel FastAPI engine;
- Vercel project names;
- root directories;
- required environment VARIABLE NAMES only;
- no secret values;
- production health check;
- production /signal-ai URL;
- exact production smoke used;
- limitations/disclosures;
- rollback notes.

Create:

prompts/OPTION_A_SUPERVISOR_SIGNAL_AI_VERCEL_DEPLOYMENT_PROMPT.md

Save this prompt verbatim.

Append a D128 operational/deployment decision to:

docs/DECISIONS.md

D128 does NOT change:

A9 accepted status.
A10 status remains UNLOCKED / NEXT.

Do not describe D128 as A10.

============================================================
18. PROTECTED RESEARCH
============================================================

Preserve exactly:

R2C = LOCKED / DO NOT RUN
Phase 12B = LOCKED / DO NOT RUN
2025 MODEL PERFORMANCE = UNCONSUMED
2026 EXTERNAL HOLDOUT = UNTOUCHED

Do not read or deploy protected research result artifacts.

============================================================
19. GIT / DEPLOYMENT HYGIENE
============================================================

Never commit:

.env
.env.local
.vercel/
API keys
database credentials
generated secret files

Run:

git diff --check
git status --short

Review all changed files.

Suggested commit:

feat: add supervisor Signal AI demo and Vercel deployment

Push to origin/main.

Wait for the resulting GitHub CI to become green before calling the
deployment final.

Do not repeatedly poll.

============================================================
20. FINAL ACCEPTANCE FOR D128
============================================================

D128 is complete only when:

- v3 supervisor UI exists;
- focused frontend tests pass;
- GitHub CI green;
- vsignal-engine production deployment READY;
- /health passes;
- non-NEWS v3 production smoke passes;
- vsignal-web production deployment READY;
- /signal-ai loads publicly;
- web -> BFF -> deployed engine flow works;
- no secret leaked;
- no protected research touched;
- A10 was not started.

If any deployment step cannot be completed because of authentication,
environment configuration, account limits, or Vercel platform errors:

STOP.

Do not invent a successful URL.

Report the exact blocker.

============================================================
21. FINAL REPORT
============================================================

Return:

- starting SHA;
- implementation SHA;
- GitHub CI run/result;
- changed files;
- frontend tests;
- Vercel team;
- engine Vercel project;
- engine production URL;
- engine /health result;
- deployed TREND_FOLLOWING v3 smoke result;
- web Vercel project;
- web production URL;
- supervisor /signal-ai URL;
- public-access verification;
- environment VARIABLE NAMES configured;
- confirmation no secret values exposed;
- confirmation NEWS/AUTO was not used for deployment smoke;
- Alpha Vantage calls performed by D128 automated smoke = 0;
- protected research unchanged;
- A9 = DONE / ACCEPTED;
- A10 = UNLOCKED / NEXT and NOT STARTED.

End exactly:

"VSignal Supervisor Signal AI demo is deployed and ready for supervised
functional testing.
The public demo uses the accepted A9 v3 multi-strategy engine.
A9 remains DONE / ACCEPTED.
A10 remains UNLOCKED / NEXT and was not started by this deployment task.
No predictive-accuracy or profitability claim is implied by this demo."
