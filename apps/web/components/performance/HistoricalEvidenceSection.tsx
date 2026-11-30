/**
 * A12C: the `HISTORICAL_SIMULATED` section.
 *
 * Structurally separate from the forward section and never merged with
 * it: its own heading, evidence badge, window, tables and provenance.
 * No total, axis or denominator is shared between the two.
 *
 * The metric cards describe **one published row** of the selected
 * dimension, named above them. They are not an aggregate computed here
 * -- summing the sealed report's rows in the browser would manufacture
 * a figure A10 never published.
 */

import { Notice } from "../ui/Notice";
import {
  HISTORICAL_EVIDENCE_DISCLOSURE,
  HISTORICAL_POOLED_TIMEFRAME_DISCLOSURE,
  PERFORMANCE_MISSING_EVIDENCE_DISCLOSURE,
  PERFORMANCE_NO_CLAIM_DISCLOSURE,
  PERFORMANCE_SAMPLE_DISCLOSURE,
} from "../../lib/product/disclosures";
import {
  breakdownKeyLabel,
  performanceWarningCopy,
} from "../../lib/product/copy";
import { coverageIsDefinedFor } from "../../lib/contracts/performance";
import type { HistoricalAnalyticsResponse } from "../../lib/contracts/performance";
import { HistoricalBreakdownTable } from "./BreakdownTable";
import { OutcomeDistribution } from "./OutcomeDistribution";
import {
  EvidenceBadge,
  ProvenanceList,
  TargetMetricGroup,
} from "./PerformanceMetrics";
import { Panel, TwoColumn } from "./Panel";
import { HistoricalRateChart } from "./HistoricalRateChart";

export function HistoricalEvidenceSection({
  response,
  dimensionLabel,
  selectedKey,
  target,
  publicRelease,
}: {
  response: HistoricalAnalyticsResponse;
  dimensionLabel: string;
  selectedKey: string | null;
  target: string;
  publicRelease?: { id: string; sha256: string };
}) {
  const row =
    response.breakdowns.find((candidate) => candidate.key === selectedKey) ??
    response.breakdowns[0];
  /*
    A warning belongs to the row that produced it.

    The response-level list is the union across every published row of
    this dimension, so showing it beside one row's metrics attributed
    another row's low sample -- or NEWS's by-design zero -- to the slice
    the reader selected. The two sets are rendered apart.
  */
  const rowWarnings = row?.warnings ?? [];
  const elsewhereWarnings = response.warnings.filter(
    (warning) => !rowWarnings.includes(warning),
  );
  const coverageDefined = coverageIsDefinedFor(response.dimension);
  const rowLabel = row ? breakdownKeyLabel(response.dimension, row.key) : null;
  const counts = row?.target_counts;
  const rowHref = (key: string) => `/performance?${new URLSearchParams({ evidence: "historical", target, dimension: response.dimension, row: key })}`;

  return (
    <section className="vs-stack" aria-labelledby="historical-evidence">
      <div className="flex flex-wrap items-center gap-x-3 gap-y-2">
        <h2
          id="historical-evidence"
          className="text-base font-semibold tracking-tight text-foreground"
        >
          Historical simulated evidence
        </h2>
        <EvidenceBadge evidenceClass="HISTORICAL_SIMULATED" />
        <span className="font-mono text-[11px] text-secondary-foreground">
          {response.window.start} → {response.window.end}
        </span>
        {row && (
          <span className="text-xs text-secondary-foreground">
            {response.population} · {dimensionLabel}:{" "}
            <span className="font-semibold text-foreground" title={row.key}>
              {rowLabel}
            </span>
          </span>
        )}
      </div>

      {/*
        §13.1: a pooled figure must not be read as a per-timeframe one.
        Shown on every dimension except `timeframe`, whose rows are
        single timeframes by construction. The note deliberately makes
        no claim about *this* row's composition -- the response does not
        carry it, instruments differ (some accepted cells are a single
        timeframe), and inferring it here would be inventing evidence.
      */}
      {response.dimension !== "timeframe" && (
        <Notice tone="warning">
          {HISTORICAL_POOLED_TIMEFRAME_DISCLOSURE}
        </Notice>
      )}

      {selectedKey && !response.breakdowns.some((candidate) => candidate.key === selectedKey) && (
        <Notice tone="warning">The requested row is not published for this population and dimension. Showing the first published row.</Notice>
      )}

      {rowWarnings.length > 0 && (
        <div className="space-y-2" data-testid="row-warnings">
          {rowWarnings.map((warning) => (
            <Notice key={warning} tone="warning">
              {performanceWarningCopy(warning)}
            </Notice>
          ))}
        </div>
      )}

      {elsewhereWarnings.length > 0 && (
        <Notice>
          <span className="block font-semibold">
            Applies to other rows of this breakdown, not to
            {rowLabel ? ` ${rowLabel}` : " the selected slice"}:
          </span>
          <ul className="mt-1 list-disc space-y-1 pl-5">
            {elsewhereWarnings.map((warning) => (
              <li key={warning}>{performanceWarningCopy(warning)}</li>
            ))}
          </ul>
        </Notice>
      )}

      {row ? (
        <>
        {(row.candidate_counts?.total_candidate_opportunities !== undefined || counts) && (
          <dl className="grid grid-cols-2 gap-3 rounded-xl border border-border bg-card p-4 text-sm sm:grid-cols-3" aria-label="Historical outcome counts">
            {row.candidate_counts?.total_candidate_opportunities !== undefined && <div><dt className="text-secondary-foreground">Candidate opportunities</dt><dd className="mt-1 text-xl font-semibold tabular-nums">{row.candidate_counts.total_candidate_opportunities}</dd></div>}
            {counts && <><div><dt className="text-secondary-foreground">TP hits</dt><dd className="mt-1 text-xl font-semibold tabular-nums">{counts.tp_hit}</dd></div><div><dt className="text-secondary-foreground">SL hits</dt><dd className="mt-1 text-xl font-semibold tabular-nums">{counts.sl_hit}</dd></div></>}
          </dl>
        )}
        <TargetMetricGroup
          metrics={row.metrics}
          coverage={row.metrics.signal_coverage}
          coverageAbsentNote={
            coverageDefined
              ? "This dimension shares its candidate population across asset families, so no coverage denominator is published for it."
              : "A direction slice has no candidate population of its own, so Signal Coverage is not defined for it."
          }
          evidenceClass="HISTORICAL_SIMULATED"
          population={`${response.population} · ${row.key}`}
          statusDetail="Replayed over a sealed, fixed window. Simulated, not traded."
        />
        </>
      ) : (
        <Panel title="No published row">
          <p className="vs-empty-note">
            The sealed report publishes no row for this population on this
            dimension.
          </p>
        </Panel>
      )}

      <HistoricalRateChart
        response={response}
        dimension={response.dimension}
        dimensionLabel={dimensionLabel}
        selectedKey={row?.key}
        rowHref={rowHref}
      />

      <TwoColumn
        left={
          <Panel
            title={`Breakdown by ${dimensionLabel}`}
            subtitle="Published rows in the report's own order."
          >
            <HistoricalBreakdownTable
              response={response}
              dimensionLabel={dimensionLabel}
              selectedKey={row?.key}
              rowHref={rowHref}
            />
          </Panel>
        }
        right={
          <Panel
            title="Outcome distribution"
            subtitle={
              row
                ? `Target states for ${rowLabel}, as published.`
                : "No row selected."
            }
          >
            {counts ? (
              <OutcomeDistribution
                caption={`Outcome counts for ${response.population} on ${dimensionLabel} ${row?.key ?? ""}, historical simulated evidence.`}
                footnote="Counts are published facts. Only Expired and Ambiguous carry a published rate; no share of the total is computed here, because a share is a rate the report never published."
                rows={[
                  { key: "TP_HIT", label: "TP hit", count: counts.tp_hit },
                  { key: "SL_HIT", label: "SL hit", count: counts.sl_hit },
                  {
                    key: "EXPIRED",
                    label: "Expired",
                    count: counts.expired,
                    rate: row?.metrics.expired_rate,
                    testId: "metric-expired-rate",
                  },
                  {
                    key: "AMBIGUOUS",
                    label: "Ambiguous",
                    count: counts.ambiguous,
                    rate: row?.metrics.ambiguous_rate,
                    testId: "metric-ambiguous-rate",
                  },
                  {
                    key: "INSUFFICIENT_DATA",
                    label: "Insufficient data",
                    count: counts.insufficient_data,
                    note: "In no rate's denominator.",
                  },
                  {
                    key: "OPEN",
                    label: "Open (pending)",
                    count: counts.open,
                    note: "In no rate's denominator.",
                  },
                ]}
              />
            ) : (
              <p className="vs-empty-note">
                {publicRelease
                  ? "Outcome counts are not included in this public release."
                  : "This row publishes candidate counts only; it carries no target outcomes by design."}
              </p>
            )}
          </Panel>
        }
      />

      <details className="rounded-xl border border-border bg-card p-4">
        <summary className="cursor-pointer font-semibold text-foreground">Methods, data sources and notes</summary>
      <TwoColumn
        left={
          <Panel title="Evidence provenance">
            <ProvenanceList
              entries={[
                ["Evidence class", response.evidence_class],
                ["Population", response.population],
                ["Window start", response.window.start],
                ["Window end", response.window.end],
                ...(publicRelease ? ([
                  ["Release ID", publicRelease.id],
                  ["Release SHA-256", publicRelease.sha256],
                ] as [string, string][]) : ([
                  ["Report hash", response.provenance.report_hash],
                  ["Report file SHA-256", response.provenance.report_file_sha256],
                  ["Dataset version", response.provenance.dataset_version],
                ] as [string, string][])),
                [
                  "Aggregation contract",
                  response.provenance.aggregation_contract_version,
                ],
                ["Outcome policy", response.provenance.outcome_policy_version],
              ]}
            />
            <div className="vs-disclosure">
              {HISTORICAL_EVIDENCE_DISCLOSURE}
            </div>
          </Panel>
        }
        right={
          <Panel title="How to read this">
            <InterpretationNotes />
          </Panel>
        }
      />
      </details>
    </section>
  );
}

/**
 * The three standing caveats, stated once per section rather than
 * scattered. None is dismissible.
 */
export function InterpretationNotes() {
  return (
    <ul className="space-y-3 text-sm">
      <li>
        <span className="block font-semibold text-foreground">
          Missing evidence is not 0% performance.
        </span>
        <span className="text-secondary-foreground">
          {PERFORMANCE_MISSING_EVIDENCE_DISCLOSURE}
        </span>
      </li>
      <li>
        <span className="block font-semibold text-foreground">
          A withheld rate carries no value at all.
        </span>
        <span className="text-secondary-foreground">
          {PERFORMANCE_SAMPLE_DISCLOSURE}
        </span>
      </li>
      <li>
        <span className="block font-semibold text-foreground">
          Recorded outcomes, not claims.
        </span>
        <span className="text-secondary-foreground">
          {PERFORMANCE_NO_CLAIM_DISCLOSURE}
        </span>
      </li>
    </ul>
  );
}
