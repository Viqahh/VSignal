"use client";

import { useState } from "react";
import type { FeatureRow } from "../../lib/contracts/analysis";
import { formatNumberDisplay } from "../../lib/format/decimal";

function numOrDash(value: number | null, maxDecimals = 4): string {
  return formatNumberDisplay(value, maxDecimals);
}

const SECONDARY_FIELDS: Array<{ key: keyof FeatureRow; label: string }> = [
  { key: "bb_position20", label: "Bollinger Position (20)" },
  { key: "bb_width20", label: "Bollinger Width (20)" },
  { key: "structure_high20", label: "Structure High (20)" },
  { key: "structure_low20", label: "Structure Low (20)" },
  { key: "breakout_high20", label: "Breakout High (20)" },
  { key: "breakdown_low20", label: "Breakdown Low (20)" },
  { key: "volume_zscore20", label: "Volume Z-Score (20)" },
  { key: "return_1", label: "Return (1 bar)" },
  { key: "return_3", label: "Return (3 bar)" },
  { key: "return_12", label: "Return (12 bar)" },
];

export function IndicatorContext({ features }: { features: FeatureRow }) {
  const [expanded, setExpanded] = useState(false);

  return (
    <div>
      <div className="vs-grid">
        <div className="vs-stat">
          <span className="vs-stat__label">EMA20</span>
          <span className="vs-stat__value">{numOrDash(features.ema20)}</span>
        </div>
        <div className="vs-stat">
          <span className="vs-stat__label">EMA50</span>
          <span className="vs-stat__value">{numOrDash(features.ema50)}</span>
        </div>
        <div className="vs-stat">
          <span className="vs-stat__label">EMA100</span>
          <span className="vs-stat__value">{numOrDash(features.ema100)}</span>
        </div>
        <div className="vs-stat">
          <span className="vs-stat__label">RSI (14)</span>
          <span className="vs-stat__value">{numOrDash(features.rsi14, 2)}</span>
        </div>
        <div className="vs-stat">
          <span className="vs-stat__label">ATR (14)</span>
          <span className="vs-stat__value">{numOrDash(features.atr14)}</span>
        </div>
        <div className="vs-stat">
          <span className="vs-stat__label">ADX (14)</span>
          <span className="vs-stat__value">{numOrDash(features.adx14, 2)}</span>
        </div>
        <div className="vs-stat">
          <span className="vs-stat__label">+DI (14)</span>
          <span className="vs-stat__value">{numOrDash(features.plus_di14, 2)}</span>
        </div>
        <div className="vs-stat">
          <span className="vs-stat__label">-DI (14)</span>
          <span className="vs-stat__value">{numOrDash(features.minus_di14, 2)}</span>
        </div>
      </div>

      <button
        type="button"
        className="vs-button vs-button--ghost"
        style={{ marginTop: 14 }}
        aria-expanded={expanded}
        aria-controls="indicator-detail-panel"
        onClick={() => setExpanded((value) => !value)}
      >
        Detail indikator
      </button>

      {expanded && (
        <div id="indicator-detail-panel" className="vs-grid" style={{ marginTop: 12 }}>
          {SECONDARY_FIELDS.map(({ key, label }) => {
            const value = features[key];
            const display =
              typeof value === "boolean" ? (value ? "Ya" : "Tidak") : numOrDash(value as number | null);
            return (
              <div className="vs-stat" key={key}>
                <span className="vs-stat__label">{label}</span>
                <span className="vs-stat__value">{display}</span>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
