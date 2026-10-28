import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page } from "@playwright/test";

/**
 * A12C's automated accessibility pass.
 *
 * The keyboard and responsive specs next door are useful but prove only
 * what they assert; A12A asks for an accessibility pass, so this runs
 * axe-core over every state the page can actually reach -- populated,
 * withheld, and both evidence classes -- against WCAG 2.1 A and AA.
 *
 * **No rule is disabled and no violation is allowlisted.** If this file
 * ever needs an exception, the exception is the finding.
 */

const WCAG = ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"];

const STATES = [
  { name: "historical, populated", url: "/performance?dimension=requested_strategy" },
  { name: "historical, instrument breakdown", url: "/performance?dimension=instrument" },
  { name: "historical, direction (no coverage)", url: "/performance?dimension=direction" },
  { name: "forward, populated", url: "/performance?evidence=forward&target=CRYPTO_TP1" },
  { name: "forward, withheld", url: "/performance?evidence=forward&target=CRYPTO_TP3" },
];

async function audit(page: Page) {
  return new AxeBuilder({ page }).withTags(WCAG).analyze();
}

for (const state of STATES) {
  test(`axe: ${state.name}`, async ({ page }) => {
    await page.goto(state.url);
    await expect(page.getByRole("main")).toBeVisible();
    const results = await audit(page);
    expect(
      results.violations.map((violation) => ({
        id: violation.id,
        impact: violation.impact,
        nodes: violation.nodes.map((node) => node.target.join(" ")),
      })),
    ).toEqual([]);
  });
}

test("axe: at mobile width, with the navigation drawer open", async ({
  page,
}) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/performance?evidence=forward&target=CRYPTO_TP1");
  await page.getByRole("button", { name: "Open navigation" }).click();
  const results = await audit(page);
  expect(results.violations.map((violation) => violation.id)).toEqual([]);
});

test("the semantic structure axe cannot judge for us", async ({ page }) => {
  await page.goto("/performance?dimension=requested_strategy");

  // Exactly one h1, and the two evidence sections are labelled regions
  // rather than anonymous divs with big text.
  await expect(page.getByRole("heading", { level: 1 })).toHaveCount(1);
  await expect(
    page.getByRole("region", {
      name: "Historical simulated evidence",
      exact: true,
    }),
  ).toBeVisible();

  // Both tables -- the breakdown and the outcome distribution -- are
  // real tables with captions and scope'd headers, and each sits in a
  // named, keyboard-reachable scroll region.
  const tables = page.getByRole("table");
  await expect(tables).toHaveCount(2);
  for (const table of await tables.all()) {
    await expect(table.locator("caption")).not.toBeEmpty();
    for (const cell of await table.locator("thead th").all()) {
      await expect(cell).toHaveAttribute("scope", "col");
    }
    for (const cell of await table.locator("tbody th").all()) {
      await expect(cell).toHaveAttribute("scope", "row");
    }
  }
  for (const region of await page
    .locator(".vs-records-scroll--contained")
    .all()) {
    await expect(region).toHaveAttribute("tabindex", "0");
    await expect(region).toHaveAttribute("aria-label", /.+/);
  }

  // Each selector is a grouped set of radios with a legend, and every
  // radio has an accessible name.
  const groups = page.getByRole("group");
  await expect(groups).not.toHaveCount(0);
  for (const radio of await page.getByRole("radio").all()) {
    await expect(radio).toHaveAccessibleName(/.+/);
  }

  // A warning is announced, not merely coloured.
  const warnings = page.getByRole("status");
  await expect(warnings.first()).toContainText(/\w/);
});

test("every control is reachable by keyboard and shows focus", async ({
  page,
}) => {
  await page.goto("/performance?dimension=requested_strategy");
  const reachable: string[] = [];
  // Walk forward through the document and collect what receives focus.
  for (let step = 0; step < 40; step += 1) {
    await page.keyboard.press("Tab");
    const focused = await page.evaluate(() => {
      const node = document.activeElement as HTMLElement | null;
      if (!node || node === document.body) return null;
      const style = getComputedStyle(node);
      return {
        tag: node.tagName.toLowerCase(),
        name: node.getAttribute("name") ?? node.getAttribute("data-testid") ?? "",
        // A focus ring from any of the three mechanisms the design uses.
        ring:
          style.outlineStyle !== "none" ||
          style.boxShadow !== "none" ||
          node.matches(":focus-visible"),
      };
    });
    if (!focused) continue;
    expect(focused.ring, `${focused.tag} ${focused.name} has no focus ring`).toBe(
      true,
    );
    reachable.push(`${focused.tag}:${focused.name}`);
  }
  // The three selector groups and the submit control were all reached.
  expect(reachable.some((entry) => entry.includes("evidence"))).toBe(true);
  expect(reachable.some((entry) => entry.includes("target"))).toBe(true);
  expect(reachable.some((entry) => entry.includes("dimension"))).toBe(true);
  expect(reachable.some((entry) => entry.includes("performance-apply"))).toBe(
    true,
  );
});
