import { z } from "zod";
import { decimalString, isoDatetimeString } from "./common";
import {
  CAPABILITY_PROVIDERS,
  capabilityEvidenceSchema,
  CROSS_ASSET_CLASS_BY_INSTRUMENT,
  crossAssetInstrumentSchema,
} from "./crossAssets";
import { strategyFamilySchema, tradingStyleSchema } from "./analysisV3";
import { providerExplanationOutputSchema } from "./explanation";

const directionSchema = z.enum(["BUY", "SELL", "NO_TRADE"]);
const nullableDecimal = decimalString.nullable();

export const crossAssetExplanationSchema = z
  .object({
    status: z.enum(["GENERATED", "DETERMINISTIC_FALLBACK"]),
    summary: z.string().min(1),
    points: z.array(z.string().min(1)),
    sections: providerExplanationOutputSchema.optional(),
  })
  .strict();

export const indicatorEvidenceSchema = z
  .object({
    indicator: z.string().min(1),
    value: decimalString,
    bias: z.enum(["BULLISH", "BEARISH", "NEUTRAL"]),
    score: z.number().int(),
    description: z.string().min(1),
  })
  .strict();

export const crossAssetAnalysisSchema = z
  .object({
    contract_version: z.literal("cross-asset-analysis-v0.1"),
    feature_version: z.literal("cross-asset-features-v0.1"),
    risk_version: z.literal("cross-asset-risk-v0.1"),
    instrument: crossAssetInstrumentSchema,
    asset_class: z.enum(["FOREX", "METAL", "ENERGY", "INDEX"]),
    timeframe: z.enum(["M1", "M5", "M15", "M30", "H1", "H4", "D1"]).nullable(),
    data_shape: z.enum(["OHLC", "DAILY_REFERENCE"]),
    direction: directionSchema,
    signal_strength: z.number().int().min(0).max(100),
    confidence: z.null(),
    strategy_requested: strategyFamilySchema,
    strategy_used: z.enum([
      "TREND_FOLLOWING",
      "MEAN_REVERSION",
      "BREAKOUT",
      "SYSTEMATIC_QUANT",
    ]),
    style: tradingStyleSchema,
    market_state: z.enum(["TRENDING_UP", "TRENDING_DOWN", "RANGE", "VOLATILE"]),
    indicators: z.array(indicatorEvidenceSchema).min(1),
    entry: nullableDecimal,
    stop_loss: nullableDecimal,
    take_profit: nullableDecimal,
    generated_at: isoDatetimeString,
    latest_observation: z
      .string()
      .regex(/^\d{4}-\d{2}-\d{2}(?:T.*(?:Z|[+-]\d{2}:\d{2}))?$/),
    // Derived from the one provider registry, never re-listed here: a
    // second copy silently rejected valid CTRADER responses and the BFF
    // turned them into 502s.
    provider: z.enum(CAPABILITY_PROVIDERS),
    source_symbol: z.string().optional(),
    quote_basis: z.enum(["BID", "LAST"]).optional(),
    data_semantics: z.string().min(1),
    capability_provenance: capabilityEvidenceSchema,
    explanation: crossAssetExplanationSchema,
  })
  .strict()
  .superRefine((analysis, ctx) => {
    const levels = [analysis.entry, analysis.stop_loss, analysis.take_profit];
    const fail = (message: string, path: (string | number)[]) =>
      ctx.addIssue({ code: z.ZodIssueCode.custom, message, path });
    if (CROSS_ASSET_CLASS_BY_INSTRUMENT[analysis.instrument] !== analysis.asset_class) {
      fail("asset class must match canonical instrument identity", ["asset_class"]);
    }
    if (analysis.direction === "NO_TRADE" && levels.some((level) => level !== null)) {
      fail("NO_TRADE cannot carry actionable levels", ["entry"]);
    }
    if (analysis.direction !== "NO_TRADE" && levels.some((level) => level === null)) {
      fail("directional result requires all actionable levels", ["entry"]);
    }
    if (levels.every((level) => level !== null)) {
      const [entry, stop, target] = levels.map((level) => Number(level));
      if (![entry, stop, target].every((level) => Number.isFinite(level) && level > 0)) {
        fail("actionable levels must be finite and positive", ["entry"]);
      } else if (
        (analysis.direction === "BUY" && !(stop < entry && entry < target)) ||
        (analysis.direction === "SELL" && !(target < entry && entry < stop))
      ) {
        fail("actionable level ordering does not match direction", ["entry"]);
      }
    }
    if (
      analysis.data_shape === "DAILY_REFERENCE" &&
      (analysis.timeframe !== null || analysis.strategy_used === "BREAKOUT")
    ) {
      fail("daily reference analysis cannot claim candle semantics", ["data_shape"]);
    }
    if (analysis.data_shape === "OHLC" && analysis.timeframe === null) {
      fail("OHLC analysis requires an exact timeframe", ["timeframe"]);
    }
    const evidence = analysis.capability_provenance;
    if (
      evidence.instrument !== analysis.instrument ||
      evidence.provider !== analysis.provider ||
      evidence.timeframe !== analysis.timeframe
    ) {
      fail("capability evidence must match the analysis identity", [
        "capability_provenance",
      ]);
    }
    const expectedKind =
      analysis.data_shape === "DAILY_REFERENCE"
        ? "DAILY_REFERENCE"
        : analysis.timeframe === "D1"
          ? "D1_CANDLES"
          : "INTRADAY_CANDLES";
    if (evidence.data_kind !== expectedKind) {
      fail("capability evidence data kind must match the analysis shape", [
        "capability_provenance",
        "data_kind",
      ]);
    }
    const expectedStyles = analysis.timeframe !== null && ["M1", "M5", "M15"].includes(analysis.timeframe)
      ? ["SCALPING", "DAY_TRADE"]
      : analysis.timeframe !== null && ["M30", "H1"].includes(analysis.timeframe)
        ? ["DAY_TRADE", "SWING"]
        : ["SWING", "POSITION"];
    if (!expectedStyles.includes(analysis.style)) {
      fail("trading style is incompatible with the analysis timeframe", ["style"]);
    }
    if (
      analysis.data_shape === "DAILY_REFERENCE" &&
      analysis.latest_observation.includes("T")
    ) {
      fail("daily reference observation must remain a date", ["latest_observation"]);
    }
    if (
      analysis.data_shape === "OHLC" &&
      analysis.timeframe !== null &&
      analysis.timeframe !== "D1" &&
      !analysis.latest_observation.includes("T")
    ) {
      fail("intraday OHLC observation requires a timestamp", ["latest_observation"]);
    }
  });

export type CrossAssetAnalysis = z.infer<typeof crossAssetAnalysisSchema>;

export const crossAssetAnalysisRequestSchema = z
  .object({
    instrument: crossAssetInstrumentSchema,
    timeframe: z.enum(["M1", "M5", "M15", "M30", "H1", "H4", "D1"]).nullable(),
    style: tradingStyleSchema,
    strategy: strategyFamilySchema,
  })
  .strict();
