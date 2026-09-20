# A5 — Analysis History / Journal

Status: **DONE / ACCEPTED (D102).** Implemented (D99), externally
reviewed and hardened twice (D100, D101), then **accepted** on that
combined evidence (D102) — no remaining P0/P1/P2 acceptance blocker was
found. See `docs/DECISIONS.md` D99/D100/D101/D102 and
`reviews/OPTION_A_A5_REVIEW_CHECKLIST.md`. Accepting A5 unlocks **A6 —
Daily Scanner / Watchlist**, now `UNLOCKED / NEXT` (not yet
implemented).

## Purpose

A5 lets a user explicitly save the exact Analysis/Explanation/Chart
Review result they are looking at, browse a paginated history of what
they saved, open a historical detail page that replays that exact
artifact, and keep a plain-text journal note against it. It consumes the
accepted A3 APIs and A4 frontend exactly as they already exist — A5 adds
no new deterministic-analysis logic, no new AI orchestration, and no new
market-data acquisition.

## Why the legacy `signals` table is not reused

The accepted Phase 6 tables (`signals`/`signal_events`/`generation_runs`/
`backtest_runs`, `services/engine/app/persistence/`) are frozen trading-
signal lifecycle storage: `side` is BUY/SELL only, entry/stop/tp1-3 are
mandatory, `NO_TRADE` and risk-unavailable snapshots aren't
representable, there is no AI Explanation or Chart Review shape, and
there is no owner key. A5 is a structurally different product surface
(explicit save actions, three artifact types, append-only journal notes,
anonymous browser ownership) and lives entirely in a new sibling package,
`services/engine/app/history/`, with its own tables. `app/persistence/`
is not modified.

## Trust boundary — engine-signed History Capture Tokens

A5 must preserve the *exact* artifact the user saw without either (a)
trusting arbitrary client-supplied JSON as historical fact, or (b)
recomputing a fresh Analysis at save time (which could legitimately
differ from what was displayed, and would break the Explanation
endpoint's own `response.analysis`-is-the-exact-explained-snapshot
invariant).

The solution: `GET /api/v1/analysis/{symbol}`, `POST
/api/v1/explanations/{symbol}`, and `POST /api/v1/chart-review/{symbol}`
each optionally emit an `X-VSignal-History-Capture` response header —
computed *after* the accepted response body is fully built, over the
exact returned model, and never changing the response body/status. The
token format:

```
v1.<ARTIFACT_TYPE>.<payload_digest_hex>.<mac_base64url>
```

`payload_digest_hex` is SHA-256 of the canonical JSON bytes
(`model_dump(mode="json")` → `json.dumps(sort_keys=True,
separators=(",", ":"))`); `mac_base64url` is unpadded base64url
HMAC-SHA256 over a domain-separated message binding the token version,
artifact type, and digest together (`app/history/signing.py`). Only
Python standard-library `hashlib`/`hmac`/`base64` — no new crypto
dependency. The signing key, raw market/AI payload, raw image, and any
session token are never embedded in the token.

On save, the engine re-validates the client-submitted artifact against
the exact accepted public model (`DecisionSupportAnalysis`/
`ExplanationHttpResponse`/`ChartReviewResult`), canonicalizes the
*validated model* (never raw JSON), and verifies the capture token
against that canonical payload. A single mutated byte, a swapped
artifact type, a truncated token, or a stale/wrong key all fail
verification; a save without a valid token is rejected before any
database write. `VSIGNAL_HISTORY_SIGNING_KEY` is server-only, read
lazily in `app/history/config.py` (never added to the frozen
`app/config.py`), requires ≥32 bytes after UTF-8 encoding, and its
absence/malformation degrades History save to `HISTORY_UNAVAILABLE`
without ever affecting the underlying Analysis/Explanation/Chart Review
response (no header is emitted, the route otherwise behaves identically,
and application import/startup never fails).

## Anonymous browser-scoped isolation — explicitly NOT full auth

History cannot be globally readable by every browser, but full account
authentication is A7 scope. A5 implements an interim **anonymous
browser-scoped capability principal**: the Next.js BFF owns an HttpOnly
`vsignal_history_session` cookie (32 random bytes, base64url,
`SameSite=Lax`, `Path=/`, `Secure` in production, a documented 180-day
lifetime), generated the first time a History operation needs one and
never readable by browser JavaScript. The BFF forwards its raw value
server-to-server only, as `X-VSignal-History-Session`; the browser never
sets or reads this header. The engine never stores the raw bearer value
— it derives and stores only `owner_key = SHA-256(domain_separator ||
raw_session_bytes)`, a one-way, deterministic-per-session,
non-reversible 64-hex-character value. Every History query is scoped by
`owner_key`; a cross-owner or nonexistent detail/note lookup returns an
identical `404 HISTORY_NOT_FOUND` in both cases, never revealing whether
another owner's id exists.

**This is not accepted as real account authentication, tenant identity,
cross-device sync, account recovery, a session revocation system, or
enterprise tenant security.** The product copy says exactly this:
"Riwayat ini tersimpan untuk browser ini dan belum terhubung ke akun" —
never "Akun saya" or "Riwayat akun". A7 must introduce real authenticated
identity and a migration/claim strategy for anonymous History.

## Data model

Two new tables, migration `services/engine/alembic/versions/
0003_a5_history_journal.py` (down_revision `0002_phase7_backtest_runs`,
frozen 0001/0002 untouched):

**`history_entries`** — `id`, `owner_key` (64 lowercase hex, checked),
`history_schema_version` (frozen `history-entry-v0.1`), `artifact_type`
(`ANALYSIS`/`EXPLANATION`/`CHART_REVIEW`, checked), `symbol`/`timeframe`
(checked against the accepted allowlists), summary/provenance columns
(`analysis_open_time`, `market_data_as_of`, `market_data_provider`,
`technical_bias`, `feature_version`, `strategy_version`, `risk_version`,
`risk_status`, `artifact_status`, `reconciliation_classification`,
`image_digest`), `payload_json` (`TEXT`, not `JSONB` — A5 preserves the
exact canonical serialized bytes/Decimal strings it hashed; `JSONB`
would silently renormalize them), `payload_digest` (64 hex, checked),
`idempotency_key`, `saved_at`. Unique `(owner_key, idempotency_key)`;
unique `(id, owner_key)` (a real Postgres `UNIQUE` constraint, not just
an index, so the composite FK below can reference it); three keyset
indexes matching the three read patterns (unfiltered, symbol+timeframe,
artifact_type). A `BEFORE UPDATE OR DELETE` trigger (mirroring the
accepted `signal_events` append-only technique) makes the table
append-only at the database level.

**`history_note_revisions`** — `id`, `entry_id`+`owner_key` (composite FK
to `history_entries(id, owner_key)`, `ON DELETE RESTRICT`), `revision`
(≥1), `base_revision` (≥0, `revision = base_revision + 1` checked),
`note_text` (`TEXT`, plain text, ≤4000 Unicode characters enforced at
the API layer), `idempotency_key`, `created_at`. Unique `(entry_id,
revision)` and `(entry_id, idempotency_key)`. Same append-only trigger
technique.

No service function ever issues `UPDATE`/`DELETE` against either table —
editing a note appends a new revision; there is no delete/archive
button anywhere in A5. Retention/legal deletion policy is explicitly A7
scope — A5's lack of delete is an auditability choice, not a claim that
data can never legally be removed.

## Idempotency and concurrency

Save requires an `Idempotency-Key` (a UUID the frontend generates via
`crypto.randomUUID()`). The same key + the same artifact returns the
existing entry (safe retry); the same key + a different artifact returns
`HISTORY_IDEMPOTENCY_CONFLICT`/409. Insertion uses
`INSERT ... ON CONFLICT (owner_key, idempotency_key) DO NOTHING
RETURNING ...`; concurrent identical-key writers converge on exactly one
durable row.

Notes use optimistic concurrency: the client supplies `expected_revision`
(0 for "no note yet"); the service locks the owned entry row with
`SELECT ... FOR UPDATE` (serializing concurrent note-writers targeting
the same entry), reads the latest revision, and either appends
`expected_revision + 1` or returns `HISTORY_NOTE_CONFLICT`/409 if stale.
A duplicate `(entry_id, idempotency_key)` retry with the same text
returns the same revision; a different text with the same key returns
`HISTORY_IDEMPOTENCY_CONFLICT`.

## History API (engine)

```
POST /api/v1/history                    save an artifact
GET  /api/v1/history                    keyset-paginated list
GET  /api/v1/history/{id}               detail (owner-scoped)
POST /api/v1/history/{id}/notes         append a note revision
```

No `PATCH`/`DELETE`/`PUT`. List supports `symbol`/`timeframe`/
`artifact_type` filters, `cursor`/`limit` (default 20, max 50), ordered
`saved_at DESC, id DESC`; the cursor opaquely encodes only
`(saved_at, id)` (owner scoping is applied independently, so a leaked
cursor cannot read another owner's page). Detail reconstructs the
artifact from `payload_json` and re-validates it against the
`artifact_type`'s current accepted schema on every read — an
unexpected validation failure returns a fixed `HISTORY_DATA_INTEGRITY_ERROR`
rather than partially-parsed data. Every request-body-bearing route uses
a bounded streaming JSON reader (`app/api/history_body.py`, mirroring
`app/api/chart_upload.py`'s technique): `MAX_HISTORY_ARTIFACT_BYTES = 1
MiB` for save, `MAX_HISTORY_NOTE_BODY_BYTES = 16 KiB` for notes, both
enforced by a streaming counter before the body is ever fully
materialized (`Content-Length` is defense-in-depth only).

Stable error codes: `HISTORY_UNAVAILABLE` (DB/signing unavailable),
`INVALID_HISTORY_SESSION`, `INVALID_HISTORY_CAPTURE`,
`INVALID_HISTORY_ARTIFACT`, `HISTORY_ARTIFACT_TOO_LARGE`,
`HISTORY_NOT_FOUND`, `HISTORY_IDEMPOTENCY_CONFLICT`,
`HISTORY_NOTE_CONFLICT`, `INVALID_HISTORY_CURSOR`,
`HISTORY_DATA_INTEGRITY_ERROR`. None ever includes `DATABASE_URL`, the
signing key, a raw session token, `owner_key`, SQL text, a psycopg
exception, a stack trace, or a raw HMAC.

Existing `/health`/`/api/v1/analysis`/`/api/v1/explanations`/
`/api/v1/chart-review` never depend on PostgreSQL or signing-key
availability — only History operations degrade when either is missing.

## Next.js BFF

`app/api/history/route.ts` (GET list / POST save), `app/api/history/
[id]/route.ts` (GET detail), `app/api/history/[id]/notes/route.ts` (POST
note) — same-origin, the browser never calls the engine History routes
directly. `lib/server/historySession.ts` owns the cookie end to end
(generation, reading, `Set-Cookie` attachment); `lib/server/
historyBody.ts` mirrors the bounded-reading technique for JSON. List
forwards only the five allowlisted query parameters
(`symbol`/`timeframe`/`artifact_type`/`cursor`/`limit`) — never an
arbitrary client-supplied filter. `HISTORY_BFF_TIMEOUT_MS = 15_000`
reuses the accepted D97 `callEngine()` lifecycle exactly (the timeout
covers `fetch()` *and* response-body consumption, not just `fetch()`
settling) — no alternative fetch helper was created. `callEngine()`'s
`EngineFetchResult` gained one new field, `captureHeader: string |
null`, extracted and syntax-checked (length + character set) from the
upstream response — the *only* upstream header this mechanism ever
surfaces; no route can forward an arbitrary FastAPI header through it.

## Frontend integration

`useAnalysisWorkflow`/`useChartReviewWorkflow` track a `savable` artifact
+ capture token + idempotency key alongside their existing state. A
fresh Analysis makes `savable = {type: "ANALYSIS", ...}`; a successful
Explanation response replaces it with `savable = {type: "EXPLANATION",
artifact: response, ...}` — the same response whose `analysis` field
already replaces the displayed deterministic snapshot (A4's existing
invariant) — so a `Simpan ke Riwayat` press after Explanation always
saves the paired `{analysis, ai_explanation}` artifact, never a stale
earlier Analysis-only one, even when AI status is degraded. Any
selection change (symbol/timeframe/new Analysis/new file) invalidates
the previous savable artifact and generates a fresh idempotency key. A
`saveRequestId` ref makes stale save completions unable to mark a newer
artifact as "saved" (mirrors the existing Analysis/Explanation/Chart
Review race-safety pattern).

Capture tokens live only in React state — never `localStorage`/
`sessionStorage`/`IndexedDB`/cookies/URL. `SaveToHistoryButton`
(`components/history/SaveToHistoryButton.tsx`) is manual-only (idle /
`Menyimpan...` / `Tersimpan di Riwayat` / error+`Coba Lagi`, reusing the
same idempotency key on retry) and disables with "Penyimpanan riwayat
sedang tidak tersedia." — never implying the Analysis/Chart Review
result itself failed — when no capture token is available.

`/history` (`Riwayat Analisis`) lists saved entries with
Symbol/Timeframe/Jenis filters and a `Muat lebih banyak` cursor button;
changing any filter resets the list. `/history/[id]` renders **only**
the persisted artifact — it makes zero calls to `/api/analysis`,
`/api/explanations`, `/api/chart-review`, Binance, or Gemini. ANALYSIS/
EXPLANATION detail reuse the existing `MarketOverviewCard`/
`TechnicalAnalysisCard`/`RiskScenarioCard`/`ExplanationResultView`
components directly (labeled "Snapshot Historis"); CHART_REVIEW detail
reuses `ChartReviewResultView` with a new `historical` flag that hides
the (meaningless, for a persisted read-only result) retry button and
surfaces `image_digest` as secondary audit metadata — the authoritative-
snapshot-first hierarchy is unchanged. `JournalNote`
(`components/history/JournalNote.tsx`) is a plain `<textarea>` (4000
character max) — the note is rendered as ordinary React text, never
`dangerouslySetInnerHTML`, so `<script>` content is inert.

Navigation: `Riwayat` is now an active link (desktop header + mobile
bottom nav); `Scanner — Segera hadir` remains disabled.

## D100 external-review hardening

A first external review of D99 confirmed the Git lineage, CI, and
overall architecture as sound, but found seven concrete gaps, all fixed
in one consolidated hardening pass (`docs/DECISIONS.md` D100) without
changing any frozen contract:

1. **Signing-config vs. capture-token errors (BLOCKER).** `save_artifact()`
   now checks `get_history_signing_key() is None` *before* the missing-
   token/verification-failure checks, so a server-side signing
   misconfiguration always raises `HistoryUnavailable` (503
   `HISTORY_UNAVAILABLE`), never `InvalidHistoryCapture` (400) — even
   when the client supplies a token that was genuinely valid under a
   previously-configured key. No DB write occurs on any failure branch.
2. **Idempotency-key churn in `JournalNote`.** `handleSave()` no longer
   calls `crypto.randomUUID()` on every save attempt; it reuses one key
   per logical pending mutation (`entryId` + `expected_revision` +
   draft text, tracked in a `useRef`), regenerating only when that
   identity changes or after a save resolves — so a transport-failure
   retry of the same edit replays the same key instead of manufacturing
   a false `HISTORY_NOTE_CONFLICT`.
3. **Stale filter state in the History list.** `setFilters()` now
   synchronously resets `items`, `nextCursor`, and `loadingMore` (in
   addition to `status`/`errorCode`) before issuing the new filtered
   request, so a concurrently-stale in-flight "Muat lebih banyak" for
   the previous filter can never leak rows, a cursor, or a stuck
   disabled button into the new selection.
4. **Capture-token MAC decoding leniency.** `signing.py`'s MAC decoder
   now shares `principal.py`'s strict, canonical base64url decoder
   (extracted into `app/history/_strict_b64url.py`): the standard
   alphabet (`+`/`/`), padding (`=`), and any non-canonical re-encoding
   of the same bytes are all rejected — the emitted token format and the
   HMAC verification itself are unchanged.
5. **Cursor timestamp offset leniency.** `decode_cursor()` now rejects
   any timezone-aware timestamp whose `utcoffset() != timedelta(0)`
   instead of silently normalizing it via `astimezone(UTC)`, and uses
   the same strict base64url decoder as the capture token. The cursor
   still encodes only `(saved_at, id)`.
6. **BFF-side Idempotency-Key syntax boundary.** `app/api/history/
   route.ts` and `app/api/history/[id]/notes/route.ts` now validate the
   `Idempotency-Key` header as a syntactically valid UUID *before* any
   upstream engine `fetch()`, returning a sanitized 400
   (`INVALID_HISTORY_ARTIFACT`) with zero engine calls for a missing or
   malformed key. This is a defense-in-depth syntax check only — the
   engine remains the sole authority on idempotency semantics.
7. **History session cookie self-healing.** `lib/server/
   historySession.ts` now defines its own strict syntax contract for
   `vsignal_history_session` (canonical unpadded base64url, exactly 32
   decoded bytes) and only reuses an existing cookie if it passes that
   check; a corrupted, tampered, or foreign-format cookie is never
   repaired — it is rotated to a freshly generated valid value, so a bad
   cookie self-heals on the next request instead of permanently stalling
   every subsequent History request with `INVALID_HISTORY_SESSION`.

All seven fixes shipped with dedicated new/updated tests (offline unit
tests for the strict decoders, timestamp/cookie edge cases, and
idempotency-key reuse; DB-gated integration tests for the 503/400
distinction). None of the 22 frozen D99 invariants (append-only tables,
no raw image/session persistence, indistinguishable cross-owner 404,
exact response-body preservation, etc.) were touched. **A5 remains
REVIEW_PENDING** — this was a hardening pass, not an acceptance.

## D101 external-review hardening: HTTP concurrency + UUID boundary

A second external review found two further gaps, closed in this
consolidated pass without changing any frozen contract:

1. **Blocking synchronous DB I/O inside async FastAPI routes.**
   `save_history_entry`/`save_history_note` in `app/api/history.py` are
   `async def` (they perform bounded streaming request-body
   consumption), but after body validation they called the synchronous
   `service.save_artifact`/`service.save_note` directly on the route
   coroutine — blocking the event loop for the full duration of the
   underlying PostgreSQL transaction, so a slow save or row-lock wait
   would stall every other concurrent async HTTP request the process was
   serving. Fixed by offloading only the DB call itself through
   `starlette.concurrency.run_in_threadpool` (the same worker-thread
   mechanism FastAPI already uses to execute a plain sync `def` route):
   `await run_in_threadpool(service.save_artifact, ...)` and
   `await run_in_threadpool(service.save_note, ...)`. Request-body
   streaming, size enforcement, session validation, and UUID/header
   validation all remain on the event loop exactly as before — only the
   DB transaction itself moves to the worker thread. The synchronous
   SQLAlchemy/PostgreSQL layer itself is unchanged; this is purely a
   call-site offload, not an async-DB migration. `GET`
   list/detail remain plain sync `def` handlers (FastAPI's own automatic
   threadpool dispatch already covered them correctly).
2. **BFF History path parameter not validated.** `app/api/history/[id]/
   route.ts` and `app/api/history/[id]/notes/route.ts` forwarded an
   arbitrary path `id` straight to `callEngine()` — the engine rejects a
   malformed id safely, but the same-origin BFF should reject it before
   spending an upstream request. Fixed with a new shared
   `lib/server/uuid.ts` (`isCanonicalUuid`, canonical unpadded
   `xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx` hex, case-insensitive) applied
   before any `callEngine()` call in both routes, returning `404
   HISTORY_NOT_FOUND` with zero upstream fetch for a malformed id —
   mirroring the engine's own external semantics exactly, so a malformed
   id is indistinguishable from a well-formed-but-unknown one.
   `lib/server/idempotencyKey.ts` (D100 Finding 6) now delegates to the
   same shared helper instead of keeping its own separate regex.

Both findings ship with tests verified to fail against the pre-D101 code
and pass against the fix: a structural proof that `run_in_threadpool` is
actually invoked with `service.save_artifact`/`service.save_note`, plus
a deterministic (non-sleep-based) concurrency test using a
`threading.Event` to prove an unrelated concurrent request completes
while a save is deliberately blocked mid-flight; and BFF tests proving a
malformed detail/note-path id short-circuits to `404` with the fetch
mock never called, while a valid id still forwards normally. **A5
remains REVIEW_PENDING** — D101, like D100, is a hardening pass, not an
acceptance.

## D102 — acceptance closeout

Following the D101 hardening pass, a final external review found no
remaining P0/P1/P2 A5 acceptance blocker. **A5 (Analysis History /
Journal) is DONE / ACCEPTED (D102)** on the combined D99 implementation
+ D100 + D101 external-review-hardening evidence — no executable, test,
or migration change was made in the acceptance task itself; this is a
docs/status closeout only. Acceptance basis:

- **D99** (`d73d9c1d4f385c2db00ee6e36c625a7f3096e907`) — implementation.
- **D100** (`734095ff35aeb9f2db88ec637a5b316e185e9c1c`) — external-review
  hardening: signing-unavailable/capture-error status split, note
  idempotency-key retry reuse, filter-state reset, strict canonical
  base64url decoders, BFF `Idempotency-Key` syntax validation, session
  cookie rotation.
- **D101** (`83e3df4c60504799e164aef3155633195a332af5`) — external-review
  hardening: History save/note DB work offloaded off the FastAPI event
  loop via `run_in_threadpool`; BFF validates the History path id as a
  canonical UUID before any upstream fetch.
- **Final accepted executable head:**
  `83e3df4c60504799e164aef3155633195a332af5`. CI green on both `engine`
  and `web` jobs (run `35525954221`): 1983 engine pytest passed, 33
  warnings, 0 failed; 184 web Vitest tests passed (16 files); 15
  Playwright scenarios passed; lint/typecheck/build all clean.

Accepting A5 unlocks **A6 — Daily Scanner / Watchlist, now `UNLOCKED /
NEXT`** (not yet implemented). See `docs/DECISIONS.md` D102 for the full
acceptance record.

## Explicit non-claims / future (A7) scope

A5 acceptance does not prove or implement: real account authentication,
account identity, cross-device History sync, an anonymous-history
claim/migration path, session revocation, retention/deletion policy,
rate limiting, or deployment hardening. All remain A7 responsibilities.
