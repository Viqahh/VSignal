"use client";

import { Select } from "../ui/Select";
import { Button } from "../ui/Button";
import {
  isStrategyFamily,
  isSupportedSymbol,
  isTradingStyle,
  isV3Timeframe,
  STRATEGY_FAMILIES,
  STRATEGY_FAMILY_LABEL,
  SUPPORTED_SYMBOLS,
  SYMBOL_DISPLAY_LABEL,
  TRADING_STYLES,
  TRADING_STYLE_LABEL,
  V3_TIMEFRAMES,
  type StrategyFamily,
  type Symbol,
  type TradingStyle,
  type V3Timeframe,
} from "../../lib/product/v3Constants";

/**
 * The four independent v3 selections. `TradingStyle` is a first-class
 * input, never derived from timeframe, and every style x timeframe pair
 * is offered -- the accepted domain has no compatibility matrix.
 */
export function SignalAiControlPanel({
  symbol,
  timeframe,
  tradingStyle,
  strategyFamily,
  onSymbolChange,
  onTimeframeChange,
  onTradingStyleChange,
  onStrategyFamilyChange,
  onAnalyze,
  loading,
}: {
  symbol: Symbol;
  timeframe: V3Timeframe;
  tradingStyle: TradingStyle;
  strategyFamily: StrategyFamily;
  onSymbolChange: (value: Symbol) => void;
  onTimeframeChange: (value: V3Timeframe) => void;
  onTradingStyleChange: (value: TradingStyle) => void;
  onStrategyFamilyChange: (value: StrategyFamily) => void;
  onAnalyze: () => void;
  loading: boolean;
}) {
  return (
    <section className="vs-card">
      <div className="vs-control-panel">
        <Select
          id="v3-symbol-select"
          label="Simbol"
          value={symbol}
          onChange={(event) => {
            const value = event.target.value;
            if (isSupportedSymbol(value)) onSymbolChange(value);
          }}
          options={SUPPORTED_SYMBOLS.map((value) => ({
            value,
            label: SYMBOL_DISPLAY_LABEL[value] ?? value,
          }))}
        />
        <Select
          id="v3-timeframe-select"
          label="Timeframe"
          value={timeframe}
          onChange={(event) => {
            const value = event.target.value;
            if (isV3Timeframe(value)) onTimeframeChange(value);
          }}
          options={V3_TIMEFRAMES.map((value) => ({ value, label: value }))}
        />
        <Select
          id="v3-trading-style-select"
          label="Trading Style"
          value={tradingStyle}
          onChange={(event) => {
            const value = event.target.value;
            if (isTradingStyle(value)) onTradingStyleChange(value);
          }}
          options={TRADING_STYLES.map((value) => ({
            value,
            label: TRADING_STYLE_LABEL[value],
          }))}
        />
        <Select
          id="v3-strategy-select"
          label="Strategy"
          value={strategyFamily}
          onChange={(event) => {
            const value = event.target.value;
            if (isStrategyFamily(value)) onStrategyFamilyChange(value);
          }}
          options={STRATEGY_FAMILIES.map((value) => ({
            value,
            label: STRATEGY_FAMILY_LABEL[value],
          }))}
        />
        <Button type="button" onClick={onAnalyze} disabled={loading} aria-busy={loading}>
          {loading ? "Menganalisis..." : "Analisis Signal"}
        </Button>
      </div>
    </section>
  );
}
