import { expect, type Locator, type Page } from "@playwright/test";

/**
 * Behaviour-level drivers for the D163G controls, for Playwright.
 *
 * Mirrors `tests/support/controls.tsx`: the market selector is a
 * searchable combobox and the timeframe control is a chip radiogroup, so
 * specs drive them the way a person does instead of through a native
 * `<select>`'s API.
 */

/** Catalog value -> the label the selector renders for it. */
export const MARKET_LABEL: Record<string, string> = {
  "CRYPTO:BTCUSDT": "BTC/USDT",
  "CRYPTO:ETHUSDT": "ETH/USDT",
  "CRYPTO:BNBUSDT": "BNB/USDT",
  "CRYPTO:SOLUSDT": "SOL/USDT",
  "CROSS_ASSET:EURUSD": "EUR/USD",
  "CROSS_ASSET:GBPUSD": "GBP/USD",
  "CROSS_ASSET:USDJPY": "USD/JPY",
  "CROSS_ASSET:AUDUSD": "AUD/USD",
  "CROSS_ASSET:XAUUSD": "Gold (XAU/USD)",
  "CROSS_ASSET:XAGUSD": "Silver (XAG/USD)",
  "CROSS_ASSET:WTIUSD": "WTI Crude Oil",
  "CROSS_ASSET:BRENTUSD": "Brent Crude Oil",
  "CROSS_ASSET:SPX": "S&P 500",
  "CROSS_ASSET:NDX": "Nasdaq 100 (NDX cash index)",
  "CROSS_ASSET:US100": "Nasdaq 100 (US100)",
  "CROSS_ASSET:DJI": "Dow Jones Industrial Average",
  "CROSS_ASSET:DAX40": "DAX 40",
};

export function marketTrigger(page: Page, label = "Market"): Locator {
  return page.getByRole("combobox", { name: label, exact: true });
}

/** Open the market list and return its listbox. */
export async function openMarketList(page: Page, label = "Market"): Promise<Locator> {
  const trigger = marketTrigger(page, label);
  if ((await trigger.getAttribute("aria-expanded")) !== "true") {
    await trigger.click();
  }
  return page.getByRole("listbox");
}

/** Select a market by its catalog value. */
export async function selectMarket(
  page: Page,
  value: string,
  label = "Market",
): Promise<void> {
  const list = await openMarketList(page, label);
  const name = MARKET_LABEL[value] ?? value;
  await list.getByRole("option", { name, exact: true }).click();
  await expect(marketTrigger(page, label)).toHaveAttribute(
    "aria-expanded",
    "false",
  );
}

/** Every option label currently offered. */
export async function marketOptionLabels(
  page: Page,
  label = "Market",
): Promise<string[]> {
  const list = await openMarketList(page, label);
  return list.getByRole("option").allInnerTexts();
}

export function timeframeGroup(page: Page, name = "Timeframe"): Locator {
  return page.getByRole("radiogroup", { name });
}

/** Timeframe chip labels currently offered. */
export async function timeframeLabels(
  page: Page,
  name = "Timeframe",
): Promise<string[]> {
  return timeframeGroup(page, name).getByRole("radio").allInnerTexts();
}

/** Pick a timeframe chip by its canonical code prefix. */
export async function selectTimeframe(
  page: Page,
  code: string,
  name = "Timeframe",
): Promise<void> {
  await timeframeGroup(page, name)
    .getByRole("radio")
    .filter({ hasText: new RegExp(`^${code}\\b`) })
    .first()
    .click();
}

/** Assert which timeframe chip is selected, by label prefix. */
export async function expectSelectedTimeframe(
  page: Page,
  label: string,
  name = "Timeframe",
): Promise<void> {
  await expect(
    timeframeGroup(page, name).getByRole("radio", { checked: true }),
  ).toHaveText(new RegExp(`^${label}`));
}

/** Whether the timeframe chips are locked to a single verified interval. */
export async function expectTimeframeLocked(
  page: Page,
  name = "Timeframe",
): Promise<void> {
  const chips = timeframeGroup(page, name).getByRole("radio");
  await expect(chips).toHaveCount(1);
  await expect(chips.first()).toBeDisabled();
}
