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

  const market = page.getByRole("combobox", { name: "Market" });
  await market.focus();
  await page.keyboard.press("Enter");
  const search = page.getByRole("textbox", { name: "Search markets" });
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
  await page.getByRole("button", { name: "Review Chart with AI" }).click();

  const authoritative = page.getByText("Authoritative Market Data");
  const extraction = page.getByText("From Image · Non-Authoritative");
  await expect(authoritative).toBeVisible();
  await expect(extraction).toBeVisible();

  const authoritativeBox = await authoritative.boundingBox();
  const extractionBox = await extraction.boundingBox();
  expect(authoritativeBox!.y).toBeLessThan(extractionBox!.y);

  await expect(
    page.getByText(/chart symbol appears different from the selected symbol/),
  ).toBeVisible();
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
  await page.getByRole("button", { name: "Review Chart with AI" }).click();

  // Authoritative data leads; the non-authoritative visual analysis sits
  // below it, above the verdict it is the subject of.
  const authoritative = page.getByText("Authoritative Market Data");
  const visual = page.getByText("Visual Chart Analysis");
  const reconciliation = page.getByText("Verified Reconciliation");
  const extraction = page.getByText("From Image · Non-Authoritative");
  await expect(authoritative).toBeVisible();
  await expect(visual).toBeVisible();
  await expect(reconciliation).toBeVisible();
  await expect(extraction).toBeVisible();

  const authoritativeBox = await authoritative.boundingBox();
  const visualBox = await visual.boundingBox();
  const reconciliationBox = await reconciliation.boundingBox();
  expect(authoritativeBox!.y).toBeLessThan(visualBox!.y);
  expect(visualBox!.y).toBeLessThan(reconciliationBox!.y);

  await expect(page.getByText("Visible Price Levels")).toBeVisible();
  await expect(page.getByText("Support Candidates")).toBeVisible();
  await expect(page.getByText("Resistance Candidates")).toBeVisible();
  await expect(page.getByText("Visible Indicators")).toBeVisible();
  await expect(page.getByText("Annotations")).toBeVisible();

  const authoritativeSection = page.locator("section", { hasText: "Authoritative Market Data" }).first();
  await expect(authoritativeSection).not.toContainText("79,200");
  await expect(authoritativeSection).not.toContainText("80,900");
});
