import type { HistoricalRelease } from "../../lib/contracts/publicHistoricalRelease";
import { performanceWarningCopy } from "../../lib/product/copy";
import { Notice } from "../ui/Notice";
import { EvidenceBadge, ProvenanceList, RateCard } from "./PerformanceMetrics";

export function HistoricalReleaseSection({
  release,
  artifactSha256,
  localPreview,
}: {
  release: HistoricalRelease;
  artifactSha256: string;
  localPreview: boolean;
}) {
  return (
    <section className="vs-stack" aria-labelledby="historical-release">
      <div className="flex flex-wrap items-center gap-3">
        <h2 id="historical-release" className="text-base font-semibold text-foreground">
          Historical simulated evidence
        </h2>
        <EvidenceBadge evidenceClass="HISTORICAL_SIMULATED" />
      </div>
      {localPreview && (
        <Notice tone="warning">
          Private engineering preview. Publication rights and release approval are pending.
        </Notice>
      )}
      <p className="text-sm text-secondary-foreground">
        Crypto · risk-v0.3/TP1 · 2022–2024 · frozen policy. One fixed aggregate;
        instrument and timeframe breakdowns are unavailable in this release.
      </p>
      <Notice tone="warning">
        This aggregate is candidate-weighted and dominated by M1. It does not
        describe every timeframe or predict future performance.
      </Notice>
      {release.warnings.map((warning) => (
        <Notice key={warning} tone="warning">{performanceWarningCopy(warning)}</Notice>
      ))}
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
        <RateCard
          label="TP Hit Rate (TP-vs-SL)"
          rate={{ ...release.metrics.tp_vs_sl, min_required: null }}
          testId="metric-tp-vs-sl"
        />
        <RateCard
          label="Resolution Rate"
          rate={{ ...release.metrics.resolution_rate, min_required: null }}
          testId="metric-resolution-rate"
        />
      </div>
      <div className="rounded-xl border border-border bg-card p-4 sm:p-5">
        <h3 className="mb-3 text-sm font-semibold text-foreground">Release provenance</h3>
        <ProvenanceList entries={[
          ["Evidence class", release.evidence_class],
          ["Target population", release.population],
          ["Window start", release.window.start],
          ["Window end", release.window.end],
          ["Release ID", release.release_id],
          ["Release SHA-256", artifactSha256],
          ["Aggregation contract", release.provenance.aggregation_contract_version],
          ["Outcome policy", release.provenance.outcome_policy_version],
        ]} />
      </div>
    </section>
  );
}
