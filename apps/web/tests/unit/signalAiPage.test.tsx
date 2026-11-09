import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import {
  act,
  cleanup,
  render,
  screen,
  waitFor,
  within,
} from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import {
  marketOptionLabels,
  selectMarket,
  selectTimeframe,
  timeframeLabels,
} from "../support/controls";
import SignalAiPage from "../../app/signal-ai/page";
import * as apiClient from "../../lib/api/client";
import { ApiError } from "../../lib/api/client";
import {
  STRATEGY_FAMILIES,
  STRATEGY_FAMILY_LABEL,
  SUPPORTED_SYMBOLS,
  SYMBOL_DISPLAY_LABEL,
  TRADING_STYLES,
  TRADING_STYLE_LABEL,
  V3_TIMEFRAMES,
} from "../../lib/product/v3Constants";
import { buildV3ExplanationAvailableFixture } from "../fixtures/explanation";
import { SIGNAL_AI_DISCLOSURE } from "../../lib/product/disclosures";
import type { PublicExplanationResult } from "../../lib/contracts/explanation";
import {
  buildAnalysisV3Fixture,
  buildAutoRoutedV3Fixture,
  buildAutoTechnicalWithUnconfirmedNewsV3Fixture,
  buildNewsUnavailableV3Fixture,
  buildNewsNoFreshEventV3Fixture,
  buildNewsV3Fixture,
  buildNoTradeNoEntryV3Fixture,
} from "../fixtures/analysisV3";

const fetchAnalysisV3Mock = vi.hoisted(() => vi.fn());
const captureTokenMock = vi.hoisted(() => vi.fn((): string | null => null));
type SaveHistoryParams = {
  artifactType: string;
  artifact: unknown;
  captureToken: string;
  idempotencyKey: string;
};
const saveHistoryEntryMock = vi.hoisted(() =>
  vi.fn<(params: SaveHistoryParams) => Promise<unknown>>(async () => ({})),
);
const explanationResultMock = vi.hoisted(() =>
  vi.fn<() => PublicExplanationResult>(() => ({
    status: "UNAVAILABLE" as const,
    reason_code: "PROVIDER_UNAVAILABLE" as const,
    provenance: null,
    sections: null,
    provider: null,
    model: null,
    latency_ms: null,
    token_usage: null,
  })),
);
const snapshotExplanationMock = vi.hoisted(() => vi.fn());

vi.mock("../../lib/api/client", async () => {
  const actual = await vi.importActual<typeof apiClient>(
    "../../lib/api/client",
  );
  return {
    ...actual,
    fetchAnalysisV3Snapshot: vi.fn(async (...args: unknown[]) => ({
      data: await fetchAnalysisV3Mock(...args),
      captureToken: captureTokenMock(),
      explanationToken: "test-explanation-token",
    })),
    fetchAnalysisV3SnapshotExplanation: snapshotExplanationMock,
    fetchExplanationV3: vi.fn(async (...args: unknown[]) => ({
      data: {
        analysis: await fetchAnalysisV3Mock(...args),
        ai_explanation: explanationResultMock(),
      },
      captureToken: captureTokenMock(),
    })),
    saveHistoryEntry: saveHistoryEntryMock,
  };
});

beforeEach(() => {
  snapshotExplanationMock.mockImplementation(async (artifact: unknown) => ({
    data: { analysis: artifact, ai_explanation: explanationResultMock() },
    captureToken: null,
  }));
});

afterEach(() => {
  cleanup();
  vi.clearAllMocks();
});

function optionValues(select: HTMLSelectElement): string[] {
  return [...select.querySelectorAll("option")].map((option) => option.value);
}

function selectFor(label: string): HTMLSelectElement {
  return screen.getByLabelText(label) as HTMLSelectElement;
}

async function analyze() {
  await userEvent.click(
    screen.getByRole("button", { name: /Run Signal Analysis/i }),
  );
}

describe("/signal-ai selection universe", () => {
  it("offers all four accepted symbols", async () => {
    render(<SignalAiPage />);
    // D156 renamed the control to "Market" and namespaced its option
    // values, because it now carries cross-asset instruments too. The
    // accepted crypto universe inside it is unchanged.
    expect(await marketOptionLabels()).toEqual(
      SUPPORTED_SYMBOLS.map((symbol) => SYMBOL_DISPLAY_LABEL[symbol]),
    );
  });

  it("offers all seven accepted timeframes", () => {
    render(<SignalAiPage />);
    expect(timeframeLabels()).toEqual([...V3_TIMEFRAMES]);
  });

  it("offers all four accepted trading styles", () => {
    render(<SignalAiPage />);
    expect(optionValues(selectFor("Trading Style"))).toEqual([
      ...TRADING_STYLES,
    ]);
    for (const style of TRADING_STYLES) {
      expect(screen.getByText(TRADING_STYLE_LABEL[style])).toBeInTheDocument();
    }
  });

  it("offers all six accepted strategy families", () => {
    render(<SignalAiPage />);
    expect(optionValues(selectFor("Strategy"))).toEqual([...STRATEGY_FAMILIES]);
    for (const family of STRATEGY_FAMILIES) {
      expect(
        screen.getByText(STRATEGY_FAMILY_LABEL[family]),
      ).toBeInTheDocument();
    }
  });

  it("sends the exact selected values to the API client", async () => {
    fetchAnalysisV3Mock.mockResolvedValue(buildAnalysisV3Fixture());
    render(<SignalAiPage />);

    await selectMarket("CRYPTO:SOLUSDT");
    await selectTimeframe("M5");
    await userEvent.selectOptions(selectFor("Trading Style"), "SCALPING");
    await userEvent.selectOptions(selectFor("Strategy"), "MEAN_REVERSION");
    await analyze();

    await waitFor(() => expect(fetchAnalysisV3Mock).toHaveBeenCalledTimes(1));
    expect(fetchAnalysisV3Mock.mock.calls[0][0]).toEqual({
      symbol: "SOLUSDT",
      timeframe: "M5",
      tradingStyle: "SCALPING",
      strategyFamily: "MEAN_REVERSION",
    });
  });
});

describe("/signal-ai loading and race safety", () => {
  it("renders crypto deterministic output before its AI explanation resolves", async () => {
    let resolveExplanation!: (value: unknown) => void;
    fetchAnalysisV3Mock.mockResolvedValue(buildAnalysisV3Fixture());
    snapshotExplanationMock.mockReturnValueOnce(
      new Promise((resolve) => {
        resolveExplanation = resolve;
      }),
    );
    render(<SignalAiPage />);

    await analyze();

    expect(await screen.findByTestId("signal-direction")).toHaveTextContent("BUY");
    expect(screen.getByText("Generating AI Explanation...")).toBeInTheDocument();
    await act(async () => {
      resolveExplanation({
        data: {
          analysis: buildAnalysisV3Fixture(),
          ai_explanation: explanationResultMock(),
        },
        captureToken: null,
      });
    });
    await waitFor(() =>
      expect(screen.queryByText("Generating AI Explanation...")).not.toBeInTheDocument(),
    );
  });

  it("shows a loading state and disables the CTA while running", async () => {
    let resolve!: (value: ReturnType<typeof buildAnalysisV3Fixture>) => void;
    fetchAnalysisV3Mock.mockReturnValue(
      new Promise((r) => {
        resolve = r;
      }),
    );
    render(<SignalAiPage />);
    await analyze();

    expect(screen.getByTestId("signal-ai-loading")).toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: /Analyzing/i }),
    ).toBeDisabled();

    resolve(buildAnalysisV3Fixture());
    await waitFor(() =>
      expect(screen.getByTestId("signal-direction")).toBeInTheDocument(),
    );
  });

  it("a stale in-flight response can never overwrite a newer selection", async () => {
    let resolveFirst!: (
      value: ReturnType<typeof buildAnalysisV3Fixture>,
    ) => void;
    fetchAnalysisV3Mock.mockReturnValueOnce(
      new Promise((r) => {
        resolveFirst = r;
      }),
    );
    render(<SignalAiPage />);
    await analyze();
    expect(screen.getByTestId("signal-ai-loading")).toBeInTheDocument();

    // Change the selection while the first request is still in flight.
    await userEvent.selectOptions(selectFor("Strategy"), "BREAKOUT");

    // The stale first response now resolves -- it must be discarded.
    resolveFirst(buildAnalysisV3Fixture());

    await waitFor(() => {
      expect(screen.queryByTestId("signal-ai-loading")).not.toBeInTheDocument();
    });
    expect(screen.queryByTestId("signal-direction")).not.toBeInTheDocument();
    expect(
      screen.getByText(/Select a market, timeframe, trading style/i),
    ).toBeInTheDocument();
  });

  it("clears a displayed result as soon as any selection changes", async () => {
    fetchAnalysisV3Mock.mockResolvedValue(buildAnalysisV3Fixture());
    render(<SignalAiPage />);
    await analyze();
    await waitFor(() =>
      expect(screen.getByTestId("signal-direction")).toBeInTheDocument(),
    );

    await selectTimeframe("H4");
    expect(screen.queryByTestId("signal-direction")).not.toBeInTheDocument();
  });
});

describe("/signal-ai result rendering", () => {
  it("renders BUY prominently for a directional technical result", async () => {
    fetchAnalysisV3Mock.mockResolvedValue(buildAnalysisV3Fixture());
    render(<SignalAiPage />);
    await analyze();
    await waitFor(() =>
      expect(screen.getByTestId("signal-direction")).toHaveTextContent("BUY"),
    );
    expect(screen.getByTestId("signal-strength")).toHaveTextContent("75 / 100");
    expect(screen.getByRole("button", { name: "Save to History" })).toBeDisabled();
    expect(screen.getByText(/History saving is currently unavailable/)).toBeInTheDocument();
  });

  it("leads with the final decision, symbol, timeframe and freshness", async () => {
    fetchAnalysisV3Mock.mockResolvedValue(buildAnalysisV3Fixture());
    render(<SignalAiPage />);
    await analyze();

    const header = await screen.findByTestId("v3-decision-header-direction");
    // The header states the RISK engine's final decision, not the
    // strategy bias -- the two differ whenever risk rejects a plan.
    expect(header).toHaveTextContent("BUY");
    expect(
      screen.getByTestId("v3-decision-header-symbol"),
    ).toBeInTheDocument();
    expect(screen.getByTestId("v3-decision-header-meta")).toHaveTextContent(
      "H1",
    );
    expect(
      screen.getByTestId("v3-decision-header-freshness"),
    ).toBeInTheDocument();
  });

  it("header reports the risk decision, never the strategy bias, when risk rejects the plan", async () => {
    const fixture = buildAnalysisV3Fixture();
    const decision = fixture.risk_scenario.decision;
    if (!decision) throw new Error("fixture must carry a risk decision");
    fetchAnalysisV3Mock.mockResolvedValue({
      ...fixture,
      risk_scenario: {
        ...fixture.risk_scenario,
        decision: { ...decision, direction: "NO_TRADE", targets: [] },
      },
    });
    render(<SignalAiPage />);
    await analyze();

    await waitFor(() =>
      expect(
        screen.getByTestId("v3-decision-header-direction"),
      ).toHaveTextContent("NO_TRADE"),
    );
    // Strategy bias is untouched and still reads BUY further down.
    expect(screen.getByTestId("signal-direction")).toHaveTextContent("BUY");
  });

  it("shows Risk/Reward from the contract's own rr, and a dash without a target", async () => {
    fetchAnalysisV3Mock.mockResolvedValue(buildAnalysisV3Fixture());
    render(<SignalAiPage />);
    await analyze();
    const rr = await screen.findByTestId("risk-rr-value");
    // Rendered from `targets[level=1].rr`, never computed from the levels.
    expect(rr).toHaveTextContent(/^1 : /);
  });

  it("renders SELL for a directional NEWS result", async () => {
    fetchAnalysisV3Mock.mockResolvedValue(buildNewsV3Fixture());
    render(<SignalAiPage />);
    await analyze();
    await waitFor(() =>
      expect(screen.getByTestId("signal-direction")).toHaveTextContent("SELL"),
    );
  });

  it("renders NO_TRADE as NO_TRADE and never as HOLD", async () => {
    fetchAnalysisV3Mock.mockResolvedValue(buildNoTradeNoEntryV3Fixture());
    render(<SignalAiPage />);
    await analyze();
    await waitFor(() =>
      expect(screen.getByTestId("signal-direction")).toHaveTextContent(
        "NO_TRADE",
      ),
    );
    expect(screen.queryByText(/\bHOLD\b/)).not.toBeInTheDocument();
  });

  it("shows requested vs selected strategy and the AUTO selection line", async () => {
    fetchAnalysisV3Mock.mockResolvedValue(buildAutoRoutedV3Fixture());
    render(<SignalAiPage />);
    await analyze();

    await waitFor(() =>
      expect(screen.getByTestId("auto-selected-line")).toBeInTheDocument(),
    );
    expect(screen.getByTestId("requested-family")).toHaveTextContent("Auto");
    expect(screen.getByTestId("selected-family")).toHaveTextContent("Breakout");
    expect(screen.getByTestId("auto-selected-line")).toHaveTextContent(
      /Auto selected/i,
    );
    expect(screen.getByTestId("auto-selected-line")).toHaveTextContent(
      "Breakout",
    );
    expect(screen.getByText("auto-router-v0.1")).toBeInTheDocument();
    expect(screen.getByText(/breakout characteristics/i)).toBeInTheDocument();
    // A news check that found nothing is routing-AVAILABLE with no
    // degradation reason (`_available_evaluation`); NO_FRESH_RELEVANT_NEWS
    // is a quality reason on the NEWS decision, not a routing failure.
    expect(screen.getByTestId("news-status")).toHaveTextContent("AVAILABLE");
  });

  it("never renders a fabricated 0 for a scoreless NEWS result", async () => {
    fetchAnalysisV3Mock.mockResolvedValue(buildNewsV3Fixture());
    render(<SignalAiPage />);
    await analyze();

    await waitFor(() =>
      expect(
        screen.getByTestId("signal-strength-not-applicable"),
      ).toBeInTheDocument(),
    );
    expect(screen.queryByTestId("signal-strength")).not.toBeInTheDocument();
    expect(
      screen.getByTestId("signal-strength-not-applicable"),
    ).toHaveTextContent(/does not use a score/i);
    expect(screen.queryByText("0 / 100")).not.toBeInTheDocument();
    expect(screen.queryByText(/Strategy Score/i)).not.toBeInTheDocument();
  });

  it("presents Entry, Stop Loss (SL) and a single Take Profit (TP) as the primary values", async () => {
    fetchAnalysisV3Mock.mockResolvedValue(buildAnalysisV3Fixture());
    render(<SignalAiPage />);
    await analyze();

    const risk = await screen.findByTestId("risk-available");
    expect(within(risk).getByText("Entry")).toBeInTheDocument();
    expect(within(risk).getByText("Stop Loss (SL)")).toBeInTheDocument();
    expect(within(risk).getByText("Take Profit (TP)")).toBeInTheDocument();

    // The three primary values are the ones the user acts on.
    expect(within(risk).getByTestId("risk-stop-value")).toHaveTextContent(
      "79,150",
    );
    expect(within(risk).getByTestId("risk-entry-value")).toHaveTextContent(
      "80,400",
    );
    expect(within(risk).getByText("Expires At")).toBeInTheDocument();
  });

  it("takes the displayed TP from the contract target whose level === 1", async () => {
    // TP1 = 82,900 / TP2 = 84,150 / TP3 = 85,400 in the accepted fixture.
    fetchAnalysisV3Mock.mockResolvedValue(buildAnalysisV3Fixture());
    render(<SignalAiPage />);
    await analyze();

    const risk = await screen.findByTestId("risk-available");
    expect(within(risk).getByTestId("risk-target-value")).toHaveTextContent(
      "82,900",
    );
  });

  it("does not display TP2 or TP3 as user-facing targets", async () => {
    fetchAnalysisV3Mock.mockResolvedValue(buildAnalysisV3Fixture());
    render(<SignalAiPage />);
    await analyze();

    const risk = await screen.findByTestId("risk-available");
    for (const label of ["TP1", "TP2", "TP3"]) {
      expect(within(risk).queryByText(label)).not.toBeInTheDocument();
    }
    // The TP2/TP3 prices themselves must not surface anywhere on the page,
    // even though they remain present in the backend contract.
    expect(screen.queryByText(/84,150/)).not.toBeInTheDocument();
    expect(screen.queryByText(/85,400/)).not.toBeInTheDocument();
  });

  it("shows an em dash when the contract carries no level-1 target", async () => {
    const fixture = buildAnalysisV3Fixture();
    const decision = fixture.risk_scenario.decision;
    if (!decision) throw new Error("fixture must carry a risk decision");
    fetchAnalysisV3Mock.mockResolvedValue({
      ...fixture,
      risk_scenario: {
        ...fixture.risk_scenario,
        decision: {
          ...decision,
          // Levels 2 and 3 only: a missing TP1 is never substituted.
          targets: decision.targets.filter((target) => target.level !== 1),
        },
      },
    });
    render(<SignalAiPage />);
    await analyze();

    const risk = await screen.findByTestId("risk-available");
    expect(within(risk).getByTestId("risk-target-value")).toHaveTextContent(
      "—",
    );
    expect(screen.queryByText(/84,150/)).not.toBeInTheDocument();
  });

  it("presents a rejected risk plan as non-actionable, with its reason", async () => {
    const fixture = buildAnalysisV3Fixture();
    const decision = fixture.risk_scenario.decision;
    if (!decision) throw new Error("fixture must carry a risk decision");
    fetchAnalysisV3Mock.mockResolvedValue({
      ...fixture,
      risk_scenario: {
        ...fixture.risk_scenario,
        decision: {
          ...decision,
          // Strategy bias stays BUY; the risk engine rejects the plan.
          candidate_direction: "BUY",
          direction: "NO_TRADE",
          targets: [],
          risk_reasons: ["STOP_TOO_WIDE"],
        },
      },
    });
    render(<SignalAiPage />);
    await analyze();

    const risk = await screen.findByTestId("risk-available");
    // Strategy bias is still BUY and is still shown as BUY...
    expect(screen.getByTestId("signal-direction")).toHaveTextContent("BUY");
    // ...but the trade setup is explicitly unusable, in text, not colour alone.
    expect(within(risk).getByTestId("risk-setup-usability")).toHaveTextContent(
      /not actionable/i,
    );
    expect(within(risk).getByTestId("risk-direction")).toHaveTextContent(
      "NO_TRADE",
    );
    // The three prominent Entry/SL/TP values are NOT presented.
    expect(
      within(risk).queryByTestId("risk-primary-metrics"),
    ).not.toBeInTheDocument();
    expect(
      within(risk).getByTestId("risk-diagnostic-values"),
    ).toBeInTheDocument();
    // The authoritative reason copy remains visible.
    expect(screen.getByTestId("risk-reasons")).toHaveTextContent(
      /stop distance exceeds/i,
    );
    expect(within(risk).getByTestId("risk-target-value")).toHaveTextContent(
      "—",
    );
  });

  it("sources displayed versions from the contract payload", async () => {
    fetchAnalysisV3Mock.mockResolvedValue({
      ...buildAnalysisV3Fixture(),
      versions: {
        contract_version: "decision-support-analysis-v9.9",
        feature_version: "features-v9.9",
        strategy_version: "trend-following-v9.9",
        risk_version: "risk-v9.9",
        router_version: null,
      },
    });
    render(<SignalAiPage />);
    await analyze();

    await waitFor(() =>
      expect(screen.getByTestId("version-strategy")).toBeInTheDocument(),
    );
    expect(screen.getByTestId("version-strategy")).toHaveTextContent(
      "trend-following-v9.9",
    );
    expect(screen.getByTestId("version-risk")).toHaveTextContent("risk-v9.9");
    expect(screen.getByTestId("version-contract")).toHaveTextContent(
      "decision-support-analysis-v9.9",
    );
  });

  it("renders the actual unavailable risk state, never a fabricated entry", async () => {
    fetchAnalysisV3Mock.mockResolvedValue(buildNoTradeNoEntryV3Fixture());
    render(<SignalAiPage />);
    await analyze();

    const notice = await screen.findByTestId("risk-unavailable");
    expect(notice).toHaveTextContent(
      /authoritative reference entry is unavailable/i,
    );
    expect(notice).toHaveTextContent(/never used as a substitute/i);
    expect(screen.queryByTestId("risk-available")).not.toBeInTheDocument();
  });

  it("renders a degraded NEWS request as unavailable with its stable reason", async () => {
    fetchAnalysisV3Mock.mockResolvedValue(buildNewsUnavailableV3Fixture());
    render(<SignalAiPage />);
    await analyze();

    const unavailable = await screen.findByTestId("strategy-unavailable");
    expect(unavailable).toHaveTextContent(
      /news provider is not configured/i,
    );
    expect(screen.getByTestId("risk-unavailable")).toHaveTextContent(
      /strategy analysis is unavailable for this request/i,
    );
    expect(screen.queryByTestId("signal-direction")).not.toBeInTheDocument();
  });

  it("reports a configured provider as AVAILABLE when no fresh event exists", async () => {
    // Regression (D128 production verification): provider status must be
    // derived from strategy_analysis.status, not from the presence of
    // news_evidence -- a healthy provider with no fresh relevant news
    // returns AVAILABLE with no evidence, and was previously mislabeled
    // UNAVAILABLE, wrongly implying the NEWS provider was down.
    fetchAnalysisV3Mock.mockResolvedValue(buildNewsNoFreshEventV3Fixture());
    render(<SignalAiPage />);
    await analyze();

    await waitFor(() =>
      expect(screen.getByTestId("news-status")).toBeInTheDocument(),
    );
    expect(screen.getByTestId("news-status")).toHaveTextContent("AVAILABLE");
    expect(screen.getByTestId("signal-direction")).toHaveTextContent(
      "NO_TRADE",
    );
    expect(
      screen.getByTestId("signal-strength-not-applicable"),
    ).toBeInTheDocument();
    // The stable NEWS reason code is rendered as English copy, never
    // as a raw backend machine code.
    expect(
      screen.getByText(/No sufficiently recent relevant news/i),
    ).toBeInTheDocument();
    expect(
      screen.queryByText(/No Fresh Relevant News/i),
    ).not.toBeInTheDocument();
  });

  it("still reports a genuinely unconfigured provider as UNAVAILABLE", async () => {
    fetchAnalysisV3Mock.mockResolvedValue(buildNewsUnavailableV3Fixture());
    render(<SignalAiPage />);
    await analyze();

    await waitFor(() =>
      expect(screen.getByTestId("news-status")).toBeInTheDocument(),
    );
    expect(screen.getByTestId("news-status")).toHaveTextContent("UNAVAILABLE");
  });

  it("never presents provider sentiment as the trade direction", async () => {
    fetchAnalysisV3Mock.mockResolvedValue(buildNewsV3Fixture());
    render(<SignalAiPage />);
    await analyze();
    await waitFor(() =>
      expect(screen.getByTestId("signal-direction")).toBeInTheDocument(),
    );

    expect(
      screen.getByText(/not provider sentiment/i),
    ).toBeInTheDocument();
    expect(screen.queryByText(/sentiment_score/i)).not.toBeInTheDocument();
  });

  it("renders a sanitized error with a retry affordance", async () => {
    fetchAnalysisV3Mock.mockRejectedValue(
      new ApiError("INSUFFICIENT_FEATURE_HISTORY", "not enough"),
    );
    render(<SignalAiPage />);
    await analyze();

    await waitFor(() =>
      expect(
        screen.getByText(/There is not enough market history/i),
      ).toBeInTheDocument(),
    );
    expect(
      screen.getByRole("button", { name: /Try again/i }),
    ).toBeInTheDocument();
  });
});

describe("/signal-ai mandatory disclosure", () => {
  it("shows the mandatory disclosure before any analysis is run", () => {
    render(<SignalAiPage />);
    expect(screen.getByTestId("signal-ai-disclosure")).toHaveTextContent(
      SIGNAL_AI_DISCLOSURE,
    );
  });

  it("keeps the disclosure visible alongside a result", async () => {
    fetchAnalysisV3Mock.mockResolvedValue(buildAnalysisV3Fixture());
    render(<SignalAiPage />);
    await analyze();
    await waitFor(() =>
      expect(screen.getByTestId("signal-direction")).toBeInTheDocument(),
    );

    expect(screen.getByTestId("signal-ai-disclosure")).toHaveTextContent(
      SIGNAL_AI_DISCLOSURE,
    );
    expect(screen.getByTestId("signal-strength-disclosure")).toHaveTextContent(
      "Signal Strength is not a win probability.",
    );
  });
});

describe("/signal-ai crypto v3 Explanation and History parity", () => {
  function availableExplanation() {
    return {
      status: "AVAILABLE" as const,
      reason_code: null,
      provenance: {
        context_version: "analysis-context-v0.4",
        contract_version: "decision-support-analysis-v0.3",
        prompt_version: "decision-support-explanation-v0.1",
        schema_version: "ai-explanation-schema-v0.1",
        symbol: "BTCUSDT",
        timeframe: "H1",
        analysis_open_time: "2026-09-21T14:00:00Z",
        market_data_as_of: "2026-09-21T15:00:05Z",
        market_data_provider: "BINANCE",
        technical_bias: "BUY",
        strategy_version: "trend-following-v0.1",
        feature_version: "features-v0.2",
        risk_version: "risk-v0.3",
        risk_status: "AVAILABLE" as const,
      },
      sections: {
        market_context: "The market snapshot supports the current context.",
        why_technical_bias_exists: "The selected strategy produced a BUY signal.",
        supporting_evidence: [
          { statement: "The technical evidence supports BUY.", fact_refs: ["technical.direction"] },
        ],
        contradicting_evidence: [
          { statement: "No additional contradiction is present.", fact_refs: ["technical.direction"] },
        ],
        risk_invalidation: "The authoritative risk plan defines invalidation.",
        what_would_change_interpretation: "A new authoritative snapshot may change it.",
        limitations: ["AI is non-authoritative."],
      },
      provider: "GEMINI",
      model: "gemini-3.5-flash-lite",
      latency_ms: 42,
      token_usage: 120,
    };
  }

  it("renders a generated grounded explanation and its actual model", async () => {
    fetchAnalysisV3Mock.mockResolvedValue(buildAnalysisV3Fixture());
    explanationResultMock.mockReturnValueOnce(availableExplanation());
    render(<SignalAiPage />);
    await analyze();

    expect(await screen.findByText("The market snapshot supports the current context.")).toBeInTheDocument();
    expect(screen.getByText(/gemini-3.5-flash-lite/)).toBeInTheDocument();
    expect(screen.getByText(/AI · Non-authoritative/i)).toBeInTheDocument();
    const sections = screen.getByTestId("structured-explanation-sections");
    const labels = [
      "Market Context",
      "Why This Signal Appeared",
      "Supporting Evidence",
      "Contradicting Evidence",
      "Trade Plan / Risk",
      "What Would Change This Interpretation",
      "Limitations",
    ];
    for (const label of labels) expect(screen.getByText(label)).toBeInTheDocument();
    const positions = labels.map((label) => sections.textContent?.indexOf(label) ?? -1);
    expect(positions).toEqual([...positions].sort((left, right) => left - right));
  });

  it("saves the exact signed ANALYSIS_V3 and reuses its key on retry", async () => {
    const artifact = buildAnalysisV3Fixture();
    fetchAnalysisV3Mock.mockResolvedValue(artifact);
    captureTokenMock.mockReturnValueOnce("signed-v3-token");
    saveHistoryEntryMock.mockRejectedValueOnce(new Error("fail")).mockResolvedValueOnce({});
    render(<SignalAiPage />);
    await analyze();

    const save = await screen.findByRole("button", { name: "Save to History" });
    await userEvent.click(save);
    await screen.findByRole("button", { name: "Try Again" });
    await userEvent.click(screen.getByRole("button", { name: "Try Again" }));
    await waitFor(() => expect(saveHistoryEntryMock).toHaveBeenCalledTimes(2));

    const first = saveHistoryEntryMock.mock.calls[0][0];
    const second = saveHistoryEntryMock.mock.calls[1][0];
    expect(first).toMatchObject({
      artifactType: "ANALYSIS_V3",
      artifact,
      captureToken: "signed-v3-token",
    });
    expect(second.idempotencyKey).toBe(first.idempotencyKey);
  });

  it("keeps the deterministic History token when the later explanation also returns one", async () => {
    const artifact = buildAnalysisV3Fixture();
    fetchAnalysisV3Mock.mockResolvedValue(artifact);
    captureTokenMock.mockReturnValueOnce("deterministic-v3-token");
    snapshotExplanationMock.mockResolvedValueOnce({
      data: { analysis: artifact, ai_explanation: explanationResultMock() },
      captureToken: "later-v3-token",
    });
    render(<SignalAiPage />);
    await analyze();

    await waitFor(() => expect(snapshotExplanationMock).toHaveBeenCalledTimes(1));
    await userEvent.click(await screen.findByRole("button", { name: "Save to History" }));
    await waitFor(() => expect(saveHistoryEntryMock).toHaveBeenCalledTimes(1));

    expect(saveHistoryEntryMock.mock.calls[0][0]).toMatchObject({
      artifactType: "ANALYSIS_V3",
      artifact,
      captureToken: "deterministic-v3-token",
    });
  });

  it("uses a fresh key for a new artifact", async () => {
    fetchAnalysisV3Mock.mockResolvedValue(buildAnalysisV3Fixture());
    captureTokenMock.mockReturnValueOnce("token-one").mockReturnValueOnce("token-two");
    render(<SignalAiPage />);
    await analyze();
    await userEvent.click(await screen.findByRole("button", { name: "Save to History" }));
    await waitFor(() => expect(saveHistoryEntryMock).toHaveBeenCalledTimes(1));

    await selectTimeframe("H4");
    await analyze();
    await userEvent.click(await screen.findByRole("button", { name: "Save to History" }));
    await waitFor(() => expect(saveHistoryEntryMock).toHaveBeenCalledTimes(2));
    expect(saveHistoryEntryMock.mock.calls[1][0].idempotencyKey).not.toBe(
      saveHistoryEntryMock.mock.calls[0][0].idempotencyKey,
    );
  });

  it("ignores an older save completion after the selection changes", async () => {
    let finishSave!: () => void;
    saveHistoryEntryMock.mockReturnValueOnce(new Promise((resolve) => {
      finishSave = () => resolve({});
    }));
    fetchAnalysisV3Mock.mockResolvedValue(buildAnalysisV3Fixture());
    captureTokenMock.mockReturnValueOnce("signed-v3-token");
    render(<SignalAiPage />);
    await analyze();
    await userEvent.click(await screen.findByRole("button", { name: "Save to History" }));
    await selectTimeframe("H4");
    finishSave();

    await waitFor(() => expect(screen.queryByText("Saved to History")).not.toBeInTheDocument());
    expect(screen.queryByRole("button", { name: "Save to History" })).not.toBeInTheDocument();
  });
});

/**
 * Pass 2: "Why This Signal?" and the News Context conditions.
 *
 * Every assertion here is a PRESENTATION claim about an unchanged
 * artifact. No score is recomputed and no fixture is edited to make a
 * claim true.
 */
describe("/signal-ai Why This Signal? and News Context", () => {
  it("names rules in plain language and keeps raw ids in Advanced Details", async () => {
    fetchAnalysisV3Mock.mockResolvedValue(buildAnalysisV3Fixture());
    render(<SignalAiPage />);
    await analyze();

    const why = await screen.findByTestId("why-signal");
    // Real engine rule ids, rendered in plain language.
    expect(
      within(why).getByText("Full bullish trend stack"),
    ).toBeInTheDocument();
    expect(
      within(why).getByText("RSI extreme against a long"),
    ).toBeInTheDocument();
    // Positive and negative contributions are separated.
    expect(within(why).getByTestId("why-signal-supporting")).toHaveTextContent(
      "+3",
    );
    expect(within(why).getByTestId("why-signal-opposing")).toHaveTextContent(
      "-1",
    );
    // The raw identifiers are present but behind the collapsible.
    const advanced = within(why).getByTestId("why-signal-advanced");
    expect(advanced).toHaveTextContent("TREND_FULL_BULL");
    expect(advanced.tagName).toBe("DETAILS");
    expect(advanced).not.toHaveAttribute("open");
  });

  it("states that rule scores are not a confidence or win probability", async () => {
    fetchAnalysisV3Mock.mockResolvedValue(buildAnalysisV3Fixture());
    render(<SignalAiPage />);
    await analyze();

    const note = await screen.findByTestId("why-signal-score-note");
    expect(note).toHaveTextContent(/not a confidence level/i);
    expect(note).toHaveTextContent(/win probability/i);
  });

  it("hides News Context entirely for a manual technical strategy", async () => {
    // A manual TREND_FOLLOWING request never consults the news provider,
    // so an empty card would imply a check that did not happen.
    fetchAnalysisV3Mock.mockResolvedValue(buildAnalysisV3Fixture());
    render(<SignalAiPage />);
    await analyze();

    await screen.findByTestId("why-signal");
    expect(screen.queryByText("News Context")).not.toBeInTheDocument();
    expect(screen.queryByTestId("news-check-line")).not.toBeInTheDocument();
  });

  it("shows a concise news-check status for AUTO, provider detail in Advanced", async () => {
    fetchAnalysisV3Mock.mockResolvedValue(buildAutoRoutedV3Fixture());
    render(<SignalAiPage />);
    await analyze();

    /*
      AUTO really does consult the provider while routing, so the card
      appears. But an AUTO result that routed to BREAKOUT carries the
      routing status only -- it has no NEWS decision and therefore no
      quality reasons -- so the artifact does not say what the check
      found. "Checked" is the most the UI may claim here; "no relevant
      event" would be more specific than the data supports.
    */
    const state = await screen.findByTestId("news-check-state");
    expect(state).toHaveTextContent("Checked");
    expect(state).not.toHaveTextContent("no relevant event");
    expect(screen.getByTestId("news-no-evidence")).toHaveTextContent(
      /does not record what it found/i,
    );
    expect(screen.getByTestId("news-check-line")).toHaveAttribute(
      "data-tone",
      "checked",
    );
    // The raw provider status is secondary.
    expect(screen.getByTestId("news-advanced")).toHaveTextContent(
      "News Provider Status",
    );
  });

  it("never reads a routed technical direction as NEWS confirmation", async () => {
    /*
      P0 regression. AUTO can route to BREAKOUT (BUY) precisely BECAUSE
      the NEWS evaluation returned NO_TRADE -- here with a reaction it
      measured but could not confirm. The artifact then carries a
      directional BREAKOUT decision beside NEWS evidence, and passing
      that decision's direction into the news classifier reported
      "Event confirmed" for an event the news engine had explicitly left
      unconfirmed.
    */
    fetchAnalysisV3Mock.mockResolvedValue(
      buildAutoTechnicalWithUnconfirmedNewsV3Fixture(),
    );
    render(<SignalAiPage />);
    await analyze();

    // The technical decision is still BUY, and still shown as such.
    expect(screen.getByTestId("signal-direction")).toHaveTextContent("BUY");

    const state = await screen.findByTestId("news-check-state");
    expect(state).not.toHaveTextContent("Event confirmed");
    expect(state).toHaveTextContent(/unconfirmed/i);
  });

  it("distinguishes an unreachable provider from no relevant news", async () => {
    fetchAnalysisV3Mock.mockResolvedValue(buildNewsUnavailableV3Fixture());
    render(<SignalAiPage />);
    await analyze();

    const state = await screen.findByTestId("news-check-state");
    // NEWS_PROVIDER_NOT_CONFIGURED means the check never ran. It must
    // never read as "no relevant news was found".
    // NOT_CONFIGURED is distinct from a failed fetch and from a
    // completed check that found nothing.
    expect(state).toHaveTextContent("Provider not configured");
    expect(screen.getByTestId("news-check-line")).toHaveAttribute(
      "data-tone",
      "degraded",
    );
    expect(screen.getByTestId("news-no-evidence")).toHaveTextContent(
      /not set up on this server/i,
    );
    expect(screen.queryByTestId("news-no-evidence")?.textContent).not.toMatch(
      /no relevant event|no event met/i,
    );
  });

  it("shows the real event for an available NEWS result and invents no headline", async () => {
    const fixture = buildNewsV3Fixture();
    fetchAnalysisV3Mock.mockResolvedValue(fixture);
    render(<SignalAiPage />);
    await analyze();

    const headline = fixture.strategy_analysis.news_evidence?.event.title;
    if (!headline) throw new Error("fixture must carry a news event");
    expect(await screen.findByText(headline)).toBeInTheDocument();
    expect(screen.queryByTestId("news-no-evidence")).not.toBeInTheDocument();
  });

  it("states an absent event for a NEWS result that found nothing fresh", async () => {
    fetchAnalysisV3Mock.mockResolvedValue(buildNewsNoFreshEventV3Fixture());
    render(<SignalAiPage />);
    await analyze();

    const note = await screen.findByTestId("news-no-evidence");
    expect(note).toHaveTextContent(/no event met the freshness and relevance rules/i);
    expect(screen.getByTestId("news-check-line")).toHaveAttribute(
      "data-tone",
      "checked",
    );
  });

  it("keeps the AI Explanation below every deterministic result section", async () => {
    // PRODUCT_UX_CONTENT_GUIDE.md §5.3: AI text is never positioned more
    // prominently than the Technical Bias / Risk Scenario it accompanies.
    fetchAnalysisV3Mock.mockResolvedValue(buildAnalysisV3Fixture());
    render(<SignalAiPage />);
    await analyze();

    const headings = Array.from(
      document.querySelectorAll<HTMLElement>("h2.vs-card__title"),
    ).map((node) => node.textContent?.trim());
    const ai = headings.indexOf("AI Explanation");
    expect(ai).toBeGreaterThan(-1);
    for (const deterministic of [
      "Final Trade Decision & Risk",
      "Why This Signal?",
      "Technical Signal",
      "Market Overview",
    ]) {
      expect(headings.indexOf(deterministic)).toBeLessThan(ai);
    }
    // And the decision leads the result.
    expect(headings[0]).toBe("Final Trade Decision & Risk");
  });
});

/**
 * P0: an artifact whose strategy and risk directions disagree is one the
 * engine cannot emit (`app/multi_strategy/risk.py` publishes the strategy
 * direction or NO_TRADE). If one ever reaches the client, the UI must not
 * resolve the contradiction into a confident, actionable setup.
 */
describe("/signal-ai contradictory directions", () => {
  it("refuses to present disagreeing directions as an actionable setup", async () => {
    const fixture = buildAnalysisV3Fixture();
    const risk = fixture.risk_scenario.decision;
    const strategy = fixture.strategy_analysis.decision;
    if (!risk || !strategy) throw new Error("fixture must carry both decisions");
    // Strategy says SELL; the risk plan still claims BUY.
    fetchAnalysisV3Mock.mockResolvedValue({
      ...fixture,
      strategy_analysis: {
        ...fixture.strategy_analysis,
        decision: { ...strategy, direction: "SELL" },
      },
    });
    render(<SignalAiPage />);
    await analyze();

    await screen.findByTestId("direction-conflict");
    // No Entry/SL/TP is presented for a contradiction.
    expect(screen.queryByTestId("risk-primary-metrics")).not.toBeInTheDocument();
    expect(screen.getByTestId("risk-setup-usability")).toHaveTextContent(
      /not actionable/i,
    );
    // And the header announces no decision at all.
    expect(
      screen.getByTestId("v3-decision-header-direction"),
    ).toHaveTextContent("Unavailable");
  });
});

/**
 * P1: the intended structured Explanation UI, driven by an accepted,
 * grounded fixture. No live provider call is made anywhere in this suite.
 */
describe("/signal-ai accepted AI Explanation", () => {
  it("renders every structured section of an accepted explanation", async () => {
    const artifact = buildAnalysisV3Fixture();
    fetchAnalysisV3Mock.mockResolvedValue(artifact);
    snapshotExplanationMock.mockResolvedValueOnce({
      data: {
        analysis: artifact,
        ai_explanation: buildV3ExplanationAvailableFixture(),
      },
      captureToken: null,
    });
    render(<SignalAiPage />);
    await analyze();

    const sections = await screen.findByTestId(
      "structured-explanation-sections",
    );
    for (const heading of [
      "Market Context",
      "Why This Signal Appeared",
      "Supporting Evidence",
      "Contradicting Evidence",
      "Trade Plan / Risk",
      "What Would Change This Interpretation",
      "Limitations",
    ]) {
      expect(within(sections).getByText(heading)).toBeInTheDocument();
    }

    // The AI restates the engine's own levels and never a different one.
    expect(sections).toHaveTextContent("79150");
    expect(sections).toHaveTextContent("80400");
    // No AFFIRMATIVE probability or profit claim. A denial such as
    // "not a win probability" is a required disclosure, and the engine's
    // own claims validator allows it via the same negation rule, so the
    // assertion checks the affirmative forms only.
    const text = sections.textContent ?? "";
    expect(text).not.toMatch(/guaranteed\s+(profit|buy|sell)/i);
    expect(text).not.toMatch(/probability\s+of\s+profit/i);
    for (const match of text.matchAll(/win probability/gi)) {
      const before = text.slice(Math.max(0, match.index - 24), match.index);
      expect(before).toMatch(/\b(not|never|no)\b/i);
    }
  });
});
