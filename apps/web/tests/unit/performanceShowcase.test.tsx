import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { cleanup, render, screen } from "@testing-library/react";
import {
  PERFORMANCE_SHOWCASE_ENV_VAR,
  PERFORMANCE_UI_GATE_ENV_VAR,
  performanceMode,
} from "../../lib/server/performanceGate";

/**
 * A12E: the public UI preview.
 *
 * The property under test is **negative**: in showcase mode the page
 * reads nothing. Everything else — the em dashes, the inert controls,
 * the absent provenance — follows from that, so the loaders are mocked
 * and asserted *never called* rather than asserted to return nothing.
 */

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
  const { default: PerformancePage } = await import("../../app/performance/page");
  return render(await PerformancePage({ searchParams: Promise.resolve(params) }));
}

function showcase(on: boolean) {
  if (on) process.env[PERFORMANCE_SHOWCASE_ENV_VAR] = "true";
  else delete process.env[PERFORMANCE_SHOWCASE_ENV_VAR];
}

function authorized(on: boolean) {
  if (on) process.env[PERFORMANCE_UI_GATE_ENV_VAR] = "true";
  else delete process.env[PERFORMANCE_UI_GATE_ENV_VAR];
}

beforeEach(() => {
  loadHistoricalEvidence.mockReset();
  loadForwardEvidence.mockReset();
  showcase(true);
  authorized(false);
});

afterEach(() => {
  cleanup();
  showcase(false);
  authorized(false);
});

describe("mode resolution", () => {
  it("is off by default, and a 404", async () => {
    showcase(false);
    expect(performanceMode()).toBe("off");
    await expect(renderPage()).rejects.toThrow(NotFound);
  });

  it("requires exactly 'true' to enter showcase", async () => {
    for (const value of ["TRUE", "1", "yes", "", " true", "false"]) {
      process.env[PERFORMANCE_SHOWCASE_ENV_VAR] = value;
      expect(performanceMode(), value).toBe("off");
    }
  });

  it("refuses when both modes are requested at once", async () => {
    // Two different answers to the same question is not a state to
    // serve: guessing which was meant is how a preview deployment ends
    // up serving the real thing.
    authorized(true);
    showcase(true);
    expect(performanceMode()).toBe("off");
    await expect(renderPage()).rejects.toThrow(NotFound);
    expect(loadHistoricalEvidence).not.toHaveBeenCalled();
    expect(loadForwardEvidence).not.toHaveBeenCalled();
  });

  it("leaves the authorized mode untouched", async () => {
    showcase(false);
    authorized(true);
    expect(performanceMode()).toBe("authorized");
    loadHistoricalEvidence.mockResolvedValue({
      ok: false,
      code: "ANALYTICS_NOT_ENABLED",
    });
    await renderPage();
    expect(loadHistoricalEvidence).toHaveBeenCalledTimes(1);
  });
});

describe("the preview reads nothing", () => {
  it("renders without calling either evidence loader", async () => {
    await renderPage();
    expect(loadHistoricalEvidence).not.toHaveBeenCalled();
    expect(loadForwardEvidence).not.toHaveBeenCalled();
  });

  it("reads nothing for any query parameter, on either population", async () => {
    // Isolation is that nothing is fetched, so no parameter has
    // anything to influence. These are the parameters the authorized
    // page acts on, plus guesses at a mode switch.
    for (const params of [
      { evidence: "forward" },
      { evidence: "historical", target: "CROSS_ASSET_PRIMARY" },
      { dimension: "instrument", row: "BTCUSDT" },
      { showcase: "false" },
      { mode: "authorized" },
      { VSIGNAL_PERFORMANCE_UI_ENABLED: "true" },
      { evidence: ["forward", "historical"] },
    ] as Params[]) {
      cleanup();
      await renderPage(params);
      expect(loadHistoricalEvidence, JSON.stringify(params)).not.toHaveBeenCalled();
      expect(loadForwardEvidence, JSON.stringify(params)).not.toHaveBeenCalled();
    }
  });
});

describe("what the preview shows", () => {
  it("is labelled as a preview with no public analytics data", async () => {
    await renderPage();
    expect(
      screen.getByText(/UI Preview — Analytics data not publicly available/),
    ).toBeInTheDocument();
    expect(screen.getByText("UI preview")).toBeInTheDocument();
  });

  it("says an absent value is not a zero, and why it is absent", async () => {
    await renderPage();
    const body = document.body.textContent ?? "";
    expect(body).toContain("no analytics request is made");
    expect(body).toContain("which is not the same as a result of zero");
    expect(body).toContain("Nothing here was queried");
  });

  it("renders the accepted layout with every value absent", async () => {
    await renderPage();
    for (const id of [
      "metric-signal-coverage",
      "metric-tp-vs-sl",
      "metric-resolution-rate",
      "metric-evidence-status",
    ]) {
      const card = screen.getByTestId(id);
      expect(card).toHaveTextContent("—");
      expect(card.textContent).not.toMatch(/\d/);
    }
    expect(screen.getByTestId("historical-breakdown")).toBeInTheDocument();
    expect(screen.getByTestId("outcome-distribution")).toBeInTheDocument();
  });

  it("puts no digit anywhere in the page", async () => {
    // The strongest form of "no synthetic figures": there is no number
    // on the page at all, so none can be mistaken for a result.
    for (const params of [{}, { evidence: "forward" }] as Params[]) {
      cleanup();
      await renderPage(params);
      const text = (document.body.textContent ?? "").replace(/TP1|TP2|TP3/g, "");
      expect(text, JSON.stringify(params)).not.toMatch(/\d/);
    }
  });

  it("publishes no provenance values", async () => {
    await renderPage();
    const provenance = screen.getByTestId("showcase-provenance");
    expect(provenance.textContent).not.toMatch(/\d/);
    const body = document.body.textContent ?? "";
    for (const leak of [
      "6c362468",
      "bcb7d477",
      "historical-dataset",
      "forward-outcome-policy",
      "BINANCE",
      "risk-v0.3",
      "2022-01-01",
    ]) {
      expect(body, `${leak} leaked into the preview`).not.toContain(leak);
    }
  });

  it("shows the controls inert, and says so", async () => {
    await renderPage();
    for (const radio of screen.getAllByRole("radio")) {
      expect(radio).toBeDisabled();
    }
    for (const select of screen.queryAllByRole("combobox")) {
      expect(select).toBeDisabled();
    }
    expect(screen.getByTestId("performance-apply")).toBeDisabled();
    expect(
      screen.getByText(/shown for layout only and are not operational/),
    ).toBeInTheDocument();
  });

  it("still carries the standing product disclosure", async () => {
    await renderPage();
    expect(
      screen.getByText(/not a forecast, not a profitability result/),
    ).toBeInTheDocument();
  });

  it("makes no forbidden claim", async () => {
    await renderPage();
    const text = (document.body.textContent ?? "").toLowerCase();
    for (const forbidden of [
      "win rate",
      "accuracy",
      "profitable",
      "sharpe",
      "expectancy",
      "probability",
      "prediction",
    ]) {
      expect(text).not.toContain(forbidden);
    }
  });
});
