import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { cleanup, render, screen, within } from "@testing-library/react";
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
  it("is labelled as an interactive preview with no data loaded", async () => {
    await renderPage();
    expect(
      screen.getByText(/Interactive UI Preview — No analytics data loaded/),
    ).toBeInTheDocument();
    expect(screen.getByText("UI preview")).toBeInTheDocument();
  });

  it("says an absent value is not a zero, and why it is absent", async () => {
    await renderPage();
    const body = document.body.textContent ?? "";
    expect(body).toContain("No analytics request is made");
    expect(body).toContain("which is not the same as a result of zero");
    expect(body).toContain("Nothing here was queried");
  });

  it("renders the accepted layout with every value absent", async () => {
    await renderPage();
    const chart = screen.getByTestId("tp-hit-chart");
    expect(chart).toHaveTextContent("No chart values are loaded in this preview");
    expect(within(chart).queryByTestId("tp-hit-bar")).not.toBeInTheDocument();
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

  it("offers working controls and says they change the interface only", async () => {
    await renderPage();
    for (const radio of screen.getAllByRole("radio")) {
      expect(radio).toBeEnabled();
    }
    for (const select of screen.queryAllByRole("combobox")) {
      expect(select).toBeEnabled();
    }
    expect(screen.getByTestId("performance-apply")).toBeEnabled();
    expect(
      screen.getByText(/These controls change the interface only/),
    ).toBeInTheDocument();
    // The form submits to the page's own URL, so a selection is a
    // server render of this same page -- never a fetch.
    const form = screen.getByRole("form", { name: "Evidence selection" });
    expect(form).toHaveAttribute("method", "get");
    expect(form).toHaveAttribute("action", "/performance");
  });

  it("switches the rendered evidence section, never combining the two", async () => {
    await renderPage({ evidence: "historical" });
    expect(
      screen.getByRole("heading", { name: "Historical simulated evidence" }),
    ).toBeInTheDocument();
    expect(
      screen.queryByRole("heading", { name: "Forward observed evidence" }),
    ).not.toBeInTheDocument();

    cleanup();
    await renderPage({ evidence: "forward" });
    expect(
      screen.getByRole("heading", { name: "Forward observed evidence" }),
    ).toBeInTheDocument();
    expect(
      screen.queryByRole("heading", { name: "Historical simulated evidence" }),
    ).not.toBeInTheDocument();
  });

  it("reflects the selected target without implying it was queried", async () => {
    for (const [id, label] of [
      ["CRYPTO_TP1", "Crypto TP1"],
      ["CRYPTO_TP3", "Crypto TP3"],
      ["CROSS_ASSET_PRIMARY", "Cross-Asset PRIMARY"],
    ]) {
      cleanup();
      await renderPage({ target: id });
      expect(screen.getByTestId("showcase-target")).toHaveTextContent(
        `Target: ${label}`,
      );
      expect(
        (screen.getByRole("combobox", { name: "Market & Target" }) as HTMLSelectElement)
          .value,
      ).toBe(id);
      expect(loadHistoricalEvidence).not.toHaveBeenCalled();
      expect(loadForwardEvidence).not.toHaveBeenCalled();
    }
  });

  it("retitles the breakdown and its column for the chosen dimension", async () => {
    for (const [id, label] of [
      ["asset_class", "Asset class"],
      ["timeframe", "Timeframe"],
      ["requested_strategy", "Requested strategy"],
    ]) {
      cleanup();
      await renderPage({ dimension: id });
      expect(
        screen.getByRole("heading", { name: `Breakdown by ${label}` }),
      ).toBeInTheDocument();
      const table = screen.getByTestId("historical-breakdown");
      expect(table.querySelector("thead th")).toHaveTextContent(label);
      // One explicitly empty row; no breakdown rows are invented.
      expect(table.querySelectorAll("tbody tr")).toHaveLength(1);
      expect(table.querySelector("tbody")).toHaveTextContent("—");
    }
  });

  it("drops the breakdown control and table for forward evidence", async () => {
    await renderPage({ evidence: "forward" });
    // Forward publishes no disclosable breakdown dimension, so the
    // preview offers no control the authorized surface does not.
    expect(
      screen.queryByRole("combobox", { name: "Group Results By" }),
    ).not.toBeInTheDocument();
    expect(screen.queryByTestId("historical-breakdown")).not.toBeInTheDocument();
    expect(screen.getByTestId("showcase-dispositions")).toBeInTheDocument();
    expect(
      screen.getByRole("heading", { name: "Decision dispositions" }),
    ).toBeInTheDocument();
  });

  it("keeps the breakdown control for historical evidence", async () => {
    await renderPage({ evidence: "historical", dimension: "timeframe" });
    const select = screen.getByRole("combobox", {
      name: "Group Results By",
    }) as HTMLSelectElement;
    expect(select).toBeEnabled();
    expect(select.value).toBe("timeframe");
  });

  it("still carries the standing product disclosure", async () => {
    await renderPage();
    expect(
      screen.getByText(/not a forecast, not a profitability result/),
    ).toBeInTheDocument();
  });

  it("makes no forbidden claim", async () => {
    await renderPage();
    const outside = document.body.cloneNode(true) as HTMLElement;
    outside.querySelector("[data-testid='simulated-trade-win-rate']")?.remove();
    const text = (outside.textContent ?? "").toLowerCase();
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
