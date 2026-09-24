import { test, expect } from "@playwright/test";
import { buildAnalysisFixture } from "../fixtures/analysis";
import { buildExplanationAvailableFixture, buildExplanationDegradedFixture } from "../fixtures/explanation";
import { CROSS_ASSET_CATALOG_FIXTURE } from "../fixtures/crossAssetCatalog";
import {
  buildSilverReferenceAnalysisFixture,
} from "../fixtures/crossAssetAnalysis";

test.describe("Analysis workbench", () => {
  test("desktop Analysis success shows unified market, technical, risk, and evidence hierarchy", async ({
    page,
  }) => {
    await page.route("**/api/analysis/BTCUSDT**", async (route) => {
      await route.fulfill({ json: buildAnalysisFixture() });
    });

    await page.goto("/");
    await page.getByRole("button", { name: "Analisis Sekarang" }).click();

    await expect(page.getByText("Market Overview")).toBeVisible();
    await expect(page.getByText("BUY", { exact: true }).first()).toBeVisible();
    await expect(page.getByText("Trade Decision & Risk")).toBeVisible();
    await expect(page.getByText("Technical Evidence")).toBeVisible();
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

  test("cross-asset Quick Analisis uses AUTO and the compatible default style", async ({
    page,
  }) => {
    await page.route("**/api/cross-assets", async (route) => {
      await route.fulfill({ json: CROSS_ASSET_CATALOG_FIXTURE });
    });
    let requestBody: Record<string, unknown> | null = null;
    await page.route("**/api/cross-assets/analysis", async (route) => {
      requestBody = route.request().postDataJSON();
      await route.fulfill({ json: buildSilverReferenceAnalysisFixture() });
    });
    await page.goto("/");
    await page.getByLabel("Pasar").selectOption("CROSS_ASSET:XAGUSD");
    await page.getByRole("button", { name: "Analisis Sekarang" }).click();
    await expect(page.getByTestId("cross-asset-analysis-result")).toBeVisible();
    expect(requestBody).toEqual({
      instrument: "XAGUSD",
      timeframe: null,
      style: "SWING",
      strategy: "AUTO",
    });
    await expect(page.getByText("Strategy diminta")).toHaveCount(0);
  });

  test("unsupported cross-asset remains visible and cannot be analyzed", async ({ page }) => {
    await page.route("**/api/cross-assets", async (route) => {
      await route.fulfill({ json: CROSS_ASSET_CATALOG_FIXTURE });
    });
    await page.goto("/");
    await page.getByLabel("Pasar").selectOption("CROSS_ASSET:NDX");
    await expect(page.getByText(/Data analisis terverifikasi belum tersedia/)).toBeVisible();
    await expect(page.getByRole("button", { name: "Analisis Sekarang" })).toBeDisabled();
  });

  test("cross-asset stale response renders only sanitized safe copy", async ({ page }) => {
    await page.route("**/api/cross-assets", async (route) => {
      await route.fulfill({ json: CROSS_ASSET_CATALOG_FIXTURE });
    });
    await page.route("**/api/cross-assets/analysis", async (route) => {
      await route.fulfill({
        status: 503,
        json: {
          detail: {
            code: "CROSS_ASSET_STALE_DATA",
            message: "raw provider secret detail",
          },
        },
      });
    });
    await page.goto("/");
    await page.getByLabel("Pasar").selectOption("CROSS_ASSET:EURUSD");
    await page.getByRole("button", { name: "Analisis Sekarang" }).click();
    await expect(page.getByText(/sudah terlalu lama/)).toBeVisible();
    await expect(page.getByText(/raw provider secret detail/)).toHaveCount(0);
  });
});
