# A4 — Full Product Frontend (task prompt)

Use Ponytail FULL.

Repository:
Viqahh/VSignal

Starting externally reviewed HEAD:
fa6830a5dedc6c030731dc8e39570d029b7b7788

Implement and internally harden:

A4 — Full Product Frontend

This task should deliver the complete A4 frontend slice over the already
accepted A3 HTTP APIs.

The intention is to avoid a sequence of small follow-up hardening prompts.
Before committing:

1. inspect every backend response contract actually consumed;
2. implement the whole A4 scope;
3. perform an adversarial frontend/security/state review;
4. fix issues found in that SAME task;
5. run component/API/E2E tests;
6. only then commit and push.

## 0. Current accepted state

A0=DONE/ACCEPTED, A1=DONE/ACCEPTED, A2=DONE/ACCEPTED, A3=DONE/ACCEPTED,
A3A=DONE/ACCEPTED, A3B=DONE/ACCEPTED, A3B1=DONE/ACCEPTED,
A3B2=DONE/ACCEPTED, A3B3=DONE/ACCEPTED, A4=UNLOCKED/NEXT, A5=LOCKED/
FUTURE, A6=LOCKED/FUTURE, A7=LOCKED/FUTURE. Research remains unchanged:
R2C=LOCKED/DO NOT RUN, Phase 12B=LOCKED/DO NOT RUN, 2025 MODEL
PERFORMANCE=UNCONSUMED, 2026 EXTERNAL HOLDOUT=UNTOUCHED.

After implementation: A4=REVIEW_PENDING. Do NOT mark A4 accepted.

## 1. Actual frontend baseline

Actual stack at starting HEAD: Next.js 16.3.4, React 19.2.8, TypeScript,
App Router, pnpm. Current app surface: `apps/web/app/page.tsx`,
`apps/web/app/layout.tsx`, `apps/web/app/globals.css` — the old Phase-1
foundation placeholder. No Tailwind, no component library, no runtime
schema validator, no frontend unit/component tests, no E2E browser tests,
no API client, no BFF/proxy routes, no production frontend
functionality. Do not preserve the old placeholder UI merely for
compatibility. A4 is where the real product frontend begins.

## 2. A4 purpose

Build the usable VSignal decision-support frontend for the capabilities
that actually exist today: (1) Market/Technical Analysis, (2) System Risk
Scenario, (3) AI Explanation, (4) AI Chart Review. Consume the accepted
A3 APIs, not mock equivalents. A4 does NOT implement login/register,
session/auth, multi-user isolation, History/Journal persistence, Daily
Scanner/Watchlist backend functionality, a user-defined Risk Calculator
endpoint, notifications, production deployment, rate limiting, provider
fallback/circuit breaker, or trading/order execution. Those remain
A5-A7 or another separately reviewed contract. Do NOT fabricate frontend
functionality for APIs that do not exist.

## 3. Existing backend HTTP contracts

Consume exactly: `GET /api/v1/analysis/{symbol}?timeframe=...`,
`POST /api/v1/explanations/{symbol}?timeframe=...`,
`POST /api/v1/chart-review/{symbol}?timeframe=...` (raw image bytes,
`image/png`/`image/jpeg`/`image/webp`). Do NOT call internal engine
functions from Next.js. Do NOT invent `/login`, `/history`, `/scanner`,
`/risk-plans`, `/signals`, `/prediction`, or `/confidence` endpoints.

## 4. Supported market selection

Symbols: BTCUSDT, ETHUSDT, BNBUSDT, SOLUSDT. Timeframes: M15, H1, H4.
Display timeframe/style labels: M15 — Scalping, H1 — Day Trade, H4 —
Swing. Style is display metadata derived from timeframe — do NOT send a
separate client-authored `style` parameter; the accepted backend has
symbol/timeframe only. Default: BTCUSDT/H1. No automatic market request
on initial page load — the user explicitly presses the Analyze button.

## 5. Product positioning — non-negotiable

The UI is an AI-assisted trading decision-support system. It is NOT a
guaranteed signal service, a validated profitable predictor, personalized
investment advice, or an autonomous trading bot. Canonical terminology:
Technical Bias, Technical Score, Signal Strength, Quality Notes, System
Risk Scenario, AI Explanation, AI Chart Review. Never relabel
`signal_strength` as Confidence/Win Probability/Probability of
Profit/AI Confidence. Never use AI Prediction/Guaranteed Signal/
Predicted Price/Proven Edge as affirmative product language.

## 6. Language

Primary shipped UI copy: Bahasa Indonesia. Keep canonical technical terms
where useful (Technical Bias, Technical Score, Signal Strength, EMA,
RSI, ATR, ADX, Risk/Reward, BUY/SELL/NO_TRADE). Do not machine-translate
backend machine codes directly into visible UI. Create a centralized
user-copy mapping layer.

## 7. Mandatory disclosures

Where Technical Bias appears: "Analisis teknikal ini dihitung secara
deterministik dari data pasar dan indikator. Ini bukan jaminan hasil
atau probabilitas keuntungan." Where AI Explanation appears: "Penjelasan
AI merangkum data dan hasil analisis yang tersedia. AI tidak mengubah
nilai pasar, level risiko, atau menghasilkan jaminan prediksi." Where
System Risk Scenario appears: "Skenario risiko ini dihasilkan secara
otomatis dari mesin aturan risk-v0.1 dan bukan target keuntungan yang
tervalidasi." Where Chart Review appears: "Pembacaan chart dari gambar
dapat memiliki keterbatasan. Data pasar backend tetap menjadi sumber
angka utama." These are required safety/product copy, not optional
tooltips.

## 8. Information hierarchy

On Analysis: A. Market facts, B. Technical Bias, C. Contributing
indicators/rule contributions, D. System Risk Scenario, E.
Contradictions/Quality Notes/limitations, F. AI Explanation. On Chart
Review: authoritative backend market snapshot FIRST -> reconciliation
result/warnings -> AI image extraction. AI must never visually dominate
authoritative sections. Do not place the AI card above Technical
Bias/Risk Scenario.

## 9. Frontend architecture — same-origin BFF

Do NOT call FastAPI directly from browser client components (A3
deliberately did not add broad CORS policy). Build same-origin Next.js
Route Handlers as a BFF: `/api/analysis/[symbol]`,
`/api/explanations/[symbol]`, `/api/chart-review/[symbol]`. Browser ->
Client Component -> same-origin Next `/api/*` -> server-only FastAPI
engine. Benefits: no CORS requirement; no engine base URL exposed to
browser; one validation/sanitization boundary; deployment topology
remains changeable later.

## 10. Engine base URL

Use a SERVER-ONLY environment variable: `VSIGNAL_ENGINE_BASE_URL`. Do NOT
use `NEXT_PUBLIC_VSIGNAL_ENGINE_BASE_URL`. Do not expose it in HTML/
client bundles. For local development, allow an explicit documented
localhost default only when appropriate:
`http://127.0.0.1:8000`. Production behavior must not silently pretend
the engine exists if config is missing. Resolve config at request time
so `next build` does not require a live engine. Add
`apps/web/.env.example` containing no secret:
`VSIGNAL_ENGINE_BASE_URL=http://127.0.0.1:8000`. Gemini key remains
ENGINE-SIDE only. Never put GEMINI_API_KEY in apps/web.

## 11. BFF input validation

At every BFF route: canonicalize/validate `symbol`/`timeframe` against
the exact frontend constants. Do not blindly forward arbitrary query
params. For analysis/explanation, forward only `timeframe`. The
following spoofed browser params must never reach FastAPI merely because
the user added them: `current_price`, `reference_entry`, `quote_price`,
`technical_bias`, `signal_strength`, `confidence`, `provider`,
`risk_version`, `style`. Chart Review similarly forwards only
`timeframe`, raw image body, canonical Content-Type.

## 12. Cache policy

Trading/market analysis must never be served from an accidental Next
cache. All BFF upstream requests: `cache: "no-store"`. BFF responses
must include `Cache-Control: no-store`. Do not use static generation for
analysis data. Do not cache AI responses. A7 may design explicit safe
caching later.

## 13. BFF upstream error boundary

Do not blindly pipe arbitrary FastAPI bodies to the browser. Support the
accepted engine error shape `{"detail": {"code": ..., "message": ...}}`.
Validate it. For malformed/non-JSON upstream failures, return a fixed
frontend/BFF error: `ENGINE_UPSTREAM_ERROR`. Do not expose engine URL,
traceback, Python exception, raw FastAPI/uvicorn error page, provider
body, Gemini response, or environment values. Upstream network failure:
stable sanitized 502. A BFF request safety timeout may return a stable
sanitized 504 — document clearly this is only a frontend safety ceiling,
NOT a provider availability/latency SLO; A7 owns formal SLOs.

## 14. Runtime response validation

Add a runtime validation dependency: zod. Create shared network-contract
schemas under e.g. `apps/web/lib/contracts/`. Do NOT rely on TypeScript
compile-time interfaces alone. Validate every upstream success response
before exposing/rendering it. Derive TypeScript types via `z.infer<...>`.
Mirror ACTUAL backend models by inspecting
`services/engine/app/analysis/models.py`,
`services/engine/app/market_data/models.py`,
`services/engine/app/features/models.py`,
`services/engine/app/signals/models.py`,
`services/engine/app/risk/models.py`,
`services/engine/app/api/ai_models.py`,
`services/engine/app/explanations/models.py`,
`services/engine/app/chart_review/models.py`. Do not guess fields.
Decimal-valued JSON fields from Pydantic DecimalStr must stay string. Do
not silently parse authoritative price strings into JS floating point as
the source of truth.

## 15. Decimal display

Implement a display formatter for decimal strings that preserves the
source string's precision. Do not make `Number(decimalString)` the
canonical value. Formatting may add thousands separators, trim
insignificant trailing zeros, limit display decimals sensibly, but must
never mutate the stored network value. Tests must cover
"80380.01000000", "0.000012340000", large values, negative values where
applicable.

## 16. Root product route

Use `/` as the primary Technical Analysis workbench. Do not create a
marketing-only landing page that forces another click before the actual
product. Primary page structure: VSignal header/product identity,
market selector, Analyze action, results (Market Overview, Technical
Analysis, System Risk Scenario, AI Explanation action/result). No hidden
mock cards.

## 17. Chart Review route

Create `/chart-review`. Dedicated flow: symbol/timeframe selector,
upload zone, local preview, Review Chart action, authoritative snapshot,
reconciliation, AI extraction. Do not bury chart review in a modal.

## 18. Navigation

Desktop: Analisis, Review Chart. Future capabilities may be shown only
as clearly disabled: Riwayat — Segera hadir, Scanner — Segera hadir. If
shown: not clickable, `aria-disabled=true`, no fake routes, no fake data.
Mobile: use a compact bottom navigation or equivalent thumb-friendly
navigation. At minimum: Analisis, Review Chart. Future items remain
disabled if present.

## 19. Visual design

Build a serious modern market-analysis product. Avoid generic
AI-gradient-heavy cards, neon everywhere, glassmorphism overload, thin
300-weight fonts, tiny text, decorative clutter, fake candlestick
backgrounds. Design direction: data-dense but calm, dark-first, high
contrast, professional, compact trading-dashboard feel, one restrained
accent, semantic BUY/SELL/NO_TRADE colors, AI visually secondary. Use
CSS variables/tokens (`--bg`, `--surface-1`, `--surface-2`, `--border`,
`--text`, `--muted`, `--accent`, `--buy`, `--sell`, `--neutral`,
`--warning`, `--danger`). Support light/system scheme through CSS if
practical. Do not introduce JS theme-state complexity merely for A4.

## 20. Typography / spacing

Use system fonts only. No external font network dependency. Minimum
expectations: body readable at 14-16px, heading weights 600-700, controls
>= 44px touch height, visible focus ring, consistent card spacing, no
text clipping, no horizontal overflow at 320px. Main content max width
approximately 1180-1280px with responsive side padding.

## 21. Analysis control panel

Provide symbol selector (BTCUSDT/ETHUSDT/BNBUSDT/SOLUSDT), timeframe
selector (M15 — Scalping/H1 — Day Trade/H4 — Swing), primary action
"Analisis Sekarang". During request: "Menganalisis...". Use
`aria-busy`/disabled state. Do not auto-retry. Do not auto-poll. Do not
automatically call Gemini.

## 22. Request race safety

Mandatory. If the user starts BTCUSDT/H1 then changes to ETHUSDT/H4
before the first request completes, the old BTC result must never
overwrite the ETH view. Use `AbortController` and/or monotonically
increasing request IDs. Apply this to Analysis, AI Explanation, Chart
Review. On symbol/timeframe change: cancel/discard incompatible
in-flight responses; clear incompatible result state. `AbortError` must
not render as a user-visible system error. Add tests.

## 23. Analysis error UX

Map stable backend/BFF codes to safe Indonesian UI copy. Examples:
invalid symbol/timeframe -> "Pilihan pasar tidak didukung."; market-data
failure -> "Data pasar sedang tidak tersedia. Coba lagi."; insufficient
history -> "Data belum cukup untuk menghitung analisis saat ini.";
upstream timeout -> "Permintaan memerlukan waktu terlalu lama. Coba
lagi."; unexpected -> "Analisis belum dapat dimuat." Do not render raw
backend message as the primary UI error. Provide "Coba Lagi". No
automatic retry.

## 24. Market overview

Render authoritative values before interpretation. At minimum show:
Symbol, Timeframe/derived style label, latest CLOSED candle close, Open,
High, Low, Volume, Trade count, candle open/close time, market-data
provider, market_data_as_of. Do NOT label latest closed candle close as
"Live Price"/"Current Executable Price". Prefer "Harga Penutupan
Terakhir". The risk reference entry is a separate concept.

## 25. Indicator context

Show a concise main indicator group: EMA20, EMA50, EMA100, RSI14, ATR14,
ADX14, +DI14, -DI14. Provide an expandable "Detail indikator" for useful
secondary fields (Bollinger position/width, structure high/low,
breakout/breakdown state, volume z-score, selected returns). Do not
invent missing values: null -> "—". Do not convert raw ratios to percent
unless that field's feature contract defines it as a ratio and the UI
conversion is explicit/tested.

## 26. Technical analysis

Display prominently but honestly: Technical Bias (BUY/SELL/NO_TRADE,
color supplemental, text always visible), Technical Score (exact integer
or —), Signal Strength (e.g. "72 / 100"). If a visual bar is used, label
it Signal Strength, include nearby copy that it is a deterministic rule
score, never present it as confidence/probability.

## 27. Rule contributions

Backend contribution shape: rule_id, score. Render each fired rule. Do
not invent market meaning beyond the rule ID unless mapping is based on
the actual frozen rule implementation. Safe fallback: readable
formatting of rule_id, signed score. Unknown future rule_id must still
render safely.

## 28. Quality Notes

Render `quality_notes` as "Catatan Kualitas". Never "Invalidation
Conditions". Map known stable codes to Indonesian: FEATURES_NOT_READY,
SCORE_BELOW_BUY_SELL_THRESHOLD, RSI_EXTREME_REDUCED_CANDIDATE. Unknown
code: render a safe readable fallback, not crash.

## 29. Technical disclosure

The Technical Analysis card must include the mandatory disclosure from
§7. It cannot be hidden behind a tooltip, settings, or first-use modal.

## 30. System Risk Scenario — unavailable

If `risk_scenario.status = UNAVAILABLE_NO_REFERENCE_ENTRY`, render a
clear non-error state: "Skenario risiko belum tersedia karena reference
entry pasar yang memenuhi kontrak belum tersedia." Still show
`analysis_price` as "Harga Analisis". Do NOT create entry/stop/TP
values/risk distance from candle.close. Do not display candle.close as a
fake reference_entry.

## 31. System Risk Scenario — available

If `status = AVAILABLE`, keep visually separate: Harga Analisis
(analysis_price) vs. Reference Entry (reference_entry, authoritative
Binance last trade used by risk-v0.1). Also show where available:
entry_source, entry_as_of, candidate_direction, final direction, style,
stop, risk_distance, structure_reference, targets, horizon_bars,
expires_at, risk_reasons. Targets render based on actual target fields
(TP1 — 2R, TP2 — 3R, TP3 — 4R). Never call them "Predicted Price"/
"Guaranteed Target".

## 32. Risk AVAILABLE + NO_TRADE edge case

Important accepted A3A behavior: `risk_scenario.status = AVAILABLE` does
NOT guarantee `decision.direction = BUY/SELL` — risk-v0.1 may evaluate a
valid reference quote and still return NO_TRADE. Do NOT mistakenly
render this state as "risk unavailable". Instead show evaluation
available, final direction = NO_TRADE, risk reasons. Add an explicit
frontend test.

## 33. Risk disclosure

Every visible System Risk Scenario must include the required risk
disclosure.

## 34. AI Explanation — manual only

AI Explanation is user-triggered. Button: "Jelaskan dengan AI". Do NOT
call the Explanation endpoint automatically after analysis. This
controls latency, provider cost, user intent. Button only enabled once a
valid deterministic analysis exists.

## 35. Explanation snapshot consistency — critical

The Explanation endpoint recomputes analysis server-side. Its response
is `{analysis: DecisionSupportAnalysis, ai_explanation: ...}`. The
`analysis` returned is the authoritative snapshot the AI actually
explained. Therefore on every successful HTTP 200 Explanation response:
replace the currently displayed deterministic analysis with
`response.analysis` BEFORE pairing/displaying the AI prose. Do this even
if AI status is non-AVAILABLE. Reason: an earlier GET /analysis may have
had a different fresh ReferenceQuote. Show a subtle informational note
if the deterministic snapshot changed: "Analisis diperbarui agar sesuai
dengan snapshot yang digunakan untuk Penjelasan AI." Do NOT pair an AI
explanation with stale earlier analysis. Add a test where initial
analysis entry = X, Explanation response analysis entry = Y, final UI
shows Y with the AI result.

## 36. AI Explanation available

Render accepted sections: Konteks Pasar, Mengapa Technical Bias Ini
Muncul, Bukti Pendukung, Bukti yang Berlawanan, Risk/Invalidation, Apa
yang Dapat Mengubah Interpretasi, Keterbatasan. Supporting/contradicting
evidence: show statement; fact_refs may be shown as secondary audit
metadata; do not reinterpret/recompute the prose. Provider/model: small
secondary provenance footer only. AI does not visually outrank
deterministic cards.

## 37. AI Explanation degraded states

Handle UNAVAILABLE, TIMEOUT, INVALID_RESPONSE, GROUNDING_FAILURE,
PROVIDER_ERROR, and reason CONTEXT_UNAVAILABLE. User copy should be
understandable (see suggested intent copy in the task). Never render
failure_detail, provider exception, raw SDK error. Provide manual "Coba
Lagi". No auto retry.

## 38. Chart Review upload

Accepted files: PNG, JPEG, WEBP. Maximum 8 MiB. Implement client-side
pre-validation before BFF request: MIME allowlist, size <= 8 MiB, zero
byte rejected. Optional but recommended: inspect the first bytes using
`File.slice()` for the accepted signatures before upload. Backend
remains authoritative regardless.

## 39. Chart preview privacy

Use a browser-local object URL for preview. Revoke old object URLs when
file changes, when file is removed, on component unmount. Do not
base64-store the image, put image bytes in localStorage, or send image
anywhere before the user presses Review.

## 40. Chart upload UX

Provide both a normal accessible file input and a drag/drop enhancement.
Do not build a div-only pseudo-button that is inaccessible. Touch target
>= 44px. Visible help: "PNG, JPG, WEBP · maksimum 8 MB". Primary action:
"Review Chart dengan AI". During request: "Membaca chart...". No
automatic provider call on file selection.

## 41. Next BFF chart size boundary — critical

A3B3 already enforces 8 MiB at FastAPI, but Next.js BFF introduces
another HTTP boundary. Do NOT `await request.arrayBuffer()` on an
arbitrary unbounded incoming request and only check afterward.
Implement a bounded body reader in the Next chart-review route:
Content-Length as early defense when present; stream/read body in
bounded chunks; stop once > 8 MiB; return 413 before sending upstream;
empty -> 422; unsupported MIME -> 415. The FastAPI limit remains defense
in depth. This prevents a malicious client from bypassing the browser UI
and forcing the Next server to materialize an arbitrarily large body.
Add BFF tests.

## 42. Chart Review authoritative-first display

When result returns, render (1) authoritative_market_snapshot, (2)
reconciliation classification, (3) warnings, (4) AI chart reading. Do
NOT display extracted AI price above backend data.

## 43. Reconciliation copy

Use Indonesian copy aligned with the accepted UX guide (see the task's
exact copy for SYMBOL_MISMATCH/TIMEFRAME_MISMATCH/STALE_CHART/
UNREADABLE_CHART/MISSING_CONTEXT/DATA_CONFLICT). MATCH: do not say
"Terverifikasi sepenuhnya"/"Semua data terverifikasi" — prefer "Tidak
ada konflik yang terdeteksi pada pemeriksaan yang tersedia."

## 44. Reconciliation warnings

Always surface backend `warnings` when non-empty. A MATCH classification
may still carry a warning that some comparison was unavailable —
MATCH != "fully verified". Never hide warnings behind a success icon.

## 45. Image extraction visual separation

Every image-derived group should be visually identified as "Dari gambar
· non-authoritative". Render extracted values if present (visible
symbol/timeframe/timestamp/current price, price levels, trend structure,
support/resistance candidates, visible indicators, annotations,
limitations); null/empty -> do not fabricate.

## 46. Chart Review AI failure states

Handle UNAVAILABLE, TIMEOUT, INVALID_RESPONSE, PROVIDER_ERROR.
Authoritative market snapshot remains visible. Display safe Indonesian
status copy. Do not surface raw failure_detail as user-facing diagnostic
detail.

## 47. State isolation between pages

Analysis-page AI Explanation state must never mutate Chart Review state.
Chart Review authoritative snapshot must never overwrite the main
Analysis snapshot. Changing Chart Review selection clears only Chart
Review results.

## 48. No hidden production mocks

No runtime code path may fall back to fixture/demo data when the engine
is unavailable. Fixtures exist only under tests. If backend is
unavailable: show an error. Add a source/boundary test if useful.

## 49. Accessibility

At minimum: semantic header/main/nav/section; one h1 per page; proper
labels for selects/file input; visible keyboard focus; keyboard-
accessible actions; aria-live for async status/errors; aria-busy while
requests are active; disabled states exposed correctly; color never sole
carrier of BUY/SELL/NO_TRADE; image preview has meaningful alt; future
nav items use aria-disabled if rendered; prefers-reduced-motion honored;
no focus traps; result heading receives focus or is announced after
success. Do not hide focus outlines.

## 50. Responsive contract

Audit at 320/375/768/1024/1440px. No horizontal overflow. Mobile:
one-column result flow, selectors stack cleanly, 44px controls, target
cards wrap, tables (if any) must not force page overflow. Desktop: use
multi-column cards where useful but preserve information hierarchy.

## 51. Loading UX

Use lightweight skeleton/status surfaces. No full-screen spinner for AI.
Deterministic analysis loading may show page-local loading. AI
Explanation loading: keep deterministic result visible. Chart AI
loading: keep file preview + selection visible.

## 52. Number/time formatting

Centralize formatting helpers. Authoritative timestamps: display clearly
as UTC (e.g. "20 Sep 2026, 07:51 UTC"). Do not silently label
browser-local time as market timestamp. For ratios rendered as
percentages, make conversion explicit in helper and test it. Do not
apply percent signs to arbitrary numeric fields.

## 53. Frontend file organization

A reasonable target: `apps/web/app/api/...`, `apps/web/app/chart-review/
page.tsx`, `apps/web/app/layout.tsx`/`page.tsx`/`globals.css`,
`apps/web/components/{app-shell,analysis,chart-review,ui}/`,
`apps/web/lib/{api,contracts,format,product,server}/`,
`apps/web/tests/{fixtures,...}`. Exact structure may differ if equally
disciplined. Keep business/state logic out of one giant page.tsx.

## 54. Do not add Tailwind

The current project does not use Tailwind. Do not introduce Tailwind
just for A4. Use global CSS tokens, CSS modules if useful, semantic
class names. Avoid a second build/config layer unless genuinely
required.

## 55. Dependencies

Runtime dependency allowed/recommended: zod. Testing dependencies
allowed: vitest, jsdom, @testing-library/react, @testing-library/
jest-dom, @testing-library/user-event, @playwright/test. Do not add
Redux, React Query, Zustand, a large chart library, a UI component
suite, or an animation library unless an actual A4 requirement cannot be
satisfied otherwise. For this scope, native React state/fetch is
enough.

## 56. Component/unit testing

Add `pnpm test:run` using Vitest. At minimum cover: API/contracts (valid
fixture parses, malformed rejected, Decimal string stays string, valid
Explanation/Chart Review responses parse, malformed unexpected field
fails where schema is strict, stable error shape parsing); formatting
(Decimal precision, UTC timestamp formatting, ratio-percent conversion
where used); Analysis UI (no request before Analyze, success renders
sections, risk unavailable does not invent entry/stop/targets, risk
AVAILABLE + NO_TRADE stays AVAILABLE, disclosure visible, no
"Confidence" label, Quality Notes mapping, null renders —); async
(loading state, safe error mapping, manual retry, stale earlier request
discarded, selection change clears incompatible state); AI Explanation
(no automatic request, AVAILABLE sections, provider unavailable,
timeout, grounding failure, deterministic result remains, returned
explanation analysis replaces prior analysis, stale explanation response
discarded, failure_detail cannot render); Chart (type/size client
validation, preview object URL cleanup, classification copy, MATCH
wording is not "fully verified", warnings always visible,
IMAGE_EXTRACTION marked non-authoritative, AI unavailable still shows
authoritative snapshot).

## 57. BFF route testing

Test route handlers fully offline with mocked upstream fetch. Analysis
BFF: validates symbol/timeframe, forwards only timeframe, no arbitrary
spoof query forwarding, upstream cache no-store, response Cache-Control
no-store, expected engine error sanitized/preserved by code, malformed
upstream body -> fixed BFF error, network error sanitized, engine URL
never in response. Explanation BFF: POST, no client authoritative body
forwarded, only symbol/timeframe, same sanitization/no-store guarantees.
Chart BFF: allowed MIME, body forwarded byte-identically under max, zero
body rejected, >8 MiB rejected before upstream fetch, lying
Content-Length cannot bypass stream limit, unsupported MIME rejected,
engine URL/raw content never leaked.

## 58. Playwright E2E

Add a small deterministic E2E suite. All network mocked/intercepted. NO
real FastAPI/Binance/Gemini calls. At minimum: Scenario 1 desktop
Analysis success; Scenario 2 AI unavailable; Scenario 3 Explanation
snapshot refresh; Scenario 4 Chart Review mismatch; Scenario 5 mobile
320/375; Scenario 6 keyboard.

## 59. Playwright network safety

E2E must intercept `/api/analysis/**`, `/api/explanations/**`,
`/api/chart-review/**` and provide local fixtures. A real FastAPI server
must not be required. No developer `.env` may make tests hit a real
engine.

## 60. CI hardening

Update ONLY the web job in `.github/workflows/ci.yml`. Keep engine job
unchanged. Web CI should run `pnpm install --frozen-lockfile`,
`pnpm lint`, `pnpm typecheck`, `pnpm test:run`, `pnpm build`, then install
only Chromium required for Playwright and run `pnpm test:e2e`. Do not
weaken existing lint/typecheck/build gates.

## 61. Main app metadata

Replace stale Phase-1 metadata. Title: "VSignal — Trading Decision
Support". Description: "Analisis pasar, Technical Bias, skenario risiko,
dan penjelasan AI berbasis data backend yang terstruktur." Use
`<html lang="id">`. Do not market it as a prediction engine.

## 62. App startup without Gemini

The Next frontend must build/start with no Gemini key. Frontend has no
Gemini secret. If engine-side Gemini is absent: deterministic Analysis
still works; Explanation/Chart Review degrade through their accepted API
status. Do not require frontend env for AI provider credentials.

## 63. No auth pretense

Do not build fake Login/Register/Profile/Avatar/Sign Out. There is no
accepted auth/session contract yet. Do not create fake localStorage
accounts. A7/future security work will own real auth.

## 64. No history pretense

A5 is locked. Do not implement Save Analysis, fake history, localStorage
journal, IndexedDB history, fake analysis IDs. History may appear only
as "Riwayat — Segera hadir" disabled.

## 65. No scanner pretense

A6 is locked. Do not implement fake daily signals, frontend-computed
scanner, or looping over four symbols pretending it is the accepted
scanner. Scanner may appear only as disabled future navigation.

## 66. No user-defined risk calculator

The architecture describes a future user-defined risk-plan concept but
the accepted A3 public endpoint does not exist. Do NOT invent the
calculator purely in browser in A4. A4 renders only the accepted system
Risk Scenario returned by analysis.

## 67. Source-of-truth test

Add a regression test or static boundary check proving browser
components do not import `services/engine/`, `research/`, server-only
engine URL config, and do not call `https://api.binance.com`, Gemini,
googleapis directly. All product network goes through same-origin
`/api/*`.

## 68. Copy regression check

Create a test covering shipped UI labels so future changes do not
introduce Confidence, Win Probability, Probability of Profit, AI
Prediction, Guaranteed Signal as affirmative labels. Negative disclosure
phrases containing words such as "jaminan" are valid. This is semantic;
do not create a naive word-ban that fails the required safety
disclosures.

## 69. Manual self-review before commit

Before committing, inspect the running app at 320/375/768/1024/1440 and
verify: (A) page initially makes no market/AI call; (B) Analyze creates
only deterministic-analysis request; (C) AI Explanation requires
explicit click; (D) chart AI requires explicit upload + click; (E) no
production mock fallback exists; (F) unavailable ReferenceQuote never
becomes a fake entry; (G) Signal Strength is never displayed as
confidence; (H) AI Explanation stays below deterministic sections; (I)
Explanation-returned analysis replaces earlier snapshot; (J) Chart
extracted values never overwrite authoritative snapshot; (K) Chart MATCH
+ warning is not described as fully verified; (L) changing symbol during
an in-flight request cannot show the old result; (M) mobile has no
horizontal overflow; (N) keyboard flow works; (O) app builds with no
GEMINI_API_KEY; (P) browser never receives VSIGNAL_ENGINE_BASE_URL. Fix
any failure in this SAME task before committing.

## 70. Documentation

Create `docs/A4_PRODUCT_FRONTEND.md`,
`reviews/OPTION_A_A4_REVIEW_CHECKLIST.md`. Save this exact implementation
prompt as `prompts/OPTION_A_A4_PRODUCT_FRONTEND_PROMPT.md`. Update
`CURRENT_PHASE.md`, `README.md`, `docs/ROADMAP.md`, `docs/DECISIONS.md`,
`docs/PRODUCT_UX_CONTENT_GUIDE.md`. Update other frontend-relevant docs
only if actually needed. Do not rewrite accepted backend/research
history. Add D95 — A4 Full Product Frontend implementation. D95 must
leave A4 = REVIEW_PENDING. Do NOT mark A4 accepted.

## 71. A4 documentation must record

At minimum: frontend route architecture; BFF architecture; server-only
engine URL; supported symbols/timeframes; no-cache policy; runtime Zod
validation; analysis information hierarchy; AI manual-trigger behavior;
Explanation snapshot replacement behavior; Chart Review raw upload
contract; BFF 8 MiB bound; degraded states; accessibility baseline;
responsive viewports; testing approach; explicit future scope (auth, A5
History, A6 Scanner, A7 production hardening).

## 72. Local validation

From `apps/web`: `pnpm install`, `pnpm lint`, `pnpm typecheck`,
`pnpm test:run`, `pnpm build`, `pnpm exec playwright install chromium`,
`pnpm test:e2e`. No live engine required for automated tests. Do NOT
make Binance/Gemini live requests.

## 73. Full repository CI

Push and verify normal GitHub Actions. Required: web (install, lint,
typecheck, unit/component tests, build, Playwright E2E all success);
engine (success, existing 1864-test baseline remains green unless an
unrelated accepted repository change legitimately changes the count). No
engine behavior is modified in A4.

## 74. Scope verification

Expected executable changes: `apps/web/`. Allowed CI change:
`.github/workflows/ci.yml` web job only. Docs/review/prompt changes
allowed. ZERO executable change under `services/engine/app/`,
`services/engine/research/`. Do not modify engine tests merely to
accommodate frontend. Before commit verify this mechanically.

## 75. Git

Prefer ONE implementation + self-hardening commit directly on top of
`fa6830a5dedc6c030731dc8e39570d029b7b7788`. Preferred message: "feat:
build decision-support frontend". Do not intentionally create a chain of
small fixes that could have been caught by the required self-review.
Push origin/main.

## 76. Final report

Return the exact `# VSignal A4 Full Product Frontend Report` format
specified in the task, ending exactly: "A4 implementation and pre-review
hardening are complete and ready for external review. The frontend
consumes the accepted A3 decision-support APIs through a same-origin
validated BFF, preserves deterministic authority and degraded AI states,
and contains no hidden production mocks; A4 remains REVIEW_PENDING."
