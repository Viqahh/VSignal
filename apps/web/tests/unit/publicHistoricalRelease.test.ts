import { afterEach, describe, expect, it } from "vitest";
import { createHash } from "node:crypto";
import { mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { gzipSync } from "node:zlib";
import { historicalReleaseSchema, interactivePublicationManifestSchema, interactiveSliceIds, type InteractivePreview } from "../../lib/contracts/publicHistoricalRelease";
import { decodePublicArtifact, decodePublicBytes, projectPublicRelease, publicSliceResponse, readHistoricalRelease, verifyPublicReleaseBytes, withinPublicProvisioningBudget } from "../../lib/server/publicHistoricalRelease";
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

function interactiveFixture() {
  const dir = mkdtempSync(join(tmpdir(), "a13c-interactive-"));
  dirs.push(dir);
  const artifactPath = join(dir, "artifact.json");
  const manifestPath = join(dir, "manifest.json");
  const historicalRate = { ...rate, min_required: null };
  const slices = interactiveSliceIds.map(([population, dimension]) => ({
    evidence_class: "HISTORICAL_SIMULATED", population, dimension, asset_class: null,
    window: release.window,
    provenance: {
      report_hash: "bcb7d477dd09154f94e097efc4c7cdbd0039560771fd01cec5722504a0ea8973",
      report_file_sha256: "6c362468c130a0d4201b9fc8717b5b5f1b07e531131e795ef9ef5c091d912a8c",
      dataset_version: "fixture-only", ...release.provenance,
    },
    metrics: null, context_counts: null, candidate_counts: null, target_counts: null,
    breakdowns: [{ key: "FIXTURE", metrics: {
      ...(dimension === "instrument" ? { signal_coverage: historicalRate } : {}),
      tp_vs_sl: historicalRate, resolution_rate: historicalRate,
      expired_rate: historicalRate, ambiguous_rate: historicalRate,
    }, candidate_counts: null, target_counts: {
      tp_hit: 1, sl_hit: 1, expired: 1, ambiguous: 1, insufficient_data: 0, open: 0,
    }, warnings: [] }],
    warnings: [],
  }));
  const artifact = { schema_version: "a13c-historical-interactive-v2", release_id: "a10b5-historical-interactive-2022-2024-v2", slices };
  const bytes = JSON.stringify(artifact);
  const manifest = {
    schema_version: "a13c-interactive-preview-manifest-v2", status: "ENGINEERING_PREVIEW",
    artifact_sha256: sha(bytes),
    source_file_sha256: "6c362468c130a0d4201b9fc8717b5b5f1b07e531131e795ef9ef5c091d912a8c",
    source_core_sha256: "bcb7d477dd09154f94e097efc4c7cdbd0039560771fd01cec5722504a0ea8973",
    cells: slices.map((slice) => ({ population: slice.population, dimension: slice.dimension, key: "FIXTURE" })),
  };
  writeFileSync(artifactPath, bytes);
  writeFileSync(manifestPath, JSON.stringify(manifest));
  process.env.VSIGNAL_HISTORICAL_RELEASE_ARTIFACT_PATH = artifactPath;
  process.env.VSIGNAL_HISTORICAL_RELEASE_MANIFEST_PATH = manifestPath;
  return { artifact, manifest, artifactPath, manifestPath };
}

afterEach(() => {
  for (const key of ["VSIGNAL_HISTORICAL_RELEASE_ARTIFACT_PATH", "VSIGNAL_HISTORICAL_RELEASE_MANIFEST_PATH", "VSIGNAL_HISTORICAL_RELEASE_ARTIFACT_GZIP_BASE64", "VSIGNAL_HISTORICAL_RELEASE_MANIFEST_BASE64", "VSIGNAL_HISTORICAL_RELEASE_REVOKED", LOCAL_RELEASE_PREVIEW_ENV_VAR, PUBLIC_RELEASE_ENV_VAR, PERFORMANCE_SHOWCASE_ENV_VAR, "VERCEL", "CI"]) {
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

  it("accepts only exact finite preview cells and never publishes them", () => {
    const { artifact, manifest, artifactPath, manifestPath } = interactiveFixture();
    expect(readHistoricalRelease("local_preview")?.release).toEqual(artifact);
    expect(readHistoricalRelease("public")).toBeNull();
    writeFileSync(manifestPath, JSON.stringify({ ...manifest, cells: manifest.cells.slice(1) }));
    expect(readHistoricalRelease("local_preview")).toBeNull();
    writeFileSync(manifestPath, JSON.stringify(manifest));
    const injected = JSON.stringify({ ...artifact, slices: artifact.slices.map((slice, index) => index === 0 ? { ...slice, secret: 1 } : slice) });
    writeFileSync(artifactPath, injected);
    writeFileSync(manifestPath, JSON.stringify({ ...manifest, artifact_sha256: sha(injected) }));
    expect(readHistoricalRelease("local_preview")).toBeNull();
  });

  it("refuses missing, corrupt, revoked and reordered interactive releases", () => {
    const { artifact, manifest, artifactPath, manifestPath } = interactiveFixture();
    process.env.VSIGNAL_HISTORICAL_RELEASE_REVOKED = "true";
    expect(readHistoricalRelease("local_preview")).toBeNull();
    delete process.env.VSIGNAL_HISTORICAL_RELEASE_REVOKED;
    writeFileSync(artifactPath, JSON.stringify({ ...artifact, slices: [...artifact.slices].reverse() }));
    const changed = readFileSync(artifactPath);
    writeFileSync(manifestPath, JSON.stringify({ ...manifest, artifact_sha256: sha(changed.toString()) }));
    expect(readHistoricalRelease("local_preview")).toBeNull();
    rmSync(artifactPath);
    expect(readHistoricalRelease("local_preview")).toBeNull();
  });

  it("defines a separate strict publication manifest but refuses it without approval", () => {
    const { manifest } = interactiveFixture();
    const { cells: _previewCells, ...shared } = manifest;
    void _previewCells;
    const approved = { ...shared, schema_version: "a13c-interactive-publication-manifest-v2",
      status: "APPROVED", approved_cells: [{ ...manifest.cells[0], fields: ["window", "policy_versions", "tp_vs_sl", "resolution_rate", "warnings"] }],
      rights_evidence_id: "fixture", product_approval_id: "fixture", security_approval_id: "fixture",
      release_authorization_id: "fixture", revocation_contact: "fixture" };
    expect(interactivePublicationManifestSchema.safeParse(approved).success).toBe(true);
    expect(interactivePublicationManifestSchema.safeParse({ ...approved, unapproved_field: true }).success).toBe(false);
    expect(readHistoricalRelease("public")).toBeNull(); // code pin remains absent
  });

  it("projects only listed fields and verifies two independent publication hashes", () => {
    const { artifact, manifest } = interactiveFixture();
    const fields = ["window", "policy_versions", "tp_vs_sl", "resolution_rate", "warnings"];
    const cells = [{ ...manifest.cells[0], fields }];
    const publicArtifact = projectPublicRelease(artifact as unknown as InteractivePreview,
      "a13c-historical-public-fixture", cells);
    expect(publicArtifact.slices).toHaveLength(1);
    expect(publicArtifact.slices[0].breakdowns).toHaveLength(1);
    const row = publicArtifact.slices[0].breakdowns[0];
    expect(row.metrics.tp_vs_sl).toEqual(artifact.slices[0].breakdowns[0].metrics.tp_vs_sl);
    expect(row.metrics.resolution_rate).toEqual(artifact.slices[0].breakdowns[0].metrics.resolution_rate);
    const withCoverage = projectPublicRelease(artifact as unknown as InteractivePreview,
      "a13c-historical-public-fixture-coverage",
      [{ ...cells[0], fields: [...fields, "signal_coverage"] }]);
    expect(withCoverage.slices[0].breakdowns[0].metrics.signal_coverage)
      .toEqual(artifact.slices[0].breakdowns[0].metrics.signal_coverage);
    expect("target_counts" in row).toBe(false);
    expect(JSON.stringify(publicArtifact)).not.toMatch(/report_hash|report_file_sha256|dataset_version|candidate_counts|source_path|FIXTURE_PRIVATE/);
    expect(publicSliceResponse(publicArtifact.slices[0]).provenance.report_hash).toBe("");
    const artifactBytes = Buffer.from(JSON.stringify(publicArtifact));
    const { cells: _previewCells, ...shared } = manifest;
    void _previewCells;
    const publicationManifest = {
      ...shared, schema_version: "a13c-interactive-publication-manifest-v2", status: "APPROVED",
      artifact_sha256: sha(artifactBytes.toString()), approved_cells: cells,
      rights_evidence_id: "fixture", product_approval_id: "fixture", security_approval_id: "fixture",
      release_authorization_id: "fixture", revocation_contact: "fixture",
    };
    const manifestBytes = Buffer.from(JSON.stringify(publicationManifest));
    const pin = { artifactSha256: sha(artifactBytes.toString()), manifestSha256: sha(manifestBytes.toString()) };
    expect(verifyPublicReleaseBytes(artifactBytes, manifestBytes, pin)?.release).toEqual(publicArtifact);
    expect(verifyPublicReleaseBytes(Buffer.concat([artifactBytes, Buffer.from(" ")]), manifestBytes, pin)).toBeNull();
    expect(verifyPublicReleaseBytes(artifactBytes, manifestBytes, { ...pin, manifestSha256: "0".repeat(64) })).toBeNull();
    const missingApproval = Buffer.from(JSON.stringify({ ...publicationManifest, approved_cells: [] }));
    expect(verifyPublicReleaseBytes(artifactBytes, missingApproval, { ...pin, manifestSha256: sha(missingApproval.toString()) })).toBeNull();
    const unknownCell = Buffer.from(JSON.stringify({ ...publicationManifest, approved_cells: [{ ...cells[0], key: "UNKNOWN" }] }));
    expect(verifyPublicReleaseBytes(artifactBytes, unknownCell, { ...pin, manifestSha256: sha(unknownCell.toString()) })).toBeNull();
    const omittedField = Buffer.from(JSON.stringify({ ...publicationManifest,
      approved_cells: [{ ...cells[0], fields: fields.filter((field) => field !== "warnings") }] }));
    expect(verifyPublicReleaseBytes(artifactBytes, omittedField,
      { ...pin, manifestSha256: sha(omittedField.toString()) })).toBeNull();
    const wrongSource = Buffer.from(JSON.stringify({ ...publicationManifest, source_core_sha256: "0".repeat(64) }));
    expect(verifyPublicReleaseBytes(artifactBytes, wrongSource,
      { ...pin, manifestSha256: sha(wrongSource.toString()) })).toBeNull();
    const revoked = Buffer.from(JSON.stringify({ ...publicationManifest, status: "REVOKED" }));
    expect(verifyPublicReleaseBytes(artifactBytes, revoked,
      { ...pin, manifestSha256: sha(revoked.toString()) })).toBeNull();
    const injected = Buffer.from(JSON.stringify({ ...publicArtifact, secret: "fixture" }));
    expect(verifyPublicReleaseBytes(injected, manifestBytes, { ...pin, artifactSha256: sha(injected.toString()) })).toBeNull();
    expect(verifyPublicReleaseBytes(Buffer.alloc(0), manifestBytes, pin)).toBeNull();
    expect(() => projectPublicRelease(artifact as unknown as InteractivePreview,
      "a13c-historical-public-fixture", [{ ...cells[0], key: "UNKNOWN" }])).toThrow();
  });

  it("decodes only bounded canonical server-only provisioning bytes", () => {
    expect(decodePublicBytes(Buffer.from("fixture").toString("base64"), 16).toString()).toBe("fixture");
    for (const encoded of [undefined, "", "###", "Zml4dHVyZQ", "Zml4dHVyZQ== "]) {
      expect(() => decodePublicBytes(encoded, 16)).toThrow();
    }
    expect(() => decodePublicBytes(Buffer.from("fixture").toString("base64"), 2)).toThrow();
    const compressed = gzipSync(Buffer.from("fixture"));
    expect(decodePublicArtifact(compressed.toString("base64")).toString()).toBe("fixture");
    expect(() => decodePublicArtifact(Buffer.from("fixture").toString("base64"))).toThrow();
    expect(() => decodePublicArtifact(gzipSync(Buffer.alloc(262_145)).toString("base64"))).toThrow();
    expect(withinPublicProvisioningBudget(compressed.toString("base64"), "manifest")).toBe(true);
    expect(withinPublicProvisioningBudget("x".repeat(32_768), "manifest")).toBe(false);
    interactiveFixture();
    process.env.VSIGNAL_HISTORICAL_RELEASE_ARTIFACT_GZIP_BASE64 = compressed.toString("base64");
    process.env.VSIGNAL_HISTORICAL_RELEASE_MANIFEST_BASE64 = Buffer.from("fixture").toString("base64");
    expect(readHistoricalRelease("public")).toBeNull();
  });
});
