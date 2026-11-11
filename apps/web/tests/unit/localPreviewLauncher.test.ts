import { describe, expect, it } from "vitest";
import { spawnSync } from "node:child_process";
import { join } from "node:path";

const script = join(process.cwd(), "scripts", "start-historical-preview.mjs");
const base = {
  PATH: process.env.PATH,
  NODE_ENV: "test" as const,
  VSIGNAL_HISTORICAL_RELEASE_ARTIFACT_PATH: "/private/tmp/a13c-artifact.json",
  VSIGNAL_HISTORICAL_RELEASE_MANIFEST_PATH: "/private/tmp/a13c-manifest.json",
};

describe("local preview launcher refuses unsafe startup", () => {
  for (const [name, args, env] of [
    ["invalid port", ["0"], base],
    ["missing private path", ["3168"], { PATH: process.env.PATH, NODE_ENV: "test" }],
    ["deployment runtime", ["3168"], { ...base, VERCEL: "1" }],
    ["CI runtime", ["3168"], { ...base, CI: "true" }],
    ["conflicting authorized gate", ["3168"], { ...base, VSIGNAL_PERFORMANCE_UI_ENABLED: "true" }],
    ["conflicting public gate", ["3168"], { ...base, VSIGNAL_PUBLIC_HISTORICAL_RELEASE: "true" }],
  ] as const) {
    it(name, () => {
      const result = spawnSync(process.execPath, [script, ...args], {
        env, encoding: "utf8", timeout: 3000,
      });
      expect(result.status).toBe(1);
      expect(result.stderr).toContain("BLOCKED local historical preview startup");
      expect(result.stdout).not.toContain("Ready");
    });
  }
});
