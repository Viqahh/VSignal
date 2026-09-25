import { z } from "zod";
import { decisionSupportAnalysisSchema } from "./analysis";
import { explanationHttpResponseSchema } from "./explanation";
import { chartReviewResultSchema } from "./chartReview";
import { isoDatetimeString } from "./common";
import { crossAssetAnalysisSchema } from "./crossAssetAnalysis";
import { decisionSupportAnalysisV3Schema } from "./analysisV3";
import { V3_TIMEFRAMES } from "../product/v3Constants";

/**
 * A5 History / Journal contracts. Reuses (never duplicates) the already-
 * accepted A4 Analysis/Explanation/Chart Review schemas for the artifact
 * union -- a historical artifact is validated against exactly the same
 * shape its live counterpart is.
 */

export const historyArtifactTypeSchema = z.enum([
  "ANALYSIS",
  "EXPLANATION",
  "CHART_REVIEW",
  "CROSS_ASSET_ANALYSIS",
  "ANALYSIS_V3",
]);
export type HistoryArtifactType = z.infer<typeof historyArtifactTypeSchema>;

export const HISTORY_TIMEFRAMES = [...V3_TIMEFRAMES, "DAILY_REFERENCE"] as const;
export type HistoryTimeframe = (typeof HISTORY_TIMEFRAMES)[number];

export function isHistoryTimeframe(value: string): value is HistoryTimeframe {
  return (HISTORY_TIMEFRAMES as readonly string[]).includes(value);
}

export const historyEntrySummarySchema = z
  .object({
    id: z.string(),
    artifact_type: historyArtifactTypeSchema,
    symbol: z.string(),
    timeframe: z.string(),
    technical_bias: z.string().nullable(),
    market_data_as_of: isoDatetimeString,
    data_observation: z.string().nullable().default(null),
    saved_at: isoDatetimeString,
    artifact_status: z.string().nullable(),
    risk_status: z.string().nullable(),
    reconciliation_classification: z.string().nullable(),
    feature_version: z.string().nullable(),
    strategy_version: z.string().nullable(),
    risk_version: z.string().nullable(),
  })
  .strict();
export type HistoryEntrySummary = z.infer<typeof historyEntrySummarySchema>;

export const historyListResponseSchema = z
  .object({
    items: z.array(historyEntrySummarySchema),
    next_cursor: z.string().nullable(),
  })
  .strict();
export type HistoryListResponse = z.infer<typeof historyListResponseSchema>;

export const historyNoteRevisionSchema = z
  .object({
    revision: z.number().int().min(1),
    note_text: z.string(),
    created_at: isoDatetimeString,
  })
  .strict();
export type HistoryNoteRevision = z.infer<typeof historyNoteRevisionSchema>;

/**
 * The artifact discriminated union -- validated against the *exact*
 * accepted public model for the entry's own `artifact_type`, never a
 * generic/loose shape. `z.discriminatedUnion` cannot key off a sibling
 * field on this envelope, so this parses `artifact_type` first, then
 * picks the corresponding schema explicitly.
 */
function artifactSchemaFor(artifactType: HistoryArtifactType) {
  switch (artifactType) {
    case "ANALYSIS":
      return decisionSupportAnalysisSchema;
    case "EXPLANATION":
      return explanationHttpResponseSchema;
    case "CHART_REVIEW":
      return chartReviewResultSchema;
    case "CROSS_ASSET_ANALYSIS":
      return crossAssetAnalysisSchema;
    case "ANALYSIS_V3":
      return decisionSupportAnalysisV3Schema;
  }
}

const historyEntryDetailShape = z.object({
  id: z.string(),
  artifact_type: historyArtifactTypeSchema,
  symbol: z.string(),
  timeframe: z.string(),
  saved_at: isoDatetimeString,
  artifact: z.unknown(),
  latest_note: historyNoteRevisionSchema.nullable(),
});

export const historyEntryDetailSchema = historyEntryDetailShape
  .strict()
  .superRefine((value, ctx) => {
    const schema = artifactSchemaFor(value.artifact_type);
    const parsed = schema.safeParse(value.artifact);
    if (!parsed.success) {
      ctx.addIssue({
        code: z.ZodIssueCode.custom,
        message: `artifact does not match the ${value.artifact_type} contract`,
        path: ["artifact"],
      });
    }
  })
  .transform((value) => {
    const schema = artifactSchemaFor(value.artifact_type);
    return { ...value, artifact: schema.parse(value.artifact) };
  });
/**
 * Deliberately the schema's own inferred type, not a hand-written
 * discriminated union: Zod's `.transform()` output is a single
 * structural shape (validated for real via `superRefine` above), and
 * `artifact`'s precise member is narrowed at each call site by
 * switching on `artifact_type` -- runtime correctness comes from the
 * schema, not from the static type.
 */
export type HistoryEntryDetail = z.infer<typeof historyEntryDetailSchema>;
