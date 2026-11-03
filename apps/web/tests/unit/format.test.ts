import { describe, expect, it } from "vitest";
import { formatDecimalDisplay, formatDecimalOrDash } from "../../lib/format/decimal";
import { formatUtcTimestamp } from "../../lib/format/datetime";
import { formatRatioAsPercent, formatSignalStrength } from "../../lib/format/percent";

describe("formatDecimalDisplay", () => {
  it("preserves full precision while trimming trailing zeros", () => {
    expect(formatDecimalDisplay("80380.01000000")).toBe("80,380.01");
  });

  it("preserves a very small decimal exactly", () => {
    expect(formatDecimalDisplay("0.000012340000", { maxDecimals: 12 })).toBe("0.00001234");
  });

  it("formats a large value with thousands separators", () => {
    expect(formatDecimalDisplay("1234567.89000000")).toBe("1,234,567.89");
  });

  it("formats a negative value correctly", () => {
    expect(formatDecimalDisplay("-980.50000000")).toBe("-980.5");
  });

  it("never mutates the source string itself", () => {
    const source = "80380.01000000";
    formatDecimalDisplay(source);
    expect(source).toBe("80380.01000000");
  });

  it("falls back to the raw string for a non-decimal value", () => {
    expect(formatDecimalDisplay("not-a-number")).toBe("not-a-number");
  });
});

describe("formatDecimalOrDash", () => {
  it("renders a dash for null", () => {
    expect(formatDecimalOrDash(null)).toBe("—");
  });

  it("renders a dash for undefined", () => {
    expect(formatDecimalOrDash(undefined)).toBe("—");
  });

  it("formats a present value", () => {
    expect(formatDecimalOrDash("100.00000000")).toBe("100");
  });
});

describe("formatUtcTimestamp", () => {
  it("formats an ISO timestamp explicitly as UTC", () => {
    expect(formatUtcTimestamp("2026-09-20T07:51:00Z")).toBe("20 Sep 2026, 07:51 UTC");
    expect(formatUtcTimestamp("2026-09-20T07:51:09Z", true)).toBe("20 Sep 2026, 07:51:09 UTC");
  });

  it("renders a dash for null", () => {
    expect(formatUtcTimestamp(null)).toBe("—");
  });

  it("renders a dash for an invalid timestamp", () => {
    expect(formatUtcTimestamp("not-a-date")).toBe("—");
  });
});

describe("formatRatioAsPercent", () => {
  it("converts a ratio to an explicit percent string", () => {
    expect(formatRatioAsPercent(0.0234)).toBe("2.34%");
  });

  it("renders a dash for null", () => {
    expect(formatRatioAsPercent(null)).toBe("—");
  });
});

describe("formatSignalStrength", () => {
  it("renders as N / 100, never a percent sign", () => {
    expect(formatSignalStrength(72)).toBe("72 / 100");
  });

  it("renders a dash for null", () => {
    expect(formatSignalStrength(null)).toBe("—");
  });
});
