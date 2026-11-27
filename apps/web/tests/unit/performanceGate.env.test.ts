import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { mkdtempSync, rmSync, writeFileSync, chmodSync, mkdirSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { createRequire } from "node:module";
import {
  PERFORMANCE_SHOWCASE_ENV_VAR,
  PERFORMANCE_UI_GATE_ENV_VAR,
  gateProvenance,
  isPerformanceUiEnabled,
  performanceMode,
} from "../../lib/server/performanceGate";

/**
 * The `.env` provenance regression, against the **real** Next.js loader.
 *
 * External review rejected the earlier claim that reading `process.env`
 * directly kept a `.env` file from enabling `/performance`. These tests
 * drive `@next/env` -- the module Next itself uses to load dotenv files
 * at server start -- rather than a mock, so the behaviour under test is
 * the behaviour that actually ships. The first test exists to prove the
 * reviewer's point rather than to assert ours; the rest prove the
 * enforcement that replaced the false claim.
 */

const nodeRequire = createRequire(import.meta.url);
const { loadEnvConfig } = nodeRequire(
  nodeRequire.resolve("@next/env", {
    paths: [nodeRequire.resolve("next/package.json")],
  }),
) as {
  loadEnvConfig: (
    dir: string,
    dev?: boolean,
    log?: { info: (...args: unknown[]) => void; error: (...args: unknown[]) => void },
    forceReload?: boolean,
  ) => { loadedEnvFiles: Array<{ path: string }> };
};

const SILENT = { info: () => {}, error: () => {} };

/**
 * One "server start" of the real loader.
 *
 * Two details of its actual behaviour have to be honoured for the
 * reproduction to mean anything. It caches after its first load, so a
 * reload is forced per case; and it picks its file set from
 * `process.env.NODE_ENV`, deliberately skipping `.env.local` under
 * `test` -- which is exactly the mode Vitest runs in. Reproducing the
 * finding therefore means standing in a production server's shoes.
 * (`.env` itself is loaded in every mode, so the exposure this guards
 * against does not depend on the mode.)
 */
function loadDotenvAsNextWould(root: string) {
  // `NODE_ENV` is typed read-only; a server really does run with it set
  // to "production", which is the condition being reproduced.
  const env = process.env as Record<string, string | undefined>;
  const previous = env.NODE_ENV;
  env.NODE_ENV = "production";
  try {
    return loadEnvConfig(root, false, SILENT, true);
  } finally {
    env.NODE_ENV = previous;
  }
}

const original = process.env[PERFORMANCE_UI_GATE_ENV_VAR];
const roots: string[] = [];

function projectRoot(files: Record<string, string> = {}): string {
  const root = mkdtempSync(join(tmpdir(), "a12c-gate-"));
  roots.push(root);
  for (const [name, contents] of Object.entries(files)) {
    writeFileSync(join(root, name), contents);
  }
  return root;
}

beforeEach(() => {
  delete process.env[PERFORMANCE_UI_GATE_ENV_VAR];
});

afterEach(() => {
  if (original === undefined) delete process.env[PERFORMANCE_UI_GATE_ENV_VAR];
  else process.env[PERFORMANCE_UI_GATE_ENV_VAR] = original;
  for (const root of roots.splice(0)) {
    try {
      chmodSync(root, 0o755);
      rmSync(root, { recursive: true, force: true });
    } catch {
      // best effort
    }
  }
});

describe("what Next.js actually does with a .env file", () => {
  it("loads a local .env file straight into process.env", () => {
    // This is the finding, reproduced: by the time any application code
    // runs, a value from `.env.local` is indistinguishable from one an
    // operator exported. Reading `process.env` is therefore not a
    // `.env` boundary, and the module no longer claims it is.
    const root = projectRoot({
      ".env.local": `${PERFORMANCE_UI_GATE_ENV_VAR}=true\n`,
    });
    expect(process.env[PERFORMANCE_UI_GATE_ENV_VAR]).toBeUndefined();

    const result = loadDotenvAsNextWould(root);

    expect(result.loadedEnvFiles.map((file) => file.path)).toContain(
      ".env.local",
    );
    expect(process.env[PERFORMANCE_UI_GATE_ENV_VAR]).toBe("true");
  });
});

describe("the gate refuses a .env-supplied activation", () => {
  it("stays off after Next's own loader enabled the variable", () => {
    const root = projectRoot({
      ".env.local": `${PERFORMANCE_UI_GATE_ENV_VAR}=true\n`,
    });
    loadDotenvAsNextWould(root);
    // The variable is genuinely "true" in process.env at this point.
    expect(process.env[PERFORMANCE_UI_GATE_ENV_VAR]).toBe("true");
    expect(gateProvenance(root)).toBe("declared");
    expect(isPerformanceUiEnabled(root)).toBe(false);
  });

  it.each([
    [".env", `${PERFORMANCE_UI_GATE_ENV_VAR}=true\n`],
    [".env.local", `${PERFORMANCE_UI_GATE_ENV_VAR}=true\n`],
    [".env.production", `${PERFORMANCE_UI_GATE_ENV_VAR}=true\n`],
    [".env.production.local", `${PERFORMANCE_UI_GATE_ENV_VAR}=true\n`],
    [".env.development", `${PERFORMANCE_UI_GATE_ENV_VAR}=true\n`],
    [".env.test", `${PERFORMANCE_UI_GATE_ENV_VAR}=true\n`],
    [".env.example", `${PERFORMANCE_UI_GATE_ENV_VAR}=true\n`],
    [".env.local", `export ${PERFORMANCE_UI_GATE_ENV_VAR}=true\n`],
    [".env.local", `  ${PERFORMANCE_UI_GATE_ENV_VAR} = true\n`],
    // Declared as false still disqualifies: the activation can no
    // longer be attributed to a deliberate act outside the repository.
    [".env.local", `${PERFORMANCE_UI_GATE_ENV_VAR}=false\n`],
    [".env.local", `OTHER=1\n${PERFORMANCE_UI_GATE_ENV_VAR}=true\nMORE=2\n`],
  ])("refuses when %s declares it as %j", (name, contents) => {
    const root = projectRoot({ [name]: contents });
    process.env[PERFORMANCE_UI_GATE_ENV_VAR] = "true";
    expect(gateProvenance(root)).toBe("declared");
    expect(isPerformanceUiEnabled(root)).toBe(false);
  });

  it("is not fooled by a variable that merely contains the name", () => {
    const root = projectRoot({
      ".env.local": `NOT_${PERFORMANCE_UI_GATE_ENV_VAR}=true\nOTHER=x\n`,
    });
    process.env[PERFORMANCE_UI_GATE_ENV_VAR] = "true";
    // A different variable is not this one; refusing here would make
    // the gate unusable for an unrelated reason.
    expect(gateProvenance(root)).toBe("absent");
    expect(isPerformanceUiEnabled(root)).toBe(true);
  });

  it("allows a genuine process-environment activation", () => {
    const root = projectRoot({ ".env.local": "VSIGNAL_ENGINE_BASE_URL=x\n" });
    process.env[PERFORMANCE_UI_GATE_ENV_VAR] = "true";
    expect(gateProvenance(root)).toBe("absent");
    expect(isPerformanceUiEnabled(root)).toBe(true);
  });

  it("still requires the exact value", () => {
    const root = projectRoot();
    for (const value of ["TRUE", "1", "yes", "", " true", "false"]) {
      process.env[PERFORMANCE_UI_GATE_ENV_VAR] = value;
      expect(isPerformanceUiEnabled(root)).toBe(false);
    }
  });
});

describe("absence must be proved, never inferred from a failure", () => {
  it("refuses when the project root cannot be listed", () => {
    process.env[PERFORMANCE_UI_GATE_ENV_VAR] = "true";
    expect(gateProvenance(join(tmpdir(), "a12c-gate-does-not-exist"))).toBe(
      "unverifiable",
    );
    expect(
      isPerformanceUiEnabled(join(tmpdir(), "a12c-gate-does-not-exist")),
    ).toBe(false);
  });

  it("refuses when a .env file exists but cannot be read", () => {
    const root = projectRoot();
    // A directory named `.env.local` cannot be read as a file, which
    // stands in for any unreadable entry without needing root.
    mkdirSync(join(root, ".env.local"));
    process.env[PERFORMANCE_UI_GATE_ENV_VAR] = "true";
    expect(gateProvenance(root)).toBe("unverifiable");
    expect(isPerformanceUiEnabled(root)).toBe(false);
  });
});

describe("the page itself, with a .env-supplied flag", () => {
  it("is a framework 404 and reads no evidence", async () => {
    class NotFound extends Error {}
    vi.doMock("next/navigation", () => ({
      notFound: () => {
        throw new NotFound("NEXT_NOT_FOUND");
      },
    }));
    const loadHistoricalEvidence = vi.fn();
    vi.doMock("../../lib/server/performanceEvidence", () => ({
      loadHistoricalEvidence,
      loadForwardEvidence: vi.fn(),
    }));

    const root = projectRoot({
      ".env.local": `${PERFORMANCE_UI_GATE_ENV_VAR}=true\n`,
    });
    loadDotenvAsNextWould(root);
    const cwd = vi.spyOn(process, "cwd").mockReturnValue(root);
    try {
      const { default: PerformancePage } = await import(
        "../../app/performance/page"
      );
      await expect(
        PerformancePage({ searchParams: Promise.resolve({}) }),
      ).rejects.toThrow(NotFound);
      expect(loadHistoricalEvidence).not.toHaveBeenCalled();
    } finally {
      cwd.mockRestore();
      vi.doUnmock("next/navigation");
      vi.doUnmock("../../lib/server/performanceEvidence");
      vi.resetModules();
    }
  });
});

describe("A12E: a conflicting configuration is refused on its own terms", () => {
  const originalShowcase = process.env[PERFORMANCE_SHOWCASE_ENV_VAR];

  afterEach(() => {
    if (originalShowcase === undefined) {
      delete process.env[PERFORMANCE_SHOWCASE_ENV_VAR];
    } else {
      process.env[PERFORMANCE_SHOWCASE_ENV_VAR] = originalShowcase;
    }
  });

  it("refuses both flags even when the authorized gate would fail anyway", () => {
    // Corrected at D208. The conflict was previously read against the
    // *result* of the authorized gate, which a `.env` declaration makes
    // false -- so an operator who set both and tripped the dotenv guard
    // fell through to the preview. A failed provenance check says the
    // authorized activation cannot be trusted; it does not say the
    // operator meant showcase.
    const root = projectRoot({
      ".env.local": `${PERFORMANCE_UI_GATE_ENV_VAR}=true\n`,
    });
    process.env[PERFORMANCE_UI_GATE_ENV_VAR] = "true";
    process.env[PERFORMANCE_SHOWCASE_ENV_VAR] = "true";

    // The authorized gate is indeed refusing, for the dotenv reason...
    expect(gateProvenance(root)).toBe("declared");
    expect(isPerformanceUiEnabled(root)).toBe(false);
    // ...and the conflict is still what decides: nothing is served.
    expect(performanceMode(root)).toBe("off");
  });

  it("refuses both flags when the authorized gate is otherwise valid", () => {
    const root = projectRoot();
    process.env[PERFORMANCE_UI_GATE_ENV_VAR] = "true";
    process.env[PERFORMANCE_SHOWCASE_ENV_VAR] = "true";
    expect(isPerformanceUiEnabled(root)).toBe(true);
    expect(performanceMode(root)).toBe("off");
  });

  it("serves the authorized surface when only that flag is set", () => {
    const root = projectRoot();
    process.env[PERFORMANCE_UI_GATE_ENV_VAR] = "true";
    delete process.env[PERFORMANCE_SHOWCASE_ENV_VAR];
    expect(performanceMode(root)).toBe("authorized");
  });

  it("serves the preview when only the showcase flag is set", () => {
    const root = projectRoot();
    delete process.env[PERFORMANCE_UI_GATE_ENV_VAR];
    process.env[PERFORMANCE_SHOWCASE_ENV_VAR] = "true";
    expect(performanceMode(root)).toBe("showcase");
  });

  it("refuses the public Vercel deployment even with an old showcase flag", () => {
    const root = projectRoot();
    const previous = process.env.VERCEL;
    process.env.VERCEL = "1";
    process.env[PERFORMANCE_SHOWCASE_ENV_VAR] = "true";
    try {
      expect(performanceMode(root)).toBe("off");
    } finally {
      if (previous === undefined) delete process.env.VERCEL;
      else process.env.VERCEL = previous;
    }
  });

  it("is off when neither flag is set", () => {
    const root = projectRoot();
    delete process.env[PERFORMANCE_UI_GATE_ENV_VAR];
    delete process.env[PERFORMANCE_SHOWCASE_ENV_VAR];
    expect(performanceMode(root)).toBe("off");
  });

  it("treats only the exact string as a request for either mode", () => {
    const root = projectRoot();
    for (const value of ["TRUE", "1", "yes", " true", "false", ""]) {
      process.env[PERFORMANCE_UI_GATE_ENV_VAR] = "true";
      process.env[PERFORMANCE_SHOWCASE_ENV_VAR] = value;
      // Not a showcase request, so no conflict: the authorized gate
      // decides, and here it is valid.
      expect(performanceMode(root), `showcase=${value}`).toBe("authorized");

      process.env[PERFORMANCE_UI_GATE_ENV_VAR] = value;
      process.env[PERFORMANCE_SHOWCASE_ENV_VAR] = "true";
      expect(performanceMode(root), `authorized=${value}`).toBe("showcase");
    }
  });
});
