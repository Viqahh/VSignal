/**
 * A12C selectors.
 *
 * A plain `GET` form over real radio inputs, submitted to this page's own
 * URL. That is not a stylistic choice:
 *
 * - The page is a server component because the browser must never
 *   address the engine's analytics endpoints (see
 *   `lib/server/performanceEvidence.ts`). A selector therefore has to
 *   produce a *server* render, which a `GET` form does natively.
 * - Radio groups inside a labelled `<fieldset>` are keyboard operable,
 *   announced as a group with their legend, and work with no JavaScript
 *   at all -- the design asked for labelled radio groups rather than
 *   unlabelled toggles.
 *
 * Only genuinely supported selections are offered. The forward
 * endpoint's narrowing filters (instrument, timeframe, strategy family)
 * fail closed with `403` for disclosure safety, so they are absent
 * rather than present and broken.
 */

import { Button } from "../ui/Button";
import { Select } from "../ui/Select";
import {
  EVIDENCE_CLASSES,
  HISTORICAL_DIMENSIONS,
  PERFORMANCE_TARGETS,
  type EvidenceClassId,
  type HistoricalDimensionId,
  type PerformanceTargetId,
} from "../../lib/contracts/performance";

const EVIDENCE_LABELS: Record<EvidenceClassId, string> = {
  historical: "Historical (2022–2024, simulated)",
  forward: "Forward observed (live)",
};

function RadioGroup({
  name,
  legend,
  hint,
  options,
  selected,
}: {
  name: string;
  legend: string;
  hint?: string;
  options: ReadonlyArray<{ value: string; label: string }>;
  selected: string;
}) {
  const hintId = hint ? `${name}-hint` : undefined;
  return (
    <fieldset className="min-w-0" aria-describedby={hintId}>
      <legend className="mb-2 text-xs font-semibold uppercase tracking-wider text-secondary-foreground">
        {legend}
      </legend>
      {hint && (
        <p id={hintId} className="mb-2 text-xs text-secondary-foreground">
          {hint}
        </p>
      )}
      <div className="flex flex-wrap gap-2">
        {options.map((option) => {
          const id = `${name}-${option.value}`;
          const active = option.value === selected;
          return (
            <label
              key={option.value}
              htmlFor={id}
              data-active={active}
              className={
                active
                  ? "flex cursor-pointer items-center gap-2 rounded-md border border-primary/30 bg-primary/10 px-3 py-2 text-sm font-medium text-primary focus-within:ring-2 focus-within:ring-ring"
                  : "flex cursor-pointer items-center gap-2 rounded-md border border-border bg-background/40 px-3 py-2 text-sm font-medium text-secondary-foreground hover:text-foreground focus-within:ring-2 focus-within:ring-ring"
              }
            >
              <input
                id={id}
                type="radio"
                name={name}
                value={option.value}
                defaultChecked={active}
                className="h-4 w-4 accent-[var(--color-primary)]"
              />
              {option.label}
            </label>
          );
        })}
      </div>
    </fieldset>
  );
}

export function PerformanceControls({
  evidence,
  target,
  dimension,
  rowOptions,
  row,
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
}) {
  return (
    <form
      method="get"
      action="/performance"
      className="rounded-xl border border-border bg-card p-5 shadow-sm shadow-black/20"
      aria-label="Evidence selection"
    >
      <div className="flex flex-col gap-5">
        <RadioGroup
          name="evidence"
          legend="Evidence class"
          hint="One population at a time. Historical and forward evidence are never combined into a single figure."
          selected={evidence}
          options={EVIDENCE_CLASSES.map((value) => ({
            value,
            label: EVIDENCE_LABELS[value],
          }))}
        />
        <RadioGroup
          name="target"
          legend="Target population"
          hint="Crypto plans carry three targets and cross-asset plans carry one. Each is reported separately and never averaged together."
          selected={target}
          options={PERFORMANCE_TARGETS.map((item) => ({
            value: item.id,
            label: item.label,
          }))}
        />
        {/*
          The breakdown dimension is a historical control only. The
          forward population is below the disclosure floor on every
          dimension today, so a forward breakdown selector would offer
          choices the backend must refuse.
        */}
        {evidence === "historical" && (
          <RadioGroup
            name="dimension"
            legend="Historical breakdown"
            hint="Selects one already-published slice of the sealed report. Slices are not intersected."
            selected={dimension}
            options={HISTORICAL_DIMENSIONS.map((item) => ({
              value: item.id,
              label: item.label,
            }))}
          />
        )}
        {rowOptions && rowOptions.length > 1 && (
          <Select
            id="performance-row"
            name="row"
            label="Detailed slice"
            options={rowOptions}
            defaultValue={row}
          />
        )}
        <div>
          <Button
            type="submit"
            className="h-11 w-full sm:w-auto"
            data-testid="performance-apply"
          >
            Update view
          </Button>
        </div>
      </div>
    </form>
  );
}
