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
  webServer: {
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
  },
});
