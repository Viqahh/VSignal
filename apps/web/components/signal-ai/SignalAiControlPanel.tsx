"use client";

import { Select } from "../ui/Select";
import { MarketSelect } from "../ui/MarketSelect";
import { Button } from "../ui/Button";
import type { MarketOption } from "../../lib/product/markets";
import {
  isStrategyFamily,
  isTradingStyle,
  isV3Timeframe,
  STRATEGY_FAMILIES,
  STRATEGY_FAMILY_LABEL,
  TRADING_STYLES,
  TRADING_STYLE_LABEL,
  V3_TIMEFRAMES,
  type StrategyFamily,
  type TradingStyle,
  type V3Timeframe,
} from "../../lib/product/v3Constants";

/**
 * The four independent v3 selections. `TradingStyle` is a first-class
 * input, never derived from timeframe, and every style x timeframe pair
 * is offered -- the accepted domain has no compatibility matrix.
 *
 * D156 widens only the first selection: the symbol dropdown became the
 * grouped market selector over the whole supervisor universe. The other
 * three selections, and the v3 semantics behind them, are unchanged.
 */
export function SignalAiControlPanel({
  market,
  marketOptions,
  timeframe,
  tradingStyle,
  strategyFamily,
  onMarketChange,
  onTimeframeChange,
  onTradingStyleChange,
  onStrategyFamilyChange,
  onAnalyze,
  loading,
}: {
  market: string;
  marketOptions: readonly MarketOption[];
  timeframe: V3Timeframe;
  tradingStyle: TradingStyle;
  strategyFamily: StrategyFamily;
  onMarketChange: (value: string) => void;
  onTimeframeChange: (value: V3Timeframe) => void;
  onTradingStyleChange: (value: TradingStyle) => void;
  onStrategyFamilyChange: (value: StrategyFamily) => void;
  onAnalyze: () => void;
  loading: boolean;
}) {
  return (
    <section className="vs-card">
      <div className="vs-control-panel">
        <MarketSelect
          id="v3-symbol-select"
          label="Pasar"
          value={market}
          options={marketOptions}
          onChange={onMarketChange}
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
