import { cn } from "../../lib/utils";

/**
 * One label/value pair. Previously re-declared inside `SignalAiResultView`
 * and re-typed as raw markup in the scanner and analysis cards; consolidated
 * so a value renders identically everywhere.
 */
export function Stat({
  label,
  value,
}: {
  label: string;
  value: React.ReactNode;
}) {
  return (
    <div className="flex min-w-0 flex-col gap-0.5">
      <span className="text-xs font-semibold uppercase tracking-wider text-secondary-foreground">
        {label}
      </span>
      <span className="break-words font-medium tabular-nums text-foreground">
        {value}
      </span>
    </div>
  );
}

/**
 * A label/value row for information that supports a decision without being
 * the decision -- entry source, timestamps, expiry. Visually quieter than
 * `Stat`, and much quieter than a primary metric (D141 §17).
 */
export function DefinitionRow({
  label,
  value,
}: {
  label: string;
  value: React.ReactNode;
}) {
  return (
    <div className="flex items-baseline justify-between gap-4 border-b border-border/50 py-2 text-sm last:border-b-0">
      <span className="shrink-0 text-secondary-foreground">{label}</span>
      <span className="min-w-0 break-words text-right font-mono text-xs text-foreground">
        {value}
      </span>
    </div>
  );
}

const METRIC_ROLES = {
  entry: "text-foreground",
  stop: "text-negative",
  target: "text-positive",
} as const;

/**
 * A primary trading value: prominent, tabular, and never invented. An
 * absent value renders the em dash and drops its semantic colour, so a
 * missing target can never read as a price.
 */
export function Metric({
  label,
  value,
  role,
  note,
  testId,
}: {
  label: string;
  value: string;
  role?: "entry" | "stop" | "target";
  note?: string;
  testId?: string;
}) {
  const empty = value === "—";
  return (
    <div
      className="rounded-lg border border-border bg-background/40 p-3"
      data-role={role}
      data-empty={empty}
    >
      <span className="block text-xs font-semibold uppercase tracking-wider text-secondary-foreground">
        {label}
      </span>
      <span
        className={cn(
          "mt-1 block text-lg font-bold tabular-nums",
          // Muted is reserved for an ABSENT value. A present metric with no
          // directional meaning of its own (Risk/Reward) is still a real
          // number and must not read as missing.
          empty
            ? "text-muted-foreground"
            : role
              ? METRIC_ROLES[role]
              : "text-foreground",
        )}
        data-testid={testId}
      >
        {value}
      </span>
      {note && (
        <span className="mt-1 block text-xs text-secondary-foreground">
          {note}
        </span>
      )}
    </div>
  );
}
