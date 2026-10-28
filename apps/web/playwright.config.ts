import { defineConfig, devices } from "@playwright/test";

export default defineConfig({
  testDir: "./tests/e2e",
  fullyParallel: true,
  forbidOnly: !!process.env.CI,
  retries: process.env.CI ? 1 : 0,
  reporter: "list",
  use: {
    baseURL: "http://127.0.0.1:3155",
    trace: "retain-on-failure",
  },
  projects: [
    { name: "chromium", use: { ...devices["Desktop Chrome"] } },
  ],
  /*
    Two processes.

    The Performance page reads the engine server-side -- there is
    deliberately no public analytics proxy -- so a browser-level route
    interception cannot feed it. A small fixture-serving stub stands in
    for the gated A12B endpoints, and the app is launched with the A12C
    availability gate on so the surface exists at all. Every other spec
    mocks its own BFF traffic in the browser and is unaffected.
  */
  webServer: [
    {
      command: "node tests/e2e/support/stubEngine.mjs",
      url: "http://127.0.0.1:8123/health",
      reuseExistingServer: false,
      timeout: 30_000,
    },
    {
      command: "pnpm build && PORT=3155 pnpm start",
      url: "http://127.0.0.1:3155",
      // D96 (Finding 4): never reuse an unrelated pre-existing local
      // server on this port -- a port collision must fail the test setup
      // visibly rather than silently run the E2E suite against whatever
      // unrelated process already holds port 3155. See the "Chart Review
      // identity" spec in tests/e2e/identity.spec.ts for the mechanical
      // assertion that the launched app really is VSignal.
      reuseExistingServer: false,
      timeout: 180_000,
      env: {
        VSIGNAL_ENGINE_BASE_URL: "http://127.0.0.1:8123",
        VSIGNAL_PERFORMANCE_UI_ENABLED: "true",
      },
    },
  ],
});
