import { z } from "zod";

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
