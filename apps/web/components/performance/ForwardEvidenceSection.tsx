/**
 * A12C: the `FORWARD_OBSERVED` section.
 *
 * Structurally separate from the historical section and never merged
 * with it. Forward evidence is small, live and growing, so three states
 * that historical evidence rarely shows are first-class here:
 *
 * - **pending** -- targets still `OPEN`, shown as a count and never as
 *   a `0%` outcome;
 * - **insufficient evidence** -- a rate below its own display minimum,
 *   shown in words with its counts;
 * - **withheld** -- a population too small to describe at all, which
 *   the backend refuses before any count is serialized, so it never
 *   reaches this component.
 */

import { Notice } from "../ui/Notice";
import {
  DISPOSITION_LABEL,
  performanceWarningCopy,
} from "../../lib/product/copy";
import type { ForwardAnalyticsResponse } from "../../lib/contracts/performance";
import { ForwardBreakdownTable } from "./BreakdownTable";
import { OutcomeDistribution } from "./OutcomeDistribution";
import {
  EvidenceBadge,
  OutcomeContext,
  ProvenanceList,
  TargetMetricGroup,
} from "./PerformanceMetrics";
import { InterpretationNotes } from "./HistoricalEvidenceSection";
import { Panel, TwoColumn } from "./Panel";

/** The A11 disposition order, so the funnel always reads the same way. */
const DISPOSITION_ORDER = [
  "TRACKED_SIGNAL",
  "NO_TRADE",
  "ANALYSIS_UNAVAILABLE",
  "SURFACE_NOT_TRACKABLE",
  "PLAN_ALREADY_EXPIRED",
] as const;

export function ForwardEvidenceSection({
  response,
}: {
  response: ForwardAnalyticsResponse;
}) {
  /*
    Pending is the selected target's own `OPEN` count and nothing else.

    `signals_with_no_terminal_target` counts *signals* with no terminal
    target at any level, so it overlaps `open` rather than extending it:
    a signal whose TP1 target is still OPEN is usually also a signal
    with no terminal target, and adding the two double-counted it. The
    two answer different questions over different units, so the
    diagnostic is reported beside the pending figure under its own
    label instead.
  */
  const counts = response.context_counts;
  const pending = counts.open;
  const withoutTerminal = counts.signals_with_no_terminal_target;

  return (
    <section className="vs-stack" aria-labelledby="forward-evidence">
      <div className="flex flex-wrap items-center gap-x-3 gap-y-2">
        <h2
          id="forward-evidence"
          className="text-base font-semibold tracking-tight text-foreground"
        >
          Forward observed evidence
        </h2>
        <EvidenceBadge evidenceClass="FORWARD_OBSERVED" />
        <span className="font-mono text-[11px] text-secondary-foreground">
          {response.window.start} → {response.window.end}
        </span>
        <span className="text-xs text-secondary-foreground">
          {response.population.family} ·{" "}
          <span className="font-semibold text-foreground">
            {response.population.target_label}
          </span>
        </span>
      </div>

      {response.warnings.map((warning) => (
        <Notice key={warning} tone="warning">
          {performanceWarningCopy(warning)}
        </Notice>
      ))}

      {(pending > 0 || withoutTerminal > 0) && (
        <Notice>
          {pending > 0 && (
            <span className="block">
              Pending — not yet settled:{" "}
              <span className="font-semibold tabular-nums">{pending}</span>{" "}
              {response.population.target_label} target
              {pending === 1 ? "" : "s"} still open. A pending target has no
              outcome yet and is in no rate&apos;s denominator.
            </span>
          )}
          {withoutTerminal > 0 && (
            <span className="mt-2 block">
              Separately,{" "}
              <span className="font-semibold tabular-nums">
                {withoutTerminal}
              </span>{" "}
              tracked signal{withoutTerminal === 1 ? " has" : "s have"} no
              terminal target at any level yet. That counts signals, not
              targets, so it overlaps the figure above rather than adding to
              it.
            </span>
          )}
        </Notice>
      )}

      <dl className="grid grid-cols-2 gap-3 rounded-xl border border-border bg-card p-4 text-sm sm:grid-cols-3" aria-label="Forward outcome counts">
        <div><dt className="text-secondary-foreground">Target selesai</dt><dd className="mt-1 text-xl font-semibold tabular-nums">{counts.settled}</dd></div>
        <div><dt className="text-secondary-foreground">TP tercapai</dt><dd className="mt-1 text-xl font-semibold tabular-nums">{counts.tp_hit}</dd></div>
        <div><dt className="text-secondary-foreground">SL tercapai</dt><dd className="mt-1 text-xl font-semibold tabular-nums">{counts.sl_hit}</dd></div>
      </dl>

      <TargetMetricGroup
        metrics={response.metrics}
        coverage={response.metrics.signal_coverage}
        coverageAbsentNote="Signal Coverage is not published for this slice."
        evidenceClass="FORWARD_OBSERVED"
        population={`${response.population.family} · ${response.population.target_label}`}
        statusDetail={`Reconstructed from recorded event streams at ${response.window.reference_time}.`}
      />

      <TwoColumn
        left={
          <Panel
            title="Decision dispositions"
            subtitle="Every candidate opportunity in this population, by what was decided."
          >
            <OutcomeContext
              counts={response.disposition_counts}
              labels={DISPOSITION_ORDER.map(
                (value) => [value, DISPOSITION_LABEL[value]] as const,
              )}
            />
            {response.breakdowns.length > 0 && (
              <div className="mt-4">
                <h4 className="vs-subheading">
                  Breakdown by {response.breakdown_by}
                </h4>
                <p className="mb-2 text-xs text-secondary-foreground">
                  Rows below the disclosure minimum are omitted entirely:{" "}
                  {response.omitted_breakdown_rows} omitted.
                </p>
                <ForwardBreakdownTable response={response} />
              </div>
            )}
          </Panel>
        }
        right={
          <Panel
            title="Outcome distribution"
            subtitle={`Target states for ${response.population.target_label}, as published.`}
          >
            <OutcomeDistribution
              caption={`Outcome counts for ${response.population.family} ${response.population.target_label}, forward observed evidence, at ${response.window.reference_time}.`}
              footnote="Counts are published facts. Only Expired and Ambiguous carry a published rate; no share of the total is computed here, because a share is a rate the engine never published."
              rows={[
                { key: "TP_HIT", label: "TP hit", count: counts.tp_hit },
                { key: "SL_HIT", label: "SL hit", count: counts.sl_hit },
                {
                  key: "EXPIRED",
                  label: "Expired",
                  count: counts.expired,
                  rate: response.metrics.expired_rate,
                  testId: "metric-expired-rate",
                },
                {
                  key: "AMBIGUOUS",
                  label: "Ambiguous",
                  count: counts.ambiguous,
                  rate: response.metrics.ambiguous_rate,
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
                {
                  key: "RESOLVED",
                  label: "Resolved",
                  count: counts.resolved,
                  note: "TP hit plus SL hit; the TP-vs-SL denominator.",
                },
                {
                  key: "SETTLED",
                  label: "Settled",
                  count: counts.settled,
                  note: "Resolved plus expired and ambiguous.",
                },
                {
                  key: "NO_TERMINAL_TARGET",
                  label: "No terminal target yet",
                  count: counts.signals_with_no_terminal_target,
                  note: "Counts signals, not targets.",
                },
              ]}
            />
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
                ["Target level (stored)", response.population.target_level],
                ["Observation window start", response.window.start],
                ["Observation window end", response.window.end],
                ["Reference time", response.window.reference_time],
                [
                  "Outcome policy",
                  response.provenance.forward_outcome_policy_version,
                ],
                [
                  "Opportunity identity",
                  response.provenance.forward_opportunity_identity_version,
                ],
                [
                  "Providers observed",
                  response.provenance.providers.join(", ") || "—",
                ],
              ]}
            />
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
