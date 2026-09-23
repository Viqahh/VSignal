import { z } from "zod";

/**
 * The server-owned cross-asset catalog contract (D156).
 *
 * The engine is the single source of truth for the market universe: the
 * browser never hardcodes which instruments exist, which vendor serves
 * them, or whether data is currently connected. No vendor ticker and no
 * credential is part of this contract -- by design, they never leave the
 * engine's adapter layer.
 */

export const ASSET_CLASSES = ["FOREX", "METAL", "ENERGY", "INDEX"] as const;
export type AssetClass = (typeof ASSET_CLASSES)[number];

export const crossAssetCatalogEntrySchema = z.object({
  instrument: z.string().min(1),
  display_name: z.string().min(1),
  asset_class: z.enum(ASSET_CLASSES),
  quote_currency: z.string().nullable(),
  denominated_in: z.string().min(1),
  supported_timeframes: z.array(z.string().min(1)).min(1),
  volume_semantics: z.enum(["EXCHANGE_VOLUME", "NO_EXCHANGE_VOLUME", "UNKNOWN"]),
  /**
   * `PROVIDER_CONFIGURED` means a vendor ticker is frozen and a non-blank
   * credential is present, so a fetch may be *attempted*. It is
   * deliberately not a connectivity claim: the catalog performs no
   * provider request, so it cannot know that the key is valid, that the
   * plan is entitled to the instrument, or that the vendor is reachable.
   * `PROVIDER_NOT_AVAILABLE` is an honest "no data yet".
   *
   * Neither is ever rendered as a price, and neither means "coming soon":
   * the market is part of the universe either way.
   */
  data_status: z.enum(["PROVIDER_CONFIGURED", "PROVIDER_NOT_AVAILABLE"]),
  provider: z.string().nullable(),
  provider_note: z.string().nullable(),
  /**
   * Data kinds a free provider was **verified** to serve by a controlled
   * live probe (D159). Empty until a real request returned real data --
   * an instrument supporting seven canonical product timeframes says
   * nothing about what any provider can actually deliver for it.
   */
  verified_capabilities: z
    .array(
      z.enum([
        "INTRADAY_CANDLES",
        "D1_CANDLES",
        "SPOT_QUOTE",
        "DAILY_REFERENCE",
        "UNAVAILABLE",
      ]),
    )
    .default([]),
  market_available: z.boolean(),
});

export type DataKind =
  CrossAssetCatalogEntry["verified_capabilities"][number];

export const crossAssetCatalogSchema = z.object({
  count: z.number().int().nonnegative(),
  supported_timeframes: z.array(z.string().min(1)).min(1),
  instruments: z.array(crossAssetCatalogEntrySchema),
});

export type CrossAssetCatalogEntry = z.infer<typeof crossAssetCatalogEntrySchema>;
export type CrossAssetCatalog = z.infer<typeof crossAssetCatalogSchema>;
