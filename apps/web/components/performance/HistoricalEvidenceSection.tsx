/**
 * A12C: the `HISTORICAL_SIMULATED` section.
 *
 * Structurally separate from the forward section and never merged with
 * it: its own heading, its own evidence badge, its own window and its
 * own table. No total, axis or denominator is shared between the two.
 *
 * The metric cards describe **one published row** of the selected
 * dimension, named in the cards' own heading. They are not an aggregate
 * computed here -- summing the sealed report's rows in the browser would
 * be manufacturing a figure that A10 never published, which is exactly
 * what the evidence discipline forbids.
 */

import { Notice } from "../ui/Notice";
import {
  HISTORICAL_EVIDENCE_DISCLOSURE,
  PERFORMANCE_SAMPLE_DISCLOSURE,
} from "../../lib/product/disclosures";
import { performanceWarningCopy } from "../../lib/product/copy";
import { coverageIsDefinedFor } from "../../lib/contracts/performance";
import type { HistoricalAnalyticsResponse } from "../../lib/contracts/performance";
import { HistoricalBreakdownTable } from "./BreakdownTable";
import {
  EvidenceBadge,
  OutcomeContext,
  ProvenanceList,
  TargetMetricGroup,
} from "./PerformanceMetrics";

/** A10's own target-count vocabulary, in a stable display order. */
const TARGET_COUNT_LABELS = [
  ["tp_hit", "TP hit"],
  ["sl_hit", "SL hit"],
  ["expired", "Expired"],
  ["ambiguous", "Ambiguous"],
  ["insufficient_data", "Insufficient data"],
  ["open", "Open (pending)"],
] as const;

export function HistoricalEvidenceSection({
  response,
  dimensionLabel,
  selectedKey,
}: {
  response: HistoricalAnalyticsResponse;
  dimensionLabel: string;
  selectedKey: string | null;
}) {
  const row =
    response.breakdowns.find((candidate) => candidate.key === selectedKey) ??
    response.breakdowns[0];
  const warnings = Array.from(
    new Set([...(row?.warnings ?? []), ...response.warnings]),
  );
  const coverageDefined = coverageIsDefinedFor(response.dimension);

  return (
    <section className="vs-stack" aria-labelledby="historical-evidence">
      <div className="flex flex-wrap items-center gap-3">
        <h2
          id="historical-evidence"
          className="text-lg font-semibold tracking-tight text-foreground"
        >
          Historical simulated evidence
        </h2>
        <EvidenceBadge evidenceClass="HISTORICAL_SIMULATED" />
        <span className="font-mono text-xs text-secondary-foreground">
          {response.window.start} → {response.window.end}
        </span>
      </div>

      {warnings.map((warning) => (
        <Notice key={warning} tone="warning">
          {performanceWarningCopy(warning)}
        </Notice>
      ))}

      {row ? (
        <section className="vs-card">
          <h3 className="vs-card__title">
            {response.population} · {dimensionLabel}: {row.key}
          </h3>
          <p className="vs-card__subtitle">
            Replayed outcomes for this published slice. Each rate is shown
            with the counts it was computed from.
          </p>
          <div className="mt-4">
            <TargetMetricGroup
              metrics={row.metrics}
              coverage={row.metrics.signal_coverage}
              coverageAbsentNote={
                coverageDefined
                  ? "This dimension shares its candidate population across asset families, so no coverage denominator is published for it."
                  : "A direction slice has no candidate population of its own, so Signal Coverage is not defined for it."
              }
            />
          </div>
          {row.target_counts && (
            <>
              <h4 className="vs-subheading">Outcome context</h4>
              <OutcomeContext
                counts={row.target_counts}
                labels={TARGET_COUNT_LABELS}
              />
            </>
          )}
          {row.candidate_counts && (
            <>
              <h4 className="vs-subheading">Candidate funnel</h4>
              <OutcomeContext
                counts={row.candidate_counts}
                labels={[
                  ["total_candidate_opportunities", "Candidate opportunities"],
                  ["analysis_available", "Analysis available"],
                  ["strategy_directional", "Directional decision"],
                  ["risk_rejected", "Risk rejected"],
                  ["outcome_eligible", "Outcome eligible"],
                ]}
              />
            </>
          )}
          <div className="vs-disclosure">{PERFORMANCE_SAMPLE_DISCLOSURE}</div>
        </section>
      ) : (
        <section className="vs-card">
          <p className="vs-empty-note">
            The sealed report publishes no row for this population on this
            dimension.
          </p>
        </section>
      )}

      <section className="vs-card">
        <h3 className="vs-card__title">Breakdown by {dimensionLabel}</h3>
        <p className="vs-card__subtitle">
          Published rows in the report&apos;s own order.
        </p>
        <div className="mt-4">
          <HistoricalBreakdownTable
            response={response}
            dimensionLabel={dimensionLabel}
          />
        </div>
      </section>

      <section className="vs-card">
        <h3 className="vs-card__title">Evidence provenance</h3>
        <ProvenanceList
          entries={[
            ["Evidence class", response.evidence_class],
            ["Population", response.population],
            ["Window start", response.window.start],
            ["Window end", response.window.end],
            ["Report hash", response.provenance.report_hash],
            ["Report file SHA-256", response.provenance.report_file_sha256],
            ["Dataset version", response.provenance.dataset_version],
            [
              "Aggregation contract",
              response.provenance.aggregation_contract_version,
            ],
            ["Outcome policy", response.provenance.outcome_policy_version],
          ]}
        />
        <div className="vs-disclosure">{HISTORICAL_EVIDENCE_DISCLOSURE}</div>
      </section>
    </section>
  );
}
