import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { cleanup, render, screen, within } from "@testing-library/react";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import type {
  ForwardAnalyticsResponse,
  HistoricalAnalyticsResponse,
} from "../../lib/contracts/performance";

const fixtures = JSON.parse(
  readFileSync(join(__dirname, "..", "fixtures", "performance.json"), "utf-8"),
);
const HISTORICAL = fixtures.historical as HistoricalAnalyticsResponse;
const FORWARD = fixtures.forward as ForwardAnalyticsResponse;

/** `notFound()` throws in Next; mirror that so the gate is observable. */
class NotFound extends Error {}

vi.mock("next/navigation", () => ({
  notFound: () => {
    throw new NotFound("NEXT_NOT_FOUND");
  },
}));

const loadHistoricalEvidence = vi.hoisted(() => vi.fn());
const loadForwardEvidence = vi.hoisted(() => vi.fn());

vi.mock("../../lib/server/performanceEvidence", () => ({
  loadHistoricalEvidence,
  loadForwardEvidence,
}));

type Params = Record<string, string | string[] | undefined>;

async function renderPage(params: Params = {}) {
  const { default: PerformancePage } = await import(
    "../../app/performance/page"
  );
  const element = await PerformancePage({
    searchParams: Promise.resolve(params),
  });
  return render(element);
}

beforeEach(() => {
  loadHistoricalEvidence.mockReset();
  loadForwardEvidence.mockReset();
  loadHistoricalEvidence.mockResolvedValue({ ok: true, data: HISTORICAL });
  loadForwardEvidence.mockResolvedValue({ ok: true, data: FORWARD });
  process.env.VSIGNAL_PERFORMANCE_UI_ENABLED = "true";
});

afterEach(() => {
  cleanup();
  delete process.env.VSIGNAL_PERFORMANCE_UI_ENABLED;
});

describe("the /performance gate", () => {
  it("is a framework 404 when the gate is off, and reads nothing", async () => {
    delete process.env.VSIGNAL_PERFORMANCE_UI_ENABLED;
    await expect(renderPage()).rejects.toThrow(NotFound);
    // Fail closed *before* the read: a disabled surface must not even
    // ask the engine for sealed evidence.
    expect(loadHistoricalEvidence).not.toHaveBeenCalled();
    expect(loadForwardEvidence).not.toHaveBeenCalled();
  });

  it("stays a 404 for a value that is not exactly 'true'", async () => {
    process.env.VSIGNAL_PERFORMANCE_UI_ENABLED = "TRUE";
    await expect(renderPage()).rejects.toThrow(NotFound);
  });
});

describe("evidence separation", () => {
  it("renders the historical population alone by default", async () => {
    await renderPage();
    expect(
      screen.getByRole("heading", { name: "Historical simulated evidence" }),
    ).toBeInTheDocument();
    expect(
      screen.queryByRole("heading", { name: "Forward observed evidence" }),
    ).not.toBeInTheDocument();
    expect(loadForwardEvidence).not.toHaveBeenCalled();
  });

  it("renders the forward population alone when it is selected", async () => {
    await renderPage({ evidence: "forward" });
    expect(
      screen.getByRole("heading", { name: "Forward observed evidence" }),
    ).toBeInTheDocument();
    expect(
      screen.queryByRole("heading", { name: "Historical simulated evidence" }),
    ).not.toBeInTheDocument();
    expect(loadHistoricalEvidence).not.toHaveBeenCalled();
  });

  it("offers no control that would combine the two populations", async () => {
    await renderPage();
    const options = screen
      .getAllByRole("radio")
      .map((input) => (input as HTMLInputElement).value);
    expect(options).toContain("historical");
    expect(options).toContain("forward");
    expect(options).not.toContain("both");
    expect(options).not.toContain("combined");
    expect(options).not.toContain("all");
    // Nor a submitted field that could ask for both at once.
    expect(
      document.querySelectorAll("input[name='evidence']"),
    ).toHaveLength(2);
    expect(document.querySelector("input[name='evidence'][type='checkbox']")).toBeNull();
  });

  it("asks for the selected target without renaming the stored level", async () => {
    await renderPage({ evidence: "forward", target: "CRYPTO_TP3" });
    expect(loadForwardEvidence).toHaveBeenCalledWith({
      family: "CRYPTO",
      level: "3",
    });
  });

  it("keeps crypto and cross-asset populations on separate requests", async () => {
    await renderPage({ target: "CROSS_ASSET_PRIMARY" });
    expect(loadHistoricalEvidence).toHaveBeenCalledWith({
      population: "CROSS_ASSET_PRIMARY_TARGET/PRIMARY",
      dimension: "asset_class",
    });
  });
});

describe("metric presentation", () => {
  it("shows a published rate with its numerator, denominator and sample size", async () => {
    await renderPage({ evidence: "forward" });
    const card = screen.getByTestId("metric-resolution-rate");
    expect(card).toHaveTextContent("70.0%");
    expect(card).toHaveTextContent("21 / 30");
    expect(card).toHaveTextContent("Sample size 30");
  });

  it("never renders a suppressed rate as a percentage", async () => {
    await renderPage({ evidence: "forward" });
    const card = screen.getByTestId("metric-tp-vs-sl");
    expect(card).toHaveAttribute("data-suppressed", "true");
    expect(card).toHaveTextContent("Insufficient evidence");
    expect(card).toHaveTextContent("21 of 30 needed");
    expect(card.textContent).not.toMatch(/%/);
    expect(card.textContent).not.toMatch(/\b0\b/);
    // No bar, no meter, no colour-only signal standing in for a value.
    expect(card.querySelector("progress, meter, [role='progressbar']")).toBeNull();
  });

  it("renders a genuine zero as 0.0%, distinct from insufficient evidence", async () => {
    // The NEWS slice has a real zero numerator over 1,200 candidates.
    await renderPage({ dimension: "requested_strategy", row: "NEWS" });
    const card = screen.getByTestId("metric-signal-coverage");
    expect(card).toHaveAttribute("data-suppressed", "false");
    expect(card).toHaveTextContent("0.0%");
    expect(card).toHaveTextContent("0 / 1200");
  });

  it("keeps TP-vs-SL beside Resolution Rate and its denominator", async () => {
    await renderPage({ evidence: "forward" });
    const tp = screen.getByTestId("metric-tp-vs-sl");
    const resolution = screen.getByTestId("metric-resolution-rate");
    expect(tp.parentElement).toBe(resolution.parentElement);
    expect(resolution).toHaveTextContent("/ 30");
  });

  it("states that Signal Coverage is absent rather than showing a hole", async () => {
    await renderPage({ dimension: "requested_strategy" });
    const card = screen.getByTestId("metric-signal-coverage");
    expect(card).toHaveTextContent("—");
    expect(card).toHaveTextContent(/no coverage denominator is published/i);
  });

  it("shows pending targets as a count, never as an outcome", async () => {
    await renderPage({ evidence: "forward" });
    expect(screen.getByText(/Pending — not yet settled: 2/)).toBeInTheDocument();
    const context = screen.getAllByTestId("outcome-context")[0];
    expect(within(context).getByText("Open (pending)")).toBeInTheDocument();
  });

  it("publishes every outcome state, including those in no denominator", async () => {
    await renderPage({ evidence: "forward" });
    const context = screen.getAllByTestId("outcome-context")[0];
    for (const label of [
      "TP hit",
      "SL hit",
      "Expired",
      "Ambiguous",
      "Insufficient data",
      "Open (pending)",
      "Resolved",
      "Settled",
    ]) {
      expect(within(context).getByText(label)).toBeInTheDocument();
    }
  });
});

describe("warnings and provenance", () => {
  it("shows the published historical warnings in words", async () => {
    await renderPage({ dimension: "requested_strategy" });
    expect(screen.getByText(/Fewer than 10,000 resolved outcomes/)).toBeInTheDocument();
    expect(screen.getByText(/by design, not through failure/)).toBeInTheDocument();
    expect(screen.getByText(/funnel measurement, not a hit rate/)).toBeInTheDocument();
  });

  it("shows the forward suppression warning", async () => {
    await renderPage({ evidence: "forward" });
    expect(
      screen.getByText(/below its display minimum and carries no value/),
    ).toBeInTheDocument();
  });

  it("states the sealed report identity and the fixed window", async () => {
    await renderPage();
    expect(
      screen.getByText(
        "bcb7d477dd09154f94e097efc4c7cdbd0039560771fd01cec5722504a0ea8973",
      ),
    ).toBeInTheDocument();
    expect(
      screen.getAllByText("2022-01-01T00:00:00+00:00").length,
    ).toBeGreaterThan(0);
    expect(screen.getByText("historical-dataset-v0.1")).toBeInTheDocument();
  });

  it("states the forward policy versions and the providers actually observed", async () => {
    await renderPage({ evidence: "forward" });
    expect(screen.getByText("forward-outcome-policy-v0.1")).toBeInTheDocument();
    expect(screen.getByText("forward-opportunity-v0.1")).toBeInTheDocument();
    expect(screen.getByText("BINANCE_SPOT")).toBeInTheDocument();
  });

  it("carries the mandatory disclosure and the sample-threshold note", async () => {
    await renderPage();
    expect(
      screen.getByText(/not a forecast, not a profitability result/),
    ).toBeInTheDocument();
    expect(
      screen.getByText(/display convention, not statistical significance/),
    ).toBeInTheDocument();
  });

  it("offers no arbitrary historical date range", async () => {
    await renderPage();
    expect(screen.queryByLabelText(/date/i)).not.toBeInTheDocument();
    expect(document.querySelector("input[type='date']")).toBeNull();
  });
});

describe("unavailable and withheld states", () => {
  it("presents a withheld population as a valid outcome, not an error", async () => {
    loadForwardEvidence.mockResolvedValue({
      ok: false,
      code: "POPULATION_BELOW_DISCLOSURE_FLOOR",
    });
    await renderPage({ evidence: "forward" });
    const card = screen.getByTestId("performance-unavailable");
    expect(card).toHaveAttribute("data-tone", "default");
    expect(card).toHaveTextContent("below the disclosure minimum");
    // Counts are withheld as well as rates, so none appear.
    expect(card.textContent).not.toMatch(/\d+ \/ \d+/);
    expect(
      screen.queryByRole("heading", { name: "Forward observed evidence" }),
    ).not.toBeInTheDocument();
  });

  it("says the analytics endpoints are not enabled when the engine has not mounted them", async () => {
    loadForwardEvidence.mockResolvedValue({
      ok: false,
      code: "ANALYTICS_NOT_ENABLED",
    });
    await renderPage({ evidence: "forward" });
    expect(screen.getByTestId("performance-unavailable")).toHaveTextContent(
      /endpoints stay unmounted/,
    );
  });

  it("announces a genuine transport failure as an error and shows no number", async () => {
    loadHistoricalEvidence.mockResolvedValue({
      ok: false,
      code: "ENGINE_UPSTREAM_ERROR",
    });
    await renderPage();
    const card = screen.getByTestId("performance-unavailable");
    expect(card).toHaveAttribute("data-tone", "danger");
    expect(card).toHaveAttribute("role", "alert");
    expect(screen.queryByTestId("metric-tp-vs-sl")).not.toBeInTheDocument();
  });

  it("discards a contract mismatch rather than rendering what parsed", async () => {
    loadHistoricalEvidence.mockResolvedValue({
      ok: false,
      code: "EVIDENCE_CONTRACT_MISMATCH",
    });
    await renderPage();
    expect(screen.getByTestId("performance-unavailable")).toHaveTextContent(
      /did not match the accepted evidence contract/,
    );
    expect(screen.queryByTestId("historical-breakdown")).not.toBeInTheDocument();
  });

  it("keeps the selectors usable while evidence is unavailable", async () => {
    loadHistoricalEvidence.mockResolvedValue({
      ok: false,
      code: "HISTORICAL_EVIDENCE_UNAVAILABLE",
    });
    await renderPage();
    expect(screen.getByTestId("performance-apply")).toBeEnabled();
    expect(screen.getAllByRole("radio").length).toBeGreaterThan(0);
  });
});

describe("the breakdown table", () => {
  it("is a real table with scope'd headers and a population caption", async () => {
    await renderPage({ dimension: "requested_strategy" });
    const table = screen.getByTestId("historical-breakdown");
    expect(table.tagName).toBe("TABLE");
    expect(table.querySelector("caption")?.textContent).toContain(
      "risk-v0.3/TP1",
    );
    expect(table.querySelector("caption")?.textContent).toContain(
      "2022-01-01T00:00:00+00:00",
    );
    for (const header of Array.from(table.querySelectorAll("thead th"))) {
      expect(header).toHaveAttribute("scope", "col");
    }
    for (const header of Array.from(table.querySelectorAll("tbody th"))) {
      expect(header).toHaveAttribute("scope", "row");
    }
  });

  it("keeps the server's row order", async () => {
    await renderPage({ dimension: "requested_strategy" });
    const rows = Array.from(
      screen
        .getByTestId("historical-breakdown")
        .querySelectorAll("tbody th[scope='row']"),
    ).map((cell) => cell.textContent);
    expect(rows).toEqual(["TREND_FOLLOWING", "NEWS"]);
  });

  it("labels every cell for the mobile card layout that hides the header row", async () => {
    await renderPage({ dimension: "requested_strategy" });
    const table = screen.getByTestId("historical-breakdown");
    const headers = Array.from(table.querySelectorAll("thead th")).map(
      (cell) => cell.textContent,
    );
    for (const row of Array.from(table.querySelectorAll("tbody tr"))) {
      const labels = Array.from(row.querySelectorAll("th, td")).map((cell) =>
        cell.getAttribute("data-label"),
      );
      expect(labels).toEqual(headers);
    }
  });

  it("marks an unpublished cell as unpublished rather than zero", async () => {
    await renderPage({ dimension: "requested_strategy" });
    const table = screen.getByTestId("historical-breakdown");
    expect(within(table).getAllByText("Not published").length).toBeGreaterThan(0);
  });
});

describe("forbidden claims", () => {
  it("renders no win rate, accuracy, profitability or predictive claim", async () => {
    for (const params of [{}, { evidence: "forward" }]) {
      cleanup();
      await renderPage(params as Params);
      const text = document.body.textContent ?? "";
      // A naive word ban would fail the mandatory disclosure itself,
      // which must say "not a profitability result" and "not a
      // forecast". These are the forbidden *affirmative* claims only --
      // the same distinction the A4 copy-regression suite draws.
      for (const forbidden of [
        "win rate",
        "winrate",
        "accuracy",
        "profitable",
        "profit target",
        "sharpe",
        "expectancy",
        "pnl",
        "p&l",
        "proven edge",
        "predicted",
        "prediction",
        "probability",
      ]) {
        expect(text.toLowerCase()).not.toContain(forbidden);
      }
    }
  });

  it("renders no illustrative or placeholder value in the loading state", async () => {
    const { default: PerformanceLoading } = await import(
      "../../app/performance/loading"
    );
    render(<PerformanceLoading />);
    const text = document.body.textContent ?? "";
    expect(text).not.toMatch(/\d/);
    expect(screen.getByTestId("performance-loading")).toHaveAttribute(
      "aria-busy",
      "true",
    );
  });
});
