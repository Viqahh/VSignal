import { test, expect } from "@playwright/test";

/**
 * D96 (Finding 4): Playwright's own launched production server is the
 * sole E2E authority -- `reuseExistingServer: false` (see
 * playwright.config.ts) makes a port collision fail visibly instead of
 * silently testing an unrelated local process. This spec is the
 * mechanical proof that the server under test really is VSignal: a
 * misconfigured or reused server would fail these assertions rather
 * than passing against the wrong app.
 */
test("the launched server is Victory AI, not an unrelated local app", async ({ page }) => {
  await page.goto("/");

  await expect(page).toHaveTitle("Victory AI — Trading Decision Support");
  await expect(page.getByRole("button", { name: "Run Analysis" })).toBeVisible();
  await expect(page.getByText(/smartin/i)).toHaveCount(0);
});
