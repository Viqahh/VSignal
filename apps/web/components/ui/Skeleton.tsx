export function Skeleton({ height = 16, width = "100%" }: { height?: number; width?: string | number }) {
  return <div className="vs-skeleton" style={{ height, width }} aria-hidden="true" />;
}
