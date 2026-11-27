import { readFileSync } from "node:fs";
import { join } from "node:path";
import { describe, expect, it } from "vitest";
import type { ExecSettings } from "../../app/account/types";
import { changed, effective, PRESETS, PRESET_TIMEFRAMES, rebase, validate } from "../../app/account/workspace/settings";

const base: ExecSettings = {
  mode: "SIMULATED", direction: "BOTH", lot_mode: "MANUAL", manual_lot: "0.01", equity_divisor: 100000,
  exit_mode: "MANUAL", tp_distance: "6", sl_distance: "4", session_mode: "BROKER_HOURS",
  session_start: "08:00", session_end: "22:00", daily_profit_target_pct: "3", daily_loss_limit_pct: "2",
  max_trades_per_day: 4, max_concurrent: 2, cooldown_minutes_after_tp: 60, max_reentry_after_sl: 1,
  close_after_24h: false, max_spread: "0.5", max_exposure_lots: "1", auto_execute: false, auto_timeframes: ["M15"],
  strategy_profile: "CUSTOM", risk_per_trade_pct: "0.5", reentry_mode: "LIMITED", daily_limit_unit: "PCT",
  daily_profit_target_usd: "100", daily_loss_limit_usd: "50", m15: null, h1: null,
};
const own = { direction: null, exit_mode: null, sl_distance: null, tp_distance: null, manual_lot: null, max_trades_per_day: null, max_spread: null };

describe("gold settings", () => {
  it("mirrors the engine's presets", () => {
    const source = readFileSync(join(__dirname, "../../../../services/engine/app/local_gold_exec.py"), "utf-8");
    const block = (name: string) => {
      const at = source.indexOf(`"${name}": {`);
      return source.slice(at, source.indexOf("}", at)).replace(/Decimal\("([^"]+)"\)/g, "$1");
    };
    for (const [name, preset] of Object.entries(PRESETS)) {
      for (const [key, value] of Object.entries(preset)) {
        expect(block(name), `${name}.${key}`).toContain(`"${key}": ${typeof value === "string" ? `"${value}"` : value}`);
      }
    }
    for (const [frame, distances] of Object.entries(PRESET_TIMEFRAMES)) {
      for (const [key, value] of Object.entries(distances)) expect(block(frame)).toContain(`"${key}": ${value}`);
    }
  });

  it("inherits, overrides and tightens as the engine does", () => {
    const s: ExecSettings = { ...base, m15: { ...own, sl_distance: "8", max_trades_per_day: 1 } };
    expect(effective(s, "M15")).toMatchObject({ sl_distance: "8", tp_distance: "6", max_trades_per_day: 4 });
    expect(effective(s, "H1")).toMatchObject({ sl_distance: "4" });
    expect(effective({ ...s, strategy_profile: "BALANCED", risk_per_trade_pct: "0.3" }, "M15")).toMatchObject({
      sl_distance: "8", tp_distance: "12", risk_per_trade_pct: "0.3", max_trades_per_day: 2, reentry_mode: "RISK_LIMITED" });
    const usd = { ...s, strategy_profile: "BALANCED" as const, daily_limit_unit: "USD" as const, reentry_mode: "OFF" as const };
    expect(effective(usd, "H1")).toMatchObject({ reentry_mode: "OFF", daily_loss_limit_pct: "2", daily_limit_unit: "USD" });
    expect(effective({ ...s, rr_ratio: "1" }, "M15")).toMatchObject({ sl_distance: "8", tp_distance: "8" });
    expect(effective({ ...s, rr_ratio: "2", h1: { ...own, sl_distance: "10" } }, "H1"))
      .toMatchObject({ sl_distance: "10", tp_distance: "20" });
    expect(effective({ ...s, rr_ratio: "2", sl_distance: "4e-1" }, "H1").tp_distance).toBe("0.8");
    expect(effective({ ...s, strategy_profile: "BALANCED", rr_ratio: "1" }, "H1"))
      .toMatchObject({ sl_distance: "16", tp_distance: "16" });
    expect(effective(s, "M15").tp_distance).toBe("6");
  });

  it("finds invalid values, hidden ones included", () => {
    expect(validate(base)).toEqual({});
    expect(validate({ ...base, lot_mode: "AUTO_COMPOUND", manual_lot: "0" })).toHaveProperty("manual_lot");
    expect(validate({ ...base, max_trades_per_day: 1.5 })).toHaveProperty("max_trades_per_day");
    expect(validate({ ...base, auto_timeframes: [] })).toHaveProperty("auto_timeframes");
    expect(validate({ ...base, sl_distance: "30" })).toHaveProperty("sl_distance");
    expect(validate({ ...base, h1: { ...own, sl_distance: "30" } })).toHaveProperty(["h1.sl_distance"]);
    // The value named is one the timeframe owns: an inherited input cannot be edited there.
    expect(Object.keys(validate({ ...base, h1: { ...own, tp_distance: "0.5" } }))).toEqual(["h1.tp_distance"]);
    expect(Object.keys(validate({ ...base, sl_distance: "30", h1: { ...own, max_spread: "0.2" } }))).toEqual(["sl_distance"]);
    expect(validate({ ...base, session_mode: "CUSTOM", session_end: "08:00" })).toHaveProperty("session_end");
    expect(validate({ ...base, rr_ratio: "2", m15: { ...own, sl_distance: "300" } })).toHaveProperty("rr_ratio");
  });

  it("keeps edits and takes everything else when the saved settings change", () => {
    const after = { ...base, mode: "DISABLED" as const, auto_execute: true };
    expect(rebase(base, { ...base, tp_distance: "9" }, after)).toEqual({ ...after, tp_distance: "9" });
    expect(changed(base, { ...base })).toBe(false);
  });
});
