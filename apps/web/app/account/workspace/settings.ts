import { TIMEFRAMES, type ExecSettings, type Timeframe, type TimeframeSettings } from "../types";

export type Profile = ExecSettings["strategy_profile"];
export const profileOf = (s: ExecSettings): Profile => s.strategy_profile ?? "CUSTOM";
export const frameKey = (frame: Timeframe) => (frame === "M15" ? "m15" : "h1");

const targetFor = (stop: string, ratio: "1" | "2") => {
  const parts = /^(\d+)(?:\.(\d+))?(?:e([+-]?\d+))?$/i.exec(stop);
  if (!parts) return ""; // validation reports malformed distances
  const places = (parts[2]?.length ?? 0) - Number(parts[3] ?? 0);
  if (!Number.isSafeInteger(places) || Math.abs(places) > 1000) return "";
  const digits = String(BigInt(parts[1] + (parts[2] ?? "")) * BigInt(ratio)).padStart(places + 1, "0");
  return places > 0 ? `${digits.slice(0, -places)}.${digits.slice(-places)}`.replace(/\.?0+$/, "")
    : digits + "0".repeat(-places);
};

// Mirrors PRESETS and PRESET_TIMEFRAMES in services/engine/app/local_gold_exec.py; the engine
// decides. goldSettings.test.ts fails if the two drift apart.
export const PRESETS = {
  CONSERVATIVE: {
    risk_per_trade_pct: 0.25, max_trades_per_day: 1, max_concurrent: 1, reentry_mode: "OFF",
    daily_loss_limit_pct: 1, daily_profit_target_pct: 1.5,
  },
  BALANCED: {
    risk_per_trade_pct: 0.5, max_trades_per_day: 2, max_concurrent: 1, reentry_mode: "RISK_LIMITED",
    daily_loss_limit_pct: 2, daily_profit_target_pct: 3,
  },
} as const;
export const PRESET_TIMEFRAMES = {
  M15: { sl_distance: "8", tp_distance: "12" },
  H1: { sl_distance: "16", tp_distance: "24" },
} as const;

/** What an entry on one timeframe is judged against. A preset only tightens saved ceilings. */
export function effective(s: ExecSettings, frame: Timeframe): ExecSettings {
  const profile = profileOf(s);
  let result: ExecSettings;
  if (profile !== "CUSTOM") {
    const p = PRESETS[profile];
    const usd = s.daily_limit_unit === "USD";
    const tighter = (key: "risk_per_trade_pct" | "daily_loss_limit_pct" | "daily_profit_target_pct") =>
      String(Math.min(p[key], Number(s[key])));
    result = {
      ...s, ...PRESET_TIMEFRAMES[frame], lot_mode: "RISK_PCT", exit_mode: "MANUAL",
      risk_per_trade_pct: tighter("risk_per_trade_pct"),
      max_trades_per_day: Math.min(p.max_trades_per_day, s.max_trades_per_day),
      max_concurrent: Math.min(p.max_concurrent, s.max_concurrent),
      reentry_mode: s.reentry_mode === "OFF" ? "OFF" : p.reentry_mode,
      ...(usd ? {} : {
        daily_loss_limit_pct: tighter("daily_loss_limit_pct"),
        daily_profit_target_pct: tighter("daily_profit_target_pct"),
      }),
    };
  } else {
    const own = Object.fromEntries(Object.entries(s[frameKey(frame)] ?? {})
      .filter(([key, value]) => value !== null && key !== "max_trades_per_day"));
    result = { ...s, ...own };
  }
  return s.rr_ratio && result.exit_mode === "MANUAL"
    ? { ...result, tp_distance: targetFor(result.sl_distance, s.rr_ratio) } : result;
}

// The engine's DYNAMIC rule (plan_entry in local_gold_exec.py): a simple 14-bar ATR of that
// timeframe's closed broker candles, with a floor of twice the current spread on the stop.
export const BARE_WARNING = "NO SL/TP: the broker does not limit losses. Victory AI closes positions at the daily loss limit only while the Mac, host, and terminal are running; losses may exceed the limit. Available only in a Demo session whose authorization permits it.";
export const DYNAMIC_SHORT = "SL is the greater of 1.5 × ATR(14) or 2 × spread; TP is 2 × SL";
export const DYNAMIC_NOTE = "Simple ATR from 15 consecutive closed broker candles on that timeframe; incomplete history blocks entries. Manual distance is not used. Not validated.";

/** Text of what one timeframe sizes its order with. */
export function lotText(s: ExecSettings): string {
  return s.lot_mode === "MANUAL" ? `${s.manual_lot} lot`
    : s.lot_mode === "RISK_PCT" ? `${s.risk_per_trade_pct}% risk`
      : s.starting_capital ? "capital / 100,000" : "balance / 100,000";
}
export function riskReward(sl: unknown, tp: unknown): string | null {
  const ratio = Number(tp) / Number(sl);
  return Number(sl) > 0 && Number(tp) > 0 && Number.isFinite(ratio) ? `1 : ${ratio.toFixed(2)}` : null;
}

type Bound = { label: string; max: number; min?: number; whole?: boolean };
// The bounds of ExecSettings / TimeframeSettings; `min` absent means "greater than 0".
export const BOUNDS = {
  manual_lot: { label: "Manual lot", max: 50 },
  risk_per_trade_pct: { label: "Risk per entry %", max: 2 },
  tp_distance: { label: "Take profit", max: 500 },
  sl_distance: { label: "Stop loss", max: 500 },
  daily_profit_target_pct: { label: "Daily profit target %", max: 100 },
  daily_loss_limit_pct: { label: "Daily loss limit %", max: 100 },
  daily_profit_target_usd: { label: "Daily profit target USD", max: 1_000_000 },
  daily_loss_limit_usd: { label: "Daily loss limit USD", max: 1_000_000 },
  max_trades_per_day: { label: "Max. entries per day", min: 1, max: 50, whole: true },
  max_concurrent: { label: "Max. concurrent positions", min: 1, max: 2, whole: true },
  max_reentry_after_sl: { label: "Number of re-entries", min: 0, max: 10, whole: true },
  max_spread: { label: "Spread limit", max: 50 },
  max_exposure_lots: { label: "Exposure limit (lots)", max: 100 },
  starting_capital: { label: "Starting capital (USD)", max: 100_000_000 },
} satisfies Partial<Record<keyof ExecSettings, Bound>>;
export type NumberKey = keyof typeof BOUNDS;
export type FrameNumberKey = "sl_distance" | "tp_distance" | "manual_lot" | "max_trades_per_day" | "max_spread";
export const FRAME_NUMBERS: { key: FrameNumberKey; label: string; step: string }[] = [
  { key: "tp_distance", label: "take profit", step: "0.1" },
  { key: "sl_distance", label: "stop loss", step: "0.1" },
  { key: "manual_lot", label: "manual lot", step: "0.01" },
  { key: "max_trades_per_day", label: "entries per day", step: "1" },
  { key: "max_spread", label: "spread", step: "0.01" },
];

function outOfBounds(value: unknown, { max, min, whole }: Bound): string {
  const n = typeof value === "number" ? value : value === "" || value == null ? NaN : Number(value);
  if (!Number.isFinite(n)) return "enter a number";
  if (whole && !Number.isInteger(n)) return "must be a whole number";
  if (min === undefined ? n <= 0 : n < min) return min === undefined ? "must be greater than 0" : `minimum ${min}`;
  return n > max ? `maximum ${max}` : "";
}

/** Problems by field path ("sl_distance", "m15.sl_distance"); hidden fields are checked too. */
export function validate(s: ExecSettings): Record<string, string> {
  const found: Record<string, string> = {};
  for (const [key, bound] of Object.entries(BOUNDS)) {
    if (key === "starting_capital" && s.starting_capital == null) continue; // the broker balance
    const problem = outOfBounds(s[key as NumberKey], bound);
    if (problem) found[key] = `${bound.label}: ${problem}`;
  }
  const wide = (sl: unknown, tp: unknown) => Number(sl) >= Number(tp) * 5;
  if (!s.rr_ratio && !found.sl_distance && !found.tp_distance && wide(s.sl_distance, s.tp_distance)) {
    found.sl_distance = "Stop loss: must be less than 5 × take profit";
  }
  for (const frame of TIMEFRAMES) {
    const own = s[frameKey(frame)];
    if (!own) continue;
    for (const { key, label } of FRAME_NUMBERS) {
      if (own[key] === null) continue;
      const problem = outOfBounds(own[key], BOUNDS[key]);
      if (problem) found[`${frameKey(frame)}.${key}`] = `${frame} ${label}: ${problem}`;
    }
    // Named on a value this timeframe owns: an inherited one is corrected under Umum.
    const key = own.sl_distance !== null ? "sl_distance" : own.tp_distance !== null ? "tp_distance" : null;
    if (!s.rr_ratio && key && wide(own.sl_distance ?? s.sl_distance, own.tp_distance ?? s.tp_distance)) {
      found[`${frameKey(frame)}.${key}`] ??= `${frame}: stop loss must be less than 5 × take profit`;
    }
    if (s.rr_ratio && Number(effective(s, frame).tp_distance) > 500) {
      found[`${frameKey(frame)}.sl_distance`] = `${frame}: take profit maximum is 500`;
    }
  }
  if (s.rr_ratio && TIMEFRAMES.some((frame) => Number(effective(s, frame).tp_distance) > 500)) {
    found.rr_ratio = "Risk : Reward: take profit maximum is 500";
  }
  if (s.auto_timeframes.length === 0) found.auto_timeframes = "Active timeframes: select at least one";
  for (const key of ["session_start", "session_end"] as const) {
    if (!/^\d{2}:\d{2}/.test(s[key])) found[key] = "Session window: enter start and end times";
  }
  if (s.session_mode === "CUSTOM" && s.session_start === s.session_end) {
    found.session_end = "Session window: start and end times cannot be equal";
  }
  return found;
}

const same = (a: unknown, b: unknown) => JSON.stringify(a) === JSON.stringify(b);
export const changed = (a: ExecSettings, b: ExecSettings): boolean =>
  (Object.keys({ ...a, ...b }) as (keyof ExecSettings)[]).some((key) => !same(a[key], b[key]));

/** New saved settings arrived: take them, and keep only what the owner has edited since. */
export function rebase(before: ExecSettings, draft: ExecSettings, after: ExecSettings): ExecSettings {
  const edits = (Object.keys(draft) as (keyof ExecSettings)[])
    .filter((key) => !same(draft[key], before[key]));
  return { ...after, ...Object.fromEntries(edits.map((key) => [key, draft[key]])) };
}

export const EMPTY_FRAME: TimeframeSettings = {
  direction: null, exit_mode: null, sl_distance: null, tp_distance: null, manual_lot: null,
  max_trades_per_day: null, max_spread: null,
};
