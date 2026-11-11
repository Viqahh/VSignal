import { defineConfig, devices } from "@playwright/test";

/*
  The platform MVP's own end-to-end configuration.

  `VSIGNAL_PYTHON` names the interpreter when the checkout has no
  `services/engine/.venv` of its own, as a git worktree does not.

  Unlike the other E2E suite, nothing here is stubbed: a real engine
  process serves the real platform routes against a throwaway synthetic
  deployment, and the browser talks to the real Next server through the
  real server-side proxy. The host agent runs as its own process, from
  the test.

  Its ports and its database are its own, so it never shares state with
  the fixture-driven suite or with a developer's running server.
*/
const ENGINE = "http://127.0.0.1:8099";
const STATE = ".playwright-platform";

export default defineConfig({
  testDir: "./tests/e2e-platform",
  fullyParallel: false,
  workers: 1,
  forbidOnly: !!process.env.CI,
  reporter: "list",
  timeout: 120_000,
  use: {
    baseURL: "http://127.0.0.1:3177",
    trace: "retain-on-failure",
    screenshot: "only-on-failure",
  },
  projects: [{ name: "chromium", use: { ...devices["Desktop Chrome"] } }],
  webServer: [
    {
      // A fresh synthetic deployment per run: no account, journal, ledger
      // or alert survives from a previous one.
      command:
        `rm -rf "$PWD/${STATE}" && mkdir -p "$PWD/${STATE}/workspaces" && ` +
        `VSIGNAL_PLATFORM_ENABLED=true VSIGNAL_PLATFORM_SYNTHETIC=true ` +
        `VSIGNAL_PLATFORM_MARKET_DATA=SYNTHETIC VSIGNAL_PLATFORM_REGISTRATION=open ` +
        `VSIGNAL_PLATFORM_DB="$PWD/${STATE}/platform.db" ` +
        `VSIGNAL_PLATFORM_WORKSPACES="$PWD/${STATE}/workspaces" ` +
        `PYTHONPATH="$PWD/../../services/engine:$PWD/../.." ` +
        `"\${VSIGNAL_PYTHON:-$PWD/../../services/engine/.venv/bin/python}" ` +
        `-m uvicorn app.main:app --host 127.0.0.1 --port 8099`,
      url: `${ENGINE}/health`,
      reuseExistingServer: false,
      timeout: 60_000,
    },
    {
      // Turbopack cannot follow this worktree's out-of-root node_modules
      // symlink, so the release candidate is built with webpack.
      command: `./node_modules/.bin/next build --webpack && PORT=3177 ./node_modules/.bin/next start`,
      url: "http://127.0.0.1:3177",
      reuseExistingServer: false,
      timeout: 300_000,
      env: {
        VSIGNAL_PLATFORM_ENABLED: "true",
        VSIGNAL_ENGINE_BASE_URL: ENGINE,
      },
    },
  ],
});
