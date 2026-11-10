import { expect, test } from "@playwright/test";

/**
 * A12D: the publication boundary, asserted from the browser's side.
 *
 * The unit suite proves the gate's *off* state, where the page module
 * renders with the variable unset and the resulting `notFound()` is
 * observed directly. These proofs cover what that cannot: with the
 * surface **enabled**, is there any other way in, and does the browser
 * ever touch the engine?
 *
 * The app under test runs with the gate on and the engine pointed at
 * `support/stubEngine.mjs`, so "no browser request reaches the engine"
 * is checkable by watching for its origin.
 */

const ENGINE_ORIGIN = "127.0.0.1:8123";

test("no alternate client-facing analytics route exists", async ({ request }) => {
  // Every one of these is a plausible guess at a second way in. With the
  // page itself enabled, each must still be a framework 404 -- there is
  // one route, and nothing beside it.
  // `/performance/` is not in this list: Next canonicalises it with a
  // 308 to `/performance`, which is the *same* route reached by its own
  // name, not a second handler. The test below pins that it redirects
  // rather than serving anything itself.
  for (const path of [
    "/performance/forward",
    "/performance/historical",
    "/performance/index",
    "/PERFORMANCE",
    "/Performance",
    "/performance.json",
    "/api/performance",
    "/api/performance/forward",
    "/api/performance/historical",
    "/api/v1/performance/forward",
    "/api/v1/performance/historical",
    "/api/analytics",
  ]) {
    const response = await request.get(path, { failOnStatusCode: false });
    expect(response.status(), `${path} is reachable`).toBe(404);
  }
});

test("a trailing slash canonicalises rather than opening a second route", async ({
  request,
}) => {
  const response = await request.get("/performance/", {
    failOnStatusCode: false,
    maxRedirects: 0,
  });
  expect(response.status()).toBe(308);
  expect(response.headers()["location"]).toBe("/performance");
});

test("the enabled page is the only reachable analytics surface", async ({
  request,
}) => {
  // ...and the one route that does exist answers, so the 404s above are
  // the absence of siblings rather than the gate being off.
  const response = await request.get("/performance", { failOnStatusCode: false });
  expect(response.status()).toBe(200);
});

test("the browser never addresses the engine directly", async ({ page }) => {
  const engineRequests: string[] = [];
  page.on("request", (request) => {
    if (request.url().includes(ENGINE_ORIGIN)) engineRequests.push(request.url());
  });

  // Load both populations and exercise a selector, so any client-side
  // fetch of analytics would have to appear.
  await page.goto("/performance?dimension=requested_strategy");
  await expect(page.getByTestId("historical-breakdown")).toBeVisible();
  await page.getByTestId("performance-apply").click();
  await page.goto("/performance?evidence=forward&target=CRYPTO_TP1");
  await expect(page.getByTestId("metric-tp-vs-sl")).toBeVisible();

  expect(engineRequests).toEqual([]);
});

test("the page makes no analytics request of any kind from the browser", async ({
  page,
}) => {
  const analytics: string[] = [];
  page.on("request", (request) => {
    const url = new URL(request.url());
    // Anything that looks like it is fetching evidence rather than
    // loading the document and its assets.
    if (/performance|analytics/i.test(url.pathname) &&
        url.pathname !== "/performance" &&
        !url.pathname.startsWith("/_next/static/")) {
      analytics.push(url.pathname);
    }
  });
  await page.goto("/performance?evidence=forward&target=CRYPTO_TP1");
  await expect(page.getByTestId("metric-tp-vs-sl")).toBeVisible();
  expect(analytics).toEqual([]);
});

test("the served page leaks no engine address or gate variable", async ({
  request,
}) => {
  const body = await (
    await request.get("/performance?evidence=forward&target=CRYPTO_TP1")
  ).text();
  for (const secret of [
    ENGINE_ORIGIN,
    "VSIGNAL_ENGINE_BASE_URL",
    "VSIGNAL_PERFORMANCE_UI_ENABLED",
    "VSIGNAL_FORWARD_ANALYTICS_EXPOSED",
    "VSIGNAL_A10B5_REPORT_PATH",
    "postgresql://",
    "DATABASE_URL",
  ]) {
    expect(body, `${secret} reached the browser`).not.toContain(secret);
  }
});
