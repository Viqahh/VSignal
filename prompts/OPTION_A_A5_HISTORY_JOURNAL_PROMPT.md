Use Ponytail FULL.

Repository:
Viqahh/VSignal

Starting externally reviewed HEAD:
65f5796f056db716bbca24f10155b5c26cb980d2

Implement and internally harden:

A5 — Analysis History / Journal

This is one combined implementation + hardening task.

Do NOT split A5 into many small implementation prompts unless a genuinely
fundamental blocker is discovered that makes the frozen design impossible.

Before committing:

1. inspect every existing A3/A4 public contract actually reused;
2. inspect the frozen Phase-6 persistence and historical research guards;
3. implement the entire A5 slice;
4. perform an adversarial security/concurrency/trust-boundary review;
5. fix findings in this SAME task;
6. run engine + web tests;
7. push once;
8. leave A5 REVIEW_PENDING for external review.

Do NOT mark A5 accepted.

============================================================
0. STARTING STATE
============================================================

Exact starting HEAD:

    65f5796f056db716bbca24f10155b5c26cb980d2

A0 = DONE / ACCEPTED
A1 = DONE / ACCEPTED
A2 = DONE / ACCEPTED
A3 = DONE / ACCEPTED
A4 = DONE / ACCEPTED

A5 = UNLOCKED / NEXT
A6 = LOCKED / FUTURE
A7 = LOCKED / FUTURE

Research remains unchanged:

R2C = LOCKED / DO NOT RUN
Phase 12B = LOCKED / DO NOT RUN
2025 MODEL PERFORMANCE = UNCONSUMED
2026 EXTERNAL HOLDOUT = UNTOUCHED

After this implementation:

    A5 = REVIEW_PENDING

Do NOT start A6.
Do NOT start A7.

============================================================
1. A5 PRODUCT PURPOSE
============================================================

A5 implements:

    Analysis History / Journal

The user must be able to:

- explicitly save the exact Analysis snapshot currently shown;
- save an Analysis + AI Explanation pair when AI Explanation has been
  requested;
- save an AI Chart Review result;
- browse saved history;
- filter/paginate history;
- open a historical detail page;
- add/edit a plain-text journal note through append-only revisions.

Historical records must preserve exactly what the user saw at save time.

They must NOT silently recompute current market data when opened later.

They must NOT silently change when:
- feature_version changes;
- strategy_version changes;
- risk_version changes;
- AI prompt/schema/provider/model changes;
- reconciliation logic changes.

A newer analysis is a NEW record.

A historical record is never retroactively rewritten.

============================================================
2. DO NOT REUSE THE LEGACY `signals` TABLE AS HISTORY
============================================================

The accepted Phase-6 persistence tables are legacy trading-signal lifecycle
storage:

    signals
    signal_events
    generation_runs
    backtest_runs

They are NOT the A5 History schema.

Important mismatches:

- `signals.side` only supports BUY/SELL;
- entry/stop/tp1/tp2/tp3 are mandatory;
- NO_TRADE is not represented as a `signals` row;
- risk-unavailable Analysis snapshots are not representable;
- AI Explanation is not represented;
- Chart Review is not represented;
- there is no user/browser owner key;
- existing signal lifecycle semantics must remain frozen.

Therefore:

DO NOT modify or repurpose:

    services/engine/app/persistence/

for A5.

Do NOT add A5 columns to:

    signals
    signal_events
    generation_runs
    backtest_runs

Create a NEW sibling product package:

    services/engine/app/history/

Reuse only the accepted infrastructure conceptually:

- PostgreSQL;
- SQLAlchemy Core;
- psycopg;
- `app.persistence.db.get_engine()`;
- atomic transactions;
- immutable/read-model discipline;
- append-only audit philosophy.

============================================================
3. A5 TRUST BOUNDARY — CRITICAL
============================================================

A malicious browser must NOT be able to POST arbitrary JSON such as:

    technical_bias = BUY
    reference_entry = 1
    stop = 2
    provider = BINANCE
    signal_strength = 100

and have it accepted into History merely because it matches a public DTO.

At the same time, A5 must preserve the EXACT snapshot the user saw.

Do NOT solve this by recomputing a fresh Analysis when saving.

Why:

    GET /analysis snapshot X
        may differ from
    later save-time recomputation Y

and AI Explanation already has a strict pairing rule:

    response.analysis is the exact snapshot explained by AI.

Recomputing on save would destroy historical fidelity.

A5 therefore uses:

    ENGINE-SIGNED HISTORY CAPTURE TOKENS

for exact public artifacts.

============================================================
4. HISTORY CAPTURE TOKEN — FROZEN DESIGN
============================================================

Add a server-only A5 signing configuration:

    VSIGNAL_HISTORY_SIGNING_KEY

Location:

    services/engine/app/history/config.py

Do NOT add this setting to:

    app/config.py

because `app/config.py` is part of the historical frozen production surface.

Requirements:

- server-side only;
- no NEXT_PUBLIC equivalent;
- no browser exposure;
- minimum 32 bytes after UTF-8 encoding;
- empty/malformed key is treated as unavailable;
- application import/startup must still succeed with no key;
- existing Analysis/Explanation/Chart routes must still function normally
  if the key is absent;
- History SAVE becomes unavailable when capture signing cannot be verified.

Use only Python standard-library cryptography primitives:

    hashlib
    hmac
    base64

No new crypto dependency.

============================================================
5. CAPTURE TOKEN CONTENT
============================================================

Canonicalize the EXACT accepted public response model.

Recommended canonical serialization:

    model_dump(mode="json")
    ->
    json.dumps(
        ...,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        allow_nan=False,
    ).encode("utf-8")

Then:

    payload_digest = SHA-256(canonical_payload_bytes)

Token format may be:

    v1.<ARTIFACT_TYPE>.<payload_digest_hex>.<mac_base64url>

Allowed ARTIFACT_TYPE:

    ANALYSIS
    EXPLANATION
    CHART_REVIEW

MAC input must domain-separate:

    VSignal history capture
    token version
    artifact type
    payload digest

Use:

    HMAC-SHA256

Verification:

    hmac.compare_digest(...)

Do NOT put:
- signing key;
- raw market data payload;
- raw image;
- user/browser session token

inside the capture token.

Set a strict token maximum length and exact parser.

Cross-type replay must fail:

    ANALYSIS token
    cannot authorize
    EXPLANATION body.

Tampering with one byte of payload must fail.

============================================================
6. EXISTING PUBLIC ROUTES — ADD HEADER ONLY
============================================================

After a successful accepted public response is fully built, add an OPTIONAL
response header:

    X-VSignal-History-Capture

to these existing routes:

    GET  /api/v1/analysis/{symbol}
    POST /api/v1/explanations/{symbol}
    POST /api/v1/chart-review/{symbol}

The response BODY CONTRACT MUST NOT CHANGE.

Analysis:
sign exactly the returned `DecisionSupportAnalysis`.

Explanation:
sign exactly the returned:

    ExplanationHttpResponse {
        analysis,
        ai_explanation
    }

Chart Review:
sign exactly the returned `ChartReviewResult`.

If signing configuration is unavailable:

    omit the history-capture header

and still return the existing successful response normally.

A signing/config failure must never turn a valid A3 request into a 500.

Do NOT change:

- deterministic analysis logic;
- market-data acquisition;
- ReferenceQuote logic;
- Explanation provider logic;
- Chart Review provider logic;
- AI statuses;
- risk semantics.

============================================================
7. PUBLIC RESPONSE SECURITY
============================================================

History signing must use ONLY public response models.

For Explanation:

    NEVER sign/persist internal ExplanationResult.

Use only:

    ExplanationHttpResponse
    PublicExplanationResult

Internal:

    failure_detail

must remain outside the public Explanation artifact.

For Chart Review:

the existing public ChartReviewResult may be persisted.

Raw screenshot bytes must NEVER be persisted.

Allowed persisted chart-image reference:

    image_digest

only.

============================================================
8. NEXT BFF — FORWARD CAPTURE HEADER SAFELY
============================================================

Current A4 `callEngine()` returns response status/body only.

Extend its SERVER-SIDE return value carefully so the BFF can inspect the
upstream capture header without exposing arbitrary upstream headers.

Preserve D97 completely:

the timeout must still cover:

    fetch
    +
    response-body consumption.

Do NOT regress the 30/60/45s end-to-end deadlines.

For:

    /api/analysis/[symbol]
    /api/explanations/[symbol]
    /api/chart-review/[symbol]

after the upstream body passes existing Zod validation:

- inspect ONLY:
      X-VSignal-History-Capture
- validate basic token syntax/maximum length before forwarding;
- forward that single header to the browser if valid;
- do not forward arbitrary FastAPI headers;
- keep Cache-Control: no-store.

A malformed upstream capture header must be silently omitted or converted
to a fixed safe internal failure policy; it must never break the core
Analysis/AI result.

============================================================
9. BROWSER CAPTURE TOKEN LIFETIME
============================================================

The capture token is NOT authentication.

It is proof that the corresponding public artifact was produced by the
engine.

Store it only in React in-memory state alongside the response it signs.

Do NOT store capture tokens in:

    localStorage
    sessionStorage
    IndexedDB
    cookies
    URL/query string

Changing symbol/timeframe invalidates the old token.

Running a new analysis invalidates the prior token.

============================================================
10. EXPLANATION SNAPSHOT REPLACEMENT + HISTORY TOKEN
============================================================

A4 already enforces:

    Explanation response.analysis
    replaces the previously displayed Analysis snapshot.

A5 must preserve that invariant.

When Explanation succeeds at HTTP level:

    response.analysis
    response.ai_explanation
    explanation capture token

become the new exact savable artifact.

The previous standalone Analysis capture token must no longer be used for
the displayed replaced snapshot.

If user presses:

    Simpan ke Riwayat

after AI Explanation was requested, save the entire:

    EXPLANATION

artifact, not a stale earlier ANALYSIS artifact.

Even if AI status is:

    UNAVAILABLE
    TIMEOUT
    INVALID_RESPONSE
    GROUNDING_FAILURE
    PROVIDER_ERROR

the Explanation artifact still contains the deterministic analysis that was
actually returned and may be saved as historical evidence.

============================================================
11. ANONYMOUS OWNER ISOLATION — NOT FULL AUTH
============================================================

Full login/register/account authentication remains A7.

A5 must NOT fabricate:

- email accounts;
- password auth;
- OAuth;
- JWT login;
- fake localStorage users;
- fake user profile.

But history cannot be globally readable by every browser.

Implement an interim:

    anonymous browser-scoped capability principal

owned by the Next BFF.

Cookie name:

    vsignal_history_session

Requirements:

- random 32 bytes minimum using secure randomness;
- base64url encoding;
- HttpOnly;
- SameSite=Lax;
- Path=/;
- Secure=true in production;
- never readable by browser JavaScript;
- no user-identifying PII;
- generated when a History operation first needs one;
- use a clearly documented finite lifetime.

The user-facing product must describe this honestly as:

    Riwayat browser ini

not:

    Akun saya

not:

    Riwayat akun

============================================================
12. BFF -> ENGINE OWNER HEADER
============================================================

The BFF forwards the anonymous capability token only server-to-server as:

    X-VSignal-History-Session

The browser never manually sets or reads this header.

Engine validates:
- exact base64url syntax;
- decoded minimum/exact entropy length;
- maximum length.

Engine NEVER stores the raw bearer token.

Instead derive:

    owner_key = SHA-256(
        domain_separator || raw_session_bytes
    ).hexdigest()

Store only:

    owner_key

Every History query must be owner-scoped.

A client possessing session A must never retrieve session B records.

For cross-owner detail lookup:

    return 404

not 403.

Do not reveal whether another owner's ID exists.

============================================================
13. OWNER-ISOLATION NON-CLAIM
============================================================

This A5 anonymous capability session provides:

    browser-scoped History isolation

It is NOT accepted as:

- real account authentication;
- tenant identity;
- cross-device sync;
- account recovery;
- session revocation system;
- enterprise tenant security.

A7 must later introduce real authenticated identity and a migration/claim
strategy for anonymous History.

Document this explicitly.

============================================================
14. NEW HISTORY DATABASE PACKAGE
============================================================

Create a sibling package such as:

services/engine/app/history/
    __init__.py
    config.py
    errors.py
    models.py
    schema.py
    repository.py
    service.py
    signing.py
    principal.py
    cursor.py

Exact split may vary, but responsibilities must remain clear.

Use SQLAlchemy Core, matching the repository's existing persistence style.

Reuse:

    app.persistence.db.get_engine

without modifying `app.persistence`.

============================================================
15. NEW MIGRATION
============================================================

Create exactly the next migration:

    services/engine/alembic/versions/0003_a5_history_journal.py

with:

    down_revision = 0002 Phase-7 migration

Do NOT modify:

    0001_phase6_initial.py
    0002_phase7_backtest_runs.py

Migration must create only A5-owned tables/triggers/indexes.

Downgrade must remove only A5-owned objects.

Existing Phase-6/7 data must remain untouched.

============================================================
16. HISTORY ENTRIES TABLE
============================================================

Create:

    history_entries

Recommended frozen shape:

    id                    UUID PK
    owner_key             VARCHAR(64) NOT NULL
    history_schema_version VARCHAR NOT NULL
    artifact_type         VARCHAR NOT NULL

    artifact_contract_version VARCHAR NOT NULL

    symbol                VARCHAR NOT NULL
    timeframe             VARCHAR NOT NULL
    analysis_open_time    timestamptz NOT NULL
    market_data_as_of     timestamptz NOT NULL
    market_data_provider  VARCHAR NOT NULL

    technical_bias        VARCHAR NULL
    feature_version       VARCHAR NULL
    strategy_version      VARCHAR NULL
    risk_version          VARCHAR NULL
    risk_status           VARCHAR NULL

    artifact_status       VARCHAR NULL
    reconciliation_classification VARCHAR NULL
    image_digest          VARCHAR(64) NULL

    payload_json          TEXT NOT NULL
    payload_digest        VARCHAR(64) NOT NULL

    idempotency_key       UUID NOT NULL

    saved_at              timestamptz NOT NULL DEFAULT now()

Freeze:

    HISTORY_SCHEMA_VERSION = "history-entry-v0.1"

Why TEXT instead of JSONB for `payload_json`:

A5 preserves exact canonical JSON bytes / Decimal strings for the stored
artifact.

Do NOT use JSONB as the authoritative artifact representation if it would
normalize the exact canonical serialized form.

============================================================
17. HISTORY ENTRY CONSTRAINTS
============================================================

At DB level enforce where sensible:

artifact_type IN:

    ANALYSIS
    EXPLANATION
    CHART_REVIEW

timeframe IN:

    M15
    H1
    H4

symbol IN:

    BTCUSDT
    ETHUSDT
    BNBUSDT
    SOLUSDT

owner_key:
    exactly 64 lowercase hex

payload_digest:
    exactly 64 lowercase hex

image_digest:
    NULL or exactly 64 lowercase hex

saved timestamps:
    timezone-aware PostgreSQL timestamptz

Unique:

    (owner_key, idempotency_key)

Also create a unique pair usable by the notes composite FK:

    UNIQUE (id, owner_key)

Indexes:

    (owner_key, saved_at DESC, id DESC)

    (owner_key, symbol, timeframe, saved_at DESC, id DESC)

    (owner_key, artifact_type, saved_at DESC, id DESC)

Do not create indexes without a concrete query.

============================================================
18. HISTORY ENTRIES ARE APPEND-ONLY
============================================================

At DATABASE level reject:

    UPDATE history_entries
    DELETE history_entries

Use a BEFORE UPDATE OR DELETE trigger analogous in philosophy to accepted
Phase-6 `signal_events`.

There should be no service function that updates or deletes an entry.

A5 has:

    no delete button
    no archive button
    no mutation of historical artifact

Retention/legal deletion remains A7 policy work.

Do NOT call A5's lack of delete a permanent legal-retention policy.
It is an A5 auditability choice pending A7 retention/legal design.

============================================================
19. JOURNAL NOTE REVISIONS TABLE
============================================================

Create:

    history_note_revisions

Suggested shape:

    id               UUID PK
    entry_id          UUID NOT NULL
    owner_key         VARCHAR(64) NOT NULL
    revision          INTEGER NOT NULL
    base_revision     INTEGER NOT NULL
    note_text         TEXT NOT NULL
    idempotency_key   UUID NOT NULL
    created_at        timestamptz NOT NULL DEFAULT now()

Composite FK:

    (entry_id, owner_key)
        ->
    history_entries(id, owner_key)
        ON DELETE RESTRICT

Constraints:

    revision >= 1
    base_revision >= 0
    revision = base_revision + 1

Unique:

    (entry_id, revision)

    (entry_id, idempotency_key)

Maximum note length:

    4000 Unicode characters

Empty string is allowed and means:

    cleared current note

Do not use NULL as a special deletion mutation.

============================================================
20. NOTE REVISIONS ARE APPEND-ONLY
============================================================

At DB level reject:

    UPDATE history_note_revisions
    DELETE history_note_revisions

Editing a note creates a new revision.

Never update an existing revision.

No Markdown/HTML execution.

The note is plain text.

React rendering must escape it normally.

Do NOT use:

    dangerouslySetInnerHTML

============================================================
21. NOTE CONCURRENCY
============================================================

The note API uses optimistic revision control.

Client supplies:

    expected_revision

For no existing note:

    expected_revision = 0

Service:

- locks the owned history entry row with SELECT ... FOR UPDATE;
- reads latest revision;
- if latest revision != expected_revision:
      return stable HISTORY_NOTE_CONFLICT / HTTP 409;
- otherwise append revision = expected_revision + 1.

Idempotency behavior:

same:
    entry
    idempotency_key
    expected_revision
    note_text

=> return the already-created revision.

Same idempotency key with a different payload:

=> HISTORY_IDEMPOTENCY_CONFLICT / HTTP 409.

Concurrent writers must never create duplicate revision numbers.

============================================================
22. SAVE IDEMPOTENCY
============================================================

History save requires:

    Idempotency-Key

Use UUID values.

Frontend creates:

    crypto.randomUUID()

Retry of the SAME save attempt reuses the SAME idempotency key.

If:
    same owner + same idempotency key + identical artifact

return existing entry.

If:
    same owner + same idempotency key + different artifact

return:

    HISTORY_IDEMPOTENCY_CONFLICT
    HTTP 409

A second intentional save by the user may use a new idempotency key and
produce a new historical entry.

Do NOT globally deduplicate all identical analyses merely because their
payload digest matches.

History records explicit save actions.

============================================================
23. CANONICAL ARTIFACT STORAGE
============================================================

Allowed artifacts:

ANALYSIS:
    DecisionSupportAnalysis

EXPLANATION:
    ExplanationHttpResponse

CHART_REVIEW:
    ChartReviewResult

On save:

1. bounded-read JSON request;
2. parse the wrapper;
3. validate artifact_type;
4. validate the artifact against the accepted public Pydantic model;
5. canonicalize the MODEL OUTPUT, not arbitrary raw JSON;
6. compute payload digest;
7. verify capture token;
8. extract summary/provenance columns from the validated artifact;
9. persist exact canonical payload_json and digest atomically.

Do NOT persist arbitrary unrecognized extra fields from raw JSON.

============================================================
24. EXPLANATION HISTORY SEMANTICS
============================================================

EXPLANATION history stores:

    {
        analysis,
        ai_explanation
    }

as the exact paired public artifact.

It must preserve AI statuses such as:

    AVAILABLE
    UNAVAILABLE
    TIMEOUT
    INVALID_RESPONSE
    GROUNDING_FAILURE
    PROVIDER_ERROR

Historical detail must not re-run Gemini.

Historical detail must not ask Binance for fresh candles/quote.

It shows the stored result exactly as historical state.

============================================================
25. CHART REVIEW HISTORY SEMANTICS
============================================================

CHART_REVIEW history stores only:

    ChartReviewResult

including:

- authoritative market snapshot;
- status;
- reconciliation classification;
- warnings;
- AI chart reading when available;
- image_digest;
- versions/provenance.

Never store:

- raw image bytes;
- base64 screenshot;
- browser object URL;
- filename as an authoritative field.

Historical Chart Review continues to show:

    Dari gambar · non-authoritative

for extracted values.

============================================================
26. BOUNDED HISTORY REQUEST BODY
============================================================

The History save endpoint must not call unbounded:

    await request.body()
    request.json()

before enforcing a maximum body size.

Direct-engine callers may bypass the Next browser UI.

Implement a bounded streaming JSON reader for History artifact save.

Freeze:

    MAX_HISTORY_ARTIFACT_BYTES = 1 MiB

Requirements:

- Content-Length is defense-in-depth only;
- streaming counter authoritative;
- >1 MiB -> HTTP 413;
- empty -> HTTP 422/400 with stable code;
- invalid JSON -> stable 400/422;
- request body is materialized only after size bound is enforced.

The Next History BFF must enforce the same 1 MiB maximum before forwarding.

============================================================
27. NOTE BODY BOUND
============================================================

Also bound note mutation requests.

Suggested maximum raw JSON request:

    16 KiB

The note itself still has semantic max:

    4000 characters

Do not allow an arbitrary multi-megabyte JSON body merely to reject it after
deserialization.

============================================================
28. ENGINE HISTORY API
============================================================

Implement:

POST /api/v1/history

Required headers:

    X-VSignal-History-Session
    X-VSignal-History-Capture
    Idempotency-Key

Body:

    {
      "artifact_type": "ANALYSIS" | "EXPLANATION" | "CHART_REVIEW",
      "artifact": ...
    }

Return:

    HistoryEntryDetail
or a dedicated save result containing the persisted entry.

Also implement:

GET /api/v1/history

GET /api/v1/history/{history_id}

POST /api/v1/history/{history_id}/notes

Do NOT implement:

PATCH /history
DELETE /history
PUT replacing history artifact

============================================================
29. HISTORY LIST
============================================================

GET /api/v1/history

Supported filters:

    symbol
    timeframe
    artifact_type

Pagination:

    keyset/cursor pagination

NOT offset pagination.

Default:

    limit = 20

Maximum:

    limit = 50

Ordering:

    saved_at DESC
    id DESC

Fetch:

    limit + 1

to determine:

    next_cursor

Response:

    {
      items: [...],
      next_cursor: string | null
    }

No total count required.

============================================================
30. CURSOR CONTRACT
============================================================

Cursor encodes only:

    saved_at
    id

Use bounded base64url JSON or an equivalently strict opaque format.

Validate:
- length;
- base64;
- JSON structure;
- exact UTC timestamp;
- UUID.

Invalid cursor:

    INVALID_HISTORY_CURSOR
    HTTP 400

No SQL text or raw exception in response.

The cursor does not need to contain owner identity because owner scoping is
applied independently server-side.

============================================================
31. HISTORY LIST SUMMARY
============================================================

Each summary should contain enough to render without reparsing the entire
artifact, such as:

    id
    artifact_type
    symbol
    timeframe
    technical_bias
    market_data_as_of
    saved_at
    artifact_status
    risk_status
    reconciliation_classification
    feature_version
    strategy_version
    risk_version

Do not expose:

    owner_key
    raw history session
    capture token
    signing metadata/key

============================================================
32. HISTORY DETAIL
============================================================

GET /api/v1/history/{id}

Owner-scoped.

Return:

    summary/provenance
    artifact
    latest_note

The artifact must be reconstructed from persisted canonical payload_json and
validated against the artifact_type's current accepted historical schema.

If stored payload fails its frozen schema unexpectedly:

    return a fixed safe HISTORY_DATA_INTEGRITY_ERROR

Do not silently return partially corrupted data.

Do not recompute market/AI state.

Cross-owner or nonexistent:

    404 HISTORY_NOT_FOUND

============================================================
33. HISTORY NOTE API
============================================================

POST /api/v1/history/{id}/notes

Required:

    X-VSignal-History-Session
    Idempotency-Key

Body:

    {
      "expected_revision": 0,
      "note_text": "..."
    }

Return the new/current note revision.

Cross-owner/nonexistent:

    404 HISTORY_NOT_FOUND

Stale revision:

    409 HISTORY_NOTE_CONFLICT

Same idempotent retry:
    return same revision.

============================================================
34. SAFE ERROR CONTRACT
============================================================

Create stable machine-readable errors.

At minimum:

    HISTORY_UNAVAILABLE
    INVALID_HISTORY_SESSION
    INVALID_HISTORY_CAPTURE
    INVALID_HISTORY_ARTIFACT
    HISTORY_ARTIFACT_TOO_LARGE
    HISTORY_NOT_FOUND
    HISTORY_IDEMPOTENCY_CONFLICT
    HISTORY_NOTE_CONFLICT
    INVALID_HISTORY_CURSOR
    HISTORY_DATA_INTEGRITY_ERROR

Map to appropriate 400/404/409/413/503/500 statuses.

Never return:

- DATABASE_URL;
- signing key;
- session token;
- owner_key;
- SQL statement;
- psycopg error;
- stack trace;
- raw HMAC;
- raw malformed artifact body.

============================================================
35. DATABASE UNAVAILABLE BEHAVIOR
============================================================

Existing Analysis/Explanation/Chart routes must still work when the database
is not configured.

History only should degrade.

If DATABASE_URL is missing/unavailable:

    History operations -> sanitized HISTORY_UNAVAILABLE

Do not make:
    /health
    /analysis
    /explanations
    /chart-review

depend on PostgreSQL availability.

============================================================
36. SIGNING-KEY UNAVAILABLE BEHAVIOR
============================================================

If `VSIGNAL_HISTORY_SIGNING_KEY` is absent:

Existing A3 routes:
    still return normal responses
    but no capture header.

History list/detail/note reads may continue if DB/session permit.

History SAVE that requires capture verification:
    HISTORY_UNAVAILABLE

Do not fabricate a token.

Do not use a default hard-coded signing key.

============================================================
37. HISTORICAL RESEARCH GUARD — REQUIRED A5 REFINEMENT
============================================================

Current six historical guards freeze the WHOLE:

    services/engine/alembic

That was appropriate before product-track database migrations existed, but
A5 now legitimately requires a new migration.

Do NOT disable the guards.

Do NOT move historical baseline SHAs.

Do NOT remove protection from legacy migrations.

Refine the frozen Alembic path from:

    services/engine/alembic

to the exact legacy files that existed in the historical accepted surface:

    services/engine/alembic/env.py
    services/engine/alembic/script.py.mako
    services/engine/alembic/versions/0001_phase6_initial.py
    services/engine/alembic/versions/0002_phase7_backtest_runs.py

Keep:

    services/engine/app/persistence

fully frozen.

============================================================
38. SIX GUARDS TO REFINE IDENTICALLY
============================================================

Update exactly these six guard definitions:

services/engine/research/ml_economic_target/verify.py

services/engine/research/ml_model/verify.py

services/engine/research/r2_dataset/leakage.py

services/engine/research/r2_model/verify.py

services/engine/tests/baseline_diagnosis/test_no_production_change.py

services/engine/tests/ml_dataset/test_no_production_change.py

Their frozen path tuples must remain IDENTICAL.

The historical starting SHAs remain EXACTLY:

baseline_diagnosis:
    a6382c16cd06b774bffed1e06beaa08b77bbd8b1

ml_dataset:
    0fb40e4c14ad156c9e27caa885deed12b1dab005

ml_model:
    1978a2f4518118db2ab987f393870d174486c072

ml_economic_target:
    98da38317bac1147b4c8da206c2a024b9001b52f

r2_dataset:
    715d0bc5008de9ffc1b5b7c5ac2544119203de5d

r2_model:
    0226a2225bfb4e2a313ba83881ecb78b27029d10

Do NOT change any SHA.

============================================================
39. HISTORICAL GUARD TESTS
============================================================

Update:

    services/engine/tests/test_historical_guard_scope.py

Prove:

A. all six guards share the new exact tuple;

B. all historical starting SHAs are unchanged;

C. mutation in frozen production engine still fails;

D. mutation to:
       alembic/env.py
   fails;

E. mutation to:
       0001_phase6_initial.py
       0002_phase7_backtest_runs.py
   fails;

F. adding NEW:
       0003_a5_history_journal.py
   alone is allowed by the historical research guards;

G. adding 0003 plus mutating a legacy frozen migration still fails;

H. app/persistence remains frozen.

This is a scope adaptation for new product-track migration capability, NOT a
research-baseline rewrite.

============================================================
40. MIGRATION TESTS
============================================================

Use the existing disposable PostgreSQL CI database.

Tests must prove:

- upgrading 0001 -> 0002 -> 0003 works;
- existing Phase-6/7 tables remain present;
- existing pre-0003 data remains intact;
- `history_entries` exists;
- `history_note_revisions` exists;
- constraints/indexes exist;
- append-only triggers exist;
- downgrade 0003 -> 0002 removes only A5 objects;
- 0001/0002 behavior remains intact.

Do not touch a real production database.

============================================================
41. HISTORY SERVICE TESTS — STORAGE
============================================================

Integration tests must cover:

- ANALYSIS save;
- EXPLANATION save;
- CHART_REVIEW save;
- NO_TRADE Analysis save;
- risk unavailable Analysis save;
- AI TIMEOUT Explanation save;
- Chart PROVIDER_ERROR save;
- Decimal strings round-trip unchanged;
- UTC timestamps round-trip;
- versions preserved;
- payload digest matches canonical payload;
- raw image absent;
- raw session token absent;
- capture token absent from DB.

============================================================
42. CAPTURE SIGNING TESTS
============================================================

No network required.

Test:

- valid ANALYSIS sign/verify;
- valid EXPLANATION sign/verify;
- valid CHART_REVIEW sign/verify;
- payload mutation fails;
- artifact-type swap fails;
- truncated token fails;
- invalid base64 fails;
- bad digest fails;
- wrong key fails;
- secret never appears in token;
- secret never appears in error;
- compare uses constant-time verification path;
- missing key returns unavailable behavior, not application import failure.

============================================================
43. OWNER ISOLATION TESTS
============================================================

Create owner A and owner B.

Prove:

- A list sees only A;
- B list sees only B;
- A cannot fetch B detail;
- A cannot write note to B entry;
- cross-owner returns 404;
- raw session token is never persisted;
- owner_key is deterministic for same session;
- owner_key differs across sessions;
- invalid session rejected before DB work where possible.

============================================================
44. IDEMPOTENCY / CONCURRENCY TESTS
============================================================

History save:

- same key + same artifact => same entry;
- same key + different artifact => 409;
- two concurrent same-key writes => one durable entry;
- two intentional different idempotency keys => two records.

Notes:

- first note revision = 1;
- second expected_revision=1 => revision 2;
- stale expected_revision => 409;
- duplicate retry => same revision;
- same idempotency key + different text => 409;
- concurrent writers cannot both create revision N+1.

============================================================
45. APPEND-ONLY DATABASE TESTS
============================================================

Direct SQL:

    UPDATE history_entries
    DELETE history_entries

must fail.

Direct SQL:

    UPDATE history_note_revisions
    DELETE history_note_revisions

must fail.

This must be DB enforcement, not merely absence of repository methods.

============================================================
46. NEW ENGINE API MODULE
============================================================

Use new sibling product API files under:

    app/api/

e.g.:

    history.py
    history_upload.py / history_body.py

Do not modify:

    app/api/market_data.py

Register History router in:

    app/main.py

Updating `app/main.py` is allowed under the accepted historical-guard scope.

Update FastAPI app version if the repo convention requires it.

============================================================
47. PACKAGE INSTALLABILITY
============================================================

Because `pyproject.toml` uses an explicit package list, include:

    app.history

so a non-editable/packaged install does not omit the new A5 package.

Do NOT use this task as an excuse for a broad unrelated packaging rewrite.

Do not alter unrelated package behavior.

============================================================
48. NEXT BFF HISTORY ROUTES
============================================================

Create same-origin BFF routes such as:

    GET/POST /api/history

    GET /api/history/[id]

    POST /api/history/[id]/notes

Browser must never call engine History routes directly.

BFF owns:
- anonymous session cookie;
- forwarding X-VSignal-History-Session;
- bounded JSON body;
- Idempotency-Key validation;
- capture-token forwarding;
- response Zod validation;
- sanitized errors;
- Cache-Control: no-store.

============================================================
49. HISTORY BFF TRANSPORT DEADLINE
============================================================

Use the accepted D97 `callEngine()` lifecycle.

Do not create an alternative fetch helper.

Add a finite A5 BFF safety ceiling, e.g.:

    HISTORY_BFF_TIMEOUT_MS = 15_000

This covers:
    fetch
    +
    body consumption

as D97 requires.

History does not call Binance/Gemini and should not need AI-length deadlines.

This is a transport ceiling, not a production SLO.

============================================================
50. BFF COOKIE CONTRACT
============================================================

Implement a server-only helper for:

    vsignal_history_session

Do not create it in client JavaScript.

When absent:
- generate securely;
- attach Set-Cookie on the History BFF response.

Properties:

    HttpOnly
    SameSite=Lax
    Path=/
    Secure in production

No sensitive token in:
- response JSON;
- console;
- React state;
- URL;
- logs.

Unit test Set-Cookie attributes.

============================================================
51. HISTORY FRONTEND CONTRACTS
============================================================

Create strict Zod contracts for:

- HistoryEntrySummary;
- HistoryListResponse;
- HistoryEntryDetail;
- HistoryNoteRevision;
- History errors;
- artifact discriminated union.

Do not duplicate Analysis/Explanation/Chart schemas manually.

Reuse imported existing A4 schemas.

For example:

artifact_type == ANALYSIS
    -> decisionSupportAnalysisSchema

artifact_type == EXPLANATION
    -> explanationHttpResponseSchema

artifact_type == CHART_REVIEW
    -> chartReviewResultSchema

============================================================
52. A4 ANALYSIS WORKFLOW INTEGRATION
============================================================

Extend analysis workflow state to retain:

    current savable artifact
    current capture token

After deterministic Analysis:

    savable type = ANALYSIS

After Explanation response:

    savable type = EXPLANATION

because that response contains the exact updated Analysis snapshot paired
with the AI outcome.

Selection change clears:
- analysis;
- explanation;
- capture token;
- save idempotency state.

New Analysis clears old save state.

============================================================
53. ANALYSIS SAVE UX
============================================================

After a valid savable result, show:

    Simpan ke Riwayat

Do NOT automatically save every Analysis.

Manual user intent only.

States:

idle:
    Simpan ke Riwayat

saving:
    Menyimpan...

success:
    Tersimpan di Riwayat

error:
    Riwayat belum dapat disimpan.
    Coba Lagi

Retry uses same idempotency key for the same pending artifact.

If artifact changes:
    generate a new idempotency key.

If no capture token:
    disable save
    show safe copy such as:
        Penyimpanan riwayat sedang tidak tersedia.

Do not imply Analysis itself failed.

============================================================
54. CHART REVIEW SAVE UX
============================================================

After Chart Review HTTP result exists:

    Simpan ke Riwayat

Save exactly:

    CHART_REVIEW result
    +
    capture token

Never resend:
- screenshot;
- File object;
- object URL;
- base64 bytes

to the History endpoint.

Changing file/symbol/timeframe clears current savable artifact/token.

============================================================
55. ACTIVATE HISTORY NAVIGATION
============================================================

Current A4 nav shows:

    Riwayat — Segera hadir

A5 activates it.

Desktop/mobile navigation:

    Analisis
    Review Chart
    Riwayat

Scanner remains:

    Scanner — Segera hadir
    aria-disabled=true

Do not activate Scanner.

============================================================
56. HISTORY PAGE
============================================================

Create:

    /history

Primary title:

    Riwayat Analisis

Include transparent session notice, e.g.:

    Riwayat ini tersimpan untuk browser ini dan belum terhubung ke akun.
    Sinkronisasi lintas perangkat akan tersedia setelah sistem akun
    ditambahkan.

Do not imply permanent identity.

============================================================
57. HISTORY LIST UI
============================================================

Cards/list items show:

- artifact type:
      Analisis
      Analisis + AI
      Review Chart
- symbol;
- timeframe;
- Technical Bias when applicable;
- historical market-data timestamp;
- saved timestamp;
- relevant AI/reconciliation status if useful.

Filters:

    Symbol
    Timeframe
    Jenis

Pagination:

    Muat lebih banyak

using server next_cursor.

Changing filters:
    resets the list/cursor.

No infinite auto-scroll required.

============================================================
58. HISTORY EMPTY / ERROR STATES
============================================================

Empty:

    Belum ada analisis yang disimpan.

History unavailable:

    Riwayat sedang tidak tersedia.

No fake sample history.

No fixture fallback.

No localStorage fallback.

============================================================
59. HISTORY DETAIL ROUTE
============================================================

Create:

    /history/[id]

This page renders ONLY the persisted artifact.

It must NOT call:

    /api/analysis
    /api/explanations
    /api/chart-review
    Binance
    Gemini

when opening a historical item.

Use existing A4 cards/views where appropriate.

============================================================
60. ANALYSIS HISTORY DETAIL
============================================================

For ANALYSIS:

render stored:

- Market Overview;
- Technical Analysis;
- Risk Scenario;
- Quality Notes;
- version/provenance;
- saved timestamp.

Clearly label the surface as:

    Snapshot Historis

Do not label stored close as live/current market price.

============================================================
61. EXPLANATION HISTORY DETAIL
============================================================

For EXPLANATION:

render stored:

    response.analysis
    response.ai_explanation

using the same hierarchy as A4:

deterministic Analysis first,
AI Explanation second.

No Gemini request.

No "refresh explanation" automatically.

If historical AI status was TIMEOUT, display that historical status.

Do not convert it into a new attempt.

============================================================
62. CHART REVIEW HISTORY DETAIL
============================================================

For CHART_REVIEW:

reuse/refactor:

    ChartReviewResultView

so it can render stored result.

Preserve:

authoritative backend snapshot
    BEFORE
reconciliation/warnings
    BEFORE
image-derived extraction.

No screenshot preview exists historically because A5 does not store raw
image.

It is acceptable to show:

    image digest

as secondary audit metadata.

============================================================
63. JOURNAL NOTE UI
============================================================

On History detail page:

section:

    Catatan Jurnal

Textarea:
    max 4000 characters

Button:

    Simpan Catatan

No autosave.

Show current revision subtly if useful.

On first save:

    expected_revision = 0

On later edit:
    expected_revision = current revision.

On conflict:

    Catatan ini berubah sejak terakhir dimuat.
    Muat ulang catatan terbaru sebelum menyimpan lagi.

Do not silently overwrite a newer revision.

============================================================
64. NOTE XSS SAFETY
============================================================

Journal note is plain text.

Do not render HTML.

Do not use dangerouslySetInnerHTML.

Tests should include:

    <script>alert(1)</script>

and prove it renders as text.

============================================================
65. HISTORY DETAIL DATA FIDELITY
============================================================

Historical detail must prove values are historical, not current.

Test with:

stored:
    reference_entry = X
    market_data_as_of = T1

current Analysis fixture:
    reference_entry = Y
    market_data_as_of = T2

Opening history detail must display:

    X
    T1

and make ZERO call to Analysis endpoint.

============================================================
66. FRONTEND RACE / SAVE SAFETY
============================================================

If user:

1. starts save for BTC/H1;
2. changes Analysis selection;
3. old save resolves later;

the old save response must not mark the NEW artifact as saved.

Use request IDs and/or AbortController where appropriate.

Same principle for Chart Review.

Abort errors are not shown as system failures.

============================================================
67. NO LOCAL HISTORY DATABASE
============================================================

Forbidden:

    localStorage history
    sessionStorage history
    IndexedDB history
    browser-only fake database

PostgreSQL A5 service is authoritative.

The cookie is only the anonymous access capability, not History content.

============================================================
68. NO AUTH UI
============================================================

A5 must not add:

    Login
    Register
    Email
    Password
    Google Login
    Avatar
    Profile
    Sign Out

That is A7.

Do not create a fake account merely to make History "multi-user".

============================================================
69. NO DELETE YET
============================================================

A5 does not implement:

    Delete History
    Clear History
    Archive

because History artifact rows are append-only.

Document:

retention/deletion/legal policy is A7 scope.

Do not imply data can never legally be removed in the final product.

============================================================
70. NO SCANNER
============================================================

A6 remains locked.

Do not use History work to implement:
- Scanner;
- Daily Signals;
- watchlist backend;
- scheduled jobs.

============================================================
71. NO LIVE PROVIDER TEST
============================================================

A5 does not require new Binance/Gemini evidence.

Do NOT make:

    live Binance request
    live Gemini request

during implementation/testing.

A5 tests must be offline regarding market/AI providers.

============================================================
72. ENGINE API TESTS
============================================================

Add offline API tests proving:

Existing routes:
- Analysis body unchanged with capture header enabled;
- Explanation body unchanged;
- Chart Review body unchanged;
- missing signing key => no capture header;
- malformed signing config never crashes accepted A3 route.

History:
- save valid ANALYSIS;
- save valid EXPLANATION;
- save valid CHART_REVIEW;
- invalid capture rejected;
- tampered body rejected;
- wrong artifact token rejected;
- oversized body rejected before persistence;
- owner isolation;
- list;
- cursor;
- detail;
- notes;
- safe DB/config failure;
- no raw diagnostics.

============================================================
73. EXISTING A3 RESPONSE CONTRACT REGRESSION
============================================================

Add explicit regression tests that compare response BODY before/after capture
header support.

The only externally visible A5 extension to existing successful routes should
be:

    optional X-VSignal-History-Capture header.

Do not change body fields or status semantics.

============================================================
74. FRONTEND UNIT TESTS
============================================================

Extend Vitest coverage.

At minimum:

capture-token handling:
- valid forwarded token retained;
- missing token -> save unavailable;
- malformed token not trusted;
- selection clears token;
- Explanation token replaces Analysis token.

save:
- no auto-save;
- manual save;
- idempotency key reused on retry;
- new artifact -> new key;
- stale save completion cannot mark new artifact saved.

History BFF:
- HttpOnly cookie generated;
- same cookie reused;
- Secure in production;
- session never appears in JSON;
- only allowlisted filters forwarded;
- invalid UUID/idempotency rejected;
- bounded 1 MiB save body;
- bounded note body;
- no-store;
- sanitized engine error;
- D97 transport behavior preserved.

contracts:
- list/detail/note valid;
- malformed rejected;
- artifact discriminated union exact.

History UI:
- empty;
- populated;
- filters reset cursor;
- load more;
- detail uses stored snapshot only;
- note save;
- note conflict;
- script text escaped;
- no delete action.

============================================================
75. PLAYWRIGHT E2E
============================================================

Keep all network mocked/offline.

Add scenarios such as:

Scenario 1 — Analysis save:
- open `/`;
- Analyze;
- mocked Analysis BFF returns valid capture header;
- click Simpan ke Riwayat;
- save succeeds;
- navigate Riwayat;
- item visible.

Scenario 2 — Explanation exact pairing:
- initial analysis snapshot X;
- Explanation response analysis snapshot Y;
- Explanation capture token corresponds to Y;
- save;
- History detail displays Y + stored AI result, never X.

Scenario 3 — Chart Review:
- perform mocked Review;
- save;
- History detail displays stored authoritative snapshot +
  non-authoritative extraction;
- no screenshot bytes/history upload occur.

Scenario 4 — Journal note:
- open historical detail;
- add note;
- save;
- stored note visible.

Scenario 5 — mobile:
- 320/375;
- Riwayat navigation usable;
- no horizontal overflow.

Scenario 6 — historical detail network safety:
- visiting `/history/<id>` must fail the test if browser calls:
      /api/analysis/**
      /api/explanations/**
      /api/chart-review/**
- only History endpoint is allowed.

============================================================
76. PLAYWRIGHT SERVER ISOLATION
============================================================

Preserve:

    reuseExistingServer: false

Do not regress the D96 protection.

VSignal identity assertion remains.

No Smartin process/reference may become A5 evidence.

============================================================
77. FRONTEND ACCESSIBILITY
============================================================

History UI must preserve A4 baseline:

- semantic headings;
- accessible nav;
- labeled filters;
- keyboard-accessible history cards/links;
- textarea label;
- button focus;
- aria-live for save errors/status;
- touch targets >=44px;
- no horizontal overflow;
- no color-only meaning.

============================================================
78. COPY
============================================================

Primary UI remains Bahasa Indonesia.

Preferred terms:

    Riwayat Analisis
    Snapshot Historis
    Catatan Jurnal
    Simpan ke Riwayat
    Tersimpan di Riwayat
    Muat lebih banyak

Do not relabel Signal Strength as Confidence.

Do not add profitability/prediction claims.

============================================================
79. ENV DOCUMENTATION
============================================================

Update root:

    .env.example

Add only a placeholder/comment for:

    VSIGNAL_HISTORY_SIGNING_KEY=

Never commit a real secret.

Explain:
- server-side only;
- >=32 bytes;
- used only to authenticate exact A5 savable artifacts.

Do not add signing key to apps/web environment.

============================================================
80. SELF-REVIEW — TRUST BOUNDARY
============================================================

Before commit prove:

A. fabricated browser analysis JSON cannot be saved without valid engine
   capture token;

B. one-byte payload mutation fails;

C. token cannot be replayed across artifact types;

D. raw anonymous history session is never stored;

E. browser JS cannot read HttpOnly session;

F. owner A cannot enumerate/read/write owner B;

G. historical detail makes no market/Gemini request;

H. raw image is never stored;

I. Explanation historical artifact remains paired with exact
   response.analysis;

J. changing versions later does not mutate old row;

K. notes append revisions rather than UPDATE;

L. no DELETE/UPDATE works against immutable history tables.

============================================================
81. SELF-REVIEW — FAILURE MODES
============================================================

Also prove:

- missing DATABASE_URL:
      core A3 remains working;
      History safe unavailable;

- missing signing key:
      core A3 remains working;
      capture header absent;
      save safe unavailable;

- malformed capture token:
      no DB write;

- invalid session:
      no DB write;

- oversized artifact:
      rejected before full materialization;

- invalid cursor:
      no SQL error leak;

- stale note revision:
      no overwrite;

- database exception:
      no database URL/SQL leak;

- concurrent duplicate save:
      no duplicate for same idempotency key.

============================================================
82. SELF-REVIEW — HISTORICAL RESEARCH
============================================================

Prove:

- `app/persistence/` unchanged;
- 0001 unchanged;
- 0002 unchanged;
- all six guard baseline SHAs unchanged;
- all six guards identical;
- new 0003 allowed;
- frozen legacy mutation still detected;
- no research result/evidence regenerated;
- 2025 predictive data remains unconsumed;
- 2026 holdout untouched.

============================================================
83. DOCUMENTATION
============================================================

Create:

    docs/A5_HISTORY_JOURNAL.md

Create:

    reviews/OPTION_A_A5_REVIEW_CHECKLIST.md

Save this exact prompt as:

    prompts/OPTION_A_A5_HISTORY_JOURNAL_PROMPT.md

Update:

    CURRENT_PHASE.md
    README.md
    docs/ROADMAP.md
    docs/DECISIONS.md
    docs/PRODUCT_ARCHITECTURE.md
    docs/PRODUCT_DECISION_SUPPORT_SPEC.md
    docs/PRODUCT_UX_CONTENT_GUIDE.md
    docs/TESTING_STRATEGY.md
    .env.example

Do not rewrite unrelated accepted history.

============================================================
84. DECISION
============================================================

Add:

    D99 — A5 Analysis History / Journal implementation

D99 must record:

- new sibling `app/history`;
- new 0003 migration;
- exact artifact capture/signing trust boundary;
- anonymous browser-scoped capability isolation;
- explicit statement that this is NOT full auth;
- append-only history artifacts;
- append-only journal note revisions;
- idempotency;
- cursor pagination;
- no raw screenshots;
- no recomputation on historical detail;
- required historical-guard Alembic refinement;
- historical baseline SHAs unchanged;
- no live Binance/Gemini;
- test evidence;
- A5 = REVIEW_PENDING.

Do NOT mark A5 accepted.

============================================================
85. STATUS AFTER IMPLEMENTATION
============================================================

Set:

A0 = DONE / ACCEPTED
A1 = DONE / ACCEPTED
A2 = DONE / ACCEPTED
A3 = DONE / ACCEPTED
A4 = DONE / ACCEPTED

A5 = REVIEW_PENDING

A6 = LOCKED / FUTURE
A7 = LOCKED / FUTURE

Explicitly document:

A7 still owns:
- real authentication;
- account identity;
- cross-device History;
- anonymous-history claim/migration;
- session revocation;
- retention/deletion policy;
- rate limiting;
- deployment hardening.

============================================================
86. ENGINE VALIDATION
============================================================

From:

    services/engine

Run:

    ./\.venv/bin/ruff check .
    ./\.venv/bin/pytest -q tests/test_historical_guard_scope.py
    ./\.venv/bin/pytest -q tests/history
    ./\.venv/bin/pytest -q tests/api
    ./\.venv/bin/pytest -q

If the exact local venv path differs, use the repository's established
equivalent, but report the exact commands.

No live Binance/Gemini.

============================================================
87. WEB VALIDATION
============================================================

From:

    apps/web

Run:

    pnpm lint
    pnpm typecheck
    pnpm test:run
    pnpm build
    pnpm test:e2e

All automated network must remain mocked/offline where market/AI is involved.

============================================================
88. FULL CI
============================================================

Push and wait for normal GitHub Actions.

Required:

web:
    success

engine:
    success

PostgreSQL CI service should support A5 integration tests.

Do not call implementation complete with red CI.

============================================================
89. EXPECTED SCOPE
============================================================

Expected new/modified executable areas:

    services/engine/app/history/
    services/engine/app/api/history*.py
    services/engine/app/main.py
    services/engine/alembic/versions/0003_a5_history_journal.py
    services/engine/pyproject.toml
    existing A3 route files ONLY for optional capture-header emission
    apps/web/ A5/BFF/history integration

Required compatibility refinements:

    six historical guard files
    test_historical_guard_scope.py

Docs/tests as described.

ZERO intentional behavior changes under:

    services/engine/app/persistence/
    services/engine/app/features/
    services/engine/app/signals/
    services/engine/app/risk/
    services/engine/app/market_data/
    services/engine/app/reference_quotes/
    services/engine/app/analysis/
    services/engine/app/explanations/
    services/engine/app/chart_review/

Do not modify accepted domain engines to fit History.

============================================================
90. GIT
============================================================

Prefer ONE implementation + self-hardening commit directly on:

    65f5796f056db716bbca24f10155b5c26cb980d2

Preferred message:

    feat: add auditable analysis history and journal

Do not intentionally create a sequence of little fix commits that the
self-review above should have caught.

Push:

    origin/main

============================================================
91. FINAL REPORT
============================================================

Return exactly structured as:

# VSignal A5 Analysis History / Journal Report

Status:
PASS / FAIL

Git:
- exact SHA
- parent SHA
- commit message
- changed files
- push result
- working tree

Architecture:
- new app/history package
- 0003 migration
- DB tables
- append-only guarantees
- exact artifact model
- capture-token design
- owner-isolation design
- explicit statement that it is NOT full auth

Capture trust boundary:
- Analysis header
- Explanation header
- Chart Review header
- payload canonicalization
- HMAC verification
- tamper test
- cross-type replay test
- missing-key behavior

History API:
- save
- list
- detail
- notes
- error codes
- request size bounds
- no recomputation

Isolation:
- HttpOnly cookie attributes
- BFF forwarding
- raw token storage = none
- owner A/B proof
- cross-owner response semantics

Persistence:
- entry fields
- note revision fields
- idempotency
- concurrency
- cursor pagination
- DB triggers
- Decimal/timestamp fidelity
- no raw image

Historical-guard refinement:
- exact old frozen path replaced
- exact new frozen Alembic files
- six guard files
- baseline SHAs unchanged
- 0003 allowed
- 0001/0002 mutations still detected
- app/persistence unchanged

Frontend:
- active Riwayat navigation
- Analysis save
- Explanation save after snapshot replacement
- Chart Review save
- history list
- filters
- pagination
- detail
- journal notes
- anonymous-browser transparency copy
- no fake login
- no localStorage history

Tests:
- focused History count
- API count
- historical guard count
- total engine pytest count
- web Vitest count
- Playwright count
- lint
- typecheck
- build

CI:
- exact run ID
- exact head SHA
- engine result
- web result

Network:
- no live Binance
- no live Gemini

Scope:
- Phase-6 persistence untouched
- deterministic engine untouched
- A6 not started
- A7 not started
- research evidence unchanged
- 2025 predictive model performance still unconsumed
- 2026 holdout untouched

Phase:

A0 = DONE / ACCEPTED
A1 = DONE / ACCEPTED
A2 = DONE / ACCEPTED
A3 = DONE / ACCEPTED
A4 = DONE / ACCEPTED
A5 = REVIEW_PENDING
A6 = LOCKED / FUTURE
A7 = LOCKED / FUTURE

End exactly:

A5 implementation and pre-review hardening are complete and ready for
external review. History preserves exact engine-produced artifacts through
signed capture tokens, isolates anonymous browser-scoped records without
pretending to provide full account authentication, stores immutable
historical snapshots with append-only journal revisions, and performs no
historical market/AI recomputation; A5 remains REVIEW_PENDING.
