import { z } from "zod";
import { decimalString, isoDatetimeString } from "./common";
import { directionSchema } from "./analysis";

/**
 * A6 Daily Market Scanner / Watchlist contracts. Mirrors
 * `services/engine/app/scanner/models.py` field-for-field, including its
 * D104 semantic invariants -- this is not merely a plausible-shape
 * check. Deliberately has no confidence/probability/reference_entry/
 * stop/target/AI field anywhere in this contract -- the scanner answers
 * market-condition questions, not trade-plan questions.
 *
 * D104: beyond primitive field types, `scannerItemSchema`/
 * `dailyScannerResultSchema` mechanically reject the same cross-field
 * contradictions the hardened engine Pydantic models reject (exact
 * symbol/timeframe enums, AVAILABLE/UNAVAILABLE field-presence
 * invariants, condition/qualification consistency, exact universe/item
 * order, and count consistency) via `.superRefine()` -- the BFF never
 * silently transforms a semantically malformed upstream scanner result
 * into a valid one; it fails Zod parsing and the BFF maps that to a
 * sanitized `502 ENGINE_UPSTREAM_ERROR`.
 */

export const SCANNER_VERSION = "daily-scanner-v0.1" as const;

export const CANONICAL_SCANNER_UNIVERSE = [
  "BTCUSDT",
  "ETHUSDT",
  "BNBUSDT",
  "SOLUSDT",
] as const;

export const scannerSymbolSchema = z.enum(CANONICAL_SCANNER_UNIVERSE);
export type ScannerSymbol = z.infer<typeof scannerSymbolSchema>;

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

/** Fields that must be present (non-null) on an AVAILABLE item and
 * absent (null) on an UNAVAILABLE one -- mirrors the engine's own
 * `_ANALYSIS_DERIVED_FIELDS` exactly. */
const ANALYSIS_DERIVED_FIELDS = [
  "market_data_as_of",
  "market_data_provider",
  "latest_closed_candle_open_time",
  "latest_closed_candle_close_time",
  "latest_closed_candle_close",
  "technical_bias",
  "technical_score",
  "signal_strength",
  "rsi14",
  "adx14",
  "breakout_high20",
  "breakdown_low20",
  "feature_version",
  "strategy_version",
] as const;

interface ConditionInputs {
  technical_bias: string | null;
  breakout_high20: boolean | null;
  breakdown_low20: boolean | null;
}

/** The exact frozen v0.1 condition mapping, in deterministic order --
 * mirrors the engine's own `_expected_conditions()` exactly. */
function expectedConditions(item: ConditionInputs): string[] {
  const conditions: string[] = [];
  if (item.technical_bias === "BUY") conditions.push("TECHNICAL_BIAS_BUY");
  else if (item.technical_bias === "SELL") conditions.push("TECHNICAL_BIAS_SELL");
  if (item.breakout_high20 === true) conditions.push("BREAKOUT_HIGH20");
  if (item.breakdown_low20 === true) conditions.push("BREAKDOWN_LOW20");
  return conditions;
}

function arraysEqual(a: readonly unknown[], b: readonly unknown[]): boolean {
  return a.length === b.length && a.every((value, index) => value === b[index]);
}

const scannerItemShape = z.object({
  symbol: scannerSymbolSchema,
  timeframe: scannerTimeframeSchema,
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
});

/** Mirrors `app.scanner.models.ScannerItem` exactly, including its
 * D104 cross-field invariants. */
export const scannerItemSchema = scannerItemShape.strict().superRefine((item, ctx) => {
  if (item.status === "AVAILABLE") {
    if (item.unavailable_reason !== null) {
      ctx.addIssue({
        code: z.ZodIssueCode.custom,
        message: "an AVAILABLE scanner item must not carry unavailable_reason",
        path: ["unavailable_reason"],
      });
    }
    for (const field of ANALYSIS_DERIVED_FIELDS) {
      if (item[field] === null) {
        ctx.addIssue({
          code: z.ZodIssueCode.custom,
          message: `an AVAILABLE scanner item is missing required field: ${field}`,
          path: [field],
        });
      }
    }
  } else {
    if (item.unavailable_reason === null) {
      ctx.addIssue({
        code: z.ZodIssueCode.custom,
        message: "an UNAVAILABLE scanner item must carry unavailable_reason",
        path: ["unavailable_reason"],
      });
    }
    for (const field of ANALYSIS_DERIVED_FIELDS) {
      if (item[field] !== null) {
        ctx.addIssue({
          code: z.ZodIssueCode.custom,
          message: `an UNAVAILABLE scanner item must not carry stale field: ${field}`,
          path: [field],
        });
      }
    }
    if (item.matched_conditions.length > 0) {
      ctx.addIssue({
        code: z.ZodIssueCode.custom,
        message: "an UNAVAILABLE scanner item must have empty matched_conditions",
        path: ["matched_conditions"],
      });
    }
    if (item.qualifies) {
      ctx.addIssue({
        code: z.ZodIssueCode.custom,
        message: "an UNAVAILABLE scanner item must have qualifies=false",
        path: ["qualifies"],
      });
    }
    if (item.quality_notes.length > 0) {
      ctx.addIssue({
        code: z.ZodIssueCode.custom,
        message: "an UNAVAILABLE scanner item must have empty quality_notes",
        path: ["quality_notes"],
      });
    }
  }

  const expected = expectedConditions(item);
  if (!arraysEqual(expected, item.matched_conditions)) {
    ctx.addIssue({
      code: z.ZodIssueCode.custom,
      message: "matched_conditions is inconsistent with the frozen v0.1 condition mapping",
      path: ["matched_conditions"],
    });
  }
  if (item.qualifies !== item.matched_conditions.length > 0) {
    ctx.addIssue({
      code: z.ZodIssueCode.custom,
      message: "qualifies is inconsistent with matched_conditions",
      path: ["qualifies"],
    });
  }
});
export type ScannerItem = z.infer<typeof scannerItemSchema>;

const dailyScannerResultShape = z.object({
  contract_version: z.literal(SCANNER_VERSION),
  scanner_version: z.literal(SCANNER_VERSION),

  timeframe: scannerTimeframeSchema,
  scan_reference_time: isoDatetimeString,

  universe: z.array(scannerSymbolSchema).length(4),

  total_markets: z.number().int(),
  available_markets: z.number().int(),
  unavailable_markets: z.number().int(),
  qualifying_markets: z.number().int(),

  items: z.array(scannerItemSchema).length(4),
});

/** Mirrors `app.scanner.models.DailyScannerResult` exactly, including
 * its D104 cross-field invariants: exact canonical universe/order,
 * exactly four items in canonical order, every item's timeframe
 * matching the result's own, and exact count consistency. */
export const dailyScannerResultSchema = dailyScannerResultShape
  .strict()
  .superRefine((result, ctx) => {
    if (!arraysEqual(result.universe, CANONICAL_SCANNER_UNIVERSE)) {
      ctx.addIssue({
        code: z.ZodIssueCode.custom,
        message: "universe must equal the exact canonical scanner universe in order",
        path: ["universe"],
      });
    }

    const itemSymbols = result.items.map((item) => item.symbol);
    if (!arraysEqual(itemSymbols, CANONICAL_SCANNER_UNIVERSE)) {
      ctx.addIssue({
        code: z.ZodIssueCode.custom,
        message: "items must be exactly the canonical universe, in canonical order",
        path: ["items"],
      });
    }

    if (result.items.some((item) => item.timeframe !== result.timeframe)) {
      ctx.addIssue({
        code: z.ZodIssueCode.custom,
        message: "every item.timeframe must equal the result timeframe",
        path: ["items"],
      });
    }

    if (result.total_markets !== 4) {
      ctx.addIssue({
        code: z.ZodIssueCode.custom,
        message: "total_markets must equal 4",
        path: ["total_markets"],
      });
    }

    const available = result.items.filter((item) => item.status === "AVAILABLE").length;
    const unavailable = result.items.length - available;
    if (result.available_markets !== available) {
      ctx.addIssue({
        code: z.ZodIssueCode.custom,
        message: "available_markets is inconsistent with items",
        path: ["available_markets"],
      });
    }
    if (result.unavailable_markets !== unavailable) {
      ctx.addIssue({
        code: z.ZodIssueCode.custom,
        message: "unavailable_markets is inconsistent with items",
        path: ["unavailable_markets"],
      });
    }
    if (result.available_markets + result.unavailable_markets !== 4) {
      ctx.addIssue({
        code: z.ZodIssueCode.custom,
        message: "available_markets + unavailable_markets must equal 4",
        path: ["available_markets"],
      });
    }

    const qualifying = result.items.filter(
      (item) => item.status === "AVAILABLE" && item.qualifies,
    ).length;
    if (result.qualifying_markets !== qualifying) {
      ctx.addIssue({
        code: z.ZodIssueCode.custom,
        message: "qualifying_markets is inconsistent with items",
        path: ["qualifying_markets"],
      });
    }
  });
export type DailyScannerResult = z.infer<typeof dailyScannerResultSchema>;
