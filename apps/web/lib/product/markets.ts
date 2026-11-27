import type { CapabilityEvidence, CrossAssetCatalogEntry } from "../contracts/crossAssets";
import { CROSS_ASSET_CAPABILITY_LABEL } from "./crossAssetCopy";
import { SUPPORTED_SYMBOLS, type Symbol } from "./constants";
import { SYMBOL_DISPLAY_LABEL } from "./v3Constants";
import {
  STRATEGY_FAMILIES,
  TRADING_STYLES,
  V3_TIMEFRAMES,
  type StrategyFamily,
  type TradingStyle,
  type V3Timeframe,
} from "./v3Constants";

/**
 * The supervisor market universe as one selectable list (D156).
 *
 * Two market kinds coexist and must never be confused:
 *
 * - `CRYPTO` -- the four accepted symbols. These, and only these, may be
 *   sent to the accepted v3 analysis boundary.
 * - `CROSS_ASSET` -- FOREX / METAL / ENERGY / INDEX instruments from the
 *   server catalog. Only exact verified capabilities are analyzable through
 *   the dedicated cross-asset boundary; unsupported instruments stay visible.
 *
 * The selection is a tagged union rather than a bare string so a
 * cross-asset instrument cannot be passed to a crypto-typed function by
 * accident -- the compiler rejects it, and `isCryptoSelection` is the one
 * runtime gate the Analyze action consults.
 */

export const MARKET_GROUP_ORDER = [
  "CRYPTO",
  "FOREX",
  "METAL",
  "ENERGY",
  "INDEX",
] as const;
export type MarketGroupId = (typeof MARKET_GROUP_ORDER)[number];

export const MARKET_GROUP_LABEL: Record<MarketGroupId, string> = {
  CRYPTO: "Crypto",
  FOREX: "Forex",
  METAL: "Metals",
  ENERGY: "Energy",
  INDEX: "Equity Indices",
};

export type MarketSelection =
  | { kind: "CRYPTO"; symbol: Symbol }
  | { kind: "CROSS_ASSET"; instrument: string };

export interface MarketOption {
  /** Wire-safe option value, namespaced so the two kinds cannot collide. */
  value: string;
  label: string;
  group: MarketGroupId;
  selection: MarketSelection;
  /** Whether an accepted runtime capability exists for this option. */
  analyzable: boolean;
  dataStatus: "PROVIDER_CONFIGURED" | "PROVIDER_NOT_AVAILABLE";
  provider: string | null;
  /** Verified free-provider capability evidence (D160); empty when none. */
  capabilities: readonly CapabilityEvidence[];
}

export type SupervisorTimeframe = V3Timeframe | "DAILY_REFERENCE";

/**
 * The single capability sentence for an instrument.
 *
 * Candles outrank a reference price because they are strictly more
 * capable. An intraday label names the **probed timeframe**, since one
 * M15 response verifies M15 and nothing else. With nothing verified the
 * answer is "no verified capability yet" -- which is about evidence, not
 * about the production provider mapping shown separately.
 */
export function capabilityLabel(
  capabilities: readonly CapabilityEvidence[],
): string {
  const find = (kind: CapabilityEvidence["data_kind"]) =>
    capabilities.find((evidence) => evidence.data_kind === kind);

  const candleTimeframes = V3_TIMEFRAMES.filter((timeframe) =>
    capabilities.some((evidence) =>
      (evidence.data_kind === "INTRADAY_CANDLES" && evidence.timeframe === timeframe) ||
      (evidence.data_kind === "D1_CANDLES" && timeframe === "D1"),
    ),
  );
  if (candleTimeframes.length > 1) {
    return `Verified OHLC: ${candleTimeframes.join(", ")}`;
  }
  if (candleTimeframes.length === 1 && candleTimeframes[0] !== "D1") {
    return CROSS_ASSET_CAPABILITY_LABEL.INTRADAY_CANDLES(candleTimeframes[0]);
  }
  if (find("D1_CANDLES")) return CROSS_ASSET_CAPABILITY_LABEL.D1_CANDLES();
  if (find("DAILY_REFERENCE")) {
    return CROSS_ASSET_CAPABILITY_LABEL.DAILY_REFERENCE();
  }
  if (find("SPOT_QUOTE")) return CROSS_ASSET_CAPABILITY_LABEL.SPOT_QUOTE();
  return CROSS_ASSET_CAPABILITY_LABEL.NONE();
}

export const CRYPTO_OPTION_PREFIX = "CRYPTO:";
export const CROSS_ASSET_OPTION_PREFIX = "CROSS_ASSET:";

export const CRYPTO_MARKET_OPTIONS: readonly MarketOption[] = SUPPORTED_SYMBOLS.map(
  (symbol) => ({
    value: `${CRYPTO_OPTION_PREFIX}${symbol}`,
    label: SYMBOL_DISPLAY_LABEL[symbol] ?? symbol,
    group: "CRYPTO" as const,
    selection: { kind: "CRYPTO" as const, symbol },
    analyzable: true,
    // Crypto's provider has been configured and exercised since Phase 2.
    // The status vocabulary is shared with cross-assets and, like theirs,
    // is a configuration statement rather than a live-connectivity claim.
    dataStatus: "PROVIDER_CONFIGURED" as const,
    provider: "BINANCE",
    // Crypto's own capability wording is out of scope: D159/D160 only
    // verified free cross-asset providers.
    capabilities: [] as readonly CapabilityEvidence[],
  }),
);

export function crossAssetOption(entry: CrossAssetCatalogEntry): MarketOption {
  const referenceReady = entry.provider === "MT5_REFERENCE" &&
    entry.data_status === "PROVIDER_CONFIGURED";
  const analyzable = referenceReady || entry.verified_capabilities.some(
    (evidence) =>
      evidence.data_kind === "INTRADAY_CANDLES" ||
      (evidence.data_kind === "D1_CANDLES" && evidence.timeframe === "D1") ||
      evidence.data_kind === "DAILY_REFERENCE",
  );
  return {
    value: `${CROSS_ASSET_OPTION_PREFIX}${entry.instrument}`,
    label: entry.display_name,
    group: entry.asset_class,
    selection: { kind: "CROSS_ASSET", instrument: entry.instrument },
    analyzable,
    dataStatus: entry.data_status,
    provider: entry.provider,
    capabilities: entry.verified_capabilities,
  };
}

export function compatibleTimeframes(option: MarketOption): readonly SupervisorTimeframe[] {
  if (option.selection.kind === "CRYPTO") return V3_TIMEFRAMES;
  if (option.provider === "MT5_REFERENCE" && option.analyzable) {
    return V3_TIMEFRAMES.filter((timeframe) => timeframe !== "D1");
  }
  const values = new Set<SupervisorTimeframe>();
  for (const evidence of option.capabilities) {
    if (
      evidence.data_kind === "INTRADAY_CANDLES" &&
      (V3_TIMEFRAMES as readonly string[]).includes(evidence.timeframe ?? "")
    ) {
      values.add(evidence.timeframe as V3Timeframe);
    } else if (evidence.data_kind === "D1_CANDLES" && evidence.timeframe === "D1") {
      values.add("D1");
    } else if (evidence.data_kind === "DAILY_REFERENCE") {
      values.add("DAILY_REFERENCE");
    }
  }
  return [
    ...V3_TIMEFRAMES.filter((timeframe) => values.has(timeframe)),
    ...(values.has("DAILY_REFERENCE") ? ["DAILY_REFERENCE" as const] : []),
  ];
}

/** Exact genuine-OHLC intervals eligible for Chart Review. */
export function chartReviewTimeframes(option: MarketOption): readonly V3Timeframe[] {
  if (option.provider === "MT5_REFERENCE") return [];
  return compatibleTimeframes(option).filter(
    (timeframe): timeframe is V3Timeframe => timeframe !== "DAILY_REFERENCE",
  );
}

export function chartReviewMarketOptions(
  options: readonly MarketOption[],
): MarketOption[] {
  return options.filter((option) => chartReviewTimeframes(option).length > 0);
}

export function compatibleStyles(
  option: MarketOption,
  timeframe: SupervisorTimeframe,
): readonly TradingStyle[] {
  if (option.selection.kind === "CRYPTO") return TRADING_STYLES;
  if (["M1", "M5", "M15"].includes(timeframe)) return ["SCALPING", "DAY_TRADE"];
  if (["M30", "H1"].includes(timeframe)) return ["DAY_TRADE", "SWING"];
  return ["SWING", "POSITION"];
}

export function automaticStyle(timeframe: SupervisorTimeframe): TradingStyle {
  if (timeframe === "M1" || timeframe === "M5") return "SCALPING";
  if (timeframe === "M15" || timeframe === "M30" || timeframe === "H1") {
    return "DAY_TRADE";
  }
  return "SWING";
}

export function compatibleStrategies(
  option: MarketOption,
  timeframe: SupervisorTimeframe,
): readonly StrategyFamily[] {
  if (option.selection.kind === "CRYPTO") return STRATEGY_FAMILIES;
  if (timeframe === "DAILY_REFERENCE") {
    return ["AUTO", "TREND_FOLLOWING", "MEAN_REVERSION", "SYSTEMATIC_QUANT"];
  }
  return [
    "AUTO",
    "TREND_FOLLOWING",
    "MEAN_REVERSION",
    "BREAKOUT",
    "SYSTEMATIC_QUANT",
  ];
}

export function buildMarketOptions(
  catalog: readonly CrossAssetCatalogEntry[],
): MarketOption[] {
  return [...CRYPTO_MARKET_OPTIONS, ...catalog.map(crossAssetOption)];
}

export interface MarketGroup {
  id: MarketGroupId;
  label: string;
  options: MarketOption[];
}

/** Group in the fixed supervisor order, dropping groups with no members. */
export function groupMarketOptions(options: readonly MarketOption[]): MarketGroup[] {
  return MARKET_GROUP_ORDER.map((id) => ({
    id,
    label: MARKET_GROUP_LABEL[id],
    options: options.filter((option) => option.group === id),
  })).filter((group) => group.options.length > 0);
}

export function findMarketOption(
  options: readonly MarketOption[],
  value: string,
): MarketOption | undefined {
  return options.find((option) => option.value === value);
}

export function isCryptoSelection(
  selection: MarketSelection,
): selection is { kind: "CRYPTO"; symbol: Symbol } {
  return selection.kind === "CRYPTO";
}

export const DEFAULT_MARKET_VALUE = `${CRYPTO_OPTION_PREFIX}BTCUSDT`;
