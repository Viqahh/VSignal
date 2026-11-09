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
- decision-bar freshness (two M15 bars); a stale or replayed bar is refused;
- trading session — custom Asia/Jakarta hours, or broker hours, which means
  every hour the market is actually open, never forced 24/7;
- concurrent positions and entries per trading day (Asia/Jakarta);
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
- risk budget: the volume is reduced, or the entry refused, so a stop-out
  stays inside the remaining daily cash budget;
- a broker-side protective stop is always placed; there is no mode without
  one;
- margin against the account's free margin.

Order lifecycle: validate → reserve a durable unique intent (account mode,
direction and decision bar) → send once → **confirm against the broker's
own book** → reconcile. A send whose outcome is unknown is recorded
`UNCERTAIN` and resolved by reading the broker back, so an order is never
assumed to have succeeded because it was submitted. The simulated broker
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
5. **Step 12 bars** — the simulated clock advances, the position settles at
   its target or stop, and the realized P/L, cooldown and re-entry gates
   change accordingly.
6. **Trade History** — the trade, the refusals and the signal-to-order
   audit trail, with the win rate labelled by sample size and never mixed
   across account modes.
7. **Engage kill switch** — every new entry is refused and the mode drops
   to `DISABLED`. It does not close an open position.

To read a real local MT5 demo account instead, point
`VSIGNAL_LOCAL_GOLD_MT5_ACCOUNT_FILE` at an absolute path holding a
read-only export the owner's own terminal wrote, then use **Connect local
MT5 (read-only)**. The adapter refuses a snapshot that is not a demo
account and refuses outright any snapshot carrying a `password`,
`investor_password`, `login` or `token` field. No credential is ever
accepted, stored or displayed by the website.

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

Live execution remains locked and is not unlocked by any of the above.
