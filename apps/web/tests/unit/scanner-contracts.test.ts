import { describe, expect, it } from "vitest";
import {
  CANONICAL_SCANNER_UNIVERSE,
  SCANNER_VERSION,
  dailyScannerResultSchema,
  scannerItemSchema,
} from "../../lib/contracts/scanner";

function availableItem(overrides: Partial<Record<string, unknown>> = {}) {
  return {
    symbol: "BTCUSDT",
    timeframe: "H1",
    status: "AVAILABLE" as const,
    market_data_as_of: "2026-09-20T07:00:05Z",
    market_data_provider: "BINANCE",
    latest_closed_candle_open_time: "2026-09-20T06:00:00Z",
    latest_closed_candle_close_time: "2026-09-20T06:59:59.999000Z",
    latest_closed_candle_close: "65000.5",
    technical_bias: "BUY" as const,
    technical_score: 5,
    signal_strength: 80,
    rsi14: 55.0,
    adx14: 20.0,
    breakout_high20: true,
    breakdown_low20: false,
    quality_notes: [],
    matched_conditions: ["TECHNICAL_BIAS_BUY", "BREAKOUT_HIGH20"],
    qualifies: true,
    feature_version: "features-v0.1",
    strategy_version: "trend-baseline-v0.1",
    unavailable_reason: null,
    ...overrides,
  };
}

function unavailableItem(symbol: string, reason = "MARKET_DATA_UNAVAILABLE") {
  return {
    symbol,
    timeframe: "H1",
    status: "UNAVAILABLE" as const,
    market_data_as_of: null,
    market_data_provider: null,
    latest_closed_candle_open_time: null,
    latest_closed_candle_close_time: null,
    latest_closed_candle_close: null,
    technical_bias: null,
    technical_score: null,
    signal_strength: null,
    rsi14: null,
    adx14: null,
    breakout_high20: null,
    breakdown_low20: null,
    quality_notes: [],
    matched_conditions: [],
    qualifies: false,
    feature_version: null,
    strategy_version: null,
    unavailable_reason: reason,
  };
}

function scannerResult(items: unknown[]) {
  return {
    contract_version: SCANNER_VERSION,
    scanner_version: SCANNER_VERSION,
    timeframe: "H1",
    scan_reference_time: "2026-09-20T07:00:00Z",
    universe: [...CANONICAL_SCANNER_UNIVERSE],
    total_markets: 4,
    available_markets: items.filter((i) => (i as { status: string }).status === "AVAILABLE").length,
    unavailable_markets: items.filter((i) => (i as { status: string }).status === "UNAVAILABLE").length,
    qualifying_markets: items.filter(
      (i) => (i as { status: string; qualifies: boolean }).status === "AVAILABLE" && (i as { qualifies: boolean }).qualifies,
    ).length,
    items,
  };
}

describe("scannerItemSchema", () => {
  it("parses a valid AVAILABLE item", () => {
    expect(scannerItemSchema.safeParse(availableItem()).success).toBe(true);
  });

  it("parses a valid UNAVAILABLE item", () => {
    expect(scannerItemSchema.safeParse(unavailableItem("BTCUSDT")).success).toBe(true);
  });

  it("rejects an unexpected extra field (strict) -- no confidence/probability leak", () => {
    const broken = { ...availableItem(), confidence: 0.9 };
    expect(scannerItemSchema.safeParse(broken).success).toBe(false);
  });

  it("rejects a reference_entry-shaped field", () => {
    const broken = { ...availableItem(), reference_entry: "65000" };
    expect(scannerItemSchema.safeParse(broken).success).toBe(false);
  });

  it("rejects an invalid scanner condition value", () => {
    const broken = { ...availableItem(), matched_conditions: ["NOT_A_CONDITION"] };
    expect(scannerItemSchema.safeParse(broken).success).toBe(false);
  });

  it("rejects an invalid status value", () => {
    const broken = { ...availableItem(), status: "PENDING" };
    expect(scannerItemSchema.safeParse(broken).success).toBe(false);
  });

  it("keeps latest_closed_candle_close as a string, never coerced to number", () => {
    const parsed = scannerItemSchema.parse(availableItem());
    expect(typeof parsed.latest_closed_candle_close).toBe("string");
  });
});

describe("dailyScannerResultSchema", () => {
  it("parses a fully-available valid result", () => {
    const result = scannerResult([
      availableItem({ symbol: "BTCUSDT" }),
      availableItem({ symbol: "ETHUSDT", technical_bias: "SELL", matched_conditions: ["TECHNICAL_BIAS_SELL"] }),
      availableItem({ symbol: "BNBUSDT", technical_bias: "NO_TRADE", matched_conditions: [], qualifies: false }),
      availableItem({ symbol: "SOLUSDT" }),
    ]);
    const parsed = dailyScannerResultSchema.safeParse(result);
    expect(parsed.success).toBe(true);
  });

  it("parses a mixed available/unavailable result", () => {
    const result = scannerResult([
      availableItem({ symbol: "BTCUSDT" }),
      unavailableItem("ETHUSDT"),
      unavailableItem("BNBUSDT"),
      availableItem({ symbol: "SOLUSDT" }),
    ]);
    expect(dailyScannerResultSchema.safeParse(result).success).toBe(true);
  });

  it("rejects an unexpected contract_version", () => {
    const result = { ...scannerResult([]), contract_version: "daily-scanner-v0.2" };
    expect(dailyScannerResultSchema.safeParse(result).success).toBe(false);
  });

  it("rejects an unsupported timeframe", () => {
    const result = { ...scannerResult([]), timeframe: "D1" };
    expect(dailyScannerResultSchema.safeParse(result).success).toBe(false);
  });

  it("rejects a universe with the wrong length", () => {
    const result = { ...scannerResult([]), universe: ["BTCUSDT", "ETHUSDT"] };
    expect(dailyScannerResultSchema.safeParse(result).success).toBe(false);
  });

  it("rejects an unexpected extra top-level field (strict)", () => {
    const result = { ...scannerResult([]), predicted_side: "BUY" };
    expect(dailyScannerResultSchema.safeParse(result).success).toBe(false);
  });
});

describe("CANONICAL_SCANNER_UNIVERSE", () => {
  it("is exactly the four frozen symbols in canonical order", () => {
    expect(CANONICAL_SCANNER_UNIVERSE).toEqual(["BTCUSDT", "ETHUSDT", "BNBUSDT", "SOLUSDT"]);
  });
});
