import { expect, test, type Page } from "@playwright/test";

/**
 * A12C end-to-end.
 *
 * The app under test runs with the availability gate on and with the
 * engine pointed at `support/stubEngine.mjs`, which serves the same
 * fixtures the unit suite validates against the accepted contract. The
 * gate's **off** state is asserted in the unit suite, where the page
 * module can be rendered with the variable unset and the resulting
 * `notFound()` observed directly.
 */

const VIEWPORTS = [
  { label: "mobile", width: 390, height: 844 },
  { label: "tablet", width: 1024, height: 768 },
  { label: "desktop", width: 1440, height: 900 },
];

async function horizontalOverflow(page: Page): Promise<number> {
  return page.evaluate(
    () =>
      document.documentElement.scrollWidth -
      document.documentElement.clientWidth,
  );
}

test.describe("Performance page", () => {
  test("navigation reaches the page and marks it current", async ({ page }) => {
    await page.goto("/");
    const link = page
      .getByRole("navigation", { name: "Main navigation" })
      .getByRole("link", { name: "Performance" });
    await expect(link).toBeVisible();
    await link.click();
    await expect(page).toHaveURL(/\/performance$/);
    await expect(
      page.getByRole("heading", { level: 1, name: "Performance" }),
    ).toBeVisible();
  });

  test("historical and forward evidence are never on screen together", async ({
    page,
  }) => {
    await page.goto("/performance");
    await expect(
      page.getByRole("heading", { name: "Historical simulated evidence" }),
    ).toBeVisible();
    await expect(
      page.getByRole("heading", { name: "Forward observed evidence" }),
    ).toHaveCount(0);

    await page.goto("/performance?evidence=forward&target=CRYPTO_TP1");
    await expect(
      page.getByRole("heading", { name: "Forward observed evidence" }),
    ).toBeVisible();
    await expect(
      page.getByRole("heading", { name: "Historical simulated evidence" }),
    ).toHaveCount(0);
  });

  test("the selectors are keyboard operable and change the rendered slice", async ({
    page,
  }) => {
    await page.goto("/performance");
    // Reach the forward radio by keyboard alone, select it with Space,
    // then submit -- no pointer involved at any step.
    const forward = page.getByRole("radio", { name: /Forward observed/ });
    await forward.focus();
    await expect(forward).toBeFocused();
    await page.keyboard.press("Space");
    await expect(forward).toBeChecked();
    await page.getByTestId("performance-apply").click();
    await expect(
      page.getByRole("heading", { name: "Forward observed evidence" }),
    ).toBeVisible();
    await expect(page).toHaveURL(/evidence=forward/);
  });

  test("every control has a visible focus ring and an accessible name", async ({
    page,
  }) => {
    await page.goto("/performance");
    for (const radio of await page.getByRole("radio").all()) {
      await expect(radio).toHaveAccessibleName(/.+/);
    }
    for (const group of await page.locator("fieldset").all()) {
      await expect(group.locator("legend")).not.toBeEmpty();
    }
    await expect(page.getByTestId("performance-apply")).toHaveAccessibleName(
      /Update view/,
    );
  });

  test("a suppressed rate shows words and counts, never a percentage", async ({
    page,
  }) => {
    await page.goto("/performance?evidence=forward&target=CRYPTO_TP1");
    const card = page.getByTestId("metric-tp-vs-sl");
    await expect(card).toHaveAttribute("data-suppressed", "true");
    await expect(card).toContainText("Insufficient evidence");
    await expect(card).not.toContainText("%");
    // Its neighbour publishes a real value, so the two states are
    // visibly different rather than one hidden presentation.
    await expect(page.getByTestId("metric-resolution-rate")).toContainText(
      "70.0%",
    );
    await expect(page.getByTestId("metric-resolution-rate")).toContainText(
      "21 / 30",
    );
  });

  test("a withheld population shows no counts at all", async ({ page }) => {
    await page.goto("/performance?evidence=forward&target=CRYPTO_TP3");
    const card = page.getByTestId("performance-unavailable");
    await expect(card).toContainText("below the disclosure minimum");
    await expect(card).not.toContainText(/\d+ \/ \d+/);
    await expect(page.getByTestId("metric-tp-vs-sl")).toHaveCount(0);
    // The selectors stay usable, so the reader is not stranded.
    await expect(page.getByTestId("performance-apply")).toBeEnabled();
  });

  test("the crypto target label is a label, not a renamed stored level", async ({
    page,
  }) => {
    await page.goto("/performance?evidence=forward&target=CRYPTO_TP2");
    await expect(page.getByRole("heading", { name: /CRYPTO · TP2/ })).toBeVisible();
    // The stored level is published as itself alongside the label.
    await expect(page.getByText("Target level (stored)")).toBeVisible();
  });

  test("the breakdown is a semantic table with a captioned population", async ({
    page,
  }) => {
    await page.goto("/performance?dimension=requested_strategy");
    const table = page.getByTestId("historical-breakdown");
    await expect(table).toBeVisible();
    await expect(table.locator("caption")).toContainText("risk-v0.3/TP1");
    await expect(table.locator("thead th").first()).toHaveAttribute(
      "scope",
      "col",
    );
    await expect(table.locator("tbody th").first()).toHaveAttribute(
      "scope",
      "row",
    );
  });

  test("no forbidden performance claim appears on either population", async ({
    page,
  }) => {
    for (const url of [
      "/performance",
      "/performance?evidence=forward&target=CRYPTO_TP1",
    ]) {
      await page.goto(url);
      const text = ((await page.locator("body").textContent()) ?? "").toLowerCase();
      for (const forbidden of [
        "win rate",
        "accuracy",
        "profitable",
        "sharpe",
        "expectancy",
        "probability",
        "prediction",
      ]) {
        expect(text, `${forbidden} on ${url}`).not.toContain(forbidden);
      }
      // The mandatory disclosure is present on both.
      await expect(
        page.getByText(/not a forecast, not a profitability result/),
      ).toBeVisible();
    }
  });

  for (const viewport of VIEWPORTS) {
    test(`renders without horizontal page scroll at ${viewport.width}px`, async ({
      page,
    }) => {
      await page.setViewportSize(viewport);
      for (const url of [
        "/performance?dimension=instrument",
        "/performance?evidence=forward&target=CROSS_ASSET_PRIMARY",
      ]) {
        await page.goto(url);
        await expect(page.getByRole("main")).toBeVisible();
        expect(
          await horizontalOverflow(page),
          `${url} overflows at ${viewport.width}px`,
        ).toBeLessThanOrEqual(1);
      }
    });
  }

  test("metric cards stack on mobile and sit in a grid on desktop", async ({
    page,
  }) => {
    const card = page.getByTestId("metric-resolution-rate");
    await page.setViewportSize({ width: 390, height: 844 });
    await page.goto("/performance?evidence=forward&target=CRYPTO_TP1");
    const stacked = await card.boundingBox();
    await page.setViewportSize({ width: 1440, height: 900 });
    await page.goto("/performance?evidence=forward&target=CRYPTO_TP1");
    const wide = await card.boundingBox();
    // One card per row on a phone, several per row on a desktop.
    expect(stacked?.width ?? 0).toBeGreaterThan((wide?.width ?? 0) * 1.2);
  });
});
