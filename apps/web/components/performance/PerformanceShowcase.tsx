import { Notice } from "../ui/Notice";
import { PerformanceControls } from "./PerformanceControls";
import { Panel } from "./Panel";
import type { EvidenceClassId, HistoricalDimensionId, PerformanceTargetId } from "../../lib/contracts/performance";
import { PERFORMANCE_SHOWCASE_NOTICE } from "../../lib/product/disclosures";

/** Public presentation only. No evidence loader is reachable from this component. */
export function PerformanceShowcase({ evidence, target, targetLabel, dimension, dimensionLabel }: {
  evidence: EvidenceClassId;
  target: PerformanceTargetId;
  targetLabel: string;
  dimension: HistoricalDimensionId;
  dimensionLabel: string;
}) {
  const historical = evidence === "historical";
  return <div className="vs-stack">
    <Notice tone="warning">{PERFORMANCE_SHOWCASE_NOTICE}</Notice>
    <PerformanceControls evidence={evidence} target={target} dimension={dimension} showcase />
    <section className="grid gap-4 lg:grid-cols-2" aria-label="Evaluation type">
      <Panel title={historical ? "Historical · simulation" : "Forward · observation"}>
        <p data-testid="showcase-target" className="text-sm text-foreground">Target: {targetLabel}</p>
        <p className="mt-2 text-sm leading-relaxed text-secondary-foreground">
          {historical
            ? `Historical results use a frozen period and evaluation policy. Comparisons by ${dimensionLabel.toLowerCase()} are available only to authorized readers.`
            : "Forward results come from signals observed after publication. Figures appear only when evidence and sample thresholds are met."}
        </p>
        <p className="mt-3 text-sm text-secondary-foreground">The selection above changes the display explanation only; no evidence is fetched.</p>
      </Panel>
      <Panel title="Reading signal results">
        <dl className="space-y-3 text-sm">
          <div><dt className="font-semibold text-foreground">TP Hit Rate</dt><dd className="text-secondary-foreground">Share of targets reaching TP among completed TP or SL outcomes; always consider sample size.</dd></div>
          <div><dt className="font-semibold text-foreground">Resolution Rate</dt><dd className="text-secondary-foreground">Share of resolved targets reaching TP or SL.</dd></div>
          <div><dt className="font-semibold text-foreground">Trading Win Rate</dt><dd className="text-secondary-foreground">Requires separate execution and cost evidence. This metric is unavailable in Signal Performance.</dd></div>
        </dl>
      </Panel>
    </section>
    <p className="text-sm text-secondary-foreground">Have a Gold Monitor account? <a href="/account#kinerja" className="font-semibold text-primary underline underline-offset-4 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring">View account Trading Performance</a>.</p>
  </div>;
}
