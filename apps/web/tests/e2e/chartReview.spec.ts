import { test, expect } from "@playwright/test";
import { buildChartReviewSymbolMismatchFixture } from "../fixtures/chartReview";

const PNG_SIGNATURE = Buffer.from([0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a]);
const FAKE_PNG = Buffer.concat([PNG_SIGNATURE, Buffer.alloc(64)]);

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
