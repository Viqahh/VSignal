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
   * `DATA_CONNECTED` means a provider is wired and credentialled right
   * now. `PROVIDER_NOT_AVAILABLE` is an honest "no data yet" -- it is
   * never rendered as a price, and never as "coming soon": the market
   * itself is part of the universe either way.
   */
  data_status: z.enum(["DATA_CONNECTED", "PROVIDER_NOT_AVAILABLE"]),
  provider: z.string().nullable(),
  provider_note: z.string().nullable(),
  market_available: z.boolean(),
});

export const crossAssetCatalogSchema = z.object({
  count: z.number().int().nonnegative(),
  supported_timeframes: z.array(z.string().min(1)).min(1),
  instruments: z.array(crossAssetCatalogEntrySchema),
});

export type CrossAssetCatalogEntry = z.infer<typeof crossAssetCatalogEntrySchema>;
export type CrossAssetCatalog = z.infer<typeof crossAssetCatalogSchema>;
