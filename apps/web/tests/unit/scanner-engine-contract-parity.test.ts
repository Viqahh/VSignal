/**
 * The scanner BFF rejects a semantically malformed engine result rather
 * than repairing it (D104), which is correct -- but it also means a
 * canonical instrument the engine has admitted to its universe and the
 * web contract has not is a total scanner outage, not a degradation:
 * `dailyScannerResultSchema` fails and `app/api/scanner/route.ts` maps
 * that to a sanitized `502 ENGINE_UPSTREAM_ERROR`, which the page
 * renders as "Scanner is currently unavailable."
 *
 * That is exactly what `US100` did in production after it was routed
 * through FP Markets cTrader (engine commit e044e5c) without
 * `SCANNER_SYMBOLS` being extended. Two guards, offline:
 *
 * 1. A captured engine response for the reported production condition
 *    (Binance healthy, Twelve Data rate limited) must parse.
 * 2. `SCANNER_SYMBOLS` must cover every canonical cross-asset
 *    instrument the engine declares, read from the engine's own source
 *    rather than from a second hand-maintained list -- the omission
 *    above is precisely what a second hand-maintained list cannot catch.
 */

import { readFileSync } from "node:fs";
import { join } from "node:path";
import { describe, expect, it } from "vitest";
import { SCANNER_SYMBOLS, dailyScannerResultSchema } from "../../lib/contracts/scanner";
import partialAvailability from "../fixtures/scannerM5PartialAvailability.json";

/** The canonical instrument ids the engine's cross-asset domain declares. */
function engineCanonicalInstruments(): string[] {
  const source = readFileSync(
    join(__dirname, "../../../../services/engine/app/cross_asset/domain.py"),
    "utf8",
  );
  // `CANONICAL_INSTRUMENTS` is built from `_spec(...)` calls, and
  // `_spec` has no other caller -- so every instrument the engine
  // declares appears exactly as `_spec("SYMBOL"`.
  const keys = [...source.matchAll(/_spec\("([A-Z0-9]+)"/g)].map((match) => match[1]);
  if (keys.length === 0) throw new Error("parsed no canonical instruments from the engine source");
  return [...new Set(keys)];
}

describe("scanner engine/web contract parity", () => {
  it("parses a real M5 engine response with crypto available and forex rate limited", () => {
    const parsed = dailyScannerResultSchema.safeParse(partialAvailability);
    expect(parsed.error?.issues ?? []).toEqual([]);
    expect(parsed.success).toBe(true);
  });

  it("keeps the crypto results a provider failure must never destroy", () => {
    const parsed = dailyScannerResultSchema.parse(partialAvailability);
    const available = parsed.items.filter((item) => item.status === "AVAILABLE");
    expect(available.map((item) => item.symbol)).toEqual([
      "BTCUSDT",
      "ETHUSDT",
      "BNBUSDT",
      "SOLUSDT",
    ]);
    // A rate-limited provider degrades its own market and fabricates
    // nothing -- no price, no bias, no score survives on those items.
    for (const item of parsed.items.filter((candidate) => candidate.status === "UNAVAILABLE")) {
      expect(item.unavailable_reason).not.toBeNull();
      expect(item.latest_closed_candle_close).toBeNull();
      expect(item.technical_bias).toBeNull();
      expect(item.signal_strength).toBeNull();
    }
  });

  it("covers every canonical instrument the engine can admit to the universe", () => {
    const missing = engineCanonicalInstruments().filter(
      (instrument) => !(SCANNER_SYMBOLS as readonly string[]).includes(instrument),
    );
    expect(missing).toEqual([]);
  });
});
