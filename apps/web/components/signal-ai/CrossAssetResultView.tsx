"use client";

import type { CrossAssetAnalysis } from "../../lib/contracts/crossAssetAnalysis";
import { formatDecimalOrDash } from "../../lib/format/decimal";
import { formatUtcTimestamp } from "../../lib/format/datetime";
import { STRATEGY_FAMILY_LABEL, TRADING_STYLE_LABEL } from "../../lib/product/v3Constants";
import { Notice } from "../ui/Notice";
import { DefinitionRow, Metric, Stat } from "../ui/Stat";

const INDICATOR_LABEL: Record<string, string> = {
  MA20_RELATION: "Posisi vs MA20",
  MA50_RELATION: "Posisi MA20 vs MA50",
  MA20_SLOPE: "Kemiringan MA20",
  MOMENTUM10: "Momentum 10 periode",
  RSI14: "RSI (14)",
  ZSCORE20: "Z-Score (20)",
  RANGE_BREAKOUT20: "Posisi vs rentang 20 periode",
  VOLATILITY20: "Volatilitas 20 periode",
  DRAWDOWN20: "Drawdown 20 periode",
  ATR14: "ATR (14)",
};

const BIAS_LABEL = {
  BULLISH: "Bullish",
  BEARISH: "Bearish",
  NEUTRAL: "Netral",
} as const;

function priceDecimals(instrument: string): number {
  if (instrument === "USDJPY") return 3;
  if (["SPX", "DJI", "NDX", "DAX40", "XAUUSD", "WTIUSD", "BRENTUSD"].includes(instrument)) return 2;
  if (instrument === "XAGUSD") return 4;
  return 5;
}

function indicatorValue(analysis: CrossAssetAnalysis, indicator: string, value: string): string {
  if (indicator === "RSI14" || indicator === "ZSCORE20") {
    return formatDecimalOrDash(value, { maxDecimals: 2 });
  }
  if (indicator === "ATR14" || indicator === "RANGE_BREAKOUT20") {
    return formatDecimalOrDash(value, { maxDecimals: priceDecimals(analysis.instrument) });
  }
  return formatDecimalOrDash(value, { maxDecimals: 4 });
}

function price(analysis: CrossAssetAnalysis, value: string | null): string {
  return formatDecimalOrDash(value, { maxDecimals: priceDecimals(analysis.instrument) });
}

function TechnicalSignal({ analysis }: { analysis: CrossAssetAnalysis }) {
  return (
    <>
      <div className="vs-setup">
        <span className="vs-setup__group">
          <span className="vs-setup__label">Arah teknis</span>
          <span className="vs-badge" data-direction={analysis.direction} data-testid="cross-signal-direction">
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
      <p className="vs-disclosure" data-testid="cross-strength-disclosure">
        Signal Strength adalah skor konfluensi aturan 0–100, bukan probabilitas, win rate, atau klaim akurasi historis.
      </p>
    </>
  );
}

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
  const dataLabel = analysis.data_shape === "OHLC" ? analysis.timeframe ?? "—" : "Referensi harian";
  const explanationPoints = analysis.data_shape === "DAILY_REFERENCE"
    ? [
        "Bukti berasal dari seri harga referensi harian.",
        ...analysis.explanation.points.filter(
          (point) => !/OHLC|ATR|wick|candle|breakout/i.test(point),
        ),
      ]
    : analysis.explanation.points;

  return (
    <div className="vs-stack" data-testid="cross-asset-analysis-result">
      <section className="vs-card" aria-labelledby="cross-market-heading">
        <h2 id="cross-market-heading" className="vs-card__title">Market Overview</h2>
        <div className="vs-grid">
          <Stat label="Instrumen" value={analysis.instrument} />
          <Stat label="Kelas aset" value={analysis.asset_class} />
          <Stat label="Interval data" value={dataLabel} />
          <Stat label="Gaya Trading" value={TRADING_STYLE_LABEL[analysis.style]} />
          <Stat label="Kondisi pasar" value={analysis.market_state} />
        </div>
        <div className="vs-meta">
          <span className="vs-meta__item">Observasi terakhir: <b data-testid="cross-data-observation">{observation}</b></span>
        </div>
      </section>

      {mode === "advanced" ? (
        <section className="vs-card" aria-labelledby="cross-strategy-heading">
          <h2 id="cross-strategy-heading" className="vs-card__title">Strategy</h2>
          <div className="vs-defs">
            <DefinitionRow label="Strategy diminta" value={STRATEGY_FAMILY_LABEL[analysis.strategy_requested]} />
            <DefinitionRow label="Strategy dijalankan" value={STRATEGY_FAMILY_LABEL[analysis.strategy_used]} />
          </div>
        </section>
      ) : (
        <section className="vs-card" aria-labelledby="cross-technical-heading">
          <h2 id="cross-technical-heading" className="vs-card__title">Technical Analysis</h2>
          <TechnicalSignal analysis={analysis} />
        </section>
      )}

      {mode === "advanced" && (
        <section className="vs-card" aria-labelledby="cross-signal-heading">
          <h2 id="cross-signal-heading" className="vs-card__title">Technical Signal</h2>
          <TechnicalSignal analysis={analysis} />
        </section>
      )}

      <section className="vs-card" aria-labelledby="cross-risk-heading">
        <h2 id="cross-risk-heading" className="vs-card__title">
          {mode === "advanced" ? "Final Trade Decision & Risk" : "Trade Decision & Risk"}
        </h2>
        <div className="vs-setup">
          <span className="vs-setup__group">
            <span className="vs-setup__label">Final Trade Decision</span>
            <span className="vs-badge" data-direction={analysis.direction} data-testid="cross-final-direction">
              {analysis.direction}
            </span>
          </span>
          <span className="vs-setup__group">
            <span className="vs-setup__label">Trade Setup</span>
            <span className="vs-setup__value" data-usable={actionable}>
              {actionable ? "Dapat digunakan" : "Tidak dapat digunakan"}
            </span>
          </span>
        </div>
        {actionable ? (
          <div className="vs-metrics" data-testid="cross-risk-levels">
            <Metric label="Entry" role="entry" value={price(analysis, analysis.entry)} />
            <Metric label="Stop Loss (SL)" role="stop" value={price(analysis, analysis.stop_loss)} />
            <Metric label="Take Profit (TP)" role="target" value={price(analysis, analysis.take_profit)} />
          </div>
        ) : (
          <Notice tone="warning">
            Tidak ada setup trade yang dapat digunakan untuk kondisi ini. Entry, Stop Loss, dan Take Profit tidak dibuat.
          </Notice>
        )}
      </section>

      <section className="vs-card" aria-labelledby="cross-evidence-heading">
        <h2 id="cross-evidence-heading" className="vs-card__title">Technical Evidence</h2>
        <div className="vs-defs">
          {analysis.indicators.map((item) => (
            <DefinitionRow
              key={item.indicator}
              label={INDICATOR_LABEL[item.indicator] ?? item.indicator}
              value={`${indicatorValue(analysis, item.indicator, item.value)} · ${BIAS_LABEL[item.bias]} · skor ${item.score}`}
            />
          ))}
        </div>
      </section>

      {mode === "advanced" && (
        <section className="vs-card" aria-labelledby="cross-news-heading">
          <h2 id="cross-news-heading" className="vs-card__title">News Context</h2>
          <Notice>Belum tersedia untuk market ini. Hasil ini tidak menggunakan bukti berita.</Notice>
        </section>
      )}

      <section className="vs-card" aria-labelledby="cross-explanation-heading">
        <span className="vs-ai-tag">AI · Non-authoritative</span>
        <h2 id="cross-explanation-heading" className="vs-card__title" style={{ marginTop: 8 }}>AI Explanation</h2>
        {analysis.explanation.status === "DETERMINISTIC_FALLBACK" && (
          <Notice>Penjelasan AI tidak tersedia. Berikut ringkasan deterministik berdasarkan bukti analisis.</Notice>
        )}
        <p>{analysis.explanation.summary}</p>
        <ul className="vs-list">
          {explanationPoints.map((point) => <li key={point}>{point}</li>)}
        </ul>
        <p className="vs-disclosure">Penjelasan bersifat non-otoritatif dan tidak mengubah technical signal, keputusan final, atau level risiko.</p>
      </section>

      <section className="vs-card" aria-labelledby="cross-details-heading">
        <h2 id="cross-details-heading" className="vs-card__title">
          {mode === "advanced" ? "Analysis Details" : "Data & Analysis Details"}
        </h2>
        <div className="vs-defs">
          <DefinitionRow label="Provider data" value={analysis.provider} />
          <DefinitionRow label="Jenis data" value={dataLabel} />
          <DefinitionRow label="Dibuat" value={formatUtcTimestamp(analysis.generated_at)} />
          <DefinitionRow label="Versi fitur" value={analysis.feature_version} />
          <DefinitionRow label="Versi risiko" value={analysis.risk_version} />
        </div>
        <p className="vs-disclosure">
          {analysis.data_shape === "DAILY_REFERENCE"
            ? "Analisis memakai seri harga referensi harian sesuai kapabilitas yang terverifikasi."
            : "Analisis memakai bar harga tertutup pada interval yang terverifikasi; volume tidak digunakan."}
        </p>
      </section>
    </div>
  );
}
