import { z } from "zod";
import { decimalString, isoDatetimeString } from "./common";
import { directionSchema } from "./analysis";

/**
 * A6 Daily Market Scanner / Watchlist contracts. Mirrors
 * `services/engine/app/scanner/models.py` field-for-field. Deliberately
 * has no confidence/probability/reference_entry/stop/target/AI field
 * anywhere in this contract -- the scanner answers market-condition
 * questions, not trade-plan questions.
 */

export const SCANNER_VERSION = "daily-scanner-v0.1" as const;

export const CANONICAL_SCANNER_UNIVERSE = [
  "BTCUSDT",
  "ETHUSDT",
  "BNBUSDT",
  "SOLUSDT",
] as const;

export const scannerTimeframeSchema = z.enum(["M15", "H1", "H4"]);
export type ScannerTimeframe = z.infer<typeof scannerTimeframeSchema>;

export const scannerItemStatusSchema = z.enum(["AVAILABLE", "UNAVAILABLE"]);
export type ScannerItemStatus = z.infer<typeof scannerItemStatusSchema>;

export const scannerConditionSchema = z.enum([
  "TECHNICAL_BIAS_BUY",
  "TECHNICAL_BIAS_SELL",
  "BREAKOUT_HIGH20",
  "BREAKDOWN_LOW20",
]);
export type ScannerCondition = z.infer<typeof scannerConditionSchema>;

export const scannerUnavailableReasonSchema = z.enum([
  "MARKET_DATA_UNAVAILABLE",
  "INSUFFICIENT_HISTORY",
  "INVALID_MARKET_DATA",
  "SCANNER_ITEM_ERROR",
]);
export type ScannerUnavailableReason = z.infer<typeof scannerUnavailableReasonSchema>;

/** Mirrors `app.scanner.models.ScannerItem` exactly. */
export const scannerItemSchema = z
  .object({
    symbol: z.string(),
    timeframe: z.string(),
    status: scannerItemStatusSchema,

    market_data_as_of: isoDatetimeString.nullable(),
    market_data_provider: z.string().nullable(),

    latest_closed_candle_open_time: isoDatetimeString.nullable(),
    latest_closed_candle_close_time: isoDatetimeString.nullable(),
    latest_closed_candle_close: decimalString.nullable(),

    technical_bias: directionSchema.nullable(),
    technical_score: z.number().int().nullable(),
    signal_strength: z.number().int().nullable(),

    rsi14: z.number().nullable(),
    adx14: z.number().nullable(),
    breakout_high20: z.boolean().nullable(),
    breakdown_low20: z.boolean().nullable(),

    quality_notes: z.array(z.string()),

    matched_conditions: z.array(scannerConditionSchema),
    qualifies: z.boolean(),

    feature_version: z.string().nullable(),
    strategy_version: z.string().nullable(),

    unavailable_reason: scannerUnavailableReasonSchema.nullable(),
  })
  .strict();
export type ScannerItem = z.infer<typeof scannerItemSchema>;

/** Mirrors `app.scanner.models.DailyScannerResult` exactly. */
export const dailyScannerResultSchema = z
  .object({
    contract_version: z.literal(SCANNER_VERSION),
    scanner_version: z.literal(SCANNER_VERSION),

    timeframe: scannerTimeframeSchema,
    scan_reference_time: isoDatetimeString,

    universe: z.array(z.string()).length(4),

    total_markets: z.number().int(),
    available_markets: z.number().int(),
    unavailable_markets: z.number().int(),
    qualifying_markets: z.number().int(),

    items: z.array(scannerItemSchema),
  })
  .strict();
export type DailyScannerResult = z.infer<typeof dailyScannerResultSchema>;
