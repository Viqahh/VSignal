/**
 * The one page-header shape. Every page gets a concise title, an optional
 * single supporting line, and an optional primary control -- so pages stop
 * hand-rolling `<h1 style={{ marginBottom: n }}>` with a different `n` each
 * time, and stop opening with a paragraph-length explanation (D141 §12).
 *
 * D163G restyles it to the Figma header rhythm without changing the shape.
 */
export function PageHeader({
  title,
  lead,
  action,
}: {
  title: string;
  lead?: string;
  action?: React.ReactNode;
}) {
  return (
    <div className="mb-6 flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
      <div className="min-w-0">
        <h1 className="text-2xl font-bold tracking-tight text-foreground">
          {title}
        </h1>
        {lead && (
          <p className="mt-1 max-w-2xl text-sm text-secondary-foreground">
            {lead}
          </p>
        )}
      </div>
      {action && <div className="shrink-0">{action}</div>}
    </div>
  );
}
