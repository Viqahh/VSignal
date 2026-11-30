import { expect, test, type Browser, type Page } from "@playwright/test";
import { spawn, type ChildProcess } from "node:child_process";
import { readFile, writeFile } from "node:fs/promises";
import { setTimeout as delay } from "node:timers/promises";

/**
 * A12E: the public UI preview, end to end, on its own deployment.
 *
 * **Why a second build.** The shared suite builds with the *authorized*
 * flag set, and the root layout — which decides whether the sidebar
 * carries a Performance entry — is prerendered. A showcase server
 * started from that build would show the entry because of the build's
 * baked-in state, not because showcase mode works. Proving the preview
 * deployment therefore needs a build made the way that deployment would
 * be made: **showcase on, authorized off**. It goes to its own
 * `distDir`, so the parallel suite's build is untouched.
 *
 * **Why a spy rather than a stub.** The claim is that the server makes
 * no engine request at all, and the first attempt inferred that from a
 * stub's silence — a stub that never logs anything. This run points the
 * showcase process at `support/engineSpy.mjs`, which counts every
 * request it receives, and the test proves the counter works before
 * trusting a zero.
 *
 * Serial, and therefore one worker: the suite is `fullyParallel`, so
 * otherwise every worker would run `beforeAll` and fight for the ports.
 */

test.describe.configure({ mode: "serial" });

const PORT = 3177;
const SPY_PORT = 8124;
const BASE = `http://127.0.0.1:${PORT}`;
const SPY = `http://127.0.0.1:${SPY_PORT}`;
const DIST = ".next-showcase";

let spy: ChildProcess | undefined;
let server: ChildProcess | undefined;
const output: string[] = [];

function run(
  command: string,
  args: string[],
  env: Record<string, string>,
) {
  const child = spawn(command, args, {
    env: { ...process.env, ...env },
    stdio: ["ignore", "pipe", "pipe"],
  });
  child.stdout?.on("data", (chunk) => output.push(String(chunk)));
  child.stderr?.on("data", (chunk) => output.push(String(chunk)));
  return child;
}

async function waitFor(url: string, label: string, attempts = 180) {
  for (let attempt = 0; attempt < attempts; attempt += 1) {
    try {
      const probe = await fetch(url);
      if (probe.status < 500) return;
    } catch {
      // not up yet
    }
    await delay(500);
  }
  throw new Error(`${label} never became ready: ${output.join("").slice(-2000)}`);
}

/** The spy's tally, optionally clearing it. */
async function spyCount(reset = false): Promise<{
  count: number;
  requests: string[];
}> {
  const response = await fetch(`${SPY}/__spy${reset ? "?reset=true" : ""}`);
  return response.json() as Promise<{ count: number; requests: string[] }>;
}

test.beforeAll(async () => {
  test.setTimeout(300_000);
  spy = run("node", ["tests/e2e/support/engineSpy.mjs"], {
    SPY_PORT: String(SPY_PORT),
  });
  await waitFor(`${SPY}/__spy`, "engine spy");

  // The showcase deployment's own build: showcase on, authorized off.
  const showcaseEnv = {
    VSIGNAL_DIST_DIR: DIST,
    VSIGNAL_PERFORMANCE_SHOWCASE: "true",
    VSIGNAL_PERFORMANCE_UI_ENABLED: "false",
    VSIGNAL_ENGINE_BASE_URL: SPY,
  };
  /*
    `next build` rewrites `tsconfig.json`, adding include globs for its
    own `distDir`. For the normal build those entries are committed and
    expected; for this one they would leave a generated reference to a
    test-only directory in an authored file, and a dirty worktree after
    every run. The file is restored byte-for-byte once the build is
    done.
  */
  const tsconfig = "tsconfig.json";
  const beforeBuild = await readFile(tsconfig, "utf-8");
  const build = run("node_modules/.bin/next", ["build", "--webpack"], showcaseEnv);
  const built = await new Promise<number>((resolve) =>
    build.on("close", (code) => resolve(code ?? 1)),
  );
  await writeFile(tsconfig, beforeBuild);
  expect(built, `showcase build failed: ${output.join("").slice(-3000)}`).toBe(0);

  server = run("node_modules/.bin/next", ["start", "-p", String(PORT)], {
    ...showcaseEnv,
    PORT: String(PORT),
  });
  await waitFor(`${BASE}/performance`, "showcase server");
});

test.afterAll(() => {
  server?.kill("SIGTERM");
  spy?.kill("SIGTERM");
});

/**
 * Click a segment the way a reader does.
 *
 * The radio itself is `vs-sr-only`, so its label covers it and
 * intercepts the pointer; `check()` on the input is refused. Clicking
 * the label is both the fix and the real interaction.
 */
async function chooseEvidence(page: Page, label: string) {
  await page.getByText(label, { exact: true }).click();
}

async function showcasePage(browser: Browser) {
  const context = await browser.newContext({ baseURL: BASE });
  const page = await context.newPage();
  const requests: string[] = [];
  page.on("request", (request) => requests.push(request.url()));
  return { context, page, requests };
}

test("the spy counts, so a zero from it means something", async () => {
  // The positive control. Without it a broken spy and a silent server
  // read identically -- which is exactly how the previous version of
  // this file proved nothing.
  await spyCount(true);
  await fetch(`${SPY}/api/v1/performance/historical?population=probe`);
  const seen = await spyCount();
  expect(seen.count).toBe(1);
  expect(seen.requests[0]).toContain("/api/v1/performance/historical");
  await spyCount(true);
  expect((await spyCount()).count).toBe(0);
});

test("public showcase is compact and reads no evidence", async ({ browser }) => {
  await spyCount(true);
  const { context, page, requests } = await showcasePage(browser);
  for (const query of ["", "?evidence=forward&target=CRYPTO_TP3", "?dimension=timeframe", "?mode=authorized"]) {
    await page.goto("/performance" + query);
    await expect(page.getByRole("heading", { level: 1, name: "Signal Performance" })).toBeVisible();
    await expect(page.getByText(/public analytics data is not yet available/)).toBeVisible();
    await expect(page.getByRole("link", { name: "View account Trading Performance" })).toBeVisible();
    await expect(page.getByTestId("tp-hit-chart")).toHaveCount(0);
    await expect(page.getByTestId("historical-breakdown")).toHaveCount(0);
  }
  expect((await spyCount()).count).toBe(0);
  expect(requests.filter((url) => /api\/.*performance|127\.0\.0\.1:8124/.test(url))).toEqual([]);
  await context.close();
});

test("selectors change explanations only and stay usable on mobile", async ({ browser }) => {
  await spyCount(true);
  const { context, page } = await showcasePage(browser);
  await page.goto("/performance");
  await chooseEvidence(page, "Forward · observation");
  await page.getByTestId("performance-apply").click();
  await expect(page).toHaveURL(/evidence=forward/);
  await expect(page.getByRole("heading", { name: "Forward · observation" })).toBeVisible();
  await expect(page.getByRole("combobox", { name: "Compare by" })).toHaveCount(0);
  for (const width of [375, 768, 1440]) {
    await page.setViewportSize({ width, height: 900 });
    await page.reload();
    const overflow = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
    expect(overflow, "horizontal overflow at " + width).toBeLessThanOrEqual(1);
  }
  expect((await spyCount()).count).toBe(0);
  await context.close();
});

test("private routes and source identity stay inaccessible", async ({ browser }) => {
  const { context, page } = await showcasePage(browser);
  for (const path of ["/api/performance", "/api/v1/performance/historical", "/performance/forward", "/PERFORMANCE"])
    expect((await context.request.get(BASE + path, { failOnStatusCode: false })).status()).toBe(404);
  await page.goto("/performance");
  const body = await page.locator("main").textContent() ?? "";
  for (const value of ["6c362468", "bcb7d477", "risk-v0.3", "VSIGNAL_A10B5_REPORT_PATH", "postgresql://"])
    expect(body).not.toContain(value);
  await context.close();
});
