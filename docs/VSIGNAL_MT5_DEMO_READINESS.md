# MT5 Demo readiness — local preparation only

The integrated `/gold` workspace currently controls the synthetic platform.
Its `SIMULATED` connection, approvals, candles, entries, alerts, and performance
are labelled synthetic. No real MT5 Demo order is sent. `/account` owns session
and host access; `/gold/local` retains the gated owner-local monitor.

## Gate before observing real Demo data

The owner and broker must record source-data rights for this account, broker
UTC/DST and host-clock proof, an approved session calendar, freshness and
comparison bounds, and a non-expired approval scoped to XAUUSD.m M15/H1 and a
fixed monitoring window. The real capture transport and challenge-bound
evidence path then need a bounded, read-only Demo test. A `VERIFIED` result
must come from a passed comparison for that exact completed candle; an old
synthetic approval or a historical success cannot substitute for it.

## Gate before sending any Demo order

After the read-only evidence path is accepted, the owner must separately
approve a bounded Demo UAT naming the Demo account, instrument, timeframe,
order limit, lot/exposure limits, loss limit, stop procedure, time window, and
responsible operator. Validate account mode, broker connection, position
state, SL/TP and kill switch immediately before the first send. Keep live-money
sending disabled. A failed or uncertain send remains blocked until reconciled.

The current code contains no user control that grants these approvals. No
environment flag, synthetic approval, or button in the website activates real
capture or order sending. See `VSIGNAL_MVP_CONTRACT.md` §6 for the remaining
external gates and `VSIGNAL_MVP_LOCAL_DEMO.md` for a synthetic run.
