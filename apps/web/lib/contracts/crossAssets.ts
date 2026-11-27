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

export const CROSS_ASSET_INSTRUMENTS = [
  "EURUSD",
  "GBPUSD",
  "USDJPY",
  "AUDUSD",
  "XAUUSD",
  "XAGUSD",
  "WTIUSD",
  "BRENTUSD",
  "SPX",
  "NDX",
  "US100",
  "DJI",
  "DAX40",
] as const;
export type CrossAssetInstrument = (typeof CROSS_ASSET_INSTRUMENTS)[number];
export const crossAssetInstrumentSchema = z.enum(CROSS_ASSET_INSTRUMENTS);

export const CROSS_ASSET_CLASS_BY_INSTRUMENT: Record<
  CrossAssetInstrument,
  AssetClass
> = {
  EURUSD: "FOREX",
  GBPUSD: "FOREX",
  USDJPY: "FOREX",
  AUDUSD: "FOREX",
  XAUUSD: "METAL",
  XAGUSD: "METAL",
  WTIUSD: "ENERGY",
  BRENTUSD: "ENERGY",
  SPX: "INDEX",
  NDX: "INDEX",
  US100: "INDEX",
  DJI: "INDEX",
  DAX40: "INDEX",
};

export const DATA_KINDS = [
  "INTRADAY_CANDLES",
  "D1_CANDLES",
  "SPOT_QUOTE",
  "DAILY_REFERENCE",
  "UNAVAILABLE",
] as const;
export type DataKind = (typeof DATA_KINDS)[number];

export const CAPABILITY_PROVIDERS = [
  "TWELVE_DATA",
  "ALPHA_VANTAGE",
  "FMP",
  "MASSIVE",
  "CTRADER",
  "MT5_BROKER",
  "MT5_REFERENCE",
] as const;

/** The seven canonical timeframes minus D1, which has its own data kind. */
export const INTRADAY_TIMEFRAMES = [
  "M1",
  "M5",
  "M15",
  "M30",
  "H1",
  "H4",
] as const;

/**
 * One verified capability. It keeps **which provider** served the data and
 * **which timeframe** was actually probed -- a bare data kind loses both,
 * and losing the timeframe invites reading one M15 response as "intraday
 * works".
 *
 * The engine enforces these relational rules; the BFF mirrors them so a
 * malformed record cannot reach the UI even if it somehow leaves the
 * engine. `timeframe` is null exactly where the data kind has none.
 */
export const capabilityEvidenceSchema = z
  .object({
    provider: z.enum(CAPABILITY_PROVIDERS),
    instrument: crossAssetInstrumentSchema,
    data_kind: z.enum(DATA_KINDS),
    timeframe: z.string().nullable().default(null),
    scope: z.enum(["CONTROLLED_PREFLIGHT", "AUTHORIZED_BROKER_CAPTURE", "RUNTIME_OBSERVATION"]),
    verified_in: z.string().trim().min(1),
  })
  .superRefine((evidence, ctx) => {
    const fail = (message: string) =>
      ctx.addIssue({ code: z.ZodIssueCode.custom, message, path: ["timeframe"] });

    if ((evidence.provider === "MT5_BROKER") !==
        (evidence.scope === "AUTHORIZED_BROKER_CAPTURE")) {
      ctx.addIssue({ code: z.ZodIssueCode.custom,
        message: "broker capture scope requires MT5_BROKER evidence", path: ["scope"] });
    }
    if ((evidence.provider === "MT5_REFERENCE") !==
        (evidence.scope === "RUNTIME_OBSERVATION")) {
      ctx.addIssue({ code: z.ZodIssueCode.custom,
        message: "reference runtime scope requires MT5_REFERENCE evidence", path: ["scope"] });
    }

    if (evidence.data_kind === "UNAVAILABLE") {
      ctx.addIssue({
        code: z.ZodIssueCode.custom,
        message: "UNAVAILABLE is never verified evidence",
        path: ["data_kind"],
      });
      return;
    }
    if (evidence.data_kind === "INTRADAY_CANDLES") {
      if (
        evidence.timeframe === null ||
        !(INTRADAY_TIMEFRAMES as readonly string[]).includes(evidence.timeframe)
      ) {
        fail("INTRADAY_CANDLES requires one canonical intraday timeframe");
      }
      return;
    }
    if (evidence.data_kind === "D1_CANDLES") {
      if (evidence.timeframe !== "D1") fail("D1_CANDLES requires timeframe 'D1'");
      return;
    }
    if (evidence.timeframe !== null) {
      fail(`${evidence.data_kind} has no timeframe; it must be null`);
    }
  });
type ParsedCapabilityEvidence = z.infer<typeof capabilityEvidenceSchema>;
export type CapabilityEvidence = Omit<ParsedCapabilityEvidence, "instrument"> & {
  instrument: string;
};

export const crossAssetCatalogEntrySchema = z
  .object({
    instrument: crossAssetInstrumentSchema,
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
    verified_capabilities: z.array(capabilityEvidenceSchema).default([]),
    market_available: z.boolean(),
  })
  .superRefine((entry, ctx) => {
    if (CROSS_ASSET_CLASS_BY_INSTRUMENT[entry.instrument] !== entry.asset_class) {
      ctx.addIssue({
        code: z.ZodIssueCode.custom,
        message: "asset class must match canonical instrument identity",
        path: ["asset_class"],
      });
    }
    entry.verified_capabilities.forEach((evidence, index) => {
      if (evidence.instrument !== entry.instrument) {
        ctx.addIssue({
          code: z.ZodIssueCode.custom,
          message: "capability evidence must belong to its parent instrument",
          path: ["verified_capabilities", index, "instrument"],
        });
      }
    });
  });



export const crossAssetCatalogSchema = z.object({
  count: z.number().int().nonnegative(),
  supported_timeframes: z.array(z.string().min(1)).min(1),
  instruments: z.array(crossAssetCatalogEntrySchema),
});

type ParsedCrossAssetCatalogEntry = z.infer<typeof crossAssetCatalogEntrySchema>;
export type CrossAssetCatalogEntry = Omit<
  ParsedCrossAssetCatalogEntry,
  "instrument" | "verified_capabilities"
> & {
  instrument: string;
  verified_capabilities: CapabilityEvidence[];
};
export type CrossAssetCatalog = Omit<
  z.infer<typeof crossAssetCatalogSchema>,
  "instruments"
> & {
  instruments: CrossAssetCatalogEntry[];
};
