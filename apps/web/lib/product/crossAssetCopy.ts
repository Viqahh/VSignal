/**
 * Supervisor-facing cross-asset copy (D156, hardened D157), English.
 *
 * Three rules this copy exists to enforce:
 *
 * 1. The assets are NOT "coming soon". They are part of the official
 *    Victory AI market universe today; only the signal calibration and, for
 *    some instruments, the data integration are pending.
 * 2. No performance language. There is no cross-asset win rate, accuracy,
 *    Signal Coverage or historical evidence, so none is implied.
 * 3. No connectivity claim (D157). `PROVIDER_CONFIGURED` says a provider
 *    is configured, not that data has ever been received -- the catalog
 *    makes no provider request, so the copy must not claim a live connection.
 */

/** Shown when Analyze is pressed on a cross-asset instrument. */
export const CROSS_ASSET_CALIBRATION_NOTICE =
  "Verified analysis data is unavailable for this instrument.";

export const CROSS_ASSET_DATA_STATUS_LABEL = {
  PROVIDER_CONFIGURED: "Data provider configured",
} as const;

export function crossAssetProviderStatusLabel(
  provider: string | null,
  dataStatus: "PROVIDER_CONFIGURED" | "PROVIDER_NOT_AVAILABLE",
): string {
  if (provider === null) return "Production provider not assigned";
  if (dataStatus === "PROVIDER_NOT_AVAILABLE") {
    return "Provider mapped; runtime not active";
  }
  return CROSS_ASSET_DATA_STATUS_LABEL.PROVIDER_CONFIGURED;
}

export const CROSS_ASSET_DATA_STATUS_DETAIL = {
  PROVIDER_CONFIGURED:
    "This instrument is part of the Victory AI market universe and its data provider is configured.",
  PROVIDER_NOT_AVAILABLE:
    "This instrument is part of the Victory AI market universe, but its production provider is not assigned. Verified free-data capability is shown separately; no price is displayed or estimated.",
} as const;

export function crossAssetProviderStatusDetail(
  provider: string | null,
  dataStatus: "PROVIDER_CONFIGURED" | "PROVIDER_NOT_AVAILABLE",
  hasVerifiedCapability = false,
): string {
  if (hasVerifiedCapability) {
    return "Analysis is available through verified data capability. Production-provider status is shown separately.";
  }
  if (provider !== null && dataStatus === "PROVIDER_NOT_AVAILABLE") {
    return "The provider mapping is set, but the production runtime is not active. Verified data capability is shown separately.";
  }
  return CROSS_ASSET_DATA_STATUS_DETAIL[dataStatus];
}

/**
 * Capability wording (D159, corrected D160). Derived from what a free
 * provider was *verified* to serve, never from configuration and never
 * from the canonical product timeframes.
 *
 * Two independent facts, never merged (D160):
 *
 * - **Production provider mapping** -- whether Victory AI has frozen a vendor
 *   for this instrument. `PROVIDER_NOT_AVAILABLE` here is a statement
 *   about the *production* integration.
 * - **Verified zero-cost capability** -- what a controlled preflight
 *   actually observed.
 *
 * These can legitimately disagree: WTI has no frozen production provider
 * *and* a verified daily reference series. Saying only "Provider unavailable"
 * would contradict the evidence, so the two are worded apart.
 *
 * "Reference price" stays distinct from "Daily data (OHLC)": a published
 * daily benchmark is one value per date, not a bar. And an intraday label
 * names the probed timeframe, because one M15 response verifies M15 only.
 */
/**
 * Human-readable source for a provider id.
 *
 * `CTRADER` is spelled out because the identity matters: US100 is FP
 * Markets' own Nasdaq-100 CFD over cTrader, not the official NDX cash
 * index, and a bare "CTRADER" would leave the supervisor guessing whose
 * price they are reading. An unknown id falls through unchanged rather
 * than being hidden.
 */
export const CROSS_ASSET_PROVIDER_LABEL: Record<string, string> = {
  TWELVE_DATA: "Twelve Data",
  ALPHA_VANTAGE: "Alpha Vantage",
  FMP: "Financial Modeling Prep",
  MASSIVE: "Massive",
  CTRADER: "FP Markets cTrader",
  MT5_REFERENCE: "MT5 reference terminal",
};

export function crossAssetProviderLabel(provider: string | null): string {
  if (provider === null) return "Not assigned";
  return CROSS_ASSET_PROVIDER_LABEL[provider] ?? provider;
}

export const CROSS_ASSET_CAPABILITY_LABEL = {
  /** Only the probed timeframe is claimed -- "M15" means M15, not intraday. */
  INTRADAY_CANDLES: (timeframe: string | null) =>
    timeframe ? `Verified ${timeframe} data` : "Verified intraday data",
  D1_CANDLES: () => "Verified daily OHLC",
  SPOT_QUOTE: () => "Verified reference price",
  DAILY_REFERENCE: () => "Verified daily reference price",
  NONE: () => "No verified capability",
} as const;

/** Rendered once, so the supervisor never reads availability as evidence. */
export const CROSS_ASSET_SCOPE_NOTE =
  "The cross-asset universe includes Forex, Metals, Energy, and Equity Indices. No historical performance, win rate, or accuracy is claimed.";
