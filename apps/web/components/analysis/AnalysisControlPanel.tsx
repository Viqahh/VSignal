"use client";

import { Select } from "../ui/Select";
import { MarketSelect } from "../ui/MarketSelect";
import { Button } from "../ui/Button";
import {
  TIMEFRAME_OPTION_LABEL,
} from "../../lib/product/constants";
import {
  automaticStyle,
  type MarketOption,
  type SupervisorTimeframe,
} from "../../lib/product/markets";
import { TRADING_STYLE_LABEL } from "../../lib/product/v3Constants";

function quickTimeframeLabel(value: SupervisorTimeframe, isCrypto: boolean): string {
  if (value === "DAILY_REFERENCE") return "Referensi harian";
  if (isCrypto && (value === "M15" || value === "H1" || value === "H4")) {
    return TIMEFRAME_OPTION_LABEL[value];
  }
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
  isCrypto,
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
  isCrypto: boolean;
}) {
  return (
    <section className="vs-card">
      <div className="vs-control-panel">
        <MarketSelect
          id="symbol-select"
          label="Pasar"
          value={market}
          options={marketOptions}
          onChange={onMarketChange}
        />
        <Select
          id="timeframe-select"
          label="Timeframe"
          value={timeframe}
          onChange={(event) => {
            onTimeframeChange(event.target.value as SupervisorTimeframe);
          }}
          options={timeframeOptions.map((value) => ({
            value,
            label: quickTimeframeLabel(value, isCrypto),
          }))}
          disabled={timeframeOptions.length <= 1}
        />
        <Button type="button" onClick={onAnalyze} disabled={loading || !analyzable} aria-busy={loading}>
          {loading ? "Menganalisis..." : "Analisis Sekarang"}
        </Button>
      </div>
      {timeframeOptions.length === 1 && (
        <p className="vs-disclosure" data-testid="fixed-timeframe-note">
          Interval tetap: analisis menggunakan satu interval data yang telah terverifikasi untuk market ini.
        </p>
      )}
    </section>
  );
}
