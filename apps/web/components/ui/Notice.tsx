export function Notice({
  children,
  tone = "default",
}: {
  children: React.ReactNode;
  tone?: "default" | "warning" | "danger";
}) {
  const toneClass = tone === "warning" ? " vs-notice--warning" : tone === "danger" ? " vs-notice--danger" : "";
  return (
    <div className={`vs-notice${toneClass}`} role={tone === "danger" ? "alert" : "status"}>
      {children}
    </div>
  );
}
