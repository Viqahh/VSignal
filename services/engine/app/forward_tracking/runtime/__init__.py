"""A11D forward runtime: capture, acquisition and ingestion.

This subpackage is the **only** place in `app.forward_tracking` permitted to
reach a provider or a database. It is deliberately **not** imported by
`app.forward_tracking.__init__`, so the accepted A11B/A11C boundary test --
`import app.forward_tracking` reaches no HTTP client -- keeps holding
mechanically rather than by convention.

* `capture` is pure: accepted runtime artifact -> validated A11B records.
* `tracking` owns the one-transaction capture into the three stores.
* `acquisition` reuses the accepted provider stacks; it adds none.
* `ingestion` orchestrates acquire -> durable coverage -> accepted A11C
  `resolve()` -> append, in that causal order.

No scheduler, no worker, no polling loop, no metric, no route beyond the
accepted analysis surfaces' internal side effect.
"""
