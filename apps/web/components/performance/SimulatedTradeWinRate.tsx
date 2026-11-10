import type { SimulatedTradeWinRateReadinessV1 } from "../../lib/contracts/simulatedTradeWinRate";

export function SimulatedTradeWinRate({
  evidence,
}: {
  evidence: "historical" | "forward";
}) {
  const readiness: SimulatedTradeWinRateReadinessV1 = {
    version: "simulated-trade-win-rate-readiness-v1",
    status: "UNAVAILABLE",
    instrument: null,
    timeframe: null,
    evidence_class: evidence === "historical" ? "HISTORICAL_SIMULATED" : "FORWARD_OBSERVED",
    evaluation_window: null,
    policy_version: null,
    sample_size: null,
    coverage: null,
    provenance: null,
    unavailable_reason: "EXECUTION_AND_COST_EVIDENCE_NOT_INDEPENDENTLY_VALIDATED",
  };

  return (
    <section
      aria-labelledby="simulated-trade-win-rate"
      className="rounded-xl border border-border bg-card p-4 shadow-sm shadow-black/20 sm:p-5"
      data-testid="simulated-trade-win-rate"
      data-evidence-class={readiness.evidence_class}
    >
      <div className="flex flex-col gap-2 sm:flex-row sm:items-start sm:justify-between sm:gap-4">
        <div className="min-w-0">
          <h2 id="simulated-trade-win-rate" className="text-base font-semibold tracking-tight text-foreground">
            Simulated Trade Win Rate
          </h2>
          <p className="mt-1 text-sm text-secondary-foreground">
            {evidence === "historical" ? "Historical simulation readiness" : "Forward trade readiness"} · Separate from target outcomes
          </p>
        </div>
        <span className="self-start rounded-full border border-border bg-secondary/40 px-3 py-1 text-xs font-semibold text-secondary-foreground">
          Unavailable
        </span>
      </div>
      <p className="mt-3 text-sm font-semibold text-foreground" data-testid="trade-win-rate-status">
        N/A — execution and cost evidence not independently validated
      </p>
      <p className="mt-2 max-w-3xl text-sm leading-relaxed text-secondary-foreground">
        TP-vs-SL counts resolved target hits. A simulated trade Win Rate would require independently validated fills, exits and costs for closed trades; a target hit alone does not establish a net winning trade.
        {evidence === "forward" ? " Forward trade Win Rate remains unavailable pending its own validation." : ""}
      </p>
    </section>
  );
}
