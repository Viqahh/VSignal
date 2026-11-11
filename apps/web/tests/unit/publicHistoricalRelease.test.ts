import { afterEach, describe, expect, it } from "vitest";
import { createHash } from "node:crypto";
import { mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { historicalReleaseSchema } from "../../lib/contracts/publicHistoricalRelease";
import { readHistoricalRelease } from "../../lib/server/publicHistoricalRelease";
import {
  LOCAL_RELEASE_PREVIEW_ENV_VAR,
  PUBLIC_RELEASE_ENV_VAR,
  PERFORMANCE_SHOWCASE_ENV_VAR,
  onlyLoopbackTcpListeners,
  performanceMode,
} from "../../lib/server/performanceGate";

const original = { ...process.env };
const dirs: string[] = [];
const sha = (bytes: string) => createHash("sha256").update(bytes).digest("hex");
const rate = { value: "0.5", numerator: 1, denominator: 2, sample_size: 2, suppressed: false, suppression_reason: null };
const release = {
  schema_version: "a13c-historical-release-v1",
  release_id: "a10b5-crypto-tp1-2022-2024-v1",
  evidence_class: "HISTORICAL_SIMULATED",
  population: "risk-v0.3/TP1",
  asset_class: "CRYPTO",
  window: { start: "2022-01-01T00:00:00+00:00", end: "2025-01-01T00:00:00+00:00" },
  provenance: { aggregation_contract_version: "a10b5-full-replay-aggregation-v0.1", outcome_policy_version: "historical-outcome-policy-v0.2" },
  metrics: { tp_vs_sl: rate, resolution_rate: rate },
  warnings: [],
};

function privateFixture(artifact: unknown = release, manifestChanges: Record<string, unknown> = {}) {
  const dir = mkdtempSync(join(tmpdir(), "a13c-release-"));
  dirs.push(dir);
  const artifactPath = join(dir, "artifact.json");
  const manifestPath = join(dir, "manifest.json");
  const bytes = JSON.stringify(artifact);
  writeFileSync(artifactPath, bytes);
  writeFileSync(manifestPath, JSON.stringify({
    schema_version: "a13c-local-preview-manifest-v1",
    status: "ENGINEERING_PREVIEW",
    artifact_sha256: sha(bytes),
    source_file_sha256: "6c362468c130a0d4201b9fc8717b5b5f1b07e531131e795ef9ef5c091d912a8c",
    source_core_sha256: "bcb7d477dd09154f94e097efc4c7cdbd0039560771fd01cec5722504a0ea8973",
    ...manifestChanges,
  }));
  process.env.VSIGNAL_HISTORICAL_RELEASE_ARTIFACT_PATH = artifactPath;
  process.env.VSIGNAL_HISTORICAL_RELEASE_MANIFEST_PATH = manifestPath;
}

afterEach(() => {
  for (const key of ["VSIGNAL_HISTORICAL_RELEASE_ARTIFACT_PATH", "VSIGNAL_HISTORICAL_RELEASE_MANIFEST_PATH", "VSIGNAL_HISTORICAL_RELEASE_REVOKED", LOCAL_RELEASE_PREVIEW_ENV_VAR, PUBLIC_RELEASE_ENV_VAR, PERFORMANCE_SHOWCASE_ENV_VAR, "VERCEL", "CI"]) {
    if (original[key] === undefined) delete process.env[key];
    else process.env[key] = original[key];
  }
  for (const dir of dirs.splice(0)) rmSync(dir, { recursive: true, force: true });
});

describe("fixed historical release boundary", () => {
  it("accepts only the pinned local preview and never promotes it to public", () => {
    privateFixture();
    expect(readHistoricalRelease("local_preview")?.release).toEqual(release);
    expect(readHistoricalRelease("public")).toBeNull();
  });

  it("refuses a changed artifact, unknown field, wrong source, revocation or missing files", () => {
    privateFixture();
    writeFileSync(process.env.VSIGNAL_HISTORICAL_RELEASE_ARTIFACT_PATH!, readFileSync(process.env.VSIGNAL_HISTORICAL_RELEASE_ARTIFACT_PATH!, "utf8") + " ");
    expect(readHistoricalRelease("local_preview")).toBeNull();
    privateFixture({ ...release, private_count: 99 });
    expect(readHistoricalRelease("local_preview")).toBeNull();
    privateFixture(release, { source_core_sha256: "0".repeat(64) });
    expect(readHistoricalRelease("local_preview")).toBeNull();
    privateFixture();
    process.env.VSIGNAL_HISTORICAL_RELEASE_REVOKED = "true";
    expect(readHistoricalRelease("local_preview")).toBeNull();
    delete process.env.VSIGNAL_HISTORICAL_RELEASE_REVOKED;
    process.env.VSIGNAL_HISTORICAL_RELEASE_ARTIFACT_PATH = "/missing/a13c.json";
    expect(readHistoricalRelease("local_preview")).toBeNull();
  });

  it("refuses malformed and inconsistent published rates", () => {
    expect(historicalReleaseSchema.safeParse({ ...release, metrics: { ...release.metrics, tp_vs_sl: { ...rate, numerator: 3 } } }).success).toBe(false);
    expect(historicalReleaseSchema.safeParse({ ...release, metrics: { ...release.metrics, tp_vs_sl: { ...rate, value: "1.5" } } }).success).toBe(false);
    expect(historicalReleaseSchema.safeParse({ ...release, metrics: { ...release.metrics, tp_vs_sl: { ...rate, suppressed: true } } }).success).toBe(false);
  });

  it("keeps modes process-only and mutually exclusive", () => {
    process.env[LOCAL_RELEASE_PREVIEW_ENV_VAR] = "true";
    expect(performanceMode()).toBe("off"); // Vitest owns no loopback listener.
    process.env[PERFORMANCE_SHOWCASE_ENV_VAR] = "true";
    expect(performanceMode()).toBe("off");
    delete process.env[PERFORMANCE_SHOWCASE_ENV_VAR];
    process.env.VERCEL = "1";
    expect(performanceMode()).toBe("off");
    delete process.env.VERCEL;
    delete process.env[LOCAL_RELEASE_PREVIEW_ENV_VAR];
    process.env[PUBLIC_RELEASE_ENV_VAR] = "true";
    expect(performanceMode()).toBe("public_historical_release");
    expect(readHistoricalRelease("public")).toBeNull();
  });

  it("refuses a local preview flag declared in dotenv", () => {
    const root = mkdtempSync(join(tmpdir(), "a13c-gate-"));
    dirs.push(root);
    writeFileSync(join(root, ".env"), `${LOCAL_RELEASE_PREVIEW_ENV_VAR}=true\n`);
    process.env[LOCAL_RELEASE_PREVIEW_ENV_VAR] = "true";
    expect(performanceMode(root)).toBe("off");
  });

  it("refuses private artifact provisioning declared in dotenv", () => {
    const root = mkdtempSync(join(tmpdir(), "a13c-gate-"));
    dirs.push(root);
    writeFileSync(join(root, ".env.local"), "VSIGNAL_HISTORICAL_RELEASE_ARTIFACT_PATH=/private/tmp/example\n");
    process.env[LOCAL_RELEASE_PREVIEW_ENV_VAR] = "true";
    expect(performanceMode(root)).toBe("off");
  });

  it("rejects wildcard, IPv6, mixed and missing listener evidence", () => {
    expect(onlyLoopbackTcpListeners("p1\nf12\nn127.0.0.1:3168\n")).toBe(true);
    for (const output of ["", "p1\nf12\n", "n*:3168\n", "n0.0.0.0:3168\n", "n[::1]:3168\n", "n127.0.0.1:3168\nn*:3170\n"]) {
      expect(onlyLoopbackTcpListeners(output)).toBe(false);
    }
  });
});
