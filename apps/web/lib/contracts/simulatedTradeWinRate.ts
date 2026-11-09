/** Presentation readiness only. A validated numeric read model needs separate policy approval. */
export type SimulatedTradeWinRateReadinessV1 = {
  version: "simulated-trade-win-rate-readiness-v1";
  status: "UNAVAILABLE";
  instrument: null;
  timeframe: null;
  evidence_class: "HISTORICAL_SIMULATED" | "FORWARD_OBSERVED";
  evaluation_window: null;
  policy_version: null;
  sample_size: null;
  coverage: null;
  provenance: null;
  unavailable_reason: "EXECUTION_AND_COST_EVIDENCE_NOT_INDEPENDENTLY_VALIDATED";
};
