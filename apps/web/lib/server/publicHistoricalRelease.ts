import { createHash } from "node:crypto";
import { closeSync, constants, fstatSync, openSync, readFileSync, realpathSync } from "node:fs";
import { isAbsolute, relative, resolve } from "node:path";
import { gunzipSync } from "node:zlib";
import type { HistoricalAnalyticsResponse } from "../contracts/performance";
import {
  approvedManifestSchema,
  historicalReleaseSchema,
  interactivePublicationManifestSchema,
  interactivePublicReleaseSchema,
  interactivePreviewManifestSchema,
  interactivePreviewSchema,
  previewManifestSchema,
  type HistoricalRelease,
  type InteractivePublicRelease,
  type InteractivePreview,
  publicRowFields,
} from "../contracts/publicHistoricalRelease";

const SOURCE_FILE_SHA256 = "6c362468c130a0d4201b9fc8717b5b5f1b07e531131e795ef9ef5c091d912a8c";
const SOURCE_CORE_SHA256 = "bcb7d477dd09154f94e097efc4c7cdbd0039560771fd01cec5722504a0ea8973";
const ARTIFACT_PATH = "VSIGNAL_HISTORICAL_RELEASE_ARTIFACT_PATH";
const MANIFEST_PATH = "VSIGNAL_HISTORICAL_RELEASE_MANIFEST_PATH";

// A later, separately approved commit must pin both exact hashes. No environment
// variable or self-declared manifest can turn this engineering preview public.
const APPROVED_PUBLICATION: {
  artifactSha256: string;
  manifestSha256: string;
} | null = null;

function digest(bytes: Buffer): string {
  return createHash("sha256").update(bytes).digest("hex");
}

export function projectPublicRelease(
  privateRelease: InteractivePreview,
  releaseId: string,
  cells: { population: string; dimension: string; key: string; fields: string[] }[],
): InteractivePublicRelease {
  const source = interactivePreviewSchema.parse(privateRelease);
  if (source.slices.some((slice) => slice.provenance.report_file_sha256 !== SOURCE_FILE_SHA256 ||
    slice.provenance.report_hash !== SOURCE_CORE_SHA256)) throw Error("unavailable");
  const selected = new Set(cells.map((cell) => JSON.stringify([cell.population, cell.dimension, cell.key])));
  if (!cells.length || selected.size !== cells.length) throw Error("unavailable");
  const slices = source.slices.map((slice) => ({
    evidence_class: slice.evidence_class,
    population: slice.population,
    dimension: slice.dimension,
    window: slice.window,
    provenance: {
      aggregation_contract_version: slice.provenance.aggregation_contract_version,
      outcome_policy_version: slice.provenance.outcome_policy_version,
    },
    breakdowns: slice.breakdowns.filter((row) => selected.has(JSON.stringify([slice.population, slice.dimension, row.key])))
      .map((row) => {
        const approval = cells.find((cell) => cell.population === slice.population &&
          cell.dimension === slice.dimension && cell.key === row.key)!;
        const metrics = Object.fromEntries(Object.entries(row.metrics).filter(([field]) => approval.fields.includes(field)));
        const projected = {
          key: row.key, metrics, warnings: row.warnings,
        };
        if (publicRowFields(projected as InteractivePublicRelease["slices"][number]["breakdowns"][number]).join() !== approval.fields.join()) throw Error("unavailable");
        return projected;
      }),
  })).filter((slice) => slice.breakdowns.length > 0);
  if (slices.flatMap((slice) => slice.breakdowns).length !== cells.length) throw Error("unavailable");
  return interactivePublicReleaseSchema.parse({ schema_version: "a13c-historical-public-v2", release_id: releaseId, slices });
}

export function verifyPublicReleaseBytes(
  artifactBytes: Buffer,
  manifestBytes: Buffer,
  pin: { artifactSha256: string; manifestSha256: string },
): { release: HistoricalRelease | InteractivePublicRelease; artifactSha256: string } | null {
  try {
    const artifactSha256 = digest(artifactBytes);
    if (artifactSha256 !== pin.artifactSha256 || digest(manifestBytes) !== pin.manifestSha256) return null;
    const manifestJson: unknown = JSON.parse(manifestBytes.toString("utf8"));
    const artifactJson: unknown = JSON.parse(artifactBytes.toString("utf8"));
    const interactive = interactivePublicationManifestSchema.safeParse(manifestJson);
    const manifest = interactive.success ? interactive.data : approvedManifestSchema.parse(manifestJson);
    if (manifest.source_file_sha256 !== SOURCE_FILE_SHA256 ||
      manifest.source_core_sha256 !== SOURCE_CORE_SHA256 ||
      manifest.artifact_sha256 !== artifactSha256) return null;
    if (!interactive.success) return { release: historicalReleaseSchema.parse(artifactJson), artifactSha256 };
    const release = interactivePublicReleaseSchema.parse(artifactJson);
    const actual = release.slices.flatMap((slice) => slice.breakdowns.map((row) => ({
      population: slice.population, dimension: slice.dimension, key: row.key, fields: publicRowFields(row),
    })));
    if (JSON.stringify(actual) !== JSON.stringify(interactive.data.approved_cells)) return null;
    return { release, artifactSha256 };
  } catch {
    return null;
  }
}

export function publicSliceResponse(slice: InteractivePublicRelease["slices"][number]): HistoricalAnalyticsResponse {
  return {
    evidence_class: slice.evidence_class, population: slice.population,
    dimension: slice.dimension, asset_class: null, window: slice.window,
    provenance: {
      report_hash: "", report_file_sha256: "", dataset_version: "",
      aggregation_contract_version: slice.provenance.aggregation_contract_version,
      outcome_policy_version: slice.provenance.outcome_policy_version,
    },
    metrics: null, context_counts: null, candidate_counts: null, target_counts: null,
    breakdowns: slice.breakdowns.map((row) => ({ ...row, candidate_counts: null, target_counts: null })),
    warnings: [...new Set(slice.breakdowns.flatMap((row) => row.warnings))],
  };
}

/** Server-only Vercel provisioning for a later approved, pinned finite release. */
export function decodePublicBytes(encoded: string | undefined, maxBytes: number): Buffer {
  if (!encoded || !/^(?:[A-Za-z0-9+/]{4})*(?:[A-Za-z0-9+/]{2}==|[A-Za-z0-9+/]{3}=)?$/.test(encoded)) throw Error("unavailable");
  const bytes = Buffer.from(encoded, "base64");
  if (!bytes.length || bytes.length > maxBytes || bytes.toString("base64") !== encoded) throw Error("unavailable");
  return bytes;
}

export function decodePublicArtifact(encoded: string | undefined): Buffer {
  try {
    return gunzipSync(decodePublicBytes(encoded, 64_000), { maxOutputLength: 262_144 });
  } catch {
    throw Error("unavailable");
  }
}

export function withinPublicProvisioningBudget(artifact: string | undefined, manifest: string | undefined): boolean {
  return !!artifact && !!manifest && artifact.length + manifest.length <= 32_768;
}

function privateBytes(path: string | undefined, maxBytes: number): Buffer {
  if (!path || !isAbsolute(path) || path.includes("://")) throw Error("unavailable");
  const actual = realpathSync(path);
  const repo = resolve(process.cwd(), "../..");
  const inside = relative(repo, actual);
  if (inside === "" || (inside !== ".." && !inside.startsWith("../") && !isAbsolute(inside))) {
    throw Error("unavailable");
  }
  const fd = openSync(path, constants.O_RDONLY | constants.O_NOFOLLOW);
  try {
    const stat = fstatSync(fd);
    if (!stat.isFile() || stat.size === 0 || stat.size > maxBytes) throw Error("unavailable");
    return readFileSync(fd);
  } finally {
    closeSync(fd);
  }
}

/** Reads only finite private files. All errors become absence, never browser copy. */
export function readHistoricalRelease(
  mode: "local_preview" | "public",
): { release: HistoricalRelease | InteractivePreview | InteractivePublicRelease; artifactSha256: string } | null {
  if (process.env.VSIGNAL_HISTORICAL_RELEASE_REVOKED === "true") return null;
  if (mode === "public" && APPROVED_PUBLICATION === null) return null;
  try {
    const encodedArtifact = process.env.VSIGNAL_HISTORICAL_RELEASE_ARTIFACT_GZIP_BASE64;
    const encodedManifest = process.env.VSIGNAL_HISTORICAL_RELEASE_MANIFEST_BASE64;
    if (mode === "public" && !withinPublicProvisioningBudget(encodedArtifact, encodedManifest)) return null;
    const artifactBytes = mode === "public"
      ? decodePublicArtifact(encodedArtifact)
      : privateBytes(process.env[ARTIFACT_PATH], 262_144);
    const manifestBytes = mode === "public"
      ? decodePublicBytes(encodedManifest, 16_384)
      : privateBytes(process.env[MANIFEST_PATH], 32_768);
    if (mode === "public") return verifyPublicReleaseBytes(artifactBytes, manifestBytes, APPROVED_PUBLICATION!);
    const manifestJson: unknown = JSON.parse(manifestBytes.toString("utf8"));
    const previewInteractive = mode === "local_preview"
      ? interactivePreviewManifestSchema.safeParse(manifestJson) : null;
    const manifest = previewInteractive?.success ? previewInteractive.data : previewManifestSchema.parse(manifestJson);
    const artifactSha256 = digest(artifactBytes);
    if (
      manifest.source_file_sha256 !== SOURCE_FILE_SHA256 ||
      manifest.source_core_sha256 !== SOURCE_CORE_SHA256 ||
      manifest.artifact_sha256 !== artifactSha256
    ) return null;
    const artifactJson: unknown = JSON.parse(artifactBytes.toString("utf8"));
    if (previewInteractive?.success) {
      const release = interactivePreviewSchema.parse(artifactJson) as InteractivePreview;
      const cells = release.slices.flatMap((slice) => slice.breakdowns.map((row) => ({
        population: slice.population, dimension: slice.dimension, key: row.key,
      })));
      if (release.slices.some((slice) => slice.provenance.report_file_sha256 !== SOURCE_FILE_SHA256 ||
        slice.provenance.report_hash !== SOURCE_CORE_SHA256)) return null;
      if (cells.length !== previewInteractive.data.cells.length ||
        cells.some((cell, index) => cell.population !== previewInteractive.data.cells[index].population ||
          cell.dimension !== previewInteractive.data.cells[index].dimension ||
          cell.key !== previewInteractive.data.cells[index].key)) return null;
      return { release, artifactSha256 };
    }
    return { release: historicalReleaseSchema.parse(artifactJson), artifactSha256 };
  } catch {
    return null;
  }
}
