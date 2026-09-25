import { test, expect } from "@playwright/test";
import {
  expectSelectedTimeframe,
  selectTimeframe,
} from "./support/controls";

function scannerItem(overrides: Record<string, unknown> = {}) {
  return {
    symbol: "BTCUSDT",
    asset_class: "CRYPTO",
    timeframe: "H1",
    status: "AVAILABLE",
    market_data_as_of: "2026-09-20T07:00:05Z",
    market_data_provider: "BINANCE",
    latest_observation: "2026-09-20T06:59:59.999000Z",
    latest_closed_candle_open_time: "2026-09-20T06:00:00Z",
    latest_closed_candle_close_time: "2026-09-20T06:59:59.999000Z",
    latest_closed_candle_close: "65000.5",
    technical_bias: "NO_TRADE",
    final_decision: null,
    technical_score: 0,
    signal_strength: 0,
    rsi14: 50.0,
    adx14: 15.0,
    breakout_high20: false,
    breakdown_low20: false,
    quality_notes: [],
    matched_conditions: [],
    qualifies: false,
    feature_version: "features-v0.1",
    strategy_version: "trend-baseline-v0.1",
    unavailable_reason: null,
    ...overrides,
  };
}

function scannerResult(
  items: unknown[],
  overrides: Record<string, unknown> = {},
) {
  const list = items as Array<{ status: string; qualifies: boolean }>;
  return {
    contract_version: "daily-scanner-v0.2",
    scanner_version: "daily-scanner-v0.2",
    timeframe: "H1",
    scan_reference_time: "2026-09-20T07:00:00Z",
    universe: ["BTCUSDT", "ETHUSDT", "BNBUSDT", "SOLUSDT"],
    total_markets: 4,
    available_markets: list.filter((i) => i.status === "AVAILABLE").length,
    unavailable_markets: list.filter((i) => i.status === "UNAVAILABLE").length,
    qualifying_markets: list.filter(
      (i) => i.status === "AVAILABLE" && i.qualifies,
    ).length,
    items,
    ...overrides,
  };
}

const FOUR_MARKETS = [
  scannerItem({
    symbol: "BTCUSDT",
    technical_bias: "BUY",
    breakout_high20: true,
    matched_conditions: ["TECHNICAL_BIAS_BUY", "BREAKOUT_HIGH20"],
    qualifies: true,
  }),
  scannerItem({
    symbol: "ETHUSDT",
    technical_bias: "SELL",
    matched_conditions: ["TECHNICAL_BIAS_SELL"],
    qualifies: true,
  }),
  scannerItem({
    symbol: "BNBUSDT",
    technical_bias: "NO_TRADE",
    matched_conditions: [],
    qualifies: false,
  }),
  scannerItem({
    symbol: "SOLUSDT",
    technical_bias: "NO_TRADE",
    breakout_high20: true,
    matched_conditions: ["BREAKOUT_HIGH20"],
    qualifies: true,
  }),
];

test.describe("A6 Daily Market Scanner", () => {
  test("Scenario 1: basic scanner run", async ({ page }) => {
    let scannerCalls = 0;
    await page.route("**/api/scanner**", async (route) => {
      scannerCalls += 1;
      await route.fulfill({ json: scannerResult(FOUR_MARKETS) });
    });

    await page.goto("/scanner");
    expect(scannerCalls).toBe(0);

    await expectSelectedTimeframe(page, "H1");

    await page.getByRole("button", { name: "Jalankan Scanner" }).click();
    await expect(page.getByTestId("scanner-row-BTCUSDT")).toContainText("H1");
    await expect(page.getByTestId("scanner-row-ETHUSDT")).toContainText("H1");
    await expect(page.getByTestId("scanner-row-BNBUSDT")).toContainText("H1");
    await expect(page.getByTestId("scanner-row-SOLUSDT")).toContainText("H1");
    await expect(
      page.getByText(
        "Daftar ini menampilkan kondisi pasar yang memenuhi kriteria teknikal tertentu, bukan sinyal yang tervalidasi atau rekomendasi keuntungan.",
      ),
    ).toBeVisible();
    expect(scannerCalls).toBe(1);

    // D104 Finding 2: breakout/breakdown state is explicitly visible on
    // the market card, not only indirectly via a matched-condition tag
    // -- BTCUSDT has breakout_high20=true, ETHUSDT has it false.
    await expect(
      page.getByRole("columnheader", { name: "Breakout 20-bar" }),
    ).toBeVisible();
    await expect(
      page
        .getByTestId("scanner-row-BTCUSDT")
        .locator('[data-label="Breakout 20-bar"]'),
    ).toHaveText("Terdeteksi");
    await expect(
      page
        .getByTestId("scanner-row-ETHUSDT")
        .locator('[data-label="Breakout 20-bar"]'),
    ).toHaveText("Tidak terdeteksi");
  });

  test("Scenario 2: correct condition tags and semantics, no recommendation copy", async ({
    page,
  }) => {
    await page.route("**/api/scanner**", async (route) => {
      await route.fulfill({ json: scannerResult(FOUR_MARKETS) });
    });

    await page.goto("/scanner");
    await page.getByRole("button", { name: "Jalankan Scanner" }).click();
    await expect(page.getByText("Technical Bias: BUY")).toBeVisible();
    await expect(page.getByText("Technical Bias: SELL")).toBeVisible();
    await expect(
      page.getByText("Breakout struktur 20-bar terdeteksi").first(),
    ).toBeVisible();
    await expect(
      page.getByText(
        "Tidak ada kondisi scanner v0.1 yang terdeteksi pada snapshot ini.",
      ),
    ).toBeVisible();

    const bodyText = await page.locator("body").innerText();
    expect(bodyText).not.toContain("Confidence");
    expect(bodyText).not.toContain("Win Probability");
    expect(bodyText).not.toContain("Profitable Signal");
    expect(bodyText).not.toContain("Best Trade");
  });

  test("Scenario 3: partial unavailable does not fail the whole page", async ({
    page,
  }) => {
    const mixed = [
      scannerItem({ symbol: "BTCUSDT" }),
      scannerItem({
        symbol: "ETHUSDT",
        status: "UNAVAILABLE",
        unavailable_reason: "MARKET_DATA_UNAVAILABLE",
        market_data_as_of: null,
        market_data_provider: null,
        latest_observation: null,
        latest_closed_candle_open_time: null,
        latest_closed_candle_close_time: null,
        latest_closed_candle_close: null,
        technical_bias: null,
        technical_score: null,
        signal_strength: null,
        rsi14: null,
        adx14: null,
        breakout_high20: null,
        breakdown_low20: null,
        feature_version: null,
        strategy_version: null,
      }),
      scannerItem({ symbol: "BNBUSDT" }),
      scannerItem({ symbol: "SOLUSDT" }),
    ];
    await page.route("**/api/scanner**", async (route) => {
      await route.fulfill({ json: scannerResult(mixed) });
    });

    await page.goto("/scanner");
    await page.getByRole("button", { name: "Jalankan Scanner" }).click();
    await expect(page.getByTestId("scanner-row-BTCUSDT")).toContainText("H1");
    await expect(page.getByText("ETHUSDT")).toBeVisible();
    await expect(
      page.getByText("Data pasar belum tersedia untuk snapshot scanner ini."),
    ).toBeVisible();
    await expect(page.getByTestId("scanner-row-BNBUSDT")).toContainText("H1");
    await expect(page.getByTestId("scanner-row-SOLUSDT")).toContainText("H1");
  });

  test("Scenario 4: race safety -- delayed H1 cannot replace a completed H4 result", async ({
    page,
  }) => {
    let resolveH1: (() => void) | null = null;
    await page.route("**/api/scanner?timeframe=H1", async (route) => {
      await new Promise<void>((resolve) => {
        resolveH1 = resolve;
      });
      await route.fulfill({
        json: scannerResult(FOUR_MARKETS, { timeframe: "H1" }),
      });
    });
    await page.route("**/api/scanner?timeframe=H4", async (route) => {
      const h4Items = FOUR_MARKETS.map((item) => ({
        ...(item as Record<string, unknown>),
        timeframe: "H4",
      }));
      await route.fulfill({
        json: scannerResult(h4Items, { timeframe: "H4" }),
      });
    });

    await page.goto("/scanner");
    await page.getByRole("button", { name: "Jalankan Scanner" }).click();

    await selectTimeframe(page, "H4");
    await page.getByRole("button", { name: "Jalankan Scanner" }).click();
    await expect(page.getByTestId("scanner-row-BTCUSDT")).toContainText("H4");

    if (resolveH1) (resolveH1 as () => void)();
    await page.waitForTimeout(200);
    await expect(page.getByTestId("scanner-row-BTCUSDT")).toContainText("H4");
    await expect(page.getByTestId("scanner-row-BTCUSDT")).not.toContainText(
      "H1",
    );
  });

  test("Scenario 5: mobile -- nav accessible, no horizontal overflow, cards readable", async ({
    page,
  }) => {
    await page.setViewportSize({ width: 375, height: 667 });
    await page.route("**/api/scanner**", async (route) => {
      await route.fulfill({ json: scannerResult(FOUR_MARKETS) });
    });

    await page.goto("/scanner");
    await expect(
      page.getByRole("link", { name: "Scanner" }).first(),
    ).toBeVisible();

    await page.getByRole("button", { name: "Jalankan Scanner" }).click();
    await expect(page.getByTestId("scanner-row-BTCUSDT")).toContainText("H1");

    const overflow = await page.evaluate(
      () =>
        document.documentElement.scrollWidth >
        document.documentElement.clientWidth,
    );
    expect(overflow).toBe(false);
  });

  test("Scenario 6: network boundary -- only /api/scanner is called for scanner data", async ({
    page,
  }) => {
    const forbiddenCalls: string[] = [];
    await page.route("**/api/analysis/**", async (route) => {
      forbiddenCalls.push(route.request().url());
      await route.abort();
    });
    await page.route("**/api/explanations/**", async (route) => {
      forbiddenCalls.push(route.request().url());
      await route.abort();
    });
    await page.route("**/api/chart-review/**", async (route) => {
      forbiddenCalls.push(route.request().url());
      await route.abort();
    });
    await page.route("**/api/history/**", async (route) => {
      forbiddenCalls.push(route.request().url());
      await route.abort();
    });
    await page.route("**/api/history", async (route) => {
      forbiddenCalls.push(route.request().url());
      await route.abort();
    });
    await page.route("**/api/scanner**", async (route) => {
      await route.fulfill({ json: scannerResult(FOUR_MARKETS) });
    });

    await page.goto("/scanner");
    await page.getByRole("button", { name: "Jalankan Scanner" }).click();
    await expect(page.getByTestId("scanner-row-BTCUSDT")).toContainText("H1");
    expect(forbiddenCalls).toEqual([]);
  });
});
