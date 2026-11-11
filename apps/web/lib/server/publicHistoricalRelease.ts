import { createHash } from "node:crypto";
import { closeSync, constants, fstatSync, openSync, readFileSync, realpathSync } from "node:fs";
import { isAbsolute, relative, resolve } from "node:path";
import { gunzipSync } from "node:zlib";
import {
  approvedManifestSchema,
  historicalReleaseSchema,
  interactivePreviewManifestSchema,
  interactivePreviewSchema,
  previewManifestSchema,
  type HistoricalRelease,
  type InteractivePreview,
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
): { release: HistoricalRelease | InteractivePreview; artifactSha256: string } | null {
  if (process.env.VSIGNAL_HISTORICAL_RELEASE_REVOKED === "true") return null;
  if (mode === "public" && APPROVED_PUBLICATION === null) return null;
  try {
    const artifactBytes = mode === "public"
      ? decodePublicArtifact(process.env.VSIGNAL_HISTORICAL_RELEASE_ARTIFACT_GZIP_BASE64)
      : privateBytes(process.env[ARTIFACT_PATH], 262_144);
    const manifestBytes = mode === "public"
      ? decodePublicBytes(process.env.VSIGNAL_HISTORICAL_RELEASE_MANIFEST_BASE64, 4_096)
      : privateBytes(process.env[MANIFEST_PATH], 32_768);
    const manifestJson: unknown = JSON.parse(manifestBytes.toString("utf8"));
    const previewInteractive = mode === "local_preview"
      ? interactivePreviewManifestSchema.safeParse(manifestJson) : null;
    const manifest = mode === "public"
      ? approvedManifestSchema.parse(manifestJson)
      : previewInteractive?.success ? previewInteractive.data : previewManifestSchema.parse(manifestJson);
    const artifactSha256 = digest(artifactBytes);
    if (
      manifest.source_file_sha256 !== SOURCE_FILE_SHA256 ||
      manifest.source_core_sha256 !== SOURCE_CORE_SHA256 ||
      manifest.artifact_sha256 !== artifactSha256
    ) return null;
    if (mode === "public" && APPROVED_PUBLICATION && (
      APPROVED_PUBLICATION.artifactSha256 !== artifactSha256 ||
      APPROVED_PUBLICATION.manifestSha256 !== digest(manifestBytes)
    )) return null;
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
