/**
 * A12C metric presentation.
 *
 * Three rules hold here and are the reason this is one component rather
 * than markup repeated per section:
 *
 * 1. A withheld rate renders as words and counts, never as `0%`, never
 *    as a bar, and never with a semantic colour. "Insufficient
 *    evidence", "zero" and "pending" are three different states.
 * 2. A rate is never rendered without its denominator and sample size
 *    adjacent, so a ratio can never be read as a standalone claim.
 * 3. TP-vs-SL is only rendered by `TargetMetricGroup`, which also
 *    renders Resolution Rate and the sample size. The pairing cannot be
 *    broken by a later layout change because there is no component that
 *    renders TP-vs-SL alone.
 */

import { cn } from "../../lib/utils";
import { formatRateStringAsPercent } from "../../lib/format/percent";
import { suppressionCopy } from "../../lib/product/copy";
import type {
  ForwardMetrics,
  HistoricalMetrics,
  RatePayload,
} from "../../lib/contracts/performance";

const EVIDENCE_TEXT = {
  HISTORICAL_SIMULATED: "Historical · simulated",
  FORWARD_OBSERVED: "Forward · observed",
} as const;

/**
 * The evidence class, written out. The badge styling is a second cue
 * only -- the class name is always present as text, so the distinction
 * survives monochrome rendering and a screen reader.
 */
export function EvidenceBadge({
  evidenceClass,
}: {
  evidenceClass: keyof typeof EVIDENCE_TEXT;
}) {
  return (
    <span
      className={cn(
        "inline-flex items-center gap-2 rounded-full border px-3 py-1 text-xs font-semibold uppercase tracking-wider",
        evidenceClass === "FORWARD_OBSERVED"
          ? "border-primary/30 bg-primary/10 text-primary"
          : "border-border bg-secondary text-secondary-foreground",
      )}
      data-evidence-class={evidenceClass}
    >
      {EVIDENCE_TEXT[evidenceClass]}
    </span>
  );
}

/**
 * One metric card.
 *
 * `rate` may be `undefined`, which is a real published state and not a
 * missing value to be filled: a dimension with no candidate denominator
 * of its own carries no Signal Coverage at all. The card then says so.
 */
export function RateCard({
  label,
  rate,
  absentNote,
  testId,
}: {
  label: string;
  rate: RatePayload | null | undefined;
  absentNote?: string;
  testId?: string;
}) {
  const suppressed = rate?.suppressed ?? false;
  return (
    <div
      className="flex min-w-0 flex-col gap-1 rounded-lg border border-border bg-background/40 p-4"
      data-testid={testId}
      data-metric={label}
      data-suppressed={rate ? suppressed : undefined}
    >
      <span className="text-xs font-semibold uppercase tracking-wider text-secondary-foreground">
        {label}
      </span>
      {!rate ? (
        <>
          <span className="text-lg font-bold text-secondary-foreground">—</span>
          <span className="text-xs leading-relaxed text-secondary-foreground">
            {absentNote ?? "Not published for this slice."}
          </span>
        </>
      ) : suppressed ? (
        <>
          {/*
            No value, no bar, no colour. The counts stay truthful and the
            reason is named, so the reader can see how far the evidence
            is from the display minimum instead of reading a number that
            the backend deliberately did not compute.
          */}
          <span className="text-sm font-semibold leading-snug text-warning">
            {suppressionCopy(rate.suppression_reason)}
          </span>
          <span className="font-mono text-xs text-secondary-foreground">
            {rate.min_required === null
              ? `${rate.numerator} of ${rate.denominator}`
              : `${rate.denominator} of ${rate.min_required} needed`}
          </span>
        </>
      ) : (
        <>
          <span className="text-2xl font-bold tabular-nums text-foreground">
            {formatRateStringAsPercent(rate.value)}
          </span>
          <span className="font-mono text-xs text-secondary-foreground">
            {rate.numerator} / {rate.denominator}
          </span>
        </>
      )}
      {rate && (
        <span className="text-xs text-secondary-foreground">
          Sample size {rate.sample_size}
        </span>
      )}
    </div>
  );
}

/**
 * The target-outcome metric group.
 *
 * TP-vs-SL never appears without Resolution Rate and the sample size, so
 * a ratio of targets to stops cannot be read without the share of
 * outcomes that actually resolved.
 */
export function TargetMetricGroup({
  metrics,
  coverage,
  coverageAbsentNote,
}: {
  metrics: HistoricalMetrics | ForwardMetrics;
  coverage?: RatePayload | null;
  coverageAbsentNote?: string;
}) {
  return (
    <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-5">
      <RateCard
        label="Signal Coverage"
        rate={coverage}
        absentNote={coverageAbsentNote}
        testId="metric-signal-coverage"
      />
      <RateCard
        label="TP-vs-SL"
        rate={metrics.tp_vs_sl}
        testId="metric-tp-vs-sl"
      />
      <RateCard
        label="Resolution Rate"
        rate={metrics.resolution_rate}
        testId="metric-resolution-rate"
      />
      <RateCard
        label="Expired Rate"
        rate={metrics.expired_rate}
        testId="metric-expired-rate"
      />
      <RateCard
        label="Ambiguous Rate"
        rate={metrics.ambiguous_rate}
        testId="metric-ambiguous-rate"
      />
    </div>
  );
}

/**
 * Outcome context: the counts behind the rates, including the ones that
 * are deliberately in no rate's denominator.
 *
 * `OPEN` and `INSUFFICIENT_DATA` are neither resolved nor settled, so
 * they appear here as counts and never as a percentage of anything.
 */
export function OutcomeContext({
  counts,
  labels,
}: {
  counts: Record<string, number>;
  labels: ReadonlyArray<readonly [string, string]>;
}) {
  return (
    <dl className="vs-grid" data-testid="outcome-context">
      {labels.map(([key, label]) => (
        <div key={key} className="flex min-w-0 flex-col gap-0.5">
          <dt className="text-xs font-semibold uppercase tracking-wider text-secondary-foreground">
            {label}
          </dt>
          <dd className="font-medium tabular-nums text-foreground">
            {counts[key] ?? "—"}
          </dd>
        </div>
      ))}
    </dl>
  );
}

/** A provenance / policy-version list. Values are shown verbatim. */
export function ProvenanceList({
  entries,
}: {
  entries: ReadonlyArray<readonly [string, string]>;
}) {
  return (
    <dl className="mt-2">
      {entries.map(([label, value]) => (
        <div
          key={label}
          className="flex items-baseline justify-between gap-4 border-b border-border/50 py-2 text-sm last:border-b-0"
        >
          <dt className="shrink-0 text-secondary-foreground">{label}</dt>
          <dd className="min-w-0 break-all text-right font-mono text-xs text-foreground">
            {value}
          </dd>
        </div>
      ))}
    </dl>
  );
}
