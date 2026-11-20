import { test, expect } from "@playwright/test";
import {
  buildChartReviewFullExtractionFixture,
  buildChartReviewInterpretationFixture,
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

test("Chart Review mismatch: deciding Technical Bias above the extracted ETH, marked non-authoritative", async ({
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

  // A2C: the summary leads, and inside it the authoritative Technical
  // Bias -- the only decision source on the page -- sits above the
  // non-authoritative image tag, so a reader meets the deciding value
  // before any image-derived one.
  const bias = page.getByText("Technical Bias (Decides)");
  const extraction = page.getByText("From Image · Non-Authoritative");
  await expect(bias).toBeVisible();
  await expect(extraction).toBeVisible();

  const biasBox = await bias.boundingBox();
  const extractionBox = await extraction.boundingBox();
  expect(biasBox!.y).toBeLessThan(extractionBox!.y);

  await expect(
    page.getByText(/chart symbol appears different from the selected symbol/),
  ).toBeVisible();
});

test("A2C: full extraction renders in the accepted section order, and extracted values never appear beside the authoritative snapshot", async ({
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

  // A2C accepted order: the summary leads, the verdict it is the subject
  // of follows the interpretation, and the raw evidence closes.
  const summary = page.getByText("Visual Analysis Summary");
  const levels = page.getByRole("heading", { name: "Support & Resistance" });
  // Heading role, not text: the summary's honesty note names this
  // section too, so a text locator is ambiguous by design.
  const reconciliation = page.getByRole("heading", { name: "Verified Reconciliation" });
  const advanced = page.getByText("Advanced Evidence & Limitations");
  const extraction = page.getByText("From Image · Non-Authoritative");
  await expect(summary).toBeVisible();
  await expect(levels).toBeVisible();
  await expect(reconciliation).toBeVisible();
  await expect(advanced).toBeVisible();
  await expect(extraction).toBeVisible();

  const summaryBox = await summary.boundingBox();
  const levelsBox = await levels.boundingBox();
  const reconciliationBox = await reconciliation.boundingBox();
  const advancedBox = await advanced.boundingBox();
  expect(summaryBox!.y).toBeLessThan(levelsBox!.y);
  expect(levelsBox!.y).toBeLessThan(reconciliationBox!.y);
  expect(reconciliationBox!.y).toBeLessThan(advancedBox!.y);

  // The v0.1 flat candidate lists render in Support & Resistance -- the
  // accepted fallback when the provider returned no evidenced zone.
  await expect(page.getByText("Support Levels Read")).toBeVisible();
  await expect(page.getByText("Resistance Levels Read")).toBeVisible();

  // The remaining literal extractions live behind progressive disclosure,
  // so they are in the DOM but not visible until it is opened.
  await expect(page.getByText("Other Visible Price Levels")).toBeHidden();
  await advanced.click();
  await expect(page.getByText("Other Visible Price Levels")).toBeVisible();
  await expect(page.getByText("Indicator Labels Read")).toBeVisible();
  await expect(page.getByText("Annotations On The Chart")).toBeVisible();

  // The extracted decimals must never appear in the section carrying the
  // authoritative snapshot values.
  const summarySection = page
    .locator("section", { hasText: "Visual Analysis Summary" })
    .first();
  await expect(summarySection).not.toContainText("79,200");
  await expect(summarySection).not.toContainText("80,900");
});

test("A2C: the interpretation sections stay readable at phone, tablet and desktop widths", async ({
  page,
}) => {
  await page.route("**/api/cross-assets", async (route) => {
    await route.fulfill({ json: CROSS_ASSET_CATALOG_FIXTURE });
  });
  await page.route("**/api/chart-review/BTCUSDT**", async (route) => {
    await route.fulfill({ json: buildChartReviewInterpretationFixture() });
  });

  await page.goto("/chart-review");
  await page.setInputFiles("#chart-file-input", {
    name: "chart.png",
    mimeType: "image/png",
    buffer: FAKE_PNG,
  });
  await page.getByRole("button", { name: "Review Chart with AI" }).click();

  await expect(page.getByRole("heading", { name: "Market Structure" })).toBeVisible();

  for (const width of [390, 768, 1440]) {
    await page.setViewportSize({ width, height: 900 });
    // No horizontal page scroll: the zone/scenario sub-cards must wrap,
    // not push the layout wider than the viewport.
    expect(
      await page.evaluate(
        () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
      ),
    ).toBeLessThanOrEqual(1);
    // Every interpretation section stays laid out, not collapsed to zero
    // or overflowing its card.
    for (const name of [
      "Market Structure",
      "Support & Resistance",
      "Visible Indicators",
      "Bullish / Bearish Scenarios",
    ]) {
      const box = await page.getByRole("heading", { name }).boundingBox();
      expect(box!.width).toBeGreaterThan(0);
      expect(box!.width).toBeLessThanOrEqual(width);
    }
  }
});
