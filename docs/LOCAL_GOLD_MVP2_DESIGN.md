# Owner-local Gold MVP 2: automatic M15 monitoring — design freeze

**Status: DESIGN ONLY. Nothing here is implemented, authorized or
scheduled.** No MT5 run, provider request, notification, deployment or
production change is proposed by this document. It extends the accepted
MVP 1 contracts; it does not redesign them.

Baseline: `282b1f0380e23768f35e4850f2d8da250eecc555`. MVP 1 is
`ENGINEERING ACCEPTED` + `SYNTHETIC OWNER UAT ACCEPTED` and **NOT**
`LIVE OPERATIONAL READY` (see `LOCAL_GOLD_MVP1.md`). **No real Monex
integration has passed.** Every statement below that depends on real
broker behaviour is written as a requirement to be proven, never as an
established fact.

## 1. What MVP 2 is

MVP 1 verifies **one candle, when the owner asks**: the owner runs the MT5
script by hand, the bridge witnesses one file, and Check Now compares it.
MVP 2 removes the manual step and nothing else: the same evidence
contract, the same decision authority, the same gates, running once per
completed M15 candle while the owner has monitoring on.

MVP2-A is **M15 only**. A second timeframe (H1) is on the roadmap as its
own separately reviewed phase, MVP2-E, under the independence rules in
§12, MVP2-E — it is not folded into any earlier phase.

Non-goals, permanently: no trading decision authority of its own, no
order placement, no AutoTrading change, no cloud scheduler, no
multi-tenant service, no public surface, and no cross-timeframe
confluence rule. `CrossAssetAnalysisService`
remains the sole BUY/SELL/NO_TRADE source; broker evidence may only
corroborate or block it.

### What MVP 1 already gives us

| Contract | Reused unchanged in MVP 2 |
| --- | --- |
| `BrokerEvidence` (frozen, `extra="forbid"`) | yes |
| `ApprovedPolicy` (fixed broker scope, 20+ bounds) | yes, three fields proposed (§6, §10); none in MVP2-A |
| `broker_freshness` / `reference_freshness` / `quote_eligibility` / `compare` | yes |
| `Journal` tables `state` / `evidence` / `alerts`, `event_key` PK, `bar_key` UNIQUE | yes |
| Server-issued single-use capture challenge | extended to a per-candle rolling issue (§3) |
| `reserve_alert` / `export_one` / `_cancel_pending` / `_withdraw_export` | yes |
| Loopback `_guard`: flag, client host, two distinct >=32-char tokens, bearer | yes |
| Compile-disabled `VSigGoldNotificationSender.mq5` | yes, still disabled (§8) |

## 2. Automatic detection of completed M15 candles

**The hard constraint:** an MT5 *script* runs once and exits. MVP 1's
capture happened because a person pressed run. Nothing in MVP 1 can make
the terminal act on its own, so "automatic" requires a terminal-side
component that MVP 1 never had. This is the single largest new risk in
MVP 2 and the first owner decision (§11, D1).

Three candidates, with the recommendation first:

1. **Expert Advisor on its own chart** (`VSigGoldAutoSnapshot.mq5`).
   `OnTimer` at a few seconds, writing a snapshot once per newly
   completed M15 bar. Same static-gate discipline as the MVP 1 script:
   no `OrderSend`, no `CTrade`, no `WebRequest`, no sockets, no
   `#import`, no account identity, no `FILE_COMMON`. Needs its own chart,
   must never be attached to the SAS StarEA chart, and needs explicit
   owner approval to install. An EA is still not a trading robot: with
   no trade functions compiled in, enabling it changes nothing about
   order execution, and AutoTrading stays off.
2. Host-side scheduler driving the terminal — rejected: there is no
   supported way to make a Wine-hosted terminal run a script on a
   schedule without the owner, and faking input is unacceptable.
3. Owner keeps pressing run — rejected: that is MVP 1.

**D1 is DESIGN APPROVED (PM, 2026-11-05):** a dedicated non-trading MT5
EA on an isolated chart is the approved *design* for future automatic
capture. The approval covers the design only. It grants **no**
compilation, **no** installation, **no** live connection and **no**
trading permission; each of those remains its own gate (§11.3). Until
they are given, the EA exists as reviewed source that is never built and
never attached to a chart.

**Bar-boundary rule.** The EA acts only on a *completed* bar, exactly as
MVP 1's script does: two-bar `CopyRates`, `closed = pair[0]`,
`running_open = pair[1].time`, `closed.time + PeriodSeconds(period) <=
running_open`, and a session-count check. It writes one file per bar key
and never overwrites one the bridge has not consumed.

**Candle identity.** `bar_key` already exists and is `UNIQUE`. MVP 2 makes
it the spine of the whole loop: one capture, one evidence row, one
comparison, at most one alert per `bar_key`. A second snapshot for a bar
key already recorded is rejected as a duplicate, not merged.

**Market closure is normal.** No bar means no snapshot, and that is
silence, not failure. The bridge distinguishes "nothing written" from
"written but unreadable" today (`SOURCE_UNAVAILABLE` vs
`INVALID_SNAPSHOT`); MVP 2 adds "expected no bar: session closed" as a
third, non-alarming state driven by the approved session calendar, which
is itself an approval item (§11, D4).

## 3. Snapshot bridge: identity, integrity, provenance, timestamps

The bridge becomes a long-running local process (`--monitor`) instead of
a one-shot `--watch`. Everything it validates today it still validates.

- **Identity.** Exact demo flag, `Monex-Demo`, `XAUUSD.m`, `M15`,
  connected terminal. Any mismatch invalidates the source and stops the
  loop; it never downgrades to a warning.
- **Integrity.** `snapshot_sha256` unique, `nonce` unique, strictly
  increasing `tick_time_server` and `tick_time_msc_raw`, full OHLC
  relations, finite decimals, `ask >= bid`. A file that fails any check
  is an `INVALID_SNAPSHOT`, and the source is marked invalid rather than
  skipped quietly.
- **Provenance.** The per-candle challenge replaces MVP 1's one-shot. The
  backend issues a challenge bound to `(RUN_ID, bar_key)`; the bridge
  writes it into the watched folder before the bar closes; the EA echoes
  it; the backend consumes it exactly once. A snapshot with no binding,
  a stale binding or another bar's binding is refused. **What this proves
  is unchanged and must keep being stated plainly: execution order, not
  tick freshness and not the broker's UTC offset.**
- **Timestamps.** `terminal_capture_utc` stays rejected when
  client-supplied. The host observation window
  (`host_observed_before_utc` / `host_observed_after_utc`) bounds when the
  file appeared, never when the tick was captured. `capture_after_utc` is
  server-derived, and the whole model is revalidated after it is
  inserted, exactly as in 1B.
- **Backpressure.** If the bridge falls behind, it processes the newest
  unconsumed bar and records the skipped ones as gaps. It never
  back-fills a bar whose challenge has expired.

## 4. Broker UTC/DST and host-clock verification

**Nothing here may be inferred.** MVP 2 must not derive a DST rule from
observed offsets, a screenshot or a simulator, and the code must keep
refusing to.

Requirements to be satisfied *before* any real-broker phase (MVP2-D), not
by it:

1. A dated broker UTC/DST rule, or authoritative evidence of no DST, with
   the transition dates it covers, recorded as `utc_dst_proof_id`.
2. Independent host-clock proof: a documented synchronization source and
   a measured bound, recorded as `host_clock_proof_id` with
   `max_host_clock_drift_seconds`.
3. An observation bound, `max_host_observation_seconds`.
4. Behaviour at a transition: the approved rule must state what happens
   in the ambiguous or skipped local hour. Absent that, MVP 2 refuses to
   map those bars and reports `UNAVAILABLE` rather than guessing.

All four already exist as `ApprovedPolicy` fields. MVP 2 adds no new way
to bypass them, and the absence of an approved policy keeps every state
at `UNAVAILABLE` with zero provider spend.

## 5. Canonical decision authority

Unchanged and non-negotiable. `CrossAssetAnalysisService` produces
BUY/SELL/NO_TRADE from the canonical provider series. Broker evidence may
only:

- corroborate (comparison within the approved bound -> `VERIFIED`), or
- block (`MISMATCH`, `STALE`, `UNAVAILABLE`).

It may never change direction, entry, stop or target, and no automatic
path may invent a decision when the analysis service declines to produce
one. `NO_TRADE` stays silent: no alert, no export, no notification.

## 6. Reconciliation and stale-data rejection

Per completed bar, in order: broker freshness, reference freshness,
candle alignment (`closed_open_server` minus the approved offset must
equal the reference bar open), price comparison against
`max_price_delta`, then quote eligibility for alerts only. Any failure
ends that bar's cycle with a recorded reason.

**Three policy fields are proposed in total** across this design: the
two self-stop bounds here, plus the provider budget in §10. All three
default to a refusal, all three are set by D5, and **none of them is
added in MVP2-A**.

- `max_consecutive_mismatches` — after N consecutive `MISMATCH` bars the
  monitor stops itself and requires an owner restart, rather than
  grinding on against a feed that has drifted.
- `max_missed_bars` — after N expected-but-absent bars during an open
  session, the monitor stops itself and says so.

The third, `max_provider_calls_per_day`, is described under Budget in
§10. Unset means the monitor keeps reporting per-bar states without
self-stopping, and makes no provider call at all.

## 7. Monitoring lifecycle

| Event | Behaviour |
| --- | --- |
| Start | Requires a fresh `VERIFIED` comparison, as today. Opens a session bound to `RUN_ID` with a deadline of `max_monitor_gap_seconds`. |
| Normal tick | `refresh_running` extends the deadline only when a new capture lands inside the session. |
| Stop | Cancels reserved alerts and withdraws any exported handoff (`_cancel_pending`). |
| Backend restart / crash | `RUN_ID` changes, so the old session can never resume. The monitor comes back **stopped**, with the reason recorded. This is deliberate: a session that outlives the process it was verified in is not a verified session. |
| Host sleep / wake | Indistinguishable from a crash gap by design. On wake the deadline has lapsed, the session is closed, and a new Start needs a fresh Check Now. |
| Gap inside the deadline | Recorded as a session gap on the evidence (`session_gap` already exists) and surfaced; an alert is refused for any bar whose capture falls outside a live session. |
| Duplicate prevention | `bar_key UNIQUE` plus `event_key` primary key, plus the per-candle challenge. Three independent barriers. |
| Journal growth | Evidence capped at the latest 100 rows, alert rows older than 30 days removed on reservation — unchanged. Audit history (§9) gets its own capped table. |

**No automatic restart.** If the monitor stops for cause, a human starts
it again. An auto-restarting monitor would silently paper over exactly
the conditions these gates exist to surface.

## 8. Smart alerts and the notification path

Reservation keeps every MVP 1 gate: device bound, BUY/SELL only,
instrument/timeframe/provider scope, policy validity window, no broker or
reference staleness, matching candle, `quote_eligibility == ELIGIBLE`,
within the expiry window, inside a started session, latest nonce,
source not invalidated, consent on, cooldown elapsed, and
`delivery='DISABLED'` on insert.

MVP 2 changes one thing: reservation is attempted automatically once per
completed bar instead of once per Check Now. Everything else — expiry,
cooldown, one alert per candle, withdrawal on Stop, on revoked consent
and on an invalidated source, and the recorded withdrawal failure when a
file will not unlink — is the 1D behaviour, reused.

**Delivery stays DISABLED.** `VSigGoldNotificationSender.mq5` keeps live
send compiled out behind an undefined `VSIGNAL_LIVE_SEND`. The
architecture for later authorization is: the engine exports one handoff
file; a separate, manually run sender consumes it and sends; send status
is **not** handset receipt and must never be displayed as such. Enabling
it is a separate owner gate with its own UAT (MVP2-D), and no phase
before D may define the symbol, ship a scheduled sender or add a push
transport.

## 9. Dashboard, health and audit

The existing `/gold` page gains a monitoring section; no new app, no new
route family.

- **Health indicators**: session state (STOPPED / OBSERVING / STOPPED FOR
  CAUSE), last completed bar key and its verdict, time since last
  capture against `max_monitor_gap_seconds`, bridge liveness, policy
  validity window, consent and device-binding state, delivery state.
- **Error reasons**: the existing reason strings, shown per bar rather
  than only for the latest check. Each failure says what was refused and
  why, in the words the engine already uses.
- **Audit history**: a capped `cycles` table — bar key, capture window,
  verdict, reason, alert outcome, delivery outcome — read-only in the UI,
  newest first. It records what happened; it is not a performance record
  and must not be presented as one.
- **Honesty rules carried over**: `SIMULATED` labelling under demo mode,
  "not Monex or Twelve Data verification" where synthetic, capture
  binding described as execution order only.

## 10. Security, budgets, gates, testing

- **Boundaries unchanged.** Loopback binding, flag off by default, two
  distinct >=32-character tokens, constant-time comparison, owner token
  only in page memory and the server route, journal `0600`, no
  `NEXT_PUBLIC` exposure, `/gold` and `/api/local-gold/*` 404 in
  production. The EA adds a new local file path and no new network path.
- **Budget.** One provider fetch per completed bar at most, deduplicated
  by bar key, with a daily cap (`max_provider_calls_per_day`, the third
  of the three proposed policy fields — see §6) that fails closed to the
  current behaviour —
  zero calls — when unset. Market-closed periods must cost nothing.
- **Approval gates**, each explicit and separate: install the EA; attach
  it to a dedicated chart; approve the policy (UTC/DST, host clock,
  rights, bounds, tolerance); approve the quote/spread policy; attest the
  device binding; authorize one real-broker run; authorize one handset
  send. No phase may bundle two of these.
- **Testing.** Synthetic fixtures for every automatic path, including a
  simulated clock for bar boundaries, sleep/wake and crash recovery;
  negative paths first (duplicate bar, missing bar, stale binding,
  invalidated source, revoked consent mid-session); `mt5-static` extended
  to cover the EA source with the same forbidden-symbol gate; existing
  `tests/local_gold` suites kept green; one synthetic owner UAT per
  phase, and the real-broker UAT only in MVP2-D.

## 11. Open decisions, by the gate they block

Decisions are grouped by what they hold up. A decision in a later group
never blocks an earlier phase.

### 11.1 Required before MVP2-A implementation

**None outstanding.** D7 — retention and row cap for the cycle audit
history — is **APPROVED at 1,000 rows** (PM, 2026-11-05), with
transactional pruning and the authority-preservation rules in §12,
MVP2-A. MVP2-A is engine-only, synthetic and M15-only, so nothing else
gates it; see §12 and §14.

### 11.2 Required before MVP2-B bridge development

**None outstanding.** Both decisions that shape the bridge's contract
with the EA source are approved, for the design only:

| # | Decision | Status |
| --- | --- | --- |
| D2 | EA timer interval and per-bar write policy | **APPROVED (PM, 2026-11-05)** — design baseline |
| D3 | Who writes the per-candle challenge file | **APPROVED (PM, 2026-11-05)** — the bridge owns it |

**D2 as approved:** a 5 s `OnTimer` as the *design baseline*, one file per
`bar_key`, and never overwriting a file the bridge has not consumed. This
is a design choice, **not a proven latency**: no capture timing has been
measured on the owner's host, and none may be claimed until the EA is
actually built and attached (G1, G2).

**D3 as approved:** the backend issues the per-candle challenge and the
bridge writes it into the watched folder, which is what the bridge
already does. The backend never learns the terminal path.

D4 and D5 are **not** MVP2-B prerequisites and have moved to §11.3.
Neither is needed for a fixture-driven offline loop, and both are
operational facts for real monitoring. They remain **PENDING**: no
session hour and no numeric bound is stated anywhere in this document.
D6 is **not** a bridge prerequisite and has moved to §11.2b.

### 11.2b Required before MVP2-C (alert orchestration and dashboard)

| # | Decision | Why it cannot be decided here |
| --- | --- | --- |
| D6 | Whether a stopped-for-cause monitor may notify the owner locally | Any notification is a gated surface |

D6 belongs with the phase that would build such a surface, not with
bridge source development. **Nothing in this document authorizes any
notification**: until D6 is answered, a stopped-for-cause monitor reports
its state in the dashboard and nowhere else, and a local notification is
not a delivery channel in any case — delivery stays DISABLED behind G7.

### 11.3 Required before real-broker or handset UAT (MVP2-D)

| # | Gate | Status |
| --- | --- | --- |
| G1 | Compile the approved EA source | NOT GRANTED |
| G2 | Install it and attach it to a dedicated chart, SAS StarEA untouched | NOT GRANTED |
| G3 | Approved policy: dated UTC/DST rule, host-clock proof, source rights, bounds, tolerance, **and the reference price basis with its own attestation** | NOT GRANTED |
| | *G3 no longer blocks broker-only Gold monitoring — see `docs/GOLD_BROKER_FIRST.md`. It still gates every VERIFIED verdict and the alert path.* | |
| | *For a broker-only run, G6 is the only gate that applies. See `docs/GOLD_HISTORY_BOOTSTRAP.md` §6 for the per-gate derivation.* | |
| | *Live-UAT readiness, the H1 session-gap finding and the G6 request: `docs/GOLD_LIVE_UAT_READINESS.md`.* | |
| G4 | Approved quote/spread policy | NOT GRANTED |
| G5 | Owner-attested device binding | NOT GRANTED |
| G6 | One authorized real-broker monitoring window | NOT GRANTED |
| G7 | One authorized handset send, enabling `VSIGNAL_LIVE_SEND` | NOT GRANTED |
| D4 | Dated approved session calendar for `XAUUSD.m`, captured never inferred | PENDING |
| D4a | One separately authorized read-only capture to gather D4's own evidence | PENDING |
| D5 | Values for `max_consecutive_mismatches`, `max_missed_bars`, `max_provider_calls_per_day` | PENDING |

No phase may bundle two of these, and D1's design approval grants none of
them. **Each gate applies to its own action and to nothing else**: G1 to
compiling, G2 to installing and attaching, G3 and G4 to the approved
policies, G5 to the device binding, G6 to one real monitoring window and
**G7 to a handset send alone**. A step that compiles nothing, installs
nothing, monitors nothing and sends nothing is gated by none of them.

**Gathering D4's evidence is not operational monitoring.** D4 cannot
require the calendar it is meant to establish, so the two are separate:

- **D4a — read-only evidence collection.** One owner-authorized,
  read-only capture of what the terminal itself reports for `XAUUSD.m`
  (`SymbolInfoSessionTrade`, which the MVP 1 manual script already
  reads), recorded with its date, server and terminal build. It compiles
  nothing and attaches nothing (so neither G1 nor G2 applies), makes no
  provider call, reserves no alert and sends nothing (so G7 does not
  apply), and starts no monitoring session (so G6 does not apply). It
  needs its own authorization and nothing more.
- **D4 — the approved calendar.** The owner approving that dated capture
  as the fact `SESSION_CLOSED` may rely on, re-approved whenever it
  changes. Required before **operational monitoring**, not before the
  evidence for it is gathered.

Until D4 is approved, no closure is ever inferred: a missing bar stays a
gap, fail-closed, exactly as today.

**D5 carries no implicit defaults.** An unset threshold is absent, not
zero and not infinite, and absent fails closed as it does today. Fixture
tests may inject synthetic values to exercise the self-stop paths; an
injected value authorizes nothing. **Real automatic monitoring stays
blocked until D5 is approved.**

### 11.4 Required before the H1 phase

| # | Decision | Why it cannot be decided here |
| --- | --- | --- |
| D8 | Whether H1 is pursued at all, and with what approved H1 policy | H1 needs its own dated bounds and rights; nothing M15 carries over (§12, MVP2-E) |

## 12. Phased implementation

### MVP2-A — auto-monitoring core (synthetic/offline)

- **Scope.** M15 only. Per-candle cycle orchestration in the engine,
  driven by a simulated clock and synthetic captures: bar-key identity,
  one cycle per bar, session deadline handling, duplicate rejection,
  per-bar verdicts recorded. No EA, no bridge change, no UI change beyond
  reading the new state.
- **Independent of D1.** The cycle engine consumes evidence rows; it does
  not care what produced them. Synthetic fixtures stand in for captures,
  so **no terminal component is required for any MVP2-A test** and
  MVP2-A can be built and accepted whatever happens to the EA. D1's
  design approval neither unblocks nor blocks this phase.
- **Architecture.** A `MonitorCycle` service in `app/local_gold.py`'s
  module family, called by a loopback-only engine endpoint. Decision,
  comparison and alert code are called, not copied.
- **Cycle store — reuse assessed.** The existing `Journal` is the right
  home: it is already the owner-local SQLite file (`0600`, absolute path
  from `VSIGNAL_LOCAL_GOLD_DB`), it already holds the `state`, `evidence`
  and `alerts` tables this cycle reads and writes in one transaction, and
  a second store would need its own locking, pruning and failure modes
  for no gain. A per-bar verdict could in principle be derived by
  replaying `evidence` plus `alerts`, but the reason strings and the
  alert outcome are not recoverable after pruning, so the history has to
  be written when it happens. **Decision: add one capped `cycles` table
  inside the existing journal**, created by the same additive idempotent
  `CREATE TABLE IF NOT EXISTS` path that creates the others.
- **D7 APPROVED (PM, 2026-11-05): cap the cycle audit history at 1,000
  rows**, pruning the oldest rows in the **same transaction** as the
  insert, so the table is never observed over its cap and a crash cannot
  leave a half-pruned history.
- **Audit history is not authority.** Pruning the audit must never, as a
  side effect, prune or weaken:
  - **deduplication authority** — whether a bar key has been processed;
  - **alert identity** — `event_key` and the `bar_key UNIQUE` constraint
    that enforces one alert per candle;
  - **last-processed-candle state** — the watermark the cycle resumes
    from.

  These live in `state` and `alerts`, never in `cycles`, and the cycle
  engine must read them from there. This matters because the journal
  already prunes: `evidence` keeps only the latest 100 rows and alert
  rows older than 30 days are removed on reservation. **Dedup that
  worked by scanning a pruned table would resurrect old candles**, so
  MVP2-A carries a monotonic `last_processed_bar` watermark in `state`:
  a bar key at or below the watermark is refused outright, whatever the
  audit or evidence tables still hold, and the watermark is only ever
  advanced, never rewritten backwards and never cleared by pruning.
- **Local SQLite initialization only — no migrations.** The journal is an
  owner-local file created on first use, not a deployed database.
  Additive idempotent local SQLite initialization is permitted in the
  future MVP2-A implementation: the new table appears on first open.
  Forbidden: any Alembic revision, any PostgreSQL schema change, any
  production migration, and any destructive alteration of an existing
  journal — nothing is dropped, renamed, rewritten or back-filled, and an
  existing journal keeps working untouched.
- **Files likely affected.** `services/engine/app/local_gold.py`,
  `services/engine/app/api/local_gold.py`,
  `services/engine/tests/local_gold/*`.
- **Risks.** Cycle logic drifting from Check Now's semantics; clock
  injection leaking into production paths; the new table growing without
  its cap.
- **Dependencies.** Merged MVP 1. D7 is approved; D1 is not required.
- **Acceptance.** See §14.
- **Excludes.** EA, real captures, provider calls, alerts firing
  automatically, UI dashboard, any policy field additions, H1 or any
  timeframe other than M15, and any schema migration.

### MVP2-B — source verification and recovery hardening

- **Scope.** Bridge `--monitor` mode, per-candle rolling challenge,
  `SOURCE_UNAVAILABLE` / `INVALID_SNAPSHOT` / `SESSION_CLOSED`
  separation, backpressure and gap accounting, self-stop rules behind the
  new policy fields. EA source written and statically gated, **not
  installed and not compiled**.
- **Architecture.** `mt5/local_gold_bridge.py` gains the monitor loop;
  `mt5/VSigGoldAutoSnapshot.mq5` added as reviewed source only;
  `tests/mt5/test_snapshot_source.sh` extended to gate it.
- **Risks.** A long-running bridge holding stale state; challenge
  lifetime bugs allowing a replayed bar; EA source reviewed but never
  executed, so its runtime behaviour stays unproven until D.
- **Dependencies.** MVP2-A and **D2, D3, both approved** (§11.2).
  **Nothing else.** D1 is already design approved, so it is not a
  dependency; building or installing that source remains G1 and G2, both
  NOT GRANTED. D4, D5 and D6 are not required here.
- **Fixture-only.** Every MVP2-B test runs on recorded fixtures: no
  terminal, no capture, no provider request, no delivery. `SESSION_CLOSED`
  is implemented as a state the *approved calendar drives* and is
  exercised from a fixture calendar, never from a default; with no D4 the
  engine reports a gap, fail-closed. The self-stop rules are written
  behind the three proposed policy fields but stay **inert**: the fields
  are unset, an unset threshold is absent rather than defaulted, and a
  fixture may inject a synthetic value without authorizing anything.
- **Acceptance.** Fixture-driven monitor loop green; a replayed or
  cross-bar binding refused; static gate covers the EA; no MT5 run.
  Acceptance covers the **mechanism only**: `SESSION_CLOSED` cannot be
  accepted as operationally correct until D4 approves a real calendar.
- **Excludes.** Installing or compiling the EA, any real capture, any
  provider call, delivery, and any numeric policy value.

### MVP2-B2 — real integration, separately gated

- **Scope.** Compiling the EA (G1), installing and attaching it (G2),
  any real capture, any provider request, and operational automatic
  monitoring (G6) under an approved calendar (D4) and approved bounds
  (D5). Nothing here is authorized, and no MVP2-B work product unlocks
  any of it.
- **Dependencies.** D4 (with its evidence gathered under D4a), D5, and
  whichever of G1–G7 the specific action needs — each applying only to
  its own action (§11.3).
- **Excludes.** Handset send, which is G7 and MVP2-D's alone.

### MVP2-C — offline alert orchestration and dashboard

- **Scope.** Automatic per-bar reservation attempt under all existing
  gates; monitoring section on `/gold` with health indicators, per-bar
  reasons and audit history; the two P2 fixes from MVP 1.
- **Architecture.** `apps/web/app/gold/GoldMonitor.tsx` and the BFF route
  gain read-only fields; no new route family; engine exposes the cycle
  history through the existing status endpoint shape.
- **Risks.** Dashboard implying live operational status; alert noise if
  cooldown and one-per-candle interact badly; mobile layout regressions.
- **Dependencies.** MVP2-A and MVP2-B, plus owner decision **D6**
  (§11.2b) for any stopped-for-cause notification; without it the
  dashboard still shows the state and nothing notifies. D7 is already
  approved.
- **Acceptance.** Synthetic owner UAT at desktop and phone width; alerts
  reserved automatically yet still `SUPPRESSED` without a bound device;
  delivery `DISABLED`; withdrawal on Stop, revocation and invalidation
  still proven; no label claims real verification.
- **Excludes.** Delivery, push, handset pairing, real broker data,
  deployment.

### MVP2-D — separately gated real-broker and handset UAT

- **Scope.** One authorized EA install on a dedicated chart; one
  authorized monitoring window against Monex-Demo with an approved
  policy; then, separately, one authorized handset send.
- **Architecture.** No new architecture. This phase proves what the
  earlier phases built.
- **Risks.** This is the first time any of it meets a real broker:
  UTC/DST mapping, offset stability, session calendar and capture
  latency are all unproven until here. Treat every result as evidence,
  not confirmation.
- **Dependencies.** Every approval in §11, plus the five outstanding
  MVP 1 approvals, plus a backup-and-rollback plan for the terminal.
- **Acceptance.** Defined by the owner before the run, not by the
  implementer afterwards. At minimum: identity, integrity and provenance
  hold on real captures; no alert fires without consent and a bound
  device; the rollback restores the terminal exactly.
- **Excludes.** Any live send before its own gate; any order; any
  AutoTrading change; any deployment; any claim of operational readiness
  before the owner states it.

### MVP2-E (H1) — second timeframe, separately reviewed

**H1 is on the roadmap, not in MVP2-A.** It is introduced only in its own
phase, after its own design review, and only if D8 says so. The rules
below are binding on that phase.

- **Independent per timeframe.** Candle identity, cycle state,
  freshness, deduplication, policy and alerts are all per timeframe. An
  H1 bar key is not an M15 bar key; an H1 cycle has its own session
  deadline, its own staleness verdict, its own `UNIQUE` dedup scope and
  its own alert reservation and cooldown.
- **No implicit M15-to-H1 policy reuse.** An approved M15 policy
  authorizes M15 and nothing else. H1 requires its own approved policy —
  its own bounds, tolerance, rights and expiry — and absent one, H1
  states stay `UNAVAILABLE` exactly as M15 does today. Defaulting an H1
  bound to its M15 value is forbidden, including "temporarily".
- **Share architecture, not runtime state.** The cycle engine,
  comparison functions, alert gates and journal schema are shared code,
  parameterized by timeframe. The rows are not: no shared session, no
  shared cooldown, no shared last-view, no shared alert ledger. Two
  timeframes must never be able to suppress or unblock each other.
- **Decision authority unchanged.** H1 decisions come from the same
  canonical analysis service for the H1 series. Broker evidence
  corroborates or blocks; it never decides, and an H1 verdict never
  influences an M15 one.
- **Excludes.** Everything MVP2-A excludes, plus any cross-timeframe
  aggregation, confluence rule or combined signal — that would be new
  decision authority and is out of scope for MVP 2 entirely.

## 13. Recommended MVP2-A scope

Implement MVP2-A next. It is engine-only, synthetic, M15-only, touches no
terminal, needs no terminal component and waits on no gate except D7's
row cap: cycle orchestration, the capped `cycles` table inside the
existing journal, and simulated-clock tests for bar boundaries, gaps,
crash restart and duplicates, with the UI and bridge untouched. One
focused PR, exact-head CI, then PM review.

## 14. MVP2-A acceptance gates

Every gate is synthetic and offline. A phase that cannot show all of them
is not accepted.

1. **Cycle identity.** One cycle per completed M15 bar key; a second
   capture for a recorded bar key is refused as a duplicate, not merged.
2. **Simulated clock only.** Bar boundaries, gaps and expiry are driven
   by an injected clock in tests; no test depends on wall-clock timing,
   and the injection point cannot be reached from the HTTP surface.
3. **Fail-closed verdicts.** With no approved policy, every cycle records
   `UNAVAILABLE` and makes zero provider calls. Broker, reference,
   candle-alignment and comparison failures each end the cycle with the
   engine's existing reason string.
4. **Session discipline.** A gap inside `max_monitor_gap_seconds` is
   recorded on the evidence and surfaced; a capture outside a live
   session can never reserve an alert.
5. **Manual restart after crash or sleep.** A restarted backend comes
   back **stopped** with the reason recorded; no cycle, and no automatic
   restart, may resume a session from a previous `RUN_ID`.
6. **Decision authority untouched.** Every cycle's direction comes from
   `CrossAssetAnalysisService`; `NO_TRADE` stays silent; no test asserts
   a direction the analysis service did not produce.
7. **Delivery DISABLED.** Every alert row inserted by a cycle is
   `delivery='DISABLED'`; no export, sender or notification path is
   reachable from MVP2-A.
8. **Store discipline.** The `cycles` table is created by additive
   idempotent local SQLite initialization inside the existing journal,
   pruned to 1,000 rows in the same transaction as the insert, and an
   existing journal opens unchanged. No Alembic revision, no PostgreSQL
   schema change, no production migration, no destructive alteration.
9. **Pruning never resurrects a candle.** Tests must prove that after the
   audit history has been pruned past a bar — and separately after a
   process restart — that bar still cannot be reprocessed: the watermark
   and the `bar_key UNIQUE` constraint refuse it, no second cycle row is
   written and no second alert is reserved. The same must hold when
   `evidence` has been pruned to its 100-row cap and when alert rows have
   aged out at 30 days.
10. **No regressions.** The existing `tests/local_gold` suite stays green
   (69 at the time of writing), plus `ruff`, web lint/typecheck/tests and
   `mt5-static`, on the exact head.
11. **Scope held.** M15 synthetic only. No EA, no bridge change, no real
    capture, no provider request, no UI dashboard, no policy field
    additions, no H1 — H1 stays separately gated behind D8 (§12,
    MVP2-E).

## 15. Invariants preserved across every MVP 2 phase

These are not restated per phase because they never change:

- **Fail-closed.** Missing policy, missing proof, missing binding or any
  validation failure yields `UNAVAILABLE` and no alert. Nothing is
  inferred — not a DST rule, not a session calendar, not a bound.
- **Manual restart after crash or sleep.** A session never outlives the
  process that verified it, and nothing restarts itself.
- **Canonical decision authority.** `CrossAssetAnalysisService` alone
  produces BUY/SELL/NO_TRADE; broker evidence only corroborates or
  blocks.
- **Delivery DISABLED.** Live send stays compiled out until G7, and send
  status is never presented as handset receipt.
- **Loopback and owner-local.** Flag off by default, loopback binding,
  distinct >=32-character tokens, journal `0600`, nothing public.
