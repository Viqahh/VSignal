"use client";

import type { CrossAssetAnalysis } from "../../lib/contracts/crossAssetAnalysis";
import { formatDecimalOrDash } from "../../lib/format/decimal";
import { formatUtcTimestamp } from "../../lib/format/datetime";
import { STRATEGY_FAMILY_LABEL, TRADING_STYLE_LABEL } from "../../lib/product/v3Constants";
import { Notice } from "../ui/Notice";
import { DefinitionRow, Metric, Stat } from "../ui/Stat";

export function CrossAssetResultView({
  analysis,
  mode = "advanced",
}: {
  analysis: CrossAssetAnalysis;
  mode?: "quick" | "advanced";
}) {
  const actionable = analysis.direction !== "NO_TRADE";
  const observation = analysis.latest_observation.includes("T")
    ? formatUtcTimestamp(analysis.latest_observation)
    : analysis.latest_observation;

  return (
    <div className="vs-stack" data-testid="cross-asset-analysis-result">
      <section className="vs-card" aria-labelledby="cross-market-heading">
        <h2 id="cross-market-heading" className="vs-card__title">
          Market lintas aset
        </h2>
        <div className="vs-grid">
          <Stat label="Instrumen" value={analysis.instrument} />
          <Stat label="Kelas aset" value={analysis.asset_class} />
          <Stat
            label="Data"
            value={analysis.data_shape === "OHLC" ? analysis.timeframe ?? "OHLC" : "Referensi harian"}
          />
          <Stat label="Market State" value={analysis.market_state} />
        </div>
        <div className="vs-meta">
          <span className="vs-meta__item">
            Observasi terakhir: <b data-testid="cross-data-observation">{observation}</b>
          </span>
          <span className="vs-meta__item">
            Provider: <b>{analysis.provider}</b>
          </span>
          <span className="vs-meta__item">
            Dibuat: <b>{formatUtcTimestamp(analysis.generated_at)}</b>
          </span>
        </div>
        <p className="vs-disclosure">{analysis.data_semantics}</p>
      </section>

      <section className="vs-card" aria-labelledby="cross-signal-heading">
        <h2 id="cross-signal-heading" className="vs-card__title">
          Signal
        </h2>
        <div className="vs-setup">
          <span className="vs-setup__group">
            <span className="vs-setup__label">Direction</span>
            <span
              className="vs-badge"
              data-direction={analysis.direction}
              data-testid="cross-signal-direction"
            >
              {analysis.direction}
            </span>
          </span>
          <span className="vs-setup__group">
            <span className="vs-setup__label">Signal Strength</span>
            <span className="vs-setup__value" data-testid="cross-signal-strength">
              {analysis.signal_strength} / 100
            </span>
          </span>
        </div>
        <div className="vs-defs">
          {mode === "advanced" && (
            <DefinitionRow
              label="Strategy diminta"
              value={STRATEGY_FAMILY_LABEL[analysis.strategy_requested]}
            />
          )}
          <DefinitionRow
            label="Strategy dijalankan"
            value={STRATEGY_FAMILY_LABEL[analysis.strategy_used]}
          />
          {mode === "advanced" && (
            <DefinitionRow label="Trading Style" value={TRADING_STYLE_LABEL[analysis.style]} />
          )}
        </div>
        <p className="vs-disclosure" data-testid="cross-strength-disclosure">
          Signal Strength adalah skor konfluensi aturan 0–100, bukan probabilitas,
          win rate, atau klaim akurasi historis.
        </p>
      </section>

      <section className="vs-card" aria-labelledby="cross-risk-heading">
        <h2 id="cross-risk-heading" className="vs-card__title">
          Skenario risiko
        </h2>
        {actionable ? (
          <div className="vs-metrics" data-testid="cross-risk-levels">
            <Metric label="Entry" role="entry" value={formatDecimalOrDash(analysis.entry)} />
            <Metric
              label="Stop Loss (SL)"
              role="stop"
              value={formatDecimalOrDash(analysis.stop_loss)}
            />
            <Metric
              label="Take Profit (TP)"
              role="target"
              value={formatDecimalOrDash(analysis.take_profit)}
            />
          </div>
        ) : (
          <Notice tone="warning">
            NO_TRADE adalah keputusan valid. Tidak ada Entry, Stop Loss, atau Take
            Profit yang dibuat untuk hasil ini.
          </Notice>
        )}
      </section>

      <section className="vs-card" aria-labelledby="cross-evidence-heading">
        <h2 id="cross-evidence-heading" className="vs-card__title">
          Indicator Evidence
        </h2>
        <div className="vs-defs">
          {analysis.indicators.map((item) => (
            <DefinitionRow
              key={item.indicator}
              label={item.indicator}
              value={`${item.value} · ${item.bias} · skor ${item.score}`}
            />
          ))}
        </div>
      </section>

      <section className="vs-card" aria-labelledby="cross-explanation-heading">
        <h2 id="cross-explanation-heading" className="vs-card__title">
          Explanation
        </h2>
        <p>{analysis.explanation.summary}</p>
        <ul className="vs-list">
          {analysis.explanation.points.map((point) => (
            <li key={point}>{point}</li>
          ))}
        </ul>
        <p className="vs-meta">
          Status: {analysis.explanation.status}. Keputusan BUY/SELL/NO_TRADE tetap
          ditentukan engine deterministik.
        </p>
      </section>
    </div>
  );
}
