import { afterEach, describe, expect, it } from "vitest";
import { cleanup, render, screen, within } from "@testing-library/react";
import { RiskScenarioCard } from "../../components/analysis/RiskScenarioCard";
import {
  buildAnalysisFixture,
  buildAnalysisNoTradeFixture,
  buildAnalysisUnavailableFixture,
} from "../fixtures/analysis";
import type { RiskScenario } from "../../lib/contracts/analysis";

afterEach(() => {
  cleanup();
});

/** The accepted v1 fixture: entry 80,390.50 · stop 79,900 ·
 *  TP1 81,371.50 / TP2 81,862 / TP3 82,352.50 · analysis price 80,380.01. */
function availableRisk(): RiskScenario {
  return buildAnalysisFixture().risk_scenario;
}

function renderRisk(riskScenario: RiskScenario) {
  return render(<RiskScenarioCard riskScenario={riskScenario} />);
}

describe("legacy RiskScenarioCard", () => {
  it("shows the authoritative reference_entry as Entry", () => {
    renderRisk(availableRisk());
    expect(screen.getByText("Entry")).toBeInTheDocument();
    expect(screen.getByTestId("risk-entry-value")).toHaveTextContent(
      "80,390.5",
    );
  });

  it("never substitutes analysis_price for the authoritative entry", () => {
    // analysis_price (the candle close) is diagnostic context only.
    renderRisk(availableRisk());
    expect(screen.getByTestId("risk-entry-value")).not.toHaveTextContent(
      "80,380.01",
    );
    expect(screen.getByTestId("risk-analysis-price")).toHaveTextContent(
      "80,380.01",
    );
  });

  it("takes Stop Loss (SL) from decision.stop", () => {
    renderRisk(availableRisk());
    expect(screen.getByText("Stop Loss (SL)")).toBeInTheDocument();
    expect(screen.getByTestId("risk-stop-value")).toHaveTextContent("79,900");
  });

  it("takes the displayed Take Profit from the level === 1 target", () => {
    renderRisk(availableRisk());
    expect(screen.getByText("Take Profit (TP)")).toBeInTheDocument();
    expect(screen.getByTestId("risk-target-value")).toHaveTextContent(
      "81,371.5",
    );
  });

  it("does not display TP2 or TP3 as user-facing targets", () => {
    renderRisk(availableRisk());
    for (const label of ["TP1", "TP2", "TP3"]) {
      expect(screen.queryByText(new RegExp(label))).not.toBeInTheDocument();
    }
    // Their prices stay in the contract and off the screen.
    expect(screen.queryByText(/81,862/)).not.toBeInTheDocument();
    expect(screen.queryByText(/82,352/)).not.toBeInTheDocument();
  });

  it("keeps TP2 and TP3 in the contract it was handed", () => {
    const risk = availableRisk();
    renderRisk(risk);
    // The card renders a view; it never mutates the artifact it is given,
    // which matters because /history/[id] passes a stored snapshot.
    expect(risk.decision?.targets.map((target) => target.level)).toEqual([
      1, 2, 3,
    ]);
    expect(risk.decision?.targets).toHaveLength(3);
  });

  it("renders an em dash when no level-1 target exists", () => {
    const risk = availableRisk();
    const decision = risk.decision;
    if (!decision) throw new Error("fixture must carry a decision");
    // Levels 2 and 3 only -- a missing TP1 is never back-filled.
    decision.targets = decision.targets.filter((target) => target.level !== 1);
    renderRisk(risk);
    expect(screen.getByTestId("risk-target-value")).toHaveTextContent("—");
    expect(screen.queryByText(/81,862/)).not.toBeInTheDocument();
  });

  it("does not present a NO_TRADE decision as an actionable trade plan", () => {
    renderRisk(buildAnalysisNoTradeFixture().risk_scenario);

    expect(
      screen.queryByTestId("risk-primary-metrics"),
    ).not.toBeInTheDocument();
    expect(screen.getByTestId("risk-diagnostic-values")).toBeInTheDocument();
    expect(screen.getByTestId("risk-setup-usability")).toHaveTextContent(
      /tidak dapat digunakan/i,
    );
  });

  it("keeps the candidate direction distinct from the final direction", () => {
    const risk = buildAnalysisNoTradeFixture().risk_scenario;
    const decision = risk.decision;
    if (!decision) throw new Error("fixture must carry a decision");
    // A BUY candidate that the risk engine finally rejects.
    decision.candidate_direction = "BUY";
    expect(decision.direction).toBe("NO_TRADE");
    renderRisk(risk);

    expect(screen.getByTestId("risk-candidate-direction")).toHaveTextContent(
      "BUY",
    );
    expect(screen.getByTestId("risk-final-direction")).toHaveTextContent(
      "NO_TRADE",
    );
  });

  it("keeps NO_TRADE as explicit text, not colour alone", () => {
    renderRisk(buildAnalysisNoTradeFixture().risk_scenario);
    expect(screen.getByTestId("risk-final-direction")).toHaveTextContent(
      "NO_TRADE",
    );
    expect(screen.queryByText(/HOLD/)).not.toBeInTheDocument();
  });

  it("keeps authoritative risk reasons visible", () => {
    const risk = availableRisk();
    const decision = risk.decision;
    if (!decision) throw new Error("fixture must carry a decision");
    decision.direction = "NO_TRADE";
    decision.targets = [];
    decision.risk_reasons = ["STOP_TOO_WIDE"];
    renderRisk(risk);

    expect(
      within(screen.getByTestId("risk-reasons")).getByText(
        /stop .*terlalu lebar/i,
      ),
    ).toBeInTheDocument();
  });

  it("never fabricates an Entry when no reference entry exists", () => {
    const risk = buildAnalysisUnavailableFixture().risk_scenario;
    expect(risk.reference_entry).toBeNull();
    renderRisk(risk);

    expect(screen.getByTestId("risk-no-reference-entry")).toBeInTheDocument();
    expect(screen.queryByTestId("risk-entry-value")).not.toBeInTheDocument();
    expect(
      screen.queryByTestId("risk-primary-metrics"),
    ).not.toBeInTheDocument();
    expect(screen.queryByText("Entry")).not.toBeInTheDocument();
    // The candle close is still shown, explicitly as a diagnostic.
    expect(
      screen.getByText(/Harga analisis \(diagnostik\)/),
    ).toBeInTheDocument();
  });
});
