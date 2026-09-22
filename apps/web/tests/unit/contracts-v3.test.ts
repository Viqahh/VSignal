import { describe, expect, it } from "vitest";
import {
  decisionSupportAnalysisV3Schema,
  selectedStrategyFamilySchema,
  strategyDecisionSchema,
  strategyFamilySchema,
  tradingStyleSchema,
} from "../../lib/contracts/analysisV3";
import {
  STRATEGY_FAMILIES,
  SUPPORTED_SYMBOLS,
  TRADING_STYLES,
  V3_TIMEFRAMES,
} from "../../lib/product/v3Constants";
import {
  buildAnalysisV3Fixture,
  buildAutoRoutedV3Fixture,
  buildNewsUnavailableV3Fixture,
  buildNewsV3Fixture,
  buildNoTradeNoEntryV3Fixture,
} from "../fixtures/analysisV3";

describe("v3 selection universe mirrors the accepted engine domain", () => {
  it("offers exactly the four accepted symbols", () => {
    expect([...SUPPORTED_SYMBOLS]).toEqual(["BTCUSDT", "ETHUSDT", "BNBUSDT", "SOLUSDT"]);
  });

  it("offers exactly the seven accepted v2/v3 timeframes", () => {
    expect([...V3_TIMEFRAMES]).toEqual(["M1", "M5", "M15", "M30", "H1", "H4", "D1"]);
  });

  it("offers exactly the four accepted trading styles", () => {
    expect([...TRADING_STYLES]).toEqual(["SCALPING", "DAY_TRADE", "SWING", "POSITION"]);
  });

  it("offers exactly the six accepted strategy families", () => {
    expect([...STRATEGY_FAMILIES]).toEqual([
      "AUTO",
      "TREND_FOLLOWING",
      "MEAN_REVERSION",
      "BREAKOUT",
      "NEWS",
      "SYSTEMATIC_QUANT",
    ]);
  });

  it("accepts every style x timeframe pair -- there is no compatibility matrix", () => {
    for (const style of TRADING_STYLES) {
      for (const timeframe of V3_TIMEFRAMES) {
        const analysis = buildAnalysisV3Fixture({ trading_style: style });
        analysis.market_overview.timeframe = timeframe;
        expect(decisionSupportAnalysisV3Schema.safeParse(analysis).success).toBe(true);
      }
    }
  });
});

describe("v3 contract validation", () => {
  it("accepts the canonical manual TREND_FOLLOWING artifact", () => {
    expect(decisionSupportAnalysisV3Schema.safeParse(buildAnalysisV3Fixture()).success).toBe(true);
  });

  it("accepts an AUTO artifact whose requested family differs from the selected one", () => {
    const parsed = decisionSupportAnalysisV3Schema.safeParse(buildAutoRoutedV3Fixture());
    expect(parsed.success).toBe(true);
    if (!parsed.success) return;
    expect(parsed.data.requested_strategy_family).toBe("AUTO");
    expect(parsed.data.selected_strategy_family).toBe("BREAKOUT");
    expect(parsed.data.requested_strategy_family).not.toBe(parsed.data.selected_strategy_family);
    expect(parsed.data.strategy_analysis.routing_audit?.router_version).toBe("auto-router-v0.1");
  });

  it("never allows selected_strategy_family to be AUTO", () => {
    expect(selectedStrategyFamilySchema.safeParse("AUTO").success).toBe(false);
    expect(strategyFamilySchema.safeParse("AUTO").success).toBe(true);
    const body = { ...buildAnalysisV3Fixture(), selected_strategy_family: "AUTO" };
    expect(decisionSupportAnalysisV3Schema.safeParse(body).success).toBe(false);
  });

  it("accepts NEWS scoreless semantics -- null score/max/strength", () => {
    const parsed = decisionSupportAnalysisV3Schema.safeParse(buildNewsV3Fixture());
    expect(parsed.success).toBe(true);
    if (!parsed.success) return;
    const decision = parsed.data.strategy_analysis.decision;
    expect(decision?.strategy_family).toBe("NEWS");
    expect(decision?.strategy_score).toBeNull();
    expect(decision?.max_abs_strategy_score).toBeNull();
    expect(decision?.signal_strength).toBeNull();
  });

  it("accepts an UNAVAILABLE NEWS strategy analysis with UNAVAILABLE_STRATEGY risk", () => {
    const parsed = decisionSupportAnalysisV3Schema.safeParse(buildNewsUnavailableV3Fixture());
    expect(parsed.success).toBe(true);
    if (!parsed.success) return;
    expect(parsed.data.strategy_analysis.status).toBe("UNAVAILABLE");
    expect(parsed.data.strategy_analysis.unavailable_reason).toBe("NEWS_PROVIDER_NOT_CONFIGURED");
    expect(parsed.data.risk_scenario.status).toBe("UNAVAILABLE_STRATEGY");
  });

  it("accepts a NO_TRADE artifact with no authoritative reference entry", () => {
    const parsed = decisionSupportAnalysisV3Schema.safeParse(buildNoTradeNoEntryV3Fixture());
    expect(parsed.success).toBe(true);
    if (!parsed.success) return;
    expect(parsed.data.strategy_analysis.decision?.direction).toBe("NO_TRADE");
    expect(parsed.data.risk_scenario.status).toBe("UNAVAILABLE_NO_REFERENCE_ENTRY");
    expect(parsed.data.risk_scenario.reference_entry).toBeNull();
  });

  it("rejects an unknown field rather than silently dropping it", () => {
    const body = { ...buildAnalysisV3Fixture(), technical_analysis: {} };
    expect(decisionSupportAnalysisV3Schema.safeParse(body).success).toBe(false);
  });

  it("rejects a non-string decimal (a JS number) for an authoritative price", () => {
    const body = buildAnalysisV3Fixture();
    const broken = {
      ...body,
      risk_scenario: { ...body.risk_scenario, analysis_price: 80380.01 },
    };
    expect(decisionSupportAnalysisV3Schema.safeParse(broken).success).toBe(false);
  });

  it("rejects an unknown trading style or strategy family value", () => {
    expect(tradingStyleSchema.safeParse("HODL").success).toBe(false);
    expect(strategyFamilySchema.safeParse("MARTINGALE").success).toBe(false);
  });

  it("rejects a strategy decision carrying a non-null confidence", () => {
    const decision = { ...buildAnalysisV3Fixture().strategy_analysis.decision, confidence: 0.9 };
    expect(strategyDecisionSchema.safeParse(decision).success).toBe(false);
  });
});
