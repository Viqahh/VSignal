import type { Gate } from "./types";

export const focusRing = "focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring";
/** 44px minimum target, per the mobile touch rule. */
export const control = `min-h-11 rounded-md px-4 text-sm ${focusRing} disabled:opacity-50`;

export function Card({ title, aside, children, id }: {
  title: string; aside?: React.ReactNode; children: React.ReactNode; id?: string;
}) {
  const heading = `${id ?? title.replace(/\W+/g, "-").toLowerCase()}-heading`;
  return <section className="rounded-lg border border-border bg-card p-4"
    aria-labelledby={heading}>
    <div className="flex flex-wrap items-center justify-between gap-2">
      <h2 id={heading} className="font-semibold">{title}</h2>
      {aside}
    </div>
    <div className="mt-3">{children}</div>
  </section>;
}

export function Tile({ label, value, note, tone }: {
  label: string; value: React.ReactNode; note?: string;
  tone?: "positive" | "negative" | "warning";
}) {
  const colour = tone === "positive" ? "text-positive"
    : tone === "negative" ? "text-negative"
    : tone === "warning" ? "text-warning" : "text-foreground";
  return <div className="rounded-lg border border-border bg-card p-4">
    <p className="text-xs font-semibold uppercase tracking-wider text-secondary-foreground">
      {label}
    </p>
    <p className={`mt-1 break-words text-xl font-semibold tabular-nums ${colour}`}>{value}</p>
    {note && <p className="mt-1 text-xs text-muted-foreground">{note}</p>}
  </div>;
}

const BADGE: Record<string, string> = {
  good: "border-emerald-500 bg-emerald-500/10 text-emerald-200",
  bad: "border-red-500 bg-red-500/10 text-red-200",
  warn: "border-amber-500 bg-amber-500/10 text-amber-200",
  flat: "border-border bg-muted text-foreground",
};

export function Badge({ kind = "flat", children }: {
  kind?: keyof typeof BADGE; children: React.ReactNode;
}) {
  return <span className={`inline-flex items-center rounded-md border px-2 py-1 text-xs
    font-semibold ${BADGE[kind]}`}>{children}</span>;
}

export function GateList({ gates }: { gates: Gate[] }) {
  return <ul className="divide-y divide-border text-sm">
    {gates.map((gate) => <li key={gate.name} className="flex gap-3 py-2">
      <span aria-hidden="true" className={`mt-0.5 size-2 shrink-0 rounded-full ${
        gate.state === "BLOCK" ? "bg-negative"
          : gate.state === "PASS" ? "bg-positive" : "bg-warning"}`} />
      <span className="min-w-0">
        <span className="font-medium">{gate.name}</span>
        <span className="sr-only">: {gate.state}</span>
        <span className="ml-2 text-xs uppercase tracking-wider text-muted-foreground">
          {gate.state}
        </span>
        <span className="block break-words text-muted-foreground">{gate.detail}</span>
      </span>
    </li>)}
  </ul>;
}

export function Empty({ children }: { children: React.ReactNode }) {
  return <p className="rounded-md border border-dashed border-border px-3 py-6 text-center
    text-sm text-muted-foreground">{children}</p>;
}
