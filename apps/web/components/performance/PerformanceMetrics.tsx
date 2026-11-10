/**
 * A12C metric presentation.
 *
 * Four rules hold here, and they are why this is one component rather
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
 * 4. **Nothing here computes a figure.** Every percentage shown is one
 *    the engine published; no share, ratio or total is derived from
 *    counts in the browser. That is why TP-vs-SL stays the published
 *    `tp_hit / resolved` percentage and is not re-expressed as a
 *    "2.3x TP vs SL" multiple: the multiple is a different statistic
 *    that A10's accepted contract does not define and the engine never
 *    published.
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
  HISTORICAL_SIMULATED: "Historical · Simulated",
  FORWARD_OBSERVED: "Forward · Observed",
} as const;

type EvidenceClass = keyof typeof EVIDENCE_TEXT;

/**
 * The evidence class, written out. The badge styling is a second cue
 * only -- the class name is always present as text, so the distinction
 * survives monochrome rendering and a screen reader.
 */
export function EvidenceBadge({
  evidenceClass,
}: {
  evidenceClass: EvidenceClass;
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

const CARD =
  "flex min-w-0 flex-col gap-2 rounded-xl border border-border bg-card p-5 shadow-sm shadow-black/20";

/**
 * One metric card.
 *
 * `rate` may be absent, which is a real published state and not a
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
      className={CARD}
      data-testid={testId}
      data-metric={label}
      data-suppressed={rate ? suppressed : undefined}
    >
      <span className="text-[11px] font-semibold uppercase tracking-wider text-secondary-foreground">
        {label}
      </span>
      {!rate ? (
        <>
          <span className="text-xl font-bold text-secondary-foreground">—</span>
          <span className="text-xs leading-relaxed text-secondary-foreground">
            {absentNote ?? "Not published for this slice."}
          </span>
        </>
      ) : suppressed ? (
        <>
          {/*
            No value, no bar, no colour. The counts stay truthful and
            the reason is named, so the reader can see how far the
            evidence is from the display minimum instead of reading a
            number the backend deliberately did not compute.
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
          <div className="flex flex-wrap items-baseline gap-x-2">
            <span className="text-3xl font-bold tabular-nums leading-none tracking-tight text-foreground">
              {formatRateStringAsPercent(rate.value)}
            </span>
            <span className="font-mono text-xs text-secondary-foreground">
              {rate.numerator} / {rate.denominator}
            </span>
          </div>
        </>
      )}
      {rate && (
        <span className="mt-auto pt-1 text-[11px] text-secondary-foreground">
          Sample size {rate.sample_size}
        </span>
      )}
    </div>
  );
}

/**
 * The fourth card: what this evidence *is*, beside what it says.
 *
 * Every line is read from the response. "Sealed" and "Live" describe the
 * evidence class, not a connection state -- this page polls nothing.
 */
export function EvidenceStatusCard({
  evidenceClass,
  population,
  detail,
}: {
  evidenceClass: EvidenceClass;
  population: string;
  detail: string;
}) {
  const forward = evidenceClass === "FORWARD_OBSERVED";
  return (
    <div className={CARD} data-testid="metric-evidence-status">
      <span className="text-[11px] font-semibold uppercase tracking-wider text-secondary-foreground">
        Evidence status
      </span>
      <span
        className={cn(
          "text-xl font-bold leading-tight",
          forward ? "text-primary" : "text-foreground",
        )}
      >
        {forward ? "Observed (forward)" : "Sealed (historical)"}
      </span>
      <span className="break-words font-mono text-xs text-secondary-foreground">
        {population}
      </span>
      <span className="mt-auto pt-1 text-[11px] leading-relaxed text-secondary-foreground">
        {detail}
      </span>
    </div>
  );
}

/**
 * The four headline cards.
 *
 * TP-vs-SL never appears without Resolution Rate and the sample size, so
 * a ratio of targets to stops cannot be read without the share of
 * outcomes that actually resolved. Expired and Ambiguous are published
 * rates too, but they describe the shape of the outcome set rather than
 * the headline, so they live beside their counts in `OutcomeDistribution`.
 */
export function TargetMetricGroup({
  metrics,
  coverage,
  coverageAbsentNote,
  evidenceClass,
  population,
  statusDetail,
}: {
  metrics: HistoricalMetrics | ForwardMetrics;
  coverage?: RatePayload | null;
  coverageAbsentNote?: string;
  evidenceClass: EvidenceClass;
  population: string;
  statusDetail: string;
}) {
  return (
    <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-4">
      <RateCard
        label="Signal Coverage"
        rate={coverage}
        absentNote={coverageAbsentNote}
        testId="metric-signal-coverage"
      />
      <RateCard
        label="TP Hit Rate (TP-vs-SL)"
        rate={metrics.tp_vs_sl}
        testId="metric-tp-vs-sl"
      />
      <RateCard
        label="Resolution Rate"
        rate={metrics.resolution_rate}
        testId="metric-resolution-rate"
      />
      <EvidenceStatusCard
        evidenceClass={evidenceClass}
        population={population}
        detail={statusDetail}
      />
    </div>
  );
}

/** A label/value pair in a compact definition grid. */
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
          <dt className="text-[11px] font-semibold uppercase tracking-wider text-secondary-foreground">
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

/**
 * A provenance / policy-version list. Values are shown verbatim.
 *
 * The value sits *under* its label rather than opposite it: a hash and
 * an ISO timestamp are long, and in a half-width column a facing layout
 * squeezed them into four-character ribbons. Stacked, each value gets
 * the full column and stays readable.
 */
export function ProvenanceList({
  entries,
}: {
  entries: ReadonlyArray<readonly [string, string]>;
}) {
  return (
    <dl className="grid grid-cols-1 gap-x-6 gap-y-2 sm:grid-cols-2">
      {entries.map(([label, value]) => (
        <div key={label} className="min-w-0 border-b border-border/50 pb-2">
          <dt className="text-[11px] uppercase tracking-wider text-secondary-foreground">
            {label}
          </dt>
          <dd className="mt-0.5 break-all font-mono text-[11px] leading-relaxed text-foreground">
            {value}
          </dd>
        </div>
      ))}
    </dl>
  );
}
