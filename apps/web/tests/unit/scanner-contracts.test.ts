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
    asset_class: "CRYPTO",
    timeframe: "H1",
    status: "AVAILABLE" as const,
    market_data_as_of: "2026-09-20T07:00:05Z",
    market_data_provider: "BINANCE",
    latest_observation: "2026-09-20T06:59:59.999000Z",
    latest_closed_candle_open_time: "2026-09-20T06:00:00Z",
    latest_closed_candle_close_time: "2026-09-20T06:59:59.999000Z",
    latest_closed_candle_close: "65000.5",
    technical_bias: "BUY" as const,
    final_decision: null,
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
    asset_class: "CRYPTO",
    timeframe: "H1",
    status: "UNAVAILABLE" as const,
    market_data_as_of: null,
    market_data_provider: null,
    latest_observation: null,
    latest_closed_candle_open_time: null,
    latest_closed_candle_close_time: null,
    latest_closed_candle_close: null,
    technical_bias: null,
    final_decision: null,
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
      availableItem({
        symbol: "ETHUSDT",
        technical_bias: "SELL",
        breakout_high20: false,
        matched_conditions: ["TECHNICAL_BIAS_SELL"],
      }),
      availableItem({
        symbol: "BNBUSDT",
        technical_bias: "NO_TRADE",
        breakout_high20: false,
        matched_conditions: [],
        qualifies: false,
      }),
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
    const result = { ...scannerResult([]), contract_version: "daily-scanner-v0.1" };
    expect(dailyScannerResultSchema.safeParse(result).success).toBe(false);
  });

  it("rejects an unsupported timeframe", () => {
    const result = { ...scannerResult([]), timeframe: "W1" };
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

// --- D104: scanner response-contract semantic invariants -------------------

function fourItems(): Record<string, unknown>[] {
  return [
    availableItem({
      symbol: "BTCUSDT",
      technical_bias: "BUY",
      breakout_high20: false,
      matched_conditions: ["TECHNICAL_BIAS_BUY"],
      qualifies: true,
    }),
    availableItem({
      symbol: "ETHUSDT",
      technical_bias: "SELL",
      breakout_high20: false,
      matched_conditions: ["TECHNICAL_BIAS_SELL"],
      qualifies: true,
    }),
    availableItem({
      symbol: "BNBUSDT",
      technical_bias: "NO_TRADE",
      breakout_high20: false,
      matched_conditions: [],
      qualifies: false,
    }),
    unavailableItem("SOLUSDT"),
  ];
}

function validResult(overrides: Partial<Record<string, unknown>> = {}) {
  return { ...scannerResult(fourItems()), ...overrides };
}

describe("D104: scannerItemSchema semantic invariants", () => {
  it("rejects an unsupported symbol", () => {
    expect(scannerItemSchema.safeParse(availableItem({ symbol: "DOGEUSDT" })).success).toBe(false);
  });

  it("rejects an unsupported timeframe", () => {
    expect(scannerItemSchema.safeParse(availableItem({ timeframe: "W1" })).success).toBe(false);
  });

  it("rejects an AVAILABLE item missing a required fact", () => {
    expect(
      scannerItemSchema.safeParse(availableItem({ market_data_as_of: null })).success,
    ).toBe(false);
  });

  it("rejects an AVAILABLE item carrying unavailable_reason", () => {
    expect(
      scannerItemSchema.safeParse(availableItem({ unavailable_reason: "SCANNER_ITEM_ERROR" })).success,
    ).toBe(false);
  });

  it("rejects an UNAVAILABLE item carrying technical_bias=BUY", () => {
    expect(
      scannerItemSchema.safeParse({ ...unavailableItem("BTCUSDT"), technical_bias: "BUY" }).success,
    ).toBe(false);
  });

  it("rejects an UNAVAILABLE item carrying the latest close", () => {
    expect(
      scannerItemSchema.safeParse({
        ...unavailableItem("BTCUSDT"),
        latest_closed_candle_close: "100",
      }).success,
    ).toBe(false);
  });

  it("rejects an UNAVAILABLE item carrying matched_conditions", () => {
    expect(
      scannerItemSchema.safeParse({
        ...unavailableItem("BTCUSDT"),
        matched_conditions: ["BREAKOUT_HIGH20"],
      }).success,
    ).toBe(false);
  });

  it("rejects an UNAVAILABLE item with qualifies=true", () => {
    expect(
      scannerItemSchema.safeParse({ ...unavailableItem("BTCUSDT"), qualifies: true }).success,
    ).toBe(false);
  });

  it("rejects qualifies=true with empty matched_conditions", () => {
    expect(
      scannerItemSchema.safeParse(availableItem({ matched_conditions: [], qualifies: true })).success,
    ).toBe(false);
  });

  it("rejects a matched-condition mismatch (BUY item missing TECHNICAL_BIAS_BUY)", () => {
    expect(
      scannerItemSchema.safeParse(
        availableItem({
          technical_bias: "BUY",
          breakout_high20: false,
          matched_conditions: [],
          qualifies: false,
        }),
      ).success,
    ).toBe(false);
  });
});

describe("D104: dailyScannerResultSchema semantic invariants", () => {
  it("accepts a genuinely valid result", () => {
    expect(dailyScannerResultSchema.safeParse(validResult()).success).toBe(true);
  });

  it("rejects a universe containing an unsupported symbol", () => {
    const result = validResult({ universe: ["BTCUSDT", "ETHUSDT", "BNBUSDT", "DOGEUSDT"] });
    expect(dailyScannerResultSchema.safeParse(result).success).toBe(false);
  });

  it("rejects a universe with a duplicated symbol", () => {
    const result = validResult({ universe: ["BTCUSDT", "BTCUSDT", "BNBUSDT", "SOLUSDT"] });
    expect(dailyScannerResultSchema.safeParse(result).success).toBe(false);
  });

  it("rejects a universe in the wrong canonical order", () => {
    const result = validResult({ universe: ["ETHUSDT", "BTCUSDT", "BNBUSDT", "SOLUSDT"] });
    expect(dailyScannerResultSchema.safeParse(result).success).toBe(false);
  });

  it("rejects items with an unsupported symbol", () => {
    const items = fourItems();
    items[3] = { ...items[3], symbol: "DOGEUSDT" };
    expect(dailyScannerResultSchema.safeParse(scannerResult(items)).success).toBe(false);
  });

  it("rejects items in the wrong order", () => {
    const items = fourItems();
    [items[0], items[1]] = [items[1], items[0]];
    expect(dailyScannerResultSchema.safeParse(scannerResult(items)).success).toBe(false);
  });

  it("rejects a duplicated item symbol", () => {
    const items = fourItems();
    items[3] = { ...unavailableItem("BTCUSDT") };
    expect(dailyScannerResultSchema.safeParse(scannerResult(items)).success).toBe(false);
  });

  it("rejects an item timeframe that mismatches the result timeframe", () => {
    const items = fourItems();
    items[0] = { ...items[0], timeframe: "H4" };
    expect(dailyScannerResultSchema.safeParse(scannerResult(items)).success).toBe(false);
  });

  it("rejects total_markets != 4", () => {
    expect(dailyScannerResultSchema.safeParse(validResult({ total_markets: 999 })).success).toBe(
      false,
    );
  });

  it("rejects an incorrect available_markets count", () => {
    expect(
      dailyScannerResultSchema.safeParse(validResult({ available_markets: 4, unavailable_markets: 1 }))
        .success,
    ).toBe(false);
  });

  it("rejects an incorrect unavailable_markets count", () => {
    expect(
      dailyScannerResultSchema.safeParse(validResult({ unavailable_markets: 0 })).success,
    ).toBe(false);
  });

  it("rejects an incorrect qualifying_markets count", () => {
    expect(
      dailyScannerResultSchema.safeParse(validResult({ qualifying_markets: 999 })).success,
    ).toBe(false);
  });

  it("rejects an UNAVAILABLE item carrying authoritative technical data inside a full result", () => {
    const items = fourItems();
    items[3] = { ...items[3], technical_bias: "BUY" };
    expect(dailyScannerResultSchema.safeParse(scannerResult(items)).success).toBe(false);
  });

  it("rejects an AVAILABLE item missing a required fact inside a full result", () => {
    const items = fourItems();
    items[0] = { ...items[0], market_data_provider: null };
    expect(dailyScannerResultSchema.safeParse(scannerResult(items)).success).toBe(false);
  });

  it("rejects a qualifies/matched-condition mismatch inside a full result", () => {
    const items = fourItems();
    items[2] = { ...items[2], qualifies: true };
    expect(dailyScannerResultSchema.safeParse(scannerResult(items)).success).toBe(false);
  });
});
