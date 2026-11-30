import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { cleanup, render, screen, within } from "@testing-library/react";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import type {
  ForwardAnalyticsResponse,
  HistoricalAnalyticsResponse,
} from "../../lib/contracts/performance";
import {
  PERFORMANCE_DISCLOSURE,
  PERFORMANCE_MISSING_EVIDENCE_DISCLOSURE,
  PERFORMANCE_NO_CLAIM_DISCLOSURE,
} from "../../lib/product/disclosures";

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
  it("keeps simulated trade readiness unavailable in each evidence class", async () => {
    for (const [selection, evidenceClass] of [
      ["historical", "HISTORICAL_SIMULATED"],
      ["forward", "FORWARD_OBSERVED"],
    ] as const) {
      cleanup();
      await renderPage({ evidence: selection });
      const section = screen.getByRole("region", { name: "Simulated Trade Win Rate" });
      expect(section).toHaveAttribute("data-evidence-class", evidenceClass);
      expect(within(section).getByTestId("trade-win-rate-status")).toHaveTextContent(
        "N/A — execution and cost evidence not independently validated",
      );
      expect(section.textContent).not.toMatch(/\d|%/);
      if (selection === "forward") {
        expect(section).toHaveTextContent("Forward trade Win Rate remains unavailable");
      }
    }
  });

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
  it("shows only source-backed outcome counts in the summary", async () => {
    await renderPage();
    const counts = document.querySelector('dl[aria-label="Historical outcome counts"]');
    expect(counts).toBeInTheDocument();
    expect(within(counts as HTMLElement).getByText(String(HISTORICAL.breakdowns[0].target_counts?.tp_hit))).toBeInTheDocument();
  });

  it("links chart bars and table rows to the same published slice", async () => {
    await renderPage({ target: "CRYPTO_TP2", dimension: "requested_strategy" });
    const href = "/performance?evidence=historical&target=CRYPTO_TP2&dimension=requested_strategy&row=MEAN_REVERSION";
    const chartRow = screen.getByTestId("tp-hit-chart").querySelector('[data-key="MEAN_REVERSION"]') as HTMLElement;
    expect(within(chartRow).getByRole("link", { name: "View Mean Reversion published slice" })).toHaveAttribute("href", href);
    expect(within(chartRow).getByTestId("tp-hit-bar").closest("a")).toHaveAttribute("href", href);
    expect(screen.getByTestId("historical-breakdown").querySelector('[data-key="MEAN_REVERSION"] a')).toHaveAttribute("href", href);
  });

  it("explains a stale row after changing population or dimension", async () => {
    await renderPage({ dimension: "requested_strategy", row: "NOT_PUBLISHED" });
    expect(screen.getByText(/requested row is not published/)).toBeInTheDocument();
    expect(screen.getByTestId("metric-evidence-status")).toHaveTextContent("MEAN_REVERSION");
  });

  it("charts only published TP-vs-SL values with their resolution context", async () => {
    await renderPage({ dimension: "requested_strategy", row: "TREND_FOLLOWING" });
    const chart = screen.getByTestId("tp-hit-chart");
    const published = chart.querySelector('[data-key="MEAN_REVERSION"]') as HTMLElement;
    const absent = chart.querySelector('[data-key="NEWS"]') as HTMLElement;
    const selected = chart.querySelector('[data-key="TREND_FOLLOWING"]') as HTMLElement;
    expect(within(published).getByTestId("tp-hit-bar")).toHaveAttribute(
      "style",
      expect.stringContaining("52.1333"),
    );
    expect(published).toHaveTextContent("TP 7820 / resolved 15000");
    expect(published).toHaveTextContent("Resolution Rate 96.0%");
    expect(absent).toHaveTextContent("Not published");
    expect(within(absent).queryByTestId("tp-hit-bar")).not.toBeInTheDocument();
    expect(selected).toHaveAttribute("data-selected", "true");
    expect(selected).toHaveTextContent("Fewer than 10,000 resolved outcomes");
    expect(screen.getByTestId("historical-breakdown").querySelector('[data-key="TREND_FOLLOWING"]')?.closest("tr")).toHaveAttribute("data-selected", "true");
  });

  it("uses only the selected published dimension and refuses invalid year rows", async () => {
    for (const [dimension, key] of [["instrument", "BTCUSDT"], ["timeframe", "M5"], ["year", "2022"]] as const) {
      cleanup();
      loadHistoricalEvidence.mockResolvedValue({
        ok: true,
        data: { ...HISTORICAL, dimension, breakdowns: [{ ...HISTORICAL.breakdowns[0], key }] },
      });
      await renderPage({ dimension });
      const chart = screen.getByTestId("tp-hit-chart");
      expect(chart.querySelectorAll("[data-key]")).toHaveLength(1);
      expect(chart.querySelector("[data-key]")).toHaveAttribute("data-key", key);
      expect(within(chart).getByTestId("tp-hit-bar")).toBeInTheDocument();
    }
    cleanup();
    loadHistoricalEvidence.mockResolvedValue({
      ok: true,
      data: { ...HISTORICAL, dimension: "year" },
    });
    await renderPage({ dimension: "year" });
    const chart = screen.getByTestId("tp-hit-chart");
    expect(chart).toHaveTextContent("Year comparison unavailable");
    expect(within(chart).queryByTestId("tp-hit-bar")).not.toBeInTheDocument();
  });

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

  /** The notice's text is split across elements; read the whole node. */
  function pendingNotice(): string {
    const notice = screen
      .getAllByRole("status")
      .find((node) => node.textContent?.includes("Pending"));
    return notice?.textContent ?? "";
  }

  it("shows pending targets as a count, never as an outcome", async () => {
    await renderPage({ evidence: "forward" });
    const distribution = screen.getByTestId("outcome-distribution");
    const open = distribution.querySelector("[data-outcome='OPEN']");
    expect(open).toHaveTextContent("Open (pending)");
    expect(open).toHaveTextContent("In no rate's denominator.");
    expect(open?.textContent).not.toContain("%");
    expect(pendingNotice()).toContain("Pending — not yet settled: 1");
  });

  it("never adds the two overlapping pending measures together", async () => {
    // `open` counts targets at the selected level;
    // `signals_with_no_terminal_target` counts signals with no terminal
    // target at any level. A signal whose TP1 target is open is usually
    // in both, so the fixture's 1 and 1 are not 2 pending things.
    await renderPage({ evidence: "forward" });
    const notice = pendingNotice();
    expect(notice).not.toContain("not yet settled: 2");
    expect(notice).toContain("1 TP1 target still open");
    expect(notice).toContain("overlaps the figure above");
  });

  it("reports the signal-level diagnostic under its own label", async () => {
    // The worst case for the old sum: every open target belongs to a
    // signal with no terminal target, so the two counts describe the
    // same four signals and 4 + 4 = 8 would have been published.
    loadForwardEvidence.mockResolvedValue({
      ok: true,
      data: {
        ...FORWARD,
        context_counts: {
          ...FORWARD.context_counts,
          open: 4,
          signals_with_no_terminal_target: 4,
        },
      },
    });
    await renderPage({ evidence: "forward" });
    const notice = pendingNotice();
    expect(notice).toContain("not yet settled: 4");
    expect(notice).not.toContain("not yet settled: 8");
    expect(notice).toContain("4 tracked signals have no terminal target");
    expect(notice).toContain("counts signals, not targets");
  });

  it("says nothing about pending when neither measure is present", async () => {
    loadForwardEvidence.mockResolvedValue({
      ok: true,
      data: {
        ...FORWARD,
        context_counts: {
          ...FORWARD.context_counts,
          open: 0,
          signals_with_no_terminal_target: 0,
        },
      },
    });
    await renderPage({ evidence: "forward" });
    expect(pendingNotice()).toBe("");
  });

  it("publishes every outcome state, including those in no denominator", async () => {
    await renderPage({ evidence: "forward" });
    const distribution = screen.getByTestId("outcome-distribution");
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
      expect(within(distribution).getByText(label)).toBeInTheDocument();
    }
  });

  it("computes no share of the total from the published counts", async () => {
    // A donut or share column would publish a percentage the engine
    // never computed, over a population it may be refusing to describe.
    // Only the two states carrying a published rate show one.
    await renderPage({ evidence: "forward" });
    const distribution = screen.getByTestId("outcome-distribution");
    const withPercent = Array.from(
      distribution.querySelectorAll("tbody tr"),
    ).filter((row) => (row.textContent ?? "").includes("%"));
    expect(
      withPercent.map((row) => row.getAttribute("data-outcome")),
    ).toEqual(["EXPIRED", "AMBIGUOUS"]);
    expect(distribution.querySelector("svg, canvas, progress, meter")).toBeNull();
  });

  it("re-expresses no published rate as a different statistic", async () => {
    // TP-vs-SL stays the published tp_hit / resolved percentage. A
    // "2.3x TP vs SL" multiple is a statistic A10 never defined.
    await renderPage({ evidence: "forward" });
    const body = document.body.textContent ?? "";
    expect(body).not.toMatch(/\d\s*[x×]\b/);
    expect(body).not.toContain("TP vs SL");
  });
});

describe("warnings and provenance", () => {
  /**
   * The fixture carries one low-sample row (TREND_FOLLOWING, 8,730
   * resolved), one comfortably sampled row (MEAN_REVERSION, 15,000) and
   * one by-design-zero row (NEWS), so attribution is provable.
   */
  function rowWarningText(): string {
    return screen.queryByTestId("row-warnings")?.textContent ?? "";
  }

  function elsewhereText(): string {
    return (
      screen
        .getAllByRole("status")
        .find((node) => node.textContent?.includes("Applies to other rows"))
        ?.textContent ?? ""
    );
  }

  it("shows a row's own warnings beside that row's metrics", async () => {
    await renderPage({ dimension: "requested_strategy", row: "TREND_FOLLOWING" });
    expect(rowWarningText()).toContain("Fewer than 10,000 resolved outcomes");
    // NEWS's by-design zero belongs to NEWS, not to this slice.
    expect(rowWarningText()).not.toContain("by design, not through failure");
  });

  it("never attributes another row's warning to the selected row", async () => {
    await renderPage({ dimension: "requested_strategy", row: "MEAN_REVERSION" });
    // This row is comfortably sampled and carries no warning of its own.
    expect(screen.queryByTestId("row-warnings")).not.toBeInTheDocument();
    const elsewhere = elsewhereText();
    expect(elsewhere).toContain("not to Mean Reversion");
    expect(elsewhere).toContain("Fewer than 10,000 resolved outcomes");
    expect(elsewhere).toContain("by design, not through failure");
  });

  it("scopes the remaining dimension warnings away from the selected row", async () => {
    await renderPage({ dimension: "requested_strategy", row: "NEWS" });
    expect(rowWarningText()).toContain("by design, not through failure");
    expect(rowWarningText()).toContain("funnel measurement, not a hit rate");
    const elsewhere = elsewhereText();
    expect(elsewhere).toContain("not to News");
    expect(elsewhere).toContain("Fewer than 10,000 resolved outcomes");
    // ...and the row's own two are not repeated as someone else's.
    expect(elsewhere).not.toContain("by design, not through failure");
  });

  it("keeps each warning in its own breakdown row", async () => {
    await renderPage({ dimension: "requested_strategy" });
    const table = screen.getByTestId("historical-breakdown");
    // Keyed by the exact published key, which the row keeps even
    // though it displays a readable label.
    const byKey = Object.fromEntries(
      Array.from(table.querySelectorAll("tbody tr")).map((tr) => [
        tr.querySelector("th")?.getAttribute("data-key") ?? "",
        Array.from(tr.querySelectorAll("[data-warning]")).map((node) =>
          node.getAttribute("data-warning"),
        ),
      ]),
    );
    expect(byKey.TREND_FOLLOWING).toEqual(["LOW_SAMPLE"]);
    expect(byKey.MEAN_REVERSION).toEqual([]);
    expect(byKey.NEWS).toEqual([
      "BY_DESIGN_ZERO_ELIGIBLE",
      "COVERAGE_FUNNEL_NOTE",
    ]);
  });

  it("gives every short warning label its full sentence", async () => {
    await renderPage({ dimension: "requested_strategy" });
    const table = screen.getByTestId("historical-breakdown");
    const low = table.querySelector("[data-warning='LOW_SAMPLE'] abbr");
    expect(low).toHaveTextContent("Low sample");
    expect(low).toHaveAttribute(
      "title",
      expect.stringContaining("Fewer than 10,000 resolved outcomes"),
    );
  });

  it("invents no metric for the by-design NEWS row", async () => {
    await renderPage({ dimension: "requested_strategy", row: "NEWS" });
    // Coverage is published; the target metrics are not, and an absent
    // metric stays absent rather than becoming a zero.
    expect(screen.getByTestId("metric-signal-coverage")).toHaveTextContent(
      "0.0%",
    );
    for (const id of ["metric-tp-vs-sl", "metric-resolution-rate"]) {
      const card = screen.getByTestId(id);
      expect(card).toHaveTextContent("—");
      expect(card).toHaveTextContent("Not published for this slice.");
      expect(card.textContent).not.toContain("%");
    }
    // It carries no target counts either, so the distribution panel
    // says so rather than rendering a table of zeros.
    expect(screen.queryByTestId("outcome-distribution")).not.toBeInTheDocument();
    expect(
      screen.getByText(/carries no target outcomes by design/),
    ).toBeInTheDocument();
  });

  it("publishes the expired and ambiguous rates with their counts", async () => {
    await renderPage({ dimension: "requested_strategy", row: "TREND_FOLLOWING" });
    const distribution = screen.getByTestId("outcome-distribution");
    expect(within(distribution).getByTestId("metric-expired-rate")).toHaveTextContent(
      "4.2%",
    );
    expect(
      within(distribution).getByTestId("metric-ambiguous-rate"),
    ).toHaveTextContent("0.1%");
    expect(
      distribution.querySelector("[data-outcome='EXPIRED']"),
    ).toHaveTextContent("380");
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
      screen.getByText(/not forecasts, profit results/),
    ).toBeInTheDocument();
    expect(
      screen.getByText(/display convention, not statistical significance/),
    ).toBeInTheDocument();
  });

  /** The §13.1 pooling note, matched on its stable opening clause. */
  const POOLING_NOTE = /may combine observations from different timeframes/;

  it("warns that a pooled result is not a per-timeframe result", async () => {
    await renderPage({ dimension: "requested_strategy" });
    expect(screen.getByText(POOLING_NOTE)).toBeInTheDocument();
  });

  it("omits the pooling note on the timeframe breakdown itself", async () => {
    loadHistoricalEvidence.mockResolvedValue({
      ok: true,
      data: { ...HISTORICAL, dimension: "timeframe" },
    });
    await renderPage({ dimension: "timeframe" });
    expect(screen.queryByText(POOLING_NOTE)).not.toBeInTheDocument();
  });

  it("claims nothing about which timeframes a given row holds", async () => {
    // The accepted A10 evidence admits different timeframe sets per
    // instrument, and the response carries none of that, so the note
    // must not assert a count, a dominant timeframe or a weighting.
    await renderPage({ dimension: "instrument" });
    const note = screen.getByText(POOLING_NOTE).textContent ?? "";
    for (const overclaim of [
      "every timeframe",
      "all seven",
      "dominated",
      "most often",
      "finest",
      "76%",
      "M1",
    ]) {
      expect(note, `note asserts "${overclaim}"`).not.toContain(overclaim);
    }
    expect(note).not.toMatch(/\d+\s*%/);
  });

  it("stays true for an instrument whose accepted evidence is one timeframe", async () => {
    // DJI's accepted cells are D1 only. A note claiming the row pools
    // all seven timeframes would be false here; "may combine" is not.
    loadHistoricalEvidence.mockResolvedValue({
      ok: true,
      data: {
        ...HISTORICAL,
        population: "CROSS_ASSET_PRIMARY_TARGET/PRIMARY",
        dimension: "instrument",
        breakdowns: [
          { ...HISTORICAL.breakdowns[0], key: "DJI" },
        ],
      },
    });
    await renderPage({ dimension: "instrument", row: "DJI" });
    const note = screen.getByText(POOLING_NOTE).textContent ?? "";
    expect(note).toContain("may combine");
    expect(note).toContain("varies by instrument and strategy");
    // ...and it never asserts that this row pools anything.
    expect(note).not.toMatch(/this (slice|row) pools/i);
  });

  it("does not imply the breakdown control filters the selected row", async () => {
    await renderPage({ dimension: "requested_strategy", row: "TREND_FOLLOWING" });
    const note = screen.getByText(POOLING_NOTE).textContent ?? "";
    // Switching the dimension replaces the breakdown; it never
    // intersects the chosen row with a timeframe, and no such
    // intersection is published.
    expect(note).toContain("replaces this breakdown");
    expect(note).toContain("rather than filtering the row selected here");
  });

  it("keeps the note truthful on a candidate-only NEWS row", async () => {
    // NEWS publishes coverage and no target metrics; the note is about
    // the breakdown, not about a target rate, so it still holds.
    await renderPage({ dimension: "requested_strategy", row: "NEWS" });
    expect(screen.getByText(POOLING_NOTE)).toBeInTheDocument();
    expect(screen.queryByTestId("outcome-distribution")).not.toBeInTheDocument();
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
  it("labels each published rate with its own sample size", async () => {
    await renderPage({ dimension: "requested_strategy" });
    const table = screen.getByTestId("historical-breakdown");
    const row = table.querySelector('[data-key="MEAN_REVERSION"]')?.closest("tr");
    expect(row?.querySelector('[data-label="TP-vs-SL"]')).toHaveTextContent(
      "Sample size 15000",
    );
    expect(row?.querySelector('[data-label="Resolution Rate"]')).toHaveTextContent(
      "Sample size 15620",
    );
  });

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
    const cells = Array.from(
      screen
        .getByTestId("historical-breakdown")
        .querySelectorAll("tbody th[scope='row']"),
    );
    // The exact published keys travel with the rows, in the server's
    // order; the readable label is display only.
    expect(cells.map((cell) => cell.getAttribute("data-key"))).toEqual([
      "MEAN_REVERSION",
      "NEWS",
      "TREND_FOLLOWING",
    ]);
    expect(cells.map((cell) => cell.textContent)).toEqual([
      "Mean Reversion",
      "News",
      "Trend Following",
    ]);
    // ...and the key stays reachable from the cell itself.
    expect(cells[0]).toHaveAttribute("title", "MEAN_REVERSION");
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

  it("labels the row selector readably while submitting the exact key", async () => {
    await renderPage({ dimension: "requested_strategy" });
    const select = screen.getByLabelText("View details") as HTMLSelectElement;
    expect(
      Array.from(select.options).map((option) => [
        option.value,
        option.textContent,
      ]),
    ).toEqual([
      ["MEAN_REVERSION", "Mean Reversion"],
      ["NEWS", "News"],
      ["TREND_FOLLOWING", "Trend Following"],
    ]);
  });

  it("leaves identifier-shaped keys exactly as published", async () => {
    // An instrument symbol and a canonical timeframe are identifiers,
    // not phrases: "Btcusdt" would be wrong and unsearchable.
    await renderPage({ dimension: "instrument" });
    const select = screen.getByLabelText("View details") as HTMLSelectElement;
    for (const option of Array.from(select.options)) {
      expect(option.textContent).toBe(option.value);
    }
  });

  it("marks an unpublished cell as unpublished rather than zero", async () => {
    await renderPage({ dimension: "requested_strategy" });
    const table = screen.getByTestId("historical-breakdown");
    expect(within(table).getAllByText("Not published").length).toBeGreaterThan(0);
  });
});

describe("forbidden claims", () => {
  it("renders no Win Rate, accuracy, profitability or predictive claim outside WR3", async () => {
    for (const params of [{}, { evidence: "forward" }]) {
      cleanup();
      await renderPage(params as Params);
      // The mandatory disclosures *deny* these claims, and a naive ban
      // would fail the denial along with the claim -- the same
      // distinction the A4 copy-regression suite draws. Each required
      // disclosure is asserted present, then removed before the scan,
      // so what remains is product copy making a claim of its own.
      for (const disclosure of [
        PERFORMANCE_DISCLOSURE,
        PERFORMANCE_NO_CLAIM_DISCLOSURE,
        PERFORMANCE_MISSING_EVIDENCE_DISCLOSURE,
      ]) {
        expect(document.body.textContent).toContain(disclosure);
      }
      const outside = document.body.cloneNode(true) as HTMLElement;
      outside.querySelector("[data-testid='simulated-trade-win-rate']")?.remove();
      const text = [
        PERFORMANCE_DISCLOSURE,
        PERFORMANCE_NO_CLAIM_DISCLOSURE,
        PERFORMANCE_MISSING_EVIDENCE_DISCLOSURE,
      ].reduce(
        (body, disclosure) => body.split(disclosure).join(" "),
        outside.textContent ?? "",
      );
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
