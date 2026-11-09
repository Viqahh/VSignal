# PERF-WR3 MVP — presentation readiness only

The existing `/performance` page now has a separate Simulated Trade Win Rate section for the selected historical or forward evidence class. Both display **N/A — execution and cost evidence not independently validated**. TP-vs-SL remains the A12 resolved-target outcome rate; it is never reused as a trade result. The Showcase uses the same static section and still makes no evidence request.

`SimulatedTradeWinRateReadinessV1` is a versioned, unavailable-only presentation contract. It names instrument, timeframe, evidence class, evaluation window, policy version, sample size, coverage, provenance and unavailable reason. All evidence-dependent fields are `null`; the only status is `UNAVAILABLE`. The UI renders no count, percentage, provenance value or version. A later numeric read model would require independent execution and cost validation, a separate product-policy decision under §13.1, and A13 access/publication approval. WR2B structural PASS alone does not satisfy those gates. Forward trade Win Rate needs its own validation.

This change adds no evidence reader, API route, provider call or calculation. Existing A12 contracts, feature gates, historical and forward outcome logic, and Gold Monitoring are unchanged.
