import type { HistoricalAnalyticsResponse } from "../../lib/contracts/performance";
import { formatRateStringAsPercent } from "../../lib/format/percent";
import { breakdownKeyLabel, performanceWarningCopy, suppressionCopy } from "../../lib/product/copy";
import { Panel } from "./Panel";

export function HistoricalRateChart({
  response,
  dimension,
  dimensionLabel,
  selectedKey,
  rowHref,
}: {
  response: HistoricalAnalyticsResponse | null;
  dimension: string;
  dimensionLabel: string;
  selectedKey?: string;
  rowHref?: (key: string) => string;
}) {
  const rows = response?.breakdowns ?? [];
  const validYears = dimension !== "year" || rows.every((row) => /^\d{4}$/.test(row.key));

  return (
    <Panel
      title={`TP Hit Rate (TP-vs-SL) by ${dimensionLabel}`}
      subtitle="Published target outcomes only. Each row keeps its own denominator and Resolution Rate."
    >
      <figure data-testid="tp-hit-chart">
        <figcaption className="vs-sr-only">
          {response
            ? `Published TP-vs-SL by ${dimensionLabel} for ${response.population}, ${response.window.start} to ${response.window.end}. Bars position published rates only.`
            : `TP-vs-SL chart by ${dimensionLabel}. No evidence is loaded in this preview.`}
        </figcaption>
        {!response ? (
          <p className="vs-empty-note">No chart values are loaded in this preview.</p>
        ) : rows.length === 0 || !validYears ? (
          <p className="vs-empty-note">
            {dimension === "year"
              ? "Year comparison unavailable: no valid published year rows."
              : "No published rows are available for this comparison."}
          </p>
        ) : (
          <ol className="space-y-3">
            {rows.map((row) => {
              const rate = row.metrics.tp_vs_sl;
              const resolution = row.metrics.resolution_rate;
              const ratio = rate?.value === null || rate?.value === undefined ? NaN : Number(rate.value);
              const position =
                rate && !rate.suppressed && resolution &&
                Number.isFinite(ratio) && ratio >= 0 && ratio <= 1
                  ? `${ratio * 100}%`
                  : null;

              return (
                <li
                  key={row.key}
                  data-key={row.key}
                  data-selected={row.key === selectedKey}
                  className={`min-w-0 rounded-lg border p-3 ${row.key === selectedKey ? "border-primary/40 bg-primary/5" : "border-border bg-background/40"}`}
                >
                  <div className="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-1">
                    {rowHref ? (
                      <a href={rowHref(row.key)} aria-label={`View ${breakdownKeyLabel(dimension, row.key)} published slice`} className="min-w-0 break-all font-semibold text-foreground underline decoration-primary/40 underline-offset-4 hover:decoration-primary focus-visible:rounded focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring" aria-current={row.key === selectedKey ? "true" : undefined}>
                        {breakdownKeyLabel(dimension, row.key)}
                        {row.key === selectedKey && <span className="ml-2 text-xs text-primary">Selected</span>}
                      </a>
                    ) : (
                      <span className="min-w-0 break-all font-semibold text-foreground">{breakdownKeyLabel(dimension, row.key)}</span>
                    )}
                    <span className="font-semibold tabular-nums text-foreground">
                      {rate?.suppressed
                        ? suppressionCopy(rate.suppression_reason)
                        : rate?.value !== null && rate?.value !== undefined
                          ? formatRateStringAsPercent(rate.value)
                          : "Not published"}
                    </span>
                  </div>
                  {position !== null && (
                    rowHref ? (
                      <a href={rowHref(row.key)} aria-label={`Select ${breakdownKeyLabel(dimension, row.key)} chart bar`} className="mt-2 block rounded-full p-1 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring">
                        <span className="block h-2 overflow-hidden rounded-full bg-secondary" aria-hidden="true">
                          <span className="block h-full rounded-full bg-primary" data-testid="tp-hit-bar" style={{ width: position }} />
                        </span>
                      </a>
                    ) : (
                      <div className="mt-2 h-2 overflow-hidden rounded-full bg-secondary" aria-hidden="true">
                        <div className="h-full rounded-full bg-primary" data-testid="tp-hit-bar" style={{ width: position }} />
                      </div>
                    )
                  )}
                  <p className="mt-2 text-xs leading-relaxed text-secondary-foreground">
                    {rate ? `TP ${rate.numerator} / resolved ${rate.denominator} · Sample size ${rate.sample_size}` : "No TP-vs-SL denominator published"}
                    {" · Resolution Rate "}
                    {resolution
                      ? resolution.suppressed
                        ? suppressionCopy(resolution.suppression_reason)
                        : formatRateStringAsPercent(resolution.value)
                      : "not published"}
                    {resolution && ` (${resolution.numerator} / ${resolution.denominator})`}
                  </p>
                  {row.warnings.length > 0 && (
                    <ul className="mt-2 space-y-1 text-xs text-warning">
                      {row.warnings.map((warning) => (
                        <li key={warning}>{performanceWarningCopy(warning)}</li>
                      ))}
                    </ul>
                  )}
                </li>
              );
            })}
          </ol>
        )}
      </figure>
    </Panel>
  );
}
