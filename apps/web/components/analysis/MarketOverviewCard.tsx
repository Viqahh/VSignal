import type { MarketOverview } from "../../lib/contracts/analysis";
import { formatDecimalOrDash } from "../../lib/format/decimal";
import { formatUtcTimestamp } from "../../lib/format/datetime";
import { TIMEFRAME_STYLE_LABEL, type Timeframe } from "../../lib/product/constants";

function styleLabelFor(timeframe: string): string {
  return TIMEFRAME_STYLE_LABEL[timeframe as Timeframe] ?? "—";
}

export function MarketOverviewCard({ overview }: { overview: MarketOverview }) {
  const candle = overview.latest_closed_candle;

  return (
    <section className="vs-card" aria-labelledby="market-overview-heading">
      <h2 id="market-overview-heading" className="vs-card__title">
        Market Overview
      </h2>
      <p className="vs-card__subtitle">
        {overview.symbol} · {overview.timeframe} — {styleLabelFor(overview.timeframe)}
      </p>

      <div className="vs-grid">
        <div className="vs-stat">
          <span className="vs-stat__label">Harga Penutupan Terakhir</span>
          <span className="vs-stat__value">{formatDecimalOrDash(candle.close)}</span>
        </div>
        <div className="vs-stat">
          <span className="vs-stat__label">Open</span>
          <span className="vs-stat__value">{formatDecimalOrDash(candle.open)}</span>
        </div>
        <div className="vs-stat">
          <span className="vs-stat__label">High</span>
          <span className="vs-stat__value">{formatDecimalOrDash(candle.high)}</span>
        </div>
        <div className="vs-stat">
          <span className="vs-stat__label">Low</span>
          <span className="vs-stat__value">{formatDecimalOrDash(candle.low)}</span>
        </div>
        <div className="vs-stat">
          <span className="vs-stat__label">Volume</span>
          <span className="vs-stat__value">{formatDecimalOrDash(candle.volume)}</span>
        </div>
        <div className="vs-stat">
          <span className="vs-stat__label">Jumlah Transaksi</span>
          <span className="vs-stat__value">{candle.trade_count}</span>
        </div>
        <div className="vs-stat">
          <span className="vs-stat__label">Waktu Buka Candle</span>
          <span className="vs-stat__value">{formatUtcTimestamp(candle.open_time)}</span>
        </div>
        <div className="vs-stat">
          <span className="vs-stat__label">Waktu Tutup Candle</span>
          <span className="vs-stat__value">{formatUtcTimestamp(candle.close_time)}</span>
        </div>
        <div className="vs-stat">
          <span className="vs-stat__label">Penyedia Data</span>
          <span className="vs-stat__value">{overview.market_data_provider}</span>
        </div>
        <div className="vs-stat">
          <span className="vs-stat__label">Data Diperbarui (market_data_as_of)</span>
          <span className="vs-stat__value">{formatUtcTimestamp(overview.market_data_as_of)}</span>
        </div>
      </div>
    </section>
  );
}
