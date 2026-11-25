# Product Development P1 — Smart Alerts and MT5 Mobile (owner prompt, 25 Nov 2026)

Parallel non-release workstream. Base `f12d520`. Implementation, local verification and one PR; merge, deployment,
runtime refresh and any external send stay with the owner.

- Reuse the existing outbox, API, host agent, EA and Peringatan Pintar tab; close confirmed gaps only.
- Alerts from authoritative events only: signal, monitoring, execution, risk; planned, attempted, simulated and
  broker-confirmed events told apart.
- Delivery: durable, deduplicated, opt-in per category and timeframe, rate-limited to MT5's limits, bounded retries,
  expiry, unknown outcomes never repeated, read/unread history, honest status.
- MT5 Mobile: pairing, binding, revocation, gated test and a controlled UAT procedure, all offline. Sending stays off.
- Not in scope: order sending, owner policy, installed runtime, MT5 terminals, StarEA, shadow collector, strategy
  research (PR 99/100), P2-P6.

Supervisor addition during the run (roadmap only, no P1 change): Markets4you (E-Global MT5 Demo) beside Monex.
