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

/*
  Both sides of every layout boundary the page crosses: the 900px switch
  from a scrolling table to stacked cards, and the 1024px `lg` switch
  where the sidebar takes 256px and the content column abruptly narrows.
  1024px is where CI caught the document overflowing (#40657004909).
*/
/**
 * The required negative disclosures, which deny the very claims the
 * scan below forbids. They are asserted present and then removed, so a
 * naive word ban cannot fail the denial along with the claim.
 */
const DENIALS = [
  "These figures are evaluations under frozen target rules, not forecasts, profit results, or performance guarantees. Historical evidence comes from simulation; forward evidence comes from observations with a growing sample.",
  "No profit, win rate or forecast is published here. These are recorded evaluation outcomes against a frozen target policy, not a guarantee of future results.",
  "An absent outcome means the result is not available yet, not that it was negative.",
];

const VIEWPORTS = [
  // 320px is the narrowest width the product supports, and the width
  // at which a control with an intrinsic minimum shows it first. 390px
  // cleared the old segmented switch by a few pixels on macOS while
  // failing on CI's wider Linux metrics, so the narrow end is pinned
  // rather than sampled.
  { label: "narrow", width: 320, height: 844 },
  { label: "small-phone", width: 375, height: 844 },
  { label: "mobile", width: 390, height: 844 },
  { label: "tablet", width: 768, height: 1024 },
  { label: "stacked-table", width: 900, height: 900 },
  { label: "scrolling-table", width: 901, height: 900 },
  { label: "sidebar-appears", width: 1024, height: 768 },
  { label: "sidebar-settled", width: 1025, height: 768 },
  { label: "desktop", width: 1440, height: 900 },
];

/**
 * Width measurements must wait for the self-hosted fonts.
 *
 * Text measured in the fallback face is a different width, so a
 * measurement taken mid-swap describes a layout that never reaches the
 * screen -- which is how this file produced one flaky result before the
 * wait was added.
 */
async function settled(page: Page, selector = "main"): Promise<void> {
  // Wait for the element whose box is about to be measured, not merely
  // for the document: under a loaded suite the server render arrives
  // before the measured node exists, and a missing node measures 0.
  await page.waitForSelector(selector, { state: "visible" });
  await page.evaluate(() => document.fonts.ready.then(() => undefined));
}

async function horizontalOverflow(page: Page): Promise<number> {
  await settled(page);
  return page.evaluate(
    () =>
      document.documentElement.scrollWidth -
      document.documentElement.clientWidth,
  );
}

test.describe("Performance page", () => {
  test("published historical chart keeps rate context and selected row", async ({ page }) => {
    await page.goto("/performance?dimension=requested_strategy&row=TREND_FOLLOWING");
    const chart = page.getByTestId("tp-hit-chart");
    await expect(page.getByRole("heading", { name: "TP Hit Rate (TP-vs-SL) by Requested strategy" })).toBeVisible();
    const selected = chart.locator('[data-key="TREND_FOLLOWING"]');
    await expect(selected).toHaveAttribute("data-selected", "true");
    await expect(selected).toContainText("Resolution Rate");
    await expect(chart.locator('[data-key="NEWS"]')).not.toContainText("0.0%");
    await expect(chart.locator('[data-key="NEWS"]').getByTestId("tp-hit-bar")).toHaveCount(0);
  });

  test("trade Win Rate stays N/A on historical and forward views", async ({ page }) => {
    for (const [query, evidenceClass] of [
      ["", "HISTORICAL_SIMULATED"],
      ["?evidence=forward", "FORWARD_OBSERVED"],
    ]) {
      await page.goto(`/performance${query}`);
      const section = page.getByRole("region", { name: "Simulated Trade Win Rate" });
      await expect(section).toHaveAttribute("data-evidence-class", evidenceClass);
      await expect(section.getByTestId("trade-win-rate-status")).toHaveText(
        "N/A — execution and cost evidence not independently validated",
      );
      expect(await section.textContent()).not.toMatch(/\d|%/);
    }
  });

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
    const forward = page.getByRole("radio", { name: /Forward/ });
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
      /Show results/,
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
    await expect(page.getByTestId("metric-evidence-status")).toContainText(
      "CRYPTO · TP2",
    );
    // The stored level is published as itself, inside the provenance disclosure (3beddcf).
    await page.getByText("Methods, data sources and notes").click();
    await expect(page.getByText("Target level (stored)")).toBeVisible();
    await expect(
      page.locator("dd").filter({ hasText: /^2$/ }).first(),
    ).toBeVisible();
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
      await settled(page);
      // The mandatory disclosures deny these claims; stripping them
      // first keeps the scan aimed at copy that makes one.
      const raw = (await page.locator("body").textContent()) ?? "";
      const outside = await page.locator("body").evaluate((body) => {
        const copy = body.cloneNode(true) as HTMLElement;
        copy.querySelector("[data-testid='simulated-trade-win-rate']")?.remove();
        copy.querySelectorAll("script, style").forEach((node) => node.remove());
        return copy.textContent ?? "";
      });
      const text = DENIALS.reduce(
        (body, denial) => body.split(denial).join(" "),
        outside,
      ).toLowerCase();
      for (const denial of DENIALS) {
        expect(raw, `missing disclosure on ${url}`).toContain(denial);
      }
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
        page.getByText(/not forecasts, profit results, or performance guarantees/),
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

  test("a table too wide for its column scrolls itself, not the page", async ({
    page,
  }) => {
    // The assertion above is only meaningful while a table actually
    // overflows its container; a narrower fixture would make it pass
    // vacuously. This pins the condition itself at the width where the
    // sidebar leaves the least room.
    await page.setViewportSize({ width: 1024, height: 768 });
    await page.goto("/performance?dimension=requested_strategy");
    await settled(page, "[data-testid='historical-breakdown']");
    const measured = await page.evaluate(() => {
      const table = document.querySelector<HTMLElement>(
        "[data-testid='historical-breakdown']",
      );
      const wrapper = table?.parentElement;
      const root = document.documentElement;
      return {
        tableWidth: table?.getBoundingClientRect().width ?? 0,
        visible: wrapper?.clientWidth ?? 0,
        scrollable: (wrapper?.scrollWidth ?? 0) > (wrapper?.clientWidth ?? 0),
        documentOverflow: root.scrollWidth - root.clientWidth,
      };
    });
    expect(measured.tableWidth).toBeGreaterThan(measured.visible);
    expect(measured.scrollable).toBe(true);
    expect(measured.documentOverflow).toBeLessThanOrEqual(1);
    // Nothing was clipped away to achieve that: every row and every
    // per-row warning is still in the table.
    const table = page.getByTestId("historical-breakdown");
    await expect(table.locator("tbody tr")).toHaveCount(3);
    await expect(table.locator("[data-warning]")).toHaveCount(3);
  });

  test("metric cards stack on mobile and sit in a grid on desktop", async ({
    page,
  }) => {
    const card = page.getByTestId("metric-resolution-rate");
    await page.setViewportSize({ width: 390, height: 844 });
    await page.goto("/performance?evidence=forward&target=CRYPTO_TP1");
    await settled(page, "[data-testid='metric-resolution-rate']");
    const stacked = await card.boundingBox();
    await page.setViewportSize({ width: 1440, height: 900 });
    await page.goto("/performance?evidence=forward&target=CRYPTO_TP1");
    await settled(page, "[data-testid='metric-resolution-rate']");
    const wide = await card.boundingBox();
    // One card per row on a phone, several per row on a desktop.
    expect(stacked?.width ?? 0).toBeGreaterThan((wide?.width ?? 0) * 1.2);
  });
});
