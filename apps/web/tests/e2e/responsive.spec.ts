import { test, expect, type Page } from "@playwright/test";
import { buildAnalysisFixture } from "../fixtures/analysis";
import { selectMarket, timeframeLabels } from "./support/controls";

/** The three viewports D163G targets, plus the narrowest supported width. */
const VIEWPORTS = [
  { label: "mobile", width: 390, height: 844 },
  { label: "small-tablet", width: 768, height: 1024 },
  { label: "tablet", width: 1024, height: 768 },
  { label: "desktop", width: 1440, height: 900 },
  { label: "narrow", width: 320, height: 640 },
];

const ROUTES = ["/", "/signal-ai", "/scanner", "/history", "/chart-review"];

async function horizontalOverflow(page: Page): Promise<number> {
  return page.evaluate(
    () =>
      document.documentElement.scrollWidth -
      document.documentElement.clientWidth,
  );
}

/**
 * The sidebar is a drawer below `lg`, so navigation is reached through the
 * menu button there and is always visible above it.
 */
async function openNavigation(page: Page, width: number) {
  if (width < 1024) {
    await page.getByRole("button", { name: "Open navigation" }).click();
  }
}

for (const viewport of VIEWPORTS) {
  test(`no horizontal overflow on any route at ${viewport.width}px`, async ({
    page,
  }) => {
    await page.setViewportSize(viewport);
    for (const route of ROUTES) {
      await page.goto(route);
      await expect(page.getByRole("main")).toBeVisible();
      // A page that scrolls sideways is broken at that width; tables opt in
      // to their own horizontal scroll instead of pushing the document.
      expect(
        await horizontalOverflow(page),
        `${route} overflows at ${viewport.width}px`,
      ).toBeLessThanOrEqual(1);
    }
  });

  test(`navigation reaches every destination at ${viewport.width}px`, async ({
    page,
  }) => {
    await page.setViewportSize(viewport);
    await page.goto("/");
    await openNavigation(page, viewport.width);

    const nav = page.getByRole("navigation", { name: "Main navigation" });
    for (const label of [
      "Analysis",
      "Signal AI",
      "Scanner",
      "History",
      "Chart Review",
    ]) {
      await expect(nav.getByRole("link", { name: label })).toBeVisible();
    }
  });
}

test("analysis result stays within the viewport at 390px", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.route("**/api/analysis/BTCUSDT**", async (route) => {
    await route.fulfill({ json: buildAnalysisFixture() });
  });

  await page.goto("/");
  await page.getByRole("button", { name: "Run Analysis" }).click();
  await expect(page.getByText("Market Overview")).toBeVisible();
  expect(await horizontalOverflow(page)).toBeLessThanOrEqual(1);
});

test("the mobile drawer opens, closes on navigation, and closes on Escape", async ({
  page,
}) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/");

  const open = page.getByRole("button", { name: "Open navigation" });
  const nav = page.getByRole("navigation", { name: "Main navigation" });

  await open.click();
  await expect(page.getByRole("dialog")).toBeVisible();

  await page.keyboard.press("Escape");
  await expect(page.getByRole("dialog")).toBeHidden();

  await open.click();
  await nav.getByRole("link", { name: "Scanner" }).click();
  await expect(page).toHaveURL(/\/scanner$/);
  await expect(page.getByRole("dialog")).toBeHidden();
});

test("the sidebar is permanent furniture at 1440px", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto("/");

  // No menu button, no dialog: the sidebar is simply there.
  await expect(page.getByRole("button", { name: "Open navigation" })).toBeHidden();
  await expect(page.getByRole("dialog")).toBeHidden();
  await expect(
    page.getByRole("navigation", { name: "Main navigation" }),
  ).toBeVisible();
});

test("the shell ships no fabricated data-health or account widget", async ({
  page,
}) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto("/");

  // The Figma prototype's mock "Market Data: Fresh / Binance / OANDA Agg /
  // <100ms lag" popover and its User/Settings controls are not shipped:
  // there is no authoritative global data-health endpoint behind them.
  const body = (await page.locator("body").innerText()).toLowerCase();
  for (const fabricated of [
    "market data: fresh",
    "oanda",
    "data connection status",
    "100ms lag",
  ]) {
    expect(body).not.toContain(fabricated);
  }
});

/**
 * The capability matrix, asserted through the UI (D163G §13).
 *
 * Every row comes from the production catalog at runtime -- nothing here
 * is hardcoded into presentation. The expectations below are the accepted
 * D163F.1 evidence, so a silent capability regression fails visibly.
 */
/**
 * The accepted D163F.1 capability matrix, as the catalog serves it.
 *
 * Built here rather than reusing the shared reduced fixture, because this
 * spec is specifically about the production matrix: 7/7 OHLC markets,
 * D1-only cash indices, reference-only benchmarks, and one instrument with
 * nothing verified at all.
 */
const SEVEN = ["M1", "M5", "M15", "M30", "H1", "H4", "D1"] as const;

function evidence(
  instrument: string,
  timeframe: string | null,
  provider: string,
  dataKind: "INTRADAY_CANDLES" | "D1_CANDLES" | "DAILY_REFERENCE",
) {
  return {
    provider,
    instrument,
    data_kind: dataKind,
    timeframe,
    scope: "CONTROLLED_PREFLIGHT",
    verified_in: "D163F.1",
  };
}

function ohlcSeven(instrument: string, provider: string) {
  return SEVEN.map((timeframe) =>
    evidence(
      instrument,
      timeframe,
      provider,
      timeframe === "D1" ? "D1_CANDLES" : "INTRADAY_CANDLES",
    ),
  );
}

function catalogEntry(
  instrument: string,
  display_name: string,
  asset_class: "FOREX" | "METAL" | "ENERGY" | "INDEX",
  provider: string | null,
  verified_capabilities: ReturnType<typeof evidence>[],
) {
  return {
    instrument,
    display_name,
    asset_class,
    quote_currency: asset_class === "INDEX" ? null : "USD",
    denominated_in: "USD",
    supported_timeframes: [...SEVEN],
    volume_semantics:
      asset_class === "ENERGY" ? "UNKNOWN" : "NO_EXCHANGE_VOLUME",
    data_status: provider ? "PROVIDER_CONFIGURED" : "PROVIDER_NOT_AVAILABLE",
    provider,
    provider_note: null,
    verified_capabilities,
    market_available: true,
  };
}

const PRODUCTION_MATRIX = {
  count: 13,
  supported_timeframes: [...SEVEN],
  instruments: [
    ...(["EURUSD", "GBPUSD", "USDJPY", "AUDUSD"] as const).map((instrument) =>
      catalogEntry(
        instrument,
        `${instrument.slice(0, 3)}/${instrument.slice(3)}`,
        "FOREX",
        "TWELVE_DATA",
        ohlcSeven(instrument, "TWELVE_DATA"),
      ),
    ),
    catalogEntry("XAUUSD", "Gold (XAU/USD)", "METAL", "TWELVE_DATA", [
      ...ohlcSeven("XAUUSD", "TWELVE_DATA").slice(0, 6),
      evidence("XAUUSD", "D1", "MASSIVE", "D1_CANDLES"),
    ]),
    catalogEntry("XAGUSD", "Silver (XAG/USD)", "METAL", "CTRADER", [
      ...ohlcSeven("XAGUSD", "CTRADER"),
      evidence("XAGUSD", null, "ALPHA_VANTAGE", "DAILY_REFERENCE"),
    ]),
    ...(
      [
        ["WTIUSD", "WTI Crude Oil"],
        ["BRENTUSD", "Brent Crude Oil"],
      ] as const
    ).map(([instrument, label]) =>
      catalogEntry(instrument, label, "ENERGY", "ALPHA_VANTAGE", [
        evidence(instrument, null, "ALPHA_VANTAGE", "DAILY_REFERENCE"),
      ]),
    ),
    catalogEntry("SPX", "S&P 500", "INDEX", "FMP", [
      evidence("SPX", "D1", "FMP", "D1_CANDLES"),
    ]),
    // The official cash index: canonical and visible, with no live provider.
    catalogEntry("NDX", "Nasdaq 100 (NDX cash index)", "INDEX", null, []),
    // FP Markets' own Nasdaq-100 CFD -- a separate identity, not an alias.
    catalogEntry(
      "US100",
      "Nasdaq 100 (US100)",
      "INDEX",
      "CTRADER",
      ohlcSeven("US100", "CTRADER"),
    ),
    catalogEntry("DJI", "Dow Jones Industrial Average", "INDEX", "FMP", [
      evidence("DJI", "D1", "FMP", "D1_CANDLES"),
    ]),
    // Nothing verified: still in the universe, still not analyzable.
    catalogEntry("DAX40", "DAX 40", "INDEX", null, []),
  ],
};

test.describe("capability-aware market controls", () => {
  /** Serve the matrix at the BFF boundary; no engine is run. */
  async function stubCatalog(page: Page) {
    await page.route("**/api/cross-assets", async (route) => {
      await route.fulfill({ json: PRODUCTION_MATRIX });
    });
  }

  test("offers exactly the verified intervals per market", async ({ page }) => {
    await page.setViewportSize({ width: 1440, height: 900 });
    await stubCatalog(page);
    await page.goto("/signal-ai");

    for (const [value, expected] of [
      ["CROSS_ASSET:EURUSD", [...SEVEN]],
      ["CROSS_ASSET:GBPUSD", [...SEVEN]],
      ["CROSS_ASSET:USDJPY", [...SEVEN]],
      ["CROSS_ASSET:AUDUSD", [...SEVEN]],
      ["CROSS_ASSET:XAUUSD", [...SEVEN]],
      // Silver carries fresh cTrader OHLC across all seven cells and keeps
      // its independent daily reference series alongside them.
      ["CROSS_ASSET:XAGUSD", [...SEVEN, "Daily reference"]],
      // US100 is the live Nasdaq-100 product; NDX offers nothing and is
      // asserted separately below, since selecting it yields no interval.
      ["CROSS_ASSET:US100", [...SEVEN]],
      // D1-only cash indices: no intraday claim is offered.
      ["CROSS_ASSET:SPX", ["D1"]],
      ["CROSS_ASSET:DJI", ["D1"]],
      // Reference-only benchmarks: no OHLC interval at all.
      ["CROSS_ASSET:WTIUSD", ["Daily reference"]],
      ["CROSS_ASSET:BRENTUSD", ["Daily reference"]],
    ] as const) {
      await selectMarket(page, value);
      expect(await timeframeLabels(page), value).toEqual(expected);
    }
  });

  test("keeps an unavailable market visible and honestly unanalyzable", async ({
    page,
  }) => {
    await page.setViewportSize({ width: 1440, height: 900 });
    await stubCatalog(page);
    await page.goto("/signal-ai");

    // DAX40 has no verified capability. It stays in the universe -- hiding
    // it would hide the truth -- but cannot be analyzed.
    await selectMarket(page, "CROSS_ASSET:DAX40");
    await expect(
      page.getByRole("button", { name: /Run Signal Analysis/ }),
    ).toBeDisabled();
    await expect(page.getByTestId("cross-asset-notice")).toBeVisible();

    // And no price or performance figure is invented for it.
    const notice = await page.getByTestId("cross-asset-notice").innerText();
    expect(notice).not.toMatch(/\d+[.,]\d{2,}/);
    for (const forbidden of ["BUY", "SELL", "Win Rate", "win rate", "Akurasi"]) {
      expect(notice).not.toContain(forbidden);
    }
  });

  test("the official NDX index offers nothing rather than US100's feed", async ({
    page,
  }) => {
    await page.setViewportSize({ width: 1440, height: 900 });
    await stubCatalog(page);
    await page.goto("/signal-ai");

    // Both Nasdaq-100 identities are listed, named apart.
    await selectMarket(page, "CROSS_ASSET:US100");
    expect(await timeframeLabels(page)).toEqual([...SEVEN]);

    // The official cash index is analyzable through nothing: US100's fresh
    // feed is never offered under NDX's name. Asserted the same way DAX40's
    // emptiness is asserted above, rather than on the timeframe control,
    // whose rendering with zero options is not what this test is about.
    await selectMarket(page, "CROSS_ASSET:NDX");
    await expect(
      page.getByRole("button", { name: /Run Signal Analysis/ }),
    ).toBeDisabled();
    await expect(page.getByTestId("cross-asset-notice")).toBeVisible();
    expect(await page.getByTestId("cross-asset-notice").innerText()).toContain(
      "No verified capability",
    );
  });
});

test("navigation links are styled by the design system, not browser defaults", async ({
  page,
}) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto("/");

  // Unlayered CSS outranks every Tailwind layer, so a stray global
  // `a { color }` silently beat the nav's own colour utility and rendered
  // default blue underlined anchors inside the sidebar.
  const styles = await page
    .getByRole("navigation", { name: "Main navigation" })
    .getByRole("link")
    .evaluateAll((links) =>
      links.map((link) => {
        const computed = getComputedStyle(link);
        return {
          decoration: computed.textDecorationLine,
          color: computed.color,
        };
      }),
    );

  expect(styles.length).toBeGreaterThan(0);
  for (const style of styles) {
    expect(style.decoration).toBe("none");
  }
  // The active item is the accent colour; the rest are muted, so the two
  // are genuinely distinguishable rather than all one default blue.
  expect(new Set(styles.map((style) => style.color)).size).toBeGreaterThan(1);
});

/**
 * D163G.1: the mobile drawer declares `aria-modal`, so it must behave like
 * one. jsdom does not implement `inert`, so the real isolation is asserted
 * here in a browser.
 */
test("the mobile drawer traps keyboard focus while it is open", async ({
  page,
}) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/");

  const open = page.getByRole("button", { name: "Open navigation" });
  const drawer = page.locator("#vs-sidebar");

  await open.click();

  // (b) initial focus is inside the drawer.
  await expect(page.getByRole("button", { name: "Close navigation" })).toBeFocused();

  const focusableCount = await drawer
    .locator('a[href], button:not([disabled])')
    .count();
  expect(focusableCount).toBeGreaterThan(1);

  /** Whether the active element is inside the drawer. */
  const focusInsideDrawer = () =>
    page.evaluate(() => {
      const sidebar = document.getElementById("vs-sidebar");
      const active = document.activeElement;
      return Boolean(sidebar && active && sidebar.contains(active));
    });

  // (c) Tab all the way round; focus never leaves the drawer.
  for (let step = 0; step < focusableCount; step += 1) {
    await page.keyboard.press("Tab");
    expect(await focusInsideDrawer(), `escaped after ${step + 1} Tab(s)`).toBe(
      true,
    );
  }

  // (d) a full cycle wraps back to the first control.
  await expect(page.getByRole("button", { name: "Close navigation" })).toBeFocused();

  // (e) Shift+Tab from the first wraps to the last.
  await page.keyboard.press("Shift+Tab");
  expect(await focusInsideDrawer()).toBe(true);
  await expect(
    drawer.locator('a[href], button:not([disabled])').last(),
  ).toBeFocused();

  // (f) Escape closes and hands focus back to the opener.
  await page.keyboard.press("Escape");
  await expect(page.getByRole("dialog")).toBeHidden();
  await expect(open).toBeFocused();
});

test("the page behind the open drawer is inert", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/");

  const background = page.locator("#vs-sidebar + div");
  await expect(background).not.toHaveAttribute("inert", /.*/);

  await page.getByRole("button", { name: "Open navigation" }).click();
  await expect(background).toHaveAttribute("inert", /.*/);

  // Nothing behind the overlay can be reached or activated.
  const reachable = await page.evaluate(() => {
    const analyze = document.querySelector<HTMLElement>("main button");
    analyze?.focus();
    return document.activeElement === analyze;
  });
  expect(reachable).toBe(false);

  await page.keyboard.press("Escape");
  await expect(background).not.toHaveAttribute("inert", /.*/);
});

test("the desktop sidebar never makes the page inert", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto("/");

  // The permanent sidebar is not a modal, so nothing is isolated and the
  // page stays fully keyboard-reachable.
  await expect(page.locator("#vs-sidebar + div")).not.toHaveAttribute(
    "inert",
    /.*/,
  );
  await expect(page.getByRole("dialog")).toBeHidden();

  const reachable = await page.evaluate(() => {
    const analyze = document.querySelector<HTMLElement>("main button");
    analyze?.focus();
    return document.activeElement === analyze;
  });
  expect(reachable).toBe(true);
});
