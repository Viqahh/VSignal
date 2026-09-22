/**
 * The one page-header shape. Every page gets a concise title, an optional
 * single supporting line, and an optional primary control -- so pages stop
 * hand-rolling `<h1 style={{ marginBottom: n }}>` with a different `n` each
 * time, and stop opening with a paragraph-length explanation (D141 §12).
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
    <div className="vs-page-header">
      <div>
        <h1 className="vs-page-header__title">{title}</h1>
        {lead && <p className="vs-page-header__lead">{lead}</p>}
      </div>
      {action}
    </div>
  );
}
