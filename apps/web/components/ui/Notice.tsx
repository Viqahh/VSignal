import { cn } from "../../lib/utils";

const TONES = {
  default: "border-border bg-secondary/40 text-secondary-foreground",
  warning: "border-warning/30 bg-warning-muted/20 text-warning",
  danger: "border-negative/30 bg-negative-muted/20 text-negative",
} as const;

/** An inline, non-blocking remark attached to the content it qualifies. */
export function Notice({
  children,
  tone = "default",
}: {
  children: React.ReactNode;
  tone?: "default" | "warning" | "danger";
}) {
  return (
    <div
      className={cn(
        "rounded-lg border px-4 py-3 text-sm leading-relaxed",
        TONES[tone],
      )}
      role={tone === "danger" ? "alert" : "status"}
    >
      {children}
    </div>
  );
}
