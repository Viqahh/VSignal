# A6 — Daily Market Scanner / Watchlist

Status: **implementation complete, REVIEW_PENDING** (not yet accepted).
See `docs/DECISIONS.md` D103 and
`reviews/OPTION_A_A6_REVIEW_CHECKLIST.md`.

## Purpose

A6 implements a **deterministic market-condition scanner**, not a
validated signal feed, predictive model, profitability ranking,
recommendation engine, AI scanner, or execution/trading system. It scans
the fixed VSignal crypto universe for transparent conditions already
supported by the accepted A3 `DecisionSupportAnalysis` and answers "what
is happening across the supported markets right now?" — never "which
trade will be profitable?"

## Deliberate v0.1 rescope: no background scheduler

The historical Phase 14 concept described a scheduled candle-close
scanner. A6 v0.1 implements only the **product scanner capability**: an
**on-demand** scan the user explicitly triggers. It adds no cron,
APScheduler, Celery, Redis, Kafka, background daemon, Next.js/Vercel
cron config, or scanner-publication database table. Background
scheduling, dedup, rate limiting, monitoring, and provider-quota
management are A7 production-hardening scope; A6's `DailyScannerService`
is designed so a future A7 scheduler can call the exact same service
without rewriting scanner logic.

## "Watchlist" means the fixed universe, not a personal list

A6 does not implement Add/Remove Watchlist, favorites, a watchlist
database or `localStorage` entry, or any per-user custom symbol list.
"Watchlist" here means the fixed, canonical VSignal market universe —
real personalized watchlists require identity/persistence semantics
that are intentionally A7 scope.

## Fixed market universe and timeframe contract

A6 scans exactly, in this canonical order:

```
BTCUSDT
ETHUSDT
BNBUSDT
SOLUSDT
```

(`app.scanner.CANONICAL_SCANNER_UNIVERSE` — an explicit tuple, never a
`frozenset` iteration order; every member is asserted at import time to
be in `app.market_data.symbols.SUPPORTED_SYMBOLS`.) The public endpoint
accepts no `symbols`/`markets`/`universe` parameter — a client cannot
change which markets are scanned.

`GET /api/v1/scanner?timeframe=H1` accepts only `timeframe` (`M15`/`H1`/
`H4`, validated via the existing canonical `app.market_data.symbols.
validate_timeframe`), rejected before any provider/network call. Exactly
one timeframe is scanned per request — never all three (4 symbols × 3
timeframes = 12 analyses is deliberately out of scope for v0.1, keeping
network fanout, latency, and UI complexity bounded). The user may
manually switch timeframe and rescan.

## Reuses accepted A3 Analysis — no reimplementation

A6 never reimplements candle fetching, closed-candle logic, EMA/RSI/ATR/
ADX/Bollinger/structure calculation, Technical Bias, Technical Score, or
Signal Strength. `DailyScannerService` (`app/api/scanner_service.py`)
constructs the accepted `AnalysisHttpService` once per canonical symbol
— the same class A3B1/A3B2/A3B3 already use — and derives scanner
presentation facts from the resulting trusted `DecisionSupportAnalysis`.
`quote_service` is always explicitly `None`: a scan performs **zero**
`ReferenceQuote`/Binance-last-trade calls, proven by a structural test
spying on every `AnalysisHttpService` construction inside a scan.

## Scanner domain package

A new sibling package, `services/engine/app/scanner/` (`models.py`,
`engine.py`, `__init__.py`) — exactly like A5's `app.history`. Condition
evaluation (`engine.py`) is pure and deterministic: it only *reads*
already-computed A3A facts, never fetches data or calls a network. No
accepted `app.analysis`/`app.features`/`app.signals`/`app.risk`/
`app.market_data`/`app.reference_quotes`/`app.explanations`/
`app.chart_review`/`app.history`/`app.persistence` file was modified.

`SCANNER_VERSION = "daily-scanner-v0.1"` describes only the scanner's
condition mapping, fixed universe, and response contract — it is not a
strategy, predictive-model, or probability version.

## Frozen v0.1 condition set — no invented thresholds

Exactly four conditions, derived only from facts A3A already emits:

| Condition | Rule |
|---|---|
| `TECHNICAL_BIAS_BUY` | `technical_analysis.technical_bias == BUY` |
| `TECHNICAL_BIAS_SELL` | `technical_analysis.technical_bias == SELL` |
| `BREAKOUT_HIGH20` | `features.breakout_high20 is True` |
| `BREAKDOWN_LOW20` | `features.breakdown_low20 is True` |

No score, weight, or ranking is computed from these. **Explicitly
deferred** (not implemented, not heuristically approximated): a
high-ADX condition, a volatility-change condition, a Technical-Bias-
transition condition, or any new `ADX >= N`/`ATR% > X`/volatility-
percentile threshold — these require a new, separately reviewed
threshold/change-window contract. `RSI14`/`ADX14` are displayed as
context only, never as a match condition. No R2B model output,
directional margin, probability, calibration, or research ADX bin is
used — no research code is imported into `app/scanner`.

`qualifies = matched_conditions is non-empty` — purely "at least one
v0.1 condition matched," never "good trade"/"profitable"/"high
confidence"/"recommendation." A `NO_TRADE`-biased market can still
qualify via `BREAKOUT_HIGH20`/`BREAKDOWN_LOW20` alone; a trade direction
is never inferred from breakout/breakdown.

## All four markets always returned

The response always contains an item for all four canonical symbols —
never only qualifying ones. This lets the user see what was actually
scanned, keeps `NO_TRADE` visible rather than silently hidden, surfaces
unavailable data explicitly, and never cherry-picks directional
outcomes.

## Partial and full failure — non-negotiable

One market's failure never destroys the whole scan: it degrades only
that item to `status = UNAVAILABLE` with a fixed, sanitized
`unavailable_reason` (`MARKET_DATA_UNAVAILABLE`/`INSUFFICIENT_HISTORY`/
`INVALID_MARKET_DATA`/`SCANNER_ITEM_ERROR`) — never a raw exception,
provider body, URL, or stack trace. Even if all four symbols fail, the
endpoint still returns `200` with `available_markets = 0`,
`unavailable_markets = 4`, and no fabricated market value — this is a
valid scanner result describing current data unavailability. Only a
failure that prevents constructing/executing the scanner service itself
(e.g. an invalid timeframe) returns a safe endpoint-level error.

## One coherent scan snapshot

The injected server clock is called **exactly once per scan** (never
once per symbol); every one of the four sequential
`AnalysisHttpService.build_analysis()` calls is evaluated against that
same `scan_reference_time` via a frozen wrapper clock. All response
summary counts (`total_markets`/`available_markets`/
`unavailable_markets`/`qualifying_markets`) derive from exactly that same
`items` tuple — never a mix of two scan generations.

## Network execution model and event-loop safety

Four symbols are scanned **sequentially inside one worker thread** — no
async fanout, no `ThreadPoolExecutor` per symbol, no new provider client
per symbol. `GET /api/v1/scanner` is `async def`, but the whole
synchronous `DailyScannerService.scan()` call is offloaded via
`starlette.concurrency.run_in_threadpool` (exactly like A5 D101's
`service.save_artifact`/`service.save_note` offload) — proven with both
a structural spy test and a deterministic (`threading.Event`-based, no
sleep) concurrency test showing an unrelated concurrent `/health`
request completes promptly while a scan is deliberately blocked
mid-flight.

## No persistence, no A5 coupling

A6 creates no table, no `scan_runs`/`watchlist` table, and no Alembic
migration — no PostgreSQL/`DATABASE_URL` dependency at all (proven with
`DATABASE_URL` unset). It does not add `SCANNER` to A5's
`HistoryArtifactType`, and does not modify `history_entries`/
`history_note_revisions`/`0003_a5_history_journal.py`/capture-token
format/History signing/the History session cookie. The `/scanner` page
never calls `/api/history` and never requires the
`vsignal_history_session` cookie — it works in a fresh browser with no
History cookie at all. There is deliberately no "Simpan ke Riwayat" on
the scanner page: A5 accepts only `ANALYSIS`/`EXPLANATION`/
`CHART_REVIEW` artifacts, and A6 does not quietly extend that accepted
contract. There is also no automatic per-card drill-down `/api/analysis`
call after a scan — no N+1 browser network pattern.

## Same-origin Next BFF

`GET /api/scanner?timeframe=H1` — the browser never calls the engine
scanner route directly and never learns `VSIGNAL_ENGINE_BASE_URL`. The
BFF forwards only `timeframe` (explicit allowlist, not generic query
forwarding) after validating it against the same `M15`/`H1`/`H4`
contract; a `symbols`/`confidence`/`min_score`/`sort`/`provider`/
`current_price` spoof parameter is silently ignored. `cache: "no-store"`
upstream and `Cache-Control: no-store` to the browser — no scanner
caching in v0.1 (A7 can define a production freshness policy after
measurement). `SCANNER_BFF_TIMEOUT_MS = 60_000` reuses the accepted D97
`callEngine()` complete fetch+body-consumption lifecycle exactly (a
frontend transport safety ceiling, not an SLO) — no alternative fetch
helper was created. The response is validated with a strict Zod
contract (`lib/contracts/scanner.ts`) mirroring
`app/scanner/models.py` field-for-field.

## Frontend

`/scanner` (`Daily Market Scanner`, Bahasa Indonesia subtitle "Scanner
Pasar Harian"); `Scanner` navigation is now active (desktop + mobile),
replacing the disabled "Segera hadir" placeholder. Timeframe control
(`M15 — Scalping`/`H1 — Day Trade`/`H4 — Swing`, default `H1`); primary
action `Jalankan Scanner` (becomes `Pindai Ulang` after a result exists).
**No scan on initial mount** — the user must press the button — and
**no auto-refresh/polling timer** (A6 does not own refresh policy, rate
limiting, or provider quota). `useScannerWorkflow` mirrors
`useAnalysisWorkflow`'s race-safety pattern exactly: a monotonically
increasing request ID plus an `AbortController` per scan; changing
timeframe aborts any in-flight request and clears the previous
(timeframe-incompatible) result, so a stale response can never overwrite
a newer one, and one scan response is always one coherent snapshot with
no partial merge between generations.

Every canonical market renders its own card in canonical order — never
sorted by Signal Strength/Technical Score/BUY-first/condition count,
since that would visually imply a ranking or recommendation. An optional
purely client-side display filter (`Semua`/`Memenuhi kondisi`/`BUY`/
`SELL`/`NO_TRADE`/`Tidak tersedia`) never triggers another backend scan
and is never persisted. The mandatory disclosure ("Daftar ini
menampilkan kondisi pasar yang memenuhi kriteria teknikal tertentu,
bukan sinyal yang tervalidasi atau rekomendasi keuntungan.") renders
unconditionally with every result — never tooltip-only or modal-only.
Matched-condition and error copy is centralized
(`lib/product/copy.ts`) and never uses an affirmative/ranking label
("Strong Buy"/"Best Opportunity"/"High Confidence"/"Profitable Signal").

## Tests

Engine: `tests/scanner/` (pure condition-evaluation unit tests) and
`tests/api/test_scanner.py` (service/HTTP/event-loop/structural-boundary
tests) — 41 new tests, all offline, including a deterministic blocked-
scan concurrency test verified to fail against a route that calls
`service.scan()` directly. Web: `tests/unit/scanner-contracts.test.ts`,
`tests/unit/bff-scanner.test.ts`, `tests/unit/scannerPage.test.tsx`
(race-safety test verified to fail when the request-ID guard is
removed), plus scanner assertions folded into the existing whole-tree
`copyRegression.test.ts`/`boundaries.test.ts` structural guards, and 6
new Playwright scenarios in `tests/e2e/scanner.spec.ts`. No live
Binance/Gemini request anywhere in A6.

## Explicit non-claims

A6 does not prove or implement: profitable signals, scanner predictive
edge, probability/confidence, real-time streaming, automatic
candle-close scheduling, push notifications, personalized watchlists,
cross-device preferences, scanner persistence, production provider
quotas, production latency SLOs, or production scheduler reliability.
Those remain A7 or later production-hardening scope.
