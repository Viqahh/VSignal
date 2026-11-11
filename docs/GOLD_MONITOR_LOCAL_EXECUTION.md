# Gold Monitor — owner-local five-tab interface and simulated execution

**Status: IMPLEMENTED / OFFLINE ONLY / INDEPENDENT REVIEW PENDING.**

This describes what was built, what it may and may not do, how to run it
locally, and what is still required before any MT5 demo order may be sent.
It authorizes nothing. `docs/LOCAL_GOLD_MVP2_DESIGN.md` and the G1–G7 gates
are unchanged by it, and the UI reference's `GOLD-X` phases remain the
separate approval track they were proposed as.

## Scope

One route, `/gold`, with five internal tabs: Overview, Monitoring, Auto
Execution, Trade History and Settings. The accepted MVP2 monitoring screen
moved into the Monitoring tab unchanged, wording included.

The new execution subsystem lives behind the same disabled-by-default,
loopback-only owner boundary as monitoring:

| Module | Responsibility |
|---|---|
| `services/engine/app/local_gold_broker.py` | One adapter protocol; `SimulatedBroker` and `Mt5LocalReadOnlyBroker` |
| `services/engine/app/local_gold_exec.py` | Validated settings, risk gates, order lifecycle, durable ledger |
| `services/engine/app/api/local_gold_exec.py` | `/api/local/gold/exec*`, under the existing owner guard |
| `apps/web/app/gold/` | The five tabs, the inline SVG chart, shared view types |
| `mt5/local_gold_scheduler.py` | G8A: independent M15/H1 completed-bar scheduling, durable state, lifecycle, the `/cycle` client. G8B1: sleep/wake clock recovery and backend-outage reporting. G8B2A: crash-loop detection, a finite restart budget and operator recovery. G8B2B: a bounded transition history and bounded launchd logs |
| `services/engine/app/local_gold_scheduler_status.py` | G8A: read-only scheduler health for the status view |

## What is authoritative, and what is not

`CrossAssetAnalysisService` remains the only BUY/SELL/NO_TRADE authority.
The executor reads the decision this engine already recorded and may only
refuse it. It never produces a direction, never reverses one, and never
turns `NO_TRADE` into an order. Stop and target distances are the owner's
own settings and are shown as the executor's plan, separately from the
canonical decision.

The W2 host-observed-evidence contract is untouched. The executor consumes
`verification` and the decision bar through the journal view that already
exists; no W2 file was modified and no verification was bypassed.

## Execution authorization

| Path | State |
|---|---|
| Simulated (offline simulator, synthetic prices) | available |
| MT5 demo order sending | **not authorized** |
| Live execution | **locked** |

`Mt5LocalReadOnlyBroker.order_send` raises `ExecutionNotAuthorized`
unconditionally. There is no environment variable, setting or UI control
that enables it: enabling demo sending requires a code change and its own
review. The simulated broker is the only executor wired in, and every row,
badge and statistic it produces is labelled `SIMULATED`.

## Risk and order rules the engine enforces

Evaluated together, so the owner sees every refusal at once. Any one of
them blocks the entry, and a blocked attempt is recorded with its reasons:

- kill switch; execution mode; demo account; symbol tradable;
- canonical direction under the owner's direction filter;
- broker/reference verification `VERIFIED`;
- decision-bar freshness, two-sided: older than two M15 bars is stale, and a
  bar dated more than 90 seconds in the future is refused as a clock
  disagreement or a fabricated timestamp;
- decision identity: the evidence nonce is required, and it is spent exactly
  once. Identity is the nonce alone, never the timestamp, so a decision
  re-presented under a later bar is refused rather than traded twice. The
  simulated replay offset moves synthetic *prices* only: the clock,
  `opened_utc` and `closed_utc` all stay on the owner's real clock, so one
  clock governs freshness, cooldown and the trading day;
- trading session — custom Asia/Jakarta hours, or broker hours. Offline there
  is no verified session calendar, so broker-hours mode enforces the weekend
  close only and says so in the UI and in every refusal; holidays and session
  breaks are not known and are not claimed;
- exit policy: `MANUAL` distances are the only implemented policy. `DYNAMIC`
  is reported `UNAVAILABLE` and blocks every entry rather than quietly
  serving the manual distances under a dynamic label;
- concurrent positions and entries per trading day (Asia/Jakarta). An intent
  that is reserved or of unknown outcome counts against the concurrency
  limit, because an order the broker may be holding is not free capacity;
- daily loss limit and daily profit target, both as a percentage of the
  equity anchored at the first evaluation of that day; both stop **new
  entries** and neither closes an open position;
- cooldown after a target, default 60 minutes;
- re-entry after a stop: bounded by count, and only on a **new** decision
  bar. The bar that was stopped out can never be traded again. The lot is
  never increased to recover a loss;
- volume: `equity / divisor` (default 100,000) rounded **down** to the
  broker volume step, capped at the broker maximum. A result below the
  broker minimum **blocks the order** — the lot is never raised to reach
  the minimum;
- risk budget, aggregate: the daily cash ceiling is charged with the stop-out
  cost of every live intent (fees included) as well as realized losses, so
  two concurrent positions cannot each claim the whole budget. The volume is
  reduced, or the entry refused, to stay inside what is left. The ceiling is
  re-checked inside the reservation's `BEGIN IMMEDIATE` transaction, so two
  requests racing each other cannot both pass it;
- a broker-side protective stop is always placed; there is no mode without
  one;
- margin against the account's free margin.

Order lifecycle: validate → reserve a durable unique intent (account mode,
direction and decision bar) → send once → **confirm against the broker's
own book** → reconcile.

Every rule whose answer another caller could change between the pre-trade
evaluation and the order is decided again inside the reservation's
`BEGIN IMMEDIATE` transaction, against the persisted state: the kill switch,
the saved policy, duplicate suppression, decision reuse, the
concurrent-position cap, the daily entry cap and the aggregate risk ceiling.
The gate list the owner sees is a preview; the reservation is the decision.
A plan built against a policy that has since been saved differently is stale
and is refused rather than sent, and the kill switch is read once more
immediately before the send, so a switch engaged after the claim releases the
intent instead of letting a pending order through. The daily cap counts an
entry as soon as it is claimed, not once it is confirmed. A send whose outcome is unknown is recorded
`UNCERTAIN` and resolved only by definitive evidence about the order itself.
Absence from the open-position book is not that evidence: an accepted order
may already have closed, and a read-only adapter cannot see order history at
all. `Mt5LocalReadOnlyBroker.order_evidence` therefore answers `UNKNOWN` on
absence and the intent stays `UNCERTAIN`, with the reason recorded; only a
broker that holds its complete order and deal history may state `ABSENT`, and
only that resolves an intent to `NOT_PLACED`. An order found closed resolves
to `CLOSED` with its deal. The simulated broker
keeps its own position book in the journal, which is what makes
reconciliation, idempotent retry and restart recovery real rather than
asserted.

## Running the local demo

No MT5, broker, provider or paid service is required. Two terminals from
the worktree; stop each with Ctrl-C. Use a private loopback browser window.

```bash
cd services/engine && PYTHONPATH=. ../../services/engine/.venv/bin/python -m tests.local_gold.demo_server
```

```bash
cd apps/web && VSIGNAL_LOCAL_GOLD_ENABLED=true VSIGNAL_LOCAL_GOLD_DEMO=true VSIGNAL_LOCAL_GOLD_OWNER_TOKEN=synthetic-owner-key-for-local-ui-only-0001 VSIGNAL_ENGINE_BASE_URL=http://127.0.0.1:8000 NEXT_TELEMETRY_DISABLED=1 node node_modules/next/dist/bin/next dev --webpack --hostname 127.0.0.1 --port 3000
```

Open `http://127.0.0.1:3000/gold` and enter the synthetic key above, then:

1. **Monitoring → Check Now** — `SIMULATED VERIFIED` with a canonical
   decision from the real analysis service over synthetic candles.
2. **Settings → Connect simulated demo** — a `DEMO` account with balance,
   equity, free margin, leverage and the symbol specification.
3. **Auto Execution → Simulated → Save execution settings** — the validated
   lot, the order preview and the pre-trade checklist all update.
4. **Submit simulated entry** — the ledger records the intent, the broker
   ticket and the retcode.
5. **Automatic (optional)** — in Auto Execution, set *Automatic entries* to
   *On (simulated)*, keep **M15** (add **H1** only if an H1 journal is
   configured), save, run **Monitoring → Check Now**, then record the
   monitoring cycle for that completed bar (the page has no cycle button; the
   runner normally calls it) from a third terminal, inside the same 15-minute
   bar the demo server was started in:

   ```bash
   curl -s -X POST -H "Authorization: Bearer synthetic-owner-key-for-local-ui-only-0001" http://127.0.0.1:8000/api/local/gold/cycle
   ```

   **Run automatic pass now** then places at most one `AUTO` entry for that
   completed bar; a second press reports `ALREADY_ATTEMPTED`.
6. **Step 12 bars** — the synthetic price path advances, the position settles
   at its target or stop, and the realized P/L, cooldown and re-entry gates
   change accordingly. The clock does not move, so the next entry needs a
   fresh **Check Now**: the same decision is never tradable twice.
7. **Trade History** — the trade, the refusals and the signal-to-order
   audit trail, with the win rate labelled by sample size and never mixed
   across account modes.
8. **Engage kill switch** — every new entry is refused and the mode drops
   to `DISABLED`. It does not close an open position.

To read a real local MT5 demo account instead, point
`VSIGNAL_LOCAL_GOLD_MT5_ACCOUNT_FILE` at an absolute path holding a
read-only export the owner's own terminal wrote, then use **Connect local
MT5 (read-only)**. The adapter refuses a snapshot that is not a demo
account and refuses outright any snapshot carrying a `password`,
`investor_password`, `login` or `token` field. No credential is ever
accepted, stored or displayed by the website.

## G6 — automatic SIMULATED execution (offline)

**Status: IMPLEMENTED / OFFLINE ONLY / PM REVIEW PENDING.** "G6" and "G7"
here name the execution workstream's own stages. They are **not** the
`LOCAL_GOLD_MVP2_DESIGN.md` §11.3 gates of the same names (one real-broker
monitoring window; one handset send), which remain `NOT GRANTED` and are not
touched by this work.

`app/local_gold_auto.py` connects completed-bar monitoring decisions to the
existing simulated lifecycle. It is **off by default** (`auto_execute=false`,
timeframes `["M15"]`) and runs only while execution mode is `SIMULATED`, the
kill switch is released and the connected account is the simulator; any
other adapter is refused before anything is planned.

One pass (`POST /api/local/gold/exec/auto`, owner token, loopback; the Auto
Execution tab also runs one every 30 s while automatic entries are on and the
page is open):

1. settles the simulated book and reconciles every unresolved intent;
2. for M15, then H1 (each only if enabled), reads that timeframe's **own**
   journal: the latest cycle row must be the timeframe's *current* completed
   bar, recorded `VERIFIED` with BUY/SELL, and the stored view must be the
   same bar, direction and verification with its evidence nonce;
3. claims one durable attempt per `(timeframe, completed bar)` and submits
   through `submit`, which re-decides every gate under the reservation lock.

| Property | How it holds |
|---|---|
| Decision authority | The cycle's direction, produced by `CrossAssetAnalysisService`; never derived, flipped or created. NO_TRADE never becomes an order. |
| Provenance | Every ledger row records `timeframe` (`M15`/`H1`) and `origin` (`MANUAL`/`AUTO`), the decision bar and the evidence nonce. Intent id is `ACCOUNT:TIMEFRAME:DIRECTION:BAR`, so an M15 and an H1 decision on the same timestamp are distinct. Pre-G6 ledgers migrate in place as `M15`/`MANUAL`. |
| Freshness | Auto: only the current completed bar. Plan gate: two bars of the decision's own timeframe (30 min M15, 120 min H1), two-sided. |
| H1 eligibility | Off unless the owner selects H1. Uses the H1 journal and H1 approval only. The H1-filter-for-M15 veto stays unwired (`h1_filter_for_m15: INACTIVE`); an H1 SELL never withholds an M15 BUY. No new live mode. |
| Combined risk | One ledger and one reservation lock for all timeframes and manual entries: concurrency, daily entries, daily loss limit, profit target, cooldown, re-entry, aggregate stop-out risk and maximum exposure are account-wide. An entry opposite a live position or intent is refused (no cross-timeframe hedge). |
| New gates | Broker quote present, not inverted and ≤ 60 s old; spread ≤ `max_spread` (0.50); live volume + new lot ≤ `max_exposure_lots` (1.00); account exposure known. Exposure and opposite-direction checks are repeated under the lock. |
| Unknown exposure | A broker position outside the ledger counts against every limit; one without a protective stop, or a live intent whose risk cannot be computed, blocks all entries. An MT5 export that omits `positions` now raises instead of reading as flat. |
| Idempotency / restart | `exec_auto_attempts` primary key `(timeframe, bar_open)`, claimed with `INSERT OR IGNORE`. A retry, a restart, a second tab or a concurrent loop finds the claim and does nothing. A claim interrupted before its outcome is shown `INTERRUPTED` and **never retried** — a missed simulated entry is safe, a doubled one is not. |
| Uncertain fills | Unchanged contract: unknown send outcome → `UNCERTAIN`, holds its slot and risk, resolved only by broker evidence. New: a `RESERVED` intent younger than 30 s is left alone by reconciliation, so one loop cannot mark another's in-flight send `NOT_PLACED`. |
| Missing broker data | An unreadable position book stops the pass (`BROKER_UNAVAILABLE`) or refuses the attempt before anything is reserved; it is recorded on the attempt. |

## G7 preparation — Monex-Demo executor (offline, send-disabled)

`app/local_gold_mt5_exec.py`, wired into **no** route:

- `build_order_request` produces the broker-native `MqlTradeRequest`
  (`TRADE_ACTION_DEAL`, ask for BUY / bid for SELL, digits-normalized
  SL/TP, fixed magic `26092023`, comment `VSG:<sha256(intent)[:16]>` within
  MT5's 31 characters, IOC/FOK, GTC). Off-step or out-of-range volume, a
  missing stop, a stop/target on the wrong side, a stop inside the broker
  stop level, an inverted quote or a non-tradable symbol are refused, never
  corrected.
- `classify_retcode` maps `TRADE_RETCODE_*` onto the lifecycle. Only
  definitive codes resolve; `TIMEOUT`, `CONNECTION`, `ERROR`, a missing
  result and any unknown code are `UNCERTAIN`.
- `PreparedMt5DemoExecutor` reads like the read-only adapter (unknown
  exposure still fails closed), validates the request it would send, then
  raises `ExecutionNotAuthorized`. `DEMO_SEND_AUTHORIZED = False` is a code
  constant with no environment or settings override.

## G8A — owner-local monitoring scheduler (offline, synthetic backend only)

**Status: IMPLEMENTED / OFFLINE ONLY / PM REVIEW PENDING.** "G8A" names this
workstream's own stage, not a `LOCAL_GOLD_MVP2_DESIGN.md` §11.3 gate.

Before G8A nothing in the system crossed a candle boundary on its own: the
runner watches a bounded number of windows and exits, the engine runs a cycle
only when asked, and the page asks only while a browser tab is open. The status
view said so honestly (`scheduler: NONE`). `mt5/local_gold_scheduler.py` is the
caller that keeps calling, and nothing more.

It adds no monitoring rule, comparison, threshold or decision. Every verdict is
still the engine's own, through `/cycle`, which acquires nothing and decides
nothing — it records, for the candle it is completing, the verdict already
established for that candle.

### What it is not allowed to do

| Boundary | How it holds |
|---|---|
| Evidence transport | Untouched. `local_gold_runner.Backend` — the transport that would carry a real terminal capture — stays disabled, and the scheduler neither imports nor replaces it. The scheduler's `CycleClient` speaks one route, `/cycle`, over loopback, with the owner token read from the environment so it never appears in `ps`. |
| Real monitoring | The CLI has no real mode. `run` without `--synthetic-backend` prints what is still outstanding and exits 2. The flag only states the operator's intent: before **every** cycle request the scheduler asks the target itself for `GET /api/local/gold/synthetic-demo`, a route served by the synthetic demo fixture and present in no engine router. A normal owner-local engine answers 404 and is `BLOCKED` with `BACKEND_NOT_SYNTHETIC` before any cycle is requested, however loopback, owner-authorized and otherwise valid it is. A wrong marker, a non-object body and any other answered status are refused the same way, because each of those is the target answering about *itself*. G8B1 separates the cases that settle nothing about identity — no answer at all (unreachable, refused, reset or too late) and a `5xx`, where the target has only said that it is broken — which are `DEGRADED` with `BACKEND_UNAVAILABLE`. No cycle is requested in any case. |
| Execution | Simulated auto execution is not wired to this loop and stays off by default. No order, notification, provider request or terminal read happens anywhere in it. |
| Invented data | A candle nobody cycled stays missed: counted, reported, never back-filled. Replaying a past candle's decision would misstate when it was made. |
| Duplicates | One attempt per `(timeframe, completed bar)`. The claim is written durably **before** the attempt, so a crash mid-cycle is reported `INTERRUPTED` and is **never** retried — a missed cycle is safe, a doubled one is not. The engine's own watermark remains the durable authority. |

### Scheduling and lifecycle

- **Independent timeframes.** M15 and H1 each keep their own completed-bar
  bookkeeping, policy, health and reason. One blocked or degraded timeframe
  neither stops nor hurries the other; they share only the host clock.
- **The bar is the engine's rule.** `completed_bar` goes through the bridge's
  own `window_open`, in host UTC, with no broker offset read or inferred.
- **Waking.** The loop sleeps to the next boundary of any monitored timeframe,
  capped by the tick interval, so a clock jump, a policy expiry or a shutdown
  signal is seen within a bounded time even when the next H1 boundary is an
  hour away. `--grace-seconds` is how long after a boundary a cycle waits.
- **Durable state.** One small JSON document, `fsync`ed and then `os.replace`d,
  so a reader never sees a torn file and a claim is on disk before the attempt
  it claims. It is what recovery reads after a restart or a crash.
- **One instance.** An advisory `flock` beside the state file. It releases
  itself however the process dies, which a pid file cannot do.
- **Graceful stop.** `SIGTERM`/`SIGINT` set a flag read between ticks, so a
  tick either happens whole or not at all; the last write is `STOPPED` with the
  reason. `scheduler stop` signals a pid only when three things agree: the lock
  is held, the lock file names its holder (written by that holder, under the
  lock), and the state document names the same pid. A held lock whose recorded
  pid is obsolete — a scheduler restarted but not yet ticked — is an ambiguous
  identity and is refused with exit 2, because that pid may by then belong to
  an unrelated process. A free lock means nothing is running and nobody is
  signalled.
- **Supervision.** `scheduler launchd` prints a launchd plist (`RunAtLoad`,
  `KeepAlive` on unsuccessful exit, `ThrottleInterval`, `ProcessType
  Background`) for the owner to install. launchd is the Mac's own supervisor;
  nothing here re-implements one — G8B2A below only bounds how often it may
  relaunch a scheduler that keeps dying, and does it by exiting 0. The plist carries **no owner token** on
  purpose — a secret in a file launchd reads is a secret in plain text on disk;
  the owner adds `VSIGNAL_LOCAL_GOLD_OWNER_TOKEN` to `EnvironmentVariables` in
  a plist only they can read, and without it the run refuses rather than
  cycling unauthenticated.

### Health, and what each state means

`RUNNING`, `STOPPED`, `DEGRADED`, `BLOCKED` — the scheduler's own state, never
the owner's manual session. The process health is the worst of its timeframes'.

| Condition | State | Cycle run? |
|---|---|---|
| Cycling, last verdict `VERIFIED` | `RUNNING` | yes |
| Nothing due yet, or the bar is already handled, after a healthy last cycle | `RUNNING` | no |
| Nothing due yet, or the bar is already handled, after a failed last cycle | `DEGRADED`, carrying that outcome | no |
| Missed candles, or a recovered interrupted claim | `DEGRADED` | current bar only |
| Verdict not `VERIFIED` (`STALE`, `UNAVAILABLE`, `MISMATCH`, `MISSED`) | `DEGRADED` | yes, and it counts as a fault |
| Backend unavailable, attempt failed, attempt timed out | `DEGRADED` | attempted, not retried |
| Identity gate unreachable, or answered `5xx` (`BACKEND_UNAVAILABLE`) | `DEGRADED` | no, and nothing is claimed |
| Identity gate answered `404`, another non-`5xx`, or a wrong marker (`BACKEND_NOT_SYNTHETIC`) | `BLOCKED` | no |
| Policy absent, unreadable, expired, not yet valid, or for another timeframe | `BLOCKED` | no |
| Host clock moved backwards, or drifted from the monotonic source | `BLOCKED` for that tick, cleared by the next trustworthy reading | no |
| Not ticking | `STOPPED` | no |

A verdict that is not `VERIFIED` is no evidence that monitoring is healthy, so
it degrades rather than passing for a good cycle — and restarting the process
does not change that. Process liveness and verification health are separate
facts: a timeframe whose last outcome was `UNAVAILABLE`, `STALE`, `MISMATCH`,
`CYCLE_TIMEOUT` or `INTERRUPTED` stays `DEGRADED`, carrying that outcome as its
reason, until a cycle actually succeeds. A restart with no new candle to cycle
leaves it exactly where it was; being up is not being verified. An expired approval is no
approval: nothing here renews, extends or reuses one, the expired G2 diagnostic
policy included.

### What the engine and the page may say

`app/local_gold_scheduler_status.py` reads the state document — read-only, and
only to report. It is pointed at one by `VSIGNAL_LOCAL_GOLD_SCHEDULER_STATE`;
unset, the status view keeps reporting `scheduler: NONE` exactly as before G8A.

- A written word is never proof of a running process: once the heartbeat the
  scheduler itself wrote has expired, the answer is `STOPPED`, however healthy
  the file looks. A killed process cannot write its own epitaph.
- An unreadable, foreign-version or malformed document is `STOPPED`, never a
  default. A timeframe the scheduler was not asked to watch is `NOT_SCHEDULED`,
  never borrowed from the other.
- Scheduler health is never derived from the manual session, and the Monitoring
  tab now shows monitoring state (the scheduler's) and the manual session as
  two separate things. Nothing is called `ACTIVE` because a session was left
  open.

### Running it locally

Start the synthetic demo engine, which now also writes the scheduler's policy
windows and tells the engine which state file to report:

```bash
cd services/engine && VSIGNAL_LOCAL_GOLD_DEMO_DIR=/tmp/vsignal-g8a PYTHONPATH=. ../../services/engine/.venv/bin/python -m tests.local_gold.demo_server
```

Then, from the repository root and with no browser open:

```bash
VSIGNAL_LOCAL_GOLD_OWNER_TOKEN=synthetic-owner-key-for-local-ui-only-0001 PYTHONPATH=. python3 -m mt5.local_gold_scheduler run --state /tmp/vsignal-g8a/scheduler.json --timeframe M15 --timeframe H1 --policy M15=/tmp/vsignal-g8a/scheduler-policy-M15.json --policy H1=/tmp/vsignal-g8a/scheduler-policy-H1.json --synthetic-backend
```

`scheduler status --state ...` prints what the state file truthfully supports,
including the crash count, any crash-loop halt, how many times it has been
recovered and the bounded transition history (G8B2B); `scheduler stop --state
...` asks it to stop; `scheduler launchd
--state ... --python ... --directory ... --log ...` prints the plist.

**If `status` reports `CRASH_LOOP_HALTED`** the scheduler has stopped letting
itself be relaunched, and the operator procedure is deliberately manual:

1. Read `status`, and the `StandardErrorPath` log the plist names, to find out
   *why* it was crashing. The halt is the symptom; nothing here diagnoses it.
2. Fix the cause.
3. `scheduler recover --state ... --confirm`. Without `--confirm` it refuses and
   says so; while anything holds the lock it refuses; the crash history is kept
   either way, and only the budget's floor moves.
4. Start the scheduler again (or let `RunAtLoad` do it at the next login).

If the cause is still there, it crashes again and halts again, which is the
intended outcome and not a regression.

### Remaining gates before real read-only monitoring may be activated

The scheduler is ready; its inputs are not. All of these are outstanding, and
each one keeps it `BLOCKED` rather than guessing:

1. Broker UTC/DST proof for the account in question (G3), and the host-clock
   proof the host-observed evidence contract depends on.
2. An approved session calendar (D4), so a silent window can be told from an
   outage instead of staying `SOURCE_UNAVAILABLE`.
3. Approved monitoring bounds (D5) and comparison bounds (D3).
4. Monex data/source rights, which remain **UNVERIFIED**.
5. A non-expired, scoped owner approval naming the authorized monitoring
   window — the G2 diagnostic policy is expired and must not be reused.
6. W2 acceptance, so the evidence contract the gates depend on is settled.
7. Re-enabling the evidence transport (`local_gold_runner.Backend`) under its
   own review, together with a real challenge-bound capture path. The
   scheduler drives cycles; it does not produce evidence, so real monitoring
   needs both halves.
8. D6, so a stopped-for-cause monitor can reach the owner at all. Local
   notification stays `DISABLED`.
9. A final CI run on the exact merge SHA.

## G8B1 — sleep/wake and backend recovery (offline, synthetic backend only)

**Status: IMPLEMENTED / OFFLINE ONLY / PM REVIEW PENDING.** A bounded
reliability patch on the G8A scheduler, not a monitoring subsystem of its own.
G8A's design is unchanged: same boundaries, same durable claim, same
zero-retry-per-bar policy, same single instance, same identity check, and no
new background loop, request or provider call.

Two things were wrong, and both were reproduced as failing tests before
anything was changed.

**A clock refusal outlived the reading that caused it.** A host that sleeps
leaves the wall clock ahead of a monotonic source that stopped counting, so the
first tick after waking cannot name a candle and is refused — which is
correct, and stays. But the refusal was written into the same latch that holds
a *verification* outcome, so it survived every later tick until some cycle
happened to succeed. A five-minute nap therefore left the owner's dashboard
reporting `BLOCKED` until the next boundary — most of an hour on H1 — while the
scheduler was in fact healthy and would cycle the next candle. The clock gate
is per-tick, so a reading that agrees with the monotonic source again now
clears it. Only the clock's own two reasons are cleared: a latched
verification outcome, a missed candle and a recovered interruption are facts
about a candle, and a sleep/wake cannot launder them.

**Transport unavailability was reported as a proven real engine.** The identity
gate refused every failure as `BACKEND_NOT_SYNTHETIC` → `BLOCKED`, including a
backend that was merely unreachable, refused, reset mid-read or too late. Those
two cases need opposite handling and could not be told apart: a target that
never answered has said nothing about what it is, so it is a recoverable
outage, while one that *answered* and is not the demo fixture has proven itself
and must stay refused. A transport failure is now `BACKEND_UNAVAILABLE` →
`DEGRADED`; an answered non-object body or wrong marker is still
`BACKEND_NOT_SYNTHETIC` → `BLOCKED`. Fail-closed is unchanged in both: no cycle
is requested, nothing is claimed and no real engine is called.

The dividing line is **who the answer describes**, which is what decides an
answered HTTP status. A `5xx` is the target saying that *it* is broken: it has
settled nothing about whether it is the demo fixture, so it joins the transport
failures as a recoverable outage. A `404` — an owner-local engine with no such
route in its router at all — a `401`, a `403` or any other non-`5xx` status is
the target answering about *itself*, which proves it is not the fixture and
blocks it for good. The whole `5xx` class is treated alike rather than a list of
codes, because a proxy in front of the engine may pick any of them. Degrading
rather than blocking is not a way past the check: a `5xx` target never said it
was the demo fixture, so it is never cycled, and that boundary is held by its
own test.

What was already right, and is now proven by test rather than assumed: missed
completed bars are counted and never back-filled; only the candle that is
current now is ever cycled; a candle claimed before a sleep settles as
`INTERRUPTED` and is never retried or upgraded to a verification nothing
performed; a rewound clock cannot re-ask for a handled candle, because every
bar it can name is at or before the durable watermark; M15 and H1 keep separate
bookkeeping, health and reason across a sleep; a restart preserves the
no-replay guarantee; and recovery does not clear a failed verification merely
because the process is alive. A candle that was never claimed is not a replay,
so a backend that recovers while that candle is still current may still cycle
it.

Twenty scheduler tests cover these, with a fake clock and simulated backend
failures throughout — no test sleeps a Mac or waits for a real boundary. The
sleep cases run twice, once for a monotonic source that counted the suspend and
once for one that did not, because which of those a host shows is a platform
detail the scheduler must not depend on.

## G8B2A — crash-loop protection (offline, synthetic backend only)

**Status: IMPLEMENTED / OFFLINE ONLY / PM REVIEW PENDING.** A second bounded
reliability patch on the same scheduler. No boundary, claim, retry policy,
instance rule or identity check is changed, and no launchd agent was installed
or activated to build it.

**What was missing.** launchd is the supervisor and stays the supervisor, but
`KeepAlive {SuccessfulExit: false}` relaunches *every* unsuccessful exit, for
ever; `ThrottleInterval` only spaces the attempts 30 seconds apart. So a
scheduler that died immediately on start was relaunched for ever, and the state
file held no evidence of it: no crash count, no restart history, nothing. A
reproduction at the baseline confirmed all three gaps — three processes that
each ticked once and died left an empty crash record, a fourth was free to
start, and `started_utc` still named the *first* process, because it was written
with `setdefault` and never refreshed.

**The bound is in the scheduler, because only it knows.** A session opens by
writing `clean_exit: false` under the single-instance lock and closes by writing
`clean_exit: true`; a start that finds the previous session still open is the
only evidence a crash can leave. Crashes are timestamped and kept; the budget
counts the ones inside the observation window (`restart_budget` 3,
`crash_window_seconds` 900 — reachable by a process that dies on start, and by
nothing a working scheduler does).

**One crash is a gap in monitoring, not a failure of the system.** The
supervisor's own restart is allowed, and the timeframes carry
`CRASH_RECOVERED:<n>` — latched exactly like an interrupted claim, so liveness
alone never reads as healthy and only a later good cycle clears it. The crash
stays on record either way.

**The budget spent is a halt.** `CRASH_LOOP_HALTED:<n>` is written durably, every
monitored timeframe is `BLOCKED` with it, the document's heartbeat is written
already expired so no reader can read it as a live scheduler, and the process
**exits 0**. That exit code is the whole launchd mechanism and not a claim of
success: under `SuccessfulExit: false`, a successful exit is precisely the one
launchd does not relaunch. The loop therefore stops with no new plist key, no
`launchctl unload` and no retry loop anywhere in this module. `RunAtLoad` may
start the process again at the next login; it reads the halt, says so and exits
0 again, which is one start and not a loop. The engine's read-only status view
needed no change to report it truthfully — the halted document is `STOPPED` with
the halt as its reason, which is what that reader already passes through.

**Recovery is the operator's, and it loses nothing.** `scheduler recover --state
... --confirm` clears a halt. It is refused without `--confirm`, refused while
anything holds the lock, and signals no process at all — there is no pid
comparison in it, so it cannot reach an unrelated process. The crash timestamps
are *kept*; what moves is `budget_from_utc`, the floor the budget counts from,
and `recoveries`, `last_halt` and `recovered_utc` are recorded. So a recovery is
visible in the file for ever, cannot be mistaken for a scheduler that never
crashed, and a scheduler that starts crashing again spends a fresh budget rather
than inheriting a spent one. Recovery clears the halt and nothing else: a failed
verification, a missed candle or an interrupted claim is a fact about a candle
and survives it.

Thirty-four new scheduler tests cover these, on top of the 105 that were already
there (139 in the file, 295 across the offline MT5 suite, all passing). A crash
is a session opened and never closed, which is exactly what one is on disk, so
no test starts a real process, installs an agent, or sleeps. They cover normal
startup; one crash and its restart; several crashes inside the window; crashes
outside it not spending the budget; the budget exhausted; a halt refusing every
later start without inflating the record; the exit-0 contract through the CLI;
recovery, its confirmation, its lock refusal and that it signals nothing;
recovery not resetting history and a recovered scheduler halting again; no
candle cycled twice across a crash or a crash loop; and G8B1's clock recovery,
backend-outage degradation and per-timeframe independence still holding across
a crash.

## G8B2B — bounded logs and a transition history (offline, synthetic only)

**Status: IMPLEMENTED / OFFLINE ONLY / PM REVIEW PENDING.** The last two G8B2
gaps. No boundary, claim, retry policy, instance rule, identity check or
trading decision is changed, and no launchd agent was installed or activated.

### Task A — the bounded transition history

**The gap.** `frame["health"]` said what a timeframe *is* and never how it got
there. A scheduler `DEGRADED` this morning and `DEGRADED` last night may have
been steady throughout or may have flapped forty times, and the state document
could not tell the two apart — which is the first question an operator asks.

Each change is now appended to a bounded ring in the same document, under the
same atomic replace, so it is durable exactly as the rest of the state is. It
records `STARTED`, every `STATE` change per timeframe, `CRASH_RECOVERED`,
`CRASH_LOOP_HALTED`, `RECOVERED`, `STOPPED` and `LOG_TRIMMED`, each with a UTC
timestamp, the timeframe where one applies, the prior and new state, and a
sanitized reason. `scheduler status` prints it.

**Three things it deliberately does not do.**

*It does not record a tick.* Every health write in the scheduler goes through
one chokepoint, `_set`, which compares before it records — so a thousand
identical heartbeats add nothing. A *fault* reason changing under an unchanged
health is still recorded, because `DEGRADED/CYCLE_TIMEOUT` and
`DEGRADED/MISSED_BARS:2` are different facts about different candles.

*It does not record idle bookkeeping.* `WAITING_FOR_BOUNDARY`,
`BAR_ALREADY_HANDLED` and `NO_BAR_YET` are what a healthy scheduler says all
day, and they churn between each other three times a candle. Recording them
would have spent the whole ring in an afternoon and pushed out the faults worth
keeping. This was found by test, not by inspection.

*It does not record a reason verbatim.* `read_policy_window` puts
`str(OSError)` into a reason, and that carries a filesystem path — an account
name with it — which is already true of `frame["reason"]` today and must not be
copied into a durable history. So a reason is reduced to its code, and the
detail after it survives only when it matches an allowlist that a chain of
exception type names passes (`BACKEND_UNAVAILABLE: URLError:ConnectionRefusedError`)
and an `OSError` string, a path, a quoted message or anything unforeseen does
not. Fail-closed: an unrecognised detail is simply absent. No quote, price,
account, token or path reaches the ring, and a reason is capped at 64
characters.

**The capacity is 64 entries, and that is the justification:** a transition is
written only when something actually changes, so a measured day of 1440 ticks
across M15 and H1 — including an hour of failing verdicts and its recovery —
produces **seven** entries and a 1727-byte state file, 2.6% of the 64 KB cap. 64
entries is therefore weeks of ordinary operation, and a worst-case full ring
with 32 crash stamps and both timeframes still saves an order of magnitude
inside the cap, which a test asserts. The ring is trimmed when an entry is
appended rather than at save time, so the history can never be the thing that
makes `State.save` fail. The `history` key is additive and the document version
is unchanged, so an older state file is read and extended rather than rejected.

### Task B — bounding the launchd logs

**The gap.** `StandardOutPath` and `StandardErrorPath` grew without bound.

**Why the obvious rotation would have been a lie.** launchd opens both files
itself, with `O_APPEND`, and holds those descriptors for the life of the job.
Rename the file and the descriptor follows the inode: the job keeps writing to
the renamed file and the "current" log stays empty for ever. Unlink it and the
inode survives, unreachable and uncounted by `du`, until the descriptor closes
— the bytes are still on the disk and the "rotation" has bounded nothing.
Neither can be fixed without making launchd reopen the file, which requires
restarting the job. A naive rename/unlink rotation would therefore have claimed
a guarantee it does not deliver, which is why none was implemented.

**`O_APPEND` is also what makes the correct answer small.** Every write goes to
the *current* end of the file, so truncating it in place genuinely reclaims the
space and launchd simply carries on at the new end — no descriptor invalidated,
no inode orphaned, nothing renamed, no helper process, no dependency and no
root. The tail is written back at the front first, so the most recent
diagnostics survive the trim. `scheduler run` takes the log prefix and bounds
`PREFIX.out` and `PREFIX.err` at every start and at a graceful exit; the plist
`scheduler launchd` prints passes that prefix into the command it supervises,
so installing it wires the bound with no extra operator step. `O_NOFOLLOW`
refuses a log path that has become a symlink, and a non-regular file is left
alone.

**What is guaranteed:** at every session boundary each stream is at most 1 MiB,
trimmed to its last 128 KiB — so at most ~2 MiB across both streams for the
scheduler's logs, with no root and no new dependency. The plist still carries no
owner token, and the token never passes through argv, so it cannot reach a log
that way.

**What is not guaranteed, stated rather than papered over:**

1. The bound is applied at session boundaries, not continuously. A single run
   that printed continuously would not be bounded until its next start. In
   practice `run` prints once, at exit, and a crash writes one traceback — and
   a crash loop is itself bounded by G8B2A.
2. A trim can lose bytes appended between reading the tail and the truncate. At
   a session boundary this process has not yet written and launchd is not
   writing, so the window is empty in practice, but it is not closed by a lock.
3. Nothing is bounded if the operator hand-edits the plist to point the streams
   somewhere other than the prefix passed to `run`, or drops `--log`. The
   printed plist is consistent; an edited one may not be.
4. A halted start trims the logs but records nothing, because a process that
   will not run must not edit the halt. The bytes dropped are printed instead.
5. launchd's own job logs under `/var/log/com.apple.xpc.launchd/` are the
   system's and are not touched.

### Tests

Forty-six new scheduler tests (185 in the file, 341 across the offline MT5
suite, all passing), with the same fake clock and temporary files as the rest:
nothing sleeps, no real process is started and no launchd agent is installed.
They cover the transitions recorded; a hundred identical ticks adding nothing;
idle churn adding nothing; the ring staying bounded and the document staying
inside its cap over 200 ticks; survival across a restart; an older document
without the key; a junk history replaced rather than trusted; the crash-loop
halt and the manual recovery both appearing in order; per-timeframe
attribution; a path, a token and a price shaped reason all failing to reach the
ring; a small log left alone; an oversized one trimmed to its tail; the inode
preserved and a descriptor opened *before* the trim still appending to the live
file afterwards — the property the whole approach rests on; a symlinked log
refused; both streams bounded through the real `run` command; and the G8B2A,
sleep/wake and no-replay contracts all still holding.

## G8B final — sanitized reasons at their source

**Status: IMPLEMENTED / OFFLINE ONLY / PM REVIEW PENDING.** One targeted
security correction, closing the gap G8B2B had only contained.

G8B2B kept paths out of the transition ring, but the leak was upstream of it:
`read_policy_window` reported `str(cause)` for an absent or unreadable policy
file, and `str(OSError)` names the path it failed on — an owner-local path
names the account. That reason is durable in `frame["reason"]` and is served by
the engine's read-only status API, so the ring was the second place it
appeared, not the first.

Reasons are now named by type, which is the rule `_transport` already applied
to transport failures, extended to the one function still exempt from it:
`POLICY_ABSENT: FileNotFoundError:ENOENT` rather than `POLICY_ABSENT: [Errno 2]
No such file or directory: '/Users/<name>/...'`. The `errno` constant is kept
because which refusal the OS gave is the diagnosis and the subclass alone does
not always say it — `OSError:ELOOP` for a symlinked policy, `OSError:ENOTDIR`
for a parent that is a file — and both halves are fixed constants that cannot
carry a path. A malformed file reports `POLICY_UNREADABLE: JSONDecodeError`
rather than quoting its own contents back. Every reason code and the
fail-closed behaviour are unchanged: no cycle is requested, nothing is claimed,
and the timeframe is `BLOCKED` exactly as before.

Two further interpolations of foreign data into a durable reason were found
while auditing that function and bounded in passing:

- `POLICY_TIMEFRAME` echoed the policy file's own `timeframe` field. It is
  named now only when it is a timeframe this module knows.
- `CYCLE_REFUSED` echoed the engine's `bar_open_utc` answer, read from a
  response of up to 256 KB, into a reason written to a document capped at
  64 KB. That was an availability bug rather than a disclosure one — a
  malformed answer from the loopback engine could make `State.save` raise and
  so crash the scheduler, which G8B2A would then have crash-loop halted. It is
  truncated to 32 characters.

The transition ring's allowlist is unchanged and still the second line of
defence: it now passes these details rather than stripping them, because they
are safe by construction at the point they are built.

### Remaining G8B reliability work

Named here, deliberately not built: owner-visible alerting when the scheduler
itself stops or blocks (G8B3, needs D6); a bounded retry policy for a backend
that is briefly unavailable
(still one attempt per claimed bar, never retried — the safe direction, and it
still loses a recoverable cycle); observation of a real laptop across long runs,
including a real launchd agent and a real crash loop on hardware, which no test
here substitutes for; and the first real end-to-end run once the gates above are
granted.

## Remaining prerequisites before any MT5 demo order may be sent

1. The GOLD-X0 PRD, threat model and risk policy, accepted independently.
2. W2 acceptance, so the evidence contract the gates depend on is settled.
3. Broker UTC/DST proof, source rights, quote/spread policy and the
   comparison bounds (D3–D5) approved for the account in question.
4. A reviewed demo executor: broker-native order APIs, never UI
   automation, on its own chart and terminal, leaving SAS StarEA and the
   monitoring-only snapshot EA untouched.
5. Explicit, separate owner authorization for demo sending, recorded with
   its scope and expiry.
6. A controlled demo UAT across sessions, volatility, gaps, restarts and
   limit breaches, with its evidence reviewed before anything is claimed.

7. An enumerable position and deal-history export from the terminal
   (per-position ticket, magic, comment, SL/TP; complete history for the
   reconciliation window). Today's export carries aggregates only, so an
   uncertain demo order could never be resolved and exposure would stay
   unknown — every entry would correctly be refused.
8. Confirmation on the demo account of the broker's stop level, freeze
   level, filling modes, and whether it preserves the order comment; the
   request builder takes these as parameters rather than assuming them.
9. A final CI run on the exact merge SHA of the executor change: it is
   risk-critical and must not merge on local evidence alone.

Live execution remains locked and is not unlocked by any of the above.
