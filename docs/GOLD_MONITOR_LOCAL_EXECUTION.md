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
