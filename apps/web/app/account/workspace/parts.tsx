"use client";

import { useEffect, useId, useRef, type ReactNode } from "react";
import { Badge, focusRing } from "../../gold/ui";

export const input = `min-h-11 w-full min-w-0 rounded-md border border-input-border bg-background px-3 text-sm text-foreground ${focusRing} disabled:opacity-60 aria-invalid:border-negative`;
const button = `inline-flex min-h-11 cursor-pointer items-center justify-center gap-2 rounded-md border px-4 text-sm font-semibold ${focusRing} disabled:cursor-not-allowed disabled:opacity-45`;
export const secondary = `${button} border-border bg-secondary text-foreground enabled:hover:border-secondary-foreground`;
export const gold = `${button} border-primary bg-primary text-primary-foreground enabled:hover:bg-ring`;
export const danger = `${button} border-negative/50 bg-negative/15 text-red-200 enabled:hover:bg-negative/30`;

export function Panel({ title, icon, aside, children, className = "" }: {
  title: string; icon?: ReactNode; aside?: ReactNode; children: ReactNode; className?: string;
}) {
  const id = useId();
  return (
    <section aria-labelledby={id} className={`min-w-0 rounded-xl border border-border bg-card p-4 sm:p-5 ${className}`}>
      <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
        <h2 id={id} className="flex items-center gap-2 text-base font-semibold">
          {icon && <span aria-hidden="true" className="flex text-primary">{icon}</span>}{title}
        </h2>
        {aside}
      </div>
      {children}
    </section>
  );
}

/** Native disclosure: keyboard, find-in-page and screen readers work without script. */
export function Disclosure({ title, icon, summary, problem, children }: {
  title: string; icon?: ReactNode; summary?: string; problem?: boolean; children: ReactNode;
}) {
  return (
    <details className="gm-details min-w-0 rounded-xl border border-border bg-card">
      <summary className={`flex min-h-14 cursor-pointer items-center gap-3 rounded-xl px-4 py-3 sm:px-5 ${focusRing}`}>
        {icon && <span aria-hidden="true" className="flex shrink-0 text-primary">{icon}</span>}
        <span className="flex min-w-0 flex-1 flex-col gap-0.5 sm:flex-row sm:flex-wrap sm:items-baseline sm:gap-x-4">
          <span className="text-base font-semibold">{title}</span>
          {summary && <span className="text-xs text-secondary-foreground">{summary}</span>}
        </span>
        {problem && <Badge kind="bad">Perlu diperbaiki</Badge>}
        <svg aria-hidden="true" viewBox="0 0 24 24" className="gm-chevron size-5 shrink-0 text-secondary-foreground"
          fill="none" stroke="currentColor" strokeWidth="2"><path d="m6 9 6 6 6-6" /></svg>
      </summary>
      <div className="border-t border-border p-4 sm:p-5">{children}</div>
    </details>
  );
}

export type Option<T extends string> = { value: T; label: string; disabled?: boolean };

/** Radio group drawn as one control. Native radios, so arrow keys work. */
export function Segmented<T extends string>({ label, value, options, onChange, note }: {
  label: string; value: T; options: Option<T>[]; onChange: (value: T) => void; note?: string;
}) {
  const name = useId();
  return (
    <fieldset className="min-w-0">
      <legend className="mb-1.5 text-sm text-secondary-foreground">{label}</legend>
      <div className="flex w-full max-w-md overflow-hidden rounded-md border border-input-border bg-background">
        {options.map((item) => (
          <label key={item.value} className={`relative flex min-h-11 flex-1 cursor-pointer items-center justify-center px-2 text-center text-sm
            has-checked:bg-primary has-checked:font-semibold has-checked:text-primary-foreground
            has-focus-visible:ring-2 has-focus-visible:ring-ring has-focus-visible:ring-inset
            ${item.disabled ? "cursor-not-allowed opacity-45" : ""}`}>
            <input type="radio" className="absolute inset-0 m-0 cursor-[inherit] opacity-0" name={name} value={item.value}
              checked={value === item.value} disabled={item.disabled} onChange={() => onChange(item.value)} />
            <span>{item.label}</span>
          </label>
        ))}
      </div>
      {note && <p className="mt-1.5 text-xs text-secondary-foreground">{note}</p>}
    </fieldset>
  );
}

export function Field({ label, hint, warn, error, children }: {
  label: string; hint?: ReactNode; warn?: string; error?: string; children: ReactNode;
}) {
  return (
    <div className="flex min-w-0 flex-col gap-1.5">
      <label className="flex min-w-0 flex-col gap-1.5 text-sm">
        <span className="text-secondary-foreground">{label}</span>
        {children}
      </label>
      {hint}
      {warn && <p className="text-xs text-warning">{warn}</p>}
      {error && <p className="text-xs text-red-300">{error}</p>}
    </div>
  );
}

export function Select<T extends string>({ label, value, options, onChange, warn }: {
  label: string; value: T; options: Option<T>[]; onChange: (value: T) => void; warn?: string;
}) {
  return (
    <Field label={label} warn={warn}>
      <select aria-label={label} value={value} className={input}
        onChange={(event) => onChange(event.target.value as T)}>
        {options.map((item) => <option key={item.value} value={item.value} disabled={item.disabled}>{item.label}</option>)}
      </select>
    </Field>
  );
}

export function Figure({ label, value, tone, note }: {
  label: string; value: ReactNode; tone?: "positive" | "negative"; note?: string;
}) {
  return (
    <div className="min-w-0">
      <dt className="text-xs text-secondary-foreground">{label}</dt>
      <dd className={`mt-0.5 break-words text-sm font-semibold tabular-nums ${
        tone === "positive" ? "text-positive" : tone === "negative" ? "text-red-400" : ""}`}>{value}</dd>
      {note && <dd className="text-xs text-secondary-foreground">{note}</dd>}
    </div>
  );
}
export const signed = (value: string | number | null | undefined) => {
  const n = Number(value);
  return value == null || value === "" || !Number.isFinite(n) || n === 0 ? undefined : n > 0 ? "positive" as const : "negative" as const;
};

/** Tabs with the standard arrow-key pattern. Panels are owned by the caller. */
export function Tabs<T extends string>({ label, prefix, items, value, onChange, className = "" }: {
  label: string; prefix: string; items: { id: T; label: string; mark?: string }[]; value: T;
  onChange: (id: T) => void; className?: string;
}) {
  const list = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const row = list.current;
    const tab = row?.querySelector<HTMLElement>('[aria-selected="true"]');
    if (row && tab && row.scrollWidth > row.clientWidth) {
      row.scrollLeft = tab.offsetLeft - (row.clientWidth - tab.offsetWidth) / 2;
    }
  }, [value]);
  const move = (event: React.KeyboardEvent) => {
    const at = items.findIndex((item) => item.id === value);
    const to = event.key === "ArrowRight" ? at + 1 : event.key === "ArrowLeft" ? at - 1 + items.length
      : event.key === "Home" ? 0 : event.key === "End" ? items.length - 1 : -1;
    if (to < 0) return;
    event.preventDefault();
    const next = items[to % items.length];
    onChange(next.id);
    document.getElementById(`${prefix}-tab-${next.id}`)?.focus();
  };
  return (
    <div ref={list} role="tablist" aria-label={label} onKeyDown={move}
      className={`relative flex min-w-0 gap-1 overflow-x-auto rounded-lg border border-border bg-background p-1 ${className}`}>
      {items.map((item) => (
        <button key={item.id} type="button" role="tab" id={`${prefix}-tab-${item.id}`}
          aria-selected={value === item.id} aria-controls={`${prefix}-panel-${item.id}`}
          tabIndex={value === item.id ? 0 : -1} onClick={() => onChange(item.id)}
          className={`min-h-11 flex-1 shrink-0 cursor-pointer whitespace-nowrap rounded-md border-0 px-3 text-sm font-medium sm:px-4 ${focusRing} ${
            value === item.id ? "bg-primary font-semibold text-primary-foreground" : "bg-transparent text-secondary-foreground hover:text-foreground"}`}>
          {item.label}{item.mark && <span aria-hidden="true" className="ml-2 text-xs opacity-80">{item.mark}</span>}
        </button>
      ))}
    </div>
  );
}

/** Modal confirmation on the native dialog element: focus trap, Escape and backdrop included. */
export function Confirm({ title, children, action, onCancel, onConfirm }: {
  title: string; children: ReactNode; action: string; onCancel: () => void; onConfirm: () => void;
}) {
  const id = useId();
  const dialog = useRef<HTMLDialogElement>(null);
  useEffect(() => { dialog.current?.showModal(); }, []);
  return (
    <dialog ref={dialog} aria-labelledby={id} onCancel={onCancel}
      className="gm-dialog m-auto w-[calc(100%-2rem)] max-w-lg rounded-xl border border-border bg-card p-5 text-foreground">
      <h2 id={id} className="text-lg font-semibold">{title}</h2>
      <div className="mt-4 text-sm">{children}</div>
      <div className="mt-5 flex flex-wrap justify-end gap-2">
        <button type="button" autoFocus className={secondary} onClick={onCancel}>Batal</button>
        <button type="button" className={gold} onClick={onConfirm}>{action}</button>
      </div>
    </dialog>
  );
}

export function Note({ tone = "flat", children, ...rest }: {
  tone?: "flat" | "warn"; children: ReactNode; "aria-label"?: string; role?: string;
}) {
  return <div {...rest} className={`rounded-lg border p-3 text-sm ${tone === "warn"
    ? "border-warning/40 bg-warning/10 text-amber-100" : "border-border bg-muted text-secondary-foreground"}`}>{children}</div>;
}
