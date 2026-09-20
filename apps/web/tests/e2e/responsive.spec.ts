import { test, expect } from "@playwright/test";
import { buildAnalysisFixture } from "../fixtures/analysis";

const VIEWPORTS = [
  { width: 320, height: 640 },
  { width: 375, height: 667 },
];

for (const viewport of VIEWPORTS) {
  test(`no horizontal overflow at ${viewport.width}px, navigation usable`, async ({ page }) => {
    await page.setViewportSize(viewport);
    await page.route("**/api/analysis/BTCUSDT**", async (route) => {
      await route.fulfill({ json: buildAnalysisFixture() });
    });

    await page.goto("/");
    await page.getByRole("button", { name: "Analisis Sekarang" }).click();
    await expect(page.getByText("Market Overview")).toBeVisible();

    const overflow = await page.evaluate(() => document.documentElement.scrollWidth > document.documentElement.clientWidth);
    expect(overflow).toBe(false);

    await expect(page.getByRole("link", { name: "Review Chart" })).toBeVisible();
    // A5 (D99): Riwayat navigation must be usable at small widths too.
    await expect(page.getByRole("link", { name: "Riwayat" })).toBeVisible();
  });
}
