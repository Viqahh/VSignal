/**
 * Explicit ratio -> percent conversion helper. Used ONLY for fields the
 * backend feature contract itself defines as a ratio (e.g. `atr14_pct`,
 * `close_vs_ema20`) -- never applied to an arbitrary numeric field, and
 * never applied to `signal_strength` (a 0-100 deterministic score, not a
 * ratio, and never a probability/confidence).
 */
export function formatRatioAsPercent(ratio: number | null | undefined, digits = 2): string {
  if (ratio === null || ratio === undefined || Number.isNaN(ratio)) return "—";
  return `${(ratio * 100).toFixed(digits)}%`;
}

/** `signal_strength` is a deterministic 0-100 score -- displayed as "N / 100", never "N%". */
export function formatSignalStrength(value: number | null | undefined): string {
  if (value === null || value === undefined) return "—";
  return `${value} / 100`;
}
