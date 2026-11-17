import { z } from "zod";
import type { HistoricalAnalyticsResponse } from "./performance";

const sha256 = z.string().regex(/^[0-9a-f]{64}$/);

const rate = z.object({
  value: z.string().regex(/^(?:0(?:\.\d+)?|1(?:\.0+)?|0E-\d+)$/).nullable(),
  numerator: z.number().int().nonnegative(),
  denominator: z.number().int().nonnegative(),
  sample_size: z.number().int().nonnegative(),
  suppressed: z.boolean(),
  suppression_reason: z.literal("ZERO_DENOMINATOR").nullable(),
}).strict().refine((value) =>
  value.sample_size === value.denominator &&
  value.numerator <= value.denominator &&
  value.suppressed === (value.value === null) &&
  value.suppressed === (value.suppression_reason !== null),
  "invalid published rate",
);

export const historicalReleaseSchema = z.object({
  schema_version: z.literal("a13c-historical-release-v1"),
  release_id: z.literal("a10b5-crypto-tp1-2022-2024-v1"),
  evidence_class: z.literal("HISTORICAL_SIMULATED"),
  population: z.literal("risk-v0.3/TP1"),
  asset_class: z.literal("CRYPTO"),
  window: z.object({
    start: z.literal("2022-01-01T00:00:00+00:00"),
    end: z.literal("2025-01-01T00:00:00+00:00"),
  }).strict(),
  provenance: z.object({
    aggregation_contract_version: z.literal("a10b5-full-replay-aggregation-v0.1"),
    outcome_policy_version: z.literal("historical-outcome-policy-v0.2"),
  }).strict(),
  metrics: z.object({ tp_vs_sl: rate, resolution_rate: rate }).strict(),
  warnings: z.array(z.enum(["LOW_SAMPLE", "INSUFFICIENT_RESOLUTION"])).max(2)
    .refine((values) => new Set(values).size === values.length),
}).strict();

export type HistoricalRelease = z.infer<typeof historicalReleaseSchema>;

export const previewManifestSchema = z.object({
  schema_version: z.literal("a13c-local-preview-manifest-v1"),
  status: z.literal("ENGINEERING_PREVIEW"),
  artifact_sha256: sha256,
  source_file_sha256: sha256,
  source_core_sha256: sha256,
}).strict();

export const approvedManifestSchema = z.object({
  schema_version: z.literal("a13c-publication-manifest-v1"),
  status: z.literal("APPROVED"),
  artifact_sha256: sha256,
  source_file_sha256: sha256,
  source_core_sha256: sha256,
  rights_evidence_id: z.string().min(1).max(128),
  product_approval_id: z.string().min(1).max(128),
  security_approval_id: z.string().min(1).max(128),
  release_authorization_id: z.string().min(1).max(128),
  revocation_contact: z.string().min(1).max(128),
}).strict();

// The expanded artifact is a private engineering preview until a separately
// approved manifest and exact code-pinned hashes exist for selected cells.
export const interactiveSliceIds = [
  ["risk-v0.3/TP1", "instrument"], ["risk-v0.3/TP1", "timeframe"],
  ["risk-v0.3/TP2", "instrument"], ["risk-v0.3/TP2", "timeframe"],
  ["risk-v0.3/TP3", "instrument"], ["risk-v0.3/TP3", "timeframe"],
  ["CROSS_ASSET_PRIMARY_TARGET/PRIMARY", "instrument"],
  ["CROSS_ASSET_PRIMARY_TARGET/PRIMARY", "timeframe"],
] as const;

const interactiveRate = z.object({
  value: z.string().regex(/^(?:0(?:\.\d+)?|1(?:\.0+)?|0E-\d+)$/).nullable(),
  numerator: z.number().int().nonnegative(),
  denominator: z.number().int().nonnegative(),
  sample_size: z.number().int().nonnegative(),
  suppressed: z.boolean(),
  suppression_reason: z.literal("ZERO_DENOMINATOR").nullable(),
  min_required: z.null(),
}).strict().refine((value) =>
  value.sample_size === value.denominator &&
  value.numerator <= value.denominator &&
  value.suppressed === (value.value === null) &&
  value.suppressed === (value.suppression_reason !== null),
  "invalid historical rate",
);
const interactiveWarning = z.enum([
  "LOW_SAMPLE", "INSUFFICIENT_RESOLUTION", "COVERAGE_FUNNEL_NOTE", "BY_DESIGN_ZERO_ELIGIBLE",
]);
const interactiveMetrics = z.object({
  signal_coverage: interactiveRate.optional(),
  tp_vs_sl: interactiveRate.optional(),
  resolution_rate: interactiveRate.optional(),
  expired_rate: interactiveRate.optional(),
  ambiguous_rate: interactiveRate.optional(),
}).strict().refine((metrics) => {
  const present = [metrics.tp_vs_sl, metrics.resolution_rate, metrics.expired_rate, metrics.ambiguous_rate].filter(Boolean).length;
  return (present === 0 || present === 4) && (present > 0 || !!metrics.signal_coverage);
}, "partial historical metrics");
const targetCounts = z.object({
  tp_hit: z.number().int().nonnegative(), sl_hit: z.number().int().nonnegative(),
  expired: z.number().int().nonnegative(), ambiguous: z.number().int().nonnegative(),
  insufficient_data: z.number().int().nonnegative(), open: z.number().int().nonnegative(),
}).strict();
const interactiveWindow = z.object({
  start: z.literal("2022-01-01T00:00:00+00:00"),
  end: z.literal("2025-01-01T00:00:00+00:00"),
}).strict();
const interactiveSlice = z.object({
  evidence_class: z.literal("HISTORICAL_SIMULATED"),
  population: z.enum(["risk-v0.3/TP1", "risk-v0.3/TP2", "risk-v0.3/TP3", "CROSS_ASSET_PRIMARY_TARGET/PRIMARY"]),
  dimension: z.enum(["instrument", "timeframe"]),
  asset_class: z.null(),
  window: interactiveWindow,
  provenance: z.object({
    report_hash: sha256, report_file_sha256: sha256,
    dataset_version: z.string().min(1),
    aggregation_contract_version: z.literal("a10b5-full-replay-aggregation-v0.1"),
    outcome_policy_version: z.literal("historical-outcome-policy-v0.2"),
  }).strict(),
  metrics: z.null(), context_counts: z.null(), candidate_counts: z.null(), target_counts: z.null(),
  breakdowns: z.array(z.object({
    key: z.string().min(1).max(128),
    metrics: interactiveMetrics,
    candidate_counts: z.null(),
    target_counts: targetCounts.nullable(),
    warnings: z.array(interactiveWarning),
  }).strict()).min(1),
  warnings: z.array(interactiveWarning),
}).strict().refine((slice) => new Set(slice.breakdowns.map((row) => row.key)).size === slice.breakdowns.length, "duplicate historical row");

export const interactivePreviewSchema = z.object({
  schema_version: z.literal("a13c-historical-interactive-v2"),
  release_id: z.literal("a10b5-historical-interactive-2022-2024-v2"),
  slices: z.array(interactiveSlice).length(interactiveSliceIds.length),
}).strict().refine((release) => release.slices.every((slice, index) =>
  slice.population === interactiveSliceIds[index][0] && slice.dimension === interactiveSliceIds[index][1]
), "unexpected historical slice");

export type InteractivePreview = Omit<z.infer<typeof interactivePreviewSchema>, "slices"> & {
  slices: HistoricalAnalyticsResponse[];
};

const cell = z.object({
  population: z.enum(["risk-v0.3/TP1", "risk-v0.3/TP2", "risk-v0.3/TP3", "CROSS_ASSET_PRIMARY_TARGET/PRIMARY"]),
  dimension: z.enum(["instrument", "timeframe"]),
  key: z.string().min(1).max(128),
}).strict();

export const publicFieldIds = [
  "window", "policy_versions", "tp_vs_sl", "resolution_rate", "warnings",
  "signal_coverage", "expired_rate", "ambiguous_rate",
] as const;
const publicField = z.enum(publicFieldIds);
const approvedCell = cell.extend({
  fields: z.array(publicField).min(5).max(publicFieldIds.length)
    .refine((fields) => new Set(fields).size === fields.length),
}).strict();

const publicMetrics = z.object({
  tp_vs_sl: interactiveRate,
  resolution_rate: interactiveRate,
  signal_coverage: interactiveRate.optional(),
  expired_rate: interactiveRate.optional(),
  ambiguous_rate: interactiveRate.optional(),
}).strict();
const publicSlice = z.object({
  evidence_class: z.literal("HISTORICAL_SIMULATED"),
  population: cell.shape.population,
  dimension: cell.shape.dimension,
  window: interactiveWindow,
  provenance: z.object({
    aggregation_contract_version: z.literal("a10b5-full-replay-aggregation-v0.1"),
    outcome_policy_version: z.literal("historical-outcome-policy-v0.2"),
  }).strict(),
  breakdowns: z.array(z.object({
    key: cell.shape.key,
    metrics: publicMetrics,
    warnings: z.array(interactiveWarning),
  }).strict()).min(1),
}).strict().refine((slice) => new Set(slice.breakdowns.map((row) => row.key)).size === slice.breakdowns.length);

/** Public bytes omit report hashes, dataset version, paths and all unapproved rows. */
export const interactivePublicReleaseSchema = z.object({
  schema_version: z.literal("a13c-historical-public-v2"),
  release_id: z.string().regex(/^a13c-historical-public-[a-z0-9-]{1,64}$/),
  slices: z.array(publicSlice).min(1).max(interactiveSliceIds.length),
}).strict().refine((release) => {
  const ids = release.slices.map((slice) => `${slice.population}|${slice.dimension}`);
  return new Set(ids).size === ids.length && ids.every((id) => interactiveSliceIds.some(([p, d]) => id === `${p}|${d}`));
});
export type InteractivePublicRelease = z.infer<typeof interactivePublicReleaseSchema>;

export function publicRowFields(row: InteractivePublicRelease["slices"][number]["breakdowns"][number]) {
  return publicFieldIds.filter((field) =>
    field === "window" || field === "policy_versions" || field === "warnings" ||
    field in row.metrics,
  );
}

export const interactivePreviewManifestSchema = z.object({
  schema_version: z.literal("a13c-interactive-preview-manifest-v2"),
  status: z.literal("ENGINEERING_PREVIEW"),
  artifact_sha256: sha256,
  source_file_sha256: sha256,
  source_core_sha256: sha256,
  cells: z.array(cell).min(1).max(256),
}).strict();

export const interactivePublicationManifestSchema = z.object({
  schema_version: z.literal("a13c-interactive-publication-manifest-v2"),
  status: z.literal("APPROVED"),
  artifact_sha256: sha256,
  source_file_sha256: sha256,
  source_core_sha256: sha256,
  approved_cells: z.array(approvedCell).min(1).max(46),
  rights_evidence_id: z.string().min(1).max(128),
  product_approval_id: z.string().min(1).max(128),
  security_approval_id: z.string().min(1).max(128),
  release_authorization_id: z.string().min(1).max(128),
  revocation_contact: z.string().min(1).max(128),
}).strict();
