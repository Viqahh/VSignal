import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { cleanup, render, screen } from "@testing-library/react";
import { performanceMode } from "../../lib/server/performanceGate";

class NotFound extends Error {}
vi.mock("next/navigation", () => ({ notFound: () => { throw new NotFound(); } }));
const historical = vi.hoisted(() => vi.fn());
const forward = vi.hoisted(() => vi.fn());
vi.mock("../../lib/server/performanceEvidence", () => ({ loadHistoricalEvidence: historical, loadForwardEvidence: forward }));

async function page(params: Record<string, string | undefined> = {}) {
  const { default: PerformancePage } = await import("../../app/performance/page");
  return render(await PerformancePage({ searchParams: Promise.resolve(params) }));
}

beforeEach(() => {
  historical.mockReset(); forward.mockReset();
  process.env.VSIGNAL_PERFORMANCE_SHOWCASE = "true";
  delete process.env.VSIGNAL_PERFORMANCE_UI_ENABLED;
});
afterEach(() => {
  cleanup();
  delete process.env.VSIGNAL_PERFORMANCE_SHOWCASE;
  delete process.env.VSIGNAL_PERFORMANCE_UI_ENABLED;
});

it("keeps OFF, SHOWCASE, and AUTHORIZED distinct", async () => {
  delete process.env.VSIGNAL_PERFORMANCE_SHOWCASE;
  expect(performanceMode()).toBe("off");
  await expect(page()).rejects.toThrow(NotFound);
  process.env.VSIGNAL_PERFORMANCE_SHOWCASE = "true";
  process.env.VSIGNAL_PERFORMANCE_UI_ENABLED = "true";
  expect(performanceMode()).toBe("off");
  await expect(page()).rejects.toThrow(NotFound);
  delete process.env.VSIGNAL_PERFORMANCE_SHOWCASE;
  historical.mockResolvedValue({ ok: false, code: "ANALYTICS_NOT_ENABLED" });
  await page();
  expect(historical).toHaveBeenCalledTimes(1);
});

it("renders a useful compact public page without any evidence read or fake result", async () => {
  await page();
  expect(screen.getByRole("heading", { level: 1, name: "Signal Performance" })).toBeInTheDocument();
  expect(screen.getByText(/public analytics data is not yet available/)).toBeInTheDocument();
  expect(screen.getByText("Reading signal results")).toBeInTheDocument();
  expect(screen.getByRole("link", { name: "View account Trading Performance" })).toHaveAttribute("href", "/account#kinerja");
  expect(screen.queryByTestId("tp-hit-chart")).not.toBeInTheDocument();
  expect(screen.queryByTestId("historical-breakdown")).not.toBeInTheDocument();
  expect(screen.queryByTestId("metric-tp-vs-sl")).not.toBeInTheDocument();
  expect(historical).not.toHaveBeenCalled(); expect(forward).not.toHaveBeenCalled();
});

it("changes only the selected explanation, never the evidence mode", async () => {
  for (const params of [
    { evidence: "forward", target: "CRYPTO_TP3" },
    { evidence: "historical", dimension: "timeframe", target: "CROSS_ASSET_PRIMARY" },
    { mode: "authorized", evidence: "forward" },
  ]) {
    cleanup(); await page(params);
    expect(screen.getByRole("form", { name: "Evaluation selection" })).toHaveAttribute("action", "/performance");
    expect(historical).not.toHaveBeenCalled(); expect(forward).not.toHaveBeenCalled();
  }
});

it("keeps private source identity and result values out of showcase HTML", async () => {
  await page();
  const body = document.body.textContent ?? "";
  for (const forbidden of ["6c362468", "bcb7d477", "risk-v0.3", "2022-01-01", "BINANCE", "42.5%"])
    expect(body).not.toContain(forbidden);
  expect(body).toContain("Unavailable data is different from a zero result");
});
