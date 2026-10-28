import { describe, expect, it } from "vitest";
import { readFileSync, readdirSync, statSync } from "node:fs";
import { join } from "node:path";

// Only real import/require statements are checked -- a documentation
// comment mirroring an engine model's path (e.g. "Mirrors
// services/engine/app/analysis/models.py") is not an import and must not
// be flagged.
const FORBIDDEN_IMPORT_LINE_PATTERNS = [
  /(?:from|require\()\s*['"][^'"]*services\/engine[^'"]*['"]/,
  /(?:from|require\()\s*['"][^'"]*(?:^|\/)research\/[^'"]*['"]/,
];

const FORBIDDEN_DIRECT_NETWORK_HOSTS = [
  "api.binance.com",
  "generativelanguage.googleapis.com",
  "googleapis.com",
];

function collectSourceFiles(dir: string, files: string[] = []): string[] {
  for (const entry of readdirSync(dir)) {
    if (entry === "node_modules" || entry === ".next") continue;
    const fullPath = join(dir, entry);
    const stat = statSync(fullPath);
    if (stat.isDirectory()) {
      collectSourceFiles(fullPath, files);
    } else if (/\.(tsx?)$/.test(entry)) {
      files.push(fullPath);
    }
  }
  return files;
}

function isClientComponent(source: string): boolean {
  return /^\s*["']use client["'];/.test(source);
}

describe("browser/server source boundaries", () => {
  const root = join(__dirname, "..", "..");
  const appFiles = collectSourceFiles(join(root, "app"));
  const componentFiles = collectSourceFiles(join(root, "components"));
  const libFiles = collectSourceFiles(join(root, "lib"));
  const allFiles = [...appFiles, ...componentFiles, ...libFiles];

  it("no frontend source file imports the engine or research packages", () => {
    const offenders: string[] = [];
    for (const file of allFiles) {
      const content = readFileSync(file, "utf-8");
      for (const line of content.split("\n")) {
        const trimmed = line.trim();
        if (trimmed.startsWith("//") || trimmed.startsWith("*") || trimmed.startsWith("/*")) continue;
        for (const pattern of FORBIDDEN_IMPORT_LINE_PATTERNS) {
          if (pattern.test(line)) offenders.push(`${file}: ${line.trim()}`);
        }
      }
    }
    expect(offenders).toEqual([]);
  });

  it("no frontend source file references a direct Binance/Gemini network host", () => {
    const offenders: string[] = [];
    for (const file of allFiles) {
      const content = readFileSync(file, "utf-8");
      for (const host of FORBIDDEN_DIRECT_NETWORK_HOSTS) {
        if (content.includes(host)) offenders.push(`${file}: ${host}`);
      }
    }
    expect(offenders).toEqual([]);
  });

  it("no Client Component imports the server-only engine-fetch module", () => {
    const offenders: string[] = [];
    for (const file of [...appFiles, ...componentFiles]) {
      const content = readFileSync(file, "utf-8");
      if (isClientComponent(content) && content.includes("lib/server/")) {
        offenders.push(file);
      }
    }
    expect(offenders).toEqual([]);
  });

  it("no client-facing source references the server-only engine base URL env var by its NEXT_PUBLIC form", () => {
    const offenders: string[] = [];
    for (const file of allFiles) {
      const content = readFileSync(file, "utf-8");
      if (content.includes("NEXT_PUBLIC_VSIGNAL_ENGINE_BASE_URL")) offenders.push(file);
    }
    expect(offenders).toEqual([]);
  });

  it("VSIGNAL_ENGINE_BASE_URL is read only from lib/server/", () => {
    const offenders: string[] = [];
    for (const file of allFiles) {
      if (file.includes(`${join("lib", "server")}`)) continue;
      const content = readFileSync(file, "utf-8");
      if (content.includes("VSIGNAL_ENGINE_BASE_URL")) offenders.push(file);
    }
    expect(offenders).toEqual([]);
  });

  it("GEMINI_API_KEY is never referenced anywhere in the frontend", () => {
    const offenders: string[] = [];
    for (const file of allFiles) {
      const content = readFileSync(file, "utf-8");
      if (content.includes("GEMINI_API_KEY")) offenders.push(file);
    }
    expect(offenders).toEqual([]);
  });

  /**
   * A12C: the Performance surface's exposure boundary, asserted
   * structurally rather than trusted.
   */
  it("exposes no public performance proxy route", () => {
    // A same-origin JSON proxy would make sealed forward evidence
    // browser-callable, which is exactly the exposure the A12A review
    // declined to authorize. The page reads the engine server-side
    // instead, so no route may exist here.
    const routes = appFiles.filter((file) =>
      file.includes(join("app", "api", "performance")),
    );
    expect(routes).toEqual([]);
  });

  it("reads the performance gate only from lib/server/", () => {
    const offenders: string[] = [];
    for (const file of allFiles) {
      if (file.includes(`${join("lib", "server")}`)) continue;
      const content = readFileSync(file, "utf-8");
      if (content.includes("VSIGNAL_PERFORMANCE_UI_ENABLED")) offenders.push(file);
    }
    expect(offenders).toEqual([]);
  });

  it("never exposes the performance gate in its NEXT_PUBLIC form", () => {
    const offenders: string[] = [];
    for (const file of allFiles) {
      const content = readFileSync(file, "utf-8");
      if (content.includes("NEXT_PUBLIC_VSIGNAL_PERFORMANCE")) offenders.push(file);
    }
    expect(offenders).toEqual([]);
  });

  it("no Client Component imports the server-only performance evidence reader", () => {
    const offenders: string[] = [];
    for (const file of [...appFiles, ...componentFiles]) {
      const content = readFileSync(file, "utf-8");
      if (isClientComponent(content) && content.includes("performanceEvidence")) {
        offenders.push(file);
      }
    }
    expect(offenders).toEqual([]);
  });
});
