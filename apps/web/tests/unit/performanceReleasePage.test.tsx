import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { cleanup, render, screen, within } from "@testing-library/react";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { performanceMode } from "../../lib/server/performanceGate";

class NotFound extends Error {}
vi.mock("next/navigation", () => ({ notFound: () => { throw new NotFound("NEXT_NOT_FOUND"); } }));
const loadHistoricalEvidence = vi.hoisted(() => vi.fn());
const loadForwardEvidence = vi.hoisted(() => vi.fn());
const readHistoricalRelease = vi.hoisted(() => vi.fn());
vi.mock("../../lib/server/performanceEvidence", () => ({ loadHistoricalEvidence, loadForwardEvidence }));
vi.mock("../../lib/server/publicHistoricalRelease", async (original) => ({
  ...await original<typeof import("../../lib/server/publicHistoricalRelease")>(), readHistoricalRelease,
}));
vi.mock("../../lib/server/performanceGate", async (original) => ({
  ...await original<typeof import("../../lib/server/performanceGate")>(),
  performanceMode: vi.fn(),
}));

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
const historical = JSON.parse(readFileSync(join(__dirname, "..", "fixtures", "performance.json"), "utf8")).historical;

async function page(params: Record<string, string> = {}) {
  const { default: PerformancePage } = await import("../../app/performance/page");
  return render(await PerformancePage({ searchParams: Promise.resolve(params) }));
}

beforeEach(() => {
  loadHistoricalEvidence.mockReset();
  loadForwardEvidence.mockReset();
  readHistoricalRelease.mockReset();
  vi.mocked(performanceMode).mockReturnValue("local_historical_preview");
  readHistoricalRelease.mockReturnValue(released);
});

afterEach(() => {
  cleanup();
  vi.mocked(performanceMode).mockReset();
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
    vi.mocked(performanceMode).mockReturnValue("public_historical_release");
    await page({ evidence: "forward" });
    expect(readHistoricalRelease).toHaveBeenCalledWith("public");
    expect(screen.getByText(/Interactive UI Preview — No analytics data loaded/)).toBeInTheDocument();
    expect(loadHistoricalEvidence).not.toHaveBeenCalled();
    expect(loadForwardEvidence).not.toHaveBeenCalled();
  });

  it("renders the finite interactive preview from artifact rows without an engine read", async () => {
    readHistoricalRelease.mockReturnValue({
      artifactSha256: "a".repeat(64),
      release: {
        schema_version: "a13c-historical-interactive-v2",
        release_id: "a10b5-historical-interactive-2022-2024-v2",
        slices: [{ ...historical, population: "risk-v0.3/TP2", dimension: "instrument" }],
      },
    });
    await page({ target: "CRYPTO_TP2", dimension: "instrument", row: "TREND_FOLLOWING" });
    expect(screen.getByTestId("metric-evidence-status")).toHaveTextContent("risk-v0.3/TP2 · TREND_FOLLOWING");
    expect(screen.getByTestId("historical-breakdown").querySelector('[data-key="TREND_FOLLOWING"]')?.closest("tr")).toHaveAttribute("data-selected", "true");
    expect(loadHistoricalEvidence).not.toHaveBeenCalled();
    expect(loadForwardEvidence).not.toHaveBeenCalled();
    cleanup();
    await page({ target: "CRYPTO_TP2", dimension: "year" });
    expect(screen.getByTestId("performance-unavailable")).toHaveTextContent("instrument and timeframe rows only");
    cleanup();
    vi.mocked(performanceMode).mockReturnValue("public_historical_release");
    await page({ target: "CRYPTO_TP2", dimension: "instrument" });
    expect(screen.getByText(/Interactive UI Preview — No analytics data loaded/)).toBeInTheDocument();
    expect(loadHistoricalEvidence).not.toHaveBeenCalled();
  });

  it("renders only an approved public row without private provenance or A12 reads", async () => {
    vi.mocked(performanceMode).mockReturnValue("public_historical_release");
    readHistoricalRelease.mockReturnValue({ artifactSha256: "a".repeat(64), release: {
      schema_version: "a13c-historical-public-v2", release_id: "a13c-historical-public-fixture",
      slices: [{ evidence_class: "HISTORICAL_SIMULATED", population: "risk-v0.3/TP2",
        dimension: "instrument", window: historical.window,
        provenance: { aggregation_contract_version: historical.provenance.aggregation_contract_version,
          outcome_policy_version: historical.provenance.outcome_policy_version },
        breakdowns: [{ key: "TREND_FOLLOWING", metrics: historical.breakdowns[0].metrics, warnings: [] }],
      }],
    } });
    await page({ target: "CRYPTO_TP2", dimension: "instrument", row: "TREND_FOLLOWING" });
    expect(screen.getByTestId("metric-evidence-status")).toHaveTextContent("risk-v0.3/TP2 · TREND_FOLLOWING");
    expect(screen.getByText("Release SHA-256")).toBeInTheDocument();
    expect(screen.queryByText("Report hash")).not.toBeInTheDocument();
    expect(screen.queryByText("Dataset version")).not.toBeInTheDocument();
    expect(loadHistoricalEvidence).not.toHaveBeenCalled();
    expect(loadForwardEvidence).not.toHaveBeenCalled();
    cleanup();
    await page({ target: "CRYPTO_TP3", dimension: "instrument" });
    expect(screen.getByTestId("performance-unavailable")).toHaveTextContent("explicitly approved");
    expect(screen.queryByTestId("metric-tp-vs-sl")).not.toBeInTheDocument();
  });
});
