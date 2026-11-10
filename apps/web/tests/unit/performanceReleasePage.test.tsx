import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { cleanup, render, screen, within } from "@testing-library/react";
import { LOCAL_RELEASE_PREVIEW_ENV_VAR, PUBLIC_RELEASE_ENV_VAR } from "../../lib/server/performanceGate";

class NotFound extends Error {}
vi.mock("next/navigation", () => ({ notFound: () => { throw new NotFound("NEXT_NOT_FOUND"); } }));
const loadHistoricalEvidence = vi.hoisted(() => vi.fn());
const loadForwardEvidence = vi.hoisted(() => vi.fn());
const readHistoricalRelease = vi.hoisted(() => vi.fn());
vi.mock("../../lib/server/performanceEvidence", () => ({ loadHistoricalEvidence, loadForwardEvidence }));
vi.mock("../../lib/server/publicHistoricalRelease", () => ({ readHistoricalRelease }));

const rate = { value: "0.5", numerator: 1, denominator: 2, sample_size: 2, suppressed: false, suppression_reason: null };
const released = {
  artifactSha256: "a".repeat(64),
  release: {
    schema_version: "a13c-historical-release-v1",
    release_id: "a10b5-crypto-tp1-2022-2024-v1",
    evidence_class: "HISTORICAL_SIMULATED",
    population: "risk-v0.3/TP1",
    asset_class: "CRYPTO",
    window: { start: "2022-01-01T00:00:00+00:00", end: "2025-01-01T00:00:00+00:00" },
    provenance: { aggregation_contract_version: "a10b5-full-replay-aggregation-v0.1", outcome_policy_version: "historical-outcome-policy-v0.2" },
    metrics: { tp_vs_sl: rate, resolution_rate: rate },
    warnings: [],
  },
};

async function page(params: Record<string, string> = {}) {
  const { default: PerformancePage } = await import("../../app/performance/page");
  return render(await PerformancePage({ searchParams: Promise.resolve(params) }));
}

beforeEach(() => {
  loadHistoricalEvidence.mockReset();
  loadForwardEvidence.mockReset();
  readHistoricalRelease.mockReset();
  delete process.env.VSIGNAL_PERFORMANCE_UI_ENABLED;
  delete process.env.VSIGNAL_PERFORMANCE_SHOWCASE;
  process.env[LOCAL_RELEASE_PREVIEW_ENV_VAR] = "true";
  process.env.VSIGNAL_LOCAL_RELEASE_BIND_ADDRESS = "127.0.0.1";
  readHistoricalRelease.mockReturnValue(released);
});

afterEach(() => {
  cleanup();
  delete process.env[LOCAL_RELEASE_PREVIEW_ENV_VAR];
  delete process.env[PUBLIC_RELEASE_ENV_VAR];
  delete process.env.VSIGNAL_LOCAL_RELEASE_BIND_ADDRESS;
});

describe("historical release page", () => {
  it("renders only the fixed published rates, provenance and unavailable trade Win Rate", async () => {
    await page({ evidence: "forward", dimension: "instrument", row: "BTCUSDT", mode: "authorized" });
    expect(readHistoricalRelease).toHaveBeenCalledWith("local_preview");
    expect(loadHistoricalEvidence).not.toHaveBeenCalled();
    expect(loadForwardEvidence).not.toHaveBeenCalled();
    expect(within(screen.getByTestId("metric-tp-vs-sl")).getByText("50.0%")).toBeInTheDocument();
    expect(within(screen.getByTestId("metric-resolution-rate")).getByText("50.0%")).toBeInTheDocument();
    expect(screen.getByText("risk-v0.3/TP1")).toBeInTheDocument();
    expect(screen.queryByText("Forward observed evidence")).not.toBeInTheDocument();
    const trading = screen.getByRole("region", { name: "Simulated Trade Win Rate" });
    expect(trading).toHaveTextContent("N/A — execution and cost evidence not independently validated");
    expect(trading.textContent).not.toMatch(/\d|%/);
  });

  it("falls back to zero-fetch Showcase for missing or unapproved releases", async () => {
    readHistoricalRelease.mockReturnValue(null);
    await page();
    expect(screen.getByText(/Interactive UI Preview — No analytics data loaded/)).toBeInTheDocument();
    expect(loadHistoricalEvidence).not.toHaveBeenCalled();
    expect(loadForwardEvidence).not.toHaveBeenCalled();
    cleanup();
    delete process.env[LOCAL_RELEASE_PREVIEW_ENV_VAR];
    process.env[PUBLIC_RELEASE_ENV_VAR] = "true";
    await page({ evidence: "forward" });
    expect(readHistoricalRelease).toHaveBeenCalledWith("public");
    expect(screen.getByText(/Interactive UI Preview — No analytics data loaded/)).toBeInTheDocument();
    expect(loadHistoricalEvidence).not.toHaveBeenCalled();
    expect(loadForwardEvidence).not.toHaveBeenCalled();
  });
});
