/**
 * A12C layout primitives.
 *
 * One card shape and one two-column arrangement, so the page's sections
 * share a rhythm instead of each re-declaring padding and headings.
 * Both reuse the existing `vs-card` surface rather than introducing a
 * second card style.
 */

export function Panel({
  title,
  subtitle,
  action,
  children,
}: {
  title: string;
  subtitle?: string;
  action?: React.ReactNode;
  children: React.ReactNode;
}) {
  return (
    <section className="rounded-xl border border-border bg-card p-4 shadow-sm shadow-black/20 sm:p-5">
      <div className="mb-3 flex flex-wrap items-start justify-between gap-2">
        <div className="min-w-0">
          <h3 className="text-sm font-semibold tracking-tight text-foreground">
            {title}
          </h3>
          {subtitle && (
            <p className="mt-0.5 text-xs text-secondary-foreground">
              {subtitle}
            </p>
          )}
        </div>
        {action}
      </div>
      {children}
    </section>
  );
}

/**
 * Side by side from `lg` up, stacked below it.
 *
 * `min-w-0` on both columns is load-bearing: a grid item defaults to
 * `min-width: auto`, so a wide table inside one column would otherwise
 * refuse to shrink and push the other column out of the viewport.
 */
export function TwoColumn({
  left,
  right,
}: {
  left: React.ReactNode;
  right: React.ReactNode;
}) {
  return (
    <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
      <div className="min-w-0">{left}</div>
      <div className="min-w-0">{right}</div>
    </div>
  );
}
