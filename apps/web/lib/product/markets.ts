import type { CrossAssetCatalogEntry, DataKind } from "../contracts/crossAssets";
import { CROSS_ASSET_CAPABILITY_LABEL } from "./crossAssetCopy";
import { SUPPORTED_SYMBOLS, type Symbol } from "./constants";
import { SYMBOL_DISPLAY_LABEL } from "./v3Constants";

/**
 * The supervisor market universe as one selectable list (D156).
 *
 * Two market kinds coexist and must never be confused:
 *
 * - `CRYPTO` -- the four accepted symbols. These, and only these, may be
 *   sent to the accepted v3 analysis boundary.
 * - `CROSS_ASSET` -- FOREX / METAL / ENERGY / INDEX instruments from the
 *   server catalog. Their strategy and risk calibration has not been
 *   validated, so they are deliberately *not* analyzable yet.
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
  METAL: "Logam",
  ENERGY: "Energi",
  INDEX: "Indeks Saham",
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
  /** Only crypto is analyzable in D156. */
  analyzable: boolean;
  dataStatus: "PROVIDER_CONFIGURED" | "PROVIDER_NOT_AVAILABLE";
  /** Verified free-provider capabilities (D159); empty when none. */
  capabilities: readonly DataKind[];
}

/**
 * The single capability sentence for an instrument. Candles outrank a
 * reference price because they are strictly more capable; with nothing
 * verified the answer is plainly "no provider yet".
 */
export function capabilityLabel(capabilities: readonly DataKind[]): string {
  if (capabilities.includes("INTRADAY_CANDLES")) {
    return CROSS_ASSET_CAPABILITY_LABEL.INTRADAY_CANDLES;
  }
  if (capabilities.includes("D1_CANDLES")) {
    return CROSS_ASSET_CAPABILITY_LABEL.D1_CANDLES;
  }
  if (
    capabilities.includes("SPOT_QUOTE") ||
    capabilities.includes("DAILY_REFERENCE")
  ) {
    return CROSS_ASSET_CAPABILITY_LABEL.SPOT_QUOTE;
  }
  return CROSS_ASSET_CAPABILITY_LABEL.NONE;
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
    // Crypto's own capability wording is out of scope for D159, which
    // only verified free cross-asset providers.
    capabilities: [] as readonly DataKind[],
  }),
);

export function crossAssetOption(entry: CrossAssetCatalogEntry): MarketOption {
  return {
    value: `${CROSS_ASSET_OPTION_PREFIX}${entry.instrument}`,
    label: entry.display_name,
    group: entry.asset_class,
    selection: { kind: "CROSS_ASSET", instrument: entry.instrument },
    // Never analyzable in D156, regardless of data status: market data
    // availability and signal calibration are separate questions.
    analyzable: false,
    dataStatus: entry.data_status,
    capabilities: entry.verified_capabilities,
  };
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
