import { test, expect } from "@playwright/test";
import { buildAnalysisFixture } from "../fixtures/analysis";
import { buildExplanationAvailableFixture, buildExplanationDegradedFixture } from "../fixtures/explanation";

test.describe("Analysis workbench", () => {
  test("desktop Analysis success shows Market Overview, Technical Bias, Risk, and disclosure", async ({
    page,
  }) => {
    await page.route("**/api/analysis/BTCUSDT**", async (route) => {
      await route.fulfill({ json: buildAnalysisFixture() });
    });

    await page.goto("/");
    await page.getByRole("button", { name: "Analisis Sekarang" }).click();

    await expect(page.getByText("Market Overview")).toBeVisible();
    await expect(page.getByText("BUY", { exact: true }).first()).toBeVisible();
    await expect(page.getByText("System Risk Scenario")).toBeVisible();
    await expect(page.getByText(/Analisis teknikal ini dihitung secara deterministik/)).toBeVisible();
  });

  test("AI unavailable keeps deterministic analysis visible with safe copy", async ({ page }) => {
    await page.route("**/api/analysis/BTCUSDT**", async (route) => {
      await route.fulfill({ json: buildAnalysisFixture() });
    });
    await page.route("**/api/explanations/BTCUSDT**", async (route) => {
      await route.fulfill({
        json: buildExplanationDegradedFixture("UNAVAILABLE", "PROVIDER_UNAVAILABLE"),
      });
    });

    await page.goto("/");
    await page.getByRole("button", { name: "Analisis Sekarang" }).click();
    await expect(page.getByText("Market Overview")).toBeVisible();

    await page.getByRole("button", { name: "Jelaskan dengan AI" }).click();
    await expect(page.getByText("Penjelasan AI sedang tidak tersedia.")).toBeVisible();
    await expect(page.getByText("Market Overview")).toBeVisible();
    await expect(page.getByText("Technical Analysis")).toBeVisible();
  });

  test("Explanation response replaces the displayed analysis snapshot", async ({ page }) => {
    await page.route("**/api/analysis/BTCUSDT**", async (route) => {
      await route.fulfill({ json: buildAnalysisFixture() });
    });
    await page.route("**/api/explanations/BTCUSDT**", async (route) => {
      await route.fulfill({
        json: buildExplanationAvailableFixture({ analysisEntry: "77777.00000000" }),
      });
    });

    await page.goto("/");
    await page.getByRole("button", { name: "Analisis Sekarang" }).click();
    await expect(page.getByText("80,390.5")).toBeVisible();

    await page.getByRole("button", { name: "Jelaskan dengan AI" }).click();
    await expect(page.getByText("77,777")).toBeVisible();
    await expect(page.getByText(/Analisis diperbarui agar sesuai/)).toBeVisible();
  });
});
