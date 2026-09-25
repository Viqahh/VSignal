import { cn } from "../../lib/utils";
import { Skeleton } from "./Skeleton";

type Tone = "default" | "warning" | "danger";

const TONES: Record<Tone, string> = {
  default: "border-border bg-card",
  warning: "border-warning/30 bg-warning-muted/20",
  danger: "border-negative/30 bg-negative-muted/20",
};

const TITLE_TONES: Record<Tone, string> = {
  default: "text-foreground",
  warning: "text-warning",
  danger: "text-negative",
};

/**
 * Idle / empty / error / unavailable, in one shape.
 *
 * `tone` is deliberately separate from the state itself: an unavailable
 * provider or a `NO_TRADE` result is a real, valid outcome and is not
 * styled as an application failure (D141 §23). Only an actual error passes
 * `tone="danger"`, which is also the only tone announced as an alert.
 */
export function StateCard({
  title,
  body,
  tone = "default",
  actions,
  testId,
}: {
  title?: string;
  body: React.ReactNode;
  tone?: Tone;
  actions?: React.ReactNode;
  testId?: string;
}) {
  return (
    <section
      className={cn("rounded-xl border p-5 shadow-sm shadow-black/20", TONES[tone])}
      data-tone={tone}
      data-testid={testId}
      role={tone === "danger" ? "alert" : "status"}
      aria-live="polite"
    >
      {title && (
        <h2 className={cn("mb-1 font-semibold tracking-tight", TITLE_TONES[tone])}>
          {title}
        </h2>
      )}
      <p className="whitespace-pre-line text-sm leading-relaxed text-secondary-foreground">
        {body}
      </p>
      {actions && <div className="mt-4 flex flex-wrap gap-2">{actions}</div>}
    </section>
  );
}

/** The single loading placeholder, so every page waits the same way. */
export function LoadingCard({ testId }: { testId?: string }) {
  return (
    <section
      className="rounded-xl border border-border bg-card p-5 shadow-sm shadow-black/20"
      aria-busy="true"
      aria-live="polite"
      data-testid={testId}
    >
      <span className="vs-sr-only">Loading…</span>
      <Skeleton height={18} width="40%" />
      <div style={{ height: 12 }} />
      <Skeleton height={72} />
    </section>
  );
}
