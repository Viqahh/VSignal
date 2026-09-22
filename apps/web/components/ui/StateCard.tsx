import { Skeleton } from "./Skeleton";

type Tone = "default" | "warning" | "danger";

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
      className="vs-state"
      data-tone={tone}
      data-testid={testId}
      role={tone === "danger" ? "alert" : "status"}
      aria-live="polite"
    >
      {title && <h2 className="vs-state__title">{title}</h2>}
      <p className="vs-state__body">{body}</p>
      {actions && <div className="vs-state__actions">{actions}</div>}
    </section>
  );
}

/** The single loading placeholder, so every page waits the same way. */
export function LoadingCard({ testId }: { testId?: string }) {
  return (
    <section
      className="vs-state"
      aria-busy="true"
      aria-live="polite"
      data-testid={testId}
    >
      <span className="vs-sr-only">Memuat…</span>
      <Skeleton height={18} width="40%" />
      <div style={{ height: 12 }} />
      <Skeleton height={72} />
    </section>
  );
}
