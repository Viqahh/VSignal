/**
 * A12C: the outcome distribution, as counts and published rates only.
 *
 * **Why there is no donut, pie or share column.** A chart of outcome
 * states encodes each state's share of the total, and a share is a rate:
 * computing it here would publish a percentage the engine never
 * computed, over a population it may be refusing to describe at all. The
 * A12A discipline is explicit that no code path may compute a
 * displayable percentage the response withheld, and that a rate over a
 * small population is exactly the misleading figure the display
 * threshold exists to prevent. A visual proportion is that same figure
 * drawn rather than written.
 *
 * So this panel shows **the published counts**, and beside the two
 * states the engine publishes a rate for -- Expired and Ambiguous, both
 * over settled -- **that rate, with its own suppression honoured**.
 * Every number here came from the response.
 *
 * `OPEN` and `INSUFFICIENT_DATA` are in no rate's denominator, which the
 * panel says rather than leaving the reader to infer from a missing
 * percentage.
 */

import { formatRateStringAsPercent } from "../../lib/format/percent";
import { suppressionCopy } from "../../lib/product/copy";
import type { RatePayload } from "../../lib/contracts/performance";

export interface OutcomeRow {
  key: string;
  label: string;
  count: number | null;
  /** Published by the engine for this state, or absent. */
  rate?: RatePayload | null;
  /** Shown instead of a rate when the state is in no denominator. */
  note?: string;
  testId?: string;
}

function RateValue({ rate }: { rate: RatePayload }) {
  if (rate.suppressed) {
    return (
      <span className="text-xs text-warning" data-suppressed="true">
        {suppressionCopy(rate.suppression_reason)}
        <span className="ml-1 font-mono text-[11px] text-secondary-foreground">
          ({rate.numerator} / {rate.denominator})
        </span>
        <span className="ml-1 text-[11px] text-secondary-foreground">Sample size {rate.sample_size}</span>
      </span>
    );
  }
  return (
    <span data-suppressed="false">
      <span className="font-semibold tabular-nums">
        {formatRateStringAsPercent(rate.value)}
      </span>
      <span className="ml-1 font-mono text-[11px] text-secondary-foreground">
        {rate.numerator} / {rate.denominator}
      </span>
      <span className="ml-1 text-[11px] text-secondary-foreground">Sample size {rate.sample_size}</span>
    </span>
  );
}

export function OutcomeDistribution({
  rows,
  caption,
  footnote,
}: {
  rows: readonly OutcomeRow[];
  caption: string;
  footnote: string;
}) {
  return (
    <div>
      {/* Focusable and named: a scrollable region a keyboard user
          cannot reach is a region they cannot read past its edge. */}
      <div
        className="vs-records-scroll vs-records-scroll--contained"
        tabIndex={0}
        role="region"
        aria-label={caption}
      >
        <table className="vs-records" data-testid="outcome-distribution">
          <caption className="vs-sr-only">{caption}</caption>
          <thead>
            <tr>
              <th scope="col">Outcome</th>
              <th scope="col">Count</th>
              <th scope="col">Published rate</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((row) => (
              <tr key={row.key} data-outcome={row.key}>
                <th
                  scope="row"
                  className="whitespace-nowrap font-semibold"
                  data-label="Outcome"
                >
                  {row.label}
                </th>
                <td className="tabular-nums" data-label="Count">
                  {row.count ?? "—"}
                </td>
                <td data-label="Published rate" data-testid={row.testId}>
                  {row.rate ? (
                    <RateValue rate={row.rate} />
                  ) : (
                    <span className="text-xs text-secondary-foreground">
                      {row.note ?? "No published rate."}
                    </span>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="mt-3 text-xs leading-relaxed text-secondary-foreground">
        {footnote}
      </p>
    </div>
  );
}
