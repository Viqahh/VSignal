import {
  CAPABILITY_PROVIDERS,
  type CrossAssetCatalog,
} from "../../lib/contracts/crossAssets";

const TIMEFRAMES = ["M1", "M5", "M15", "M30", "H1", "H4", "D1"];

function capability(
  instrument: string,
  dataKind: "INTRADAY_CANDLES" | "D1_CANDLES" | "DAILY_REFERENCE",
  timeframe: string | null,
  provider: (typeof CAPABILITY_PROVIDERS)[number],
  verifiedIn = "D163A1",
) {
  return {
    provider,
    instrument,
    data_kind: dataKind,
    timeframe,
    scope: "CONTROLLED_PREFLIGHT" as const,
    verified_in: verifiedIn,
  };
}

function entry(
  instrument: string,
  displayName: string,
  assetClass: "FOREX" | "METAL" | "ENERGY" | "INDEX",
  provider: string | null,
  verifiedCapabilities: CrossAssetCatalog["instruments"][number]["verified_capabilities"],
) {
  return {
    instrument,
    display_name: displayName,
    asset_class: assetClass,
    quote_currency: assetClass === "INDEX" ? null : "USD",
    denominated_in: "USD",
    supported_timeframes: TIMEFRAMES,
    volume_semantics:
      assetClass === "FOREX" || assetClass === "METAL"
        ? ("NO_EXCHANGE_VOLUME" as const)
        : ("UNKNOWN" as const),
    data_status: provider === null ? ("PROVIDER_NOT_AVAILABLE" as const) : ("PROVIDER_CONFIGURED" as const),
    provider,
    provider_note: null,
    verified_capabilities: verifiedCapabilities,
    market_available: true,
  };
}

export const CROSS_ASSET_CATALOG_FIXTURE: CrossAssetCatalog = {
  count: 13,
  supported_timeframes: TIMEFRAMES,
  instruments: [
    ...[
      ["EURUSD", "EUR/USD"],
      ["GBPUSD", "GBP/USD"],
      ["USDJPY", "USD/JPY"],
      ["AUDUSD", "AUD/USD"],
    ].map(([instrument, label]) =>
      entry(instrument, label, "FOREX", "TWELVE_DATA", [
        capability(instrument, "INTRADAY_CANDLES", "M15", "TWELVE_DATA"),
      ]),
    ),
    entry("XAUUSD", "Gold (XAU/USD)", "METAL", "TWELVE_DATA", [
      capability("XAUUSD", "INTRADAY_CANDLES", "M15", "TWELVE_DATA"),
    ]),
    entry("XAGUSD", "Silver (XAG/USD)", "METAL", "TWELVE_DATA", [
      capability("XAGUSD", "DAILY_REFERENCE", null, "ALPHA_VANTAGE", "D163D"),
    ]),
    ...[
      ["WTIUSD", "WTI Crude Oil"],
      ["BRENTUSD", "Brent Crude Oil"],
    ].map(([instrument, label]) =>
      entry(instrument, label, "ENERGY", "ALPHA_VANTAGE", [
        capability(instrument, "DAILY_REFERENCE", null, "ALPHA_VANTAGE"),
      ]),
    ),
    entry("SPX", "S&P 500", "INDEX", "FMP", [
      capability("SPX", "D1_CANDLES", "D1", "FMP"),
    ]),
    // The official cash index: canonical, visible, and with no live
    // provider. It is deliberately NOT an alias for US100.
    entry("NDX", "Nasdaq 100 (NDX cash index)", "INDEX", null, []),
    // FP Markets' own Nasdaq-100 CFD over cTrader -- a separate identity
    // with genuinely fresh OHLC across all seven canonical timeframes.
    entry("US100", "Nasdaq 100 (US100)", "INDEX", "CTRADER", [
      ...TIMEFRAMES.map((timeframe) =>
        capability(
          "US100",
          timeframe === "D1" ? "D1_CANDLES" : "INTRADAY_CANDLES",
          timeframe,
          "CTRADER",
          "CTRADER_LIVE_RECOVERY",
        ),
      ),
    ]),
    entry("DJI", "Dow Jones Industrial Average", "INDEX", "FMP", [
      capability("DJI", "D1_CANDLES", "D1", "FMP"),
    ]),
    entry("DAX40", "DAX 40", "INDEX", null, []),
  ],
};
