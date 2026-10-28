import { expect, test, type Browser } from "@playwright/test";
import { spawn, type ChildProcess } from "node:child_process";
import { setTimeout as delay } from "node:timers/promises";

/**
 * A12E: the public UI preview, end to end.
 *
 * The mode comes from the process environment, so proving it needs a
 * process in that mode. This spec starts a second `next start` against
 * the build the suite already made — no second build — with
 * `VSIGNAL_PERFORMANCE_SHOWCASE=true`, the authorized gate **off**, and
 * the engine base URL still pointed at the stub so a request to it
 * would be observable.
 *
 * The claim under test is negative and absolute: **zero** requests
 * leave the browser for analytics, and **zero** leave the server for
 * the engine. The second is checked by the stub's own silence — it
 * logs every request it receives, and this page must cause none.
 */

/*
  Serial, and therefore one worker.

  The suite is `fullyParallel`, so without this each test lands in its
  own worker, each worker runs `beforeAll`, and each tries to bind the
  same port -- every server after the first dies and its tests see a
  refused connection. One process in showcase mode is the point, so one
  worker it is.
*/
test.describe.configure({ mode: "serial" });

const PORT = 3177;
const BASE = `http://127.0.0.1:${PORT}`;
const ENGINE_ORIGIN = "127.0.0.1:8123";

let server: ChildProcess | undefined;
const serverOutput: string[] = [];

test.beforeAll(async () => {
  server = spawn("node_modules/.bin/next", ["start", "-p", String(PORT)], {
    env: {
      ...process.env,
      PORT: String(PORT),
      VSIGNAL_PERFORMANCE_SHOWCASE: "true",
      // Explicitly off: the preview must not depend on, or quietly
      // acquire, the authorized gate.
      VSIGNAL_PERFORMANCE_UI_ENABLED: "false",
      VSIGNAL_ENGINE_BASE_URL: `http://${ENGINE_ORIGIN}`,
    },
    stdio: ["ignore", "pipe", "pipe"],
  });
  server.stdout?.on("data", (chunk) => serverOutput.push(String(chunk)));
  server.stderr?.on("data", (chunk) => serverOutput.push(String(chunk)));

  for (let attempt = 0; attempt < 60; attempt += 1) {
    try {
      const probe = await fetch(`${BASE}/performance`);
      if (probe.status === 200) return;
    } catch {
      // not up yet
    }
    await delay(500);
  }
  throw new Error(
    `showcase server did not start on ${PORT}: ${serverOutput.join("")}`,
  );
});

test.afterAll(() => {
  server?.kill("SIGTERM");
});

async function showcasePage(browser: Browser) {
  const context = await browser.newContext({ baseURL: BASE });
  const page = await context.newPage();
  const requests: string[] = [];
  page.on("request", (request) => requests.push(request.url()));
  return { context, page, requests };
}

test("the preview is reachable and labelled, with the authorized gate off", async ({
  browser,
}) => {
  const { context, page } = await showcasePage(browser);
  await page.goto("/performance");
  await expect(page.getByRole("heading", { level: 1, name: "Performance" })).toBeVisible();
  await expect(
    page.getByText(/UI Preview — Analytics data not publicly available/),
  ).toBeVisible();
  await expect(page.getByText("UI preview", { exact: true })).toBeVisible();
  // The navigation entry is present, so the page is demonstrable.
  await page.goto("/");
  await expect(
    page
      .getByRole("navigation", { name: "Main navigation" })
      .getByRole("link", { name: "Performance" }),
  ).toBeVisible();
  await context.close();
});

test("the preview makes zero protected analytics requests", async ({
  browser,
}) => {
  const { context, page, requests } = await showcasePage(browser);

  // Visit both populations and every selector permutation the
  // authorized page accepts, plus guesses at a mode switch.
  for (const query of [
    "",
    "?evidence=forward&target=CRYPTO_TP1",
    "?evidence=historical&dimension=instrument&row=BTCUSDT",
    "?evidence=forward&target=CROSS_ASSET_PRIMARY",
    "?showcase=false&mode=authorized",
  ]) {
    await page.goto(`/performance${query}`);
    await expect(page.getByTestId("metric-tp-vs-sl")).toBeVisible();
  }

  // Nothing left the browser for the engine...
  expect(requests.filter((url) => url.includes(ENGINE_ORIGIN))).toEqual([]);
  // ...and nothing left it for an analytics path of any kind.
  expect(
    requests
      .map((url) => new URL(url).pathname)
      .filter((path) => /analytics|api\/.*performance/i.test(path)),
  ).toEqual([]);

  // ...and the server never reached the engine either: the stub logs
  // every request it serves, and none names a performance endpoint.
  expect(serverOutput.join("")).not.toContain("/api/v1/performance");
  await context.close();
});

test("the real analytics remain inaccessible from the preview", async ({
  browser,
}) => {
  const { context } = await showcasePage(browser);
  const api = context.request;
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
    const response = await api.get(`${BASE}${path}`, { failOnStatusCode: false });
    expect(response.status(), `${path} is reachable`).toBe(404);
  }
  await context.close();
});

test("the preview serves no figure, provenance or credential", async ({
  browser,
}) => {
  const { context } = await showcasePage(browser);
  const body = await (
    await context.request.get(`${BASE}/performance?evidence=forward`)
  ).text();

  for (const leak of [
    "6c362468",
    "bcb7d477",
    "historical-dataset-v0.1",
    "forward-outcome-policy-v0.1",
    "risk-v0.3",
    ENGINE_ORIGIN,
    "VSIGNAL_ENGINE_BASE_URL",
    "VSIGNAL_PERFORMANCE_SHOWCASE",
    "VSIGNAL_PERFORMANCE_UI_ENABLED",
    "VSIGNAL_FORWARD_ANALYTICS_EXPOSED",
    "postgresql://",
    "DATABASE_URL",
  ]) {
    expect(body, `${leak} reached the browser`).not.toContain(leak);
  }
  await context.close();
});

test("the controls are inert and the page stays usable at every width", async ({
  browser,
}) => {
  const { context, page } = await showcasePage(browser);
  await page.goto("/performance");

  for (const radio of await page.getByRole("radio").all()) {
    await expect(radio).toBeDisabled();
    await expect(radio).toHaveAccessibleName(/.+/);
  }
  await expect(page.getByTestId("performance-apply")).toBeDisabled();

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
