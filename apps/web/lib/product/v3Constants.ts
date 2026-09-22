/**
 * The A9 v3 selection universe for the supervisor Signal AI demo
 * (`/signal-ai`). Mirrors the accepted engine domain exactly -- never
 * invented, never a superset:
 *
 * - symbols: `app.market_data.symbols.SUPPORTED_SYMBOLS` (shared with v1);
 * - timeframes: `app.trading_modes.domain.Timeframe` (the full accepted
 *   seven-timeframe v2/v3 universe, *not* the three-timeframe v1 subset
 *   in `./constants.ts`);
 * - trading styles: `app.trading_modes.domain.TradingStyle`;
 * - strategy families: `app.multi_strategy.domain.StrategyFamily`.
 *
 * `TradingStyle` is an independent first-class input in v2/v3 -- it is
 * deliberately NOT derived from timeframe here (that derivation belongs
 * only to the legacy v1 surface), and every style x timeframe pair is
 * valid: the accepted domain has no compatibility matrix.
 */

export { SUPPORTED_SYMBOLS, isSupportedSymbol, type Symbol } from "./constants";

export const V3_TIMEFRAMES = ["M1", "M5", "M15", "M30", "H1", "H4", "D1"] as const;
export type V3Timeframe = (typeof V3_TIMEFRAMES)[number];

export const TRADING_STYLES = ["SCALPING", "DAY_TRADE", "SWING", "POSITION"] as const;
export type TradingStyle = (typeof TRADING_STYLES)[number];

export const STRATEGY_FAMILIES = [
  "AUTO",
  "TREND_FOLLOWING",
  "MEAN_REVERSION",
  "BREAKOUT",
  "NEWS",
  "SYSTEMATIC_QUANT",
] as const;
export type StrategyFamily = (typeof STRATEGY_FAMILIES)[number];

/**
 * `selected_strategy_family` can never be `AUTO` -- `AUTO` is routing
 * provenance, not an executed strategy identity (accepted A9A/A9B
 * invariant, mechanically enforced by the engine's own model validators).
 */
export const SELECTABLE_STRATEGY_FAMILIES = [
  "TREND_FOLLOWING",
  "MEAN_REVERSION",
  "BREAKOUT",
  "NEWS",
  "SYSTEMATIC_QUANT",
] as const;
export type SelectedStrategyFamily = (typeof SELECTABLE_STRATEGY_FAMILIES)[number];

export const DEFAULT_V3_TIMEFRAME: V3Timeframe = "H1";
export const DEFAULT_TRADING_STYLE: TradingStyle = "DAY_TRADE";
export const DEFAULT_STRATEGY_FAMILY: StrategyFamily = "AUTO";

/** Display labels only -- the canonical wire value is always the enum name. */
export const SYMBOL_DISPLAY_LABEL: Record<string, string> = {
  BTCUSDT: "BTC/USDT",
  ETHUSDT: "ETH/USDT",
  BNBUSDT: "BNB/USDT",
  SOLUSDT: "SOL/USDT",
};

export const TRADING_STYLE_LABEL: Record<TradingStyle, string> = {
  SCALPING: "Scalping",
  DAY_TRADE: "Day Trade",
  SWING: "Swing",
  POSITION: "Position",
};

export const STRATEGY_FAMILY_LABEL: Record<StrategyFamily, string> = {
  AUTO: "Auto",
  TREND_FOLLOWING: "Trend Following",
  MEAN_REVERSION: "Mean Reversion",
  BREAKOUT: "Breakout",
  NEWS: "News",
  SYSTEMATIC_QUANT: "Systematic Quant",
};

export function isV3Timeframe(value: string): value is V3Timeframe {
  return (V3_TIMEFRAMES as readonly string[]).includes(value);
}

export function isTradingStyle(value: string): value is TradingStyle {
  return (TRADING_STYLES as readonly string[]).includes(value);
}

export function isStrategyFamily(value: string): value is StrategyFamily {
  return (STRATEGY_FAMILIES as readonly string[]).includes(value);
}
