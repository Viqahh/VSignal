/**
 * A12C selectors: a segmented evidence switch and a compact filter bar.
 *
 * Still a plain `GET` form over real inputs, submitted to this page's own
 * URL. That is not cosmetic: the page is a server component because the
 * browser must never address the engine's analytics endpoints (see
 * `lib/server/performanceEvidence.ts`), so a selector has to produce a
 * *server* render, which a `GET` form does natively, with no JavaScript
 * and no client fetch.
 *
 * The evidence switch is a radio group **styled** as segmented tabs
 * rather than actual tabs: the two populations are a single mutually
 * exclusive choice that is submitted, and a radio says exactly that to
 * an assistive technology, while `role="tab"` would promise in-page
 * panel switching that does not happen here.
 *
 * **Every control offered is one the backend can actually answer.**
 * There is deliberately no market, timeframe, trading-style or strategy
 * filter: the forward endpoint fails those closed with `403` for
 * disclosure safety, so a bar carrying them would be a row of controls
 * that cannot work. What remains -- evidence class, target population,
 * historical breakdown dimension and published row -- is the complete
 * set that does.
 */

import { Button } from "../ui/Button";
import {
  EVIDENCE_CLASSES,
  HISTORICAL_DIMENSIONS,
  PERFORMANCE_TARGETS,
  type EvidenceClassId,
  type HistoricalDimensionId,
  type PerformanceTargetId,
} from "../../lib/contracts/performance";

const EVIDENCE_LABELS: Record<EvidenceClassId, string> = {
  historical: "Historical · Simulated",
  forward: "Forward · Observed",
};

/** One labelled `<select>` in the filter bar. */
function Field({
  id,
  name,
  label,
  value,
  options,
}: {
  id: string;
  name: string;
  label: string;
  value: string;
  options: ReadonlyArray<{ value: string; label: string }>;
}) {
  return (
    <div className="flex min-w-0 flex-col gap-1.5">
      <label
        htmlFor={id}
        className="text-[11px] font-semibold uppercase tracking-wider text-secondary-foreground"
      >
        {label}
      </label>
      <select
        id={id}
        name={name}
        defaultValue={value}
        className="h-10 min-w-0 rounded-md border border-border bg-background/60 px-3 text-sm text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
      >
        {options.map((option) => (
          <option key={option.value} value={option.value}>
            {option.label}
          </option>
        ))}
      </select>
    </div>
  );
}

export function PerformanceControls({
  evidence,
  target,
  dimension,
  rowOptions,
  row,
  showcase,
}: {
  evidence: EvidenceClassId;
  target: PerformanceTargetId;
  dimension: HistoricalDimensionId;
  /**
   * The published rows of the current historical dimension, taken from
   * the response itself -- so the reader can only ever select a slice
   * the sealed report actually publishes. Absent for forward evidence,
   * which reports one population.
   */
  rowOptions?: { value: string; label: string }[];
  row?: string;
  /**
   * A12F preview: the controls work, and change the interface only.
   *
   * A12E showed them inert, on the reasoning that a live-looking
   * control would imply the absent values had been queried. The
   * honest version of that concern is not a dead control -- it is
   * saying what the control does. These submit, the URL carries the
   * selection, and the page re-renders in the chosen shape; no
   * evidence is fetched in either state, so operating them cannot
   * imply a query that the page is incapable of making.
   */
  showcase?: boolean;
}) {
  return (
    <form
      method="get"
      action="/performance"
      className="rounded-xl border border-border bg-card p-4 shadow-sm shadow-black/20"
      aria-label="Evidence selection"
    >
      <div className="flex flex-col gap-4 xl:flex-row xl:items-end xl:gap-6">
        <fieldset className="min-w-0 xl:w-[23rem] xl:shrink-0">
          <legend className="mb-1.5 text-[11px] font-semibold uppercase tracking-wider text-secondary-foreground">
            Evidence class
          </legend>
          {/*
            `flex w-full`, not `inline-flex`. An inline-flex row of two
            `whitespace-nowrap` segments has an intrinsic floor -- about
            334px here -- that no ancestor can shrink, so below roughly
            380px it pushed the whole document sideways. It cleared
            390px on macOS by a few pixels and failed on CI's wider
            Linux metrics, which is exactly the kind of margin that
            should not be load-bearing. Full width with flexible
            segments has no floor, and the labels wrap inside their own
            segment at the narrowest sizes instead of escaping.
          */}
          <div className="flex w-full rounded-lg border border-border bg-background/60 p-1">
            {EVIDENCE_CLASSES.map((value) => {
              const active = value === evidence;
              return (
                <label
                  key={value}
                  htmlFor={`evidence-${value}`}
                  data-active={active}
                  className={
                    active
                      ? "flex-1 cursor-pointer rounded-md bg-primary/15 px-3 py-1.5 text-center text-sm font-semibold text-primary ring-1 ring-primary/30 focus-within:ring-2 focus-within:ring-ring sm:whitespace-nowrap"
                      : "flex-1 cursor-pointer rounded-md px-3 py-1.5 text-center text-sm font-medium text-secondary-foreground hover:text-foreground focus-within:ring-2 focus-within:ring-ring sm:whitespace-nowrap"
                  }
                >
                  <input
                    id={`evidence-${value}`}
                    type="radio"
                    name="evidence"
                    value={value}
                    defaultChecked={active}
                    className="vs-sr-only"
                  />
                  {EVIDENCE_LABELS[value]}
                </label>
              );
            })}
          </div>
          <p className="mt-1.5 text-[11px] text-secondary-foreground">
            One population at a time; never combined.
          </p>
        </fieldset>

        <div className="grid min-w-0 flex-1 grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
          <Field
            id="performance-target"
            name="target"
            label="Market & Target"
            value={target}
            options={PERFORMANCE_TARGETS.map((item) => ({
              value: item.id,
              label: item.label,
            }))}
          />
          {/*
            Breakdown dimension and published row are historical-only
            controls. The forward population sits below the disclosure
            floor on every dimension today, so offering them there would
            offer choices the backend must refuse.
          */}
          {evidence === "historical" && (
            <Field
              id="performance-dimension"
              name="dimension"
              label="Group Results By"
              value={dimension}
              options={HISTORICAL_DIMENSIONS.map((item) => ({
                value: item.id,
                label: item.label,
              }))}
            />
          )}
          {evidence === "historical" && rowOptions && rowOptions.length > 1 && (
            <Field
              id="performance-row"
              name="row"
              label="View Details"
              value={row ?? rowOptions[0].value}
              options={rowOptions}
            />
          )}
        </div>

        <Button
          type="submit"
          className="h-10 w-full shrink-0 xl:w-auto"
          data-testid="performance-apply"
        >
          Update view
        </Button>
      </div>
      {/*
        Said plainly, because a row of controls looks like a filter
        stack: these select *one published slice at a time*. The report
        publishes each dimension separately and the forward endpoint
        refuses narrowing filters outright, so no combination of these
        controls intersects dimensions.
      */}
      <p className="mt-3 text-xs text-secondary-foreground">
        {showcase
          ? "These controls change the interface only. No evidence is loaded in this preview, so no selection queries anything — the page simply re-renders in the shape you chose."
          : null}
      </p>
      <p className="mt-1 text-xs text-secondary-foreground" hidden={showcase}>
        These select one published slice at a time — a breakdown dimension
        and a row within it. They are not combined into a
        multi-dimensional filter, and no market, timeframe or strategy
        filter is applied.
      </p>
      {evidence === "forward" && (
        <p className="mt-2 text-xs text-secondary-foreground">
          Forward instrument and timeframe breakdowns are unavailable under
          the current disclosure restrictions; only the target population
          can be selected.
        </p>
      )}
    </form>
  );
}
