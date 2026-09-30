import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

/**
 * Behaviour-level drivers for the D163G controls.
 *
 * The market selector became a searchable `combobox`/`listbox` pair and the
 * timeframe control became a chip `radiogroup`, so tests drive them the way
 * a person does -- open, pick, assert -- instead of reaching for a native
 * `<select>`'s DOM. Asserting through these helpers keeps the tests about
 * behaviour, so a later restyle does not rewrite the suite again.
 */

/** The market combobox trigger. */
export function marketTrigger(label = "Market"): HTMLElement {
  return screen.getByRole("combobox", { name: label });
}

/** Open the market list and return its `listbox`. */
export async function openMarketList(label = "Market"): Promise<HTMLElement> {
  const trigger = marketTrigger(label);
  if (trigger.getAttribute("aria-expanded") !== "true") {
    await userEvent.click(trigger);
  }
  return screen.getByRole("listbox");
}

/** Every option label currently offered, in visual order. */
export async function marketOptionLabels(label = "Market"): Promise<string[]> {
  const list = await openMarketList(label);
  return within(list)
    .getAllByRole("option")
    .map((option) => option.textContent?.trim() ?? "");
}

/** The group headings currently offered, in visual order. */
export async function marketGroupLabels(label = "Market"): Promise<string[]> {
  const list = await openMarketList(label);
  return Array.from(list.querySelectorAll("p")).map(
    (heading) => heading.textContent?.trim() ?? "",
  );
}

/** Select a market by its catalog value, e.g. `CROSS_ASSET:EURUSD`. */
export async function selectMarket(
  value: string,
  label = "Market",
): Promise<void> {
  const list = await openMarketList(label);
  const option = within(list)
    .getAllByRole("option")
    .find((candidate) => candidate.textContent !== null && matches(candidate, value));
  if (!option) {
    throw new Error(`market option not found for value: ${value}`);
  }
  await userEvent.click(option);
}

/**
 * Options no longer carry their wire value in the DOM, so a value is matched
 * through the catalog label the selector renders for it.
 */
function matches(option: HTMLElement, value: string): boolean {
  const label = option.textContent?.trim() ?? "";
  return label === VALUE_TO_LABEL[value] || label === value;
}

/**
 * Catalog value -> rendered label. Kept explicit so a label change that would
 * silently break market selection fails loudly here instead.
 */
export const VALUE_TO_LABEL: Record<string, string> = {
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

/** The timeframe chips, as a radiogroup. */
export function timeframeGroup(name = "Timeframe"): HTMLElement {
  return screen.getByRole("radiogroup", { name });
}

/** Timeframe chip labels currently offered. */
export function timeframeLabels(name = "Timeframe"): string[] {
  return within(timeframeGroup(name))
    .getAllByRole("radio")
    .map((chip) => chip.textContent?.trim() ?? "");
}

/** The currently selected timeframe chip's label. */
export function selectedTimeframe(name = "Timeframe"): string | undefined {
  return within(timeframeGroup(name))
    .getAllByRole("radio")
    .find((chip) => chip.getAttribute("aria-checked") === "true")
    ?.textContent?.trim();
}

/** Pick a timeframe chip whose label starts with the canonical code. */
export async function selectTimeframe(
  code: string,
  name = "Timeframe",
): Promise<void> {
  const chip = within(timeframeGroup(name))
    .getAllByRole("radio")
    .find((candidate) => (candidate.textContent ?? "").trim().startsWith(code));
  if (!chip) throw new Error(`timeframe chip not found: ${code}`);
  await userEvent.click(chip);
}

/** Whether the timeframe chips are currently locked to a single interval. */
export function timeframeDisabled(name = "Timeframe"): boolean {
  return within(timeframeGroup(name))
    .getAllByRole("radio")
    .every((chip) => chip.hasAttribute("disabled"));
}

/** The chip that currently holds the group's single tab stop. */
export function timeframeTabStop(name = "Timeframe"): HTMLElement | undefined {
  return within(timeframeGroup(name))
    .getAllByRole("radio")
    .find((chip) => chip.getAttribute("tabindex") === "0");
}
