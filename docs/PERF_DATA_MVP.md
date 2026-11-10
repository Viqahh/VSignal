# PERF-DATA MVP — owner-local historical activation

The accepted A10B5 report remains outside Git. This workflow reads it in place and serves A12 historical analytics only to processes bound to `127.0.0.1`. It changes no deployment setting and makes no provider request. The A12 engine gate mounts both analytics routes in the **local engine**; the forward page remains unavailable without eligible forward evidence.

## Evidence identity

The mounted report at `/Users/viqahhh/VSignal-data/a10b5-production-v04/report.json` passed `verified_report()` against 7,372,048 exact bytes, file SHA-256 `6c362468c130a0d4201b9fc8717b5b5f1b07e531131e795ef9ef5c091d912a8c`, core SHA-256 `bcb7d477dd09154f94e097efc4c7cdbd0039560771fd01cec5722504a0ea8973`, `COMPLETE`, `HISTORICAL_SIMULATED`, the fixed window and `all_hold` reconciliation. No report bytes or response body belong in logs, screenshots, Git or a review bundle.

## Private launch

Use separate terminals. Dependencies must already be installed locally; no dependency or market-data download is part of this workflow. The commands pass an explicit process environment and never activate from `.env`.

```sh
REPO='/Users/viqahhh/Documents/ChatGPT/v signal/perf-data-mvp-worktree'
REPORT='/Users/viqahhh/VSignal-data/a10b5-production-v04/report.json'
VENV='/Users/viqahhh/VSignal/services/engine/.venv'
mkdir -p /private/tmp/vsignal-perf-data-home
cd "$REPO/services/engine"
env -i PATH=/usr/bin:/bin HOME=/private/tmp/vsignal-perf-data-home \
  PYTHONPATH="$PWD" VSIGNAL_A10B5_REPORT_PATH="$REPORT" \
  VSIGNAL_FORWARD_ANALYTICS_EXPOSED=true \
  "$VENV/bin/uvicorn" app.main:app --host 127.0.0.1 --port 8126 --no-access-log
```

```sh
REPO='/Users/viqahhh/Documents/ChatGPT/v signal/perf-data-mvp-worktree'
cd "$REPO/apps/web"
env -i PATH=/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin \
  HOME=/private/tmp/vsignal-perf-data-home NEXT_TELEMETRY_DISABLED=1 \
  VSIGNAL_ENGINE_BASE_URL=http://127.0.0.1:8126 \
  VSIGNAL_PERFORMANCE_UI_ENABLED=true VSIGNAL_PERFORMANCE_SHOWCASE=false \
  node_modules/.bin/next build --webpack
env -i PATH=/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin \
  HOME=/private/tmp/vsignal-perf-data-home NEXT_TELEMETRY_DISABLED=1 \
  VSIGNAL_ENGINE_BASE_URL=http://127.0.0.1:8126 \
  VSIGNAL_PERFORMANCE_UI_ENABLED=true VSIGNAL_PERFORMANCE_SHOWCASE=false \
  node_modules/.bin/next start -H 127.0.0.1 -p 3156
```

Open **http://127.0.0.1:3156/performance?evidence=historical&target=CRYPTO_TP1&dimension=instrument**. Change `dimension` to `timeframe` for the other published comparison. Do not expose these listeners through a tunnel or proxy.

## Repeatable smoke

```sh
cd '/Users/viqahhh/Documents/ChatGPT/v signal/perf-data-mvp-worktree/apps/web'
env -i PATH=/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin \
  HOME=/private/tmp/vsignal-perf-data-home \
  PLAYWRIGHT_BROWSERS_PATH=/Users/viqahhh/Library/Caches/ms-playwright \
  PERF_ENGINE_URL=http://127.0.0.1:8126 PERF_WEB_URL=http://127.0.0.1:3156 \
  node scripts/performance-real-smoke.mjs
```

The smoke compares one real instrument row and one real timeframe row with their exact gated HTTP responses: row identifier, published TP-vs-SL and Resolution values, numerators, denominators, sample sizes, chart position, evaluation window and every provenance field. It checks one real missing row, forward separation, WR3 N/A, browser same-origin requests and the absence of a web analytics proxy. Its output contains only PASS/FAIL labels; unexpected errors are sanitized.

## Boundaries and limits

`proxy.ts` returns HTTP 404 before `loading.tsx` can stream a soft 404 when the runtime mode is off. The page still refuses before any evidence read. Gate-off query/header attempts and Showcase against a positive-control counting spy were checked on separate `127.0.0.1` processes: HTTP 404 and zero evidence requests, respectively. The shipped gate and Showcase tests remain in the web suite.

No genuine suppressed TP-vs-SL or Resolution row was found across the accepted historical populations and dimensions; the real missing row passed, and suppression remains covered by fixture regressions. Real forward metrics remain unverified and unavailable in this isolated environment. A13 access, publication approval and externally verified deployment reachability are still required before any public release. Loopback binding alone does not prove that a host has no tunnel or reverse proxy.
