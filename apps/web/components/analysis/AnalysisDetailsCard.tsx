import type { MarketOverview } from "../../lib/contracts/analysis";
import { formatDecimalOrDash } from "../../lib/format/decimal";
import { formatUtcTimestamp } from "../../lib/format/datetime";
import { DefinitionRow } from "../ui/Stat";

export function AnalysisDetailsCard({ overview }: { overview: MarketOverview }) {
  const candle = overview.latest_closed_candle;
  return (
    <section className="vs-card" aria-labelledby="analysis-details-heading">
      <h2 id="analysis-details-heading" className="vs-card__title">Data &amp; Analysis Details</h2>
      <div className="vs-defs">
        <DefinitionRow label="Open" value={formatDecimalOrDash(candle.open)} />
        <DefinitionRow label="High" value={formatDecimalOrDash(candle.high)} />
        <DefinitionRow label="Low" value={formatDecimalOrDash(candle.low)} />
        <DefinitionRow label="Volume" value={formatDecimalOrDash(candle.volume)} />
        <DefinitionRow label="Jumlah Transaksi" value={candle.trade_count} />
      </div>
      <div className="vs-meta">
        <span className="vs-meta__item">Buka candle: <b>{formatUtcTimestamp(candle.open_time)}</b></span>
        <span className="vs-meta__item">Tutup candle: <b>{formatUtcTimestamp(candle.close_time)}</b></span>
        <span className="vs-meta__item">Data pasar per: <b>{formatUtcTimestamp(overview.market_data_as_of)}</b></span>
        <span className="vs-meta__item">Penyedia data: <b>{overview.market_data_provider}</b></span>
      </div>
    </section>
  );
}
