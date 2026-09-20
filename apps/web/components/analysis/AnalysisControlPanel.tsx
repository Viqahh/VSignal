"use client";

import { Select } from "../ui/Select";
import { Button } from "../ui/Button";
import {
  SUPPORTED_SYMBOLS,
  SUPPORTED_TIMEFRAMES,
  TIMEFRAME_OPTION_LABEL,
  isSupportedSymbol,
  isSupportedTimeframe,
  type Symbol,
  type Timeframe,
} from "../../lib/product/constants";

export function AnalysisControlPanel({
  symbol,
  timeframe,
  onSymbolChange,
  onTimeframeChange,
  onAnalyze,
  loading,
}: {
  symbol: Symbol;
  timeframe: Timeframe;
  onSymbolChange: (value: Symbol) => void;
  onTimeframeChange: (value: Timeframe) => void;
  onAnalyze: () => void;
  loading: boolean;
}) {
  return (
    <section className="vs-card">
      <div className="vs-control-panel">
        <Select
          id="symbol-select"
          label="Simbol"
          value={symbol}
          onChange={(event) => {
            const value = event.target.value;
            if (isSupportedSymbol(value)) onSymbolChange(value);
          }}
          options={SUPPORTED_SYMBOLS.map((value) => ({ value, label: value }))}
        />
        <Select
          id="timeframe-select"
          label="Timeframe"
          value={timeframe}
          onChange={(event) => {
            const value = event.target.value;
            if (isSupportedTimeframe(value)) onTimeframeChange(value);
          }}
          options={SUPPORTED_TIMEFRAMES.map((value) => ({
            value,
            label: TIMEFRAME_OPTION_LABEL[value],
          }))}
        />
        <Button type="button" onClick={onAnalyze} disabled={loading} aria-busy={loading}>
          {loading ? "Menganalisis..." : "Analisis Sekarang"}
        </Button>
      </div>
    </section>
  );
}
