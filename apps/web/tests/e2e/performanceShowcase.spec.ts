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
  const build = run("node_modules/.bin/next", ["build"], showcaseEnv);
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

test("a showcase deployment carries the Performance entry", async ({
  browser,
}) => {
  // This build was made with the authorized flag OFF, so the sidebar
  // entry can only come from showcase mode.
  const { context, page } = await showcasePage(browser);
  await page.goto("/");
  await expect(
    page
      .getByRole("navigation", { name: "Main navigation" })
      .getByRole("link", { name: "Performance" }),
  ).toBeVisible();
  await page.goto("/performance");
  await expect(
    page.getByRole("heading", { level: 1, name: "Performance" }),
  ).toBeVisible();
  await expect(
    page.getByText(/Interactive UI Preview — No analytics data loaded/),
  ).toBeVisible();
  await expect(page.getByText("UI preview", { exact: true })).toBeVisible();
  await context.close();
});

test("the preview makes zero analytics requests, browser or server", async ({
  browser,
}) => {
  await spyCount(true);
  const { context, page, requests } = await showcasePage(browser);

  for (const query of [
    "",
    "?evidence=forward&target=CRYPTO_TP1",
    "?evidence=historical&dimension=instrument&row=BTCUSDT",
    "?evidence=forward&target=CROSS_ASSET_PRIMARY",
    "?showcase=false&mode=authorized",
    "?evidence=forward&evidence=historical&target=CRYPTO_TP3",
  ]) {
    await page.goto(`/performance${query}`);
    await expect(page.getByTestId("metric-tp-vs-sl")).toBeVisible();
  }

  // Nothing left the server for the engine. Observed, not inferred.
  const seen = await spyCount();
  expect(seen.requests).toEqual([]);
  expect(seen.count).toBe(0);

  // ...and nothing left the browser for it either.
  expect(
    requests.filter((url) => url.includes(`127.0.0.1:${SPY_PORT}`)),
  ).toEqual([]);
  expect(
    requests
      .map((url) => new URL(url).pathname)
      .filter((path) => /analytics|api\/.*performance/i.test(path)),
  ).toEqual([]);
  await context.close();
});

test("unauthorized analytics routes stay inaccessible", async ({ browser }) => {
  await spyCount(true);
  const { context } = await showcasePage(browser);
  for (const path of [
    "/api/performance",
    "/api/performance/forward",
    "/api/performance/historical",
    "/api/v1/performance/forward",
    "/api/v1/performance/historical",
    "/performance/forward",
    "/performance/historical",
    "/PERFORMANCE",
  ]) {
    const response = await context.request.get(`${BASE}${path}`, {
      failOnStatusCode: false,
    });
    expect(response.status(), `${path} is reachable`).toBe(404);
  }
  // Refusing those did not cause an engine call either.
  expect((await spyCount()).count).toBe(0);
  await context.close();
});

test("the preview serves no figure, provenance or credential", async ({
  browser,
}) => {
  const { context } = await showcasePage(browser);
  for (const query of ["", "?evidence=forward"]) {
    const body = await (
      await context.request.get(`${BASE}/performance${query}`)
    ).text();
    for (const leak of [
      "6c362468",
      "bcb7d477",
      "historical-dataset-v0.1",
      "forward-outcome-policy-v0.1",
      "forward-opportunity-v0.1",
      "risk-v0.3",
      "CROSS_ASSET_PRIMARY_TARGET",
      `127.0.0.1:${SPY_PORT}`,
      "VSIGNAL_ENGINE_BASE_URL",
      "VSIGNAL_PERFORMANCE_SHOWCASE",
      "VSIGNAL_PERFORMANCE_UI_ENABLED",
      "VSIGNAL_FORWARD_ANALYTICS_EXPOSED",
      "postgresql://",
      "DATABASE_URL",
    ]) {
      expect(body, `${leak} reached the browser`).not.toContain(leak);
    }
  }
  await context.close();
});

/*
  A12F: the controls work, and the spy is still watching.

  Every interaction below runs against the same showcase build and the
  same request counter started in `beforeAll`, so "the preview is
  interactive" and "the preview fetches nothing" are established by one
  run rather than two.
*/
test("switching evidence class re-renders the other population", async ({
  browser,
}) => {
  await spyCount(true);
  const { context, page } = await showcasePage(browser);
  await page.goto("/performance");
  await expect(
    page.getByRole("heading", { name: "Historical simulated evidence" }),
  ).toBeVisible();

  await chooseEvidence(page, "Forward · Observed");
  await page.getByTestId("performance-apply").click();

  await expect(page).toHaveURL(/evidence=forward/);
  await expect(
    page.getByRole("heading", { name: "Forward observed evidence" }),
  ).toBeVisible();
  // Never both at once.
  await expect(
    page.getByRole("heading", { name: "Historical simulated evidence" }),
  ).toHaveCount(0);

  await chooseEvidence(page, "Historical · Simulated");
  await page.getByTestId("performance-apply").click();
  await expect(
    page.getByRole("heading", { name: "Historical simulated evidence" }),
  ).toBeVisible();

  expect((await spyCount()).count).toBe(0);
  await context.close();
});

test("selecting a target and a breakdown changes the interface", async ({
  browser,
}) => {
  await spyCount(true);
  const { context, page } = await showcasePage(browser);
  await page.goto("/performance");

  await page
    .getByRole("combobox", { name: "Market & Target" })
    .selectOption("CROSS_ASSET_PRIMARY");
  await page
    .getByRole("combobox", { name: "Group Results By" })
    .selectOption("timeframe");
  await page.getByTestId("performance-apply").click();

  await expect(page).toHaveURL(/target=CROSS_ASSET_PRIMARY/);
  await expect(page).toHaveURL(/dimension=timeframe/);
  await expect(page.getByTestId("showcase-target")).toHaveText(
    "Target: Cross-Asset PRIMARY",
  );
  await expect(
    page.getByRole("heading", { name: "Breakdown by Timeframe" }),
  ).toBeVisible();
  await expect(
    page.getByTestId("historical-breakdown").locator("thead th").first(),
  ).toHaveText("Timeframe");

  expect((await spyCount()).count).toBe(0);
  await context.close();
});

test("the selected preview survives a refresh and is shareable", async ({
  browser,
}) => {
  await spyCount(true);
  const { context, page } = await showcasePage(browser);
  const url = "/performance?evidence=historical&target=CRYPTO_TP3&dimension=instrument";
  await page.goto(url);
  await expect(
    page.getByRole("heading", { name: "Breakdown by Instrument" }),
  ).toBeVisible();

  await page.reload();
  await expect(
    page.getByRole("heading", { name: "Breakdown by Instrument" }),
  ).toBeVisible();
  await expect(page.getByTestId("showcase-target")).toHaveText(
    "Target: Crypto TP3",
  );

  // The same URL in a fresh context renders the same preview.
  const second = await context.browser()!.newContext({ baseURL: BASE });
  const shared = await second.newPage();
  await shared.goto(url);
  await expect(
    shared.getByRole("heading", { name: "Breakdown by Instrument" }),
  ).toBeVisible();
  await second.close();

  expect((await spyCount()).count).toBe(0);
  await context.close();
});

test("forward drops the breakdown control the authorized surface refuses", async ({
  browser,
}) => {
  const { context, page } = await showcasePage(browser);
  await page.goto("/performance?evidence=forward");
  await expect(
    page.getByRole("combobox", { name: "Group Results By" }),
  ).toHaveCount(0);
  await expect(page.getByTestId("historical-breakdown")).toHaveCount(0);
  await expect(page.getByTestId("showcase-dispositions")).toBeVisible();
  await context.close();
});

test("no interaction introduces a figure", async ({ browser }) => {
  const { context, page } = await showcasePage(browser);
  for (const query of [
    "?evidence=historical&target=CRYPTO_TP1&dimension=asset_class",
    "?evidence=historical&target=CRYPTO_TP2&dimension=timeframe",
    "?evidence=forward&target=CROSS_ASSET_PRIMARY",
  ]) {
    await page.goto(`/performance${query}`);
    await expect(page.getByTestId("metric-tp-vs-sl")).toBeVisible();
    const text = ((await page.locator("main").textContent()) ?? "").replace(
      /TP1|TP2|TP3|10,000|2022|2024|2025/g,
      "",
    );
    expect(text, `a digit appeared for ${query}`).not.toMatch(/\d/);
  }
  await context.close();
});

test("a query parameter cannot change the authorization mode", async ({
  browser,
}) => {
  await spyCount(true);
  const { context, page } = await showcasePage(browser);
  for (const query of [
    "?mode=authorized",
    "?VSIGNAL_PERFORMANCE_UI_ENABLED=true",
    "?showcase=false",
    "?authorized=1&evidence=forward",
  ]) {
    await page.goto(`/performance${query}`);
    // Still the preview, still nothing fetched.
    await expect(
      page.getByText(/Interactive UI Preview — No analytics data loaded/),
    ).toBeVisible();
  }
  expect((await spyCount()).count).toBe(0);
  await context.close();
});

test("the controls are operable and the page stays usable at every width", async ({
  browser,
}) => {
  const { context, page } = await showcasePage(browser);
  await page.goto("/performance");

  for (const radio of await page.getByRole("radio").all()) {
    await expect(radio).toBeEnabled();
    await expect(radio).toHaveAccessibleName(/.+/);
  }
  await expect(page.getByTestId("performance-apply")).toBeEnabled();

  // Reachable and operable by keyboard alone.
  const forward = page.getByRole("radio", { name: /Forward/ });
  await forward.focus();
  await expect(forward).toBeFocused();
  await page.keyboard.press("Space");
  await expect(forward).toBeChecked();

  for (const width of [320, 390, 768, 1024, 1440]) {
    await page.setViewportSize({ width, height: 900 });
    await page.goto("/performance?evidence=forward");
    await expect(page.getByRole("main")).toBeVisible();
    const overflow = await page.evaluate(
      () =>
        document.documentElement.scrollWidth -
        document.documentElement.clientWidth,
    );
    expect(overflow, `overflows at ${width}px`).toBeLessThanOrEqual(1);
  }
  await context.close();
});
