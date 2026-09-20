/**
 * The frontend selection universe. Mirrors the accepted backend
 * `app.market_data.symbols.SUPPORTED_SYMBOLS`/`TIMEFRAME_SECONDS` exactly
 * -- never invented, never a superset. "Style" is display metadata
 * derived from timeframe on the client; it is never sent to the backend
 * as a separate `style` parameter (the accepted A3B1 endpoint accepts
 * only `symbol`/`timeframe`).
 */

export const SUPPORTED_SYMBOLS = ["BTCUSDT", "ETHUSDT", "BNBUSDT", "SOLUSDT"] as const;
export type Symbol = (typeof SUPPORTED_SYMBOLS)[number];

export const SUPPORTED_TIMEFRAMES = ["M15", "H1", "H4"] as const;
export type Timeframe = (typeof SUPPORTED_TIMEFRAMES)[number];

export const DEFAULT_SYMBOL: Symbol = "BTCUSDT";
export const DEFAULT_TIMEFRAME: Timeframe = "H1";

export const TIMEFRAME_STYLE_LABEL: Record<Timeframe, string> = {
  M15: "Scalping",
  H1: "Day Trade",
  H4: "Swing",
};

export const TIMEFRAME_OPTION_LABEL: Record<Timeframe, string> = {
  M15: `M15 — ${TIMEFRAME_STYLE_LABEL.M15}`,
  H1: `H1 — ${TIMEFRAME_STYLE_LABEL.H1}`,
  H4: `H4 — ${TIMEFRAME_STYLE_LABEL.H4}`,
};

export function isSupportedSymbol(value: string): value is Symbol {
  return (SUPPORTED_SYMBOLS as readonly string[]).includes(value);
}

export function isSupportedTimeframe(value: string): value is Timeframe {
  return (SUPPORTED_TIMEFRAMES as readonly string[]).includes(value);
}

export const ALLOWED_CHART_IMAGE_MIME_TYPES = [
  "image/png",
  "image/jpeg",
  "image/webp",
] as const;
export type ChartImageMimeType = (typeof ALLOWED_CHART_IMAGE_MIME_TYPES)[number];

/** Mirrors the accepted engine's `app.chart_review.image.MAX_CHART_IMAGE_BYTES`. */
export const MAX_CHART_IMAGE_BYTES = 8 * 1024 * 1024;

export function isAllowedChartImageMimeType(value: string): value is ChartImageMimeType {
  return (ALLOWED_CHART_IMAGE_MIME_TYPES as readonly string[]).includes(value);
}
