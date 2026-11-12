# VSignal MVP — local synthetic demo

Everything below runs on one machine, against the offline simulator and a
labelled synthetic price path. No paid provider is called, no real broker
order can be sent, nothing is deployed and no real market is observed.

The deployment refuses to start the platform at all without the flags in §1,
and refuses synthetic data and synthetic approvals unless it is told it is a
synthetic deployment. That is deliberate: a real deployment cannot fall into
this mode by omission.

## 1. The engine

```bash
cd services/engine
export VSIGNAL_PLATFORM_ENABLED=true
export VSIGNAL_PLATFORM_SYNTHETIC=true
export VSIGNAL_PLATFORM_MARKET_DATA=SYNTHETIC
export VSIGNAL_PLATFORM_REGISTRATION=open
export VSIGNAL_PLATFORM_DB="$HOME/.vsignal/platform.db"
export VSIGNAL_PLATFORM_WORKSPACES="$HOME/.vsignal/workspaces"
.venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000
```

`VSIGNAL_PLATFORM_LOOPBACK_ONLY` defaults to `true`: the platform answers
loopback callers only, so switching it on does not by itself expose it.

## 2. The website

```bash
cd apps/web
VSIGNAL_PLATFORM_ENABLED=true VSIGNAL_ENGINE_BASE_URL=http://127.0.0.1:8000 pnpm dev
```

Open <http://localhost:3000/account> to register or sign in, then use
<http://localhost:3000/gold> for monitoring, simulated auto entry, alerts and
performance. Host enrollment and revocation remain on `/account`. Without the
flag these pages are 404 unless the separate owner-local Gold gate is enabled.

Register an account (password ≥ 12 characters), then, per timeframe:

1. **Install synthetic approval** — a labelled `SYNTHETIC-ONLY` approval with
   the complete host-clock and quote policy triplets. It appears only on a
   synthetic deployment.
2. **Start automatic monitoring** — the authorization the pipeline requires.
   It starts nothing by itself; your own host is what observes.
3. **Enroll a host** — the page prints a single-use code that expires in 15
   minutes. The agent token never passes through the browser.
4. **Connect simulated account**, set the risk settings, tick *Enter
   automatically*, choose the timeframes.

## 3. The host agent

On the same machine, in a second shell:

```bash
cd <repo root>
PYTHONPATH="$PWD:$PWD/services/engine" services/engine/.venv/bin/python -m mt5.vsignal_agent enroll --code <code from the page>
```

It prints the agent token and the device fingerprint it bound to. Put the
token in the environment of the host, never in a file the website reads:

```bash
export VSIGNAL_AGENT_TOKEN=<printed token>
export VSIGNAL_PLATFORM_SYNTHETIC=true   # this host builds labelled synthetic captures
PYTHONPATH="$PWD:$PWD/services/engine" services/engine/.venv/bin/python -m mt5.vsignal_agent \
  run --state "$HOME/.vsignal/agent.json" --synthetic-capture --timeframe M15 --timeframe H1
```

Without `--synthetic-capture` the agent prints the outstanding external gates
and exits 2: there is no real capture mode in this build, by design. With the
flag but without `VSIGNAL_PLATFORM_SYNTHETIC=true` in **this host's** own
environment it refuses at startup with `SYNTHETIC_CAPTURE_REFUSED`, because the
engine will not produce labelled synthetic data in a process that has not said
it is a synthetic one. The flag is the operator's intent; this is the guard
agreeing, and before every cycle the backend must itself answer that it is the
synthetic demo.

The loop is the accepted G8A/G8B scheduler. It observes completed candles
only, refuses to run on a clock anomaly, keeps one durable claim per candle,
survives sleep/wake and restart, and reports health back over the heartbeat.
Monitoring continues whether or not the browser is open; closing the page
changes nothing.

## 4. What to watch

- `/gold` → the timeframe's monitoring card: state, approval, verification,
  last decision, recorded cycles.
- *Automatic entry* → the order intents, each with `AUTO` origin, a stop, a
  target and the account mode that produced it.
- *Performance* → per-timeframe figures computed from the ledger's own closed
  rows, with coverage and limitations stated, and forward outcomes kept apart
  from historical backtests.
- *Alerts* → the recorded outbox. The channel is `OUTBOX` and the state is
  `RECORD_ONLY`: nothing is pushed, emailed or posted anywhere.

## 5. Checks

```bash
PYTHONPATH="$PWD/services/engine:$PWD" services/engine/.venv/bin/python -m pytest services/engine/tests/platform services/engine/tests/local_gold tests/mt5 -q
```

```bash
cd services/engine && .venv/bin/ruff check .
```

```bash
cd apps/web && pnpm vitest run && pnpm tsc --noEmit && pnpm eslint app lib components tests
```

## 6. What this demo does not show

- No real MT5 Demo order is sent. The MT5 adapter is read-only by
  construction and real sending awaits a bounded Demo UAT authorization.
- No real market data. The synthetic series is labelled `SYNTHETIC` on every
  decision it produces.
- No real approval. The synthetic approval is labelled `SYNTHETIC-ONLY`; the
  expired G2 diagnostic policy is not reused.
- No delivery channel. Alerts are recorded, never sent.
