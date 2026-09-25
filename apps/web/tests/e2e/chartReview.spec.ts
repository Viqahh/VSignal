import { test, expect } from "@playwright/test";
import {
  buildChartReviewFullExtractionFixture,
  buildChartReviewSymbolMismatchFixture,
} from "../fixtures/chartReview";
import { CROSS_ASSET_CATALOG_FIXTURE } from "../fixtures/crossAssetCatalog";

const PNG_SIGNATURE = Buffer.from([0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a]);
const FAKE_PNG = Buffer.concat([PNG_SIGNATURE, Buffer.alloc(64)]);

test("capability controls are keyboard-operable and responsive", async ({ page }) => {
  await page.route("**/api/cross-assets", async (route) => {
    await route.fulfill({ json: CROSS_ASSET_CATALOG_FIXTURE });
  });
  await page.goto("/chart-review");

  const market = page.getByRole("combobox", { name: "Pasar" });
  await market.focus();
  await page.keyboard.press("Enter");
  const search = page.getByRole("textbox", { name: "Cari pasar" });
  await search.fill("S&P 500");
  await page.keyboard.press("Enter");

  await expect(market).toContainText("S&P 500");
  await expect(page.getByRole("radio", { name: "D1" })).toBeChecked();
  await expect(page.getByRole("radiogroup", { name: "Timeframe" })).toContainText("D1");

  for (const width of [390, 1024, 1440]) {
    await page.setViewportSize({ width, height: 900 });
    expect(
      await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth),
    ).toBe(true);
  }
});

test("Chart Review mismatch: authoritative snapshot first, extracted ETH marked non-authoritative", async ({
  page,
}) => {
  await page.route("**/api/chart-review/BTCUSDT**", async (route) => {
    await route.fulfill({ json: buildChartReviewSymbolMismatchFixture() });
  });

  await page.goto("/chart-review");
  await page.setInputFiles("#chart-file-input", {
    name: "chart.png",
    mimeType: "image/png",
    buffer: FAKE_PNG,
  });
  await page.getByRole("button", { name: "Review Chart dengan AI" }).click();

  const authoritative = page.getByText("Data Pasar Backend (Otoritatif)");
  const extraction = page.getByText("Dari gambar · non-authoritative");
  await expect(authoritative).toBeVisible();
  await expect(extraction).toBeVisible();

  const authoritativeBox = await authoritative.boundingBox();
  const extractionBox = await extraction.boundingBox();
  expect(authoritativeBox!.y).toBeLessThan(extractionBox!.y);

  await expect(page.getByText(/Simbol pada chart tampak berbeda/)).toBeVisible();
});

test("D96 Finding 2: full extraction renders in authoritative -> reconciliation -> extraction DOM order, and extracted values never appear in the authoritative section", async ({
  page,
}) => {
  await page.route("**/api/chart-review/BTCUSDT**", async (route) => {
    await route.fulfill({ json: buildChartReviewFullExtractionFixture() });
  });

  await page.goto("/chart-review");
  await page.setInputFiles("#chart-file-input", {
    name: "chart.png",
    mimeType: "image/png",
    buffer: FAKE_PNG,
  });
  await page.getByRole("button", { name: "Review Chart dengan AI" }).click();

  const authoritative = page.getByText("Data Pasar Backend (Otoritatif)");
  const reconciliation = page.getByText("Hasil Pencocokan");
  const extraction = page.getByText("Dari gambar · non-authoritative");
  await expect(authoritative).toBeVisible();
  await expect(reconciliation).toBeVisible();
  await expect(extraction).toBeVisible();

  const authoritativeBox = await authoritative.boundingBox();
  const reconciliationBox = await reconciliation.boundingBox();
  const extractionBox = await extraction.boundingBox();
  expect(authoritativeBox!.y).toBeLessThan(reconciliationBox!.y);
  expect(reconciliationBox!.y).toBeLessThan(extractionBox!.y);

  await expect(page.getByText("Level Harga Terlihat")).toBeVisible();
  await expect(page.getByText("Kandidat Support")).toBeVisible();
  await expect(page.getByText("Kandidat Resistance")).toBeVisible();
  await expect(page.getByText("Indikator Terlihat")).toBeVisible();
  await expect(page.getByText("Anotasi")).toBeVisible();

  const authoritativeSection = page.locator("section", { hasText: "Data Pasar Backend (Otoritatif)" }).first();
  await expect(authoritativeSection).not.toContainText("79,200");
  await expect(authoritativeSection).not.toContainText("80,900");
});
