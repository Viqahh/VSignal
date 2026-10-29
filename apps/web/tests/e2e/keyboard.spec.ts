import { test, expect } from "@playwright/test";
import { buildAutoRoutedV3Fixture } from "../fixtures/analysisV3";
import { stubV3Analysis } from "./support/analysisV3";
import { marketTrigger, timeframeGroup } from "./support/controls";

test("keyboard: selectors and Analyze reachable by Tab, result focused after success", async ({ page }) => {
  await stubV3Analysis(page, buildAutoRoutedV3Fixture());

  await page.goto("/");

  // D163G: the market control is a combobox button and the timeframe a
  // chip radiogroup. Both stay in the natural tab order, ahead of Analyze.
  const market = marketTrigger(page);
  await market.focus();
  await expect(market).toBeFocused();

  await page.keyboard.press("Tab");
  await expect(
    timeframeGroup(page).getByRole("radio", { checked: true }),
  ).toBeFocused();

  await page.keyboard.press("Tab");
  await expect(page.getByRole("button", { name: "Run Analysis" })).toBeFocused();

  await page.keyboard.press("Enter");
  await expect(page.getByText("Market Overview")).toBeVisible();

  const headingFocused = await page.evaluate(
    () => document.activeElement?.textContent?.includes("Analysis results loaded") ?? false,
  );
  expect(headingFocused).toBe(true);
});

test("file input is keyboard/label accessible on the Chart Review page", async ({ page }) => {
  await page.goto("/chart-review");
  const label = page.getByText("Choose Chart File");
  await expect(label).toBeVisible();
  const input = page.locator("#chart-file-input");
  await expect(input).toHaveAttribute("type", "file");
});
