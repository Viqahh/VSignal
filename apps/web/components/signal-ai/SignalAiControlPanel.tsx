"use client";

import { Select } from "../ui/Select";
import { MarketSelect } from "../ui/MarketSelect";
import { TimeframeSelect } from "../ui/TimeframeSelect";
import { Button } from "../ui/Button";
import type {
  MarketOption,
  SupervisorTimeframe,
} from "../../lib/product/markets";
import {
  isStrategyFamily,
  isTradingStyle,
  isV3Timeframe,
  STRATEGY_FAMILY_LABEL,
  TRADING_STYLE_LABEL,
  type StrategyFamily,
  type TradingStyle,
} from "../../lib/product/v3Constants";

/**
 * The four independent v3 selections. `TradingStyle` is a first-class
 * input, never derived from timeframe, and every style x timeframe pair
 * is offered -- the accepted domain has no compatibility matrix.
 *
 * D156 widens only the first selection: the symbol dropdown became the
 * grouped market selector over the whole supervisor universe. D163G
 * restyles the panel to the Figma system and turns the timeframe into
 * visible chips. The v3 semantics behind all four selections, and the
 * capability-derived option lists, are unchanged.
 */
export function SignalAiControlPanel({
  market,
  marketOptions,
  timeframe,
  timeframeOptions,
  tradingStyle,
  styleOptions,
  strategyFamily,
  strategyOptions,
  onMarketChange,
  onTimeframeChange,
  onTradingStyleChange,
  onStrategyFamilyChange,
  onAnalyze,
  loading,
  analyzable,
}: {
  market: string;
  marketOptions: readonly MarketOption[];
  timeframe: SupervisorTimeframe;
  timeframeOptions: readonly SupervisorTimeframe[];
  tradingStyle: TradingStyle;
  styleOptions: readonly TradingStyle[];
  strategyFamily: StrategyFamily;
  strategyOptions: readonly StrategyFamily[];
  onMarketChange: (value: string) => void;
  onTimeframeChange: (value: SupervisorTimeframe) => void;
  onTradingStyleChange: (value: TradingStyle) => void;
  onStrategyFamilyChange: (value: StrategyFamily) => void;
  onAnalyze: () => void;
  loading: boolean;
  analyzable: boolean;
}) {
  return (
    <section className="rounded-xl border border-border bg-card p-5 shadow-sm shadow-black/20">
      <div className="grid gap-5 lg:grid-cols-2">
        <MarketSelect
          id="v3-symbol-select"
          label="Pasar"
          value={market}
          options={marketOptions}
          onChange={onMarketChange}
        />
        <TimeframeSelect
          id="v3-timeframe-select"
          value={timeframe}
          onChange={(value) => {
            if (value === "DAILY_REFERENCE" || isV3Timeframe(value)) {
              onTimeframeChange(value);
            }
          }}
          options={timeframeOptions.map((value) => ({
            value,
            label: value === "DAILY_REFERENCE" ? "Referensi harian" : value,
          }))}
          disabled={timeframeOptions.length <= 1}
        />
        <Select
          id="v3-trading-style-select"
          label="Trading Style"
          value={tradingStyle}
          onChange={(event) => {
            const value = event.target.value;
            if (isTradingStyle(value)) onTradingStyleChange(value);
          }}
          options={styleOptions.map((value) => ({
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
          options={strategyOptions.map((value) => ({
            value,
            label: STRATEGY_FAMILY_LABEL[value],
          }))}
        />
      </div>
      <div className="mt-5 flex flex-col gap-4 border-t border-border/50 pt-5 sm:flex-row sm:items-center sm:justify-between">
        {timeframeOptions.length === 1 ? (
          <p
            className="text-xs text-secondary-foreground"
            data-testid="fixed-timeframe-note"
          >
            Interval tetap: analisis menggunakan satu interval data yang telah terverifikasi untuk market ini.
          </p>
        ) : (
          <span />
        )}
        <Button
          type="button"
          onClick={onAnalyze}
          disabled={loading || !analyzable}
          aria-busy={loading}
          className="h-11 w-full sm:w-auto"
        >
          {loading ? "Menganalisis..." : "Analisis Signal"}
        </Button>
      </div>
    </section>
  );
}
