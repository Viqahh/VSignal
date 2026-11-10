import { createHash } from "node:crypto";
import { closeSync, constants, fstatSync, openSync, readFileSync, realpathSync } from "node:fs";
import { isAbsolute, relative, resolve } from "node:path";
import {
  approvedManifestSchema,
  historicalReleaseSchema,
  previewManifestSchema,
  type HistoricalRelease,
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
): { release: HistoricalRelease; artifactSha256: string } | null {
  if (process.env.VSIGNAL_HISTORICAL_RELEASE_REVOKED === "true") return null;
  if (mode === "public" && APPROVED_PUBLICATION === null) return null;
  try {
    const artifactBytes = privateBytes(process.env[ARTIFACT_PATH], 16_384);
    const manifestBytes = privateBytes(process.env[MANIFEST_PATH], 4_096);
    const manifestJson: unknown = JSON.parse(manifestBytes.toString("utf8"));
    const manifest = mode === "local_preview"
      ? previewManifestSchema.parse(manifestJson)
      : approvedManifestSchema.parse(manifestJson);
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
    return {
      release: historicalReleaseSchema.parse(JSON.parse(artifactBytes.toString("utf8"))),
      artifactSha256,
    };
  } catch {
    return null;
  }
}
