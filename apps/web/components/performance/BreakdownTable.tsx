/**
 * A12C breakdown tables.
 *
 * Real `<table>` semantics with scope'd headers and a caption naming the
 * population, window and evidence class, wrapped in the existing
 * horizontal-scroll container so a wide table never pushes the document
 * sideways on a narrow screen.
 *
 * Below 900px the accepted `vs-records` rules turn each row into a
 * card and hide the header row, so every cell carries the `data-label`
 * that rule renders in its place -- a value never loses its column name
 * on a phone.
 *
 * The wrapper is focusable and named. A region that scrolls must be
 * reachable by keyboard -- a mouse user can drag it, and without
 * `tabindex` a keyboard user simply cannot see the columns past the
 * edge. Flagged by axe (`scrollable-region-focusable`) once the
 * two-column layout made the table's column narrow enough to scroll at
 * more widths.
 *
 * Row order is the server's. The engine sorts deterministically -- the
 * canonical timeframe and disposition orders first, everything else
 * lexicographically -- and this component does not re-sort, so two
 * readers of the same slice see the same order.
 *
 * A cell whose rate was withheld shows the words, never `0%`.
 */

import { formatRateStringAsPercent } from "../../lib/format/percent";
import {
  breakdownKeyLabel,
  performanceWarningCopy,
  performanceWarningLabel,
  suppressionCopy,
} from "../../lib/product/copy";
import type {
  ForwardAnalyticsResponse,
  HistoricalAnalyticsResponse,
  RatePayload,
} from "../../lib/contracts/performance";

/**
 * One rate inside a table cell: the value with its denominator, or the
 * withheld state in words. Never a bar, never a colour-only signal.
 */
function RateCell({ rate }: { rate: RatePayload | null | undefined }) {
  if (!rate) {
    return <span className="text-secondary-foreground">Not published</span>;
  }
  if (rate.suppressed) {
    return (
      <span className="text-warning" data-suppressed="true">
        {suppressionCopy(rate.suppression_reason)}
        <span className="block font-mono text-[11px] text-secondary-foreground">
          {rate.numerator} / {rate.denominator}
        </span>
        <span className="block text-[11px] text-secondary-foreground">
          Sample size {rate.sample_size}
        </span>
      </span>
    );
  }
  return (
    <span data-suppressed="false">
      <span className="font-semibold tabular-nums">
        {formatRateStringAsPercent(rate.value)}
      </span>
      <span className="block font-mono text-[11px] text-secondary-foreground">
        {rate.numerator} / {rate.denominator}
      </span>
      <span className="block text-[11px] text-secondary-foreground">
        Sample size {rate.sample_size}
      </span>
    </span>
  );
}

/**
 * A row's own warnings, in the row.
 *
 * Kept per row rather than hoisted to the section: a low sample on one
 * strategy family says nothing about another, and a warning shown away
 * from the row that produced it is a misattribution. The short label
 * carries the full sentence as its `title` and as screen-reader text,
 * so the abbreviation never has to stand alone.
 */
function WarningCell({ warnings }: { warnings: readonly string[] }) {
  if (warnings.length === 0) {
    return <span className="text-secondary-foreground">—</span>;
  }
  return (
    <ul className="space-y-1">
      {warnings.map((warning) => (
        <li
          key={warning}
          className="text-warning"
          data-warning={warning}
        >
          <abbr title={performanceWarningCopy(warning)} className="no-underline">
            {performanceWarningLabel(warning)}
          </abbr>
          <span className="vs-sr-only">
            {". "}
            {performanceWarningCopy(warning)}
          </span>
        </li>
      ))}
    </ul>
  );
}

export function HistoricalBreakdownTable({
  response,
  dimensionLabel,
  selectedKey,
  rowHref,
}: {
  response: HistoricalAnalyticsResponse;
  dimensionLabel: string;
  selectedKey?: string;
  rowHref: (key: string) => string;
}) {
  // Signal Coverage is a property of a candidate population. On a
  // dimension whose candidate denominator mixes asset families the
  // engine publishes none, and the column is absent rather than empty.
  const hasCoverage = response.breakdowns.some(
    (row) => row.metrics.signal_coverage !== undefined,
  );
  return (
    <div
      className="vs-records-scroll vs-records-scroll--contained"
      tabIndex={0}
      role="region"
      aria-label={`Historical breakdown by ${dimensionLabel}`}
    >
      <table className="vs-records" data-testid="historical-breakdown">
        <caption className="vs-sr-only">
          Historical simulated evidence for {response.population} by{" "}
          {dimensionLabel}, over {response.window.start} to{" "}
          {response.window.end}.
        </caption>
        <thead>
          <tr>
            <th scope="col">{dimensionLabel}</th>
            {hasCoverage && <th scope="col">Signal Coverage</th>}
            <th scope="col">TP-vs-SL</th>
            <th scope="col">Resolution Rate</th>
            <th scope="col">Expired</th>
            <th scope="col">Ambiguous</th>
            <th scope="col">Insufficient data</th>
            <th scope="col">Notes</th>
          </tr>
        </thead>
        <tbody>
          {response.breakdowns.map((row) => (
            <tr
              key={row.key}
              data-selected={row.key === selectedKey}
              aria-current={row.key === selectedKey ? "true" : undefined}
              className={row.key === selectedKey ? "bg-primary/5" : undefined}
            >
              {/* The label reads as words; the published key stays on
                  the element and in its tooltip, so the evidence's own
                  vocabulary is never lost. */}
              <th
                scope="row"
                className="font-semibold"
                data-label={dimensionLabel}
                data-key={row.key}
                title={row.key}
              >
                <a href={rowHref(row.key)} aria-label={`View ${breakdownKeyLabel(response.dimension, row.key)} published slice`} aria-current={row.key === selectedKey ? "true" : undefined} className="underline decoration-primary/40 underline-offset-4 hover:decoration-primary focus-visible:rounded focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring">
                  {breakdownKeyLabel(response.dimension, row.key)}
                </a>
              </th>
              {hasCoverage && (
                <td data-label="Signal Coverage">
                  <RateCell rate={row.metrics.signal_coverage} />
                </td>
              )}
              <td data-label="TP-vs-SL">
                <RateCell rate={row.metrics.tp_vs_sl} />
              </td>
              <td data-label="Resolution Rate">
                <RateCell rate={row.metrics.resolution_rate} />
              </td>
              <td className="tabular-nums" data-label="Expired">
                {row.target_counts?.expired ?? "—"}
              </td>
              <td className="tabular-nums" data-label="Ambiguous">
                {row.target_counts?.ambiguous ?? "—"}
              </td>
              <td className="tabular-nums" data-label="Insufficient data">
                {row.target_counts?.insufficient_data ?? "—"}
              </td>
              <td data-label="Notes">
                <WarningCell warnings={row.warnings} />
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export function ForwardBreakdownTable({
  response,
}: {
  response: ForwardAnalyticsResponse;
}) {
  const hasCoverage = response.breakdowns.some(
    (row) =>
      row.metrics.signal_coverage !== undefined &&
      row.metrics.signal_coverage !== null,
  );
  return (
    <div
      className="vs-records-scroll vs-records-scroll--contained"
      tabIndex={0}
      role="region"
      aria-label={`Forward breakdown by ${response.breakdown_by ?? "slice"}`}
    >
      <table className="vs-records" data-testid="forward-breakdown">
        <caption className="vs-sr-only">
          Forward observed evidence for {response.population.family}{" "}
          {response.population.target_label} by {response.breakdown_by}, as of{" "}
          {response.window.reference_time}.
        </caption>
        <thead>
          <tr>
            <th scope="col">{response.breakdown_by}</th>
            <th scope="col">Candidates</th>
            <th scope="col">Tracked</th>
            {hasCoverage && <th scope="col">Signal Coverage</th>}
            <th scope="col">TP-vs-SL</th>
            <th scope="col">Resolution Rate</th>
            <th scope="col">Pending (open)</th>
          </tr>
        </thead>
        <tbody>
          {response.breakdowns.map((row) => (
            <tr key={row.key}>
              <th
                scope="row"
                className="font-semibold"
                data-label={response.breakdown_by ?? "Slice"}
                data-key={row.key}
                title={row.key}
              >
                {breakdownKeyLabel(response.breakdown_by, row.key)}
              </th>
              <td className="tabular-nums" data-label="Candidates">
                {row.candidate_count}
              </td>
              <td className="tabular-nums" data-label="Tracked">
                {row.tracked_count}
              </td>
              {hasCoverage && (
                <td data-label="Signal Coverage">
                  <RateCell rate={row.metrics.signal_coverage} />
                </td>
              )}
              <td data-label="TP-vs-SL">
                <RateCell rate={row.metrics.tp_vs_sl} />
              </td>
              <td data-label="Resolution Rate">
                <RateCell rate={row.metrics.resolution_rate} />
              </td>
              <td className="tabular-nums" data-label="Pending (open)">
                {row.context_counts.open}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
