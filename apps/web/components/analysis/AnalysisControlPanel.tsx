"use client";

import { MarketSelect } from "../ui/MarketSelect";
import { TimeframeSelect } from "../ui/TimeframeSelect";
import { Button } from "../ui/Button";
import {
  automaticStyle,
  type MarketOption,
  type SupervisorTimeframe,
} from "../../lib/product/markets";
import { TRADING_STYLE_LABEL } from "../../lib/product/v3Constants";

/**
 * The label names the trading style the request will actually carry.
 *
 * This page sends no style of its own: the shared workflow derives it
 * from the selected interval with `automaticStyle`, so the label must
 * come from the same function. A crypto branch here used to read the
 * legacy v1 `TIMEFRAME_OPTION_LABEL`, which calls M15 "Scalping" --
 * correct for the v1 artifact, which took no style at all, but not for
 * the v3 request, which sends `DAY_TRADE` for M15.
 */
function quickTimeframeLabel(value: SupervisorTimeframe): string {
  if (value === "DAILY_REFERENCE") return "Daily reference";
  return `${value} — ${TRADING_STYLE_LABEL[automaticStyle(value)]}`;
}

export function AnalysisControlPanel({
  market,
  marketOptions,
  timeframe,
  timeframeOptions,
  onMarketChange,
  onTimeframeChange,
  onAnalyze,
  loading,
  analyzable,
}: {
  market: string;
  marketOptions: readonly MarketOption[];
  timeframe: SupervisorTimeframe;
  timeframeOptions: readonly SupervisorTimeframe[];
  onMarketChange: (value: string) => void;
  onTimeframeChange: (value: SupervisorTimeframe) => void;
  onAnalyze: () => void;
  loading: boolean;
  analyzable: boolean;
}) {
  return (
    <section className="rounded-xl border border-border bg-card p-5 shadow-sm shadow-black/20">
      <div className="grid gap-5 lg:grid-cols-[minmax(0,320px)_minmax(0,1fr)_auto] lg:items-end">
        <MarketSelect
          id="symbol-select"
          label="Market"
          value={market}
          options={marketOptions}
          onChange={onMarketChange}
        />
        <TimeframeSelect
          id="timeframe-select"
          value={timeframe}
          onChange={(value) => onTimeframeChange(value as SupervisorTimeframe)}
          options={timeframeOptions.map((value) => ({
            value,
            label: quickTimeframeLabel(value),
          }))}
          disabled={timeframeOptions.length <= 1}
        />
        <Button
          type="button"
          onClick={onAnalyze}
          disabled={loading || !analyzable}
          aria-busy={loading}
          className="h-11 w-full lg:w-auto"
        >
          {loading ? "Analyzing..." : "Run Analysis"}
        </Button>
      </div>
      {timeframeOptions.length === 1 && (
        <p
          className="mt-4 rounded-lg border border-border bg-background/40 px-4 py-3 text-xs text-secondary-foreground"
          data-testid="fixed-timeframe-note"
        >
          Fixed interval: analysis uses the one verified data interval available for this market.
        </p>
      )}
    </section>
  );
}
