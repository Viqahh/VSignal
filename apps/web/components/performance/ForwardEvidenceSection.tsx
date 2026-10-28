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
 * - **withheld** -- a population too small to describe at all, which the
 *   backend refuses before any count is serialized, so it never reaches
 *   this component.
 */

import { Notice } from "../ui/Notice";
import { PERFORMANCE_SAMPLE_DISCLOSURE } from "../../lib/product/disclosures";
import {
  DISPOSITION_LABEL,
  performanceWarningCopy,
} from "../../lib/product/copy";
import type { ForwardAnalyticsResponse } from "../../lib/contracts/performance";
import { ForwardBreakdownTable } from "./BreakdownTable";
import {
  EvidenceBadge,
  OutcomeContext,
  ProvenanceList,
  TargetMetricGroup,
} from "./PerformanceMetrics";

const FORWARD_COUNT_LABELS = [
  ["tp_hit", "TP hit"],
  ["sl_hit", "SL hit"],
  ["expired", "Expired"],
  ["ambiguous", "Ambiguous"],
  ["insufficient_data", "Insufficient data"],
  ["open", "Open (pending)"],
  ["resolved", "Resolved"],
  ["settled", "Settled"],
  ["signals_with_no_terminal_target", "No terminal target yet"],
] as const;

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
    a signal whose TP1 target is still OPEN is usually also a signal with
    no terminal target, and adding the two double-counted it. The two
    answer different questions over different units, so the diagnostic is
    reported beside the pending figure under its own label instead.
  */
  const pending = response.context_counts.open;
  const withoutTerminal = response.context_counts.signals_with_no_terminal_target;

  return (
    <section className="vs-stack" aria-labelledby="forward-evidence">
      <div className="flex flex-wrap items-center gap-3">
        <h2
          id="forward-evidence"
          className="text-lg font-semibold tracking-tight text-foreground"
        >
          Forward observed evidence
        </h2>
        <EvidenceBadge evidenceClass="FORWARD_OBSERVED" />
        <span className="font-mono text-xs text-secondary-foreground">
          {response.window.start} → {response.window.end}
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

      <section className="vs-card">
        <h3 className="vs-card__title">
          {response.population.family} · {response.population.target_label}
        </h3>
        <p className="vs-card__subtitle">
          Observed outcomes reconstructed from the recorded event streams at
          the reference time below.
        </p>
        <div className="mt-4">
          <TargetMetricGroup
            metrics={response.metrics}
            coverage={response.metrics.signal_coverage}
            coverageAbsentNote="Signal Coverage is not published for this slice."
          />
        </div>
        <h4 className="vs-subheading">Outcome context</h4>
        <OutcomeContext
          counts={response.context_counts}
          labels={FORWARD_COUNT_LABELS}
        />
        <h4 className="vs-subheading">Decision dispositions</h4>
        <OutcomeContext
          counts={response.disposition_counts}
          labels={DISPOSITION_ORDER.map(
            (value) => [value, DISPOSITION_LABEL[value]] as const,
          )}
        />
        <div className="vs-disclosure">{PERFORMANCE_SAMPLE_DISCLOSURE}</div>
      </section>

      {response.breakdowns.length > 0 && (
        <section className="vs-card">
          <h3 className="vs-card__title">
            Breakdown by {response.breakdown_by}
          </h3>
          <p className="vs-card__subtitle">
            Rows below the disclosure minimum are omitted entirely:{" "}
            {response.omitted_breakdown_rows} omitted.
          </p>
          <div className="mt-4">
            <ForwardBreakdownTable response={response} />
          </div>
        </section>
      )}

      <section className="vs-card">
        <h3 className="vs-card__title">Evidence provenance</h3>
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
      </section>
    </section>
  );
}
