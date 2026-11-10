/**
 * A12E: the public **UI preview** of the Performance page.
 *
 * This is the accepted A12C layout with **every value absent**. It
 * exists so the finished interface can be demonstrated on a public site
 * without the evidence behind it, and its defining property is
 * negative: **it reads nothing**. The page never calls an evidence
 * loader in this mode, so there is no request for a query parameter,
 * a crafted route or a client script to reach — isolation is a
 * consequence of the data never being fetched, not of a filter applied
 * afterwards.
 *
 * Three rules follow from that, and they are why this is a separate
 * component rather than a flag threaded through the real sections:
 *
 * 1. **No value is invented.** Every metric, count and provenance field
 *    renders the standard em dash. There is no fixture, no sample, no
 *    rounded-down figure and no "approximately".
 * 2. **Nothing implies a query happened.** The controls are present so
 *    the interface can be seen, and they are `disabled` and say why. A
 *    control that looks live would suggest the absent values were asked
 *    for and came back empty, which is a different and false claim.
 * 3. **No provenance leaks.** The real page publishes report hashes,
 *    windows, policy versions and provider names. Here those rows exist
 *    as labels with no values, because the labels are part of the
 *    design and the values are part of the evidence.
 */

import { Notice } from "../ui/Notice";
import { EvidenceBadge, RateCard } from "./PerformanceMetrics";
import { OutcomeDistribution } from "./OutcomeDistribution";
import { Panel, TwoColumn } from "./Panel";
import { PerformanceControls } from "./PerformanceControls";
import { HistoricalRateChart } from "./HistoricalRateChart";
import type {
  EvidenceClassId,
  HistoricalDimensionId,
  PerformanceTargetId,
} from "../../lib/contracts/performance";
import { PERFORMANCE_SHOWCASE_NOTICE } from "../../lib/product/disclosures";

const ABSENT = "Not available in this preview.";

/** The metric cards, in the accepted order, with no values. */
function ShowcaseMetrics() {
  return (
    <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-4">
      <RateCard label="Signal Coverage" rate={undefined} absentNote={ABSENT}
        testId="metric-signal-coverage" />
      <RateCard label="TP Hit Rate (TP-vs-SL)" rate={undefined} absentNote={ABSENT}
        testId="metric-tp-vs-sl" />
      <RateCard label="Resolution Rate" rate={undefined} absentNote={ABSENT}
        testId="metric-resolution-rate" />
      <div
        className="flex min-w-0 flex-col gap-1 rounded-xl border border-border bg-card p-4 shadow-sm shadow-black/20"
        data-testid="metric-evidence-status"
      >
        <span className="text-[11px] font-semibold uppercase tracking-wider text-secondary-foreground">
          Evidence status
        </span>
        <span className="text-xl font-bold leading-tight text-secondary-foreground">
          —
        </span>
        <span className="mt-auto pt-1 text-[11px] leading-relaxed text-secondary-foreground">
          {ABSENT}
        </span>
      </div>
    </div>
  );
}

type EvidenceClass = "HISTORICAL_SIMULATED" | "FORWARD_OBSERVED";

/** The breakdown table's shape, with no rows to show. */
function ShowcaseBreakdown({ dimensionLabel }: { dimensionLabel: string }) {
  return (
    <div
      className="vs-records-scroll vs-records-scroll--contained"
      tabIndex={0}
      role="region"
      aria-label={`Breakdown by ${dimensionLabel}, no data in this preview`}
    >
      <table className="vs-records" data-testid="historical-breakdown">
        <caption className="vs-sr-only">
          Breakdown by {dimensionLabel}. This is a user-interface preview;
          no evidence is loaded and every value is absent.
        </caption>
        <thead>
          <tr>
            <th scope="col">{dimensionLabel}</th>
            <th scope="col">Signal Coverage</th>
            <th scope="col">TP-vs-SL</th>
            <th scope="col">Resolution Rate</th>
            <th scope="col">Notes</th>
          </tr>
        </thead>
        <tbody>
          <tr>
            {/*
              One row, explicitly empty. A table with invented rows
              would be a fabricated breakdown; a table with no body at
              all would not show the layout being previewed.
            */}
            <th scope="row" data-label={dimensionLabel} className="font-semibold">
              —
            </th>
            <td data-label="Signal Coverage">—</td>
            <td data-label="TP-vs-SL">—</td>
            <td data-label="Resolution Rate">—</td>
            <td data-label="Notes">—</td>
          </tr>
        </tbody>
      </table>
    </div>
  );
}

const OUTCOME_ROWS = [
  ["TP_HIT", "TP hit"],
  ["SL_HIT", "SL hit"],
  ["EXPIRED", "Expired"],
  ["AMBIGUOUS", "Ambiguous"],
  ["INSUFFICIENT_DATA", "Insufficient data"],
  ["OPEN", "Open (pending)"],
] as const;

/** The forward page carries three further context counts. */
const FORWARD_OUTCOME_ROWS = [
  ...OUTCOME_ROWS,
  ["RESOLVED", "Resolved"],
  ["SETTLED", "Settled"],
  ["NO_TERMINAL_TARGET", "No terminal target yet"],
] as const;

/** A11's disposition vocabulary, in the accepted order. */
const DISPOSITION_ROWS = [
  ["TRACKED_SIGNAL", "Tracked signal"],
  ["NO_TRADE", "No trade"],
  ["ANALYSIS_UNAVAILABLE", "Analysis unavailable"],
  ["SURFACE_NOT_TRACKABLE", "Surface not trackable"],
  ["PLAN_ALREADY_EXPIRED", "Plan already expired"],
] as const;

const PROVENANCE_ROWS = [
  "Evidence class",
  "Population",
  "Window",
  "Policy version",
  "Identity version",
] as const;

export function PerformanceShowcase({
  evidence,
  target,
  targetLabel,
  dimension,
  dimensionLabel,
}: {
  evidence: EvidenceClassId;
  target: PerformanceTargetId;
  targetLabel: string;
  dimension: HistoricalDimensionId;
  dimensionLabel: string;
}) {
  const forward = evidence === "forward";
  const evidenceClass: EvidenceClass = forward
    ? "FORWARD_OBSERVED"
    : "HISTORICAL_SIMULATED";
  const heading = forward
    ? "Forward observed evidence"
    : "Historical simulated evidence";

  return (
    <>
      <Notice tone="warning">{PERFORMANCE_SHOWCASE_NOTICE}</Notice>

      <PerformanceControls
        evidence={evidence}
        target={target}
        dimension={dimension}
        showcase
      />

      <section className="vs-stack" aria-labelledby="showcase-evidence">
        <div className="flex flex-wrap items-center gap-x-3 gap-y-2">
          <h2
            id="showcase-evidence"
            className="text-base font-semibold tracking-tight text-foreground"
          >
            {heading}
          </h2>
          <EvidenceBadge evidenceClass={evidenceClass} />
          <span
            className="text-xs text-secondary-foreground"
            data-testid="showcase-target"
          >
            Target:{" "}
            <span className="font-semibold text-foreground">{targetLabel}</span>
          </span>
          <span className="text-xs text-secondary-foreground">
            No evidence is loaded in this preview.
          </span>
        </div>

        <ShowcaseMetrics />

        {!forward && (
          <HistoricalRateChart
            response={null}
            dimension={dimension}
            dimensionLabel={dimensionLabel}
          />
        )}

        <TwoColumn
          left={
            forward ? (
              /*
                The forward population has no breakdown dimension to
                choose -- every one of them sits below the disclosure
                floor -- so the real page shows decision dispositions
                here instead. The preview follows the same shape rather
                than offering a control the authorized surface does not.
              */
              <Panel
                title="Decision dispositions"
                subtitle="Layout preview; no counts are loaded."
              >
                <dl className="vs-grid" data-testid="showcase-dispositions">
                  {DISPOSITION_ROWS.map(([key, label]) => (
                    <div key={key} className="flex min-w-0 flex-col gap-0.5">
                      <dt className="text-[11px] font-semibold uppercase tracking-wider text-secondary-foreground">
                        {label}
                      </dt>
                      <dd className="font-medium text-secondary-foreground">—</dd>
                    </div>
                  ))}
                </dl>
              </Panel>
            ) : (
              <Panel
                title={`Breakdown by ${dimensionLabel}`}
                subtitle="Layout preview; no published rows are loaded."
              >
                <ShowcaseBreakdown dimensionLabel={dimensionLabel} />
              </Panel>
            )
          }
          right={
            <Panel
              title="Outcome distribution"
              subtitle="Layout preview; no counts are loaded."
            >
              <OutcomeDistribution
                caption={`Outcome distribution for ${targetLabel}. This is a user-interface preview; no evidence is loaded and every value is absent.`}
                footnote="Every value here is absent because nothing was loaded. An absent value is not a zero, and no figure on this page was computed, estimated or sampled."
                rows={(forward ? FORWARD_OUTCOME_ROWS : OUTCOME_ROWS).map(
                  ([key, label]) => ({ key, label, count: null, note: ABSENT }),
                )}
              />
            </Panel>
          }
        />

        <TwoColumn
          left={
            <Panel title="Evidence provenance">
              {/*
                Labels without values. The labels are the design; the
                values are the evidence, and this mode has none.
              */}
              <dl
                className="grid grid-cols-1 gap-x-6 gap-y-2 sm:grid-cols-2"
                data-testid="showcase-provenance"
              >
                {PROVENANCE_ROWS.map((label) => (
                  <div key={label} className="min-w-0 border-b border-border/50 pb-2">
                    <dt className="text-[11px] uppercase tracking-wider text-secondary-foreground">
                      {label}
                    </dt>
                    <dd className="mt-0.5 font-mono text-[11px] text-secondary-foreground">
                      —
                    </dd>
                  </div>
                ))}
              </dl>
            </Panel>
          }
          right={
            <Panel title="About this preview">
              <ul className="space-y-3 text-sm">
                <li>
                  <span className="block font-semibold text-foreground">
                    Nothing here was queried.
                  </span>
                  <span className="text-secondary-foreground">
                    This page makes no analytics request of any kind. The
                    values are absent because none was loaded, not because a
                    query returned nothing.
                  </span>
                </li>
                <li>
                  <span className="block font-semibold text-foreground">
                    An em dash is not a zero.
                  </span>
                  <span className="text-secondary-foreground">
                    No figure on this page was computed, estimated or
                    sampled, and no sample data stands in for a result.
                  </span>
                </li>
                <li>
                  <span className="block font-semibold text-foreground">
                    The real surface is elsewhere and stays closed.
                  </span>
                  <span className="text-secondary-foreground">
                    Historical and forward analytics remain restricted to
                    authorized environments, and this preview has no path to
                    them.
                  </span>
                </li>
              </ul>
            </Panel>
          }
        />
      </section>
    </>
  );
}
