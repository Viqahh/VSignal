/**
 * Display formatting for a backend `DecimalStr`/`Decimal` JSON field.
 *
 * The source string itself always remains the canonical value -- this
 * module only ever formats a *copy* for display (thousands separators,
 * trimmed insignificant trailing zeros, a sensible display precision). It
 * never mutates or replaces the stored network string, and it never uses
 * `Number(decimalString)` as anything other than a throwaway display
 * computation.
 */

export interface FormatDecimalOptions {
  /** Maximum digits to show after the decimal point. Default 8. */
  maxDecimals?: number;
  /** Whether to insert thousands separators. Default true. */
  thousands?: boolean;
}

const DECIMAL_STRING_PATTERN = /^-?\d+(\.\d+)?$/;

/**
 * Format a decimal string for display. Falls back to the raw string
 * unmodified if it does not look like a plain decimal (defensive -- the
 * upstream Zod contract already validates this before this is ever
 * called on real data).
 */
export function formatDecimalDisplay(
  raw: string,
  { maxDecimals = 8, thousands = true }: FormatDecimalOptions = {},
): string {
  if (!DECIMAL_STRING_PATTERN.test(raw)) {
    return raw;
  }

  const negative = raw.startsWith("-");
  const unsigned = negative ? raw.slice(1) : raw;
  const [intPartRaw, fracPartRaw = ""] = unsigned.split(".");

  let fracPart = fracPartRaw.slice(0, maxDecimals);
  fracPart = fracPart.replace(/0+$/, "");

  let intPart = intPartRaw.replace(/^0+(?=\d)/, "");
  if (thousands) {
    intPart = intPart.replace(/\B(?=(\d{3})+(?!\d))/g, ",");
  }

  const sign = negative && (intPart !== "0" || fracPart !== "") ? "-" : "";
  return fracPart.length > 0 ? `${sign}${intPart}.${fracPart}` : `${sign}${intPart}`;
}

/** `null` -> the standard "no value" placeholder used throughout the UI. */
export function formatDecimalOrDash(
  raw: string | null | undefined,
  options?: FormatDecimalOptions,
): string {
  if (raw === null || raw === undefined) return "—";
  return formatDecimalDisplay(raw, options);
}

/** Compact display for computed numeric features; contracts keep their raw values. */
export function formatNumberDisplay(
  value: number | null,
  maxDecimals = 4,
): string {
  if (value === null || !Number.isFinite(value)) return "—";
  return formatDecimalDisplay(value.toFixed(maxDecimals), { maxDecimals });
}
