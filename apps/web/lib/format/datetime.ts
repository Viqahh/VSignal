/**
 * Every authoritative timestamp the backend returns is UTC. This module
 * displays it explicitly labeled as UTC -- never silently relabeled as
 * browser-local time.
 */

const MONTHS = [
  "Jan", "Feb", "Mar", "Apr", "Mei", "Jun",
  "Jul", "Agu", "Sep", "Okt", "Nov", "Des",
];

export function formatUtcTimestamp(iso: string | null | undefined, showSeconds = false): string {
  if (!iso) return "—";
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return "—";

  const day = date.getUTCDate();
  const month = MONTHS[date.getUTCMonth()];
  const year = date.getUTCFullYear();
  const hours = String(date.getUTCHours()).padStart(2, "0");
  const minutes = String(date.getUTCMinutes()).padStart(2, "0");
  const seconds = showSeconds ? `:${String(date.getUTCSeconds()).padStart(2, "0")}` : "";

  return `${day} ${month} ${year}, ${hours}:${minutes}${seconds} UTC`;
}

export function formatOrDash(value: string | null | undefined): string {
  return value ?? "—";
}
